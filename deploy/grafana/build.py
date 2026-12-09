"""Builds the stack's Grafana dashboards (deploy/grafana/dashboards/*.json) from Mandately's own names and tokens:
every title a measure's label as `mand` prints it, every colour a value in design/tokens.json. Never edit the JSON by
hand; change this file and run it from the repository's root:

    PYTHONPATH=src python3 deploy/grafana/build.py

tests/test_dashboards.py fails while the JSON differs from what this writes.

The dashboards draw the rows `mand dashboards` writes into the `measures` and `health` tables, and never count: a
query selects rows by period and key, joins a row to its baseline, or names a series by its label and unit.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mandately.cli import dashboards  # noqa: E402
from mandately.core import metrics  # noqa: E402

OUT = HERE / "dashboards"
DATASOURCE = {"type": "grafana-postgresql-datasource", "uid": "mandately"}
THEME = "dark"          # the stack's Grafana opens in dark (compose.yml GF_USERS_DEFAULT_THEME), so the dark values
TOKENS = {t["name"]: t["value"][THEME] for t in json.loads((ROOT / "design" / "tokens.json").read_text())["color"]["tokens"]}
PINE, MUTED, WARN, CRITICAL = TOKENS["pine"], TOKENS["muted"], TOKENS["signal-warn"], TOKENS["signal-critical"]
NOT_MEASURED = "not measured"
LABELS = dict(metrics.MEASURES)


def sql(text: str) -> str:
    return " ".join(text.split())


def target(query: str, ref: str = "A", fmt: str = "table") -> dict:
    return {"refId": ref, "datasource": DATASOURCE, "editorMode": "code", "format": fmt, "rawQuery": True,
            "rawSql": sql(query)}


def field_defaults(color: str = PINE, unit: str = "none", empty: str = NOT_MEASURED) -> dict:
    return {"color": {"mode": "fixed", "fixedColor": color}, "unit": unit, "noValue": empty,
            "mappings": [{"type": "special", "options": {"match": "null", "result": {"text": NOT_MEASURED}}}],
            "thresholds": {"mode": "absolute", "steps": [{"color": color, "value": None}]}}


def series(key: str, period: str = "week") -> str:
    """One key's values over time, named by its label and unit."""
    return f"""SELECT since AS "time", label || CASE WHEN unit = '' THEN '' ELSE ', ' || unit END AS metric, value
               FROM measures
               WHERE period = '{period}' AND key = '{key}' AND $__timeFilter(since) ORDER BY since"""


def baseline_line(key: str) -> str:
    """The baseline's value of a key, drawn across the time range."""
    return f"""SELECT t AS "time", 'Baseline' AS metric, b.value FROM measures b,
               (VALUES ($__timeFrom()::timestamptz), ($__timeTo()::timestamptz)) AS v(t)
               WHERE b.period = 'baseline' AND b.key = '{key}' ORDER BY t"""


def timeseries(pid: int, title: str, targets: list[dict], grid: tuple[int, int, int, int], unit: str = "none",
               colors: dict[str, str] | None = None, bars: bool = False, description: str = "") -> dict:
    x, y, w, h = grid
    overrides = [{"matcher": {"id": "byName", "options": name},
                  "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": c}}]}
                 for name, c in (colors or {}).items()]
    custom = {"drawStyle": "bars" if bars else "line", "lineWidth": 2, "fillOpacity": 60 if bars else 0,
              "showPoints": "always", "spanNulls": False, "axisSoftMin": 0,
              "stacking": {"mode": "normal" if bars else "none", "group": "A"}}
    return {"id": pid, "type": "timeseries", "title": title, "description": description, "datasource": DATASOURCE,
            "gridPos": {"x": x, "y": y, "w": w, "h": h}, "targets": targets,
            "fieldConfig": {"defaults": {**field_defaults(unit=unit), "custom": custom}, "overrides": overrides},
            "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                        "tooltip": {"mode": "multi", "sort": "none"}}}


def table(pid: int, title: str, query: str, grid: tuple[int, int, int, int], description: str = "",
          empty: str = NOT_MEASURED, measured: tuple[str, ...] = ()) -> dict:
    """A table panel. With `measured`, only those columns say "not measured" when empty; the unit and the reason
    beside a number stay blank (STK-2770: every empty cell of a row said "not measured", the measured ones too)."""
    x, y, w, h = grid
    defaults = field_defaults(empty="" if measured else empty)
    if measured:
        defaults["mappings"] = []
    overrides = [{"matcher": {"id": "byName", "options": name},
                  "properties": [{"id": "noValue", "value": empty},
                                 {"id": "mappings", "value": field_defaults()["mappings"]}]} for name in measured]
    return {"id": pid, "type": "table", "title": title, "description": description, "datasource": DATASOURCE,
            "gridPos": {"x": x, "y": y, "w": w, "h": h}, "targets": [target(query)],
            "fieldConfig": {"defaults": {**defaults, "custom": {"align": "auto", "cellOptions": {"type": "auto"}}},
                            "overrides": overrides},
            "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}}}


def dashboard(uid: str, title: str, description: str, panels: list[dict], time_from: str = "now-90d") -> dict:
    return {"uid": uid, "title": title, "description": description, "editable": False, "graphTooltip": 1,
            "tags": ["mandately"], "timezone": "utc", "schemaVersion": 39, "version": 1, "refresh": "15m",
            "time": {"from": time_from, "to": "now"}, "templating": {"list": []}, "annotations": {"list": []},
            "links": [{"title": "Mandately", "type": "dashboards", "tags": ["mandately"], "asDropdown": True}],
            "panels": panels}


def latest(period: str = "week") -> str:
    return f"(SELECT max(since) FROM measures WHERE period = '{period}')"


def against_baseline(keys: list[str] | None, like: str | None = None, title: str = "This week") -> str:
    """The latest week's rows beside the baseline's: value, unit, count, why one is missing, when it was derived."""
    where = f"w.key IN ({', '.join(repr(k) for k in keys)})" if keys else f"w.key LIKE '{like}'"
    order = "CASE w.key " + " ".join(f"WHEN '{k}' THEN {i}" for i, k in enumerate(keys)) + " END" if keys \
        else "w.key"
    return f"""SELECT w.label AS "Measure", w.value AS "{title}", w.unit AS "Unit", w.n AS "Counted",
               b.value AS "Baseline", b.n AS "Baseline counted", COALESCE(w.note, '') AS "Why not measured",
               w.since AS "From", w.until AS "To", w.derived_at AS "Derived"
               FROM measures w LEFT JOIN measures b ON b.period = 'baseline' AND b.key = w.key
               WHERE w.period = 'week' AND w.since = {latest()} AND {where} ORDER BY {order}"""


def headline() -> dict:
    keys = list(metrics.HEADLINE)
    panels = [table(1, "The headline numbers, this week beside your baseline", against_baseline(keys), (0, 0, 24, 6),
                    "Each number with the count behind it, its window and when it was derived. Oversight hours stay "
                    "not measured until a source of people's time is agreed.", measured=("This week", "Baseline"))]
    for i, key in enumerate(keys):
        unit = dashboards.unit_of(key, "")
        unit = unit if unit == "h" else "none"              # a cost's currency is in its series name
        panels.append(timeseries(2 + i, LABELS[key], [target(series(key), "A", "time_series"),
                                                      target(baseline_line(key), "B", "time_series")],
                                 (8 * i, 6, 8, 9), unit=unit,
                                 colors={"Baseline": MUTED}, description="Per week; the baseline as a flat line."))
    return dashboard("mandately-headline", "Headline numbers",
                     "Release to done, cost and oversight hours per merged change, against your baseline.", panels)


def flow() -> dict:
    panels = [
        timeseries(1, dashboards.label_of("flow.wip_at_end"), [target(series("flow.wip_at_end", "day"), "A",
                                                                        "time_series")], (0, 0, 12, 8),
                   description="Per day: the requests started and not finished when the day closed."),
        timeseries(2, LABELS["issues_done_per_week"], [
            target(series("issues_done_per_week"), "A", "time_series"),
            target(baseline_line("issues_done_per_week"), "B", "time_series")], (12, 0, 12, 8),
                   colors={"Baseline": MUTED}),
        table(3, "Time in each state, median hours, this week beside your baseline",
              against_baseline(None, "flow.time_in_state.%"), (0, 8, 24, 8), measured=("This week", "Baseline")),
    ]
    return dashboard("mandately-flow", "Flow", "Work in progress and the time work spends in each state.", panels)


def delivery() -> dict:
    keys = [k for k, _ in metrics.DELIVERY_KEYS]
    panels = []
    for i, key in enumerate(keys):
        unit = "h" if key.endswith("_h") else "percentunit" if key.endswith("_rate") else "none"
        panels.append(timeseries(1 + i, dashboards.label_of(f"delivery.{key}"), [
            target(series(f"delivery.{key}"), "A", "time_series"),
            target(baseline_line(f"delivery.{key}"), "B", "time_series")], ((i % 2) * 12, (i // 2) * 8, 12, 8),
            unit=unit, colors={"Baseline": MUTED},
            description="Per week, from the deploys on the ledger. Empty until the ledger holds a deploy."))
    return dashboard("mandately-delivery", "Delivery", "DORA's four keys, from the deploys on the ledger.", panels)


def rules() -> dict:
    verdicts = [f"rules.{v}" for v in metrics.VERDICT_KEYS]
    colors = {dashboards.label_of("rules.proceed"): PINE, dashboards.label_of("rules.ask"): WARN,
              dashboards.label_of("rules.refuse"): CRITICAL, dashboards.label_of("rules.record"): MUTED}
    by_verdict = f"""SELECT since AS "time", label AS metric, value FROM measures
                     WHERE period = 'day' AND key IN ({', '.join(repr(k) for k in verdicts)})
                     AND $__timeFilter(since) ORDER BY since"""
    panels = [
        timeseries(1, "What the rules said, per day", [target(by_verdict, "A", "time_series")], (0, 0, 24, 9),
                   colors=colors, bars=True),
        timeseries(2, dashboards.label_of("rules.asks_agreed"),
                   [target(series("rules.asks_agreed", "day"), "A", "time_series")], (0, 9, 12, 8)),
        timeseries(3, dashboards.label_of("rules.disagreed"),
                   [target(series("rules.disagreed", "day"), "A", "time_series")], (12, 9, 12, 8),
                   colors={dashboards.label_of("rules.disagreed"): WARN}),
    ]
    return dashboard("mandately-rules", "What the rules said", "Each verdict your rules gave, per day.", panels,
                     time_from="now-30d")


def per_week(keys: list[str]) -> str:
    """Several keys' values per week, each named by its label."""
    return f"""SELECT since AS "time", label AS metric, value FROM measures
               WHERE period = 'week' AND key IN ({', '.join(repr(k) for k in keys)})
               AND $__timeFilter(since) ORDER BY since"""


def quality() -> dict:
    """The three reports of STK-2979: changes that came back, learning, and the scripts' value."""
    keys = {name: [f"{name}.{k}" for k, _ in ks] for name, ks in (("escapes", metrics.ESCAPE_KEYS),
                                                                  ("learning", metrics.LEARNING_KEYS),
                                                                  ("scripts", metrics.SCRIPT_KEYS))}
    measured = ("This week", "Baseline")
    rate, share = "escapes.escape_rate", "scripts.deterministic_first_share"
    learned = ["learning.rule_versions", "learning.proposals_merged", "learning.skill_changes",
               "learning.agent_changes"]
    panels = [
        table(1, "Changes that came back, this week beside your baseline", against_baseline(keys["escapes"]),
              (0, 0, 24, 7), "Of the changes merged in the week, those a later revert or a reopened issue found "
              "wrong, counted on the whole ledger. Incidents stand beside them: the ledger links no alert to the "
              "change behind it.", measured=measured),
        timeseries(2, dashboards.label_of(rate), [target(series(rate), "A", "time_series"),
                                                  target(baseline_line(rate), "B", "time_series")],
                   (0, 7, 12, 8), unit="percentunit", colors={"Baseline": MUTED},
                   description="Per week of merge; the baseline as a flat line."),
        table(3, "Came back by class, this week beside your baseline", against_baseline(None, "escapes.class.%"),
              (12, 7, 12, 4), "The changes that came back of those merged, per impact class.", measured=measured),
        table(4, "Came back by repository, this week beside your baseline", against_baseline(None, "escapes.craft.%"),
              (12, 11, 12, 4), "The changes that came back of those merged, per repository, else board project.",
              measured=measured),
        table(5, "Learning, this week beside your baseline", against_baseline(keys["learning"]), (0, 15, 12, 8),
              "New versions of your rules, rule changes from repeated asks, and the skills and agents changed, with "
              "those changed after a run that used the version before.", measured=measured),
        timeseries(6, "Learning, per week", [target(per_week(learned), "A", "time_series")], (12, 15, 12, 8),
                   bars=True),
        table(7, "Scripts and agents, this week beside your baseline", against_baseline(keys["scripts"]),
              (0, 23, 12, 8), "Moves by Mandately's scripts against the agents', and the tokens the agents' runs "
              "would have used for the same units: one run per unit, at the median tokens of a run.",
              measured=measured),
        timeseries(8, dashboards.label_of(share), [target(series(share), "A", "time_series"),
                                                   target(baseline_line(share), "B", "time_series")],
                   (12, 23, 12, 8), unit="percentunit", colors={"Baseline": MUTED},
                   description="Per week; the baseline as a flat line."),
        table(9, "Moves by each script, this week beside your baseline", against_baseline(None, "scripts.part.%"),
              (0, 31, 24, 6), "Each part of Mandately by its rules' name: its moves, and the units it moved.",
              measured=measured),
    ]
    return dashboard("mandately-quality", "Escapes, learning and scripts",
                     "Changes that came back after the merge, what your team changed after its runs, and what "
                     "Mandately's scripts did in place of agents.", panels)


def stale_line() -> str:
    """The health dashboard's top line once the writer has stopped: when the lines were read, and that nothing has been
    written since. Formatting only: every line shares the time of its write, so the first line's time is the write's."""
    return f"""SELECT 0 AS position, 'These lines were read at '
               || to_char(derived_at AT TIME ZONE 'UTC', 'HH24:MI "UTC on" FMDD FMMonth YYYY')
               || ', and nothing has been written since. Check that the dashboards service is running.' AS line, NULL::integer AS count, derived_at FROM health
               WHERE position = 1 AND derived_at < now() - interval '{dashboards.STALE_AFTER_H} hour'"""


def health() -> dict:
    lines = f"""SELECT line AS "What needs you", count AS "Count", derived_at AS "Read at" FROM (
                {stale_line()}
                UNION ALL SELECT position, line, count, derived_at FROM health) AS lines ORDER BY position"""
    panel = table(1, "Health", lines, (0, 0, 24, 10),
                  "The lines mand health prints: late work, failed runs, runs a person's word woke, refusals, asks, "
                  "work assigned to the owner that is neither an ask nor a step, incidents, spend, test boxes, the "
                  "watch and the runner's isolation check. Nothing needs you when it says so. A first line says when the lines were read, "
                  f"once mand dashboards has written nothing for {dashboards.STALE_AFTER_H} hour.",
                  empty="No lines yet: mand dashboards writes them on its first pass.")
    panel["fieldConfig"]["overrides"] = [{"matcher": {"id": "byName", "options": "Count"}, "properties": [
        {"id": "mappings", "value": [{"type": "special", "options": {"match": "null", "result": {"text": ""}}}]}]}]
    jobs = table(2, "Scheduled jobs", """SELECT label AS "Job", note AS "Last run", n AS "Not done in a row"
                 FROM measures WHERE period = 'job' ORDER BY (n > 0) DESC, label""", (0, 10, 24, 9),
                 "Each job of your schedule and its last run, as mand schedule --list says it: when, its exit code, "
                 "how many runs in a row were not done, and the last lines it printed. The jobs that are failing come "
                 "first.", empty="No job has run yet.")
    took = timeseries(3, "The watch's pass, seconds", [
        target(series("pass.seconds", "hour"), "A", "time_series"),
        target(series("pass.longest", "hour"), "B", "time_series")], (0, 19, 12, 8), unit="s",
        colors={"Average pass": PINE, "Longest pass": WARN},
        description="How long a pass of the watch took, for each hour: the average and the longest. A pass longer "
                    "than the watch's cadence in schedule.yml starts the next one late; when that lasts, a line "
                    "above says so.")
    steps = timeseries(4, "Steps of the pass, seconds", [
        target("""SELECT since AS "time", label AS metric, value FROM measures
                  WHERE period = 'hour' AND key LIKE 'pass.step.%' AND $__timeFilter(since) ORDER BY since""",
               "A", "time_series")], (12, 19, 12, 8), unit="s", bars=True,
        description="Each step's average time in a pass, for each hour, stacked. A step that takes most of a pass "
                    "can take a cadence of its own in schedule.yml.")
    panels = [panel, jobs, took, steps]
    return dashboard("mandately-health", "Health", "What needs a person now, read from the ledger.", panels,
                     time_from="now-24h")


BUILDERS = {"headline": headline, "flow": flow, "delivery": delivery, "rules": rules, "quality": quality,
            "health": health}


def build() -> dict[str, str]:
    """Each dashboard's file name and its JSON, as written."""
    return {f"{name}.json": json.dumps(make(), indent=2, ensure_ascii=False) + "\n" for name, make in BUILDERS.items()}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, text in build().items():
        (OUT / name).write_text(text)
        print(f"wrote {OUT / name}")
