# SPDX-License-Identifier: BUSL-1.1
"""The role register (STK-2683): each role Mandately plays behind the board as one file, `roles/<role>.md`, saying what
the role may do, its zone, who acts as it and on which model. The default pack ships eleven (Chief of staff, Planner,
Builder, Conductor, Reviewer, Merge check, Integrator, Shipper, Minter, Ops, Doctor); a team changes one by pull request
like every rule.

    ---
    name: Reviewer                # the role's name (required); the file is it in lower case with hyphens: reviewer.md
    does: Reviews each change before it merges.   # one line, what the role is for (required)
    may: [review]                 # what it may do, words from MAY (required)
    identity: {agent: Reviewer}   # who acts as it: {agent: <name>}, an agent of agents/, or `mandately` (required)
    model: claude-sonnet-5-5      # one model, or {<lane>: <model>}; an agent's role only; else the board's default
    zone: review                  # where it runs, a zone of zones.yml; else unnamed
    capacity: 2                   # items its agent works at once, for a role that may build or plan; else 1
    ---
    What the role is, in words a docs page can quote.

A team's `.mandately/roles/` goes over the default pack's register file by file: a file replaces the pack's file of the
same name, a new name adds a role, and a file holding only `retired: true` (and its `name`) retires the pack's role. Without the
folder the team runs the default pack's register as it is. (`retired`, not `off`: YAML reads the key `off` as false.)

These roles are not people.yml's `roles`, which are people's rights. A role here never holds a person's word
(`release`, `go`, `ship`): an agent's word, or Mandately's, never counts as a person's. And no one identity both
writes a change and reviews it (separation of duties, NIST SP 800-53 AC-5).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import yaml

from mandately.core import agents as core_agents, schema
from mandately.core.policy import DEFAULT_PACK, PolicyError
from mandately.core.yamlio import yaml_load

DIR = "roles"                       # under .mandately/, and in each pack
KEYS = ("name", "does", "may", "identity", "model", "zone", "capacity", "retired")
MANDATELY = "mandately"             # the identity of a role Mandately itself does, as code

# What a role may do: one closed list, each word with its meaning (docs/agents-and-automation/roles/index.md shows the
# same table).
MAY = {
    "file": "open issues on the board",
    "plan": "split a request into items, each with its order and dates",
    "brief": "write the brief an item is built from",
    "dispatch": "give released work to an agent",
    "build": "change files and commit them on a branch",
    "review": "read a change, then leave a review that passes or ask for changes",
    "check": "post the merge check on each change: whether your rules let it merge now",
    "land": "resolve what stops a change from merging once its merge check passed",
    "deploy": "run the deploy of a change once a person says ship",
    "mint": "start a test box for a change, run its checks there, and stop it after",
    "read": "read what runs in production (numbers, logs, alerts) and change nothing",
    "ask": "ask a person to decide, in the one ask shape",
    "heal": "sort a finding no heal fixed, with what its heals.yml row lets a role do by hand",
}
PERSON = ("release", "go", "ship")  # a person's words (people.yml): never a role's
WRITES = ("build",)                 # a word that writes a change
REVIEWS = ("review", "check")       # a word that passes one
TAKES = ("build", "plan")           # a word that lets a role take a plan's items (core.dispatch), within its capacity

FRONT = re.compile(r"\A---\s*\n(?P<head>.*?)\n---\s*(?:\n|\Z)(?P<body>.*)\Z", re.S)


@dataclass(frozen=True)
class Role:
    file: str                       # its path, for messages
    name: str
    does: str
    may: tuple[str, ...]
    description: str                # the file's body
    agent: str | None = None        # the agent that acts as it; None: Mandately itself
    model: str | dict[str, str] | None = None
    zone: str | None = None
    capacity: int | None = None     # how many items its agent works at once; None: 1

    @property
    def takes_items(self) -> bool:
        """May the role take a plan's items: does it build or plan?"""
        return bool(set(self.may) & set(TAKES))

    @property
    def slots(self) -> int:
        """How many items the role's agent works at once: its `capacity`, else 1."""
        return self.capacity or 1

    @property
    def identity(self) -> str:
        return f"the agent {self.agent}" if self.agent else "Mandately"


def file_name(name: str) -> str:
    """The file of the role `name`: Chief of staff is chief-of-staff.md."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") + ".md"


def parse(file: str, text: str) -> Role | None:
    """A role from its file's text, or None for a file that retires a role. Raises PolicyError naming the file
    and the key at fault."""
    m = FRONT.match(text.replace("\r\n", "\n"))
    if not m:
        raise PolicyError(f"{file}: starts with a block between two `---` lines that names the role")
    try:
        head = yaml_load(m["head"]) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"{file}: the block between the `---` lines is not valid YAML ({e})") from e
    if not isinstance(head, dict):
        raise PolicyError(f"{file}: the block between the `---` lines is a mapping of {', '.join(KEYS)}")
    head = schema.tracked("role.md", head)   # each key it reads noted, as core.schema `read` notes them
    if any(isinstance(k, bool) for k in head):
        raise PolicyError(f"{file}: a key reads as true or false, as `off` and `on` do in YAML. To retire the pack's "
                          "role, write `retired: true`")
    unknown = sorted(str(k) for k in head if k not in KEYS)
    if unknown:
        raise PolicyError(f"{file}: `{unknown[0]}` is not a key here (it takes {', '.join(KEYS)})")
    name = head.get("name")
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise PolicyError(f"{file}: `name` is the role's name, such as Reviewer")
    if name is not None and file.rsplit("/", 1)[-1] != file_name(name):
        raise PolicyError(f"{file}: `name` is {name.strip()}, so the file is named {file_name(name)}")
    if "retired" in head:
        if head["retired"] is not True or set(head) - {"name", "retired"}:
            raise PolicyError(f"{file}: `retired` is true, with the role's `name` at most, to retire the pack's role")
        return None
    if name is None:
        raise PolicyError(f"{file}: `name` is the role's name, such as Reviewer")
    does = head.get("does")
    if not isinstance(does, str) or not does.strip() or "\n" in does.strip():
        raise PolicyError(f"{file}: `does` is one line: what the role is for")
    may = head.get("may")
    if not isinstance(may, list) or not may or not all(isinstance(w, str) for w in may):
        raise PolicyError(f"{file}: `may` lists what the role may do, from: {', '.join(MAY)}")
    for w in may:
        if w in PERSON:
            raise PolicyError(f"{file}: `may` names {w}, a person's word. An agent's word, or Mandately's, never "
                              "counts as a person's: people.yml says who may say it")
        if w not in MAY:
            raise PolicyError(f"{file}: `may` names {w}, which is not a word here (the words: {', '.join(MAY)})")
    identity = head.get("identity")
    agent = identity.get("agent") if isinstance(identity, dict) and set(identity) == {"agent"} else None
    if identity != MANDATELY and not (isinstance(agent, str) and agent.strip()):
        raise PolicyError(f"{file}: `identity` is {{agent: <name>}}, the agent that acts as the role, or "
                          f"`{MANDATELY}` when Mandately itself does it")
    model = head.get("model")
    if model is not None and agent is None:
        raise PolicyError(f"{file}: `model` is for a role an agent acts as, and Mandately itself does this one")
    one = isinstance(model, str) and model.strip() and "\n" not in model.strip()
    lanes = isinstance(model, dict) and model and all(isinstance(k, str) and isinstance(v, str) and v.strip()
                                                     for k, v in model.items())
    if model is not None and not (one or lanes):
        raise PolicyError(f"{file}: `model` is one model, or a map from each lane to its model")
    zone = head.get("zone")
    if zone is not None and (not isinstance(zone, str) or not zone.strip() or "\n" in zone.strip()):
        raise PolicyError(f"{file}: `zone` is the name of one zone in zones.yml")
    capacity = head.get("capacity")
    if capacity is not None and (isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1):
        raise PolicyError(f"{file}: `capacity` is a whole number of items, 1 or more")
    if capacity is not None and not set(may) & set(TAKES):
        raise PolicyError(f"{file}: `capacity` is for a role that takes items (one that may build or plan), and this "
                          f"one may {', '.join(dict.fromkeys(may))}")
    body = m["body"].strip()
    if not body:
        raise PolicyError(f"{file}: the role's description follows the second `---` line")
    return Role(file=file, name=name.strip(), does=does.strip(), may=tuple(dict.fromkeys(may)),
                description=body + "\n", agent=agent.strip() if agent else None,
                model=model.strip() if one else {str(k): v.strip() for k, v in model.items()} if lanes else None,
                zone=zone.strip() if zone else None, capacity=capacity)


def register(team: dict[str, str], pack: dict[str, str] | None = None, zones: Iterable[str] = (),
             agents: Iterable[str] = ()) -> list[Role]:
    """The roles of `pack` ({path: text}) with `team`'s files over them, file by file, in file name order.

    `zones` and `agents` are the names the team's zones.yml and agents/ give; each is checked, in the team's own files,
    only when the team has some. Raises PolicyError for a file at fault, a file retiring a role the pack does not have,
    an identity that both writes a change and reviews one, a zone zones.yml does not name or an agent no agents/ file
    names."""
    pack = {} if pack is None else pack
    chosen = {p.rsplit("/", 1)[-1]: (p, t) for p, t in sorted(pack.items())}
    for path, text in sorted(team.items()):
        chosen[path.rsplit("/", 1)[-1]] = (path, text)
    names = sorted(p.rsplit("/", 1)[-1] for p in pack)
    roles = []
    for name, (path, text) in sorted(chosen.items()):
        r = parse(path, text)
        if r is None and (path not in team or name not in names):      # a misspelled file would retire nothing
            raise PolicyError(f"{path}: `retired` retires the pack's role of the same file name, and the pack has no "
                              f"{name} (its role files: {', '.join(names) or 'none'})")
        if r is not None:
            roles.append(r)
    zones, agents = set(zones), {a.lower() for a in agents}
    for r in (r for r in roles if r.file in team):      # a pack's role names no zone, and its agent by the role
        if zones and r.zone and r.zone not in zones:
            raise PolicyError(f"{r.file}: `zone` is {r.zone}, which zones.yml does not name")
        if agents and r.agent and r.agent.lower() not in agents:
            raise PolicyError(f"{r.file}: `identity` is the agent {r.agent}, which no file in agents/ names")
    by: dict[str, list[Role]] = {}
    for r in roles:
        by.setdefault((r.agent or "").lower(), []).append(r)
    for same in by.values():
        writes = next((r for r in same if set(r.may) & set(WRITES)), None)
        reviews = next((r for r in same if set(r.may) & set(REVIEWS)), None)
        if writes and reviews:
            w, v = next(w for w in writes.may if w in WRITES), next(w for w in reviews.may if w in REVIEWS)
            where = f"`{w}`, in this file" if writes is reviews else f"`{w}` in {writes.file}"
            raise PolicyError(f"{reviews.file}: `identity` is {reviews.identity}, which may {v} a change and also "
                              f"write one ({where}). Give one of them to another agent: no one identity does both")
    return roles


def files(folder: str | Path, prefix: str) -> dict[str, str]:
    """{prefix/<name>.md: text} for each role file in `folder`; empty when there is no such folder."""
    folder = Path(folder)
    return {f"{prefix}/{p.name}": p.read_text() for p in sorted(folder.glob("*.md"))} if folder.is_dir() else {}


def pack(name: str = "default") -> list[Role]:
    """A pack's own register, as shipped."""
    return register({}, files(DEFAULT_PACK.parent / name / DIR, f"packs/{name}/{DIR}"))


def load(directory: str | Path, zones: Iterable[str] = (), agents: Iterable[str] = ()) -> list[Role]:
    """The team's register: `directory/roles/` over the default pack's, file by file (see register)."""
    return register(files(Path(directory) / DIR, DIR), files(DEFAULT_PACK / DIR, f"packs/default/{DIR}"),
                    zones=zones, agents=agents)


def agent_id(board, register: list[Role] | None, role: str | None) -> str | None:
    """The board's id of the agent that acts as the role `role` (the register's role by name, any case; its agent by
    name on the board), or None: no role named, no register, no such role or agent, or a board whose people cannot be
    read. Who intake wakes to write a filing's consent lines (classes.yml `consent_fix`), the role an agent's ask goes
    to and the role told of a reply to Mandately's own ask (lifecycle.yml `asks.roles`, `asks.tell`, core.asks)."""
    found = next((r for r in register or [] if role and r.name.lower() == role.strip().lower() and r.agent), None)
    if found is None or board is None:
        return None
    try:
        a = core_agents.named(found.agent, board.people())
        return a.id if a else None
    except Exception:  # noqa: BLE001 - a failed read names nobody, as without the row
        return None


def team_roles(rules: Path):
    """The team's role register in the rules folder, for the cracks; None when a role file has a mistake, which `mand
    watch` names."""
    try:
        return load(rules)
    except PolicyError:
        return None
