"""Work > Starting (ui/src/screens/starting/, cli/starting.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import datetime
import threading

import pytest

from mandately.cli import admin
from mandately.core.ledger import SQLiteLedger
from screens.held import answered, say_under_a_read
from screens.waits import at_waits, count_of, drawn, open_row, open_rows, opened
from stack_page import OWNER, SCHEMES, WIDTHS, _Frames, _history_pass, _listed, _shots, _team_rules, pinned, word_said
from test_signin import ENV, call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:starting": ("Work", "Starting", 10)}
FRAMED = {"area:starting": ("Work lists", _listed("Work lists"))}
FRAMED_AT = {"area:starting": 50}


# --- Work > Starting (STK-3717, the canvas's AppStarting; UI31) --------------------------------------------------------
# The screen over a ledger dispatch wrote itself (tests/test_reads.py `make_starting`), in each of the board's four
# scenarios: each role's slots, the window, every released request with its place, why and its rule and file, the
# filters by whom it waits on, and the hold's Release, said "as of".
@pytest.fixture
def starting(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the admission `make_starting` leaves after the scenario `request.param` (Busy when not
    given), signed in as Ann (the owner) unless the test signs in as another."""
    from test_reads import PINNED, STARTING_CONNECTIONS, STARTING_PEOPLE, STARTING_ROLES, make_starting, starting_rules
    upto = getattr(request, "param", "Busy")
    made = "Busy" if upto == EACH_WAIT else upto
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": STARTING_CONNECTIONS, "people.yml": STARTING_PEOPLE,
                                                "selection.yml": each_wait_rules(PINNED) if upto == EACH_WAIT
                                                else starting_rules(upto, PINNED),
                                                **{f"roles/{n}": t for n, t in STARTING_ROLES.items()}})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        _, last = make_starting(work, led, made, PINNED)
        if upto == EACH_WAIT:
            each_wait(led, last)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", upto, "tok-ann"
    pinned(srv, last)                                   # read at the replay's clock, ticking: never across a midnight
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


# --- what work that waits on no agent waits on now (STK-4545) ----------------------------------------------------------
# On 2026-12-01 "Waits on a person 7" listed seven requests, none waiting on a person: two on a date, one on code to go
# live, one on a step that had closed, one in its quiet time, a finished epic and a park on an outside party (STK-4538,
# case 13), each filed under a person by the words kept when it gave its slot up (A6). Busy's ledger with one released
# request of each kind, each of which gave its slot up while its work waited on no agent, every one with those words.
EACH_WAIT = "Each wait"
EACH = [("WX-90", "Copy for the form", "person"), ("WX-91", "Holiday banner", "date"),
        ("WX-92", "Search speed-up", "live"), ("WX-93", "Payments sandbox", "outside"),
        ("WX-94", "Onboarding emails", "quiet"), ("WX-96", "Price rounding", "none")]


def each_wait_rules(today) -> str:
    """Busy's selection.yml, where merged work waits on no agent (`params.waits_on_no_agent`, as the operating team's
    rules say it): its close waits on a ship."""
    import yaml
    from test_reads import starting_rules
    sel = yaml.safe_load(starting_rules("Busy", today))
    sel["params"]["waits_on_no_agent"] = {"states": ["merged"], "kinds": ["step"]}
    return yaml.safe_dump(sel, sort_keys=False)


def each_wait(led, now) -> None:
    """The requests of EACH on `led`, released (work that starts alone), each of which gave its slot up an hour ago
    "while it waits on Ann": WX-90 waits on Ann's read, WX-91 starts in 10 days, WX-92 is merged (its ship to come),
    WX-93 is parked on the bank, WX-94's one item closed 10 minutes ago (its quiet time) and nothing holds WX-96, which
    the finding `freed_waits` names."""
    from mandately.core import health
    from mandately.core.ledger import Row
    h = lambda n: now - datetime.timedelta(hours=n)                             # noqa: E731
    route = {"kind": "request", "start": "alone", "klass": "D"}
    marks = {"WX-90": {"waiting_on": "Ann's read of the copy"},
             "WX-91": {"start_date": (now + datetime.timedelta(days=10)).date().isoformat()},
             "WX-93": {"parked": "the bank sends the sandbox keys"}}
    for key, title, _ in EACH:
        led.put(Row(id=f"board:{key}", kind="request", state="merged" if key == "WX-92" else "in_progress", opened=h(5),
                    updated=h(1), data={"title": title, "route": route, "metadata": marks.get(key, {}),
                                        "freed": {"at": h(1).isoformat(), "wait": "it waits on Ann"}}))
    led.put(Row(id="board:WX-95", kind="request", state="done", opened=h(5), updated=h(1 / 6), closed=h(1 / 6),
                outcome="done", data={"title": "Write the emails", "parent": "WX-94", "route": route}))
    led.put(Row(id=f"{health.FINDING}freed_waits:board:WX-96", kind="finding", state=health.OPEN, opened=h(0.5),
                updated=h(0.5), data={"kind": "freed_waits", "subject": "board:WX-96", "since": h(0.5).isoformat(),
                                      "attempts": 0, "spell": 1}))


@pytest.mark.parametrize("starting", [EACH_WAIT], indirect=True)
def test_each_request_files_under_what_its_work_waits_on_now_never_the_words_it_gave_its_slot_up_with(starting):
    """Each request of EACH under its own filter, the words of what it waits on now in its why; Waits on a person holds
    only the one whose work waits on a person; the one nothing holds says so and links the finding that names it."""
    data = _starting(starting)
    got = {r["key"]: r for r in data["rows"] if r["key"] in dict((k, t) for k, t, _ in EACH)}
    assert {k: r["waits_on"] for k, r in got.items()} == {k: kind for k, _, kind in EACH}
    assert all(r["place"] == "waits" and "it waits on Ann" not in r["why"] for r in got.values()), got
    assert [r["key"] for r in data["rows"] if r["waits_on"] == "person"] == ["WX-90"]
    assert all(data["counts"][kind] == 1 for _, _, kind in EACH if kind != "person")
    assert got["WX-96"]["finding"] == "freed_waits:board:WX-96" and got["WX-96"]["why"].startswith(
        "Gave its slot up, and nothing holds its work now")
    assert "stays open 120 min after the last" in got["WX-94"]["why"]


@pytest.mark.parametrize("starting", [EACH_WAIT], indirect=True)
def test_each_wait_has_its_group_at_400_and_1280_px_light_and_dark(starting, browser, tmp_path):
    """Each kind has its group, which holds the one request that waits so, its count in its heading; the address's
    `?waits=<kind>` opens that group alone (STK-5188: the groups took the filters' place). The one nothing holds opens
    on the finding that names it. The frames are `area-starting-waits-<width>-<scheme>.png`, with the headless check's
    checks."""
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(starting, browser, width, scheme, into)
            try:
                frames.show("area:starting")
                p = frames.page
                kinds = [kind for _, _, kind in EACH]
                assert set(kinds) <= set(drawn(p)), drawn(p)
                for key, title, kind in EACH:
                    at_waits(p, kind)
                    assert opened(p) == [kind], (kind, width)
                    shown = p.locator(f"[data-main] [data-group={kind}] [data-row]")
                    assert shown.locator(".st-title").all_inner_texts() == [title], (kind, width)
                    assert count_of(p, kind) == 1
                at_waits(p, "none")
                open_row(p.locator("[data-main] [data-row=WX-96]"))
                link = p.locator("[data-main] [data-row=WX-96] [data-finding-link]")
                assert link.inner_text() == "The finding"
                frames.save("area-starting-waits")
                found = frames.check("area:starting")
                link.click()
                p.wait_for_selector("[data-main] [data-finding-page='freed_waits:board:WX-96']")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


def _starting(srv, token="tok-ann") -> dict:
    status, _, data = current(srv, "/api/starting", headers=sign_in(srv, token)[0])
    assert status == 200, data
    return data


@pytest.mark.parametrize("starting", ["Busy", "Nothing waits", "Hold stands", "Outside the window"], indirect=True)
def test_starting_reads_each_board_scenario_with_the_rule_and_file_on_every_row(starting):
    from test_reads import STARTING_SEEN
    data = _starting(starting)
    assert data["read"] and datetime.datetime.fromisoformat(data["as_of"])
    assert [(r["title"], r["place"], r["waits_on"]) for r in data["rows"]] == STARTING_SEEN[starting.name]
    assert all(r["rule"]["file"] and r["rule"]["key"] for r in data["rows"])
    assert all(s["rule"]["file"] and s["rule"]["key"] for s in data["slots"])
    assert {s["role"]: (s["n"], s["of"]) for s in data["slots"]}["Builder"][1] == 3
    assert bool(data["hold"]) == (starting.name == "Hold stands")
    assert data["window"]["open"] == (starting.name != "Outside the window")


@pytest.mark.parametrize("starting", ["Hold stands"], indirect=True)
def test_the_holds_release_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right(starting):
    """Cara holds no right: her `release` is refused, naming people.yml. Ann's is kept on the ledger as her, shows as
    said on the stored screen before any re-read, and the watch's next pass records it as her word, lifting the hold."""
    from mandately.core import control, words as core_words
    from test_reads import STARTING_CONTROL
    h_cara = sign_in(starting, "tok-cara")[0]
    status, _, refused = call(starting, "POST", "/api/word", {"issue": STARTING_CONTROL, "text": "release"},
                              headers=h_cara)
    assert status == 403 and "people.yml" in refused["error"], refused
    h = sign_in(starting, "tok-ann")[0]
    before = _starting(starting)
    assert before["hold"] and not before["hold"].get("said_at")
    status, _, said = call(starting, "POST", "/api/word", {"issue": STARTING_CONTROL, "text": "release"}, headers=h)
    assert status == 200, said
    led = SQLiteLedger(starting.ledger)
    try:
        assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [(OWNER, STARTING_CONTROL, "release")]
    finally:
        led.db.close()
    status, _, after = call(starting, "GET", "/api/starting", headers=h)      # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"] and after["hold"]["said_at"]
    _history_pass(starting)
    led = SQLiteLedger(starting.ledger)
    try:
        rec = [t for t in led.transitions(f"board:{STARTING_CONTROL}") if t.rule == control.RELEASE]
        assert [(t.actor, t.verdict) for t in rec] == [(OWNER, "proceed")]
        assert control.levers(STARTING_CONTROL, led).held is None
    finally:
        led.db.close()
    assert _starting(starting)["hold"] is None


STARTING_TOP = {  # what each board scenario shows on top, by its element and the words it holds
    "Busy": ("[data-row] [data-why]", "In progress as expedite, outside the in-progress limit, taken by Builder."),
    "Nothing waits": ("[data-nothing-waits]", "Nothing waits to start: every released request is in progress."),
    "Hold stands": ("[data-hold]", "Hold stands: agents get no new items."),
    "Outside the window": ("[data-shut]", "Outside the window. Work starts again at 08:00 "),
}


@pytest.mark.parametrize("starting", list(STARTING_TOP), indirect=True)
def test_starting_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(starting, browser, tmp_path):
    """Each scenario of AppStarting, framed at both widths and schemes as the headless check frames a screen: what it
    shows on top, a rule with its file on every row and every role's slots, its "as of", no console error and no
    sideways scroll. The frames are `area-starting-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set in that
    folder too."""
    from test_reads import STARTING_SEEN
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(starting, browser, width, scheme, into)
            try:
                frames.show("area:starting")
                p = frames.page
                open_rows(p)                                     # each row's reason and rule, under its line
                where, says = STARTING_TOP[starting.name]
                shown = " ".join(p.locator(where).first.inner_text().replace("`", "").split())
                assert shown.startswith(says), (where, shown)
                rows = p.locator("[data-main] [data-row]")
                assert rows.count() == len(STARTING_SEEN[starting.name])
                assert p.locator("[data-main] [data-row] .from").count() == rows.count()
                # every role's slots name their rule and its file: each meter by its own, which the card's rules line
                # names (`roles/*.md capacity`), or, for a capacity word that stands, under the meter itself
                slots = p.locator("[data-main] [data-slot]")
                assert slots.count() and all(slots.evaluate_all("els => els.map((e) => e.dataset.rule)"))
                assert p.locator("[data-main] .st-rules [data-rule='roles/*.md capacity']").count() == 1
                if starting.name == "Hold stands":
                    assert p.locator("[data-hold] [data-word=release] button").first.is_enabled()
                    assert p.locator("[data-hold] .hint").first.inner_text().startswith("Ann Smith said hold at ")
                    # every row that holds no slot waits on the hold, on a person, by core/control.py control.hold
                    waiting = p.locator("[data-main] [data-row][data-place=waits][data-waits-on=person]")
                    assert waiting.count() == 3 == count_of(p, "person")
                    assert p.locator("[data-summary] [data-filter=person]").inner_text().split() == ["3", "wait", "on",
                                                                                                    "a", "person"]
                    assert waiting.count() == p.locator("[data-main] [data-group=person] [data-row]").count()
                    assert waiting.locator("[data-rule='core/control.py control.hold']").count() == 3
                    assert set(waiting.locator("[data-why]").all_inner_texts()) == {
                        "Waits while the hold stands, until someone says release."}
                if starting.name in ("Busy", "Hold stands"):     # each item beside the request it is part of
                    assert p.locator("[data-slot=Builder] [data-holder]").all_inner_texts() == [
                        "WX-36 of WX-35", "WX-34 of WX-33"]
                if starting.name == "Busy":                      # the WIP limit's one word, on the row and the card
                    assert p.locator("[data-row=WX-37] [data-why]").inner_text().startswith("Next when one in progress ends")
                    assert " ".join(p.locator("[data-summary] [data-fig=wip]").inner_text().split()) == "1 of 1 in progress"
                    assert p.locator("[data-row=WX-41] [data-why]").inner_text() == (
                        "A row needs a fact Mandately cannot read: who filed it, which sets its class.")
                frames.save("area-starting")
                found = frames.check("area:starting")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("starting", ["Busy"], indirect=True)
def test_starting_groups_by_whom_each_request_waits_on(starting, browser):
    """The list in groups by whom each request waits on (STK-5188: the groups took the filters' place), each heading its
    count; a group that holds none is not drawn (the owner's look of 2026-12-07), but the address's filter draws it,
    open and saying so. The
    line of numbers' "wait on a person" opens that group and folds the others, pressed again all come back; the address's
    `?waits=agent` and `?waits=rule` open theirs; `?waits=all`, the first of the tabs before, reads as none."""
    from test_reads import STARTING_SEEN
    frames = _Frames(starting, browser, 1280, "light", [])
    try:
        frames.show("area:starting")
        p = frames.page
        seen = STARTING_SEEN["Busy"]
        assert drawn(p) == ["agent", "rule"] and opened(p) == ["agent", "rule"]   # none waits on a person: not drawn
        for key in ("agent", "rule"):
            assert count_of(p, key) == len([t for t, _, on in seen if on == key])
        assert not [t for t, _, on in seen if on == "person"]
        p.click("[data-summary] [data-filter=person]")
        assert p.locator("[data-summary] [data-filter=person]").get_attribute("aria-pressed") == "true"
        p.wait_for_function("() => new URLSearchParams(location.search).get('waits') === 'person'")
        assert opened(p) == ["person"]
        assert p.locator("[data-main] [data-group=person] [data-row]").count() == 0
        assert p.locator("[data-none=person]").inner_text() == "Nothing waits on a person."
        p.click("[data-summary] [data-filter=person]")                        # pressed again: every group back
        p.wait_for_function("() => !new URLSearchParams(location.search).get('waits')")
        assert opened(p) == ["agent", "rule"]
        for key in ("agent", "rule"):
            at_waits(p, key)
            assert opened(p) == [key]
            got = p.locator(f"[data-main] [data-group={key}] [data-row] .st-title").all_inner_texts()
            assert got == [t for t, _, on in seen if on == key], (key, got)
        at_waits(p, "all")
        assert opened(p) == ["agent", "rule"]
        assert p.locator("[data-main] [data-row] .st-title").all_inner_texts() == [t for t, _, _ in seen]
        assert frames.check("area:starting") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("starting", ["Busy"], indirect=True)
def test_a_link_to_a_group_or_a_row_opens_it_and_a_row_opens_its_reason_rule_and_links(starting, browser):
    """A link from before the groups (`/work/starting?waits=rule`) opens its group and folds the others, each folded
    heading still saying its count; a row is its key and title, what comes next under them, its class, holder and how
    long, and its chevron opens
    why, the rule that decides it with its file, and its links (STK-5188); a link to a row (`#<key>`) opens it."""
    from test_reads import STARTING_SEEN
    frames = _Frames(starting, browser, 1280, "light", [])
    try:
        p = frames.page
        p.goto(starting.url.split("#")[0].rstrip("/") + "/work/starting?waits=rule")
        p.locator("[data-main][data-shown='area:starting'] [data-group=rule]").wait_for()
        assert opened(p) == ["rule"] and count_of(p, "agent") == 4
        row = p.locator("[data-main] [data-row]", has_text="Shipping zones")
        key = row.get_attribute("data-row")
        assert row.locator(".orow-b").count() == 0 and row.locator("[data-rule]").count() == 0      # one line
        open_row(row)
        assert row.locator("[data-why]").inner_text() == (
            "A row needs a fact Mandately cannot read: who filed it, which sets its class.")
        assert row.locator(".orow-b .from").count() == 1
        assert row.locator(f"[data-open-issue='{key}']").get_attribute("href").endswith(f"/issues/{key}")
        p.goto(starting.url.split("#")[0].rstrip("/") + f"/work/starting#{key}")
        p.locator(f"[data-main] [data-row='{key}'] [data-why]").wait_for()
        first = next(t for t, _, _ in STARTING_SEEN["Busy"])
        assert p.locator("[data-main] [data-row]", has_text=first).locator(".orow-b").count() == 0
        assert frames.check("area:starting") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("starting", ["Hold stands"], indirect=True)
def test_starting_release_is_switched_off_for_one_who_may_not_say_it_naming_who_may(starting, browser):
    starting.token = "tok-cara"
    frames = _Frames(starting, browser, 1280, "light", [])
    try:
        frames.show("area:starting")
        off = frames.page.locator("[data-hold] [data-word=release] [data-may-not=release]")
        assert off.locator("button").is_disabled()
        assert off.locator("[data-may-who]").inner_text().endswith("may say release, as people.yml roles.release says.")
        assert frames.check("area:starting") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("starting", ["Busy"], indirect=True)
def test_starting_names_a_split_or_capacity_word_that_stands_as_the_source_and_who_said_it(starting, browser):
    """A word on the control issue that stands in place of a file's value (core.control `applied`) is the value's
    source: the split reads `core/control.py control.split` and the Builder's slots `control.capacity`, each with who
    said it, and the slots' note says a capacity word stands."""
    from test_reads import STARTING_CONTROL
    h = sign_in(starting, "tok-ann")[0]
    for text in ("split 70/30", "capacity Builder 2"):
        assert call(starting, "POST", "/api/word", {"issue": STARTING_CONTROL, "text": text}, headers=h)[0] == 200
    _history_pass(starting)
    data = _starting(starting)
    w = data["window"]
    assert (w["split"], w["rules"]["split"], w["split_set"]["by"]) == ("70/30", {"file": "core/control.py",
                                                                                  "key": "control.split"}, "Ann Smith")
    builder = {s["role"]: s for s in data["slots"]}["Builder"]
    assert (builder["of"], builder["rule"]["key"], builder["set"]["by"]) == (2, "control.capacity", "Ann Smith")
    frames = _Frames(starting, browser, 1280, "light", [])
    try:
        frames.show("area:starting")
        p = frames.page
        card = p.locator("[data-main] [data-window]")
        assert card.locator("[data-rule='core/control.py control.split']").count() == 1
        assert card.locator("[data-rule='selection.yml params.expedite_limit']").count() == 1
        assert card.locator("[data-split-set]").inner_text().startswith("Ann Smith said split 70/30 at ")
        assert card.locator("[data-split-set]").inner_text().endswith("in place of the split your rules set.")   # no file name
        assert card.locator("[data-rules]").count() == 1                 # the card's rules on one line, by file, at its foot
        assert card.locator(".st-rules [data-rule='core/control.py control.split']").count() == 1
        assert p.locator("[data-slot=Builder] [data-rule='core/control.py control.capacity']").count() == 1
        assert p.locator("[data-slots-from]").inner_text().startswith("From each role file, or the capacity word")
        assert frames.check("area:starting") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("starting", ["Hold stands"], indirect=True)
def test_the_holds_release_keeps_its_question_when_a_read_lands_under_it(starting, browser):
    """A read that landed between Release and its confirm drew the word idle under the click on today's page (STK-3915):
    the question stays up while the stack's push makes the screen read again (screens/held.py), and the confirm says
    the word."""
    frames = _Frames(starting, browser, 1280, "light", [])
    try:
        frames.show("area:starting")
        p = frames.page
        say_under_a_read(p, p.locator("[data-hold] [data-word=release]"), "/api/starting", starting)
        assert frames.check("area:starting") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("starting", ["Hold stands"], indirect=True)
def test_a_kept_question_ends_when_a_read_no_longer_draws_its_word_or_says_it_was_said(starting, browser):
    """A question is kept only while each read draws its word again (shell.js `keptQuestion`): Release asked, then a
    read without the hold (someone released on the board), then one with a hold again draws Release idle, never asking
    by itself. And a read that says the word was said (`said_at`) draws it said, over the question kept (STK-3915)."""
    frames = _Frames(starting, browser, 1280, "light", [])
    try:
        frames.show("area:starting")
        p = frames.page
        release = p.locator("[data-hold] [data-word=release]")
        release.locator("button").first.click()
        release.locator(".confirm").wait_for()
        answered(p, "/api/starting", starting, lambda d: d.update(hold=None))
        assert p.locator("[data-hold]").count() == 0
        answered(p, "/api/starting", starting)                         # a hold again, on the same issue
        assert release.locator(".confirm").count() == 0
        assert release.get_by_role("button", name="Release", exact=True).is_enabled()
        release.locator("button").first.click()
        release.locator(".confirm").wait_for()
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        answered(p, "/api/starting", starting, lambda d: d["hold"].update(said_at=now))   # said in another tab
        assert word_said(p, release, toast=False).startswith(f"You said release on {starting_hold(starting)} at ")
        assert frames.check("area:starting") == []
    finally:
        frames.page.close()


def starting_hold(srv) -> str:
    """The control issue the hold stands on, as the stack's read of Starting says it (decision 1: never the page's code)."""
    status, _, data = current(srv, "/api/starting", headers=sign_in(srv, srv.token)[0])
    assert status == 200, data
    return data["hold"]["issue"]


# --- each row against the admission dispatch recorded (STK-4502, section 2's row 2.90) ---------------------------------
def test_a_request_the_admission_skipped_waits_naming_its_row_with_the_wait_it_read(tmp_path):
    """A request an admission row left out (core.selection `admissions`' `skip`) is recorded with that row's `why` and,
    in brackets, the wait it read ("A2: ... (waits on WX-9)"): Starting says it waits, by the row's why, and names that
    row of selection.yml by its number, never the table alone; and a request held under a hold that no longer stands
    says the next pass admits it again, never that a hold stands."""
    from mandately.cli import starting as starting_cli
    from mandately.core import starting_reads
    from mandately.core import reads, roles
    from test_reads import PINNED, STARTING_CONTROL, make_starting
    led = SQLiteLedger(tmp_path / "starting.db")
    pol, now = make_starting(tmp_path, led, "Busy", PINNED)
    register = roles.load(tmp_path / ".mandately")
    first = starting_cli.data(pol, reads.read(led), register, STARTING_CONTROL, now)
    key = next(r["key"] for r in first["rows"] if r["title"] == "Export orders as CSV")
    rows = pol.selection["admission"]
    n, said = next((i + 1, r["why"]) for i, r in enumerate(rows) if r.get("then") != "candidate")
    row = led.get(f"board:{key}")
    row.data["admission"] = {**row.data["admission"], "verdict": "skip", "table": "admission",
                             "why": f"{said} (waits on WX-9)"}
    led.put(row)
    got = next(r for r in starting_cli.data(pol, reads.read(led), register, STARTING_CONTROL, now)["rows"]
               if r["key"] == key)
    assert (got["place"], got["waits_on"], got["rule"]["key"], got["rule"]["why"]) == (
        "waits", "rule", f"admission row {n}", f"{said} (waits on WX-9)")
    assert got["why"] == f"{starting_reads._capital(starting_reads._bare(said))} (waits on WX-9)."
    stale = next((i + 1, r["why"]) for i, r in enumerate(pol.selection.get("admit") or [])
                 if "mode_run" in [str(w).removeprefix("not ") for w in r.get("when") or []])
    row.data["admission"] = {**row.data["admission"], "verdict": "wait", "table": "admit", "why": stale[1]}
    led.put(row)
    got = next(r for r in starting_cli.data(pol, reads.read(led), register, STARTING_CONTROL, now)["rows"]
               if r["key"] == key)
    assert (got["place"], got["rule"]["key"]) == ("next", f"admit row {stale[0]}") and "no longer stands" in got["why"]


@pytest.mark.parametrize("n, says, place, waits_on, key", [
    (4, "Next when an expedite slot frees: `expedite_limit` reached.", "next", "agent", "params.expedite_limit"),
    (2, "The last pass held it for a hold, a pause or a stop, which no longer stands: the next pass admits it again.",
     "next", "rule", "admit row 2")])
def test_a_skip_of_the_admit_table_reads_by_its_facts_never_as_an_admission_rows_wait(tmp_path, n, says, place,
                                                                                     waits_on, key):
    """core.selection records `skip` from the `admit` table too (A12, A13): those are read by the facts of their row, as
    before an `admission` row's skip had its own place. An expedite request skipped at `expedite_limit` waits for an
    expedite slot (`params.expedite_limit`), and one skipped in a stop that has lifted says the next pass admits it
    again, naming its `admit` row (review of STK-4502, round 1)."""
    from mandately.cli import starting as starting_cli
    from mandately.core import reads, roles
    from test_reads import PINNED, STARTING_CONTROL, make_starting
    led = SQLiteLedger(tmp_path / "starting.db")
    pol, now = make_starting(tmp_path, led, "Busy", PINNED)
    register = roles.load(tmp_path / ".mandately")
    key_ = next(r["key"] for r in starting_cli.data(pol, reads.read(led), register, STARTING_CONTROL, now)["rows"]
                if r["title"] == "Export orders as CSV")
    row = led.get(f"board:{key_}")
    adm = pol.selection["admit"][n - 1]
    assert adm["then"] == "skip", adm
    row.data["admission"] = {**row.data["admission"], "verdict": "skip", "table": "admit", "why": adm["why"]}
    led.put(row)
    got = next(r for r in starting_cli.data(pol, reads.read(led), register, STARTING_CONTROL, now)["rows"]
               if r["key"] == key_)
    assert (got["why"], got["place"], got["waits_on"], got["rule"]["file"], got["rule"]["key"]) == (
        says, place, waits_on, "selection.yml", key), got
