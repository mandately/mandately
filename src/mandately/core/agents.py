# SPDX-License-Identifier: BUSL-1.1
"""Agent definitions as files (STK-2675): each of a team's agents in `.mandately/agents/<name>.md`, changed by pull
request like every rule, and pushed to the board's agents by `mand agents push`.

    ---
    name: Builder                 # the agent's name on the board (required)
    role: Builds what an issue asks, inside its consent.    # one line, the board's description of it
    model: claude-sonnet-5        # the model the board runs it on; else the board's default
    skills: [testing]             # the board's skills it gets, by name; else the ones it has (the team's own
                                  # skills, in skills/, go only to the agents that name them: core.skills)
    zone: build                   # where it runs, a zone of zones.yml; else unnamed
    ---
    Its instructions, in markdown: short, and pointing at Mandately's tools.

The body is the agent's instructions, sent to the board as written. They are the last of three layers and never the
only guard: the issue in every run, the board's records and the merge check come first, Mandately's tools second
(core.tools). A file is under `.mandately/`, so changing one needs the owner's go (the default pack's go paths).

On the ledger each agent is a row of kind `agent` (`agent:<the board's id for it>`): one `agents.push` transition per
push, and every version pushed in `data.pushes`. `version_at` is the version in effect at a time; the engine stamps it
on each run of that agent (`agent_version`), so the ledger says which definition each run used.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime

import yaml

from mandately.core import schema
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicyError
from mandately.core.yamlio import yaml_load

DIR = "agents"                      # under .mandately/
NOTE = re.compile(r"\s*\([^()]*\)$")  # the note in brackets at the end of a board name: ` (Claude Opus 5.5)`
KEYS = ("name", "role", "model", "skills", "zone")
FRONT = re.compile(r"\A---\s*\n(?P<head>.*?)\n---\s*(?:\n|\Z)(?P<body>.*)\Z", re.S)
FILE = re.compile(r"^[a-z0-9][a-z0-9._-]*\.md$")
ROLE_MAX = 255                      # Multica's description holds at most this many characters


@dataclass(frozen=True)
class Definition:
    file: str                       # its path in the repository, for messages
    name: str
    instructions: str
    role: str | None = None
    model: str | None = None
    skills: tuple[str, ...] | None = None   # None: the skills it has stay
    zone: str | None = None

    @property
    def version(self) -> str:
        """12 hex characters that change whenever anything the board gets changes."""
        doc = [self.name, self.role, self.model, list(self.skills) if self.skills is not None else None,
               self.instructions.strip()]
        return hashlib.sha256(json.dumps(doc).encode()).hexdigest()[:12]


def parse(file: str, text: str) -> Definition:
    """A definition from its file's text. Raises PolicyError naming the file and the key at fault."""
    m = FRONT.match(text.replace("\r\n", "\n"))
    if not m:
        raise PolicyError(f"{file}: starts with a block between two `---` lines that names the agent")
    try:
        head = yaml_load(m["head"]) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"{file}: the block between the `---` lines is not valid YAML ({e})") from e
    if not isinstance(head, dict):
        raise PolicyError(f"{file}: the block between the `---` lines is a mapping of {', '.join(KEYS)}")
    head = schema.tracked("agent.md", head)   # each key it reads noted, as core.schema `read` notes them
    unknown = sorted(str(k) for k in head if k not in KEYS)
    if unknown:
        raise PolicyError(f"{file}: `{unknown[0]}` is not a key here (it takes {', '.join(KEYS)})")
    name = head.get("name")
    if not isinstance(name, str) or not name.strip():
        raise PolicyError(f"{file}: `name` is the agent's name on the board")
    for key in ("role", "model", "zone"):
        if head.get(key) is not None and (not isinstance(head[key], str) or "\n" in head[key].strip()):
            raise PolicyError(f"{file}: `{key}` is one line of text")
    role = (head.get("role") or "").strip() or None
    if role and len(role) > ROLE_MAX:
        raise PolicyError(f"{file}: `role` is at most {ROLE_MAX} characters, the board's limit")
    skills = head.get("skills")
    if skills is not None and (not isinstance(skills, list) or not all(isinstance(s, str) and s for s in skills)):
        raise PolicyError(f"{file}: `skills` is a list of the board's skill names")
    body = m["body"].strip()
    if not body:
        raise PolicyError(f"{file}: the agent's instructions follow the second `---` line")
    return Definition(file=file, name=name.strip(), instructions=body + "\n", role=role,
                      model=(head.get("model") or "").strip() or None,
                      skills=tuple(dict.fromkeys(s.strip() for s in skills)) if skills is not None else None,
                      zone=(head.get("zone") or "").strip() or None)


def load(files: dict[str, str]) -> list[Definition]:
    """Every definition in `files` ({path: text}), by name. Raises PolicyError for a file at fault, a file name that is
    not `<name>.md` in lower case, or two files naming one agent."""
    out: dict[str, Definition] = {}
    for path, text in sorted(files.items()):
        if not FILE.match(path.rsplit("/", 1)[-1]):
            raise PolicyError(f"{path}: an agent's file is named in lower case, ending in .md, like builder.md")
        d = parse(path, text)
        if d.name.lower() in out:
            raise PolicyError(f"{path}: {d.name} is defined in {out[d.name.lower()].file} too")
        out[d.name.lower()] = d
    return list(out.values())


def changes(d: Definition, live: dict, team: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """What the board's copy of the agent (`live`: instructions, model, description, skills) lacks of `d`, by field;
    [] when they agree. The team's skills (`team`, core.skills) are left out: who holds them follows `core.skills.held`,
    which `mand agents push` and `mand skills push` compare on their own."""
    out = []
    if (live.get("instructions") or "").strip() != d.instructions.strip():
        out.append("instructions")
    if d.role is not None and (live.get("description") or "") != d.role:
        out.append("role")
    if d.model is not None and (live.get("model") or "") != d.model:
        out.append("model")
    if d.skills is not None and (sorted(s for s in live.get("skills") or [] if s not in team)
                                 != sorted(s for s in d.skills if s not in team)):
        out.append("skills")
    return out


def differences(d: Definition, live: dict, team: set[str], ours: set[str]) -> tuple[list[str], list[str]]:
    """(what the board's agent `live` lacks of definition `d`, by field; the skills it holds once pushed): the team's
    skills (`team`, in skills/) go to the agents whose file names them, and the skills the team's are not (`ours`: those
    in skills/ and those pushed from it before) stay as the file says, else as the board has them. The one comparison
    of `mand agents check` and `push` (cli/agents.py) and of the fact `agents.differ` (core.reactions)."""
    from mandately.core import skills
    differs = changes(d, live, ours)
    others = d.skills if d.skills is not None else live["skills"]     # no `skills` key: it keeps the others it has
    want = [*(k for k in others if k not in ours), *sorted(skills.held(d.skills, team))]
    if "skills" not in differs and sorted(want) != sorted(live["skills"]):
        differs.append("skills")
    return differs, want


# --- on the ledger ---------------------------------------------------------------------------------------------------
def row_id(agent: str) -> str:
    """The ledger row of the agent the board knows as `agent` (an actor id, `multica-agent:<id>`)."""
    return f"agent:{agent}"


def pushed(d: Definition, agent: str, commit: str | None, at: datetime, by: Actor, ledger: Ledger) -> Row:
    """Record that `by` pushed definition `d` to the board's agent `agent` at `at`, from commit `commit` of main."""
    rid = row_id(agent)
    row = ledger.get(rid) or Row(id=rid, kind="agent", state="pushed", opened=at, updated=at,
                                 data={"pushes": []})
    entry = {"version": d.version, "commit": commit, "at": at.isoformat(), "file": d.file}
    row.data.update({"name": d.name, "file": d.file, "version": d.version, "commit": commit, "zone": d.zone,
                     "model": d.model, "pushes": [*row.data.get("pushes", []), entry]})
    row.updated = max(row.updated, at)
    ledger.put(row)
    ledger.record(Transition(rid, at, "pushed", by.id, by.type, from_state="pushed" if len(row.data["pushes"]) > 1
                             else None, event=f"agents.push:{agent}:{d.version}:{at.isoformat()}", verdict="record",
                             rule="agents.push", reason=f"Pushed {d.name}, version {d.version}"
                             + (f", from {commit[:12]}." if commit else ".")))
    return row


def version_at(agent: str | None, at: datetime, ledger: Ledger) -> str | None:
    """The version of the agent `agent` (an actor id) pushed last before `at`; None when none was pushed by then."""
    row = ledger.get(row_id(agent)) if agent else None
    if row is None:
        return None
    before = [p for p in row.data.get("pushes", []) if datetime.fromisoformat(p["at"]) <= at]
    return before[-1]["version"] if before else None


# --- what `mand init` writes -----------------------------------------------------------------------------------------
def bare(name: str) -> str:
    """A board agent's name without its note in brackets, in lower case: `Conductor (Claude Opus 5.5)` is `conductor`.
    Such an agent is the agent of that name (the owner's choice of 2026-11-16, STK-3765): `joined`, core.plans
    `acts_as`."""
    return NOTE.sub("", name.strip()).lower()


def joined(names: list[str], live: list[dict], aliases: dict[str, str],
           known: dict[str, str] | None = None) -> dict[str, dict]:
    """{name, in lower case: the board's agent it is} for each of `names` (agent files' and roles' agents) the board's
    agents `live` ({id, name, actor}) have: the agent of that name; else the one whose id people.yml's `aliases` give
    that name, either way round, or that is that name, or the ledger's last push of it (`known`: {name, in lower case:
    actor id}); else the one whose name is that name with a note in brackets after it (`bare`), when exactly one is.
    Tried in that order for every name, so a board agent is at most one name's (STK-3180: one team's 11 agents listed
    as 23). The Agents screen (cli/agents.py) and dispatch (core.dispatch `board_agent`) join by this one rule: before
    STK-3765 dispatch read no bracket note, and gave `Conductor (Claude Opus 5.5)` nothing the screen showed it as."""
    ids: dict[str, set[str]] = {}
    for k, v in aliases.items():
        ids.setdefault(k.strip().lower(), set()).add(v)
        ids.setdefault(v.strip().lower(), set()).add(k)        # people.yml's way round: an id, then the name it is
    for k, v in (known or {}).items():
        ids.setdefault(k, set()).add(v)
    agents = [a for a in live if a.get("name")]
    out: dict[str, dict] = {}

    def match(test) -> None:
        taken = {str(a["id"]) for a in out.values()}
        for n in names:
            key = n.strip().lower()
            if key in out:
                continue
            hit = [a for a in agents if str(a["id"]) not in taken and test(key, a)]
            if len(hit) == 1:
                out[key] = hit[0]
                taken.add(str(hit[0]["id"]))

    match(lambda key, a: a["name"].strip().lower() == key)
    match(lambda key, a: bool(ids.get(key, set()) & {a.get("actor"), str(a["id"])})
          or key in (str(a.get("actor") or "").lower(), str(a["id"]).lower()))
    match(lambda key, a: bare(a["name"]) == key)
    return out


def pushed_ids(ledger) -> dict[str, str]:
    """{name, in lower case: the actor id its runs carry} for each agent the ledger kept a push of (its `agent` row)."""
    return {str(r.data.get("name") or "").lower(): r.id.removeprefix("agent:")
            for r in ledger.rows(kind="agent") if r.data.get("name")}


def listed(files: list[str], register: list, live: list[dict], aliases: dict[str, str],
           known: dict[str, str]) -> tuple[dict[str, str], dict[str, dict]]:
    """Every agent the Agents screen lists, once ({name, in lower case: name}), and the board's agent each one is: the
    names the agent files (`files`) and the register's roles give, joined to the board's agents `live` by
    `joined`, then each board agent no file or role names, under its own name. The Agents screen's cards and the
    menu's count (cli/agents.py `data`, `counted`) are both these (STK-5394, from cli/agents.py)."""
    names: dict[str, str] = {}
    for n in [*files, *(r.agent for r in register if r.agent)]:
        names.setdefault(n.lower(), n)
    joined_ = joined(list(names.values()), live, aliases, known)
    claimed = {str(a["id"]) for a in joined_.values()}
    for a in live:                          # the board's agents no file or role names, each under its own name
        if a.get("name") and str(a["id"]) not in claimed:
            names.setdefault(a["name"].lower(), a["name"])
            joined_.setdefault(a["name"].lower(), a)
    return names, joined_


def named(name: str, people, aliases: dict[str, str] | None = None) -> Actor | None:
    """The board's agent among `people` (Actors, people included) that is the agent `name` by `joined`'s rule: its
    name, people.yml's alias, or that name with a note in brackets (STK-3765); None. Each place that finds a role's agent
    by name finds it so (STK-4601: four compared the whole board name and never found `Conductor (Claude Opus 5.5)`)."""
    live = [{"id": a.id, "actor": a.id, "name": a.name, "of": a} for a in people if a.type == "agent"]
    hit = joined([name], live, aliases or {}).get(name.strip().lower())
    return hit["of"] if hit else None


def starter(name: str) -> str:
    """The definition `mand init` writes for an agent the team named: short, and pointing at Mandately's tools."""
    return f"""---
name: {json.dumps(name)}
role: Works on the issues it is given, inside your rules.
---
You work on the issue your board gives you. Your team's rules decide what you may change, and Mandately's tools tell
you what they say.

- Start with `brief`, naming your issue. Call it again after a compaction, or when you are unsure what you may change.
- Before you change a path the brief's scope does not name, call `bounds` with it.
- When a decision is not yours, call `ask`. It reaches the person who decides. Then end your run, or go on with work
  that does not depend on the answer: the reply comes as a comment on the issue.
- When only a person can do something, such as a secret or a grant, call `step`.
- Start your pull request's title with your issue's key, such as `ACME-12 Add search`. A `go` on the issue then counts
  for it.
- End with `note`: what you did, what you checked and what is still unchecked.

The merge check on each pull request checks your change against your team's rules. These tools only remind you of them.
"""
