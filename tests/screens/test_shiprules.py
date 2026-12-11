"""Flows > Ships (ui/src/screens/shiprules/, cli/shiprules.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import json
import shutil

import pytest

from mandately.cli import admin, shiprules
from mandately.core import policy
from mandately.core import schema as core_schema
from stack_page import (HISTORY_CONTROL, SCHEMES, WIDTHS, _Frames, _listed, _shots,  # noqa: F401 - fixtures
                        _slug, _until, made_weeks, on_laptop, scenario, scenario_files)
from test_signin import multica  # noqa: F401 - fixtures

PLACES = {"area:flows-ships": ("Flows", "Ships", 40)}
FRAMED = {"area:flows-ships": ("Flows (each)", _listed("Flows (each)"))}
FRAMED_AT = {"area:flows-ships": 120}


# Every scenario the inventory lists for "Flows (each)" but Signed out, which frames the sign-in.
FLOWS_SEEN = [s for s in _listed("Flows (each)") if s != "Signed out"]



# --- Flows > Ships (STK-3724, the canvas's AppFlowsShips; UI4, UI30) --------------------------------------------------
# The ship path read-only, in each scenario the inventory lists for "Flows (each)", over a team with its own ship.yml
# (three planes: one on the owner's go, one on Bo's ship, one with no word of its own), two deploy workflows and the
# train tables: the path and the planes drawn from the rules, every value with where it comes from, every row its rule.
FLOWS_SHIP_YML = """planes:
  migrations:
    paths: ["api/migrations/*.py"]
    deploy: deploy-api.yml
    needs: owner
    word: go
    rollback: never
    note: "Check the backup before the go."
  web: {paths: ["web/*"], deploy: deploy-web.yml, needs: ship}
  docs: {paths: ["docs/*"]}
preflight:
  in_flight: wait
  wait_min: 60
  runs:
    - {name: migrations-check, run: 'bash scripts/migrations.sh', limit_s: 600, wait_min: 30, deploy: deploy-api.yml}
deploy:
  within_min: 20
  recommend: rollforward
  owed: {every_min: 60, tries: 3, within_min: 120}
smoke:
  - {url: 'https://api.wexby.test/health', status: 200, deploy: deploy-api.yml}
candidate:
  - {deploy: deploy-web.yml, wait_min: 90}
train:
  kinds: {deploy-web.yml: web, deploy-api.yml: api}
"""
FLOWS_SHIP_TRAINS = """train_file:
  - {when: [board_files, has_work], then: Operations, why: "trains are filed in Operations"}
  - {when: [], then: control, why: "no board to file on"}
train_reuse:
  - {when: [same_departure], then: reuse, why: "its own departure's"}
  - {when: [], then: supersede, why: "another commit"}
train_ask:
  - {when: [], then: ask, why: "a train asks"}
train_close:
  - {when: [shipped], then: close, why: "shipped"}
  - {when: [], then: open, why: "the rest"}
"""
FLOWS_SHIP_FILES = {
    "connections.yml": (f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n  writes: true\n"
                        "git:\n  kind: github\n  repos: [wexby/api, wexby/web]\n  environments: [production]\n"
                        "  deploy_workflows:\n    wexby/api: [{workflow: deploy-api.yml, environment: production}]\n"
                        "    wexby/web: deploy-web.yml\n"),
    "ship.yml": FLOWS_SHIP_YML,
    "selection.yml": (policy.DEFAULT_PACK / "selection.yml").read_text() + FLOWS_SHIP_TRAINS}


def _stage(frames, tab: str) -> None:
    """Flows > Ships on one stage's tab, opened by its address (`?tab=`; Departure is the plain address), its read in."""
    p = frames.page
    at, _, own = p.url.partition("#")                                    # mand admin's token stays in the fragment
    p.goto(at.split("?")[0] + ("" if tab == "departure" else f"?tab={tab}") + (f"#{own}" if own else ""))
    p.locator(f"[data-main] [data-panel={tab}]").wait_for()
    p.locator("[data-skeleton]").first.wait_for(state="detached")              # the menu's reads too, not the page's alone
    p.locator("#side [data-view]").first.wait_for(state="attached")
    if tab in ("before", "deploy"):                                      # the tabs with settings at rest: their answers in
        p.locator(f"[data-main] [data-panel={tab}] [data-setting-layers]").first.wait_for()
    frames._quiet()


STAGES = ["departure", "word", "before", "deploy", "after"]


@pytest.mark.parametrize("scenario_files", [FLOWS_SHIP_FILES])
@pytest.mark.parametrize("scenario", FLOWS_SEEN, indirect=True, ids=[_slug(s) for s in FLOWS_SEEN])
def test_flows_ships_draws_the_path_and_planes_from_the_rules_and_edits_nothing(scenario, browser, tmp_path):
    """The arrows, read-only, and the line of where their values come from on every tab; under them one tab per stage,
    each opened by its address, with its own sections: the departure; whose ship and the planes; the preflight; the
    deploy, where deploys run, what is owed, the trains now and Advanced; the live checks."""
    frames = _Frames(scenario, browser, 1280, "light", [tmp_path])
    p = frames.page
    on_laptop(scenario, p)                  # the one line a laptop changes (UI35)
    try:
        frames.show("area:flows-ships")
        assert frames.check("area:flows-ships") == []
        main = p.locator("[data-main]")
        tabs = p.get_by_role("tablist", name="The ship path's stages")
        assert tabs.get_by_role("tab").all_inner_texts() == ["Departure", "A word", "Before", "Deploy", "After"]
        assert main.locator("[role=tabpanel]").evaluate_all("els => els.map((e) => e.dataset.panel)") == ["departure"]
        rules, froms = set(), set()

        def seen() -> None:                                 # what every tab draws above its panel, and what it names
            path = p.get_by_role("list", name="The ship path")                # nobody picks a step: a list of them
            assert path.locator(".pstep-n").all_inner_texts() == ["Merged", "Departure", "ship", "Preflight", "Deploy",
                                                                  "Live check"]
            assert path.locator(".pstep-s").all_inner_texts() == ["on main", "18:30", "a person's word", "migrations-check",
                                                                  "deploy-api.yml, deploy-web.yml", "/health 200"]
            assert path.locator(".pstep-e").count() == 2                  # what waits and what rides, on the stack
            assert path.locator("[aria-current]").count() == 0             # grey: no stage is lit
            assert main.locator("[data-path-from] [data-from]").all_inner_texts() == [
                "team · schedule.yml · jobs.departure.at", "team · ship.yml · preflight.runs",
                "team · connections.yml · git.deploy_workflows", "team · ship.yml · smoke"]
            assert main.locator("[data-no-ship]").count() == 0
            assert main.locator("[data-setting-company]").count() == 1      # the empty company layer: said once on the
            assert main.locator("[data-setting-layers] [data-layer-of=company]").count() == 0   # screen, on no field
            assert main.locator("[data-not-built]").count() == 0
            rules.update(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
            froms.update(main.locator("[data-from]").all_inner_texts())
            if scenario.name == "No right":                                     # every change off, saying who may
                assert main.locator(".fsh-ch, [data-fsh-add]").evaluate_all("els => els.every((e) => e.disabled)")

        # Departure: the daily departure, a job of schedule.yml, changed on Flows · Loops
        _stage(frames, "departure")
        seen()
        assert main.locator("[data-departure]").inner_text() == "18:30, every day"
        assert main.locator("[data-go-loops]").count() == 1
        assert main.locator("[data-fsh-row]").count() == 0
        # A word: whose ship each class waits for, and the planes, each row from ship.yml, whose word as people's circles
        _stage(frames, "word")
        seen()
        assert main.locator("[data-ship-by] .fp-who").count() == 5 and main.locator("[data-go-company]").count() == 1
        planes = main.locator("[data-planes] [data-plane]")
        assert planes.evaluate_all("rows => rows.map((r) => r.dataset.plane)") == ["migrations", "web", "docs"]
        mig, web, docs = (main.locator(f"[data-plane={n}]") for n in ("migrations", "web", "docs"))
        assert mig.locator("[data-whose] .hint").inner_text() == f"Ann Smith, with go"
        assert mig.locator("[data-whose] [data-is=person]").count() == 1
        assert "bo" in web.locator("[data-whose] .hint").inner_text().lower()    # Bo holds ship (the owner holds all)
        assert web.locator("[data-whose] [data-is=person]").count() >= 1
        assert docs.locator("[data-whose] .hint").inner_text() == "Its class's ship; D and E ship alone"
        assert mig.locator("[data-deploy] span").first.inner_text() == "deploy-api.yml, env=production"
        assert docs.locator("[data-deploy] span").first.inner_text() == "every deploy of its repository"
        assert mig.locator("[data-live]").inner_text() == "/health 200" and web.locator("[data-live]").inner_text() == "-"
        # Before: the preflight's settings in place, and its runs
        _stage(frames, "before")
        seen()
        around = main.locator("[data-fsh-settings=around]")
        assert around.locator("[data-setting]").evaluate_all("els => els.map((e) => e.dataset.setting)") == [
            "ship.yml preflight.checks", "ship.yml preflight.in_flight", "ship.yml preflight.wait_min"]
        checks = around.locator("[data-setting='ship.yml preflight.checks'] [data-setting-layers]").inner_text()
        assert "Mandately's own default · core/policy.py · _ship preflight.checks · this one counts" in checks
        assert main.locator("[data-fsh-row]").evaluate_all("els => els.map((e) => e.dataset.fshRow)") == ["preflight.runs.0"]
        # Deploy: how long a deploy has, where deploys run (Settings · Integrations), what is owed, the trains now
        _stage(frames, "deploy")
        seen()
        assert around.locator("[data-setting]").evaluate_all("els => els.map((e) => e.dataset.setting)") == [
            "ship.yml deploy.within_min", "ship.yml deploy.recommend"]
        within = around.locator("[data-setting='ship.yml deploy.within_min']")
        assert within.locator("input").input_value() == "20"
        assert "team · ship.yml · 20 · this one counts" in within.locator("[data-setting-layers]").inner_text()
        assert around.locator("[data-setting='ship.yml deploy.recommend'] select").input_value() != ""
        if scenario.name == "No right":
            assert within.locator("input").is_disabled() and within.locator("[data-setting-off=no-right]").count() == 1
        else:
            assert within.locator("input").is_enabled() and within.locator("[data-setting-off]").count() == 0
        assert main.locator("[data-connect] .rcard-d").inner_text() == "2 deploy workflows"
        assert main.locator("[data-go-integrations]").count() == 1
        assert main.locator("[data-owed]").inner_text() == "An owed job runs again every 60 min, at most 3 times."
        assert main.locator("[data-fsh-row]").count() == 0                           # Advanced is closed
        now = main.locator("[data-trains-now]")
        assert now.locator("[data-ev]").all_inner_texts() == ["Riding 0", "Stopped 0", "Failed 0", "Waiting for ship 0"]
        assert main.locator("[data-as-of]").count() >= 1
        # Advanced, at the foot of Deploy: the ship path's rows, read-only, then ship.yml in Files
        main.locator("[data-core=fsh-rows] .adv-h").click()
        body = main.locator("[data-core=fsh-rows] .adv-b")
        assert body.locator("[data-train-table]").evaluate_all("els => els.map((e) => e.dataset.trainTable)") == [
            "train_file", "train_reuse", "train_ask", "train_close"]
        assert body.locator("[data-train-table=train_file] td.key").all_inner_texts() == ["board_files, has_work",
                                                                                          "always"]
        assert "team · selection.yml · train_file" in body.locator("[data-from]").all_inner_texts()
        assert body.locator("[data-fsh-settings=kinds] [data-setting]").evaluate_all(
            "els => els.map((e) => e.dataset.setting)") == ["ship.yml train.kinds.deploy-web.yml",
                                                            "ship.yml train.kinds.deploy-api.yml"]
        assert "team · ship.yml · candidate" in body.locator("[data-from]").all_inner_texts()
        rules.update(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        # After: the live checks
        _stage(frames, "after")
        seen()
        assert main.locator("[data-fsh-row]").evaluate_all("els => els.map((e) => e.dataset.fshRow)") == ["smoke.0"]
        # over the five tabs, every value says where it comes from and every section its rule
        assert {"team · ship.yml · planes.migrations.paths", "team · ship.yml · planes.migrations.needs",
                "Mandately's own default · core/policy.py · _ship planes.docs.needs", "team · ship.yml · planes.docs.deploy, not set",
                "team · connections.yml · git.environments", "team · classes.yml · classes.C.ship"} <= froms
        assert {"ship.yml planes.migrations", "ship.yml planes", "schedule.yml jobs.departure.at", "people.yml roles.ship",
                "ship.yml preflight", "connections.yml git.deploy_workflows", "ship.yml deploy.within_min",
                "ship.yml deploy.recommend", "ship.yml smoke", "core/shipper.py _file_trains"} <= rules
        _stage(frames, "deploy")
        main.locator("[data-core=fsh-rows] .adv-h").click()
        if scenario.name == "No right":                                         # she changes nothing (STK-3975)
            assert body.locator("[data-edit-file='ship.yml']").is_disabled()
            assert main.locator("[data-read-only]").all_inner_texts() == [
                "You hold no right in people.yml, so this page is read-only for you."]
        else:
            body.locator("[data-edit-file='ship.yml']").click()                 # Edit rules: the file, in Files
            p.wait_for_url("**/settings/files/ship.yml*")
        assert [e for e, _ in frames.errors] == []
    finally:
        p.close()


@pytest.mark.parametrize("scenario_files", [FLOWS_SHIP_FILES])
@pytest.mark.parametrize("scenario,width,scheme", [("Rules on", w, c) for w in WIDTHS for c in SCHEMES],
                         indirect=["scenario"], ids=[f"{w}-{c}" for w in WIDTHS for c in SCHEMES])
def test_flows_ships_frames_with_a_teams_ship_rules(scenario, browser, width, scheme, tmp_path):
    """Flows > Ships over a team's own ship.yml at 400 and 1280 px, light and dark: each stage's tab at rest, and Deploy
    with Advanced open; no console error, no sideways scroll, its numbers "as of". The headless check frames it on the
    default pack, which has no ship.yml. Then its edit states (STK-4069): a plane's Change open with a new deploy workflow
    picked, its one line and Open as a pull request; and a new live check whose address is no address, which the check
    refuses in words. Then today's editor of the same keys, ship.yml in Settings > Files, framed beside them for the
    parity read."""
    frames = _Frames(scenario, browser, width, scheme, _shots(tmp_path))
    p = frames.page
    try:
        frames.show("area:flows-ships")
        for tab in STAGES:                                                  # each stage's tab, every fold closed
            _stage(frames, tab)
            frames.save(f"area-flows-ships-team-{tab}")
            assert frames.check("area:flows-ships") == [], tab
        _stage(frames, "deploy")
        p.locator("[data-core=fsh-rows] .adv-h").click()                    # Deploy, with its Advanced open
        p.locator("[data-core=fsh-rows] .adv-b").wait_for()
        frames.save("area-flows-ships-team")
        assert frames.check("area:flows-ships") == []
        main = p.locator("[data-main]")
        # a new candidate, under Deploy's Advanced: its requests' checks draw on, the loader's true, marked as
        # Mandately's own default
        main.locator("[data-fsh-add=candidate]").click()
        cand = main.locator("[data-fsh-new=candidate] [data-setting='ship.yml candidate.1']")
        cand.locator("[data-setting-layers]").wait_for()
        requests = cand.locator(".setting-c").filter(has=p.locator("[role=switch]"))
        assert requests.locator("[role=switch]").get_attribute("aria-checked") == "true"
        assert requests.locator("[data-own-default]").inner_text() == (
            "Mandately's own default · core/policy.py · _ship_candidates")
        main.locator("[data-fsh-new=candidate] [data-fsh-cancel]").click()
        # a plane's row, on A word: its setting opens under the table, its deploy workflow picked from the git connection's
        _stage(frames, "word")
        main.locator("[data-opens='ship.yml planes.web']").click()
        plane = main.locator("[data-fsh-open='planes.web'] [data-setting='ship.yml planes.web']")
        plane.locator("[data-setting-layers]").wait_for()
        deploy = plane.locator("select").nth(3)
        assert deploy.locator("option").all_inner_texts() == ["Not set", "deploy-api.yml", "deploy-web.yml"]   # STK-4064: the empty choice in words
        assert plane.locator("select").nth(0).locator("option").all_inner_texts()[:3] == ["Not set", "alone", "owner"]
        deploy.select_option(label="deploy-api.yml")
        plane.locator("[data-setting-open]").wait_for()
        assert plane.locator("[data-setting-says]").inner_text() == "Deploy workflow: deploy-api.yml, was deploy-web.yml."
        assert plane.locator(".diff").inner_text().replace("\n", " ").count("deploy-api.yml") == 1
        frames.save("area-flows-ships-edit")
        assert frames.check("area:flows-ships") == []
        # a list's row, on After, is named by its place, counted from 1, never by its index (STK-4068's review)
        _stage(frames, "after")
        main.locator("[data-opens='ship.yml smoke.0']").click()
        row = main.locator("[data-fsh-open='smoke.0'] [data-setting='ship.yml smoke.0']")
        assert row.locator("[data-setting-remove]").inner_text() == "Remove check 1"
        row.locator("[data-setting-remove]").click()
        assert row.locator("[data-setting-gone]").inner_text() == "Check 1 is taken out of ship.yml."
        row.locator("[data-setting-says]").wait_for()
        assert row.locator("[data-setting-says]").inner_text() == "Check 1 is taken out."
        row.locator("[data-setting-discard]").click()
        main.locator("[data-opens='ship.yml smoke.0']").click()
        # a new live check: its status draws the loader's 200 as Mandately's own default, and the address alone adds
        # just that row (review 1)
        main.locator("[data-fsh-add=smoke]").click()
        new = main.locator("[data-fsh-new=smoke] [data-setting='ship.yml smoke.1']")
        new.locator("[data-setting-layers]").wait_for()
        status = new.locator(".setting-c").nth(1)
        assert status.locator("input").get_attribute("placeholder") == "200" and status.locator("input").input_value() == ""
        assert status.locator("[data-own-default]").inner_text() == "Mandately's own default · core/policy.py · _ship"
        new.locator("input").first.fill("https://api.wexby.test/live")
        new.locator("[data-setting-says]").wait_for()
        assert new.locator(".diff").inner_text().strip() == "+  - {url: 'https://api.wexby.test/live'}"
        assert new.locator("[data-setting-open]").is_enabled()
        # then refused while its address is no address
        new.locator("input").first.fill("api.wexby.test/live")
        new.locator("[data-setting-problem]").wait_for()
        assert new.locator("[data-setting-problem]").inner_text() == (
            "The check refuses it: ship.yml: smoke[1].url is an http or https address")
        assert new.locator("[data-setting-open]").is_disabled()
        frames.save("area-flows-ships-refused")
        # ship.yml's own page, its form in Settings > Files, on the same files (Edit rules under Advanced opens it)
        frames.show("file:ship.yml")
        frames.save("file-ship-yml-today")
        assert frames.check("file:ship.yml") == []
    finally:
        p.close()


# --- what it changes (STK-4069) ----------------------------------------------------------------------------------------
# Each setting's one line from a test ship.yml, through the stack's own calls (cli/admin.py `Admin`: /api/where and
# /api/setting), the refusals the check names, and the registry: every key of ship.yml a field or Files only.
def _team(tmp_path, files=None) -> admin.Admin:
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    for name, text in (FLOWS_SHIP_FILES if files is None else files).items():
        (folder / name).write_text(text)
    return admin.Admin(tmp_path)


def _line(team: admin.Admin, key: list, value) -> dict:
    w = team.where("ship.yml", json.dumps(key))
    return team.setting({"file": "ship.yml", "key": key, "value": value, "hash": w["hash"]})


def _keys(node: dict, at: tuple = ()) -> set[str]:
    """Each key of ship.yml's schema, a row of a table or a list as `[]`, a mapping's whole value where it maps to one
    (`train.kinds.[]`); a key of one of two shapes is one key."""
    node = core_schema.at_path("ship.yml", list(at)) if at else node
    out: set[str] = set()
    for k in node.get("properties") or {}:
        sub = core_schema.at_path("ship.yml", [*at, k]) or {}
        if sub.get("type") == "object" and sub.get("properties"):
            out |= _keys(node, (*at, k))
        elif sub.get("type") == "array" and isinstance(sub.get("items"), dict) and (
                sub.get("x-map") or sub["items"].get("type") == "object"):
            if sub.get("x-map-value"):
                out.add(".".join((*at, k, "[]")))
            else:
                out |= {f"{'.'.join((*at, k, '[]'))}.{c}" for c in sub["items"].get("properties") or {}}
        else:
            out.add(".".join((*at, k)))
    return out


def test_every_key_of_ship_yml_is_a_field_here_or_named_files_only():
    keys = _keys(core_schema.schema("ship.yml"))
    fields = {".".join(f.key) for s, f in admin.FIELDS if f.file == "ship.yml"}
    only = {k for (f, k) in admin.FILES_ONLY if f == "ship.yml"}
    assert keys - fields - only == set()
    assert fields & only == set() and (fields | only) - keys == set()
    assert {f.view for s, f in admin.FIELDS if f.file == "ship.yml"} == {"area:flows-ships"}
    assert all(why for (f, _), why in admin.FILES_ONLY.items() if f == "ship.yml")
    assert "ship-form" not in admin.NOT_BUILT                               # the form is built


EACH = [  # (key, value, the one line it makes)
    (["planes", "migrations"], {"paths": ["api/migrations/*.py", "db/*.sql"], "deploy": "deploy-api.yml",
                                "needs": "owner", "word": "go", "rollback": "never",
                                "note": "Check the backup before the go."},
     ['-    paths: ["api/migrations/*.py"]', "+    paths: [api/migrations/*.py, db/*.sql]"]),
    (["planes", "web"], {"paths": ["web/*"], "deploy": "deploy-api.yml", "needs": "ship"},
     ["-  web: {paths: [\"web/*\"], deploy: deploy-web.yml, needs: ship}",
      "+  web: {paths: [\"web/*\"], deploy: deploy-api.yml, needs: ship}"]),
    (["preflight", "checks"], "required", ["+  checks: required"]),
    (["preflight", "in_flight"], "none", ["-  in_flight: wait", "+  in_flight: none"]),
    (["preflight", "wait_min"], 45, ["-  wait_min: 60", "+  wait_min: 45"]),
    (["preflight", "runs", "0"], {"name": "migrations-check", "run": "bash scripts/migrations.sh", "limit_s": 900,
                                  "wait_min": 30, "deploy": "deploy-api.yml"},
     ["-    - {name: migrations-check, run: 'bash scripts/migrations.sh', limit_s: 600, wait_min: 30, deploy: deploy-api.yml}",
      "+    - {name: migrations-check, run: 'bash scripts/migrations.sh', limit_s: 900, wait_min: 30, deploy: deploy-api.yml}"]),
    (["deploy", "within_min"], 30, ["-  within_min: 20", "+  within_min: 30"]),
    (["deploy", "recommend"], "rollback", ["-  recommend: rollforward", "+  recommend: rollback"]),
    (["deploy", "conclusions"], ["success", "skipped"], ["+  conclusions: [success, skipped]"]),
    (["deploy", "owed"], {"every_min": 60, "tries": 5, "within_min": 120},
     ["-  owed: {every_min: 60, tries: 3, within_min: 120}", "+  owed: {every_min: 60, tries: 5, within_min: 120}"]),
    (["deploy", "nothing"], {"input": "services", "is": "none"}, ["+  nothing:", "+    input: services", "+    is: none"]),
    (["smoke", "0"], {"url": "https://api.wexby.test/live", "status": 204, "deploy": "deploy-api.yml"},
     ["-  - {url: 'https://api.wexby.test/health', status: 200, deploy: deploy-api.yml}",
      "+  - {url: 'https://api.wexby.test/live', status: 204, deploy: deploy-api.yml}"]),
    (["candidate", "0"], {"deploy": "deploy-web.yml", "wait_min": 60},
     ["-  - {deploy: deploy-web.yml, wait_min: 90}", "+  - {deploy: deploy-web.yml, wait_min: 60}"]),
    (["never_deploys"], {"match": ["^docs/"]}, ["+never_deploys:", "+  match: [^docs/]"]),
    (["pin"], True, ["+pin: true"]),
    (["asks_again"], "departure", ["+asks_again: departure"]),
    (["train", "kinds", "deploy-web.yml"], "site", ["-  kinds: {deploy-web.yml: web, deploy-api.yml: api}",
                                                     "+  kinds: {deploy-web.yml: site, deploy-api.yml: api}"]),
]


@pytest.mark.parametrize("key,value,lines", EACH, ids=[".".join(k) for k, _, _ in EACH])
def test_each_field_of_ship_yml_makes_its_one_line(tmp_path, key, value, lines):
    r = _line(_team(tmp_path), key, value)
    assert (r["ok"], r["problem"]) == (True, None)
    assert [ln for ln in r["lines"] if ln.strip() not in ("pin: true", "asks_again: departure") or ln in lines] == lines


def test_each_columns_own_default_is_what_the_loader_reads_and_a_row_draws_it(tmp_path):
    """Review 1: a row's column the loader fills where the row leaves it out (core/policy.py `_ship`) draws that value as
    Mandately's own default (core/origins.py `COLUMN_DEFAULTS`), and the value is the loader's."""
    from mandately.cli import page
    read = policy._ship("planes: {p: {paths: [x/*]}}\nsmoke: [{url: 'https://a.test/'}]\ncandidate: [{wait_min: 5}]\n"
                        "deploy: {steps: [{job: deploy, is: success}]}\n", {policy.ALONE, "owner"})
    loaded = {"planes.*.needs": read["planes"]["p"]["needs"], "smoke.[].status": read["smoke"][0]["status"],
              "candidate.[].requests": read["candidate"][0]["requests"], "deploy.steps.[].miss": read["steps"][0]["miss"]}
    ours = {k: v[1] for (f, k), v in page.COLUMN_DEFAULTS.items() if f == "ship.yml"}
    assert ours == loaded == {"planes.*.needs": "alone", "smoke.[].status": 200, "candidate.[].requests": True,
                              "deploy.steps.[].miss": "failed"}
    team = _team(tmp_path)
    cols = lambda *key: {c["key"]: c.get("default") for c in team.where("ship.yml", json.dumps(list(key)))["control"]["columns"]}  # noqa: E731
    assert cols("smoke", "1")["status"] == {"layer": page.OWN_DEFAULT, "file": "core/policy.py", "key": "_ship",
                                            "value": 200, "says": None}
    assert cols("planes", "docs")["needs"]["key"] == "ALONE" and cols("candidate", "1")["requests"]["value"] is True
    assert cols("deploy", "steps", "0")["miss"]["value"] == "failed" and cols("smoke", "0")["url"] is None
    # an untouched column writes nothing: the url alone adds its row
    w = team.where("ship.yml", json.dumps(["smoke", "1"]))
    rows = [team.where("ship.yml", json.dumps(["smoke", "0"]))["value"], {"url": "https://api.wexby.test/live"}]
    r = team.setting({"file": "ship.yml", "hash": w["hash"], "ops": [{"op": "set", "key": ["smoke"], "value": rows}]})
    assert r["ok"] and r["lines"] == ["+  - {url: 'https://api.wexby.test/live'}"]


def test_a_list_of_ship_yml_draws_each_row_as_a_setting_and_a_text_or_a_list_as_chips(tmp_path):
    team = _team(tmp_path)
    smoke = team.where("ship.yml", json.dumps(["smoke", "0"]))
    assert smoke["control"]["kind"] == "row" and smoke["value"]["url"] == "https://api.wexby.test/health"
    assert {c["key"] for c in smoke["control"]["columns"]} == set(shiprules.LISTS[("smoke",)])
    steps = team.where("ship.yml", json.dumps(["deploy", "steps", "0"]))
    assert {c["key"]: c["kind"] for c in steps["control"]["columns"]}["is"] == "chips"      # one conclusion, or several
    plane = team.where("ship.yml", json.dumps(["planes", "migrations"]))
    assert {c["key"] for c in plane["control"]["columns"]} == set(shiprules.PLANE)


def test_a_new_plane_and_a_new_live_check_are_the_setting_on_a_new_key(tmp_path):
    team = _team(tmp_path)
    plane = _line(team, ["planes", "media"], {"paths": ["media/*"], "needs": "ship"})
    assert plane["ok"] and plane["lines"] == ["+  media:", "+    paths: [media/*]", "+    needs: ship"]
    w = team.where("ship.yml", json.dumps(["smoke", "1"]))
    assert w["value"] is None and w["control"]["kind"] == "row"
    rows = [team.where("ship.yml", json.dumps(["smoke", "0"]))["value"], {"url": "https://web.wexby.test/"}]
    r = team.setting({"file": "ship.yml", "hash": w["hash"], "ops": [{"op": "set", "key": ["smoke"], "value": rows}]})
    assert r["ok"] and r["lines"] == ["+  - {url: 'https://web.wexby.test/'}"]
    # a team with no ship.yml: the change adds the file, with its block
    bare = _team(tmp_path / "bare", {})
    first = _line(bare, ["planes", "media"], {"paths": ["media/*"]})
    assert first["ok"] and first["missing"] == "Your folder has no ship.yml: this adds it with your change."
    assert first["lines"] == ["+planes:", "+  media: {paths: [media/*]}"]
    owed = _line(bare, ["deploy", "owed"], {"every_min": 60, "tries": 3})          # what is owed: all three, together
    assert owed["ok"] is False and "within_min" in owed["problem"]
    owed = _line(bare, ["deploy", "owed"], {"every_min": 60, "tries": 3, "within_min": 120})
    assert owed["ok"] and owed["lines"] == ["+deploy:", "+  owed: {every_min: 60, tries: 3, within_min: 120}"]


@pytest.mark.parametrize("key,value,says", [
    (["planes", "media"], {"needs": "ship"}, "ship.yml: planes.media.paths is a list of path patterns"),
    (["planes", "media"], {"paths": [], "needs": "ship"}, "ship.yml: planes.media.paths is a list of path patterns"),
    (["smoke", "0"], {"url": "api.wexby.test/health"}, "ship.yml: smoke[0].url is an http or https address"),
    (["planes", "web"], {"paths": ["web/*"], "deploy": "deploy-docs.yml", "needs": "ship"},
     "ship.yml: planes.web.deploy names the deploy workflow `deploy-docs.yml`, which connections.yml's git connection "
     "lacks: it has deploy-api.yml and deploy-web.yml"),
    (["smoke", "0"], {"url": "https://api.wexby.test/health", "deploy": "deploy-docs.yml"},
     "ship.yml: smoke[0].deploy names the deploy workflow `deploy-docs.yml`, which connections.yml's git connection "
     "lacks: it has deploy-api.yml and deploy-web.yml"),
], ids=["no-paths", "empty-paths", "no-address", "plane-workflow", "check-workflow"])
def test_the_check_refuses_a_change_it_names(tmp_path, key, value, says):
    r = _line(_team(tmp_path), key, value)
    assert (r["ok"], r["problem"]) == (False, says)


def test_a_deploy_workflow_is_checked_only_against_a_git_connection(tmp_path):
    team = _team(tmp_path, {"ship.yml": FLOWS_SHIP_YML})                    # the default pack's connections: no git
    assert shiprules.lacking(team.folder) is None
    assert _line(team, ["planes", "web", "deploy"], "deploy-docs.yml")["ok"]
    assert shiprules.lacking(_team(tmp_path / "t", FLOWS_SHIP_FILES).folder) is None
    assert [at for at, _ in shiprules.named_deploys(json.loads(json.dumps(__import__("yaml").safe_load(FLOWS_SHIP_YML))))] == [
        "planes.migrations.deploy", "planes.web.deploy", "preflight.runs[0].deploy", "smoke[0].deploy",
        "candidate[0].deploy", "train.kinds.deploy-web.yml", "train.kinds.deploy-api.yml"]


def test_the_screen_reads_every_setting_it_draws_in_one_call(tmp_path):
    team = _team(tmp_path)
    got = shiprules.settings(team, team.folder)
    keys = [json.loads(k)[1:] for k in got]
    assert ["planes", "migrations"] in keys and ["smoke", "1"] in keys and ["deploy", "steps", "0"] in keys
    assert ["train", "kinds", "deploy-api.yml"] in keys and ["preflight", "runs", "1"] in keys
    assert all(w["file"] == "ship.yml" and w["key"] == k for w, k in zip(got.values(), keys))
    assert shiprules.settings(team, team.folder) is got                     # kept while the files say the same
