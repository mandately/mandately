# SPDX-License-Identifier: BUSL-1.1
"""`mand init`: 3 questions, the team's rules as a pull request, nothing running until it merges (STK-3080).

It asks the pack the rules start from (STK-2977, unless `--pack` named it), who is accountable, and which paths always
need the owner's go. Everything else is a default, and the pull request names each one under "What Mandately assumed,
change it in Flows" (`assumed`): the workspace from the sign-in of the multica CLI, the repository this checkout is on,
the agents of the default register, deployments to production, fixes marked by the labels `hotfix` and `incident`, no
guides. A board with no history gets its rules on at once (`writes: true` on the board and on git); a board that has history is asked
whether to watch for a week first. The answers file still takes every one of these, for a team that scripts the setup.

A starter pack (`solo`, `team`, `regulated`) holds only its changes to the default pack, in its `pack.yml`, and `pack_text` writes each file
whole.

The pull request carries three commits: the pack as shipped (with its `roles/`, when a pack other than the default has
its own register: the default pack's is read from the package, core.roles.load), then the answers as a change to it,
then, for the sessions people start by hand, Claude Code's hook in `.claude/settings.json` (`mand brief`, STK-2673) and
Mandately's MCP server in `.mcp.json` (`mand mcp`, STK-2675). The reviewer reads the second one, the few lines that make the rules theirs; it
also holds a starter definition for each board agent the team names (`.mandately/agents/`, core.agents), which `mand
agents push` sends to the board once merged. When the team picks guides for its agents (the last question,
STK-2735), a last commit carries them: a `skills/<name>/SKILL.md` for each, pointing at the team's own guide or at a
starter it writes beside it. The same last commit carries the skills of the agents' roles (STK-2982): each agent file
names the pack's skills for the role that agent acts as (`skills/roles.yml` in the pack), and each skill one of them
names is written whole to `skills/<name>/`, unless the base has it already. A file with `skills` is its agent's whole
list (`mand agents push` takes off the rest), so each also names the picked guides and the skills the agent holds on
the board now (read_board). Files are written in a temporary git worktree, so the person's own checkout and any
uncommitted work in it are never touched.
"""
from __future__ import annotations

import glob
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Callable, Mapping

import yaml

from mandately import __version__
from mandately.adapters import multica
from mandately.adapters.base import offers
from mandately.adapters.github import AGENT_MARKERS
from mandately.cli import check, local
from mandately.cli import mcp as mcp_cli
from mandately.cli.local import CliError
from mandately.cli.yamledit import EditError, set_value
from mandately.core import agents as core_agents
from mandately.core import policy as core_policy
from mandately.core import roles as core_roles
from mandately.core import schema
from mandately.core import skills as core_skills
from mandately.core.yamlio import yaml_load

PACK_FILES = (*core_policy.FILES, "README.md")
# copied when the pack has one: a team's own selection (core.selection), schedule (core.schedule) and zones
# (runner.zones), the default's shift (core.shift)
OPTIONAL_PACK_FILES = ("selection.yml", "shift.yml", "schedule.yml", "zones.yml")
# read from the default pack while a team has none of its own, so the default pack's copy is left out: a team on the
# default schedule gets the jobs a later Mandately adds, and its selection.yml's own tables (core.policy `_loop`)
FROM_DEFAULT = ("schedule.yml", "selection.yml")
DEPLOYS = ("deployments", "releases", "workflow", "none")
FIX_KEYS = ("labels", "projects", "metadata")
BRANCH = "mandately/init"
SETTINGS = ".claude/settings.json"
MCP = ".mcp.json"           # Claude Code's project MCP servers: Mandately's, for sessions started by hand
GUIDES = "guides.yml"
STARTER = "pack.yml"        # a starter pack's title, what it is for, and its changes to the pack it is written over
STARTER_PACKS = ("solo", "team", "regulated")   # the packs the first question offers, in its order
LINK = re.compile(r"https?://\S+")
STARTERS = "Starter guides are in this pull request. Fill in the blanks before you merge it."
ROLE_SKILLS = "skills/roles.yml"    # in a pack: the roles whose agents get each of its skills, in skills/<name>/
EVERY, BUILDERS = "every", "builders"
DEFAULT_AGENTS = ("Planner", "Builder", "Reviewer")     # the default register's agents `mand init` assumes
DEFAULT_AGENTS_LOWER = tuple(a.lower() for a in DEFAULT_AGENTS)
BLANK = "_Fill in"                  # a starter's blank, in a guide's starter or a role's skill

# Paths that usually reach production; the interview suggests the ones this repository has.
PROD_PATHS = ("infra/*", "terraform/*", "deploy/*", "k8s/*", "helm/*", "charts/*", "migrations/*", "Dockerfile",
              "docker-compose*.yml", "fly.toml", "vercel.json", "netlify.toml", "cdk.json", "serverless.yml")

INTRO = """\
Mandately keeps your team's rules as files in .mandately/ and records each decision against them.
It asks {n} questions and assumes the rest: the pull request lists each assumption, and you change it in Flows.
Your answers become a pull request, and nothing runs until you merge it.
Press Enter to keep the suggestion in brackets.
"""


@dataclass
class Answers:
    workspace: str = ""                                     # the Multica workspace, "" for none
    repos: list[str] = field(default_factory=list)          # GitHub owner/name
    owner: list[str] = field(default_factory=list)          # as typed: board names or emails, or GitHub logins
    deciders: list[str] = field(default_factory=list)       # may release, go and ship besides the owner
    agents: list[str] = field(default_factory=list)
    new_agents: list[str] = field(default_factory=list)     # agents the board lacks yet: mand agents push makes them
    go_paths: list[str] = field(default_factory=list)
    github: dict[str, str] = field(default_factory=dict)    # a board id -> that person's GitHub login
    signed: str = ""                                        # do agents' commits carry a co-author line: yes, no, ""
    tools: list[str] = field(default_factory=list)          # tools that write code, beyond the ones recognised
    deploys: str = ""                                       # deployments, releases, workflow, none; "" the default
    environments: list[str] = field(default_factory=list)   # the deployment environments that are deploys
    workflows: list[str] = field(default_factory=list)      # with deploys workflow: the workflows whose runs deploy
    fixes: dict = field(default_factory=dict)               # how a fix is marked: labels, projects or metadata
    fixes_unmarked: bool = False                            # the team said it does not mark fixes yet
    guides: dict[str, str] = field(default_factory=dict)    # a guide's name -> its path or link, "" for a starter
    pack: str = ""                                          # the pack picked at the first question, "" when not asked
    writes: bool | None = None                              # rules on (Mandately posts its asks); None: by the board

    @classmethod
    def from_file(cls, path: Path, guides: list["Guide"] | None = None, on_base: Callable[[str], bool] | None = None,
                  base_branch: str = "main") -> "Answers":
        try:
            doc = yaml_load(path.read_text()) or {}
        except (OSError, yaml.YAMLError) as e:
            raise CliError(f"Could not read the answers in {path} ({e}).") from e
        if not isinstance(doc, dict):
            raise CliError(f"{path}: the answers must be a mapping, like the one mand init --help shows.")
        lists = {k: _as_list(doc.get(k)) for k in ("repos", "owner", "deciders", "agents", "go_paths", "tools")}
        if not lists["owner"]:
            raise CliError(f"{path}: `owner` names at least one person.")
        signed = doc.get("signed")
        signed = {True: "yes", False: "no"}.get(signed, str(signed or "").strip().lower())
        deploys = str(doc.get("deploys") or "").strip().lower()
        if deploys and deploys not in DEPLOYS:
            raise CliError(f"{path}: `deploys` is one of {', '.join(DEPLOYS)}.")
        fixes = doc.get("fixes")
        unmarked = isinstance(fixes, str) and fixes.strip().lower() == "none"
        if fixes is not None and not unmarked and (not isinstance(fixes, dict) or set(fixes) - set(FIX_KEYS)):
            raise CliError(f"{path}: `fixes` takes labels, projects or metadata, or is none.")
        picked = _guides_in_file(path, doc.get("guides"), guides or [], on_base or (lambda p: False), base_branch)
        said = doc.get("writes")
        said = said.strip().lower() if isinstance(said, str) else said
        if said not in (None, True, False, "on", "watch"):
            raise CliError(f"{path}: `writes` is on or watch.")
        writes = None if said is None else said in (True, "on")
        new = _as_list(doc.get("new_agents"))
        lists["agents"] += [n for n in new if n.lower() not in {x.lower() for x in lists["agents"]}]
        return cls(new_agents=new, workspace=str(doc.get("workspace") or ""), github=dict(doc.get("github") or {}),
                   signed=signed if signed in ("yes", "no") else "", deploys=deploys,
                   environments=_as_list(doc.get("environments")), workflows=_as_list(doc.get("workflows")),
                   fixes={} if unmarked else dict(fixes or {}),
                   fixes_unmarked=unmarked, guides=picked, writes=writes, **lists)


def _guides_in_file(path: Path, value, guides: list["Guide"], on_base: Callable[[str], bool],
                    base_branch: str) -> dict[str, str]:
    """An answers file's `guides`: a mapping of guide name to a path or a link, empty for a starter, or a list of
    names, all starters. Checked as the question checks them."""
    if value is None:
        return {}
    if isinstance(value, (list, str)):
        value = {n: "" for n in _as_list(value)}
    if not isinstance(value, dict):
        raise CliError(f"{path}: `guides` maps each guide's name to a path or a link, or to nothing for a starter.")
    by_name = {g.name: g for g in guides}
    out = {}
    for name, where in value.items():
        g = by_name.get(str(name))
        if g is None:
            raise CliError(f"{path}: `guides` names {name}, which is not a guide this pack offers. It offers: "
                           f"{', '.join(by_name) or 'none'}.")
        if on_base(g.skill):
            raise CliError(f"{path}: `guides` names {name}, and {g.skill} is already on {base_branch}.")
        got, why = guide_source(g, str(where or ""), on_base, base_branch)
        if why:
            raise CliError(f"{path}: `guides.{name}`: {why.strip()}")
        out[g.name] = got
    return {g.name: out[g.name] for g in guides if g.name in out}


def _as_list(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    return [str(x).strip() for x in v if str(x).strip()]


# --- what the board tells us ------------------------------------------------------------------------------------
@dataclass
class BoardFacts:
    people: list = field(default_factory=list)              # core Actors: id (email, multica-agent:<id>, ...), name, type
    statuses: list[dict] = field(default_factory=list)      # {key, name, category}
    issue_prefix: str | None = None
    account: object | None = None                           # the Actor the board's token belongs to
    note: str = ""                                          # why the board could not be read, if it could not
    agent_skills: dict[str, list[str]] | None = None        # each agent's skills on the board, by its actor id; None
                                                            # when the board's agents could not be read
    agents_note: str = ""                                   # why they could not be read, if they could not
    slug: str = ""                                          # the workspace's slug, which a person reads better than its id
    history: bool | None = None                             # has the board any history; None when it could not be read

    def skills_of(self, actor) -> list[str] | None:
        """The skills the board's agent `actor` holds, by name; None when the board's agents could not be read."""
        if self.agent_skills is None or actor.id not in self.agent_skills:
            return None
        return self.agent_skills[actor.id]

    def find(self, typed: str, prefer: str | None = None):
        """The account `typed` names, by id or name; one of type `prefer` first, since anyone may give an agent a
        person's name (review finding 5)."""
        t = typed.strip().lower()
        hits = [a for a in self.people if t in (a.id.lower(), a.name.lower())]
        return next((a for a in hits if a.type == prefer), hits[0] if hits else None)

    def suggested_agents(self) -> list[str]:
        """The board's agents as the interview suggests them: by name, which a person reads, or by id where two
        accounts share the name. A Planner comes too when no agent of the board may plan (STK-3019): the watch gives
        work to agents only from a plan by a role that may plan (core.dispatch), so without one nothing is dispatched."""
        names = [a.name.lower() for a in self.people]
        found = [a.name if a.name and names.count(a.name.lower()) == 1 else a.id
                 for a in self.people if a.type == "agent"]
        planning = [r.agent for r in core_roles.pack() if "plan" in r.may and r.agent]
        if not self.people or not planning or any(p.lower() in names for p in planning):
            return found        # no board read (git only), or an agent of it may plan already
        return [*found, next((p for p in planning if p.lower() == "planner"), planning[0])]


def board_unread(note: str, git_only: str) -> str:
    """Why init stops when a named board cannot be read. Without it the rules come out weaker and nothing says so: no
    status mapping, no GitHub logins, and the account Mandately reads with is not listed as an agent, so its posts
    would count as a person's (STK-2680: a refused token on the practice box). It is read right after question 1,
    so stopping costs one answer."""
    return (f"Could not read the board ({note}). Your rules need it: fix that, then run mand init again. "
            f"To set up with git only, {git_only}.")


def read_board(workspace: str, build: Callable[[str, dict], object] = local.build_adapter) -> BoardFacts:
    """People, statuses and the issue prefix from the board, or a note saying why not. Never fails the interview."""
    if not workspace:
        return BoardFacts()
    try:
        board = build("board", {"kind": "multica", "workspace": workspace})
        facts = BoardFacts(people=list(board.people()))
        facts.statuses = list(board.statuses())
        facts.issue_prefix = board.issue_prefix
        try:
            facts.account = board.account
        except Exception:  # noqa: BLE001 - only a suggestion for people.yml
            facts.account = None
        facts.agent_skills, facts.agents_note = board_agent_skills(board)
        facts.slug = str((board.workspace or {}).get("slug") or "") if workspace else ""
        facts.history = board_has_history(board)
        return facts
    except Exception as e:  # noqa: BLE001 - any failure here only means the answers are taken as typed
        return BoardFacts(note=str(e) or e.__class__.__name__)


def board_has_history(board) -> bool | None:
    """Whether the board has any event at all, else None when it cannot say: a new workspace has none, and its rules go
    on without a watch week (STK-3080)."""
    try:
        return next(iter(board.events(datetime(2000, 1, 1, tzinfo=timezone.utc))), None) is not None
    except Exception:  # noqa: BLE001 - only decides which question is asked
        return None


def login_workspace(env: "Mapping[str, str] | None" = None) -> str:
    """The workspace the multica CLI is signed in to (its stored login, else MULTICA_WORKSPACE_ID), or ''."""
    env = os.environ if env is None else env
    return str(multica.cli_login().get("workspace_id") or env.get("MULTICA_WORKSPACE_ID") or "")


def gh_user() -> str:
    """The login of the GitHub account the `gh` sign-in belongs to, or '' (no gh, not signed in, no answer)."""
    gh = shutil.which("gh")
    if not gh:
        return ""
    try:
        r = subprocess.run([gh, "api", "user", "--jq", ".login"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def board_agent_skills(board) -> tuple[dict[str, list[str]] | None, str]:
    """({actor id: the skills that agent holds on the board, by name}, "") or (None, why not). An agent file init writes
    names these beside its role's skills: a file with `skills` is the agent's whole list, so `mand agents push` would
    take off any it left out (STK-2982 review)."""
    if not offers(board, "agents"):
        return None, "this board does not list its agents' skills"
    try:
        return {str(ag["actor"]): [str(k) for k in ag.get("skills") or [] if k] for ag in board.agents()}, ""
    except Exception as e:  # noqa: BLE001 - the files say so in the pull request instead
        return None, str(e) or e.__class__.__name__


# --- the guides --------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Guide:
    """A guide the team's agents may follow (a design system, a testing guide), offered by the pack's guides.yml."""
    name: str                   # the skill's name and its folder under skills/
    title: str                  # what the list and the question show
    description: str            # the skill's description: when an agent loads it
    starter: dict[str, str]     # each starter file's path in the repository -> its text

    @property
    def skill(self) -> str:
        return f"skills/{self.name}/SKILL.md"


def load_guides(pack: Path) -> list[Guide]:
    """The guides a pack offers: its own guides.yml, else the default pack's. Raises CliError naming the file and the
    guide when the list is not one init can offer."""
    path = pack / GUIDES
    if not path.is_file():
        path = pack_dir("default") / GUIDES
    try:
        doc = yaml_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError) as e:
        raise CliError(f"Could not read the guides in {path} ({e}).") from e
    try:
        doc = schema.read(GUIDES, doc)          # each key's shape: admin/schemas/guides.yml.json
    except schema.Invalid as e:
        raise CliError(f"{path}: {str(e).split(': ', 1)[1]}") from None
    out: list[Guide] = []
    for i, item in enumerate(doc["guides"], 1):
        where = f"{path}: guide {i}"
        name, starter = item["name"], item["starter"]
        if name in [g.name for g in out]:
            raise CliError(f"{where}: another guide is called {name}.")
        if isinstance(starter, list) or None in starter.values():   # the schema reads a list there as the page's rows
            raise CliError(f"{where}: `starter` maps each file's path in the repository to its text.")
        for f in starter:
            if repo_path(str(f)) != str(f) or str(f).startswith("skills/"):
                raise CliError(f"{where}: the starter file {f} is not a plain path inside the repository.")
            # the guides commit comes last: a starter must not replace what the earlier commits write
            if f == local.DIR or str(f).startswith(local.DIR + "/"):
                raise CliError(f"{where}: the starter file {f} is in {local.DIR}/, which holds your team's rules. "
                               f"Give it a path outside {local.DIR}/.")
            if f == SETTINGS:
                raise CliError(f"{where}: the starter file {f} is where init adds the hook. Give it another path.")
            other = next((g for g in out if f in g.starter), None)
            if other:
                raise CliError(f"{where}: the starter file {f} is in the starter of {other.name} too. Give each "
                               "guide its own files.")
        out.append(Guide(name, item["title"].strip(), " ".join(item["description"].split()), starter.copy()))
    return out


def repo_path(typed: str) -> str | None:
    """`typed` as a path from the top of the repository, or None when it is absolute or leads outside it."""
    p = typed.strip().replace("\\", "/")
    if not p or p.startswith(("/", "~")) or re.match(r"[A-Za-z]:", p):
        return None
    norm = posixpath.normpath(p)
    return None if norm in (".", "..") or norm.startswith("../") else norm


def on_base_of(root: Path, ref: str) -> Callable[[str], bool]:
    """Whether a path is on `ref`, the commit the pull request starts from."""
    return lambda p: subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{ref}:{p}"],
                                    capture_output=True).returncode == 0


def guide_source(g: Guide, typed: str, on_base: Callable[[str], bool], base_branch: str) -> tuple[str, str]:
    """(where the guide is, "") for an answer to "Where is your <guide>?", or ("", the line that says why it is asked
    again). Enter means a starter, which never replaces a file on the base."""
    typed = typed.strip()
    if not typed:
        there = next((f for f in g.starter if on_base(f)), None)
        if there:
            return "", f"    {there} is already on {base_branch}. Type its path to use it, or give a link."
        return "", ""
    if LINK.fullmatch(typed):
        return typed, ""
    path = repo_path(typed)
    if path is None:
        if typed.startswith(("/", "~")) or re.match(r"[A-Za-z]:", typed):
            return "", (f"    {typed} is a path on this machine. Give it from the top of this repository, such as "
                        "docs/testing.md, or a link.")
        if posixpath.normpath(typed.strip().replace("\\", "/")) == ".":
            return "", "    Give a file or a folder inside this repository, or a link."
        return "", f"    {typed} leads outside this repository. Give a path inside it, or a link."
    if not on_base(path):
        return "", f"    There is no {path} on {base_branch}. Give a path that is there, or a link."
    return path, ""


def skill_text(g: Guide, where: str) -> str:
    """The guide's skill, in the open Agent Skills format: it points at the guide, and never copies it."""
    head = yaml.safe_dump({"name": g.name, "description": g.description}, sort_keys=False, width=1000,
                          allow_unicode=True)
    places = [where] if LINK.fullmatch(where) else [f"`{where}`"] if where else [f"`{f}`" for f in g.starter]
    title = g.title[:1].upper() + g.title[1:]
    return (f"---\n{head}---\n\n# {title}\n\nYour team's {g.title} is here:\n\n"
            + "".join(f"- {p}\n" for p in places)
            + "\nRead it each time you start work it covers, and follow it. What you remember of it drifts the day it "
              "changes.\n\nWhen it leaves your question open, or a part of it is still blank, say so in your hand-off "
              "instead of guessing.\n")


def guide_files(guides: list[Guide], a: Answers) -> dict[str, str]:
    """What the guides commit writes: each picked guide's skill, and the starter of each guide given no path or link."""
    out: dict[str, str] = {}
    for g in guides:
        if g.name in a.guides:
            out[g.skill] = skill_text(g, a.guides[g.name])
            if not a.guides[g.name]:
                out.update(g.starter.items())     # every file of it, each one read
    return out


def last_commit(guides: bool, role_skills: bool) -> str:
    """What the last commit carries, in words: the guides, the skills of the agents' roles, both, or "" for neither."""
    if guides and role_skills:
        return "the guides your agents follow and the skills of their roles"
    return "the guides your agents follow" if guides else "the skills of your agents' roles" if role_skills else ""


def wrote_starter(a: Answers) -> bool:
    return any(not where for where in a.guides.values())


# --- the skills of the agents' roles -----------------------------------------------------------------------------
@dataclass(frozen=True)
class RoleSkill:
    """A skill a pack gives the agents of some roles (STK-2982), in the open Agent Skills format: written whole to
    skills/<name>/ when an agent init writes acts as one of its roles."""
    name: str
    roles: tuple[str, ...]      # role names as in roles/, `every` or `builders` (pack skills/roles.yml)
    files: dict[str, str]       # each file's path in the skill's folder -> its text, SKILL.md first

    @property
    def skill(self) -> str:
        return f"{core_skills.DIR}/{self.name}/{core_skills.MAIN}"

    @property
    def blanks(self) -> bool:
        return any(BLANK in t for t in self.files.values())


def load_role_skills(pack: Path) -> list[RoleSkill]:
    """The skills a pack gives its roles: its own skills/roles.yml, else the default pack's. Raises CliError naming the
    file and the skill when one is not a skill the push takes, or a folder has no line in roles.yml."""
    path = pack / ROLE_SKILLS
    if not path.is_file():
        path = pack_dir("default") / ROLE_SKILLS
    try:
        doc = yaml_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError) as e:
        raise CliError(f"Could not read the skills in {path} ({e}).") from e
    items = doc.get("skills") if isinstance(doc, dict) else None
    if not isinstance(items, dict):
        raise CliError(f"{path}: `skills` maps each skill's name to the roles whose agents get it, like the default "
                       "pack's.")
    out: list[RoleSkill] = []
    for name, roles in items.items():
        if not isinstance(roles, list) or not roles or not all(isinstance(r, str) and r.strip() for r in roles):
            raise CliError(f"{path}: `{name}` lists the roles whose agents get it, such as [Reviewer, builders].")
        folder = path.parent / str(name)
        files = {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()} \
            if folder.is_dir() else {}
        try:
            s = core_skills.parse(folder.as_posix(), files)
        except core_policy.PolicyError as e:
            raise CliError(f"{path}: the skill {name} is not one mand skills push takes ({e}).") from e
        out.append(RoleSkill(s.name, tuple(r.strip() for r in roles), {core_skills.MAIN: s.content, **s.files}))
    loose = sorted(p.name for p in path.parent.iterdir() if p.is_dir() and p.name not in items)
    if loose:
        raise CliError(f"{path}: the skill {loose[0]} has no line here, so no role would get it.")
    return out


def skills_for(name: str, role_skills: list[RoleSkill], register: list[core_roles.Role] | None = None) -> list[str]:
    """The pack's skills the agent called `name` gets, in the pack's order: those for every agent, those of each role in
    `register` (the default pack's when None) that names it as its agent, and those for builders when it acts as no
    role or as one that may build."""
    register = core_roles.pack() if register is None else register
    roles = [r for r in register if r.agent and r.agent.lower() == name.strip().lower()]
    words = {EVERY, *(r.name.lower() for r in roles)}
    if not roles or any(set(r.may) & set(core_roles.WRITES) for r in roles):
        words.add(BUILDERS)
    return [s.name for s in role_skills if words & {r.lower() for r in s.roles}]


def with_skills(text: str, names: list[str]) -> str:
    """An agent file's text with `skills` naming `names`, last in its block between the `---` lines. A name YAML would
    read as something else (a board skill called "Design: web") is quoted."""
    end = core_agents.FRONT.match(text).end("head")
    flow = yaml.safe_dump(list(names), default_flow_style=True, width=10**6, allow_unicode=True).strip()
    return f"{text[:end]}\nskills: {flow}{text[end:]}"


def role_skill_files(role_skills: list[RoleSkill], agents: dict[str, str],
                     on_base: Callable[[str], bool]) -> dict[str, str]:
    """What the last commit writes of the roles' skills: each file of each skill an agent file in `agents` ({path:
    text}) names, unless the base has that skill already."""
    named = {s for path, text in agents.items() for s in core_agents.parse(path, text).skills or ()}
    return {f"{core_skills.DIR}/{s.name}/{p}": t for s in role_skills if s.name in named and not on_base(s.skill)
            for p, t in s.files.items()}


# --- the interview -----------------------------------------------------------------------------------------------
Ask = Callable[[str, str], str]     # (prompt, suggestion) -> the answer, the suggestion when Enter was pressed


def suggest_go_paths(root: Path, pack_paths: list[str]) -> list[str]:
    found = []
    for pat in PROD_PATHS:
        probe = pat[:-2] if pat.endswith("/*") else pat
        if (pat.endswith("/*") and (root / probe).is_dir()) or (not pat.endswith("/*") and glob.glob(str(root / pat))):
            found.append(pat)
    return list(dict.fromkeys([*pack_paths, *found]))


def ask_pack(ask: Ask, say: Callable[[str], None], label: str, suggestion: str = "default") -> str:
    """The first question when `--pack` named none: the pack the rules start from, by its number or its name. Enter
    keeps the `suggestion`: the default pack, or the team pack when `mand start` invited 2 or more people."""
    offered = [(n, starter_pack(pack_dir(n))) for n in STARTER_PACKS]
    listing = "\n".join(f"    {i}. {p.title}: {p.summary}" for i, (_, p) in enumerate(offered, 1) if p)
    # Enter names the suggestion as the list does, "2, Small team", not by its folder's name (STK-2807 run 3)
    named = next((f"{i}, {p.title}" for i, (n, p) in enumerate(offered, 1) if n == suggestion and p),
                 f"the {suggestion} pack")
    while True:
        typed = ask(f"{label} Which pack should your rules start from?\n"
                    f"    Pick one by number, or press Enter for {named}.\n" + listing, "").strip().lower()
        if not typed:
            return suggestion
        if typed == "default":
            return "default"
        if typed.isdigit() and 1 <= int(typed) <= len(offered):
            return offered[int(typed) - 1][0]
        if typed in STARTER_PACKS:
            return typed
        say(f"    Pick a number from 1 to {len(offered)}, or press Enter for the default pack.")


def default_agents(facts: BoardFacts) -> list[str]:
    """The agents `mand init` assumes: the board's own, and the default register's Planner, Builder and Reviewer, each
    once (a board that has one by that name keeps it)."""
    wanted = {r.name.lower(): r.agent for r in core_roles.pack() if r.agent and r.name in DEFAULT_AGENTS}
    names = [a.lower() for a in facts.suggested_agents()]
    return [*facts.suggested_agents(), *(wanted[k] for k in DEFAULT_AGENTS_LOWER if k in wanted and k not in names)]


def board_self(facts: BoardFacts, login: str):
    """Whoever runs init, as the board names them: the person the GitHub `login` matches by name or email, else the
    Multica member the board's token belongs to, else None."""
    hit = facts.find(login, "person") if login else None
    if hit is not None and hit.type == "person":
        return hit
    acct = facts.account
    if acct is None or not getattr(acct, "id", ""):
        return None
    found = facts.find(acct.id, "person")
    return found if found is not None and found.type == "person" else acct


def board_name(facts: BoardFacts, actor) -> str:
    """How the owner question suggests a board person: by name when that name finds them alone, else by id."""
    named = facts.find(actor.name, "person") if actor.name else None
    return actor.name if named is not None and named.id == actor.id else actor.id


def interview(ask: Ask, say: Callable[[str], None], root: Path, pack_paths: list[str],
              read: Callable[[str], BoardFacts] = read_board, choose_pack: bool = False, workspace: str = "",
              user: Callable[[], str] = lambda: "", owner: str = "",
              pack_suggestion: str = "default") -> tuple[Answers, BoardFacts]:
    """The 3 questions (the pack when `choose_pack`, who is accountable, the paths that always need the owner's go; 2
    when `--pack` named the pack), then one more for a board that has history: watch for a week first, or rules on now.
    Everything else is a default (`assumed` lists them for the pull request). `workspace` is the Multica workspace
    ('' for git only), `user` the GitHub login of whoever runs this. It is suggested as the owner as it is without a
    workspace; with one, as the board person it matches, else the signed-in member, and then kept as that person's
    GitHub login. `owner` (`--owner`, the owner `mand start` made) is suggested instead. `pack_paths` are the pack's
    go paths; a picked pack brings its own, and Enter at the first question picks `pack_suggestion`."""
    total = 3 if choose_pack else 2

    def n(i: int) -> str:
        return f"{i + total - 2}/{total}"
    say(INTRO.format(n=total))
    a = Answers()
    if choose_pack:
        a.pack = ask_pack(ask, say, f"1/{total}", pack_suggestion)
        pack_paths = pack_go_paths(pack_dir(a.pack))
    facts = read(workspace)
    if workspace and facts.note:
        raise CliError(board_unread(facts.note, "run mand init --workspace none"))
    a.workspace = (facts.slug or workspace) if workspace else ""
    a.repos = [here] if (here := local.github_repo(root)) else []
    login = user()
    mine = board_self(facts, login) if workspace else None
    suggested = owner or (login if not workspace else (board_name(facts, mine) if mine is not None else ""))
    while not a.owner:
        a.owner = _as_list(ask(f"{n(1)} Who is accountable for the team's work?\n"
                               "    Names or emails as on the board, separated by commas. "
                               "They hold every right: release, go and ship.", suggested))
        if not a.owner:
            say("    Name at least one person.")
    if login and mine is not None and any((p := facts.find(t, "person")) is not None and p.id == mine.id
                                          for t in a.owner):
        a.github[mine.id] = login
    a.go_paths = _as_list(ask(f"{n(2)} Which paths always need the owner's go before a change merges?\n"
                              "    Patterns like infra/*, separated by commas.",
                              ", ".join(suggest_go_paths(root, pack_paths))))
    a.agents = default_agents(facts)
    a.new_agents = [t for t in a.agents if facts.find(t, "agent") is None and not github_login(t)]
    a.deploys = "deployments"
    if a.workspace and facts.history is False:
        a.writes = True
    elif a.workspace:
        a.writes = ask("Watch for a week first, or rules on now? Type watch or on.\n"
                       "    Watch only reads: your board gets no post from Mandately. On posts its asks and the merge check at once.",
                       "watch").strip().lower() in ("on", "rules on", "now")
    return a, facts


def unmarked_fixes(a: Answers) -> str:
    """The caveat on change fail rate when the team does not mark fixes, else ''."""
    if not a.fixes_unmarked:
        return ""
    return ("Change fail rate needs a mark on the changes that fix a broken deploy. Until your team marks fixes, it "
            "shows no signal, or a floor when a revert or rollback shows a failure. Add the mark under `fixes` in "
            "`lifecycle.yml` when you start.")


def _one(s: str) -> str:
    s = s.strip()
    return "" if s.lower() == "none" else s


def undercount(a: Answers) -> str:
    """The caveat on agent-made numbers when agents' commits may not say an agent wrote them, else ''."""
    if a.signed == "yes":
        return ""
    return ("Agent-made shares may undercount. Mandately knows a change is an agent's by its account or by a "
            "co-author line in its commits" + (", and you said your agents' commits carry none" if a.signed == "no"
                                               else "") +
            ". List every agent account under `agents` in people.yml, or have your agents sign their commits.")


# --- the files ---------------------------------------------------------------------------------------------------
def _is_pack(d: Path) -> bool:
    return (d / "people.yml").is_file() or (d / STARTER).is_file()


def pack_dir(name: str) -> Path:
    d = Path(str(resources.files("mandately") / "packs" / name))
    if not _is_pack(d):
        root = Path(str(resources.files("mandately") / "packs"))
        names = sorted(p.name for p in root.iterdir() if _is_pack(p))
        raise CliError(f"There is no pack called {name}. The packs in this version: {', '.join(names)}.")
    return d


@dataclass(frozen=True)
class StarterPack:
    """A pack written as changes to another (STK-2977): its `pack.yml`."""
    title: str                  # as the first question offers it
    summary: str                # who it is for, beside the title
    over: str                   # the pack its changes are written over
    changes: dict[str, dict]    # a rules file -> a dotted key in it -> the value this pack gives that key


def starter_pack(pack: Path) -> StarterPack | None:
    """A pack's `pack.yml`, checked; None for a pack that holds each file whole (default, and the operating team's own). Raises CliError
    naming the file and the key."""
    path = pack / STARTER
    if not path.is_file():
        return None
    try:
        doc = yaml_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError) as e:
        raise CliError(f"Could not read {path} ({e}).") from e
    if not isinstance(doc, dict):
        raise CliError(f"{path}: must be a mapping with title, summary, over and changes, like the solo pack's.")
    for key in ("title", "summary", "over"):
        if not isinstance(doc.get(key), str) or not doc[key].strip():
            raise CliError(f"{path}: `{key}` is empty.")
    if doc["over"].strip() == pack.name:
        raise CliError(f"{path}: `over` names this pack itself. Name the pack its changes are written over.")
    changes = doc.get("changes") or {}
    if not isinstance(changes, dict) or not all(isinstance(v, dict) for v in changes.values()):
        raise CliError(f"{path}: `changes` maps a rules file to the keys this pack changes in it.")
    for name in changes:
        if name not in core_policy.FILES:
            raise CliError(f"{path}: `changes` names {name}, which is not one of {', '.join(core_policy.FILES)}.")
        if (pack / name).is_file():
            raise CliError(f"{path}: `changes` names {name}, which this pack also holds whole. Keep one of the two.")
    return StarterPack(doc["title"].strip(), doc["summary"].strip(), doc["over"].strip(),
                       {str(k): dict(v) for k, v in changes.items()})


def pack_text(pack: Path, name: str) -> str:
    """One of the pack's files (PACK_FILES), whole. A pack that holds it gives it as it is. A starter pack gives the
    file of the pack it is written over, with each of its changes made there and every comment kept (yamledit); its
    own README.md follows that pack's. Raises CliError naming the change that no longer finds its key."""
    meta = starter_pack(pack)
    own = pack / name
    if meta is None or (own.is_file() and not name.endswith(".md")):
        return own.read_text()
    text = pack_text(pack_dir(meta.over), name)
    if own.is_file():
        return text.rstrip("\n") + "\n\n" + own.read_text()
    for key, value in meta.changes.get(name, {}).items():
        try:
            text = set_value(text, tuple(str(key).split(".")), value, block=isinstance(value, list))
        except EditError as e:
            raise CliError(f"{pack / STARTER}: changes.{name}.{key}: {e}") from None
    return text


def pack_go_paths(pack: Path) -> list[str]:
    """The pack's go paths: the interview suggests them."""
    return (yaml_load(pack_text(pack, "sensitive.yml")) or {}).get("go_paths") or []


def _people(typed: list[str], a: Answers, facts: BoardFacts, aliases: dict[str, str], prefer: str = "person") -> list:
    """Each account once, as (id, its name for a comment). A person found on the board with a GitHub login is named by
    the login, and their board id becomes an alias of it; an agent by its id (multica-agent:<id>), its name beside it;
    anyone else is named as typed."""
    out: list = []
    for t in typed:
        actor = facts.find(t, prefer)
        if actor is None:
            key, name = t, ""
        else:
            login = (a.github.get(actor.id) or a.github.get(t) or a.github.get(actor.name)) \
                if actor.type == "person" else None
            key, name = login or actor.id, (actor.name if actor.name not in (actor.id, login) else "")
            if login and login != actor.id:
                aliases[actor.id] = login
        if key not in [k for k, _ in out]:
            out.append((key, name))
    return out


def reader_account(a: Answers, facts: BoardFacts) -> str | None:
    """The account the board's token belongs to, when it is not a person the owner named: it is written as an
    agent, so the asks it posts in the rules-on week never count as a person's touches."""
    acct = facts.account
    if acct is None or not getattr(acct, "id", None):
        return None
    named = {*a.owner, *a.deciders, *a.github.values()}
    named |= {x.id for x in (facts.find(t, "person") for t in [*a.owner, *a.deciders]) if x is not None}
    return None if acct.id in named else acct.id


def reader_label(facts: BoardFacts) -> str:
    """The reader account's name, when its id does not say it (a member without an email is multica-member:<id>)."""
    name = getattr(facts.account, "name", "") or ""
    return name if name and name != getattr(facts.account, "id", None) else ""


def status_map(statuses: list[dict], states: Mapping[str, dict | None],
               pack: dict[str, str] | None = None) -> dict[str, str]:
    """The pack's own mapping, plus each board status it does not name, by the status's category: where the pack maps
    that category's key, there (a custom "qa" in in_review goes where the pack puts in_review), else to the state of
    that name, else to the pack's first state of that category, read as one of the five words a state's `category`
    takes (core.policy `BOARD_CATEGORIES`, `CATEGORIES`, which a board may use itself). A pack whose states are not the
    board's words keeps every row it has (STK-2696: the operating team's pack lost 5 of its 6)."""
    out = dict(pack or {})
    category = {name: spec["category"] for name, spec in core_policy.categorised(states, out).items()}
    for s in statuses:
        key, cat = str(s.get("key") or ""), str(s.get("category") or "")
        if key and key not in out:
            word = core_policy.BOARD_CATEGORIES.get(cat, cat)
            to = out.get(cat) if out.get(cat) in states else cat if cat in states else \
                next((name for name, c in category.items() if c == word), None)
            if to:
                out[key] = to
    return out


def connections_text(a: Answers, facts: BoardFacts) -> str:
    lines = ["# What Mandately reads. No credentials here: each connection finds its own on the machine that",
             "# runs mand watch (see the install guide).", ""]
    if a.workspace:
        lines += ["board:", "  kind: multica", f"  workspace: {_s(a.workspace)}",
                  "  writes: true   # the rules are on: Mandately posts its asks. false is the watch week: it only reads"
                  if a.writes else
                  "  writes: false   # the watch week: Mandately only reads. true turns the rules on: it posts its asks"]
    if a.repos:
        lines += ["git:", "  kind: github", "  repos:", *[f"    - {_s(r)}" for r in a.repos]]
        if a.workspace:     # rules on is every connection's writes (core.control): the merge check is the git one
            lines.append("  writes: true   # the rules are on: Mandately posts the merge check on each pull request. "
                         "false is the watch week: it only reads" if a.writes else
                         "  writes: false   # the watch week: Mandately only reads. true turns the rules on: it posts "
                         "the merge check")
        extra = [w for w in dict.fromkeys(x.lower() for x in a.tools) if w not in AGENT_MARKERS]
        if extra:
            markers = ", ".join(_s(w) for w in [*AGENT_MARKERS, *extra])
            lines.append(f"  agent_markers: [{markers}]   # in a co-author line, these mark an agent's commit")
        if a.deploys in ("releases", "workflow", "none"):
            lines.append(f"  deploys: {a.deploys}   # what counts as a deploy: deployments, releases, workflow or none")
        if a.deploys == "workflow":
            lines.append(f"  workflows: [{', '.join(_s(w) for w in a.workflows or ['deploy'])}]   # each run of one on "
                         "the main branch is a deploy")
        envs = [e.strip() for e in a.environments if e.strip()]
        if a.deploys == "deployments" and envs and [e.lower() for e in envs] != ["production"]:
            lines.append(f"  environments: [{', '.join(_s(e) for e in envs)}]   # the deployment environments that "
                         "are deploys")
        if facts.issue_prefix:
            lines.append(f"  issue_prefix: {_s(facts.issue_prefix)}   # a pull request naming "
                         f"{facts.issue_prefix}-12 belongs to that issue")
    return "\n".join(lines) + "\n"


def _s(v: str) -> str:
    return yaml.safe_dump([v], default_flow_style=True).strip()[1:-1]


def answered_files(pack: Path, a: Answers, facts: BoardFacts) -> dict[str, str]:
    """The pack's files with the answers written into them, plus connections.yml."""
    if not a.workspace and not a.repos:
        raise CliError("Mandately needs a board or a repository to read. Run mand init again and name one.")
    text = {n: pack_text(pack, n) for n in PACK_FILES}
    aliases: dict[str, str] = {}
    owner, deciders = _people(a.owner, a, facts, aliases), _people(a.deciders, a, facts, aliases)
    agents = _people(a.agents, a, facts, aliases, prefer="agent")
    reader = reader_account(a, facts)
    if reader and reader not in [k for k, _ in agents]:
        label = reader_label(facts)
        agents.append((reader, (f"{label}, " if label else "") + "the account Mandately reads the board with"))
    people = set_value(text["people.yml"], "owner", owner, block=True)
    for role in ("release", "go", "ship"):
        people = set_value(people, ("roles", role), deciders, block=True)
    people = set_value(people, "agents", agents, block=True)
    text["people.yml"] = set_value(people, "aliases", aliases)
    text["sensitive.yml"] = set_value(text["sensitive.yml"], "go_paths", a.go_paths, block=True)
    request = (yaml_load(text["lifecycle.yml"]) or {}).get("request", {})
    have = {str(k): str(v) for k, v in (request.get("board_status") or {}).items()}
    mapping = status_map(facts.statuses, request.get("states") or {}, have)
    if mapping != have:
        text["lifecycle.yml"] = set_value(text["lifecycle.yml"], ("request", "board_status"), mapping)
    for key in FIX_KEYS:
        if key in a.fixes and a.fixes[key]:
            value = a.fixes[key] if key == "metadata" else _as_list(a.fixes[key])
            text["lifecycle.yml"] = set_value(text["lifecycle.yml"], ("fixes", key), value)
    text[local.CONNECTIONS] = connections_text(a, facts)
    return text


def github_login(typed: str) -> bool:
    """A name that is a GitHub account, not an agent a board could run: a bot (`dependabot[bot]`) or an app's login."""
    t = typed.strip().lower()
    return t.endswith("[bot]") or t.startswith("app/")


def agent_files(a: Answers, facts: BoardFacts, role_skills: list[RoleSkill] | None = None) -> dict[str, str]:
    """A starter definition (core.agents) for each agent of answer 5 that the board knows as an agent, and for each one
    the team asked Mandately to make there (`new_agents`), by its path in the repository: `.mandately/agents/<name>.md`.
    Each names, under `skills`, the skills of `role_skills` its role gets (skills_for), the guides picked at the last
    question, and the skills the agent holds on the board now: the list is the agent's whole list, so `mand agents
    push` only adds (STK-2982 review)."""
    return {path: text for path, (text, _) in _agent_files(a, facts, role_skills).items()}


def unread_agents(a: Answers, facts: BoardFacts) -> list[str]:
    """The board's agents init writes a file for whose skills on the board could not be read, by name: their files
    name only their roles' skills and the guides, so `mand agents push` takes off what else they hold."""
    return [name for text, name in _agent_files(a, facts, None, skills=True).values() if name]


def _agent_files(a: Answers, facts: BoardFacts, role_skills: list[RoleSkill] | None,
                 skills: bool | None = None) -> dict[str, tuple[str, str]]:
    """{path: (text, the agent's name when it is on the board and its skills there could not be read, else "")}.
    `skills` names skills in the files even without `role_skills`; by default only with them."""
    out: dict[str, tuple[str, str]] = {}
    register = core_roles.pack() if role_skills else []
    naming = bool(role_skills) if skills is None else skills
    for typed in a.agents:
        actor = facts.find(typed, "agent")
        if typed.lower() in {n.lower() for n in a.new_agents} and actor is None:
            name = typed
        elif actor is None or actor.type != "agent":
            continue
        else:
            name = actor.name
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "agent"
        path = f"{local.DIR}/{core_agents.DIR}/{slug}.md"
        n = 2
        while path in out:
            path, n = f"{local.DIR}/{core_agents.DIR}/{slug}-{n}.md", n + 1
        held = facts.skills_of(actor) if actor is not None else []
        named = list(dict.fromkeys([*skills_for(name, role_skills or [], register), *a.guides, *(held or [])]))
        out[path] = (with_skills(core_agents.starter(name), named) if naming and named else core_agents.starter(name),
                     name if actor is not None and held is None else "")
    return out


def check_files(files: dict[str, str]) -> None:
    """The answered files must load as rules before anything is pushed."""
    with tempfile.TemporaryDirectory() as d:
        for n, t in files.items():
            (Path(d) / n).write_text(t)
        local.load_rules(Path(d))
        local.load_connections(Path(d))


# --- the pull request --------------------------------------------------------------------------------------------
@dataclass
class Opened:
    branch: str
    pushed: bool
    url: str | None
    next_step: str


def fix_text(a: Answers) -> str:
    if a.fixes_unmarked:
        return "nothing yet"
    if a.fixes.get("projects"):
        return "an issue in the board project " + ", ".join(f"`{x}`" for x in _as_list(a.fixes["projects"]))
    if a.fixes.get("metadata"):
        return "the field " + ", ".join(f"`{k}` = `{v}`" for k, v in a.fixes["metadata"].items())
    labels = _as_list(a.fixes.get("labels")) or ["hotfix", "incident"]
    return "the label " + ", ".join(f"`{x}`" for x in labels)


def pr_body(a: Answers, facts: BoardFacts, pack: str, hooks: bool = True, guides: list[Guide] | None = None,
            role_skills: list[RoleSkill] | None = None) -> str:
    """The pull request's description. `role_skills` are the roles' skills the last commit writes."""
    def cell(xs: list[str]) -> str:
        return ", ".join(f"`{x}`" for x in xs) or "nobody else"
    reader = reader_account(a, facts)
    agents_cell = cell(a.agents) if a.agents else "none named"
    if reader and reader not in a.agents:
        label = reader_label(facts)
        agents_cell += f", and `{reader}`" + (f" ({label})" if label else "") + ", the account Mandately reads the board with"
    asked = [("Accountable", cell(a.owner)), ("Paths that always need the owner's go", cell(a.go_paths))]
    if a.pack:
        asked.insert(0, ("Pack", f"`{a.pack}`"))
    assumed = [("Board", f"Multica workspace `{a.workspace}`" if a.workspace else "none, git only"),
               ("Rules", "on: Mandately posts its asks and the merge check at once" if a.writes else
                "watching: Mandately only reads for a week, and its asks wait" if a.workspace else "none, git only"),
               ("Repositories", cell(a.repos) if a.repos else "none, the board only"),
               ("Agents", agents_cell),
               ("Release, go and ship besides the owner", cell(a.deciders)),
               ("Deploys", {"releases": "published GitHub releases", "none": "none",
                            "workflow": f"runs of the GitHub Actions workflows {cell(a.workflows or ['deploy'])}"}.get(
                   a.deploys, f"GitHub deployments to {cell(a.environments or ['production'])}") if a.repos else "none"),
               ("A fix is marked by", fix_text(a)),
               ("Agents' commits carry a co-author line", {"yes": "yes", "no": "no"}.get(a.signed, "unknown, so the "
                                                                                           "report's agent shares carry a caveat")),
               ("Guides", "none")]
    if a.github:
        assumed.append(("GitHub login of the owner", ", ".join(f"`{v}`" for v in a.github.values())))
    titles = {g.name: g.title for g in guides or []}
    if a.guides:
        assumed[-1] = ("Guides", ", ".join(
            f"{titles.get(n, n)}: " + (w if LINK.fullmatch(w) else f"`{w}`" if w else "a starter to fill in")
            for n, w in a.guides.items()))
    if role_skills:
        assumed.append(("Skills of the agents' roles", ", ".join(
            f"`{s.name}`" + (" (blanks to fill in)" if s.blanks else "") for s in role_skills)))
    table = "\n".join(f"| {q} | {v} |" for q, v in asked)
    assumed_table = "\n".join(f"| {q} | {v} |" for q, v in assumed)
    statuses = (f"\nYour board's {len(facts.statuses)} statuses are mapped in `lifecycle.yml`."
                if facts.statuses else "")
    for caveat in (undercount(a), unmarked_fixes(a)):
        if caveat:
            statuses += "\n\n" + caveat
    third = ("\n3. Claude Code's hook, in `.claude/settings.json`, and Mandately's tools, in `.mcp.json`, for the "
             "sessions people start by hand. Once your rules are on, the hook gives a session its brief again after "
             "Claude Code compacts the conversation: the issue its branch names, that issue's consent and your rules "
             "(`mand brief`). The tools let the session read the brief, check a path, ask a person, file a step and "
             "leave a note. Neither refuses: the merge check on each pull request decides the merge."
             if hooks else "")
    starters = agent_files(a, facts)
    second = (" It also holds a file for each board agent you named, in `.mandately/agents/`: after you merge, "
              "`mand agents push` sends them to Multica." if starters else "")
    if starters and (role_skills or a.guides):
        second += (" Each file lists all of its agent's skills: those of its role, the guides you picked and the skills "
                   "it holds on your board now. So that push only adds skills.")
        unread = unread_agents(a, facts)
        if unread:
            why = f" ({facts.agents_note.rstrip('.')})" if facts.agents_note else ""
            second += (f" Mandately could not read the skills on your board of {', '.join(f'`{n}`' for n in unread)}"
                       f"{why}. Their files leave those skills out, and that push takes them off. Add them to each "
                       "file before you merge.")
    what = last_commit(bool(a.guides), bool(role_skills))
    blanks = wrote_starter(a) or any(s.blanks for s in role_skills or ())
    last = (f"\n{3 + hooks}. {what[:1].upper()}{what[1:]}, {'as skills ' if a.guides else ''}in `skills/`"
            + (", with starters to fill in before you merge." if blanks else ".")
            if what else "")
    return f"""Your team's rules for Mandately, from `mand init`. Nothing runs until this is merged.

This pull request has {2 + hooks + bool(a.guides or role_skills)} commits:
1. The {pack} pack, as shipped in mandately {__version__}.
2. Your answers, as a change to that pack. This is the one to review.{second}{third}{last}

| question | answer |
|---|---|
{table}

## What Mandately assumed, change it in Flows

| setting | now |
|---|---|
{assumed_table}
{statuses}

After you merge:
1. `git pull`
2. `mand up` starts the stack: it waits for these rules, then runs the watch and the dashboards, measures your baseline once and installs the wake and the schedule. Without a stack, `mand watch` records what these rules would decide, beside what your team decides. It changes nothing.
3. Every setup command ends with the first piece `mand ready` finds missing: follow it.
4. Protect `main` in Integrations once the merge check has run on a pull request: it cannot be required before, because the check runs only on the rules this pull request puts on `main`.

To change a rule later, edit the file and open a pull request. Changes to `.mandately/` always need the owner's go.
"""


def claude_settings(root: Path, base: str, base_branch: str) -> str | None:
    """The repository's `.claude/settings.json` on `base` with Mandately's hook added and the hooks of earlier versions
    removed, everything else kept; None when it is that already. Raises CliError, before any branch is made, when the
    file is not a settings object Claude Code could read."""
    have = local.git(root, "show", f"{base}:{SETTINGS}", check=False)
    try:
        doc = json.loads(have) if have.strip() else None
    except json.JSONDecodeError as e:
        raise CliError(f"{SETTINGS} on {base_branch} is not valid JSON ({e.msg}, line {e.lineno}). Fix it, "
                       "then run mand init again.") from None
    if doc is not None and not (isinstance(doc, dict) and isinstance(doc.get("hooks", {}), dict)):
        raise CliError(f"{SETTINGS} on {base_branch} is not a Claude Code settings file: it should be an object, "
                       "with `hooks` an object too. Fix it, then run mand init again.")
    new = check.settings_with_hooks(doc)
    return None if new == doc else json.dumps(new, indent=2) + "\n"


def claude_mcp(root: Path, base: str, base_branch: str) -> str | None:
    """The repository's `.mcp.json` on `base` with Mandately's server added; None when it names one called `mandately`
    already. Raises CliError, before any branch is made, when the file is not one Claude Code could read."""
    have = local.git(root, "show", f"{base}:{MCP}", check=False)
    try:
        doc = json.loads(have) if have.strip() else {}
    except json.JSONDecodeError as e:
        raise CliError(f"{MCP} on {base_branch} is not valid JSON ({e.msg}, line {e.lineno}). Fix it, then run mand "
                       "init again.") from None
    if not (isinstance(doc, dict) and isinstance(doc.get("mcpServers", {}), dict)):
        raise CliError(f"{MCP} on {base_branch} is not a Claude Code MCP file: it should be an object, with "
                       "`mcpServers` an object too. Fix it, then run mand init again.")
    if mcp_cli.NAME in doc.get("mcpServers", {}):
        return None
    doc.setdefault("mcpServers", {})[mcp_cli.NAME] = dict(mcp_cli.SERVER)
    return json.dumps(doc, indent=2) + "\n"


IDENTITY = ("git needs your name and email to commit. Set them with git config --global user.name and "
            "git config --global user.email, then run mand init again.")


def _commit(wt: Path, message: str, *paths: str) -> None:
    # --force: a team that ignores .claude/ still sees the hooks to review
    local.git(wt, "add", "--force", "--", *(paths or (local.DIR,)))
    r = subprocess.run(["git", "-C", str(wt), "commit", "--quiet", "-m", message], capture_output=True, text=True)
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip()
        if "user.email" in msg or "user.name" in msg or "identity" in msg.lower():
            raise CliError(IDENTITY)
        raise CliError(f"git commit failed: {msg}")


@dataclass
class Base:
    branch: str                 # origin's main branch, or the current branch without an origin
    ref: str                    # what the rules branch starts from: origin/<branch>, or HEAD
    settings: str | None        # .claude/settings.json with the hook added, None when it is there
    mcp: str | None = None      # .mcp.json with Mandately's server added, None when it is there


def base_for(root: Path, branch: str = BRANCH, push: bool = True) -> Base:
    """Every check that would stop the pull request, run before the questions so nobody answers them for a branch
    that cannot be made (STK-2680: a failed fetch read as "main has no commits yet", and git's missing name and email
    showed only after the last answer). Raises CliError naming what to fix."""
    remote = local.has_origin(root)
    if push and not remote:
        raise CliError("This repository has no origin to open a pull request on. Add one, or run with --no-push "
                       "to make the branch here.")
    if any(subprocess.run(["git", "-C", str(root), "var", v], capture_output=True).returncode != 0
           for v in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT")):
        raise CliError(IDENTITY)
    base_branch = local.main_branch(root) if remote else (local.git(root, "branch", "--show-current") or "main")
    base = f"origin/{base_branch}" if remote else "HEAD"
    if remote:
        r = local.quiet(["git", "-C", str(root), "fetch", "--quiet", "origin", base_branch], root)
        if r.returncode != 0 and (push or not local.git(root, "rev-parse", "--verify", "--quiet", base, check=False)):
            why = (r.stderr or r.stdout).strip().splitlines()
            raise CliError(f"Could not fetch {base_branch} from origin ({why[-1] if why else 'no reason given'}). "
                           "Check that git fetch and git push work in this checkout, then run mand init again.")
    if not local.git(root, "rev-parse", "--verify", "--quiet", base, check=False):
        raise CliError(f"{base_branch} has no commits yet. Make a first commit, then run mand init again.")
    if local.git(root, "rev-parse", "--verify", "--quiet", f"{base}:{local.DIR}", check=False):
        raise CliError(f"This repository already has .mandately/ on {base_branch}. "
                       "Change its rules by pull request instead.")
    taken = local.git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False) or (
        remote and local.git(root, "ls-remote", "--heads", "origin", branch, check=False))
    if taken:
        raise CliError(f"A branch called {branch} already exists. Delete it, or run with --branch to pick "
                       "another name.")
    return Base(base_branch, base, claude_settings(root, base, base_branch), claude_mcp(root, base, base_branch))


def open_pull_request(root: Path, pack: Path, pack_name: str, files: dict[str, str], a: Answers,
                      facts: BoardFacts, branch: str = BRANCH, push: bool = True, start: Base | None = None,
                      guides: list[Guide] | None = None) -> Opened:
    start = start or base_for(root, branch, push)
    base_branch, base, settings = start.branch, start.ref, start.settings
    claude = {path: text for path, text in ((SETTINGS, settings), (MCP, start.mcp)) if text}
    role_skills = load_role_skills(pack)
    agents = agent_files(a, facts, role_skills)
    skill_files = role_skill_files(role_skills, agents, on_base_of(root, base))
    written_skills = [s for s in role_skills if s.skill in skill_files]

    tmp = Path(tempfile.mkdtemp(prefix="mandately-init-"))
    wt = tmp / "wt"
    local.git(root, "worktree", "add", "--quiet", "-b", branch, str(wt), base)
    pushed = False
    try:
        d = wt / local.DIR
        d.mkdir()
        for n in PACK_FILES:
            (d / n).write_text(pack_text(pack, n))
        default = pack.resolve() == core_policy.DEFAULT_PACK.resolve()
        for n in OPTIONAL_PACK_FILES:
            if (pack / n).is_file() and not (default and n in FROM_DEFAULT):
                shutil.copyfile(pack / n, d / n)
        if not default:     # the default pack's register is read from the package (core.roles.load), as FROM_DEFAULT
            for path, text in core_roles.files(pack / core_roles.DIR, core_roles.DIR).items():
                (d / path).parent.mkdir(exist_ok=True)
                (d / path).write_text(text)
        _commit(wt, f"Mandately: the {pack_name} pack, as shipped in mandately {__version__}")
        for n, t in files.items():
            (d / n).write_text(t)
        for path, text in agents.items():
            (wt / path).parent.mkdir(parents=True, exist_ok=True)
            (wt / path).write_text(text)
        _commit(wt, "Mandately: your answers from mand init")
        if claude:
            for path, text in claude.items():
                (wt / path).parent.mkdir(exist_ok=True)
                (wt / path).write_text(text)
            _commit(wt, "Mandately: Claude Code's hook and Mandately's tools, for the sessions people start by hand",
                    *claude)
        written = {**skill_files, **guide_files(guides or [], a)}    # a guide the team picked wins over a role's skill
        if written:
            for path, text in written.items():
                (wt / path).parent.mkdir(parents=True, exist_ok=True)
                (wt / path).write_text(text)
            _commit(wt, f"Mandately: {last_commit(bool(a.guides), bool(written_skills))}", *written)
        if not push:
            return Opened(branch, False, None, f"The branch {branch} is ready here. Push it and open a pull "
                                               f"request to {base_branch}.")
        local.git(wt, "push", "--quiet", "-u", "origin", branch)
        pushed = True
        slug = local.github_repo(root)
        body = pr_body(a, facts, pack_name, bool(claude), guides, written_skills)
        url = _gh_pr(wt, slug, base_branch, branch, body) if slug else None
        if url:
            return Opened(branch, True, url, "Review it and merge it. Then run mand baseline and mand watch.")
        compare = f"https://github.com/{slug}/compare/{base_branch}...{branch}?expand=1" if slug else None
        how = f"Open the pull request at {compare}" if compare else f"Open a pull request from {branch} " \
                                                                  f"to {base_branch}"
        (tmp / "pull-request.md").write_text(body)
        return Opened(branch, True, compare, f"{how}. Its description is in {tmp / 'pull-request.md'}.")
    except BaseException:
        local.git(root, "worktree", "remove", "--force", str(wt), check=False)
        if not pushed:      # a branch left behind would stop the next run ("already exists"); it is made again
            local.git(root, "branch", "-D", branch, check=False)
        raise
    finally:
        local.git(root, "worktree", "remove", "--force", str(wt), check=False)


def _gh_pr(wt: Path, slug: str, base: str, head: str, body: str) -> str | None:
    """Open the pull request with the GitHub CLI when it is installed and signed in; else None."""
    gh = shutil.which("gh")
    if not gh or subprocess.run([gh, "auth", "status"], capture_output=True).returncode != 0:
        return None
    r = subprocess.run([gh, "pr", "create", "--repo", slug, "--base", base, "--head", head,
                        "--title", "Mandately: your team's rules", "--body-file", "-"],
                       input=body, capture_output=True, text=True, cwd=wt)
    if r.returncode != 0:
        return None
    lines = r.stdout.strip().splitlines()
    return lines[-1] if lines else None
