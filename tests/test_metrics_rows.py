"""The rows behind each number (core.metrics `rows`, STK-5767): counted by the function that counts the number, so a
count is its rows, a median the median of its rows' values, a share or a ratio its rows over merged changes, over the
whole team and over a slice, on the made week (tests/test_reads.py `make_history`)."""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta

import pytest

from mandately.core import metrics
from mandately.core.ledger import SQLiteLedger

# How a number of MEASURES reads its rows (core.metrics MEASURE_ROWS): `n` their count, `median` the median of a
# column's hours, `share` the column's true rows over the rows, `sum` a column's sum, each over merged changes for
# `per`, and over the window's weeks for `week`.
READS = {"merged_changes": ("n", None), "merged_per_week": ("week", None), "agent_made_share": ("share", "agent_made"),
         "issues_done": ("n", None), "issues_done_per_week": ("week", None),
         "release_to_done_median_h": ("median", "release_to_done_h"), "filed_to_done_median_h": ("median", "filed_to_done_h"),
         "open_to_merge_median_h": ("median", "open_to_merge_h"), "review_wait_median_h": ("median", "review_wait_h"),
         "person_touches_per_merged": ("per", None), "owner_touches_per_merged": ("per", None),
         "decisions_per_merged": ("per", None), "cost_per_merged_change": ("sum", "cost"),
         "oversight_hours_per_merged": ("sum", "minutes"), "deploys": ("n", None)}


@pytest.fixture(scope="module")
def week(tmp_path_factory):
    from test_reads import make_history, team_rules
    from stack_page import MADE
    folder = tmp_path_factory.mktemp("rows")
    pol = team_rules(folder / "rules")
    led = SQLiteLedger(folder / "ledger.db")
    start = MADE.replace(hour=0) - timedelta(days=7)
    make_history(pol, led, 40, 7, start)
    yield pol, led, start, MADE
    led.db.close()


def _read(key: str, rows: list[dict], m: dict):
    how, col = READS[key]
    merged = m["merged_changes"]
    if how == "n":
        return len(rows)
    if how == "week":                                  # over the window's weeks, as measure reads them (unrounded)
        weeks = (datetime.fromisoformat(m["until"]) - datetime.fromisoformat(m["since"])).total_seconds() / (7 * 86400)
        return round(len(rows) / weeks, 1)
    if how == "share":
        return round(sum(1 for r in rows if r[col]) / len(rows), 2) if rows else None
    if how == "median":
        return round(statistics.median(r[col] for r in rows), 1) if rows else None
    if how == "per":
        return round(len(rows) / merged, 2) if merged else None
    total = sum(r[col] for r in rows) / (60 if col == "minutes" else 1)
    return round(total / merged, 2) if merged and rows else None


@pytest.mark.parametrize("by", [None, "class"], ids=["whole team", "a slice"])
@pytest.mark.parametrize("key", [k for k, _ in metrics.MEASURES], ids=[k for k, _ in metrics.MEASURES])
def test_each_measure_is_read_from_the_rows_it_counts(week, key, by):
    pol, led, since, until = week
    sl = metrics.Slice("class", "C") if by else None
    m = metrics.measure(pol, led, since, until, sl)
    rows = metrics.rows(pol, led, since, until, key, sl)
    assert list(rows[0]) == list(metrics.COLUMNS[metrics.group_of(key)]) if rows else True
    if key == "deploys" and m[key] is None:
        assert rows == []                                   # the ledger holds no deploy: not measured, no rows
        return
    got = _read(key, rows, m)
    if READS[key][0] == "median" and got is not None:
        assert abs(got - m[key]) <= 0.1, (key, got, m[key])     # the rows keep their hours to 3 places
    else:
        assert got == m[key], (key, got, m[key])
    assert all(since.isoformat() <= r["at"] < until.isoformat() for r in rows)


def test_the_measures_have_rows_on_the_made_week(week):
    pol, led, since, until = week
    counted = {k for k, _ in metrics.MEASURES if metrics.rows(pol, led, since, until, k)}
    assert {"merged_changes", "issues_done", "person_touches_per_merged", "cost_per_merged_change"} <= counted


def test_each_state_wip_and_verdict_is_read_from_the_rows_it_counts(week):
    pol, led, since, until = week
    f, v = metrics.flow(pol, led, since, until), metrics.verdicts(pol, led, since, until)
    assert len(metrics.rows(pol, led, since, until, "wip")) == f["wip_at_end"]
    for state, n in f["time_in_state_n"].items():
        rows = metrics.rows(pol, led, since, until, f"state.{state}")
        assert len(rows) == n and round(statistics.median(r["hours"] for r in rows), 1) == pytest.approx(
            f["time_in_state_median_h"][state], abs=0.1)
    for verdict, n in v["counts"].items():
        assert len(metrics.rows(pol, led, since, until, f"verdict.{verdict}")) == n, verdict
    assert f["time_in_state_n"] and sum(v["counts"].values())


@pytest.mark.parametrize("by", [None, "class"], ids=["whole team", "a slice"])
def test_issue_age_counts_the_requests_open_at_the_end_by_how_long_each_was_open(week, by):
    pol, led, since, until = week
    sl = metrics.Slice("class", "C") if by else None
    a = metrics.age(pol, led, until, sl)
    rows = metrics.rows(pol, led, since, until, "age", sl)
    assert a["open"] == len(rows) == sum(b["n"] for b in a["buckets"])
    assert [b["key"] for b in a["buckets"]] == [k for k, _, _ in metrics.AGE]
    for b in a["buckets"]:
        mine = metrics.rows(pol, led, since, until, f"age.{b['key']}", sl)
        assert len(mine) == b["n"] and all(r["bucket"] == b["key"] for r in mine)
    for r in rows:
        row = led.get(r["row"])
        assert row.opened < until and (row.closed is None or row.closed >= until) and not pol.is_ask(row.data)
        assert r["days_open"] == pytest.approx((until - row.opened).total_seconds() / 86400, abs=0.001)
    if rows:
        assert a["median_days"] == round(statistics.median(r["days_open"] for r in rows), 1)
    if by is None:
        assert a["open"] > 0


def test_a_key_no_number_has_is_refused():
    for key in ("merged", "state", "verdict", "age.none", "issues"):
        with pytest.raises(KeyError):
            metrics.group_of(key)


def test_each_delivery_and_report_section_number_is_read_from_the_rows_it_counts(week):
    """Delivery (`dora`) and the report sections (`escapes`, `learning`, `scripts`, `literacy`): each number of
    REPORT_ROWS read from its rows, as Reports names it."""
    pol, led, since, until = week
    rows = lambda key: metrics.rows(pol, led, since, until, key)        # noqa: E731
    d = metrics.dora(pol, led, since, until)
    assert len(rows("delivery.deploys")) == (d["deploys"] or 0)
    assert len(rows("delivery.change_lead_time_median_h")) == d["change_lead_time_n"]
    assert len(rows("delivery.change_fail_rate")) == d["deploys_with_new_changes"]
    assert sum(r["failed"] for r in rows("delivery.change_fail_rate")) == d["failed_deploys"]
    e = metrics.escapes(pol, led, since, until)
    assert (len(rows("escapes.escaped")), len(rows("escapes.escape_rate"))) == (e["escaped"], e["merged"])
    assert (len(rows("escapes.reverted")), len(rows("escapes.reopened"))) == (e["reverted"], e["reopened"])
    assert len(rows("escapes.incidents")) == e["incidents"]
    lr = metrics.learning(pol, led, since, until)
    for key in ("rule_versions", "proposals_merged", "skill_changes", "skill_changes_after_runs", "agent_changes",
                "agent_changes_after_runs"):
        assert len(rows(f"learning.{key}")) == lr[key], key
    sc = metrics.scripts(pol, led, since, until)
    assert (len(rows("scripts.script_moves")), len(rows("scripts.model_moves"))) == (sc["script_moves"], sc["model_moves"])
    assert len(rows("scripts.deterministic_first_share")) == sc["moves_n"] and sc["moves_n"] > 0
    tokens = [r["tokens"] for r in rows("scripts.run_tokens_median")]
    assert len(tokens) == sc["runs_n"] and (round(statistics.median(tokens)) if tokens else None) == sc["run_tokens_median"]
    avoided = [r["tokens_avoided"] for r in rows("scripts.tokens_avoided")]
    assert (sum(avoided) if avoided else None) == sc["tokens_avoided"]
    lit = metrics.literacy(pol, led, since, until)
    for state in ("current", "due", "no_record"):
        assert sorted({r["who"] for r in rows(f"literacy.{state}")}) == lit[state], state


def test_every_report_key_reports_names_has_its_rows():
    """Every key of Delivery and of the report sections Reports draws (cli/common DELIVERY, core.metrics ESCAPE_KEYS,
    LEARNING_KEYS, SCRIPT_KEYS, and the literacy rows) is a key of REPORT_ROWS."""
    from mandately.cli.common import DELIVERY
    keys = {f"delivery.{k}" for k, _, _ in DELIVERY} | {f"literacy.{k}" for k in ("current", "due", "no_record")}
    for name, ks in (("escapes", metrics.ESCAPE_KEYS), ("learning", metrics.LEARNING_KEYS), ("scripts", metrics.SCRIPT_KEYS)):
        keys |= {f"{name}.{k}" for k, _ in ks}
    assert keys == set(metrics.REPORT_ROWS)


def test_training_records_list_a_row_per_person_they_count(week):
    """Training records count people (core.metrics `literacy`), so their rows are one per person (`trained`): a person
    with two topics is one row, due when any topic lapsed, with the lapsed topic; the rows' count is the number."""
    from mandately.core.ledger import Row
    pol, _, since, until = week
    led = SQLiteLedger()
    for rid, who, topic, valid in (("ann-a", "ann@wexby.test", "privacy", None),
                                   ("ann-b", "ann@wexby.test", "security", "2027-06-01"),
                                   ("bo-a", "bo@wexby.test", "privacy", "2027-06-01"),
                                   ("bo-b", "bo@wexby.test", "security", (until - timedelta(days=1)).date().isoformat())):
        at = until - timedelta(days=30)
        led.put(Row(id=f"literacy:{rid}", kind="literacy", state="recorded", opened=at, updated=at,
                    data={"person": who, "topic": topic, "date": at.date().isoformat(), "valid_until": valid}))
    lit = metrics.literacy(pol, led, since, until)
    assert (lit["current"], lit["due"]) == (["ann@wexby.test"], ["bo@wexby.test"])
    for state in ("current", "due", "no_record"):
        got = metrics.rows(pol, led, since, until, f"literacy.{state}")
        assert len(got) == len(lit[state]), state
        assert [r["who"] for r in got] == lit[state] and {r["state"] for r in got} <= {state.replace("_", " ")}, state
    (ann,) = metrics.rows(pol, led, since, until, "literacy.current")
    (bo,) = metrics.rows(pol, led, since, until, "literacy.due")
    assert (ann["topic"], ann["valid_until"]) == ("privacy, security", "2027-06-01T00:00:00+00:00")
    assert (bo["topic"], bo["valid_until"]) == ("security", (until - timedelta(days=1)).replace(
        hour=0, minute=0).isoformat())


def test_a_value_of_zero_is_one_of_its_rows(week, monkeypatch):
    """A row whose value is 0 counts in its median, so it is among the rows (core.metrics `rows`: 0.0 is not False):
    a recovery of no time, a release done at once."""
    pol, led, since, until = week
    at = since.isoformat()
    failed = [{"row": "git:o/api#1", "at": at, "recovery_h": 0.0}, {"row": "git:o/api#2", "at": at, "recovery_h": 1.5},
              {"row": "git:o/api#3", "at": at, "recovery_h": None}]
    done = [{"row": "board:WX-1", "at": at, "release_to_done_h": 0.0}, {"row": "board:WX-2", "at": at},
            {"row": "board:WX-3", "at": at, "release_to_done_h": 2.0}]
    monkeypatch.setattr(metrics, "dora", lambda *a: a[-1].update(failed=failed))
    monkeypatch.setattr(metrics, "measure", lambda *a: a[-1].update(done=done))
    assert [r["recovery_h"] for r in metrics.rows(pol, led, since, until, "delivery.recovery_median_h")] == [0.0, 1.5]
    assert [r["release_to_done_h"] for r in metrics.rows(pol, led, since, until, "release_to_done_median_h")] == \
        [0.0, 2.0]


def test_a_range_that_starts_on_a_monday_is_measured_apart_from_its_week(week):
    """On one snapshot, the week shown and then a range that starts on its Monday are two periods (cli/reports
    `_measure` keys by each one's end): the range's merged changes are its own rows', and the chart's week the week's."""
    from mandately.cli import reports
    from mandately.core import reads
    pol, led, _, made = week
    snap = reads.read(led)
    monday = made.date() - timedelta(days=made.weekday())
    y, w, _ = monday.isocalendar()
    num = lambda part: {m["key"]: m["value"] for m in part["measures"]}["merged_changes"]          # noqa: E731
    wk = reports.part("numbers", pol, snap, None, made, week=f"{y}-W{w:02d}")
    span = reports.span_of(monday.isoformat(), (monday + timedelta(days=1)).isoformat(), made)
    ranged = reports.part("numbers", pol, snap, None, made, span=span)
    week_n = len(metrics.rows(pol, led, *reports._week(f"{y}-W{w:02d}", False, made)[:2], "merged_changes"))
    range_n = len(metrics.rows(pol, led, span[0], span[1], "merged_changes"))
    assert week_n != range_n                                    # the made history tells the two apart
    assert (num(wk), num(ranged)) == (week_n, range_n)
    chart = reports.part("merged", pol, snap, None, made, span=span)["merged"]["weeks"]
    assert chart[-1]["week"] == f"{y}-W{w:02d}" and chart[-1]["n"] == week_n
    again = reports.part("rows", pol, snap, None, made, span=span, key="merged_changes")["rows"]
    assert again["n"] == range_n == num(reports.part("numbers", pol, snap, None, made, span=span))


def test_a_csv_cell_a_spreadsheet_would_run_is_written_as_text():
    """A title, a reason or a name from the board that starts like a formula is written after a `'` (cli/reports
    `cell`); numbers, yes or no and none as before."""
    import csv
    import io
    from mandately.cli import reports
    rows = [{"row": "board:WX-1", "title": "=HYPERLINK(\"x\")", "cost": -2.5, "agent_made": True, "reason": None},
            {"row": "board:WX-2", "title": "+1 more", "cost": 0, "agent_made": False, "reason": "@ann said no"},
            {"row": "board:WX-3", "title": "-a dash", "cost": 1, "agent_made": False, "reason": "fine"}]
    got = list(csv.reader(io.StringIO(reports.csv_of(("row", "title", "cost", "agent_made", "reason"), rows))))
    assert got[1:] == [["board:WX-1", "'=HYPERLINK(\"x\")", "-2.5", "true", ""],
                       ["board:WX-2", "'+1 more", "0", "false", "'@ann said no"],
                       ["board:WX-3", "'-a dash", "1", "false", "fine"]]


def test_only_a_key_no_number_has_is_refused_and_a_metrics_own_key_error_is_not(week, monkeypatch):
    """A key Reports has no number for, a verdict the rules never give included, is refused in words before anything
    is read (cli/reports `known`); a KeyError inside a number's own function is that function's, never a refusal."""
    from mandately.cli import page, reports
    pol, led, since, until = week
    for key in ("merged", "verdict.foo", "state.", "age.none", ""):
        with pytest.raises(page.Refused, match="is no number of Reports"):
            reports.number_rows(pol, led, since, until, key, None, None, "a week", None)

    def broken(*a):
        raise KeyError("inside")
    monkeypatch.setattr(metrics, "measure", broken)
    with pytest.raises(KeyError, match="inside"):
        reports.number_rows(pol, led, since, until, "merged_changes", None, None, "a week", None)
