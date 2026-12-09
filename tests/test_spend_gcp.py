"""Google Cloud's bill from the Cloud Billing export to BigQuery (STK-3599): Gemini's services and the rest of Google
Cloud, each UTC usage day, against Google's token endpoint and BigQuery's query routes in memory. The response shapes
follow Google's OAuth 2.0 service account flow and BigQuery's jobs.query and jobs.getQueryResults; the contents are
made up, and no test calls Google: a live query is spend."""
from __future__ import annotations

import base64
import json
import subprocess
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters import gcp_costs, needs
from mandately.adapters.conformance import check_spend
from mandately.adapters.http import HttpError, NotConnected
from mandately.cli import local
from mandately.core import health, spend
from mandately.core.ledger import SQLiteLedger

from test_spend import NOV, day, pol  # noqa: F401 - pol is a fixture

OCT = datetime(2026, 10, 1, tzinfo=timezone.utc)
TOKEN = "ya29.made-up-access-token"
TABLE = "acme-billing.billing.gcp_billing_export_v1_000000_AAAAAA_BBBBBB"
GEMINI = "gemini|generative language|vertex ai"         # the control plane's GEMINI_SERVICES, cost_watch.py:518


def b64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@pytest.fixture(scope="module")
def keys(tmp_path_factory) -> tuple[Path, Path]:
    """A made-up service account's key file (its private key made here by openssl), and its public key."""
    d = tmp_path_factory.mktemp("gcp")
    pem, pub = d / "account.pem", d / "account.pub"
    subprocess.run(["openssl", "genrsa", "-out", str(pem), "2048"], check=True, capture_output=True)
    subprocess.run(["openssl", "rsa", "-in", str(pem), "-pubout", "-out", str(pub)], check=True, capture_output=True)
    key = d / "gcp-billing.json"
    key.write_text(json.dumps({"type": "service_account", "project_id": "acme-billing",
                               "private_key_id": "made-up", "private_key": pem.read_text(),
                               "client_email": "mandately@acme-billing.iam.gserviceaccount.com",
                               "token_uri": "https://oauth2.googleapis.com/token"}))
    key.chmod(0o600)
    return key, pub


class FakeGoogle:
    """Google's token endpoint and BigQuery's query routes: the export's lines, grouped as the read's SQL groups them,
    `page` rows a page."""

    def __init__(self, *lines: tuple[datetime, str, float, float], currency: str = "USD", page: int = 1000) -> None:
        self.lines = [(at, service, cost, credits, currency) for at, service, cost, credits in lines]
        self.page, self.complete = page, True
        self.calls: list[tuple[str, str, dict, object]] = []
        self.logins: list[dict] = []
        self.refuse_login = False
        self.pages: dict[str, list] = {}

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.netloc == "oauth2.googleapis.com":
            form = dict(urllib.parse.parse_qsl(body.decode()))
            self.logins.append(form)
            self.calls.append((method, f"{u.netloc}{u.path}", q, form))
            if self.refuse_login:
                return 400, {}, json.dumps({"error": "invalid_grant", "assertion": form["assertion"]}).encode()
            return 200, {}, json.dumps({"access_token": TOKEN, "expires_in": 3599, "token_type": "Bearer"}).encode()
        assert u.netloc == "bigquery.googleapis.com", url
        sent = json.loads(body) if body else None
        self.calls.append((method, f"{u.netloc}{u.path}", q, sent))
        if headers.get("Authorization") != f"Bearer {TOKEN}":
            return 401, {}, b'{"error": {"message": "made-up unauthorised"}}'
        if method == "POST" and u.path == "/bigquery/v2/projects/acme-billing/queries":
            return 200, {}, json.dumps(self.query(sent)).encode()
        if method == "GET" and u.path == "/bigquery/v2/projects/acme-billing/queries/job_made_up":
            rows = self.pages[q["pageToken"]]
            return 200, {}, json.dumps(self.answer(rows, q["pageToken"])).encode()
        return 404, {}, b'{"error": {"message": "not found"}}'

    def query(self, sent: dict) -> dict:
        assert sent["useLegacySql"] is False and f"FROM `{TABLE}`" in sent["query"]
        at = {p["name"]: datetime.fromisoformat(p["parameterValue"]["value"]) for p in sent["queryParameters"]}
        grouped: dict[tuple, list[float]] = {}
        for when, service, cost, credits, cur in self.lines:
            if at["since"] <= when < at["until"]:
                g = grouped.setdefault((f"{when:%Y-%m-%d}", service, cur), [0.0, 0.0])
                g[0], g[1] = g[0] + cost, g[1] + credits
        rows = [{"f": [{"v": d}, {"v": s}, {"v": c}, {"v": repr(v[0])}, {"v": repr(v[1])}]}
                for (d, s, c), v in sorted(grouped.items())]
        if not self.complete:
            return {"kind": "bigquery#queryResponse", "jobComplete": False,
                    "jobReference": {"projectId": "acme-billing", "jobId": "job_made_up", "location": "EU"}}
        chunks = [rows[i:i + self.page] for i in range(0, len(rows), self.page)] or [[]]
        for n, chunk in enumerate(chunks[1:], 1):
            self.pages[f"page{n}"] = chunk
        return self.answer(chunks[0], "page0", more=len(chunks) > 1)

    def answer(self, rows: list, token: str, more: bool | None = None) -> dict:
        n = int(token[4:])
        more = f"page{n + 1}" in self.pages if more is None else more
        out = {"kind": "bigquery#queryResponse", "jobComplete": True, "rows": rows,
               "schema": {"fields": [{"name": "day", "type": "STRING"}, {"name": "service", "type": "STRING"},
                                     {"name": "currency", "type": "STRING"}, {"name": "cost", "type": "FLOAT"},
                                     {"name": "credits", "type": "FLOAT"}]},
               "jobReference": {"projectId": "acme-billing", "jobId": "job_made_up", "location": "EU"}}
        return {**out, "pageToken": f"page{n + 1}"} if more else out

    def queries(self) -> list[dict]:
        return [b for m, p, _, b in self.calls if m == "POST" and p.endswith("/queries")]


def lines() -> FakeGoogle:
    """A made-up month of an account that calls Gemini and runs a little else."""
    return FakeGoogle(
        (datetime(2026, 10, 31, 23, tzinfo=timezone.utc), "Gemini API", 3.0, 0.0),
        (datetime(2026, 11, 1, 1, tzinfo=timezone.utc), "Gemini API", 2.5, 0.0),
        (datetime(2026, 11, 1, 22, tzinfo=timezone.utc), "Vertex AI", 1.25, -0.25),
        (datetime(2026, 11, 1, 5, tzinfo=timezone.utc), "Cloud Storage", 0.4, 0.0),
        (datetime(2026, 11, 2, 5, tzinfo=timezone.utc), "Generative Language API", 0.75, 0.0),
        (datetime(2026, 11, 2, 6, tzinfo=timezone.utc), "BigQuery", 0.1, -0.1),      # the free tier's credit
        (datetime(2026, 11, 4, 8, tzinfo=timezone.utc), "Compute Engine", 5.0, -6.0),  # a promotion past the cost
        (datetime(2026, 11, 10, 7, tzinfo=timezone.utc), "Gemini API", 4.0, 0.0))


def gcp(fake: FakeGoogle, keys, when: datetime | None = None, budgets: dict | None = None, services=None,
        **kw) -> gcp_costs.GcpCostsSpend:
    return gcp_costs.GcpCostsSpend(budgets={"gemini": "gemini", "cloud": "google_cloud"} if budgets is None else budgets,
                                   table=TABLE, services={"gemini": GEMINI} if services is None else services,
                                   transport=fake, clock=lambda: when or day(10),
                                   env={"GCP_BILLING_CREDENTIALS": str(keys[0])}, **kw)


def test_the_gcp_costs_connection_conforms(keys):
    assert check_spend(lambda writes: gcp(lines(), keys), NOV, day(10), "gemini") == []


def test_gemini_and_the_rest_of_google_cloud_bill_apart_each_usage_day_net_of_credits(keys):
    fake = lines()
    bills = gcp(fake, keys).usage(NOV, day(10))         # the 10th, 09:00: today's lines so far are in
    assert len(bills) == 2 * 10                         # each key each day, 0 when it cost nothing
    got = {(b.key, f"{b.since:%d}"): (b.cost, b.parts["gross"]) for b in bills if b.parts["gross"]}
    assert got == {("gemini", "01"): (3.5, 3.75),       # Gemini API and Vertex AI, after Vertex's credit
                   ("google_cloud", "01"): (0.4, 0.4),
                   ("gemini", "02"): (0.75, 0.75),      # Generative Language API
                   ("google_cloud", "02"): (0.0, 0.1),  # BigQuery inside its free tier
                   ("google_cloud", "04"): (0.0, 5.0),  # credits past the cost bill 0, never below
                   ("gemini", "10"): (4.0, 4.0)}
    assert all(b.currency == "USD" and b.limit is None and b.reset is None for b in bills)
    today = [b for b in bills if b.since == day(10, 0)]
    assert {b.until for b in today} == {day(10)}         # today so far
    assert "2026-10-31" not in {f"{b.since:%Y-%m-%d}" for b in bills}   # a day before the read is none of its
    sent, = fake.queries()                                                # ONE query a read
    assert [(p["name"], p["parameterValue"]["value"]) for p in sent["queryParameters"]] == [
        ("since", "2026-11-01 00:00:00+00:00"), ("until", "2026-11-10 09:00:00+00:00")]
    assert "usage_start_time >= @since AND usage_start_time < @until" in sent["query"]


def test_the_usage_days_reach_back_across_months_and_a_late_line_counts_on_its_own_day(keys):
    fake = lines()
    fake.lines.append((datetime(2026, 10, 31, 20, tzinfo=timezone.utc), "Cloud Run", 0.6, 0.0, "USD"))  # read late
    bills = gcp(fake, keys).usage(OCT + timedelta(days=30), day(2, 0))
    assert {(b.key, f"{b.since:%m-%d}"): b.cost for b in bills} == {
        ("gemini", "10-31"): 3.0, ("google_cloud", "10-31"): 0.6, ("gemini", "11-01"): 3.5,
        ("google_cloud", "11-01"): 0.4}


def test_without_services_the_whole_bill_is_google_cloud_and_the_first_expression_that_matches_wins(keys):
    assert {b.key for b in gcp(lines(), keys, budgets={"cloud": "google_cloud"}, services={}).usage(NOV, day(2))} \
        == {"google_cloud"}
    split = gcp(lines(), keys, budgets={"vertex": "vertex"}, services={"vertex": "vertex", "gemini": GEMINI})
    by = {(b.key, f"{b.since:%d}"): b.cost for b in split.usage(NOV, day(2, 0))}
    assert by == {("vertex", "01"): 1.0, ("gemini", "01"): 2.5, ("google_cloud", "01"): 0.4}


def test_every_page_of_the_query_is_read_from_its_job(keys):
    fake = lines()
    fake.page = 2
    bills = gcp(fake, keys).usage(NOV, day(10))
    assert sum(b.cost for b in bills if b.key == "gemini") == pytest.approx(8.25)
    pages = [q for m, p, q, _ in fake.calls if m == "GET"]
    assert [(q["pageToken"], q["location"]) for q in pages] == [("page1", "EU"), ("page2", "EU"), ("page3", "EU")]


def test_a_query_that_does_not_finish_or_another_currency_fails_the_read(keys):
    slow = lines()
    slow.complete = False
    with pytest.raises(RuntimeError, match="did not finish in 60 s"):
        gcp(slow, keys).usage(NOV, day(10))
    euros = FakeGoogle((day(3), "Gemini API", 1.0, 0.0), currency="EUR")
    with pytest.raises(RuntimeError, match="bills in EUR, and the connection says USD: set `currency: EUR`"):
        gcp(euros, keys).usage(NOV, day(10))
    assert {b.currency for b in gcp(euros, keys, currency="EUR").usage(NOV, day(10))} == {"EUR"}


def test_the_token_is_signed_with_the_accounts_key_sent_only_to_google_and_kept(keys, tmp_path):
    fake = lines()
    src = gcp(fake, keys)
    src.usage(NOV, day(10))
    src.usage(NOV, day(10))
    login, = fake.logins                                # one access token for both reads
    assert login["grant_type"] == "urn:ietf:params:oauth:grant-type:jwt-bearer"
    head, claims, sig = login["assertion"].split(".")
    assert json.loads(b64(head)) == {"alg": "RS256", "typ": "JWT"}
    said = json.loads(b64(claims))
    assert said["iss"] == "mandately@acme-billing.iam.gserviceaccount.com"
    assert said["scope"] == "https://www.googleapis.com/auth/bigquery.readonly"
    assert said["aud"] == "https://oauth2.googleapis.com/token" and said["exp"] - said["iat"] == 600
    (tmp_path / "sig").write_bytes(b64(sig))
    ok = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(keys[1]), "-signature", str(tmp_path / "sig")],
                        input=f"{head}.{claims}".encode(), capture_output=True)
    assert ok.returncode == 0, ok.stderr
    private = json.loads(keys[0].read_text())["private_key"]
    assert not any(private.splitlines()[1] in json.dumps(c) for c in fake.calls)    # the key itself never travels
    assert {p.split("/")[0] for _, p, _, _ in fake.calls} == {"oauth2.googleapis.com", "bigquery.googleapis.com"}


def test_a_refused_token_names_no_assertion(keys):
    fake = lines()
    fake.refuse_login = True
    with pytest.raises(HttpError) as e:
        gcp(fake, keys).usage(NOV, day(10))
    assert "oauth2.googleapis.com" in str(e.value) and fake.logins[0]["assertion"] not in str(e.value)


def test_a_missing_or_shared_or_wrong_key_file_stops_the_connection_and_names_the_variable(keys, tmp_path,
                                                                                            monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(NotConnected, match="Set GCP_BILLING_CREDENTIALS"):
        gcp_costs.GcpCostsSpend(budgets={"g": "google_cloud"}, table=TABLE, env={})
    with pytest.raises(NotConnected, match="no service account key at /nowhere/key.json"):
        gcp_costs.GcpCostsSpend(budgets={"g": "google_cloud"}, table=TABLE,
                                env={"GCP_BILLING_CREDENTIALS": "/nowhere/key.json"})
    shared = tmp_path / "shared.json"
    shared.write_text(keys[0].read_text())
    shared.chmod(0o644)
    with pytest.raises(NotConnected, match=f"can be read by other users of this machine; run chmod 600 {shared}"):
        gcp_costs.GcpCostsSpend(table=TABLE, env={"GCP_BILLING_CREDENTIALS": str(shared)})
    user = tmp_path / "user.json"
    user.write_text(json.dumps({"type": "authorized_user", "client_id": "x", "refresh_token": "made-up"}))
    user.chmod(0o600)
    with pytest.raises(NotConnected, match="is not a service account's JSON key"):
        gcp_costs.GcpCostsSpend(table=TABLE, env={"GCP_BILLING_CREDENTIALS": str(user)})
    default = tmp_path / ".config" / "mandately" / "gcp-billing.json"     # the default path, without the variable
    default.parent.mkdir(parents=True)
    default.write_text(keys[0].read_text())
    default.chmod(0o600)
    assert gcp_costs.GcpCostsSpend(table=TABLE, env={}).budgets == {}


@pytest.mark.parametrize("given, said", [
    ({"table": "billing_export"}, "`table` is your billing export's table in BigQuery"),
    ({"table": "a.b.c`; DROP"}, "`table` is your billing export's table in BigQuery"),
    ({"services": {"gemini": "(unclosed"}}, r"`services.gemini` is not a regular expression"),
    ({"services": {"google_cloud": "x"}}, "`services` names google_cloud"),
    ({"services": ["gemini"]}, "`services` maps a key of your own"),
    ({"budgets": {"ai": "openai"}}, "`budgets` names openai, which is not a key of this connection. Its keys are "
                                    "gemini, google_cloud"),
    ({"budgets": {"a": "gemini", "b": "gemini"}}, "names one key for two budgets"),
    ({"currency": "usd"}, "`currency` is the currency your billing account is billed in"),
])
def test_a_setting_the_connection_cannot_take_stops_it(keys, given, said):
    args = {"budgets": {"gemini": "gemini"}, "table": TABLE, "services": {"gemini": GEMINI}, **given}
    with pytest.raises(NotConnected, match=said):
        gcp_costs.GcpCostsSpend(**args, env={"GCP_BILLING_CREDENTIALS": str(keys[0])})


def test_set_limit_is_refused_before_any_write(keys):
    fake = lines()
    with pytest.raises(NotImplementedError, match="a Cloud Billing budget only alerts"):
        gcp(fake, keys).set_limit("gemini", 10.0)
    assert fake.calls == []


# --- through the day's spend reading ----------------------------------------------------------------------------------
def test_the_days_reading_writes_a_row_a_key_and_day_and_a_budget_past_its_cap_shows_on_health(pol, keys):  # noqa: F811
    fake = lines()
    fake.lines.append((day(5), "Gemini API", 120.0, 0.0, "USD"))
    led = SQLiteLedger()
    src = gcp(fake, keys, budgets={"agents": "gemini"})
    assert spend.run(None, pol, led, day(10), None, True, sources=[src]) == []
    row = led.get("bill:gcp_costs:gemini:2026-11-01")
    assert row.cost == 3.5 and row.data["budget"] == "agents" and row.data["period"] == "day"
    assert row.data["parts"] == {"gross": 3.75}
    assert "budget" not in led.get("bill:gcp_costs:google_cloud:2026-11-01").data   # no budget names it: a row
    month = led.get("spend:agents:2026-11")
    assert month.state == "past_cap" and month.data["mtd"] == pytest.approx(128.25)
    found = {f.kind: f for f in health.check(pol, led, day(10), day(9))}
    assert found["over_cap"].data["budgets"][0]["budget"] == "agents"


def test_the_spend_section_builds_it_and_mand_up_carries_its_key_file(keys, tmp_path, monkeypatch):
    monkeypatch.setenv("GCP_BILLING_CREDENTIALS", str(keys[0]))
    (tmp_path / local.CONNECTIONS).write_text(
        "board:\n  kind: multica\n  workspace: wexby\nspend:\n  - kind: gcp_costs\n"
        f"    table: {TABLE}\n    services:\n      gemini: \"{GEMINI}\"\n"
        "    budgets: {gemini: gemini, cloud: google_cloud}\n")
    src, = local.connect_spend(local.load_connections(tmp_path))
    assert isinstance(src, gcp_costs.GcpCostsSpend) and src.services["gemini"].pattern == GEMINI
    section = {"kind": "gcp_costs", "table": TABLE}
    need, = needs.carrying("gcp_costs", section)
    assert need.variable == "GCP_BILLING_CREDENTIALS" and need in needs.files([("gcp_costs", section)])
