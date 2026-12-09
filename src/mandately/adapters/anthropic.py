# SPDX-License-Identifier: Apache-2.0
"""Anthropic's bill: what each workspace of the organization cost each UTC day, from the Admin API cost report
(STK-3011; by day since STK-3597).

Connection (`.mandately/connections.yml`, section `spend`, kind `anthropic`; these keys):
    budgets     each budget and the name of the Anthropic workspace whose cost it counts, such as {agents:
                mandately-agents}; the workspace an organization starts with is `Default`. A budget not in prices.yml
                `caps` is read and recorded, counted by no cap
The token is ANTHROPIC_ADMIN_KEY, an Admin API key (sk-ant-admin..., which reads the organization's costs and calls no
model), on the machine and never in the repository, sent only to https://api.anthropic.com.

What it reads:
    usage       GET /v1/organizations/cost_report, daily buckets grouped by workspace (`group_by[]=workspace_id`),
                page by page: each workspace's cost on each day, one bill a day. `amount` is a decimal string in
                cents ("123.45" is $1.23). Today's bucket holds what is reported so far. The workspaces are named from
                GET /v1/organizations/workspaces, archived ones too, so a workspace that cost nothing bills 0
    set_limit   none: a workspace's spend limit is set in the Claude Console, and the Admin API cannot change it
                (`limits = False`). A budget past its cap shows on `mand health` and asks the owner

Mined from the control plane's cost watch (its `tools/cost_watch.py` `read_anthropic_bill`,
`anthropic_items` and `_buckets`; :652 at its retirement, keyed by day for its facts): the same report, its cents and
its pages. The control plane also shares the bill out
by API key, by each key's tokens (STK-1003); here the workspace is the unit, which the report bills exactly and where
Anthropic holds a spend limit.

Two workspaces of one name are told apart by the end of their id (`name#<last 8>`), and a budget that names such a
name is refused until each has a name of its own.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import Client, NotConnected, Transport
from mandately.adapters import needs

ADAPTER = "AnthropicSpend"
SETTINGS = ("budgets",)                         # connections.yml's keys for the source; never a key
NEEDS = (needs.Variable("ANTHROPIC_ADMIN_KEY"),)     # adapters/needs.py
API = "https://api.anthropic.com/v1/organizations"
VERSION = "2023-06-01"                          # the anthropic-version header
DEFAULT = "Default"                             # the workspace every organization starts with: the report's null id
MAX_PAGES = 100


def _month_start(at: datetime) -> datetime:
    return at.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _months(since: datetime, until: datetime) -> list[tuple[datetime, datetime]]:
    """[since, until) cut at each UTC month's start: the report is read a month at a time."""
    first, out = since, []
    while first < until:
        nxt = _month_start(first + timedelta(days=32))
        out.append((first, min(nxt, until)))
        first = nxt
    return out


def _stamp(at: datetime) -> str:
    return f"{at.astimezone(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"


class AnthropicSpend:
    name = "anthropic"
    limits = False                              # the Admin API sets no spend limit
    period = "day"                              # a bill per UTC day: the report's daily buckets

    def __init__(self, budgets: Mapping[str, str] | None = None, token: str | None = None,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k
                                                       for b, k in budgets.items()):
            raise NotConnected("anthropic: `budgets` maps each budget to the name of its workspace, like "
                               "{agents: mandately-agents}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("anthropic: `budgets` names one workspace for two budgets. Give each budget a workspace "
                               "of its own, so each bill counts once")
        token = token if token is not None else env.get("ANTHROPIC_ADMIN_KEY")
        if not token:
            raise NotConnected("anthropic: no key. Set ANTHROPIC_ADMIN_KEY, an Admin API key, which may read your "
                               "organization's costs")
        self.budgets = dict(budgets)
        self.http = Client(API, {"x-api-key": token, "anthropic-version": VERSION}, transport)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        days = utc_days(since, min(until, self.clock()))
        if not days:
            return []
        names = self._names(self._workspaces())
        by_id = {w: word for word, w in names.items()}
        for budget, ws in self.budgets.items():
            if ws not in names and any(word.startswith(f"{ws}#") for word in names):
                raise ValueError(f"anthropic: more than one workspace is called {ws}, which the {budget} budget names. "
                                 "Give each workspace a name of its own")
        cost: dict[str, dict[str, float]] = {f"{lo:%Y-%m-%d}": {word: 0.0 for word in names} for lo, _ in days}
        currencies = set()
        for first, end in _months(days[0][0], days[-1][1]):
            for bucket in self._buckets(first, end):
                on = cost.get(str(bucket.get("starting_at") or "")[:10])
                if on is None:
                    continue                    # a day outside the read
                for r in bucket.get("results") or []:
                    wid = r.get("workspace_id")
                    word = by_id.get(wid) or str(wid)    # a workspace the list did not give: billed by its id
                    on[word] = on.get(word, 0.0) + float(r.get("amount") or 0) / 100
                    currencies.add(str(r.get("currency") or "USD"))
        if len(currencies) > 1:
            raise RuntimeError(f"anthropic: the cost report answered in {', '.join(sorted(currencies))}: one "
                               "currency only")
        unit = currencies.pop() if currencies else "USD"
        out = [Bill(key=word, since=lo, until=hi, cost=round(max(c, 0.0), 6), currency=unit)
               for lo, hi in days for word, c in cost[f"{lo:%Y-%m-%d}"].items()]
        return sorted(out, key=lambda b: (b.since, b.key))

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("anthropic: the Admin API cannot set a workspace's spend limit. Set it in the Claude "
                                  "Console")

    # --- the parts -----------------------------------------------------------------------------------------------
    def _buckets(self, first: datetime, end: datetime) -> list[dict]:
        """The cost report's daily buckets from `first` to the end of `end`'s day, every page."""
        stop = _month_start(first + timedelta(days=32))
        day = end.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        ending = min(stop, day + timedelta(days=1) if day < end else day)   # buckets that end by then
        params = {"starting_at": _stamp(first), "ending_at": _stamp(ending), "bucket_width": "1d", "limit": 31,
                  "group_by[]": "workspace_id"}
        out: list[dict] = []
        for _ in range(MAX_PAGES):
            body = self.http.get("/cost_report", params) or {}
            out += [b for b in body.get("data") or [] if isinstance(b, dict)]
            if not body.get("has_more"):
                return out
            if not body.get("next_page"):
                raise RuntimeError("anthropic: the cost report said it has more, with no next page")
            params = {**params, "page": body["next_page"]}
        raise RuntimeError(f"anthropic: the cost report ran past {MAX_PAGES} pages")

    def _workspaces(self) -> list[dict]:
        """Every workspace, archived ones too, and the default one (id None): the list pages by `after_id`."""
        out: dict[str, dict] = {}
        params: dict = {"limit": 100, "include_archived": "true"}
        for _ in range(MAX_PAGES):
            body = self.http.get("/workspaces", params) or {}
            out.update((w["id"], w) for w in body.get("data") or [] if isinstance(w, dict) and w.get("id"))
            if not body.get("has_more"):
                return [{"id": None, "name": DEFAULT}, *out.values()]
            if not body.get("last_id"):
                raise RuntimeError("anthropic: the workspace list said it has more, with no last id")
            params = {**params, "after_id": body["last_id"]}
        raise RuntimeError(f"anthropic: the workspace list ran past {MAX_PAGES} pages")

    @staticmethod
    def _names(workspaces: list[dict]) -> dict[str, str | None]:
        """Each workspace's id by the word a bill names it with: its name, or `name#<id end>` when two share it."""
        count: dict[str, int] = {}
        for w in workspaces:
            count[str(w.get("name") or "")] = count.get(str(w.get("name") or ""), 0) + 1
        out = {}
        for w in workspaces:
            name = str(w.get("name") or "")
            out[name if name and count[name] == 1 else f"{name}#{str(w['id'] or 'default')[-8:]}"] = w["id"]
        return out
