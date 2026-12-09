# SPDX-License-Identifier: Apache-2.0
"""An Azure subscription's bill: what the whole subscription cost each UTC day, by service and resource group, from
Cost Management (STK-3600).

Connection (`.mandately/connections.yml`, section `spend`, kind `azure_costs`; these keys):
    budgets     each budget and the id of the Azure subscription whose cost it counts, a GUID, such as {azure:
                00000000-0000-0000-0000-000000000000}: the subscription's cost each day is a `spend` row of the
                budget. A budget not in prices.yml `caps` is read and recorded, counted by no cap
    currency    optional: the currency the subscription is billed in, such as EUR; USD unless it says. A cost in
                another currency stops the read, never a bill in the wrong currency
    parts       optional: each part of the bill to keep beside it by name, and what it counts: the services whose
                name matches `services` (a regular expression, any case) in the resource group `resource_group`
                (any case), one or both, such as {azure_openai: {resource_group: acme-ai-rg, services:
                "openai|foundry|cognitive"}}. A name is lower case letters, digits and `_`
    streak      optional: a run of days the team counts, such as Microsoft for Startups' (at least `services` services
                each costing at least `min` a day, for `days` days in a row), as {services: 5, min: 1, days: 60}.
                Mandately reads nothing with it: it is the team's rule, kept with the connection, for a page that
                counts the run from the bills' parts
The token is a service principal's, as azure_openai's: AZURE_TENANT_ID, AZURE_CLIENT_ID and AZURE_CLIENT_SECRET, on the
machine and never in the repository. Its secret goes only to https://login.microsoftonline.com, for an access token that
goes only to https://management.azure.com. The principal needs Cost Management Reader on the subscription.

What it reads:
    usage       POST /subscriptions/{id}/providers/Microsoft.CostManagement/query for each subscription `budgets`
                names, ActualCost for the days read, `granularity: Daily`, grouped by ServiceName and
                ResourceGroupName, page by page (`nextLink`): one bill per subscription and UTC day, from the
                `UsageDate` column, every day of the read, so a day that cost nothing bills 0. Beside the cost, in
                the bill's `parts`: `<service>:<resource group>` for each service and group with a row that day (`?`
                for a name Cost Management leaves empty), and each part `parts` names (0 when nothing it counts cost
                anything). Cost Management lags the meters by hours, so a bill is a lower bound until the next day's
                read. A 429 is waited out
    set_limit   none: an Azure subscription has no spending limit that stops it, and an Azure budget only alerts
                (`limits = False`)

A sibling of azure_openai, not a setting on it: that kind's `budgets` name resources and this one's subscriptions, and
a team names each kind once, so a team may count its Azure OpenAI resource against one budget and the whole
subscription against another. The sign-in and the query are azure_openai's (`Azure`), never a second client.

Mined from the control plane's cost watch (its `tools/cost_watch.py` at its retirement): `read_azure` :1292-1316, the
same daily query grouped by ServiceName and ResourceGroupName, its `Cost`, `UsageDate`, `ServiceName`,
`ResourceGroupName` and `Currency` columns, and its 429s waited out; `fact_rows` :1628-1651, the day's cost
(`eur{azure}`) and each service and group's (`service_eur{<service>:<rg>}`); `azure_ai_service` :1708 with
`AZURE_AI_RG` and `AZURE_AI_SERVICES` :544-545, the Azure OpenAI part (`ai_outside_eur{azure_openai}`), here a row of
`parts`; and `AZURE_NEED`, `AZURE_DAYS` and `AZURE_MIN` :1017, which `azure_streak` :1020 counts with
(`streak_*{azure}`), here `streak`. Not ported: its window of AZURE_DAYS + 10 days read again each day. The control
plane kept no days, so each read had to reach the whole streak; the ledger keeps each day's bill once read, the first
read reaches back to prices.yml `backfill_from`, and later reads start on the month's first day (core.spend).
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Callable, Mapping

from mandately.adapters.azure_openai import GUID, Azure, _usage_day
from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import NotConnected, Transport
from mandately.adapters import needs

ADAPTER = "AzureCostsSpend"
SETTINGS = ("budgets", "currency", "parts", "streak")     # connections.yml's keys for the source; never a secret
NEEDS = tuple(needs.Variable(k) for k in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"))
GROUPING = ("ServiceName", "ResourceGroupName")
PART = re.compile(r"^[a-z0-9_]+$")
STREAK = {"services": int, "min": (int, float), "days": int}


def _parts(parts: object) -> dict[str, tuple[str | None, re.Pattern | None]]:
    """`parts` as {name: (resource group in lower case or None, services pattern or None)}; NotConnected when it is not
    one."""
    shape = ("azure_costs: `parts` names each part and what it counts, like {azure_openai: {resource_group: "
             "acme-ai-rg, services: openai}}")
    if parts is None:
        return {}
    if not isinstance(parts, Mapping):
        raise NotConnected(shape)
    out = {}
    for name, spec in parts.items():
        if not isinstance(name, str) or not PART.match(name):
            raise NotConnected(f"azure_costs: the part {name} needs a name of lower case letters, digits and _")
        if not isinstance(spec, Mapping) or not spec or set(spec) - {"resource_group", "services"} \
                or not all(isinstance(v, str) and v for v in spec.values()):
            raise NotConnected(shape)
        try:
            services = re.compile(spec["services"], re.I) if "services" in spec else None
        except re.error as e:
            raise NotConnected(f"azure_costs: the part {name} has `services` that is not a regular expression: "
                               f"{e}") from e
        out[name] = (spec["resource_group"].lower() if "resource_group" in spec else None, services)
    return out


def _streak(streak: object) -> dict | None:
    if streak is None:
        return None
    if not isinstance(streak, Mapping) or set(streak) != set(STREAK) or any(
            isinstance(streak[k], bool) or not isinstance(streak[k], t) or streak[k] < (0 if k == "min" else 1)
            for k, t in STREAK.items()):
        raise NotConnected("azure_costs: `streak` is the services, the least each costs a day and the days in a row, "
                           "like {services: 5, min: 1, days: 60}")
    return {k: streak[k] for k in STREAK}


class AzureCostsSpend(Azure):
    name = "azure_costs"
    limits = False                              # no spending limit Mandately may set
    period = "day"                              # a bill per UTC day: Cost Management's daily rows

    def __init__(self, budgets: Mapping[str, str] | None = None, currency: str = "USD",
                 parts: Mapping[str, Mapping[str, str]] | None = None, streak: Mapping[str, float] | None = None,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str)
                                                       and GUID.match(k) for b, k in budgets.items()):
            raise NotConnected("azure_costs: `budgets` maps each budget to the id of its Azure subscription, a GUID, "
                               "like {azure: 00000000-0000-0000-0000-000000000000}")
        if len({k.lower() for k in budgets.values()}) != len(budgets):
            raise NotConnected("azure_costs: `budgets` names one subscription for two budgets. Give each budget a "
                               "subscription of its own, so each bill counts once")
        self.budgets, self.parts, self.streak = dict(budgets), _parts(parts), _streak(streak)
        self._sign_in(currency, transport, env, clock)

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        days = utc_days(since, min(until, self.clock()))
        if not days:
            return []
        out = []
        for key in sorted(set(self.budgets.values())):
            cost: dict[str, dict[str, float]] = {f"{lo:%Y-%m-%d}": {} for lo, _ in days}
            for row in self._query(key.lower(), days[0][0], days[-1][1], GROUPING):
                on = cost.get(_usage_day(row["UsageDate"]))
                if on is None:
                    continue                    # a day outside the read
                svc, group = str(row["ServiceName"] or ""), str(row["ResourceGroupName"] or "")
                amount = float(row["Cost"] or 0)
                part = f"{svc or '?'}:{group or '?'}"
                on[part] = on.get(part, 0.0) + amount
                for name, (rg, services) in self.parts.items():
                    if (rg is None or group.lower() == rg) and (services is None or services.search(svc)):
                        on[name] = on.get(name, 0.0) + amount
            for lo, hi in days:
                on = cost[f"{lo:%Y-%m-%d}"]
                total = sum(v for k, v in on.items() if ":" in k)
                parts = {**{name: 0.0 for name in self.parts}, **{k: round(v, 6) for k, v in on.items()}}
                out.append(Bill(key=key, since=lo, until=hi, cost=round(max(total, 0.0), 6), currency=self.currency,
                                parts=parts))
        return sorted(out, key=lambda b: (b.since, b.key))

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("azure_costs: an Azure subscription has no spending limit that stops it, and an "
                                  "Azure budget only alerts")
