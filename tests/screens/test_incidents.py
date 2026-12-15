"""Work > Incidents (ui/src/screens/incidents/, cli/incidents.py): its tests, its place in the menu and its rows of the
headless check (cli/page.py)."""
from __future__ import annotations

import datetime
import re
import threading

import pytest

from mandately.cli import admin
from mandately.core import policy
from mandately.core.ledger import SQLiteLedger
from screens.held import say_under_a_read
from stack_page import (HISTORY_CONTROL, OWNER, SCHEMES, WIDTHS, _Frames, _history_pass, _listed, _shots, _team_rules,
                        made_incidents, pinned)
from test_signin import ENV, call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:incidents": ("Work", "Incidents", 40)}
FRAMED = {"area:incidents": ("Work lists", _listed("Work lists"))}
FRAMED_AT = {"area:incidents": 80}


# --- Work > Incidents (STK-3719, the canvas's AppIncidents; UI31) ------------------------------------------------------
# The screen over incidents the watch filed itself (tests/test_reads.py `make_incidents`), in each of the board's
# scenarios: the shift, each incident with its path, holder, source and what to say of it now, each row naming its rule
# and file, said "as of"; Some closed has two open and, folded under them, the three closed in the last 30 days.
INCIDENT_SCENARIOS = ("A shift stands", "No incident", "No alert source", "Some closed")


@pytest.fixture
def incidents_srv(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the incidents `make_incidents` leaves for the scenario `request.param` ("No alert source"
    reads the "No incident" ledger with rules that name no alerts source), signed in as Ann (the owner) unless the test
    signs in as another."""
    from test_reads import CONNECTIONS as NO_ALERTS, INCIDENT_CONNECTIONS, PINNED
    name = getattr(request, "param", INCIDENT_SCENARIOS[0])
    conns = INCIDENT_CONNECTIONS if name != "No alert source" else \
        NO_ALERTS.replace("workspace: wexby}", "workspace: wexby, control: WX-999, writes: true}")
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": conns})
    state = tmp_path / "state"
    state.mkdir()
    # The "No incident" ledger's change fail rate counts this week's deploys: replayed at PINNED and read on the page at
    # that clock, ticking, never minutes before a Monday 00:00 the page reads after (STK-3892). "A shift stands" too:
    # the page keeps a word said on it at the same clock, for a pass at it (stack_page `pinned`, STK-3958).
    last = made_incidents(work, state / "ledger.db", "No incident" if name == "No alert source" else name, PINNED)
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    pinned(srv, last)
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", name, "tok-ann"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


# A rule as the page names it, read from its hook (`.from[data-rule]`, "<file> <key>"): a card's rule line (kit RuleRefs)
# says a file once before its keys, so its text is not the pair.
RULE_OF = "els => els.map((e) => e.dataset.rule)"


def _incidents(srv, token="tok-ann") -> dict:
    status, _, data = current(srv, "/api/incidents", headers=sign_in(srv, token)[0])
    assert status == 200, data
    return data


def _incident_rules(data: dict) -> list[dict]:
    """Every rule the read names: each incident's (its state, its source, what is said of it now), the shift's, the
    change fail rate's and the screen's own."""
    out = [r for i in data["incidents"] + data["closed"]
           for r in (i["rule"], i["state_rule"], i["source_rule"], i["now"]["rule"])]
    if data["shift"]:
        sh_ = data["shift"]
        out += [r[k] for r in sh_["raised"] for k in ("rule", "starts_rule")]
        out += [r for r in (sh_["rule"], sh_["keeps_rule"], sh_["end_rule"], sh_["right_rule"]) if r is not None]
    return out + [data["fail_rate"]["rule"], *data["rules"].values()]


@pytest.mark.parametrize("incidents_srv", INCIDENT_SCENARIOS, indirect=True)
def test_incidents_reads_each_board_scenario_with_the_rule_and_file_on_every_row(incidents_srv):
    data = _incidents(incidents_srv)
    assert data["read"] and datetime.datetime.fromisoformat(data["as_of"])
    assert all(r["file"] and r["key"] for r in _incident_rules(data)), _incident_rules(data)
    shown = ([(i["name"], i["now"]["kind"]) for i in data["incidents"]], bool(data["shift"]),
             [s["kind"] for s in data["sources"]])
    assert shown == {
        "A shift stands": ([("Checkout errors over 2%", "untriaged"), ("Login slow", "quiet"),
                            ("Webhook retries piling up", "fix")], True, ["sentry", "grafana"]),
        "No incident": ([], False, ["sentry", "grafana"]),
        "No alert source": ([], False, []),
        "Some closed": ([("Search timeouts", "triaging"), ("Queue lag over 5 minutes", "triaging")], False,
                        ["sentry", "grafana"])}[incidents_srv.name]
    assert [i["issue"] for i in data["closed"]] == ([] if incidents_srv.name == "A shift stands" else
                                                    ["WX-102", "WX-101", "WX-100"])
    if incidents_srv.name == "A shift stands":
        (raised,) = data["shift"]["raised"]
        assert (raised["by"], raised["severity"], raised["exit"], raised["rule"]) == (
            "WX-100", "critical", "resolved", {"file": "shift.yml", "key": "triggers.sev1"})
        fix = next(i["now"] for i in data["incidents"] if i["now"]["kind"] == "fix")
        assert (fix["key"], fix["where"], fix["rule"]) == ("WX-59", "in review",
                                                          {"file": "core/incidents.py", "key": "fixes_incident"})
        # the rules that decided the card: the raising trigger's own kinds, never the top-level `starts_first` (a
        # person's `shift` only), and `keeps` for the classes ahead of them (core.shift `_starts`, `group`)
        named = {f"{r['file']} {r['key']}" for r in _incident_rules({**data, "incidents": [], "rules": {}})}
        assert {"shift.yml triggers.sev1.starts_first", "shift.yml keeps"} <= named, named
        assert "shift.yml starts_first" not in named and data["shift"]["rule"] is None
    elif incidents_srv.name != "Some closed":
        assert (data["fail_rate"]["failed"], data["fail_rate"]["deploys"]) == (1, 2)


@pytest.mark.parametrize("incidents_srv", ["A shift stands"], indirect=True)
def test_end_the_shift_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right(incidents_srv):
    """Cara holds no right: her `shift end` is refused, naming who may. Ann's is kept on the ledger as her, shows as
    said on the stored screen before any re-read, and the watch's next pass records it as her word and ends the shift."""
    from mandately.core import words as core_words
    h_cara = sign_in(incidents_srv, "tok-cara")[0]
    status, _, refused = call(incidents_srv, "POST", "/api/word", {"issue": HISTORY_CONTROL, "text": "shift end"},
                              headers=h_cara)
    assert status == 403 and "people.yml" in refused["error"], refused
    h = sign_in(incidents_srv, "tok-ann")[0]
    before = _incidents(incidents_srv)
    status, _, said = call(incidents_srv, "POST", "/api/word", {"issue": HISTORY_CONTROL, "text": "shift end"}, headers=h)
    assert status == 200, said
    led = SQLiteLedger(incidents_srv.ledger)
    try:
        assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [(OWNER, HISTORY_CONTROL, "shift end")]
    finally:
        led.db.close()
    status, _, after = call(incidents_srv, "GET", "/api/incidents", headers=h)   # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"] and after["shift"]["said_at"]
    _history_pass(incidents_srv)
    led = SQLiteLedger(incidents_srv.ledger)
    try:
        rec = [(t.actor, t.verdict) for t in led.transitions() if t.rule == "control.shift_end"]
        assert rec == [(OWNER, "proceed")], rec
        assert [t.rule for t in led.transitions(f"board:{HISTORY_CONTROL}") if t.rule.startswith("shift.")][-1] == \
            "shift.ended"
    finally:
        led.db.close()
    assert current(incidents_srv, "/api/incidents", headers=h)[2]["shift"] is None


@pytest.mark.parametrize("incidents_srv", ["A shift stands"], indirect=True)
def test_incidents_name_people_by_name_never_an_email_or_a_board_id(incidents_srv, browser):
    """A stored screen names people only as the ledger and the rules know them, then by the names Multica gave at a
    sign-in (AGENTS.md, core.names `names`, `incidents.renamed`): Bo's `shift`, said on the page and recorded on the
    watch's pass, reads "Started by Bo Lind", and an incident Ann filed on the board under the `incident` playbook,
    assigned to Bo, is held by Bo Lind, drawn as a person; neither shows an email or the board's id."""
    from mandately.core import engine
    from mandately.core.events import Actor, Event
    h_bo = sign_in(incidents_srv, "tok-bo")[0]
    status, _, said = call(incidents_srv, "POST", "/api/word", {"issue": HISTORY_CONTROL, "text": "shift"}, headers=h_bo)
    assert status == 200, said
    led = SQLiteLedger(incidents_srv.ledger)
    try:
        engine.apply(Event("board", "issue.created", incidents_srv.keeper.clock(), "WX-70",
                           Actor(OWNER, "Ann Smith"), {"title": "Payments page blank for some users", "status": "todo",
                                                       "impact": "C", "assignee": "bo@wexby.test",
                                                       "assignee_type": "member",
                                                       "metadata": {"playbook": "incident", "severity": "sev2"}},
                           id="board:WX-70:created"), policy.load(incidents_srv.rules), led)
    finally:
        led.db.close()
    _history_pass(incidents_srv)
    data = _incidents(incidents_srv)
    word = data["shift"]["word"]
    (filed,) = [i for i in data["incidents"] if i["source"]["kind"] == "board"]
    assert (word["id"], word["by"]) == ("bo@wexby.test", "Bo Lind"), word
    assert (filed["issue"], filed["holder"]["name"], filed["holder"]["kind"]) == ("WX-70", "Bo Lind", "person")
    assert data["shift"]["rule"] == {"file": "shift.yml", "key": "starts_first"}      # a person's `shift` now stands
    frames = _Frames(incidents_srv, browser, 1280, "light", [])
    try:
        frames.show("area:incidents")
        p = frames.page
        assert "Started by Bo Lind at " in p.locator("[data-shift] [data-shift-said]").inner_text()
        card = p.locator("[data-incident='board:WX-70']")
        assert card.locator("[data-holder=person] [data-is=person] .who-n").inner_text() == "Bo Lind"
        shown = p.locator("[data-main]").inner_text()
        assert "@" not in shown and "u2" not in shown.split(), shown
        assert frames.check("area:incidents") == []
    finally:
        frames.page.close()


INCIDENTS_SEEN = {  # what each board scenario shows on top, by its element and the words it holds
    "A shift stands": ("[data-shift] [data-shift-said]", "Raised by WX-100 (critical) at "),
    "No incident": ("[data-none]", "No incident is open The watch reads Sentry, Grafana alert and main's checks."),
    "No alert source": ("[data-no-source]", "Your rules name no alerts source, so incidents are filed on the board by "
                                            "people. Connect Grafana, Sentry or a probe"),
    "Some closed": ("[data-summary] [data-figure=closed]", "3 closed in the last 30 days"),
}
INCIDENT_CARDS = {"A shift stands": 3, "Some closed": 2}           # the open incidents' cards each scenario draws


# A person's acts on an incident (STK-5767): each said through /api/word on the incident's issue, or on the control
# issue to open one, kept as that person's word and recorded by the watch's next pass as the same word on the board.
ACTS = {"triaged": ("triaged", "incident.word.triaged"), "resolved": ("resolved", "incident.word.resolved"),
        "note": ("note: the cache is cold", "incident.word.note"), "fix": ("fix WX-59", "incident.word.fix"),
        "closed": ("closed", "incident.word.closed")}


@pytest.mark.parametrize("act", [*ACTS, "open"])
@pytest.mark.parametrize("incidents_srv", ["A shift stands"], indirect=True)
def test_each_act_on_incidents_is_kept_as_the_persons_word_and_the_pass_records_it_as_the_board_would(incidents_srv, act):
    """Cara holds no `prod`: her act is refused, naming who may. Ann's is kept on the ledger as her word on the
    incident's issue (the control issue to open one), and the watch's next pass records it as the same word said there
    on the board: the incident's row moves, and the screen reads it."""
    from mandately.core import incidents
    from mandately.core import words as core_words
    data = _incidents(incidents_srv)
    inc = next(i for i in data["incidents"] if act == "open" or act in i["acts"])
    issue, (text, rule) = (HISTORY_CONTROL, ("incident sev2: checkout fails", "incident.word.incident")) if act == "open" \
        else (inc["issue"], ACTS[act])
    assert data["acts"]["right"] == "prod" and data["control"] == HISTORY_CONTROL
    status, _, refused = call(incidents_srv, "POST", "/api/word", {"issue": issue, "text": text},
                              headers=sign_in(incidents_srv, "tok-cara")[0])
    assert status == 403 and "needs `prod` in people.yml" in refused["error"], refused
    h = sign_in(incidents_srv, "tok-ann")[0]
    status, _, said = call(incidents_srv, "POST", "/api/word", {"issue": issue, "text": text}, headers=h)
    assert status == 200, said
    led = SQLiteLedger(incidents_srv.ledger)
    try:
        assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [(OWNER, issue, text)]
    finally:
        led.db.close()
    _history_pass(incidents_srv)
    led = SQLiteLedger(incidents_srv.ledger)
    try:
        rec = [(t.actor, t.verdict, t.row_id) for t in led.transitions() if t.rule == rule]
        assert [(a, v) for a, v, _ in rec] == [(OWNER, "proceed")], rec
        row = led.get(rec[0][2])
        if act == "open":
            assert row.data["source"] == incidents.PERSON and row.data["name"] == "checkout fails"
        elif act == "fix":
            assert row.data[incidents.FIXES] == ["WX-59"]
        elif act == "closed":
            assert led.marks(f"{incidents.CLOSE}{issue}") or led.get(f"board:{issue}").closed is not None
    finally:
        led.db.close()
    after = _incidents(incidents_srv)
    mine = next((i for i in after["incidents"] if i["id"] == inc["id"]), None)
    if act == "triaged":
        assert mine["now"]["kind"] != "untriaged" and mine["triaged"]["by"] == OWNER and "triaged" not in mine["acts"]
    elif act == "resolved":
        assert mine["state"] == "resolved" and "resolved" not in mine["acts"]
    elif act == "open":
        assert any(i["source"]["kind"] == incidents.PERSON for i in after["incidents"])


@pytest.mark.parametrize("incidents_srv", ["A shift stands"], indirect=True)
def test_incidents_draws_its_acts_and_open_an_incident_at_400_and_1280_px_light_and_dark(incidents_srv, browser, tmp_path):
    """Each open incident's acts (Mark triaged, Mark resolved, Close, a note and its fix) and Open an incident, framed as
    `area-incidents-acts-...`; Mark triaged asks first and, said, is off with its said line, and a note is said the
    same way once written; one without `prod` sees every act off, naming who may."""
    into = _shots(tmp_path)
    wrong = {}
    data = _incidents(incidents_srv)
    inc = next(i for i in data["incidents"] if "triaged" in i["acts"])
    assert [i["issue"] for i in data["incidents"] if "triaged" in i["acts"]] == [inc["issue"]]  # the untriaged one
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(incidents_srv, browser, width, scheme, into)
            try:
                frames.show("area:incidents")
                p = frames.page
                acts = p.locator(f"[data-main] [data-acts='{inc['id']}']")
                assert acts.locator("[data-word=triaged] button").inner_text() == "Mark triaged"
                assert acts.locator("[data-typed]").count() == 0                     # folded at rest
                assert acts.locator("[data-more]").count() == 1
                assert p.locator("[data-open-one] [data-open-missing]").count() == 1
                frames.save("area-incidents-acts")
                found = frames.check("area:incidents")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong
    frames = _Frames(incidents_srv, browser, 1280, "light", into)
    try:
        frames.show("area:incidents")
        p = frames.page
        acts = p.locator(f"[data-main] [data-acts='{inc['id']}']")
        acts.locator("[data-word=triaged] button").click()
        p.locator(".confirm .btn.primary").click()
        acts.locator("[data-word=triaged] button[data-said]").wait_for()
        acts.locator("[data-more] button").first.click()                     # the note and the fix: folded at rest
        acts.locator("[data-typed=note] input").fill("the cache is cold")
        acts.locator("[data-word=note] button").click()
        p.locator(".confirm .btn.primary").click()
        acts.locator("[data-typed=note] [data-missing]").wait_for()        # said: the field is clear for the next
        p.locator("[data-open-one] [data-open-name]").fill("checkout fails")
        assert p.locator("[data-open-one] [data-word] button").inner_text() == "Open the incident"
        frames.save("area-incidents-acts-said")
    finally:
        frames.page.close()
    led = SQLiteLedger(incidents_srv.ledger)
    try:
        from mandately.core import words as core_words
        assert [(s.ref, s.text) for _, s in core_words.waiting(led)] == [(inc["issue"], "triaged"),
                                                                         (inc["issue"], "note: the cache is cold")]
    finally:
        led.db.close()


def _shown(p, where: str) -> str:
    return " ".join(p.locator(where).first.inner_text().replace("`", "").split())


@pytest.mark.parametrize("incidents_srv", list(INCIDENTS_SEEN), indirect=True)
def test_incidents_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(incidents_srv, browser, tmp_path):
    """Each scenario of AppIncidents, framed at both widths and schemes as the headless check frames a screen: the line
    of numbers first, what it shows on top, what is open now (each open incident a card with a rule with its file and
    its path) beside the table by source with the change fail rate this week, its "as of", no console error and no
    sideways scroll (STK-5188, on the rows of STK-3719). The frames are `area-incidents-<scenario>-<width>-<scheme>.png`,
    with MAND_SHOTS_DIR set in that folder too."""
    into = _shots(tmp_path)
    wrong = {}
    data = _incidents(incidents_srv)
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(incidents_srv, browser, width, scheme, into)
            try:
                frames.show("area:incidents")
                p = frames.page
                where, says = INCIDENTS_SEEN[incidents_srv.name]
                shown = _shown(p, where)
                assert shown.startswith(says), (where, shown)
                assert p.locator("[data-incidents] > *").first.get_attribute("data-summary") is not None
                live = sum(1 for i in data["incidents"] if i["state"] != "resolved")     # as the menu counts them
                closing = len(data["incidents"]) - live
                assert [_shown(p, f"[data-summary] [data-figure={f}]") for f in ("open", "closed", "fixed")] == [
                    f"{live} open now", f"{len(data['closed'])} closed in the last 30 days",
                    f"{sum(1 for i in data['closed'] if i['fix'])} of them had a fix"]
                assert p.locator("[data-summary] [data-figure=closing]").count() == (1 if closing else 0)
                if closing:
                    assert _shown(p, "[data-summary] [data-figure=closing]") == f"{closing} resolved, not closed yet"
                cards = p.locator("[data-main] [data-incident]")
                assert cards.count() == INCIDENT_CARDS.get(incidents_srv.name, 0)
                assert p.locator("[data-open-now]").get_attribute("data-open-now") == str(cards.count())
                for k in range(cards.count()):
                    assert cards.nth(k).locator(".from").count() >= 3 and cards.nth(k).locator(".pstep").count() == 5
                assert p.locator("[data-main] [data-as-of]").count() >= 1
                if incidents_srv.name == "A shift stands":
                    assert p.locator("[data-incident] [data-now=untriaged]").inner_text().startswith("untriaged ")
                    assert p.locator("[data-incident] [data-now=fix]").inner_text() == "fix WX-59 in review"
                    assert p.locator("[data-shift] [data-word='shift end'] button").first.is_enabled()
                    assert "It ends when WX-100 is resolved." in shown
                if incidents_srv.name in ("No incident", "No alert source"):
                    assert _shown(p, "[data-fail-rate]").startswith("Change fail rate this week: 1 of 2 deploys.")
                frames.save("area-incidents")
                found = frames.check("area:incidents")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("incidents_srv", ["Some closed", "A shift stands"], indirect=True)
def test_the_incidents_closed_in_the_last_30_days_go_under_the_open_ones_by_week_each_opening_to_its_issue(
        incidents_srv, browser, tmp_path):
    """Some closed (STK-4024, redrawn by STK-5188): under what is open now and the table by source, the three closed in
    the last 30 days, by the week each opened, each week a group whose heading says its count and how many had a fix.
    Each incident is one line, the newest first: its severity and name, its source, how long it was open and how it
    ended, its fix where it had one; its chevron opens it in place to its path, when it opened and closed, who held it,
    the rules it reads, its issue and its fix, each linked. Under the list, the rules it reads. A folded week still says
    its count. With none closed (A shift stands), no list. Framed at 1280 light and 400 dark, as
    `area-incidents-closed-<scenario>-<width>-<scheme>.png` and `...-open-...`."""
    into = _shots(tmp_path)
    for width, scheme in ((1280, "light"), (400, "dark")):
        frames = _Frames(incidents_srv, browser, width, scheme, into)
        try:
            frames.show("area:incidents")
            p = frames.page
            closed = p.locator("[data-main] [data-closed]")
            if incidents_srv.name == "A shift stands":
                assert closed.count() == 0
                return
            assert p.locator("[data-main] [data-in-top] ~ [data-closed]").count() == 1      # under the open ones
            assert closed.get_attribute("data-closed") == "3"
            week = closed.locator("[data-week-group]")
            assert week.count() == 1
            assert re.fullmatch(r"\d{1,2}( [A-Z][a-z]{2})? to \d{1,2} [A-Z][a-z]{2} 3 1 with a fix",        # the kit
                                _shown(week, ".grp-h"), re.I), _shown(week, ".grp-h")     # draws a name in capitals
            lines = closed.locator("[data-closed-incident]")
            assert lines.count() == 3 and lines.first.is_visible()
            assert [lines.nth(k).get_attribute("data-row") for k in range(3)] == ["WX-102", "WX-101", "WX-100"]
            source = " Grafana alert" if width > 760 else ""                             # a phone leaves it out
            assert _shown(lines.nth(1), ".orow-line") == f"Warning Webhook retries piling up{source} 16 min Fixed by WX-59"
            assert lines.nth(0).locator("[data-fix]").count() == 0
            assert [lines.nth(k).locator("[data-outcome]").get_attribute("data-outcome") for k in range(3)] == ["done"] * 3
            assert [_shown(lines.nth(k), "[data-outcome]") for k in range(3)] == ["Done", "Fixed by WX-59", "Done"]
            assert lines.nth(1).locator("[data-path]").get_attribute("data-path") == "open triaging closed"
            assert lines.locator("a[data-issue]").count() == 0                         # its links wait to be opened
            assert set(closed.locator("[data-closed-rules] [data-rule]").evaluate_all(RULE_OF)) == {
                "cli/incidents.py CLOSED_DAYS", "lifecycle.yml incident.states", "core/incidents.py fixes_incident"}
            assert frames.check("area:incidents") == []
            frames.save("area-incidents-closed")
            for k in range(3):
                lines.nth(k).locator(".orow-chev").click()
            assert [lines.nth(k).locator("[data-closed-issue] a[data-issue]").get_attribute("data-issue")
                    for k in range(3)] == ["WX-102", "WX-101", "WX-100"]
            assert all(lines.nth(k).locator("[data-closed-issue] a[data-issue]").get_attribute("href") for k in range(3))
            opened = lines.nth(1)
            assert _shown(opened, "[data-closed-fix]") == "Its fix: WX-59, closed"
            assert re.fullmatch(r"\d{1,2} Nov, \d\d:\d\d, fixed by WX-59", _shown(opened, "[data-closed-at]"))
            assert opened.locator("[aria-label='Its path'] li").evaluate_all("els => els.map((e) => e.dataset.stepState)") \
                == ["open", "triaging", "waiting", "resolved", "closed"]
            assert {"lifecycle.yml incident.states", "core/incidents.py fixes_incident"} <= set(
                opened.locator("[data-closed-detail] [data-rule]").evaluate_all(RULE_OF))
            assert "Ops" in opened.locator("[data-closed-detail]").inner_text()
            assert frames.check("area:incidents") == []
            frames.save("area-incidents-closed-open")
            week.locator(".grp-h").click()                                           # folded, its count still said
            assert week.locator(".grp-h").get_attribute("aria-expanded") == "false"
            assert not lines.first.is_visible() and week.locator("[data-group-count]").inner_text() == "3"
        finally:
            frames.page.close()


@pytest.mark.parametrize("incidents_srv", ["Some closed"], indirect=True)
def test_the_table_by_source_counts_each_sources_closed_incidents_their_median_time_open_and_fixes(incidents_srv,
                                                                                                  browser):
    """STK-5188: beside what is open now, each source's incidents closed in the last 30 days: how many, the median of
    how long they were open and how many had a fix, the busiest first, then a source the rules name that closed none.
    Here Grafana closed 2 (open 18 and 16 min, one fixed by WX-59) and Sentry 1 (16 min)."""
    frames = _Frames(incidents_srv, browser, 1280, "light", [])
    try:
        frames.show("area:incidents")
        rows = frames.page.locator("[data-by-source] tbody tr")
        assert [" ".join(rows.nth(k).inner_text().split()) for k in range(rows.count())] == [
            "Grafana alert 2 16 min 1", "Sentry 1 16 min 0"]
        assert frames.check("area:incidents") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("incidents_srv", ["A shift stands"], indirect=True)
def test_end_the_shift_is_switched_off_for_one_who_may_not_say_it_naming_who_may(incidents_srv, browser):
    incidents_srv.token = "tok-cara"
    frames = _Frames(incidents_srv, browser, 1280, "light", [])
    try:
        frames.show("area:incidents")
        off = frames.page.locator("[data-shift] [data-word='shift end'] [data-may-not=release]")
        assert off.locator("button").is_disabled()
        assert off.locator("[data-may-who]").inner_text().endswith("may say shift end, as people.yml roles.release says.")
        assert frames.check("area:incidents") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("incidents_srv", ["A shift stands"], indirect=True)
def test_end_the_shift_keeps_its_question_when_a_read_lands_under_it(incidents_srv, browser):
    """A read that landed between End the shift and its confirm drew the word idle under the click on today's page
    (STK-3915): the question stays up while the stack's push makes the screen read again (screens/held.py), and the
    confirm says the word."""
    frames = _Frames(incidents_srv, browser, 1280, "light", [])
    try:
        frames.show("area:incidents")
        p = frames.page
        say_under_a_read(p, p.locator("[data-shift] [data-word='shift end']"), "/api/incidents", incidents_srv)
        assert frames.check("area:incidents") == []
    finally:
        frames.page.close()


# --- each list equal to its source (STK-4502, section 2's rows 2.87 and 2.114) -----------------------------------------
@pytest.mark.parametrize("upto", ["A shift stands", "No incident", "Some closed"])
def test_every_incident_an_alert_opened_is_listed_open_or_closed_as_the_ledger_keeps_it(tmp_path, upto):
    """Work > Incidents read against the incident rows the watch wrote (core.incidents), in each of the board's three
    scenarios, through cli/incidents.py `data` alone: every open incident an alert opened is listed, and every one that
    closed in the last CLOSED_DAYS days under Closed, smoke tests left out; each with its severity at opening, the
    severity it last fired at where that differs, how often it fired again, and its source naming its own entry of
    connections.yml `alerts`."""
    from mandately.cli import incidents as incidents_cli
    from mandately.core import incident_reads, incidents, reads
    from mandately.core.yamlio import yaml_load
    from test_reads import INCIDENT_CONNECTIONS, PINNED, make_incidents
    led = SQLiteLedger(tmp_path / "incidents.db")
    pol, now = make_incidents(tmp_path, led, upto, start=PINNED)
    conns = yaml_load(INCIDENT_CONNECTIONS)
    out = incidents_cli.data(pol, reads.read(led), conns, now, "WX-999")
    rows = [r for r in incidents.incidents(led) if not r.data.get("smoke")]
    since = now - datetime.timedelta(days=incidents_cli.CLOSED_DAYS)
    alerted = lambda xs: {i["id"] for i in xs if i["id"].startswith("incident:")}       # noqa: E731
    assert alerted(out["incidents"]) == {r.id for r in rows if r.closed is None}
    assert alerted(out["closed"]) == {r.id for r in rows if r.closed is not None and r.closed >= since}
    wheres = incident_reads._wheres(conns)
    for i in [*out["incidents"], *out["closed"]]:
        if not i["id"].startswith("incident:"):
            continue
        row = led.get(i["id"])
        latest = (row.data.get("latest") or {}).get("severity")
        assert i["severity"] == (row.data.get("severity") or "")
        assert i["latest_severity"] == (latest if latest and latest != i["severity"] else None)
        assert i["again"] == len([x for x in row.data.get("again") or [] if "reopened" not in x])
        assert i["source_rule"] == {"file": "connections.yml", "key": wheres[row.data["source"]]}


def test_sentrys_fatal_ranks_first_and_a_burst_by_its_most_severe_alert():
    """The severities as the sources give them (adapters/sentry.py's levels `fatal` to `debug`): `fatal` comes before
    `critical` and `debug` after `info`, and a burst's severities joined by commas (core.incidents `_open_burst`) rank as
    its most severe."""
    from mandately.core import incident_reads
    ranked = sorted(["info", "warning", "debug", "critical", "fatal", "info, error", "unknown"],
                    key=incident_reads._rank)
    assert ranked == ["fatal", "critical", "info, error", "warning", "info", "debug", "unknown"]


def _menu(srv) -> dict:
    """The menu's counts as the stack gives them (/api/counts), read with no stored screen (cli/page.py `Page.counting`)."""
    status, _, data = call(srv, "GET", "/api/counts", headers=sign_in(srv, srv.token)[0])
    assert status == 200 and data["failed"] == {}, data
    return data["counts"]


@pytest.mark.parametrize("incidents_srv", INCIDENT_SCENARIOS, indirect=True)
def test_the_menus_count_is_the_number_incidents_draws_read_on_its_own(incidents_srv):
    """STK-4782: the count beside Incidents is a small read of its own (cli/incidents.py `counted`: `opened` alone,
    never the closed ones, the change fail rate, the shift or the stored screen), equal to what the screen draws: the
    incidents open now that are not resolved."""
    drawn = sum(1 for i in _incidents(incidents_srv)["incidents"] if i["state"] != "resolved")
    assert _menu(incidents_srv)["area:incidents"] == (drawn or None)
    assert drawn or incidents_srv.name in ("No incident", "No alert source"), incidents_srv.name
