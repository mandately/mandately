"""A time limit waits while the work waits on something else its issue names (an `after` on open work, a `waits_on` or
`parked` mark, a `Waits on:` or `Parked:` first line, a start date to come): it waits on that, not on its state's
owner, so nobody is asked about its time in the state. Its
open timeout ask closes as moved on the first pass that finds the wait, and once the wait lifts the limit counts from
then, a new wait with its own rounds. Against a board in memory: no test touches the network."""
from __future__ import annotations

from datetime import timedelta

from conftest import aged, no_filing
from mandately.core import health, timeouts
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from test_timeouts import AGENT, ANN, REV, Board, ev, mins, pol, run, timeout_asks  # noqa: F401  pol: the fixture

WAITS = {"waiting_on": "closed WX-9: the export read"}


def in_review(**data) -> list[Event]:
    """WX-7 (class D): filed with `data` (its metadata), moved to review at minute 10; the limit there is 1 hour."""
    return [ev("issue.created", 0, "g1", status="todo", impact="D", title="Fix the export", **data),
            ev("issue.status", 10, "g2", who=AGENT, **{"from": "todo", "to": "in_review"})]


def marked(n: float, eid: str, metadata: dict) -> Event:
    """A later board event on WX-7 that carries its metadata as the board holds it now."""
    return ev("issue.edited", n, eid, who=Actor(ANN, "Ann"), action="metadata_updated", metadata=metadata)


def records(led, rule: str) -> list:
    return [t for t in led.transitions("board:WX-7") if t.rule == rule]


def test_work_that_waits_on_another_issue_is_never_late(pol):
    led = SQLiteLedger()
    board = Board(in_review(metadata=WAITS))
    run(pol, led, board, 30, first=True)
    run(pol, led, board, 200)                             # past the hour, waiting on WX-9 all along
    assert board.posted == [] and timeout_asks(led) == []
    assert timeouts.late(pol, led, mins(200)) == []
    assert health._late(pol, led, mins(200)) is None      # `mand health` names nothing late
    held = records(led, timeouts.HELD)
    assert len(held) == 1 and held[0].reason == ("Its time limit in `in_review` waits: it waits on closed WX-9: the "
                                                 "export read.")
    run(pol, led, board, 260)
    assert len(records(led, timeouts.HELD)) == 1          # recorded once


def test_an_open_ask_closes_as_moved_once_the_work_waits_on_something_else(pol):
    """The ask posted while the work waited on its reviewer closes on the first pass that finds the work waiting on
    WX-9, as moved, naming that wait; nobody is asked again while it waits."""
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    led = SQLiteLedger()
    board = Board(in_review())
    run(pol, led, board, 30, first=True)
    run(pol, led, board, 80)                              # 70 minutes in review: asked
    [ask] = timeout_asks(led)
    assert ask.state == "open" and len(board.posted) == 1
    board.held.append(marked(90, "m1", WAITS))
    run(pol, led, board, 95)
    ask = led.get(ask.id)
    assert ask.state == "moved" and ask.closed is not None
    [why] = [t.reason for t in led.transitions(ask.id) if t.rule == "ask.moved"]
    assert why == ("Its time limit in `in_review` waits: it waits on closed WX-9: the export read. Nobody needs asking "
                   "about it meanwhile.")
    run(pol, led, board, 300)
    assert len(board.posted) == 1 and [a.state for a in timeout_asks(led)] == ["moved"]


def test_once_the_wait_lifts_the_limit_counts_from_then_as_a_new_wait(pol):
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    led = SQLiteLedger()
    board = Board(in_review(metadata=WAITS))
    run(pol, led, board, 30, first=True)
    board.held.append(marked(300, "m1", {}))               # WX-9's wait is over at minute 300
    run(pol, led, board, 305)
    assert board.posted == [] and len(records(led, timeouts.LIFTED)) == 1
    run(pol, led, board, 340)                              # 35 minutes since the lift: not late
    assert board.posted == [] and timeouts.late(pol, led, mins(340)) == []
    run(pol, led, board, 370)                              # 65 minutes since the lift: one ask
    [ask] = timeout_asks(led)
    assert ask.state == "open" and len(board.posted) == 1
    [w] = timeouts.late(pol, led, mins(370))
    assert w.since == mins(305) and w.event.endswith("#lifted.1")
    run(pol, led, board, 400)
    assert len(board.posted) == 1                           # once for the new wait


def test_a_second_wait_after_a_lift_is_held_and_lifted_again(pol):
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    led = SQLiteLedger()
    board = Board(in_review(metadata=WAITS))
    run(pol, led, board, 30, first=True)
    board.held.append(marked(100, "m1", {}))
    run(pol, led, board, 105)
    board.held.append(marked(120, "m2", {"parked": "until the export lands"}))
    run(pol, led, board, 125)
    board.held.append(marked(400, "m3", {}))
    run(pol, led, board, 405)
    assert [t.event.rsplit("#", 1)[1] for t in led.transitions("board:WX-7")
            if t.rule in (timeouts.HELD, timeouts.LIFTED)] == ["held.1", "lifted.1", "held.2", "lifted.2"]
    [w] = [timeouts.wait(led.get("board:WX-7"), pol, led)]
    assert w.since == mins(405) and board.posted == []


def test_stk_3335_a_hold_and_a_lift_name_the_entry_in_their_data_and_an_old_ledger_reads_them_alike(pol, tmp_path):
    """`timeout.held` and `timeout.lifted` carry the entering event in their data (`entered`): the spell is read from
    it with their ids changed, and a ledger recorded before schema 4 gets it from their ids."""
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    led = SQLiteLedger()
    board = Board(in_review(metadata=WAITS))
    run(pol, led, board, 30, first=True)
    board.held.append(marked(100, "m1", {}))
    run(pol, led, board, 105)
    board.held.append(marked(120, "m2", {"parked": "until the export lands"}))
    run(pol, led, board, 125)
    marks = [t for t in led.transitions("board:WX-7") if t.rule in (timeouts.HELD, timeouts.LIFTED)]
    assert [t.data for t in marks] == [{"entered": "g2"}] * 3
    row = led.get("board:WX-7")
    _, since, holding, n = timeouts.spell(row, timeouts.entering(row, led), led)
    assert (since, holding.event, n) == (mins(105), "g2#held.2", 2) and timeouts.wait(row, pol, led) is None
    old = aged(led, tmp_path / "old.db")
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule IN (?, ?)", (timeouts.HELD, timeouts.LIFTED))
    led.db.commit()
    for lg in (led, old):
        got = timeouts.spell(row, timeouts.entering(row, lg), lg)
        assert (got[1], got[2].reason, got[3]) == (since, holding.reason, n) and timeouts.wait(row, pol, lg) is None
    board.held.append(marked(400, "m3", {}))
    run(pol, old, board, 405)
    assert timeouts.wait(old.get("board:WX-7"), pol, old).since == mins(405)


def test_an_after_on_open_work_a_park_and_a_start_date_hold_the_limit(pol):
    led = SQLiteLedger()
    board = Board([ev("issue.created", -5, "x1", ref="WX-9", status="todo", impact="D", title="The export read")]
                  + in_review(metadata={"after": "WX-9"}))
    run(pol, led, board, 200, first=True)
    assert board.posted == [] and len(records(led, timeouts.HELD)) == 1
    board.held.append(ev("issue.status", 210, "x2", ref="WX-9", who=AGENT, **{"from": "todo", "to": "done"}))
    run(pol, led, board, 215)                               # WX-9 closed: the `after` holds nothing
    assert len(records(led, timeouts.LIFTED)) == 1
    for data in ({"metadata": {"parked": "the partner's go"}}, {"start_date": "2026-11-30"}):
        led2, board2 = SQLiteLedger(), Board(in_review(**data))
        run(pol, led2, board2, 200, first=True)
        assert board2.posted == [] and timeout_asks(led2) == [], data


def test_stk_3237_a_wait_on_an_issue_that_closed_lifts_on_the_next_pass_as_the_waits_rows_read_it(pol):
    """STK-3237 (`Waits on: STK-3236 (the rulebook and test file in git)`) got `timeout.held` "it waits on STK-3236" at
    06:35:16Z on 2026-11-17, while STK-3236 had closed on 11-13, and no lift ever came. lifecycle.yml's `waits.holds`
    rows answer a person's wait that names only issues once they all closed (`named_closed`, mandately 3a8c454c and
    97b0e478), and dispatch, the admission and the slots read them (core.waits); the time limits' `waits_elsewhere`
    read the marks themselves (core.checks `wait_of`), which no row answers, so it held on. It reads the rows now: the
    held limit lifts on the next pass, and counts from there. New in Mandately (the control plane read such a line as no
    wait at all, tools/request_state.py:494)."""
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    led = SQLiteLedger()
    board = Board([ev("issue.created", -5, "x1", ref="WX-9", status="todo", impact="D", title="The export read")]
                  + in_review(metadata=WAITS))
    run(pol, led, board, 30, first=True)
    assert [t.reason for t in records(led, timeouts.HELD)] == [
        "Its time limit in `in_review` waits: it waits on closed WX-9: the export read."]
    board.held.append(ev("issue.status", 40, "x2", ref="WX-9", who=AGENT, **{"from": "todo", "to": "done"}))
    run(pol, led, board, 45)
    assert len(records(led, timeouts.LIFTED)) == 1 and board.posted == []
    run(pol, led, board, 106)                               # an hour after the lift: asked once
    assert len(board.posted) == 1 and timeouts.late(pol, led, mins(106))[0].since == mins(45)


def test_the_watch_week_records_nothing_and_health_still_leaves_the_waiting_work_out(pol):
    led = SQLiteLedger()
    board = Board(in_review(metadata=WAITS), writes=False)
    run(pol, led, board, 200, first=True)
    assert records(led, timeouts.HELD) == [] and timeouts.late(pol, led, mins(200)) == []


def test_work_that_waits_only_on_its_reviewer_is_late_as_before(pol):
    led = SQLiteLedger()
    board = Board(in_review(metadata={"waiting_on": ""}))
    run(pol, led, board, 30, first=True)
    run(pol, led, board, 80)
    assert len(board.posted) == 1 and records(led, timeouts.HELD) == []
    assert board.posted[0][2] == [ANN]                     # the state's owner's role, as before: one of it
    assert timeouts.late(pol, led, mins(80))[0].since == mins(10)
    assert timeouts.late(pol, led, mins(80))[0].event == "g2"
    assert timedelta(minutes=70) == mins(80) - timeouts.late(pol, led, mins(80))[0].since
