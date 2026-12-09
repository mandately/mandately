# SPDX-License-Identifier: BUSL-1.1
"""What Flows > Issues decides about each playbook's phases (STK-5028, from cli/flows.py, which draws them): the
playbook each item runs (`books`: its request's, else its own, else the pack's default), the phase an issue was in when
a decision was made (`_phase_at`), and what the rules would have decided at each phase while the control issue's
`watch` stands (`judged`).
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

from mandately.core import checks, engine, phases
from mandately.core.ledger import Ledger, Row
from mandately.core.playbooks import NOT_TYPED, named
from mandately.core.policy import PolicySet
from mandately.core.roles import Role

JUDGED = ("proceed", "ask")     # a decision the rules would have made alone, or asked a person for


def _book(row: Row | None) -> str | None:
    """The playbook a row runs, by its name now (UI15), or None for a row with none."""
    name = named(row.data.get("playbook")) if row is not None and row.data.get("playbook") else None
    return name if name and name != NOT_TYPED else None


def _phase_at(w: phases.Where, at: datetime) -> str | None:
    """The phase an issue was in at `at`, as `where` ends them: the first that ended at it or after (the decision that
    ended a phase is that phase's), else the one it is in now. A phase a later one ended has no time of its own, so
    nothing is placed in it; None past its last end."""
    for st in w.steps:
        if st.state == phases.OFF:
            continue
        if (st.at is not None and at <= st.at) or st.state == phases.NOW:
            return st.name
    return None


def judged(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime,
           s: phases.Seen | None = None) -> dict[str, dict[str, dict]]:
    """What the rules would have decided at each phase in [since, until): {book: {phase: {"judged", "alone", "asked",
    "same", "rules"}}}, the decisions core.engine judged on each issue (`agrees` set, verdict proceed or ask), placed at
    the phase the issue was in when each was made. `rules` are the rules that judged them, most first."""
    s, acc = phases.seen(ledger) if s is None else s, {}
    for row in s.boards.values():
        w = phases.where(row, policy, ledger, until, s)
        for t in engine.history(row.id, ledger) if w is not None else ():
            phase = _phase_at(w, t.at) if t.agrees is not None and t.verdict in JUDGED and since <= t.at < until else None
            if phase is not None:
                acc.setdefault((w.playbook, phase), Counter()).update(
                    {"judged": 1, "alone" if t.verdict == "proceed" else "asked": 1, "same": int(t.agrees),
                     ("rule", t.rule.split("@", 1)[0] or "(none)"): 1})
    out: dict[str, dict[str, dict]] = {}
    for (book, phase), c in acc.items():
        out.setdefault(book, {})[phase] = {**{k: c[k] for k in ("judged", "alone", "asked", "same")},
                                           "rules": [k[1] for k, _ in c.most_common() if isinstance(k, tuple)][:3]}
    return out


def books(policy: PolicySet, ledger: Ledger, register: list[Role], default: str | None) -> dict[str | None, set[str]]:
    """{playbook: the ids of the request rows that run it}: an item runs its request's playbook, else its own, else
    `default`, the pack's (None for an item with none)."""
    ids: dict[str | None, set[str]] = {}
    for r in ledger.rows(kind="request"):
        book = _book(checks.request_of(r, policy, ledger, register)) or _book(r) or default
        ids.setdefault(book, set()).add(r.id)
    return ids
