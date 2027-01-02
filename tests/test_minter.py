"""The Minter as code (STK-2690): a change whose issue asks for a box check gets a test box from a template generated
from its compose file, one verdict on the issue, and the box deleted after. Each pass is short: the box boots and the
check runs on it on their own, and a later pass reads the result. Against a board, a forge and a cloud in memory
(fake_cloud.py): no test touches a real cloud or the network."""
from __future__ import annotations

import dataclasses
import functools
import http.server
import io
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tracemalloc
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from fake_cloud import FakeCloud
from mandately.adapters.base import Conflict
from mandately.adapters.conformance import check_cloud
from mandately.cli import watch_lines
from mandately.core import boxes, health, minter, policy, roles, spend, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from conftest import FakeBoard, FakeForge, aged, blanked

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
ANN, DEV = "ann@wexby.example", "dev@wexby.example"
SHA1, SHA2 = "1" * 40, "2" * 40
REF = "wx/api#5"
COMPOSE = """\
services:
  web:
    build: .
    ports: ["3000:3000"]
    healthcheck: {test: ["CMD", "true"]}
  db:
    image: postgres:16
    ports: ["5432"]
"""


def mins(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


class Board(FakeBoard):
    """A board in memory: its events, its members, and what was posted on it."""
    name = "memory"

    def __init__(self, events: list[Event], writes: bool = True) -> None:
        self.held, self.writes = events, writes
        self.posted: list[tuple[str, str]] = []
        self.refuse = 0

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [Actor(ANN, ANN, "person"), Actor(DEV, DEV, "person")]

    def comment(self, ref, text, mention=()):
        if self.refuse:
            self.refuse -= 1
            raise RuntimeError("503 from the board")
        self.posted.append((ref, text))
        return f"c{len(self.posted)}"


class FilesBoard(Board):
    """A board that takes attached files (`comment_files`)."""
    capabilities = Board.capabilities | frozenset({"issues"})

    def __init__(self, events: list[Event]) -> None:
        super().__init__(events)
        self.files: list[dict[str, bytes]] = []

    def comment_files(self, ref, text, files):
        self.files.append(dict(files))
        return self.comment(ref, text)


def tar(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755 if name.endswith(".sh") else 0o644
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class Forge(FakeForge):
    """A forge in memory: one open change per entry of `changes`, and each commit's files."""
    name = "memory"
    capabilities = frozenset({"tree"})

    def __init__(self, changes: list[dict], trees: dict[str, dict[str, str]]) -> None:
        self.changes, self.trees = changes, trees
        self.moves: list[str] = []          # heads the change jumps to on the next reads, one per read
        self.reads: list[str] = []          # each commit whose files were read

    def events(self, since, until=None):
        out = []
        for c in self.changes:
            if since <= c["at"] < until:
                out.append(Event("git", "pr.opened", c["at"], c["ref"], Actor(DEV, DEV),
                                 {"repo": c["repo"], "number": c["number"], "paths": ["app.py"], "author": DEV,
                                  "author_type": "person", "issue": c["issue"], "issue_from": "title",
                                  "sha": c["sha"], "title": f"{c['issue']}: fix"}, id=f"pr:{c['ref']}"))
        return out

    def open_changes(self):
        if self.moves:
            self.changes[0]["sha"] = self.moves.pop(0)
        return [{"ref": c["ref"], "repo": c["repo"], "number": c["number"], "sha": c["sha"],
                 "paths": c.get("paths", ["app.py"]),
                 "issue": c["issue"], "issue_from": c.get("issue_from", "title"), "author": Actor(DEV, DEV),
                 **({"files": c["own"][c["sha"]]} if c["sha"] in c.get("own", {}) else {})}
                for c in self.changes if not c.get("closed")]

    def tree(self, repo, sha):
        self.reads.append(sha)
        return tar(self.trees[sha])


class CheckingForge(Forge):
    """A forge that takes the merge check, as GitHub does with writes on."""
    writes = True

    def __init__(self, changes, trees) -> None:
        super().__init__(changes, trees)
        self.checked: list[tuple[str, str]] = []

    def check(self, repo, sha, verdict, summary):
        self.checked.append((sha, verdict))


def change(n: int = 5, issue: str = "WX-7", sha: str = SHA1) -> dict:
    return {"ref": f"wx/api#{n}", "repo": "wx/api", "number": n, "issue": issue, "sha": sha, "at": mins(1)}


def issue(ref: str = "WX-7", **metadata) -> Event:
    return Event("board", "issue.created", mins(0), ref, Actor(ANN, "Ann"),
                 {"status": "todo", "impact": "D", "title": "Fix the export", "metadata": metadata}, id=f"g:{ref}")


def edited(n: float, ref: str = "WX-7", **metadata) -> Event:
    return Event("board", "issue.edited", mins(n), ref, Actor(ANN, "Ann"),
                 {"action": "metadata_updated", "metadata": metadata}, id=f"e:{ref}:{n}")


TREE = {"compose.yml": COMPOSE, "app.py": "print('hi')\n",
        "check.sh": "#!/bin/sh\necho checked > \"$CHECK_OUT/report.txt\"\n"}


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-claude]\n")
    return policy.load(d)


class World:
    def __init__(self, tmp: Path, pol, board: Board, forge: Forge, cloud: FakeCloud | None = None,
                 cfg: boxes.Settings | None = None, register: list | None = None) -> None:
        self.tmp, self.pol, self.board, self.forge, self.register = tmp, pol, board, forge, register
        self.cloud = cloud or FakeCloud(tmp / "cloud")
        self.cfg = cfg or boxes.Settings()
        self.ledger = SQLiteLedger(tmp / "ledger.db")
        self.first = True
        self.last: watch.PassResult | None = None

    def run(self, n: float) -> minter.BoxResult:
        self.last = watch.run_once(self.pol, self.ledger, self.board, self.forge, start=T0 - timedelta(minutes=5)
                                   if self.first else None, now=mins(n), cloud=self.cloud, box_settings=self.cfg,
                                   roles=self.register)
        self.first = False
        return self.last.boxes

    def check(self, n: float) -> minter.BoxResult:
        """The 3 passes one check takes, a minute apart from `n`: the box asked for, the check started on it, its
        result read. After each, what the box runs on its own finishes, as it would between passes."""
        total = minter.BoxResult()
        for k in range(3):
            r = self.run(n + k)
            self.cloud.settle()
            for f in dataclasses.fields(r):
                setattr(total, f.name, getattr(total, f.name) + getattr(r, f.name))
        return total

    def restart(self) -> None:
        self.ledger = SQLiteLedger(self.tmp / "ledger.db")

    def verdicts(self) -> list[str]:
        return [t for _, t in self.board.posted if t.startswith("Verified on box:")]

    def box_rows(self):
        return list(self.ledger.rows(kind="box"))


def world(tmp_path, pol, board_cls=Board, cloud=None, cfg=None, tree=None, changes=None, **meta) -> World:
    board = board_cls([issue(**meta)])
    forge = Forge(changes or [change()], {SHA1: dict(tree or TREE), SHA2: dict(tree or TREE)})
    return World(tmp_path, pol, board, forge, cloud, cfg)


def files(**more: str) -> dict[str, bytes]:
    return {k.replace("_", "."): v.encode() for k, v in more.items()}


# --- a verdict ---------------------------------------------------------------------------------------------------
def test_a_change_whose_issue_asks_for_verify_gets_a_box_from_its_compose_file_and_one_pass_verdict(tmp_path, pol):
    w = world(tmp_path, pol, verify="./check.sh && test -f compose.yml")
    res = w.check(2)
    assert (res.passed, res.failed, res.created, res.started, res.setup) == (1, 0, 1, 1, [])
    [(where, text)] = w.board.posted
    assert where == "WX-7"
    assert text.splitlines()[0] == "Verified on box: pass (exit 0) for wx/api@111111111111 at 7 December 2026 09:04 UTC"
    assert "`check/report.txt`" in text and "This board takes no attached files" in text
    [box] = w.cloud.made
    up = next(a for a in w.cloud.docker_log(box) if "up" in a)
    assert up[:6] == ["compose", "-p", "mandately", "-f", "compose.yml", "-f"] and "--wait" in up and "--build" in up
    override = (w.cloud.made[box]["dir"] / "kit" / "override.yml").read_text()
    assert '"127.0.0.1:3000:3000/tcp"' in override and '"127.0.0.1::5432/tcp"' in override
    [row] = w.box_rows()
    assert (row.state, row.refs, row.data["id"], row.data["checks"]) == ("up", [f"git:{REF}", "board:WX-7"], box,
                                                                         [row.data["checks"][0]])
    assert row.data["template"] == boxes.template("compose.yml", files(compose_yml=COMPOSE), boxes.Settings()).hash
    on_change = [t for t in w.ledger.transitions(f"git:{REF}") if t.rule == "minter.verdict"]
    assert [t.reason for t in on_change] == [text.splitlines()[0]]
    assert [t.rule for t in w.ledger.transitions(row.id)] == ["minter.planned", "minter.up", "minter.started",
                                                             "minter.verdict"]
    assert row.data["job"] is None


def test_a_failing_verify_gives_one_fail_with_its_exit_and_the_outputs_tail_redacted(tmp_path, pol):
    w = world(tmp_path, pol, verify="echo token=ghp_abcdefghijklmnopqrstuvwxyz0123456789; echo broke; exit 3")
    res = w.check(2)
    assert (res.passed, res.failed) == (0, 1)
    [text] = w.verdicts()
    assert text.startswith("Verified on box: FAIL (exit 3) for wx/api@111111111111")
    assert "broke" in text and "ghp_abcdefghijklmnopqrstuvwxyz0123456789" not in text
    w.check(5)
    assert len(w.verdicts()) == 1


def test_verify_runs_in_the_repository_with_its_timeout_from_the_metadata(tmp_path, pol):
    w = world(tmp_path, pol, verify="sleep 5", verify_timeout="1")
    w.check(2)
    [text] = w.verdicts()
    assert text.startswith("Verified on box: FAIL (exit 124)") and "stopped at its timeout" in text
    assert "timeout -k 10 3600 " in minter.verify_script("true", 3600)
    want = minter.wanted({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, w.ledger)
    assert want is not None and want.timeout == 1


def test_a_check_runs_the_issues_it_names_by_verify_with_as_parts_after_its_own_within_their_summed_seconds(
        tmp_path, pol):
    """STK-4124: an issue that relies on another's check names it (`verify_with`) instead of pasting its command; the
    check runs its own part, then that one, each once, within the sum of their `verify_timeout`."""
    w = world(tmp_path, pol, verify="./check.sh", verify_with="WX-8, WX-7, WX-9")
    w.board.held.append(issue("WX-8", verify="test -f compose.yml && echo eight", verify_timeout="600",
                              verify_with="WX-7"))
    w.board.held.append(issue("WX-9", shots="/ @ 390"))         # a check of no `verify`: no part
    res = w.check(2)
    assert (res.passed, res.failed) == (1, 0)
    [text] = w.verdicts()
    assert "`verify`: `( ./check.sh ) && ( test -f compose.yml && echo eight )`, exit 0." in text
    assert "Its parts, each run once, one after another: WX-7, WX-8." in text
    want = minter.wanted({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, w.ledger)
    assert (want.names, want.timeout) == (["WX-7", "WX-8"], minter.VERIFY_TIMEOUT + 600)
    assert f"step verify {want.timeout + 60} " in minter.job_script(want, boxes.Template("compose.yml", None, "", "", (), (), None), None, "t")


def test_parts_with_an_equal_command_run_once_named_by_each_issue_within_the_largest_of_their_seconds(tmp_path, pol):
    """STK-4590: STK-4393's check ran `verify_part_pictures.sh` four times, the whole `verify` of three issues it named,
    and timed out. Parts equal by command run once, as the first, which names the others; an equal `verify` after
    another `fixture` is another command, so it stays a part of its own."""
    w = world(tmp_path, pol, verify="./check.sh", verify_with="WX-8, WX-9, WX-10, WX-11")
    pictures = "test -f compose.yml && echo pictures"
    w.board.held.append(issue("WX-8", verify=pictures, verify_timeout="600"))
    w.board.held.append(issue("WX-9", verify=pictures, verify_timeout="900"))
    w.board.held.append(issue("WX-10", verify=pictures))
    w.board.held.append(issue("WX-11", fixture="echo seed", verify=pictures, verify_timeout="300"))
    res = w.check(2)
    assert (res.passed, res.failed) == (1, 0)
    [text] = w.verdicts()
    assert "Its parts, each run once, one after another: WX-7, WX-8 (also WX-9, WX-10), WX-11." in text
    want = minter.wanted({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, w.ledger)
    assert want.command == f"( ./check.sh ) && ( {pictures} ) && ( ( echo seed ) && {pictures} )"
    assert [(p.name, p.also, p.timeout) for p in want.parts] == [("WX-8", ("WX-9", "WX-10"), minter.VERIFY_TIMEOUT),
                                                                 ("WX-11", (), 300)]
    assert want.timeout == minter.VERIFY_TIMEOUT + minter.VERIFY_TIMEOUT + 300


def test_a_named_part_equal_to_the_issues_own_runs_as_its_own_part_and_is_timed_once(tmp_path, pol):
    w = world(tmp_path, pol, verify="./check.sh", verify_timeout="600", verify_with="WX-8")
    w.board.held.append(issue("WX-8", verify="./check.sh", verify_timeout="900"))
    w.run(1)
    led = w.ledger
    assert [(p.name, p.also, p.timeout) for p in minter.parts_of("WX-7", led.get("board:WX-7").data["metadata"], led)] \
        == [("WX-7", ("WX-8",), 900)]
    want = minter.wanted({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, led)
    assert (want.parts, want.command, want.names, want.timeout) == ((), "./check.sh", ["WX-7 (also WX-8)"], 900)


def test_verify_with_alone_naming_no_issue_with_a_verify_asks_for_no_box(tmp_path, pol):
    w = world(tmp_path, pol, verify_with="WX-99")
    w.run(2)
    assert minter.wanted({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, w.ledger) is None
    assert w.box_rows() == [] and w.cloud.made == {}


def test_stk_5021_a_part_whose_issues_changes_share_no_file_is_left_out_at_the_head_and_the_verdict_says_so(
        tmp_path, pol):
    """K8 (STK-3765 round 3): a part `verify_with` names runs only where a change of its issue touched a file this
    change touches (`app.py`): WX-9's changed `other.py`, so it is left out and the verdict names it; WX-8's touched
    `app.py`, WX-10 has no change yet, and WX-11 is a `cloud.parts` row's for `app.py` (STK-4783), so each still runs.
    The merge check reads the same parts (`verdict_of`), and the verdict keeps what it left out for intake."""
    pol = dataclasses.replace(pol, box_rows=((("app.py",), ("WX-11",)),))
    w = world(tmp_path, pol, verify="./check.sh", verify_with="WX-8, WX-9, WX-10")
    for key, word in (("WX-8", "eight"), ("WX-9", "nine"), ("WX-10", "ten"), ("WX-11", "eleven")):
        w.board.held.append(issue(key, verify=f"echo {word}"))
    for n, key, path in ((1, "WX-8", "app.py"), (2, "WX-9", "other.py"), (3, "WX-11", "other.py")):
        w.ledger.put(Row(id=f"git:wx/api#{n}", kind="land", state="merged", opened=T0, updated=T0,
                         data={"repo": "wx/api", "paths": [path], "issue": key}))
    res = w.check(2)
    assert (res.passed, res.failed) == (1, 0)
    [text] = w.verdicts()
    assert "Its parts, each run once, one after another: WX-7, WX-8, WX-10, WX-11." in text
    assert ("Left out at this head: WX-9, which `verify_with` names, as no change of its touched a file this change "
            "touches and a box check reads.") in text
    head = {"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7", "paths": ["app.py"]}
    want, verdict = minter.verdict_of(head, w.ledger, pol)
    assert (want.names, want.left, verdict) == (["WX-7", "WX-8", "WX-10", "WX-11"], ("WX-9",), True)
    assert [r.data["verdict"].get("left") for r in w.box_rows()] == [["WX-9"]]
    assert minter.wanted({**head, "paths": []}, w.ledger, pol).left == ()    # no paths listed: every part runs


def test_a_shared_file_no_box_check_reads_brings_no_part_but_one_that_makes_a_fixture(tmp_path, pol):
    """2026-12-31: STK-4052's part, 15 minutes of renderer tests, ran on five app changes because each had edited the
    same doc page. WX-8's change shares a page `cloud.unboxed` names, so its part is left out, as intake asks no part by
    such a page (core.intake `_covered`); WX-9's shares a page a `!` entry puts back and WX-10's shares `app.py` beside
    the page, so each still runs. WX-11's shares the page alone but has a `fixture`, so it runs too: STK-4530's makes
    the two builds that three website changes framed in their `shots`, joined by a doc page only."""
    pol = dataclasses.replace(pol, unboxed=("*.md", "!*setup.md"))
    w = world(tmp_path, pol, verify="./check.sh", verify_with="WX-8, WX-9, WX-10, WX-11")
    for n, key, paths, asks in ((1, "WX-8", ["guide.md", "other.py"], {"verify": "echo eight"}),
                                (2, "WX-9", ["setup.md"], {"verify": "echo nine"}),
                                (3, "WX-10", ["guide.md", "app.py"], {"verify": "echo ten"}),
                                (4, "WX-11", ["guide.md", "other.py"], {"fixture": "echo seed", "shots": "/"})):
        w.board.held.append(issue(key, **asks))
        w.ledger.put(Row(id=f"git:wx/api#{n}", kind="land", state="merged", opened=T0, updated=T0,
                         data={"repo": "wx/api", "paths": paths, "issue": key}))
    w.run(1)
    head = {"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7", "paths": ["app.py", "guide.md", "setup.md"]}
    want = minter.wanted(head, w.ledger, pol)
    assert (want.names, want.left) == (["WX-7", "WX-9", "WX-10", "WX-11"], ("WX-8",))
    assert minter.wanted(head, w.ledger, dataclasses.replace(pol, unboxed=())).left == ()    # no such list: it runs


# --- each pass is short ------------------------------------------------------------------------------------------
def test_a_pass_with_a_check_still_running_returns_at_once_and_posts_nothing_and_a_later_pass_posts_the_verdict(
        tmp_path, pol):
    gate = tmp_path / "gate"
    w = world(tmp_path, pol, verify=f"while [ ! -f {gate} ]; do sleep 0.05; done; echo through")
    assert w.run(2).created == 1
    began = time.monotonic()
    assert w.run(3).started == 1
    res = w.run(4)
    assert res.running == [REF] and w.board.posted == [] and time.monotonic() - began < 10
    assert w.cloud.longest < 5                      # no call waited for the check
    gate.touch()
    w.cloud.settle()
    assert w.run(5).passed == 1
    w.run(6)
    [text] = w.verdicts()
    assert "through" in text and len(w.cloud.made) == 1


def test_the_watchs_asks_and_merge_checks_still_go_out_in_a_pass_while_a_check_runs(tmp_path, pol):
    gate = tmp_path / "gate"
    board = Board([issue("WX-7", verify=f"while [ ! -f {gate} ]; do sleep 0.05; done"),
                   Event("board", "issue.created", mins(0), "WX-8", Actor(ANN, "Ann"),
                         {"status": "todo", "impact": "C", "title": "Search", "metadata": {}}, id="g:WX-8")])
    forge = CheckingForge([change()], {SHA1: dict(TREE), SHA2: dict(TREE)})
    w = World(tmp_path, pol, board, forge)
    w.run(2)
    w.run(3)                                        # the check of wx/api#5 starts, and runs
    forge.changes.append(change(6, "WX-8", SHA2))
    board.held.append(Event("board", "issue.status", mins(3.5), "WX-8", Actor("agent-claude", "Claude", "agent"),
                            {"from": "todo", "to": "in_progress"}, id="g:WX-8:start"))
    began = time.monotonic()
    res = w.run(4)
    assert time.monotonic() - began < 10 and res.running == [REF]
    assert [t for r, t in board.posted if r == "WX-8"][0].startswith("ASK (release): Work on WX-8 waits for")
    assert (SHA2, "pending") in forge.checked and w.last.checks >= 1
    gate.touch()
    w.cloud.settle()
    w.run(5)
    assert len(w.verdicts()) == 1


def test_a_restart_mid_check_gives_one_verdict_and_one_box(tmp_path, pol):
    w = world(tmp_path, pol, verify="sleep 0.5")
    w.cloud.boot = 2                                # the box answers NotReady twice before it boots
    w.run(2)
    w.run(3)
    w.restart()                                     # while the box boots
    w.run(4)
    assert w.box_rows()[0].data.get("job") is None
    w.run(5)                                        # booted: the check starts
    w.restart()                                     # while it runs
    w.cloud.settle()
    w.run(6)
    w.restart()
    w.run(7)
    assert len(w.verdicts()) == 1 and len(w.cloud.made) == 1 and len(w.board.posted) == 1


def test_a_box_made_before_a_restart_could_record_it_is_kept_not_made_twice(tmp_path, pol, monkeypatch):
    class Crash(BaseException):
        pass
    w = world(tmp_path, pol, verify="true")
    made = w.cloud.create

    def create_then_crash(*args):
        made(*args)
        raise Crash()
    monkeypatch.setattr(w.cloud, "create", create_then_crash)
    with pytest.raises(Crash):
        w.run(2)
    monkeypatch.setattr(w.cloud, "create", made)
    w.restart()
    w.check(3)
    assert len(w.cloud.made) == 1 and len(w.verdicts()) == 1
    [row] = w.box_rows()
    assert row.data["id"] == "fake-1" and "made for this row before its start was recorded" in [
        t.reason for t in w.ledger.transitions(row.id) if t.rule == "minter.up"][0]


def test_a_box_that_never_boots_is_deleted_and_the_check_is_a_setup_failure(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.cloud.boot = 10 ** 6
    w.run(2)
    assert w.run(10).setup == [] and w.board.posted == []
    res = w.run(18)
    assert "the box did not start within 15 minutes" in res.setup[0] and w.cloud.up() == []
    [(_, line)] = w.board.posted
    assert line.startswith("No box verdict yet for wx/api@111111111111: the box did not start within 15 minutes")


# --- shots -------------------------------------------------------------------------------------------------------
def test_shots_take_a_frame_per_route_and_width_and_a_board_that_takes_files_gets_them(tmp_path, pol):
    w = world(tmp_path, pol, FilesBoard, shots="/ @ 390,1280; /login#form")
    res = w.check(2)
    assert (res.passed, res.failed) == (1, 0)
    [text] = w.verdicts()
    assert text.startswith("Verified on box: pass (exit 0)") and "Shots: 5 frames, none failed." in text
    [got] = w.board.files
    assert sorted(got) == ["shots/01-1280.png", "shots/01-390.png", "shots/02-1280.png", "shots/02-390.png",
                           "shots/02-768.png"]
    assert "Attached: `shots/01-1280.png`" in text
    plan = json.loads((w.cloud.made["fake-1"]["dir"] / "kit" / "shots.json").read_text())
    assert plan["base"] == "http://127.0.0.1:3000"
    assert plan["shots"][1] == {"route": "/login", "selector": "form", "widths": [390, 768, 1280]}


def test_a_page_wider_than_the_screen_at_any_width_is_a_fail(tmp_path, pol):
    w = world(tmp_path, pol, shots="/ @ 390,1280")
    w.cloud.behaviour["overflow"] = ["/@390"]
    res = w.check(2)
    assert res.failed == 1
    [text] = w.verdicts()
    assert text.startswith("Verified on box: FAIL (exit 1)")
    assert "- `/` at 390 px: the page is wider than the screen (412 px)" in text


def test_a_route_that_fails_is_a_fail_and_verify_keeps_its_own_exit(tmp_path, pol):
    w = world(tmp_path, pol, verify="exit 0", shots="/broken")
    w.cloud.behaviour["broken"] = ["/broken"]
    w.check(2)
    [text] = w.verdicts()
    assert text.startswith("Verified on box: FAIL (exit 1)") and "HTTP 500" in text


def test_shots_without_a_published_port_are_a_setup_failure_not_a_fail(tmp_path, pol):
    tree = dict(TREE, **{"compose.yml": "services:\n  web:\n    image: nginx\n"})
    w = world(tmp_path, pol, tree=tree, shots="/")
    res = w.check(2)
    assert w.verdicts() == [] and res.created == 0
    [(_, line)] = w.board.posted
    assert "publishes no fixed port" in line and "This is not a FAIL" in line


# --- once per key --------------------------------------------------------------------------------------------------
def test_a_second_pass_a_restart_and_a_re_read_post_nothing_new(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.check(2)
    w.run(5)
    w.restart()
    w.run(6)
    w.ledger.set_cursor("watch:board", T0)          # the whole history read again
    w.ledger.set_cursor("watch:git", T0)
    w.run(7)
    assert len(w.verdicts()) == 1 and len(w.cloud.made) == 1


def test_a_new_head_or_a_new_recheck_runs_again_on_the_same_box(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.check(2)
    w.forge.changes[0]["sha"] = SHA2
    w.check(5)
    assert [t.split(" at ")[0] for t in w.verdicts()] == ["Verified on box: pass (exit 0) for wx/api@111111111111",
                                                         "Verified on box: pass (exit 0) for wx/api@222222222222"]
    w.board.held.append(edited(8, verify="true", recheck="1"))
    w.check(9)
    assert len(w.verdicts()) == 3 and len(w.cloud.made) == 1
    log = w.cloud.docker_log("fake-1")
    verbs = ["down" if "down" in a else "up" if "up" in a else a[1] for a in log]
    assert verbs == ["version", "up", "down", "up", "down", "up"]          # each check starts clean
    assert all(a[-3:] == ["down", "--volumes", "--remove-orphans"] for a in log if "down" in a)


def test_a_change_that_names_its_issue_only_in_its_description_gets_no_box(tmp_path, pol):
    c = dict(change(), issue_from="body")
    w = world(tmp_path, pol, changes=[c], verify="true")
    assert w.run(2).created == 0 and w.board.posted == []


# --- setup failures ----------------------------------------------------------------------------------------------
def test_services_that_never_become_healthy_post_one_line_no_fail_and_are_tried_again_up_to_three_times(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.cloud.behaviour["compose_exit"] = 1
    res = w.check(2)
    assert res.setup and w.verdicts() == []
    [(_, line)] = w.board.posted
    assert line.startswith("No box verdict yet for wx/api@111111111111: the services did not become healthy")
    assert "FAIL" not in line.replace("This is not a FAIL", "")
    w.run(10)                                       # under RETRY_AFTER: not yet
    w.check(14)
    assert len(w.board.posted) == 1                 # the second try says nothing new
    w.check(25)
    w.run(40)                                       # three tries were made: it waits for a new head or recheck
    [row] = w.box_rows()
    setups = [t for t in w.ledger.transitions(row.id) if t.rule == "minter.setup"]
    assert len(setups) == 3
    ups = [a for b in w.cloud.made for a in w.cloud.docker_log(b) if "up" in a]
    assert len(ups) == 3
    w.cloud.behaviour["compose_exit"] = 0
    w.board.held.append(edited(41, verify="true", recheck="again"))
    w.check(42)
    assert len(w.verdicts()) == 1


@pytest.mark.parametrize("how", ["blank", "aged"])
def test_a_checks_setup_tries_are_read_from_their_data_and_a_ledger_from_before_reads_alike(tmp_path, pol, how):
    """STK-3335: a setup try carries its check's key and its number as data. After three, no fourth is made, with no
    value in any event id, or from the same ledger made old and migrated."""
    w = world(tmp_path, pol, verify="true")
    w.cloud.behaviour["compose_exit"] = 1
    for n in (2, 14, 25):
        w.check(n)
    want = minter.wanted(change(), w.ledger)
    tries = minter._setups(want, w.box_rows(), w.ledger)
    assert [t.data for t in tries] == [{"key": want.key, "n": n} for n in (1, 2, 3)]
    w.ledger = blanked(w.ledger, tmp_path / "copy.db") if how == "blank" else aged(w.ledger, tmp_path / "copy.db")
    assert [(t.at, t.data["key"], t.data["n"]) for t in minter._setups(want, w.box_rows(), w.ledger)] == \
        [(t.at, want.key, n) for t, n in zip(tries, (1, 2, 3))]
    w.cloud.behaviour["compose_exit"] = 0
    w.check(40)                                     # three tries were made: none more, and no verdict
    assert len(minter._setups(want, w.box_rows(), w.ledger)) == 3 and w.verdicts() == []
    assert len([a for b in w.cloud.made for a in w.cloud.docker_log(b) if "up" in a]) == 3


def test_a_check_that_gives_up_says_no_verdict_will_come_and_how_to_run_it_again(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.cloud.behaviour["compose_exit"] = 1
    for n in (2, 14, 25):
        w.check(n)
    first, last = (t for _, t in w.board.posted)
    assert "Mandately tries again on a later pass, up to 3 times" in first
    assert last.startswith("No box verdict will come for wx/api@111111111111: the services did not become healthy")
    assert "the last of 3 tries" in last and "push a new commit, or give `recheck` a new value" in last
    assert "FAIL" not in last.replace("this is not a FAIL", "")
    w.check(40)
    assert len(w.board.posted) == 2


def test_a_head_that_moved_during_the_check_gives_no_verdict_for_the_old_commit(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.run(2)
    w.run(3)                                        # the check of SHA1 starts
    w.forge.changes[0]["sha"] = SHA2                # and the change moves before its result is read
    w.cloud.settle()
    res = w.run(4)
    assert "the change moved to 222222222222 during the check of wx/api@111111111111" in res.setup[0]
    assert res.started == 1 and w.verdicts() == []
    w.cloud.settle()
    w.run(5)
    [moved, verdict] = [t for _, t in w.board.posted]
    assert moved == ("No box verdict for wx/api@111111111111: the change moved to 222222222222 during the check. "
                     "This is not a FAIL. Mandately checks wx/api@222222222222 instead.")
    assert verdict.startswith("Verified on box: pass (exit 0) for wx/api@222222222222")
    assert len(w.cloud.made) == 1


def alive(pid: int) -> bool:
    """The process runs: it is there and not a zombie waiting to be reaped."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (FileNotFoundError, ProcessLookupError):
        return False


@pytest.mark.skipif(not Path("/proc/self/environ").is_file(), reason="reads /proc, as a box's STOP does")
def test_stk_4944_a_replaced_check_leaves_no_process_of_its_own_on_the_box_not_even_one_in_a_session_of_its_own(
        tmp_path, pol):
    """STK-4944: a check whose commit moved is replaced, and STOP ends every process it started. A `setsid` child (as
    a team's harness starts its dev server) left its session, so killing the job's session left it running, holding
    its port, and the next check on that box failed setup."""
    pid = tmp_path / "child.pid"
    verify = (f"if [ -e {pid} ]; then true; else "
              f"setsid bash -c 'echo $$ > {pid}.new && mv {pid}.new {pid} && exec sleep 300' </dev/null >/dev/null "
              "2>&1 & sleep 300; fi")
    w = world(tmp_path, pol, verify=verify)
    w.run(2)
    w.run(3)                                        # the check of SHA1 starts, and its child a session of its own
    for _ in range(200):                            # an environment reads empty for a moment while its process execs
        if pid.is_file() and Path(f"/proc/{int(pid.read_text())}/environ").read_bytes():
            break
        time.sleep(0.05)
    child = int(pid.read_text())
    try:
        assert alive(child)
        assert "MANDATELY_BOX_CHECK=" in Path(f"/proc/{child}/environ").read_text(errors="replace")
        w.forge.changes[0]["sha"] = SHA2            # the change moves while it runs
        res = w.run(4)                              # the check of SHA1 is replaced: STOP, then SHA2's starts
        assert "the change moved to 222222222222" in res.setup[0] and res.started == 1
        for _ in range(100):
            if not alive(child):
                break
            time.sleep(0.05)
        assert not alive(child)
        w.cloud.settle()
        w.run(5)
        assert w.verdicts()[0].startswith("Verified on box: pass (exit 0) for wx/api@222222222222")
    finally:
        if alive(child):
            os.kill(child, signal.SIGKILL)


def test_stop_ends_every_process_that_carries_the_box_checks_token_and_nothing_else(tmp_path):
    """STOP's sweep (STK-4944): a process whose environment holds MANDATELY_BOX_CHECK with the token job.mark names
    goes; a process without it, such as a box's own service, and one with another check's token stay. The mark goes
    too."""
    def start(**env: str) -> subprocess.Popen:
        clean = {k: v for k, v in os.environ.items() if k != minter.MARK}
        return subprocess.Popen(["sleep", "300"], env={**clean, **env}, cwd=tmp_path, start_new_session=True)
    (tmp_path / "job.mark").write_text("0a1b2c3d4e5f\n")
    marked, other, elsewhere = start(MANDATELY_BOX_CHECK="0a1b2c3d4e5f"), start(), start(MANDATELY_BOX_CHECK="0a1b2c")
    try:
        r = subprocess.run(["bash", "-c", minter.STOP], cwd=tmp_path, capture_output=True, text=True, timeout=30,
                           env={k: v for k, v in os.environ.items() if k != minter.MARK})
        assert r.returncode == 0, r.stdout + r.stderr
        assert marked.wait(timeout=10) == -signal.SIGKILL
        assert other.poll() is None and elsewhere.poll() is None
        assert not (tmp_path / "job.mark").exists()
    finally:
        for p in (marked, other, elsewhere):
            p.kill()
            p.wait()


# --- a pass carries over a clean update (STK-3339) -------------------------------------------------------------------
SHA3 = "3" * 40
APP = [{"path": "app.py", "status": "modified", "sha": "a" * 40}]        # the change's own file, as the forge lists it
EDITED = [{"path": "app.py", "status": "modified", "sha": "b" * 40}]     # the same file with other content


def updated(tmp_path, pol, own=None, cfg=None, **meta) -> World:
    """A change whose own files the forge lists at each head: by default the same at SHA1, SHA2 and SHA3, as when only
    main moved under it."""
    c = dict(change(), own=own or {SHA1: APP, SHA2: APP, SHA3: APP})
    return world(tmp_path, pol, changes=[c], cfg=cfg, **meta)


def ups(w: World) -> int:
    return sum(1 for b in w.cloud.made for a in w.cloud.docker_log(b) if "up" in a)


def test_a_pass_carries_over_a_clean_update_and_runs_no_second_check(tmp_path, pol):
    w = updated(tmp_path, pol, verify="./check.sh")
    w.check(2)
    w.forge.changes[0]["sha"] = SHA2                # brought up to date with main: its own files are the same
    res = w.run(5)
    assert (res.passed, res.carried, res.started, res.created) == (1, [REF], 0, 0)
    first, carried = w.verdicts()
    assert carried == ("Verified on box: pass (exit 0) for wx/api@222222222222 at 7 December 2026 09:05 UTC\n\n"
                       "Carried over from 111111111111: the check ran at that commit, and what a box check reads of this "
                       "change is the same at 222222222222. Its output and files are on the verdict for "
                       "wx/api@111111111111.\n")
    assert first.startswith("Verified on box: pass (exit 0) for wx/api@111111111111")
    assert ups(w) == 1
    c = {"ref": REF, "repo": "wx/api", "sha": SHA2, "issue": "WX-7"}
    assert minter.verdict_of(c, w.ledger)[1] is True
    w.run(6)
    assert len(w.verdicts()) == 2                   # once
    w.forge.changes[0]["sha"] = SHA3                # and again: it still names the commit the check ran at
    w.run(7)
    assert "Carried over from 111111111111" in w.verdicts()[2] and ups(w) == 1
    assert minter.verdict_of({**c, "sha": SHA3}, w.ledger)[1] is True


@pytest.mark.parametrize("how", ["own file", "verify", "recheck", "fail", "no files", "off"])
def test_a_pass_does_not_carry_when_the_change_or_its_ask_moved_or_it_failed(tmp_path, pol, how):
    own = {SHA1: APP, SHA2: EDITED} if how == "own file" else {SHA1: APP} if how == "no files" else None
    cfg = boxes.Settings(carry=False) if how == "off" else None
    w = updated(tmp_path, pol, own=own, cfg=cfg, verify="exit 3" if how == "fail" else "true")
    w.check(2)
    w.forge.changes[0]["sha"] = SHA2
    if how == "verify":
        w.board.held.append(edited(4, verify="true && true"))
    if how == "recheck":
        w.board.held.append(edited(4, verify="true", recheck="1"))
    res = w.check(5)
    assert res.carried == [] and res.started == 1 and ups(w) == 2
    assert not any("Carried over" in t for t in w.verdicts())
    assert w.verdicts()[1].startswith("Verified on box: ")
    assert "for wx/api@222222222222" in w.verdicts()[1].splitlines()[0]


# classes.yml `built` (STK-4594): the app built from ui/ and committed, its bundle named by its content
BUILT_AT = {k: APP + [{"path": f"app/search-{k[0]}.js", "status": "added", "sha": k[0] * 40}] for k in (SHA1, SHA2)}


def built_pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-claude]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "built:\n  - {name: app, paths: ['wx/api:app/*'], "
                                   "from: ['wx/api:ui/*'], build: cd ui && npm run build, check: make check}\n")
    return policy.load(d)


@pytest.mark.parametrize("how", ["rebuilt", "unread", "source", "fail", "no row"])
def test_stk_4594_a_pass_carries_over_a_head_whose_change_differs_only_in_its_built_files_or_ones_no_check_reads(
        tmp_path, pol, how):
    """mandately#534 and #571: a merge of main that rebuilt a committed app gave its change new built files, and its box
    check ran again. A file a `built` row names is left out of the change's own files (core.minter `own_of`), so the
    pass carries; a moved source, or a FAIL, never does; without the row, the rebuilt files are the change's own. So is
    a file `cloud.unboxed` names (a merge of main had changed two doc pages the change edits too, and a 75 minute
    check ran again), but a change of such files alone is read whole: its issue asked that check."""
    unread = ruled(tmp_path / "unread", '  unboxed: ["app/*", "!app/read-*"]\n') if how == "unread" else None
    rules = pol if how == "no row" else unread or built_pol(tmp_path / "rules")
    own = {**BUILT_AT, SHA2: EDITED + BUILT_AT[SHA2][1:]} if how == "source" else BUILT_AT
    w = updated(tmp_path, rules, own=own, verify="exit 3" if how == "fail" else "./check.sh")
    w.check(2)
    w.forge.changes[0]["sha"] = SHA2                # main merged in: the app rebuilt with new bytes
    res = w.check(5)
    if how in ("rebuilt", "unread"):
        assert (res.passed, res.carried, res.started) == (1, [REF], 0) and ups(w) == 1
        assert "Carried over from 111111111111" in w.verdicts()[1]
    else:
        assert res.carried == [] and res.started == 1 and ups(w) == 2
        assert not any("Carried over" in t for t in w.verdicts())
    at = {k: {"repo": "wx/api", "files": BUILT_AT[k], "paths": ["app.py"]} for k in (SHA1, SHA2)}
    assert (minter.own_of(at[SHA1], rules) == minter.own_of(at[SHA2], rules)) is (how != "no row")
    if unread:
        read, alone = ({k: {"repo": "wx/api", "files": files(k), "paths": [f["path"] for f in files(k)]}
                        for k in (SHA1, SHA2)}
                       for files in (lambda k: APP + [{**BUILT_AT[k][1], "path": "app/read-me"}], lambda k: BUILT_AT[k][1:]))
        assert minter.own_of(read[SHA1], rules) != minter.own_of(read[SHA2], rules)       # a `!` entry: a check reads it
        assert minter.own_of(alone[SHA1], rules) != minter.own_of(alone[SHA2], rules)


def test_a_check_running_when_the_head_moves_cleanly_gives_its_verdict_to_the_new_head(tmp_path, pol):
    w = updated(tmp_path, pol, verify="./check.sh")
    w.run(2)
    w.run(3)                                        # the check of SHA1 starts
    w.forge.changes[0]["sha"] = SHA2                # brought up to date while it runs
    w.cloud.settle()
    res = w.run(4)
    assert (res.passed, res.carried, res.started, res.setup) == (1, [REF], 0, [])
    [(_, text)] = w.board.posted                    # no line saying it moved
    assert text.splitlines()[:3] == [
        "Verified on box: pass (exit 0) for wx/api@222222222222 at 7 December 2026 09:04 UTC", "",
        "Carried over from 111111111111: the check ran at that commit, and what a box check reads of this change is the "
        "same at 222222222222."]
    assert "`check/report.txt`" in text             # the check's own output and files
    assert minter.verdict_of({"ref": REF, "repo": "wx/api", "sha": SHA2, "issue": "WX-7"}, w.ledger)[1] is True
    [row] = w.box_rows()
    assert row.data["job"] is None and row.data["verdict"]["ran"] == SHA1 and row.data["verdict"]["sha"] == SHA2
    w.run(5)
    assert ups(w) == 1 and len(w.board.posted) == 1


def test_a_check_running_when_the_head_moves_cleanly_that_fails_is_the_old_commits_and_the_new_head_runs(tmp_path,
                                                                                                         pol):
    w = updated(tmp_path, pol, verify="exit 3")
    w.run(2)
    w.run(3)
    w.forge.changes[0]["sha"] = SHA2
    w.cloud.settle()
    res = w.run(4)
    assert (res.failed, res.carried) == (1, [])
    [fail] = w.verdicts()
    assert fail.startswith("Verified on box: FAIL (exit 3) for wx/api@111111111111") and "Carried over" not in fail
    c = {"ref": REF, "repo": "wx/api", "sha": SHA2, "issue": "WX-7"}
    assert minter.verdict_of(c, w.ledger)[1] is None
    w.check(5)
    assert w.verdicts()[1].startswith("Verified on box: FAIL (exit 3) for wx/api@222222222222") and ups(w) == 2
    assert minter.verdict_of(c, w.ledger)[1] is False


@pytest.mark.parametrize("off", [False, True])
def test_a_head_that_moved_its_own_files_during_the_check_or_with_carry_off_keeps_the_moved_line(tmp_path, pol, off):
    w = updated(tmp_path, pol, own=None if off else {SHA1: APP, SHA2: EDITED},
                cfg=boxes.Settings(carry=False) if off else None, verify="true")
    w.run(2)
    w.run(3)
    w.forge.changes[0]["sha"] = SHA2
    w.cloud.settle()
    res = w.run(4)
    assert res.carried == [] and res.started == 1
    assert w.board.posted[0][1].startswith("No box verdict for wx/api@111111111111: the change moved to 222222222222")


# --- a runtime commit of main's files is a clean update (STK-4049) ----------------------------------------------------
MAIN = "9" * 40
ECHO = {"path": ".mandately/README.md", "status": "modified", "sha": "e" * 40}     # main's file, as main's tip holds it


class EchoForge(Forge):
    """A forge that reads its default branch's tip (MAIN) and says which of a change's files equal it there."""
    capabilities = frozenset({"tree", "same_as_base", "main_checks"})

    def main_checks(self, repo):
        return {"sha": MAIN, "checks": {}}

    def same_as_base(self, repo, sha, base, files, paths=()):
        return [ECHO["path"] for f in files if base == MAIN and f == ECHO]


class CheckingEchoForge(EchoForge):
    """An EchoForge that takes the merge check, so the watch reads each change as the merge check does."""
    writes = True

    def check(self, repo, sha, verdict, summary):
        pass


def parted(tmp_path, pol, **meta) -> World:
    """WX-7's check names WX-8's part and WX-9's: WX-8's change touched `app.py`, as this change does, and WX-9's
    `other.py`, so WX-9's part is left out at the head (`apart`). Its forge takes the merge check and says which files
    equal main's tip."""
    w = world(tmp_path, pol, verify="./check.sh", verify_with="WX-8, WX-9", **meta)
    w.forge = CheckingEchoForge(w.forge.changes, w.forge.trees)
    w.board.held.extend([issue("WX-8", verify="echo eight"), issue("WX-9", verify="echo nine")])
    for n, key, path in ((1, "WX-8", "app.py"), (2, "WX-9", "other.py")):
        w.ledger.put(Row(id=f"git:wx/api#{n}", kind="land", state="merged", opened=T0, updated=T0,
                         data={"repo": "wx/api", "paths": [path], "issue": key}))
    return w


def test_stk_5021_health_finds_the_setup_failure_and_the_held_merge_of_a_check_with_a_part_left_out(tmp_path, pol):
    """Conductor's review of STK-5021 (1a): health read an open change's row without its paths, so it kept every part,
    looked up a key no check ran, and found neither the failed setup (`box_setup`) nor the merge held on it
    (`held_merges`). The watch keeps the paths the merge check read on the row (`keep_seen`), and health reads the
    Minter's key from them (`at_row`)."""
    w = parted(tmp_path, pol)
    w.cloud.boot = 10 ** 6
    n = 2
    while not any("the last of 3 tries" in t for _, t in w.board.posted):
        w.run(n)
        n += 5
        assert n < 200
    row = w.ledger.get(f"git:{REF}")
    assert row.data["seen"] == {"sha": SHA1, "paths": ["app.py"], "listed": 0}
    want = minter.wanted(minter.at_row(row), w.ledger, pol)
    assert (want.names, want.left) == (["WX-7", "WX-8"], ("WX-9",))
    assert minter.gave_up(want, w.ledger) and minter.verdict_for(want, w.ledger) is None
    [found] = [f for f in health._boxes_unready(pol, w.ledger, mins(n)) if f.kind == "box_setup"]
    assert found.units == [f"git:{REF}"] and found.data["boxes"][0]["gave_up"] is True
    [held] = [f for f in health._changes(pol, w.ledger, mins(n)) if f.kind == "held_merges"]
    assert held.units == [f"git:{REF}"]


@pytest.mark.parametrize("more, names", [(0, ["WX-7", "WX-8"]), (minter.LISTED_AT_MOST - 2, ["WX-7", "WX-8", "WX-9"])])
def test_stk_5021_the_minter_and_the_merge_check_leave_out_the_same_parts_of_a_list_that_may_be_cut(tmp_path, pol,
                                                                                                   more, names):
    """Conductor's review of STK-5021 (1b): the merge check read no file count, so for a change whose forge listed
    LISTED_AT_MOST files it left WX-9's part out while the Minter kept every part, and waited for a key that never
    came. The count is the forge's, before main's copies are taken out (`net` keeps it as `listed`): 3000 listed with
    one copy of main is still a list that may be cut. Both read one key, and the merge check finds the pass."""
    w = parted(tmp_path, pol)
    filler = [{"path": f"f{i}.py", "status": "added", "sha": "c" * 40} for i in range(more)]
    w.forge.changes[0]["own"] = {SHA1: APP + [ECHO] + filler}
    res = w.check(2)
    assert (res.passed, res.failed) == (1, 0)
    [text] = w.verdicts()
    assert f"Its parts, each run once, one after another: {', '.join(names)}." in text
    w.run(6)
    row = w.ledger.get(f"git:{REF}")
    assert row.data["seen"]["listed"] == 2 + more
    want, verdict = minter.verdict_of(minter.at_row(row), w.ledger, pol)
    assert row.data["judged"]["box"] == {"asked": True, "verify": "./check.sh", "shots": None, "parts": names,
                                         "verdict": "pass", "key": want.key}
    assert (want.names, verdict) == (names, True)


def echoed(tmp_path, pol, forge_cls=EchoForge, **meta) -> World:
    """STK-4028's fbcd343b9: the runtime's commit at SHA2 copied main's newer file onto the branch, equal to main's."""
    w = updated(tmp_path, pol, own={SHA1: APP, SHA2: APP + [ECHO], SHA3: APP + [{**ECHO, "sha": "f" * 40}]}, **meta)
    w.forge = forge_cls(w.forge.changes, w.forge.trees)
    return w


@pytest.mark.parametrize("forge_cls", [EchoForge, Forge])
def test_a_head_that_only_adds_mains_files_keeps_its_running_check_and_says_no_box_verdict_line(tmp_path, pol,
                                                                                                forge_cls):
    """STK-4049: on STK-4028 such a head dropped the check at ebfda73 ("No box verdict for ebfda73d838f: the change
    moved to fbcd343b9949 during the check"). A file main's tip holds as it is is no file of the change's own, so the
    head is a clean update and the running check gives it its verdict. A forge that cannot say which files equal main's
    tip reads the change whole, as before."""
    w = echoed(tmp_path, pol, forge_cls, verify="./check.sh")
    w.run(2)
    w.run(3)                                        # the check of SHA1 starts
    w.forge.changes[0]["sha"] = SHA2                # the runtime's commit of main's file, while it runs
    w.cloud.settle()
    res = w.run(4)
    if forge_cls is Forge:
        assert res.carried == [] and res.started == 1
        assert w.board.posted[0][1].startswith("No box verdict for wx/api@111111111111: the change moved to 2222")
        return
    assert (res.passed, res.carried, res.started, res.setup, res.errors) == (1, [REF], 0, [], [])
    [(_, text)] = w.board.posted
    assert not any("No box verdict" in t for _, t in w.board.posted)
    assert text.startswith("Verified on box: pass (exit 0) for wx/api@222222222222") and "Carried over from 1111" in text
    assert minter.verdict_of({"ref": REF, "repo": "wx/api", "sha": SHA2, "issue": "WX-7"}, w.ledger)[1] is True
    assert ups(w) == 1

    w.forge.changes[0]["sha"] = SHA3                # a copy of that path that differs from main's is the change's own
    w.forge.trees[SHA3] = dict(TREE)
    w.check(5)
    assert ups(w) == 2 and "for wx/api@333333333333" in w.verdicts()[-1].splitlines()[0]


def test_net_leaves_out_the_files_mains_tip_holds_and_reads_whole_without_the_tip():
    c = {"ref": REF, "repo": "wx/api", "sha": SHA2, "files": APP + [ECHO], "paths": ["app.py", ECHO["path"]]}
    f = EchoForge([], {})
    got = minter.net(f, c, MAIN)
    assert got["files"] == APP and got["paths"] == ["app.py"] and got["same_as_base"] == [ECHO["path"]]
    assert minter.own_of(got) == minter.own_of({"files": APP, "paths": ["app.py"]})
    assert minter.net(f, c, None) is c and minter.net(Forge([], {}), c, MAIN) is c


def test_own_of_reads_each_file_its_status_its_blob_and_a_renamed_files_earlier_path():
    c = {"files": APP, "paths": ["app.py"]}
    assert minter.own_of(c) == minter.own_of({"files": list(APP), "paths": ["app.py"]}) is not None
    assert minter.own_of({**c, "files": EDITED}) != minter.own_of(c)
    renamed = [{"path": "app.py", "status": "renamed", "sha": "a" * 40}]
    assert minter.own_of({"files": renamed, "paths": ["app.py", "old.py"]}) != minter.own_of(
        {"files": renamed, "paths": ["app.py", "other.py"]})
    assert minter.own_of({"files": [{"path": "gone.py", "status": "removed", "sha": None}]}) is not None
    for files in (None, [], [{"path": "app.py", "status": "modified"}],
                  [{"path": f"f{i}", "status": "added", "sha": "c" * 40} for i in range(minter.LISTED_AT_MOST)]):
        assert minter.own_of({"files": files}) is None


def test_carry_is_on_unless_the_team_turns_it_off():
    assert boxes.Settings().carry is True
    assert boxes.settings({"carry": False})[0] == boxes.Settings(carry=False)
    with pytest.raises(ValueError, match=re.escape("`cloud.carry` is true or false")):
        boxes.settings({"carry": "no"})


def test_a_lost_box_gives_no_verdict_and_a_later_pass_starts_another(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.check(2)
    w.cloud.made["fake-1"]["deleted"] = True        # gone outside Mandately
    w.forge.changes[0]["sha"] = SHA2
    res = w.run(5)
    assert "the box was lost" in res.setup[0]
    assert [r.state for r in w.box_rows()] == ["lost"]
    w.check(16)
    assert [r.state for r in w.box_rows()] == ["lost", "up"] and len(w.verdicts()) == 2


COMPOSE_REFUSALS = [
    ("services:\n  web:\n    image: x\n    networks: [shared]\nnetworks:\n  shared: {external: true}\n",
     "compose.yml: service web, `networks.shared.external`"),
    ("services:\n  db:\n    image: x\n    volumes: [data:/var]\nvolumes:\n  data: {external: true}\n",
     "compose.yml: service db, `volumes.data.external`"),
    ("services:\n  web:\n    image: x\n    configs: [site]\nconfigs:\n  site: {external: true}\n",
     "compose.yml: service web, `configs.site.external`"),
    ("services:\n  web:\n    image: x\n    env_file: .env.local\n", "compose.yml: service web, `env_file`: .env.local"),
    ("services:\n  web:\n    image: x\n    env_file: [{path: .env.local, required: false}]\n    secrets: [key]\n",
     "compose.yml: service web, `secrets`"),
    ("services:\n  web:\n    image: x\n    secrets: [key]\nsecrets:\n  key: {file: key.txt}\n",
     "compose.yml: service web, `secrets.key`"),
    ("services:\n  web:\n    image: x\n    network_mode: host\n", "compose.yml: service web, `network_mode: host`"),
    ("services: {}\n", "compose.yml: `services` lists no service"),
    # what the template cannot read is refused, never passed through
    ("include: [../shared/compose.yml]\nservices:\n  web: {image: x}\n",
     "compose.yml: `include`: ../shared/compose.yml: Mandately reads one compose file"),
    ("services:\n  web:\n    extends: {file: base.yml, service: app}\n",
     "compose.yml: service web, `extends.file`: base.yml: Mandately reads one compose file"),
    ("services:\n  web:\n    extends: app\n", "compose.yml: service web, `extends`: compose.yml has no service app"),
    ("services:\n  a: {extends: b}\n  b: {extends: a}\n", "compose.yml: service b, `extends`: the services extend each other (a -> b -> a)"),
    ("services:\n  base:\n    image: x\n    secrets: [key]\n  web: {extends: base}\n",
     "compose.yml: service base, `secrets`"),
    ('services:\n  web:\n    image: x\n    ports: ["${WEB_PORT}:80"]\n',
     "compose.yml: service web, `ports`: ':80' is not a port Mandately can read. `WEB_PORT` is not set: give it a "
     "default, like ${WEB_PORT:-8080}"),
    ('services:\n  web:\n    image: x\n    ports: ["web:80"]\n',
     "compose.yml: service web, `ports`: 'web:80' is not a port Mandately can read. Write it as"),
    ('services:\n  web:\n    image: x\n    ports: [{target: 80, published: "${P:-x}"}]\n',
     "compose.yml: service web, `ports`: `published` is 'x', which is not a port"),
    ("services:\n  web:\n    image: x\n    environment: {DB: '${DB_URL:?set it}'}\n",
     "compose.yml: service web, `environment`: `DB_URL` is required (`${DB_URL:?set it}`) and not set"),
    ("services:\n  web:\n    image: x\n    command: echo $1\n",
     "compose.yml: service web, `command`: `$1` in 'echo $1' is not a variable. Write a lone $ as $$"),
    ("services:\n  web:\n    image: x\n    command: 'echo ${HOME'\n",
     "compose.yml: service web, `command`: `${HOME` has no closing brace"),
    # a name the template writes must be text, and the file is read within fixed bounds (STK-2690 review)
    ('services: {1: {image: n, ports: ["80:80"]}}\n',
     "compose.yml: `services.1`: YAML reads this service name as a number, and a name is text. Put it in quotes"),
    ("services:\n  web: {image: x}\nnetworks: {true: {}}\n", "compose.yml: `networks.True`: YAML reads this network"),
    ("services:\n  web: {image: x}\nvolumes: {~: {}}\n", "compose.yml: `volumes`: a volume has no name"),
    ("services:\n  web: {image: x}\nx-deep: " + "[" * 60 + "]" * 60 + "\n",
     "compose.yml: `x-deep.0.0`: it nests deeper than the 50 levels Mandately reads"),
    ("[" * 5000 + "]" * 5000 + "\n", "compose.yml: it nests deeper than the 50 levels Mandately reads"),
    ("services:\n  web:\n    image: x\n    command: '" + "${A:-" * 12 + "x" + "}" * 12 + "'\n",
     "compose.yml: service web, `command`: `${...}` nests inside `${...}` more than 10 deep"),
]


@pytest.mark.parametrize("text,names", COMPOSE_REFUSALS)
def test_each_refusal_names_its_file_service_and_key(text, names):
    with pytest.raises(boxes.Refused) as e:
        boxes.template("compose.yml", files(compose_yml=text), boxes.Settings())
    assert str(e.value).startswith(names)


def billion_laughs(levels: int = 9) -> str:
    """The alias bomb: each anchor nine aliases of the one before, 9 ** 9 values once expanded, a kilobyte of YAML."""
    lines = ['x-a: &a ["lol", "lol", "lol", "lol", "lol", "lol", "lol", "lol", "lol"]']
    names = "abcdefghijklmnopqrstuvwxyz"
    for i in range(1, levels):
        lines.append(f"x-{names[i]}: &{names[i]} [" + ", ".join([f"*{names[i - 1]}"] * 9) + "]")
    return "\n".join(lines) + f"\nservices:\n  web:\n    image: x\n    environment: *{names[levels - 1]}\n"


def test_a_compose_file_past_the_size_bound_is_refused_before_it_is_read():
    text = "x-pad: '" + "x" * 300_000 + "'\nservices:\n  web: {image: x}\n"
    with pytest.raises(boxes.Refused, match=r"^compose.yml: 300,038 bytes, over the 256,000 Mandately reads"):
        boxes.template("compose.yml", files(compose_yml=text), boxes.Settings())


def test_an_alias_bomb_is_refused_in_under_a_second():
    start = time.monotonic()
    with pytest.raises(boxes.Refused) as e:
        boxes.template("compose.yml", files(compose_yml=billion_laughs()), boxes.Settings())
    assert time.monotonic() - start < 1
    assert str(e.value).startswith("compose.yml: service web, `environment`: with its aliases expanded, the file holds "
                                   f"over {boxes.MAX_VALUES:,} values")
    few = billion_laughs(3)                         # 729 values: aliases within the bound are read as Compose does
    assert boxes.template("compose.yml", files(compose_yml=few), boxes.Settings()).services == ("web",)


def test_a_service_name_that_is_not_text_gives_one_refusal_line_and_the_pass_goes_on(tmp_path, pol):
    tree = dict(TREE, **{"compose.yml": 'services: {1: {image: n, ports: ["80:80"]}}\n'})
    w = world(tmp_path, pol, tree=tree, verify="true")
    res = w.check(2)
    assert res.errors == [] and w.cloud.made == {}
    [(_, line)] = w.board.posted
    assert line.startswith("No box verdict yet for wx/api@111111111111: compose.yml: `services.1`: YAML reads this "
                           "service name as a number")
    assert w.ledger.cursor("watch:board") == mins(4) and w.ledger.cursor("watch:git") == mins(4)


def two_changes(tmp_path, pol) -> World:
    board = Board([issue("WX-7", verify="true"), issue("WX-8", verify="true")])
    forge = Forge([change(5, "WX-7"), change(6, "WX-8", SHA2)], {SHA1: dict(TREE), SHA2: dict(TREE)})
    return World(tmp_path, pol, board, forge)


def test_an_unexpected_error_in_one_changes_check_is_a_setup_failure_and_the_others_are_checked(tmp_path, pol,
                                                                                               monkeypatch):
    w = two_changes(tmp_path, pol)
    begin = minter._begin

    def broken(want, *a, **k):
        if want.ref == "wx/api#5":
            raise TypeError("'<' not supported between instances of 'int' and 'str'")
        return begin(want, *a, **k)
    monkeypatch.setattr(minter, "_begin", broken)
    res = w.check(2)
    why = "an error in Mandately itself (TypeError: '<' not supported between instances of 'int' and 'str')"
    assert res.errors == [f"wx/api#5: {why}"] and res.setup == [f"wx/api#5: {why}"]
    assert (res.passed, res.failed) == (1, 0)
    assert [t for i, t in w.board.posted if i == "WX-8"][0].startswith("Verified on box: pass (exit 0) for wx/api@2222")
    [line] = [t for i, t in w.board.posted if i == "WX-7"]
    assert line.startswith(f"No box verdict yet for wx/api@111111111111: {why}. This is not a FAIL.")
    [row] = [r for r in w.box_rows() if "git:wx/api#5" in r.refs]
    assert [t.rule for t in w.ledger.transitions(row.id)] == ["minter.planned", "minter.setup"]
    assert w.ledger.cursor("watch:board") == mins(4) and w.ledger.cursor("watch:git") == mins(4)
    for n in (14, 26):                              # each later try counts: the third is the last, and says so
        w.run(n)
    assert len([t for i, t in w.board.posted if i == "WX-7"]) == 2 and "No box verdict will come" in w.board.posted[-1][1]
    assert w.run(40).errors == []                   # three tries made: nothing more for that commit


def test_the_minters_pass_stopping_still_moves_the_watchs_cursors(tmp_path, pol, monkeypatch):
    w = world(tmp_path, pol, verify="true")

    def broken(*a, **k):
        raise RuntimeError("the ledger is locked")
    monkeypatch.setattr(minter, "run_once", broken)
    res = w.run(2)
    assert res.errors == ["the test boxes' pass stopped: the ledger is locked"]
    assert w.ledger.cursor("watch:board") == mins(2) and w.ledger.cursor("watch:git") == mins(2)
    assert w.last.recorded > 0


def test_a_refused_template_starts_no_box_and_posts_one_line(tmp_path, pol):
    tree = dict(TREE, **{"compose.yml": COMPOSE_REFUSALS[5][0]})
    w = world(tmp_path, pol, tree=tree, verify="true")
    res = w.check(2)
    assert res.created == 0 and w.cloud.made == {} and w.verdicts() == []
    [(_, line)] = w.board.posted
    assert "`secrets.key`: secrets never go to a test box" in line


def test_the_test_env_file_may_hold_no_secret_and_must_be_in_the_repository():
    cfg = boxes.Settings(env_file="test.env")
    tpl = boxes.template("compose.yml", files(compose_yml=COMPOSE, test_env="PORT=3000\nAPI_TOKEN=\n"), cfg)
    assert tpl.env_file == "test.env" and "--env-file test.env" in minter.up_script(tpl)
    with pytest.raises(boxes.Refused, match=r"^test.env: line 2, `API_TOKEN`"):
        boxes.template("compose.yml", files(compose_yml=COMPOSE, test_env="PORT=3000\nAPI_TOKEN=abc123\n"), cfg)
    with pytest.raises(boxes.Refused, match=r"`cloud.env_file` names test.env"):
        boxes.template("compose.yml", files(compose_yml=COMPOSE), cfg)


# --- the template ------------------------------------------------------------------------------------------------
def test_the_same_compose_file_gives_the_same_template_byte_for_byte():
    one = boxes.template("compose.yml", files(compose_yml=COMPOSE), boxes.Settings())
    two = boxes.template("compose.yml", files(compose_yml=COMPOSE), boxes.Settings())
    assert one.text() == two.text() and one.hash == two.hash
    assert one.services == ("web", "db") and one.healthy == ("web",) and one.web == ("web", "3000", 3000)
    assert "# shots read: web:3000 on 127.0.0.1:3000" in one.text() and "--- override.yml" in one.text()
    other = boxes.template("compose.yml", files(compose_yml=COMPOSE.replace("3000:3000", "8080:3000")),
                           boxes.Settings())
    assert other.hash != one.hash


PORT_VAR = 'services:\n  web:\n    image: x\n    ports: ["${WEB_PORT:-8080}:80"]\n'


def test_compose_variables_are_read_as_compose_reads_them_from_the_env_file():
    tpl = boxes.template("compose.yml", files(compose_yml=PORT_VAR), boxes.Settings())
    assert '      - "127.0.0.1:8080:80/tcp"' in tpl.override and tpl.web == ("web", "80", 8080)
    tpl = boxes.template("compose.yml", files(compose_yml=PORT_VAR, test_env="WEB_PORT=9000 # the test port\n"),
                         boxes.Settings(env_file="test.env"))
    assert '"127.0.0.1:9000:80/tcp"' in tpl.override
    tpl = boxes.template("compose.yml", files(compose_yml=PORT_VAR, _env="export WEB_PORT='7000'\n"), boxes.Settings())
    assert '"127.0.0.1:7000:80/tcp"' in tpl.override           # Compose's own .env, beside the compose file
    unset_only = PORT_VAR.replace(":-8080", "-8080")
    assert boxes.template("compose.yml", files(compose_yml=unset_only), boxes.Settings()).web == ("web", "80", 8080)
    with pytest.raises(boxes.Refused, match="':80' is not a port"):     # set but empty: `-` keeps it empty
        boxes.template("compose.yml", files(compose_yml=unset_only, _env="WEB_PORT=\n"), boxes.Settings())
    plain = 'services:\n  web:\n    image: x\n    command: echo $$HOME ${A:+on} ${B:-${C:-deep}}\n    ports: [22:22]\n'
    tpl = boxes.template("compose.yml", files(compose_yml=plain, _env="A=1\n"), boxes.Settings())
    assert '"127.0.0.1:22:22/tcp"' in tpl.override              # YAML 1.2, as Compose reads it: not 1342
    assert boxes.dotenv('A=1\nB="${A}2"\nC=\'${A}\'\n# x\nD=4 # four\n') == {"A": "1", "B": "12", "C": "${A}",
                                                                             "D": "4"}


def test_a_service_that_extends_another_in_the_file_gets_its_ports_bound_to_loopback():
    text = ('services:\n  base:\n    image: x\n    ports: ["5000:5000"]\n'
            '  api:\n    extends: base\n    healthcheck: {test: [CMD, "true"]}\n'
            '  worker:\n    extends: {service: api}\n    ports: ["5001:5001"]\n')
    tpl = boxes.template("compose.yml", files(compose_yml=text), boxes.Settings())
    assert "  api:\n    ports: !override\n      - \"127.0.0.1:5000:5000/tcp\"" in tpl.override
    assert '  worker:\n    ports: !override\n      - "127.0.0.1:5000:5000/tcp"\n      - "127.0.0.1:5001:5001/tcp"' \
        in tpl.override
    assert tpl.services == ("base", "api", "worker") and tpl.healthy == ("api", "worker")


def test_the_compose_file_is_cloud_compose_else_the_first_of_the_usual_names():
    assert boxes.find_compose({"docker-compose.yml", "compose.yaml"}, boxes.Settings()) == "compose.yaml"
    assert boxes.find_compose({"deploy/test.yml"}, boxes.Settings(compose="./deploy/test.yml")) == "deploy/test.yml"
    with pytest.raises(boxes.Refused, match="no compose file at this commit"):
        boxes.find_compose({"app.py"}, boxes.Settings())
    with pytest.raises(boxes.Refused, match="`cloud.compose` names x.yml"):
        boxes.find_compose({"compose.yml"}, boxes.Settings(compose="x.yml"))


def test_cloud_web_names_the_port_the_shots_read():
    tpl = boxes.template("compose.yml", files(compose_yml=COMPOSE.replace('["5432"]', '["15432:5432"]')),
                         boxes.Settings(web="db:5432"))
    assert tpl.web == ("db", "5432", 15432)
    with pytest.raises(boxes.Refused, match="`cloud.web` names db:5432, which compose.yml does not publish"):
        boxes.template("compose.yml", files(compose_yml=COMPOSE), boxes.Settings(web="db:5432"))
    with pytest.raises(boxes.Refused, match="names service api"):
        boxes.template("compose.yml", files(compose_yml=COMPOSE), boxes.Settings(web="api:80"))


def test_the_settings_split_the_cores_keys_from_the_connections_and_name_a_wrong_one():
    cfg, rest = boxes.settings({"kind": "hetzner", "writes": True, "location": "fsn1", "idle_hours": 2,
                                "max_boxes": 1, "web": "web:3000"})
    assert cfg == boxes.Settings(web="web:3000", idle_hours=2.0, max_boxes=1)
    assert rest == {"kind": "hetzner", "writes": True, "location": "fsn1"}
    for bad, key in (({"idle_hours": 0}, "cloud.idle_hours"), ({"max_boxes": 1.5}, "cloud.max_boxes"),
                     ({"web": "web"}, "cloud.web"), ({"compose": 3}, "cloud.compose")):
        with pytest.raises(ValueError, match=key.replace(".", r"\.")):
            boxes.settings(bad)


@pytest.mark.parametrize("spec,want", [
    ("/", [boxes.Shot("/", "", (390, 768, 1280))]),
    ("/login#form .card @ 320, 1024; /about @ 768",
     [boxes.Shot("/login", "form .card", (320, 1024)), boxes.Shot("/about", "", (768,))]),
])
def test_the_shots_grammar(spec, want):
    assert boxes.parse_shots(spec) == want


@pytest.mark.parametrize("spec,why", [("login", "must start with a route"), ("/ @ 100", "from 200 to 4000"),
                                      ("/ @ wide", "not a number"), (" ; ", "names no page")])
def test_a_wrong_shots_value_names_its_part(spec, why):
    with pytest.raises(ValueError, match=why):
        boxes.parse_shots(spec)


# --- deleting ----------------------------------------------------------------------------------------------------
def test_a_box_is_deleted_when_idle_at_its_cap_and_when_its_change_merges(tmp_path, pol):
    w = world(tmp_path, pol, verify="true", cfg=boxes.Settings(idle_hours=1, max_hours=3))
    w.check(2)
    w.run(50)
    assert w.cloud.up() == ["fake-1"]
    res = w.run(4 + 61)                             # unused for over an hour
    assert res.deleted == 1 and w.cloud.up() == []
    [row] = w.box_rows()
    assert (row.state, row.outcome) == ("deleted", "deleted") and row.closed is not None
    assert "unused for 1 hour, past its limit of 1 hour" in list(w.ledger.transitions(row.id))[-1].reason

    w.board.held.append(edited(70, verify="true", recheck="1"))
    w.check(71)                                     # a new box for the new check
    for n in range(1, 4):                           # used every hour, so never idle
        w.board.held.append(edited(71 + 55 * n - 1, verify="true", recheck=str(n + 1)))
        w.check(71 + 55 * n)
    assert w.cloud.up() == ["fake-2"]
    w.run(71 + 181)                                 # three hours old: its cap
    last = w.box_rows()[-1]
    assert w.cloud.up() == [] and "up for 3 hours, its limit" in list(w.ledger.transitions(last.id))[-1].reason

    w.board.held.append(edited(260, verify="true", recheck="merge"))
    w.check(261)
    w.forge.changes[0]["closed"] = True
    w.run(264)
    assert w.cloud.up() == []
    last = w.box_rows()[-1]
    assert list(w.ledger.transitions(last.id))[-1].reason == f"Deleted box {last.data['name']}: {REF} merged or closed."


def test_a_check_still_running_keeps_its_box_from_counting_as_idle(tmp_path, pol):
    gate = tmp_path / "gate"
    w = world(tmp_path, pol, verify=f"while [ ! -f {gate} ]; do sleep 0.05; done",
              cfg=boxes.Settings(idle_hours=0.5))
    w.run(2)
    w.run(3)
    for n in range(10, 70, 10):                     # an hour of passes while it runs
        assert w.run(n).running == [REF]
    assert w.cloud.up() == ["fake-1"]
    # a pass reads only `done` while the check runs, and the job removes nothing a pass lists: a step's whole output
    # is kept outside out/job, so a file listed and then gone is no setup failure (STK-4795)
    assert [f for f in w.cloud.fetched if f.startswith("out/job/")] == []
    job, began = w.cloud.made["fake-1"]["dir"] / "out" / "job", time.monotonic()
    while not ((job / "step").is_file() and (job / "step").read_text().strip() == "verify"):
        assert time.monotonic() - began < 30, "verify did not start"
        time.sleep(0.05)
    assert sorted(p.name for p in job.iterdir()) == ["step", "up.exit", "up.out"]
    gate.touch()
    w.cloud.settle()
    w.run(70)
    assert len(w.verdicts()) == 1


def test_max_boxes_holds_and_a_waiting_change_gets_a_box_once_one_is_free(tmp_path, pol):
    changes = [change(5, "WX-7"), change(6, "WX-8"), change(7, "WX-9")]
    board = Board([issue("WX-7", verify="true"), issue("WX-8", verify="true"), issue("WX-9", verify="true")])
    w = World(tmp_path, pol, board, Forge(changes, {SHA1: dict(TREE)}), cfg=boxes.Settings(max_boxes=2))
    res = w.check(2)
    assert res.created == 2 and set(res.waiting) == {"wx/api#7"} and len(w.cloud.up()) == 2
    changes[0]["closed"] = True
    res = w.check(5)
    assert res.deleted == 1 and res.created == 1 and len(w.cloud.up()) == 2 and len(w.verdicts()) == 3


def test_a_free_box_goes_to_the_change_that_has_waited_longest(tmp_path, pol):
    """The forge lists the newest change first, so a full set of boxes passed over the older ones each time."""
    changes = [change(5, "WX-7"), change(6, "WX-8")]
    board = Board([issue(k, verify="true") for k in ("WX-7", "WX-8", "WX-9")])
    w = World(tmp_path, pol, board, Forge(changes, {SHA1: dict(TREE)}), cfg=boxes.Settings(max_boxes=1))
    assert set(w.check(2).waiting) == {"wx/api#6"}
    changes.insert(0, change(7, "WX-9"))
    assert set(w.check(3).waiting) == {"wx/api#6", "wx/api#7"}
    next(c for c in changes if c["number"] == 5)["closed"] = True
    assert set(w.check(5).waiting) == {"wx/api#7"}


def test_a_box_with_this_ledgers_label_and_no_open_row_is_deleted_and_another_teams_is_left(tmp_path, pol):
    w = world(tmp_path, pol)
    w.run(2)
    mine = w.cloud.create("left-over", "true", minter.labels(w.ledger, "box:old"))
    theirs = w.cloud.create("theirs", "true", {"mandately": "another-team"})
    res = w.run(3)
    assert res.deleted == 1 and w.cloud.up() == [theirs]
    row = w.ledger.get(f"box:orphan/{mine}")
    assert row is not None and row.state == "deleted"


def test_a_failed_delete_is_tried_again_every_pass_and_a_box_past_its_time_is_a_health_line(tmp_path, pol):
    w = world(tmp_path, pol, verify="true", cfg=boxes.Settings(idle_hours=1, max_hours=2))
    w.check(2)
    w.cloud.refuse_delete = 2
    late = 2 + 125
    res = w.run(late)
    assert res.deleted == 0 and res.errors and w.box_rows()[0].state == "deleting"
    found = {f.kind: f for f in health.check(pol, w.ledger, mins(late), mins(late) - timedelta(hours=24))}
    assert found["boxes"].units == [w.box_rows()[0].id] and found["boxes"].data["boxes"][0]["hours_over"] == 0.1
    w.run(late + 1)
    assert w.box_rows()[0].state == "deleting"
    w.run(late + 2)
    assert w.box_rows()[0].state == "deleted" and w.cloud.up() == []
    assert [t.to_state for t in w.ledger.transitions(w.box_rows()[0].id)].count("deleting") == 1
    assert "boxes" not in {f.kind for f in health.check(pol, w.ledger, mins(late + 3), mins(late))}


# --- posts the board refused -------------------------------------------------------------------------------------
def test_a_post_the_board_refused_is_tried_again_and_the_check_is_not_run_twice(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.board.refuse = 1
    res = w.check(2)
    assert res.errors and w.verdicts() == []
    w.run(5)
    assert len(w.verdicts()) == 1 and len([c for c in w.cloud.calls if c[0] == "run"]) == 2   # stop and start, once


def test_a_verdict_the_board_refused_with_files_is_posted_again_with_them(tmp_path, pol):
    w = world(tmp_path, pol, FilesBoard, shots="/ @ 390")
    w.board.refuse = 1
    w.check(2)
    assert w.verdicts() == [] and len(w.board.files) == 1           # tried once, refused
    w.run(5)
    [text] = w.verdicts()
    assert "Attached: `shots/01-390.png`" in text and list(w.board.files[-1]) == ["shots/01-390.png"]


def test_a_verdict_whose_files_are_gone_when_it_is_posted_again_says_they_were_not_attached(tmp_path, pol):
    w = world(tmp_path, pol, FilesBoard, shots="/ @ 390")
    w.board.refuse = 1
    w.check(2)
    w.cloud.made["fake-1"]["deleted"] = True        # the box, and its frames, are gone
    w.run(5)
    [text] = w.verdicts()
    assert len(w.board.files) == 1 and "Attached:" not in text
    [line] = [x for x in text.splitlines() if x.startswith("Not attached: ")]
    assert line.startswith("Not attached: `shots/01-390.png` (")
    assert line.endswith("). The board did not take them with the verdict, and the box no longer holds them.")



# --- the look kit's frames before and measures (STK-4844) -----------------------------------------------------------
TOKENS = '{"ink": {"value": "#111"}, "ground": {"value": "rgb(250, 250, 250)"}, "pine": "#1f5f4a"}'


class BaseForge(Forge):
    """A forge that names its base branch's tip (`main_checks`), whose files are MAIN's."""
    capabilities = frozenset({"tree", "main_checks"})

    def main_checks(self, repo):
        return {"sha": MAIN}


def looked(tmp_path, pol, visual: bool = True, before: bool = True) -> World:
    """WX-7 asks for shots, and its consent's `check: visual` asks a person's look (core.gate `visual`)."""
    board = FilesBoard([Event("board", "issue.created", mins(0), "WX-7", Actor(ANN, "Ann"),
                              {"status": "todo", "impact": "C", "title": "The search page",
                               "metadata": {"shots": "/ @ 390"},
                               **({"consent_block": "scope: wx/api:app.py\ncheck: visual"} if visual else {})},
                              id="g:WX-7")])
    tree = {**TREE, "design/tokens.json": TOKENS}
    forge = BaseForge([change()], {SHA1: tree, MAIN: {**TREE, "app.py": "print('before')\n"}})
    return World(tmp_path, pol, board, forge, cfg=boxes.Settings(before=before, tokens="design/tokens.json", grid=8))


def test_a_visual_changes_box_frames_its_base_first_and_the_verdict_carries_both_with_the_look_kits_data(tmp_path,
                                                                                                         pol):
    """With `cloud.before`, a visual change's shots are framed at its base commit first, then its head's, and the
    verdict carries both (`before/<name>`), says so, and keeps each frame's result for the look kit on the box row.
    The kit's plan holds the grid and the tokens file's colours."""
    w = looked(tmp_path, pol)
    res = w.check(2)
    assert (res.passed, res.failed) == (1, 0)
    [text] = w.verdicts()
    assert f"Frames before: 1 of the base commit {MAIN[:12]}, for the look." in text
    [got] = w.board.files
    assert list(got) == ["shots/01-390.png", "before/01-390.png"]
    box = w.cloud.made["fake-1"]["dir"]
    assert (box / "before" / "app.py").read_text() == "print('before')\n" and \
        (box / "repo" / "app.py").read_text() == "print('hi')\n"
    job = (box / "kit" / "job.sh").read_text()
    assert job.index("step before ") < job.index("step up ") < job.index("step shots ")
    plan = json.loads((box / "kit" / "shots.json").read_text())
    assert plan["look"] == {"grid": 8, "colors": [[17, 17, 17], [250, 250, 250], [31, 95, 74]]}
    assert (box / "kit" / "measure.js").read_text() == minter.MEASURE_JS
    [row] = w.box_rows()
    look = row.data["verdict"]["look"]
    assert look["files"] == ["shots/01-390.png", "before/01-390.png"]
    assert [f["file"] for f in look["frames"]] == ["01-390.png"] and look["before"]["sha"] == MAIN
    assert [f["file"] for f in look["before"]["frames"]] == ["01-390.png"]


@pytest.mark.parametrize("visual, before", [(False, True), (True, False)])
def test_a_change_no_look_is_asked_of_or_a_team_without_cloud_before_frames_no_base(tmp_path, pol, visual, before):
    w = looked(tmp_path, pol, visual=visual, before=before)
    w.check(2)
    [text] = w.verdicts()
    assert "Frames before" not in text and list(w.board.files[0]) == ["shots/01-390.png"]
    assert "step before" not in (w.cloud.made["fake-1"]["dir"] / "kit" / "job.sh").read_text()
    assert MAIN not in w.forge.reads and "before" not in w.box_rows()[0].data["verdict"]["look"]


@pytest.mark.parametrize("state, why", [
    ({"before.exit": b"3", "before.out": b""}, "the base commit was not framed: its services were not readied"),
    ({"before.exit": b"1", "before.out": b""}, "the base commit was not framed: its shots did not run (exit 1)"),
    ({}, "the base commit was not framed: it did not run"),
    ({"before.exit": b"0", "before.out": b""}, "the base commit's shots left no result")])
def test_a_base_that_was_not_framed_fails_nothing_and_says_why(state, why):
    class Empty:
        def get(self, box, folder, most, only=None):
            return {}
    frames: dict = {}
    got = minter._before({"before": {"sha": MAIN}}, state, boxes.parse_shots("/ @ 390"), Empty(), "b", frames)
    assert got == {"sha": MAIN, "shots": [], "why": why} and frames == {}
    v = minter.Verdict(minter.Want(REF, "wx/api", SHA1, "WX-7", None, "/", "", 60), None, [], {}, {}, before=got)
    assert minter.look_lines(v) == [f"Frames before: none, as {why}."] and v.passed
    assert minter._before({"before": {"sha": None, "why": "its base branch's tip is not known"}}, {}, [], Empty(), "b",
                          frames)["why"] == "its base branch's tip is not known"


def test_what_the_shots_measured_is_one_line_of_the_verdict():
    m = {"contrast": {"failed": 2}, "grid": {"unit": 4, "off": 0}, "tokens": {"off": 1}}
    shot = {"route": "/", "selector": "", "width": 390, "file": "01-390.png", "ok": True, "overflow": False}
    v = minter.Verdict(minter.Want(REF, "wx/api", SHA1, "WX-7", None, "/", "", 60), None,
                       [{**shot, "measures": m}, {**shot, "file": "01-768.png", "measures": {**m, "tokens": None}}], {},
                       {})
    assert minter.look_lines(v) == ["Measured for the look: text under AA contrast on 2 of 2 frames, spacing off the "
                                    "4 px grid on none, colours outside your tokens on 1 of 2 frames. Each frame's "
                                    "detail is in its look kit."]


# --- the files a verdict carries (STK-3042 B34) -------------------------------------------------------------------
RUNS = ('for i in 1 2 3 4 5 6 7 8 9; do echo "run $i" > "$CHECK_OUT/0$i-run.txt"; done; '
        'mkdir "$CHECK_OUT/00" && echo early > "$CHECK_OUT/00/a.txt"; ')


def test_a_file_the_checks_output_names_goes_on_the_verdict_first_then_the_folders_top_before_its_subfolders(
        tmp_path, pol):
    w = world(tmp_path, pol, FilesBoard, verify=RUNS + 'echo "9 runs" > "$CHECK_OUT/stk1-summary.txt"; '
                                                       'echo "Measures: $CHECK_OUT/stk1-summary.txt."')
    w.board.refuse = 1                              # refused once: the retry carries the same files, in the same order
    w.check(2)
    w.run(5)
    [text] = w.verdicts()
    first, again = w.board.files
    assert list(first) == list(again) == ["check/stk1-summary.txt"] + [f"check/0{i}-run.txt" for i in range(1, 8)]
    assert "Attached: `check/stk1-summary.txt` (7 bytes), `check/01-run.txt`" in text
    assert ("Left out: `08-run.txt` (past the first 8 files), `09-run.txt` (past the first 8 files), `00/a.txt` (past "
            "the first 8 files).") in text


def test_without_a_file_named_in_its_output_a_verdict_carries_the_folders_top_first_by_name(tmp_path, pol):
    w = world(tmp_path, pol, FilesBoard, verify=RUNS + 'echo "9 runs" > "$CHECK_OUT/stk1-summary.txt"')
    w.check(2)
    assert list(w.board.files[-1]) == [f"check/0{i}-run.txt" for i in range(1, 9)]
    assert "`stk1-summary.txt` (past the first 8 files)" in w.verdicts()[0]


def test_a_file_is_named_by_its_path_under_check_out_and_a_longer_name_is_another_file():
    names = ["summary.txt", "summary.txt.tmp", "a/b.json", "alone.txt", "x.txt"]
    said = ("wrote /root/mandately/work/out/check/summary.txt.\nthen ${CHECK_OUT}/a/b.json, alone.txt with no path\n"
            "$CHECK_OUT/x.txt-old and $CHECK_OUT/summary.txt.tmpx")
    assert minter.named(said, names) == ["summary.txt", "a/b.json"]
    assert minter.named("", names) == []
    assert minter.named("$CHECK_OUT/x.txt then $CHECK_OUT/alone.txt", names) == ["x.txt", "alone.txt"]


PNG = r"printf '\211PNG\r\n\032\n'"


def test_a_png_verify_writes_to_check_out_is_a_frame_after_the_shots_within_the_frame_caps(tmp_path, pol, monkeypatch):
    """STK-4232: STK-4179's verify rendered 31 own-PDF pages into $CHECK_OUT/hose_segments/, and its verdict listed
    each as `(not text)`, so the look had no frames. As the control plane's OUT_FRAME (STK-859), such a PNG is a frame:
    after the shots' frames, at most MAX_FRAMES in all, each at most MAX_FRAME_BYTES (read past MAX_FILE_BYTES)."""
    monkeypatch.setattr(minter, "MAX_FRAMES", 4)
    monkeypatch.setattr(minter, "MAX_FRAME_BYTES", 2_000_000)
    verify = ('mkdir "$CHECK_OUT/pages" && for i in 1 2 3 4; do ' + PNG + ' > "$CHECK_OUT/pages/p$i.png"; done; '
              + PNG + ' > "$CHECK_OUT/big.png" && head -c 1500000 /dev/zero >> "$CHECK_OUT/big.png"; '
              + PNG + ' > "$CHECK_OUT/huge.png" && head -c 2500000 /dev/zero >> "$CHECK_OUT/huge.png"; '
              'head -c 1500000 /dev/zero | tr "\\0" a > "$CHECK_OUT/long.txt"; echo done > "$CHECK_OUT/s.txt"')
    w = world(tmp_path, pol, FilesBoard, verify=verify, shots="/ @ 390")
    assert w.check(2).passed == 1
    [text] = w.verdicts()
    [got] = w.board.files
    assert list(got) == ["check/s.txt", "shots/01-390.png", "check/big.png", "check/pages/p1.png",
                         "check/pages/p2.png"]
    assert got["check/pages/p1.png"].startswith(b"\x89PNG") and len(got["check/big.png"]) == 1_500_008
    assert ("Left out: `long.txt` (over 1.0 MB), `huge.png` (over 2.0 MB), `pages/p3.png` (past the first 4 frames), "
            "`pages/p4.png` (past the first 4 frames).") in text
    assert "(not text)" not in text


def test_only_the_files_a_verdict_carries_are_read_from_check_out_and_the_rest_are_named_left_out(tmp_path, pol,
                                                                                                  monkeypatch):
    """STK-4281: the watch read every file of $CHECK_OUT up to MAX_FRAME_BYTES into memory, though a text file goes on
    the verdict only up to MAX_FILE_BYTES and at most MAX_FILES of them: 200 logs of 5 MB were about 1 GB, all left
    out. $CHECK_OUT is listed first, as the control plane's `out_plan` did, and only what the verdict carries is read."""
    monkeypatch.setattr(minter, "MAX_FILE_BYTES", 1000)
    monkeypatch.setattr(minter, "MAX_FRAMES", 2)
    verify = ('for i in $(seq 1 40); do head -c 5000 /dev/zero | tr "\\0" a > "$CHECK_OUT/log$i.log"; done; '
              'mkdir "$CHECK_OUT/deep" && head -c 5000 /dev/zero > "$CHECK_OUT/deep/core.bin"; '
              'for i in 1 2 3 4 5 6 7 8 9 10; do echo "run $i" > "$CHECK_OUT/r$i.txt"; done; '
              'for i in 1 2 3; do ' + PNG + ' > "$CHECK_OUT/p$i.png"; done; echo "Summary: $CHECK_OUT/r10.txt"')
    w = world(tmp_path, pol, FilesBoard, verify=verify)
    assert w.check(2).passed == 1
    [text] = w.verdicts()
    [got] = w.board.files
    kept = ["r10.txt"] + [f"r{i}.txt" for i in range(1, 8)] + ["p1.png", "p2.png"]
    assert list(got) == [f"check/{n}" for n in kept]
    assert sorted(f for f in w.cloud.fetched if f.startswith("out/check/")) == sorted(f"out/check/{n}" for n in kept)
    [left] = [x for x in text.splitlines() if x.startswith("Left out: ")]
    assert all(f"`log{i}.log` (over 1 KB)" in left for i in range(1, 41)) and "`deep/core.bin` (over 1 KB)" in left
    assert "`r8.txt` (past the first 8 files), `r9.txt` (past the first 8 files)" in left
    assert left.endswith("`p3.png` (past the first 2 frames).")


def test_a_file_that_is_not_text_makes_room_and_a_folder_of_them_takes_few_reads():
    """STK-4281: a file is known to be text only once read. One that is not takes no place among MAX_FILES, so the next
    file is read for it; after the first read, one read takes as many as fit in the room's bytes, never one a file."""
    sizes = {f"a{i:03}.bin": 10 for i in range(200)} | {f"t{i}.txt": 10 for i in range(10)} | {"big.txt": 2_000_000}
    reads: list[list[str]] = []

    def read(names):
        reads.append(list(names))
        return {n: (b"\0bin" if n.endswith(".bin") else n.encode()) for n in names}
    out, left = minter._pick(sizes, read, {})
    assert list(out) == [f"check/t{i}.txt" for i in range(8)]
    assert len(reads) == 2 and len(reads[0]) == minter.MAX_FILES and "big.txt" not in sum(reads, [])
    assert left[0] == "`a000.bin` (not text)" and "`big.txt` (over 1.0 MB)" in left
    assert left[-2:] == ["`t8.txt` (past the first 8 files)", "`t9.txt` (past the first 8 files)"]


def test_each_parts_named_record_goes_first_though_a_later_parts_output_pushes_it_out_of_the_tail(tmp_path, pol):
    """STK-4232: the verdict read the names only from the output's last OUT_BYTES, so with `verify_with` parts the
    first part's summary was left out behind a later part's output and `stk3195-summary.txt`, printed last, went
    first. The box keeps every line of the whole output that names a $CHECK_OUT path, and the order is the output's."""
    own = RUNS + 'echo own > "$CHECK_OUT/stk7-summary.txt"; echo "Record: $CHECK_OUT/stk7-summary.txt"'
    w = world(tmp_path, pol, FilesBoard, verify=own, verify_with="WX-8")
    w.board.held.append(issue("WX-8", verify='echo eight > "$CHECK_OUT/stk8-summary.txt"; seq 1 30000; '
                                             'echo "Record: $CHECK_OUT/stk8-summary.txt"'))
    assert w.check(2).passed == 1
    [text] = w.verdicts()
    assert "Record: $CHECK_OUT/stk7-summary.txt" not in text.split("last 60 lines:")[1]    # out of the tail
    assert list(w.board.files[-1]) == (["check/stk7-summary.txt", "check/stk8-summary.txt"]
                                       + [f"check/0{i}-run.txt" for i in range(1, 7)])


E2E = "e2e-games-J15-credits-a-build-games"     # STK-4365's failing journey, its name shortened


def test_a_failing_parts_named_files_go_before_those_passing_parts_named(tmp_path, pol):
    """STK-5025 (STK-4365): six passing parts named 9 text files by path, and the failing e2e part's error context,
    trace and frame, named after them, ranked 10 to 12: no text file of the failure was attached. When a check of
    several parts fails, the files the failing part names go first, in its order, then the passing parts' in the
    output's; the part after it never ran, and the overflow is named on the verdict."""
    def names(*files: str) -> str:
        return "; ".join(f'mkdir -p "$(dirname "$CHECK_OUT/{f}")" && echo x > "$CHECK_OUT/{f}" && '
                         f'echo "Record: $CHECK_OUT/{f}"' for f in files)
    w = world(tmp_path, pol, FilesBoard, verify=names("stk4233-mould-card.txt"),
              verify_with="WX-8, WX-9, WX-10, WX-11, WX-12, WX-13, WX-14")
    passing = {"WX-8": "echo 'replay: 0 misses'",
               "WX-9": names("root/summary.json", "root/box_check.log", "nonroot/summary.json",
                             "nonroot/box_check.log"),
               "WX-10": names("stk3182-corpus.json", "stk4176-summary.txt"),
               "WX-11": names("stk3195-summary.txt"), "WX-12": names("stk4089-summary.txt")}
    for key, verify in passing.items():
        w.board.held.append(issue(key, verify=verify))
    failing = (names(f"{E2E}-error-context.md", f"{E2E}-trace.txt") + f"; {PNG} > \"$CHECK_OUT/{E2E}-failed-1.png\"; "
               f'echo "Frame: $CHECK_OUT/{E2E}-failed-1.png"; echo "Record: $CHECK_OUT/stk4176-summary.txt"; exit 1')
    w.board.held.append(issue("WX-13", verify=failing))
    w.board.held.append(issue("WX-14", verify=names("stk3798-summary.txt")))
    assert w.check(2).failed == 1
    [text] = w.verdicts()
    assert text.startswith("Verified on box: FAIL (exit 1)")
    assert "`verify`: `( " in text and "Mandately runs part" not in text.split("\n\n")[0]     # the command as asked
    assert list(w.board.files[-1]) == [f"check/{E2E}-error-context.md", f"check/{E2E}-trace.txt",
                                       "check/stk4176-summary.txt", "check/stk4233-mould-card.txt",
                                       "check/root/summary.json", "check/root/box_check.log",
                                       "check/nonroot/summary.json", "check/nonroot/box_check.log",
                                       f"check/{E2E}-failed-1.png"]
    assert ("Left out: `stk3182-corpus.json` (past the first 8 files), `stk3195-summary.txt` (past the first 8 "
            "files), `stk4089-summary.txt` (past the first 8 files).") in text


def test_without_a_failing_part_the_named_files_keep_the_outputs_order():
    """STK-5025: a check of one part, one that passed, or one whose failing part named nothing keeps the output's
    order; a part's output runs from its PART line to the next in each text, so the output's last lines, which start
    inside an earlier part, give nothing of theirs to the failing part."""
    names = ["a.txt", "b.txt", "c.txt", "d.txt"]
    one = "Record: $CHECK_OUT/a.txt\nRecord: $CHECK_OUT/b.txt\nfailed"
    assert minter.named(one, names, failed=True) == ["a.txt", "b.txt"]
    said = (f"{minter.PART} 1 of 3: WX-7\n$CHECK_OUT/a.txt\n{minter.PART} 2 of 3: WX-8\n$CHECK_OUT/b.txt\n"
            f"{minter.PART} 3 of 3: WX-9\n$CHECK_OUT/c.txt")
    tail = f"$CHECK_OUT/d.txt\n{minter.PART} 3 of 3: WX-9\n$CHECK_OUT/c.txt\n$CHECK_OUT/b.txt\nfailed"
    assert minter.named((said, tail), names) == ["a.txt", "b.txt", "c.txt", "d.txt"]
    assert minter.named((said, tail), names, failed=True) == ["c.txt", "b.txt", "a.txt", "d.txt"]
    quiet = f"{minter.PART} 1 of 2: WX-7\n$CHECK_OUT/a.txt\n{minter.PART} 2 of 2: WX-8\nfailed"
    assert minter.named(quiet, names, failed=True) == ["a.txt"]


# --- writes off --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("off", ["cloud", "board"])
def test_with_writes_off_nothing_is_created_run_posted_or_deleted(tmp_path, pol, off):
    w = world(tmp_path, pol, verify="true")
    setattr(w.cloud if off == "cloud" else w.board, "writes", False)
    w.cloud.made["fake-0"] = {"id": "fake-0", "name": "x", "labels": minter.labels(w.ledger), "dir": tmp_path,
                              "deleted": False, "created": T0, "startup": "", "booting": 0, "booted": True}
    res = w.run(2)
    assert res == minter.BoxResult() and w.board.posted == [] and w.cloud.calls == []
    assert w.box_rows() == []


def test_without_a_cloud_the_watch_runs_as_before(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    res = watch.run_once(pol, w.ledger, w.board, w.forge, start=T0 - timedelta(minutes=5), now=mins(2))
    assert res.boxes is None and w.box_rows() == []


# --- the contract ------------------------------------------------------------------------------------------------
def test_the_fake_cloud_conforms(tmp_path):
    assert check_cloud(lambda writes: FakeCloud(tmp_path / ("on" if writes else "off"), writes=writes)) == []


def test_conformance_names_what_a_broken_cloud_gets_wrong(tmp_path):
    class Broken(FakeCloud):
        def run(self, box, script, timeout):
            r = super().run(box, script, timeout)
            return type(r)(0, r.output)             # every script "passes"

        def delete(self, box):
            pass                                    # nothing is ever deleted
    problems = check_cloud(lambda writes: Broken(tmp_path / ("on" if writes else "off"), writes=writes))
    assert any("exit code" in p for p in problems) and any("delete() left the box listed" in p for p in problems)
    assert any("delete() must raise WritesOff" in p or "wrote while writes are off" in p for p in problems)


# --- the shots script, in a real browser -------------------------------------------------------------------------
def _shots(tmp_path: Path, plan: dict) -> list[dict]:
    """Run SHOTS_PY on `plan` as the box does; each frame's entry of its result.json."""
    kit, out = tmp_path / "kit", tmp_path / "out"
    shutil.rmtree(out, ignore_errors=True)
    kit.mkdir(exist_ok=True)
    out.mkdir()
    (kit / "shots.py").write_text(minter.SHOTS_PY)
    (kit / "measure.js").write_text(minter.MEASURE_JS)
    (kit / "shots.json").write_text(json.dumps(plan))
    r = subprocess.run([sys.executable, str(kit / "shots.py"), str(kit / "shots.json"), str(out)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads((out / "result.json").read_text())


def _dropping(tmp_path: Path) -> http.server.ThreadingHTTPServer:
    """A server that answers, closes the connection without a reply for the next 6 requests from the first open of
    /3.html (the box's web server restarting mid-plan), then answers again; /dead.html it never answers."""
    site = tmp_path / "site"
    site.mkdir()
    for n in (1, 2, 3, 4, "dead"):
        (site / f"{n}.html").write_text(f"<!doctype html><main id=m>Page {n}</main>")
    window = {"started": False, "left": 0}
    lock = threading.Lock()

    class Dropping(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            with lock:
                if self.path == "/3.html" and not window["started"]:
                    window.update(started=True, left=6)
                drop = window["left"] > 0 or self.path == "/dead.html"
                window["left"] = max(0, window["left"] - 1)
            if not drop:
                return super().do_GET()
            self.close_connection = True
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))   # a reset

        def log_message(self, *args) -> None:
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Dropping, directory=str(site)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _the_shots_wait_out_a_dropped_connection(tmp_path: Path) -> None:
    """A box whose web server answers nothing for a while (STK-6858): the frame is opened again once the server
    answers, a page that still fails after that fails, and a server that never answers fails its frames in time."""
    routes = ["/1.html", "/2.html", "/3.html", "/4.html", "/dead.html"]
    httpd = _dropping(tmp_path)
    plan = {"base": f"http://127.0.0.1:{httpd.server_address[1]}", "wait": 20,
            "shots": [{"route": r, "selector": "", "widths": [390]} for r in routes]}
    try:
        results = _shots(tmp_path, plan)
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert [(x["route"], x["ok"], bool(x.get("again"))) for x in results] == [
        ("/1.html", True, False), ("/2.html", True, False), ("/3.html", True, True), ("/4.html", True, False),
        ("/dead.html", False, True)]
    assert all((tmp_path / "out" / x["file"]).read_bytes()[:4] == b"\x89PNG" for x in results[:4])
    assert "net::ERR_" in results[4]["error"]
    v = minter.Verdict(minter.Want(REF, "wx/api", SHA1, "WX-7", None, "/", "", 60), None, results, {}, {})
    assert not v.shots_ok and "Shots: 5 frames, 1 failed, 2 opened again." in minter.verdict_text(
        v, T0, {}, [], False)
    # a server that never comes back: each frame keeps its error, and only the first waits
    nobody = socket.socket()
    nobody.bind(("127.0.0.1", 0))
    port = nobody.getsockname()[1]
    nobody.close()
    plan = {"base": f"http://127.0.0.1:{port}", "wait": 2,
            "shots": [{"route": r, "selector": "", "widths": [390]} for r in routes[:3]]}
    start = time.monotonic()
    results = _shots(tmp_path, plan)
    assert [(x["ok"], bool(x.get("again"))) for x in results] == [(False, False)] * 3
    assert all("net::ERR_CONNECTION_REFUSED" in x["error"] for x in results) and time.monotonic() - start < 30


@pytest.mark.parametrize("server", ["steady", "drops"])
def test_the_shots_script_frames_each_width_and_finds_a_page_wider_than_the_screen(tmp_path, browser, serve, server):
    if server == "drops":
        return _the_shots_wait_out_a_dropped_connection(tmp_path)
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<!doctype html><meta name=viewport content='width=device-width'>"
                                     "<main id=m>Hello</main>")
    (site / "wide.html").write_text("<!doctype html><meta name=viewport content='width=device-width'>"
                                    "<body style='margin:0;background:#ffffff'><div style='width:600px;color:#111111'>"
                                    "Too wide</div><p style='color:#bbbbbb;padding:13px;margin:0'>Pale</p></body>")
    base, out = serve(site), tmp_path / "out"
    plan = {"base": base, "shots": [{"route": "/index.html", "selector": "#m", "widths": [390]},
                                    {"route": "/wide.html", "selector": "", "widths": [390, 768]},
                                    {"route": "/missing.html", "selector": "", "widths": [390]}],
            "look": {"grid": 4, "colors": [[255, 255, 255], [17, 17, 17]]}}
    results = _shots(tmp_path, plan)
    assert [(x["file"], x["ok"], x["overflow"]) for x in results] == [
        ("01-390.png", True, False), ("02-390.png", True, True), ("02-768.png", True, False),
        ("03-390.png", False, False)]
    assert results[3]["error"] == "HTTP 404"
    assert all((out / x["file"]).read_bytes()[:4] == b"\x89PNG" for x in results)
    # what each frame measures for the look kit (STK-4844): the pale text, its padding off the grid, its colour
    m = results[1]["measures"]
    assert (m["contrast"]["failed"], m["contrast"]["shown"][0]["text"], m["contrast"]["shown"][0]["need"]) == (
        1, "Pale", 4.5)
    assert (m["grid"]["unit"], m["grid"]["off"], m["grid"]["shown"][0]["off"][0]) == (4, 1, "padding-top 13px")
    assert [x["color"] for x in m["tokens"]["shown"]] == ["#bbbbbb"]
    assert results[0]["measures"]["contrast"]["failed"] == 0


# --- the GitHub connection gives a commit's files ------------------------------------------------------------------
def test_the_github_connection_gives_a_commits_files_with_their_modes_from_a_clone_of_its_own(tmp_path, monkeypatch):
    from fake_http import forge

    origin = tmp_path / "remotes" / "wx" / "api"
    origin.mkdir(parents=True)

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(origin), "-c", "user.name=Dev", "-c", "user.email=dev@x", *args],
                              check=True, capture_output=True, text=True).stdout.strip()
    git("init", "--quiet", "-b", "main")
    (origin / "compose.yml").write_text(COMPOSE)
    git("add", ".")
    git("commit", "--quiet", "-m", "main")
    git("checkout", "--quiet", "-b", "fix")
    (origin / "check.sh").write_text("#!/bin/sh\necho ok\n")
    (origin / "check.sh").chmod(0o755)
    git("add", ".")
    git("commit", "--quiet", "-m", "the change")
    head = git("rev-parse", "HEAD")
    git("checkout", "--quiet", "main")
    f, _ = forge(clones=tmp_path / "clones", git_remote=str(tmp_path / "remotes" / "{repo}"))
    before = set((tmp_path / "clones").iterdir()) if (tmp_path / "clones").is_dir() else set()
    archive = f.tree("wx/api", head)
    assert not isinstance(archive, bytes) and archive.tell() == 0      # a file at its start, never the bytes (B33)
    with archive, tarfile.open(fileobj=archive) as t:
        got = {m.name: bool(m.mode & 0o111) for m in t.getmembers() if m.isfile()}
        archive.seek(0)
        first = archive.read()
    assert got == {"compose.yml": False, "check.sh": True}                 # a script stays runnable
    ran, run = [], subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda cmd, *a, **k: ran.append(cmd) or run(cmd, *a, **k))
    with f.tree("wx/api", head) as again:                                  # held already: no fetch (STK-5154)
        assert again.read() == first
    assert ran and not [c for c in ran if "fetch" in c]
    git("commit", "--quiet", "--allow-empty", "-m", "next")
    nxt, fetches = git("rev-parse", "HEAD"), []
    raced = subprocess.CompletedProcess([], 128, "", "fatal: shallow file has changed since we read it")
    monkeypatch.setattr(subprocess, "run", lambda cmd, *a, **k: ran.append(cmd) or (
        raced if "fetch" in cmd and not fetches.append(cmd) and len(fetches) == 1 else run(cmd, *a, **k)))
    with f.tree("wx/api", nxt) as raced_once:                              # that one error is tried once more, at once
        assert tarfile.open(fileobj=raced_once).getnames() == ["compose.yml"]
    assert len(fetches) == 2
    monkeypatch.undo()
    assert (tmp_path / "clones" / "wx-api.trees.git").is_dir() and not (tmp_path / "clones" / "wx-api.git").exists()
    assert set((tmp_path / "clones").iterdir()) - before == {tmp_path / "clones" / "wx-api.trees.git"}  # none left
    with pytest.raises(ValueError, match="not a commit of a repository this connection reads"):
        f.tree("other/repo", head)
    with pytest.raises(ValueError, match="git could not fetch"):
        f.tree("wx/api", "f" * 40)


class FileForge(Forge):
    """A forge that gives a commit's files in a temporary file, as the GitHub connection does (STK-3042 B33)."""

    def __init__(self, changes, trees) -> None:
        super().__init__(changes, trees)
        self.handed: list = []

    def tree(self, repo, sha):
        f = tempfile.TemporaryFile()
        f.write(super().tree(repo, sha))
        self.handed.append(f)
        return f                                    # left at its end: the Minter and the cloud read from the start


def test_a_commits_files_go_to_the_box_from_the_forges_file_and_every_pass_closes_it(tmp_path, pol):
    w = world(tmp_path, pol, verify="./check.sh && test -f compose.yml")
    w.forge = FileForge(w.forge.changes, w.forge.trees)
    assert w.check(2).passed == 1 and w.cloud.files_put == 1
    assert len(w.forge.handed) == 2 and all(f.closed for f in w.forge.handed)     # the template's read, then the put
    bad = world(tmp_path / "bad", pol, verify="true", tree={"app.py": "print('hi')\n"})
    bad.forge = FileForge(bad.forge.changes, bad.forge.trees)
    assert bad.run(2).setup and bad.forge.handed and all(f.closed for f in bad.forge.handed)    # refused: closed too


class Zeros:
    def read(self, n: int = -1) -> bytes:
        return bytes(n if n >= 0 else 0)


def test_a_compose_boxs_template_reads_only_the_files_it_needs_from_a_large_commit(tmp_path):
    big = 40_000_000
    with tempfile.TemporaryFile(dir=tmp_path) as f:
        with tarfile.open(fileobj=f, mode="w") as t:
            for name, data in (("data/blob.bin", None), ("compose.yml", COMPOSE.encode())):
                info = tarfile.TarInfo(name)
                info.size = big if data is None else len(data)
                t.addfile(info, Zeros() if data is None else io.BytesIO(data))
        tracemalloc.start()
        try:
            files = minter.Members(f)
            tpl = boxes.template(boxes.find_compose(set(files), boxes.Settings()), files, boxes.Settings())
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert sorted(files) == ["compose.yml", "data/blob.bin"] and tpl.compose == "compose.yml"
        assert peak < 2_000_000                     # the 40 MB file is never read


# --- the cloud section, wired into the watch -----------------------------------------------------------------------
def test_the_cloud_section_is_read_checked_and_built_into_a_connection(tmp_path, monkeypatch):
    import types

    from mandately.cli import local
    from mandately.cli.local import CliError

    mod = types.ModuleType("mandately.adapters.fakecloud")
    mod.ADAPTER, mod.FakeCloud, mod.SETTINGS = "FakeCloud", FakeCloud, ("writes", "root")
    monkeypatch.setitem(sys.modules, "mandately.adapters.fakecloud", mod)

    def conns(cloud: str) -> dict:
        (tmp_path / "connections.yml").write_text(f"board: {{kind: multica, workspace: dl}}\n{cloud}")
        return local.load_connections(tmp_path)
    assert local.connect_cloud(conns("")) == (None, boxes.Settings())
    cloud, cfg = local.connect_cloud(conns(f"cloud:\n  kind: fakecloud\n  writes: true\n  root: {tmp_path / 'c'}\n"
                                           "  idle_hours: 2\n  web: web:3000\n"))
    assert isinstance(cloud, FakeCloud) and cloud.writes is True
    assert cfg == boxes.Settings(web="web:3000", idle_hours=2.0)
    assert watch_lines._doing({"board": {"writes": True}, "cloud": {"writes": True}}) == "posting asks and test box verdicts"
    for text, says in (("cloud: {writes: true}\n", "`cloud.kind` names the cloud"),
                       ("cloud: {kind: nosuchcloud}\n", "does not connect to"),
                       ("cloud: {kind: fakecloud, cost: 'test boxes'}\n", "`cloud.cost`"),
                       ("cloud: {kind: fakecloud, max_hours: -1}\n", "`cloud.max_hours`"),
                       ("cloud: {kind: fakecloud, token: x}\n", "`cloud.token` is not a setting")):
        with pytest.raises(CliError, match=says):
            local.connect_cloud(conns(text))


# --- the merge check reads the verdict (STK-2968) ---------------------------------------------------------------
class SayingForge(CheckingForge):
    """A forge that takes the merge check and keeps its first line."""

    def check(self, repo, sha, verdict, summary):
        self.checked.append((sha, verdict, summary.splitlines()[0]))


def test_the_merge_check_waits_for_the_box_verdict_fails_on_a_fail_and_passes_on_a_pass_at_the_head(tmp_path, pol):
    board = Board([issue(verify="test -f fixed")])              # class D: merges alone, once the box passes it
    forge = SayingForge([change()], {SHA1: dict(TREE), SHA2: {**TREE, "fixed": ""}})
    w = World(tmp_path, pol, board, forge)
    w.run(2)                                                    # the box asked for: no verdict yet
    assert forge.checked[-1] == (SHA1, "pending", "Waits for the box check at wx/api@111111111111: it merges once "
                                                  "the check passes there.")
    w.cloud.settle()
    w.run(3)
    w.cloud.settle()
    w.run(4)                                                    # the verdict: FAIL
    assert w.verdicts()[0].startswith("Verified on box: FAIL (exit 1)")
    w.run(5)
    assert forge.checked[-1] == (SHA1, "failure", "The box check failed at wx/api@111111111111: its verdict is on "
                                                  "WX-7.")
    want, passed = minter.verdict_of({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, w.ledger)
    assert (want.sha, passed) == (SHA1, False)

    forge.changes[0]["sha"] = SHA2                              # a new commit: the FAIL was for the old one
    w.run(6)
    assert forge.checked[-1][:2] == (SHA2, "pending") and forge.checked[-1][2].startswith("Waits for the box check")
    w.cloud.settle()
    w.run(7)
    w.cloud.settle()
    w.run(8)
    w.run(9)
    assert w.verdicts()[1].startswith("Verified on box: pass (exit 0) for wx/api@222222222222")
    assert forge.checked[-1][:2] == (SHA2, "success")
    assert minter.verdict_of({"ref": REF, "repo": "wx/api", "sha": SHA2, "issue": "WX-7"}, w.ledger)[1] is True


def test_stk_4933_a_visual_change_waits_for_its_box_before_its_look(tmp_path, pol):
    """The look is asked with the box's frames: while the verdict is still to come the check waits for the box, the
    look kept as `then`, and once the box passes, for the look, its clock counting from there (STK-4933: the builders
    of the product's #1838 and #1867 were woken on `look` while their boxes were still to come)."""
    e = issue(verify="test -f fixed")
    e.data["consent_block"] = "scope: wx/api:*\nkeys: none\ncheck: visual"
    board = Board([e])
    forge = SayingForge([change(sha=SHA2)], {SHA2: {**TREE, "fixed": ""}})
    w = World(tmp_path, pol, board, forge)
    w.run(2)
    j = w.ledger.get(f"git:{REF}").data["judged"]
    assert (j["why"], j.get("then"), j["box"]["verdict"]) == ("box", "look", None)
    assert forge.checked[-1][:3] == (SHA2, "pending", "Waits for the box check at wx/api@222222222222: it merges once "
                                                      "the check passes there.")
    w.cloud.settle()
    w.run(3)
    w.cloud.settle()
    w.run(4)
    w.run(5)
    assert w.verdicts()[0].startswith("Verified on box: pass (exit 0)")
    j = w.ledger.get(f"git:{REF}").data["judged"]
    assert (j["why"], j.get("then"), j["box"]["verdict"]) == ("look", None, "pass")
    assert forge.checked[-1][1:] == ("pending", "It waits for the look: `ok` on WX-7.")


def test_a_new_recheck_asks_for_a_new_verdict_and_an_issue_that_asks_none_needs_none(tmp_path, pol):
    w = world(tmp_path, pol, verify="true")
    w.check(2)
    c = {"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}
    assert minter.verdict_of(c, w.ledger)[1] is True
    w.board.held.append(edited(6, verify="true", recheck="1"))
    w.run(7)
    assert minter.verdict_of(c, w.ledger)[1] is None            # the pass was for the old `recheck`
    assert minter.verdict_of({**c, "issue": "WX-9"}, w.ledger) is None
    assert minter.verdict_of({**c, "issue_from": "body"}, w.ledger) is None


# --- a team's own box: its machine image and its setup (STK-3042 B29) -----------------------------------------------
OWN_TREE = {"app.py": "print('hi')\n",
            "setup.sh": '#!/bin/sh\nset -eu\nmkdir -p "$STACK"\ncp -R . "$STACK/"\n'
                        'echo "set up from $MANDATELY_FILES" > "$STACK/ready"\n'
                        'cat "${MANDATELY_PATHS:-/dev/null}" >> "$STACK/ready"\n'}


def own(tmp_path, pol, cfg=None, **meta) -> World:
    """A team whose boxes start from its own machine image: no compose file, `setup` readies the box."""
    stack = tmp_path / "srv" / "stack"
    cfg = cfg or boxes.Settings(setup=f"STACK={stack} sh setup.sh", folder=str(stack))
    return world(tmp_path, pol, cfg=cfg, tree=OWN_TREE, **meta)


class MergingForge(Forge):
    """A forge that gives a change merged onto its base branch, as GitHub's merge ref holds it. `merges`: by head, the
    merged files and the base's commit, a reason it cannot be merged, the files in conflict with the base (a list), or
    nothing while the merge is not made yet."""
    capabilities = frozenset({"tree", "merged_tree"})

    def __init__(self, changes, trees, merges) -> None:
        super().__init__(changes, trees)
        self.merges = merges

    def merged_tree(self, repo, number, sha):
        m = self.merges.get(sha)
        if m is None:
            return None
        if isinstance(m, str):
            raise ValueError(m)
        if isinstance(m, list):
            raise Conflict(f"it does not merge onto main at {'3' * 12}: conflicts in {', '.join(m)}", m)
        self.reads.append(f"merged:{sha}")
        return tar(m[0]), "main", m[1], str(sorted(m[0].items()))


@pytest.mark.parametrize("forge_cls, paths", [(Forge, []), (CheckingEchoForge, ["app.py"])])
def test_a_box_of_the_teams_own_image_runs_setup_in_the_commits_folder_then_verify_in_the_folder_it_names(tmp_path,
                                                                                                        pol, forge_cls,
                                                                                                        paths):
    """Both get `$MANDATELY_PATHS`, a file of the change's own paths less main's copies, where the merge check read
    them at the head (STK-6840); unset where it did not (a forge that takes no merge check), so a team's script falls
    back."""
    stack = tmp_path / "srv" / "stack"
    w = own(tmp_path, pol, verify='test -f ready && pwd > "$CHECK_OUT/where.txt" && cat ready >> "$CHECK_OUT/where.txt"'
                                  ' && cat "${MANDATELY_PATHS:-/dev/null}" >> "$CHECK_OUT/where.txt"')
    w.forge = forge_cls([{**change(), "paths": ["app.py", ECHO["path"]], "own": {SHA1: APP + [ECHO]}}], w.forge.trees)
    w.cloud.boot = 2                                # the box takes no script for its first two calls
    assert w.run(2).created == 1 and w.forge.reads == []    # the box is asked for before any file is read
    w.run(3)
    assert w.forge.reads == []                      # still booting: nothing read, nothing put
    res = w.check(4)
    assert (res.passed, res.failed, res.setup) == (1, 0, [])
    [text] = w.verdicts()
    assert text.startswith("Verified on box: pass (exit 0) for wx/api@111111111111")
    assert w.forge.reads == [SHA1]                  # read once, when the box took the check
    [box] = w.cloud.made
    assert w.cloud.made[box]["startup"] == boxes.STARTUP
    assert not any("up" in a for a in w.cloud.docker_log(box))      # no compose file, no `docker compose up`
    where = (w.cloud.made[box]["dir"] / "out" / "check" / "where.txt").read_text().splitlines()
    assert where == [str(stack), f"set up from {w.cloud.made[box]['dir'] / 'repo'}", *paths, *paths]
    [row] = w.box_rows()
    assert row.data["template"] == boxes.own(w.cfg).hash and row.data.get("compose") is None
    w.board.held.append(edited(10, verify="test -f ready", recheck="again"))
    w.check(11)                                     # the next check on the same box: setup again, no compose down
    assert len(w.verdicts()) == 2 and not any("down" in a for a in w.cloud.docker_log(box))


def test_a_setup_that_fails_gives_no_verdict_and_the_issue_gets_its_outputs_last_lines_redacted(tmp_path, pol):
    cfg = boxes.Settings(setup="echo token=ghp_abcdefghijklmnopqrstuvwxyz0123456789; echo FAIL build compiler; exit 4")
    w = own(tmp_path, pol, cfg=cfg, verify="true")
    res = w.check(2)
    assert res.setup and w.verdicts() == []
    [(_, line)] = w.board.posted
    assert line.startswith("No box verdict yet for wx/api@111111111111: `setup` did not ready the box (exit 4). "
                           "This is not a FAIL.")
    assert "FAIL build compiler" in line and "ghp_abcdefghijklmnopqrstuvwxyz0123456789" not in line
    [row] = w.box_rows()
    assert [t.rule for t in w.ledger.transitions(row.id)][-1] == "minter.setup"


def test_setup_stops_at_its_own_time_limit_and_the_check_may_run_that_long(tmp_path, pol):
    cfg = boxes.Settings(setup="sleep 5", setup_timeout=1)
    w = own(tmp_path, pol, cfg=cfg, verify="true")
    w.run(2)
    w.run(3)
    [row] = w.box_rows()
    job = row.data["job"]
    took = datetime.fromisoformat(job["until"]) - datetime.fromisoformat(job["started"])
    want = minter.wanted({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, w.ledger)
    assert took == timedelta(seconds=minter.job_seconds(want, 1)) and minter.job_seconds(want, 1) < \
        minter.job_seconds(want)
    w.cloud.settle()
    w.run(4)
    [(_, line)] = w.board.posted
    assert "`setup` did not ready the box: it ran past its limit of 1 second." in line


def test_shots_on_a_box_of_the_teams_own_image_read_the_port_cloud_web_names_and_without_one_no_box_starts(tmp_path,
                                                                                                         pol):
    w = own(tmp_path, pol, cfg=boxes.Settings(setup="true", web="web:8080"), shots="/ @ 390")
    assert w.check(2).passed == 1
    [box] = w.cloud.made
    assert json.loads((w.cloud.made[box]["dir"] / "kit" / "shots.json").read_text())["base"] == "http://127.0.0.1:8080"
    other = tmp_path / "other"
    other.mkdir()
    w = own(other, pol, cfg=boxes.Settings(setup="true"), shots="/ @ 390")
    res = w.check(2)
    assert w.cloud.made == {} and "Name the port in `cloud.web`" in res.setup[0]


def test_a_change_checked_as_it_merges_onto_main_waits_for_the_merge_and_names_main_in_its_verdict(tmp_path, pol):
    base = "3" * 40
    forge = MergingForge([change()], {SHA1: OWN_TREE}, {})
    w = World(tmp_path, pol, Board([issue(verify="test -f main.txt")]), forge,
              cfg=boxes.Settings(setup="true", merged=True))
    w.check(2)                                      # the forge has not made the merge yet: it waits, no setup failure
    assert w.board.posted == [] and len(w.cloud.made) == 1
    assert not [t for r in w.box_rows() for t in w.ledger.transitions(r.id) if t.rule == "minter.setup"]
    forge.merges[SHA1] = ({**OWN_TREE, "main.txt": "from main\n"}, base)
    w.check(5)
    [text] = w.verdicts()
    assert text.splitlines()[0].startswith("Verified on box: pass (exit 0) for wx/api@111111111111 at ")
    assert text.splitlines()[2] == "Checked merged onto main at 333333333333, as the pull request would merge."
    assert forge.reads == [f"merged:{SHA1}"]
    [row] = w.box_rows()
    assert row.data["checks"] and row.data["sha"] == SHA1

    # brought up to date: main and the change touched one file, so the change's own files read anew, but it merges to
    # the very files the check ran on, and the pass is this head's too; a head that merges to others is checked
    forge.changes[0].update(sha=SHA2, own={SHA2: EDITED, SHA3: APP})
    forge.merges[SHA2] = forge.merges[SHA1]
    res = w.check(20)
    assert (res.passed, res.carried, res.started) == (1, [REF], 0)
    assert w.verdicts()[1].startswith("Verified on box: pass (exit 0) for wx/api@222222222222")
    assert "Carried over from 111111111111" in w.verdicts()[1]
    forge.changes[0]["sha"] = SHA3
    forge.merges[SHA3] = ({**OWN_TREE, "main.txt": "from main, later\n"}, "4" * 40)
    assert w.check(30).started == 1 and "Carried over" not in w.verdicts()[2]


def test_a_change_that_does_not_merge_onto_main_gets_no_verdict_and_one_line_saying_why(tmp_path, pol):
    forge = MergingForge([change()], {SHA1: OWN_TREE}, {SHA1: "it does not merge onto main: GitHub finds a conflict"})
    w = World(tmp_path, pol, Board([issue(verify="true")]), forge, cfg=boxes.Settings(setup="true", merged=True))
    res = w.check(2)
    assert w.verdicts() == [] and res.setup
    [(_, line)] = w.board.posted
    assert line.startswith("No box verdict yet for wx/api@111111111111: it does not merge onto main: GitHub finds a "
                           "conflict. This is not a FAIL.")
    plain = tmp_path / "plain"
    plain.mkdir()
    w = World(plain, pol, Board([issue(verify="true")]), Forge([change()], {SHA1: OWN_TREE}),
              cfg=boxes.Settings(setup="true", merged=True))
    res = w.check(2)
    assert "this git connection cannot give a change merged onto its base" in res.setup[0]


# --- a change in conflict with its base: the Integrator's recovery job (STK-5233) ------------------------------------
LANDER = Actor("multica-agent:a-land", "Lander", "agent")


class Builders(Board):
    """A board with a Lander on it, which takes a wake (`runs`)."""
    capabilities = Board.capabilities | frozenset({"runs"})

    def __init__(self, events: list[Event]) -> None:
        super().__init__(events)
        self.woken: list[tuple[str, str, str]] = []
        self.refuse_wakes = 0

    def people(self):
        return [*super().people(), LANDER]

    def wake(self, ref, agent, text):
        if self.refuse_wakes:
            self.refuse_wakes -= 1
            raise RuntimeError("503 from the board")
        self.woken.append((ref, agent, text))
        return "c-wake"


def with_lander() -> list:
    return [*roles.pack(), roles.Role("roles/lander.md", "Lander", "Builds from briefs.", ("build", "ask"), "",
                                      agent="Lander")]


def conflicted(tmp_path, pol, board_cls=Builders) -> World:
    """STK-5143's case: the change's box check is merged onto main, and it conflicts with main in one
    file."""
    forge = MergingForge([change()], {SHA1: OWN_TREE, SHA2: OWN_TREE},
                         {SHA1: ["compiler/tests/toolserver/test_login_scripts.py"]})
    return World(tmp_path, pol, board_cls([issue(verify="true")]), forge, cfg=boxes.Settings(setup="true", merged=True),
                 register=with_lander())


def test_stk_5233_a_box_check_that_does_not_merge_onto_main_wakes_its_builder_once_with_the_files_and_tries_no_more(
        tmp_path, pol):
    """STK-5143 and STK-4677: the box check of a change in conflict with main failed its setup
    three times, its merge check waited on that box, so the Integrator's recovery job never came, and the doctor and the
    Conductor woke the Lander by hand. Now its first try opens the recovery job, and no later try is made at the head."""
    w = conflicted(tmp_path, pol)
    res = w.check(2)
    assert w.verdicts() == [] and len(res.setup) == 1
    [(where, line)] = w.board.posted
    assert where == "WX-7" and line == (
        "No box verdict for wx/api@111111111111: it does not merge onto main at 333333333333: conflicts in "
        "compiler/tests/toolserver/test_login_scripts.py. This is not a FAIL. Another try cannot fix a conflict, so "
        "Mandately makes none at this commit: the commit that resolves it is checked.")
    [(ref, who, text)] = w.board.woken
    assert (ref, who) == ("WX-7", LANDER.id)
    assert text.startswith("wx/api#5 conflicts with its base branch at `" + SHA1 + "`. Its box check cannot set up at "
                           "this commit, because it does not merge onto its base, and its merge check waits on that "
                           "box.\nChanged on both sides since it left its base: "
                           "`compiler/tests/toolserver/test_login_scripts.py`.\n")
    [t] = [x for x in w.ledger.transitions(f"git:{REF}") if x.rule == "integrator.recovery"]
    assert t.reason == ("Conflicts with its base at 1111111: a recovery job for Lander on WX-7. Changed on both sides: "
                        "compiler/tests/toolserver/test_login_scripts.py. Its box check could not set up, because it "
                        "does not merge onto its base.")
    assert w.ledger.marks("recovery:")["recovery:" + REF] == SHA1     # the Integrator's own mark: no second job
    for n in (15, 30, 45, 60):                      # well past RETRY_AFTER, three times over: nothing more
        w.run(n)
    tries = [t for r in w.box_rows() for t in w.ledger.transitions(r.id) if t.rule == "minter.setup"]
    assert len(tries) == 1 and tries[0].data["conflict"] == ["compiler/tests/toolserver/test_login_scripts.py"]
    assert len(w.board.woken) == 1 and len(w.board.posted) == 1
    want = minter.wanted({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, w.ledger, pol)
    assert minter.recovering(want, w.ledger) and not minter.gave_up(want, w.ledger)
    assert [f for f in health._boxes_unready(pol, w.ledger, mins(60)) if f.kind == "box_setup"] == []  # no doctor
    assert [f for f in health._changes(pol, w.ledger, mins(60)) if f.kind == "held_merges"] == []


def test_stk_5233_the_builders_new_head_that_merges_is_checked_and_nobody_is_woken_again(tmp_path, pol):
    w = conflicted(tmp_path, pol)
    w.check(2)
    assert len(w.board.woken) == 1
    w.forge.merges[SHA2] = ({**OWN_TREE, "main.txt": "from main\n"}, "3" * 40)
    w.forge.moves.append(SHA2)                      # the Lander merged main and pushed: no `recheck`, no `verify_with`
    w.check(20)
    [text] = w.verdicts()
    assert text.startswith("Verified on box: pass (exit 0) for wx/api@222222222222 at ")
    assert len(w.board.woken) == 1
    assert [x for x in w.ledger.transitions(f"git:{REF}") if x.rule == "integrator.recovery"][-1].data["sha"] == SHA1


def test_stk_5233_a_recovery_job_the_board_refused_is_asked_again_and_a_persons_own_change_wakes_nobody(tmp_path,
                                                                                                          pol):
    w = conflicted(tmp_path, pol)
    w.board.refuse_wakes = 1
    w.run(2)                                        # the box is asked for before any file is read
    w.cloud.settle()
    res = w.run(3)
    assert w.board.woken == [] and any("the recovery job's request: 503 from the board" in e for e in res.errors)
    want = minter.wanted({"ref": REF, "repo": "wx/api", "sha": SHA1, "issue": "WX-7"}, w.ledger, pol)
    assert not minter.recovering(want, w.ledger)
    [found] = [f for f in health._boxes_unready(pol, w.ledger, mins(3)) if f.kind == "box_setup"]   # no job yet
    assert found.data["boxes"][0]["tries"] == 1
    w.run(4)                                        # no second try of the box, and the job is asked for again
    assert [(ref, who) for ref, who, _ in w.board.woken] == [("WX-7", LANDER.id)]
    assert len([t for r in w.box_rows() for t in w.ledger.transitions(r.id) if t.rule == "minter.setup"]) == 1
    mine = tmp_path / "mine"
    shutil.copytree(PACKS / "default", mine / ".mandately")
    (mine / ".mandately" / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}, {DEV}]\n"
                                                    "agents: [agent-claude]\n")
    own_pol = policy.load(mine / ".mandately")      # DEV holds `go`: the change DEV opened is their own
    w = conflicted(mine, own_pol)
    w.check(2)
    assert w.board.woken == [] and len(w.board.posted) == 1     # theirs: the line on its issue says why
    found = [f for f in health._boxes_unready(own_pol, w.ledger, mins(4)) if f.kind == "box_setup"]
    assert [f.units for f in found] == [[f"git:{REF}"]]         # no job stands, so it is a finding as before


def test_stk_5233_a_setup_failure_that_is_no_conflict_is_tried_again_and_found_as_before(tmp_path, pol):
    forge = MergingForge([change()], {SHA1: OWN_TREE}, {SHA1: "git could not merge wx/api@111111111111 onto main"})
    w = World(tmp_path, pol, Builders([issue(verify="true")]), forge, cfg=boxes.Settings(setup="true", merged=True),
              register=with_lander())
    n = 2
    while not any("the last of 3 tries" in t for _, t in w.board.posted):
        w.run(n)
        n += 5
        assert n < 200
    assert w.board.woken == [] and not any(r.startswith("recovery:") for r in w.ledger.marks("recovery:"))
    tries = [t for r in w.box_rows() for t in w.ledger.transitions(r.id) if t.rule == "minter.setup"]
    assert [t.data.get("conflict") for t in tries] == [None, None, None]
    [found] = [f for f in health._boxes_unready(pol, w.ledger, mins(n)) if f.kind == "box_setup"]
    assert found.units == [f"git:{REF}"] and found.data["boxes"][0]["gave_up"] is True


def test_a_compose_box_checked_merged_onto_main_reads_its_compose_file_from_the_merge(tmp_path, pol):
    forge = MergingForge([change()], {SHA1: {"app.py": "x\n"}}, {SHA1: (TREE, "3" * 40)})
    w = World(tmp_path, pol, Board([issue(verify="./check.sh")]), forge, cfg=boxes.Settings(merged=True))
    assert w.check(2).passed == 1
    assert forge.reads[0] == f"merged:{SHA1}" and SHA1 not in forge.reads


def test_the_setup_settings_are_read_checked_and_make_a_template_of_their_own():
    cfg, rest = boxes.settings({"kind": "aws", "image": {"tags": ["golden"]}, "setup": "bash tools/box-setup.sh",
                                "folder": "/srv/app", "setup_timeout": 2700, "merged": True, "web": "web:3000"})
    assert cfg == boxes.Settings(setup="bash tools/box-setup.sh", folder="/srv/app", setup_timeout=2700,
                                 merged=True, web="web:3000")
    assert rest == {"kind": "aws", "image": {"tags": ["golden"]}}
    tpl = boxes.own(cfg)
    assert tpl.text() == boxes.own(cfg).text() and tpl.compose is None and tpl.web == ("web", "3000", 3000)
    assert "# setup: bash tools/box-setup.sh" in tpl.text() and "# verify runs in: /srv/app" in tpl.text()
    assert boxes.own(dataclasses.replace(cfg, setup="true")).hash != tpl.hash
    assert boxes.settings({"merged": True})[0] == boxes.Settings(merged=True)
    for section, says in (({"setup": " "}, "`cloud.setup` is a shell command"),
                          ({"setup": "x", "folder": "srv/app"}, "`cloud.folder` is an absolute path"),
                          ({"setup": "x", "folder": "/srv/../etc"}, "`cloud.folder` is an absolute path"),
                          ({"folder": "/srv/app"}, "`cloud.folder` is read only with `cloud.setup`"),
                          ({"setup": "x", "compose": "compose.yml"}, "`cloud.compose` is not read with `cloud.setup`"),
                          ({"setup": "x", "env_file": "test.env"}, "`cloud.env_file` is not read with `cloud.setup`"),
                          ({"setup": "x", "setup_timeout": 10}, "`cloud.setup_timeout` is a whole number of seconds"),
                          ({"setup_timeout": 600}, "`cloud.setup_timeout` is read only with `cloud.setup`"),
                          ({"merged": "yes"}, "`cloud.merged` is true or false")):
        with pytest.raises(ValueError, match=re.escape(says)):
            boxes.settings(section)


def serve_git(root: Path, token: str):
    """A git remote over http that answers only with the connection's own token, as GitHub does a private repository:
    `git http-backend` behind a server that refuses a request without `Authorization: Basic x-access-token:<token>`."""
    import base64
    import http.server
    import threading
    want = "Basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _serve(self):
            if self.headers.get("Authorization") != want:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="git"')
                self.end_headers()
                return
            path, _, query = self.path.partition("?")
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            env = {"PATH": "/usr/bin:/bin", "GIT_PROJECT_ROOT": str(root), "GIT_HTTP_EXPORT_ALL": "1",
                   "PATH_INFO": path, "QUERY_STRING": query, "REQUEST_METHOD": self.command,
                   "CONTENT_TYPE": self.headers.get("Content-Type", ""), "CONTENT_LENGTH": str(len(body)),
                   "HTTP_GIT_PROTOCOL": self.headers.get("Git-Protocol", "")}
            out = subprocess.run(["git", "http-backend"], input=body, capture_output=True, env=env).stdout
            head, _, rest = out.partition(b"\r\n\r\n")
            status = 200
            headers = []
            for line in head.decode().split("\r\n"):
                k, _, v = line.partition(": ")
                if k.lower() == "status":
                    status = int(v.split()[0])
                elif k:
                    headers.append((k, v))
            self.send_response(status)
            for k, v in headers:
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(rest)))
            self.end_headers()
            self.wfile.write(rest)
        do_GET = do_POST = _serve

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_the_github_connection_reads_a_commits_files_with_its_own_token_where_the_machines_git_has_none(tmp_path):
    """In the stack the machine's git holds no sign-in, so a box check's fetch asked for a user name and gave up
    (STK-3195, three tries: "could not read Username for 'https://github.com'"). The connection's fetch, merge and
    archive carry its own token as `_push` does, so they read a remote only that token opens."""
    from fake_http import forge

    root = tmp_path / "srv"
    bare = root / "wx" / "api.git"
    bare.parent.mkdir(parents=True)
    work = tmp_path / "work"
    work.mkdir()
    git = lambda d, *a: subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@x", *a],  # noqa: E731
                                       check=True, capture_output=True, text=True).stdout.strip()
    git(work, "init", "-q", "-b", "main")
    (work / "compose.yml").write_text(COMPOSE)
    git(work, "add", "."), git(work, "commit", "-qm", "main")
    base = git(work, "rev-parse", "HEAD")
    git(work, "checkout", "-q", "-b", "fix")
    (work / "check.sh").write_text("#!/bin/sh\necho ok\n")
    git(work, "add", "."), git(work, "commit", "-qm", "the change")
    head = git(work, "rev-parse", "HEAD")
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], check=True, capture_output=True)
    git(bare, "update-ref", "refs/pull/9/head", head)
    git(bare, "config", "uploadpack.allowFilter", "true")      # a blobless fetch, as GitHub serves one
    server = serve_git(root, "ghp_x")
    try:
        f, _ = forge(clones=tmp_path / "clones", git_remote=f"http://127.0.0.1:{server.server_port}/{{repo}}.git")
        with f.tree("wx/api", head) as archive, tarfile.open(fileobj=archive) as t:
            assert sorted(m.name for m in t.getmembers() if m.isfile()) == ["check.sh", "compose.yml"]
        archive, branch, on, _ = f.merged_tree("wx/api", 9, head)
        with archive:
            assert (branch, on) == ("main", base)
    finally:
        server.shutdown()



def test_the_github_connection_reads_patches_and_history_and_pushes_with_its_own_token_where_the_machines_git_has_none(
        tmp_path):
    """The rest of the connection's git calls that reach a remote, against the same remote only its token opens
    (STK-3647): a change's patches (`_read_patches`), the default branch's commits' files (`_clone_files`) and a land's
    push (`_push`). The credential helper is another process: it answers from a checkout with no install as well."""
    from fake_http import forge

    root = tmp_path / "srv"
    bare = root / "wx" / "api.git"
    bare.parent.mkdir(parents=True)
    work = tmp_path / "work"
    work.mkdir()
    git = lambda d, *a: subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@x", *a],  # noqa: E731
                                       check=True, capture_output=True, text=True).stdout.strip()
    git(work, "init", "-q", "-b", "main")
    (work / "compose.yml").write_text(COMPOSE)
    git(work, "add", "."), git(work, "commit", "-qm", "main")
    git(work, "checkout", "-q", "-b", "fix")
    (work / "check.sh").write_text("#!/bin/sh\necho ok\n")
    git(work, "add", "."), git(work, "commit", "-qm", "the change")
    head = git(work, "rev-parse", "HEAD")
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], check=True, capture_output=True)
    git(bare, "config", "uploadpack.allowFilter", "true")
    git(bare, "config", "http.receivepack", "true")            # a push, as GitHub takes one with the token
    server = serve_git(root, "ghp_x")
    try:
        f, _ = forge(clones=tmp_path / "clones", git_remote=f"http://127.0.0.1:{server.server_port}/{{repo}}.git")
        assert f.patches("wx/api", head, ["check.sh"])["check.sh"].endswith("+echo ok\n")
        files = f._clone_files("wx/api", "main", datetime.now(timezone.utc) - timedelta(days=1))
        assert sorted(files) == [git(work, "rev-parse", "main")] and "wx/api" not in f._clone_failed
        f._push("wx/api", str(work), head, "land/WX-1", "")
        assert git(bare, "rev-parse", "refs/heads/land/WX-1") == head
    finally:
        server.shutdown()

def test_the_github_connection_merges_a_change_onto_its_base_as_the_base_is_now_and_names_a_conflicts_files(tmp_path):
    from fake_http import forge

    origin = tmp_path / "remotes" / "wx" / "api"
    origin.mkdir(parents=True)

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(origin), "-c", "user.name=Dev", "-c", "user.email=dev@x", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(branch: str, **files: str) -> str:
        if git("branch", "--list", branch):
            git("checkout", "--quiet", branch)
        for name, text in files.items():
            (origin / name.replace("_", ".")).write_text(text)
        git("add", ".")
        git("commit", "--quiet", "-m", f"{branch}: {', '.join(files)}")
        return git("rev-parse", "HEAD")
    git("init", "--quiet", "-b", "main")
    commit("main", compose_yml=COMPOSE)
    git("branch", "fix")
    git("branch", "clash")
    head = commit("fix", check_sh="#!/bin/sh\necho ok\n")
    base = commit("main", main_txt="from main\n")
    f, _ = forge(clones=tmp_path / "clones", git_remote=str(tmp_path / "remotes" / "{repo}"))

    def files(archive) -> list[str]:
        with archive, tarfile.open(fileobj=archive) as t:                  # a temporary file (B33)
            return sorted(m.name for m in t.getmembers() if m.isfile())
    archive, branch, on, first = f.merged_tree("wx/api", 9, head)
    assert files(archive) == ["check.sh", "compose.yml", "main.txt"] and (branch, on) == ("main", base)
    later = commit("main", later_txt="main moved on\n")              # main moves: the next merge is onto it
    archive, _, on, tree = f.merged_tree("wx/api", 9, head)
    assert files(archive) == ["check.sh", "compose.yml", "later.txt", "main.txt"] and on == later and tree != first
    git("checkout", "--quiet", "fix")
    git("merge", "--quiet", "--no-edit", "main")                     # brought up to date: it merges to the same files
    assert f.merged_tree("wx/api", 9, git("rev-parse", "HEAD"))[1:] == ("main", later, tree)
    commit("main", compose_yml=COMPOSE + "  # main's edit\n")
    clash = commit("clash", compose_yml=COMPOSE + "  # the change's edit\n")
    with pytest.raises(ValueError, match=r"it does not merge onto main at [0-9a-f]{12}: conflicts in compose\.yml$"):
        f.merged_tree("wx/api", 10, clash)
    with pytest.raises(ValueError, match="git could not merge"):
        f.merged_tree("wx/api", 9, "f" * 40)
    assert (tmp_path / "clones" / "wx-api.merges.git").is_dir()


# --- a repository no box readies (STK-4628) -----------------------------------------------------------------------
class SummaryForge(CheckingForge):
    """A forge that takes the merge check and keeps its repository and whole summary."""

    def check(self, repo, sha, verdict, summary):
        self.checked.append((repo, verdict, summary))


def two_repos(tmp_path: Path, cloud: str = "  repos: [wx/api]\n") -> policy.PolicySet:
    """A team that reads two repositories, wx/api and wx/site, whose box readies wx/api alone (`cloud.repos`)."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-claude]\n")
    (d / "connections.yml").write_text("git:\n  kind: github\n  repos: [wx/api, wx/site]\n"
                                       f"cloud:\n  kind: fakecloud\n{cloud}")
    return policy.load(d)


def test_stk_4628_a_change_in_a_repository_no_box_readies_gets_no_box_and_its_merge_check_waits_for_none(tmp_path):
    """STK-4536's box ran one repository's setup on another's commit, exit 127 on every try, and the merge check waited
    for it with no end. Now the Minter plans no box for it and says why once on its issue, and its merge check passes
    without one, saying so; a change in the repository the box readies still gets its box and waits for it."""
    pol = two_repos(tmp_path)
    assert pol.boxed == ("wx/api",) and pol.readies("wx/api") and pol.readies("api") and not pol.readies("wx/site")
    cfg, rest = boxes.settings({"kind": "fakecloud", "repos": ["wx/api"]})
    assert (cfg.repos, rest) == (("wx/api",), {"kind": "fakecloud"})     # the cloud's own settings never get it
    site = {"ref": "wx/site#6", "repo": "wx/site", "number": 6, "issue": "WX-7", "sha": SHA1, "at": mins(1)}
    forge = SummaryForge([site, change()], {SHA1: dict(TREE)})
    w = World(tmp_path, pol, Board([issue(verify="./check.sh")]), forge, cfg=cfg)
    w.run(2)
    checked = {repo: (verdict, summary) for repo, verdict, summary in forge.checked}
    assert checked["wx/api"][0] == "pending" and checked["wx/api"][1].startswith("Waits for the box check")
    assert checked["wx/site"][0] == "success"
    assert ("No box check for wx/site#6: the box's setup readies only wx/api (`cloud.repos`). It waits for no box "
            "check.") in checked["wx/site"][1]
    res = w.check(3)
    assert len(w.cloud.made) == 1 and res.unready == ["wx/site#6"] * 3
    assert [r.refs[0] for r in w.box_rows()] == [f"git:{REF}"]
    said = [t for where, t in w.board.posted if where == "WX-7" and t.startswith("No box check")]
    assert said == ["No box check for wx/site#6: the box's setup readies only wx/api (`cloud.repos`). Its merge check "
                    "waits for no box, and WX-7 needs no `verify_with` for one."]
    assert [t.rule for t in w.ledger.transitions("git:wx/site#6") if t.rule.startswith("minter.")] == ["minter.unready"]
    assert w.verdicts()[0].startswith("Verified on box: pass (exit 0) for wx/api@")


def test_stk_4628_without_cloud_repos_a_box_readies_every_repository_and_a_stray_name_is_refused(tmp_path):
    assert two_repos(tmp_path / "a", cloud="").boxed is None and boxes.Settings().repos is None
    assert two_repos(tmp_path / "b", cloud="").readies("wx/site") and boxes.readies(None, "wx/site")
    with pytest.raises(policy.PolicyError, match="`cloud.repos` names wx/web, which `git.repos` does not list"):
        two_repos(tmp_path / "c", cloud="  repos: [wx/web]\n")
    for bad in ([], "wx/api", ["api"]):
        with pytest.raises(ValueError, match="`cloud.repos` lists the repositories a box readies"):
            boxes.settings({"kind": "fakecloud", "repos": bad})


# --- paths that name a check's parts, and checks a pot pays for (STK-4783) -----------------------------------------
class PathsForge(SummaryForge):
    """A forge whose changes each touch their own `paths`."""

    def open_changes(self):
        listed = {c["ref"]: c for c in self.changes}
        return [{**c, "paths": listed[c["ref"]].get("paths", ["app.py"])} for c in super().open_changes()]


def ruled(tmp_path: Path, cloud: str = "", prices: str = "") -> policy.PolicySet:
    """A team whose box readies wx/api alone, with `cloud.parts` rows (`cloud`) and pots (`prices`)."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-claude]\n")
    (d / "connections.yml").write_text("git:\n  kind: github\n  repos: [wx/api, wx/site]\n"
                                       f"cloud:\n  kind: fakecloud\n  repos: [wx/api]\n{cloud}")
    if prices:
        (d / "prices.yml").write_text((d / "prices.yml").read_text() + prices)
    return policy.load(d)


REPLAYS = """\
  parts:
    - {paths: ["api:compiler/src/*", "wx/api:api/app/*"], issues: [WX-50, WX-51]}
    - {paths: ["api/app/*"], issues: [WX-52, WX-50]}
"""


def test_stk_4783_a_change_to_the_compiler_and_the_api_runs_the_replays_a_row_names_each_once(tmp_path):
    """STK-4729's range: its change touched the compiler and the api, its issue's `verify_with` named five checks and
    no replay, and only the release candidate found the replay miss. A `cloud.parts` row now adds each replay's own
    part to the change's own box check, each once (WX-50 twice named, WX-53 by an equal command), never followed
    through the replay issue's own `verify_with` (WX-51 names the slow WX-60); the merge check waits for that check
    and reads the same parts."""
    pol = ruled(tmp_path, REPLAYS + "    - {paths: ['*.py'], issues: [WX-53]}\n")
    assert pol.box_rows[0] == (("api:compiler/src/*", "wx/api:api/app/*"), ("WX-50", "WX-51"))
    cfg, rest = boxes.settings({"kind": "fakecloud", "repos": ["wx/api"], "parts": [{"paths": ["*"], "issues": ["X-1"]}]})
    assert rest == {"kind": "fakecloud"}                    # the cloud connection never gets the rows
    c = {**change(), "paths": ["compiler/src/remake.py", "api/app/judge.py", "app.py"]}
    forge = PathsForge([c], {SHA1: dict(TREE)})
    held = [issue(verify="./check.sh", verify_with="WX-11, WX-12, WX-13, WX-14, WX-15"),
            *(issue(f"WX-{n}", verify=f"echo part {n}") for n in (11, 12, 14, 15)),
            issue("WX-13", verify="echo part 13", verify_with="WX-50"),
            issue("WX-50", verify="echo scan replay"), issue("WX-51", verify="echo chat replay", verify_with="WX-60"),
            issue("WX-52", verify="echo api replay"), issue("WX-53", verify="echo scan replay"),
            issue("WX-60", verify="echo golden prompts, an hour")]
    w = World(tmp_path, pol, Board(held), forge, cfg=cfg)
    w.run(2)
    [(_, verdict, summary)] = forge.checked
    assert verdict == "pending" and summary.startswith("Waits for the box check")
    res = w.check(3)
    assert (res.passed, res.failed) == (1, 0)
    [text] = w.verdicts()
    assert ("Its parts, each run once, one after another: WX-7, WX-11, WX-12, WX-13, WX-50 (also WX-53), WX-14, WX-15, "
            "WX-51, WX-52.") in text
    assert "golden prompts" not in text
    want = minter.wanted({**c, "issue_from": "title"}, w.ledger, pol)
    assert want.ruled == ("WX-50", "WX-51", "WX-52", "WX-53") and "WX-60" not in want.command
    assert w.box_rows()[0].data["verdict"]["ruled"] == ["WX-50", "WX-51", "WX-52", "WX-53"]
    w.run(7)
    assert forge.checked[-1][1] == "success"                # the gate read the same key, and its pass


def test_stk_4783_a_change_no_row_names_gets_no_part_and_an_issue_asking_none_gets_a_check_from_a_row_alone(tmp_path):
    """A change under web/ gets no replay part, and an issue that asks nothing gets no box; a change of an issue that
    asks nothing gets a box check of the rows' parts alone when it touches their paths, and waits for it."""
    pol = ruled(tmp_path, REPLAYS)
    w = World(tmp_path, pol, Board([issue(verify="./check.sh", verify_with="WX-11"), issue("WX-8"),
                                    issue("WX-11", verify="echo part 11"), issue("WX-50", verify="echo scan replay"),
                                    issue("WX-51", verify="echo chat replay")]),
              PathsForge([], {SHA1: dict(TREE)}))
    w.run(1)
    led = w.ledger
    web = {**change(), "paths": ["web/src/page.tsx"]}
    assert minter.wanted(web, led, pol).names == ["WX-7", "WX-11"]
    assert minter.wanted({**web, "issue": "WX-8"}, led, pol) is None
    api = {**change(6, "WX-8"), "paths": ["api/app/x.py"]}
    want = minter.wanted(api, led, pol)
    assert (want.verify, want.names, want.ruled) == (None, ["WX-50", "WX-51"], ("WX-50", "WX-51", "WX-52"))  # WX-52:
    #                                                                       an issue the ledger holds no row of adds none
    assert minter.wanted({**api, "repo": "wx/site", "ref": "wx/site#6"}, led, pol) is None     # no box readies it
    w.forge.changes = [{**api, "at": mins(1)}]
    w.check(2)
    assert w.verdicts()[0].startswith("Verified on box: pass (exit 0) for wx/api@")
    assert not [t for _, t in w.board.posted if t.startswith("No box check")]


PRICES = """\
caps:
  replays:
    month: 1
    task: 0.75
    counts: approved
    box_checks:
      - {match: "record --grep", per_run: 0.3}
"""


def test_stk_4783_a_paid_box_check_past_its_pots_month_is_refused_before_any_box_starts_and_says_why(tmp_path):
    """A pot's `box_checks` row prices a check whose command records replays: with this month's runs at 0.80 of its 1.00
    cap, a run of 0.30 would pass it, so no box starts, and its issue hears once which pot, what it spent and its cap."""
    pol = ruled(tmp_path, prices=PRICES)
    assert spend.box_pot("bash x.sh record --grep @chat", pol) == ("replays", 0.3)
    assert spend.box_pot("bash x.sh replay", pol) is None
    w = world(tmp_path, pol, verify="echo record --grep chat")
    spend.box_run("WX-1", "box:seed#started:1", "replays", 0.8, "an earlier record", pol, w.ledger, mins(0))
    for n in (2, 3, 4):
        res = w.run(n)
        assert res.refused == [REF] and res.created == 0
    assert w.cloud.made == {} and w.box_rows() == []
    [(where, text)] = w.board.posted
    assert where == "WX-7" and text == (
        "No box check of wx/api@111111111111 starts: the replays pot has spent USD 0.80 of its USD 1.00 cap for "
        "December 2026, and a run costs USD 0.30. It runs once the pot has room, in a new month or under a higher cap "
        "(prices.yml `caps.replays`, or `pot replays <month>/<task>` on the control issue).")
    assert [t.rule for t in w.ledger.transitions(f"git:{REF}") if t.rule.startswith("spend.")] == ["spend.box_over"]
    assert spend.burn("replays", w.ledger, month="2026-12") == 0.8


def test_stk_4783_a_paid_box_check_under_its_pot_runs_and_each_run_is_counted_against_it(tmp_path):
    """Under the cap the check runs, and its run is one approved `spend` row on the pot, which the pot's month and the
    task's burn count; a second run past the task cap is refused, naming the task. STK-6383: a request's approved step
    pays for its runs, so three runs of 0.30 under a step of 0.90 start and count once, and a fourth counts on top."""
    pol = ruled(tmp_path, prices=PRICES)
    w = world(tmp_path, pol, verify="echo record --grep chat")
    res = w.check(2)
    assert (res.passed, res.refused) == (1, [])
    [row] = [r for r in spend.steps(w.ledger) if r.data.get("box")]
    assert row.id.startswith("pot:WX-7:box:") and (row.state, row.data["usd"], row.data["pot"]) == ("approved", 0.3,
                                                                                                     "replays")
    assert spend.burn("replays", w.ledger, month="2026-12") == 0.3 == spend.burn("replays", w.ledger, root="WX-7")
    assert [t.rule for t in w.ledger.transitions(row.id)] == ["spend.box_run"]
    spend.box_run("WX-7", "box:seed#started:1", "replays", 0.3, "an earlier record", pol, w.ledger, mins(5))
    assert spend.box_refused("WX-7", "replays", 0.3, pol, w.ledger, mins(6)) == (
        "the replays pot has spent USD 0.60 of its USD 0.75 cap for one task, on WX-7, and a run costs USD 0.30")
    assert spend.box_refused("WX-9", "replays", 0.3, pol, w.ledger, mins(6)) is None

    pol = ruled(tmp_path / "step", prices=PRICES.replace("month: 1", "month: 2").replace("task: 0.75", "task: 1.5"))
    w.ledger.put(Row(id="pot:WX-20:c1", kind="spend", state="approved", opened=mins(7), updated=mins(7),
                     data={"request": "WX-20", "root": "WX-20", "pot": "replays", "usd": 0.9,
                           "approved_at": mins(7).isoformat()}))
    assert spend.burn("replays", w.ledger, month="2026-12") == 1.5          # WX-7's two runs and the step
    for n in range(1, 5):
        assert spend.box_refused("WX-20", "replays", 0.3, pol, w.ledger, mins(7 + n)) is None
        spend.box_run("WX-20", f"box:s#started:{n}", "replays", 0.3, "a record", pol, w.ledger, mins(7 + n))
        assert spend.burn("replays", w.ledger, root="WX-20") == (0.9 if n < 4 else 1.2)
    assert spend.burn("replays", w.ledger, month="2026-12") == 1.8
    assert spend.box_refused("WX-20", "replays", 0.3, pol, w.ledger, mins(12)) == (
        "the replays pot has spent USD 1.80 of its USD 2.00 cap for December 2026, and a run costs USD 0.30")


RECORDS = PRICES.replace("per_run: 0.3}", "per_run: 0.3, record: true}")


@pytest.mark.parametrize("prices, verify, held", [
    (RECORDS, "echo record --grep chat", True),
    (PRICES, "echo record --grep chat", False),
    (PRICES.replace("per_run: 0.3}", "per_run: 0.3, record: false}"), "echo record --grep chat", False),
    (RECORDS, "echo replay --grep chat", False),
], ids=["a record row's pass holds", "a priced row that does not say it records merges", "record false merges",
        "a check no row prices merges"])
def test_stk_5667_only_the_pass_of_a_row_that_says_it_records_holds_the_merge(tmp_path, prices, verify, held):
    """STK-5663's first head held a README line, its `verify` recorded replays, and the record's pass merged it with no
    recording. A pass of a check whose prices.yml `box_checks` row says `record: true` holds the merge, saying to commit
    its recordings and put `verify` back. A priced check whose row does not say so, such as one that calls a model
    provider each run, is the change's own check: its pass merges as before, as does a check no row prices."""
    w = World(tmp_path, ruled(tmp_path, prices=prices), Board([issue(verify=verify)]),
              SayingForge([change()], {SHA1: dict(TREE)}))
    w.check(2)
    w.run(5)
    assert w.verdicts()[0].startswith("Verified on box: pass (exit 0) for wx/api@111111111111")
    w.run(6)
    held_at = (SHA1, "pending", "Waits for the box check at a new head: the pass at wx/api@111111111111 was a record run "
                                "(prices.yml `caps.replays.box_checks`); commit its recordings and put `verify` back, "
                                "and it merges once the check passes at that head.")
    assert w.forge.checked[-1] == held_at if held else w.forge.checked[-1][:2] == (SHA1, "success")
    j = w.ledger.get(f"git:{REF}").data["judged"]
    assert (j["why"] == "box", j["box"]["verdict"], j["box"].get("record")) == (held, "pass", "replays" if held else None)


def test_stk_5667_a_record_runs_pass_holds_the_merge_and_the_replays_pass_at_the_next_head_merges_it(tmp_path):
    """The record's pass holds the merge; the next head, with its recordings committed and `verify` put back to the
    replay, which no pot prices, merges on its own pass, and the replay pays nothing."""
    pol = ruled(tmp_path, prices=RECORDS)
    forge = SayingForge([change()], {SHA1: dict(TREE), SHA2: {**TREE, "recorded.json": "{}"}})
    w = World(tmp_path, pol, Board([issue(verify="echo record --grep chat")]), forge)
    w.check(2)
    w.run(5)
    assert forge.checked[-1][:2] == (SHA1, "pending")
    assert w.ledger.get(f"git:{REF}").data["judged"]["box"]["record"] == "replays"

    w.board.held.append(edited(6, verify="echo replay --grep chat"))   # the recordings committed, `verify` put back
    forge.changes[0]["sha"] = SHA2
    w.run(7)
    assert forge.checked[-1] == (SHA2, "pending", "Waits for the box check at wx/api@222222222222: it merges once the "
                                                  "check passes there.")
    w.cloud.settle()
    w.run(8)
    w.cloud.settle()
    w.run(9)
    w.run(10)
    assert w.verdicts()[1].startswith("Verified on box: pass (exit 0) for wx/api@222222222222")
    assert forge.checked[-1][:2] == (SHA2, "success")
    assert "record" not in w.ledger.get(f"git:{REF}").data["judged"]["box"]
    assert spend.burn("replays", w.ledger, month="2026-12") == 0.3      # the replay paid nothing


def test_stk_4783_box_checks_price_only_a_pot_and_their_match_is_a_regular_expression(tmp_path):
    with pytest.raises(policy.PolicyError, match="box_checks names the box checks that draw on a pot"):
        ruled(tmp_path / "a", prices="caps:\n  ci: {month: 5, box_checks: [{match: x, per_run: 1}]}\n")
    with pytest.raises(policy.PolicyError, match="row 1's `match` is not a regular expression"):
        ruled(tmp_path / "b", prices="caps:\n  p: {month: 5, counts: approved, box_checks: [{match: '(', per_run: 1}]}\n")
    with pytest.raises(policy.PolicyError, match="per_run"):
        ruled(tmp_path / "c", prices="caps:\n  p: {month: 5, counts: approved, box_checks: [{match: x}]}\n")
    with pytest.raises(policy.PolicyError, match="record is true or false"):
        ruled(tmp_path / "d", prices="caps:\n  p: {month: 5, counts: approved, box_checks: [{match: x, per_run: 1, "
                                     "record: 'yes'}]}\n")
    with pytest.raises(policy.PolicyError, match=r"cloud.parts\[0\] names its `paths` and its `issues`"):
        policy.checked("connections.yml", {"cloud": {"kind": "fakecloud", "parts": [{"paths": ["*"]}]}})


def test_stk_4783_a_rows_path_that_only_echoes_main_adds_no_part_as_the_merge_check_reads_it(tmp_path):
    """A runtime's commit of main's file onto the branch is no path of the change's own: the Minter reads the rows over
    the paths less main's echoes (`net`), as the merge check does, so both name the same parts and the same key. A
    check only an echo's row asked is none."""
    pol = ruled(tmp_path, "  parts:\n    - {paths: ['.mandately/*'], issues: [WX-50]}\n")
    w = World(tmp_path, pol, Board([issue(verify="./check.sh"), issue("WX-8"), issue("WX-50", verify="echo replay")]),
              EchoForge([], {}))
    w.run(1)
    c = {**change(), "files": APP + [ECHO], "paths": ["app.py", ECHO["path"]], "issue_from": "title"}
    raw = minter.wanted(c, w.ledger, pol)
    assert raw.names == ["WX-7", "WX-50"]
    netted = minter._netted(raw, c, w.forge, {}, minter.BoxResult(), w.ledger, pol)
    assert (netted.names, netted.ruled) == (["WX-7"], ())
    assert netted.key == minter.wanted(minter.net(w.forge, c, MAIN), w.ledger, pol).key
    assert minter._netted(minter.wanted({**c, "issue": "WX-8"}, w.ledger, pol), {**c, "issue": "WX-8"}, w.forge, {},
                          minter.BoxResult(), w.ledger, pol) is None


@pytest.mark.parametrize("section, why", [
    ({"before": "yes"}, "`cloud.before` is true or false"),
    ({"grid": 0}, "`cloud.grid` is your spacing unit, a whole number of pixels from 1 to 64"),
    ({"grid": True}, "`cloud.grid` is your spacing unit"),
    ({"tokens": "/etc/tokens.json"}, "`cloud.tokens` is the path of your design tokens' file in the repository"),
    ({"tokens": "../tokens.json"}, "`cloud.tokens` is the path")])
def test_the_look_kits_cloud_settings_name_a_wrong_value(section, why):
    with pytest.raises(ValueError, match=re.escape(why)):
        boxes.settings(section)
    got, _ = boxes.settings({"before": True, "grid": 8, "tokens": "design/tokens.json"})
    assert (got.before, got.grid, got.tokens) == (True, 8, "design/tokens.json")
    assert (boxes.Settings().before, boxes.Settings().grid, boxes.Settings().tokens) == (False, boxes.GRID, None)
