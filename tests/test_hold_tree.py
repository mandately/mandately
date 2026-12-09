"""A `hold` stops a request's tree, and its release restores it (STK-3356, STK-3361's second half): the control plane's
tools/release_guard.py `hold` (:1498-1535) and `unhold` (:1538-1596), as two rule rows of lifecycle.yml `reactions:`
on the one executor (core.reactions): `{on: hold.stands, stop: tree, moves: [...]}` and `{on: hold.lifted, restore:
tree, wake: Conductor}`.

End to end through `watch.run_once`, with the real Multica connection on test_plan_dispatch.py's Multica-shaped board
(no network): it also serves the runs Multica holds active (`/api/agent-task-snapshot`) and a run's cancel, which a
test may have it refuse. Multica's own answer to a cancel of a running run is not seen here: the board is a fake."""
from __future__ import annotations

import json
import shutil
import urllib.parse
from pathlib import Path

import pytest

from conftest import format_4
from fake_http import T0
import yaml

from mandately.adapters import multica
from mandately.core import appetite, dispatch, engine, policy, reactions, roles
from mandately.core.ledger import SQLiteLedger
from test_plan_dispatch import AGENTS, ANN, ITEMS, PACKS, ROLE, Board as PlanBoard, pass_, planner_call

CONDUCTOR = {"id": "a-conductor", "name": "Conductor"}
ROWS = ("  stop_tree: {on: hold.stands, stop: tree, moves: [todo, in_progress, in_review, blocked]}\n"
        "  restore_tree: {on: hold.lifted, restore: tree, wake: Conductor}\n")


def make_rules(d: Path, rows: str = ROWS, cut: dict | None = None) -> Path:
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-planner, multica-agent:a-builder, multica-agent:a-tester,"
                                  " multica-agent:a-conductor, mandately@wexby.example]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    for name in ("Builder", "Tester"):
        (d / "roles" / f"{name.lower()}.md").write_text(ROLE.format(name=name))
    life = d / "lifecycle.yml"
    life.write_text(format_4(life.read_text().replace("reactions:\n", "reactions:\n" + rows, 1)))
    if cut:
        doc = yaml.safe_load((d / "playbooks.yml").read_text())
        for ph in doc["playbooks"]["change"]["phases"]:
            if ph.get("appetite"):
                ph["appetite"] = cut[ph["name"]]
        (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return d


@pytest.fixture
def rules(tmp_path: Path) -> Path:
    return make_rules(tmp_path / ".mandately")


@pytest.fixture
def pol(rules: Path) -> policy.PolicySet:
    return policy.load(rules)


@pytest.fixture
def reg(rules: Path) -> list[roles.Role]:
    return roles.load(rules)


class Board(PlanBoard):
    """test_plan_dispatch.py's board, with the Conductor among its agents, the runs Multica holds active, and a run's
    cancel: it ends the run `cancelled`, answers 409 with the text `refuse` holds for its id, or accepts it and lets
    the run go on for an id in `goes_on` (STK-1964: a cancel asked is no run stopped)."""

    def __init__(self) -> None:
        super().__init__()
        self.refuse: dict[str, str] = {}
        self.goes_on: set[str] = set()

    def __call__(self, method, url, headers, body):
        parts = urllib.parse.urlsplit(url).path.strip("/").split("/")
        if method == "POST" and parts[3:4] == ["tasks"] and parts[5:] == ["cancel"] and parts[4] in self.refuse:
            self.calls.append((urllib.parse.urlsplit(url).path, {}))
            return 409, {}, json.dumps({"error": self.refuse[parts[4]]}).encode()
        return super().__call__(method, url, headers, body)

    def _read(self, parts, q):
        if parts == ["api", "agents"]:
            return AGENTS + [CONDUCTOR]
        if parts == ["api", "agent-task-snapshot"]:
            return [{**r, "issue_id": self.issues[k]["id"]} for k, rs in self.runs.items() for r in rs
                    if r["status"] in multica.RUN_ACTIVE]
        return super()._read(parts, q)

    def _write(self, method, parts, data, by):
        if parts[3:4] == ["tasks"] and parts[5:] == ["cancel"]:
            run = next(r for rs in self.runs.values() for r in rs if r["id"] == parts[4])
            if run["id"] not in self.goes_on:
                run.update(status="cancelled", completed_at=self.tick())
            return run
        if parts[3:] == ["rerun"]:              # Multica queues a new run of the task's agent, for the same trigger
            key, was = self.key_of(parts[2]), self.run_of(data["task_id"])
            self.runs[key].append({"id": f"{was['id']}-again", "agent_id": was["agent_id"], "kind": was["kind"],
                                   "created_at": self.tick(), "started_at": None, "status": "queued"})
            return self.runs[key][-1]
        return super()._write(method, parts, data, by)

    def run_of(self, task: str) -> dict:
        return next(r for rs in self.runs.values() for r in rs if r["id"] == task)


def cancels(b: Board) -> list[str]:
    return [p.split("/")[5] for p, _ in b.calls if p.endswith("/cancel")]


def reruns(b: Board) -> list[tuple[str, str]]:
    """Each run started again: (its issue, the run)."""
    return [(b.key_of(p.split("/")[3]), d["task_id"]) for m, p, _, d in b.sent if m == "POST" and p.endswith("/rerun")]


def agains(led: SQLiteLedger) -> dict[str, str]:
    """Each run the stop cancelled, by its id: when it started again, or why it never does (`reactions.again`)."""
    return {c["id"]: c.get("again", "") for c in led.get("board:WX-7").data[reactions.TREE]["cancelled"]}


def notes(b: Board, key: str) -> list[str]:
    return [b["content"] for m, p, _, b in b.sent if m == "POST" and p == f"/api/issues/{key}/comments"]


def start(pol, reg) -> tuple[Board, SQLiteLedger]:
    """WX-7 released by Ann, planned into WX-31 (Builder), WX-32 (Tester) and WX-33 (Builder); WX-31 and WX-32 given.
    The Builder's run goes on WX-31, which it moved to in_progress, and a run of the Tester's is queued on WX-32."""
    b, led = Board(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    b.run("WX-7", "t-plan", "a-planner", done=True)
    pass_(pol, reg, b, led, first=True)
    b.run("WX-31", "t-b1", "a-builder")
    b.move("WX-31", "in_progress", ("agent", "a-builder"))
    b.queue("WX-32", "t-t1", "a-tester")
    pass_(pol, reg, b, led)
    return b, led


@pytest.fixture
def working(pol, reg) -> tuple[Board, SQLiteLedger]:
    return start(pol, reg)


def test_today_a_person_s_hold_stops_no_run_on_a_sub_issue(tmp_path, reg):
    """Step 0 (before this change): a person's `hold` on WX-7 recorded the hold and stopped dispatch, and nothing
    else: the Builder's run on WX-31 went on, and WX-31 stayed in_progress and assigned."""
    plain = policy.load(make_rules(tmp_path / "plain", rows=""))
    b, led = start(plain, reg)
    b.say("WX-7", "hold: the api is moving")
    pass_(plain, reg, b, led)
    assert engine.held(["board:WX-7"], led, plain)
    assert cancels(b) == []
    assert b.run_of("t-b1")["status"] == "running" and b.run_of("t-t1")["status"] == "queued"
    assert (b.issues["WX-31"]["status"], b.issues["WX-31"]["assignee_id"]) == ("in_progress", "a-builder")


def stopped(led: SQLiteLedger) -> list:
    return [t for t in led.transitions("board:WX-7") if t.rule == reactions.RULES["hold.stands"]]


def restored(led: SQLiteLedger) -> list:
    return [t for t in led.transitions("board:WX-7") if t.rule == reactions.RULES["hold.lifted"]]


def woken(b: Board) -> list[str]:
    return [b["content"] for m, p, _, b in b.sent if m == "POST" and p.endswith("/comments")
            and "mention://agent/a-conductor" in b["content"]]


def test_a_person_s_hold_cancels_the_tree_s_runs_and_moves_it_to_backlog_with_one_note(pol, reg, working):
    b, led = working
    b.say("WX-7", "hold: the api is moving")
    pass_(pol, reg, b, led)
    assert cancels(b) == ["t-b1", "t-t1"]               # the running run on WX-31 and the queued one on WX-32
    assert b.run_of("t-b1")["status"] == b.run_of("t-t1")["status"] == "cancelled"
    for key in ("WX-7", "WX-31", "WX-32", "WX-33"):    # WX-33, planned and not given yet, was in todo
        assert (key, b.issues[key]["status"], b.issues[key]["assignee_id"]) == (key, "backlog", None)
    tree = led.get("board:WX-7").data[reactions.TREE]
    (hold,) = [t for t in led.transitions("board:WX-7") if t.rule == engine.HOLD]
    assert tree == {"hold": hold.event, "by": ANN, "at": hold.at.isoformat(),
                    "moved": {"WX-31": "in_progress", "WX-32": "todo", "WX-33": "todo"}, "own": "todo",
                    "cancelled": [{"id": "t-b1", "ref": "WX-31", "agent": "multica-agent:a-builder"},
                                  {"id": "t-t1", "ref": "WX-32", "agent": "multica-agent:a-tester"}],
                    "refused": {}}
    (note,) = notes(b, "WX-7")[-1:]
    assert note.startswith("Held (the owner's hold): cancel asked for 2 run(s) (Builder, Tester), back to backlog. "
                           "`release` resumes it.")
    (t,) = stopped(led)
    assert t.reason == (f"Stopped WX-7's tree (the owner's hold): cancel asked for 2 run(s) (Builder, Tester); WX-31 "
                        "(from `in_progress`), WX-32 (from `todo`), WX-33 (from `todo`) and WX-7 in backlog, nobody's.")
    sent = len(b.sent)
    pass_(pol, reg, b, led)                             # a second pass does nothing
    assert len(stopped(led)) == 1 and cancels(b) == ["t-b1", "t-t1"]
    assert [x for x in b.sent[sent:] if x[0] != "GET"] == []


def test_the_release_puts_back_what_the_hold_moved_starts_its_runs_again_and_wakes_the_conductor_once(pol, reg,
                                                                                                 working):
    b, led = working
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    b.move("WX-32", "in_review")                        # Ann moves WX-32 meanwhile: it stays where she put it
    b.say("WX-7", "release")
    sent = len(b.sent)
    pass_(pol, reg, b, led)
    moves = [(p.split("/")[3], d) for m, p, _, d in b.sent[sent:] if m == "PUT" and p.startswith("/api/issues/")]
    # the restore moves alone, nobody's, WX-7 itself back to the state it left (its row read as waiting for a `release`
    # in backlog, STK-3670); then dispatch gives WX-33, a planned item never given, as it gives any
    assert moves == [("WX-31", {"status": "in_progress"}), ("WX-33", {"status": "todo"}), ("WX-7", {"status": "todo"}),
                     ("WX-33", {"assignee_type": "agent", "assignee_id": "a-builder"})]
    assert [b.issues[k]["status"] for k in ("WX-7", "WX-31", "WX-32", "WX-33")] == ["todo", "in_progress",
                                                                                   "in_review", "todo"]
    assert [b.issues[k]["assignee_id"] for k in ("WX-7", "WX-31", "WX-32")] == [None, None, None]
    # the Builder's run the hold cancelled starts again, by its id; the Tester's stays, as Ann moved WX-32
    assert reruns(b) == [("WX-31", "t-b1")]
    assert b.runs["WX-31"][-1] == {"id": "t-b1-again", "agent_id": "a-builder", "kind": "assignment",
                                   "created_at": b.runs["WX-31"][-1]["created_at"], "started_at": None,
                                   "status": "queued"}
    got = agains(led)
    assert got["t-b1"] and got["t-t1"] == "not: its issue moved to `in_review` during the hold"
    assert [t.reason for t in led.transitions("board:WX-7") if t.rule == reactions.AGAIN] == [
        "Started the run t-b1 on WX-31 again after WX-7's hold.",
        "The run t-t1 on WX-32 does not run again after WX-7's hold: its issue moved to `in_review` during the hold."]
    (wake,) = woken(b)
    (hold,) = [t for t in led.transitions("board:WX-7") if t.rule == engine.HOLD]
    assert wake.startswith(
        f"[@Conductor](mention://agent/a-conductor)\n\nWX-7 is released again after its hold (held "
        f"at {hold.at:%H:%M} UTC on {hold.at.day} {hold.at:%B}; the owner said `release`): restored WX-31 to "
        "`in_progress`, WX-33 to `todo`, WX-7 to `todo`. The hold cancelled WX-31 (Builder), WX-32 (Tester): "
        "Mandately starts each run again, unless its issue closed, a person took or moved it, or its agent ran there "
        "since.")
    assert "`plan`" not in wake and "gives" not in wake  # STK-3863's hand-back is gone (STK-4262)
    (t,) = restored(led)
    assert t.reason.startswith("Restored WX-31 to `in_progress`, WX-33 to `todo`, WX-7 to `todo` after WX-7's hold; "
                               "the runs it "
                               "cancelled start again on their own. Woke Conductor: WX-7 is released again")
    assert led.get("board:WX-7").data[reactions.TREE]["restored"]
    pass_(pol, reg, b, led)                             # once: the next pass starts nothing and wakes nobody
    assert len(woken(b)) == 1 and len(restored(led)) == 1 and reruns(b) == [("WX-31", "t-b1")]
    assert (gives(led, "WX-31"), gives(led, "WX-32")) == (1, 1)     # dispatch gives no item twice


def gives(led: SQLiteLedger, key: str) -> int:
    return sum(1 for t in led.transitions(f"board:{key}") if t.rule == dispatch.RULE)


def test_a_run_on_an_issue_a_person_took_during_the_hold_never_starts_again(pol, reg, working):
    b, led = working
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    b._write("PUT", ["api", "issues", "WX-31"], {"assignee_type": "member", "assignee_id": "u-ann"}, ("member", "u-ann"))
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    assert reruns(b) == [("WX-32", "t-t1")]             # lifecycle.yml `holders`: a person's work is theirs
    assert agains(led)["t-b1"] == "not: a person holds its issue"
    pass_(pol, reg, b, led)
    assert (b.issues["WX-31"]["assignee_type"], b.issues["WX-31"]["assignee_id"]) == ("member", "u-ann")
    assert reruns(b) == [("WX-32", "t-t1")] and gives(led, "WX-31") == 1


def test_a_run_whose_agent_ran_there_during_the_hold_never_starts_again(pol, reg, working):
    """A person woke the Builder on WX-31 during the hold, and its run ended: the board's `rerun` would cancel a newer
    run of that agent there, and the work went on already (core.control `again`, the control plane's `rerun_due`)."""
    b, led = working
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    b.run("WX-31", "t-b2", "a-builder")
    b.run("WX-31", "t-b2", "a-builder", done=True)
    pass_(pol, reg, b, led)
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    assert reruns(b) == [("WX-32", "t-t1")]
    assert agains(led)["t-b1"].startswith("not: a newer run of its agent on its issue started since (board:WX-31/runs/"
                                          "t-b2)")


def test_a_release_over_a_day_old_starts_nothing_again(pol, reg, working):
    """A tree restored before runs started again after a release (STK-4262), or a baseline that replays an old hold:
    its runs are settled, never started (core.seats STALE)."""
    b, led = working
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    row = led.get("board:WX-7")
    row.data[reactions.TREE]["restored"] = "2026-11-01T00:00:00+00:00"
    led.put(row)
    pass_(pol, reg, b, led)
    assert reruns(b) == [] and set(agains(led).values()) == {"not: its hold lifted over a day ago"}


def test_the_next_stop_keeps_a_run_an_earlier_hold_cancelled_and_its_release_starts_it(pol, reg, working):
    """The release restored the tree while t-b1 was still running (its cancel asked, not ended): it waits for its end.
    It ends `cancelled` and a second hold comes in the same pass, before it could start again: that stop keeps it,
    unsettled and marked `earlier`, and counts only its own cancel; its release starts it. A run the second stop
    cancels again is one entry, never two."""
    b, led = working
    b.goes_on.add("t-b1")
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    assert reruns(b) == [("WX-32", "t-t1")] and agains(led)["t-b1"] == ""     # still running: it waits
    b.run_of("t-b1").update(status="cancelled", completed_at=b.tick())
    b.say("WX-7", "hold: once more")
    pass_(pol, reg, b, led)
    tree = led.get("board:WX-7").data[reactions.TREE]
    assert [(c["id"], bool(c.get("earlier"))) for c in tree["cancelled"]] == [("t-b1", True), ("t-t1-again", False)]
    assert notes(b, "WX-7")[-1].startswith("Held (the owner's hold): cancel asked for 1 run(s) (Tester), ")
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    assert reruns(b) == [("WX-32", "t-t1"), ("WX-31", "t-b1"), ("WX-32", "t-t1-again")]
    assert all(agains(led).values())


def test_a_run_the_hold_cancelled_counts_as_one_mandately_starts_again_so_no_run_end_wakes_for_it(pol, reg, working):
    """`control_cancelled` (lifecycle.yml `run.wakes`' `failed` and `empty` rows read `not control_cancelled`): a run a
    hold's stop cancelled starts again by itself, as one a control `pause` cancelled, so its end wakes nobody."""
    from mandately.core import control
    b, led = working
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    x = reactions._Pass(None, pol, led, reg, T0, control.Levers(), None, None, None, None, None)
    assert x.cancelled() == {"WX-31/T-B1", "WX-32/T-T1"}


def test_a_refused_cancel_is_kept_and_said_and_a_run_that_ended_after_the_hold_is_named_so(pol, reg, working):
    b, led = working
    b.refuse["t-b1"] = "the run is past cancelling"
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    assert cancels(b) == ["t-b1", "t-t1"] and b.run_of("t-b1")["status"] == "running"
    tree = led.get("board:WX-7").data[reactions.TREE]
    assert [c["id"] for c in tree["cancelled"]] == ["t-t1"] and list(tree["refused"]) == ["t-b1"]
    assert "the run is past cancelling" in tree["refused"]["t-b1"]["answer"]
    note = notes(b, "WX-7")[-1]
    assert note.startswith("Held (the owner's hold): cancel asked for 1 run(s) (Tester), back to backlog. "
                           "`release` resumes it. Your board refused to cancel Builder's run t-b1 on WX-31: POST ")
    assert "the run is past cancelling" in note
    assert b.issues["WX-31"]["status"] == "backlog" and len(stopped(led)) == 1     # the rest went on
    b.run("WX-31", "t-b1", "a-builder", done=True)      # it ends its own way, after the hold
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    (wake,) = woken(b)
    assert wake.split(": restored ", 1)[1].startswith(
        "WX-31 to `in_progress`, WX-32 to `todo`, WX-33 to `todo`, WX-7 to `todo`. Finished after the hold, so not "
        "cancelled: WX-31 (Builder, started before the hold, `ok`). Its result is on the issue: read it before any new "
        "`plan`. The hold cancelled WX-32 (Tester): Mandately starts each run again, unless its issue closed, a person "
        "took or moved it, or its agent ran there since.")
    pass_(pol, reg, b, led)                             # WX-31's run went on past the hold: the stop cancelled none
    assert reruns(b) == [("WX-32", "t-t1")] and list(agains(led)) == ["t-t1"]
    assert (gives(led, "WX-31"), gives(led, "WX-32")) == (1, 1)


def test_a_cancel_the_board_accepted_whose_run_finished_after_the_hold_never_starts_again(pol, reg, working):
    """The board took the cancel of t-b1 and the run went on anyway, to its end after the hold: the hold interrupted
    nothing on WX-31, so the release restores it and starts that run nowhere again (`reactions.again`, its run row's
    outcome)."""
    b, led = working
    b.goes_on.add("t-b1")
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    tree = led.get("board:WX-7").data[reactions.TREE]
    assert [c["id"] for c in tree["cancelled"]] == ["t-b1", "t-t1"] and tree["refused"] == {}
    assert b.run_of("t-b1")["status"] == "running"
    b.run("WX-31", "t-b1", "a-builder", done=True)      # it ends `completed`, after the hold
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    (wake,) = woken(b)
    assert ("Finished after the hold, so not cancelled: WX-31 (Builder, started before the hold, `ok`). Its result is "
            "on the issue: read it before any new `plan`. The hold cancelled WX-32 (Tester): Mandately starts each run "
            "again") in wake
    assert b.issues["WX-31"]["status"] == "in_progress"
    assert reruns(b) == [("WX-32", "t-t1")]
    assert agains(led)["t-b1"] == "not: it went on through the hold and ended `ok`"
    pass_(pol, reg, b, led)
    assert reruns(b) == [("WX-32", "t-t1")] and (gives(led, "WX-31"), gives(led, "WX-32")) == (1, 1)


def test_a_built_item_with_no_run_at_the_hold_is_restored_and_starts_no_run(pol, reg, working):
    """WX-31's run ended and the Builder moved it to in_review before the hold: the stop moves it from there, the
    release puts it back, and it waits for review, not for another Builder run. WX-33, given to the Builder once
    WX-31's slot freed, had its run queued (Multica queues one on an assignment): that run starts again."""
    b, led = working
    b.run("WX-31", "t-b1", "a-builder", done=True)
    b.move("WX-31", "in_review", ("agent", "a-builder"))
    pass_(pol, reg, b, led)
    b.queue("WX-33", "t-b3", "a-builder")
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led)
    assert cancels(b) == ["t-t1", "t-b3"]               # no run on WX-31 at the hold
    assert led.get("board:WX-7").data[reactions.TREE]["moved"]["WX-31"] == led.get("board:WX-31").state
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    assert (b.issues["WX-31"]["status"], b.issues["WX-31"]["assignee_id"]) == ("in_review", None)
    (wake,) = woken(b)
    assert "restored WX-31 to `in_review`" in wake
    assert "The hold cancelled WX-32 (Tester), WX-33 (Builder): Mandately starts each run again" in wake
    assert reruns(b) == [("WX-32", "t-t1"), ("WX-33", "t-b3")]
    pass_(pol, reg, b, led)
    assert (b.issues["WX-31"]["assignee_id"], gives(led, "WX-31")) == (None, 1)


def test_with_writes_off_nothing_is_recorded_and_the_next_pass_stops_the_tree(pol, reg, working):
    b, led = working
    b.say("WX-7", "hold")
    pass_(pol, reg, b, led, writes=False)
    assert cancels(b) == [] and stopped(led) == [] and reactions.TREE not in led.get("board:WX-7").data
    assert b.issues["WX-31"]["status"] == "in_progress"
    pass_(pol, reg, b, led)
    assert cancels(b) == ["t-b1", "t-t1"] and len(stopped(led)) == 1


def test_a_move_the_board_refuses_records_nothing_and_the_next_pass_keeps_where_each_sub_issue_was(pol, reg, working):
    b, led = working
    write = b._write

    def refuse_wx32(method, parts, data, by):
        if parts[2:3] == ["WX-32"] and data.get("status") == "backlog":
            raise RuntimeError("the board is busy")
        return write(method, parts, data, by)
    b._write = refuse_wx32
    b.say("WX-7", "hold")
    res = pass_(pol, reg, b, led)
    assert stopped(led) == [] and b.issues["WX-31"]["status"] == "backlog"
    assert any("WX-32: the move to `backlog`" in line for line in res.unlifted)
    assert led.get("board:WX-7").data[reactions.TREE]["pending"] is True
    b._write = write
    pass_(pol, reg, b, led)                             # WX-31 is in backlog now: it was in_progress
    (t,) = stopped(led)
    assert led.get("board:WX-7").data[reactions.TREE]["moved"] == {"WX-31": "in_progress", "WX-32": "todo",
                                                                   "WX-33": "todo"}
    assert cancels(b) == ["t-b1", "t-t1"]               # each run was asked once


def test_the_appetite_s_hold_stops_the_tree_and_appetite_n_restores_it(tmp_path, reg):
    pol = policy.load(make_rules(tmp_path / "cut", cut={"plan": 3, "build": 3}))
    b, led = start(pol, reg)
    b.run("WX-31", "t-b1", "a-builder", done=True)
    b.run("WX-31", "t-b2", "a-builder")                 # the run past the build's appetite of 3
    res = pass_(pol, reg, b, led)
    assert res.held == ["WX-7: 4 of 3 to build"]
    assert cancels(b) == ["t-b2", "t-t1"] and b.issues["WX-31"]["status"] == "backlog"
    (hold,) = [t for t in led.transitions("board:WX-7") if t.event.startswith(appetite.HOLD)]
    assert led.get("board:WX-7").data[reactions.TREE]["hold"] == hold.event
    assert notes(b, "WX-7")[-1].startswith("Held (appetite: 4 agent runs to build since the `release` of 16 November "
                                           "2026, 09:02 UTC): cancel asked "
                                           "for 2 run(s) (Builder, Tester), back to backlog. `release` resumes it.")
    b.say("WX-7", "appetite 5")
    pass_(pol, reg, b, led)
    assert b.issues["WX-31"]["status"] == "in_progress" and len(restored(led)) == 1
    (wake,) = woken(b)
    assert "the owner said `appetite`): restored WX-31 to `in_progress`" in wake


def test_the_tree_s_stop_reads_whose_hold_it_is_from_its_data_never_its_event_id(tmp_path, reg):
    """STK-3335: the stop's note names the appetite's reason when the hold's data says the appetite said it (engine
    HELD_BY): the same on a ledger from before schema 4, filled from the hold's id."""
    from conftest import aged
    pol = policy.load(make_rules(tmp_path / "cut", cut={"plan": 3, "build": 3}))
    b, led = start(pol, reg)
    b.run("WX-31", "t-b1", "a-builder", done=True)
    b.run("WX-31", "t-b2", "a-builder")
    assert pass_(pol, reg, b, led).held == ["WX-7: 4 of 3 to build"]
    why = "appetite: 4 agent runs to build since the `release` of 16 November 2026, 09:02 UTC"
    (hold,) = [t for t in led.transitions("board:WX-7") if t.rule == engine.HOLD]
    (old,) = [t for t in aged(led, tmp_path / "old.db").transitions("board:WX-7") if t.rule == engine.HOLD]
    assert reactions._why(hold, None) == reactions._why(old, None) == why
    assert old.data[engine.HELD_BY] == hold.data[engine.HELD_BY] == appetite.HOLDER


def test_the_default_pack_s_rows_are_commented_out_and_load_uncommented(tmp_path):
    d = tmp_path / "default"
    shutil.copytree(PACKS / "default", d)
    life = d / "lifecycle.yml"
    text = life.read_text()
    assert not [r for r in policy.load(d).reactions if r.on.startswith("hold.")]
    assert "  # stop_tree: {when: [hold_stands]" in text and "  # restore_tree: {when: [hold_lifted]" in text
    life.write_text(format_4(text.replace("  # stop_tree:", "  stop_tree:").replace("  # restore_tree:", "  restore_tree:")))
    got = {r.name: r for r in policy.load(d).reactions if r.on.startswith("hold.")}
    assert got["stop_tree"].moves == ("todo", "in_progress", "in_review", "blocked")
    assert (got["restore_tree"].restore, got["restore_tree"].wake) == ("tree", "Conductor")
