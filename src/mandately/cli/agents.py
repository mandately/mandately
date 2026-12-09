# SPDX-License-Identifier: BUSL-1.1
"""`mand agents check` and `mand agents push`: the board's agents against their files in `.mandately/agents/`
(core.agents), as merged on main, the way the control plane's tools/agents.py keeps its own agents (STK-2675).

`check` lists each agent as up to date or what differs, and exits 1 when anything does. `push` sets what differs on the
board (instructions, role, model and skills), then records on the ledger the version each agent holds from now, so the
watch stamps it on each run. A push is a write: it needs the board connection's `writes: true`, and the board login of
the person who runs it. Pushing changes nothing in git: the files change by pull request, with the owner's go, so a push
sends only what is merged on main, and `--unmerged` is for `check` alone.

The team's own skills, in `skills/` (cli/skills.py), follow the same files: a push gives each agent the ones its file
names and takes off the ones it does not, names each agent it gave a skill to or took one off, and records the holders
on the ledger, so an agent file's change and its push carry who holds a skill. A skill merged in `skills/` and not on
the board yet goes there in the same push. `mand skills push` sends the skills' content, and gives them too when its
login may change agents.

A team that starts from nothing has no agents yet (STK-2804). `push` makes each agent a file names and the board lacks,
on the workspace's one online Claude Code runtime (or the one `--runtime` names), open to every member, then sets it
like any other. It gives each agent Mandately's MCP server (cli/mcp.py `SERVER`), first adding it to the workspace's MCP
library when the library lacks it; `check` names an agent that lacks it. A board with no MCP library to read (an older
Multica) is left as it is. A file whose agent the board has under another name (`joined`: by the id people.yml's
aliases give it, or as `Conductor (Claude Opus 5.5)` is Conductor) is named and left as it is, never made a second time.

A run starts in a checkout of a repository the workspace registers, and in an empty folder without one (STK-3019: the
first run of the rehearsal from nothing could not read its brief). So `push` registers each repository of the rules'
git connection the workspace lacks, as `multica repo add` does. With writes off, or a login Multica refuses the change
(a member), it says the command to run by hand instead, and pushes the rest.

The stack's page pushes one agent the same way (Agents' Push to the board, STK-3122): `sync`, this command's own steps,
through the watch's board connection under the lock its pass holds, kept on the ledger as the person who asked, and
sending the team's skills that agent's file names when the board holds an older version, as `mand skills push` does.

Its calls (cli/page.py): `/api/agents` is Agents (`data`, STK-3077): every agent of the team with its file, its roles,
where it runs, its skills and its last 14 days (core.metrics `agent_runs`), the board read with the signed-in person's
own Multica token (signin `board_reader`), never the watch's; its Roles and Skills tabs draw from the same read
(STK-3727: the register with the control issue's capacity word and routing.yml's seats, `register_rows` and
`routing_rows`; each skill's folder and holders), and each setting the tabs draw (`settings`) with each role's and
agent's text (`texts`), read in the call. Push to the board (`/api/agents/push`, STK-3122) does what `mand agents push` does for one agent
(`sync`), through the watch's board connection under the lock its pass holds, as Try again now posts, and keeps the push
on the ledger as the person who asked; a skill's own Push to the board (`/api/skills/push`, STK-4501) does what `mand
skills push` does for that one skill (cli/skills.py `sync`, `only`) the same way, and each skill's row gives the
version the board holds beside its file's (`board`) and the board's agents that hold it (`board_holders`), from the
person's read of the board. A skill's text (`/api/skill`) changes as a pull request of its files in its own
folder (`skills/` or `.claude/skills/`), checked as `mand skills` reads it (core.skills `parse`); it opens on its own
branch, never in the Library's shared draft.

What it changes (STK-4071, outcome 2's item 9): each key of an agent's file, a role's file, a skill's SKILL.md and
routing.yml is one setting (`FIELDS`, by the kind of file: `agents/<agent>.md`, `roles/<role>.md`,
`skills/<name>/SKILL.md`; `FILES_ONLY` names each name, which its file is named by), opened through `/api/pull-request`
as any setting is (a skill's as a change of its files, cli/admin.py `_skill_setting`). A role's, an agent's and a
skill's text is one pattern, its text below the front matter (a skill's files whole, as today's Change its text), and a
new file is /api/setting's `create` from `starters`. The page's check refuses a changed role's or agent's model that
prices.yml lacks, a zone zones.yml does not name and a role's agent no file names (`checked`, `page.Screen.checks` by
pattern); routing.yml's own refusals are its loader's. The Library's editors of these files have no address since
mandately d65db2f9 (STK-4288, after outcome 2's parity read, STK-4077): a role's and an agent's page is the app's
(`lib:roles:<path>`, `lib:agents:<path>`), Open its file is the file's page in Settings > Files, and a setting here is
how a key changes, as a pull request.

For a change here: Agents > Agents, Roles and Skills (admin/agents.js, STK-3727) are three tabs over one `/api/agents`
read, held on the `agents_board` fixture (tests/screens/test_agents.py) for the canvas's four AppAgents scenarios; the
Library's Roles and Agents lists are those tabs now (admin/agents.js fills shell.js `MOVED`: `go('lib:roles')` lands on
`area:roles`, a role's file stays `lib:roles:<path>` under it), and the headless registry leaves a moved view to its new
place.
"""
from __future__ import annotations

from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path

from mandately.adapters.base import offers, refusal
from mandately.cli import page
from mandately.cli.common import Ending, _err, _ledger, _out, _root, _rules, _state
from mandately.core import setup_check
from mandately.core.yamlio import yaml_load


def options(verb, rules_opts) -> None:
    p = verb("agents")
    p.add_argument("action", choices=["check", "push"],
                   help="check: what differs, changing nothing; push: update the agents from the files")
    p.add_argument("names", nargs="*", metavar="NAME", help="only these agents (default: every file)")
    p.add_argument("--runtime", metavar="NAME", help="the runtime a new agent runs on, by name or id, when the "
                                                     "workspace has more than one for Claude Code online")
    rules_opts(p)


def cmd_agents(args) -> int:
    from mandately.cli import local
    from mandately.cli.local import CliError
    if args.action == "push" and args.unmerged:
        raise CliError("Nothing was pushed. A push sends only the agent files merged on main, so each change has its "
                       "pull request and the owner's go. To try the files in .mandately/, run mand agents check "
                       "--unmerged.")
    root = _root(args)
    _, rules = _rules(args, root)
    code = sync(root, rules, args.action, args.names,
                lambda: local.connect({k: v for k, v in local.load_connections(rules).items() if k == "board"})[0],
                lambda: _ledger(args, root)[0], unmerged=args.unmerged, runtime=args.runtime)
    if args.action == "push" and not code:
        args.ending = Ending(root, _state(args, root))
    return code


# How a refusal ends: the command's person signs in again; the stack's page pushes with the watch's own Multica login.
AGAIN = {False: ("Make the Mandately account an admin of your workspace, then run this again.",
                 "Sign in as one of them, then run this again."),
         True: ("Make the Mandately account an admin of your workspace, then push again.",
                "Mandately pushes with its own Multica account: make it an admin of your workspace, then push again.")}


def sync(root: Path, rules: Path, action: str, names: list[str], connect, open_ledger, *, unmerged: bool = False,
         runtime: str | None = None, by=None, say=None, fresh: bool = False, page: bool = False) -> int:
    """`mand agents check` or `push` (`action`) for the agent files merged on main in `root` (or the working copy's,
    `unmerged`), under the rules in `rules`, for the agents `names` names (every file without). `connect()` gives the
    board connection and `open_ledger()` the ledger a push records on; `by` is who the ledger names (the login's
    account without), `say` takes each line (the terminal without). With `fresh`, a push also sends the team's skills
    its agents hold whose content differs on the board, after the agents, as `mand skills push` does (the stack's Push
    to the board, STK-3122); `page` words a refusal for the stack's page. 1 when a check finds a difference, else 0;
    CliError for a refusal, named."""
    from mandately.adapters.base import NotAllowed, WritesOff
    from mandately.cli import local, mcp
    from mandately.cli import skills as skills_cli
    from mandately.cli.local import CliError
    from mandately.core import agents, skills
    from mandately.core.events import Actor
    from mandately.core.policy import PolicyError
    from mandately.runner import zones
    say = say or _out
    admin_again, signin_again = AGAIN[page]
    found = local.agent_files(root, unmerged)
    try:
        defs = agents.load({p: t for p, (t, _) in found.items()})
        named = {z.name for z in zones.load(rules)}
    except PolicyError as e:
        raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e
    for d in defs:
        if d.zone and d.zone not in named:
            raise CliError(f"{d.file}: `zone` is {d.zone}, which zones.yml does not name. Fix it by pull request.")
    if names:
        want = {n.lower() for n in names}
        unknown = sorted(want - {d.name.lower() for d in defs})
        if unknown:
            raise CliError(f"No agent file names {unknown[0]}. The files name: "
                           + (", ".join(d.name for d in defs) or "nobody"))
        defs = [d for d in defs if d.name.lower() in want]
    if not defs:
        say(f"No agent files in {local.DIR}/{agents.DIR}/ on main. Add them by pull request: mand init writes "
            "one for each agent you name.")
        return 0
    board = connect()
    if not offers(board, "agents"):
        raise CliError("Your connections name no board that keeps agents, so there is nothing to check.")
    team = skills_cli.team_names(root, unmerged)
    listed = board.skills()
    known = {k["name"] for k in listed} if listed is not None else None
    live_skills = {k["name"]: k for k in listed or ()}
    ours = team | {k["name"] for k in listed or () if (k.get("config") or {}).get("mandately")}   # skills push's
    for d in defs:
        unknown = [s for s in d.skills or () if known is not None and s not in known and s not in team]
        if unknown:
            raise CliError(f"{d.file}: `skills` names {unknown[0]}, which is neither a skill of your workspace nor a "
                           "folder in skills/ on main. Fix it by pull request.")
    live_agents = board.agents()
    live = {a["name"].lower(): a for a in live_agents if a.get("name")}
    elsewhere = {k: a for k, a in agents.joined([d.name for d in defs], live_agents, _aliases(rules)).items()
                 if k not in live}
    pushing = action == "push"
    ledger = open_ledger() if pushing else None
    if pushing and by is None:
        by = board.account or Actor("mandately", "Mandately", "bot")
    server = mcp.library_server(board)
    stale = []                              # the team's skills to send after the agents (`fresh`)
    if pushing:
        new = [d for d in defs if d.name.lower() not in live and d.name.lower() not in elsewhere]
        writes_off = refusal(board, "board")     # the board contract's one refusal (adapters/base.py, STK-3622)
        register(board, local.load_connections(rules).get("git") or {}, writes_off, say)   # before a run can start
        if new and writes_off:
            raise CliError(f"{str(writes_off).rstrip('.')}. Nothing was made: {', '.join(d.name for d in new)} "
                           f"{'waits' if len(new) == 1 else 'wait'} for it.")
        if new:
            rt = pick_runtime(board, runtime)
            for d in new:
                try:
                    aid = board.create_agent(d.name, rt["id"], instructions=d.instructions,
                                             description=d.role or "", model=d.model)
                except NotAllowed as e:
                    raise CliError(f"Multica refused this login a change to the workspace's agents, so {d.name} was "
                                   f"not made. {admin_again}") from e
                except (WritesOff, ValueError) as e:
                    raise CliError(f"{str(e).rstrip('.')}. Nothing was pushed for {d.name} or after it.") from e
                a = {"id": aid, "actor": f"multica-agent:{aid}", "name": d.name, "instructions": d.instructions,
                     "description": d.role or "", "model": d.model or "", "skills": []}
                live[d.name.lower()] = a
                live_agents.append(a)
                say(f"{d.name}: made on the runtime {rt['name']}.")
        if server is not None and server["id"] is None:
            if writes_off:
                raise CliError(f"{str(writes_off).rstrip('.')}. Mandately's server was not added to your MCP "
                               "library.")
            try:
                server["id"] = board.add_mcp_server(mcp.NAME, dict(mcp.SERVER))
            except NotAllowed as e:
                raise CliError("Multica refused this login a change to the workspace's MCP library: only a workspace "
                               f"owner or admin may add a server. {admin_again}") from e
            except (WritesOff, ValueError) as e:
                raise CliError(f"{str(e).rstrip('.')}. Mandately's server was not added to your MCP "
                               "library.") from e
            say("Added Mandately's server to your workspace's MCP library.")
        holding = {k for d in defs if d.name.lower() in live for k in skills.held(d.skills, team)}
        missing = holding - set(live_skills)
        if missing or (fresh and holding):  # merged, and the schedule's skills pass has not sent it yet
            found_skills, commits = skills_cli.files(root, unmerged)
            try:
                loaded = [s for s in skills.load(found_skills) if s.name in holding]
            except PolicyError as e:
                raise CliError(f"Your skills have a mistake in {e}. Fix it by pull request, then run this "
                               "again.") from e
            for s in loaded:
                if s.name in missing:
                    skills_cli.send(board, s, commits.get(s.path), live_skills)
                    say(f"{s.name}: pushed version {s.version}.")
                elif fresh and skills_cli.board_version(live_skills.get(s.name)) != s.version:
                    stale.append((s, commits.get(s.path)))
    held_by = {a["actor"]: list(a["skills"]) for a in live_agents}
    problems = 0
    for d in defs:
        a = live.get(d.name.lower())
        if a is None and d.name.lower() in elsewhere:     # never a second agent beside it (STK-3180)
            there = elsewhere[d.name.lower()]["name"]
            if page:                        # the page's push names one agent: refused, so it never reads as pushed
                raise CliError(f"Your board has {d.name} as {there}, so nothing was pushed. Rename it {d.name} there, "
                               f"or name it {there} in {d.file}. Then push again.")
            say(f"{d.name}: your board has it as {there}. Rename it {d.name} there, or name it {there} in {d.file}. "
                "Then run this again.")
            problems += 1
            continue
        if a is None:
            say(f"{d.name}: no agent of that name on the board. Run mand agents push to make it.")
            problems += 1
            continue
        differs, want = agents.differences(d, a, team, ours)
        tools = server is None or (server["id"] is not None and server["id"] in board.agent_mcp_servers(a["id"]))
        commit = found[d.file][1]
        if not pushing:
            say(f"{d.name}: up to date, version {d.version}." if not differs else
                f"{d.name}: its {', '.join(differs)} differ from {d.file}. Run mand agents push.")
            if not tools:
                say(f"{d.name}: lacks Mandately's tools. Run mand agents push.")
            problems += bool(differs) or not tools
            continue
        if differs:
            try:
                board.update_agent(a["id"], instructions=d.instructions if "instructions" in differs else None,
                                   description=d.role if "role" in differs else None,
                                   model=d.model if "model" in differs else None,
                                   skills=want if "skills" in differs else None)
            except NotAllowed as e:
                raise CliError(f"Multica refused this login a change to {d.name}: only an agent's owner or a "
                               f"workspace admin may change it. The push stopped there, and the agents after {d.name} "
                               f"keep what they had. {signin_again}") from e
            except (WritesOff, ValueError) as e:
                raise CliError(f"{str(e).rstrip('.')}. Nothing was pushed for {d.name} or after it.") from e
            if "skills" in differs:
                held_by[a["actor"]] = want
        if not tools:
            try:
                board.give_mcp_server(a["id"], server["id"])
            except NotAllowed as e:
                raise CliError(f"Multica refused this login a change to {d.name}'s MCP servers: only an agent's "
                               f"owner or a workspace admin may change them. {signin_again}") from e
            except (WritesOff, ValueError) as e:
                raise CliError(f"{str(e).rstrip('.')}. Nothing was pushed for {d.name} or after it.") from e
            differs.append("Mandately's tools")
        if agents.version_at(a["actor"], datetime.max.replace(tzinfo=timezone.utc), ledger) != d.version:
            agents.pushed(d, a["actor"], commit, datetime.now(timezone.utc), by, ledger)
        say(f"{d.name}: pushed version {d.version} ({', '.join(differs)})." if differs else
            f"{d.name}: up to date, version {d.version}.")
    if pushing:
        for s, commit in stale:             # after the agents, so a refused agent leaves the board as it was
            skills_cli.send(board, s, commit, live_skills)
            say(f"{s.name}: pushed version {s.version}.")
        for n, (gave, took) in sorted(skills_cli.moves(live_agents, held_by, ours).items()):
            say(skills_cli.moved_line(n, gave, took))
        skills_cli.record(team, live_skills, held_by, datetime.now(timezone.utc), by, ledger)
    if pushing and not page and not writes_off and not control_issue(board, ledger, (local.load_connections(rules).get(
            "board") or {}).get("control")):
        problems += 1
    joined_ids = {str(a["id"]) for a in elsewhere.values()}
    extra = sorted(a["name"] for k, a in live.items()
                   if k not in {d.name.lower() for d in defs} and str(a["id"]) not in joined_ids and not names)
    if extra:
        say(f"On the board without a file: {', '.join(extra)}.")
    return 1 if problems else 0


def _aliases(rules: Path) -> dict[str, str]:
    """people.yml's `aliases` in `rules`, read as core.policy reads the file: {an id seen on a source: the person or agent
    it is}; {} when it does not read."""
    from mandately.core import policy as core_policy
    try:
        doc = core_policy.document("people.yml", (Path(rules) / "people.yml").read_text())
    except (OSError, core_policy.PolicyError):
        return {}
    return {str(k): str(v) for k, v in (doc.get("aliases") or {}).items() if v is not None}


# --- the Agents screen on the stack's page (STK-3077) ------------------------------------------------------------------
DAYS = 14                           # what each agent did: its runs that started in the last 14 days (core.metrics)


def board_read(board) -> dict:
    """What the board holds of the workspace's agents, read with `board` (the signed-in person's Multica sign-in): its
    agents (`agents`, each with `runtime`, the id of the runtime it runs on), its runtimes by id, its skills, and which
    agents have Mandately's server (`tools`: {agent id: bool}, None where the board did not say). `error` says what
    could not be read; the rest is what was."""
    from mandately.adapters.http import HttpError, TransportError
    from mandately.cli import mcp
    out = {"read": False, "error": "", "agents": [], "runtimes": {}, "skills": [], "tools": None}
    try:
        live = board.agents()
        runtimes = board.runtimes()
    except (HttpError, TransportError) as e:
        out["error"] = f"Mandately could not read your board's agents ({str(e).strip().rstrip('.') or 'no answer'})"
        return out
    out.update(read=True, agents=[{**a, "runtime": a.get("runtime")} for a in live],
               runtimes={r["id"]: r for r in runtimes})
    try:
        out["skills"] = board.skills()
    except (HttpError, TransportError):
        out["skills"] = []
    try:
        server = mcp.library_server(board)
        if server is not None and server["id"] is not None:
            out["tools"] = {a["id"]: server["id"] in board.agent_mcp_servers(a["id"]) for a in live}
        elif server is not None:
            out["tools"] = {a["id"]: False for a in live}       # the library lacks Mandately's server: nobody has it
    except (HttpError, TransportError):
        out["tools"] = None             # a member's sign-in may not read the MCP library
    return out


def _runtime(r: dict | None) -> dict | None:
    if r is None:
        return None
    return {"id": r["id"], "name": r["name"], "status": r.get("status") or "", "provider": r.get("provider") or "",
            "version": r.get("version") or ""}


def _role(r) -> dict:
    model = r.model if isinstance(r.model, str) or r.model is None else ", ".join(f"{k}: {v}" for k, v in r.model.items())
    return {"name": r.name, "does": r.does, "may": list(r.may), "file": r.file, "model": model, "zone": r.zone,
            "capacity": r.slots if r.takes_items else None}


def _draft(live: dict | None, name: str) -> dict:
    """What a new file for an agent says to start with: the board's copy where it has one, else `mand init`'s; `text`
    is the whole file, which Write its file opens as a new file (STK-4071)."""
    import yaml
    from mandately.core import agents
    if live is not None and (live.get("instructions") or "").strip():
        out = {"role": live.get("description") or "", "model": live.get("model") or "",
               "body": live["instructions"].strip() + "\n"}
        front = {"name": name, **{k: out[k] for k in ("role", "model") if out[k]}}
        return {**out, "text": f"---\n{yaml.safe_dump(front, sort_keys=False, allow_unicode=True)}---\n{out['body']}"}
    start = agents.parse("starter.md", agents.starter(name))
    return {"role": start.role or "", "model": "", "body": start.instructions, "text": agents.starter(name)}


def data(root: Path, folder: Path, policy, ledger, register: list, board: dict | None, readings: list[dict],
         now: datetime, ran: dict | None = None, control: str | None = None) -> dict:
    """Every agent of the team, for the Agents screen: each one its file in `folder`'s agents/ names, its register role
    names, or the board has (`board`: `board_read`'s, None when the page has no board connection), once: a file's or
    role's name and the board's agent it is are one row (`joined`), and a name the board lacks is a row with no board.

    Each with its definition (the file's role line, model, zone, skills and instructions, and its version), the roles it
    acts as, where it runs (the board's agent and its runtime, online or not, and whether it has Mandately's tools), what
    differs between its file and the board, the version last pushed (the ledger's `agent` row), Claude Code's sign-in
    as the setup check last read it, and what it did in the last DAYS days (core.metrics `agent_runs`). Also the team's
    skills in skills/ on main with who holds each, the roles Mandately does itself, the runtimes, and the runner's last
    isolation check. For Agents > Roles (STK-3727), the register (`roles`, `register_rows`: each role with the
    capacity word the control issue `control` holds, and where each value comes from) and routing.yml's lanes, routes,
    seats and lends (`routing`). Reads; counts nothing itself."""
    from datetime import timedelta
    import json
    from mandately.cli import local
    from mandately.cli import skills as skills_cli
    from mandately.cli.local import CliError
    from mandately.core import agents, health, metrics, roles, skills
    from mandately.core.ledger import Row
    from mandately.core.policy import PolicyError
    problems = []
    texts = {f"{local.DIR}/{agents.DIR}/{p.name}": p.read_text() for p in sorted((folder / agents.DIR).glob("*.md"))} \
        if (folder / agents.DIR).is_dir() else {}
    try:
        defs = agents.load(texts)
    except PolicyError as e:
        defs = []
        problems.append(f"Your agent files have a mistake in {e}. Fix it by pull request.")
    try:
        found, commits = skills_cli.files(root, False)
        team_skills = skills.load(found)
    except (CliError, PolicyError, OSError) as e:
        found, commits, team_skills = {}, {}, []
        problems.append(f"Your skills on main did not read: {str(e).strip().rstrip('.')}. Fix it by pull request.")
    team = {s.name for s in team_skills}
    b = board or {"read": False, "error": "", "agents": [], "runtimes": {}, "skills": [], "tools": None}
    on_board = {k["name"]: k for k in b["skills"]}
    ours = team | {n for n, k in on_board.items() if (k.get("config") or {}).get("mandately")}
    signin = setup_check.signin(readings)
    if ran is None:             # each agent's last DAYS days, unless the page's read side kept them (core.reads)
        ran = metrics.agent_runs(policy, ledger, now - timedelta(days=DAYS), now)
    known = pushed_ids(ledger)
    names, live = listed([d.name for d in defs], register, b["agents"], getattr(policy, "aliases", None) or {}, known)
    by_def = {d.name.lower(): d for d in defs}
    out = []
    for key, name in names.items():
        d, a = by_def.get(key), live.get(key)
        rt = b["runtimes"].get(a.get("runtime")) if a else None
        actor = a["actor"] if a else known.get(key)
        row = ledger.get(agents.row_id(actor)) if actor else None
        last = (row.data.get("pushes") or [{}])[-1] if row else {}
        differs = agents.differences(d, a, team, ours)[0] if d and a else []
        held = a["skills"] if a else []
        named = list(d.skills) if d and d.skills is not None else None
        days = ran.get(actor or "") or None
        out.append({
            "name": name, "file": d.file if d else None,
            "path": d.file.removeprefix(f"{local.DIR}/") if d else f"{agents.DIR}/{roles.file_name(name)}",
            "definition": None if d is None else {"role": d.role, "model": d.model, "zone": d.zone, "skills": named,
                                                  "instructions": d.instructions, "version": d.version},
            "draft": None if d else _draft(a, name),
            "roles": [_role(r) for r in register if r.agent and r.agent.lower() == key],
            "board": None if a is None else {"id": a["id"], "actor": actor, "name": a.get("name") or name,
                                             "model": a.get("model") or "",
                                             "description": a.get("description") or "", "skills": held,
                                             "runtime": _runtime(rt), "differs": differs,
                                             "tools": None if b["tools"] is None else b["tools"].get(a["id"])},
            "skills": [{"name": s, "team": s in team, "on_board": s in held,
                        "version": next((x.version for x in team_skills if x.name == s), None)}
                       for s in dict.fromkeys([*(named or []), *held])],
            "pushed": {"version": last.get("version"), "at": last.get("at"), "commit": last.get("commit")}
            if last.get("version") else None,
            "signin": signin if rt is None or rt.get("provider") == "claude" else None,
            "days": None if days is None else {**days, "since": (now - timedelta(days=DAYS)).isoformat()},
        })
    out.sort(key=lambda x: (x["file"] is None, x["name"].lower()))
    holders = {s.name: sorted(x["name"] for x in out if s.name in ((x["definition"] or {}).get("skills") or ()))
               for s in team_skills}
    pushed_skills = {s.name: (ledger.get(skills.row_id(s.name)) or Row("", "skill", "", now, now)).data.get("version")
                     for s in team_skills}
    raw = ledger.marks(health.ISOLATION).get(health.ISOLATION)
    try:
        iso = json.loads(raw) if raw else None
    except ValueError:
        iso = None
    return {
        "agents": out, "days": DAYS, "problems": problems, "currency": getattr(policy, "currency", "") or "",
        "board": {"read": b["read"], "error": b["error"]},
        "mandately": [_role(r) for r in register if not r.agent],
        "may": dict(roles.MAY), "person_words": list(roles.PERSON),
        "skills": [{"name": s.name, "description": s.description, "version": s.version, "path": s.path,
                    "files": sorted(s.files), "commit": commits.get(s.path), "holders": holders[s.name],
                    "pushed": pushed_skills[s.name], "on_board": s.name in on_board,
                    "board": skills_cli.board_version(on_board.get(s.name)) if b["read"] else None,
                    "board_holders": sorted(a["name"] for a in b["agents"] if s.name in (a.get("skills") or ()))
                    if b["read"] else None} for s in team_skills],
        "board_skills": sorted(n for n in on_board if n not in team),
        "runtimes": [{**_runtime(r), "agents": sorted(a["name"] for a in b["agents"] if a.get("runtime") == r["id"])}
                     for r in sorted(b["runtimes"].values(), key=lambda r: r["name"].lower())],
        "isolation": None if not isinstance(iso, dict) else {"at": iso.get("at"), "findings": int(iso.get("findings") or 0),
                                                             "zones": iso.get("zones"), "containers": iso.get("containers")},
        "roles": register_rows(register, ledger, control),
        "retired": retired_rows(folder),
        "routing": routing_rows(policy, ledger, now),
        "choices": choices(folder), "pack_skills": pack_skills(team), "starters": starters(),
        # people.yml `agents`, the accounts agents act through: Settings > Company > People's field (STK-4064)
        "accounts": {"n": len(getattr(policy, "agents", None) or ()), "rule": rule("people.yml", "agents"),
                     "place": "area:company:people"},
        "rules": {"file": rule(f"{local.DIR}/{agents.DIR}/<agent>.md", "name"),
                  "differs": rule("core/agents.py", "differences"), "days": rule("core/metrics.py", "agent_runs"),
                  "signin": rule("core/rerun.py", "gated"), "pushed": rule("core/agents.py", "pushed"),
                  "holders": rule(f"{local.DIR}/{agents.DIR}/<agent>.md", "skills"),
                  "skills": rule("core/skills.py", "DIRS"), "routing": rule("core/routing.py", "routing.yml"),
                  "skill_push": rule("cli/skills.py", "sync")},
    }


# --- Agents > Roles (STK-3727): the register, the capacity word, and routing.yml ----------------------------------------
TEAM, PACK = page.TEAM, page.PACK         # where a role's file comes from (UI30), as every screen says it


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def pushed_ids(ledger) -> dict[str, str]:
    """{name, in lower case: the actor id its runs carry} for each agent the ledger kept a push of (its `agent` row)."""
    return {str(r.data.get("name") or "").lower(): r.id.removeprefix("agent:")
            for r in ledger.rows(kind="agent") if r.data.get("name")}


def listed(files: list[str], register: list, live: list[dict], aliases: dict[str, str],
           known: dict[str, str]) -> tuple[dict[str, str], dict[str, dict]]:
    """Every agent the Agents screen lists, once ({name, in lower case: name}), and the board's agent each one is: the
    names the agent files (`files`) and the register's roles give, joined to the board's agents `live` by
    core.agents `joined`, then each board agent no file or role names, under its own name. The screen's cards and the
    menu's count (`counted`) are both these."""
    from mandately.core import agents
    names: dict[str, str] = {}
    for n in [*files, *(r.agent for r in register if r.agent)]:
        names.setdefault(n.lower(), n)
    joined = agents.joined(list(names.values()), live, aliases, known)
    claimed = {str(a["id"]) for a in joined.values()}
    for a in live:                          # the board's agents no file or role names, each under its own name
        if a.get("name") and str(a["id"]) not in claimed:
            names.setdefault(a["name"].lower(), a["name"])
            joined.setdefault(a["name"].lower(), a)
    return names, joined


def register_rows(register: list, ledger, control: str | None) -> list[dict]:
    """Each role of the register for Agents > Roles: what it does, what it may, who acts as it, and how many items it
    takes at once (`at_once`: the control issue's `capacity` word where one stands, else its file's `capacity`, else 1;
    None for a role that takes no items), each value with where it comes from (`from`: the team's file in roles/ or the
    default pack's, and its key) and the rule that decides the row (UI31)."""
    from mandately.core import control as core_control
    from mandately.core import roles
    levers = core_control.levers(control, ledger)
    out = []
    for r in register:
        layer = PACK if r.file.startswith("packs/") else TEAM
        word = levers.capacity.get(roles.file_name(r.name)) if r.takes_items else None
        at_once = None if not r.takes_items else {
            "n": levers.slots(r), "file": r.slots,
            "from": rule("core/control.py", core_control.CAPACITY) if word else rule(r.file, "capacity"),
            "set": r.capacity is not None,
            "word": None if word is None else {"n": word[0], "by": word[1].actor, "at": word[1].at.isoformat(),
                                               "issue": control}}
        out.append({"name": r.name, "does": r.does, "may": list(r.may), "agent": r.agent,
                    "model": r.model if isinstance(r.model, str) or r.model is None
                    else ", ".join(f"{k}: {v}" for k, v in r.model.items()),
                    "zone": r.zone, "file": r.file, "path": f"{roles.DIR}/{r.file.rsplit('/', 1)[-1]}",
                    "layer": layer, "at_once": at_once, "rule": rule(r.file, "identity"),
                    "in_pack": (policy_pack() / roles.DIR / r.file.rsplit("/", 1)[-1]).is_file()})
    return out


def policy_pack() -> Path:
    from mandately.core import policy as core_policy
    return core_policy.DEFAULT_PACK


def retired_rows(folder: Path) -> list[dict]:
    """The team's files in roles/ that retire the default pack's role of the same file name (`retired: true`), which
    the register leaves out: each with its file, so Agents > Roles shows it and its Retired switch puts it back."""
    from mandately.core import roles
    out = []
    for p in sorted((Path(folder) / roles.DIR).glob("*.md")) if (Path(folder) / roles.DIR).is_dir() else ():
        front = page.doc_of(p.name, p.read_text()) or {}
        if front.get("retired") is True:
            path = f"{roles.DIR}/{p.name}"
            pack = page.doc_of(p.name, page.text_of(policy_pack(), path)) or {}
            out.append({"name": str(front.get("name") or pack.get("name") or p.stem), "path": path, "file": path,
                        "layer": TEAM, "pack": page.plain(pack), "rule": rule(path, "retired")})
    return out


def choices(folder: Path) -> dict:
    """What a field of an agent's or a role's file picks from (STK-4071): prices.yml's models, the team's or the default
    pack's, and zones.yml's zones, each with the rule it is read from."""
    prices = page.layers(folder, "prices.yml")
    doc = prices["team"] if prices["own"] else prices["pack"] or {}
    zones = page.doc_of("zones.yml", page.text_of(folder, "zones.yml")) or {}
    return {"models": [str(m) for m in (doc.get("models") or {})] if isinstance(doc.get("models"), dict) else [],
            "zones": [str(z) for z in (zones.get("zones") or {})] if isinstance(zones.get("zones"), dict) else [],
            "models_from": rule("prices.yml" if prices["own"] else "packs/default/prices.yml", "models"),
            "zones_from": rule("zones.yml", "zones")}


def pack_skills(team: set[str]) -> dict:
    """The skills the default pack gives each role's agent (STK-2982: its skills/roles.yml, which `mand init` reads),
    read-only: each skill with the roles it goes to and whether the team has it in skills/ now."""
    import yaml
    from mandately.cli import init
    path = policy_pack() / init.ROLE_SKILLS
    try:
        doc = yaml_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError):
        doc = {}
    rows = doc.get("skills") if isinstance(doc, dict) and isinstance(doc.get("skills"), dict) else {}
    return {"skills": [{"name": str(n), "roles": [str(r) for r in (rs or [])], "team": str(n) in team}
                       for n, rs in rows.items()],
            "rule": rule(f"packs/default/{init.ROLE_SKILLS}", "skills")}


def starters() -> dict:
    """What a new file starts from (New agent, New role, New skill): `mand init`'s agent, the default pack's roles by
    their file, and a skill's SKILL.md with its name and words to replace."""
    from mandately.core import agents, roles
    folder = policy_pack() / roles.DIR
    return {"agent": agents.starter("New agent"),
            "roles": {p.name: p.read_text() for p in sorted(folder.glob("*.md"))},
            "skill": "---\nname: new-skill\ndescription: What the skill does, and when an agent uses it.\n---\n"
                     "What the skill teaches, in Markdown.\n"}


def routing_rows(policy, ledger, now: datetime) -> dict | None:
    """routing.yml for Agents > Roles, as the file says it (`lane`, `routes`, `seats`, `other_seat`, `no_seat`, `lend`),
    each row with its key; each seat with its state now (core.seats: at its usage limit until a reset, lent to or from
    another seat, or free). None when the team has no routing.yml: each item goes to its role's agent."""
    import yaml
    from mandately.core import routing, seats
    if policy.routing is None:
        return None
    doc = yaml_load(policy.source.get(routing.FILE) or "") or {}      # display only: the names as the file has them
    lane = doc.get("lane") or {}
    names = [*(doc.get("seats") or {}), *([doc["other_seat"]] if doc.get("other_seat") else [])]

    def seat(name: str) -> dict:
        until, lent = seats.limit_of(name, ledger, now), seats.lend_to(name, ledger)
        own = ledger.get(f"{seats.PREFIX}{name}")
        return {"name": name, "agents": [str(a) for a in (doc.get("seats") or {}).get(name) or []],
                "other": name == doc.get("other_seat"), "limited_until": until.isoformat() if until else None,
                "lent_from": lent[0] if lent else None,
                "lent_to": ((own.data.get("lent") or {}).get("to") if own is not None else None) or None,
                "rule": rule(routing.FILE, f"seats.{name}" if name in (doc.get("seats") or {}) else "other_seat")}
    return {"lane": {"metadata": lane.get("metadata") or routing.LANE_KEY, "set": bool(lane.get("metadata")),
                     "titles": [{"starts": str(k), "lane": str(v)} for k, v in (lane.get("titles") or {}).items()],
                     "rule": rule(routing.FILE, "lane")},
            "routes": [{"row": r.row, "when": list(r.when), "agent": r.agent or routing.NONE, "why": r.why,
                        "rule": rule(routing.FILE, f"routes[{r.row}]")} for r in policy.routing.routes],
            "seats": [seat(n) for n in dict.fromkeys(names)],
            "no_seat": [str(a) for a in doc.get("no_seat") or []],
            "lend": [{"from": r.lender, "to": r.to, "max_hours": r.max_hours,
                      "rule": rule(routing.FILE, f"lend[{r.row}]")} for r in policy.routing.lend],
            "limit_rule": rule("core/seats.py", seats.LIMITED_RULE)}


def control_issue(board, ledger, configured: str | None) -> bool:
    """Make the control issue if the rules name none and the board holds none, or find it by its tag, and say which;
    False with the reason said when the board refused. Nothing else of the push waits on it."""
    from mandately.adapters.base import NotAllowed, WritesOff
    from mandately.adapters.http import HttpError, TransportError
    from mandately.core import control
    try:
        key, did, others = control.ensure(board, ledger, configured)
    except (NotAllowed, WritesOff, ValueError, HttpError, TransportError) as e:
        _err(f"The control issue was not made ({str(e).strip().rstrip('.')}). Run mand agents push again, or press "
             "Make the control issue on your stack's page, Integrations.")
        return False
    if did == "made":
        _out(f"Made the control issue, {key}. Say hold, pause, capacity or rules on there, as a person who may "
             "release. Mandately finds it by its tag, so connections.yml needs no `control:`.")
    elif did == "found":
        _out(f"The control issue is {key}, found by its tag."
             + (f" {', '.join(others)} carry the tag too, so the oldest is used: close the others." if others else ""))
    return True


def register(board, git: dict, writes_off, say=None) -> list[str]:
    """Each repository of `git` the workspace lacks, registered with it; the URLs added. Says what to run by hand when
    writes are off or the board refuses this login the change (`say` takes each line; the terminal without)."""
    say = say or _out
    from mandately.adapters.base import NotAllowed
    from mandately.adapters.http import HttpError, TransportError
    from mandately.adapters.multica import same_repository
    from mandately.cli import local
    if not offers(board, "agents") or not git.get("repos"):
        return []
    urls = local.repository_urls(git)
    try:
        have = board.repositories()
    except (HttpError, TransportError) as e:    # the push goes on: the registry only supports it
        why = str(e).strip().rstrip(".")
        say(f"Could not read your workspace's repositories ({why}), so none was registered. As a workspace "
                 f"admin, check with multica repo list, and run multica repo add {' '.join(urls.values())} for any it "
                 "lacks.")
        return []
    lacking = [u for u in urls.values() if not any(same_repository(u, h) for h in have)]
    if not lacking:
        return []
    by_hand = "multica repo add " + " ".join(lacking)
    if writes_off:
        say(f"Your workspace lacks {', '.join(lacking)}, and your rules are not on yet. As a workspace admin, run "
                 f"{by_hand}.")
        return []
    try:
        added = board.add_repositories(lacking)
    except NotAllowed:
        say(f"Multica refused this login a change to the workspace's repositories, so {', '.join(lacking)} "
                 f"{'is' if len(lacking) == 1 else 'are'} not registered. As a workspace admin, run {by_hand}.")
        return []
    except (HttpError, TransportError) as e:
        why = str(e).strip().rstrip(".")
        say(f"Could not register {', '.join(lacking)} with your workspace ({why}). As a workspace admin, run "
                 f"{by_hand}.")
        return []
    for url in added:
        say(f"Registered {url} with your workspace: your agents' runs start in a checkout of it.")
    return added


def pick_runtime(board, wanted: str | None) -> dict:
    """The runtime a new agent runs on: the one `wanted` names, by id or name, else the workspace's one online runtime
    for Claude Code."""
    from mandately.cli.local import CliError
    every = board.runtimes()
    if wanted:
        hit = [r for r in every if wanted in (r["id"], r["name"]) or r["name"].lower() == wanted.lower()]
        if not hit:
            raise CliError(f"No runtime of your workspace is called {wanted}. Its runtimes: "
                           + (", ".join(r["name"] for r in every) or "none") + ".")
        if hit[0]["provider"] != "claude":
            raise CliError(f"The runtime {hit[0]['name']} runs {hit[0]['provider'] or 'another tool'}, not Claude "
                           "Code, so Mandately's agents cannot run there. Name a Claude Code runtime with --runtime.")
        if hit[0]["status"] != "online":
            raise CliError(f"The runtime {hit[0]['name']} is not online. Start its daemon with multica daemon start, "
                           "then run this again.")
        return hit[0]
    claude = [r for r in every if r["status"] == "online" and r["provider"] == "claude"]
    if not claude:
        raise CliError("No Claude Code runtime of your workspace is online, so there is nowhere to make a new agent. "
                       "Start the daemon on your server with multica daemon start, then run this again.")
    if len(claude) > 1:
        raise CliError("More than one Claude Code runtime is online: " + ", ".join(r["name"] for r in claude)
                       + ". Name the one for your new agents with --runtime.")
    return claude[0]


COMMANDS = {"agents": cmd_agents}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy):
    """Each agent's last 14 days as the page keeps them (core.reads `agent_runs`), with the rules' version alone."""
    from datetime import timedelta
    from mandately.core import metrics as core_metrics
    return "agents.days", lambda snap, now: core_metrics.agent_runs(policy, snap, now - timedelta(days=DAYS), now)


def api_agents(call) -> dict:
    """GET /api/agents: every agent of the team, with its definition, its roles, where it runs, what differs from the
    board and what it did in the last 14 days (`data`). The board is read with the signed-in person's own Multica
    sign-in (signin.Team `reader`), never the watch's, so a read never waits for a pass; what it cannot read is said,
    and the rest still shows."""
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    from mandately.cli import ready as ready_cli
    pg = call.page
    team = pg.team
    if team is None:
        raise page.Refused("Agents reads your board and your ledger, on your stack's page, where you sign in with "
                           "Multica. Here, mand agents check compares your agents with their files.",
                           HTTPStatus.NOT_FOUND)
    read = None
    if team.reader is not None:
        try:
            read = board_read(team.reader(call.session.token))
        except (HttpError, TransportError, NotConnected, ValueError) as e:
            read = {"read": False, "error": f"Mandately could not read your board's agents "
                    f"({str(e).strip().rstrip('.') or 'no answer'})", "agents": [], "runtimes": {},
                    "skills": [], "tools": None}
    policy = team.rules()
    days = kept(pg, policy)
    with pg.opened() as led:
        ran, at = call.screen(led, days, policy.version)
        reading = pg.keeper.reading(days[0])
        out = data(pg.admin.root, pg.folder, policy, led, pg.register(), read, ready_cli.readings(led),
                   datetime.fromisoformat(at), ran=ran, control=pg.control(led))
    names = pg.names(policy)
    for r in out["roles"]:              # who said a capacity word, as Multica names them (incidents.renamed)
        w = (r["at_once"] or {}).get("word")
        if w:
            w["by"] = names.get(policy.person(w["by"])) or policy.person(w["by"])
    out["may_change"] = not call.person.read_only
    out["as_of"], out["reading"] = at, reading
    out["settings"] = settings(pg.admin, pg.folder, pg.register(), [f"{s['path']}/SKILL.md" for s in out["skills"]])
    out["texts"] = texts(pg.folder, pg.register())
    return out


def api_skill(call) -> dict:
    """GET /api/skill?name=testing: one of the team's skills as merged on main, for Change its text (cli/admin.py
    `Admin.skill`)."""
    from mandately.core import skills as core_skills
    if call.team is None:
        raise page.Refused("A skill's text changes on your stack's page, where you sign in with Multica. Here, change "
                           f"the files in {core_skills.DIR}/ and open a pull request.", HTTPStatus.NOT_FOUND)
    return call.page.admin.skill(call.query.get("name", ""))


def api_push(call, body: dict) -> dict:
    """POST /api/agents/push {agent}: what `mand agents push` does for that one agent (`sync`): what differs between its
    file merged on main and the board, Mandately's tools, and the team's skills its file names, sent through the
    watch's board connection under the lock its pass holds, as Try again now posts. The push is kept on the ledger as
    the signed-in person. It needs the board's writes on (`writes: true`); a login Multica refuses is named, and
    nothing is recorded."""
    import threading
    from mandately.adapters.http import HttpError, TransportError
    from mandately.cli.local import CliError
    from mandately.core.events import Actor
    pg = call.page
    if pg.team is None:
        raise page.Refused("An agent is pushed from your stack's page, where you sign in with Multica. Here, run mand "
                           "agents push in a terminal.", HTTPStatus.FORBIDDEN)
    call.read_only()
    name = body.get("agent")
    if not isinstance(name, str) or not name.strip():
        raise page.Refused("Send the agent.")
    conn, writes, lock = pg.board() if pg.board else (None, None, threading.Lock())
    if conn is None:
        raise page.Refused("The watch has not reached your board yet, so nothing was pushed. Push again after its next "
                           "pass.", HTTPStatus.SERVICE_UNAVAILABLE)
    if writes is None or not writes.all:
        raise page.Refused("Nothing was pushed: a push needs your board's writes on. Set `writes: true` under `board` "
                           "in .mandately/connections.yml.", HTTPStatus.CONFLICT)
    by = Actor(call.actor, call.session.name or call.person.name, "person")
    said: list[str] = []
    with lock, pg.opened() as led:
        try:
            sync(pg.admin.root, pg.folder, "push", [name.strip()], lambda: conn, lambda: led, by=by, say=said.append,
                 fresh=True, page=True)
        except CliError as e:
            raise page.Refused(str(e), HTTPStatus.CONFLICT) from e
        except (HttpError, TransportError) as e:
            raise page.Refused(f"Your board did not take the push ({str(e).strip().rstrip('.') or 'no answer'}). Push "
                               "again in a minute.", HTTPStatus.BAD_GATEWAY) from e
    return {"agent": name.strip(), "said": said, "at": datetime.now(timezone.utc).isoformat()}


def api_skill_push(call, body: dict) -> dict:
    """POST /api/skills/push {skill}: what `mand skills push` does for that one skill (cli/skills.py `sync`, `only`):
    its text from main to the board where the board holds another version, and it given to or taken off each agent as
    its file names it, through the watch's board connection under the lock its pass holds, as an agent's push. The push
    is kept on the ledger as the signed-in person. It needs the board's writes on (`writes: true`); an agent Multica
    refuses this login is named as waiting, as the command names it."""
    import threading
    from mandately.adapters.http import HttpError, TransportError
    from mandately.cli import skills as skills_cli
    from mandately.cli.local import CliError
    from mandately.core.events import Actor
    pg = call.page
    if pg.team is None:
        raise page.Refused("A skill is pushed from your stack's page, where you sign in with Multica. Here, run mand "
                           "skills push in a terminal.", HTTPStatus.FORBIDDEN)
    call.read_only()
    name = body.get("skill")
    if not isinstance(name, str) or not name.strip():
        raise page.Refused("Send the skill.")
    conn, writes, lock = pg.board() if pg.board else (None, None, threading.Lock())
    if conn is None:
        raise page.Refused("The watch has not reached your board yet, so nothing was pushed. Push again after its next "
                           "pass.", HTTPStatus.SERVICE_UNAVAILABLE)
    if writes is None or not writes.all:
        raise page.Refused("Nothing was pushed: a push needs your board's writes on. Set `writes: true` under `board` "
                           "in .mandately/connections.yml.", HTTPStatus.CONFLICT)
    by = Actor(call.actor, call.session.name or call.person.name, "person")
    said: list[str] = []
    with lock, pg.opened() as led:
        try:
            skills_cli.sync(pg.admin.root, pg.folder, "push", lambda: conn, lambda: led, only=name.strip(), by=by,
                            say=said.append, page=True)
        except CliError as e:
            raise page.Refused(str(e), HTTPStatus.CONFLICT) from e
        except (HttpError, TransportError) as e:
            raise page.Refused(f"Your board did not take the push ({str(e).strip().rstrip('.') or 'no answer'}). Push "
                               "again in a minute.", HTTPStatus.BAD_GATEWAY) from e
    return {"skill": name.strip(), "said": said, "at": datetime.now(timezone.utc).isoformat()}


# --- what it changes (STK-4071) ------------------------------------------------------------------------------------------
# Each key of an agent's, a role's and a skill's front matter and of routing.yml is one setting (shell.js `setting`),
# drawn where the tab shows it: by the kind of file, `<agent>`, `<role>` and `<name>` standing for each one (the
# registry's file; /api/where takes the file itself, `agents/builder.md`). A row's part is `[]`.
AGENT, ROLE, SKILL, ROUTING = "agents/<agent>.md", "roles/<role>.md", "skills/<name>/SKILL.md", "routing.yml"
AGENT_KEYS = ("role", "model", "skills", "zone")
ROLE_KEYS = ("does", "may", "identity", "model", "zone", "capacity", "retired")
SKILL_KEYS = ("description",)
ROW = "[]"
ROUTING_KEYS = (("lane", "metadata"), ("lane", "titles", ROW), *(("routes", ROW, k) for k in ("when", "then", "why")),
                ("seats", ROW), ("other_seat",), ("no_seat",), *(("lend", ROW, k) for k in ("from", "to", "max_hours")))
FIELDS = (*(page.Field(AGENT, (k,), "area:agents", part="item") for k in AGENT_KEYS),
          *(page.Field(ROLE, (k,), "area:roles", part="item") for k in ROLE_KEYS),
          *(page.Field(SKILL, (k,), "area:skills", part="row") for k in SKILL_KEYS),
          *(page.Field(ROUTING, k, "area:roles", part="row") for k in ROUTING_KEYS))
FILES_ONLY = {
    (AGENT, "name"): "the agent's name on the board, which its file is named by: New agent makes one, and a new name "
                     "is a new agent on the next push",
    (ROLE, "name"): "the role's name, which its file is named by: New role makes one",
    (SKILL, "name"): "the skill's folder name, which `name` repeats: New skill makes one",
}


def _changed(folder: Path, paths: list[str], prices: list[str], zones: list[str], agents_named: set[str]) -> str | None:
    """The first changed role's or agent's file (`paths`) whose model prices.yml lacks, whose zone zones.yml lacks, or,
    for a role, whose agent no file in agents/ names (each only where the team has some), in words; None where each
    holds. No loader reads these files together on the page's check (core.roles `register` checks the zone and the agent
    only when given them)."""
    for path in paths:
        text = page.text_of(folder, path)
        front = page.doc_of(path, text) or {} if text is not None else {}
        model = front.get("model")
        for m in ([model] if isinstance(model, str) else list(model.values()) if isinstance(model, dict) else []):
            if prices and isinstance(m, str) and m.strip() not in prices:
                return (f"{path}: `model` is {m.strip()}, which prices.yml lacks: it has {', '.join(prices)}. Add the "
                        "model on Settings, Company, first")
        zone = front.get("zone")
        if isinstance(zone, str) and zone.strip() and zone.strip() not in zones:
            return (f"{path}: `zone` is {zone.strip()}, which zones.yml does not name"
                    + (f": it has {', '.join(zones)}" if zones else ": it names none"))
        identity = front.get("identity")
        agent = identity.get("agent") if isinstance(identity, dict) else None
        if path.startswith("roles/") and agents_named and isinstance(agent, str) and agent.strip().lower() not in agents_named:
            return f"{path}: `identity` is the agent {agent.strip()}, which no file in agents/ names"
    return None


def checked(folder: Path, paths: list[str]) -> str | None:
    """The page's own check of a changed role's or agent's file (`page.Screen.checks`, STK-4071): its model is one of
    prices.yml's, its zone one of zones.yml's, and a role's agent one a file in agents/ names."""
    from mandately.core import agents as core_agents
    c, d, named = choices(folder), Path(folder) / core_agents.DIR, set()
    for p in sorted(d.glob("*.md")) if d.is_dir() else ():
        n = (page.doc_of(p.name, p.read_text()) or {}).get("name")
        if isinstance(n, str) and n.strip():
            named.add(n.strip().lower())
    return _changed(folder, paths, c["models"], c["zones"], named)


def drawn(folder: Path, register: list) -> list[tuple[str, tuple[str, ...]]]:
    """Each (file, key) the tabs draw as a setting, in their order: each agent file's keys, each role's (a per-lane
    model each lane), and each key and row of routing.yml with the row after each list's last (a new row)."""
    from mandately.core import agents as core_agents
    out: list[tuple[str, tuple[str, ...]]] = []
    d = Path(folder) / core_agents.DIR
    for p in sorted(d.glob("*.md")) if d.is_dir() else ():
        out += [(f"{core_agents.DIR}/{p.name}", (k,)) for k in AGENT_KEYS]
    for r in register:
        path = f"roles/{r.file.rsplit('/', 1)[-1]}"
        out += [(path, (k,)) for k in ROLE_KEYS]
        out += [(path, ("model", str(lane))) for lane in (r.model if isinstance(r.model, dict) else {})]
    for r in retired_rows(folder):
        out.append((r["path"], ("retired",)))
    doc = page.doc_of(ROUTING, page.text_of(folder, ROUTING))
    if doc is not None:
        lane = doc.get("lane") if isinstance(doc.get("lane"), dict) else {}
        out += [(ROUTING, ("lane", "metadata")), (ROUTING, ("other_seat",)), (ROUTING, ("no_seat",))]
        out += [(ROUTING, ("lane", "titles", str(k))) for k in (lane.get("titles") or {})]
        out += [(ROUTING, ("seats", str(k))) for k in (doc.get("seats") or {})]
        for at in ("routes", "lend"):
            rows = doc.get(at) if isinstance(doc.get(at), list) else []
            out += [(ROUTING, (at, str(i))) for i in range(len(rows) + 1)]
    return out


def texts(folder: Path, register: list) -> dict[str, dict]:
    """Each agent's and role's text below its front matter, as the text pattern changes it (STK-4071): {path: {body,
    hash}}, the hash of the team's file as /api/where gives it (None for a role whose file is the default pack's: a
    change writes the pack's file with it)."""
    import hashlib
    from mandately.core import agents as core_agents
    paths = [f"{core_agents.DIR}/{p.name}" for p in sorted((Path(folder) / core_agents.DIR).glob("*.md"))] \
        if (Path(folder) / core_agents.DIR).is_dir() else []
    paths += [f"roles/{r.file.rsplit('/', 1)[-1]}" for r in register] + [r["path"] for r in retired_rows(folder)]
    out = {}
    for path in paths:
        mine = page.text_of(folder, path)
        text = mine if mine is not None else page.text_of(policy_pack(), path)
        m = page.FRONT.match(text or "")
        out[path] = {"body": m.group(2) if m else (text or ""),
                     "hash": None if mine is None else hashlib.sha256(mine.encode()).hexdigest()}
    return out


def key_of(file: str, key) -> str:
    """A setting's place in `settings`, as the page names it: `JSON.stringify([file, ...key])`."""
    import json
    return json.dumps([file, *key], separators=(",", ":"))


_SETTINGS: dict = {}


def settings(admin, folder: Path, register: list, skill_names: list[str]) -> dict:
    """What `/api/where` (cli/admin.py `Admin.where`) answers for each key the tabs draw (`drawn`), and each team
    skill's description, by `key_of`: one read for the screen, kept while the files it reads say the same and main's
    skills are the same. A key a file refuses (a mistake in it) answers its error, drawn under its row."""
    from mandately.cli import admin as admin_cli
    texts = (id(admin), tuple(sorted((p.relative_to(folder).as_posix(), p.read_text())
                                     for p in Path(folder).rglob("*.md") if p.is_file())),
             page.text_of(folder, ROUTING), page.text_of(folder, "prices.yml"), page.text_of(folder, "zones.yml"),
             tuple(skill_names), admin_cli.main_at(admin))
    if _SETTINGS.get("texts") != texts:
        out = {}
        for file, key in [*drawn(folder, register), *((n, ("description",)) for n in skill_names)]:
            try:
                out[key_of(file, key)] = admin.where(file, list(key))
            except admin_cli.Refused as e:
                out[key_of(file, key)] = {"error": str(e)}
        _SETTINGS.clear()
        _SETTINGS.update(texts=texts, settings=out)
    return _SETTINGS["settings"]


BOARD_FOR = 15.0                    # seconds a person's read of the board's agents serves the menu's count again
COUNT_WAIT = 2.0                    # seconds each of that read's calls waits for the board, with no retry
_BOARD: dict[str, tuple[float, list[dict]]] = {}


def _board_agents(call) -> list[dict]:
    """The board's agents as the signed-in person's own Multica sign-in reads them (signin.Team `reader`), as the
    screen's read does, from the board's list alone; kept for BOARD_FOR seconds, since the count is asked on each pass.
    /api/counts and the push's pass wait on it, so each call waits COUNT_WAIT seconds at most and is not tried again.
    [] with no stack, no sign-in, or a board that did not answer in time: the count is then the files' and the
    register's."""
    import functools
    import hashlib
    import time
    from mandately.adapters.http import HttpError, NotConnected, TransportError, urllib_transport
    team, token = call.page.team, getattr(call.session, "token", None)
    if team is None or team.reader is None or not token:
        return []
    now = time.monotonic()
    for k in [k for k, (at, _) in _BOARD.items() if now - at >= BOARD_FOR]:   # a read past its time is dropped
        del _BOARD[k]
    key = hashlib.sha256(token.encode()).hexdigest()      # kept by a hash of the sign-in, never the token itself
    kept = _BOARD.get(key)
    if kept:
        return kept[1]
    try:
        board = team.reader(token)
        board.http.retries = 0
        board.http.transport = functools.partial(urllib_transport, timeout=COUNT_WAIT)
        live = board.agent_list()
    except (HttpError, TransportError, NotConnected, ValueError):
        live = []
    _BOARD[key] = (now, live)
    return live


def counted(call, ledger=None) -> dict:
    """The numbers beside Agents, Roles and Skills in the menu (/api/counts, cli/page.py `Screen.counted`): every agent
    the screen lists (`listed`: the agent files', the register's and the board's own, the board read with the person's
    own sign-in), the register's roles (as Roles counted before its read, agents.js `agFiles`), and the team's skills on
    main. With no stack, or a board that does not answer, the agents are the files' and the register's."""
    from mandately.cli import local
    from mandately.cli import skills as skills_cli
    from mandately.cli.local import CliError
    from mandately.core import agents
    from mandately.core.policy import PolicyError
    pg = call.page
    texts = {f"{local.DIR}/{agents.DIR}/{p.name}": p.read_text() for p in sorted((pg.folder / agents.DIR).glob("*.md"))} \
        if (pg.folder / agents.DIR).is_dir() else {}
    try:
        defs = agents.load(texts)
    except PolicyError:
        defs = []
    register = pg.register()
    live, aliases, known = _board_agents(call), {}, {}
    if live:
        aliases = getattr(pg.team.rules(), "aliases", None) or {}
        if ledger is not None:
            known = pushed_ids(ledger)
        else:
            with pg.opened() as led:
                known = pushed_ids(led)
    names, _ = listed([d.name for d in defs], register, live, aliases, known)
    try:
        skills = len(skills_cli.team_names(pg.admin.root, False))
    except (CliError, PolicyError, OSError):
        skills = None
    return {"area:agents": len(names), "area:roles": len(register), "area:skills": skills}


SCREEN = page.Screen("agents", counted=counted, paths={"area:agents": "/agents", "area:roles": "/agents/roles", "area:skills": "/agents/skills", "lib:roles:roles/<file>": "/agents/roles/<file>", "lib:agents:agents/<file>": "/agents/<file>"},
                     views=("area:agents", "area:roles", "area:skills"),
                     get={"/api/agents": api_agents, "/api/skill": api_skill},
                     post={"/api/agents/push": api_push, "/api/skills/push": api_skill_push},
                     kept=(page.Kept(kept, "/api/agents"),), fields=FIELDS, files_only=FILES_ONLY,
                     checks={"agents/*.md": checked, "roles/*.md": checked},
                     verbs={"agents": "area:agents", "skills": "area:skills"})
