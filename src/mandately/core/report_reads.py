# SPDX-License-Identifier: BUSL-1.1
"""What Reports decides (STK-5394, from cli/reports.py, which draws it): each filter's values among the requests a week
touched, read as core.metrics `sliced` reads a request's fact (`options`); the schedule's baseline job, whose Run now
measures again (`baseline_job`); the order Time in state lists its states in (`state_order`); the baseline as `mand
baseline` keeps it, which Overview and Flows > Pull requests read too (`baseline`); the burn-up across projects over a
slice (`burnup`); and the rows behind a number with their columns (`rows`, STK-5767).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from mandately.core import metrics
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet


def baseline_job(folder: Path | None) -> str | None:
    """The schedule's baseline job, as the page's copy of schedule.yml names it: the runnable job with `unless:
    recorded`, whose Run now measures again; None where the schedule has none or does not read."""
    if folder is None:
        return None
    from mandately.core import schedule
    try:
        jobs = schedule.load(folder)
    except Exception:  # noqa: BLE001 - a schedule that does not read has no baseline job here; Loops names its mistake
        return None
    return next((j.name for j in jobs if j.runnable and j.unless == "recorded"), None)


def options(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime) -> dict[str, list[str]]:
    """Each fact's values among the requests with a transition in [since, until), sorted, read as core.metrics `sliced`
    reads a request's fact (its own, else the nearest issue's above it; kind through core.outcomes `kind_of`, playbook
    through core.zoom `playbook_of`, agent from the counted runs on the issue). A request with no value is in the
    "None" slice, which the page offers on every filter: it is no option here. tests/test_reads.py holds each option to
    `sliced` itself, so the two never read a fact apart."""
    from mandately.core import outcomes, zoom
    from mandately.core.playbooks import NOT_TYPED
    requests = {r.id: r for r in ledger.rows(kind="request")}
    touched = [requests[rid] for rid, ts in metrics._by_row(ledger).items()
               if rid in requests and any(since <= t.at < until for t in ts)]
    ran: dict[str, set[str]] = {}
    for r in metrics.counted_runs(ledger):
        if r.data.get("agent"):
            ran.setdefault(metrics.run_issue(r), set()).add(str(r.data["agent"]))

    def first(row, field) -> str | None:
        return next((str(field(r)) for r in metrics.above(row, requests) if field(r)), None)

    out: dict[str, set[str]] = {f: set() for f in metrics.FACTS}
    for row in touched:
        kind = outcomes.kind_of(row, ledger)
        book = zoom.playbook_of(row, policy, ledger)
        out["project"].add(first(row, lambda r: r.data.get("project")))
        out["class"].add(first(row, lambda r: r.impact))
        out["kind"].add(None if kind == NOT_TYPED else kind)
        out["playbook"].add(book.name if book else None)
        out["agent"] |= ran.get(row.id.removeprefix("board:").upper(), set())
    return {f: sorted(v for v in vs if v is not None) for f, vs in out.items()}


def state_order(policy: PolicySet, measured: dict, *more: dict | None) -> tuple[list[str], list[str]]:
    """The states Time in state lists: those `measured` holds, in lifecycle.yml's order, then any the rules no longer
    name; and every state any of `measured` and `more` (last week's, the baseline's) holds, the same way, the others
    sorted."""
    order = [s for s in policy.states if s in measured] + [s for s in measured if s not in policy.states]
    seen = {*measured, *(k for m in more for k in (m or {}))}
    return order, [s for s in policy.states if s in seen] + sorted(seen - set(policy.states))


def baseline(state: Path | None) -> dict | None:
    """The baseline as `mand baseline` keeps it in the watch's state folder (`baseline.json`), None before one is
    recorded (STK-5394, from cli/overview.py)."""
    p = state / "baseline.json" if state else None
    return json.loads(p.read_text()) if p is not None and p.is_file() else None


BURNUP = "burnup"               # the burn-up across projects' rows, a number of Reports beside core.metrics' own
BURNUP_COLUMNS = ("project", "week", "since", "done", "scope")
LAST_MOMENT = timedelta(microseconds=1)     # a period's end is exclusive: its last moment is this much before it


def burnup(policy: PolicySet, ledger: Ledger, until: datetime, by: metrics.Slice | None, register=None) -> dict:
    """The burn-up across projects at the period's end `until` (core.projects `burnup_across`): over a project slice
    that project's alone (None: no project, so none), and whole over any other slice, said by `sliced` False. It reads
    at the period's last moment, a moment before `until`: a whole week's end is the next Monday, whose week
    `burnup_across` would draw last. `until` is never after now (cli/common `_week`, cli/reports `span_of`)."""
    from mandately.core import projects
    if by is not None and by.fact == "project" and by.value is None:
        return {"weeks": [], "projects": [], "rule": projects.BURNUP_RULE, "sliced": True}
    one = by.value if by is not None and by.fact == "project" else None
    return {**projects.burnup_across(policy, ledger, until - LAST_MOMENT, register, one),
            "sliced": by is None or one is not None}


def rows(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, key: str, by: metrics.Slice | None,
         register=None) -> tuple[tuple[str, ...], list[dict]]:
    """(its columns, its rows) for the number `key` of Reports in [since, until) over the slice `by`: core.metrics
    `rows` for its numbers, and for the burn-up across projects (BURNUP) each project's week (`burnup`), as its sum
    counts them. KeyError for a key no number has."""
    if key == BURNUP:
        b = burnup(policy, ledger, until, by, register)
        return BURNUP_COLUMNS, [{"project": e["name"], **{c: w[c] for c in BURNUP_COLUMNS[1:]}}
                                for e in b["projects"] for w in e["weeks"]]
    return metrics.COLUMNS[metrics.group_of(key)], metrics.rows(policy, ledger, since, until, key, by)
