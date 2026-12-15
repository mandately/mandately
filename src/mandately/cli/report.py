# SPDX-License-Identifier: BUSL-1.1
"""`mand baseline`, `mand report` and `mand ledger`: the team's history measured once, a week's numbers from the ledger
beside last week's and the baseline (STK-2699), and where the ledger is and how much it holds (STK-2958). Every number
comes from `core.metrics`; this module only formats it."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mandately.adapters.http import BudgetSpent
from mandately.cli import dashboards, local
from mandately.cli import up as up_cli
from mandately.cli.common import (DELIVERY, _day, _err, _fmt, _ledger, _out, _root, _rules, _span, _state, _unit,
                                  _week, _when, _window, delivery_notes, flow_cell, times_on, training_state)
from mandately.cli.local import CliError
from mandately.core.ledger import KINDS
from mandately.core import lines as core_lines
from mandately.core import metrics as core_metrics


def _measures():
    from mandately.core import metrics
    return metrics


def _not_measured(keys: list[str], unknown: dict) -> list[str]:
    """Why each number is missing, under the label a person reads it by."""
    labels = dict(_measures().MEASURES)
    return [f"  {labels.get(k, k.replace('_', ' '))}: not measured. {unknown[k]}" for k in keys if k in unknown]


# A baseline that stopped on its estimate keeps here how many calls its next try may make: twice what it spent. A team's
# stack measured at each start and every hour and recorded nothing, its estimate (729 calls) short every time (STK-3042).
LEARNED_BUDGET = "baseline.budget"


def _learned_budget(state: Path) -> int:
    try:
        return int((state / LEARNED_BUDGET).read_text().strip())
    except (OSError, ValueError):
        return 0


def cmd_baseline(args) -> int:
    try:
        from mandately import baseline
    except ImportError as e:
        raise CliError("This version of Mandately cannot measure a baseline yet. Update it, then run this again.",
                       2) from e
    root = _root(args)
    if args.if_none and (_state(args, root) / "baseline.json").exists():
        _out(f"A baseline is recorded already in {_state(args, root) / 'baseline.json'}. Nothing to measure.")
        return 0
    policy, rules = _rules(args, root)
    ledger, state = _ledger(args, root)
    board, forge = local.connect(local.load_connections(rules), local.git_access(root, state))
    out = state / "baseline.json"
    if out.exists() and not args.replace:
        raise CliError(f"A baseline is already recorded in {out}. It is the reference for every report, so it "
                       "stays. Run with --replace to measure it again.")
    now = datetime.now(timezone.utc)
    until = _when(args.until) if args.until else now
    since = _when(args.since) if args.since else until - timedelta(days=args.days)
    _out(f"Measuring {_day(since)} to {_day(until)} from "
         + " and ".join(n for n, s in (("the board", board), ("git", forge)) if s)
         + ". A busy repository can take several minutes.")
    minutes = 0
    if board is not None:
        try:
            b = board.estimate(since, until)
        except Exception:  # noqa: BLE001 - an estimate is a courtesy: the measuring itself says what fails
            b = None
        if b:
            minutes += b["minutes"]
            _out(f"The board: about {b['issues']} issues changed in the window, so about {b['calls']} calls.")
    if forge is not None:
        try:
            est = forge.estimate(since, until)
        except Exception:  # noqa: BLE001 - an estimate is a courtesy: the measuring itself says what fails
            est = None
        if est:
            minutes += est["minutes"]
            budget = args.budget or max(est["budget"], _learned_budget(state))
            forge.http.budget = budget
            reset = time.strftime("%H:%M UTC", time.gmtime(float(est.get("reset") or 0)))
            _out(f"GitHub: about {est['pull_requests']} pull requests and {est['direct_commits']} commits straight to "
                 f"main in the window, so about {est['graphql_queries']} GraphQL queries and {est['rest_calls']} REST "
                 f"calls" + ("" if est["cloned"] else ", one per direct commit for its files (no clone of the "
                             "repository)") + ".")
            _out(f"The token has {est['rest_left']} REST calls left this hour; a baseline leaves its last "
                 f"{est['reserve']} to its other users"
                 + (f", so it waits for {est['resets']} reset{'s' if est['resets'] > 1 else ''}, the first at {reset}"
                    if est["resets"] else "")
                 + f". It stops after {budget} calls to GitHub.")
    if minutes:
        _out(f"About {minutes} minutes in all.")
    began = time.monotonic()
    learned = state / LEARNED_BUDGET
    try:
        result = baseline.capture(policy, ledger, board, forge, since, until)
    except BudgetSpent:
        made = forge.usage() if forge is not None else None     # every call so far, by kind
        spent = int(sum(made.values())) if made else 0
        if spent and not args.budget:           # the next try may spend twice this one, so the hourly job converges
            local.write_private(learned, f"{2 * spent}\n")
            _err(f"The next try may make up to {2 * spent} calls to GitHub, twice this one's ({learned}).")
        raise
    learned.unlink(missing_ok=True)
    result.setdefault("rules_version", policy.version[:8])
    replaced = out.exists()
    local.write_private(out, json.dumps(result, indent=2, sort_keys=True, default=str) + "\n")
    m = _measures()
    width = max(len(label) for _, label in m.MEASURES)
    _out("")
    for key, label in m.MEASURES:
        _out(f"  {label:<{width}}  {_fmt(key, result.get(key), policy.currency)}")
    for line in _not_measured([k for k, _ in m.MEASURES], result.get("unknown") or {}):
        _out(line)
    used = []
    u = forge.usage() if forge is not None else None
    if u:
        used.append(f"{u['rest']} REST and {u['graphql']} GraphQL calls to GitHub")
    calls = board.usage() if board is not None else None
    if calls:
        used.append(f"{calls['calls']} to the board")
    if used:
        _out(f"\nUsed {' and '.join(used)}, in {round((time.monotonic() - began) / 60)} minutes.")
    # the last line names the window, so a scheduler's run keeps it on the ledger (core.queue `tail`, `NOW_RAN`)
    _out(f"\nBaseline of {_day(since)} to {_day(until)} saved in {out}"
         + (", in place of the one recorded before." if replaced else ". Next: mand watch."))
    return 0


def _previous(since: datetime, until: datetime, week: bool) -> tuple[datetime, datetime]:
    """The window a report compares against: the whole week before a week (this week so far compares against all of
    last week), else the window of the same length just before."""
    return (since - timedelta(days=7) if week else since - (until - since)), since


def report_data(policy, ledger, since: datetime, until: datetime, baseline: dict | None, week: bool = False,
                now: datetime | None = None) -> dict:
    """week: the window is a calendar week (the default, --last or --week), not a --since/--until period. now: when
    the report is read, which ends a window still running for the outcome layer's lines (default: the window's end)."""
    from mandately.core import outcomes
    m = _measures()
    bw = _window(baseline)
    ps, pu = _previous(since, until, week)
    measures = m.measure(policy, ledger, since, until)
    deploys = measures.get("deploys") is not None          # None: the ledger holds no deploy at all
    seen = m.recorded(ledger, ps, pu)
    trained = any(True for _ in ledger.rows(kind="literacy"))
    baseline, baseline_delivery = m.rebase(policy, ledger, baseline, bw, deploys)      # STK-2737, as Overview reads it
    return {"since": since.isoformat(), "until": until.isoformat(), "rules_version": policy.version[:8],
            "currency": policy.currency, "states": list(policy.states), "measures": measures, "baseline": baseline,
            "flow": m.flow(policy, ledger, since, until), "baseline_flow": m.flow(policy, ledger, *bw) if bw else None,
            "delivery": m.dora(policy, ledger, since, until) if deploys else None,
            "baseline_delivery": baseline_delivery,
            "verdicts": m.verdicts(policy, ledger, since, until),
            "literacy": m.literacy(policy, ledger, since, until) if trained else None,
            "reports": dashboards.reports_data(policy, ledger, since, until, (ps, pu) if seen else None, bw),
            "outcomes": outcomes.lines(policy, ledger, since, until, now or until),
            "upkeep": m.upkeep(policy, ledger, until, now=now),
            "previous": {"since": ps.isoformat(), "until": pu.isoformat(), "week": week,  # None: nothing recorded
                         "measures": m.measure(policy, ledger, ps, pu) if seen else None,
                         "flow": m.flow(policy, ledger, ps, pu) if seen else None,
                         "delivery": m.dora(policy, ledger, ps, pu) if seen and deploys else None}}


def _columns(data: dict) -> tuple[str, str, list[str]]:
    """The two windows' column names, and the lines that say once what the earlier column holds."""
    cs, cu = datetime.fromisoformat(data["since"]), datetime.fromisoformat(data["until"])
    p = data.get("previous")
    if not p:
        return "this week", "", []
    ps, pu = datetime.fromisoformat(p["since"]), datetime.fromisoformat(p["until"])
    week = bool(p.get("week"))                  # chosen by cmd_report, never read from the window's length
    lines = []
    if week and cu - cs < pu - ps:
        days = round((cu - cs).total_seconds() / 86400, 1)
        lines.append(f"  This week so far is {days:g} of 7 days, so its counts cover part of a week. The per-week "
                     "measures compare fairly.")
    if p["measures"] is None:
        y, w, _ = ps.isocalendar()
        name = f"week {w} of {y}" if week else f"{_day(ps)} to {_day(pu)}"
        lines.append(f"  Nothing is on the ledger for {name}, so the {'last week' if week else 'before it'} column "
                     "is not measured.")
    return ("this week", "last week", lines) if week else ("this period", "before it", lines)


def _delivery_lines(data: dict, width: int) -> list[str]:
    """DORA's four keys (core.metrics.dora), shown only once the ledger holds a deploy."""
    d, b = data.get("delivery"), data.get("baseline_delivery")
    p = (data.get("previous") or {}).get("delivery")
    if not d:
        return []
    lines = ["", "Delivery"]
    for _, label, get in DELIVERY:
        v = get(d)
        row = f"  {label:<{width}}  {'not measured' if v is None else v:>13}"
        if data.get("previous"):
            pv = get(p) if p else None
            row += f"  {'not measured' if pv is None else pv:>13}"
        if b:
            bv = get(b)
            row += f"  {'not measured' if bv is None else bv}"
        lines.append(row.rstrip())
    starts = [x["deploys_from"] for x in (d, p, b) if x and x.get("deploys_from")]
    return lines + [f"  {n}" for n in delivery_notes(d, starts)]


def _flow_lines(data: dict, width: int) -> list[str]:
    """Work in progress and the time in each state, this window beside the one before and the baseline's
    (core.metrics.flow)."""
    f, b = data["flow"], data.get("baseline_flow")
    has_p, p = bool(data.get("previous")), (data.get("previous") or {}).get("flow")
    lines = ["", "Flow"]
    row = f"  {'Work in progress at the end':<{width}}  {f['wip_at_end']:>13}"
    if has_p:
        row += f"  {p['wip_at_end'] if p else 'not measured':>13}"
    lines.append(row + (f"  {b['wip_at_end']}" if b else ""))
    seen = {*f["time_in_state_median_h"], *((p or {}).get("time_in_state_median_h") or {}),
            *((b or {}).get("time_in_state_median_h") or {})}
    states = [s for s in data.get("states", []) if s in seen] + sorted(seen - set(data.get("states", [])))
    if not states:
        lines.append("  Time in each state: nothing moved between states in this period.")
        return lines
    lines.append("  Time in each state, median hours (times measured)")
    for s in states:
        row = f"    {s.replace('_', ' '):<{width - 2}}  {flow_cell(f, s):>13}"
        if has_p:
            row += f"  {flow_cell(p, s):>13}"
        lines.append((row + (f"  {flow_cell(b, s)}" if b else "")).rstrip())
    return lines


def _literacy_lines(data: dict) -> list[str]:
    """Who is current and who is due on their training at the window's end (core.metrics.literacy), shown only once
    the ledger holds a training record."""
    t = data.get("literacy")
    if not t:
        return []
    at = datetime.fromisoformat(t["at"]) - timedelta(microseconds=1)
    current, due, none = len(t["current"]), len(t["due"]), len(t["no_record"])
    people = current + due + none
    head = (f"  Current: {current} of {people} {'person' if people == 1 else 'people'}. Due: {due}. "
            f"No record: {none}.")
    lines = ["", f"Training records, as of {_day(at)}", head]
    if t["records"]:
        pw = max(len(e["person"]) for e in t["records"])
        tw = max(len(e["topic"] or "no topic") for e in t["records"])
        for e in t["records"]:
            lines.append(f"  {e['person']:<{pw}}  {e['topic'] or 'no topic':<{tw}}  {training_state(e)}")
    if t["no_record"]:
        lines.append(f"  No record yet for {', '.join(t['no_record'])}.")
    if t["incomplete"]:
        n = t["incomplete"]
        lines.append(f"  {n} {'record names' if n == 1 else 'records name'} no person or a date that does not read, so "
                     f"{'it is' if n == 1 else 'they are'} left out.")
    return lines


def report_text(data: dict, label: str, ledger_path: Path | str) -> str:
    m = _measures()
    week, base = data["measures"], data["baseline"]
    has_p = bool(data.get("previous"))
    before = (data.get("previous") or {}).get("measures")
    this, last, notes = _columns(data)
    width = max(len(lab) for _, lab in m.MEASURES)
    lines = [label, f"Rules version {data['rules_version']}. Every number is from the ledger at {ledger_path}.", ""]
    if base or has_p:
        weeks = (base or {}).get("weeks") or ((base or {}).get("window") or {}).get("weeks")
        head = f"baseline, {_span(weeks)}" if isinstance(weeks, (int, float)) else "baseline" if base else ""
        lines.append(f"  {'':<{width}}  {this:>13}  {f'{last:>13}  ' if has_p else ''}{head}".rstrip())
    for key, lab in m.MEASURES:
        cur = data.get("currency", "")
        row = f"  {lab:<{width}}  {_fmt(key, week.get(key), cur):>13}"
        if has_p:
            row += f"  {_fmt(key, (before or {}).get(key), cur):>13}"
        if base:
            row += f"  {_fmt(key, base.get(key), cur)}"
        lines.append(row.rstrip())
    lines += notes
    missing = [k for k, _ in m.MEASURES if week.get(k) is None]
    unknown = dict((base or {}).get("unknown") or {})
    if "oversight_hours_per_merged" in missing:          # the week's own reason, as the headline gives it
        unknown["oversight_hours_per_merged"] = core_metrics.why_missing("oversight_hours_per_merged", week)
    lines += _not_measured(missing, unknown)
    if not base:
        lines.append("  No baseline yet. Run mand baseline to compare against your history.")
    lines += _flow_lines(data, width)
    lines += _delivery_lines(data, width)
    lines += _literacy_lines(data)
    lines += dashboards.report_lines(data, width)
    v = data["verdicts"]
    c = v["counts"]
    # No ask, no agreed count: as Reports' What the rules said and Overview say it (STK-3991).
    when = "this week" if (data.get("previous") or {}).get("week") else "in this period"
    agreed = (f"({v['asks_agreed']} agreed with what happened, {v['disagreed']} did not)" if c.get("ask", 0)
              else f"No ask {when}, so there is nothing to compare.")
    lines += ["", "What the rules said",
              f"  Went ahead without a person    {c.get('proceed', 0)}",
              f"  Needed a person's word         {c.get('ask', 0)}  {agreed}",
              f"  Refused                        {c.get('refuse', 0)}",
              f"  Recorded only                  {c.get('record', 0)}"]
    if v["by_rule"]:
        lines += ["", "Where your team and the rules differed"]
        rw = max(len(r) for r in v["by_rule"])
        counts = {r: times_on(e) for r, e in v["by_rule"].items()}
        cw = max(len(c) for c in counts.values())
        for rule, e in v["by_rule"].items():
            units = ", ".join(_unit(u) for u in e["units"][:5]) + (" and more" if len(e["units"]) > 5 else "")
            lines.append(f"  {rule:<{rw}}  {counts[rule]:<{cw}}  {units}")
    lines += _upkeep_lines(data.get("upkeep"), width)
    lines += dashboards.outcome_lines(data.get("outcomes"))
    return "\n".join(lines) + "\n"


# `core.metrics.upkeep`'s numbers as a person reads them, in UPKEEP's order: the label, and the key of its 7 days' value
UPKEEP_LABELS = {"escapes": ("Escape lines a day", "escapes"),
                 "reopened": ("Repeat requests opened again", "reopened_share"),
                 "heals_held": ("Heals that hold", "share"),
                 "person_fixes": ("Fixes by hand by a person", "person_fixes"),
                 "owner_answers": ("The owner's answers a day", "owner_answers")}


def _upkeep_cell(key: str, n: dict | None) -> str:
    """One number of `upkeep` over 7 days, with what a share is of."""
    if n is None:
        return "not measured"
    if key == "reopened":
        return f"{n['reopened']} of {n['filed']}"
    if key == "heals_held":
        return f"{n['heals']['held']} of {n['heals']['held'] + n['heals']['back']}"
    return _fmt(key, n[UPKEEP_LABELS[key][1]])


def _target(key: str, t: dict) -> str:
    """A target and whether its 7 days met it: "at most 10, met"."""
    bound, v = ("at most", t["at_most"]) if "at_most" in t else ("at least", t["at_least"])
    each = " for each heals.yml row" if key == "heals_held" else ""
    said = f"{round(v * 100)}%" if key in ("reopened", "heals_held") else f"{v:g}"
    low = t.get("lowest") if t["met"] != "met" else None
    return f"{bound} {said}{each}: {t['met']}" + (f", lowest {low['row']} {round(low['share'] * 100)}%" if low else "")


def _upkeep_lines(u: dict | None, width: int) -> list[str]:
    """Whether Mandately runs without a person stepping in (core.metrics `upkeep`): its 7 days, the 7 before, each
    target, and the days in a row that met every one."""
    if not u:
        return []
    last = datetime.fromisoformat(u["until"]) - timedelta(days=1)
    w, b = u["week"], u["before"]
    lines = ["", f"Running without a person, the 7 days to {_day(last)} against the 7 before",
             f"  {'':<{width}}  {'last 7 days':>13}  {'7 before':>13}  target"]
    for key in core_metrics.UPKEEP:
        t = u["targets"].get(key)
        lines.append(f"  {UPKEEP_LABELS[key][0]:<{width}}  {_upkeep_cell(key, w):>13}  {_upkeep_cell(key, b):>13}  "
                     f"{_target(key, t) if t else 'no target'}".rstrip())
    words = ", ".join(f"{k} {n}" for k, n in w["by_class"].items() if n)
    if words:
        lines.append(f"  Escape lines by class: {words}.")
    if w["heals"]["pending"]:
        lines.append(f"  {w['heals']['pending']} heals are still inside their {u['hold_h']:g} hours, in no share yet.")
    lines.append(f"  Every target met: {u['days_met']} {'day' if u['days_met'] == 1 else 'days'} in a row."
                 if u["met"] == "met" else "  Not every target is met over the last 7 days.")
    return lines


def cmd_report(args) -> int:
    now = datetime.now(timezone.utc)
    if args.since:
        since, until = _when(args.since), _when(args.until) if args.until else now
        label, week = f"{_day(since)} to {_day(until)}", False
    else:
        (since, until, label), week = _week(args.week, args.last, now), True
    root = _root(args)
    policy, _ = _rules(args, root)
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    ledger, state = _ledger(args, root)
    bpath = state / "baseline.json"
    base = json.loads(bpath.read_text()) if bpath.is_file() else None
    data = report_data(policy, ledger, since, until, base, week, now)
    _out(json.dumps(data, indent=2, sort_keys=True, default=str) if args.json
         else report_text(data, label, local.ledger_name(state)))
    return 0


# `mand ledger --kind <kind> --json`: each row's keys, in this order, kept across versions (docs/reference/ledger-kinds.md
# "Rows of one kind"): a change to them is a breaking change, named in docs/reference/changelog.md (STK-3663).
ROW_KEYS = ("id", "kind", "state", "opened", "updated", "closed", "owner", "refs", "data")


def _row_json(r) -> dict:
    iso = {"opened", "updated", "closed"}
    return {k: (getattr(r, k).astimezone(timezone.utc).isoformat() if k in iso and getattr(r, k) else getattr(r, k))
            for k in ROW_KEYS}


def _row_line(r) -> str:
    when = (f"closed {_day(r.closed)}" if r.closed
            else f"opened {_day(r.opened)}, updated {_day(r.updated)}")
    return f"{r.id}  {r.state}, " + (f"waits on {r.owner}, " if r.owner and not r.closed else "") + when


def _ledger_rows(args, ledger) -> int:
    """One kind's rows, read-only: `--open` leaves out the closed ones, `--since` keeps those updated at or after
    then. Never the ledger's address: a caller reads the rows, and a Postgres URL stays off its output."""
    since = _when(args.since) if args.since else None
    try:
        rows = sorted((r for r in ledger.rows(kind=args.kind, since=since) if not (args.open and r.closed)),
                      key=lambda r: (r.opened, r.id))
    finally:
        ledger.db.close()
    if args.json:
        _out(json.dumps([_row_json(r) for r in rows], indent=2))
    else:
        _out("\n".join(_row_line(r) for r in rows) if rows else f"No {args.kind} rows.")
    return 0


def cmd_ledger(args) -> int:
    """Where the ledger is and how much it holds, read from the one place every verb opens it (`local.open_ledger`).
    The stack's healthcheck runs it: exit 0 once the watch has opened its ledger, wherever it lives, and with
    `--watched`, while the watch still passes (`up.stale`). With `--kind`, that kind's rows instead (`_ledger_rows`);
    with `--passes`, how near real time the watch was (`_ledger_passes`)."""
    if args.passes and (args.kind is not None or args.open or args.watched):
        raise CliError("--passes reads the watch's passes: run it alone, with --since or --json if you like.", 2)
    if args.kind is None and not args.passes and (args.json or args.open or args.since):
        raise CliError("Name the kind of rows with --kind, like --kind incident.", 2)
    if args.kind is not None:
        if args.kind not in KINDS:
            raise CliError(f"{args.kind} is not a kind of row. The kinds are {', '.join(KINDS)}.", 2)
        if args.watched:
            raise CliError("--watched reads the watch, not rows: run it without --kind.", 2)
        if args.since:
            _when(args.since)
    root = _root(args)
    state = _state(args, root)
    if not local.has_ledger(state):
        raise CliError(f"No ledger yet at {local.ledger_name(state)}. Run mand baseline or mand watch first.")
    ledger, _ = _ledger(args, root)
    if args.kind is not None:
        return _ledger_rows(args, ledger)
    if args.passes:
        return _ledger_passes(args, ledger)
    try:            # both stores keep the same tables (adapters/postgres.py), so one count reads either
        n = {t: ledger.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("rows", "transitions")}
        last = ledger.db.execute("SELECT at FROM transitions ORDER BY seq DESC LIMIT 1").fetchone()
        late = up_cli.stale(ledger, state) if args.watched else None
    finally:
        ledger.db.close()
    rows = f"{n['rows']} {'row' if n['rows'] == 1 else 'rows'}"
    held = f"{rows} and {n['transitions']} {'transition' if n['transitions'] == 1 else 'transitions'}"
    _out(f"The ledger is {local.ledger_name(state)}. It holds {held}"
         + (f", the last recorded at {core_lines._at(datetime.fromisoformat(last[0]))}." if last else "."))
    if late:
        raise CliError(late)
    return 0


def _ledger_passes(args, ledger) -> int:
    """`mand ledger --passes`: how near real time the watch was over the last day, or since `--since` (core.passes
    `measures`, STK-4785): the passes' median and 95th percentile, how many ran longer than the cadence, and each
    source's seconds from a change to its record. Each number is the upper bound of the bin it falls in, so it reads
    "at most". Read-only."""
    from mandately.core import passes
    now = datetime.now(timezone.utc)
    since = _when(args.since) if args.since else now - timedelta(days=1)
    got = passes.measures(ledger, since, now)
    if args.json:
        _out(json.dumps({"since": since.isoformat(), "until": now.isoformat(), **got}, sort_keys=True))
        return 0
    if not got["passes"]:
        _out(f"No pass of the watch is kept since {core_lines._at(since)}.")
        return 0

    def said(m: dict, what: str) -> str:
        if not m["n"]:
            return "none counted yet"
        return (f"{_count(m['n'], what)}, median {_most(m['median'])}, 95th percentile {_most(m['p95'])}")
    hour = since.replace(minute=0, second=0, microsecond=0)        # the hours are kept whole
    _out(f"The watch's passes in the {_count(got['hours'], 'hour')} from {core_lines._at(hour)}: "
         f"{said(got['pass'], 'pass')}. {_count(got['over'], 'pass')} ran longer than the cadence.")
    _out(f"A change on the board to its record: {said(got['board'], 'change')}.")
    _out(f"A change in git to its record: {said(got['git'], 'change')}.")
    return 0


def _count(n: int, what: str) -> str:
    return f"{n:,} {what if n == 1 else what + ('es' if what.endswith('s') else 's')}"


def _most(bound) -> str:
    """A quantile kept as the upper bound of its bin (core.passes `EDGES`), in words."""
    from mandately.core import passes
    return f"over {passes.EDGES[-1]:g} s" if bound is None else f"at most {bound:g} s"


COMMANDS = {"baseline": cmd_baseline, "report": cmd_report, "ledger": cmd_ledger}
