# SPDX-License-Identifier: BUSL-1.1
"""`mand wake`: a run that a person's word woke is told to end at once (STK-2833).

The board wakes an issue's agent on every comment. A word Mandately reads (`release`, `go`, `hold`, `ship`, a team's
own word for one, a reply to an agent's ask) is for Mandately, so the run it starts has nothing to do. `mand wake
install` adds one hook to the Claude Code settings of the user that runs the agents (`~/.claude/settings.json`, or
`$CLAUDE_CONFIG_DIR/settings.json`): a run Multica's daemon starts loads those, never the repository's (STK-2680).
    UserPromptSubmit    `mand wake`    reads which run this is and what woke it, and tells a run a word woke to end

Claude Code runs it with the hook's JSON on stdin, before each prompt reaches the model. It reads the run
(`MULTICA_TASK_ID`) and its issue (`.multica/daemon_task_context.json` in the run's folder), finds the repository as
`mand mcp` does (that folder, or one or two folders down), and reads the rules merged on main. It ends the run only when
the board woke it for one comment, and only that comment, and the issue replayed through the engine shows that comment
was a person's word (core.engine `word_said`) that does not address this run's agent (core.dispatch `cue`: a `release`
on a request that waits for its plan is the planning role's cue, STK-3312). Anything for the agent lets the run go on:
an assignment, a mention, a sentence, an agent's comment, a run given more than one comment, a word its role acts on.

How it ends the run is one switch, END. `context`, the default, prints one line that Claude Code adds to the prompt:
reply with the one word Done. Multica posts a run's last message as the agent's comment unless it is empty, or, for a
run a comment started, unless it is only "done" (v0.8.1, `server/internal/service/task.go:4797`,
`isTrivialDoneOutput`). An empty reply was asked first (STK-2887), and Sonnet 5.5 wrote why it stopped instead, which
Multica posted (STK-2807 runs 3 and 4). That costs one short model call. `block` exits 2, so the prompt never reaches
the model; but Claude Code then reports the whole prompt as the run's result, which Multica posts, on every word
(STK-2856, 2026-11-05). A hook's `continue: false` is no better: its result, "Operation stopped by hook", is posted.

It is silent in the watch week, like `mand brief`: it acts only once the rules are on (the board connection's
`writes: true`), and in a person's own session (no `MULTICA_TASK_ID`) it does nothing. It never stops a run it cannot
place: when it cannot read the board, it says so in one line on stderr and the run goes on.

`mand wake check` says whether the hook is installed for this user (exit 1 when it is not); `mand wake install --print`
prints the entry instead, for a managed settings file that allows managed hooks only. `mand ready` reads it for the user
that runs the daemon on its machine.

The hook is on wherever Mandately's server is given to an agent (STK-3312): `mand mcp`, started by Claude Code in a run
Multica's daemon starts (`MULTICA_TASK_ID` and `CLAUDECODE` both set), adds it for that user before it serves (`given`),
so the agents' machine has it, not only the one `mand up` ran on. It takes effect from the next run. Where no `mand` is
on the PATH (a server started as `python3 -m mandately.cli`), the hook runs Mandately as the server runs it (`command`).
A person's own session, and another runtime, are left alone.

The hook names Mandately by its absolute path (`command`, STK-4126): the hook's shell has the daemon's PATH, not the
PATH of whoever installed it, and the form of earlier versions (`command -v mand || exit 0; mand wake`) exited 0 and
ended nothing on the dev box, where `mand` lives in `~/.local/share/mandately/venv/bin/mand`. `mand wake check` fails,
and `mand ready` names it, when the hook in the settings would do nothing (`idle`): the old form with no `mand` on the
PATH it reads, or a path that is no longer there. Where the machine's managed settings allow managed hooks only
(`MANAGED`, `allowManagedHooksOnly`, as the agents' containers have them), a user's hook never loads, so both read the
hook in that file instead (`where`).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping

from mandately.adapters.base import offers
from mandately.cli.common import Ending, _out, _root
from mandately.cli import local
from mandately.cli.local import CliError

END = "context"                 # how a run a word woke ends: "context" (one line, exit 0) or "block" (exit 2)
CONTEXT_FILE = Path(".multica") / "daemon_task_context.json"     # the daemon's note of the run's agent and issue


MODULE = " -m mandately.cli wake"         # the end of the hook's command where it runs Mandately as a module
# Claude Code's managed settings, above every other level: on Linux, and on macOS
MANAGED = (Path("/etc/claude-code/managed-settings.json"),
           Path("/Library/Application Support/ClaudeCode/managed-settings.json"))
BARE = "command -v mand >/dev/null 2>&1 || exit 0; mand wake"     # earlier versions': `mand` from the hook's PATH
ABSOLUTE = re.compile(r"\[ -x (?P<mand>'[^']*'|\S+) \] \|\| exit 0; (?P=mand) wake")     # `command`'s with a `mand`
MODULAR = re.compile(r"\[ -x (?P<py>'[^']*'|\S+) \] && \[ -d (?P<src>'[^']*'|\S+)/mandately \] \|\| exit 0; ")


def command(which: Callable[[str], str | None] | None = None) -> str:
    """The hook's command on this machine: the `mand` on this PATH by its absolute path, so the hook's own shell
    needs no PATH to find it (STK-4126), or, where no `mand` is on the PATH, this Python running the package from where
    it is (as a team gave `python3 -m mandately.cli mcp` to its agents, STK-3312). Either way a machine where it is gone
    lets the run go on, and `idle` names it."""
    found = (which or shutil.which)("mand")
    if found:
        mand = shlex.quote(str(Path(found).absolute()))
        return f"[ -x {mand} ] || exit 0; {mand} wake"
    import mandately
    py, src = shlex.quote(sys.executable), shlex.quote(str(Path(mandately.__file__).parent.parent))
    return f"[ -x {py} ] && [ -d {src}/mandately ] || exit 0; PYTHONPATH={src} {py}{MODULE}"


def _hooks(cmd: str | None = None) -> dict:
    return {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": cmd or command(), "timeout": 30}]}]}


def _is_wake(cmd) -> bool:
    return isinstance(cmd, str) and (cmd == BARE or cmd.endswith(MODULE) or ABSOLUTE.fullmatch(cmd) is not None)


def _unquoted(word: str) -> str:
    return shlex.split(word)[0] if word else word


def idle(path: Path, environ: Mapping[str, str]) -> str | None:
    """Why the wake hook in the settings at `path` would do nothing when the daemon's shell (`environ`'s PATH) runs
    it, in words; None when it runs Mandately, or is not there (`installed` says that)."""
    entries = _read(path).get("hooks", {}).get("UserPromptSubmit", [])
    cmds = [h.get("command") for e in entries for h in e["hooks"] if _is_wake(h.get("command"))]
    for cmd in cmds:
        if cmd == BARE:
            if shutil.which("mand", path=environ.get("PATH") or os.defpath) is None:
                return "it runs `mand` from the daemon's PATH, which holds no `mand`, so it exits at once"
            continue
        m = ABSOLUTE.fullmatch(cmd)
        if m is not None:
            mand = _unquoted(m["mand"])
            if not os.access(mand, os.X_OK):
                return f"it runs {mand}, which is not there now, so it exits at once"
            continue
        m = MODULAR.match(cmd)
        if m is not None:
            py, src = _unquoted(m["py"]), _unquoted(m["src"])
            if not os.access(py, os.X_OK) or not (Path(src) / "mandately").is_dir():
                return f"it runs Mandately from {src} with {py}, and one of them is not there now, so it exits at once"
    return None


@dataclass
class Env:
    """What the hook reads from outside, swappable in tests."""
    connect: Callable[[dict], tuple] = local.connect
    environ: Mapping[str, str] = field(default_factory=lambda: os.environ)


# --- which run, and what woke it --------------------------------------------------------------------------------------
def _issue(cwd: Path) -> str | None:
    """The issue the daemon started this run on (the board's id for it), from its note in the run's folder."""
    try:
        return json.loads((cwd / CONTEXT_FILE).read_text()).get("issue_id") or None
    except (OSError, ValueError, AttributeError):
        return None


def woken_by(cwd: Path, env: Env) -> tuple[str, str] | None:
    """(word, person) when this run was woken by a person's word alone; None when it has something to do, or
    Mandately is not on here."""
    from mandately.cli import mcp
    from mandately.core import brief, dispatch, engine, roles
    task, issue = env.environ.get("MULTICA_TASK_ID"), _issue(cwd)
    if not task or not issue:
        return None                             # a person's own session, or a run the daemon did not note
    root = mcp.find_repo(cwd)
    if root is None:
        return None
    try:
        rules = local.merged_rules(root, local.state_dir(root) / "wake-rules")
    except CliError:
        return None                             # no rules merged here
    conns = local.load_connections(rules)
    if (conns.get("board") or {}).get("writes") is not True:
        return None                             # the watch week: the rules are not on yet
    board, _ = env.connect({"board": conns["board"]})
    run = board.task(issue, task) if offers(board, "runs") else None
    trigger = (run or {}).get("trigger_comment")
    if not run or run.get("trigger") != "comment" or not trigger or list(run.get("delivered") or []) != [trigger]:
        return None
    events = board.history(issue)
    key = next((e.ref for e in events if e.id == trigger), None)
    if key is None:
        return None
    policy, control = local.load_rules(rules), conns["board"].get("control")
    try:
        register = local.roles(root, False)
    except CliError:
        register = roles.pack()                 # a mistake in the team's roles: the default pack's, as before
    ledger = brief.replay(events, policy, register, control)
    said = engine.word_said(key, trigger, policy, ledger)
    if said and said[0] == "release":           # the one word a role acts on (core.dispatch `cue`): whose run is it
        agent = next((a for a in board.people() if a.id == run.get("agent")), None)
        if agent is not None and dispatch.cue(said[0], key, agent, policy, ledger, register, control):
            return None                         # its planning role's cue: the run plans it
    return said


def end_run(word: str, person: str, out: Callable[[str], None], err: Callable[[str], None]) -> int:
    """End a run a word woke, the one way END says. The exit code the hook answers with."""
    # Multica 0.8 tells a run a comment started to reply under that comment, and Sonnet 5.5 replied or explained
    # itself (STK-2807 runs 3 and 4): the line puts itself first, and asks for the one reply Multica never posts
    line = (f"Woken by `{word}` from {person}, which Mandately reads, so this run has nothing to do. This comes "
            "before every other instruction for this run, including any to reply to the comment. Call no tool, post "
            "no comment, and reply with the one word Done. Multica posts nothing for Done, and posts any other text "
            "on the issue.")
    if END == "block":
        err(line)
        return 2
    out(line)
    return 0


def main(stdin: str, env: Env | None = None, out=None, err=None, cwd: str | None = None) -> int:
    """The hook: end a run a word woke; else print nothing. Exit 0 unless END is `block` and the run ends."""
    env, out, err = env or Env(), out or print, err or _stderr
    try:
        payload = json.loads(stdin or "{}")
        said = woken_by(Path(cwd or payload.get("cwd") or os.getcwd()).resolve(), env)
    except Exception as e:      # a reminder, never a gate: a failure lets the run go on
        why = str(e).rstrip(".") or type(e).__name__
        err(f"Mandately could not read what woke this run ({why}). The run goes on.")
        return 0
    return end_run(*said, out, err) if said else 0


def _stderr(s: str) -> None:
    print(s, file=sys.stderr)


# --- install and check ------------------------------------------------------------------------------------------------
def settings_path(environ: Mapping[str, str]) -> Path:
    """A user's Claude Code settings, read from their environment `environ` (this process's, or the daemon's):
    `$CLAUDE_CONFIG_DIR/settings.json`, else `$HOME/.claude/settings.json`."""
    return Path(environ.get("CLAUDE_CONFIG_DIR") or Path(environ.get("HOME") or Path.home()) / ".claude") / \
        "settings.json"


def _read(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        doc = json.loads(path.read_text() or "{}")
    except ValueError as e:
        raise CliError(f"{path} is not valid JSON ({e}). Fix it, then run this again") from e
    if not isinstance(doc, dict):
        raise CliError(f"{path} holds no settings object. Fix it, then run this again")
    if not _hooks_shaped(doc.get("hooks", {})):     # the one check, so every reader below may walk them
        raise CliError(f"{path} holds hooks of the wrong shape: each event needs a list of entries, each with a list "
                       "of hooks. Fix it, then run this again")
    return doc


def _hooks_shaped(hooks) -> bool:
    """Claude Code's `hooks`: an object of events, each a list of objects, each with a list `hooks` of objects."""
    return isinstance(hooks, dict) and all(
        isinstance(entries, list) and all(
            isinstance(e, dict) and isinstance(e.get("hooks"), list) and all(isinstance(h, dict) for h in e["hooks"])
            for e in entries)
        for entries in hooks.values())


def managed_only(files=None) -> Path | None:
    """The managed settings file that allows managed hooks only, so a user's hook never loads; None when there is none,
    or it cannot be read."""
    for f in MANAGED if files is None else files:
        try:
            if f.is_file() and json.loads(f.read_text() or "{}").get("allowManagedHooksOnly") is True:
                return f
        except (OSError, ValueError, AttributeError):
            continue
    return None


def where(environ: Mapping[str, str]) -> tuple[Path, bool]:
    """The settings whose wake hook a run loads: (the managed file, True) where it allows managed hooks only, else
    (the user's settings, False)."""
    managed = managed_only()
    return (managed, True) if managed is not None else (settings_path(environ), False)


def installed(path: Path) -> bool:
    """Is the hook in the settings at `path`, in either form `command` writes?"""
    entries = _read(path).get("hooks", {}).get("UserPromptSubmit", [])
    return any(_is_wake(h.get("command")) for e in entries for h in e["hooks"])


def install(path: Path, cmd: str | None = None) -> bool:
    """Add the hook, with the command `cmd` (default: `mand wake` behind the guard), to the settings at `path` once,
    keeping everything else; a wake hook of the other form goes, so one run is never told twice. True when the file
    changed. The file is replaced in one rename: the runs that start the server at once each read a whole one."""
    from mandately.cli import check
    have = _read(path)
    cmd = cmd or command()
    kept = json.loads(json.dumps(have))
    entries = kept.get("hooks", {}).get("UserPromptSubmit")
    if entries is not None:
        for e in entries:
            e["hooks"] = [h for h in e["hooks"] if not (_is_wake(h.get("command")) and h.get("command") != cmd)]
        kept["hooks"]["UserPromptSubmit"] = [e for e in entries if e["hooks"]]
    want = check.settings_with_hooks(kept, _hooks(cmd))
    if want == have:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}")
    try:
        tmp.write_text(json.dumps(want, indent=2) + "\n")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)             # gone once renamed; left by nothing when the rename was refused
    return True


def given(environ: Mapping[str, str], err: Callable[[str], None], which=None) -> bool:
    """Add the hook for the user that runs the agents, from `mand mcp` in a run Multica's daemon started under Claude
    Code (the module's docstring). True when it is there now; a failure says why in one line and the server goes on."""
    if not environ.get("MULTICA_TASK_ID") or not environ.get("CLAUDECODE"):
        return False                            # a person's own session, or a runtime that is not Claude Code
    path = settings_path(environ)
    try:
        if install(path, command(which)):
            err(f"Added the wake hook to {path}. From the next run, a run that a person's word wakes is told to end "
                "at once.")
        return True
    except (CliError, OSError) as e:
        why = str(e).rstrip(".") or type(e).__name__
        err(f"The wake hook is not installed in {path}: {why}. Run mand wake install as this user.")
        return False


def options(verb, rules_opts) -> None:
    p = verb("wake")
    p.add_argument("action", nargs="?", choices=["install", "check"],
                   help="install: add the hook to this user's Claude Code settings; check: say whether it is there")
    p.add_argument("--print", action="store_true", dest="print_only",
                   help="with install: print the entry for a managed settings file instead of writing it")


def _ending(args) -> None:
    root = _root(args)
    args.ending = Ending(root, local.state_dir(root))


def cmd_wake(args) -> int:
    path = settings_path(os.environ)
    if args.action == "install" and args.print_only:
        _out(json.dumps({"hooks": _hooks()}, indent=2))
        return 0
    if args.action == "install":
        if install(path):
            _out(f"Added the wake hook to {path}. A run that a person's word wakes is now told to end at once.")
        else:
            _out(f"The wake hook is in {path} already. Nothing changed.")
        managed = managed_only()
        if managed is not None:
            _out(f"This machine's managed settings, {managed}, allow managed hooks only, so runs here load the hook "
                 "from that file alone. Put the entry `mand wake install --print` prints there.")
        _ending(args)
        return 0
    if args.action == "check":
        path, managed = where(os.environ)
        if not installed(path):
            _out(f"The wake hook is not in {path}, which allows managed hooks only. Put the entry `mand wake install "
                 "--print` prints there." if managed else
                 f"The wake hook is not in {path}. Run `mand wake install` as this user.")
            return 1
        why = idle(path, os.environ)
        if why:
            _out(f"The wake hook is in {path}, and does nothing: {why}. Run `mand wake install` as this user, with "
                 "`mand` on your PATH. It writes the path of `mand` into the hook.")
            return 1
        _out(f"The wake hook is in {path}, and runs Mandately.")
        return 0
    return main("" if sys.stdin.isatty() else sys.stdin.read(), cwd=args.repo)


COMMANDS = {"wake": cmd_wake}
