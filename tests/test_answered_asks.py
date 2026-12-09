"""STK-3436: an answered ask closes. The control plane's rule (cp/intake.py:173-175): a release, go or ship ask is
answered by its word (`release` or `expedite` for release), a decide or test ask by any reply of a person who may
answer, on the work or on its ask issue. Each instance recorded on the operating team's board on 2026-11-13 is a test
here, its ask and its reply as they were said, through the real Multica connection on recorded-shape responses
(fake_http.py's) and the watch's pass, on rules shaped as that team's: the owner Ann, and Dev, a releaser who
may release, give their go and ship, and answer a decide or test ask as the control plane's releaser did."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.adapters import multica
from mandately.core import asks, engine, intake, policy, tools, watch
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from fake_http import T0, Fake, entry, issue, multica_routes
from test_ask_issues import ASK_MD, Filing, a_pass, started
from test_ask_issues import rules as ask_rules
from test_intake import ANN, BO, ev

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
OWNER = "ann@wexby.example"                 # u-ann on the board: the owner
DEV = "dev@wexby.example"                   # u-dev: a releaser
DECIDES = "  decide: [dev@wexby.example]\n  accept: [dev@wexby.example]\n"


def rules(tmp_path: Path, decides: bool = True) -> policy.PolicySet:
    """The operating team's people.yml in small: every ask goes to the owner, Dev releases, gives their go and ships, and with
    `decides` answers a decide or test ask too (the control plane's releaser: policy/people.json `decide`, `accept`)."""
    d = tmp_path / ".mandately"
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(
        f"owner: [{OWNER}]\nroles:\n  release: [{DEV}]\n  go: [{DEV}]\n  ship: [{DEV}]\n{DECIDES if decides else ''}"
        f"ask_to: {{'*': {OWNER}}}\nagents: [multica-agent:a-claude, mandately@wexby.example]\n")
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + "\nwords:\n  expedite: release\n")
    return policy.load(d)


def ask(kind: str, what: str, replies: list[str], recommended: str) -> str:
    """An agent's ask as the `ask` tool posts it on the work (a mention of the owner first, as on 2026-11-13)."""
    opts = "\n".join(f"- `{r}`: it does {n}" + (" (recommended)" if r == recommended else "")
                     for n, r in enumerate(replies))
    return (f"[@ann](mention://member/u-ann)\n\nASK ({kind}): {what}\nOnly a person may decide it.\n\n"
            f"Options:\n{opts}\n\nIf no answer: it waits.\nReply: " + " or ".join(f"`{r}`" for r in replies) +
            f".\n\n{asks.TOOL_MARK}")


def timeline() -> list[dict]:
    """WX-7: Ann files it, gives it to the agent, and the agent starts it."""
    return [entry("g1", 0, "member", "u-ann", "created"),
            entry("g2", 5, "member", "u-ann", "assignee_changed", details={"to_id": "a-claude", "to_type": "agent"}),
            entry("g3", 10, "agent", "a-claude", "status_changed", details={"from": "todo", "to": "in_progress"})]


def said(eid: str, minutes: float, who: str, text: str, under: str | None = None, edited: bool = False) -> dict:
    """A person's comment on WX-7: `under` the comment it replies to, in its thread."""
    e = entry(eid, minutes, "member", who, content=text)
    if under:
        e["parent_id"] = under
    if edited:
        e["revision"] = 2
    return e


def connect(tl: list[dict], label: str = "impact-d", extra: dict | None = None) -> multica.MulticaBoard:
    def issues(q):
        last = max((multica._ts(e["created_at"]) - T0).total_seconds() / 60 for e in tl)
        return {"issues": [issue("WX-7", last, created=0, labels=[{"name": label}])]}
    fake = Fake({**multica_routes(), "/api/issues": issues, "/api/issues/WX-7/timeline": tl,
                 "/api/issues/WX-7": issue("WX-7", 10, created=0, labels=[{"name": label}]),
                 "/api/issues/id-WX-7": issue("WX-7", 10, created=0, labels=[{"name": label}]),
                 "/api/issues/WX-7/task-runs": [], **(extra or {})})
    return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x", writes=False,
                                transport=fake)


def read(pol, tl: list[dict]) -> SQLiteLedger:
    """The ledger once the watch read `tl`."""
    led = SQLiteLedger()
    watch.run_once(pol, led, connect(tl), start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=90))
    return led


def watched(pol, tl: list[dict]) -> list:
    """The agents' asks on WX-7 once the watch read `tl`, oldest first."""
    return asks.asked("WX-7", read(pol, tl))


# --- the four instances of 2026-11-13 ----------------------------------------------------------------------------------
def test_stk_3371_widen_both_one_of_its_own_replies_from_a_releaser_closes_the_decide_ask(tmp_path):
    """STK-3371: the Conductor's decide ask on the work, to the owner; the releaser replied `widen both` at 07:58, at the top
    of the issue. Cause: the team's people.yml gives the releaser no `decide`, so `may_reply` refused them (the control plane's
    releaser held it); with it, their reply takes one of its replies."""
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=ask(
        "decide", "Widen STK-3371's consent so the page check and the 3D viewer read a cable as one piece too?",
        ["widen both", "widen pdf"], "widen both")), said("g5", 30, "u-dev", "widen both")]
    (row,) = watched(rules(tmp_path), tl)
    assert (row.state, row.data["by"], row.data["word"], row.data["took"]) == ("answered", DEV, "widen both",
                                                                               "widen both")
    (row,) = watched(rules(tmp_path, decides=False), tl)
    assert (row.state, row.closed) == ("open", None)        # a person who may not answer leaves it open


def test_stk_3240_two_decide_asks_each_answered_in_its_own_thread_one_with_a_consent_block(tmp_path):
    """STK-3240: two decide asks on the work, four seconds apart; the releaser replied in each one's thread at 09:08, `widen`
    with a `## Consent` block under the first and `37 too` under the second. Cause: as STK-3371 (no `decide`)."""
    first = ask("decide", "May the change bump the terms to 1.7 and the moderation policy to 1.1?",
                ["widen", "no bump"], "widen")
    second = ask("decide", "Should the terms' \"Build content\" paragraph change with \"Prohibited content\"?",
                 ["37 too", "33 only"], "37 too")
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=first),
                       entry("g5", 20.1, "agent", "a-claude", content=second),
                       said("g6", 30, "u-dev", "widen\n\n## Consent\nscope: wexby:legal-meta.json", under="g4"),
                       said("g7", 30, "u-dev", "37 too", under="g5")]
    rows = watched(rules(tmp_path), tl)
    assert [(r.state, r.data["took"], r.data["reply"]) for r in rows] == [
        ("answered", "widen", "multica:g6"), ("answered", "37 too", "multica:g7")]


def test_a_reply_in_one_asks_thread_answers_that_ask_and_never_an_older_one(tmp_path):
    """Any reply answers a decide ask, so where it was said decides which: in an ask's thread, that ask alone."""
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=ask("decide", "First?", ["a", "b"], "a")),
                       entry("g5", 21, "agent", "a-claude", content=ask("decide", "Second?", ["c", "d"], "c")),
                       said("g6", 30, "u-dev", "## Consent\nscope: wexby:x", under="g5")]
    rows = watched(rules(tmp_path), tl)
    assert [(r.data["what"], r.state, r.data.get("word")) for r in rows] == [
        ("First?", "open", None), ("Second?", "answered", "## Consent")]


def test_stk_3239_a_consent_block_as_a_comment_answers_the_decide_ask_about_consent(tmp_path):
    """STK-3239: the Conductor asked whether to add five paths to the consent (`widen` or `hold`); the releaser answered with
    a `## Consent` comment at 08:02, which takes neither reply. Cause: a decide ask closed only on one of its replies, and
    they held no `decide`. Now any reply of a person who may answer closes it, and the row keeps what he said."""
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=ask(
        "decide", "Add five paths to STK-3239's consent so its one build can merge?", ["widen", "hold"], "widen")),
        said("g5", 30, "u-dev", "## Consent\nscope: wexby:admin/src/lib/api-client.ts\nscope: wexby:api/x.py")]
    (row,) = watched(rules(tmp_path), tl)
    assert (row.state, row.data["took"], row.data["text"], row.data["by"]) == ("answered", None, "## Consent", DEV)


def test_stk_3379_the_consent_comment_answers_the_decide_ask_and_a_later_release_changes_nothing(tmp_path):
    """STK-3379: the Conductor's decide ask to post the consent (`the ## Consent block in details, as a comment` or
    `hold`); the releaser posted the block at 08:49 and said `release` at 08:54 (to Mandately's own release ask, which closed).
    The decide ask stayed open: the same cause as STK-3239."""
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=ask(
        "decide", "Post STK-3379's consent (six paths, keys none) so its two Runner items may start?",
        ["the ## Consent block in details, as a comment", "hold"], "the ## Consent block in details, as a comment")),
        said("g5", 30, "u-dev", "## Consent\nscope: wexby:docs/compliance/content-moderation.md\nkeys: none"),
        said("g6", 35, "u-dev", "release")]
    (row,) = watched(rules(tmp_path), tl)
    assert (row.state, row.data["reply"], row.data["took"]) == ("answered", "multica:g5", None)


def test_an_answer_in_own_words_is_for_the_agent_to_read_and_one_of_its_replies_is_a_word(tmp_path):
    """The run a comment starts ends at once when the comment was a word Mandately reads (core.engine `word_said`, cli
    wake): an answer that took one of the ask's replies is one; an answer in the person's own words closes the ask
    and is for the agent to read, as the control plane woke the asker on any answer but a bare command."""
    pol = rules(tmp_path)
    body = ask("decide", "Widen the consent?", ["widen", "hold"], "widen")
    for reply, word in (("widen", ("widen", DEV)), ("## Consent\nscope: wexby:api/x.py", None)):
        led = read(pol, timeline() + [entry("g4", 20, "agent", "a-claude", content=body), said("g5", 30, "u-dev", reply)])
        assert asks.asked("WX-7", led)[0].state == "answered"
        assert engine.word_said("WX-7", "multica:g5", pol, led) == word, reply


# --- what leaves it open ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("reply, edited", [
    ("widen", True),                                    # an edited comment: someone may have changed another's words
    ("why not move evals to azure ?", False),           # a question back (the control plane's asks_back, STK-796)
    ("/note read it, deciding tomorrow", False),        # a note answers nothing
])
def test_an_edited_comment_a_question_back_or_a_note_leaves_a_decide_ask_open(tmp_path, reply, edited):
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=ask("decide", "Widen?", ["widen", "no"], "widen")),
                       said("g5", 30, "u-ann", reply, edited=edited)]
    (row,) = watched(rules(tmp_path), tl)
    assert (row.state, row.closed) == ("open", None)


def test_a_test_ask_closes_on_any_reply_of_a_person_who_may_accept(tmp_path):
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=ask("test", "Does the page read well on a phone?",
                                                                        ["ok", "not yet"], "ok")),
                       said("g5", 30, "u-dev", "looks right on my phone, ship it")]
    (row,) = watched(rules(tmp_path), tl)
    assert (row.state, row.data["by"], row.data["took"]) == ("answered", DEV, None)
    (row,) = watched(rules(tmp_path, decides=False), tl)
    assert row.state == "open"                          # without `accept`, Dev may not answer it


def test_a_word_ask_closes_on_its_word_a_teams_own_word_for_it_too_and_never_on_prose(tmp_path):
    """A release ask is answered by its word: `release`, or `expedite`, the team's word for it (cp/intake.py:174
    SEED_WORDS), never by prose that takes none of its replies."""
    body = ask("release", "Release WX-7 again?", ["release now", "hold"], "release now")
    for reply, state, word in (("expedite", "answered", "release"), ("release", "answered", "release"),
                               ("release now", "answered", "release now"), ("sounds good to me", "open", None)):
        tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=body), said("g5", 30, "u-dev", reply)]
        (row,) = watched(rules(tmp_path), tl)
        assert (row.state, row.data.get("word")) == (state, word), reply


# --- Mandately's own ask, answered on its ask issue --------------------------------------------------------------------
def test_mandatelys_release_ask_answered_by_expedite_on_its_ask_issue_releases_the_work(tmp_path):
    """Mandately's own release ask (core.asks `reply`, `answered`), posted on its ask issue: the team's `expedite` said
    there answers it, and the word counts for the work (core.engine `_for`)."""
    pol = ask_rules(tmp_path, more="\nwords:\n  expedite: release\n")
    board, led = Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (child,) = board.filed
    board.held.append(ev("issue.comment", 5, child["key"], "a9", Actor(BO, "bo", "person"), text="expedite",
                         parent="WX-1", metadata=ASK_MD, title=child["title"]))
    a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["word"], row.data["by"]) == ("answered", "release", BO)
    assert [(t.rule, t.verdict, t.actor) for t in led.transitions("board:WX-1") if "said on WX-30" in (t.reason or "")
            ] == [("command.release", "proceed", BO)]     # the word counts for the work, as said there
    assert intake.released(led.get("board:WX-1"), pol, led) and ANN in row.data["who"]


def briefed(pol, board) -> dict:
    """What the `brief` tool tells an agent's run on WX-7, which has the board and no watch ledger."""
    brief = next(t for t in tools.TOOLS if t.name == "brief")
    got = brief.run(tools.Context(policy=pol, board=board, env={}, repo="wexby/api", on=True), {"issue": "WX-7"})
    assert not got.error, got.text
    return got.data


# --- a word on the ask issue, read where the watch's ledger is not at hand ----------------------------------------------
def test_stk_3432_a_release_on_the_ask_issue_releases_the_work_in_an_agents_brief(tmp_path):
    """STK-3432: the release asks on its ask issues STK-3434 and STK-3445 closed on the owner's `release` there, and the
    Conductor's `brief` and `plan` still read STK-3432 as not released. Cause: an agent's run has no watch ledger, and
    `brief.read` replayed only the ask issues the ledger names, so the word on the ask issue never reached the work.
    Now it also replays the ask issues the board lists under the work (the connection's `children`)."""
    child = {**issue("WX-31", 40, created=20, metadata={"ledger_kind": "ask"}), "parent_issue_id": "id-WX-7",
             "title": "WX-7 ask: WX-7 was proposed for release by delegation, and the Reviewer objected."}
    other = {**issue("WX-32", 40, created=20, metadata={"ledger_kind": "build"}), "parent_issue_id": "id-WX-7"}
    words = [entry("h1", 20, "member", "u-mand", "created"), entry("h2", 30, "member", "u-ann", content="release")]
    extra = {"/api/issues/WX-7/children": {"stages": [], "total": 2, "unstaged": [child, other]},
             "/api/issues/WX-31": child, "/api/issues/WX-31/timeline": words, "/api/issues/WX-31/task-runs": []}
    pol = rules(tmp_path)
    b = connect(timeline()[:1], label="impact-c", extra=extra)
    assert briefed(pol, b)["waits_for"] is None
    alone = connect(timeline()[:1], label="impact-c", extra={**extra, "/api/issues/WX-7/children": []})
    assert briefed(pol, alone)["waits_for"] == "release"     # no ask issue under it: no word for it
    assert b.children("WX-7")[0] == {"key": "WX-31", "title": child["title"], "metadata": {"ledger_kind": "ask"}}
    assert alone.children("WX-404") == []                   # a board without the issue lists nothing
