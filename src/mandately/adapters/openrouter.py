# SPDX-License-Identifier: Apache-2.0
"""OpenRouter's bill and key limits: what each API key has spent this UTC month, and a budget's month cap set as a
key's limit.

Connection (`.mandately/connections.yml`, section `spend`, kind `openrouter`; these keys):
    budgets     each budget and the name of the OpenRouter key it counts, such as {agents: mandately-agents}: the
                key's bill is a `spend` row of the budget, and the key's limit takes the budget's month cap. A budget
                not in prices.yml `caps` is read and recorded, counted by no cap, and gets no key limit set
    url         the OpenRouter API the team expects; checked, never followed: the key goes only to OPENROUTER_API_URL,
                else https://openrouter.ai/api/v1, and a different `url` here stops the connection
    writes      false unless it says true; true lets Mandately set a key's limit
The token is OPENROUTER_PROVISIONING_KEY, a provisioning key (the kind that may list keys and set their limits, and
calls no model), on the machine and never in the repository.

What it reads and writes:
    usage       GET /keys (disabled keys too, page by page): each key's `usage_monthly`, its spend in US dollars this
                UTC month so far, with its `limit` and `limit_reset`. OpenRouter keeps running totals only, so a bill's
                period is the month so far, and a month's last spend before its last reading is not on its bill
    set_limit   PATCH /keys/{hash}: `limit` and `limit_reset: monthly`, so the limit starts again each UTC month like
                the cap. Harmless to repeat, so it is retried after a server failure

A key is named by its `name` on OpenRouter. Two keys of one name are told apart by the start of their hash
(`name#1a2b3c4d`), and a budget that names such a name is refused until each key has a name of its own.
"""
from __future__ import annotations

import os
import urllib.parse
from datetime import datetime, timezone
from typing import Callable, Mapping

from mandately.adapters.base import RESETS, Bill, refuse
from mandately.adapters.http import Client, NotConnected, Transport, origin
from mandately.adapters import needs

ADAPTER = "OpenRouterSpend"
SETTINGS = ("budgets", "url", "writes")      # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("OPENROUTER_PROVISIONING_KEY"), needs.Variable("OPENROUTER_API_URL", required=False))
API = "https://openrouter.ai/api/v1"
CURRENCY = "USD"                              # OpenRouter's credits are US dollars
MAX_PAGES = 100


def _amount(v: object) -> float | None:
    return None if v is None or isinstance(v, bool) else float(v)


def _month_start(at: datetime) -> datetime:
    return at.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


class OpenRouterSpend:
    name = "openrouter"

    def __init__(self, budgets: Mapping[str, str] | None = None, url: str | None = None, writes: bool = False,
                 token: str | None = None, transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k
                                                       for b, k in budgets.items()):
            raise NotConnected("openrouter: `budgets` maps each budget to the name of its key, like "
                               "{agents: mandately-agents}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("openrouter: `budgets` names one key for two budgets. Give each budget a key of its own, "
                               "so each bill counts once")
        if not isinstance(writes, bool):
            raise NotConnected("openrouter: `writes` is true or false")
        self.budgets, self.writes = dict(budgets), writes
        home = (url or env.get("OPENROUTER_API_URL") or API) if token is not None else \
            (env.get("OPENROUTER_API_URL") or API)
        if token is None:
            token = env.get("OPENROUTER_PROVISIONING_KEY")
        if not token:
            raise NotConnected("openrouter: no key. Set OPENROUTER_PROVISIONING_KEY, a provisioning key, which may "
                               "list your keys and set their limits")
        if url and origin(url) != origin(home):
            raise NotConnected(f"openrouter: connections.yml names {origin(url)}, but your OpenRouter key is for "
                               f"{origin(home)}. A key goes only to the server it was issued for: set "
                               "OPENROUTER_API_URL with OPENROUTER_PROVISIONING_KEY on this machine")
        self.http = Client(home.rstrip("/"), {"Authorization": f"Bearer {token}"}, transport)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        now = self.clock()
        first = _month_start(now)
        if not since <= first < until:
            return []                               # OpenRouter knows this month so far, and nothing before it
        end = min(until, now)
        keys = self._keys()
        named = self._names(keys)
        for budget, key in self.budgets.items():
            if key not in named and any(k.get("name") == key for k in keys):
                raise ValueError(f"openrouter: more than one key is called {key}, which the {budget} budget names. "
                                 "Give each key a name of its own")
        out = []
        for word, k in named.items():
            limit = _amount(k.get("limit"))
            reset = k.get("limit_reset") if k.get("limit_reset") in RESETS else None
            out.append(Bill(key=word, since=first, until=end, cost=round(_amount(k.get("usage_monthly")) or 0.0, 6),
                            currency=CURRENCY, limit=limit, reset=reset))
        return sorted(out, key=lambda b: b.key)

    # --- writing -------------------------------------------------------------------------------------------------
    def set_limit(self, key: str, amount: float) -> float:
        refuse(self, "spend")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount < 0:
            raise ValueError(f"openrouter: a limit is an amount in {CURRENCY}, 0 or more, not {amount!r}")
        k = self._names(self._keys()).get(key)
        if k is None:
            raise ValueError(f"openrouter: no key called {key}, or more than one")
        body = self.http.send("PATCH", f"/keys/{urllib.parse.quote(str(k['hash']), safe='')}",
                              {"limit": amount, "limit_reset": "monthly"}, idempotent=True) or {}
        held = _amount((body.get("data") or {}).get("limit"))
        if held is None:
            raise RuntimeError(f"openrouter: the key {key} answered with no limit")
        return held

    # --- the parts -----------------------------------------------------------------------------------------------
    def _keys(self) -> list[dict]:
        """Every key, disabled ones too: OpenRouter pages the list by `offset`."""
        out: dict[str, dict] = {}
        for _ in range(MAX_PAGES):
            body = self.http.get("/keys", {"include_disabled": "true", "offset": len(out)}) or {}
            page = [k for k in (body.get("data") if isinstance(body, dict) else None) or []
                    if isinstance(k, dict) and k.get("hash")]
            new = [k for k in page if k["hash"] not in out]
            if not new:
                return list(out.values())
            out.update((k["hash"], k) for k in new)
        raise RuntimeError(f"openrouter: the key list ran past {MAX_PAGES} pages")

    @staticmethod
    def _names(keys: list[dict]) -> dict[str, dict]:
        """Each key by the word a bill names it with: its name, or `name#<hash start>` when two share the name."""
        count: dict[str, int] = {}
        for k in keys:
            count[str(k.get("name") or "")] = count.get(str(k.get("name") or ""), 0) + 1
        out = {}
        for k in keys:
            name = str(k.get("name") or "")
            out[name if name and count[name] == 1 else f"{name}#{str(k['hash'])[:8]}"] = k
        return out
