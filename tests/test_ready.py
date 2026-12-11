"""`mand ready`, the setup check (STK-2804): every piece in the install guide's order, on the real Multica and GitHub
connections over recorded-shape answers, with the machine's own reads (the daemon, its PATH, git, the schedule) stood
in for."""
from __future__ import annotations

import dataclasses
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.adapters import github, multica
from mandately.adapters.http import TransportError
from mandately.cli import local, ready, wake
from mandately.cli import schedule as schedule_cli
from fake_http import WS, App, Fake
from test_agents import BUILDER, merge, sh

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
RUNTIME = {"id": "r-1", "name": "Claude (wx-server)", "status": "online", "provider": "claude", "daemon_id": "wx"}
BOARD = {"/api/workspaces": [{"id": WS, "slug": "wexby", "issue_prefix": "WX"}],
         "/api/me": {"id": "u-mand", "email": "mandately@wexby.test", "name": "Mandately"},
         f"/api/workspaces/{WS}/members": [{"user_id": "u-ann", "email": "ann@wexby.test", "role": "owner"},
                                           {"user_id": "u-mand", "email": "mandately@wexby.test", "role": "admin"}],
         "/api/runtimes": [RUNTIME], "/api/agents": [{"id": "a-claude", "name": "claude"}],
         "/api/agents/a-claude": {"id": "a-claude", "name": "claude", "skills": []},
         f"/api/workspaces/{WS}/mcp-servers": [{"id": "m-1", "name": "mandately",
                                                "config": {"command": "mand", "args": ["mcp"]}}],
         "/api/agents/a-claude/mcp-servers": [{"id": "m-1", "name": "mandately"}],
         "/api/skills": [], f"/api/workspaces/{WS}": {"id": WS, "repos": [{"url": "https://github.com/wexby/api"}]}}
GIT = {"/repos/wexby/api": {"default_branch": "main", "permissions": {"push": False}},
       "/installation/repositories": {"total_count": 1, "repositories": [{"full_name": "wexby/api"}]},
       "/repos/wexby/api/rules/branches/main": [{"type": "required_status_checks", "parameters": {
           "required_status_checks": [{"context": "mandately/merge-check"}]}}],
       # one read a permission, as mand ready reads a fine-grained token's (needs.tried, STK-5447)
       **{f"/repos/wexby/api/{p}": [] for p in ("commits", "pulls", "issues", "deployments", "commits/main/statuses",
                                                "releases")},
       "/repos/wexby/api/actions/workflows": {"total_count": 0, "workflows": []}}


class Errors(Fake):
    """A Fake that answers some paths with an error status and body, as GitHub does."""

    def __init__(self, routes, headers=None, errors=None):
        super().__init__(routes, headers)
        self.errors = errors or {}

    def __call__(self, method, url, headers, body):
        import urllib.parse
        path = urllib.parse.urlsplit(url).path
        if path in self.errors:
            status, text = self.errors[path]
            if status is None:                              # no answer at all: refused, dropped or timed out
                raise TransportError(method, url, text)
            return status, {}, json.dumps({"message": text}).encode()
        return super().__call__(method, url, headers, body)


@pytest.fixture
def team(tmp_path, monkeypatch):
    """A repository whose rules are merged on main: a board, one repository, zones and the agent claude."""
    for k in ("MULTICA_WORKSPACE_ID", "MULTICA_TOKEN", "MULTICA_SERVER_URL", "GITHUB_TOKEN", "GH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": "ann@wexby.test", "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": "ann@wexby.test", "MANDATELY_HOME": str(tmp_path / "home")}.items():
        monkeypatch.setenv(k, v)
    origin, repo = tmp_path / "origin.git", tmp_path / "repo"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(repo))
    (repo / "app.py").write_text("print('hi')\n")
    merge(repo)
    sh(repo, "git", "remote", "set-head", "origin", "main")
    return repo


def rules(repo: Path, board_writes: bool = False, git_writes: bool = False, zones: bool = True) -> None:
    d = repo / ".mandately"
    shutil.copytree(PACK, d, dirs_exist_ok=True)
    (d / "connections.yml").write_text(
        f"board:\n  kind: multica\n  workspace: wexby\n  writes: {str(board_writes).lower()}\n"
        f"git:\n  kind: github\n  repos: [wexby/api]\n  writes: {str(git_writes).lower()}\n")
    if zones:
        (d / "zones.yml").write_text("zones:\n  build:\n    match: {label: mandately.zone=build}\n    keys: []\n")
    (d / "agents").mkdir(exist_ok=True)
    (d / "agents" / "claude.md").write_text(BUILDER)
    merge(repo)


def env(tmp_path, board=None, git=None, git_headers=None, git_errors=None, daemon=True, path_has_mand=True,
        installed="systemd", git_ok=True, login=None, board_errors=None, claude=None, turn=None,
        daemon_env=None, app=None, app_perms=None, stack=None, watch=None, built=None, held=None,
        hook=True, stack_settings=None) -> ready.Env:
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    settings = tmp_path / "daemon-claude"               # the daemon's user's Claude Code settings
    if hook:
        wake.install(settings / "settings.json")
    if path_has_mand:
        (bin_ / "mand").write_text("#!/bin/sh\n")
        (bin_ / "mand").chmod(0o755)
    b = Errors({**BOARD, **(board or {})}, None, board_errors)
    g = Errors({**GIT, **(git or {})}, git_headers, git_errors)

    def build(section, cfg, extra=None):
        if built is not None:
            built.append((section, extra))
        if section in ("notify", "cloud"):
            return local.build_adapter(section, cfg, extra)
        if section == "board":
            made = multica.MulticaBoard(**{k: v for k, v in cfg.items() if k != "kind"}, token="mul_x",
                                        server="https://board.example", transport=b)
        else:
            made = github.GitHubForge(**{k: v for k, v in cfg.items() if k != "kind"}, token="ghp_x", transport=g)
            made.app = App(app) if app is not None else None    # an App's id, or a token
            if made.app is not None and app_perms is not None:
                made.app.permissions = app_perms        # as GitHub gives them with the installation token
        made.http.sleep = lambda s: None                # a retry after a 5xx or no answer waits for nothing here
        return made

    def run(argv):
        return subprocess.CompletedProcess(argv, 0 if git_ok else 128, "",
                                           "" if git_ok else "fatal: could not read Username: terminal prompts "
                                                             "disabled")
    return ready.Env(build=build, run=run, daemon=lambda: {"pid": 42, "status": "running"} if daemon else None,
                     environ_of=lambda pid: {"PATH": str(bin_), "CLAUDE_CONFIG_DIR": str(settings),
                                             **(daemon_env or {})},
                     login=lambda: login or {},
                     installed=lambda root: installed if isinstance(installed, tuple) else (installed, "", ""),
                     claude=claude or (lambda environ: {"loggedIn": True, "authMethod": "oauth_token"}),
                     turn=turn or (lambda environ: (True, "")), stack=lambda: stack, watch=lambda: watch,
                     held=lambda: held, settings=lambda: stack_settings)


PINNED = {"/repos/wexby/api/rules/branches/main": [{"type": "required_status_checks", "parameters": {
    "required_status_checks": [{"context": "mandately/merge-check", "integration_id": 7}]}}]}


def states(pieces) -> dict[str, str]:
    return {p.key: p.state for p in pieces}


ORDER = ["multica", "account", "daemon", "signin", "path", "wake", "push", "rules", "github", "permissions", "fetch",
         "tools", "repos", "schedule", "zones", "statuses", "protection"]


def test_a_team_in_its_watch_week_has_nothing_missing(team, tmp_path):
    rules(team)
    pieces = ready.check(team, tmp_path / "state", env(tmp_path))
    assert [p.key for p in pieces] == ORDER                          # the install guide's order
    assert states(pieces) == {**{k: "ok" for k in ORDER}, "statuses": "later", "protection": "later"}
    # a token that shows no scopes, read with for each permission (STK-5447)
    by = {p.key: p for p in pieces}
    assert by["multica"].detail == ("workspace wexby on board.example, signed in as mandately@wexby.test with the "
                                    "multica sign-in")
    assert by["github"].detail == "reads wexby/api with the gh sign-in"
    assert by["daemon"].detail == "1 Claude Code runtime online: Claude (wx-server)"
    assert by["tools"].detail == "claude has them" and by["zones"].detail == "1 zone: build"
    out = ready.text(pieces)
    assert out.endswith("\nNothing is missing.")
    assert "  ok       Multica: workspace wexby on board.example" in out
    assert "  later    Commit statuses: needed once your rules are on, to post the merge check." in out


@pytest.mark.parametrize("writes,state", [("false", "later"), ("true", "missing")])
def test_the_wake_hook_is_read_for_the_daemons_user_and_named_when_missing(team, tmp_path, writes, state):
    """STK-3312: the hook goes on the agents' machine, for the user that runs the daemon. Mandately's server adds it in
    an agent's run; until it has, this line says so, from that user's own settings."""
    rules(team)
    p = team / ".mandately" / "connections.yml"
    p.write_text(p.read_text().replace("  writes: false\ngit:", f"  writes: {writes}\ngit:"))
    merge(team)
    settings = tmp_path / "daemon-claude" / "settings.json"
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, hook=False))}
    assert by["wake"].state == state and by["wake"].detail.startswith(f"not in {settings}")
    assert by["wake"].fix.startswith("Mandately's server adds it in your agents' next run.")
    assert by["wake"].command == "mand wake install"                # STK-3970: what Copy the fix copies, alone
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}
    assert (by["wake"].state, by["wake"].detail) == ("ok", f"in {settings}")
    away = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, daemon=False))}
    assert (away["wake"].state, away["wake"].reason) == ("unread", "no_daemon")
    assert away["wake"].command == ""                               # two commands to choose between: words alone


@pytest.mark.parametrize("broken", ['{"hooks": ["a"]}', '{"hooks": {"UserPromptSubmit": "x"}}'])
def test_hooks_of_the_wrong_shape_name_the_file_and_the_wake_hook_missing(team, tmp_path, broken):
    """STK-3312: valid JSON whose hooks Claude Code cannot read is a missing wake hook with its file named, never a
    crash of mand ready."""
    rules(team)
    settings = tmp_path / "daemon-claude" / "settings.json"
    e = env(tmp_path, hook=False)
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(broken)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", e)}
    assert (by["wake"].state, by["wake"].detail) == ("missing", f"{settings} holds hooks of the wrong shape: each "
                                                     "event needs a list of entries, each with a list of hooks. Fix "
                                                     "it, then run this again")
    assert by["wake"].fix.startswith("Fix that file, then run mand wake install")
    assert by["wake"].command == ""                                 # a step by hand first: words alone


@pytest.mark.parametrize("writes,said", [
    ("false", "the board's writes are off, the watch week"), ("true", "the board's writes are on"),
    ("{asks: true}", "the board's writes on: asks; off: intake, dispatch, timeouts and shipping"),
    ("{asks: true, timeouts: true, shipping: false}",
     "the board's writes on: asks and timeouts; off: intake, dispatch and shipping")])
def test_the_rules_line_says_which_of_the_boards_writes_are_on(team, tmp_path, writes, said):
    """STK-2984: the board's writes turn on one at a time, and the rules line names them."""
    rules(team)
    p = team / ".mandately" / "connections.yml"
    p.write_text(p.read_text().replace("  writes: false\ngit:", f"  writes: {writes}\ngit:"))
    merge(team)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}
    assert by["rules"].state == "ok" and by["rules"].detail.endswith(f"; {said}")


def test_before_init_the_first_missing_piece_is_the_rules(team, tmp_path):
    pieces = ready.check(team, tmp_path / "state", env(tmp_path, login={"workspace_id": "wexby"}))
    s = states(pieces)
    assert s["multica"] == "ok" and s["daemon"] == "ok" and s["rules"] == "missing"
    assert {k for k, v in s.items() if v == "skipped"} == {"github", "permissions", "tools", "repos", "zones",
                                                            "statuses", "protection"}
    assert ready.text(pieces).endswith("First missing: your rules. Run mand init, then merge its pull request.")
    nothing = ready.check(team, tmp_path / "state", env(tmp_path))
    first = next(p for p in nothing if p.state == "missing")
    assert first.key == "multica" and "--workspace" in first.fix                  # no sign-in names a workspace


def test_each_missing_piece_names_its_fix(team, tmp_path):
    rules(team, zones=False)
    pieces = ready.check(team, tmp_path / "state", env(
        tmp_path, board={"/api/runtimes": [{**RUNTIME, "status": "offline"}],
                         "/api/agents/a-claude/mcp-servers": [],
                         f"/api/workspaces/{WS}/members": [{"user_id": "u-mand", "role": "member"}]},
        path_has_mand=False, git_ok=False, installed=None))
    by = {p.key: p for p in pieces}
    assert by["account"].state == "note" and "Make it an admin" in by["account"].fix
    assert by["daemon"].state == "missing" and "multica daemon start" in by["daemon"].fix
    assert by["path"].state == "missing" and "pipx ensurepath" in by["path"].fix
    assert by["push"].state == "missing" and "terminal prompts disabled" in by["push"].detail
    assert by["fetch"].state == "missing" and "gh auth setup-git" in by["fetch"].fix
    assert by["tools"].state == "missing" and by["tools"].detail == "claude has none"
    assert by["schedule"].state == "missing" and by["schedule"].fix.startswith("Run mand schedule install.")
    assert by["zones"].state == "note" and ".mandately/zones.yml" in by["zones"].fix       # as runner check: a note
    out = ready.text(pieces)
    assert out.endswith("First missing: the daemon. Start the daemon on your server with multica daemon start, "
                        "signed in as the Mandately account.")                # mand ready's words, as before
    # STK-3970: the one command a fix runs, for the screens' Copy the fix; none where the fix is more than one
    assert {k: p.command for k, p in by.items() if p.fix} == {
        "account": "", "daemon": "multica daemon start", "path": "", "push": "", "fetch": "", "tools": "",
        "schedule": "mand schedule install", "zones": ""}             # the token reads each permission: no fix
    assert "  note     The Mandately account: a member of the workspace" in out


def test_what_cannot_be_read_from_here_says_how_to_check_it_by_hand(team, tmp_path):
    rules(team, git_writes=True)
    pieces = ready.check(team, tmp_path / "state", env(
        tmp_path, daemon=False, git={"/repos/wexby/api/rules/branches/main": []},
        git_errors={"/repos/wexby/api/branches/main/protection/required_status_checks": (403, "Resource not "
                                                                                           "accessible")}))
    by = {p.key: p for p in pieces}
    assert by["path"].state == "unread" and "Run mand ready on the daemon's machine" in by["path"].fix
    assert by["statuses"].state == "unread"                         # a fine-grained token shows no scopes
    assert by["protection"].state == "unread" and by["protection"].fix == (
        "As a repository admin, run gh api repos/wexby/api/branches/main/protection --jq "
        ".required_status_checks.contexts and check that it lists mandately/merge-check.")
    assert "Settings, Developer settings" in by["statuses"].fix
    assert by["protection"].command == ("gh api repos/wexby/api/branches/main/protection --jq "
                                        ".required_status_checks.contexts")
    assert (by["path"].command, by["statuses"].command, by["multica"].command) == ("", "", "")
    assert not any(p.state == "missing" for p in pieces)
    assert ready.text(pieces).endswith("Nothing is missing.")


def test_once_the_rules_are_on_statuses_and_branch_protection_are_checked(team, tmp_path):
    rules(team, git_writes=True)
    scopes = {"/repos/wexby/api": {"x-oauth-scopes": "repo, read:org"}}
    on = states(ready.check(team, tmp_path / "state", env(tmp_path, git_headers=scopes)))
    assert (on["statuses"], on["protection"]) == ("ok", "note")       # a token's status: any writer may post it
    on = states(ready.check(team, tmp_path / "state", env(tmp_path, git_headers=scopes, app=7, git=PINNED)))
    assert (on["statuses"], on["protection"]) == ("ok", "ok")
    off = ready.check(team, tmp_path / "state", env(
        tmp_path, git_headers={"/repos/wexby/api": {"x-oauth-scopes": "read:org"}},
        git={"/repos/wexby/api/rules/branches/main": []},
        git_errors={"/repos/wexby/api/branches/main/protection/required_status_checks": (404, "Branch not "
                                                                                           "protected")}))
    by = {p.key: p for p in off}
    assert by["statuses"].state == "missing" and by["protection"].state == "missing"
    assert by["protection"].detail == "wexby/api lets a change merge to main without mandately/merge-check"


def test_branch_protection_is_ok_only_when_main_requires_the_merge_check_from_mandatelys_app(team, tmp_path):
    """STK-3166: a requirement of the merge check's name alone lets any account that may write to the repository post
    it, an agent's push account too. It is ok only when it names the App that posts the merge check."""
    rules(team, git_writes=True)
    scopes = {"/repos/wexby/api": {"x-oauth-scopes": "repo"}}

    def protection(**kw):
        return {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, git_headers=scopes, **kw))}[
            "protection"]
    got = protection(app=7, git=PINNED)
    assert (got.state, got.detail) == ("ok", "main requires mandately/merge-check from Mandately's GitHub App")
    got = protection(app=7)                                           # GIT: required, no source named
    assert (got.state, got.detail) == ("missing", "main in wexby/api requires mandately/merge-check from any account "
                                                  "that may write to it, so an agent's push account can post it")
    assert got.fix.startswith("On your stack's page, an owner opens Integrations, Merge check, and presses Require it "
                              "on main again: it names Mandately's GitHub App as the source. Or in wexby/api's "
                              "settings on GitHub, set the source of mandately/merge-check to Mandately's App.")
    other = {"/repos/wexby/api/rules/branches/main": [{"type": "required_status_checks", "parameters": {
        "required_status_checks": [{"context": "mandately/merge-check", "integration_id": 99}]}}]}
    assert protection(app=7, git=other).state == "missing"           # another App's requirement is not Mandately's
    got = protection()                                                # a token
    assert (got.state, got.detail) == ("note", "main requires mandately/merge-check, and any account that may write "
                                               "to your repository can post it, an agent's push account too")
    assert got.fix == ("A requirement can name a GitHub App as the source, never a token. Give Mandately a GitHub App, "
                       "and main requires the check from it. Read Require the check from Mandately's App in the "
                       "install guide.")
    by_protection = {"/repos/wexby/api/rules/branches/main": [],
                     "/repos/wexby/api/branches/main/protection/required_status_checks": {"checks": [
                         {"context": "mandately/merge-check", "app_id": 7}]}}
    assert protection(app=7, git=by_protection).state == "ok"
    got = protection(app=7, git={"/repos/wexby/api/rules/branches/main": []}, git_errors={
        "/repos/wexby/api/branches/main/protection/required_status_checks": (404, "Branch not protected")})
    assert got.state == "missing" and got.reason == "unprotected"     # the unread and missing cases stay
    assert "requires mandately/merge-check, with Mandately's GitHub App as its source." in got.fix


def test_with_an_app_ready_names_the_app_and_reads_its_checks_permission(team, tmp_path, monkeypatch):
    """STK-3167: on a test repository, ready said "with the gh sign-in" while the connection read as the App, and
    "unread" for its permissions, though GitHub gives them with the installation token."""
    rules(team, git_writes=True)
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_shell")                   # the App wins over a token in the shell
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, git=PINNED,
                                                                       app_perms={"checks": "write"}))}
    assert (by["github"].state, by["github"].detail) == ("ok", "reads wexby/api with Mandately's GitHub App")
    assert (by["statuses"].state, by["statuses"].detail) == ("ok", "the App may post the merge check as a check run")
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, git=PINNED,
                                                                       app_perms={"checks": "read"}))}
    assert (by["statuses"].state, by["statuses"].detail) == (
        "missing", "the App may not post check runs in wexby/api, which is how it posts the merge check")
    assert by["statuses"].fix == ("On GitHub, open the App's settings, set Checks: Read and write, then accept the new "
                                  "permission on its installation.")


def test_with_an_app_the_commit_statuses_line_names_the_checks_permission(team, tmp_path):
    rules(team, git_writes=True)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, git=PINNED))}
    assert by["statuses"].state == "unread"                           # GitHub shows an App's token no scopes
    assert by["statuses"].detail == "GitHub shows no permissions for a GitHub App, which posts the merge check as a " \
                                    "check run"
    assert by["statuses"].fix == ("On GitHub, open the App's settings and check Checks: Read and write, and Commit "
                                  "statuses: Read and write.")


def test_a_token_that_cannot_read_a_repository_is_missing(team, tmp_path):
    rules(team)
    pieces = ready.check(team, tmp_path / "state", env(tmp_path, git_errors={"/repos/wexby/api": (404, "Not Found")}))
    by = {p.key: p for p in pieces}
    assert by["github"].state == "missing" and by["github"].detail == "the gh sign-in cannot read wexby/api (HTTP 404)"
    assert by["statuses"].state == "skipped"


def test_mand_ready_exits_1_while_a_piece_is_missing_and_prints_json(team, tmp_path, monkeypatch, capsys):
    rules(team)
    stubs = [env(tmp_path, installed=None), env(tmp_path)]
    monkeypatch.setattr(ready, "Env", lambda: stubs.pop(0))
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert cli.main(["-C", str(team), "ready", "--json", "--state", str(tmp_path / "state")]) == 1
    d = json.loads(capsys.readouterr().out)
    assert d["first_missing"] == "schedule" and [p["key"] for p in d["pieces"]] == ORDER
    assert {p["key"]: p["command"] for p in d["pieces"]}["schedule"] == "mand schedule install"   # added, none removed
    no_ledger = ("Not kept for your stack's page: this machine has no ledger. To keep it, set MANDATELY_LEDGER_URL to "
                 "your stack's ledger, then run mand ready again.")
    assert (d["kept"]["kept"], d["kept"]["reason"], d["kept"]["line"]) == (False, "no_ledger", no_ledger)
    assert cli.main(["-C", str(team), "ready", "--state", str(tmp_path / "state")]) == 0
    assert capsys.readouterr().out.rstrip().splitlines()[-2:] == ["Nothing is missing.", no_ledger]
    assert cli.main(["-C", str(team), "ready", "--unmerged"]) == 2



# --- what could not be read is unread, never lost (review 1) ------------------------------------------------------------
def test_a_mistake_in_connections_or_in_a_rule_makes_the_rules_missing(team, tmp_path):
    rules(team)
    conns = team / ".mandately" / "connections.yml"
    conns.write_text("board:\n  kind: ''\n")
    merge(team)
    pieces = ready.check(team, tmp_path / "state", env(tmp_path, login={"workspace_id": "wexby"}))
    by = {p.key: p for p in pieces}
    assert by["rules"].state == "missing" and "connections.yml" in by["rules"].detail
    assert by["multica"].state == "ok"                              # read from the sign-in, as before init
    assert {k for k, v in states(pieces).items() if v == "skipped"} >= {"github", "tools", "zones"}
    assert next(p for p in pieces if p.state == "missing").key == "rules"

    rules(team)
    (team / ".mandately" / "people.yml").write_text("people: [")      # not YAML: load_rules fails, never check()
    merge(team)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}
    assert by["rules"].state == "missing" and "people.yml" in by["rules"].detail


@pytest.mark.parametrize("status", [503, 429, None])
def test_a_board_that_does_not_answer_is_unread_with_a_hand_check(team, tmp_path, status):
    rules(team)
    pieces = ready.check(team, tmp_path / "state", env(
        tmp_path, board_errors={"/api/workspaces": (status, "connection refused" if status is None else "busy")}))
    by = {p.key: p for p in pieces}
    assert by["multica"].state == "unread" and "multica workspace list" in by["multica"].fix
    assert by["account"].state == "skipped" and by["tools"].state == "skipped"
    assert not any(p.state == "missing" for p in pieces)


def test_a_board_that_refuses_the_token_is_missing_with_the_sign_in(team, tmp_path):
    rules(team)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, board_errors={"/api/workspaces": (401, "invalid token")}))}
    assert by["multica"].state == "missing" and "multica login --token" in by["multica"].fix
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, board={"/api/workspaces": []}))}                  # the account is in no such workspace
    assert by["multica"].state == "missing"


def test_the_role_runtimes_and_agents_unread_give_a_multica_command(team, tmp_path):
    rules(team)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, board_errors={
        f"/api/workspaces/{WS}/members": (502, "bad gateway"), "/api/runtimes": (None, "timed out"),
        "/api/agents": (503, "busy")}))}
    assert by["account"].state == "unread" and "multica workspace member list" in by["account"].fix
    assert by["daemon"].state == "unread" and "multica runtime list" in by["daemon"].fix
    assert by["tools"].state == "unread" and "multica agent mcp list" in by["tools"].fix
    assert (by["account"].command, by["daemon"].command, by["tools"].command) == (
        "multica workspace member list", "multica runtime list", "")    # the tools' check is two commands


def test_a_fixs_command_is_one_its_words_name_and_a_fix_of_other_shapes_has_none():
    """STK-3970: Copy the fix copies `command` alone, so it is a command the fix's own words name, never the words.
    Where another module words the fix (the stack's, the schedule's), it is read from a fix that opens with one command
    and has no other step."""
    said = {"Run mand up.": "mand up",
            "Run mand up again: it points every mand here at the stack's ledger.": "mand up",
            "Run mand schedule install --with hatchet again.": "mand schedule install --with hatchet",
            "Run loginctl enable-linger $USER.": "loginctl enable-linger $USER",
            "Run mand schedule install. It runs the other jobs, and leaves the watch to the stack.":
                "mand schedule install",
            "Run mand up, then docker compose ps in ~/mandately to see each service.": "",
            "Read why with journalctl --user -u mandately-worker, then run mand schedule install --with hatchet "
            "again.": "",
            "Run mand schedule remove in /srv/rules, then mand schedule install here.": "",
            "Take MANDATELY_LEDGER_URL out of ~/.config/mandately/env, then run mand up again: it names the stack's "
            "ledger there.": "",
            "Fix it by pull request.": ""}
    assert {fix: ready._run_alone(fix) for fix in said} == said
    assert all(c in fix for fix, c in said.items())
    assert ready._no_git(None, "mandately", "connections.env")[2] == "mand up"


def test_each_end_ready_names_is_a_row_with_its_pieces_label():
    """STK-5433: a piece's words are rows (core.setup_check `PIECE_ENDS`, `PIECE_WORDS`; its fix core.lines `READY`),
    and cli/ready.py names the row it picks: a name no table holds would fail only on the arm that picks it, which a
    case may not reach. Each end's piece has its label, and each fix is an end's or one a piece's code picks."""
    import re
    from mandately.core import lines, setup_check
    tables = set(setup_check.PIECE_ENDS) | set(setup_check.PIECE_WORDS) | set(lines.READY)
    pieces = "|".join(setup_check.PIECE_LABELS)
    named = set(re.findall(rf'"((?:{pieces}|source|kept|proof|signins|writes):[a-z_]+)"',
                           Path(ready.__file__).read_text()))
    assert named and named - tables == set()
    assert {end.split(":")[0] for end in setup_check.PIECE_ENDS} <= set(setup_check.PIECE_LABELS)
    assert {row[0] for row in setup_check.PIECE_ENDS.values()} <= set(ready.LABELS)


@pytest.mark.parametrize("status", [502, 429, None])
def test_github_that_does_not_answer_is_unread_and_a_refused_token_missing(team, tmp_path, status):
    rules(team)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, git_errors={"/repos/wexby/api": (status, "no answer" if status is None else "busy")}))}
    assert by["github"].state == "unread" and "gh api repos/wexby/api" in by["github"].fix
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, git_errors={"/repos/wexby/api": (401, "Bad credentials")}))}
    assert by["github"].state == "missing" and by["github"].detail == "GitHub refused the gh sign-in (HTTP 401)"
    assert "~/.config/mandately/env" in by["github"].fix


def test_branch_protection_with_no_answer_is_unread_not_a_crash(team, tmp_path):
    rules(team, git_writes=True)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, git_headers={"/repos/wexby/api": {"x-oauth-scopes": "repo"}},
        git_errors={"/repos/wexby/api/rules/branches/main": (None, "connection reset")}))}
    assert by["statuses"].state == "ok" and by["protection"].state == "unread"


def test_public_repo_may_post_statuses_on_a_public_repository(team, tmp_path):
    rules(team, git_writes=True)
    public = {"/repos/wexby/api": {"default_branch": "main", "private": False, "permissions": {"push": False}}}
    scopes = {"/repos/wexby/api": {"x-oauth-scopes": "public_repo"}}
    assert states(ready.check(team, tmp_path / "state", env(tmp_path, git=public, git_headers=scopes)))[
        "statuses"] == "ok"
    private = {"/repos/wexby/api": {**public["/repos/wexby/api"], "private": True}}
    assert states(ready.check(team, tmp_path / "state", env(tmp_path, git=private, git_headers=scopes)))[
        "statuses"] == "missing"


# --- the tokens it checks are the ones the jobs read (review 5) --------------------------------------------------------
def test_every_mand_reads_the_tokens_file_and_a_shell_value_wins(tmp_path, monkeypatch):
    f = tmp_path / "env"
    f.write_text("# Mandately's tokens\nMANDATELY_TEST_A=from-file\nMANDATELY_TEST_B='quoted'\n\nnot a pair\n"
                 "MANDATELY_TEST_C=from-file\n")
    monkeypatch.setenv("MANDATELY_ENV_FILE", str(f))
    for k in ("MANDATELY_TEST_A", "MANDATELY_TEST_B", "MANDATELY_TEST_C"):
        monkeypatch.setenv(k, "x")                  # so the teardown removes what the file sets
        monkeypatch.delenv(k)
    monkeypatch.setenv("MANDATELY_TEST_C", "from-shell")
    assert cli.main([]) == 0                        # every verb, help included, reads it first
    import os
    assert os.environ["MANDATELY_TEST_A"] == "from-file" and os.environ["MANDATELY_TEST_B"] == "quoted"
    assert os.environ["MANDATELY_TEST_C"] == "from-shell"
    assert local.FROM_FILE >= {"MANDATELY_TEST_A", "MANDATELY_TEST_B"} and "MANDATELY_TEST_C" not in local.FROM_FILE


def test_ready_names_where_each_token_came_from(team, tmp_path, monkeypatch):
    rules(team)
    f = tmp_path / "env"
    f.write_text("MULTICA_TOKEN=mul_file\nGITHUB_TOKEN=ghp_file\n")
    monkeypatch.setenv("MANDATELY_ENV_FILE", str(f))
    monkeypatch.setenv("MULTICA_TOKEN", "x")
    monkeypatch.delenv("MULTICA_TOKEN")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_shell")             # the person's own, in this shell
    local.load_env_file()
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}
    assert by["multica"].state == "ok" and by["multica"].detail.endswith(f"with the token in {f}")
    assert by["github"].state == "note" and "GITHUB_TOKEN of this shell, not the token your jobs read" in \
        by["github"].detail
    assert "Unset GITHUB_TOKEN" in by["github"].fix


# --- the machine's own reads, unstubbed (review 15) -------------------------------------------------------------------
def test_the_real_reads_of_the_daemon_its_environment_and_its_path(tmp_path, monkeypatch):
    import os
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    status = tmp_path / "status.json"
    (bin_ / "multica").write_text(f"#!/bin/sh\ncat {status}\n")
    (bin_ / "multica").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ['PATH']}")
    status.write_text(json.dumps({"status": "running", "pid": 4242}))
    assert ready._daemon() == {"status": "running", "pid": 4242}
    status.write_text(json.dumps({"status": "stopped"}))
    assert ready._daemon() is None
    status.write_text("not json")
    assert ready._daemon() is None

    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / "mand").write_text("")                    # there, but not a program
    (bin_ / "mand").write_text("#!/bin/sh\n")
    (bin_ / "mand").chmod(0o755)
    assert ready._on_path("mand", f"{tmp_path / 'plain'}{os.pathsep}{bin_}") == str(bin_ / "mand")
    assert ready._on_path("mand", str(tmp_path / "plain")) is None and ready._on_path("mand", "") is None

    if not Path("/proc/self/environ").exists():
        pytest.skip("no /proc here, as on macOS: the daemon's PATH is unread there")
    import subprocess as sp
    daemon = sp.Popen([shutil.which("sleep"), "30"], env={"PATH": str(bin_)})   # started with a PATH of its own
    try:
        import time
        for _ in range(50):                         # the new process shows its environment once exec has finished
            if ready._environ_of(daemon.pid) == {"PATH": str(bin_)}:
                break
            time.sleep(0.05)
        assert ready._environ_of(daemon.pid) == {"PATH": str(bin_)}
    finally:
        daemon.kill()
        daemon.wait()
    assert ready._environ_of(2 ** 22 + 1) == {}                    # no such process

    def refused(self):
        raise PermissionError(13, "Permission denied", str(self))
    monkeypatch.setattr(Path, "read_bytes", refused)               # another user's daemon, as Linux answers for it
    assert ready._environ_of(daemon.pid) == {}


def test_the_daemons_service_is_read_from_systemd_when_proc_refuses(tmp_path, monkeypatch):
    """STK-2807 runs 3 and 4: mand start goes on in `sg docker`, and Linux refuses /proc/<pid>/environ of the daemon,
    the same user in another group. systemd says what the service starts with."""
    tokens = tmp_path / "multica-daemon.env"
    tokens.write_text("CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-from-the-file\n")
    said = {"MainPID": "4242\n", "Environment": '"PATH=/home/ann/.local/bin:/usr/bin" LANG=C.UTF-8\n',
            "EnvironmentFiles": f"{tokens} (ignore_errors=yes)\n"}

    def run(argv):
        if argv[:3] == ["systemctl", "--user", "show-environment"]:
            return subprocess.CompletedProcess(argv, 0, "HOME=/home/ann\nPATH=/usr/bin\nUSER=ann\n", "")
        assert argv[:4] == ["systemctl", "--user", "show", ready.DAEMON_UNIT]
        return subprocess.CompletedProcess(argv, 0, said[argv[5]], "")

    def refused(self):
        raise PermissionError(13, "Permission denied", str(self))
    monkeypatch.setattr(ready, "_run", run)
    monkeypatch.setattr(Path, "read_bytes", refused)
    assert ready._environ_of(4242) == {"HOME": "/home/ann", "USER": "ann", "LANG": "C.UTF-8",
                                       "PATH": "/home/ann/.local/bin:/usr/bin",
                                       "CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-from-the-file"}
    assert ready._environ_of(4243) == {}                            # not the service's process: nothing read


def test_a_daemon_whose_environment_cannot_be_read_leaves_its_path_unread(team, tmp_path):
    rules(team)
    e = env(tmp_path)
    e.environ_of = ready._environ_of                                # the real read, of a pid nobody can open
    e.daemon = lambda: {"pid": 2 ** 22 + 1, "status": "running"}
    by = {p.key: p for p in ready.check(team, tmp_path / "state", e)}
    assert by["path"].state == "unread" and "command -v mand" in by["path"].fix


def test_claude_code_signed_out_for_the_daemons_user_is_missing_though_its_runtime_is_online(team, tmp_path):
    """STK-3019: the rehearsal's ready said "1 Claude Code runtime online" while Claude Code was not signed in for the
    daemon's user, so no run could start. It asks `claude auth status` in the daemon's environment."""
    rules(team)
    asked = []
    out = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, claude=lambda environ: asked.append(environ) or {"loggedIn": False}))}
    assert asked == [{"PATH": str(tmp_path / "bin"),                  # the daemon's environment, not this shell's
                      "CLAUDE_CONFIG_DIR": str(tmp_path / "daemon-claude")}]
    assert out["daemon"].state == "ok" and out["signin"].state == "missing"
    assert out["signin"].detail == "not signed in for the daemon's user, so your agents' runs cannot start"
    assert "claude setup-token" in out["signin"].fix and "CLAUDE_CODE_OAUTH_TOKEN" in out["signin"].fix
    unread = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, claude=lambda environ: None))}
    assert unread["signin"].state == "unread" and "claude -p ready" in unread["signin"].fix
    none = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, daemon=False))}
    assert none["signin"].state == "unread" and none["signin"].detail == "no daemon runs on this machine"


# a browser code (code#state) and the two shapes, made up here: never a real value
CODE = "c" * 48 + "#" + "s" * 43
TOKEN = "sk-ant-oat01-" + "t" * 40
KEY = "sk-ant-api03-" + "k" * 40


def test_a_token_in_the_wrong_shape_is_named_without_its_value_and_no_turn_is_made(team, tmp_path):
    """STK-3065: run 2 saved the browser's code (code#state, 92 characters) as the token. claude auth status said
    signed in, mand ready said nothing is missing, and every agent run failed with a 401."""
    rules(team)
    turns = []
    cases = {
        "code": ({"CLAUDE_CODE_OAUTH_TOKEN": CODE}, "the code your browser showed", "claude setup-token"),
        "key as token": ({"CLAUDE_CODE_OAUTH_TOKEN": KEY}, "holds an API key, not a sign-in token",
                         "as ANTHROPIC_API_KEY instead"),
        "token as key": ({"ANTHROPIC_API_KEY": TOKEN}, "holds a sign-in token, not an API key",
                         "as CLAUDE_CODE_OAUTH_TOKEN instead"),
        "other": ({"CLAUDE_CODE_OAUTH_TOKEN": "x" * 30}, "a token starts sk-ant-oat01-", "claude setup-token"),
    }
    for name, (daemon_env, said, fix) in cases.items():
        e = env(tmp_path, daemon_env=daemon_env, turn=lambda environ: turns.append(environ) or (True, ""))
        pieces = ready.check(team, tmp_path / "state", e)
        out = {p.key: p for p in pieces}["signin"]
        assert out.state == "missing" and said in out.detail and fix in out.fix, name
        assert out.detail.endswith("so your agents' runs fail"), name
        printed = ready.text(pieces) + json.dumps([dataclasses.asdict(p) for p in pieces])
        assert not any(v in printed for v in daemon_env.values()), name       # the value is never printed
    assert turns == []                                          # a token in the wrong shape spends no turn


def test_the_sign_in_is_proven_by_one_short_turn_in_the_daemons_environment(team, tmp_path):
    """STK-3065: a token in the right shape that Claude refuses is missing, with Claude Code's own line; a turn that
    gives no answer is unread, with the way to try it by hand."""
    rules(team)
    asked = []
    ok = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, daemon_env={"CLAUDE_CODE_OAUTH_TOKEN": TOKEN},
        turn=lambda environ: asked.append(environ) or (True, "")))}["signin"]
    assert asked == [{"PATH": str(tmp_path / "bin"), "CLAUDE_CONFIG_DIR": str(tmp_path / "daemon-claude"),
                     "CLAUDE_CODE_OAUTH_TOKEN": TOKEN}]     # the daemon's, once
    assert ok.state == "ok" and ok.detail == "signed in for the daemon's user, and Claude answered one short turn"
    refused = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, daemon_env={"CLAUDE_CODE_OAUTH_TOKEN": TOKEN},
        turn=lambda environ: (False, "Failed to authenticate. API Error: 401 Invalid bearer token")))}["signin"]
    assert refused.state == "missing" and refused.fix == ready.READY["signin:refused"]
    assert refused.detail == ("Claude refused the daemon's sign-in (Failed to authenticate. API Error: 401 Invalid "
                              "bearer token), so your agents' runs fail")
    keyed = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, daemon_env={"ANTHROPIC_API_KEY": KEY}, turn=lambda environ: (False, "Invalid API key")))}["signin"]
    assert keyed.state == "missing" and keyed.fix == ready.READY["signin:keyed"]
    quiet = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, turn=lambda environ: (None, "Claude Code gave no answer in 120 seconds")))}["signin"]
    assert quiet.state == "unread" and quiet.fix == ready.READY["signin:by_hand"] and "120 seconds" in quiet.detail


def test_the_turn_reads_claude_codes_answer_and_says_why_without_the_token(tmp_path):
    """The real `_turn`, with a stand-in claude on the daemon's PATH: its arguments, its folder and its answers."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "argv"

    def claude(stdout: str, code: int) -> dict:
        (bin_ / "claude").write_text(f"#!/bin/sh\npwd > {log}\necho \"$@\" >> {log}\ncat <<'EOF'\n{stdout}\nEOF\n"
                                     f"exit {code}\n")
        (bin_ / "claude").chmod(0o755)
        return {"PATH": f"{bin_}:/usr/bin:/bin", "CLAUDE_CODE_OAUTH_TOKEN": TOKEN}
    environ = claude(json.dumps({"type": "result", "is_error": False, "result": "ready"}), 0)
    assert ready._turn(environ) == (True, "")
    where, argv = log.read_text().splitlines()
    assert argv == f"-p {ready.TURN} --max-turns 1 --output-format json" and where != str(Path.cwd())
    environ = claude(json.dumps({"type": "result", "is_error": True,
                                 "result": f"Failed to authenticate. API Error: 401 bad token {TOKEN}"}), 1)
    answered, why = ready._turn(environ)
    assert answered is False and why.startswith("Failed to authenticate. API Error: 401") and TOKEN not in why
    assert ready._turn(claude("Could not reach api.anthropic.com", 1)) == (None, "Could not reach api.anthropic.com")
    assert ready._turn({"PATH": str(tmp_path / "none")}) == (None, "the daemon finds no claude")


def test_ready_help_says_it_makes_one_turn_on_the_teams_account(capsys):
    with pytest.raises(SystemExit):
        cli.main(["ready", "--help"])
    assert "one short Claude Code turn" in " ".join(capsys.readouterr().out.split())


def test_a_daemon_on_another_multica_than_the_guides_is_a_note(team, tmp_path):
    rules(team)
    other = {"/api/runtimes": [{**RUNTIME, "metadata": {"version": "2.1.280 (Claude Code)", "cli_version": "0.6.2"}}]}
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, board=other))}
    assert by["daemon"].state == "note" and by["daemon"].detail.endswith("on Multica 0.6.2")
    assert by["daemon"].fix.startswith(f"The install guide is tested with Multica {ready.MULTICA_TESTED}.")
    same = {"/api/runtimes": [{**RUNTIME, "metadata": {"cli_version": ready.MULTICA_TESTED}}]}
    assert states(ready.check(team, tmp_path / "state", env(tmp_path, board=same)))["daemon"] == "ok"


def test_a_project_block_still_headed_initiative_is_a_note_with_its_rename_and_none_says_nothing(team, tmp_path,
                                                                                                  monkeypatch):
    """STK-3055: the block reads the same under its old heading; mand ready names each project still using it."""
    from datetime import datetime, timezone

    from mandately.cli import local
    from mandately.core import checks
    from mandately.core.events import Actor, Event
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    rules(team)
    state = tmp_path / "state"
    assert "blocks" not in states(ready.check(team, state, env(tmp_path)))
    state.mkdir(exist_ok=True)
    led = local.open_ledger(state)
    for name, heading in (("Trial", "## Initiative"), ("Site", "## Initiative"), ("App", "## Outcomes")):
        checks.note(Event("board", "issue.comment", datetime(2026, 11, 16, tzinfo=timezone.utc), "WX-1",
                          Actor("ann", "Ann"), {"project": name, "outcomes_block": f"{heading}\nstage: retire\n"
                                                                                    "outcome: one"}, id=name), led)
    led.db.close()
    by = {p.key: p for p in ready.check(team, state, env(tmp_path))}
    assert (by["blocks"].state, by["blocks"].label) == ("note", "Project blocks")
    assert by["blocks"].detail == ("Site and Trial head their block ## Initiative, the heading before projects. It "
                                   "reads the same as ## Outcomes")
    assert by["blocks"].fix == ("In each project's description on your board, rename the heading to ## Outcomes. "
                                "Nothing else changes.")


def test_a_repository_the_workspace_does_not_register_is_missing(team, tmp_path):
    """STK-3019: the workspace registered no repository, so the first run started in an empty folder and its brief
    failed with "No git repository"."""
    rules(team)
    bare = {f"/api/workspaces/{WS}": {"id": WS, "repos": []}}
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, board=bare))}
    assert by["repos"].state == "missing" and by["repos"].detail == (
        "wexby/api is not registered with the workspace, so your agents' runs start without a checkout")
    assert by["repos"].fix == "As a workspace admin, run multica repo add https://github.com/wexby/api.git."
    rules(team, board_writes=True)
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, board=bare))}
    assert by["repos"].fix.startswith("Run mand agents push, or run multica repo add")
    ssh = {f"/api/workspaces/{WS}": {"id": WS, "repos": [{"url": "git@github.com:Wexby/API.git"}]}}
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, board=ssh))}
    assert by["repos"].state == "ok" and by["repos"].detail == "wexby/api registered with the workspace"


def test_a_token_that_may_not_read_the_checks_main_requires_is_missing(team, tmp_path):
    """STK-3019: a fine-grained token cannot hold the Checks permission, so a check of GitHub Actions is read from its
    workflow runs, which needs read access to actions."""
    rules(team, git_writes=True)
    scopes = {"/repos/wexby/api": {"x-oauth-scopes": "repo"}}
    more = {"/repos/wexby/api/rules/branches/main": [{"type": "required_status_checks", "parameters": {
                "required_status_checks": [{"context": "mandately/merge-check", "integration_id": 7},
                                           {"context": "ci"}]}}],
            "/repos/wexby/api/commits/main": {"sha": "a" * 40, "parents": []},
            f"/repos/wexby/api/commits/{'a' * 40}/status": {"statuses": []},
            "/repos/wexby/api/actions/runs": {"workflow_runs": [{"id": 5}]},
            "/repos/wexby/api/actions/runs/5/jobs": {"jobs": [{"id": 1, "name": "ci", "status": "completed",
                                                                "conclusion": "success"}]}}
    runs = f"/repos/wexby/api/commits/{'a' * 40}/check-runs"
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, git_headers=scopes, git=more, app=7, git_errors={runs: (403, "Resource not accessible by personal "
                                                                               "access token")}))}
    assert by["protection"].state == "ok" and by["protection"].detail == (
        "main requires mandately/merge-check from Mandately's GitHub App, and the token reads ci")
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, git_headers=scopes, git=more, app=7, git_errors={runs: (403, "no"), "/repos/wexby/api/actions/runs": (
            403, "no")}))}
    assert by["protection"].state == "missing" and by["protection"].fix == "Give the token read access to actions."
    assert by["protection"].detail == ("main in wexby/api requires ci besides mandately/merge-check, and the token "
                                       "may not read it")


def test_a_required_check_another_app_posts_as_a_check_run_is_a_note_not_ok(team, tmp_path):
    """STK-3019 review: with a fine-grained token the check runs are read from GitHub Actions' jobs, so a required check
    another app posts as a check run is seen nowhere; the merge check counts it as running, never red, and ready said
    "the token reads" it."""
    rules(team, git_writes=True)
    scopes = {"/repos/wexby/api": {"x-oauth-scopes": "repo"}}
    head = "a" * 40
    more = {"/repos/wexby/api/rules/branches/main": [{"type": "required_status_checks", "parameters": {
                "required_status_checks": [{"context": "mandately/merge-check"}, {"context": "ci"},
                                           {"context": "deploy-preview"}, {"context": "sonarcloud"}]}}],
            "/repos/wexby/api/commits/main": {"sha": head, "parents": []},
            f"/repos/wexby/api/commits/{head}/status": {"statuses": [{"context": "deploy-preview",
                                                                       "state": "success"}]},
            f"/repos/wexby/api/commits/{head}/check-runs": {"check_runs": [   # what a classic token would read
                {"id": 2, "name": "sonarcloud", "status": "completed", "conclusion": "failure",
                 "app": {"slug": "sonarcloud"}}]},
            "/repos/wexby/api/actions/runs": {"workflow_runs": [{"id": 5}]},
            "/repos/wexby/api/actions/runs/5/jobs": {"jobs": [{"id": 1, "name": "ci", "status": "completed",
                                                                "conclusion": "success"}]}}
    runs = f"/repos/wexby/api/commits/{head}/check-runs"
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, git_headers=scopes, git=more, git_errors={runs: (403, "Resource not accessible by personal access "
                                                                        "token")}))}
    assert by["protection"].state == "note"
    assert by["protection"].detail == ("main in wexby/api requires sonarcloud, which the token finds in no commit "
                                       "status and no GitHub Actions job: the merge check never sees it red")
    assert by["protection"].fix.startswith("A check another app posts as a check run is read with a GitHub App's "
                                           "token only.")
    more["/repos/wexby/api/rules/branches/main"][0]["parameters"]["required_status_checks"][0]["integration_id"] = 7
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, git_headers=scopes, git=more, app=7))}
    assert by["protection"].state == "ok" and by["protection"].detail == (    # a token that reads the check runs
        "main requires mandately/merge-check from Mandately's GitHub App, and the token reads ci, deploy-preview, "
        "sonarcloud")


# --- what each connection needs, checked against the credential the watch uses (STK-3224) ---------------------------
GRANTED = {"metadata": "read", "contents": "read", "pull_requests": "read", "issues": "read", "deployments": "read"}


def test_an_app_without_deployments_read_is_missing_it_with_its_fix(team, tmp_path):
    """STK-3212 instance 1: GraphQL `deployments` was FORBIDDEN on every pass for 25 minutes, while ready said ok."""
    rules(team)
    perms = {k: v for k, v in GRANTED.items() if k != "deployments"}
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, app_perms=perms))}
    got = by["permissions"]
    assert (got.state, got.detail) == ("missing", "Mandately's GitHub App lacks Deployments: read, which the git "
                                                  "connection uses, so each read or write that needs it fails")
    assert got.fix == ("On GitHub, open the App's settings, set Deployments: Read-only, then accept the new permission "
                       "on its installation.")
    assert by["github"].state == "ok"                                 # it reads the repository; a pass would not
    p = team / ".mandately" / "connections.yml"                       # with releases as deploys, it needs none
    p.write_text(p.read_text().replace("repos: [wexby/api]\n", "repos: [wexby/api]\n  deploys: releases\n"))
    merge(team)
    assert states(ready.check(team, tmp_path / "state", env(tmp_path, app=7, app_perms=perms)))["permissions"] == "ok"


def test_an_app_without_issues_read_is_missing_it(team, tmp_path):
    """STK-3212 instance 2: `/issues/{n}`, its events and the comments need Issues: read."""
    rules(team)
    perms = {k: v for k, v in GRANTED.items() if k not in ("issues", "deployments")}
    got = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, app_perms=perms))}[
        "permissions"]
    assert got.state == "missing" and "lacks Issues: read and Deployments: read," in got.detail
    assert got.fix == ("On GitHub, open the App's settings, set Issues: Read-only and Deployments: Read-only, then "
                       "accept the new permissions on its installation.")


def test_with_writes_on_the_app_also_needs_what_it_writes_with(team, tmp_path):
    rules(team, git_writes=True)
    got = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, git=PINNED,
                                                                        app_perms=GRANTED))}["permissions"]
    assert got.state == "missing"
    assert got.detail.startswith("Mandately's GitHub App lacks Pull requests: write, Contents: write, Commit "
                                 "statuses: read and Checks: write,")
    off = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, app_perms=None))}
    assert off["permissions"].state == "unread"                       # no reading is never ok
    assert off["permissions"].fix.startswith("On GitHub, open the App's settings and check Metadata: Read-only, ")


def test_a_token_is_ok_when_its_scopes_or_its_reads_hold_every_permission(team, tmp_path):
    rules(team)
    classic = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, git_headers={"/repos/wexby/api": {"x-oauth-scopes": "repo, read:org"}}))}["permissions"]
    assert classic.state == "ok"
    fine = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}["permissions"]
    assert (fine.state, fine.detail) == ("ok", "the token reads with each permission the git connection uses: "
                                               "Metadata: read, Pull requests: read, Contents: read, Issues: read and "
                                               "Deployments: read")


def test_a_token_without_deployments_is_missing_it_with_where_to_add_it(team, tmp_path):
    """STK-5447: the rehearsal's fine-grained token had no Deployments. Every pass failed on GraphQL
    `repository.deployments` while `mand ready` and `mand start` said nothing was missing."""
    rules(team)
    pieces = ready.check(team, tmp_path / "state", env(tmp_path, git_errors={
        "/repos/wexby/api/deployments": (403, "Resource not accessible by personal access token")}))
    got = {p.key: p for p in pieces}["permissions"]
    assert (got.state, got.detail) == ("missing", "the token lacks Deployments: read, which the git connection uses: "
                                                  "GitHub refused a read of it in wexby/api (HTTP 403), so each pass "
                                                  "that needs it fails")
    assert got.fix == "On GitHub, open the token in Settings, Developer settings, set Deployments: Read-only, and save it."
    assert not ready.text(pieces).endswith("Nothing is missing.")
    p = team / ".mandately" / "connections.yml"                       # with releases as deploys, it needs none
    p.write_text(p.read_text().replace("repos: [wexby/api]\n", "repos: [wexby/api]\n  deploys: releases\n"))
    merge(team)
    assert {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, git_errors={
        "/repos/wexby/api/deployments": (403, "Resource not accessible")}))}["permissions"].state == "ok"


def test_a_token_that_reads_but_needs_a_write_lists_the_writes_to_check(team, tmp_path):
    rules(team, git_writes=True)
    got = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, git=PINNED))}["permissions"]
    assert got.state == "unread" and got.detail.endswith("; GitHub does not show a fine-grained token's write access")
    assert got.fix == ("On GitHub, open the token in Settings, Developer settings, and check it has Pull requests: "
                       "Read and write, Contents: Read and write and Commit statuses: Read and write.")
    lacking = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, git=PINNED, git_errors={
        "/repos/wexby/api/issues": (403, "Resource not accessible by personal access token"),
        "/repos/wexby/api/commits/main/statuses": (403, "Resource not accessible by personal access token")}))}[
        "permissions"]
    assert lacking.state == "missing" and lacking.detail.startswith(
        "the token lacks Issues: read and Commit statuses: write, which the git connection uses: GitHub refused a "
        "read of each in wexby/api (HTTP 403)")
    assert lacking.fix == ("On GitHub, open the token in Settings, Developer settings, set Issues: Read-only and "
                           "Commit statuses: Read and write, and save it.")


def two_repos(repo: Path) -> None:
    p = repo / ".mandately" / "connections.yml"
    p.write_text(p.read_text().replace("repos: [wexby/api]", "repos: [wexby/api, wexby/web]"))
    merge(repo)


def test_a_repository_the_apps_installation_does_not_cover_is_missing_by_name(team, tmp_path):
    """STK-3212 instance 3: ready said it read both repositories, with this machine's own token, while the stack's App
    was not installed on one, a 404 found only inside the stack."""
    rules(team)
    two_repos(team)
    web = {"/repos/wexby/web": {"default_branch": "main", "permissions": {"push": False}}}
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, app_perms=GRANTED, git=web))}
    assert (by["github"].state, by["github"].detail) == ("missing", "Mandately's GitHub App is not installed on "
                                                                    "wexby/web, so the watch cannot read it")
    assert by["github"].fix == ready.say(ready.READY["github:app_unconnected"], {"repo": "wexby/web"})
    assert "Add wexby/web under Repository access" in by["github"].fix
    assert by["statuses"].state == "skipped" and by["permissions"].state == "skipped"
    both = {**web, "/installation/repositories": {"repositories": [{"full_name": "Wexby/API"},
                                                                    {"full_name": "wexby/web"}]}}
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, app_perms=GRANTED, git=both))}
    assert (by["github"].state, by["github"].detail) == ("ok", "reads wexby/api, wexby/web with Mandately's GitHub App")


STACK = ("ok", "5 services healthy", "")
WATCH = {"MANDATELY_GITHUB_APP_ID": "7", "MANDATELY_GITHUB_APP_KEY": "/srv/app.pem", "GITHUB_TOKEN": "",
         "MULTICA_TOKEN": "mul_x"}


def test_on_a_stack_server_ready_reads_the_credential_of_the_stacks_watch_and_says_so(team, tmp_path, monkeypatch):
    """Item 4: on the host, the stack's watch's App, not this shell's token."""
    rules(team)
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_shell")
    built = []
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, app=7, app_perms=GRANTED, stack=STACK,
                                                                       watch=WATCH, built=built))}
    assert ("git", {"env": WATCH}) in built
    assert by["github"].detail == "reads wexby/api with Mandately's GitHub App, as the stack's watch has it"
    assert by["permissions"].state == "ok"
    bare = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, stack=STACK, watch={"GITHUB_TOKEN": "", "MANDATELY_GITHUB_APP_ID": ""}))}["github"]
    assert (bare.state, bare.detail) == ("missing", "the stack's watch has neither keys.yml: GITHUB_TOKEN held_by "
                                                    "stack:mandately, stack:dashboards: missing from connections.env "
                                                    "nor keys.yml: MANDATELY_GITHUB_APP_ID held_by stack:mandately, "
                                                    "stack:dashboards: missing from connections.env, so every pass "
                                                    "fails on GitHub")       # STK-3321: by their rows, either serves
    assert bare.fix == ("Run mand up again in a checkout of your rules: it gives the stack's watch the App or the "
                        "token in ~/.config/mandately/env, else your gh sign-in's.")
    gh = {p.key: p for p in ready.check(team, tmp_path / "state", env(
        tmp_path, stack=STACK, watch={"GITHUB_TOKEN": "gho_x", "MANDATELY_GITHUB_SOURCE": "gh"}))}["github"]
    assert gh.detail == "reads wexby/api with the gh sign-in's token the stack's watch has"


def chat(repo: Path, extra: str = "") -> None:
    p = repo / ".mandately" / "connections.yml"
    p.write_text(p.read_text() + f"notify:\n  kind: slack\n  writes: true\n{extra}")
    merge(repo)


SLACK = "https://hooks.slack.com/services/T000/B000/abcdefghijkl"


def test_a_chat_variable_the_stacks_watch_lacks_is_missing_by_name(team, tmp_path, monkeypatch):
    """The ready half of STK-3212 instance 4: the webhook's variable was on the host and not in the stack's watch."""
    rules(team)
    chat(team)
    monkeypatch.setenv("SLACK_WEBHOOK_URL", SLACK)
    here = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}["chat"]
    assert here.state == "ok"                                         # no stack: this machine runs the watch
    got = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, stack=STACK, watch=WATCH))}["chat"]
    assert (got.state, got.detail) == ("missing", "the stack's watch lacks keys.yml: SLACK_WEBHOOK_URL held_by "
                                                  "stack:mandately: missing from connections.env, so it pushes "
                                                  "nothing to your chat")
    assert got.fix == ("Put SLACK_WEBHOOK_URL in ~/.config/mandately/env, then run mand up again in a checkout of "
                       "your rules: it gives it to the stack's watch.")      # mand up carries every declared one
    there = {**WATCH, "MANDATELY_SLACK_SLACK_WEBHOOK_URL": SLACK}        # STK-3225: connections.env, as the watch has it
    assert {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, stack=STACK, watch=there))}[
        "chat"].state == "ok"
    other = {**WATCH, "MANDATELY_GOOGLECHAT_SLACK_WEBHOOK_URL": SLACK}   # another connection's own: not the chat's
    assert {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, stack=STACK, watch=other))}[
        "chat"].state == "missing"
    monkeypatch.delenv("SLACK_WEBHOOK_URL")                           # where the check runs, as before
    got = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}["chat"]
    assert got.state == "missing" and "SLACK_WEBHOOK_URL" in got.detail


def test_ready_names_a_missing_key_by_its_row_in_the_keys_registry_with_its_fix(team, tmp_path):
    """STK-3321 (iv): a key the watch lacks is named by its keys.yml row and where it is missing; a row that holds it
    for another service says to give the watch it too; a key the rules need and keys.yml has no row for is a mistake in
    the rules."""
    rules(team)
    chat(team)
    keys = team / ".mandately" / "keys.yml"

    def piece(key: str):
        return {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, stack=STACK, watch=WATCH))}[key]
    keys.write_text("keys:\n  SLACK_WEBHOOK_URL: {held_by: stack:mandately}\n")
    merge(team)
    got = piece("chat")
    assert got.detail == ("the stack's watch lacks keys.yml: SLACK_WEBHOOK_URL held_by stack:mandately: missing from "
                          "connections.env, so it pushes nothing to your chat")
    assert piece("keys").state == "ok"           # the chat's own line names it, not the stack's keys a second time
    assert got.fix.startswith("Put SLACK_WEBHOOK_URL in ~/.config/mandately/env, then run mand up again")
    keys.write_text("keys:\n  SLACK_WEBHOOK_URL: {held_by: [stack:mandately, outside:ci_and_deploy]}\n")
    merge(team)                                 # a holder outside the stack carries nothing: not named as missing
    assert piece("chat").detail == got.detail
    keys.write_text("keys:\n  SLACK_WEBHOOK_URL: {held_by: stack:dashboards}\n")
    merge(team)
    got = piece("chat")
    assert "keys.yml: SLACK_WEBHOOK_URL held_by stack:dashboards: missing from connections.env" in got.detail
    assert got.fix.startswith("Add stack:mandately to the holders of SLACK_WEBHOOK_URL in keys.yml by pull request. ")
    keys.write_text("keys:\n  OTHER_KEY: {held_by: stack:mandately}\n")      # a registry without the webhook's row
    merge(team)
    got = piece("rules")
    assert got.state == "missing"
    assert ("keys.yml: keys has no row for SLACK_WEBHOOK_URL, which the slack connection in connections.yml reads"
            in got.detail)


def test_ready_names_a_key_a_row_gives_the_dashboards_and_their_file_lacks(team, tmp_path):
    """STK-3321, the Conductor's review: the dashboards read GitHub with the git connection's credential, a row each in
    the default pack. Neither the token nor the App in dashboards.env names both rows; either one is enough."""
    rules(team)

    def piece(dashboards: dict):
        held = {"dashboards": ("dashboards.env", dashboards), "grafana": ("grafana.env", {})}
        return {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, stack=STACK, watch=WATCH,
                                                                            held=held))}["keys"]
    got = piece({})
    assert (got.state, got.detail) == ("missing", "the stack's dashboards has neither keys.yml: GITHUB_TOKEN held_by "
                                                  "stack:mandately, stack:dashboards: missing from dashboards.env nor "
                                                  "keys.yml: MANDATELY_GITHUB_APP_ID held_by stack:mandately, "
                                                  "stack:dashboards: missing from dashboards.env")
    assert got.fix == ("Run mand up again in a checkout of your rules: it gives the stack's dashboards the App or the "
                       "token in ~/.config/mandately/env, else your gh sign-in's.")
    assert piece({"GITHUB_TOKEN": "ghp_x"}).state == "ok"
    assert piece({"MANDATELY_GITHUB_APP_ID": "7", "MANDATELY_GITHUB_APP_KEY": "/srv/app.pem"}).state == "ok"


def test_ready_names_a_datasources_key_grafanas_file_lacks_by_its_row(team, tmp_path):
    """STK-3321, the Conductor's review: a key the team's keys.yml gives Grafana (a datasource's password) and
    grafana.env lacks is named by its row, with where it goes; one Grafana holds is fine."""
    rules(team)
    (team / ".mandately" / "keys.yml").write_text("keys:\n  WAREHOUSE_PASSWORD: {held_by: stack:grafana}\n")
    merge(team)

    def piece(grafana: dict):
        held = {"dashboards": ("dashboards.env", {"GITHUB_TOKEN": "ghp_x"}), "grafana": ("grafana.env", grafana)}
        return {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, stack=STACK, watch=WATCH,
                                                                            held=held))}["keys"]
    got = piece({})
    assert (got.state, got.detail) == ("missing", "the stack's grafana lacks keys.yml: WAREHOUSE_PASSWORD held_by "
                                                  "stack:grafana: missing from grafana.env")
    assert got.fix == ("Put WAREHOUSE_PASSWORD in ~/.config/mandately/env, then run mand up again in a checkout of "
                       "your rules: it writes each into grafana.env.")
    got = piece({"WAREHOUSE_PASSWORD": "pw"})
    assert (got.state, got.detail) == ("ok", "each service of the stack holds the keys keys.yml gives it")


def cloud(repo: Path) -> None:
    p = repo / ".mandately" / "connections.yml"
    p.write_text(p.read_text() + "cloud:\n  kind: hetzner\n  writes: true\n")
    merge(repo)


def test_a_cloud_key_or_the_box_key_absent_where_the_watch_runs_is_missing_by_name(team, tmp_path, monkeypatch):
    """STK-3212 instance 8 (B31): in the stack the watch got none of the cloud's keys nor the box key."""
    rules(team)
    cloud(team)
    key = tmp_path / "boxes"
    monkeypatch.delenv("HCLOUD_TOKEN", raising=False)
    monkeypatch.setenv("MANDATELY_BOX_KEY", str(key))

    def piece(**kw):
        return {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, **kw))}["cloud"]
    got = piece()
    assert (got.state, got.detail) == ("missing", "hetzner: this machine lacks keys.yml: HCLOUD_TOKEN held_by "
                                                  "stack:mandately: missing from ~/.config/mandately/env and keys.yml: "
                                                  f"MANDATELY_BOX_KEY held_by stack:mandately: {key} is not a file on "
                                                  "this machine, so the watch starts no test box")
    assert got.fix == (f"Set HCLOUD_TOKEN in ~/.config/mandately/env, where the watch reads it. Make the box key with "
                       f"ssh-keygen -t ed25519 -N '' -f {key}.")
    monkeypatch.setenv("HCLOUD_TOKEN", "hc_x")
    key.write_text("k")
    assert piece().detail == (f"hetzner: this machine lacks keys.yml: MANDATELY_BOX_KEY held_by stack:mandately: "
                              f"{key}.pub is not a file on this machine, so the watch starts no test box")
    key.with_name("boxes.pub").write_text("ssh-ed25519 AAAA")
    assert (piece().state, piece().detail) == ("ok", "hetzner, with its keys and the box key on this machine")
    got = piece(stack=STACK, watch=WATCH)                             # the stack's watch: neither carried
    assert (got.state, got.detail) == ("missing", "hetzner: the stack's watch lacks keys.yml: HCLOUD_TOKEN held_by "
                                                  "stack:mandately: missing from connections.env and keys.yml: "
                                                  "MANDATELY_BOX_KEY held_by stack:mandately: missing from "
                                                  "connections.env, so the watch starts no test box")
    assert got.fix.startswith("Put HCLOUD_TOKEN and MANDATELY_BOX_KEY in ~/.config/mandately/env, then run mand up")
    carried = {**WATCH, "MANDATELY_HETZNER_HCLOUD_TOKEN": "hc_x", "MANDATELY_BOX_KEY": str(key)}  # connections.env's
    assert piece(stack=STACK, watch=carried).state == "ok"


def test_everything_granted_is_ok_and_the_rest_of_the_check_is_unchanged(team, tmp_path):
    rules(team)
    token = ready.check(team, tmp_path / "state", env(tmp_path))
    app = ready.check(team, tmp_path / "state", env(tmp_path, app=7, app_perms=GRANTED))
    assert [p.key for p in app] == ORDER
    by = {p.key: p for p in app}
    assert by["permissions"].state == "ok" and by["permissions"].detail == (
        "the App holds each permission the git connection uses: Metadata: read, Pull requests: read, Contents: read, "
        "Issues: read and Deployments: read")
    assert by["github"].detail == "reads wexby/api with Mandately's GitHub App"
    same = [(p.key, p.state, p.detail, p.fix) for p in app if p.key not in ("github", "permissions")]
    assert same == [(p.key, p.state, p.detail, p.fix) for p in token if p.key not in ("github", "permissions")]
    assert ready.text(app).endswith("Nothing is missing.")


# --- the schedule from the jobs' last runs on the ledger, where nothing found here runs them (STK-3217) -------------
def _ran(state: Path, now, late=(), never=(), only=None) -> list[str]:
    """Each runnable job's last run on the ledger in `state`: for its latest due time, or three due times back for
    `late`, none for `never`; `only` keeps those jobs alone. The jobs the line counts: not the stack's own."""
    from mandately.core import queue, schedule
    state.mkdir(exist_ok=True)
    led = local.open_ledger(state)
    counted = []
    for j in queue.runnable(schedule.load(PACK)):
        if not schedule.stack_job(j.run):
            counted.append(j.name)
        if j.name in never or (only is not None and j.name not in only):
            continue
        due = schedule.last_due(j, now)
        for _ in range(2 if j.name in late else 0):
            due = schedule.last_due(j, due - timedelta(minutes=1))
        led.set_mark(f"{queue.MARK}{j.name}", queue.Run(j.name, due, due, due + timedelta(seconds=10), 0).mark())
    led.db.close()
    return counted


NOW = datetime(2026, 11, 16, 10, 30, 30, tzinfo=timezone.utc)


@pytest.fixture
def no_ledger_url(monkeypatch):
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)


def test_with_nothing_here_running_the_jobs_their_last_runs_on_the_ledger_make_the_schedule_ok(team, tmp_path,
                                                                                               no_ledger_url):
    """The stack's container: no timers, tmux or Hatchet worker for the checkout, and a scheduler elsewhere runs every
    job on the ledger they share."""
    rules(team)
    state = tmp_path / "state"
    counted = _ran(state, NOW)
    by = {p.key: p for p in ready.check(team, state, env(tmp_path, installed=None), now=NOW)}
    assert by["schedule"].state == "ok" and by["schedule"].fix == ""
    assert by["schedule"].detail == f"the jobs' last runs on the ledger: {len(counted)} of {len(counted)} ran on time"


def test_a_job_whose_last_run_is_older_than_twice_its_cadence_is_missing_with_its_last_run(team, tmp_path,
                                                                                           no_ledger_url):
    from mandately.core import queue
    rules(team)
    state = tmp_path / "state"
    counted = _ran(state, NOW, late=("report",))
    by = {p.key: p for p in ready.check(team, state, env(tmp_path, installed=None), now=NOW)}
    led = local.open_ledger(state)
    last = schedule_cli._last(queue.runs(led)["report"])
    led.db.close()
    assert by["schedule"].state == "missing" and by["schedule"].fix == ready.READY["schedule:ledger_late"]
    assert by["schedule"].detail == (f"the jobs' last runs on the ledger: {len(counted) - 1} of {len(counted)} ran "
                                     f"on time; late or failed: report ({last})")
    assert last.startswith("done ")


def test_a_job_never_run_is_late_once_a_due_time_passed_since_it_joined_the_schedule(team, tmp_path, no_ledger_url):
    """As `mand health` says it (core.health `failed_jobs`, STK-3765): `report` runs weekly and `defaults` monthly.
    Joined to the schedule a day ago (the watch's pass keeps when, core.queue `seen`), neither has missed a due time
    yet; joined three weeks ago, both have: report's of 13 November and defaults' of the 1st. Before, the setup check
    judged a job never run against the ledger's earliest run, and called defaults on time."""
    from mandately.core import queue, schedule
    rules(team)
    e, jobs = env(tmp_path, installed=None), schedule.watched(schedule.load(PACK))
    for joined, said in ((NOW - timedelta(days=1), None),
                         (NOW - timedelta(weeks=3), "late or failed: report (not run yet), defaults (not run yet)")):
        state = tmp_path / f"state-{joined:%d}"
        counted = _ran(state, NOW, never=("report", "defaults"))
        led = local.open_ledger(state)
        queue.seen(led, jobs, joined)
        led.db.close()
        by = {p.key: p for p in ready.check(team, state, e, now=NOW)}
        assert by["schedule"].detail == f"the jobs' last runs on the ledger: {len(counted) - 2 * bool(said)} of " \
            f"{len(counted)} ran on time" + (f"; {said}" if said else "")


def test_the_setup_check_and_mand_health_name_the_same_jobs_late_or_failed(team, tmp_path, no_ledger_url):
    """STK-3765 step 3: `report` ran at its latest due time and failed. `mand health` lists it (core.health
    `failed_jobs`); the setup check said every job ran on time, as it ignored a failed run. It reads health's rule now."""
    from mandately.core import health, policy, queue, schedule
    rules(team)
    state = tmp_path / "state"
    counted = _ran(state, NOW)
    jobs = schedule.watched(schedule.load(PACK))
    led = local.open_ledger(state)
    due = schedule.last_due(next(j for j in jobs if j.name == "report"), NOW)
    led.set_mark(f"{queue.MARK}report", queue.Run("report", due, due, due + timedelta(seconds=10), 1).mark())
    failed = [f for f in health.check(policy.load(PACK), led, NOW, NOW - timedelta(days=1), jobs=jobs)
              if f.kind == "failed_jobs"]
    last = schedule_cli._last(queue.runs(led)["report"])
    led.db.close()
    by = {p.key: p for p in ready.check(team, state, env(tmp_path, installed=None), now=NOW)}
    assert [f.units for f in failed] == [["report"]] and last.startswith("failed ")
    assert (by["schedule"].state, by["schedule"].detail) == ("missing", f"the jobs' last runs on the ledger: "
                                                            f"{len(counted) - 1} of {len(counted)} ran on time; late or "
                                                            f"failed: report ({last})")


def test_the_stacks_own_jobs_are_not_counted_and_alone_leave_the_watchs_reading(team, tmp_path, no_ledger_url):
    rules(team)
    state = tmp_path / "state"
    counted = _ran(state, NOW, late=("watch", "dashboards", "baseline"))
    assert "watch" not in counted and "baseline" not in counted
    by = {p.key: p for p in ready.check(team, state, env(tmp_path, installed=None), now=NOW)}
    assert by["schedule"].state == "ok" and f"{len(counted)} of {len(counted)} ran on time" in by["schedule"].detail
    fresh = tmp_path / "fresh"                                  # the watch alone on the ledger: as before STK-3217
    _ran(fresh, NOW, only=("watch",))
    by = {p.key: p for p in ready.check(team, fresh, env(tmp_path, installed=None), now=NOW)}
    assert by["schedule"].state == "ok" and by["schedule"].detail.startswith("the watch ran at ")
    empty = tmp_path / "empty"                                  # a fresh checkout still says how to install it
    by = {p.key: p for p in ready.check(team, empty, env(tmp_path, installed=None), now=NOW)}
    assert by["schedule"].state == "missing" and by["schedule"].detail == "nothing runs your jobs on this machine"
    assert by["schedule"].fix.startswith("Run mand schedule install.")


def test_a_schedule_found_here_reads_as_before_whatever_the_ledger_says(team, tmp_path, no_ledger_url):
    rules(team)
    state = tmp_path / "state"
    _ran(state, NOW, late=("report",))
    by = {p.key: p for p in ready.check(team, state, env(tmp_path), now=NOW)}
    assert (by["schedule"].state, by["schedule"].detail) == ("ok", "systemd timers for this checkout, running")
    problem = ("systemd", "the timers are installed, and report is not running", "Run mand schedule install again.")
    by = {p.key: p for p in ready.check(team, state, env(tmp_path, installed=problem), now=NOW)}
    assert (by["schedule"].state, by["schedule"].detail, by["schedule"].fix) == ("missing", *problem[1:])


def test_a_ledger_that_does_not_open_leaves_the_schedule_not_known_from_it(team, tmp_path, no_ledger_url,
                                                                            monkeypatch):
    rules(team)
    state = tmp_path / "state"
    _ran(state, NOW)

    def locked(*a, **k):
        raise OSError("database is locked")
    monkeypatch.setattr(local, "open_ledger", locked)
    by = {p.key: p for p in ready.check(team, state, env(tmp_path, installed=None), now=NOW)}
    assert by["schedule"].state == "missing" and by["schedule"].detail == (
        "nothing runs your jobs on this machine; the jobs' last runs are not known from the ledger, which did not "
        "open (database is locked)")


def test_ready_names_a_key_the_stack_makes_and_its_env_lacks_by_its_row(team, tmp_path):
    """STK-3860: a key the stack makes is checked in the stack's .env, never in a service's env file, and a missing one
    is named by its default row. A password Postgres holds is never made again: the fix is the .env it was made with."""
    from mandately.evidence import rotation
    rules(team)
    made = {k.name: "x" for k in rotation.made()}

    def piece(settings: dict):
        held = {"dashboards": ("dashboards.env", {"GITHUB_TOKEN": "ghp_x"}), "grafana": ("grafana.env", {})}
        return {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path, stack=STACK, watch=WATCH,
                                                                            held=held, stack_settings=settings))}["keys"]
    assert piece(made).state == "ok"            # none of them in connections.env, dashboards.env or grafana.env
    got = piece({k: v for k, v in made.items() if k != "MANDATELY_DB_PASSWORD"})
    assert (got.state, got.detail) == ("missing", "the stack's .env lacks keys.yml: MANDATELY_DB_PASSWORD held_by "
                                                  "stack:postgres, stack:mandately, stack:page, stack:dashboards: "
                                                  "missing from .env")
    assert got.fix == ("Put back the .env the stack was made with, which holds MANDATELY_DB_PASSWORD, then run mand up "
                       "again. A new password would lock the stack out of its own data, so mand up makes none while "
                       "its database is there.")
    got = piece({k: v for k, v in made.items() if k != "MANDATELY_SESSION_KEY"})
    assert got.detail == ("the stack's .env lacks keys.yml: MANDATELY_SESSION_KEY held_by stack:mandately, "
                          "stack:page: missing from .env")
    assert got.fix == "Run mand up again: it makes MANDATELY_SESSION_KEY into the stack's .env."


def test_stk_4126_a_wake_hook_that_finds_no_mand_from_the_daemons_path_is_named(team, tmp_path):
    """The dev box's hook was the old form, `command -v mand || exit 0; mand wake`, and `mand` lives in a venv the
    daemon's PATH does not hold: the hook exited 0 and ended nothing, and this line said ok."""
    rules(team)
    settings = tmp_path / "daemon-claude" / "settings.json"
    e = env(tmp_path, hook=False, path_has_mand=False)
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [
        {"type": "command", "command": wake.BARE, "timeout": 30}]}]}}))
    by = {p.key: p for p in ready.check(team, tmp_path / "state", e)}
    assert by["wake"].state == "missing"
    assert by["wake"].detail == (f"in {settings}, and does nothing: it runs `mand` from the daemon's PATH, which holds "
                                 "no `mand`, so it exits at once")
    assert by["wake"].command == "mand wake install"
    e = env(tmp_path, hook=False)                       # a `mand` on the daemon's PATH: the old form runs
    assert {p.key: p for p in ready.check(team, tmp_path / "state", e)}["wake"].state == "ok"


def test_where_managed_settings_allow_managed_hooks_only_the_wake_line_reads_that_file(team, tmp_path, monkeypatch):
    rules(team)
    managed = tmp_path / "managed-settings.json"
    managed.write_text(json.dumps({"allowManagedHooksOnly": True}))
    monkeypatch.setattr(wake, "MANAGED", (managed,))
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}     # the user's hook: never loads
    assert (by["wake"].state, by["wake"].detail) == ("missing", f"not in {managed}, which allows managed hooks only, "
                                                     "so no other hook loads")
    assert by["wake"].fix == "Put the entry mand wake install --print prints in that file."
    managed.write_text(json.dumps({"allowManagedHooksOnly": True, "hooks": wake._hooks()}))
    by = {p.key: p for p in ready.check(team, tmp_path / "state", env(tmp_path))}
    assert (by["wake"].state, by["wake"].detail) == ("ok", f"in {managed}")
