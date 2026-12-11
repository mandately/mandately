# SPDX-License-Identifier: BUSL-1.1
"""What Record decides (STK-5394, from cli/record.py, which draws it): each key of the keys' registry by name only, its
state and its order (`keys`). Every row names the rule that decides it, with its file (`rule`, UI31).
"""
from __future__ import annotations

from datetime import datetime, timezone

from mandately.core.ledger import Ledger
from mandately.core.policy import PolicyError, PolicySet
from mandately.core.stands import rule
from mandately.evidence import rotation


def keys(policy: PolicySet, ledger: Ledger, folder, now: datetime) -> dict:
    """Each key of the registry by name only: the keys with a due day first, soonest first, then the keys held and
    never rotated here, then the retired. Its state is its `rotation` row's, as the watch keeps it, else what keys.yml
    says today (`kept` False until the watch reads it); `from` says whether the team's keys.yml names it or the
    default pack's rows (UI30). `problem` is keys.yml's mistake, when it has one."""
    try:
        reg = rotation.load(folder, policy)
    except PolicyError as e:
        return {"keys": [], "problem": str(e)}
    today = now.astimezone(timezone.utc).date()
    rows = {str(r.data.get("name") or r.id.removeprefix("rotation:")): r for r in ledger.rows(kind="rotation")}
    out = []
    for k in reg.keys:
        row = rows.pop(k.name, None)
        if k.due is not None:
            kept = row is not None and row.closed is None
            state = row.state if kept else "due" if today >= k.due else "current"
            state_rule = rule("lifecycle.yml", f"rotation.states.{state}")
        else:
            kept, state, state_rule = False, "held", rule(rotation.FILE, f"keys.{k.name}.held_by")
        out.append({"name": k.name, "state": state, "kept": kept, "due": k.due.isoformat() if k.due else None,
                    "rotated": k.rotated.isoformat() if k.rotated else None, "every": k.every,
                    "held_by": list(k.held_by), "from": "team" if k.name in reg.listed else "the default pack",
                    "rule": rule(rotation.FILE, f"keys.{k.name}"), "state_rule": state_rule})
    for name, row in sorted(rows.items()):
        if row.state == "retired":
            out.append({"name": name, "state": "retired", "kept": True, "due": row.data.get("due"), "rotated": None,
                        "every": None, "held_by": [], "from": None, "rule": rule(rotation.FILE, f"keys.{name}"),
                        "state_rule": rule("lifecycle.yml", "rotation.states.retired")})
    order = {"due": 0, "current": 1, "held": 2, "retired": 3}
    out.sort(key=lambda k: (order.get(k["state"], 4), k["due"] or "", k["name"]))
    return {"keys": out, "problem": None}
