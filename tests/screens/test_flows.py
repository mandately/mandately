"""Flows > Issues (ui/src/screens/flows/, cli/flows.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml

from conftest import private_pack
from mandately.cli import admin
from mandately.core import policy, selection
from mandately.core.ledger import SQLiteLedger
from stack_page import (OWNER, _Frames, _ids_shown, _listed, _shots, address, element_frame,  # noqa: F401 - fixtures
                        open_view, _slug, _watch_since_the_week_began, frame, made_weeks, repo, scenario,
                        projects_board, scenario_files, server)
from test_signin import multica, sign_in  # noqa: F401 - fixtures

PLACES = {"flow:request": ("Flows", "Issues", 20)}
FRAMED = {"flow:request": ("Flows (each)", _listed("Flows (each)"))}
FRAMED_AT = {"flow:request": 100}


# --- Flows > Issues (STK-3722, the canvas's AppFlowsIssues; UI4, UI8, UI10, UI18, UI30) --------------------------------
# The board's three scenarios on the made week: Rules on (each phase's weeks as bars, read per week through the phase
# definition), Watch week (what the rules would have decided at the phase since the watch was said) and No evidence yet
# (the first run: nothing recorded). The watch is said at the made week's start, as a team says it before its week.
def _flows_read(frames) -> dict:
    """The /api/flows read the screen drew, from the page's own answers (decision 1: no page code read)."""
    return next(a.json() for a in reversed(frames.answers) if a.url.split("?")[0].endswith("/api/flows"))


def _flows_phase(frames, phase: str):
    p = frames.page
    p.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text=phase).first.click()
    detail = p.locator(f"[data-phase={phase}]")
    detail.wait_for()
    return detail


@pytest.mark.parametrize("scenario", ["Rules on", "Watch week", "First run"], indirect=True,
                         ids=["rules-on", "watch-week", "no-evidence-yet"])
def test_flows_issues_draws_the_boards_three_scenarios(scenario, browser, tmp_path):
    """Rules on: build's two weeks as bars, each the count the read gives, and no watch week; Watch week: what the rules
    would have decided at release, the same numbers the read judges (core.flow_reads `judged`), with the rules that
    judged them; No evidence yet: the first run's "Nothing recorded". Each with its rule and its "as of"."""
    from mandately.core import flow_reads
    if scenario.name == "Watch week":
        since = _watch_since_the_week_began(scenario)
    frames = _Frames(scenario, browser, 1280, "light", _shots(tmp_path))
    try:
        frames.show("flow:request")
        p = frames.page
        phase = "release" if scenario.name == "Watch week" else "build"    # the made week's decisions: release, plan
        detail = _flows_phase(frames, phase)
        evidence = detail.locator("[data-evidence]")
        assert evidence.locator(".layer").text_content() == "How this performs · last 14 days"
        if scenario.name == "First run":
            assert detail.locator("[data-evidence-none]").inner_text() == \
                "Nothing recorded for this phase in the last 14 days."
            assert detail.locator(".fl-weeks").count() == 0
        else:
            weeks = _flows_read(frames)["by_week"]["change"][phase]
            assert len(weeks) == 2 and sum(weeks) > 0
            assert detail.locator("[data-week] .strong").all_inner_texts() == [str(n) for n in weeks]
            assert all(t.startswith("Week to ") for t in detail.locator("[data-week] .hint").all_inner_texts())
            assert evidence.locator("[data-ev]").count() >= 3
        assert evidence.locator("[data-rule='core/phases.py evidence']").count() == 1
        would = detail.locator("[data-would]")
        if scenario.name == "Rules on":
            assert would.is_hidden()
        elif scenario.name == "First run":              # day 1 of the watch week: nothing decided yet
            assert would.locator("[data-would-none]").inner_text().startswith(
                "Nothing was decided at build since the watch week began on ")
        else:
            got = _flows_read(frames)["would"]["change"][phase]
            led = SQLiteLedger(scenario.ledger)
            try:
                now = scenario.keeper.clock()           # the page's clock (stack_page `pinned`)
                judged = flow_reads.judged(policy.load(scenario.rules), led, since, now)["change"][phase]
            finally:
                led.db.close()
            assert got["judged"] == judged["judged"] > 0 and got["alone"] + got["asked"] == got["judged"]
            assert would.locator("[data-would-says]").inner_text() == (
                f"{got['judged']} decisions at {phase}: {got['alone']} would have gone ahead alone, {got['asked']} would "
                f"have asked. Your team did the same {got['same']} time{'' if got['same'] == 1 else 's'}.")
            files = {"answer": "playbooks.yml", **{f.split(".")[0]: f for f in ("classes.yml", "lifecycle.yml",
                     "selection.yml", "sensitive.yml", "people.yml")}}
            assert would.locator(".from").all_inner_texts() == [
                f"{files.get(r.split('.')[0], 'core/engine.py')} {r}" for r in got["rules"]]
            assert would.locator("[data-as-of]").count() == 1
        assert frames.check("flow:request") == []
        frames.save(f"flow-request-board-{phase}")          # the board's scenario, for the owner's look
    finally:
        frames.page.close()


# What Flows > Issues says in each scenario the app's inventory lists for it (SCN_ROWS "Flows (each)"), at its first
# phase: the element that says it, and the words it starts with (None: any).
FLOWS_SCENARIOS = {
    "First run": ("[data-phase] [data-would]", "What the rules would have decided · watch week"),
    "Watch week": ("[data-phase] [data-would]", "What the rules would have decided · watch week"),
    "Rules on": ("[data-phase] .fl-weeks", None),
    "Busy": ("[data-phase] .fl-weeks", None),
    "Reading · as of": ("[data-phase] [data-evidence] [data-as-of]", None),
    "A connection down": ("[data-phase] [data-evidence] [data-as-of]", None),
    "Signed out": ("[data-sign-in]", None),
    "No right": ("[data-phase] .fl-weeks", None),
    "Laptop": ("[data-phase] .fl-weeks", None),
    "Phone": ("[data-phase] .fl-weeks", None),
}


@pytest.mark.parametrize("scenario", list(FLOWS_SCENARIOS), indirect=True, ids=[_slug(s) for s in FLOWS_SCENARIOS])
def test_flows_issues_says_what_each_inventory_scenario_needs(scenario, browser):
    """Each of its ten scenarios: what the screen says (FLOWS_SCENARIOS), and, wherever it draws, the request template
    and the loops with where each value comes from and each loop's rule, and a frame check as the headless check makes
    it."""
    assert set(FLOWS_SCENARIOS) == set(_listed("Flows (each)"))
    frames = _Frames(scenario, browser, 400 if scenario.name == "Phone" else 1280, "light", [])
    try:
        frames.show("flow:request")
        p = frames.page
        where, says = FLOWS_SCENARIOS[scenario.name]
        el = p.locator(where).first
        el.wait_for()
        if says:
            assert " ".join(el.text_content().split()).startswith(says), (where, el.text_content())
        if scenario.name != "Signed out":
            assert p.locator("[data-template]").count() == 0                   # the playbook's, folded under the phase
            p.get_by_role("button", name="The request template").click()
            tpl = p.locator("[data-template=change]")
            assert tpl.locator("[data-from]").count() == 5                     # 3 kinds of filing, consent, routing
            loops = p.locator("[data-loops] .fl-loop")
            assert loops.count() >= 1 and loops.locator(".from").count() == loops.count()
        assert frames.check("flow:request") == []
    finally:
        frames.page.close()


def test_flows_issues_template_says_where_each_value_comes_from_and_follows_both_switches(repo, server, browser):
    """The request template (UI30): the parts each kind of filing names, from selection.yml `params.filing.needs`, the
    consent lines by class from classes.yml with the chosen class marked, and the routing from playbooks.yml `marks`,
    each with where its value comes from; the playbook switch changes it and the class switch moves the mark. The loops
    on a phase link into Flows > Loops; Advanced draws each state's category, set in lifecycle.yml or Mandately's own
    default, with the key that sets it (STK-3899), and opens lifecycle.yml in Files."""
    lc = repo / ".mandately" / "lifecycle.yml"
    text = lc.read_text()
    lc.write_text(text.replace("    blocked: {owner: assignee, category: started}", "    blocked: {owner: assignee}", 1))
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_view(page, server.url, "flow:request", token="t0ken")
        page.get_by_role("button", name="The request template").click()    # folded at rest; it stays open across switches
        tpl = page.locator("[data-template=change]")
        request = tpl.locator("[data-filing=request]")
        assert request.locator("li").all_inner_texts() == [
            "Which project is it in?", "Which playbook runs it?", "Which impact class is it?",
            "Which outcome item does it serve?", "What may it change, with which keys?", "Which box check proves it?"]
        assert request.locator("[data-from]").inner_text() == \
            "the default pack · selection.yml · params.filing.needs.change.request"
        assert tpl.locator("[data-from='classes.yml classes.<class>.consent']").inner_text().startswith("your rules")
        assert tpl.locator("[data-consent].on").get_attribute("data-consent") == "C"
        assert tpl.locator("[data-consent=C]").inner_text().endswith("none: a release agrees to the work as filed")
        assert tpl.locator("[data-mark]").all_inner_texts() == ["playbook: change", "kind: feature | defect | risk | debt"]
        page.get_by_label("Choose an impact class").get_by_role("radio", name="internal and reversible").click()
        assert page.locator("[data-template] [data-consent].on").get_attribute("data-consent") == "D"
        page.get_by_label("Choose a playbook").get_by_role("radio", name="incident").click()
        tpl = page.locator("[data-template=incident]")
        assert tpl.locator("[data-tpl-none]").inner_text() == \
            "Nothing: work of the incident playbook is filed by Mandately or an alert, so its filing names no part."
        assert tpl.locator("[data-mark=playbook]").inner_text() == "playbook: incident"

        page.get_by_label("Choose a playbook").get_by_role("radio", name="change").click()
        path = page.get_by_role("tablist", name="The playbook's phases")
        path.locator(".pstep", has_text="plan").first.click()
        loops = page.locator("[data-loops=plan]")
        assert loops.locator("[data-loop=plan] .from").inner_text() == "lifecycle.yml reactions.plan"
        assert loops.locator("[data-loop=plan] .hint").inner_text() == "a released request has no plan: give it to the planner"
        assert loops.locator("[data-loop='Hold at the run budget'] .from").inner_text() == \
            "playbooks.yml playbooks.change.phases.plan.appetite"
        assert loops.locator("[data-loop=after] .from").inner_text() == "lifecycle.yml reactions.after"   # every phase
        path.locator(".pstep", has_text="build").first.click()
        loops = page.locator("[data-loops=build]")
        assert loops.locator("[data-loop='Start a run again'] .from").inner_text() == "lifecycle.yml run.starts"
        assert loops.locator("[data-loop=plan]").count() == 0
        page.locator("[data-core=ph-change-build] .adv-h").click()
        cats = page.locator("[data-core=ph-change-build] [data-category=request] tr[data-state-category]")
        assert [r.get_attribute("data-state-category") for r in cats.all()] == [     # the lifecycle editor: every state
            "backlog", "todo", "in_progress", "in_review", "blocked", "done", "cancelled"]
        assert page.locator("[data-category=request] tr.on").get_attribute("data-state-category") == "in_progress"  # build's
        progress, blocked = (page.locator(f"[data-category=request] tr[data-state-category={n}]") for n in ("in_progress", "blocked"))
        assert (progress.get_attribute("data-set"), blocked.get_attribute("data-set")) == ("true", "false")  # one left out
        progress, blocked = progress.locator("td"), blocked.locator("td")
        assert progress.nth(1).inner_text() == "started"
        assert progress.nth(2).inner_text() == "read on your stack"                 # In it now: mand admin reads no ledger
        assert progress.nth(3).locator("[data-cat-from]").inner_text() == "Set in your rules"
        assert progress.nth(3).locator("[data-rule]").inner_text() == \
            "lifecycle.yml request.states.in_progress.category"
        assert blocked.nth(1).inner_text() == "started"
        assert blocked.nth(3).locator("[data-cat-from]").inner_text() == \
            "Mandately's own default · core/policy.py · categorised"
        assert blocked.nth(3).locator("[data-rule]").inner_text() == "lifecycle.yml request.states.blocked.category"
        assert page.locator("[data-category] .nb").count() == 0
        page.locator("[data-open-files='lifecycle.yml']").click()               # the file's own page in the app
        page.locator("[data-main][data-shown='file:lifecycle.yml'] .studio h1").wait_for()
        assert urlsplit(page.url).path == "/settings/files/lifecycle.yml"
        open_view(page, server.url, "flow:request", token="t0ken")
        page.locator("[data-loops] [data-all-loops]").click()
        page.wait_for_selector("[data-main][data-shown='area:loops'] [data-loop-row]")
        open_view(page, server.url, "flow:request", token="t0ken")                  # a loop's own name opens its panel on Loops
        page.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="plan").first.click()
        page.locator("[data-loops=plan] [data-loop=plan] a:not([data-docs-link])").click()
        page.wait_for_selector("[data-main] [data-loop-panel='event:reactions.plan']")             # its own page
        assert errors == []
    finally:
        page.close()


def test_flows_issues_loop_tables_name_every_fact_the_schema_allows():
    """Guard 5.5's kind for Flows > Issues' loops (STK-3722 review): the words of a reaction's `when` in lifecycle.yml's
    schema (its `x-words`, which /api/session gives the app) name each fact a reaction reads (core.policy FACTS), and
    LOOP_ON (ui/src/screens/flows/data.ts) places each but `state.entered` (placed by its states), so a fact the schema
    gains fails here by name; one the page still lacks is drawn on every phase meanwhile."""
    ui = Path(__file__).resolve().parents[2] / "ui" / "src"
    body = re.search(r"const LOOP_ON\b[^=]*= \{(.*?)\};", (ui / "screens/flows/data.ts").read_text(), re.S)
    assert body
    enum = set(policy.FACTS)             # the facts a reaction row's `when` names (`state_entered`), as the engine reads them
    assert set(admin.rule_words()["lifecycle.yml"]["reactions.[].when"]) == enum
    assert set(re.findall(r'"([a-z_.]+)":', body.group(1))) | {"state.entered"} == enum


def test_a_phase_names_whose_word_ends_it_by_their_full_id_and_never_an_agent(server, repo, browser):
    """A phase's line on Flows · Issues names each person whose word ends it by their whole people.yml id, never cut at
    the @ (STK-3905: it read "ann"); an agent people.yml lists under the right is left out, as it never signs in."""
    folder = repo / ".mandately"
    (folder / "people.yml").write_text("format: 1\nowner: [ann@wexby.test]\nroles:\n  release: []\n"
                                       "  go: [bo, builder@wexby.test]\n  ship: []\nagents: [builder@wexby.test]\n")
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    try:
        open_view(page, server.url, "flow:request", token="t0ken")
        phases = page.get_by_role("tablist", name="The playbook's phases")
        assert phases.locator(".pstep", has_text="merge").locator(".pstep-s").inner_text() == "go · ann@wexby.test, bo"
    finally:
        page.close()


@pytest.mark.parametrize("projects_board", ["In work"], indirect=True)
def test_flows_says_whose_word_ends_a_phase_by_name(projects_board, browser):
    """On the stack, whose word ends a phase names each person who signed in by name, as /api/session `rights` does
    (flows.js `whoSays`, STK-3829: it named people.yml's ids, "the owner (ann@wexby.test)")."""
    sign_in(projects_board, "tok-bo")
    frames = _Frames(projects_board, browser, 1280, "light", [])
    try:
        frames.show("flow:request")
        p = frames.page
        p.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="merge").click()
        assert p.locator("[data-main] p[data-says]").first.inner_text() == (
            "For what users see work: merge ends when whoever holds go (Ann Smith or Bo Lind) says go.")
        merge = p.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="merge")
        assert merge.locator(".pstep-s").inner_text() == "go · Ann Smith, Bo Lind"     # never "Ann, Bo" (STK-3905)
        assert _ids_shown(p, [OWNER, "bo@wexby.test"]) == [] and frames.check("flow:request") == []
    finally:
        frames.page.close()



# --- edited in place (STK-4066, outcome 2's item 4) -----------------------------------------------------------------
# playbooks.yml and lifecycle.yml's request, build, run and step blocks: each value one setting (shell.js `setting`),
# its one line made on the file as written and checked by the stack (`/api/where`, `/api/setting`, cli/admin.py), the
# change then a pull request like any setting's (tests/test_admin.py holds the pull request itself).
def _team(tmp_path) -> admin.Admin:
    """A team whose rules are the whole default pack, written into its own folder."""
    shutil.copytree(policy.DEFAULT_PACK, tmp_path / ".mandately")
    return admin.Admin(tmp_path)


def _change(a: admin.Admin, file: str, key, value=None, ops=None) -> dict:
    """What the page asks the stack for a field's change: where it is, then its line and the check."""
    w = a.where(file, key)
    return a.setting({"file": file, "hash": w["hash"], **({"ops": ops} if ops is not None else
                                                         {"key": w["key"], "value": value})})


PHASE = ["playbooks", "change", "phases"]
ONE_LINE = [
    ("a phase's budget", "playbooks.yml", [*PHASE, "1", "appetite"], 5,
     ["-      - {name: plan, produces: [a brief, a dispatch], appetite: 3}",
      "+      - {name: plan, produces: [a brief, a dispatch], appetite: 5}"]),
    ("a budget the phase lacks", "playbooks.yml", [*PHASE, "4", "appetite"], 2,
     ["-      - {name: review, produces: [an approved commit, review notes]}",
      "+      - {name: review, produces: [an approved commit, review notes], appetite: 2}"]),
    ("its exit words", "playbooks.yml", [*PHASE, "0", "exit"], ["release", "park"],
     ["-        exit: [release]", "+        exit: [release, park]"]),
    ("whose word for a class", "playbooks.yml", [*PHASE, "0", "who", "C"], "owner",
     ['-        who: {"*": release, D: alone, E: alone}', "+        who: {'*': release, D: alone, E: alone, C: owner}"]),
    ("whose word for every other class", "playbooks.yml", [*PHASE, "5", "who", "*"], "owner",
     ['-        who: {"*": go, D: alone, E: alone}', "+        who: {'*': owner, D: alone, E: alone}"]),
    ("what it produces", "playbooks.yml", [*PHASE, "1", "produces"], ["a brief"],
     ["-      - {name: plan, produces: [a brief, a dispatch], appetite: 3}",
      "+      - {name: plan, produces: [a brief], appetite: 3}"]),
    ("what turns it on", "playbooks.yml", [*PHASE, "2", "optional"], "the consent names visual",
     ["-        optional: a surface people see (a site or docs page, a screen, an email), or the consent names visual",
      "+        optional: the consent names visual"]),
    ("a playbook's standing", "playbooks.yml", ["playbooks", "change", "standing"], True, ["+    standing: true"]),
    ("the default playbook", "playbooks.yml", ["default"], "epic",
     ["-default: change          # the playbook of an item that has none, so every phase counts it from day one",
      "+default: epic            # the playbook of an item that has none, so every phase counts it from day one"]),
    ("a board mark", "playbooks.yml", ["marks", "serves"], "serves_item", ["+  serves: serves_item"]),
    ("what marks a host-session item", "playbooks.yml", ["marks", "host", "host_session"], ["true"],
     ["-  host: {}                # what marks a person's or the machine's item, which builds nothing",
      "+  host: {host_session: ['true']}  # what marks a person's or the machine's item, which builds nothing"]),
    ("a plan check's why", "playbooks.yml", ["checks", "0", "why"], "each item serves the outcome",
     ["-  - {when: [not serves_outcome], then: ask_serves, why: every item serves the outcome}",
      "+  - {when: [not serves_outcome], then: ask_serves, why: each item serves the outcome}"]),
    ("a stage's stay", "playbooks.yml", ["projects", "stages", "0", "stay"], 21, ["+      stay: 21"]),
    ("what a stage turns on", "playbooks.yml", ["projects", "stages", "1", "turns_on"], ["check"],
     ["-      turns_on: [check, switch_on]", "+      turns_on: [check]"]),
    ("whose word ends a stage", "playbooks.yml", ["projects", "stages", "0", "who", "*"], "release",
     ['-      who: {"*": owner}', "+      who: {'*': release}"]),
    ("a state's hours", "lifecycle.yml", ["request", "states", "in_review", "timeout_h"], 24,
     ["-    in_review: {owner: reviewer, category: started}",
      "+    in_review: {owner: reviewer, category: started, timeout_h: 24}"]),
    ("a state's holder", "lifecycle.yml", ["build", "states", "todo", "owner"], "assignee",
     ["-    todo: {owner: team, category: unstarted}", "+    todo: {owner: assignee, category: unstarted}"]),
    ("a state's category", "lifecycle.yml", ["request", "states", "todo", "category"], "backlog",
     ["-    todo: {owner: team, category: unstarted}", "+    todo: {owner: team, category: backlog}"]),
    ("a board status", "lifecycle.yml", ["request", "board_status", "todo"], "backlog",
     ["-    todo: todo", "+    todo: backlog"]),
    ("a run's event, by its outcome", "lifecycle.yml", ["run", "events", "run.finished", "timed_out"], "cancelled",
     ["-    run.finished: {ok: done, failed: failed, cancelled: cancelled, timed_out: failed}   # by the run's outcome",
      "+    run.finished: {ok: done, failed: failed, cancelled: cancelled, timed_out: cancelled}   # by the run's outcome"]),
    ("a run that does not start", "lifecycle.yml", ["run", "starts", "retries"], 2,
     ["-  starts: {within_min: 5, retries: 1, every_min: 5}   # a run of the agent an item is given to, or another agent's",
      "+  starts: {within_min: 5, retries: 2, every_min: 5}   # a run of the agent an item is given to, or another agent's"]),
    ("a step's hours", "lifecycle.yml", ["step", "states", "opened", "timeout_h"], 48,
     ["-    opened: {owner: owner, category: unstarted}", "+    opened: {owner: owner, category: unstarted, timeout_h: 48}"]),
]


@pytest.mark.parametrize("what,file,key,value,lines", ONE_LINE, ids=[c[0] for c in ONE_LINE])
def test_each_field_of_flows_makes_its_one_line_and_passes_the_check(tmp_path, what, file, key, value, lines):
    """Each value of playbooks.yml and of lifecycle.yml's four blocks Flows > Issues and Projects edit: the line its
    field makes in the file as written (a phase and a stage by their place in the list, a mapping on one line set
    whole), and the check passes it."""
    r = _change(_team(tmp_path), file, key, value)
    assert (r["lines"], r["ok"], r["problem"]) == (lines, True, None), r["problem"]
    assert _held(file, key), f"{what}: no screen holds {file} {'.'.join(key)} as a field"


def _held(file: str, key) -> list:
    """The fields Flows > Issues and Projects register (`page.Field`) that hold `key`: a row's part `[]` and a named
    entry's `*` stand for any."""
    from mandately.cli import flows, stages
    return [f for f in (*flows.FIELDS, *stages.HELD) if f.file == file and len(f.key) == len(key)
            and all(a in ("[]", "*") or a == b for a, b in zip(f.key, key))]


REFUSALS = [
    ("a phase with no exit word, its who kept", "playbooks.yml", [*PHASE, "0", "exit"], None,
     "playbooks.yml: playbooks.change.phases[0].who names who says the phase's exit words, and it has no `exit`"),
    ("an exit word nobody says", "playbooks.yml", [*PHASE, "1", "exit"], ["ok"],
     'playbooks.yml: playbooks.change.phases[1].who: no one says ok. Name who does, by class, such as {"*": owner}'),
    ("a stage with no exit, its who kept", "playbooks.yml", ["projects", "stages", "0", "exit"], None,
     "playbooks.yml: projects.stages[0].who names who says the stage's exit words, and it has no `exit`"),
    ("a stay on the last stage", "playbooks.yml", ["projects", "stages", "2", "stay"], 5,
     "playbooks.yml: projects.stages[2].stay: `retire` is the last stage, where a project ends, so nobody is asked to "
     "move it on. Take out its `stay`"),
    ("a word that names nothing", "playbooks.yml", [*PHASE, "5", "who", "*"], "nobody_right",
     "playbooks.yml: playbooks.change.phases[5].who.*: `nobody_right` names nothing: it is neither `alone`, a right in "
     "people.yml nor a role of the register"),
    ("a state no event reaches", "lifecycle.yml", ["step", "events", "step.closed", "failed"], "cancelled",
     "lifecycle.yml: step.states.failed: no event moves work into it, so work never reaches it. Map one to it, or "
     "remove the state"),
    ("a close with no state to close to", "lifecycle.yml", ["build", "states", "todo", "close_after_h"], 48,
     "lifecycle.yml: build.states.todo: `close_after_h` and `close_to` go together, the hours and the state work "
     "closes to"),
]


@pytest.mark.parametrize("what,file,key,value,problem", REFUSALS, ids=[c[0] for c in REFUSALS])
def test_a_change_the_check_refuses_says_why_in_its_own_words(tmp_path, what, file, key, value, problem):
    """A refused change names what is wrong as the load does, and the page then opens nothing (shell.js `setting`
    switches its pull request off while the check refuses)."""
    r = _change(_team(tmp_path), file, key, value)
    assert (r["ok"], r["problem"]) == (False, problem)
    assert r["lines"]                                       # the line it would make is still shown


def test_a_class_whose_word_nobody_holds_is_stopped_by_the_walk(tmp_path):
    """The walk (core.walk `walk`): a phase or a stage whose word, for a class, is a right nobody holds never ends,
    so the change is refused naming the class, the playbook and the phase; a right someone holds passes."""
    a = _team(tmp_path)
    people = tmp_path / ".mandately" / "people.yml"
    people.write_text(people.read_text().replace("  ship: []", "  ship: []\n  design: []"))
    r = _change(a, "playbooks.yml", [*PHASE, "2", "who", "C"], "design")
    assert r["problem"] == ("A request of class C gets stuck at done: nobody holds design, so the change playbook's "
                            "design never ends.")
    r = _change(a, "playbooks.yml", ["projects", "stages", "0", "who", "*"], "design")
    assert r["problem"].endswith("nobody holds design, so a project never leaves new development."), r["problem"]
    r = _change(a, "playbooks.yml", [*PHASE, "5", "who", "C"], "owner")     # merge: the owner's word, the owner holds it
    assert (r["ok"], r["problem"]) == (True, None)
    people.write_text(people.read_text().replace("  design: []", "  design: [bo@wexby.test]"))
    assert _change(a, "playbooks.yml", [*PHASE, "2", "who", "C"], "design")["ok"] is True


def test_the_plan_checks_change_order_and_why_and_keep_every_row(tmp_path):
    """playbooks.yml `checks`: the order is one pick whose change sets each row that moves at its new place, so the
    pull request holds those lines alone; a row taken out, or the catch-all moved, is refused by the load."""
    a = _team(tmp_path)
    rows = yaml.safe_load((policy.DEFAULT_PACK / "playbooks.yml").read_text())["checks"]
    swapped = _change(a, "playbooks.yml", ["checks"], ops=[{"op": "set", "key": ["checks", "1"], "value": rows[2]},
                                                           {"op": "set", "key": ["checks", "2"], "value": rows[1]}])
    assert swapped["ok"] and swapped["lines"] == [                    # two rows swapped: the earlier one moves down
        "@@ moves down 1 line @@",
        "   - {when: [not build_waits_on_building], then: ask_builds, why: building waits only on building}"]
    last = _change(a, "playbooks.yml", ["checks"], ops=[{"op": "set", "key": ["checks", "0"], "value": rows[3]},
                                                        {"op": "set", "key": ["checks", "3"], "value": rows[0]}])
    assert last["ok"] is False and "The last row catches all" in last["problem"], last["problem"]


def test_a_key_under_a_block_the_file_lacks_writes_the_block(tmp_path):
    """A lifecycle.yml block the team's file leaves out is the default pack's, whole (core.policy `_default_block`):
    its fields say the pack's value counts, and a change writes the block with it (flows.js `flOps`). A playbooks.yml
    block the file lacks (`zoom`) is written holding the one key."""
    a = _team(tmp_path)
    lc = tmp_path / ".mandately" / "lifecycle.yml"
    doc = yaml.safe_load(lc.read_text())
    pack_build = doc.pop("build")
    lc.write_text(yaml.safe_dump(doc, sort_keys=False))
    w = a.where("lifecycle.yml", "build.states.todo.owner")
    assert (w["value"], w["counts"]) == ("team", "default pack")
    block = {**pack_build, "states": {**pack_build["states"], "todo": {**pack_build["states"]["todo"], "timeout_h": 12}}}
    r = _change(a, "lifecycle.yml", ["build"], ops=[{"op": "put", "key": ["build"], "value": block}])
    assert r["ok"] and "+build:" in r["lines"] and "+    todo: {owner: team, category: unstarted, timeout_h: 12}" in r["lines"]
    z = _change(a, "playbooks.yml", ["zoom"], ops=[{"op": "put", "key": ["zoom"], "value": {"sensitive_d": 3}}])
    assert z["ok"] and z["lines"] == ["+zoom:", "+  sensitive_d: 3"], z["lines"]


def _schema_keys(name: str, top: tuple[str, ...]) -> set[tuple[str, ...]]:
    """Each key `name`'s schema names under the blocks `top` (all of them where empty): a row of a table or a list as
    `[]`, a named entry of an open mapping as `*`, a value of one of two shapes walked through each."""
    from mandately.core import schema
    out: set[tuple[str, ...]] = set()

    def walk(node, at):
        node = schema._ref(node, schema.schema(name)) if isinstance(node, dict) else node
        if not isinstance(node, dict) or len(at) > 8:
            return
        out.add(at)
        for b in node.get("oneOf") or ():
            walk(b, at)
        for k, sub in (node.get("properties") or {}).items():
            if node.get("x-map") and k == node["x-map"]:
                continue
            walk(sub, (*at, k))
        if isinstance(node.get("items"), dict):
            if node.get("x-map"):
                row = schema._row_value(node, schema.schema(name))
                walk(row, (*at, "[]"))
            else:
                walk(node["items"], (*at, "[]"))
        if isinstance(node.get("additionalProperties"), dict):
            walk(node["additionalProperties"], (*at, "*"))
    for k, sub in schema.schema(name)["properties"].items():
        if not top or k in top:
            walk(sub, (k,))
    return out


def test_every_key_of_playbooks_and_the_four_state_blocks_is_a_field_or_files_only():
    """Every key of playbooks.yml, and of lifecycle.yml's request, build, run and step blocks (with `holders` and
    `adoption`, which Flows > Issues reads too), is a field Flows > Issues or Projects holds, under one (a whose-word
    row's class, a plan check's when), or named Files only with why (cli/admin.py `FILES_ONLY`); and each field is
    a key the file's schema names and draws as a field, or one the screen draws as a pick or chips itself."""
    from mandately.cli import flows, inbox, stages
    from mandately.core import schema
    held = {(f.file, f.key) for f in (*flows.FIELDS, *stages.HELD, *inbox.FIELDS)}     # the step tool's on the Inbox
    only = {(n, tuple(k.split("."))) for n, k in admin.FILES_ONLY}
    for name, top in (("playbooks.yml", ()), ("lifecycle.yml", (*flows.BLOCKS, "holders", "adoption"))):
        for key in sorted(_schema_keys(name, top)):
            under = [key[:n] for n in range(1, len(key) + 1)]
            over = [k for f, k in held | only if f == name and k[:len(key)] == key]
            assert over or any((name, k) in held | only for k in under), f"{name} {'.'.join(key)}: no field, not Files only"
    drawn_here = {"who", "turns_on", "owner", "escalate_to", "close_to", "ask", "start", "done", "changes", "passed",
                  "default", "host", "ship", "checks", "[]", "run.queued", "run.started", "run.refused", "ok", "failed",
                  "cancelled", "timed_out", "step.opened"}
    for f in (*flows.FIELDS, *stages.HELD):
        node = schema.at_path(f.file, list(f.key))
        assert node is not None, f.key
        assert admin.control(f.file, list(f.key), node) is not None or set(f.key[-2:]) & drawn_here, \
            f"{f.file} {'.'.join(f.key)} draws no field"


# What the Flows > Issues before this screen (`flow:request-today`) changed through its draft, on these files: a phase's
# run budget (the stepper), whose word for each class (Change whose word), and under Edit rules each state's holder,
# hours, second ask and who is asked then, for requests, builds, runs and steps (STK-3668's parity table). Its other
# tables (classes.yml, selection.yml, sensitive.yml) are Company's and the selection item's (STK-4064, STK-4065,
# STK-4067).
TODAYS = [("playbooks.yml", ["playbooks", "change", "phases", "3", "appetite"], 10),
          ("playbooks.yml", ["playbooks", "change", "phases", "5", "who", "C"], "owner"),
          *(("lifecycle.yml", [b, "states", s, k], v) for b, s in (("request", "in_review"), ("build", "in_progress"),
                                                                    ("run", "started"), ("step", "opened"))
            for k, v in (("owner", "team"), ("timeout_h", 6), ("repeat_h", 2), ("escalate_to", "owner")))]


@pytest.mark.parametrize("file,key,value", TODAYS, ids=[".".join(k) for _, k, _ in TODAYS])
def test_nothing_todays_flows_issues_could_change_on_these_files_is_missing(tmp_path, file, key, value):
    """Each key today's editor of Flows > Issues changes is a field of the new screen, and its change makes lines the
    check reads (a run's state given an owner and hours to be asked about it, as a request's)."""
    assert _held(file, key), f"{file} {'.'.join(key)}"
    r = _change(_team(tmp_path), file, key, value)
    assert r["changed"] and r["lines"] and r["lines"][0].startswith("-"), r


def test_flows_counts_the_rows_in_each_state_now(tmp_path):
    """The lifecycle editor's In it now: each kind's rows by their state on the ledger (cli/flows.py `in_states`)."""
    from datetime import datetime, timezone
    from mandately.cli import flows
    from mandately.core.ledger import Row
    led = SQLiteLedger(tmp_path / "l.db")
    t = datetime(2026, 11, 2, tzinfo=timezone.utc)
    for i, (kind, state) in enumerate([("request", "todo"), ("request", "todo"), ("request", "done"), ("build", "in_review"),
                                       ("run", "started"), ("step", "opened"), ("land", "open")]):
        led.put(Row(f"board:WX-{i}", kind, state, t, t))
    assert flows.in_states(led) == {"request": {"todo": 2, "done": 1}, "build": {"in_review": 1},
                                    "run": {"started": 1}, "step": {"opened": 1}}


# The edit states framed for the owner's look (the design phase): a field's diff open, whose word changed in place, a
# change the check refuses, the lifecycle editor's field, and a person with no right, at 400 and 1280 px, light and
# dark. The frames are `flows-edit-<what>-<scenario>-<width>-<scheme>.png` (MAND_SHOTS_DIR keeps them).
FRAMES_EACH = [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")]


def _diff_open(box):
    box.locator("[data-setting-change] .diff").wait_for()
    box.locator("[data-setting-change]").scroll_into_view_if_needed()


def _window(frames, into, name: str) -> None:
    """The window at the field it scrolled to, in each folder: the whole page of this screen runs to many windows."""
    shot = frames.page.screenshot()
    for folder in into:
        (folder / f"{name}-{_slug(frames.srv.name)}-{frames.width}-{frames.scheme}.png").write_bytes(shot)


@pytest.mark.parametrize("scenario", ["Rules on", "No right"], indirect=True, ids=["rules-on", "no-right"])
def test_flows_issues_edit_states_are_framed_at_both_widths_light_and_dark(scenario, browser, tmp_path):
    into = _shots(tmp_path)
    for width, scheme in FRAMES_EACH:
        frames = _Frames(scenario, browser, width, scheme, into)
        p = frames.page
        try:
            frames.show("flow:request")
            main = p.locator("[data-main]")
            build = _flows_phase(frames, "build")
            budget = build.locator("[data-setting='playbooks.yml playbooks.change.phases.3.appetite']")
            budget.locator("[data-setting-layers]").wait_for()
            if scenario.name == "No right":
                assert budget.get_by_label("Run budget").is_disabled()
                # why is said once, at the top (readOnlySays), never under each field (`whySaid`; the look on STK-4211)
                assert main.locator("[data-read-only]").all_inner_texts() == [
                    "You hold no right in people.yml, so this page is read-only for you."]
                assert main.locator("[data-may-who]").count() == 0           # no field says it again
                assert build.get_by_role("button", name="Change whose word").count() == 0     # build ends on its result
                main.locator("[data-read-only]").scroll_into_view_if_needed()
                _window(frames, into, "flows-edit-no-right-top")                 # the one line, at the top
                budget.scroll_into_view_if_needed()
                assert frames.check("flow:request") == []
                _window(frames, into, "flows-edit-no-right")
                if (width, scheme) == FRAMES_EACH[0]:         # the board marks: each map's line, Add a field off
                    marks = _marks(frames)
                    assert marks.locator("[data-marks-from=host]").inner_text() == TEAM_LINE.format("host") + " · no fields"
                    assert marks.get_by_label("Add a field that marks a host-session item").is_disabled()
                    assert marks.get_by_label("Add a field that marks a ship").is_disabled()
                continue
            budget.get_by_label("Run budget").fill("10")
            _diff_open(budget)
            assert frames.check("flow:request") == []
            _window(frames, into, "flows-edit-budget")
            merge = _flows_phase(frames, "merge")
            merge.get_by_role("button", name="Change whose word").click()
            who = merge.locator("[data-setting='playbooks.yml playbooks.change.phases.5.who.C']")
            who.locator("[data-setting-layers]").wait_for()
            who.get_by_label("what users see", exact=True).select_option(label="owner")
            _diff_open(who)
            exit_ = merge.locator("[data-setting='playbooks.yml playbooks.change.phases.5.exit']")
            exit_.locator("[data-setting-layers]").wait_for()
            exit_.get_by_role("button", name="Take go off").click()
            exit_.locator("[data-setting-problem]").wait_for()
            exit_.scroll_into_view_if_needed()
            assert p.evaluate("document.documentElement.scrollWidth") <= width
            _window(frames, into, "flows-edit-whose-word")
            build = _flows_phase(frames, "build")
            p.locator("[data-core=ph-change-build] .adv-h").click()
            p.locator("[data-core=ph-change-build]").get_by_role("button", name="Edit rules").click()
            editor = main.locator("[data-lifecycle]")
            editor.get_by_label("Which kind of work").get_by_role("radio", name="Builds").click()
            editor = main.locator("[data-lifecycle=build]")
            editor.locator("[data-pick-state=in_progress]").click()
            hours = editor.locator("[data-setting='lifecycle.yml build.states.in_progress.timeout_h']")
            hours.locator("[data-setting-layers]").wait_for()
            hours.get_by_label("Hours it may wait").fill("6")
            _diff_open(hours)
            assert p.evaluate("document.documentElement.scrollWidth") <= width
            _window(frames, into, "flows-edit-lifecycle")
            p.locator("[data-core=ph-change-build]").get_by_role("button", name="Done editing").click()
            assert [e for e, _ in frames.errors] == []
        finally:
            p.close()


# The board marks (STK-4291, the STK-3014 row of STK-4075): what marks a ship and what marks a host-session item each
# say where their map comes from, its own layer line (cli/admin.py `layer_line`), whether it holds fields or none, with
# its fields below it. The team's file as the default pack writes it (host empty, ship one field), and the two swapped.
SWAPPED_MARKS = {"playbooks.yml": (policy.DEFAULT_PACK / "playbooks.yml").read_text()
                 .replace("ship: {playbook: rollout}", "ship: {}", 1).replace("host: {}", "host: {host_session: ['true']}", 1)}
TEAM_LINE = "team · playbooks.yml · marks.{} · this one counts"


def _marks(frames):
    p = frames.page
    p.get_by_role("button", name="The request template").click()
    marks = p.locator("[data-core=fl-marks]")
    marks.locator(".adv-h").first.click()
    for which in ("ship", "host"):
        marks.locator(f"[data-marks-from={which}]").wait_for()
    return marks


@pytest.mark.parametrize("scenario_files", [{}, SWAPPED_MARKS], ids=["as-the-pack-writes-it", "swapped"])
@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True, ids=["rules-on"])
def test_the_board_marks_name_each_maps_layer_with_fields_or_none(scenario, scenario_files, browser, tmp_path):
    """Each map's layer line holds with no field: 'no fields' says it, and Add a field stays under it; with a field the
    line names no count, and the field's setting is below it. Framed at 400 and 1280 px, light and dark, where the
    default pack's file stands (`flows-marks-...`)."""
    swapped = bool(scenario_files)
    empty, full = ("ship", "host") if swapped else ("host", "ship")
    into = _shots(tmp_path)
    for width, scheme in (FRAMES_EACH[:1] if swapped else FRAMES_EACH):
        frames = _Frames(scenario, browser, width, scheme, into)
        p = frames.page
        try:
            frames.show("flow:request")
            marks = _marks(frames)
            line = marks.locator(f"[data-marks-from={empty}]")
            assert line.inner_text() == TEAM_LINE.format(empty) + " · no fields"
            assert line.get_attribute("data-counts") == "team"
            assert marks.locator(f"[data-setting^='playbooks.yml marks.{empty}.']").count() == 0
            label = "ship" if empty == "ship" else "host-session item"
            assert marks.get_by_label(f"Add a field that marks a {label}").is_enabled()
            assert marks.locator(f"[data-marks-from={full}]").inner_text() == TEAM_LINE.format(full)
            field = "host_session" if swapped else "playbook"
            marks.locator(f"[data-setting='playbooks.yml marks.{full}.{field}'] [data-setting-layers]").wait_for()
            line.scroll_into_view_if_needed()
            assert p.evaluate("document.documentElement.scrollWidth") <= width
            assert frames.check("flow:request") == []
            if not swapped:
                _window(frames, into, "flows-marks")
        finally:
            p.close()


# The `*` row of whose word: every setting asks its words for an unset value (shell.js `setting`, `says(null)`), the
# `*` row's too, so it says what an unset `*` means in its own words, never "* work reads every other class's line".
# A file whose `who` names each class and no `*` shows them.
WHO_EACH = "not set: only the classes named below have a word. The check refuses a class with none."


def each_class(text: str) -> str:
    """playbooks.yml with change's merge and the first stage naming each class and no `*`."""
    return (text.replace('        who: {"*": go, D: alone, E: alone}', "        who: {A: go, B: go, C: go, D: alone, E: alone}")
            .replace('\n      who: {"*": owner}', "\n      who: {A: owner, B: owner, C: owner, D: owner, E: owner}", 1))


def test_the_whose_word_star_row_says_what_unset_means(server, repo, browser):
    (repo / ".mandately" / "playbooks.yml").write_text(each_class((policy.DEFAULT_PACK / "playbooks.yml").read_text()))
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_view(page, server.url, "flow:request", token="t0ken")
        page.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="merge").click()
        detail = page.locator("[data-phase=merge]")
        detail.get_by_role("button", name="Change whose word").click()
        star = detail.locator("[data-setting='playbooks.yml playbooks.change.phases.5.who.*']")
        star.locator("[data-setting-layers]").wait_for()
        assert star.locator("[data-setting-unset]").inner_text() == WHO_EACH
        c = detail.locator("[data-setting='playbooks.yml playbooks.change.phases.5.who.C']")
        c.locator("[data-setting-layers]").wait_for()
        assert c.locator("[data-setting-unset]").count() == 0                       # C names its own: set
        assert page.locator("[data-main] p.status.bad").count() == 0 and errors == []
    finally:
        page.close()



# --- selection.yml edited in place (STK-4067, outcome 2's item 5) ---------------------------------------------------
# Each table one setting whose field is the rules field (cli/admin.py `_rules`), each value of `params` and `order` a
# setting under its table: the line each change makes on the file as written, and the stack's check of it (`/api/where`,
# `/api/setting`). The operating team's own rules (`private_pack`) hold the control plane's tables, and skip where absent.
LOOP = [{"when": ["tripped", "not reset"], "then": "stopped", "why": "The breaker stands: nobody is woken on this issue "
         "until a person speaks on it or something else happens to it"},
        {"when": ["over_line"], "then": "trip", "why": "Started too often on one issue in a short time: a wake that loops "
         "spends runs and finishes nothing"},
        {"when": [], "then": "act", "why": "The rest wakes as its rule says"}]
LOOP_LINES = ['  - {when: [tripped, "not reset"], then: stopped,',
              '     why: "The breaker stands: nobody is woken on this issue until a person speaks on it or something '
              'else happens to it"}',
              "  - {when: [over_line], then: trip,",
              '     why: "Started too often on one issue in a short time: a wake that loops spends runs and finishes '
              'nothing"}']


def _sel_team(tmp_path, own: bool = False) -> admin.Admin:
    """A team whose rules are the default pack's, with the operating team's own selection.yml where asked."""
    shutil.copytree(policy.DEFAULT_PACK, tmp_path / ".mandately")
    if own:
        shutil.copy(private_pack() / "selection.yml", tmp_path / ".mandately" / "selection.yml")
    return admin.Admin(tmp_path)


def _sel_set(a: admin.Admin, key, value) -> dict:
    """What the page asks the stack for a field's change: where it is, then its lines and the check."""
    w = a.where("selection.yml", key)
    return a.setting({"file": "selection.yml", "hash": w["hash"], "key": w["key"], "value": value})


def test_each_selection_table_is_one_rules_field_from_the_loaders_lists(tmp_path):
    """Guard 5.5's lists reach the field: each table's facts and verdicts are the loader's (core.selection TABLES and
    OWN), its must-haves the merge check's (`LOCKED`, the control plane's tables only), and its last row catches all;
    the rows of `params.waits_on_no_agent` take terms over the metadata and no catch-all."""
    from mandately.core import schema as core_schema
    from mandately.core import selection
    for name, table in {**selection.TABLES, **selection.OWN}.items():
        c = admin.control("selection.yml", [name], core_schema.at_path("selection.yml", [name]))
        assert c["kind"] == "rules" and c["rule"] == f"selection.yml {name}", name
        assert [f for f, _ in c["facts"]] == list(table["facts"]), name
        assert [v for v, _ in c["verdicts"]] == ([] if table.get("any") else list(table["verdicts"])), name
        assert c["catch_all"] is True and bool(c["locks"]) == (name in selection.TABLES), name
        assert bool(c["terms"]) == (name in selection.READS), name
    assert c["then_says"] and admin.control("selection.yml", ["train_file"], core_schema.at_path(
        "selection.yml", ["train_file"]))["then_says"] == "The verdict the row gives: control, or a board project's name."
    rows = ["params", "waits_on_no_agent", "rows"]
    c = admin.control("selection.yml", rows, core_schema.at_path("selection.yml", rows))
    assert (c["kind"], c["facts"], c["verdicts"], c["catch_all"], c["locks"]) == ("rules", [], [["wait", "wait"]], False, {})
    assert c["terms"] == selection.TERM_PATTERN
    w = _sel_team(tmp_path).where("selection.yml", "loop")
    assert (w["value"], w["line"]) == (LOOP, "team · selection.yml · loop · this one counts")


@pytest.mark.parametrize("change,rows,lines", [
    ("a row's why", [{**LOOP[0], "why": "Stands until a person speaks"}, *LOOP[1:]],
     ["-" + LOOP_LINES[0], "-" + LOOP_LINES[1], "+  - {when: [tripped, not reset], then: stopped, why: Stands until a person speaks}"]),
    ("a row added above the catch-all", [*LOOP[:2], {"when": ["tripped"], "then": "stopped", "why": "A trip stands"}, LOOP[2]],
     ["+  - {when: [tripped], then: stopped, why: A trip stands}"]),
    ("a row moved up", [LOOP[1], LOOP[0], LOOP[2]], ["@@ moves down 2 lines @@", " " + LOOP_LINES[0], " " + LOOP_LINES[1]]),
    ("a row removed", [LOOP[0], LOOP[2]], ["-" + LOOP_LINES[2], "-" + LOOP_LINES[3]]),
], ids=lambda x: x if isinstance(x, str) else "")
def test_a_tables_row_change_add_move_and_remove_make_the_lines_of_that_row_alone(tmp_path, change, rows, lines):
    """A row moved is said once, as the sentence over it says it (STK-4144): its lines under how far it moves, never
    taken out and put in again; any other change is the lines it takes out and puts in."""
    a = _sel_team(tmp_path)
    r = _sel_set(a, "loop", rows)
    assert r["lines"] == lines and (r["ok"], r["problem"]) == (True, None)
    assert r["entry"]["ops"] == [{"op": "set", "key": ["loop"], "value": rows}]       # one entry: one pull request


@pytest.mark.parametrize("after,lines", [
    ("  - b\n  - a\n  - c\n  - d\n", ["@@ moves down 1 line @@", "   - a"]),            # a swap: the earlier one moves down
    ("  - b\n  - c\n  - d\n  - a\n", ["@@ moves down 3 lines @@", "   - a"]),
    ("  - d\n  - a\n  - b\n  - c\n", ["@@ moves up 3 lines @@", "   - d"]),
    ("  - b\n  - a\n  - d\n  - c\n", ["+  - b", "-  - b", "+  - d", "-  - d"]),       # two moves: the rows in a new order
    ("  - a\n  - b\n  - c\n  - e\n", ["-  - d", "+  - e"]),                            # no move: its lines as they are
], ids=["swap", "down", "up", "two moves", "a row changed"])
def test_a_setting_says_one_moved_block_once_and_any_other_change_line_by_line(after, lines):
    assert admin.changed_lines("x:\n  - a\n  - b\n  - c\n  - d\n", "x:\n" + after) == lines


def test_a_table_the_folder_lacks_writes_the_default_packs_file_with_the_change(tmp_path):
    a = _sel_team(tmp_path)
    (tmp_path / ".mandately" / "selection.yml").unlink()
    w = a.where("selection.yml", "loop")
    assert w["line"] == "the default pack · packs/default/selection.yml · loop" and w["value"] == LOOP
    r = _sel_set(a, "loop", [LOOP[1], LOOP[2]])
    assert r["missing"] == "Your folder has no selection.yml: this writes the default pack's with your change."
    assert r["lines"] == ["-" + x for x in LOOP_LINES[:2]] and r["ok"] is True
    assert not (tmp_path / ".mandately" / "selection.yml").exists()                  # nothing is written


def test_a_tables_change_is_refused_in_words_a_fact_no_catch_all_must_haves_and_the_walk(tmp_path):
    """A fact the loader does not know, a table without its catch-all, a verdict that takes a fact the row does not
    hold, a must-have removed or a row put above one, and a table that leaves a class of work stuck (the walk under
    "whether a request still gets through"): each says why, and nothing is written."""
    a = _sel_team(tmp_path, own=True)
    folder = tmp_path / ".mandately"
    text = (folder / "selection.yml").read_text()
    said = lambda key, rows: _sel_set(a, key, rows)["problem"]       # noqa: E731
    assert said("loop", [{"when": ["nope"], "then": "act", "why": "x"}, *LOOP]) == \
        "selection.yml: loop[0].when: facts of loop: tripped, reset, over_line"
    assert said("loop", LOOP[:2]) == ("selection.yml: Loop breaker: its last row names facts, so some work matches no row. "
                                    "Make the last row Otherwise, a row with no facts (`when: []`)")
    klass = yaml.safe_load(text)["class"]
    assert said("class", [{"when": ["due_date"], "then": "rule_class", "why": "x"}, *klass]) == \
        ("selection.yml: Class of service, row 1: its Then, rule_class, gives that fact's value, so the row needs the "
         "fact. Add rule_class to its When, or choose another Then")
    cand = yaml.safe_load(text)["auto_candidate"]
    guard = next(i for i, r in enumerate(cand) if "impact_on_word" in r["when"])
    assert said("auto_candidate", cand[:guard] + cand[guard + 1:]).startswith(
        "selection.yml: Auto-release candidates keeps its must-have rows as they are, and the row ")
    above = [*cand[:guard], {"when": ["backlog"], "then": "skip", "why": "x"}, *cand[guard:]]
    assert said("auto_candidate", above) == \
        (f"selection.yml: Auto-release candidates: a row went above the must-have row \"{cand[guard]['why']}\". "
         "Move it below that row")
    stuck = yaml.safe_load(text)                                      # a team's admit whose catch-all waits
    stuck["admit"] = [{"when": ["expedite"], "then": "admit", "why": "Expedite starts"},
                      {"when": [], "then": "block", "why": "The rest waits"}]
    (folder / "selection.yml").write_text(yaml.safe_dump(stuck, sort_keys=False))
    r = _sel_set(a, "admit", stuck["admit"][1:])
    assert r["ok"] is False and r["problem"].startswith("A request of class ") and \
        r["problem"].endswith("gets stuck at admit: no row in Starts now admits work."), r["problem"]
    assert (folder / "selection.yml").read_text() == yaml.safe_dump(stuck, sort_keys=False)


def test_a_new_row_on_a_table_ending_in_several_must_haves_goes_just_above_the_catch_all(tmp_path):
    """expedite_ask ends in five must-haves and its catch-all. The first row that matches decides, so a new row goes
    directly above the catch-all, below every other must-have, where the check passes it (shell.js `rulesNewAt`); the
    same row above a trailing must-have would decide held work first, and is refused in words."""
    a = _sel_team(tmp_path, own=True)
    rows = yaml.safe_load((tmp_path / ".mandately" / "selection.yml").read_text())["expedite_ask"]
    locked = [selection.locked(r) for r in rows]
    assert locked[-1] and sum(locked[-6:]) == 5 and not locked[-6], locked      # held, person_assigned, two tasks, then all
    new = {"when": ["sub_issue", "released"], "then": "skip", "why": "A released sub-issue asks nothing"}
    r = _sel_set(a, "expedite_ask", [*rows[:-1], new, rows[-1]])
    assert (r["ok"], r["problem"]) == (True, None)
    assert r["lines"] == ["+  - {when: [sub_issue, released], then: skip, why: A released sub-issue asks nothing}"]
    first = locked.index(True, len(rows) - 6)                                   # the first trailing must-have: held
    above = _sel_set(a, "expedite_ask", [*rows[:first], new, *rows[first:]])
    assert above["problem"] == (f"selection.yml: Expedite asks: a row went above the must-have row \"{rows[first]['why']}\". "
                                f"Move it below that row")


@pytest.mark.parametrize("key,value,lines,problem", [
    ("params.wip", 4, ["+  wip: 4"], None),
    ("params.split", "60/50", ["+  split: 60/50"],
     'selection.yml: Product and harness share: 60/50 makes 110, not 100. Write two whole numbers that make 100, '
     'product first, such as 60/40'),
    ("params.windows", [{"days": "weekdays", "from": "09:00", "to": "18:00"}],
     ["+  windows: [{days: weekdays, from: '09:00', to: '18:00'}]"], None),
    ("params.windows", [{"days": "weekdays", "from": "9", "to": "18:00"}],
     ["+  windows: [{days: weekdays, from: '9', to: '18:00'}]"], "selection.yml: params.windows[0]"),
    ("params.widen.compared", 20, ["+  widen:", "+    compared: 20"], None),
    ("params.filing.needs.epic", {"request": ["project", "class"]},
     ["-        request: [project, playbook, class, outcome, consent]", "-        item: [class, outcome, check]",
      "-        item_alone: [class, outcome, consent, check]", "-        before: [consent]",
      "+        request: [project, class]"], None),
], ids=["wip", "split refused", "a window", "a window's time refused", "widen under a block the file lacks", "a template"])
def test_each_value_a_table_reads_is_a_field_with_its_line(tmp_path, key, value, lines, problem):
    a = _sel_team(tmp_path)
    r = _sel_set(a, key, value)
    assert r["lines"] == lines
    assert (r["problem"] or "").startswith(problem or "") and r["ok"] is (problem is None), r["problem"]


def test_the_order_of_a_table_is_a_field_its_keys_moved(tmp_path):
    from mandately.core import selection
    a = _sel_team(tmp_path, own=True)
    w = a.where("selection.yml", "order.admission")
    assert w["control"] == {"kind": "chips", "options": list(selection.ORDER_KEYS["admission"]), "pattern": None}
    moved = [w["value"][1], w["value"][0], *w["value"][2:]]
    r = _sel_set(a, "order.admission", moved)
    assert r["ok"] is True and len(r["lines"]) == 2 and r["lines"][1].startswith(f"+  admission: [{moved[0]}, {moved[1]}")


def test_no_fact_verdict_or_order_key_of_selection_yml_is_titled_by_its_name_again():
    """An open row says what each fact means (STK-4067 review 2, the look on STK-4139): no fact, `not` fact, verdict or
    order key of selection.yml.json is titled by its own name, with spaces for underscores, in any case."""
    from mandately.core import schema as core_schema
    said = lambda s: re.sub(r"\s+", " ", str(s).replace("_", " ")).strip().lower()      # noqa: E731
    echoes, seen = [], 0
    for name, node in core_schema.schema("selection.yml")["properties"].items():
        if name == "order":
            pairs = [(f"order.{k}", n["items"]) for k, n in node["properties"].items()]
        elif node.get("type") == "array" and "when" in ((node.get("items") or {}).get("properties") or {}):
            row = node["items"]["properties"]
            term = row["when"]["items"]
            pairs = [(f"{name}.when", b) for b in term.get("anyOf", [term]) if "enum" in b] + \
                [(f"{name}.then", row["then"])] * ("enum" in row["then"])
        else:
            continue
        for where, e in pairs:
            titles = (e.get("options") or {}).get("enum_titles")
            assert titles and len(titles) == len(e["enum"]), where
            for v, title in zip(e["enum"], titles):
                seen += 1
                if said(title) in (said(v), said(v).replace("not ", "not: ", 1)):
                    echoes.append(f"{where}: {v}")
    assert echoes == [] and seen > 250, (seen, echoes)


def _schema_leaves(node: dict, path: tuple = ()):
    """Every key a schema names that holds a value, a row's part as `[]` and a named entry's as `*`."""
    props = node.get("properties") or {}
    items = node.get("items") if isinstance(node.get("items"), dict) else None
    if props:
        for k, sub in props.items():
            yield from _schema_leaves(sub, (*path, k))
    elif items and (items.get("properties") or {}):
        yield from _schema_leaves(items, (*path, "*" if node.get("x-map") else "[]"))
    else:
        yield path


def test_every_key_of_selection_yml_is_a_field_on_flows_issues_or_files_only():
    from mandately.cli import flows
    from mandately.core import schema as core_schema
    held = [f.key for f in flows.FIELDS]
    left = [".".join(p) for p in _schema_leaves(core_schema.expanded("selection.yml"))
            if not any(p[:len(k)] == k for k in held) and ("selection.yml", ".".join(p)) not in admin.FILES_ONLY]
    assert left == []
    assert {f.view for f in flows.FIELDS} == {"flow:request"}
    assert all(core_schema.at_path("selection.yml", list(f.key)) is not None for f in flows.FIELDS
               if f.file == "selection.yml")


@pytest.fixture
def sel_stack(frame, multica):  # noqa: F811
    """The frame's stack with the operating team's own selection.yml merged on main and a git connection that opens a pull
    request of one file (test_proposals' Forge): `srv.forge.opened` holds what it opened."""
    import threading
    from test_proposals import REPO, Forge
    from test_signin import ENV, sh
    shutil.copy(private_pack() / "selection.yml", frame.rules / "selection.yml")
    sh(frame.rules.parent, "git", "add", ".")
    sh(frame.rules.parent, "git", "commit", "--quiet", "-m", "The operating team's selection rows")
    sh(frame.rules.parent, "git", "push", "--quiet", "origin", "HEAD:main")
    forge, lock, state = Forge(), threading.Lock(), Path(frame.ledger).parent
    srv = admin.serve_team(frame.rules.parent, state / "ui-rules-selection", "127.0.0.1:0",
                           {**ENV, "MULTICA_SERVER_URL": multica.url}, announce=lambda _: None,
                           ledger=lambda: SQLiteLedger(frame.ledger), state=state, git=lambda: (forge, REPO, lock))
    srv.forge, srv.rules = forge, frame.rules
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def test_a_tables_change_opens_as_one_pull_request_of_the_file_with_its_lines(sel_stack):
    from test_signin import call
    srv = sel_stack
    h, _ = sign_in(srv, "tok-bo")
    before = (srv.rules / "selection.yml").read_text()
    _, _, w = call(srv, "GET", "/api/where?file=selection.yml&key=admission", headers=h)
    rows = w["value"]
    free = next(i for i, r in enumerate(rows) if "metadata.host_session is true" in r["when"])
    moved = [*rows[:free], rows[free + 1], rows[free], *rows[free + 2:]]
    moved[-2] = {**moved[-2], "why": "A8: released, nothing before it"}
    _, _, r = call(srv, "POST", "/api/setting", {"file": "selection.yml", "key": ["admission"], "value": moved,
                                                 "hash": w["hash"]}, headers=h)
    assert r["ok"] is True and len(r["lines"]) == 4, r
    status, _, pr = call(srv, "POST", "/api/pull-request", {"files": [r["entry"]], "title": "selection.yml admission",
                                                            "from": "setting", "notes": ["Admission: two rows."]}, h)
    assert status == 200 and pr["title"] == "Rules: selection.yml admission", pr
    assert len(srv.forge.opened) == 1 and srv.forge.opened[0]["path"] == ".mandately/selection.yml"
    opened = yaml.safe_load(srv.forge.opened[0]["text"])
    assert opened["admission"] == moved and {k: v for k, v in opened.items() if k != "admission"} == \
        {k: v for k, v in yaml.safe_load(before).items() if k != "admission"}
    assert (srv.rules / "selection.yml").read_text() == before                 # nothing written on the server


SEL_SHOTS = ("read-only", "editing", "released", "a-row-open", "moved", "refused", "opened", "no-right")


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")])
def test_selection_tables_in_place_read_only_edited_refused_opened_and_no_right(sel_stack, browser, tmp_path, width,
                                                                                scheme):
    """Flows > Issues, Advanced, at plan: Admission read-only until Edit rules, its must-haves locked and its host-session
    rows named; then a row moved, a row open for a change, the check's refusal, its pull request, and a person with no
    right. Each state framed at 400 and 1280 px, light and dark (MAND_SHOTS_DIR for the issue)."""
    import os
    shots = Path(os.environ.get("MAND_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    srv = sel_stack
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def shot(name, el=None):
        assert page.evaluate("document.documentElement.scrollWidth") <= width, name
        element_frame(page, el or page.locator("[data-core=ph-change-plan]"),
                      shots / f"flows-selection-{name}-{width}-{scheme}.png")

    def opened(token):
        page.goto(srv.url)
        page.fill("#mand-token", token)
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        page.goto(srv.url.rstrip("/") + address("flow:request"))
        page.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="plan").first.click()
        page.locator("[data-core=ph-change-plan] .adv-h").click()
        table = page.locator("[data-setting='selection.yml admission']")
        table.locator("[data-setting-layers]").wait_for()
        return table
    try:
        table = opened("tok-bo")
        assert table.locator("[data-setting-off=shut]").inner_text() == "Read-only. Edit rules opens it for a change."
        assert table.locator(".rules-f button").count() == 0                       # read-only: no control at all
        rules = table.locator("tr[data-row] [data-rule]").all_text_contents()
        assert rules[:2] == ["selection.yml admission[0]", "selection.yml admission[1]"]
        locked = table.locator("tr.locked [data-must-have]")
        assert locked.count() == 3 and locked.first.get_attribute("title") == "A task for a person is never an agent's."
        host = table.locator("tr[data-host-session]")
        assert host.count() == 1 and host.locator("[data-host-badge]").inner_text() == "Host-session work"
        assert table.locator("[data-setting-layers] [data-counts]").inner_text() == "team · selection.yml · 11 rows · this one counts"
        assert page.locator("[data-core] [data-sel=admission] [data-setting='selection.yml order.admission']").count() == 1
        shot("read-only")
        page.get_by_role("button", name="Edit rules").click()
        table = page.locator("[data-setting='selection.yml admission']")
        table.locator("[data-setting-layers]").wait_for()
        assert table.locator("tr.locked button").count() == 0                     # a must-have has no controls
        assert table.locator("tr[data-row='0'] [data-must-have]").count() == 1
        shot("editing")
        # at 400 px the rows stack in their box, each as tall as its text, and Work that counts as released has one
        # field a line, none past the row's edge (STK-4144)
        assert table.locator(".rules-f .table").evaluate("e => e.scrollWidth <= e.clientWidth")
        tall = table.locator("tr[data-row]").evaluate_all("""els => els.filter((r) => {
            const s = getComputedStyle(r), cells = [...r.children].reduce((n, c) => n + c.getBoundingClientRect().height, 0);
            return r.getBoundingClientRect().height > (s.display === 'grid' ? cells + 5 * parseFloat(s.rowGap || '0') : 0)
              + parseFloat(s.paddingTop) + parseFloat(s.paddingBottom) + 2; }).length""")
        assert width > 400 or tall == 0
        released = page.locator("[data-setting='selection.yml params.unasked']")
        released.locator("[data-setting-rows-r]").first.wait_for()
        fields = released.locator("[data-setting-rows-r] .setting-c").evaluate_all(
            "els => els.map((e) => { const r = e.getBoundingClientRect(); return [Math.round(r.top), r.right]; })")
        edge = released.evaluate("e => e.getBoundingClientRect().right")
        assert all(right <= edge for _, right in fields), (fields, edge)
        assert width > 400 or len({top for top, _ in fields}) == len(fields), fields
        shot("released", released)
        table.get_by_role("button", name="Change: A4: not released").click()
        edit = table.locator("[data-rules-edit='4']")
        assert edit.locator("[data-fact=released]").get_by_role("radio", name="Not").get_attribute("aria-checked") == "true"
        assert edit.locator("[data-fact=holder_self] .hint").inner_text().strip() == "It is the work its own release names"
        shot("a-row-open", table)
        edit.get_by_role("button", name="Cancel").click()
        table.get_by_role("button", name="Move down: A2: host-session work waits in its queue for a session").click()
        table.locator("[data-setting-change] .diff").wait_for()
        assert table.locator("[data-setting-says]").inner_text() == ('Admission: the row "A2: host-session work waits in '
                                                                     'its queue for a session" moves below "A3: a train is the shipper\'s".')
        assert table.locator("[data-setting-change] .diff").evaluate("e => e.scrollWidth <= e.clientWidth")
        shot("moved", table)
        table.locator("[data-setting-open]").click()
        table.get_by_role("button", name="Open the pull request").click()
        table.locator("[data-pr-opened]").wait_for()
        assert table.locator("[data-setting-opened]").inner_text().startswith("Opened wexby/rules#1. Admission: the row")
        shot("opened", table)
        assert len(srv.forge.opened) == 1
        page.get_by_label("plan: which table").get_by_role("radio", name="Its class").click()
        klass = page.locator("[data-setting='selection.yml class']")
        klass.locator("[data-setting-layers]").wait_for()
        klass.locator("[data-rules-add]").click()
        add = klass.locator("[data-rules-edit=new]")
        add.locator("[data-rules-done]").click()
        assert add.locator("[data-rules-problem]").inner_text() == "Say why, in one sentence."
        add.locator("[data-fact=due_date]").get_by_role("radio", name="Yes").click()
        add.get_by_label("Then").select_option("rule_class")
        add.get_by_label("Why").fill("A dated request reads its rule's class")
        add.locator("[data-rules-done]").click()
        klass.locator("[data-setting-problem]").wait_for()
        assert klass.locator("[data-setting-problem]").inner_text().startswith(
            "The check refuses it: selection.yml: Class of service, row ")
        assert klass.locator("[data-setting-open]").is_disabled()
        while page.locator(".toast").count():                              # the opened toast covers the refusal's end
            page.locator(".toast button[aria-label=Close]").first.dispatch_event("click")
            page.wait_for_timeout(300)
        shot("refused", klass)
        page.close()
        page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
        page.on("pageerror", lambda e: errors.append(str(e)))
        table = opened("tok-cara")                                                  # no right: off, naming who may
        page.get_by_role("button", name="Edit rules").wait_for()
        assert page.get_by_role("button", name="Edit rules").is_disabled()
        assert table.locator(".rules-f button").count() == 0
        assert table.locator("[data-setting-off=no-right] [data-may-who]").inner_text() == \
            "Only ann@wexby.test or Bo Lind can change settings."
        shot("no-right")
        assert errors == []
    finally:
        page.close()


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")])
def test_guard_5_16_a_key_no_loader_reads_is_refused_in_the_settings_problem_line(sel_stack, browser, tmp_path, width,
                                                                                  scheme, monkeypatch):
    """Guard 5.16 on the page: selection.yml `order.auto_candidates`, changed at release with the read set before
    STK-4357 (no loader read it then; core.delegation `candidates` does since): the Setting's problem line says so and
    its pull request stays off. Framed at 400 and 1280 px, light and dark (MAND_SHOTS_DIR for the issue)."""
    import os
    before = {f: frozenset(k for k in keys if k[:2] != ("order", "auto_candidates"))
              for f, keys in admin.loader_keys().items()}
    monkeypatch.setattr(admin, "loader_keys", lambda: before)
    shots = Path(os.environ.get("MAND_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    srv = sel_stack
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(srv.url)
        page.fill("#mand-token", "tok-bo")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        page.goto(srv.url.rstrip("/") + address("flow:request"))
        page.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="release").first.click()
        page.locator("[data-core=ph-change-release] .adv-h").click()
        page.get_by_label("release: which table").get_by_role("radio", name="Who it may propose").click()
        page.get_by_role("button", name="Edit rules").click()
        field = page.locator("[data-setting='selection.yml order.auto_candidates']")
        field.locator("[data-setting-layers]").wait_for()
        field.get_by_role("button", name="Take oldest off").click()
        field.locator("[data-setting-problem]").wait_for()
        assert field.locator("[data-setting-problem]").inner_text() == (
            "The check refuses it: No loader reads selection.yml order.auto_candidates yet, so it would change nothing. "
            "Leave it out.")
        assert field.locator("[data-setting-open]").is_disabled()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        field.screenshot(path=str(shots / f"guard-5-16-refused-{width}-{scheme}.png"))
        assert srv.forge.opened == [] and errors == []
    finally:
        page.close()


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")])
def test_add_a_row_in_the_browser_puts_it_just_above_the_catch_all_where_the_check_passes_it(sel_stack, browser, tmp_path,
                                                                                         width, scheme):
    """expedite_ask ends in five must-haves and Otherwise: + Add a row puts the new row between them and Otherwise,
    and the check passes the table (STK-4067 review 1). Framed at 400 and 1280 px, light and dark: the new row open,
    each fact with its meaning (review 2), and the row in place with its hint."""
    import os
    shots = Path(os.environ.get("MAND_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)

    def shot(name, el):
        assert page.evaluate("document.documentElement.scrollWidth") <= width, name
        element_frame(page, el, shots / f"flows-selection-{name}-{width}-{scheme}.png")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(sel_stack.url)
        page.fill("#mand-token", "tok-bo")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        page.goto(sel_stack.url.rstrip("/") + address("flow:request"))
        page.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="release").first.click()
        page.locator("[data-core=ph-change-release] .adv-h").click()
        page.get_by_role("button", name="Edit rules").click()
        page.get_by_label("release: which table").get_by_role("radio", name="Expedite").click()
        table = page.locator("[data-setting='selection.yml expedite_ask']")
        table.locator("[data-setting-layers]").wait_for()
        n = table.locator("tr[data-row]").count()
        assert table.locator("tr.locked").count() == 6
        assert "just above Otherwise, below every other must-have" in table.locator(".rules-f > .row .hint").inner_text()
        table.locator("[data-rules-add]").click()
        add = table.locator("[data-rules-edit=new]")
        add.locator("[data-fact=sub_issue]").get_by_role("radio", name="Yes").click()
        add.get_by_label("Why").fill("A sub-issue asks nothing")
        add.get_by_label("Then").select_option("skip")
        assert add.locator("[data-fact=sub_issue] .hint").inner_text().strip() == "It is a sub-issue"
        assert "skip: Skip" not in add.get_by_label("Then").inner_text()
        shot("add-open", add)
        add.locator("[data-rules-done]").click()
        table.locator("[data-setting-change] .diff").wait_for()
        shot("added", table)
        rows = table.locator("tr[data-row]")
        assert rows.count() == n + 1
        assert rows.nth(n - 1).locator("td").nth(3).inner_text().startswith("A sub-issue asks nothing")
        assert rows.nth(n).locator("td").nth(1).inner_text() == "Otherwise"
        assert table.locator("[data-setting-problem]").count() == 0 and table.locator("[data-setting-open]").is_enabled()
        assert table.locator("[data-setting-says]").inner_text() == f'Expedite asks: a new row {n}, "A sub-issue asks nothing".'
        assert errors == []
    finally:
        page.close()
