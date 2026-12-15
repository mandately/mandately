# SPDX-License-Identifier: BUSL-1.1
"""Each incident as Work > Incidents lists it (STK-5028, from cli/incidents.py, which draws them): the open ones, the
most severe first (`opened`, `_rank` over SEVERITIES), each from an alert (`incident`: what to say of it now, its fix,
untriaged or its quiet passes; its path through lifecycle.yml `incident.states`; who holds it; its source), a red main
(`red_main`) or an issue a person filed under the `incident` playbook (`filed`); a closed one with how long it was open
and its fix (`ended`); the changes and issues that name each as their fix (`_fixes`); the shift that stands on the
control issue (`standing`); the change fail rate this week (`fail_rate`); and the alerts sources (`sources`). Each row
names the rule that decides it, with its file (`rule`, UI31).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from mandately.core import control, incidents, mainline, metrics, playbooks, selection, shift
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import INCIDENT_STATES, PolicySet
from mandately.core.stands import rule

# The severities as alerts and main.incident give them, most severe first (Sentry's levels `fatal` to `debug`,
# adapters/sentry.py); any other comes after these, and a burst's, its alerts' joined by commas, ranks as its most
# severe (core.incidents `_open_burst`).
SEVERITIES = ("fatal", "critical", "sev1", "sev 1", "high", "error", "sev2", "sev 2", "warning", "medium", "sev3",
              "sev 3", "low", "info", "debug")
SOURCES = {"grafana": "Grafana alert", "sentry": "Sentry", "probe": "uptime probe", mainline.OF: "main's checks",
           "board": "the board", incidents.PERSON: "a person"}


def opened(policy: PolicySet, ledger: Ledger, now: datetime, fixes: dict[str, list[dict]] | None = None,
           wheres: dict[str, str] | None = None, names: dict[str, str] | None = None) -> list[dict]:
    """Each incident open now as the page draws it (`incident`, `red_main`, `filed`), the most severe first: what the
    screen lists and the menu counts (`counted`). `fixes`, `wheres` and `names` only name what a row says (`_fixes`,
    `_wheres`, core.names `names`), so the count goes without them."""
    rows = [incident(r, (fixes or {}).get(r.id, []), ledger, now, wheres) for r in incidents.incidents(ledger)
            if r.closed is None and not r.data.get("smoke")]
    rows += [red_main(r, ledger) for r in mainline.incidents(ledger) if r.closed is None]
    rows += filed(policy, ledger, now, names or {})
    return sorted(rows, key=lambda i: (_rank(i["severity"]), i["opened"], i["id"]))


def _rank(severity: str) -> int:
    parts = [p.strip().lower() for p in str(severity or "").split(",")]
    return min(SEVERITIES.index(p) if p in SEVERITIES else len(SEVERITIES) for p in parts)


def ended(item: dict, row: Row) -> dict:
    """A closed incident: its open row `item` (`incident`, `red_main`, `filed`) with when `row` closed, how long it was
    open in minutes, its outcome and its fix (what `item` says of it now when that is its fix, else None)."""
    return {**item, "closed": row.closed.isoformat(), "outcome": row.outcome or row.state,
            "open_min": max(0, round((row.closed - row.opened).total_seconds() / 60)),
            "fix": item["now"] if item["now"]["kind"] == "fix" else None}


def _path(row: Row, ledger: Ledger) -> list[dict]:
    """Each state of lifecycle.yml `incident.states` with the time the incident last entered it (None for one it
    has not), from its transitions; `on` marks the state it is in."""
    entered: dict[str, datetime] = {}
    for t in ledger.transitions(row.id):
        if t.to_state in INCIDENT_STATES:
            entered[t.to_state] = t.at
    entered.setdefault(row.state, row.updated)
    return [{"state": s, "at": entered[s].isoformat() if s in entered else None, "on": s == row.state}
            for s in INCIDENT_STATES]


def _fixes(ledger: Ledger) -> dict[str, list[dict]]:
    """Incident row id -> the changes and issues that name it as their fix (core.incidents `named`, `find`), each with
    its key and where it is: `in review` (an open change, or an open issue with one), `merged`, `open` or `closed`."""
    rows = incidents.incidents(ledger)
    if not rows:
        return {}
    lands = list(ledger.rows(kind="land"))
    out: dict[str, list[dict]] = {}
    for unit in [*ledger.rows(kind="request"), *lands]:
        for name in incidents.named(unit.data):
            inc = incidents.find(rows, name)
            if inc is None:
                continue
            out.setdefault(inc.id, []).append({"key": unit.id.split(":", 1)[-1], "where": _where(unit, lands)})
    for inc in rows:                            # a fix a person named on the incident (core.incidents `fix`)
        for unit in incidents.fixed_on(inc, ledger):
            key = unit.id.split(":", 1)[-1]
            if all(f["key"] != key for f in out.get(inc.id, [])):
                out.setdefault(inc.id, []).append({"key": key, "where": _where(unit, lands)})
    return out


def _where(unit: Row, lands: list[Row]) -> str:
    """Where a fix is: `in review` (an open change, or an open issue with one), `merged`, `open` or `closed`."""
    if unit.kind == "land":
        return "merged" if unit.data.get("merged_sha") else "in review" if unit.closed is None else "closed"
    if unit.closed is not None:
        return "closed"
    return "in review" if any(unit.id in (r.refs or []) and r.closed is None for r in lands) else "open"


def _wheres(conns: dict) -> dict[str, str]:
    """Where connections.yml names each alerts source, by its kind: `alerts`, or `alerts[1]` in a list of them (as
    cli/local.py `alerts_entries` places them; a source with no kind is left out, as `sources` leaves it)."""
    raw = conns.get("alerts") if isinstance(conns, dict) else None
    items = [(f"alerts[{i}]", c) for i, c in enumerate(raw)] if isinstance(raw, list) else [("alerts", raw)]
    return {str(c["kind"]): where for where, c in reversed(items) if isinstance(c, dict) and c.get("kind")}


def incident(row: Row, fixes: list[dict], ledger: Ledger, now: datetime, wheres: dict[str, str] | None = None) -> dict:
    """One incident from an alert as the page draws it: severity, issue and name, the path, who holds it, its source,
    and what to say of it now (`now_`: its fix, untriaged, or watched quiet passes) with the rule that says it. Beside
    its severity at opening, the severity it last fired at where that differs (`latest_severity`, core.incidents keeps
    `data.latest`), how often it fired again after it resolved (`again`, its firings again but a reopening) and when it
    reopened after its close (`reopened`); its source names its own entry of connections.yml `alerts` (`wheres`, by kind)."""
    d = row.data
    if fixes:
        fix = next((f for f in fixes if f["where"] == "in review"), None) or fixes[0]
        now_ = {"kind": "fix", "key": fix["key"], "where": fix["where"],
                "rule": rule("core/incidents.py", incidents.MARK)}
    elif not d.get("note") and not d.get("triaged") and row.closed is None:
        now_ = {"kind": "untriaged", "min": max(0, round((now - row.opened).total_seconds() / 60)),
                "rule": rule("core/health.py", "health.untriaged")}
    elif row.state == "resolved":
        now_ = {"kind": "quiet", "passes": int(d.get("quiet") or 0),
                "rule": rule("connections.yml", "alerts.resolve_after")}
    else:
        now_ = {"kind": row.state, "rule": rule("lifecycle.yml", f"incident.states.{row.state}")}
    source = str(d.get("source") or "")
    latest = str((d.get("latest") or {}).get("severity") or "")
    return {"id": row.id, "issue": d.get("issue"), "name": d.get("name") or d.get("key"), "severity": d.get("severity")
            or "", "latest_severity": latest if latest and latest != (d.get("severity") or "") else None,
            "again": sum(1 for x in d.get("again") or [] if "reopened" not in x), "reopened": d.get("reopened"),
            "summary": d.get("summary") or "", "state": row.state, "opened": row.opened.isoformat(),
            "path": _path(row, ledger),
            "holder": {"role": "Ops", "id": d["ops"], "name": "Ops", "kind": "agent"} if d.get("ops") else None,
            "source": {"kind": source, "name": SOURCES.get(source, source)}, "now": now_,
            "acts": incidents.offered("alert", row), "triaged": d.get("triaged"), "by": d.get("by"),
            "rule": rule("core/incidents.py", "incident.fired"), "state_rule": rule("lifecycle.yml", "incident.states"),
            "source_rule": rule("connections.yml", (wheres or {}).get(source, "alerts"))}


def red_main(row: Row, ledger: Ledger) -> dict:
    """A red main's incident (core.mainline): open until its main is green again, with its red checks."""
    d = row.data
    checks = [c.get("check") for c in d.get("checks") or [] if c.get("check")]
    return {"id": row.id, "issue": d.get("issue"), "name": d.get("name") or f"main of {d.get('repo')} is red",
            "severity": d.get("severity") or "", "summary": d.get("why") or "", "state": row.state,
            "opened": row.opened.isoformat(), "path": _path(row, ledger), "holder": None,
            "source": {"kind": mainline.OF, "name": SOURCES[mainline.OF]},
            "now": {"kind": "red", "checks": checks, "rule": rule("lifecycle.yml", "main.incident")},
            "acts": incidents.offered("main", row),
            "rule": rule("core/mainline.py", mainline.INCIDENT), "state_rule": rule("lifecycle.yml", "incident.states"),
            "source_rule": rule("lifecycle.yml", "main.incident")}


def filed(policy: PolicySet, ledger: Ledger, now: datetime, names: dict[str, str],
          since: datetime | None = None) -> list[dict]:
    """The open issues a person filed on the board under the `incident` playbook (playbooks.yml), leaving out the
    issues Mandately filed for an alert's incident: open on the path until the issue closes, held by its assignee, by
    their name (`names`, else their people.yml id), a person or an agent as people.yml says. With `since`, those that
    closed since then instead, each `ended`, closed on the path when its issue closed."""
    ours = {f"board:{r.data['issue']}" for r in ledger.rows(kind="incident") if r.data.get("issue")}
    out, mark = [], selection.marks_of(policy)["severity"]      # playbooks.yml `marks.severity`
    for r in ledger.rows(kind="request", open_only=since is None):
        if (r.closed is not None if since is None else r.closed is None or r.closed < since) or r.id in ours or \
                policy.is_ask(r.data) or playbooks.named(r.data.get("playbook")) != "incident":
            continue
        md = r.data.get("metadata") or {}
        state = "open" if r.closed is None else "closed"
        at = {"open": r.opened, "closed": r.closed}
        item = {"id": r.id, "issue": r.id.removeprefix("board:"), "name": r.data.get("title") or r.id,
                "severity": str(md.get(mark) or ""), "summary": "", "state": state,
                "opened": r.opened.isoformat(),
                "path": [{"state": s, "at": at[s].isoformat() if at.get(s) else None, "on": s == state}
                         for s in INCIDENT_STATES],
                "holder": _holder(policy, str(r.data["assignee"]), names) if r.data.get("assignee") else None,
                "source": {"kind": "board", "name": SOURCES["board"]}, "acts": incidents.offered("filed", r),
                "now": {"kind": "filed", "min": max(0, round((now - r.opened).total_seconds() / 60)),
                        "rule": rule("playbooks.yml", "incident")} if r.closed is None else
                       {"kind": "closed", "rule": rule("lifecycle.yml", "incident.states.closed")},
                "rule": rule("playbooks.yml", "incident"), "state_rule": rule("lifecycle.yml", "incident.states"),
                "source_rule": rule("playbooks.yml", "incident")}
        out.append(item if r.closed is None else ended(item, r))
    return out


def _holder(policy: PolicySet, actor: str, names: dict[str, str]) -> dict:
    """Who holds an issue, by the board's id of its assignee: their people.yml id, their name, and whether they are an
    agent (people.yml `agents`) or a person."""
    pid = policy.person(actor.strip().lower() if "@" in actor else actor)
    return {"role": None, "id": pid, "name": names.get(pid) or pid,
            "kind": "agent" if policy.is_agent(pid) else "person"}


def standing(policy: PolicySet, ledger: Ledger, issue: str | None, names: dict[str, str] | None = None) -> dict | None:
    """The shift that stands on the control issue `issue`: each thing that raised it (an incident by its issue and
    severity, an item by its key, or a person's `shift`) with its time and when it ends, and the right `shift end`
    needs (core.control `RIGHT`); None when none stands. The kinds that start first are a raising trigger's own
    (shift.yml `triggers.<name>.starts_first`, core.shift `_starts`), and the top-level `starts_first` only for a
    person's `shift`; the classes ahead of them are `keeps` (core.shift `group`)."""
    rules = policy.shift or shift.Rules()
    st = shift.standing(issue, ledger, rules, control.levers(issue, ledger) if issue else None)
    if not st.standing:
        return None
    raised = []
    for (trig, _), t in sorted(st.open.items(), key=lambda kv: kv[1].at):
        ref = t.data["ref"]                     # the incident's row id or the item's key (core.shift `_step`)
        row = ledger.get(ref)
        if row is None and not ref.startswith("incident:"):
            row = ledger.get(f"board:{ref}")
        name = (row.data.get("issue") or row.data.get("name")) if row is not None and row.kind == "incident" \
            else ref
        trigger = rules.triggers.get(trig)
        raised.append({"trigger": trig, "by": name, "severity": (row.data.get("severity") or "") if row is not None
                       and row.kind == "incident" else "", "at": t.at.isoformat(),
                       "exit": trigger.exit if trigger else None, "rule": rule(shift.FILE, f"triggers.{trig}"),
                       "starts_rule": rule(shift.FILE, f"triggers.{trig}.starts_first")})
    pid = policy.person(st.word.actor) if st.word else None
    word = {"id": pid, "by": (names or {}).get(pid) or pid, "at": st.word.at.isoformat(),
            "rule": rule("core/control.py", control.SHIFT)} if st.word else None
    return {"raised": raised, "word": word, "starts_first": shift._kinds_phrase(st.starts_first),
            "keeps": list(st.keeps), "issue": issue,
            "rule": rule(shift.FILE, "starts_first") if st.word else None,
            "keeps_rule": rule(shift.FILE, "keeps") if st.keeps else None,
            "end_rule": rule("core/control.py", control.SHIFT_END), "right": control.RIGHT,
            "right_rule": rule("people.yml", f"roles.{control.RIGHT}")}


def fail_rate(policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """The change fail rate this ISO week (core.metrics `dora`): the deploys that failed of those that shipped new
    changes, the rate, and why it is open while an incident waits for its fix."""
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    d = metrics.dora(policy, ledger, monday, now)
    return {"failed": d.get("failed_deploys") or 0, "deploys": d.get("deploys_with_new_changes") or 0,
            "rate": d.get("change_fail_rate"), "open_because": d.get("open_because"),
            "since": monday.isoformat(), "rule": rule("core/metrics.py", "dora")}


def sources(conns: dict) -> list[dict]:
    """The alerts sources connections.yml `alerts` names, in the file's order: one source or a list of them."""
    raw = conns.get("alerts") if isinstance(conns, dict) else None
    items = raw if isinstance(raw, list) else [raw] if isinstance(raw, dict) else []
    return [{"kind": str(s.get("kind")), "name": SOURCES.get(str(s.get("kind")), str(s.get("kind")))}
            for s in items if isinstance(s, dict) and s.get("kind")]


def closed_since(policy: PolicySet, ledger: Ledger, now: datetime, since: datetime,
                 fixes: dict[str, list[dict]] | None = None, wheres: dict[str, str] | None = None,
                 names: dict[str, str] | None = None) -> list[dict]:
    """Each incident closed since `since`, the newest first, each `ended`: from an alert (but a smoke check's), a red
    main, or an issue a person filed under the `incident` playbook; `fixes`, `wheres` and `names` name what a row says,
    as for `opened`."""
    fixes = fixes or {}
    closed = [ended(incident(r, fixes.get(r.id, []), ledger, now, wheres), r) for r in incidents.incidents(ledger)
              if r.closed is not None and r.closed >= since and not r.data.get("smoke")]
    closed += [ended(red_main(r, ledger), r) for r in mainline.incidents(ledger)
               if r.closed is not None and r.closed >= since]
    closed += filed(policy, ledger, now, names or {}, since)
    closed.sort(key=lambda i: (i["closed"], i["id"]), reverse=True)
    return closed
