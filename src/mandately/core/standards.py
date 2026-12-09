# SPDX-License-Identifier: BUSL-1.1
"""The standards mapping (STK-2972, its loader STK-4216): for each obligation of the EU AI Act, ISO/IEC 42001 Annex A,
NIST AI RMF and SOC 2, the rules file and keys that support it, or its gap. The team's `.mandately/standards.yml`,
optional:

    format: 2
    over: default                   # a pack's mapping this file changes: its rows stand, each row here in place of
    rows:                           # the row with the same standard and id
      soc2:
        - id: CC1.3
          title: Structures, reporting lines, authorities and responsibilities
          source: draft             # where the row comes from
          to_check: true            # checked against the standard's own text before anything is published
          rules: {people.yml: [owner, roles]}      # a rules file and its keys, dotted, or `gap`
          note: One accountable owner, and each right given by name.

Held to its schema (admin/schemas/standards.yml.json), so a mistake names the file and the path; what spans files is
`load`'s: `over` names a pack that has a mapping, a row of a file written over a pack replaces one of that pack's, and
no row is listed twice. Without a file of its own a team reads the default pack's. Every pack's mapping is private
until the lawyer's read (STK-2624, STK-3020: `.publish-exclude`), so a published install has none, and `load` gives
None: Record says so (cli/record.py `standards`). scripts/standards.py reads the packs through `pack` and checks each
row's keys against the pack's own files, which a team's rules need not hold.

New since the control plane, which had no standards mapping: Record drew the file's text (STK-4073), and
scripts/standards.py read it as YAML of its own.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mandately.core import policy, schema
from mandately.core.policy import PolicyError

FILE = "standards.yml"
GAP = "gap"
PACKS = policy.DEFAULT_PACK.parent
TEAM = "team"                   # a row's `pack` where the team's own file holds it


@dataclass(frozen=True)
class Obligation:
    """One obligation of one standard, as its file holds it, and where it is read from (`pack`: TEAM, or a pack's
    name)."""
    standard: str
    id: str
    title: str
    source: str
    rules: tuple[tuple[str, tuple[str, ...]], ...]   # each rules file with its keys; empty: a gap
    note: str
    to_check: bool
    pack: str

    @property
    def gap(self) -> bool:
        return not self.rules

    def written(self) -> dict:
        """The row as its file writes it."""
        out = {"id": self.id, "title": self.title, "source": self.source,
               "rules": {f: list(keys) for f, keys in self.rules} if self.rules else GAP, "note": self.note}
        return {**out, "to_check": True} if self.to_check else out


@dataclass(frozen=True)
class Standards:
    """A mapping made whole: every row in its file's order, a file written over a pack holding that pack's rows with
    its own in their place. `path` is the file it is read from, as a message names it."""
    rows: tuple[Obligation, ...]
    over: str | None
    path: str


def names() -> dict[str, str]:
    """Each standard a file may map, by its key, with its name: the schema's titles, in its order."""
    node = (((schema.schema(FILE) or {}).get("properties") or {}).get("rows") or {}).get("properties") or {}
    return {k: str(v.get("title") or k) for k, v in node.items()}


def where(name: str) -> str:
    """A pack's mapping as a message names it: `packs/default/standards.yml`."""
    return f"packs/{name}/{FILE}"


def load(directory: str | Path) -> Standards | None:
    """The team's mapping, `directory/standards.yml`, made whole over the pack it names; without one, the default
    pack's; None where neither is there (a published install). Raises PolicyError naming the file and the path."""
    p = Path(directory) / FILE
    if p.is_file():
        return _made(document(p.read_text(), FILE), TEAM, FILE, ())
    return pack("default")


def pack(name: str) -> Standards | None:
    """A pack's mapping made whole over the pack it names, or None where the pack has none."""
    return _pack(name, ())


def _pack(name: str, seen: tuple[str, ...]) -> Standards | None:
    p = PACKS / name / FILE
    if not name.isidentifier() or not p.is_file():
        return None
    return _made(document(p.read_text(), where(name)), name, where(name), (*seen, name))


def document(text: str, path: str = FILE) -> dict:
    """A mapping's text as `load` reads it, held to its schema; a mistake names the file as `path`."""
    try:
        return policy.document(FILE, text)
    except PolicyError as e:
        said = str(e)
        raise PolicyError(path + said[len(FILE):] if said.startswith(FILE) else said) from None


def _made(doc: dict, label: str, path: str, seen: tuple[str, ...]) -> Standards:
    own: list[Obligation] = []
    for std, rows in (doc.get("rows") or {}).items():
        for row in rows or ():
            rules = row["rules"]
            own.append(Obligation(std, row["id"], row["title"], row["source"],
                                  () if rules == GAP else tuple((f, tuple(keys)) for f, keys in rules.items()),
                                  row["note"], bool(row.get("to_check")), label))
    ids = [(o.standard, o.id) for o in own]
    twice = next((i for i in ids if ids.count(i) > 1), None)
    if twice is not None:
        raise PolicyError(f"{path}: {twice[0]} {twice[1]} is listed twice. Keep one row for each obligation")
    over = doc.get("over")
    if not over:
        return Standards(tuple(own), None, path)
    if over in seen:
        raise PolicyError(f"{path}: `over` names {over}, which is read over this file. Name another pack, or leave "
                          "`over` out")
    base = _pack(over, seen)
    if base is None:
        raise PolicyError(f"{path}: `over` names {over}, a pack with no {FILE} in this install. Name a pack that has "
                          "one, or leave `over` out and list every row")
    mine = {(o.standard, o.id): o for o in own}
    stray = next((k for k in mine if k not in {(o.standard, o.id) for o in base.rows}), None)
    if stray is not None:
        raise PolicyError(f"{path}: {stray[0]} {stray[1]} is not a row of the {over} pack's mapping. A file written "
                          "over a pack holds only rows that take the place of its rows")
    return Standards(tuple(mine.get((o.standard, o.id), o) for o in base.rows), over, path)
