# SPDX-License-Identifier: Apache-2.0
"""Portkey's bill and budget limits: what each virtual key cost each UTC month, and a budget's month cap set as a
virtual key's budget limit (STK-3011).

Connection (`.mandately/connections.yml`, section `spend`, kind `portkey`; these keys):
    budgets     each budget and the name of the Portkey virtual key it counts, such as {agents: mandately-agents}: the
                key's cost is a `spend` row of the budget, and the key's budget limit takes the budget's month cap. A
                budget not in prices.yml `caps` is read and recorded, counted by no cap, and gets no budget limit set
    workspace   optional: the slug of the Portkey workspace whose costs are read; else every workspace's
    url         the Portkey API the team expects; checked, never followed: the key goes only to PORTKEY_API_URL, else
                https://api.portkey.ai/v1, and a different `url` here stops the connection
    writes      false unless it says true; true lets Mandately set a virtual key's budget limit
The token is PORTKEY_ADMIN_KEY, an admin API key (one that may list virtual keys, read analytics and update a key), on
the machine and never in the repository.

What it reads and writes:
    usage       GET /virtual-keys (page by page): every virtual key with its `usage_limits`. GET /analytics/graphs/cost
                for each key and month (`virtual_keys`, `time_of_generation_min` and `_max`): its cost, in cents
    set_limit   PUT /virtual-keys/{slug}: `usage_limits` with `credit_limit`, `type: cost` and `periodic_reset:
                monthly`, which Portkey resets on the 1st of each month at midnight UTC, like the cap. Portkey holds
                whole dollars, $1 or more, so the limit is the cap rounded down (`limit_step`), never above it, and a
                cap under $1 cannot be set. A token limit a person set stays: a key with one is not changed. Harmless
                to repeat, so it is retried after a server failure; the limit it returns is the key list's after the
                write. A key past its limit is expired by Portkey until the month starts again

A virtual key is named by its `name`. Two keys of one name are told apart by their slug (`name#slug`), and a budget
that names such a name is refused until each key has a name of its own.
"""
from __future__ import annotations

import math
import os
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill, refuse
from mandately.adapters.http import Client, NotConnected, Transport, origin
from mandately.adapters import needs

ADAPTER = "PortkeySpend"
SETTINGS = ("budgets", "workspace", "url", "writes")     # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("PORTKEY_ADMIN_KEY"), needs.Variable("PORTKEY_API_URL", required=False))
API = "https://api.portkey.ai/v1"
CURRENCY = "USD"                                # Portkey's costs and limits are US dollars
RESETS = ("monthly", "weekly")                  # Portkey's periodic_reset, the same words as base.RESETS
PAGE = 50
MAX_PAGES = 100


def _amount(v: object) -> float | None:
    return None if v is None or isinstance(v, bool) else float(v)


def _month_start(at: datetime) -> datetime:
    return at.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _months(since: datetime, until: datetime) -> list[tuple[datetime, datetime]]:
    """The UTC months that start inside [since, until), each as [its first moment, its end or `until`)."""
    first = _month_start(since)
    if first < since:
        first = _month_start(first + timedelta(days=32))
    out = []
    while first < until:
        nxt = _month_start(first + timedelta(days=32))
        out.append((first, min(nxt, until)))
        first = nxt
    return out


def _cost_limit(k: dict) -> tuple[float | None, str | None]:
    """The key's budget limit in dollars and when it starts again; (None, None) for none or a token limit."""
    lim = k.get("usage_limits") or {}
    if lim.get("type", "cost") != "cost" or lim.get("credit_limit") is None:
        return None, None
    return _amount(lim["credit_limit"]), lim.get("periodic_reset") if lim.get("periodic_reset") in RESETS else None


class PortkeySpend:
    name = "portkey"
    limit_step = 1                              # Portkey holds whole dollars

    def __init__(self, budgets: Mapping[str, str] | None = None, workspace: str | None = None, url: str | None = None,
                 writes: bool = False, token: str | None = None, transport: Transport | None = None,
                 env: Mapping[str, str] | None = None, clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k
                                                       for b, k in budgets.items()):
            raise NotConnected("portkey: `budgets` maps each budget to the name of its virtual key, like "
                               "{agents: mandately-agents}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("portkey: `budgets` names one key for two budgets. Give each budget a key of its own, "
                               "so each bill counts once")
        if not isinstance(writes, bool):
            raise NotConnected("portkey: `writes` is true or false")
        if workspace is not None and (not isinstance(workspace, str) or not workspace):
            raise NotConnected("portkey: `workspace` is the slug of a Portkey workspace")
        self.budgets, self.writes, self.workspace = dict(budgets), writes, workspace
        home = (url or env.get("PORTKEY_API_URL") or API) if token is not None else (env.get("PORTKEY_API_URL") or API)
        if token is None:
            token = env.get("PORTKEY_ADMIN_KEY")
        if not token:
            raise NotConnected("portkey: no key. Set PORTKEY_ADMIN_KEY, an admin API key, which may list your virtual "
                               "keys, read their costs and set their budget limits")
        if url and origin(url) != origin(home):
            raise NotConnected(f"portkey: connections.yml names {origin(url)}, but your Portkey key is for "
                               f"{origin(home)}. A key goes only to the server it was issued for: set PORTKEY_API_URL "
                               "with PORTKEY_ADMIN_KEY on this machine")
        self.http = Client(home.rstrip("/"), {"x-portkey-api-key": token}, transport)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        months = _months(since, min(until, self.clock()))
        if not months:
            return []
        named = self._names(self._keys())
        for budget, key in self.budgets.items():
            if key not in named and any(word.startswith(f"{key}#") for word in named):
                raise ValueError(f"portkey: more than one virtual key is called {key}, which the {budget} budget "
                                 "names. Give each key a name of its own")
        out = []
        for first, end in months:
            for word, k in named.items():
                limit, reset = _cost_limit(k)
                out.append(Bill(key=word, since=first, until=end, cost=round(self._cost(k["slug"], first, end), 6),
                                currency=CURRENCY, limit=limit, reset=reset))
        return sorted(out, key=lambda b: (b.since, b.key))

    # --- writing -------------------------------------------------------------------------------------------------
    def set_limit(self, key: str, amount: float) -> float:
        refuse(self, "spend")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount < 1:
            raise ValueError(f"portkey: a budget limit is whole {CURRENCY}, 1 or more, not {amount!r}")
        k = self._names(self._keys()).get(key)
        if k is None:
            raise ValueError(f"portkey: no virtual key called {key}, or more than one")
        was = k.get("usage_limits") or {}
        if was.get("type", "cost") != "cost" and was.get("credit_limit") is not None:
            raise ValueError(f"portkey: the virtual key {key} has a token limit, which stays")
        whole = math.floor(amount)                  # never above the cap
        limits = {"credit_limit": whole, "type": "cost", "periodic_reset": "monthly"}
        if was.get("alert_threshold") is not None and was["alert_threshold"] < whole:
            limits["alert_threshold"] = was["alert_threshold"]
        slug = urllib.parse.quote(str(k["slug"]), safe="")
        self.http.send("PUT", f"/virtual-keys/{slug}", {"usage_limits": limits}, idempotent=True)
        held, _ = _cost_limit(next((x for x in self._keys() if x["slug"] == k["slug"]), {}))
        if held is None:
            raise RuntimeError(f"portkey: the virtual key {key} shows no budget limit after the write")
        return held

    # --- the parts -----------------------------------------------------------------------------------------------
    def _keys(self) -> list[dict]:
        """Every virtual key: the list pages by `current_page`, from 0."""
        out: dict[str, dict] = {}
        for page in range(MAX_PAGES):
            body = self.http.get("/virtual-keys", {"current_page": page, "page_size": PAGE}) or {}
            got = [k for k in body.get("data") or [] if isinstance(k, dict) and k.get("slug")]
            out.update((str(k["slug"]), k) for k in got)
            if not got or len(out) >= int(body.get("total") or 0):
                return list(out.values())
        raise RuntimeError(f"portkey: the virtual key list ran past {MAX_PAGES} pages")

    def _cost(self, slug: str, first: datetime, end: datetime) -> float:
        """The key's cost in [first, end), in dollars: the graph's total is in cents."""
        params = {"time_of_generation_min": first.astimezone(timezone.utc).isoformat(timespec="seconds"),
                  "time_of_generation_max": end.astimezone(timezone.utc).isoformat(timespec="seconds"),
                  "virtual_keys": slug}
        params.update({"workspace_slug": self.workspace} if self.workspace else {"include_all_workspaces": "true"})
        body = self.http.get("/analytics/graphs/cost", params) or {}
        total = (body.get("summary") or {}).get("total") if isinstance(body, dict) else None
        if total is None:
            raise RuntimeError(f"portkey: the cost of {slug} came with no total")
        return float(total) / 100

    @staticmethod
    def _names(keys: list[dict]) -> dict[str, dict]:
        """Each key by the word a bill names it with: its name, or `name#slug` when two share it."""
        count: dict[str, int] = {}
        for k in keys:
            count[str(k.get("name") or "")] = count.get(str(k.get("name") or ""), 0) + 1
        return {(str(k.get("name") or "") if k.get("name") and count[str(k["name"])] == 1
                 else f"{k.get('name') or ''}#{k['slug']}"): k for k in keys}
