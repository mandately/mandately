# SPDX-License-Identifier: BUSL-1.1
"""Use its own token (STK-5028, from cli/integrations.py, whose GitHub card offers it): an owner's choice, kept on the
ledger as a mark (`CHOSEN`, `choose`), which the next `mand up` (cli/up.py) moves the stack to and marks done, or drops
when the token in the tokens file changed after it (`settle`); `chosen` is the choice as it stands.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

CHOSEN = "github:own"                       # the mark of an owner's Use its own token, as JSON


def chosen(led) -> dict | None:
    """The last Use its own token: {state, by, name, at, login, done, why}; `state` is chosen until `mand up` moves the
    stack to the token (done), or drops the choice because the token in the tokens file changed after it (dropped)."""
    raw = led.marks(CHOSEN).get(CHOSEN)
    try:
        d = json.loads(raw) if raw else None
    except ValueError:
        return None
    return d if isinstance(d, dict) and d.get("state") else None


def choose(led, by: str, name: str, login: str | None, now: datetime) -> dict:
    """`name` (`by`, the board's id for them) chose Use its own token, kept on the ledger as them. The token is not in
    it: the next mand up uses the token that waits on the stack, the one tested."""
    d = {"state": "chosen", "by": by, "name": name or by, "at": now.astimezone(timezone.utc).isoformat(),
         "login": login, "done": None, "why": ""}
    led.set_mark(CHOSEN, json.dumps(d, sort_keys=True))
    return d


def settle(led, state: str, now: datetime, why: str = "") -> dict | None:
    """The choice that waits, marked done (mand up moved the stack to the token) or dropped (`why`); None when none
    waits."""
    d = chosen(led)
    if d is None or d["state"] != "chosen":
        return None
    d.update(state=state, done=now.astimezone(timezone.utc).isoformat(), why=why)
    led.set_mark(CHOSEN, json.dumps(d, sort_keys=True))
    return d
