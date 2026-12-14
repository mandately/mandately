"""A person's wait a step or an ask answered (STK-5723): once a step or an ask the wait names by key, or a step whose
`blocks` names the work, closes, done or cancelled, the wait is over whatever else its words name (a person, a later
part), and the `after` rule wakes whoever holds the work once (core.waits `answered`, core.reactions `_after`). Before,
a wait that named a step and a person never ended (core.waits `reason`) and nothing woke its holder: STK-5263, STK-5301
and STK-5171 stood still after their steps closed.

Through `watch.run_once` on test_afterlift.py's board in memory, with the default pack's rules and register: WX-2 is
the item, released by Bo before its wait is written; WX-7 is Bo's step. Every name and time here is made up."""
from __future__ import annotations

import pytest

from mandately.core import checks, waits
from mandately.core.ledger import SQLiteLedger
from test_afterlift import LINE, Wakes, a_pass, lifts, pol  # noqa: F401 - `pol` is the fixture
from test_intake import AGENT, BO, ev, filed, mins

STEP = {"step_id": "WX-7", "request": "WX-1", "person": BO, "what": "Upload the key", "command": "upload",
        "reply": "done", "filed_by": AGENT.id, "metadata": {"ledger_kind": "step"}}


def work(words: str, n: float = 3) -> list:
    """Request WX-1 and its item WX-2, held by the agent and released by Bo, then its wait written at minute `n`."""
    return [filed("WX-1", 0, "a1", LINE), filed("WX-2", 1, "a2", LINE, parent="WX-1", assignee=AGENT.id,
                                                    assignee_type="agent"),
            ev("issue.comment", 2, "WX-2", "a3", text="release"),
            ev("issue.edited", n, "WX-2", "a4", metadata={"waiting_on": words}, parent="WX-1")]


def opened(n: float, eid: str = "s1", key: str = "WX-7", **data):
    return ev("step.opened", n, key, eid, **{**STEP, "step_id": key, **data})


def closed(n: float, result: str = "ok", eid: str = "s2", key: str = "WX-7"):
    return ev("step.closed", n, key, eid, step_id=key, request="WX-1", result=result)


def holds(pol, led, n: float) -> str | None:
    return waits.held(led.get("board:WX-2"), pol, led, checks.instant(mins(n)), ("person",))


@pytest.mark.parametrize("words", ["WX-7 (Bo)", "WX-7 (Bo), then Ann's look at the cover"])
@pytest.mark.parametrize("result", ["ok", "cancelled"])
def test_a_wait_on_a_step_and_a_person_ends_when_the_step_closes_and_wakes_the_holder_once(pol, words, result):
    board, led = Wakes([opened(2.5), *work(words)]), SQLiteLedger()
    a_pass(pol, led, board, 10, first=True)
    assert holds(pol, led, 10) == f"waits on {words}" and board.woken == []      # the step is open: it waits
    board.said(closed(11, result))
    res = a_pass(pol, led, board, 20)
    assert res.lifted == 1 and holds(pol, led, 20) is None
    assert board.woken == [("WX-2", AGENT.id, f'This item waited on WX-7, which has closed, so its wait ("{words}") is '
                                              "over. It waits on nothing now: pick it up, or write what it waits on "
                                              "now.")]
    [t] = lifts(led, "WX-2")
    assert t.reason == f"WX-7 closed, so WX-2's wait on it is over. Woke {AGENT.name}."
    assert a_pass(pol, led, board, 30).lifted == 0 and len(board.woken) == 1      # once


def test_a_step_whose_blocks_names_the_work_answers_a_wait_that_names_no_key(pol):
    board, led = Wakes([opened(2.5, blocks="WX-2"), *work("Bo's new key")]), SQLiteLedger()
    a_pass(pol, led, board, 10, first=True)
    assert holds(pol, led, 10) == "waits on Bo's new key" and board.woken == []
    board.said(closed(11))
    assert a_pass(pol, led, board, 20).lifted == 1 and holds(pol, led, 20) is None
    assert board.woken[0][2].startswith("This item waited on WX-7, which has closed")


def test_an_ask_the_wait_names_answers_it_on_its_close(pol):
    board, led = Wakes([filed("WX-8", 2.5, "k1", LINE, metadata={"ledger_kind": "ask"}), *work("WX-8: Bo's go")]), \
        SQLiteLedger()
    a_pass(pol, led, board, 10, first=True)
    assert holds(pol, led, 10) == "waits on WX-8: Bo's go"
    board.said(ev("issue.status", 11, "WX-8", "k2", **{"from": "todo", "to": "done"}))
    assert a_pass(pol, led, board, 20).lifted == 1 and holds(pol, led, 20) is None


def test_a_step_closed_before_the_wait_was_written_is_its_evidence_and_answers_nothing(pol):
    board, led = Wakes([opened(1.2), closed(1.5), *work("Ann's look; WX-7 (Bo) is done", n=3)]), SQLiteLedger()
    a_pass(pol, led, board, 10, first=True)
    assert holds(pol, led, 10) is not None and board.woken == [] and lifts(led, "WX-2") == []


def test_an_open_issue_or_an_open_blocking_step_beside_it_keeps_the_wait(pol):
    board, led = Wakes([opened(2.5), opened(2.6, "s3", "WX-9", blocks="WX-2"), filed("WX-5", 2.7, "f5", LINE),
                        *work("WX-7 (Bo), then WX-5's merge")]), SQLiteLedger()
    a_pass(pol, led, board, 10, first=True)
    board.said(closed(11))
    a_pass(pol, led, board, 20)
    assert holds(pol, led, 20) is not None and board.woken == []                   # WX-5 and WX-9 are open
    board.said(ev("issue.status", 21, "WX-5", "f6", **{"from": "todo", "to": "done"}))
    a_pass(pol, led, board, 30)
    assert holds(pol, led, 30) is not None and board.woken == []                   # WX-9 blocks it still
    board.said(closed(31, eid="s4", key="WX-9"))
    assert a_pass(pol, led, board, 40).lifted == 1 and holds(pol, led, 40) is None
    assert board.woken[0][2].startswith("This item waited on WX-7, WX-9, which have closed")


def test_a_plain_request_it_names_beside_a_person_stays_its_evidence(pol):
    """STK-5060's rule stands: an issue that is no step and no ask, closed, ends no wait that names a person."""
    board, led = Wakes([filed("WX-5", 2.5, "f5", LINE), *work("Bo's read (WX-5 merged)")]), SQLiteLedger()
    a_pass(pol, led, board, 10, first=True)
    board.said(ev("issue.status", 11, "WX-5", "f6", **{"from": "todo", "to": "done"}))
    a_pass(pol, led, board, 20)
    assert holds(pol, led, 20) is not None and board.woken == []
