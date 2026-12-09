# SPDX-License-Identifier: BUSL-1.1
"""The team's skills (STK-2732): each one a folder of the repository, `skills/<name>/SKILL.md`, in the open Agent
Skills format that Claude Code and Codex read, changed by pull request like every rule, and pushed to the
board's workspace skills by `mand skills push`.

    skills/testing/SKILL.md
    ---
    name: testing                 # the folder's name: lower case letters, digits and single hyphens (required)
    description: How we test a change before it merges, and when to use this skill.   # (required)
    ---
    The skill, in markdown. Other files in the folder go with it, as its supporting files.

A team's skills are read from `.claude/skills/` too, where Claude Code loads a repository's skills (STK-3180: one team's
13 are there), each a folder with its SKILL.md, the same format; a file loose in either folder is no skill, and one name
in both is a mistake. A skill's text changes by pull request in the folder it is in; a new one goes in `skills/`.

The board gets the whole SKILL.md as the skill's content, and each other text file in the folder as a supporting file;
a file whose name starts with a dot is left out. One source decides who holds a skill: the agent definitions
(core.agents) that name it under `skills`. An agent whose definition does not name it, or that has no definition,
does not hold it, and a skill taken out of the repository is taken off every agent. A change to a skill, in `skills/` or
`.claude/skills/`, needs the owner's go (the default pack's go paths): a skill is an instruction to every agent that
holds it.

On the ledger each skill is a row of kind `skill` (`skill:<name>`): one `skills.push` transition each time its version
or the agents holding it change, and each of these in `data.pushes`. `versions_at` is what an agent held at a time;
the engine stamps it on each run of that agent (`skill_versions`), so the ledger says which version of each skill a run
had.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime

import yaml

from mandately.core import schema
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicyError
from mandately.core.yamlio import yaml_load

DIR = "skills"                      # at the repository's root: where a new skill goes
DIRS = (DIR, ".claude/skills")      # where the team's skills are read: skills/, and .claude/skills/ (STK-3180)
MAIN = "SKILL.md"
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX = 64                       # the Agent Skills format's limits
DESCRIPTION_MAX = 1024
FILE_MAX = 1024 * 1024              # what Multica keeps of a skill: 1 MiB a file, 256 files
FILES_MAX = 256
FRONT = re.compile(r"\A---\s*\n(?P<head>.*?)\n---\s*(?:\n|\Z)", re.S)


@dataclass(frozen=True)
class Skill:
    path: str                       # its folder in the repository, for messages: skills/<name>
    name: str
    description: str
    content: str                    # the whole SKILL.md, as the board gets it
    files: dict[str, str] = field(default_factory=dict)   # {path in the folder: text}, SKILL.md left out

    @property
    def version(self) -> str:
        """12 hex characters that change whenever anything the board gets changes."""
        doc = [self.name, self.description, self.content, sorted(self.files.items())]
        return hashlib.sha256(json.dumps(doc).encode()).hexdigest()[:12]


def parse(path: str, files: dict[str, bytes]) -> Skill:
    """The skill in folder `path` (skills/<name>) from its files ({path in the folder: bytes}). Raises PolicyError naming
    the file and what is wrong."""
    folder = path.rstrip("/").rsplit("/", 1)[-1]
    main = f"{path}/{MAIN}"
    if MAIN not in files:
        raise PolicyError(f"{path}: a skill's folder holds its {MAIN}")
    texts = {}
    for name, data in files.items():
        if name.rsplit("/", 1)[-1].startswith("."):
            continue
        if len(data) > FILE_MAX:
            raise PolicyError(f"{path}/{name}: is over 1 MiB, the most the board keeps of one file")
        try:
            texts[name] = data.decode("utf-8")
        except UnicodeDecodeError as e:
            raise PolicyError(f"{path}/{name}: only text files go with a skill, and this one is not UTF-8 text") from e
    if len(texts) > FILES_MAX:
        raise PolicyError(f"{path}: holds {len(texts)} files, and the board keeps at most {FILES_MAX}")
    content = texts.pop(MAIN).replace("\r\n", "\n")
    m = FRONT.match(content)
    if not m:
        raise PolicyError(f"{main}: starts with a block between two `---` lines that names the skill")
    try:
        head = yaml_load(m["head"]) or {}
    except yaml.YAMLError as e:
        head = _plain(m["head"])
        if head is None:
            raise PolicyError(f"{main}: the block between the `---` lines is not valid YAML ({e})") from e
    if not isinstance(head, dict):
        raise PolicyError(f"{main}: the block between the `---` lines is a mapping, with `name` and `description`")
    head = schema.tracked("skill.md", head)   # each key it reads noted, as core.schema `read` notes them
    name = head.get("name")
    if not isinstance(name, str) or name != folder:
        raise PolicyError(f"{main}: `name` is the folder's name, {folder}")
    if len(name) > NAME_MAX or not NAME.match(name):
        raise PolicyError(f"{main}: `name` is lower case letters, digits and single hyphens, at most {NAME_MAX} "
                          "characters, like code-review")
    description = head.get("description")
    if not isinstance(description, str) or not description.strip():
        raise PolicyError(f"{main}: `description` says what the skill does and when to use it")
    if len(description) > DESCRIPTION_MAX:
        raise PolicyError(f"{main}: `description` is at most {DESCRIPTION_MAX} characters")
    if not content[m.end():].strip():
        raise PolicyError(f"{main}: the skill's text follows the second `---` line")
    return Skill(path=path, name=name, description=description.strip(), content=content, files=texts)


def folder_of(path: str) -> tuple[str, str] | None:
    """(the skill's folder, the path in it) for `path`, a repository path in a skill's folder under one of DIRS, like
    (".claude/skills/testing", "SKILL.md"); None for a path outside one, or loose in one of DIRS."""
    for d in DIRS:
        if path.startswith(f"{d}/"):
            parts = path[len(d) + 1:].split("/", 1)
            return (f"{d}/{parts[0]}", parts[1]) if len(parts) == 2 else None
    return None


PLAIN = re.compile(r"^(?P<key>[A-Za-z_][\w-]*):(?:\s+(?P<value>.*))?$")


def _plain(head: str) -> dict[str, str] | None:
    """The block between the `---` lines read as Claude Code reads it, one `key: value` per line, the value as it is
    written: a description with a colon in it, which YAML refuses, reads (STK-3180: 4 of one team's 13 skills). None
    when a line is no `key: value`."""
    out = {}
    for line in head.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        m = PLAIN.match(line.rstrip())
        if not m:
            return None
        out[m["key"]] = (m["value"] or "").strip()
    return out


def load(files: dict[str, bytes]) -> list[Skill]:
    """Every skill in `files` ({repository path: bytes} under one of DIRS), by name. A file directly in skills/ or
    .claude/skills/, outside a skill's folder, is left out. Raises PolicyError for a skill at fault, or a name in both."""
    folders: dict[str, dict[str, bytes]] = {}
    for p, data in files.items():
        at = folder_of(p)
        if at:
            folders.setdefault(at[0], {})[at[1]] = data
    out: dict[str, Skill] = {}
    for folder in sorted(folders):
        s = parse(folder, folders[folder])
        if s.name in out:
            raise PolicyError(f"{folder}: {out[s.name].path} is a skill of the same name. Keep one of them")
        out[s.name] = s
    return [out[n] for n in sorted(out)]


# --- who holds which -------------------------------------------------------------------------------------------------
def held(named: tuple[str, ...] | None, team: set[str]) -> set[str]:
    """The team's skills an agent holds: those its definition names under `skills` (`named`; None for a definition
    without the key, or no definition at all), and no other."""
    return {s for s in named or () if s in team}


def assign(live: list[str], named: tuple[str, ...] | None, team: set[str], ours: set[str]) -> list[str] | None:
    """The agent's skills (`live`, as the board has them) once it holds the team's skills `held` says: the skills
    that are not the team's (`ours`: those in skills/ and those pushed from it before) stay as they are. None when the
    board has it so already."""
    keep = [s for s in live if s not in ours]
    want = sorted(held(named, team))
    if sorted(s for s in live if s in ours) == want:
        return None
    return keep + want


# --- on the ledger ---------------------------------------------------------------------------------------------------
def row_id(name: str) -> str:
    return f"skill:{name}"


def pushed(name: str, version: str | None, holders: list[str], commit: str | None, at: datetime, by: Actor,
           ledger: Ledger, path: str | None = None) -> Row | None:
    """Record that `by` pushed version `version` of skill `name` (None: taken out of skills/) at `at`, from commit
    `commit` of main, held from then on by the agents `holders` (actor ids). Records nothing, and returns None, when
    the last push recorded the same version and holders."""
    rid, holders = row_id(name), sorted(set(holders))
    row = ledger.get(rid)
    last = (row.data.get("pushes") or [{}])[-1] if row else {}
    if row and last.get("version") == version and last.get("agents") == holders:
        return None
    if row is None:
        if version is None:
            return None
        row = Row(id=rid, kind="skill", state="pushed", opened=at, updated=at, data={"pushes": []})
    entry = {"version": version, "commit": commit, "at": at.isoformat(), "agents": holders}
    before = row.state if row.data.get("pushes") else None
    row.state = "pushed" if version else "removed"
    row.data.update({"name": name, "path": path or row.data.get("path"), "version": version, "commit": commit,
                     "agents": holders, "pushes": [*row.data.get("pushes", []), entry]})
    row.updated = max(row.updated, at)
    ledger.put(row)
    who = f"{len(holders)} agent{'s' if len(holders) != 1 else ''}"
    reason = (f"Pushed {name}, version {version}" + (f", from {commit[:12]}" if commit else "") + f", held by {who}."
              if version else f"Took {name} off every agent: it is no longer in {DIR}/ or {DIRS[1]}/ on main.")
    ledger.record(Transition(rid, at, row.state, by.id, by.type, from_state=before,
                             event=f"skills.push:{name}:{version}:{at.isoformat()}", verdict="record",
                             rule="skills.push", reason=reason))
    return row


def versions_at(agent: str | None, at: datetime, ledger: Ledger) -> dict[str, str]:
    """{skill: version} of the team's skills the agent `agent` (an actor id) held at `at`, by the last push of each
    before then; {} when it held none."""
    out: dict[str, str] = {}
    if not agent:
        return out
    for row in ledger.rows(kind="skill"):
        before = [p for p in row.data.get("pushes", []) if datetime.fromisoformat(p["at"]) <= at]
        if before and before[-1].get("version") and agent in before[-1].get("agents", []):
            out[row.data.get("name") or row.id.split(":", 1)[1]] = before[-1]["version"]
    return dict(sorted(out.items()))
