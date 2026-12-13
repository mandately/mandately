# SPDX-License-Identifier: BUSL-1.1
"""`mand mcp`: Mandately's MCP server on stdin and stdout, for an agent's runtime to start (STK-2675). The protocol is
core.mcp, the twelve tools core.tools; this module only finds the repository, its merged rules, the role register, the
board, the git connection and the ledger the watch keeps.

Two ways it starts. Multica's daemon starts it in every run of an agent the workspace's MCP library gives it to (`multica
workspace mcp add`, then `multica agent mcp add`), in the run's own folder, with the repository cloned beneath it
(STK-2680); so when that folder is no repository, the server looks one and two folders down for the one whose main
branch holds `.mandately/`. Claude Code starts it in a session a person starts by hand, from the repository's `.mcp.json`
that `mand init` writes. Either way the token is the one the process already holds: in a Multica run, the agent's own.
In a run the daemon started under Claude Code, it first adds the wake hook for the user that runs it (cli/wake.py
`given`), so wherever Mandately's server is given to agents, the hook is too (STK-3312).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from mandately.cli.common import _fetch_warning, _state

# What `mand init` writes into `.mcp.json` for sessions started by hand, and what a team adds to Multica's MCP library.
SERVER = {"command": "mand", "args": ["mcp"]}
NAME = "mandately"          # its name there, and in `.mcp.json`


def library_server(board) -> dict | None:
    """Mandately's server in the workspace's MCP library, as {"id": its id, or None while the library lacks it}; None
    for a board with no library to read, which leaves the agents' servers as they are."""
    from mandately.adapters.base import offers
    from mandately.adapters.http import HttpError
    if not offers(board, "agents"):
        return None
    try:
        listed = board.mcp_servers()
    except HttpError as e:
        if e.status in (404, 405):
            return None
        raise
    hit = [s for s in listed if s["name"] == NAME or s["config"] == SERVER]
    return {"id": hit[0]["id"] if hit else None}


def find_repo(start: Path) -> Path | None:
    """The repository the server works in: the one holding `start`, else one or two folders below it (where Multica's
    daemon clones it), preferring one whose main branch holds `.mandately/`."""
    from mandately.cli import local
    root = local.repo_root(start)
    if root:
        return root
    found = []
    for pattern in ("*/.git", "*/*/.git"):
        found += sorted(p.parent for p in start.glob(pattern))
    ruled = [r for r in found if local.has_origin(r) and local.git(
        r, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{local.main_branch(r)}:{local.DIR}/people.yml",
        check=False)]
    return (ruled or found or [None])[0]


def context(args):
    """What the tools need, built at the first call. Raises CliError naming what is missing."""
    from mandately.cli import local
    from mandately.cli.local import CliError
    from mandately.core import brief, tools
    from mandately.core import control as core_control
    start = Path(args.repo).resolve() if args.repo else Path.cwd()
    root = find_repo(start)
    if root is None:
        raise CliError(f"No git repository in {start} or the folders below it. Start the server in the repository "
                       "that holds your rules, or give it -C <folder>")
    state = _state(args, root)
    rules = (local.rules_dir(root, True, root / local.DIR) if args.unmerged else
             local.merged_rules(root, state / "mcp-rules", warn=_fetch_warning))
    policy, conns = local.load_rules(rules), local.load_connections(rules)
    if "board" not in conns:
        raise CliError("Your connections name no board, so there is no issue to read")
    board, _ = local.connect({"board": conns["board"]})
    forge, no_forge = None, "your connections name no git connection, so there is nowhere to open a pull request"
    if "git" in conns:                  # only `propose` needs it: the other tools work on without it
        try:
            _, forge = local.connect({"git": conns["git"]})
        except CliError as e:
            no_forge = f"the git connection did not connect ({str(e).rstrip('.')})"
    prefix = (board.issue_prefix if board is not None else None) or None
    branch = local.git(root, "branch", "--show-current", check=False)
    ledger, no_ledger = watch_ledger(state)
    control = conns["board"].get("control") or (core_control.at_issue(ledger) if ledger is not None else None)
    return tools.Context(policy=policy, board=board, env=dict(os.environ), repo=local.github_repo(root),
                         branch_issue=brief.issue_key(branch, prefix), on=conns["board"].get("writes") is True,
                         forge=forge, no_forge=None if forge else no_forge, ledger=ledger, no_ledger=no_ledger,
                         roles=local.roles(root, args.unmerged), keys=key_names(rules, policy), control=control,
                         folders=tuple(folders(start, root)))


def folders(start: Path, root: Path) -> list[Path]:
    """The repositories `review` reads a commit in (core.review `engine_lines`): the server's own, those one and two
    folders below where it started (where Multica's daemon clones each), and those beside the clone the server's own is
    a worktree of (an agent's other clones, STK-5622)."""
    from mandately.cli import local
    near = [p.parent for pattern in ("*/.git", "*/*/.git") for p in sorted(start.glob(pattern))]
    common = local.git(root, "rev-parse", "--path-format=absolute", "--git-common-dir", check=False)
    near += sorted(p.parent for p in Path(common).parent.parent.glob("*/.git")) if common else []
    return list(dict.fromkeys([root, *near]))


def key_names(rules: Path, policy) -> list[str] | None:
    """The names of the keys keys.yml lists, for the Planner's draft (core.plans); None when the file does not read."""
    from mandately.core.policy import PolicyError
    from mandately.evidence import rotation
    try:
        return list(rotation.load(rules, policy).listed)          # the team's own, not the stack's (STK-3321)
    except PolicyError:
        return None


def watch_ledger(state: Path):
    """(the ledger `mand watch` keeps in the state folder `state`, None), for `inbox`, `explain`, `heal` and `rerun`;
    (None, why not) when there is none there, or it is at another schema. It never creates or migrates one: a run away
    from the watch gets a refusal from `inbox`, not an empty inbox, and the other three send their call to the watch
    (core.tools `_send`)."""
    from mandately.cli import local
    from mandately.cli.local import CliError
    from mandately.cli.upgrade import ledger_schema
    from mandately.core.ledger import SCHEMA_VERSION
    path = local.ledger_file(state)
    if local.ledger_url():
        from mandately.adapters import postgres
        where = f"the Postgres database at {local.ledger_name(state)}"
        try:
            with local._PostgresErrors():
                schema = postgres.schema_of(local.ledger_url())
            if schema is None:
                return None, (f"it is still the file {path}, which mand watch copies into {where}" if path.is_file()
                              else f"there is none in {where}")
            if schema != SCHEMA_VERSION:
                return None, f"the one in {where} is at schema {schema}, and this Mandately reads schema " \
                             f"{SCHEMA_VERSION}"
            return local.open_ledger(state), None      # at SCHEMA_VERSION: opening it writes nothing
        except CliError as e:
            return None, str(e).rstrip(".")
    if not path.is_file():
        return None, f"there is none in {state}"
    schema = ledger_schema(path)
    if schema != SCHEMA_VERSION:
        return None, f"the one in {state} is at schema {schema}, and this Mandately reads schema {SCHEMA_VERSION}"
    return local.open_ledger(state), None         # at SCHEMA_VERSION: opening it writes nothing


def cmd_mcp(args) -> int:
    from mandately import __version__
    from mandately.cli import wake
    from mandately.core import mcp, tools
    wake.given(os.environ, lambda s: print(s, file=sys.stderr))   # the agents' machine has the wake hook (STK-3312)
    mcp.Server(tools.TOOLS, lambda: context(args), tools.INSTRUCTIONS, __version__).serve(sys.stdin, sys.stdout)
    return 0


COMMANDS = {"mcp": cmd_mcp}
