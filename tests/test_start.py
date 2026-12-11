"""`mand start` (STK-3079, board 28): from a bare server to "Nothing is missing", stopping only for the person.

Multica 0.8.1's API is played by a stand-in (`Multica`) that keeps its accounts, sign-in codes, workspaces,
invitations and tokens as the server does (server/cmd/server/router.go at v0.8.1); docker, gh, git's global settings,
systemctl and the multica command by `Machine`. A real run on a fresh test box is the clean-box rehearsal's (STK-2807).
"""
from __future__ import annotations

import json
import re
import shlex
import stat
import subprocess
import urllib.parse
from pathlib import Path

import pytest

from conftest import FakeForge
from mandately import cli
from mandately.adapters import multica
from mandately.cli import init, local
from mandately.cli import ready as ready_cli
from mandately.cli import start
from mandately.cli import up as up_cli
from mandately.cli.local import CliError

OWNER, BO, ACCOUNT = "olivia@example.com", "bo@example.com", "mandately@example.com"
CLAUDE_TOKEN = "sk-ant-oat01-" + "Ab3_-" * 20 + "AA"
URL = "http://localhost:8080"


def done(argv, code=0, out="", err=""):
    return subprocess.CompletedProcess(argv, code, out, err)


class Multica:
    """Multica 0.8.1's API as `mand start` calls it: a transport (adapters/http.py) over the server's state."""

    def __init__(self, mail: bool = False):
        self.mail = mail                    # a mail service: codes go to the mailbox, never to the log
        self.users: dict[str, dict] = {}
        self.codes: dict[str, str] = {}
        self.log: list[str] = []
        self.sessions: dict[str, str] = {}  # a session or a personal access token -> its email
        self.tokens: dict[str, str] = {}
        self.spaces: list[dict] = []
        self.invites: list[dict] = []
        self.projects: list[dict] = []
        self.calls: list[tuple[str, str]] = []
        self.events: list[tuple[str, str]] = []  # ("signed in", email), ("invited", email), in order

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        path, data = u.path, json.loads(body) if body else {}
        self.calls.append((method, path))
        auth = (headers.get("Authorization") or "").removeprefix("Bearer ")
        who = self.sessions.get(auth) or self.tokens.get(auth)

        def ok(v, status=200):
            return status, {}, json.dumps(v).encode()

        def no(status, why):
            return status, {}, json.dumps({"error": why}).encode()
        if (method, path) == ("POST", "/auth/send-code"):
            code = f"{len(self.codes) + 100000}"
            self.codes[data["email"]] = code
            if not self.mail:
                self.log.append(f"[DEV] Verification code for {data['email']}: {code}")
            return ok({"message": "Verification code sent"})
        if (method, path) == ("POST", "/auth/verify-code"):
            if self.codes.get(data["email"]) != data["code"]:
                return no(400, "invalid or expired code")
            user = self.users.setdefault(data["email"], {"id": f"u-{len(self.users)}", "email": data["email"],
                                                         "name": data["email"].split("@")[0]})
            session = f"jwt-{data['email']}"
            self.sessions[session] = data["email"]
            self.events.append(("signed in", data["email"]))
            return ok({"token": session, "user": user})
        if who is None:
            return no(401, "unauthorized")
        me = self.users[who]
        if path == "/api/me":
            if method == "PATCH":
                me.update(data)
            return ok(me)
        if (method, path) == ("GET", "/api/workspaces"):
            return ok([w for w in self.spaces if who in w["members"]])
        if (method, path) == ("POST", "/api/workspaces"):
            ws = {"id": f"0b8e0000-0000-4000-8000-00000000000{len(self.spaces) + 1}", "slug": data["slug"],
                  "name": data["name"], "issue_prefix": data["slug"][:3].upper(), "members": {who: "owner"},
                  "repos": [], "settings": {}}
            self.spaces.append(ws)
            return ok(ws, 201)
        m = re.fullmatch(r"/api/workspaces/([^/]+)(/members)?", path)
        if m:
            ws = next(w for w in self.spaces if w["id"] == m[1])
            if m[2] and method == "GET":
                return ok([{"user_id": self.users[e]["id"], "email": e, "name": self.users[e]["name"], "role": r}
                           for e, r in ws["members"].items()])
            if m[2]:
                if ws["members"].get(who) not in ("owner", "admin"):
                    return no(403, "forbidden")
                if data["email"] in ws["members"] or any(i["email"] == data["email"] and i["workspace_id"] == ws["id"]
                                                          for i in self.invites):
                    return no(409, "invitation already pending for this email")
                self.invites.append({"id": f"inv-{len(self.invites)}", "workspace_id": ws["id"],
                                     "email": data["email"], "role": data["role"], "status": "pending"})
                self.events.append(("invited", data["email"]))
                return ok(self.invites[-1], 201)
            if method == "PATCH":
                ws["repos"] = data["repos"]
            return ok(ws)
        if (method, path) == ("GET", "/api/invitations"):
            return ok([i for i in self.invites if i["email"] == who and i["status"] == "pending"])
        m = re.fullmatch(r"/api/invitations/([^/]+)/accept", path)
        if m:
            inv = next(i for i in self.invites if i["id"] == m[1])
            inv["status"] = "accepted"
            next(w for w in self.spaces if w["id"] == inv["workspace_id"])["members"][who] = inv["role"]
            return ok(inv)
        if (method, path) == ("POST", "/api/tokens"):
            if auth.startswith("mul_"):
                return no(403, "this endpoint is only available to human actors")
            token = f"mul_{who.split('@')[0]}0secret"
            self.tokens[token] = who
            return ok({"id": "pat-1", "name": data["name"], "token": token}, 201)
        m = re.fullmatch(r"/api/system-wakeups(?:/([^/]+))?", path)
        if m:       # server/internal/handler/issue_system_wakeup.go at v0.8.1: the workspace's default of each rule
            ws = next(w for w in self.spaces if w["id"] == urllib.parse.parse_qs(u.query)["workspace_id"][0])
            settings = ws.setdefault("settings", {})
            if method == "PUT":
                if m[1] != "child_done":
                    return no(404, "system wakeup not found")
                if ws["members"].get(who) not in ("owner", "admin"):
                    return no(403, "only owners and admins can change workspace defaults")
                settings["system_wakeup_child_done"] = data["enabled"]  # merged into the settings, every key kept
            return ok([{"rule": "child_done", "enabled": settings.get("system_wakeup_child_done") is not False,
                        "instruction": "", "builtin_instruction": "Sub-issues of this issue have closed.",
                        "customized": 0}])
        if path == "/api/projects":
            if method == "POST":
                self.projects.append({"id": f"p-{len(self.projects)}", **data})
                return ok(self.projects[-1], 201)
            return ok(list(self.projects))
        return no(404, f"no route {method} {path}")


class Machine:
    """The server's commands as `mand start` runs them: docker (a self-hosted Multica once installed), gh, git's
    global settings, systemctl, loginctl and the multica command. `attach` and `shown` are the person's terminal."""

    def __init__(self, board: Multica, home: Path, have=("git", "gh", "docker", "multica", "claude", "curl"),
                 multica_up=False, gh_in=False, linger=True, docker_refused=False, setup_token=None, in_group=True):
        self.board, self.home = board, home
        self.have = set(have)
        self.multica_up, self.gh_in, self.linger, self.docker_refused = multica_up, gh_in, linger, docker_refused
        self.in_group = in_group            # in the docker group's list, active in this session or not
        self.setup_token = setup_token if setup_token is not None else (
            "\x1b[2K\x1b[1G\x1b[32mBrowser didn't open? Use the url below\x1b[39m\r\nhttps://claude.ai/oauth/authorize?"
            f"code=true\r\n\r\n\x1b[1mLong-lived authentication token:\x1b[22m\r\n{CLAUDE_TOKEN}\r\n")
        self.calls: list[list[str]] = []
        self.inputs: list[str] = []
        self.attached: list[list[str]] = []
        self.shown_runs: list[list[str]] = []
        self.git: dict[str, str] = {}
        self.merges = {"--merge": 0}
        self.prs: list[str] = []
        self.multica_version = ready_cli.MULTICA_TESTED     # the multica command's; Multica's script takes the latest

    def which(self, name):
        return f"/usr/bin/{name}" if name in self.have else None

    def run(self, argv, input=None):
        self.calls.append(argv)
        if input is not None:
            self.inputs.append(input)
        a = argv
        if a[:2] == ["systemctl", "--user"]:
            return done(argv)
        if a[:2] == ["id", "-nG"]:
            return done(argv, 0, f"{a[2]} sudo docker\n" if self.in_group else f"{a[2]} sudo\n")
        if a[0] == "loginctl":
            return done(argv, 0, "Linger=yes\n" if self.linger else "Linger=no\n")
        if a[:3] == ["docker", "compose", "version"]:
            return done(argv, 0 if "docker" in self.have else 1, "Docker Compose version v2.40.0\n")
        if a[:2] == ["docker", "version"]:
            if self.docker_refused:
                return done(argv, 1, "", "permission denied while trying to connect to the Docker daemon socket")
            return done(argv, 0, "27.3.1\n")
        if a[:2] == ["docker", "ps"] and "label=com.docker.compose.service=backend" in a:
            return done(argv, 0, "multica-backend-1\tghcr.io/multica-ai/multica-backend:v0.8.1\tmultica\n"
                        if self.multica_up else "")
        if a[:2] == ["docker", "ps"] and "label=com.docker.compose.service=frontend" in a:
            return done(argv, 0, "multica-frontend-1\n")
        if a[:2] == ["docker", "inspect"] and "{{.Config.Image}}" in a:
            return done(argv, 0, "ghcr.io/multica-ai/multica-backend:v0.8.1\n")
        if a[:2] == ["docker", "inspect"]:
            return done(argv, 0, json.dumps({"Networks": {"multica_default": {}}, "Ports": {"8080/tcp": []}}) + "\n")
        if a[:2] == ["docker", "port"]:
            return done(argv, 0, "0.0.0.0:8080\n" if "8080/tcp" in a else "0.0.0.0:3000\n")
        if a[:2] == ["docker", "logs"]:
            return done(argv, 0, "\n".join(self.board.log) + "\n")
        if a[:2] == ["multica", "version"]:
            return done(argv, 0, f"multica {self.multica_version} (commit: b1ea927de, built: 2026-11-06)\n")
        if a[0] == "multica":
            return done(argv, 0, "", "Authenticated as Mandately\n" if a[1] == "login" else "")
        if a[:3] == ["gh", "auth", "status"]:
            return done(argv, 0 if self.gh_in else 1)
        if a[:3] == ["gh", "auth", "setup-git"]:
            return done(argv)
        if a[:3] == ["gh", "api", "user"]:
            return done(argv, 0, json.dumps({"login": "olivia-ops", "id": 42, "name": "Olivia", "email": None}))
        if a[:3] == ["gh", "repo", "clone"]:
            dest = Path(a[4])
            subprocess.run(["git", "init", "--quiet", str(dest)], check=True)
            subprocess.run(["git", "-C", str(dest), "remote", "add", "origin", f"https://github.com/{a[3]}.git"],
                           check=True)
            return done(argv)
        if a[:3] == ["gh", "pr", "list"]:
            return done(argv, 0, (self.prs[0] + "\n") if self.prs else "\n")
        if a[:3] == ["gh", "pr", "merge"]:
            return done(argv, self.merges.get(a[4], 1), "", "Merge commits are not allowed on this repository")
        if a[0] == "git" and "pull" in a:
            return done(argv)
        if a[:3] == ["git", "config", "--global"]:
            if len(a) == 4:
                return done(argv, 0 if a[3] in self.git else 1, self.git.get(a[3], ""))
            self.git[a[3]] = a[4]
            return done(argv)
        raise AssertionError(f"unexpected command: {argv}")

    def attach(self, argv):
        self.attached.append(argv)
        line = " ".join(argv)
        if argv[:3] == ["gh", "auth", "login"]:
            self.gh_in = True
        if "--with-server" in line:
            self.multica_up = True
            self.multica_version = "0.8.2"                  # the script's pick of the latest, as on 2026-11-10
        if start.MULTICA_RELEASE in line:
            self.multica_version = ready_cli.MULTICA_TESTED
        m = re.search(r"apt-get install -y -qq ([\w -]+?)(;|$)", line)
        self.have |= set(m[1].split()) if m else set()
        for url, cmd in ((start.DOCKER_INSTALL, "docker"), (start.MULTICA_RELEASE, "multica"),
                         (start.CLAUDE_INSTALL, "claude")):
            if url in line:
                self.have.add(cmd)
        return 0

    def shown(self, argv):
        self.shown_runs.append(argv)
        return 0, self.setup_token


class Person:
    """What the person types, in order, and everything said to them."""

    def __init__(self, *answers: str, secrets: tuple[str, ...] = ()):
        self.answers, self.secrets = list(answers), list(secrets)
        self.asked: list[str] = []
        self.hidden: list[str] = []
        self.said: list[str] = []

    def ask(self, prompt):
        self.asked.append(prompt)
        if not self.answers:
            raise AssertionError(f"asked more than the script: {prompt}")
        return self.answers.pop(0)

    def secret(self, prompt):
        self.hidden.append(prompt)
        return self.secrets.pop(0) if self.secrets else ""

    def out(self, s=""):
        self.said.append(s)

    @property
    def text(self) -> str:
        return "\n".join(self.said)


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: h))
    monkeypatch.setenv("MANDATELY_HOME", str(h / ".local" / "share" / "mandately"))
    for k in ("MULTICA_TOKEN", "MULTICA_SERVER_URL", "MULTICA_WORKSPACE_ID", "MULTICA_APP_URL", "GITHUB_TOKEN",
              "GH_TOKEN", "XDG_CONFIG_HOME", start.REEXEC):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(local, "FROM_FILE", set())
    monkeypatch.setattr(up_cli, "has_psycopg", lambda: True)
    for k, v in {"GIT_AUTHOR_NAME": "Olivia", "GIT_AUTHOR_EMAIL": OWNER, "GIT_COMMITTER_NAME": "Olivia",
                 "GIT_COMMITTER_EMAIL": OWNER}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.chdir(tmp_path)
    return h


def io_for(machine: Machine, person: Person, board: Multica, home: Path, **kw) -> start.Io:
    daemon = kw.pop("daemon", lambda: {"status": "running", "pid": 1})
    return start.Io(run=machine.run, attach=machine.attach, shown=machine.shown, ask=person.ask,
                    secret=person.secret, out=person.out, which=machine.which, transport=board, sleep=lambda s: None,
                    clock=lambda: 1_800_000_000.0, reexec=kw.pop("reexec", None), daemon=daemon,
                    os_release=kw.pop("os_release", lambda: {"ID": "ubuntu", "VERSION_ID": "24.04",
                                                             "PRETTY_NAME": "Ubuntu 24.04.1 LTS"}),
                    sizes=kw.pop("sizes", lambda: (8.0, 80.0)), environ=kw.pop("environ", {"PATH": "/usr/bin",
                                                                                          "USER": "olivia"}),
                    home=home, **kw)


def args(*argv: str):
    return cli.parser().parse_args(["start", *argv])


# --- the verb ---------------------------------------------------------------------------------------------------
def test_mand_start_is_a_verb_with_its_options():
    a = args("example-co/shop", "--board", "here", "--workspace", "shop", "--account-email", ACCOUNT)
    assert (a.verb, a.repository, a.board, a.workspace, a.account_email) == (
        "start", "example-co/shop", "here", "shop", ACCOUNT)
    assert cli.COMMANDS["start"] is start.cmd_start and "start" in cli.VERBS


# --- Multica's API, as 0.8.1 serves it ---------------------------------------------------------------------------
def test_the_multica_server_makes_the_owner_the_workspace_the_account_and_its_token():
    board = Multica()
    api = multica.MulticaServer(URL, board)
    api.send_code(OWNER)
    owner = api.verify_code(OWNER, board.codes[OWNER])
    space = api.create_workspace(owner, "shop", "shop")
    assert api.create_workspace(owner, "shop", "shop") == space              # a second run finds it
    assert api.invite(owner, space["id"], ACCOUNT, "admin") is True
    assert api.invite(owner, space["id"], ACCOUNT, "admin") is False         # invited already
    api.send_code(ACCOUNT)
    session = api.verify_code(ACCOUNT, board.codes[ACCOUNT])
    [inv] = api.invitations(session)
    api.accept(session, inv["id"])
    api.name(session, "Mandately")
    token = api.create_token(session, "Mandately on shop-server")
    assert token.startswith("mul_") and board.tokens[token] == ACCOUNT
    assert board.spaces[0]["members"] == {OWNER: "owner", ACCOUNT: "admin"}
    assert api.me(token)["name"] == "Mandately"
    b = multica.MulticaBoard(workspace="shop", server=URL, token=token, transport=board)
    assert b.workspace["id"] == space["id"] and b.role() == "admin"


# --- the whole run ------------------------------------------------------------------------------------------------
def fake_ending(machine, person, monkeypatch):
    """What `mand start` hands to the commands it runs: init asks its 3 questions and opens the pull request, `mand up`
    and `mand agents push` say they ran, and the last check finds the rules missing until the merge."""
    from mandately.cli.ready import Piece
    ran = []
    folder = Path(machine.home) / "rules"

    def init_run(a, pack_suggestion):
        ran.append(("init", a.workspace, a.owner, pack_suggestion))
        for q in ("1/3 Which pack should your rules start from?", "2/3 Who is accountable?",
                  "3/3 Which paths always need the owner's go?"):
            person.ask(q)
        machine.prs.append("https://github.com/example-co/shop/pull/1")
        return init.Opened("mandately/init", True, machine.prs[0], "Review it and merge it.")

    def up(a, claude_prompt=True):
        ran.append(("up", a.repo, claude_prompt, bool(ready_cli._HELD)))
        person.out("Mandately's stack runs.")
        return 0

    def push(root):
        ran.append(("agents", str(root), bool(ready_cli._HELD)))
        return 0
    merged = []
    monkeypatch.setattr(start, "rules_on", lambda root: folder if merged else None)
    real = machine.run

    def run(argv, input=None):
        if argv[:3] == ["gh", "pr", "merge"] and machine.merges.get(argv[4]) == 0:
            merged.append(argv)
        return real(argv, input)
    machine.run = run
    monkeypatch.setattr(start, "protect", lambda f, io: (ran.append(("protect", f)),
                                                         io.ask("Require Mandately's merge check on main? [yes] ")))
    monkeypatch.setattr(ready_cli, "check", lambda root, state, env, workspace=None: (
        ran.append(("ready", workspace)), [] if merged else [
            Piece("rules", "Your rules", "missing", "not on main yet",
                  "Run mand init, then merge its pull request.")])[1])
    monkeypatch.setattr(ready_cli, "signin", lambda env: Piece("signin", "Claude Code's sign-in", "ok"))
    return ran, dict(init=init_run, up=up, agents=push)


def test_a_bare_server_reaches_nothing_is_missing_stopping_only_for_two_sign_ins_three_questions_and_two_yeses(
        home, monkeypatch):
    board = Multica()
    machine = Machine(board, home, have=("git", "curl"), linger=False)
    person = Person("", "", f"{OWNER}, {BO}", "", "", "", "", "")
    ran, fakes = fake_ending(machine, person, monkeypatch)
    io = io_for(machine, person, board, home, **fakes)
    assert start.cmd_start(args("example-co/shop"), io) == 0

    # the stops: one yes to install, the board, the people, the 3 questions, the merge and the check on main
    assert [q.split("?")[0].split(":")[0] for q in person.asked] == [
        "Install them with sudo", "Your board", "Owner's email, then your team's, separated by commas",
        "1/3 Which pack should your rules start from", "2/3 Who is accountable",
        "3/3 Which paths always need the owner's go", "Merge it now", "Require Mandately's merge check on main"]
    assert person.hidden == []                              # the Claude token came from setup-token's output
    assert machine.shown_runs == [["/usr/bin/claude", "setup-token"]]       # the Claude sign-in
    assert ["gh", "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web"] in machine.attached
    # one sudo: a sudo -v, then every root line in one sh; the multica command from its tested release, not the latest
    sudo = [a for a in machine.attached if a[0] == "sudo"]
    assert sudo[0] == ["sudo", "-v"] and sudo[1][:3] == ["sudo", "sh", "-c"]
    assert "apt-get install -y -qq gh" in sudo[1][3] and "get.docker.com | sh" in sudo[1][3]
    assert "usermod -aG docker olivia" in sudo[1][3] and "loginctl enable-linger olivia" in sudo[1][3]
    assert "releases/download/v0.8.1/multica-cli-0.8.1-linux-" in sudo[1][3] and start.MULTICA_INSTALL not in sudo[1][3]
    # Multica's script with the tested server and images, then the command it upgraded put back at 0.8.1
    assert any("MULTICA_SELFHOST_REF=v0.8.1 MULTICA_IMAGE_TAG=v0.8.1" in " ".join(a) and "--with-server" in " ".join(a)
               for a in machine.attached)
    assert len(sudo) == 3 and start.MULTICA_RELEASE in sudo[2][3] and machine.multica_version == "0.8.1"

    # the board: the owner's workspace, the Mandately account an admin with its token, Bo invited
    [ws] = board.spaces
    assert ws["slug"] == "shop" and ws["members"] == {OWNER: "owner", ACCOUNT: "admin"}
    assert [(i["email"], i["role"], i["status"]) for i in board.invites] == [
        (ACCOUNT, "admin", "accepted"), (BO, "member", "pending")]
    assert ws["repos"] == [{"url": "https://github.com/example-co/shop"}]
    # its first project, named for the repository: each request names its project (STK-5210)
    assert board.projects == [{"id": "p-0", "title": "shop", "description": start.FIRST_PROJECT}]
    # Multica's child_done wake off: an answered ask wakes no agent on its work (STK-5500)
    assert ws["settings"] == {"system_wakeup_child_done": False}
    filed = local.read_env_file(local.env_file())
    assert filed["MULTICA_TOKEN"] == "mul_mandately0secret" and filed["MULTICA_SERVER_URL"] == URL
    assert filed["MULTICA_WORKSPACE_ID"] == ws["id"] and "GITHUB_TOKEN" not in filed
    assert stat.S_IMODE(local.env_file().stat().st_mode) == 0o600

    # the daemon: signed in on stdin, the drop-in, Claude's token where it reads it, restarted
    assert ["multica", "login", "--token"] in machine.calls and machine.inputs == ["mul_mandately0secret\n"]
    assert ["systemctl", "--user", "restart", start.UNIT] in machine.calls
    drop = (home / start.DROP_IN).read_text()
    assert "EnvironmentFile=-%h/.config/multica-daemon.env" in drop and 'Environment="PATH=' in drop
    assert local.read_env_file(home / start.DAEMON_ENV) == {"CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN}
    assert stat.S_IMODE((home / start.DAEMON_ENV).stat().st_mode) == 0o600

    # the repository, git's identity from GitHub, the rules, the stack and the agents, then the check
    assert (home / "shop" / ".git").is_dir()
    assert machine.git == {"user.name": "Olivia", "user.email": "42+olivia-ops@users.noreply.github.com"}
    assert ran[0] == ("init", "shop", OWNER, "team")        # 2 people: the team pack is the suggestion
    assert [r[0] for r in ran] == ["init", "protect", "up", "agents", "ready"]
    assert ran[2][2:] == (False, True) and ran[3][2] is True    # no Claude key asked; ready's ending held
    t = person.text
    for line in (f"Mandately {cli.__version__} sets up your team's server. About 15 minutes, most of it downloads.",
                 "Found: git. To install: gh, Docker, the multica command and Claude Code.",
                 "Multica 0.8.1 is up. Made the workspace shop and its Mandately account, mandately@example.com.",
                 f"Invited {BO}. They sign in to Multica at http://localhost:3000 with that email to join.",
                 "Sign in to Claude for your agents. Open the address below, sign in, paste the code.",
                 "Claude answered for your server's agents. Saved where the daemon reads it.",
                 "Signed in as olivia-ops. Mandately uses this sign-in too.",
                 "Cloned example-co/shop into ~/shop, and registered it with the workspace.",
                 "Turned off Multica's child_done wake on your board: an answered ask wakes no agent on its work.",
                 "Opened example-co/shop#1, Mandately: your team's rules. Its body lists every default.",
                 "The baseline is measuring from your history. Overview shows it when it is done.",
                 "Nothing is missing. Open Overview: http://localhost:8780"):
        assert line in t, line
    assert ("Made the project shop on your board, for your team's work. Write what it must deliver on Projects once "
            "the stack is up.") in t
    seen = t + json.dumps(machine.calls) + json.dumps(machine.attached)
    assert "mul_mandately0secret" not in seen and CLAUDE_TOKEN not in seen      # never said, never in argv


def test_a_second_run_finds_what_the_first_made_and_asks_only_what_is_left(home, monkeypatch):
    board = Multica()
    machine = Machine(board, home, have=("git", "gh", "docker", "multica", "claude", "curl"), multica_up=True)
    person = Person("", f"{OWNER}", "", "", "", "no")
    ran, fakes = fake_ending(machine, person, monkeypatch)
    io = io_for(machine, person, board, home, **fakes)
    assert start.cmd_start(args("example-co/shop"), io) == 1        # the rules wait for their merge
    assert "It waits for you at https://github.com/example-co/shop/pull/1. Merge it there, then run mand start " \
           "again." in person.text
    assert ran[0][3] == "default"                                   # the owner alone: the default pack

    again = Person("", "")
    io = io_for(machine, again, board, home, **{**fakes})
    io.ask = again.ask
    io.out = again.out
    machine.gh_in = True
    assert start.cmd_start(args("example-co/shop"), io) == 0
    assert [q.split("?")[0] for q in again.asked] == [      # the open pull request, not init again
        "Merge it now", "Require Mandately's merge check on main"]
    assert "Found: git, gh, Docker 27.3, the multica command and Claude Code. Nothing to install." in again.text
    assert "Your board: the workspace shop, signed in as the Mandately account." in again.text
    assert "Your checkout of example-co/shop is ~/shop. It is registered with the workspace." in again.text
    assert len(board.projects) == 1 and "Made the project" not in again.text       # a board with one makes none
    assert "Multica's child_done wake is off on your board already." in again.text
    assert board.calls.count(("PUT", "/api/system-wakeups/child_done")) == 1        # the first run's, none again
    assert len(board.spaces) == 1 and len(board.tokens) == 1 and machine.shown_runs == [["/usr/bin/claude",
                                                                                         "setup-token"]]


# --- the steps ------------------------------------------------------------------------------------------------------
def test_an_unknown_system_is_refused_with_what_to_install_by_hand(home):
    board, person = Multica(), Person()
    machine = Machine(board, home, have=("git",))
    io = io_for(machine, person, board, home, os_release=lambda: {"ID": "fedora", "VERSION_ID": "41",
                                                                  "PRETTY_NAME": "Fedora Linux 41"})
    with pytest.raises(CliError, match=r"installs on Ubuntu 24.04 and Debian 12, or later, and this server runs "
                                       r"Fedora Linux 41. Install gh, Docker, the multica command and Claude Code by "
                                       r"hand. Then run mand start again"):
        start.installs(io, ["mand", "start"])
    assert machine.attached == [] and person.asked == []
    assert start.supported({"ID": "debian", "VERSION_ID": "12"}) and not start.supported({"ID": "ubuntu",
                                                                                          "VERSION_ID": "22.04"})


def test_a_no_installs_nothing(home):
    board, person = Multica(), Person("no")
    machine = Machine(board, home, have=("git", "docker", "multica", "claude", "curl"))
    with pytest.raises(CliError, match="Nothing was installed. Install gh by hand"):
        start.installs(io_for(machine, person, board, home), ["mand", "start"])
    assert machine.attached == []


def test_a_user_just_added_to_the_docker_group_goes_on_in_sg_docker_once(home):
    board, person = Multica(), Person()
    machine = Machine(board, home, docker_refused=True)
    went = []
    environ = {"PATH": "/usr/bin", "USER": "olivia"}
    io = io_for(machine, person, board, home, reexec=went.append, environ=environ)
    start.docker_group(io, ["/usr/bin/python3", "-m", "mandately.cli", "start", "example-co/shop"])
    assert went == [["sg", "docker", "-c", "/usr/bin/python3 -m mandately.cli start example-co/shop"]]
    assert environ[start.REEXEC] == "1"
    with pytest.raises(CliError, match="Sign out and in again"):
        start.docker_group(io, ["mand", "start"])


def test_a_run_that_installs_nothing_still_goes_on_in_sg_docker_once(home):
    """Run 1 installed Docker and joined the group, then stopped; run 2, in the same session, has nothing to install."""
    board, person = Multica(), Person()
    machine = Machine(board, home, docker_refused=True)
    went = []
    environ = {"PATH": "/usr/bin", "USER": "olivia"}
    io = io_for(machine, person, board, home, reexec=went.append, environ=environ)
    argv = ["/usr/bin/python3", "-m", "mandately.cli", "start", "example-co/shop"]
    start.installs(io, argv)
    assert "Found: git, gh, Docker, the multica command and Claude Code. Nothing to install." in person.said
    assert machine.attached == [] and person.asked == []
    assert went == [["sg", "docker", "-c", shlex.join(argv)]] and environ[start.REEXEC] == "1"
    with pytest.raises(CliError, match="Docker still refuses this user. Sign out and in again"):
        start.installs(io, argv)
    assert len(went) == 1


def test_a_user_never_added_to_the_docker_group_is_told_how_and_not_sent_to_sg(home):
    board, person = Multica(), Person()
    machine = Machine(board, home, docker_refused=True, in_group=False)
    went = []
    io = io_for(machine, person, board, home, reexec=went.append)
    with pytest.raises(CliError, match=r"Docker refuses olivia, who is not in the docker group. Run sudo usermod -aG "
                                       r"docker olivia and sign out and in again. Then run mand start again"):
        start.installs(io, ["mand", "start"])
    assert went == []


def test_no_systemd_for_the_user_stops_before_anything_is_changed(home):
    board, person = Multica(), Person()
    machine = Machine(board, home)
    real = machine.run
    machine.run = lambda argv, input=None: done(argv, 1) if argv[:2] == ["systemctl", "--user"] else real(argv, input)
    with pytest.raises(CliError, match="no systemd for your user") as e:
        start.server(io_for(machine, person, board, home))
    assert "Sign in to the server with ssh as this user, not through su or sudo -i" in str(e.value)


def test_a_small_server_is_named_and_not_refused(home):
    board, person = Multica(), Person()
    start.server(io_for(Machine(board, home), person, board, home, sizes=lambda: (2.0, 12.0)))
    assert person.said == ["This server has 2 GB of memory and 12 GB free. Multica, Mandately's stack and your agents "
                           "need about 4 GB and 20 GB, so they may run short."]


def test_a_code_multica_sends_by_email_is_asked_for(home):
    board = Multica(mail=True)
    person = Person("", "")
    machine = Machine(board, home, multica_up=True)
    io = io_for(machine, person, board, home)

    def ask(prompt):
        person.asked.append(prompt)
        return board.codes[re.search(r" to ([^,]+?)(, |\. The code)", prompt)[1]]
    io.ask = ask
    b = start.on_this_server(args("example-co/shop"), io, [OWNER], "example-co/shop")
    assert [q for q in person.asked] == [
        f"Multica sent a sign-in code to {OWNER}. The code: ",
        f"Multica sent a sign-in code to {ACCOUNT}, the Mandately account's email (--account-email). The code: "]
    assert b.token == "mul_mandately0secret" and b.people == []


def test_the_accounts_sign_in_comes_before_its_admin_invitation(home):
    board = Multica()
    machine = Machine(board, home, multica_up=True)
    start.on_this_server(args("example-co/shop"), io_for(machine, Person(), board, home), [OWNER, BO],
                         "example-co/shop")
    assert board.events == [("signed in", OWNER), ("signed in", ACCOUNT), ("invited", ACCOUNT), ("invited", BO)]


def test_an_owner_on_a_public_mail_domain_is_asked_for_the_accounts_email_and_nothing_is_invited_before_it_signs_in(
        home):
    gmail, ops = "olivia@gmail.com", "ops@example-co.com"
    board = Multica()
    machine = Machine(board, home, multica_up=True)
    person = Person("not an email", gmail, ops)
    b = start.on_this_server(args("example-co/shop"), io_for(machine, person, board, home), [gmail, BO],
                             "example-co/shop")
    assert person.asked == ["The Mandately account's email: "] * 3        # no suggestion offered
    assert person.said[:3] == [
        "Your email is on gmail.com, so the Mandately account needs an address of its own that your team reads: "
        "Multica sends its sign-in code there.",
        "not an email is not an email address.",
        "olivia@gmail.com is a person's email. Give the account an address of its own."]
    assert "mandately@gmail.com" not in json.dumps(board.events) + json.dumps(board.codes)
    assert board.events.index(("signed in", ops)) < board.events.index(("invited", ops))
    assert b.token == "mul_ops0secret" and board.spaces[0]["members"] == {gmail: "owner", ops: "admin"}
    # given on the command line, it is not asked; a person's own email is refused there too
    again = Person()
    assert start.account_email(args("--account-email", "Ops@Example-Co.com"), io_for(machine, again, board, home),
                               [gmail]) == ops and again.asked == []
    with pytest.raises(CliError, match="olivia@gmail.com is a person's email. Give --account-email an address"):
        start.account_email(args("--account-email", gmail), io_for(machine, again, board, home), [gmail])
    # a company's domain keeps mandately@, unasked
    assert start.account_email(args(), io_for(machine, again, board, home), [OWNER]) == ACCOUNT and again.asked == []
    assert start.public_mail("gmx.de") and start.public_mail("Outlook.com") and not start.public_mail("example.com")


def test_an_empty_code_for_the_account_stops_naming_account_email_and_invites_nothing(home):
    board = Multica(mail=True)
    machine = Machine(board, home, multica_up=True)
    person = Person()
    io = io_for(machine, person, board, home)
    io.ask = lambda prompt: (person.asked.append(prompt), board.codes.get(OWNER, "") if OWNER in prompt else "")[1]
    with pytest.raises(CliError, match=r"No sign-in code was given for mandately@example.com, so nothing more was made "
                                       r"on your board. If nobody reads mandately@example.com, give the account an "
                                       r"address your team reads with --account-email. Then run mand start again: it "
                                       r"goes on from where it stopped."):
        start.on_this_server(args("example-co/shop"), io, [OWNER, BO], "example-co/shop")
    assert "--account-email" in person.asked[-1]
    assert board.invites == [] and board.events == [("signed in", OWNER)]


def test_a_code_multica_refuses_stops_with_the_address_and_what_to_do(home):
    board = Multica(mail=True)
    machine = Machine(board, home, multica_up=True)
    io = io_for(machine, Person("123456"), board, home)
    with pytest.raises(CliError, match=r"Multica refused the sign-in code for olivia@example.com .*HTTP 400.*\. Then run "
                                       r"mand start again"):
        start.on_this_server(args("example-co/shop"), io, [OWNER], "example-co/shop")
    assert board.spaces == [] and board.invites == []


def test_a_step_multica_refuses_names_the_browser_steps(home):
    class Refusing(Multica):
        def __call__(self, method, url, headers, body):
            if method == "POST" and url.endswith("/api/workspaces"):
                return 403, {}, b'{"error": "workspace creation is disabled for this instance"}'
            return super().__call__(method, url, headers, body)
    board = Refusing()
    machine = Machine(board, home, multica_up=True)
    with pytest.raises(CliError, match=r"Multica refused a step of the setup .*Make the workspace and the Mandately "
                                       r"account in your browser at http://localhost:3000"):
        start.on_this_server(args(), io_for(machine, Person(), board, home), [OWNER], "example-co/shop")


def wake_board(role: str, settings: dict, board: Multica | None = None) -> tuple[Multica, start.Board]:
    """A workspace the Mandately account is a `role` of, with its `settings` as Multica keeps them."""
    board = board or Multica()
    board.users[ACCOUNT] = {"id": "u-1", "email": ACCOUNT, "name": "Mandately"}
    board.tokens["mul_mandately0secret"] = ACCOUNT
    ws = {"id": "0b8e0000-0000-4000-8000-000000000001", "slug": "shop", "name": "Shop", "repos": [],
          "members": {OWNER: "owner", ACCOUNT: role}, "settings": dict(settings)}
    board.spaces.append(ws)
    return board, start.Board(URL, "http://localhost:3000", ws, "mul_mandately0secret", OWNER, [], True)


KEPT = {"pr_auto_complete_enabled": False, "pr_merge_status": "none"}      # settings a board keeps beside it


@pytest.mark.parametrize("role,settings,after,writes,said", [
    ("admin", KEPT, {**KEPT, "system_wakeup_child_done": False}, 1,
     "Turned off Multica's child_done wake on your board: an answered ask wakes no agent on its work."),
    ("admin", {**KEPT, "system_wakeup_child_done": False}, {**KEPT, "system_wakeup_child_done": False}, 0,
     "Multica's child_done wake is off on your board already."),
    ("member", KEPT, KEPT, 1,
     "Multica refused to turn off its child_done wake: only a workspace owner or admin may. Make the Mandately "
     "account an admin of the workspace, then run mand start again."),
], ids=["on: one write sets it false and keeps the other settings", "off: no write",
        "a member: the refusal is said"])
def test_the_child_done_wake_is_turned_off_once_keeping_the_workspaces_other_settings(
        home, role, settings, after, writes, said):
    board, b = wake_board(role, settings)
    person = Person()
    start.child_done_off(b, io_for(Machine(board, home), person, board, home))
    assert board.spaces[0]["settings"] == after
    assert board.calls.count(("PUT", "/api/system-wakeups/child_done")) == writes
    assert ("PATCH", f"/api/workspaces/{b.workspace['id']}") not in board.calls     # never the settings object
    assert person.said == [said]


def test_a_board_that_cannot_answer_for_its_child_done_wake_is_said_and_the_setup_goes_on(home):
    class Older(Multica):
        def __call__(self, method, url, headers, body):
            if "/api/system-wakeups" in url:
                return 404, {}, b'{"error": "not found"}'
            return super().__call__(method, url, headers, body)
    board, b = wake_board("admin", KEPT, Older())
    person = Person()
    start.child_done_off(b, io_for(Machine(board, home), person, board, home))
    [line] = person.said
    assert line.startswith("Could not turn off Multica's child_done wake (GET ") and "HTTP 404" in line
    assert line.endswith("The setup goes on. Run mand start again to turn it off.")
    assert "mul_mandately0secret" not in line


def test_multica_cloud_prints_the_browser_steps_and_takes_the_token_hidden(home):
    board = Multica()
    board.users[ACCOUNT] = {"id": "u-1", "email": ACCOUNT, "name": "Mandately"}
    board.tokens["mul_cloud0secret"] = ACCOUNT
    board.spaces.append({"id": "0b8e0000-0000-4000-8000-000000000009", "slug": "shop", "name": "Shop",
                         "members": {ACCOUNT: "admin"}, "repos": []})
    person = Person("cloud", f"{OWNER}, {BO}", "", "", secrets=("ghp_wrong", "mul_cloud0secret"))
    io = io_for(Machine(board, home), person, board, home)
    b = start.board(args(), io, "example-co/shop")
    assert (b.server, b.here, b.owner, b.people) == (multica.CLOUD, False, OWNER, [BO])
    assert "  1. Sign in as the owner, make your workspace and invite bo@example.com." in person.said
    assert "That is not the token. It starts with mul_." in person.said and len(person.hidden) == 2
    filed = local.read_env_file(local.env_file())
    assert filed["MULTICA_TOKEN"] == "mul_cloud0secret" and "MULTICA_SERVER_URL" not in filed


def test_the_daemon_keeps_a_unit_written_by_hand_and_gets_its_drop_in(home):
    board, person = Multica(), Person()
    machine = Machine(board, home)
    real = machine.run
    machine.run = lambda argv, input=None: done(argv, 1, "", "Error: the existing file was not created by Multica; "
                                                "refusing to modify it") if argv[1:3] == ["daemon", "autostart"] \
        else real(argv, input)
    b = start.Board(URL, "http://localhost:3000", {"id": "w", "slug": "shop"}, "mul_x0secret", OWNER, [], True)
    start.daemon(b, io_for(machine, person, board, home, environ={"PATH": "/opt/50%/bin:/usr/bin"}))
    assert ["multica", "config", "set", "server_url", URL] in machine.calls
    text = (home / start.DROP_IN).read_text()
    assert "/opt/50%%/bin" in text and str(home / ".local/bin") in text and "/usr/bin" in text


def test_multica_stays_at_the_tested_release_after_its_install_script(home):
    """STK-2807 run 3: Multica's script at v0.8.1 installed the 0.8.2 command and `latest` images."""
    board, person = Multica(), Person()
    machine = Machine(board, home)
    settings = home / start.MULTICA_SERVER_ENV
    settings.parent.mkdir(parents=True)
    settings.write_text("JWT_SECRET=kept\nMULTICA_IMAGE_TAG=latest\n")
    machine.multica_version = "0.8.2"
    start.pin_multica(io_for(machine, person, board, home))
    assert machine.multica_version == "0.8.1" and len(machine.attached) == 1
    assert local.read_env_file(settings) == {"JWT_SECRET": "kept", "MULTICA_IMAGE_TAG": "v0.8.1"}
    start.pin_multica(io_for(machine, person, board, home))          # already the tested one: nothing installed
    assert len(machine.attached) == 1


def test_the_proof_waits_for_the_restarted_daemons_environment(home, monkeypatch):
    """STK-2807 run 3: just after the restart the daemon's environment did not read, and the proof never ran."""
    from mandately.cli.ready import Piece
    board, person = Multica(), Person()
    slept = []
    unread = Piece("signin", "Claude Code's sign-in", "unread", "the daemon's environment could not be read")
    said = iter([unread, unread, Piece("signin", "Claude Code's sign-in", "ok")])
    monkeypatch.setattr(ready_cli, "signin", lambda env: next(said))
    io = io_for(Machine(board, home), person, board, home)
    io.sleep = slept.append
    assert start.prove(io) is True and slept == [1, 1]
    assert person.said == ["Claude answered for your server's agents. Saved where the daemon reads it."]
    monkeypatch.setattr(ready_cli, "signin", lambda env: unread)
    person.said.clear()
    assert start.prove(io) is True
    assert person.said == ["The token is saved where the daemon reads it. mand ready proves it with Claude at the end."]


def test_claude_setup_tokens_output_gives_the_token_and_a_paste_is_the_fallback(home):
    assert start.token_in(Machine(Multica(), home).setup_token) == CLAUDE_TOKEN
    assert start.token_in("Paste code here if prompted > abc#def") is None
    board = Multica()
    person = Person(secrets=("abc#def0code", CLAUDE_TOKEN))
    machine = Machine(board, home, setup_token="the terminal was too narrow to read")
    start.claude_token(io_for(machine, person, board, home))
    assert len(person.hidden) == 2
    assert ("That is not the token. It starts sk-ant-oat01-, and the code from the browser comes before it."
            in person.said)
    assert local.read_env_file(home / start.DAEMON_ENV)["CLAUDE_CODE_OAUTH_TOKEN"] == CLAUDE_TOKEN


def test_a_refused_sign_in_signs_in_once_more_then_goes_on(home, monkeypatch):
    from mandately.cli.ready import Piece
    board, person = Multica(), Person()
    machine = Machine(board, home)
    (home / start.DAEMON_ENV).parent.mkdir(parents=True, exist_ok=True)
    (home / start.DAEMON_ENV).write_text("CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-old0refused0token0value\n")
    said = iter([Piece("signin", "Claude Code's sign-in", "missing", "Claude refused the daemon's sign-in (401), so "
                       "your agents' runs fail", reason="refused"), Piece("signin", "Claude Code's sign-in", "ok")])
    monkeypatch.setattr(ready_cli, "signin", lambda env: next(said))
    start.claude(io_for(machine, person, board, home))
    assert machine.shown_runs == [["/usr/bin/claude", "setup-token"]]          # only after the refusal
    assert [c for c in machine.calls if c[-1] == start.UNIT] == [["systemctl", "--user", "restart", start.UNIT]] * 2
    assert "Claude answered for your server's agents. Saved where the daemon reads it." in person.said


def test_github_signs_in_only_when_gh_is_not_and_sets_git_up(home):
    board, person = Multica(), Person()
    machine = Machine(board, home, gh_in=True)
    assert start.github(io_for(machine, person, board, home))["login"] == "olivia-ops"
    assert machine.attached == [] and ["gh", "auth", "setup-git", "--hostname", "github.com"] in machine.calls


def test_the_repository_is_asked_for_when_none_is_named_and_kept_when_git_has_a_name(home):
    board, person = Multica(), Person("not a repo", "example-co/shop")
    machine = Machine(board, home)
    machine.git = {"user.name": "Olivia Smith", "user.email": OWNER}
    b = start.Board(URL, "http://localhost:3000", {"id": "w-none", "slug": "shop"}, "mul_x", OWNER, [], True)
    root = start.repository(None, None, {"login": "olivia-ops", "id": 42}, b, io_for(machine, person, board, home))
    assert root == home / "shop" and len(person.asked) == 2
    assert machine.git == {"user.name": "Olivia Smith", "user.email": OWNER}
    assert person.said[-2:] == ["Cloned example-co/shop into ~/shop.", "Register it in your workspace's settings at "
                                "http://localhost:3000: your agents' runs start in it."]
    assert start.repository_name("https://github.com/example-co/shop.git") == "example-co/shop"
    assert start.repository_name("git@github.com:example-co/shop.git") == "example-co/shop"


def test_merge_takes_the_method_the_repository_allows(home, monkeypatch, tmp_path):
    board, person = Multica(), Person("yes")
    machine = Machine(board, home)
    machine.merges = {"--squash": 0}
    machine.prs = ["https://github.com/example-co/shop/pull/7"]
    monkeypatch.setattr(start, "rules_on", lambda root: None)
    b = start.Board(URL, "", {"id": "w", "slug": "shop"}, "mul_x", OWNER, [], True)
    start.rules(tmp_path, "example-co/shop", b, io_for(machine, person, board, home))
    merges = [c[4] for c in machine.calls if c[:3] == ["gh", "pr", "merge"]]
    assert merges == ["--merge", "--squash"] and "Opened example-co/shop#7" in person.text


class Forge(FakeForge):
    """GitHub's setup reads, for `mand start`: its repository, the checks main requires and its protection."""
    check_context = "mandately/merge-check"
    capabilities = frozenset()                      # it gives no capability's methods

    def __init__(self, required=()):
        self.repos, self.required, self.protected = ["example-co/shop"], set(required), []

    def access(self, repo):
        return {"branch": "main"}

    def required_checks(self, repo, branch):
        return self.required

    def protect(self, repo, branch=None):
        self.protected.append(repo)
        return {"made": True}


def test_the_merge_check_is_required_on_a_yes_and_left_in_the_watch_week(home, tmp_path):
    board = Multica()
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "connections.yml").write_text("git:\n  kind: github\n  repos: [example-co/shop]\n  writes: true\n")
    forge = Forge()
    person = Person("")
    built = []
    io = io_for(Machine(board, home), person, board, home, build=lambda s, cfg: (built.append(cfg), forge)[1])
    start.protect(rules, io)
    assert forge.protected == ["example-co/shop"] and built[0]["writes"] is True
    assert "Main in example-co/shop requires mandately/merge-check now. Nothing else in its protection changed." \
        in person.said
    forge.required.add(forge.check_context)
    start.protect(rules, io)
    assert person.said[-1] == "Main requires mandately/merge-check already." and len(person.asked) == 1
    (rules / "connections.yml").write_text("git:\n  kind: github\n  repos: [example-co/shop]\n  writes: false\n")
    start.protect(rules, io)
    assert person.said[-1].startswith("Your rules watch for a week first.")


def test_the_end_names_the_first_missing_piece(home, monkeypatch, tmp_path):
    from mandately.cli.ready import Piece
    board, person = Multica(), Person()
    monkeypatch.setattr(ready_cli, "check", lambda *a, **k: [Piece("rules", "Your rules", "missing", "not on main yet",
                                                                   "Run mand init, then merge its pull request.")])
    b = start.Board(URL, "", {"id": "w", "slug": "shop"}, "mul_x", OWNER, [], True)
    assert start.finish(tmp_path, b, io_for(Machine(board, home), person, board, home)) == 1
    assert person.said[-2:] == ["First missing: your rules. Run mand init, then merge its pull request.",
                                "Once it is fixed, run mand start again. mand ready shows every piece."]


FIRST = ("missing", "6 services healthy in ~/.local/share/mandately/stack, and the watch has not passed yet",
         "Its first pass ends a few minutes after it starts. Read the watch's messages with docker compose logs "
         "mandately in ~/.local/share/mandately/stack.", up_cli.FIRST_PASS)
PASSED = ("ok", "6 services healthy in ~/.local/share/mandately/stack, the watch passed at 12:03, and every mand here "
          "reads its ledger", "")
DOWN = ("missing", "mandately is not running and healthy in ~/.local/share/mandately/stack", "Run mand up.")
STALE = ("missing", "6 services healthy in ~/.local/share/mandately/stack, and the watch last passed 08 December 09:12",
         "Read the watch's messages with docker compose logs mandately in ~/.local/share/mandately/stack.")


def ending_on(stack, monkeypatch, home, *also, read_takes=0):
    """`finish` on a stack that reads as each of `stack` in turn (cli/up.py `status`, its last read kept), each read
    taking `read_takes` seconds, with the check's other pieces `also`: what the person saw, the exit code, the seconds it
    slept, how often it checked and the seconds on the clock from the first check to the end."""
    from mandately.cli.ready import Piece
    reads, slept, checks, now = list(stack), [], [], [0.0]

    def read():
        now[0] += read_takes
        return reads.pop(0) if len(reads) > 1 else reads[0]

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    def check(root, state, env, workspace=""):
        checks.append(workspace)
        return [*also, Piece("stack", "Mandately's stack", *env.stack())]

    monkeypatch.setattr(ready_cli, "check", check)
    board, person = Multica(), Person()
    io = io_for(Machine(board, home), person, board, home, ready=ready_cli.Env(stack=read))
    io.sleep, io.clock = sleep, lambda: 1_800_000_000.0 + now[0]
    b = start.Board(URL, "", {"id": "w", "slug": "shop"}, "mul_x", OWNER, [], True)
    return person, start.finish(home, b, io), sum(slept), len(checks), now[0]


WAITING = ("Waiting for the watch's first pass, up to 15 minutes. It ends a few minutes after the stack starts.")
STILL_FIRST = ("First missing: Mandately's stack. Its first pass ends a few minutes after it starts. Read the watch's "
               "messages with docker compose logs mandately in ~/.local/share/mandately/stack.")


def test_a_new_stack_whose_first_pass_ends_while_mand_start_waits_ends_with_nothing_missing(home, monkeypatch):
    # the first check and 18 reads of the stack before its first pass ends: 3 minutes
    person, code, slept, checks, _ = ending_on([FIRST] * 19 + [PASSED], monkeypatch, home)
    assert code == 0 and checks == 2                        # the whole check again once it passed, and only then
    assert person.said == [WAITING, "The watch's first pass ended after a wait of 190 seconds.", "",
                           "Nothing is missing. Open Overview: http://localhost:8780"]
    assert slept == 190 and slept < start.FIRST_PASS_WAIT


def test_a_first_pass_that_never_comes_ends_at_the_limit_with_the_first_missing_line(home, monkeypatch):
    # each read of the stack takes 5 seconds (docker compose ps and a ledger query): the limit is 15 minutes on the
    # clock, 60 turns of 10 seconds' sleep and a read, so it sleeps 10 minutes and ends at 15
    person, code, slept, checks, clock = ending_on([FIRST], monkeypatch, home, read_takes=5)
    assert code == 1 and checks == 1 and start.FIRST_PASS_WAIT == 15 * 60
    assert clock == 5 + start.FIRST_PASS_WAIT and slept == 600   # the first check's read, then the wait
    assert person.said == [WAITING, "The watch's first pass has not ended after 15 minutes.", "", STILL_FIRST,
                           "Once it is fixed, run mand start again. mand ready shows every piece."]


@pytest.mark.parametrize("stack", [DOWN, STALE], ids=["down", "passed long ago"])
def test_a_stack_that_is_down_or_whose_watch_stopped_ends_at_once(stack, home, monkeypatch):
    person, code, slept, checks, _ = ending_on([stack, PASSED], monkeypatch, home)
    assert code == 1 and slept == 0 and checks == 1 and WAITING not in person.said
    assert person.said[1].startswith("First missing: Mandately's stack. ")


def test_a_first_pass_with_another_piece_missing_ends_at_once_on_the_first(home, monkeypatch):
    from mandately.cli.ready import Piece
    rules = Piece("rules", "Your rules", "missing", "not on main yet", "Run mand init, then merge its pull request.")
    person, code, slept, _, _ = ending_on([FIRST, PASSED], monkeypatch, home, rules)
    assert code == 1 and slept == 0
    assert person.said[1] == "First missing: your rules. Run mand init, then merge its pull request."


def test_a_stack_that_goes_down_while_mand_start_waits_ends_on_what_it_lacks_then(home, monkeypatch):
    person, code, slept, checks, _ = ending_on([FIRST, FIRST, DOWN], monkeypatch, home)
    assert code == 1 and slept == 20 and checks == 2
    assert person.said[:2] == [WAITING, ""] and person.said[2] == "First missing: Mandately's stack. Run mand up."


def test_init_suggests_the_owner_mand_start_made_and_the_team_pack(tmp_path, monkeypatch):
    from test_cli import scripted
    monkeypatch.setattr(local, "github_repo", lambda root: "example-co/shop")
    ask, asked = scripted("", "", "")
    suggested = []

    def asking(prompt, suggestion):
        suggested.append(suggestion)
        return ask(prompt, suggestion)
    a, _ = init.interview(asking, lambda s: None, tmp_path, [], read=lambda ws: init.BoardFacts(history=False),
                          choose_pack=True, workspace="shop", owner=OWNER, pack_suggestion="team")
    assert a.pack == "team" and a.owner == [OWNER] and suggested[1] == OWNER
    assert "Pick one by number, or press Enter for 2, Small team." in asked[0]


def test_readys_ending_is_held_inside_mand_start(tmp_path):
    said = []
    with ready_cli.held():
        ready_cli.ending(tmp_path, tmp_path, said.append)
    assert said == []


def test_setup_tokens_own_terminal_is_wide_and_its_output_is_kept():
    """`claude setup-token` runs in a terminal of its own, start.WIDE columns, so the token stays on one line."""
    import sys
    code, said = start._shown([sys.executable, "-c", "import os; print(os.get_terminal_size().columns); "
                                                     f"print({CLAUDE_TOKEN!r})"])
    assert code == 0 and said.split()[0] == str(start.WIDE) and start.token_in(said) == CLAUDE_TOKEN
