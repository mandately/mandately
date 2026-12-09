# SPDX-License-Identifier: BUSL-1.1
"""`mand init`'s command: its 3 questions and the pull request of the team's rules, which `cli/init.py` writes
(STK-3080); `mand start` runs it too (`run_init`)."""
from __future__ import annotations

import argparse
import difflib
from pathlib import Path

from mandately.cli import init, local
from mandately.cli.common import Ending, _out, _root
from mandately.cli.local import CliError

ANSWERS_EXAMPLE = """\
To answer without the questions (for a rehearsal or a script), pass --answers with a file like this:

  workspace: wexby-labs          # the Multica workspace, or none
  writes: watch                  # watch (only reads for a week) or on (posts its asks and the merge check at once)
  repos: [wexby-labs/api, wexby-labs/web]
  owner: [ann@wexby.test]         # names or emails as on the board
  deciders: []                   # may release, go and ship besides the owner
  agents: [Claude]
  new_agents: []                 # agents your board lacks yet: their files let mand agents push make them
  go_paths: [".mandately/*", ".github/workflows/*", "infra/*", "skills/*", ".claude/skills/*"]
  github: {ann@wexby.test: annsmith}   # a board email and that person's GitHub login
  signed: yes                    # do your agents' commits carry a co-author line (yes or no)
  tools: [goose]                 # tools that write your code, beyond the ones recognised already
  deploys: deployments           # deployments, releases, workflow or none
  environments: [production]     # with deployments: the environments that are deploys
  workflows: [deploy]            # with workflow: the workflows whose runs on main are deploys, by name or file
  fixes: {labels: [hotfix]}      # how a fix is marked: labels, projects or metadata; or none
  guides: {testing: docs/testing.md, design-system: ""}   # a path or a link, or "" for a starter to fill in
"""


def _ask(prompt: str, suggestion: str) -> str:
    _out("\n" + prompt)
    try:
        got = input(f"    {f'[{suggestion}] ' if suggestion else ''}> ")
    except EOFError as e:
        raise CliError("The questions stopped before the end. Nothing was written.") from e
    return got.strip() or suggestion


def _diff(pack: Path, files: dict[str, str]) -> str:
    out = []
    for name, text in files.items():
        new = name not in init.PACK_FILES
        before = [] if new else init.pack_text(pack, name).splitlines(keepends=True)
        out += difflib.unified_diff(before, text.splitlines(keepends=True), "/dev/null" if new else f"pack/{name}",
                                    f".mandately/{name}")
    return "".join(out)


def _init_workspace(args) -> str:
    """The workspace init reads: `--workspace`, else the one the multica CLI is signed in to; '' for git only."""
    said = (args.workspace or "").strip()
    return "" if said.lower() == "none" else said or init.login_workspace()


def cmd_init(args) -> int:
    opened = run_init(args)
    if opened is not None and opened.pushed:
        root = _root(args)                  # a stack from mand up starts its watch on the run after the merge
        args.ending = Ending(root, local.state_dir(root), stack=True)
    return 0


def run_init(args, show: bool = True, pack_suggestion: str = "default", agents_sign: bool = False):
    """mand init's questions and its pull request: the `init.Opened`, or None when the person said no. `mand start`
    runs it without the diff and the confirmation (`show` False), since its next question is the merge, and suggests
    the pack that fits the people it invited (`pack_suggestion`). Its agents are Claude Code runs it set up, whose
    commits carry a co-author line unless a team turns it off (`agents_sign`), so it gives no caveat on agent shares."""
    root = _root(args)
    if not local.repo_root(root):
        raise CliError("Run mand init inside the git repository that should hold your rules.")
    choose = args.pack is None and not args.answers      # the first question picks it
    pack_name = args.pack or "default"
    pack = init.pack_dir(pack_name)
    pack_paths = init.pack_go_paths(pack)
    start = init.base_for(root, args.branch, push=not args.no_push)     # what would stop it, before any question
    guides, on_base = init.load_guides(pack), init.on_base_of(root, start.ref)
    if args.answers:
        answers = init.Answers.from_file(Path(args.answers), guides, on_base, start.branch)
        facts = init.read_board(answers.workspace)
        if answers.workspace and facts.note:
            raise CliError(init.board_unread(facts.note, "leave workspace out of the answers file"))
        if answers.writes is None and answers.workspace:
            answers.writes = facts.history is False
    else:
        workspace = _init_workspace(args)
        answers, facts = init.interview(_ask, _out, root, pack_paths, choose_pack=choose, workspace=workspace,
                                        user=init.gh_user, owner=getattr(args, "owner", None) or "",
                                        pack_suggestion=pack_suggestion)
        if choose:
            pack_name = answers.pack
            pack = init.pack_dir(pack_name)
            guides = init.load_guides(pack)
    if agents_sign and not answers.signed:
        answers.signed = "yes"
    files = init.answered_files(pack, answers, facts)
    init.check_files(files)
    if show:
        _out("\nYour answers, as a change to the pack:\n")
        _out(_diff(pack, files))
    for caveat in (init.undercount(answers), init.unmarked_fixes(answers)):
        if caveat:
            _out(caveat + "\n")
    if show and not args.answers and not args.yes:
        where = local.github_repo(root) or "origin"
        verb = "Make the branch" if args.no_push else f"Open a pull request on {where}"
        if _ask(f"{verb} with these rules? Type y or n.", "y").lower() not in ("y", "yes"):
            _out("Nothing was written.")
            return None
    opened = init.open_pull_request(root, pack, pack_name, files, answers, facts, args.branch, push=not args.no_push,
                                    start=start, guides=guides)
    if show:
        if opened.url and opened.pushed and opened.next_step.startswith("Review"):
            _out(f"\nPull request opened: {opened.url}")
        _out(opened.next_step)
    if init.wrote_starter(answers):
        _out(init.STARTERS)
    return opened


def options(verb, rules_opts) -> None:
    p = verb("init", epilog=ANSWERS_EXAMPLE, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pack", help="the pack your rules start from: default, solo, team or regulated (without it, "
                                  "the first question asks)")
    p.add_argument("--answers", metavar="FILE", help="take the answers from FILE instead of asking")
    p.add_argument("--workspace", metavar="SLUG", help="the Multica workspace to read (default: the one the multica "
                                                       "CLI is signed in to); none reads git only")
    p.add_argument("--branch", default="mandately/init", help="the branch for the pull request")
    p.add_argument("--no-push", action="store_true", help="make the branch here; push it yourself")
    p.add_argument("--yes", action="store_true", help="open the pull request without asking first")
    p.add_argument("--owner", metavar="EMAIL", help="who is accountable, suggested at the question (default: you, "
                                                    "as the board or GitHub knows you)")


COMMANDS = {"init": cmd_init}
