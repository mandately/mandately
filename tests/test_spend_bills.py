"""The bills of the tools a team runs on as spend (STK-3008): GitHub Actions, AWS and Hetzner, each a spend connection
behind adapters.base `Spend`, read once a UTC day into `spend` rows a budget counts; a budget that counts bills only
(`runs: false`); and the operating team's pack's caps, held to the control plane's.

The response shapes follow each provider's API reference (GitHub's billing usage, AWS Cost Explorer's
GetCostAndUsage, Hetzner Cloud's pricing, servers, primary IPs and images); the contents are made up, and no test calls a
provider: a live call is spend nobody approved."""
from __future__ import annotations

import dataclasses
import inspect
import json
import re
import shutil
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters import aws_costs, github_actions, hetzner_costs, openrouter
from mandately.adapters.base import Bill
from mandately.adapters.conformance import check_spend
from mandately.adapters.http import NotConnected
from mandately.core import health, policy, spend, watch
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core import lines as core_lines

from conftest import private_pack
from test_incidents import ANN, MANDATELY, OPS, Board
from test_spend import NOV, PACKS, day, ran

OCT = datetime(2026, 10, 1, tzinfo=timezone.utc)
BILLS = """
caps:
  aws:
    month: 0.5
    warn: 1
    pace: false
    runs: false
  ci:
    month: 10
    runs: false
"""


def rules(tmp_path: Path, prices: str) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nagents: [{MANDATELY.id}, {OPS.id}]\n")
    (d / "prices.yml").write_text(prices)
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path, (PACKS / "default" / "prices.yml").read_text() + BILLS)


# --- GitHub Actions ------------------------------------------------------------------------------------------------
GH_TOKEN = "ghp_made-up"
GH_ITEMS = {
    (2026, 11): [
        # the plan's free minutes: GitHub bills nothing for them
        {"date": "2026-11-02T00:00:00Z", "product": "actions", "sku": "actions_linux", "quantity": 500,
         "unitType": "Minutes", "pricePerUnit": 0.006, "grossAmount": 3.0, "discountAmount": 3.0, "netAmount": 0.0,
         "organizationName": "acme", "repositoryName": "acme/app"},
        {"date": "2026-11-05", "product": "Actions", "sku": "actions_linux", "quantity": 1000, "unitType": "minutes",
         "pricePerUnit": 0.006, "grossAmount": 6.0, "discountAmount": 1.5, "netAmount": 4.5,
         "organizationName": "acme", "repositoryName": "acme/app"},
        {"date": "2026-11-06T00:00:00Z", "product": "actions", "sku": "actions_storage", "quantity": 1.0,
         "unitType": "GigabyteHours", "pricePerUnit": 0.25, "grossAmount": 0.25, "discountAmount": 0.0,
         "netAmount": 0.25, "organizationName": "acme", "repositoryName": "acme/app"},
        # another product on the same bill: not Actions, not counted
        {"date": "2026-11-04T00:00:00Z", "product": "copilot", "sku": "copilot_business", "quantity": 1,
         "unitType": "UserMonths", "pricePerUnit": 19.0, "grossAmount": 19.0, "discountAmount": 0.0,
         "netAmount": 19.0, "organizationName": "acme", "repositoryName": ""},
    ],
    (2026, 10): [
        {"date": "2026-10-20T00:00:00Z", "product": "actions", "sku": "actions_linux", "quantity": 3000,
         "unitType": "Minutes", "pricePerUnit": 0.006, "grossAmount": 18.0, "discountAmount": 10.0, "netAmount": 8.0,
         "organizationName": "acme", "repositoryName": "acme/app"},
    ],
}


class FakeGitHubBilling:
    """GitHub's billing usage route in memory, for the organizations it knows."""

    def __init__(self, items: dict | None = None, orgs: tuple = ("acme", "quiet")) -> None:
        self.items = GH_ITEMS if items is None else items
        self.orgs, self.calls = orgs, []

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        self.calls.append((method, u.netloc, u.path, q))
        if headers.get("Authorization") != f"Bearer {GH_TOKEN}":
            return 401, {}, b'{"message": "Bad credentials"}'
        m = re.fullmatch(r"(?:/api/v3)?/organizations/([^/]+)/settings/billing/usage", u.path)
        if method != "GET" or not m or m.group(1) not in self.orgs:
            return 404, {}, b'{"message": "Not Found"}'
        items = self.items.get((int(q["year"]), int(q["month"])), []) if m.group(1) == "acme" else []
        return 200, {}, json.dumps({"usageItems": items}).encode()


def actions(fake, budgets: dict | None = None, at: datetime | None = None,
            env: dict | None = None) -> github_actions.GitHubActionsSpend:
    return github_actions.GitHubActionsSpend(budgets={"ci": "acme"} if budgets is None else budgets, transport=fake,
                                             env={"GITHUB_TOKEN": GH_TOKEN} if env is None else env,
                                             clock=lambda: at or day(10))


def test_the_github_actions_connection_conforms():
    fake = FakeGitHubBilling()
    assert check_spend(lambda writes: actions(fake), NOV, day(10), "acme") == []


def midnight(n: int) -> datetime:
    """The start of the n-th of November (UTC)."""
    return NOV + timedelta(days=n - 1)


def months(bills: list) -> dict:
    """The bills summed by key and UTC month: what a budget's month reading counts."""
    out: dict = {}
    for b in bills:
        out[(b.key, f"{b.since:%Y-%m}")] = round(out.get((b.key, f"{b.since:%Y-%m}"), 0.0) + b.cost, 6)
    return out


def test_github_actions_bills_what_github_billed_for_actions_each_day_with_its_minutes_and_gross():
    fake = FakeGitHubBilling()
    bills = actions(fake).usage(NOV, day(10))
    assert [(b.key, b.since, b.until) for b in bills] == \
        [("acme", midnight(n), midnight(n + 1)) for n in range(1, 10)] + [("acme", midnight(10), day(10))]
    assert all((b.currency, b.limit, b.reset) == ("USD", None, None) for b in bills)
    assert {b.since.day: (b.cost, b.parts) for b in bills if b.parts["gross"]} == {
        2: (0.0, {"gross": 3.0, "minutes": 500.0}),           # inside the free minutes: billed 0, gross 3
        5: (4.5, {"gross": 6.0, "minutes": 1000.0}),
        6: (0.25, {"gross": 0.25, "minutes": 0.0})}           # storage: billed, no minutes; copilot never counted
    assert months(bills) == {("acme", "2026-11"): 4.75}       # the month as it billed before: the sum of its days
    assert [(p, q) for _, _, p, q in fake.calls] == [("/organizations/acme/settings/billing/usage",
                                                      {"year": "2026", "month": "11"})]
    both = actions(fake, budgets={"ci": "acme", "other": "quiet"}).usage(OCT, day(10))
    assert months(both) == {("acme", "2026-10"): 8.0, ("quiet", "2026-10"): 0.0, ("acme", "2026-11"): 4.75,
                            ("quiet", "2026-11"): 0.0}
    assert len(both) == 2 * (31 + 10)                         # every day of each named organization, 0 when idle
    assert actions(fake).usage(day(10), day(10, 20)) == []    # no day starts inside the window


def test_github_actions_says_what_to_set_and_takes_its_token_to_its_own_host():
    with pytest.raises(NotConnected, match="Set GITHUB_TOKEN"):
        actions(FakeGitHubBilling(), env={})
    for budgets, said in (({"a": "acme", "b": "acme"}, "one organization for two budgets"), (["acme"], "maps each")):
        with pytest.raises(NotConnected, match=said):
            actions(FakeGitHubBilling(), budgets=budgets)
    fake = FakeGitHubBilling()
    ghe = actions(fake, env={"GH_TOKEN": GH_TOKEN, "GITHUB_API_URL": "https://ghe.acme.dev/api/v3"})
    ghe.usage(NOV, day(10))
    assert fake.calls[0][1:3] == ("ghe.acme.dev", "/api/v3/organizations/acme/settings/billing/usage")


# --- AWS Cost Explorer -----------------------------------------------------------------------------------------------
AWS_ENV = {"AWS_ACCESS_KEY_ID": "AKIAMADEUP0000000000", "AWS_SECRET_ACCESS_KEY": "made-up-secret"}
ACCOUNT, OTHER = "111111111111", "222222222222"


def group(kind: str, account: str, amount: str, service: str = "Amazon Elastic Compute Cloud - Compute") -> dict:
    """One cost line of a day: its record type, account, service and amount."""
    return {"kind": kind, "account": account, "service": service, "amount": amount}


AWS_MONTHS = {
    # a month the credits pay for, as the operating team's October 2026 ($300.95 of usage, $0 billed)
    "2026-10-01": [group("Usage", ACCOUNT, "30.5"), group("Credit", ACCOUNT, "-30.5")],
    "2026-11-01": [group("Usage", ACCOUNT, "12.3456"), group("Credit", ACCOUNT, "-10.0"),
                   group("Tax", ACCOUNT, "0.5", "Tax"), group("Refund", ACCOUNT, "-2.0"), group("Usage", OTHER, "1.0")],
}


class FakeCostExplorer:
    """Cost Explorer's GetCostAndUsage in memory: a daily result for each day of the request's period, its cost lines
    (keyed by day) filtered and grouped as the request says."""

    def __init__(self, page: bool = False, months: dict | None = None) -> None:
        self.calls: list[tuple[str, dict, dict]] = []
        self.page, self.days = page, AWS_MONTHS if months is None else months

    def __call__(self, method, url, headers, body):
        self.calls.append((url, dict(headers), json.loads(body)))
        if method != "POST" or url != "https://ce.us-east-1.amazonaws.com/" or \
                headers.get("X-Amz-Target") != aws_costs.TARGET or \
                headers.get("Content-Type") != "application/x-amz-json-1.1" or \
                not str(headers.get("Authorization", "")).startswith(f"AWS4-HMAC-SHA256 Credential="
                                                                    f"{AWS_ENV['AWS_ACCESS_KEY_ID']}/"):
            return 400, {}, b'{"__type": "InvalidSignatureException"}'
        req = json.loads(body)
        assert req["Granularity"] == "DAILY" and len(req["GroupBy"]) <= 2      # Cost Explorer's own limit
        keys = [{"RECORD_TYPE": "kind", "LINKED_ACCOUNT": "account", "SERVICE": "service"}[g["Key"]]
                for g in req["GroupBy"]]
        only = (req.get("Filter") or {}).get("Dimensions") or {}
        assert not only or only["Key"] == "LINKED_ACCOUNT"
        lo = datetime.fromisoformat(req["TimePeriod"]["Start"])
        out = []
        while f"{lo:%Y-%m-%d}" < req["TimePeriod"]["End"]:
            d, sums = f"{lo:%Y-%m-%d}", {}
            for line in self.days.get(f"{lo:%Y-%m-%d}", []):
                if not only or line["account"] in only["Values"]:
                    k = tuple(line[x] for x in keys)
                    sums[k] = sums.get(k, 0.0) + float(line["amount"])
            out.append({"TimePeriod": {"Start": d, "End": f"{lo + timedelta(days=1):%Y-%m-%d}"}, "Total": {},
                        "Groups": [{"Keys": list(k), "Metrics": {"UnblendedCost": {"Amount": str(v), "Unit": "USD"}}}
                                   for k, v in sorted(sums.items())], "Estimated": True})
            lo += timedelta(days=1)
        answer = {"GroupDefinitions": req["GroupBy"], "ResultsByTime": out, "DimensionValueAttributes": []}
        if self.page:
            answer["NextPageToken"] = "made-up-token"
        return 200, {}, json.dumps(answer).encode()


def aws(fake, budgets: dict | None = None, at: datetime | None = None, env: dict | None = None, **settings):
    return aws_costs.AwsCostsSpend(budgets={"aws": ACCOUNT} if budgets is None else budgets, transport=fake,
                                   env=AWS_ENV if env is None else env, clock=lambda: at or day(10), **settings)


def test_the_aws_connection_conforms():
    fake = FakeCostExplorer()
    assert check_spend(lambda writes: aws(fake), NOV, day(10), ACCOUNT) == []


def test_aws_bills_what_each_account_is_billed_after_credits_and_refunds_each_day_in_one_request():
    fake = FakeCostExplorer()
    bills = aws(fake, budgets={"aws": ACCOUNT, "spare": "333333333333"}).usage(OCT, day(10))
    assert months(bills) == {(ACCOUNT, "2026-10"): 0.0, ("333333333333", "2026-10"): 0.0,   # credits paid; named, 0
                             (ACCOUNT, "2026-11"): 0.8456, (OTHER, "2026-11"): 1.0, ("333333333333", "2026-11"): 0.0}
    first = [b for b in bills if b.since == NOV]
    assert [(b.key, b.until, b.cost, b.currency, b.parts) for b in first] == [
        (ACCOUNT, midnight(2), 0.8456, "USD", {"usage": 12.8456, "billed": 0.8456}),     # tax is usage too
        (OTHER, midnight(2), 1.0, "USD", {"usage": 1.0, "billed": 1.0}),
        ("333333333333", midnight(2), 0.0, "USD", {"usage": 0.0, "billed": 0.0})]
    assert {(b.since, b.until) for b in bills if b.since.day == 10 and b.since.month == 11} == {(midnight(10), day(10))}
    [(_, headers, body)] = fake.calls                   # every day, every account: one request, $0.01
    assert body == {"TimePeriod": {"Start": "2026-10-01", "End": "2026-11-11"}, "Granularity": "DAILY",
                    "Metrics": ["UnblendedCost"], "GroupBy": [{"Type": "DIMENSION", "Key": "RECORD_TYPE"},
                                                              {"Type": "DIMENSION", "Key": "LINKED_ACCOUNT"}]}
    assert headers["X-Amz-Date"] == "20261110T090000Z" and "made-up-secret" not in json.dumps(headers)
    assert "/20261110/us-east-1/ce/aws4_request, SignedHeaders=" in headers["Authorization"]


def test_one_named_aws_account_is_read_by_service_so_its_bedrock_part_is_beside_the_bill():
    days = {"2026-11-03": [group("Usage", ACCOUNT, "2.0", "Amazon Bedrock"),
                           group("Usage", ACCOUNT, "1.5", "Claude Sonnet 5 (Amazon Bedrock Edition)"),
                           group("Usage", ACCOUNT, "4.0"), group("Credit", ACCOUNT, "-6.0", "Amazon Bedrock"),
                           group("Usage", OTHER, "9.0", "Amazon Bedrock")],      # another account: filtered out
            "2026-11-04": [group("Refund", ACCOUNT, "-1.0")]}                    # a day a refund makes negative
    fake = FakeCostExplorer(months=days)
    bills = aws(fake).usage(NOV, day(10))
    [(_, _, body)] = fake.calls
    assert body["Filter"] == {"Dimensions": {"Key": "LINKED_ACCOUNT", "Values": [ACCOUNT]}}
    assert body["GroupBy"] == [{"Type": "DIMENSION", "Key": "RECORD_TYPE"}, {"Type": "DIMENSION", "Key": "SERVICE"}]
    assert {b.key for b in bills} == {ACCOUNT} and len(bills) == 10
    third = next(b for b in bills if b.since == midnight(3))
    assert (third.cost, third.parts) == (1.5, {"usage": 7.5, "billed": 1.5, "bedrock": 3.5})
    fourth = next(b for b in bills if b.since == midnight(4))
    assert (fourth.cost, fourth.parts) == (0.0, {"usage": 0.0, "billed": -1.0, "bedrock": 0.0})    # never below 0
    usage = aws(FakeCostExplorer(months=days), count="usage").usage(NOV, day(10))
    assert next(b for b in usage if b.since == midnight(3)).cost == 7.5


def test_aws_counts_the_cost_before_credits_and_refunds_only_when_the_connection_says_usage():
    bills = aws(FakeCostExplorer(), count="usage").usage(OCT, day(10))
    assert months(bills) == {(ACCOUNT, "2026-10"): 30.5, (ACCOUNT, "2026-11"): 12.8456}   # one account: only its own
    with pytest.raises(NotConnected, match="`count` is billed .* or usage"):
        aws(FakeCostExplorer(), count="gross")
    assert aws_costs.SETTINGS == ("budgets", "count", "max_requests_month")


def test_a_second_page_is_a_failed_read_and_a_client_stops_at_its_requests_for_the_day():
    with pytest.raises(RuntimeError, match="second page"):
        aws(FakeCostExplorer(page=True)).usage(NOV, day(10))
    fake = FakeCostExplorer()
    src = aws(fake)
    for _ in range(aws_costs.CE_MAX_DAY):
        src.usage(NOV, day(10))
    with pytest.raises(RuntimeError, match="no more until tomorrow"):
        src.usage(NOV, day(10))
    assert len(fake.calls) == aws_costs.CE_MAX_DAY
    src.clock = lambda: day(11)
    src.usage(NOV, day(11))                             # a new UTC day
    assert len(fake.calls) == aws_costs.CE_MAX_DAY + 1


def test_aws_signs_as_signature_version_4_says():
    # AWS's own test suite for Signature Version 4, case get-vanilla; Cost Explorer signs with the machines' signer
    signed = aws_costs.sign("GET", "https://example.amazonaws.com/", {}, b"", "AKIDEXAMPLE",
                            "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", "us-east-1", "service",
                            datetime(2015, 8, 30, 12, 36, tzinfo=timezone.utc))
    assert signed["Authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20150830/us-east-1/service/aws4_request, "
        "SignedHeaders=host;x-amz-date, Signature=5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31")


def test_aws_says_what_to_set():
    with pytest.raises(NotConnected, match="Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY"):
        aws(FakeCostExplorer(), env={"AWS_ACCESS_KEY_ID": "x"})
    for budgets in ({"aws": 111111111111}, {"aws": "acme"}):     # unquoted in YAML, a number; or not an account
        with pytest.raises(NotConnected, match="12-digit AWS account"):
            aws(FakeCostExplorer(), budgets=budgets)


# --- Hetzner -----------------------------------------------------------------------------------------------------------
HZ_TOKENS = {"HCLOUD_TOKEN": "hz-made-up-prod", "HCLOUD_TOKEN_BOXES": "hz-made-up-boxes"}


def price(location: str, hourly: str, monthly: str) -> dict:
    return {"location": location, "price_hourly": {"net": hourly, "gross": "0"},
            "price_monthly": {"net": monthly, "gross": "0"}}


PRICING = {"pricing": {"currency": "EUR", "vat_rate": "19.000000",
                       "image": {"price_per_gb_month": {"net": "0.0110000000", "gross": "0.0130900000"}},
                       "primary_ips": [{"type": "ipv4", "prices": [price("fsn1", "0.0008000000", "0.5000000000")]},
                                       {"type": "ipv6", "prices": [price("fsn1", "0.0000000000", "0.0000000000")]}]}}
SERVERS = [
    # since October: this month's hours reach the monthly price, which caps it
    {"id": 1, "name": "prod", "created": "2026-10-01T00:00:00+00:00", "location": {"name": "fsn1"},
     "server_type": {"name": "cpx31", "prices": [price("fsn1", "0.0300000000", "4.5100000000"),
                                                 price("nbg1", "0.0310000000", "4.6000000000")]}},
    # a test box up a day, its location in the datacenter (the older shape)
    {"id": 2, "name": "test-box-1", "created": "2026-11-09T09:00:00+00:00",
     "datacenter": {"name": "nbg1-dc3", "location": {"name": "nbg1"}},
     "server_type": {"name": "cpx32", "prices": [price("nbg1", "0.0475000000", "29.9000000000")]}},
]
IPS = [{"id": 7, "name": "prod-ip", "type": "ipv4", "created": "2026-10-01T00:00:00+00:00",
        "location": {"name": "fsn1"}, "assignee_id": 1}]
IMAGES = {"snapshot": [{"id": 9, "description": "golden", "type": "snapshot", "created": "2026-11-05T09:00:00+00:00",
                        "image_size": 10.0}], "backup": []}
# By 10 November 09:00, 225 hours of the month: prod min(225 h x 0.03, 4.51) = 4.51; the box 24 h x 0.0475 = 1.14;
# the IP 225 h x 0.0008 = 0.18; the snapshot 10 GB x 0.011 x 120 h / 720 h = 0.018333
ESTIMATE = 5.848333


class FakeHetzner:
    """Hetzner Cloud's list routes for one project: servers one a page, the rest on one page."""

    def __init__(self, token: str = HZ_TOKENS["HCLOUD_TOKEN"], servers: list | None = None) -> None:
        self.token, self.servers, self.calls = token, SERVERS if servers is None else servers, []

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        self.calls.append((method, u.netloc, u.path, q))
        if headers.get("Authorization") != f"Bearer {self.token}" or u.netloc != "api.hetzner.cloud":
            return 401, {}, b'{"error": {"code": "unauthorized", "message": "unable to authenticate"}}'
        path = u.path.removeprefix("/v1")
        if path == "/pricing":
            return 200, {}, json.dumps(PRICING).encode()
        page = int(q.get("page") or 1)
        if path == "/servers":
            items, last = self.servers[page - 1:page], len(self.servers)
        elif path == "/primary_ips":
            items, last = IPS, 1
        elif path == "/images":
            items, last = IMAGES[q["type"]], 1
        else:
            return 404, {}, b'{"error": {"code": "not_found", "message": "not found"}}'
        meta = {"pagination": {"page": page, "per_page": int(q.get("per_page") or 25), "previous_page": None,
                               "next_page": page + 1 if page < last else None, "last_page": last,
                               "total_entries": last}}
        return 200, {}, json.dumps({path.strip("/"): items, "meta": meta}).encode()


def hetzner(fake, budgets: dict | None = None, tokens: dict | None = None, at: datetime | None = None,
            env: dict | None = None):
    return hetzner_costs.HetznerCostsSpend(budgets={"boxes": "prod"} if budgets is None else budgets, tokens=tokens,
                                           transport=fake, env=HZ_TOKENS if env is None else env,
                                           clock=lambda: at or day(10))


def test_the_hetzner_connection_conforms():
    fake = FakeHetzner()
    assert check_spend(lambda writes: hetzner(fake), NOV, day(10), "prod") == []


def test_hetzner_estimates_each_day_from_its_inventory_and_price_list_every_page():
    fake = FakeHetzner()
    bills = hetzner(fake).usage(NOV, day(10))
    assert [(b.key, b.since, b.until, b.currency, b.limit) for b in bills] == \
        [("prod", midnight(n), midnight(n + 1), "EUR", None) for n in range(1, 10)] + \
        [("prod", midnight(10), day(10), "EUR", None)]
    cost = {b.since.day: b.cost for b in bills}
    # prod 24 h x 0.03 a day until its monthly 4.51 (150.3 h, on the 7th), the IP 24 h x 0.0008, the snapshot from the
    # 5th at 09:00 10 GB x 0.011 / 720 an hour, the box from the 9th at 09:00
    snap = 0.11 / 720
    assert [cost[n] for n in (1, 5, 7, 8, 9, 10)] == pytest.approx(
        [0.7392, 0.7392 + 15 * snap, 4.51 - 6 * 0.72 + 0.0192 + 24 * snap, 0.0192 + 24 * snap,
         0.0192 + 24 * snap + 15 * 0.0475, 9 * 0.0008 + 9 * snap + 9 * 0.0475], abs=2e-6)
    assert sum(cost.values()) == pytest.approx(ESTIMATE, abs=1e-5)  # the days add up to the month's estimate
    assert [q.get("page") for _, _, p, q in fake.calls if p == "/v1/servers"] == ["1", "2"]
    # last month's days, at today's inventory: prod up to its monthly price, the IP for 20 days
    october = hetzner(fake).usage(OCT, OCT + timedelta(days=20))
    assert len(october) == 20 and sum(b.cost for b in october) == pytest.approx(4.51 + 480 * 0.0008)
    assert hetzner_costs.HetznerCostsSpend.reprices is True        # so the core writes each whole day once


def test_a_primary_ip_the_price_list_leaves_out_is_priced_as_the_control_plane_did():
    """Hetzner's /pricing names no IPv6 primary IP; the read failed every day on the prod project's two (2026-11-18).
    The control plane priced an unlisted IP at 0.0008 EUR an hour (tools/cost_watch.py:1334)."""
    pricing = {"image": {"price_per_gb_month": {"net": "0"}},
               "primary_ips": [{"type": "ipv4", "prices": [price("fsn1", "0.0008000000", "0.5000000000")]}]}
    ips = [{"id": 8, "name": "prod-ip6", "type": "ipv6", "created": "2026-11-01T00:00:00+00:00",
            "location": {"name": "fsn1"}}]
    cost = hetzner_costs.estimate(pricing, [], ips, [], midnight(1), midnight(2))
    assert cost == pytest.approx(24 * hetzner_costs.UNLISTED_IP_HOURLY) and hetzner_costs.UNLISTED_IP_HOURLY == 0.0008


def test_each_hetzner_project_reads_its_own_token_and_only_an_hcloud_variable_goes_to_hetzner():
    def two(method, url, headers, body):
        token = headers["Authorization"].removeprefix("Bearer ")
        return FakeHetzner(token, [] if token == HZ_TOKENS["HCLOUD_TOKEN_BOXES"] else None)(method, url, headers, body)
    src = hetzner(two, budgets={"cash": "prod", "boxes": "test-boxes"},
                  tokens={"prod": "HCLOUD_TOKEN", "test-boxes": "HCLOUD_TOKEN_BOXES"})
    got = months(src.usage(NOV, day(10)))
    assert got == {("prod", "2026-11"): pytest.approx(ESTIMATE, abs=1e-5),
                   ("test-boxes", "2026-11"): pytest.approx(0.198333, abs=1e-5)}
    with pytest.raises(NotConnected, match="Name each project's token in `tokens`"):
        hetzner(FakeHetzner(), budgets={"cash": "prod", "boxes": "test-boxes"})
    with pytest.raises(NotConnected, match="HCLOUD_TOKEN or a name that starts HCLOUD_TOKEN_"):
        hetzner(FakeHetzner(), tokens={"prod": "GITHUB_TOKEN"})     # a rules change never sends another token there
    with pytest.raises(NotConnected, match="Set HCLOUD_TOKEN_BOXES"):
        hetzner(FakeHetzner(), budgets={"boxes": "test-boxes"}, tokens={"test-boxes": "HCLOUD_TOKEN_BOXES"}, env={})


# --- the bills as spend rows -------------------------------------------------------------------------------------------
def test_each_providers_bill_becomes_a_spend_row_of_its_budget_and_the_runs_do_not_count(pol, tmp_path):
    led = SQLiteLedger()
    ran(led, 1, day(3), 15.0)                           # an agent's run: `runs: false` budgets leave it out
    sources = [actions(FakeGitHubBilling()), aws(FakeCostExplorer())]
    assert spend.run(None, pol, led, day(10), None, False, sources=sources) == []
    gh, ce = led.get("bill:github-actions:acme:2026-11-05"), led.get(f"bill:aws:{ACCOUNT}:2026-11-01")
    assert (gh.kind, gh.state, gh.cost, gh.data["budget"], gh.data["limit"], gh.data["period"], gh.data["parts"]) == \
        ("spend", "billed", 4.5, "ci", None, "day", {"gross": 6.0, "minutes": 1000.0})
    days = [r for r in led.rows(kind="spend") if r.id.startswith("bill:github-actions:")]
    assert len(days) == 10 and round(sum(r.cost for r in days), 6) == 4.75     # a row per day, the month their sum
    assert (ce.cost, ce.data["budget"], ce.data["parts"]) == (0.8456, "aws", {"usage": 12.8456, "billed": 0.8456,
                                                                              "bedrock": 0.0})
    assert led.get(f"bill:aws:{OTHER}:2026-11-01") is None          # an account no budget names
    assert (led.get("spend:ci:2026-11").data["mtd"], led.get("spend:aws:2026-11").data["mtd"]) == (4.75, 0.8456)
    assert led.get("spend:aws:2026-11").data["runs"] == 0

    euros = rules(tmp_path / "eur", (PACKS / "default" / "prices.yml").read_text().replace("currency: USD",
                                                                                           "currency: EUR")
                  + "caps:\n  boxes:\n    month: 40\n    runs: false\n")
    led = SQLiteLedger()
    assert spend.run(None, euros, led, day(10), None, False, sources=[hetzner(FakeHetzner())]) == []
    hz = led.get("bill:hetzner:prod:2026-11-01")
    assert (hz.cost, hz.data["currency"], hz.data["budget"]) == (0.7392, "EUR", "boxes")
    assert led.get("spend:boxes:2026-11").data["mtd"] == pytest.approx(ESTIMATE, abs=1e-5)
    failed = spend.run(None, rules(tmp_path / "usd", (PACKS / "default" / "prices.yml").read_text()
                                   + "caps:\n  boxes:\n    month: 40\n    runs: false\n"),
                       SQLiteLedger(), day(10), None, False, sources=[hetzner(FakeHetzner())])
    assert failed == ["spend hetzner: prod bills in EUR, and prices.yml counts in USD, so its bill is left out of boxes"]


def test_a_bill_past_its_cap_raises_the_over_cap_health_line_and_no_limit_is_asked_of_the_provider(pol):
    items = {(2026, 11): GH_ITEMS[(2026, 11)] + [dict(GH_ITEMS[(2026, 11)][1], date="2026-11-07", netAmount=6.0)]}
    board, led = Board(), SQLiteLedger()
    board.clock = day(10)

    class Watching(github_actions.GitHubActionsSpend):
        def set_limit(self, key, amount):
            raise AssertionError("a source with limits = False is never asked to set one")
    src = Watching(budgets={"ci": "acme"}, transport=FakeGitHubBilling(items), env={"GITHUB_TOKEN": GH_TOKEN},
                   clock=lambda: day(10))
    assert spend.run(board, pol, led, day(10), lambda ref, text, who, a=None: ("c1", None), True, sources=[src]) == []
    row = led.get("spend:ci:2026-11")
    assert (row.state, row.data["mtd"], row.data["cap"]) == ("past_cap", 10.75, 10.0)
    found = {f.kind: f for f in health.check(pol, led, day(10), day(9))}
    assert core_lines.health_line(found["over_cap"], day(10), 24) == \
        "Budgets past their cap this month: 1 (ci, USD 10.75 of USD 10.00)."


def test_an_aws_budget_as_the_control_plane_reads_it_asks_only_once_the_month_so_far_is_billed_past_its_cap(pol):
    # credits pay for the month: $300.95 of usage bills 0, and nothing is asked
    paid = {"2026-11-01": [group("Usage", ACCOUNT, "300.95"), group("Credit", ACCOUNT, "-300.95")]}
    led = SQLiteLedger()
    spend.run(None, pol, led, day(10), None, False, sources=[aws(FakeCostExplorer(months=paid))])
    assert (led.get("spend:aws:2026-11").state, led.get("spend:aws:2026-11").data["mtd"]) == ("open", 0.0)
    # $0.20 billed by the 10th paces past $0.50, and `pace: false` asks nothing for it
    early = {"2026-11-01": [group("Usage", ACCOUNT, "300.95"), group("Credit", ACCOUNT, "-300.75")]}
    led = SQLiteLedger()
    spend.run(None, pol, led, day(10), None, False, sources=[aws(FakeCostExplorer(months=early))])
    row = led.get("spend:aws:2026-11")
    assert (row.state, row.data["mtd"]) == ("open", 0.2) and row.data["pace"] >= 0.5
    paced = dataclasses.replace(pol, caps={**pol.caps, "aws": {**pol.caps["aws"], "pace": True}})
    led = SQLiteLedger()
    spend.run(None, paced, led, day(10), None, False, sources=[aws(FakeCostExplorer(months=early))])
    assert led.get("spend:aws:2026-11").state == "warned"          # the pace would have asked
    # billed past $0.50: the cap is reached
    led = SQLiteLedger()
    spend.run(None, pol, led, day(10), None, False, sources=[aws(FakeCostExplorer())])
    assert (led.get("spend:aws:2026-11").state, led.get("spend:aws:2026-11").data["mtd"]) == ("past_cap", 0.8456)


def test_the_watch_reads_each_spend_connection_once_a_utc_day(pol):
    board, led, fake = Board(), SQLiteLedger(), FakeGitHubBilling()
    src = actions(fake)
    for at in (day(10), day(10, 15)):
        board.clock = at
        watch.run_once(pol, led, board, start=NOV - timedelta(days=1), now=at, spending=[src])
    assert led.get("bill:github-actions:acme:2026-11-05").cost == 4.5 and len(fake.calls) == 1
    assert led.get("spend:ci:2026-11").data["mtd"] == 4.75
    board.clock = day(11)
    src.clock = lambda: day(11)
    watch.run_once(pol, led, board, now=day(11), spending=[src])
    assert len(fake.calls) == 2


# --- bills by day (STK-3597) ---------------------------------------------------------------------------------------------
def gh_rows(led) -> dict:
    return {r.id.rsplit(":", 1)[1]: r for r in led.rows(kind="spend") if r.id.startswith("bill:github-actions:")}


def test_a_first_read_reaches_back_to_backfill_from_once_and_a_second_pass_rewrites_never_adds(tmp_path):
    pol = rules(tmp_path, (PACKS / "default" / "prices.yml").read_text() + BILLS + "backfill_from: 2026-10-20\n")
    led, fake = SQLiteLedger(), FakeGitHubBilling()
    src = actions(fake)
    assert spend.run(None, pol, led, day(10), None, False, sources=[src]) == []
    rows = gh_rows(led)
    assert sorted(rows) == [f"2026-10-{d}" for d in range(20, 32)] + [f"2026-11-{d:02d}" for d in range(1, 11)]
    assert (rows["2026-10-20"].cost, rows["2026-10-20"].data["parts"]) == (8.0, {"gross": 18.0, "minutes": 3000.0})
    assert all(r.closed is not None for k, r in rows.items() if k < "2026-11")     # last month's: closed at its end
    assert led.get("spend:ci:2026-11").data["mtd"] == 4.75                       # the month reads its own days only
    assert [q["month"] for _, _, _, q in fake.calls] == ["10", "11"]
    before = {k: (r.cost, r.updated) for k, r in rows.items()}
    assert spend.bill(src, pol, led, day(10)) == []                             # read again: the same rows
    assert {k: r.cost for k, r in gh_rows(led).items()} == {k: c for k, (c, _) in before.items()}
    assert [q["month"] for _, _, _, q in fake.calls[2:]] == ["11"]              # backfilled once: this month only
    src.clock = lambda: day(11)
    assert spend.run(None, pol, led, day(11), None, False, sources=[src]) == []
    after = gh_rows(led)
    assert sorted(after) == sorted(before) + ["2026-11-11"]                     # one new day, nothing added twice
    assert all(after[k].updated == before[k][1] for k in before if k < "2026-11")  # last month's never read again
    assert after["2026-11-10"].data["until"] == midnight(11).isoformat()        # yesterday read whole
    assert led.get("spend:ci:2026-11").data["mtd"] == 4.75


def test_a_month_row_from_before_becomes_its_first_day_and_nothing_counts_twice(pol):
    led = SQLiteLedger()                                # the month so far, as a month bill wrote it on the 9th
    led.put(Row(id="bill:github-actions:acme:2026-11-01", kind="spend", state="billed", opened=NOV, updated=day(9),
                owner="owner", cost=4.75, data={"budget": "ci", "source": "github-actions", "key": "acme",
                                                "currency": "USD", "since": NOV.isoformat(),
                                                "until": day(9).isoformat(), "limit": None, "reset": None}))
    assert spend.run(None, pol, led, day(10), None, False, sources=[actions(FakeGitHubBilling())]) == []
    rows = gh_rows(led)
    assert len(rows) == 10 and (rows["2026-11-01"].cost, rows["2026-11-01"].data["period"]) == (0.0, "day")
    assert led.get("spend:ci:2026-11").data["mtd"] == 4.75


def test_the_last_day_of_a_month_is_read_whole_on_the_next_months_first_read(pol):
    items = {(2026, 11): [dict(GH_ITEMS[(2026, 11)][1], date="2026-11-30T00:00:00Z")],
             (2026, 12): [dict(GH_ITEMS[(2026, 11)][1], date="2026-12-01T00:00:00Z", netAmount=1.0)]}
    led, fake = SQLiteLedger(), FakeGitHubBilling(items)
    src = actions(fake, at=day(30))
    spend.run(None, pol, led, day(30), None, False, sources=[src])
    assert gh_rows(led)["2026-11-30"].data["until"] == day(30).isoformat()     # the day so far
    src.clock = lambda: day(31)
    spend.run(None, pol, led, day(31), None, False, sources=[src])
    rows = gh_rows(led)
    assert rows["2026-11-30"].data["until"] == day(31, 0).isoformat() and rows["2026-11-30"].cost == 4.5
    assert rows["2026-11-30"].closed == day(31, 0) and rows["2026-12-01"].cost == 1.0
    assert [q["month"] for _, _, _, q in fake.calls] == ["11", "11", "12"]
    assert led.get("spend:ci:2026-12").data["mtd"] == 1.0


def test_hetzner_writes_each_whole_day_once_so_a_deleted_server_keeps_its_days(tmp_path):
    euros = rules(tmp_path, (PACKS / "default" / "prices.yml").read_text().replace("currency: USD", "currency: EUR")
                  + "caps:\n  boxes:\n    month: 40\n    runs: false\n")
    led, fake = SQLiteLedger(), FakeHetzner()
    spend.run(None, euros, led, day(10), None, False, sources=[hetzner(fake)])
    rows = {r.id: (r.cost, r.data["until"]) for r in led.rows(kind="spend") if r.id.startswith("bill:")}
    fake.servers = [SERVERS[0]]                         # the test box is deleted on the 10th
    spend.run(None, euros, led, day(11), None, False, sources=[hetzner(fake, at=day(11))])
    after = {r.id: (r.cost, r.data["until"]) for r in led.rows(kind="spend") if r.id.startswith("bill:")}
    assert {k: v for k, v in after.items() if k <= "bill:hetzner:prod:2026-11-09"} == \
        {k: v for k, v in rows.items() if k <= "bill:hetzner:prod:2026-11-09"}   # its whole days: never repriced
    assert after["bill:hetzner:prod:2026-11-10"][1] == midnight(11).isoformat()  # the 10th, partial, read whole
    assert rows["bill:hetzner:prod:2026-11-09"][0] > 0.7                         # the box's 15 h kept


def test_the_conformance_check_holds_a_day_source_to_one_day_a_bill_and_parts_to_numbers():
    class Long(github_actions.GitHubActionsSpend):
        def usage(self, since, until):
            return [dataclasses.replace(b, until=min(b.since + timedelta(days=2), until))
                    for b in super().usage(since, until)][:1]

    class Words(github_actions.GitHubActionsSpend):
        def usage(self, since, until):
            return [dataclasses.replace(b, parts={"minutes": "many"}) for b in super().usage(since, until)]
    fake = FakeGitHubBilling()
    make = lambda cls: (lambda writes: cls(budgets={"ci": "acme"}, transport=fake,   # noqa: E731
                                           env={"GITHUB_TOKEN": GH_TOKEN}, clock=lambda: day(10)))
    assert any("bills one UTC day a bill" in p for p in check_spend(make(Long), NOV, day(10), "acme"))
    assert any("`parts` maps each measure's name to a number" in p
               for p in check_spend(make(Words), NOV, day(10), "acme"))


# --- a budget that counts bills only -----------------------------------------------------------------------------------
def test_runs_false_counts_bills_only_and_a_cap_it_cannot_count_is_a_mistake(tmp_path):
    base = (PACKS / "default" / "prices.yml").read_text()
    for n, (caps, said) in enumerate((
            ("cash: {month: 50, runs: false, models: [claude-*]}", "`models` names the runs it counts"),
            ("cash: {month: 50, task: 20, runs: false}", "a `task` cap counts the agents' runs"),
            ("cash: {runs: false, task: 5}", "a `task` cap counts"),
            ("cash: {month: 50, runs: no-thanks}", "runs is true or false"),
            ("aws: {month: 0.5, pace: never}", "pace is true or false"))):
        with pytest.raises(policy.PolicyError, match=re.escape(said)):
            rules(tmp_path / str(n), f"{base}caps:\n  {caps}\n")
    caps = rules(tmp_path / "ok", f"{base}caps:\n  cash: {{month: 50, runs: false, pace: false}}\n"
                                  "  agents: {month: 9}\n").caps
    assert caps["cash"]["runs"] is False and caps["agents"]["runs"] is True
    assert caps["cash"]["pace"] is False and caps["agents"]["pace"] is True


def test_the_conformance_check_holds_a_source_without_limits_to_setting_none():
    class Sets(github_actions.GitHubActionsSpend):
        def set_limit(self, key, amount):
            return amount

    class Shows(github_actions.GitHubActionsSpend):
        def usage(self, since, until):
            return [Bill(b.key, b.since, b.until, b.cost, b.currency, limit=10.0, reset="monthly")
                    for b in super().usage(since, until)]
    fake = FakeGitHubBilling()
    make = lambda cls: (lambda writes: cls(budgets={"ci": "acme"}, transport=fake,   # noqa: E731
                                           env={"GITHUB_TOKEN": GH_TOKEN}, clock=lambda: day(10)))
    assert any("must raise NotImplementedError: it set one" in p for p in check_spend(make(Sets), NOV, day(10), "acme"))
    assert any("bills with no `limit`" in p for p in check_spend(make(Shows), NOV, day(10), "acme"))
    assert getattr(openrouter.OpenRouterSpend, "limits", True) is True     # OpenRouter holds a limit: unchanged


# --- the operating team's pack's caps -------------------------------------------------------------------------------------------
# the control plane at b01add45: tools/cost_watch.py GH_CAP_USD and `aws_line` (AWS has no cap: it reports once
# the account is billed more than $0.50 after credits and refunds, `aws_months` `billed`, from the month so far, never
# its pace), and policy/delegation.json `pots` with what they count (tools/delegation.py `burn()`: the paid steps the
# release guard approves, estimates, never bills; `credit_follows` names the pot an approved AWS step draws on).
# When any of them changes there, change the pack's prices.yml and this copy together.
CONTROL_PLANE = {"GH_CAP_USD": 10.0,
                 "aws_line": {"cap": None, "counts": "billed", "reports_past_usd": 0.5, "reads": "month so far"},
                 "pots": {"cash": {"month_usd": 50, "task_usd": 20}, "gpu": {"task_usd": 100}},
                 "pots_count": "approved steps", "credit_follows": {"azure": "cash", "aws": "cash"}}


def test_the_private_packs_caps_are_the_control_planes(tmp_path):
    pack = private_pack()
    text = (pack / "prices.yml").read_text()
    pol = rules(tmp_path, text)
    assert pol.prices == policy.load(PACKS / "default").prices        # the default pack's models, all of them
    bills = {b: c for b, c in pol.caps.items() if c["counts"] == "usage"}
    assert all(c["runs"] is False and c["task"] is None for c in bills.values()) and pol.currency == "USD"
    assert pol.caps["github-actions"]["month"] == CONTROL_PLANE["GH_CAP_USD"]
    # AWS as aws_line reads it: what is billed past the credits, at $0.50, on the month so far and never its pace
    line = CONTROL_PLANE["aws_line"]
    assert (line["counts"], line["reads"]) == ("billed", "month so far") and line["cap"] is None
    assert (pol.caps["aws"]["month"], pol.caps["aws"]["warn"], pol.caps["aws"]["pace"]) == \
        (line["reports_past_usd"], 1.0, False)
    assert inspect.signature(aws_costs.AwsCostsSpend).parameters["count"].default == line["counts"]
    assert set(bills) == {"github-actions", "aws"} and "`count: billed`" in text
    # the rules that run count no pots yet: their prices.yml leaves the control plane's out (STK-3042 B66), so no budget
    # counts approved steps there (core.spend's pots are held by the default pack's tests)
    assert not [b for b, c in pol.caps.items() if c["counts"] == "approved"]


# --- every bill a connection reads (STK-3615) ----------------------------------------------------------------------------
# A bill no budget counts is still spend the team had: one row per key and period in its own currency, with no `budget`,
# so no budget counts it (the control plane's cost_watch.py `fact_rows` wrote each provider's facts whatever its pots,
# EUR apart from USD).
class Days:
    """A day source: each key's bill each UTC day in `currency`, `amount` a day."""
    period = "day"
    limits = False

    def __init__(self, name: str, budgets: dict, keys: dict, reprices: bool = False) -> None:
        self.name, self.budgets, self.keys, self.reprices = name, budgets, keys, reprices
        self.calls = 0

    def usage(self, since, until):
        from mandately.adapters.base import utc_days
        self.calls += 1
        return [Bill(k, lo, hi, amount, cur) for lo, hi in utc_days(since, until) for k, (amount, cur) in
                self.keys.items()]


def bills_of(led, name: str) -> dict:
    return {r.id: r for r in led.rows(kind="spend") if r.id.startswith(f"bill:{name}:")}


def test_a_bill_in_another_currency_is_a_row_in_its_own_currency_that_no_budget_counts(pol):
    led = SQLiteLedger()
    src = Days("azure", {"aws": "sub"}, {"sub": (2.5, "EUR")})
    failed = spend.run(None, pol, led, day(3), None, False, sources=[src])
    assert failed == ["spend azure: sub bills in EUR, and prices.yml counts in USD, so its bill is left out of aws"]
    row = led.get("bill:azure:sub:2026-11-02")
    assert (row.cost, row.data["currency"], row.data["period"], row.data["key"]) == (2.5, "EUR", "day", "sub")
    assert "budget" not in row.data
    assert len(bills_of(led, "azure")) == 3                         # the 1st, the 2nd and the 3rd so far
    assert led.get("spend:aws:2026-11").data["mtd"] == 0.0           # no budget counts a euro
    [t] = [t for t in led.transitions(row.id)]
    assert t.reason == "azure bills sub in EUR, which no budget counts."


def test_a_usd_key_no_budget_names_is_a_row_and_counts_in_no_budget(pol):
    led = SQLiteLedger()
    src = Days("tools", {"ci": "acme"}, {"acme": (1.0, "USD"), "other": (7.0, "USD")})
    assert spend.run(None, pol, led, day(3), None, False, sources=[src]) == []      # an unnamed key is no line
    rows = bills_of(led, "tools")
    assert rows["bill:tools:other:2026-11-01"].cost == 7.0 and "budget" not in rows["bill:tools:other:2026-11-01"].data
    assert rows["bill:tools:acme:2026-11-01"].data["budget"] == "ci"           # a budgeted key counts, as before
    assert led.get("spend:ci:2026-11").data["mtd"] == 3.0                       # acme's three days, never other's
    assert led.get("spend:aws:2026-11").data["mtd"] == 0.0


def test_a_connection_with_no_budgets_reads_and_writes_its_rows(pol):
    led = SQLiteLedger()
    src = Days("hetzner", {}, {"prod": (0.5, "EUR")})
    assert spend.run(None, pol, led, day(3), None, False, sources=[src]) == []
    assert src.calls == 1 and len(bills_of(led, "hetzner")) == 3
    assert spend.READ + "hetzner" in led.marks(spend.READ)                    # a read to miss: silence is watched
    spend.run(None, pol, led, day(3, 15), None, False, sources=[src])
    assert src.calls == 1                                                     # once a UTC day, as every connection


def test_bills_are_read_without_any_cap(tmp_path):
    bare = rules(tmp_path, (PACKS / "default" / "prices.yml").read_text())
    led = SQLiteLedger()
    assert spend.run(None, bare, led, day(3), None, False, sources=[Days("tools", {}, {"acme": (1.0, "USD")})]) == []
    assert len(bills_of(led, "tools")) == 3 and spend.current(bare, led, day(3)) == []


def test_a_reprices_connections_whole_day_with_no_budget_is_written_once(pol):
    led = SQLiteLedger()
    src = Days("hetzner", {}, {"prod": (0.5, "EUR")}, reprices=True)
    spend.run(None, pol, led, day(3), None, False, sources=[src])
    src.keys = {"prod": (0.1, "EUR")}                                         # a server deleted since
    spend.run(None, pol, led, day(4), None, False, sources=[src])
    rows = bills_of(led, "hetzner")
    assert [rows[f"bill:hetzner:prod:2026-11-0{d}"].cost for d in (1, 2, 3, 4)] == [0.5, 0.5, 0.1, 0.1]
    assert len([t for t in led.transitions() if t.row_id.startswith("bill:hetzner:")]) == 4    # one each


def test_month_close_and_retention_take_the_rows_no_budget_counts(pol):
    from mandately.core import retention
    led = SQLiteLedger()
    src = Days("azure", {}, {"sub": (2.5, "EUR")})
    spend.run(None, pol, led, day(30), None, False, sources=[src])
    nov = led.get("bill:azure:sub:2026-11-30")
    assert nov.closed is None
    dec = datetime(2026, 12, 2, 9, tzinfo=timezone.utc)
    spend.run(None, pol, led, dec, None, False, sources=[src])
    nov = led.get("bill:azure:sub:2026-11-30")
    assert (nov.state, nov.closed, nov.outcome) == ("closed", datetime(2026, 12, 1, tzinfo=timezone.utc), "month ended")
    kept = dataclasses.replace(pol, retention={"spend": 30})
    gone = {r.row_id for r in retention.due(kept, led, now=datetime(2027, 1, 5, tzinfo=timezone.utc))}
    assert nov.id in gone and "bill:azure:sub:2026-12-01" not in gone
    retention.apply(kept, led, now=datetime(2027, 1, 5, tzinfo=timezone.utc))
    src.calls = 0
    spend.run(None, pol, led, datetime(2027, 1, 6, 9, tzinfo=timezone.utc), None, False, sources=[src])
    assert led.get(nov.id) is None                                            # removed, never written again


def test_the_cost_per_merged_change_leaves_out_a_bill_in_another_currency_and_names_it(pol):
    from mandately.core import engine, metrics
    from mandately.core.events import Actor, Event
    led = SQLiteLedger()
    bot = Actor(MANDATELY.id, "Mandately")
    for n in (1, 2):
        engine.apply(Event("git", "pr.merged", day(n + 2), f"o/api#{n}", bot,
                           {"paths": ["src/a.py"], "sha": str(n) * 40}), pol, led)
    spend.run(None, pol, led, day(3), None, False,
              sources=[Days("tools", {"ci": "acme"}, {"acme": (1.0, "USD"), "other": (3.0, "USD")}),
                       Days("azure", {}, {"sub": (100.0, "EUR")})])
    led.put(Row(id="bill:old:k:2026-11-01", kind="spend", state="billed", opened=NOV, updated=day(3), cost=2.0,
                data={"budget": "ci"}))                                       # a row from before `currency`: counted
    m = metrics.measure(pol, led, NOV, day(11, 0))
    assert m["cost_per_merged_change"] == round((3 * 1.0 + 3 * 3.0 + 2.0) / 2, 2)
    assert m["spend_other_currency"] == {"EUR": 300.0}
    from mandately.cli import overview
    [tile] = [t for t in overview.numbers(pol, led, None, day(5)) if t["key"] == "cost_per_merged_change"]
    assert "left out: 200 EUR in another currency" in tile["sub"]   # the week from Monday 2 November: the 1st is before


class MonthSoFar(Days):
    """A month source (OpenRouter's shape): one bill per key for the month so far, `amount` a day, read again each
    day."""
    period = "month"

    def usage(self, since, until):
        return [Bill(k, since, until, amount * (until - since).total_seconds() / 86400, cur)
                for k, (amount, cur) in self.keys.items()]


@pytest.mark.parametrize("source", [Days, MonthSoFar])
def test_the_cost_per_merged_change_counts_a_bill_in_the_days_it_covers_not_when_it_was_last_read(pol, source):
    """A month's bills are read again each day, and closed when it ends. A week's cost is the bills for its own days:
    counted when last read, every week but the latest has no cost and the latest holds the month's."""
    from mandately.core import engine, metrics
    from mandately.core.events import Actor, Event
    led = SQLiteLedger()
    bot = Actor(MANDATELY.id, "Mandately")
    for n in (2, 9, 16, 23):                                                  # one change merged a week
        engine.apply(Event("git", "pr.merged", day(n), f"o/api#{n}", bot,
                           {"paths": ["src/a.py"], "sha": f"{n:040d}"}), pol, led)
    src = source("tools", {}, {"acme": (2.0, "USD")})
    for n in range(1, 32):                                                    # every day of November, then 1 December
        spend.run(None, pol, led, day(n), None, False, sources=[src])
    weeks = [metrics.measure(pol, led, day(n, 0), day(n + 7, 0))["cost_per_merged_change"] for n in (1, 8, 15, 22)]
    assert weeks == [14.0] * 4                                                # seven days at 2 USD, one change
