"""Now > Issue page (ui/src/screens/issue/, cli/issue.py): its tests, its place in the menu and its rows of the headless check
(cli/page.py)."""
from __future__ import annotations

import datetime
import json
import re
import threading

import pytest

from mandately.cli import admin
from mandately.cli import issue as issue_cli
from mandately.core import policy, roles
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core import names as core_names
from stack_page import (OWNER, SCHEMES, WIDTHS, _Frames, _history_pass, _ids_shown,  # noqa: F401 - fixtures
                        _listed, _shots, _team_rules, laptop_sign_in, made_weeks, pinned, scenario, scenario_files)
from test_overview import seed
from test_signin import ENV, call, multica, repo, sign_in  # noqa: F401 - fixtures
from test_words import team  # noqa: F401 - the stack's page over a team with a control issue (test_reads')

PLACES: dict = {}                              # under Flows > Issues, not in the menu (issue.js UNDER)
FRAMED = {"issue:page": ("Issue page", _listed("Issue page"))}
FRAMED_AT = {"issue:page": 30}
OPENS = {"issue:page": "issue:page:WX-3"}         # one issue of the made week
# the first run: the ledger has read no issue yet, so the issue page says so, refused with a 404
REFUSED = {("First run", "issue:page"): 404}
ALERTS = {("First run", "issue:page"): ("Mandately has not read WX-3 on your board yet.",)}


# --- Now > Issue page (STK-3715, the canvas's AppIssue; UI3, UI10, UI11, UI16) -----------------------------------------
# The page over a ledger the watch wrote itself (tests/test_reads.py `make_issues`), in each of the board's five
# scenarios: the lineage as one tree, the Planner's draft as a form, Now, runs and cost, the review steps and the
# timeline, each row naming its rule and file, said "as of"; and in each of the inventory's eleven scenarios (map.py
# SCN_ROWS, "Issue page"), on the made week the headless check frames it on.
# A budget whose task cap WX-501's Builder's run (1.60 USD) passes and WX-60's Planner's run (0.40 USD) does not, so the
# spend row shows both states as core.spend keeps them (`tasks_over`).
ISSUE_PRICES = (policy.DEFAULT_PACK / "prices.yml").read_text() + "caps:\n  agents: {month: 20, task: 1}\n"


@pytest.fixture
def issues(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over `make_issues`' ledger, signed in as Ann (the owner), or as Cara (no right) for Read only;
    `srv.key` the issue its scenario `request.param` opens."""
    from test_reads import ISSUE_STEPS
    yield from _issues_stack(getattr(request, "param", ISSUE_STEPS[0]), tmp_path, monkeypatch, multica)


# classes.yml naming two classes of work, so the issue page's words offer `class <name>` (STK-4494)
WORK_CLASSES = (policy.DEFAULT_PACK / "classes.yml").read_text().replace("work_classes: []",
                                                                          "work_classes: [expedite, fixed_date]")


@pytest.fixture
def classed(tmp_path, monkeypatch, multica):  # noqa: F811
    """`issues` in its first scenario, its rules naming two classes of work (`WORK_CLASSES`)."""
    from test_reads import ISSUE_STEPS
    yield from _issues_stack(ISSUE_STEPS[0], tmp_path, monkeypatch, multica, {"classes.yml": WORK_CLASSES})


def _issues_stack(name: str, tmp_path, monkeypatch, multica, files: dict | None = None, more=None):  # noqa: F811
    """The `issues` fixture's stack for the scenario `name`, with the rules files `files` too, and `more(policy,
    ledger, now)` writing more of the ledger after the replay."""
    from test_reads import ISSUE_OF, PINNED, SHIP_CONNECTIONS, SHIP_YML, make_issues
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": SHIP_CONNECTIONS, "ship.yml": SHIP_YML,
                                                "prices.yml": ISSUE_PRICES, **(files or {})})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        pol, last = make_issues(work, led, PINNED)
        if more is not None:
            more(pol, led, last)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name = state / "ledger.db", work / ".mandately", name
    srv.token, srv.key = ("tok-cara" if name == "Read only" else "tok-ann"), ISSUE_OF[name]
    pinned(srv, last)                                   # read at the replay's clock, ticking: never across a midnight
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _issue(srv, key: str, token: str = "tok-ann", headers: dict | None = None) -> dict:
    """The issue page's reads as one: the issue's and What happened's, a read of its own (STK-5472)."""
    h, out = headers or sign_in(srv, token)[0], {}
    for route in ("/api/issue-history", "/api/issue"):
        status, _, data = call(srv, "GET", f"{route}?key={key}", headers=h)
        assert status == 200, data
        out.update(data)
    return out


def _issue_rules(data: dict) -> list:
    """Every rule the read names on a row: Now's, each node's, each step's, ask's and change's, the spend's and the
    draft's rows, and each line of the timeline the engine recorded under a rule."""
    out = [data["stands"]["rule"], data["spend"]["rule"], data["spend"]["said_rule"], *data["rules"].values()]
    out += [b[k] for b in data["spend"]["budgets"] for k in ("task_rule", "month_rule")]
    out += [n["rule"] for n in data["tree"]] + [s["rule"] for s in data["steps"]]
    out += [a["rule"] for a in data["asks"]] + [c["rule"] for c in data["changes"]]
    out += [t["cite"] for t in data["timeline"]["lineage"] if t["rule"]]
    return out


ISSUE_NOW = {  # each board scenario's Now, read from the ledger: (scenario, head, what else it says)
    "Waits for a release": ("release", "Waits for a release", {"drafted": True,
                                                             "who": ["ann@wexby.test", "bo@wexby.test"]}),
    "With the Planner": ("planner", "With the Planner", {"to": "Planner", "by": "bo@wexby.test"}),
    "Held at the merge check": ("merge_check", "Held at the merge check", {
        "change": "wexby/api#95", "owner": True, "who": ["ann@wexby.test"],
        "rule": {"file": "sensitive.yml", "key": "go_paths"}}),
    "Shipped": ("shipped", "Shipped", {"train": 1, "smoke": {"passed": 1, "of": 1}}),
    "Read only": ("release", "Waits for a release", {"drafted": True}),
}


@pytest.mark.parametrize("issues", list(ISSUE_NOW), indirect=True)
def test_the_issue_page_reads_each_board_scenario_with_the_rule_and_file_on_every_row(issues):
    data = _issue(issues, issues.key, issues.token)
    assert datetime.datetime.fromisoformat(data["as_of"]) and data["reading"] is False
    assert all(r and r["file"] and r["key"] for r in _issue_rules(data)), _issue_rules(data)
    scenario, head, said = ISSUE_NOW[issues.name]
    assert (data["stands"]["scenario"], data["stands"]["head"]) == (scenario, head)
    assert {k: data["stands"][k] for k in said} == said
    assert data["form"]["may_release"] is (issues.name != "Read only")
    nodes = {n["key"]: n["says"] for n in data["tree"] if n["kind"] in ("request", "item")}
    if issues.key == "WX-60":       # the tree's nodes: this one's state, a build at work, one waiting on it
        assert nodes == {"WX-60": "todo", "WX-61": "building", "WX-62": "waits on WX-61"}
        assert data["klass"]["name"] == "money" and (data["klass"]["start"], data["klass"]["merge"]) == ("release", "go")
        sp = data["spend"]          # the consent's line as written; the task cap and its state as core.spend keeps them
        assert (sp["said"], sp["said_rule"]) == ("up to 40 USD of agent runs", {"file": "WX-60 ## Consent", "key": "spend"})
        (b,) = sp["budgets"]
        assert (b["budget"], b["read"], b["task_cap"], b["over"]) == ("agents", True, 1.0, None)
        assert (b["cap"], b["warn"], b["task_rule"]) == (20.0, 0.7, {"file": "prices.yml", "key": "caps.agents.task"})
        assert [(a["agent"], a["runs"], a["cost"]) for a in data["agents"]] == [("planner@wexby.test", 1, 0.4)]
        assert data["issue"]["draft"]["playbook"] == "epic" and data["rules"]["done"]["rule"] == "plan.drafted"
    if issues.key == "WX-80":       # the change held for the owner's go: its node and its ask cite go_paths
        held = {n["kind"]: (n["says"], n["rule"]) for n in data["tree"] if n["kind"] in ("ask", "change")}
        assert held == {"ask": ("open", {"file": "sensitive.yml", "key": "go_paths"}),
                        "change": ("held", {"file": "sensitive.yml", "key": "go_paths"})}
        # its build's pull request is listed with the issue it names, where a go counts (STK-3829)
        assert [(c["ref"], c["on"], c["counts_here"], c["go_counts_on"]) for c in data["changes"]] == [
            ("wexby/api#95", "WX-81", True, ["wexby/api#95", "WX-81"])]
    if issues.key == "WX-501":      # its runs passed the budget's task cap, as the day's reading names it
        assert data["train"]["n"] == 1 and data["steps"][1]["state"] == "merged"
        (b,) = data["spend"]["budgets"]
        assert (b["task_cap"], b["over"]) == (1.0, {"cost": 1.6, "runs": 1, "unpriced": 0}) and b["mtd"] == 2.0


def test_the_class_of_work_is_a_pick_of_classes_yml_kept_as_the_person_and_refused_without_the_right(classed):
    """Your words offer `class <name>` where classes.yml names classes of work (STK-4494, core/commands.py `class`): the
    pick is `work_classes`, with its rule and the right it needs. Cara holds no right: her word is refused, naming who
    may. Bo's is kept on the ledger as his, and the watch's next pass records it as his `class` and sets the class the
    page then reads, with who set it. Over the default pack, which names none, the page offers no pick."""
    key = classed.key
    wc = _issue(classed, key)["work_class"]
    assert (wc["choices"], wc["now"], wc["right"]) == (["expedite", "fixed_date"], None, "release")
    assert (wc["rule"]["file"], wc["rule"]["key"]) == ("classes.yml", "work_classes")
    assert (wc["right_rule"]["key"], wc["right_rule"]["rule"]) == ("roles.release", "command.class")
    status, _, refused = call(classed, "POST", "/api/word", {"issue": key, "text": "class expedite"},
                              headers=sign_in(classed, "tok-cara")[0])
    assert status == 403 and "people.yml" in refused["error"], refused
    status, _, said = call(classed, "POST", "/api/word", {"issue": key, "text": "class expedite"},
                           headers=sign_in(classed, "tok-bo")[0])
    assert status == 200 and said["word"] == "class", said
    assert [w["word"] for w in _issue(classed, key, "tok-bo")["words"]["waiting"]] == ["class expedite"]
    _history_pass(classed)
    led = SQLiteLedger(classed.ledger)
    try:
        assert [(t.actor, t.verdict) for t in led.transitions(f"board:{key}") if t.rule == "command.class"] == [
            ("bo@wexby.test", "proceed")]
    finally:
        led.db.close()
    wc = _issue(classed, key, "tok-bo")["work_class"]
    assert (wc["now"], wc["by"]) == ("expedite", "Bo Lind")


def test_over_the_default_pack_the_issue_page_offers_no_class_of_work(issues):
    assert _issue(issues, issues.key)["work_class"] is None


@pytest.mark.parametrize("token", ["tok-bo", "tok-cara"])
def test_the_class_pick_draws_at_400_and_1280_px_light_and_dark_and_is_switched_off_without_the_right(classed, browser,
                                                                                                      tmp_path, token):
    """Your words on the issue page with the class pick: Bo picks expedite and Set the class asks first, then shows
    it said; Cara sees it switched off, naming who may. Frames `issue-page-class-<who>-<width>-<scheme>.png`."""
    into, wrong = _shots(tmp_path), {}
    classed.token = token
    view = f"issue:page:{classed.key}"
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(classed, browser, width, scheme, into)
            try:
                frames.show(view)
                box = frames.page.locator(f"[data-issue-page='{classed.key}'] [data-word-on=class]")
                box.wait_for()
                assert box.locator(".from").all_inner_texts()[:1] == ["classes.yml work_classes"]
                assert box.locator("[data-class-now]").inner_text() == "no class of work set"
                if token == "tok-cara":
                    off = box.locator("[data-may-not=release]")
                    assert off.locator("button").is_disabled()
                    assert off.locator("[data-may-who]").inner_text().endswith("may say class, as people.yml "
                                                                               "roles.release says.")
                    _framed(frames, view, "issue-page-class-cara", wrong)
                    continue
                box.get_by_label(f"The class of work of {classed.key}").select_option("expedite")
                word = box.locator("[data-word='class expedite']")
                word.get_by_role("button", name="Set the class", exact=True).click()
                q = word.locator(".confirm .q").inner_text()
                assert q.startswith(f"Say class expedite on {classed.key}? Its class of work becomes expedite"), q
                _framed(frames, view, "issue-page-class-bo", wrong)
                frames.page.keyboard.press("Escape")
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("issues", ["Waits for a release"], indirect=True)
def test_the_drafts_confirmation_is_kept_as_the_person_and_refused_for_one_without_the_right(issues):
    """Cara holds no `release`: her confirmation is refused, naming people.yml. Bo's is kept on the ledger as his, and
    the watch's next pass records his release with his values, so Now no longer waits for one."""
    values = {"issue": "WX-60", "playbook": "epic", "class": "B", "kind": "feature",
              "scope": ["wexby/api:api/refunds/*"], "keys": [], "lines": [["spend", "up to 40 USD of agent runs"]]}
    status, _, refused = call(issues, "POST", "/api/confirm", values, headers=sign_in(issues, "tok-cara")[0])
    assert status == 403 and "people.yml" in refused["error"], refused
    status, _, said = call(issues, "POST", "/api/confirm", values, headers=sign_in(issues, "tok-bo")[0])
    assert status == 200 and said["word"] == "release", said
    assert _issue(issues, "WX-60", "tok-bo")["issue"]["confirming"]["by"] == "Bo Lind"         # signed in: by name
    _history_pass(issues)
    led = SQLiteLedger(issues.ledger)
    try:
        assert [(t.actor, t.verdict) for t in led.transitions("board:WX-60") if t.rule == "command.release"] == [
            ("bo@wexby.test", "proceed")]
    finally:
        led.db.close()
    data = _issue(issues, "WX-60")
    assert data["issue"]["released"] and data["stands"]["scenario"] != "release"
    assert data["issue"]["confirmed"]["by"] == "Bo Lind"


# issue.js `time` names the day of a time that is not today's, so a scenario recorded just before midnight and drawn
# after it reads "Since 20 November, 00:01" (CI on 2026-11-19 at 23:57Z)
DAY = r"(?:\d{1,2} [A-Z][a-z]+, )?"
ISSUE_SEEN = {  # what each board scenario's Now card says, by its line, beside the head ISSUE_NOW names; Bo signed
    # in, and Ann too but in Read only, so each reads by name and Ann there by her people.yml id (STK-3829)
    "Waits for a release": "Its draft waits for Ann Smith or Bo Lind.",
    "With the Planner": rf"Since {DAY}\d\d:\d\d, on Bo Lind's draft: Planner proposes the playbook, class, kind and consent "
                        r"once\.",
    "Held at the merge check": r"wexby/api#95: 1 path\(s\) always need the owner's go: infra/payments\.tf\. It waits "
                               r"for Ann Smith's go\.",
    "Shipped": rf"Train 1 at {DAY}\d\d:\d\d; smoke 1 of 1 passed\.",
    "Read only": "Only ann@wexby.test or Bo Lind may confirm it.",
}


@pytest.mark.parametrize("issues", list(ISSUE_SEEN), indirect=True)
def test_the_issue_page_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(issues, browser, tmp_path):
    """Each scenario of AppIssue, framed at both widths and schemes as the headless check frames a screen: Now and its
    line, the tree's nodes, a rule with its file under every row of the draft and every node, its "as of", no console
    error and no sideways scroll. The frames are `issue-page-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set
    in that folder too."""
    into = _shots(tmp_path)
    wrong = {}
    view = f"issue:page:{issues.key}"
    sign_in(issues, "tok-bo")                       # Bo signed in: the page names him
    signed = ["bo@wexby.test"] + ([] if issues.name == "Read only" else [OWNER])
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(issues, browser, width, scheme, into)
            try:
                frames.show(view)
                p = frames.page.locator(f"[data-issue-page='{issues.key}']")
                p.locator(".ip-grid").wait_for()
                assert p.locator("[data-now]").inner_text() == ISSUE_NOW[issues.name][1]
                line = p.locator("[data-now-line]").inner_text()
                assert re.fullmatch(ISSUE_SEEN[issues.name], line), line
                assert _ids_shown(frames.page, signed) == []
                rows, nodes = p.locator("[data-binds] .frow"), p.locator(".tree .node")
                assert rows.count() >= 5 and p.locator("[data-binds] .frow:has(.from)").count() == rows.count()
                assert nodes.count() >= 1 and p.locator(".tree .node .from").count() == nodes.count()
                assert p.locator(".node[aria-current=page]").get_attribute("data-says") == "this"
                if issues.key == "WX-60":
                    assert p.locator(".node[data-node='WX-62']").get_attribute("data-says") == "waits on WX-61"
                    assert p.locator(".node[data-node='WX-61']").get_attribute("data-says") == "building"
                    assert p.locator("[data-field=class]").inner_text().startswith(
                        "Class\nmoney (B) starts on release, merges on go")
                    assert p.locator("[data-books] [role=radio]").count() == 5
                    assert p.locator("[data-kinds] [role=radio]").count() == 4
                    spend = p.locator("[data-field=spend]")
                    # the consent's rule on its own line, under the value it binds, before what core.spend keeps
                    lines = spend.locator(".frow-v > *").evaluate_all(
                        "els => els.map((e) => e.dataset.rule || (e.dataset.spendTask ? 'task' : e.tagName))")
                    assert lines[:3] == ["B", "SPAN", "WX-60 ## Consent spend"] and lines[3] == "task", lines
                    assert spend.locator("[data-spend-task=agents]").inner_text().startswith(
                        "agents: not over its task cap of 1.00 USD at the reading of ")
                    assert re.fullmatch(r"This month: 2\.00 USD of 20\.00 USD(, on pace for [\d.]+ USD)?\. Your rules warn "
                                        r"at 70% of the month's cap\.",                 # the pace: from the 2nd day
                                        spend.locator("[data-spend-month=agents]").inner_text())
                    assert spend.locator("[data-rule='prices.yml caps.agents.task']").count() == 1
                if issues.name == "Read only":
                    off = p.locator("[data-form-acts] [data-may-not=release]")
                    assert off.count() == 2 and off.first.locator("button").is_disabled()
                    assert off.first.locator("[data-may-who]").inner_text().startswith("Only ")
                if issues.key == "WX-501":                        # its runs passed the task cap
                    assert p.locator("[data-spend-task=agents]").inner_text().startswith(
                        "agents: this issue's runs passed its task cap, 1.60 USD of 1.00 USD over 1 run at the reading of ")
                if issues.name == "Held at the merge check":     # the ask asks Ann, and so does the build it is on
                    assert p.locator(".node[data-kind=ask]").get_attribute("data-says") == "to you"
                    assert p.locator(".node[data-node='WX-81']").get_attribute("data-says") == "to you"
                _framed(frames, view, "issue-page", wrong)
                _on_tab(frames, issues.key, "work")                  # runs and cost, the reviews, the pull requests
                if issues.name == "Held at the merge check":
                    # its build's pull request, with the issue it names and whether a go on WX-80 counts for it
                    pr = p.locator(".ip-prs [data-change='wexby/api#95']")
                    assert pr.get_attribute("data-names") == "WX-81" and pr.locator("[data-build]").inner_text() == (
                        "For WX-81, a build under WX-80.")
                    assert pr.locator("[data-go-counts]").inner_text() == (
                        "Linked to WX-81 by its title. Where a go counts: on WX-81 or on the pull request, not on WX-80.")
                    assert "No pull request names it yet" not in p.locator(".ip-prs").inner_text()
                _framed(frames, view, "issue-page-work", wrong)
                _on_tab(frames, issues.key, "happened")              # its timeline
                _framed(frames, view, "issue-page-happened", wrong)
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("scenario", _listed("Issue page"), indirect=True)
def test_the_issue_page_reads_in_each_inventory_scenario(scenario):
    """map.py SCN_ROWS' eleven scenarios for the issue page, on the made week: signed out it asks for the sign-in, on
    a laptop the stack's through mand admin, on the first run the ledger holds no issue yet; else WX-3 with Now, its "as of" and a
    rule with its file on every row, read only for Cara."""
    if scenario.name == "Signed out":
        status, _, data = call(scenario, "GET", "/api/issue?key=WX-3")
        assert status == 401, data
        return
    signed = laptop_sign_in(scenario) if scenario.name == "Laptop" else sign_in(scenario, scenario.token)[0]
    status, _, data = call(scenario, "GET", "/api/issue?key=WX-3", headers=signed)
    if scenario.name == "First run":
        assert status == 404 and data["error"].startswith("Mandately has not read WX-3"), data
        return
    assert status == 200, data
    data = _issue(scenario, "WX-3", headers=signed)
    assert data["stands"]["head"] and datetime.datetime.fromisoformat(data["as_of"])
    assert all(r and r["file"] and r["key"] for r in _issue_rules(data)), _issue_rules(data)
    assert data["form"]["may_release"] is (scenario.name != "No right")


def test_what_happened_folds_rows_that_say_the_same_but_a_clock_and_opens_them_on_demand(issues, browser, tmp_path):
    """A row of the same rule, actor and words but for a time in them (core/closing.py CLOCK) folds into one line with
    its count and its first and last time, which Show all opens and Show less closes (STK-3997: STK-3667's ledger held
    one `close.held` row a watch pass, an 85,236 px page); a row that says something else stays its own line."""
    from mandately.core import closing
    from mandately.core.ledger import Transition
    led = SQLiteLedger(issues.ledger)
    try:
        row = led.get(f"board:{issues.key}")
        at = issues.keeper.clock() - datetime.timedelta(minutes=30)
        said = "Not closed after wexby/api#9 merged: WX-9 closed {} min ago, and more of its work may still be filed."
        for n in range(7):
            led.record(Transition(row.id, at + datetime.timedelta(minutes=n), row.state, "mandately", "agent",
                                  from_state=row.state, event=f"{row.id}@held:fold:{n}", rule=closing.HELD,
                                  reason=said.format(n)))
        led.record(Transition(row.id, at + datetime.timedelta(minutes=8), row.state, "mandately", "agent",
                              from_state=row.state, event=f"{row.id}@held:fold:other", rule=closing.HELD,
                              reason="Not closed after wexby/api#9 merged: its follow ups phase lacks it."))
    finally:
        led.db.close()
    frames = _Frames(issues, browser, 1280, "light", [tmp_path])
    try:
        view = f"issue:page:{issues.key}"
        frames.show(view)
        _on_tab(frames, issues.key, "happened")
        tl = frames.page.locator("[data-main] .ip-tl")
        fold = tl.locator("[data-fold]")
        assert fold.count() == 1 and fold.get_attribute("data-fold") == "7"
        assert re.fullmatch(r"Recorded 7 times, the first at (\d+ \w+, )?\d\d:\d\d and the last at (\d+ \w+, )?\d\d:\d\d\.",
                            fold.inner_text())
        assert tl.locator(".tl", has_text="its follow ups phase lacks it").count() == 1      # another reason: its own
        assert tl.locator(".tl", has_text="WX-9 closed").count() == 1                       # the newest stands for all
        tl.get_by_role("button", name="Show all 7").click()
        assert tl.locator("[data-fold-each='7'] .tl").count() == 7
        assert tl.get_by_role("button", name="Show less").get_attribute("aria-expanded") == "true"
        tl.get_by_role("button", name="Show less").click()
        assert tl.locator("[data-fold-each]").count() == 0 and tl.locator(".tl", has_text="WX-9 closed").count() == 1
        assert frames.check(view) == []
    finally:
        frames.page.close()


def _on_tab(frames, key: str, tab: str) -> None:
    """The issue's page on one of its tabs, opened by its address (`?tab=`), its reads in and the menu drawn."""
    p = frames.page
    at, _, own = p.url.partition("#")                                    # mand admin's token stays in the fragment
    p.goto(at.split("?")[0] + ("" if tab == "overview" else f"?tab={tab}") + (f"#{own}" if own else ""))
    p.locator(f"[data-issue-page='{key}'] [data-panel={tab}]").wait_for()
    p.locator("[data-skeleton]").first.wait_for(state="detached")
    p.locator("#side [data-view]").first.wait_for(state="attached")
    frames._quiet()


def _framed(frames, view: str, name: str, wrong: dict) -> None:
    """Save the frame drawn now as `name`, and keep what the headless check finds wrong in it."""
    frames.save(name)
    found = frames.check(view)
    if found:
        wrong[f"{name}-{frames.width}-{frames.scheme}"] = found


def test_the_trail_line_takes_no_room_until_export_the_trail_writes_to_it(issues, browser, tmp_path):
    """The trail's line (issue.js `issuePage`, `data-trail-status`) holds only Export the trail's message: empty, it takes
    no height and no gap of its own, so the page's actions are as tall as their buttons (STK-4046: about 90 px of empty
    space at 1280); it stays a live region in the accessibility tree, never `display: none`, and shows its message
    under the buttons once the export writes to it, above the lineage."""
    frames = _Frames(issues, browser, 1280, "light", [tmp_path])
    try:
        frames.show(f"issue:page:{issues.key}")
        p = frames.page
        p.locator(f"[data-issue-page='{issues.key}'] .ip-grid").wait_for()
        line = p.locator("[data-main] [data-trail-status]")
        live = p.get_by_role("status").and_(line)              # Playwright leaves out what the tree hides
        box = lambda sel: p.locator(f"[data-main] {sel}").bounding_box()  # noqa: E731
        actions, acts = box("[data-item-actions]"), box(".ip-acts")
        assert line.inner_text() == "" and live.count() == 1
        assert line.bounding_box()["height"] == 0
        assert actions["height"] == acts["height"], (actions, acts)         # the empty line adds no room
        p.locator("[data-main] [data-export]").click()
        p.wait_for_function("() => /^Exported /.test(document.querySelector('[data-main] [data-trail-status]').textContent)")
        said = line.inner_text()
        assert re.fullmatch(r"Exported \d+ rows and \d+ transitions, each with its link in the ledger's chain\.", said), said
        assert live.count() == 1 and f"- status: {said}" in p.locator("[data-main]").aria_snapshot()
        shown, below = line.bounding_box(), box(".ip-tree")
        assert shown["height"] > 0 and acts["y"] + acts["height"] < shown["y"] < shown["y"] + shown["height"] < below["y"]
        assert frames.check(f"issue:page:{issues.key}") == []
    finally:
        frames.page.close()



def test_the_lineage_folds_reviews_that_say_the_same_and_what_happened_says_the_lines_it_leaves_out(issues, browser,
                                                                                                    tmp_path, monkeypatch):
    """Passes by the same reviewer in a row are one node of the lineage, the newest, with their count, which Show all
    opens (STK-4079: STK-3667's tree repeated "Review round N by Conductor passed" 5 and 6 times in a row, on a 30,357 px
    page); a timeline longer than TIMELINE_MAX keeps its first lines below the newest, and says how many it leaves out
    between them."""
    from mandately.core import issues as core_issues
    led = SQLiteLedger(issues.ledger)
    try:
        row = led.get(f"board:{issues.key}")
        at = issues.keeper.clock() - datetime.timedelta(minutes=30)
        row.data["reviews"] = [*(row.data.get("reviews") or []), *({"sha": "9f1a645" + "0" * 33, "word": "pass",
                                                                    "by": "reviewer@wexby.test", "name": "Reviewer",
                                                                    "at": (at + datetime.timedelta(minutes=n)).isoformat()}
                                                                   for n in range(6))]
        led.put(row)
        for n, raised in enumerate(("appetite.hold", "phases.again", "appetite.hold")):  # the same ask, two rules (STK-4086)
            led.put(Row(id=f"board:{issues.key}/asks/{raised}:{issues.key}@{n}", kind="ask", state="answered",
                        opened=at + datetime.timedelta(minutes=n), updated=at + datetime.timedelta(minutes=n + 1),
                        closed=at + datetime.timedelta(minutes=n + 1), refs=[row.id],
                        data={"needs": "release", "by": "ann@wexby.test", "rule": raised}))
        lines = len(core_issues.page(policy.load(issues.rules), led, issues.key)["timeline"]["here"])
    finally:
        led.db.close()
    assert lines >= 6                                   # no two in a row say the same: each its own line
    monkeypatch.setattr(core_issues, "TIMELINE_MAX", lines - 2)
    monkeypatch.setattr(core_issues, "TIMELINE_FIRST", 2)
    frames = _Frames(issues, browser, 400, "light", [tmp_path])
    try:
        view = f"issue:page:{issues.key}"
        frames.show(view)
        tree = frames.page.locator("[data-main] .ip-tree")
        fold = tree.locator("[data-kind=review] [data-fold]")
        assert fold.count() == 1 and fold.get_attribute("data-fold") == "6" and fold.inner_text() == " · 6 in a row"
        assert tree.locator("[data-kind=review][data-says=passed]").count() == 1          # the newest stands for all
        tree.locator("[data-kind=review]:has([data-fold]) + .node-each button").click()
        assert tree.locator("[data-kind=review][data-says=passed]").count() == 7          # the newest, then each of the 6
        tree.get_by_role("button", name="Show less").click()
        assert tree.locator("[data-kind=review][data-says=passed]").count() == 1
        # the same ask that two rules raised in turn is one line, its count ending the sentence with no full stop
        # before it, naming both rules; Show all lists each ask with its own rule (STK-4086)
        asked = tree.locator("[data-kind=ask]:has([data-fold])")
        assert asked.count() == 1 and asked.locator("[data-fold]").get_attribute("data-fold") == "3"
        assert asked.locator(".node-t").inner_text() == f"{issues.key} waits for a release · 3 in a row"
        assert asked.locator("[data-rule]").count() == 2
        tree.locator("[data-kind=ask]:has([data-fold]) + .node-each button").click()
        each = tree.locator("[data-kind=ask]:not(:has([data-fold]))").filter(has_text="waits for a release.")
        assert [x.locator("[data-rule]").count() for x in each.all()] == [1, 1, 1]
        assert frames.check(view) == []
        tree.get_by_role("button", name="Show less").click()
        assert tree.locator("[data-kind=ask]:has([data-fold])").count() == 1
        _on_tab(frames, issues.key, "happened")                                # what happened, on its tab
        tl = frames.page.locator("[data-main] .ip-tl")
        gap = tl.locator("[data-gap]")
        assert gap.count() == 1 and gap.get_attribute("data-gap") == "2"
        assert gap.inner_text() == "2 lines between these are left out here. The trail you export holds every one."
        assert tl.locator(".tl ~ .tl-gap ~ .tl").count() >= 2                    # the first lines below it, the newest above
        _on_tab(frames, issues.key, "work")                                    # the reviews, on Work
        assert re.fullmatch(r"6 times, (\d+ \w+, )?\d\d:\d\d to (\d+ \w+, )?\d\d:\d\d: passed at 9f1a645",
                            frames.page.locator("[data-col=reviews] .ip-runs [data-fold='6']").inner_text())
        assert frames.check(view) == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("issues", ["Held at the merge check"], indirect=True)
def test_the_lineage_folds_each_other_issues_part_and_keeps_this_issue_and_what_is_to_you_in_sight(issues, browser,
                                                                                                    tmp_path):
    """Another issue's part of the lineage, the nodes under its line, is folded behind its count until Show all, at 400
    px and at 1280 (STK-4157: STK-3667's tree was 28,937 px tall at 400, mostly its builds' asks, reviews and pull
    requests); this issue's own parts and an ask to you, with the line it sits under, stay in sight."""
    led = SQLiteLedger(issues.ledger)
    try:
        at = issues.keeper.clock() - datetime.timedelta(minutes=30)
        for key in (issues.key, "WX-81"):                     # a review on this issue, and one on its build
            row = led.get(f"board:{key}")
            row.data["reviews"] = [*(row.data.get("reviews") or []), {"sha": "4d2e9b1" + "0" * 33, "word": "pass",
                                                                      "by": "reviewer@wexby.test", "name": "Reviewer",
                                                                      "at": at.isoformat()}]
            led.put(row)
    finally:
        led.db.close()
    frames = _Frames(issues, browser, 400, "light", [tmp_path])
    try:
        view = f"issue:page:{issues.key}"
        frames.show(view)
        tree = frames.page.locator("[data-main] .ip-tree")
        build, change = tree.locator(".node[data-node='WX-81']"), tree.locator(".node[data-node='wexby/api#95']")
        assert tree.locator(f".node[data-node='{issues.key}'][aria-current=page]").count() == 1
        assert tree.locator(f".node[data-kind=review][data-node^='{issues.key}/']").count() == 1   # this issue's part
        assert tree.locator(".node[data-kind=ask]").get_attribute("data-says") == "to you"         # an ask to you
        assert build.get_attribute("data-says") == "to you"                                       # and its line
        assert change.count() == 0 and tree.locator(".node[data-node^='WX-81/reviews/']").count() == 0
        holds = build.locator("[data-holds]")
        assert holds.get_attribute("data-holds") == "2" and holds.inner_text() == " · 2 under it"
        assert build.locator(".node-t").inner_text() == "WX-81 Retry the charge once · 2 under it"
        assert frames.check(view) == []
        tree.locator(".node[data-node='WX-81'] + .node-each button").click()
        assert change.count() == 1 and tree.locator(".node[data-node^='WX-81/reviews/']").count() == 1
        assert tree.locator(".node[data-kind=ask]").count() == 1
        tree.locator(".node[data-node='WX-81'] + .node-each").get_by_role("button", name="Show less").click()
        assert change.count() == 0
        frames.width = 1280                                                              # the same fold at 1280
        frames.page.set_viewport_size({"width": 1280, "height": 900})
        assert change.count() == 0 and build.locator("[data-holds]").count() == 1
        assert frames.check(view) == []
    finally:
        frames.page.close()


# --- what the commands and the engine know of an issue (STK-4496; section 2 rows 2.11, 2.94, 2.96, 2.98, 2.100 and 2.107
# to 2.112) ------------------------------------------------------------------------------------------------------------
# WX-90, host-session work Ann took, with its plan of two items: WX-91, whose change the Lander opened from the commit
# the Reviewer passed after one round of changes, closed on landing; and WX-92, after WX-91 and a date, lifted when
# WX-91 closed, whose Builder started no run when the Conductor mentioned it, and whose next commit the Lander refused.
# Each fact is written as its module keeps it, under its own key and rule (core.starts, core.twins, core.environment,
# core.closing, core.lander, core.intake, core.checks, core.engine `TAKEN`): the watch's passes that make them each need
# a board and a forge of their own, which the modules' own tests hold. With classes.yml `released_with_parent`, so the
# take covers the items under it.
KNOWN_CLASSES = (policy.DEFAULT_PACK / "classes.yml").read_text() + "released_with_parent: true\n"
SHA = {"changes": "a1" * 20, "pass": "b2" * 20, "refused": "c3" * 20}


def _known(pol, led, now) -> None:
    from mandately.core import checks, closing, engine, environment, intake, lander, starts, twins
    from mandately.core.ledger import Transition
    from test_reads import BUILDER, OWNER, REVIEWER, _request, _route
    at = lambda m: now - datetime.timedelta(minutes=m)                                  # noqa: E731

    def said(row_id: str, m: float, rule: str, reason: str, actor: str = "mandately", verdict: str = "record") -> None:
        row = led.get(row_id)
        led.record(Transition(row_id, at(m), row.state, actor, "person" if actor == OWNER.id else "bot",
                              from_state=row.state, event=f"known:{row_id}:{rule}:{m}", verdict=verdict, rule=rule,
                              reason=reason))

    req = _request(pol, led, "WX-90", at(180), "Move refunds to the new ledger", _route("release", "host"),
                   work_kind="feature", playbook="epic", plan=[
                       {"key": "WX-91", "title": "API: move refunds", "role": "Builder", "order": 1, "after": None},
                       {"key": "WX-92", "title": "Admin: refunds screen", "role": "Builder", "order": 2,
                        "after": "WX-91"}],
                   **{twins.KEY: {"keys": ["WX-60"], "at": at(170).isoformat(), "posted": None},
                      environment.NOTES: {"items": ["WX-92"], "notes": [{
                          "text": "WX-92's checks run `pytest tests/test_admin.py`, narrower than your test command, "
                                  "`python -m pytest tests -q`.", "at": at(170).isoformat(), "posted": None}]},
                      intake.CHECKED: {"version": "k1", "set": "request", "parts": [], "missing": []},
                      checks.OPEN: {"checks:live_path:WX-90:outcomes:1": {
                          "check": "live_path", "subject": "outcomes", "request": "WX-90",
                          "found": "Outcome item 2 has no item that puts it live."}}})
    req.consent = {"description": "scope: wexby/api:api/refunds/*\nkeys: none",
                   "comments": [{"by": OWNER.id, "at": at(100).isoformat(), "event": "known:block",
                                 "text": "scope: wexby/web:admin/refunds/*"}]}
    led.put(req)
    said(req.id, 179, intake.INCOMPLETE, "It lacks its consent lines (keys), which the `epic` playbook's template "
                                         "names (selection.yml `filing`: a request names its consent).")
    said(req.id, 178, "kinds.retyped", "Re-typed from not typed to feature. The board did not record who changed it.")
    said(req.id, 175, engine.TAKEN, "Ann Smith took it in a host session.", OWNER.id, "proceed")
    said(req.id, 10, closing.HELD, "Not closed after wexby/api#96 merged: WX-92 is still open.")
    item = _request(pol, led, "WX-91", at(170), "API: move refunds", _route("parent", "item"), parent="WX-90",
                    reviews=[{"sha": SHA["changes"], "word": "changes", "by": REVIEWER.id, "name": "Reviewer",
                              "at": at(150).isoformat(), "state": "in_review"},
                             {"sha": SHA["pass"], "word": "pass", "by": REVIEWER.id, "name": "Reviewer",
                              "at": at(120).isoformat(), "state": "in_review"}])
    led.put(Row(id="board:WX-91/runs/b91", kind="run", state="done", opened=at(140), updated=at(130), closed=at(130),
                outcome="ok", refs=[item.id], data={"request": "WX-91", "agent": BUILDER.id, "job_id": "b91",
                                                    "minutes": 10, "agent_version": "builder@4",
                                                    "skill_versions": {"mandately-writing": "3"}}))
    led.put(Row(id="git:wexby/api#96", kind="land", state="merged", opened=at(115), updated=at(25), closed=at(25),
                outcome="merged", refs=[item.id],
                data={"issue": "WX-91", "issue_from": "title", "title": "WX-91: API: move refunds",
                      "landed_for": {"role": "Lander", "head": SHA["pass"], "branch": "land/WX-91",
                                     "from": "agent/builder/wx-91", "at": at(115).isoformat()}}))
    said("git:wexby/api#96", 115, f"{lander.RULE}.opened", f"Opened wexby/api#96 from {SHA['pass'][:7]}, the commit "
                                                           "Reviewer passed.", lander.LANDER.id)
    said(item.id, 20, closing.ITEM, f"Landed: wexby/api#96 as {SHA['pass'][:7]} on main.")
    item = led.get(item.id)
    item.state, item.outcome, item.closed = "done", "done", at(20)
    led.put(item)
    after = _request(pol, led, "WX-92", at(170), "Admin: refunds screen", _route("parent", "item"), parent="WX-90",
                     metadata={"after": "WX-91, 2026-12-24"},
                     **{starts.KEY: {BUILDER.id: {"name": "Builder", "via": "mention", "since": at(40).isoformat(),
                                                   "event": "known:mention", "missed": at(25).isoformat(),
                                                   "retried": None}},
                        environment.KEY: ["Its checks run `pytest tests/test_admin.py`, not the whole suite."]})
    said(after.id, 19, "after.lifted", "WX-91 closed, so WX-92 waits on it no more. Woke Builder.")
    said(after.id, 25, starts.NONE, "WX-92: Builder, mentioned by an agent, started no run.")
    said(after.id, 15, f"{lander.RULE}.refused", f"Not landed at {SHA['refused'][:7]}: main has it already.",
         lander.LANDER.id, "refuse")


@pytest.fixture
def known(tmp_path, monkeypatch, multica):  # noqa: F811
    """The `issues` stack, with WX-90, WX-91 and WX-92 (`_known`) on its ledger and `released_with_parent` on."""
    yield from _issues_stack("Waits for a release", tmp_path, monkeypatch, multica,
                             {"classes.yml": KNOWN_CLASSES}, _known)


def _rules_of(value) -> list:
    """Every rule a reading names, at any depth: each value under a key that ends in `rule`."""
    if isinstance(value, dict):
        return [v for k, v in value.items() if k.endswith("rule") and isinstance(v, dict)] + \
            [r for k, v in value.items() if not k.endswith("rule") for r in _rules_of(v)]
    return [r for v in value for r in _rules_of(v)] if isinstance(value, list) else []


READINGS = ("hears", "consent_read", "plan", "typed", "starts", "host", "after", "closing", "landing", "rounds")


def test_each_row_the_commands_and_the_engine_know_is_read_with_its_rule_and_file(known):
    """The eleven rows of STK-4496, read from the ledger on WX-90, WX-91 and WX-92, each naming its rule with its file;
    and on WX-60, which holds none of them, each in its empty state."""
    rd = {k: _issue(known, k) for k in ("WX-90", "WX-91", "WX-92", "WX-60")}
    for key, data in rd.items():
        rules = [r for k in READINGS for r in _rules_of(data[k])] + [data["rules"]["versions"]]
        assert rules and all(r["file"] and r["key"] for r in rules), (key, rules)
    req, item, after, empty = rd["WX-90"], rd["WX-91"], rd["WX-92"], rd["WX-60"]
    # 2.11 what an agent hears: the brief's words and its facts, named core/tools.py brief
    assert req["hears"]["words"].startswith("Mandately: this session works on WX-90 (Move refunds to the new ledger).")
    assert (req["hears"]["consent"]["scope"], req["hears"]["rule"]) == (
        ["wexby/api:api/refunds/*", "wexby/web:admin/refunds/*"], {"file": "core/tools.py", "key": "brief"})
    # 2.94 the consent as read: the description's block, fixed at the take, the block Ann posted, what filing lacked
    c = req["consent_read"]
    assert c["block"] == "scope: wexby/api:api/refunds/*\nkeys: none" and c["fixed"]
    assert [x["by"] for x in c["comments"]] == ["Ann Smith"] and len(c["filing"]) == 1
    assert c["filing"][0]["rule"] == {"file": "core/intake.py", "key": "intake.incomplete", "rule": "intake.incomplete"}
    assert (item["consent_read"]["block"], item["consent_read"]["parent"]) == (None, "WX-90")
    # 2.96 the plan: its items in order with their state, the item's place, who may plan, the three checks
    p = req["plan"]
    assert [(i["key"], i["closed"]) for i in p["items"]] == [("WX-91", True), ("WX-92", False)]
    assert {x["role"] for x in p["planners"]} == {"Planner", "Chief of staff"}
    assert [(x["check"], x["found"]) for x in p["checks"]] == [
        ("serves_outcome", []), ("live_path", ["Outcome item 2 has no item that puts it live."]),
        ("build_waits_on_building", [])]
    assert after["plan"]["of"] == {"request": "WX-90", "order": 2, "items": 2}
    # 2.98 kind and playbook, where each was read, and the re-typed history
    t = req["typed"]
    assert (t["kind"]["value"], t["kind"]["from"], t["playbook"]["from"]) == ("feature", "board", "board")
    assert [h["rule"]["key"] for h in t["history"]] == ["kinds.retyped"]
    assert (empty["typed"]["kind"]["from"], empty["typed"]["playbook"]["from"]) == ("none", "default")
    # 2.100 the versions a run had
    (run,) = item["runs"]["items"]
    assert (run["agent_version"], run["skill_versions"]) == ("builder@4", {"mandately-writing": "3"})
    # 2.107 checked starts: a mention that started no run, a likely twin, the plan's environment
    s = after["starts"]
    assert [(w["name"], w["via"], bool(w["missed"])) for w in s["waiting"]] == [("Builder", "mention", True)]
    assert [m["rule"]["key"] for m in s["missed"]] == ["starts.none"] and s["environment"]
    assert req["starts"]["twins"]["keys"] == ["WX-60"] and req["starts"]["notes"]
    # 2.108 host-session work: Ann's take and what it covers; the items covered by it
    h = req["host"]
    assert (h["host"], h["take"]["by"], h["covers"]) == (True, "Ann Smith", ["WX-91", "WX-92"])
    assert (item["host"]["covered_by"]["issue"], item["host"]["covered_by"]["by"]) == ("WX-90", "Ann Smith")
    # 2.109 after: what it names, the lift when WX-91 closed, and a date, which holds nothing
    a = after["after"]
    assert a["names"] == [{"key": "WX-91", "state": "done", "closed": True, "read": True}]
    assert a["dates"] == ["2026-12-24"] and [x["rule"]["key"] for x in a["lifted"]] == ["after.lifted"]
    # 2.110 close on landing: the pass that closed WX-91, Now naming it; what holds WX-90's close
    assert item["closing"]["closed_by"]["rule"]["key"] == "close.landed"
    assert item["stands"]["scenario"] == "closed" and item["stands"]["landed"]["said"].startswith("Landed: wexby/api#96")
    assert req["closing"]["held"]["said"] == "Not closed after wexby/api#96 merged: WX-92 is still open."
    # 2.111 the landing: the commit the Reviewer passed, its land branch, the pull request; a refusal
    (land,) = item["landing"]["lands"]
    assert (land["change"], land["head"], land["branch"], land["from"]) == (
        "wexby/api#96", SHA["pass"], "land/WX-91", "agent/builder/wx-91")
    assert [r["rule"]["key"] for r in after["landing"]["refused"]] == ["lander.refused"]
    # 2.112 the review rounds against the cap, whose review counts
    (r,) = item["rounds"]
    assert (r["rounds"], r["cap"], r["over"], r["by"]) == (1, 2, None, ["Conductor", "Reviewer"])
    # the empty states: nothing of these on WX-60
    assert not (empty["starts"]["waiting"] or empty["starts"]["twins"] or empty["landing"]["lands"]
                or empty["after"]["said"] or empty["host"]["host"] or empty["closing"]["closed_by"])


def test_what_an_agent_hears_on_the_page_is_mand_brief_word_for_word(known):
    """The fold's words are what `mand brief` prints for the issue and the brief tool says (core.brief `brief_text`),
    and its facts what the tool gives (core.brief `facts`), over the watch's ledger: on work that waits for a release,
    host-session work with a consent, and an item."""
    from mandately.core import brief as core_brief
    pol = policy.load(known.rules)
    for key in ("WX-60", "WX-90", "WX-92"):
        hears = _issue(known, key)["hears"]
        led = SQLiteLedger(known.ledger)
        try:
            row = led.get(f"board:{key}")
            assert hears["words"] == core_brief.brief_text(key, None, row, pol, led)
            facts = json.loads(json.dumps(core_brief.facts(key, row, pol, led), default=str))
        finally:
            led.db.close()
        assert {k: hears[k] for k in facts if k != "asks"} == {k: v for k, v in facts.items() if k != "asks"}
        assert len(hears["asks"]) == len(facts["asks"])         # each ask's people by name on the page


KNOWN_SEEN = {  # what each of the three draws, by its hook: (tab, selector, the text it holds)
    "WX-90": [("overview", "[data-brief-words]", "Mandately: this session works on WX-90"),
              ("overview", "[data-consent-binds]", "It binds files wexby/api:api/refunds/*, wexby/web:admin/refunds/*"),
              ("overview", "[data-plan-check=live_path]", "Every outcome item has a live path: Outcome item 2"),
              ("overview", "[data-host-covers]", "The take covers WX-91 and WX-92."),
              ("overview", "[data-twins]", "At its admission it read like WX-60."),
              ("overview", "[data-typed-of=kind]", "Kind of work: feature, from the board's kind mark."),
              ("overview", "[data-close-held]", "Not closed after wexby/api#96 merged: WX-92 is still open.")],
    "WX-91": [("overview", "[data-now-line]", "Landed: wexby/api#96 as b2b2b2b on main."),
              ("overview", "[data-host-covered]", "take of WX-90 at"),
              ("work", "[data-land='wexby/api#96']", "Pushed unchanged to land/WX-91 from agent/builder/wx-91"),
              ("work", "[data-round-state=in_review]", "The review at in_review: 1 of 2 rounds of changes. The review that counts there is the Conductor's or the "
                                                   "Reviewer's."),
              ("work", "[data-run=b91]", "Agent builder@4; skills mandately-writing 3.")],
    "WX-92": [("overview", "[data-after-date]", "Its after names 2026-12-24."),
              ("overview", "[data-after-lifted]", "WX-91 closed, so WX-92 waits on it no more."),
              ("overview", "[data-start-waits=missed]", "Builder, mentioned by an agent at"),
              ("overview", "[data-plan-of]", "Item 2 of 2 in WX-90's plan."),
              ("work", "[data-land-refused]", "Not landed at c3c3c3c: main has it already.")],
}


def test_the_eleven_rows_draw_at_400_and_1280_px_light_and_dark(known, browser, tmp_path):
    """WX-90, WX-91 and WX-92 framed on the tabs that hold their rows, What an agent hears open, at both widths and
    schemes, as the headless check frames a screen: each row's words, its rule with its file, no console error and no
    sideways scroll. The frames are `issue-known-<key>-<tab>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set in that
    folder too."""
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(known, browser, width, scheme, into)
            try:
                for key, seen in KNOWN_SEEN.items():
                    view = f"issue:page:{key}"
                    frames.show(view)
                    p = frames.page.locator(f"[data-issue-page='{key}']")
                    p.locator(".ip-grid").wait_for()
                    p.locator(f"[data-hears='{key}'] .adv-h").click()
                    p.locator("[data-brief-words]").wait_for()
                    for tab in ("overview", "work"):
                        if tab == "work":
                            _on_tab(frames, key, "work")
                        for _, sel, text in (x for x in seen if x[0] == tab):
                            got = p.locator(sel).first.inner_text().replace("`", "")
                            assert text in got, (key, sel, got)
                        _framed(frames, view, f"issue-known-{key}-{tab}", wrong)
                    assert p.locator("[data-rounds] [data-rule]").count() >= 2
            finally:
                frames.page.close()
    assert wrong == {}, wrong


# --- the read side (core.reads): the issue page by index (from test_reads) -------------------------------------------
def test_the_issue_page_reads_its_lineage_by_index_and_shows_what_the_ledger_holds(team):
    seed(team)
    h, _ = sign_in(team, "tok-ann")
    page = _issue(team, "WX-9", headers=h)          # with What happened, a read of its own (STK-5472)
    pol = pytest.importorskip("mandately.core.policy").load(team.rules)
    led = SQLiteLedger(team.ledger)         # the page's read by index is the read of the whole ledger (cli/issue.py)
    # each person by name where the stack knows one (cli/page.py `Page.known`): Ann signed in, Cara did not
    names = {"ann@wexby.test": "Ann Smith", **core_names.names(pol, led, {"Ann@wexby.test": "Ann Smith"})}
    register = roles.load(team.rules)
    read = issue_cli.data(pol, led, "WX-9", datetime.datetime.fromisoformat(page["now"]), led, register)
    direct = json.loads(json.dumps(issue_cli.renamed(issue_cli.by_role(read, pol, register, led), names), default=str))
    for k in ("wish", "control", "pr_link"):
        page.pop(k)
    page["form"].pop("keys")
    page["form"].pop("may_release")
    assert page == direct
    words = page["words"]["last"]
    assert (words["hold"]["by"], words["go"]["by"]) == ("Ann Smith", "cara@wexby.test")
    assert call(team, "GET", "/api/issue?key=WX-404", headers=h)[0] == 404


# --- each word on the issue page equals its board word (STK-4495; section 2 rows 2.26 to 2.30, 2.38, 2.86) -------------
# The words the issue page draws (cards.tsx `WordsRow`: release, go, ship and hold on the issue; `AskCard`: each open
# ask's replies on its issue, an `appetite <n>` as Allow), given on the page against the same word said on the board,
# each from tests/test_inbox.py's seed (screens/test_inbox.py `same_as_on_board`): the pass after records the same rows
# and transitions, as the person.
ISSUE_WORDS = ("release", "go", "ship", "hold")             # WordsRow's, in its order
ISSUE_KEYS = ("WX-7", "WX-8", "WX-10", "WX-15", "WX-16", "WX-23", "WX-24", "WX-30")


def issue_drawn(pol, led, at) -> set[tuple[str, str]]:
    """(issue, text) of every word the issue page draws on ISSUE_KEYS: its four words, and each open ask's replies on
    the issue it asks on (an `appetite <n>` given as 6)."""
    from mandately.core import issues
    out = set()
    for key in ISSUE_KEYS:
        page = issues.page(pol, led, key, at)
        out |= {(key, w) for w in ISSUE_WORDS}
        for a in page["asks"]:
            if a["open"]:
                out |= {(a["on"], r) for r in a["replies"]}
                out |= {(a["on"], f"{a['appetite']['word']} 6")} if a["appetite"] else set()
    return out


ISSUE_BOARD_WORDS = sorted({(k, w) for k in ISSUE_KEYS for w in ISSUE_WORDS} | {
    ("WX-7", "rollback"), ("WX-7", "rollforward"), ("WX-15", "widen"), ("WX-15", "keep it out"),
    ("WX-16", "appetite 6"), ("WX-30", "zoom"), ("WX-30", "ok")})


def test_the_issue_pages_parity_list_holds_every_word_it_draws(tmp_path):
    from screens.test_inbox import replies_world
    at = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    pol, led = replies_world(tmp_path, at)
    assert issue_drawn(pol, led, at) == set(ISSUE_BOARD_WORDS)


@pytest.mark.parametrize("ref,text", ISSUE_BOARD_WORDS, ids=[f"{k}-{w}" for k, w in ISSUE_BOARD_WORDS])
def test_each_word_on_the_issue_page_records_the_transition_its_board_word_records(tmp_path, monkeypatch, ref, text):
    from screens.test_inbox import same_as_on_board
    same_as_on_board(tmp_path, monkeypatch, ref, text, drawn=issue_drawn)


# --- every ask state, drawn with the rule that puts it there (STK-4495; section 2 row 2.86) -----------------------------
ASK_STATE_RULES = {  # each state an ask row is in: its name on the page and the code that puts it there
    "open": ("Open", "core/asks.py", "opened"), "unposted": ("Not posted", "core/asks.py", "turned_away"),
    "answered": ("Answered", "core/asks.py", "answered"), "held": ("Held", "core/asks.py", "answered"),
    "repeated": ("Asked again", "core/timeouts.py", "mark"), "moved": ("Moot", "core/asks.py", "moot"),
    "withdrawn": ("Moot", "core/asks.py", "withdrawn")}


def asks_in_every_state(led, key: str, at: datetime.datetime) -> None:
    """An ask on `key` in each state core/policy.py `ASK_STATES` names, as the rows core.asks and core.timeouts keep."""
    for n, state in enumerate(ASK_STATE_RULES):
        closed = None if state in ("open", "unposted") else at - datetime.timedelta(minutes=n)
        word = {"answered": "go", "held": "hold"}.get(state)
        led.put(Row(id=f"board:{key}/asks/state-{state}", kind="ask", state=state,
                    opened=at - datetime.timedelta(hours=2), updated=closed or at, closed=closed,
                    outcome=None if closed is None else word or state, refs=[f"board:{key}"],
                    data={"needs": "go", "who": [OWNER], "what": f"An ask that is {state}.", "word": word,
                          "by": OWNER if word else None, "said_at": closed.isoformat() if word else None}))


def test_every_ask_state_is_read_with_the_rule_that_puts_it_there(tmp_path):
    """The issue page reads each ask's state, its name and what it says, with the code that puts it there, a rule
    that resolves; the Inbox reads the same for the open and unposted, and an issue asked the same twice with its
    rule."""
    from mandately.core import asks as core_asks, policy as core_policy
    from mandately.core.events import Actor, Event
    from screens.test_inbox import replies_world
    from test_inbox import _resolves, read
    at = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    pol, led = replies_world(tmp_path, at)
    asks_in_every_state(led, "WX-10", at)
    assert set(ASK_STATE_RULES) == set(core_policy.ASK_STATES)
    got = {a["status"]["state"]: a["status"] for a in issue_cli.data(pol, led, "WX-10", at)["asks"]}
    assert {s: (g["label"], g["rule"]["file"], g["rule"]["key"]) for s, g in got.items()} == ASK_STATE_RULES
    assert all(_resolves(g["rule"]) and g["says"] for g in got.values())
    core_asks.opened(core_asks.Ask(ref="WX-8", needs="go", who=[OWNER, "bo"], what="WX-8's change is held for your go.",
                                   why="", options=[("go", "it merges")], recommended="go", if_no_answer="it waits."),
                     Event("board", "issue.comment", at, "WX-8", Actor("mandately", "Mandately", "bot"), {},
                           id="multica:gate-8-again"), "classes.yml: C.merge", "c-8b", at, led)
    d = read(pol, led, at)
    unposted = next(i for i in d["now"] if i["issue"] == "WX-23")
    assert (unposted["state"]["state"], unposted["state"]["rule"]) == (
        "unposted", {"file": "core/asks.py", "key": "turned_away"}) and unposted["state"]["says"] in unposted["notes"]
    again = [i for i in d["now"] if i["issue"] == "WX-8"]
    assert again and all(i["repeated"]["rule"] == {"file": "core/health.py", "key": "_repeated_asks"} for i in again)
    assert all(_resolves(i["repeated"]["rule"]) for i in again)
    assert all(_resolves(i["deadline"]["rule"]) for i in d["now"] if i["deadline"])


def test_an_asks_deadline_is_its_works_time_limit_where_its_state_has_one(tmp_path):
    """With a `timeout_h` on the state the work waits in, the ask says when the work is asked about again, with that
    key; without one, that it has no deadline, naming the same key."""
    from mandately.core import inbox_reads
    from screens.test_inbox import replies_world
    from test_inbox import read, rules

    def timed(doc):
        doc["request"]["states"]["backlog"]["timeout_h"] = 6
    at = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    pol, led = replies_world(tmp_path / "team", at)
    before = next(i for i in read(pol, led, at)["now"] if i["issue"] == "WX-8")["deadline"]
    assert before == {"text": "No deadline: lifecycle.yml gives backlog no time limit, so it waits for an answer.",
                      "rule": {"file": "lifecycle.yml", "key": "request.states.backlog.timeout_h"}, "none": True}
    row = next(r for r in led.rows(kind="ask") if r.refs == ["board:WX-8"])
    got = inbox_reads.deadline(row, rules(tmp_path / "timed", lifecycle=timed), led, at)
    assert got["rule"] == {"file": "lifecycle.yml", "key": "request.states.backlog.timeout_h"}
    assert got["text"].startswith("WX-8 is asked about again at ") and got["text"].endswith(
        ", once it waits 6 hours in backlog."), got


@pytest.mark.parametrize("issues", ["Waits for a release"], indirect=True)
def test_the_issue_page_draws_every_closed_asks_state_with_its_rule_under_closed_asks(issues, browser, tmp_path):
    """Closed asks, folded at rest, draw each closed ask with how it closed and its rule; an open one says it is open,
    with its rule; at 400 and 1280 px, light and dark (`issue-page-asks-<width>-<scheme>.png`)."""
    from stack_page import open_fold
    led = SQLiteLedger(issues.ledger)
    try:
        asks_in_every_state(led, issues.key, issues.keeper.clock())
    finally:
        led.db.close()
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(issues, browser, width, scheme, into)
            try:
                frames.show(f"issue:page:{issues.key}")
                p = frames.page.locator(f"[data-issue-page='{issues.key}']")
                p.locator(".ip-grid").wait_for()
                for state in ("open", "unposted"):
                    line = p.locator(f"[data-ask='board:{issues.key}/asks/state-{state}'] [data-ask-state={state}]")
                    assert line.inner_text().startswith(ASK_STATE_RULES[state][0] + ":")
                    assert line.locator(".from").count() == 1
                open_fold(p, "Closed asks (5)")
                for state in ("answered", "held", "repeated", "moved", "withdrawn"):
                    line = p.locator(f"[data-closed-asks] [data-ask-state={state}]")
                    assert line.inner_text().startswith(ASK_STATE_RULES[state][0] + ":"), state
                    assert ASK_STATE_RULES[state][2] in line.locator(".from").inner_text(), state
                frames.save("issue-page-asks")
                found = frames.check(f"issue:page:{issues.key}")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("issues", ["Shipped"], indirect=True)
def test_this_issues_own_ask_review_and_pull_request_hold_their_rule_and_no_link_inside_their_button(issues, browser,
                                                                                                    tmp_path):
    """Row 2.118: this issue's own ask, review and pull request in the lineage are buttons that light their part. Their
    rules files have docs pages (the ask's `prices.yml`, the review's and the change's `lifecycle.yml`), yet nothing
    inside a button links one (no `a` in a `button`, axe nested-interactive), while the same rule outside a button
    links its page."""
    from mandately.cli import admin as admin_cli
    led = SQLiteLedger(issues.ledger)
    try:                                                    # a review on this issue, as the lineage test adds one
        row = led.get(f"board:{issues.key}")
        row.data["reviews"] = [*(row.data.get("reviews") or []), {
            "sha": "4d2e9b1" + "0" * 33, "word": "pass", "by": "reviewer@wexby.test", "name": "Reviewer",
            "at": (issues.keeper.clock() - datetime.timedelta(minutes=30)).isoformat()}]
        led.put(row)
    finally:
        led.db.close()
    frames = _Frames(issues, browser, 1280, "light", [tmp_path])
    try:
        frames.show(f"issue:page:{issues.key}")
        page = frames.page
        tree = page.locator("[data-main] .ip-tree")
        for kind, rule in (("ask", "prices.yml caps.agents.task"), ("review", "lifecycle.yml review"),
                           ("change", "lifecycle.yml changes")):
            node = tree.locator(f".node[data-kind={kind}] button:has([data-rule='{rule}'])")
            assert node.count() == 1 and admin_cli.docs(rule.split(" ")[0]), (kind, rule)
            assert node.locator("[data-docs-link]").count() == 0, (kind, rule)
        assert page.locator("a a, button a, [role=tab] a").count() == 0
        free = page.locator("[data-main] .from[data-rule^='lifecycle.yml '] a[data-docs-link]").first
        assert free.get_attribute("href") == admin_cli.docs("lifecycle.yml")
    finally:
        frames.page.close()
