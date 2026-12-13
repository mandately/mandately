"""Settings > Integrations (ui/src/screens/integrations/, cli/integrations.py): its place in the menu, its rows of the
headless check (cli/page.py), and the canvas's AppIntegrations: the board's two scenarios and the inventory's eleven
(STK-3733). Its other tests are tests/test_integrations.py."""
from __future__ import annotations

import datetime
import json
import shutil
import threading
from datetime import timedelta

import pytest

from conftest import no_filing
from mandately.cli import admin
from mandately.cli import ready as ready_cli
from mandately.core import policy, watch
from mandately.core.ledger import SQLiteLedger
from stack_page import (ENV, HISTORY_CONTROL, MADE, SCHEMES, WIDTHS, _Frames, _listed, _shots, _slug,  # noqa: F401
                        _team_rules, made_weeks, on_laptop, pinned, scenario, scenario_files)
from test_signin import call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:integrations": ("Setup", "Integrations", 20)}


def _card(p, key: str):
    """A card's connection, opened in its drawer at its own address (the click rule, /settings/integrations/<key>): a
    drawer open over the gallery is closed first, as a person closes it before picking another card."""
    if p.locator("[data-drawer]").count():
        p.keyboard.press("Escape")
        p.locator("[data-drawer]").wait_for(state="detached")
    p.locator(f"[data-integrations] [data-card={key}]").click()
    panel = p.locator(f"[data-drawer=connection] [data-panel={key}]")
    panel.wait_for()
    return panel
FRAMED = {"area:integrations": ("Integrations", _listed("Integrations"))}
FRAMED_AT = {"area:integrations": 240}


# --- Settings > Integrations (STK-3733, the canvas's AppIntegrations; UI2, UI28, UI30, UI31, UI34) ---------------------
# The board's two scenarios over the made week and a team that connects what the canvas draws (Multica and its control
# issue, GitHub, Grafana and Sentry, OpenRouter, Google Chat and Hetzner): Nothing missing, where the stack's setup check
# read every piece and the watch read each alerts source in each of its passes, and Something missing, where the check
# found the wake hook missing and Sentry answered the watch's first pass only, then failed every pass while the board's
# cursor moved on. Each card's status is proven by those readings and marks; every card names its rules, every setting
# where its value comes from, and no secret's value reaches the page.
INTEGRATIONS_BOARD = ("Nothing missing", "Something missing")
INTEGRATIONS_CONNECTIONS = (
    f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n  writes: true\n"
    "git:\n  kind: github\n  repos: [wexby/api, wexby/web]\n"
    "alerts:\n  - {kind: grafana, url: \"https://grafana.wexby.test\"}\n"
    "  - {kind: sentry, org: wexby, environment: production}\n"
    "spend:\n  kind: openrouter\nnotify:\n  kind: googlechat\n  writes: true\ncloud:\n  kind: hetzner\n  writes: true\n")
# Notices: the same team with two notice rules, whose chat took the asks the watch pushed and refused its incidents
NOTICE_RULES = ("  rules:\n    - {id: asks, when: [kind_ask], then: push, why: an ask waits for a person's word}\n"
                "    - {id: quiet-incidents, when: [kind_incident.*], match: sentry, then: hold, why: Sentry's own mail "
                "tells us}\n")
INTEGRATIONS_SECRETS = {"MULTICA_TOKEN": "mul_secret0value", "GRAFANA_TOKEN": "glsa_secret0value",
                        "SENTRY_AUTH_TOKEN": "sntrys_secret0value", "OPENROUTER_PROVISIONING_KEY": "sk-or-secret0value",
                        "GOOGLE_CHAT_WEBHOOK_URL": "https://chat.googleapis.com/v1/spaces/secret0path",
                        "HCLOUD_TOKEN": "hcloud_secret0value"}


def _setup_pieces(wake: str = "ok") -> list:
    """A setup check the stack ran where the daemon runs: each piece of the canvas's AppSetup, the wake hook as given."""
    P = ready_cli.Piece
    return [P("multica", "Multica", "ok", "workspace wexby, signed in as the Mandately account"),
            P("account", "The Mandately account", "ok", "an admin of the workspace"),
            P("daemon", "The daemon", "ok", "1 Claude Code runtime online: wexby"),
            P("github", "The GitHub token", "ok", "reads wexby/api and wexby/web"),
            P("push", "Git push access", "ok", "git may push to origin"),
            P("statuses", "Commit statuses", "ok", "the token may post the merge check"),
            P("protection", "Branch protection", "ok", "main requires mandately/merge-check"),
            P("signin", "Claude Code's sign-in", "ok", "signed in for the daemon's user, and Claude answered one "
                                                      "short turn"),
            P("path", "Claude Code on the daemon's path", "ok", "claude 2.1 on the daemon's PATH"),
            P("wake", "The wake hook", "ok", "in ~/.claude/settings.json") if wake == "ok" else
            P("wake", "The wake hook", "missing", "not in ~/.claude/settings.json, so a run a person's word wakes "
                                                  "spends a turn on it", "To add it now, run mand wake install as the "
                                                                         "user that runs the daemon.",
              command="mand wake install"),
            P("chat", "The team chat", "ok", "googlechat, with the webhook's address in GOOGLE_CHAT_WEBHOOK_URL"),
            P("cloud", "The cloud for test boxes", "ok", "hetzner, with HCLOUD_TOKEN")]


@pytest.fixture
def integrations_board(request, tmp_path, monkeypatch, multica, made_weeks):  # noqa: F811
    """The stack's page in one of the board's two scenarios, signed in as Ann (the owner), over the made week read by
    three watch passes an hour apart up to now, each reading Grafana and Sentry (`_alerts_passes`), with the stack's
    setup check, Openrouter's bills read an hour ago and the scheduler's beat kept on the ledger; Something missing has
    the wake hook missing, and Sentry failing every pass after the first."""
    from mandately.core import notify, spend
    for k, v in INTEGRATIONS_SECRETS.items():
        monkeypatch.setenv(k, v)
    notices = request.param == "Notices"
    conns = INTEGRATIONS_CONNECTIONS.replace("googlechat\n  writes: true\n", "googlechat\n  writes: true\n" +
                                             NOTICE_RULES) if notices else INTEGRATIONS_CONNECTIONS
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": conns})
    state = tmp_path / "state"
    state.mkdir()
    shutil.copy(made_weeks("week"), state / "ledger.db")
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", request.param, "tok-ann"
    pinned(srv, MADE)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    missing = request.param == "Something missing"
    now = srv.keeper.clock()
    _alerts_passes(srv, now, sentry_fails=missing)
    led = SQLiteLedger(srv.ledger)
    try:
        ready_cli.record(led, _setup_pieces("missing" if missing else "ok"), "stack", now - timedelta(hours=3),
                         "ann@wexby.test")
        led.set_mark(f"{spend.READ}openrouter", json.dumps({"ok": (now - timedelta(hours=1)).isoformat(),
                                                            "tried": (now - timedelta(days=6)).isoformat()}))
        led.set_mark(notify.BEAT, json.dumps({"beat": (now - timedelta(minutes=2)).isoformat()}))
        if notices:
            _notice_passes(srv, led, now)
    finally:
        led.db.close()
    yield srv
    srv.shutdown()
    srv.server_close()


class _Chat:
    """Google Chat as the watch pushes to it: it takes each notice but an incident's, which it answers 503."""
    name = "googlechat"

    def __init__(self):
        self.took = []

    def push(self, n) -> None:
        if n.kind.startswith("incident."):
            raise RuntimeError("Google Chat answered 503 (Service Unavailable)")
        self.took.append(n.key)


def _notice_passes(srv, led, now: datetime.datetime) -> None:
    """Two notice passes of the watch over the made week with an open incident from Grafana and one from Sentry, ten
    minutes apart and the last one now (core.notify `run`, with the board's writes on), by the team's notice rules: the
    asks pushed, Sentry's incident held, Grafana's not taken and tried again."""
    from mandately.cli import local
    from mandately.core import notify
    from mandately.core.ledger import Row
    for source, name in (("grafana", "API errors"), ("sentry", "Checkout crash")):    # an open incident of each source
        led.put(Row(id=f"incident:{source}:1", kind="incident", state="open", opened=now - timedelta(hours=1),
                    updated=now - timedelta(hours=1), data={"key": f"{source}-1", "name": name, "source": source,
                                                            "severity": "high"}))
    pol, conf = policy.load(srv.rules), notify.settings(local.load_connections(srv.rules)["notify"])
    for m in (10, 0):
        notify.run([_Chat()], conf, pol, led, now - timedelta(minutes=m), on=True)


def _alerts_passes(srv, now: datetime.datetime, sentry_fails: bool) -> None:
    """Three passes of the watch, two hours ago, one hour ago and now, each reading Grafana and Sentry as the stack's
    watch does (core.incidents `run`, its cursor moved only once the source answered); with `sentry_fails`, Sentry
    answers the first and refuses each one after, as a revoked token does."""
    from mandately.core import incidents
    from test_reads import Firing
    from test_words import Quiet

    class Refuses(Firing):
        fails = False

        def firing(self):
            if self.fails:
                raise RuntimeError("sentry: Sentry answered 401 (Unauthorized)")
            return super().firing()
    sentry = Refuses("sentry")
    led = SQLiteLedger(srv.ledger)
    try:
        for h in (2, 1, 0):
            watch.run_once(no_filing(policy.load(srv.rules)), led, Quiet(), now=now - timedelta(hours=h),
                           start=now - timedelta(hours=2, minutes=5) if h == 2 else None, control_issue=HISTORY_CONTROL,
                           alerts=[(Firing("grafana"), incidents.Settings("grafana")),
                                   (sentry, incidents.Settings("sentry"))])
            sentry.fails = sentry_fails
    finally:
        led.db.close()


def _integrations(srv, token="tok-ann") -> dict:
    status, _, data = current(srv, "/api/integrations", headers=sign_in(srv, token)[0])
    assert status == 200, data
    return data


def _panel(srv, key: str, token="tok-ann") -> dict:
    """A card's panel, read as its drawer opens (/api/connection?key=, STK-5474): what the watch keeps, what it changes."""
    status, _, data = current(srv, f"/api/connection?key={key}", headers=sign_in(srv, token)[0])
    assert status == 200, data
    return data


def _cards(data: dict) -> dict[str, dict]:
    return {i["key"]: i for c in data["cats"] for i in c["items"]}


# Each board scenario's cards, as the canvas draws them: (status, tone). A connection the team's rules leave out is
# "Not used by your rules" (UI28), whichever scenario.
INTEGRATIONS_STATUS = {
    "multica": ("Connected", "ok"), "control": (f"On {HISTORY_CONTROL}", "ok"), "github": ("Connected", "ok"),
    "merge_check": ("Required on main", "ok"), "claude": ("Proven", "ok"), "hatchet": ("Online", "ok"),
    "grafana": ("Connected", "ok"), "sentry": ("Connected", "ok"), "openrouter": ("Connected", "ok"),
    "googlechat": ("Connected", "ok"), "hetzner": ("Connected", "ok"), "github_app": ("Not used by your rules", ""),
    "probe": ("Not used by your rules", ""), "slack": ("Not used by your rules", ""),
    "github_actions": ("Not used by your rules", ""), "aws": ("Not used by your rules", "")}


@pytest.mark.parametrize("integrations_board", INTEGRATIONS_BOARD, indirect=True)
def test_integrations_reads_each_board_scenario_with_the_rule_and_file_on_every_row(integrations_board):
    data = _integrations(integrations_board)
    missing = integrations_board.name == "Something missing"
    assert datetime.datetime.fromisoformat(data["as_of"]) and data["reading"] is False
    cards = _cards(data)
    want = {**INTEGRATIONS_STATUS, **({"sentry": ("To fix", "bad")} if missing else {})}
    assert {k: (cards[k]["status"], cards[k]["tone"]) for k in want} == want
    # the banner: nothing is missing, or the first missing piece with its fix, as mand ready ends
    s = data["setup"]
    assert (s["says"], s["where"], data["count"]) == (
        ("First missing: the wake hook.", "stack", "1 to fix") if missing else ("Nothing is missing.", "stack",
                                                                                 "nothing missing"))
    assert (s["first"] or {}).get("fix", "") == ("To add it now, run mand wake install as the user that runs the "
                                                 "daemon." if missing else "")
    assert (s["first"] or {}).get("command", "") == ("mand wake install" if missing else "")    # what Copy the fix copies
    # the last error in words, from the watch's mark; the panel opens on the first card to fix
    # Sentry failed every pass after the first while the board's cursor moved: To fix from its own cursor, never
    # Connected from the board's pass; the words it answered are kept nowhere, so none are shown
    from mandately.cli import integrations as integrations_cli
    sentry = _panel(integrations_board, "sentry")                   # its panel, read as its drawer opens (STK-5474)
    facts = sentry["facts"]
    two_h = datetime.datetime.fromisoformat(facts["watched"]) - timedelta(hours=2)   # the first of three passes
    assert facts["alerts"] == {"grafana": facts["watched"], "probe": None,
                               "sentry": two_h.isoformat() if missing else facts["watched"]}
    assert cards["sentry"]["error"] == ({"why": f"the watch has not read Sentry since {integrations_cli._day(two_h)}",
                                         "since": two_h.isoformat(), "by": "watch", "unread": True,
                                         "passed": facts["watched"]} if missing else None)
    assert data["first"] == ("sentry" if missing else "github")
    # every card names its rules (UI31): a connection its connections.yml entry first, the setup check's pieces after
    assert all(c["rules"] and all(r["file"] and r["key"] for r in c["rules"]) for c in cards.values()), cards
    assert cards["sentry"]["rules"] == [{"file": "connections.yml", "key": "alerts[1]"},
                                        {"file": "core/passes.py", "key": "unconnected"},
                                        {"file": "core/incidents.py", "key": "run"}]
    assert cards["claude"]["rules"] == [{"file": "cli/ready.py", "key": k} for k in ("signin", "path", "wake")]
    assert cards["hatchet"]["rules"] == [{"file": "schedule.yml", "key": "jobs"}, {"file": "core/notify.py", "key": "beat"}]
    assert all(p["rule"] == {"file": "cli/ready.py", "key": p["key"]} for p in s["pieces"])
    # each setting with where its value comes from (UI30): the team's file, the source's own place in its list
    # (STK-4072), each secret by name with where it is found
    got = {k: sentry["edits"]["settings"][json.dumps(["connections.yml", "alerts", "1", k], separators=(",", ":"))]
           for k in ("org", "environment")}
    assert {k: (w["value"], w["line"]) for k, w in got.items()} == {
        k: (v, f"team · connections.yml · alerts.1.{k} · this one counts") for k, v in (("org", "wexby"),
                                                                                       ("environment", "production"))}
    assert cards["sentry"]["secrets"] == [{"name": "SENTRY_AUTH_TOKEN", "found": True, "held": []}]
    assert cards["multica"]["secrets"] == [{"name": "MULTICA_TOKEN", "found": True, "held": ["stack:mandately"]}]
    text = json.dumps([data, *(_panel(integrations_board, k) for k in cards)])
    assert not [v for v in INTEGRATIONS_SECRETS.values() if v in text]


@pytest.mark.parametrize("integrations_board", ["Nothing missing"], indirect=True)
def test_integrations_chat_and_cloud_with_no_setup_check_reading_are_not_checked_yet(integrations_board):
    """The watch only builds a team chat and the cloud: once the stack's check reads neither, Google Chat and Hetzner
    are Not checked yet, though the watch passed just now and still proves Grafana by its own read."""
    led = SQLiteLedger(integrations_board.ledger)
    try:
        ready_cli.record(led, [p for p in _setup_pieces() if p.key not in ("chat", "cloud")], "stack",
                         integrations_board.keeper.clock(), "ann@wexby.test")    # replaces the stack's last
    finally:
        led.db.close()
    data = _integrations(integrations_board)
    cards = _cards(data)
    assert _panel(integrations_board, "grafana")["facts"]["watched"] is not None
    assert {k: (cards[k]["status"], cards[k]["pieces"]) for k in ("googlechat", "hetzner")} == {
        "googlechat": ("Not checked yet", []), "hetzner": ("Not checked yet", [])}
    assert cards["grafana"]["status"] == "Connected"


@pytest.mark.parametrize("integrations_board", ["Notices"], indirect=True)
def test_the_team_chats_card_reads_each_notice_the_watch_keeps_and_the_rules_that_decided_them(integrations_board):
    """Section 2's row 2.104 (STK-4503): Google Chat's card reads every notice core.notify keeps a mark of, pushed, held
    or not taken, each with the rule that decided it and its why; what it did not take is what `mand health` names
    (`unpushed_notices`), oldest first; its notice rules are the file's rows in order, then `other`, each with its
    place; and Test is offered."""
    from mandately.core import health, notify
    data = _integrations(integrations_board)
    card = _cards(data)["googlechat"]
    led = SQLiteLedger(integrations_board.ledger)
    try:
        now = integrations_board.keeper.clock()
        marks = {k.removeprefix(f"{notify.MARK}googlechat:"): json.loads(v)
                 for k, v in led.marks(f"{notify.MARK}googlechat:").items()}
        failed = notify.failed(led)
        (unpushed,) = [f for f in health.check(policy.load(integrations_board.rules), led, now, now - timedelta(days=7))
                       if f.kind == "unpushed_notices"]
    finally:
        led.db.close()
    got = _panel(integrations_board, "googlechat")["facts"]["notices"]["googlechat"]
    assert {n["key"]: (n["state"], n["rule"], n["why"]) for n in got} == \
        {k: (m["state"], m["rule"], m["why"]) for k, m in marks.items()}
    states = {n["state"] for n in got}
    assert {"pushed", "held", "failed"} <= states, states
    assert all(n["rule"] == "asks" for n in got if n["kind"] == "ask")
    assert all((n["state"], n["rule"]) == ("held", "quiet-incidents") for n in got if "sentry" in (n["text"] or ""))
    taken = [n for n in got if n["state"] == "failed"]
    assert [n["key"] for n in taken] == [m["key"] for m in failed] == unpushed.units
    assert all(n["error"] == "Google Chat answered 503 (Service Unavailable)" and n["tries"] == 2 for n in taken)
    assert got[:len(taken)] == taken                    # what it did not take first, as mand health lists it
    assert card["notice_rules"] == {"error": None, "rows": [
        {"id": "asks", "when": ["kind_ask"], "match": None, "then": "push", "why": "an ask waits for a person's word",
         "quiet": True, "every_h": None, "rule": {"file": "connections.yml", "key": "notify.rules[0]"}},
        {"id": "quiet-incidents", "when": ["kind_incident.*"], "match": "sentry", "then": "hold",
         "why": "Sentry's own mail tells us", "quiet": True, "every_h": None,
         "rule": {"file": "connections.yml", "key": "notify.rules[1]"}},
        {"id": "other", "when": [], "match": None, "then": "push", "why": notify.other_rule().why, "quiet": True,
         "every_h": notify.OTHER_EVERY_H, "rule": {"file": "core/notify.py", "key": "other_rule"}}]}
    assert card["test"] and card["status"] == "To fix" and {"file": "core/notify.py", "key": "failed"} in card["rules"]
    assert all("to" not in n for n in got)              # never whom an ask is for


@pytest.mark.parametrize("integrations_board", ["Notices"], indirect=True)
def test_the_team_chats_card_draws_its_notices_and_rules_at_400_and_1280_px_light_and_dark(integrations_board, browser,
                                                                                            tmp_path):
    """The card's panel, framed at both widths and schemes: what it did not take first with why and its tries, each
    notice with the rule that decided it, the notice rules in order with their place, and Test."""
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(integrations_board, browser, width, scheme, into)
            try:
                frames.show("area:integrations")
                panel = _card(frames.page, "googlechat")
                box = panel.locator("[data-notices=googlechat]")
                first = box.locator("[data-notice]").first
                assert first.get_attribute("data-notice-state") == "failed"
                assert first.locator("[data-notice-said]").inner_text().startswith(
                    "Google Chat did not take it: Google Chat answered 503 (Service Unavailable). Tried 2 times since ")
                assert first.locator("[data-rule='core/notify.py other_rule']").count() == 1
                held = box.locator("[data-notice-state=held]").first
                assert held.locator("[data-rule='connections.yml notify.rules[1]']").count() == 1
                assert held.locator("[data-notice-said]").inner_text() == \
                    "Held by the rule quiet-incidents: Sentry's own mail tells us. A held notice is never pushed."
                assert box.locator("[data-notice-rule]").evaluate_all("els => els.map(e => e.dataset.noticeRule)") == \
                    ["asks", "quiet-incidents", "other"]
                assert box.locator("[data-notice-rule=asks]").inner_text().startswith(
                    "asks: push when kind_ask. An ask waits for a person's word.")
                assert panel.locator("[data-test=googlechat]").count() == 1
                frames.save("area-integrations-notices")
                found = frames.check("area:integrations")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


INTEGRATIONS_SEEN = {  # what each board scenario draws: the banner's words, and the panel it opens on with its first line
    "Nothing missing": ("Nothing is missing.", "github", "Connected, read 3 h ago"),
    "Something missing": ("First missing: the wake hook.", "sentry", "The watch has not read Sentry since "),
}


@pytest.mark.parametrize("integrations_board", INTEGRATIONS_BOARD, indirect=True)
def test_integrations_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(integrations_board, browser, tmp_path):
    """Each scenario of AppIntegrations, framed at both widths and schemes as the headless check frames a screen: the
    banner, the gallery by what each connection does with one status per card, the panel of the first card to fix with
    the last error in words, each setting's origin and the card's rules, its "as of", no console error and no sideways
    scroll. The frames are `area-integrations-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set in that folder
    too."""
    into = _shots(tmp_path)
    wrong = {}
    says, first, line = INTEGRATIONS_SEEN[integrations_board.name]
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(integrations_board, browser, width, scheme, into)
            try:
                frames.show("area:integrations")
                p = frames.page
                ig = p.locator("[data-integrations]")
                assert ig.locator("[data-setup-head]").inner_text() == says
                assert ig.locator(".ig-cat > h2").all_text_contents() == [
                    "Board", "Code", "Agents' model", "Scheduler", "Alerts", "Spend", "Team chat", "Cloud for test boxes"]
                assert ig.locator("[data-card=hatchet] [data-status]").inner_text() == "Online"
                assert ig.locator("[data-card=slack] [data-status]").inner_text() == "Not used by your rules"
                panel = _card(p, first)                                     # the first card to fix, picked
                assert panel.locator("[data-proof] b").first.inner_text().startswith(line)
                assert panel.locator("[data-rules] [data-rule]").count() >= 2
                if first == "sentry":
                    env = panel.locator("[data-setting='connections.yml alerts.1.environment']")
                    env.locator("[data-setting-layers]").wait_for()
                    assert env.locator("input").input_value() == "production" and \
                        "team · connections.yml · production · this one counts" in env.inner_text()
                    assert panel.locator("[data-secret=SENTRY_AUTH_TOKEN]").inner_text() == \
                        "Secret: SENTRY_AUTH_TOKEN, found where Mandately runs."
                    assert ig.locator("[data-fix=wake] .ig-fix-t").inner_text().endswith("run mand wake install as "
                                                                                          "the user that runs the daemon.")
                    # STK-3970: the piece as a sentence, and the one command its fix runs as code beside Copy the fix
                    assert ig.locator("[data-fix=wake] [data-fix-says]").inner_text() == (
                        "The wake hook: not in ~/.claude/settings.json, so a run a person's word wakes spends a turn "
                        "on it.")
                    assert ig.locator("[data-fix=wake] code[data-command]").inner_text() == "mand wake install"
                    lines = ig.locator("[data-setup] p:not([data-rule])").all_inner_texts()
                    assert lines and not [x for x in lines if x[:1].islower()], lines     # no line starts lowercase
                    assert panel.locator("[data-error-words]").count() == 0    # the words are kept nowhere
                    assert panel.locator("[data-unread] .nb").count() == 0 and "alerts-error" not in admin.NOT_BUILT
                assert "Secrets stay on your server; you never enter one here." in panel.locator(".ig-foot").inner_text()
                frames.save("area-integrations")
                found = frames.check("area:integrations")
                if found:
                    wrong[f"{width}-{scheme}"] = found
                if first == "sentry" and (width, scheme) == (1280, "light"):     # Copy the fix copies the command alone
                    p.keyboard.press("Escape")                                   # the drawer closed: the banner under it
                    p.locator("[data-drawer]").wait_for(state="detached")
                    p.context.grant_permissions(["clipboard-read", "clipboard-write"])
                    ig.locator("[data-fix=wake]").get_by_role("button", name="Copy the fix").click()
                    ig.locator("[data-fix=wake]").get_by_role("status").filter(has_text="Copied.").wait_for()
                    assert p.evaluate("navigator.clipboard.readText()") == "mand wake install"
            finally:
                frames.page.close()
    assert wrong == {}, wrong


def test_the_setup_checks_head_and_menu_word_name_a_piece_it_could_not_read_as_its_banner_does():
    """With nothing missing, the setup check's three words (the banner's `says`, Overview's `head`, the menu's `count`)
    name what it could not read where the machine could have tried, never "nothing is missing" (STK-3977's review: the
    menu said "nothing missing" beside a silent board); a daemon's piece where no daemon runs is no such piece."""
    at = "2026-11-19T12:00:00+00:00"
    silent = {"key": "multica", "label": "Multica", "state": "unread", "detail": "the board did not answer"}
    s = setup_check.setup([{"at": at, "where": "host", "pieces": [silent]}])
    assert (s["missing"], s["unread"]) == (0, 1)
    assert (s["says"], s["head"], setup_check.count(s)) == (
        "The setup check could not read Multica.", "The setup check: could not read Multica", "1 not read")
    away = {"key": "signin", "label": "Claude Code's sign-in", "state": "unread", "detail": "no daemon runs on this machine",
            "reason": "no_daemon"}
    s = setup_check.setup([{"at": at, "where": "stack", "pieces": [away]}])
    assert (s["unread"], s["says"], s["head"], setup_check.count(s)) == (
        0, "Nothing is missing.", "The setup check: nothing is missing", "nothing missing")
    gap = {"key": "wake", "label": "The wake hook", "state": "missing", "detail": "not in settings", "fix": "Run it."}
    s = setup_check.setup([{"at": at, "where": "host", "pieces": [silent, gap]}])  # what to fix comes first
    assert (s["head"], setup_check.count(s)) == ("The setup check: 1 thing to fix", "1 to fix")


# The inventory's eleven Integrations scenarios (map.py SCN_ROWS) on the made week, whose team names a board and GitHub
# only: the banner each says, Multica's status and what else shows. The made week holds no setup check, so the banner
# says it has not run, but on the first run, whose check found main merging without the merge check (the fixture's
# first gap: the banner and the Merge check card say the same piece, and that card opens), and
# where A connection down's check found the board silent: Multica is then the card to fix.
INTEGRATIONS_IN = {
    "First run": ("First missing: branch protection.", "Not checked yet"),
    "A connection down": ("The setup check could not read Multica.", "To fix"),
}


@pytest.mark.parametrize("scenario", [s for s in _listed("Integrations") if s != "Signed out"], indirect=True,
                         ids=[_slug(s) for s in _listed("Integrations") if s != "Signed out"])
def test_integrations_in_each_inventory_scenario(scenario, browser):
    """Each scenario but Signed out (the headless check frames its sign-in): the laptop draws the stack's screen,
    a person with no right sees Run the check switched off, A connection down opens Multica's panel with the board's
    silence in words, and the rest draw the banner, the gallery with what the rules leave out and the as of."""
    frames = _Frames(scenario, browser, 400 if scenario.name == "Phone" else 1280, "light", [])
    p = frames.page
    try:
        frames.show("area:integrations")
        assert frames.check("area:integrations") == []
        on_laptop(scenario, p)
        ig = p.locator("[data-integrations]")
        says, board = INTEGRATIONS_IN.get(scenario.name, ("The setup check has not run yet.", "Not checked yet"))
        assert ig.locator("[data-setup-head]").inner_text() == says
        assert ig.locator("[data-card=multica] [data-status]").inner_text() == board
        assert ig.locator("[data-card=control] [data-status]").inner_text() == f"On {HISTORY_CONTROL}"
        # Busy's rules name three alerts sources the watch never read (stack_page.BUSY_ALERTS, STK-3997)
        assert ig.locator("[data-card=sentry] [data-status]").inner_text() == (
            "To fix" if scenario.name == "Busy" else "Not used by your rules")
        run = ig.locator("[data-setup] button", has_text="Run the check")
        assert run.is_disabled() == (scenario.name == "No right")
        if scenario.name == "First run":                    # the banner's piece is the card to fix
            assert ig.locator("[data-card=merge_check] [data-status]").inner_text() == "To fix"
            assert "merge" in _card(p, "merge_check").locator("[data-proof]").first.inner_text()
        if scenario.name == "A connection down":                # the menu's word names it too, never "nothing missing"
            assert p.locator(".side [data-view='area:integrations'] .count").inner_text() == "1 not read"
            board = _card(p, "multica")
            assert board.locator("[data-proof]").first.inner_text().startswith("To fix, read ")
            assert "the board did not answer." in board.locator("[data-proof]").first.inner_text()
        assert p.locator("[data-main] [data-as-of]").count() == 1
        assert [e for e, _ in frames.errors] == []
    finally:
        p.close()


# --- connections.yml edited in a card's panel (STK-4072) ---------------------------------------------------------------
# Each setting's one line from a team's connections.yml, through the stack's own calls (cli/admin.py `Admin`: /api/where
# and /api/setting), the refusals the check names, the registry (every key of connections.yml a field or Files only, and
# every key the Library's Connections changed among them), and the edit states framed beside today's editor.
from mandately.cli import integrations as integrations_cli  # noqa: E402
from mandately.core import schema as core_schema  # noqa: E402
from mandately.core import setup_check

EDIT_CONNECTIONS = (
    f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n  writes: true\n  steps: {{Priority: high}}\n"
    "git:\n  kind: github\n  repos: [wexby/api, wexby/web]\n  deploys: workflow\n  deploy_workflows:\n"
    "    wexby/api: deploy-api.yml\n    wexby/web:\n      - {workflow: deploy-web.yml, environment: production}\n"
    "      - {workflow: deploy-docs.yml, environment: docs, paths: [docs/*]}\n"
    "alerts:\n  - {kind: grafana, url: \"https://grafana.wexby.test\"}\n"
    "  - {kind: sentry, org: wexby, environment: production}\n"
    "spend:\n  kind: openrouter\n  budgets: {agents: team}\n"
    "notify:\n  kind: googlechat\n  writes: true\n  rules:\n    - {id: asks, when: [kind_ask], then: push}\n"
    "cloud:\n  kind: hetzner\n  writes: true\n  type: cx22\n")


def _edit_team(tmp_path, text: str = EDIT_CONNECTIONS) -> admin.Admin:
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    (folder / "connections.yml").write_text(text)
    return admin.Admin(tmp_path)


def _change(team: admin.Admin, key: list, value=None, ops=None) -> dict:
    w = team.where("connections.yml", json.dumps(key))
    body = {"file": "connections.yml", "hash": w["hash"], **({"ops": ops} if ops else {"key": key, "value": value})}
    return team.setting(body)


def _schema_keys(path: tuple = ()) -> set[str]:
    """Each key of connections.yml's schema, a row of a list as `[]` and an entry of a map as `*`: a list of sources
    or the one source is the list; a value of two shapes is each shape's keys; a row's columns each."""
    node = core_schema.at_path("connections.yml", list(path)) if path else core_schema.schema("connections.yml")
    out: set[str] = set()
    root = core_schema.schema("connections.yml")
    branches = [core_schema._ref(b, root) for b in node.get("oneOf") or () if isinstance(b, dict)] or [node]
    if any(b.get("type") == "array" for b in branches) and len(branches) == 2 and all(
            b.get("type") in ("array", "object") for b in branches):            # alerts and spend: a list of sources
        branches = [b for b in branches if b.get("type") == "array"]
    for b in branches:
        items = core_schema.at_path("connections.yml", [*path, "[]"]) if b.get("type") == "array" else None
        if b.get("x-map") or isinstance(b.get("additionalProperties"), dict):
            out |= _schema_keys((*path, "*")) or {".".join((*path, "*"))}
        elif isinstance(items, dict) and (items.get("type") == "object" or items.get("oneOf")):
            out |= _schema_keys((*path, "[]")) or {".".join((*path, "[]"))}
        elif b.get("properties"):
            for k in b["properties"]:
                out |= _schema_keys((*path, k)) or {".".join((*path, k))}
        elif path:
            out.add(".".join(path))
    return out


def _covered() -> set[str]:
    """Each key a field of connections.yml draws: its own, and a row's columns (`control`'s, by the sample row)."""
    out = set()
    for _, f in admin.FIELDS:
        if f.file != "connections.yml":
            continue
        out.add(".".join(f.key))
        sample = ["0" if k == "[]" else "x" if k == "*" else k for k in f.key]
        drawn = admin.control("connections.yml", sample, core_schema.at_path("connections.yml", sample))
        if drawn and drawn["kind"] in ("row", "rows"):
            on = (*f.key, "[]") if drawn["kind"] == "rows" else tuple(f.key)
            out |= {".".join((*on, c["key"])) for c in drawn["columns"]}
    return out


def test_every_key_of_connections_yml_is_a_field_of_a_card_or_named_files_only():
    keys = _schema_keys()
    only = {k for (f, k) in admin.FILES_ONLY if f == "connections.yml"}
    under = lambda k: any(k == o or k.startswith(f"{o}.") for o in only)      # noqa: E731
    assert {k for k in keys - _covered() if not under(k)} == set()
    fields = {".".join(f.key) for _, f in admin.FIELDS if f.file == "connections.yml"}
    assert fields & only == set() and {f.view for _, f in admin.FIELDS if f.file == "connections.yml"} == {
        "area:integrations"}
    assert all(why for (f, _), why in admin.FILES_ONLY.items() if f == "connections.yml")


# What the Library's Connections changed (studio.js `lib:connections`, gone since d65db2f9, STK-4288): each is a
# field of a card here, so nothing it could change is missing.
LIBRARY_CONNECTIONS = ("board.kind", "board.workspace", "board.control", "board.writes", "git.kind", "git.repos",
                       "git.issue_prefix", "git.deploys", "git.merges", "git.environments", "git.workflows",
                       "git.writes", "alerts.[].kind", "alerts.[].url", "alerts.[].project", "cloud.kind",
                       "cloud.writes")


@pytest.mark.parametrize("key", LIBRARY_CONNECTIONS)
def test_nothing_the_librarys_connections_could_change_is_missing_here(key):
    assert key in {".".join(f.key) for _, f in admin.FIELDS if f.file == "connections.yml"}


EDITS = [  # (key, value, the one line it makes)
    (["board", "workspace"], "acme", ["-  workspace: wexby", "+  workspace: acme"]),
    (["board", "server"], "https://multica.wexby.test", ["+  server: 'https://multica.wexby.test'"]),
    (["board", "project"], "Core", ["+  project: Core"]),
    (["board", "profile"], "wexby", ["+  profile: wexby"]),
    (["board", "control"], "WX-7", [f"-  control: {HISTORY_CONTROL}", "+  control: WX-7"]),
    (["board", "adopt"], True, ["+  adopt: true"]),
    (["board", "steps", "Priority"], "low", ["-  steps: {Priority: high}", "+  steps: {Priority: low}"]),
    (["git", "repos"], ["wexby/api", "wexby/web", "wexby/docs"],
     ["-  repos: [wexby/api, wexby/web]", "+  repos: [wexby/api, wexby/web, wexby/docs]"]),
    (["git", "issue_prefix"], "WX", ["+  issue_prefix: WX"]),
    (["git", "api"], "https://ghe.wexby.test/api/v3", ["+  api: 'https://ghe.wexby.test/api/v3'"]),
    (["git", "agent_markers"], ["[bot]"], ["+  agent_markers: ['[bot]']"]),
    (["git", "deploys"], "releases", ["-  deploys: workflow", "+  deploys: releases"]),
    (["git", "environments"], ["production"], ["+  environments: [production]"]),
    (["git", "writes"], False, ["+  writes: false"]),
    (["git", "check_context"], "wexby/merge-check", ["+  check_context: wexby/merge-check"]),
    (["git", "merges"], "squash", ["+  merges: squash"]),
    (["git", "deploy_workflows", "wexby/web"], [{"workflow": "deploy-web.yml", "environment": "production"},
                                               {"workflow": "deploy-docs.yml", "environment": "site", "paths": ["docs/*"]}],
     ["-      - {workflow: deploy-docs.yml, environment: docs, paths: [docs/*]}",
      "+      - {workflow: deploy-docs.yml, environment: site, paths: [docs/*]}"]),
    (["alerts", "1", "environment"], "staging", ["-  - {kind: sentry, org: wexby, environment: production}",
                                                 "+  - {kind: sentry, org: wexby, environment: staging}"]),
    (["alerts", "0", "key_labels"], ["alertname"], ['-  - {kind: grafana, url: "https://grafana.wexby.test"}',
                                                    "+  - {kind: grafana, url: 'https://grafana.wexby.test', key_labels: "
                                                    "[alertname]}"]),
    (["alerts", "1", "resolve_after"], 3, ["-  - {kind: sentry, org: wexby, environment: production}",
                                           "+  - {kind: sentry, org: wexby, environment: production, resolve_after: 3}"]),
    (["spend", "url"], "https://openrouter.wexby.test", ["+  url: 'https://openrouter.wexby.test'"]),
    (["spend", "budgets", "agents"], "agents", ["-  budgets: {agents: team}", "+  budgets: {agents: agents}"]),
    (["notify", "webhook"], "WEXBY_CHAT_URL", ["+  webhook: WEXBY_CHAT_URL"]),
    (["notify", "link"], "https://multica.wexby.test/issues/{key}", ["+  link: 'https://multica.wexby.test/issues/{key}'"]),
    (["notify", "quiet"], {"from": "22:00", "until": "07:00"}, ["+  quiet:", "+    from: '22:00'", "+    until: '07:00'"]),
    (["notify", "rules", "0"], {"id": "asks", "when": ["kind_ask"], "then": "hold"},
     ["-    - {id: asks, when: [kind_ask], then: push}", "+    - {id: asks, when: [kind_ask], then: hold}"]),
    (["cloud", "idle_hours"], 2, ["+  idle_hours: 2"]),
    (["cloud", "max_boxes"], 3, ["+  max_boxes: 3"]),
    (["cloud", "hold_hours"], 6, ["+  hold_hours: 6"]),
    (["cloud", "writes"], False, ["-  writes: true", "+  writes: false"]),
]


@pytest.mark.parametrize("key,value,lines", EDITS, ids=[".".join(k) for k, _, _ in EDITS])
def test_each_field_of_a_cards_panel_makes_its_one_line(tmp_path, key, value, lines):
    r = _change(_edit_team(tmp_path), key, value)
    assert (r["ok"], r["problem"], r["lines"]) == (True, None, lines)


def test_a_cards_panel_holds_its_entrys_keys_and_a_source_its_own_place(tmp_path):
    team = _edit_team(tmp_path)
    e = integrations_cli.edits(team, team.folder)
    cards = e["cards"]
    assert cards["sentry"]["at"] == ["alerts", "1"] and cards["grafana"]["at"] == ["alerts", "0"]
    assert [s.get("one") for s in cards["sentry"]["own"]] == [["alerts", "1", k] for k in (
        "kind", "org", "url", "environment", "projects", "since")]
    assert {"map": ["alerts", "1", "metadata"], "entries": [], "add": "Add a field", "title": "Issue metadata"} in \
        cards["sentry"]["core"]
    assert cards["multica"]["own"][5] == {"writes": ["board", "writes"], "title": "Writes", "each": [
        ["board", "writes", w] for w in integrations_cli.WRITES]}
    assert cards["github"]["own"][-1]["entries"] == [["git", "deploy_workflows", "wexby/api"],
                                                     ["git", "deploy_workflows", "wexby/web"]]
    rules = next(s for s in cards["googlechat"]["core"] if "rows" in s)
    assert (rules["entries"], rules["next"], rules["add"]) == ([["notify", "rules", "0"]], ["notify", "rules", "1"],
                                                               "Add a rule")
    assert cards["hetzner"]["own"][2] == {"one": ["cloud", "type"], "set": True}       # no field: shown, with Files
    assert e["settings"]['["connections.yml","cloud","type"]']["control"] is None
    # a repository's one deploy workflow reads as the one row of its rows
    api = e["settings"]['["connections.yml","git","deploy_workflows","wexby/api"]']
    assert (api["value"], api["control"]["kind"], api["control"]["text_is"]) == ("deploy-api.yml", "rows", "workflow")
    # a card the rules leave out: its new entry's place, the sources there now, what it replaces and keeps
    assert cards["probe"]["connect"]["at"] == ["alerts", "2"] and len(cards["probe"]["connect"]["rows"]) == 2
    assert cards["anthropic"]["connect"]["at"] == ["spend", "1"] and cards["anthropic"]["connect"]["list"] is False
    slack = cards["slack"]["connect"]
    assert (slack["at"], slack["replaces"], slack["drops"]) == (["notify"], "Google Chat", ["writes"])
    assert [c["key"] for c in e["connect"]["slack"]["control"]["columns"]] == ["webhook", "writes"]
    assert e["connect"]["anthropic"]["control"] == {"kind": "row", "columns": []}      # its kind alone
    assert e["kinds"]["alerts"] == ["grafana", "sentry", "probe"]
    assert {"SLACK_WEBHOOK_URL", "GOOGLE_CHAT_WEBHOOK_URL"} <= set(e["secrets"])


def test_a_change_of_one_source_changes_that_source_alone_and_a_new_one_joins_the_list(tmp_path):
    team = _edit_team(tmp_path)
    r = _change(team, ["alerts", "1", "project"], "OPS")
    assert r["lines"] == ["-  - {kind: sentry, org: wexby, environment: production}",
                          "+  - {kind: sentry, org: wexby, environment: production, project: OPS}"]
    rows = integrations_cli.edits(team, team.folder)["cards"]["probe"]["connect"]["rows"]
    r = _change(team, ["alerts", "2"], ops=[{"op": "set", "key": ["alerts"],
                                             "value": [*rows, {"kind": "probe", "probes": ["https://wexby.test/"]}]}])
    assert (r["ok"], r["lines"]) == (True, ["+  - {kind: probe, probes: ['https://wexby.test/']}"])
    # Slack in Google Chat's place: its kind and its own keys change, the notice rules, Mandately's own, stay
    drops = integrations_cli.edits(team, team.folder)["cards"]["slack"]["connect"]["drops"]
    assert drops == ["writes"]
    r = _change(team, ["notify"], ops=[{"op": "set", "key": ["notify", "kind"], "value": "slack"},
                                       *({"op": "remove", "key": ["notify", k]} for k in drops),
                                       {"op": "set", "key": ["notify", "webhook"], "value": "SLACK_WEBHOOK_URL"}])
    assert (r["ok"], r["lines"]) == (True, ["-  kind: googlechat", "-  writes: true", "+  kind: slack",
                                            "+  webhook: SLACK_WEBHOOK_URL"])
    # the board's writes, all on at once: one write off writes each, the rest as they were
    r = _change(team, ["board", "writes"], ops=[{"op": "set", "key": ["board", "writes"], "value": {
        w: w != "dispatch" for w in integrations_cli.WRITES}}])
    assert r["ok"] and r["lines"][:2] == ["-  writes: true", "+  writes:"] and "+    dispatch: false" in r["lines"]


def test_a_deploys_change_that_leaves_workflows_beside_it_is_refused_in_words(tmp_path):
    """Today's Library dropped `workflows` with any `deploys` but workflow (studio.js `deploysTo`); a card's setting
    changes one key, so the page's check refuses `workflows` beside another `deploys`, as the GitHub connection would
    when the watch made it (adapters/github.py `_ship_workflows`), and names both keys (the lib:connections parity row)."""
    team = _edit_team(tmp_path, "git:\n  kind: github\n  repos: [wexby/api]\n  deploys: workflow\n  workflows: [deploy]\n")
    assert integrations_cli.lacking(team.folder) is None
    r = _change(team, ["git", "deploys"], "releases")
    assert r["ok"] is False and r["problem"].startswith(
        "connections.yml: `git.workflows` names the workflows whose runs are deploys, which only `git.deploys: "
        "workflow` reads, and `git.deploys` is releases"), r["problem"]
    r = _change(team, ["git", "workflows"], None)                   # taking workflows out first, then deploys
    assert r["ok"] is False and "`git.deploys: workflow` counts the runs of the workflows `git.workflows` names" in \
        r["problem"], r["problem"]


@pytest.mark.parametrize("key,value,says", [
    (["git", "repos"], ["wexby api"], "connections.yml: git.repos[0]: `wexby api` is not in the form it takes"),
    (["board", "kind"], "linear", "connections.yml: `board.kind` is linear, which this version of Mandately does not "
                                  "connect to as a board. It connects to multica"),
    (["alerts", "0", "kind"], "datadog", "connections.yml: `alerts[0].kind` is datadog, which this version of Mandately "
                                         "does not connect to as an alerts source. It connects to grafana, sentry or "
                                         "probe"),
    (["git", "deploy_workflows", "wexby/docs"], "deploy.yml", "connections.yml: `git.deploy_workflows` names wexby/docs, "
                                                              "which is not one of `repos`"),
], ids=["repository", "board-kind", "alerts-kind", "deploy-workflow-repository"])
def test_the_check_refuses_what_the_watch_could_not_connect_naming_it(tmp_path, key, value, says):
    r = _change(_edit_team(tmp_path), key, value)
    assert (r["ok"], r["problem"].startswith(says)) == (False, True), r["problem"]
    assert integrations_cli.lacking(_edit_team(tmp_path / "t").folder) is None


@pytest.mark.parametrize("scenario_files", [{"connections.yml": EDIT_CONNECTIONS}])
@pytest.mark.parametrize("scenario,width,scheme", [("Rules on", w, c) for w in WIDTHS for c in SCHEMES],
                         indirect=["scenario"], ids=[f"{w}-{c}" for w in WIDTHS for c in SCHEMES])
def test_integrations_frames_a_cards_settings_its_change_a_refusal_and_connect(scenario, browser, width, scheme,
                                                                               tmp_path):
    """Sentry's panel at 400 and 1280 px, light and dark, its settings in place with where each comes from; then its
    edit states (STK-4072): a new environment with its one line and Open as a pull request; the board's kind no adapter
    reads, which the check refuses in words; and Slack, connected through the setting of its new entry, replacing Google
    Chat."""
    frames = _Frames(scenario, browser, width, scheme, _shots(tmp_path))
    p = frames.page
    try:
        frames.show("area:integrations")
        ig = p.locator("[data-integrations]")
        panel = _card(p, "sentry")
        env = panel.locator("[data-setting='connections.yml alerts.1.environment']")
        env.locator("[data-setting-layers]").wait_for()
        assert "team · connections.yml · production · this one counts" in env.inner_text()
        assert panel.locator("[data-ig-settings=sentry] [data-setting]").evaluate_all(
            "els => els.map((e) => e.dataset.setting)") == [f"connections.yml alerts.1.{k}" for k in (
                "kind", "org", "url", "environment", "projects", "since")]
        assert panel.locator("[data-setting='connections.yml alerts.1.kind'] select").input_value() != ""
        frames.save("area-integrations-settings")
        assert frames.check("area:integrations") == []
        env.locator("input").fill("staging")
        env.locator("[data-setting-says]").wait_for()
        assert env.locator("[data-setting-says]").inner_text() == "Environment: staging, was production."
        assert env.locator(".diff").inner_text().replace("\n", " ").count("environment: staging") == 1
        assert env.locator("[data-setting-open]").is_enabled()
        frames.save("area-integrations-edit")
        assert frames.check("area:integrations") == []
        # the board's kind no adapter of this version reads: refused in words, nothing to open
        kind = _card(p, "multica").locator("[data-setting='connections.yml board.kind']")
        kind.locator("[data-setting-layers]").wait_for()
        assert kind.locator("select option").all_inner_texts()[1:] == ["multica"]
        writes = p.locator("[data-panel=multica] [data-ig-writes] [data-setting^='connections.yml board.writes.'] [role=switch]")
        assert p.locator("[data-panel=multica] [data-setting='connections.yml board.writes'] [role=switch]").get_attribute(
            "aria-checked") == "true"                                       # every write at once, as today's Library
        assert writes.count() == 5 and writes.evaluate_all("els => els.every((e) => e.getAttribute('aria-checked') == 'true')")
        repos = _card(p, "github").locator("[data-setting='connections.yml git.repos']")
        repos.locator("[data-setting-layers]").wait_for()
        repos.locator("input").fill("wexby docs")
        repos.get_by_role("button", name="Add", exact=True).click()
        repos.locator("[data-setting-problem]").wait_for()
        assert repos.locator("[data-setting-problem]").inner_text().startswith(     # its backticks drawn as code
            "The check refuses it: connections.yml: git.repos[2]: wexby docs is not in the form it takes")
        assert repos.locator("[data-setting-open]").is_disabled()
        frames.save("area-integrations-refused")
        # Slack, which the rules leave out: Connect, the setting of its new entry, replacing Google Chat
        slack = _card(p, "slack")
        assert slack.locator("[data-ig-replaces]").inner_text() == "Your rules name Google Chat here now. This replaces it."
        slack.locator("[data-ig-connect=slack]").click()
        slack.locator("[data-setting-says]").wait_for()
        assert slack.locator("[data-setting-says]").inner_text() == "Slack is added to your rules."
        assert "+  kind: slack" in slack.locator(".diff").inner_text()
        frames.save("area-integrations-connect")
        assert frames.check("area:integrations") == []
    finally:
        p.close()


# The controls of a card's settings that change a rule, and the ones that only show or fold: a fold's header, Cancel.
_CONTROLS = "input, select, textarea, button:not(.adv-h):not([data-ig-cancel])"


def _all_off(box) -> list[str]:
    """Each control under `box` that is on, by what it reads as; [] where every one is off."""
    return box.locator(_CONTROLS).evaluate_all(
        "els => els.filter((e) => !e.disabled).map((e) => e.outerHTML.slice(0, 120))")


@pytest.mark.parametrize("scenario_files", [{"connections.yml": EDIT_CONNECTIONS}])
@pytest.mark.parametrize("scenario,width,scheme", [("No right", w, c) for w in WIDTHS for c in SCHEMES],
                         indirect=["scenario"], ids=[f"{w}-{c}" for w in WIDTHS for c in SCHEMES])
def test_a_person_with_no_right_sees_every_setting_of_a_card_off_and_connect_off(scenario, browser, width, scheme,
                                                                                 tmp_path):
    """Review 1 (STK-4072): as Cara, who holds no right in people.yml, each control of a used card's settings is off:
    Sentry's fields and its Advanced (an incident field's Add and its name, Edit rules), Multica's five writes switches
    and its step mark's Add, Google Chat's notice rules and Add a rule; no line or diff draws. Slack's Connect is off,
    the read-only line shows once, and Connect's setting, opened from the page itself, asks for no line while it is
    off (`start`). Framed at 400 and 1280 px, light and dark; the headless check's own No right read finds nothing on."""
    frames = _Frames(scenario, browser, width, scheme, _shots(tmp_path))
    p = frames.page
    try:
        frames.show("area:integrations")
        ig = p.locator("[data-integrations]")
        assert ig.locator("[data-read-only]").count() == 1
        for key, fold in (("sentry", True), ("multica", True), ("googlechat", True)):
            panel = _card(p, key)
            panel.locator("[data-ig-settings] [data-setting-layers]").first.wait_for()
            if fold:
                panel.locator(f"[data-core=ig-{key}] .adv-h").click()
                panel.locator(f"[data-core=ig-{key}] .adv-b").wait_for()
            assert _all_off(panel.locator("[data-ig-settings]")) == [], key
            assert _all_off(panel.locator(f"[data-core=ig-{key}] .adv-b")) == [], key
            if key == "sentry":
                assert panel.get_by_role("button", name="Add a field").is_disabled()
                assert panel.get_by_label("Add a field: its name").is_disabled()
                assert panel.get_by_role("button", name="Edit rules").is_disabled()
                assert panel.locator("[data-test=sentry]").is_disabled()
            if key == "multica":
                writes = panel.locator("[data-ig-writes] [role=switch]")                  # the five and all at once
                assert writes.count() == 6 and writes.evaluate_all("els => els.every((e) => e.disabled)")
                assert panel.get_by_role("button", name="Add a step mark").is_disabled()
            if key == "googlechat":
                assert panel.locator("[data-ig-add='notify.rules']").is_disabled()
                assert panel.locator("[data-setting='connections.yml notify.rules.0'] input").count() > 0
            assert panel.locator("[data-setting-off=no-right]").count() == 0    # said once, above the setup check
            frames.save(f"area-integrations-no-right-{key}")
            assert frames.check("area:integrations") == []
        assert p.locator("[data-setting-says], .diff").count() == 0
        slack = _card(p, "slack")
        assert slack.locator("[data-ig-connect=slack]").is_disabled()
        assert ig.locator("[data-read-only]").count() == 1
        frames.save("area-integrations-no-right-connect")
        assert frames.check("area:integrations") == []
        # Connect, off, opens nothing: no setting of a new entry is drawn, and nothing is asked of the stack (today's
        # test forced the page's IG.connecting open; the app holds no such global, and kit Setting's `start` asks no
        # line while its field is off, as its states hold)
        assert slack.locator("[data-ig-new=slack]").count() == 0
    finally:
        p.close()


# --- who may post the merge check (STK-4502, section 2's row 2.101, STK-2872) ------------------------------------------
@pytest.mark.parametrize("piece, source, said", [
    ({"state": "ok"}, "app", ("app", "app")),
    ({"state": "note", "reason": "unpinned"}, "token", ("token", "any")),
    ({"state": "missing", "reason": "unpinned"}, "app", ("app", "any")),
    ({"state": "missing", "reason": "unprotected"}, "token", ("token", "none")),
    ({"state": "unread"}, "gh", ("token", None)),
    (None, "token", ("token", None))])
def test_the_merge_check_card_says_who_posts_it_and_whom_main_requires_it_from(piece, source, said):
    """The Merge check card's `poster`: its name (connections.yml `git.check_context`, else adapters/github.py
    `CHECK_CONTEXT`), whether Mandately posts it with its GitHub App or the GitHub token (`github_source`), and whom main
    requires it from as the setup check's `protection` piece read it, by its state and reason (cli/ready.py `REASONS`),
    never its words: Mandately's App alone, any account that may write, nobody, or not read yet."""
    from mandately.cli import integrations
    from mandately.cli.ready import REASONS
    assert "unpinned" in REASONS and "unprotected" in REASONS
    p = integrations.poster({"git": {"kind": "github"}}, piece, source)
    assert (p["context"], p["posts"], p["required"]) == ("mandately/merge-check", *said)
    assert integrations.poster({"git": {"check_context": "wexby/merge-check"}}, piece, source)["context"] == \
        "wexby/merge-check"


def _menu(srv) -> dict:
    """The menu's counts as the stack gives them (/api/counts), read with no stored screen (cli/page.py `Page.counting`)."""
    status, _, data = call(srv, "GET", "/api/counts", headers=sign_in(srv, srv.token)[0])
    assert status == 200 and data["failed"] == {}, data
    return data["counts"]


@pytest.mark.parametrize("integrations_board", INTEGRATIONS_BOARD, indirect=True)
def test_the_menus_word_is_the_one_integrations_draws_read_from_the_setup_check_alone(integrations_board):
    """STK-4782: the word beside Integrations is the setup check alone (cli/integrations.py `counted`), never the cards
    or the stored screen, and the screen says the same."""
    drawn = _integrations(integrations_board)["count"]
    assert drawn and _menu(integrations_board)["area:integrations"] == drawn
