"""STK-5712: an agent's ask asked again after a person answered the same question on the same issue opens by naming
that answer (core.asks `answered_before`), as zoom's re-ask (STK-5112) and the shipper's (core.shipper
`_asked_before`, STK-5630) do. Its question then differs from the one answered, so core.health `_asked_again` passes
by the second ask an answer that was no verdict needs (STK-5301: a `test` was answered by asking for a host step, and
the agent asked again once it was done) and still finds an ask posted again word for word. An equal ask still open is
still refused; an ask nobody answered is posted as before. The cases run the real `ask` tool on the board's recorded
shapes (test_mcp.py's)."""
from __future__ import annotations

from datetime import timedelta

from fake_http import T0, entry
from test_ask_replies import RELEASE_ASK, tool_rules, tool_server
from test_mcp import ANN, GOOD_ASK, RUN, call, connect, filed, pol, posts, text, timeline  # noqa: F401
from mandately.core import asks, health, mcp, tools
from mandately.core.ledger import SQLiteLedger

AGAIN = f"Asked again: {ANN} said `widen` to the same ask at 16 November 09:30 UTC. "


def on_board(pol, tl: list[dict]):
    """The `ask` tool on WX-7 whose timeline is `tl`; (server, fake, context)."""
    b, fake = connect(tl)
    ctx = tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", branch_issue=None, on=True)
    return mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), fake, ctx


def first_ask(pol) -> str:
    """The comment the tool posts for GOOD_ASK the first time, nobody having answered anything."""
    s, fake, _ = on_board(pol, timeline())
    r = call(s, "ask", GOOD_ASK)
    (body,) = posts(fake)
    assert not r["isError"] and "asked_again" not in r["structuredContent"]
    assert body["content"].startswith("ASK (decide): Widen the scope to docs/?\n")      # no opening line
    return body["content"]


def test_an_ask_a_person_answered_opens_by_naming_that_answer_and_asked_again_finds_nothing(pol):
    first = first_ask(pol)
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=first),
                       entry("g5", 30, "member", "u-ann", content="widen")]
    s, fake, _ = on_board(pol, tl)
    r = call(s, "ask", GOOD_ASK)
    assert not r["isError"], text(r)
    # on its own ask issue: the comment opens with the answer, the title keeps the question as the agent asked it
    (child,) = filed(fake)
    assert child["title"] == "WX-7 ask: Widen the scope to docs/?"
    (body,) = posts(fake)
    assert body["content"].startswith(f"ASK (decide): {AGAIN}Widen the scope to docs/?\nThe login page has")
    assert body["content"].endswith(f"For WX-7.\n\n{asks.TOOL_MARK}")
    # the agent is told it was answered before, and what the answer was
    assert text(r).startswith(f"Asked {ANN} on WX-31, a sub-issue of WX-7 assigned to them.")
    assert text(r).endswith("A person answered the same question before, so your ask opens with that answer: "
                            + AGAIN.strip())
    said = r["structuredContent"]["asked_again"]
    assert (said["by"], said["reply"], said["at"]) == (ANN, "widen", (T0 + timedelta(minutes=30)).isoformat())

    # read back as the board keeps it: the new ask's question is not the answered one, so asked_again finds nothing
    _, led2 = on_board(pol, tl + [entry("g6", 40, "agent", "a-claude", content=body["content"])])[2].read("WX-7")
    (answered, again) = asks.asked("WX-7", led2)
    assert (answered.state, again.state, again.data["what"]) == ("answered", "open",
                                                                  AGAIN + "Widen the scope to docs/?")
    assert health._asked_again(led2) is None
    # the same ask posted word for word, as before this change, is still found
    _, led3 = on_board(pol, tl + [entry("g6", 40, "agent", "a-claude", content=first)])[2].read("WX-7")
    found = health._asked_again(led3)
    assert found is not None and found.data["items"][0]["reply"] == "answered"

    # asked a third time while the second is open: the equal ask is refused, as before
    s, fake, _ = on_board(pol, tl + [entry("g6", 40, "agent", "a-claude", content=body["content"])])
    r = call(s, "ask", GOOD_ASK)
    assert not r["isError"] and text(r).startswith("An equal ask is open on WX-7") and posts(fake) == []


def test_an_answer_in_a_persons_own_words_is_named_by_its_words(pol):
    first = first_ask(pol)
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=first),
                       entry("g5", 30, "member", "u-ann", content="Not yet: file a host step for the `docs` key.")]
    s, fake, _ = on_board(pol, tl)
    r = call(s, "ask", GOOD_ASK)
    (body,) = posts(fake)
    assert body["content"].startswith(f"ASK (decide): Asked again: {ANN} answered \"Not yet: file a host step for the "
                                      "'docs' key.\" to the same ask at 16 November 09:30 UTC. Widen the scope")
    assert r["structuredContent"]["asked_again"]["reply"] == "Not yet: file a host step for the `docs` key."


def test_an_open_equal_ask_is_still_refused_and_another_question_answered_adds_nothing(pol):
    first = first_ask(pol)
    s, fake, _ = on_board(pol, timeline() + [entry("g4", 20, "agent", "a-claude", content=first)])
    r = call(s, "ask", GOOD_ASK)
    assert text(r).startswith("An equal ask is open on WX-7") and posts(fake) == [] and filed(fake) == []
    # Ann answered another question on WX-7: this one is asked as it is
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=first),
                       entry("g5", 30, "member", "u-ann", content="widen")]
    s, fake, _ = on_board(pol, tl)
    r = call(s, "ask", {**GOOD_ASK, "question": "Rename the login page too?"})
    (body,) = posts(fake)
    assert body["content"].startswith("ASK (decide): Rename the login page too?\n")
    assert "asked_again" not in r["structuredContent"]


def test_a_quiet_ask_a_person_answered_opens_by_naming_that_answer_on_the_stacks_inbox(tmp_path):
    pol, led = tool_rules(tmp_path), SQLiteLedger()
    s, fake = tool_server(pol, led)
    assert not call(s, "ask", RELEASE_ASK)["isError"]
    (row,) = led.rows(kind="ask")
    assert row.data["what"] == "Release WX-7's second part now?"
    # Ann answered it on the stack's page, which the board never sees
    row.state, row.closed, row.outcome = "answered", T0 + timedelta(minutes=30), "answered"
    row.data.update({"by": ANN, "took": "release now", "word": "release now", "text": "release now"})
    led.put(row)
    r = call(s, "ask", RELEASE_ASK)
    assert not r["isError"] and filed(fake) == [] and posts(fake) == [], text(r)
    assert text(r).startswith(f"Asked {ANN} on the stack's Inbox, not on the board")
    again = f"Asked again: {ANN} said `release now` to the same ask at 16 November 09:30 UTC. "
    assert text(r).endswith(f"so your ask opens with that answer: {again.strip()}")
    (_, new) = asks.asked("WX-7", led)
    assert (new.state, new.data["quiet"], new.data["what"]) == ("open", True, again + "Release WX-7's second part now?")
    assert new.id != row.id and new.data["shape"]["what"] == new.data["what"]
    assert health._asked_again(led) is None
    # asked once more while that one is open: refused, as an equal open ask is
    assert text(call(s, "ask", RELEASE_ASK)).startswith("An equal ask is open on WX-7")
    assert len(asks.asked("WX-7", led)) == 2
