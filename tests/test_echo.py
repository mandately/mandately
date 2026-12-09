"""STK-3235: a word that names issues said on any issue reaches the agents' tools (`brief`, `plan`); STK-4058: so does a
word given on the stack's page.

The watch copies `release A B` said on a third issue to A and B (core.engine `_forward`), but the tools
replay the board, not its ledger (core.brief `read`): the issue, its ancestors and the control issue, never a third
issue the board offers no search for. So the watch echoes the word on each issue it names, once (core.echo), and the
replay reads the echo as the watch's copy, only from the account the watch posts as and only unedited. A word given on
the page is on the watch's ledger alone (UI12), so the watch echoes it on the issue it was given on, and the replay reads
that echo as the page word itself, under its own event id (STK-4049, STK-3064: `plan` refused work released on the page).

End to end on test_tools_see_releases' Multica-shaped board, through the real Multica connection, the watch's pass and
the MCP server, so the replay reads exactly what the watch posts."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

import test_plan_dispatch as tpd
from mandately.core import brief as core_brief
from mandately.core import control, echo, watch, words
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_tools_see_releases import (ANN, DEV, MAND, BUILDER, MEMBERS, Board, brief, plan, pol, reg,  # noqa: F401
                                     request, rules, tokens)

PREFIX = next(iter(Board().issues)).split("-")[0]       # the example board's issue prefix
SEVEN, REQUEST, THIRD, CONTROL = (f"{PREFIX}-{n}" for n in (7, 31, 32, 1))
DEV_ID = next(m["email"] for m in MEMBERS if m["user_id"] == DEV[1]).lower()   # as the rules name Dev
ECHOED, PENDING = "echo.posted", "echo:"     # core.echo's rule and marks, named here so main fails on what it does
TEXT = "Said on {on} for {key}: `{word}`, by {by} at {at} (comment {comment})."     # core.echo TEXT's first line


@pytest.fixture
def b() -> Board:
    """The control issue (1), issue 7 (class C: a person releases it), the request 31 (class D: the Reviewer's agree or
    a person's `release`) and 32, a third issue where Ann says the word for the other two."""
    board = Board()
    board.file("Mandately control", "Mandately's control issue.", {}, ANN, key=CONTROL, status="todo")
    request(board)
    board.file("Weekly planning", "Where the week's work is released.", {}, ANN, status="todo")
    return board


def pass_(pol, reg, b: Board, led: SQLiteLedger, writes: bool = True, first: bool = False) -> watch.PassResult:
    b.tick()
    return watch.run_once(pol, led, tpd.connect(b, "mul_mand", writes),
                          start=T0 - timedelta(minutes=5) if first else None, now=T0 + timedelta(minutes=b.clock),
                          roles=reg, control_issue=CONTROL)


def echoes(b: Board, key: str) -> list[dict]:
    return [e for e in b.timelines[key] if str(e.get("content", "")).startswith("Said on ")]


def posts(b: Board) -> list[tuple[str, dict]]:
    """Every comment the watch posted that is an echo: (its issue's path, the body sent)."""
    return [(p, d) for m, p, _, d in b.sent if m == "POST" and p.endswith("/comments")
            and str(d.get("content", "")).startswith("Said on ")]


def waits(pol, reg, b: Board, key: str) -> str | None:
    """What the issue waits for in the Builder's brief, read from the board alone (no ledger), as an agent's run reads
    it."""
    return brief(pol, reg, b, key, control=CONTROL)["structuredContent"]["waits_for"]


def test_a_word_naming_issues_said_on_a_third_issue_is_echoed_once_on_each_and_the_tools_read_it(pol, reg, b):
    led = SQLiteLedger()
    assert waits(pol, reg, b, SEVEN) == "release" and waits(pol, reg, b, REQUEST) == "release"
    b.say(THIRD, f"release [{SEVEN}](mention://issue/id-{SEVEN}) {REQUEST}")
    pass_(pol, reg, b, led, first=True)
    for key in (SEVEN, REQUEST):
        (posted,) = echoes(b, key)
        assert posted["actor_id"] == "u-mand"                # the account the watch posts as
        first = posted["content"].splitlines()[0]
        assert first.startswith(f"Said on {THIRD} for {key}: `release`, by {tpd.ANN} at ")
        assert "mention://" not in posted["content"]          # it mentions nobody
        assert ECHOED in [t.rule for t in led.transitions(f"board:{key}")]
    assert echoes(b, THIRD) == [] and echoes(b, CONTROL) == []
    sent = posts(b)
    assert len(sent) == 2 and all(d["suppress_agent_ids"] for _, d in sent)   # every agent suppressed: wakes nobody

    pass_(pol, reg, b, led)                                 # the watch reads its own echoes, and posts none again
    pass_(pol, reg, b, led)
    assert len(posts(b)) == 2
    for key in (SEVEN, REQUEST):                           # the echo is no word of its own on the watch's ledger
        said = [t for t in led.transitions(f"board:{key}") if t.rule.startswith("command.")]
        assert [(t.actor, t.verdict) for t in said] == [(tpd.ANN, "proceed")], said
        assert waits(pol, reg, b, key) is None, key
    r = plan(pol, reg, b, SEVEN, tpd.ITEMS[:1], control=CONTROL)
    assert not r["isError"], tpd.text(r)
    (item,) = r["structuredContent"]["filed"]
    assert waits(pol, reg, b, item) is None


def _echo_text(b: Board, word: str = "release", key: str = SEVEN) -> str:
    """The echo the watch would post for Ann's latest comment on the third issue, as its text."""
    said = [e for e in b.timelines[THIRD] if e.get("content")][-1]
    when = datetime.fromisoformat(said["created_at"].replace("Z", "+00:00"))
    return TEXT.format(on=THIRD, key=key, word=word, by=tpd.ANN, at=when.isoformat(), comment=f"multica:{said['id']}")


@pytest.mark.parametrize("by", [ANN, DEV, BUILDER], ids=["Ann, who holds release", "a person", "an agent"])
def test_the_echos_text_from_anyone_but_the_watchs_account_counts_for_nothing(pol, reg, b, by):
    b.say(THIRD, "hold: not this week")                   # a comment to point at, no word for issue 7
    b.say(SEVEN, _echo_text(b), by)
    assert waits(pol, reg, b, SEVEN) == "release"
    r = plan(pol, reg, b, SEVEN, tpd.ITEMS[:1], control=CONTROL)
    assert r["isError"] and "is not released yet" in tpd.text(r)
    b.say(SEVEN, _echo_text(b), MAND)                      # the same text from the watch's account counts
    assert waits(pol, reg, b, SEVEN) is None


def test_an_edited_echo_counts_for_nothing(pol, reg, b):
    b.say(THIRD, "hold: not this week")
    b.say(SEVEN, _echo_text(b), MAND)
    assert waits(pol, reg, b, SEVEN) is None               # the watch's account, unedited: it counts
    b.timelines[SEVEN][-1]["revision"] = 2                 # changed after it was posted
    assert waits(pol, reg, b, SEVEN) == "release"


def test_an_echo_for_another_issue_or_a_person_without_the_right_counts_for_nothing(pol, reg, b):
    b.say(THIRD, "hold: not this week")
    b.say(SEVEN, _echo_text(b, key=REQUEST), MAND)          # on issue 7, but said for 31
    assert waits(pol, reg, b, SEVEN) == "release"
    b.say(SEVEN, _echo_text(b).replace(tpd.ANN, DEV_ID), MAND)     # Dev holds no `release`
    assert waits(pol, reg, b, SEVEN) == "release"
    b.say(SEVEN, _echo_text(b), MAND)                      # Ann's, for issue 7: it counts
    assert waits(pol, reg, b, SEVEN) is None


def test_with_writes_off_nothing_is_posted_and_nothing_waits_to_be(pol, reg, b):
    led = SQLiteLedger()
    b.say(THIRD, f"release {SEVEN} {REQUEST}")
    pass_(pol, reg, b, led, writes=False, first=True)
    assert posts(b) == [] and echoes(b, SEVEN) == [] and led.marks(PENDING) == {}
    copied = [t.actor for t in led.transitions(f"board:{SEVEN}") if t.rule == "command.release"]
    assert copied == [tpd.ANN]                              # the watch still copies the word
    pass_(pol, reg, b, led)                                 # writes on later: the word was not this pass's
    assert posts(b) == []
    b.say(THIRD, f"release {REQUEST}")                         # a word said with writes on is echoed
    pass_(pol, reg, b, led)
    assert [p for p, _ in posts(b)] == [f"/api/issues/{REQUEST}/comments"]


def test_a_hold_said_later_on_a_third_issue_reads_as_on_hold(pol, reg, b):
    led = SQLiteLedger()
    b.say(THIRD, f"release {SEVEN}")
    pass_(pol, reg, b, led, first=True)
    assert waits(pol, reg, b, SEVEN) is None
    b.say(THIRD, f"hold {SEVEN}: the api is moving")
    pass_(pol, reg, b, led)
    assert len(echoes(b, SEVEN)) == 2
    got = brief(pol, reg, b, SEVEN, control=CONTROL)
    assert got["structuredContent"]["hold_by"] == tpd.ANN and "It is on hold" in tpd.text(got)
    r = plan(pol, reg, b, SEVEN, tpd.ITEMS[:1], control=CONTROL)
    assert r["isError"] and "on hold" in tpd.text(r)


def test_no_echo_for_a_word_on_the_control_issue_on_the_named_issue_or_one_the_engine_refused(pol, reg, b):
    led = SQLiteLedger()
    b.say(CONTROL, f"release {SEVEN}")                          # said_for reads it there already
    b.say(REQUEST, f"release {REQUEST}")                         # on the issue it names
    b.say(THIRD, f"release {REQUEST}", DEV)                    # Dev holds no `release`: refused
    pass_(pol, reg, b, led, first=True)
    assert posts(b) == []
    b.say(THIRD, f"release {REQUEST}")                         # Ann's, on a third issue: echoed
    pass_(pol, reg, b, led)
    assert [p for p, _ in posts(b)] == [f"/api/issues/{REQUEST}/comments"]


def test_an_echo_the_board_refused_is_posted_on_the_next_pass_once(pol, reg, b, monkeypatch):
    led = SQLiteLedger()
    b.say(THIRD, f"release {SEVEN}")
    write = Board._write

    def refuse(self, method, parts, data, by):
        if parts[3:4] == ["comments"] and str(data.get("content", "")).startswith("Said on "):
            raise RuntimeError("the board is down")
        return write(self, method, parts, data, by)
    monkeypatch.setattr(Board, "_write", refuse)
    res = pass_(pol, reg, b, led, first=True)
    assert echoes(b, SEVEN) == [] and any(u.startswith(f"{SEVEN}: ") for u in res.unfiled)
    assert len(led.marks(PENDING)) == 1
    monkeypatch.setattr(Board, "_write", write)
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert len(echoes(b, SEVEN)) == 1 and led.marks(PENDING) == {}
    assert waits(pol, reg, b, SEVEN) is None


# --- a word given on the stack's page (STK-4058) ---------------------------------------------------------------------
PAGE_TEXT = "Said on the page for {key}: `{word}`, by {by} at {at} (comment {comment})."     # core.echo's, on the page


def on_page(b: Board, led: SQLiteLedger, key: str, text: str, actor: str = tpd.ANN) -> words.Said:
    """The word given on the stack's page at the board's next minute (core.words `say`), as the page keeps it."""
    b.tick()
    return words.say(led, actor, "Ann", key, text, at=T0 + timedelta(minutes=b.clock))


def history(b: Board, key: str) -> list:
    return list(tpd.connect(b, "mul_builder").history(key))


def test_a_release_given_on_the_page_is_echoed_once_on_its_issue_and_the_tools_read_it_released(pol, reg, b):
    led = SQLiteLedger()
    pass_(pol, reg, b, led, first=True)                     # the watch has read the issues: the page takes a word
    said = on_page(b, led, SEVEN, "release")
    assert waits(pol, reg, b, SEVEN) == "release"           # a page word alone: the board has nothing of it
    pass_(pol, reg, b, led)
    (posted,) = echoes(b, SEVEN)
    assert posted["actor_id"] == "u-mand" and "mention://" not in posted["content"]
    assert posted["content"].splitlines()[0] == PAGE_TEXT.format(key=SEVEN, word="release", by=tpd.ANN,
                                                                 at=said.at.isoformat(), comment=f"ui:{said.id}")
    assert [d["suppress_agent_ids"] != [] for _, d in posts(b)] == [True]     # it wakes nobody
    assert [t.event for t in led.transitions(f"board:{SEVEN}") if t.rule == ECHOED] == [f"ui:{said.id}#echo:{SEVEN}"]
    pass_(pol, reg, b, led)                                 # the watch reads its echo, and posts none again
    pass_(pol, reg, b, led)
    assert len(posts(b)) == 1
    assert [(t.event, t.verdict) for t in led.transitions(f"board:{SEVEN}") if t.rule == "command.release"] == \
        [(f"ui:{said.id}", "proceed")]                       # the echo is no word of its own on the watch's ledger
    row, replayed = core_brief.read(tpd.connect(b, "mul_builder"), SEVEN, pol, reg)    # the board alone, no ledger
    (t,) = [t for t in replayed.transitions(row.id) if t.rule == "command.release"]
    assert (t.event, t.actor, t.at, t.verdict, words.came_from(t)) == (f"ui:{said.id}", tpd.ANN, said.at, "proceed",
                                                                        "ui")
    assert waits(pol, reg, b, SEVEN) is None


@pytest.mark.parametrize("on", ["its issue", "the control issue"])
def test_stk_4144_a_release_given_on_the_page_binds_its_block_past_a_later_edit_of_the_description(pol, reg, b, on):
    """STK-4144, released on the stack's page: the page posts nothing on the board, so no answer carried the bound
    block's digest, and once its description was edited after the start, the brief from the board alone took its block
    off (core.brief `dated`). The page word's echo, on its issue or on the control issue, now names the issue and the
    bound block with its digest (core.intake `bound_text`), and the brief keeps it."""
    led = SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    on_page(b, led, SEVEN, "release") if on == "its issue" else on_page(b, led, CONTROL, f"release {SEVEN}")
    pass_(pol, reg, b, led)
    (posted,) = echoes(b, SEVEN if on == "its issue" else CONTROL)
    assert f"\n\nConsent at release of {SEVEN} (sha256 `" in posted["content"]
    assert ":\n- scope: wexby/api:src/*\n- keys: none" in posted["content"]
    (said,) = [e for e in history(b, SEVEN if on == "its issue" else CONTROL)
               if str(e.data.get("text", "")).startswith("Said on ")]
    assert echo.posted(said, pol).rest == ""                # the bound block is no part of the word
    b.move(SEVEN, "in_progress", BUILDER)
    b.issues[SEVEN]["description"] = "Move the login page, both forms.\n\n## Consent\n" + tpd.CONSENT + "\n"
    b._log(SEVEN, BUILDER, "description_updated")
    got = brief(pol, reg, b, SEVEN, control=CONTROL)["structuredContent"]["consent"]["scope"]
    assert got == ["wexby/api:src/*"]


def test_the_page_word_read_from_the_ledger_and_from_its_echo_is_recorded_once(pol, reg, b):
    led = SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    said = on_page(b, led, SEVEN, "release")
    pass_(pol, reg, b, led)
    assert len(echoes(b, SEVEN)) == 1
    _, replayed = core_brief.read(tpd.connect(b, "mul_builder"), SEVEN, pol, reg, ledger=led)  # page_words and echo
    assert [t.event for t in replayed.transitions(f"board:{SEVEN}") if t.rule == "command.release"] == \
        [f"ui:{said.id}"]
    events = history(b, SEVEN)                              # the echo twice over, or with the word itself: once
    page = echo.posted(next(e for e in events if str(e.data.get("text", "")).startswith("Said on ")), pol).said()
    assert [e.id for e in echo.unfolded([*events, page], pol)].count(page.id) == 1
    assert [e.id for e in echo.unfolded([*events, *events], pol)].count(page.id) == 1


def test_plan_on_a_request_released_on_the_page_plans_it_with_no_ledger_at_hand(pol, reg, b):
    led = SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    r = plan(pol, reg, b, REQUEST, tpd.ITEMS[:1], control=CONTROL)
    assert r["isError"] and "is not released yet" in tpd.text(r)
    on_page(b, led, REQUEST, "release")
    pass_(pol, reg, b, led)
    assert echoes(b, REQUEST) and [c for c in b.timelines[REQUEST] if c.get("content") == "release"] == []
    r = plan(pol, reg, b, REQUEST, tpd.ITEMS[:1], control=CONTROL)
    assert not r["isError"], tpd.text(r)
    (item,) = r["structuredContent"]["filed"]
    assert waits(pol, reg, b, item) is None


def test_a_hold_given_on_the_page_after_a_release_reads_as_on_hold(pol, reg, b):
    led = SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    on_page(b, led, SEVEN, "release")
    pass_(pol, reg, b, led)
    on_page(b, led, SEVEN, "hold: the api is moving")
    pass_(pol, reg, b, led)
    assert [e["content"].split("`")[1] for e in echoes(b, SEVEN)] == ["release", "hold: the api is moving"]
    got = brief(pol, reg, b, SEVEN, control=CONTROL)
    assert got["structuredContent"]["hold_by"] == tpd.ANN and "It is on hold" in tpd.text(got)
    r = plan(pol, reg, b, SEVEN, tpd.ITEMS[:1], control=CONTROL)
    assert r["isError"] and "on hold" in tpd.text(r)


def test_words_given_on_the_page_on_the_control_issue_are_echoed_there_and_read_as_the_watch_reads_them(pol, reg, b):
    """A lever word, read from the control issue's replay (`mand brief`'s hook reads `watch` there, cli/check.py), and
    a word for an issue said there, read through `said_for`."""
    led = SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    on_page(b, led, CONTROL, "pause")
    on_page(b, led, CONTROL, f"release {SEVEN}")
    pass_(pol, reg, b, led)
    assert [e["content"].split("`")[1] for e in echoes(b, CONTROL)] == ["pause", f"release {SEVEN}"]
    assert echoes(b, SEVEN) == []                           # said for it on the control issue: said_for reads it there
    assert control.levers(CONTROL, led).mode == "pause"
    replayed = core_brief.replay(history(b, CONTROL), pol, reg, control_issue=CONTROL)
    assert control.levers(CONTROL, replayed).mode == "pause"
    assert waits(pol, reg, b, SEVEN) is None


def test_a_page_echo_from_anyone_but_the_watchs_account_or_under_a_board_comments_id_counts_for_nothing(pol, reg, b):
    def page(n: int) -> str:
        return PAGE_TEXT.format(key=SEVEN, word="release", by=tpd.ANN, at=(T0 + timedelta(minutes=30)).isoformat(),
                                comment=f"ui:{n:016x}")
    for n, by in enumerate((ANN, DEV, BUILDER)):
        b.say(SEVEN, page(n), by)
    b.say(SEVEN, page(3).replace("ui:", "multica:"), MAND)                  # no page word's id
    b.say(SEVEN, page(4).replace(f"for {SEVEN}", f"for {REQUEST}"), MAND)    # for another issue
    assert waits(pol, reg, b, SEVEN) == "release"
    b.say(SEVEN, page(5).replace(tpd.ANN, DEV_ID), MAND)    # Dev holds no `release`: the engine refuses it
    assert waits(pol, reg, b, SEVEN) == "release"
    b.say(SEVEN, page(6), MAND)                             # the watch's account, a page word's id: it counts
    assert waits(pol, reg, b, SEVEN) is None


def test_no_echo_for_a_page_word_the_engine_refused_or_with_writes_off(pol, reg, b):
    led = SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    on_page(b, led, CONTROL, "stop", actor=DEV_ID)          # a right taken away after the page's check
    pass_(pol, reg, b, led)
    assert posts(b) == []
    on_page(b, led, SEVEN, "release")
    pass_(pol, reg, b, led, writes=False)
    assert posts(b) == [] and led.marks(PENDING) == {}
    assert [t.verdict for t in led.transitions(f"board:{SEVEN}") if t.rule == "command.release"] == ["proceed"]


def test_a_page_word_of_more_than_one_line_reads_back_whole_from_its_echo(pol):
    """A note on later lines, or the consent block and values a confirmed draft carries (core.plans `confirm_text`), is
    quoted under the echo's first line, where no reader takes it for a heading, and reads back as given."""
    given = "release\n\n## Consent\nscope: wexby/api:src/*\nkeys: none\n\n## Draft confirmed\nkind: defect"
    e = echo.Echo(SEVEN, echo.PAGE, "release", tpd.ANN, T0, "ui:0123456789abcdef", given.split("\n", 1)[1])
    text = e.text() + "\n\nPosted by Mandately."             # as the Multica connection posts it
    assert [ln for ln in text.splitlines() if ln.startswith("#")] == []
    got = echo.posted(Event("board", "issue.comment", T0, SEVEN, Actor("mandately@wexby.example", "Mandately", "person"),
                            {"text": text, "edited": False}, id="multica:c-1"), pol)
    assert got == e and got.said().data["text"] == given and got.said().id == "ui:0123456789abcdef"
