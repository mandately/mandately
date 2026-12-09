# SPDX-License-Identifier: BUSL-1.1
"""`mand ready`: the setup check (STK-2804). Each piece a team needs, from the board to the schedule, checked in the
order the install guide sets it up; one line for each, then the first piece missing and its fix. It changes nothing
but its own record (below): every read is a read, and the push it tries is git's dry run. `cli/__init__.py` only registers it.

Each piece ends in one state:
    ok        there and working
    missing   not there: the fix says how to add it, and the check exits 1
    unread    could not be read from here (branch protection with a token that may only read, the daemon's PATH from
              another machine): the fix is the way to check it by hand, and it does not count as missing
    note      there, with a choice the guide advises against (the Mandately account a member, a token of the shell
              hiding the one the jobs read), or not needed yet (no zones)
    later     needed once the rules are on (`writes: true`), and they are not yet
    skipped   needs an earlier piece that is missing

Claude Code's sign-in is proven, not only seen (STK-3065): `claude auth status` says signed in for any value of
`CLAUDE_CODE_OAUTH_TOKEN`, so a token in the wrong shape (the code the browser shows, an API key where the token goes,
or the reverse) is named without its value, and a token in the right shape is proven with one short Claude Code turn in
the daemon's environment, on the team's own model account. That turn is the one thing it spends.

What a connection needs is its own declaration (adapters/needs.py, STK-3224): each permission its GitHub calls use, its
variables and its files, checked where the watch runs. With Mandately's stack on this machine, that is the stack's
watch: the GitHub line reads with the App or token the watch has (cli/up.py `watch_environ`) and says so, and the chat
and the cloud lines look for their variables there; else this machine. A permission no credential shows is unread.

`mand health` reads only the ledger, for what needs a person in the work; this reads the machine and the
connections, for what the setup still lacks. `--json` prints the pieces as a list. Two pieces read the ledger: a
project whose block on the board is still headed `## Initiative`, the heading before STK-3055, is a `note` (`blocks`,
only when there is one): it reads the same as `## Outcomes`, until a later step of the block's format. And the
schedule, where nothing found on this machine runs it (no timers, tmux session or Hatchet worker for this checkout, as
in the stack's container): it is `ok` when each runnable job's last run on the ledger is on time, and `missing` naming
each late one (`_ledger_runs`, STK-3217); a ledger with no job's run on it falls back to the watch's last run.

The wake hook (`wake`, STK-3312) is read in the Claude Code settings of the user that runs this machine's daemon, from
that process's environment: Mandately's server adds it there in an agent's run (cli/wake.py `given`), so this line says
when it is missing on the agents' machine, and when the hook there would do nothing from the daemon's PATH (cli/wake.py
`idle`, STK-4126).

Its one write is its own result, kept as a mark on the ledger when this machine has one (`record`, STK-3076): the
stack's page shows it on Integrations, beside the check the page runs on the stack itself. Each machine keeps its last
check, so the daemon's machine, which can prove Claude Code's sign-in, and the stack, which cannot, are both read. Its
last line (`kept` in `--json`) says whether the result was kept for the stack's page, and if not, why.

The sign-in alone is proven again on the daemon's machine (STK-3115): every hour by `mand ready --signin` (the
schedule's job `signin`), and before a run that follows a failure by `mand ready --rerun` (the job `rerun`, every
minute), once for each run that failed on the sign-in since the last proof (core.rerun `unproven`). Each keeps its
reading as that machine's sign-in part (`record`'s `part`), beside its last whole check, and a run Mandately starts on
an issue whose last run failed on the sign-in waits for a reading since that says it works (core.rerun `waits`). Each
proof is one short Claude Code turn on the team's model account: 24 a day at the hourly cadence.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import re
import shlex
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from mandately.adapters.base import offers, refusal
from mandately.cli.common import _and, _out, _root, _state
from mandately.cli import local
from mandately.cli.local import CliError
from mandately.core.setup_check import p_lower

EPILOG = ("To prove Claude Code's sign-in, mand ready makes one short Claude Code turn in the daemon's environment, on "
          "your team's model account.")
WATCH_RECENT = timedelta(minutes=10)    # a watch that ran this recently is a schedule that runs (no stack here)
LATE_JOBS = ("On the machine that runs your jobs, run mand schedule --list to read each job's last run. To run them "
             "on this machine, run mand schedule install.")
DAEMON_UNIT = "multica-daemon.service"   # the daemon's service, as `multica daemon autostart enable` writes it
MULTICA_TESTED = "0.8.1"                # the Multica the install guide is tested with (docs/getting-started/)
LABELS = {"ok": "ok", "missing": "missing", "unread": "unread", "note": "note", "later": "later",
          "skipped": "skipped"}
BY_HAND_TOOLS = ("Run multica agent list, then multica agent mcp list with each agent's id, and check that each lists "
                 "mandately.")
BY_HAND_ZONES = "Add .mandately/zones.yml by pull request: each place your agents run, and what it may hold."
BY_HAND_SIGNIN = ("On the daemon's machine, as the daemon's user, load ~/.config/multica-daemon.env and run claude -p "
                  "ready. Claude answers once its sign-in works.")
RESTART = "Then restart the daemon with systemctl --user restart multica-daemon."
SIGN_IN = ("Run claude setup-token, and put the token it prints in ~/.config/multica-daemon.env as "
           "CLAUDE_CODE_OAUTH_TOKEN, as the install guide says. The token starts sk-ant-oat01-. " + RESTART)
API_KEY = ("Check the API key in ~/.config/multica-daemon.env, ANTHROPIC_API_KEY, in your model account's console, or "
           "use a token from claude setup-token instead, as the install guide says. " + RESTART)
TOKEN, KEY = "sk-ant-oat", "sk-ant-api"     # a sign-in token claude setup-token prints; an Anthropic API key
TURN = "Reply with the one word: ready"     # the short turn that proves the sign-in
TURN_WAIT = 120                             # seconds the turn may take
NO_DAEMON = "no daemon runs on this machine"
REFUSED = re.compile(r"\b40[13]\b|authenticat|invalid (api key|bearer)|oauth token|not logged in|/login", re.I)


def options(verb, rules_opts) -> None:
    p = verb("ready", epilog=EPILOG)
    p.add_argument("--json", action="store_true", help="each piece as JSON")
    p.add_argument("--rerun", action="store_true",
                   help="check Claude Code's sign-in only, and only while a rerun asked on the Inbox waits or a run "
                        "failed on it since the last check; once it is proven, start each asked run again through "
                        "your board (the schedule's job `rerun`)")
    p.add_argument("--signin", action="store_true",
                   help="check Claude Code's sign-in only, with one short Claude Code turn, and keep it for your "
                        "stack's page (the schedule's job `signin`, every hour)")
    p.add_argument("--workspace", metavar="SLUG", help="the Multica workspace to check before your rules name one "
                                                       "(default: the multica sign-in's)")
    rules_opts(p)


@dataclass
class Piece:
    key: str
    label: str
    state: str
    detail: str = ""
    fix: str = ""
    reason: str = ""    # a stable word for a state with more than one cause, for code to branch on (REASONS), never copy
    command: str = ""   # the one command the fix runs, as a person pastes it (the screens' Copy the fix), else "" (COMMAND)


# A fix's `command` (STK-3970): set where the fix is one command a person runs as it is, such as `mand wake install` in
# "To add it now, run mand wake install as the user that runs the daemon.", where its words say who runs it and where.
# Empty where it is a step by hand ("Fix it by pull request."), two commands to choose between or run in turn, a step
# by hand before or after one, or a command with a value to fill in: the screens then show the words alone, with no
# Copy. Running mand ready again after it is not a second command, as the check is how a person sees the fix took.
# `fix` keeps its words, which mand ready prints.
COMMAND = re.compile(r"Run ((?:mand|loginctl) [^.,:]+?)(?: again)?[.:](?: |$)")


def _run_alone(fix: str) -> str:
    """The command of a fix another module words (cli/up.py `status`, cli/schedule.py `installed`) when it opens with
    one and no other step: "Run mand up." or "Run mand up again: it points ...", else ""."""
    m = COMMAND.match(fix)
    return m.group(1) if m else ""


# The causes a reader of the record tells apart (Integrations' cards, STK-3076): the words above may change, these not.
REASONS = {"unprotected": "protection: main merges without the merge check",
           "unpinned": "protection: main requires the merge check from any account that may write to it",
           "refused": "signin: Claude refused the daemon's sign-in",
           "no_daemon": "signin, path, wake: no daemon runs on the machine that checked, so it could not try "
                        "(core.rerun `tried`)"}


@dataclass
class Env:
    """What the check reads from outside, swappable in tests."""
    build: Callable = None                              # local.build_adapter
    run: Callable[[list[str]], subprocess.CompletedProcess] = None
    daemon: Callable[[], dict | None] = None            # this machine's daemon: its status, or None
    environ_of: Callable[[int], dict] = None            # a process's environment, by pid
    login: Callable[[], dict] = None                    # the multica CLI's stored login
    installed: Callable[[Path], tuple] = None           # how the schedule runs here, and what stops it (cli/schedule.py)
    stack: Callable[[], tuple | None] = None            # the stack mand up set up here, or None (cli/up.py)
    watch: Callable[[], dict | None] = None             # its watch's environment, as this server sees it (cli/up.py)
    held: Callable[[], dict | None] = None              # its services' env files, as this server holds them (cli/up.py)
    settings: Callable[[], dict | None] = None          # its .env, as this server holds it (cli/up.py)
    claude: Callable[[dict], dict | None] = None        # `claude auth status` in a process's environment, or None
    turn: Callable[[dict], tuple] = None                # one short Claude Code turn there: (True|False|None, why)

    def __post_init__(self):
        from mandately.adapters import multica
        from mandately.cli import local
        from mandately.cli import schedule as schedule_cli
        from mandately.cli import up as up_cli
        self.build = self.build or local.build_adapter
        self.run = self.run or _run
        self.daemon = self.daemon or _daemon
        self.environ_of = self.environ_of or _environ_of
        self.login = self.login or multica.cli_login
        self.installed = self.installed or schedule_cli.installed
        self.stack = self.stack or up_cli.status
        self.watch = self.watch or up_cli.watch_environ
        self.held = self.held or up_cli.held_environ
        self.settings = self.settings or up_cli.stack_settings
        self.claude = self.claude or _claude
        self.turn = self.turn or _turn


def _run(argv: list[str]) -> subprocess.CompletedProcess:
    from mandately.cli import local
    return local.quiet(argv, timeout=60)


def _daemon() -> dict | None:
    """This machine's Multica daemon, as `multica daemon status` reports it; None when none runs here."""
    if not shutil.which("multica"):
        return None
    r = _run(["multica", "daemon", "status", "--output", "json"])
    try:
        d = json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        return None
    return d if isinstance(d, dict) and d.get("status") == "running" and d.get("pid") else None


def _claude(environ: dict) -> dict | None:
    """What `claude auth status` says in the environment `environ` (the daemon's: its PATH, HOME and keys), as JSON
    ({"loggedIn": ..., "authMethod": ...}); None when no claude is on its PATH or it says nothing readable."""
    found = _on_path("claude", environ.get("PATH", ""))
    if not found:
        return None
    try:
        r = subprocess.run([found, "auth", "status", "--json"], capture_output=True, text=True, timeout=30,
                           env=dict(environ), stdin=subprocess.DEVNULL)
        d = json.loads(r.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return d if isinstance(d, dict) and "loggedIn" in d else None


def _turn(environ: dict) -> tuple[bool | None, str]:
    """One short Claude Code turn in the environment `environ` (the daemon's), on the team's model account, in an
    empty folder: (True, "") when Claude answered, (False, why) when it refused the sign-in, (None, why) when it gave
    no answer this check can read. `why` is Claude Code's own first line, never the token."""
    found = _on_path("claude", environ.get("PATH", ""))
    if not found:
        return None, "the daemon finds no claude"
    with tempfile.TemporaryDirectory() as cwd:
        try:
            r = subprocess.run([found, "-p", TURN, "--max-turns", "1", "--output-format", "json"], capture_output=True,
                               text=True, timeout=TURN_WAIT, env=dict(environ), cwd=cwd, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return None, f"Claude Code gave no answer in {TURN_WAIT} seconds"
        except (OSError, subprocess.SubprocessError) as e:
            return None, _why(e)
    try:
        said = json.loads(r.stdout)
    except ValueError:
        said = None
    said = said if isinstance(said, dict) else {}
    if r.returncode == 0 and said and not said.get("is_error"):
        return True, ""
    words = str(said.get("result") or "") or r.stdout or r.stderr or f"exit {r.returncode}"
    line = _said(words)
    return (False, line) if REFUSED.search(words) else (None, line)


def _said(words: str) -> str:
    """Claude Code's first line, short, with anything in a secret's shape taken out."""
    from mandately.evidence import redact
    first = next((ln.strip() for ln in words.splitlines() if ln.strip()), "no reason given")
    return redact.text(first)[0][:120].rstrip(".")


def _shape(environ: dict) -> tuple[str, str] | None:
    """What is wrong with the shape of the daemon's Claude Code token or key, as (what it holds, the fix), never its
    value; None when nothing is."""
    token = (environ.get("CLAUDE_CODE_OAUTH_TOKEN") or "").strip()
    key = (environ.get("ANTHROPIC_API_KEY") or "").strip()
    if token and not token.startswith(TOKEN):
        if token.startswith(KEY):
            return "CLAUDE_CODE_OAUTH_TOKEN holds an API key, not a sign-in token", \
                "Put the API key in ~/.config/multica-daemon.env as ANTHROPIC_API_KEY instead. " + RESTART
        if "#" in token:
            return ("CLAUDE_CODE_OAUTH_TOKEN holds the code your browser showed, not the token claude setup-token "
                    "printed after it"), SIGN_IN
        return "CLAUDE_CODE_OAUTH_TOKEN holds no sign-in token: a token starts sk-ant-oat01-", SIGN_IN
    if key.startswith(TOKEN):
        return "ANTHROPIC_API_KEY holds a sign-in token, not an API key", \
            "Put the token in ~/.config/multica-daemon.env as CLAUDE_CODE_OAUTH_TOKEN instead. " + RESTART
    return None


def _environ_of(pid: int) -> dict:
    """A process's environment, as Linux shows it to the process's own user; {} when it cannot be read (another
    user's process, or no /proc, as on macOS). The daemon's service is read from systemd when /proc refuses it."""
    try:
        raw = Path(f"/proc/{int(pid)}/environ").read_bytes()
    except PermissionError:
        return _unit_environ(pid)
    except OSError:
        return {}
    pairs = (p.split(b"=", 1) for p in raw.split(b"\0") if b"=" in p)
    return {k.decode(errors="replace"): v.decode(errors="replace") for k, v in pairs}


def _unit_environ(pid: int) -> dict:
    """The environment systemd starts this user's daemon service with, when `pid` is that service's: the user
    manager's, then the unit's Environment= lines, then its EnvironmentFile=s, which win, as systemd reads them. Linux
    keeps /proc/<pid>/environ from a process of the same user in another group: mand start goes on in `sg docker` once
    it joins the docker group, and its proof of Claude's sign-in read nothing there (STK-2807 runs 3 and 4). {} for
    any other pid, such as another user's daemon."""
    from mandately.cli import local

    def show(prop: str) -> str | None:
        r = _run(["systemctl", "--user", "show", DAEMON_UNIT, "-p", prop, "--value"])
        return r.stdout if r.returncode == 0 else None
    if (show("MainPID") or "").strip() != str(int(pid)):
        return {}
    env: dict = {}
    base = _run(["systemctl", "--user", "show-environment"])
    pairs = [*(base.stdout.splitlines() if base.returncode == 0 else []), *shlex.split(show("Environment") or "")]
    env.update(p.split("=", 1) for p in pairs if "=" in p)
    for line in (show("EnvironmentFiles") or "").splitlines():
        path = line.split(" (", 1)[0].strip()
        if path:
            env.update(local.read_env_file(Path(path)))
    return env


def _on_path(name: str, path: str) -> str | None:
    for d in (path or "").split(os.pathsep):
        f = Path(d or ".") / name
        if f.is_file() and os.access(f, os.X_OK):
            return str(f)
    return None


def _why(e: Exception) -> str:
    return str(e).strip().rstrip(".") or type(e).__name__


def _could_not_answer(e: Exception) -> bool:
    """A failure of the server or the way to it (no answer, a 5xx, a rate limit), not of the token or the setup: the
    piece is unread, never missing."""
    from mandately.adapters.http import HttpError
    return not isinstance(e, HttpError) or e.status == 429 or e.status >= 500


def _source(keys: tuple[str, ...], signin: str) -> tuple[str, bool]:
    """Where this mand took a token from, and whether the shell's value hides the one in the tokens file, which the
    schedule's jobs read."""
    from mandately.cli import local
    f = local.env_file()
    home = "~/" + str(f.relative_to(Path.home())) if f.is_relative_to(Path.home()) else str(f)
    key = next((k for k in keys if os.environ.get(k)), None)
    if key is None:
        return signin, False
    if key in local.FROM_FILE:
        return f"the token in {home}", False
    filed = local.read_env_file(f)
    return f"{key} of this shell", bool(filed.get(key)) and filed[key] != os.environ[key]


def signin(env: Env) -> Piece:
    """Claude Code's sign-in for this machine's daemon, proven with one short turn when its token is in the right
    shape: the piece `check` reads, and all that `mand ready --rerun` reads."""
    d = env.daemon()
    return _signin(d, env.environ_of(int(d["pid"])) if d is not None else {}, env)


def _signin(d: dict | None, environ: dict, env: Env) -> Piece:
    def piece(st, detail, fix="", reason=""):
        return Piece("signin", "Claude Code's sign-in", st, detail, fix, reason)

    if d is None:
        return piece("unread", NO_DAEMON, BY_HAND_SIGNIN, "no_daemon")
    if not environ:
        return piece("unread", "the daemon's environment could not be read", BY_HAND_SIGNIN)
    if _shape(environ) is not None:
        what, fix = _shape(environ)
        return piece("missing", f"{what}, so your agents' runs fail", fix)
    said = env.claude(environ)
    if said is None:
        return piece("unread", "claude auth status gave no answer in the daemon's environment", BY_HAND_SIGNIN)
    if said.get("loggedIn") is not True:
        return piece("missing", "not signed in for the daemon's user, so your agents' runs cannot start", SIGN_IN)
    answered, why = env.turn(environ)
    keyed = not environ.get("CLAUDE_CODE_OAUTH_TOKEN") and bool(environ.get("ANTHROPIC_API_KEY"))
    if answered is True:
        return piece("ok", "signed in for the daemon's user, and Claude answered one short turn")
    if answered is False:
        return piece("missing", f"Claude refused the daemon's sign-in ({why}), so your agents' runs fail",
                     API_KEY if keyed else SIGN_IN, "refused")
    return piece("unread", f"Claude Code gave no answer to one short turn in the daemon's environment ({why})",
                 BY_HAND_SIGNIN)


def check(root: Path, state: Path, env: Env, workspace: str | None = None, now: datetime | None = None) -> list[Piece]:
    """Every piece, in the install guide's order. What could not be read is `unread`, with the way to check it by
    hand, never left out or counted as there."""
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    from mandately.cli import local
    from mandately.cli.up import CONNECTIONS_ENV, WATCH
    from mandately.cli.local import CliError
    now = now or datetime.now(timezone.utc)
    out: list[Piece] = []

    def add(key, label, st, detail="", fix="", reason="", command=""):
        out.append(Piece(key, label, st, detail, fix, reason, command))
        return st == "ok" or st == "note"

    # the rules first, quietly: the board and the repositories they name are what the rest checks. A mistake in any
    # of their files makes them missing, so nothing below reads half of them.
    rules, conns, policy, keys, rules_error = None, {}, None, None, ""
    try:
        rules = local.merged_rules(root, state / "ready-rules")
        policy = local.load_rules(rules)
        conns = local.load_connections(rules)
        keys = local.load_keys(rules, policy)          # the keys' registry, held against the rest (STK-3321)
    except (CliError, OSError) as e:
        rules, conns, policy, keys, rules_error = None, {}, None, None, str(e)

    # --- Multica, and the account ------------------------------------------------------------------------------
    sign_in = ("Sign in as the Mandately account with multica login --token, or set MULTICA_TOKEN in "
               "~/.config/mandately/env, with MULTICA_SERVER_URL if you run your own Multica server.")
    cfg = (conns.get("board") or {}).copy()
    if not cfg:
        ws = workspace or env.login().get("workspace_id") or os.environ.get("MULTICA_WORKSPACE_ID")
        cfg = {"kind": "multica", "workspace": ws} if ws else {}
    board = None
    if rules is not None and "board" not in conns:
        add("multica", "Multica", "skipped", "your rules name no board, so Mandately reads git alone")
    elif not cfg:
        add("multica", "Multica", "missing", "no workspace to check: your rules name none yet, and no multica sign-in "
            "names one", "Sign in as the Mandately account with multica login --token, or name your workspace with "
            "--workspace.")
    else:
        try:
            board = env.build("board", {k: v for k, v in cfg.items() if k != "writes"})
            ws = board.workspace
            me = board.account
            host = board.server.split("://", 1)[-1]
            source, hidden = _source(("MULTICA_TOKEN",), "the multica sign-in")
            if hidden:
                add("multica", "Multica", "note", f"workspace {ws.get('slug') or ws.get('id')} on {host}, signed in "
                    f"as {me.id} with {source}, not the token your jobs read", "Unset MULTICA_TOKEN in this shell, "
                    "so mand ready checks the token in ~/.config/mandately/env.")
            else:
                add("multica", "Multica", "ok", f"workspace {ws.get('slug') or ws.get('id')} on {host}, signed in as "
                    f"{me.id} with {source}")
        except (HttpError, TransportError) as e:
            board = None
            if _could_not_answer(e):
                add("multica", "Multica", "unread", f"the board did not answer ({_why(e)})", "Check that it "
                    "answers: run multica workspace list, signed in as the Mandately account, then mand ready again.",
                    command="multica workspace list")
            elif e.status == 401:
                add("multica", "Multica", "missing", f"the board refused the token ({_why(e)})", sign_in)
            else:
                add("multica", "Multica", "missing", f"this account cannot open the workspace "
                    f"{cfg.get('workspace')} ({_why(e)})", "Check the workspace's slug, and that the Mandately "
                    "account is a member of it.")
        except (CliError, NotConnected) as e:
            board = None
            add("multica", "Multica", "missing", f"could not read the board ({_why(e)})", sign_in)
    if board is None:
        add("account", "The Mandately account", "skipped", "needs Multica")
        add("daemon", "The daemon", "skipped", "needs Multica")
    else:
        try:
            role = board.role()
        except (HttpError, TransportError) as e:
            role, why = None, _why(e)
        else:
            why = "the board did not say"
        if role in ("owner", "admin"):
            add("account", "The Mandately account", "ok", f"{'an admin' if role == 'admin' else 'the owner'} of the "
                "workspace")
        elif role == "member":
            add("account", "The Mandately account", "note", "a member of the workspace: mand agents push cannot "
                "make agents or add Mandately's server, and who holds a skill waits for an admin's push",
                "Make it an admin of the workspace, as the install guide recommends.")
        else:
            add("account", "The Mandately account", "unread", f"its role could not be read ({why})",
                "Run multica workspace member list and check that the Mandately account is an admin.",
                command="multica workspace member list")
        try:
            runtimes = board.runtimes()
        except (HttpError, TransportError) as e:
            runtimes = None
            add("daemon", "The daemon", "unread", f"the runtimes could not be read ({_why(e)})",
                "Run multica runtime list and check that a Claude Code runtime is online.", command="multica runtime list")
        if runtimes is not None:
            online = [r for r in runtimes if r["status"] == "online"]
            claude = [r for r in online if r["provider"] == "claude"]
            other = sorted({r.get("multica") for r in claude if r.get("multica") not in ("", None, MULTICA_TESTED)})
            if claude and other:
                add("daemon", "The daemon", "note", f"{len(claude)} Claude Code runtime{'s' * (len(claude) > 1)} "
                    f"online: {', '.join(r['name'] for r in claude)}, on Multica {', '.join(other)}",
                    f"The install guide is tested with Multica {MULTICA_TESTED}. If a step works differently, "
                    f"install {MULTICA_TESTED} as Multica's guide says.")
            elif claude:
                add("daemon", "The daemon", "ok", f"{len(claude)} Claude Code runtime{'s' * (len(claude) > 1)} "
                    f"online: {', '.join(r['name'] for r in claude)}")
            elif online:
                add("daemon", "The daemon", "missing", "online, with no runtime for Claude Code",
                    "Install Claude Code on the daemon's machine and sign it in, then run multica daemon restart.")
            else:
                add("daemon", "The daemon", "missing", "no runtime of the workspace is online",
                    "Start the daemon on your server with multica daemon start, signed in as the Mandately account.",
                    command="multica daemon start")

    # --- this machine's daemon: Claude Code signed in, and mand on its PATH ----------------------------------------
    d = env.daemon()
    environ = env.environ_of(int(d["pid"])) if d is not None else {}
    out.append(_signin(d, environ, env))
    if d is None:
        add("path", "mand on the daemon's PATH", "unread", "no daemon runs on this machine",
            "Run mand ready on the daemon's machine, or check there that command -v mand prints a path, then run "
            "multica daemon restart from that shell.", "no_daemon")
    else:
        path = environ.get("PATH")
        found = _on_path("mand", path) if path is not None else None
        if path is None:
            add("path", "mand on the daemon's PATH", "unread", "the daemon's environment could not be read",
                "Check that command -v mand prints a path in the shell that starts the daemon.", command="command -v mand")
        elif found:
            add("path", "mand on the daemon's PATH", "ok", found)
        else:
            add("path", "mand on the daemon's PATH", "missing", "the daemon finds no mand, so your agents' runs "
                "cannot start Mandately's tools", "Run pipx install mandately and pipx ensurepath, open a new "
                "terminal, then run multica daemon restart from it.")
    out.append(_wake(d, environ, (conns.get("board") or {}).get("writes") is True))

    # --- git on this machine: push ------------------------------------------------------------------------------
    has_origin = local.has_origin(root)
    if not has_origin:
        add("push", "Git push access", "missing", "this checkout has no origin",
            "Run mand ready in a clone of the repository that holds your rules.")
    else:
        r = env.run(["git", "-C", str(root), "push", "--dry-run", "--quiet", "origin",
                     "HEAD:refs/heads/mandately/ready-check"])
        if r.returncode == 0:
            add("push", "Git push access", "ok", "git may push to origin")
        else:
            last = ((r.stderr or r.stdout).strip().splitlines() or ["no reason given"])[-1]
            add("push", "Git push access", "missing", f"git could not push to origin ({last})",
                "Sign in as the GitHub account your agents push as, with write access: run gh auth login, then gh "
                "auth setup-git.")

    # --- the rules ----------------------------------------------------------------------------------------------
    if rules is None:
        if "are not on" in rules_error:
            add("rules", "Your rules", "missing", f"not on {local.main_branch(root)} yet",
                "Run mand init, then merge its pull request.")
        else:
            add("rules", "Your rules", "missing", rules_error.rstrip("."), "Fix it by pull request, then run mand "
                "ready again.")
    else:
        add("rules", "Your rules", "ok", f"on {local.main_branch(root)}, version {policy.version[:8]}"
            + (f"; {_writes(local.board_writes(conns))}" if "board" in conns else ""))

    # --- GitHub: the credential the watch uses, the stack's when mand up set one up here (STK-3224) -----------------
    stack = env.stack()
    watch_env = env.watch() if stack else None
    forge, repos, branches = None, [], {}
    writes_on = (conns.get("git") or {}).get("writes") is True
    token_fix = ("Set GITHUB_TOKEN in ~/.config/mandately/env, with read access to contents, pull requests and "
                 "metadata.")
    if rules is None:
        add("github", "The GitHub token", "skipped", "needs your rules, which name the repositories")
    elif "git" not in conns:
        add("github", "The GitHub token", "skipped", "your rules name no repositories")
    elif watch_env is not None and not _git_held(watch_env):
        what, fix, command = _no_git(keys, WATCH, CONNECTIONS_ENV)
        add("github", "The GitHub token", "missing", f"{what}, so every pass fails on GitHub", fix, command=command)
    else:
        try:
            forge = env.build("git", conns["git"], *([{"env": watch_env}] if watch_env is not None else []))
        except (CliError, NotConnected) as e:
            add("github", "The GitHub token", "missing", _why(e), token_fix)
        else:
            repos = list(forge.repos)
            refused, unanswered = [], []
            installed = _installed(forge)
            for repo in repos if not isinstance(installed, Piece) else []:
                try:
                    branches[repo] = forge.access(repo)
                except (HttpError, TransportError) as e:
                    (unanswered if _could_not_answer(e) else refused).append((repo, e))
                except NotConnected as e:
                    installed = Piece("github", "The GitHub token", "missing", _why(e), APP_FIX.format(repo=repo))
                    break
            source, hidden = _source(("GITHUB_TOKEN", "GH_TOKEN"), "the gh sign-in")
            if forge.app is not None:               # the App wins over a token in the shell (adapters/github.py)
                source, hidden = "Mandately's GitHub App", False
            if watch_env is not None:               # the stack's watch reads its own, whatever this shell holds
                source, hidden = ("Mandately's GitHub App, as the stack's watch has it" if forge.app is not None
                                  else "the gh sign-in's token the stack's watch has"
                                  if watch_env.get("MANDATELY_GITHUB_SOURCE") == "gh"
                                  else "the token the stack's watch has"), False
            if isinstance(installed, Piece):
                branches = {}
                out.append(installed)
            elif refused:
                repo, e = refused[0]
                if e.status == 401:
                    add("github", "The GitHub token", "missing", f"GitHub refused {source} (HTTP 401)", token_fix)
                else:
                    add("github", "The GitHub token", "missing", f"{source} cannot read {repo} (HTTP {e.status})",
                        f"Give the token read access to contents, pull requests and metadata in {repo}.")
            elif unanswered:
                repo, e = unanswered[0]
                add("github", "The GitHub token", "unread", f"GitHub did not answer for {repo} ({_why(e)})",
                    f"Check that it answers: run gh api repos/{repo} --jq .full_name, then mand ready again.",
                    command=f"gh api repos/{repo} --jq .full_name")
            elif hidden:
                add("github", "The GitHub token", "note", f"reads {', '.join(repos)} with {source}, not the token "
                    "your jobs read", "Unset GITHUB_TOKEN and GH_TOKEN in this shell, so mand ready checks the token "
                    "in ~/.config/mandately/env.")
            else:
                add("github", "The GitHub token", "ok", f"reads {', '.join(repos)} with {source}")
            if branches:
                out.append(_permissions(forge, conns["git"], next(iter(branches.values())).get("scopes")))
    if out[-1].key != "permissions":
        add("permissions", "The GitHub permissions", "skipped", "needs the GitHub token")

    # --- git on this machine: fetch -----------------------------------------------------------------------------
    if has_origin:
        r = env.run(["git", "-C", str(root), "ls-remote", "--quiet", "origin", "HEAD"])
        if r.returncode == 0:
            add("fetch", "git fetch", "ok", "fetches origin without a prompt")
        else:
            last = ((r.stderr or r.stdout).strip().splitlines() or ["no reason given"])[-1]
            add("fetch", "git fetch", "missing", f"git could not fetch origin ({last})",
                "Give git credentials that work without a prompt: gh auth setup-git, or a deploy key.")
    else:
        add("fetch", "git fetch", "skipped", "this checkout has no origin")

    # --- Mandately's stack, when mand up set one up on this machine ---------------------------------------------
    if stack:
        add("stack", "Mandately's stack", *stack, command=_run_alone(stack[2]))

    # --- the agents and their tools -----------------------------------------------------------------------------
    if rules is None or board is None:
        add("tools", "Mandately's tools on each agent", "skipped", "needs your rules and Multica")
    else:
        out.append(_tools(root, board, (conns.get("board") or {}).get("writes") is True))
    if rules is None or not offers(board, "agents"):
        add("repos", "Your repositories in Multica", "skipped", "needs your rules and Multica")
    elif not (conns.get("git") or {}).get("repos"):
        add("repos", "Your repositories in Multica", "skipped", "your rules name no repositories")
    else:
        out.append(_repos(board, conns["git"], (conns.get("board") or {}).get("writes") is True))

    # --- the schedule: on a stack server, the stack runs the watch and the schedule the other jobs -----------------
    how, problem, fix = env.installed(root)
    watch = "" if not stack else ("; the stack runs the watch" if stack[0] == "ok" else
                                  "; the watch is the stack's, and the line Mandately's stack says what it lacks")
    if how and not problem:
        add("schedule", "The schedule", "ok", {"systemd": "systemd timers for this checkout, running",
                                               "hatchet": "the Hatchet worker's systemd service for this checkout, "
                                                          "running"}.get(
            how, "mand schedule in the tmux session mandately, for this checkout") + watch)
    elif problem:
        add("schedule", "The schedule", "missing", problem, fix, command=_run_alone(fix))
    elif (ran := _ledger_runs(rules, state, now, policy))[0] in ("ok", "missing"):
        add("schedule", "The schedule", ran[0], ran[1] + watch, "" if ran[0] == "ok" else LATE_JOBS)
    elif stack:
        add("schedule", "The schedule", "missing", f"nothing runs your other jobs on this machine{ran[1]}{watch}",
            "Run mand schedule install. It runs the other jobs, and leaves the watch to the stack.",
            command="mand schedule install")
    else:
        last = _last_watch(state)
        if last and now - last <= WATCH_RECENT:
            add("schedule", "The schedule", "ok", f"the watch ran at {last.astimezone():%H:%M}")
        else:
            add("schedule", "The schedule", "missing", "nothing runs your jobs on this machine"
                + (f": the watch last ran {last.astimezone():%d %B %H:%M}" if last else "") + ran[1],
                "Run mand schedule install. If your server stack runs them, run mand ready there.",
                command="mand schedule install")

    # --- a project block still under its old heading (STK-3055): it reads the same, and the note says how to rename it
    old = _old_headings(state)
    if old:
        add("blocks", "Project blocks", "note", f"{_and(old)} {'heads its' if len(old) == 1 else 'head their'} block "
            "## Initiative, the heading before projects. It reads the same as ## Outcomes",
            "In each project's description on your board, rename the heading to ## Outcomes. Nothing else changes.")

    # --- the team chat, when your rules name one: the watch and the schedule's `notices` job push to it --------------
    if "notify" in conns:
        out.append(_chat(conns, env.build, watch_env, keys))

    # --- the cloud test boxes start in, when your rules name one: the watch's Minter starts them (STK-3224) -----------
    if "cloud" in conns:
        out.append(_cloud(conns["cloud"], watch_env, keys))

    # --- every key keys.yml says a service of the stack holds, in that service's env file (STK-3321) --------------------
    if watch_env is not None and keys is not None:
        out.append(_held(conns, keys, watch_env, env.held(), env.settings()))

    # --- zones ----------------------------------------------------------------------------------------------------
    if rules is None:
        add("zones", "Zones", "skipped", "needs your rules")
    else:
        from mandately.core.policy import PolicyError
        from mandately.runner import zones
        try:
            named = zones.load(rules)
        except PolicyError as e:
            add("zones", "Zones", "missing", f"zones.yml has a mistake ({e})", "Fix it by pull request.")
        else:
            if named:
                add("zones", "Zones", "ok", f"{len(named)} zone{'s' * (len(named) > 1)}: "
                    + ", ".join(z.name for z in named))
            else:
                add("zones", "Zones", "note", "your rules name no zones, so the isolation check has nothing to "
                    "check yet", BY_HAND_ZONES + " Read rules/zones in the docs.")

    # --- once the rules are on: commit statuses and branch protection --------------------------------------------
    if forge is None or not branches:
        add("statuses", "Commit statuses", "skipped", "needs the GitHub token")
        add("protection", "Branch protection", "skipped", "needs the GitHub token")
    elif not writes_on:
        add("statuses", "Commit statuses", "later", "needed once your rules are on, to post the merge check")
        add("protection", "Branch protection", "later", f"needed once your rules are on: main requires "
            f"{forge.check_context}")
    else:
        may = [r for r, a in branches.items() if a["statuses"] is False]
        unknown = [r for r, a in branches.items() if a["statuses"] is None]
        if may and forge.app is not None:
            add("statuses", "Commit statuses", "missing", f"the App may not post check runs in {may[0]}, which is how "
                "it posts the merge check", "On GitHub, open the App's settings, set Checks: Read and write, then "
                "accept the new permission on its installation.")
        elif may:
            add("statuses", "Commit statuses", "missing", f"the token may not post them in {may[0]}",
                "Give the token read and write access to commit statuses.")
        elif unknown and forge.app is not None:
            add("statuses", "Commit statuses", "unread", "GitHub shows no permissions for a GitHub App, which posts "
                "the merge check as a check run", "On GitHub, open the App's settings and check Checks: Read and "
                "write, and Commit statuses: Read and write.")
        elif unknown:
            add("statuses", "Commit statuses", "unread", "GitHub shows no permissions for this kind of token",
                "On GitHub, open the token in Settings, Developer settings, and check Commit statuses: Read and "
                "write.")
        else:
            add("statuses", "Commit statuses", "ok", "the App may post the merge check as a check run"
                if forge.app is not None else "the token may post the merge check")
        lacking, unread, unpinned, others = [], [], [], {}
        for repo, a in branches.items():
            try:
                req = forge.required_sources(repo, a["branch"])
                how = forge.merge_check_required(repo, a["branch"], req) if req is not None else None
            except (HttpError, TransportError, NotConnected):
                req = how = None
            if req is None:
                unread.append((repo, a["branch"]))
                continue
            if how == "no":
                lacking.append((repo, a["branch"]))
                continue
            if how == "any":            # required, but any account that may write to it can post it (STK-3166)
                unpinned.append((repo, a["branch"]))
            if set(req) - {forge.check_context}:
                others[repo] = sorted(set(req) - {forge.check_context})
        blind, unseen = [], {}  # main requires more checks than the merge check, and the token may not read them
        for repo, names in others.items():       # (STK-3019), or sees them nowhere: another app's check runs
            try:
                missed = forge.unseen_checks(repo, names)
            except PermissionError:
                blind.append(repo)
            except (HttpError, TransportError):
                pass
            else:
                if missed:
                    unseen[repo] = missed
        if lacking:
            repo, branch = lacking[0]
            add("protection", "Branch protection", "missing", f"{repo} lets a change merge to {branch} without "
                f"{forge.check_context}", f"On your stack's page, an owner opens Integrations, Merge check, and "
                f"presses Require it on main. Or in {repo}'s settings on GitHub, add a branch protection rule for "
                f"{branch} that requires {forge.check_context}"
                + (", with Mandately's GitHub App as its source" if forge.app is not None else "")
                + ". Only a repository admin can.", "unprotected")
        elif unpinned and forge.app is not None:
            repo, branch = unpinned[0]
            add("protection", "Branch protection", "missing", f"main in {repo} requires {forge.check_context} from "
                "any account that may write to it, so an agent's push account can post it", "On your stack's page, "
                "an owner opens Integrations, Merge check, and presses Require it on main again: it names Mandately's "
                f"GitHub App as the source. Or in {repo}'s settings on GitHub, set the source of "
                f"{forge.check_context} to Mandately's App. Only a repository admin can.", "unpinned")
        elif unread:
            repo, branch = unread[0]
            add("protection", "Branch protection", "unread", f"the token may not read the branch protection of "
                f"{repo}", f"As a repository admin, run gh api repos/{repo}/branches/{branch}/protection "
                f"--jq .required_status_checks.contexts and check that it lists {forge.check_context}.",
                command=f"gh api repos/{repo}/branches/{branch}/protection --jq .required_status_checks.contexts")
        elif blind:
            add("protection", "Branch protection", "missing", f"main in {blind[0]} requires "
                f"{', '.join(others[blind[0]])} besides {forge.check_context}, and the token may not read "
                f"{'it' if len(others[blind[0]]) == 1 else 'them'}", "Give the token read access to actions.")
        elif unseen:
            repo, names = next(iter(unseen.items()))
            add("protection", "Branch protection", "note", f"main in {repo} requires {', '.join(names)}, which the "
                f"token finds in no commit status and no GitHub Actions job: the merge check never sees "
                f"{'it' if len(names) == 1 else 'them'} red", "A check another app posts as a check run is read with a "
                "GitHub App's token only. Read rules/connections in the docs.")
        elif unpinned:
            add("protection", "Branch protection", "note", f"main requires {forge.check_context}, and any account "
                "that may write to your repository can post it, an agent's push account too", "A requirement can "
                "name a GitHub App as the source, never a token. Give Mandately a GitHub App, and main requires the "
                "check from it. Read Require the check from Mandately's App in the install guide.", "unpinned")
        else:
            also = sorted({c for cs in others.values() for c in cs})
            add("protection", "Branch protection", "ok", f"main requires {forge.check_context} from Mandately's "
                "GitHub App" + (f", and the token reads {', '.join(also)}" if also else ""))
    return out


def _wake(d: dict | None, environ: dict, on: bool) -> Piece:
    """The wake hook in the Claude Code settings of the user that runs this machine's daemon (cli/wake.py): Mandately's
    server adds it in the agents' first run, so it is missing only where that could not write, or no run started yet."""
    from mandately.cli import wake
    from mandately.cli.local import CliError
    label = "The wake hook"
    if d is None:
        return Piece("wake", label, "unread", "no daemon runs on this machine", "Run mand ready on the daemon's "
                     "machine, or run mand wake check there as the user that runs the daemon.", "no_daemon")
    path = wake.settings_path(environ)
    managed = wake.managed_only()
    if managed is not None:                     # a user's hook never loads here: the managed file's is the one
        path = managed
    try:
        there = wake.installed(path)
        idle = wake.idle(path, environ) if there else None
    except CliError as e:
        return Piece("wake", label, "missing", _why(e), "Fix that file, then run mand wake install as the user that "
                     "runs the daemon.")
    if idle:
        return Piece("wake", label, "missing", f"in {path}, and does nothing: {idle}",
                     "Run mand wake install as the user that runs the daemon, with mand on the PATH. It writes the "
                     "path of mand into the hook.", command="mand wake install")
    if there:
        return Piece("wake", label, "ok", f"in {path}")
    if managed is not None:
        return Piece("wake", label, "missing", f"not in {managed}, which allows managed hooks only, so no other hook "
                     "loads", "Put the entry mand wake install --print prints in that file.")
    fix = ("Mandately's server adds it in your agents' next run. To add it now, run mand wake install as the user that "
           "runs the daemon.")
    if not on:
        return Piece("wake", label, "later", f"not in {path} yet; it ends a run a person's word woke once your rules "
                     "are on", fix, command="mand wake install")
    return Piece("wake", label, "missing", f"not in {path}, so a run a person's word wakes spends a turn on it", fix,
                 command="mand wake install")


def _writes(w) -> str:
    """Which of the board's writes connections.yml turns on (core.policy `Writes`), as the rules piece says it."""
    from mandately.core.policy import WRITES

    def names(keys: tuple[str, ...]) -> str:
        return keys[0] if len(keys) == 1 else ", ".join(keys[:-1]) + " and " + keys[-1]
    if w.all:
        return "the board's writes are on"
    if not w.any:
        return "the board's writes are off, the watch week"
    return f"the board's writes on: {names(w.on)}; off: {names(tuple(k for k in WRITES if k not in w.on))}"


def _tools(root: Path, board, writes_on: bool) -> Piece:
    """Each agent in `.mandately/agents/` on main: on the board, with Mandately's server."""
    from mandately.adapters.http import HttpError, TransportError
    from mandately.cli import mcp
    from mandately.cli.local import CliError
    from mandately.core import agents
    from mandately.core.policy import PolicyError
    label = "Mandately's tools on each agent"
    fix = ("Run mand agents push." if writes_on else "Your rules are not on yet: make each agent in Multica, and give "
           "it Mandately's server by hand, as the agents guide says.")
    try:
        defs = agents.load({p: t for p, (t, _) in local.agent_files(root, False).items()})
    except (CliError, PolicyError) as e:
        return Piece("tools", label, "missing", f"the agent files have a mistake ({_why(e)})", "Fix it by pull "
                     "request.")
    if not defs:
        return Piece("tools", label, "note", "your rules define no agents in .mandately/agents/",
                     "Add a file for each agent by pull request, then run mand agents push.")
    try:
        live = {a["name"].lower(): a for a in board.agents() if a.get("name")}
        server = mcp.library_server(board)
        lacking = []
        for d in defs:
            a = live.get(d.name.lower())
            if a is None:
                lacking.append(f"{d.name} is not on the board")
            elif server is not None and (server["id"] is None or server["id"] not in board.agent_mcp_servers(a["id"])):
                lacking.append(f"{d.name} has none")
    except (HttpError, TransportError) as e:
        return Piece("tools", label, "unread", f"the agents could not be read ({_why(e)})", BY_HAND_TOOLS)
    if lacking:
        return Piece("tools", label, "missing", ", ".join(lacking), fix, command="mand agents push" if writes_on else "")
    detail = ", ".join(d.name for d in defs) + (" have them" if len(defs) > 1 else " has them")
    if server is None:
        return Piece("tools", label, "unread", "this Multica shows no MCP library", BY_HAND_TOOLS)
    return Piece("tools", label, "ok", detail)


def _repos(board, git: dict, writes_on: bool) -> Piece:
    """Each repository of your rules in the workspace's registry: a run starts in a checkout of one, and in an empty
    folder without (STK-3019)."""
    from mandately.adapters.http import HttpError, TransportError
    from mandately.adapters.multica import same_repository
    label = "Your repositories in Multica"
    try:
        have = board.repositories()
    except (HttpError, TransportError) as e:
        return Piece("repos", label, "unread", f"the workspace's repositories could not be read ({_why(e)})",
                     "Run multica repo list and check that it lists each repository your rules name.",
                     command="multica repo list")
    urls = local.repository_urls(git)
    lacking = [(repo, url) for repo, url in urls.items() if not any(same_repository(url, h) for h in have)]
    if lacking:
        by_hand = "multica repo add " + " ".join(url for _, url in lacking)
        return Piece("repos", label, "missing", f"{', '.join(r for r, _ in lacking)} "
                     f"{'is' if len(lacking) == 1 else 'are'} not registered with the workspace, so your agents' runs "
                     "start without a checkout", (f"Run mand agents push, or run {by_hand} as a workspace admin."
                                                 if writes_on else f"As a workspace admin, run {by_hand}."),
                     command="mand agents push" if writes_on else by_hand)
    return Piece("repos", label, "ok", f"{', '.join(urls)} registered with the workspace")


APP_FIX = ("On GitHub, open the settings of the account that installed Mandately's GitHub App, and press Configure "
           "beside it. Add {repo} under Repository access: the App reads every repository your rules name through "
           "that one installation.")


def _installed(forge) -> Piece | None:
    """With a GitHub App: a missing piece when its installation does not cover a repository the rules name, which
    GitHub answers with a 404 on every pass (STK-3212: `mand ready` said it read both, with the host's own token,
    while the stack's App was not installed on one). None with a token, when it covers them all, or when GitHub did
    not list them: the reads after it then speak for each repository."""
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    label = "The GitHub token"
    if forge.app is None:
        return None
    try:
        covered = forge.installed()
    except NotConnected as e:              # its token: an App installed on none of them, or a key openssl cannot use
        return Piece("github", label, "missing", _why(e), APP_FIX.format(repo=forge.repos[0]))
    except (HttpError, TransportError):
        return None
    lacking = [r for r in forge.repos if r.lower() not in (covered or set())]
    if not lacking:
        return None
    return Piece("github", label, "missing", f"Mandately's GitHub App is not installed on {_and(lacking)}, so the "
                 f"watch cannot read {'it' if len(lacking) == 1 else 'them'}", APP_FIX.format(repo=_and(lacking)))


def _permissions(forge, git: dict, scopes: list[str] | None) -> Piece:
    """Each permission the git connection declares for its calls (adapters/needs.py, github.NEEDS), checked against the
    credential it read with: an App's installation token as GitHub gave it, a classic token's scopes. A fine-grained
    token shows none, so it is unread, with the list to check by hand, never ok (STK-3224)."""
    from mandately.adapters import needs
    label = "The GitHub permissions"
    if forge.app is not None:
        need = needs.permissions("github", git, "app")
        granted = forge.app.permissions
        if not isinstance(granted, dict):
            return Piece("permissions", label, "unread", "GitHub gave the App's token without its permissions",
                         f"On GitHub, open the App's settings and check {_and([needs.setting(*p) for p in need.items()])}.")
        gap = needs.lacking(need, granted)
        if gap:
            many = len(gap) > 1
            return Piece("permissions", label, "missing", f"Mandately's GitHub App lacks "
                         f"{_and([needs.label(*p) for p in gap.items()])}, which the git connection uses, so each "
                         f"read or write that needs {'them' if many else 'it'} fails",
                         f"On GitHub, open the App's settings, set {_and([needs.setting(*p) for p in gap.items()])}, "
                         f"then accept the new permission{'s' * many} on its installation.")
        return Piece("permissions", label, "ok", f"the App holds each permission the git connection uses: "
                     f"{_and([needs.label(*p) for p in need.items()])}")
    need = needs.permissions("github", git, "token")
    if scopes is not None and "repo" in scopes:
        return Piece("permissions", label, "ok", "a classic token with the repo scope, which holds each permission "
                     "the git connection uses")
    what = ("GitHub shows this token's scopes, " + (", ".join(scopes) or "none") + ", and not the repo scope"
            if scopes is not None else "GitHub does not show a fine-grained token's permissions")
    return Piece("permissions", label, "unread", what, f"On GitHub, open the token in Settings, Developer settings, "
                 f"and check it has {_and([needs.setting(*p) for p in need.items()])}.")


def _lacks(kind: str, section: dict, place: dict, stack: bool) -> list[tuple[str, str]]:
    """What the connection `kind` declares (adapters/needs.py) that `place` lacks, as (the variable, what is missing):
    each variable it holds no value for, and each file the path it names is not. In the stack (`stack`), a file is there
    only where a variable names it, as compose mounts it; the watch's own home holds none."""
    from mandately.adapters import needs
    place = needs.kind_env(kind, place)         # the stack holds a connection's own as MANDATELY_<KIND>_<NAME> (STK-3225)
    out = []
    for n in needs.applying(kind, section):
        if isinstance(n, needs.Variable):
            name = needs.variable(n, section)
            if not any(str(place.get(k) or "").strip() for k in (name, *n.also)):
                out.append((name, name))
        elif isinstance(n, needs.File):
            named = str(place.get(n.variable) or "").strip()
            if stack and not named:
                out.append((n.variable, f"{n.variable}, the path of {Path(n.default).name}"))
                continue
            path = Path(named or n.default).expanduser()
            if not path.is_file():
                out.append((n.variable, str(path)))
            elif n.pair and not path.with_name(path.name + n.pair).is_file():
                out.append((n.variable, str(path) + n.pair))
    return out


def _rows(lacking: list[tuple[str, str]], keys, stack: bool, where: str = "") -> list[str]:
    """Each missing key by its row in the keys' registry (STK-3321): `keys.yml: NAME held_by stack:mandately: missing
    from connections.env`, the stack's watch's env file (or `where`, another service's), or from the tokens file the
    watch on this machine reads; a file by its path. A key the team's keys.yml has no row for is the watch's while the
    team names no holders. A holder outside the stack and the zones (`outside:<holder>`) carries nothing and is not
    named."""
    from mandately.cli import up
    from mandately.evidence import rotation
    where = where or (up.CONNECTIONS_ENV if stack else "~/.config/mandately/env")
    out = []
    for name, shown in lacking:
        row = keys.row(name) if keys is not None else None
        held = ", ".join(rotation.carried(row)) if row is not None and rotation.carried(row) else f"stack:{up.WATCH}"
        out.append(f"keys.yml: {name} held_by {held}: " + (f"missing from {where}" if stack or shown == name else
                                                            f"{shown} is not a file on this machine"))
    return out


def _stack_fix(lacking: list[tuple[str, str]], keys=None) -> str:
    """How the stack's watch gets what it lacks: mand up carries every key a row says the watch holds, from the tokens
    file (STK-3321, cli/up.py `carry`); a key whose row names other holders first needs the watch among them."""
    from mandately.cli import up
    names = [name for name, _ in lacking]
    elsewhere = [n for n in names if keys is not None and keys.row(n) is not None
                 and f"stack:{up.WATCH}" not in keys.row(n).held_by]
    fix = (f"Put {_and(names)} in ~/.config/mandately/env, then run mand up again in a checkout of your rules: it "
           f"gives {'it' if len(names) == 1 else 'them'} to the stack's watch.")
    if elsewhere:
        fix = (f"Add stack:{up.WATCH} to the holders of {_and(elsewhere)} in keys.yml by pull request. " + fix)
    return fix


GIT_ROWS = ("GITHUB_TOKEN", "MANDATELY_GITHUB_APP_ID")      # the git connection's credential: its token, or its App
GIT_KEYS = (*GIT_ROWS, "GH_TOKEN", "MANDATELY_GITHUB_APP_KEY", "MANDATELY_GITHUB_APP_INSTALLATION")


def _git_held(place: dict) -> bool:
    """Whether `place` (a service's environment) holds the git connection's credential: the App or a token."""
    return any(place.get(k) for k in (*GIT_ROWS, "GH_TOKEN"))


def _no_git(keys, service: str, where: str) -> tuple[str, str, str]:
    """(the clause, its fix, its command) for a service of the stack that holds neither the git connection's token nor
    its App, in its env file `where`: both rows named, as either serves (STK-3321). The command is mand up's, unless
    keys.yml needs a pull request first."""
    from mandately.cli import up
    who = "the stack's watch" if service == up.WATCH else f"the stack's {service}"
    fix = (f"Run mand up again in a checkout of your rules: it gives {who} the App or the token in "
           "~/.config/mandately/env, else your gh sign-in's.")
    command = "mand up"
    if keys is not None and not any(keys.row(k) is not None and f"stack:{service}" in keys.row(k).held_by
                                    for k in GIT_ROWS):
        fix, command = f"Add stack:{service} to the holders of GITHUB_TOKEN in keys.yml by pull request. " + fix, ""
    return f"{who} has neither {' nor '.join(_rows([(k, k) for k in GIT_ROWS], keys, True, where))}", fix, command


def _made(settings: dict | None) -> tuple[str, str, str] | None:
    """(the clause, its fix, its command) for the keys the stack makes (the default pack's rows with `made`, STK-3860) that its .env
    (`settings`) lacks, each named by its row; None when it holds them all or there is no stack. A key Postgres holds is
    never made again: its database keeps the old one, so the fix is the .env it was made with (cli/up.py `passwords`)."""
    from mandately.cli import up
    from mandately.evidence import rotation
    if settings is None:
        return None
    lacking = [k for k in rotation.made() if not str(settings.get(k.name) or "").strip()]
    if not lacking:
        return None
    rows = [f"keys.yml: {k.name} held_by {', '.join(k.held_by)}: missing from .env" for k in lacking]
    kept = [k.name for k in lacking if up.DATABASE in k.held_by]
    fix = (f"Put back the .env the stack was made with, which holds {_and(kept)}, then run mand up again. A new password "
           "would lock the stack out of its own data, so mand up makes none while its database is there."
           if kept else f"Run mand up again: it makes {_and([k.name for k in lacking])} into the stack's .env.")
    return f"the stack's .env lacks {_and(rows)}", fix, "" if kept else "mand up"


def _held(conns: dict, keys, watch_env: dict, held: dict | None, settings: dict | None = None) -> Piece:
    """Each key keys.yml says a service of the stack holds (`stack:<service>`), against that service's env file as this
    server holds it (`held`, cli/up.py `held_environ`; the watch's as `watch_env` reads it), a missing one named by its
    row (`_rows`) with its fix (STK-3321). A row is needed:
    - the git connection's credential, when the rules name repositories: the App or the token, both rows named only when
      both are missing. The watch's is the GitHub piece's;
    - a variable or file a connection declares (adapters/needs.py): when a connection the rules turn on needs it, read as
      that connection reads it (needs.kind_env). The watch's for the cloud and the chat are those pieces';
    - a key no connection declares, such as a datasource's password: always.
    The stack's own that may be unset (Mandately's own GitHub token, the zones' clones, the doctor's own GitHub key,
    core.doctor KEY, without which it pushes nothing; the Multica token, which the Multica piece checks) are not needed
    here. A key the stack makes (the default pack's rows with `made`, STK-3860) is
    needed in the stack's .env (`settings`), never in an env file (`_made`)."""
    from mandately.adapters import needs
    from mandately.cli import local, up
    from mandately.core import doctor
    declared = {n.name if isinstance(n, needs.Variable) else n.variable for k in needs.kinds() for n in needs.of(k)
                if isinstance(n, (needs.Variable, needs.File))}
    prefixes = tuple(n.prefix for k in needs.kinds() for n in needs.of(k) if isinstance(n, needs.Variable) and n.prefix)
    places = {up.WATCH: (up.CONNECTIONS_ENV, watch_env), **{s: v for s, v in (held or {}).items() if s != up.WATCH}}
    said, fixes, commands = [], [], []
    for service, (where, place) in places.items():
        rows = {k.name for k in keys.held(f"stack:{service}") if k.made is None}
        if "git" in conns and service != up.WATCH and rows & set(GIT_ROWS) and not _git_held(place):
            clause, fix, command = _no_git(keys, service, where)
            said.append(clause)
            fixes.append(fix)
            commands.append(command)
        lacking: list[tuple[str, str]] = []
        for kind, section in local.connection_sections(conns):
            if not (service == up.WATCH and any(section is conns.get(s) for s in ("cloud", "notify"))):
                lacking += [x for x in _lacks(kind, section, place, True) if x[0] in rows and x not in lacking]
        lacking += [(v, v) for v in sorted(rows - set(GIT_KEYS) - needs.own() - {up.OWN, doctor.KEY} - declared)
                    if not (prefixes and v.startswith(prefixes)) and not str(place.get(v) or "").strip()]
        if lacking:
            who = "the stack's watch" if service == up.WATCH else f"the stack's {service}"
            said.append(f"{who} lacks {_and(_rows(lacking, keys, True, where))}")
            fixes.append(f"Put {_and([v for v, _ in lacking])} in ~/.config/mandately/env, then run mand up again in "
                         f"a checkout of your rules: it writes each into {where}.")
            commands.append("")
    made = _made(settings)
    if made:
        said.append(made[0])
        fixes.append(made[1])
        commands.append(made[2])
    if said:
        return Piece("keys", "The stack's keys", "missing", "; ".join(said), " ".join(fixes),
                     command=commands[0] if len(commands) == 1 else "")
    return Piece("keys", "The stack's keys", "ok", "each service of the stack holds the keys keys.yml gives it")


def _cloud(section: dict, watch_env: dict | None, keys=None) -> Piece:
    """The cloud connections.yml's `cloud` names: each variable and file it declares (its keys and the box key), where
    the watch runs, whose Minter starts the test boxes: the stack's watch when mand up set one up here, else this
    machine. Each missing one is named by its keys.yml row (`_rows`). It starts nothing."""
    label = "The test boxes' cloud"
    kind = str(section.get("kind") or "")
    place = os.environ if watch_env is None else watch_env
    lacking = _lacks(kind, section, place, watch_env is not None)
    where = "this machine" if watch_env is None else "the stack's watch"
    if lacking:
        command = ""
        if watch_env is not None:
            fix = _stack_fix(lacking, keys)
        else:
            names = [name for name, shown in lacking if name == shown]
            files = [shown for name, shown in lacking if name != shown]
            fix = " ".join(([f"Set {_and(names)} in ~/.config/mandately/env, where the watch reads "
                             f"{'it' if len(names) == 1 else 'them'}."] if names else [])
                           + ([f"Make the box key with ssh-keygen -t ed25519 -N '' -f {files[0].removesuffix('.pub')}."]
                              if files else []))
            if files and not names:
                command = f"ssh-keygen -t ed25519 -N '' -f {files[0].removesuffix('.pub')}"
        return Piece("cloud", label, "missing", f"{kind}: {where} lacks {_and(_rows(lacking, keys, watch_env is not None))}"
                     ", so the watch starts no test box", fix, command=command)
    detail = f"{kind}, with its keys and the box key on {where}"
    if section.get("writes") is not True:
        return Piece("cloud", label, "later", f"{detail}; it starts boxes once its `writes` is true")
    return Piece("cloud", label, "ok", detail)


def _chat(conns: dict, build: Callable, watch_env: dict | None = None, keys=None) -> Piece:
    """The team chat connections.yml's `notify` names: its rules read, and its webhook's address found on this machine,
    and in the stack's watch when mand up set one up here (STK-3224), a missing one named by its keys.yml row. It pushes
    nothing, as a push reaches the people in the chat."""
    from mandately.adapters.http import NotConnected
    from mandately.cli import local
    from mandately.cli.local import CliError
    label = "The team chat"
    cfg = conns.get("notify") or {}
    lacking = _lacks(str(cfg.get("kind") or ""), cfg, watch_env, True) if watch_env is not None else []
    if lacking:
        return Piece("chat", label, "missing", f"the stack's watch lacks {_and(_rows(lacking, keys, True))}, so it "
                     "pushes nothing to your chat", _stack_fix(lacking, keys))
    try:
        [chat], _ = local.connect_notify(conns, build)
    except (CliError, NotConnected) as e:
        if str(e).startswith(local.CONNECTIONS):
            return Piece("chat", label, "missing", _why(e), "Fix it by pull request, then run mand ready again.")
        return Piece("chat", label, "missing", _why(e), "Put the webhook's address in ~/.config/mandately/env, where "
                     "your jobs read it, then run mand ready again.")
    where = f"{chat.name}, with the webhook's address in {chat.variable}" if getattr(chat, "variable", "") \
        else chat.name
    if chat.writes is not True:
        return Piece("chat", label, "later", f"{where}; it pushes once its `writes` is true")
    return Piece("chat", label, "ok", where)


def _ledger_runs(rules: Path | None, state: Path, now: datetime, policy=None) -> tuple[str, str]:
    """The schedule read from the jobs' last runs on this machine's ledger, for a machine where nothing found here runs
    them (the stack's container, whose jobs a scheduler on the host runs; a host whose jobs run elsewhere), STK-3217.
    Each runnable job but the stack's own (core.schedule `watched`) counts, and is late or failed as `mand health`
    says it (core.health `failed_jobs`, in `policy`'s time zone): before STK-3765 this read its own rule, within two
    cadences and failed runs on time, so the two could disagree on one schedule.

    (state, detail): ok or missing with the line; ("", "") without rules, without a ledger, or with no runnable job's
    run on it (a fresh checkout), so the reading before this one stands; ("", clause) when the ledger does not open,
    the clause saying the schedule is not known from it, for the line that reading gives."""
    from mandately.cli import local
    from mandately.cli import schedule as schedule_cli
    from mandately.core import health, queue, schedule
    if rules is None:
        return "", ""
    try:
        jobs = schedule.watched(schedule.load(rules))
    except Exception:  # noqa: BLE001 - a schedule.yml with a mistake: the rules line names it
        return "", ""
    try:
        if not local.has_ledger(state):
            return "", ""
        led = local.open_ledger(state)
        try:
            runs = queue.runs(led)
            found = health.failed_jobs(led, now, jobs, schedule.limits_of(jobs).silent, getattr(policy, "tz", None))
        finally:
            _close(led)
    except Exception as e:  # noqa: BLE001 - an old, locked or unreachable ledger: the schedule is not known from it
        return "", f"; the jobs' last runs are not known from the ledger, which did not open ({_why(e)})"
    counted = queue.runnable(jobs)
    if not any(j.name in runs for j in counted):
        return "", ""
    late = [f"{j['job']} ({schedule_cli._last(runs.get(j['job']))})" for j in (found.data["jobs"] if found else [])]
    said = f"the jobs' last runs on the ledger: {len(counted) - len(late)} of {len(counted)} ran on time"
    return ("missing", f"{said}; late or failed: {', '.join(late)}") if late else ("ok", said)


def _last_watch(state: Path) -> datetime | None:
    """When the watch job last finished on this machine's ledger, or None."""
    from mandately.cli import local
    from mandately.core import queue
    try:
        if not local.has_ledger(state):
            return None
        led = local.open_ledger(state)
        try:
            run = queue.runs(led).get("watch")
        finally:
            led.db.close()
    except Exception:  # noqa: BLE001 - an old, locked or unreachable ledger: the schedule is not known from it
        return None
    return run.finished if run is not None and run.state == "done" else None


def _old_headings(state: Path) -> list[str]:
    """The projects whose block the watch last read under `## Initiative` (core.checks `old_heading`), from this
    machine's ledger; [] without one, or when it does not open."""
    from mandately.cli import local
    from mandately.core import checks
    try:
        if not local.has_ledger(state):
            return []
        led = local.open_ledger(state)
        try:
            return checks.old_heading(led)
        finally:
            led.close() if hasattr(led, "close") else led.db.close()
    except Exception:  # noqa: BLE001 - an old, locked or unreachable ledger: nothing to say from it
        return []


# --- the record: each machine's last check, for the stack's page (STK-3076) ----------------------------------------
MARK = "ready:"             # a ledger mark per machine, `ready:<machine>`: its last check, as JSON


def record(led, pieces: list[Piece], where: str, at: datetime, by: str | None = None, part: str = "") -> None:
    """Keep the check `where` ran at `at` (by a person, from the page) as that machine's last, replacing its one before.
    A `part` (`signin`) is a check of some pieces only, kept beside the machine's last whole check rather than over it.
    A mark, never a row: no report counts it. core/rerun.py `PROOF` reads the same marks."""
    d = {"at": at.astimezone(timezone.utc).isoformat(), "where": where, "by": by,
         "pieces": [asdict(p) for p in pieces]}
    led.set_mark(f"{MARK}{where}" + (f"#{part}" if part else ""), json.dumps({**d, "part": part} if part else d))


def readings(led) -> list[dict]:
    """Each machine's last check, newest first: {at, where, by, pieces}. A mark that does not read as one is left out."""
    out = []
    for value in led.marks(MARK).values():
        try:
            d = json.loads(value)
        except ValueError:
            continue
        if isinstance(d, dict) and isinstance(d.get("pieces"), list) and isinstance(d.get("at"), str):
            out.append(d)
    return sorted(out, key=lambda d: d["at"], reverse=True)


def _keep(state: Path, pieces: list[Piece]) -> dict:
    """The check, kept on this machine's ledger for the stack's page, and whether it was: {kept, reason, where, line}.
    `reason` is `shared` (kept on the ledger at $MANDATELY_LEDGER_URL, the stack's), `local` (kept on the SQLite file,
    which the stack does not read), `no_ledger` or `ledger_error`; `line` says it, with the way to have it kept, and
    never a secret. A ledger that cannot be opened changes nothing the check says."""
    import socket
    from mandately.cli import local
    from mandately.evidence import redact
    where = socket.gethostname()
    to_stack = "set MANDATELY_LEDGER_URL to your stack's ledger, then run mand ready again"

    def failed(e: Exception, what: str) -> dict:
        return {"kept": False, "reason": "ledger_error", "where": where,
                "line": f"Not kept for your stack's page: {what} ({redact.text(_why(e))[0]})."}
    try:
        if not local.has_ledger(state):
            return {"kept": False, "reason": "no_ledger", "where": where,
                    "line": f"Not kept for your stack's page: this machine has no ledger. To keep it, {to_stack}."}
        led = local.open_ledger(state)
    except Exception as e:  # noqa: BLE001 - an unreachable or older ledger: the check stands, and the line says why
        return failed(e, "the ledger did not open")
    try:
        record(led, pieces, where, datetime.now(timezone.utc))
    except Exception as e:  # noqa: BLE001 - the same
        return failed(e, "the ledger did not keep it")
    finally:
        close = getattr(led, "close", None) or getattr(getattr(led, "db", None), "close", None)
        if close is not None:
            close()
    if local.ledger_url():
        return {"kept": True, "reason": "shared", "where": where,
                "line": f"Kept for your stack's page, as {where}'s check."}
    return {"kept": False, "reason": "local", "where": where,
            "line": f"Kept on this machine's ledger only, which your stack's page does not read. To show it there, "
                    f"{to_stack}."}


def text(pieces: list[Piece]) -> str:
    width = max(len(v) for v in LABELS.values())
    lines = []
    for p in pieces:
        lines.append(f"  {LABELS[p.state]:<{width}}  {p.label}" + (f": {p.detail}." if p.detail else "."))
        if p.state in ("unread", "note") and p.fix:
            lines.append(f"  {'':<{width}}  {p.fix}")
    first = next((p for p in pieces if p.state == "missing"), None)
    lines.append("")
    lines.append(f"First missing: {p_lower(first.label)}. {first.fix}".rstrip() if first else "Nothing is missing.")
    return "\n".join(lines)


def first_missing(root: Path, state: Path, env: "Env | None" = None, workspace: str | None = None) -> str:
    """The line a setup command ends with: `mand ready`'s first missing piece and its fix, or that nothing is missing.
    A check that cannot run says so and names mand ready, which says why."""
    try:
        pieces = check(root, state, env or Env(), workspace=workspace)
    except Exception:  # noqa: BLE001 - the command that ended is done: this line only points on
        return "To see what is missing, run mand ready."
    first = next((p for p in pieces if p.state == "missing"), None)
    return f"First missing: {p_lower(first.label)}. {first.fix}".rstrip() if first else "Nothing is missing."


_HELD: list[bool] = []          # `held`: a command run inside `mand start`, which ends on the check once


@contextlib.contextmanager
def held():
    """Within it, `ending` says nothing: `mand start` runs init, up and agents push, and checks the setup once at its
    end."""
    _HELD.append(True)
    try:
        yield
    finally:
        _HELD.pop()


def ending(root: Path, state: Path, out: Callable[[str], None]) -> None:
    """Every setup command ends here: a blank line, then the first missing piece of `mand ready`."""
    if _HELD:
        return
    out("")
    out(first_missing(root, state))


def _close(led) -> None:
    close = getattr(led, "close", None) or getattr(getattr(led, "db", None), "close", None)
    if close is not None:
        close()


def _proven(led, env: Env, now: datetime) -> Piece:
    """Claude Code's sign-in, proven here and kept as this machine's sign-in part for the watch and the stack's page;
    a machine with no daemon keeps nothing, as it proves nothing."""
    import socket
    piece = signin(env)
    if piece.detail != NO_DAEMON:
        record(led, [piece], socket.gethostname(), now, part="signin")
    return piece


def reruns(root: Path, state: Path, env: Env, now: datetime | None = None) -> list[str]:
    """`mand ready --rerun`, on the daemon's machine: the reruns asked on the Inbox (core.rerun), each started again
    through the board once Claude Code's sign-in is proven here, or recorded as starting nothing with the check's words;
    and the proof before a run, once for each run that failed on the sign-in since the last proof (core.rerun
    `unproven`). With neither it reads no rules and makes no turn. The lines it prints."""
    from mandately.cli import local
    from mandately.cli.local import CliError
    from mandately.core import control, rerun, schema
    now = now or datetime.now(timezone.utc)
    if not local.has_ledger(state):
        return ["No ledger yet, so no rerun waits."]
    led = local.open_ledger(state)
    try:
        waiting, unproven = rerun.asked(led), rerun.unproven(led)
        if not waiting and not unproven:
            return ["No rerun waits."]
        board, cfg, why, piece = None, {}, "", None
        if waiting:
            try:                            # the rules and the board first, so a turn is spent only where it can start
                conns = local.load_connections(local.merged_rules(root, state / "ready-rules"))
                cfg = conns.get("board") or {}
                if not cfg:
                    why = "your rules name no board to start the run on"
                elif not local.board_writes(conns).dispatch:
                    why = "your board's `dispatch` writes are off in connections.yml"
                else:
                    board = env.build("board", schema.over(cfg, writes=True))
            except CliError as e:
                why = f"Mandately could not read your rules or connect to your board ({str(e).rstrip('.')})"
        if (waiting and not why) or unproven:
            piece = _proven(led, env, now)
            if waiting and not why:
                why = "" if piece.state == "ok" else f"the setup check says {piece.detail}"
        res = rerun.settle(board, led, not why, why, now, control_issue=control.issue_of(cfg.get("control"), led),
                           writes=board is not None and refusal(board, "board") is None) if waiting else rerun.Result()
    finally:
        _close(led)
    lines = [f"{now:%H:%M} Claude Code's sign-in is proven, so {', '.join(res.started)} started again."] \
        if res.started else []
    lines += [f"{now:%H:%M} Nothing started on {line}." for line in res.failed]
    others = [i for i in unproven if i not in {r.issue for r in waiting}]       # a rerun's line says the rest
    if others and piece is not None:
        lines.append(f"{now:%H:%M} " + _before(piece, others))
    return lines


def _before(piece: Piece, issues: list[str]) -> str:
    """The proof before a run, in one line: what it found for the runs on `issues` that wait for it."""
    on = f"on {', '.join(issues)}"
    if piece.state == "ok":
        return f"Claude Code's sign-in is proven, so Mandately may start runs {on} again."
    if piece.state == "missing":
        return f"The setup check says {piece.detail}. Runs Mandately starts {on} wait until it works."
    return (f"The setup check could not prove Claude Code's sign-in: {piece.detail}. Runs Mandately starts {on} wait "
            "for the next check.")


def signins(state: Path, env: Env, now: datetime | None = None) -> tuple[list[str], bool]:
    """`mand ready --signin`, every hour on the daemon's machine: Claude Code's sign-in proven with one short turn and
    kept for the watch and the stack's page. The lines it prints, and whether the sign-in failed."""
    from mandately.cli import local
    now = now or datetime.now(timezone.utc)
    if local.has_ledger(state):
        led = local.open_ledger(state)
        try:
            piece = _proven(led, env, now)
        finally:
            _close(led)
    else:
        piece = signin(env)
    lines = [f"{LABELS[piece.state]}  {piece.label}" + (f": {piece.detail}." if piece.detail else ".")]
    if piece.state != "ok" and piece.fix:
        lines.append(piece.fix)
    if piece.detail == NO_DAEMON:
        lines.append("Nothing was kept. Run mand ready --signin on the daemon's machine.")
    elif not local.has_ledger(state):
        lines.append("Not kept: this machine has no ledger. To keep it, set MANDATELY_LEDGER_URL to your stack's "
                     "ledger.")
    elif local.ledger_url():
        lines.append("Kept for the watch and your stack's page.")
    else:
        lines.append("Kept on this machine's ledger only, which your stack's page does not read. To show it there, "
                     "set MANDATELY_LEDGER_URL to your stack's ledger.")
    return lines, piece.state == "missing"


def cmd_ready(args) -> int:
    root = _root(args)
    if not local.repo_root(root):
        raise CliError("Run mand ready inside the git repository that holds, or will hold, your rules.")
    if args.unmerged:
        raise CliError("mand ready checks the rules merged on main, as every job reads them, so it takes no "
                       "--unmerged.", 2)
    if args.rerun:
        _out("\n".join(reruns(root, _state(args, root), Env())))
        return 0
    if args.signin:
        lines, failed = signins(_state(args, root), Env())
        _out("\n".join(lines))
        return 1 if failed else 0
    state = _state(args, root)
    pieces = check(root, state, Env(), workspace=args.workspace)
    kept = _keep(state, pieces)
    first = next((p for p in pieces if p.state == "missing"), None)
    if args.json:
        _out(json.dumps({"pieces": [asdict(p) for p in pieces], "first_missing": first.key if first else None,
                         "kept": kept}, indent=2))
    else:
        _out(text(pieces) + "\n" + kept["line"])
    return 1 if first else 0


COMMANDS = {"ready": cmd_ready}
