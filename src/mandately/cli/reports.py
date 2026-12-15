# SPDX-License-Identifier: BUSL-1.1
"""Reports > Reports on the stack's page (STK-3730; UI26 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppReports): one ISO week beside the week before it and the
baseline, read from the ledger the watch writes and counted by core.metrics alone (callers format, never recount).

`data(...)` reads, over the snapshot (core.reads):

- week: the week shown (`week`, ISO, such as 2026-W46; this week so far unless the picker chose another), and `weeks`,
  the WEEKS the picker offers, newest first;
- measures: every key of core.metrics `MEASURES`, in its order, this week, last week (when the ledger recorded anything
  then, core.metrics `recorded`) and the baseline (`baseline.json` in the watch's state folder, through core.metrics
  `rebase`, as `mand report` and Overview read it), each with the count behind it (`COUNTED_BY`), why it is missing
  when it is (cli/dashboards `why_missing`; `NOTHING_COUNTED` where nothing this week counts toward it), and the name of its definition in core.metrics' docstring (`DEFINES`);
  the three of `HEADLINE` are marked; a number a constant of core.metrics bounds (`OWN_DEFAULTS`: oversight hours, its
  caps in `OVERSIGHT_CAPS`) names it as Mandately's own default with the caps in words (`own_default`, `caps`);
- baseline: whether one is recorded, when (its file's time) and over what window (`based`), and Measure again: a
  person's Run now on the schedule's baseline job (core.report_reads `baseline_job`, the job with `unless: recorded`),
  whose Run now measures again and replaces the recorded baseline (core.schedule `Job.asked_run`, STK-4550), with the
  Run now that waits, the run going and the last one a Run now made, who asked and how it ended (`again_now`, from marks
  alone);
- merged: merged changes in each of the last four weeks up to the one shown, beside the baseline's per week;
- flow: the median hours in each state (core.metrics `flow`), in lifecycle.yml's order, and the work in progress; and
  `rows`, the same beside last week and the baseline's window as `mand report` says them (cli/common `flow_cell`);
- verdicts: what the rules said (core.metrics `verdicts`): each verdict's count, the asks that agreed, and where your
  team and the rules differed (`differed`, by rule, as `mand report` says it: cli/common `times_on`);
- delivery: DORA's keys (core.metrics `dora`, cli/common `DELIVERY`) and what lies behind them (cli/common
  `delivery_notes`), None while the ledger holds no deploy;
- reports: each section of cli/dashboards `REPORTS` (escapes, learning, scripts) and the training records
  (core.metrics `literacy`, each record's state as cli/common `training_state` says it), each key this week, last
  week and the baseline, as `mand report` says them;
- outcomes: the outcome layer's lines (core.outcomes `lines`), each as `mand headline` prints it (`outcome_layer`);
- watch: while the control issue's `watch` stands, what the rules would have said since it began (`verdicts`);
- grafana: the stack's dashboard that draws each part (deploy/grafana), linked where the stack knows Grafana's address;
  dashboards: the six, each with the part of the app that draws the same numbers (`DASHBOARDS`);
- slicing: the five filters (core.metrics `FACTS`), each with the values the week's requests hold as core.metrics
  `sliced` reads them (core.report_reads `options`); with one chosen (`by`, a core.metrics `Slice`), every read above
  counts only the slice's rows (`measure`, `flow`, `verdicts`, `dora`). The baseline and the report sections are not
  sliced by core.metrics: while a filter is on they say so ("whole team, not sliced"), each with its rule, and the
  baseline's numbers are not shown beside the slice's;
- idle: the minutes idle with work waiting, and held by each reason a person set, per day of the week and per agent
  (core.idle, `idle_week`, STK-4545), never sliced;
- work: issue age at the period's end (core.metrics `age`: the open requests by how long each has been open, over the
  slice) and the burn-up across projects there (core.report_reads `burnup`: each project's outcome items over time, as
  Projects draws one, summed week by week; over a project slice that project's, else whole, said "whole team, not
  sliced");
- rows: the rows a number counts (`?key=`, core.report_reads `rows`: each key of MEASURES, `wip`, `state.<state>`,
  `verdict.<verdict>`, `age`, `age.<bucket>`, Delivery's `delivery.<key>`, each report section's `<section>.<key>`,
  core.metrics REPORT_ROWS, and the burn-up), counted by the function that counts the number, never
  another way, over the period and the slice shown: its columns with their words, its rows, and the same rows as CSV
  with the file's name (`csv_of`), which the page saves as it is;
- seen: each screen's time to content in the week shown, as the browsers said it (`seen_week`, STK-5468): how often it
  opened, the share that showed content within 200 ms and the time 95 in 100 opens kept under.

Every number names its definition, core/metrics.py and its key, as its rule (UI31; tests/test_docs.py DEFINITIONS pins
the docstring the names come from).

Its calls (cli/page.py): `/api/reports` is Reports (STK-3730): one ISO week (`?week=2026-W46`, this week so far without
it), or a date range in its place (`?since=2026-12-01&until=2026-12-10`, both days whole, at most MOST_DAYS: `span_of`,
STK-5767), over one slice (`?by=class:C`, a core.metrics `Slice`; the whole team without it) beside the period before
(as long, just before it) and the baseline, every number core.metrics counts with its definition, what the rules said,
delivery and the report sections; `/api/reports-rows?key=` a number's rows over the same period and slice.

Every line of `mand report --json` and `mand headline` on the recorded week has its row here with the same value:
tests/screens/test_reports.py holds them section by section, so a change to what either command prints changes this
read in the same change. Each formatter they share is the command's own (cli/common, cli/dashboards), never a copy.

For a change here: this week unsliced is stored as `reports`, another week or a slice as `reports:<week>|by=<slice>`
once asked for (`kept`), each read again when a page asks for it after the ledger moved (core.reads `Keeper.screen`);
it reads the baseline from the watch's state folder, so its `reports_srv` (tests/screens/test_reports.py) passes
`state=` to `serve_team`, which the shared `scenario` fixture does not. It is read with the baseline file's time and
the page's copy of schedule.yml (`kept_with`: the rules' version holds neither), so a baseline measured again is read
at once, never after `reads.MAX_AGE`, and Measure again's marks
(`again_now`) are read on top of the stored read, so a person's Run now and the run it makes show at once. Its five filters pass `by` to `measure`, `flow`, `verdicts` and `dora`; their options (core.report_reads `options`) read each
request's fact as core.metrics `sliced` does, which offers no list of them, so tests/test_reads.py holds every option to
`sliced`. The baseline (`rebase`) and the report sections are not sliced, so with a filter on they say "whole team, not
sliced".
"""
from __future__ import annotations

import csv
import functools
import io
import re
import threading
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path

from mandately.cli import dashboards, overview, page
from mandately.cli.common import (DELIVERY, _fmt, _span, _unit, _week, _window, delivery_notes, flow_cell,
                                  times_on, training_state)
from mandately.core import control, metrics, overview_reads, passes, reads, report_reads
from mandately.core import projects as core_projects
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core import lines as core_lines
from mandately.core import metrics as core_metrics
from mandately.core import names as core_names

METRICS = "core/metrics.py"
WEEKS = 8                       # the weeks the picker offers, this one first
CHART = 4                       # the weeks merged changes are drawn for, the one shown last
ISO = re.compile(r"^(\d{4})-W(\d{2})$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MOST_DAYS = 366                 # the longest date range the page reads, Mandately's own default
# Each measure's definition, by the name core.metrics' docstring gives it ("- <name>: ...").
DEFINES = {"merged_changes": "merged change", "merged_per_week": "merged change", "agent_made_share": "agent-made",
           "issues_done": "issue done", "issues_done_per_week": "issue done", "release_to_done_median_h":
           "release to done", "filed_to_done_median_h": "filed to done", "open_to_merge_median_h": "open to merge",
           "review_wait_median_h": "review wait", "person_touches_per_merged": "touches",
           "owner_touches_per_merged": "touches", "decisions_per_merged": "touches",
           "cost_per_merged_change": "cost per merged change", "oversight_hours_per_merged": "oversight hours",
           "deploys": "deploys"}
NOUNS = {"merged_changes": ("merged change", "merged changes"), "issues_done": ("issue done", "issues done"),
         "release_to_done_n": ("issue", "issues"), "open_to_merge_n": ("change", "changes"),
         "review_wait_n": ("change", "changes")}
# The sections below the numbers, in the page's order: cli/dashboards REPORTS, then the training records.
SECTIONS = (*dashboards.REPORTS, ("literacy", "Training records"))
# The stack's six Grafana dashboards (deploy/grafana/build.py BUILDERS, in its order, by uid and title), each with the
# part of the app that draws the same numbers: a tab of Reports (`tab`, its `?tab=`) or Overview's What needs you
# (`screen`). Links only: they retire nothing (STK-3669's design call 5).
DASHBOARDS = (("headline", "mandately-headline", "Headline numbers", "reports", "week", "The three numbers"),
              ("flow", "mandately-flow", "Flow", "reports", "numbers", "Time in each state and Flow"),
              ("delivery", "mandately-delivery", "Delivery", "reports", "week", "Delivery"),
              ("rules", "mandately-rules", "What the rules said", "reports", "reports",
               "What the rules said, and where your team and the rules differed"),
              ("quality", "mandately-quality", "Escapes, learning and scripts", "reports", "reports",
               "Changes that came back, Learning, and Scripts and agents"),
              ("health", "mandately-health", "Health", "overview", None, "What needs you, on Overview"))
_BY_NAME = {name: (uid, title) for name, uid, title, *_ in DASHBOARDS}
# The dashboard that draws each part of Reports.
GRAFANA = {"headline": _BY_NAME["headline"], "flow": _BY_NAME["flow"], "verdicts": _BY_NAME["rules"],
           "delivery": _BY_NAME["delivery"], "escapes": _BY_NAME["quality"], "learning": _BY_NAME["quality"],
           "scripts": _BY_NAME["quality"]}
GRAFANA_RULE = {"file": "deploy/grafana/build.py", "key": "BUILDERS"}
# The constant behind a number that no rules key sets, named beside it as Mandately's own default (UI30): oversight hours
# count each act of a person up to its cap in core.metrics OVERSIGHT_CAPS (STK-2980), said as the Issue page says them.
OWN_DEFAULTS = {"oversight_hours_per_merged": "OVERSIGHT_CAPS"}
FACT_LABELS = {"project": "Project", "kind": "Kind", "class": "Class", "playbook": "Playbook", "agent": "Agent"}
NOT_SLICED = "whole team, not sliced"   # what a row core.metrics does not slice says while a filter is on
# The outcome layer's lines (core.outcomes LINES), each read by the function of core/outcomes.py of its key, but asks's.
OUTCOME_READS = {"asks": "ask_lines"}
OUTCOME_TITLE = "By the outcome layer's rules"           # as `mand headline` and `mand report` head them
# Measure again (STK-4550): a person's Run now (STK-4491) on the schedule's baseline job, whose timed runs measure only
# while no baseline is recorded (schedule.yml `unless: recorded`, `mand baseline --if-none`) and whose Run now measures
# again and replaces it (core.schedule `Job.asked_run`). On Mandately's stack, which measures it in its own service
# (core.schedule STACK_VERBS), that service's baseline loop takes it (core.queue `take_stack`, STK-4595), and core.queue
# `ask` refuses it in words while the loop has not said it runs within the last 5 minutes.
MEASURE_AGAIN = "measure-again"


rule = page.rule


def caps() -> dict:
    """Oversight hours' caps, in minutes, as core.metrics `OVERSIGHT_CAPS` holds them: where they come from (Mandately's
    own default, read-only: no rules key sets them), the caps, and the caps in words."""
    c = metrics.OVERSIGHT_CAPS
    return {"from": {"layer": page.OWN_DEFAULT, "file": METRICS, "key": OWN_DEFAULTS["oversight_hours_per_merged"],
                     "set": True},
            "caps": dict(c), "says": f"Each answer counts up to {c['ask']} min, each step {c['step']}, "
                                     f"each review {c['review']}."}


def iso(at: datetime | date) -> str:
    y, w, _ = at.isocalendar()
    return f"{y}-W{w:02d}"


def week_of(spec: str | None, now: datetime) -> str | None:
    """The week a request asks for, as ISO (`2026-W46`), or None for this week; ValueError for one that is not a week
    or comes after this one."""
    if not spec or spec == iso(now):
        return None
    m = ISO.match(spec)
    try:
        monday = date.fromisocalendar(int(m[1]), int(m[2]), 1) if m else None
    except ValueError:
        monday = None
    if monday is None or monday > now.date():
        raise ValueError(f"{spec} is not a week this page can show. Choose one of the weeks offered.")
    return spec


def span_of(since: str | None, until: str | None, now: datetime) -> tuple[datetime, datetime, str, datetime] | None:
    """The date range a request asks for (`?since=2026-12-01&until=2026-12-10`, both days whole, in UTC) as (its start,
    its end so far, how a person reads it, its whole end), or None for none; ValueError for one the page cannot read: a
    day that is not one, one half, an end before its start, a start after today, or more than MOST_DAYS days."""
    if not since and not until:
        return None
    try:
        a, b = (date.fromisoformat(d) if d and DAY.match(d) else None for d in (since, until))
    except ValueError:
        a = b = None
    if a is None or b is None:
        raise ValueError("Choose both days of the range, as 2026-12-01.")
    if b < a or a > now.date() or (b - a).days + 1 > MOST_DAYS:
        raise ValueError(f"Choose a range that starts by today, ends after it starts and holds at most {MOST_DAYS} "
                         "days.")
    start = datetime(a.year, a.month, a.day, tzinfo=timezone.utc)
    end = datetime(b.year, b.month, b.day, tzinfo=timezone.utc) + timedelta(days=1)
    label = f"{a.day} {a:%B %Y} to {b.day} {b:%B %Y}" if a.year != b.year else \
        f"{a.day} {a:%B} to {b.day} {b:%B %Y}" if a != b else f"{a.day} {a:%B %Y}"
    return (start, min(end, now), label + (" (so far)" if end > now else ""), end)


def range_key(span: tuple | None) -> str | None:
    """A range as a request names it (`2026-12-01..2026-12-10`), the inverse of `span_of`'s days."""
    return None if span is None else f"{span[0].date()}..{(span[3] - timedelta(days=1)).date()}"


def parse_by(spec: str | None) -> metrics.Slice | None:
    """The filter a request asks for, `<fact>:<value>` (`<fact>:` for the requests with no value), as a core.metrics
    `Slice`; None for none; ValueError for one that is not a filter."""
    if not spec:
        return None
    fact, sep, value = spec.partition(":")
    try:
        if not sep:
            raise ValueError(spec)
        return metrics.Slice(fact, value or None)
    except ValueError:
        raise ValueError(f"{spec} is not a filter this page offers. Choose one of the filters shown.") from None


def by_key(by: metrics.Slice | None) -> str | None:
    """A slice as a request names it (`class:C`, `project:` for None): the inverse of `parse_by`."""
    return None if by is None else f"{by.fact}:{by.value or ''}"


def based(state: Path | None, raw: dict | None, bw: tuple[datetime, datetime] | None, job: str | None = None) -> dict:
    """The baseline as Reports says it (2.4): whether one is recorded, when (its file's time in the watch's state
    folder: baseline.json records none of its own) and over what window (baseline.py `capture`), and Measure again,
    a Run now on the schedule's baseline job `job` (None: the schedule has none), with its rule and the right it
    needs; what waits, runs and ran is read on top (`again_now`)."""
    path = state / "baseline.json" if state else None
    at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) if raw is not None and path else None
    weeks = ((raw or {}).get("window") or {}).get("weeks")
    said = None
    if raw is not None:
        span = f" ({_span(weeks)})" if isinstance(weeks, (int, float)) else ""
        over = (f"over {dashboards._window_words({'since': bw[0].isoformat(), 'until': bw[1].isoformat()})}{span}"
                if bw else "over a window it does not name")
        said = (f"Your baseline was measured at {core_lines._at(at)}, {over}." if at else
                f"Your baseline was measured {over}.")
    return {"recorded": raw is not None, "weeks": weeks, "from": bw[0].isoformat() if bw else None,
            "to": bw[1].isoformat() if bw else None, "measured": at.isoformat() if at else None, "says": said,
            "rule": rule("baseline.py", "capture"),
            "again": {"key": MEASURE_AGAIN, "job": job, "right": control.RIGHT, "run_now": rule("core/queue.py", "ask"),
                      "rule": rule("schedule.yml", f"jobs.{job or 'baseline'}.unless"),
                      "asked": None, "running": None, "last": None}}


def again_now(out: dict, ledger) -> dict:
    """Reports' head with Measure again's state read from marks alone (core.queue), on top of the stored read, so a
    person's Run now and the run it makes show at once: the Run now that waits for the scheduler's next beat (`asked`:
    who by name, when), the baseline job's run going (`running`: when it started) and the last run a Run now made
    (`last`: who asked by name, when it finished, how it ended, its last line). Never a write: a mark that does not
    read is left."""
    from mandately.core import queue
    b = out.get("baseline") or {}
    job = (b.get("again") or {}).get("job")
    if not out.get("read") or not job:
        return out
    asked = running = last = None
    raw = ledger.marks(f"{queue.ASKED}{job}").get(f"{queue.ASKED}{job}")
    try:
        a = queue.Asked.read(job, raw) if raw is not None else None
        asked = {"name": a.name, "at": a.at.isoformat()} if a else None
    except (ValueError, KeyError, TypeError):
        pass
    raw = ledger.marks(f"{queue.MARK}{job}").get(f"{queue.MARK}{job}")
    try:
        r = queue.Run.read(job, raw) if raw is not None else None
        running = r.started.isoformat() if r is not None and r.state == "unfinished" else None
    except (ValueError, KeyError, TypeError):
        pass
    made = queue.ran_now(ledger).get(job)
    if made is not None and made[0].finished is not None:
        r, name = made
        lines = r.said.splitlines()
        last = {"name": name or r.asked, "at": r.finished.isoformat(), "state": r.state,
                "said": lines[-1] if lines else ""}
    return {**out, "baseline": {**b, "again": {**b["again"], "asked": asked, "running": running, "last": last}}}


# Reports' sections, each its own read (STK-5473): the page's head (the week, the picker and the filters, the baseline
# and Measure again, the watch week), then each card or table on its own, so the head and the quick parts draw at once.
# The slowest, the numbers (core.metrics `measure` twice and the baseline's `rebase`) and the outcome layer's lines
# (core.outcomes `lines`), are built behind the page (cli/page.py `Kept.behind`), the numbers first, so the sections
# after them on a snapshot read the week's measures they kept (`_measure`).
PARTS = {"head": "/api/reports", "numbers": "/api/reports-numbers", "merged": "/api/reports-merged",
         "flow": "/api/reports-flow", "verdicts": "/api/reports-verdicts", "delivery": "/api/reports-delivery",
         "sections": "/api/reports-sections", "outcomes": "/api/reports-outcomes", "work": "/api/reports-work",
         "rows": "/api/reports-rows"}
BEHIND = ("numbers", "outcomes", "work")


def _measure(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, by: metrics.Slice | None,
             end: datetime | None = None) -> dict:
    """core.metrics `measure`, once per snapshot for every section that reads the same period (core.reads `memo`): by
    its start and its own end `end` (None: `until`), as this period so far ends at each read's own time, over the same
    rows. A week and a range that start on the same day are two periods."""
    return reads.memo(ledger, ("reports.measure", since, end or until, by_key(by)),
                      lambda: metrics.measure(policy, ledger, since, until, by))


def part(name: str, policy: PolicySet, ledger: Ledger, state: Path | None, now: datetime, week: str | None = None,
         control_issue: str | None = None, by: metrics.Slice | None = None, job: str | None = None,
         span: tuple | None = None, key: str | None = None, register: list | None = None) -> dict:
    """One section of Reports (`PARTS`, above) for the ISO week `week` (None: this week so far), or the date range
    `span` (`span_of`) in its place, from the snapshot `ledger`; `state` the watch's state folder, where the baseline is,
    `control_issue` where `watch` is said, `by` the slice every core.metrics read counts (None: the whole team, as
    before the filters), `job` the schedule's baseline job (core.report_reads `baseline_job`), which Measure again asks
    to run now, `key` the number whose rows `rows` gives, and `register` the roles, which the projects' burn-up reads."""
    since, until, label = span[:3] if span else _week(week, False, now)
    raw = report_reads.baseline(state)
    length = span[3] - since if span else timedelta(days=7)
    ps, pu, bw = since - length, since, _window(raw)        # the period before: as long, just before it
    seen_last = metrics.recorded(ledger, ps, pu)
    previous = (ps, pu) if seen_last else None      # the period before, where the ledger recorded anything then
    if name == "rows":                              # no number named: the call refuses it (`api_reports`)
        return {"rows": number_rows(policy, ledger, since, until, key, by, register, label, span) if key else None}
    if name == "work":
        return {"work": work(policy, ledger, until, by, register)}
    if name == "head":
        return {"read": True, "currency": policy.currency, "weeks": weeks(now), "baseline": based(state, raw, bw, job),
                "week": {"iso": None if span else iso(since), "label": label, "since": since.isoformat(),
                         "until": until.isoformat(), "so_far": until < since + length,
                         "recorded": metrics.recorded(ledger, since, until), "last_recorded": seen_last,
                         "range": {"since": since.date().isoformat(), "until": (span[3] - timedelta(days=1)).date()
                                   .isoformat(), "days": length.days} if span else None,
                         "most_days": MOST_DAYS, "today": now.date().isoformat()},
                "watch": watching(policy, ledger, control.levers(control_issue, ledger) if control_issue else None,
                                  now, by),
                "grafana": {k: {"uid": uid, "title": title} for k, (uid, title) in GRAFANA.items()},
                "dashboards": {"rows": [{"name": n, "uid": uid, "title": title, "screen": screen, "tab": tab,
                                         "part": part_} for n, uid, title, screen, tab, part_ in DASHBOARDS],
                               "rule": GRAFANA_RULE},
                "slicing": slicing(policy, ledger, since, until, by, raw is not None),
                "rules": {"baseline": rule(METRICS, "rebase"), "recorded": rule(METRICS, "recorded"),
                          "week": rule("cli/common.py", "_week"), "range": rule("cli/reports.py", "span_of"),
                          "most_days": rule("cli/reports.py", "MOST_DAYS")}}
    if name in ("flow", "verdicts", "sections", "outcomes"):
        return {name: {"flow": lambda: flow(policy, ledger, since, until, by, previous, bw if by is None else None),
                       "verdicts": lambda: verdicts(policy, ledger, since, until, by),
                       "sections": lambda: sections(policy, ledger, since, until, previous, bw, by),
                       "outcomes": lambda: outcome_layer(policy, ledger, since, until, now, by)}[name]()}
    deploys = overview_reads.ships_measured(ledger)          # the ledger holds a deploy, in the slice or not
    # the baseline is the whole team's: never beside a slice
    base, base_delivery = (None, None) if by is not None else reads.memo(
        ledger, ("reports.rebase", repr(raw), deploys), lambda: metrics.rebase(policy, ledger, raw, bw, deploys))
    if name == "delivery":
        return {"delivery": delivery(policy, ledger, since, until, ps, pu, seen_last, base_delivery, by) if deploys
                else None}
    this = _measure(policy, ledger, since, until, by, since + length)
    last = _measure(policy, ledger, ps, pu, by) if seen_last else None
    return {"merged": merged(policy, ledger, since, this, last, base, by, span)} if name == "merged" else \
        {"measures": measures(this, last, base, policy.currency), "window": {"since": since.isoformat(),
                                                                              "until": until.isoformat()}}


def idle_week(ledger: Ledger, since: datetime, until: datetime) -> dict:
    """The minutes idle with work waiting, and held by each reason a person set or a limit, per day of the week shown
    and per agent (core.idle, as Overview reads today's: core.overview_reads `idle_day`), the days with a measure only. Whole
    team: a slice does not cut it."""
    from mandately.core import idle
    days = [d for d in idle.days(ledger)
            if since.date().isoformat() <= d and datetime.fromisoformat(f"{d}T00:00:00+00:00") < until]
    return {"days": [{"day": d, "agents": overview_reads.idle_day(ledger, d)} for d in days],
            "rule": rule("core/idle.py", "record")}


# The words of each column of a number's rows (core.metrics COLUMNS, core.report_reads BURNUP_COLUMNS), in the table
# beside the number; its CSV names each column by its key.
COLUMN_WORDS = {"row": "Row", "issue": "Issue", "title": "Title", "at": "When", "agent_made": "Made by an agent",
                "open_to_merge_h": "Opened to merged, hours", "filed_to_done_h": "Filed to done, hours",
                "release_to_done_h": "Release to done, hours", "reviewer": "Reviewer",
                "review_wait_h": "Wait for a first review, hours", "who": "Who", "rule": "Rule", "owner": "The owner",
                "decision": "A decision", "paid_for": "What it pays for", "cost": "Cost", "kind": "Act",
                "minutes": "Minutes", "repo": "Repository", "environment": "Environment", "sha": "Commit",
                "entered": "Entered", "hours": "Hours", "state": "State", "reason": "Why", "days_open": "Days open",
                "bucket": "Age", "project": "Project", "week": "Week", "since": "From", "done": "Done",
                "scope": "On the list", "deploy": "Deploy", "failed": "Failed", "recovery_h": "Time to recover, hours",
                "klass": "Class", "gate": "The rules said", "came_back": "Came back", "reverted": "Reverted",
                "reopened": "Issue reopened", "severity": "Severity", "version": "Version", "name": "Name",
                "after_a_run": "After a run", "by": "Made by", "agent": "Agent", "tokens": "Tokens", "part": "Part",
                "units": "Units moved", "equivalent": "In place of", "run_tokens_median": "Tokens per run, median",
                "tokens_avoided": "Tokens avoided", "topic": "Topics", "valid_until": "Valid until"}
WORK_TITLE = {"age": "Issue age", report_reads.BURNUP: "Outcome items over time, across projects"}


def known(key: str | None) -> bool:
    """Whether `key` names a number of Reports whose rows open: the burn-up across projects, or one core.metrics
    `group_of` knows and `label_of` names (a `verdict.` key a verdict the rules give)."""
    if key == report_reads.BURNUP:
        return True
    try:
        metrics.group_of(key or "")
    except KeyError:
        return False
    head, _, rest = (key or "").partition(".")
    return head != "verdict" and (head != "state" or bool(rest)) or f"rules.{rest}" in dashboards.RULE_LABELS


def label_of(key: str) -> str:
    """How a person reads the number `key` whose rows they opened: its MEASURES label, a state's or a verdict's words,
    an age bucket's, or the burn-up's."""
    measures_ = dict(metrics.MEASURES)
    if key in measures_:
        return measures_[key]
    head, _, rest = key.partition(".")
    if key == "wip":
        return "Work in progress at the end"
    if head == "state":
        return f"Time in {rest.replace('_', ' ')}, hours"
    if head == "verdict":
        return f"What the rules said: {dashboards.RULE_LABELS[f'rules.{rest}']}"
    if key in metrics.REPORT_ROWS:
        return dashboards.label_of(key) if head != "literacy" else \
            {"current": "Training records: current", "due": "Training records: due",
             "no_record": "Training records: no record"}[rest]
    if head == "age":
        return f"Issue age: {next(label for k, _, label in metrics.AGE if k == rest).lower()}" if rest else \
            WORK_TITLE["age"]
    return WORK_TITLE[key]


# A text cell a spreadsheet would run as a formula starts with one of these: it is written after a `'`, which the
# spreadsheet shows as text (OWASP's CSV injection advice). Titles, reasons and names come from the board and agents.
FORMULA = ("=", "+", "-", "@", "\t", "\r")


def cell(v) -> str | int | float:
    """A value as its CSV cell: nothing for none, a yes or no as true or false, a number as it is, and text that a
    spreadsheet would read as a formula (FORMULA) after a `'`."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, (int, float)):
        return v
    return f"'{v}" if str(v).startswith(FORMULA) else str(v)


def csv_of(columns: tuple[str, ...], rows: list[dict]) -> str:
    """A number's rows as CSV: a header of the columns' keys, then a line per row, each value as its `cell`."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([cell(r.get(c)) for c in columns])
    return out.getvalue()


def number_rows(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, key: str | None,
                by: metrics.Slice | None, register: list | None, label: str, span: tuple | None) -> dict:
    """The rows the number `key` counts in the period shown over the slice `by` (core.report_reads `rows`): its label,
    its columns with their words, its rows, how many, the same rows as CSV with the file's name, and its rule; a key no
    number has is refused in words."""
    if not known(key):
        raise page.Refused(f"{key or 'That'} is no number of Reports. Open a number on the page.")
    columns, found = report_reads.rows(policy, ledger, since, until, key, by, register)
    period = range_key(span) or iso(since)
    head = key.split(".", 1)[0]
    rule_ = core_projects.BURNUP_RULE if key == report_reads.BURNUP else \
        rule(METRICS, {"wip": "flow", "state": "flow", "verdict": "verdicts", "delivery": "dora"}.get(head, head))
    return {"key": key, "label": label_of(key), "period": label, "since": since.isoformat(), "until": until.isoformat(),
            "n": len(found),
            "columns": [{"key": c, "label": COLUMN_WORDS[c]} for c in columns], "rows": found,
            "csv": csv_of(columns, found), "file": f"{key}-{period}{'-' + by_key(by).replace(':', '-') if by else ''}.csv",
            "rule": rule_}


def work(policy: PolicySet, ledger: Ledger, until: datetime, by: metrics.Slice | None, register: list | None) -> dict:
    """Issue age at the end of the period (core.metrics `age`, over the slice) and the burn-up across projects there
    (core.report_reads `burnup`: over a project slice its project, else whole, said `not_sliced`), each with its rule."""
    a = metrics.age(policy, ledger, until, by)
    b = report_reads.burnup(policy, ledger, until, by, register)
    return {"age": {**a, "title": WORK_TITLE["age"], "rule": rule(METRICS, "age")},
            "burnup": {"weeks": b["weeks"], "projects": [e["name"] for e in b["projects"]], "rule": b["rule"],
                       "title": WORK_TITLE[report_reads.BURNUP], "key": report_reads.BURNUP,
                       "not_sliced": None if b["sliced"] else {"says": NOT_SLICED, "rule": b["rule"]}}}


def slicing(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, by: metrics.Slice | None,
            based: bool) -> dict:
    """The five filters (core.metrics FACTS), each with the values the requests the week touched hold (core.report_reads
    `options`), the one chosen (`by`, as `by_key` names it), and while one is on what it does not cover: the baseline
    (when one is recorded) and the report sections, each the whole team's, with its rule."""
    found = report_reads.options(policy, ledger, since, until)
    names = core_names.names(policy, ledger)
    label = lambda fact, v: names.get(policy.person(v)) or v if fact == "agent" else v        # noqa: E731
    chosen = None if by is None else {"fact": by.fact, "value": by.value, "key": by_key(by),
                                      "label": FACT_LABELS[by.fact], "says": "None" if by.value is None else
                                      label(by.fact, by.value)}
    return {"facts": [{"fact": f, "label": FACT_LABELS[f],
                       "options": [{"value": v, "key": by_key(metrics.Slice(f, v)), "label": label(f, v)}
                                   for v in found[f]],
                       "none": by_key(metrics.Slice(f, None))} for f in metrics.FACTS],
            "by": chosen, "rule": rule(METRICS, "sliced"),
            "baseline": {"says": NOT_SLICED, "rule": rule(METRICS, "rebase")} if by is not None and based else None}


def weeks(now: datetime) -> list[dict]:
    """The weeks the picker offers, this one first: each ISO week and how a person reads it."""
    out = []
    for k in range(WEEKS):
        monday = now.date() - timedelta(days=now.weekday() + 7 * k)
        y, w, _ = monday.isocalendar()
        out.append({"iso": f"{y}-W{w:02d}", "label": "This week" if k == 0 else "Last week" if k == 1 else
                    f"Week {w}, from {monday.day} {monday:%B}"})
    return out


def _n(n: int, nouns: tuple[str, str]) -> str:
    return f"{n:,} {nouns[n != 1]}"


# Why a number of the week is missing when nothing in it counts toward it: the week may hold rows that count toward none
# of them (the first run's `watch` word and its intake, which "What the rules said" counts as decisions), so Reports
# never says nothing happened (baseline.NOTHING_IN_WINDOW, the CLI's) beside them (STK-3977).
NOTHING_COUNTED = "Nothing in this period counts toward it yet"


def _why(key: str, this: dict) -> str:
    from mandately import baseline
    why = core_metrics.why_missing(key, this)
    return NOTHING_COUNTED if why == baseline.NOTHING_IN_WINDOW else why.rstrip(".")


def measures(this: dict, last: dict | None, base: dict | None, cur: str) -> list[dict]:
    """Every MEASURES key: this week's value and text, the count behind it, last week's and the baseline's, why it is
    missing, its definition with its rule, and the constant behind it where one is (`own_default`, `caps`)."""
    out = []
    for key, label in metrics.MEASURES:
        v, counted = this.get(key), metrics.COUNTED_BY.get(key)
        n = this.get(counted) if counted else None
        sub = None
        if v is not None and counted in NOUNS:
            sub = f"{'median of ' if key.endswith('_h') else 'over '}{_n(n or 0, NOUNS[counted])}"
        if key == "cost_per_merged_change" and this.get("unpriced_runs"):
            sub = f"{sub + ', ' if sub else ''}a lower bound: {this['unpriced_runs']:,} " \
                  f"{'run has' if this['unpriced_runs'] == 1 else 'runs have'} no price"
        out.append({"key": key, "label": label, "value": v, "text": _fmt(key, v, cur) if v is not None else
                    "not measured", "n": n, "sub": sub,
                    "why": _why(key, this) if v is None else None,
                    "last": _fmt(key, last.get(key), cur) if last is not None else None,
                    "baseline": _fmt(key, base.get(key), cur) if base is not None else None,
                    "headline": key in metrics.HEADLINE, "definition": DEFINES[key], "rule": rule(METRICS, key),
                    "own_default": caps() if key in OWN_DEFAULTS else None})
    return out


def merged(policy: PolicySet, ledger: Ledger, since: datetime, this: dict, last: dict | None,
           base: dict | None, by: metrics.Slice | None = None, span: tuple | None = None) -> dict:
    """Merged changes in each of the CHART weeks up to the one shown (core.metrics `measure`), the earliest first, and
    the baseline's merged changes per week beside them. For a date range (`span`), the CHART weeks up to the one its
    last day is in."""
    if span:
        last_day = (span[3] - timedelta(days=1)).date()
        monday = last_day - timedelta(days=last_day.weekday())
        since, got = datetime(monday.year, monday.month, monday.day, tzinfo=timezone.utc), {}
    else:
        got = {0: this.get("merged_changes"), 1: (last or {}).get("merged_changes")}
    out = []
    for k in range(CHART - 1, -1, -1):
        s = since - timedelta(days=7 * k)
        if k not in got:
            got[k] = _measure(policy, ledger, s, s + timedelta(days=7), by)["merged_changes"] \
                if metrics.recorded(ledger, s, s + timedelta(days=7)) else None
        out.append({"week": iso(s), "label": f"W{s.isocalendar()[1]:02d}", "n": got[k]})
    return {"weeks": out, "baseline": (base or {}).get("merged_per_week"), "rule": rule(METRICS, "merged_changes")}


def flow(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, by: metrics.Slice | None = None,
         previous: tuple[datetime, datetime] | None = None, bw: tuple[datetime, datetime] | None = None) -> dict:
    """Time in each state (core.metrics `flow`): the median hours of the spells that ended in the week, in
    lifecycle.yml's order, a state the rules no longer name after them; and the work in progress at the week's end.
    `rows`: the same beside the week before (`previous`, None: nothing recorded then) and the baseline's window (`bw`,
    None: none, or a slice), each cell as `mand report` says it (cli/common `flow_cell`), every state any of the
    three measured."""
    f = metrics.flow(policy, ledger, since, until, by=by)
    p = metrics.flow(policy, ledger, *previous, by=by) if previous else None
    b = metrics.flow(policy, ledger, *bw) if bw else None
    med, n = f["time_in_state_median_h"], f["time_in_state_n"]
    order, every = report_reads.state_order(policy, med, (p or {}).get("time_in_state_median_h"),
                                            (b or {}).get("time_in_state_median_h"))
    rows = [{"key": "wip", "label": "Work in progress at the end", "text": str(f["wip_at_end"]),
             "last": (str(p["wip_at_end"]) if p else "not measured") if previous else None,
             "baseline": str(b["wip_at_end"]) if b else None}]
    rows += [{"key": f"state.{s}", "label": f"{s.replace('_', ' ')}, median hours (times measured)",
              "text": flow_cell(f, s), "last": flow_cell(p, s) if previous else None,
              "baseline": flow_cell(b, s) if b else None} for s in every]
    return {"states": [{"state": s, "median_h": med[s], "n": n[s]} for s in order], "wip": f["wip_at_end"],
            "rows": rows, "rule": rule(METRICS, "flow"), "states_rule": rule("lifecycle.yml", "request.states")}


def verdicts(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime,
             by: metrics.Slice | None = None) -> dict:
    """What the rules said in the week (core.metrics `verdicts`), each verdict under the words cli/dashboards gives it,
    and how many asks agreed with what happened."""
    v = metrics.verdicts(policy, ledger, since, until, by)
    return {"rows": [{"verdict": k, "label": dashboards.RULE_LABELS[f"rules.{k}"], "n": v["counts"].get(k, 0)}
                     for k in metrics.VERDICT_KEYS],
            "asks": v["counts"].get("ask", 0), "agreed": v["asks_agreed"], "disagreed": v["disagreed"],
            "differed": [{"rule": r, "times": times_on(e).strip(), "units": [_unit(u) for u in e["units"][:5]],
                          "more": len(e["units"]) > 5} for r, e in v["by_rule"].items()],
            "rule": rule(METRICS, "verdicts")}


def delivery(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, ps: datetime, pu: datetime,
             seen_last: bool, base: dict | None, by: metrics.Slice | None = None) -> dict:
    """DORA's keys (core.metrics `dora`) this week, last week and the baseline's, as `mand report` says them."""
    d = metrics.dora(policy, ledger, since, until, by)
    p = metrics.dora(policy, ledger, ps, pu, by) if seen_last else None

    def said(got, get) -> str | None:
        if got is None:
            return None
        v = get(got)
        return "not measured" if v is None else str(v)
    starts = [x["deploys_from"] for x in (d, p, base) if x and x.get("deploys_from")]
    return {"rows": [{"key": key, "label": label, "text": said(d, get), "last": said(p, get), "baseline": said(base, get)}
                     for key, label, get in DELIVERY],
            "from": d.get("deploys_from"), "notes": delivery_notes(d, starts), "rule": rule(METRICS, "dora")}


def sections(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, previous: tuple | None,
             bw: tuple | None, by: metrics.Slice | None = None) -> list[dict]:
    """Each section of SECTIONS: its keys this week, last week and the baseline's, as cli/dashboards says them for
    `mand report` (`report_cell`, `label_of`), and the notes behind this week's; the training records by person.
    core.metrics slices none of them, so with `by` each says it is the whole team's (`not_sliced`), with its rule."""
    got = dashboards.reports_data(policy, ledger, since, until, previous, bw)
    keys = {"escapes": metrics.ESCAPE_KEYS, "learning": metrics.LEARNING_KEYS, "scripts": metrics.SCRIPT_KEYS}
    notes = {"escapes": dashboards._escape_notes, "learning": dashboards._learning_notes,
             "scripts": dashboards._script_notes}
    out = []
    for name, title in dashboards.REPORTS:
        r = got[name]
        out.append({"name": name, "title": title, "rule": rule(METRICS, name), "not_sliced": _not_sliced(by, name),
                    "rows": [{"key": f"{name}.{k}", "label": dashboards.label_of(f"{name}.{k}"),
                              "text": dashboards.report_cell(f"{name}.{k}", r["this"]),
                              "last": dashboards.report_cell(f"{name}.{k}", r["previous"]) if previous else None,
                              "baseline": dashboards.report_cell(f"{name}.{k}", r["baseline"]) if bw else None}
                             for k, _ in keys[name]],
                    "notes": [n.strip() for n in notes[name](r["this"])]})
    lit = metrics.literacy(policy, ledger, since, until)
    names = core_names.names(policy, ledger)
    who = lambda ps: [names.get(p) or p for p in ps]                        # noqa: E731
    out.append({"name": "literacy", "title": "Training records", "rule": rule(METRICS, "literacy"),
                "not_sliced": _not_sliced(by, "literacy"),
                "rows": [{"key": f"literacy.{k}", "label": label, "text": f"{len(lit[k]):,}", "who": who(lit[k]),
                          "ids": lit[k], "last": None, "baseline": None}
                         for k, label in (("current", "Current"), ("due", "Due"), ("no_record", "No record"))],
                "records": [{"who": names.get(e["person"]) or e["person"], "id": e["person"],
                             "topic": e["topic"] or "no topic", "state": training_state(e)} for e in lit["records"]],
                "notes": [f"{lit['incomplete']:,} records name no person or carry a date that does not read as one."]
                if lit["incomplete"] else []})
    return out


def outcome_layer(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, now: datetime,
                  by: metrics.Slice | None = None) -> dict:
    """The outcome layer's lines (core.outcomes `lines`, 2.81) for the week, each as `mand headline` and `mand report`
    print it, through their one formatter (cli/dashboards `_outcome_line`): the shifts for every project, then each
    project's lines, each with its rule, core/outcomes.py and the read behind it. A line is its first sentence
    (`said`), what lies behind it (`behind`, `deep` for a line under one of those) and its window and source
    (`window`). core.outcomes slices none of them, so with `by` they say they are the whole team's."""
    from mandately.core import outcomes
    got = outcomes.lines(policy, ledger, since, until, now)
    week = until - since == timedelta(days=7)                 # as cli/dashboards `outcome_lines` reads it

    def line(raw: dict) -> dict:
        said, *rest = dashboards._outcome_line(raw, week)
        depth = [(len(x) - len(x.lstrip(" "))) // 2 for x in rest]
        return {"key": raw["key"], "label": raw["label"], "said": said, "measured": raw["value"] is not None,
                "behind": [{"text": x.strip(), "deep": d > 1} for x, d in zip(rest[:-1], depth[:-1])],
                "window": rest[-1].strip(), "rule": rule("core/outcomes.py", OUTCOME_READS.get(raw["key"], raw["key"]))}
    scopes = [{"name": "Every project", "project": None, "outcome_list": False, "lines": [line(got["shifts"])]}]
    scopes += [{"name": sc["project"] or "Issues with no project", "project": sc["project"],
                "outcome_list": sc["outcome_list"], "lines": [line(x) for x in sc["lines"]]} for sc in got["scopes"]]
    return {"title": OUTCOME_TITLE, "as_of": got["as_of"], "scopes": scopes, "rule": rule("core/outcomes.py", "lines"),
            "not_sliced": {"says": NOT_SLICED, "rule": rule("core/outcomes.py", "lines")} if by is not None else None}


def _not_sliced(by: metrics.Slice | None, key: str) -> dict | None:
    """What a row core.metrics does not slice says while a filter is on, with the read it comes from as its rule."""
    return {"says": NOT_SLICED, "rule": rule(METRICS, key)} if by is not None else None


def watching(policy: PolicySet, ledger: Ledger, lv: control.Levers | None, now: datetime,
             by: metrics.Slice | None = None) -> dict | None:
    """While the control issue's `watch` stands (`lv`, its levers): since it was said, how many decisions the rules
    made, how many would have asked, and how many of those agreed with what the team did (core.metrics `verdicts`)."""
    if lv is None or lv.watching is None:
        return None
    v = metrics.verdicts(policy, ledger, lv.watching.at, now, by)
    return {"since": lv.watching.at.isoformat(), "decisions": sum(v["counts"].values()),
            "asks": v["counts"].get("ask", 0), "agreed": v["asks_agreed"], "issue": lv.issue,
            "rule": rule(METRICS, "verdicts"), "watch_rule": rule("core/control.py", control.WATCH)}


def renamed(found: dict, names: dict[str, str]) -> dict:
    """A part of Reports as stored, with each person of the training records (its rows and its records) named as Multica
    names them where `names` (people.yml's id -> the name the board gives, at a sign-in) has them, as Incidents does:
    the report sections' part, and any other as it is."""
    return {**found, **({"sections": [{**s, "rows": [{**r, "who": [names.get(i) or w for i, w in zip(r["ids"], r["who"])]}
                                                    if r.get("ids") else r for r in s["rows"]],
                                      **({"records": [{**e, "who": names.get(e["id"]) or e["who"]} for e in s["records"]]}
                                         if "records" in s else {})}
                                     for s in found["sections"]]} if "sections" in found else {})}


# --- the page's own speed (STK-5468): each browser's time to content per screen, kept aside by the hour ---------------
SEEN = "seen:hour:"             # aside (core.reads `set_aside`, which moves no screen): seen:hour:<YYYY-MM-DDTHH> ->
#                                 {view: the opens in each bin of SEEN_MS}, kept back to the oldest week of WEEKS
SEEN_MS = (100, 200, 300, 500, 1000, 2000, 5000)   # each bin's top in milliseconds, the last bin open
SEEN_MOST = 120_000             # a time to content longer than this is a tab left behind: not kept
WITHIN = 200                    # the time a screen's content should show within (STK-5450: 80 in 100 opens)
WARM = 5                        # the views opened most whose reads a page reads ahead (`api_warm`)
_seen = threading.Lock()


def api_seen(call, body: dict) -> dict:
    """POST /api/seen {view, ms}: a browser's time from opening `view` (its name as screen.json declares it) to its
    first content, kept aside for the hour as Reports reads it (`seen_week`)."""
    pg, view, ms = call.page, body.get("view"), body.get("ms")
    if pg.team is None or view not in page.paths() or not isinstance(ms, (int, float)) or not 0 <= ms <= SEEN_MOST:
        raise page.Refused("Send a view of the page and its milliseconds to content.")
    now = pg.keeper.clock()
    key = f"{SEEN}{now:%Y-%m-%dT%H}"
    with _seen, pg.opened() as led:
        hour = reads.aside(led, key).get(key) or {}
        oldest = f"{SEEN}{now.date() - timedelta(days=now.weekday() + 7 * (WEEKS - 1)):%Y-%m-%d}"
        for old in [k for k in (reads.aside(led, SEEN) if not hour else ()) if k < oldest]:
            reads.set_aside(led, old, None)     # the hour's first: the hours before the oldest week offered (`weeks`)
        reads.set_aside(led, key, {**hour, view: passes._binned(hour.get(view), [ms], SEEN_MS)})
    return {"kept": True}


def seen_week(ledger, since: datetime, until: datetime) -> dict:
    """Each view's time to content from `since` to `until` (`api_seen`), most opened first: {view, opens, within (the
    share of opens that showed content within WITHIN ms), p95 (the top of the bin that holds the 95th in 100, None past
    the last)}, and the rule. `ledger` may be a screen's snapshot: what is kept aside is its store's. Each day's hours
    are read by their day alone, never every hour kept."""
    ledger = ledger if getattr(ledger, "db", None) is not None else getattr(ledger, "live", ledger)
    end = until - timedelta(microseconds=1)
    first, last = since.strftime("%Y-%m-%dT%H"), end.strftime("%Y-%m-%dT%H")
    days = (since.date() + timedelta(days=n) for n in range((end.date() - since.date()).days + 1))
    hours = [h for d in days for k, h in reads.aside(ledger, f"{SEEN}{d:%Y-%m-%d}").items()
             if first <= k.removeprefix(SEEN) <= last]
    found = {v: [sum(c) for c in zip(*(h[v] for h in hours if v in h))] for v in {v for h in hours for v in h}}
    rows = [{"view": view, "opens": sum(bins), "within": round(sum(bins[:SEEN_MS.index(WITHIN) + 1]) / sum(bins), 3),
             "p95": passes._bound(bins, 0.95, SEEN_MS)}
            for view, bins in sorted(found.items(), key=lambda kv: (-sum(kv[1]), kv[0]))]
    return {"rows": rows, "within_ms": WITHIN, "rule": page.rule("cli/reports.py", "seen_week")}


def api_warm(call) -> dict:
    """GET /api/seen: the reads of the WARM views opened most in the last week (`seen_week`), which the page reads ahead
    after its first content (ui/src/lib/speed.ts): each view's screen's first kept read."""
    pg = call.page
    now = pg.keeper.clock()
    with pg.opened() as led:                            # with no stack, refused: the page asks on its stack alone
        rows = seen_week(led, now - timedelta(days=7), now + timedelta(hours=1))["rows"]
    first = {v: s.kept[0].route for s in page.found() if s.kept for v in s.paths}
    return {"warm": list(dict.fromkeys(first[r["view"]] for r in rows if r["view"] in first))[:WARM]}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet, week: str | None = None, by: metrics.Slice | None = None, name: str = "head",
         span: tuple | None = None, key: str | None = None):
    """A section of Reports as the page keeps it (core.reads), with the control issue: this week unsliced is read
    again after each pass; another week, a date range, a slice or a number's rows is kept once asked for, by its route
    and query, so a part built behind names its route on the push once kept (cli/admin.py `route_of`)."""
    def compute(snap, now):
        return part(name, policy, snap, pg.state, now, week, pg.control(snap), by, report_reads.baseline_job(pg.folder),
                    span, key, pg.roles() if name in ("work", "rows") else None)
    asked = (week, by_key(by), range_key(span), key)
    return PARTS[name] + ("|" + "|".join(a or "" for a in asked) if any(asked) else ""), compute


def kept_with(pg, policy: PolicySet, led) -> str:
    """What Reports is read with: the rules, the control issue, the baseline file's time (a baseline measured again
    is read at once) and the page's copy of schedule.yml, which names the baseline job; the rules' version holds
    neither."""
    import hashlib
    from mandately.core import schedule
    base = pg.state / "baseline.json" if pg.state else None
    try:
        stamp = str(base.stat().st_mtime_ns) if base else "none"
    except OSError:
        stamp = "none"
    plan = pg.folder / schedule.FILE if pg.folder else None
    text = plan.read_text() if plan is not None and plan.is_file() else ""
    return f"{page.read_with(policy, pg.control(led))} {stamp} {hashlib.sha256(text.encode()).hexdigest()[:16]}"


def api_reports(call, name: str = "head") -> dict:
    """GET /api/reports?week=&by= and each section's route (`PARTS`): a section of Reports, the ISO week `week` (this
    week so far without it) beside the week before and the baseline (`part`), every number over the slice `by`
    (`<fact>:<value>`, core.metrics `Slice`; the whole team without it). Each week and slice is kept once asked for,
    and read again when it is asked for after the ledger moved (STK-4782); a past week once it settled is kept once and
    never read again (STK-5472). This week is the page's (`keeper.clock`). On top of the stored read: the head's
    Measure again (`again_now`), and the numbers' minutes idle and time to content (`idle_week`, `seen_week`), whose
    marks move no screen (core.reads `BEATS`)."""
    pg = call.stack("Reports reads your ledger, on your stack's page, where you sign in with Multica. Here, mand "
                    "admin shows your rules only.")
    try:
        span = span_of(call.query.get("since"), call.query.get("until"), pg.keeper.clock())
        week = None if span else week_of(call.query.get("week"), pg.keeper.clock())
        sliced = parse_by(call.query.get("by"))
    except ValueError as e:
        raise page.Refused(str(e)) from e
    key = call.query.get("key") if name == "rows" else None         # none: no number open, so no rows
    policy, behind = pg.team.rules(), name in BEHIND
    since, until, _ = span[:3] if span else _week(week, False, pg.keeper.clock())
    with pg.opened() as led:
        past = (week is not None or span is not None and span[3] <= pg.keeper.clock()) and overview.settled(led, until)
        out = call.served(led, kept(pg, policy, week, sliced, name, span, key), kept_with(pg, policy, led), said={
            "head": lambda v, led_, _: again_now(v, led_), "numbers": lambda v, led_, _: {
                **v, "idle": idle_week(led_, since, until), "seen": seen_week(led_, since, until)}}.get(name),
                          moved=not (past or behind), again=not past, wait=not behind)
    return renamed(out, pg.names(policy))


SCREEN = page.Screen("reports", paths={"area:reports": "/reports"},
                     views=("area:reports",), get={"/api/seen": api_warm, **{
                         r: functools.partial(api_reports, name=n) for n, r in PARTS.items()}},
                     post={"/api/seen": api_seen},
                     kept=tuple(page.Kept(functools.partial(kept, name=n), r, version=kept_with, behind=n in BEHIND, reads=(
                         "*", "mark:checks:", "mark:initiative:", "mark:matrix:", "mark:project:", "mark:projects:",
                         "mark:ran-now:", "mark:run-now:", "mark:schedule:", "mark:ui:word:", "mark:zoom:"))
                         for n, r in PARTS.items()),
                     verbs={v: "area:reports" for v in ("report", "headline")})
