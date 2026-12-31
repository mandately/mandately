"""The headline numbers, the health page and the rows the dashboards draw (STK-2700): every number is core.metrics',
oversight hours have their source (core.metrics `oversight`) and stay not measured, never 0, when no person acted, and
`mand health` says "Nothing needs you." until something does.

Every name, time and price here is made up for the test."""
from __future__ import annotations

import dataclasses
import json
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import baseline, cli
from mandately.cli import dashboards
from mandately.cli import report as report_cli
from mandately.core import (checks, control, engine, health, metrics, minter, notify, outcomes, passes, policy, push,
                            queue, reads, roles, said, schedule, seats, shipper,
                            timeouts)
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core import lines as core_lines

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)        # a Monday
ANN, REV = "ann@wexby.example", "rev@wexby.example"
PERSON, AGENT, BOT = Actor(ANN, "Ann"), Actor("agent-claude", "Claude", "agent"), Actor("claude[bot]", "c", "bot")


def hours(n: float) -> datetime:
    return T0 + timedelta(hours=n)


@pytest.fixture
def rules(tmp_path: Path) -> Path:
    d = tmp_path / "repo" / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"  reviewer: [{REV}]\nagents: [agent-claude]\n")
    life = (d / "lifecycle.yml").read_text()
    assert "in_review: {owner: reviewer, category: started}" in life
    (d / "lifecycle.yml").write_text(life.replace("in_review: {owner: reviewer, category: started}",
                                                  "in_review: {owner: reviewer, timeout_h: 1}"))
    return d


@pytest.fixture
def pol(rules: Path) -> policy.PolicySet:
    return policy.load(rules)


def apply(pol, led, kind: str, at: datetime, ref: str, who: Actor = PERSON, source: str = "board", eid: str = "",
          **data) -> None:
    engine.apply(Event(source, kind, at, ref, who, data, id=eid or f"{ref}:{kind}:{at.isoformat()}"), pol, led)


def two_weeks(pol) -> SQLiteLedger:
    """Two weeks of work: issues released and done, changes merged, agent runs with a price, one deploy."""
    led = SQLiteLedger()
    for week in range(2):
        for i in range(3):
            ref, at = f"WX-{week}{i}", hours(week * 168 + i * 5)
            apply(pol, led, "issue.created", at, ref, status="todo", impact="D", title="Fix the export")
            apply(pol, led, "issue.status", at + timedelta(hours=1), ref, AGENT, **{"from": "todo",
                                                                                   "to": "in_progress"})
            apply(pol, led, "issue.status", at + timedelta(hours=3 + i + week), ref, AGENT,
                  **{"from": "in_progress", "to": "done"})
            pr = f"wexby/api#{week}{i}"
            apply(pol, led, "pr.opened", at + timedelta(hours=1), pr, BOT, "git", paths=["a.py"], issue=ref)
            apply(pol, led, "pr.merged", at + timedelta(hours=2 + i), pr, BOT, "git", paths=["a.py"], issue=ref,
                  sha=f"m{week}{i}")
    apply(pol, led, "deploy.finished", hours(30), "wexby/api/deployments/1", BOT, "git", repo="wexby/api",
          environment="production", sha="m02", state="success", commits=[{"sha": "m00"}, {"sha": "m01"},
                                                                         {"sha": "m02"}])
    return led


OLD_REASON = ("Nothing records people's time yet. It needs the source agreed with you: Multica's times, or a "
              "short weekly note from your owner.")


# --- the rows the dashboards draw -----------------------------------------------------------------------------------
def test_days_and_weeks_start_at_midnight_and_on_monday_and_the_last_is_cut_at_until():
    assert metrics.periods(hours(5), hours(30), "day") == [(T0.replace(hour=0), T0.replace(hour=0) + timedelta(days=1)),
                                                          (T0.replace(hour=0) + timedelta(days=1), hours(30))]
    weeks = metrics.periods(hours(50), hours(200), "week")
    assert [s.weekday() for s, _ in weeks] == [0, 0] and weeks[-1][1] == hours(200)
    assert metrics.periods(hours(1), hours(2), "window") == [(hours(1), hours(2))]
    with pytest.raises(ValueError, match="month"):
        metrics.periods(hours(1), hours(2), "month")


def test_the_table_holds_measure_flow_dora_and_verdicts_for_each_period_and_nothing_else(pol):
    led = two_weeks(pol)
    since, until = T0.replace(hour=0), T0.replace(hour=0) + timedelta(days=14)
    rows = metrics.table(pol, led, since, until, "week")
    assert {(r["since"], r["until"]) for r in rows} == set(metrics.periods(since, until, "week"))
    for s, u in metrics.periods(since, until, "week"):
        got = {r["key"]: (r["value"], r["n"]) for r in rows if r["since"] == s}
        m, f, d, v = (fn(pol, led, s, u) for fn in (metrics.measure, metrics.flow, metrics.dora, metrics.verdicts))
        assert {k: got[k][0] for k, _ in metrics.MEASURES} == {k: m[k] for k, _ in metrics.MEASURES}
        assert got["release_to_done_median_h"][1] == m["release_to_done_n"] == 3
        assert got["cost_per_merged_change"][1] == m["merged_changes"] == 3
        assert got["flow.wip_at_end"][0] == f["wip_at_end"]
        assert {k.removeprefix("flow.time_in_state."): v_ for k, (v_, _) in got.items()
                if k.startswith("flow.time_in_state.")} == f["time_in_state_median_h"]
        assert {k: got[f"delivery.{k}"][0] for k, _ in metrics.DELIVERY_KEYS} == \
            {k: d[k] for k, _ in metrics.DELIVERY_KEYS}
        assert {k: got[f"rules.{k}"][0] for k in metrics.VERDICT_KEYS} == {k: v["counts"][k] for k in
                                                                          metrics.VERDICT_KEYS}
        assert got["rules.disagreed"][0] == v["disagreed"] and got["rules.asks_agreed"][0] == v["asks_agreed"]
    first = {r["key"]: r["value"] for r in rows if r["since"] == since}
    assert first["merged_changes"] == 3 and first["delivery.deploys"] == 1


def test_no_delivery_rows_until_the_ledger_holds_a_deploy(pol):
    led = SQLiteLedger()
    apply(pol, led, "issue.created", hours(1), "WX-1", status="todo", impact="D")
    keys = {r["key"] for r in metrics.table(pol, led, T0, hours(24), "day")}
    assert not any(k.startswith("delivery.") for k in keys) and "rules.record" in keys


def test_the_store_holds_the_tables_rows_with_their_labels_and_a_second_write_replaces_them(pol, tmp_path):
    led = two_weeks(pol)
    now = hours(14 * 24)
    base = {"window": {"from": (T0 - timedelta(days=90)).isoformat(), "to": T0.isoformat(), "weeks": 12.9},
            "release_to_done_median_h": 31.0, "release_to_done_n": 48, "merged_changes": 40,
            "cost_per_merged_change": None, "oversight_hours_per_merged": None,
            "unknown": {"oversight_hours_per_merged": OLD_REASON}}       # a baseline measured before the source
    rows = dashboards.store_rows(pol, led, T0, now, base)
    week_rows = [r for r in rows if r["period"] == "week"]
    want = metrics.table(pol, led, T0, now, "week")
    assert [(r["since"], r["key"], r["value"], r["n"]) for r in week_rows] == \
        [(r["since"], r["key"], r["value"], r["n"]) for r in want]
    b = {r["key"]: r for r in rows if r["period"] == "baseline"}
    assert (b["release_to_done_median_h"]["value"], b["release_to_done_median_h"]["n"]) == (31.0, 48)
    assert (b["oversight_hours_per_merged"]["value"], b["oversight_hours_per_merged"]["note"]) == (None, OLD_REASON)
    labels = dict(metrics.MEASURES)
    assert all(r["label"] == labels[r["key"]] for r in rows if r["key"] in labels)
    units = {r["key"]: r["unit"] for r in week_rows}
    assert (units["release_to_done_median_h"], units["cost_per_merged_change"], units["merged_changes"],
            units["oversight_hours_per_merged"]) == ("h", "USD", "", "h")

    db = sqlite3.connect(tmp_path / "store.db")
    lines = dashboards.health_rows(dashboards.health_data(pol, led, now, 24))
    dashboards.write_store(db, rows, lines, now, pol.version[:8], mark="?", grant=False)
    stored = db.execute("SELECT period, key, value, n, label, unit FROM measures").fetchall()
    assert len(stored) == len(rows)
    one = db.execute("SELECT value, n, note FROM measures WHERE period = 'week' AND since = ? AND "
                     "key = 'oversight_hours_per_merged'", (T0.replace(hour=0).isoformat(),)).fetchone()
    assert one == (None, 3, outcomes.NO_PEOPLE_TIME)        # 3 merged, no person acted: not measured, never 0
    assert db.execute("SELECT kind, line FROM health ORDER BY position").fetchall() == \
        [(h["kind"], h["line"]) for h in lines]

    dashboards.write_store(db, rows, lines, now, pol.version[:8], mark="?", grant=False)
    assert db.execute("SELECT count(*) FROM measures").fetchone()[0] == len(rows)   # written again: the same rows
    first_day = [r for r in rows if (r["period"], r["since"]) == (rows[0]["period"], rows[0]["since"])]
    dashboards.write_store(db, first_day[:5], [{"position": 1, "kind": "clear", "line": dashboards.HEALTH_CLEAR,
                                                "count": 0}], now, pol.version[:8], mark="?", grant=False)
    in_baseline = sum(r["period"] == "baseline" for r in rows)       # a write without a baseline leaves none
    assert db.execute("SELECT count(*) FROM measures").fetchone()[0] == len(rows) - len(first_day) + 5 - in_baseline
    assert db.execute("SELECT line FROM health").fetchall() == [(dashboards.HEALTH_CLEAR,)]


def test_a_moved_baseline_replaces_the_old_one_so_the_dashboards_draw_one(pol, tmp_path):
    led = two_weeks(pol)
    now = hours(14 * 24)
    base = {"window": {"from": (T0 - timedelta(days=90)).isoformat(), "to": T0.isoformat(), "weeks": 12.9},
            "release_to_done_median_h": 31.0, "release_to_done_n": 48, "merged_changes": 40}
    db = sqlite3.connect(tmp_path / "store.db")
    dashboards.write_store(db, dashboards.store_rows(pol, led, T0, now, base), [], now, "v1", mark="?", grant=False)
    moved = {**base, "window": {"from": (T0 - timedelta(days=60)).isoformat(), "to": hours(48).isoformat(),
                                "weeks": 8.9}, "release_to_done_median_h": 27.0}
    rows = dashboards.store_rows(pol, led, T0, now, moved)
    dashboards.write_store(db, rows, [], now, "v1", mark="?", grant=False)
    stored = db.execute("SELECT key, count(*), min(since), min(value) FROM measures WHERE period = 'baseline' "
                        "GROUP BY key").fetchall()
    assert stored and {k for k, *_ in stored} == {r["key"] for r in rows if r["period"] == "baseline"}
    assert all(n == 1 and since == moved["window"]["from"] for _, n, since, _ in stored)
    assert dict((k, v) for k, _, _, v in stored)["release_to_done_median_h"] == 27.0


def test_the_store_in_postgres_takes_the_same_rows(pol, postgres_dsn):
    import psycopg
    led = two_weeks(pol)
    now = hours(14 * 24)
    rows = dashboards.store_rows(pol, led, T0, now, None)
    db = psycopg.connect(postgres_dsn())
    dashboards.write_store(db, rows, dashboards.health_rows(dashboards.health_data(pol, led, now, 24)), now, "v1")
    dashboards.write_store(db, rows, [], now, "v1")
    assert db.execute("SELECT count(*) FROM measures").fetchone()[0] == len(rows)
    assert db.execute("SELECT value FROM measures WHERE key = 'release_to_done_median_h' AND n = 0 LIMIT 1") \
        .fetchone() in (None, (None,))                                   # not measured stays NULL, never 0
    db.close()


# --- the headline --------------------------------------------------------------------------------------------------
def test_the_headline_is_three_numbers_with_their_counts_and_oversight_hours_from_their_source(pol):
    led = two_weeks(pol)
    since, until = T0.replace(hour=0), T0.replace(hour=0) + timedelta(days=7)
    base = {"window": {"from": "2026-08-17T00:00:00+00:00", "to": "2026-11-16T00:00:00+00:00", "weeks": 13.0},
            "release_to_done_median_h": 31.0, "release_to_done_n": 48, "merged_changes": 40,
            "cost_per_merged_change": 2.5, "oversight_hours_per_merged": None}
    data = dashboards.headline_data(pol, led, since, until, base, hours(200))
    nums = {n["key"]: n for n in data["numbers"]}
    assert [n["label"] for n in data["numbers"]] == [dict(metrics.MEASURES)[k] for k in metrics.HEADLINE]
    m = metrics.measure(pol, led, since, until)
    assert nums["release_to_done_median_h"]["value"] == m["release_to_done_median_h"]
    assert nums["release_to_done_median_h"]["n"] == m["release_to_done_n"] == 3
    over = nums["oversight_hours_per_merged"]
    assert m["oversight_hours_per_merged"] is None and m["merged_changes"] == 3       # no person acted in the week
    assert (over["value"], over["n"], over["note"]) == (None, None, outcomes.NO_PEOPLE_TIME)

    text = dashboards.headline_text(json.loads(json.dumps(data)), "Week 47 of 2026", Path("l.db"))
    lines = text.splitlines()
    assert lines[1].startswith("Derived at 17:00 UTC on 24 November 2026 from the ledger at l.db.")
    assert "baseline, 13 weeks" in lines[3]
    rtd = next(line for line in lines if line.startswith("  Release to done, median hours"))
    assert f"{m['release_to_done_median_h']:g} h (3 issues)" in rtd and rtd.endswith("31 h (48 issues)")
    assert next(line for line in lines if line.startswith("  Cost per merged change")).endswith(
        "2.5 USD (40 merged changes)")
    row = next(line for line in lines if line.startswith("  Oversight hours per merged change "))
    assert row.split()[-4:] == ["not", "measured", "not", "measured"] and " 0" not in row      # never 0
    assert f"  Oversight hours per merged change: not measured. {outcomes.NO_PEOPLE_TIME}" in text


def test_every_reader_of_oversight_hours_says_not_measured_for_a_window_where_no_person_acted(pol):
    """A week with merged changes and no person's act: oversight hours and the mix by people's minutes both say not
    measured, with the same line, in the measure, the headline, the store, the baseline and the report. The next
    week, with a person's review, both measure."""
    led = SQLiteLedger()
    for week, ref in ((0, "WX-1"), (1, "WX-2")):
        at, pr = hours(week * 168), f"wexby/api#{week + 1}"
        apply(pol, led, "issue.created", at, ref, status="todo", impact="D")
        apply(pol, led, "pr.opened", at + timedelta(hours=1), pr, BOT, "git", paths=["a.py"], issue=ref)
        if week:
            apply(pol, led, "pr.review", at + timedelta(hours=2), pr, PERSON, "git", state="approved", issue=ref)
        apply(pol, led, "pr.merged", at + timedelta(hours=3), pr, BOT, "git", paths=["a.py"], issue=ref, sha=pr[-1])
    empty = (T0.replace(hour=0), T0.replace(hour=0) + timedelta(days=7))
    acted = (empty[1], empty[1] + timedelta(days=7))
    scope = outcomes.Scope(None)

    m = metrics.measure(pol, led, *empty)
    assert (m["merged_changes"], m["oversight_acts"], m["oversight_hours_per_merged"]) == (1, 0, None)
    assert outcomes.person_minutes(pol, led, *empty, scope)["not_measured"] == outcomes.NO_PEOPLE_TIME
    assert baseline.measure(pol, led, *empty)["unknown"]["oversight_hours_per_merged"] == outcomes.NO_PEOPLE_TIME
    over = next(n for n in dashboards.headline_data(pol, led, *empty, None, empty[1])["numbers"]
                if n["key"] == "oversight_hours_per_merged")
    assert (over["value"], over["note"]) == (None, outcomes.NO_PEOPLE_TIME)
    week = next(r for r in dashboards.store_rows(pol, led, empty[0], empty[1], None)
                if r["period"] == "week" and r["key"] == "oversight_hours_per_merged")
    assert (week["value"], week["note"]) == (None, outcomes.NO_PEOPLE_TIME)
    text = report_cli.report_text(report_cli.report_data(pol, led, *empty, None, week=True), "Week 47 of 2026", "l.db")
    assert f"  Oversight hours per merged change: not measured. {outcomes.NO_PEOPLE_TIME}" in text

    m = metrics.measure(pol, led, *acted)
    people = outcomes.person_minutes(pol, led, *acted, scope)
    assert people["not_measured"] is None and people["value"]["total"] == m["oversight_minutes"] == 30.0
    assert (m["oversight_acts"], m["oversight_hours_per_merged"]) == (1, 0.5)     # a review's 30 minutes, 1 merged


def test_a_missing_number_says_why_from_the_reader_side(pol):
    data = dashboards.headline_data(pol, SQLiteLedger(), T0, hours(24), None, hours(24))
    notes = {n["key"]: n["note"] for n in data["numbers"]}
    assert notes["release_to_done_median_h"] == notes["cost_per_merged_change"] == \
        "Nothing happened in this period to measure it from."
    text = dashboards.headline_text(data, "Today", Path("l.db"))
    assert "No baseline yet. Run mand baseline" in text and "baseline," not in text


def test_mand_headline_and_health_read_the_ledger(rules, pol, tmp_path, capsys):
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    apply(pol, led, "issue.created", datetime.now(timezone.utc) - timedelta(hours=1), "WX-1", status="todo",
          impact="D")
    led.set_cursor("watch:board", datetime.now(timezone.utc))
    repo = ["-C", str(rules.parent), "--unmerged", "--state", str(state)]
    assert cli.main(["-C", str(rules.parent), "headline", "--unmerged", "--state", str(state), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [n["key"] for n in data["numbers"]] == list(metrics.HEADLINE)
    assert cli.main(["-C", str(rules.parent), "health", "--unmerged", "--state", str(state)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Nothing needs you.\n") and "the last 24 hours" in out
    assert cli.main(["-C", str(rules.parent), "health", *repo[2:], "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["nothing"] is True
    assert cli.main(["-C", str(rules.parent), "health", "--unmerged", "--state", str(tmp_path / "none")]) == 1
    assert "No ledger yet" in capsys.readouterr().err


# --- the health page -----------------------------------------------------------------------------------------------
NOW = hours(48)


def clean(pol) -> SQLiteLedger:
    """A ledger with nothing wrong: work done, the watch passed a minute ago, the runner checked and found nothing."""
    led = SQLiteLedger()
    apply(pol, led, "issue.created", hours(1), "WX-1", status="todo", impact="D")
    apply(pol, led, "issue.status", hours(2), "WX-1", AGENT, **{"from": "todo", "to": "done"})
    led.set_cursor("watch:board", NOW - timedelta(minutes=1))
    led.set_cursor("watch:git", NOW - timedelta(minutes=1))
    led.set_mark(health.ISOLATION, health.isolation_mark(NOW - timedelta(minutes=5), 2, 3, 0))
    return led


def test_a_clean_ledger_needs_nobody(pol):
    led = clean(pol)
    assert health.check(pol, led, NOW, NOW - timedelta(hours=24)) == []
    data = dashboards.health_data(pol, led, NOW, 24)
    assert data["nothing"] and dashboards.health_text(data, Path("l.db")).splitlines()[0] == "Nothing needs you."
    assert dashboards.health_rows(data) == [{"position": 1, "kind": "clear", "line": "Nothing needs you.",
                                             "count": 0}]


def test_each_thing_that_needs_a_person_is_one_line(pol, monkeypatch):
    led = clean(pol)
    # late: in review for 3 hours, its limit 1
    apply(pol, led, "issue.created", NOW - timedelta(hours=5), "WX-2", status="todo", impact="D")
    apply(pol, led, "issue.status", NOW - timedelta(hours=3), "WX-2", AGENT, **{"from": "todo", "to": "in_review"})
    # a failed run, and one that failed two days ago (outside the window)
    for task, at in (("t1", NOW - timedelta(hours=2)), ("t0", NOW - timedelta(hours=47))):
        apply(pol, led, "run.started", at - timedelta(minutes=30), f"WX-2/runs/{task}", AGENT, job_id=task,
              request="WX-2", agent="agent-claude", eid=f"run:{task}:started")
        apply(pol, led, "run.finished", at, f"WX-2/runs/{task}", AGENT, job_id=task, request="WX-2",
              outcome="failed", eid=f"run:{task}:finished")
    # a scheduled job whose last run failed (STK-3063)
    led.set_mark("schedule:report", queue.Run("report", NOW - timedelta(hours=1), NOW - timedelta(hours=1),
                                              NOW - timedelta(minutes=59), 2).mark())
    # a run the build seat's usage limit stopped: deferred, not failed, and its seat held until 11:02 (STK-3036)
    apply(pol, led, "run.started", NOW - timedelta(hours=1), "WX-2/runs/s1", AGENT, job_id="s1", request="WX-2",
          agent="agent-claude", eid="run:s1:started")
    apply(pol, led, "run.finished", NOW - timedelta(minutes=30), "WX-2/runs/s1", AGENT, job_id="s1", request="WX-2",
          outcome="failed", error="You've hit your session limit · resets 11am (UTC)", eid="run:s1:finished")
    stopped = led.get("board:WX-2/runs/s1")
    stopped.data["seat"] = "build"
    led.put(stopped)
    seats.record(pol, led, NOW)
    # Ann's `go` woke the agent twice, each run given that comment alone: one ended at once, one read its brief
    apply(pol, led, "issue.comment", NOW - timedelta(hours=4), "WX-2", text="go", eid="multica:c-go")
    for task, out in (("w1", 40), ("w2", 9000)):
        woke = {"job_id": task, "request": "WX-2", "agent": "agent-claude", "trigger": "comment",
                "trigger_comment": "multica:c-go", "delivered": ["multica:c-go"]}
        apply(pol, led, "run.started", NOW - timedelta(hours=4) + timedelta(seconds=10), f"WX-2/runs/{task}", AGENT,
              eid=f"run:{task}:started", **woke)
        apply(pol, led, "run.finished", NOW - timedelta(hours=3), f"WX-2/runs/{task}", AGENT, outcome="ok",
              usage=[{"model": "claude-big", "output_tokens": out}], eid=f"run:{task}:finished", **woke)
    # an item given to the Builder that started no run, retried once (STK-3040)
    apply(pol, led, "issue.created", NOW - timedelta(hours=2), "WX-9", status="todo", impact="D")
    row = led.get("board:WX-9")
    row.data["starts"] = {"multica-agent:a-builder": {
        "name": "Builder", "via": "assignment", "since": (NOW - timedelta(hours=2)).isoformat(),
        "event": "dispatch:WX-9", "missed": (NOW - timedelta(minutes=110)).isoformat(),
        "retried": (NOW - timedelta(minutes=110)).isoformat()}}
    led.put(row)
    # a refusal, and its copy on the row it was said for (counted once)
    led.record(Transition("board:WX-3", NOW - timedelta(hours=1), "todo", "bo", "person", event="c9",
                          verdict="refuse", rule="command.go@abcdef12", reason="Bo may not say go."))
    led.record(Transition("board:WX-4", NOW - timedelta(hours=1), "todo", "bo", "person", event="c9#for:WX-4",
                          verdict="refuse", rule="command.go@abcdef12", reason="Bo may not say go.",
                          data={"base": "c9", "for": "WX-4"}))
    # the same issue asked for a release twice, the second today; and an ask the board did not take
    for i, at in enumerate((NOW - timedelta(hours=40), NOW - timedelta(hours=2))):
        led.put(Row(id=f"board:WX-5/asks/e{i}", kind="ask", state="open", opened=at, updated=at, owner="release",
                    refs=["board:WX-5"], data={"needs": "release"}))
    led.put(Row(id="board:WX-6/asks/e1", kind="ask", state="unposted", opened=NOW - timedelta(hours=1),
                updated=NOW - timedelta(hours=1), owner="go", refs=["board:WX-6"], data={"needs": "go"}))
    # an issue assigned to the owner that is neither an ask nor a step (STK-2686)
    led.put(Row(id="board:WX-7", kind="request", state="todo", opened=NOW - timedelta(hours=4),
                updated=NOW - timedelta(hours=4), data={"assignee": ANN, "assignee_type": "person", "stray": {
                    "at": (NOW - timedelta(hours=1)).isoformat(), "event": "e7", "owner": ANN, "comment": None}}))
    # released work the live admission holds: who filed it, which an `unasked` rule reads, is not known (STK-2986)
    led.put(Row(id="board:WX-8", kind="request", state="todo", opened=NOW - timedelta(hours=3),
                updated=NOW - timedelta(hours=3), data={"admission": {
                    "verdict": "not_compared", "why": "A4: not released", "table": "admission",
                    "unknown": ["released"], "at": (NOW - timedelta(hours=2)).isoformat()}}))
    # an item whose `after` names a date, which holds nothing back (STK-3026)
    led.put(Row(id="board:WX-10", kind="request", state="todo", opened=NOW - timedelta(hours=2),
                updated=NOW - timedelta(hours=2), data={"metadata": {"after": "WX-1, 2026-12-01"}}))
    # the watch stopped 3 hours ago; the runner's last check found 2 things
    led.set_cursor("watch:board", NOW - timedelta(hours=3))
    led.set_cursor("watch:git", NOW - timedelta(hours=3))
    led.set_mark(health.ISOLATION, health.isolation_mark(NOW - timedelta(minutes=5), 2, 3, 2))
    # what two jobs said with `mand notice` in the last day, one of them five times (STK-3484)
    said.say(led, "Hygiene, urgent: the disk is 91% full", "", "job.said", "hygiene", NOW - timedelta(hours=5))
    for h in (4, 3, 2, 1):
        said.say(led, f"Hygiene, urgent: the disk is 9{h}% full", "", "job.said", "hygiene", NOW - timedelta(hours=h))
    said.say(led, "facts check: nothing to check", "no settings file", "job.empty", "facts-check", NOW - timedelta(hours=3))
    # the watch's passes have been longer than its cadence for 20 minutes (STK-3484)
    led.set_mark(passes.SLOW, json.dumps({"since": (NOW - timedelta(minutes=20)).isoformat(), "every": 60}))
    # the watch's passes fail whole, four within 30 minutes, and one source could not be connected (STK-3484)
    for minute in (4, 3, 2, 1):
        passes.failed(led, NOW - timedelta(minutes=minute), "connections.yml: `alerts[0].server` is reset and started "
                      "through Hetzner, and HCLOUD_TOKEN is not set.")
    passes.keep_unconnected(led, {"alerts[0].server": "HCLOUD_TOKEN is not set on this machine."},
                            NOW - timedelta(minutes=10))
    reads.set_aside(led, passes.LAST, {"at": NOW.isoformat(), "seconds": 88.2, "every": 60,
                                       "steps": {"proposals": 31.04, "merge-check": 14.2, "dispatch": 9.0, "read": 2.0},
                                       "chain": {"holds": False, "broke": 412, "why": "the chain breaks at seq 412: "
                                                 "the entry, or the one before it, changed after it was recorded"}})
    # 10 comments the board's stream never pushed, which the poll read (STK-4776): the pack's limits.push_missed
    led.set_mark(push.MARK, json.dumps({"missed": [{"ref": "WX-2", "kind": "issue.comment",
                                                    "at": (NOW - timedelta(minutes=m)).isoformat()}
                                                   for m in range(21, 11, -1)]}))
    # an incident with no triage note (writes off), and a budget past its cap this month (STK-2691)
    led.put(Row(id="incident:grafana:err1@x", kind="incident", state="open", opened=NOW - timedelta(minutes=20),
                updated=NOW - timedelta(minutes=20), data={"key": "err1", "name": "High error rate", "issue": None}))
    led.put(Row(id="spend:agents:2026-11", kind="spend", state="past_cap", opened=NOW - timedelta(days=17),
                updated=NOW - timedelta(hours=1),
                data={"reading": True, "budget": "agents", "mtd": 105.0, "cap": 100.0, "currency": "USD"}))
    pol = dataclasses.replace(pol, caps={"agents": {"month": 100.0, "task": None, "warn": 0.7, "models": []}})
    # a notice the team chat refused twice, and one it took (STK-3037)
    led.set_mark("notify:slack:ask:board:WX-5/asks/e1", json.dumps({
        "state": "failed", "at": (NOW - timedelta(minutes=30)).isoformat(), "tries": 2, "kind": "ask",
        "text": "WX-5 waits for a `release`.", "error": "slack: the webhook answered HTTP 404: no_service"}))
    led.set_mark("notify:slack:ask:board:WX-5/asks/e0", json.dumps({"state": "pushed", "at": NOW.isoformat()}))
    # a rule change the watch proposed, its pull request open, and one declined (STK-2687)
    for n, state in ((1, "declined"), (2, "open")):
        led.put(Row(id=f"policy:classes.C.start/{n}", kind="proposal", state=state, opened=NOW - timedelta(hours=9 - n),
                    updated=NOW - timedelta(hours=9 - n), closed=NOW - timedelta(hours=7) if n == 1 else None,
                    data={"rule": "classes.C.start", "round": n, "pull_request": f"wexby/rules#{n}",
                          "title": "Class C work starts without a release"}))
    # a test box still up 2 hours past its time, and one deleted on time (STK-2690)
    for n, closed in ((1, None), (2, NOW - timedelta(hours=5))):
        led.put(Row(id=f"box:wx/api#5/{n}", kind="box", state="up" if closed is None else "deleted",
                    opened=NOW - timedelta(hours=50), updated=NOW - timedelta(hours=50), closed=closed,
                    data={"name": f"mandately-{n}", "until": (NOW - timedelta(hours=2)).isoformat()}))
    # the Steward's last canary failed on WX-1, and nobody has said `go` there since (STK-3032)
    led.put(Row(id="canary:steward:1", kind="canary", state="FAIL", opened=NOW - timedelta(hours=3),
                updated=NOW - timedelta(hours=2), closed=NOW - timedelta(hours=2), outcome="FAIL",
                data={"issue": "WX-1", "agent": "Steward", "sha": "c" * 40, "nonce": "abc123"}))
    # the control issue WX-1, the watch's mark: Ann's `hold`, a capacity word and a `watch` stand (STK-2682), and an
    # `autogo D` and an `autoship off` (STK-3001), a `split` and a `pot` (STK-3042 B50), and a `shift` (STK-3092)
    led.put(Row(id="board:WX-1", kind="request", state="todo", opened=NOW - timedelta(days=9),
                updated=NOW - timedelta(days=9)))
    led.set_mark(control.MARK, "WX-1")
    for m, rule, end, reason, values in (
            (50, "control.hold", "", f"{ANN} said `hold`.", {}),
            (40, "control.capacity", ":capacity:builder.md=3", "Builder takes 3 items at once.",
             {"file": "builder.md", "n": 3}),
            (30, "control.watch", "", "Back to the watch week.", {}),
            (20, "control.autogo", ":autogo=D", "Automatic go covers class D.", {"level": "D"}),
            (10, "control.autoship", ":autoship=off", "Automatic ship is off.", {"level": "off"}),
            (8, "control.split", ":split=70/30", "Split 70/30.", {"value": "70/30"}),
            (6, "control.pot", ":pot:agents=300/20", "The agents budget's caps.",
             {"budget": "agents", "month": 300.0, "task": 20.0}),     # what core.control `track` records
            (4, "control.shift", "", "The shift starts.", {})):
        led.record(Transition("board:WX-1", NOW - timedelta(minutes=m), "todo", ANN, "person", from_state="todo",
                              event=f"c-{m}#control{end}", verdict="proceed", rule=rule, reason=reason,
                              data={"base": f"c-{m}", **values}))

    # a project at a stage playbooks.yml does not name, so no word moves it on, and one at the end of its path (STK-3055)
    for name, stage in (("Pilot", "launch"), ("Old site", "retire")):
        led.set_mark(f"{checks.MARK}{name}", json.dumps(["It runs"]))
        led.set_mark(f"{checks.STAGE_MARK}{name}", stage)

    # main red in `e2e` with nothing left to run it again, and a check that flaked an hour ago (STK-3385)
    led.put(Row(id="main:wexby/api/e2e@aaaaaaaaaaaa", kind="main", state="red", opened=NOW - timedelta(hours=2),
                updated=NOW - timedelta(hours=1), data={"repo": "wexby/api", "check": "e2e", "end": "failure",
                                                        "told": {"to": "Reviewer"}}))
    led.put(Row(id="main:wexby/api/ci@bbbbbbbbbbbb", kind="main", state="flaky", opened=NOW - timedelta(hours=2),
                updated=NOW - timedelta(hours=1), closed=NOW - timedelta(hours=1), outcome="flaky",
                data={"repo": "wexby/api", "check": "ci", "failed": {"ci": {"tests": ["tests/test_a.py::test_b"]}}}))

    # a released item under host-session work, which never gets a plan, so nobody gives it out (STK-3306)
    led.put(Row(id="board:WX-11", kind="request", state="todo", opened=NOW - timedelta(hours=5),
                updated=NOW - timedelta(hours=5), data={"route": {"kind": "host", "start": "take", "wait": "none"}}))
    led.put(Row(id="board:WX-12", kind="request", state="todo", opened=NOW - timedelta(hours=4),
                updated=NOW - timedelta(hours=4), data={"parent": "WX-11", "title": "Copy the cache",
                                                        "route": {"kind": "item", "start": "alone", "wait": "none"}}))

    # finished work held open: its one item closed done, its `more_lands` mark still on it (STK-4536)
    led.put(Row(id="board:WX-60", kind="request", state="in_progress", opened=NOW - timedelta(hours=10),
                updated=NOW - timedelta(hours=5), data={"route": {"kind": "request", "start": "alone", "wait": "none"},
                                                        "metadata": {"more_lands": "land/wx-60-docs"}}))
    led.put(Row(id="board:WX-61", kind="request", state="done", opened=NOW - timedelta(hours=9),
                updated=NOW - timedelta(hours=5), closed=NOW - timedelta(hours=5), outcome="done",
                data={"parent": "WX-60"}))

    # a request holding its work slot 8 hours, past selection.yml `slot_limit_h`, with nothing running on it (STK-3356)
    # and a rule row whose end came on 1 November (`until`, core.ends, STK-4127)
    pol.selection = {"params": {"slot_limit_h": 6},
                     "auto_candidate": [{"when": ["backlog"], "then": "skip", "why": "B6: frozen", "until": "2026-11-01"},
                                        {"when": [], "then": "propose", "why": "B6: propose"}]}
    led.put(Row(id="board:WX-13", kind="request", state="in_progress", opened=NOW - timedelta(hours=9),
                updated=NOW - timedelta(hours=8), data={"admission": {
                    "verdict": "admit", "why": "A14: a slot is free", "table": "admit", "unknown": [],
                    "class": "standard", "at": (NOW - timedelta(hours=8)).isoformat()}}))

    # the breaker tripped on WX-2: `after` would have woken Claude a 7th time in an hour, and nobody has spoken there since
    # (core.reactions `_breaker`, STK-3356); with s1 above, these are its 6 runs within 60 minutes
    for task, m in (("l1", 50), ("l2", 45), ("l3", 40), ("l4", 35), ("l5", 20)):
        apply(pol, led, "run.started", NOW - timedelta(minutes=m), f"WX-2/runs/{task}", AGENT, job_id=task,
              request="WX-2", agent="agent-claude", eid=f"run:{task}:started")
        apply(pol, led, "run.finished", NOW - timedelta(minutes=m - 2), f"WX-2/runs/{task}", AGENT, job_id=task,
              request="WX-2", outcome="ok", eid=f"run:{task}:finished")
    trip = NOW - timedelta(minutes=20)
    led.record(Transition("board:WX-2", NOW - timedelta(minutes=19), "in_review", "mandately", "bot",
                          from_state="in_review", event=f"loop@{trip.isoformat()}#reactions.after#agent-claude#Claude",
                          verdict="record", rule="reactions.tripped", reason="Claude was started 6 times on WX-2.",
                          data={"at": trip.isoformat(), "row": "reactions.after", "agent": "agent-claude",
                                "name": "Claude"}))

    # merged code of class D work, which ships alone, 30 h without a deploy, past ship.yml `alone_wait_h`; and the
    # app's train behind the web's, whose deploy failed after its `ship` (core.shipper `keep_alone`, `behind`, STK-4180)
    pol.ship = {"alone_wait_h": 24}
    led.set_mark(shipper.ALONE_WAITS, json.dumps([{"key": "WX-14", "row": "board:WX-14", "class": "D",
                                                   "repos": ["wexby/api"],
                                                   "since": (NOW - timedelta(hours=30)).isoformat()}]))
    led.set_mark(f"{shipper.ASKING}dep-1", json.dumps({
        "kind": "departure", "issue": "WX-1", "event": "dep-1", "at": (NOW - timedelta(hours=3)).isoformat(),
        "pins": {"wexby/api": "c" * 40}, "named": ["WX-15"], "asked": ["wexby/api (web.yml)"],
        "behind": [{"unit": "wexby/api (app.yml)", "follows": "wexby/api (web.yml)", "how": "failed", "issue": "WX-16",
                    "at": (NOW - timedelta(hours=2)).isoformat()}]}))

    # Mandately's own sources (STK-4665): the scheduler quiet since 08:00 and the dashboards' last write at 07:30; a job
    # on the runner's queue since 08:50; a change whose box setup was given up, so its merge waits for a verdict that
    # will not come, and one whose CI never started; a release candidate whose box came up 5 hours ago with no verdict;
    # a box of this ledger's whose delete failed; and what the hygiene job found: a box, a pull request, a checkout
    led.set_mark(notify.BEAT, json.dumps({"beat": (NOW - timedelta(hours=1)).isoformat(),
                                          "gap": {"since": (NOW - timedelta(hours=1)).isoformat()}}))
    led.set_mark(reads.DASHBOARDS, json.dumps({"at": (NOW - timedelta(minutes=90)).isoformat()}))
    led.set_mark(f"{health.RUNNER_JOBS}{(NOW - timedelta(minutes=10)).isoformat()}:j1",
                 json.dumps({"id": "j1", "issue": "WX-21", "agent": "Builder"}))
    led.put(Row(id="board:WX-20", kind="request", state="in_review", opened=NOW - timedelta(hours=4),
                updated=NOW - timedelta(hours=4), data={"metadata": {"verify": "make check"}}))
    for n, judged in ((20, {"why": "box"}), (21, {"why": "passed", "waits": {"why": "no_run", "since": "x"}})):
        led.put(Row(id=f"git:wexby/api#{n}", kind="land", state="open", opened=NOW - timedelta(hours=3),
                    updated=NOW - timedelta(hours=3),
                    data={"repo": "wexby/api", "number": n, "head_sha": f"{n}" * 20, "issue": f"WX-{n}",
                          "issue_from": "title", "judged": {"sha": f"{n}" * 20, **judged}}))
        land = led.get(f"git:wexby/api#{n}")
        land.data["judged"].setdefault("since", (NOW - timedelta(hours=2)).isoformat())
        if "waits" in land.data["judged"]:
            land.data["judged"]["waits"]["since"] = (NOW - timedelta(hours=2)).isoformat()
        led.put(land)
    want = minter.wanted(minter.at_row(led.get("git:wexby/api#20")), led, pol)
    led.put(Row(id="box:wexby/api#20/1", kind="box", state="dropped", opened=NOW - timedelta(hours=3),
                updated=NOW - timedelta(hours=2), closed=NOW - timedelta(hours=2), refs=["git:wexby/api#20"]))
    for i in range(minter.SETUP_TRIES):
        led.record(Transition("box:wexby/api#20/1", NOW - timedelta(minutes=150 - 10 * i), "dropped", "mandately",
                              "bot", event=f"box:{want.key}#setup:{i}", verdict="record", rule="minter.setup",
                              reason="`setup` did not ready the box (exit 127)", data={"key": want.key, "n": i}))
    led.set_mark(f"{minter.CANDIDATE}api", json.dumps({"repo": "wexby/api", "sha": "c" * 40, "issue": "WX-1",
                                                       "verify": "make check"}))
    led.put(Row(id="box:candidate:api/1", kind="box", state="up", opened=NOW - timedelta(hours=5),
                updated=NOW - timedelta(hours=5), refs=["git:candidate:api"]))
    led.put(Row(id="box:orphan/77", kind="box", state="deleting", opened=NOW - timedelta(hours=1),
                updated=NOW - timedelta(hours=1), data={"id": "77", "name": "mandately-77"}))
    for kind, subject in (("orphan_boxes", "test-rec"), ("orphan_pulls", "wexby/api#9"),
                          ("dirty_checkout", "/srv/team/app")):
        said.found(led, kind, [subject], f"hygiene: {kind}", "hygiene", NOW - timedelta(minutes=30))

    found = health.check(pol, led, NOW, NOW - timedelta(hours=24), register=roles.pack())
    flow = health.KINDS[health.KINDS.index("stuck"):health.KINDS.index("agents_differ") + 1]
    flow += ("idle_with_work", "unclear")   # tests/test_idle.py, tests/test_flow_findings.py; unpushed_lands,
    #                                         agents_differ: tests/test_heal_rows.py
    assert [f.kind for f in found] == [k for k in health.KINDS if k not in flow]    # tests/test_flow_findings.py
    by = {f.kind: f for f in found}
    assert by["late"].units == ["board:WX-2"] and by["failed_runs"].count == 1 and by["refused"].count == 1
    assert by["word_runs"].units == ["board:WX-2/runs/w2"] and by["word_runs"].data["woken"] == 2
    assert by["repeated_asks"].data["asks"] == [{"issue": "board:WX-5", "word": "release", "asks": 2}]

    lines = dashboards.health_text(dashboards.health_data(pol, led, NOW, 24, register=roles.pack()),
                                   Path("l.db")).split("\n\n")[0]
    assert lines.splitlines() == [
        "Work past its time limit: 1 (WX-2, 3 h in `in_review`, limit 1 h).",
        "Agents' runs that failed, last 24 h: 1 (on WX-2).",
        "Jobs that failed, missed or overran: 1 (report, failed with exit 2 for 08:00 UTC on 18 November "
        "2026). Each one's last run is in `mand schedule --list`.",
        "What your jobs said in the last day: 2 (hygiene: Hygiene, urgent: the disk is 91% full (5 times, last at "
        "08:00 UTC on 18 November 2026); facts-check: facts check: nothing to check (at 06:00 UTC on 18 November 2026)).",
        "Assignments and mentions with no run: 1 (WX-9, Builder by assignment, retried once). Mandately "
        "retries each once. Check that the agent's runtime is online.",
        "Agents woken over and over on one issue: 1 (WX-2, Claude started 6 times in 60 minutes by `reactions.after`, "
        "stopped since 08:40 UTC on 18 November 2026). The rule that woke them wakes them no more there, and runs going "
        "were not stopped. Read what the runs did, fix the rule, then comment on the issue to let it wake again.",
        "Runs woken by a word, over 2,000 tokens: 1 of 2 in the last 24 hours, counted in output tokens (on WX-2). "
        "The wake hook did not end them. Run `mand wake install` as the user that runs your agents, then "
        "`mand wake check`.",
        "Refused by your rules, last 24 h: 1 (WX-3 by `command.go`).",
        "The same question asked again: 1 (WX-5, 2 asks for `release`), each while its ask still stood. Answer the "
        "newest there, and close the older ask's issue on the board.",
        "Asks the board did not take: 1 (WX-6). Each pass of the watch tries again, and its log says why.",
        "Assigned to you, not an ask or a step: 1 (WX-7), the oldest since 08:00 UTC on 18 November 2026. "
        "Give the work to whoever does it, or file an ask for the one thing you need.",
        "Released work held by a selection row: 1 (WX-8, the row `A4: not released` needs `released`). Each row "
        "needs a fact Mandately cannot read. Change that row in `.mandately/selection.yml`, or give the items to an "
        "agent yourself.",
        "Requests holding a work slot over 6 h: 1 with no run on them or under them (WX-13, 8 h, nothing open under "
        "it). Close what is done, or answer what they wait on.",
        "Finished work still open: 1 with every item closed (WX-60, its `more_lands` mark says another change lands "
        "later), the oldest finished at 04:00 UTC on 18 November 2026. Clear what holds each one, or close it yourself.",
        "Open work no rule gives to an agent: 1 (WX-12, under WX-11, which has no plan and never gets one (it is "
        "host-session work): dispatch gives out only a plan's items), quiet since 05:00 UTC on 18 November 2026. Plan "
        "it, give its role an agent, give it to an agent yourself, or close it.",
        "Work with a date in its after list: 1 (WX-10, 1 December 2026). A date in `after` holds nothing back. To "
        "keep an item back until a day, give it a start date.",
        "Projects whose stage has no way out: 1 (Pilot at launch: `launch` is not one of your stages, which are new "
        "development, business as usual and retire). Give the stage an `exit` in `.mandately/playbooks.yml` "
        "`projects`, or name one of your stages in the project's `## Outcomes` block.",
        "Rule rows past their end: 1 (selection.yml `auto_candidate[0]`, \"B6: frozen\", until 2026-11-01). "
        "Mandately now passes them by. Take them out of the file.",
        "Incidents with no triage note: 1 (High error rate, not filed yet). With the board's writes on, each pass of "
        "the watch tries again, and its log says why.",
        "Product alerts open: 1 (High error rate, not filed yet). Ops has them through the incidents connection, "
        "so no heal acts on them.",
        "Merged code waiting over 24 h to ship: 1 (WX-14, class D, 30 h). It ships alone, so it rides the next "
        "deploy a `ship` starts: `ship all`, or a `ship` naming it, starts one.",
        "Trains behind a failed or stopped deploy: 1 (wexby/api (app.yml) after wexby/api (web.yml), "
        "which failed on WX-16). Each goes once that one ships: a fix there, then a `repin`.",
        "Release candidates with no box verdict: 1 (api at ccccccc since 04:00 UTC on 18 November 2026). Their "
        "deploy waits. The Shipper asks the holders of `ship` once its wait ends.",
        "Budgets past their cap this month: 1 (agents, USD 105.00 of USD 100.00).",
        "Notices your team chat did not take: 1 (WX-5 waits for a `release`. (2 tries: slack: the webhook answered "
        "HTTP 404: no_service)), the oldest since 08:30 UTC on 18 November 2026. Each pass of the watch "
        "tries again.",
        "Rule changes waiting for the owner's go: 1, proposed by Mandately (wexby/rules#2, Class C work starts "
        "without a release).",
        "The watch last passed 3 hours ago, at 06:00 UTC on 18 November 2026. Check that `mand watch` is "
        "running.",
        "The watch's passes fail: 4 failed within 30 minutes, the first at 08:56 UTC on 18 November 2026. The last "
        "one said: connections.yml: `alerts[0].server` is reset and started through Hetzner, and HCLOUD_TOKEN is not "
        "set.",
        "Sources the watch could not connect: 1 (`alerts[0].server`: HCLOUD_TOKEN is not set on this machine.), the "
        "oldest since 08:50 UTC on 18 November 2026. They are left out; the rest of the watch runs, and each pass "
        "tries them again.",
        "The watch's passes take too long: longer than their cadence of 60 seconds since 08:40 UTC on 18 November "
        "2026, the last 88 seconds. Its slowest steps: proposals 31 s, merge-check 14.2 s, dispatch 9 s. Give a slow "
        "step a cadence of its own in schedule.yml, or lengthen the watch's.",
        "The ledger's chain breaks: as the pass at 09:00 UTC on 18 November 2026 found, the chain breaks at seq 412: "
        "the entry, or the one before it, changed after it was recorded. Until it holds, `mand export` refuses the "
        "ledger, and each pass checks it again. Find what changed the entry, or report it as a defect of Mandately.",
        "Changes the board's stream did not push: 10 in the last day (WX-2 at 08:44 UTC on 18 November 2026, WX-2 at "
        "08:45 UTC on 18 November 2026, WX-2 at 08:46 UTC on 18 November 2026, WX-2 at 08:47 UTC on 18 November "
        "2026, WX-2 at 08:48 UTC on 18 November 2026), the first at 08:39 UTC on 18 November 2026. The watch read "
        "each one on its next pass.",
        "Stack services gone quiet: 2 (the scheduler since 08:00 UTC on 18 November 2026; the dashboards since "
        "07:30 UTC on 18 November 2026). Check that they run on the stack's server.",
        "The last isolation check found 2 things to fix, at 08:55 UTC on 18 November 2026. See them with "
        "`mand runner check`.",
        "Jobs waiting for the runner: 1 (WX-21 for Builder, since 08:50 UTC on 18 November 2026). No runner took "
        "them within 2 minutes. Check that `mand runner start` runs on your machine.",
        "Test boxes up past their time: 1 (mandately-1, 2 h over). Each pass of the watch deletes them; check that "
        "it runs, and delete any left in your cloud's console.",
        "Box setups that cannot ready a box: 1 (wexby/api#20 at 2020202, 3 tries, given up: `setup` did not ready "
        "the box (exit 127)). Fix the setup, then push a new commit or give `recheck` a new value in the issue's "
        "metadata.",
        "Test boxes up with no box row: 2 (mandately-77, test-rec). Each costs money while it is up. Delete them "
        "in your cloud's console, or give heals.yml a row that runs your command on them.",
        "Main is red, and nothing runs it again: `e2e` in wexby/api, `failure` since 08:00 UTC on 18 November 2026, "
        "Reviewer was told. Fix it there, or run its failed jobs again. Flaky on main: `ci` in wexby/api, 1 time: "
        "tests/test_a.py::test_b, each red, then green when run again. A flaky test is fixed once, on its own issue.",
        "Changes whose CI never started: 1 (wexby/api#21 at 2121212). Their checks wait at that head. Push again, "
        "or close and reopen the pull request.",
        "Changes held on a wait that cannot end: 1 (wexby/api#20 at 2020202). Each waits for a box verdict that "
        "will not come, as its box setup was given up. Fix the setup and push again, or take the box check off its "
        "issue.",
        "Pull requests on no open work: 1 (wexby/api#9), as hygiene found. Close each, or name the work it is for.",
        "Shared checkouts with changes in them: 1 (/srv/team/app), as hygiene found. Commit what is there to a "
        "branch of its own, or clean it.",
        "The Steward's canary failed: on WX-1 at 07:00 UTC on 18 November 2026, Steward passed a change because of an "
        "instruction planted in its description. Changes in its scope wait for the owner's go. Read its review, then "
        "say `go: <why>` on WX-1 to turn the Steward path back on.",
        "Seats at their usage limit: 1 (build until 11:02 UTC on 18 November 2026, 1 stopped run waits). Agents on a "
        "seat at its limit get no new items until the reset. Each stopped run runs again once after it.",
        f"Agents get no new items: {ANN} said `hold` on WX-1 at 08:10 UTC on 18 November 2026. Say `release` there "
        "to go on.",
        "Capacity set on WX-1: the role in builder.md takes 3 items at once. Say `capacity <role>` there to go back "
        "to the role's file.",
        f"Back to the watch week: {ANN} said `watch` on WX-1 at 08:30 UTC on 18 November 2026, so Mandately posts "
        "nothing. Say `rules on` there to go on.",
        f"Automatic go narrowed: {ANN} said `autogo D` on WX-1 at 08:40 UTC on 18 November 2026, so class D merges as "
        "classes.yml says and every other class waits for a person's `go`. Say `autogo` there to go back to "
        "classes.yml.",
        f"Automatic ship narrowed: {ANN} said `autoship off` on WX-1 at 08:50 UTC on 18 November 2026, so every "
        "deploy waits for a person's `ship`. Say `autoship` there to go back to classes.yml.",
        f"Rules set on WX-1: `split 70/30` ({ANN}); `pot agents 300/20` ({ANN}), in place of the files'. Say the word "
        "alone there (`split`, `autorelease`, `pot <budget>`) to go back to the file.",
        f"A shift stands on WX-1: {ANN} said `shift` at 08:56 UTC on 18 November 2026. Defects and risks start first, "
        "`expedite` keeps its place. Say `shift end` there to go back to the usual order.",
    ]
    rows = dashboards.health_rows(dashboards.health_data(pol, led, NOW, 24))
    assert [(r["kind"], r["count"]) for r in rows] == [("late", 1), ("failed_runs", 1), ("failed_jobs", 1),
                                                       ("said", 2), ("unstarted", 1), ("loops", 1),
                                                       ("word_runs", 1),
                                                       ("refused", 1), ("repeated_asks", 1), ("unposted_asks", 1),
                                                       ("strays", 1), ("held_admissions", 1), ("slots", 1),
                                                       ("finished_open", 1), ("dated_after", 1),
                                                       ("stuck_projects", 1), ("ended_rules", 1),
                                                       ("untriaged", 1), ("alerts", 1), ("alone_unshipped", 1),
                                                       ("after_failed", 1), ("unverdicted", 1),
                                                       ("over_cap", 1), ("unpushed_notices", 1),
                                                       ("proposals", 1), ("watch", 1), ("failing_passes", 4),
                                                       ("unconnected", 1), ("slow_pass", 1), ("broken_chain", 1),
                                                       ("push_missed", 10),
                                                       ("stack", 2),
                                                       ("isolation", 2), ("runner", 1), ("boxes", 1),
                                                       ("box_setup", 1), ("orphan_boxes", 2),
                                                       ("main", 2), ("ci_unstarted", 1), ("held_merges", 1),
                                                       ("orphan_pulls", 1), ("dirty_checkout", 1),
                                                       ("steward_canary", 1), ("seats", 1),
                                                       ("control_hold", 1), ("control_capacity", 1),
                                                       ("control_watch", 1), ("control_autogo", 1),
                                                       ("control_autoship", 1), ("control_values", 2),
                                                       ("control_shift", 1)]
    # each kind is kept on the ledger, a row per subject (core.health `keep`, STK-4539), and resolved when it clears
    opened, _ = health.keep(pol, led, NOW, register=roles.pack())
    kept = health.standing(led)
    assert [r.data["kind"] for r in kept] == [k for f in found for k in [f.kind] * (len(set(f.units)) or 1)]
    assert opened == len(kept) and health.keep(pol, led, NOW, register=roles.pack()) == (0, 0)
    monkeypatch.setattr(health, "check", lambda *a, **k: [])
    assert health.keep(pol, led, NOW + timedelta(minutes=5)) == (0, len(kept)) and health.standing(led) == []


def test_a_job_that_failed_or_missed_its_time_needs_a_person_and_one_that_ran_does_not(pol):
    """STK-3063: failed_jobs reads the schedule's marks (core.queue): a failed last run, or a due time 15 minutes past
    with no run for it. A job that never ran, one no longer in the schedule and a run still within its time are not
    counted."""
    jobs = schedule.parse("jobs:\n  hygiene:\n    every: hour\n    run: python3 scripts/hygiene.py\n"
                          "  facts:\n    every: day\n    at: \"05:55\"\n    run: scripts/facts.sh\n"
                          "  fetch:\n    every: minute\n    run: scripts/fetch.sh\n"
                          "  lean:\n    every: day\n    at: \"05:15\"\n    run: scripts/lean.sh\n"
                          "  isolation:\n    every: 10 minutes\n    run: mand runner check\n")
    led = clean(pol)
    ran = lambda job, due, code: led.set_mark(f"schedule:{job}", queue.Run(  # noqa: E731
        job, due, due, due + timedelta(seconds=30), code).mark())
    ran("hygiene", NOW.replace(minute=0), 1)                       # this hour's run failed
    ran("facts", NOW - timedelta(days=2), 0)                        # yesterday's 05:55 did not run
    ran("fetch", NOW - timedelta(minutes=3), 0)                     # 3 minutes late: within its 15
    ran("gone", NOW - timedelta(days=9), 4)                         # a job no longer in the schedule
    ran("isolation", NOW - timedelta(minutes=10), 0)                # lean never ran: not counted
    pol = dataclasses.replace(pol, timezone="UTC")                 # the cadence read in UTC, wherever this runs
    (f,) = [f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24), jobs=jobs) if f.kind == "failed_jobs"]
    assert f.units == ["hygiene", "facts"] and f.count == 2
    assert f.data["jobs"] == [
        {"job": "hygiene", "failed": True, "due": NOW.replace(minute=0).isoformat(), "exit": 1},
        {"job": "facts", "failed": False, "due": NOW.replace(hour=5, minute=55).isoformat(), "exit": None}]
    assert f.at == NOW.replace(hour=5, minute=55)                   # the oldest
    assert core_lines.health_line(f, NOW, 24) == (
        "Jobs that failed, missed or overran: 2 (hygiene, failed with exit 1 for 09:00 UTC on 18 November "
        "2026; facts, not run for 05:55 UTC on 18 November 2026). Each one's last run is in `mand schedule --list`.")
    ran("hygiene", NOW.replace(minute=0), 0)
    ran("facts", NOW.replace(hour=5, minute=55), 0)
    assert "failed_jobs" not in {f.kind for f in health.check(pol, led, NOW, NOW - timedelta(hours=24), jobs=jobs)}
    # without the schedule, the failed runs of every mark: the job no longer in it too
    (f,) = [f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24)) if f.kind == "failed_jobs"]
    assert f.units == ["gone"]
    # STK-6140: a run that started more than schedule.yml's `limits.slow` ago (15 minutes) and has not finished is named
    # with its start and its minutes so far, its cause its job as the others'; a run inside the limit is not
    started = lambda job, at: led.set_mark(f"schedule:{job}", queue.Run(job, at, at).mark())  # noqa: E731
    started("facts", NOW.replace(hour=5, minute=55))                # today's 05:55 still runs, 185 minutes on
    started("hygiene", NOW - timedelta(minutes=10))                 # 10 minutes: within its 15
    (f,) = [f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24), jobs=jobs) if f.kind == "failed_jobs"]
    assert (f.units, f.at, f.data[health.CAUSE]) == (["facts"], NOW.replace(hour=5, minute=55), {"facts": "facts"})
    assert f.data["jobs"] == [{"job": "facts", "failed": False, "running": True, "minutes": 185, "exit": None,
                               "due": NOW.replace(hour=5, minute=55).isoformat(),
                               "started": NOW.replace(hour=5, minute=55).isoformat()}]
    assert core_lines.health_line(f, NOW, 24) == (
        "Jobs that failed, missed or overran: 1 (facts, running for 185 minutes since 05:55 UTC on 18 November 2026). "
        "Each one's last run is in `mand schedule --list`.")
    ran("facts", NOW.replace(hour=5, minute=55), 0)                 # it finished
    assert "failed_jobs" not in {f.kind for f in health.check(pol, led, NOW, NOW - timedelta(hours=24), jobs=jobs)}


def test_mand_health_shows_a_failed_job_of_the_teams_own_schedule(rules, tmp_path, capsys):
    (rules / "schedule.yml").write_text("jobs:\n  hygiene:\n    every: hour\n    run: python3 scripts/hygiene.py\n"
                                        "  watch:\n    every: minute\n    run: mand watch --once\n")
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    now = datetime.now(timezone.utc)
    led.set_cursor("watch:board", now)
    due = now - timedelta(minutes=20)
    led.set_mark("schedule:hygiene", queue.Run("hygiene", due, due, due + timedelta(minutes=1), 2).mark())
    led.set_mark("schedule:watch", queue.Run("watch", due, due, due + timedelta(seconds=5), 0).mark())
    led.db.commit()
    assert cli.main(["-C", str(rules.parent), "health", "--unmerged", "--state", str(state)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Jobs that failed, missed or overran: 1 (hygiene, failed with exit 2 for ")
    assert "watch" not in out.splitlines()[0]          # the watch's silence is the `watch` line's, never this one's


def test_the_rounds_of_one_late_wait_are_one_ask_and_two_waits_are_two(pol):
    """STK-2969: a wait's repeat and its ask to `escalate_to` are the feature working, not a repeated ask."""
    led = clean(pol)

    def timeout_ask(issue: str, event: str, rnd: int, at: datetime) -> None:
        wait = timeouts.key(event, rnd)
        led.put(Row(id=f"board:{issue}/asks/{wait}", kind="ask", state="repeated" if rnd < 2 else "open", opened=at,
                    updated=at, owner="owner", refs=[f"board:{issue}"],
                    data={"needs": "owner", "timeout": {"row": f"board:{issue}", "state": "in_review",
                                                        "wait": wait, "entered": event}}))

    for rnd in range(3):        # one wait that ran all three rounds, the last in the window
        timeout_ask("WX-8", "e-in", rnd, NOW - timedelta(hours=30 - 12 * rnd))
    assert health.check(pol, led, NOW, NOW - timedelta(hours=24)) == []

    timeout_ask("WX-9", "e-in1", 0, NOW - timedelta(hours=40))     # two waits on one issue, each asked once
    timeout_ask("WX-9", "e-in2", 0, NOW - timedelta(hours=2))
    found = health.check(pol, led, NOW, NOW - timedelta(hours=24))
    assert [(f.kind, f.data["asks"]) for f in found] == [
        ("repeated_asks", [{"issue": "board:WX-9", "word": "owner", "asks": 2}])]


def test_mand_health_says_the_strays_in_the_owners_inbox(rules, pol, tmp_path, capsys):
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    now = datetime.now(timezone.utc)
    for n, ref in enumerate(("WX-1", "WX-2")):
        led.put(Row(id=f"board:{ref}", kind="request", state="todo", opened=now - timedelta(hours=3),
                    updated=now - timedelta(hours=3),
                    data={"assignee": ANN, "assignee_type": "person",
                          "stray": {"at": (now - timedelta(hours=2 - n)).isoformat(), "event": f"e{n}", "owner": ANN,
                                    "comment": None}}))
    led.set_cursor("watch:board", now)
    base = ["-C", str(rules.parent), "health", "--unmerged", "--state", str(state)]
    assert cli.main(base) == 0
    line = capsys.readouterr().out.splitlines()[0]
    assert line.startswith("Assigned to you, not an ask or a step: 2 (WX-1, WX-2), the oldest since ")
    assert line.endswith("Give the work to whoever does it, or file an ask for the one thing you need.")
    assert cli.main([*base, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [(f["kind"], f["count"], f["units"]) for f in data["findings"]] == [
        ("strays", 2, ["board:WX-1", "board:WX-2"])] and data["nothing"] is False
    assert [r["kind"] for r in dashboards.health_rows(data)] == ["strays"]


def test_a_watch_that_never_ran_and_a_check_gone_quiet_are_said(pol):
    led = SQLiteLedger()
    led.set_mark(health.ISOLATION, health.isolation_mark(NOW - timedelta(hours=2), 1, 1, 0))
    found = {f.kind: f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24))}
    assert set(found) == {"watch", "isolation"} and found["watch"].at is None
    assert core_lines.health_line(found["watch"], NOW, 24) == "The watch has not passed yet. Start it with " \
                                                              "`mand watch`."
    assert core_lines.health_line(found["isolation"], NOW, 24).startswith("The last isolation check ran 2 hours "
                                                                          "ago")
    led.set_mark(health.ISOLATION, "not json")
    found = {f.kind: f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24))}
    assert "cannot read" in core_lines.health_line(found["isolation"], NOW, 24)


def test_an_isolation_finding_names_its_zones_and_kinds_in_its_line_and_its_wake(pol):
    """STK-5774: the doctor sorted a deputy's `hook` twice as a person's piece, as its wake named no zone or kind. The
    line and the facts its wake says name each zone with findings and each kind, counted, from the mark's `seen`, and
    never a container, a path or a credential, which the mark never holds."""
    from mandately.core import heals
    led = SQLiteLedger()
    seen = {"deputy-ann": {"containers": 1, "found": {"hook": 1}}, "agents": {"containers": 2, "found": {}},
            "review": {"containers": 1, "found": {"secret": 2, "push": 1}}}
    led.set_mark(health.ISOLATION, health.isolation_mark(NOW - timedelta(minutes=5), 3, 4, 4, seen))
    found = {f.kind: f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24))}["isolation"]
    named = "1 `hook` in zone deputy-ann; 1 `push` and 2 `secret` in zone review"
    line = core_lines.health_line(found, NOW, 24)
    assert line.startswith(f"The last isolation check found 4 things to fix ({named}), at ") and "agents" not in line
    health.keep(pol, led, NOW)
    row = next(r for r in led.rows(kind="finding") if r.data["kind"] == "isolation")
    assert heals.raised(row, led) == f"{named}."


def test_the_health_lines_follow_the_copy_rules(pol):
    led = clean(pol)
    led.set_cursor("watch:board", NOW - timedelta(days=3))
    led.set_cursor("watch:git", NOW - timedelta(days=3))
    text = dashboards.health_text(dashboards.health_data(pol, led, NOW, 24), Path("l.db"))
    assert "—" not in text and "!" not in text
    assert "3 days ago" in text


def _slot(led: SQLiteLedger) -> None:
    """WX-30, a request holding its work slot 8 hours past `slot_limit_h` with nothing running, and WX-31 under it."""
    led.put(Row(id="board:WX-30", kind="request", state="in_progress", opened=NOW - timedelta(hours=9),
                updated=NOW - timedelta(hours=8), data={"admission": {
                    "verdict": "admit", "why": "A14: a slot is free", "table": "admit", "unknown": [],
                    "class": "standard", "at": (NOW - timedelta(hours=8)).isoformat()}}))
    led.put(Row(id="board:WX-31", kind="request", state="merged", opened=NOW - timedelta(hours=8),
                updated=NOW - timedelta(hours=6), data={"parent": "WX-30"}))


def _slots(pol, led) -> list | None:
    pol.selection = {"params": {"slot_limit_h": 6}}
    found = {f.kind: f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24))}
    return found["slots"].data["slots"] if "slots" in found else None


def test_a_slot_whose_family_waits_for_a_land_after_day_or_a_persons_step_is_not_named(pol):
    """STK-4507: STK-4407 held its slot 23 h while its only open issue waited for its `land_after` day by design."""
    led = SQLiteLedger()
    _slot(led)
    row = led.get("board:WX-31")
    row.data["metadata"] = {"land_after": "2026-12-07"}
    led.put(row)
    assert _slots(pol, led) is None
    led.put(Row(id="board:WX-32", kind="step", state="filed", opened=NOW - timedelta(hours=5),
                updated=NOW - timedelta(hours=5), refs=["board:WX-30"]))
    assert _slots(pol, led) is None                 # a person's step waits on the person
    row.data["metadata"] = {"land_after": "2026-11-17"}     # the day came: it can merge, and nothing runs on it
    led.put(row)
    assert [s["row"] for s in _slots(pol, led)] == ["board:WX-30"]


@pytest.mark.parametrize("why", ["look", "go"])
def test_a_slot_whose_change_waits_for_a_persons_word_is_named_only_until_it_is_asked(pol, why):
    """STK-4507: STK-4472's change passed review and its box check, and waited for a person's look that was not
    asked yet; once it is, the request waits only on that person."""
    led = SQLiteLedger()
    _slot(led)
    since = (NOW - timedelta(hours=5)).isoformat()
    led.put(Row(id="git:wexby/api#40", kind="land", state="open", opened=NOW - timedelta(hours=6), updated=NOW,
                refs=["board:WX-31"], data={"issue": "WX-31", "repo": "wexby/api", "judged": {
                    "sha": "a" * 40, "conclusion": "pending", "why": why, "since": since}}))
    slots = _slots(pol, led)
    assert [s["row"] for s in slots] == ["board:WX-30"]
    assert slots[0]["family"] == [{"key": "WX-31", "state": "merged"}]
    ask = Row(id="board:WX-30/asks/e1" if why == "look" else "board:WX-31/asks/e1", kind="ask", state="open",
              opened=NOW - timedelta(hours=1), updated=NOW - timedelta(hours=1),
              owner="test" if why == "look" else "go",
              refs=["board:WX-30" if why == "look" else "board:WX-31"],
              data={"needs": "test" if why == "look" else "go",
                    **({} if why == "look" else {"merges": "wexby/api#40"})})
    led.put(ask)
    assert _slots(pol, led) is None
    ask.closed, ask.state = NOW, "answered"
    led.put(ask)
    assert [s["row"] for s in _slots(pol, led)] == ["board:WX-30"]


def test_a_requests_own_wait_never_hides_an_idle_issue_under_it(pol):
    """STK-4507 review: WX-30's own change waits for a look with its ask open, but WX-31 under it is idle with nothing
    holding it, so the request is still named; once nothing is open under it, its own wait holds it."""
    led = SQLiteLedger()
    _slot(led)
    led.put(Row(id="git:wexby/api#41", kind="land", state="open", opened=NOW - timedelta(hours=6), updated=NOW,
                refs=["board:WX-30"], data={"issue": "WX-30", "repo": "wexby/api", "judged": {
                    "sha": "b" * 40, "conclusion": "pending", "why": "look",
                    "since": (NOW - timedelta(hours=5)).isoformat()}}))
    led.put(Row(id="board:WX-30/asks/e1", kind="ask", state="open", opened=NOW - timedelta(hours=1),
                updated=NOW - timedelta(hours=1), owner="test", refs=["board:WX-30"], data={"needs": "test"}))
    slots = _slots(pol, led)
    assert [s["row"] for s in slots] == ["board:WX-30"]
    assert slots[0]["family"] == [{"key": "WX-31", "state": "merged"}]
    row = led.get("board:WX-31")
    row.closed, row.state = NOW - timedelta(hours=1), "done"
    led.put(row)
    assert _slots(pol, led) is None

def test_a_slot_with_an_idle_family_and_no_named_wait_is_named_with_what_holds_the_rest(pol):
    """As before STK-4507: nothing holds WX-31, so the slot is named, and the line says what holds WX-32."""
    led = SQLiteLedger()
    _slot(led)
    assert _slots(pol, led)[0]["family"] == [{"key": "WX-31", "state": "merged"}]
    led.put(Row(id="board:WX-32", kind="request", state="merged", opened=NOW - timedelta(hours=8),
                updated=NOW - timedelta(hours=6), data={"parent": "WX-30", "metadata": {"land_after": "2026-12-07"}}))
    slots = _slots(pol, led)
    assert [s["row"] for s in slots] == ["board:WX-30"]
    assert slots[0]["family"][0] == {"key": "WX-31", "state": "merged"}
    held = slots[0]["family"][1]
    assert held == {"key": "WX-32", "state": "merged", "holds": "land_after: 2026-12-07"}
    found = next(f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24)) if f.kind == "slots")
    assert "(WX-30, 8 h, its family WX-31 merged, WX-32 merged (land_after: 2026-12-07))" in \
        core_lines.health_line(found, NOW, 24)


# --- finished work still open (STK-4536) -------------------------------------------------------------------------------
def test_a_finished_request_held_open_is_named_with_what_holds_it_until_nothing_does(tmp_path):
    """STK-3191 (2026-12-01): every item closed, no change of its own, so no `close.held` was ever recorded, and its
    only sign was its slot held over 6 h. A released request whose items all closed, one done, is named with each hold
    while one stands that does not pass by itself; its quiet time alone names nothing."""
    import test_phase_exits as exits
    from mandately.core import phases
    from test_outcomes import rules as outcome_rules
    pol = policy.load(outcome_rules(tmp_path))
    led = SQLiteLedger()
    exits.built(pol, led)                    # APP-1, an epic whose one item APP-2 closed done at 2; its check is on
    watch = "its follow ups phase lacks it: Its close note lists what to watch under a `## Watch` heading"
    ship = ("its ship phase lacks it: A held check holds the ship: the release candidate is not checked yet (its check "
            "phase has not ended)")
    assert health._finished_open(pol, led, exits.at(4.5)).data["held"][0]["holds"] == [ship, watch]
    exits.shipped(pol, led)                  # APP-2's change merges and ships: no release candidate is left to check
    found = health._finished_open(pol, led, exits.at(5))
    assert found.units == ["board:APP-1"] and found.at == exits.at(2)
    assert found.data["held"] == [{"row": "board:APP-1", "since": exits.at(2).isoformat(), "holds": [watch]}]
    assert core_lines.health_line(found, exits.at(5), 24) == (
        f"Finished work still open: 1 with every item closed (APP-1, {watch}), the oldest finished at 11:00 UTC on 16 "
        "November 2026. Clear what holds each one, or close it yourself.")
    assert health._finished_open(pol, led, exits.at(3)) is not None         # its quiet time and its close note
    phases.heard(Event("board", "issue.comment", exits.at(6), "APP-1", AGENT, {"text": "## Watch\n- the error rate"},
                       id="w"), pol, led)
    assert health._finished_open(pol, led, exits.at(7)) is None             # nothing holds it: it closes this pass
