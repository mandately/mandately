# SPDX-License-Identifier: BUSL-1.1
"""`mand skills check` and `mand skills push`: the team's skills in `skills/<name>/SKILL.md`, or in
`.claude/skills/<name>/SKILL.md` (core.skills), as merged on main, made workspace skills on the board and given to the
agents whose definition names them (STK-2732).

Why the board, though the skills may be in the repository's `.claude/skills`: Multica's daemon starts each agent's run
in a folder of its own, with the repository beneath it, so a run never loads the repository's `.claude` (STK-2680).
Sessions people start by hand in the repository keep reading the files there.

The skills are created from the files, not imported from the repository's address: a private repository's address
needs a GitHub login on the board's server, and an import takes the default branch as it is when it runs, where a push
sends the commit this command read and records it.

`check` lists each skill and each agent that holds the wrong ones, and exits 1 when anything differs. `push` makes or
updates each skill that differs, sets which agents hold the team's skills, names each agent it gave a skill to or took
one off, and records on the ledger each skill's version, its commit and the agents holding it, so the watch stamps them
on each run. It writes nothing when the board already has it all, so the schedule runs it every few minutes. With the
board's writes off it pushes nothing, says what it would push, and exits 0, so the schedule's pass does not fail in the
watch week. `mand agents push` sets who holds the team's skills too, by the same definitions (`record` is shared).

Multica lets only an agent's owner or a workspace admin change its skills. When the login is neither (the schedule's
Mandately account, a plain member), the board refuses those changes (HTTP 403, `NotAllowed`): the push still sends
every skill's content, leaves those agents as they are, records only the holders the board has, and exits 0. It names
the agents that wait and who may give them their skills once, and says it again only when the waiting set changes (the
ledger's mark `WAITING`). An admin login's next pass gives them.

The stack's page pushes one skill the same way (Agents > Skills' Push to the board, STK-4501): `sync` with `only`, this
command's own steps for that skill alone, through the watch's board connection under the lock its pass holds, kept on
the ledger as the person who asked (cli/agents.py `api_skill_push`).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from mandately.adapters.base import offers, refusal
from mandately.cli.common import _ledger, _out, _root, _rules


def options(verb, rules_opts) -> None:
    p = verb("skills")
    p.add_argument("action", choices=["check", "push"],
                   help="check: what differs, changing nothing; push: update the board's skills from the files")
    rules_opts(p)


def files(root: Path, unmerged: bool) -> tuple[dict[str, bytes], dict[str, str | None]]:
    """({path: bytes} for each file under skills/ and .claude/skills/ (core.skills `DIRS`), {skill folder: the commit of
    main that last changed it}): as merged on origin's main branch, or in the working copy with --unmerged (no commits
    then)."""
    from mandately.cli import local
    from mandately.core import skills
    if unmerged:
        found = {}
        for d in skills.DIRS:
            base = root / d
            if base.is_dir():
                found.update({p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(base.rglob("*"))
                              if p.is_file()})
        return found, {}
    ref = f"origin/{local.main_branch(root)}"
    found = {path: local.show(root, ref, path) for d in skills.DIRS
             for path in local.tree(root, ref, d, recursive=True)}
    folders = {at[0] for at in map(skills.folder_of, found) if at}
    return found, {f: local.git(root, "log", "-1", "--format=%H", ref, "--", f":(literal){f}/", check=False) or None
                   for f in sorted(folders)}


def team_names(root: Path, unmerged: bool) -> set[str]:
    """The names of the team's skills: the folders under skills/ and .claude/skills/ that hold a SKILL.md. Read from the
    paths alone, one listing of each folder on main, never each file's bytes and history (`files`): Agents' menu count
    asks it on every call, 77 git commands for the stack's skills before (STK-4288)."""
    from mandately.cli import local
    from mandately.core import skills
    if unmerged:
        paths = list(files(root, True)[0])
    else:
        ref = f"origin/{local.main_branch(root)}"
        paths = [path for d in skills.DIRS for path in local.tree(root, ref, d, recursive=True)]
    return {at[0].rsplit("/", 1)[1] for at in map(skills.folder_of, paths) if at and at[1] == skills.MAIN}


WAITING = "skills.waiting"          # the ledger's mark: the agents whose skills the board refused this login, last named


def _names(held: list[str] | set[str]) -> str:
    return ", ".join(sorted(held)) or "none"


def _and(names: list[str] | set[str]) -> str:
    names = sorted(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def board_version(k: dict | None) -> str | None:
    """The version of the team's skill the board's skill `k` holds, as its last push marked it; None for none."""
    return (((k or {}).get("config") or {}).get("mandately") or {}).get("version")


def send(board, s, commit: str | None, live_skills: dict[str, dict]) -> None:
    """Make or update the team's skill `s` on the board, from `commit` of main, and keep what the board now has in
    `live_skills` ({name: the board's skill}). Raises CliError when the board takes it only in part."""
    from mandately.adapters.base import WritesOff
    from mandately.cli.local import CliError
    config = {"mandately": {"path": s.path, "version": s.version, "commit": commit}}
    try:
        sid = board.put_skill(s.name, s.description, s.content, s.files, config,
                              (live_skills.get(s.name) or {}).get("id"))
    except (WritesOff, ValueError) as e:
        raise CliError(f"{str(e).rstrip('.')}. Nothing was pushed for {s.name} or after it.") from e
    live_skills[s.name] = {**(live_skills.get(s.name) or {}), "id": sid, "name": s.name, "config": config}


def record(names: set[str], live_skills: dict[str, dict], held_by: dict[str, list[str]], at: datetime, by,
           ledger) -> None:
    """Put on the ledger, for each of the team's skills `names` on the board, the version the board holds and the agents
    holding it as the board has them now (`held_by`: {actor id: its skills, by name}). Records nothing for a skill
    whose last push already says so."""
    from mandately.core import skills
    for n in sorted(names):
        mark = ((live_skills.get(n) or {}).get("config") or {}).get("mandately") or {}
        if mark.get("version"):
            skills.pushed(n, mark["version"], [a for a, held in held_by.items() if n in held], mark.get("commit"), at,
                          by, ledger, mark.get("path"))


def moves(live_agents: list[dict], held_by: dict[str, list[str]], ours: set[str]) -> dict[str, tuple[set, set]]:
    """{skill: (the agents given it, the agents it was taken off), by name} for each of the team's skills `ours` that
    moved between the board's agents as read (`live_agents`) and as they are now (`held_by`: {actor id: its skills})."""
    out: dict[str, tuple[set, set]] = {}
    for a in live_agents:
        was, now = set(a["skills"]), set(held_by.get(a["actor"], a["skills"]))
        for n in (now - was) & ours:
            out.setdefault(n, (set(), set()))[0].add(a["name"])
        for n in (was - now) & ours:
            out.setdefault(n, (set(), set()))[1].add(a["name"])
    return out


def moved_line(name: str, gave: set[str], took: set[str]) -> str:
    """`testing: given to claude, taken off scout.`"""
    parts = ([f"given to {_and(gave)}"] if gave else []) + ([f"taken off {_and(took)}"] if took else [])
    return f"{name}: {', '.join(parts)}."


def cmd_skills(args) -> int:
    from mandately.cli import local
    from mandately.cli.local import CliError
    if args.action == "push" and args.unmerged:
        raise CliError("Nothing was pushed. A push sends only the skills merged on main, so each change has its pull "
                       "request and the owner's go. To try the files in skills/, run mand skills check --unmerged.")
    root = _root(args)
    _, rules = _rules(args, root)
    return sync(root, rules, args.action,
                lambda: local.connect({k: v for k, v in local.load_connections(rules).items() if k == "board"})[0],
                lambda: _ledger(args, root)[0], unmerged=args.unmerged)


# How the agents that wait are told who may give them their skills: the command's person signs in again; the stack's
# page pushes with the watch's own Multica login (cli/agents.py `AGAIN`).
GIVE = {False: "To give these agents their skills, sign in as a workspace admin and run mand skills push or mand agents "
               "push. This is said once, until the agents that wait change.",
        True: "Mandately pushes with its own Multica account: make it an admin of your workspace, then push again."}


def one(live: list[str], new: list[str], name: str) -> list[str] | None:
    """An agent's skills once only the skill `name` moves as `new` (core.skills `assign`'s) says, the rest as the board
    has them (`live`); None when `name` stays as it is."""
    if (name in live) == (name in new):
        return None
    return [s for s in live if s != name] + ([name] if name in new else [])


def sync(root: Path, rules: Path, action: str, connect, open_ledger, *, unmerged: bool = False,
         only: str | None = None, by=None, say=None, page: bool = False) -> int:
    """`mand skills check` or `push` (`action`) for the team's skills merged on main in `root` (or the working copy's,
    `unmerged`), under the rules in `rules`. With `only`, the one skill it names, as the stack's page pushes one
    (Agents > Skills' Push to the board, STK-4501): its text to the board where the board holds another version, and it
    given to or taken off each agent as its file names it, every other skill as the board has it. `connect()` gives the
    board connection and `open_ledger()` the ledger a push records on; `by` is who the ledger names (the login's account
    without), `say` takes each line (the terminal without), and `page` words a refusal for the stack's page: there, a
    push with writes off is refused, never said as what it would send. 1 when a check finds a difference, else 0;
    CliError for a refusal, named."""
    from mandately.adapters.base import NotAllowed, WritesOff
    from mandately.cli import local
    from mandately.cli.local import CliError
    from mandately.core import agents, skills
    from mandately.core.events import Actor
    from mandately.core.policy import PolicyError
    say = say or _out
    found, commits = files(root, unmerged)
    try:
        team = skills.load(found)
        defs = agents.load({p: t for p, (t, _) in local.agent_files(root, unmerged).items()})
    except PolicyError as e:
        raise CliError(f"Your skills or agents have a mistake in {e}. Fix it by pull request, then run this "
                       "again.") from e
    if only is not None and not any(s.name == only for s in team):
        raise CliError(f"No skill in {skills.DIR}/ or {skills.DIRS[1]}/ on main is called {only}. Your skills: "
                       + (", ".join(sorted(s.name for s in team)) or "none") + ".")
    board = connect()
    if not offers(board, "agents"):
        raise CliError("Your connections name no board that keeps skills, so there is nothing to check.")
    live_skills = {k["name"]: k for k in board.skills()}
    pushed_before = {n for n, k in live_skills.items() if (k.get("config") or {}).get("mandately")}
    names = {s.name for s in team}
    ours = names | pushed_before
    if not ours:
        say(f"No skills in {skills.DIR}/ or {skills.DIRS[1]}/ on main. Add one by pull request, as "
            f"{skills.DIR}/<name>/{skills.MAIN}.")
        return 0

    shown = [s for s in team if only is None or s.name == only]
    stale = [s for s in shown if board_version(live_skills.get(s.name)) != s.version]
    live_agents = board.agents()
    by_name = {d.name.lower(): d for d in defs}
    wrong = []                              # (agent, the skills it gets) for each agent holding the wrong ones
    for a in live_agents:
        d = by_name.get(str(a.get("name") or "").lower())
        new = skills.assign(a["skills"], d.skills if d else None, names, ours)
        if new is not None and only is not None:
            new = one(a["skills"], new, only)
        if new is not None:
            wrong.append((a, new))
    pushing = action == "push"
    writes_off = refusal(board, "board") if pushing else None
    if page and writes_off is not None and (stale or wrong):
        raise CliError(f"{str(writes_off).rstrip('.')}. Nothing was pushed for {only or 'your skills'}.")
    if not pushing or (writes_off is not None and (stale or wrong)):
        for s in shown:
            say(f"{s.name}: up to date, version {s.version}." if s not in stale else
                f"{s.name}: not on the board yet. Run mand skills push." if s.name not in live_skills else
                f"{s.name}: differs from {s.path}. Run mand skills push.")
        for a, new in wrong:
            mine = ours if only is None else {only}
            say(f"{a['name']}: holds {_names(set(a['skills']) & mine)} of your skills, and its definition "
                f"gives it {_names(set(new) & mine)}. Run mand skills push.")
        if pushing:
            say("Nothing was pushed: your board's writes are off. Your skills reach your agents once your rules "
                "are on.")
            return 0
        return 1 if stale or wrong else 0

    ledger = open_ledger()
    by = by or board.account or Actor("mandately", "Mandately", "bot")
    for s in shown:
        if s in stale:
            send(board, s, commits.get(s.path), live_skills)
            say(f"{s.name}: pushed version {s.version}.")
        else:
            say(f"{s.name}: up to date, version {s.version}.")
    held_by = {a["actor"]: list(a["skills"]) for a in live_agents}
    waiting = []                            # (agent, the skills it gets) the board refused this login
    for a, new in wrong:
        try:
            board.update_agent(a["id"], skills=new)
        except NotAllowed:
            waiting.append((a, new))
            continue
        except (WritesOff, ValueError) as e:
            raise CliError(f"{str(e).rstrip('.')}. The skills are pushed; {a['name']} and the agents after it "
                           "keep the ones they had.") from e
        held_by[a["actor"]] = list(new)
    for n, (gave, took) in sorted(moves(live_agents, held_by, ours).items()):
        say(moved_line(n, gave, took))
    _say_waiting(waiting, ours if only is None else {only}, ledger, say, once=only is None, page=page)
    now = datetime.now(timezone.utc)
    record(names if only is None else {only}, live_skills, held_by, now, by, ledger)
    for n in sorted(pushed_before - names) if only is None else ():
        if skills.pushed(n, None, [], None, now, by, ledger):
            say(f"{n}: no longer in {skills.DIR}/ on main, so no agent holds it now. It stays in your "
                "workspace's skills until someone deletes it in Multica.")
    return 0


def _say_waiting(waiting: list[tuple[dict, list[str]]], ours: set[str], ledger, say=None, *, once: bool = True,
                 page: bool = False) -> None:
    """Name the agents whose skills the board refused this login, and who may give them: once for each waiting set
    (`once`; a push of one skill names them each time, and keeps the mark as it was)."""
    say = say or _out
    if once:
        mark = json.dumps(sorted([a["actor"], sorted(set(new) & ours)] for a, new in waiting)) if waiting else None
        if mark == ledger.marks(WAITING).get(WAITING):
            return
        ledger.set_mark(WAITING, mark)
    if not waiting:
        return
    for a, new in sorted(waiting, key=lambda w: w[0]["name"]):
        gets, loses = (set(new) & ours) - set(a["skills"]), (set(a["skills"]) & ours) - set(new)
        say(f"{a['name']}: waits" + (f" for {_and(gets)}" if gets else "")
            + (" and" if gets and loses else "") + (f" to have {_and(loses)} taken off" if loses else "") + ".")
    say("Multica lets only an agent's owner or a workspace admin change its skills, and this login is neither. "
        "Your skills' content is on the board all the same.")
    say(GIVE[page])


COMMANDS = {"skills": cmd_skills}
