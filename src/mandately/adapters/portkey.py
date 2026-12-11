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
import urllib.parse
from datetime import datetime, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill
from mandately.adapters.http import NotConnected, Transport
from mandately.adapters.usage import Source, months, number, words
from mandately.adapters import needs

ADAPTER = "PortkeySpend"
SETTINGS = ("budgets", "workspace", "url", "writes")     # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("PORTKEY_ADMIN_KEY"), needs.Variable("PORTKEY_API_URL", required=False))
API = "https://api.portkey.ai/v1"
CURRENCY = "USD"                                # Portkey's costs and limits are US dollars
RESETS = ("monthly", "weekly")                  # Portkey's periodic_reset, the same words as base.RESETS
PAGE = 50


def _cost_limit(k: dict) -> tuple[float | None, str | None]:
    """The key's budget limit in dollars and when it starts again; (None, None) for none or a token limit."""
    lim = k.get("usage_limits") or {}
    if lim.get("type", "cost") != "cost" or lim.get("credit_limit") is None:
        return None, None
    return number(lim["credit_limit"]), lim.get("periodic_reset") if lim.get("periodic_reset") in RESETS else None


class PortkeySpend(Source):
    name = kind = "portkey"
    thing = "virtual key"
    limit_step = 1                              # Portkey holds whole dollars

    def __init__(self, budgets: Mapping[str, str] | None = None, workspace: str | None = None, url: str | None = None,
                 writes: bool = False, token: str | None = None, transport: Transport | None = None,
                 env: Mapping[str, str] | None = None, clock: Callable[[], datetime] | None = None) -> None:
        env = self._source(budgets, env, clock, "the name of its virtual key, like {agents: mandately-agents}",
                           writes=writes)
        if workspace is not None and (not isinstance(workspace, str) or not workspace):
            raise NotConnected("portkey: `workspace` is the slug of a Portkey workspace")
        self.workspace = workspace
        home = (url or env.get("PORTKEY_API_URL") or API) if token is not None else (env.get("PORTKEY_API_URL") or API)
        self._hosted(url, home, token, env, "PORTKEY_ADMIN_KEY", "PORTKEY_API_URL", "Portkey", "no key. Set "
                     "PORTKEY_ADMIN_KEY, an admin API key, which may list your virtual keys, read their costs and set "
                     "their budget limits", transport, lambda t: {"x-portkey-api-key": t})

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        whole = months(since, min(until, self.clock()), whole=True)
        if not whole:
            return []
        named = self._names(self._keys())
        self._one_each(named)
        out = []
        for first, end in whole:
            for word, k in named.items():
                limit, reset = _cost_limit(k)
                out.append(Bill(key=word, since=first, until=end, cost=round(self._cost(k["slug"], first, end), 6),
                                currency=CURRENCY, limit=limit, reset=reset))
        return sorted(out, key=lambda b: (b.since, b.key))

    # --- writing -------------------------------------------------------------------------------------------------
    def set_limit(self, key: str, amount: float) -> float:
        k = self._limit_key(key, amount, f"a budget limit is whole {CURRENCY}, 1 or more", least=1)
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
        def page(n: int, held: Mapping[str, dict]) -> tuple[list, bool]:
            body = self.http.get("/virtual-keys", {"current_page": n, "page_size": PAGE}) or {}
            got = [k for k in body.get("data") or [] if isinstance(k, dict) and k.get("slug")]
            return got, not got or len({*held, *(str(k["slug"]) for k in got)}) >= int(body.get("total") or 0)
        return self._every("the virtual key list", "slug", page)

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
        return dict(words(keys, lambda k: k["slug"]))
