# SPDX-License-Identifier: BUSL-1.1
"""A finding's page on the stack's page (STK-4545, item 7 of STK-4538): one finding row the watch keeps (core.health
`keep`) with its history, read from the ledger when the page asks, never in the watch's pass.

`data(...)` reads the row `finding:<key>` and its transitions, through the row's own id:

- finding: its kind, subject, state, when its spell began, its attempts and its spell (cli/overview.py `finding`, as the
  system-health line lists it); what a heal reads of its subject (`facts`); the heal of its spell (core.heals: the row
  that healed it, its tries, when it is verified, `failing_since` and `streak` once a heal did not hold, `escalated`
  and to whom), when it was last seen, and the issue it is about, where its subject is one.
- clears: the one action Overview gives its kind (cli/overview.py `ACTIONS`), and its rule, `health.<kind>`.
- history: every move of the row, newest first, across its spells: when, from what state to what, by whom, under which
  rule (core.health SEEN and CLEARED, core.heals HEALING, VERIFYING, UNHEALED, ESCALATED, PASSED_ON, SORTED and the
  rest under `findings.`), and what was said.

Its calls (cli/page.py): `/api/finding?key=<key>` is the page, the key the row's id less `finding:`, such as
`late:board:WX-3`. The page lives at `/findings/<key>`, under Overview, which lists each open finding.

For a change here: tests/screens/test_finding.py makes a row and its spells on the scenario's ledger
(`made_finding`) and frames the page at 400 and 1280 px, light and dark.
"""
from __future__ import annotations

from http import HTTPStatus

from mandately.cli import page
from mandately.core import health
from mandately.core.ledger import Ledger

SPELL = ("heal", "tries", "verify_at", "healed_at", "failing_since", "streak", "escalated", "owner")


def data(ledger: Ledger, key: str, now) -> dict | None:
    """The finding `finding:<key>` and its history (module doc); None when the ledger holds no such row."""
    from mandately.cli import overview
    row = ledger.get(f"{health.FINDING}{key}")
    if row is None or row.kind != "finding":
        return None
    kind = str(row.data.get("kind") or "")
    subject = str(row.data.get("subject") or "")
    how, where, label = overview.ACTIONS.get(kind, ("out", "grafana", "Grafana"))
    issue = subject.removeprefix("board:").split("/", 1)[0] if subject.startswith("board:") else None
    if how == "issue":
        how, where, label = ("issue", issue, f"Open {issue}") if issue else ("out", "board", "Board")
    elif how == "job":
        how, where = "view", "area:loops"
    return {"finding": {**overview.finding(row), "facts": row.data.get(health.FACTS) or {}, "issue": issue,
                        "last_seen": health.last_seen(row, ledger).isoformat(),
                        "closed": row.closed.isoformat() if row.closed else None,
                        **{k: row.data[k] for k in SPELL if row.data.get(k) not in (None, "", [], {})}},
            "clears": {"how": how, "where": where, "label": label, "rule": overview.rule(overview.HEALTH,
                                                                                          f"health.{kind}")},
            "history": [{"at": t.at.isoformat(), "from": t.from_state, "to": t.to_state, "by": t.actor,
                         "rule": t.rule.split("@", 1)[0], "said": t.reason or ""}
                        for t in reversed(list(ledger.transitions(row.id)))],
            "at": now.isoformat()}


def api_finding(call) -> dict:
    """GET /api/finding?key=late:board:WX-3: one finding and its history (`data`), as of now."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("A finding's page reads your ledger, on your stack's page, where you sign in with Multica. "
                           "Here, mand admin shows your rules only.", HTTPStatus.NOT_FOUND)
    key = call.query.get("key", "").strip()
    if not key:
        raise page.Refused("Name the finding, such as late:board:WX-3.")
    now = pg.keeper.clock()
    with pg.opened() as led:
        out = data(led, key, now)
    if out is None:
        raise page.Refused(f"Your ledger holds no finding {key}. The watch keeps a finding once its pass finds it.",
                           HTTPStatus.NOT_FOUND)
    return {**out, "as_of": now.isoformat()}


SCREEN = page.Screen("finding", paths={"finding:page:<key>": "/findings/<key>"}, views=("finding:page",),
                     get={"/api/finding": api_finding})
