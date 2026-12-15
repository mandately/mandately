"""A state's time limits (STK-3356): an agent is woken before a person is asked. A state in lifecycle.yml takes
`limits`, rows `{after_min, wake, max, unless}` that load into the one executor's `Reaction` (core.reactions), `unless`,
the holds that stand in front of every limit of the state and of its `timeout_h` asks, and `ask`, whom those asks go
to. A hold that stands is recorded on the row (`timeout.held`), and every clock counts again from its end
(`timeout.lifted`). `run.starts` holds the numbers of the checked starts (core.starts), and an open ask is reminded
on its own issue (`wake: asked`).

The control plane this ports (its policy/lifecycle.yml:518-530 and 587, cp/steps/timeouts.py:1020-1180) woke its
Conductor before it asked the owner, and held both while the guard's mode, the row's own wait or its family's stood.
Through `watch.run_once` on test_intake.py's board in memory, with the default pack's rules and register and the rows
written here: WX-1 is a request the agent Claude holds, and Ann is the owner. No test touches the network."""
from __future__ import annotations

import dataclasses
import re
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import format_4

from mandately.core import dispatch, health, policy, reactions, repeats, starts, timeouts
from mandately.core import lines as core_lines
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_afterlift import CONDUCTOR, Wakes
from test_intake import AGENT, ANN, BO, filed, ev, mins
from test_reactions import CONTROL, LINE, SHA, SHA2, a_pass, control, held, move, passed, pol_with, ran, said, no_term
from test_sendback import changes
from test_runends import finished, started
from test_plan_dispatch import pol, released, reg, rules  # noqa: F401 - fixtures, used by name
from test_starts import given_one, woken
from test_waits import edit
from test_plan_dispatch import Board, assigned, pass_

DEFAULT = {"todo": "{owner: team, category: unstarted}", "in_progress": "{owner: assignee, category: started}",
           "in_review": "{owner: reviewer, category: started}"}
# the operating team's `built`, on the default pack's review state: the Conductor at 60 minutes, the owner at 180
BUILT = ("{owner: reviewer, unless: [paused, on_hold], timeout_h: 3, ask: owner, "
         "limits: [{after_min: 60, wake: Conductor, unless: [run_going]}]}")
HELD = BUILT.replace("[paused, on_hold]", "[paused, on_hold, items_open]")
REMINDER = "  reminder: {on: state.entered, kinds: [ask], states: [open], after_min: 1440, wake: asked}\n"


def limited(tmp_path: Path, rows: str = "", **states: str) -> policy.PolicySet:
    """test_reactions.py's default pack, its `reactions:` with `rows`, and each request state named given as written."""
    pol_with(tmp_path, rows=rows)
    d = tmp_path / ".mandately-default"
    text = (d / "lifecycle.yml").read_text()
    for state, spec in states.items():
        line = f"    {state}: {DEFAULT[state]}"
        assert line in text
        text = text.replace(line, f"    {state}: {spec}", 1)       # the request's: its block comes first
    (d / "lifecycle.yml").write_text(format_4(text))
    pol = policy.load(d)
    pol.reviewers = pol.release_reviewers = ("agent-review",)
    return pol


def handed_in(board: Wakes, ref: str = "WX-1", n: float = 2) -> None:
    """`ref`, held by Claude, started at `n` and handed in for review at `n + 1`."""
    board.said(move(ref, n, "in_progress", "todo"), move(ref, n + 1, "in_review", "in_progress"))


def asked(board: Wakes) -> list[tuple[str, str, list[str]]]:
    return [p for p in board.posted if p[1].startswith("ASK (")]


def wake_text(ref: str, minutes: int, state: str, key: str, lifted: bool = False) -> str:
    since = ", since the wait that held it ended," if lifted else ""
    return (f"{ref} has been `{state}` for {minutes} minutes{since} and has not moved (lifecycle.yml {key}). Move it "
            "on, ask a person, or park it with the reason. Or record what it waits on in your `note`'s `waits_on`, "
            "naming the issue, day or person that ends it.")


KEY = "request.states.in_review.limits.wake.60"
INSTALL = 30 * 60                       # the limits first run 30 hours after WX-1 was handed in


# --- A. the agent first, then the person ------------------------------------------------------------------------------
@pytest.mark.parametrize("moved", [None, 90])
def test_built_work_wakes_the_conductor_at_60_minutes_and_asks_the_owner_at_180_only_if_still_built(tmp_path, moved):
    """Mandately asked the owner 44 times on `built` from 2026-11-11 to 11-14 and woke nobody first. The control plane
    stalled to its Conductor at 60 minutes and asked the owner at 180 (policy/lifecycle.yml:527-528), and in its last
    two weeks sent about 240 stalls and asked about `built` zero times. Moved on at minute 90, nobody is asked."""
    pol, led = limited(tmp_path, in_review=BUILT), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    handed_in(board)
    for n in (4, 62):
        a_pass(pol, led, board, n)
    assert board.woken == []
    a_pass(pol, led, board, 64)
    a_pass(pol, led, board, 65)                             # a second pass wakes nobody
    assert board.woken == [("WX-1", CONDUCTOR.id, wake_text("WX-1", 61, "in_review", KEY))]
    assert said(led, "WX-1", "state.entered") == [f"Woke Conductor: {wake_text('WX-1', 61, 'in_review', KEY)}"]
    if moved:
        board.said(move("WX-1", moved, "in_progress", "in_review"))
    a_pass(pol, led, board, 184)
    if moved:
        assert asked(board) == []
        return
    ((ref, text, mention),) = asked(board)                  # the owner, whom `ask` names; the header as before
    assert (ref, mention) == ("WX-1", [ANN]) and text.startswith("ASK (reviewer): WX-1 has waited 3 hours in "
                                                               "`in_review`. Its limit is 3 hours.")
    a_pass(pol, led, board, 300)
    assert len(board.woken) == 1 and len(asked(board)) == 1


PASSED = BUILT.replace("[paused, on_hold]", "[paused, on_hold, passed_at_head]")


@pytest.mark.parametrize("head", [True, False])
def test_stk_3280_work_the_reviewer_passed_is_neither_woken_nor_asked_about_until_a_new_head_comes(tmp_path, head):
    """The control plane's review moved a row out of `built` (policy/lifecycle.yml:151 `approved`, :152
    `changes_needed`), so neither its 60-minute stall nor its 180-minute ask (:527-528) read work a review passed.
    Mandately kept such work in `built`, and both ran on: STK-3867 was passed at f8f730f at 18:26:35Z on 2026-11-19,
    woken "built for 63 minutes" at 18:27:51Z and its owner asked at 20:25Z; STK-2024, with no head known, was passed
    at 07:46Z on 11-16 and woken again on 11-18 and 11-19. With `passed_at_head` in the state's `unless`, the pass holds
    both, and a new head the pass does not cover lifts the hold: its clocks count from there."""
    pol, led = limited(tmp_path, in_review=PASSED), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), *(ran("WX-1", "t-1", 2.1, SHA) if head else []),
               move("WX-1", 3, "in_review", "in_progress"), passed(10))
    for n in (4, 11, 64, 184, 300):
        a_pass(pol, led, board, n)
    assert board.woken == [] and asked(board) == []
    assert said(led, "WX-1", timeouts.HELD) == ["Its time limit in `in_review` waits: the Reviewer passed it at its "
                                                "head."]
    if not head:
        return
    board.said(*ran("WX-1", "t-2", 310, SHA2))         # a new commit handed in, the pass is not at it
    for n in (312, 371, 373):
        a_pass(pol, led, board, n)
    assert said(led, "WX-1", timeouts.LIFTED) == [
        "It waits on its state's owner again, so its time limit in `in_review` counts from here."]
    assert board.woken == [("WX-1", CONDUCTOR.id, wake_text("WX-1", 61, "in_review", KEY, lifted=True))]


def test_stk_3280_a_changes_review_holds_no_clock_of_the_work_it_leaves_in_its_state(tmp_path):
    """A `changes` that leaves the work in its state (no `changes:` state, or no agent to send it back to) is no pass:
    the 60-minute wake still reads the work. The control plane moved such a row to `building` (:152), whose own stall
    woke its Conductor (:526)."""
    pol, led = limited(tmp_path, in_review=PASSED), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), *ran("WX-1", "t-1", 2.1, SHA),
               move("WX-1", 3, "in_review", "in_progress"), changes(10, SHA))
    for n in (4, 11, 64):
        a_pass(pol, led, board, n)
    assert [w[:2] for w in board.woken] == [("WX-1", CONDUCTOR.id)]


# --- B. a pause holds what is not expedite, a stop everything ---------------------------------------------------------
@pytest.mark.parametrize("word, woken", [("pause", ["WX-2"]), ("stop", [])])
def test_the_owners_pause_holds_the_wake_and_the_ask_of_work_that_is_not_expedite(tmp_path, word, woken):
    """The owner's pause stood from 16:50Z to 22:30Z on 2026-11-11, and 10 `timeout.request.built` asks were posted at
    17:44Z, into the Inbox of the person who had paused. The control plane's guard held every stall and every ask
    while its mode held the row (cp/steps/timeouts.py:1099-1101, STK-1945: "the owner's own stop puts no ask in his
    Inbox"); under a pause expedite work went on. WX-2 is expedite."""
    pol, led = limited(tmp_path, in_review=BUILT), SQLiteLedger()
    board = Wakes([filed(CONTROL, 0, "ctl", LINE), *held("WX-1"), *held("WX-2", metadata={"class": "expedite"})])
    a_pass(pol, led, board, 1, first=True)
    handed_in(board, "WX-1")
    handed_in(board, "WX-2")
    board.said(control(4, word))
    for n in (5, 64, 184, 185):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken] == woken and [a[0] for a in asked(board)] == woken
    why = ("a `pause` stands on your control issue, and it is not expedite work" if word == "pause" else
           "a `stop` stands on your control issue")
    assert said(led, "WX-1", timeouts.HELD) == [f"Its time limit in `in_review` waits: {why}."]
    assert said(led, "WX-1", "state.entered") == []
    assert [w.row.id for w in timeouts.late(pol, led, mins(185))] == [f"board:{k}" for k in woken]   # health's too


def test_an_open_ask_closes_as_moved_once_a_pause_holds_its_work(tmp_path):
    pol, led = limited(tmp_path, in_review=BUILT), SQLiteLedger()
    board = Wakes([filed(CONTROL, 0, "ctl", LINE), *held("WX-1")])
    a_pass(pol, led, board, 1, first=True)
    handed_in(board)
    a_pass(pol, led, board, 184)
    (ask,) = [r for r in led.rows(kind="ask") if r.data.get("timeout")]
    assert ask.state == "open"
    board.said(control(185, "pause"))
    a_pass(pol, led, board, 186)
    a_pass(pol, led, board, 200)
    ask = led.get(ask.id)
    assert ask.state == "moved"
    assert [t.reason for t in led.transitions(ask.id) if t.rule == "ask.moved"] == [
        "Its time limit in `in_review` waits: a `pause` stands on your control issue, and it is not expedite work. "
        "Nobody needs asking about it meanwhile."]
    assert len(said(led, "WX-1", timeouts.HELD)) == 1 and len(asked(board)) == 1


# --- C. the clock counts from the end of the hold ---------------------------------------------------------------------
def test_stk_1945_a_row_held_by_a_pause_is_woken_and_asked_counting_from_the_resume(tmp_path):
    """STK-1945: a `built` row under a pause fired its 180-minute ask in the first pass after the resume, and a held
    stall fired beside it. The control plane then counted its clocks from the record that ended the hold
    (cp/steps/timeouts.py:1065-1075 `lifted`). Held 5 hours here: woken 60 minutes after the resume, asked 180 after."""
    pol, led = limited(tmp_path, in_review=BUILT), SQLiteLedger()
    board = Wakes([filed(CONTROL, 0, "ctl", LINE), *held("WX-1")])
    a_pass(pol, led, board, 1, first=True)
    handed_in(board)
    board.said(control(4, "pause"))
    a_pass(pol, led, board, 5)
    board.said(control(304, "resume"))
    for n in (305, 306, 364):
        a_pass(pol, led, board, n)
    assert board.woken == [] and asked(board) == []
    assert said(led, "WX-1", timeouts.LIFTED) == [
        "It waits on its state's owner again, so its time limit in `in_review` counts from here."]
    a_pass(pol, led, board, 366)
    assert board.woken == [("WX-1", CONDUCTOR.id, wake_text("WX-1", 61, "in_review", KEY, lifted=True))]
    a_pass(pol, led, board, 484)
    assert asked(board) == []
    a_pass(pol, led, board, 486)
    assert len(asked(board)) == 1 and len(board.woken) == 1


def test_a_limit_spent_before_a_hold_acts_again_after_it_lifts(tmp_path):
    """STK-1058's 240-minute stall fired before a six-day park, and when the park ran out nothing woke the Conductor;
    the control plane then owed a stall again from the end of the wait (`rearmed`, its gaps e9ec3f0a and a7e50dc8)."""
    pol, led = limited(tmp_path, in_review=BUILT), SQLiteLedger()
    board = Wakes([filed(CONTROL, 0, "ctl", LINE), *held("WX-1")])
    a_pass(pol, led, board, 1, first=True)
    handed_in(board)
    a_pass(pol, led, board, 64)
    board.said(control(70, "pause"))
    a_pass(pol, led, board, 71)
    board.said(control(300, "resume"))
    a_pass(pol, led, board, 301)
    a_pass(pol, led, board, 362)
    assert [w[0] for w in board.woken] == ["WX-1", "WX-1"]


# --- D. a hold on the work or above it, and an open sub-issue ---------------------------------------------------------
@pytest.mark.parametrize("case, why", [
    ("hold on it", f"{ANN} said `hold` on it or on an issue above it"),
    ("hold above it", f"{ANN} said `hold` on it or on an issue above it"),
    ("an open sub-issue", "WX-5 is open under it")])
def test_a_hold_on_the_work_or_above_it_and_an_open_sub_issue_hold_its_limits_and_its_ask(tmp_path, case, why):
    """The control plane's own wait and its family's held every stall and ask (cp/steps/timeouts.py:1032-1040), and a
    request whose sub-issues carried the work fired no stall (:1042-1045)."""
    pol, led = limited(tmp_path, in_review=HELD), SQLiteLedger()
    parent = {"parent": "WX-4"} if case == "hold above it" else {}
    board = Wakes([filed("WX-4", 0, "WX-4:f", LINE), *held("WX-1", **parent)])
    a_pass(pol, led, board, 1, first=True)
    handed_in(board)
    board.said({"hold on it": ev("issue.comment", 4, "WX-1", "h1", Actor(ANN, "Ann"), text="hold"),
                "hold above it": ev("issue.comment", 4, "WX-4", "h1", Actor(ANN, "Ann"), text="hold"),
                "an open sub-issue": filed("WX-5", 4, "WX-5:f", LINE, parent="WX-1")}[case])
    for n in (5, 64, 184, 200):
        a_pass(pol, led, board, n)
    assert board.woken == [] and asked(board) == []
    assert said(led, "WX-1", timeouts.HELD) == [f"Its time limit in `in_review` waits: {why}."]


# --- E. work that sits with an agent (STK-3230) -----------------------------------------------------------------------
def test_stk_3230_work_given_to_an_agent_that_sits_in_its_state_wakes_the_conductor(tmp_path):
    """STK-3230 was given to an agent at 11:37Z on 2026-11-12, had one run, and sat in `admitted` from then on: no clock
    saw it. Its state's limit wakes the Conductor 60 minutes after its entry, whoever moved it there."""
    pol = limited(tmp_path, todo="{owner: team, unless: [paused, on_hold, items_open], "
                                 "limits: [{after_min: 60, wake: Conductor}], timeout_h: 3, ask: owner}")
    led, board = SQLiteLedger(), Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "todo", "backlog", CONDUCTOR), started("WX-1", "t-1", 3),
               finished("WX-1", "t-1", 5, "ok"))
    a_pass(pol, led, board, 61)
    assert board.woken == []
    a_pass(pol, led, board, 63)
    assert board.woken == [("WX-1", CONDUCTOR.id, wake_text("WX-1", 61, "todo", "request.states.todo.limits.wake.60"))]


# --- F. building: only when no run goes on it and the work waits on nothing -------------------------------------------
# the operating team's `building` row, on the default pack's `in_progress`
BUILDING = ("{owner: assignee, unless: [paused, on_hold, items_open, quiet_time], limits: [{when: ['route in [request, "
            "item]', not run_going, not person_waits], then: wake Conductor, why: its time in building is up, "
            "after_min: 240}]}")
TRIAL = {"metadata": {"public_pr": "mandately/mandately#7"}}
STEP = {"step_id": "WX-8", "request": "WX-1", "person": BO, "what": "Upload the key", "command": "upload",
        "reply": "done", "filed_by": AGENT.id, "metadata": {"ledger_kind": "step"}}


def quiet_days(led, fixed: bool = True) -> None:
    """A class's request, WX-1, which lifecycle.yml `repeats` holds open for its quiet days once its work closed done
    (`fixed`: core.repeats `held_quiet`), whatever its class."""
    led.put(Row(id="repeat:refused:command.go/1", kind=repeats.KIND, state=repeats.OPEN, opened=mins(0),
                updated=mins(0), data={"class": "refused:command.go", "kind": "refused", "round": 1, "issue": "WX-1",
                                       **({repeats.FIXED: mins(0).isoformat()} if fixed else {})}))


@pytest.mark.parametrize("marks, early, later, ledger, woken, why", [
    ({}, [], {}, None, [CONDUCTOR.id], None),
    ({}, [started("WX-1", "t-1", 3)], {}, None, [], None),                               # a run goes on it
    ({"metadata": {"after": "WX-7"}}, held("WX-7", 0.1), {}, None, [], "it waits on WX-7"),
    ({}, [edit("WX-1", 1.5, metadata={"parked": "until the partner's go"})], {}, None, [], None),
    ({"start_date": "2026-11-30"}, [], {}, None, [], None),                              # a day to come
    ({}, [], {}, quiet_days, [],
     "it waits until lifecycle.yml `repeats` closes it, once its class reads zero for 7 days"),       # Mandately's
    ({}, [], {}, lambda led: quiet_days(led, fixed=False), [CONDUCTOR.id], None),         # its work not done yet
    (TRIAL, [changes(150)], {}, None, [], "it waits on the contributor's next head on mandately/mandately#7"),
    (TRIAL, [passed(150)], {}, None, [CONDUCTOR.id], None),
    ({}, [ev("step.opened", 0.8, "WX-8", "s1", **STEP), edit("WX-1", 1.5, metadata={"waiting_on": "WX-8 (Bo)"})],
     {201: [ev("step.closed", 200, "WX-8", "s2", step_id="WX-8", request="WX-1", result="ok")],
      243: [started("WX-1", "t-1", 202)]}, None, [AGENT.id], None),                      # its holder woken at once
], ids=["nothing", "run", "after", "parked", "date", "quiet", "not-quiet", "trial", "trial-passed", "step"])
def test_building_work_is_woken_at_240_minutes_only_while_it_waits_on_nothing(tmp_path, marks, early, later, ledger,
                                                                               woken, why):
    """The control plane's `building.state.stall.240` waited while a run was active (policy/lifecycle.yml:526), and
    dropped the stall while the row waited on a person or the clock (cp/steps/timeouts.py:1030-1046). Each wait the
    time limits can be held by (`waits_elsewhere`, core.reactions `_own_wait`) holds the operating team's `building`
    row for any work: an `after`, a park, a day, a repeat request in its quiet days, which only Mandately closes
    (STK-5794), and a trial whose review asked for changes, which only the contributor's next head ends (STK-5757).
    A step its wait names that closes wakes the work's own agent in that pass (STK-5452, STK-5723), whose run then
    holds the Conductor's wake: a person's wait gates that wake (`not person_waits`) but holds no clock (core.timeouts
    `named`), so the wait's time counts towards the 240 minutes."""
    pol = limited(tmp_path, in_progress=BUILDING)
    led, board = SQLiteLedger(), Wakes([*held(**marks), *early])
    if ledger:
        ledger(led)
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"))
    for n in (201, 243):
        board.said(*later.get(n, ()))
        a_pass(pol, led, board, n)
    assert [w[1] for w in board.woken if w[0] == "WX-1"] == woken
    assert why is None or said(led, "WX-1", timeouts.HELD) == [f"Its time limit in `in_progress` waits: {why}."]


# --- G. a retry row acts `max` times, `after_min` apart ---------------------------------------------------------------
def test_a_retry_row_wakes_the_assignee_three_times_20_minutes_apart_then_stops(tmp_path):
    """The control plane's `released.state.retry.20`, max 3 (policy/lifecycle.yml:523): a limit with `max` acts that
    often, each `after_min` past the one before, on the same record of the state. It wakes the agent the work is
    assigned to, though that agent moved it into the state."""
    pol = limited(tmp_path, todo="{owner: team, limits: [{after_min: 20, wake: assignee, max: 3}]}")
    led, board = SQLiteLedger(), Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "todo", "backlog"))
    for n in (21, 22, 41, 42, 61, 62, 81, 120):
        a_pass(pol, led, board, n)
    assert [w[:2] for w in board.woken] == [("WX-1", AGENT.id)] * 3
    assert [t.at for t in led.transitions("board:WX-1") if t.rule == "state.entered"] == [mins(22), mins(42), mins(62)]


# --- H. the numbers of the checked starts are rows ------------------------------------------------------------------
@pytest.fixture
def thrice(rules):  # noqa: F811 - the fixture, by name
    """test_plan_dispatch.py's rules with the operating team's `run.starts`: tried 3 times, 20 minutes apart."""
    life = (rules / "lifecycle.yml").read_text()
    assert STARTS in life
    (rules / "lifecycle.yml").write_text(format_4(life.replace(STARTS, "starts: {within_min: 5, retries: 3, every_min: 20}")))
    return policy.load(rules)


STARTS = "starts: {within_min: 5, retries: 1, every_min: 5}"     # the default pack's


def test_a_start_that_never_comes_is_tried_three_times_20_minutes_apart(thrice, reg, released):  # noqa: F811
    """The control plane dispatched a build with no run again at 20 minutes, 3 times (policy/lifecycle.yml:523,
    `released.state.retry.20`); `run.starts` holds the same numbers, where Mandately tried once, a number in code."""
    b, led = released, SQLiteLedger()
    given_one(thrice, reg, b, led)
    b.tick(5)
    assert pass_(thrice, reg, b, led).restarted == 1
    for gap in (10, 7, 18, 30, 60):     # passes 12, 20, 40, 72 and 133 minutes after the first: each wake's comment
        b.tick(gap)                     # takes the board a minute
        pass_(thrice, reg, b, led)
    times = [t.at for t in led.transitions("board:WX-31") if t.rule == starts.RETRIED]
    assert len(times) == 3 and len(woken(b)) == 3
    assert [round((b - a).total_seconds() / 60) for a, b in zip(times, times[1:])] == [20, 20]
    assert woken(b)[2][1].removesuffix(f"\n\n{thrice.signature}").endswith(
        ", and no run of yours started. Mandately wakes you again, 3 of 3 times.")
    assert thrice.run_starts == policy.Starts(5, 3, 20)


def test_the_default_pack_tries_a_start_once_after_5_minutes():
    assert policy.load(Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default").run_starts == \
        policy.Starts(5, 1, 5)


# --- I. an open ask is reminded after a day -------------------------------------------------------------------------
@pytest.mark.parametrize("closed", [False, True])
def test_an_open_ask_is_reminded_once_after_a_day_on_its_own_issue_and_a_closed_one_never(tmp_path, closed):
    """The control plane reminded every open ask once after a day, never on one closed on the board
    (policy/lifecycle.yml:587 `nudge`, cp/steps/timeouts.py:1146 and `child_open` :1181), in its words: "Reminder:
    this ask has had no answer for a day ... Reply on it, or say it no longer applies." """
    pol = limited(tmp_path, rows=REMINDER, in_review="{owner: reviewer, timeout_h: 1}")
    led, board = SQLiteLedger(), Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    handed_in(board)
    a_pass(pol, led, board, 64)                             # the ask, on WX-1, mentioning Ann
    (ask,) = led.rows(kind="ask")
    if closed:
        board.said(move("WX-1", 70, "in_progress", "in_review"))
    for n in (64 + 1439, 64 + 1441, 64 + 1500):
        a_pass(pol, led, board, n)
    reminders = [p for p in board.posted if p[1].startswith("Reminder")]
    if closed:
        assert reminders == []
        return
    assert reminders == [("WX-1", "Reminder: this ask has had no answer for 24 hours (WX-1, lifecycle.yml "
                                  "reactions.reminder). Reply on it, or say it no longer applies.", [ANN])]
    assert said(led, ask.id.removeprefix("board:"), "state.entered") == [f"Woke the owner: {reminders[0][1]}"]


def test_a_ship_ask_is_an_ask_row_and_is_reminded_on_its_own_issue(tmp_path):
    """The control plane reminded its ship ask after a day (policy/lifecycle.yml:576, `ship_asked` after 1440); the
    ship ask is an ask row since mandately#273, so the one reminder row covers it."""
    import shutil
    import test_ship_all as ship
    from test_departure import merged
    from test_integrator_shipper import PACKS, CY, Forge
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude]\naliases:\n  multica-agent:a-int: Integrator\n")
    (d / "lifecycle.yml").write_text(format_4((d / "lifecycle.yml").read_text().replace("\nreactions:\n",
                                                                               "\nreactions:\n" + REMINDER, 1)))
    pol = policy.load(d)
    board, forge, led = ship.Filing(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-22")
    board.say(8, "ship", CY, ref="WX-22")
    ship.run(pol, led, board, forge, 10)
    (child,) = board.filed
    for n in (1449, 1451, 1500):
        ship.run(pol, led, board, forge, n)
    reminders = [(r, m) for r, t, m in board.comments if t.startswith("Reminder")]
    assert child["assignee"] == "ann" and reminders == [(child["key"], ("ann",))]  # whom it was given to (STK-5443)


# --- J. no clock ends in silence --------------------------------------------------------------------------------------
def test_work_past_its_last_wake_only_limit_is_named_by_health_and_work_whose_state_ends_in_an_ask_once(tmp_path):
    """The control plane's stalls ended in nothing for a state with no ask after them; here `mand health` names that
    work, in the late finding's shape. A state that ends in an ask is named once, as late, after its ask."""
    pol = limited(tmp_path, todo="{owner: team, limits: [{after_min: 100, wake: Conductor}]}", in_review=BUILT)
    led, board = SQLiteLedger(), Wakes([*held("WX-1"), *held("WX-2")])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "todo", "backlog"))
    handed_in(board, "WX-2")

    def late(n: float) -> list[dict]:
        return next((f.data["waits"] for f in health.check(pol, led, mins(n), mins(n) - timedelta(hours=24))
                     if f.kind == "late"), [])
    a_pass(pol, led, board, 64)                             # WX-2 woken: its state ends in an ask
    assert late(64) == []
    a_pass(pol, led, board, 103)                            # WX-1 woken: its limit was its last
    assert [w[:2] for w in board.woken] == [("WX-2", CONDUCTOR.id), ("WX-1", CONDUCTOR.id)]
    assert late(104) == [{"row": "board:WX-1", "kind": "request", "state": "todo", "hours": 1.7, "limit_h": 1.7}]
    a_pass(pol, led, board, 190)                            # WX-2 asked: named once, as late
    assert [w["row"] for w in late(190)] == ["board:WX-1", "board:WX-2"]


# --- K. the rows ------------------------------------------------------------------------------------------------------
def test_a_limit_loads_to_the_same_row_as_a_reactions_row_with_its_values(tmp_path):
    pol = limited(tmp_path / "limit", in_review="{owner: reviewer, unless: [paused], limits: [{after_min: 60, "
                                                "wake: Conductor, max: 2, unless: [run_going]}]}")
    (limit,) = [r for r in pol.reactions if r.on == "state.entered" and r.kinds == ("request",)]   # not an incident's
    row = limited(tmp_path / "row", rows="  x: {on: state.entered, kinds: [request], states: [in_review], "
                                         "after_min: 60, wake: Conductor, max: 2, unless: [paused, run_going]}\n")
    (same,) = [r for r in row.reactions if r.on == "state.entered" and r.kinds == ("request",)]
    assert dataclasses.replace(limit, key=same.key) == same
    assert (limit.key, limit.name) == (KEY, "in_review.wake.60")


def test_limits_of_the_same_state_on_requests_and_builds_are_two_rows_with_one_name(tmp_path):
    pol_with(tmp_path, rows="")
    d = tmp_path / ".mandately-default"
    review = "    in_review: {owner: reviewer, category: started}"
    life = (d / "lifecycle.yml").read_text().replace(       # the request's and the build's
        review, review.replace("}", ", limits: [{after_min: 60, wake: Conductor}]}"), 2)
    (d / "lifecycle.yml").write_text(format_4(life))
    keyed = {r.key: r for r in policy.load(d).reactions if r.on == "state.entered" and "incident" not in r.kinds}
    assert {k: (r.kinds, r.name) for k, r in keyed.items()} == {
        KEY: (("request",), "in_review.wake.60"),
        "build.states.in_review.limits.wake.60": (("build",), "in_review.wake.60")}



INCIDENT = "    triaging: {owner: owner, category: started}"


def incident_limit(tmp_path: Path, limit: str, fmt: int) -> Path:
    """test_reactions.py's default pack, its incident `triaging` state with `limits: [<limit>]`, in rules format `fmt`
    (`pol_with` writes 4)."""
    pol_with(tmp_path, rows="")
    d = tmp_path / ".mandately-default"
    text = (d / "lifecycle.yml").read_text()
    assert INCIDENT in text
    text = text.replace(INCIDENT, INCIDENT.replace("}", f", limits: [{limit}]}}"), 1)
    (d / "lifecycle.yml").write_text(re.sub(r"(?m)^format: \d+", f"format: {fmt}", text, count=1))
    return d


@pytest.mark.parametrize("limit, fmt", [("{after_min: 30, then: wake Conductor, why: nobody triages it}", 5),
                                        ("{after_min: 30, wake: Conductor}", 4)])
def test_stk_4357_an_incident_states_limit_loads_as_every_states_does(tmp_path, limit, fmt):
    """An incident state's limit is every state's row (`after_min`, `then`, `why`, ...), and a format 4 file's `wake`
    upgrades to it as any state's does (core.old_rules `to_5`). Its schema took the older `wake` row, which the loader
    refuses, so no incident limit loaded. The control plane had none (its policy/lifecycle.yml `timeouts` hold no
    incident row): this is the rows' own, read by core.policy `_limits` as each block's."""
    (r,) = [r for r in policy.load(incident_limit(tmp_path, limit, fmt)).reactions
            if r.key.startswith("incident.states.triaging.")]
    assert (r.key, r.kinds, r.states, r.after_min, r.wake) == ("incident.states.triaging.limits.wake.30", ("incident",),
                                                                 ("triaging",), 30, "Conductor")


def test_stk_4357_an_incident_states_limit_in_the_older_wake_row_names_the_row_it_takes(tmp_path):
    d = incident_limit(tmp_path, "{after_min: 30, wake: Conductor}", 5)
    with pytest.raises(policy.PolicyError, match=r"^lifecycle\.yml: incident\.states\.triaging\.limits\[0\] takes "
                                                 r"`after_min`, `then` \(`wake <whom>`\) and `why`"):
        policy.load(d)

INC = "incident:grafana:err@1"


def incident_moved(led, n: float, to: str, frm: str | None, issue: str | None = "WX-1") -> None:
    """The incident INC, on `issue`, moved from `frm` to `to` at minute `n`, as core.incidents moves it."""
    row = led.get(INC) or Row(id=INC, kind="incident", state=to, opened=mins(n), updated=mins(n),
                              refs=[f"board:{issue}"] if issue else [], data={"issue": issue} if issue else {})
    row.state, row.updated = to, mins(n)
    led.put(row)
    led.record(Transition(INC, mins(n), to, "mandately", "bot", from_state=frm, event=f"{INC}#{to}@{n}"))


@pytest.mark.parametrize("holder", ["agent", "person", None])
def test_a_resolved_incident_wakes_the_agent_holding_its_issue_once_per_incident(tmp_path, holder):
    """The control plane mentioned the Ops agent holding an incident at its first resolve, once per incident, so it
    writes the outcome and closes it (tools/grafana_alerts.py:14-16, STK-1810). The default pack's `resolved` limit
    ports it: 5 minutes after the alert stopped firing it wakes the assignee of the issue the incident names
    (`_issue_row`), not of the incident's own row id, which no board holds; an incident state's limit loaded since
    STK-4357 and had never woken anyone. From 2026-11-16 to 12-04, six of the seven incidents that resolved on the
    first team's ledger waited 7.5 to 83.5 hours for someone to close them. It counts over the work, so a re-fire and a
    second resolve wake nobody again. An issue a person holds is theirs, and an incident with no issue reaches nobody,
    saying why."""
    pol, led = pol_with(tmp_path, rows=""), SQLiteLedger()
    given = {"agent": {"assignee": AGENT.id, "assignee_type": "agent"},
             "person": {"assignee": ANN, "assignee_type": "member"}}.get(holder or "", {})
    board = Wakes([filed("WX-1", 0, "WX-1:f", **given)])
    a_pass(pol, led, board, 1, first=True)                  # WX-1 on the ledger
    issue = "WX-1" if holder else None
    incident_moved(led, 1.5, "triaging", None, issue)
    incident_moved(led, 2, "resolved", "triaging", issue)
    a_pass(pol, led, board, 6)
    assert board.woken == []
    a_pass(pol, led, board, 8)
    a_pass(pol, led, board, 9)                              # a second pass wakes nobody
    reasons = [t.reason for t in led.transitions(INC) if t.rule == "state.entered"]
    if holder != "agent":
        assert board.woken == [] and reasons == [
            "It is assigned to the owner, a person, so nobody is woken." if holder else
            "The incident names no issue the ledger holds, so nobody is woken."]
        return
    key = "incident.states.resolved.limits.wake.5"
    text = (f"The incident on WX-1 has been `resolved` for 6 minutes and has not moved (lifecycle.yml {key}). Move it "
            "on, ask a person, or park it with the reason. Or record what it waits on in your `note`'s `waits_on`, "
            "naming the issue, day or person that ends it.")
    assert board.woken == [("WX-1", AGENT.id, text)]
    found = {f.kind: f.units for f in health.check(pol, led, mins(70), mins(70) - timedelta(hours=24))}
    assert INC in found["alerts"] and INC not in found.get("late", [])     # left open: Ops', never the doctor's
    incident_moved(led, 80, "triaging", "resolved")         # it fires again, and stops again
    incident_moved(led, 90, "resolved", "triaging")
    for n in (96, 100):
        a_pass(pol, led, board, n)
    assert len(board.woken) == 1


HOLDS = ("paused, on_hold, unreleased, waits_elsewhere, run_going, run_since, usage_stopped, control_cancelled, "
         "left_something, moved_since, reviewed_at_head, passed_at_head, lands_again, items_open, seat_out, no_slot, "
         "waits_slot, parked, after_open, ask_open, command, red_elsewhere, box_due, box_queued, passed_newer, "
         "person_waits, waits_admission, quiet_time, head_on_main")
AT = "lifecycle.yml: request.states.in_review"
ROUTES = "request, item, ask, step, host"


@pytest.mark.parametrize("spec, says", [
    ("{owner: reviewer, limits: {after_min: 60}}", f"{AT}.limits is a list of rows, such as "
     "[{after_min: 60, wake: Conductor}]"),
    ("{owner: reviewer, limits: [{after_min: 60, wake: Conductor, when: now}]}", f"{AT}.limits[0].when is a list of "
     "terms, such as [state_entered, state is built, not paused]"),
    ("{owner: reviewer, limits: [{after_min: 60, wake: Conductor, counts: hold}]}", f"{AT}.limits[0].counts: `hold` "
     "is not something its most times count over: spell or work"),
    ("{owner: reviewer, limits: [{wake: Conductor}]}", f"{AT}.limits[0].after_min is a number of minutes above 0"),
    ("{owner: reviewer, limits: [{after_min: 0, wake: Conductor}]}",
     f"{AT}.limits[0].after_min is a number of minutes above 0"),
    ("{owner: reviewer, limits: [{after_min: 60}]}", f"{AT}.limits[0] takes `after_min`, `then` (`wake <whom>`) and "
     "`why`, and optionally `when`, `max`, `counts`, `title` and `does`"),
    ("{owner: reviewer, limits: [{after_min: 60, wake: Conductor}, {after_min: 60, wake: assignee}]}",
     f"{AT}.limits: two rows wake at 60 minutes: give one of them other minutes"),
    ("{owner: reviewer, limits: [{after_min: 60, wake: Conductor, max: 0}]}",
     f"{AT}.limits[0].max is a whole number of times, 1 or more"),
    ("{owner: reviewer, limits: [{after_min: 60, wake: Conductor, unless: [asleep]}]}",
     no_term(f"{AT.removeprefix('lifecycle.yml: ')}.limits[0]", "not asleep")),
    ("{owner: reviewer, limits: [{after_min: 60, wake: asked}]}",
     f"{AT}.limits[0].wake: `asked` is the people an ask is for, on `kinds: [ask]` alone"),
    ("{owner: reviewer, unless: [asleep]}", f"{AT}.unless: `asleep` is not a hold Mandately knows: one of {HOLDS}"),
    ("{owner: reviewer, ask: owner}", f"{AT}.ask needs a `timeout_h`: it names whom the time limit's asks go to"),
    ("{owner: reviewer, timeout_h: 3, ask: lead}", f"{AT}.ask is `owner` or a role in people.yml (go, release, ship)"),
    ("{owner: reviewer, limits: [{after_min: 60, wake: Conductor, routes: [build]}]}",
     f"{AT}.limits[0].routes: `build` is not a route intake gives work: one of {ROUTES}"),
    ("{owner: reviewer, ask_routes: [request]}",
     f"{AT}.ask_routes needs a `timeout_h`: it names the work the time limit's asks are for"),
    ("{owner: reviewer, timeout_h: 3, ask_routes: [items]}",
     f"{AT}.ask_routes: `items` is not a route intake gives work: one of {ROUTES}"),
])
def test_a_mistake_in_a_states_limits_unless_or_ask_names_its_key(tmp_path, spec, says):
    with pytest.raises(policy.PolicyError) as e:
        limited(tmp_path, in_review=spec)
    assert str(e.value) == says


ROUTED = ("reads the route intake gave a request: it is for `on: state.entered` rows of requests and builds, and "
          "their states' `limits`")


@pytest.mark.parametrize("row, says", [
    ("  x: {on: state.entered, kinds: [request], states: [in_review], wake: asked}\n",
     "lifecycle.yml: reactions.x.wake: `asked` is the people an ask is for, on `kinds: [ask]` alone"),
    ("  x: {on: state.entered, kinds: [ask], states: [open], wake: Conductor}\n",
     "lifecycle.yml: reactions.x: on `kinds: [ask]` a row reminds the people an ask is for, alone: give it "
     "`wake: asked`"),
    ("  x: {on: state.entered, kinds: [ask], states: [asked], wake: asked}\n",
     "lifecycle.yml: reactions.x.states: `asked` is not a state of its kinds"),
    ("  x: {on: after.closed, wake: holder, routes: [item]}\n", f"lifecycle.yml: reactions.x.routes {ROUTED}"),
    ("  x: {on: state.entered, kinds: [ask], states: [open], wake: asked, routes: [ask]}\n",
     f"lifecycle.yml: reactions.x.routes {ROUTED}"),
    ("  x: {on: state.entered, states: [in_review], wake: Conductor, routes: [hosts]}\n",
     f"lifecycle.yml: reactions.x.routes: `hosts` is not a route intake gives work: one of {ROUTES}"),
])
def test_a_mistake_in_a_reminder_or_routes_row_names_its_key(tmp_path, row, says):
    with pytest.raises(policy.PolicyError) as e:
        limited(tmp_path, rows=row)
    assert str(e.value) == says


@pytest.mark.parametrize("starts_, says", [
    ("{within_min: 5, retries: 1}", "lifecycle.yml: run.starts takes `within_min`, `retries` and `every_min`, each "
                                    "given"),
    ("{within_min: 0, retries: 1, every_min: 5}",
     "lifecycle.yml: run.starts.within_min is a number of minutes above 0"),
    ("{within_min: 5, retries: -1, every_min: 5}", "lifecycle.yml: run.starts.retries is a whole number of times, 0 or "
                                                   "more"),
    ("{within_min: 5, retries: 1, every_min: 0}", "lifecycle.yml: run.starts.every_min is a number of minutes above 0"),
])
def test_a_mistake_in_run_starts_names_its_key(tmp_path, starts_, says):
    pol_with(tmp_path, rows="")
    d = tmp_path / ".mandately-default"
    (d / "lifecycle.yml").write_text(format_4((d / "lifecycle.yml").read_text().replace(STARTS, f"starts: {starts_}")))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert str(e.value) == says


# --- L. the upgrade: nothing fires in a burst ---------------------------------------------------------------------
def test_an_upgrade_wakes_nobody_for_work_that_sat_in_its_state_before_its_limit_first_ran(tmp_path):
    """The code with limits first runs on a ledger the executor has run on for days (`reactions:first`): WX-1 has been
    in review for 10 hours. Its limit's first run is that pass, so its spell is from before it: recorded once, and
    nobody woken, as the executor treats any fact from before it first ran; the next entry is woken as usual. A row
    that acted on this ledger before (here the entry wake) keeps the executor's first run, so what it holds back now is
    still woken later."""
    rows = ("  entered: {on: state.entered, kinds: [request], states: [in_review], wake: Conductor, within_h: 1,\n"
            "            unless: [run_going]}\n")
    before = limited(tmp_path / "before", rows=rows)
    after = limited(tmp_path / "after", rows=rows, in_review="{owner: reviewer, limits: [{after_min: 60, "
                                                             "wake: Conductor}]}")
    led, board = SQLiteLedger(), Wakes([*held("WX-1"), *held("WX-2"), *held("WX-3")])
    a_pass(before, led, board, 1, first=True)
    handed_in(board, "WX-1")
    handed_in(board, "WX-2", 5)
    a_pass(before, led, board, 7)                           # the entry wake of both
    board.said(started("WX-3", "t-3", 590))
    handed_in(board, "WX-3", 597)                           # held while its worker's run goes
    a_pass(before, led, board, 599)
    assert [w[0] for w in board.woken] == ["WX-1", "WX-2"]
    led.set_mark(reactions.ROWS, None)                      # as the code before this change left the ledger
    board.woken.clear()
    a_pass(after, led, board, 603)                          # 10 hours after WX-1 was handed in
    assert [w[:2] for w in board.woken] == [("WX-1", CONDUCTOR.id), ("WX-2", CONDUCTOR.id)] and \
        all("would stay open even if every wait it names ended" in w[2] for w in board.woken)
    board.woken.clear()         # the `stuck` heal of what the pass at 599 found under rules with no limit (STK-5240)
    assert said(led, "WX-1", "state.entered")[-1] == ("WX-1 entered `in_review` before this rule first ran on this "
                                                      "ledger, so it wakes nobody.")
    board.said(finished("WX-3", "t-3", 640, "ok"))
    a_pass(after, led, board, 641)                          # the entry row ran before: WX-3's entry is still woken
    a_pass(after, led, board, 700)
    assert [w[0] for w in board.woken] == ["WX-3"]
    board.said(move("WX-1", 710, "in_progress", "in_review"), move("WX-1", 711, "in_review", "in_progress"))
    a_pass(after, led, board, 712)
    a_pass(after, led, board, 772)
    assert [w[0] for w in board.woken] == ["WX-3", "WX-1", "WX-1"]  # its entry, then its limit


def limits(limit: str, asks: bool = True) -> str:
    """The operating team's `built` (BUILT) with its one limit `limit`, and without its asks unless `asks`."""
    return "{owner: reviewer, unless: [paused, on_hold], " + ("timeout_h: 3, ask: owner, " if asks else "") + \
        f"limits: [{limit}]}}"


@pytest.mark.parametrize("limit, times", [("{after_min: 60, wake: Conductor, unless: [run_going]}", 1),
                                          ("{after_min: 20, wake: Conductor, max: 3}", 3)])
def test_stk_3373_a_spell_recorded_as_from_before_the_limit_wakes_its_max_and_then_nobody(tmp_path, limit, times):
    """STK-3373, STK-3321 and STK-3312 sat in `built` when the limits first ran at 22:21:29Z on 2026-11-14 (part 1,
    mandately#299): each spell was recorded once as from before the rule, under the spell's own event. Part 2
    (mandately#305) counts such a spell from the first run, as the state's asks do, and left that record out of what
    the limit did, so it woke the Conductor and recorded the wake under the same event: the ledger takes an event
    once, the wake went unrecorded, and every pass from 00:15Z on 11-15 woke again (STK-3373 13 times). The limit
    wakes its `max`, `after_min` apart, each recorded under an event of its own, then nobody, whatever the passes."""
    before, part1 = limited(tmp_path / "before"), limited(tmp_path / "part1", in_review=limits(limit, asks=False))
    after = limited(tmp_path / "after", in_review=limits(limit))
    led, board = SQLiteLedger(), Wakes([*held()])
    a_pass(before, led, board, 1, first=True)
    handed_in(board)                                        # in review from minute 3
    a_pass(before, led, board, 5)
    a_pass(part1, led, board, INSTALL)                      # part 1's first run of the limit: the spell is from before
    (rec,) = [t for t in led.transitions("board:WX-1") if t.rule == "state.entered"]
    assert rec.reason == "WX-1 entered `in_review` before this rule first ran on this ledger, so it wakes nobody."
    for n in range(INSTALL + 1, INSTALL + 201):             # part 2 from here, a pass every minute
        if n == INSTALL + 65:
            board.said(started("WX-1", "t-1", n))
        if n == INSTALL + 70:
            board.said(finished("WX-1", "t-1", n, "ok"))
        a_pass(after, led, board, n)
    after_min = 60 if times == 1 else 20
    assert [w[:2] for w in board.woken] == [("WX-1", CONDUCTOR.id)] * times
    acts = [t for t in led.transitions("board:WX-1") if t.rule == "state.entered"][1:]
    assert [t.at for t in acts] == [mins(INSTALL + after_min * k) for k in range(1, times + 1)]
    assert [t.event for t in acts] == [f"{rec.event}#{k}" for k in range(2, times + 2)]
    assert all(t.reason.startswith("Woke Conductor: ") for t in acts)
    assert [a[0] for a in asked(board)] == ["WX-1"]         # the owner at 3 hours from the first run, once


def test_an_act_whose_event_the_row_holds_already_is_never_made_and_the_pass_says_so(tmp_path):
    """The ledger records an event on a row in a state once (core.ledger `record`): an act under an event the row
    holds already, of any rule, would go unrecorded and be made again on every pass (STK-3373). It is not made."""
    pol, led = limited(tmp_path, in_review=BUILT), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    handed_in(board)
    a_pass(pol, led, board, 4)
    (r,) = [r for r in pol.reactions if r.key == KEY]
    (f,) = reactions.read(r, pol, led, mins(4))
    led.record(Transition(f.row.id, mins(5), "in_review", "someone", "bot", from_state="in_review", event=f.event,
                          rule="another.rule"))
    for n in (64, 65, 66):
        res = a_pass(pol, led, board, n)
    assert board.woken == []
    assert res.unlifted == [f"WX-1: {f.event} is recorded already, so {KEY} does not act"]


# --- M. routes: a limit reads the work intake routed so ---------------------------------------------------------------
ADMITTED = ("{owner: team, unless: [paused, on_hold, items_open], timeout_h: 3, ask: owner, ask_routes: [request], "
            "limits: [{after_min: 60, wake: Conductor, routes: [request]}, {after_min: 100, wake: Conductor, "
            "routes: [item]}]}")


def test_a_limit_and_an_ask_round_read_only_the_routes_they_name(tmp_path):
    """The operating team's work is all `request` rows, and its route tells a request from an item (STK-3356's first
    pass on a copy of the live ledger: `admitted` held requests, items, host work and asks' own issues). Its control
    plane woke the Conductor about an admitted request at 60 minutes and asked at 180 (policy/lifecycle.yml:518-519),
    and about a released build, an item here, at 100 with no ask (:524). WX-2 is an item under WX-4: woken at 100,
    never asked by its state, and named by `mand health` once its last limit acted; the default pack's `stalled` table
    asks once about it 100 minutes later (section O)."""
    pol, led = limited(tmp_path, todo=ADMITTED), SQLiteLedger()
    board = Wakes([*held("WX-1"), *held("WX-4"), *held("WX-2", 0.2, parent="WX-4")])
    a_pass(pol, led, board, 1, first=True)
    assert led.get("board:WX-2").data["route"]["kind"] == "item"
    board.said(move("WX-1", 2, "todo", "backlog"), move("WX-2", 2, "todo", "backlog"))
    for n in (61, 63, 101):
        a_pass(pol, led, board, n)
    assert board.woken == [("WX-1", CONDUCTOR.id, wake_text("WX-1", 61, "todo", "request.states.todo.limits.wake.60"))]
    a_pass(pol, led, board, 103)
    assert board.woken[1] == ("WX-2", CONDUCTOR.id, wake_text("WX-2", 101, "todo",
                                                              "request.states.todo.limits.wake.100"))
    late = next(f.data["waits"] for f in health.check(pol, led, mins(104), mins(80)) if f.kind == "late")
    assert late == [{"row": "board:WX-2", "kind": "request", "state": "todo", "hours": 1.7, "limit_h": 1.7}]
    for n in (184, 400):
        a_pass(pol, led, board, n)
    assert [a[0] for a in asked(board)] == ["WX-1", "WX-2"] and len(board.woken) == 2
    assert asked(board)[1][1].startswith("ASK (decide): WX-2 has waited")


def test_an_asks_own_issue_gets_no_limit_no_ask_round_and_no_held_record_whatever_its_state_says(tmp_path):
    """STK-3512 and STK-3514, asks' own issues, sat in `admitted` and were asked about at 180 minutes in STK-3356's
    first pass on a copy of the live ledger. An ask's own issue is not work (core.asks `is_issue`): its ask has the
    reminder. WX-1, a request in the same state, is the measure."""
    pol = limited(tmp_path, todo="{owner: team, unless: [paused, on_hold], timeout_h: 3, ask: owner, "
                                 "limits: [{after_min: 60, wake: Conductor}]}")
    led, board = SQLiteLedger(), Wakes([*held("WX-1"), *held("WX-3", 0.2, metadata={"ledger_kind": "ask"})])
    a_pass(pol, led, board, 1, first=True)
    assert led.get("board:WX-3").data["route"]["kind"] == "ask"
    board.said(move("WX-1", 2, "todo", "backlog"), move("WX-3", 2, "todo", "backlog"))
    for n in (63, 184):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken] == ["WX-1"] and [a[0] for a in asked(board)] == ["WX-1"]
    board.said(*(ev("issue.comment", 190, k, f"{k}:h", Actor(ANN, "Ann"), text="hold") for k in ("WX-1", "WX-3")))
    a_pass(pol, led, board, 191)
    assert said(led, "WX-1", timeouts.HELD) and said(led, "WX-3", timeouts.HELD) == []


# --- N. plan: only before the work started ----------------------------------------------------------------------------
@pytest.fixture
def before_start(rules):  # noqa: F811 - the fixture, by name
    """test_plan_dispatch.py's rules whose `plan` row reads work only before it started, as the operating team's does."""
    life = (rules / "lifecycle.yml").read_text()
    row = "  plan: {when: [request_unplanned, not paused, not seat_out, not no_slot], then: assign planner,"
    assert row in life
    (rules / "lifecycle.yml").write_text(life.replace(row, row.replace("request_unplanned,",
                                                                       "request_unplanned, 'state in [backlog, todo]',")))
    return policy.load(rules)


@pytest.mark.parametrize("status", ["in_progress", "in_review"])
def test_a_released_request_in_its_start_state_or_past_it_with_no_plan_is_not_given_to_plan(before_start, reg,
                                                                                            status):
    """The control plane planned an `admitted` row (policy/lifecycle.yml:58) and never a `built` one
    (cp/steps/dispatch.py:117 `PLAN_STATES`, :594-612): STK-1880 and STK-2286, `built` and planned before the switch,
    were kept from the Conductor only by their `Waits on:` lines. A `plan` row that names `backlog` and `todo`."""
    pol = before_start
    b, led = Board(), SQLiteLedger()
    b.file("Request WX-8", "Something to plan.", {"impact": "C"}, ("member", "u-ann"), key="WX-8", status=status)
    for key in ("WX-7", "WX-8"):                                # WX-7, in `todo`, is the measure
        b.say(key, "release")
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert [a for a in assigned(b) if a[0] == "WX-8"] == [] and ("WX-7", "a-planner", None) in assigned(b)
    assert led.get("board:WX-8").state == status
    assert [t for t in led.transitions("board:WX-8") if t.rule == dispatch.PLAN_RULE] == []


# --- O. an item a wake did not move asks a person once (STK-3605) -----------------------------------------------------
def stalled_case(tmp_path: Path, selection_yml: str | None = None, **states: str):
    """WX-1, a request, and WX-2, an item under WX-4, enter `todo` at minute 2; `todo` is the operating team's
    `admitted` (ADMITTED) unless `states` names it: its limit for items wakes the Conductor at 100 minutes, and its ask
    reads requests only. `selection_yml` is the team's own selection.yml, when it has one."""
    pol = limited(tmp_path, **{"todo": ADMITTED, **states})
    if selection_yml is not None:
        d = tmp_path / ".mandately-default"
        (d / "selection.yml").write_text(selection_yml)
        pol = policy.load(d)
        pol.reviewers = pol.release_reviewers = ("agent-review",)
    led, board = SQLiteLedger(), Wakes([*held("WX-1"), *held("WX-4"), *held("WX-2", 0.2, parent="WX-4")])
    a_pass(pol, led, board, 1, first=True)
    moved_to = "in_progress" if "in_progress" in states else "todo"
    board.said(move("WX-1", 2, moved_to, "backlog"), move("WX-2", 2, moved_to, "backlog"))
    return pol, led, board


STALLED_WHY = "An item a wake did not move asks a person once: continue, park or cancel"


def test_stk_3605_an_item_a_wake_did_not_move_asks_a_person_once_and_its_move_closes_the_ask(tmp_path):
    """STK-3230, an item under STK-3216, was given to the Lander at 11:37Z on 2026-11-12, had one run and sat in
    `admitted` 74 hours: its state's limit for items woke the Conductor, its state's ask reads requests only, and
    nobody was asked until a person moved it. The control plane had no ask there either: its released build stalled
    at 100 minutes, and nothing came after (policy/lifecycle.yml:524). The default pack's `stalled` table asks once,
    100 minutes after the wake, in the request asks' shape (cp/steps/timeouts.py:550-558); WX-1, a request in the same
    state, keeps its state's own ask alone. Leaving the state closes the ask as moved, and entering it again is a new
    spell, woken and asked anew."""
    pol, led, board = stalled_case(tmp_path)
    for n in (63, 101):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken] == ["WX-1"] and asked(board) == []          # no ask before the limit acts
    a_pass(pol, led, board, 103)                                                    # WX-2's wake
    row = led.get("board:WX-2")
    assert timeouts.wait(row, pol, led) is None                                     # unread before its ask
    w = timeouts.wait(row, pol, led, mins(204))
    assert (w.since, w.limit, w.replies, w.stalled, w.rounds) == (mins(103), 100 / 60, timeouts.STALLED, STALLED_WHY,
                                                                  1)
    for n in (184, 203):                                                            # WX-1's own ask; WX-2 not yet
        a_pass(pol, led, board, n)
    assert [a[0] for a in asked(board)] == ["WX-1"]
    a_pass(pol, led, board, 204)
    ((ref, text, mention),) = asked(board)[1:]
    assert (ref, mention) == ("WX-2", [ANN])                                        # whom the state's `ask` names
    assert text.startswith(
        "ASK (decide): WX-2 has waited 3.4 hours in `todo`, and a wake did not move it. Decide how it goes on.\nIts "
        "time limit woke Conductor on it at 10:43 UTC on 16 November (lifecycle.yml request.states.todo.limits."
        f"wake.100), and it has not moved since. {STALLED_WHY} (selection.yml: stalled@")
    assert "- `continue`: Conductor carries it on: it is woken on this work (recommended)\n" in text
    assert "Reply: `continue` or `park` or `cancel`." in text
    assert "If no answer: it stays in `todo`. Nobody is asked again while it waits there." in text
    assert said(led, "WX-2", pol.rule("timeout.request.todo")) == [
        f"Waited 1.7 hours in `todo` since its last time limit acted, past that limit's 1.7 hours. {STALLED_WHY}. It "
        f"is on {ANN} (`team`)."]
    for n in (205, 400):                                                            # asked once
        a_pass(pol, led, board, n)
    assert [a[0] for a in asked(board)] == ["WX-1", "WX-2"] and len(board.woken) == 2
    late = next(f.data["waits"] for f in health.check(pol, led, mins(401), mins(380)) if f.kind == "late")
    assert [x["row"] for x in late] == ["board:WX-1", "board:WX-2"]                # each named once, as late
    from mandately.cli import inbox
    item = next(i for i in inbox.data(pol, led, person=ANN, control_issue=CONTROL, now=mins(401))["now"]
                if i["issue"] == "WX-2")
    assert (item["tag"], [x["word"] for x in item["words"]]) == ("Late", ["continue", "park", "cancel"])
    assert item["none"] == "If no answer: it stays in `todo`. Nobody is asked again while it waits there."
    board.said(move("WX-2", 410, "in_progress", "todo"))
    a_pass(pol, led, board, 411)
    (ask,) = [r for r in led.rows(kind="ask") if (r.data.get("timeout") or {}).get("row") == "board:WX-2"]
    assert ask.state == "moved"
    board.said(move("WX-2", 420, "todo", "in_progress"))
    for n in (421, 521, 621):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken] == ["WX-1", "WX-2", "WX-2"] and [a[0] for a in asked(board)] == ["WX-1", "WX-2"]
    a_pass(pol, led, board, 622)
    assert [a[0] for a in asked(board)] == ["WX-1", "WX-2", "WX-2"]                # a new spell, asked anew


def test_stk_3230_a_limit_that_recorded_it_wakes_nobody_still_asks_after_min_after_that_record(tmp_path):
    """STK-3230 entered `admitted` before the limits first ran (22:21:29Z on 2026-11-14): its 100-minute limit recorded
    that it wakes nobody, and no ask came until a person moved it at 15:54:58Z on 11-15. The ask comes 100 minutes
    after that record, and says what the limit did."""
    before, after = limited(tmp_path / "before"), limited(tmp_path / "after", todo=ADMITTED)
    led, board = SQLiteLedger(), Wakes([*held("WX-4"), *held("WX-2", 0.2, parent="WX-4")])
    a_pass(before, led, board, 1, first=True)
    board.said(move("WX-2", 2, "todo", "backlog"))
    a_pass(before, led, board, 3)
    a_pass(after, led, board, INSTALL)
    gone = "WX-2 entered `todo` before this rule first ran on this ledger, so it wakes nobody."
    assert said(led, "WX-2", "state.entered") == [gone]
    a_pass(after, led, board, INSTALL + 100)
    assert asked(board) == [] and board.woken == []
    a_pass(after, led, board, INSTALL + 101)
    ((ref, text, _),) = asked(board)
    waited = core_lines.said_hours((INSTALL + 99) / 60)
    assert ref == "WX-2" and text.startswith(
        f"ASK (decide): WX-2 has waited {waited} in `todo`, and a wake did not move it. Decide how it goes on.\nIts time "
        f"limit ran at 15:00 UTC on 17 November (lifecycle.yml request.states.todo.limits.wake.100): {gone} It has not "
        f"moved since. {STALLED_WHY} (selection.yml: stalled@")
    a_pass(after, led, board, INSTALL + 300)
    assert len(asked(board)) == 1 and board.woken == []


@pytest.mark.parametrize("hold, why", [("pause", "a `pause` stands on your control issue, and it is not expedite work"),
                                       ("hold", f"{ANN} said `hold` on it or on an issue above it")])
def test_a_hold_of_the_state_that_stands_gives_no_ask_about_a_stalled_item(tmp_path, hold, why):
    pol = limited(tmp_path, todo=ADMITTED)
    led, board = SQLiteLedger(), Wakes([filed(CONTROL, 0, "ctl", LINE), *held("WX-4"),
                                        *held("WX-2", 0.2, parent="WX-4")])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-2", 2, "todo", "backlog"))
    a_pass(pol, led, board, 103)
    board.said(control(150, "pause") if hold == "pause" else
               ev("issue.comment", 150, "WX-2", "h1", Actor(ANN, "Ann"), text="hold"))
    for n in (151, 204, 400):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken] == ["WX-2"] and asked(board) == []
    assert said(led, "WX-2", timeouts.HELD) == [f"Its time limit in `todo` waits: {why}."]
    assert timeouts.wait(led.get("board:WX-2"), pol, led, mins(400)) is None


def test_the_default_rows_ask_about_an_item_in_building_with_a_spent_wake_and_never_a_request(tmp_path):
    """A request has its state's own asks, or none: the default rows ask about items only. In `in_progress`, a state
    with no ask, WX-1 and WX-2 are woken at 240 minutes; WX-2, an item, is asked 240 minutes after, and its state's
    `owner: assignee`, an agent here, makes the ask the owner's."""
    pol, led, board = stalled_case(tmp_path, in_progress="{owner: assignee, unless: [paused, on_hold], limits: "
                                                         "[{after_min: 240, wake: Conductor, routes: [request, item]}]}")
    for n in (243, 483, 484, 900):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken] == ["WX-1", "WX-2"]
    assert [(a[0], a[2]) for a in asked(board)] == [("WX-2", [ANN])]
    assert asked(board)[0][1].startswith("ASK (decide): WX-2 has waited 8 hours in `in_progress`")


@pytest.mark.parametrize("ends", [400, 600])
def test_an_item_with_a_run_going_is_not_asked_about_and_is_once_the_run_ended_after_min_past_the_wake(tmp_path, ends):
    """An item with a run going is not stuck: while a hold the last limit's own `unless` names stands (`run_going` on
    the operating team's `building` limit), `wake_spent` is false, as the executor holds that limit (core.reactions
    `standing`). WX-2 is woken at 240 minutes and a run goes on it from minute 300. Ended at 400, it is asked once 240
    minutes have passed since the wake (484); ended at 600, past them, it is asked on the next pass, as the limit acts
    once its hold lifts."""
    pol, led, board = stalled_case(tmp_path, in_progress="{owner: assignee, unless: [paused, on_hold], limits: "
                                                         "[{after_min: 240, wake: Conductor, unless: [run_going], "
                                                         "routes: [request, item]}]}")
    a_pass(pol, led, board, 243)
    assert [w[0] for w in board.woken] == ["WX-1", "WX-2"]
    board.said(started("WX-2", "t-2", 300))
    for n in (301, 399) if ends == 400 else (301, 399, 484, 599):
        a_pass(pol, led, board, n)
    assert asked(board) == []                               # 484 to 600: past the wake's 240, the run goes on
    board.said(finished("WX-2", "t-2", ends, "ok"))
    a_pass(pol, led, board, ends + 1)
    if ends == 400:
        a_pass(pol, led, board, 483)
        assert asked(board) == []                           # the run ended, but not 240 minutes past the wake yet
        a_pass(pol, led, board, 484)
    assert [(a[0], a[2]) for a in asked(board)] == [("WX-2", [ANN])]
    a_pass(pol, led, board, 800)
    assert len(asked(board)) == 1 and len(board.woken) == 2


@pytest.mark.parametrize("wait, marks", [("after", {"after": "WX-7"}),
                                         ("parked", {"parked": "until the design is agreed"}),
                                         ("person", {"waiting_on": "Bo's read of the copy"})])
def test_stk_3333_an_item_whose_request_waits_is_asked_about_only_once_that_wait_ends(tmp_path, wait, marks):
    """STK-3333, item 2 of STK-3297's plan, was asked about as STK-3617 on 2026-11-15, though STK-3297 waited on
    STK-3296 by an `after`: `wake_spent` read the holds of the item's own state and its limit's `unless`, and missed a
    wait above the item; the owner parked it. Now it also reads the request above as dispatch reads it before it gives
    one of its items (core.dispatch `ready`, core.timeouts `waits_above`). WX-4, the request above WX-2, waits on an
    open `after` (WX-7), a park or a person's wait written after its release: WX-2 is woken at 103 and asked nobody.
    Once the wait ends, the limit's `after_min` long past the wake, the next pass asks once."""
    pol = limited(tmp_path, todo=ADMITTED)
    led, board = SQLiteLedger(), Wakes([*held("WX-4"), *held("WX-7", 0.1), *held("WX-2", 0.2, parent="WX-4"),
                                        edit("WX-4", 0.8, first_line=LINE, metadata=marks)])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-2", 2, "todo", "backlog"))
    for n in (103, 204, 300):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken if w[0] == "WX-2"] == ["WX-2"] and asked(board) == []
    row = led.get("board:WX-2")
    assert timeouts.waits_above(row, pol, led, mins(300)) == "WX-4"
    assert timeouts.wait(row, pol, led, mins(300)) is None
    board.said(move("WX-7", 310, "done", "backlog") if wait == "after" else
               edit("WX-4", 310, first_line=LINE, metadata={}))
    a_pass(pol, led, board, 311)
    assert timeouts.waits_above(led.get("board:WX-2"), pol, led, mins(311)) is None
    ((ref, text, mention),) = asked(board)
    assert (ref, mention) == ("WX-2", [ANN]) and text.startswith("ASK (decide): WX-2 has waited")
    a_pass(pol, led, board, 500)
    assert len(asked(board)) == 1


@pytest.mark.parametrize("words, asks", [("WX-2, the 14-day read", True), ("WX-2 and WX-7", False)])
def test_stk_2024_a_request_that_waits_on_the_item_itself_does_not_hold_it(tmp_path, words, asks):
    """STK-1880's `Waits on: STK-2024, the 14-day read ...` waits on its own item, STK-2024, and ends once that closes
    (lifecycle.yml `waits.answers` `closed`): it holds nothing for STK-2024 (core.waits `mine`), whose ask the owner
    answered on 2026-11-15, or the item could not move until it moved. Naming another open issue too (WX-7), it
    holds."""
    pol = limited(tmp_path, todo=ADMITTED)
    led, board = SQLiteLedger(), Wakes([*held("WX-4"), *held("WX-7", 0.1), *held("WX-2", 0.2, parent="WX-4"),
                                        edit("WX-4", 0.8, first_line=LINE, metadata={"waiting_on": words})])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-2", 2, "todo", "backlog"))
    for n in (103, 204):
        a_pass(pol, led, board, n)
    assert timeouts.waits_above(led.get("board:WX-2"), pol, led, mins(204)) == (None if asks else "WX-4")
    assert [a[0] for a in asked(board)] == (["WX-2"] if asks else [])
    assert not dispatch.ready(led.get("board:WX-4"), None, pol, led, mins(204))     # dispatch's own reading keeps it


def test_an_issue_above_the_request_counts_only_as_dispatch_reads_it_so_an_umbrella_never_released_holds_nothing(
        tmp_path):
    """Dispatch reads `ready` on the request whose plan lists an item, and on no issue further up (core.dispatch), so
    the `stalled` rows read the same: WX-5, an umbrella above WX-4 that was never released and has an `after` on open
    work of its own (as STK-2622 above STK-3216 on the live ledger), holds nothing, and WX-2 is asked as usual."""
    pol = limited(tmp_path, todo=ADMITTED)
    led, board = SQLiteLedger(), Wakes([filed("WX-5", 0, "WX-5:f", LINE, metadata={"after": "WX-7"}),
                                        *held("WX-7", 0.05), *held("WX-4", 0.1, parent="WX-5"),
                                        *held("WX-2", 0.2, parent="WX-4")])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-2", 2, "todo", "backlog"))
    for n in (103, 204):
        a_pass(pol, led, board, n)
    assert timeouts.waits_above(led.get("board:WX-2"), pol, led, mins(204)) is None
    assert [a[0] for a in asked(board)] == ["WX-2"]


# --- P. a wake's answer is a wait the agent records (STK-5309) --------------------------------------------------------
def answered(tmp_path: Path, words: str):
    """WX-2, an item under WX-4, woken at 103 in `todo` (ADMITTED); at 105 the woken agent records what it waits on,
    `words`, as its `note`'s `waits_on` writes it (the waits_on mark). WX-7 is an open issue."""
    pol = limited(tmp_path, todo=ADMITTED)
    led, board = SQLiteLedger(), Wakes([*held("WX-4"), *held("WX-7", 0.1), *held("WX-2", 0.2, parent="WX-4")])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-2", 2, "todo", "backlog"))
    a_pass(pol, led, board, 103)
    assert [w[0] for w in board.woken] == ["WX-2"]
    board.said(edit("WX-2", 105, first_line=LINE, metadata={"waiting_on": words}))
    return pol, led, board


def stalls(board: Wakes) -> list[tuple[str, list[str]]]:
    """The `stalled` asks: (issue, whom), other asks left out."""
    return [(a[0], a[2]) for a in asked(board) if a[1].startswith("ASK (decide)")]


def limit_woke(board: Wakes, ref: str = "WX-2") -> int:
    """How many times a time limit woke the Conductor on `ref`, a heal's wake left out."""
    return sum(1 for w in board.woken if w[0] == ref and w[2].startswith(f"{ref} has been `"))


@pytest.mark.parametrize("words, held_, ends", [
    ("WX-7's merge, then the copy", "it waits on WX-7's merge, then the copy", 410),
    ("2026-11-17: the 2026-11-17 ledger export", "it waits until 2026-11-17", 900),
    ("2026-11-16T15:50Z: the Scout's wakeup", "it waits until 2026-11-16T15:50Z", 410)])
def test_stk_5309_a_wait_the_woken_agent_records_asks_nobody_while_it_stands_and_its_end_wakes_the_limit_again(
        tmp_path, words, held_, ends):
    """19 of the 20 `stalled` asks of 2026-11-25 to 12-08 came after the Conductor had answered the wake in a comment
    with what the work waits on, which recorded nothing, so the owner was asked `continue`, `park` or `cancel` anyway
    (STK-5243). The answer is a wait it records now: on an open issue or a day to come it holds WX-2's state
    (`waits_elsewhere`), so `wake_spent` never holds and nobody is asked. Once it ends (WX-7 closes at 410, or
    2026-11-17 comes at minute 900, or 15:50Z the same day at 410), the limit counts again from the lift and wakes the
    Conductor again, and only a wake the work did not move after that asks a person. A time in UTC holds to the minute:
    STK-5452's wait on a 07:24Z wakeup could name only its day, which ended at midnight (STK-5555)."""
    pol, led, board = answered(tmp_path, words)
    for n in (106, 204, 300, 400):
        a_pass(pol, led, board, n)
    assert stalls(board) == [] and limit_woke(board) == 1
    assert said(led, "WX-2", timeouts.HELD) == [f"Its time limit in `todo` waits: {held_}."]
    assert timeouts.wait(led.get("board:WX-2"), pol, led, mins(400)) is None
    if words.startswith("WX-7"):
        board.said(move("WX-7", ends, "done", "backlog"))
    for n in (ends + 1, ends + 100):
        a_pass(pol, led, board, n)
    assert limit_woke(board) == 1 and stalls(board) == []                         # counted again from the lift
    a_pass(pol, led, board, ends + 102)
    assert limit_woke(board) == 2 and stalls(board) == []
    for n in (ends + 202, ends + 203):
        a_pass(pol, led, board, n)
    assert stalls(board) == [("WX-2", [ANN])]


def test_stk_5309_a_wait_that_names_a_person_asks_that_person_once_not_the_owner(tmp_path):
    """A wait on a person of people.yml is theirs to end: one that opens with them holds none of WX-2's limits
    (core.timeouts `named`), and the `stalled` ask goes to Bo when it would have gone to the owner, Ann: 100 minutes
    after the wake, once. The owner is asked only when the wait names her, or when nobody answered the wake."""
    pol, led, board = answered(tmp_path, "bo: the copy for the new page")
    for n in (106, 202):
        a_pass(pol, led, board, n)
    assert timeouts.named(led.get("board:WX-2"), pol, led, "2026-11-16") == [BO]
    assert stalls(board) == [] and said(led, "WX-2", timeouts.HELD) == []
    for n in (204, 300, 500):
        a_pass(pol, led, board, n)
    assert stalls(board) == [("WX-2", [BO])] and limit_woke(board) == 1
    assert said(led, "WX-2", pol.rule("timeout.request.todo"))[0].endswith(f"It is on {BO} (`team`).")


def test_stk_5309_a_person_named_after_the_waits_first_colon_is_its_context_and_it_holds(tmp_path):
    """STK-4541 waited on "Mandately's merge check: CI at 4c6c07f7 on mandately#594 (both looks answered ok by
    the owner)": the owner is its evidence, not whom it waits on, so the wait holds WX-2 and nobody is asked."""
    pol, led, board = answered(tmp_path, "the merge check: CI on wexby/app#4 (both looks answered ok by bo)")
    for n in (106, 204, 400):
        a_pass(pol, led, board, n)
    assert timeouts.named(led.get("board:WX-2"), pol, led, "2026-11-16") == []
    assert stalls(board) == [] and said(led, "WX-2", timeouts.HELD) != []


def test_stk_5309_an_item_whose_after_names_its_own_requests_code_is_not_asked_about_while_it_waits_for_it(tmp_path):
    """STK-4878's `after` named its own request STK-4782 with `after_kind: code`, and the Conductor answered the wake
    that it waits on STK-4782's change reaching main: dispatch would not give it out until then (core.dispatch
    `_after_met`), but core.waits `after_left` leaves the work's own lineage out, so nothing held `wake_spent` and the
    owner was asked (2026-12-04, as STK-4261 on 11-25). `waits_above` reads that `after` as dispatch does: WX-2 is not
    asked about while it stands, and is asked once it is taken off."""
    pol = limited(tmp_path, todo=ADMITTED)
    marks = {"after": "WX-4", "after_kind": "code"}
    led, board = SQLiteLedger(), Wakes([*held("WX-4"), *held("WX-2", 0.2, parent="WX-4", metadata=marks)])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-2", 2, "todo", "backlog"))
    for n in (103, 204, 300):
        a_pass(pol, led, board, n)
    assert limit_woke(board) == 1 and stalls(board) == []
    assert timeouts.waits_above(led.get("board:WX-2"), pol, led, mins(300)) == "WX-4"
    board.said(edit("WX-2", 310, first_line=LINE, metadata={}))
    a_pass(pol, led, board, 311)
    assert timeouts.waits_above(led.get("board:WX-2"), pol, led, mins(311)) is None
    assert stalls(board) == [("WX-2", [ANN])]


def test_a_stalled_table_of_its_last_row_asks_nobody_and_a_mistake_in_it_names_its_key(tmp_path):
    off = "stalled:\n  - {when: [], then: wait, why: \"nobody is asked\"}\n"
    pol, led, board = stalled_case(tmp_path, selection_yml=off)
    assert pol.stalled == ({"when": [], "then": "wait", "why": "nobody is asked"},) and pol.loop is not None
    for n in (63, 103, 184, 204, 400):
        a_pass(pol, led, board, n)
    assert [a[0] for a in asked(board)] == ["WX-1"]
    d = tmp_path / ".mandately-default"
    for text, says in (
            ("stalled:\n  - {when: [wake_spnt, item], then: ask, why: x}\n  - {when: [], then: wait, why: y}\n",
             "selection.yml: stalled[0].when: facts of stalled: wake_spent, item, request"),
            ("stalled:\n  - {when: [wake_spent], then: asks, why: x}\n  - {when: [], then: wait, why: y}\n",
             "selection.yml: stalled[0].then: one of ask, wait"),
            ("stalled:\n  - {when: [wake_spent], then: ask, why: x}\n",
             "selection.yml: Work a wake did not move: its last row names facts, so some work matches no row. Make the "
             "last row Otherwise, a row with no facts (`when: []`)")):
        (d / "selection.yml").write_text(text)
        with pytest.raises(policy.PolicyError) as e:
            policy.load(d)
        assert str(e.value) == says, str(e.value)


# --- P. an item that waits for its role's slot, and a hold's release (STK-3803) --------------------------------------
SLOTTED = ("{owner: team, unless: [paused, on_hold], limits: [{after_min: 100, when: [route is item%s], "
           "then: wake Planner, why: an item waits}]}")


def slotted(rules: Path, more: str = ", not waits_slot") -> policy.PolicySet:
    """test_plan_dispatch.py's rules, the Builder at capacity 1, with a limit on `todo` that wakes the Planner about an
    item at 100 minutes, as the operating team's `admitted` wakes its Conductor (.mandately/lifecycle.yml:26-29)."""
    f = rules / "lifecycle.yml"
    line = "    todo: {owner: team, category: unstarted}\n"
    assert line in f.read_text()
    f.write_text(f.read_text().replace(line, f"    todo: {SLOTTED % more}\n", 1))
    return policy.load(rules)


def limit_wakes(b: Board) -> list[str]:
    """The issues a time limit woke someone on, in order."""
    return [p.split("/")[3] for m, p, _, body in b.sent if m == "POST" and p.endswith("/comments")
            and "and has not moved (lifecycle.yml request.states.todo.limits.wake.100)" in body.get("content", "")]


def builders_two(pol, reg, b: Board, led: SQLiteLedger) -> None:
    """WX-31 and WX-32, both the Builder's under WX-7, filed in `todo` after the rules first ran: the next pass gives
    WX-31, whose run starts and moves it on; WX-32 waits for the Builder's one slot."""
    from test_plan_dispatch import ITEMS, planner_call
    pass_(pol, reg, b, led, first=True)
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": [ITEMS[0], ITEMS[2]]})["isError"]
    b.run("WX-7", "t-plan", "a-planner", done=True)
    pass_(pol, reg, b, led)
    assert assigned(b) == [("WX-31", "a-builder", None)]
    b.run("WX-31", "t-b1", "a-builder")
    b.move("WX-31", "in_progress", ("agent", "a-builder"))


@pytest.mark.parametrize("more, woken", [(", not waits_slot", []), ("", ["WX-32"])])
def test_stk_3803_an_item_that_waits_for_its_roles_slot_wakes_nobody_and_is_given_once_the_slot_frees(
        rules, reg, released, more, woken):
    """On 2026-11-17 at 02:49Z the 100-minute limit for items woke the Conductor on STK-3721 to STK-3735, each waiting
    only for a Lander slot (capacity 2). With `waits_slot` the role at capacity holds the wake; when the slot frees,
    the wakes come before dispatch in the pass, and the item dispatch gives in it is no stall either, nor while its
    run is due after (`run.starts.within_min`, 5 minutes here). Given and still not moved past that, it wakes."""
    pol, b, led = slotted(rules, more), released, SQLiteLedger()
    builders_two(pol, reg, b, led)
    b.tick(100)
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert limit_wakes(b) == woken                          # the Builder's one slot is WX-31's run
    if woken:
        return
    assert said(led, "WX-32", "state.entered") == []        # held: nothing recorded, a later pass reads it again
    b.run("WX-31", "t-b1", "a-builder", done=True)          # the slot frees
    pass_(pol, reg, b, led)
    assert assigned(b)[-1] == ("WX-32", "a-builder", None) and limit_wakes(b) == []
    pass_(pol, reg, b, led)                                 # given a pass ago: its run is due
    assert limit_wakes(b) == []
    b.tick(5)
    pass_(pol, reg, b, led)                                 # no run started on it: a stall
    assert limit_wakes(b) == ["WX-32"]


@pytest.mark.parametrize("more, woken", [(", not waits_slot", []), ("", ["WX-7"])])
def test_a_request_planned_onto_itself_is_timed_as_an_item_and_waits_for_its_roles_slot(rules, reg, released, more,
                                                                                         woken):
    """STK-3460 review (b): planned onto itself, the request's own build is an item's (the control plane's own_work,
    cp/closing.py:144-155): the item limit reads it, and while it only waits for the Builder's one slot `waits_slot`
    holds that wake, as for any item (STK-3803)."""
    from test_plan_dispatch import ITEMS, planner_call
    pol, b, led = slotted(rules, more), released, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    for status in ("backlog", "todo"):                      # into `todo` after the rules first ran: a new spell
        b.move("WX-7", status)
        pass_(pol, reg, b, led)
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": [ITEMS[0], {"key": "WX-7", "role": "Builder"}]})[
        "isError"]
    b.run("WX-7", "t-plan", "a-planner", done=True)
    pass_(pol, reg, b, led)
    assert assigned(b) == [("WX-31", "a-builder", None)]         # its item takes the Builder's one slot first
    b.run("WX-31", "t-b1", "a-builder")
    b.move("WX-31", "in_progress", ("agent", "a-builder"))
    b.tick(100)
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert limit_wakes(b) == woken                              # WX-7's own build waits for the slot


def test_stk_3803_a_free_slot_with_no_dispatch_still_wakes(rules, reg):
    """The Builder's slot is free from minute 10, and the board turns away every assignment of WX-32: an item a free
    slot does not reach is a stall, so the limit wakes about it once the slot has been free past
    `run.starts.within_min`. The same item while the Builder is at capacity waits (the test above)."""
    import json

    class Refuses(Board):
        def __call__(self, method, url, headers, body):
            if method == "PUT" and "/WX-32" in url and "assignee_id" in json.loads(body):
                return 422, {}, b'{"message": "not now"}'
            return super().__call__(method, url, headers, body)

    pol, b, led = slotted(rules), Refuses(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    builders_two(pol, reg, b, led)
    b.run("WX-31", "t-b1", "a-builder", done=True)
    b.move("WX-31", "done", ("agent", "a-builder"))
    pass_(pol, reg, b, led)
    assert led.get("board:WX-31").closed is not None and led.get("board:WX-32").data.get("dispatched") is None
    b.tick(100)
    pass_(pol, reg, b, led)
    assert limit_wakes(b) == ["WX-32"]
    assert [a for a in assigned(b) if a[0] == "WX-32"] == []


@pytest.mark.parametrize("how", ["a hold above it", "out and back"])
@pytest.mark.parametrize("counts, wakes", [("", 2), (", counts: work", 1)])
def test_stk_3803_a_limit_that_counts_over_the_work_wakes_once_across_a_hold_and_its_release(tmp_path, how, counts,
                                                                                              wakes):
    """After STK-3667's hold was released at 08:00Z on 2026-11-17, the 100-minute limit woke the Conductor again on
    the items it had woken on before the hold: the release began a new spell (a hold above the item), and the hold's
    stop had moved the items to backlog and its restore back (out and back). `counts: work` counts its `max` over the
    work's whole time in the state, so neither wakes it again; without it, as before, each spell acts anew. Neither
    asks the owner about the old wake after the release: `mand health` names the item instead."""
    pol, led, board = stalled_case(tmp_path, todo=ADMITTED.replace("routes: [item]}", f"routes: [item]{counts}}}"))
    assert [r.counts for r in pol.reactions if r.key.endswith("wake.100")] == ["work" if counts else "spell"]
    for n in (63, 103):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken] == ["WX-1", "WX-2"]
    if how == "a hold above it":
        board.said(ev("issue.comment", 110, "WX-4", "h1", Actor(ANN, "Ann"), text="hold"))
        a_pass(pol, led, board, 111)
        board.said(ev("issue.comment", 150, "WX-4", "r1", Actor(ANN, "Ann"), text="release"))
    else:
        board.said(move("WX-2", 110, "backlog", "todo", Actor(ANN, "Ann")))
        a_pass(pol, led, board, 111)
        board.said(move("WX-2", 150, "todo", "backlog", Actor(ANN, "Ann")))
    for n in (151, 252, 253, 360, 600):
        a_pass(pol, led, board, n)
    assert [w[0] for w in board.woken].count("WX-2") == wakes
    if counts:
        assert [a[0] for a in asked(board)] == ["WX-1"]     # the owner, about WX-1's own wait alone
        late = next(f.data["waits"] for f in health.check(pol, led, mins(601), mins(580)) if f.kind == "late")
        assert "board:WX-2" in [x["row"] for x in late]


# --- Q. an item whose request waits for its admission, and a request in its quiet time (STK-5012, K5 and K27) --------
def admission_skips(rules: Path) -> tuple[policy.PolicySet, list]:
    """The rules whose admission skips every request it would admit ("A8: nothing to admit"), as an A8 skip that may
    be a defect does (STK-4687): a row before A8's own."""
    import yaml
    f = rules / "selection.yml"
    sel = yaml.safe_load(f.read_text())
    at = next(i for i, r in enumerate(sel["admission"]) if "candidate" in r["when"])
    sel["admission"].insert(at, {"when": ["awaits_admission"], "then": "skip", "why": "A8: nothing to admit"})
    f.write_text(yaml.safe_dump(sel, sort_keys=False))
    from mandately.core import roles
    return policy.load(rules), roles.load(rules)


@pytest.mark.parametrize("more, wip, skip, woken", [
    (", not waits_slot, not waits_admission", 0, False, []),
    (", not waits_slot", 0, False, ["WX-31"]),
    (", not waits_slot, not waits_admission", 1, True, ["WX-31"])],
    ids=["a full WIP holds the wake", "as it was", "an A8 skip still wakes"])
def test_stk_4342_an_item_whose_request_waits_for_a_wip_slot_wakes_nobody(rules, released, more, wip, skip, woken):
    """STK-4342 to STK-4385 (2026-11-28 and 11-29), STK-4746 to STK-4814 (12-03), STK-4829 and STK-4830 (12-04): the
    100-minute item limit woke the Conductor about items whose request waited for a WIP slot (A14). `waits_slot` reads
    an item whose request may start, so it held nothing; `waits_admission` holds while the request holds no slot and
    its admission blocked it, held it, or it is not released. An A8 skip is left to wake: it can be a defect (K32)."""
    from test_plan_dispatch import ITEMS, planner_call, selecting, slot_moves
    slotted(rules, more)
    pol, reg = selecting(rules, {"wip": wip})
    if skip:
        pol, reg = admission_skips(rules)
    b, led = released, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})["isError"]
    b.run("WX-7", "t-plan", "a-planner", done=True)
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == (["skip"] if skip else ["block"]) and assigned(b) == []
    from fake_http import T0
    x = reactions.reading(pol, led, T0 + timedelta(minutes=b.clock))
    held = reactions.standing(led.get("board:WX-31"), ("waits_admission",), x)
    assert held == (None if skip else "it waits for its admission: A14: every WIP slot is held (selection.yml `admit`)")
    b.tick(100)
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert limit_wakes(b) == woken


QUIET = ("{owner: team, unless: [paused, on_hold, items_open%s], limits: [{after_min: 60, when: [route is request], "
         "then: wake Planner, why: a request waits}]}")


@pytest.mark.parametrize("more, woken", [(", quiet_time", []), ("", ["WX-7"])], ids=["quiet_time", "as it was"])
def test_stk_4392_a_request_whose_items_all_closed_wakes_nobody_in_its_quiet_time(rules, reg, released, more, woken):
    """STK-4160 and STK-4392: every item closed, the request in `admitted` woke the Conductor at 60 minutes while it
    only waited out its 120 minutes before it closed (lifecycle.yml `landing.quiet_min`). `quiet_time` holds while its
    close waits for that alone; once the quiet time ends, or something else holds its close too, it holds nothing."""
    from test_plan_dispatch import ITEMS, planner_call
    f = rules / "lifecycle.yml"
    line = "    todo: {owner: team, category: unstarted}\n"
    f.write_text(f.read_text().replace(line, f"    todo: {QUIET % more}\n", 1))
    pol, b, led = policy.load(rules), released, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    for status in ("backlog", "todo"):                      # into `todo` after the rules first ran: a new spell
        b.move("WX-7", status)
        pass_(pol, reg, b, led)
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})["isError"]
    b.run("WX-7", "t-plan", "a-planner", done=True)
    pass_(pol, reg, b, led)
    b.move("WX-31", "done")                                 # its one item closes: its quiet time starts
    pass_(pol, reg, b, led)
    closed = led.get("board:WX-31").closed
    assert closed is not None and led.get("board:WX-7").closed is None
    b.tick(70)                                              # past the request's 60 minutes, inside its 120
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert [w for w in limit_wakes_on(b, 60)] == woken
    req, x = led.get("board:WX-7"), reactions.reading(pol, led, closed + timedelta(minutes=70))
    assert reactions.standing(req, ("quiet_time",), x).startswith("its close waits only for its quiet time: WX-31 closed")
    assert reactions.standing(req, ("quiet_time",), reactions.reading(pol, led, closed + timedelta(minutes=121))) is None
    led.put(Row(id="board:WX-7/asks/e1", kind="ask", state="open", opened=closed, updated=closed, owner="decide",
                refs=["board:WX-7"], data={"needs": "decide", "waiting_since": closed.isoformat()}))
    assert reactions.standing(req, ("quiet_time",), reactions.reading(pol, led, closed + timedelta(minutes=70))) is None


def limit_wakes_on(b: Board, minutes: int) -> list[str]:
    return [p.split("/")[3] for m, p, _, body in b.sent if m == "POST" and p.endswith("/comments")
            and f"(lifecycle.yml request.states.todo.limits.wake.{minutes})" in body.get("content", "")]
