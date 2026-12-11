"""What clears the default pack's findings about waits and work nobody moves (STK-5364): each act the `clears_by` of
`dated_after`, `blocked_unasked`, `cracks`, `stuck`, `unclear`, `unclear_host`, `own_item_waits`, `stale_waits`,
`dated_waits` and `dated_wait_days` names, proven on a made ledger the watch finds the row's kind on (test_clears_by.py
`proves`). Each case is built for the act it proves, so the act has something to do: a `clear wait` finds a `waiting_on`
mark, an `after own` an item of its own named in it, a `set date` a date. The acts these rows named that clear
nothing are out of them, and the tool refuses each (`REFUSED`). Every name and time here is made up for the test."""
from __future__ import annotations

from typing import Callable

import pytest

from mandately.core import engine
from mandately.core.events import Event
from mandately.core.ledger import Row, Transition
from test_afterlift import CONDUCTOR
from test_clears_by import ENDS, NOW, Case, move, pairs, proves, refuses, start
from test_doctor import BUILDER
from test_intake import ANN, mins

AGENT = "agent-claude"
DAY = "2026-11-20"                      # a day still to come at NOW, 16 November
HOST = {"kind": "host", "start": "take"}


def put(led, key: str, state: str = "todo", at: float = 0, closed: float | None = None, md: dict | None = None,
        **data) -> Row:
    """Issue `key` on the board as the watch keeps it, last moved at minute `at`, closed at minute `closed`."""
    row = Row(id=f"board:{key}", kind="request", state=state, opened=mins(at), updated=mins(at),
              closed=mins(closed) if closed is not None else None, outcome=state if closed is not None else None,
              data={"metadata": md or {}, **data})
    led.put(row)
    return row


def said(led, key: str, at: float, who: str, kind: str = "person", **kw) -> None:
    """A transition on issue `key` at minute `at`, by `who`."""
    rid = f"board:{key}"
    led.record(Transition(rid, mins(at), led.get(rid).state, who, kind, from_state=led.get(rid).state,
                          event=f"{rid}@{kw.get('rule', 'said')}:{at}", **kw))


def assign(pol, led, key: str, to=BUILDER) -> None:
    """Issue `key` given to agent `to` on the board, as the engine keeps the board's event."""
    engine.apply(Event("board", "issue.assigned", mins(NOW + 1), key, CONDUCTOR,
                       {"assignee": to.id, "assignee_type": "agent"}, id=f"{key}:assigned"), pol, led)


# --- the cases, by default row --------------------------------------------------------------------------------------
def dated_after(tmp_path, act: str) -> Case:
    """WX-1's `after` names a day beside the issue it waits on."""
    pol, reg, led, board = start(tmp_path)
    put(led, "WX-1", md={"after": f"WX-99, {DAY}"})
    return Case(pol, reg, led, board, "dated_after", "board:WX-1")


def blocked_unasked(tmp_path, act: str) -> Case:
    """WX-1, an agent's, blocked three hours with no open ask. For `set date`, its `after` names a day; for `after
    own`, its wait names its own item WX-2, and a person released it after the wait was written, so the wait holds it
    no more (core.waits `released_since_wait`): a blocked issue whose person's wait still holds it is not found."""
    pol, reg, led, board = start(tmp_path)
    md = {"after": DAY} if act == "set date" else {"waiting_on": "WX-2 (its copy)"} if act == "after own" else {}
    put(led, "WX-1", state="blocked", md=md, assignee=AGENT, assignee_type="agent", wait_since=mins(60).isoformat())
    put(led, "WX-2", parent="WX-1")
    said(led, "WX-1", 120, ANN, rule="command.release", verdict="proceed")
    led.record(Transition("board:WX-1", mins(NOW - 180), "blocked", AGENT, "agent", from_state="in_progress",
                          event="WX-1:blocked"))
    return Case(pol, reg, led, board, "blocked_unasked", "board:WX-1",
                says={"wake Conductor": "WX-1 is blocked with no open ask: move it on, or ask a person with `ask`."},
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "in_progress")})


def cracks(tmp_path, act: str) -> Case:
    """WX-2, a released item nobody holds under WX-1, host-session work that never gets a plan (core.cracks
    `unplanned_parent`); for `set date` its `after` names a day. For `after own`, whose wait would make it a wait of
    its own words (`SAID`) and no such crack, WX-1 is an issue intake never routed and the board's read found no
    more (`unrouted`), whose wait names its own item WX-2: no case of `cracks.OWN` but that one reads no mark."""
    pol, reg, led, board = start(tmp_path)
    if act == "after own":
        put(led, "WX-1", md={"waiting_on": "WX-2 (its copy)"})
        put(led, "WX-2", parent="WX-1", route={"kind": "item", "start": "alone"})
        led.set_mark("board-read:WX-1", mins(30).isoformat())
        return Case(pol, reg, led, board, "cracks", "board:WX-1")
    put(led, "WX-1", route=HOST)
    put(led, "WX-2", parent="WX-1", route={"kind": "item", "start": "alone"},
        md={"after": DAY} if act == "set date" else {})
    return Case(pol, reg, led, board, "cracks", "board:WX-2",
                says={"wake Conductor": "WX-2 is under host work WX-1, which never gets a plan, so nothing gives it "
                                        "out: give it to the agent that builds it."},
                then={"wake Conductor": lambda: assign(pol, led, "WX-2")})


def stuck(tmp_path, act: str) -> Case:
    """WX-2, an item of WX-1, names WX-1 in its `after` (for `drop above`) or in its wait (for `clear wait`): open
    while WX-2 is, so it never ends."""
    pol, reg, led, board = start(tmp_path)
    put(led, "WX-1")
    md = {"waiting_on": "WX-1 to land"} if act == "clear wait" else {"after": "WX-1"}
    put(led, "WX-2", parent="WX-1", md=md)
    return Case(pol, reg, led, board, "stuck", "board:WX-2",
                then={"wake Conductor": lambda: board.set_metadata("WX-2", {k: "" for k in md})})


def unclear(tmp_path, act: str) -> Case:
    """WX-2, an item that starts with WX-1, which nobody released, quiet since minute 0 and held by nobody. No case
    the watch finds it on gives `after own` or `set date` anything to do: a wait naming any issue, its own item
    included, is a wait on an issue (core.health `_unclear`), and a date in its `after` or a day in a person's wait is
    named by `dated_after` or `dated_waits` first, which `unclear` leaves to them."""
    pol, reg, led, board = start(tmp_path)
    put(led, "WX-1", route={"kind": "request", "start": "release"})
    put(led, "WX-2", state="backlog", parent="WX-1", route={"kind": "item", "start": "parent"})
    return Case(pol, reg, led, board, "unclear", "board:WX-2",
                then={"wake Conductor": lambda: board.set_metadata("WX-2", {"waiting_on": f"{ENDS} to land"})})


def unclear_host(tmp_path, act: str) -> Case:
    """WX-1, host-session work a session took at minute 0 and left. `after own` and `set date` have nothing to do on
    any case the watch finds it on, as in `unclear`."""
    pol, reg, led, board = start(tmp_path)
    put(led, "WX-1", route=HOST)
    said(led, "WX-1", 0, ANN, rule="host.taken", verdict="proceed")
    return Case(pol, reg, led, board, "unclear", "board:WX-1")


def own_item_waits(tmp_path, act: str) -> Case:
    """WX-1 waits on its own open item WX-2."""
    pol, reg, led, board = start(tmp_path)
    put(led, "WX-1", md={"waiting_on": "WX-2 (its copy)"})
    put(led, "WX-2", parent="WX-1")
    return Case(pol, reg, led, board, "own_item_waits", "board:WX-1")


def stale_waits(tmp_path, act: str) -> Case:
    """WX-1 waits on WX-5, which closed."""
    pol, reg, led, board = start(tmp_path)
    put(led, "WX-5", state="done", closed=300)
    put(led, "WX-1", md={"waiting_on": "WX-5 (the export)"})
    return Case(pol, reg, led, board, "stale_waits", "board:WX-1")


OPEN_DAY = {"wake Conductor": "WX-1's wait names the day it waits for: open the wait with that day."}


def dated_waits(tmp_path, act: str) -> Case:
    """WX-1's person's wait names one day still to come, and nothing else holds it."""
    pol, reg, led, board = start(tmp_path)
    put(led, "WX-1", md={"waiting_on": f"the supplier's price list, due {DAY}"})
    return Case(pol, reg, led, board, "dated_waits", "board:WX-1", says=OPEN_DAY,
                then={"wake Conductor": lambda: board.set_metadata(
                    "WX-1", {"waiting_on": f"{DAY}: the supplier's price list"})})


def dated_wait_days(tmp_path, act: str) -> Case:
    """WX-1's person's wait names two days still to come, which `set date` picks none of; for `set date`, its `after`
    names a day too, so the act has that to move."""
    pol, reg, led, board = start(tmp_path)
    put(led, "WX-1", md={"waiting_on": f"the supplier's price list, due {DAY} or 2026-11-24",
                         **({"after": "2026-11-18"} if act == "set date" else {})})
    return Case(pol, reg, led, board, "dated_waits", "board:WX-1",
                then={"wake Conductor": lambda: board.set_metadata(
                    "WX-1", {"waiting_on": f"{DAY}: the supplier's price list"})})


CASES: dict[str, Callable] = {"dated_after": dated_after, "blocked_unasked": blocked_unasked, "cracks": cracks,
                              "stuck": stuck, "unclear": unclear, "unclear_host": unclear_host,
                              "own_item_waits": own_item_waits, "stale_waits": stale_waits,
                              "dated_waits": dated_waits, "dated_wait_days": dated_wait_days}


# what these rows named that clears nothing (STK-5364), and why
REFUSED = {("blocked_unasked", "after own"): "an `after` holds nothing blocked work waits on (health.py "
                                             "BLOCKED_HOLDS), and its own item is in its lineage already",
           ("cracks", "after own"): "a `waiting_on` mark leaves out every crack but `unrouted`, which no mark routes",
           ("unclear", "after own"): "work whose wait names an issue is no `unclear` finding: none names an own item",
           ("unclear", "set date"): "a date in its `after` or its wait makes it `dated_after` or `dated_waits`, "
                                    "which `unclear` leaves out",
           ("unclear_host", "after own"): "as `unclear`",
           ("unclear_host", "set date"): "as `unclear`",
           ("dated_wait_days", "set date"): "it picks no day of several, nor one beside a person: the wait stays"}


@pytest.mark.parametrize("by,act", pairs(CASES))
def test_each_act_a_wait_or_quiet_work_row_names_clears_its_kind(tmp_path, by, act):
    proves(CASES[by](tmp_path, act), by, act)


@pytest.mark.parametrize("by,act", sorted(REFUSED))
def test_each_act_that_cleared_nothing_is_out_of_its_row_and_refused(tmp_path, by, act):
    refuses(CASES[by](tmp_path, act), by, act)
