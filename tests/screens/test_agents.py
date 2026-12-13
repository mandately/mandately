"""Agents > Agents, Roles and Skills (ui/src/screens/agents/, cli/agents.py): its tests, its place in the menu and its rows of
the headless check (cli/page.py)."""
from __future__ import annotations

import datetime
import re
import threading
from datetime import timedelta

import pytest

from mandately.cli import admin
from mandately.core.ledger import Row, SQLiteLedger
from stack_page import (AGENT_FILES, AGENT_ROUTING, HISTORY_CONTROL, OWNER, SCHEMES, WIDTHS,  # noqa: F401 - fixtures
                        _agent_file, _agents_on_board, _Frames, keep_board, _listed, _own_token, _shots, _slug, _team_agents,
                        _team_rules, address, frame, made_weeks, scenario, scenario_files)
from test_signin import ENV, _menu, call, multica, sh, sign_in  # noqa: F401 - fixtures

PLACES = {"area:agents": ("Agents", "All agents", 10), "area:roles": ("Agents", "Roles", 20),
          "area:skills": ("Agents", "Skills", 30)}
ROLE_PAGE = "lib:roles:roles/builder.md"        # a role's own page, under Roles (/agents/roles/builder.md)
FRAMED = {v: ("Agents", _listed("Agents")) for v in ("area:agents", "area:roles", "area:skills", ROLE_PAGE)}
FRAMED_AT = {"area:agents": 160, "area:roles": 170, "area:skills": 180, ROLE_PAGE: 190}


def _page(p, view: str, tab: str | None = None) -> None:
    """A page of the app at its address, a tab of it in its query (`?tab=settings`), mand admin's own token kept."""
    from urllib.parse import urlsplit
    u, token = urlsplit(p.url), _own_token(p.url)
    p.goto(f"{u.scheme}://{u.netloc}{address(view)}{f'?tab={tab}' if tab else ''}{f'#token={token}' if token else ''}")
    p.locator(f"[data-main][data-shown='{view}'] .studio h1").wait_for()


def _agent(p, name: str, tab: str | None = None):
    """An agent's own page (/agents/<file>): its card's link on the list, or a tab of it by its address."""
    view = f"lib:agents:agents/{name.lower()}.md"
    if tab:
        _page(p, view, tab)
    else:
        p.locator(f"[data-main] [data-agent='{name}']").click()
    shown = p.locator(f"[data-main][data-shown='{view}'] [data-shown-agent='{name}']")
    shown.wait_for()
    return shown


def _found(p, rows, view: str, found: dict) -> None:
    """Each row of PARITY for `view` found on the page drawn now, kept where an earlier page found it."""
    found.update({r: max(found.get(r, 0), p.locator(r[3]).count()) for r in rows if r[2] == view})


def _old(p, srv, old: str) -> None:
    """Open an old address of today's page (`#list=roles`), which the app moves to its new one, the token kept."""
    token = _own_token(srv.url)
    p.goto(srv.url.split("#")[0].rstrip("/") + address("area:overview") + "#" + (f"token={token}&" if token else "") + old)


# --- Agents > Agents, Roles and Skills (STK-3727, the canvas's AppAgents; UI19, UI31) ---------------------------------
# The board's four scenarios (Three online, No agent yet, Board unread, Read only) on a stack whose rules hold three
# agent files, two skills on main and a routing.yml, the board's agents as the watch keeps them, and a ledger with each
# agent's runs, a capacity word on the control issue and a seat at its usage limit; then the inventory's "Agents"
# scenarios on the made week. Every row names its rule with its file; the three tabs draw from one read.
AGENTS_BOARD = ("Three online", "No agent yet", "Board unread", "Read only")


@pytest.fixture
def agents_board(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page in one of the board's four scenarios (`request.param`), signed in as Ann, or Cara (no right)
    for Read only."""
    from mandately.core import control
    from mandately.core.ledger import Transition
    name = request.param
    files = {"connections.yml": f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n"
                                "git:\n  kind: github\n  repos: [wexby/api]\n", "routing.yml": AGENT_ROUTING}
    work = _team_rules(tmp_path, monkeypatch, files)
    if name != "No agent yet":
        _team_agents(work)
    if name in ("Three online", "Read only"):
        _agents_on_board(multica, AGENT_FILES)
    elif name == "No agent yet":
        multica.routes.update({"/api/agents": [], "/api/runtimes": [], "/api/skills": []})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        if name != "No agent yet":
            from mandately.core import agents
            from mandately.core.events import Actor
            for n in AGENT_FILES:                       # each pushed once: the ledger joins its runs without the board
                agents.pushed(agents.parse(f".mandately/agents/{n.lower()}.md", _agent_file(n)),
                              f"multica-agent:a-{n.lower()}", None, now - timedelta(days=2), Actor(OWNER, "Ann"), led)
            for i, (agent, outcome) in enumerate([("builder", "ok"), ("builder", "ok"), ("builder", "failed"),
                                                  ("builder", "ok"), ("planner", "ok"), ("reviewer", "ok")]):
                at = now - timedelta(hours=3 + i)
                led.put(Row(f"board:WX-{40 + i}/runs/t-{i}", "run", outcome, at, at, closed=at + timedelta(minutes=9),
                            cost=1.25, data={"agent": f"multica-agent:a-{agent}", "request": f"WX-{40 + i}",
                                             "outcome": outcome, "minutes": 9}))
        led.put(Row(f"board:{HISTORY_CONTROL}", "request", "open", now - timedelta(days=1), now - timedelta(days=1)))
        led.record(Transition(f"board:{HISTORY_CONTROL}", now - timedelta(hours=1), "open", OWNER, "person",
                              event=f"c-1#control:capacity:builder.md=3", verdict="proceed", rule=control.CAPACITY,
                              reason="capacity Builder 3", data={"base": "c-1", "file": "builder.md", "n": 3}))
        led.put(Row("seat:build", "seat", "limited", now - timedelta(hours=1), now - timedelta(hours=1),
                    data={"limit": {"until": (now + timedelta(hours=2)).isoformat()}}))
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name = state / "ledger.db", work / ".mandately", name
    srv.token = "tok-cara" if name == "Read only" else "tok-ann"
    if name != "Board unread":                          # the watch kept the board's agents after a pass
        keep_board(srv, multica)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.mark.parametrize("agents_board", ["Three online"], indirect=True)
def test_the_agents_read_holds_the_register_routing_and_who_holds_each_skill(agents_board):
    """/api/roles and /api/skills (cli/agents.py `data`, `VIEWS`): each role with its capacity word, routing.yml's routes, seats and lends with
    the seat at its limit, and each skill with its folder and who holds it, every row naming its rule with its file."""
    h = sign_in(agents_board, "tok-ann")[0]
    got = {**call(agents_board, "GET", "/api/roles", headers=h)[2],
           "accounts": call(agents_board, "GET", "/api/agents", headers=h)[2]["accounts"],
           "skills": call(agents_board, "GET", "/api/skills", headers=h)[2]["skills"]}
    builder = next(r for r in got["roles"] if r["name"] == "Builder")
    assert builder["at_once"]["n"] == 3 and builder["at_once"]["file"] == 1
    assert builder["at_once"]["word"]["by"] == "Ann Smith" and builder["at_once"]["word"]["issue"] == HISTORY_CONTROL
    assert builder["at_once"]["from"] == {"file": "core/control.py", "key": "control.capacity"}
    assert (builder["layer"], builder["file"]) == ("team", "roles/builder.md")   # _team_rules copies the pack
    reviewer = next(r for r in got["roles"] if r["name"] == "Reviewer")
    assert reviewer["at_once"] is None and reviewer["rule"] == {"file": "roles/reviewer.md", "key": "identity"}
    assert next(r for r in got["roles"] if r["name"] == "Shipper")["agent"] is None      # Mandately itself
    rt = got["routing"]
    assert rt["routes"] == [{"row": 0, "when": ["lane is runner"], "agent": "Builder", "why": "lane runner",
                             "rule": {"file": "routing.yml", "key": "routes[0]"}}]
    seats = {st["name"]: st for st in rt["seats"]}
    assert seats["build"]["agents"] == ["Builder", "Planner"] and seats["build"]["limited_until"]
    assert seats["lead"]["other"] and seats["lead"]["limited_until"] is None
    assert rt["lend"] == [{"from": "lead", "to": "build", "max_hours": 5.0, "rule": {"file": "routing.yml", "key": "lend[0]"}}]
    skills = {x["name"]: x for x in got["skills"]}
    assert skills["testing"]["holders"] == ["Builder", "Reviewer"] and skills["release-gates"]["holders"] == []
    assert skills["testing"]["path"] == "skills/testing"
    assert got["rules"]["days"] == {"file": "core/metrics.py", "key": "agent_runs"}
    assert got["accounts"]["rule"] == {"file": "people.yml", "key": "agents"}               # STK-4064's field, linked
    assert got["accounts"]["place"] == "area:company:people" and isinstance(got["accounts"]["n"], int)
    days = {a["name"]: a["days"] for a in got["agents"] if a["days"]}
    assert (days["Builder"]["runs"], days["Builder"]["failed"], days["Builder"]["cost"]) == (4, 1, 5.0)


class _Refusing:
    """A board that refuses the watch's read of its agents."""

    def agents(self):
        raise RuntimeError("401 Unauthorized")


@pytest.mark.parametrize("agents_board", ["Board unread"], indirect=True)
def test_the_board_banner_tells_a_failed_read_and_no_board_from_one_not_read_yet(agents_board, browser, tmp_path):
    """STK-5469: the banner over every tab says which it is (cli/agents.py `keep_board`): a read the board refused, with
    its error and since when, the watch's error line said once; a stack with no board in connections.yml; or a board
    not read yet (the four scenarios' test). Frames `agents-board-<state>-...` at 400 and 1280 px, light and dark."""
    from mandately.cli import agents as agents_cli
    said: list[str] = []
    for state, board, title, hint in (
            ("failed", _Refusing(), "Mandately could not read your board's agents (401 Unauthorized).",
             r"Since \d\d:\d\d\. It tries again every 5 minutes\. The files and the ledger show below until then\."),
            ("none", None, "Your stack has no board connection.",
             r"Name your board in \.mandately/connections\.yml to see where each agent runs\. The files and the ledger "
             r"show below\.")):
        led = SQLiteLedger(agents_board.ledger)
        try:
            agents_cli.keep_board(board, led, float("-inf"), said.append)
        finally:
            led.db.close()
        for width, scheme in [(w, c) for w in WIDTHS for c in SCHEMES]:
            frames = _Frames(agents_board, browser, width, scheme, _shots(tmp_path))
            try:
                frames.show("area:agents")
                banner = frames.page.locator("[data-main] [data-board-unread]")
                assert banner.get_attribute("data-board-unread") == state
                assert banner.locator(".banner-h").inner_text() == title
                assert re.fullmatch(hint, banner.locator(".hint").inner_text()), banner.locator(".hint").inner_text()
                frames.save(f"agents-board-{state}")
            finally:
                frames.page.close()
    assert said == ["Mandately could not read your board's agents (401 Unauthorized)"]     # once, as the watch's line


@pytest.mark.parametrize("agents_board", AGENTS_BOARD, indirect=True, ids=[_slug(s) for s in AGENTS_BOARD])
def test_agents_roles_and_skills_in_the_boards_four_scenarios(agents_board, browser, tmp_path):
    """The canvas's AppAgents: Three online, No agent yet, Board unread and Read only, each tab drawn at 400 and 1280
    px, light and dark (its frames `agents-<tab>-<scenario>-<width>-<scheme>.png`), then what each scenario shows."""
    srv, name, wrong = agents_board, agents_board.name, {}
    for width, scheme in [(w, c) for w in WIDTHS for c in SCHEMES]:
        frames = _Frames(srv, browser, width, scheme, _shots(tmp_path))
        try:
            for view in ("area:agents", "area:roles", "area:skills"):
                frames.show(view)
                frames.save(f"agents-{view.split(':')[1]}")
                if found := frames.check(view):
                    wrong[f"{view}-{width}-{scheme}"] = found
        finally:
            frames.page.close()
    assert wrong == {}, wrong
    frames = _Frames(srv, browser, 1280, "light", [tmp_path])
    p, main = frames.page, frames.page.locator("[data-main]")
    try:
        frames.show("area:agents")
        tabs = p.get_by_role("navigation", name="Agents, roles, skills and the runner")      # each list an address
        assert tabs.get_by_role("link").all_inner_texts() == ["Agents", "Roles", "Skills", "Runner"]
        assert tabs.locator("[aria-current=page]").inner_text() == "Agents"
        cards = main.locator(".ag-items [data-agent]")
        if name == "No agent yet":
            none = main.locator("[data-agents-none]")
            assert none.locator(".s-row-t").inner_text() == "No agent yet."
            none.get_by_role("button", name="New agent").click()          # its name, then the file it adds (STK-4071)
            main.get_by_placeholder("such as Builder").fill("Scout")
            main.locator("[data-ag-name=agent]").click()
            made = main.locator("[data-new-file='agents/scout.md']")
            made.locator("[data-setting-open]").wait_for()
            assert made.locator(".diff").inner_text().splitlines()[:3] == ["+---", '+name: "Scout"',
                                                                            "+role: Works on the issues it is given, inside your rules."]
            assert made.locator("[data-setting-missing]").inner_text() == "Your folder has no agents/scout.md: this adds it."
            assert made.locator("[data-setting-open]").is_enabled()
        else:
            assert cards.evaluate_all("els => els.map((e) => e.dataset.agent)")[:3] == ["Builder", "Planner", "Reviewer"]
            b = main.locator("[data-agent='Builder']")
            assert b.locator("[data-card-days]").inner_text().splitlines() == ["0.3 runs a day", "4 runs, USD 5.00 in 14 days"]
            assert b.locator("[data-failed]").inner_text() == "1 failed run"
            if name == "Board unread":
                assert main.locator("[data-board-unread] .banner-h").inner_text() == \
                    "Mandately has not read your board's agents yet."
                assert b.inner_text().count("Not on your board") == 1 and main.locator(".ag-list-h [data-online]").inner_text() == "0 online"
            else:
                assert main.locator("[data-board-unread]").count() == 0 and main.locator(".ag-list-h [data-online]").inner_text() == "3 online"
                assert main.locator("[data-agent='Reviewer'] [data-differs]").count() == 1
                assert "Online on shop-box" in b.inner_text()
            shown = _agent(p, "Builder")                                  # a card links to the agent's page
            rules = set(shown.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
            for tab in ("work", "capabilities"):                          # each rule on the tab that holds it
                rules |= set(_agent(p, "Builder", tab).locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
            assert {"core/metrics.py agent_runs", ".mandately/agents/builder.md role, model, zone, skills",
                    "roles/builder.md identity"} <= rules
            assert shown.locator("[data-role=Builder] [data-role-says]").inner_text() == \
                "Builder: Builds each item of a released plan, on a branch, as a pull request; may build and ask; takes 3 at once."
            if name != "Board unread":
                push = p.locator("[data-main] [data-push='Builder']")
                assert push.get_by_role("button", name="Push to the board").is_disabled() is (name == "Read only")
            shown.locator("[data-open-role='Builder']").click()             # Open Builder in Roles: its row, marked
            p.wait_for_selector("[data-main][data-shown='area:roles'] tr[data-role-row='Builder'][aria-current=true]")
            row = main.locator("tr[data-role-row='Builder']")
            assert row.locator("[data-at-once]").get_attribute("data-at-once") == "3"
            by = OWNER if name == "Read only" else "Ann Smith"          # a person nobody signed in as: their id
            assert re.fullmatch(rf"capacity 3, said by {by} on WX-999 at \d\d:\d\d; its file says 1",
                                row.locator("[data-at-once-from]").inner_text())
            assert row.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)") == [
                "core/control.py control.capacity", "roles/builder.md identity"]
            assert main.locator("tr[data-role-row='Shipper'] [data-mandately-role]").inner_text() == "Mandately itself"
            assert main.locator("tr[data-seat=build] .badge").inner_text().startswith("at its usage limit until ")
            assert main.locator("tr[data-seat=lead] .badge").inner_text() == "free"
            assert main.locator("[data-lend='lead>build'] [data-rule]").inner_text() == "routing.yml lend[0]"
            frames.show("area:skills")
            assert main.locator("[data-team-skill=testing] [data-holders] .who-n").all_inner_texts() == ["Builder", "Reviewer"]
            assert main.locator("[data-team-skill=release-gates] [data-held-by-nobody]").inner_text() == "Held by nobody"
            assert main.locator("[data-team-skill=testing] [data-skill-folder]").inner_text() == "skills/testing"
            if name == "Read only":                         # she changes nothing, and the tab says so once (STK-3975)
                assert main.locator("[data-change-skill=testing]").is_disabled()
                assert main.locator("[data-skill-push=testing]").get_by_role("button", name="Push to the board").is_disabled()
                assert main.locator("[data-new-skill]").is_disabled() and main.locator("[data-opens]").first.is_disabled()
                assert main.locator("[data-read-only]").all_inner_texts() == [
                    "You hold no right in people.yml, so this page is read-only for you."]
            else:
                main.locator("[data-change-skill=testing]").click()
                area = main.locator("[data-skill-editor=testing] textarea")
                area.wait_for()
                area.fill("x")
                pr = main.locator("[data-skill-pr=testing]")
                assert not pr.get_by_role("button", name="Open as a pull request").is_disabled()
        assert [e for e, _ in frames.errors if "status of 4" not in e] == []
    finally:
        p.close()


AGENTS_SEEN = [s for s in _listed("Agents") if s != "Signed out"]


@pytest.mark.parametrize("scenario", AGENTS_SEEN, indirect=True, ids=[_slug(s) for s in AGENTS_SEEN])
def test_agents_tabs_in_each_inventory_scenario(scenario, browser, tmp_path):
    """map.py SCN_ROWS' "Agents" scenarios on the made week: each tab draws with its tabs, every register row names its
    file and rule, Roles and the Library's old addresses land on the tabs, and nothing on them is switched off."""
    frames = _Frames(scenario, browser, 1280, "light", [tmp_path])
    p, main = frames.page, frames.page.locator("[data-main]")
    try:
        for view in ("area:agents", "area:roles", "area:skills"):
            frames.show(view)
            assert frames.check(view) == [], view
            selected = p.get_by_role("navigation", name="Agents, roles, skills and the runner").locator("[aria-current=page]")
            assert selected.get_attribute("data-tab") == view
            assert main.locator("[data-not-built]").count() == 0
        rows = main.locator("tr[data-role-row]")
        frames.show("area:roles")
        assert rows.count() == 11                                               # the default pack's register
        assert rows.locator("[data-rule]").count() >= 11 and rows.locator("[data-from]").count() == 11
        assert main.locator("[data-routing=none]").count() == 0                   # the scenario's team has a routing.yml
        if scenario.name == "Phone":                    # at 400 px a chip and a file line keep their words whole, and
            p.set_viewport_size({"width": 400, "height": 900})        # the table scrolls in its own box (STK-3977)
            # its words' lines, read from its text alone: the kit's chip holds them in a box of its own (`truncate`),
            # whose edge is not its text's line
            torn = main.locator(".ag-reg td .chip, .ag-reg td .from, .ag-routing td .from").evaluate_all(
                """els => els.filter((e) => { const tops = new Set(), w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
                     for (let n = w.nextNode(); n; n = w.nextNode()) { const r = document.createRange(); r.selectNodeContents(n);
                       for (const x of r.getClientRects()) tops.add(Math.round(x.top)); }
                     return tops.size > 1; })
                   .map((e) => e.textContent)""")
            assert torn == [] and main.locator(".ag-reg td .chip").count() >= 10
            assert p.evaluate("document.documentElement.scrollWidth") <= 400            # the page itself never scrolls
            assert main.locator(".ag-reg > .table").evaluate("e => e.scrollWidth > e.clientWidth")   # its box does
            p.set_viewport_size({"width": 1280, "height": 900})
        _old(p, scenario, "list=roles")                                       # the Library's old address
        p.wait_for_selector("[data-main][data-shown='area:roles'] .studio h1")
        main.locator("tr[data-role-row='Planner'] [data-open-role-file]").click()
        p.wait_for_selector("[data-main][data-shown='lib:roles:roles/planner.md'] .studio h1")
        assert [e for e, _ in frames.errors] == []
    finally:
        p.close()



# --- the Library's lists, moved here (from the frame's test, STK-3727) -------------------------------------------------
@pytest.mark.parametrize("width", [1280, 400])
def test_the_librarys_roles_and_agents_open_as_these_tabs_and_a_roles_file_sits_under_roles(frame, browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(frame.url)
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        _menu(page)
        page.locator(".side [data-view='area:agents']").click()
        page.wait_for_selector("[data-main][data-shown='area:agents'] .studio h1")
        for old, new in (("list=roles", "area:roles"), ("list=agents", "area:agents")):  # the Library's lists moved
            _old(page, frame, old)                       # to Agents > Roles and Agents (STK-3727)
            page.wait_for_selector(f"[data-main][data-shown='{new}'] .studio h1")
            _menu(page)
            assert page.locator(f".side [data-view='{new}']").get_attribute("aria-current") == "page"
        page.goto(frame.url.split("#")[0].rstrip("/") + address("lib:roles:roles/planner.md"))  # a role's file sits
        page.wait_for_selector("[data-main][data-shown='lib:roles:roles/planner.md'] .studio h1")   # under Roles
        assert page.locator(".side [data-view='area:roles']").get_attribute("aria-current") == "page"
        assert errors == []
    finally:
        page.close()


# --- what it changes (STK-4071) ----------------------------------------------------------------------------------------
# Each setting's one line on a team's files (the default pack's roles, three agent files, routing.yml and a zone),
# through the stack's own calls (cli/admin.py `Admin`: /api/where and /api/setting); a role's, an agent's and a skill's
# text; a new file; the refusals the check names; and the registry: every key of the four kinds of file a field here or
# Files only. A skill's own settings and its pull request need main's skills, so they are tests/test_agents_page.py's.
TEAM_ZONES = "zones:\n  build:\n    match: {label: mandately.zone=build}\n    keys: []\n"


def _team(tmp_path, files=None) -> admin.Admin:
    import shutil
    from mandately.core import policy
    from stack_page import SCENARIO_ROUTING
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder, ignore=shutil.ignore_patterns("skills"))
    (folder / "agents").mkdir()
    for n in AGENT_FILES:
        (folder / "agents" / f"{n.lower()}.md").write_text(_agent_file(n))
    for name, text in {"routing.yml": SCENARIO_ROUTING, "zones.yml": TEAM_ZONES, **(files or {})}.items():
        (folder / name).write_text(text)
    return admin.Admin(tmp_path)


def _line(team: admin.Admin, file: str, key: list, value=None, **body) -> dict:
    import json
    w = team.where(file, json.dumps(key))
    return team.setting({"file": file, "hash": w["hash"], **({"ops": body["ops"]} if "ops" in body else
                                                            {"key": key, "value": value})})


def _schema_keys(name: str) -> set[str]:
    """Each key of a file's schema, a row of a table or a list as `[]`, a mapping's whole value where it maps to one."""
    from mandately.core import schema as core_schema
    out: set[str] = set()

    def walk(at: tuple):
        node = core_schema.at_path(name, list(at)) if at else core_schema.schema(name)
        for k in node.get("properties") or {}:
            sub = core_schema.at_path(name, [*at, k]) or {}
            if sub.get("type") == "object" and sub.get("properties"):
                walk((*at, k))
            elif sub.get("type") == "array" and isinstance(sub.get("items"), dict) and (
                    sub.get("x-map") or sub["items"].get("type") == "object"):
                if sub.get("x-map-value"):
                    out.add(".".join((*at, k, "[]")))
                else:
                    out.update(f"{'.'.join((*at, k, '[]'))}.{c}" for c in sub["items"].get("properties") or {})
            else:
                out.add(".".join((*at, k)))
    walk(())
    return out


def test_every_front_matter_key_and_every_key_of_routing_yml_is_a_field_here_or_named_files_only():
    from mandately.cli import agents as agents_cli
    from mandately.core import agents as core_agents
    from mandately.core import roles as core_roles
    # every key the loaders read is its schema's: an agent's (core.agents), a role's (core.roles), a skill's (core.skills)
    assert _schema_keys("agent.md") == set(core_agents.KEYS) and _schema_keys("role.md") == set(core_roles.KEYS)
    assert _schema_keys("skill.md") == {"name", "description"}
    for file, schema in ((agents_cli.AGENT, "agent.md"), (agents_cli.ROLE, "role.md"), (agents_cli.SKILL, "skill.md"),
                         (agents_cli.ROUTING, "routing.yml")):
        keys = _schema_keys(schema)
        fields = {".".join(f.key) for s, f in admin.FIELDS if f.file == file}
        only = {k for (f, k) in admin.FILES_ONLY if f == file}
        assert keys - fields - only == set(), file
        assert fields & only == set() and (fields | only) - keys == set(), file
        assert all(why for (f, _), why in admin.FILES_ONLY.items() if f == file)
    views = {f.file: f.view for s, f in admin.FIELDS if s.name == "agents"}
    assert views == {agents_cli.AGENT: "area:agents", agents_cli.ROLE: "area:roles", agents_cli.SKILL: "area:skills",
                     agents_cli.ROUTING: "area:roles"}


EACH = [  # (file, key, value, the lines it makes)
    ("agents/builder.md", ["role"], "Builds and tests what an issue asks.",
     ["-role: Builds what an issue asks.", "+role: Builds and tests what an issue asks."]),
    ("agents/builder.md", ["model"], "claude-opus-5-5", ["-model: claude-sonnet-5", "+model: claude-opus-5-5"]),
    ("agents/builder.md", ["zone"], "build", ["+zone: build"]),
    ("agents/builder.md", ["skills"], ["testing", "release-gates"], ["-skills: [testing]", "+skills: [testing, release-gates]"]),
    ("roles/builder.md", ["does"], "Builds each item of a plan.",
     ["-does: Builds each item of a released plan, on a branch, as a pull request.", "+does: Builds each item of a plan."]),
    ("roles/builder.md", ["may"], ["build", "ask", "land"], ["-may: [build, ask]", "+may: [build, ask, land]"]),
    ("roles/builder.md", ["model"], "claude-opus-5-5", ["-model: claude-sonnet-5-5", "+model: claude-opus-5-5"]),
    ("roles/builder.md", ["zone"], "build", ["+zone: build"]),
    ("roles/builder.md", ["capacity"], 3, ["+capacity: 3"]),
    ("routing.yml", ["lane", "metadata"], "track", ["+lane:", "+  metadata: track"]),
    ("routing.yml", ["routes", "0"], {"when": ["lane is runner"], "then": "Planner", "why": "lane runner"},
     ["-  - {when: [lane is runner], then: Builder, why: lane runner}",
      "+  - {when: [lane is runner], then: Planner, why: lane runner}"]),
    ("routing.yml", ["seats", "build"], ["Builder"], ["-  build: [Builder, Planner]", "+  build: [Builder]"]),
    ("routing.yml", ["no_seat"], ["Reviewer"], ["+no_seat: [Reviewer]"]),
    ("routing.yml", ["lend", "0"], {"from": "lead", "to": "build", "max_hours": 3},
     ["-  - {from: lead, to: build, max_hours: 5}", "+  - {from: lead, to: build, max_hours: 3}"]),
]


@pytest.mark.parametrize("file,key,value,lines", EACH, ids=[f"{f}:{'.'.join(k)}" for f, k, _, _ in EACH])
def test_each_field_makes_its_one_line(tmp_path, file, key, value, lines):
    r = _line(_team(tmp_path), file, key, value)
    assert (r["ok"], r["problem"]) == (True, None)
    assert [ln for ln in r["lines"] if not ln.startswith(("-format", "+format"))] == lines


def test_who_acts_as_a_role_its_model_per_lane_and_retired_are_settings_of_their_own_shape(tmp_path):
    team = _team(tmp_path)
    acts = _line(team, "roles/planner.md", ["identity"], ops=[{"op": "set", "key": ["identity"], "value": {"agent": "Builder"}}])
    assert acts["lines"] == ["-identity: {agent: Planner}", "+identity: {agent: Builder}"]
    assert acts["ok"] and acts["problem"] is None
    same = _line(team, "roles/reviewer.md", ["identity"], ops=[{"op": "set", "key": ["identity"], "value": {"agent": "Builder"}}])
    assert same["ok"] is False and "which may review a change and also write one" in same["problem"]   # the register's rule
    lanes = _line(team, "roles/builder.md", ["model"], ops=[{"op": "set", "key": ["model"], "value": {"claude": "claude-opus-5-5"}}])
    assert lanes["ok"] and lanes["lines"] == ["-model: claude-sonnet-5-5", "+model:", "+  claude: claude-opus-5-5"]
    retire = _line(team, "roles/ops.md", ["retired"], ops=[*({"op": "remove", "key": [k]} for k in ("does", "may", "identity", "model")),
                                                          {"op": "set", "key": ["retired"], "value": True}])
    assert retire["ok"] and "+retired: true" in retire["lines"] and "-does: Reads production when an alert fires, finds the cause and files the fix." in retire["lines"]
    w = team.where("roles/builder.md", '["capacity"]')                       # unset: Mandately's own default, 1
    assert (w["line"], w["value"]) == ("Mandately's own default · core/roles.py · Role.slots", None)
    assert team.where("routing.yml", '["lend", "0"]')["control"]["columns"][2]["default"]["value"] == 5


def test_a_role_or_an_agents_text_is_one_change_below_its_front_matter(tmp_path):
    team = _team(tmp_path)
    for path in ("agents/builder.md", "roles/reviewer.md"):
        w = team.where(path, '["name"]')
        r = team.setting({"file": path, "hash": w["hash"], "body": "Read the change, then pass it.\n"})
        assert r["ok"] and r["lines"][-1] == "+Read the change, then pass it."
        assert all(ln[1:].strip() and not ln.startswith(("-name", "+name", "--", "+-")) for ln in r["lines"])
    assert team.setting({"file": "agents/builder.md", "hash": team.where("agents/builder.md", '["name"]')["hash"],
                         "body": "Start with `brief`.\n"})["lines"] == []                         # the same text: nothing
    with pytest.raises(admin.Refused, match="no text below a front matter"):
        team.setting({"file": "routing.yml", "hash": None, "body": "x"})


def test_a_new_agent_role_or_routing_starts_from_its_starter_and_a_taken_file_is_refused(tmp_path):
    from mandately.cli import agents as agents_cli
    team = _team(tmp_path)
    starters = agents_cli.starters()
    agent = team.setting({"file": "agents/scout.md", "create": starters["agent"].replace('name: "New agent"', "name: Scout")})
    assert agent["ok"] and agent["lines"][:2] == ["+---", "+name: Scout"]
    assert agent["missing"] == "Your folder has no agents/scout.md: this adds it."
    role = starters["roles"]["builder.md"].replace("name: Builder", "name: Front-end builder").replace(
        "identity: {agent: Builder}", "identity: {agent: Builder}")
    made = team.setting({"file": "roles/front-end-builder.md", "create": role})
    assert made["ok"] and made["lines"][:3] == ["+---", "+name: Front-end builder", "+does: Builds each item of a released plan, on a branch, as a pull request."]
    wrong = team.setting({"file": "roles/designer.md", "create": role})           # a name its file is not named by
    assert wrong["ok"] is False and "so the file is named front-end-builder.md" in wrong["problem"]
    with pytest.raises(admin.Refused, match="is in .mandately/ already"):
        team.setting({"file": "agents/builder.md", "create": "---\nname: Builder\n---\nx\n"})
    with pytest.raises(admin.Refused, match="no role's or agent's file"):
        team.setting({"file": "people.yml", "create": "owner: [ann]\n"})
    bare = _team(tmp_path / "bare")                                         # no routing.yml: the first route adds it
    (bare.folder / "routing.yml").unlink()
    first = bare.setting({"file": "routing.yml", "hash": None, "ops": [{"op": "put", "key": ["routes"], "value": [
        {"when": ["lane is runner"], "then": "Builder", "why": "lane runner"}]}]})
    assert first["ok"] and first["lines"] == ["+routes: [{when: [lane is runner], then: Builder, why: lane runner}]"]


@pytest.mark.parametrize("file,key,value,says", [
    ("agents/builder.md", ["model"], "claude-ultra-9", "agents/builder.md: `model` is claude-ultra-9, which prices.yml lacks"),
    ("roles/builder.md", ["model"], "claude-ultra-9", "roles/builder.md: `model` is claude-ultra-9, which prices.yml lacks"),
    ("agents/builder.md", ["zone"], "deploy", "agents/builder.md: `zone` is deploy, which zones.yml does not name: it has build"),
    ("roles/planner.md", ["identity"], {"agent": "Lander"}, "roles/planner.md: `identity` is the agent Lander, which no file in agents/ names"),
    ("routing.yml", ["other_seat"], "spare", "routing.yml: lend[0].from is lead, which is no seat this file names"),
    ("routing.yml", ["routes", "0"], {"when": ["role is Designer"], "then": "Builder", "why": "design"},
     "routing.yml: routes[0].when: the role Designer is no role in your register"),
    ("routing.yml", ["routes", "0"], {"when": ["lane is runner"], "then": "Scout", "why": "lane runner"},
     "routing.yml: routes[0].then is Scout, which acts as no role in your register that takes items"),
    ("routing.yml", ["lend", "0"], {"from": "build", "to": "build"}, "routing.yml: lend[0] lends build to itself"),
], ids=["agent-model", "role-model", "agent-zone", "role-agent", "other-seat", "route-role", "route-agent", "lend-itself"])
def test_the_check_refuses_a_change_it_names(tmp_path, file, key, value, says):
    r = _line(_team(tmp_path), file, key, value)
    assert r["ok"] is False and r["problem"].startswith(says), r["problem"]


def test_the_screen_reads_every_setting_it_draws_in_one_call(tmp_path):
    import json
    from mandately.cli import agents as agents_cli
    team = _team(tmp_path)
    register = admin._register(team.folder)
    got = agents_cli.settings(team, team.folder, register, [])
    keys = [tuple(json.loads(k)) for k in got]
    assert ("agents/builder.md", "skills") in keys and ("roles/builder.md", "capacity") in keys
    assert ("routing.yml", "routes", "1") in keys and ("routing.yml", "seats", "build") in keys    # the row after the last
    assert all("error" not in w for w in got.values())
    assert agents_cli.settings(team, team.folder, register, []) is got                     # kept while the files say the same
    (team.folder / "roles" / "ops.md").unlink()                             # the default pack's file counts
    texts = agents_cli.texts(team.folder, admin._register(team.folder))
    assert texts["agents/builder.md"]["body"] == "Start with `brief`.\n" and texts["agents/builder.md"]["hash"]
    assert texts["roles/ops.md"]["hash"] is None and texts["roles/ops.md"]["body"].startswith("It looks into")


# What the Library's editors of these files did, and where each is now (STK-4071): lib:roles and lib:agents (their
# role and agent drawers, New role and New agent) and a skill's Change its text. Each row is (the editor, what it did,
# the view, the element that does it now); a name is Files only (a new name is a new file: New role, New agent, New
# skill).
PARITY = [
    ("lib:roles", "name: a new role", "area:roles", "[data-new-role]"),
    ("lib:roles", "what it does", "area:roles", "[data-role-editor='roles/builder.md'] [data-setting='roles/builder.md does']"),
    ("lib:roles", "what it may do", "area:roles", "[data-role-editor='roles/builder.md'] [data-setting='roles/builder.md may'] [data-chip=land]"),
    ("lib:roles", "acts as", "area:roles", "[data-role-editor='roles/builder.md'] [data-setting='roles/builder.md identity'] select"),
    ("lib:roles", "model, and New model", "area:roles", "[data-role-editor='roles/builder.md'] [data-ag-new-model]"),
    ("lib:roles", "zone, and New zone", "area:roles", "[data-role-editor='roles/builder.md'] [data-ag-new-zone]"),
    ("lib:roles", "at most at once", "area:roles", "[data-role-editor='roles/builder.md'] [data-setting='roles/builder.md capacity'] input"),
    ("lib:roles", "instructions", "area:roles", "[data-role-editor='roles/builder.md'] [data-role-text]"),
    ("lib:roles", "delete, the pack's role again", "area:roles", "[data-role-editor='roles/builder.md'] [data-ag-delete]"),
    ("lib:roles", "the file itself", "area:roles", "[data-item-actions] [data-open-role-file='roles/builder.md']"),
    ("lib:agents", "name: a new agent", "area:agents", "[data-new-agent]"),
    ("lib:agents", "what it is for", "area:agents", "[data-agent-editor=Builder] [data-setting='agents/builder.md role'] input"),
    ("lib:agents", "model", "area:agents", "[data-agent-editor=Builder] [data-setting='agents/builder.md model'] select"),
    ("lib:agents", "zone", "area:agents", "[data-agent-editor=Builder] [data-setting='agents/builder.md zone'] select"),
    ("lib:agents", "skills given or taken", "area:agents", "[data-agent-editor=Builder] [data-setting='agents/builder.md skills'] [data-chip=testing]"),
    ("lib:agents", "instructions", "area:agents", "[data-agent-editor=Builder] [data-text-editor='agents/builder.md'] textarea"),
    ("lib:agents", "delete", "area:agents", "[data-agent-editor=Builder] [data-ag-delete]"),
    ("lib:agents", "the file itself", "area:agents", "[data-open-file='agents/builder.md']"),
    ("people.yml", "agents: the accounts agents act through, linked to Company > People with its rule", "area:agents",
     "[data-ag-accounts] [data-ag-people] ~ [data-rule='people.yml agents']"),
    ("skill text", "each file of the skill, as one pull request", "area:skills", "[data-change-skill=testing]"),
    ("skill text", "its description", "area:skills", "[data-skill-setting=testing] [data-setting='skills/testing/SKILL.md description'] input"),
]


@pytest.mark.parametrize("agents_board", ["Three online"], indirect=True)
@pytest.mark.parametrize("width,scheme", [(w, c) for w in WIDTHS for c in SCHEMES], ids=[f"{w}-{c}" for w in WIDTHS for c in SCHEMES])
def test_agents_roles_and_skills_edit_states(agents_board, browser, width, scheme, tmp_path):
    """STK-4071's edit states at 400 and 1280 px, light and dark: an agent's model changed with its one line, a role's
    items at once, New role's file, a route sent to an agent of no role that takes items (refused, in words), a skill's
    words and New skill. At 1280 px light, every row of `PARITY` is found where it is now."""
    frames = _Frames(agents_board, browser, width, scheme, _shots(tmp_path))
    p, main = frames.page, frames.page.locator("[data-main]")
    found = {}
    try:
        frames.show("area:agents")
        _agent(p, "Builder").locator("[data-change-agent='Builder']").click()      # its page's Settings
        ed = main.locator("[data-agent-editor='Builder']")
        model = ed.locator("[data-ag-key=model]")
        model.locator("[data-setting-layers]").wait_for()
        model.locator("select").select_option(label="claude-opus-5-5")
        model.locator("[data-setting-says]").wait_for()
        assert model.locator("[data-setting-says]").inner_text() == "Model: claude-opus-5-5, was claude-sonnet-5."
        assert model.locator(".diff").inner_text().splitlines() == ["-model: claude-sonnet-5", "+model: claude-opus-5-5"]
        frames.save("agents-edit")
        assert frames.check("area:agents") == []
        _found(p, PARITY, "area:agents", found)                                     # on the agent's page
        frames.show("area:agents")
        _found(p, PARITY, "area:agents", found)                                     # and on the list
        frames.show("area:roles")
        main.locator("[data-ag-change='roles/builder.md']").click()                 # the role's page, its Settings
        role = main.locator("[data-role-editor='roles/builder.md']")
        cap = role.locator("[data-ag-key=capacity]")
        cap.locator("[data-setting-layers]").wait_for()
        cap.locator("input").fill("2")
        cap.locator("[data-setting-says]").wait_for()
        assert cap.locator(".diff").inner_text() == "+capacity: 2"
        may = role.locator("[data-ag-key=may]")         # a verb given, then one taken away, in place (Flows > Issues' before)
        may.locator("[data-chip=land]").click()
        may.locator("[data-setting-says]").wait_for()
        assert may.locator(".diff").inner_text().splitlines() == ["-may: [build, ask]", "+may: [build, ask, land]"]
        may.locator("[data-chip=ask]").click()
        may.get_by_text("+may: [build, land]").wait_for()
        assert may.locator("[data-setting-open]").is_enabled()
        frames.save("role-edit")
        assert frames.check("area:roles") == []
        _found(p, PARITY, "area:roles", found)                                      # on the role's page
        frames.show("area:roles")
        main.locator("[data-new-role]").click()
        main.get_by_placeholder("such as Front-end builder").fill("Front-end builder")
        main.locator("[data-ag-name=role]").click()
        made = main.locator("[data-new-file='roles/front-end-builder.md']")
        made.locator("[data-setting-open]").wait_for()
        assert made.locator(".diff").inner_text().splitlines()[1] == '+name: "Front-end builder"'
        frames.save("roles-edit")
        assert frames.check("area:roles") == []
        _found(p, PARITY, "area:roles", found)                                      # and on the list
        main.locator("tr[data-route='0'] [data-opens]").click()
        route = main.locator("[data-ag-open='routes.0']")
        route.locator("[data-setting-layers]").wait_for()
        route.locator(".setting-c").nth(1).locator("select").select_option(label="Conductor")
        route.locator("[data-setting-problem]").wait_for()
        assert route.locator("[data-setting-problem]").inner_text().startswith(
            "The check refuses it: routing.yml: routes[0].then is Conductor, which acts as no role in your register "
            "that takes items")
        assert route.locator("[data-setting-open]").is_disabled()
        frames.save("roles-refused")
        frames.show("area:skills")
        main.locator("[data-team-skill=testing] [data-opens]").click()
        words = main.locator("[data-skill-setting=testing]")
        words.locator("[data-setting-layers]").wait_for()
        assert words.locator("[data-setting-layers]").inner_text().splitlines()[-1] == (
            "team · skills/testing/SKILL.md · How we test a change before it merges. · this one counts")
        words.locator("input").fill("How we test a change.")
        words.locator("[data-setting-says]").wait_for()
        main.locator("[data-new-skill]").click()
        main.get_by_placeholder("such as code-review").fill("code-review")
        main.locator("[data-ag-name=skill]").click()
        main.locator("[data-new-file='skills/code-review/SKILL.md'] [data-setting-open]").wait_for()
        frames.save("skills-edit")
        assert frames.check("area:skills") == []
        _found(p, PARITY, "area:skills", found)
        if (width, scheme) == (1280, "light"):
            assert [r for r, n in found.items() if not n] == []
            assert len(found) == len(PARITY)
            frames.show("area:agents")                               # people.yml `agents` opens where it is changed
            main.locator("[data-ag-people]").click()
            p.wait_for_selector("[data-main][data-shown='area:company:people']")
        assert [e for e, _ in frames.errors] == []
    finally:
        p.close()
