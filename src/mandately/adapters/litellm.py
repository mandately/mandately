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

import os
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill, refuse
from mandately.adapters.http import Client, NotConnected, Transport, origin
from mandately.adapters import needs

ADAPTER = "LiteLLMSpend"
SETTINGS = ("budgets", "url", "writes")         # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("LITELLM_ADMIN_KEY"), needs.Variable("LITELLM_API_URL"))     # adapters/needs.py
CURRENCY = "USD"                                # LiteLLM prices every call in US dollars
MONTHLY = "30d"                                 # the budget_duration LiteLLM resets on the 1st of each month (UTC)
RESETS = {"24h": "daily", "1d": "daily", "7d": "weekly", MONTHLY: "monthly"}   # budget_duration -> base.RESETS
PAGE = 100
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


class LiteLLMSpend:
    name = "litellm"

    def __init__(self, budgets: Mapping[str, str] | None = None, url: str | None = None, writes: bool = False,
                 token: str | None = None, transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k
                                                       for b, k in budgets.items()):
            raise NotConnected("litellm: `budgets` maps each budget to the alias of its key, like "
                               "{agents: mandately-agents}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("litellm: `budgets` names one key for two budgets. Give each budget a key of its own, "
                               "so each bill counts once")
        if not isinstance(writes, bool):
            raise NotConnected("litellm: `writes` is true or false")
        self.budgets, self.writes = dict(budgets), writes
        home = env.get("LITELLM_API_URL") or (url if token is not None else None)
        if token is None:
            token = env.get("LITELLM_ADMIN_KEY")
        if not token or not home:
            raise NotConnected("litellm: no key. Set LITELLM_ADMIN_KEY, the proxy's master key or an admin's key, and "
                               "LITELLM_API_URL, your proxy's address")
        if url and origin(url) != origin(home):
            raise NotConnected(f"litellm: connections.yml names {origin(url)}, but your LiteLLM key is for "
                               f"{origin(home)}. A key goes only to the proxy it was issued for: set LITELLM_API_URL "
                               "with LITELLM_ADMIN_KEY on this machine")
        self.http = Client(home.rstrip("/"), {"Authorization": f"Bearer {token}"}, transport)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        months = _months(since, min(until, self.clock()))
        if not months:
            return []
        keys = self._keys()
        out = []
        for first, end in months:
            spent = self._spent(first, end)
            known = {k["token"] for k in keys}
            gone = [{"token": h, "key_alias": alias} for h, (_, alias) in spent.items() if h not in known]
            named = self._names(keys + gone)
            for budget, key in self.budgets.items():
                if key not in named and any(word.startswith(f"{key}#") for word in named):
                    raise ValueError(f"litellm: more than one key is called {key}, which the {budget} budget names. "
                                     "Give each key a name of its own")
            for word, k in named.items():
                held = k.get("max_budget") is not None
                out.append(Bill(key=word, since=first, until=end, cost=round(spent.get(k["token"], (0.0, None))[0], 6),
                                currency=CURRENCY, limit=_amount(k.get("max_budget")),
                                reset=RESETS.get(str(k.get("budget_duration"))) if held else None))
        return sorted(out, key=lambda b: (b.since, b.key))

    # --- writing -------------------------------------------------------------------------------------------------
    def set_limit(self, key: str, amount: float) -> float:
        refuse(self, "spend")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount < 0:
            raise ValueError(f"litellm: a budget is an amount in {CURRENCY}, 0 or more, not {amount!r}")
        k = self._names(self._keys()).get(key)
        if k is None:
            raise ValueError(f"litellm: no key called {key}, or more than one")
        self.http.send("POST", "/key/update", {"key": k["token"], "max_budget": amount, "budget_duration": MONTHLY},
                       idempotent=True)
        after = next((x for x in self._keys() if x["token"] == k["token"]), {})
        held = _amount(after.get("max_budget"))
        if held is None:
            raise RuntimeError(f"litellm: the key {key} shows no budget after the write")
        return held

    # --- the parts -----------------------------------------------------------------------------------------------
    def _keys(self) -> list[dict]:
        """Every key with its budget: the list pages by `page`, from 1."""
        out: dict[str, dict] = {}
        for page in range(1, MAX_PAGES + 1):
            body = self.http.get("/key/list", {"return_full_object": "true", "page": page, "size": PAGE}) or {}
            out.update((str(k["token"]), k) for k in body.get("keys") or [] if isinstance(k, dict) and k.get("token"))
            if page >= int(body.get("total_pages") or 1):
                return list(out.values())
        raise RuntimeError(f"litellm: the key list ran past {MAX_PAGES} pages")

    def _spent(self, first: datetime, end: datetime) -> dict[str, tuple[float, str | None]]:
        """{key hash: (spend in [first, end)'s days, its alias)}, every page of the daily activity."""
        last = end - timedelta(microseconds=1)
        out: dict[str, tuple[float, str | None]] = {}
        for page in range(1, MAX_PAGES + 1):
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
                    out[h] = (was + (_amount((k.get("metrics") or {}).get("spend")) or 0.0),
                              alias or (k.get("metadata") or {}).get("key_alias"))
            if not meta.get("has_more") and page >= int(meta.get("total_pages") or 1):
                return out
        raise RuntimeError(f"litellm: the daily activity ran past {MAX_PAGES} pages")

    @staticmethod
    def _names(keys: list[dict]) -> dict[str, dict]:
        """Each key by the word a bill names it with: its alias, else its masked name, or `name#<hash start>` when two
        share it."""
        def name(k: dict) -> str:
            return str(k.get("key_alias") or k.get("key_name") or str(k["token"])[:8])
        count: dict[str, int] = {}
        for k in keys:
            count[name(k)] = count.get(name(k), 0) + 1
        return {(name(k) if name(k) and count[name(k)] == 1 else f"{name(k)}#{str(k['token'])[:8]}"): k for k in keys}
