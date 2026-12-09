# SPDX-License-Identifier: Apache-2.0
"""Google Cloud's bill: what each group of Google Cloud services cost each UTC day, from the Cloud Billing export to
BigQuery (STK-3599).

Connection (`.mandately/connections.yml`, section `spend`, kind `gcp_costs`; these keys):
    table       the export's table, `project.dataset.gcp_billing_export_v1_<billing account>`: the standard usage cost
                export, which Cloud Billing writes into a BigQuery dataset of yours once you turn it on
    services    optional: each key of your own and a regular expression of the services it counts, by their names in
                the export (`service.description`), case ignored, such as {gemini: "gemini|generative language|vertex
                ai"}. A line goes to the first key whose expression it matches; every other line bills as
                `google_cloud`. Without it, the whole bill is `google_cloud`
    budgets     each budget and the key whose cost it counts: one of `services`, or google_cloud. A budget not in
                prices.yml `caps` is read and recorded, counted by no cap
    currency    optional: the currency the billing account is billed in, such as EUR; USD unless it says. A cost in
                another currency stops the read, never a bill in the wrong currency
The credential is a service account's key file, a JSON file whose path GCP_BILLING_CREDENTIALS names (else
~/.config/mandately/gcp-billing.json), on the machine and never in the repository, readable by its owner only. Its
private key signs a token request that goes only to https://oauth2.googleapis.com, for an access token, scoped to read
BigQuery, that goes only to https://bigquery.googleapis.com. The account needs BigQuery Data Viewer on the export's
dataset and BigQuery Job User on its own project, where the query runs and is billed.

What it reads:
    usage       ONE query a read (POST /bigquery/v2/projects/{its project}/queries, standard SQL): each usage day
                (`usage_start_time`, UTC), service and currency of the days read, its cost and its credits. A key's
                bill for a day is the cost of its services' lines after their credits (the export's credits are
                negative), never below 0; beside it, in `parts`, `gross`, the cost before credits. Every key bills
                every day, 0 when it cost nothing. A query that does not finish in 60 s is a failed read, tried again
                on the next day's pass. BigQuery bills a query by the bytes it scans (the free tier is 1 TiB a month)
    set_limit   none: a Cloud Billing budget only alerts, and nothing Mandately may set stops a service
                (`limits = False`). A budget past its cap shows on `mand health` and asks the owner

Mined from the control plane's cost watch (its `tools/cost_watch.py` `read_gcp_bill` :1506, `gcp_sql` :1494,
`gcp_bill` :734, `GEMINI_SERVICES` :518 and `AI_PROVIDERS` :505 at its retirement): the same export, the same net of
credits, the services that are Gemini's by a regular expression, and the rest of Google Cloud beside them (its facts'
`bill_usd{gemini}` and `bill_usd{google_cloud}`), by usage day; the token signed here, with no Google library and no
gcloud. The control plane read the invoice months, this month's and last, and summed each usage day across both; this
read asks for the usage days themselves, which gives each of them the same sum and reaches back to any first day. Its
expression of Gemini's services, a constant there, is the team's `services` here.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.github import shared_with
from mandately.adapters.http import Client, HttpError, NotConnected, Transport, urllib_transport
from mandately.adapters import needs

ADAPTER = "GcpCostsSpend"
SETTINGS = ("budgets", "table", "services", "currency")     # connections.yml's keys for the source; never a key
KEY_FILE = "GCP_BILLING_CREDENTIALS"
DEFAULT_KEY_FILE = "~/.config/mandately/gcp-billing.json"
NEEDS = (needs.File(KEY_FILE, DEFAULT_KEY_FILE, what="the service account's key",
                    without="the Google Cloud bill is not read"),)     # adapters/needs.py
LOGIN = "https://oauth2.googleapis.com/token"
API = "https://bigquery.googleapis.com/bigquery/v2"
SCOPE = "https://www.googleapis.com/auth/bigquery.readonly"
REST = "google_cloud"                           # the key of every line no `services` expression matches
TABLE = re.compile(r"^[A-Za-z0-9_-]+(:[A-Za-z0-9_-]+)?\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+$")    # project.dataset.table
KEY = re.compile(r"^[a-z][a-z0-9_-]*$")
WAIT_MS = 60_000                                # how long BigQuery may take before the read fails
MAX_PAGES = 50
SQL = ("SELECT FORMAT_TIMESTAMP('%Y-%m-%d', usage_start_time) AS day, service.description AS service, currency, "
       "SUM(cost) AS cost, SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS credits "
       "FROM `{table}` WHERE usage_start_time >= @since AND usage_start_time < @until GROUP BY 1, 2, 3")


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _stamp(at: datetime) -> str:
    return f"{at.astimezone(timezone.utc):%Y-%m-%d %H:%M:%S}+00:00"


class GcpCostsSpend:
    name = "gcp_costs"
    limits = False                              # no spending limit Mandately may set
    period = "day"                              # a bill per UTC day: the export's usage days

    def __init__(self, budgets: Mapping[str, str] | None = None, table: str | None = None,
                 services: Mapping[str, str] | None = None, currency: str = "USD",
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None, openssl: str | None = None) -> None:
        env = os.environ if env is None else env
        if not isinstance(table, str) or not TABLE.match(table):
            raise NotConnected("gcp_costs: `table` is your billing export's table in BigQuery, like "
                               "my-project.billing.gcp_billing_export_v1_000000_000000_000000")
        services = {} if services is None else services
        if not isinstance(services, Mapping) or not all(isinstance(k, str) and KEY.match(k) and isinstance(v, str)
                                                        and v for k, v in services.items()):
            raise NotConnected("gcp_costs: `services` maps a key of your own, in lower case, to a regular expression "
                               "of the services it counts, like {gemini: \"gemini|vertex ai\"}")
        if REST in services:
            raise NotConnected(f"gcp_costs: `services` names {REST}, the key of every service no expression matches. "
                               "Give that key another name")
        patterns = {}
        for key, pattern in services.items():
            try:
                patterns[key] = re.compile(pattern, re.I)
            except re.error as e:
                raise NotConnected(f"gcp_costs: `services.{key}` is not a regular expression ({e})") from e
        budgets = {} if budgets is None else budgets
        keys = [*patterns, REST]
        if not isinstance(budgets, Mapping) or not all(isinstance(b, str) and b and isinstance(k, str) and k
                                                       for b, k in budgets.items()):
            raise NotConnected(f"gcp_costs: `budgets` maps each budget to the key whose cost it counts: "
                               f"{', '.join(keys)}")
        if len(set(budgets.values())) != len(budgets):
            raise NotConnected("gcp_costs: `budgets` names one key for two budgets. Give each budget a key of its own, "
                               "so each bill counts once")
        stray = sorted(k for k in budgets.values() if k not in keys)
        if stray:
            raise NotConnected(f"gcp_costs: `budgets` names {stray[0]}, which is not a key of this connection. Its "
                               f"keys are {', '.join(keys)}: name it in `services` first")
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise NotConnected("gcp_costs: `currency` is the currency your billing account is billed in, such as EUR")
        named = str(env.get(KEY_FILE) or "").strip()
        path = Path(named or DEFAULT_KEY_FILE).expanduser()
        if not path.is_file():
            raise NotConnected(f"gcp_costs: no service account key at {path}. Set {KEY_FILE} to the path of the "
                               "JSON key of a service account that may read your billing export")
        if shared_with(path):
            raise NotConnected(f"gcp_costs: the service account's key {path} can be read by other users of this "
                               f"machine; run chmod 600 {path}")
        try:
            account = json.loads(path.read_text())
        except (OSError, ValueError) as e:
            raise NotConnected(f"gcp_costs: {path} is not a service account's JSON key ({type(e).__name__})") from e
        if not isinstance(account, dict) or account.get("type") != "service_account" or \
                not all(isinstance(account.get(k), str) and account[k] for k in
                        ("client_email", "private_key", "project_id")):
            raise NotConnected(f"gcp_costs: {path} is not a service account's JSON key: make one in the Google Cloud "
                               "console, under IAM, Service accounts, Keys")
        if not re.fullmatch(r"[a-z][a-z0-9-]*(:[a-z0-9.-]+)?", account["project_id"]):
            raise NotConnected(f"gcp_costs: the key's project_id in {path} is not a Google Cloud project's id")
        self.openssl = openssl or shutil.which("openssl")
        if not self.openssl:
            raise NotConnected("gcp_costs: the service account's token is signed with openssl, which this machine "
                               "lacks")
        self.budgets, self.table, self.services, self.currency = dict(budgets), table, patterns, currency
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.transport = transport or urllib_transport
        self._account = (account["client_email"], account["private_key"], account["project_id"])
        self._token: tuple[str, float] | None = None    # (access token, when it expires, epoch seconds)
        self.http = Client(API, {}, self.transport)
        self.http.auth = self._access

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        days = utc_days(since, min(until, self.clock()))
        if not days:
            return []
        keys = [*self.services, REST]
        cost = {f"{lo:%Y-%m-%d}": {k: [0.0, 0.0] for k in keys} for lo, _ in days}    # [net, gross]
        for row in self._rows(days[0][0], days[-1][1]):
            if row["currency"] != self.currency:
                raise RuntimeError(f"gcp_costs: the billing export bills in {row['currency']}, and the connection says "
                                   f"{self.currency}: set `currency: {row['currency']}`")
            on = cost.get(row["day"])
            if on is None:
                continue                        # a day outside the read
            key = next((k for k, p in self.services.items() if p.search(row["service"])), REST)
            on[key][0] += row["cost"] + row["credits"]
            on[key][1] += row["cost"]
        out = [Bill(key=k, since=lo, until=hi, cost=round(max(net, 0.0), 6), currency=self.currency,
                    parts={"gross": round(gross, 6)})
               for lo, hi in days for k, (net, gross) in cost[f"{lo:%Y-%m-%d}"].items()]
        return sorted(out, key=lambda b: (b.since, b.key))

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("gcp_costs: a Cloud Billing budget only alerts, and nothing Mandately may set stops "
                                  "a Google Cloud service")

    # --- the parts -----------------------------------------------------------------------------------------------
    def _rows(self, first: datetime, end: datetime) -> list[dict]:
        """[{day, service, currency, cost, credits}] of the usage in [first, end): one query, every page of it."""
        project = self._account[2]
        body = {"query": SQL.format(table=self.table), "useLegacySql": False, "timeoutMs": WAIT_MS,
                "parameterMode": "NAMED",
                "queryParameters": [{"name": n, "parameterType": {"type": "TIMESTAMP"},
                                     "parameterValue": {"value": _stamp(t)}} for n, t in (("since", first),
                                                                                          ("until", end))]}
        got = self.http.request(self.http.url(f"/projects/{project}/queries"), "POST", body)[0] or {}  # a read
        if not got.get("jobComplete"):
            raise RuntimeError(f"gcp_costs: the BigQuery query did not finish in {WAIT_MS // 1000} s")
        job = got.get("jobReference") or {}
        out: list[dict] = []
        for _ in range(MAX_PAGES):
            fields = [str(f.get("name")) for f in (got.get("schema") or {}).get("fields") or []]
            if got.get("rows") and not {"day", "service", "currency", "cost", "credits"} <= set(fields):
                raise RuntimeError(f"gcp_costs: BigQuery answered without its columns: {', '.join(fields)}")
            for r in got.get("rows") or []:
                row = dict(zip(fields, (c.get("v") for c in r.get("f") or [])))
                out.append({"day": str(row["day"] or ""), "service": str(row["service"] or ""),
                            "currency": str(row["currency"] or self.currency), "cost": float(row["cost"] or 0),
                            "credits": float(row["credits"] or 0)})
            token = got.get("pageToken")
            if not token:
                return out
            if not job.get("jobId"):
                raise RuntimeError("gcp_costs: BigQuery said it has more rows, with no job to read them from")
            got = self.http.get(f"/projects/{project}/queries/{urllib.parse.quote(str(job['jobId']), safe='')}",
                                {"pageToken": token, "location": job.get("location"),
                                 "timeoutMs": WAIT_MS}) or {}
            if not got.get("jobComplete", True):
                raise RuntimeError(f"gcp_costs: the BigQuery query did not finish in {WAIT_MS // 1000} s")
        raise RuntimeError(f"gcp_costs: the query's rows ran past {MAX_PAGES} pages")

    def _access(self) -> str:
        """An access token for BigQuery, read only, from a token request the service account's key signs; kept until a
        minute before it ends."""
        now = time.time()
        if self._token is not None and self._token[1] - 60 > now:
            return self._token[0]
        email, _, _ = self._account
        signing = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + "." + _b64url(json.dumps(
            {"iss": email, "scope": SCOPE, "aud": LOGIN, "iat": int(now), "exp": int(now) + 600}).encode())
        body = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                       "assertion": signing + "." + _b64url(self._sign(signing.encode()))}).encode()
        status, _, raw = self.transport("POST", LOGIN, {"Content-Type": "application/x-www-form-urlencoded",
                                                        "Accept": "application/json", "User-Agent": "mandately"}, body)
        if not 200 <= status < 300:
            raise HttpError("POST", LOGIN, status, b"")     # the answer may echo the request: never in a message
        got = json.loads(raw)
        self._token = (str(got["access_token"]), now + float(got.get("expires_in") or 3600))
        return self._token[0]

    def _sign(self, data: bytes) -> bytes:
        """RS256 over `data` with the account's private key, by openssl: the key goes to it through a pipe, never a
        file, and never into a message."""
        read, write = os.pipe()
        try:
            os.write(write, self._account[1].encode())
            os.close(write)
            write = -1
            r = subprocess.run([self.openssl, "dgst", "-sha256", "-sign", f"/dev/fd/{read}"], input=data,
                               capture_output=True, timeout=30, pass_fds=(read,))
        finally:
            os.close(read)
            if write >= 0:
                os.close(write)
        if r.returncode != 0:
            raise NotConnected("gcp_costs: openssl could not sign with the service account's key: check that the "
                               "key file is the one Google gave")
        return r.stdout
