"""The `after` rule (STK-3026): an item whose `after` issues have all closed is woken once, and waits no more.

Through `watch.run_once` on test_intake.py's board in memory, with the default pack's rules and register: WX-1 is the
issue the others come after; the items are released by Bo's `release`. The board takes a wake (an agent's run) and a
comment (a person's mention), and refuses either when told to. No test touches the network."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from mandately.core import health, roles, selection, watch
from mandately.core.reactions import afterlift
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from mandately.core.policy import Writes
from mandately.core import lines as core_lines
from test_intake import AGENT, ANN, PACKS, T0, Board, ev, filed, mins
from test_intake import rules as intake_rules

LINE = "Ready to release (impact C)"
CONDUCTOR = Actor("agent-conductor", "Conductor", "agent")


class Wakes(Board):
    """test_intake.py's board, which also starts one agent's run (`wake`) and knows the Conductor."""
    capabilities = Board.capabilities | frozenset({"runs"})

    def __init__(self, events, writes=True, refuse_wake=()) -> None:
        super().__init__(events, writes)
        self.woken: list[tuple[str, str, str]] = []
        self.refuse_wake = list(refuse_wake)

    def people(self):
        return [*super().people(), CONDUCTOR]

    def wake(self, ref, agent, text):
        if self.refuse_wake and self.refuse_wake.pop(0):
            raise RuntimeError("503 from the board")
        self.woken.append((ref, agent, text))
        return f"w{len(self.woken)}"

    def said(self, *events) -> None:
        self.held.extend(events)


@pytest.fixture
def pol(tmp_path: Path):
    return intake_rules(tmp_path, "default")


REG = roles.load(PACKS / "default")


def item(ref: str, n: float, after: str, eid: str, holder: Actor | None = AGENT, **marks):
    held = {"assignee": holder.id, "assignee_type": holder.type} if holder else {}
    return filed(ref, n, eid, LINE, metadata={"after": after}, **held, **marks)


def release(ref: str, n: float, eid: str):
    return ev("issue.comment", n, ref, eid, text="release")


def close(ref: str, n: float, eid: str, to: str = "done"):
    return ev("issue.status", n, ref, eid, **{"from": "todo", "to": to})


def a_pass(pol, led, board, n: float, first: bool = False, writes: Writes | None = None) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          roles=REG, writes=writes)


def lifts(led, ref: str) -> list:
    return [t for t in led.transitions(f"board:{ref}") if t.rule == afterlift.RULE]


# --- the rule ---------------------------------------------------------------------------------------------------------
def test_an_item_after_an_open_issue_waits_then_wakes_once_when_it_closes(pol):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), item("WX-2", 1, "WX-1", "a2"), release("WX-2", 2, "a3")]), \
        SQLiteLedger()
    res = a_pass(pol, led, board, 10, first=True)
    assert (res.lifted, board.woken, lifts(led, "WX-2")) == (0, [], [])         # WX-1 is open: it waits
    board.said(close("WX-1", 11, "a4"))
    res = a_pass(pol, led, board, 20)
    assert res.lifted == 1 and res.unlifted == []
    assert board.woken == [("WX-2", AGENT.id, "This item came after WX-1, which has closed. It waits on nothing now: "
                                              "pick it up.")]
    [t] = lifts(led, "WX-2")
    assert t.verdict == "record" and t.reason == f"WX-1 closed, so WX-2 waits on nothing. Woke {AGENT.name}."
    for n in (30, 40):                                                          # later passes wake nobody
        assert a_pass(pol, led, board, n).lifted == 0
    restarted = Wakes(list(board.held))                                         # a restart, on the same ledger
    assert a_pass(pol, led, restarted, 50).lifted == 0 and restarted.woken == [] and len(lifts(led, "WX-2")) == 1


def test_every_issue_must_close_and_a_cancel_closes_one(pol):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), filed("WX-3", 0.5, "a2", LINE),
                        item("WX-2", 1, "WX-1, WX-3", "a3"), release("WX-2", 2, "a4"), close("WX-1", 3, "a5")]), \
        SQLiteLedger()
    assert a_pass(pol, led, board, 10, first=True).lifted == 0                  # WX-3 is still open
    board.said(close("WX-3", 11, "a6", to="cancelled"))
    assert a_pass(pol, led, board, 20).lifted == 1
    assert board.woken[0][2].startswith("This item came after WX-1, WX-3, which have closed.")


def test_a_key_the_ledger_does_not_hold_keeps_the_wait(pol):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), item("WX-2", 1, "WX-1, WX-99", "a2"),
                        release("WX-2", 2, "a3"), close("WX-1", 3, "a4")]), SQLiteLedger()
    assert a_pass(pol, led, board, 10, first=True).lifted == 0 and board.woken == []


def test_nothing_lifts_before_the_release_or_while_on_hold(pol):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), item("WX-2", 1, "WX-1", "a2")]), SQLiteLedger()
    a_pass(pol, led, board, 5, first=True)
    board.said(close("WX-1", 6, "a3"))
    assert a_pass(pol, led, board, 10).lifted == 0                              # not released
    board.said(release("WX-2", 11, "a4"), ev("issue.comment", 12, "WX-2", "a5", text="hold"))
    assert a_pass(pol, led, board, 20).lifted == 0                              # on hold
    board.said(release("WX-2", 21, "a6"))
    assert a_pass(pol, led, board, 30).lifted == 1


def test_its_own_parent_is_dropped_and_never_waited_on(pol):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), filed("WX-4", 0.5, "a2", LINE),
                        item("WX-5", 1, "WX-4, WX-1", "a3", parent="WX-4"),
                        item("WX-6", 1.5, "WX-4", "a4", parent="WX-4"),
                        release("WX-5", 2, "a5"), release("WX-6", 2.5, "a7")]), SQLiteLedger()
    a_pass(pol, led, board, 5, first=True)
    board.said(close("WX-1", 6, "a6"))
    assert a_pass(pol, led, board, 10).lifted == 1
    assert [w[:2] for w in board.woken] == [("WX-5", AGENT.id), ("WX-5", CONDUCTOR.id), ("WX-6", CONDUCTOR.id)]
    assert lifts(led, "WX-6") == []         # WX-6 waits on its parent alone; `stuck` tells the Conductor (STK-5240)
    assert all("its wait names WX-4, itself or work above it" in w[2] for w in board.woken[1:])
    [t] = lifts(led, "WX-5")
    assert "Its `after` also named WX-4, its own lineage, which stays open while it is." in t.reason


def test_a_wake_the_board_refused_is_tried_again_and_then_recorded_once(pol):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), item("WX-2", 1, "WX-1", "a2"), release("WX-2", 2, "a3")],
                       refuse_wake=[True]), SQLiteLedger()
    a_pass(pol, led, board, 5, first=True)
    board.said(close("WX-1", 6, "a4"))
    res = a_pass(pol, led, board, 10)
    assert (res.lifted, res.unlifted, lifts(led, "WX-2")) == (0, ["WX-2: 503 from the board"], [])
    res = a_pass(pol, led, board, 20)
    assert (res.lifted, res.unlifted, len(board.woken), len(lifts(led, "WX-2"))) == (1, [], 1, 1)


def test_a_person_is_mentioned_and_an_unheld_item_wakes_the_holder_above_it_or_the_conductor(pol):
    ann = Actor(ANN, "Ann", "person")
    board, led = Wakes([filed("WX-1", 0, "a1", LINE),
                        item("WX-2", 1, "WX-1", "a2", holder=ann),
                        filed("WX-3", 1.5, "a3", LINE, assignee=AGENT.id, assignee_type="agent"),
                        item("WX-4", 2, "WX-1", "a4", holder=None, parent="WX-3"),
                        item("WX-5", 2.5, "WX-1", "a5", holder=None),
                        *(release(k, 3 + i, f"r{i}") for i, k in enumerate(("WX-2", "WX-4", "WX-5")))]), SQLiteLedger()
    a_pass(pol, led, board, 8, first=True)
    board.said(close("WX-1", 9, "a6"))
    assert a_pass(pol, led, board, 10).lifted == 3
    assert [(r, m) for r, t, m in board.posted if r == "WX-2" and not t.startswith("Released ")] == [("WX-2", [ANN])]
    assert sorted((r, a) for r, a, _ in board.woken) == [("WX-3", AGENT.id), ("WX-5", CONDUCTOR.id)]
    assert next(t for r, _, t in board.woken if r == "WX-3").startswith("WX-4, under this issue, came after WX-1")
    assert "woke Conductor, as the role that dispatches" in lifts(led, "WX-5")[0].reason


def test_a_planned_item_nobody_holds_is_left_to_dispatch(pol):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), filed("WX-3", 0.5, "a2", LINE),
                        item("WX-4", 1, "WX-1", "a3", holder=None, parent="WX-3"), release("WX-4", 2, "a4")]), \
        SQLiteLedger()
    a_pass(pol, led, board, 10, first=True)
    req = led.get("board:WX-3")
    req.data["plan"] = [{"key": "WX-4", "title": "Title WX-4", "role": "Builder", "order": 1, "after": ["WX-1"]}]
    led.put(req)
    board.said(close("WX-1", 11, "a5"))
    assert a_pass(pol, led, board, 20).lifted == 1 and board.woken == []
    [t] = lifts(led, "WX-4")
    assert t.reason == "WX-1 closed, so WX-4 waits on nothing. Dispatch gives it to its role's agent."


@pytest.mark.parametrize("writes", [Writes(), Writes(asks=True, intake=True, timeouts=True, shipping=True)],
                         ids=["none", "all-but-dispatch"])
def test_without_the_dispatch_write_nothing_is_woken_or_recorded(pol, writes):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), item("WX-2", 1, "WX-1", "a2"), release("WX-2", 2, "a3"),
                        close("WX-1", 3, "a4")]), SQLiteLedger()
    assert a_pass(pol, led, board, 10, first=True, writes=writes).lifted == 0
    assert board.woken == [] and lifts(led, "WX-2") == []


# --- what closed before the rule first ran ---------------------------------------------------------------------------
def test_an_after_that_closed_before_the_rule_first_ran_is_recorded_once_and_wakes_nobody(pol):
    """The upgrade: the board's `after` stays, so every item whose issues closed long ago would wake at once."""
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), filed("WX-3", 0.5, "a2", LINE),
                        item("WX-2", 1, "WX-1", "a3"), item("WX-4", 1.5, "WX-3", "a4"),
                        release("WX-2", 2, "a5"), release("WX-4", 2.5, "a6"), close("WX-1", 3, "a7")]), SQLiteLedger()
    res = a_pass(pol, led, board, 10, first=True)
    unanswered = [p for p in board.posted if not p[1].startswith("Released ")]     # not the release's answer
    assert (res.lifted, res.unlifted, board.woken, unanswered) == (0, [], [], [])
    [t] = lifts(led, "WX-2")
    assert t.reason == ("WX-1 closed, so WX-2 waits on nothing. The last of them closed before this rule first ran on "
                        "this ledger: nobody was woken.")                   # the times are the record's own, STK-3867
    assert (t.at, led.marks(afterlift.FIRST)[afterlift.FIRST]) == (mins(10), mins(10).isoformat())
    assert a_pass(pol, led, board, 20).lifted == 0 and len(lifts(led, "WX-2")) == 1     # recorded once
    board.said(close("WX-3", 21, "a8"))                                         # a dependency closing later wakes
    assert a_pass(pol, led, board, 30).lifted == 1
    assert [(r, a) for r, a, _ in board.woken] == [("WX-4", AGENT.id)]
    assert a_pass(pol, led, board, 40).lifted == 0 and len(board.woken) == 1 and len(lifts(led, "WX-4")) == 1
    assert led.marks(afterlift.FIRST) == {afterlift.FIRST: mins(10).isoformat()}  # kept from the first pass


def test_the_first_run_is_the_first_pass_with_the_dispatch_write(pol):
    """A watch week reads history and runs no rule: what closed in it is older than the rule's first run."""
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), item("WX-2", 1, "WX-1", "a2"), release("WX-2", 2, "a3")]), \
        SQLiteLedger()
    a_pass(pol, led, board, 5, first=True, writes=Writes())
    board.said(close("WX-1", 6, "a4"))
    assert a_pass(pol, led, board, 10, writes=Writes()).lifted == 0 and led.marks(afterlift.FIRST) == {}
    assert a_pass(pol, led, board, 20).lifted == 0 and board.woken == [] and len(lifts(led, "WX-2")) == 1


# --- a date -----------------------------------------------------------------------------------------------------------
def test_a_date_in_after_holds_nothing_and_lifts_nothing(pol):
    board, led = Wakes([item("WX-2", 1, "2026-12-01", "a1"), release("WX-2", 2, "a2")]), SQLiteLedger()
    assert a_pass(pol, led, board, 10, first=True).lifted == 0 and board.woken == []
    facts = selection.issue_facts("WX-2", mins(10), pol, led, {})
    assert facts["after_holds"]() is False


def test_a_date_in_after_is_named_on_health_one_line_per_issue(pol):
    board, led = Wakes([filed("WX-1", 0, "a1", LINE), item("WX-2", 1, "2026-12-01", "a2"),
                        item("WX-3", 2, "WX-1, 2026-12-24, 2027-01-05", "a3"), item("WX-4", 3, "2026-12-01", "a4"),
                        item("WX-5", 4, "WX-1", "a5"), close("WX-4", 5, "a6")]), SQLiteLedger()
    a_pass(pol, led, board, 10, first=True)
    [f] = [f for f in health.check(pol, led, mins(10), mins(0)) if f.kind == "dated_after"]
    assert (f.count, f.units) == (2, ["board:WX-2", "board:WX-3"])            # WX-4 is closed, WX-5 names no date
    assert core_lines.health_line(f, mins(10), 24) == (
        "Work with a date in its after list: 2 (WX-2, 1 December 2026; WX-3, 24 December 2026 and 5 January 2027). "
        "A date in `after` holds nothing back. To keep an item back until a day, give it a start date.")
