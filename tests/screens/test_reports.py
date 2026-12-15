"""Reports > Reports (ui/src/screens/reports/, cli/reports.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import threading
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.cli import admin
from mandately.core import policy
from mandately.core.ledger import SQLiteLedger
from stack_page import (HISTORY_CONTROL, MADE, SCHEMES, WIDTHS, _Frames, _history_pass, _listed,  # noqa: F401 - fixtures
                        _shots, _team_rules, _watch_since_the_week_began, _word, made_weeks, pinned, word_said)
from test_signin import ENV, call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:reports": ("Reports", "All reports", 10)}
FRAMED = {"area:reports": ("Reports", _listed("Reports"))}
FRAMED_AT = {"area:reports": 210}


# --- Reports > Reports and Spend (STK-3730, the canvas's AppReports and AppSpend; UI26) ---------------------------------
# Reports over the made week (tests/test_reads.py `make_history`) in each of the board's four scenarios: This week (a
# baseline recorded from the week's first three days), No baseline, An empty slice (a week the picker offers with nothing
# on the ledger) and Watch week; then one slice on (`?by=class:<value>`), where every number counts the slice only and
# the baseline and the report sections say they are the whole team's. Spend over core.spend's own reading
# (tests/test_reads.py `make_spend`) in its two: Warned and Past its cap.
REPORT_SCENARIOS = ("This week", "No baseline", "An empty slice", "Watch week")


@pytest.fixture
def reports_srv(request, tmp_path, monkeypatch, multica, made_weeks):  # noqa: F811
    """The stack's page over the made week for the Reports scenario `request.param`, with the watch's state folder (where
    the baseline is) and the watch's pass just now, signed in as Ann (the owner). It reads at the made week's clock
    (stack_page `MADE`), so This week holds days of it whenever the run starts."""
    from mandately.core import metrics
    name = getattr(request, "param", REPORT_SCENARIOS[0])
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": (
        f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n  writes: true\n"
        "git:\n  kind: github\n  repos: [wexby/api, wexby/web]\n")})
    state = tmp_path / "state"
    state.mkdir()
    shutil.copy(made_weeks("week"), state / "ledger.db")
    if name != "No baseline":
        led = SQLiteLedger(state / "ledger.db")
        try:
            pol = policy.load(work / ".mandately")
            start = min(r.opened for r in led.rows(kind="request"))
            m = metrics.measure(pol, led, start, start + timedelta(days=3))
            (state / "baseline.json").write_text(json.dumps({**m, "window": {
                "from": start.isoformat(), "to": (start + timedelta(days=3)).isoformat(), "weeks": m["weeks"]}}))
        finally:
            led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"), state=state)
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", name, "tok-ann"
    pinned(srv, MADE)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _history_pass(srv)
    if name == "Watch week":
        _word(srv, sign_in(srv, "tok-ann")[0], "watch")
        _watch_since_the_week_began(srv)
    yield srv
    srv.shutdown()
    srv.server_close()


def _reports(srv, week: str | None = None, by: str | None = None) -> dict:
    """Reports' reads as one: its head and each section's (cli/reports.py `PARTS`, STK-5473), each part built behind the
    page once its queue built it (`current`)."""
    from mandately.cli import reports
    q, h, out = "&".join(f"{k}={v}" for k, v in (("week", week), ("by", by)) if v is not None), sign_in(srv, "tok-ann")[0], {}
    for name, route in reports.PARTS.items():
        if name == "rows":                              # a number's rows: `_rows`
            continue
        status, _, data = current(srv, route + (f"?{q}" if q else ""), headers=h)
        assert status == 200 and data["as_of"], (route, data)
        out.update(data)
    return out


def _rows(srv, key: str, **q) -> dict:
    """A number's rows over the period and slice `q` (`/api/reports-rows`, cli/reports.py `number_rows`)."""
    import urllib.parse
    status, _, data = current(srv, "/api/reports-rows?" + urllib.parse.urlencode({"key": key, **q}),
                              headers=sign_in(srv, "tok-ann")[0])
    assert status == 200 and data["as_of"], (key, data)
    return data["rows"]


def _keys(data: dict) -> list[str]:
    """Every number of Reports that opens its rows: each of MEASURES, the work in progress, each state measured, each
    verdict, issue age and each of its buckets, the burn-up across projects, Delivery's and each report section's."""
    return [*(m["key"] for m in data["measures"]), "wip", *(f"state.{x['state']}" for x in data["flow"]["states"]),
            *(f"verdict.{v['verdict']}" for v in data["verdicts"]["rows"]), "age",
            *(f"age.{b['key']}" for b in data["work"]["age"]["buckets"]), data["work"]["burnup"]["key"],
            *(f"delivery.{r['key']}" for r in (data["delivery"] or {}).get("rows", [])),
            *(r["key"] for sec in data["sections"] for r in sec["rows"])]


def _empty_week(data: dict) -> str:
    """The oldest week the picker offers: the made week began a week ago, so nothing is on the ledger then."""
    return data["weeks"][-1]["iso"]


@pytest.mark.parametrize("q", [{}, {"by": "class:C"}, {"since": "2026-11-13", "until": "2026-11-18"}],
                         ids=["the week", "a slice", "a date range"])
@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_every_number_on_reports_opens_its_rows_and_its_csv_holds_the_rows_it_counts(reports_srv, q):
    """Each number opens the rows it counts (STK-5767), as core.metrics `rows` counts them over the same period and
    slice, and its CSV holds those rows and no other: a count is its rows, a median their values' median, the work in
    progress, a state's spells, a verdict's words, issue age and its buckets, and the burn-up's sums each project's."""
    import csv
    import io
    import statistics
    from mandately.cli import reports
    from mandately.core import metrics
    data = _reports(reports_srv, **({"by": q["by"]} if "by" in q else {})) if "since" not in q else _ranged(reports_srv, q)
    pol = policy.load(reports_srv.rules)
    since = datetime.datetime.fromisoformat(data["week"]["since"])
    until = datetime.datetime.fromisoformat(data["week"]["until"])
    by = reports.parse_by(q.get("by"))
    led = SQLiteLedger(reports_srv.ledger)
    try:
        for key in _keys(data):
            got = _rows(reports_srv, key, **q)
            assert got["key"] == key and got["n"] == len(got["rows"]) and got["rule"]["file"], key
            assert [c["key"] for c in got["columns"]] == list(next(iter(got["rows"]), {}) or
                                                              [c["key"] for c in got["columns"]]), key
            if key != data["work"]["burnup"]["key"]:         # this week so far: up to the rows read's own clock
                at = datetime.datetime.fromisoformat(got["since"]), datetime.datetime.fromisoformat(got["until"])
                assert at[0] == since and at[1] >= until
                assert got["rows"] == metrics.rows(pol, led, *at, key, by), key
            parsed = list(csv.reader(io.StringIO(got["csv"])))
            assert parsed[0] == [c["key"] for c in got["columns"]] and len(parsed) == got["n"] + 1, key
            assert [r[got["columns"][0]["key"]] or "" for r in got["rows"]] == [line[0] for line in parsed[1:]], key
            assert got["file"].startswith(f"{key}-") and got["file"].endswith(".csv")
        m = {x["key"]: x["value"] for x in data["measures"]}
        assert _rows(reports_srv, "merged_changes", **q)["n"] == m["merged_changes"]
        assert _rows(reports_srv, "issues_done", **q)["n"] == m["issues_done"]
        spans = [r["filed_to_done_h"] for r in _rows(reports_srv, "filed_to_done_median_h", **q)["rows"]]
        assert (round(statistics.median(spans), 1) if spans else None) == pytest.approx(m["filed_to_done_median_h"],
                                                                                         abs=0.1)
        assert _rows(reports_srv, "wip", **q)["n"] == data["flow"]["wip"]
        for v in data["verdicts"]["rows"]:
            assert _rows(reports_srv, f"verdict.{v['verdict']}", **q)["n"] == v["n"]
        for b in data["work"]["age"]["buckets"]:
            assert _rows(reports_srv, f"age.{b['key']}", **q)["n"] == b["n"]
        burn = _rows(reports_srv, data["work"]["burnup"]["key"], **q)["rows"]
        for w in data["work"]["burnup"]["weeks"]:
            assert sum(r["done"] for r in burn if r["week"] == w["week"]) == w["done"]
            assert sum(r["scope"] for r in burn if r["week"] == w["week"]) == w["scope"]
    finally:
        led.db.close()
    h = sign_in(reports_srv, "tok-ann")[0]
    status, _, refused = call(reports_srv, "GET", "/api/reports-rows?key=merged", headers=h)
    assert status == 400 and refused["error"] == "merged is no number of Reports. Open a number on the page."
    status, _, none = call(reports_srv, "GET", "/api/reports-rows", headers=h)
    assert status == 200 and none["rows"] is None                    # no number open: no rows


def _ranged(srv, q: dict) -> dict:
    """Reports' reads as one over the date range `q` (`since`, `until`)."""
    from mandately.cli import reports
    h, out = sign_in(srv, "tok-ann")[0], {}
    for name, route in reports.PARTS.items():
        if name == "rows":
            continue
        status, _, data = current(srv, f"{route}?since={q['since']}&until={q['until']}", headers=h)
        assert status == 200 and data["as_of"], (route, data)
        out.update(data)
    return out


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_a_date_range_reads_its_days_beside_the_period_as_long_before_it(reports_srv):
    """A date range in the week's place (`?since=&until=`, STK-5767): its whole days in UTC, every number over them,
    beside the period as long just before it; a range the page cannot read is refused in words."""
    from mandately.core import metrics
    data = _ranged(reports_srv, {"since": "2026-11-13", "until": "2026-11-18"})
    w = data["week"]
    assert w["range"] == {"since": "2026-11-13", "until": "2026-11-18", "days": 6} and w["iso"] is None
    assert w["label"] == "13 November to 18 November 2026" and not w["so_far"]
    assert (w["since"], w["until"]) == ("2026-11-13T00:00:00+00:00", "2026-11-19T00:00:00+00:00")
    pol = policy.load(reports_srv.rules)
    led = SQLiteLedger(reports_srv.ledger)
    try:
        since = datetime.datetime(2026, 11, 13, tzinfo=datetime.timezone.utc)
        this = metrics.measure(pol, led, since, since + timedelta(days=6))
        before = metrics.measure(pol, led, since - timedelta(days=6), since)
    finally:
        led.db.close()
    got = {m["key"]: m for m in data["measures"]}
    assert got["merged_changes"]["value"] == this["merged_changes"]
    assert got["issues_done"]["value"] == this["issues_done"]
    if w["last_recorded"]:
        assert got["merged_changes"]["last"] == str(before["merged_changes"])
    assert [x["week"] for x in data["merged"]["weeks"]][-1] == "2026-W47"     # up to the week its last day is in
    h = sign_in(reports_srv, "tok-ann")[0]
    for q, says in ((("2026-11-18", "2026-11-13"), "ends after it starts"), (("2026-11-13", ""), "both days"),
                    (("2025-01-01", "2026-11-18"), "at most 366 days")):
        status, _, refused = call(reports_srv, "GET", f"/api/reports?since={q[0]}&until={q[1]}", headers=h)
        assert status == 400 and says in refused["error"], refused


@pytest.mark.parametrize("reports_srv", REPORT_SCENARIOS, indirect=True)
def test_reports_reads_each_board_scenario_with_every_number_and_section_naming_its_rule(reports_srv):
    from mandately.cli import dashboards
    from mandately.core import metrics
    sign_in(reports_srv, "tok-bo")                       # Multica names Bo at his sign-in, as it names Ann at hers
    data = _reports(reports_srv)
    if reports_srv.name == "An empty slice":
        data = _reports(reports_srv, _empty_week(data))
    assert data["read"] and datetime.datetime.fromisoformat(data["as_of"])
    assert [m["key"] for m in data["measures"]] == [k for k, _ in metrics.MEASURES]
    assert [s["name"] for s in data["sections"]] == [n for n, _ in dashboards.REPORTS] + ["literacy"]
    rules = [m["rule"] for m in data["measures"]] + [s["rule"] for s in data["sections"]] + \
        [data["flow"]["rule"], data["verdicts"]["rule"], data["merged"]["rule"], *data["rules"].values()]
    assert all(r["file"] and r["key"] for r in rules)
    assert data["baseline"]["recorded"] == (reports_srv.name != "No baseline")
    assert (data["watch"] is not None) == (reports_srv.name == "Watch week")
    assert data["week"]["recorded"] == (reports_srv.name != "An empty slice")
    if reports_srv.name == "This week":
        assert all(m["baseline"] is not None for m in data["measures"])
    lit = next(s for s in data["sections"] if s["name"] == "literacy")
    assert next(r for r in lit["rows"] if r["key"] == "literacy.no_record")["who"] == ["Ann Smith", "Bo Lind"]
    if reports_srv.name == "Watch week":
        assert data["watch"]["decisions"] > 0 and data["watch"]["rule"] == {"file": "core/metrics.py", "key": "verdicts"}
    oversight = next(m for m in data["measures"] if m["key"] == "oversight_hours_per_merged")
    assert oversight["own_default"]["from"] == {"layer": "Mandately's own default", "file": "core/metrics.py",
                                                "key": "OVERSIGHT_CAPS", "set": True}
    assert oversight["own_default"]["caps"] == metrics.OVERSIGHT_CAPS
    status, _, refused = call(reports_srv, "GET", "/api/reports?week=2099-W01", headers=sign_in(reports_srv, "tok-ann")[0])
    assert status == 400 and "is not a week this page can show" in refused["error"]


def _commands(srv, data: dict) -> tuple[dict, dict]:
    """What `mand report --json` and `mand headline --json` give over the page's ledger, rules and baseline, for the
    window the page read (its `until` is the page's clock when it read): cli/report `report_data` and cli/dashboards
    `headline_data`, as each command builds it."""
    from mandately.cli import dashboards, report
    pol = policy.load(srv.rules)
    since, until = (datetime.datetime.fromisoformat(data["week"][k]) for k in ("since", "until"))
    base = dashboards._baseline(srv.ledger.parent)
    led = SQLiteLedger(srv.ledger)
    try:
        return (report.report_data(pol, led, since, until, base, True, until),
                dashboards.headline_data(pol, led, since, until, base, until))
    finally:
        led.db.close()


def _outcome_text(o: dict) -> list[str]:
    """The outcome layer's lines as the page holds them, put back in the commands' layout (cli/dashboards
    `outcome_lines`): every line the page draws, in its order, and nothing else."""
    lines = ["", o["title"]]
    for sc in o["scopes"]:
        lines.append(f"  {sc['name']}{', with an outcome list' if sc['outcome_list'] else ''}")
        for line in sc["lines"]:
            lines += [f"    {line['said']}", *(f"    {'    ' if b['deep'] else '  '}{b['text']}" for b in line["behind"]),
                      f"      {line['window']}"]
    return lines


@pytest.mark.parametrize("reports_srv", ["This week", "No baseline"], indirect=True)
def test_every_line_of_mand_report_and_mand_headline_on_the_recorded_week_has_its_row_with_the_same_value(reports_srv):
    """Parity (STK-4497; section 2 rows 2.4, 2.6, 2.8, 2.58 to 2.81): on the recorded week, with a baseline and without,
    Reports holds every line `mand report --json` and `mand headline` give, section by section, with the same value:
    every number of core.metrics MEASURES this week, last week and the baseline; the three numbers and the counts behind
    them; flow per state; what the rules said and where the team and the rules differed; delivery and what lies behind
    it; each report section of cli/dashboards REPORTS with its notes; the training records; the outcome layer's lines,
    word for word; and the baseline's window."""
    from mandately.cli import dashboards
    from mandately.cli.common import DELIVERY, _fmt, delivery_notes, flow_cell, times_on
    from mandately.core import metrics
    page = _reports(reports_srv)
    rep, head = _commands(reports_srv, page)
    cur = rep["currency"]
    based = reports_srv.name != "No baseline"
    assert (rep["baseline"] is not None) == based == page["baseline"]["recorded"] == head["baseline"]
    assert rep["previous"]["measures"] is not None and page["week"]["last_recorded"]

    # the numbers (2.58 to 2.72): this week, last week and the baseline, each as `mand report` prints it
    got = {m["key"]: m for m in page["measures"]}
    for key, label in metrics.MEASURES:
        m = got[key]
        assert (m["label"], m["value"]) == (label, rep["measures"].get(key)), key
        assert m["text"] == _fmt(key, rep["measures"].get(key), cur), key
        assert m["last"] == _fmt(key, rep["previous"]["measures"].get(key), cur), key
        assert m["baseline"] == (_fmt(key, rep["baseline"].get(key), cur) if based else None), key

    # the three numbers (2.8), as `mand headline` gives them, with the counts behind them and the baseline's
    assert [m["key"] for m in page["measures"] if m["headline"]] == [n["key"] for n in head["numbers"]]
    for n in head["numbers"]:
        m = got[n["key"]]
        assert (m["value"], m["n"] if n["value"] is not None else None) == (n["value"], n["n"]), n["key"]
        assert m["baseline"] == (_fmt(n["key"], n["baseline"], cur) if based else None), n["key"]
        if n["value"] is None:
            assert m["why"] == n["note"].rstrip("."), n["key"]

    # flow (2.74): the work in progress and each state, this week, last week and the baseline
    flows = {r["key"]: r for r in page["flow"]["rows"]}
    f, p, b = rep["flow"], rep["previous"]["flow"], rep["baseline_flow"]
    assert (flows["wip"]["text"], flows["wip"]["last"], flows["wip"]["baseline"]) == \
        (str(f["wip_at_end"]), str(p["wip_at_end"]), str(b["wip_at_end"]) if based else None)
    states = {*f["time_in_state_median_h"], *p["time_in_state_median_h"], *((b or {}).get("time_in_state_median_h") or {})}
    assert set(flows) - {"wip"} == {f"state.{s}" for s in states}
    for s in states:
        assert (flows[f"state.{s}"]["text"], flows[f"state.{s}"]["last"], flows[f"state.{s}"]["baseline"]) == \
            (flow_cell(f, s), flow_cell(p, s), flow_cell(b, s) if based else None), s

    # what the rules said (2.73), and where your team and the rules differed
    v = rep["verdicts"]
    assert {r["verdict"]: r["n"] for r in page["verdicts"]["rows"]} == {k: v["counts"].get(k, 0) for k in metrics.VERDICT_KEYS}
    assert (page["verdicts"]["agreed"], page["verdicts"]["disagreed"]) == (v["asks_agreed"], v["disagreed"])
    assert [(r["rule"], r["times"], len(r["units"])) for r in page["verdicts"]["differed"]] == \
        [(rule, times_on(e).strip(), min(5, len(e["units"]))) for rule, e in v["by_rule"].items()]
    assert page["verdicts"]["differed"], "the recorded week holds rules the team differed from"

    # delivery (2.75): DORA's keys this week, last week and the baseline, and what lies behind them
    d = rep["delivery"]
    assert d is not None, "the recorded week holds deploys"
    said = lambda x, get: None if x is None else "not measured" if get(x) is None else str(get(x))   # noqa: E731
    assert [(r["key"], r["text"], r["last"], r["baseline"]) for r in page["delivery"]["rows"]] == \
        [(k, said(d, get), said(rep["previous"]["delivery"], get), said(rep["baseline_delivery"], get))
         for k, _, get in DELIVERY]
    starts = [x["deploys_from"] for x in (d, rep["previous"]["delivery"], rep["baseline_delivery"])
              if x and x.get("deploys_from")]
    assert page["delivery"]["notes"] == delivery_notes(d, starts) and page["delivery"]["notes"]

    # the report sections (2.76 to 2.78), each key this week, last week and the baseline, and the notes behind them
    sections = {s["name"]: s for s in page["sections"]}
    notes = {"escapes": dashboards._escape_notes, "learning": dashboards._learning_notes,
             "scripts": dashboards._script_notes}
    for name, title in dashboards.REPORTS:
        r = rep["reports"][name]
        assert sections[name]["title"] == title
        for row in sections[name]["rows"]:
            assert (row["text"], row["last"], row["baseline"]) == (
                dashboards.report_cell(row["key"], r["this"]), dashboards.report_cell(row["key"], r["previous"]),
                dashboards.report_cell(row["key"], r["baseline"]) if based else None), row["key"]
        assert sections[name]["notes"] == [n.strip() for n in notes[name](r["this"])], name

    # the training records (2.79): no record on the recorded week, so `mand report` prints none and Reports counts none
    assert rep["literacy"] is None and sections["literacy"]["records"] == []
    assert {r["key"]: r["text"] for r in sections["literacy"]["rows"]}["literacy.current"] == "0"

    # the outcome layer's lines (2.81), word for word as both commands print them
    assert _outcome_text(page["outcomes"]) == dashboards.outcome_lines(head["outcomes"]) == \
        dashboards.outcome_lines(rep["outcomes"])
    assert all(line["rule"]["file"] == "core/outcomes.py" for sc in page["outcomes"]["scopes"] for line in sc["lines"])

    # the baseline (2.4): when it was measured and over what window, as `mand report` reads the window
    if based:
        window = rep["baseline"]["window"]
        assert (page["baseline"]["from"], page["baseline"]["to"]) == (window["from"], window["to"])
        over = dashboards._window_words({"since": window["from"], "until": window["to"]})
        assert f", over {over} (" in page["baseline"]["says"], page["baseline"]["says"]
        assert page["baseline"]["says"].startswith("Your baseline was measured at ") and page["baseline"]["measured"]
    else:
        assert page["baseline"]["says"] is None and page["baseline"]["measured"] is None
    assert page["baseline"]["again"]["key"] == "measure-again" and page["baseline"]["again"]["job"] == "baseline"


def _trained(srv, now: datetime.datetime) -> list[tuple[str, str, str | None]]:
    """Two training records on the page's ledger, as `mand training` writes them (cli/evidence.py): Bo's, current, and
    Ann's, due before the week shown ends. Each as (person, topic, valid until)."""
    from mandately.core.ledger import Row, Transition
    monday = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=now.weekday())
    records = [("bo@wexby.test", "AI literacy", "2027-06-01"), ("ann@wexby.test", "Secure coding", monday.date().isoformat())]
    led = SQLiteLedger(srv.ledger)
    try:
        for person, topic, valid in records:
            at = monday - timedelta(days=30)
            rid = f"literacy:{person}:{topic}:{at.date().isoformat()}"
            led.put(Row(id=rid, kind="literacy", state="recorded", opened=at, updated=at,
                        data={"person": person, "topic": topic, "date": at.isoformat(), "evidence": "cert-1",
                              "valid_until": valid}))
            led.record(Transition(rid, at, "recorded", "mandately", "bot", event=rid, rule="literacy.recorded",
                                  reason=f"{person}'s training on {topic}, evidence cert-1"))
    finally:
        led.db.close()
    return records


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_each_training_record_reads_as_mand_report_prints_it_and_names_its_person_as_multica_does(reports_srv):
    """2.79: with two training records on the ledger, one current and one due, each record's who, topic and state on
    Reports are `mand report`'s line for it (cli/report `_literacy_lines`, cli/common `training_state`), and its
    person is named as Multica names them once they signed in (`renamed`), their id kept beside the name."""
    from mandately.cli import report, reports
    from mandately.cli.common import training_state
    records = _trained(reports_srv, reports_srv.keeper.clock())
    sign_in(reports_srv, "tok-bo")                       # Multica names Bo at his sign-in, as it names Ann at hers
    page = _reports(reports_srv)
    rep, _ = _commands(reports_srv, page)
    lit = rep["literacy"]
    assert [(e["person"], e["topic"]) for e in lit["records"]] == sorted((p, t) for p, t, _ in records)
    shown = next(s for s in page["sections"] if s["name"] == "literacy")["records"]
    assert [(r["id"], r["topic"], r["state"]) for r in shown] == \
        [(e["person"], e["topic"], training_state(e)) for e in lit["records"]]
    assert {r["id"]: r["state"].split(",")[0].split(" ")[0] for r in shown} == {"ann@wexby.test": "due",
                                                                                "bo@wexby.test": "current"}
    printed = report._literacy_lines(rep)
    pw, tw = max(len(r["id"]) for r in shown), max(len(r["topic"]) for r in shown)
    for r in shown:                                     # the page's record is the command's line, word for word
        assert f"  {r['id']:<{pw}}  {r['topic']:<{tw}}  {r['state']}" in printed, (r, printed)
    assert {r["id"]: r["who"] for r in shown} == {"ann@wexby.test": "Ann Smith", "bo@wexby.test": "Bo Lind"}
    rows = {r["key"]: r["text"] for r in next(s for s in page["sections"] if s["name"] == "literacy")["rows"]}
    assert (rows["literacy.current"], rows["literacy.due"]) == (str(len(lit["current"])), str(len(lit["due"]))) == ("1", "1")
    stored = {"sections": [{"name": "literacy", "rows": [], "records": [
        {"who": "bo@wexby.test", "id": "bo@wexby.test", "topic": "AI literacy", "state": "current"}]}]}
    assert reports.renamed(stored, {"bo@wexby.test": "Bo Lind"})["sections"][0]["records"][0]["who"] == "Bo Lind"
    assert reports.renamed(stored, {})["sections"][0]["records"][0]["who"] == "bo@wexby.test"


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_reports_draws_each_training_record_under_training_records(reports_srv, browser, tmp_path):
    """The records `test_each_training_record_...` reads, drawn under Training records on More reports
    (`[data-records]`): each the person's name, the topic and the state, as the read gives them, at 1280 px light."""
    _trained(reports_srv, reports_srv.keeper.clock())
    sign_in(reports_srv, "tok-bo")
    shown = next(s for s in _reports(reports_srv)["sections"] if s["name"] == "literacy")["records"]
    frames = _Frames(reports_srv, browser, 1280, "light", _shots(tmp_path))
    try:
        frames.show("area:reports")
        _tab(frames, "More reports", "reports")
        drawn = frames.page.locator("[data-main] [data-report=literacy] [data-records] li").all_inner_texts()
        assert drawn == [f"{r['who']} · {r['topic']} · {r['state']}" for r in shown] and len(drawn) == 2
        frames.save("area-reports-training")
    finally:
        frames.page.close()


# --- Measure again (STK-4550): a Run now on the schedule's baseline job, which replaces the recorded baseline ----------
def _hold(srv) -> None:
    """A scheduler that keeps running here holds the schedule's jobs, as `mand schedule` keeps them when it starts with
    no stack on the machine: the baseline job included."""
    from mandately.core import queue, schedule
    led = SQLiteLedger(srv.ledger)
    try:
        queue.hold(led, "queue", schedule.load(srv.rules), srv.keeper.clock() - timedelta(hours=1))
    finally:
        led.db.close()


def _beats(srv, n: int = 2, stack: bool = False) -> list[list[str]]:
    """The queue's next `n` beats at the page's clock, or with `stack` the passes of Mandately's stack's baseline loop
    (core.queue `take_stack`), running the baseline job as `mand baseline` would on a machine
    with a baseline recorded: `--if-none` does nothing, `--replace` measures again over the made week's first
    four days, one later each time, and writes it to the watch's state folder, its last line naming the window. Each
    command it ran."""
    from mandately.core import metrics, queue, schedule
    ran, state = [], srv.ledger.parent

    def measure(argv: list[str]) -> tuple[int, str]:
        ran.append(argv)
        if "--if-none" in argv:
            return 0, "A baseline is recorded already. Nothing to measure."
        led = SQLiteLedger(srv.ledger)
        try:
            start = min(r.opened for r in led.rows(kind="request")) + timedelta(days=len(ran))
            m = metrics.measure(policy.load(srv.rules), led, start, start + timedelta(days=4))
        finally:
            led.db.close()
        (state / "baseline.json").write_text(json.dumps({**m, "window": {
            "from": start.isoformat(), "to": (start + timedelta(days=4)).isoformat(), "weeks": m["weeks"]}}))
        at = srv.keeper.clock().timestamp()               # measured at the page's clock, as Reports says it
        os.utime(state / "baseline.json", (at, at))
        return 0, f"Baseline of {start:%d %B %Y} to {start + timedelta(days=4):%d %B %Y} saved in {state}."

    led = SQLiteLedger(srv.ledger)
    try:
        q = queue.Queue(led, measure, clock=srv.keeper.clock, tz=datetime.timezone.utc)
        q.start([j for j in schedule.load(srv.rules) if j.name == "baseline"])
        for _ in range(n):
            queue.take_stack(led, schedule.load(srv.rules), measure, srv.keeper.clock) if stack else q.tick()
    finally:
        led.db.close()
    return ran


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_measure_again_replaces_the_recorded_baseline_once_and_the_card_reads_its_new_time_and_window(reports_srv):
    """Section 2 row 2.4: Measure again on Reports is the signed-in person's Run now on the schedule's baseline job
    (POST /api/jobs/baseline/run, core.queue `ask`), refused in words where no scheduler here holds it and no baseline
    loop of Mandately's stack says it runs. Its next beat
    runs `mand baseline --replace` once (core.schedule `Job.asked_run`), never on the beats after; the card then reads
    the new baseline's time and window, and says who asked, from the run the ledger keeps (core.queue `NOW_RAN`)."""
    from mandately.cli import reports
    srv = reports_srv
    before = _reports(srv)["baseline"]
    g = before["again"]
    assert (g["job"], g["right"], g["run_now"], g["rule"]) == (
        "baseline", "release", {"file": "core/queue.py", "key": "ask"}, {"file": "schedule.yml", "key": "jobs.baseline.unless"})
    assert (g["asked"], g["running"], g["last"]) == (None, None, None)
    assert reports.MEASURE_AGAIN not in reports.SCREEN.not_built
    h = sign_in(srv, "tok-ann")[0]
    status, _, refused = call(srv, "POST", "/api/jobs/baseline/run", {}, headers=h)
    assert (status, refused["error"]) == (409, "Mandately's stack runs baseline in its own service, which takes a Run "
                                               "now only while it runs. That service has not said it runs, so nothing "
                                               "was asked. It starts with the stack's watch.")
    _hold(srv)
    status, _, said = call(srv, "POST", "/api/jobs/baseline/run", {}, headers=h)
    assert status == 200 and (said["job"], said["by"], said["name"]) == ("baseline", "ann@wexby.test", "Ann Smith"), said
    asked = _reports(srv)["baseline"]["again"]
    assert asked["asked"]["name"] == "Ann Smith" and asked["last"] is None    # said at once, on the read asked after it
    status, _, twice = call(srv, "POST", "/api/jobs/baseline/run", {}, headers=h)
    assert status == 409 and twice["error"].startswith("Ann Smith asked baseline to run at "), twice
    ran = _beats(srv)
    assert [a for a in ran if "--if-none" not in a] == [["mand", "baseline", "--replace"]]       # once, never twice
    after = _reports(srv)["baseline"]
    window = json.loads((srv.ledger.parent / "baseline.json").read_text())["window"]
    assert (after["from"], after["to"]) == (window["from"], window["to"]) != (before["from"], before["to"])
    assert after["measured"] != before["measured"] and after["says"] != before["says"]
    assert after["says"].startswith("Your baseline was measured at ") and " over " in after["says"]
    last = after["again"]["last"]
    assert (after["again"]["asked"], last["name"], last["state"]) == (None, "Ann Smith", "done")
    assert last["said"].startswith("Baseline of ") and " saved in " in last["said"]


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_measure_again_on_mandatelys_stack_is_taken_once_by_its_baseline_loop_and_the_card_reads_it(reports_srv):
    """STK-4595: on the stack no scheduler holds the baseline job; the watch service's baseline loop says each minute
    that it runs and takes Measure again (core.queue `take_stack`), once, on the ledger as the person who asked, and the
    card reads the new baseline's time and window."""
    srv = reports_srv
    before = _reports(srv)["baseline"]
    assert _beats(srv, 1, stack=True) == []                         # the loop's pass: it says it runs, nothing waits
    h = sign_in(srv, "tok-ann")[0]
    status, _, said = call(srv, "POST", "/api/jobs/baseline/run", {}, headers=h)
    assert status == 200 and said["by"] == "ann@wexby.test", said
    ran = _beats(srv, 3, stack=True)
    assert ran == [["mand", "baseline", "--replace"]]                                           # once, never twice
    after = _reports(srv)["baseline"]
    window = json.loads((srv.ledger.parent / "baseline.json").read_text())["window"]
    assert (after["from"], after["to"]) == (window["from"], window["to"]) != (before["from"], before["to"])
    assert after["measured"] != before["measured"]
    last = after["again"]["last"]
    assert (after["again"]["asked"], last["name"], last["state"]) == (None, "Ann Smith", "done")


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_measure_again_on_the_baseline_card_at_400_and_1280_px_light_and_dark(reports_srv, browser, tmp_path):
    """The baseline card, framed as `area-reports-measure-asked` and `area-reports-measured-again` at 1280 px light and
    400 px dark: Measure again asked through its confirm (the button off, who asked and when, its rule), then the
    queue's beat, after which the card reads the new baseline's words and who asked, and Measure again is on again."""
    srv = reports_srv
    _hold(srv)
    into, wrong = _shots(tmp_path), {}
    for width, scheme in ((1280, "light"), (400, "dark")):
        frames = _Frames(srv, browser, width, scheme, into)
        p = frames.page
        try:
            frames.show("area:reports")
            card = p.locator("[data-main] [data-baseline=recorded]")
            word = card.locator("[data-measure-again=baseline] [data-word='measure again']")
            word.get_by_role("button", name="Measure again").click()
            word.locator(".confirm").wait_for()
            assert word.locator(".confirm .q").inner_text().startswith("Say measure again on your baseline? ")
            with p.expect_response("**/api/jobs/baseline/run") as answer:
                word.locator(".confirm .btn.primary").click()
            assert answer.value.status == 200
            assert word_said(p, word, toast=False).endswith(
                "Its scheduler measures on its next beat. This card then says when and over what window.")
            asked = card.locator("[data-run-asked]")
            asked.wait_for()
            assert re.fullmatch(r"Ann Smith asked to measure again at \d\d:\d\d\. Its scheduler measures on its next "
                                r"beat\.", asked.inner_text()), asked.inner_text()
            for toast in p.locator(".toast button[aria-label=Close]").all():
                toast.dispatch_event("click")
            frames.save("area-reports-measure-asked")
            if found := frames.check("area:reports"):
                wrong[f"asked-{width}-{scheme}"] = found
            _beats(srv)
            p.reload()
            card.wait_for()
            read = _reports(srv)["baseline"]
            assert card.locator("[data-baseline-said]").inner_text() == read["says"]
            assert re.fullmatch(r"Measured again at (\d+ \w+, )?\d\d:\d\d, as Ann Smith asked\.",
                                card.locator("[data-measured-again=done]").inner_text())
            assert card.locator("[data-run-asked]").count() == 0
            assert word.get_by_role("button", name="Measure again").is_enabled()          # it may be asked again
            frames.save("area-reports-measured-again")
            if found := frames.check("area:reports"):
                wrong[f"measured-{width}-{scheme}"] = found
        finally:
            p.close()
    assert wrong == {}, wrong


def test_the_six_grafana_dashboards_each_name_their_part_of_the_app():
    """2.80: each dashboard deploy/grafana/build.py writes is on Reports by its uid and title, mapped to the part of
    Reports or Overview that draws the same numbers; a part Reports links to Grafana names a dashboard of the six."""
    import importlib.util
    from pathlib import Path
    from mandately.cli import reports
    grafana = Path(__file__).resolve().parents[2] / "deploy" / "grafana"
    spec = importlib.util.spec_from_file_location("grafana_build", grafana / "build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    boards = {name: json.loads((grafana / "dashboards" / f"{name}.json").read_text()) for name in build.BUILDERS}
    assert [n for n, *_ in reports.DASHBOARDS] == list(build.BUILDERS)
    for name, uid, title, screen, tab, part in reports.DASHBOARDS:
        assert (boards[name]["uid"], boards[name]["title"]) == (uid, title), name
        assert screen in ("reports", "overview") and part
        assert (tab is None) == (screen == "overview"), name
    assert {uid for uid, _ in reports.GRAFANA.values()} <= {uid for _, uid, *_ in reports.DASHBOARDS}


REPORTS_SEEN = {  # what each board scenario shows on top, by its element and the words it holds
    "This week": ("[data-headline=release_to_done_median_h] .mvs", "median of "),
    "No baseline": ("[data-baseline=none]", "No baseline yet: the schedule measures your history on its next run, or "
                                            "run mand baseline now."),
    "An empty slice": ("[data-empty]", "Nothing is on the ledger for Week "),
    "Watch week": ("[data-watch]", "WATCH WEEK The week shows what the rules would have said beside what your team "
                                   "did: "),
}


@pytest.mark.parametrize("reports_srv", list(REPORTS_SEEN), indirect=True)
def test_reports_draws_every_measure_and_section_in_each_board_scenario_at_400_and_1280_px_light_and_dark(
        reports_srv, browser, tmp_path):
    """Guard 5.9 (11_ui_gaps.md section 5): every report number of core.metrics MEASURES and every section of
    cli/dashboards REPORTS is on the Reports screen, by its `data-measure` and `data-report`, each naming its definition
    as its rule. Each scenario of AppReports framed at both widths and schemes: what it shows on top, the five filters
    live with All and None and their rule, issue age and burn-up not built yet, its "as of", no console error and no
    sideways scroll. Beside them, every line of `mand report` and `mand headline` the read holds is drawn (STK-4497):
    the baseline's window with Measure again (STK-4550), Delivery's notes, Flow beside last week, where your team and
    the rules differed, the six Grafana pages and the outcome layer's lines on By outcome. The frames are
    `area-reports-<scenario>-<width>-<scheme>.png`, and `-numbers`, `-more` and `-outcomes` for the other tabs."""
    from mandately.cli import dashboards, reports
    from mandately.core import metrics
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(reports_srv, browser, width, scheme, into)
            try:
                frames.show("area:reports")
                p = frames.page
                if reports_srv.name == "An empty slice":
                    week = _empty_week(_reports(reports_srv))
                    p.locator("[data-main] [data-week-pick]").select_option(week)
                    p.locator("[data-main] [data-empty]").wait_for()
                    frames.settle()
                main = p.locator("[data-main]")
                where, says = REPORTS_SEEN[reports_srv.name]
                shown = " ".join(main.locator(where).first.inner_text().replace("`", "").split())
                assert shown.startswith(says), (where, shown)
                if reports_srv.name == "This week":
                    assert " · last week " in shown and " · baseline " in shown, shown
                if reports_srv.name == "Watch week":                     # an ask counts what agreed, no ask says so
                    w, said = _reports(reports_srv)["watch"], main.locator("[data-watch] p:not(.lbl)").first.inner_text()
                    assert said.endswith(f"{w['asks']} would have asked, {w['agreed']} agreed." if w["asks"] else
                                         "and no ask, so there is nothing to compare."), said
                assert p.get_by_role("navigation", name="Reports").get_by_role("link").all_inner_texts() == [
                    "The week", "Every number", "More reports", "By outcome"]
                read = _reports(reports_srv, _empty_week(_reports(reports_srv))) \
                    if reports_srv.name == "An empty slice" else _reports(reports_srv)
                if read["baseline"]["recorded"]:                          # 2.4: when, over what, Measure again on
                    said = main.locator("[data-baseline=recorded] [data-baseline-said]").inner_text()
                    assert said == read["baseline"]["says"] and " over " in said, said
                    again = main.locator("[data-measure-again=baseline]")
                    assert again.get_by_role("button", name="Measure again").is_enabled()
                    assert again.locator(".nb").count() == 0
                    assert main.locator("[data-baseline=recorded] [data-rule='baseline.py capture']").count() == 1
                    assert main.locator("[data-baseline=recorded] [data-rule='core/queue.py ask']").count() == 1
                assert main.locator("[data-delivery-notes] li").count() == len((read["delivery"] or {}).get("notes") or [])
                assert main.locator("[data-headline]").count() == len(metrics.HEADLINE)     # The week: the plain address
                assert _caps_said(main.locator("[data-headline=oversight_hours_per_merged]")) == _caps_expected()
                assert main.locator("[data-own-default]").count() == 1                      # oversight hours alone
                slicing = main.locator("[data-slicing]")
                assert slicing.locator("select[data-slice]:enabled").count() == 5 and slicing.locator(".nb").count() == 0
                assert slicing.locator("[data-slice=class] option").first.inner_text() == "All"
                assert slicing.locator("[data-slice=class] option").last.inner_text() == "None"
                assert slicing.locator(".from[data-rule='core/metrics.py sliced']").count() == 1
                assert main.locator("[data-week-pick]").is_enabled()
                assert main.locator("[data-grafana=mandately-headline]").count() >= 1
                assert main.locator("[data-as-of]").count() >= 1
                frames.save("area-reports")
                found = frames.check("area:reports")
                if found:
                    wrong[f"{width}-{scheme}"] = found
                _tab(frames, "Every number", "numbers")
                measures = main.locator("[data-measure]")
                assert [measures.nth(k).get_attribute("data-measure") for k in range(measures.count())] == \
                    [k for k, _ in metrics.MEASURES]
                for k in range(measures.count()):
                    key = measures.nth(k).get_attribute("data-measure")
                    assert measures.nth(k).locator(f"[data-rule='core/metrics.py {key}']").count() == 1, key
                assert _caps_said(main.locator("[data-measure=oversight_hours_per_merged]")) == _caps_expected()
                assert main.locator("[data-measure] [data-own-default]").count() == 1
                assert main.locator("[data-flow]").evaluate_all("els => els.map((e) => e.dataset.flow)") == \
                    [r["key"] for r in read["flow"]["rows"]]
                frames.save("area-reports-numbers")
                if found := frames.check("area:reports"):
                    wrong[f"numbers-{width}-{scheme}"] = found
                _tab(frames, "More reports", "reports")
                assert {main.locator("[data-report]").nth(k).get_attribute("data-report")
                        for k in range(main.locator("[data-report]").count())} >= {n for n, _ in dashboards.REPORTS}
                assert main.locator("[data-report=literacy]").count() == 1
                main.locator("[data-part=age]").wait_for()                          # issue age, built (STK-5767)
                assert main.locator("[data-part=burnup]").count() == 1 and main.locator(".nb").count() == 0
                assert main.locator("[data-differed-rule]").count() == len(read["verdicts"]["differed"])
                assert main.locator("[data-dashboard]").evaluate_all("els => els.map((e) => e.dataset.dashboard)") == \
                    [uid for _, uid, *_ in reports.DASHBOARDS]
                assert main.locator("[data-dashboard=mandately-health] [data-dashboard-part=overview]").count() == 1
                assert main.locator("[data-dashboards] [data-grafana]").count() == len(reports.DASHBOARDS)
                frames.save("area-reports-more")
                if found := frames.check("area:reports"):
                    wrong[f"more-{width}-{scheme}"] = found
                _tab(frames, "By outcome", "outcomes")                    # 2.81: the outcome layer's lines
                lines = [line for sc in read["outcomes"]["scopes"] for line in sc["lines"]]
                assert main.locator("[data-outcome]").count() == len(lines) > 0
                assert main.locator("[data-scope]").count() == len(read["outcomes"]["scopes"])
                assert [" ".join(t.replace("`", "").split()) for t in
                        main.locator("[data-outcome] [data-said]").all_inner_texts()] == \
                    [" ".join(line["said"].replace("`", "").split()) for line in lines]
                assert main.locator("[data-outcome] [data-rule^='core/outcomes.py ']").count() == len(lines)
                frames.save("area-reports-outcomes")
                if found := frames.check("area:reports"):
                    wrong[f"outcomes-{width}-{scheme}"] = found
                if reports_srv.name == "Watch week" and (width, scheme) == (1280, "light"):
                    assert _watch_says(p, {"decisions": 3, "asks": 0, "agreed": 0}).endswith(
                        ": 3 decisions and no ask, so there is nothing to compare.")
                    assert _watch_says(p, {"decisions": 1, "asks": 1, "agreed": 0}).endswith(
                        ": 1 decision, 1 would have asked, 0 agreed.")
            finally:
                frames.page.close()
    assert wrong == {}, wrong


def _caps_said(where) -> list[str]:
    """Oversight hours' caps as drawn under `where`: their source line and the caps in words (STK-2980, UI30)."""
    own = where.locator("[data-own-default=OVERSIGHT_CAPS]")
    assert own.count() == 1, own.count()
    return [" ".join(own.locator(s).inner_text().split()) for s in ("[data-from=OVERSIGHT_CAPS]", "[data-caps]")]


def _caps_expected() -> list[str]:
    """What the caps' lines say, from core.metrics OVERSIGHT_CAPS itself, in the Issue page's words."""
    from mandately.core import metrics
    c = metrics.OVERSIGHT_CAPS
    return ["Mandately's own default · core/metrics.py · OVERSIGHT_CAPS",
            f"Each answer counts up to {c['ask']} min, each step {c['step']}, each review {c['review']}."]


def _tab(frames, name: str, value: str) -> None:
    """Reports on one of its sections, by its link, its reads in: the week and the slice stay in the address beside it
    (each section an address, STK-5473)."""
    p = frames.page
    p.get_by_role("navigation", name="Reports").get_by_role("link", name=name, exact=True).click()
    p.locator(f"[data-main] [data-panel={value}]").wait_for()
    frames.settle()


def _watch_says(p, w: dict) -> str:
    """The watch week's line as Reports draws it for the watch numbers `w`: the stack's read answered with them (decision
    1 of the UI kit's inventory: a test watches the page, it calls none of its code), the page read again."""
    def answer(route):
        r = route.fetch()
        data = r.json()
        data["watch"] = {**data["watch"], **w}
        route.fulfill(response=r, json=data)
    head = re.compile(r".*/api/reports(\?.*)?$")                # the head's read alone, which holds the watch week
    p.route(head, answer)
    try:
        p.reload()
        line = p.locator("[data-main] [data-watch] p:not(.lbl)").first
        line.wait_for()
        return line.inner_text()
    finally:
        p.unroute(head)


def _numbers(p) -> list:
    """Every number of Every number as the page draws it, by its key: what a slice changes and All gives back."""
    return p.locator("[data-main] [data-measure]").evaluate_all(
        "els => els.map((e) => [e.dataset.measure, e.querySelector('[data-this]').textContent])")


def _class_option(data: dict) -> str:
    """The first class the week holds, as a filter names it (`class:C`)."""
    return next(f for f in data["slicing"]["facts"] if f["fact"] == "class")["options"][0]["key"]


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_reports_over_a_slice_changes_its_counts_and_all_is_the_whole_teams_read(reports_srv):
    """`?by=` reads one slice: a count changes, the baseline is not beside it and the sections say they are the whole
    team's; All (no `by`, or an empty one) is the read with no filter; a filter the page does not offer is refused."""
    whole = _reports(reports_srv)
    key = _class_option(whole)
    part = _reports(reports_srv, by=key)
    count = lambda d, k: next(m["value"] for m in d["measures"] if m["key"] == k)               # noqa: E731
    assert count(part, "merged_changes") < count(whole, "merged_changes")
    assert part["slicing"]["by"]["key"] == key and all(m["baseline"] is None for m in part["measures"])
    assert all(s["not_sliced"]["says"] == "whole team, not sliced" for s in part["sections"])
    assert part["outcomes"]["not_sliced"] == {"says": "whole team, not sliced",                  # core.outcomes `lines`
                                              "rule": {"file": "core/outcomes.py", "key": "lines"}}
    assert part["outcomes"]["not_sliced"]["rule"] == part["outcomes"]["rule"] and whole["outcomes"]["not_sliced"] is None
    all_ = _reports(reports_srv, by="")
    assert {k: v for k, v in all_.items() if k not in ("as_of", "reading")} == \
        {k: v for k, v in whole.items() if k not in ("as_of", "reading")}
    status, _, refused = call(reports_srv, "GET", "/api/reports?by=colour:red", headers=sign_in(reports_srv, "tok-ann")[0])
    assert status == 400 and "is not a filter this page offers" in refused["error"]


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_reports_draws_a_slice_at_400_and_1280_px_light_and_dark_and_all_gives_the_whole_team_back(
        reports_srv, browser, tmp_path):
    """One filter on (a class), framed at both widths and schemes as `area-reports-a-slice-<width>-<scheme>.png`: the
    banner names the slice, every number is the slice's, the baseline cells and each report section say "whole team,
    not sliced" with their rules, and All draws the whole team's numbers again."""
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(reports_srv, browser, width, scheme, into)
            try:
                frames.show("area:reports")
                p = frames.page
                _tab(frames, "Every number", "numbers")
                whole = _numbers(p)
                key = _class_option(_reports(reports_srv))
                p.locator("[data-main] [data-slice=class]").select_option(key)
                p.locator(f"[data-main] [data-sliced='{key}']").wait_for()
                frames.settle()
                main = p.locator("[data-main]")
                value = key.split(":", 1)[1]
                assert main.locator("[data-sliced] .banner-h").inner_text() == \
                    f"Class: {value}. Each number below counts this slice only."
                assert main.locator("[data-sliced] [data-rule='core/metrics.py sliced']").count() == 1
                assert main.locator("[data-sliced] [data-rule='core/metrics.py rebase']").count() == 1
                assert _numbers(p) != whole
                assert "by=" in p.evaluate("location.search") and p.evaluate("location.pathname") == "/reports"
                cells = main.locator("[data-measure] [data-not-sliced=baseline]")
                assert cells.count() == len(whole) and set(cells.all_inner_texts()) == {"whole team, not sliced"}
                frames.save("area-reports-a-slice")
                found = frames.check("area:reports")
                if found:
                    wrong[f"{width}-{scheme}"] = found
                _tab(frames, "More reports", "reports")                                # the slice holds on each tab
                for name in ("escapes", "learning", "scripts", "literacy"):
                    assert main.locator(f"[data-report={name}] [data-not-sliced={name}]").inner_text() == \
                        "whole team, not sliced"
                _tab(frames, "The week", "week")
                assert main.locator("[data-headline=release_to_done_median_h] .mvs").inner_text().endswith(
                    "baseline: whole team, not sliced")
                assert _caps_said(main.locator("[data-headline=oversight_hours_per_merged]")) == _caps_expected()
                assert "by=" in p.evaluate("location.search") and "tab=" not in p.evaluate("location.search")
                main.locator("[data-slice=class]").select_option("")                   # All: the whole team again
                main.locator("[data-sliced]").wait_for(state="detached")
                frames.settle()
                assert p.evaluate("location.search") == ""
                _tab(frames, "Every number", "numbers")
                assert _numbers(p) == whole and p.evaluate("location.search") == "?tab=numbers"
                assert main.locator("[data-not-sliced]").count() == 0
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_each_number_opens_its_rows_beside_the_page_and_its_csv_at_400_and_1280_px_light_and_dark(
        reports_srv, browser, tmp_path):
    """A number opens the rows it counts beside the page (STK-5767), framed as `area-reports-rows-...`: its words, how
    many rows over which period, the rows, and Export as CSV, which saves the read's CSV as it is; More reports draws issue
    age and the burn-up across projects (`area-reports-work-...`), a bucket opening its rows; and a date range in the
    week's place reads its days (`area-reports-range-...`), Show the week taking it off."""
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(reports_srv, browser, width, scheme, into)
            try:
                frames.show("area:reports")
                p = frames.page
                main = p.locator("[data-main]")
                _tab(frames, "Every number", "numbers")
                main.locator("[data-measure=merged_changes] [data-opens-rows=merged_changes]").click()
                rows = main.locator("[data-panel=merged_changes] [data-rows=merged_changes]")
                rows.wait_for()
                frames.settle()
                said = _rows(reports_srv, "merged_changes")
                assert "open=merged_changes" in p.evaluate("location.search")
                assert rows.locator("h2").inner_text() == "Merged changes"
                assert rows.locator("[data-rows-said]").inner_text() == f"{said['n']} rows counted, {said['period']}."
                assert rows.locator("[data-row]").count() == min(said["n"], 50) and said["n"] > 0
                with p.expect_download() as got:
                    rows.locator("[data-csv]").click()
                assert got.value.suggested_filename == said["file"]
                assert Path(got.value.path()).read_text(encoding="utf-8") == "\ufeff" + said["csv"]   # a byte-order mark first
                frames.save("area-reports-rows")
                found = frames.check("area:reports")
                if found:
                    wrong[f"rows-{width}-{scheme}"] = found
                p.keyboard.press("Escape")
                rows.wait_for(state="detached")
                assert "open=" not in p.evaluate("location.search")
                _tab(frames, "More reports", "reports")
                age = main.locator("[data-part=age]")
                age.wait_for()
                main.locator("[data-part=burnup] [data-week]").first.wait_for()
                assert age.locator("[data-age]").count() == 6
                frames.save("area-reports-work")
                bucket = age.locator("[data-opens-rows^='age.']").first
                key = bucket.get_attribute("data-opens-rows")
                bucket.click()
                main.locator(f"[data-panel='{key}'] [data-rows='{key}']").wait_for()
                assert main.locator(f"[data-panel='{key}'] [data-row]").count() == int(bucket.inner_text())
                p.keyboard.press("Escape")
                main.locator(f"[data-panel='{key}']").wait_for(state="detached")
                main.locator("[data-range-from]").fill("2026-11-13")
                main.locator("[data-range-to]").fill("2026-11-18")
                main.locator("[data-range='2026-11-13..2026-11-18']").wait_for()
                frames.settle()
                assert "since=2026-11-13" in p.evaluate("location.search") and "week=" not in p.evaluate("location.search")
                assert main.locator("[data-week-label]").inner_text() == "13 November to 18 November 2026"
                frames.save("area-reports-range")
                found = frames.check("area:reports")
                if found:
                    wrong[f"range-{width}-{scheme}"] = found
                main.locator("[data-range-off]").click()
                main.locator("[data-range='']").wait_for()
                assert "since=" not in p.evaluate("location.search")
            finally:
                frames.page.close()
    assert wrong == {}, wrong


def test_a_number_nothing_counts_toward_yet_never_says_nothing_happened():
    """The first run's week holds the `watch` word and its intake, which What the rules said counts as decisions: a number
    nothing in the week counts toward says so, never the CLI's "Nothing happened" beside them (STK-3977). A reason of its
    own (no spend source, no person acted) stays as it is."""
    from mandately import baseline
    from mandately.cli import reports
    why = {m["key"]: m["why"] for m in reports.measures({}, None, None, "USD")}
    assert why["release_to_done_median_h"] == reports.NOTHING_COUNTED == "Nothing in this period counts toward it yet"
    assert why["deploys"] == baseline.NO_SOURCE["deploys"].rstrip(".")
    assert not [k for k, w in why.items() if w and "happened" in w]


# --- the page's own speed (STK-5468): each screen's time to content, kept aside and read on Reports -------------------
@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_each_screens_time_to_content_is_kept_by_the_hour_and_reports_draws_the_week(reports_srv, browser, tmp_path):
    """A browser's time to content (POST /api/seen, ui/src/lib/speed.ts) is kept aside by the hour, which moves no
    screen; Reports reads the week's on top of its stored read: each screen's opens, the share within 200 ms and the
    time 95 in 100 kept under, most opened first; GET /api/seen names the reads of the views opened most, for the page
    to read ahead. Framed as `reports-seen-<width>-<scheme>.png`."""
    from mandately.core import reads
    from stack_page import element_frame
    h = sign_in(reports_srv, "tok-ann")[0]
    assert _reports(reports_srv)["seen"]["rows"] == []      # read once: the read tables' first read drops what is aside
    led = SQLiteLedger(reports_srv.ledger)
    try:
        at = reads.position(led)
    finally:
        led.db.close()
    for view, ms in (("area:inbox", 80), ("area:inbox", 150), ("area:inbox", 450), ("area:inbox", 900),
                     ("area:projects", 120)):
        assert call(reports_srv, "POST", "/api/seen", {"view": view, "ms": ms}, headers=h)[:3:2] == (200, {"kept": True})
    for wrong in ({"view": "area:nowhere", "ms": 80}, {"view": "area:inbox", "ms": -1}, {"view": "area:inbox"}):
        status, _, said = call(reports_srv, "POST", "/api/seen", wrong, headers=h)
        assert (status, said["error"]) == (400, "Send a view of the page and its milliseconds to content."), wrong
    led = SQLiteLedger(reports_srv.ledger)
    try:
        assert reads.position(led) == at                    # kept aside: no screen moved
    finally:
        led.db.close()
    seen = _reports(reports_srv)["seen"]
    assert seen["rows"] == [{"view": "area:inbox", "opens": 4, "within": 0.5, "p95": 1000},
                            {"view": "area:projects", "opens": 1, "within": 1.0, "p95": 200}]
    assert (seen["within_ms"], seen["rule"]) == (200, {"file": "cli/reports.py", "key": "seen_week"})
    assert call(reports_srv, "GET", "/api/seen", headers=h)[2] == {"warm": ["/api/inbox", "/api/projects"]}
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(reports_srv, browser, width, scheme, into)
            try:
                frames.show("area:reports")
                p = frames.page
                p.locator("[data-main] [data-tab=numbers]").click()
                card = p.locator("[data-main] [data-part=seen]")
                card.wait_for()
                assert card.locator("[data-seen='area:inbox'] td").all_inner_texts() == ["Inbox", "4", "50%", "1000 ms"]
                for folder in into:
                    element_frame(p, card, folder / f"reports-seen-{width}-{scheme}.png")
                found = frames.check("area:reports")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


def test_the_week_reads_its_own_days_alone_and_an_hour_before_the_oldest_week_offered_goes(tmp_path, monkeypatch):
    """`seen_week` reads each day of the week by its own prefix, never every hour kept; the hour's first time to content
    drops the hours before the oldest week the picker offers (reports `weeks`), so what is kept stays bounded."""
    from contextlib import contextmanager
    from types import SimpleNamespace
    from mandately.cli import reports
    from mandately.core import passes, reads
    led = SQLiteLedger(tmp_path / "l.db")
    reads.ensure(led)
    one = {"area:inbox": passes._binned(None, [80], reports.SEEN_MS)}
    for hour in ("2026-10-18T23", "2026-10-19T00", "2026-12-06T23", "2026-12-08T09"):
        reads.set_aside(led, f"{reports.SEEN}{hour}", one)
    asked, aside = [], reads.aside
    monkeypatch.setattr(reads, "aside", lambda ledger, prefix: asked.append(prefix) or aside(ledger, prefix))
    monday = datetime.datetime(2026, 12, 7, tzinfo=datetime.timezone.utc)
    rows = reports.seen_week(led, monday, monday + timedelta(days=7))["rows"]
    assert rows == [{"view": "area:inbox", "opens": 1, "within": 1.0, "p95": 100}]
    assert asked == [f"{reports.SEEN}2026-12-{d:02d}" for d in range(7, 14)]
    at = datetime.datetime(2026, 12, 10, 15, 30, tzinfo=datetime.timezone.utc)

    @contextmanager
    def opened():
        yield led
    pg = SimpleNamespace(team=object(), keeper=SimpleNamespace(clock=lambda: at), opened=opened)
    assert reports.api_seen(SimpleNamespace(page=pg), {"view": "area:inbox", "ms": 80}) == {"kept": True}
    assert reports.weeks(at)[-1]["label"] == "Week 43, from 19 October"
    assert list(aside(led, reports.SEEN)) == [f"{reports.SEEN}{h}" for h in (
        "2026-10-19T00", "2026-12-06T23", "2026-12-08T09", "2026-12-10T15")]
    led.db.close()


# --- the minutes idle with work (STK-4545, the idle measure of STK-4672) ----------------------------------------------
@pytest.mark.parametrize("reports_srv", ["This week"], indirect=True)
def test_reports_shows_the_minutes_idle_with_work_per_day_and_agent_at_400_and_1280_px(reports_srv, browser,
                                                                                     tmp_path):
    """The day's measure core.idle `record` keeps (`idle:<day>`), for each day of the week shown and each agent: the
    minutes idle with work waiting, beside the minutes each reason a person set held it. Every number, framed as
    `reports-idle-<width>-<scheme>.png` with the headless check's checks."""
    from mandately.core import idle
    from stack_page import element_frame
    days = [(MADE - timedelta(days=1)).date().isoformat(), MADE.date().isoformat()]
    led = SQLiteLedger(reports_srv.ledger)
    try:
        led.set_mark(f"{idle.MARK}{days[0]}", json.dumps({"agent-builder": {"role": "Builder", "idle": 47.5,
                                                                            "held": {"window": 120}}}))
        led.set_mark(f"{idle.MARK}{days[1]}", json.dumps({"agent-builder": {"role": "Builder", "idle": 12, "held": {}},
                                                          "agent-planner": {"role": "Planner", "idle": 0,
                                                                            "held": {"hold": 30}}}))
    finally:
        led.db.close()
    got = _reports(reports_srv)["idle"]
    assert [(d["day"], [(a["role"], a["idle"], [(h["reason"], h["min"]) for h in a["held"]]) for a in d["agents"]])
            for d in got["days"]] == [(days[0], [("Builder", 48, [("window", 120)])]),
                                      (days[1], [("Builder", 12, []), ("Planner", 0, [("hold", 30)])])]
    assert got["rule"] == {"file": "core/idle.py", "key": "record"}
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(reports_srv, browser, width, scheme, into)
            try:
                frames.show("area:reports")
                p = frames.page
                p.locator("[data-main] [data-tab=numbers]").click()
                card = p.locator("[data-main] [data-part=idle]")
                card.wait_for()
                assert card.locator("[data-idle-min]").all_inner_texts() == ["48 min", "12 min", "0 min"]
                assert card.locator(f"[data-idle-day='{days[1]}'][data-idle-agent=Planner]").inner_text().endswith(
                    "30 min by a hold")
                for folder in into:
                    element_frame(p, card, folder / f"reports-idle-{width}-{scheme}.png")
                found = frames.check("area:reports")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong
