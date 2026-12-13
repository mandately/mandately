"""Now > Inbox (ui/src/screens/inbox/, cli/inbox.py): its tests, its place in the menu and its rows of the headless check
(cli/page.py)."""
from __future__ import annotations

import datetime
import threading

import pytest

from mandately.cli import admin
from mandately.core.ledger import SQLiteLedger
from stack_page import (OWNER, SCHEMES, WIDTHS, _Frames, _history_pass, _listed, _shots, show_all,  # noqa: F401 - fixtures
                        _slug, _team_rules, _word, made_weeks, pinned, scenario, scenario_files)
from screens.held import say_under_a_read
from test_overview import seed
from test_signin import ENV, _signed_in, _view, call, current, multica, repo, sign_in  # noqa: F401 - fixtures
from test_words import Quiet, team  # noqa: F401 - the stack's page over a team with a control issue (test_reads')
import test_inbox as seeded  # tests/test_inbox.py: `seed`, one of every kind of item

PLACES = {"area:inbox": ("Now", "Inbox", 20, 10)}
FRAMED = {"area:inbox": ("Inbox", _listed("Inbox"))}
FRAMED_AT = {"area:inbox": 20}


# --- Now > Inbox (STK-3714, the canvas's AppInbox; UI2, UI5, UI12) ---------------------------------------------------
# The screen over what waits for a person as the watch keeps it (tests/test_reads.py `make_inbox`), in each of the
# board's five scenarios: ranked, every row naming its rule and file, each reply a button through the word pattern,
# kept on the ledger as the person and refused for one without the right, and its three groups counted.
@pytest.fixture
def inbox(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over `make_inbox`'s scenario `request.param` (Five wait when not given), signed in as Ann (the
    owner), or as Cara (no right) for Read only; in the Watch week Ann said `watch` on the control issue first."""
    from test_reads import INBOX_CONNECTIONS, INBOX_STEPS, PINNED, make_inbox
    name = getattr(request, "param", INBOX_STEPS[0])
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": INBOX_CONNECTIONS})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        _, last = make_inbox(work, led, name, PINNED)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name = state / "ledger.db", work / ".mandately", name
    srv.token = "tok-cara" if name == "Read only" else "tok-ann"
    pinned(srv, last)                                   # read at the replay's clock, ticking: never across a midnight
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if name == "Watch week":
        _word(srv, sign_in(srv, "tok-ann")[0], "watch")
    else:
        _history_pass(srv)                              # the watch read the board just now
    yield srv
    srv.shutdown()
    srv.server_close()


def _inbox(srv, token=None) -> dict:
    """The Inbox's reads as one: what waits for you and what settles on its own, each its own read (STK-5472)."""
    h, out = sign_in(srv, token or srv.token)[0], {}
    for route in ("/api/inbox-settles", "/api/inbox"):
        status, _, data = current(srv, route, headers=h)
        assert status == 200, data
        out.update(data)
    return out


INBOX_KINDS = ["Problem", "Your go", "Ask", "Step", "Release", "Release", "Release", "Ship"]    # Five wait, ranked
INBOX_SEEN = {  # what each board scenario shows above or in place of the list, by its element and its words
    "Five wait": ("[data-batch] .need-x", "WX-701, WX-702, WX-703: each confirmed by the Planner's draft."),
    "Nothing waits": ("[data-in-clear-line]", "2 items settle on their own. None needs you."),
    "Watch week": ("[data-in-watch]", "It is your watch week, so Mandately posts nothing. 8 asks would have reached "
                                      "you; each stays here, unposted, until rules are on."),
    "Read only": ("[data-in-read-only]", "You hold no right in people.yml, so every reply is read only. Each item names "
                                         "whom it asks."),
    "An unposted ask": ("[data-in-unposted]", "Your board did not take this ask, so it is only here. Mandately posts "
                                              "it again on each pass, or press Try again now on WX-710."),
}


@pytest.mark.parametrize("inbox", list(INBOX_SEEN), indirect=True)
def test_inbox_reads_each_board_scenario_ranked_with_the_rule_and_file_on_every_row(inbox):
    """The read behind each of AppInbox's five: the three groups and their counts, every row with its kind, class by
    name, age, whom it waits on and its rule with its file, and the rank's own rule."""
    data = _inbox(inbox)
    assert data["rules"]["rank"] == {"file": "core/needs_you.py", "key": "rank"} and data["as_of"]
    rows = [*data["now"], *data["settles"], *(data.get("team") or {}).get("now", [])]
    assert all(r["rule"]["file"] and r["rule"]["key"] and r["waits_on"] and r["age"] for r in rows), rows
    counts = {"Five wait": (8, 0), "Nothing waits": (0, 2), "Watch week": (8, 0), "Read only": (0, 0),
              "An unposted ask": (8, 0)}[inbox.name]
    assert (data["counts"]["now"], data["counts"]["settles"]) == counts == (len(data["now"]), len(data["settles"]))
    shown = data["team"]["now"] if inbox.name == "Read only" else data["now"]
    if inbox.name != "Nothing waits":
        assert [r["tag"] for r in shown] == INBOX_KINDS
        go = next(r for r in shown if r["issue"] == "WX-710")
        assert (go["klass_name"], go["rule"], go["rank"], go["none"]) == (
            "what users see", {"file": "classes.yml", "key": "C.merge"}, "blocks 1 issue", "If no answer: it waits. "
                                                                                          "Nothing merges.")
        signed = ["cara@wexby.test"] if inbox.name == "Read only" else ["ann@wexby.test"]
        assert [w["name"] for w in go["waits_on"]] == [   # by the name Multica gave each at a sign-in, else their id
            "Ann Smith" if "ann@wexby.test" in signed else "ann@wexby.test", "bo@wexby.test"]
        assert data["team" if inbox.name == "Read only" else "batch"]
    assert bool(data["watch"]) == (inbox.name == "Watch week") and data["hold"] is None
    if inbox.name == "Read only":
        assert (data["person"], data["now"], data["team"]["person"]) == ("cara@wexby.test", [], "ann@wexby.test")
    else:
        assert "team" not in data


@pytest.mark.parametrize("inbox", list(INBOX_SEEN), indirect=True)
def test_inbox_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(inbox, browser, tmp_path):
    """Each scenario of AppInbox framed at both widths and schemes: what it shows on top, each row numbered by its
    place with a rule and its file, the tabs' counts, its "as of", no console error and no sideways scroll. The frames
    are `area-inbox-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set in that folder too."""
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(inbox, browser, width, scheme, into)
            try:
                frames.show("area:inbox")
                p = frames.page
                where, says = INBOX_SEEN[inbox.name]
                shown = " ".join(p.locator(f"[data-main] {where}").first.inner_text().replace("`", "").split())
                assert shown.startswith(says), (where, shown)
                rows = p.locator("[data-main] [data-need]")
                n = {"Nothing waits": 0, "Read only": 8}.get(inbox.name, 8)
                rest = min(n, 5)                                    # at rest the first 5, the most urgent (FirstRows)
                assert rows.count() == rest and p.locator("[data-main] [data-need] .need-rules [data-rule]").count() == rest
                assert p.locator("[data-main] [data-place]").evaluate_all("els => els.map((e) => e.dataset.place)") == \
                    [str(i + 1) for i in range(rest)]
                assert p.locator("[data-main] [data-show-all]").all_inner_texts() == ([f"Show all {n}"] if n > rest else [])
                assert " ".join(p.locator("[data-main] [data-tab=now]").inner_text().split()) == \
                    f"Blocked until you answer {0 if inbox.name in ('Nothing waits', 'Read only') else 8}"
                frames.save("area-inbox")                           # at rest
                found = frames.check("area:inbox")
                if found:
                    wrong[f"{width}-{scheme}"] = found
                show_all(p.locator("[data-main]"))                  # then every row
                assert rows.count() == n and p.locator("[data-main] [data-need] .need-rules [data-rule]").count() == n
                assert p.locator("[data-main] [data-place]").evaluate_all("els => els.map((e) => e.dataset.place)") == \
                    [str(i + 1) for i in range(n)]
                if inbox.name == "Read only":
                    assert p.locator("[data-in-team] [data-word] button:enabled").count() == 0
                    assert p.locator("[data-in-team] [data-waits-on]").count() == 8
                elif inbox.name != "Nothing waits":
                    go = p.locator("[data-need]", has=p.locator("[data-issue='WX-710']")).first
                    assert go.locator("[data-word=go] button").is_enabled()
                    go.locator("[data-forming-note]").wait_for()
                    assert go.locator("[data-forming-note]").inner_text().endswith(
                        "2 of 3 same answers: one more and Mandately proposes the rule.")
            finally:
                frames.page.close()
    assert wrong == {}, wrong


INBOX_REPLIES = [("WX-710", "go"), ("WX-710", "hold"), ("WX-701", "release"), ("WX-701", "release WX-701 WX-702 WX-703"),
                 ("WX-999", "ship all"), ("WX-730", "owner decides")]   # each reply kind Five wait draws, as typed


@pytest.mark.parametrize("inbox", ["Five wait"], indirect=True)
def test_each_reply_kind_on_the_inbox_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right(inbox):
    """Cara holds no right: each reply of Five wait (go, hold, release, the three releases as one, ship all and an
    agent's ask's own reply) and the sign-in problem's rerun is refused, and nothing is kept. Ann's is kept on the
    ledger as her, shows as said on the stored screen before any re-read, and the watch's next pass records each as
    her word, never posted on the board (its board takes no write)."""
    from mandately.core import words as core_words
    h_cara = sign_in(inbox, "tok-cara")[0]
    for issue, text in INBOX_REPLIES:
        status, _, refused = call(inbox, "POST", "/api/word", {"issue": issue, "text": text}, headers=h_cara)
        assert status == 403 and ("people.yml" in refused["error"] or "nothing was recorded" in refused["error"]), \
            (text, refused)
    assert call(inbox, "POST", "/api/rerun", {"issue": "WX-750"}, headers=h_cara)[0] == 403
    led = SQLiteLedger(inbox.ledger)
    try:
        assert core_words.waiting(led) == []
    finally:
        led.db.close()
    h = sign_in(inbox, "tok-ann")[0]
    before = _inbox(inbox)
    for issue, text in INBOX_REPLIES:
        status, _, said = call(inbox, "POST", "/api/word", {"issue": issue, "text": text}, headers=h)
        assert status == 200, (text, said)
    assert call(inbox, "POST", "/api/rerun", {"issue": "WX-750"}, headers=h)[0] == 200
    led = SQLiteLedger(inbox.ledger)
    try:
        assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [
            (OWNER, issue, text) for issue, text in INBOX_REPLIES]
        assert [(t.rule, t.actor) for t in led.transitions("board:WX-750") if t.rule.startswith("rerun.")] == [
            ("rerun.asked", OWNER)]
    finally:
        led.db.close()
    status, _, after = call(inbox, "GET", "/api/inbox", headers=h)          # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"]
    said = {(w["issue"], w["text"]) for i in after["now"] for w in i["words"] if w.get("said_at")}
    assert said == {(i, t) for i, t in INBOX_REPLIES if t != "release WX-701 WX-702 WX-703"}
    _history_pass(inbox)
    led = SQLiteLedger(inbox.ledger)
    try:
        assert core_words.waiting(led) == []                                  # each one recorded on the pass
        heard = {(t.row_id, t.actor) for t in led.transitions() if t.actor == OWNER and t.at > before_at(before)}
        assert {f"board:{i}" for i, _ in INBOX_REPLIES} <= {r for r, _ in heard}, heard
    finally:
        led.db.close()


@pytest.mark.parametrize("inbox", ["Five wait"], indirect=True)
def test_an_open_question_on_the_inbox_outlives_a_read_that_lands_under_it(inbox, browser):
    """A read that landed between Hold and its confirm drew the word idle under the click on today's page (STK-3915:
    tests/test_inbox.py's Hold, 1 run in 10 on main). A reply's question, the release of several and Rerun's stay up
    while the stack's push makes the Inbox read again (screens/held.py)."""
    from mandately.core import words as core_words
    frames = _Frames(inbox, browser, 1280, "light", [])
    p = frames.page
    try:
        frames.show("area:inbox")
        show_all(p.locator("[data-main]"))
        held = lambda box: say_under_a_read(p, box, "/api/inbox", inbox)   # noqa: E731
        held(p.locator("[data-need]", has=p.locator("[data-issue='WX-710']")).first.locator("[data-word=hold]"))
        held(p.locator("[data-batch] [data-word=release]"))
        held(p.locator("[data-rerun=WX-750]"))
        led = SQLiteLedger(inbox.ledger)
        try:
            assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [
                (OWNER, "WX-710", "hold"), (OWNER, "WX-701", "release WX-701 WX-702 WX-703")]
            assert [t.actor for t in led.transitions("board:WX-750") if t.rule == "rerun.asked"] == [OWNER]
        finally:
            led.db.close()
        assert frames.check("area:inbox") == []
    finally:
        p.close()


def before_at(data: dict) -> datetime.datetime:
    return datetime.datetime.fromisoformat(data["as_of"])


# What the Inbox says in each scenario the app's inventory lists for it (SCN_ROWS "Inbox"), on the made week: the
# element that says it, and the words it starts with (None: any). "Rules on" and "Busy" draw the ranked list.
INBOX_SCENARIOS = {
    "First run": ("[data-in-clear]", "Nothing waits for you."),
    "Watch week": ("[data-in-watch]", "It is your watch week, so Mandately posts nothing."),
    "Rules on": ("[data-in-list] [data-need][data-place='1'] .tag", None),
    "Nothing needs you": ("[data-in-clear]", "Nothing waits for you."),
    "Busy": ("[data-in-list] [data-need][data-place='1'] .tag", None),
    "Hold stands": ("[data-in-hold]", "A hold stands, said by Ann Smith at "),
    "Reading · as of": ("[data-main] [data-as-of]", None),
    "A connection down": ("[data-main] [data-as-of]", None),
    "Signed out": ("[data-sign-in]", None),
    "No right": ("[data-in-read-only]", "You hold no right in people.yml, so every reply is read only."),
    "Laptop": ("[data-in-list] [data-need][data-place='1'] .tag", None),
    "Phone": ("[data-in-list] [data-need][data-place='1'] .tag", None),
}


@pytest.mark.parametrize("scenario", list(INBOX_SCENARIOS), indirect=True, ids=[_slug(s) for s in INBOX_SCENARIOS])
def test_the_inbox_says_what_each_inventory_scenario_needs_and_counts_its_groups(scenario, browser):
    """Each of the twelve scenarios: what the Inbox says (INBOX_SCENARIOS), the tab's count equal to the rows drawn,
    every row with its rule and file, and a frame check as the headless check makes it."""
    assert set(INBOX_SCENARIOS) == set(_listed("Inbox"))
    frames = _Frames(scenario, browser, 400 if scenario.name == "Phone" else 1280, "light", [])
    try:
        frames.show("area:inbox")
        p = frames.page
        where, says = INBOX_SCENARIOS[scenario.name]
        el = p.locator(where).first
        el.wait_for()
        if says:
            assert " ".join(el.inner_text().split()).startswith(says), (where, el.inner_text())
        if scenario.name != "Signed out":
            show_all(p.locator("[data-main]"))
            rows = p.locator("[data-in-list] [data-need]")
            tab = " ".join(p.locator("[data-main] [data-tab=now]").inner_text().split())     # its count beside it
            assert tab == f"Blocked until you answer {rows.count()}", tab
            assert p.locator("[data-in-list] [data-need] .need-rules [data-rule]").count() == rows.count()
        assert frames.check("area:inbox") == []
    finally:
        frames.page.close()


# --- the read side (core.reads): a person's own word on the stored Inbox, and its "as of" (from test_reads) ----------
def test_a_persons_own_word_shows_on_the_inbox_asked_after_it(team):
    """A step's Not now and Try again now: each moves the ledger, so the Inbox asked after them is read then, once, as
    of the new position (STK-4782), and shows both, with nothing queued."""
    from test_inbox import Posting, RETRY, by_id, team_seed
    team_seed(team)
    ann, _ = sign_in(team, "tok-ann")
    items = call(team, "GET", "/api/inbox", headers=ann)[2]["now"]
    assert "WX-25" in {i["issue"] for i in items} and {"label": "Try again now", "retry": RETRY} in by_id(
        items, "WX-23")["acts"]
    team.keeper.opened = None
    n = team.keeper.reads
    assert call(team, "POST", "/api/step", {"step": "WX-25", "hours": 4}, headers=ann)[0] == 200
    team.board = Posting()
    assert call(team, "POST", "/api/ask-retry", {"ask": RETRY}, headers=ann)[2]["outcome"] == "posted"
    data = call(team, "GET", "/api/inbox", headers=ann)[2]
    assert "WX-25" not in {i["issue"] for i in data["now"]} and data["counts"]["now"] == len(data["now"])
    item = by_id(data["now"], "WX-23")
    assert item["notes"] == [] and not any("retry" in a for a in item["acts"])
    assert team.keeper.reads == n + 1


def test_each_screen_says_when_its_numbers_were_read(team, browser):
    seed(team)
    page = _signed_in(team, browser)
    try:
        _view(page, "area:overview")
        as_of = page.locator("[data-main][data-shown='area:overview'] .s-top [data-as-of]")    # in the page's header
        as_of.wait_for()
        assert as_of.inner_text().startswith("As of ")
        _view(page, "area:inbox")
        page.locator("[data-main][data-shown='area:inbox'] [data-as-of]").wait_for()
        assert page.errors == []
    finally:
        page.close()



# --- each reply equals its board word (STK-4495; section 2 rows 2.13, 2.26 to 2.30, 2.34, 2.38, 2.86, 2.89, 2.95) ---
# Every reply the Inbox draws, given on the page (core.words, as /api/word checks and keeps it), against the same word
# said on the board, each from the same start: tests/test_inbox.py's `seed` (one of every kind of item) with its
# `exceptions`, WX-7's failed ship and WX-24 put to the Reviewer. The pass after each records the same rows and the same
# transitions, rule, data, verdict and reason, as the person: only the word's own event id and the page's `via` differ,
# and what BOARD_ONLY names, the board's answer to a word said there. Where they differ, the page is fixed, never the
# word.
INBOX_BOARD_WORDS = {  # each reply, by the item it answers: (issue, the text its button gives)
    "release": ("WX-10", "release"), "release several": ("WX-10", "release WX-10 WX-11 WX-12"),
    "hold a request": ("WX-10", "hold"), "release another": ("WX-11", "release"), "hold another": ("WX-11", "hold"),
    "release a third": ("WX-12", "release"), "hold a third": ("WX-12", "hold"),
    "go on a held change": ("WX-8", "go"), "hold a held change": ("WX-8", "hold"),
    "go on an unposted ask": ("WX-23", "go"),
    "roll back": ("WX-7", "rollback"), "roll forward": ("WX-7", "rollforward"), "hold a failed ship": ("WX-7", "hold"),
    "allow": ("WX-16", "appetite 6"), "release past the appetite": ("WX-16", "release"),
    "hold past the appetite": ("WX-16", "hold"),
    "project": (seeded.CONTROL, "project"), "debt": (seeded.CONTROL, "debt"),
    "an agent's ask's reply": ("WX-15", "widen"), "its other reply": ("WX-15", "keep it out"),
    "hold an agent's ask": ("WX-15", "hold"), "rework's zoom": ("WX-30", "zoom"), "rework's ok": ("WX-30", "ok"),
    "a shift's ok": (seeded.CONTROL, "ok"), "shift end": (seeded.CONTROL, "shift end"),
    "release before the Reviewer": ("WX-24", "release"), "hold before the Reviewer": ("WX-24", "hold"),
    "a step's done": ("WX-25", "done"),
}


BOARD_ONLY = {"rules": {"intake.released"}, "keys": {"released"}}


def replies_world(tmp_path, at: datetime.datetime):
    """(the policy, with release by delegation on, and the ledger) of the seeded team, at `at`."""
    import dataclasses
    from mandately.core import selection
    from mandately.core.ledger import Transition
    pol = dataclasses.replace(seeded.rules(tmp_path), selection={
        "params": {"delegated_release": True, "review_timeout_min": 60},
        "auto_pass": [{"when": [], "then": "idle", "why": "no proposing"}]})
    led = SQLiteLedger()
    seeded.seed(pol, led, at)
    seeded.exceptions(pol, led, at)
    seeded.issue(pol, led, "WX-7", at - datetime.timedelta(hours=1), "Order export API", route=seeded.route("alone"))
    row = seeded.issue(pol, led, "WX-24", at - datetime.timedelta(hours=1), "Tidy the logs", impact="D",
                       route=seeded.route("review"), proposal={"rule": "impact D"})
    led.record(Transition(row.id, at - datetime.timedelta(minutes=10), row.state, seeded.BOT.id, seeded.BOT.type,
                          from_state=row.state, event="sel:24", verdict="record", rule=selection.PROPOSED_HERE,
                          reason="Proposed."))
    return pol, led


class SaidOnBoard(Quiet):
    """The board, with the one word a person said there since the last pass: a comment, or a step's reply."""
    def __init__(self, e):
        self.e = e

    def events(self, since, until=None):
        return [self.e] if since <= self.e.at and (until is None or self.e.at < until) else []


def recorded(led, since: datetime.datetime, word: str) -> tuple[list, list]:
    """(the rows, the transitions since `since`), the word's own event id read as WORD, and the page's `via` and what
    BOARD_ONLY names left out."""
    import json
    from mandately.core.ledger import VIA

    def plain(d):
        kept = {k: v for k, v in (d or {}).items() if k != VIA and k not in BOARD_ONLY["keys"]}
        return json.dumps(kept, sort_keys=True, default=str).replace(word, "WORD")
    rows = [(r.id, r.kind, r.state, r.outcome, r.closed, plain(r.data)) for r in sorted(led.rows(), key=lambda r: r.id)]
    ts = [(t.row_id, t.at, t.from_state, t.to_state, t.actor, t.actor_type, t.event.replace(word, "WORD"), t.verdict,
           t.rule, t.reason, plain(t.data))
          for t in led.transitions() if t.at >= since and t.rule not in BOARD_ONLY["rules"]]
    return rows, ts


def drawn(pol, led, at) -> set[tuple[str, str]]:
    """(issue, text) of every live reply the Inbox draws for the owner, an `appetite <n>` given as 6."""
    return set(seeded.live_words(seeded.read(pol, led, at)))


def test_the_parity_list_holds_every_reply_the_inbox_draws(tmp_path):
    """INBOX_BOARD_WORDS is the whole list: each live reply the Inbox draws on the seeded team has its case below, and
    no case answers a reply the Inbox does not draw."""
    at = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    pol, led = replies_world(tmp_path, at)
    assert drawn(pol, led, at) == set(INBOX_BOARD_WORDS.values())


@pytest.mark.parametrize("reply", list(INBOX_BOARD_WORDS))
def test_each_reply_on_the_inbox_records_the_transition_its_board_word_records(tmp_path, reply, monkeypatch):
    """The reply given on the page and the same word said on the board, each from the seeded start: the pass after
    records the same rows and transitions, as Ann. A step's Not now has no board word: it is the page's own mark, kept
    as its person (`step.not_now`, tests/test_inbox.py)."""
    same_as_on_board(tmp_path, monkeypatch, *INBOX_BOARD_WORDS[reply], drawn=drawn)


def same_as_on_board(tmp_path, monkeypatch, ref: str, text: str, drawn) -> None:
    """`text` given on `ref` on the page and said there on the board (a step's reply as the board's connection gives it,
    `step.closed`), each from the seeded start, where `drawn(pol, led, at)` holds it: the pass after records the same
    rows and transitions (`recorded`), as Ann."""
    from mandately.core import echo, steps, watch, words
    from mandately.core.events import Actor, Event
    post = echo.post                    # the watch's echo of a page word is tests/test_echo.py's
    monkeypatch.setattr(echo, "post", lambda echoes, *a: post([e for e in echoes if e.on != echo.PAGE], *a))
    at = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    said_at, when = at + datetime.timedelta(seconds=1), at + datetime.timedelta(seconds=2)
    ann = seeded.OWNER
    got = {}
    for where in ("page", "board"):
        pol, led = replies_world(tmp_path / where, at)
        assert (ref, text) in drawn(pol, led, at)
        if where == "page":
            words.check(pol, ann, ref, text, led, seeded.CONTROL)
            s = words.say(led, ann, "Ann Smith", ref, text, at=said_at)
            board, word = Quiet(), f"{words.EVENT}{s.id}"
        else:
            word, who, step = "multica:said", Actor(ann, "Ann Smith", "person"), steps.step_row(led, ref)
            board = SaidOnBoard(
                Event("board", "issue.comment", said_at, ref, who, {"text": text, "edited": False}, id=word)
                if step is None else Event("board", "step.closed", said_at, ref, who,
                                           {"step_id": ref, "request": step.data.get("request"), "result": "ok"},
                                           id=word))
        watch.run_once(pol, led, board, start=at, now=when, control_issue=seeded.CONTROL)
        assert not words.waiting(led)
        got[where] = recorded(led, said_at, word)
    (page_rows, page_ts), (board_rows, board_ts) = got["page"], got["board"]
    assert any(t[4] == ann and t[5] == "person" for t in page_ts), page_ts         # recorded, as the person
    assert page_ts == board_ts
    assert page_rows == board_rows


# --- Run from the page and the ship summary (STK-4844) ----------------------------------------------------------------
SUMMARY = {"requests": [{"key": "WX-31", "class": "C", "changes": ["wexby/web#40"], "title": "Search filters"},
                        {"key": "WX-33", "class": "D", "changes": ["wexby/api#12"], "title": "Box sizes"}],
           "changes": 2,
           "looks": [{"change": "wexby/web#40", "request": "WX-31", "open": 0, "looks": [
               {"ask": "board:WX-31/asks/a1", "word": "ok", "by": OWNER, "deputy": "deputy-ann",
                "at": "2026-12-04T09:40:00+00:00", "on": "WX-32"}]}],
           "held": [{"change": "wexby/api#12", "request": "WX-33", "config": ["infrastructure/compose.yml"],
                     "workflows": [".github/workflows/ci.yml"]}],
           "escapes": {"days": 30, "merged": 14, "escaped": 1, "deputies": [],
                       "changes": [{"change": "wexby/web#38", "by": ["reverted"]}]}}


def _ship_ask_and_runner(srv) -> None:
    """A ship ask carrying its summary (core.ship_summary), and Ann's runner watching (core.steps `keep_watching`)."""
    from mandately.core import asks, steps
    from mandately.core.events import Actor, Event
    led = SQLiteLedger(srv.ledger)
    try:
        at = seeded.now() - datetime.timedelta(minutes=20)
        ask = asks.Ask(ref="WX-31", needs="ship", who=[OWNER], what="Ship WX-31 and WX-33?",
                       why="Their classes ship on a person's word.", options=[("ship", "they deploy"),
                                                                              ("hold", "nothing is deployed")],
                       recommended="ship", if_no_answer="nothing is deployed; the merged changes wait.")
        asks.opened(ask, Event("board", "departure", at, "WX-31", Actor("mandately", "Mandately", "bot"), {},
                               id="ship-ask"), "ship.ask", "c-ship", at, led, {"summary": SUMMARY})
        steps.keep_watching(led, OWNER, "ann-laptop", seeded.now())
    finally:
        led.db.close()


def test_run_and_the_ship_summary_are_drawn_at_400_and_1280_px_light_and_dark(team, browser, tmp_path):
    """A step's Run while Ann's runner watches, pressed and confirmed, then what her runner did; and a ship ask with what
    it deploys above its replies. The frames are `inbox-run-*`, `inbox-ran-*` and `inbox-ship-summary-*`, with
    MAND_SHOTS_DIR set in that folder too."""
    from mandately.core import ship_summary, steps
    from stack_page import element_frame
    seeded.team_seed(team)
    _ship_ask_and_runner(team)
    into = _shots(tmp_path)
    for width in WIDTHS:
        for scheme in SCHEMES:
            page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme,
                                    reduced_motion="reduce")
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                page.goto(team.url)
                page.fill("#mand-token", "tok-ann")
                page.click("button[type=submit]")
                page.wait_for_selector("[data-main][data-shown] .studio h1")
                _view(page, "area:inbox")
                show_all(page)
                step = page.locator("[data-need]", has=page.locator("[data-run='WX-17']")).first
                assert step.locator("[data-run='WX-17'] button").is_enabled()
                ship = page.locator("[data-ship-summary]").first
                assert ship.locator("[data-summary-line]").all_inner_texts() == [
                    x.removeprefix("- ").replace("`", "") for x in ship_summary.lines(SUMMARY)]
                element_frame(page, step, into[-1] / f"inbox-run-{width}-{scheme}.png")
                element_frame(page, ship.locator("xpath=ancestor::*[@data-need][1]"),
                              into[-1] / f"inbox-ship-summary-{width}-{scheme}.png")
                assert page.evaluate("document.documentElement.scrollWidth") <= width
                if (width, scheme) == (1280, "dark"):                  # the last: Run is asked from here on
                    step.locator("[data-run='WX-17'] button").click()
                    page.locator(".confirm .btn.primary").click()
                    step.locator("[data-run-said]").wait_for()
                    assert "Your runner on ann-laptop runs it on its next look, and its reply shows here." in \
                        step.locator("[data-run-said]").inner_text()             # said, then as the read says it
                    element_frame(page, step, into[-1] / f"inbox-run-asked-{width}-{scheme}.png")
                assert errors == []
            finally:
                page.close()
    led = SQLiteLedger(team.ledger)
    try:
        assert list(steps.runs_asked(led, OWNER, seeded.now())) == ["WX-17"]
        steps.take_run(led, "WX-17")
        steps.ran(led, "WX-17", OWNER, "ann-laptop", seeded.now(), "ok", 0, True)
    finally:
        led.db.close()
    for width in WIDTHS:
        page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        try:
            page.goto(team.url)
            page.fill("#mand-token", "tok-ann")
            page.click("button[type=submit]")
            page.wait_for_selector("[data-main][data-shown] .studio h1")
            _view(page, "area:inbox")
            show_all(page)
            step = page.locator("[data-need]", has=page.locator("[data-run='WX-17']")).first
            step.get_by_text("Your runner: Ran on ann-laptop").wait_for()
            element_frame(page, step, into[-1] / f"inbox-ran-{width}-light.png")
        finally:
            page.close()


def _menu(srv) -> dict:
    """The menu's counts as the stack gives them (/api/counts), read with no stored screen (cli/page.py `Page.counting`)."""
    status, _, data = call(srv, "GET", "/api/counts", headers=sign_in(srv, srv.token)[0])
    assert status == 200 and data["failed"] == {}, data
    return data["counts"]


@pytest.mark.parametrize("inbox", list(INBOX_SEEN), indirect=True)
def test_the_menus_count_is_the_number_the_inbox_draws_for_each_person(inbox):
    """STK-4878: the count beside Inbox is one read of the open rows by whom each waits on, as the watch's pass wrote
    them (cli/inbox.py `counted`, core.needs_you `count`), never the stored screen nor the Inbox's own read, equal to what
    the screen draws for each person: Ann the owner, Bo with release, go and ship, Cara with no right."""
    for token in ("tok-ann", "tok-bo", "tok-cara"):
        drawn = _inbox(inbox, token)["counts"]["now"]
        status, _, data = call(inbox, "GET", "/api/counts", headers=sign_in(inbox, token)[0])
        assert status == 200 and data["failed"] == {}, data
        assert data["counts"]["area:inbox"] == (drawn or None), token


@pytest.mark.parametrize("scenario", ["Busy", "Rules on"], indirect=True)
def test_on_a_made_week_the_menus_count_is_the_number_the_inbox_draws_for_each_person(scenario):
    """The same on the made weeks' history, once the watch's pass wrote the rows (core.needs_you `keep`)."""
    _history_pass(scenario)
    for token in ("tok-ann", "tok-bo", "tok-cara"):
        drawn = _inbox(scenario, token)["counts"]["now"]
        status, _, data = call(scenario, "GET", "/api/counts", headers=sign_in(scenario, token)[0])
        assert status == 200 and data["failed"] == {}, data
        assert data["counts"]["area:inbox"] == (drawn or None), token


def test_the_ran_tab_draws_each_run_as_the_feeds_card(inbox, browser, tmp_path):
    """Ran from the page (the owner's look, 2026-12-05: "give some love to this one"): each Run whose step closed is
    the feed's own card, its tag, the step, its class, where and when it ran, the step's title, what the run did, the
    command that ran and Open on the board; a run that did not work in a problem's tone. Framed at both widths and
    schemes as `area-inbox-ran-*`, with no box that scrolls up and down by a few pixels (the tabs' stray thumb)."""
    from mandately.core import steps
    from mandately.core.ledger import Row
    at = inbox.keeper.clock() - datetime.timedelta(minutes=20)
    led = SQLiteLedger(inbox.ledger)
    try:
        row = led.get("board:WX-740")
        row.closed = row.updated = at
        led.put(row)
        led.put(Row(id="board:WX-741", kind="step", state="closed", opened=at, updated=at, closed=at,
                    data={"step_id": "WX-741", "request": "WX-701", "person": OWNER, "reply": "done",
                          "what": "Restart the payments worker.", "command": "ssh app 'systemctl restart payments'"}))
        steps.ran(led, "WX-740", OWNER, "ann-laptop", at, "ok", 0, True)
        steps.ran(led, "WX-741", OWNER, "ann-laptop", at - datetime.timedelta(minutes=5), "failed", 1, False)
    finally:
        led.db.close()
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(inbox, browser, width, scheme, into)
            try:
                frames.show("area:inbox")
                p = frames.page
                p.locator("[data-main] [data-tab=ran]").click()
                cards = p.locator("[data-main] [data-in-ran] [data-need]")
                cards.first.wait_for()
                assert cards.count() == 2
                assert cards.locator(".tag").all_inner_texts() == ["RAN", "DID NOT WORK"]
                first = cards.nth(0)
                assert first.locator(".need-title").inner_text() == "Rotate the payment provider's key."
                assert first.locator(".need-x").inner_text() == ("Exit code 0, and its output contained the expected "
                                                                 "text. It replied done, and WX-740 closed.")
                assert first.locator("[data-age]").inner_text().startswith("on ann-laptop at ")
                assert first.locator("[data-command]").count() == 1
                assert first.locator("[data-open=WX-740]").count() == 1
                assert "text-danger" in (cards.nth(1).locator(".tag").get_attribute("class") or "")
                scrolls = p.evaluate("""() => [...document.querySelectorAll('[data-main] *')].filter((e) => {
                    const s = getComputedStyle(e); return ['auto', 'scroll'].includes(s.overflowY)
                      && e.scrollHeight > e.clientHeight && e.scrollHeight - e.clientHeight < 8; })
                    .map((e) => `${e.tagName.toLowerCase()}.${[...e.classList].slice(0, 3).join('.')}`)""")
                assert scrolls == [], scrolls
                frames.save("area-inbox-ran")
                found = frames.check("area:inbox")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert not wrong, wrong



def test_a_steps_run_that_did_not_work_stands_out_on_its_card_over_the_command(inbox, browser, tmp_path):
    """The owner's decision of 2026-12-06: a step's output never leaves its person's machine, so a run that did not work
    must stand out on the step. Its card draws a banner in a problem's tone, over the command, that says what the run
    did and to run the command in your own terminal to see what it printed. Nothing it printed is drawn. Framed at both
    widths and schemes as `inbox-failed-run-*`."""
    from mandately.cli import inbox as inbox_cli
    from mandately.core import steps
    from stack_page import element_frame
    at = inbox.keeper.clock() - datetime.timedelta(minutes=20)
    led = SQLiteLedger(inbox.ledger)
    try:
        steps.ran(led, "WX-740", OWNER, "ann-laptop", at, "failed", 1, False)
    finally:
        led.db.close()
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(inbox, browser, width, scheme, into)
            try:
                frames.show("area:inbox")
                p = frames.page
                show_all(p)
                step = p.locator("[data-main] [data-need='step:WX-740']").first
                failed = step.locator("[data-failed='WX-740']")
                failed.wait_for()
                assert failed.locator(".banner-h").inner_text() == inbox_cli.FAILED_TITLE
                assert "text-danger" in (failed.locator(".banner-h").get_attribute("class") or "")
                assert "border-danger" in (failed.get_attribute("class") or "")
                lines = failed.locator("p:not(.banner-h)").all_inner_texts()
                assert lines[0].startswith("Ran on ann-laptop at ") and lines[0].endswith(
                    ": exit code 1, and its output did not contain the expected text. It replied Not done, so WX-740 "
                    "stays open: fix what it checks, then press Run again.")
                assert lines[1] == inbox_cli.SEE_OUTPUT
                assert not [t for t in step.locator("[data-note]").all_inner_texts() if t.startswith("Your runner")]
                assert failed.bounding_box()["y"] < step.locator("[data-command]").bounding_box()["y"]
                element_frame(p, step, into[-1] / f"inbox-failed-run-{width}-{scheme}.png")
                assert p.evaluate("document.documentElement.scrollWidth") <= width
                found = frames.check("area:inbox")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert not wrong, wrong


def test_a_run_its_runner_took_shows_running_on_its_card_with_where_and_since_when(inbox, browser, tmp_path):
    """STK-5034 (2026-12-06): its runner took the Run and its command ran 10 minutes, while the card offered Run as if
    nobody had pressed it. A Run the runner took and still runs (core.steps TAKEN) is a Running button, off, with the
    machine and the time beside it, and no Run to press. Framed at both widths and schemes as `inbox-running-*`."""
    from mandately.core import steps
    from stack_page import element_frame
    now = inbox.keeper.clock()
    led = SQLiteLedger(inbox.ledger)
    try:
        steps.take_run(led, "WX-740", OWNER, "ann-laptop", now - datetime.timedelta(minutes=3))
        steps.keep_running(led, OWNER, {"WX-740"}, now)
    finally:
        led.db.close()
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(inbox, browser, width, scheme, into)
            try:
                frames.show("area:inbox")
                p = frames.page
                show_all(p)
                step = p.locator("[data-main] [data-need='step:WX-740']").first
                running = step.locator("[data-off]", has_text="Running")
                running.wait_for()
                assert running.is_disabled() and step.locator("[data-run]").count() == 0
                why = step.locator("[data-off-why]").inner_text()
                assert why.startswith("Your runner on ann-laptop took it at ") and why.endswith(
                    " and is running it now. Its reply shows here when it ends.")
                element_frame(p, step, into[-1] / f"inbox-running-{width}-{scheme}.png")
                assert p.evaluate("document.documentElement.scrollWidth") <= width
                found = frames.check("area:inbox")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert not wrong, wrong


def test_a_step_that_sends_files_back_names_them_on_its_card_and_in_its_run_before_you_press_it(inbox, browser,
                                                                                               tmp_path):
    """`returns` (core.steps `sends_back`, the owner's choice of 2026-12-06): the files a step's runner sends back, and
    the issue they go to, are named under its command and in Run's question, before its person agrees. Framed at both
    widths and schemes as `inbox-sends-back-*`, the card and Run's question."""
    from mandately.core import steps
    from stack_page import element_frame
    now = inbox.keeper.clock()
    led = SQLiteLedger(inbox.ledger)
    try:
        row = led.get("board:WX-740")
        row.data["returns"] = "volume.json, sets.csv"
        led.put(row)
        steps.keep_watching(led, OWNER, "ann-laptop", now)
    finally:
        led.db.close()
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(inbox, browser, width, scheme, into)
            try:
                frames.show("area:inbox")
                p = frames.page
                show_all(p)
                step = p.locator("[data-main] [data-need='step:WX-740']").first
                said = step.locator("[data-sends='WX-740']")
                said.wait_for()
                text = said.inner_text()
                assert text.startswith("After a run that worked, your runner attaches volume.json and sets.csv to "
                                       "WX-7") and text.endswith("Nothing else it makes or prints leaves your machine.")
                assert said.locator("code").all_inner_texts() == ["volume.json", "sets.csv"]
                element_frame(p, step, into[-1] / f"inbox-sends-back-{width}-{scheme}.png")
                assert p.evaluate("document.documentElement.scrollWidth") <= width
                found = frames.check("area:inbox")
                if found:
                    wrong[f"{width}-{scheme}"] = found
                step.locator("[data-run='WX-740'] button", has_text="Run").first.click()
                question = p.get_by_label("Run WX-740")
                question.wait_for()
                assert "your runner attaches volume.json and sets.csv to WX-7" in question.inner_text()
                question.screenshot(path=str(into[-1] / f"inbox-sends-back-run-{width}-{scheme}.png"))    # fixed
            finally:
                frames.page.close()
    assert not wrong, wrong


DEPUTY_TAGS = ["SET BACK", "LEFT FOR YOU", "DID NOT COUNT", "SAID RELEASE", "WITH YOUR DEPUTY"]


def test_your_deputys_tab_shows_no_count_while_nothing_it_left_waits_on_you(inbox, browser, tmp_path):
    """The owner, 2026-12-06: the tab read "Your deputy 0" over 19 cards, its count being the asks left for you that
    still wait (`data` `deputy.count`), and none did. A count shows only while one waits. Framed as
    `inbox-deputy-tab-no-count`."""
    from stack_page import element_frame
    from test_deputies import at, five_states
    from mandately.cli import inbox as inbox_cli
    pol, led, _, _ = five_states(tmp_path / "deputy")
    mine = inbox_cli.data(pol, led, person="ann", control_issue=None, now=at(20))

    def held(route):           # the Inbox's own read counts it, Your deputy's holds its cards (STK-5472)
        got = route.fetch()
        route.fulfill(response=got, json={**got.json(), "deputy": {**mine["deputy"], "count": 0}})
    into = _shots(tmp_path)
    frames = _Frames(inbox, browser, WIDTHS[-1], SCHEMES[0], into)
    try:
        frames.page.route("**/api/inbox*", held)
        frames.show("area:inbox")
        tab = frames.page.locator("[data-main] [data-tab=deputy]")
        tab.wait_for()
        assert tab.inner_text().split() == ["Your", "deputy"] and tab.locator(".count").count() == 0
        element_frame(frames.page, tab.locator("xpath=.."), into[-1] / "inbox-deputy-tab-no-count.png")
    finally:
        frames.page.close()


def test_your_deputy_draws_each_state_as_the_feeds_card_and_answer_it_opens_the_left_ask(inbox, browser, tmp_path):
    """Your deputy (STK-4985): a fifth tab for a person people.yml gives a deputy, its count the asks left for them that
    still wait, one feed card per ask in each of its five states, newest first, each with the line that decided it in
    its box and what it checked folded; Answer it opens the left ask's own card in Blocked until you answer, whose box
    says why. The read is held with tests/test_deputies.py's five asks (`page.route`), as this stack has no deputy.
    Framed at both widths and schemes as `area-inbox-deputy-*` and `inbox-deputy-left-*`."""
    from stack_page import element_frame
    from test_deputies import at, five_states
    from mandately.cli import inbox as inbox_cli
    pol, led, rows, _ = five_states(tmp_path / "deputy")
    mine = inbox_cli.data(pol, led, person="ann", control_issue=None, now=at(20))
    left = next(i for i in mine["now"] if i["id"] == rows["WX-3"].id)

    def held(route):           # the Inbox's own read counts it, Your deputy's holds its cards (STK-5472)
        got = route.fetch()
        body = got.json()
        route.fulfill(response=got, json={**body, "deputy": mine["deputy"], **({"now": [left, *body["now"]]}
                                                                               if "now" in body else {})})
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(inbox, browser, width, scheme, into)
            try:
                p = frames.page
                p.route("**/api/inbox*", held)
                frames.show("area:inbox")
                tab = p.locator("[data-main] [data-tab=deputy]")
                assert tab.inner_text().split() == ["Your", "deputy", "1"]
                tab.click()
                cards = p.locator("[data-main] [data-in-deputy] [data-need]")
                cards.first.wait_for()
                assert cards.locator(".tag").all_inner_texts() == DEPUTY_TAGS
                said = cards.nth(3)
                assert said.locator("[data-decided]").inner_text() == "Counted under scope: wx/api:src/*."
                assert said.locator("[data-word=hold] button").count() == 1
                gone = cards.nth(1)
                assert gone.locator("[data-decided]").inner_text() == "It needs her push."
                assert gone.locator("[data-checked]").count() == 1
                assert "text-danger" in (cards.nth(0).locator(".tag").get_attribute("class") or "")
                frames.save("area-inbox-deputy")
                found = frames.check("area:inbox")
                if found:
                    wrong[f"{width}-{scheme}"] = found
                gone.locator(f"[data-answer='{rows['WX-3'].id}']").click()
                card = p.locator(f"[data-main] [data-panel=now] [data-need='{rows['WX-3'].id}']")
                card.wait_for()
                assert card.locator("[data-decided]").inner_text() == (
                    "Your deputy left this for you: it needs her push.")
                assert card.is_visible()
                element_frame(p, card, into[-1] / f"inbox-deputy-left-{width}-{scheme}.png")
            finally:
                p.close()
    assert not wrong, wrong
