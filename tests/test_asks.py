"""Asks on the board (STK-2676): with writes on, a watch pass posts one ask on an issue whose work waits for a person's
word, opens it on the ledger, and closes it from the reply. Against recorded-shape Multica responses (fake_http.py's
fake): no test touches the network."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.adapters import multica
from mandately.adapters.http import HttpError
from mandately.core import asks, heals, health, policy, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.evidence import chain
from fake_http import T0, Fake, at, entry, issue, multica_routes

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
ANN = "ann@wexby.example"
ASK_ROW = "board:WX-7/asks/multica:g2"


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}, dev@wexby.example]\n"
                                  f"  ship: [{ANN}]\nagents: [multica-agent:a-claude, mandately@wexby.example]\n")
    return policy.load(d)


def started_by_an_agent() -> list[dict]:
    """WX-7, class C: Ann files it, the agent starts it with nobody's release."""
    return [entry("g1", 0, "member", "u-ann", "created"),
            entry("g2", 10, "agent", "a-claude", "status_changed", details={"from": "todo", "to": "in_progress"})]


def connect(timeline: list[dict], writes: bool = True, transport=None) -> tuple[multica.MulticaBoard, Fake]:
    """A board on WX-7 alone, whose timeline is `timeline` as it stands at each read."""
    def issues(q):
        last = max((multica._ts(e["created_at"]) - T0).total_seconds() / 60 for e in timeline)
        return {"issues": [issue("WX-7", last, created=0, labels=[{"name": "impact-c"}])]}
    fake = Fake({**multica_routes(), "/api/issues": issues, "/api/issues/WX-7/timeline": timeline,
                 "/api/issues/WX-7": issue("WX-7", 0, created=0),        # read to file the ask's sub-issue under it
                 ("POST", "/api/issues"): {"id": "id-WX-9", "identifier": "WX-9"},
                 ("POST", "/api/issues/WX-9/comments"): {"id": "c-ask"}})
    b = multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x", writes=writes,
                             transport=transport(fake) if transport else fake)
    return b, fake


def posts(fake: Fake) -> list[dict]:
    return [body for method, path, _, body in fake.sent if method == "POST" and path.endswith("/comments")]


def filed(fake: Fake) -> list[dict]:
    """The issues the watch filed: each ask's own sub-issue."""
    return [body for method, path, _, body in fake.sent if method == "POST" and path == "/api/issues"]


def test_an_ask_is_posted_once_in_the_fixed_shape_on_its_own_sub_issue_for_one_person(pol):
    """STK-3354: an ask is a sub-issue `<KEY> ask: <what>` assigned to the one person it goes to, marked as an ask
    issue, with the ask as its one comment, mentioning nobody (the control plane's "Inbox = asks only")."""
    tl = started_by_an_agent()
    b, fake = connect(tl)
    led = SQLiteLedger()
    r = watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    assert (r.asks, r.posted, r.unposted) == (1, 1, [])
    (child,) = filed(fake)
    assert child["title"] == "WX-7 ask: Work on WX-7 waits for a `release`."
    assert (child["parent_issue_id"], child["assignee_type"], child["assignee_id"]) == ("id-WX-7", "member", "u-ann")
    assert ("PUT", "/api/issues/WX-9/metadata/ledger_kind") in [(m, p) for m, p, _, _ in fake.sent]
    (body,) = posts(fake)
    text = body["content"]
    assert [p for m, p, _, _ in fake.sent if p.endswith("/comments")] == ["/api/issues/WX-9/comments"]
    assert "mention://" not in text and body["suppress_agent_ids"] == ["a-claude"]
    assert text.startswith("ASK (release): Work on [WX-7](/wexby/issues/WX-7) waits for a `release`.\n"
                           "Class C work starts on a `release`")
    assert "- `release`: Work on [WX-7](/wexby/issues/WX-7) goes ahead (recommended)\n- `hold`: " in text
    assert "If no answer: " in text and text.endswith("Reply: `release` or `hold`.\n\nPosted by Mandately.")
    row = led.get(ASK_ROW)
    assert (row.kind, row.state, row.closed, row.refs, row.impact) == \
        ("ask", "open", None, ["board:WX-7", "board:WX-9"], "C")
    assert row.data["comment"] == "c-ask" and row.data["needs"] == "release" and row.data["who"] == [ANN]
    assert (row.data["child"], row.data["to"]) == ("WX-9", ANN)
    assert row.data["rule"].startswith("classes.C.start@") and row.opened == T0 + timedelta(minutes=30)
    (opened,) = led.transitions(ASK_ROW)
    assert (opened.rule, opened.to_state, opened.actor_type) == ("ask.opened", "open", "bot")

    # the next pass re-reads a minute of overlap, and a later one reads nothing new: no second post
    again = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=31))
    later = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=40))
    assert again.posted == later.posted == 0 and len(posts(fake)) == len(filed(fake)) == 1
    assert chain.verify(led.chain()) == []


def test_with_writes_off_nothing_is_posted_and_the_pass_is_as_before(pol):
    b, fake = connect(started_by_an_agent(), writes=False)
    led = SQLiteLedger()
    r = watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    assert (r.read, r.recorded, r.asks, r.posted, r.unposted) == (2, 2, 1, 0, [])
    assert fake.sent == [] and list(led.rows(kind="ask")) == []


def test_a_holders_release_closes_the_ask_and_anything_else_leaves_it_open(pol):
    """A release ask takes `release` or `hold`, never a `go`, even from a person who holds `release` (STK-3557, the
    control plane's cp/intake.py:1586-1591): before, Ann's `go` closed it, and her work still waited for a release."""
    tl = started_by_an_agent()
    b, fake = connect(tl)
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    tl += [entry("g3", 40, "member", "u-dev", content="go"),                          # holds `go`, not `release`
           entry("g4", 41, "member", "u-ann", content="Go through the logs first"),   # chat, not a command
           entry("g5", 42, "agent", "a-claude", content="go"),                        # an agent's word
           entry("g7", 43, "member", "u-ann", content="go")]                          # no word this ask takes
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=50))
    assert r.answered == 0 and led.get(ASK_ROW).state == "open" and led.get(ASK_ROW).closed is None

    tl.append(entry("g6", 60, "member", "u-ann", content="release: looks right"))
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=70))
    row = led.get(ASK_ROW)
    assert r.answered == 1 and (row.state, row.outcome, row.closed) == ("answered", "release",
                                                                         T0 + timedelta(minutes=60))
    assert (row.data["word"], row.data["by"], row.data["said_at"], row.data["reply"]) == \
        ("release", ANN, at(60).replace("Z", "+00:00"), "multica:g6")
    closing = list(led.transitions(ASK_ROW))[-1]
    assert (closing.rule, closing.from_state, closing.to_state, closing.event) == ("ask.release", "open", "answered",
                                                                                    "multica:g6")
    # the ask, and one reply under Ann's chat that it decided nothing (core.intake's near miss, STK-3317)
    assert [p.get("parent_id") for p in posts(fake)] == [None, "g4"] and chain.verify(led.chain()) == []


def test_a_holders_hold_closes_the_ask_as_held(pol):
    tl = started_by_an_agent()
    b, _ = connect(tl)
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    tl.append(entry("g3", 40, "member", "u-ann", content="hold - checking the logs"))
    watch.run_once(pol, led, b, now=T0 + timedelta(minutes=50))
    row = led.get(ASK_ROW)
    assert (row.state, row.outcome, row.data["by"]) == ("held", "hold", ANN)


def test_no_ask_when_the_word_came_before_the_pass_ended_or_the_work_is_done(pol):
    tl = started_by_an_agent() + [entry("g3", 15, "member", "u-ann", content="release")]
    b, fake = connect(tl)
    led = SQLiteLedger()
    r = watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    assert r.asks == 1 and r.posted == 0 and fake.sent == [] and list(led.rows(kind="ask")) == []

    done = started_by_an_agent() + [entry("g3", 20, "agent", "a-claude", "status_changed",
                                          details={"from": "in_progress", "to": "done"})]
    b, fake = connect(done)
    r = watch.run_once(pol, SQLiteLedger(), b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    assert r.asks == 1 and r.posted == 0 and fake.sent == []


def test_a_second_start_while_the_ask_is_open_posts_nothing_more(pol):
    tl = started_by_an_agent()
    b, fake = connect(tl)
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    tl += [entry("g3", 40, "agent", "a-claude", "status_changed", details={"from": "in_progress", "to": "todo"}),
           entry("g4", 41, "agent", "a-claude", "status_changed", details={"from": "todo", "to": "in_progress"})]
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=50))
    assert r.asks == 1 and r.posted == 0 and len(posts(fake)) == 1


def refusing_while(refuse: list[bool]):
    """A transport that answers every POST with a 500 while `refuse[0]` is true (with that status, when it is one)."""
    def wrap(fake):
        return lambda method, url, h, body: (500 if refuse[0] is True else refuse[0], {}, b"") \
            if method == "POST" and refuse[0] else fake(method, url, h, body)
    return wrap


def test_a_post_the_board_refuses_is_named_kept_and_posted_once_on_a_later_pass(pol):
    refuse = [True]
    b, fake = connect(started_by_an_agent(), transport=refusing_while(refuse))
    led = SQLiteLedger()
    r = watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    assert (r.recorded, r.posted) == (2, 0) and len(r.unposted) == 1
    assert r.unposted[0].startswith("WX-7: the board refused it: ")
    assert led.cursor("watch:board") == T0 + timedelta(minutes=30) and posts(fake) == []
    row = led.get(ASK_ROW)
    assert (row.state, row.closed, row.data["comment"]) == ("unposted", None, None)
    assert row.data["text"].startswith("ASK (release): Work on WX-7 waits for a `release`.")
    (turned,) = led.transitions(ASK_ROW)
    assert (turned.rule, turned.to_state, turned.actor_type) == ("ask.unposted", "unposted", "bot")
    assert turned.reason == ("Not posted: the board refused it: POST board.example/api/issues: HTTP 500. The next pass "
                             "tries again.")                    # the board's words kept (STK-5570)
    assert row.data[asks.NOT_POSTED] == "the board refused it: POST board.example/api/issues: HTTP 500"

    refuse[0] = 502                                         # a later pass refused for another reason: its words kept
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=31))
    words = "the board refused it: POST board.example/api/issues: HTTP 502"
    assert (r.posted, [u.strip() for u in r.unposted]) == (0, [f"WX-7: {words}"])
    assert led.get(ASK_ROW).data[asks.NOT_POSTED] == words
    assert len(list(led.transitions(ASK_ROW))) == 1                 # no record of its own for a retry
    found = health._unposted(led)                           # the Doctor's wake names the ask and the board's words
    assert found.units == ["board:WX-7"]
    assert found.data[health.FACTS]["board:WX-7"]["found"] == f"`{ASK_ROW}` was not posted: {words}"
    finding = Row(health.finding_id("unposted_asks", "board:WX-7"), "finding", "open", T0, T0,
                  data={"subject": "board:WX-7", "facts": found.data[health.FACTS]["board:WX-7"]})
    assert heals.raised(finding, led) == f"`{ASK_ROW}` was not posted: {words}."

    refuse[0] = False                                       # the board takes posts again
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=32))
    assert (r.recorded, r.posted, r.unposted) == (0, 1, [])
    (body,) = posts(fake)
    assert body["content"].startswith("ASK (release): Work on [WX-7](/wexby/issues/WX-7) waits for") \
        and len(filed(fake)) == 1
    row = led.get(ASK_ROW)
    assert (row.state, row.closed, row.data["comment"]) == ("open", None, "c-ask")
    assert [(t.rule, t.from_state, t.to_state) for t in led.transitions(ASK_ROW)] == \
        [("ask.unposted", None, "unposted"), ("ask.opened", "unposted", "open")]

    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=40))
    assert (r.posted, r.unposted) == (0, []) and len(posts(fake)) == 1
    assert led.get(ASK_ROW).state == "open" and chain.verify(led.chain()) == []

    ask = asks.Ask(ref="WX-8", needs="go", who=[ANN], what="Merging waits for a `go`.", why="(rule)",
                   options=[("go", "it merges")], recommended="go", if_no_answer="it waits.")
    raised = Event("board", "issue.updated", T0, "WX-8", Actor(ANN, "Ann"), {}, id="e1")
    other = SQLiteLedger()                                  # a long reason: one line of it, at most 300 characters
    row = asks.turned_away(ask, raised, "check.go", "the board refused it: " + "x" * 400 + "\nTraceback ...", T0, other)
    assert len(row.data[asks.NOT_POSTED]) == 300 and row.data[asks.NOT_POSTED].endswith("...")
    assert "\n" not in list(other.transitions(row.id))[-1].reason


def test_a_failed_member_lookup_posts_nothing_and_the_next_pass_asks(pol):
    b, fake = connect(started_by_an_agent())
    led = SQLiteLedger()
    members = b.people

    def unreadable():
        raise HttpError("GET", "https://board.example/api/workspaces/w/members", 503)
    b.people = unreadable
    r = watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    assert r.posted == 0 and posts(fake) == []
    assert len(r.unposted) == 1 and r.unposted[0].startswith("WX-7: could not read who is on the board: ")
    assert led.get(ASK_ROW).state == "unposted"

    b.people = members
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=31))
    assert (r.posted, r.unposted) == (1, []) and led.get(ASK_ROW).state == "open"
    (body,) = posts(fake)
    assert body["content"].startswith("ASK (release): ") and len(filed(fake)) == 1


def test_an_ask_nobody_on_the_board_can_answer_is_not_posted(pol, tmp_path):
    d = tmp_path / ".mandately"
    (d / "people.yml").write_text("owner: [zoe@wexby.example]\nroles:\n  release: [zoe@wexby.example]\n"
                                  "agents: [multica-agent:a-claude, mandately@wexby.example]\n")
    b, fake = connect(started_by_an_agent())
    led = SQLiteLedger()
    r = watch.run_once(policy.load(d), led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    assert r.posted == 0 and posts(fake) == [] and led.get(ASK_ROW).state == "unposted"
    assert r.unposted == ["WX-7: nobody who can give the word is on the board: zoe@wexby.example"]


def test_an_unposted_ask_is_withdrawn_when_the_word_comes_or_the_work_closes_first(pol):
    tl = started_by_an_agent()
    b, fake = connect(tl, transport=refusing_while([True]))
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    tl.append(entry("g3", 40, "member", "u-ann", content="release"))
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=50))
    row = led.get(ASK_ROW)
    assert (r.posted, r.unposted, r.answered) == (0, [], 0)
    assert (row.state, row.outcome, row.closed) == ("withdrawn", "withdrawn", T0 + timedelta(minutes=40))
    last = list(led.transitions(ASK_ROW))[-1]
    assert (last.rule, last.from_state, last.event) == ("ask.withdrawn", "unposted", "multica:g3#withdrawn")
    assert watch.run_once(pol, led, b, now=T0 + timedelta(minutes=60)).unposted == []

    tl = started_by_an_agent()
    b, fake = connect(tl, transport=refusing_while([True]))
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    tl.append(entry("g3", 40, "agent", "a-claude", "status_changed", details={"from": "in_progress", "to": "done"}))
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=50))
    assert (r.posted, r.unposted) == (0, []) and led.get(ASK_ROW).state == "withdrawn"
    assert list(led.transitions(ASK_ROW))[-1].reason == "Not posted: the work closed first."
    assert chain.verify(led.chain()) == []


def test_a_path_that_needs_the_owner_asks_for_the_owners_go_not_for_owner():
    """STK-2756: a sensitive path's verdict needs the right `owner`; the ask and the merge check named it as the word
    ("waits for a `owner`", reply `owner`), a reply no command reads. The owner answers with `go`."""
    from mandately.core import asks, gate
    from mandately.core.engine import Verdict
    v = Verdict("ask", "sensitive.go_paths@1", "1 path(s) always need the owner's go: .mandately/agents/builder.md.", "owner")
    ask = asks.for_verdict("api#7", v, ["ann"], "Merging api#7")
    text = ask.text()
    assert text.startswith("ASK (go): Merging api#7 waits for the owner's `go`.") and "Reply: `go` or `hold`." in text
    assert ask.needs == "owner" and ask.recommended == "go"
    assert gate._waits("owner", ["ann"]) == "Waits for the owner's `go` from ann."
    assert gate._waits("go", ["ann", "bo"]) == "Waits for a `go` from ann or bo."


# --- Try again now on the stack's page (STK-3112): one unposted ask, at once, outside a pass ----------------------------
def test_try_again_now_posts_an_unposted_ask_once_and_the_next_pass_posts_nothing_more(pol):
    refuse = [True]
    b, fake = connect(started_by_an_agent(), transport=refusing_while(refuse))
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    got = watch.retry(ASK_ROW, b, pol, led, T0 + timedelta(minutes=32))       # refused again: kept for the pass
    assert (got.outcome, led.get(ASK_ROW).state, posts(fake)) == ("refused", "unposted", [])
    assert got.why.startswith("the board refused it: ")

    refuse[0] = False
    got = watch.retry(ASK_ROW, b, pol, led, T0 + timedelta(minutes=33))
    assert (got.outcome, got.at) == ("posted", T0 + timedelta(minutes=33))
    row = led.get(ASK_ROW)
    assert (row.state, row.data["comment"], len(posts(fake))) == ("open", "c-ask", 1)
    assert [(t.rule, t.from_state, t.to_state) for t in led.transitions(ASK_ROW)] == \
        [("ask.unposted", None, "unposted"), ("ask.opened", "unposted", "open")]
    assert watch.retry(ASK_ROW, b, pol, led, T0 + timedelta(minutes=34)) == \
        watch.Retried("done", "open", T0 + timedelta(minutes=33))             # a second press posts nothing
    r = watch.run_once(pol, led, b, now=T0 + timedelta(minutes=40))
    assert (r.posted, r.unposted, len(posts(fake))) == (0, [], 1)
    assert chain.verify(led.chain()) == []


def test_try_again_now_after_the_pass_posted_it_posts_nothing(pol):
    refuse = [True]
    b, fake = connect(started_by_an_agent(), transport=refusing_while(refuse))
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    refuse[0] = False
    assert watch.run_once(pol, led, b, now=T0 + timedelta(minutes=31)).posted == 1
    got = watch.retry(ASK_ROW, b, pol, led, T0 + timedelta(minutes=32))
    assert (got.outcome, got.why, len(posts(fake))) == ("done", "open", 1)


def test_try_again_now_withdraws_an_ask_the_word_answered_first_and_posts_nothing_with_writes_off(pol):
    tl = started_by_an_agent()
    b, fake = connect(tl, transport=refusing_while([True]))
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    assert watch.retry(ASK_ROW, b, pol, led, T0 + timedelta(minutes=31), policy.Writes(intake=True)) == \
        watch.Retried("off")                                                  # the rules keep asks off
    off, _ = connect(tl, writes=False)
    assert watch.retry(ASK_ROW, off, pol, led, T0 + timedelta(minutes=31)) == watch.Retried("off")
    tl.append(entry("g3", 40, "member", "u-ann", content="release"))
    watch.run_once(pol, led, b, now=T0 + timedelta(minutes=50), writes=policy.Writes(intake=True))   # asks off
    assert led.get(ASK_ROW).state == "unposted"
    got = watch.retry(ASK_ROW, b, pol, led, T0 + timedelta(minutes=51))
    assert got == watch.Retried("withdrawn", f"{ANN} said `release` first.", T0 + timedelta(minutes=40))
    assert (led.get(ASK_ROW).state, posts(fake)) == ("withdrawn", [])
    assert watch.retry(ASK_ROW, b, pol, led, T0 + timedelta(minutes=52)).outcome == "done"
    with pytest.raises(KeyError):
        watch.retry("board:WX-7", b, pol, led, T0 + timedelta(minutes=52))  # a request, not an ask


# --- what a person sees of an ask on the board (STK-3326) ----------------------------------------------------------
def test_mandatelys_own_asks_end_with_the_rules_signature_and_are_read_as_before(pol):
    """The control plane signed every post ("- posted by the control plane", cp/board.py:30); Mandately's came from
    the same account as a person's session, unsigned. One line, from the watch's own connection, its text a rule row.
    The `ask` tool's posts are an agent's, so they are never signed and end with `TOOL_MARK`."""
    assert pol.signature == "Posted by Mandately."
    b, fake = connect(started_by_an_agent())
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    (body,) = posts(fake)
    text = body["content"]
    assert text.endswith("Reply: `release` or `hold`.\n\nPosted by Mandately.")
    assert not asks.from_tool(text)                         # the last line is the signature, not TOOL_MARK
    found = asks.raised(text)
    assert (found["kind"], found["replies"], found["recommended"], found["about"]) == (
        "release", ["release", "hold"], "release", None)
    assert asks.HEAD.match(text.split("\n")[0]) and asks.REPLY_LINE.search(text)
    assert asks.FOR_LINE.search(f"{text.split(chr(10) + chr(10) + 'Posted')[0]}\n\nFor WX-7.\n\nPosted by Mandately.")
    # a tool's own ask, posted from a connection no watch set up, is never signed and ends with the mark
    tool = asks.Ask(ref="WX-7", needs="decide", who=[ANN], what="Widen it?", why="", options=[("widen", "yes")],
                    recommended="widen", if_no_answer="it waits.", tool=True, about="WX-7").text()
    other, fake2 = connect(started_by_an_agent())
    other.comment("WX-9", tool)
    sent = posts(fake2)[0]["content"]
    assert sent == tool and asks.from_tool(sent) and sent.endswith(asks.TOOL_MARK)
    assert asks.raised(sent)["about"] == "WX-7"


def test_a_team_can_turn_the_signature_off_or_word_it_its_own_way(tmp_path):
    for n, (line, said) in enumerate((("signature: ''\n", None), ("signature: '- posted by the control plane'\n",
                                                                  "- posted by the control plane"))):
        d = tmp_path / str(n)
        shutil.copytree(PACK, d / ".mandately")
        (d / ".mandately" / "people.yml").write_text(f"owner: [{ANN}]\nagents: [multica-agent:a-claude]\n")
        lf = d / ".mandately" / "lifecycle.yml"
        lf.write_text(lf.read_text().replace("signature: Posted by Mandately.\n", "") + line)
        assert policy.load(d / ".mandately").signature == said


def test_the_signature_is_one_line_of_text(tmp_path):
    shutil.copytree(PACK, tmp_path / ".mandately")
    lf = tmp_path / ".mandately" / "lifecycle.yml"
    lf.write_text(lf.read_text().replace("signature: Posted by Mandately.\n", "signature: [a]\n"))
    with pytest.raises(policy.PolicyError, match="`signature`"):
        policy.load(tmp_path / ".mandately")
    lf.write_text(lf.read_text().replace("signature: [a]\n", 'signature: "two\\nlines"\n'))
    with pytest.raises(policy.PolicyError, match="`signature`"):
        policy.load(tmp_path / ".mandately")


def test_each_key_in_an_ask_is_a_link_in_the_posted_comment_and_the_stored_head_stays_plain(pol):
    b, fake = connect(started_by_an_agent())
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=30))
    (body,) = posts(fake)
    assert body["content"].split("\n")[0] == "ASK (release): Work on [WX-7](/wexby/issues/WX-7) waits for a `release`."
    assert led.get(ASK_ROW).data["head"] == "ASK (release): Work on WX-7 waits for a `release`."
    (child,) = filed(fake)
    assert child["title"] == "WX-7 ask: Work on WX-7 waits for a `release`."
    assert child["description"] == ("Waits on: Ann. The ask on [WX-7](/wexby/issues/WX-7) is the comment below: "
                                    "reply here or on [WX-7](/wexby/issues/WX-7).")


LINK = lambda k: f"[{k}](/wx/issues/{k})" if k.startswith("WX-") else k        # noqa: E731
CHANGE = lambda r: f"[{r}](https://git.example/{r.replace('#', '/pull/')})" if r.startswith("wx/") else r   # noqa: E731


def test_linked_wraps_keys_and_pull_requests_in_the_sentences_only():
    text = ("ASK (go): Merging wx/api#41 waits for the owner's `go`.\n"
            "WX-3 has waited 3 hours; see `WX-9`, [WX-10](/wx/issues/WX-10), https://x.example/WX-11, "
            "docs/WX-12.md and SHA-256, then WX-3.\n\n"
            "Options:\n- `go`: wx/api#41 merges (recommended)\n- move WX-3 out of `built`: it closes\n\n"
            "If no answer: WX-3 waits.\nReply: move WX-3 out of `built` or `go`.\n\nFor WX-7.\n\n"
            "Asked through Mandately's `ask` tool.")
    assert asks.linked(text, LINK, CHANGE) == (
        "ASK (go): Merging [wx/api#41](https://git.example/wx/api/pull/41) waits for the owner's `go`.\n"
        "[WX-3](/wx/issues/WX-3) has waited 3 hours; see `WX-9`, [WX-10](/wx/issues/WX-10), https://x.example/WX-11, "
        "docs/WX-12.md and SHA-256, then [WX-3](/wx/issues/WX-3).\n\n"
        "Options:\n- `go`: [wx/api#41](https://git.example/wx/api/pull/41) merges (recommended)\n"
        "- move [WX-3](/wx/issues/WX-3) out of `built`: it closes\n\n"
        "If no answer: [WX-3](/wx/issues/WX-3) waits.\nReply: move WX-3 out of `built` or `go`.\n\nFor WX-7.\n\n"
        "Asked through Mandately's `ask` tool.")
    assert asks.linked(text, None, None) == text            # a board with no `link`: plain text, as before
    assert asks.linked(text, LINK, None).count("https://git.example") == 0
    assert asks.linked(asks.linked(text, LINK, CHANGE), LINK, CHANGE) == asks.linked(text, LINK, CHANGE)   # once


def test_stk_4183_linked_leaves_a_fenced_block_as_written():
    """The commands a person pastes stay as written: STK-4183's `gh pr create` got a title of board links."""
    from mandately.core import permits
    block = permits.commands(["git push git@github.com:wx/api.git abc:refs/heads/land/WX-3",
                              "gh pr create --repo wx/api --head land/WX-3 --title 'WX-3: Fix wx/api#41' "
                              "--body 'Lands WX-3 at abc.'"])
    ask = asks.Ask(ref="WX-3", needs="decide", who=[ANN], what="Land abc of WX-3 by hand.", why="WX-3 stays open.",
                   options=[("hold", "nobody lands it")], recommended="hold", if_no_answer="it waits.", details=block)
    text = ask.text()
    assert f"\n\nDetails: \n{block}" in text                 # the fence opens a line, as Markdown reads a fence
    assert asks.linked(text, LINK, CHANGE) == text.replace("WX-3 by", "[WX-3](/wx/issues/WX-3) by").replace(
        "\nWX-3 stays", "\n[WX-3](/wx/issues/WX-3) stays")
    assert asks.raised(text)["replies"] == ["hold"]
    tilde = "~~~~ sh\nWX-3\n~~~\nWX-3\n~~~~\nWX-3"           # closed by its own character, at least as long
    assert asks.linked(tilde, LINK) == "~~~~ sh\nWX-3\n~~~\nWX-3\n~~~~\n[WX-3](/wx/issues/WX-3)"
    assert asks.linked("```WX-3` is code\nWX-3", LINK) == "```WX-3` is code\n[WX-3](/wx/issues/WX-3)"   # no fence
    assert asks.linked("```\nWX-3", LINK) == "```\nWX-3"           # never closed: to the end, as Markdown shows it


def test_a_linked_first_line_still_reads_as_the_ask_it_is():
    ask = asks.Ask(ref="WX-7", needs="go", who=[ANN], what="Merging wx/api#41 waits for the owner's `go`.", why="x",
                   options=[("go", "it merges"), ("hold", "it waits")], recommended="go", if_no_answer="it waits.")
    shown = asks.linked(ask.text(), LINK, CHANGE) + "\n\nPosted by Mandately."
    found = asks.raised(shown)
    assert (found["kind"], found["replies"], found["recommended"]) == ("go", ["go", "hold"], "go")
    assert found["what"].startswith("Merging [wx/api#41]")


def test_the_pages_try_again_posts_the_ask_signed_on_a_connection_no_pass_set_up(pol):
    from mandately.core.events import Event
    b, fake = connect(started_by_an_agent())
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=5))   # records the events
    ask = asks.Ask(ref="WX-7", needs="go", who=[ANN], what="Merging WX-7 waits for the owner's `go`.", why="x",
                   options=[("go", "it merges"), ("hold", "it waits")], recommended="go", if_no_answer="it waits.")
    raised = Event("board", "issue.comment", T0 + timedelta(minutes=6), "WX-7", asks.ASKER, {}, id="again")
    row = asks.turned_away(ask, raised, "test", "refused", T0 + timedelta(minutes=6), led)
    other, fake2 = connect(started_by_an_agent())            # the page's own connection: no pass ever ran on it
    got = watch.retry(row.id, other, pol, led, T0 + timedelta(minutes=7))
    assert got.outcome == "posted"
    (body,) = posts(fake2)
    assert body["content"].endswith("\n\nPosted by Mandately.")
    assert body["content"].startswith("ASK (go): Merging [WX-7](/wexby/issues/WX-7) waits for the owner's `go`.")


def test_an_ask_posted_over_a_connection_no_pass_set_up_is_signed_too(pol):
    """`mand departure` posts its ship ask through the watch's poster on a connection of its own (cli/departure.py):
    the poster signs it as the watch's pass would, so the daily ask is never the one unsigned post."""
    b, fake = connect(started_by_an_agent())
    led = SQLiteLedger()
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=5))   # records the events
    other, fake2 = connect(started_by_an_agent())            # the command's own connection: no pass ever ran on it
    ask = asks.Ask(ref="WX-7", needs="go", who=[ANN], what="Merging WX-7 waits for the owner's `go`.", why="x",
                   options=[("go", "it merges"), ("hold", "it waits")], recommended="go", if_no_answer="it waits.")
    posted, why = watch._post("WX-7", ask.text(), [ANN], other, pol, ask, led)
    assert why is None
    assert posts(fake2)[-1]["content"].endswith("\n\nPosted by Mandately.")
