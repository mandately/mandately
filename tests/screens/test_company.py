"""Settings > Company (ui/src/screens/company/, cli/company.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import json
import shutil

import pytest

from mandately.core import policy
from stack_page import (BARE_AGENT, address, NAMED_AGENT, _Frames, _listed, _slug, _until, frame,  # noqa: F401 - fixtures
                        made_weeks, menu_item, named_team, on_laptop, repo, scenario, scenario_files, snap)
from test_signin import call, current, multica, sign_in  # noqa: F401 - fixtures

# Its eight sections, each a place in the menu under Company, an area of the settings menu of its own, no longer a group
# inside Settings (STK-5188; shell.js `menu`, a screen's list of places); Guides since STK-5766.
SECTIONS = {"people": "People and rights", "classes": "Impact classes", "paths": "The owner's paths and keys",
            "prices": "Prices and budgets", "zones": "Zones", "words": "Words", "guides": "Guides",
            "connections": "Connections"}
PLACES = {f"area:company:{k}": ("Company", label, 10 * (i + 1)) for i, (k, label) in enumerate(SECTIONS.items())}
FRAMED = {"area:company": ("Settings", _listed("Settings"))}
FRAMED_AT = {"area:company": 285}
# the screen's one view the frames name opens at its first section's address in the app (`/settings/company/people`)
OPENS = {"area:company": "area:company:people"}


# --- Settings > Company (STK-3734, the canvas's AppSettings; UI30, UI31) -------------------------------------------------
# The company's settings as one screen, read-only, in each scenario the inventory lists for "Settings": every field says
# in one line where its value comes from (the layer that counts, its file, its key opening the file; STK-3966), every
# row its rule, the Library's editors open from each section's Edit rules, and a person with no right sees its adds off.
def _company_files() -> dict[str, str]:
    """A team that sets a value of its own beside the default pack's: people.yml's sign-in length and Ann's GitHub
    login, and one word of its own in lifecycle.yml."""
    from test_reads import PEOPLE as TEAM
    life = (policy.DEFAULT_PACK / "lifecycle.yml").read_text()
    return {"people.yml": TEAM + "session_hours: 24\naliases: {ann-gh: ann@wexby.test}\n",
            "lifecycle.yml": life + "\nwords:\n  expedite: release\n"}


def test_company_reads_each_field_with_where_its_value_comes_from(tmp_path):
    """cli/company.py over a team folder with some files of its own and some left to the default pack: a value the
    team's file sets counts as the team's, with the pack's beside it; a key neither sets says Mandately's own default
    applies, with the file and the constant it comes from; a file the team lacks is the default pack's whole (prices.yml); a file neither holds has no value."""
    from mandately.cli import company
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    (folder / "prices.yml").unlink()                                   # the default pack's prices apply
    for name, text in _company_files().items():
        (folder / name).write_text(text)
    d = company.data(policy.load(folder), folder)
    people = {f["key"]: f for f in d["fields"]["people.yml"]}
    hours = people["session_hours"]
    assert hours["counts"] == "team" and hours["value"] == 24
    assert [(x["layer"], x["file"], x["value"], x["counts"]) for x in hours["layers"]] == [
        ("default pack", "packs/default/people.yml", 12, False), ("team", "people.yml", 24, True)]
    assert people["timezone"]["counts"] is None and people["timezone"]["help"].endswith("Without it, the machine's.")
    assert people["timezone"]["own_default"] == {"layer": "Mandately's own default", "file": "core/policy.py",
                                                 "key": "_timezone", "value": None}      # a function: no one value
    assert hours["own_default"] is None                                # a value counts: no default to name
    from test_reads import PEOPLE as TEAM                              # no session_hours, recheck or waiting_order
    (folder / "people.yml").write_text(TEAM)
    loaded = policy.load(folder)
    rows = {f["key"]: f for f in company.data(loaded, folder)["fields"]["people.yml"]}
    pack = policy.default_document("people.yml")
    for key in policy.PACK_ROWS["people.yml"]:                         # the loader's per-key rows: the pack's counts
        assert getattr(loaded, key) == (tuple(pack[key]) if isinstance(pack[key], list) else pack[key]), key
        assert rows[key]["counts"] == "default pack" and rows[key]["value"] == pack[key], key
        assert [(x["layer"], x["counts"]) for x in rows[key]["layers"]] == [("default pack", True), ("team", False)]
    assert rows["session_hours"]["value"] == 12
    for name, text in _company_files().items():
        (folder / name).write_text(text)
    assert {"owner", "roles", "aliases", "agents", "rights", "format"}.isdisjoint(people)     # the table's, or none
    assert d["files"]["prices.yml"] == {"own": False, "pack": True, "counts": "default pack",
                                        "pack_file": "packs/default/prices.yml", "hash": None}   # none in the folder
    assert d["prices"]["from"]["models"]["counts"] == "default pack"
    assert {m["model"] for m in d["prices"]["models"]} >= {"claude-opus-5-5", "claude-sonnet-5-5"}
    assert d["zones"] == {"zones": [], "from": {"layers": [], "counts": None, "file": "zones.yml", "key": "zones",
                                                "value": None, "own_default": None}}
    rows = {r["id"]: r for r in d["people"]["people"]}
    assert list(rows) == ["ann@wexby.test", "bo@wexby.test"]                  # the owner first, agents apart
    assert rows["ann@wexby.test"]["owner"] and rows["ann@wexby.test"]["holds"] == ["release", "go", "ship"]
    assert rows["ann@wexby.test"]["signs_in_as"] == ["ann@wexby.test", "ann-gh"]
    assert rows["bo@wexby.test"]["holds"] == ["release", "go", "ship"]
    assert [a["id"] for a in d["people"]["agents"]] == ["planner@wexby.test", "builder@wexby.test",
                                                        "reviewer@wexby.test"]
    assert d["people"]["from"]["aliases"]["counts"] == "team"
    assert [c["key"] for c in d["classes"]] == ["A", "B", "C", "D", "E"]
    assert all(c["rule"] == {"file": "classes.yml", "key": f"classes.{c['key']}"} for c in d["classes"])
    assert d["words"]["words"] == [{"word": "expedite", "command": "release", "class": None, "right": "release",
                                    "holders": ["ann@wexby.test", "bo@wexby.test"],
                                    "rule": {"file": "lifecycle.yml", "key": "words.expedite"}}]
    assert d["fields"]["sensitive.yml"] == d["fields"]["prices.yml"] == []      # settings now (STK-4065)
    from mandately.cli import admin
    a = admin.Admin(tmp_path)                                          # each file's settings, its section's alone
    held = {k: v for name, _ in company.IN_PLACE for k, v in company.settings(a, folder, "v1", name).items()}
    assert all(json.loads(k)[0] == "prices.yml" for k in company.settings(a, folder, "v1", "prices.yml"))
    go = held[company.key_of("sensitive.yml", ("go_paths",))]
    assert ".mandately/*" in go["value"] and go["counts"] == "team" and go["control"]["kind"] == "paths"
    assert held[company.key_of("lifecycle.yml", ("words", "expedite"))]["value"] == "release"
    assert company.key_of("prices.yml", ("models", "claude-opus-5-5")) in held          # each row of each table
    assert d["fields"]["connections.yml"] == []                               # the pack has none, nor the team
    (folder / "connections.yml").write_text("board: {kind: multica, workspace: wexby}\ngit: {kind: github}\n")
    conns = {f["key"]: f["counts"] for f in company.data(policy.load(folder), folder)["fields"]["connections.yml"]}
    assert conns == {"board.kind": "team", "board.workspace": "team", "board.control": None, "board.writes": None,
                     **{f"git.{k}": None for k in ("issue_prefix", "deploys", "merges", "environments", "workflows",
                                                   "writes", "repos")}, "git.kind": "team"}   # the Library's, set or not


SETTINGS_SEEN = [s for s in _listed("Settings") if s != "Signed out"]


def _section(p, sec: str):
    """A Company section opened from the shell's settings menu, a phone's drawer (the screen keeps no menu of its own
    since STK-5188): its part of the main, once its own read has landed (its frame draws before, STK-5474)."""
    menu_item(p, f"area:company:{sec}").click()
    section = p.locator(f"[data-main][data-shown='area:company:{sec}'] [data-company-sec={sec}]")
    section.locator(f"[data-section={sec}]:not([aria-busy])").wait_for()
    return section


def _unfold(main, group: str):
    """A Company group, folded at rest (STK-4287's final sweep: kit Fold, `data-co-group` on it), opened as a person
    opens it; open already, as it stays while the page is open, it is left so. The group."""
    fold = main.locator(f"[data-co-group='{group}']")
    head = fold.locator(".adv-h").first
    if head.get_attribute("aria-expanded") == "false":
        head.click()
    fold.locator(".adv-b").wait_for()
    return fold


@pytest.mark.parametrize("scenario_files", [_company_files()])
@pytest.mark.parametrize("scenario", SETTINGS_SEEN, indirect=True, ids=[_slug(s) for s in SETTINGS_SEEN])
def test_company_shows_every_section_with_where_each_value_comes_from(scenario, browser, tmp_path):
    frames = _Frames(scenario, browser, 1280, "light", [tmp_path])
    p = frames.page
    try:
        frames.show("area:company")                 # People and rights, at its own address: one section a page
        assert frames.check("area:company") == []
        main = p.locator("[data-main]")
        assert main.locator("[data-company-sec]").evaluate_all("els => els.map((e) => e.dataset.companySec)") == ["people"]
        assert main.locator("nav").count() == 0          # no menu of its own: the settings menu lists its sections
        side = p.locator(".side")
        assert side.get_attribute("data-menu-shown") == "settings"
        assert side.locator("[data-area=Company] [data-view] > .name").all_inner_texts() == list(SECTIONS.values())
        assert side.locator("[data-view='area:company:people']").get_attribute("aria-current") == "page"
        on_laptop(scenario, p)                  # the one line a laptop changes (UI35)
        people = main.locator("[data-people]")
        assert people.locator("thead th").evaluate_all("els => els.map((e) => e.textContent)") == [
            "Person", "release", "go", "ship", "Signs in as", "Asked in", ""]
        assert people.locator("[data-person]").evaluate_all("els => els.map((e) => e.dataset.person)") == [
            "ann@wexby.test", "bo@wexby.test"]
        ann = people.locator("[data-person='ann@wexby.test']")
        assert ann.locator(".who-n").inner_text() == "Ann Smith"   # Multica's name
        assert ann.locator(".yes").count() == 3
        assert ann.locator("[data-signs-in] code").all_inner_texts() == ["ann@wexby.test", "ann-gh"]
        assert people.locator("[data-agent]").count() == 3
        assert people.locator("[data-agent] [data-signs-in]").all_inner_texts() == ["Never signs in"] * 3
        assert people.locator("[data-agent] [data-is=agent]").count() == 3
        froms = main.locator("[data-from]").all_inner_texts()                # a read-only field: the layer that counts
        assert "team · people.yml · owner, roles, aliases, agents" in froms              # the table's keys share one
        assert not [f for f in froms if "this one counts" in f]
        assert not [f for f in froms if "not set" in f and "people.yml" in f]           # the People line in words
        assert main.locator("[data-co-no-rights]").inner_text() == \
            "Your team adds no right beyond release, go and ship yet. Add a right adds one."      # (STK-4137)
        assert main.locator("[data-co-group]").evaluate_all("els => els.map((e) => e.dataset.coGroup)") == [
            "owner", "aliases", "asks", "session", "boxes", "deputies"]                    # each group folded at rest (STK-4287)
        assert main.locator("[data-co-group] .adv-b, [data-co-group] [data-setting]").count() == 0
        _unfold(main, "session").locator("[data-setting-layers]").first.wait_for()    # each key a setting (STK-4064)
        assert main.locator("[data-setting-company]").count() == 1                      # the empty company layer: said
        assert main.locator("[data-setting-company]").get_attribute("data-layer-row") == "company"  # once, in the
        assert main.locator("[data-setting-layers] [data-layer-of=company]").count() == 0   # legend, on no field
        counts = lambda file, key: main.locator(f"[data-setting='{file} {key}'] [data-setting-layers] [data-counts]").inner_text()  # noqa: E731
        assert counts("people.yml", "session_hours") == "team · people.yml · 24 · this one counts"
        assert counts("people.yml", "waiting_order").startswith("the default pack · packs/default/people.yml · Answer")
        assert main.locator("[data-setting='people.yml waiting_order'] [data-setting-pack]").count() == 1
        assert counts("people.yml", "timezone") == "Mandately's own default · core/policy.py · _timezone · this one counts"
        rules = set(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        adds = main.locator("[data-company-sec=people] .row").first
        assert adds.locator("[data-co-add]").count() == 2
        off = [main.locator("[data-co-edit]").is_disabled()]                     # each page's one Edit rules: off?

        def section(sec: str):
            frames.show(f"area:company:{sec}")
            assert main.locator("[data-company-sec]").evaluate_all("els => els.map((e) => e.dataset.companySec)") == [sec]
            assert main.locator("[data-co-edit]").count() == 1
            off.append(main.locator("[data-co-edit]").is_disabled())
            return main.locator(f"[data-company-sec={sec}]")

        section("classes")
        assert main.locator("[data-class]").evaluate_all("els => els.map((e) => e.dataset.class)") == \
            ["A", "B", "C", "D", "E"]
        classes = main.locator("[data-classes]")                                 # the class cells hold no file lines
        assert classes.locator("[data-rule], [data-from], .from").count() == 0
        assert main.locator("[data-company-sec=classes] [data-from='team classes.yml']").first.inner_text() == \
            "team · classes.yml · classes.A, classes.B, classes.C, classes.D, classes.E"
        _unfold(main, "more").locator("[data-setting-layers]").first.wait_for()      # Consent and review
        assert counts("classes.yml", "review_rounds") == "Mandately's own default · core/policy.py · ROUNDS · this one counts"
        rules |= set(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        sec = section("paths")
        for group in ("known_red", "steward"):
            _unfold(main, group)
        drawn = set(sec.locator("[data-setting]").evaluate_all("els => els.map((e) => e.dataset.setting)"))
        sec = section("prices")
        assert main.locator("[data-from]:has([data-from-of='prices.yml models'])").inner_text() == \
            "team · prices.yml · models"
        rules |= set(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        if scenario.name == "Phone":                                            # at 400 px a cell keeps its words whole
            p.set_viewport_size({"width": 400, "height": 900})
            torn = main.locator(".co-sec td .co-key, .co-sec td .from span, .co-from .linklike").evaluate_all(
                "els => els.filter((e) => e.getClientRects().length > 1).map((e) => e.textContent)")
            assert torn == []
            assert main.locator(".co-sec td .co-key").count() >= 6 and frames.check("area:company:prices") == []
            p.set_viewport_size({"width": 1280, "height": 900})
        _unfold(main, "reading")
        drawn |= set(sec.locator("[data-setting]").evaluate_all("els => els.map((e) => e.dataset.setting)"))
        assert {"sensitive.yml go_paths", "sensitive.yml known_red", "sensitive.yml steward.canary.issue",
                "prices.yml currency", "prices.yml backfill_from"} <= drawn            # each value a setting in place
        section("zones")
        assert main.locator("[data-from]:has([data-from-of='zones.yml zones'])").inner_text() == \
            "team · zones.yml · zones"                                       # the scenario's team has its zones
        section("words")
        word = main.locator("[data-word-row=expedite]")
        assert word.locator(".co-says").inner_text() == "Your word expedite stands for release"
        assert main.locator("[data-not-built]").count() == 0                    # Add a word is built (STK-4065)
        rules |= set(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        assert {"people.yml owner", "people.yml agents", "classes.yml classes.C", "prices.yml models.claude-opus-5-5",
                "lifecycle.yml words.expedite", "core/policy.py load"} <= rules
        section("connections")
        lines = main.locator("[data-field]").evaluate_all("els => els.map((e) => e.querySelectorAll('[data-from]').length)")
        assert lines and set(lines) == {1}
        conns = main.locator("[data-connection]").evaluate_all("els => els.map((e) => e.dataset.connection)")
        assert conns == ["board", "git"]
        assert main.locator("[data-company-sec=connections] :is(input, select, textarea)").count() == 0   # read only
        if scenario.name == "No right":                 # Cara holds no right: read only, said once (STK-3975)
            assert off == [True] * 7
            assert main.locator("[data-read-only]").all_inner_texts() == [
                "You hold no right in people.yml, so this page is read-only for you."]
            frames.show("area:company")
            assert all(adds.locator("[data-co-add]").nth(i).is_disabled() for i in range(2))
            _unfold(main, "asks")
            assert main.locator("[data-setting] input:enabled, [data-co-change]:enabled, [data-co-add]:enabled").count() == 0
        else:
            assert off == [False] * 7 and main.locator("[data-read-only]").count() == 0
        assert main.locator("[data-as-of]").count() >= 1
        _section(p, "words")                                                    # a section from the settings menu
        assert p.locator(".side [data-view='area:company:words']").get_attribute("aria-current") == "page"
        assert main.locator("[data-company-sec]").evaluate_all("els => els.map((e) => e.dataset.companySec)") == ["words"]
        frames.show("area:company")
        if scenario.name != "No right":
            main.locator("[data-co-edit=people]").click()                       # Edit rules: the file in Files
            p.wait_for_selector("[data-main][data-shown='file:people.yml'] .studio h1")
            assert p.locator(".side [data-view='area:files']").get_attribute("aria-current") == "page"
            frames.show("area:company")
        _unfold(main, "session").locator("[data-setting='people.yml session_hours'] [data-setting-file]").click()   # its file
        p.wait_for_selector("[data-main][data-shown='file:people.yml'] .studio h1")                              # in Files
        assert [e for e, _ in frames.errors if "status of 401" not in e] == []
    finally:
        p.close()


# --- names (STK-4017): Company and the Library's People say a person as the header does and an agent's account as
# Agents does, never by a login or an account id where the stack knows a name; the id stays as the name's title.
def test_company_names_people_and_agents_as_the_header_does(frame, monkeypatch):
    """A releaser's look at a team's stack: the header said their name while Company said their login and the
    owner's, and 11 agents' accounts by id. Each person reads by `name_of`'s rule, signed in or not, and each agent by
    its push."""
    named_team(frame, monkeypatch)
    h, _ = sign_in(frame, "tok-bo")
    assert call(frame, "GET", "/api/session", headers={"Cookie": h["Cookie"]})[2]["person"]["called"] == "Bo"
    status, _, d = current(frame, "/api/company", headers=h)
    assert status == 200 and d["read"] is True
    assert [(r["id"], r["name"]) for r in d["people"]["people"]] == [("ann@wexby.test", "Ann"), ("bo", "Bo")]
    assert [(a["id"], a["name"]) for a in d["people"]["agents"]] == [(NAMED_AGENT, "Builder"), (BARE_AGENT, None)]


def test_each_company_section_reads_only_what_it_draws(frame, monkeypatch):
    """Each section is its own read (STK-5474, cli/company.py `ROUTES`): its file's entry and rules, its own part, and
    the settings of its file alone where it edits in place; People's names as the header says them."""
    from mandately.cli import company
    named_team(frame, monkeypatch)
    h, _ = sign_in(frame, "tok-bo")
    for sec, route in company.ROUTES.items():
        status, _, d = current(frame, route, headers=h)
        file = dict(company.SECTIONS)[sec]
        assert status == 200 and d["read"] is True and d["as_of"], route
        assert set(d) - {"read", "as_of", "reading", "settings", "files", "rules"} == set(company.DRAWS.get(sec, ())), sec
        assert list(d["files"]) == [file] and {r["file"] for r in d["rules"].values()} == {file}
        assert ("settings" in d) == (file in dict(company.IN_PLACE))
        assert {json.loads(k)[0] for k in d.get("settings", {})} <= {file}
    assert company.ROUTES["people"] == "/api/company" and set(d["fields"]) == {"connections.yml"}


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (400, "dark")])
def test_company_shows_the_names_with_each_id_as_its_title(frame, monkeypatch, browser, width, scheme):
    named_team(frame, monkeypatch)
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    try:
        page.goto(frame.url.rstrip("/") + address("area:company:people"))
        page.fill("#mand-token", "tok-bo")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] [data-people]")
        people = page.locator("[data-people]")
        named = lambda sel: people.locator(f"{sel} .who-n").evaluate_all(       # noqa: E731
            "els => els.map((e) => [e.textContent, e.getAttribute('title')])")
        assert named("[data-person]") == [["Ann", "ann@wexby.test"], ["Bo", "bo"]]
        assert named("[data-agent]") == [["Builder", NAMED_AGENT], [BARE_AGENT, BARE_AGENT]]   # a cut name's words whole
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        page.locator("[data-co-edit=people]").click()                       # Edit rules: the file in Files
        page.wait_for_selector("[data-main][data-shown='file:people.yml'] .studio h1")
    finally:
        page.close()



# --- People and Impact classes edited in place (STK-4064; UI21, UI30, UI35) ---------------------------------------------
# Every key of people.yml and classes.yml is a setting on its section (shell.js `setting`), a right is a switch on the
# People table, Add a person and Add a right make their lines through the setting's change (`settingTail`), and each
# change is the one line it makes, opened as a pull request. Today's People and Impact classes stay behind Edit rules.
def _edited_folder(tmp_path):
    from test_reads import PEOPLE as TEAM
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    (folder / "people.yml").write_text(TEAM)
    return folder


def test_every_key_of_people_and_classes_is_a_setting_on_company_or_files_only(tmp_path):
    """The registry (`page.Screen.fields`, /api/fields) holds every key of both files' schemas on its section, `format`
    alone Files only; the screen reads a setting for each key, each row of a table the file holds, and each right the
    team adds; the pickers offer the rules' own values."""
    from mandately.cli import admin, company
    from mandately.core import schema
    held = {(f["file"], f["key"]): f["place"] for f in admin.fields()["fields"] if f["screen"] == "company"}
    only = {(f["file"], f["key"]) for f in admin.fields()["files_only"]}
    for name, section in (("people.yml", "people"), ("classes.yml", "classes")):
        keys = set(schema.expanded(name)["properties"])
        assert {k for (n, k) in held if n == name} == keys - {"format"}, name
        assert (name, "format") in only
        assert {p for (n, _), p in held.items() if n == name} == {f"area:company:{section}"}
    folder = _edited_folder(tmp_path)
    text = (folder / "people.yml").read_text().replace("  ship: [bo@wexby.test]\n",
                                                      "  ship: [bo@wexby.test]\n  on_call: [bo@wexby.test]\n")
    (folder / "people.yml").write_text(text + "aliases: {ann-gh: ann@wexby.test}\n")
    d = company.data(policy.load(folder), folder)
    people = d["edits"]["people.yml"]
    assert ["roles", "on_call"] in people["keys"] and ["rights", "on_call"] in people["keys"]   # said or not yet
    assert ["aliases", "ann-gh"] in people["keys"] and ["owner"] in people["keys"]
    assert people["doc"]["roles"]["on_call"] == ["bo@wexby.test"] and people["doc"]["rights"] is None
    classes = d["edits"]["classes.yml"]["keys"]
    assert [["classes", k] for k in "ABCDE"] == [k for k in classes if k[0] == "classes"]
    assert ["levels", "D+C"] in classes and ["consent_fix", "role"] in classes and ["standing"] in classes
    assert {k[0] for k in classes} == set(schema.expanded("classes.yml")["properties"]) - {"format"}
    assert d["choices"]["start"] == ["alone", "owner", "release", "go", "ship", "on_call"]
    assert d["choices"]["merge"][:2] == ["alone", "review"] and d["choices"]["class"] == list("ABCDE")
    assert d["files"]["people.yml"]["hash"] == admin.digest((folder / "people.yml").read_text())


# Each field's change on a team folder: the lines it makes, and nothing else (yamledit keeps the rest).
ONE_LINE = [
    ("people.yml", ["owner"], ["ann@wexby.test", "bo@wexby.test"],
     ["-owner: [ann@wexby.test]", "+owner: [ann@wexby.test, bo@wexby.test]"]),
    ("people.yml", ["agents"], ["planner@wexby.test"],
     ["-agents: [planner@wexby.test, builder@wexby.test, reviewer@wexby.test]", "+agents: [planner@wexby.test]"]),
    ("people.yml", ["aliases", "ann-gh"], "ann@wexby.test", ["+aliases:", "+  ann-gh: ann@wexby.test"]),
    ("people.yml", ["session_hours"], 24, ["+session_hours: 24"]),
    ("people.yml", ["timezone"], "Europe/Amsterdam", ["+timezone: Europe/Amsterdam"]),
    ("people.yml", ["ask_to", "release"], "bo@wexby.test", ["+ask_to:", "+  release: bo@wexby.test"]),
    ("people.yml", ["waiting", "bo@wexby.test"], "WX-9", ["+waiting:", "+  bo@wexby.test: WX-9"]),
    ("people.yml", ["boxes", "bo@wexby.test"], {"issue": "WX-12", "start": "09:00", "stop": "18:00"},
     ["+boxes:", "+  bo@wexby.test: {issue: WX-12, start: '09:00', stop: '18:00'}"]),
    ("classes.yml", ["classes", "C"], {"name": "what users see", "start": "go", "merge": "go", "ship": "ship",
                                       "depth": "accept", "autogo_on_check": True, "consent": ["scope"]},
     ["-  C: {name: what users see, start: release, merge: go, ship: ship, depth: accept, autogo_on_check: true}",
      "+  C: {name: what users see, start: go, merge: go, ship: ship, depth: accept, autogo_on_check: true, "
      "consent: [scope]}"]),
    ("classes.yml", ["default"], "D", ["-default: C", "+default: D"]),
    ("classes.yml", ["labels", "sev-1"], "A", ["+  sev-1: A"]),
    ("classes.yml", ["text"], "impact ([A-E])", ["+text: 'impact ([A-E])'"]),
    ("classes.yml", ["standing"], [{"issue": "WX-12", "class": "E"}], ["+standing: [{issue: WX-12, class: E}]"]),
    ("classes.yml", ["released_with_parent"], True, ["+released_with_parent: true"]),
    ("classes.yml", ["consent_stands_for_go"], True, ["+consent_stands_for_go: true"]),
    ("classes.yml", ["levels", "D"], ["D", "E"], ["-  D: [D]", "+  D: [D, E]"]),
    ("classes.yml", ["review_rounds"], 3, ["+review_rounds: 3"]),
    ("classes.yml", ["consent_fix", "role"], "Reviewer",                     # the pack's own line, its comment kept
     ["-consent_fix: {role: Planner}     # a request filed without what it names (its project, playbook, class, consent "
      "lines)", "+consent_fix: {role: Reviewer}     # a request filed without what it names (its project, playbook, "
      "class, consent lines)"]),
    ("classes.yml", ["consent_enforce_since"], "2026-11-01", ["+consent_enforce_since: 2026-11-01"]),
    ("classes.yml", ["labels", "impact-e"], None, ["-  impact-e: E"]),
]


@pytest.mark.parametrize("name,key,value,lines", ONE_LINE, ids=[".".join(k) for _, k, _, _ in ONE_LINE])
def test_each_company_field_makes_its_one_line_in_its_file(tmp_path, name, key, value, lines):
    from mandately.cli import admin
    folder = _edited_folder(tmp_path)
    before = (folder / name).read_text()
    a = admin.Admin(folder.parent)
    w = a.where(name, json.dumps(key))
    got = a.setting({"file": name, "key": w["key"], "value": value, "hash": w["hash"]})
    assert (got["ok"], got["problem"], got["lines"]) == (True, None, lines)
    assert (folder / name).read_text() == before                              # nothing is written


def test_the_people_tables_change_is_its_lines(tmp_path):
    """A right given and one taken, a new person with an id of theirs, and a new right with what it lets a person do:
    the ops the People table sends, each its own line of people.yml."""
    from mandately.cli import admin
    folder = _edited_folder(tmp_path)
    a = admin.Admin(folder.parent)
    w = a.where("people.yml", "roles")
    got = a.setting({"file": "people.yml", "hash": w["hash"], "ops": [
        {"op": "set", "key": ["roles", "go"], "value": ["bo@wexby.test", "cara@wexby.test"]},
        {"op": "set", "key": ["roles", "ship"], "value": []},
        {"op": "put", "key": ["roles", "session"], "value": ["cara@wexby.test"]},
        {"op": "put", "key": ["aliases"], "value": {"cara-gh": "cara@wexby.test"}, "after": "agents"},
        {"op": "put", "key": ["rights"], "value": {"session": "may start a session of their own"}, "after": "roles"}]})
    assert got["ok"], got["problem"]
    assert got["lines"] == ["-  go: [bo@wexby.test]", "-  ship: [bo@wexby.test]", "+  go: [bo@wexby.test, cara@wexby.test]",
                            "+  ship: []", "+  session: [cara@wexby.test]", "+rights:",
                            "+  session: may start a session of their own", "+aliases:", "+  cara-gh: cara@wexby.test"]


def test_the_owners_session_is_one_line_of_its_right_as_todays_people_ticked_it(tmp_path):
    """The owner holds every right but `session`, which counts only where people.yml lists them: the owner's row has
    its switch (the lib:people parity row), and giving it is the one line of `roles.session`."""
    from mandately.cli import admin
    folder = _edited_folder(tmp_path)
    a = admin.Admin(folder.parent)
    owner = a.where("people.yml", "owner")["value"][0]
    w = a.where("people.yml", "roles")
    got = a.setting({"file": "people.yml", "hash": w["hash"], "ops": [{"op": "put", "key": ["roles", "session"], "value": [owner]}]})
    assert got["ok"], got["problem"]
    assert got["lines"] == [f"+  session: [{owner}]"]


def test_an_agents_account_a_right_lists_has_its_switches_as_todays_people_ticked_it(frame, browser, monkeypatch):
    """people.yml may list an agent's account under a right, and the engine counts it a holder (core/policy.py
    `holders`): today's People drew it as a row with its ticks, so Company draws that agent's switches, and taking it off
    is the one line of its right (the lib:people parity row). An agent no right lists keeps its empty cells."""
    from mandately.cli import admin
    from stack_page import sh
    people = frame.rules / "people.yml"
    people.write_text(people.read_text().replace("  release: [bo]", f"  release: [bo, {NAMED_AGENT}]"))
    sh(frame.rules.parent, "git", "commit", "--quiet", "-am", "The Builder's account holds release")
    sh(frame.rules.parent, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(frame.rules.parent, "git", "fetch", "--quiet", "origin")
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    try:
        page.goto(frame.url.rstrip("/") + address("area:company:people"))
        page.fill("#mand-token", "tok-bo")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] [data-people]")
        _unfold(page.locator("[data-main]"), "owner").locator("[data-setting-layers]").first.wait_for()   # people.yml read
        agent = page.locator(f"[data-people] [data-agent='{NAMED_AGENT}']")
        release = agent.locator(f"[data-right-of='{NAMED_AGENT} release']")
        assert release.get_attribute("aria-checked") == "true"
        assert agent.locator(f"[data-right-of='{NAMED_AGENT} go']").get_attribute("aria-checked") == "false"
        release.click()                                                   # taken off: the one line of release
        change = page.locator("[data-company-sec=people] [data-setting-change]").first
        change.locator(".diff").wait_for()
        assert change.locator(".diff").inner_text().split("\n") == [f"-  release: [bo, {NAMED_AGENT}]", "+  release: [bo]"]
    finally:
        page.close()


def test_company_refuses_a_class_with_no_start_an_agent_as_owner_and_a_file_moved_on_disk(tmp_path):
    from mandately.cli import admin
    folder = _edited_folder(tmp_path)
    a = admin.Admin(folder.parent)
    w = a.where("classes.yml", '["classes", "C"]')
    row = {k: v for k, v in w["value"].items() if k != "start"}
    got = a.setting({"file": "classes.yml", "key": w["key"], "value": row, "hash": w["hash"]})
    assert got["entry"]["ops"] == [{"op": "remove", "key": ["classes", "C", "start"]}]
    assert (got["ok"], got["problem"]) == (False, "classes.yml: classes.C: missing `start`")
    w = a.where("people.yml", "owner")
    got = a.setting({"file": "people.yml", "key": ["owner"], "value": ["builder@wexby.test"], "hash": w["hash"]})
    assert (got["ok"], got["problem"]) == (False, "people.yml: owner names `builder@wexby.test`, which `agents` lists as "
                                                  "an agent's account. The owner is a person: an agent's word never "
                                                  "counts as a person's")
    (folder / "people.yml").write_text((folder / "people.yml").read_text() + "# moved\n")
    with pytest.raises(admin.Refused, match="changed on disk since this page read it") as e:
        a.setting({"file": "people.yml", "key": ["owner"], "value": ["bo@wexby.test"], "hash": w["hash"]})
    assert e.value.status == 409
    assert admin.check_folder(folder) is None                       # the folder as it is passes: only the change is refused
    with pytest.raises(admin.Refused, match="names their keys"):
        a.where_all("people.yml", "owner")
    assert [x["at"] for x in a.where_all("people.yml", '[["owner"], ["roles", "go"]]')["where"]] == ["owner", "roles.go"]


@pytest.fixture
def company_stack(frame, multica):  # noqa: F811
    """The frame's rules served again as the stack's page, with a git connection that opens a pull request of one file
    (test_proposals' Forge): `srv.forge.opened` holds what it opened. Bo holds release and go, Cara no right."""
    import threading
    from pathlib import Path
    from mandately.cli import admin
    from mandately.core.ledger import SQLiteLedger
    from test_proposals import REPO, Forge
    from test_signin import ENV
    forge, lock = Forge(), threading.Lock()
    state = Path(frame.ledger).parent
    srv = admin.serve_team(frame.rules.parent, state / "ui-rules-company", "127.0.0.1:0",
                           {**ENV, "MULTICA_SERVER_URL": multica.url}, announce=lambda _: None,
                           ledger=lambda: SQLiteLedger(frame.ledger), state=state, git=lambda: (forge, REPO, lock))
    srv.forge, srv.rules, srv.ledger = forge, frame.rules, frame.ledger
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")])
def test_company_edits_people_and_classes_in_place(company_stack, browser, tmp_path, width, scheme):
    """People and rights and Impact classes as settings, framed at 400 and 1280 px, light and dark: a right's switch
    and its one line, Add a person, the pull request it opens, an owner who is an agent refused, a class's row with its
    pickers, a new id by its name, and a person with no right."""
    import os
    from pathlib import Path
    shots = Path(os.environ.get("MAND_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    srv = company_stack
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def shot(name, sel, till=None):
        # by the box it draws in, never the node: the screen's read redraws its sections, and a frame of a node that
        # left the page fails ("not visible"); `till` frames from `sel`'s top to its bottom
        assert page.evaluate("document.documentElement.scrollWidth") <= width, name
        page.locator(sel).first.wait_for()                              # measured in one run, on the node in the page
        box = page.evaluate("([s, t]) => { const r = document.querySelector(s).getBoundingClientRect(), "
                            "e = document.querySelector(t || s).getBoundingClientRect(); return { x: Math.min(r.x, e.x) + scrollX, "
                            "y: r.y + scrollY, width: Math.max(r.right, e.right) - Math.min(r.x, e.x), height: e.bottom - r.y }; }",
                            [sel, till])
        snap(page, shots / f"company-{name}-{width}-{scheme}.png", full_page=True, clip=box)

    def signed(token, view="area:company:people"):
        page.goto(srv.url.rstrip("/") + address(view))
        page.fill("#mand-token", token)
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] [data-people]")
        _unfold(page.locator("[data-main]"), "owner").locator("[data-setting-layers]").first.wait_for()
    try:
        signed("tok-bo")
        main = page.locator("[data-main]")
        people = main.locator("[data-company-sec=people]")
        shot("legend", "[data-co-layers]")                             # the empty company layer, said once (STK-4137)
        ship = people.locator("[data-right-of='bo ship']")
        assert ship.get_attribute("aria-checked") == "false" and ship.get_attribute("aria-label") == "Bo Lind holds ship"
        ship.click()                                                     # a right given: one line of roles
        change = people.locator("[data-setting-change]").first
        change.locator(".diff").wait_for()
        assert change.locator(".diff").inner_text().split("\n") == ["-  ship: []", "+  ship: [bo]"]
        assert change.locator("[data-setting-says]").inner_text() == "Bo Lind holds ship."
        assert people.locator("[data-right-of='bo ship']").get_attribute("aria-checked") == "true"
        shot("people-diff", "[data-company-sec=people]")
        change.locator("[data-setting-discard]").click()
        _until(lambda: people.locator("[data-right-of='bo ship']").get_attribute("aria-checked") == "false", "discarded")
        assert change.inner_text() == ""
        people.locator("[data-co-add='Add a person']").click()          # Add a person: their rights' lines
        adding = people.locator("[data-co-adding=person]")
        refused = lambda box, says: _until(lambda: box.locator("[data-co-refused]").count() == 1 and  # noqa: E731
                                           box.locator("[data-co-refused]").inner_text() == says, says)
        refused(adding, "Name the person as the board shows them.")     # a right chosen, no name: no change, the hint
        adding.get_by_label("Name on the board").fill("bo")             # someone listed already: refused, no change
        refused(adding, "bo is on the list already.")
        page.wait_for_timeout(600)                                      # past the setting's wait: nothing was asked
        assert change.inner_text() == ""
        adding.get_by_label("Name on the board").fill("cara@wexby.test")
        change.locator(".diff").wait_for()
        assert change.locator(".diff").inner_text().split("\n") == ["-  release: [bo]", "+  release: [bo, cara@wexby.test]"]
        assert change.locator("[data-setting-says]").inner_text() == "cara@wexby.test joins and holds release."
        adding.get_by_label("Also signs in as").fill("cara-gh")
        _until(lambda: "+  cara-gh: cara@wexby.test" in change.locator(".diff").inner_text(), "the id's line")
        shot("add-person", "[data-company-sec=people]")
        assert adding.locator("[data-co-refused]").count() == 0
        adding.get_by_role("button", name="Cancel").click()
        _until(lambda: change.inner_text() == "", "cancelled")
        people.locator("[data-co-add='Add a right']").click()          # Add a right: no name, then a name taken
        right = people.locator("[data-co-adding=right]")
        right.get_by_label("What it lets a person do").fill("may start a session of their own")
        refused(right, "Name the right.")
        right.get_by_label("The right's name").fill("release")
        refused(right, "There is a release right already.")
        page.wait_for_timeout(600)
        assert change.inner_text() == ""
        right.get_by_role("button", name="Cancel").click()
        people.locator("[data-right-of='bo ship']").click()
        change.locator(".diff").wait_for()
        change.locator("[data-setting-open]").click()
        change.get_by_role("button", name="Open the pull request").click()
        change.locator("[data-pr-opened]").wait_for()
        assert change.locator("[data-setting-opened]").inner_text() == "Opened wexby/rules#1. Bo Lind holds ship."
        opened = srv.forge.opened[0]
        assert opened["title"] == "Rules: people.yml roles.ship" and "  ship: [bo]\n" in opened["text"]
        assert "  release: [bo]\n" in opened["text"]                    # every other line as it was
        owner = people.locator("[data-setting='people.yml owner']")     # the check refuses an agent as the owner
        owner.get_by_label("Add to Owner").fill("builder@wexby.test")
        owner.get_by_role("button", name="Add", exact=True).click()
        owner.locator("[data-setting-problem]").wait_for()
        assert owner.locator("[data-setting-problem]").inner_text() == (
            "The check refuses it: people.yml: owner names `builder@wexby.test`, which `agents` lists as an agent's "
            "account. The owner is a person: an agent's word never counts as a person's".replace("`", ""))
        assert owner.locator("[data-setting-open]").is_disabled()
        shot("refused", "[data-setting='people.yml owner']")
        _unfold(main, "aliases")
        alias = people.locator("[data-setting-new='people.yml aliases']")   # a new id, by its name: put
        alias.get_by_label("Add an id: its name").fill("bo-gh")
        alias.get_by_role("button", name="Add an id").click()
        new = people.locator("[data-setting='people.yml aliases.bo-gh']")
        new.locator("[data-setting-layers]").wait_for()
        new.get_by_label("Who bo-gh is").fill("bo")
        new.locator(".diff").wait_for()
        assert new.locator(".diff").inner_text().split("\n") == ["+  bo-gh: bo"]
        classes = _section(page, "classes")             # Impact classes, its own page: a class's row, its pickers
        classes.locator("[data-co-class-edit=C]").click()
        row = classes.locator("[data-setting='classes.yml classes.C']")
        row.get_by_label("Who starts the work").select_option(label="go")
        row.locator(".diff").wait_for()
        assert row.locator("[data-setting-says]").inner_text() == "Who starts the work: go, was release."
        assert row.get_by_label("Who lets its change merge").locator("option").all_inner_texts() == [
            "Not set", "alone", "review", "owner", "release", "go", "ship"]   # the check refuses a class with none
        row.get_by_role("button", name="scope").click()                 # its consent lines as chips
        _until(lambda: "consent: [scope]" in row.locator(".diff").inner_text(), "the consent line")
        scope, keys = row.get_by_role("button", name="scope"), row.get_by_role("button", name="keys")
        fill = "e => getComputedStyle(e).backgroundColor"                # chosen: filled, unlike the nine others
        page.mouse.move(0, 0)                                            # read at rest, not under the pointer (hover)
        page.wait_for_timeout(400)                                       # past the colour's transition
        assert scope.get_attribute("aria-pressed") == "true" and keys.get_attribute("aria-pressed") == "false"
        assert scope.evaluate(fill) == page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--pine')"
                                                     ".trim() && (() => { const b = document.createElement('i'); "
                                                     "b.style.color = 'var(--pine)'; document.body.append(b); "
                                                     "const c = getComputedStyle(b).color; b.remove(); return c; })()")
        assert keys.evaluate(fill) != scope.evaluate(fill)
        assert row.locator("[data-setting-layers] [data-counts]").inner_text() == (   # a row in its fields' words
            "team · classes.yml · What it covers: what users see; Who starts the work: release; Who lets its change merge: "
            "go; Whose ship it waits for: ship; How much is read: accept; Automatic go only on its box check: on · "
            "this one counts")
        assert row.get_by_label("On sensitive paths it reads as").locator("option").first.inner_text() == \
            "Not set: the default pack's class of the same name's, else none"      # an empty picker says what empty means
        shot("class-diff", "[data-company-sec=classes] [data-co-class-open]")
        _unfold(main, "class-of")
        label = classes.locator("[data-setting='classes.yml labels.impact-e']")   # a label taken off: the empty choice
        label.get_by_label("The class the label impact-e sets").select_option(index=0)
        label.locator(".diff").wait_for()
        assert label.locator(".diff").inner_text() == "-  impact-e: E"
        _unfold(main, "switches")
        fresh = classes.locator("[data-setting='classes.yml released_with_parent']")
        assert fresh.locator("[data-setting-layers] [data-counts]").inner_text() == \
            "Mandately's own default · core/policy.py · load · this one counts"
        assert errors == []
        page.close()
        page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
        page.on("pageerror", lambda e: errors.append(str(e)))
        signed("tok-cara")                                              # no right: read only, naming who may
        main = page.locator("[data-main]")
        assert main.locator("[data-right-of]").count() == 3 and all(
            b.is_disabled() for b in main.locator("[data-right-of], [data-co-remove], [data-co-add]").all())
        owner = main.locator("[data-setting='people.yml owner']")       # each field off, and the screen says why once
        assert owner.get_by_label("Add to Owner").is_disabled() and main.locator("[data-setting] [data-setting-off]").count() == 0
        assert main.locator("[data-may-who]").count() == 0
        assert main.locator("[data-read-only]").all_inner_texts() == ["You hold no right in people.yml, so this page is read-only for you."]
        _unfold(main, "aliases")
        assert main.locator("[data-setting-new] input").first.is_disabled()
        shot("read-only", "[data-main] [data-read-only]", "[data-company-sec=people]")   # the screen's one line, then People
        assert errors == []
    finally:
        page.close()


# --- the owner's paths and keys, prices and budgets, zones and words edited in place (STK-4065) --------------------------
# Each value the one setting pattern (shell.js `setting`), its change the one line and a pull request; a table's row
# opens its setting with Change, and Add a model, a budget, a zone or a word is the same setting on a new key. Framed at
# 400 and 1280 px, light and dark, for the owner's look: each section's edit, a refusal the check names, read-only.
EDITED_AT = [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")]


@pytest.mark.parametrize("width,scheme", EDITED_AT)
def test_company_edits_each_value_in_place_and_says_what_the_check_refuses(frame, browser, tmp_path, width, scheme):
    import os
    from pathlib import Path
    shots = Path(os.environ.get("MAND_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []

    def opened(token):
        pg = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(frame.url.rstrip("/") + address("area:company:paths"))
        pg.fill("#mand-token", token)
        pg.click("button[type=submit]")
        pg.wait_for_selector("[data-main][data-shown] [data-company-sec=paths] [data-setting-layers]")
        return pg

    def shot(pg, sec, name):
        # once People's and Impact classes' own reads are in: each redraws the screen, and moves the section framed
        _until(lambda: pg.locator("[data-co-reading]").count() == 0, "the sections' reads")
        assert pg.evaluate("document.documentElement.scrollWidth") <= width, name
        if width > 400:                                       # at 1280 px each table fits its box, Change included
            assert pg.locator(f"[data-company-sec={sec}] .table").evaluate_all(
                "els => els.filter((e) => e.scrollWidth > e.clientWidth).length") == 0, name
        pg.locator(f"[data-company-sec={sec}]").screenshot(path=str(shots / f"company-{name}-{width}-{scheme}.png"))

    def changed(st):
        st.locator("[data-setting-change] .diff, [data-setting-problem]").first.wait_for()
        return st.locator("[data-setting-change] .diff span").all_inner_texts()

    p = opened("tok-bo")
    try:
        main = p.locator("[data-main]")
        # the owner's paths: a path held in one repository, as its repository and its path (STK-3004)
        go = main.locator("[data-setting='sensitive.yml go_paths']")
        assert go.locator("[data-setting-layers] [data-counts]").inner_text() == \
            "team · sensitive.yml · .mandately/*, .github/workflows/*, infra/*, skills/*, .claude/skills/* · this one counts"
        go.locator("[data-setting-add]").click()
        item = go.locator("[data-setting-item]").last
        item.get_by_label("Repository, path 6").fill("api")
        item.get_by_label("Path, path 6").fill("alembic/*")
        assert changed(go) == ["+  - 'api:alembic/*'"]                          # the one line it adds
        first = go.locator("[data-setting-item='0']")                           # a path alone holds every repository
        assert first.get_by_label("Repository, path 1").input_value() == ""
        assert first.get_by_label("Repository, path 1").get_attribute("placeholder") == "Every repository"
        shot(p, "paths", "paths")
        # a model's prices: Change opens its row, each column a field, the day it was read a date
        prices = _section(p, "prices")                                  # Prices and budgets, its own page
        prices.locator("[data-co-change='models.claude-opus-5-5']").click()
        model = prices.locator("[data-co-open='models.claude-opus-5-5'] [data-setting]")
        model.locator("[data-setting-layers]").wait_for()
        assert model.get_by_label("Read on").get_attribute("type") == "date"
        model.get_by_label("Input").fill("6")
        lines = changed(model)
        assert [x[0] for x in lines] == ["-", "+"] and "input: 6" in lines[1]
        assert model.locator("[data-setting-says]").inner_text() == "Input: 6, was 4."
        assert model.locator("[data-setting-missing]").inner_text() == \
            "Your folder has no prices.yml: this writes the default pack's with your change."
        shot(p, "prices", "model")
        # a budget whose ask share is above its month cap: refused by the check, in its words, and nothing opens
        _unfold(main, "caps")                                               # Budgets, folded at rest
        prices.locator("[data-co-add='Add a budget']").click()
        prices.get_by_label("The new budget's name").fill("agents")
        prices.locator("[data-co-new=caps] [data-co-new-name]").click()
        cap = prices.locator("[data-co-new=caps] [data-setting]")
        for name in ("Ask on the pace", "Counts the runs"):        # unset: Mandately's own default, drawn on
            assert cap.get_by_role("switch", name=name).get_attribute("aria-checked") == "true", name
        assert cap.locator("[data-own-default]").all_inner_texts() == [
            "Mandately's own default · core/policy.py · WARN_SHARE", *["Mandately's own default · core/policy.py · _caps"] * 5]
        assert cap.get_by_label("Ask at this share").get_attribute("placeholder") == "0.7"
        cap.get_by_label("Per month").fill("120")
        assert changed(cap) == ["+caps:", "+  agents: {month: 120}"]          # the untouched columns write nothing
        cap.get_by_role("switch", name="Counts the runs").click()
        _until(lambda: cap.locator("[data-setting-says]").count() == 1 and "runs" in cap.locator(
            "[data-setting-change] .diff").inner_text(), "runs: false")
        assert cap.locator("[data-setting-change] .diff span").all_inner_texts() == [
            "+caps:", "+  agents: {month: 120, runs: false}"]
        assert cap.locator("[data-setting-says]").inner_text() == \
            "Budget agents is added: per month 120, counts the runs off."
        cap.get_by_role("switch", name="Counts the runs").click()           # back on: written as said
        cap.get_by_label("Ask at this share").fill("2")
        cap.locator("[data-setting-problem]").wait_for()
        assert cap.locator("[data-setting-problem]").inner_text() == ("The check refuses it: prices.yml: caps.agents.warn "
                                                                      "is the share of the month's cap at which you are "
                                                                      "asked, such as 0.7")
        assert cap.locator("[data-setting-open]").is_disabled()
        shot(p, "prices", "budget-refused")
        # a zone from nothing: with no match it is refused; a Docker label makes it one
        zones = _section(p, "zones")
        zones.locator("[data-co-add='Add a zone']").click()
        zones.get_by_label("The new zone's name").fill("agents")
        zones.locator("[data-co-new=zones] [data-co-new-name]").click()
        zone = zones.locator("[data-co-new=zones] [data-setting]")
        zone.get_by_role("switch", name="May push").click()
        zone.locator("[data-setting-problem]").wait_for()
        assert zone.locator("[data-setting-problem]").inner_text() == \
            "The check refuses it: zones.yml: zones.agents.match is one of {label: key=value} or {name: <glob>}"
        shot(p, "zones", "zone-refused")
        zone.get_by_label("Docker label").fill("mandately.zone=agents")
        _until(lambda: zone.locator("[data-setting-problem]").count() == 0
               and zone.locator("[data-setting-says]").count() == 1, "the zone's line")
        assert zone.locator("[data-setting-change] .diff span").all_inner_texts() == [
            "+zones:", "+  agents: {match: {label: mandately.zone=agents}, push: true}"]
        assert zone.locator("[data-setting-says]").inner_text() == \
            "Zone agents is added: which containers label mandately.zone=agents, may push on."
        shot(p, "zones", "zone")
        # a word: one of Mandately's own is refused; your own is the line it adds, with who may say it
        words = _section(p, "words")
        words.locator("[data-co-add='Add a word']").click()
        words.get_by_label("The new word's name").fill("release")
        words.locator("[data-co-new=words] [data-co-new-name]").click()
        word = words.locator("[data-co-new=words] [data-setting]")
        word.get_by_label("Command").select_option(label="go")
        word.locator("[data-setting-problem]").wait_for()
        assert word.locator("[data-setting-problem]").inner_text() == \
            "The check refuses it: lifecycle.yml: words.release: release is already one of Mandately's words"
        assert word.locator("[data-setting-problem] code").inner_text() == "release"         # the word as code
        shot(p, "words", "word-refused")
        words.get_by_label("The new word's name").fill("expedite")
        words.locator("[data-co-new=words] [data-co-new-name]").click()
        word = words.locator("[data-co-new=words] [data-setting='lifecycle.yml words.expedite']")
        word.get_by_label("Command").select_option(label="release")
        assert changed(word) == ["+words:", "+  expedite: release"]
        assert word.locator("[data-setting-says]").inner_text() == \
            "Your word expedite stands for release. Said by ann@wexby.test or Bo Lind, who may say release."
        shot(p, "words", "word")
        p.goto(frame.url.rstrip("/") + address("area:company:paths"))   # back on the screen: its Edit rules
        p.locator("[data-co-edit=paths]").click()             # the Files form of sensitive.yml
        p.wait_for_selector("[data-main][data-shown='file:sensitive.yml'] .studio h1")
        p.locator("[data-main]").screenshot(path=str(shots / f"company-file-sensitive-{width}-{scheme}.png"))
        assert [e for e in errors if "status of 401" not in e] == []
    finally:
        p.close()
    p = opened("tok-cara")                                  # no right in people.yml: every field and add switched off
    try:
        main = p.locator("[data-main]")
        assert main.locator("[data-read-only]").all_inner_texts() == [
            "You hold no right in people.yml, so this page is read-only for you."]
        assert main.locator("[data-setting='sensitive.yml go_paths'] [data-setting-off]").count() == 0   # said once, above
        shot(p, "paths", "read-only")
        for sec in ("paths", "prices", "zones", "words"):                 # each page, every fold of it open
            section = _section(p, sec)
            for group in section.locator("[data-co-group]").evaluate_all("els => els.map((e) => e.dataset.coGroup)"):
                _unfold(main, group)
            assert section.locator("[data-setting] input, [data-setting] select, [data-setting] button.sw").evaluate_all(
                "els => els.filter((e) => !e.disabled).length") == 0, sec
            assert section.locator("[data-co-change], [data-co-add]").evaluate_all(
                "els => els.filter((e) => !e.disabled).length") == 0, sec
        assert [e for e in errors if "status of 401" not in e] == []
    finally:
        p.close()


def _schema_keys(name: str) -> set[tuple[str, ...]]:
    """Every key a file's schema names, down to a table (`x-map`) or a value: what the loaders read (core.schema)."""
    from mandately.core import schema
    out: set[tuple[str, ...]] = set()

    def walk(node: dict, at: tuple[str, ...]) -> None:
        for key, sub in (node.get("properties") or {}).items():
            sub = schema.at_path(name, [*at, key]) or sub
            if sub.get("type") == "object" and sub.get("properties") and not sub.get("x-map"):
                walk(sub, (*at, key))
            else:
                out.add((*at, key))
    walk(schema.expanded(name) or {}, ())
    return out


def test_every_key_of_the_four_files_is_a_field_here_or_named_files_only():
    """sensitive.yml, prices.yml and zones.yml whole, and lifecycle.yml's `words`: each key a setting Company holds
    (`page.Field`, served at /api/fields) and draws as a field (cli/admin.py `control`: a table's row as its columns),
    and the one key left to Files is each file's `format` (cli/admin.py `FILES_ONLY`); lifecycle.yml's other keys are
    other screens', with their own Files-only keys (Flows > Issues, STK-4066)."""
    from mandately.cli import admin, company
    from mandately.core import schema
    held = {(f.file, f.key): f for f in company.SCREEN.fields}
    for name, section in company.IN_PLACE:
        keys = _schema_keys(name) if name != "lifecycle.yml" else {("words",)}
        files_only = {k for (n, k) in admin.FILES_ONLY if n == name
                      and (name != "lifecycle.yml" or k.split(".")[0] == "words")}   # its other blocks: other screens'
        assert files_only <= {"format"}, name
        missing = {k for k in keys if (name, k) not in held and k != ("format",)}
        assert not missing, f"{name}: no field for {missing}"
        for key in keys - {("format",)}:
            f = held[(name, key)]
            assert f.place == f"area:company:{section}", (name, key)
            node = schema.at_path(name, list(key))
            path = [*key, "x"] if node.get("x-map") else list(key)       # a table: its row's columns
            drawn = admin.control(name, path, schema.at_path(name, path))
            assert drawn is not None, f"{name} {'.'.join(key)} draws no field"
    assert ("lifecycle.yml", ("request",)) not in held                   # lifecycle.yml's other keys: other screens'


# What the Library's editors changed (`lib:models`, `lib:zones`), each a change made here the same way: (the editor, what
# it changed, the file, the key, the value). The editors are gone; STK-3668's parity table names each row's home.
TODAYS = [
    ("lib:models", "a model's input price", "prices.yml", ["models", "claude-opus-5-5"], {"input": 6}),
    ("lib:models", "a model's output price", "prices.yml", ["models", "claude-opus-5-5"], {"output": 21}),
    ("lib:models", "a model's cache read price", "prices.yml", ["models", "claude-opus-5-5"], {"cache_read": 0.3}),
    ("lib:models", "a model's cache write price", "prices.yml", ["models", "claude-opus-5-5"], {"cache_write": 6}),
    ("lib:models", "where its price was read", "prices.yml", ["models", "claude-opus-5-5"], {"source": "https://x.test"}),
    ("lib:models", "the day it was read", "prices.yml", ["models", "claude-opus-5-5"], {"as_of": "2026-11-24"}),
    ("lib:models", "remove a model", "prices.yml", ["models", "claude-opus-5"], None),
    ("lib:models", "add a model", "prices.yml", ["models", "claude-new"],
     {"input": 1, "output": 2, "cache_read": 0.1, "cache_write": 1, "source": "https://x.test", "as_of": "2026-11-24"}),
    ("lib:models", "the currency", "prices.yml", ["currency"], "EUR"),
    ("lib:zones", "a zone's Docker label", "zones.yml", ["zones", "builders"], {"match": {"label": "mandately.zone=b"}}),
    ("lib:zones", "the credentials it may hold", "zones.yml", ["zones", "builders"], {"keys": ["GITHUB_TOKEN", "X_KEY"]}),
    ("lib:zones", "the places it may write", "zones.yml", ["zones", "builders"], {"writes": ["/work", "/tmp"]}),
    ("lib:zones", "whether it may push", "zones.yml", ["zones", "builders"], {"push": False}),
    ("lib:zones", "remove a zone", "zones.yml", ["zones", "builders"], None),
    ("lib:zones", "a new zone, its name and its label", "zones.yml", ["zones", "build"],
     {"match": {"label": "mandately.zone=build"}, "push": False}),
]
ZONES_YML = ("zones:\n  builders: {match: {label: mandately.zone=builders}, keys: [GITHUB_TOKEN], writes: [/work], push: true}\n"
             "  readers: {match: {name: 'reader*'}}\n")     # a zones.yml with no zone loads in neither: Files deletes it


@pytest.mark.parametrize("editor,what,file,key,value", TODAYS, ids=[f"{e}: {w}" for e, w, *_ in TODAYS])
def test_nothing_lib_models_or_lib_zones_could_change_is_missing(tmp_path, editor, what, file, key, value):
    """Each change today's editor made is a setting here: the one line it changes, and the check passes."""
    from mandately.cli import admin
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    (folder / "zones.yml").write_text(ZONES_YML)
    a = admin.Admin(tmp_path)
    w = a.where(file, json.dumps(key))
    assert w["control"] is not None, what
    if isinstance(value, dict) and isinstance(w["value"], dict):
        value = {**w["value"], **value}
    r = a.setting({"file": file, "key": w["key"], "value": value, "hash": w["hash"]})
    assert r["changed"] and r["ok"], (what, r["problem"])
    assert 1 <= len([x for x in r["lines"] if x[0] == "+"]) <= 2 or value is None, (what, r["lines"])


def test_each_fields_one_line_and_the_refusals_the_check_names(tmp_path):
    """Each kind of field the four files hold, its line in the file as it is, and the three refusals: a cap's ask share
    above its month's cap, a zone with no match, a word that is one of Mandately's own."""
    from mandately.cli import admin
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    a = admin.Admin(tmp_path)

    def change(file, key, value):
        w = a.where(file, json.dumps(key))
        return a.setting({"file": file, "key": w["key"], "value": value, "hash": w["hash"]})
    go = a.where("sensitive.yml", '["go_paths"]')
    assert go["control"]["kind"] == "paths" and go["control"]["repos"] == []
    assert change("sensitive.yml", ["go_paths"], [*go["value"], "api:alembic/*"])["lines"] == ["+  - 'api:alembic/*'"]
    assert change("sensitive.yml", ["max_blob_mb"], 50)["lines"] == ["+max_blob_mb: 50"]
    assert change("sensitive.yml", ["known_red"], [{"repo": "api", "check": "lint", "issue": "WX-12"}])["lines"] == [
        "+known_red: [{repo: api, check: lint, issue: WX-12}]"]
    steward = change("sensitive.yml", ["steward", "agent"], "steward@wexby.test")
    assert steward["lines"] == ["+steward:", "+  agent: steward@wexby.test"]
    assert steward["ok"] is False and "steward" in steward["problem"]         # a Steward names the paths it decides
    assert change("lifecycle.yml", ["words", "expedite"], "release")["lines"] == ["+words:", "+  expedite: release"]
    assert change("prices.yml", ["caps", "agents"], {"month": 120, "task": 4})["lines"] == [
        "+caps:", "+  agents: {month: 120, task: 4}"]
    seat = change("prices.yml", ["subscriptions", "claude-ann"], {"list": 100, "billed": 100, "since": "2026-11-01",
                                                                   "provider": "Anthropic", "plan": "Max 5x",
                                                                   "source": "https://x.test", "as_of": "2026-11-24"})
    assert seat["ok"], seat["problem"]
    cap = change("prices.yml", ["caps", "agents"], {"month": 120, "warn": 2})
    assert (cap["ok"], cap["problem"]) == (False, "prices.yml: caps.agents.warn is the share of the month's cap at "
                                                  "which you are asked, such as 0.7")
    zone = change("zones.yml", ["zones", "agents"], {"keys": ["GITHUB_TOKEN"], "push": False})
    assert (zone["ok"], zone["problem"]) == (False, "zones.yml: zones.agents.match is one of {label: key=value} or "
                                                    "{name: <glob>}")
    assert zone["missing"] == "Your folder has no zones.yml: this adds it with your change."
    word = change("lifecycle.yml", ["words", "release"], "go")
    assert (word["ok"], word["problem"]) == (False, "lifecycle.yml: words.release: `release` is already one of "
                                                    "Mandately's words")
    assert not (folder / "zones.yml").exists() and "\nwords:" not in (folder / "lifecycle.yml").read_text()


def test_a_rows_unset_column_is_mandatelys_own_default_as_the_loader_reads_it(tmp_path):
    """core/origins.py `COLUMN_DEFAULTS`: each value a row's unset column draws is the one the loader gives it (a
    budget's warn share, pace, runs, asks, stops_work and counts; a zone's push), from the file and the name it says."""
    from mandately.cli import admin, page
    from mandately.core import schema
    from mandately.runner import zones
    from test_own_default import _defines
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    (folder / "prices.yml").write_text((policy.DEFAULT_PACK / "prices.yml").read_text() + "caps:\n  agents: {month: 10}\n")
    (folder / "zones.yml").write_text("zones:\n  agents: {match: {label: a=b}}\n")
    read = {"prices.yml": policy.load(folder).caps["agents"], "zones.yml": vars(zones.load(folder)[0])}
    for (name, at), (where, value, says) in page.COLUMN_DEFAULTS.items():
        if name not in read:                                   # ship.yml's: test_shiprules.py holds them
            continue
        file, constant = where.split(" ", 1)
        assert _defines(file, constant), where
        col = at.rsplit(".", 1)[1]
        drawn = admin.control(name, at.split(".")[:-1], schema.at_path(name, at.split(".")[:-1]))
        assert next(c for c in drawn["columns"] if c["key"] == col)["default"] == page.column_default(name, at)
        if value is not None:
            assert read[name][col] == value, at
        else:
            assert says, at


# --- Guides (guides.yml, STK-5766): each guide listed, changed, added and taken off as Settings > Files would -----------
def test_guides_reads_each_guide_and_each_change_writes_its_file_as_files_would(repo):
    """Company > Guides reads the team's guides.yml, else the default pack's, each guide with its starter files by path;
    each change is the setting's one change (cli/admin.py `Admin.setting`): a guide's title its one line, Remove the
    guide's lines, and Add a guide the list's next row with one starter file, a line of its own after the last guide,
    in the shape a pack's list takes (cli/init.py `load_guides`, given the folder as a pack: `mand init` reads only its
    pack's list, never the team's file yet). A new guide with no name is refused by the check."""
    import yaml
    from mandately.cli import admin, company, init
    root, folder = repo, repo / ".mandately"
    pack = yaml.safe_load((policy.DEFAULT_PACK / "guides.yml").read_text())["guides"]
    d = company.data(policy.load(folder), folder)["guides"]
    assert [(g["name"], g["title"], g["starter"]) for g in d["guides"]] == [
        (g["name"], g["title"], list(g["starter"])) for g in pack]
    assert d["guides"][1]["rule"] == {"file": "guides.yml", "key": "guides.1"}
    assert [x["counts"] for x in d["from"]["layers"]] == [True] and d["from"]["layers"][0]["layer"] == "default pack"
    a = admin.Admin(root)
    w = a.where("guides.yml", ["guides", "1"])
    assert w["control"]["kind"] == "row" and [c["key"] for c in w["control"]["columns"]] == ["name", "title", "description"]
    retitled = a.setting({"file": "guides.yml", "key": w["key"], "value": {**w["value"], "title": "voice guide"},
                          "hash": w["hash"]})
    assert retitled["entry"]["ops"] == [{"op": "set", "key": ["guides", "1", "title"], "value": "voice guide"}]
    assert retitled["lines"] == [f"-    title: {pack[1]['title']}", "+    title: voice guide"] and retitled["ok"]
    assert retitled["missing"] == "Your folder has no guides.yml: this writes the default pack's with your change."
    gone = a.setting({"file": "guides.yml", "key": w["key"], "value": None, "hash": w["hash"]})
    assert gone["entry"]["ops"] == [{"op": "remove", "key": ["guides", "1"]}] and gone["ok"]
    assert gone["lines"][0] == f"-  - name: {pack[1]['name']}" and {x[0] for x in gone["lines"]} == {"-"}
    new = {"name": "release-notes", "title": "release notes guide", "description": "Load before you write release notes.",
           "starter": {"guides/release-notes.md": "_Fill in: what this guide says._"}}
    at = ["guides", str(len(pack))]
    assert a.where("guides.yml", at)["value"] is None
    added = a.setting({"file": "guides.yml", "ops": [{"op": "put", "key": at, "value": new}], "hash": w["hash"]})
    assert added["ok"] and [x[0] for x in added["lines"]] == ["+"] and "name: release-notes" in added["lines"][0]
    (folder / "guides.yml").write_text(admin.edited("guides.yml", (policy.DEFAULT_PACK / "guides.yml").read_text(),
                                                    added["entry"]["ops"]))
    offered = init.load_guides(folder)
    assert [g.name for g in offered] == [*(g["name"] for g in pack), "release-notes"]
    assert offered[-1].starter == new["starter"]
    unnamed = a.setting({"file": "guides.yml", "hash": admin.digest((folder / "guides.yml").read_text()),
                         "ops": [{"op": "put", "key": ["guides", str(len(pack) + 1)], "value": {**new, "name": ""}}]})
    assert unnamed["ok"] is False and "name" in unnamed["problem"], unnamed["problem"]
