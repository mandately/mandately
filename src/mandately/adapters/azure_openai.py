# SPDX-License-Identifier: Apache-2.0
"""Azure OpenAI's bill: what each Azure OpenAI (Azure AI services) resource of one subscription cost each UTC day,
from Cost Management (STK-3011; by day since STK-3597).

Connection (`.mandately/connections.yml`, section `spend`, kind `azure_openai`; these keys):
    budgets         each budget and the name of the Azure OpenAI resource whose cost it counts, such as {agents:
                    acme-openai}. A budget not in prices.yml `caps` is read and recorded, counted by no cap
    subscription    the subscription's id, a GUID: where the resources and their costs are read
    currency        optional: the currency the subscription is billed in, such as EUR; USD unless it says. A cost in
                    another currency stops the read, never a bill in the wrong currency
The token is a service principal's: AZURE_TENANT_ID, AZURE_CLIENT_ID and AZURE_CLIENT_SECRET, on the machine and
never in the repository. Its secret goes only to https://login.microsoftonline.com, for an access token that goes only
to https://management.azure.com. The principal needs Reader on the subscription (Cost Management Reader and Reader on
the resources is enough).

What it reads:
    usage       GET /subscriptions/{id}/providers/Microsoft.CognitiveServices/accounts: every resource, so one that
                cost nothing bills 0. Then POST /subscriptions/{id}/providers/Microsoft.CostManagement/query, ActualCost
                for the days read, `granularity: Daily`, grouped by ResourceId and filtered to
                microsoft.cognitiveservices/accounts, page by page (`nextLink`): one bill per resource and day, from
                the `UsageDate` column. Cost Management lags the meters by hours, so a bill is a lower bound until the
                next day's read. Cost Management limits its queries: a 429 is waited out
    set_limit   none: an Azure subscription has no spending limit that stops a resource, and an Azure budget only
                alerts (`limits = False`). A budget past its cap shows on `mand health` and asks the owner

Mined from the control plane's cost watch (its `tools/cost_watch.py` `read_azure` and `azure_ai`, :1292 at its
retirement): the same daily query, its `Cost`, `UsageDate` and `Currency` columns, and its 429s waited out. Its sign-in
and its query (`Azure`) are shared with azure_costs, the whole subscription's bill by service and resource group
(STK-3600).

A resource is named by its name. Two resources of one name, in two resource groups, are told apart by the group
(`name#group`), and a budget that names such a name is refused until each has a name of its own.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import Client, HttpError, NotConnected, Transport, urllib_transport
from mandately.adapters import needs

ADAPTER = "AzureOpenAISpend"
SETTINGS = ("budgets", "subscription", "currency")     # connections.yml's keys for the source; never a secret
NEEDS = tuple(needs.Variable(k) for k in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"))
LOGIN = "https://login.microsoftonline.com"
API = "https://management.azure.com"
SCOPE = "https://management.azure.com/.default"
COST_VERSION = "2023-03-01"                     # Microsoft.CostManagement/query
ACCOUNTS_VERSION = "2023-05-01"                 # Microsoft.CognitiveServices/accounts
RESOURCE_TYPE = "microsoft.cognitiveservices/accounts"
GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
MAX_PAGES = 50
RETRY_AFTER = 30                                # seconds more to wait after each 429 in a row (cost_watch.py :1310)


def _stamp(at: datetime) -> str:
    return f"{at.astimezone(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"


def _usage_day(v: object) -> str:
    """Cost Management's `UsageDate` (20261105, a number) as 2026-11-05."""
    text = str(int(v)) if isinstance(v, (int, float)) else str(v)
    return f"{text[:4]}-{text[4:6]}-{text[6:8]}" if re.fullmatch(r"\d{8}", text) else text[:10]


def _group(resource_id: str) -> str:
    """The resource group of an Azure resource id, lower case as Cost Management gives it."""
    parts = resource_id.lower().split("/")
    return parts[parts.index("resourcegroups") + 1] if "resourcegroups" in parts[:-1] else ""


class Azure:
    """What every Azure spend connection shares (azure_openai, azure_costs): the service principal's sign-in and Cost
    Management's daily query, page by page, in the connection's currency. One Azure client, never a second."""
    name = ""

    def _sign_in(self, currency: str, transport: Transport | None, env: Mapping[str, str] | None,
                 clock: Callable[[], datetime] | None) -> None:
        env = os.environ if env is None else env
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise NotConnected(f"{self.name}: `currency` is the currency your subscription is billed in, such as EUR")
        tenant, client, secret = (env.get(k) for k in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"))
        if not tenant or not client or not secret:
            raise NotConnected(f"{self.name}: no service principal. Set AZURE_TENANT_ID, AZURE_CLIENT_ID and "
                               "AZURE_CLIENT_SECRET, for a principal with Reader on the subscription")
        if not re.fullmatch(r"[A-Za-z0-9.-]+", tenant):
            raise NotConnected(f"{self.name}: AZURE_TENANT_ID is your tenant's id or domain")
        self.currency = currency
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.transport = transport or urllib_transport
        self._login = (f"{LOGIN}/{tenant}/oauth2/v2.0/token", client, secret)
        self._token: tuple[str, float] | None = None    # (access token, when it expires, epoch seconds)
        self.http = Client(API, {}, self._waited)
        self.http.auth = self._access
        self._limited = 0                               # 429s in a row, for the next wait

    def _waited(self, method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, dict, bytes]:
        """The transport, with Cost Management's 429 given the wait the client keeps to: the longest of its own
        `x-ms-ratelimit-...-retry-after` headers, else 30 seconds more each time, as the control plane's read_azure
        waited (cost_watch.py :1303-1310), never the client's short backoff, which the query limit outlasts."""
        status, rh, raw = self.transport(method, url, headers, body)
        if status != 429:
            self._limited = 0
            return status, rh, raw
        self._limited += 1
        if not rh.get("retry-after"):
            said = [float(v) for k, v in rh.items() if k.startswith("x-ms-ratelimit-") and k.endswith("-retry-after")
                    and re.fullmatch(r"\d+(\.\d+)?", str(v))]
            rh = {**rh, "retry-after": str(max(said) if said else RETRY_AFTER * self._limited)}
        return status, rh, raw

    def _access(self) -> str:
        """An access token for management.azure.com, from the client credentials; kept until a minute before it ends."""
        now = time.time()
        if self._token is not None and self._token[1] - 60 > now:
            return self._token[0]
        url, client, secret = self._login
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": client,
                                       "client_secret": secret, "scope": SCOPE}).encode()
        status, _, raw = self.transport("POST", url, {"Content-Type": "application/x-www-form-urlencoded",
                                                      "Accept": "application/json", "User-Agent": "mandately"}, body)
        if not 200 <= status < 300:
            raise HttpError("POST", url, status, b"")     # the answer may echo the request: never in a message
        got = json.loads(raw)
        self._token = (str(got["access_token"]), now + float(got.get("expires_in") or 3600))
        return self._token[0]

    def _query(self, subscription: str, first: datetime, end: datetime, grouping: tuple[str, ...],
               where: dict | None = None) -> list[dict]:
        """Cost Management's ActualCost for [first, end), daily, grouped by the dimensions `grouping` names and
        filtered by `where`: each row as {column: value}, every page (`nextLink`), each in the connection's currency.
        A 429 is waited out by the client (adapters/http.py), as the control plane's read_azure waited it out."""
        dataset = {"granularity": "Daily", "aggregation": {"cost": {"name": "Cost", "function": "Sum"}},
                   "grouping": [{"type": "Dimension", "name": g} for g in grouping]}
        if where:
            dataset["filter"] = where
        query = {"type": "ActualCost", "timeframe": "Custom", "timePeriod": {"from": _stamp(first), "to": _stamp(end)},
                 "dataset": dataset}
        url = self.http.url(f"/subscriptions/{subscription}/providers/Microsoft.CostManagement/query",
                            {"api-version": COST_VERSION})
        need = {"Cost", "UsageDate", "Currency", *grouping}
        out = []
        for _ in range(MAX_PAGES):
            body = self.http.request(url, "POST", query)[0] or {}      # a query, not a write: retried on a 5xx
            props = body.get("properties") or {}
            cols = [str(c.get("name")) for c in props.get("columns") or []]
            if props.get("rows") and not need <= set(cols):
                raise RuntimeError(f"{self.name}: Cost Management answered without its columns: {', '.join(cols)}")
            for r in props.get("rows") or []:
                row = dict(zip(cols, r))
                if row["Currency"] != self.currency:
                    raise RuntimeError(f"{self.name}: Cost Management bills in {row['Currency']}, and the connection "
                                       f"says {self.currency}: set `currency: {row['Currency']}`")
                out.append(row)
            url = props.get("nextLink")
            if not url:
                return out
        raise RuntimeError(f"{self.name}: the cost query ran past {MAX_PAGES} pages")


class AzureOpenAISpend(Azure):
    name = "azure_openai"
    limits = False                              # no spending limit Mandately may set
    period = "day"                              # a bill per UTC day: Cost Management's daily rows

    def __init__(self, budgets: Mapping[str, str] | None = None, subscription: str | None = None,
                 currency: str = "USD", transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k
                                                       for b, k in budgets.items()):
            raise NotConnected("azure_openai: `budgets` maps each budget to the name of its Azure OpenAI resource, "
                               "like {agents: acme-openai}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("azure_openai: `budgets` names one resource for two budgets. Give each budget a "
                               "resource of its own, so each bill counts once")
        if not isinstance(subscription, str) or not GUID.match(subscription):
            raise NotConnected("azure_openai: `subscription` is the id of your Azure subscription, a GUID like "
                               "00000000-0000-0000-0000-000000000000")
        self.budgets, self.subscription = dict(budgets), subscription.lower()
        self._sign_in(currency, transport, env, clock)

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        days = utc_days(since, min(until, self.clock()))
        if not days:
            return []
        names = self._names(self._accounts())
        by_id = {rid: word for word, rid in names.items()}
        for budget, res in self.budgets.items():
            if res not in names and any(word.startswith(f"{res}#") for word in names):
                raise ValueError(f"azure_openai: more than one resource is called {res}, which the {budget} budget "
                                 "names. Give each resource a name of its own")
        cost: dict[str, dict[str, float]] = {f"{lo:%Y-%m-%d}": {word: 0.0 for word in names} for lo, _ in days}
        for day, rid, amount in self._costs(days[0][0], days[-1][1]):
            on = cost.get(day)
            if on is None:
                continue                        # a day outside the read
            word = by_id.get(rid) or rid.rsplit("/", 1)[-1] + f"#{_group(rid)}"   # since deleted: by its group
            on[word] = on.get(word, 0.0) + amount
        out = [Bill(key=word, since=lo, until=hi, cost=round(max(c, 0.0), 6), currency=self.currency)
               for lo, hi in days for word, c in cost[f"{lo:%Y-%m-%d}"].items()]
        return sorted(out, key=lambda b: (b.since, b.key))

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("azure_openai: an Azure subscription has no spending limit that stops a resource, "
                                  "and an Azure budget only alerts")

    # --- the parts -----------------------------------------------------------------------------------------------
    def _accounts(self) -> list[dict]:
        """Every Azure OpenAI or Azure AI services resource in the subscription: the list pages by `nextLink`."""
        url = self.http.url(f"/subscriptions/{self.subscription}/providers/Microsoft.CognitiveServices/accounts",
                            {"api-version": ACCOUNTS_VERSION})
        out: dict[str, dict] = {}
        for _ in range(MAX_PAGES):
            body = self.http.request(url)[0] or {}
            out.update((str(a["id"]).lower(), a) for a in body.get("value") or []
                       if isinstance(a, dict) and a.get("id"))
            url = body.get("nextLink")
            if not url:
                return list(out.values())
        raise RuntimeError(f"azure_openai: the resource list ran past {MAX_PAGES} pages")

    def _costs(self, first: datetime, end: datetime) -> list[tuple[str, str, float]]:
        """[(day as YYYY-MM-DD, resource id, cost)] for [first, end), every page, in the connection's currency."""
        rows = self._query(self.subscription, first, end, ("ResourceId",),
                           {"dimensions": {"name": "ResourceType", "operator": "In", "values": [RESOURCE_TYPE]}})
        return [(_usage_day(r["UsageDate"]), str(r["ResourceId"]).lower(), float(r["Cost"] or 0)) for r in rows]

    @staticmethod
    def _names(accounts: list[dict]) -> dict[str, str]:
        """Each resource's id (lower case) by the word a bill names it with: its name, or `name#group` when two share
        it."""
        count: dict[str, int] = {}
        for a in accounts:
            count[str(a.get("name") or "")] = count.get(str(a.get("name") or ""), 0) + 1
        out = {}
        for a in accounts:
            name, rid = str(a.get("name") or ""), str(a["id"]).lower()
            out[name if name and count[name] == 1 else f"{name}#{_group(rid)}"] = rid
        return out
