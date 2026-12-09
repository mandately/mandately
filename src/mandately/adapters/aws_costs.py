# SPDX-License-Identifier: Apache-2.0
"""AWS's bill: what each account cost each UTC day, from Cost Explorer, in ONE request a read (STK-3008; by day since
STK-3597).

Connection (`.mandately/connections.yml`, section `spend`, kind `aws_costs`; these keys):
    budgets     each budget and the 12-digit AWS account whose cost it counts, such as {aws: "123456789012"}: the
                account's cost each day is a `spend` row of the budget. A budget not in prices.yml `caps` is read and
                recorded, counted by no cap
    count       `billed` (unless you say): what the account is billed, after its credits and refunds, as the control
                plane counts AWS (`aws_months` `billed`): a month that credits pay for costs 0. `usage`: the cost
                before credits and refunds, for a budget that should see what the credits pay for too
    max_requests_month
                optional: the Cost Explorer requests a UTC month may make, such as 60 (none unless you say)
The keys are AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY (and AWS_SESSION_TOKEN with temporary ones), on the machine and
never in the repository, sent only to Cost Explorer (https://ce.us-east-1.amazonaws.com), signed with Signature
Version 4. They need `ce:GetCostAndUsage`, and nothing else.

What it reads:
    usage       Cost Explorer GetCostAndUsage, daily, UnblendedCost, grouped by record type and linked account: each
                account's cost each UTC day, every record type summed (`count: billed`), or without the `Credit` and
                `Refund` ones (`count: usage`), never below 0. Beside it, in the bill's `parts`: `usage` and `billed`,
                both. When `budgets` names one account, the request is filtered to it and grouped by record type and
                service instead (Cost Explorer groups by two keys at most), so `parts` also has `bedrock`, the usage of
                the Amazon Bedrock services (BEDROCK), as the control plane counted it for its one account. ONE request
                covers every day and account of the read: each request costs $0.01, and a second page
                (NextPageToken) is a failed read, never a second request. A client makes
                at most CE_MAX_DAY requests a UTC day, and `max_requests_month` a UTC month, whatever calls it;
                Mandately reads once a day. It counts them in `requests`, by UTC day and month, which core.spend
                keeps on the ledger between reads, so a restart starts no count again
    set_limit   none: an AWS account has no spending limit that stops it (`limits = False`)

Mined from the control plane's cost watch (its `tools/cost_watch.py` `read_aws`, `aws_months`, `aws_days`,
`aws_line`, `ce_allowed` and `ce_count`, at b01add45, and :294-330 and :1274-1289 at its retirement): the same daily
request, the same record types, billed as it counts it, the Bedrock part (`BEDROCK`), the one-request rule, its day
cap and its month cap (`CE_MAX_MONTH`).
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import Client, NotConnected, Transport, urllib_transport
from mandately.adapters import needs

ADAPTER = "AwsCostsSpend"
SETTINGS = ("budgets", "count", "max_requests_month")    # connections.yml's keys for the source; never a key
NEEDS = (needs.Variable("AWS_ACCESS_KEY_ID"), needs.Variable("AWS_SECRET_ACCESS_KEY"),
         needs.Variable("AWS_SESSION_TOKEN", required=False))     # adapters/needs.py
API = "https://ce.us-east-1.amazonaws.com"      # Cost Explorer has one endpoint, in us-east-1
REGION, SERVICE = "us-east-1", "ce"
TARGET = "AWSInsightsIndexService.GetCostAndUsage"
CE_MAX_DAY = 4                                  # requests a UTC day, at $0.01 each (the control plane's cap)
NOT_USAGE = ("Credit", "Refund")                # record types that are not usage
COUNTS = ("billed", "usage")                    # what a bill counts: after credits and refunds, or before
ACCOUNT = re.compile(r"^\d{12}$")
BEDROCK = re.compile(r"bedrock", re.I)          # Cost Explorer's Bedrock services: "Amazon Bedrock" and each
                                                # "(Amazon Bedrock Edition)" model (the control plane's BEDROCK)


def sign(method: str, url: str, headers: dict, body: bytes, key: str, secret: str, at: datetime,
         session: str | None = None, region: str = REGION, service: str = SERVICE) -> dict:
    """`headers` with AWS Signature Version 4 added (X-Amz-Date, X-Amz-Security-Token when `session`, Authorization):
    every header given is signed, with the host."""
    u = urllib.parse.urlsplit(url)
    stamp, day = at.strftime("%Y%m%dT%H%M%SZ"), at.strftime("%Y%m%d")
    out = {**headers, "X-Amz-Date": stamp, **({"X-Amz-Security-Token": session} if session else {})}
    signed = {k.lower(): " ".join(str(v).strip().split()) for k, v in {**out, "Host": u.netloc}.items()}
    names = sorted(signed)
    query = "&".join(sorted(f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}"
                            for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True)))
    request = "\n".join([method, urllib.parse.quote(u.path or "/", safe="/-_.~"), query,
                         "".join(f"{n}:{signed[n]}\n" for n in names), ";".join(names),
                         hashlib.sha256(body or b"").hexdigest()])
    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(request.encode()).hexdigest()])
    k = f"AWS4{secret}".encode()
    for part in (day, region, service, "aws4_request"):
        k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    out["Authorization"] = (f"AWS4-HMAC-SHA256 Credential={key}/{scope}, SignedHeaders={';'.join(names)}, "
                            f"Signature={signature}")
    return out


class AwsCostsSpend:
    name = "aws"
    limits = False                              # no spending limit Mandately may set
    period = "day"                              # a bill per UTC day

    def __init__(self, budgets: Mapping[str, str] | None = None, count: str = "billed",
                 max_requests_month: int | None = None, transport: Transport | None = None,
                 env: Mapping[str, str] | None = None, clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        budgets = {} if budgets is None else budgets
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str)
                                                       and ACCOUNT.match(k) for b, k in budgets.items()):
            raise NotConnected("aws_costs: `budgets` maps each budget to the 12-digit AWS account whose cost it counts, "
                               "in quotes, like {aws: \"123456789012\"}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("aws_costs: `budgets` names one account for two budgets. Give each budget an account of "
                               "its own, so each bill counts once")
        if count not in COUNTS:
            raise NotConnected("aws_costs: `count` is billed (what the account is billed, after credits and refunds) "
                               "or usage (the cost before them)")
        if max_requests_month is not None and (isinstance(max_requests_month, bool)
                                               or not isinstance(max_requests_month, int) or max_requests_month <= 0):
            raise NotConnected("aws_costs: `max_requests_month` is the Cost Explorer requests a UTC month may make, a "
                               "whole number above 0, such as 60")
        key, secret = env.get("AWS_ACCESS_KEY_ID"), env.get("AWS_SECRET_ACCESS_KEY")
        if not key or not secret:
            raise NotConnected("aws_costs: no AWS key. Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, for a user or "
                               "role that may call ce:GetCostAndUsage")
        self.budgets, self.count, self.max_month = dict(budgets), count, max_requests_month
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        session, send = env.get("AWS_SESSION_TOKEN") or None, transport or urllib_transport

        def signed(method: str, url: str, headers: dict, body: bytes | None) -> tuple:
            headers = {k: v for k, v in headers.items() if k.lower() != "authorization"}
            headers.update({"Content-Type": "application/x-amz-json-1.1", "X-Amz-Target": TARGET})
            return send(method, url, sign(method, url, headers, body or b"", key, secret, self.clock(), session), body)

        self.http = Client(API, {}, signed)
        self.requests: dict[str, int] = {}      # requests made, by UTC day (YYYY-MM-DD) and month (YYYY-MM)

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        """Each account's bill for each UTC day that starts inside [since, until), up to now: every account the read
        gives, and each named one, 0 when it cost nothing."""
        now = self.clock()
        end = min(until, now).astimezone(timezone.utc)
        days = utc_days(since, end)
        if not days:
            return []
        stop = end.date() + timedelta(days=1) if end.time() != datetime.min.time() else end.date()  # End is exclusive
        day = f"{now.astimezone(timezone.utc):%Y-%m-%d}"
        month = day[:7]
        if self.requests.get(day, 0) >= CE_MAX_DAY:
            raise RuntimeError(f"aws_costs: {CE_MAX_DAY} Cost Explorer requests today already, at $0.01 each: no more "
                               "until tomorrow (UTC)")
        if self.max_month is not None and self.requests.get(month, 0) >= self.max_month:
            raise RuntimeError(f"aws_costs: {self.max_month} Cost Explorer requests this month already, at $0.01 each "
                               "(`max_requests_month`): no more until next month (UTC)")
        self.requests = {day: self.requests.get(day, 0) + 1, month: self.requests.get(month, 0) + 1}
        named = sorted(set(self.budgets.values()))
        one = named[0] if len(named) == 1 else None     # one account: filtered to it, by service for Bedrock's part
        request = {"TimePeriod": {"Start": f"{days[0][0]:%Y-%m-%d}", "End": stop.isoformat()}, "Granularity": "DAILY",
                   "Metrics": ["UnblendedCost"],
                   "GroupBy": [{"Type": "DIMENSION", "Key": "RECORD_TYPE"},
                               {"Type": "DIMENSION", "Key": "SERVICE" if one else "LINKED_ACCOUNT"}]}
        if one:
            request["Filter"] = {"Dimensions": {"Key": "LINKED_ACCOUNT", "Values": [one]}}
        body = self.http.send("POST", "/", request)
        body = body if isinstance(body, dict) else {}
        if body.get("NextPageToken"):
            raise RuntimeError("aws_costs: Cost Explorer answered with a second page (NextPageToken): nothing was "
                               "used, since another request would cost again")
        sums: dict[tuple[str, str], dict[str, float]] = {}    # (day, account) -> usage, billed, bedrock
        units: set[str] = set()
        for r in body.get("ResultsByTime") or []:
            start = str(r["TimePeriod"]["Start"])[:10]
            for g in r.get("Groups") or []:
                kind, other = (list(g.get("Keys") or []) + ["", ""])[:2]
                cost = g["Metrics"]["UnblendedCost"]
                units.add(str(cost.get("Unit") or ""))
                got = sums.setdefault((start, one or other), {"usage": 0.0, "billed": 0.0, "bedrock": 0.0})
                v = float(cost["Amount"])
                got["billed"] += v
                if kind not in NOT_USAGE:
                    got["usage"] += v
                    if one and BEDROCK.search(other):
                        got["bedrock"] += v
        if len(units) > 1:
            raise RuntimeError(f"aws_costs: Cost Explorer answered in {', '.join(sorted(units))}: one currency only")
        unit = units.pop() if units else "USD"
        out = []
        for lo, hi in days:
            d = f"{lo:%Y-%m-%d}"
            for account in sorted({a for (x, a) in sums if x == d} | set(named)):
                got = sums.get((d, account), {"usage": 0.0, "billed": 0.0, "bedrock": 0.0})
                parts = {"usage": round(got["usage"], 6), "billed": round(got["billed"], 6)}
                if one:
                    parts["bedrock"] = round(got["bedrock"], 6)
                out.append(Bill(key=account, since=lo, until=hi, cost=round(max(got[self.count], 0.0), 6),
                                currency=unit, parts=parts))
        return out

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("aws_costs: an AWS account has no spending limit that stops it")
