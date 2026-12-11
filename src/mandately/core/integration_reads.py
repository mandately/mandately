# SPDX-License-Identifier: BUSL-1.1
"""What Settings > Integrations decides (STK-5394, from cli/integrations.py, which draws each card in its words): each
team chat's notices in the order `mand health` lists them (`notices`), whom main requires the merge check from, as the
setup check's `protection` piece read it (`required`), and whether an alerts source was read in the watch's last pass
(`alerts_read`).
"""
from __future__ import annotations

import json
from datetime import datetime

from mandately.core import notify


NOTICE = ("kind", "text", "ref", "state", "rule", "why", "at", "last", "tries", "error", "until", "said")


def notices(ledger) -> dict[str, list[dict]]:
    """Each chat's notices as core.notify keeps them, one mark per notice and chat (`notify:<chat>:<key>`), while its
    fact holds: pushed, held by a rule, waiting for quiet hours (`quiet`, `until` their end) or not taken (`failed`,
    tried again on each pass, as core.health `unpushed_notices` names it), with the rule that decided it and its why.
    Not taken first, oldest first, as `mand health` lists them; then the rest, newest first. Never whom an ask is for."""
    out: dict[str, list[dict]] = {}
    for name, raw in ledger.marks(notify.MARK).items():
        try:
            mark = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(mark, dict) or ":" not in name.removeprefix(notify.MARK):
            continue
        chat, key = name.removeprefix(notify.MARK).split(":", 1)
        out.setdefault(chat, []).append({"key": key, **{k: mark.get(k) for k in NOTICE}})
    for items in out.values():
        items.sort(key=lambda m: (str(m["at"]), m["key"]))
        failed = [m for m in items if m["state"] == "failed"]
        items[:] = failed + sorted((m for m in items if m["state"] != "failed"), key=lambda m: str(m["at"]),
                                   reverse=True)
    return out


def required(first: dict | None) -> str | None:
    """Whom main requires the merge check from, as the setup check's `protection` piece `first` read it: `app` when it
    is required from Mandately's App alone, `any` from any account that may write to the repository, `none` where main
    merges without it, None before a check read it (cli/ready.py REASONS)."""
    state, reason = (first.get("state"), first.get("reason")) if first is not None else (None, None)
    return "none" if reason == "unprotected" else "any" if reason == "unpinned" else "app" if state == "ok" else None


def alerts_read(read: str | None, watched: str | None) -> str:
    """Whether an alerts source is read, from its last good read and the watch's last pass (both ISO): `unchecked`
    before the watch's first pass, `connected` while the source was read in the watch's last pass, else `behind`."""
    if watched is None:
        return "unchecked"
    if read is not None and datetime.fromisoformat(read) >= datetime.fromisoformat(watched):
        return "connected"
    return "behind"
