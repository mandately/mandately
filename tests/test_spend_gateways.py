"""The model gateways' spend connections (STK-3011): Portkey, LiteLLM, Azure OpenAI and Anthropic, each against its
routes in memory. The response shapes follow each provider's API reference (Portkey's admin API, LiteLLM's proxy
endpoints, Azure Cost Management and Cognitive Services, Anthropic's Admin API); the contents are made up, and no test
calls a provider: a live call is spend."""
from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters import anthropic, azure_costs, azure_openai, litellm, openai, portkey
from mandately.adapters.base import WritesOff
from mandately.adapters.conformance import check_spend
from mandately.adapters.http import HttpError, NotConnected
from mandately.core import health, spend
from mandately.core.ledger import SQLiteLedger

from test_spend import NOV, PACKS, day, pol  # noqa: F401 - pol is a fixture
from test_spend_bills import rules

OCT = datetime(2026, 10, 1, tzinfo=timezone.utc)
SECRET = "made-up-secret"


def query(url: str) -> tuple[str, dict]:
    u = urllib.parse.urlsplit(url)
    return u.path, dict(urllib.parse.parse_qsl(u.query))


def at(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class Fake:
    """A provider's routes in memory: each call kept, the token checked first."""

    header, token = "Authorization", f"Bearer {SECRET}"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict, object]] = []
        self.fail = False

    def __call__(self, method, url, headers, body):
        path, q = query(url)
        self.calls.append((method, path, q, json.loads(body) if body and body[:1] == b"{" else body))
        if headers.get(self.header) != self.token:
            return 401, {}, b'{"error": "made-up unauthorised"}'
        if self.fail:
            return 400, {}, b'{"error": "made-up refusal"}'
        got = self.route(method, url, path, q, json.loads(body) if body else None)
        return (200, {}, json.dumps(got).encode()) if got is not None else (404, {}, b'{"error": "not found"}')

    def writes(self) -> list:
        """The calls that change something: never Azure's cost query or its sign-in, which read."""
        return [(m, p, b) for m, p, _, b in self.calls
                if m in ("PUT", "POST", "PATCH") and not p.endswith(("/query", "/token"))]


# --- Portkey ----------------------------------------------------------------------------------------------------------
class FakePortkey(Fake):
    """Virtual keys (pages of 2 whatever the size asked), each one's cost in cents by when it was spent."""

    header, token = "x-portkey-api-key", SECRET

    def __init__(self, *keys: dict) -> None:
        super().__init__()
        self.keys = [dict(k) for k in keys]
        self.spent: dict[str, list[tuple[datetime, float]]] = {}

    def route(self, method, url, path, q, body):
        if method == "GET" and path == "/v1/virtual-keys":
            page = int(q["current_page"])
            return {"object": "list", "total": len(self.keys), "data": self.keys[2 * page:2 * page + 2]}
        if method == "GET" and path == "/v1/analytics/graphs/cost":
            assert "workspace_slug" in q or q.get("include_all_workspaces") == "true"
            lo, hi = at(q["time_of_generation_min"]), at(q["time_of_generation_max"])
            cents = sum(c for when, c in self.spent.get(q["virtual_keys"], []) if lo <= when < hi)
            return {"summary": {"total": cents, "avg": 0}, "data_points": [], "object": "analytics-graph"}
        m = re.fullmatch(r"/v1/virtual-keys/([a-z0-9-]+)", path)
        if method == "PUT" and m:
            k = next((k for k in self.keys if k["slug"] == m.group(1)), None)
            if k is None:
                return None
            k["usage_limits"] = {**(k.get("usage_limits") or {}), "periodic_reset_days": None, **body["usage_limits"]}
            return {"success": True, "data": {}}
        return None


def vkey(name: str, slug: str, limit: float | None = None, reset: str | None = None, kind: str = "cost") -> dict:
    return {"name": name, "slug": slug, "status": "active", "note": None, "object": "virtual-key",
            "usage_limits": None if limit is None else {"credit_limit": limit, "type": kind, "alert_threshold": None,
                                                        "periodic_reset": reset, "periodic_reset_days": None},
            "created_at": "2026-09-01T10:00:00Z", "model_config": {}, "rate_limits": []}


def three_vkeys(limit: float | None = None, reset: str | None = None) -> FakePortkey:
    fake = FakePortkey(vkey("mandately-agents", "agents-1a2b", limit, reset), vkey("ci", "ci-3c4d"),
                       vkey("old", "old-5e6f"))
    fake.spent = {"agents-1a2b": [(day(3), 1800.0), (day(9), 1200.0), (OCT + timedelta(days=20), 999.0)],
                  "ci-3c4d": [(day(2), 425.0)]}
    return fake


def gate(fake: FakePortkey, writes: bool = False, when: datetime | None = None, budgets: dict | None = None,
         **kw) -> portkey.PortkeySpend:
    return portkey.PortkeySpend(budgets={"agents": "mandately-agents"} if budgets is None else budgets, writes=writes,
                                transport=fake, clock=lambda: when or day(10), env={"PORTKEY_ADMIN_KEY": SECRET}, **kw)


def test_the_portkey_connection_conforms():
    fake = three_vkeys()
    assert check_spend(lambda writes: gate(fake, writes), NOV, day(10), "mandately-agents") == []
    assert fake.keys[0]["usage_limits"]["credit_limit"] == 12          # 12.5 asked: whole dollars, never above


def test_portkey_bills_each_virtual_key_by_month_in_dollars_from_cents_every_page():
    fake = three_vkeys(250, "monthly")
    bills = gate(fake).usage(OCT, day(10))
    assert [(b.key, b.since, b.until, b.cost, b.limit, b.reset) for b in bills] == [
        ("ci", OCT, NOV, 0.0, None, None), ("mandately-agents", OCT, NOV, 9.99, 250.0, "monthly"),
        ("old", OCT, NOV, 0.0, None, None),
        ("ci", NOV, day(10), 4.25, None, None), ("mandately-agents", NOV, day(10), 30.0, 250.0, "monthly"),
        ("old", NOV, day(10), 0.0, None, None)]
    assert [q["current_page"] for m, p, q, _ in fake.calls if p == "/v1/virtual-keys"] == ["0", "1"]
    assert gate(fake).usage(NOV + timedelta(hours=1), day(10)) == []    # no month starts inside the window
    gate(fake, workspace="agents-ws").usage(NOV, day(10))
    assert {q.get("workspace_slug") for m, p, q, _ in fake.calls[-3:]} == {"agents-ws"}


def test_a_portkey_cap_is_set_in_whole_dollars_monthly_and_a_token_limit_a_person_set_stays(pol):  # noqa: F811
    fake = three_vkeys(250, "weekly")
    assert spend.run(None, pol, SQLiteLedger(), day(10), None, True, sources=[gate(fake, writes=True)]) == []
    [(method, path, body)] = fake.writes()
    assert (method, path) == ("PUT", "/v1/virtual-keys/agents-1a2b")
    assert body == {"usage_limits": {"credit_limit": 100, "type": "cost", "periodic_reset": "monthly"}}
    tokens = FakePortkey(vkey("mandately-agents", "agents-1a2b", 5000, "monthly", kind="tokens"))
    failed = spend.run(None, pol, SQLiteLedger(), day(10), None, True, sources=[gate(tokens, writes=True)])
    assert failed == ["spend portkey: the limit of mandately-agents was not set: portkey: the virtual key "
                      "mandately-agents has a token limit, which stays"] and tokens.writes() == []
    with pytest.raises(ValueError, match="whole USD, 1 or more"):
        gate(three_vkeys(), writes=True).set_limit("mandately-agents", 0.5)
    with pytest.raises(WritesOff):
        gate(three_vkeys()).set_limit("mandately-agents", 100)


def test_two_portkey_keys_of_one_name_are_told_apart_and_the_key_goes_only_to_its_host():
    fake = FakePortkey(vkey("shared", "shared-1"), vkey("shared", "shared-2"))
    assert [b.key for b in gate(fake, budgets={}).usage(NOV, day(10))] == ["shared#shared-1", "shared#shared-2"]
    with pytest.raises(ValueError, match="more than one virtual key is called shared"):
        gate(fake, budgets={"agents": "shared"}).usage(NOV, day(10))
    with pytest.raises(NotConnected, match="PORTKEY_ADMIN_KEY"):
        portkey.PortkeySpend(env={})
    with pytest.raises(NotConnected, match="names https://portkey.example, but"):
        portkey.PortkeySpend(url="https://portkey.example/v1", env={"PORTKEY_ADMIN_KEY": SECRET})
    own = portkey.PortkeySpend(url="https://pk.acme.dev/v1", env={"PORTKEY_ADMIN_KEY": SECRET,
                                                                  "PORTKEY_API_URL": "https://pk.acme.dev/v1"})
    assert own.http.base == "https://pk.acme.dev/v1"


# --- LiteLLM ----------------------------------------------------------------------------------------------------------
PROXY = "https://llm.acme.dev"


class FakeLiteLLM(Fake):
    """A LiteLLM proxy's keys (pages of 2) and its daily activity (pages of 3 days), and /key/update."""

    def __init__(self, *keys: dict) -> None:
        super().__init__()
        self.keys = [dict(k) for k in keys]
        self.spent: dict[str, dict[str, float]] = {}        # day -> {key hash: spend}
        self.key_limit: int | None = None

    def route(self, method, url, path, q, body):
        if method == "GET" and path == "/key/list":
            assert q["return_full_object"] == "true"
            page = int(q["page"])
            return {"keys": self.keys[2 * (page - 1):2 * page], "total_count": len(self.keys), "current_page": page,
                    "total_pages": max(1, -(-len(self.keys) // 2))}
        if method == "GET" and path == "/user/daily/activity":
            days = sorted(d for d in self.spent if q["start_date"] <= d <= q["end_date"])
            page = int(q["page"])
            shown = days[3 * (page - 1):3 * page]
            alias = {k["token"]: k.get("key_alias") for k in self.keys}
            results = [{"date": d, "metrics": {"spend": sum(self.spent[d].values())},
                        "breakdown": {"api_keys": {h: {"metrics": {"spend": s}, "metadata": {"key_alias": alias.get(h)}}
                                                   for h, s in self.spent[d].items()}}} for d in shown]
            total = len({h for d in days for h in self.spent[d]})
            return {"results": results, "metadata": {"page": page, "total_pages": max(1, -(-len(days) // 3)),
                                                     "has_more": 3 * page < len(days), "api_key_limit": self.key_limit,
                                                     "total_api_keys": total}}
        if method == "POST" and path == "/key/update":
            k = next((k for k in self.keys if k["token"] == body["key"]), None)
            if k is None:
                return None
            k.update(max_budget=body["max_budget"], budget_duration=body["budget_duration"])
            return {"key": k["token"], "max_budget": body["max_budget"]}
        return None


def lkey(alias: str | None, n: int, limit: float | None = None, duration: str | None = None) -> dict:
    return {"token": f"{n:02d}" + "cd" * 31, "key_alias": alias, "key_name": f"sk-...{n:02d}ab", "spend": 999.0,
            "max_budget": limit, "budget_duration": duration, "models": [], "user_id": "u-1", "team_id": None}


def three_lkeys(limit: float | None = None, duration: str | None = None) -> FakeLiteLLM:
    fake = FakeLiteLLM(lkey("mandately-agents", 1, limit, duration), lkey(None, 2), lkey("old", 3))
    a, b = fake.keys[0]["token"], fake.keys[1]["token"]
    fake.spent = {"2026-10-31": {a: 7.0}, "2026-11-01": {a: 10.0}, "2026-11-02": {a: 5.0, b: 4.25},
                  "2026-11-05": {a: 14.0, "99" + "ef" * 31: 2.0}, "2026-11-10": {a: 1.0}}
    return fake


def proxy(fake: FakeLiteLLM, writes: bool = False, when: datetime | None = None,
          budgets: dict | None = None) -> litellm.LiteLLMSpend:
    return litellm.LiteLLMSpend(budgets={"agents": "mandately-agents"} if budgets is None else budgets, writes=writes,
                                transport=fake, clock=lambda: when or day(10),
                                env={"LITELLM_ADMIN_KEY": SECRET, "LITELLM_API_URL": PROXY})


def test_the_litellm_connection_conforms():
    fake = three_lkeys()
    assert check_spend(lambda writes: proxy(fake, writes), NOV, day(10), "mandately-agents") == []


def test_litellm_bills_each_key_from_its_daily_spend_with_its_budget_every_page():
    fake = three_lkeys(250.0, "30d")
    bills = proxy(fake).usage(NOV, day(10))
    assert [(b.key, b.cost, b.limit, b.reset) for b in bills] == [
        ("99efefef", 2.0, None, None),                   # a key since deleted, with no alias: by its hash
        ("mandately-agents", 30.0, 250.0, "monthly"), ("old", 0.0, None, None), ("sk-...02ab", 4.25, None, None)]
    assert all((b.since, b.until) == (NOV, day(10)) for b in bills)
    activity = [q for m, p, q, _ in fake.calls if p == "/user/daily/activity"]
    assert [(q["start_date"], q["end_date"], q["page"]) for q in activity] == [
        ("2026-11-01", "2026-11-10", "1"), ("2026-11-01", "2026-11-10", "2")]
    assert [q["page"] for m, p, q, _ in fake.calls if p == "/key/list"] == ["1", "2"]
    assert [(b.key, b.since, b.until, b.cost) for b in proxy(fake).usage(OCT, NOV) if b.cost] == [
        ("mandately-agents", OCT, NOV, 7.0)]


def test_a_litellm_breakdown_cut_short_is_a_failed_read_never_a_smaller_bill(pol):  # noqa: F811
    fake = three_lkeys()
    fake.key_limit = 2
    with pytest.raises(RuntimeError, match="gave 2 of 3 keys' spend"):
        proxy(fake).usage(NOV, day(10))
    led = SQLiteLedger()
    [failed] = spend.run(None, pol, led, day(10), None, False, sources=[proxy(fake)])
    assert failed.startswith("spend litellm: the bills were not read: litellm: the proxy gave 2 of 3")
    assert led.get("bill:litellm:mandately-agents:2026-11-01") is None


def test_a_litellm_cap_becomes_the_keys_monthly_budget_and_a_lower_one_stays(pol):  # noqa: F811
    fake, led = three_lkeys(250.0, "7d"), SQLiteLedger()
    assert spend.run(None, pol, led, day(10), None, True, sources=[proxy(fake, writes=True)]) == []
    assert fake.writes() == [("POST", "/key/update", {"key": fake.keys[0]["token"], "max_budget": 100,
                                                      "budget_duration": "30d"})]
    row = led.get("bill:litellm:mandately-agents:2026-11-01")
    assert (row.cost, row.data["limit"], row.data["reset"]) == (30.0, 100.0, "monthly")
    lower = three_lkeys(40.0, "30d")
    spend.run(None, pol, SQLiteLedger(), day(10), None, True, sources=[proxy(lower, writes=True)])
    assert lower.writes() == []
    with pytest.raises(WritesOff):
        proxy(three_lkeys()).set_limit("mandately-agents", 100)


def test_the_litellm_key_goes_only_to_its_proxy_and_both_must_be_set():
    for env in ({}, {"LITELLM_ADMIN_KEY": SECRET}, {"LITELLM_API_URL": PROXY}):
        with pytest.raises(NotConnected, match="LITELLM_ADMIN_KEY.*LITELLM_API_URL"):
            litellm.LiteLLMSpend(env=env)
    with pytest.raises(NotConnected, match="names https://other.example, but"):
        litellm.LiteLLMSpend(url="https://other.example", env={"LITELLM_ADMIN_KEY": SECRET, "LITELLM_API_URL": PROXY})
    fake = FakeLiteLLM(lkey("shared", 1), lkey("shared", 2))
    with pytest.raises(ValueError, match="more than one key is called shared"):
        proxy(fake, budgets={"agents": "shared"}).usage(NOV, day(10))


# --- Azure OpenAI -----------------------------------------------------------------------------------------------------
SUB = "11111111-2222-3333-4444-555555555555"
TENANT = "acme.onmicrosoft.com"
ACCESS = "made-up-access-token"


def rid(group: str, name: str) -> str:
    return f"/subscriptions/{SUB}/resourceGroups/{group}/providers/Microsoft.CognitiveServices/accounts/{name}"


class FakeAzure(Fake):
    """Entra ID's token route, the Cognitive Services account list (pages of 2) and Cost Management's query (pages of
    one row), on their two hosts."""

    token = f"Bearer {ACCESS}"

    def __init__(self, *accounts: tuple[str, str]) -> None:
        super().__init__()
        self.accounts = [{"id": rid(g, n), "name": n, "kind": "OpenAI", "location": "swedencentral"}
                         for g, n in accounts]
        self.costs: list[tuple[datetime, str, float, str]] = []   # (when, resource id, cost, currency)
        self.logins = 0

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        if u.netloc == "login.microsoftonline.com":
            form = dict(urllib.parse.parse_qsl(body.decode()))
            self.calls.append((method, u.path, {}, None))
            if u.path != f"/{TENANT}/oauth2/v2.0/token" or form != {
                    "grant_type": "client_credentials", "client_id": "app-1", "client_secret": SECRET,
                    "scope": "https://management.azure.com/.default"}:
                return 401, {}, b'{"error": "invalid_client"}'
            self.logins += 1
            return 200, {}, json.dumps({"token_type": "Bearer", "expires_in": 3599, "access_token": ACCESS}).encode()
        assert u.netloc == "management.azure.com" and SECRET not in url and SECRET.encode() not in (body or b"")
        return super().__call__(method, url, headers, body)

    def route(self, method, url, path, q, body):
        if method == "GET" and path == f"/subscriptions/{SUB}/providers/Microsoft.CognitiveServices/accounts":
            start = int(q.get("skip") or 0)
            more = start + 2 < len(self.accounts)
            nxt = f"https://management.azure.com{path}?api-version={q['api-version']}&skip={start + 2}"
            return {"value": self.accounts[start:start + 2], **({"nextLink": nxt} if more else {})}
        if method == "POST" and path == f"/subscriptions/{SUB}/providers/Microsoft.CostManagement/query":
            assert body["type"] == "ActualCost" and body["dataset"]["filter"]["dimensions"]["values"] == [
                "microsoft.cognitiveservices/accounts"]
            assert body["dataset"]["granularity"] == "Daily"
            lo, hi = at(body["timePeriod"]["from"]), at(body["timePeriod"]["to"])
            rows: dict[tuple[int, str, str], float] = {}
            for when, r, cost, cur in self.costs:
                if lo <= when < hi:
                    k = (int(f"{when:%Y%m%d}"), r.lower(), cur)
                    rows[k] = rows.get(k, 0.0) + cost
            rows_list = [[c, d, r, cur] for (d, r, cur), c in sorted(rows.items())]
            n = int(q.get("page") or 0)
            nxt = f"https://management.azure.com{path}?api-version={q['api-version']}&page={n + 1}"
            return {"properties": {"columns": [{"name": "Cost", "type": "Number"}, {"name": "UsageDate",
                                                                                  "type": "Number"},
                                               {"name": "ResourceId", "type": "String"},
                                               {"name": "Currency", "type": "String"}],
                                   "rows": rows_list[n:n + 1], "nextLink": nxt if n + 1 < len(rows_list) else None}}
        return None


def azure_fake() -> FakeAzure:
    fake = FakeAzure(("agents-rg", "acme-openai"), ("evals-rg", "acme-evals"), ("old-rg", "acme-old"))
    fake.costs = [(day(2), rid("agents-rg", "acme-openai"), 18.0, "EUR"), (day(8), rid("agents-rg", "acme-openai"),
                                                                          12.0, "EUR"),
                  (day(4), rid("evals-rg", "acme-evals"), 4.25, "EUR"),
                  (day(5), rid("gone-rg", "acme-gone"), 1.5, "EUR"),
                  (OCT + timedelta(days=3), rid("agents-rg", "acme-openai"), 9.0, "EUR")]
    return fake


def cloud(fake: FakeAzure, when: datetime | None = None, budgets: dict | None = None,
          currency: str = "EUR") -> azure_openai.AzureOpenAISpend:
    return azure_openai.AzureOpenAISpend(budgets={"agents": "acme-openai"} if budgets is None else budgets,
                                         subscription=SUB, currency=currency, transport=fake,
                                         clock=lambda: when or day(10),
                                         env={"AZURE_TENANT_ID": TENANT, "AZURE_CLIENT_ID": "app-1",
                                              "AZURE_CLIENT_SECRET": SECRET})


def test_the_azure_openai_connection_conforms():
    assert check_spend(lambda writes: cloud(azure_fake()), NOV, day(10), "acme-openai") == []


def months(bills: list) -> dict:
    """The bills summed by key and UTC month: what a budget's month reading counts."""
    out: dict = {}
    for b in bills:
        out[(b.key, f"{b.since:%Y-%m}")] = round(out.get((b.key, f"{b.since:%Y-%m}"), 0.0) + b.cost, 6)
    return out


def test_azure_bills_each_resource_by_day_in_its_currency_every_page_and_signs_in_once():
    fake = azure_fake()
    src = cloud(fake)
    bills = src.usage(OCT, day(10))
    assert months(bills) == {("acme-evals", "2026-10"): 0.0, ("acme-old", "2026-10"): 0.0,
                             ("acme-openai", "2026-10"): 9.0, ("acme-evals", "2026-11"): 4.25,
                             ("acme-gone#gone-rg", "2026-11"): 1.5, ("acme-old", "2026-11"): 0.0,
                             ("acme-openai", "2026-11"): 30.0}
    assert [(b.since, b.until, b.cost) for b in bills if b.key == "acme-openai" and b.cost] == [
        (OCT + timedelta(days=3), OCT + timedelta(days=4), 9.0), (day(2, 0), day(3, 0), 18.0),
        (day(8, 0), day(9, 0), 12.0)]
    assert {b.currency for b in bills} == {"EUR"} and all(b.limit is None and b.reset is None for b in bills)
    assert fake.logins == 1
    [first, *_] = [b for m, p, q, b in fake.calls if p.endswith("/query")]
    assert first["timePeriod"] == {"from": "2026-10-01T00:00:00Z", "to": "2026-11-10T09:00:00Z"}   # one query
    assert len([p for m, p, q, _ in fake.calls if p.endswith("/query")]) == 5       # its 5 rows, a page each


def test_azure_refuses_a_cost_in_another_currency_and_says_what_to_set():
    with pytest.raises(RuntimeError, match="bills in EUR, and the connection says USD: set `currency: EUR`"):
        cloud(azure_fake(), currency="USD").usage(NOV, day(10))
    for kw, said in (({"subscription": "not-a-guid"}, "a GUID"), ({"subscription": SUB, "env": {}},
                                                                   "AZURE_TENANT_ID, AZURE_CLIENT_ID")):
        with pytest.raises(NotConnected, match=said):
            azure_openai.AzureOpenAISpend(**{"env": {"AZURE_TENANT_ID": TENANT, "AZURE_CLIENT_ID": "a",
                                                     "AZURE_CLIENT_SECRET": "s"}, **kw})
    fake = FakeAzure(("a-rg", "shared"), ("b-rg", "shared"))
    assert sorted({b.key for b in cloud(fake, budgets={}).usage(NOV, day(10))}) == ["shared#a-rg", "shared#b-rg"]
    with pytest.raises(ValueError, match="more than one resource is called shared"):
        cloud(fake, budgets={"agents": "shared"}).usage(NOV, day(10))


# --- Azure, the whole subscription (STK-3600) -------------------------------------------------------------------------
class FakeAzureCosts(FakeAzure):
    """Cost Management's query grouped by ServiceName and ResourceGroupName, as the control plane's read_azure got it
    (cost_watch.py :1292: the columns Cost, UsageDate, ServiceName, ResourceGroupName and Currency), in pages of 2 rows;
    `limited` answers 429 that many times first, each with the headers in `limit_headers`."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[datetime, str, str, float, str]] = []     # (when, service, resource group, cost, currency)
        self.limited, self.limit_headers = 0, {}

    def __call__(self, method, url, headers, body):
        if self.limited and urllib.parse.urlsplit(url).path.endswith("/query"):
            self.limited -= 1
            self.calls.append((method, urllib.parse.urlsplit(url).path, {}, "429"))
            return 429, dict(self.limit_headers), b'{"error": {"code": "429", "message": "made-up too many requests"}}'
        return super().__call__(method, url, headers, body)

    def route(self, method, url, path, q, body):
        if method == "POST" and path == f"/subscriptions/{SUB}/providers/Microsoft.CostManagement/query":
            assert body["type"] == "ActualCost" and body["dataset"]["granularity"] == "Daily"
            assert body["dataset"]["grouping"] == [{"type": "Dimension", "name": "ServiceName"},
                                                   {"type": "Dimension", "name": "ResourceGroupName"}]
            assert "filter" not in body["dataset"]                          # the whole subscription
            lo, hi = at(body["timePeriod"]["from"]), at(body["timePeriod"]["to"])
            rows = [[c, int(f"{w:%Y%m%d}"), s, g, cur] for w, s, g, c, cur in sorted(self.rows) if lo <= w < hi]
            n = int(q.get("page") or 0)
            nxt = f"https://management.azure.com{path}?api-version={q['api-version']}&page={n + 1}"
            return {"properties": {"columns": [{"name": "Cost", "type": "Number"},
                                               {"name": "UsageDate", "type": "Number"},
                                               {"name": "ServiceName", "type": "String"},
                                               {"name": "ResourceGroupName", "type": "String"},
                                               {"name": "Currency", "type": "String"}],
                                   "rows": rows[2 * n:2 * n + 2], "nextLink": nxt if 2 * n + 2 < len(rows) else None}}
        return None


AI_PART = {"azure_openai": {"resource_group": "Acme-Product-RG", "services": "openai|foundry|cognitive"}}


def subscription_fake() -> FakeAzureCosts:
    fake = FakeAzureCosts()
    fake.rows = [(day(2), "Azure OpenAI", "acme-product-rg", 3.5, "EUR"),
                 (day(2), "Foundry Models", "acme-product-rg", 0.5, "EUR"),
                 (day(2), "Azure Database for PostgreSQL", "acme-product-rg", 1.25, "EUR"),   # not the AI part
                 (day(2), "Container Apps", "acme-platform-rg", 2.0, "EUR"),
                 (day(3), "Azure OpenAI", "acme-evals-rg", 1.0, "EUR"),        # another group: not the AI part
                 (day(3), "Bandwidth", "", 0.01, "EUR"),
                 (OCT + timedelta(days=30), "Container Apps", "acme-platform-rg", 7.0, "EUR")]
    return fake


def subscription(fake: FakeAzureCosts, when: datetime | None = None, **kw) -> azure_costs.AzureCostsSpend:
    kw = {"budgets": {"azure": SUB}, "currency": "EUR", "parts": AI_PART, **kw}
    return azure_costs.AzureCostsSpend(transport=fake, clock=lambda: when or day(4),
                                       env={"AZURE_TENANT_ID": TENANT, "AZURE_CLIENT_ID": "app-1",
                                            "AZURE_CLIENT_SECRET": SECRET}, **kw)


def test_the_azure_costs_connection_conforms():
    assert check_spend(lambda writes: subscription(subscription_fake()), NOV, day(4), SUB) == []


def test_azure_costs_bills_the_subscription_by_day_with_each_service_and_group_and_the_ai_part():
    fake = subscription_fake()
    bills = subscription(fake).usage(OCT + timedelta(days=30), day(4))
    assert [(f"{b.since:%m-%d}", b.until - b.since, b.key, b.cost, b.currency) for b in bills] == [
        ("10-31", timedelta(days=1), SUB, 7.0, "EUR"), ("11-01", timedelta(days=1), SUB, 0.0, "EUR"),
        ("11-02", timedelta(days=1), SUB, 7.25, "EUR"), ("11-03", timedelta(days=1), SUB, 1.01, "EUR"),
        ("11-04", timedelta(hours=9), SUB, 0.0, "EUR")]          # every day of the read, today's so far
    by_day = {f"{b.since:%m-%d}": b.parts for b in bills}
    assert by_day["11-02"] == {"Azure OpenAI:acme-product-rg": 3.5, "Foundry Models:acme-product-rg": 0.5,
                               "Azure Database for PostgreSQL:acme-product-rg": 1.25,
                               "Container Apps:acme-platform-rg": 2.0, "azure_openai": 4.0}
    assert by_day["11-03"] == {"Azure OpenAI:acme-evals-rg": 1.0, "Bandwidth:?": 0.01, "azure_openai": 0.0}
    assert by_day["11-01"] == {"azure_openai": 0.0}
    queries = [b for m, p, q, b in fake.calls if p.endswith("/query")]
    assert queries[0]["timePeriod"] == {"from": "2026-10-31T00:00:00Z", "to": "2026-11-04T09:00:00Z"}   # one query,
    assert len(queries) == 4 and fake.logins == 1                                   # its 7 rows in pages of 2
    assert fake.writes() == [] and all(b.limit is None and b.reset is None for b in bills)
    with pytest.raises(NotImplementedError, match="no spending limit"):
        subscription(fake).set_limit(SUB, 10)


def test_azure_costs_waits_out_a_429_as_the_control_plane_did_then_reads():
    fake = subscription_fake()
    fake.limited = 2
    src = subscription(fake)
    waits: list[float] = []
    src.http.sleep = waits.append
    assert sum(b.cost for b in src.usage(NOV, day(4))) == pytest.approx(8.26)
    assert waits == [30.0, 60.0]                        # read_azure's 30 * (n + 1), cost_watch.py :1310
    fake.limited, fake.limit_headers = 1, {"x-ms-ratelimit-microsoft.costmanagement-qpu-retry-after": "12",
                                           "x-ms-ratelimit-microsoft.costmanagement-entity-retry-after": "45"}
    src.usage(NOV, day(4))
    assert waits[2:] == [45.0]                          # Cost Management's own longest wait, when it says one
    fake.limited, fake.limit_headers = 1, {"retry-after": "5"}
    src.usage(NOV, day(4))
    assert waits[3:] == [5.0]
    fake.limited, fake.limit_headers = 9, {}
    with pytest.raises(HttpError):                      # a limit that outlasts the client's retries fails the read
        src.usage(NOV, day(4))


def test_azure_costs_refuses_settings_it_cannot_read_and_keeps_the_streak_as_the_teams_rule():
    fake = subscription_fake()
    src = subscription(fake, streak={"services": 5, "min": 1, "days": 60})
    assert src.streak == {"services": 5, "min": 1, "days": 60}
    assert subscription(fake).streak is None
    for kw, said in (({"budgets": {"azure": "not-a-guid"}}, "a GUID"),
                     ({"budgets": {"azure": SUB, "other": SUB.upper()}}, "one subscription for two budgets"),
                     ({"currency": "euro"}, "`currency`"),
                     ({"parts": {"Azure OpenAI": {"services": "openai"}}}, "lower case letters"),
                     ({"parts": {"ai": {"group": "x"}}}, "names each part"),
                     ({"parts": {"ai": {}}}, "names each part"),
                     ({"parts": {"ai": {"services": "("}}}, "not a regular expression"),
                     ({"streak": {"services": 5, "min": 1}}, "`streak`"),
                     ({"streak": {"services": 5, "min": -1, "days": 60}}, "`streak`"),
                     ({"streak": {"services": True, "min": 1, "days": 60}}, "`streak`")):
        with pytest.raises(NotConnected, match=said):
            subscription(fake, **kw)
    with pytest.raises(NotConnected, match="no service principal"):
        azure_costs.AzureCostsSpend(budgets={"azure": SUB}, env={})
    with pytest.raises(RuntimeError, match="bills in EUR, and the connection says USD: set `currency: EUR`"):
        subscription(fake, currency="USD").usage(NOV, day(4))


def test_the_subscriptions_days_land_on_the_ledger_with_their_parts_and_count_in_its_budget(tmp_path):
    pol = rules(tmp_path, (PACKS / "default" / "prices.yml").read_text().replace("currency: USD", "currency: EUR")
                + "caps:\n  azure:\n    month: 100\n    runs: false\n")
    led = SQLiteLedger()
    assert spend.run(None, pol, led, day(4), None, False, sources=[subscription(subscription_fake())]) == []
    row = led.get(f"bill:azure_costs:{SUB}:2026-11-02")
    assert (row.cost, row.data["budget"], row.data["period"], row.data["currency"]) == (7.25, "azure", "day", "EUR")
    assert row.data["parts"]["azure_openai"] == 4.0 and row.data["parts"]["Container Apps:acme-platform-rg"] == 2.0
    assert len([r for r in led.rows(kind="spend") if r.id.startswith("bill:azure_costs:")]) == 4    # 11-01 to 11-04
    assert led.get("spend:azure:2026-11").data["mtd"] == pytest.approx(8.26)


# --- Anthropic --------------------------------------------------------------------------------------------------------
class FakeAnthropic(Fake):
    """The Admin API's workspaces (pages of 1) and its cost report by workspace (pages of 4 daily buckets)."""

    header, token = "x-api-key", SECRET

    def __init__(self, *workspaces: tuple[str, str]) -> None:
        super().__init__()
        self.workspaces = [{"id": i, "name": n, "type": "workspace", "archived_at": None} for i, n in workspaces]
        self.cents: dict[str, dict[str | None, float]] = {}      # day -> {workspace id: cents}

    def route(self, method, url, path, q, body):
        if method == "GET" and path == "/v1/organizations/workspaces":
            assert q["include_archived"] == "true"
            ids = [w["id"] for w in self.workspaces]
            start = ids.index(q["after_id"]) + 1 if q.get("after_id") else 0
            page = self.workspaces[start:start + 1]
            return {"data": page, "has_more": start + 1 < len(ids), "first_id": page[0]["id"] if page else None,
                    "last_id": page[-1]["id"] if page else None}
        if method == "GET" and path == "/v1/organizations/cost_report":
            assert q["group_by[]"] == "workspace_id" and q["bucket_width"] == "1d"
            lo, hi = at(q["starting_at"]), at(q["ending_at"])
            buckets, d = [], lo
            while d + timedelta(days=1) <= hi:
                key = f"{d:%Y-%m-%d}"
                buckets.append({"starting_at": f"{d:%Y-%m-%dT%H:%M:%SZ}",
                                "ending_at": f"{d + timedelta(days=1):%Y-%m-%dT%H:%M:%SZ}",
                                "results": [{"amount": str(c), "currency": "USD", "workspace_id": w,
                                             "description": None, "cost_type": None, "model": None, "token_type": None}
                                            for w, c in (self.cents.get(key) or {}).items()]})
                d += timedelta(days=1)
            n = int(q.get("page") or 0)
            return {"data": buckets[4 * n:4 * n + 4], "has_more": 4 * n + 4 < len(buckets),
                    "next_page": str(n + 1) if 4 * n + 4 < len(buckets) else None}
        return None


def org() -> FakeAnthropic:
    fake = FakeAnthropic(("wrkspc_01AGENTS", "mandately-agents"), ("wrkspc_01EVALS", "evals"))
    fake.cents = {"2026-10-31": {"wrkspc_01AGENTS": 700.0}, "2026-11-01": {"wrkspc_01AGENTS": "1000.50"},
                  "2026-11-04": {"wrkspc_01AGENTS": 999.5, None: 250.0},
                  "2026-11-10": {"wrkspc_01AGENTS": 1000.0, "wrkspc_01EVALS": 425.0}}
    return fake


def claude(fake: FakeAnthropic, when: datetime | None = None, budgets: dict | None = None) -> anthropic.AnthropicSpend:
    return anthropic.AnthropicSpend(budgets={"agents": "mandately-agents"} if budgets is None else budgets,
                                    transport=fake, clock=lambda: when or day(10), env={"ANTHROPIC_ADMIN_KEY": SECRET})


def test_the_anthropic_connection_conforms():
    assert check_spend(lambda writes: claude(org()), NOV, day(10), "mandately-agents") == []


def test_anthropic_bills_each_workspace_in_dollars_from_cents_with_todays_bucket_and_the_default_one():
    fake = org()
    bills = claude(fake).usage(OCT, day(10))         # the 10th, 09:00: today's bucket so far is in
    assert months(bills) == {("Default", "2026-10"): 0.0, ("evals", "2026-10"): 0.0,
                             ("mandately-agents", "2026-10"): 7.0, ("Default", "2026-11"): 2.5,
                             ("evals", "2026-11"): 4.25, ("mandately-agents", "2026-11"): 30.0}
    assert len(bills) == 3 * (31 + 10)               # each workspace each day, 0 when it cost nothing
    assert [(b.key, b.since, b.until, b.cost) for b in bills if b.cost and b.since >= NOV] == [
        ("mandately-agents", NOV, day(2, 0), 10.005), ("Default", day(4, 0), day(5, 0), 2.5),
        ("mandately-agents", day(4, 0), day(5, 0), 9.995), ("evals", day(10, 0), day(10), 4.25),
        ("mandately-agents", day(10, 0), day(10), 10.0)]
    reports = [q for m, p, q, _ in fake.calls if p.endswith("/cost_report")]
    assert [(q["starting_at"], q["ending_at"], q.get("page")) for q in reports] == [
        ("2026-10-01T00:00:00Z", "2026-11-01T00:00:00Z", None)] + [
        ("2026-10-01T00:00:00Z", "2026-11-01T00:00:00Z", str(n)) for n in range(1, 8)] + [
        ("2026-11-01T00:00:00Z", "2026-11-11T00:00:00Z", None), ("2026-11-01T00:00:00Z", "2026-11-11T00:00:00Z", "1"),
        ("2026-11-01T00:00:00Z", "2026-11-11T00:00:00Z", "2")]
    with pytest.raises(NotConnected, match="ANTHROPIC_ADMIN_KEY"):
        anthropic.AnthropicSpend(env={})
    twins = FakeAnthropic(("wrkspc_01AAAAAAAA", "shared"), ("wrkspc_01BBBBBBBB", "shared"))
    with pytest.raises(ValueError, match="more than one workspace is called shared"):
        claude(twins, budgets={"agents": "shared"}).usage(NOV, day(10))


# --- the gateways that hold no limit: a cap reached is raised on health -----------------------------------------------
@pytest.mark.parametrize("make", [lambda: claude(org()), lambda: cloud(azure_fake(), budgets={"agents": "acme-openai"},
                                                                        currency="USD")])
def test_a_cap_reached_where_the_gateway_holds_no_limit_is_raised_on_health_and_nothing_set(pol, make):  # noqa: F811
    src = make()
    fake = src.transport if isinstance(src, azure_openai.Azure) else src.http.transport     # Azure wraps its 429s
    if isinstance(fake, FakeAzure):
        fake.costs = [(day(2), rid("agents-rg", "acme-openai"), 104.5, "USD")]
    else:
        fake.cents = {"2026-11-04": {"wrkspc_01AGENTS": 10_450.0}}
    led = SQLiteLedger()
    assert spend.run(None, pol, led, day(10), None, True, sources=[src]) == []
    assert getattr(fake, "writes")() == []
    row = led.get("spend:agents:2026-11")
    assert row.state == "past_cap" and row.data["mtd"] == pytest.approx(104.5)
    found = {f.kind: f for f in health.check(pol, led, day(10), day(9))}
    assert found["over_cap"].data["budgets"] == [{"budget": "agents", "mtd": pytest.approx(104.5), "cap": 100,
                                                  "currency": "USD"}]


# --- the docs name each connection's settings and tokens --------------------------------------------------------------
def test_each_gateway_is_in_the_adapters_readme_and_names_its_class():
    readme = (Path(__file__).resolve().parents[1] / "src" / "mandately" / "adapters" / "README.md").read_text()
    for mod, kind in ((portkey, "portkey"), (litellm, "litellm"), (azure_openai, "azure_openai"),
                      (azure_costs, "azure_costs"), (anthropic, "anthropic"), (openai, "openai")):
        assert f"| `{kind}` |" in readme, kind
        assert getattr(mod, mod.ADAPTER).name == kind


def test_the_azure_costs_rules_load_through_their_schema_and_build_the_connection(tmp_path, monkeypatch):
    from mandately.cli import local
    rules_dir = tmp_path / ".mandately"
    rules_dir.mkdir()
    entry = (f"spend:\n  kind: azure_costs\n  currency: EUR\n  budgets:\n    azure: {SUB}\n"
             "  parts:\n    azure_openai: {resource_group: acme-product-rg, services: \"openai|foundry\"}\n")
    for k, v in (("AZURE_TENANT_ID", TENANT), ("AZURE_CLIENT_ID", "app-1"), ("AZURE_CLIENT_SECRET", SECRET)):
        monkeypatch.setenv(k, v)
    (rules_dir / "connections.yml").write_text("git:\n  kind: github\n  repos: [wx/api]\n" + entry
                                               + "  streak: {services: 5, min: 1, days: 60}\n")
    [(where, cfg)] = local.spend_entries(local.load_connections(rules_dir)["spend"])
    src = local.build_adapter(where, cfg)
    assert isinstance(src, azure_costs.AzureCostsSpend) and src.streak == {"services": 5, "min": 1, "days": 60}
    assert src.budgets == {"azure": SUB} and list(src.parts) == ["azure_openai"]
    for bad, said in (("  streak: {services: 5, min: 1}\n", "days"), ("  streak: {services: 5, min: 1, days: 60, "
                                                                       "warn: 1.2}\n", "warn"),
                      ("  parts:\n    ai: {group: x}\n", "group")):
        (rules_dir / "connections.yml").write_text("git:\n  kind: github\n  repos: [wx/api]\n"
                                                   + entry.split("  parts:")[0] + bad)
        with pytest.raises(local.CliError, match=said):
            local.load_connections(rules_dir)
