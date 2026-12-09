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
  person's Run now on the schedule's baseline job (`baseline_job`, the job with `unless: recorded`), whose Run now
  measures again and replaces the recorded baseline (core.schedule `Job.asked_run`, STK-4550), with the Run now that
  waits, the run going and the last one a Run now made, who asked and how it ended (`again_now`, from marks alone);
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
  `sliced` reads them (`options`); with one chosen (`by`, a core.metrics `Slice`), every read above counts only the
  slice's rows (`measure`, `flow`, `verdicts`, `dora`). The baseline and the report sections are not sliced by
  core.metrics: while a filter is on they say so ("whole team, not sliced"), each with its rule, and the baseline's
  numbers are not shown beside the slice's;
- idle: the minutes idle with work waiting, and held by each reason a person set, per day of the week and per agent
  (core.idle, `idle_week`, STK-4545), never sliced;
- issue_age: drawn switched off (cli/admin.py NOT_BUILT): issue age and burn-up are the parity table's gap.

Every number names its definition, core/metrics.py and its key, as its rule (UI31; tests/test_docs.py DEFINITIONS pins
the docstring the names come from).

Its calls (cli/page.py): `/api/reports` is Reports (STK-3730): one ISO week (`?week=2026-W46`, this week so far without
it) over one slice (`?by=class:C`, a core.metrics `Slice`; the whole team without it) beside the week before and the
baseline, every number core.metrics counts with its definition, what the rules said, delivery and the report sections.

Every line of `mand report --json` and `mand headline` on the recorded week has its row here with the same value:
tests/screens/test_reports.py holds them section by section, so a change to what either command prints changes this
read in the same change. Each formatter they share is the command's own (cli/common, cli/dashboards), never a copy.

For a change here: this week unsliced is stored as `reports`, another week or a slice as `reports:<week>|by=<slice>`
once asked for (`kept`), each read again when a page asks for it after the ledger moved (core.reads `Keeper.screen`);
it reads the baseline from the watch's state folder, so its `reports_srv` (tests/screens/test_reports.py) passes
`state=` to `serve_team`, which the shared `scenario` fixture does not. It is read with the baseline file's time and
the page's copy of schedule.yml (`kept_with`: the rules' version holds neither), so a baseline measured again is read
at once, never after `reads.MAX_AGE`, and Measure again's marks
(`again_now`) are read on top of the stored read, so a person's Run now and the run it makes show at once. Its five filters pass `by` to `measure`, `flow`, `verdicts` and `dora`; their options (`options`) read each
request's fact as core.metrics `sliced` does, which offers no list of them, so tests/test_reads.py holds every option to
`sliced`. The baseline (`rebase`) and the report sections are not sliced, so with a filter on they say "whole team, not
sliced".
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path

from mandately.cli import dashboards, page
from mandately.cli import overview as overview_cli
from mandately.cli.common import (DELIVERY, _fmt, _span, _unit, _week, _window, delivery_notes, flow_cell,
                                  times_on, training_state)
from mandately.core import control, metrics
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core import lines as core_lines
from mandately.core import metrics as core_metrics
from mandately.core import names as core_names

METRICS = "core/metrics.py"
WEEKS = 8                       # the weeks the picker offers, this one first
CHART = 4                       # the weeks merged changes are drawn for, the one shown last
ISO = re.compile(r"^(\d{4})-W(\d{2})$")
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


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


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


def baseline_job(folder: Path | None) -> str | None:
    """The schedule's baseline job, as the page's copy of schedule.yml names it: the runnable job with `unless:
    recorded`, whose Run now measures again; None where the schedule has none or does not read."""
    if folder is None:
        return None
    from mandately.core import schedule
    try:
        jobs = schedule.load(folder)
    except Exception:  # noqa: BLE001 - a schedule that does not read has no baseline job here; Loops names its mistake
        return None
    return next((j.name for j in jobs if j.runnable and j.unless == "recorded"), None)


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
    """Reports with Measure again's state read from marks alone (core.queue), on top of the stored read, so a person's
    Run now and the run it makes show at once: the Run now that waits for the scheduler's next beat (`asked`: who by
    name, when), the baseline job's run going (`running`: when it started) and the last run a Run now made (`last`: who
    asked by name, when it finished, how it ended, its last line). Never a write: a mark that does not read is left."""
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


def data(policy: PolicySet, ledger: Ledger, state: Path | None, now: datetime, week: str | None = None,
         control_issue: str | None = None, by: metrics.Slice | None = None, job: str | None = None) -> dict:
    """Everything Reports shows (above) for the ISO week `week` (None: this week so far), from the snapshot `ledger`;
    `state` the watch's state folder, where the baseline is, `control_issue` where `watch` is said, `by` the slice
    every core.metrics read counts (None: the whole team, as before the filters) and `job` the schedule's baseline job
    (`baseline_job`), which Measure again asks to run now."""
    since, until, label = _week(week, False, now)
    ps, pu = since - timedelta(days=7), since
    seen, seen_last = metrics.recorded(ledger, since, until), metrics.recorded(ledger, ps, pu)
    raw = overview_cli.baseline(state)
    bw = _window(raw)
    this = metrics.measure(policy, ledger, since, until, by)
    last = metrics.measure(policy, ledger, ps, pu, by) if seen_last else None
    deploys = overview_cli.ships_measured(ledger)          # the ledger holds a deploy, in the slice or not
    base, base_delivery = metrics.rebase(policy, ledger, raw, bw, deploys)
    if by is not None:                                     # the baseline is the whole team's: never beside a slice
        base, base_delivery = None, None
    cur = policy.currency
    return {"read": True, "currency": cur,
            "week": {"iso": iso(since), "label": label, "since": since.isoformat(), "until": until.isoformat(),
                     "so_far": until < since + timedelta(days=7), "recorded": seen, "last_recorded": seen_last},
            "weeks": weeks(now),
            "baseline": based(state, raw, bw, job),
            "measures": measures(this, last, base, cur),
            "merged": merged(policy, ledger, since, this, last, base, by),
            "flow": flow(policy, ledger, since, until, by, (ps, pu) if seen_last else None,
                         bw if by is None else None),
            "verdicts": verdicts(policy, ledger, since, until, by),
            "delivery": delivery(policy, ledger, since, until, ps, pu, seen_last, base_delivery, by) if deploys
            else None,
            "outcomes": outcome_layer(policy, ledger, since, until, now, by),
            "reports": sections(policy, ledger, since, until, (ps, pu) if seen_last else None, bw, by),
            "watch": watching(policy, ledger, control.levers(control_issue, ledger) if control_issue else None, now,
                              by),
            "grafana": {k: {"uid": uid, "title": title} for k, (uid, title) in GRAFANA.items()},
            "dashboards": {"rows": [{"name": n, "uid": uid, "title": title, "screen": screen, "tab": tab, "part": part}
                                    for n, uid, title, screen, tab, part in DASHBOARDS], "rule": GRAFANA_RULE},
            "slicing": slicing(policy, ledger, since, until, by, raw is not None),
            "idle": idle_week(ledger, since, until),
            "issue_age": {"key": "issue-age"},
            "rules": {"baseline": rule(METRICS, "rebase"), "recorded": rule(METRICS, "recorded"),
                      "week": rule("cli/common.py", "_week")}}


def idle_week(ledger: Ledger, since: datetime, until: datetime) -> dict:
    """The minutes idle with work waiting, and held by each reason a person set or a limit, per day of the week shown
    and per agent (core.idle, as Overview reads today's: cli/overview.py `idle_day`), the days with a measure only. Whole
    team: a slice does not cut it."""
    from mandately.core import idle
    days = [d for d in idle.days(ledger)
            if since.date().isoformat() <= d and datetime.fromisoformat(f"{d}T00:00:00+00:00") < until]
    return {"days": [{"day": d, "agents": overview_cli.idle_day(ledger, d)} for d in days],
            "rule": rule("core/idle.py", "record")}


def slicing(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, by: metrics.Slice | None,
            based: bool) -> dict:
    """The five filters (core.metrics FACTS), each with the values the requests the week touched hold (`options`),
    the one chosen (`by`, as `by_key` names it), and while one is on what it does not cover: the baseline (when one is
    recorded) and the report sections, each the whole team's, with its rule."""
    found = options(policy, ledger, since, until)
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


def options(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime) -> dict[str, list[str]]:
    """Each fact's values among the requests with a transition in [since, until), sorted, read as core.metrics `sliced`
    reads a request's fact (its own, else the nearest issue's above it; kind through core.outcomes `kind_of`, playbook
    through core.zoom `playbook_of`, agent from the counted runs on the issue). A request with no value is in the
    "None" slice, which the page offers on every filter: it is no option here. tests/test_reads.py holds each option to
    `sliced` itself, so the two never read a fact apart."""
    from mandately.core import outcomes, zoom
    from mandately.core.playbooks import NOT_TYPED
    requests = {r.id: r for r in ledger.rows(kind="request")}
    touched = [requests[rid] for rid, ts in metrics._by_row(ledger).items()
               if rid in requests and any(since <= t.at < until for t in ts)]
    ran: dict[str, set[str]] = {}
    for r in metrics.counted_runs(ledger):
        if r.data.get("agent"):
            ran.setdefault(metrics.run_issue(r), set()).add(str(r.data["agent"]))

    def above(row):
        seen: set[str] = set()
        while row is not None and row.id not in seen:
            seen.add(row.id)
            yield row
            parent = row.data.get("parent")
            row = requests.get(f"board:{str(parent).upper()}") if parent else None

    def first(row, field) -> str | None:
        return next((str(field(r)) for r in above(row) if field(r)), None)

    out: dict[str, set[str]] = {f: set() for f in metrics.FACTS}
    for row in touched:
        kind = outcomes.kind_of(row, ledger)
        book = zoom.playbook_of(row, policy, ledger)
        out["project"].add(first(row, lambda r: r.data.get("project")))
        out["class"].add(first(row, lambda r: r.impact))
        out["kind"].add(None if kind == NOT_TYPED else kind)
        out["playbook"].add(book.name if book else None)
        out["agent"] |= ran.get(row.id.removeprefix("board:").upper(), set())
    return {f: sorted(v for v in vs if v is not None) for f, vs in out.items()}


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
           base: dict | None, by: metrics.Slice | None = None) -> dict:
    """Merged changes in each of the CHART weeks up to the one shown (core.metrics `measure`), the earliest first, and
    the baseline's merged changes per week beside them."""
    got = {0: this.get("merged_changes"), 1: (last or {}).get("merged_changes")}
    out = []
    for k in range(CHART - 1, -1, -1):
        s = since - timedelta(days=7 * k)
        if k not in got:
            got[k] = metrics.measure(policy, ledger, s, s + timedelta(days=7), by)["merged_changes"] \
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
    order = [s for s in policy.states if s in med] + [s for s in med if s not in policy.states]
    seen = {*med, *((p or {}).get("time_in_state_median_h") or {}), *((b or {}).get("time_in_state_median_h") or {})}
    every = [s for s in policy.states if s in seen] + sorted(seen - set(policy.states))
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
    """Reports as stored, with each person of the training records (its rows and its records) named as Multica names
    them where `names` (people.yml's id -> the name the board gives, at a sign-in) has them, as Incidents does."""
    return {**found, "reports": [{**s, "rows": [{**r, "who": [names.get(i) or w for i, w in zip(r["ids"], r["who"])]}
                                                if r.get("ids") else r for r in s["rows"]],
                                  **({"records": [{**e, "who": names.get(e["id"]) or e["who"]} for e in s["records"]]}
                                     if "records" in s else {})}
                                 for s in found.get("reports") or []]}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet, week: str | None = None, by: metrics.Slice | None = None):
    """Reports as the page keeps it (core.reads), with the control issue: this week unsliced is read again after each
    pass; another week or a slice is kept once asked for."""
    def compute(snap, now):
        return data(policy, snap, pg.state, now, week, pg.control(snap), by, baseline_job(pg.folder))
    key = "reports" + (f":{week}" if week else "") + (f"|by={by_key(by)}" if by else "")
    return key, compute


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


def api_reports(call) -> dict:
    """GET /api/reports?week=&by=: Reports, the ISO week `week` (this week so far without it) beside the week before and
    the baseline (`data`), every number over the slice `by` (`<fact>:<value>`, core.metrics `Slice`; the whole team
    without it). Each week and slice is kept once asked for, and read again when it is asked for after the ledger
    moved (STK-4782). This week is the page's (`keeper.clock`)."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Reports reads your ledger, on your stack's page, where you sign in with Multica. Here, mand "
                           "admin shows your rules only.", HTTPStatus.NOT_FOUND)
    try:
        week = week_of(call.query.get("week"), pg.keeper.clock())
        sliced = parse_by(call.query.get("by"))
    except ValueError as e:
        raise page.Refused(str(e)) from e
    policy = pg.team.rules()
    mine = kept(pg, policy, week, sliced)
    with pg.opened() as led:
        out, at = call.screen(led, mine, kept_with(pg, policy, led), said=lambda v, led_, _: again_now(v, led_))
    return {**renamed(out, pg.names(policy)), "as_of": at, "reading": pg.keeper.reading(mine[0])}


SCREEN = page.Screen("reports", paths={"area:reports": "/reports"},
                     views=("area:reports",), get={"/api/reports": api_reports},
                     kept=(page.Kept(kept, "/api/reports", version=kept_with),),
                     # Reports' issue age and burn-up: the parity table's gap, with no issue yet
                     not_built={"issue-age": {"what": "how long open work has waited, and a project's outcome items "
                                                      "over time", "issue": "STK-3667"}},
                     verbs={v: "area:reports" for v in ("report", "headline")})
