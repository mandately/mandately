"""A person's Inbox written as text on an issue of theirs (STK-3042 B46), as people.yml `waiting` names it, by
`mand inbox --write`: the board issue a team's standup reads what waits on them from, written only when it changed.
And the Inbox's "waits on you": an issue whose `Waits on:` words name the person. On test_inbox.py's seeded ledger.

And the page the control plane wrote there, ported (STK-3326; cp/steps/needs_you.py:610-689 at ec376dc5 `text`): each
issue key a link, Needs you by move and then by what each row holds, the held keys, Coming to you (a release that would
be refused, work that becomes the person's on a day), an ask issue's question as its title, and the first line's link
to what waits on others. On rows of the operating team's live page (`live`)."""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from mandately.adapters.base import WritesOff
from mandately.cli import inbox, waiting
from mandately.core import asks, needs_you, policy, reactions
from mandately.core import cracks as core_cracks
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from test_inbox import BOT, issue, now, read, route, rules, seeded  # noqa: F401 - fixtures
from test_signin import PEOPLE
from test_words import CONTROL, OWNER
from conftest import FakeBoard


def counts(text: str) -> dict:
    """The header's counts, as a team's standup reads them."""
    return {k.lower(): int(n) for k, n in re.findall(r"(Needs you|Problems|Coming to you|Waiting on others) (\d+)",
                                                     text.split("\n", 1)[0])}


def rows(text: str, section: str) -> list[list[str]]:
    out, cur = [], None
    for line in text.splitlines():
        m = re.match(r"## (.+?) \(\d+\)", line)
        if m:
            cur = m.group(1).split(",")[0].strip().lower()
        elif cur == section and line.startswith("| ") and not line.startswith("|---"):
            cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
            if cells[0] not in ("Move", "Problem", "When"):
                out.append(cells)
    return out


def test_the_text_is_the_inbox_in_the_tables_a_standup_reads(seeded):
    pol, led, at = seeded
    text = waiting.text(read(pol, led, at), pol)
    assert counts(text) == {"needs you": 13, "problems": 2, "coming to you": 0, "waiting on others": 1}
    needs = rows(text, "needs you")
    assert needs[0][:2] == ["Answer", "WX-8"] and needs[0][4] == "WX-13, WX-14"     # what unblocks most first
    moves = {r[1]: r[0] for r in needs}
    assert (moves["WX-10"], moves["WX-22"], moves["WX-17"], moves[CONTROL], moves["WX-21"]) == (
        "Release", "Host session", "Hand-work", "Decide", "Answer")
    assert [r[1] for r in rows(text, "problems")] == ["WX-7", "WX-18"]
    assert text == waiting.text(read(pol, led, at), pol)            # no clock in it: the same Inbox, the same text


def test_an_issue_whose_wait_names_a_person_waits_on_them_in_their_inbox(tmp_path):
    pol = rules(tmp_path)
    from mandately.core.ledger import SQLiteLedger
    led, at = SQLiteLedger(), now()
    issue(pol, led, "WX-30", at, "Pick the carrier", route=route("alone"),
          metadata={"waiting_on": f"{OWNER}: which carrier we use"})
    issue(pol, led, "WX-31", at, "Ship labels", route=route("alone"), metadata={"waiting_on": "bo: the price list"})
    mine = {i["issue"]: i for i in read(pol, led, at)["now"]}
    assert mine["WX-30"]["kind"] == "waits" and "WX-31" not in mine
    assert mine["WX-30"]["sub"] == f"It waits on you: {OWNER}: which carrier we use"
    assert "WX-30" in inbox.shown(pol, led, person=OWNER, control_issue=CONTROL, now=at)
    assert {r[1]: r[0] for r in rows(waiting.text(read(pol, led, at), pol), "needs you")}["WX-30"] == "Hand-work"


class Board(FakeBoard):
    capabilities = frozenset({"issues"})
    def __init__(self, writes=True) -> None:
        self.writes, self.set = writes, []

    def set_description(self, ref, text):
        if not self.writes:
            raise WritesOff("memory", "board")
        self.set.append((ref, text))


def test_write_puts_the_text_on_each_persons_issue_only_when_it_changed(seeded, tmp_path):
    pol, led, at = seeded
    pol.waiting = {OWNER: "WX-99"}
    b = Board()
    assert waiting.write(b, pol, led, at, CONTROL) == ["WX-99"]
    assert b.set[0][0] == "WX-99" and b.set[0][1].startswith("**Needs you 13**")
    assert waiting.write(b, pol, led, at, CONTROL) == [] and len(b.set) == 1      # unchanged: nothing written
    issue(pol, led, "WX-40", at, "New work", route=route("take", "host"))
    assert waiting.write(b, pol, led, at, CONTROL) == ["WX-99"] and len(b.set) == 2
    assert waiting.write(Board(writes=False), pol, led, at, CONTROL) == []


def test_in_the_adopt_wait_the_inbox_write_and_overviews_bar_hold_what_the_watchs_pass_holds(seeded):
    """STK-3765 step 3: with the board's writes on and connections.yml's `board.adopt`, the watch's pass holds every
    write until the owner's `adopt` (lifecycle.yml `writes`, `adopting`), while `mand inbox --write` wrote each
    person's Inbox and the page's header said Rules on and nothing more. Both now ask the pass's own gate (core.writing
    `outside`): the header with its `adopt` banner."""
    from mandately.cli import overview
    from mandately.core import adoption, watch
    from mandately.core import control as core_control
    from mandately.core.policy import Writes
    pol, led, at = seeded
    pol.waiting = {OWNER: "WX-99"}
    b, conns = Board(), {"board": {"writes": True, "adopt": True}}
    res = watch.run_once(pol, led, b, start=at - timedelta(minutes=5), now=at, adopt=True)
    assert adoption.WAITS in res.levers                                     # the watch's pass holds its writes
    assert waiting.write(b, pol, led, at, CONTROL, writes=Writes.every(True), adopt=True) == [] and b.set == []
    bar = overview.header(led, core_control.levers(CONTROL, led), conns, at, control_issue=CONTROL, policy=pol)
    assert [(b["key"], b.get("why")) for b in bar["banners"]] == [("adopt", "writes wait for the owner's adopt")]
    led.set_mark(adoption.MARK, at.isoformat())                             # adopted: the same three write again
    assert adoption.WAITS not in watch.run_once(pol, led, b, start=at, now=at + timedelta(minutes=1), adopt=True).levers
    assert waiting.write(b, pol, led, at, CONTROL, writes=Writes.every(True), adopt=True) == ["WX-99"]
    bar = overview.header(led, core_control.levers(CONTROL, led), conns, at, control_issue=CONTROL, policy=pol)
    assert (bar["badge"], bar["banners"]) == ("Rules on", [])


def test_people_yml_names_the_issue_each_persons_inbox_is_written_to(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / "people.yml").write_text(PEOPLE + f"waiting: {{{OWNER}: wx-99}}\n")
    assert policy.load(d).waiting == {OWNER: "WX-99"}
    for bad, says in ((f"waiting: {{{OWNER}: soon}}\n", f"people.yml: waiting.{OWNER} is an issue's key, such as WX-9"),
                      ("waiting: {nobody: WX-9}\n", "people.yml: waiting.nobody: nobody is no person people.yml "
                                                    "names as the owner or under a right"),
                      ("waiting: [WX-9]\n", "people.yml: `waiting` maps a person to the issue their Inbox is written "
                                            "to as text, such as WX-9")):
        (d / "people.yml").write_text(PEOPLE + bad)
        with pytest.raises(policy.PolicyError) as e:
            policy.load(d)
        assert str(e.value) == says
    (d / "people.yml").write_text(PEOPLE)
    assert policy.load(d).waiting == {}


def test_multica_replaces_an_issues_description():
    from fake_http import WS, board as multica_board
    b, fake = multica_board(writes=True)
    b.set_description("WX-3", "**Needs you 0**")
    assert fake.sent == [("PUT", "/api/issues/WX-3", {"workspace_id": WS}, {"description": "**Needs you 0**"})]
    with pytest.raises(WritesOff):
        multica_board()[0].set_description("WX-3", "x")


# --- the control plane's page, ported (STK-3326) --------------------------------------------------------------------
# Rows of the owner's Inbox text as Mandately wrote it on 2026-11-14 at 16:15Z, on the operating team's board, each on a
# ledger that holds what the live one held for it, its key moved to this board's WX and a person's name to this team's:
# WX-3294's go ask on its own issue WX-3540, the work five issues wait on (one under it, four `after` it); WX-3216's
# ask on the work, which two wait on; the ask issue WX-3533 ("WX-3417 ask: Ship WX-3417 ..."); WX-2618's hand-work for the owner, which two wait on; host-session work
# WX-3280, which one waits on; the releases WX-3064 (no `## Consent` block) and WX-3529 (a block without `visual`,
# `copy` and `check`, which class C needs there, as at the team); WX-2312, whose wait is the owner's from its start
# date, 2026-12-08; and the crack WX-2625. The live page wrote them by holds alone, keys as plain text, "blocks N issues",
# "WX-3417 ask:" in a Hand-work title, WX-2312 among Needs you and "Coming to you 0". The control plane's page
# (cp/steps/needs_you.py:610-689 at ec376dc5) is the expectation.
LIVE = datetime(2026, 11, 14, 16, 15, tzinfo=timezone.utc)
CLASS_C = "C: {name: what users see, start: release, merge: go, ship: ship, depth: accept, autogo_on_check: true}"
GRAFANA = "https://grafana.wexby.example/d/flow"


def link(key: str) -> str:
    """The board's link to an issue, as the Multica connection writes it (adapters/multica.py `link`)."""
    return f"[{key}](/wexby/issues/{key})"


def at(day: str) -> datetime:
    return datetime.fromisoformat(day).replace(tzinfo=timezone.utc)


def live(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / "people.yml").write_text(PEOPLE)
    c = d / "classes.yml"
    c.write_text(c.read_text().replace(CLASS_C, CLASS_C[:-1] + ", consent: [scope, keys, visual, copy, check]}")
                 + "consent_fix: {role: Conductor}\n")
    pol, led = policy.load(d), SQLiteLedger()
    reactions.table_first("filing", led, at("2026-10-01T00:00:00"))    # the filing check ran before each was filed
    go = asks.Ask(ref="WX-3294", needs="go", who=[OWNER, "bo"], what="WX-3294's change is held for your go.",
                  why="The review passed.", options=[("go", "it merges"), ("hold", "it stays held")], recommended="go",
                  if_no_answer="it stays held.")
    outside = asks.Ask(ref="WX-3216", needs="release", who=[OWNER, "bo"],
                       what="WX-3216 waits on an outside party. Should it build now instead?", why="Check 3.",
                       options=[("release", "it builds now"), ("hold", "it waits")], recommended="hold",
                       if_no_answer="it waits on that party.")
    issue(pol, led, "WX-3294", at("2026-11-12T21:13:46"), "Reactions: one rule executor; sendback, runends, hostasks, "
          "the after-lift wake and to_plan become lifecycle rows", impact="D", route=route("alone", klass="D"))
    asks.opened(go, Event("board", "issue.comment", LIVE, "WX-3294", BOT, {}, id="multica:gate-3294"),
                "classes.yml: D.merge", asks.Posted("c-3294", "WX-3540", OWNER), at("2026-11-14T12:00:00"), led)
    issue(pol, led, "WX-3322", LIVE, "Reactions: the rows", parent="WX-3294", route=route("parent", "item"))
    for ref in ("WX-3391", "WX-3325", "WX-3360", "WX-3295"):
        issue(pol, led, ref, LIVE, f"After the reactions {ref}", route=route("alone"), metadata={"after": "WX-3294"})
    issue(pol, led, "WX-3216", at("2026-11-11T23:08:59"), "Mandately: work in flight at adoption: plans, assignments "
          "and metadata taken over (class from STK-3042)", impact="D", route=route("alone", klass="D"))
    asks.opened(outside, Event("board", "checks", LIVE, "WX-3216", BOT, {}, id="checks:outside:WX-3216"),
                "checks.build_waits_on_building@x", None, at("2026-11-14T12:32:12"), led)
    issue(pol, led, "WX-3230", LIVE, "Adoption: plans", parent="WX-3216", route=route("parent", "item"))
    issue(pol, led, "WX-3231", LIVE, "Adoption: assignments", parent="WX-3216", route=route("parent", "item"),
          metadata={"after": "WX-3230"})
    issue(pol, led, "WX-3417", at("2026-11-13T13:11:58"), "Search: one address per page: the www address forwards to the "
          "apex, and the home, About and Support pages name their canonical", impact="D",
          route=route("alone", klass="D"))
    issue(pol, led, "WX-3533", at("2026-11-14T15:46:15"), asks.title(
        "WX-3417", "Ship WX-3417 (the www redirect to the apex domain and the canonicals on home, About and Support)?"),
        route=route("alone", "ask"), parent="WX-3417", assignee=OWNER, assignee_type="person",
        metadata={"ledger_kind": "ask"})
    issue(pol, led, "WX-2618", at("2026-11-03T09:35:16"), "The CLI: mandately and mand, init, the interview, the shadow "
          "week and the control word; 0.1.0 on PyPI and npm", route=route("alone"),
          metadata={"waiting_on": "ann: the 0.1.0 publish and the PyPI upload (WX-2807's rehearsal passed 2026-11-10)"})
    issue(pol, led, "WX-2626", LIVE, "The product", route=route("alone"), metadata={"after": "WX-2616, WX-2618"})
    issue(pol, led, "WX-2625", at("2026-11-03T09:35:17"), "Go-to-market: the write-up, the public operations catalog, "
          "plugin and directory listings, the distribution watch", route=route("alone"))
    issue(pol, led, "WX-2883", LIVE, "The listings", parent="WX-2625", route=route("parent", "item"),
          metadata={"after": "WX-2618"})
    issue(pol, led, "WX-3280", at("2026-11-12T20:49:14"), "Host session: measure the close: the flow comparison again "
          "and a second review", impact="D", route=route("take", "host", klass="D"))
    issue(pol, led, "WX-3281", LIVE, "Retire the old system", impact="D", route=route("alone", klass="D"),
          metadata={"after": "WX-3280"})
    for ref, opened, title, block in (
            ("WX-3064", "2026-11-08T23:58:02", "Follow-ups: Build-along clips and stills from a build's 3D "
                                               "instructions, for Instagram, TikTok and Shorts", None),
            ("WX-3529", "2026-11-14T14:42:23", "API 5xx alert misses the first burst of a new status code (seen in "
                                               "STK-3528)", "scope: wexby/api:monitoring/grafana/\nkeys: none")):
        row = issue(pol, led, ref, at(opened), title, route=route("release"),
                    consent_check={"version": "v1", "missing": [], "comment": None})
        row.consent = {"description": block} if block else {}
        led.put(row)
    issue(pol, led, "WX-2312", at("2026-10-28T10:34:14"), "Azure Startups milestones: read the credit limit on 12-08, "
          "Program Support ticket if not raised by 12-12", impact="D", route=route("alone", klass="D"),
          start_date="2026-12-08",
          metadata={"waiting_on": "2026-12-08, then ann: read the Azure credit limit in the portal (impact D)."})
    crack = core_cracks.Crack("WX-2625", led.get("board:WX-2625").data["title"],
                              "`built` is past its time limit of 3 h, and no person's word moves it",
                              at("2026-11-11T17:44:36"), "late")
    return pol, led, [crack]


def live_text(tmp_path, link=link, **rules) -> str:
    pol, led, cracks = live(tmp_path)
    for k, v in rules.items():
        setattr(pol, k, v)
    return waiting.text(inbox.data(pol, led, person=OWNER, control_issue=CONTROL, now=LIVE), pol, cracks, link)


def test_every_issue_key_the_page_names_is_the_boards_link_and_a_board_without_one_keeps_the_key(tmp_path):
    """cp/steps/needs_you.py:646 `link` on the Issue and Holds columns (:658, :676); here by the board's own `link`."""
    text = live_text(tmp_path)
    needs, coming, cracked = rows(text, "needs you"), rows(text, "coming to you"), rows(text, "cracks")[1:]
    assert [r[1] for r in needs] == [link(k) for k in ("WX-3216", "WX-3540", "WX-3533", "WX-3280", "WX-3064",
                                                       "WX-3529", "WX-2618")]
    assert needs[3][4] == link("WX-3281")
    assert [r[1] for r in coming] == [link("WX-3064"), link("WX-3529"), link("WX-2312")]
    assert cracked == [[link("WX-2625"), "Go-to-market: the write-up, the public …", "`built` is past its time limit "
                        "of 3 h, and no person's word moves it", "Nov 11"]]
    plain = live_text(tmp_path / "plain", link=None)
    assert "](" not in plain and [r[1] for r in rows(plain, "needs you")][:2] == ["WX-3216", "WX-3540"]


def test_needs_you_goes_by_move_then_by_what_each_holds_in_the_order_the_rules_give(tmp_path):
    """cp/steps/needs_you.py:610 NEEDS (Answer, Host session, Release, Decide, Hand-work) and :663 its sort, the most
    held first, as the row shows them (an ask on its own issue holds the work it asks about, :655), then the Inbox's own
    order (WX-3294's ask, whose work five issues wait on, before WX-3533); the order of the moves is people.yml
    `waiting_order`, the control plane's by default. The live page put WX-2618's Hand-work second, between two asks, by
    holds alone."""
    needs = rows(live_text(tmp_path), "needs you")
    assert [(r[0], r[1]) for r in needs] == [
        ("Answer", link("WX-3216")), ("Answer", link("WX-3540")), ("Answer", link("WX-3533")),
        ("Host session", link("WX-3280")), ("Release", link("WX-3064")), ("Release", link("WX-3529")),
        ("Hand-work", link("WX-2618"))]
    first = rows(live_text(tmp_path / "team", link=None, waiting_order=(
        "Release", "Hand-work", "Answer", "Host session", "Decide")), "needs you")
    assert [r[1] for r in first] == ["WX-3064", "WX-3529", "WX-2618", "WX-3216", "WX-3540", "WX-3533", "WX-3280"]


def test_holds_lists_the_issues_each_row_holds_by_key(tmp_path):
    """cp/steps/needs_you.py:658 `held`: every key, by its number, each a link (the control plane cut none). The live
    page wrote "blocks 5 issues"."""
    pol, led, _ = live(tmp_path)
    assert needs_you.waiting_on(pol, led)["WX-3294"] == ["WX-3295", "WX-3322", "WX-3325", "WX-3360", "WX-3391"]
    needs = {r[1]: r for r in rows(live_text(tmp_path / "text"), "needs you")}
    assert needs[link("WX-3216")][4] == f"{link('WX-3230')}, {link('WX-3231')}"
    assert needs[link("WX-2618")][4] == f"{link('WX-2626')}, {link('WX-2883')}"
    assert needs[link("WX-3064")][4] == "" and needs[link("WX-2618")][5] == "Nov 3"


def test_an_ask_issue_is_answered_and_shows_its_question_without_its_key(tmp_path):
    """cp/steps/needs_you.py:627 (an issue assigned to the person is "Answer", "answer the ask") and :648 (its title
    without its `<KEY> ask: `, here core.asks `title`'s own form). The live page wrote "Hand-work | STK-3533 | STK-3417
    ask: Ship STK-3417 (the www … | answer it on the board"."""
    needs = {r[1]: r for r in rows(live_text(tmp_path), "needs you")}
    assert needs[link("WX-3533")][:5] == ["Answer", link("WX-3533"), "Ship WX-3417 (the www redirect to the apex …",
                                          "answer the ask", link("WX-3417")]


def test_an_open_ask_on_its_own_issue_is_listed_once_as_that_issue_with_its_question(tmp_path):
    """cp/steps/needs_you.py:648 and :655: the control plane's row for an ask was its ask issue, with its question as
    the title and the work it asks about under Holds. WX-3294's go ask, posted on its own issue WX-3540, is that row,
    and no row names WX-3294 with its title; an ask with no issue of its own (WX-3216's, posted on the work) keeps the
    work's row. The live page wrote "Answer | STK-3235 | Mandately: a word naming issues said on any …" for
    STK-3235's time limit ask, posted on STK-3441."""
    text = live_text(tmp_path)
    needs = {r[1]: r for r in rows(text, "needs you")}
    assert needs[link("WX-3540")] == ["Answer", link("WX-3540"), "WX-3294's change is held for your go.",
                                      "answer the ask", link("WX-3294"), "Nov 14"]
    assert link("WX-3294") not in needs and "Reactions: one rule executor" not in text
    assert needs[link("WX-3216")][2] == "Mandately: work in flight at adoption …"


def test_coming_to_you_says_before_a_release_why_it_would_be_refused_and_lists_work_that_becomes_yours_on_a_day(
        tmp_path):
    """cp/steps/needs_you.py:664-672 and :685-688: a release whose filing lacks a part (its consent lines among them)
    says so before the word, in the note the word's refusal says (core.engine `release_refused`), and
    work whose wait is the person's from a start date to come (:431-432, :447, read before its wait, :449) is listed on
    that day, off Needs you on the stack's Inbox too (cli/inbox.py `off_needs`), still shown to the person there."""
    text = live_text(tmp_path)
    assert counts(text) == {"needs you": 7, "problems": 0, "coming to you": 3, "waiting on others": 6}
    assert "## Coming to you (3), what becomes yours later\n| When | Issue | Title | Then | Holds | Idle since |\n" in text
    assert rows(text, "coming to you") == [
        ["Before `release`", link("WX-3064"), "Follow-ups: Build-along clips and stills …",
         "Release refused: WX-3064 is filed without its board project, its playbook and the `## Consent` lines "
         "`scope`, `keys`, `visual`, `copy` and `check` that class C needs, which it names before it starts "
         "(selection.yml `filing`). The Conductor is asked to add them; say `release` again once they are there.", "",
         "Nov 8"],
        ["Before `release`", link("WX-3529"), "API 5xx alert misses the first burst of a …",
         "Release refused: WX-3529 is filed without its board project, its playbook and the `## Consent` lines "
         "`visual`, `copy` and `check` that class C needs, which it names before it starts (selection.yml `filing`). "
         "The Conductor is asked to add them; say `release` again once they are there.", "", "Nov 14"],
        ["Dec 8", link("WX-2312"), "Azure Startups milestones: read the credit …",
         "2026-12-08, then ann: read the Azure credit limit in the …", "", "Oct 28"]]
    assert link("WX-2312") not in [r[1] for r in rows(text, "needs you")]
    assert "Coming to you" not in text.split("\n## Coming", 1)[0].split("\n", 1)[1]    # the section after Needs you
    past = live_text(tmp_path / "later", link=None)
    assert past.index("## Coming to you") < past.index("## Cracks")
    pol, led, _ = live(tmp_path / "data")
    found = inbox.data(pol, led, person=OWNER, control_issue=CONTROL, now=LIVE)
    assert "WX-2312" not in [i["issue"] for i in found["now"]]                     # not the owner's now
    assert [(i["kind"], i["issue"], i["coming"]) for i in found["coming"]] == [
        ("waits", "WX-2312", {"day": "2026-12-08",
                              "then": "2026-12-08, then ann: read the Azure credit limit in the portal (impact D)."})]
    assert found["counts"] == {"now": 7, "settles": 6}                               # the Inbox's count: now
    assert inbox.shown(pol, led, person=OWNER, control_issue=CONTROL, now=LIVE)["WX-2312"] == {"waits"}
    on_day = inbox.data(pol, led, person=OWNER, control_issue=CONTROL, now=at("2026-12-08T09:00:00"))
    assert "WX-2312" in [i["issue"] for i in on_day["now"]] and on_day["coming"] == []     # on its day it is his


def test_the_first_line_links_what_waits_on_others_where_the_rules_give_its_address(tmp_path):
    """The control plane's first line named its page for what waits on others (cp/steps/needs_you.py:77 GRAFANA,
    :678); here people.yml `waiting_link`, and nothing without it."""
    first = live_text(tmp_path, waiting_link=GRAFANA).split("\n", 1)[0]
    assert first == ("**Needs you 7** · Problems 0 · Cracks 1 · Coming to you 3 · Waiting on others 6. Mandately "
                     "rewrites this every few minutes; nothing to do on this issue itself. What waits on others: "
                     f"[the dashboard]({GRAFANA}).")
    assert "What waits on others" not in live_text(tmp_path / "none").split("\n", 1)[0]


def test_people_yml_orders_the_moves_and_names_the_page_for_what_waits_on_others(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / "people.yml").write_text(PEOPLE)
    pol = policy.load(d)
    assert pol.waiting_order == ("Answer", "Host session", "Release", "Decide", "Hand-work") and pol.waiting_link is None
    (d / "people.yml").write_text(PEOPLE + "waiting_order: [Release, Answer, Host session, Decide, Hand-work]\n"
                                           f"waiting_link: {GRAFANA}\n")
    pol = policy.load(d)
    assert pol.waiting_order[0] == "Release" and pol.waiting_link == GRAFANA
    order = ("people.yml: `waiting_order` lists each move of the Inbox written as text once, in the order its Needs "
             "you shows them: Answer, Host session, Release, Decide and Hand-work")
    for bad, says in (("waiting_order: [Answer, Release]\n", order),
                      ("waiting_order: [Answer, Answer, Host session, Release, Decide, Hand-work]\n", order),
                      ("waiting_order: [Answer, Host session, Release, Decide, Hand work]\n", order),
                      ("waiting_order: Answer\n", order),
                      ("waiting_link: grafana.wexby.example\n", "people.yml: `waiting_link` is the address of the "
                       "page that shows what waits on others, such as https://grafana.acme.example/d/flow"),
                      ("waiting_link: 'https://x.example/a page'\n", "people.yml: `waiting_link` is the address of "
                       "the page that shows what waits on others, such as https://grafana.acme.example/d/flow")):
        (d / "people.yml").write_text(PEOPLE + bad)
        with pytest.raises(policy.PolicyError) as e:
            policy.load(d)
        assert str(e.value) == says, bad
    assert set(waiting._move(i)[0] for i in read(*seeded_args(tmp_path))["now"]) <= set(policy.WAITING_MOVES)


def seeded_args(tmp_path) -> tuple:
    from test_inbox import seed
    pol, led, at_ = rules(tmp_path / "seeded"), SQLiteLedger(), now()
    seed(pol, led, at_)
    return pol, led, at_


def test_write_links_each_key_through_the_multica_connection(tmp_path):
    """The watch's board connection gives `link` (adapters/multica.py), which the written text uses."""
    from fake_http import board as multica_board
    pol, led, cracks = live(tmp_path)
    pol.waiting = {OWNER: "WX-697"}
    b, fake = multica_board(writes=True)
    assert waiting.write(b, pol, led, LIVE + timedelta(minutes=1), CONTROL) == ["WX-697"]
    put = next(body["description"] for m, p, _, body in fake.sent if (m, p) == ("PUT", "/api/issues/WX-697"))
    assert rows(put, "needs you")[0][:2] == ["Answer", "[WX-3216](/wexby/issues/WX-3216)"]
