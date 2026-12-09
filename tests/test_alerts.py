"""The Grafana alerts source (STK-2691), against recorded-shape responses, and the board's write that files an issue:
no test touches the network.

The response shapes follow Grafana's alerting API (the Prometheus-style rules list and the state history, as Grafana
11 answers them); the contents are made up."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from mandately.adapters import grafana
from mandately.adapters.base import Alerts, PartlyFiled, WritesOff
from mandately.adapters.conformance import check_alerts
from mandately.adapters.http import NotConnected

from fake_http import Fake, board

T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
BASE = "https://grafana.example"


def ms(minutes: float) -> int:
    return int((T0 + timedelta(minutes=minutes)).timestamp() * 1000)


def iso(minutes: float) -> str:
    return (T0 + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def instance(state: str, env: str, active: float | None = -3) -> dict:
    return {"labels": {"alertname": "High error rate", "grafana_folder": "Prod", "severity": "critical",
                       "environment": env, "__alert_rule_uid__": "err1"},
            "annotations": {"summary": f"5xx above 2% in {env}"}, "state": state,
            "activeAt": iso(active) if active is not None else "0001-01-01T00:00:00Z", "value": "3.1"}


RULES = {"status": "success", "data": {"groups": [
    {"name": "api", "file": "Prod", "rules": [
        {"name": "High error rate", "uid": "err1", "type": "alerting", "state": "firing", "health": "ok",
         "labels": {"severity": "critical"},
         "annotations": {"summary": "5xx above 2%", "runbook_url": "https://wiki.example/errors",
                         "__dashboardUid__": "api", "__panelId__": "4"},
         "alerts": [instance("Alerting", "production"), instance("Normal", "staging", None),
                    instance("Pending", "dev")]},
        {"name": "Disk full", "uid": "disk1", "type": "alerting", "state": "inactive", "health": "ok", "labels": {},
         "annotations": {}, "alerts": []},
        {"name": "No data", "uid": "nd1", "type": "alerting", "state": "firing", "labels": {"severity": "warning"},
         "annotations": {"description": "the exporter stopped"},
         "alerts": [{"labels": {"alertname": "No data"}, "state": "Alerting (NoData)", "activeAt": iso(-1)}]},
        {"name": "api:requests:rate5m", "type": "recording", "health": "ok"}]}]}}


def line(prev: str, cur: str, uid: str, fp: str, title: str, **labels) -> dict:
    return {"schemaVersion": 1, "previous": prev, "current": cur, "ruleUID": uid, "fingerprint": fp,
            "ruleTitle": title, "labels": {"alertname": title, **labels}}


HISTORY = {"schema": {"fields": [{"name": "time"}, {"name": "line"}]}, "data": {"values": [
    [ms(5), ms(6), ms(9), ms(12), ms(15)],
    [line("Normal", "Alerting", "disk1", "f1", "Disk full", environment="production"),
     line("Alerting", "Normal", "disk1", "f1", "Disk full", environment="production"),
     line("Alerting", "Normal (MissingSeries)", "gone1", "f2", "Old rule"),    # an exit with no entry before it
     line("Normal", "Pending", "err1", "f3", "High error rate", environment="dev"),
     line("Normal", "Alerting", "err1", "f4", "High error rate", environment="staging")]]}}


def routes(rules=RULES, history=HISTORY) -> dict:
    return {"/api/prometheus/grafana/api/v1/rules": rules, "/api/v1/rules/history": history}


def source(rs=None, **kw) -> tuple[grafana.GrafanaAlerts, Fake]:
    fake = Fake(rs or routes())
    return grafana.GrafanaAlerts(env={"GRAFANA_URL": BASE, "GRAFANA_TOKEN": "glsa_" + "x" * 32}, transport=fake,
                                 **kw), fake


def test_grafana_reads_the_alerts_firing_now_with_their_labels_and_links():
    g, fake = source()
    assert isinstance(g, Alerts)
    reading = g.firing()
    assert reading.rules == 3                       # a recording rule is not an alert rule
    keys = [a.key for a in reading.alerts]
    assert keys == ["err1{environment=production,severity=critical}", "nd1{severity=warning}"]
    err = reading.alerts[0]
    assert (err.name, err.severity, err.summary, err.started, err.ended) == \
        ("High error rate", "critical", "5xx above 2% in production", T0 - timedelta(minutes=3), None)
    assert err.labels["environment"] == "production" and "__alert_rule_uid__" not in err.labels
    assert err.links == [f"{BASE}/alerting/grafana/err1/view", f"{BASE}/d/api?viewPanel=4", "https://wiki.example/errors"]
    assert reading.alerts[1].summary == "the exporter stopped"
    assert fake.calls[0][0] == "/api/prometheus/grafana/api/v1/rules"


def test_the_key_labels_tell_a_rules_alerts_apart():
    g, _ = source(key_labels=["environment"])
    assert [a.key for a in g.firing().alerts] == ["err1{environment=production}", "nd1"]


def test_grafana_reads_what_fired_and_cleared_between_two_passes():
    g, fake = source()
    got = g.cleared(T0, T0 + timedelta(minutes=30))
    assert [(a.key, a.name, a.started, a.ended) for a in got] == [
        ("disk1{environment=production}", "Disk full", T0 + timedelta(minutes=5), T0 + timedelta(minutes=6)),
        ("gone1", "Old rule", None, T0 + timedelta(minutes=9))]
    path, q = fake.calls[-1]
    assert path == "/api/v1/rules/history" and q["from"] == str(int(T0.timestamp()))
    assert g.cleared(T0 + timedelta(minutes=7), T0 + timedelta(minutes=30))[0].key == "gone1"


def test_grafana_conforms_on_its_recorded_responses():
    g, _ = source()
    assert check_alerts(g, T0, T0 + timedelta(minutes=30)) == []


def test_a_failed_read_raises_and_is_never_empty():
    g, _ = source({"/api/prometheus/grafana/api/v1/rules": {"status": "error", "error": "the ruler is down"}})
    with pytest.raises(RuntimeError, match="did not succeed"):
        g.firing()
    g, _ = source({"/api/v1/rules/history": HISTORY})          # no rules route: Grafana answers 404
    with pytest.raises(Exception, match="404"):
        g.firing()


def test_the_token_goes_only_to_the_grafana_it_was_issued_for():
    with pytest.raises(NotConnected, match="GRAFANA_TOKEN"):
        grafana.GrafanaAlerts(env={})
    with pytest.raises(NotConnected, match="GRAFANA_URL"):
        grafana.GrafanaAlerts(env={"GRAFANA_TOKEN": "glsa_x"})
    with pytest.raises(NotConnected, match="only to the server it was issued for"):
        grafana.GrafanaAlerts(url="https://other.example", env={"GRAFANA_URL": BASE, "GRAFANA_TOKEN": "glsa_x"})
    with pytest.raises(NotConnected, match="key_labels"):
        grafana.GrafanaAlerts(key_labels="environment", env={"GRAFANA_URL": BASE, "GRAFANA_TOKEN": "glsa_x"})
    assert grafana.SETTINGS == ("url", "key_labels")


def test_the_conformance_check_names_what_a_source_gets_wrong():
    class Bad:
        name = ""

        def firing(self):
            return grafana.Reading([grafana.Alert(key="", name="x", started=datetime(2026, 1, 1))], 0)

        def cleared(self, since, until):
            return []

        def comment(self, *a):
            pass
    problems = check_alerts(Bad(), T0, T0 + timedelta(hours=1))
    for said in ("`name` must be", "has comment()", "from 0 rules", "stable `key`", "timezone", "read nothing"):
        assert any(said in p for p in problems), (said, problems)


# --- the board's write ---------------------------------------------------------------------------------------------
def test_multica_files_an_issue_assigned_to_an_agent_with_its_metadata():
    b, fake = board(writes=True)
    fake.routes[("POST", "/api/issues")] = {"id": "id-WX-40", "identifier": "WX-40"}
    key = b.file_issue("Incident: High error rate", "5xx above 2%", project="Internal product",
                       assignee="multica-agent:a-claude", metadata={"impact": "E"})
    assert key == "WX-40"
    (m1, p1, _, body), (m2, p2, _, meta) = fake.sent
    assert (m1, p1) == ("POST", "/api/issues")
    assert body == {"title": "Incident: High error rate", "description": "5xx above 2%", "status": "todo",
                    "project_id": "p-1", "assignee_type": "agent", "assignee_id": "a-claude"}
    assert (m2, p2, meta) == ("PUT", "/api/issues/WX-40/metadata/impact", {"value": "E", "type": "string"})


def test_multica_keeps_the_key_when_the_issue_is_filed_and_its_metadata_fails():
    b, fake = board(writes=True)
    fake.routes[("POST", "/api/issues")] = {"id": "id-WX-40", "identifier": "WX-40"}
    down = {"PUT /api/issues/WX-40/metadata/impact"}

    def answer(method, url, headers, body):           # the POST answers 201, the metadata PUT 503 every time
        status, rh, raw = fake(method, url, headers, body)
        return (503, {}, b'{"error": "unavailable"}') if f"{method} {url.split('?')[0][len(b.http.base):]}" in down \
            else (status, rh, raw)
    b.http.transport, b.http.sleep = answer, lambda s: None
    with pytest.raises(PartlyFiled) as e:
        b.file_issue("Incident", "text", metadata={"impact": "E", "ledger_kind": "incident"})
    assert (e.value.key, e.value.unset) == ("WX-40", {"impact": "E"}) and "503" in str(e.value)
    sent = [(m, p) for m, p, _, _ in fake.sent]
    assert sent.count(("POST", "/api/issues")) == 1 and ("PUT", "/api/issues/WX-40/metadata/ledger_kind") in sent
    assert sent.count(("PUT", "/api/issues/WX-40/metadata/impact")) == b.http.retries + 1     # idempotent: retried
    down.clear()
    b.set_metadata("WX-40", e.value.unset)            # later, on the same issue
    m, p, _, body = fake.sent[-1]
    assert (m, p, body) == ("PUT", "/api/issues/WX-40/metadata/impact", {"value": "E", "type": "string"})
    assert [p for m, p, _, _ in fake.sent].count("/api/issues") == 1
    off, _ = board()
    with pytest.raises(WritesOff):
        off.set_metadata("WX-40", {"impact": "E"})


def test_multica_files_an_unassigned_issue_and_refuses_one_while_writes_are_off():
    b, fake = board(writes=True)
    fake.routes[("POST", "/api/issues")] = {"identifier": "WX-41"}
    assert b.file_issue("Spend", "text") == "WX-41"
    assert "assignee_id" not in fake.sent[0][3] and "project_id" not in fake.sent[0][3]
    with pytest.raises(ValueError, match="not a member or an agent"):
        b.file_issue("x", "y", assignee="nobody@wexby.example")
    off, fake = board()
    with pytest.raises(WritesOff):
        off.file_issue("x", "y")
    assert fake.sent == []
