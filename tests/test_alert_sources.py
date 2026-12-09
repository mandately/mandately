"""The Sentry and probe alerts sources (STK-3034), against recorded-shape responses written here, and each one through a
watch pass to an incident and back: no test touches the network or needs a credential.

The Sentry shapes follow its API (the organisation's projects and issues lists, an issue with its activity, the Link
header that pages them); the contents are made up."""
from __future__ import annotations

import json
import urllib.parse
from datetime import date, datetime, timedelta, timezone

import pytest

from mandately.adapters import probe, sentry
from mandately.adapters.base import Alerts
from mandately.adapters.conformance import check_alerts
from mandately.adapters.http import NotConnected
from mandately.core import incidents
from mandately.core.ledger import SQLiteLedger

from test_incidents import Board, mins, pol, rows, run  # noqa: F401  pol is a fixture

T0 = mins(0)
BASE = "https://sentry.example"
TOKEN = {"SENTRY_URL": BASE, "SENTRY_AUTH_TOKEN": "sntrys_" + "x" * 32}
ORG = "/api/0/organizations/wexby"


def iso(minutes: float) -> str:
    return (T0 + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def issue(n: int, short: str, substatus: str, first: float, project: str = "api", **kw) -> dict:
    return {"id": str(n), "shortId": short, "title": kw.get("title", f"TypeError in {short}"), "culprit": "app.handler",
            "level": kw.get("level", "error"), "status": kw.get("status", "unresolved"), "substatus": substatus,
            "project": {"id": "11" if project == "api" else "12", "slug": project},
            "permalink": f"{BASE}/organizations/wexby/issues/{n}/", "firstSeen": iso(-60),
            "lifetime": {"firstSeen": iso(first), "count": "12"}, "count": "4", "userCount": 2}


def act(kind: str, minutes: float) -> dict:
    return {"id": f"{kind}{minutes}", "type": kind, "dateCreated": iso(minutes), "data": {}}


class SentryFake:
    """Sentry's API in memory: its projects (on two pages, linked as Sentry links them), its unresolved and resolved
    issues, and each issue's activity."""

    def __init__(self) -> None:
        self.projects = [{"id": "11", "slug": "api"}, {"id": "12", "slug": "web"}]
        self.unresolved = [issue(101, "API-1", "new", -2), issue(102, "API-2", "regressed", -9000),
                           issue(103, "WEB-3", "ongoing", -9000, "web"), issue(104, "API-4", "escalating", -9000)]
        self.resolved = [issue(201, "API-6", "", 5, status="resolved"), issue(202, "API-7", "", -9000, status="resolved"),
                         issue(203, "API-8", "", -9000, status="resolved")]
        self.activity = {"102": [act("set_resolved", -600), act("set_regression", -10)],
                         "104": [act("set_escalating", -30)],
                         "201": [act("first_seen", 5), act("set_resolved", 8)],
                         "202": [act("set_regression", -600), act("set_resolved", -500), act("set_regression", 10),
                                 act("set_resolved_in_release", 12)],
                         "203": [act("set_resolved", 15)]}
        self.calls: list[tuple[str, dict]] = []
        self.down = False

    def __call__(self, method, url, headers, body):
        assert method == "GET" and headers["Authorization"] == f"Bearer {TOKEN['SENTRY_AUTH_TOKEN']}"
        u = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qs(u.query)
        self.calls.append((u.path, q))
        if self.down:
            return 400, {}, b'{"detail": "Invalid query"}'
        if u.path == f"{ORG}/projects/":
            second = q.get("cursor") == ["0:1:0"]
            link = (f'<{BASE}{ORG}/projects/?cursor=0:0:1>; rel="previous"; results="{str(second).lower()}"; '
                    f'cursor="0:0:1", <{BASE}{ORG}/projects/?cursor=0:1:0>; rel="next"; '
                    f'results="{str(not second).lower()}"; cursor="0:1:0"')
            return 200, {"link": link}, json.dumps(self.projects[1:] if second else self.projects[:1]).encode()
        if u.path == f"{ORG}/issues/":
            assert q["environment"] == ["production"] and q["project"] == ["11", "12"]
            rows = self.unresolved if q["query"] == ["is:unresolved"] else self.resolved
            return 200, {}, json.dumps(rows).encode()
        if u.path.startswith(f"{ORG}/issues/"):
            n = u.path.rstrip("/").rsplit("/", 1)[1]
            return 200, {}, json.dumps({"id": n, "activity": self.activity.get(n, [])}).encode()
        return 404, {}, b'{"detail": "The requested resource does not exist"}'


def sentry_source(fake: SentryFake | None = None, **kw) -> tuple[sentry.SentryAlerts, SentryFake]:
    fake = fake or SentryFake()
    return sentry.SentryAlerts(org="wexby", env=TOKEN, transport=fake, **kw), fake


# --- Sentry --------------------------------------------------------------------------------------------------------------
def test_sentry_fires_new_regressed_and_escalating_issues_with_their_start():
    s, fake = sentry_source()
    assert isinstance(s, Alerts)
    reading = s.firing()
    assert reading.rules == 2                           # the projects read, from both pages
    got = {a.key: a for a in reading.alerts}
    assert sorted(got) == ["sentry:101", "sentry:102", "sentry:104"]     # an ongoing issue does not fire
    new = got["sentry:101"]
    assert (new.name, new.severity, new.summary, new.started, new.ended) == \
        ("API-1 TypeError in API-1", "error", "app.handler", mins(-2), None)
    assert new.labels == {"project": "api", "environment": "production", "level": "error", "substatus": "new"}
    assert new.links == [f"{BASE}/organizations/wexby/issues/101/"]
    assert got["sentry:102"].started == mins(-10)      # its newest regression, not the one before
    assert got["sentry:104"].started == mins(-30)
    assert not any(p.endswith("/issues/101/") for p, _ in fake.calls)     # a new issue needs no activity read


def test_sentry_reads_what_began_and_was_resolved_between_two_passes():
    s, _ = sentry_source()
    got = s.cleared(T0, mins(30))
    assert [(a.key, a.started, a.ended) for a in got] == [("sentry:201", mins(5), mins(8)),
                                                         ("sentry:202", mins(10), mins(12))]
    assert s.cleared(mins(9), mins(30))[0].key == "sentry:202"   # one that began before the window: a pass saw it


def test_sentry_conforms_on_its_recorded_responses():
    s, _ = sentry_source()
    assert check_alerts(s, T0, mins(30)) == []


def test_sentrys_baseline_is_since_issues_that_began_before_it_open_nothing():
    s, _ = sentry_source(since="2026-11-16T08:55:00Z")
    assert [a.key for a in s.firing().alerts] == ["sentry:101"]
    s, _ = sentry_source(since=date(2026, 11, 16))
    assert [a.key for a in s.firing().alerts] == ["sentry:101", "sentry:102", "sentry:104"]
    with pytest.raises(NotConnected, match="since"):
        sentry_source(since="last week")


def test_sentry_reads_only_the_named_projects_and_a_missing_one_stops_the_read():
    s, fake = sentry_source(projects=["api"])
    fake_ids = []
    real = fake.__call__

    def only_api(method, url, headers, body):           # the issues list is asked for project 11 alone
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if urllib.parse.urlsplit(url).path == f"{ORG}/issues/":
            fake_ids.append(q["project"])
            return 200, {}, json.dumps(fake.unresolved).encode()
        return real(method, url, headers, body)
    s.http.transport = only_api
    assert s.firing().rules == 1 and fake_ids == [["11"]]
    s, _ = sentry_source(projects=["api", "mobile"])
    with pytest.raises(RuntimeError, match="no project mobile"):
        s.firing()


def test_a_failed_sentry_read_raises_and_is_never_empty():
    s, fake = sentry_source()
    fake.down = True
    with pytest.raises(Exception, match="400"):
        s.firing()
    with pytest.raises(Exception, match="400"):
        s.cleared(T0, mins(30))


def test_the_sentry_token_goes_only_to_the_sentry_it_was_issued_for_and_dev_never_fires():
    with pytest.raises(NotConnected, match="SENTRY_AUTH_TOKEN"):
        sentry.SentryAlerts(org="wexby", env={})
    with pytest.raises(NotConnected, match="`org`"):
        sentry.SentryAlerts(env=TOKEN)
    with pytest.raises(NotConnected, match="only to the server it was issued for"):
        sentry.SentryAlerts(org="wexby", url="https://sentry.io", env=TOKEN)
    assert sentry.SentryAlerts(org="wexby", env={"SENTRY_AUTH_TOKEN": "x"}).base == "https://sentry.io"
    for env in ("development", "test", "local", "Dev"):
        with pytest.raises(NotConnected, match="never become incidents"):
            sentry.SentryAlerts(org="wexby", environment=env, env=TOKEN)
    with pytest.raises(NotConnected, match="`projects`"):
        sentry.SentryAlerts(org="wexby", projects="api", env=TOKEN)
    assert sentry.SETTINGS == ("org", "url", "environment", "projects", "since")


# --- probes --------------------------------------------------------------------------------------------------------------
API, WEB, CONTROL = "https://api.wexby.example/health", "https://wexby.example/", "https://control.example/trace"


class Web:
    """Public addresses in memory: each answers a status and a body, or nothing, until changed."""

    def __init__(self) -> None:
        self.answers = {API: (200, b'{"status": "healthy"}'), WEB: (200, b"<html>Wexby</html>"),
                        CONTROL: (200, b"h=control.example")}
        self.queue: dict[str, list] = {}         # answers given once each, before `answers`
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, method, url, headers, body):
        assert method == "GET" and "Authorization" not in headers and body is None
        self.calls.append((url, headers))
        got = self.queue[url].pop(0) if self.queue.get(url) else self.answers[url]
        if got is None:
            raise TimeoutError("timed out")
        return got[0], {}, got[1]


def probe_source(web: Web | None = None, **kw) -> tuple[probe.ProbeAlerts, Web]:
    web = web or Web()
    kw.setdefault("probes", [{"url": API, "expect": "healthy", "name": "The api is down"}, WEB])
    kw.setdefault("control", CONTROL)
    return probe.ProbeAlerts(transport=web, sleep=lambda s: None, **kw), web


def test_a_probe_fires_when_it_fails_every_try_in_one_read():
    p, web = probe_source()
    assert isinstance(p, Alerts)
    assert p.firing().alerts == [] and p.firing().rules == 2
    web.answers[API] = (503, b"Service Unavailable")
    [a] = p.firing().alerts
    assert (a.key, a.name, a.started, a.ended, a.links) == (f"probe:{API}", "The api is down", None, None, [API])
    assert a.summary == f"{API} answered 503, expected 200, 3 tries in a row."
    web.answers[API] = (200, b'{"status": "starting"}')
    assert "without \"healthy\"" in p.firing().alerts[0].summary
    web.answers[WEB] = None
    assert [x.name for x in p.firing().alerts] == ["The api is down", f"{WEB} is down"]
    assert "no answer" in p.firing().alerts[1].summary


def test_a_probe_that_answers_on_a_later_try_does_not_fire():
    p, web = probe_source()
    web.queue[API] = [(502, b""), None]
    assert p.firing().alerts == []
    assert [u for u, _ in web.calls].count(API) == 3 and [u for u, _ in web.calls].count(WEB) == 1
    p, web = probe_source(tries=1)
    web.queue[API] = [(502, b"")]
    assert [a.key for a in p.firing().alerts] == [f"probe:{API}"]


def test_a_blind_read_raises_and_is_never_all_clear():
    p, web = probe_source()
    web.answers[API] = web.answers[WEB] = web.answers[CONTROL] = None
    with pytest.raises(RuntimeError, match="reaches nothing"):
        p.firing()
    web.answers[WEB] = (200, b"")                       # one probe failing, the control failing too: still blind
    with pytest.raises(RuntimeError, match="1 of 2 probes failed"):
        p.firing()
    web.answers[CONTROL] = (200, b"h=control.example")  # the control answers: the failure is the service's
    assert [a.key for a in p.firing().alerts] == [f"probe:{API}"]
    p, web = probe_source(control=None)
    web.answers[API] = web.answers[WEB] = None
    assert len(p.firing().alerts) == 2                  # no control named: every failure counts


def test_a_probe_conforms_and_sees_nothing_between_passes():
    p, web = probe_source()
    web.answers[API] = (500, b"")
    assert p.cleared(T0, mins(30)) == [] and p.between is False
    assert check_alerts(p, T0, mins(30)) == []

    class Claims(probe.ProbeAlerts):
        def cleared(self, since, until):
            return list(self.firing().alerts)
    bad = Claims(probes=[API], transport=web, sleep=lambda s: None)
    assert any("always empty" in x for x in check_alerts(bad, T0, mins(30)))


def test_the_probe_settings_are_checked():
    for kw, said in (({"probes": []}, "`probes` lists"), ({"probes": ["ftp://x"]}, "needs its `url`"),
                     ({"probes": [{"url": API, "status": "200"}]}, "`status`"),
                     ({"probes": [{"url": API, "token": "x"}]}, "`token`, which a probe does not take"),
                     ({"probes": [API, API]}, "one address twice"), ({"probes": [API], "tries": 0}, "`tries`"),
                     ({"probes": [API], "timeout": 0}, "`timeout`"), ({"probes": [API], "control": 3}, "`control`")):
        with pytest.raises(NotConnected, match=said):
            probe.ProbeAlerts(**kw)
    assert probe.SETTINGS == ("probes", "control", "tries", "timeout")


# --- through a watch pass: the done-when ---------------------------------------------------------------------------------
def test_a_sentry_issue_opens_one_incident_and_it_resolves_and_closes_once_resolved(pol):
    fake = SentryFake()
    fake.unresolved, fake.resolved = [issue(101, "API-1", "new", -2)], []
    src, _ = sentry_source(fake)
    board, led = Board(), SQLiteLedger()
    conf = incidents.Settings("sentry", project="Operations")
    run(pol, led, board, src, 0, first=True, conf=conf)
    run(pol, led, board, src, 1, conf=conf)
    [inc] = rows(led)
    assert (inc.id, inc.state, inc.data["key"]) == (f"incident:sentry:sentry:101@{mins(-2).isoformat()}", "triaging",
                                                    "sentry:101")
    assert [f["title"] for f in board.filed] == ["Incident: API-1 TypeError in API-1 (production)"]
    fake.unresolved = []                                # resolved in Sentry at 1.5, after the pass saw it firing
    fake.resolved = [issue(101, "API-1", "", -2, status="resolved")]
    fake.activity["101"] = [act("set_resolved", 1.5)]
    run(pol, led, board, src, 2, conf=conf)
    assert rows(led)[0].state == "triaging"             # one quiet pass is not enough
    run(pol, led, board, src, 3, conf=conf)
    [inc] = rows(led)
    assert inc.state == "resolved" and len(board.filed) == 1
    assert board.posted[-1][1].startswith("API-1 TypeError in API-1 stopped firing: sentry answered without it")
    board.status("WX-100", "done", mins(4))
    run(pol, led, board, src, 5, conf=conf)
    [inc] = rows(led)
    assert (inc.state, inc.outcome) == ("closed", "done") and len(board.filed) == 1


def test_a_failing_probe_opens_one_incident_and_it_resolves_and_closes_once_it_passes(pol):
    src, web = probe_source()
    web.answers[API] = (503, b"Service Unavailable")
    board, led = Board(), SQLiteLedger()
    conf = incidents.Settings("probe", project="Operations")
    for n in (0, 1, 2):
        run(pol, led, board, src, n, first=n == 0, conf=conf)
    [inc] = rows(led)
    assert (inc.state, inc.data["key"], inc.data["summary"]) == \
        ("triaging", f"probe:{API}", f"{API} answered 503, expected 200, 3 tries in a row.")
    assert [f["title"] for f in board.filed] == ["Incident: The api is down"] and len(board.posted) == 1
    web.answers[API] = web.answers[WEB] = web.answers[CONTROL] = None
    run(pol, led, board, src, 3, conf=conf)             # a blind pass: it counts nothing either way
    assert rows(led)[0].state == "triaging"
    web.answers[API], web.answers[WEB], web.answers[CONTROL] = (200, b"healthy"), (200, b""), (200, b"h=")
    run(pol, led, board, src, 4, conf=conf)
    assert rows(led)[0].state == "triaging"
    run(pol, led, board, src, 5, conf=conf)
    [inc] = rows(led)
    assert inc.state == "resolved" and len(board.filed) == 1
    board.status("WX-100", "done", mins(6))
    run(pol, led, board, src, 7, conf=conf)
    [inc] = rows(led)
    assert (inc.state, inc.outcome) == ("closed", "done")
    web.answers[API] = (503, b"")                       # down again later: a new incident, linking the closed one
    run(pol, led, board, src, 8, conf=conf)
    assert len(rows(led)) == 2 and rows(led)[1].refs[-1] == inc.id
