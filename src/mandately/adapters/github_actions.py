# SPDX-License-Identifier: Apache-2.0
"""GitHub Actions' bill: what each organization's Actions cost each UTC day, as GitHub bills it, from GitHub's billing
usage (STK-3008; by day since STK-3597).

Connection (`.mandately/connections.yml`, section `spend`, kind `github_actions`; these keys):
    budgets     each budget and the organization whose Actions bill it counts, such as {ci: acme}: the organization's
                Actions spend each day is a `spend` row of the budget. A budget not in prices.yml `caps` is read and
                recorded, counted by no cap
The token is GITHUB_TOKEN, else GH_TOKEN, with GITHUB_API_URL beside it (else https://api.github.com), on the machine
and never in the repository. It needs the organization's billing read: an owner's or billing manager's token, or a
fine-grained one with the organization's Administration permission (read).

What it reads:
    usage       GET /organizations/{org}/settings/billing/usage?year=&month=, one request per organization and month
                the read reaches: the Actions items (minutes and storage) dated on each UTC day, their `netAmount`
                summed, in US dollars. That is what GitHub bills after the plan's free minutes, so a day inside them
                bills 0. Beside it, in the bill's `parts`: `gross`, the items' `grossAmount` before the free minutes,
                and `minutes`, the Minutes items' quantity. Today's bill is the day so far; the next read of a day
                gives its amount again, never a second bill
    set_limit   none: GitHub's spending limit is set on GitHub by a person (`limits = False`)

Mined from the control plane's cost watch (its `tools/cost_watch.py` `read_github`, `github_month` and `github_days`,
at b01add45 and :1203-1226 at its retirement): the same endpoint and the same items, the Actions product only, by day
with the minutes and the gross the control plane wrote as facts (its header, :44-77).
"""
from __future__ import annotations

import calendar
import os
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import Client, NotConnected, Transport
from mandately.adapters import needs

ADAPTER = "GitHubActionsSpend"
SETTINGS = ("budgets",)                         # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("GITHUB_TOKEN", also=("GH_TOKEN",)), needs.Variable("GITHUB_API_URL", required=False))
API = "https://api.github.com"
CURRENCY = "USD"                                # GitHub bills in US dollars
PRODUCT = "actions"                             # the billing items counted: Actions minutes and storage
MINUTES = "minutes"                             # the unit of the items whose quantity is Actions minutes


def _month(at: datetime) -> tuple[datetime, datetime]:
    first = at.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return first, first + timedelta(days=calendar.monthrange(first.year, first.month)[1])


def _when(item: dict) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(item.get("date") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


class GitHubActionsSpend:
    name = "github-actions"
    limits = False                              # no spending limit Mandately may set
    period = "day"                              # a bill per UTC day

    def __init__(self, budgets: Mapping[str, str] | None = None, transport: Transport | None = None,
                 env: Mapping[str, str] | None = None, clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k
                                                       for b, k in budgets.items()):
            raise NotConnected("github_actions: `budgets` maps each budget to the organization whose Actions bill it "
                               "counts, like {ci: acme}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("github_actions: `budgets` names one organization for two budgets. Give each budget "
                               "an organization of its own, so each bill counts once")
        token = env.get("GITHUB_TOKEN") or env.get("GH_TOKEN")
        if not token:
            raise NotConnected("github_actions: no token. Set GITHUB_TOKEN, a token that may read the organization's "
                               "billing, with GITHUB_API_URL beside it for GitHub Enterprise")
        self.budgets = dict(budgets)
        self.http = Client((env.get("GITHUB_API_URL") or API).rstrip("/"),
                           {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                            "X-GitHub-Api-Version": "2022-11-28"}, transport)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        """Each named organization's bill for each UTC day that starts inside [since, until), up to now."""
        days = utc_days(since, min(until, self.clock()))
        if not days:
            return []
        months = sorted({_month(lo)[0] for lo, _ in days})
        out = []
        for org in sorted(set(self.budgets.values())):
            items = [it for first in months for it in self._items(org, first)]
            for lo, hi in days:
                net, gross, minutes = self._sums(items, lo, hi)
                out.append(Bill(key=org, since=lo, until=hi, cost=net, currency=CURRENCY,
                                parts={"gross": gross, "minutes": minutes}))
        return sorted(out, key=lambda b: (b.since, b.key))

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("github_actions: GitHub's spending limit is set on GitHub, by a person")

    # --- the parts -----------------------------------------------------------------------------------------------
    def _items(self, org: str, first: datetime) -> list[dict]:
        """The organization's billing usage items of the UTC month that starts at `first`: one request."""
        body = self.http.get(f"/organizations/{urllib.parse.quote(org, safe='')}/settings/billing/usage",
                             {"year": first.year, "month": first.month})
        items = body.get("usageItems") if isinstance(body, dict) else None
        if not isinstance(items, list):
            raise RuntimeError(f"github_actions: the billing usage of {org} answered with no usage items")
        return [it for it in items if isinstance(it, dict)]

    @staticmethod
    def _sums(items: list[dict], lo: datetime, hi: datetime) -> tuple[float, float, float]:
        """The Actions items dated in [lo, hi): their net and gross amounts and the Minutes items' quantity
        (the control plane's `github_days`)."""
        net = gross = minutes = 0.0
        for it in items:
            at = _when(it)
            if at is None or str(it.get("product") or "").lower() != PRODUCT or not lo <= at < hi:
                continue
            net += float(it.get("netAmount") or 0)
            gross += float(it.get("grossAmount") or 0)
            if str(it.get("unitType") or "").lower() == MINUTES:
                minutes += float(it.get("quantity") or 0)
        return round(net, 6), round(gross, 6), round(minutes, 6)
