# SPDX-License-Identifier: BUSL-1.1
"""The baseline: a team's history before Mandately, measured the way the trial's weeks are measured.

`capture` reads [since, until) from the board and git connections onto the ledger, oldest first, through the same
`engine.apply` the watch uses: each event lands once, with what the team's rules would have said about it. It then
returns `core.metrics.measure` over that window, the reference every weekly and final report sets its numbers
against. Nothing is counted here: the definitions are core/metrics.py's, so a before-and-after compares like with like.

After a capture the watch carries on from `until`: a source the watch has not read yet gets its cursor there. A
capture can run again (a longer window, a re-read): what the ledger already holds is not recorded twice.

The result is JSON-ready: every key of `core.metrics.measure` (the numbers in MEASURES, with the counts behind them),
plus `window` (from, to, weeks), `counts` (events read per source, transitions recorded), `sources` (the connections
read, and any board issue whose history the board cut short) and `unknown` (why a number is missing, for each one
that is).
"""
from __future__ import annotations

from datetime import datetime, timezone

from mandately.core import engine, metrics
from mandately.core.events import Event
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet

MEASURES = metrics.MEASURES          # (key, label) in print order: the CLI iterates over these
DEFINITIONS = "baseline/1"

# Why a number is missing (core.metrics `why_missing` reads them): no source can give it yet, nothing happened in the
# window, or no person acted in a window with something to count it over.
NO_SOURCE, NOTHING_IN_WINDOW, NO_ACT = metrics.NO_SOURCE, metrics.NOTHING_IN_WINDOW, metrics.NO_ACT


def _order(e: Event) -> tuple:
    """The watch's order (core/watch.py): by time, the board first at a tie, so a merge is judged after the status
    change and the review that came before it."""
    return (e.at, 0 if e.source == "board" else 1)


def capture(policy: PolicySet, ledger: Ledger, board=None, forge=None, since: datetime | None = None,
            until: datetime | None = None) -> dict:
    """Record the history in [since, until) on the ledger and measure it. Either connection may be None."""
    sources = [(n, s) for n, s in (("board", board), ("git", forge)) if s is not None]
    if not sources:
        raise ValueError("a baseline needs a board, a git provider, or both")
    until = until or datetime.now(timezone.utc)
    if since is None or since >= until:
        raise ValueError("a baseline needs a period: `since` before `until`")
    events: list[Event] = []
    counts: dict = {}
    for name, src in sources:
        got = list(src.events(since, until))
        counts[f"read_{name}"] = len(got)
        events.extend(got)
    events.sort(key=_order)
    counts["recorded"] = sum(1 for e in events if engine.apply(e, policy, ledger) is not None)
    for name, _ in sources:
        if ledger.cursor(f"watch:{name}") is None:
            ledger.set_cursor(f"watch:{name}", until)
    result = measure(policy, ledger, since, until)
    result["counts"] = counts
    result["sources"] = {name: getattr(src, "name", name) for name, src in sources}
    truncated = list(board.truncated if board is not None else ())
    if truncated:
        result["sources"]["board_truncated"] = truncated
    return result


def measure(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime) -> dict:
    """The numbers for any window, from the ledger alone: core.metrics.measure, with the window and the reason for
    each missing number."""
    m = metrics.measure(policy, ledger, since, until)
    m["window"] = {"from": since.isoformat(), "to": until.isoformat(), "weeks": m.get("weeks")}
    m["unknown"] = {k: NO_ACT[k] if k in NO_ACT and m.get(metrics.COUNTED_BY[k]) else NO_SOURCE.get(k, NOTHING_IN_WINDOW)
                    for k, _ in MEASURES if m.get(k) is None}
    m["definitions"] = DEFINITIONS
    return m
