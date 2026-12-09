# SPDX-License-Identifier: BUSL-1.1
"""`mand headline`, `mand health` and `mand dashboards`: the three numbers a team reads first, what needs a person,
and both written into the database the stack's Grafana dashboards read (STK-2700). `cli/__init__.py` only registers
them.

Every number comes from `core.metrics` and every health line from `core.health`, in `core.lines`' words; this module
formats them, and the dashboards draw the rows `mand dashboards` writes, never a count of their own. A write reads the
ledger once, as a pass of the watch does (`write_rows`). The store is two tables, made on the first write:

- `measures`: one row per period (`day`, `week`, or `baseline`), start and key: `core.metrics.table`'s value and count,
  the label a person reads it by, its unit (`h`, the rules' currency, `share`, or empty for a count), why it is missing
  when it is (`note`), when it was derived and the rules version.
- `health`: the health lines as `mand health` prints them, with their kind and count; one `clear` line, "Nothing needs
  you.", when nothing does.

Each write the store took is kept on the ledger as the mark core.reads `DASHBOARDS` ({at, numbers, health}), so the
stack's page says when the dashboards were last written, and that they stopped, without reaching their database.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mandately.cli.common import (DELIVERY, _Pace, _day, _err, _fetch_warning, _fmt, _ledger, _out, _root, _rules,
                                  _span, _state, _unit, _week, _when, _window, window_opts)
from mandately.cli.local import CliError
from mandately.core import reads as core_reads
from mandately.core import roles as core_roles
from mandately.core import schedule as core_schedule
from mandately.core.lines import HEALTH_CLEAR, _ago, _at, _n, _units, health_line


# The words a person reads each key of `core.metrics.table` by. MEASURES and the report's delivery labels are used as
# they are, so a number has one name everywhere.
RULE_LABELS = {"rules.proceed": "Went ahead without a person", "rules.ask": "Needed a person's word",
               "rules.refuse": "Refused", "rules.record": "Recorded only",
               "rules.asks_agreed": "Asks that agreed with what happened",
               "rules.disagreed": "Where your team and the rules differed"}
# The three reports of STK-2979, each key of `core.metrics.table` it writes under the words a person reads it by.
REPORT_LABELS = {
    "escapes.escaped": "Merged changes that came back", "escapes.escape_rate": "Share of merged changes that came back",
    "escapes.reverted": "Came back: reverted", "escapes.reopened": "Came back: issue reopened",
    "escapes.incidents": "Incidents",
    "learning.rule_versions": "New versions of your rules",
    "learning.proposals_merged": "Rule changes from repeated asks, merged",
    "learning.skill_changes": "Skills changed", "learning.skill_changes_after_runs": "Skills changed after a run",
    "learning.agent_changes": "Agents changed", "learning.agent_changes_after_runs": "Agents changed after a run",
    "scripts.script_moves": "Moves by Mandately's scripts", "scripts.model_moves": "Moves by agents",
    "scripts.deterministic_first_share": "Share of moves by scripts",
    "scripts.run_tokens_median": "Tokens per agent run, median", "scripts.tokens_avoided": "Tokens avoided by scripts"}
# Each report's name in `core.metrics`, its title, and the keys it shows, in order.
REPORTS = (("escapes", "Changes that came back"), ("learning", "Learning"), ("scripts", "Scripts and agents"))
STORE_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS measures (
  period TEXT NOT NULL, since TIMESTAMPTZ NOT NULL, until TIMESTAMPTZ NOT NULL, key TEXT NOT NULL,
  label TEXT NOT NULL, value DOUBLE PRECISION, unit TEXT NOT NULL, n INTEGER, note TEXT,
  derived_at TIMESTAMPTZ NOT NULL, rules_version TEXT NOT NULL,
  PRIMARY KEY (period, since, key)
)""",
    """CREATE TABLE IF NOT EXISTS health (
  position INTEGER PRIMARY KEY, kind TEXT NOT NULL, line TEXT NOT NULL, count INTEGER NOT NULL,
  derived_at TIMESTAMPTZ NOT NULL
)""",
)
# Grafana's login (deploy/compose.yml) reads these tables and nothing else; a store without that role skips the grant.
GRANT = ("DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana') THEN "
         "GRANT SELECT ON measures, health TO grafana; END IF; END $$")
# What the stack's healthcheck reads: the time of the last write, in the state folder.
STAMP = "dashboards.json"
# The age, in hours, past which the writer counts as stopped: the dashboards service's healthcheck (compose.yml) and the
# health dashboard's top line both use it.
STALE_AFTER_H = 1


def options(verb, rules_opts) -> None:
    p = verb("headline")
    window_opts(p)
    rules_opts(p)

    p = verb("health")
    p.add_argument("--hours", type=int, default=24,
                   help="how far back failed runs, refusals and asks are read (default: 24)")
    p.add_argument("--json", action="store_true", help="the findings as JSON")
    p.add_argument("--push", action="store_true",
                   help="push what needs a person now to your team chat instead, a stopped watch included: the pass "
                        "outside the watch, which the schedule's `notices` job runs")
    rules_opts(p)

    p = verb("dashboards")
    p.add_argument("--days", type=int, default=35, help="the days and weeks to write again, back from now (default: 35)")
    p.add_argument("--since", metavar="DATE", help="write every day and week from DATE instead, to fill earlier weeks")
    p.add_argument("--hours", type=int, default=24, help="the health lines' window, as for mand health (default: 24)")
    p.add_argument("--once", action="store_true", help="one write, then stop")
    rules_opts(p)


def _ledger_or_stop(args, root: Path):
    from mandately.cli import local
    if not local.has_ledger(_state(args, root)):
        raise CliError("No ledger yet. Run mand baseline or mand watch first.")
    return _ledger(args, root)


def _baseline(state: Path) -> dict | None:
    p = state / "baseline.json"
    return json.loads(p.read_text()) if p.is_file() else None


# --- headline ----------------------------------------------------------------------------------------------------
# What the count behind each headline number counts.
COUNT_NOUNS = {"release_to_done_n": ("issue", "issues"), "merged_changes": ("merged change", "merged changes")}


def headline_data(policy, ledger, since: datetime, until: datetime, base: dict | None, now: datetime) -> dict:
    """The three headline numbers for [since, until), each with the count behind it and the baseline's, and why a
    missing one is missing; then the outcome layer's lines, as the report has them (core.outcomes)."""
    from mandately.core import metrics, outcomes
    m = metrics.measure(policy, ledger, since, until)
    labels = dict(metrics.MEASURES)
    numbers = []
    for key in metrics.HEADLINE:
        counted = metrics.COUNTED_BY[key]
        value = m.get(key)
        b = base.get(key) if base else None
        numbers.append({"key": key, "label": labels[key], "value": value,
                        "n": m.get(counted) if value is not None else None, "counted": counted,
                        "baseline": b, "baseline_n": base.get(counted) if base and b is not None else None,
                        "note": None if value is not None else metrics.why_missing(key, m)})
    return {"since": since.isoformat(), "until": until.isoformat(), "derived_at": now.isoformat(),
            "rules_version": policy.version[:8], "currency": policy.currency, "numbers": numbers,
            "baseline": base is not None, "baseline_window": (base or {}).get("window"),
            "outcomes": outcomes.lines(policy, ledger, since, until, now)}


def _cell(n: dict, value_key: str, n_key: str, currency: str) -> str:
    v = n[value_key]
    if v is None:
        return "not measured"
    one, many = COUNT_NOUNS[n["counted"]]
    count = n[n_key]
    return _fmt(n["key"], v, currency) + (f" ({_n(count, one, many)})" if count is not None else "")


def headline_text(data: dict, label: str, ledger_path: Path | str, column: str = "this week") -> str:
    nums, cur, base = data["numbers"], data.get("currency", ""), data.get("baseline")
    width = max(len(n["label"]) for n in nums)
    this = [_cell(n, "value", "n", cur) for n in nums]
    cw = max(len(column), *(len(c) for c in this))
    weeks = (data.get("baseline_window") or {}).get("weeks")
    head = (f"baseline, {_span(weeks)}" if isinstance(weeks, (int, float)) else "baseline") if base else ""
    lines = [label, f"Derived at {_at(datetime.fromisoformat(data['derived_at']))} from the ledger at {ledger_path}. "
                    f"Rules version {data['rules_version']}.", "",
             f"  {'':<{width}}  {column:<{cw}}  {head}".rstrip()]
    for n, c in zip(nums, this):
        row = f"  {n['label']:<{width}}  {c:<{cw}}"
        if base:
            row += f"  {_cell(n, 'baseline', 'baseline_n', cur)}"
        lines.append(row.rstrip())
    lines.append("")
    lines += [f"  {n['label']}: not measured. {n['note']}" for n in nums if n["value"] is None]
    if not base:
        lines.append("  No baseline yet. Run mand baseline to compare against your history.")
    lines += outcome_lines(data.get("outcomes"))
    return "\n".join(lines).rstrip("\n") + "\n"


def cmd_headline(args) -> int:
    from mandately.cli import local
    now = datetime.now(timezone.utc)
    if args.since:
        since, until = _when(args.since), _when(args.until) if args.until else now
        label, column = f"{_day(since)} to {_day(until)}", "this period"
    else:
        (since, until, label), column = _week(args.week, args.last, now), "this week"
    root = _root(args)
    policy, _ = _rules(args, root)
    ledger, state = _ledger_or_stop(args, root)
    data = headline_data(policy, ledger, since, until, _baseline(state), now)
    _out(json.dumps(data, indent=2, sort_keys=True) if args.json
         else headline_text(data, label, local.ledger_name(state), column))
    return 0


# --- health ------------------------------------------------------------------------------------------------------
def health_data(policy, ledger, now: datetime, hours: int, jobs=None, register=None) -> dict:
    from mandately.core import health, idle, mainline
    found = health.check(policy, ledger, now, now - timedelta(hours=hours), jobs=jobs, register=register)
    return {"at": now.isoformat(), "since": (now - timedelta(hours=hours)).isoformat(), "hours": hours,
            "nothing": not found,
            # the minutes each repository's main had a required check not green in the window (the standup's read)
            "main_red_min": mainline.red_minutes(ledger, now - timedelta(hours=hours), now),
            # the minutes each agent was idle with work today, and held by what a person set (core.idle `record`)
            "idle_min": idle.minutes(ledger, now.date().isoformat()),
            "findings": [{"kind": f.kind, "count": f.count, "units": f.units,
                          "at": f.at.isoformat() if f.at else None, "line": health_line(f, now, hours)}
                         for f in found]}


def with_rows(data: dict, ledger) -> dict:
    """`data` with what the watch keeps of its findings on the ledger (core.health `keep`): `open`, each open finding
    row, and on each finding with open rows `ledger`, how many are in each state and when the oldest spell began."""
    from mandately.core import health
    data["open"] = [{"kind": r.data.get("kind"), "subject": r.data.get("subject"), "state": r.state,
                     "first_seen": r.opened.isoformat(), "last_seen": health.last_seen(r, ledger).isoformat(),
                     "since": r.data.get("since") or r.opened.isoformat(), "attempts": r.data.get("attempts", 0)}
                    for r in health.standing(ledger)]
    for f in data["findings"]:
        mine = [o for o in data["open"] if o["kind"] == f["kind"]]
        if mine:
            f["ledger"] = {"states": {s: n for s in health.STATES if (n := sum(o["state"] == s for o in mine))},
                           "since": min(o["since"] for o in mine)}
    return data


def _on_ledger(kept: dict, now: datetime) -> str:
    """A finding's line of what the ledger keeps of it: its rows' states, and since when."""
    since = datetime.fromisoformat(kept["since"])
    states = kept["states"]
    when = f"{_at(since)}, {_ago(since, now)} ago"
    if sum(states.values()) == 1:
        return f"  On the ledger: {next(iter(states))} since {when}."
    return f"  On the ledger: {', '.join(f'{n} {s}' for s, n in states.items())}, the oldest since {when}."


def health_text(data: dict, ledger_path: Path | str) -> str:
    now = datetime.fromisoformat(data["at"])
    lines = [line for f in data["findings"]
             for line in [f["line"], *([_on_ledger(f["ledger"], now)] if f.get("ledger") else [])]] or [HEALTH_CLEAR]
    lines += idle_lines(data.get("idle_min") or {})
    lines += ["", f"Read at {_at(datetime.fromisoformat(data['at']))} from the ledger at {ledger_path}. Runs, "
                  f"refusals and asks: the last {_n(data['hours'], 'hour', 'hours')}."]
    return "\n".join(lines) + "\n"


def idle_lines(day: dict) -> list[str]:
    """The day's minutes idle with work, and held by what a person set or a limit (core.idle `minutes`), by agent."""
    from mandately.core.idle import SAID
    idle = [f"{a['role']} {_n(round(a['idle']), 'minute', 'minutes')}" for a in day.values() if round(a["idle"])]
    held = [f"{a['role']} {_n(round(m), 'minute', 'minutes')} by {SAID[r]}" for a in day.values()
            for r, m in sorted(a["held"].items()) if round(m)]
    return ["", *([f"Idle with work waiting today (UTC): {', '.join(idle)}."] if idle else []),
            *([f"Idle and held by what a person set or a limit today (UTC): {'; '.join(held)}."] if held else [])] \
        if idle or held else []


def idle_rows(ledger) -> list[dict]:
    """The `measures` rows of the minutes idle with work (core.idle `record`): one per day and agent (`idle.<agent>`),
    and one per day, agent and reason a person set or a limit (`idle.<agent>.<reason>`), in minutes."""
    from mandately.core import idle
    rows = []
    for day in idle.days(ledger):
        since = datetime.fromisoformat(f"{day}T00:00:00+00:00")

        def row(key: str, label: str, value: float) -> dict:
            return {"period": "day", "since": since, "until": since + timedelta(days=1), "key": key, "label": label,
                    "value": value, "unit": "min", "n": None, "note": None}
        for agent, a in sorted(idle.minutes(ledger, day).items()):
            rows.append(row(f"idle.{agent}", f"Minutes idle with work waiting, {a['role']}", a["idle"]))
            rows += [row(f"idle.{agent}.{r}", f"Minutes held by {idle.SAID[r]}, {a['role']}", m)
                     for r, m in sorted(a["held"].items())]
    return rows


def cmd_health(args) -> int:
    from mandately.cli import local
    now = datetime.now(timezone.utc)
    root = _root(args)
    policy, rules = _rules(args, root)
    if args.push:
        return push(args, root, policy, rules, now)
    ledger, state = _ledger_or_stop(args, root)
    led = core_reads.once(ledger)
    jobs, register = core_schedule.jobs_watched(rules), core_roles.team_roles(rules)
    data = with_rows(health_data(policy, led, now, args.hours, jobs, register), led)
    _out(json.dumps(data, indent=2, sort_keys=True) if args.json
         else health_text(data, local.ledger_name(state)))
    return 0


def push(args, root: Path, policy, rules: Path, now: datetime) -> int:
    """`mand health --push`: the pass outside the watch (STK-3094). It pushes what needs a person now to the team chat
    connections.yml's `notify` names (core.notify), with the schedule's jobs. A stopped watch cannot say so itself, so
    this pass, run by the schedule as a job of its own (`notices`), says it, as the control plane's tools/clock_watch.py
    runs outside the clock it watches. It pushes on the watch's terms, asked of the watch's own gate (core.writing
    `outside`): every write of the board on, outside the watch week and the wait for `adopt`, and the chat's own
    `writes`. The marks are the watch's, so each notice goes once, whichever pass sees it
    first. A push the chat did not take is tried again on the next pass and shows on `mand health`; it exits 0. A
    mistake in the `notify` section, or a webhook address missing on this machine, stops it with the file and the key
    or the variable, and exits 1.

    When the ledger itself does not answer, nothing can be read or kept there, so this pass says that one thing itself
    (`ledger_down`, STK-3484), as tools/clock_watch.py told a ledger bridge that did not answer: a `watch.silent`
    notice, by the rules, once per outage, kept in a file of the state folder until the ledger answers again."""
    from mandately.cli import local
    from mandately.core import control, notify, writing
    conns = local.load_connections(rules)
    chats, conf = local.connect_notify(conns)
    if not chats:
        _out("No team chat in your rules, so nothing is pushed. Add a `notify:` section to connections.yml to "
             "push to Slack or Google Chat.")
        return 0
    if not local.has_ledger(_state(args, root)):
        _out("No ledger yet, so nothing is pushed. Run mand watch first.")
        return 0
    names = ", ".join(c.name for c in chats)
    memo = _state(args, root) / LEDGER_DOWN
    try:
        ledger, _ = _ledger(args, root)
        gate = writing.outside(policy, local.board_writes(conns), control.levers(control.issue_of(
            (conns.get("board") or {}).get("control"), ledger), ledger), ledger, local.board_adopt(conns))
        on = gate.may("other")                  # the watch's own gate for its notices (core/watch.py `every`)
        res = notify.run(chats, conf, policy, ledger, now, on, core_schedule.jobs_watched(rules) or ())
    except CliError:
        raise
    except Exception as e:  # noqa: BLE001 - the store does not answer: the one thing this pass can still tell
        return ledger_down(chats, conf, policy, memo, e, now, local.board_writes(conns).all)
    memo.unlink(missing_ok=True)                # the ledger answers: the next outage is told again
    if args.json:
        _out(json.dumps({"at": now.isoformat(), "chats": [c.name for c in chats], "on": on,
                         "pushed": res.pushed, "held": res.held, "failed": res.failed}, indent=2, sort_keys=True))
    elif not all(c.writes is True for c in chats):
        _out(f"Nothing pushed to {names}: its `writes` in connections.yml is off.")
    elif not on:
        _out(f"Nothing pushed to {names}, as in the watch's pass: {gate.verdict('other')[1]}.")
    else:
        _out(f"{now:%H:%M} pushed {_n(len(res.pushed), 'notice', 'notices')} to {names}, held {len(res.held)}.")
    if not args.json:
        for line in res.failed:
            _err(f"{now:%H:%M} {line.rstrip('.')}. Tried again on the next pass.")
    return 0


LEDGER_DOWN = "ledger-down.json"        # in the state folder: the outage `ledger_down` told, until the ledger answers


def ledger_down(chats, conf, policy, memo: Path, err: Exception, now: datetime, on: bool) -> int:
    """Tell the team chat that the ledger does not answer, by the rules (a `watch.silent` notice), once per outage: the
    file `memo` keeps when it was told and by which rule, and a rule's `every_h` tells it again after that long. With
    the board's writes off, or in quiet hours, nothing is pushed. Exits 1: the pass could not do its work."""
    from mandately.adapters.base import Notice
    from mandately.core import notify
    _err(f"{now:%H:%M} The ledger does not answer ({str(err).splitlines()[0][:200] if str(err) else type(err).__name__}).")
    n = Notice(key="watch.silent:ledger", kind="watch.silent", at=now,
               text="The ledger does not answer, so the watch records nothing and no notice is kept. Check the "
                    "ledger's database, then that `mand watch` passes again.")
    rule = notify.decide(n, conf.rules, conf.other_every_h)
    try:
        told = json.loads(memo.read_text())
        last = datetime.fromisoformat(told["at"])
    except (OSError, ValueError, KeyError, TypeError):
        last = None
    again = last is not None and rule.every_h and now - last >= timedelta(hours=rule.every_h)
    if not on or rule.route != "push" or (last is not None and not again) or \
            (rule.quiet and notify.quiet_now(conf, policy, now) is not None):
        return 1
    pushed = False
    for chat in chats:
        try:
            chat.push(n)
            pushed = True
        except Exception as e:  # noqa: BLE001 - tried again on the next pass
            _err(f"{now:%H:%M} notify {chat.name}: {e}. Tried again on the next pass.")
    if pushed:
        memo.parent.mkdir(parents=True, exist_ok=True)
        memo.write_text(json.dumps({"at": now.isoformat(), "rule": rule.id}))
    return 1


# --- quality and escapes, learning, scripts' value in mand report (STK-2979) ------------------------------------------
def reports_data(policy, ledger, since: datetime, until: datetime, previous: tuple | None,
                 baseline: tuple | None) -> dict:
    """Each of the three reports (REPORTS) for the window, the one before it (`previous`, None: nothing recorded
    there) and the baseline's window (None: no baseline), from `core.metrics` alone."""
    from mandately.core import metrics
    out = {}
    for name, _ in REPORTS:
        count = getattr(metrics, name)
        out[name] = {"this": count(policy, ledger, since, until),
                     "previous": count(policy, ledger, *previous) if previous else None,
                     "baseline": count(policy, ledger, *baseline) if baseline else None}
    return out


def _count(v) -> str:
    return f"{v:,}" if isinstance(v, int) else f"{v:g}"


def report_cell(key: str, got: dict | None) -> str:
    """One number of a report as a person reads it, with the count behind it."""
    from mandately.core import metrics
    if got is None:
        return "not measured"
    name, k = key.split(".", 1)
    n_key = dict({"escapes": metrics.ESCAPE_KEYS, "learning": metrics.LEARNING_KEYS,
                  "scripts": metrics.SCRIPT_KEYS}[name])[k]
    v, n = got[k], got[n_key] if n_key else None
    if v is None:
        return "not measured"
    if k.endswith(("_rate", "_share")):
        part = got["escaped"] if k == "escape_rate" else got["script_moves"]
        return f"{round(v * 100)}% ({part} of {n})"
    if k == "escaped" or k.endswith("_after_runs"):
        return f"{v} of {n}"
    if k.endswith("_median"):
        return f"{_count(v)} ({_count(n)})"
    return _count(v)


def _merge_word(verdict: str) -> str:
    return RULE_LABELS.get(f"rules.{verdict}", verdict).lower()


def _escape_notes(e: dict) -> list[str]:
    lines = []
    if e["changes"]:
        found = [f"{_unit(c['row'])} (" + ", ".join(
            "reverted" if f["by"] == "reverted" else f"{_unit(f['issue'])} reopened" for f in c["found"]) + ")"
            for c in e["changes"]]
        lines.append(f"  Came back: {_units(found)}.")
    for title, part in (("By class", "by_class"), ("By repository, else board project", "by_craft")):
        if e[part]:
            lines.append(f"  {title}: " + ", ".join(f"{k} {v['escaped']} of {v['merged']}"
                                                   for k, v in e[part].items()) + ".")
    if e["by_gate"]:
        lines.append("  By what your rules said at the merge: " + ", ".join(
            f"{_merge_word(k)} {v['escaped']} of {v['merged']}" for k, v in e["by_gate"].items()) + ".")
    if e["incidents"]:
        lines.append("  Incidents stand beside the changes. The ledger links no alert to the change behind it.")
    return lines


def _learning_notes(e: dict) -> list[str]:
    lines = []
    if e["versions"]:
        lines.append("  New versions of your rules: " + _units(
            [f"{v['version']} on {_day(datetime.fromisoformat(v['at']))}" for v in e["versions"]]) + ".")
    for title, part in (("Skills changed", "skills"), ("Agents changed", "agents")):
        if e[part]:
            lines.append(f"  {title}: " + _units([c["name"] + (" (after a run)" if c["after_a_run"] else "")
                                                   for c in e[part]]) + ".")
    return lines


def _script_notes(e: dict) -> list[str]:
    lines = []
    for part, p in e["by_script"].items():
        moves = f"  {part}: {_n(p['moves'], 'move', 'moves')} on {_n(p['units'], 'unit', 'units')}"
        if p["tokens_avoided"] is None:
            lines.append(f"{moves}. No agent run with token usage in this period to compare it with.")
        else:
            whose = "any agent" if p["equivalent"] == "any agent" else f"the agent {p['equivalent']}"
            lines.append(f"{moves}, in place of {_n(p['units'], 'run', 'runs')} of {whose} at "
                         f"{p['run_tokens_median']:,} tokens each: {p['tokens_avoided']:,} tokens avoided.")
    return lines


def report_lines(data: dict, width: int) -> list[str]:
    """The three reports' lines for `mand report`: each number this window, the one before and the baseline's, then
    what lies behind this window's."""
    from mandately.core import metrics
    reports = data.get("reports")
    if not reports:
        return []
    has_p, base = bool(data.get("previous")), bool(data.get("baseline"))
    keys = {"escapes": metrics.ESCAPE_KEYS, "learning": metrics.LEARNING_KEYS, "scripts": metrics.SCRIPT_KEYS}
    notes = {"escapes": _escape_notes, "learning": _learning_notes, "scripts": _script_notes}
    width = max(width, *(len(label_of(f"{name}.{k}")) for name, ks in keys.items() for k, _ in ks))
    lines = []
    for name, title in REPORTS:
        r = reports[name]
        lines += ["", title]
        for k, _ in keys[name]:
            key = f"{name}.{k}"
            row = f"  {label_of(key):<{width}}  {report_cell(key, r['this']):>13}"
            if has_p:
                row += f"  {report_cell(key, r['previous']):>13}"
            if base:
                row += f"  {report_cell(key, r['baseline'])}"
            lines.append(row.rstrip())
        lines += notes[name](r["this"])
    return lines


# --- the outcome layer's lines -----------------------------------------------------------------------------------
def _pct(v: float | None) -> str:
    return "not measured" if v is None else f"{round(v * 100)}%"


def _money(v: float, currency: str) -> str:
    return f"{v:,.2f} {currency}".strip()


def _not_measured(why: str) -> str:
    return "Not measured: " + (why[0].lower() + why[1:] if why[:1].isupper() and why[1:2].islower() else why)


def _window_words(line: dict) -> str:
    """A window as a person reads it: 16 to 22 November 2026, 30 November to 6 December 2026."""
    since, until = datetime.fromisoformat(line["since"]), datetime.fromisoformat(line["until"])
    end = until - timedelta(microseconds=1)
    if since.date() == end.date():
        return _day(since)
    if since.year != end.year:
        return f"{_day(since)} to {_day(end)}"
    first = f"{since.day}" if since.month == end.month else f"{since.day} {since:%B}"
    return f"{first} to {_day(end)}"


def _unpriced(v: dict) -> list[str]:
    n = v["unpriced_runs"]
    return [f"  {_n(n, 'run has', 'runs have')} no price, so the cost is a lower bound."] if n else []


def _outcome_line(line: dict, week: bool) -> list[str]:
    """One line of core.outcomes as a person reads it: the line, what lies behind it, then its window and source."""
    from mandately.core.playbooks import KINDS
    label, v = line["label"], line["value"]
    window = f"{_window_words(line)}, from {line['source']}."
    if line["key"] == "outcome_items":
        window = (f"As of {_at(datetime.fromisoformat(line['as_of']))}, the list's changes "
                  f"{_window_words(line)}, from {line['source']}.")
    if v is None:
        return [f"{label}. {_not_measured(line['not_measured'])}", f"  {window}"]
    out: list[str] = []
    key = line["key"]
    if key == "outcome_items":
        c = v["counts"]
        unserved = f", {c['not served']} not served" if c["not served"] else ""
        out.append(f"{label}: {c['true']} true, {c['in work']} in work, {c['waiting']} waiting, {c['dropped']} "
                   f"dropped{unserved}.")
        out += [f"  Waiting: \"{w['item']}\", {w['issue']} on {w['on']}." for w in v["waits"]]
        if v["changes"]:
            out.append(f"  Changes to the list: {len(v['changes'])}.")
        for ch in v["changes"]:
            when = _day(datetime.fromisoformat(ch["at"]))
            whose = f"{ch['by']}'s word" if ch["by"] else "no person's word on the record"
            what = "agreed" if ch["rule"] == "outcomes.agreed" else "changed on the board"
            out.append(f"    {ch['request']}, {when}: {what}, {whose}.")
    elif key == "serves":
        cur, cost = v["currency"], v["cost"]
        out.append(f"{label}: {_pct(v['share'])} of run cost.")
        parts = [f"outcome items {_money(cost['outcome'], cur)}", f"standing rows {_money(cost['standing'], cur)}",
                 f"neither {_money(cost['neither'], cur)}"]
        if cost["no issue"]:
            parts.append(f"runs with no issue {_money(cost['no issue'], cur)}")
        out.append(f"  {_n(v['runs'], 'run', 'runs')}: " + ", ".join(parts) + ".")
        out += _unpriced(v)
    elif key == "mix":
        sh = v["share"]
        intent = line.get("intent") or {}
        said = ", ".join(f"{k} {round(intent[k])}%" for k in KINDS if k in intent)
        out.append(f"{label}: feature {_pct(sh['feature'])}, defect {_pct(sh['defect'])}, risk {_pct(sh['risk'])}, "
                   f"debt {_pct(sh['debt'])}, not typed {_pct(sh['not typed'])}. "
                   f"Intent: {said or 'not set'}.")
        out += _unpriced(v)
    elif key == "person_minutes":
        sh = v["share"]
        out.append(f"{label}: feature {_pct(sh['feature'])}, defect {_pct(sh['defect'])}, risk {_pct(sh['risk'])}, "
                   f"debt {_pct(sh['debt'])}, not typed {_pct(sh['not typed'])}.")
        acts = _n(v["acts"], "answer, step or review", "answers, steps and reviews")
        out.append(f"  {v['total']:g} min in all, over {acts}.")
    elif key == "retyped":
        out.append(f"Re-typed {'this week' if week else 'this period'}: {v['count']}.")
        for i in v["issues"][:5]:
            out.append(f"  {i['issue']}, {_n(len(i['changes']), 'change', 'changes')}:")
            out += [f"    {_at(datetime.fromisoformat(c['at']))}: {c['reason']}" for c in i["changes"]]
    elif key == "past_pass":
        out.append(f"{label}: {v['count']}." + (f" ({_units(v['issues'])})" if v["issues"] else ""))
        out.append(f"  Waits with no owner or no expected pass: {v['others']}." +
                   (f" ({_units(v['other_issues'])})" if v["other_issues"] else ""))
        if v["without_lapse"]:
            n = v["without_lapse"]
            out.append(f"  {_n(n, 'finding was', 'findings were')} recorded before findings kept how their wait "
                       f"lapsed, so {'it is' if n == 1 else 'they are'} left out.")
    elif key == "cancels":
        out.append(f"{label}: {v['count']}." + (f" ({_units(v['issues'])})" if v["issues"] else "") +
                   f" With no reason: not measured. {line['note']}")
    elif key == "held_builds":
        by = v["by_wait"]
        out.append(f"{label}: {v['count']}.")
        if v["count"]:
            out.append(f"  On a rollout {by['rollout']}, on an outside party {by['outside party']}, "
                       f"{v['hours']:g} h in all.")
        on = {"rollout": "a rollout", "outside party": "an outside party"}
        out += [f"  {b['issue']}, on {' and '.join(on[w] for w in b['waits'])}, "
                f"{b['hours']:g} h{'' if b['closed'] else ', still waiting'}." for b in v["builds"][:5]]
        if v["without_wait"]:
            n = v["without_wait"]
            out.append(f"  {_n(n, 'finding was', 'findings were')} recorded before findings kept their wait, so "
                       f"{'it is' if n == 1 else 'they are'} left out.")
    elif key == "asks":
        given = _pct(v["share"]) if v["share"] is not None else "not measured"
        out.append(f"{label}: {v['asks']}, answered in {v['minutes_median']:g} min (median). Given unchanged: {given}.")
        out += [f"  {p}: {e['asks']}, answered in {e['minutes_median']:g} min (median)."
                for p, e in v["people"].items()]
        for word, e in v["exits"].items():
            out.append(f"  For `{word}`: given unchanged {_pct(e['share'])} ({e['unchanged']} of {e['with_default']})."
                       if e["share"] is not None else
                       f"  For `{word}`: given unchanged: not measured. {e['not_measured']}")
    elif key == "appetite":
        past = [r["request"] for r in v["requests"] if r["past"]]
        out.append(f"{label}: {v['count']}." + (f" ({_units(past)})" if past else ""))
        for r in v["requests"][:5]:
            runs = ", ".join(f"{p} {n} of {r['appetite'][p]}" for p, n in r["runs"].items())
            out.append(f"  {r['request']}, {r['playbook']}: agent runs {runs}.")
        now = [f"{i['issue']} in {i['phase']}" if i["phase"] else f"{i['issue']} closed" if i["closed"]
               else f"{i['issue']} with every phase done" for i in v["issues"]]
        out.append(f"  Where their issues are now: {_units(now)}.")
    elif key == "rework":
        by = ", ".join(f"{b} {n}" for b, n in v["by_playbook"].items())
        out.append(f"{label}: {by or 'none'}." + (f" ({_units(v['issues'])})" if v["issues"] else ""))
    elif key == "shifts":
        out.append(f"{label}: {v['count']}, {v['hours']:g} h in all.")
        for sh in v["shifts"]:
            moved = ", ".join(f"{k} {n}" for k, n in sh["by_kind"].items())
            out.append(f"  `{sh['trigger']}` raised at {_at(datetime.fromisoformat(sh['raised']))}, {sh['hours']:g} h"
                       f"{'' if sh['ended'] else ', still standing'}. Kept moving: "
                       f"{_n(sh['kept_moving'], 'issue', 'issues')}{f' ({moved})' if moved else ''}.")
    return out + [f"  {window}"]


def outcome_lines(data: dict | None) -> list[str]:
    """core.outcomes' lines as `mand report` and `mand headline` both print them: the shifts for every project, then
    each project's lines. One formatter, so the two read the same."""
    if not data:
        return []
    since, until = datetime.fromisoformat(data["since"]), datetime.fromisoformat(data["until"])
    week = until - since == timedelta(days=7)
    lines = ["", "By the outcome layer's rules", "  Every project"]
    lines += [f"    {x}" for x in _outcome_line(data["shifts"], week)]
    for s in data["scopes"]:
        name = s["project"] or "Issues with no project"
        lines.append(f"  {name}{', with an outcome list' if s['outcome_list'] else ''}")
        for line in s["lines"]:
            lines += [f"    {x}" for x in _outcome_line(line, week)]
    return lines


# --- dashboards --------------------------------------------------------------------------------------------------
def label_of(key: str) -> str:
    from mandately.core import metrics
    labels = {**dict(metrics.MEASURES), **{f"delivery.{k}": lab for k, lab, _ in DELIVERY}, **RULE_LABELS,
              **REPORT_LABELS, "flow.wip_at_end": "Work in progress at the end"}
    if key.startswith("flow.time_in_state."):
        return f"Time in {key.removeprefix('flow.time_in_state.').replace('_', ' ')}, median hours"
    if key.startswith("escapes.class."):
        klass = key.removeprefix("escapes.class.")
        return f"Came back, {klass if klass == metrics.NO_CLASS else 'class ' + klass}"
    if key.startswith("escapes.craft."):
        return f"Came back, {key.removeprefix('escapes.craft.')}"
    if key.startswith("scripts.part."):
        return f"Moves by the {key.removeprefix('scripts.part.')} script"
    return labels[key]


def unit_of(key: str, currency: str) -> str:
    """What a number is in: hours, the rules' currency, a share (0 to 1), or nothing for a count."""
    if key.endswith("_h") or key.startswith(("oversight_hours", "flow.time_in_state.")):
        return "h"
    if key.startswith("cost"):
        return currency
    return "share" if key.endswith(("_share", "_rate")) else ""


def store_rows(policy, ledger, since: datetime, now: datetime, base: dict | None) -> list[dict]:
    """The `measures` rows: `core.metrics.table` for every day and week from `since` to `now`, and for the baseline's
    window, each with its label and why it is missing. The baseline's own numbers are the ones it recorded."""
    from mandately import baseline
    from mandately.core import metrics
    rows = [*metrics.table(policy, ledger, since, now, "day"), *metrics.table(policy, ledger, since, now, "week")]
    bw = _window(base)
    if bw:
        recorded = dict(metrics.MEASURES)
        for r in metrics.table(policy, ledger, *bw, "window"):
            if r["key"] in recorded:
                counted = metrics.COUNTED_BY.get(r["key"])
                r["value"], r["n"] = base.get(r["key"]), base.get(counted) if counted else None
            rows.append({**r, "period": "baseline"})
    windows: dict = {}
    for r in rows:
        windows.setdefault((r["period"], r["since"]), {})[r["key"]] = r["value"]
    measured = dict(metrics.MEASURES)
    for r in rows:
        r["label"], r["unit"] = label_of(r["key"]), unit_of(r["key"], policy.currency)
        if r["value"] is None and r["period"] == "baseline" and ((base or {}).get("unknown") or {}).get(r["key"]):
            r["note"] = base["unknown"][r["key"]]     # the reason the baseline gave when it was measured
        elif r["value"] is None:
            r["note"] = metrics.why_missing(r["key"], windows[(r["period"], r["since"])]) if r["key"] in measured \
                else baseline.NOTHING_IN_WINDOW
        else:
            r["note"] = None
    return rows


LAG_LABELS = {"board": "Board change to the ledger", "git": "Git change to the ledger"}   # by core.passes `SOURCES`


def schedule_rows(ledger, jobs, now: datetime) -> list[dict]:
    """The `measures` rows the Health page draws the schedule from (STK-3484): each job's last run, as `mand schedule
    --list` says it (period `job`: `value` its exit code, `n` how many runs in a row were not done, `note` the run in
    words with what it printed last), and each kept hour of the watch's passes (period `hour`, core.passes `hours`):
    the average and the longest pass in seconds, how many were longer than the cadence, and each step's average; and
    the passes' median and 95th percentile and each source's seconds from a change to its record (STK-4785), each the
    upper bound of its bin in core.passes `EDGES`, with how many it counted, left out past the last bound.
    Formatting only: the runs are core.queue's marks and the hours core.passes'."""
    from mandately.cli import schedule as schedule_cli
    from mandately.core import passes, queue
    rows = []
    runs, joined = queue.runs(ledger), queue.first_seen(ledger)
    for j in jobs or ():
        if not j.runnable:
            continue
        run = runs.get(j.name)
        since = run.due if run else joined.get(j.name, now)
        rows.append({"period": "job", "since": since, "until": (run.finished or run.started) if run else now,
                     "key": f"job.{j.name}", "label": j.name, "value": run.exit if run else None, "unit": "",
                     "n": run.streak if run else 0, "note": (lambda t: t[:1].upper() + t[1:] + ".")(schedule_cli._last(run))})
    for hour, h in passes.hours(ledger).items():
        since = datetime.fromisoformat(f"{hour}:00:00+00:00")
        n = int(h.get("passes") or 0)
        if not n:
            continue

        def row(key: str, label: str, value: float, count: int = n) -> dict:
            return {"period": "hour", "since": since, "until": since + timedelta(hours=1), "key": key, "label": label,
                    "value": round(value, 3), "unit": "", "n": count, "note": None}
        rows += [row("pass.seconds", "Average pass", float(h.get("seconds") or 0) / n),
                 row("pass.longest", "Longest pass", float(h.get("longest") or 0)),
                 row("pass.over", "Passes longer than the cadence", float(h.get("over") or 0))]
        for key, label, counts in [("pass", "Pass", h.get("took")),     # at most, by core.passes `EDGES` (STK-4785)
                                   *[(f"lag.{s}", LAG_LABELS[s], (h.get("lag") or {}).get(s)) for s in passes.SOURCES]]:
            got = passes.spread(counts)
            rows += [row(f"{key}.{q}", f"{label}, {words}", got[q], got["n"]) for q, words in
                     (("median", "median"), ("p95", "95th percentile")) if got[q] is not None]
        rows += [row(f"pass.step.{step}", step, secs / ran, ran)
                 for step, (ran, secs, _) in sorted((h.get("steps") or {}).items()) if ran]
    return rows


def write_rows(policy, ledger, rules: Path, since: datetime, now: datetime, base: dict | None,
               hours: int) -> tuple[list[dict], list[dict]]:
    """The `measures` and `health` rows of one write, from one read of the ledger: `core.reads` `Shared`, as one pass
    of the watch reads it, so every day, week and health line reads the same snapshot and what the reports derive from
    it is made once, where each read the store whole before (STK-4414). It changes no row it reads, so it takes them
    uncopied, as a screen does."""
    led, jobs = core_reads.once(ledger), core_schedule.jobs_watched(rules)
    measures = store_rows(policy, led, since, now, base) + schedule_rows(led, jobs, now) + idle_rows(led)
    return measures, health_rows(health_data(policy, led, now, hours, jobs, core_roles.team_roles(rules)))


def health_rows(data: dict) -> list[dict]:
    """The `health` rows: the lines `mand health` prints, in its order; one `clear` line when nothing needs you."""
    found = data["findings"] or [{"kind": "clear", "count": 0, "line": HEALTH_CLEAR}]
    return [{"position": i, "kind": f["kind"], "line": f["line"], "count": f["count"]} for i, f in enumerate(found, 1)]


def write_store(db, measures: list[dict], health: list[dict], derived_at: datetime, rules_version: str,
                mark: str = "%s", grant: bool = True) -> None:
    """Write the rows into the store `db` (a DB-API connection; Postgres with psycopg, `mark` its placeholder) in one
    transaction: each day, week or hour written replaces that period's rows, the baseline's rows and the jobs' last
    runs are replaced whole (one baseline, even after `mand baseline` moves its window), and the health lines replace
    the last ones. Nothing is
    deleted besides: a day or week not written again keeps its rows."""
    stamp = (lambda d: d) if mark == "%s" else (lambda d: d.isoformat())    # SQLite keeps times as text
    q = (lambda sql: sql) if mark == "%s" else (lambda sql: sql.replace("%s", mark))
    cur = db.cursor()
    try:
        for stmt in STORE_SCHEMA:
            cur.execute(stmt)
        cur.execute("DELETE FROM measures WHERE period IN ('baseline', 'job')")    # replaced whole, each write
        for period, since in sorted({(r["period"], r["since"]) for r in measures if r["period"] != "baseline"}):
            cur.execute(q("DELETE FROM measures WHERE period = %s AND since = %s"), (period, stamp(since)))
        cur.executemany(q("INSERT INTO measures (period, since, until, key, label, value, unit, n, note, derived_at, "
                          "rules_version) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"),
                        [(r["period"], stamp(r["since"]), stamp(r["until"]), r["key"], r["label"],
                          None if r["value"] is None else float(r["value"]), r["unit"], r["n"], r["note"],
                          stamp(derived_at), rules_version) for r in measures])
        cur.execute("DELETE FROM health")
        cur.executemany(q("INSERT INTO health (position, kind, line, count, derived_at) VALUES (%s, %s, %s, %s, %s)"),
                        [(h["position"], h["kind"], h["line"], h["count"], stamp(derived_at)) for h in health])
        if grant:
            cur.execute(GRANT)
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _connect():
    dsn = os.environ.get("MANDATELY_DATABASE_URL")
    if not dsn:
        raise CliError("MANDATELY_DATABASE_URL is empty. Set it to the Postgres database your dashboards read, "
                       "like postgresql://mandately:<password>@postgres:5432/mandately.", 2)
    try:
        import psycopg
    except ImportError as e:
        raise CliError("Writing the dashboards' numbers needs psycopg. To install it, run "
                       "pip install 'mandately[postgres]'.", 2) from e
    try:
        return psycopg.connect(dsn)
    except psycopg.Error as e:
        raise CliError(f"Could not open the dashboards' database ({e}). Check MANDATELY_DATABASE_URL and "
                       "that Postgres is up.") from e


def cmd_dashboards(args) -> int:
    from mandately.cli import local
    from mandately.core import reads
    # The schedule's job on a machine that names no database does nothing, and is no failed job (STK-3366); the loop
    # still stops on it below, as does a database named but out of reach.
    if args.once and not os.environ.get("MANDATELY_DATABASE_URL"):
        _out("Nothing was written: MANDATELY_DATABASE_URL names no database. Your stack's dashboards service "
             "writes your dashboards.")
        return 0
    root = _root(args)
    first = True
    pace = _Pace("dashboards", keep=not args.once)     # schedule.yml's dashboards cadence, each write (STK-3366)
    while True:
        now = datetime.now(timezone.utc)
        began = time.monotonic()                        # the next write starts one cadence after this one started
        try:
            state = _state(args, root)
            rules = local.rules_dir(root, args.unmerged, local.private(state / "dashboards" / "rules"),
                                    warn=_fetch_warning)
            pace.read(rules)
            _team_pages(root, args.unmerged, now)
            policy = local.load_rules(rules)
            ledger, _ = _ledger_or_stop(args, root)
            try:        # opened for each pass and closed after it: a Postgres ledger holds no connection between
                since = _when(args.since) if args.since else now - timedelta(days=args.days)
                measures, health = write_rows(policy, ledger, rules, since, now, _baseline(state), args.hours)
                db = _connect()
                try:
                    write_store(db, measures, health, now, policy.version[:8])
                finally:
                    db.close()
                ledger.set_mark(reads.DASHBOARDS, json.dumps({"at": now.isoformat(), "numbers": len(measures),
                                                              "health": len(health)}, sort_keys=True))
            finally:
                ledger.db.close()
            local.write_private(state / STAMP, json.dumps({"at": now.isoformat(), "rows": len(measures)}) + "\n")
            periods = {p: len({r["since"] for r in measures if r["period"] == p}) for p in ("day", "week")}
            _out(f"{now:%H:%M} wrote {len(measures)} numbers for {_n(periods['day'], 'day', 'days')} and "
                 f"{_n(periods['week'], 'week', 'weeks')}, and {_n(len(health), 'health line', 'health lines')}.")
        except CliError as e:
            if first or args.once:
                raise
            _err(f"{now:%H:%M} {e} Trying again at the next write ({pace.cadence}).")
        except Exception as e:  # noqa: BLE001 - a failed write must not stop the dashboards' refresh for good
            if args.once:
                raise CliError(f"The write failed: {e}") from e
            _err(f"{now:%H:%M} The write failed ({e}). Trying again at the next write ({pace.cadence}).")
        first = False
        if args.once:
            return 0
        try:
            left = pace.left(time.monotonic() - began)
            if left > 0:
                time.sleep(left)
        except KeyboardInterrupt:
            _out("\nStopped. The dashboards keep the numbers written so far.")
            return 0


def _team_pages(root: Path, unmerged: bool, now: datetime) -> None:
    """The team's own pages for the stack's Grafana, from the rules just fetched (cli/grafana.py, STK-3042 B54): in the
    stack's dashboards service only, and never a reason to skip the numbers."""
    from mandately.cli import grafana
    try:
        got = grafana.pass_pages(root, None if unmerged else grafana.main_ref(root))
    except Exception as e:  # noqa: BLE001 - the numbers are written all the same
        _err(f"{now:%H:%M} Your Grafana pages were not written ({str(e).rstrip('.')}). Tried again next pass.")
        return
    if got is not None:
        _out(f"{now:%H:%M} {grafana.said(got)}")
        for line in got.refused:
            _err(f"{now:%H:%M} {line}")


COMMANDS = {"headline": cmd_headline, "health": cmd_health, "dashboards": cmd_dashboards}
