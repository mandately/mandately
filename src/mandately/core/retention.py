# SPDX-License-Identifier: BUSL-1.1
"""Retention: how long a closed row is kept, per row kind, set by the team in lifecycle.yml (`retention:`).

A row goes once it has been closed for longer than its kind's period. A kind with no period is kept forever, so
nothing is removed unless the team set one. An open row is never removed, however old.

Removing a row takes its transitions with it, and the hash chain still holds (evidence.chain): each one leaves its seq
and hash, and the removal is recorded as a transition of its own, the erasure record, with what went (the row id and
the seqs), under which rule and when. It never holds what the removed entries said.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicySet
from mandately.evidence import chain

ACTOR = "mandately"


@dataclass
class Removal:
    row_id: str
    kind: str
    closed: datetime
    days: int                   # the kind's period
    seqs: list[int]             # the transitions removed with it; empty until applied


def due(policy: PolicySet, ledger: Ledger, now: datetime | None = None) -> list[Removal]:
    """The rows past their kind's period at `now`, oldest closed first. Removes nothing."""
    now = now or datetime.now(timezone.utc)
    out = []
    for kind, days in policy.retention.items():
        for row in ledger.rows(kind=kind):
            if row.closed is not None and now - row.closed > timedelta(days=days):
                out.append(Removal(row.id, kind, row.closed, days, []))
    return sorted(out, key=lambda r: (r.closed, r.row_id))


def record_for(row: Row, days: int, policy: PolicySet, now: datetime) -> Transition:
    """The erasure record for `row`: the ledger fills in its event (the seqs) when it removes the row."""
    return Transition(row_id=row.id, at=now, from_state=row.state, to_state=chain.ERASED, actor=ACTOR,
                      actor_type="bot", verdict="record", rule=policy.rule(f"retention.{row.kind}"),
                      reason=f"Closed for more than {days} days, the retention period for {row.kind} rows, so it was "
                             "removed with its transitions.")


def apply(policy: PolicySet, ledger: Ledger, now: datetime | None = None) -> list[Removal]:
    """Remove every row `due` returns, each with its erasure record. Refuses a ledger whose chain does not hold:
    removing entries then could hide where it broke."""
    now = now or datetime.now(timezone.utc)
    from mandately.core import migrations
    problems = chain.verify(ledger.chain(), refill=migrations.fill)
    if problems:
        raise ValueError(problems[0])
    done = []
    for r in due(policy, ledger, now):
        row = ledger.get(r.row_id)
        if row is None:
            continue
        seqs = ledger.erase(row.id, record_for(row, r.days, policy, now))
        if seqs is not None:
            r.seqs = seqs
            done.append(r)
    return done
