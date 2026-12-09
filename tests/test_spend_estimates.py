"""Estimates as spend connections (STK-3601): what a team measures itself, never a bill. `postgres_costs` reads a
query of the team's rules on its own databases (the control plane's llm_logs reads, product and dev), `github_ci` the
CI jobs on GitHub Actions by runner and workflow (its `read_ci_jobs`). The core writes them as `est:` rows that no
budget and no measure counts, read once a UTC day like the bills.

The databases and GitHub are fakes: the rows and the API shapes follow Postgres' cursor and GitHub's REST reference for
workflow runs and jobs; the contents are made up, and no test reaches a database or GitHub."""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
import urllib.parse
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from mandately.adapters import github_ci, postgres_costs
from mandately.adapters.conformance import check_spend
from mandately.adapters.http import HttpError, NotConnected
from mandately.core import metrics, policy, spend
from mandately.core.ledger import SQLiteLedger

from test_incidents import ANN, MANDATELY, OPS
from test_spend import NOV, PACKS, day, ran

OCT = datetime(2026, 10, 1, tzinfo=timezone.utc)
CAPS = """
caps:
  agents:
    month: 100
"""


def rules(tmp_path: Path, prices: str = "") -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nagents: [{MANDATELY.id}, {OPS.id}]\n")
    (d / "prices.yml").write_text((PACKS / "default" / "prices.yml").read_text() + prices)
    return policy.load(d)


def midnight(n: int) -> datetime:
    return NOV + timedelta(days=n - 1)


# --- a Postgres database in memory ------------------------------------------------------------------------------------
QUERY = ("SELECT to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day, llm_provider || ':' || llm_model AS key, "
         "sum(estimated_cost_usd) AS cost, count(*) AS calls FROM llm_logs "
         "WHERE created_at >= %(since)s AND created_at < %(until)s GROUP BY 1, 2")
DSNS = {"DATABASE_URL_PRODUCT": "postgresql://reader@analytics.example/app",
        "DATABASE_URL_DEV": "postgresql://reader@dev.example/app"}
PRODUCT = [  # llm_sql's rows, one per provider, model and day, as psycopg gives them
    {"day": "2026-11-02", "key": "openai:gpt-5", "cost": Decimal("1.25"), "calls": 40},
    {"day": "2026-11-02", "key": "anthropic:claude-sonnet-5", "cost": Decimal("0.5"), "calls": 10},
    {"day": date(2026, 11, 3), "key": "openai:gpt-5", "cost": 2.0, "calls": 60},
    {"day": "2026-11-03", "key": "own-model:vision-1", "cost": 0.0, "calls": 300},   # its own model: left out
    {"day": "2026-11-04", "key": "replicate:trellis", "cost": None, "calls": 3},     # logged, never priced: left out
    {"day": "2026-10-31", "key": "openai:gpt-5", "cost": 9.0, "calls": 1},           # before the read: left out
]
DEV = [{"day": "2026-11-02", "key": "openai:gpt-5", "cost": 0.75, "calls": 5}]


class Column:
    def __init__(self, name: str) -> None:
        self.name = name


class Cursor:
    def __init__(self, rows: list[dict], columns: tuple) -> None:
        self.description = [Column(c) for c in columns]
        self.rows = [tuple(r.get(c) for c in columns) for r in rows]

    def fetchall(self):
        return self.rows


class FakeDatabases:
    """psycopg's connection in memory: each address's rows, and every statement and parameter it was given."""

    def __init__(self, rows: dict | None = None, columns: tuple = ("day", "key", "cost", "calls"),
                 fail: str | None = None) -> None:
        self.rows = {DSNS["DATABASE_URL_PRODUCT"]: PRODUCT, DSNS["DATABASE_URL_DEV"]: DEV} if rows is None else rows
        self.columns, self.fail, self.said = columns, fail, []

    def __call__(self, dsn: str):
        db = self

        class Conn:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            @contextmanager
            def transaction(self):
                db.said.append((dsn, "BEGIN", None))
                yield
                db.said.append((dsn, "COMMIT", None))

            def execute(self, sql, params=None):
                db.said.append((dsn, sql, params))
                if sql.startswith("SET"):
                    return Cursor([], ())
                if db.fail:
                    raise RuntimeError(db.fail)
                return Cursor(db.rows.get(dsn, []), db.columns)

        return Conn()


def database(fake=None, at: datetime | None = None, **settings) -> postgres_costs.PostgresCostsSpend:
    given = {"databases": {"product": "DATABASE_URL_PRODUCT", "dev": "DATABASE_URL_DEV"}, "query": QUERY,
             "leave_out": ["own-model:*"], **settings}
    return postgres_costs.PostgresCostsSpend(**given, env=DSNS, connect=fake or FakeDatabases(),
                                             clock=lambda: at or day(10))


def test_the_postgres_costs_connection_conforms():
    assert check_spend(lambda writes: database(), NOV, day(10), "product:openai:gpt-5") == []


def test_postgres_costs_estimates_each_database_key_and_day_with_its_measures_and_leaves_out_what_the_rules_say():
    fake = FakeDatabases()
    got = database(fake).usage(NOV, day(10))
    assert [(b.key, b.since, b.until, b.cost, b.parts) for b in got] == [
        ("dev:openai:gpt-5", midnight(2), midnight(3), 0.75, {"calls": 5.0}),
        ("product:anthropic:claude-sonnet-5", midnight(2), midnight(3), 0.5, {"calls": 10.0}),
        ("product:openai:gpt-5", midnight(2), midnight(3), 1.25, {"calls": 40.0}),
        ("product:openai:gpt-5", midnight(3), midnight(4), 2.0, {"calls": 60.0})]
    assert all((b.currency, b.limit, b.reset) == ("USD", None, None) for b in got)
    # each database once, in a read-only transaction that stops in time, the window bound as parameters, never text
    queries = [(dsn, params) for dsn, sql, params in fake.said if sql == QUERY]
    assert queries == [(DSNS["DATABASE_URL_DEV"], {"since": NOV, "until": day(10)}),         # today so far
                       (DSNS["DATABASE_URL_PRODUCT"], {"since": NOV, "until": day(10)})]
    for dsn in DSNS.values():
        said = [sql for d, sql, _ in fake.said if d == dsn]
        assert said == ["BEGIN", "SET TRANSACTION READ ONLY", "SET LOCAL statement_timeout = '60s'", QUERY, "COMMIT"]


def test_postgres_costs_says_what_to_set_and_reads_only_the_variables_its_rules_may_name():
    for settings, said in (({"databases": {"product": "ANALYTICS_URL"}}, "starts DATABASE_URL_"),
                           ({"databases": {"pro:duct": "DATABASE_URL_PRODUCT"}}, "a name of your own"),
                           ({"databases": {}}, "maps each database"),
                           ({"query": "DELETE FROM llm_logs"}, "one SELECT"),
                           ({"query": "SELECT 1 AS day, 'a' AS key, 1 AS cost"}, r"%\(since\)s"),
                           ({"leave_out": "own-model:*"}, "lists the keys"),
                           ({"currency": "usd"}, "a code such as USD")):
        with pytest.raises(NotConnected, match=said):
            database(**settings)
    with pytest.raises(NotConnected, match="Set DATABASE_URL_DEV"):
        postgres_costs.PostgresCostsSpend(databases={"dev": "DATABASE_URL_DEV"}, query=QUERY, env={})
    with pytest.raises(NotConnected, match="not a postgresql:// URL"):
        postgres_costs.PostgresCostsSpend(databases={"dev": "DATABASE_URL_DEV"}, query=QUERY,
                                          env={"DATABASE_URL_DEV": "mysql://x"})


def test_the_stack_carries_only_the_database_variables_the_rules_name_and_the_connection_reads_its_own():
    from mandately.adapters import needs
    section = {"kind": "postgres_costs", "databases": {"product": "DATABASE_URL_PRODUCT", "x": "AWS_SECRET_ACCESS_KEY"}}
    filed = {"DATABASE_URL_PRODUCT": DSNS["DATABASE_URL_PRODUCT"], "AWS_SECRET_ACCESS_KEY": "made-up"}
    assert needs.carried(filed, [("postgres_costs", section)]) == (
        {"MANDATELY_POSTGRES_COSTS_DATABASE_URL_PRODUCT": DSNS["DATABASE_URL_PRODUCT"]}, [])
    held = needs.kind_env("postgres_costs", {"MANDATELY_POSTGRES_COSTS_DATABASE_URL_PRODUCT": "postgresql://own/app"})
    assert postgres_costs.PostgresCostsSpend(databases={"product": "DATABASE_URL_PRODUCT"}, query=QUERY,
                                             env=held).dsns == {"product": "postgresql://own/app"}
    assert needs.permissions("github_ci", {"kind": "github_ci", "repos": ["acme/app"]}, "app") == {"actions": "read"}


def test_a_query_that_fails_or_gives_the_wrong_columns_fails_the_read_and_never_names_the_address():
    with pytest.raises(RuntimeError, match="the query on dev failed: RuntimeError: permission denied") as err:
        database(FakeDatabases(fail="permission denied for table llm_logs")).usage(NOV, day(10))
    assert "example" not in str(err.value)
    with pytest.raises(RuntimeError, match="no `cost` column"):
        database(FakeDatabases(columns=("day", "key", "calls"))).usage(NOV, day(10))
    text = FakeDatabases(rows={DSNS["DATABASE_URL_DEV"]: [{**DEV[0], "calls": "many"}]})
    with pytest.raises(RuntimeError, match="`calls`, which is not a number"):
        database(text).usage(NOV, day(10))


# --- GitHub's workflow runs and jobs in memory ----------------------------------------------------------------------
GH_TOKEN = "ghp_made-up"


def job(n: int, start: str, minutes: float, labels: tuple = ("ubuntu-latest",), conclusion: str = "success") -> dict:
    at = datetime.fromisoformat(start)
    return {"id": n, "started_at": start.replace("+00:00", "Z"), "conclusion": conclusion, "labels": list(labels),
            "completed_at": (at + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")}


RUNS = {  # the workflow runs of acme/app: (id, its name, created, its jobs)
    1: ("CI", "2026-11-02T10:00:00+00:00", [job(11, "2026-11-02T10:01:00+00:00", 30, ("azure", "linux")),
                                            job(12, "2026-11-02T10:01:00+00:00", 2.5),
                                            job(13, "2026-11-02T10:01:00+00:00", 0, conclusion="skipped")]),
    2: ("CI", "2026-11-02T23:59:00+00:00", [job(21, "2026-11-03T00:00:30+00:00", 0.25),
                                            job(22, "2026-11-03T00:00:30+00:00", 90, ("azure-small",))]),
    3: ("Deploy", "2026-11-03T08:00:00+00:00", [job(31, "2026-11-03T08:00:10+00:00", 4)]),
    4: ("CI", "2026-11-10T08:00:00+00:00", [job(41, "2026-11-10T08:00:10+00:00", 1)]),     # today: not yet whole
}


class FakeActions:
    """GitHub's runs and jobs routes for acme/app, paged by Link header, with every call kept."""

    def __init__(self, runs: dict | None = None, per_page: int = 100, fail: bool = False) -> None:
        self.runs, self.per_page, self.fail, self.calls = RUNS if runs is None else runs, per_page, fail, []

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        self.calls.append((u.path, q))
        if headers.get("Authorization") != f"Bearer {GH_TOKEN}":
            return 401, {}, b'{"message": "Bad credentials"}'
        if self.fail:
            return 403, {}, b'{"message": "Resource not accessible by integration"}'
        m = re.fullmatch(r"/repos/acme/app/actions/runs(?:/(\d+)/jobs)?", u.path)
        if method != "GET" or not m:
            return 404, {}, b'{"message": "Not Found"}'
        if m.group(1):
            items, field = self.runs[int(m.group(1))][2], "jobs"
        else:
            lo, hi = (datetime.fromisoformat(t.replace("Z", "+00:00")) for t in q["created"].split(".."))
            assert q["status"] == "completed"
            items = [{"id": i, "name": name, "created_at": at} for i, (name, at, _) in sorted(self.runs.items())
                     if lo <= datetime.fromisoformat(at) <= hi]
            field = "workflow_runs"
        page, size = int(q.get("page", 1)), min(int(q["per_page"]), self.per_page)
        chunk = items[(page - 1) * size:page * size]
        link = {}
        if page * size < len(items):
            nxt = urllib.parse.urlunsplit(u._replace(query=urllib.parse.urlencode({**q, "page": page + 1})))
            link = {"link": f'<{nxt}>; rel="next"'}
        return 200, link, json.dumps({"total_count": len(items), field: chunk}).encode()


def ci(fake, at: datetime | None = None, env: dict | None = None, **settings) -> github_ci.GitHubCISpend:
    given = {"repos": ["acme/app"], "runners": {"azure": "azure"}, **settings}
    return github_ci.GitHubCISpend(**given, transport=fake, env={"GITHUB_TOKEN": GH_TOKEN} if env is None else env,
                                   clock=lambda: at or day(10))


def test_the_github_ci_connection_conforms():
    assert check_spend(lambda writes: ci(FakeActions()), NOV, day(10), "azure") == []


def test_github_ci_counts_each_whole_days_jobs_by_own_runner_and_by_workflow_on_githubs_runners():
    fake = FakeActions()
    got = ci(fake).usage(NOV, day(10))
    by = {(b.key, b.since.day): b.parts for b in got}
    # the control plane's ci_lanes: a label that starts `azure` is the own runner, in hours; every other job is
    # GitHub's, each rounded up to the minute; a skipped job is not counted. A run counts on the day it was created,
    # so run 2, created at 23:59 on the 2nd, counts there with both its jobs
    assert by[("azure", 2)] == {"jobs": 2, "hours": 2.0}               # 30 min and 90 min
    assert by[("github:CI", 2)] == {"jobs": 2, "minutes": 4}           # 2.5 min is 3, 15 s is 1
    assert by[("azure", 3)] == {"jobs": 0, "hours": 0.0}               # the own runner has a row on a day with none
    assert by[("github:Deploy", 3)] == {"jobs": 1, "minutes": 4}
    assert sorted(by) == sorted([("azure", n) for n in range(1, 10)] + [("github:CI", 2), ("github:Deploy", 3)])
    assert all(b.cost is None and b.until - b.since == timedelta(days=1) for b in got)    # today is read tomorrow
    # one search of runs a day, and each run's jobs once
    searches = [q["created"] for p, q in fake.calls if p.endswith("/runs")]
    assert searches[0] == "2026-11-01T00:00:00Z..2026-11-01T23:59:59Z" and len(searches) == 9
    assert sorted(p for p, _ in fake.calls if p.endswith("/jobs")) == [
        "/repos/acme/app/actions/runs/1/jobs", "/repos/acme/app/actions/runs/2/jobs",
        "/repos/acme/app/actions/runs/3/jobs"]


def test_github_ci_splits_a_search_that_reaches_githubs_cap_and_pages_by_link(monkeypatch):
    monkeypatch.setattr(github_ci, "CAP", 2)
    many = {i: ("CI", f"2026-11-02T{i:02d}:00:00+00:00", [job(i * 10, f"2026-11-02T{i:02d}:00:10+00:00", 1)])
            for i in range(1, 6)}
    fake = FakeActions(runs=many, per_page=1)
    got = ci(fake, runners={}).usage(midnight(2), midnight(3))
    assert [(b.key, b.parts) for b in got] == [("github:CI", {"jobs": 5, "minutes": 5})]
    assert len([q for p, q in fake.calls if p.endswith("/runs")]) > 3    # split, page by page


class Slow:
    """FakeActions whose jobs reads meet at a barrier of AT_ONCE: each waits until AT_ONCE are in flight, so a read that
    runs fewer at once times out there; `most` the most in flight. `fails` a run whose jobs read GitHub refuses."""

    def __init__(self, fake: FakeActions, fails: int | None = None) -> None:
        self.fake, self.fails, self.lock, self.now, self.most = fake, fails, threading.Lock(), 0, 0
        self.meet = threading.Barrier(github_ci.AT_ONCE, timeout=20)

    def __call__(self, method, url, headers, body):
        if not url.split("?")[0].endswith("/jobs"):
            return self.fake(method, url, headers, body)
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
        try:
            if self.fails is not None:
                if url.split("?")[0].endswith(f"/runs/{self.fails}/jobs"):
                    self.fake.calls.append((urllib.parse.urlsplit(url).path, {}))
                    return 404, {}, b'{"message": "Not Found"}'
                time.sleep(0.2)
            else:
                self.meet.wait()
            return self.fake(method, url, headers, body)
        finally:
            with self.lock:
                self.now -= 1


def test_github_ci_reads_the_runs_jobs_at_once_up_to_at_once_and_stops_the_rest_when_one_fails():
    many = {i: ("CI", f"2026-11-02T{i // 60:02d}:{i % 60:02d}:00+00:00",
                [job(i * 10, f"2026-11-02T{i // 60:02d}:{i % 60:02d}:10+00:00", 1)])
            for i in range(1, 5 * github_ci.AT_ONCE + 1)}
    slow = Slow(FakeActions(runs=many))
    got = ci(slow, runners={}).usage(midnight(2), midnight(3))
    assert [(b.key, b.parts) for b in got] == [("github:CI", {"jobs": len(many), "minutes": len(many)})]
    assert slow.most == github_ci.AT_ONCE and not slow.meet.broken      # AT_ONCE in flight, never more
    # the first run's jobs refused: the read fails, and the reads not yet started never start
    failing = Slow(FakeActions(runs=many), fails=1)
    with pytest.raises(HttpError, match="404"):
        ci(failing, runners={}).usage(midnight(2), midnight(3))
    assert len([p for p, _ in failing.fake.calls if p.endswith("/jobs")]) <= 2 * github_ci.AT_ONCE < len(many)


def test_github_ci_says_what_to_set():
    for settings, said in (({"repos": []}, "lists the repositories"), ({"repos": ["app"]}, "owner/name"),
                           ({"runners": {"github:x": "x"}}, "maps each runner"), ({"runners": ["azure"]}, "maps each")):
        with pytest.raises(NotConnected, match=said):
            ci(FakeActions(), **settings)
    with pytest.raises(NotConnected, match="set GITHUB_TOKEN"):
        ci(FakeActions(), env={})
    # the git connection's GitHub App first, when the machine has one: its own rate limit, never a person's token
    with pytest.raises(NotConnected, match="MANDATELY_GITHUB_APP_KEY must be the path"):
        ci(FakeActions(), env={"GITHUB_TOKEN": GH_TOKEN, "MANDATELY_GITHUB_APP_ID": "123"})


# --- the core: estimate rows -----------------------------------------------------------------------------------------
def test_estimates_are_spend_rows_that_no_budget_and_no_measure_counts(tmp_path):
    pol = rules(tmp_path, CAPS)
    led = SQLiteLedger()
    ran(led, 1, day(3), 2.0)
    assert spend.run(None, pol, led, day(10), None, False, sources=[database()]) == []
    rows = {r.id: r for r in led.rows(kind="spend") if r.id.startswith("est:")}
    assert sorted(rows) == ["est:postgres-costs:dev:openai:gpt-5:2026-11-02",
                            "est:postgres-costs:product:anthropic:claude-sonnet-5:2026-11-02",
                            "est:postgres-costs:product:openai:gpt-5:2026-11-02",
                            "est:postgres-costs:product:openai:gpt-5:2026-11-03"]
    one = rows["est:postgres-costs:product:openai:gpt-5:2026-11-03"]
    assert (one.state, one.cost, one.opened) == ("estimated", None, midnight(3))
    assert {k: one.data[k] for k in ("estimate", "source", "key", "currency", "period", "parts")} == {
        "estimate": 2.0, "source": "postgres-costs", "key": "product:openai:gpt-5", "currency": "USD",
        "period": "day", "parts": {"calls": 60.0}}
    assert "budget" not in one.data
    assert [t.to_state for t in led.transitions(one.id)] == ["estimated"]
    # the budget counts the run alone, and the cost per merged change never sees an estimate
    assert led.get(spend.row_id("agents", "2026-11")).data["mtd"] == 2.0
    led2 = SQLiteLedger()
    spend.run(None, pol, led2, day(10), None, False, sources=[database()])
    assert metrics.measure(pol, led2, NOV, day(11))["cost_per_merged_change"] is None


def test_estimates_are_read_without_caps_and_a_later_read_replaces_a_day_never_adds_to_it(tmp_path):
    pol = rules(tmp_path)                                  # the default pack: no caps, no seats
    assert not pol.caps
    led = SQLiteLedger()
    fake = FakeDatabases()
    spend.run(None, pol, led, day(3), None, False, sources=[database(fake, at=day(3))])
    assert led.get("est:postgres-costs:product:openai:gpt-5:2026-11-02").data["estimate"] == 1.25
    fake.rows[DSNS["DATABASE_URL_PRODUCT"]] = [{**PRODUCT[0], "cost": Decimal("1.5"), "calls": 48}]
    spend.run(None, pol, led, day(4), None, False, sources=[database(fake, at=day(4))])
    again = led.get("est:postgres-costs:product:openai:gpt-5:2026-11-02")
    assert (again.data["estimate"], again.data["parts"]) == (1.5, {"calls": 48.0})
    assert [t.to_state for t in led.transitions(again.id)] == ["estimated"]
    read = [p for d, sql, p in fake.said if sql == QUERY and d == DSNS["DATABASE_URL_PRODUCT"]]
    assert read[-1]["since"] == NOV                        # each day reads the month again: a late row still counts
    assert spend.run(None, pol, SQLiteLedger(), day(4), None, False, sources=[]) == []


def test_one_run_writes_a_budgetless_connections_bills_and_an_estimate_sources_estimates_never_as_bills(tmp_path):
    from test_spend_bills import Days, bills_of
    pol = rules(tmp_path, CAPS)
    led = SQLiteLedger()
    tools = Days("tools", {}, {"acme": (1.0, "USD")})       # a bill connection with no budgets (STK-3615)
    sources = [tools, database(at=day(3)), ci(FakeActions(), at=day(3))]
    assert spend.run(None, pol, led, day(3), None, False, sources=sources) == []
    assert len(bills_of(led, "tools")) == 3 and not [k for k in bills_of(led, "tools") if k.startswith("est:")]
    for name in ("postgres-costs", "github-ci"):            # github_ci's cost is None: bill() would fail on it
        assert not bills_of(led, name)
        assert [r for r in led.rows(kind="spend") if r.id.startswith(f"est:{name}:")]
    assert {spend.READ + n for n in ("tools", "postgres-costs", "github-ci")} <= set(led.marks(spend.READ))


def test_a_final_source_reads_each_whole_day_once_from_backfill_from_then_the_day_after_its_newest(tmp_path):
    pol = rules(tmp_path, "backfill_from: 2026-10-30\n")
    led = SQLiteLedger()
    fake = FakeActions()
    spend.run(None, pol, led, day(10), None, False, sources=[ci(fake, at=day(10))])
    days = sorted({r.opened for r in led.rows(kind="spend") if r.id.startswith("est:github-ci:azure:")})
    assert days[0] == OCT + timedelta(days=29) and days[-1] == midnight(9) and len(days) == 11
    assert led.get("est:github-ci:azure:2026-11-02").data["parts"] == {"jobs": 2.0, "hours": 2.0}
    assert led.get("est:github-ci:azure:2026-11-02").data["estimate"] is None
    fake.calls.clear()
    spend.run(None, pol, led, day(11), None, False, sources=[ci(fake, at=day(11))])
    assert [q["created"] for p, q in fake.calls if p.endswith("/runs")] == \
        ["2026-11-10T00:00:00Z..2026-11-10T23:59:59Z"]
    assert led.get("est:github-ci:github:CI:2026-11-10").data["parts"] == {"jobs": 1.0, "minutes": 1.0}


def test_a_failed_estimate_read_changes_no_row_and_a_silent_one_is_noticed(tmp_path):
    pol = rules(tmp_path, "no_reading_h: 48\n")
    led = SQLiteLedger()
    failed = spend.run(None, pol, led, day(10), None, False, sources=[ci(FakeActions(fail=True), at=day(10))])
    assert len(failed) == 1 and failed[0].startswith("spend github-ci: the estimates were not read:")
    assert not [r for r in led.rows(kind="spend") if r.id.startswith("est:")]
    assert spend.silent(pol, led, day(11)) == []
    assert spend.silent(pol, led, day(12)) == [("github-ci", None, day(10))]     # 48 hours with no good read


def test_a_connection_nothing_reads_any_more_is_never_noticed_as_silent(tmp_path):
    pol = rules(tmp_path / "on", "no_reading_h: 48\n")
    led = SQLiteLedger()
    spend.run(None, pol, led, day(10), None, False, sources=[ci(FakeActions(fail=True), at=day(10))])
    assert spend.silent(pol, led, day(12)) == [("github-ci", None, day(10))]
    spend.run(None, pol, led, day(12), None, False, sources=[])      # the rules dropped it, and cap nothing
    assert spend.silent(pol, led, day(12)) == []


def test_estimate_rows_close_at_their_months_end(tmp_path):
    pol = rules(tmp_path, "backfill_from: 2026-10-30\n")
    led = SQLiteLedger()
    spend.run(None, pol, led, day(10), None, False, sources=[database(FakeDatabases(rows={
        DSNS["DATABASE_URL_PRODUCT"]: [{"day": "2026-10-31", "key": "openai:gpt-5", "cost": 9.0, "calls": 1}]}))])
    october = led.get("est:postgres-costs:product:openai:gpt-5:2026-10-31")
    assert (october.state, october.closed) == ("closed", NOV)
