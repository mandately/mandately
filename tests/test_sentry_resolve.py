"""Sentry's resolve (STK-4423): an incident closed as done has its Sentry issue resolved, in the next release where the
project has releases, else plainly, with a write token of its own (the control plane's tools/sentry_alerts.py:18-22,
:231-247 `put_resolve`). Against recorded-shape responses written here: no test touches the network."""
from __future__ import annotations

import json
import shutil
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters import needs, sentry
from mandately.adapters.http import HttpError, NotConnected
from mandately.core import incidents, policy
from mandately.core.ledger import Row, SQLiteLedger

from conftest import FakeBoard

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
BASE = "https://sentry.example"
READ, WRITE = "sntrys_" + "r" * 32, "sntrys_" + "w" * 32
ENV = {"SENTRY_URL": BASE, "SENTRY_AUTH_TOKEN": READ, "SENTRY_RESOLVE_TOKEN": WRITE}
ISSUE = "/api/0/organizations/wexby/issues/"
T0 = datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc)


class SentryFake:
    """Sentry's API in memory: no projects to read, and each issue's answer to a resolve: `release` takes the next
    release, `plain` has no releases (400 to `inNextRelease`), `refuse` is a 403."""

    def __init__(self, **issues: str) -> None:
        self.issues = issues
        self.puts: list[tuple[str, str, dict]] = []

    def __call__(self, method, url, headers, body):
        path = urllib.parse.urlsplit(url).path
        if method == "GET":
            assert headers["Authorization"] == f"Bearer {READ}"
            return 200, {}, b"[]"
        assert method == "PUT" and path.startswith(ISSUE)
        sid, got = path[len(ISSUE):].strip("/"), json.loads(body)
        self.puts.append((headers["Authorization"], sid, got))
        how = self.issues.get(sid, "release")
        if how == "refuse":
            return 403, {}, b'{"detail": "You do not have permission to perform this action."}'
        if how == "plain" and got["statusDetails"].get("inNextRelease"):
            return 400, {}, b'{"statusDetails": ["No release data present in the system to form a basis for Next Release"]}'
        return 200, {}, json.dumps({"status": "resolved"}).encode()


def source(fake: SentryFake, env: dict = ENV) -> sentry.SentryAlerts:
    return sentry.SentryAlerts(org="wexby", env=env, transport=fake)


def test_a_resolve_is_in_the_next_release_with_the_write_token_never_the_read_token():
    fake = SentryFake()
    assert source(fake).resolve("sentry:101") == "in the next release"
    assert fake.puts == [(f"Bearer {WRITE}", "101", {"status": "resolved", "statusDetails": {"inNextRelease": True}})]


def test_a_project_without_releases_is_resolved_plainly():
    fake = SentryFake(**{"102": "plain"})
    assert source(fake).resolve("sentry:102") == "resolved"
    assert [p[2] for p in fake.puts] == [{"status": "resolved", "statusDetails": {"inNextRelease": True}},
                                         {"status": "resolved", "statusDetails": {}}]


def test_without_the_write_token_nothing_is_written_and_the_error_names_it():
    fake = SentryFake()
    s = source(fake, {k: v for k, v in ENV.items() if k != "SENTRY_RESOLVE_TOKEN"})
    s.firing()                                                       # the reads work without it
    with pytest.raises(NotConnected, match="SENTRY_RESOLVE_TOKEN"):
        s.resolve("sentry:101")
    assert fake.puts == []


def test_another_failure_raises_and_a_key_of_no_sentry_issue_is_refused():
    fake = SentryFake(**{"103": "refuse"})
    with pytest.raises(HttpError, match="403"):
        source(fake).resolve("sentry:103")
    with pytest.raises(ValueError):
        source(fake).resolve("errors{environment=production}")
    assert [p[1] for p in fake.puts] == ["103"]


def test_the_source_offers_its_resolve_and_declares_the_write_token_optional():
    assert incidents.resolves(source(SentryFake()))
    [need] = [n for n in sentry.NEEDS if getattr(n, "name", "") == "SENTRY_RESOLVE_TOKEN"]
    assert need.required is False                                    # declared, so the stack carries it
    assert need not in needs.applying("sentry", {"kind": "sentry", "org": "wexby"})


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann@wexby.example]\n")
    return policy.load(d)


def closed(led, key: str, issue: str, outcome: str, n: int) -> None:
    """An incident of `key` whose issue closed with `outcome`, on the ledger as a pass leaves it."""
    at = T0 + timedelta(minutes=n)
    led.put(Row(f"board:{issue}", "request", outcome, at, at, closed=at, outcome=outcome))
    led.put(Row(f"incident:sentry:{key}@{at.isoformat()}", "incident", "closed", at, at, closed=at, outcome=outcome,
                refs=[f"board:{issue}"], data={"key": key, "source": "sentry", "issue": issue, "name": key}))


def test_a_pass_resolves_the_sentry_issues_of_incidents_closed_as_done_once(pol):
    fake, led = SentryFake(**{"102": "plain"}), SQLiteLedger()
    closed(led, "sentry:101", "WX-1", "done", 1)
    closed(led, "sentry:102", "WX-2", "done", 2)
    closed(led, "sentry:103", "WX-3", "cancelled", 3)
    s, conf = source(fake), incidents.Settings("sentry")
    for n in (10, 11):
        incidents.run(s, conf, [], FakeBoard(), pol, led, T0 + timedelta(minutes=n), None, True)
    assert [(p[1], p[2]["statusDetails"]) for p in fake.puts] == [("101", {"inNextRelease": True}),
                                                                  ("102", {"inNextRelease": True}), ("102", {})]
    assert [r.data.get("at_source") for r in incidents.incidents(led)] == [
        {"sentry:101": "in the next release"}, {"sentry:102": "resolved"}, None]
