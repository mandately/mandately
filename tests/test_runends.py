"""A run that ends and leaves its work with nobody moving it wakes the agent of a role (STK-3042 B47), as lifecycle.yml
`run.wakes` rows say: a failed run at once, with its error quoted; one that ended with nothing from it on its issue
after a grace. Through `watch.run_once` on test_intake.py's board in memory, with the default pack's rules and register
and two rows added: WX-1 is an item the agent Claude holds. No test touches the network."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from conftest import format_4

from mandately.core import policy, watch
from mandately.core.reactions import runends
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from test_afterlift import CONDUCTOR, REG, Wakes
from test_intake import AGENT, ANN, PACKS, T0, ev, filed, mins
from test_intake import rules as intake_rules

LINE = "Ready to release (impact D)"
WAKES = ("  wakes:\n"
         "    failed: {states: [failed], role: Conductor}\n"
         "    empty: {states: [done, cancelled], role: Conductor, after_min: 12, empty: true}\n")


def pol_with(tmp_path: Path, wakes: str = WAKES) -> policy.PolicySet:
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    text = (d / "lifecycle.yml").read_text()
    anchor = "    run.finished: {ok: done, failed: failed, cancelled: cancelled, timed_out: failed}"
    line = next(ln for ln in text.splitlines() if ln.startswith(anchor))
    (d / "lifecycle.yml").write_text(format_4(text.replace(line + "\n", line + "\n" + wakes, 1)))
    return policy.load(d)


@pytest.fixture
def pol(tmp_path):
    return pol_with(tmp_path)


def held(ref: str = "WX-1", n: float = 0) -> list[Event]:
    """An item filed, released and given to the agent Claude."""
    return [filed(ref, n, f"{ref}:f", LINE, assignee=AGENT.id, assignee_type="agent"),
            ev("issue.comment", n + 0.5, ref, f"{ref}:r", text="release")]


def started(ref: str, task: str, n: float, who: Actor = AGENT) -> Event:
    data = {"job_id": task, "request": ref, "agent": who.id, "runner": "multica"}
    return Event("board", "run.started", mins(n), f"{ref}/runs/{task}", who, data, id=f"run:{task}:started")


def finished(ref: str, task: str, n: float, outcome: str, who: Actor = AGENT, error: str | None = None) -> Event:
    data = {"job_id": task, "request": ref, "agent": who.id, "runner": "multica", "outcome": outcome,
            **({"error": error} if error else {})}
    return Event("board", "run.finished", mins(n), f"{ref}/runs/{task}", who, data, id=f"run:{task}:finished")


def a_pass(pol, led, board, n: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          roles=REG)


def test_a_failed_run_wakes_the_conductor_at_once_with_its_error_once(pol):
    """At once, the error quoted."""
    board, led = Wakes(held()), SQLiteLedger()
    a_pass(pol, led, board, 1, first=True)
    board.said(started("WX-1", "t-1", 2), finished("WX-1", "t-1", 5, "failed", error="claude exited 1\nmore"))
    res = a_pass(pol, led, board, 6)
    assert board.woken == [("WX-1", CONDUCTOR.id,
                            "Claude's run t-1 on WX-1 ended `failed`, and no run is going on it now. Start it again "
                            "or park the issue. Its error: claude exited 1")]
    assert res.run_wakes == 1
    (t,) = [t for t in led.transitions("board:WX-1/runs/t-1") if t.rule == runends.RULE]
    assert t.event == "board:WX-1/runs/t-1#wake.failed"
    a_pass(pol, led, board, 7)
    assert len(board.woken) == 1                                # once


def test_a_run_that_left_nothing_wakes_the_conductor_after_its_grace(pol):
    """After its grace, when nothing came from the run's agent on the issue since it started; a run that left a note
    wakes nobody."""
    board, led = Wakes([*held("WX-1"), *held("WX-2", 0.2)]), SQLiteLedger()
    a_pass(pol, led, board, 1, first=True)
    board.said(started("WX-1", "t-1", 2), finished("WX-1", "t-1", 5, "ok"),
               started("WX-2", "t-2", 2), ev("issue.comment", 4, "WX-2", "n1", AGENT, text="Note from Claude: done"),
               finished("WX-2", "t-2", 5, "ok"))
    a_pass(pol, led, board, 10)
    assert board.woken == []                                    # inside the grace
    a_pass(pol, led, board, 18)
    assert board.woken == [("WX-1", CONDUCTOR.id,
                            "Claude's run t-1 on WX-1 ended `done` with nothing from it on the issue since it "
                            "started, and no run is going on it now. Read what it left, then start it again or park "
                            "the issue.")]


def test_nobody_is_woken_while_a_run_goes_for_a_usage_limit_or_for_a_closed_issue(pol):
    board, led = Wakes([*held("WX-1"), *held("WX-2", 0.2), *held("WX-3", 0.4)]), SQLiteLedger()
    a_pass(pol, led, board, 1, first=True)
    board.said(started("WX-1", "t-1", 2), finished("WX-1", "t-1", 3, "failed", error="boom"),
               started("WX-1", "t-1b", 4),                                         # started again: going
               started("WX-2", "t-2", 2),
               finished("WX-2", "t-2", 3, "failed", error="You've hit your session limit · resets 11am (UTC)"),
               ev("issue.status", 2, "WX-3", "c3", Actor(ANN, "Ann"), **{"from": "todo", "to": "done"}),
               started("WX-3", "t-3", 3), finished("WX-3", "t-3", 4, "failed", error="boom"))
    a_pass(pol, led, board, 6)
    assert board.woken == []


def test_a_run_of_another_agent_than_the_issues_worker_wakes_nobody(pol):
    """Only the worker's run counts: a Conductor's or a Reviewer's run on the issue is never read as it."""
    board, led = Wakes(held()), SQLiteLedger()
    a_pass(pol, led, board, 1, first=True)
    board.said(started("WX-1", "t-c", 2, CONDUCTOR), finished("WX-1", "t-c", 3, "failed", CONDUCTOR, error="x"))
    a_pass(pol, led, board, 20)
    assert board.woken == []


def test_runs_that_ended_before_the_rule_first_ran_are_recorded_and_wake_nobody(tmp_path):
    """A ledger read from a team's history, or the first pass after an upgrade, wakes nobody for an old run."""
    board, led = Wakes([*held(), started("WX-1", "t-0", 1), finished("WX-1", "t-0", 2, "failed", error="old")]), \
        SQLiteLedger()
    a_pass(pol_with(tmp_path), led, board, 3, first=True)
    assert board.woken == []
    assert [t.reason for t in led.transitions("board:WX-1/runs/t-0") if t.rule == runends.RULE] == [
        "Claude's run t-0 ended before this rule first ran on this ledger, so it wakes nobody."]


def test_without_rows_nothing_is_woken(tmp_path):
    board, led = Wakes(held()), SQLiteLedger()
    pol = pol_with(tmp_path, wakes="")
    a_pass(pol, led, board, 1, first=True)
    board.said(started("WX-1", "t-1", 2), finished("WX-1", "t-1", 5, "failed", error="boom"))
    a_pass(pol, led, board, 6)
    assert board.woken == [] and pol.run_wakes == ()


@pytest.mark.parametrize("wakes, message", [
    ("  wakes: [failed]\n", "lifecycle.yml: run.wakes maps a name to its row: `when`, `then` and `why`, or `rows`; "
                            "and optionally `after_min` and `within_h`"),
    ("  wakes:\n    failed: {states: [failed]}\n", "lifecycle.yml: run.wakes.failed takes `when`, `then` and `why`, or `rows`; and `after_min`, `within_h`"),     # format 4 without a role: no row to read it as
    ("  wakes:\n    failed: {states: [started], role: Conductor}\n",
     "lifecycle.yml: run.wakes.failed.states: `started` is not one of run's terminal states"),
    ("  wakes:\n    failed: {states: [failed], role: Conductor, after: 3}\n", "lifecycle.yml: run.wakes.failed takes `when`, `then` and `why`, or `rows`; and `after_min`, `within_h`"),
    ("  wakes:\n    failed: {states: [failed], role: Conductor, after_min: -1}\n",
     "lifecycle.yml: run.wakes.failed.after_min is a number of minutes, 0 or more"),
])
def test_a_mistake_in_a_wake_row_names_its_key(tmp_path, wakes, message):
    with pytest.raises(policy.PolicyError) as e:
        pol_with(tmp_path, wakes)
    assert str(e.value) == message


def test_the_default_pack_wakes_nobody():
    assert policy.load(PACKS / "default").run_wakes == ()

