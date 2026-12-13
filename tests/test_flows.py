"""Flows · Issues on the stack's page (STK-2976, board 26; UI4, UI8, UI10, UI11): the playbook and class switches, each
phase's last 14 days from the ledger (cli/flows.py), and a draft made on the page opened as one pull request through
the watch's git connection (POST /api/pull-request), with nothing saved on disk.

The stack is test_forming.py's (test_signin.py's rules, Ann the owner, Bo with release and go, Cara with no right) and
its git connection is test_proposals.py's, in memory; the GitHub write is test_lander.py's World."""
from __future__ import annotations

import difflib
import shutil
import threading
from datetime import datetime, timedelta, timezone

import pytest
import yaml

from mandately.cli import admin, flows, yamledit
from mandately.core import commands, metrics, phases, policy, proposals
from mandately.core.ledger import Row, SQLiteLedger, Transition
from conftest import no_default, private_pack
import test_phases as tp
from test_outcomes import rules
from test_lander import World
from test_proposals import REPO, Forge
from stack_page import snap
from test_signin import ENV, _signed_in, _view, call, current, multica, repo, sh, sign_in  # noqa: F401

PACK_PLAYBOOKS = (policy.DEFAULT_PACK / "playbooks.yml").read_text()


def start(repo, tmp_path, multica):  # noqa: F811
    """The page as `mand page` serves it, with a ledger and the watch's git connection, over the rules merged
    on main when it starts (the page copies them again at most every 30 seconds)."""
    state = tmp_path / "state"
    state.mkdir()
    SQLiteLedger(state / "ledger.db").db.close()
    forge = Forge()
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"),
                           git=lambda: (forge, REPO, srv.lock))
    srv.ledger, srv.rules, srv.forge, srv.lock = state / "ledger.db", state / "ui-rules", forge, threading.Lock()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def stack(repo, tmp_path, multica):  # noqa: F811 - the fixtures of the stack the page tests start
    srv = start(repo, tmp_path, multica)
    yield srv
    srv.shutdown()
    srv.server_close()


def draft(srv, h, path, ops):
    """The draft entry the page sends for `path`: its hash as the page read it, and its changes."""
    status, _, f = call(srv, "GET", f"/api/file?path={path}", headers=h)
    assert status == 200
    return {"path": path, "hash": f["hash"], "ops": ops}


BUILD = ["playbooks", "change", "phases", "3", "appetite"]          # the change playbook's build phase, by its number


def changed_lines(before: str, after: str) -> list[str]:
    return [x for x in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0)
            if x[:1] in "+-" and x[:3] not in ("+++", "---")]


# --- the pull request a draft opens ---------------------------------------------------------------------------------
def test_a_draft_opens_one_pull_request_with_only_its_lines_and_saves_nothing_on_disk(stack, repo):
    h, _ = sign_in(stack, "tok-ann")
    entry = draft(stack, h, "playbooks.yml", [{"op": "set", "key": BUILD, "value": 10}])
    status, _, got = call(stack, "POST", "/api/pull-request", {"files": [entry], "title": "the change playbook's build budget is 10 runs",
                                                                "notes": ["The change playbook's build budget is 10 runs"]}, h)
    assert status == 200, got
    assert (got["pull_request"], got["url"], got["held"]) == (f"{REPO}#1", f"https://git.example/{REPO}/pull/1", True)
    assert got["title"] == "Rules: the change playbook's build budget is 10 runs"
    [opened] = stack.forge.opened
    assert opened["path"] == ".mandately/playbooks.yml" and opened["branch"].startswith("mandately/rules-")
    assert changed_lines(PACK_PLAYBOOKS, opened["text"]) == [
        "-      - {name: build, produces: [a branch, a pull request, a summary], appetite: 12}",
        "+      - {name: build, produces: [a branch, a pull request, a summary], appetite: 10}"]
    assert "- The change playbook's build budget is 10 runs" in opened["body"] and "Ann Smith opened it" in opened["body"]
    assert "It merges on the owner's go." in opened["body"]                       # .mandately/* is an owner's path
    assert not (repo / ".mandately" / "playbooks.yml").exists() and not (stack.rules / "playbooks.yml").exists()
    status, _, again = call(stack, "POST", "/api/pull-request", {"files": [entry]}, h)     # the same draft opens once
    assert status == 409 and "an equal proposal is open" in again["error"] and len(stack.forge.opened) == 1


def test_a_draft_that_drops_a_block_phases_field_opens_one_pull_request_with_only_that_line(stack):
    h, _ = sign_in(stack, "tok-ann")
    entry = draft(stack, h, "playbooks.yml", [{"op": "remove", "key": ["playbooks", "change", "phases", "2", "optional"]}])
    status, _, got = call(stack, "POST", "/api/pull-request", {"files": [entry]}, h)
    assert status == 200, got
    [opened] = stack.forge.opened
    assert changed_lines(PACK_PLAYBOOKS, opened["text"]) == [
        "-        optional: a surface people see (a site or docs page, a screen, an email), or the consent names visual"]
    assert "optional" not in yaml.safe_load(opened["text"])["playbooks"]["change"]["phases"][2]


def test_a_draft_that_breaks_a_must_have_opens_nothing(stack):
    h, _ = sign_in(stack, "tok-ann")
    entry = draft(stack, h, "playbooks.yml", [{"op": "set", "key": ["checks"], "value": ["serves_outcome", "live_path"]}])
    status, _, got = call(stack, "POST", "/api/pull-request", {"files": [entry]}, h)
    assert status == 422 and got["error"].startswith("Nothing was opened. playbooks.yml") and "checks" in got["error"]
    assert stack.forge.opened == []


@pytest.fixture
def with_selection(repo, tmp_path, multica):  # noqa: F811
    """The stack over rules that hold the control plane's selection rows (private: skipped in public)."""
    shutil.copy(private_pack() / "selection.yml", repo / ".mandately" / "selection.yml")
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "--quiet", "-m", "The control plane's rows")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(repo, "git", "fetch", "--quiet")
    srv = start(repo, tmp_path, multica)
    yield srv
    srv.shutdown()
    srv.server_close()


def test_a_selection_rows_must_have_cannot_change(with_selection, repo):
    stack = with_selection
    h, _ = sign_in(stack, "tok-ann")
    rows = yaml.safe_load((repo / ".mandately" / "selection.yml").read_text())["admission"]
    assert rows[0]["when"] == ["metadata.ledger_kind in [ship, ask, accept]"]     # a must-have: never an agent's
    moved = [rows[1], rows[0], *rows[2:]]
    status, _, got = call(stack, "POST", "/api/pull-request",
                          {"files": [draft(stack, h, "selection.yml", [{"op": "set", "key": ["admission"], "value": moved}])]}, h)
    assert status == 422 and got["error"].startswith(
        "Nothing was opened. selection.yml: Admission keeps its must-have rows as they are"), got
    assert stack.forge.opened == []
    kept = [*rows[:-2], rows[-1]]                                                 # an ordinary row may go
    status, _, got = call(stack, "POST", "/api/pull-request",
                          {"files": [draft(stack, h, "selection.yml", [{"op": "set", "key": ["admission"], "value": kept}])]}, h)
    assert status == 200, got
    assert len(stack.forge.opened) == 1


@pytest.mark.parametrize("token, status, said", [
    ("tok-cara", 403, "this page is read-only for you"),
])
def test_a_person_with_no_right_opens_nothing(stack, token, status, said):
    h, _ = sign_in(stack, token)
    entry = draft(stack, h, "playbooks.yml", [{"op": "set", "key": BUILD, "value": 10}])
    got = call(stack, "POST", "/api/pull-request", {"files": [entry]}, h)
    assert got[0] == status and said in got[2]["error"] and stack.forge.opened == []


def test_a_draft_that_changes_nothing_or_a_git_connection_that_cannot_open_says_so(stack):
    h, _ = sign_in(stack, "tok-ann")
    same = draft(stack, h, "playbooks.yml", [{"op": "set", "key": BUILD, "value": 12}])
    status, _, got = call(stack, "POST", "/api/pull-request", {"files": [same]}, h)
    assert status == 400 and got["error"] == "The draft changes nothing, so there is no pull request to open."
    stack.forge.writes = False
    status, _, got = call(stack, "POST", "/api/pull-request",
                          {"files": [draft(stack, h, "playbooks.yml", [{"op": "set", "key": BUILD, "value": 10}])]}, h)
    assert status == 409 and got["error"] == ("Nothing was opened: the git connection's writes are off. Your draft "
                                              "stays on this page.")
    two = [draft(stack, h, "playbooks.yml", [{"op": "set", "key": BUILD, "value": 10}]),
           draft(stack, h, "classes.yml", [{"op": "set", "key": ["classes", "C"],
                                                  "value": {"name": "what users see", "start": "release", "merge": "alone", "ship": "ship"}}])]
    stack.forge.writes = True
    status, _, got = call(stack, "POST", "/api/pull-request", {"files": two}, h)   # this connection opens one file
    assert status == 409 and "one changed file only" in got["error"] and stack.forge.opened == [], got


def test_mand_admin_on_a_laptop_opens_no_pull_request(tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(policy.DEFAULT_PACK, root / ".mandately")
    srv = admin.serve(root, 0, token="t", announce=lambda _: None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, _, got = call(srv, "POST", "/api/pull-request", {"files": []}, {"X-Mand-Token": "t"})
        assert status == 403 and got["error"].startswith("A pull request opens from your stack's page")
        status, _, got = call(srv, "GET", "/api/flows", headers={"X-Mand-Token": "t"})
        assert status == 404 and "on your stack's page" in got["error"]
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_title_and_the_branch_of_a_drafts_pull_request():
    title, body = admin.pr_text("  the  change playbook's\nbuild budget  ", ["one", "", 3], [".mandately/a.yml"], "Ann", False)
    assert title == "Rules: the change playbook's build budget"
    assert body.splitlines()[:2] == ["What it changes:", "- one"] and body.endswith("The merge check decides the merge.")
    assert admin.pr_text(None, None, [".mandately/a.yml"], "Ann", True)[0] == "Rules: a change made on the page"
    assert admin.branch_for({"a.yml": "x"}) == admin.branch_for({"a.yml": "x"}) != admin.branch_for({"a.yml": "y"})


# --- the git connection's write of several files --------------------------------------------------------------------
def test_github_proposes_several_files_in_one_pull_request(tmp_path):
    world = World(tmp_path)
    got = world.forge().propose_files("wexby/api", {".mandately/a.yml": "a: 1\n", ".mandately/b.yml": "b: 2\n"}, "t", "b",
                                      "mandately/rules-x")
    assert got["ref"] == "wexby/api#31" and [m for m, _, _ in world.sent] == ["POST", "PUT", "PUT", "POST"]
    assert [p for m, p, _ in world.sent if m == "PUT"] == ["/repos/wexby/api/contents/.mandately/a.yml",
                                                           "/repos/wexby/api/contents/.mandately/b.yml"]


def test_github_refuses_a_delete_of_a_file_that_is_not_there_before_any_write(tmp_path):
    world = World(tmp_path)
    with pytest.raises(ValueError, match="nothing to delete"):
        world.forge().propose_files("wexby/api", {".mandately/a.yml": None}, "t", "b", "mandately/rules-x")
    assert world.sent == [] and world.branch("mandately/rules-x") is None


# --- a list item by its number (cli/yamledit.py) ---------------------------------------------------------------------
@pytest.mark.parametrize("op, path, value, lines", [
    ("set", ("playbooks", "epic", "phases", "3", "appetite"), 10,
     ["-      - {name: build, produces: [builds, steps for what only a person can do], appetite: 12}",
      "+      - {name: build, produces: [builds, steps for what only a person can do], appetite: 10}"]),
    ("set", ("playbooks", "epic", "phases", "0", "who"), {"*": "release", "D": "alone", "E": "owner"},
     ['-        who: {"*": release, D: alone, E: alone}', '+        who: {"*": release, D: alone, E: owner}']),
    ("put", ("playbooks", "change", "phases", "4", "appetite"), 2,
     ["-      - {name: review, produces: [an approved commit, review notes]}",
      "+      - {name: review, produces: [an approved commit, review notes], appetite: 2}"]),
    ("put", ("playbooks", "change", "phases", "2", "appetite"), 2, ["+        appetite: 2"]),
    ("set", ("playbooks", "change", "phases", "0", "name"), "release", []),
    ("remove", ("playbooks", "change", "phases", "1", "appetite"), None,
     ["-      - {name: plan, produces: [a brief, a dispatch], appetite: 3}",
      "+      - {name: plan, produces: [a brief, a dispatch]}"]),
    ("remove", ("playbooks", "change", "phases", "2", "optional"), None,              # a phase written as a block
     ["-        optional: a surface people see (a site or docs page, a screen, an email), or the consent names visual"]),
    ("remove", ("playbooks", "change", "phases", "6", "who"), None, ['-        who: {"*": release}']),
])
def test_yamledit_changes_one_phase_by_its_number_and_keeps_every_other_line(op, path, value, lines):
    out = yamledit.remove(PACK_PLAYBOOKS, path) if op == "remove" else getattr(yamledit, {"set": "set_value", "put": "put"}[op])(
        PACK_PLAYBOOKS, path, value)
    assert changed_lines(PACK_PLAYBOOKS, out) == lines
    doc = yaml.safe_load(out)
    got = doc
    for k in path[:-1]:
        got = got[int(k)] if k.isdigit() else got[k]
    assert (path[-1] not in got) if op == "remove" else got[path[-1]] == value


def test_yamledit_says_when_a_list_item_is_not_there():
    with pytest.raises(yamledit.EditError, match="not found"):
        yamledit.set_value(PACK_PLAYBOOKS, ("playbooks", "change", "phases", "40", "appetite"), 1)


# --- each phase's last 14 days ---------------------------------------------------------------------------------------
NOW = datetime(2026, 11, 9, 12, tzinfo=timezone.utc)


def test_work_with_no_playbook_runs_the_default_so_the_page_counts_it(tmp_path):
    """STK-3179: with the pack's `default`, no item is without a playbook; a set one wins; with none, today's line."""
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    pol = policy.load(d)
    led = SQLiteLedger()
    filed = NOW - timedelta(days=3)
    for key, data in (("WX-8", {"playbook": "change"}), ("WX-9", {}), ("WX-10", {"playbook": "epic"})):
        led.put(Row(id=f"board:{key}", kind="request", state="backlog", opened=filed, updated=filed, data=data))
    got = flows.data(pol, led, [], NOW)
    assert got["untyped"] == 0
    assert got["playbooks"]["change"]["release"][2] == ["Waiting now", "2"]
    assert got["playbooks"]["epic"]["shape"][2] == ["Waiting now", "1"]
    assert "playbook" not in led.get("board:WX-9").data
    got = flows.data(no_default(pol), led, [], NOW)
    assert got["untyped"] == 1 and got["playbooks"]["change"]["release"][2] == ["Waiting now", "1"]


def test_each_phase_counts_what_the_ledger_attributes_and_a_phase_with_nothing_says_so(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    pol = no_default(policy.load(d))
    led = SQLiteLedger()
    filed = NOW - timedelta(days=3)
    led.put(Row(id="board:WX-7", kind="request", state="in_progress", opened=filed, updated=NOW, impact="C",
                data={"playbook": "change"}))
    led.record(Transition("board:WX-7", filed, "backlog", "bo@wexby.test", "person", event="e1"))
    led.record(Transition("board:WX-7", filed + timedelta(hours=2), "backlog", "ann@wexby.test", "person", event="e2",
                          verdict="proceed", rule="command.release"))
    led.put(Row(id="board:WX-8", kind="request", state="backlog", opened=filed, updated=NOW, data={"playbook": "change"}))
    led.put(Row(id="board:WX-9", kind="request", state="backlog", opened=filed, updated=filed))   # no playbook
    led.put(Row(id="git:wexby/api#4", kind="land", state="merged", opened=filed + timedelta(hours=3),
                updated=filed + timedelta(hours=5), closed=filed + timedelta(hours=5), outcome="merged",
                data={"issue": "WX-7"}))
    led.record(Transition("git:wexby/api#4", filed + timedelta(hours=3), "open", "bo@wexby.test", "person", event="p1"))
    led.record(Transition("git:wexby/api#4", filed + timedelta(hours=5), "merged", "bo@wexby.test", "person",
                          event="p2"))
    got = flows.data(pol, led, [], NOW)
    change = got["playbooks"]["change"]
    assert change["release"] == [["Median wait for release", "2.0 h"], ["Released", "1"], ["Waiting now", "1"]]
    assert change["merge"] == [["Merged", "1"], ["Median from opened to merged", "2.0 h"]]
    assert change["design"] == []                                                  # nothing recorded for it
    assert change["follow_ups"][:3] == [["Median time in it", "none yet"], ["Ended", "0"], ["In it now", "1"]]
    assert got["playbooks"]["epic"]["shape"] == [["Median wait for release", "none yet"], ["Released", "0"],
                                                 ["Waiting now", "0"]]
    assert got["untyped"] == 1 and got["days"] == 14


def test_a_phase_counts_merged_changes_as_the_report_does(tmp_path):
    """One definition: a phase's "opened to merged" is `measure`'s over the same changes and window, from the change's
    `open` transition to its first merge, never the row's opening or its close."""
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    pol = policy.load(d)
    led = SQLiteLedger()
    filed = NOW - timedelta(days=4)
    led.put(Row(id="board:WX-7", kind="request", state="in_progress", opened=filed, updated=NOW,
                data={"playbook": "change"}))
    for n, (drafted, opened, merged, closed) in enumerate([(1, 3, 5, 30), (2, 2, 9, 9), (0, 40, 46, 46)]):
        rid = f"git:wexby/api#{n}"
        led.put(Row(id=rid, kind="land", state="merged", opened=filed + timedelta(hours=drafted),
                    updated=filed + timedelta(hours=closed), closed=filed + timedelta(hours=closed), outcome="merged",
                    data={"issue": "WX-7"}))
        led.record(Transition(rid, filed + timedelta(hours=opened), "open", "bo@wexby.test", "person", event=f"o{n}"))
        led.record(Transition(rid, filed + timedelta(hours=merged), "merged", "bo@wexby.test", "person",
                              event=f"m{n}"))
    since = NOW - timedelta(days=flows.DAYS)
    report = metrics.measure(pol, led, since, NOW)
    phase = metrics.phases(pol, led, since, NOW, [], only={"board:WX-7"})
    assert (phase["open_to_merge_median_h"], phase["open_to_merge_n"], phase["merged_changes"]) == \
        (report["open_to_merge_median_h"], report["open_to_merge_n"], report["merged_changes"]) == (6.0, 3, 3)
    assert flows.data(pol, led, [], NOW)["playbooks"]["change"]["merge"] == [
        ["Merged", "3"], ["Median from opened to merged", flows.span(report["open_to_merge_median_h"])]]
    assert metrics.phases(pol, led, since, NOW, [], only=set())["merged_changes"] == 0     # another playbook's


@pytest.mark.parametrize("hours, said", [(None, "none yet"), (0.2, "12 min"), (5, "5.0 h"), (72, "3.0 d")])
def test_a_span_reads_as_minutes_hours_or_days(hours, said):
    assert flows.span(hours) == said


def test_flows_reads_each_phase_for_a_signed_in_person(stack):
    h, _ = sign_in(stack, "tok-cara")                       # reading needs no right
    status, _, got = call(stack, "GET", "/api/flows", headers=h)
    assert status == 200 and got["as_of"] is None and "playbooks" not in got    # built behind: nothing kept yet
    status, _, got = current(stack, "/api/flows", headers=h)
    assert status == 200 and set(got["playbooks"]) == {"change", "epic", "measurement", "incident", "rollout"}
    assert got["playbooks"]["change"]["release"][1] == ["Released", "0"]


# --- the screen: every control fired --------------------------------------------------------------------------------
def nb(page, key):
    """A switched-off element's words and its issue's link, as the page draws them."""
    el = page.locator(f".nb:has([data-issue])").filter(has_text=admin.NOT_BUILT[key]["what"]).first
    assert el.inner_text() == f"Not built yet: {admin.NOT_BUILT[key]['what']}, {admin.NOT_BUILT[key]['issue']}"
    return el.locator("a[data-issue]").get_attribute("href")


# --- every phase the ledger attributes through the core's phase definition (STK-3113) ------------------------------
def seeded(tmp_path) -> tuple[policy.PolicySet, SQLiteLedger]:
    """One item of each playbook, each phase ended by what the ledger records: an answer said on the board (change's
    design and follow ups, measurement's decide), agent runs (measure, read, diagnose), a person's step (act), an
    incident (alert) and an issue under it closed (fix), and a train with its box check (collect, pin, verify, live
    check). The project is in business as usual, which here also turns on design and act."""
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    next(s for s in doc["projects"]["stages"] if s["name"] == "business_as_usual")["turns_on"] += ["design", "act"]
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    pol, led = policy.load(d), SQLiteLedger()
    at, apply, filed = tp.at, tp.apply, tp.filed

    def say(h, key, text, who=tp.PERSON):
        apply(pol, led, "issue.comment", h, key, who, text=text)

    def ran(rid, key, h):
        led.put(Row(id=rid, kind="run", state="done", opened=at(h - 0.5), updated=at(h), closed=at(h),
                    data={"request": key}))

    tp.stage(led, "business as usual")
    filed(pol, led, "CH-1", 0, "change")
    say(1, "CH-1", "release")
    filed(pol, led, "CH-2", 2, parent="CH-1")
    apply(pol, led, "issue.status", 3, "CH-2", tp.PLANNER, **{"from": "todo", "to": "in_progress"})   # the plan ends
    say(4, "CH-1", "changes: the header is off")        # sends design back: counted, ends nothing
    say(6, "CH-1", "ok")
    say(8, "CH-1", "park")
    filed(pol, led, "ME-1", 0, "measurement")
    say(1, "ME-1", "release")
    ran("run:m1", "ME-1", 5)
    ran("run:m2", "ME-1", 7)
    say(9, "ME-1", "adopt")
    filed(pol, led, "IN-1", 0, "incident")
    led.put(Row(id="incident:grafana:x@1", kind="incident", state="resolved", opened=at(1), updated=at(4),
                data={"issue": "IN-1"}))
    led.record(Transition("incident:grafana:x@1", at(4), "resolved", "mandately", "bot", event="i2"))
    ran("run:i1", "IN-1", 2)
    led.put(Row(id="step:IN-9", kind="step", state="done", opened=at(2), updated=at(3), closed=at(3),
                data={"request": "IN-1"}))
    filed(pol, led, "IN-2", 5, parent="IN-1")
    apply(pol, led, "issue.status", 6, "IN-2", tp.PERSON, **{"from": "todo", "to": "done"})
    filed(pol, led, "RO-1", 0, "rollout")
    led.put(Row(id="mandately:train/w1", kind="ship", state="shipped", opened=at(2), updated=at(5),
                refs=["board:RO-1"], data={"via": "train", "metadata": {"train_members": []}, "word": {"issue": "RO-1"}}))
    led.record(Transition("mandately:train/w1", at(5), "shipped", "mandately", "bot", event="t2"))
    led.put(Row(id="git:acme/api#9", kind="land", state="open", opened=at(1.5), updated=at(3), data={"issue": "RO-1"}))
    led.record(Transition("git:acme/api#9", at(3), "open", "mandately", "bot", event="box:k#verdict", verdict="record",
                          rule="minter.verdict", reason="Verified on box: pass (exit 0) for acme/api@abc123"))
    say(4, "RO-1", "ship")
    return pol, led


def test_every_phase_counts_its_last_14_days_through_the_phase_definition(tmp_path):
    pol, led = seeded(tmp_path)
    got = flows.data(pol, led, [], tp.at(30))["playbooks"]
    assert got["change"]["design"] == [["Median time in it", "3.0 h"], ["Ended", "1"], ["In it now", "1"],
                                       ["Said ok", "1"], ["Sent back", "1"]]      # CH-2, under CH-1, is in it now
    assert got["change"]["follow_ups"] == [["Median time in it", "2.0 h"], ["Ended", "1"], ["In it now", "0"],
                                           ["Released", "0"], ["Parked", "1"], ["Dropped", "0"]]
    assert got["measurement"]["measure"] == [["Median time in it", "4.0 h"], ["Ended", "1"], ["In it now", "0"]]
    assert got["measurement"]["read"] == [["Median time in it", "2.0 h"], ["Ended", "1"], ["In it now", "0"]]
    assert got["measurement"]["decide"] == [["Median time in it", "2.0 h"], ["Ended", "1"], ["In it now", "0"],
                                            ["Adopted", "1"], ["Stayed", "0"], ["Stopped", "0"]]
    assert [got["incident"][p][1] for p in ("diagnose", "act", "fix")] == [["Ended", "1"]] * 3
    assert [got["incident"][p][0][1] for p in ("diagnose", "act", "fix")] == ["1.0 h", "1.0 h", "2.0 h"]
    assert [got["rollout"][p][0][1] for p in ("collect", "pin", "verify", "live_check")] == \
        ["2.0 h", "1 min", "1.0 h", "1.0 h"]                 # the train both collects and pins: pin takes no time
    assert all(got["rollout"][p][1:] == [["Ended", "1"], ["In it now", "0"]]
               for p in ("collect", "pin", "verify", "live_check"))
    for p in ("design", "check", "switch_on", "follow_ups"):              # nothing ran the epic playbook
        assert got["epic"][p] == []
    w = phases.where(led.get("board:RO-1"), pol, led)
    assert [(s.name, s.by) for s in w.steps] == [("collect", "train"), ("pin", "train"), ("verify", "box check"),
                                                 ("ship", "ship"), ("live_check", "live")]
    assert flows.data(pol, led, [], tp.at(30 + 24 * 15))["playbooks"]["change"]["follow_ups"] == []   # out of the window


def test_an_answer_is_a_persons_word_for_the_phase_it_ends(tmp_path):
    pol, led = seeded(tmp_path)
    ts = [(t.rule, t.verdict) for t in led.transitions("board:CH-1")]
    assert ("answer.change.design.changes", "proceed") in ts and ("answer.change.follow_ups.park", "proceed") in ts
    tp.filed(pol, led, "CH-3", 20, "change")
    tp.apply(pol, led, "issue.comment", 21, "CH-3", text="release")
    tp.apply(pol, led, "issue.comment", 22, "CH-3", tp.PLANNER, text="drop")       # an agent: follow ups is release's
    tp.apply(pol, led, "issue.comment", 23, "CH-3", text="Ok, I will look")       # a sentence: no answer
    last = list(led.transitions("board:CH-3"))[-2:]
    assert (last[0].rule, last[0].verdict) == ("answer.change.follow_ups.drop", "refuse")
    assert last[0].reason.endswith("follow ups ends on the word of whoever holds `release`.")
    assert (last[1].rule, last[1].verdict) == ("", "record")
    assert phases.where(led.get("board:CH-3"), pol, led).now == "plan"


@pytest.mark.parametrize("text, said", [("ok", ("ok", "")), ("**OK**.", ("ok", "")), ("stay off", ("stay_off", "")),
                                        ("`stay_off`: the bar was missed", ("stay_off", "the bar was missed")),
                                        ("Ok, I will look", None), ("stop the deploy", None), ("release", None)])
def test_an_answer_reads_as_a_command_does(text, said):
    assert commands.answer(text, {"ok", "stay_off", "stop", "release"}) == said


def test_three_same_answers_at_a_phase_form_the_rule_line_they_would_change(tmp_path):
    pol, led = seeded(tmp_path)
    for n, key in enumerate(["CH-4", "CH-5"]):
        tp.filed(pol, led, key, 40 + n, "change")
        tp.apply(pol, led, "issue.comment", 41 + n, key, text="release")
        tp.apply(pol, led, "issue.comment", 43 + n, key, text="park")
    (f,) = [f for f in proposals.forming(pol, led) if f.phase == "follow_ups"]
    assert (f.rule, f.phase, f.word, f.count, f.of, f.state, f.issues, f.path) == (
        "playbooks.change.follow_ups.who.C", "follow_ups", "park", 3, 3, "ready", ["CH-1", "CH-4", "CH-5"],
        ".mandately/playbooks.yml")
    assert f.title == "Class C change work moves past follow ups without a word from whoever holds release"
    (p,) = [p for p in proposals.due(pol, led) if p.playbook]                  # the others have 1 answer each
    assert [x.replace(" ", "") for x in changed_lines(pol.source["playbooks.yml"], p.text)] == ["+C:alone"]  # block
    assert yaml.safe_load(p.text)["playbooks"]["change"]["phases"][6]["who"] == {"*": "release", "C": "alone"}
    assert "On 3 issues, the answer was `park`" in p.body() and "follow ups of class C work" in p.body()
    forge = Forge()
    opened = proposals.propose_one(pol, led, forge, REPO, p.rule, tp.at(50), by="Ann")
    assert opened.ref == f"{REPO}#1" and forge.opened[0]["path"] == ".mandately/playbooks.yml"
    assert [x.state for x in proposals.forming(pol, led) if x.phase == "follow_ups"] == ["open"]


@pytest.mark.parametrize("book, phase, klass, lines", [
    ("change", "design", "D", ['-        who: {"*": owner}', '+        who: {"*": owner, D: alone}']),
    ("epic", "design", "C", ['-        who: {"*": owner}', '+        who: {"*": owner, C: alone}']),       # the 2nd
    ("change", "merge", "C", ['-        who: {"*": go, D: alone, E: alone}',
                              '+        who: {"*": go, D: alone, E: alone, C: alone}']),
    ("epic", "switch_on", "C", ['-        who: {"*": owner}', '+        who: {"*": owner, C: alone}']),
])
def test_the_who_line_of_one_phase_changes_and_every_other_line_stays(book, phase, klass, lines):
    text, _, _ = proposals.edit_who(PACK_PLAYBOOKS, book, phase, klass, "alone")
    assert changed_lines(PACK_PLAYBOOKS, text) == lines
    who = next(p for p in yaml.safe_load(text)["playbooks"][book]["phases"] if p["name"] == phase)["who"]
    assert who[klass] == "alone"


def test_a_who_that_reads_alone_already_changes_nothing():
    assert proposals.edit_who(PACK_PLAYBOOKS, "change", "merge", "D", "alone") is None


def follow_ups_parked(srv, issues, now) -> None:
    """Class C change issues, each released and then its follow ups parked by Ann, as the watch kept them."""
    led = SQLiteLedger(srv.ledger)
    try:
        for i, key in enumerate(issues):
            filed = now - timedelta(hours=10 - i)
            rid = f"board:{key}"
            led.put(Row(id=rid, kind="request", state="in_progress", opened=filed, updated=now, impact="C",
                        data={"playbook": "change"}))
            led.record(Transition(rid, filed + timedelta(hours=1), "todo", "ann@wexby.test", "person", event=f"{key}r",
                                  verdict="proceed", rule="command.release"))
            led.record(Transition(rid, filed + timedelta(hours=3), "todo", "ann@wexby.test", "person", event=f"{key}p",
                                  verdict="proceed", rule="answer.change.follow_ups.park"))
    finally:
        led.db.close()


def test_a_phase_shows_its_numbers_and_its_rules_forming_where_it_was_switched_off(stack, browser, tmp_path):
    follow_ups_parked(stack, ["WX-1", "WX-2", "WX-3"], datetime.now(timezone.utc))
    page = _signed_in(stack, browser, width=1440)
    try:
        _view(page, "flow:request")
        path = page.get_by_role("tablist", name="The playbook's phases")
        path.locator(".pstep", has_text="follow ups").click()
        detail = page.locator("[data-phase=follow_ups]")
        detail.locator("[data-ev]").first.wait_for()
        assert detail.locator("[data-ev]").all_inner_texts() == [
            "Median time in it 2.0 h", "Ended 3", "In it now 0", "Released 0", "Parked 3", "Dropped 0"]
        assert detail.locator("[data-evidence=none]").count() == 0 and page.locator(".nb", has_text="this phase").count() == 0
        row = detail.locator("[data-forming-rule='playbooks.change.follow_ups.who.C']")
        row.wait_for()
        assert row.locator("[data-count]").get_attribute("data-count") == "3 of 3"
        assert row.locator(".s-row-t").inner_text() == \
            "Class C change work moves past follow ups without a word from whoever holds release"
        row.get_by_role("button", name="Propose", exact=True).click()
        assert ".mandately/playbooks.yml" in row.locator(".q").inner_text()
        row.locator(".confirm").get_by_role("button", name="Open the pull request").click()
        page.locator("[data-proposed]").wait_for()
        snap(page, tmp_path / "follow-ups.png", full_page=True)
        [opened] = stack.forge.opened
        assert opened["path"] == ".mandately/playbooks.yml"
        assert changed_lines(PACK_PLAYBOOKS, opened["text"]) == ['-        who: {"*": release}',
                                                                 '+        who: {"*": release, C: alone}']
        assert "adds the default pack's" in opened["body"]               # the rules hold no playbooks.yml of their own
        assert page.errors == []
    finally:
        page.close()


# --- Flows > Issues edited in place (STK-4066) ------------------------------------------------------------------------
def test_flows_issues_edits_each_value_in_place_and_opens_it_as_a_pull_request(stack, repo, browser, tmp_path):
    """The run budget is a field (today's Propose, now the setting): its one line, what it changes in words, and one pull
    request of playbooks.yml with that line. Change whose word opens the exit words and whose word by class in place, and
    a change the check refuses says why with its pull request off. Under Advanced, Edit rules opens the plan checks' order
    and the lifecycle editor: any state of any of the four kinds, with how many sit in it now, each field a setting."""
    page = _signed_in(stack, browser, width=1440)
    try:
        _view(page, "flow:request")
        path = page.get_by_role("tablist", name="The playbook's phases")
        path.locator(".pstep", has_text="build").click()
        detail = page.locator("[data-phase=build]")
        budget = detail.locator("[data-setting='playbooks.yml playbooks.change.phases.3.appetite']")
        budget.locator("[data-setting-layers]").wait_for()
        assert budget.get_by_label("Run budget").input_value() == "12"
        assert budget.locator("[data-setting-layers] [data-counts]").inner_text() == \
            "the default pack · packs/default/playbooks.yml · 12 · this one counts"
        budget.get_by_label("Run budget").fill("10")
        budget.locator("[data-setting-change] .diff").wait_for()
        assert budget.locator("[data-setting-says]").inner_text() == (
            "The change playbook's build budget is 10 runs: past it, the work is held and whoever holds release is asked.")
        assert budget.locator("[data-setting-missing]").inner_text() == \
            "Your folder has no playbooks.yml: this writes the default pack's with your change."
        budget.locator("[data-setting-open]").click()
        budget.get_by_role("button", name="Open the pull request").click()
        budget.locator("[data-pr-opened]").wait_for()
        [opened] = stack.forge.opened
        assert opened["path"] == ".mandately/playbooks.yml"
        assert changed_lines(PACK_PLAYBOOKS, opened["text"]) == [
            "-      - {name: build, produces: [a branch, a pull request, a summary], appetite: 12}",
            "+      - {name: build, produces: [a branch, a pull request, a summary], appetite: 10}"]
        assert not (repo / ".mandately" / "playbooks.yml").exists()

        # merge: Change whose word opens the exit words and whose word by class, each a setting
        path.locator(".pstep", has_text="merge").click()
        detail = page.locator("[data-phase=merge]")
        assert detail.locator("[data-setting]").count() == 0                    # read-only until it is asked for
        detail.get_by_role("button", name="Change whose word").click()
        who = detail.locator("[data-setting='playbooks.yml playbooks.change.phases.5.who.C']")
        who.locator("[data-setting-layers]").wait_for()
        who.get_by_label("what users see", exact=True).select_option(label="owner")
        who.locator("[data-setting-change] .diff").wait_for()
        assert who.locator("[data-setting-says]").inner_text() == \
            "For what users see work, the owner (Ann Smith) says go to end merge."
        assert who.locator(".diff").inner_text().split("\n")[-1].endswith("+        who: {'*': go, D: alone, E: alone, C: owner}")
        exit_ = detail.locator("[data-setting='playbooks.yml playbooks.change.phases.5.exit']")
        exit_.locator("[data-setting-layers]").wait_for()
        exit_.get_by_role("button", name="Take go off").click()                  # its who stays: refused, in words
        exit_.locator("[data-setting-problem]").wait_for()
        assert exit_.locator("[data-setting-problem]").inner_text() == ("The check refuses it: playbooks.yml: "
            "playbooks.change.phases[5].who names who says the phase's exit words, and it has no exit")   # `exit` as code
        assert exit_.locator("[data-setting-open]").is_disabled()
        snap(page, tmp_path / "merge-in-place.png", full_page=True)

        # build's Advanced: Edit rules opens the lifecycle editor's fields; a build's state, by its count now
        path.locator(".pstep", has_text="build").click()
        page.locator("[data-core=ph-change-build] .adv-h").click()
        editor = page.locator("[data-lifecycle]")
        editor.get_by_label("Which kind of work").get_by_role("radio", name="Builds").click()
        editor = page.locator("[data-lifecycle=build]")
        assert editor.locator("[data-in-state=in_progress]").inner_text().isdigit()
        assert editor.locator("input, select").count() == 0                     # read-only until Edit rules
        page.locator("[data-core=ph-change-build]").get_by_role("button", name="Edit rules").click()
        editor.locator("[data-pick-state=in_progress]").click()
        hours = editor.locator("[data-setting='lifecycle.yml build.states.in_progress.timeout_h']")
        hours.locator("[data-setting-layers]").wait_for()
        hours.get_by_label("Hours it may wait").fill("6")
        hours.locator("[data-setting-change] .diff").wait_for()
        assert hours.locator("[data-setting-says]").inner_text() == "Hours it may wait: 6, was not set."
        hours.locator("[data-setting-open]").click()
        hours.get_by_role("button", name="Open the pull request").click()
        hours.locator("[data-pr-opened]").wait_for()
        assert changed_lines((repo / ".mandately" / "lifecycle.yml").read_text(), stack.forge.opened[1]["text"]) == [
            "-    in_progress: {owner: assignee, category: started}",
            "+    in_progress: {owner: assignee, category: started, timeout_h: 6}"]
        snap(page, tmp_path / "lifecycle-editor.png", full_page=True)

        # plan's Advanced: the plan checks' order, one pick, every row a must-have
        path.locator(".pstep", has_text="plan").click()
        page.locator("[data-core=ph-change-plan] .adv-h").click()
        page.get_by_label("plan: which table").get_by_role("radio", name="The plan's checks").click()
        checks = page.locator("[data-table=checks]")
        assert checks.locator("tr.locked").count() == 4 and checks.locator(".badge").count() == 4
        order = checks.locator("[data-checks-order] [data-setting]")
        order.locator("[data-setting-layers]").wait_for()
        order.get_by_label("The order the checks ask in").select_option(label="serves_outcome, live_path, build_waits_on_building")
        order.locator("[data-setting-change] .diff").wait_for()
        assert order.locator("[data-setting-says]").inner_text().startswith("Where two checks find something on one issue")
        assert page.errors == []
    finally:
        page.close()
