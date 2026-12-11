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
and the cloud lines look for their variables there; else this machine. A fine-grained token shows no permissions, so
each is read with it (STK-5447); a write it may hold is unread until it writes.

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
from mandately.core.lines import READY, say
from mandately.core.rerun import NO_DAEMON_SAID as NO_DAEMON
from mandately.core.setup_check import PIECE_ENDS, PIECE_LABELS, PIECE_WORDS, p_lower

WATCH_RECENT = timedelta(minutes=10)    # a watch that ran this recently is a schedule that runs (no stack here)
DAEMON_UNIT = "multica-daemon.service"   # the daemon's service, as `multica daemon autostart enable` writes it
MULTICA_TESTED = "0.8.1"                # the Multica the install guide is tested with (docs/getting-started/)
LABELS = {"ok": "ok", "missing": "missing", "unread": "unread", "note": "note", "later": "later",
          "skipped": "skipped"}
TOKEN, KEY = "sk-ant-oat", "sk-ant-api"     # a sign-in token claude setup-token prints; an Anthropic API key
TURN = "Reply with the one word: ready"     # the short turn that proves the sign-in
TURN_WAIT = 120                             # seconds the turn may take
REFUSED = re.compile(r"\b40[13]\b|authenticat|invalid (api key|bearer)|oauth token|not logged in|/login", re.I)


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
                        "(core.rerun `tried`)",
           "first_pass": "stack: healthy, and the watch has not ended its first pass yet (cli/up.py FIRST_PASS), "
                         "which mand start waits for"}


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
        for name, real in {"build": local.build_adapter, "run": _run, "daemon": _daemon, "environ_of": _environ_of,
                           "login": multica.cli_login, "installed": schedule_cli.installed, "stack": up_cli.status,
                           "watch": up_cli.watch_environ, "held": up_cli.held_environ,
                           "settings": up_cli.stack_settings, "claude": _claude, "turn": _turn}.items():
            setattr(self, name, getattr(self, name) or real)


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


def _shape(environ: dict) -> str | None:
    """What is wrong with the shape of the daemon's Claude Code token or key, as the sign-in's end (core.setup_check
    `PIECE_ENDS`), never its value; None when nothing is."""
    token = (environ.get("CLAUDE_CODE_OAUTH_TOKEN") or "").strip()
    key = (environ.get("ANTHROPIC_API_KEY") or "").strip()
    if token and not token.startswith(TOKEN):
        return "signin:token_is_key" if token.startswith(KEY) else "signin:browser_code" if "#" in token \
            else "signin:no_token"
    return "signin:key_is_token" if key.startswith(TOKEN) else None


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
    """Where this mand took a token from (`signin`, its word in core.setup_check `PIECE_WORDS`, when no shell or file
    holds one), and whether the shell's value hides the one in the tokens file, which the schedule's jobs read."""
    from mandately.cli import local
    f = local.env_file()
    home = "~/" + str(f.relative_to(Path.home())) if f.is_relative_to(Path.home()) else str(f)
    key = next((k for k in keys if os.environ.get(k)), None)
    if key is None:
        return _word(f"source:{signin}"), False
    if key in local.FROM_FILE:
        return _word("source:file", home=home), False
    filed = local.read_env_file(f)
    return _word("source:shell", key=key), bool(filed.get(key)) and filed[key] != os.environ[key]


def signin(env: Env) -> Piece:
    """Claude Code's sign-in for this machine's daemon, proven with one short turn when its token is in the right
    shape: the piece `check` reads, and all that `mand ready --rerun` reads."""
    d = env.daemon()
    return _signin(d, env.environ_of(int(d["pid"])) if d is not None else {}, env)


def _piece(end: str, /, fix_end: str = "", **values) -> Piece:
    """A piece as its row says it (STK-5433): core.setup_check `PIECE_ENDS` by its end, `<piece>:<end>`, and its fix,
    the row of core.lines `READY` by that end or by `fix_end`, each filled with `values`."""
    key = end.split(":", 1)[0]
    state, detail, command, reason = (*PIECE_ENDS[end], "", "")[:4]
    return Piece(key, PIECE_LABELS[key], state, say(detail, values), say(READY.get(fix_end or end, ""), values), reason,
                 say(command, values))


def _word(key: str, /, **values) -> str:
    """A part of a piece's detail a probe picks (core.setup_check `PIECE_WORDS`), filled with `values`."""
    return say(PIECE_WORDS[key], values)


def _last(r: subprocess.CompletedProcess | None) -> str:
    """What git said last, when it refused a push or a fetch; "" when it did not."""
    return ((r.stderr or r.stdout).strip().splitlines() or ["no reason given"])[-1] if r and r.returncode else ""


def _signin(d: dict | None, environ: dict, env: Env) -> Piece:
    if d is None:
        return _piece("signin:no_daemon")
    if not environ:
        return _piece("signin:no_environ")
    if _shape(environ) is not None:
        return _piece(_shape(environ))
    said = env.claude(environ)
    if said is None:
        return _piece("signin:no_answer")
    if said.get("loggedIn") is not True:
        return _piece("signin:signed_out")
    answered, why = env.turn(environ)
    keyed = not environ.get("CLAUDE_CODE_OAUTH_TOKEN") and bool(environ.get("ANTHROPIC_API_KEY"))
    return _piece("signin:ok" if answered is True else "signin:refused" if answered is False else "signin:no_turn",
                  "signin:keyed" if keyed and answered is False else "", why=why)


def check(root: Path, state: Path, env: Env, workspace: str | None = None, now: datetime | None = None) -> list[Piece]:
    """Every piece, in the install guide's order. What could not be read is `unread`, with the way to check it by
    hand, never left out or counted as there. Each piece's words are its rows (`_piece`): this picks the end."""
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    from mandately.cli import local
    from mandately.cli.up import CONNECTIONS_ENV, WATCH
    from mandately.cli.local import CliError
    now = now or datetime.now(timezone.utc)
    out: list[Piece] = []

    def add(end, **values):
        out.append(_piece(end, **values))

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
    cfg = (conns.get("board") or {}).copy()
    if not cfg:
        ws = workspace or env.login().get("workspace_id") or os.environ.get("MULTICA_WORKSPACE_ID")
        cfg = {"kind": "multica", "workspace": ws} if ws else {}
    board = None
    if rules is not None and "board" not in conns:
        add("multica:no_board")
    elif not cfg:
        add("multica:no_workspace")
    else:
        try:
            built = env.build("board", {k: v for k, v in cfg.items() if k != "writes"})
            ws, me, host = built.workspace, built.account, built.server.split("://", 1)[-1]
            source, hidden = _source(("MULTICA_TOKEN",), "multica")
            add("multica:hidden" if hidden else "multica:ok", ws=ws.get("slug") or ws.get("id"), host=host, me=me.id,
                source=source)
            board = built                           # read: the pieces below may use it
        except (HttpError, TransportError) as e:
            add("multica:unanswered" if _could_not_answer(e) else "multica:refused" if e.status == 401
                else "multica:closed", why=_why(e), workspace=cfg.get("workspace"))
        except (CliError, NotConnected) as e:
            add("multica:unconnected", why=_why(e))
    if board is None:
        add("account:skipped")
        add("daemon:skipped")
    else:
        try:
            role, why = board.role(), _word("account:unsaid")
        except (HttpError, TransportError) as e:
            role, why = None, _why(e)
        add(f"account:{role}" if role in ("owner", "admin", "member") else "account:unread", why=why)
        try:
            runtimes = board.runtimes()
        except (HttpError, TransportError) as e:
            add("daemon:unread", why=_why(e))
        else:
            online = [r for r in runtimes if r["status"] == "online"]
            claude = [r for r in online if r["provider"] == "claude"]
            other = sorted({r.get("multica") for r in claude if r.get("multica") not in ("", None, MULTICA_TESTED)})
            add("daemon:other" if claude and other else "daemon:ok" if claude else "daemon:no_claude" if online
                else "daemon:offline", n=len(claude), s="s" * (len(claude) > 1), other=", ".join(other),
                names=", ".join(r["name"] for r in claude), tested=MULTICA_TESTED)

    # --- this machine's daemon: Claude Code signed in, and mand on its PATH ----------------------------------------
    d = env.daemon()
    environ = env.environ_of(int(d["pid"])) if d is not None else {}
    out.append(_signin(d, environ, env))
    path = environ.get("PATH")
    found = _on_path("mand", path) if path is not None else None
    add("path:no_daemon" if d is None else "path:no_environ" if path is None else "path:ok" if found
        else "path:missing", found=found)
    out.append(_wake(d, environ, (conns.get("board") or {}).get("writes") is True))

    # --- git on this machine: push ------------------------------------------------------------------------------
    has_origin = local.has_origin(root)
    r = env.run(["git", "-C", str(root), "push", "--dry-run", "--quiet", "origin",
                 "HEAD:refs/heads/mandately/ready-check"]) if has_origin else None
    add("push:no_origin" if r is None else "push:refused" if r.returncode else "push:ok", last=_last(r))

    # --- the rules ----------------------------------------------------------------------------------------------
    if rules is None and "are not on" not in rules_error:
        add("rules:mistake", error=rules_error.rstrip("."))
    else:
        add("rules:not_on" if rules is None else "rules:ok", main=local.main_branch(root),
            version=getattr(policy, "version", "")[:8],
            writes=_writes(local.board_writes(conns)) if "board" in conns else "")

    # --- GitHub: the credential the watch uses, the stack's when mand up set one up here (STK-3224) -----------------
    stack = env.stack()
    watch_env = env.watch() if stack else None
    forge, repos, branches = None, [], {}
    writes_on = (conns.get("git") or {}).get("writes") is True
    if rules is None:
        add("github:no_rules")
    elif "git" not in conns:
        add("github:no_repos")
    elif watch_env is not None and not _git_held(watch_env):
        what, fix, command = _no_git(keys, WATCH, CONNECTIONS_ENV)
        add("github:watch_lacks", what=what, fix=fix, command=command)
    else:
        try:
            forge = env.build("git", conns["git"], *([{"env": watch_env}] if watch_env is not None else []))
        except (CliError, NotConnected) as e:
            add("github:unconnected", why=_why(e))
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
                    installed = _piece("github:app_unconnected", why=_why(e), repo=repo)
                    break
            # the stack's watch reads its own, whatever this shell holds; else the App wins over a token in the shell
            # (adapters/github.py)
            source, hidden = (_word("source:watch_app" if forge.app is not None else "source:watch_gh"
                                    if watch_env.get("MANDATELY_GITHUB_SOURCE") == "gh" else "source:watch"), False) \
                if watch_env is not None else (_word("source:app"), False) if forge.app is not None \
                else _source(("GITHUB_TOKEN", "GH_TOKEN"), "gh")
            if isinstance(installed, Piece):
                branches = {}
                out.append(installed)
            else:
                repo, e = (refused or unanswered or [(None, None)])[0]
                add("github:refused" if refused and e.status == 401 else "github:cannot_read" if refused
                    else "github:unanswered" if unanswered else "github:hidden" if hidden else "github:ok",
                    source=source, repo=repo, status=getattr(e, "status", None), why=_why(e) if e else "", repos=repos)
            if branches:
                out.append(_permissions(forge, conns["git"], branches))
    if out[-1].key != "permissions":
        add("permissions:skipped")

    # --- git on this machine: fetch -----------------------------------------------------------------------------
    r = env.run(["git", "-C", str(root), "ls-remote", "--quiet", "origin", "HEAD"]) if has_origin else None
    add("fetch:no_origin" if r is None else "fetch:refused" if r.returncode else "fetch:ok", last=_last(r))

    # --- Mandately's stack, when mand up set one up on this machine: its words are cli/up.py `status`'s -----------
    if stack:
        out.append(Piece("stack", PIECE_LABELS["stack"], *stack, command=_run_alone(stack[2])))

    # --- the agents and their tools -----------------------------------------------------------------------------
    if rules is None or board is None:
        add("tools:skipped")
    else:
        out.append(_tools(root, board, (conns.get("board") or {}).get("writes") is True))
    if rules is None or not offers(board, "agents"):
        add("repos:skipped")
    elif not (conns.get("git") or {}).get("repos"):
        add("repos:no_repos")
    else:
        out.append(_repos(board, conns["git"], (conns.get("board") or {}).get("writes") is True))

    # --- the schedule: on a stack server, the stack runs the watch and the schedule the other jobs -----------------
    how, problem, fix = env.installed(root)
    watch = "" if not stack else _word("schedule:stack_ok" if stack[0] == "ok" else "schedule:stack_lacks")
    if how and not problem:
        add(f"schedule:{how}" if how in ("systemd", "hatchet") else "schedule:tmux", watch=watch)
    elif problem:
        add("schedule:problem", problem=problem, fix=fix, command=_run_alone(fix))
    elif (ran := _ledger_runs(rules, state, now, policy))[0] in ("ok", "missing"):
        add("schedule:ledger_ok" if ran[0] == "ok" else "schedule:ledger_late", said=ran[1], watch=watch)
    elif stack:
        add("schedule:stack", ran=ran[1], watch=watch)
    else:
        last = _last_watch(state)
        add("schedule:watch_ran" if last and now - last <= WATCH_RECENT else "schedule:none",
            last=last.astimezone() if last else None, ran=ran[1])

    # --- a project block still under its old heading (STK-3055): it reads the same, and the note says how to rename it
    old = _old_headings(state)
    if old:
        add("blocks:old", old=_and(old), heads="heads its" if len(old) == 1 else "head their")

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
        add("zones:skipped")
    else:
        from mandately.core.policy import PolicyError
        from mandately.runner import zones
        try:
            named = zones.load(rules)
        except PolicyError as e:
            add("zones:mistake", why=e)
        else:
            add("zones:ok" if named else "zones:none", n=len(named), s="s" * (len(named) > 1),
                names=[z.name for z in named])

    # --- once the rules are on: commit statuses and branch protection --------------------------------------------
    if forge is None or not branches:
        add("statuses:skipped")
        add("protection:skipped")
    elif not writes_on:
        add("statuses:later")
        add("protection:later", check=forge.check_context)
    else:
        may = [r for r, a in branches.items() if a["statuses"] is False]
        unknown = [r for r, a in branches.items() if a["statuses"] is None]
        add(f"statuses:{'app_' if forge.app is not None else ''}"
            + ("may_not" if may else "unshown" if unknown else "ok"), repo=(may or [None])[0])
        reads = {(repo, a["branch"]): _required(forge, repo, a["branch"]) for repo, a in branches.items()}
        unread = [at for at, (req, how) in reads.items() if req is None]
        lacking = [at for at, (req, how) in reads.items() if how == "no"]
        # required, but any account that may write to it can post it (STK-3166)
        unpinned = [at for at, (req, how) in reads.items() if how == "any"]
        others = {repo: sorted(set(req) - {forge.check_context}) for (repo, _), (req, how) in reads.items()
                  if req is not None and how != "no" and set(req) - {forge.check_context}}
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
        # the first end that holds, with its repository and its branch, or the checks it names (blind, unseen)
        ends = (("unprotected", lacking), ("app_unpinned", unpinned if forge.app is not None else []),
                ("unread", unread), ("blind", [(r, others[r]) for r in blind]), ("unseen", list(unseen.items())),
                ("unpinned", unpinned))
        end, (repo, x) = next(((e, xs[0]) for e, xs in ends if xs), ("ok", (None, [])))
        add(f"protection:{end}", repo=repo, branch=x, names=x, it="it" if len(x) == 1 else "them",
            check=forge.check_context, app=_word("protection:app") if forge.app is not None else "",
            also=sorted({c for cs in others.values() for c in cs}))
    return out


def _required(forge, repo: str, branch: str) -> tuple[list | None, str | None]:
    """What main requires in `repo` (forge `required_sources`), and whether it requires the merge check from the App,
    from any account (`any`) or not at all (`no`); (None, None) when the token may not read it."""
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    try:
        req = forge.required_sources(repo, branch)
        return req, forge.merge_check_required(repo, branch, req) if req is not None else None
    except (HttpError, TransportError, NotConnected):
        return None, None


def _wake(d: dict | None, environ: dict, on: bool) -> Piece:
    """The wake hook in the Claude Code settings of the user that runs this machine's daemon (cli/wake.py): Mandately's
    server adds it in the agents' first run, so it is missing only where that could not write, or no run started yet."""
    from mandately.cli import wake
    from mandately.cli.local import CliError
    if d is None:
        return _piece("wake:no_daemon")
    managed = wake.managed_only()
    # a user's hook never loads where a managed file allows managed hooks only: the managed file's is the one
    path = managed if managed is not None else wake.settings_path(environ)
    try:
        there = wake.installed(path)
        idle = wake.idle(path, environ) if there else None
    except CliError as e:
        return _piece("wake:broken", why=_why(e))
    return _piece("wake:idle" if idle else "wake:ok" if there else "wake:managed" if managed is not None
                  else "wake:missing" if on else "wake:later", path=path, idle=idle)


def _writes(w) -> str:
    """Which of the board's writes connections.yml turns on (core.policy `Writes`), as the rules piece says it."""
    from mandately.core.policy import WRITES
    return _word("writes:all" if w.all else "writes:some" if w.any else "writes:none", on=w.on,
                 off=[k for k in WRITES if k not in w.on])


def _tools(root: Path, board, writes_on: bool) -> Piece:
    """Each agent in `.mandately/agents/` on main: on the board, with Mandately's server."""
    from mandately.adapters.http import HttpError, TransportError
    from mandately.cli import mcp
    from mandately.cli.local import CliError
    from mandately.core import agents
    from mandately.core.policy import PolicyError
    try:
        defs = agents.load({p: t for p, (t, _) in local.agent_files(root, False).items()})
    except (CliError, PolicyError) as e:
        return _piece("tools:mistake", why=_why(e))
    if not defs:
        return _piece("tools:none")
    try:
        live = {a["name"].lower(): a for a in board.agents() if a.get("name")}
        server = mcp.library_server(board)
        lacking = [_word("tools:absent" if a is None else "tools:no_server", name=d.name) for d in defs
                   if (a := live.get(d.name.lower())) is None or server is not None
                   and (server["id"] is None or server["id"] not in board.agent_mcp_servers(a["id"]))]
    except (HttpError, TransportError) as e:
        return _piece("tools:unread", why=_why(e))
    return _piece(("tools:lacking" if writes_on else "tools:by_hand") if lacking else "tools:no_library"
                  if server is None else "tools:ok", lacking=lacking, names=[d.name for d in defs],
                  have="have" if len(defs) > 1 else "has")


def _repos(board, git: dict, writes_on: bool) -> Piece:
    """Each repository of your rules in the workspace's registry: a run starts in a checkout of one, and in an empty
    folder without (STK-3019)."""
    from mandately.adapters.http import HttpError, TransportError
    from mandately.adapters.multica import same_repository
    try:
        have = board.repositories()
    except (HttpError, TransportError) as e:
        return _piece("repos:unread", why=_why(e))
    urls = local.repository_urls(git)
    lacking = [(repo, url) for repo, url in urls.items() if not any(same_repository(url, h) for h in have)]
    return _piece(("repos:lacking" if writes_on else "repos:by_hand") if lacking else "repos:ok",
                  repos=[r for r, _ in lacking] or list(urls), are="is" if len(lacking) == 1 else "are",
                  urls=" ".join(url for _, url in lacking))


def _installed(forge) -> Piece | None:
    """With a GitHub App: a missing piece when its installation does not cover a repository the rules name, which
    GitHub answers with a 404 on every pass (STK-3212: `mand ready` said it read both, with the host's own token,
    while the stack's App was not installed on one). None with a token, when it covers them all, or when GitHub did
    not list them: the reads after it then speak for each repository."""
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    if forge.app is None:
        return None
    try:
        covered = forge.installed()
    except NotConnected as e:              # its token: an App installed on none of them, or a key openssl cannot use
        return _piece("github:app_unconnected", why=_why(e), repo=forge.repos[0])
    except (HttpError, TransportError):
        return None
    lacking = [r for r in forge.repos if r.lower() not in (covered or set())]
    return _piece("github:not_installed", repo=_and(lacking), it="it" if len(lacking) == 1 else "them") \
        if lacking else None


def _permissions(forge, git: dict, branches: dict) -> Piece:
    """Each permission the git connection declares for its calls (adapters/needs.py, github.NEEDS), checked against the
    credential it read with: an App's installation token as GitHub gave it, a classic token's scopes. GitHub shows a
    fine-grained token's none, so each is read with it, one read a permission in each repository (`needs.tried`, as
    the Integrations page's token test reads them), and each it lacks is named with where to add it (STK-5447:
    a token without Deployments failed every pass while this said nothing was missing). A write is proven only by
    the write, so a token that reads them all and needs a write is unread, with the writes to check by hand."""
    from mandately.adapters import needs
    need = needs.permissions("github", git, "token" if forge.app is None else "app")
    if forge.app is not None:
        shown = isinstance(forge.app.permissions, dict)
        gap = needs.lacking(need, forge.app.permissions) if shown else need    # unshown: the fix names each it needs
        return _piece("permissions:app_lacks" if shown and gap else "permissions:app_ok" if shown
                      else "permissions:app_unshown", labels=[needs.label(*p) for p in (gap or need).items()],
                      settings=[needs.setting(*p) for p in gap.items()], it="them" if len(gap) > 1 else "it",
                      fix=needs.fix(gap, app=True))
    scopes = next(iter(branches.values())).get("scopes")
    if scopes is not None and "repo" in scopes:
        return _piece("permissions:repo_scope")
    tried = needs.tried(forge.http.get, "github", git, {r: a["branch"] for r, a in branches.items()}, "token")
    gap = {k: need[k] for k, (state, _) in tried.items() if state == "missing"}
    unread = next((k for k, (state, _) in tried.items() if state == "unread"), "")
    writes = {k: v for k, v in need.items() if v != "read"}
    return _piece("permissions:" + ("token_lacks" if gap else "token_unread" if unread else "token_ok" if not writes
                                    else "fine_grained" if scopes is None else "scopes"),
                  labels=[needs.label(*p) for p in (gap or need).items()],
                  where=tried[next(iter(gap))][1] if gap else "", each="each" if len(gap) > 1 else "it",
                  it="them" if len(gap) > 1 else "it", fix=needs.fix(gap, app=False),
                  read=needs.label(unread, "read") if unread else "", why=tried.get(unread, ("", ""))[1],
                  scopes=", ".join(scopes or []) or "none", settings=[needs.setting(*p) for p in writes.items()])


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
            path = Path(named or n.default).expanduser()
            if stack and not named:
                out.append((n.variable, f"{n.variable}, the path of {Path(n.default).name}"))
            elif not path.is_file():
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
        out.append(_word("keys:row" if stack or shown == name else "keys:file", name=name, held=held, where=where,
                         shown=shown))
    return out


def _stack_fix(lacking: list[tuple[str, str]], keys=None) -> str:
    """How the stack's watch gets what it lacks: mand up carries every key a row says the watch holds, from the tokens
    file (STK-3321, cli/up.py `carry`); a key whose row names other holders first needs the watch among them."""
    from mandately.cli import up
    names = [name for name, _ in lacking]
    elsewhere = [n for n in names if keys is not None and keys.row(n) is not None
                 and f"stack:{up.WATCH}" not in keys.row(n).held_by]
    return say(READY["keys:stack"], {"names": names, "it": "it" if len(names) == 1 else "them", "watch": up.WATCH,
                                     "elsewhere": elsewhere})


GIT_ROWS = ("GITHUB_TOKEN", "MANDATELY_GITHUB_APP_ID")      # the git connection's credential: its token, or its App
GIT_KEYS = (*GIT_ROWS, "GH_TOKEN", "MANDATELY_GITHUB_APP_KEY", "MANDATELY_GITHUB_APP_INSTALLATION")


def _git_held(place: dict) -> bool:
    """Whether `place` (a service's environment) holds the git connection's credential: the App or a token."""
    return any(place.get(k) for k in (*GIT_ROWS, "GH_TOKEN"))


def _no_git(keys, service: str, where: str) -> tuple[str, str, str]:
    """(the clause, its fix, its command) for a service of the stack that holds neither the git connection's token nor
    its App, in its env file `where`: both rows named, as either serves (STK-3321). The command is mand up's, unless
    keys.yml needs a pull request first."""
    pull = keys is not None and not any(keys.row(k) is not None and f"stack:{service}" in keys.row(k).held_by
                                        for k in GIT_ROWS)
    return (_word("keys:neither", who=_who(service), rows=_rows([(k, k) for k in GIT_ROWS], keys, True, where)),
            say(READY["keys:no_git"], {"who": _who(service), "service": service, "pull": pull}),
            "" if pull else "mand up")


def _made(settings: dict | None) -> tuple[str, str, str] | None:
    """(the clause, its fix, its command) for the keys the stack makes (the default pack's rows with `made`, STK-3860) that its .env
    (`settings`) lacks, each named by its row; None when it holds them all or there is no stack. A key Postgres holds is
    never made again: its database keeps the old one, so the fix is the .env it was made with (cli/up.py `passwords`)."""
    from mandately.cli import up
    from mandately.evidence import rotation
    lacking = [k for k in rotation.made() if not str(settings.get(k.name) or "").strip()] if settings is not None \
        else []
    if not lacking:
        return None
    kept = [k.name for k in lacking if up.DATABASE in k.held_by]
    return (_word("keys:unmade", rows=[_word("keys:made_row", name=k.name, held=", ".join(k.held_by)) for k in lacking]),
            say(READY["keys:kept" if kept else "keys:made"], {"kept": kept, "names": [k.name for k in lacking]}),
            "" if kept else "mand up")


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
    found: list[tuple[str, str, str]] = []           # (the clause, its fix, its command), each service in turn
    for service, (where, place) in places.items():
        rows = {k.name for k in keys.held(f"stack:{service}") if k.made is None}
        if "git" in conns and service != up.WATCH and rows & set(GIT_ROWS) and not _git_held(place):
            found.append(_no_git(keys, service, where))
        lacking: list[tuple[str, str]] = []
        for kind, section in local.connection_sections(conns):
            if not (service == up.WATCH and any(section is conns.get(s) for s in ("cloud", "notify"))):
                lacking += [x for x in _lacks(kind, section, place, True) if x[0] in rows and x not in lacking]
        lacking += [(v, v) for v in sorted(rows - set(GIT_KEYS) - needs.own() - {up.OWN, doctor.KEY} - declared)
                    if not (prefixes and v.startswith(prefixes)) and not str(place.get(v) or "").strip()]
        if lacking:
            found.append((_word("keys:lacks", who=_who(service), rows=_and(_rows(lacking, keys, True, where))),
                          say(READY["keys:put"], {"names": [v for v, _ in lacking], "where": where}), ""))
    found += [m for m in [_made(settings)] if m]
    said, fixes, commands = zip(*found) if found else ((), (), ())
    return _piece("keys:missing" if found else "keys:ok", said=said, fixes=" ".join(fixes),
                  command=commands[0] if len(commands) == 1 else "")


def _who(service: str) -> str:
    """A service of the stack, as a clause names it: the stack's watch, the stack's api."""
    from mandately.cli import up
    return _word("keys:watch" if service == up.WATCH else "keys:service", service=service)


def _cloud(section: dict, watch_env: dict | None, keys=None) -> Piece:
    """The cloud connections.yml's `cloud` names: each variable and file it declares (its keys and the box key), where
    the watch runs, whose Minter starts the test boxes: the stack's watch when mand up set one up here, else this
    machine. Each missing one is named by its keys.yml row (`_rows`). It starts nothing."""
    kind = str(section.get("kind") or "")
    here = watch_env is None
    lacking = _lacks(kind, section, os.environ if here else watch_env, not here)
    names = [name for name, shown in lacking if here and name == shown]         # this machine: what to set, and
    files = [shown for name, shown in lacking if here and name != shown]        # the box key to make
    return _piece("cloud:lacks" if lacking else "cloud:ok" if section.get("writes") is True else "cloud:later",
                  kind=kind, where=_word("cloud:here" if here else "cloud:watch"),
                  rows=_and(_rows(lacking, keys, not here)) if lacking else "",
                  fix="" if here or not lacking else _stack_fix(lacking, keys), names=names,
                  it="it" if len(names) == 1 else "them", both=bool(names and files),
                  key=files[0].removesuffix(".pub") if files else "", alone=bool(files and not names))


def _chat(conns: dict, build: Callable, watch_env: dict | None = None, keys=None) -> Piece:
    """The team chat connections.yml's `notify` names: its rules read, and its webhook's address found on this machine,
    and in the stack's watch when mand up set one up here (STK-3224), a missing one named by its keys.yml row. It pushes
    nothing, as a push reaches the people in the chat."""
    from mandately.adapters.http import NotConnected
    from mandately.cli import local
    from mandately.cli.local import CliError
    cfg = conns.get("notify") or {}
    lacking = _lacks(str(cfg.get("kind") or ""), cfg, watch_env, True) if watch_env is not None else []
    if lacking:
        return _piece("chat:watch_lacks", rows=_and(_rows(lacking, keys, True)), fix=_stack_fix(lacking, keys))
    try:
        [chat], _ = local.connect_notify(conns, build)
    except (CliError, NotConnected) as e:
        return _piece("chat:mistake" if str(e).startswith(local.CONNECTIONS) else "chat:no_webhook", why=_why(e))
    return _piece("chat:ok" if chat.writes is True else "chat:later",
                  where=_word("chat:where", name=chat.name, variable=getattr(chat, "variable", "")))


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


def _from_ledger(state: Path, read: Callable, none):
    """`read` of this machine's ledger; `none` without one, or when it does not open or cannot be read (an old,
    locked or unreachable ledger: nothing is known from it)."""
    from mandately.cli import local
    try:
        if not local.has_ledger(state):
            return none
        led = local.open_ledger(state)
        try:
            return read(led)
        finally:
            _close(led)
    except Exception:  # noqa: BLE001 - the same
        return none


def _last_watch(state: Path) -> datetime | None:
    """When the watch job last finished on this machine's ledger, or None."""
    from mandately.core import queue
    run = _from_ledger(state, lambda led: queue.runs(led).get("watch"), None)
    return run.finished if run is not None and run.state == "done" else None


def _old_headings(state: Path) -> list[str]:
    """The projects whose block the watch last read under `## Initiative` (core.checks `old_heading`), from this
    machine's ledger; [] without one, or when it does not open."""
    from mandately.core import checks
    return _from_ledger(state, checks.old_heading, [])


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

    def kept(line: str, reason: str = "", e: Exception | None = None) -> dict:
        return {"kept": line == "shared", "reason": reason or line, "where": where,
                "line": say(READY[f"kept:{line}"], {"where": where, "why": e and redact.text(_why(e))[0]})}
    try:
        if not local.has_ledger(state):
            return kept("no_ledger")
        led = local.open_ledger(state)
    except Exception as e:  # noqa: BLE001 - an unreachable or older ledger: the check stands, and the line says why
        return kept("unopened", "ledger_error", e)
    try:
        record(led, pieces, where, datetime.now(timezone.utc))
    except Exception as e:  # noqa: BLE001 - the same
        return kept("unkept", "ledger_error", e)
    finally:
        _close(led)
    return kept("shared" if local.ledger_url() else "local")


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
    return say(READY[f"proof:{piece.state}" if piece.state in ("ok", "missing") else "proof:unread"],
               {"issues": issues, "detail": piece.detail})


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
    lines.append(READY["signins:" + ("no_daemon" if piece.detail == NO_DAEMON else "no_ledger"
                                     if not local.has_ledger(state) else "shared" if local.ledger_url() else "local")])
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
