# SPDX-License-Identifier: BUSL-1.1
"""`mand brief`: a session's brief, put back by Claude Code's one hook after a compaction.

`mand init` adds one hook to the repository's `.claude/settings.json` (`HOOKS` below):
    SessionStart, source `compact`    `mand brief`    tells Claude, again, which issue the session works on: its state,
                                                      its class and whose word it needs, its consent, and the paths
                                                      that always need the owner's go; a branch that names no issue
                                                      is reminded to name one

Claude Code runs it with the hook's JSON on stdin and adds what it prints to the session, after it compacts the
conversation and the earlier brief with it. It is for sessions a person starts by hand: a run Multica's daemon starts
never loads a repository's hooks (STK-2680), and an agent asks for its brief through Mandately's tools (STK-2675).

Which issue: the key in the branch name (`WX-12-mirror`). The rules: the ones merged on main. The issue: read live from
the board with the developer's own login (`Board.history`) and replayed through the engine into a ledger in memory. It
posts nothing and writes nothing.

It is silent in the watch week: it speaks only once the rules are on, which is the board connection's `writes: true` in
the merged connections.yml. Until then, and in a repository whose rules are not merged, it prints nothing. It is silent
too while a `watch` stands on the control issue (connections.yml's board `control:`, core.control): it replays that
issue's history from the board as it replays the session's, and never reads the watch's ledger.

It never refuses. The rules are enforced at the release, the dispatch and the merge check (the owner, 2026-11-03); the brief
only reminds a session of them. When it cannot read the board, it says so once, on stderr, and the session goes on.

The hooks of earlier versions (`mand check session`, `prompt` and `tool`) are gone: `settings_with_hooks` removes them
from a settings file, and `mand check` stays a command that answers nothing, so a repository that still has them sees
no error until its settings are updated.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mandately.cli import local
from mandately.cli.local import CliError
from mandately.core import brief as core_brief
from mandately.core import control as core_control

# The hook `mand init` writes into .claude/settings.json. A hook that fails or times out lets the session go on.
# A person without `mand` installed is left alone rather than shown a hook error after every compaction.
GUARD = "command -v mand >/dev/null 2>&1 || exit 0; "
HOOKS = {
    "SessionStart": [{"matcher": "compact",
                      "hooks": [{"type": "command", "command": GUARD + "mand brief", "timeout": 30}]}],
}
# What earlier versions of `mand init` wrote, removed by `settings_with_hooks` whatever event they sit under.
RETIRED = frozenset(GUARD + f"mand check {event}" for event in ("session", "prompt", "tool"))


# --- the session's place: repository, branch, issue -----------------------------------------------------------------
def repo_root(path: Path) -> Path | None:
    """The repository holding `path`."""
    p = path
    while not p.exists() and p != p.parent:
        p = p.parent
    if p.is_file():
        p = p.parent
    r = subprocess.run(["git", "-C", str(p), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


# --- the brief ------------------------------------------------------------------------------------------------------
# The words are the core's (core.brief), shared with the `brief` tool of Mandately's MCP server.
_rights, bounds, brief_text, issue_key = (core_brief._rights, core_brief.bounds, core_brief.brief_text,
                                         core_brief.issue_key)


@dataclass
class Env:
    """What the brief reads from outside, swappable in tests."""
    connect: Callable[[dict], tuple] = local.connect


def brief(root: Path, env: Env) -> str | None:
    """The brief for a session in `root`; None while Mandately is not on here: no rules merged on main, the rules not
    on yet (the board connection's `writes` is not true), or a `watch` standing on the control issue."""
    try:
        rules = local.merged_rules(root, local.state_dir(root) / "check-rules")
    except CliError:
        return None
    conns = local.load_connections(rules)
    if (conns.get("board") or {}).get("writes") is not True:
        return None                             # the watch week: the rules are not on yet
    policy = local.load_rules(rules)
    board, _ = env.connect({"board": conns["board"]})
    control = conns["board"].get("control") or core_control.find(board)[0]
    if control and core_control.levers(control, core_brief.replay(board.history(control), policy,
                                                                  control_issue=control)).watching:
        return None                             # back to the watch week, said on the control issue
    prefix = board.issue_prefix or None
    key = issue_key(local.git(root, "rev-parse", "--abbrev-ref", "HEAD", check=False) or "", prefix)
    row, ledger = core_brief.read(board, key, policy, control=control) if key else (None, core_brief.replay([], policy))
    return brief_text(key, prefix, row, policy, ledger)


def main(stdin: str, env: Env | None = None, err=None, cwd: str | None = None) -> int:
    """Print the brief: as the hook's JSON when Claude Code runs it, as text when a person does. Exit 0; when the board
    could not be read, say why on stderr and exit 1, which Claude Code shows once and lets the session go on."""
    env = env or Env()
    try:
        payload = json.loads(stdin or "{}")
        root = repo_root(Path(cwd or payload.get("cwd") or os.getcwd()).resolve())
        text = brief(root, env) if root else None
    except Exception as e:      # the brief is a reminder: a failure leaves the session as it is
        why = str(e).rstrip(".") or type(e).__name__
        (err or _stderr)(f"Mandately could not write the brief ({why}). The session goes on without it, and the "
                         "merge check still decides the merge.")
        return 1
    if text and payload.get("hook_event_name"):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    elif text:
        print(text)
    return 0


def _stderr(s: str) -> None:
    print(s, file=sys.stderr)


def settings_with_hooks(existing: dict | None, add: dict | None = None) -> dict:
    """`.claude/settings.json` with Mandately's hook added once and the hooks of earlier versions removed, everything
    else kept: what `mand init` writes. `add` names other hooks to add the same way (`mand wake install`'s)."""
    doc = json.loads(json.dumps(existing or {}))
    hooks = doc.setdefault("hooks", {})
    for event in list(hooks):
        kept = []
        for entry in hooks[event]:
            inner = entry.get("hooks", []) if isinstance(entry, dict) else []
            left = [h for h in inner if not (isinstance(h, dict) and h.get("command") in RETIRED)]
            if len(left) == len(inner):
                kept.append(entry)
            elif left:
                kept.append({**entry, "hooks": left})
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    for event, entries in (HOOKS if add is None else add).items():
        have = hooks.setdefault(event, [])
        for entry in entries:
            cmds = {h["command"] for h in entry["hooks"]}
            if not any(cmds & {h.get("command") for h in e.get("hooks", [])} for e in have):
                have.append(json.loads(json.dumps(entry)))
    return doc


def cmd_brief(args) -> int:
    return main("" if sys.stdin.isatty() else sys.stdin.read(), cwd=args.repo)


def cmd_check(args) -> int:
    return 0


def options(verb, rules_opts) -> None:
    # The hooks of earlier versions still run `mand check <event>` until a repository's settings are updated: it stays
    # a command, unlisted, that answers nothing.
    verb("check").add_argument("event", nargs="*")


COMMANDS = {"brief": cmd_brief, "check": cmd_check}
