# SPDX-License-Identifier: Apache-2.0
"""A LiteLLM proxy's bill and key budgets: what each virtual key spent each UTC month, and a budget's month cap set as
a key's budget (STK-3011).

Connection (`.mandately/connections.yml`, section `spend`, kind `litellm`; these keys):
    budgets     each budget and the alias of the LiteLLM key it counts, such as {agents: mandately-agents}: the key's
                spend is a `spend` row of the budget, and the key's budget takes the budget's month cap. A budget not
                in prices.yml `caps` is read and recorded, counted by no cap, and gets no key budget set
    url         the proxy the team expects; checked, never followed: the key goes only to LITELLM_API_URL, and a
                different `url` here stops the connection
    writes      false unless it says true; true lets Mandately set a key's budget
The token is LITELLM_ADMIN_KEY, the proxy's master key or a proxy admin's key (one that may list every key and change
its budget), with LITELLM_API_URL, the proxy's address, beside it: both on the machine and never in the repository.

What it reads and writes:
    usage       GET /key/list (`return_full_object`, page by page): every key, with its `max_budget` and
                `budget_duration`. GET /user/daily/activity for the month's days, page by page: each key's spend a
                day (`breakdown.api_keys`), summed. A breakdown the proxy cut short (`total_api_keys` past
                `api_key_limit`) is a failed read, never a smaller bill
    set_limit   POST /key/update: `max_budget` and `budget_duration: 30d`, which LiteLLM resets on the 1st of each
                month at midnight UTC, like the cap. Harmless to repeat, so it is retried after a server failure; the
                limit it returns is the key list's after the write

A key is named by its alias (`key_alias`), else by its masked name (`key_name`, such as sk-...abcd), else (a key since
deleted, with no alias) by the start of its hash. Two keys of one name are told apart by the start of their hash
(`name#1a2b3c4d`), and a budget that names such a name is refused until each key has a name of its own.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable, Mapping

from mandately.adapters.base import Bill
from mandately.adapters.http import Transport
from mandately.adapters.usage import Source, months, number, words
from mandately.adapters import needs

ADAPTER = "LiteLLMSpend"
SETTINGS = ("budgets", "url", "writes")         # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("LITELLM_ADMIN_KEY"), needs.Variable("LITELLM_API_URL"))     # adapters/needs.py
CURRENCY = "USD"                                # LiteLLM prices every call in US dollars
MONTHLY = "30d"                                 # the budget_duration LiteLLM resets on the 1st of each month (UTC)
RESETS = {"24h": "daily", "1d": "daily", "7d": "weekly", MONTHLY: "monthly"}   # budget_duration -> base.RESETS
PAGE = 100


class LiteLLMSpend(Source):
    name = kind = "litellm"

    def __init__(self, budgets: Mapping[str, str] | None = None, url: str | None = None, writes: bool = False,
                 token: str | None = None, transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = self._source(budgets, env, clock, "the alias of its key, like {agents: mandately-agents}", writes=writes)
        self._hosted(url, env.get("LITELLM_API_URL") or (url if token is not None else None), token, env,
                     "LITELLM_ADMIN_KEY", "LITELLM_API_URL", "LiteLLM", "no key. Set LITELLM_ADMIN_KEY, the proxy's "
                     "master key or an admin's key, and LITELLM_API_URL, your proxy's address", transport,
                     server="proxy")

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        whole = months(since, min(until, self.clock()), whole=True)
        if not whole:
            return []
        keys = self._keys()
        out = []
        for first, end in whole:
            spent = self._spent(first, end)
            known = {k["token"] for k in keys}
            gone = [{"token": h, "key_alias": alias} for h, (_, alias) in spent.items() if h not in known]
            named = self._names(keys + gone)
            self._one_each(named)
            for word, k in named.items():
                held = k.get("max_budget") is not None
                out.append(Bill(key=word, since=first, until=end, cost=round(spent.get(k["token"], (0.0, None))[0], 6),
                                currency=CURRENCY, limit=number(k.get("max_budget")),
                                reset=RESETS.get(str(k.get("budget_duration"))) if held else None))
        return sorted(out, key=lambda b: (b.since, b.key))

    # --- writing -------------------------------------------------------------------------------------------------
    def set_limit(self, key: str, amount: float) -> float:
        k = self._limit_key(key, amount, f"a budget is an amount in {CURRENCY}, 0 or more")
        self.http.send("POST", "/key/update", {"key": k["token"], "max_budget": amount, "budget_duration": MONTHLY},
                       idempotent=True)
        after = next((x for x in self._keys() if x["token"] == k["token"]), {})
        held = number(after.get("max_budget"))
        if held is None:
            raise RuntimeError(f"litellm: the key {key} shows no budget after the write")
        return held

    # --- the parts -----------------------------------------------------------------------------------------------
    def _keys(self) -> list[dict]:
        """Every key with its budget: the list pages by `page`, from 1."""
        def page(n: int, held: Mapping[str, dict]) -> tuple[list, bool]:
            body = self.http.get("/key/list", {"return_full_object": "true", "page": n + 1, "size": PAGE}) or {}
            return body.get("keys") or [], n + 1 >= int(body.get("total_pages") or 1)
        return self._every("the key list", "token", page)

    def _spent(self, first: datetime, end: datetime) -> dict[str, tuple[float, str | None]]:
        """{key hash: (spend in [first, end)'s days, its alias)}, every page of the daily activity."""
        last = end - timedelta(microseconds=1)
        out: dict[str, tuple[float, str | None]] = {}
        for page in (n + 1 for n in self._pages("the daily activity")):
            body = self.http.get("/user/daily/activity", {"start_date": f"{first:%Y-%m-%d}",
                                                          "end_date": f"{last:%Y-%m-%d}", "page": page,
                                                          "page_size": 1000}) or {}
            meta = body.get("metadata") or {}
            cap, total = meta.get("api_key_limit"), meta.get("total_api_keys")
            if cap is not None and total is not None and int(total) > int(cap):
                raise RuntimeError(f"litellm: the proxy gave {cap} of {total} keys' spend: a bill short of the rest is "
                                   "never read")
            for day in body.get("results") or []:
                for h, k in ((day.get("breakdown") or {}).get("api_keys") or {}).items():
                    was, alias = out.get(h, (0.0, None))
                    out[h] = (was + (number((k.get("metrics") or {}).get("spend")) or 0.0),
                              alias or (k.get("metadata") or {}).get("key_alias"))
            if not meta.get("has_more") and page >= int(meta.get("total_pages") or 1):
                return out

    @staticmethod
    def _names(keys: list[dict]) -> dict[str, dict]:
        """Each key by the word a bill names it with: its alias, else its masked name, or `name#<hash start>` when two
        share it."""
        return dict(words(keys, lambda k: str(k["token"])[:8],
                          lambda k: str(k.get("key_alias") or k.get("key_name") or str(k["token"])[:8])))
