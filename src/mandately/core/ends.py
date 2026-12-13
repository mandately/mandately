# SPDX-License-Identifier: BUSL-1.1
"""A rule row's end (STK-4127): a row of selection.yml's tables may carry `until:`, the day it ends (`2026-12-01`) or
the issue whose close ends it (`STK-3281 closed`). From then on core.selection `decide` passes it by, as if the file
had it no more, and `mand health` names it (`ended_rules`) until a person takes it out of the file.

Why: selection.yml's `auto_release.exclude` was set "until STK-3281 closes" in a comment; STK-3281 closed and the rule
stayed, and held STK-4098 in backlog for a person's release until a person lifted it by hand (STK-4118). An end
written as data is read; one in a comment is not. The control plane had no such end: its one dated rule was a key of
its own (policy/consent.yml `pre_approved_heading_until`, read at cp/policyfiles.py:167), so this is new design.

A day ends a row at its start, in UTC. An issue's close is read on the ledger (its `board:` row closed): during the
watch's pass (`reading`, core.watch `run_once`) and by `mand health`; a decision read elsewhere (a page, a replay)
reads only a day's end, and an issue's close not at all, so the row holds there until the file loses it.
"""
from __future__ import annotations

import contextlib
import contextvars
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator

from mandately.core.ledger import Ledger

FILE = "selection.yml"           # the file whose rows take an end
UNTIL = re.compile(r"^\s*(?:(?P<issue>[A-Za-z][A-Za-z0-9]*-\d+) closed|(?P<day>\d{4}-\d{2}-\d{2}))\s*$")
PATTERN = r"^\s*(?:[A-Za-z][A-Za-z0-9]*-[0-9]+ closed|[0-9]{4}-[0-9]{2}-[0-9]{2})\s*$"   # the schema's (no groups)
_AT: contextvars.ContextVar[tuple[Ledger, datetime] | None] = contextvars.ContextVar("mandately_ends", default=None)


@dataclass(frozen=True)
class Ended:
    table: str              # the table, as selection.yml names it (`auto_candidate`), `params.<path>` for a param's
    index: int              # its place in the table, from 0
    why: str
    until: str              # as written: `STK-3281 closed`, `2026-12-01`
    at: datetime            # when it ended: the issue's close, or the day's start in UTC


@contextlib.contextmanager
def reading(ledger: Ledger, now: datetime) -> Iterator[None]:
    """Within it, `came` reads an issue's close on `ledger` and a day against `now`: the watch's pass."""
    token = _AT.set((ledger, now))
    try:
        yield
    finally:
        _AT.reset(token)


def came(until: object, ledger: Ledger | None = None, now: datetime | None = None) -> datetime | None:
    """When the end `until` came: the issue's close, or the day's start; None while it has not, for an issue's close
    with no ledger to read (given, else the pass's, `reading`), for a value that is no end (the schema refuses one),
    and for a day the calendar has not, such as 2026-02-30 (selection `problems` refuses it)."""
    m = UNTIL.match(str(until or ""))
    if m is None:
        return None
    if ledger is None:
        ledger, now = _AT.get() or (None, now)
    now = now or datetime.now(timezone.utc)
    if m["day"]:
        try:
            day = datetime.fromisoformat(m["day"]).replace(tzinfo=timezone.utc)
        except ValueError:
            return None
        return day if day <= now else None
    row = ledger.get(f"board:{m['issue'].upper()}") if ledger is not None else None
    return row.closed if row is not None and row.closed is not None and row.closed <= now else None


def ended(selection: dict | None, ledger: Ledger, now: datetime) -> list[Ended]:
    """Every row of selection.yml's tables whose end came by `now`, in the file's order; [] without the file."""
    out = []
    for table, rows in _tables(selection or {}):
        for i, row in enumerate(rows):
            at = came(row.get("until"), ledger, now) if row.get("until") else None
            if at is not None:
                out.append(Ended(table, i, str(row.get("why") or ""), str(row["until"]), at))
    return out


def _tables(selection: dict) -> Iterator[tuple[str, list]]:
    for name, rows in selection.items():
        if isinstance(rows, list) and rows and all(isinstance(r, dict) and "then" in r for r in rows):
            yield name, rows
    rows = ((selection.get("params") or {}).get("waits_on_no_agent") or {}).get("rows")
    if rows:
        yield "params.waits_on_no_agent.rows", rows
