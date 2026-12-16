"""Flows > Projects (ui/src/screens/stages/, cli/stages.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import pytest

from stack_page import (_Frames, _listed, _shots, _slug, made_weeks, on_laptop, open_view, repo,  # noqa: F401
                        scenario, scenario_files, server)
from mandately.core import policy
from test_signin import multica  # noqa: F401 - fixtures

PLACES = {"area:flows-projects": ("Flows", "Projects", 10)}
FRAMED = {"area:flows-projects": ("Flows (each)", _listed("Flows (each)"))}
FRAMED_AT = {"area:flows-projects": 90}


# --- Flows > Projects (STK-3721, the canvas's AppFlowsProjects; UI7, UI8, UI9, UI25, UI30) ----------------------------
# The stages every project moves through, read-only, in each scenario the inventory lists for "Flows (each)": every field
# says where its value comes from, every row its rule, nothing is a field until Edit rules opens them in place (below),
# and the file itself opens in Files.
FLOWS_SEEN = [s for s in _listed("Flows (each)") if s != "Signed out"]


@pytest.mark.parametrize("scenario", FLOWS_SEEN, indirect=True, ids=[_slug(s) for s in FLOWS_SEEN])
def test_flows_projects_says_where_each_value_comes_from_and_edits_nothing(scenario, browser, tmp_path):
    frames = _Frames(scenario, browser, 1280, "light", [tmp_path])
    p = frames.page
    try:
        frames.show("area:flows-projects")
        assert frames.check("area:flows-projects") == []
        main = p.locator("[data-main]")
        path = p.get_by_role("tablist", name="A project's stages")
        assert path.locator(".pstep-n").all_inner_texts() == ["New development", "Business as usual", "Retire"]
        assert path.locator(".pstep-s").all_inner_texts() == ["ends on live", "ends on retire", "the end"]
        on_laptop(scenario, p)                  # the one line a laptop changes (UI35)
        assert path.locator(".pstep-e").count() == 3                      # the projects at each now, on the stack
        froms = main.locator("[data-from]").all_inner_texts()
        assert froms[:2] == ["team · playbooks.yml · projects.stages[0].exit", "team · playbooks.yml · projects.stages[0].who.*"]
        assert "team · playbooks.yml · projects.stages[0].turns_on" in froms
        assert "team · playbooks.yml · projects.stages[0].stay, not set" in froms
        assert main.locator("[data-whose] .fp-who").count() == 1                 # one line: every class reads `who.*`
        assert main.locator("[data-whose] .fp-who-l .hint").inner_text() == (
            "Every class: Ann Smith")                    # the names a sign-in gave
        assert main.locator("[data-whose] [data-is=person]").count() == 1        # the owner's circle
        assert {"core/checks.py projects.started", "core/projects.py projects.moved"} <= set(
            main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        assert main.locator("input, select, textarea").count() == 0
        offers = main.locator("[data-milestones=new_development]")          # the default pack offers none
        assert offers.locator("[data-offers-none]").inner_text() == "None: a person names each milestone on Projects."
        assert offers.locator("[data-rule='playbooks.yml projects.stages[].milestones']").count() == 1
        off = main.locator("[data-elsewhere]")                  # the made week's projects are at `build` (STK-3975)
        if scenario.name not in ("First run", "Nothing needs you"):    # a laptop draws its stack's (UI35)
            assert off.get_attribute("data-elsewhere").split() == ["build"]
            assert " at build, a stage your playbooks.yml does not name." in off.inner_text()
        ev = main.locator("[data-stage-evidence=new_development]")
        assert ev.locator("[data-ev]").all_inner_texts()[1].startswith("Median in stage ")
        assert main.locator("[data-as-of]").count() >= 1
        main.get_by_role("radio", name="What users see (C)").click()           # one class: whose word, in one line
        says = main.locator("[data-class-says]").inner_text()
        assert says.startswith("What users see (C): New development ends when ") and says.endswith(" says live.")
        path.locator(".pstep").last.click()
        assert main.locator("[data-ends]").inner_text() == "The last stage: a project ends here, so no word ends it."
        assert main.locator("[data-stay]").count() == 0
        main.locator("[data-core=fp-stages] .adv-h").click()
        body = main.locator("[data-core=fp-stages] .adv-b")
        assert body.locator("td.key").all_inner_texts() == ["new_development", "business_as_usual", "retire"]
        if scenario.name == "No right":                                         # she changes nothing (STK-3975)
            assert body.locator("[data-fp-edit]").is_disabled() and main.locator("[data-fp-edit]").first.is_disabled()
            assert main.locator("[data-read-only]").all_inner_texts() == [
                "You hold no right in people.yml, so this page is read-only for you."]
        body.locator("[data-edit-file='playbooks.yml']").click()               # the file itself, in Files
        p.wait_for_url("**/settings/files/playbooks.yml*")
        assert [e for e, _ in frames.errors] == []
    finally:
        p.close()


# --- edited in place (STK-4066): Edit rules opens a stage's exit words, whose word by class, what it turns on and how long
# a project may stay, each a setting; its change opens as a pull request of playbooks.yml (tests/screens/test_flows.py
# holds each field's line and the refusals). Framed at 400 and 1280 px, light and dark, with a field's diff open, a
# change the check refuses, and a person with no right.
@pytest.mark.parametrize("scenario", ["Rules on", "No right"], indirect=True, ids=["rules-on", "no-right"])
def test_flows_projects_edits_a_stage_in_place_framed_at_both_widths_light_and_dark(scenario, browser, tmp_path):
    into = _shots(tmp_path)
    for width, scheme in [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")]:
        frames = _Frames(scenario, browser, width, scheme, into)
        p = frames.page

        def window(name):
            assert p.evaluate("document.documentElement.scrollWidth") <= width, name
            shot = p.screenshot()
            for folder in into:
                (folder / f"{name}-{_slug(scenario.name)}-{width}-{scheme}.png").write_bytes(shot)
        try:
            frames.show("area:flows-projects")
            main = p.locator("[data-main]")
            edit = main.locator(".csw-row [data-fp-edit]")
            if scenario.name == "No right":
                assert edit.is_disabled() and main.locator("[data-setting]").count() == 0
                window("projects-edit-no-right")
                continue
            edit.click()
            assert edit.inner_text() == "Done editing"
            stay = main.locator("[data-setting='playbooks.yml projects.stages.0.stay']")
            stay.locator("[data-setting-layers]").wait_for()
            assert stay.locator("[data-setting-unset]").inner_text() == \
                "not set: a project may stay at New development as long as it needs."
            stay.get_by_label("Days it may stay").fill("21")
            stay.locator("[data-setting-change] .diff").wait_for()
            assert stay.locator(".diff").inner_text().strip().endswith("+      stay: 21")
            assert stay.locator("[data-setting-says]").inner_text() == \
                "After 21 days at New development, whoever ends it is asked to move the project on."
            stay.locator("[data-setting-change]").scroll_into_view_if_needed()
            assert frames.check("area:flows-projects") == []
            window("projects-edit-stay")
            whose = main.locator("[data-setting='playbooks.yml projects.stages.0.who.*']")
            whose.locator("[data-setting-layers]").wait_for()
            assert main.locator("[data-setting^='playbooks.yml projects.stages.0.who.']").count() == 6   # * and A to E
            exit_ = main.locator("[data-setting='playbooks.yml projects.stages.0.exit']")
            exit_.get_by_role("button", name="Take live off").click()               # its who stays: refused, in words
            exit_.locator("[data-setting-problem]").wait_for()
            assert exit_.locator("[data-setting-problem]").inner_text().replace("`", "") == ("The check refuses it: "
                "playbooks.yml: projects.stages[0].who names who says the stage's exit words, and it has no exit")
            assert exit_.locator("[data-setting-open]").is_disabled()
            exit_.scroll_into_view_if_needed()
            window("projects-edit-refused")
            p.get_by_role("tablist", name="A project's stages").locator(".pstep").last.click()      # the last stage
            assert main.locator("[data-setting='playbooks.yml projects.stages.2.stay']").count() == 0
            assert main.locator("[data-setting='playbooks.yml projects.stages.2.turns_on']").count() == 1
            assert [e for e, _ in frames.errors] == []
        finally:
            p.close()


def test_a_stages_whose_word_star_row_says_what_unset_means(server, repo, browser):
    """The `*` row of a stage's whose word, unset where `who` names each class: its own words (an unset `*` asked the
    class `*` for its name and drew "Cannot read properties of undefined" on every stage, STK-4066's review)."""
    text = (policy.DEFAULT_PACK / "playbooks.yml").read_text()     # the first stage names each class and no `*`
    (repo / ".mandately" / "playbooks.yml").write_text(
        text.replace('\n      who: {"*": owner}', "\n      who: {A: owner, B: owner, C: owner, D: owner, E: owner}", 1))
    page = browser.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_view(page, server.url, "area:flows-projects", token="t0ken")
        main = page.locator("[data-main]")
        main.locator(".csw-row [data-fp-edit]").click()
        star = main.locator("[data-setting='playbooks.yml projects.stages.0.who.*']")
        star.locator("[data-setting-layers]").wait_for()
        assert star.locator("[data-setting-unset]").inner_text() == \
            "not set: only the classes named below have a word. The check refuses a class with none."
        b = main.locator("[data-setting='playbooks.yml projects.stages.0.who.B']")
        b.locator("[data-setting-layers]").wait_for()
        assert b.locator("[data-setting-unset]").count() == 0
        assert main.locator("p.status.bad").count() == 0 and errors == []
    finally:
        page.close()
