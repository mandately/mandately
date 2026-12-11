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

import urllib.parse
from datetime import datetime
from typing import Callable, Mapping

from mandately.adapters.base import RESETS, Bill
from mandately.adapters.http import Transport
from mandately.adapters.usage import Source, month_start, number, words
from mandately.adapters import needs

ADAPTER = "OpenRouterSpend"
SETTINGS = ("budgets", "url", "writes")      # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("OPENROUTER_PROVISIONING_KEY"), needs.Variable("OPENROUTER_API_URL", required=False))
API = "https://openrouter.ai/api/v1"
CURRENCY = "USD"                              # OpenRouter's credits are US dollars


class OpenRouterSpend(Source):
    name = kind = "openrouter"

    def __init__(self, budgets: Mapping[str, str] | None = None, url: str | None = None, writes: bool = False,
                 token: str | None = None, transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = self._source(budgets, env, clock, "the name of its key, like {agents: mandately-agents}", writes=writes)
        home = (url or env.get("OPENROUTER_API_URL") or API) if token is not None else \
            (env.get("OPENROUTER_API_URL") or API)
        self._hosted(url, home, token, env, "OPENROUTER_PROVISIONING_KEY", "OPENROUTER_API_URL", "OpenRouter",
                     "no key. Set OPENROUTER_PROVISIONING_KEY, a provisioning key, which may list your keys and set "
                     "their limits", transport)

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        now = self.clock()
        first = month_start(now)
        if not since <= first < until:
            return []                               # OpenRouter knows this month so far, and nothing before it
        end = min(until, now)
        keys = self._keys()
        named = self._names(keys)
        self._one_each(named, lambda key: any(k.get("name") == key for k in keys))
        out = []
        for word, k in named.items():
            limit = number(k.get("limit"))
            reset = k.get("limit_reset") if k.get("limit_reset") in RESETS else None
            out.append(Bill(key=word, since=first, until=end, cost=round(number(k.get("usage_monthly")) or 0.0, 6),
                            currency=CURRENCY, limit=limit, reset=reset))
        return sorted(out, key=lambda b: b.key)

    # --- writing -------------------------------------------------------------------------------------------------
    def set_limit(self, key: str, amount: float) -> float:
        k = self._limit_key(key, amount, f"a limit is an amount in {CURRENCY}, 0 or more")
        body = self.http.send("PATCH", f"/keys/{urllib.parse.quote(str(k['hash']), safe='')}",
                              {"limit": amount, "limit_reset": "monthly"}, idempotent=True) or {}
        held = number((body.get("data") or {}).get("limit"))
        if held is None:
            raise RuntimeError(f"openrouter: the key {key} answered with no limit")
        return held

    # --- the parts -----------------------------------------------------------------------------------------------
    def _keys(self) -> list[dict]:
        """Every key, disabled ones too: OpenRouter pages the list by `offset`."""
        def page(n: int, held: Mapping[str, dict]) -> tuple[list, bool]:
            body = self.http.get("/keys", {"include_disabled": "true", "offset": len(held)}) or {}
            new = [k for k in (body.get("data") if isinstance(body, dict) else None) or []
                   if isinstance(k, dict) and k.get("hash") and str(k["hash"]) not in held]
            return new, not new
        return self._every("the key list", "hash", page)

    @staticmethod
    def _names(keys: list[dict]) -> dict[str, dict]:
        """Each key by the word a bill names it with: its name, or `name#<hash start>` when two share the name."""
        return dict(words(keys, lambda k: str(k["hash"])[:8]))
