"""STK-4147: an agent's ask whose own issue is cancelled on the board is over, on the watch's ledger and in `brief`.
On STK-3237 (2026-11-24) the Conductor cancelled its ask issue STK-4145, and `brief` still listed the ask as open: the
watch answers such an ask as closed on its pass (core.asks `closed_on_board`, cp/intake.py:1709-1752
`closed_children`), but `brief`'s replay of the board (core.brief `replay`) never ran that reading.

Through the `ask` tool on test_mcp.py's WX-7, its ask issue WX-31, the watch's pass and the `brief` tool."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.core import asks, mcp, tools, watch
from mandately.core.ledger import SQLiteLedger
from fake_http import T0, entry, issue
from test_mcp import ANN, DESCRIPTION, GOOD_ASK, RUN, call, connect, pol, posts, server, text, timeline  # noqa: F401

WHAT = GOOD_ASK["question"]


def board_with_cancelled_ask(pol, by: tuple[str, str]):
    """WX-7 as test_mcp's, the agent's ask posted on WX-31, and WX-31 cancelled 20 minutes later by `by`, with no
    reply."""
    s, fake = server(pol, timeline())
    assert not call(s, "ask", GOOD_ASK)["isError"]
    (body,) = posts(fake)
    tl31 = [entry("h1", 15, "agent", "a-claude", "created"),
            entry("h2", 20, "agent", "a-claude", content=body["content"]),
            entry("h3", 40, *by, "status_changed", details={"from": "todo", "to": "cancelled"})]
    one = issue("WX-7", 10, created=0, labels=[{"name": "impact-d"}], description=DESCRIPTION)
    ask31 = {**issue("WX-31", 40, created=15, status="cancelled", metadata={"ledger_kind": "ask"}),
             "parent_issue_id": "id-WX-7"}
    return {"/api/issues": lambda q: {"issues": [ask31, {**one, "updated_at": ask31["updated_at"]}]
                                      if q.get("offset") in (None, "0", 0) else []},
            "/api/issues/id-WX-7": one, "/api/issues/WX-31": ask31, "/api/issues/WX-31/timeline": tl31,
            "/api/issues/WX-7/children": [ask31]}


def brief_of(pol, extra, ledger=None) -> dict:
    b, _ = connect(timeline(), extra=extra)
    ctx = tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", branch_issue=None, on=True, ledger=ledger)
    r = call(mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), "brief", {"issue": "WX-7"})
    assert not r["isError"], text(r)
    return r


@pytest.mark.parametrize("by", [("agent", "a-claude"), ("member", "u-ann")])
def test_a_cancelled_ask_issue_closes_its_ask_on_the_ledger_and_in_brief(pol, by):
    extra = board_with_cancelled_ask(pol, by)
    led = SQLiteLedger()
    b, _ = connect(timeline(), extra=extra)
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=60))
    (row,) = asks.asked("WX-7", led)
    assert (row.state, row.closed, row.outcome, row.data["word"]) == ("answered", T0 + timedelta(minutes=40),
                                                                      "closed", "closed")
    assert [t.rule for t in led.transitions(row.id)] == ["ask.opened", asks.CLOSED_RULE]
    for ledger in (led, None):              # with the watch's ledger, and from the board alone (an agent's run)
        r = brief_of(pol, extra, ledger)
        assert r["structuredContent"]["asks"] == [{"what": WHAT, "state": "answered", "reply": "closed",
                                                   "by": r["structuredContent"]["asks"][0]["by"]}]
        assert "An ask is open" not in text(r)
