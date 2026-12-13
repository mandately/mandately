"""Integrations on the stack's page (STK-3076, boards 19 and 27; UI2, UI4): each connection by what it does, with its
status and a short panel, and the setup check as the banner. The setup check is `mand ready`'s, kept on the ledger by
each machine that runs it (`ready.record`) and run on the stack from the page; each piece shows its newest reading that
read it. A secret is named, never shown: the page learns whether it is set, and a token test answers per permission.

The stack here is test_words.py's (Ann the owner, Bo with release and go, Cara with no right, WX-1 the control issue),
with a GitHub connection to a fake GitHub, Grafana alerts and a Slack chat in connections.yml."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mandately.adapters.base import WritesOff
from mandately.adapters.github import GitHubForge
from mandately.cli import admin, integrations, ready
from mandately.cli.ready import Piece
from mandately.core.ledger import SQLiteLedger
from mandately.core import setup_check, token_choice
from test_ready import env as ready_env
from test_ready import rules, team  # noqa: F401
from test_signin import CONNECTIONS, ENV, _menu, _view, call, multica, repo, sh, sign_in  # noqa: F401
from test_words import CONTROL
import conftest

TOKEN = "github_pat_11ABCDEFG0secret0value0never0shown"     # the token of Mandately's own, in its tokens file
HOST = "shop-server"                                          # the daemon's machine, where mand ready ran


class FakeGitHub:
    """The reads the token test makes, for TOKEN only; Deployments is refused, as for a token without that permission
    (STK-5447's rehearsal token), until `deployments` is set."""

    def __init__(self):
        self.paths: list[str] = []
        self.deployments = False
        self.protected = False                  # set by a POST of a ruleset: from then on main requires the check
        self.posts: list[tuple[str, dict]] = []
        self.deny = False                       # a token that may not administer the repository
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):  # noqa: N802
                path = self.path.split("?")[0]
                fake.paths.append(path)
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self._send(401, {"message": "Bad credentials"})
                answers = {"/repos/wexby/api": {"default_branch": "main", "private": True, "permissions": {"push": True}},
                           "/repos/wexby/api/commits": [], "/repos/wexby/api/pulls": [], "/repos/wexby/api/issues": [],
                           "/repos/wexby/api/commits/main/statuses": [], "/repos/wexby/api/rulesets": [],
                           "/repos/wexby/api/rules/branches/main": [{"type": "required_status_checks", "parameters": {
                               "required_status_checks": [{"context": "mandately/merge-check"}]}}] if fake.protected else [],
                           "/user": {"login": "wexby-bot"}}
                if path == "/repos/wexby/api/deployments":
                    if fake.deployments:
                        return self._send(200, [])
                    return self._send(403, {"message": "Resource not accessible by personal access token"})
                if path == "/repos/wexby/api/branches/main/protection/required_status_checks":
                    return self._send(404, {"message": "Branch not protected"})
                if path in answers:
                    return self._send(200, answers[path])
                self._send(404, {"message": "Not Found"})

            def do_POST(self):  # noqa: N802
                path = self.path.split("?")[0]
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                fake.paths.append(path)
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self._send(401, {"message": "Bad credentials"})
                if path != "/repos/wexby/api/rulesets":
                    return self._send(404, {"message": "Not Found"})
                if fake.deny:
                    return self._send(403, {"message": "Resource not accessible by personal access token"})
                fake.posts.append((path, body))
                fake.protected = True
                self._send(201, {"id": 5})

            def _send(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class FakeBoard(conftest.FakeBoard):
    """The watch's board, as Make the control issue uses it: `tagged` lists the issues carrying a tag, oldest first, and
    `file_issue` files one with its metadata."""
    capabilities = frozenset({"issues", "runs"})

    def __init__(self):
        self.writes = True
        self.filed: list[dict] = []
        self.tagged_keys: list[str] = []

    def tagged(self, mark):
        return list(self.tagged_keys)

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None):
        if not self.writes:
            raise WritesOff("multica", "board")
        key = f"WX-{40 + len(self.filed)}"
        self.filed.append({"key": key, "title": title, "description": description, "metadata": dict(metadata or {})})
        self.tagged_keys.append(key)
        return key


def pieces(signin="unread", protection="missing") -> list[Piece]:
    """A setup check as `ready.check` returns it: the stack sees no daemon, so Claude Code's sign-in is unread there."""
    said = {"unread": ("no daemon runs on this machine", ready.READY["signin:by_hand"]),
            "ok": ("signed in for the daemon's user, and Claude answered one short turn", ""),
            "missing": ("Claude refused the daemon's sign-in (Invalid bearer token), so your agents' runs fail",
                        ready.READY["signin:refused"], "refused")}[signin]
    prot = {"missing": ("wexby/api lets a change merge to main without mandately/merge-check",
                        "In wexby/api's settings on GitHub, add a branch protection rule for main that requires "
                        "mandately/merge-check. Only a repository admin can.", "unprotected"),
            "ok": ("main requires mandately/merge-check", "")}[protection]
    return [Piece("multica", "Multica", "ok", "workspace wexby on multica.example, signed in as u9 with the token"),
            Piece("account", "The Mandately account", "ok", "an admin of the workspace"),
            Piece("daemon", "The daemon", "ok", "1 Claude Code runtime online: shop"),
            Piece("signin", "Claude Code's sign-in", signin, *said),
            Piece("push", "Git push access", "ok", "git may push to origin"),
            Piece("rules", "Your rules", "ok", "on main, version 1a2b3c4d"),
            Piece("github", "The GitHub token", "ok", "reads wexby/api with the gh sign-in"),
            Piece("chat", "The team chat", "later", "slack, with the webhook's address in SLACK_WEBHOOK_URL; it pushes "
                                                     "once its `writes` is true"),
            Piece("statuses", "Commit statuses", "ok", "the token may post the merge check"),
            Piece("protection", "Branch protection", protection, *prot)]


@pytest.fixture
def github():
    g = FakeGitHub()
    yield g
    g.close()


@pytest.fixture
def stack(repo, tmp_path, multica, github, monkeypatch):  # noqa: F811
    """The stack's page over rules that name a board with its control issue, GitHub, Grafana alerts and Slack; the token
    of Mandately's own in its tokens file, and the gh sign-in in use (no GITHUB_TOKEN where it runs)."""
    for k in ("GITHUB_TOKEN", "GH_TOKEN", "MANDATELY_GITHUB_APP_ID", "GRAFANA_TOKEN", "GRAFANA_URL",
              "SLACK_WEBHOOK_URL", "SENTRY_AUTH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    tokens = tmp_path / "mandately-env"
    tokens.write_text(f"GITHUB_TOKEN={TOKEN}\n")
    monkeypatch.setenv("MANDATELY_ENV_FILE", str(tokens))
    (repo / ".mandately" / "connections.yml").write_text(
        CONNECTIONS + f"  control: {CONTROL}\ngit:\n  kind: github\n  repos: [wexby/api]\n  api: {github.url}\n"
        "alerts:\n  kind: grafana\n  url: http://grafana.example\nnotify:\n  kind: slack\n")
    sh(repo, "git", "commit", "--quiet", "-am", "GitHub, Grafana and Slack")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    state = tmp_path / "state"
    state.mkdir()
    runs = []

    def check():
        runs.append(time.monotonic())
        time.sleep(0.3)                     # long enough for a second click to arrive while it runs
        return pieces(protection="ok" if github.protected else "missing")

    forge = GitHubForge(repos=["wexby/api"], token=TOKEN, api=github.url, writes=True)    # the watch's connection
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"), ready=check,
                           git=lambda: (forge, "wexby/api", threading.Lock()),
                           board=lambda: (srv.board, True, threading.Lock()))
    srv.ledger, srv.runs, srv.forge, srv.board = state / "ledger.db", runs, forge, FakeBoard()
    srv.conns = state / "ui-rules" / "connections.yml"      # the page's own copy of the rules' connections
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def host_check(srv, at: datetime, signin="ok") -> None:
    """`mand ready` on the daemon's machine, kept on the stack's ledger: it can prove Claude Code's sign-in."""
    led = SQLiteLedger(srv.ledger)
    try:
        ready.record(led, pieces(signin=signin), HOST, at)
    finally:
        led.db.close()


def read(srv, token="tok-ann") -> dict:
    h, _ = sign_in(srv, token)
    status, _, data = call(srv, "GET", "/api/integrations", headers=h)
    assert status == 200, data
    return data


def panel(srv, key: str, token="tok-ann") -> dict:
    """A card's panel, read as its drawer opens (/api/connection?key=, STK-5474): what the watch keeps, what it changes."""
    status, _, data = call(srv, "GET", f"/api/connection?key={key}", headers=sign_in(srv, token)[0])
    assert status == 200, data
    return data


def card(data: dict, key: str) -> dict:
    return next(i for c in data["cats"] for i in c["items"] if i["key"] == key)


def now() -> datetime:
    return datetime.now(timezone.utc)


# --- the setup check, as one ----------------------------------------------------------------------------------------
def test_each_machines_check_is_kept_and_each_piece_shows_its_newest_reading_that_read_it(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    assert setup_check.setup(ready.readings(led)) == {"at": None, "where": None, "pieces": [], "missing": 0,
                                                       "unread": 0, "head": "The setup check has not run yet", "fixes": [],
                                                       "first": None, "says": "The setup check has not run yet."}
    t = now()
    ready.record(led, pieces(signin="ok"), HOST, t - timedelta(minutes=30))
    ready.record(led, pieces(), integrations.STACK, t, by="ann@wexby.test")
    led.set_mark(f"{ready.MARK}broken", "not json")                    # a mark that does not read is left out
    found = ready.readings(led)
    assert [(r["where"], r["by"]) for r in found] == [("stack", "ann@wexby.test"), (HOST, None)]
    s = setup_check.setup(found)
    by = {p["key"]: p for p in s["pieces"]}
    assert (by["signin"]["state"], by["signin"]["where"]) == ("ok", HOST)      # the stack could not read it
    assert (by["protection"]["state"], by["protection"]["where"]) == ("missing", "stack")
    assert [p["key"] for p in s["pieces"]] == [p.key for p in pieces()]
    assert (s["at"], s["where"], s["missing"]) == (t.isoformat(), "stack", 1)
    assert s["head"] == "The setup check: 1 thing to fix" and setup_check.count(s) == "1 to fix"
    assert s["fixes"] == [{"key": "protection", "label": "Branch protection", "detail": pieces()[-1].detail,
                           "fix": pieces()[-1].fix, "command": ""}] and s["first"] == s["fixes"][0]
    assert s["says"] == "First missing: branch protection."                        # as mand ready ends
    assert by["protection"]["rule"] == {"file": "cli/ready.py", "key": "protection"}   # each piece names its rule
    ready.record(led, pieces(protection="ok"), integrations.STACK, t + timedelta(minutes=1))   # replaces its last
    s = setup_check.setup(ready.readings(led))
    assert (s["head"], setup_check.count(s)) == ("The setup check: nothing is missing", "nothing missing")
    assert (s["says"], s["first"]) == ("Nothing is missing.", None)
    # a piece the check could not read, where it could have, is said; a daemon's piece where none runs is not
    # (on a ledger of its own: a piece another machine read stays read)
    alone = SQLiteLedger(tmp_path / "alone.db")
    ready.record(alone, [Piece("signin", "Claude Code's sign-in", "unread", "no daemon runs on this machine", "",
                               "no_daemon")], "laptop", t)
    assert setup_check.setup(ready.readings(alone))["says"] == "Nothing is missing."
    ready.record(alone, [Piece("multica", "Multica", "unread", "the board did not answer")], "host", t)
    assert setup_check.setup(ready.readings(alone))["says"] == "The setup check could not read Multica."


def test_the_hourly_sign_in_is_a_part_its_piece_shows_and_the_banner_keeps_the_whole_checks_time(tmp_path):
    """STK-3115: `mand ready --signin` keeps the sign-in alone, beside the machine's last whole check: Claude Code's
    card shows the newer reading, and the banner still says when the whole check last ran."""
    led = SQLiteLedger(tmp_path / "ledger.db")
    t = now()
    ready.record(led, pieces(signin="ok"), HOST, t - timedelta(hours=3))
    ready.record(led, [p for p in pieces(signin="missing") if p.key == "signin"], HOST, t, part="signin")
    found = ready.readings(led)
    assert [(r["where"], r.get("part")) for r in found] == [(HOST, "signin"), (HOST, None)]   # beside, not over it
    s = setup_check.setup(found)
    by = {p["key"]: p for p in s["pieces"]}
    assert (by["signin"]["state"], by["signin"]["at"]) == ("missing", t.isoformat())
    assert by["github"]["at"] == (t - timedelta(hours=3)).isoformat()              # the rest from the whole check
    assert s["at"] == (t - timedelta(hours=3)).isoformat()


def test_a_check_where_no_daemon_runs_never_hides_the_daemons_try_at_the_sign_in(tmp_path):
    """STK-3115: Check again on the stack, after the daemon's machine tried the sign-in and got no answer: the card
    shows the daemon's try, not the stack's reading, which could not try it (core.rerun `no_daemon`)."""
    led = SQLiteLedger(tmp_path / "ledger.db")
    t = now()
    stack = pieces()
    assert {p.key: p.reason for p in stack}["signin"] == ""                  # the fixture's, kept before reasons
    no_answer = Piece("signin", "Claude Code's sign-in", "unread", "Claude Code gave no answer to one short turn in "
                      "the daemon's environment (timed out)", ready.READY["signin:by_hand"])
    ready.record(led, [no_answer], HOST, t - timedelta(minutes=5), part="signin")
    ready.record(led, stack, integrations.STACK, t, by="ann@wexby.test")
    by = {p["key"]: p for p in setup_check.setup(ready.readings(led))["pieces"]}
    assert (by["signin"]["where"], by["signin"]["detail"]) == (HOST, no_answer.detail)
    ready.record(led, [ready._signin(None, {}, None)], integrations.STACK, t + timedelta(minutes=1))   # with a reason
    by = {p["key"]: p for p in setup_check.setup(ready.readings(led))["pieces"]}
    assert by["signin"]["where"] == HOST
    ready.record(led, [no_answer], HOST, t + timedelta(minutes=2), part="signin")
    ready.record(led, [Piece(**{**no_answer.__dict__, "detail": "the daemon's environment could not be read"})], "box",
                 t + timedelta(minutes=3))
    by = {p["key"]: p for p in setup_check.setup(ready.readings(led))["pieces"]}
    assert by["signin"]["where"] == "box"                                     # among the tries, the newest


@pytest.mark.parametrize("jobs,said", [
    ("default", "Next check in 40 min, and before every run that follows a failure."),
    ("6 hours", "Next check in 2 hours, and before every run that follows a failure."),
    ("no rerun", "Next check in 40 min. A run that follows a failure waits for it."),
    ("no signin", "Checked before every run that follows a failure. Your schedule has no job that runs mand ready "
                  "--signin, so it is not checked on a clock."),
    ("mistake", "The schedule has a mistake, so the next check is not known: mand schedule names it."),
])
def test_the_next_check_follows_the_schedule(jobs, said):
    from mandately.core import policy, schedule
    default = schedule.load(policy.DEFAULT_PACK)
    picked = {"default": default, "mistake": None,
              "6 hours": [j if j.name != "signin" else schedule.Job("signin", "6 hours", run=j.run) for j in default],
              "no rerun": [j for j in default if j.name != "rerun"],
              "no signin": [j for j in default if j.name != "signin"]}[jobs]
    at = datetime(2026, 11, 10, 10, 20, tzinfo=timezone.utc)                       # 6 hours: due at 12:00 UTC
    assert integrations.next_check(picked, at, timezone.utc) == said


def test_mand_ready_keeps_its_check_on_the_ledger_only_where_there_is_one_and_says_which(tmp_path, monkeypatch):
    """A daemon's machine whose check never reaches the stack's ledger leaves Claude Code's card unproven for good: the
    line says whether it was kept for the stack's page, and if not, why, never with a secret."""
    from mandately.cli import local
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    monkeypatch.setattr("socket.gethostname", lambda: HOST)
    bare = tmp_path / "bare"
    bare.mkdir()
    assert ready._keep(bare, pieces()) == {
        "kept": False, "reason": "no_ledger", "where": HOST, "line": "Not kept for your stack's page: this machine has "
        "no ledger. To keep it, set MANDATELY_LEDGER_URL to your stack's ledger, then run mand ready again."}
    assert list(bare.iterdir()) == []                                # no ledger made for it
    state = tmp_path / "state"
    state.mkdir()
    SQLiteLedger(state / "ledger.db").db.close()
    kept = ready._keep(state, pieces())                              # the SQLite file: kept, but not where the stack reads
    assert (kept["kept"], kept["reason"]) == (False, "local") and "MANDATELY_LEDGER_URL" in kept["line"]
    led = SQLiteLedger(state / "ledger.db")
    try:
        (r,) = ready.readings(led)
    finally:
        led.db.close()
    assert r["where"] == HOST and [p["key"] for p in r["pieces"]] == [p.key for p in pieces()]
    url = "postgresql://mandately:s3cret0pass@ledger:5432/mandately"
    monkeypatch.setenv("MANDATELY_LEDGER_URL", url)                  # the stack's ledger (stood in for by the file)
    monkeypatch.setattr(local, "has_ledger", lambda st: True)
    monkeypatch.setattr(local, "open_ledger", lambda st: SQLiteLedger(state / "ledger.db"))
    assert ready._keep(state, pieces()) == {"kept": True, "reason": "shared", "where": HOST,
                                            "line": f"Kept for your stack's page, as {HOST}'s check."}

    def refuse(st):
        raise ConnectionError(f"could not connect to {url}: Connection refused")
    monkeypatch.setattr(local, "open_ledger", refuse)
    kept = ready._keep(state, pieces())
    assert (kept["kept"], kept["reason"]) == (False, "ledger_error")
    assert kept["line"].startswith("Not kept for your stack's page: the ledger did not open (could not connect to ")
    assert "Connection refused" in kept["line"] and "s3cret0pass" not in kept["line"]


def test_the_cards_branch_on_the_reason_ready_check_gives_not_on_its_words(team, tmp_path):  # noqa: F811
    """Merge check's Not required and Claude Code's Refused come from `ready.check`'s own pieces, through the record,
    by their reason: the same pieces with their words changed say the same."""
    rules(team, git_writes=True)
    unprotected = {"git": {"/repos/wexby/api/rules/branches/main": []},
                   "git_errors": {"/repos/wexby/api/branches/main/protection/required_status_checks": (404, "Branch "
                                                                                                         "not protected")}}
    refused = ready.check(team, tmp_path / "state", ready_env(
        tmp_path, daemon_env={"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-" + "t" * 40},
        turn=lambda environ: (False, "API Error: 401 Invalid bearer token"), **unprotected))
    signed_out = ready.check(team, tmp_path / "state", ready_env(tmp_path, claude=lambda environ: {"loggedIn": False}))
    conns = {"git": {"kind": "github", "repos": ["wexby/api"]}}

    def said(got: list[Piece], reword: bool = False) -> dict[str, tuple[str, str]]:
        led = SQLiteLedger(tmp_path / f"ledger-{len(list(tmp_path.glob('ledger-*')))}.db")
        try:
            ready.record(led, got, HOST, now())
            found = ready.readings(led)
        finally:
            led.db.close()
        if reword:
            for p in found[0]["pieces"]:
                p["detail"] = "reworded"
        cats = integrations.cards(conns, setup_check.setup(found), environ={}, links={}, control_issue=None,
                                  ledger=None, now=now())
        return {i["key"]: (i["status"], i["sub"]) for c in cats for i in c["items"] if i["key"] in ("merge_check", "claude")}

    by = {p.key: p for p in refused}
    assert (by["signin"].reason, by["protection"].reason) == ("refused", "unprotected")
    assert said(refused) == said(refused, reword=True) == {"merge_check": ("To fix", "main merges without it"),
                                                           "claude": ("To fix", "Claude refused the sign-in")}
    assert {p.key: p for p in signed_out}["signin"].reason == ""
    assert said(signed_out, reword=True)["claude"] == ("To fix", "")


# --- what /api/integrations reads -------------------------------------------------------------------------------------
def test_each_card_says_its_status_from_the_check_or_from_the_rules(stack):
    data = read(stack)
    assert [c["name"] for c in data["cats"]] == ["Board", "Code", "Agents' model", "Scheduler", "Alerts", "Spend",
                                                 "Team chat", "Cloud for test boxes"]
    assert (data["setup"]["at"], data["count"], data["control"], data["source"]) == (None, None, CONTROL, "gh")
    assert {k: card(data, k)["status"] for k in ("multica", "github", "merge_check", "claude")} == dict.fromkeys(
        ("multica", "github", "merge_check", "claude"), "Not checked yet")
    assert card(data, "claude")["sub"] == "mand ready on the daemon's machine proves it"
    led = SQLiteLedger(stack.ledger)                    # the stack's own check reads the sign-in as unread
    try:
        ready.record(led, pieces(), integrations.STACK, now() - timedelta(minutes=10))
    finally:
        led.db.close()
    claude = card(read(stack), "claude")
    assert (claude["status"], claude["sub"]) == ("Not checked yet", "mand ready on the daemon's machine proves it")
    host_check(stack, now() - timedelta(minutes=5))
    data = read(stack)
    said = {k: (card(data, k)["status"], card(data, k)["tone"], card(data, k)["sub"]) for k in (
        "multica", "control", "github", "merge_check", "github_app", "claude", "hatchet", "grafana", "sentry", "slack",
        "openrouter", "aws")}
    assert said == {
        "multica": ("Connected", "ok", "workspace wexby"),
        "control": (f"On {CONTROL}", "ok", f"{CONTROL}, named in connections.yml"),
        "github": ("Connected", "ok", "1 repository, on your gh sign-in"),
        "merge_check": ("To fix", "bad", "main merges without it"),
        "github_app": ("Not used by your rules", "", "Mandately posts with the GitHub token"),
        "claude": ("Proven", "ok", ""),
        "hatchet": ("Not checked yet", "warn", said["hatchet"][2]),        # no job of the schedule has run: no beat
        "grafana": ("Not checked yet", "warn", "0 incidents this week"),    # the watch has not passed yet
        "sentry": ("Not used by your rules", "", ""),
        "slack": ("Once your rules are on", "warn", "the webhook's address in SLACK_WEBHOOK_URL"),
        "openrouter": ("Not used by your rules", "", ""),
        "aws": ("Not used by your rules", "", "")}
    assert said["hatchet"][2].endswith("jobs · the clock")
    assert "edits" not in data and "facts" not in data and card(data, "grafana")["at"] == ["alerts"]   # the list alone
    opened = panel(stack, "grafana")
    assert opened["item"] == {k: v for k, v in card(data, "grafana").items() if k != "at"}
    grafana = opened["edits"]["settings"]['["connections.yml","alerts","url"]']     # a setting of the one source (STK-4072)
    assert all(json.loads(k)[1] == "alerts" for k in opened["edits"]["settings"])   # its own keys alone
    assert (grafana["value"], grafana["line"]) == ("http://grafana.example", "team · connections.yml · alerts.url · this "
                                                                             "one counts")
    assert card(data, "grafana")["secrets"] == [{"name": "GRAFANA_TOKEN", "found": False, "held": []}]
    assert card(data, "grafana")["rules"] == [{"file": "connections.yml", "key": "alerts"},
                                              {"file": "core/passes.py", "key": "unconnected"},
                                              {"file": "core/incidents.py", "key": "run"}]
    assert card(data, "merge_check")["rules"] == [{"file": "connections.yml", "key": "git.check_context"},
                                                  {"file": "cli/ready.py", "key": "protection"},
                                                  {"file": "cli/ready.py", "key": "statuses"},
                                                  {"file": "adapters/github.py", "key": "required_sources"}]
    # who may post it (2.101): the token posts it, and main merges without it, as the protection piece read it
    assert card(data, "merge_check")["poster"] == {"context": "mandately/merge-check", "posts": "token",
                                                   "required": "none"}
    assert card(data, "merge_check")["error"]["why"] == pieces()[-1].detail and data["first"] == "merge_check"
    host_check(stack, now(), signin="missing")
    claude = read(stack)["cats"][2]["items"][0]
    assert (claude["status"], claude["sub"]) == ("To fix", "Claude refused the sign-in")


def test_a_beat_moves_no_screen_yet_the_scheduler_card_reads_it_on_top_of_the_stored_read(stack):
    """STK-5468: the scheduler's beat is a beat (core.reads BEATS), so it adds nothing to the feed and the stored read
    stays; `said_on` reads it on top, so the Hatchet card says the newest beat at the same feed position."""
    from mandately.core import notify, reads
    assert panel(stack, "hatchet")["facts"]["beat"] is None
    led = SQLiteLedger(stack.ledger)
    try:
        mark = reads.position(led)
        beat = {"beat": (now() - timedelta(minutes=2)).isoformat()}
        led.set_mark(notify.BEAT, json.dumps(beat))
        assert reads.position(led) == mark
    finally:
        led.db.close()
    assert panel(stack, "hatchet")["facts"]["beat"] == beat and card(read(stack), "hatchet")["status"] == "Online"


def test_no_secret_value_reaches_the_page(stack, monkeypatch):
    monkeypatch.setenv("GRAFANA_TOKEN", "glsa_another0secret0value")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/T0/B0/secretpath")
    data = read(stack)
    text = json.dumps(data)
    for value in (TOKEN, "glsa_another0secret0value", "secretpath"):
        assert value not in text
    assert card(data, "grafana")["secrets"] == [{"name": "GRAFANA_TOKEN", "found": True, "held": []}]
    h, _ = sign_in(stack, "tok-ann")
    _, _, said = call(stack, "POST", "/api/integrations/token", {}, headers=h)
    assert TOKEN not in json.dumps(said)


def test_run_the_check_keeps_it_as_the_stacks_with_who_ran_it_and_runs_once_at_a_time(stack):
    h, _ = sign_in(stack, "tok-ann")
    answers = []
    both = [threading.Thread(target=lambda: answers.append(call(stack, "POST", "/api/ready", {}, headers=h)))
            for _ in range(2)]
    for t in both:
        t.start()
        time.sleep(0.05)
    for t in both:
        t.join()
    assert [a[0] for a in answers] == [200, 200] and len(stack.runs) == 1     # the second was answered by the first
    data = answers[-1][2]
    assert (data["setup"]["where"], data["setup"]["missing"], data["count"]) == ("stack", 1, "1 to fix")
    led = SQLiteLedger(stack.ledger)
    try:
        assert [(r["where"], r["by"]) for r in ready.readings(led)] == [("stack", "ann@wexby.test")]
    finally:
        led.db.close()
    assert call(stack, "POST", "/api/ready", {}, headers=h)[0] == 200 and len(stack.runs) == 2   # a later click runs


def test_a_person_without_a_right_cannot_run_the_check_and_the_laptop_says_where_it_is(stack, repo):  # noqa: F811
    assert call(stack, "GET", "/api/integrations")[0] == 401                       # signed out
    h, _ = sign_in(stack, "tok-cara")
    status, _, said = call(stack, "POST", "/api/ready", {}, headers=h)
    assert status == 403 and said["error"].startswith("You hold no right in people.yml")
    assert read(stack, "tok-cara")["can_run"] is False and stack.runs == []
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        status, _, data = call(laptop, "GET", "/api/integrations", headers={"X-Mand-Token": "t0ken"})
        assert (status, data["error"]) == (404, "Integrations reads your setup check, on your stack's page, where you "
                                                "sign in with Multica. Here, mand admin shows your rules only.")
    finally:
        laptop.shutdown()
        laptop.server_close()


# --- Test: a connection, and a token of Mandately's own --------------------------------------------------------------
def test_a_connection_is_built_as_the_watch_builds_it(stack, monkeypatch):
    h, _ = sign_in(stack, "tok-ann")
    test = lambda key: call(stack, "POST", "/api/integrations/test", {"key": key}, headers=h)  # noqa: E731
    status, _, said = test("grafana")
    assert status == 200 and said["state"] == "missing" and "GRAFANA_TOKEN" in said["text"]
    monkeypatch.setenv("GRAFANA_URL", "http://grafana.example")
    monkeypatch.setenv("GRAFANA_TOKEN", "glsa_x")
    assert test("grafana")[2] == {"key": "grafana", "state": "ok", "text": "Its settings load, and Mandately finds "
                                  "what Grafana needs where it runs. The watch reads it on its next pass."}
    assert test("sentry")[2]["text"] == ("Your rules name no Sentry yet. Name it in connections.yml by pull request, "
                                         "then test it.")
    status, _, said = test("multica")
    assert (status, said["error"]) == (400, "That connection has no Test here: the setup check proves it.")


# Each section with the core's own keys set (core.incidents, core.boxes and core.notify SETTINGS), as the watch reads
# it: Test builds through the watch's constructors, so the core's keys never reach the adapter as unknown settings.
WITH_CORE_KEYS = {
    "grafana": {"alerts": {"kind": "grafana", "project": "ops", "resolve_after": 3,
                           "triage": "skills/triage/SKILL.md", "metadata": {"service": "service"}}},
    "aws": {"cloud": {"kind": "aws", "region": "eu-west-1", "max_boxes": 2, "idle_hours": 4, "max_hours": 8,
                      "compose": "docker-compose.yml", "web": "web:3000", "env_file": ".env",
                      "cost": "acme-test-boxes"}},
    "openrouter": {"spend": [{"kind": "anthropic"}, {"kind": "openrouter", "budgets": {"default": "$50"}}]},
    "slack": {"notify": {"kind": "slack", "link": "https://multica.example/wexby/issues/{ref}",
                         "quiet": {"from": "22:00", "until": "07:00"}}},
    "github": {"git": {"kind": "github", "repos": ["wexby/api"], "check_context": "mandately/merge-check"}},
}


@pytest.mark.parametrize("key", list(WITH_CORE_KEYS))
def test_a_section_with_the_cores_keys_set_tests_ok(key, tmp_path, monkeypatch):
    box = tmp_path / "box"
    box.write_text("private")
    box.with_name("box.pub").write_text("ssh-ed25519 AAAA test")
    for k, v in {"GRAFANA_URL": "http://grafana.example", "GRAFANA_TOKEN": "glsa_x", "AWS_ACCESS_KEY_ID": "AKIDEX",
                 "AWS_SECRET_ACCESS_KEY": "x", "MANDATELY_BOX_KEY": str(box), "OPENROUTER_PROVISIONING_KEY": "sk-or-x",
                 "SLACK_WEBHOOK_URL": "https://hooks.slack.com/services/T0/B0/x", "GITHUB_TOKEN": "ghp_x"}.items():
        monkeypatch.setenv(k, v)
    assert integrations.test(WITH_CORE_KEYS[key], key)["state"] == "ok"
    seen = []                                   # the build hook gets the adapter's keys only, as from the watch
    integrations.test(WITH_CORE_KEYS[key], key, build=lambda where, cfg, *_: seen.append((where, cfg)) or FakeSource())
    section, cfg = seen[0]
    assert section == ("spend[1]" if key == "openrouter" else next(iter(WITH_CORE_KEYS[key])))
    assert not set(cfg) & {"project", "triage", "resolve_after", "metadata", "max_boxes", "idle_hours", "max_hours",
                           "compose", "web", "env_file", "cost", "link", "quiet", "rules"}


class FakeSource:
    """What a build hook returns: a source that reads bills and pushes notices."""

    def usage(self, *_):
        return []

    def push(self, *_):
        return None


def test_a_real_unknown_key_is_still_named():
    conns = {"alerts": {"kind": "grafana", "url": "http://grafana.example", "resolve_after": 3, "colour": "red"}}
    said = integrations.test(conns, "grafana")
    assert said["state"] == "missing" and "`alerts.colour` is not a setting of the grafana connection" in said["text"]
    assert "resolve_after" not in said["text"]
    cloud = integrations.test({"cloud": {"kind": "aws", "max_boxes": 2, "size": "big"}}, "aws")
    assert cloud["state"] == "missing" and "`cloud.size` is not a setting of the aws connection" in cloud["text"]


def test_the_token_of_its_own_is_tested_per_permission(stack, github, monkeypatch):
    conns = {"git": {"kind": "github", "repos": ["wexby/api"], "api": github.url}}
    out = integrations.own_token(conns, {})
    assert (out["found"], out["login"]) == (True, "wexby-bot")
    assert [(r["key"], r["state"]) for r in out["rows"]] == [
        ("metadata", "ok"), ("pull_requests", "ok"), ("contents", "ok"), ("issues", "ok"), ("deployments", "missing")]
    assert out["rows"][4]["text"] == "the token may not read it in wexby/api (HTTP 403)"
    assert out["rows"][1]["text"] == "read works"
    assert out["text"] == "1 of 5 permissions is short or unread."
    on = integrations.own_token({"git": {**conns["git"], "writes": True}}, {})      # what the rules turn on, read
    assert {r["key"]: r["needs"] for r in on["rows"]} == {
        "metadata": "Read-only", "pull_requests": "Read and write", "contents": "Read and write", "issues": "Read-only",
        "deployments": "Read-only", "statuses": "Read and write"}
    assert {r["key"]: r["text"] for r in on["rows"]}["statuses"] == "read works; write is proven by the first merge check"
    assert out["waiting"] and not integrations.clean(out)
    waits = integrations.own_token(conns, {"GITHUB_TOKEN": "ghp_signin"})   # the token that waits, not the one in use
    assert waits["waiting"] and waits["login"] == "wexby-bot"
    refused = integrations.own_token(conns, {"GITHUB_TOKEN": TOKEN, integrations.OWN_SECRET: "ghp_wrong"})
    assert refused["waiting"] and {r["state"] for r in refused["rows"]} == {"missing"}     # the stack's copy wins
    assert refused["rows"][0]["text"] == "GitHub refused the token (HTTP 401)"
    used = integrations.own_token(conns, {"GITHUB_TOKEN": TOKEN})                # its own in use: none waits
    assert not used["waiting"] and used["login"] == "wexby-bot"
    github.deployments = True
    assert integrations.clean(integrations.own_token(conns, {}))
    monkeypatch.setenv("MANDATELY_ENV_FILE", str(stack.ledger.parent / "none"))
    none = integrations.own_token(conns, {})
    assert (none["found"], none["waiting"], none["rows"]) == (False, False, [])
    assert none["text"] == ("No GITHUB_TOKEN where Mandately runs. Put the token in ~/.config/mandately/env on your "
                            "server and run mand up there, then test it.")


def test_the_page_lists_the_permissions_the_git_connection_declares_for_a_token(stack, github):
    """STK-5447: one list. The page showed a list of its own, with no Deployments and no Issues, while the watch's
    passes failed on Deployments; now it is github.NEEDS for a token, for the parts the rules turn on."""
    from mandately.adapters import needs
    sign_in(stack, "tok-ann")
    git = {"kind": "github", "repos": ["wexby/api"], "api": github.url}
    assert read(stack)["permissions"] == [{k: r[k] for k in ("key", "name", "needs")}
                                          for r in needs.rows("github", git, "token")]
    assert [p["name"] for p in read(stack)["permissions"]] == ["Metadata", "Pull requests", "Contents", "Issues",
                                                               "Deployments"]
    releases = integrations._permissions({"git": {**git, "deploys": "releases"}})
    assert "deployments" not in [p["key"] for p in releases]


def test_the_docs_table_names_each_permission_the_page_can_list():
    """The install guide's table and the page name the same permissions: each a token may need, for any rules."""
    from pathlib import Path
    from mandately.adapters import needs
    text = (Path(__file__).resolve().parents[1] / "docs" / "getting-started" / "on-a-multica-you-run.md").read_text()
    table = text[text.index("| what Mandately does | permissions |"):]
    table = table[:table.index("\n\n")]
    named = {needs.LABELS[n.name] for n in needs.of("github") if isinstance(n, needs.Permission) and n.name
             and n.by != "app"}
    assert named == {"Metadata", "Contents", "Issues", "Pull requests", "Deployments", "Actions", "Commit statuses",
                     "Administration"}
    assert [x for x in sorted(named) if x not in table] == []


def test_a_token_that_waits_means_the_stack_is_not_on_its_own_token_yet(tmp_path):
    nothing = tmp_path / "none"
    src = integrations.github_source
    assert src({"GITHUB_TOKEN": "ghp_signin", integrations.OWN_SECRET: TOKEN}, nothing) == integrations.GH_SIGNIN
    assert src({"GITHUB_TOKEN": TOKEN, integrations.OWN_SECRET: TOKEN}, nothing) == integrations.OWN
    assert src({"GITHUB_TOKEN": TOKEN}, nothing) == integrations.OWN
    assert src({}, nothing) == integrations.GH_SIGNIN
    assert src({"MANDATELY_GITHUB_APP_ID": "7", integrations.OWN_SECRET: TOKEN}, nothing) == integrations.APP
    assert integrations.waiting({"GITHUB_TOKEN": TOKEN, integrations.OWN_SECRET: TOKEN}, nothing) == ""


def test_the_stack_on_the_gh_sign_ins_token_reads_as_the_sign_in_not_a_token_of_its_own(tmp_path):
    """mand start gives the stack the gh sign-in's token, and the tokens file has no GITHUB_TOKEN (STK-3079): mand up's
    mark says where it came from, so the GitHub card says "On your gh sign-in"."""
    nothing = tmp_path / "none"
    src = integrations.github_source
    assert src({"GITHUB_TOKEN": "gho_signin", integrations.SIGNIN_SOURCE: "gh"}, nothing) == integrations.GH_SIGNIN
    assert src({"GITHUB_TOKEN": "gho_signin", integrations.SIGNIN_SOURCE: ""}, nothing) == integrations.OWN
    assert integrations.SIGNIN_SOURCE == __import__("mandately.cli.up", fromlist=["SOURCE"]).SOURCE


def test_use_its_own_token_is_an_owners_once_it_tests_clean_and_kept_on_the_ledger_as_them(stack, github):
    bo, _ = sign_in(stack, "tok-bo")
    status, _, data = call(stack, "POST", "/api/integrations/own", {}, headers=bo)
    assert (status, data["error"]) == (403, "Only an owner in people.yml moves Mandately to a token of its own.")
    assert read(stack, "tok-bo")["own"] == {"waiting": True, "chosen": None, "may": False, "why": data["error"],
                                            "finish": "mand up"}
    ann, _ = sign_in(stack, "tok-ann")
    status, _, data = call(stack, "POST", "/api/integrations/own", {}, headers=ann)        # Deployments is short
    assert status == 409 and data["error"] == ("The token did not test clean: 1 of 5 permissions is short or "
                                               "unread. Nothing was recorded.")
    led = SQLiteLedger(stack.ledger)
    assert token_choice.chosen(led) is None
    github.deployments = True
    status, _, data = call(stack, "POST", "/api/integrations/own", {}, headers=ann)
    assert status == 200, data
    c = data["own"]["chosen"]
    assert (c["state"], c["by"], c["name"], c["login"], c["done"]) == ("chosen", "ann@wexby.test", "Ann Smith",
                                                                      "wexby-bot", None)
    assert data["own"]["waiting"] and data["source"] == integrations.GH_SIGNIN
    assert token_choice.chosen(led) == c
    assert TOKEN not in json.dumps(led.marks(""))                          # the token is never on the ledger
    led.db.close()


def test_require_it_on_main_is_an_owners_and_adds_one_rule_when_the_rules_are_on(stack, github):
    bo, _ = sign_in(stack, "tok-bo")
    status, _, data = call(stack, "POST", "/api/integrations/protect", {}, headers=bo)
    assert (status, data["error"]) == (403, "Only an owner in people.yml makes main require the merge check.")
    assert read(stack, "tok-bo")["protect"] == {"may": False, "why": data["error"]} and github.posts == []
    ann, _ = sign_in(stack, "tok-ann")
    assert read(stack)["protect"] == {"may": True, "why": ""}
    stack.forge.writes = False                      # the watch week: the check is not posted, so it cannot be required
    status, _, data = call(stack, "POST", "/api/integrations/protect", {}, headers=ann)
    assert status == 409 and data["error"].startswith("Your rules are not on yet, so the merge check is not posted and "
                                                      "requiring it would block every merge.")
    assert data["error"].endswith("Nothing was changed.") and github.posts == []
    stack.forge.writes = True
    github.deny = True                              # a token that is no admin: what to do by hand
    status, _, data = call(stack, "POST", "/api/integrations/protect", {}, headers=ann)
    assert status == 409 and "the token may not administer wexby/api. In wexby/api's settings on GitHub" in data["error"]
    assert github.posts == []
    github.deny = False
    status, _, data = call(stack, "POST", "/api/integrations/protect", {}, headers=ann)
    assert status == 200, data
    (path, body), = github.posts
    assert path == "/repos/wexby/api/rulesets" and body["rules"][0]["parameters"]["required_status_checks"] == [
        {"context": "mandately/merge-check"}]
    status, _, data = call(stack, "POST", "/api/integrations/protect", {}, headers=ann)    # required now: nothing more
    assert status == 200 and len(github.posts) == 1


def without_control(stack) -> None:
    """The rules name no control issue: the line is gone from the page's own copy of connections.yml."""
    stack.conns.write_text("".join(line for line in stack.conns.read_text().splitlines(True)
                                   if not line.strip().startswith("control:")))


def test_make_the_control_issue_is_for_an_owner_or_a_releaser_and_files_one_tagged_issue_once(stack):
    without_control(stack)
    data = read(stack)
    assert data["control"] is None and card(data, "control")["status"] == "To fix"
    cara, _ = sign_in(stack, "tok-cara")
    status, _, data = call(stack, "POST", "/api/control/make", {}, headers=cara)
    assert (status, data["error"]) == (403, admin.MAY_MAKE_CONTROL) and stack.board.filed == []
    bo, _ = sign_in(stack, "tok-bo")
    stack.board.writes = False                      # the watch week: nothing is posted to the board
    status, _, data = call(stack, "POST", "/api/control/make", {}, headers=bo)
    assert status == 409 and data["error"].startswith("Your rules are not on yet, so Mandately posts nothing to your "
                                                      "board.") and data["error"].endswith("Nothing was made.")
    assert stack.board.filed == []
    stack.board.writes = True
    status, _, data = call(stack, "POST", "/api/control/make", {}, headers=bo)
    assert status == 200 and data == {"control": "WX-40", "did": "made", "others": []}
    (filed,) = stack.board.filed
    assert (filed["title"], filed["metadata"]) == ("Mandately control", {"mandately": "control"})
    assert "hold and release" in filed["description"] and "capacity <role> <n>" in filed["description"]
    now = read(stack)
    assert now["control"] == "WX-40" and now["control_how"] == "tag"
    assert card(now, "control")["sub"] == "WX-40, found by its tag" and card(now, "control")["status"] == "On WX-40"
    assert card(now, "control")["rules"] == [{"file": "core/control.py", "key": "at_issue"}]
    status, _, data = call(stack, "POST", "/api/control/make", {}, headers=bo)           # a second press files nothing
    assert status == 200 and data["did"] == "named" and len(stack.board.filed) == 1


def test_with_no_token_waiting_nothing_is_chosen(stack, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)                               # its own token is in use already
    ann, _ = sign_in(stack, "tok-ann")
    status, _, data = call(stack, "POST", "/api/integrations/own", {}, headers=ann)
    assert status == 409 and data["error"].startswith("No token of Mandately's own waits on your stack. Put it in "
                                                      "~/.config/mandately/env")
    assert read(stack)["source"] == integrations.OWN


# --- the page in a browser: every control fired -------------------------------------------------------------------------
def nb(page, key: str, label: str | None = None) -> None:
    """A switched-off control: its button off (when it has one), and the issue that builds it named beside it."""
    box = page.locator(f"[data-panel] [data-not-built={key}]").first if label else None
    says = page.locator("[data-panel] .nb", has_text=admin.NOT_BUILT[key]["what"]).first
    issue = admin.NOT_BUILT[key]["issue"]
    assert issue in says.inner_text(), key
    assert says.locator(f"a[data-issue={issue}]").get_attribute("href") == f"https://multica.example/wexby/issues/{issue}"
    if box is not None:
        assert box.locator("button").inner_text() == label and box.locator("button").is_disabled()


def pick(page, key: str, name: str):
    """A card's connection in its drawer (the click rule): a drawer open over the gallery is closed first."""
    if page.locator("[data-drawer]").count():
        page.keyboard.press("Escape")
        page.locator("[data-drawer]").wait_for(state="detached")
    page.locator(f"[data-card={key}]").click()
    panel = page.locator(f"[data-drawer=connection] [data-panel={key}]")
    panel.wait_for()
    assert page.locator("[data-drawer=connection] h2").inner_text() == name
    return panel


@pytest.mark.parametrize("width", [1280, 390])
def test_integrations_fires_every_control_and_names_the_issue_of_each_switched_off_one(stack, github, browser, width,
                                                                                        monkeypatch):
    host_check(stack, now() - timedelta(minutes=5))
    page = browser.new_page(viewport={"width": width, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    try:
        page.goto(stack.url.rstrip("/") + "/settings/you")                # the app, a screen of the same menu
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        _menu(page)                                                  # a phone's menu, behind Menu
        menu = page.locator(".side [data-view='area:integrations'] .count")
        menu.wait_for()
        assert menu.inner_text() == "1 to fix"                       # the host's check, read when the page opened
        _menu(page)
        page.locator(".side [data-view='area:integrations']").click()
        page.wait_for_selector("[data-main][data-shown='area:integrations'] [data-setup]")
        ig = page.locator("[data-integrations]")
        banner = ig.locator("[data-setup]")
        assert banner.get_attribute("data-setup") == "fix"
        assert banner.locator("[data-setup-head]").inner_text() == "First missing: branch protection."
        assert banner.locator("[data-setup-read]").inner_text() == f"Read 5 min ago, by mand ready on {HOST}."

        banner.get_by_role("button", name="Run the check").click()        # Run the check: on the stack, kept as its own
        banner.locator("[data-setup-read]", has_text="Read just now, on your stack.").wait_for()
        assert len(stack.runs) == 1
        fix = banner.locator("[data-fix=protection]")
        assert "wexby/api lets a change merge to main without mandately/merge-check." in fix.inner_text()
        assert fix.locator(".ig-fix-t").inner_text() == pieces()[-1].fix
        assert fix.locator("[data-fix-says]").inner_text() == ("Branch protection: wexby/api lets a change merge to "
                                                               "main without mandately/merge-check.")
        assert fix.get_by_role("button", name="Copy the fix").count() == 0     # no one command: its words, no Copy
        assert fix.locator("[data-command]").count() == 0
        banner.locator("[data-every] .adv-h").click()                     # every piece, each with when and where
        rows = banner.locator("[data-piece]")
        assert rows.count() == len(pieces())
        assert rows.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)") == [
            f"cli/ready.py {p.key}" for p in pieces()]                       # each piece names its rule
        signin = banner.locator("[data-piece=signin]")
        assert signin.get_attribute("data-state") == "ok" and f"by mand ready on {HOST}" in signin.inner_text()
        banner.locator("[data-every] .adv-h").click()
        assert banner.locator("[data-piece]").count() == 0

        cards = ig.locator("[data-card]")
        assert cards.count() == sum(len(c[1]) for c in integrations.CATEGORIES)
        statuses = {k: ig.locator(f"[data-card={k}] [data-status]").inner_text() for k in (
            "multica", "control", "github", "merge_check", "claude", "hatchet", "grafana", "sentry", "slack")}
        assert statuses == {"multica": "Connected", "control": f"On {CONTROL}", "github": "Connected",
                            "merge_check": "To fix", "claude": "Proven", "hatchet": "Not checked yet",
                            "grafana": "Not checked yet", "sentry": "Not used by your rules",
                            "slack": "Once your rules are on"}
        assert "quiet" in ig.locator("[data-card=sentry]").get_attribute("class").split()   # UI28: quieter

        gh = pick(page, "github", "GitHub")
        assert gh.locator("[data-proof] b").inner_text().startswith("Connected, read ")
        assert gh.locator("[data-rules] [data-rule]").all_inner_texts() == [
            "connections.yml git", *(f"cli/ready.py {k}" for k in integrations.PIECES["github"])]
        gh.locator("[data-own-token] .adv-h").click()                       # a token of its own: folded at rest
        assert gh.locator("[data-permission]").evaluate_all("els => els.map((e) => e.dataset.permission)") == [
            "metadata", "pull_requests", "contents", "issues", "deployments"]      # github.NEEDS for a token
        secret = gh.get_by_label("Secret name")
        assert secret.input_value() == "GITHUB_TOKEN" and secret.get_attribute("readonly") is not None
        use = gh.locator("[data-use-own] button")                          # Use its own token: off until Test is clean
        assert use.inner_text() == "Use its own token" and use.is_disabled()
        assert gh.locator("[data-use-own]").inner_text().endswith(
            "Test the token first: this opens once every permission reads.")
        gh.locator("[data-test-token]").click()
        said = gh.locator("[data-token-said]")
        said.wait_for()
        assert said.inner_text() == "Signed in as wexby-bot. 1 of 5 permissions is short or unread."
        assert gh.locator("[data-permission=deployments] .badge").inner_text() == "missing"
        assert gh.locator("[data-permission=contents] .badge").inner_text() == "ok"
        assert use.is_disabled()
        github.deployments = True                                           # the token gains Deployments: Test again
        gh.locator("[data-test-token]").click()
        gh.locator("[data-token-said]", has_text="The token has every permission Mandately reads with.").wait_for()
        assert gh.locator("[data-use-own=on] button").is_enabled()
        gh.locator("[data-use-own=on] button").click()
        confirm = gh.locator("[data-use-own-confirm]")                      # a confirmation that names what changes
        assert confirm.locator(".q").inner_text() == ("Mandately's posts and reads move to the new token. Your agents' "
                                                      "pushes stay on your sign-in.")
        confirm.get_by_role("button", name="Cancel").click()
        assert gh.locator("[data-use-own-confirm]").count() == 0
        gh.locator("[data-use-own=on] button").click()
        gh.locator("[data-use-own-yes]").click()
        finish = gh.locator("[data-own-said=chosen]")
        finish.wait_for()
        assert finish.inner_text().startswith("Ann Smith chose Use its own token just now, kept on the ledger. To "
                                              "finish, run this on your server")
        assert finish.locator(".ig-fix-t").inner_text() == "mand up"
        finish.get_by_role("button", name="Copy the command").click()
        finish.get_by_role("status").filter(has_text="Copied.").wait_for()
        assert page.evaluate("navigator.clipboard.readText()") == "mand up"
        assert gh.locator("[data-use-own]").count() == 0
        led = SQLiteLedger(stack.ledger)
        assert token_choice.chosen(led)["by"] == "ann@wexby.test"
        led.db.close()

        mc = pick(page, "merge_check", "Merge check")
        assert "lets a change merge to main" in mc.locator("[data-proof]").inner_text()
        mc.get_by_role("button", name="Require it on main").click()     # a confirmation names what changes
        confirm = page.locator("[data-protect-confirm]")
        assert confirm.locator(".q").inner_text() == (
            "Mandately adds one rule to your repository: a change merges to main only when mandately/merge-check "
            "passes. Nothing else in main's protection changes.")
        confirm.get_by_role("button", name="Cancel").click()
        assert page.locator("[data-protect-confirm]").count() == 0 and github.posts == []
        stack.forge.writes = False
        mc.get_by_role("button", name="Require it on main").click()
        page.locator("[data-protect-yes]").click()                      # rules not on: refused in words, nothing changed
        refused = page.locator("[data-protect-said]")
        refused.wait_for()
        assert "would block every merge" in refused.inner_text() and github.posts == []
        stack.forge.writes = True
        mc.get_by_role("button", name="Require it on main").click()
        page.locator("[data-protect-yes]").click()
        page.locator("[data-panel=merge_check] [data-proof]", has_text="Required on main").wait_for()
        assert len(github.posts) == 1 and len(stack.runs) == 2 and page.locator("[data-protect-said]").count() == 0
        assert "Nothing else in main's protection was changed." in page.locator("[data-panel=merge_check]").inner_text()
        assert mc.locator("[data-protect]").count() == 0

        claude = pick(page, "claude", "Claude Code")
        assert claude.locator("[data-proof] b").inner_text().startswith("Proven, read 5 min ago")
        # Check again runs the check. Nothing in the panel changes (the stack cannot read the sign-in), and the button
        # may still be on before its click's run starts (STK-4385), so wait for the stack's answer, sent after the run
        with page.expect_response(lambda r: r.request.method == "POST" and "/api/ready" in r.url) as answer:
            claude.get_by_role("button", name="Check again").click()
        assert answer.value.ok and len(stack.runs) == 3
        page.locator("[data-panel=claude] [data-run-check='Check again']:not([disabled])").wait_for()
        assert claude.locator("[data-next-check]").inner_text().endswith(       # switched on (STK-3115)
            ", and before every run that follows a failure.")
        assert claude.locator(".nb").count() == 0

        control = pick(page, "control", "Control issue")
        assert control.locator("[data-open-control]").get_attribute("href") == \
            f"https://multica.example/wexby/issues/{CONTROL}"
        assert control.locator("[data-make-control]").count() == 0       # named in the file: nothing to make

        hatchet = pick(page, "hatchet", "Hatchet")
        assert hatchet.locator("[data-open-hatchet]").get_attribute("href") == "http://localhost:8888"

        board = pick(page, "multica", "Multica")
        assert board.locator("[data-piece]").count() == 2                 # the account and the daemon
        assert board.locator("[data-secret=MULTICA_TOKEN]").count() == 1

        grafana = pick(page, "grafana", "Grafana")
        url = grafana.locator("[data-setting='connections.yml alerts.url']")     # a setting in place (STK-4072)
        url.locator("[data-setting-layers]").wait_for()
        assert url.locator("input").input_value() == "http://grafana.example"
        assert "team · connections.yml · http://grafana.example · this one counts" in url.locator(
            "[data-setting-layers]").inner_text()
        assert grafana.locator("[data-secret=GRAFANA_TOKEN]").get_attribute("data-found") == "false"
        grafana.locator("[data-test=grafana]").click()
        tested = grafana.locator("[data-tested=grafana]")
        tested.wait_for()
        assert "GRAFANA_TOKEN" in tested.inner_text() and "bad" in tested.get_attribute("class")
        monkeypatch.setenv("GRAFANA_URL", "http://grafana.example")
        monkeypatch.setenv("GRAFANA_TOKEN", "glsa_x")
        grafana.locator("[data-test=grafana]").click()
        grafana.locator("[data-tested=grafana]", has_text="Its settings load").wait_for()
        grafana.locator("[data-core=ig-grafana] .adv-h").click()           # Advanced > Edit rules:
        grafana.get_by_role("button", name="Edit rules").click()          # connections.yml's page in Files
        page.wait_for_selector("[data-main][data-shown='file:connections.yml'] .studio h1")
        _menu(page)
        page.locator(".side [data-view='area:integrations']").click()
        page.wait_for_selector("[data-main][data-shown='area:integrations'] [data-setup]")

        sentry = pick(page, "sentry", "Sentry")                           # not used by your rules: Add a source only
        assert sentry.locator("[data-proof]").inner_text() == (
            "Not used by your rules\nYour rules leave Sentry out: connections.yml has no alerts source for it. Add a "
            "source adds it by pull request.")
        assert sentry.locator("[data-test=sentry]").count() == 0
        sentry.get_by_role("button", name="Add a source").click()         # the setting of its new source (STK-4072)
        new = sentry.locator("[data-ig-new=sentry]")
        new.locator("[data-setting-says]").wait_for()
        assert new.locator("[data-setting-says]").inner_text() == "Sentry is added to your rules."
        assert new.locator(".diff").inner_text().replace("\n", " ").count("kind: sentry") == 1
        new.locator("[data-ig-cancel]").click()
        assert sentry.locator("[data-ig-new]").count() == 0

        pick(page, "github_app", "GitHub App")
        assert page.locator("[data-panel=github_app] [data-secret]").count() == 2

        for key in ("openrouter", "anthropic", "openai", "portkey", "litellm", "azure_openai", "azure_costs",
                    "github_actions", "aws_costs", "hetzner_costs", "postgres_costs", "github_ci", "aws", "hetzner",
                    "azure", "probe", "googlechat", "slack"):
            if page.locator("[data-drawer]").count():                     # the one open closes first
                page.keyboard.press("Escape")
                page.locator("[data-drawer]").wait_for(state="detached")
            page.locator(f"[data-card={key}]").click()
            page.locator(f"[data-drawer=connection] [data-panel={key}]").wait_for()

        if page.locator("[data-drawer]").count():
            page.keyboard.press("Escape")
        _view(page, "area:overview")                                     # Overview reads the same check
        page.locator("[data-overview] [data-headline]").wait_for()
        # the click above fixed the one piece, and Overview shows only exceptions (STK-3713): no setup row
        page.locator("[data-overview] [data-off=setup_check]").wait_for(state="detached")

        assert TOKEN not in page.content()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert page.errors == []
    finally:
        page.close()


def sign_in_page(stack, browser, token):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(stack.url)
    page.fill("#mand-token", token)
    page.click("button[type=submit]")
    page.wait_for_selector("[data-main][data-shown] .studio h1")
    return page


def test_make_the_control_issue_on_integrations_is_off_with_no_right_asks_first_and_then_the_card_names_the_issue(stack, browser):
    without_control(stack)
    page = sign_in_page(stack, browser, "tok-cara")
    try:
        _view(page, "area:integrations")                             # at its address in the app
        control = pick(page, "control", "Control issue")
        assert page.locator("[data-card=control] [data-status]").inner_text() == "To fix"
        assert "No control issue yet" in control.locator("[data-proof]").inner_text()
        # Cara holds no right: the button is off and the screen says why once (STK-3975); the stack's refusal of
        # anyone without `release` is tested on /api/control/make
        assert control.get_by_role("button", name="Make the control issue").is_disabled() and stack.board.filed == []
        assert page.locator("[data-integrations] [data-read-only]").count() == 1
        assert page.errors == []
    finally:
        page.close()
    page = sign_in_page(stack, browser, "tok-ann")
    try:
        _view(page, "area:integrations")                             # at its address in the app
        control = pick(page, "control", "Control issue")
        control.get_by_role("button", name="Make the control issue").click()
        control.locator("[data-make-control-yes]").click()
        control.locator("[data-open-control]").wait_for()
        assert control.locator("[data-proof] b").inner_text() == "Recorded on WX-40"
        assert control.locator("[data-control-how]").inner_text() == "Found by its tag, so connections.yml needs no control:."
        assert page.locator("[data-card=control] [data-status]").inner_text() == "On WX-40"
        assert page.locator("[data-card=control] .ig-card-s").inner_text() == "WX-40, found by its tag"
        assert [f["key"] for f in stack.board.filed] == ["WX-40"] and page.errors == []
    finally:
        page.close()


def test_make_the_control_issue_on_overview_turns_the_controls_on(stack, browser):
    without_control(stack)
    page = sign_in_page(stack, browser, "tok-ann")
    try:
        ov = page.locator("[data-overview]")
        ov.locator("[data-tab=controls]").click()                       # Overview's Controls tab (STK-5114)
        ov.locator("[data-no-control]").wait_for()
        assert "There is no control issue yet, so no control works." in ov.locator("[data-no-control]").inner_text()
        assert ov.locator("[data-control]").count() == 0
        ov.get_by_role("button", name="Make the control issue").click()
        ov.locator("[data-make-control-yes]").click()
        ov.locator("[data-control='work']").wait_for()                    # the controls draw, on the new issue
        assert "WX-40" in ov.locator("#controls").inner_text()
        assert ov.locator("[data-no-control]").count() == 0 and [f["key"] for f in stack.board.filed] == ["WX-40"]
        assert page.errors == []
    finally:
        page.close()


def test_a_person_without_a_right_sees_run_the_check_switched_off(stack, browser):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    try:
        page.goto(stack.url)
        page.fill("#mand-token", "tok-cara")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        _view(page, "area:integrations")                             # at its address in the app
        banner = page.locator("[data-integrations] [data-setup]")
        banner.wait_for()
        assert banner.locator("[data-setup-head]").inner_text() == "The setup check has not run yet."
        run = banner.get_by_role("button", name="Run the check")
        assert run.is_disabled() and page.locator("[data-integrations] [data-read-only]").all_inner_texts() == [
            "You hold no right in people.yml, so this page is read-only for you."]           # said once (STK-3975)
        claude = pick(page, "claude", "Claude Code")                   # no check read it: what proves it
        assert page.locator("[data-card=claude] .ig-card-s").inner_text() == integrations.ON_DAEMON
        assert claude.locator("[data-proof]").inner_text() == (
            "Not checked yet\nRun mand ready on the daemon's machine: it proves the sign-in with one short Claude Code "
            "turn. Your stack cannot see the daemon.")
        assert claude.get_by_role("button", name="Check again").is_disabled()
        github = pick(page, "github", "GitHub")                        # Test and the secret's name: off for her too
        github.locator("[data-own-token] .adv-h").click()
        assert github.locator("[data-test-token]").is_disabled() and github.get_by_label("Secret name").is_disabled()
        assert stack.runs == [] and page.errors == []
    finally:
        page.close()


def test_mand_admin_on_a_laptop_says_where_integrations_is(repo, browser):  # noqa: F811
    srv = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    page = browser.new_page()
    try:
        page.goto(srv.url)
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        _view(page, "area:integrations")                             # at its address in the app
        page.wait_for_selector("[data-main][data-shown='area:integrations'] .studio h1")
        assert page.locator("[data-main] [data-not-read]").inner_text() == (
            "Not read yet: this comes from your stack. In a terminal, mand ready does the same.")
        assert page.locator("[data-integrations]").count() == 0
    finally:
        page.close()
        srv.shutdown()
        srv.server_close()


# --- an alerts source is proven by its own read, never by the board's pass (STK-3733 review 1) --------------------------
class Answers:
    """An alerts source in memory (adapters.base `Alerts`): nothing fires; `fails` makes each read raise, as a source
    that answers 401 on every pass does."""

    def __init__(self, name: str, fails: bool = False):
        self.name, self.fails = name, fails

    def firing(self):
        if self.fails:
            raise RuntimeError(f"{self.name}: {self.name} answered 401")
        from mandately.adapters.base import Reading
        return Reading([], 3)

    def cleared(self, since, until):
        if self.fails:
            raise RuntimeError(f"{self.name}: {self.name} answered 401")
        return []


ALERTS_AND_MORE = {"board": {"kind": "multica", "workspace": "wexby"},
                   "alerts": [{"kind": "grafana", "url": "https://grafana.example"}, {"kind": "sentry", "org": "wexby"}],
                   "notify": {"kind": "googlechat"}, "cloud": {"kind": "hetzner"}}


def test_an_alerts_source_that_fails_every_pass_is_to_fix_while_the_boards_cursor_moves(tmp_path):
    """The watch moves an alerts source's cursor only once it answered (core.incidents `run`): Sentry, read once and then
    failing on every pass while the board's cursor moves on, is To fix with when it was last read, never Connected;
    Grafana, read in each pass, is Connected. Before the watch's first pass neither is proven."""
    from conftest import no_filing
    from mandately.core import incidents, policy, watch
    from test_words import Quiet
    led = SQLiteLedger(tmp_path / "ledger.db")
    pol = no_filing(policy.load(policy.DEFAULT_PACK))
    t = now() - timedelta(hours=3)

    def status(key: str) -> dict:
        f = integrations.facts(led, now())
        cats = integrations.cards(ALERTS_AND_MORE, setup_check.setup([]), environ={}, links={}, control_issue=None,
                                  kept=f)
        return next(i for c in cats for i in c["items"] if i["key"] == key)
    assert (status("grafana")["status"], status("sentry")["status"]) == ("Not checked yet", "Not checked yet")
    sentry = Answers("sentry")
    for h in range(3):                                   # Sentry answers the first pass, then fails each one after
        at = t + timedelta(hours=h)
        watch.run_once(pol, led, Quiet(), start=t - timedelta(minutes=5) if h == 0 else None, now=at,
                       alerts=[(Answers("grafana"), incidents.Settings("grafana")), (sentry, incidents.Settings("sentry"))])
        sentry.fails = True
    assert led.cursor("watch:board") == t + timedelta(hours=2)             # the board's cursor moved on each pass
    assert led.cursor("watch:alerts:sentry") == t                           # Sentry's, only on the pass it answered
    g, s = status("grafana"), status("sentry")
    assert (g["status"], g["error"]) == ("Connected", None)
    assert (s["status"], s["tone"]) == ("To fix", "bad")
    assert s["error"] == {"why": f"the watch has not read Sentry since {integrations._day(t)}", "since": t.isoformat(),
                          "by": "watch", "unread": True, "passed": (t + timedelta(hours=2)).isoformat()}
    assert {"file": "core/incidents.py", "key": "run"} in s["rules"]
    # chat and the cloud: the watch only builds them, so with no setup check they are Not checked yet, however it passed
    assert (status("googlechat")["status"], status("hetzner")["status"]) == ("Not checked yet", "Not checked yet")
    # a source the watch could not connect keeps its mark's words (core.passes `unconnected`)
    from mandately.core import passes
    passes.keep_unconnected(led, {"alerts[1]": "sentry: set SENTRY_AUTH_TOKEN on this machine"}, now())
    assert status("sentry")["error"]["why"] == "sentry: set SENTRY_AUTH_TOKEN on this machine"
    # a chat that did not take a notice stays To fix, with what the chat answered
    led.set_mark("notify:googlechat:k1", json.dumps({"state": "failed", "at": now().isoformat(), "error": "HTTP 403"}))
    assert (status("googlechat")["status"], status("googlechat")["error"]["why"]) == ("To fix", "HTTP 403")
