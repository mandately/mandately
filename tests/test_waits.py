"""Waits hold work (STK-3457): work that waits does not move, and a wait that ends lets it move, as the control plane
did. One reading of a wait (core.waits) behind dispatch's plan handoff and its items, the admission, the release by
delegation, the box minter and the merge check, from lifecycle.yml's `waits:` row.

Each case is the live one, shaped as the ledger holds it: STK-3294 to STK-3297, each `after` the one before and given
to plan while it was open (G2); STK-3237 and STK-3238, `Waits on: STK-3236` after STK-3236 closed, one released by a
person (G1); STK-3216, a `Waits on:` written after the release (it holds); the box of a change whose issue's `after` is
open (N2); a park, a person's wait or a day to come above the work (G6); a parked, cancelled or `land_after` issue's
change (gate-land G5). Through `watch.run_once` on test_intake.py's board in memory, with the operating team's pack
(its `waits:` is the default pack's) or the default pack."""
from __future__ import annotations

import dataclasses
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import OWN, no_filing
from mandately.core import (asks, checks, control, dispatch, gate, health, old_rules, open_changes, policy, roles,
                            selection, wait_kinds, watch)
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_afterlift import CONDUCTOR, Wakes
from test_intake import ANN, BO, C_BLOCK, PACKS, T0, Board, ev, filed, mins, run
from test_intake import rules as intake_rules

D_LINE = "Ready to release (impact D)"


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return intake_rules(tmp_path, OWN)


def release(ref: str, n: float, who: Actor = Actor(BO, "Bo")) -> Event:
    return ev("issue.comment", n, ref, f"{ref}:release@{n}", who, text="release")


def close(ref: str, n: float, to: str = "done") -> Event:
    return ev("issue.status", n, ref, f"{ref}:{to}@{n}", **{"from": "todo", "to": to})


def edit(ref: str, n: float, **data) -> Event:
    return ev("issue.edited", n, ref, f"{ref}:edit@{n}", **data)


def ledger_of(pol, events: list[Event], n: float) -> SQLiteLedger:
    led = SQLiteLedger()
    run(pol, led, Board(events), n, first=True)
    return led


class _Waits:
    """core.waits, read when a test calls it."""

    def __getattr__(self, name):
        from mandately.core import waits as module
        return getattr(module, name)


waits = _Waits()


def row(led, ref: str):
    return led.get(f"board:{ref}")


def ready(pol, led, ref: str, n: float) -> bool:
    r = row(led, ref)
    return dispatch.ready(r, r.data.get("parent"), pol, led, mins(n))


def unplanned(pol, led, ref: str, n: float) -> bool:
    return dispatch.unplanned(row(led, ref), pol, led, None, mins(n))


# --- G2: an open `after` holds the plan handoff, the admission and the items ----------------------------------------
def test_stk_3294_to_3297_a_request_whose_after_is_open_is_not_given_to_plan(pol):
    """STK-3294 to STK-3297, each `after` the one before, were released together at 21:15:45Z on 2026-11-12 and each
    given to the Conductor to plan while the one before was open (cp/lineage.py:735 `after_holds`, cp/intake.py:657
    `dependencies`: an `after` flag holds a request from admission and dispatch)."""
    events = [filed("WX-1", 0, "f1", D_LINE)]
    for n, (ref, after) in enumerate((("WX-2", "WX-1"), ("WX-3", "WX-2"), ("WX-4", "WX-3")), 1):
        events.append(filed(ref, n * 0.1, f"f{ref}", D_LINE, metadata={"after": after}))
    events += [release(k, 1 + i * 0.1) for i, k in enumerate(("WX-1", "WX-2", "WX-3", "WX-4"))]
    led = ledger_of(pol, events, 2)
    assert [unplanned(pol, led, k, 2) for k in ("WX-1", "WX-2", "WX-3", "WX-4")] == [True, False, False, False]
    assert waits.held(row(led, "WX-2"), pol, led, mins(2).date().isoformat()) == "after WX-1"
    board = Board([*events, close("WX-1", 3)])
    run(pol, led, board, 4)
    assert [unplanned(pol, led, k, 4) for k in ("WX-2", "WX-3", "WX-4")] == [True, False, False]


def test_stk_3303_a_request_after_one_filed_later_waits_for_it_and_an_after_naming_only_its_parent_holds_nothing(pol):
    """STK-3303 was planned at 22:26Z on 2026-11-12 while its `after` STK-3305 was open (closed 11:21Z next day). An
    `after` that names only the issue above the work never closes while the work is open: it is dropped, never waited
    on (cp/lineage.py:726 `after_issues`, cp/afterlift.py "dropped"; H18: Mandately's admission held it for ever)."""
    events = [filed("WX-1", 0, "f1", D_LINE, metadata={"after": "WX-2"}), filed("WX-2", 0.1, "f2", D_LINE),
              filed("WX-3", 0.2, "f3", D_LINE, metadata={"after": "WX-9"}),        # a key the ledger does not hold
              filed("WX-5", 0.3, "f5", D_LINE),
              filed("WX-6", 0.4, "f6", D_LINE, parent="WX-5", metadata={"after": "WX-5"}),
              *(release(k, 1 + i * 0.1) for i, k in enumerate(("WX-1", "WX-2", "WX-3", "WX-5")))]
    led = ledger_of(pol, events, 2)
    assert not unplanned(pol, led, "WX-1", 2) and unplanned(pol, led, "WX-3", 2)
    assert waits.held(row(led, "WX-6"), pol, led, "2026-11-16") is None
    assert selection.row_wait("WX-6", mins(2), pol, led) is None


# --- G6: a park, a person's wait or a day to come, on the work or above it -------------------------------------------
@pytest.mark.parametrize("marks, why", [
    ({"metadata": {"parked": "the design comes first"}}, "parked: the design comes first"),
    ({"metadata": {"waiting_on": "answered WX-9: Ann's read"}}, "waits on answered WX-9: Ann's read"),
    ({"metadata": {"waiting_on": "2026-11-20, the store's review"}}, "waits until 2026-11-20"),
    ({"start_date": "2026-11-20"}, "starts on 2026-11-20"),
], ids=["parked mark", "waits_on mark", "dated mark", "start date"])
def test_an_item_its_parent_carried_is_held_by_its_own_park_wait_or_day(pol, marks, why):
    """A park or a person's wait holds work its parent's release carried (cp/intake.py:440 `board_park_line` reads
    metadata `parked` and `waiting_on` first, :463 `carried`); a day to come holds any work (:680 `start_date`, :398
    `waits_on_day`). Since STK-3280 the marks alone say it, never the first line (test_intake.py)."""
    item = filed("WX-2", 0.1, "f2", D_LINE, parent="WX-1", **{"first_line": D_LINE, **marks})
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE), item, release("WX-1", 1)], 2)
    assert dispatch.ready(row(led, "WX-1"), None, pol, led, mins(2))
    assert not ready(pol, led, "WX-2", 2)
    assert waits.held(row(led, "WX-2"), pol, led, "2026-11-16") == why


def test_stk_5555_a_wait_on_a_time_in_utc_holds_until_that_minute_where_the_reader_has_the_clock(pol):
    """A `waits_on` mark that opens with a time in UTC holds the work until that minute for a reader with the clock
    (core.checks `instant`: dispatch, the slots, the time limits), and until its day for one with the day alone, as a
    day did. T0 is 09:00Z on 2026-11-16, so 15:50Z is minute 410. It is a wait on a time (`ref`), no person's wait:
    STK-5452's wait on a 07:24Z wakeup could name only its day, so it ended at midnight (STK-5555)."""
    item = filed("WX-2", 0.1, "f2", D_LINE, parent="WX-1",
                 **{"first_line": D_LINE, "metadata": {"waiting_on": "2026-11-16T15:50Z: the Scout's wakeup"}})
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE), item, release("WX-1", 1)], 2)
    wx2 = row(led, "WX-2")
    assert waits.held(wx2, pol, led, checks.instant(mins(409))) == "waits until 2026-11-16T15:50Z"
    assert waits.held(wx2, pol, led, checks.instant(mins(410))) is None
    assert waits.held(wx2, pol, led, "2026-11-16") is None and waits.held(wx2, pol, led, "2026-11-15") is not None
    assert waits.ref(wx2, pol).kind == "day"
    assert not dispatch.ready(wx2, "board:WX-1", pol, led, mins(409))
    assert dispatch.ready(wx2, "board:WX-1", pol, led, mins(410))
    assert selection.row_wait("WX-2", mins(409), pol, led) == "waits until 2026-11-16T15:50Z"
    assert selection.row_wait("WX-2", mins(411), pol, led) is None
    assert checks.times_in("at 2026-11-16 15:50 UTC, not 2026-11-16T25:00Z nor 15:50") == ["2026-11-16T15:50Z"]
    assert checks.opens_at("2026-11-16T15:50:30+00:00: x") == "2026-11-16T15:50Z" and checks.opens_at("15:50Z") == ""
    assert checks.DAY.findall("2026-11-16T15:50Z, 2026-11-17") == ["2026-11-17"]     # a day alone, as before


def test_stk_5555_every_reader_with_the_clock_holds_work_under_a_wait_on_a_time_until_that_minute_as_dispatch_does(pol):
    """One reading of a wait on a time: the slots (`lineage_wait`, its wait above read as `row_wait` reads its own),
    what kind of wait it is (core.wait_kinds `kind_of`) and health's `machine_held` (`_named_wait`) hold WX-2 under
    WX-1's wait on 15:50Z at minute 409, as `dispatch.ready` does, and let it go after. Each read the day alone before,
    so at 409 the wait read as over for them while dispatch and the time limits held the work: `machine_held` named work
    the time limit held (STK-5555 review)."""
    wait = {"first_line": D_LINE, "metadata": {"waiting_on": "2026-11-16T15:50Z: the Scout's wakeup"}}
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE, **wait), filed("WX-2", 0.1, "f2", D_LINE, parent="WX-1"),
                          release("WX-1", 1)], 2)
    wx2 = row(led, "WX-2")
    wx2.state, wx2.data["assignee"], wx2.data["assignee_type"] = "building", "agent-claude", "agent"
    led.put(wx2)
    led.record(Transition("board:WX-2", mins(409) - timedelta(hours=9), "building", "agent-claude", "agent",
                          from_state="admitted", event="e-built"))

    def machine_held(n: int) -> list[str]:
        f = next((f for f in health.check(pol, led, mins(n), mins(n) - health.WINDOW) if f.kind == "machine_held"), None)
        return [i["row"] for i in f.data["items"]] if f is not None else []
    assert not dispatch.ready(row(led, "WX-2"), "board:WX-1", pol, led, mins(409))
    assert selection.lineage_wait("WX-2", mins(409), pol, led) == "WX-1 above it waits until 2026-11-16T15:50Z"
    assert wait_kinds.kind_of("WX-2", mins(409), pol, led) == wait_kinds.kind_of("WX-1", mins(409), pol, led) == "date"
    assert machine_held(409) == []
    assert dispatch.ready(row(led, "WX-2"), "board:WX-1", pol, led, mins(411))
    assert selection.lineage_wait("WX-2", mins(411), pol, led) is None
    assert wait_kinds.kind_of("WX-2", mins(411), pol, led) != "date"
    assert machine_held(411) == ["board:WX-2"]


@pytest.mark.parametrize("marks", [{"metadata": {"parked": "the design comes first"}},
                                   {"metadata": {"waiting_on": "answered WX-9: Ann's read of the copy"}},
                                   {"start_date": "2026-11-20"}], ids=["park", "person", "day"])
def test_a_park_a_persons_wait_or_a_day_to_come_on_open_work_above_holds_the_work_under_it(pol, marks):
    """An ancestor's park holds its family (cp/lineage.py:232 `inherited`); a closed ancestor holds nothing (STK-3449).
    WX-2 is carried by WX-1's release, and WX-3 by WX-2's: WX-2's own wait holds WX-3 too."""
    events = [filed("WX-1", 0, "f1", D_LINE),
              filed("WX-2", 0.1, "f2", D_LINE, parent="WX-1", **{"first_line": D_LINE, **marks}),
              filed("WX-3", 0.2, "f3", D_LINE, parent="WX-2"), release("WX-1", 1)]
    led = ledger_of(pol, events, 2)
    assert not ready(pol, led, "WX-3", 2)
    assert waits.held(row(led, "WX-3"), pol, led, "2026-11-16").startswith("WX-2 above it ")
    run(pol, led, Board([*events, close("WX-2", 3)]), 4)
    assert waits.held(row(led, "WX-3"), pol, led, "2026-11-16") is None


def test_a_day_gone_by_holds_nothing(pol):
    """`Waits on: <a day>` held dispatch for ever once the day had passed: the route keeps `wait: date`, and `ready`
    needed no wait at all. A day gone by holds nothing (cp/intake.py:680 `start_date`: a park until that day)."""
    events = [filed("WX-1", 0, "f1", D_LINE, impact="D", metadata={"waiting_on": "2026-11-17, the store's review"}),
              release("WX-1", 1)]
    led = ledger_of(pol, events, 2)
    assert not unplanned(pol, led, "WX-1", 2)
    assert unplanned(pol, led, "WX-1", 60 * 24 + 1)          # 17 November, 09:01Z


# --- a dated wait, read every pass; a start date the ledger never held, read once from the board -------------------
DAY = "2026-11-18"
EVE, DAWN = 60 * 39 - 1, 60 * 39                            # 17 November, 23:59Z, and 18 November, 00:00Z


def test_a_start_date_holds_a_request_and_its_item_until_its_day_and_the_day_lifts_both_with_no_event(pol):
    """cp/intake.py:680 `start_date` parked work until its day, and :657 `dependencies` read the waits of every open
    issue on every pass. Mandately reads the day from the row each time it asks (core.waits `_date`): where the row
    holds it, the day lifts the hold of the request's plan handoff and of its item with nothing new on the board."""
    events = [filed("WX-1", 0, "f1", D_LINE, start_date=DAY), filed("WX-2", 0.1, "f2", D_LINE, parent="WX-1",
                                                                    start_date=DAY), release("WX-1", 1)]
    led = ledger_of(pol, events, 2)
    assert (unplanned(pol, led, "WX-1", EVE), ready(pol, led, "WX-2", EVE)) == (False, False)
    assert (unplanned(pol, led, "WX-1", DAWN), ready(pol, led, "WX-2", DAWN)) == (True, True)


def test_a_dated_mark_holds_until_its_day_and_its_words_stay_for_the_checks(pol):
    """A `waits_on` mark that opens with a day holds the work until that day (core.waits), and core.checks `wait_of`
    (the checks, the reactions' `waits_elsewhere`, the Inbox and the cracks) keeps its words after the day came, so the
    checks ask about a wait whose day went by. A first line's `Waits on: <a day>` alone was a date route with no words,
    no wait once its day came; since STK-3280 the mark is the one reading."""
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE, impact="D",
                                metadata={"waiting_on": f"{DAY}, the store's review"})], 2)
    assert row(led, "WX-1").data["route"]["wait"] == "date"
    assert checks.wait_of(row(led, "WX-1"), pol, led, "2026-11-17").days == (DAY,)
    assert waits.held(row(led, "WX-1"), pol, led, "2026-11-17") == f"waits until {DAY}"
    assert waits.held(row(led, "WX-1"), pol, led, DAY) is None
    assert checks.wait_of(row(led, "WX-1"), pol, led, DAY).on == f"{DAY}, the store's review"


def test_the_route_reads_the_boards_start_date_as_it_reads_the_metadatas(pol):
    """The board's own start date (Multica's field, cp/intake.py:687 `i.get("start_date")`) is the same wait as a
    `start_date` in the metadata: intake's route read the metadata only, so the same day read `starts on` or
    `waits until` by where the board kept it."""
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE, start_date=DAY),
                          filed("WX-2", 0.1, "f2", D_LINE, metadata={"start_date": DAY})], 1)
    assert [(row(led, k).data["route"]["wait"], row(led, k).data["route"]["on"]) for k in ("WX-1", "WX-2")] == [
        ("date", DAY), ("date", DAY)]
    assert [waits.held(row(led, k), pol, led, "2026-11-16") for k in ("WX-1", "WX-2")] == [f"starts on {DAY}"] * 2


class Reads(Board):
    """test_intake.py's board that also reads one issue as it stands now (`issue`, adapters/base.py): one
    `issue.edited` from the board itself, carrying the issue's marks. `now` holds what it answers for each key (no key:
    no such issue); a key in `failing` fails its read."""

    def __init__(self, events, now: dict, failing=()) -> None:
        super().__init__(events)
        self.now, self.failing, self.reads = now, set(failing), []

    def issue(self, ref):
        self.reads.append(ref)
        if ref in self.failing:
            raise RuntimeError("503 from the board")
        if ref not in self.now:
            return None
        return Event("board", "issue.edited", mins(0.5), ref, Actor("board", "the board", "bot"),
                     {"action": "read", **self.now[ref]}, id=f"board:{ref}#read")


def test_open_work_whose_row_lacks_its_start_date_is_read_from_the_board_once_a_few_a_pass(pol, monkeypatch):
    """A row whose last event came before the board connection sent a start date holds no `start_date` key (21 of 128
    open request rows on 2026-11-14), so its day was read only at its next event. The control plane read every open
    issue's start date on every pass (cp/intake.py:657-699). Each pass reads such rows from the board, at most
    `READS`, each once: WX-2's board sends no start date, and WX-3 is no issue of its, so neither is read again."""
    monkeypatch.setattr(watch, "READS", 2)
    led = ledger_of(pol, [filed(k, n, f"f{k}", D_LINE) for n, k in ((0, "WX-1"), (0.1, "WX-2"), (0.2, "WX-3"))], 1)
    assert all("start_date" not in row(led, k).data for k in ("WX-1", "WX-2", "WX-3"))
    board = Reads([], {"WX-1": {"metadata": {}, "start_date": DAY}, "WX-2": {"metadata": {}}})
    for n in (2, 3, 4):
        run(pol, led, board, n)
    assert board.reads == ["WX-1", "WX-2", "WX-3"]
    assert row(led, "WX-1").data["start_date"] == DAY and "start_date" not in row(led, "WX-2").data
    assert waits.held(row(led, "WX-1"), pol, led, "2026-11-16") == f"starts on {DAY}"
    assert sorted(led.marks(watch.READ)) == [f"{watch.READ}{k}" for k in ("WX-1", "WX-2", "WX-3")]


def test_a_board_without_the_issue_changes_nothing_and_a_read_that_failed_is_named_and_tried_again(pol):
    """A board that has no such issue (`issue` None, as the shared fake answers) changes nothing: the row waits for
    its next event, read once. A read the board refused is named in the pass's `unfiled` and read again on the next
    pass, as the last deploys' read is (core.watch `_last_deploys`); the other rows are read meanwhile."""
    gone = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE), filed("WX-2", 0.1, "f2", D_LINE)], 1)
    res = run(pol, gone, Board([]), 2)
    assert res.unfiled == [] and sorted(gone.marks(watch.READ)) == [f"{watch.READ}WX-1", f"{watch.READ}WX-2"]
    assert "start_date" not in row(gone, "WX-1").data and "start_date" not in row(gone, "WX-2").data
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE), filed("WX-2", 0.1, "f2", D_LINE)], 1)
    board = Reads([], {"WX-1": {"metadata": {}, "start_date": DAY}, "WX-2": {"metadata": {}, "start_date": None}},
                  failing={"WX-1"})
    res = run(pol, led, board, 3)
    assert res.unfiled == ["WX-1's start date and metadata, which its row lacks: 503 from the board. Read again on "
                           "the next pass."]
    assert "start_date" not in row(led, "WX-1").data and row(led, "WX-2").data["start_date"] is None
    board.failing.clear()
    assert run(pol, led, board, 4).unfiled == [] and row(led, "WX-1").data["start_date"] == DAY
    run(pol, led, board, 5)
    assert board.reads == ["WX-1", "WX-2", "WX-1"]


def test_a_board_read_checks_no_consent_and_the_issues_next_event_does(pol):
    """A read of an issue as it stands is no filing and no new description: the control plane checked consent at
    filing and at release (cp/intake.py:1004-1062 `consent_route`, :1160-1172 a release refused), never on a re-read.
    On 2026-11-14 the read would have recorded `intake.incomplete` on 14 of the 21 rows and woken the Conductor on
    each unreleased one; such an issue gets its check at its next real event, as before."""
    led = ledger_of(pol, [filed("WX-1", 0, "f1", "Ready to release (impact C)", C_BLOCK, impact="C")], 1)
    assert "start_date" not in row(led, "WX-1").data
    board = Reads([], {"WX-1": {"metadata": {}, "start_date": None, "impact": "C",
                                "first_line": "Ready to release (impact C)"}})       # its block is gone from the board
    res = run(pol, led, board, 2)
    assert board.reads == ["WX-1"] and row(led, "WX-1").data["route"]["klass"] == "C"
    assert [t for t in led.transitions("board:WX-1") if t.rule == "intake.incomplete"] == []
    assert res.intake.incomplete == 0 and board.posted == []
    board.held.append(edit("WX-1", 3, impact="C", first_line="Ready to release (impact C)", metadata={}))
    res = run(pol, led, board, 4)
    assert [t.rule for t in led.transitions("board:WX-1") if t.rule == "intake.incomplete"] == ["intake.incomplete"]
    assert res.intake.incomplete == 1 and board.posted == []
    run(pol, led, board, 5)                             # a pass with no event of it: its notice is told (STK-5343)
    assert [ref for ref, _, _ in board.posted] == ["WX-1"]


def test_stk_3231_an_open_row_intake_never_routed_is_read_from_the_board_once_or_listed_once_for_a_person(pol):
    """STK-3449's closing note: 27 open ledger rows had never been routed, old rows no event touched since the cutover
    (a route is kept from STK-2686 on), so each read as an unreleased request or item whatever the board said. The
    board's read of one issue as it stands (STK-3457) carries every mark intake routes by: such a row is read once, as
    a row that lacks a mark is, and routed by intake's own reading. One the board has no such issue for is listed once
    on `mand health`'s cracks (`unrouted`), as an adoption's unmapped sub-issue is (STK-3230), until an event routes it.
    The control plane routed every open issue on every pass from the board's list (cp/intake.py:657-699); a row the
    board no longer lists had no answer there."""
    from mandately.core import cracks
    led = ledger_of(pol, [filed(k, n, f"f{k}", D_LINE, start_date=None) for n, k in
                          ((0, "WX-1"), (0.1, "WX-2"), (0.2, "WX-3"))], 1)
    for k in ("WX-1", "WX-2"):                          # as recorded before routes were kept: no route
        r = row(led, k)
        r.data.pop("route")
        led.put(r)
    board = Reads([], {"WX-1": {"metadata": {}, "start_date": None, "first_line": "Ready to release (impact C)",
                                "impact": "C", "title": "Title WX-1"}})
    for n in (2, 3):
        run(pol, led, board, n)
    assert board.reads == ["WX-1", "WX-2"]              # read once each; WX-3 has its route
    assert (row(led, "WX-1").data["route"]["kind"], row(led, "WX-1").data["route"]["klass"]) == ("request", "C")
    assert "route" not in row(led, "WX-2").data
    found = [(c.issue, c.case, c.why) for c in cracks.find(pol, led, mins(60)) if c.case == "unrouted"]
    assert found == [("WX-2", "unrouted", "intake never routed it, and the board's read of it found no such issue: "
                                          "nothing gives it out or asks for its release")]
    run(pol, led, Board([edit("WX-2", 61, first_line=D_LINE, metadata={}, title="Title WX-2")]), 62)
    assert row(led, "WX-2").data["route"]["kind"] == "request" and board.reads == ["WX-1", "WX-2"]
    assert [c for c in cracks.find(pol, led, mins(120)) if c.case == "unrouted"] == []


# --- G1: a release on the work answers its line; a wait on issues ends when they closed -----------------------------
def test_stk_3238_and_stk_3237_a_wait_on_issues_that_all_closed_ends_through_closed_alone(pol):
    """STK-3237 and STK-3238 were filed with `Waits on: STK-3236`; STK-3236 closed at 08:29Z on 2026-11-13, and a
    person said `release` on STK-3238 at 08:55Z: nothing planned either. A wait that names only issues ends once they
    all closed (new: the control plane read a plain `Waits on: STK-N` as no wait at all, tools/request_state.py:494):
    written as what ends it, `closed WX-6` (STK-6056), it ends at that close, whatever release came."""
    events = [filed("WX-6", 0, "f6", D_LINE),
              filed("WX-7", 0.1, "f7", "Waits on: WX-6", C_BLOCK, impact="C",
                    metadata={"waiting_on": "closed WX-6: the rulebook and test file in git"}),
              filed("WX-8", 0.2, "f8", "Waits on: WX-6", C_BLOCK, impact="C",
                    metadata={"waiting_on": "closed WX-6: the rulebook in git"})]
    led = ledger_of(pol, [*events, close("WX-6", 1), release("WX-8", 2)], 3)
    r = row(led, "WX-8")
    r.data.pop("wait_since"), r.data.pop("wait_words")   # as the live row, read before a wait was dated: it stands
    led.put(r)
    assert r.data["route"]["wait"] == "person"                         # the mark still says so
    release_only = tuple(old_rules.rows_3("waits", policy.WAIT_HOLDS, ("release",)))    # no `not named_closed`
    assert dispatch.unplanned(r, dataclasses.replace(pol, waits_holds=release_only), led, None, mins(3))
    assert unplanned(pol, led, "WX-8", 3)                              # `closed` alone ends it: WX-6 closed
    assert waits.held(row(led, "WX-7"), pol, led, "2026-11-16") is None   # it waits for its release alone now
    led = ledger_of(pol, events, 3)
    assert waits.held(row(led, "WX-7"), pol, led, "2026-11-16") == \
        "waits on closed WX-6: the rulebook and test file in git"


def test_a_wait_stands_while_its_reference_is_open_whatever_issue_its_words_name(pol):
    words = "answered WX-9: ann, once WX-6 is in"
    events = [filed("WX-6", 0, "f6", D_LINE), filed("WX-7", 0.1, "f7", D_LINE, C_BLOCK, impact="C",
                                                    metadata={"waiting_on": words}), close("WX-6", 1)]
    led = ledger_of(pol, events, 2)
    assert waits.held(row(led, "WX-7"), pol, led, "2026-11-16") == f"waits on {words}"


def test_stk_1273_a_release_on_a_parked_item_answers_its_line_and_its_parents_release_does_not(pol):
    """The control plane read a person's release of a "Parked:" item as the answer to it (cp/intake.py:463 `carried`,
    invariants.bucket, STK-1273); its parent's release carries the line as a park."""
    events = [filed("WX-1", 0, "f1", D_LINE),
              filed("WX-2", 0.1, "f2", D_LINE, parent="WX-1", metadata={"parked": "until the design is in"}),
              release("WX-1", 1)]
    led = ledger_of(pol, events, 2)
    assert not ready(pol, led, "WX-2", 2)
    run(pol, led, Board([*events, release("WX-2", 3)]), 4)
    assert ready(pol, led, "WX-2", 4)


def test_stk_3216_a_wait_written_after_the_release_holds_until_a_release_after_it(pol):
    """STK-3216 and STK-3299, released on 2026-11-12, got `Waits on: a host session` on 2026-11-14 (the owner: no slot
    until that session takes it), and gave their slots up at 12:32Z. A wait on the work's own release is answered by a
    release it came after, never one written later (cp/intake.py:463: "answered the routing line it was filed with")."""
    words = "released WX-1: a host session: this class is fixed once by one host session"
    events = [filed("WX-1", 0, "f1", D_LINE), release("WX-1", 1),
              edit("WX-1", 2, first_line="Waits on: a host session", metadata={"waiting_on": words})]
    led = ledger_of(pol, events, 3)
    assert not unplanned(pol, led, "WX-1", 3)
    assert waits.held(row(led, "WX-1"), pol, led, "2026-11-16") == f"waits on {words}"
    run(pol, led, Board([*events, release("WX-1", 4)]), 5)
    assert unplanned(pol, led, "WX-1", 5)


def undated(led, ref: str) -> None:
    """The row as a ledger written before Mandately dated waits holds it: no `wait_since`, no `wait_words`."""
    r = row(led, ref)
    r.data.pop("wait_since"), r.data.pop("wait_words")
    led.put(r)


def test_a_wait_found_standing_before_it_was_dated_counts_from_the_filing_as_a_marks_did(pol):
    """A wait on a row read before Mandately dated waits counts from the work's filing, so a release since answers it;
    its next event dates it at its last route before (here the release's), which that release still answers (core.waits
    `ended_at`, core.intake `_waited`). Until STK-3280 a wait read off a first line stood instead until a release after
    its dating (STK-1880 and STK-2286: a release that lifted Mandately's own appetite hold answered no `Waits on:` line);
    the route reads the marks alone now, so one wait is answered one way: the mark's, as the lead decided."""
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    events = [filed("WX-1", 0, "f1", D_LINE, impact="D", metadata={"waiting_on": "released WX-1: Ann's numbers"}),
              release("WX-1", 1)]
    led = ledger_of(pol, events, 2)
    undated(led, "WX-1")
    assert row(led, "WX-1").data["route"]["wait"] == "person" and unplanned(pol, led, "WX-1", 2)
    events.append(edit("WX-1", 3, impact="E", metadata={"waiting_on": "released WX-1: Ann's numbers"}))
    run(pol, led, Board(events), 4)
    data = row(led, "WX-1").data
    assert (data["route"]["klass"], data["route"]["wait"], data["wait_since"]) == ("E", "person", mins(1).isoformat())
    assert unplanned(pol, led, "WX-1", 4)


def test_a_wait_left_out_of_the_holds_row_holds_nothing_above_either(tmp_path):
    """`above` reads on the work above only the waits the holds rows hold: a team that takes `person`'s row out of
    `holds` does not get it back through `above`, nor by asking for it (STK-3634: a wait with no row is no wait; the
    lists before it read a name a reader asked for even when the team had taken it out)."""
    pol = intake_rules(tmp_path, OWN)
    pol = dataclasses.replace(pol, waits_holds=tuple(old_rules.rows_3("waits", ["after", "date", "parked", "above"])))
    events = [filed("WX-1", 0, "f1", D_LINE),
              filed("WX-2", 0.1, "f2", D_LINE, parent="WX-1",
                    metadata={"waiting_on": "answered WX-9: Ann's read of the copy"}),
              filed("WX-3", 0.2, "f3", D_LINE, parent="WX-2"), release("WX-1", 1)]
    led = ledger_of(pol, events, 2)
    assert waits.held(row(led, "WX-3"), pol, led, "2026-11-16") is None
    assert waits.held(row(led, "WX-3"), pol, led, "2026-11-16", ("person", "above")) is None
    pol = dataclasses.replace(pol, waits_holds=tuple(old_rules.rows_3("waits", policy.WAIT_HOLDS)))
    assert waits.held(row(led, "WX-3"), pol, led, "2026-11-16", ("person", "above")) == \
        "WX-2 above it waits on answered WX-9: Ann's read of the copy"


@pytest.mark.parametrize("mark", ["parked", "waiting_on"])
def test_a_mark_written_after_the_release_holds_and_one_filed_with_the_work_is_answered_by_it(pol, mark):
    """The marks as the first line: a release answers the `parked` or `waiting_on` mark it came after, never one
    written later (the plan tool refuses a plan under such a park, STK-3449)."""
    marks = {mark: "until the design is agreed" if mark == "parked" else "released WX-1: the design agreed"}
    events = [filed("WX-1", 0, "f1", D_LINE), release("WX-1", 1), edit("WX-1", 2, first_line=D_LINE, metadata=marks)]
    led = ledger_of(pol, events, 3)
    assert not unplanned(pol, led, "WX-1", 3)
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE, metadata=marks), release("WX-1", 1)], 3)
    assert unplanned(pol, led, "WX-1", 3)


def test_work_that_starts_alone_keeps_its_line(tmp_path):
    """Work no release on its own row started keeps its line (cp/intake.py:731 `person_wait`: an unreleased row, or
    one no person released): the default pack's class D starts alone."""
    pol = intake_rules(tmp_path, "default")
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE, impact="D",
                                metadata={"waiting_on": "released WX-1: Ann's numbers"})], 1)
    assert row(led, "WX-1").data["route"]["start"] == "alone"
    assert not unplanned(pol, led, "WX-1", 1)


# --- a person's reply: on work that waits on a person, never on an ask's issue ----------------------------------------
def test_stk_3457_a_persons_reply_on_an_ask_issue_is_no_reply_on_waiting_work_and_one_on_a_request_is(tmp_path, pol):
    """STK-3549, an ask issue Mandately filed (lifecycle.yml `asks:`, whose `extra` writes `waiting_on: '{person}'`),
    got `intake.replied` at 22:17:44Z on 2026-11-14 on the owner's comment there, which it read as a reply on work that
    waits on the owner. The control plane read a person's wait only on a request or a build, or on host-session work
    (cp/intake.py:743 `person_wait`); an ask child was a step (tools/request_state.py `STEP_KINDS`) and never had one.
    With no open ask on it, nothing else holds the wake: the same reply on a request with the same mark wakes the
    Conductor."""
    marks = asks.filed_with(pol, ANN)
    assert marks["waiting_on"] == f"answered: {ANN}"
    board = Wakes([filed("WX-1", 0, "f1", D_LINE),
                   filed("WX-2", 0.1, "f2", "Ann, which cover goes on the box?", None, parent="WX-1",
                         title="WX-1 ask: which cover", metadata=marks),
                   filed("WX-3", 0.2, "f3", D_LINE, metadata={"waiting_on": f"answered WX-9: {ANN}"})])
    reg = roles.load(tmp_path / f".mandately-{OWN}")
    led = SQLiteLedger()

    def a_pass(n: float, first: bool = False) -> None:
        watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n), roles=reg)
    a_pass(1, first=True)
    assert (row(led, "WX-2").data["route"]["kind"], row(led, "WX-3").data["route"]["kind"]) == ("ask", "request")
    board.said(*(ev("issue.comment", 2, k, f"{k}:say", Actor(ANN, "Ann"), text="The blue one.")
                 for k in ("WX-2", "WX-3")))
    a_pass(3)
    a_pass(4)
    replied = {k: [t.reason for t in led.transitions(f"board:{k}") if t.rule == "intake.replied"]
               for k in ("WX-2", "WX-3")}
    assert replied == {"WX-2": [], "WX-3": [f"{ANN} replied on WX-3, which waits on answered WX-9: {ANN}."]}
    assert [w[:2] for w in board.woken] == [("WX-3", CONDUCTOR.id)]


# --- the release by delegation, the admission and the slots ----------------------------------------------------------
def test_the_release_by_delegation_proposes_no_work_whose_after_is_open(pol):
    from mandately.core import delegation
    events = [filed("WX-1", 0, "f1", D_LINE), filed("WX-2", 0.1, "f2", D_LINE, metadata={"after": "WX-1"})]
    led = ledger_of(pol, events, 1)
    keys = [r.id for r, _, _ in delegation.candidates(pol, led, mins(1))]
    assert "board:WX-2" not in keys


def admitted(pol, led, ref: str, n: float) -> None:
    """The request admitted and planned, as dispatch keeps it."""
    r = row(led, ref)
    r.data["plan"] = [{"key": "WX-9", "title": "Do it", "role": "Builder", "order": 1}]
    r.data["admission"] = {"verdict": "admit", "why": "A14: a slot is free", "table": "admit", "unknown": [],
                           "class": "standard", "kind": "product", "at": mins(n).isoformat()}
    led.put(r)


def test_a_slot_holder_that_becomes_host_session_work_gives_its_slot_up(pol):
    """The control plane counted only `slot` verdicts as holding a WIP slot (tools/release_guard.py:640 `wip_slots`),
    and its admission rows skip host-session work at A2 (policy/selection.yml:17), before A6 `freed`: such work holds
    none (cp/lineage.py:473 `row_wait`, a `host` flag waits on the host). Mandately kept every holder not `freed`."""
    events = [filed("WX-1", 0, "f1", D_LINE), release("WX-1", 1)]
    led = ledger_of(pol, events, 2)
    admitted(pol, led, "WX-1", 2)
    assert dispatch.admit(pol, led, mins(2), control.Levers()) == {"WX-1"}
    run(pol, led, Board([*events, edit("WX-1", 3, metadata={"host_session": "true"})]), 4)
    assert dispatch.admit(pol, led, mins(4), control.Levers()) == set()
    (freed,) = [t for t in led.transitions("board:WX-1") if t.rule == selection.FREED]
    assert freed.reason == ("WX-1 gives its slot up while its work waits on no agent (host-session work: a "
                            "session's): A2: host-session work waits in its queue for a session.")


def test_a_slot_holder_admitted_before_its_class_was_kept_reads_its_class_from_the_rows(pol):
    """An `admission` without `class` (kept before the class was): the slot's class is the class row's (dispatch
    `_class`), standard when that names none of selection's classes."""
    events = [filed("WX-1", 0, "f1", D_LINE), release("WX-1", 1)]
    led = ledger_of(pol, events, 2)
    admitted(pol, led, "WX-1", 2)
    r = row(led, "WX-1")
    del r.data["admission"]["class"]
    led.put(r)
    assert dispatch.admit(pol, led, mins(2), control.Levers()) == {"WX-1"}
    assert dispatch._class("WX-1", pol, led, mins(2)) == "standard"


@pytest.mark.parametrize("line, holds, got, wait", [
    ({"parked": "until the launch"}, None, "freed", "WX-1 above it parked: until the launch"),
    ({"waiting_on": "answered WX-9: Ann's read"}, None, "freed", "WX-1 above it waits on answered WX-9: Ann's read"),
    ({"waiting_on": "answered WX-9: Ann's read"}, ("after", "date", "parked", "above"), "slot", None),
], ids=["park above", "person above", "person out of the holds row"])
def test_a_slot_holder_under_work_that_waits_gives_its_slot_up_through_the_wait_above(pol, line, holds, got, wait):
    """A park or a person's wait on open work above a request that holds a slot frees the slot (cp/lineage.py:519
    `slot_waits`: an ancestor's park), as the holds row lists them: with `person` out of it, the slot is kept. WX-1 is
    host-session work, which plans nothing, so WX-2 under it is a request of its own, released on its own row."""
    if holds:
        pol = dataclasses.replace(pol, waits_holds=tuple(old_rules.rows_3("waits", holds)))
    events = [filed("WX-1", 0, "f1", D_LINE, metadata={"host_session": "true", **line}),
              filed("WX-2", 0.1, "f2", D_LINE, parent="WX-1"), release("WX-2", 1)]
    led = ledger_of(pol, events, 2)
    assert (row(led, "WX-1").data["route"]["kind"], row(led, "WX-2").data["route"]["kind"]) == ("host", "request")
    admitted(pol, led, "WX-2", 2)
    held = dispatch._holding("WX-2", pol, led, mins(2))
    assert (held[0], held[2]) == (got, wait)


# --- N2: no test box while the issue's `after` is open ---------------------------------------------------------------
def test_no_box_for_a_change_whose_issues_after_is_open_and_one_once_it_closed(tmp_path):
    """STK-2913, STK-2591, STK-2568 and STK-3188 lost their boxes to the control plane's rule: "its `after` is still
    open, so its check cannot pass yet; a box comes back, and the check runs, when that closes" (tools/boxminter.py:752
    `held`, :998; STK-530)."""
    import test_minter as tm
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{tm.ANN}]\nroles:\n  release: [{tm.ANN}]\n  go: [{tm.ANN}]\n"
                                  f"  ship: [{tm.ANN}]\nagents: [agent-claude]\n")
    pol = policy.load(d)
    w = tm.world(tmp_path, pol, verify="./check.sh", after="WX-6")
    w.board.held.insert(0, tm.issue("WX-6"))
    res = w.check(2)
    assert (res.created, w.cloud.made) == (0, {})
    assert w.board.posted == [("WX-7", "No test box for wx/api@111111111111 while WX-7 waits (after WX-6): its check "
                                       "cannot pass until then. Its box starts once the wait is over, and nothing is "
                                       "needed from you.")]
    assert [t.rule for t in w.ledger.transitions("git:wx/api#5") if t.rule.startswith("minter.")] == ["minter.held"]
    w.board.held.append(Event("board", "issue.status", tm.mins(5), "WX-6", Actor(tm.ANN, "Ann"),
                              {"from": "todo", "to": "done"}, id="c6"))
    res = w.check(6)
    assert res.created == 1 and len(w.board.posted) == 2 and w.verdicts()


# --- gate-land G5: a parked, cancelled or `land_after` issue's change does not merge ---------------------------------
@pytest.mark.parametrize("data, conclusion, title", [
    ({}, "success", None),
    ({"metadata": {"parked": "the launch moved"}}, "pending", "Parked"),
    ({"first_line": "Parked: the launch moved"}, "success", None),             # a first line holds nothing (STK-3280)
    ({"cancelled": True}, "failure", "Cancelled"),
    ({"metadata": {"land_after": "2099-01-05"}}, "pending", "Holds the merge until 2099-01-05"),
    ({"metadata": {"land_after": "2026-01-05"}}, "success", None),
    ({"metadata": {"public_pr": "wx/public#12"}}, "pending", "Trial"),
    ({"metadata": {"public_pr": ""}}, "success", None),
], ids=["nothing", "parked mark", "Parked line", "cancelled", "land_after to come", "land_after gone by", "trial",
        "empty public_pr"])
def test_a_parked_cancelled_or_land_after_issues_change_does_not_merge(tmp_path, data, conclusion, title):
    """gate/gatekeeper.py:1052 `hold_parts`: "status: <id> is `<status>`; it does not merge", and :1045 `land_after`:
    "holds the merge until <day>" (2 of the control plane's holds, 7 and 6 verdicts in its last weeks). The default
    pack's class D merges alone."""
    pol = intake_rules(tmp_path, "default")
    cancel = data.pop("cancelled", False)
    events = [filed("WX-21", 0, "f", **{"impact": "D", **data}), *([close("WX-21", 0.5, "cancelled")] if cancel
                                                                     else [])]
    led = ledger_of(pol, events, 1)
    check = gate.merge_check("wx/api#21", ["src/search.py"], pol, led, "WX-21", Actor("dev", "Dev"), "title",
                             "a" * 40)
    assert check.conclusion == conclusion
    if title:
        assert check.title == title


@pytest.mark.parametrize("day, title", [
    ("2099-02-30", 'Holds the merge until "2099-02-30" is written as a day'),
    ("12/20/2099", 'Holds the merge until "12/20/2099" is written as a day'),
    ("20 December 2099", 'Holds the merge until "20 December 2099" is written as a day'),
    ("next sprint", 'Holds the merge until "next sprint" is written as a day'),
    ("2099-12-20t10:00:00z", "Holds the merge until 2099-12-20"),
], ids=["not on the calendar", "US style", "in prose", "no day", "date-time"])
def test_a_land_after_mark_that_is_no_iso_day_holds_the_merge_until_it_is_one(tmp_path, day, title):
    """A `land_after` mark is read as an ISO day on the calendar, alone or a date-time's date, and any other mark holds
    the merge and says it must be written as one: compared as text, "12/20/2099" and "20 December 2099" sorted before
    today and the change merged before its day, "next sprint" sorted after every day and held the merge for good as
    "until next sprin", and "2099-02-30" held it until a day that never comes. The open change's words read the same
    day as the check (core.open_changes `day`)."""
    pol = intake_rules(tmp_path, "default")
    led = ledger_of(pol, [filed("WX-21", 0, "f", impact="D", metadata={"land_after": day})], 1)
    check = gate.merge_check("wx/api#21", ["src/search.py"], pol, led, "WX-21", Actor("dev", "Dev"), "title",
                             "a" * 40)
    assert (check.conclusion, check.title) == ("pending", title)
    pr = Row(id="git:wx/api#21", kind="land", state="open", opened=T0, updated=T0,
             data={"number": 21, "issue": "WX-21", "head_sha": "a" * 40,
                   "judged": {"sha": "a" * 40, "why": "land_after"}})
    says = open_changes.change(pr, pol, led, open_changes.marks_of(led), {}, {})["says"]
    assert says == f"WX-21 {title[0].lower()}{title[1:]}."


def test_stk_5702_a_trial_names_its_outside_pull_request_and_its_open_change_says_why_it_stands(tmp_path):
    """The `public_pr` mark keeps a change pending "Trial" (the default pack's `waits.merge` row), naming the outside
    pull request; the open change's words read the default pack's `change.stands` row. A pack that names the mark
    another key reads that key."""
    pol = intake_rules(tmp_path, "default")
    led = ledger_of(pol, [filed("WX-21", 0, "f", impact="D", metadata={"public_pr": "wx/public#12"})], 1)
    check = gate.merge_check("wx/api#21", ["src/search.py"], pol, led, "WX-21", Actor("dev", "Dev"), "title",
                             "a" * 40)
    assert (check.conclusion, check.title, check.why) == ("pending", "Trial", "trial")
    assert check.summary == ("WX-21 tries wx/public#12 against main, so it stays a draft. The import brings it in "
                             "once wx/public#12 merges.")
    pr = Row(id="git:wx/api#21", kind="land", state="open", opened=T0, updated=T0,
             data={"number": 21, "issue": "WX-21", "head_sha": "a" * 40, "judged": {"sha": "a" * 40, "why": "trial"}})
    says = open_changes.change(pr, pol, led, open_changes.marks_of(led), {}, {})["says"]
    assert says == "WX-21 tries an outside pull request, so it stays a draft. The import brings it in once that merges."

    d = tmp_path / "renamed"
    shutil.copytree(PACKS / "default", d)
    (d / "playbooks.yml").write_text((d / "playbooks.yml").read_text().replace("public_pr: public_pr",
                                                                               "public_pr: outside_pr"))
    (d / "people.yml").write_text(f"owner: [ann]\nroles:\n  release: [{BO}]\nagents: [agent-claude]\n")
    pol = policy.load(d)
    led = ledger_of(pol, [filed("WX-21", 0, "f", impact="D", metadata={"public_pr": "wx/public#12"}),
                          filed("WX-22", 0.1, "g", impact="D", metadata={"outside_pr": "wx/public#13"})], 1)
    assert [gate.merge_check(f"wx/api#{n}", ["src/search.py"], pol, led, f"WX-{n}", Actor("dev", "Dev"), "title",
                             "a" * 40).why for n in (21, 22)] == ["passed", "trial"]


# --- the rows -------------------------------------------------------------------------------------------------------
def test_the_default_pack_holds_every_wait_and_a_team_file_without_the_block_takes_it(tmp_path):
    pol = intake_rules(tmp_path, "default")
    assert (pol.waits_holds, pol.waits_box, pol.waits_merge) == (
        tuple(old_rules.rows_3("waits", ["after", "date", "parked", "person", "above"], ["release", "closed"])),
        tuple(old_rules.rows_3("box", ["after"])),
        tuple(old_rules.rows_3("merge", ["parked", "cancelled", "land_after", "trial"])))
    assert [r["then"] for r in pol.waits_holds] == ["after", "date", "parked", "person", "above", "none"]


NONE_ROW = "{when: [], then: none, why: nothing}"


@pytest.mark.parametrize("block, says", [
    (f"waits: {{holds: [{{when: [after_open], then: someday, why: x}}, {NONE_ROW}]}}\n",
     "then is `after`, `date`, `parked`, `person`, `above` or `none`"),
    (f"waits: {{holds: [{{when: [weather], then: after, why: x}}, {NONE_ROW}]}}\n",
     ".when: `weather` is no fact"),
    ("waits: {answers: [release]}\n", "`waits` takes `holds`, `box` and `merge`"),
    (f"waits: {{merge: [{{when: [after_open], then: after, why: x}}, {NONE_ROW}]}}\n",
     "then is `parked`, `cancelled`, `land_after`, `trial` or `none`"),
    ("waits: {box: [{when: [after_open], then: after, why: x}]}\n", "`waits.box`: the last row catches all"),
])
def test_a_mistake_in_the_waits_row_names_its_key(tmp_path, block, says):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + "\n" + block)
    with pytest.raises(policy.PolicyError, match=says.replace("`", ".")):
        policy.load(d)


def test_an_empty_holds_row_holds_nothing(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + f"\nwaits: {{holds: [{NONE_ROW}]}}\n")
    (d / "people.yml").write_text(f"owner: [ann]\nroles:\n  release: [{BO}]\nagents: [agent-claude]\n")
    pol = policy.load(d)
    led = ledger_of(pol, [filed("WX-1", 0, "f1", D_LINE, metadata={"parked": "later"})], 1)
    assert waits.held(row(led, "WX-1"), pol, led, "2026-11-16") is None
    assert pol.waits_box == tuple(old_rules.rows_3("box", ["after"]))     # the other tables keep the default pack's


def test_no_second_reading_of_a_wait_is_left():
    """Every hold reads core.waits, and every wait the marks: the route's `wait` is read only by intake (which writes it
    from the marks and keeps when its wait was written) and display; core.checks `wait_of` and `is_parked` and core.waits
    read the marks alone (STK-3280)."""
    root = Path(__file__).resolve().parents[1] / "src" / "mandately"
    readers = {str(p.relative_to(root)) for p in root.rglob("*.py")
               if 'route.get("wait"' in p.read_text() or "_after_open" in p.read_text()}
    # intake writes the route and keeps when its wait was written; issues.py: the issue page shows it
    assert readers <= {"core/intake.py", "core/issues.py"}
