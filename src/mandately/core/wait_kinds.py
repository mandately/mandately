# SPDX-License-Identifier: BUSL-1.1
"""What kind of thing a waiting request's work waits on now: a person, a date, code to go live, an outside party, its
quiet time, or nothing (STK-5028, from cli/starting.py, which draws Starts now's waits by it).
"""
from __future__ import annotations

from datetime import datetime

from mandately.core import checks, engine, selection, waits
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import PolicySet

# What a waiting request's work waits on now (STK-4545), past `agent` (an `after` on other work, a slot) and `rule` (a
# row of selection.yml): a person; a date; code to go live (its change on the box check or CI, or merged work in a
# state no agent acts in, such as one waiting for its ship); an outside party (a park); its quiet time; or nothing,
# which a finding names (core.health `freed_waits`, `stale_waits`, `finished_open`). Read as core.selection
# `lineage_wait` reads the wait now, in its order (`kind_of`), never from the words a row kept when it gave its slot up:
# on 2026-12-01 "Waits on a person" listed seven requests so, none waiting on a person (STK-4538, case 13). Ported from
# the control plane's reader of what waits on a person, which filed work by who moves it: only a person (`you`), the
# calendar, someone else (`parked`, a park among them) or nobody (`crack`) (cp/steps/needs_you.py:4-10, :66, :281-282,
# :403-412 at ec376dc5); code to go live and the quiet time are new here, where it said only `moving`.
KINDS = ("person", "outside", "date", "live", "quiet")      # and `none`; first wins where every sub-issue waits
HOLDS = {"date": "date", "parked": "outside", "person": "person"}   # lifecycle.yml `waits.holds` verdicts
CHANGES = {"look": "person", "go": "person", "land_after": "date"}  # a change's merge check reason; else live


def wait_kind(key: str, now: datetime, policy: PolicySet, ledger: Ledger) -> tuple[str, str]:
    """(kind, words) of what request `key`'s work waits on now: the words core.selection `lineage_wait` says, and their
    kind (`kind_of`); ("none", "") when nothing holds it."""
    why = selection.lineage_wait(key, now, policy, ledger)
    return ("none", "") if why is None else (kind_of(key, now, policy, ledger), why)


def held_kind(verdict: str, row: Row, policy: PolicySet, ledger: Ledger, today: str) -> str:
    """The kind of a `waits.holds` verdict on `row`: a person's wait whose words hold a day to come, ISO or in prose,
    that no open work holds waits on the day (core.waits `dated`, core.health `dated_waits`, whose heal opens the wait
    with it). One that open work holds, such as an open ask, waits on the person (STK-5145)."""
    if verdict == "person" and waits.dated(row, policy, ledger, today):
        return "date"
    return HOLDS.get(verdict, "person")


def kind_of(key: str, now: datetime, policy: PolicySet, ledger: Ledger, depth: int = 0) -> str:
    """The kind of what issue `key`'s work waits on, read in core.selection `lineage_wait`'s order: its own row's wait
    (`row_wait`, each branch known by the words it gives), its changes' with nothing open under it, a hold or a wait
    above it, then its sub-issues', each read so, the first of KINDS among them; `quiet` after its last one closed."""
    rid, today = f"board:{key}", checks.instant(now)     # as `row_wait` reads it (STK-5555)
    row = ledger.get(rid)
    if row is None:
        return "agent"
    kids = [r.id.removeprefix("board:") for k in ("request", *(selection._no_agent(policy).get("kinds") or ()))
            for r in ledger.rows(kind=k, open_only=True)
            if (str(r.data.get("parent") or "").upper() == key.upper() if k == "request"
                else any(x.upper() == rid.upper() for x in r.refs))]
    mine = frozenset(kids)
    own = selection.row_wait(key, now, policy, ledger, mine)
    if own is not None:
        got = waits.read(policy.waits_holds, row, policy, ledger, today, ("date", "parked", "person"))
        if got is not None and own == got[1]:
            return held_kind(got[0], row, policy, ledger, today)
        if own == selection.no_agent(row, policy, state=not mine):
            return "person" if row.kind != "request" else "live"
        return "agent" if own == waits.held(row, policy, ledger, today, ("after",), mine) else "person"
    if not mine and (why := selection.change_wait(key, policy, ledger, today, at=now)) is not None:
        said = {r for r in CHANGES if f"on `{r}`" in why}       # the reasons change_wait names, each in backticks
        return next((CHANGES[r] for r in ("look", "go", "land_after") if r in said),
                    "person" if "kept for a person" in why else "live")
    lineage = engine.lineage(rid, row.data.get("parent"), ledger)[1:]
    if any(engine.held([up], ledger, policy) for up in lineage):
        return "person"
    for up in (row, *(ledger.get(u) for u in lineage)):
        got = waits.read(policy.waits_holds, up, policy, ledger, today, ("date", "parked", "person")) if up else None
        if got is not None:
            return held_kind(got[0], up, policy, ledger, today)
    found = [kind_of(k, now, policy, ledger, depth + 1) for k in kids] if kids and depth < 20 else []
    return next((k for k in KINDS if k in found), "quiet" if not kids else "agent")
