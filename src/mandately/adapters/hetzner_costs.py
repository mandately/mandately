# SPDX-License-Identifier: Apache-2.0
"""Hetzner Cloud's bill, estimated: Hetzner has no billing API, so a project's cost each UTC day is what its resources
cost at Hetzner's price list that day, from when each was created (STK-3008; by day since STK-3597).

Connection (`.mandately/connections.yml`, section `spend`, kind `hetzner_costs`; these keys):
    budgets     each budget and the Hetzner Cloud project whose cost it counts, by a name of your own, such as {boxes:
                test-boxes}: the project's estimate each day is a `spend` row of the budget. A budget not in
                prices.yml `caps` is read and recorded, counted by no cap
    tokens      optional: each project's name and the variable on the machine that holds its API token, HCLOUD_TOKEN
                or a name that starts HCLOUD_TOKEN_, such as {test-boxes: HCLOUD_TOKEN_BOXES}. Without it, the one
                project `budgets` names reads HCLOUD_TOKEN. A token is a project's, so two projects need two
The tokens stay on the machine, never in the repository, and go only to https://api.hetzner.cloud/v1. A read-only token
is enough.

What it reads:
    usage       GET /pricing, /servers, /primary_ips and /images (snapshots and backups), page by page, for each
                project: each server at its type's hourly price in its location up to the monthly price, each primary
                IP at its hourly price, each image at its size times the price per GB a month, for its hours since it
                was created. A day's estimate is the month to date at the day's end less at its start, so the days
                add up to the month's. Net, without VAT, in the price list's currency (EUR). Only what exists at the
                read is on the list, so a resource deleted before it is missing, and the estimate is a lower bound;
                volumes, load balancers, floating IPs and traffic are not counted. The inventory is today's, so it
                would price past days again: `reprices = True` has the core write each whole day once
    set_limit   none: Hetzner has no spending limit (`limits = False`)

Mined from the control plane's cost watch (its `tools/cost_watch.py` `read_hetzner`, `hetzner_mtd` and
`hetzner_days`, at b01add45, and :376 and :1619-1624 at its retirement, `hetzner_facts_at`): the same resources and
prices, by day, each whole day written once. The control plane also adds the hours of the test boxes its
own ledger saw deleted this month; this connection has no such ledger.
"""
from __future__ import annotations

import calendar
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import Client, NotConnected, Transport
from mandately.adapters import needs

ADAPTER = "HetznerCostsSpend"
SETTINGS = ("budgets", "tokens")                # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("HCLOUD_TOKEN", setting="tokens", prefix="HCLOUD_TOKEN_"),)     # adapters/needs.py
API = "https://api.hetzner.cloud/v1"
TOKEN = "HCLOUD_TOKEN"
TOKEN_NAME = re.compile(r"^HCLOUD_TOKEN(_[A-Z0-9_]+)?$")   # only these variables go to Hetzner
PER_PAGE = 50
MAX_PAGES = 100


def _month(at: datetime) -> tuple[datetime, datetime]:
    first = at.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return first, first + timedelta(days=calendar.monthrange(first.year, first.month)[1])


def _at(text: object) -> datetime:
    at = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _hours(created: datetime, start: datetime, now: datetime) -> float:
    """Hours of [created, now) inside [start, now)."""
    return max((now - max(created, start)).total_seconds() / 3600, 0.0)


def _net(price: dict, key: str) -> float:
    return float((price.get(key) or {}).get("net") or 0)


def _location(thing: dict) -> str:
    return str((thing.get("location") or (thing.get("datacenter") or {}).get("location") or {}).get("name") or "")


UNLISTED_IP_HOURLY = 0.0008     # EUR net an hour for a primary IP the price list does not name


def estimate(pricing: dict, servers: list, ips: list, images: list, start: datetime, now: datetime) -> float:
    """What a project's resources cost in [start, now), the month so far: Hetzner bills by the hour, up to the
    monthly price."""
    days = calendar.monthrange(start.year, start.month)[1]
    cost = 0.0
    for s in servers:
        loc = _location(s)
        price = next((p for p in (s.get("server_type") or {}).get("prices") or [] if p.get("location") == loc), None)
        if price is None:
            raise RuntimeError(f"hetzner_costs: no price for the server {s.get('name')} in {loc or 'no location'}")
        cost += min(_hours(_at(s["created"]), start, now) * _net(price, "price_hourly"), _net(price, "price_monthly"))
    ip_prices = {(x.get("type"), y.get("location")): _net(y, "price_hourly")
                 for x in pricing.get("primary_ips") or [] for y in x.get("prices") or []}
    for ip in ips:
        hourly = ip_prices.get((ip.get("type"), _location(ip)))
        if hourly is None:      # a location the list does not name: the type's price elsewhere
            hourly = next((v for (kind, _), v in ip_prices.items() if kind == ip.get("type")), None)
        if hourly is None:      # a type the list leaves out (Hetzner lists no IPv6 primary IP): the control plane's
            hourly = UNLISTED_IP_HOURLY     # price for an unlisted IP, tools/cost_watch.py:1334 (STK-3281)
        cost += _hours(_at(ip["created"]), start, now) * hourly
    per_gb = float(((pricing.get("image") or {}).get("price_per_gb_month") or {}).get("net") or 0)
    for im in images:
        cost += float(im.get("image_size") or 0) * per_gb * _hours(_at(im["created"]), start, now) / (days * 24)
    return round(cost, 6)


class HetznerCostsSpend:
    name = "hetzner"
    limits = False                              # Hetzner has no spending limit
    period = "day"                              # a bill per UTC day, estimated
    reprices = True                             # today's inventory prices past days: each whole day is written once

    def __init__(self, budgets: Mapping[str, str] | None = None, tokens: Mapping[str, str] | None = None,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k
                                                       for b, k in budgets.items()):
            raise NotConnected("hetzner_costs: `budgets` maps each budget to the project whose cost it counts, like "
                               "{boxes: test-boxes}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("hetzner_costs: `budgets` names one project for two budgets. Give each budget a project "
                               "of its own, so each bill counts once")
        if tokens is None:
            if len(set(budgets.values())) > 1:
                raise NotConnected("hetzner_costs: `budgets` names more than one project, and a token is one "
                                   "project's. Name each project's token in `tokens`, like "
                                   "{test-boxes: HCLOUD_TOKEN_BOXES}")
            tokens = {p: TOKEN for p in budgets.values()}
        if not isinstance(tokens, Mapping) or not all(isinstance(p, str) and p and isinstance(v, str)
                                                      and TOKEN_NAME.match(v) for p, v in tokens.items()):
            raise NotConnected("hetzner_costs: `tokens` maps each project to the variable that holds its token, "
                               "HCLOUD_TOKEN or a name that starts HCLOUD_TOKEN_, like {test-boxes: HCLOUD_TOKEN_BOXES}")
        missing = sorted(set(budgets.values()) - set(tokens))
        if missing:
            raise NotConnected(f"hetzner_costs: `tokens` names no token for {missing[0]}, which `budgets` names")
        self.budgets, self.http = dict(budgets), {}
        for project, var in sorted(tokens.items()):
            if not env.get(var):
                raise NotConnected(f"hetzner_costs: no token for {project}. Set {var}, an API token of that Hetzner "
                                   "Cloud project; read-only is enough")
            self.http[project] = Client(API, {"Authorization": f"Bearer {env[var]}"}, transport)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        """Each project's estimate for each UTC day that starts inside [since, until), up to now, at today's
        inventory."""
        days = utc_days(since, min(until, self.clock()))
        if not days:
            return []
        out = []
        for project, http in sorted(self.http.items()):
            pricing = (http.get("/pricing") or {}).get("pricing") or {}
            currency = str(pricing.get("currency") or "")
            if not currency:
                raise RuntimeError(f"hetzner_costs: the price list of {project} names no currency")
            images = [im for kind in ("snapshot", "backup") for im in self._list(http, "/images", "images", kind)]
            listed = (pricing, self._list(http, "/servers", "servers"), self._list(http, "/primary_ips", "primary_ips"),
                      images)
            for lo, hi in days:
                first = _month(lo)[0]
                cost = estimate(*listed, first, hi) - (estimate(*listed, first, lo) if lo > first else 0.0)
                out.append(Bill(key=project, since=lo, until=hi, cost=round(max(cost, 0.0), 6), currency=currency))
        return sorted(out, key=lambda b: (b.since, b.key))

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("hetzner_costs: Hetzner has no spending limit")

    # --- the parts -----------------------------------------------------------------------------------------------
    @staticmethod
    def _list(http: Client, path: str, key: str, kind: str | None = None) -> list[dict]:
        """Every item of a list, page by page: Hetzner says the next page in `meta.pagination.next_page`."""
        out: list[dict] = []
        page: object = 1
        for _ in range(MAX_PAGES):
            body = http.get(path, {"type": kind, "page": page, "per_page": PER_PAGE}) or {}
            items = body.get(key) if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise RuntimeError(f"hetzner_costs: {path} answered with no {key}")
            out += [x for x in items if isinstance(x, dict)]
            page = ((body.get("meta") or {}).get("pagination") or {}).get("next_page")
            if not page:
                return out
        raise RuntimeError(f"hetzner_costs: {path} ran past {MAX_PAGES} pages")
