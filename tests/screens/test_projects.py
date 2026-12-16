"""Now > Projects (ui/src/screens/projects/, cli/projects.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import datetime

import pytest

from mandately.core import policy
from mandately.core.ledger import SQLiteLedger
from stack_page import (OWNER, SCHEMES, WIDTHS, _Frames, _history_pass, _listed, _shots, _slug,  # noqa: F401 - fixtures
                        made_weeks, projects_board, scenario, scenario_files)
from screens.held import say_under_a_read
from test_projects import APP, pol, stack  # noqa: F401 - the stack over a list changed on the board, its ask open
from test_signin import _signed_in, _view, call, current, multica, repo, sign_in  # noqa: F401 - fixtures

PLACES = {"area:projects": ("Now", "Projects", 30)}
# a project picked opens its own page, at its own address, a frame of its own
FRAMED = {"area:projects": ("Projects", _listed("Projects")),
          "area:projects:Growth": ("Projects", _listed("Projects"))}
FRAMED_AT = {"area:projects": 40, "area:projects:Growth": 41}


# --- Now > Projects (STK-3716, the canvas's AppProjects; UI6, UI7, UI25) ------------------------------------------------
# The screen over a ledger holding the project App, whose block names an inventory, its five outcome items each on a path
# of its own and its epic WX-701 mapped with one blank cell (tests/test_reads.py `make_matrix`), read by a watch pass
# just now, in each of the board's four scenarios: In work (Ann, the owner), No project yet (a ledger the watch has read
# no block on), A stage with no exit (the rules' new development has none) and Read only (Cara, who holds no right).
PROJECT_SCENARIOS = ("In work", "No project yet", "A stage with no exit", "Read only")
# Each outcome item's path (`[data-path]`, overview.tsx `ItemRow`), as the project board words it, its rows grouped by
# state: no path first, then in work, waiting and done (overview.tsx `GROUPS`).
PROJECT_PATHS = ["No open or done issue serves it. A request that names this item gives it a path.",
                 "Served by WX-704", "Served by WX-705. It waits on WX-704 to close.", "Served by WX-702", "Served by WX-703"]


def _projects(srv, token="tok-ann") -> dict:
    status, _, data = current(srv, "/api/projects", headers=sign_in(srv, token)[0])
    assert status == 200, data
    return data


@pytest.mark.parametrize("projects_board", PROJECT_SCENARIOS, indirect=True)
def test_projects_reads_each_board_scenario_with_the_rule_and_file_on_every_row(projects_board):
    data = _projects(projects_board, projects_board.token)
    assert data["read"] and datetime.datetime.fromisoformat(data["as_of"])
    rules = [data["rules"][k] for k in ("stages", "moved", "item", "matrix", "burnup", "change")]
    assert all(r["file"] and r["key"] for r in [*rules, *data["rules"]["checks"].values()])
    if projects_board.name == "No project yet":
        assert data["projects"] == []
        return
    (app,) = data["projects"]
    assert "matrices" not in app                    # a project's Progress, a read of its own (STK-5472)
    h = sign_in(projects_board, projects_board.token)[0]
    (m,) = call(projects_board, "GET", f"/api/project-progress?name={app['name']}", headers=h)[2]["matrices"]
    assert (m["request"], m["full"], m["gaps"]) == ("WX-701", False, ["1 blank cell: `screen Inbox`: docs"])
    assert len(app["burnup"]["weeks"]) == 5 and app["burnup"]["rule"]["file"] == "core/outcomes.py"
    if projects_board.name == "A stage with no exit":
        assert app["move"] is None and app["stuck"] == "`new development` has no `exit`, so nothing moves it on"
    else:
        # who may say it: Ann by name once she signed in, else by her people.yml id (cli/projects.py `renamed`)
        signed = projects_board.token == "tok-ann"
        assert app["move"]["words"] == ["live"] and app["move"]["holders"] == ["Ann Smith" if signed else OWNER]
        assert app["move"]["may"] is (projects_board.name == "In work")
    assert data["change"]["may"] is (projects_board.name != "Read only")


def test_a_move_is_kept_as_the_person_refused_for_one_without_the_right_and_recorded_on_the_next_pass(projects_board):
    """Cara's `live` is refused, naming whose word it is, and keeps nothing; Ann's is kept on the ledger as her, shows
    at once as waiting on the screen asked after it, and the watch's next pass records the move as her word
    (`projects.moved`)."""
    from mandately.core import projects as core_projects
    cara = sign_in(projects_board, "tok-cara")[0]
    status, _, refused = call(projects_board, "POST", "/api/project", {"project": "App", "word": "live"}, headers=cara)
    assert status == 403 and refused["error"] == ("For class C work, new development ends on the word of the owner, "
                                                  "and you are not. ann@wexby.test may say it. Nothing was recorded.")
    before = _projects(projects_board)
    h = sign_in(projects_board, "tok-ann")[0]
    status, _, said = call(projects_board, "POST", "/api/project", {"project": "App", "word": "live"}, headers=h)
    assert status == 200 and (said["by"], said["move"]) == (OWNER, ["new_development", "business_as_usual"])
    status, _, after = call(projects_board, "GET", "/api/projects", headers=h)  # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"]
    assert [w["word"] for w in after["projects"][0]["waiting"]] == ["live"]
    _history_pass(projects_board)
    led = SQLiteLedger(projects_board.ledger)
    try:
        moved = [t for t in led.transitions("project:App") if t.rule.partition("@")[0] == core_projects.MOVED]
        assert [(t.actor, t.actor_type, t.from_state, t.to_state) for t in moved] == [
            (OWNER, "person", "new_development", "business_as_usual")]
        assert core_projects.waiting(led) == []
    finally:
        led.db.close()
    # Change the milestones (STK-3822), the same way: Cara's refused, nothing kept; Ann's kept as her word, waiting
    given = ["Refunds live: WX-701; done when support uses it on 10 orders"]
    status, _, refused = call(projects_board, "POST", "/api/project", {"project": APP, "milestones": given}, headers=cara)
    assert status == 403 and refused["error"].endswith("Nothing was recorded.")
    status, _, said = call(projects_board, "POST", "/api/project", {"project": APP, "milestones": given}, headers=h)
    assert status == 200 and said["milestones"] == [["Refunds live", ["WX-701"], "support uses it on 10 orders"]]
    status, _, after = call(projects_board, "GET", "/api/projects", headers=h)
    assert [w["milestones"] for w in after["projects"][0]["waiting"]] == [said["milestones"]]


PROJECTS_SEEN = {  # what each board scenario shows on top, by its element and the words it holds
    "In work": ("[data-matrix=WX-701] [data-matrix-says]", "Not full: 1 blank cell: screen Inbox: docs"),
    "No project yet": ("[data-projects-none]", "No project yet."),
    "A stage with no exit": ("[data-stuck]", "A stage with no exit: nothing moves it on. new development has no exit, "
                                             "so nothing moves it on."),
    "Read only": ("[data-read-only]", "You may change nothing here: the outcome list and the zoom need the release right, "
                                      "and a move needs the word its stage names."),
}


@pytest.mark.parametrize("projects_board", PROJECT_SCENARIOS, indirect=True)
def test_projects_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(projects_board, browser, tmp_path):
    """Each scenario of AppProjects, framed at both widths and schemes as the headless check frames a screen: what it
    shows on top, the matrix as a grid with its blank cell, App's two milestones with their requests, the graph with WX-705 a
    column after WX-704, which it waits on, Change the milestones on for a person with `release`, a
    rule with its file on every item and check, each item's path line as the canvas words it, outcome items over time
    rising, no watch banner (a pass read the board), its "as of", no console error and no sideways scroll. The frames are
    `area-projects-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set in that folder too."""
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(projects_board, browser, width, scheme, into)
            view = "area:projects" if projects_board.name == "No project yet" else f"area:projects:{APP}"   # its page
            try:
                frames.show(view)
                p = frames.page
                where, says = PROJECTS_SEEN[projects_board.name]
                if where.startswith("[data-matrix"):                   # the matrix is on the project's Progress tab
                    _on_tab(frames, "progress")
                shown = " ".join(p.locator(where).first.inner_text().replace("`", "").split())
                assert shown.startswith(says), (where, shown)
                assert p.locator("[data-banner=watch]").count() == 0
                if projects_board.name == "No project yet":
                    _framed(frames, view, "area-projects", wrong)
                    continue
                # Overview: the stages with their move, the outcome list with each item's path and phases
                _on_tab(frames, "overview")
                items = p.locator("[data-outcomes] [data-item]")
                assert items.evaluate_all("els => els.map((e) => e.dataset.state)") == [
                    "no path", "in work", "waiting", "true", "true"]
                assert [g.get_attribute("data-item-group") for g in p.locator("[data-item-group]").all()] == [
                    "no path", "in work", "waiting", "true"]
                _open_items(p)                                       # each item's path, phases and rule open under it
                assert items.locator("[data-path]").all_inner_texts() == PROJECT_PATHS
                assert p.locator("[data-outcomes] [data-item] .from").count() == 5
                move = p.locator("[data-move-ask=business_as_usual]")
                if projects_board.name == "A stage with no exit":
                    assert move.count() == 0
                    assert p.locator("[data-stuck] [data-go='area:flows-projects']").inner_text() == \
                        "Change your stages in Flows > Projects"
                else:
                    assert move.is_enabled() is (projects_board.name == "In work")
                    named = "Ann Smith" if projects_board.token == "tok-ann" else OWNER    # signed in: by name
                    assert p.locator("[data-ends=new_development]").inner_text() == \
                        f"New development ends when {named} says live."
                    # the stage box says whose word ends the next stage whole (STK-3905: it cut "retire: ann")
                    stages = p.get_by_role("tablist", name="The project's stages").locator(".pstep-s")
                    assert stages.all_inner_texts()[1] == f"retire: {named}"
                # each item's phases in plain words: the playbook and its phases, never a key of playbooks.yml
                said = p.locator("[data-outcomes] [data-phases]").all_inner_texts()
                assert said and all(t.startswith("Epic playbook: ") and "_" not in t for t in said), said
                assert p.locator("[data-outcomes] [data-item][data-state='in work'] [data-phases]").inner_text() == (
                    "Epic playbook: shape done and plan done; now build; then ship and follow ups. "
                    "Off at this stage: design, check and switch on.")
                if projects_board.name == "Read only":      # one plain sentence, with no code box in it
                    assert p.locator("[data-read-only] code").count() == 0
                _framed(frames, view, "area-projects", wrong)
                # Progress: outcome items over time rising, milestones, the checks, the matrix with its blank cell, the graph
                _on_tab(frames, "progress")
                grid = p.locator("[data-matrix=WX-701]")
                assert grid.locator("thead th").all_text_contents() == ["Row", "tests", "docs", "check", "watch"]
                assert grid.locator("[data-row='screen Inbox'] [data-col=docs] [data-cell=blank]").count() == 1
                assert grid.locator("[data-row='screen Overview'] [data-col=tests] a[data-issue=WX-702]").count() == 1
                assert grid.locator("[data-rule='core/phases.py phases.matrix_full']").count() == 1
                ms = p.locator("[data-milestones] [data-milestone]")
                assert ms.evaluate_all("els => els.map((e) => [e.dataset.milestone, e.dataset.reached])") == [
                    ["Refunds on both screens", "no"], ["Refunds for everyone", "no"]]
                assert ms.first.locator("[data-milestone-says]").inner_text() == \
                    "2 of 3 requests done · done when support uses it on 10 orders"
                assert ms.first.locator("[data-request]").evaluate_all("els => els.map((e) => e.dataset.state)") == [
                    "done", "done", "open"]
                assert p.locator("[data-milestones] [data-edit=milestones]").is_enabled() is \
                    (projects_board.name != "Read only")
                lane = p.locator("[data-graph-request=WX-701]")
                assert lane.locator("[data-graph-serves]").inner_text().startswith("Serves outcome item 1: ")
                assert lane.locator("[data-graph-col='0'] [data-graph-item]").evaluate_all(
                    "els => els.map((e) => e.dataset.graphItem)") == ["WX-702", "WX-703", "WX-704"]
                assert lane.locator("[data-graph-col='1'] [data-graph-item=WX-705]").inner_text().endswith(
                    "Waits on WX-704.")
                assert {"playbooks.yml marks.after", "core/playbooks.py block.milestone"} <= set(
                    p.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
                assert p.locator("[data-checks] .from").count() == 3
                weeks = p.locator("[data-burnup] li").evaluate_all("els => els.map((e) => e.getAttribute('aria-label'))")
                done = [int(w.split(": ")[1].split(" of ")[0]) for w in weeks]
                assert len(done) == 5 and done == sorted(done) and done[-1] == 2 and done[0] < 2, weeks
                _framed(frames, view, "area-projects-progress", wrong)
                for tab in ("changes", "settings"):                  # the 90 days of changes; the zoom
                    _on_tab(frames, tab)
                    _framed(frames, view, f"area-projects-{tab}", wrong)
            finally:
                frames.page.close()
    assert wrong == {}, wrong


def _on_tab(frames, tab: str) -> None:
    """A project's page on one of its tabs, opened by its address (`?tab=`), its read in."""
    p = frames.page
    at, _, own = p.url.partition("#")                                    # mand admin's token stays in the fragment
    p.goto(at.split("?")[0] + ("" if tab == "overview" else f"?tab={tab}") + (f"#{own}" if own else ""))
    p.locator(f"[data-panel={tab}] [data-shown-project]").wait_for()
    p.locator("[data-skeleton]").first.wait_for(state="detached")              # the menu's reads too, not the page's alone
    p.locator("#side [data-view]").first.wait_for(state="attached")
    frames._quiet()


def _open_items(p) -> None:
    """Open every outcome item on the Overview, as a person does with its chevron, so what opens under it is drawn."""
    shut = p.locator("[data-outcomes] [data-item] .orow-chev[aria-expanded=false]")
    for _ in range(shut.count()):
        shut.first.click()
    assert shut.count() == 0


def _framed(frames, view: str, name: str, wrong: dict) -> None:
    """Save the frame drawn now as `name`, and keep what the headless check finds wrong in it."""
    frames.save(name)
    found = frames.check(view)
    if found:
        wrong[f"{name}-{frames.width}-{frames.scheme}"] = found


# The inventory's eleven Projects scenarios (map.py SCN_ROWS) on the made week: what Projects shows in each.
PROJECTS_IN = {"First run": "[data-projects-none]", "Signed out": "[data-sign-in]",
               "No right": "[data-read-only]",
               # the quiet day moves each project to new development (`_no_one_waits`): no stage with no exit, a move
               "Nothing needs you": "[data-shown-project=Growth] [data-move-ask=business_as_usual]"}


@pytest.mark.parametrize("scenario", _listed("Projects"), indirect=True, ids=[_slug(s) for s in _listed("Projects")])
def test_projects_shows_each_inventory_scenario_on_the_made_week(scenario, browser):
    """Each of the eleven: the first run says where projects come from, signed out shows the sign-in, a
    person with no right reads the screen with nothing to change, the quiet day a project its owner may move on, and
    every other scenario the made week's projects, Growth first, with its stage named as one no exit leaves
    (make_history files them at `build`)."""
    frames = _Frames(scenario, browser, 1280, "light", [])
    view = "area:projects" if scenario.name in ("First run", "Signed out") else "area:projects:Growth"    # its page
    try:
        frames.show(view)
        p = frames.page
        assert p.locator(PROJECTS_IN.get(scenario.name, "[data-shown-project=Growth] [data-stuck]")).count() == 1
        if scenario.name not in ("First run", "Signed out"):
            assert p.locator(".studio h1").inner_text() == "Growth"                # a project's own page, its name
            assert p.locator("[data-main] [data-as-of]").count() >= 1
            block = p.locator("[data-shown-project=Growth] [data-block]")       # where its list and stage come from
            assert block.inner_text().startswith("Read from the ## Outcomes block in its description on your board: "
                                                 "1 outcome item, at Build.")
            assert block.locator("[data-rule='core/playbooks.py block']").count() == 1
        if scenario.name == "Busy":       # Launch moved on by Ann's word, its block on the board still saying build
            frames.show("area:projects:Launch")
            assert p.locator("[data-shown-project=Launch] [data-block]").inner_text().startswith(
                "Read from the ## Outcomes block in its description on your board: 2 outcome items, at Build. Its "
                "block still says Build: the project moved to New development on an exit word, and Mandately writes "
                "that in the block once the writes of your board are on.")
            assert frames.check("area:projects:Launch") == []
        assert frames.check(view) == []
        if scenario.name not in ("First run", "Signed out"):
            _on_tab(frames, "progress")                     # milestones and the graph, on its Progress tab
            assert p.locator("[data-main] [data-no-milestone]").count() == 1                # its block names none
            assert p.locator("[data-main] [data-graph]").count() == 1
            assert frames.check(view) == []
        if scenario.name not in ("First run", "Signed out"):
            frames.show("area:projects")                                         # the list alone, each project a link
            # grouped by stage in the rules' order (Busy's Launch, moved on to new development, comes before build)
            from mandately.core import projects as core_projects
            stages = [s["name"] for s in core_projects.stages(policy.load(scenario.rules))]
            rows = p.locator("[data-project]").evaluate_all(
                "els => els.map((e) => [e.dataset.project, e.closest('[data-group]').dataset.group])")
            assert sorted(n for n, _ in rows) == ["Growth", "Launch"]
            ranks = [stages.index(g) if g in stages else len(stages) for _, g in rows]  # a stage the rules lack: after
            assert ranks == sorted(ranks), rows
            if scenario.name == "Busy":
                assert rows == [["Launch", "new_development"], ["Growth", "build"]]
            for name, at in rows:
                assert p.locator(f"[data-stage='{at}'] [data-project='{name}'] a[data-go-project]").count() == 1
    finally:
        frames.page.close()


@pytest.mark.parametrize("scenario", ["Watch week", "Busy"], indirect=True)
def test_projects_equals_each_projects_block_as_the_watch_read_it_on_the_made_week(scenario):
    """Section 2's row 2.97 (STK-4503): each project is its `## Outcomes` block as the board sent it and the watch kept
    it (core.checks `note`): the outcome list in its order, the stage its block says and the stage its row is at (Busy's
    Launch moved on by Ann's word, its block still saying `build`), and each item's state as check 2's path reads it
    (core.outcomes `outcome_items`: true, in work, waiting, dropped or no path), each with its rule and file."""
    from mandately.core import checks, outcomes, playbooks
    from mandately.core import projects as core_projects
    from test_reads import _block
    data = _projects(scenario, scenario.token)
    team, now = policy.load(scenario.rules), scenario.keeper.clock()
    led = SQLiteLedger(scenario.ledger)
    try:
        names = core_projects.names(led)
        kept = {n: (checks.outcome_list(n, led), checks.stage(n, led),
                    led.marks(f"{checks.STAGE_MARK}{n}")[f"{checks.STAGE_MARK}{n}"]) for n in names}
        paths = {n: outcomes.outcome_items(team, led, now - core_projects.WINDOW, now, outcomes.Scope(n, True), now,
                                           None)["value"] for n in names}
    finally:
        led.db.close()
    assert names == ["Growth", "Launch"] and [p["name"] for p in data["projects"]] == names
    for p in data["projects"]:
        listed, stage, said = kept[p["name"]]
        sent = playbooks.block(_block(p["name"], "build"))          # what the made week's board sent
        assert (p["listed"], [i["text"] for i in p["items"]]) == (listed, listed) == (list(sent.outcomes),) * 2
        assert (p["block"]["stage"], said) == (sent.stage, sent.stage) and p["block"]["old"] is False
        assert p["stage"] == stage == ("new_development" if (scenario.name, p["name"]) == ("Busy", "Launch")
                                       else "build")
        assert [(i["text"], i["state"]) for i in p["items"]] == \
            [(i["item"], core_projects.STATE[i["state"]]) for i in paths[p["name"]]["items"]]
        assert {i["state"] for i in p["items"]} <= {"true", "in work", "waiting", "dropped", "no path"}
        assert p["true"] == sum(1 for i in paths[p["name"]]["items"] if i["state"] == checks.DONE)
        assert p["block"]["rule"] == {"file": "core/playbooks.py", "key": "block"}
    assert all(r["file"] and r["key"] for r in (data["rules"]["block"], data["rules"]["item"], data["rules"]["stages"]))


def test_a_word_on_a_changed_list_keeps_its_question_when_a_read_lands_under_it(stack, browser):
    """A read that landed between release and its confirm drew the list's ask idle under the click on today's page
    (STK-3915): the question stays up while the stack's push makes the screen read again (screens/held.py), and the
    confirm says the word."""
    page = _signed_in(stack, browser)
    try:
        _view(page, f"area:projects:{APP}")
        asks = page.locator("[data-list-asks]")
        asks.wait_for()
        page.locator("[data-main] [data-as-of]").first.wait_for()     # the read drew the screen (the push's stream
                                                                      # stays open, so the network is never idle)
        assert asks.locator(".s-row-t").inner_text().startswith(f"The outcome list of {APP} changed.")
        say_under_a_read(page, asks.locator("[data-word=release]"), "/api/project", stack)    # the project's own read
        assert page.errors == []
    finally:
        page.close()
