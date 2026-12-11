"""`mand`: init opens a pull request with the answers as a change to the pack, nothing runs until it merges, watch
records on the ledger, baseline is kept once, report formats core.metrics. Fake adapters stand in for lane B's."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import OWN, FakeBoard, FakeForge, private_pack
import mandately
from mandately import baseline, cli
from mandately.cli import check, init, local
from mandately.cli.yamledit import EditError, rename, set_value
from mandately.adapters import github
from mandately.cli import common
from mandately.cli import init_command
from mandately.cli import report as report_cli
from mandately.cli import runner as runner_cli
from mandately.cli import watch_lines
from mandately.core import agents, policy
from mandately.core import roles as core_roles
from mandately.core.events import Actor, Event

SRC = Path(__file__).resolve().parents[1] / "src" / "mandately"
PACK = SRC / "packs" / "default"
T0 = datetime(2026, 10, 12, 9, 0, tzinfo=timezone.utc)   # a Monday in the past
ANN = Actor("ann@wexby.test", "Ann Smith")
CLAUDE = Actor("Claude", "Claude", "agent")
STATUSES = [{"key": "backlog", "name": "Backlog", "category": "backlog"},
            {"key": "doing", "name": "Doing", "category": "in_progress"},
            {"key": "review", "name": "In review", "category": "in_review"},
            {"key": "shipped", "name": "Shipped", "category": "done"},
            {"key": "wontdo", "name": "Won't do", "category": "cancelled"}]


# --- yamledit ----------------------------------------------------------------------------------------------------
def test_a_mapping_that_goes_on_over_two_lines_changes_only_its_value():
    text = ("classes:\n"
            "  D: {name: internal and reversible, start: alone, merge: alone,   # CI, docs: review and green checks\n"
            "      consent: [scope, keys]}\n"
            "  E: {name: read and report, start: alone}   # start: alone, in a comment\n")
    out = set_value(text, "classes.D", {"name": "internal and reversible", "start": "release", "merge": "alone", "consent": ["scope", "keys"]})
    assert out == text.replace("start: alone, merge", "start: release, merge", 1)          # its two lines and comment stay
    out = set_value(text, "classes.E", {"name": "read and report", "start": "release"})
    assert out.splitlines()[3] == "  E: {name: read and report, start: release}   # start: alone, in a comment"   # never the comment's


def test_a_rename_keeps_the_keys_place_its_value_and_its_comment():
    """A state's new name (STK-3121, board 6): the key renamed on its own line, never moved to the end of its block."""
    text = (PACK / "lifecycle.yml").read_text()
    out = rename(text, ("change", "states", "open"), "opened")
    assert list(yaml.safe_load(out)["change"]["states"]) == ["opened", "reviewed", "approved", "merged", "closed", "reverted"]
    assert out.count("\n") == text.count("\n") and out.replace("    opened: {category: started}", "    open: {category: started}", 1) == text
    out = rename(text, ("change", "events", "pr.approved"), "pr.passed")       # a key with its comment
    assert "    pr.passed: approved     # a review that approves\n" in out
    for path, to, says in [(("change", "states", "gone"), "x", "not found"), (("change", "states", "open"), "merged", "there already"),
                           (("change", "states", "open"), "two words", "is no name")]:
        with pytest.raises(EditError, match=says):
            rename(text, path, to)


def test_an_edit_replaces_one_value_and_keeps_every_comment():
    text = (PACK / "people.yml").read_text()
    out = set_value(text, ("roles", "go"), [("annsmith", "Ann Smith")], block=True)
    assert yaml.safe_load(out)["roles"]["go"] == ["annsmith"]
    assert "  go:                     # may say go: a held change then merges\n    - annsmith  # Ann Smith\n" in out
    assert out.count("\n") == text.count("\n") + 1          # one line added, nothing else moved
    for line in text.splitlines():
        if not line.lstrip().startswith("go:"):
            assert line in out


def test_an_edit_writes_flow_lists_mappings_and_empty_values():
    t = "a: [x]   # keep me\nb:\n  c: {d: 1}\n"
    assert set_value(t, "a", ["y", "z"]).startswith("a: [y, z]  # keep me\n")
    out = set_value(t, ("b", "c"), {"k": "v", "doing": "in_progress"})
    assert yaml.safe_load(out)["b"]["c"] == {"k": "v", "doing": "in_progress"}
    assert yaml.safe_load(set_value(t, "a", []))["a"] == []
    assert yaml.safe_load(set_value("e: {}  # n\n", "e", {}))["e"] == {}


def test_an_unchanged_value_leaves_the_text_alone_and_kept_items_keep_their_lines():
    text = (PACK / "sensitive.yml").read_text()
    assert set_value(text, "go_paths", [".mandately/*", ".github/workflows/*", "infra/*", "skills/*", ".claude/skills/*"],
                     block=True) == text
    out = set_value(text, "go_paths", [".mandately/*", "infra/*", "deploy/*"], block=True)
    assert "  - \".mandately/*\"          # the policy itself, and your agents' definitions in .mandately/agents/\n" in out
    assert "  - deploy/*\n" in out
    assert ".github/workflows" not in out.split("free_paths:")[0]      # gone from go_paths (never_consent keeps its own)


def test_an_edit_names_a_missing_key():
    with pytest.raises(EditError, match="roles.review"):
        set_value((PACK / "people.yml").read_text(), ("roles", "review"), [])


# --- the interview and the files ---------------------------------------------------------------------------------
def scripted(*answers: str):
    it = iter(answers)
    asked: list[str] = []

    def ask(prompt: str, suggestion: str) -> str:
        asked.append(prompt)
        got = next(it)
        return got or suggestion
    return ask, asked


def board_facts() -> init.BoardFacts:
    return init.BoardFacts(people=[ANN, Actor("bo@wexby.test", "Bo"), CLAUDE], statuses=STATUSES, issue_prefix="WX",
                           history=False)


def test_the_interview_asks_two_questions_and_assumes_the_rest(tmp_path, monkeypatch):
    """STK-3080: who is accountable and which paths need the owner's go; the pack is a third question when --pack
    named none. The workspace, repository, agents, deploys, fixes and guides are defaults."""
    monkeypatch.setattr(local, "github_repo", lambda root: "wexby/api")
    ask, asked = scripted("Ann Smith", "")
    a, facts = init.interview(ask, lambda s: None, tmp_path, [".mandately/*"], read=lambda ws: board_facts(),
                              workspace="wexby")
    assert [q.split(" ", 1)[0] for q in asked if re.match(r"\d/\d ", q)] == ["1/2", "2/2"]
    assert "accountable" in asked[0] and "always need the owner's go" in asked[1]
    assert (a.workspace, a.repos, a.owner, a.deciders) == ("wexby", ["wexby/api"], ["Ann Smith"], [])
    assert a.agents == ["Claude", "Planner", "Builder", "Reviewer"]     # the board's own, and the default register's
    assert a.new_agents == ["Planner", "Builder", "Reviewer"] and a.guides == {} and a.signed == ""
    assert (a.deploys, a.fixes) == ("deployments", {}) and a.go_paths == [".mandately/*"] and a.github == {}


def test_the_owner_is_suggested_from_the_github_sign_in(tmp_path):
    ask, asked = scripted("", "")
    a, _ = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: init.BoardFacts(), user=lambda: "annsmith")
    assert a.owner == ["annsmith"] and a.workspace == "" and a.agents == ["Planner", "Builder", "Reviewer"]


def test_the_owner_on_a_board_is_a_board_person_and_keeps_their_github_login(tmp_path):
    """The login is suggested as it is only without a workspace: on a board a bare login matches no actor, so the
    owner's release, go and ship words would be refused."""
    def facts(account=None):
        f = init.BoardFacts(people=[ANN, Actor("bo@wexby.test", "Bo"), CLAUDE], slug="wexby", history=False)
        f.account = account
        return f

    def run(login, account=None):
        ask, asked = scripted("", "")
        a, _ = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: facts(account), workspace="d-id",
                              user=lambda: login)
        return a, asked
    a, asked = run("Ann Smith")                        # the login names a board person: suggested by name
    assert (a.owner, a.github) == (["Ann Smith"], {"ann@wexby.test": "Ann Smith"})
    a, _ = run("annsmith", account=ANN)                # no match: the signed-in member, the login mapped to them
    assert (a.owner, a.github) == (["Ann Smith"], {"ann@wexby.test": "annsmith"})
    a, _ = run("annsmith", account=Actor("zed@wexby.test", "Zed"))      # a member the board's people do not list
    assert (a.owner, a.github) == (["zed@wexby.test"], {})              # suggested by id, no board person to map
    ask, _ = scripted("Bo", "")                        # someone else typed: the login is not theirs
    a, _ = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: facts(ANN), workspace="d-id",
                          user=lambda: "annsmith")
    assert (a.owner, a.github) == (["Bo"], {})
    ask, asked = scripted("Ann Smith", "")             # no login and no member: nothing is suggested, nothing mapped
    a, _ = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: facts(), workspace="d-id")
    assert a.github == {}
    owner = yaml.safe_load(init.answered_files(init.pack_dir("default"), a, facts())["people.yml"])["owner"]
    assert owner == ["ann@wexby.test"]
    a, _ = run("annsmith", account=ANN)
    owner = yaml.safe_load(init.answered_files(init.pack_dir("default"), a, facts(ANN))["people.yml"])["owner"]
    assert owner == ["annsmith"]                       # a board person with a login is named by it, id as its alias


def test_a_board_with_history_is_asked_to_watch_a_week_and_a_new_one_has_its_rules_on(tmp_path):
    def facts(history):
        return lambda ws: init.BoardFacts(people=[ANN], slug="wexby", history=history)
    for history, typed, writes, questions in ((False, None, True, 2), (True, "", False, 3), (True, "on", True, 3),
                                              (None, "watch", False, 3)):
        ask, asked = scripted("Ann Smith", "", *([typed] if typed is not None else []))
        a, _ = init.interview(ask, lambda s: None, tmp_path, [], read=facts(history), workspace="d-id")
        assert (a.writes, len(asked), a.workspace) == (writes, questions, "wexby")
    assert "Watch for a week first, or rules on now?" in asked[-1]
    ask, asked = scripted("Ann Smith", "")
    a, _ = init.interview(ask, lambda s: None, tmp_path, [], read=facts(True))      # no workspace: nothing to ask
    assert a.writes is None and len(asked) == 2


def test_the_rules_are_on_or_watching_as_connections_say(tmp_path):
    for writes in (True, False, None):
        text = init.connections_text(init.Answers(workspace="wexby", owner=["a"], writes=writes), init.BoardFacts())
        assert yaml.safe_load(text)["board"]["writes"] is bool(writes)


def test_rules_on_turns_on_the_merge_check_with_the_board_and_the_watch_week_turns_off_both(tmp_path):
    """Rules on is every connection's writes (core.control): the merge check is the git connection's, so a new board's
    Integrations can require it on main without a hand edit of connections.yml."""
    def conns(history, typed=""):
        ask, _ = scripted("Ann Smith", "", *([typed] if history else []))
        a, facts = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: init.BoardFacts(
            people=[ANN], slug="wexby", history=history), workspace="wexby")
        a.repos = ["wexby/api"]
        text = init.connections_text(a, facts)
        assert text.count("writes: ") == 2
        return yaml.safe_load(text), text
    on, text = conns(history=False)                                  # a new board: rules on, no question asked
    assert (on["board"]["writes"], on["git"]["writes"]) == (True, True)
    assert "writes: true   # the rules are on: Mandately posts the merge check" in text
    off, text = conns(history=True)                                  # watch is the default answer
    assert (off["board"]["writes"], off["git"]["writes"]) == (False, False)
    assert "  writes: false   # the watch week: Mandately only reads. true turns the rules on: it posts the merge" in text
    on, _ = conns(history=True, typed="on")
    assert (on["board"]["writes"], on["git"]["writes"]) == (True, True)
    git_only = yaml.safe_load(init.connections_text(init.Answers(repos=["wexby/api"], owner=["a"]), init.BoardFacts()))
    assert "writes" not in git_only["git"]                             # no board: nothing says rules on


def test_an_answers_file_takes_writes_and_without_it_the_board_decides(tmp_path):
    f = tmp_path / "a.yml"
    for said, want in (("on", True), ("watch", False), ("true", True), ("false", False), (None, None)):
        f.write_text("repos: [d/api]\nowner: [ann]\n" + (f"writes: {said}\n" if said else ""))
        assert init.Answers.from_file(f).writes is want
    f.write_text("repos: [d/api]\nowner: [ann]\nwrites: sometimes\n")
    with pytest.raises(local.CliError, match="writes"):
        init.Answers.from_file(f)


def test_the_board_has_history_when_it_holds_any_event():
    class Board:
        def __init__(self, events): self._e = events
        def events(self, since): return iter(self._e)
    assert init.board_has_history(Board([])) is False
    assert init.board_has_history(Board([object()])) is True
    assert init.board_has_history(object()) is None


def test_the_workspace_is_the_multica_sign_in_else_the_environment(monkeypatch):
    from mandately.adapters import multica
    monkeypatch.setattr(multica, "cli_login", lambda *a, **k: {"workspace_id": "ws-1"})
    assert init.login_workspace({"MULTICA_WORKSPACE_ID": "other"}) == "ws-1"
    monkeypatch.setattr(multica, "cli_login", lambda *a, **k: {})
    assert init.login_workspace({"MULTICA_WORKSPACE_ID": "other"}) == "other" and init.login_workspace({}) == ""


def test_the_github_login_is_asked_of_gh_and_no_gh_is_no_login(monkeypatch):
    monkeypatch.undo()      # the autouse stub gives way to the real function
    from mandately.cli import init as real
    monkeypatch.setattr(real.shutil, "which", lambda name: None)
    assert real.gh_user() == ""
    monkeypatch.setattr(real.shutil, "which", lambda name: "/bin/gh")
    ran = types.SimpleNamespace(returncode=0, stdout="annsmith\n")
    monkeypatch.setattr(real.subprocess, "run", lambda cmd, **kw: ran if cmd[1:3] == ["api", "user"] else None)
    assert real.gh_user() == "annsmith"
    ran.returncode, ran.stdout = 1, "x"
    assert real.gh_user() == ""


def test_the_pull_request_names_what_it_assumed(tmp_path):
    a = init.Answers(workspace="wexby", repos=["wexby/api"], owner=["ann"], agents=["Planner", "Builder", "Reviewer"],
                     go_paths=["infra/*"], writes=True)
    body = init.pr_body(a, init.BoardFacts(statuses=STATUSES), "default")
    assert "## What Mandately assumed, change it in Flows" in body
    assumed = body.split("## What Mandately assumed, change it in Flows")[1].split("After you merge")[0]
    for row in ("Multica workspace `wexby`", "on: Mandately posts its asks and the merge check at once", "`wexby/api`",
                "`Planner`, `Builder`, `Reviewer`", "GitHub deployments to `production`", "the label `hotfix`, `incident`",
                "unknown", "| Guides | none |"):
        assert row in assumed
    asked = body.split("## What Mandately assumed")[0]
    assert "Accountable" in asked and "always need the owner's go" in asked and "Repositories" not in asked
    a.writes = False
    assert "watching: Mandately only reads for a week" in init.pr_body(a, init.BoardFacts(), "default")
    assert "no em" not in body and "\u2014" not in body and "LEGO" not in body


def test_agents_that_sign_their_commits_name_their_tools_and_new_ones_become_markers(tmp_path):
    a = init.Answers(workspace="wexby", repos=["wexby/api"], owner=["ann"], signed="yes", tools=["Claude", "Goose"])
    assert init.undercount(a) == ""
    git = yaml.safe_load(init.connections_text(a, board_facts()))["git"]
    assert git["agent_markers"][-1] == "goose" and git["agent_markers"].count("claude") == 1
    a.tools = ["Claude"]
    assert "agent_markers" not in yaml.safe_load(init.connections_text(a, board_facts()))["git"]   # the default stays


@pytest.mark.parametrize("deploys,environments,workflows,fixes", [
    ("releases", [], [], {"projects": ["Operations"]}),
    ("deployments", ["prod", "staging"], [], {"metadata": {"kind": "incident"}}),
    ("none", [], [], {}),
    ("workflow", [], ["deploy", "release.yml"], {}),
])
def test_how_the_team_deploys_and_marks_a_fix_reaches_the_rules(tmp_path, deploys, environments, workflows, fixes):
    unmarked = deploys in ("none", "workflow")
    a = init.Answers(workspace="wexby", repos=["wexby/api"], owner=["Ann Smith"], deploys=deploys,
                     environments=environments, workflows=workflows, fixes=fixes, fixes_unmarked=unmarked)
    facts = board_facts()
    files = init.answered_files(PACK, a, facts)
    for n, text in files.items():
        (tmp_path / n).write_text(text)
    pol, git = policy.load(tmp_path), local.load_connections(tmp_path)["git"]
    if deploys == "releases":
        assert git["deploys"] == "releases" and pol.fixes["projects"] == ["Operations"]
        assert pol.fixes["labels"] == ["hotfix", "incident"]          # the pack's labels stay beside the project
    elif deploys == "deployments":
        assert git["environments"] == ["prod", "staging"] and pol.fixes["metadata"] == {"kind": "incident"}
    elif deploys == "workflow":                 # a workflow run is a ship, as the git connection reads it (STK-3104)
        assert (git["deploys"], git["workflows"]) == ("workflow", ["deploy", "release.yml"])
        forge = github.GitHubForge(token="ghp_x", transport=lambda *a: (404, {}, b"{}"),
                                   **{k: v for k, v in git.items() if k != "kind"})
        assert forge.ship_workflows == ["deploy", "release.yml"]
        assert "runs of the GitHub Actions workflows `deploy`, `release.yml`" in init.pr_body(a, facts, "default")
    else:
        assert git["deploys"] == "none" and "shows no signal" in init.unmarked_fixes(a)
        assert "shows no signal" in init.pr_body(a, facts, "default")
    assert "# How your board or forge marks a fix" in files["lifecycle.yml"]      # the pack's comments stay


def test_an_answers_file_takes_deploys_and_fixes(tmp_path):
    f = tmp_path / "a.yml"
    f.write_text("repos: [d/api]\nowner: [ann]\ndeploys: releases\nfixes: {labels: [incident]}\n")
    a = init.Answers.from_file(f)
    assert (a.deploys, a.fixes) == ("releases", {"labels": ["incident"]})
    f.write_text("repos: [d/api]\nowner: [ann]\nfixes: none\n")
    assert init.Answers.from_file(f).fixes_unmarked
    f.write_text("repos: [d/api]\nowner: [ann]\ndeploys: workflow\nworkflows: [ship.yml]\n")
    assert (init.Answers.from_file(f).deploys, init.Answers.from_file(f).workflows) == ("workflow", ["ship.yml"])
    f.write_text("repos: [d/api]\nowner: [ann]\ndeploys: tags\n")
    with pytest.raises(local.CliError, match="deploys"):
        init.Answers.from_file(f)


def test_the_interview_suggests_the_production_paths_this_repo_has(tmp_path):
    (tmp_path / "terraform").mkdir()
    (tmp_path / "Dockerfile").write_text("FROM scratch\n")
    assert init.suggest_go_paths(tmp_path, ["infra/*"]) == ["infra/*", "terraform/*", "Dockerfile"]


def answers() -> init.Answers:
    return init.Answers(workspace="wexby", repos=["wexby/api"], owner=["Ann Smith"], deciders=["bo@wexby.test"],
                        agents=["Claude"], go_paths=[".mandately/*", "infra/*"], github={"ann@wexby.test": "annsmith"})


def test_a_pack_with_its_own_state_names_keeps_its_board_mapping(tmp_path):
    """STK-2696: the operating team's pack maps backlog to filed, in_review to built and so on. init kept only the one row
    whose state shares the board's word (cancelled) and every other board move was recorded under the board's own
    word. The pack's rows stay; a board status the pack does not name goes where the pack puts its category."""
    pack = private_pack()
    facts = init.BoardFacts(people=[ANN], statuses=[
        {"key": "backlog", "name": "Backlog", "category": "backlog"},
        {"key": "in_review", "name": "In review", "category": "in_review"},
        {"key": "qa", "name": "QA", "category": "in_review"},              # the team's own status
        {"key": "cancelled", "name": "Cancelled", "category": "cancelled"}])
    files = init.answered_files(pack, answers(), facts)
    got = yaml.safe_load(files["lifecycle.yml"])["request"]["board_status"]
    want = yaml.safe_load((pack / "lifecycle.yml").read_text())["request"]["board_status"]
    assert {k: got[k] for k in want} == want and got["qa"] == want["in_review"] == "built"
    for n, t in files.items():
        (tmp_path / n).write_text(t)
    pol = policy.load(tmp_path)
    assert pol.state_for("backlog") == "filed" and pol.state_for("qa") == "built"
    unchanged = init.answered_files(pack, answers(), init.BoardFacts(people=[ANN], statuses=[
        {"key": k, "name": k, "category": k} for k in want]))
    assert unchanged["lifecycle.yml"] == (pack / "lifecycle.yml").read_text()   # nothing new: no line in the delta


def test_the_answers_become_rules_that_load_with_each_person_once(tmp_path):
    files = init.answered_files(PACK, answers(), board_facts())
    for n, t in files.items():
        (tmp_path / n).write_text(t)
    pol = policy.load(tmp_path)
    assert pol.owner == ["annsmith"] and pol.aliases == {"ann@wexby.test": "annsmith"}
    assert pol.has_role("ann@wexby.test", "go") and pol.has_role("bo@wexby.test", "release")
    assert pol.is_agent("Claude") and pol.go_paths == [".mandately/*", "infra/*"]
    assert pol.state_for("doing") == "in_progress" and pol.state_for("wontdo") == "cancelled"
    assert "  - annsmith  # Ann Smith" in files["people.yml"]
    assert "# Who is accountable" in files["people.yml"]           # the pack's comments stay
    conns = local.load_connections(tmp_path)
    assert conns["board"] == {"kind": "multica", "workspace": "wexby", "writes": False}
    assert conns["git"] == {"kind": "github", "repos": ["wexby/api"], "issue_prefix": "WX", "writes": False}


def test_the_invited_mandately_account_is_an_agent_but_the_owners_own_login_is_not():
    facts = board_facts()
    facts.account = Actor("mandately@wexby.test", "Mandately")
    people = yaml.safe_load(init.answered_files(PACK, answers(), facts)["people.yml"])
    assert people["agents"] == ["Claude", "mandately@wexby.test"]
    body = init.pr_body(answers(), facts, "default")
    assert "and `mandately@wexby.test` (Mandately), the account Mandately reads the board with" in body
    facts.account = ANN
    assert yaml.safe_load(init.answered_files(PACK, answers(), facts)["people.yml"])["agents"] == ["Claude"]
    assert "the account Mandately reads" not in init.pr_body(answers(), facts, "default")
    assert "\n\nAfter you merge:" in init.pr_body(answers(), facts, "default")


def test_a_source_that_cannot_connect_is_a_message_not_a_traceback(repo, fake_sources, monkeypatch, capsys):
    from mandately.adapters.http import NotConnected

    def refuse(**cfg):
        raise NotConnected("multica: no token. Set MULTICA_TOKEN or log in with the multica CLI")
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    capsys.readouterr()
    monkeypatch.setattr(sys.modules["mandately.adapters.multica"], "MulticaBoard", refuse)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 1
    assert "mand watch: multica: no token. Set MULTICA_TOKEN" in capsys.readouterr().err


def test_init_stops_when_the_board_it_was_named_cannot_be_read(repo, fake_sources, monkeypatch, capsys):
    """STK-2680: with a refused token init went on without the board, and the rules came out without the status
    mapping, the GitHub logins or the reading account among the agents. It stops before the first question instead, naming why;
    `--workspace none` still sets up with git only."""
    from mandately.adapters.http import NotConnected

    def refuse(**cfg):
        raise NotConnected('GET /api/workspaces: HTTP 401 {"error":"invalid token"}')
    monkeypatch.setattr(sys.modules["mandately.adapters.multica"], "MulticaBoard", refuse)
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 1
    err = capsys.readouterr().err
    assert "Could not read the board (GET /api/workspaces: HTTP 401" in err and "leave workspace out" in err
    answers = iter(["", "ann"])                                      # Enter keeps the default pack
    monkeypatch.setattr(init_command, "_ask", lambda prompt, suggestion: next(answers))
    assert cli.main(["-C", str(repo), "init", "--workspace", "wexby"]) == 1
    assert "run mand init --workspace none" in capsys.readouterr().err
    assert not sh(repo, "git", "branch", "--list", "mandately/init")
    monkeypatch.setattr(local, "github_repo", lambda root: "wexby/api")
    git_only = iter(["", "annsmith", "", "y"])
    monkeypatch.setattr(init_command, "_ask", lambda prompt, suggestion: next(git_only) or suggestion)
    assert cli.main(["-C", str(repo), "init", "--workspace", "none", "--no-push"]) == 0
    assert "board:" not in sh(repo, "git", "show", "mandately/init:.mandately/connections.yml")


def test_board_ids_are_written_with_the_name_a_person_reads_beside_them():
    """Review finding 5 (0ac0544): a Multica agent is multica-agent:<id>, a member their email, else multica-member:<id>,
    and anyone may name an agent after a person. The interview suggests names; people.yml keeps ids, names as comments."""
    claude = Actor("multica-agent:7d1e4b2a", "Claude", "agent")
    fake_ann = Actor("multica-agent:0c9f3e11", "Ann Smith", "agent")          # an agent named after the owner
    twins = [Actor("multica-agent:aa01", "Codex", "agent"), Actor("multica-agent:bb02", "codex", "agent")]
    reader = Actor("multica-member:5e6f7a8b", "Mandately reader")
    facts = init.BoardFacts(people=[fake_ann, claude, *twins, ANN], account=reader)
    assert facts.suggested_agents() == ["multica-agent:0c9f3e11", "Claude", "multica-agent:aa01", "multica-agent:bb02",
                                        "Planner"]     # no agent of the board may plan (STK-3019)
    assert facts.find("Ann Smith", "person") == ANN and facts.find("Ann Smith", "agent") == fake_ann
    a = init.Answers(workspace="wexby", owner=["Ann Smith"], agents=["Claude", "multica-agent:aa01"])
    text = init.answered_files(PACK, a, facts)["people.yml"]
    people = yaml.safe_load(text)
    assert people["owner"] == ["ann@wexby.test"]                              # the person, not the agent with her name
    assert people["agents"] == ["multica-agent:7d1e4b2a", "multica-agent:aa01", "multica-member:5e6f7a8b"]
    for line in ("multica-agent:7d1e4b2a'  # Claude", "multica-agent:aa01'  # Codex",
                 "multica-member:5e6f7a8b'  # Mandately reader, the account Mandately reads the board with"):
        assert f"  - '{line}" in text, line                                   # quoted, as PyYAML writes a colon
    assert "`multica-member:5e6f7a8b` (Mandately reader), the account" in init.pr_body(a, facts, "default")


def test_an_answers_file_may_key_a_login_by_the_name_it_typed():
    a = answers()
    a.github = {"Ann Smith": "annsmith"}
    people = yaml.safe_load(init.answered_files(PACK, a, board_facts())["people.yml"])
    assert people["owner"] == ["annsmith"] and people["aliases"] == {"ann@wexby.test": "annsmith"}


def test_without_the_board_names_are_written_as_given():
    a = init.Answers(repos=["wexby/api"], owner=["annsmith"], go_paths=[])
    people = yaml.safe_load(init.answered_files(PACK, a, init.BoardFacts())["people.yml"])
    assert people["owner"] == ["annsmith"] and people["aliases"] == {}
    with pytest.raises(local.CliError, match="board or a repository"):
        init.answered_files(PACK, init.Answers(owner=["x"]), init.BoardFacts())


def test_a_board_that_cannot_be_read_never_stops_the_interview():
    def broken(section, cfg):
        raise RuntimeError("no MULTICA_TOKEN")
    facts = init.read_board("wexby", build=broken)
    assert facts.people == [] and "MULTICA_TOKEN" in facts.note


# --- a repository with an origin -----------------------------------------------------------------------------------
def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": "ann@wexby.test", "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": "ann@wexby.test", "MANDATELY_HOME": str(tmp_path / "home")}.items():
        monkeypatch.setenv(k, v)
    origin, work = tmp_path / "origin.git", tmp_path / "api"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(work))
    (work / "app.py").write_text("print('hi')\n")
    sh(work, "git", "add", ".")
    sh(work, "git", "commit", "--quiet", "-m", "first")
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(work, "git", "remote", "set-head", "origin", "main")
    return work


@pytest.fixture
def fake_sources(monkeypatch):
    """Lane B's adapters stand-ins, under the real module names: a board and a forge that replay a list."""
    board_events = [Event("board", "issue.created", T0, "WX-1", ANN, {"status": "backlog", "title": "Login"}),
                    Event("board", "issue.status", T0 + timedelta(minutes=5), "WX-1", CLAUDE, {"to": "doing"})]
    git_events = [Event("git", "pr.opened", T0 + timedelta(minutes=10), "api#1", Actor("claude[bot]", "c", "bot"),
                        {"repo": "api", "number": 1, "paths": ["app.py"], "issue": "WX-1"}),
                  Event("git", "pr.merged", T0 + timedelta(minutes=30), "api#1", Actor("annsmith", "Ann"),
                        {"repo": "api", "number": 1, "paths": ["app.py"], "issue": "WX-1", "merged_by": "annsmith"})]

    def source(name, evs, extra=None):
        class Source(FakeBoard if name == "multica" else FakeForge):
            capabilities = frozenset()          # it replays its list and offers nothing more

            def __init__(self, **cfg):
                self.name, self.cfg = name, cfg

            def events(self, since, until=None):
                return [e for e in evs if e.at >= since and (until is None or e.at < until)]

            def people(self):
                return [ANN, CLAUDE]

            def comment(self, ref, text):
                raise NotImplementedError

            def check(self, repo, sha, verdict, summary):
                raise NotImplementedError
        for k, v in (extra or {}).items():
            setattr(Source, k, v)
        return Source

    from mandately.cli import watch     # noqa: F401 - a verb's module loads when it runs (cli/__init__.py `HOMES`):
    #                                     the watch's, with the real adapters, before they are faked below
    mods = {"multica": ("MulticaBoard", source("multica", board_events,
                                               {"statuses": lambda self: STATUSES, "issue_prefix": "WX"})),
            "github": ("GitHubForge", source("github", git_events))}
    for kind, (cls_name, cls) in mods.items():
        mod = types.ModuleType(f"mandately.adapters.{kind}")
        mod.ADAPTER = cls_name
        setattr(mod, cls_name, cls)
        monkeypatch.setitem(sys.modules, f"mandately.adapters.{kind}", mod)
    return board_events + git_events


def write_answers(tmp: Path) -> Path:
    p = tmp / "answers.yml"
    p.write_text("workspace: wexby\nrepos: [wexby/api]\nowner: [Ann Smith]\ndeciders: []\nagents: [Claude]\n"
                 "go_paths: ['.mandately/*']\ngithub: {ann@wexby.test: annsmith}\n")
    return p


def merge_init(repo: Path) -> None:
    sh(repo, "git", "fetch", "--quiet", "origin")
    sh(repo, "git", "push", "--quiet", "origin", "origin/mandately/init:refs/heads/main")
    sh(repo, "git", "fetch", "--quiet", "origin")


# --- the starter packs (STK-2977) ---------------------------------------------------------------------------------
STARTERS = {    # each pack's classes (start, merge, ship), default class, and waits (timeout_h, repeat_h, escalate_to)
    "solo": ({"A": ("release", "go", "ship"), "B": ("release", "alone", "alone"), "C": ("alone", "go", "alone"),
              "D": ("alone", "alone", "alone"), "E": ("alone", "alone", "alone")}, "C",
             {"in_review": (24, None, None), "blocked": (24, None, None)}),
    "team": ({"A": ("release", "go", "owner"), "B": ("release", "go", "ship"), "C": ("release", "go", "ship"),
              "D": ("alone", "alone", "alone"), "E": ("alone", "alone", "alone")}, "C",
             {"in_review": (8, 24, None), "blocked": (24, 24, "owner")}),
    "regulated": ({"A": ("release", "go", "owner"), "B": ("release", "go", "owner"), "C": ("release", "go", "ship"),
                   "D": ("alone", "go", "alone"), "E": ("alone", "alone", "alone")}, "B",
                  {"in_review": (4, 4, "owner"), "blocked": (8, 8, "owner")}),
}


def pack_rules(tmp: Path, name: str) -> policy.PolicySet:
    for n in init.PACK_FILES:
        (tmp / n).write_text(init.pack_text(init.pack_dir(name), n))
    return policy.load(tmp)


def waits(states: dict) -> dict:
    return {s: (states[s].get("timeout_h"), states[s].get("repeat_h"), states[s].get("escalate_to"))
            for s in ("in_review", "blocked")}


@pytest.mark.parametrize("name", sorted(STARTERS))
def test_each_starter_pack_loads_whole_and_differs_from_the_default_where_it_says(tmp_path, name):
    classes, default, timeouts = STARTERS[name]
    pol = pack_rules(tmp_path, name)
    assert {k: (c.start, c.merge, c.ship) for k, c in pol.classes.items()} == classes and pol.default_class == default
    assert waits(pol.states) == waits(pol.build_states) == timeouts
    base = policy.load(PACK)
    assert not any(s.get("timeout_h") for s in [*base.states.values(), *base.build_states.values()])  # the default has none
    for n in ("people.yml", "lifecycle.yml"):          # the default's text, its comments kept, the changed lines only
        mine, theirs = init.pack_text(init.pack_dir(name), n).splitlines(), (PACK / n).read_text().splitlines()
        assert len(mine) == len(theirs)
        assert all(a == b or "timeout_h" in a for a, b in zip(mine, theirs)), n
    assert init.pack_text(init.pack_dir(name), "people.yml") == (PACK / "people.yml").read_text()   # people: the answers
    readme = init.pack_text(init.pack_dir(name), "README.md")
    assert readme.startswith((PACK / "README.md").read_text().rstrip("\n"))      # the default's, then the pack's own
    meta = init.starter_pack(init.pack_dir(name))
    assert f"## The {meta.title.lower()} pack" in readme
    assert all(f"**{part}.**" in readme for part in ("Classes", "People", "Timeouts"))


def test_the_regulated_pack_suggests_its_own_go_paths_and_waits_on_failed_deploys_and_incidents(tmp_path):
    pol = pack_rules(tmp_path, "regulated")
    assert init.pack_go_paths(init.pack_dir("regulated")) == [".mandately/*", ".github/*", "infra/*", "migrations/*",
                                                              "skills/*", ".claude/skills/*"]
    assert pol.ship_states["failed"] == {"owner": "ship", "timeout_h": 1, "repeat_h": 1, "escalate_to": "owner",
                                      "category": "started"}
    assert pol.incident_states["waiting"] == {"owner": "owner", "timeout_h": 1, "repeat_h": 1, "category": "unstarted"}
    assert init.pack_go_paths(init.pack_dir("solo")) == init.pack_go_paths(PACK)


def test_the_first_question_picks_the_pack_by_number_or_name_and_enter_keeps_the_default(tmp_path):
    rest = ("annsmith", "")
    ask, asked = scripted("9", "regulated", *rest)
    said: list[str] = []
    a, _ = init.interview(ask, said.append, tmp_path, [".mandately/*"], read=lambda ws: init.BoardFacts(),
                          choose_pack=True)
    assert a.pack == "regulated" and "migrations/*" in a.go_paths     # the picked pack's paths are suggested
    assert asked[0].startswith("1/3 Which pack should your rules start from?\n") and asked[0] == asked[1]
    assert "    1. Solo founder: " in asked[0] and "    2. Small team: " in asked[0] and "    3. Regulated team: " in asked[0]
    assert said[1] == "    Pick a number from 1 to 3, or press Enter for the default pack."
    assert "It asks 3 questions" in said[0]
    numbered = [q.split(" ", 1)[0] for q in asked if re.match(r"\d/3 ", q)]
    assert numbered[0] == numbered[1] == "1/3" and numbered[2:] == ["2/3", "3/3"]
    for typed, want in (("2", "team"), ("", "default"), ("Solo", "solo")):
        ask, _ = scripted(typed, *rest)
        assert init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: init.BoardFacts(),
                              choose_pack=True)[0].pack == want
    ask, asked = scripted(*rest)
    a, _ = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: init.BoardFacts())
    assert a.pack == "" and asked[0].startswith("1/2 ")              # --pack named it: 2 questions


@pytest.mark.parametrize("name", sorted(STARTERS))
def test_init_with_pack_writes_the_pack_whole_then_the_answers(repo, fake_sources, capsys, name):
    assert cli.main(["-C", str(repo), "init", "--pack", name, "--answers", str(write_answers(repo.parent)),
                     "--no-push"]) == 0
    pack = init.pack_dir(name)
    first = sh(repo, "git", "log", "--format=%s", "-1", "mandately/init~3")      # then the roles' skills (STK-2982)
    assert first == f"Mandately: the {name} pack, as shipped in mandately {cli.__version__}"
    for n in init.PACK_FILES:
        assert sh(repo, "git", "show", f"mandately/init~3:.mandately/{n}") == init.pack_text(pack, n).rstrip("\n")
    assert sh(repo, "git", "ls-tree", "--name-only", "mandately/init~3", ".mandately/").split() == sorted(
        f".mandately/{n}" for n in init.PACK_FILES)                    # no pack.yml: the team gets whole files
    sh(repo, "git", "checkout", "--quiet", "mandately/init")
    classes, default, timeouts = STARTERS[name]
    pol = policy.load(repo / ".mandately")
    assert {k: (c.start, c.merge, c.ship) for k, c in pol.classes.items()} == classes
    assert waits(pol.states) == timeouts and pol.owner == ["annsmith"]


def own_pack(monkeypatch):
    """`mand init --pack own` starts from the operating team's own rules (tests/own/rules/, a skip where absent), as a
    pack with its own schedule, zones and roles: no shipped pack has them (STK-3325)."""
    real, own = init.pack_dir, private_pack()
    monkeypatch.setattr(init, "pack_dir", lambda name: own if name == OWN else real(name))


@pytest.mark.parametrize("name, copied", [(OWN, {"schedule.yml", "zones.yml"}), ("default", set()),
                                           ("team", set())])
def test_init_copies_a_packs_schedule_and_zones_only_when_the_pack_has_its_own(repo, fake_sources, name, copied,
                                                                               monkeypatch):
    """STK-3063: the operating team's pack's schedule.yml and zones.yml reach .mandately/ as they are. The default pack's
    schedule is read from the package while a team has none, so a later Mandately's new jobs reach it; a starter pack
    has neither."""
    if name == OWN:
        own_pack(monkeypatch)                             # skipped where the operating team's rules stay private
    assert cli.main(["-C", str(repo), "init", "--pack", name, "--answers", str(write_answers(repo.parent)),
                     "--no-push"]) == 0
    tree = set(sh(repo, "git", "ls-tree", "--name-only", "mandately/init", ".mandately/").split())
    assert {n for n in ("schedule.yml", "zones.yml") if f".mandately/{n}" in tree} == copied
    for n in copied:
        assert sh(repo, "git", "show", f"mandately/init:.mandately/{n}") == (
            init.pack_dir(name) / n).read_text().rstrip("\n")


@pytest.mark.parametrize("name", [OWN, "default"])
def test_init_copies_a_packs_roles_and_the_register_reads_them(repo, fake_sources, name, monkeypatch):
    """STK-3158: the operating team's pack's roles/ reach .mandately/roles/ in the first commit, so its register gives Ops
    `read` (the prod-read runner refused every agent's PROD-READ without them). The default pack's register is read
    from the package, so its init writes no roles/."""
    if name == OWN:
        own_pack(monkeypatch)                             # skipped where the operating team's rules stay private
    assert cli.main(["-C", str(repo), "init", "--pack", name, "--answers", str(write_answers(repo.parent)),
                     "--no-push"]) == 0
    shipped = sh(repo, "git", "ls-tree", "-r", "--name-only", "mandately/init~3", ".mandately/roles/").split()
    if name == "default":
        assert shipped == [] and not sh(repo, "git", "ls-tree", "-r", "--name-only", "mandately/init",
                                        ".mandately/roles/")
        return
    pack = init.pack_dir(name) / "roles"
    assert shipped == sorted(f".mandately/roles/{p.name}" for p in pack.glob("*.md"))
    assert sh(repo, "git", "show", "mandately/init~3:.mandately/roles/ops.md") == (pack / "ops.md").read_text().rstrip("\n")
    sh(repo, "git", "checkout", "--quiet", "mandately/init")
    ops = next(r for r in core_roles.load(repo / ".mandately") if r.name == "Ops")
    assert "read" in ops.may and ops.agent == "Ops"


def test_mand_init_without_pack_asks_for_it_first(repo, fake_sources, monkeypatch, capsys):
    monkeypatch.setattr(local, "github_repo", lambda root: "wexby/api")
    answers = iter(["3", "annsmith", "", "y"])
    monkeypatch.setattr(init_command, "_ask", lambda prompt, suggestion: next(answers) or suggestion)
    assert cli.main(["-C", str(repo), "init", "--workspace", "none", "--no-push"]) == 0
    assert f"Mandately: the regulated pack, as shipped in mandately {cli.__version__}" in sh(
        repo, "git", "log", "--format=%s", "mandately/init").splitlines()
    assert "-default: C\n+default: B" not in capsys.readouterr().out    # the diff is the answers against the pack


def test_a_starter_pack_that_no_longer_matches_the_default_is_named(tmp_path, monkeypatch):
    packs = tmp_path / "mandately" / "packs"
    shutil.copytree(SRC / "packs" / "default", packs / "default")
    (packs / "broken").mkdir()
    monkeypatch.setattr(init.resources, "files", lambda pkg: tmp_path / "mandately")
    (packs / "broken" / "pack.yml").write_text(
        "title: Broken\nsummary: a key the default lacks\nover: default\nchanges:\n"
        "  lifecycle.yml: {request.states.waiting: {owner: owner}}\n")
    with pytest.raises(local.CliError, match=r"broken/pack.yml: changes.lifecycle.yml.request.states.waiting: "):
        init.pack_text(init.pack_dir("broken"), "lifecycle.yml")
    assert "broken" in str(pytest.raises(local.CliError, init.pack_dir, "nope").value)    # listed among the packs
    for bad, why in (("over: broken", "`over` names this pack itself"),
                     ("changes: {connections.yml: {a: 1}}", "`changes` names connections.yml"),
                     ("summary: ''", "`summary` is empty")):
        key = bad.split(":")[0]
        text = "\n".join([bad] + [ln for ln in ["title: Broken", "summary: s", "over: default"]
                                   if not ln.startswith(key + ":")]) + "\n"
        (packs / "broken" / "pack.yml").write_text(text)
        with pytest.raises(local.CliError, match=re.escape(why)):
            init.starter_pack(packs / "broken")


def test_the_starter_packs_words_have_no_dash_and_no_banned_word():
    """scripts/copy_lint.py reads no src/: what the first question shows and each pack's README are held to copy/."""
    root = SRC.parents[1]
    banned = [w.strip() for w in (root / "copy/banned.txt").read_text().splitlines() if w.strip() and not w.startswith("#")]
    words = [init.INTRO]
    for name in init.STARTER_PACKS:
        meta = init.starter_pack(init.pack_dir(name))
        words += [meta.title, meta.summary, (init.pack_dir(name) / "README.md").read_text()]
    ask, asked = scripted("")
    init.ask_pack(ask, lambda s: None, "1/8")
    words += asked
    for text in words:
        assert "\u2014" not in text and "\u2013" not in text and " - " not in text, text
        assert not [w for w in banned if re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", text, re.I)], text
        assert not re.search(r"\b(?:do|does|is|are|can|will|was)n't\b", text), text


def test_init_opens_a_branch_with_the_pack_then_the_answers_then_the_hooks(repo, fake_sources, capsys):
    (repo / "wip.txt").write_text("uncommitted work stays put\n")
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    out = capsys.readouterr().out
    assert "+  - annsmith  # Ann Smith" in out and "Open a pull request from mandately/init to main" in out
    log = sh(repo, "git", "log", "--format=%s", "origin/main..origin/mandately/init").splitlines()
    assert log == ["Mandately: the skills of your agents' roles",
                   "Mandately: Claude Code's hook and Mandately's tools, for the sessions people start by hand",
                   "Mandately: your answers from mand init",
                   f"Mandately: the default pack, as shipped in mandately {cli.__version__}"]
    first = sh(repo, "git", "show", "origin/mandately/init~3:.mandately/people.yml")
    assert first == (PACK / "people.yml").read_text().rstrip("\n")           # the pack, unchanged
    changed = sh(repo, "git", "diff", "--name-only", "origin/mandately/init~3", "origin/mandately/init~2").split()
    assert changed == [".mandately/agents/claude.md", ".mandately/connections.yml", ".mandately/lifecycle.yml",
                       ".mandately/people.yml", ".mandately/sensitive.yml"]
    starter = agents.parse("claude.md", sh(repo, "git", "show", "origin/mandately/init:.mandately/agents/claude.md"))
    assert starter.name == "Claude" and "`brief`" in starter.instructions          # the board's agent, by its name
    assert starter.skills == ("ways-of-working", "testmap", "box-check")         # a builder's (STK-2982)
    hooks = sh(repo, "git", "diff", "--name-only", "origin/mandately/init~2", "origin/mandately/init~1").split()
    assert hooks == [".claude/settings.json", ".mcp.json"]
    settings = json.loads(sh(repo, "git", "show", "origin/mandately/init:.claude/settings.json"))
    assert settings == check.settings_with_hooks(None)
    servers = json.loads(sh(repo, "git", "show", "origin/mandately/init:.mcp.json"))
    assert servers == {"mcpServers": {"mandately": {"command": "mand", "args": ["mcp"]}}}
    assert "Agent-made shares may undercount" in out                         # signed: not given
    assert (repo / "wip.txt").exists() and not (repo / ".mandately").exists()   # the checkout is untouched
    assert sh(repo, "git", "worktree", "list").count("\n") == 0


def test_mand_starts_init_gives_no_caveat_on_agent_shares(repo, fake_sources, capsys):
    """mand start's agents are Claude Code runs it set up, whose commits carry a co-author line (STK-2807 run 3)."""
    args = cli.parser().parse_args(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))])
    assert init_command.run_init(args, show=False, agents_sign=True) is not None
    assert "Agent-made shares may undercount" not in capsys.readouterr().out


def test_init_keeps_the_teams_claude_settings_and_adds_the_hooks_once(repo, fake_sources, capsys):
    team = {"permissions": {"allow": ["Bash(npm test)"]},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "./lint.sh"}]}]}}
    (repo / ".claude").mkdir()
    (repo / ".claude/settings.json").write_text(json.dumps(team))
    sh(repo, "git", "add", ".claude")
    sh(repo, "git", "commit", "--quiet", "-m", "team settings")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    (repo / ".claude/settings.json").write_text("{ uncommitted, and not JSON")      # the person's checkout: unread
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    text = sh(repo, "git", "show", "origin/mandately/init:.claude/settings.json") + "\n"
    got = json.loads(text)
    assert got == check.settings_with_hooks(team) and text == json.dumps(got, indent=2) + "\n"
    assert got["permissions"] == team["permissions"]
    assert got["hooks"]["PreToolUse"] == team["hooks"]["PreToolUse"]
    assert got["hooks"]["SessionStart"] == check.HOOKS["SessionStart"]


def test_init_adds_no_hooks_commit_when_the_hooks_are_there(repo, fake_sources, tmp_path):
    (repo / ".claude").mkdir()
    (repo / ".claude/settings.json").write_text(json.dumps(check.settings_with_hooks(None)))
    (repo / ".mcp.json").write_text(json.dumps({"mcpServers": {"mandately": {"command": "mand", "args": ["mcp"]}}}))
    sh(repo, "git", "add", ".claude", ".mcp.json")
    sh(repo, "git", "commit", "--quiet", "-m", "hooks already")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    log = sh(repo, "git", "log", "--format=%s", "origin/main..origin/mandately/init").splitlines()
    assert log[1] == "Mandately: your answers from mand init" and len(log) == 3     # then the roles' skills


def test_init_stops_before_any_branch_when_the_claude_settings_are_not_json(repo, fake_sources, capsys):
    (repo / ".claude").mkdir()
    (repo / ".claude/settings.json").write_text('{"permissions": {,}}')
    sh(repo, "git", "add", ".claude")
    sh(repo, "git", "commit", "--quiet", "-m", "broken settings")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 1
    assert ".claude/settings.json on main is not valid JSON" in capsys.readouterr().err
    assert not sh(repo, "git", "branch", "--list", "mandately/init")
    assert not sh(repo, "git", "ls-remote", "--heads", "origin", "mandately/init")


def test_the_version_is_the_same_in_both_places_it_is_written():
    """`mand --version` and init's first commit ("as shipped in mandately X") read __version__; pip reads pyproject.toml.
    A release that bumps one only ships a package that names another version (STK-2680)."""
    import tomllib
    meta = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text())["project"]
    assert meta["version"] == cli.__version__


def _no_questions(monkeypatch):
    def ask(prompt, suggestion):
        raise AssertionError(f"asked a question before the check that stops it: {prompt}")
    monkeypatch.setattr(init_command, "_ask", ask)


def test_init_names_a_failed_fetch_before_the_first_question(repo, fake_sources, monkeypatch, capsys):
    """STK-2680, on a clean machine: a fetch that failed for want of credentials read as "main has no commits yet",
    and only after the 6 answers."""
    sh(repo, "git", "remote", "set-url", "origin", str(repo.parent / "gone.git"))
    _no_questions(monkeypatch)
    assert cli.main(["-C", str(repo), "init"]) == 1
    err = capsys.readouterr().err
    assert "Could not fetch main from origin (" in err and "no commits yet" not in err
    assert not sh(repo, "git", "branch", "--list", "mandately/init")


def test_init_asks_for_git_name_and_email_before_the_first_question(repo, fake_sources, monkeypatch, capsys):
    for k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HOME", str(repo.parent / "fresh-home"))      # a new machine: no ~/.gitconfig
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k, v in {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.useConfigOnly", "GIT_CONFIG_VALUE_0": "true"}.items():
        monkeypatch.setenv(k, v)                                     # git never guesses one from the host name
    _no_questions(monkeypatch)
    assert cli.main(["-C", str(repo), "init"]) == 1
    assert "git config --global user.name" in capsys.readouterr().err


def test_a_failed_push_leaves_no_branch_to_stop_the_next_run(repo, fake_sources, capsys):
    """A branch left behind by a failed run made the next one refuse ("already exists"): it is made again anyway."""
    hook = repo.parent / "origin.git" / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'refused by the practice origin' >&2\nexit 1\n")
    hook.chmod(0o755)
    for _ in range(2):
        assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 1
        err = capsys.readouterr().err
        assert "git push" in err and "already exists" not in err
        assert not sh(repo, "git", "branch", "--list", "mandately/init")
        assert not sh(repo, "git", "worktree", "list").count("\n")      # the temporary worktree is gone too


def test_the_pull_request_says_what_the_hooks_do_and_when():
    facts = init.BoardFacts()
    body = init.pr_body(answers(), facts, "default")
    assert "This pull request has 3 commits:" in body
    assert "3. Claude Code's hook, in `.claude/settings.json`, and Mandately's tools, in `.mcp.json`, for the " \
           "sessions people start by hand. Once your rules are on, the hook gives a session its brief again after " \
           "Claude Code compacts the conversation" in body
    assert "Neither refuses: the merge check on each pull request decides the merge." in body
    assert "has 2 commits:" in init.pr_body(answers(), facts, "default", hooks=False)
    assert "3. Claude Code" not in init.pr_body(answers(), facts, "default", hooks=False)


def test_init_refuses_a_repo_that_already_has_rules(repo, fake_sources, capsys):
    answers_file = str(write_answers(repo.parent))
    assert cli.main(["-C", str(repo), "init", "--answers", answers_file]) == 0
    assert cli.main(["-C", str(repo), "init", "--answers", answers_file]) == 1
    assert "already exists" in capsys.readouterr().err
    merge_init(repo)
    assert cli.main(["-C", str(repo), "init", "--answers", answers_file, "--branch", "again"]) == 1
    assert "already has .mandately/ on main" in capsys.readouterr().err


def test_nothing_runs_until_the_rules_are_merged_then_watch_records(repo, fake_sources, capsys):
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 1
    assert "not on main yet" in capsys.readouterr().err
    merge_init(repo)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    out = capsys.readouterr().out
    assert "read 4 events, recorded 4 new: 2 needed a person's word, 1 differed from the rules" in out
    assert "Watching 1 board and 1 repository. Recording, changing nothing." in out
    assert watch_lines._doing({"board": {"writes": True}, "git": {"writes": True}}) == "posting asks and the merge check"
    assert watch_lines._doing({"board": {}, "git": {"writes": True}}) == "posting the merge check"     # STK-2756
    assert cli.main(["-C", str(repo), "watch", "--once"]) == 0               # resumes from its cursors
    assert "recorded 0 new" in capsys.readouterr().out

    assert cli.main(["-C", str(repo), "report", "--since", "2026-10-12", "--until", "2026-10-13", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["measures"]["merged_changes"] == 1 and data["measures"]["agent_made_share"] == 1.0
    assert data["verdicts"]["by_rule"] == {"classes.C.start": {"disagreed": 1, "units": ["board:WX-1"],
                                                               "units_by_kind": {"request": 1}}}
    assert data["flow"]["wip_at_end"] == 1 and data["flow"]["time_in_state_n"] == {"backlog": 1}
    assert cli.main(["-C", str(repo), "report", "--since", "2026-10-12", "--until", "2026-10-13"]) == 0
    text = capsys.readouterr().out
    assert "Merged changes" in text and "What the rules said" in text
    assert "  classes.C.start     1 time on 1 issue  WX-1" in text
    assert "No baseline yet" in text and "WX-1" in text
    assert "Work in progress at the end" in text and "    backlog" in text and "0.1 h (1)" in text


def test_the_watch_and_mand_mcp_both_read_the_teams_own_roles(repo, fake_sources, monkeypatch):
    """The team's `.mandately/roles/` on main reaches the watch's pass and the tools' Context, with or without an
    alerts connection: on the default pack alone, a plan naming the team's builder is refused (STK-2685)."""
    import argparse

    from mandately.cli import mcp as mcp_cli
    from mandately.core import watch
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    sh(repo, "git", "checkout", "--quiet", "-B", "roles", "origin/main")
    (repo / ".mandately" / "roles").mkdir()
    (repo / ".mandately" / "roles" / "builder.md").write_text(
        "---\nname: Builder\ndoes: Builds the items of a plan.\nmay: [build]\nidentity: {agent: Claude}\n"
        "capacity: 2\n---\nThe team's builder.\n")
    sh(repo, "git", "add", ".mandately/roles/builder.md")
    sh(repo, "git", "commit", "--quiet", "-m", "the team's builder")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    seen = []
    real = watch.run_once

    def spy(*a, **kw):
        seen.append(kw.get("roles"))
        return real(*a, **kw)
    monkeypatch.setattr(watch, "run_once", spy)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    (register,) = seen
    builder = next(r for r in register if r.name == "Builder")
    assert builder.agent == "Claude" and builder.slots == 2 and builder.takes_items
    assert any(r.name == "Planner" for r in register)               # the default pack's roles stay beside it
    ctx = mcp_cli.context(argparse.Namespace(repo=str(repo), unmerged=False, state=None))
    assert [r.name for r in ctx.register()] == [r.name for r in register]

def test_the_watch_passes_the_spend_sources_connections_yml_names(repo, fake_sources, monkeypatch):
    """connections.yml's `spend:` on main reaches the watch's pass as its spend sources, with no code change on the
    team's side (STK-3051: the watch passed none, so a spend connection was never read)."""
    from mandately.adapters import openrouter
    from mandately.core import watch
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    sh(repo, "git", "checkout", "--quiet", "-B", "spend", "origin/main")
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text() + "spend:\n  kind: openrouter\n  budgets: {agents: mandately-agents}\n")
    sh(repo, "git", "commit", "--quiet", "-am", "the spend connection")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    monkeypatch.setenv("OPENROUTER_PROVISIONING_KEY", "sk-or-v1-provisioning-made-up")
    seen, real = [], watch.run_once

    def spy(*a, **kw):
        seen.append(kw.get("spending"))
        return real(*a, **kw)
    monkeypatch.setattr(watch, "run_once", spy)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    [[source]] = seen
    assert isinstance(source, openrouter.OpenRouterSpend) and source.budgets == {"agents": "mandately-agents"}


def test_a_failed_fetch_is_said_once_and_the_rules_last_fetched_still_run(repo, fake_sources, capsys):
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    good = sh(repo, "git", "remote", "get-url", "origin")
    sh(repo, "git", "remote", "set-url", "origin", str(repo.parent / "gone.git"))
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    err = capsys.readouterr().err
    assert err.count("Could not fetch main from origin") == 1 and "as last fetched" in err
    sh(repo, "git", "remote", "set-url", "origin", good)
    state = Path(local.state_dir(repo))
    assert sorted(p.name for p in (state / "rules").iterdir()) == ["README.md", "agents", "classes.yml",
                                                                   "connections.yml", "lifecycle.yml", "people.yml",
                                                                   "sensitive.yml", "shift.yml"]   # agents/: STK-3077


def test_unmerged_reads_the_working_copy_for_a_rehearsal(repo, fake_sources, capsys):
    assert cli.main(["-C", str(repo), "watch", "--once", "--unmerged"]) == 1
    assert "Run mand init first" in capsys.readouterr().err
    d = repo / ".mandately"
    d.mkdir()
    for n, t in init.answered_files(PACK, answers(), board_facts()).items():
        (d / n).write_text(t)
    assert cli.main(["-C", str(repo), "watch", "--once", "--unmerged", "--since", "2026-10-12"]) == 0
    out = capsys.readouterr().out
    assert "not merged" in out and "rehearsal/ledger.db" in out               # never the trial's ledger
    assert cli.main(["-C", str(repo), "report", "--unmerged", "--since", "2026-10-12"]) == 0
    assert cli.main(["-C", str(repo), "report", "--since", "2026-10-12"]) == 1   # not merged: no real report


def test_unmerged_rules_never_open_a_rule_proposal(repo, fake_sources, monkeypatch, capsys):
    """--unmerged reads the working tree's rules: a pull request built from them would carry every edit not merged,
    so the watch is given no rules repository and a proposal is only recorded (STK-2687)."""
    from mandately.core import watch
    seen, real = [], watch.run_once

    def run_once(*a, **kw):
        seen.append(kw["rules_repo"])
        return real(*a, **kw)
    monkeypatch.setattr(watch, "run_once", run_once)
    monkeypatch.setattr(local, "github_repo", lambda root: "wexby-labs/api")
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    d = repo / ".mandately"
    d.mkdir()
    for n, t in init.answered_files(PACK, answers(), board_facts()).items():
        (d / n).write_text(t)
    assert cli.main(["-C", str(repo), "watch", "--once", "--unmerged", "--since", "2026-10-12"]) == 0
    assert seen == ["wexby-labs/api", None]


def test_baseline_is_recorded_once_and_the_report_compares_against_it(repo, fake_sources, monkeypatch, capsys):
    calls = []

    def capture(pol, ledger, board, forge, since, until=None):
        calls.append((board.name, forge.name, since, until))
        return {"window": {"from": since.isoformat(), "to": until.isoformat()}, "weeks": 12.9,
                "merged_changes": 40, "release_to_done_median_h": 30.5, "oversight_hours_per_merged": None,
                "unknown": {"oversight_hours_per_merged": "No time source yet."}}
    fake = types.ModuleType("mandately.baseline")
    fake.capture = capture
    for name in ("NO_ACT", "NO_SOURCE", "NOTHING_IN_WINDOW"):     # the reasons a report reads stay the real ones
        setattr(fake, name, getattr(baseline, name))
    monkeypatch.setitem(sys.modules, "mandately.baseline", fake)
    monkeypatch.setattr(mandately, "baseline", fake, raising=False)   # the real one may be imported already
    assert cli.main(["-C", str(repo), "baseline", "--until", "2026-10-12"]) == 1     # not merged yet
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    capsys.readouterr()
    assert cli.main(["-C", str(repo), "baseline", "--until", "2026-10-12"]) == 0
    out = capsys.readouterr().out
    assert calls == [("multica", "github", T0.replace(hour=0) - timedelta(days=90), T0.replace(hour=0))]
    assert "Release to done, median hours" in out and "30.5 h" in out
    assert "Oversight hours per merged change: not measured. No time source yet." in out
    saved = local.state_dir(repo) / "baseline.json"
    # the last line names the window, which a scheduler's run keeps on the ledger (STK-4550)
    assert out.splitlines()[-1] == f"Baseline of 14 July 2026 to 12 October 2026 saved in {saved}. Next: mand watch."
    assert cli.main(["-C", str(repo), "baseline"]) == 1
    assert "--replace" in capsys.readouterr().err
    assert cli.main(["-C", str(repo), "baseline", "--if-none"]) == 0              # the schedule's job: nothing to do
    assert "A baseline is recorded already" in capsys.readouterr().out and len(calls) == 1
    assert cli.main(["-C", str(repo), "baseline", "--replace", "--until", "2026-10-12"]) == 0    # Measure again
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"Baseline of 14 July 2026 to 12 October 2026 saved in {saved}, in place of the one recorded before.")
    assert len(calls) == 2
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    assert cli.main(["-C", str(repo), "report", "--week", "2026-W42"]) == 0
    text = capsys.readouterr().out
    assert "baseline, 13 weeks" in text and "Week 42 of 2026, 12 October to 18 October" in text
    assert "Flow" in text and "Work in progress at the end" in text    # the baseline's flow, from its window


def test_a_baseline_that_ran_past_its_estimate_may_spend_twice_as_much_on_its_next_try(repo, fake_sources, monkeypatch,
                                                                                        capsys):
    """A team's stack measured its baseline at each start and every hour and recorded nothing: its estimate (729 calls
    to GitHub) was short every time, and each try asked the same (STK-3042). A try that stops on its estimate keeps
    twice what it spent for the next, so the hourly job and the next start converge; a recorded baseline clears it."""
    from mandately.adapters.http import BudgetSpent
    budgets = []

    def capture(pol, ledger, board, forge, since, until=None):
        budgets.append(forge.http.budget)
        if len(budgets) == 1:
            forge.http.calls = 729
            raise BudgetSpent("stopped after 729 calls to api.github.com, the most this read said it needed")
        return {"window": {"from": since.isoformat(), "to": until.isoformat()}, "weeks": 12.9, "merged_changes": 40}
    fake = types.ModuleType("mandately.baseline")
    fake.capture = capture
    for name in ("NO_ACT", "NO_SOURCE", "NOTHING_IN_WINDOW"):
        setattr(fake, name, getattr(baseline, name))
    monkeypatch.setitem(sys.modules, "mandately.baseline", fake)
    monkeypatch.setattr(mandately, "baseline", fake, raising=False)
    gh = sys.modules["mandately.adapters.github"]
    forge_cls = getattr(gh, gh.ADAPTER)
    monkeypatch.setattr(forge_cls, "http", types.SimpleNamespace(calls=0, budget=None), raising=False)
    monkeypatch.setattr(forge_cls, "usage", lambda self: {"rest": self.http.calls, "graphql": 0}, raising=False)
    monkeypatch.setattr(forge_cls, "estimate", lambda self, since, until: {
        "pull_requests": 1548, "direct_commits": 2691, "graphql_queries": 122, "rest_calls": 380, "cloned": True,
        "rest_left": 4102, "reserve": 1000, "resets": 0, "reset": 0, "minutes": 11, "budget": 729}, raising=False)
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    learned = local.state_dir(repo) / "baseline.budget"
    capsys.readouterr()
    assert cli.main(["-C", str(repo), "baseline", "--if-none"]) == 1
    err = capsys.readouterr().err
    assert "stopped after 729 calls" in err and "The next try may make up to 1458 calls to GitHub" in err
    assert learned.read_text().strip() == "1458"
    assert cli.main(["-C", str(repo), "baseline", "--if-none"]) == 0
    assert budgets == [729, 1458] and not learned.exists() and (local.state_dir(repo) / "baseline.json").exists()


def test_the_report_compares_each_window_against_the_one_before(repo, fake_sources, monkeypatch, capsys):
    """STK-2699: this week so far against the whole of last week; --last and --week against the week before them;
    --since/--until against the window of the same length just before it."""
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0   # all in week 42

    class Friday(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 10, 23, 15, 0, tzinfo=timezone.utc)      # week 43, so far
    monkeypatch.setattr(report_cli, "datetime", Friday)

    def report(*args):
        capsys.readouterr()
        assert cli.main(["-C", str(repo), "report", "--json", *args]) == 0
        d = json.loads(capsys.readouterr().out)
        return d, (d["since"][:16], d["until"][:16], d["previous"]["since"][:16], d["previous"]["until"][:16])
    d, w = report()
    assert w == ("2026-10-19T00:00", "2026-10-23T15:00", "2026-10-12T00:00", "2026-10-19T00:00")
    assert d["measures"]["merged_changes"] == 0 and d["previous"]["measures"]["merged_changes"] == 1
    assert d["previous"]["flow"]["wip_at_end"] == 1
    for keys in (("--last",), ("--week", "2026-W42")):
        d, w = report(*keys)
        assert w == ("2026-10-12T00:00", "2026-10-19T00:00", "2026-10-05T00:00", "2026-10-12T00:00")
        assert d["measures"]["merged_changes"] == 1
        assert d["previous"]["measures"] is None and d["previous"]["flow"] is None   # nothing recorded: not 0
    d, w = report("--since", "2026-10-15", "--until", "2026-10-18")
    assert w == ("2026-10-15T00:00", "2026-10-18T00:00", "2026-10-12T00:00", "2026-10-15T00:00")
    assert d["previous"]["measures"]["merged_changes"] == 1

    assert cli.main(["-C", str(repo), "report"]) == 0
    text = capsys.readouterr().out
    assert re.search(r"this week\s+last week", text)
    assert "This week so far is 4.6 of 7 days, so its counts cover part of a week." in text
    assert re.search(r"Merged changes\s+0\s+1\n", text)
    assert cli.main(["-C", str(repo), "report", "--last"]) == 0
    text = capsys.readouterr().out
    assert re.search(r"Merged changes\s+1\s+not measured\n", text) and "so far" not in text
    assert re.search(r"Work in progress at the end\s+1\s+not measured\n", text)
    assert "Nothing is on the ledger for week 41 of 2026, so the last week column is not measured." in text
    assert cli.main(["-C", str(repo), "report", "--since", "2026-10-15", "--until", "2026-10-18"]) == 0
    assert re.search(r"this period\s+before it", capsys.readouterr().out)

    # A 7-day --since/--until window is a period, not a week: its headers and its empty note say so (review, STK-2699)
    d, w = report("--since", "2026-10-05", "--until", "2026-10-12")
    assert d["previous"]["week"] is False and d["previous"]["measures"] is None
    assert report("--last")[0]["previous"]["week"] is True
    assert cli.main(["-C", str(repo), "report", "--since", "2026-10-05", "--until", "2026-10-12"]) == 0
    text = capsys.readouterr().out
    assert re.search(r"this period\s+before it", text) and "this week" not in text and "last week" not in text
    assert "Nothing is on the ledger for 28 September 2026 to 5 October 2026, so the before it column is not measured." in text


def test_each_week_shows_its_own_numbers_beside_last_week_and_the_baseline(tmp_path):
    from mandately.core import engine
    from mandately.core.ledger import SQLiteLedger
    for n, text in init.answered_files(PACK, answers(), board_facts()).items():
        (tmp_path / n).write_text(text)
    pol, led, bot = policy.load(tmp_path), SQLiteLedger(), Actor("claude[bot]", "c", "bot")

    def change(n: int, at: datetime, hours: int, deploy: bool = False) -> None:
        ref = f"o/api#{n}"
        engine.apply(Event("git", "pr.opened", at, ref, bot, {"paths": ["a.py"]}), pol, led)
        engine.apply(Event("git", "pr.merged", at + timedelta(hours=hours), ref, bot, {"paths": ["a.py"],
                                                                                        "sha": f"m{n}"}), pol, led)
        if deploy:
            engine.apply(Event("git", "deploy.finished", at + timedelta(hours=hours + 1), f"o/api/deployments/{n}",
                               bot, {"repo": "o/api", "environment": "production", "sha": f"m{n}", "state": "success",
                                     "commits": [{"sha": f"m{n}"}]}), pol, led)
    change(1, T0, 1, deploy=True)                                       # week 42: 1 change, 1 h
    change(2, T0 + timedelta(days=7), 3, deploy=True)                   # week 43: 2 changes, 3 h each
    change(3, T0 + timedelta(days=8), 3)
    base = {"window": {"from": "2026-07-14T00:00:00+00:00", "to": "2026-10-12T00:00:00+00:00"}, "weeks": 12.9,
            "merged_changes": 40, "open_to_merge_median_h": 30.5}
    week = (T0.replace(hour=0) + timedelta(days=7), T0.replace(hour=0) + timedelta(days=14))
    data = report_cli.report_data(pol, led, *week, base, week=True)
    assert data["measures"]["merged_changes"] == 2 and data["previous"]["measures"]["merged_changes"] == 1
    assert data["previous"]["delivery"]["deploys"] == 1 and data["delivery"]["deploys"] == 1
    assert {"since", "until", "measures", "flow", "delivery", "baseline", "baseline_flow", "baseline_delivery",
            "verdicts"} <= set(data)                                    # the keys from before keep their place
    text = report_cli.report_text(json.loads(json.dumps(data, default=str)), "Week 43", Path("l.db"))
    assert re.search(r"this week\s+last week\s+baseline, 13 weeks\n", text)
    assert re.search(r"Merged changes\s+2\s+1\s+40\n", text)
    assert re.search(r"Opened to merged, median hours\s+3 h\s+1 h\s+30.5 h\n", text)
    assert re.search(r"  Deploys\s+1\s+1\s+0\n", text.split("Delivery")[1])     # the baseline window had none
    assert "so far" not in text and "Nothing is on the ledger" not in text


def _modes(folder: Path) -> dict[str, int]:
    return {p.relative_to(folder).as_posix(): stat.S_IMODE(p.stat().st_mode) for p in (folder, *folder.rglob("*"))}


def test_the_ledger_and_the_baseline_are_this_users_only(repo, fake_sources, monkeypatch, capsys):
    """Review finding 8 (STK-2615): the ledger was 0644 in a 0755 folder, its -wal and -shm too."""
    old = os.umask(0o022)
    try:
        fake = types.ModuleType("mandately.baseline")
        fake.capture = lambda *a, **k: {"window": {"from": "2026-07-14", "to": "2026-10-12"}, "weeks": 12.9}
        monkeypatch.setitem(sys.modules, "mandately.baseline", fake)
        monkeypatch.setattr(mandately, "baseline", fake, raising=False)
        assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
        merge_init(repo)
        assert cli.main(["-C", str(repo), "baseline", "--until", "2026-10-12"]) == 0
        assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
        state = Path(os.environ["MANDATELY_HOME"]) / "api"
        modes = _modes(state)
        assert {"ledger.db", "baseline.json"} <= set(modes)
        assert {n: m for n, m in modes.items() if m != (0o700 if (state / n).is_dir() else 0o600)} == {}
    finally:
        os.umask(old)


def test_a_state_folder_made_before_is_tightened_on_the_next_run(tmp_path, monkeypatch):
    monkeypatch.setenv("MANDATELY_HOME", str(tmp_path / "home"))
    old = (tmp_path / "home" / "api")
    (old / "rehearsal").mkdir(parents=True, mode=0o755)
    for name in ("ledger.db", "ledger.db-wal", "ledger.db-shm", "rehearsal/ledger.db"):
        (old / name).write_text("")
        os.chmod(old / name, 0o644)
    os.chmod(old, 0o755)
    assert local.state_dir(tmp_path / "api") == old
    assert set(_modes(old).values()) == {0o700, 0o600}
    assert _modes(old)["."] == 0o700 and _modes(old)["ledger.db-wal"] == 0o600


def test_a_cost_carries_the_currency_of_the_rules(tmp_path):
    """STK-2680: the practice box's report said "Cost per merged change 0.01", which reads as nothing. A number carries
    its unit (copy/voice.md): the currency comes from prices.yml, the default pack's or the team's own."""
    from mandately.core.ledger import SQLiteLedger
    assert common._fmt("cost_per_merged_change", None, "USD") == "not measured"
    assert common._fmt("merged", 7, "USD") == "7"                         # only a cost takes it
    for n, text in init.answered_files(PACK, answers(), board_facts()).items():
        (tmp_path / n).write_text(text)
    pol = policy.load(tmp_path)
    data = report_cli.report_data(pol, SQLiteLedger(), T0, T0 + timedelta(days=7), None)
    assert data["currency"] == pol.currency == "USD"                   # the default pack's prices.yml
    data["measures"]["cost_per_merged_change"] = 0.01
    row = next(line for line in report_cli.report_text(data, "Week", Path("l.db")).splitlines() if "Cost per merged" in line)
    assert row.endswith("0.01 USD   not measured")                    # an empty week before: not measured


def test_report_shows_delivery_only_once_the_ledger_holds_a_deploy(tmp_path):
    from mandately.core import engine
    from mandately.core.ledger import SQLiteLedger
    for n, text in init.answered_files(PACK, answers(), board_facts()).items():
        (tmp_path / n).write_text(text)
    pol, led, bot = policy.load(tmp_path), SQLiteLedger(), Actor("claude[bot]", "c", "bot")

    def apply(kind, ref, minutes, **data):
        engine.apply(Event("git", kind, T0 + timedelta(minutes=minutes), ref, bot, data), pol, led)
    apply("pr.opened", "o/api#1", 0, paths=["a.py"])
    apply("pr.merged", "o/api#1", 60, paths=["a.py"], sha="m1")
    week = (T0, T0 + timedelta(days=7))
    assert "Delivery" not in report_cli.report_text(report_cli.report_data(pol, led, *week, None), "Week", Path("l.db"))
    apply("deploy.finished", "o/api/deployments/1", 120, repo="o/api", environment="production", sha="m1",
          state="success", commits=[{"sha": "m1"}])
    data = report_cli.report_data(pol, led, *week, None)
    text = report_cli.report_text(data, "Week", Path("l.db"))
    assert data["delivery"]["deploys"] == 1
    for label in ("Delivery", "Deploys", "Change lead time, median hours", "Change fail rate", "Time to recover"):
        assert label in text
    assert "2 h (1)" in text and "no signal" in text and "carries a fix mark" in text   # nothing failed, no mark


def test_report_needs_a_ledger(repo, fake_sources, capsys):
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    assert cli.main(["-C", str(repo), "report"]) == 1
    assert "No ledger yet" in capsys.readouterr().err


def test_a_connection_this_version_does_not_have_is_named(tmp_path):
    with pytest.raises(local.CliError, match="`git.kind` is gitlab"):
        local.build_adapter("git", {"kind": "gitlab"})
    (tmp_path / "connections.yml").write_text("board: {workspace: x}\n")
    with pytest.raises(local.CliError, match="`board.kind`"):
        local.load_connections(tmp_path)


def test_github_remotes_are_recognised(tmp_path):
    sh(tmp_path, "git", "init", "--quiet")
    sh(tmp_path, "git", "remote", "add", "origin", "git@github.com:wexby-labs/api.git")
    assert local.github_repo(tmp_path) == "wexby-labs/api"
    sh(tmp_path, "git", "remote", "set-url", "origin", "https://github.com/wexby-labs/web")
    assert local.github_repo(tmp_path) == "wexby-labs/web"


# --- the surface -------------------------------------------------------------------------------------------------
def test_units_read_as_a_person_names_them():
    assert [common._unit(u) for u in ("board:WX-12", "git:wexby/api#41", "git:wexby/api@83736d321112", "git:api#7")] \
        == ["WX-12", "api#41", "api@83736d3", "api#7"]


def test_names_read_as_a_sentence_lists_them_and_none_reads_as_nothing():
    """STK-5488: `_and([])` raised IndexError (STK-5433's note); none is the empty string."""
    assert [common._and(n) for n in ([], ["a"], ["a", "b"], ["a", "b", "c"])] == ["", "a", "a and b", "a, b and c"]


def test_mand_lists_its_verbs(capsys):
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert all(v in out for v in ("init", "baseline", "watch", "report"))


def test_bad_times_are_explained(capsys):
    assert cli.main(["report", "--week", "47"]) == 2
    assert "2026-W47" in capsys.readouterr().err


def test_no_em_dash_in_what_a_person_reads():
    files = [*SRC.joinpath("cli").glob("*.py"), *(p for p in PACK.rglob("*") if p.is_file()),     # roles/ too
             *SRC.parents[1].joinpath("docs").glob("*.md")]
    assert files and not [f.name for f in files if "—" in f.read_text()]


def test_init_writes_the_board_switch_off_for_a_watch_week_and_on_for_a_new_board(tmp_path):
    ask, asked = scripted("Ann Smith", "", "")
    a, facts = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: init.BoardFacts(
        people=[ANN], slug="wexby", history=True), workspace="wexby")
    text = init.connections_text(a, facts)
    assert yaml.safe_load(text)["board"]["writes"] is False      # the watch week: read only
    assert "  writes: false   # " in text                         # change false to true to turn the rules on
    a.writes = True
    assert "  writes: true   # " in init.connections_text(a, facts)


def test_the_report_counts_every_deploy_and_says_from_when_and_how_many_repeated(tmp_path):
    """STK-2737: the operating team's baseline said 47 deploys against 81 successful deployments on GitHub, which held them from
    25 September only. Every success counts, a repeat of the commit before it is named, the rate runs from the first
    deploy the source holds, and a baseline recorded with the old count reads the ledger's beside the week."""
    from mandately.core import engine
    from mandately.core.ledger import SQLiteLedger
    for n, text in init.answered_files(PACK, answers(), board_facts()).items():
        (tmp_path / n).write_text(text)
    pol, led, bot = policy.load(tmp_path), SQLiteLedger(), Actor("claude[bot]", "c", "bot")
    first = datetime(2026, 9, 25, 12, 0, tzinfo=timezone.utc)

    def ship(n: int, at: datetime, sha: str, state: str = "success", repeat: bool = False) -> None:
        data = {"repo": "o/api", "environment": "production", "sha": sha, "state": state,
                "commits": [] if repeat else [{"sha": sha}]}
        if repeat:
            data.update(direction="identical", previous_sha=sha)
        engine.apply(Event("git", "deploy.finished", at, f"o/api/deployments/{n}", bot, data), pol, led)
    for n in range(14):                                        # the baseline: two weeks of one a day from 25 September
        ship(n, first + timedelta(days=n), f"b{n}")
        if n % 2:
            ship(100 + n, first + timedelta(days=n, minutes=5), f"b{n}", repeat=True)      # 7 repeats
    ship(200, T0 + timedelta(hours=1), "w1")                   # this week: a deploy, a failed run, two repeats
    ship(201, T0 + timedelta(hours=2), "w1", state="failure")
    ship(202, T0 + timedelta(hours=3), "w1", repeat=True)
    ship(203, T0 + timedelta(hours=4), "w1", repeat=True)
    base = {"window": {"from": "2026-08-06T00:00:00+00:00", "to": "2026-10-12T00:00:00+00:00"}, "weeks": 9.6,
            "deploys": 14}                                     # recorded before a repeat counted
    week = (T0.replace(hour=0), T0.replace(hour=0) + timedelta(days=7))
    data = report_cli.report_data(pol, led, *week, base, week=True)
    assert data["measures"]["deploys"] == data["delivery"]["deploys"] == 3
    assert (data["delivery"]["repeat_deploys"], data["delivery"]["failed_runs"]) == (2, 1)
    assert data["baseline"]["deploys"] == data["baseline_delivery"]["deploys"] == 21
    assert data["baseline"]["deploys_as_recorded"] == 14 and base["deploys"] == 14     # the file's dict is untouched
    assert data["baseline_delivery"]["deploys_from"] == first.isoformat()
    assert data["baseline_delivery"]["deploys_per_week"] == round(21 / (16.5 / 7), 1)   # 25 Sep 12:00 to 12 Oct
    text = report_cli.report_text(json.loads(json.dumps(data, default=str)), "Week 42", Path("l.db"))
    assert re.search(r"  Deploys\s+3\s+6\s+21\n", text.split("Delivery")[0])
    assert re.search(r"  Deploys\s+3\s+6\s+21\n", text.split("Delivery")[1])
    # STK-3765 step 3: a last week with nothing recorded is not measured, never 0 (core.metrics `recorded`). Overview
    # read ships here until STK-3713 gave its third number to oversight hours (core.metrics HEADLINE).
    later = T0 + timedelta(days=14, hours=5)                     # the week before it holds nothing at all
    assert report_cli.report_data(pol, led, *week, base, week=True)["previous"]["measures"] is not None
    assert report_cli.report_data(pol, led, later - timedelta(hours=5), later, base, week=True)["previous"][
        "measures"] is None
    from mandately.cli import overview
    assert overview.numbers(pol, led, base, later)[0]["sub"].split(" · ")[1] == "last week not measured"
    assert "  Deploys are counted from 25 September 2026, the first the source holds.\n" in text
    assert "  2 deploys repeated the commit before them.\n" in text
    assert "  Deploys per week                                 3.0            6.0  8.9\n" in text
    ship(204, T0 + timedelta(hours=5), "w2")
    data = report_cli.report_data(pol, led, *week, None, week=True)
    data["delivery"]["repeat_deploys"] = 1
    text = report_cli.report_text(data, "Week 42", Path("l.db"))
    assert "  1 deploy repeated the commit before it.\n" in text and "counted from" not in text


def test_the_end_of_input_leaves_a_step_instead_of_stopping_the_runner(monkeypatch, capsys):
    """STK-2756: `echo yes | mand runner steps` ran the first step, then stopped on EOFError at the second."""
    def eof(prompt):
        raise EOFError
    monkeypatch.setattr("builtins.input", eof)
    assert runner_cli._line("  Type yes to run it here, or press Enter to leave it: ") == ""
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert runner_cli._line("? ") == "yes"


def test_the_watch_says_what_a_pass_could_not_do_and_what_it_changed():
    """A merge the token could not weigh was silent on the rehearsal stack (STK-2697), while the docs said each pass
    names it. Every list of things a pass could not do is said, with its reason, and a new list fails here until
    it has a line."""
    import dataclasses
    from mandately.core import watch as core_watch
    lists = {f.name for f in dataclasses.fields(core_watch.PassResult) if f.name.startswith("un")}
    assert lists == set(watch_lines.NOT_DONE)
    res = core_watch.PassResult(unmerged=["acme/api#7: did not merge at 1dc929c: github: could not read which checks "
                                          "acme/api requires on main, so nothing merges there"],
                                unshipped=["ACME-12: no deploy workflow."], merged=1, shipped=2)
    assert watch_lines._not_done(res) == [
        "Not merged: acme/api#7: did not merge at 1dc929c: github: could not read which checks acme/api requires on "
        "main, so nothing merges there. Tried again on the next pass.",
        "Not shipped: ACME-12: no deploy workflow. Tried again on the next pass."]
    assert watch_lines._done(res) == " 1 change merged, 2 deploys started."
    assert watch_lines._done(core_watch.PassResult()) == "" and watch_lines._not_done(core_watch.PassResult()) == []
