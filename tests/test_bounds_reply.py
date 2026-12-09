"""The one-line bounds reply (STK-3464, sweep 3 gap G8): on the merge check's consent ask, `scope +<repo>:<path>` or
`keys +<NAME>` from a person who may release widens the consent of the request at the top of the issue's work, as the
control plane's bounds reply did (cp/intake.py:1875-1915). The reply is on the ledger as the change it is (who, when,
the lines), the merge check reads it as it reads a `## Consent` block, and the same reply from anyone else changes
nothing. Through the watch, against test_merge_check.py's recorded-shape GitHub."""
from __future__ import annotations

from datetime import timedelta

import pytest

from conftest import proposing
from mandately.core import brief, consent, engine, gate, issues, tools
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from fake_http import T0
from test_merge_check import A, ANN, B, Writing, ask_rows, asked, connect, releasers  # noqa: F401  (a fixture)

CY = Actor("cy", "Cy")                  # may release
BEA = Actor("bea", "Bea")               # may say go, not release
CLAUDE = Actor("claude", "Claude", "agent")
KEYS = [{"filename": "src/search.py", "status": "modified", "additions": 1,
         "patch": "@@ -1 +1,2 @@\n x = 1\n+DL_DEPLOY_TOKEN = None"}]


class Lineage(Writing):
    """WX-21 (class C, `scope: wx/api:src/*`, `keys: none`) filed under the request WX-20, which has no consent block;
    `reply` adds a comment by anyone, on WX-21 or another issue."""

    def __init__(self) -> None:
        super().__init__()
        self.said[0].data["parent"] = "WX-20"
        self.said.insert(0, Event("board", "issue.created", T0 - timedelta(minutes=1), "WX-20", ANN,
                                  {"status": "in_progress", "title": "Search, the request"}, id="b:request"))

    def history(self, key: str) -> list[Event]:                  # the board as a session's replay reads it
        return [e for e in self.said if e.ref.upper() == key.upper()]

    def current_run(self, key: str, env) -> None:
        return None

    def propose(self, repo: str, path: str, text: str, **kw) -> dict:
        return {"ref": f"{repo}#30"}

    def reply(self, minutes: float, text: str, who: Actor = CY, issue: str = "WX-21") -> None:
        self.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=minutes), issue, who, {"text": text},
                               id=f"b:{issue}:{minutes}"))


def widened(led) -> list:
    return [t for t in led.transitions("board:WX-20") if t.rule == engine.WIDENED]


def test_a_releasers_scope_reply_widens_the_request_at_the_top_and_the_check_passes_the_path(releasers):
    pol, board, led = releasers, Lineage(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "docs/x.md"])                 # docs/x.md: outside WX-21's `scope: wx/api:src/*`
    asked(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs scope: wx/api:docs/x.md.")
    assert "The reply `scope +wx/api:docs/x.md`, or a `## Consent` block on WX-21 with the line, does it too" in board.posted[0][1]
    assert board.posted[0][1].splitlines()[-1] == "Reply: `widen` or `hold`."    # one word first (STK-3326)
    row, = ask_rows(led)
    assert row.data["rule"] == gate.CONSENT_RULE == engine.CONSENT_ASK

    board.reply(12, "scope +wx/api:docs/x.md")
    asked(pol, led, board, repo, forge, 14)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")      # the consent part passes
    t, = widened(led)                                            # recorded on the request, as the change it is
    assert (t.actor, t.actor_type, t.at, t.verdict) == ("cy", "person", T0 + timedelta(minutes=12), "record")
    assert t.reason == ("cy widened the consent of WX-20 in reply to the merge check's ask on WX-21: "
                        "scope: wx/api:docs/x.md.")
    entry, = led.get("board:WX-20").consent["replies"]
    assert (entry["by"], entry["text"]) == ("cy", "scope: wx/api:docs/x.md")
    assert led.get("board:WX-20").consent.get("comments") is None   # a reply is no block
    assert led.get("board:WX-21").consent.get("replies") is None    # WX-21 reads it from above
    assert engine.consent_of_row(led.get("board:WX-21"), led).covers("wx/api", "docs/x.md")
    top = engine.consent_of_row(led.get("board:WX-20"), led)      # WX-20 bound no path: the reply never narrows it
    assert (top.scope, top.keys) == (None, None) and consent.of_row(led.get("board:WX-20").consent) == top
    assert ask_rows(led)[0].state == "moved"                    # the change no longer waits for it

    board.reply(16, "go", who=ANN)                               # and the class's word merges it
    asked(pol, led, board, repo, forge, 18)
    assert repo.statuses()[-1][:2] == (A, "success")


def test_a_session_reads_the_reply_as_the_merge_check_does(releasers):
    """The reply answers the merge check's ask, which only the watch's ledger holds: a session's replay of the board
    (core.brief `read`) takes it from there, so its brief, `bounds` and `propose` say what the check does, and the
    issue page lists it."""
    pol, board, led = releasers, Lineage(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "docs/x.md"])
    asked(pol, led, board, repo, forge, 10)
    ctx = tools.Context(policy=pol, board=board, repo="wx/api", on=True, forge=proposing(board.propose), ledger=led)
    row, replayed = ctx.read("WX-21")
    assert "Its consent: scope: wx/api:src/*; keys: none." in brief.brief_text("WX-21", None, row, pol, replayed)
    board.reply(12, "scope +wx/api:docs/x.md")
    asked(pol, led, board, repo, forge, 14)

    row, replayed = ctx.read("WX-21")
    said = brief.brief_text("WX-21", None, row, pol, replayed)
    assert "Its consent: scope: wx/api:src/*, wx/api:docs/x.md; keys: none." in said
    assert brief.read(board, "WX-21", pol)[1].get("board:WX-20").consent.get("replies") is None   # no watch, no reply
    assert tools._bounds(ctx, {"issue": "WX-21", "paths": ["docs/x.md"]}).data["paths"][0]["verdict"] == "inside"
    got = tools._propose(ctx, {"issue": "WX-21", "path": "docs/x.md", "text": "x\n", "why": "the page"})
    assert got.data["in_consent"] is True and "outside" not in got.text
    page = issues.page(pol, led, "WX-21")["issue"]["consent"]
    assert page["scope"] == ["wx/api:src/*", "wx/api:docs/x.md"] and page["comments"] == []
    assert page["replies"] == [{"by": "cy", "at": (T0 + timedelta(minutes=12)).isoformat(), "on": "WX-20"}]


def test_a_releasers_keys_reply_widens_the_keys_and_the_check_passes_the_name(releasers):
    pol, board, led = releasers, Lineage(), SQLiteLedger()
    repo, forge = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: KEYS
    asked(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs keys: DL_DEPLOY_TOKEN.")
    assert "The reply `keys +DL_DEPLOY_TOKEN`, or a `## Consent` block on WX-21 with the line, does it too" in board.posted[0][1]
    assert board.posted[0][1].splitlines()[-1] == "Reply: `widen` or `hold`."    # one word first (STK-3326)
    board.reply(12, "**keys +DL_DEPLOY_TOKEN**", who=ANN)
    asked(pol, led, board, repo, forge, 14)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")
    t, = widened(led)
    assert t.actor == "ann" and t.reason.endswith("in reply to the merge check's ask on WX-21: keys: DL_DEPLOY_TOKEN.")
    top = engine.consent_of_row(led.get("board:WX-20"), led)      # WX-20 named no keys: it stays unbound
    assert (top.scope, top.keys) == (None, None)


@pytest.mark.parametrize("who", [BEA, CLAUDE])
def test_the_same_reply_from_anyone_who_may_not_release_widens_nothing(releasers, who):
    pol, board, led = releasers, Lineage(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "docs/x.md"])
    asked(pol, led, board, repo, forge, 10)
    board.reply(12, "scope +wx/api:docs/x.md", who=who)
    asked(pol, led, board, repo, forge, 14)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs scope: wx/api:docs/x.md.")
    assert widened(led) == [] and led.get("board:WX-20").consent == {}
    assert ask_rows(led)[0].state == "open"


def test_a_reply_with_no_consent_ask_open_widens_nothing(releasers):
    """The control plane read a bounds reply only on the issue of an open go ask that named it; elsewhere the
    `## Consent` block is the way."""
    pol, board, led = releasers, Lineage(), SQLiteLedger()
    repo, forge = connect()
    board.reply(5, "scope +wx/api:docs/x.md")                    # before any change asked for it
    asked(pol, led, board, repo, forge, 6)
    repo.push(B, ["src/search.py", "docs/x.md"])
    asked(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (B, "failure", "Outside WX-21's consent: needs scope: wx/api:docs/x.md.")
    assert widened(led) == []


def test_a_reply_on_the_asks_own_issue_widens_the_work_it_asks_about(releasers):
    pol, board, led = releasers, Lineage(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "docs/x.md"])
    asked(pol, led, board, repo, forge, 10)
    board.said.append(Event("board", "issue.created", T0 + timedelta(minutes=10.5), "WX-22", CY,
                            {"status": "todo", "title": "WX-21 ask: consent", "parent": "WX-21",
                             "metadata": {"ledger_kind": "ask"}}, id="b:ask-issue"))
    board.reply(12, "scope +wx/api:docs/x.md", issue="WX-22")
    asked(pol, led, board, repo, forge, 14)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")
    assert [t.actor for t in widened(led)] == ["cy"]


def test_a_block_comment_still_widens_the_issue_itself(releasers):
    pol, board, led = releasers, Lineage(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "docs/x.md"])
    asked(pol, led, board, repo, forge, 10)
    board.reply(12, "## Consent\nscope: wx/api:docs/*", who=ANN)
    asked(pol, led, board, repo, forge, 14)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.") and widened(led) == []


REPLY = {"replies": [{"by": "cy", "text": "scope: wx/api:docs/x.md\nkeys: TOKEN"}]}


@pytest.mark.parametrize("top,want", [
    ({}, (None, None)),                                          # the request bound nothing: it stays unbound
    ({"description": "keys: none"}, (None, ("TOKEN",))),
    ({"description": "scope: wx/api:src/*"}, ((("wx/api", "src/*"), ("wx/api", "docs/x.md")), None)),
])
def test_a_reply_widens_only_the_kinds_the_request_itself_binds(top, want):
    led = SQLiteLedger()
    led.put(Row(id="board:WX-20", kind="request", state="todo", opened=T0, updated=T0, consent={**top, **REPLY}))
    c = engine.consent_of_row(led.get("board:WX-20"), led)
    assert (c.scope, c.keys) == want


def test_a_widening_above_binds_no_kind_a_row_leaves_unbound():
    """A sibling with no `scope:` line of its own stays unbound: the reply adds to what a row binds, never narrows a
    row that bound nothing to the reply's one path."""
    led = SQLiteLedger()
    led.put(Row(id="board:WX-20", kind="request", state="todo", opened=T0, updated=T0, consent=dict(REPLY)))
    led.put(Row(id="board:WX-23", kind="request", state="todo", opened=T0, updated=T0, data={"parent": "WX-20"},
                consent={"description": "keys: none"}))
    c = engine.consent_of_row(led.get("board:WX-23"), led)
    assert (c.scope, c.keys) == (None, ("TOKEN",))


@pytest.mark.parametrize("text,lines", [
    ("scope +acme/api:docs/x.md", "scope: acme/api:docs/x.md"),
    ("`scope +a:b/* +a:c`\nkeys +K1, +K2.\nthanks", "scope: a:b/*\nscope: a:c\nkeys: K1\nkeys: K2"),
    ("scope \\+wx/api:README.md", "scope: wx/api:README.md"),       # the board's editor escapes the `+`
    ("scope: a:b", None), ("go", None), ("keys +none", None), ("thanks\nscope +a:b", None),
    ("scope +not-a-path", None),
])
def test_a_bounds_reply_reads_its_lines_from_the_first(text, lines):
    assert consent.bounds_reply(text) == lines
