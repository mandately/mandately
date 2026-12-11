"""What clears each finding about Mandately's own stack and sources that the default pack's `other_kinds` row read until
STK-5364, when it claimed three sorts by hand clear each kind it reads: `look again`, `wake Conductor` and `wait`
(ACTS). Each kind was built on a made ledger where the watch's pass finds it, each of the three sorts taken through the
`heal` tool as the doctor takes it, a woken Conductor making the one move on the board the doctor's words ask of it,
and the next pass read.

Most of these kinds are about the stack (the scheduler, the runner, test boxes, a team's checks, the rules' files),
not about an issue: a `wait` on one is refused, as it names no issue to hold, `look again` is refused, as Mandately
keeps no read of it to drop, and a wake reaches the Conductor on the control issue, where no move on the board touches
what the watch reads. Where the subject has an issue, the tool takes a `wait` and a `look again`, but neither detector
reads a wait or the board read it drops, so the finding stands. Only two kinds clear: a change's box setup that failed
at its head (`box_setup`), and the merge that waits on its box's verdict (`held_merges`), once the woken Conductor
gives `recheck` a new value in the issue's metadata, as the Minter's own note on a box it gave up says: the row `moves`
reads those two now, and names that wake (READ_BY). `CLEARS` holds what clears, proven as tests/test_clears_by.py
proves a row's act; `CLEARS_NOT` what does not and why, each now refused by the row that reads the kind (`refuses`).
Every name and time here is made up for the test."""
from __future__ import annotations

import json
from typing import Callable

import pytest

from mandately.core import checks, ends, health, minter, notify, said, shipper, watch
from mandately.core.ledger import Row, Transition
from test_clears_by import NOW, PACK, Case, found, move, proves, refuses, row_of, start
from test_heals import CONTROL, issue
from test_intake import mins

ACTS = ("look again", "wake Conductor", "wait")         # what `other_kinds` named before STK-5364
READ_BY = {"box_setup": "moves", "held_merges": "moves"}   # else `other_kinds`


def at(n: float) -> str:
    return mins(n).isoformat()


def case(tmp_path, act: str, kind: str, subject: str, build: Callable, work: str = "") -> Case:
    """The default pack's team and ledger, `build(pol, led)` putting on it what the watch finds `kind` on; `work`, the
    issue the subject's finding is about ("" for none: the tool's sorts go to the control issue). A `look again` on
    work finds the board read the watch keeps of it, so the act has something to drop (core.heals `look_again`). The
    woken Conductor's move closes that work, unless the kind's builder gives another; with no work it has none."""
    pol, reg, led, board = start(tmp_path)
    build(pol, led)
    if work:
        if led.get(f"board:{work}") is None:
            issue(led, work, metadata={})
        if act == "look again":
            led.set_mark(f"{watch.READ}{work}", at(NOW - 5))
    moves = {"wake Conductor": lambda: move(pol, led, work, "done")} if work else {}
    return Case(pol, reg, led, board, kind, subject, issue=work or CONTROL, then=moves)


# --- the kinds, each a ledger the watch finds it on at NOW ---------------------------------------------------------
def stuck_projects(tmp_path, act: str) -> Case:
    """Project Pilot at `launch`, a stage playbooks.yml does not name, so no word moves it on."""
    return case(tmp_path, act, "stuck_projects", f"{checks.PROJECT}Pilot",
                lambda pol, led: led.set_mark(f"{checks.STAGE_MARK}Pilot", "launch"))


def ended_rules(tmp_path, act: str) -> Case:
    """A selection.yml row whose `until` came on 1 November."""
    def build(pol, led):
        pol.selection = {**(pol.selection or {}),
                         "frozen": [{"when": ["backlog"], "then": "skip", "why": "B6: frozen", "until": "2026-11-01"}]}
    return case(tmp_path, act, "ended_rules", f"{ends.FILE}:frozen[0]", build)


def untriaged(tmp_path, act: str) -> Case:
    """An alert's incident with no triage note, its issue WX-30."""
    def build(pol, led):
        led.put(Row(id="incident:grafana:err1@x", kind="incident", state="open", opened=mins(NOW - 20),
                    updated=mins(NOW - 20), data={"key": "err1", "name": "High error rate", "issue": "WX-30"}))
        issue(led, "WX-30", metadata={})
    c = case(tmp_path, act, "untriaged", "incident:grafana:err1@x", build)
    c.then["wake Conductor"] = lambda: move(c.pol, c.led, "WX-30", "done")
    return c


def alone_unshipped(tmp_path, act: str) -> Case:
    """WX-14, class D work that ships alone, its merged code 30 hours without a deploy, past `alone_wait_h` 24."""
    def build(pol, led):
        pol.ship = {**(pol.ship or {}), "alone_wait_h": 24}
        led.set_mark(shipper.ALONE_WAITS, json.dumps([{"key": "WX-14", "row": "board:WX-14", "class": "D",
                                                       "repos": ["wexby/api"], "since": at(NOW - 30 * 60)}]))
    return case(tmp_path, act, "alone_unshipped", "board:WX-14", build, "WX-14")


def after_failed(tmp_path, act: str) -> Case:
    """A departure's ask waits on the app's train behind the web's, whose deploy failed after its `ship` (WX-16)."""
    def build(pol, led):
        led.set_mark(f"{shipper.ASKING}dep-1", json.dumps({
            "kind": "departure", "issue": CONTROL, "event": "dep-1", "at": at(NOW - 180),
            "pins": {"wexby/api": "c" * 40}, "named": ["WX-15"], "asked": ["wexby/api (web.yml)"],
            "behind": [{"unit": "wexby/api (app.yml)", "follows": "wexby/api (web.yml)", "how": "failed",
                        "issue": "WX-16", "at": at(NOW - 120)}]}))
    return case(tmp_path, act, "after_failed", "board:WX-16", build, "WX-16")


def unverdicted(tmp_path, act: str) -> Case:
    """A release candidate for WX-40 whose box came up 5 hours ago with no verdict."""
    def build(pol, led):
        led.set_mark(f"{minter.CANDIDATE}api", json.dumps({"repo": "wexby/api", "sha": "c" * 40, "issue": "WX-40",
                                                           "verify": "make check"}))
        led.put(Row(id="box:candidate:api/1", kind="box", state="up", opened=mins(NOW - 300), updated=mins(NOW - 300),
                    refs=["git:candidate:api"]))
        issue(led, "WX-40", metadata={})
    c = case(tmp_path, act, "unverdicted", f"{minter.CANDIDATE}api", build)
    c.then["wake Conductor"] = lambda: move(c.pol, c.led, "WX-40", "done")
    return c


def unpushed_notices(tmp_path, act: str) -> Case:
    """A notice about WX-5's ask the team chat refused twice."""
    def build(pol, led):
        led.set_mark(f"{notify.MARK}slack:ask:board:WX-5/asks/e1", json.dumps({
            "state": "failed", "at": at(NOW - 30), "tries": 2, "kind": "ask", "text": "WX-5 waits for a `release`.",
            "error": "slack: the webhook answered HTTP 404: no_service"}))
    return case(tmp_path, act, "unpushed_notices", "ask:board:WX-5/asks/e1", build)


def proposals(tmp_path, act: str) -> Case:
    """A rule change the watch proposed, its pull request open."""
    return case(tmp_path, act, "proposals", "policy:classes.C.start/2", lambda pol, led: led.put(Row(
        id="policy:classes.C.start/2", kind="proposal", state="open", opened=mins(NOW - 420), updated=mins(NOW - 420),
        data={"rule": "classes.C.start", "round": 2, "pull_request": "wexby/rules#2",
              "title": "Class C work starts without a release"})))


def stack(tmp_path, act: str) -> Case:
    """The scheduler quiet for an hour, its gap open."""
    return case(tmp_path, act, "stack", "scheduler", lambda pol, led: led.set_mark(notify.BEAT, json.dumps(
        {"beat": at(NOW - 60), "gap": {"since": at(NOW - 60)}})))


def isolation(tmp_path, act: str) -> Case:
    """The runner's isolation check found 2 things 5 minutes ago."""
    return case(tmp_path, act, "isolation", "", lambda pol, led: led.set_mark(
        health.ISOLATION, health.isolation_mark(mins(NOW - 5), 2, 3, 2)))


def runner(tmp_path, act: str) -> Case:
    """A job for WX-21 on the runner's queue 10 minutes, no runner taking it."""
    return case(tmp_path, act, "runner", "board:WX-21", lambda pol, led: led.set_mark(
        f"{health.RUNNER_JOBS}{at(NOW - 10)}:j1", json.dumps({"id": "j1", "issue": "WX-21", "agent": "Builder"})),
        "WX-21")


def boxes(tmp_path, act: str) -> Case:
    """A test box still up 2 hours past its time."""
    return case(tmp_path, act, "boxes", "box:wx/api#5/1", lambda pol, led: led.put(Row(
        id="box:wx/api#5/1", kind="box", state="up", opened=mins(NOW - 600), updated=mins(NOW - 600),
        data={"name": "mandately-1", "until": at(NOW - 120)})))


def _gave_up(pol, led) -> None:
    """Change wexby/api#20 for WX-20, whose issue asks a box check: its merge check waits on the box, and the Minter
    gave up readying one at its head, the setup's script missing (exit 127) each of its tries."""
    issue(led, "WX-20", state="in_review", metadata={"verify": "make check"})
    led.put(Row(id="git:wexby/api#20", kind="land", state="open", opened=mins(NOW - 180), updated=mins(NOW - 180),
                data={"repo": "wexby/api", "number": 20, "head_sha": "20" * 20, "issue": "WX-20",
                      "issue_from": "title", "judged": {"sha": "20" * 20, "why": "box", "since": at(NOW - 120)}}))
    want = minter.wanted(minter.at_row(led.get("git:wexby/api#20")), led, pol)
    led.put(Row(id="box:wexby/api#20/1", kind="box", state="dropped", opened=mins(NOW - 180), updated=mins(NOW - 120),
                closed=mins(NOW - 120), refs=["git:wexby/api#20"]))
    for i in range(minter.SETUP_TRIES):
        led.record(Transition("box:wexby/api#20/1", mins(NOW - 150 + 10 * i), "dropped", "mandately", "bot",
                              event=f"box:{want.key}#setup:{i}", verdict="record", rule="minter.setup",
                              reason="`setup` did not ready the box (exit 127)", data={"key": want.key, "n": i}))


def _recheck(c: Case) -> Callable[[], None]:
    """The woken Conductor gives WX-20's `recheck` a new value, as the Minter's note on a box it gave up says
    (core.minter `gave_up_line`): a new check at the same head, whose key no failed setup carries."""
    return lambda: c.board.set_metadata("WX-20", {"recheck": "1"})


def box_setup(tmp_path, act: str) -> Case:
    c = case(tmp_path, act, "box_setup", "git:wexby/api#20", _gave_up, "WX-20")
    c.then["wake Conductor"] = _recheck(c)
    c.says["wake Conductor"] = "No box readies for WX-20's change at its head. Give `recheck` a new value."
    return c


def held_merges(tmp_path, act: str) -> Case:
    c = case(tmp_path, act, "held_merges", "git:wexby/api#20", _gave_up, "WX-20")
    c.then["wake Conductor"] = _recheck(c)
    c.says["wake Conductor"] = "WX-20's merge waits on a box verdict that will not come. Give `recheck` a new value."
    return c


def orphan_boxes(tmp_path, act: str) -> Case:
    """A box of this ledger's whose delete failed, still deleting."""
    return case(tmp_path, act, "orphan_boxes", "box:orphan/77", lambda pol, led: led.put(Row(
        id="box:orphan/77", kind="box", state="deleting", opened=mins(NOW - 60), updated=mins(NOW - 60),
        data={"id": "77", "name": "mandately-77"})))


def ci_unstarted(tmp_path, act: str) -> Case:
    """Change wexby/api#21 for WX-21 passed its merge check, and its CI never started at its head."""
    def build(pol, led):
        led.put(Row(id="git:wexby/api#21", kind="land", state="open", opened=mins(NOW - 180), updated=mins(NOW - 180),
                    data={"repo": "wexby/api", "number": 21, "head_sha": "21" * 20, "issue": "WX-21",
                          "issue_from": "title", "judged": {"sha": "21" * 20, "why": "passed", "since": at(NOW - 120),
                                                            "waits": {"why": "no_run", "since": at(NOW - 120)}}}))
    return case(tmp_path, act, "ci_unstarted", "git:wexby/api#21", build, "WX-21")


def _reported(kind: str, subject: str):
    """What the hygiene job found of `kind` half an hour ago (core.said `found`)."""
    def build(tmp_path, act: str) -> Case:
        return case(tmp_path, act, kind, f"found:{subject}", lambda pol, led: said.found(
            led, kind, [subject], f"hygiene: {kind}", "hygiene", mins(NOW - 30)))
    return build


orphan_pulls = _reported("orphan_pulls", "wexby/api#9")
dirty_checkout = _reported("dirty_checkout", "/srv/team/app")


def steward_canary(tmp_path, act: str) -> Case:
    """The Steward's last canary failed on WX-50, and the owner has said no `go` there since."""
    def build(pol, led):
        led.put(Row(id="canary:steward:1", kind="canary", state="FAIL", opened=mins(NOW - 180),
                    updated=mins(NOW - 120), closed=mins(NOW - 120), outcome="FAIL",
                    data={"issue": "WX-50", "agent": "Steward", "sha": "c" * 40, "nonce": "abc123"}))
        issue(led, "WX-50", metadata={})
    c = case(tmp_path, act, "steward_canary", "canary:steward:1", build)
    c.then["wake Conductor"] = lambda: move(c.pol, c.led, "WX-50", "done")
    return c


def seats(tmp_path, act: str) -> Case:
    """The build seat at its usage limit until 11:00 tomorrow."""
    return case(tmp_path, act, "seats", "seat:build", lambda pol, led: led.put(Row(
        id="seat:build", kind="seat", state="limited", opened=mins(NOW - 30), updated=mins(NOW - 30),
        data={"limit": {"until": at(NOW + 16 * 60), "since": at(NOW - 30), "run": "board:WX-2/runs/s1"}})))




KINDS: dict[str, Callable] = {
    "stuck_projects": stuck_projects, "ended_rules": ended_rules, "untriaged": untriaged,
    "alone_unshipped": alone_unshipped, "after_failed": after_failed, "unverdicted": unverdicted,
    "unpushed_notices": unpushed_notices, "proposals": proposals, "stack": stack, "isolation": isolation,
    "runner": runner, "boxes": boxes, "box_setup": box_setup, "orphan_boxes": orphan_boxes,
    "ci_unstarted": ci_unstarted, "held_merges": held_merges, "orphan_pulls": orphan_pulls,
    "dirty_checkout": dirty_checkout, "steward_canary": steward_canary, "seats": seats}

# --- what clears, and what does not ------------------------------------------------------------------------------
CLEARS = {("box_setup", "wake Conductor"), ("held_merges", "wake Conductor")}

NO_READ = "refused: Mandately keeps no read of it to drop, its facts name no `marks` and it is about no issue"
NO_ISSUE = "refused: it is about no issue, so no wait holds it"
READS_NO_READ = "taken, but the detector reads no board read of the issue: the finding stands"
READS_NO_WAIT = "taken, but the detector reads no wait on the issue: the finding stands"
NOT = {     # kind: why `look again`, `wake Conductor` and `wait` leave it, in that order
    "stuck_projects": (NO_READ, "health.py:1570 reads the project's stage, set by its block on the board (the owner's) "
                       "and named by playbooks.yml: no move on an issue changes either", NO_ISSUE),
    "ended_rules": (NO_READ, "health.py:1582 reads selection.yml's rows whose `until` came: only a change to the rules "
                    "ends it", NO_ISSUE),
    "untriaged": (NO_READ, "health.py:1642 reads the incident row's triage `note`, which only Mandately's incidents "
                  "pass writes (core.incidents:717): closing its issue leaves the row as it is", NO_ISSUE),
    "alone_unshipped": (READS_NO_READ, "health.py:1650 reads the Shipper's `alone-waits` mark, which only a deploy "
                        "empties: closing the work leaves the mark", READS_NO_WAIT),
    "after_failed": (READS_NO_READ, "health.py:1665 reads a departure's ask mark, `behind` a failed deploy: only the "
                     "deploy's fix ends it, closing the leader's issue does not", READS_NO_WAIT),
    "unverdicted": (NO_READ, "health.py:1873 reads the Minter's candidate mark and its box rows: closing the "
                    "candidate's issue leaves both, only a verdict ends it", NO_ISSUE),
    "unpushed_notices": (NO_READ, "health.py:1682 reads the chat notice's mark, `failed` until the stack pushes it",
                         NO_ISSUE),
    "proposals": (NO_READ, "health.py:1690 reads the proposal row, open while its pull request waits for the owner's "
                  "go on the forge", NO_ISSUE),
    "stack": (NO_READ, "health.py:1899 reads the scheduler's beat mark: only the scheduler's own beat ends its gap",
              NO_ISSUE),
    "isolation": (NO_READ, "health.py:1742 reads the runner check's `runner:isolation` mark: only its next run with "
                  "nothing found ends it", NO_ISSUE),
    "runner": (READS_NO_READ, "health.py:1917 reads the runner's queue marks: the job stays queued until a runner "
               "takes it, whatever the issue's state", READS_NO_WAIT),
    "boxes": (NO_READ, "health.py:1758 reads the box row past its `until`: only the box's delete closes it", NO_ISSUE),
    "box_setup": (READS_NO_READ, None, READS_NO_WAIT),
    "orphan_boxes": (NO_READ, "health.py:1939 reads the box row still deleting (or a check's report of a box): only "
                     "the box's delete, or the report's end, ends it", NO_ISSUE),
    "ci_unstarted": (READS_NO_READ, "health.py:1978 reads the change's merge-check wait `no_run`: only CI starting at "
                     "its head (a forge's run or a push) ends it, closing its issue leaves the change open",
                     READS_NO_WAIT),
    "held_merges": (READS_NO_READ, None, READS_NO_WAIT),
    "orphan_pulls": (NO_READ, "health.py:2011 reads what the hygiene job found (core.said `reported`): only its next "
                     "list, or FOUND_FOR (25 h), ends it", NO_ISSUE),
    "dirty_checkout": (NO_READ, "health.py:2011 reads what the hygiene job found (core.said `reported`): only its next "
                       "list, or FOUND_FOR (25 h), ends it", NO_ISSUE),
    "steward_canary": (NO_READ, "health.py:1791 reads the Steward's last canary: only the owner's `go` on its issue "
                       "explains it (core.steward `explained`), a person's word", NO_ISSUE),
    "seats": (NO_READ, "health.py:1801 reads the seat's usage limit: only its reset ends it", NO_ISSUE),
}
CLEARS_NOT = {(kind, act): why for kind, whys in NOT.items() for act, why in zip(ACTS, whys) if why}


def test_these_are_the_stack_kinds_other_kinds_read_and_each_row_names_what_clears_them(tmp_path):
    """Each kind here is one `other_kinds` read that no other row of the default pack named, each of its old acts is
    sorted one way or the other, and the row that reads it now names the acts that clear it."""
    named = {k for r in PACK.heals if r.name not in ("other_kinds", "moves") for k in r.kinds}
    assert set(KINDS) <= set(row_of(PACK, "other_kinds").kinds) | set(row_of(PACK, "moves").kinds) - named
    assert set(KINDS) == set(NOT)
    assert {(k, a) for k in KINDS for a in ACTS} == set(CLEARS) | set(CLEARS_NOT)
    for kind in KINDS:
        by = READ_BY.get(kind, "other_kinds")
        assert set(row_of(PACK, by).clears_by) == {a for k, a in CLEARS if k == kind}, kind


@pytest.mark.parametrize("kind,act", sorted(CLEARS))
def test_each_act_that_clears_a_stack_kind_clears_it(tmp_path, kind, act):
    proves(KINDS[kind](tmp_path, act), READ_BY[kind], act)


@pytest.mark.parametrize("kind,act", sorted(CLEARS_NOT))
def test_each_other_act_is_refused_by_the_row_that_reads_its_stack_kind(tmp_path, kind, act):
    refuses(KINDS[kind](tmp_path, act), READ_BY.get(kind, "other_kinds"), act)


@pytest.mark.parametrize("kind,ends_at", [("orphan_pulls", NOW - 30 + 25 * 60), ("dirty_checkout", NOW - 30 + 25 * 60),
                                          ("seats", NOW + 16 * 60)])
def test_a_report_or_a_limit_clears_only_when_its_time_ends(tmp_path, kind, ends_at):
    """What the hygiene job found stands FOUND_FOR (25 h) unless its next list leaves it out (core.said `reported`),
    and a seat's limit until its reset: the minute after, the pass finds it no more, with nothing sorted."""
    c = KINDS[kind](tmp_path, "wait")
    assert c.subject in found(c, ends_at - 1)
    assert c.subject not in found(c, ends_at + 1)
