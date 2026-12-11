# SPDX-License-Identifier: BUSL-1.1
"""What Flows > Loops decides (STK-5394, from cli/loops.py, which draws it): lifecycle.yml's must-have rows, as
selection.yml's are core.selection `LOCKED`: each `writes` row that keeps a person's lever or the watch week
(`WRITE_MUST`, `write_must`) and each reaction's holds on a person's word (`PERSON_HOLDS`, `locked_terms`), and what a
change to the file must keep of them (`keeps_lifecycle`, read from the file as the loader reads it, `block`); the
reaction row a record belongs to (`owner`); and whether a job runs the watch's pass (`runs_watch`).
"""
from __future__ import annotations

from pathlib import Path

from mandately.core import origins, reactions, selection
from mandately.core import schedule as core_schedule
from mandately.core.ledger import Ledger, Transition
from mandately.core.policy import DEFAULT_PACK, Reaction

LIFECYCLE = "lifecycle.yml"


def owner(t: Transition, rows: list[Reaction], ledger: Ledger) -> Reaction | None:
    """The row of `rows` (the reactions on one fact's rule) a record `t` belongs to: the one row, else the row its data
    names (core.reactions REACTION), else the first on its row's kind, else the first."""
    if len(rows) == 1:
        return rows[0]
    named = [r for r in rows if r.name == t.data.get(reactions.REACTION)]
    if len(named) == 1:
        return named[0]
    row = ledger.get(t.row_id)
    kind = [r for r in named or rows if row is not None and (not r.kinds or row.kind in r.kinds)]
    return (kind or named or rows)[0]


def runs_watch(run: str) -> bool:
    """Whether a job's command is the watch's pass (`mand watch --once`), whose record core.passes keeps."""
    words = [w for w in run.split()[1:] if not w.startswith("-")]
    return core_schedule.is_mand(run) and words[:1] == ["watch"]


# A reaction's holds that wait for a person's word: a row that names one keeps it (`KEEPS`).
PERSON_HOLDS = ("paused", "on_hold", "unreleased")


HOLD_KEPT = "A loop waits while a person's hold, pause or missing release stands."


# A `writes` row that keeps a person's lever or the watch week (its fact, `not` or not, with `skip`), with why: it stays
# as it is, and no row goes above it, as selection.yml's must-have rows (core.selection `LOCKED`).
WRITE_MUST = {("declared", True): "A write the board cannot make, or connections.yml keeps off, is never made.",
              ("watching", False): "The watch week writes nothing.",
              ("adopting", False): "Writes wait for the owner's adopt.",
              ("stopped", False): "A hold or a stop starts no work.",
              ("paused", False): "A pause starts no run again."}


def write_must(row: dict) -> str | None:
    """Why a `writes` row is a must-have (`WRITE_MUST`), else None."""
    if not isinstance(row, dict) or str(row.get("then", "")).strip() != "skip":
        return None
    for term in row.get("when") or ():
        fact, negated = selection.term(str(term))[0], str(term).strip().startswith("not ")
        if (fact, negated) in WRITE_MUST:
            return WRITE_MUST[(fact, negated)]
    return None


def locked_terms(row) -> list[str]:
    """The terms of a reaction's `when` that wait for a person's word (`PERSON_HOLDS`)."""
    when = row.get("when") if isinstance(row, dict) else None
    return [str(t) for t in when or () if str(t).strip() in {f"not {h}" for h in PERSON_HOLDS}]


def block(folder: Path, key: str):
    """lifecycle.yml's `key` as the loader reads it from `folder`: the team's block, else the default pack's."""
    team = origins.yaml_of(origins.text_of(folder, LIFECYCLE))
    if team is not None and key in team:
        return team[key]
    return (origins.yaml_of(origins.text_of(DEFAULT_PACK, LIFECYCLE)) or {}).get(key)


def keeps_lifecycle(before: Path, after: Path) -> str | None:
    """What a change to lifecycle.yml must keep: each `writes` must-have row as it is, in its order, with no row above
    it, and each reaction's holds on a person's word (`PERSON_HOLDS`) while the row stays."""
    old = [r for r in block(before, "writes") or [] if isinstance(r, dict)]
    new = [r for r in block(after, "writes") or [] if isinstance(r, dict)]
    key = lambda r: (tuple(str(t) for t in r.get("when") or ()), str(r.get("then")), str(r.get("why")))  # noqa: E731
    held = [(i, key(r)) for i, r in enumerate(old) if write_must(r)]
    now = [(i, key(r)) for i, r in enumerate(new) if write_must(r)]
    if [k for _, k in held] != [k for _, k in now]:
        gone = next((k for _, k in held if k not in [k for _, k in now]), held[0][1] if held else None)
        return f"lifecycle.yml: writes keeps its must-have rows as they are (one is `{gone[2] if gone else ''}`)"
    for (i, k), (j, _) in zip(held, now):
        if j > i:
            return f"lifecycle.yml: writes: a row may not go above the must-have row `{k[2]}`"
    was, rows = block(before, "reactions") or {}, block(after, "reactions") or {}
    for name, row in was.items():
        mine = rows.get(name) if isinstance(rows, dict) else None
        gone = [t for t in locked_terms(row) if isinstance(mine, dict) and t not in (mine.get("when") or [])]
        if gone:
            return f"lifecycle.yml: reactions.{name} keeps `{gone[0]}`. {HOLD_KEPT}"
    return None
