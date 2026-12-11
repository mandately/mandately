# SPDX-License-Identifier: BUSL-1.1
"""Flows > Pull requests and Flows > Incidents on the stack's page (STK-3723; UI4 and UI30 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppFlowsPRs and AppFlowsIncidents): a change's states and
what the merge check holds, an incident's states, where incidents come from, how a fix is marked, and the shift,
each value with where it comes from, and each changed in place, one setting at a time (STK-4068, below).

`changes(policy, ledger, base, now)` and `incidents(policy, conns, ledger, now)` read, over the snapshot
(core.reads), what the rules say and the watch keeps, never a count of their own:

- a change: lifecycle.yml `change.states` in order, each with the events that move a change there (`change.events`),
  whether it ends the change, who holds it and its wait (`owner`, `timeout_h`, `repeat_h`, `escalate_to`, read as
  core.timeouts reads them), and on the stack the changes in it now (open land rows);
- what the merge check holds (core.gate): sensitive.yml `go_paths`, `keys.names`, `generated`, `max_blob_mb`,
  `known_red` and `steward`, and classes.yml `review_rounds` (core/policy.py `ROUNDS` where the file has none);
- the wait for a first review: core.metrics' median hours (`review_wait_median_h`, `_lands`) for each of the last
  `WEEKS` ISO weeks, this one last, beside the baseline's (`baseline.json`, as Overview reads it);
- the merge check's rows: each class of classes.yml with whose word starts, merges and ships its work, and selection.yml
  `refused`, each row marked `locked` where the page keeps it (core.selection `locked`);
- an incident: lifecycle.yml `incident.states` (core/policy.py `FIXED`: the five names never change), each with who
  holds it and its wait, the default pack's block where the team's file has none, and on the stack the incidents in it
  now; where they come from (connections.yml `alerts`, each source's kind); how a fix is marked (lifecycle.yml
  `fixes`, the fix's own `fixes_incident`, core/incidents.py `MARK`, and the `Fixes-Incident:` trailer, not built yet); how
  an ask is marked (lifecycle.yml `asks`); the shift's triggers, those an incident can raise apart (their rows, read by
  core.selection `decide`), what starts first, what ends it, the
  classes it keeps, the quiet period and the services (shift.yml, core.shift).

Each value says where it comes from (`from`, UI30): its layer (`team`, the team's own file; `default pack`, the default
pack's block, read where the team's file leaves it out; Mandately's own default, the engine's, named by its file and
constant, such as core/policy.py `ROUNDS`), its file, its key, and whether that key is set there. Every row names the
rule that decides it, with its file (`rule`, UI31). `ledger` None is mand admin on a laptop: the rules only, `read` False.

What it changes (STK-4068, outcome 2's item 6): each value above is one setting in place (shell.js `setting`,
STK-4063), whose change opens as a pull request of its file: a state's holder, its waits, whether it ends the work and
the rest of the state's keys; the events that move a change to a state (Add an event, and each event's state, so an
event moved here leaves the state it moved to); a change state's name, renamed with every event that moves a change
there (flowrules.js `frRename`, as today's editor renames it: a rule elsewhere that names it changes in Files); what the
merge check holds (sensitive.yml's keys, one setting each, and classes.yml `review_rounds`); how a fix and an ask are marked;
and shift.yml's services, each trigger's rows and what starts first, the classes it keeps and the quiet period.
`FIELDS` names each key it draws, a row's part as `[]`, and `FILES_ONLY` each key of those blocks it draws as no
field, with why. Each read carries what `/api/where` answers for every setting it draws (`settings`), kept while the
rules are the same, so a redraw asks the stack nothing. A change under a block the team's file lacks writes the default
pack's block with it (cli/admin.py `_from_pack`).

Its calls (cli/page.py): `/api/flows-pull-requests` is Flows > Pull requests and `/api/flows-incidents` Flows >
Incidents (STK-3723), each with where each value comes from and its settings, and on the stack the work in each state
now (and a change's wait for a first review per week).

For a change here: both are stored per rules version like Flows > Projects (Pull requests also reads the watch's
`baseline.json`, as Overview does). The editors of the same rules before these (studio.js `flow:change`,
`flow:incident`) have no address since mandately d65db2f9 (STK-4288, after outcome 2's parity read, STK-4077):
Settings > Files is each file's page, and tests/screens/test_flowrules.py `TODAY` holds each change they could make to
a setting here. The brief put `known_red` in selection.yml: the engine reads it from sensitive.yml
(core/policy.py `known_reds`), so the screen does. No git connection reads the `Fixes-Incident:` trailer
(core/events.py names it; core/engine.py passes on only a `fixes_incident` the forge set), so the screen draws it
switched off, Not built yet (`fix-trailer`), naming the adapters/github.py request STK-3667's follow-up recorded on
STK-2618 (2026-11-20), until it is filed. Every not-built entry names an issue (tests/test_signin.py).
"""
from __future__ import annotations

import functools
import json
from datetime import datetime, timedelta
from datetime import timezone
from pathlib import Path

from mandately.cli import local, page
from mandately.core import report_reads
from mandately.core import incidents as core_incidents
from mandately.core import metrics, selection, steward
from mandately.core import policy as core_policy
from mandately.core import schema as core_schema
from mandately.core import schedule as core_schedule
from mandately.core import shift as core_shift
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core.yamlio import yaml_load

TEAM, PACK, OWN_DEFAULT = page.TEAM, page.PACK, page.OWN_DEFAULT
LIFECYCLE, SENSITIVE, CLASSES, SELECTION, PEOPLE = "lifecycle.yml", "sensitive.yml", "classes.yml", "selection.yml", "people.yml"
CONNECTIONS, SHIFT = local.CONNECTIONS, core_shift.FILE
WAIT = ("owner", "timeout_h", "repeat_h", "escalate_to")      # a state's wait, as core.timeouts reads it
WEEKS = 4                                                     # the wait for a first review: this many, this week last
REVIEW = "review_wait_median_h"
TRAILER = "Fixes-Incident:"     # what a git event names a change's incident by (core/events.py `pr.merged`)


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def _at(layer: str, file: str, key: str, given: bool) -> dict:
    return {"layer": layer, "file": file, "key": key, "set": given}


def _doc(policy: PolicySet, file: str) -> dict | None:
    """The team's own file as written, for where a value comes from only (what it means is the loaders'); None when
    the team has none."""
    raw = policy.source.get(file)
    doc = yaml_load(raw) if raw is not None else None
    return doc if isinstance(doc, dict) else None if raw is None else {}


def _has(doc: dict | None, key: str) -> bool:
    node = doc
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def origin(doc: dict | None, file: str, key: str, block: str | None = None, engine: str | None = None) -> dict:
    """Where `key` (dotted) of `file` comes from: the team's file where it sets the key; the default pack's file where
    the team's leaves out `block`, the part the loader then reads from the default pack whole; else the engine's
    default (`engine`, its file and constant) where it has one; else the team's file, the key not set."""
    if _has(doc, key):
        return _at(TEAM, file, key, True)
    if block is not None and not _has(doc, block):
        return _at(PACK, file, key, _has(core_policy.default_document(file), key))
    if engine is not None:
        f, k = engine.split(" ", 1)
        return _at(OWN_DEFAULT, f, k, True)
    return _at(TEAM, file, key, False)


def _open_by_state(ledger: Ledger, kind: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in ledger.rows(kind=kind, open_only=True):
        if r.closed is None:
            out[r.state] = out.get(r.state, 0) + 1
    return out


def _states(policy: PolicySet, states: dict[str, dict], doc: dict | None, block: str, fallback: bool) -> list[dict]:
    """A block's states in order, each with its wait and where each value comes from, and where the people its holder
    and its third ask name come from (`held_by`, `escalated`: `_people`)."""
    out = []
    for name, spec in states.items():
        at = f"{block}.states.{name}"
        src = lambda key: origin(doc, LIFECYCLE, f"{at}.{key}", block if fallback else None)  # noqa: E731
        out.append({"name": name, "terminal": bool(spec.get("terminal")), **{k: spec.get(k) for k in WAIT},
                    "from": {**{k: src(k) for k in (*WAIT, "terminal")}, "held_by": _people(policy, spec.get("owner")),
                             "escalated": _people(policy, spec.get("escalate_to")) if spec.get("escalate_to") else None}})
    return out


def _people(policy: PolicySet, holder: str | None) -> dict | None:
    """Where the people a state's holder names come from (UI30): people.yml `owner` for the owner (a state with no
    `owner` is the owner's, core.timeouts), `roles.<right>` for a right; None for the assignee or a role's agent, whom
    no line of people.yml names (STK-3975: "Held by Ann Smith" named only lifecycle.yml's `owner`, not set)."""
    doc = _doc(policy, PEOPLE)
    if not holder or holder == "owner":
        return origin(doc, PEOPLE, "owner")
    if holder in policy.roles:
        return origin(doc, PEOPLE, f"roles.{holder}")
    return None


# --- Flows > Pull requests ---------------------------------------------------------------------------------------------
def changes(policy: PolicySet, ledger: Ledger | None, base: dict | None, now: datetime) -> dict:
    """Everything Flows > Pull requests shows (above); `ledger` None reads the rules alone."""
    life, sens, cls = _doc(policy, LIFECYCLE), _doc(policy, SENSITIVE), _doc(policy, CLASSES)
    states = _states(policy, policy.change_states, life, "change", True)
    for s in states:
        s["events"] = [e for e, to in policy.change_events.items() if to == s["name"]]
    held = lambda key: origin(sens, SENSITIVE, key)  # noqa: E731
    st = policy.steward
    out = {"read": ledger is not None, "states": states,
           "events": [{"event": e, "title": str(n.get("title") or e), "to": policy.change_events.get(e)}
                      for e, n in forge_events().items()],
           "from": {"events": origin(life, LIFECYCLE, "change.events", "change")},
           "holds": {
               "go_paths": {"values": list(policy.go_paths), "from": held("go_paths")},
               "keys": {"values": list(policy.key_names), "from": held("keys.names")},
               "generated": {"values": list(policy.generated), "from": held("generated")},
               "max_blob": {"mb": round(policy.max_blob / 1024 / 1024, 2) if policy.max_blob else None,
                            "from": held("max_blob_mb")},
               "known_red": {"values": [{"repo": r, "check": c, "issue": i} for r, c, i in policy.known_reds],
                             "from": held("known_red")},
               "rounds": {"n": policy.review_rounds,
                          "from": origin(cls, CLASSES, "review_rounds", engine="core/policy.py ROUNDS")},
               "steward": {"agent": st.agent if st else None, "values": list(st.merges) if st else [],
                           "from": held("steward.merges"), "canary": canary(policy, ledger)}},
           "classes": [{"key": k, "name": c.name, "start": c.start, "merge": c.merge, "ship": c.ship, "reach": c.reach}
                       for k, c in policy.classes.items()],
           "refused": refused_rows(policy.refused[0]),
           "rules": {"states": rule(LIFECYCLE, "change.states"), "events": rule(LIFECYCLE, "change.events"),
                     "waits": rule("core/timeouts.py", "timeout_h"), "check": rule("core/gate.py", "merge_check"),
                     "rounds": rule("core/review.py", "classes.review_rounds"),
                     "steward": rule("core/steward.py", "steward"), "review": rule("core/metrics.py", REVIEW),
                     "classes": rule(CLASSES, "classes"),
                     "refused": rule(SELECTION if _has(_doc(policy, SELECTION), "refused")
                                     else "packs/default/selection.yml", "refused")}}
    if ledger is None:
        return out
    now_in = _open_by_state(ledger, "land")
    for s in states:
        s["now"] = now_in.get(s["name"], 0)
    out["review"] = review_weeks(policy, ledger, base, now)
    return out


def canary(policy: PolicySet, ledger: Ledger | None) -> dict:
    """The Steward's weekly canary (core.steward): where it asks and how often, and on the stack its last result as the
    ledger keeps it (`last_result`, its row's outcome, in core.steward `WHAT`'s words, as `mand health` says it), and
    whether a failed one keeps the Steward path off until the owner's go (`off`). Without `steward`, no canary runs."""
    st = policy.steward
    out = {"on": st is not None, "issue": (st.issue or None) if st else None, "every_days": st.every_days if st else None,
           "last": None, "off": None, "rule": rule("core/steward.py", "last_result")}
    if ledger is None or st is None:
        return out
    last = steward.last_result(ledger)
    if last is not None:
        issue = last.data.get("issue")
        out["last"] = {"result": last.outcome, "at": last.closed.isoformat(), "issue": issue,
                       "says": f"{last.data.get('agent') or st.agent} " + steward.WHAT.get(str(last.outcome), "").format(
                           issue=issue, minutes=st.timeout_min)}
    off = steward.off(policy, ledger)
    out["off"] = off.data.get("issue") if off is not None else None
    return out


def forge_events() -> dict[str, dict]:
    """The events a git connection sends that move a change (lifecycle.yml's schema, `change.events`), each with its
    schema node: Add an event offers those that move a change elsewhere, or nowhere yet."""
    node = core_schema.at_path(LIFECYCLE, ["change", "events"]) or {}
    return {str(k): v for k, v in (node.get("properties") or {}).items()}


def refused_rows(rows) -> list[dict]:
    """selection.yml `refused` as the page shows it, each row `locked` as the Library locks a must-have (core.selection
    `locked`: the catch-all, and a row naming a fact that keeps a person's word), so this screen and Files agree."""
    return [{"when": list(r.get("when") or []), "then": r.get("then"), "why": r.get("why", ""),
             "locked": selection.locked(r)} for r in rows]


def review_weeks(policy: PolicySet, ledger: Ledger, base: dict | None, now: datetime) -> dict:
    """The wait for a first review, median hours, for each of the last WEEKS ISO weeks (this one so far last), beside
    the baseline's: core.metrics `_lands`' review waits, the measure `review_wait_median_h` reads."""
    by_row = metrics._by_row(ledger)          # memoized on a snapshot (core.reads `by_row`)
    rows = {r.id: r for r in ledger.rows()}
    weeks = []
    for since, until in metrics.periods(now - timedelta(weeks=WEEKS - 1), now, "week"):
        waits = metrics._lands(policy, by_row, rows, since, until)[3]
        weeks.append({"week": f"W{since.isocalendar().week}", "since": since.isoformat(),
                      "median_h": metrics._median_h(waits), "n": len(waits)})
    return {"weeks": weeks, "baseline": (base or {}).get(REVIEW), "recorded": base is not None}


# --- Flows > Incidents -------------------------------------------------------------------------------------------------
def incidents(policy: PolicySet, conns: dict, ledger: Ledger | None, now: datetime, folder: Path | None = None) -> dict:
    """Everything Flows > Incidents shows (above); `ledger` None reads the rules alone."""
    life = _doc(policy, LIFECYCLE)
    out = {"read": ledger is not None,
           "states": _states(policy, policy.incident_states, life, "incident", True),
           "sources": sources(conns),
           "fixes": {"labels": {"values": list(policy.fixes.get("labels") or []),
                                "from": origin(life, LIFECYCLE, "fixes.labels")},
                     "projects": {"values": list(policy.fixes.get("projects") or []),
                                  "from": origin(life, LIFECYCLE, "fixes.projects")},
                     "metadata": {"values": [f"{k}: {v}" for k, v in (policy.fixes.get("metadata") or {}).items()],
                                  "from": origin(life, LIFECYCLE, "fixes.metadata")},
                     "mark": core_incidents.MARK, "mark_from": _at(OWN_DEFAULT, "core/incidents.py", "MARK", True),
                     "trailer": TRAILER},
           "shift": shift(policy, folder),
           "rules": {"states": rule(LIFECYCLE, "incident.states"), "waits": rule("core/timeouts.py", "timeout_h"),
                     "opens": rule("core/incidents.py", "run"), "fix": rule("core/incidents.py", core_incidents.MARK),
                     "trailer": rule("core/events.py", "pr.merged"), "marks": rule(LIFECYCLE, "fixes"),
                     "counts": rule("core/metrics.py", "dora"), "shift": rule("core/shift.py", "run"),
                     "quiet": rule("core/shift.py", "quiet")}}
    if ledger is not None:
        now_in = _open_by_state(ledger, "incident")
        for s in out["states"]:
            s["now"] = now_in.get(s["name"], 0)
    return out


def sources(conns: dict) -> dict:
    """Where incidents come from: each alerts source connections.yml names (`conns`, as cli/page.py `connections` reads
    it), by its kind, with where it is said; none when the file names none or does not read (Integrations says why)."""
    alerts = local.alerts_entries(conns["alerts"]) if "alerts" in conns else []
    return {"alerts": [{"kind": cfg["kind"], "from": _at(TEAM, CONNECTIONS, f"{where}.kind", True)}
                       for where, cfg in alerts],
            "from": _at(TEAM, CONNECTIONS, "alerts", bool(alerts))}


def shift(policy: PolicySet, folder: Path | None = None) -> dict:
    """The shift as shift.yml sets it (core.shift): each trigger, with whether an incident raises it (a row of its
    table that holds for an incident: `incident`), the conditions that raise it, what starts first, the state that ends
    it and its rows; the classes it keeps, the quiet period (with the watch's cadence, core.schedule `every`, so its
    passes read as a time: the team's schedule.yml in `folder`, else the default pack's) and the services; `rules`
    False when the team has no shift.yml, so no trigger raises one."""
    doc, r = _doc(policy, SHIFT), policy.shift
    src = lambda key: origin(doc, SHIFT, key)  # noqa: E731
    if r is None:
        return {"rules": False, "from": _at(TEAM, SHIFT, "triggers", False)}

    def fact(n: str) -> str:                    # a fact as words: "severity sev1", "the api budget is spent"
        return f"the {n.removeprefix(core_shift.BUDGET)} budget is spent" if n.startswith(core_shift.BUDGET) \
            else n.replace("=", " ")

    def raised_by(row: dict) -> str:            # a raise row's facts but `incident`, as words
        return ", ".join(fact(n) if want else f"not {n}" for n, want in map(selection.term, row["when"])
                         if n != "incident")

    def by_incident(row: dict) -> bool:         # an incident raises it: `incident`, or a service's spent budget
        return any(n == "incident" or n.startswith(core_shift.BUDGET) for n, want in map(selection.term, row["when"])
                   if want)
    triggers = []
    for t in r.triggers.values():                # a budget, a finding or a due date raises one without an incident
        on_incident = any(("incident", True) in map(selection.term, row["when"]) for row in t.rows)
        raises = [raised_by(row) for row in t.rows if row["then"] == core_shift.RAISE and by_incident(row)]
        triggers.append({"name": t.name, "incident": on_incident, "raises": raises,
                         "starts_first": list(t.starts_first), "exit": t.exit,
                         "until": t.until,
                         "rows": [{"when": list(row["when"]), "then": row["then"], "why": row["why"],   # each its own
                                   "from": {**src(f"triggers.{t.name}.rows"), "key": f"triggers.{t.name}.rows[{i}]"}}
                                  for i, row in enumerate(t.rows)],
                         "from": {"rows": src(f"triggers.{t.name}.rows"),
                                  "starts_first": src(f"triggers.{t.name}.starts_first")
                                  if _has(doc, f"triggers.{t.name}.starts_first") else src("starts_first")}})
    return {"rules": True, "triggers": triggers,
            "keeps": {"values": list(r.keeps), "from": src("keeps")},
            "quiet": {"below": r.quiet.below, "passes": r.quiet.passes, "from": src("quiet"),
                      "watch": watch_every(folder)} if r.quiet else
            {"below": None, "passes": None, "from": src("quiet")},
            "services": [{"name": s.name, "measures": s.measures, "target": s.target, "window": s.window,
                          "owner": s.owner, "alert": s.alert, "from": src(f"services.{s.name}"),
                          **_spent(s.name, r.triggers)} for s in r.services.values()],
            "from": {"triggers": src("triggers"), "services": src("services")}}


def _spent(service: str, triggers: dict) -> dict:
    """What a service's spent budget raises (core.shift `budget_<service>`, true while an incident is its `alert`): the
    triggers a raise row of which reads it (`raised_by`), and the rule that decides it, the first of them, else
    shift.yml `triggers`, where none reads it and its spent budget raises nothing."""
    fact = core_shift.BUDGET + service
    by = [t.name for t in triggers.values() if any(row["then"] == core_shift.RAISE and (fact, True) in
                                                   map(selection.term, row["when"]) for row in t.rows)]
    return {"raised_by": by, "rule": rule(SHIFT, f"triggers.{by[0]}" if by else "triggers")}


def watch_every(folder: Path | None) -> dict:
    """How often the watch passes, {seconds, every, from}: schedule.yml `jobs.watch.every` (core.schedule `every`), the
    default pack's where the team's file has none or a mistake (Settings > Files names it)."""
    own = folder is not None and (Path(folder) / core_schedule.FILE).is_file()
    try:
        secs, words = core_schedule.every("watch", folder)
        own = own and any(j.name == "watch" for j in core_schedule.load(folder))
    except core_policy.PolicyError:
        (secs, words), own = core_schedule.every("watch"), False
    return {"seconds": secs, "every": words,
            "from": _at(TEAM if own else PACK, core_schedule.FILE, "jobs.watch.every", True)}


# --- what it changes (STK-4068) --------------------------------------------------------------------------------------
PRS, INCS, ROW = "area:flows-pull-requests", "area:flows-incidents", "[]"
INCIDENT = ("open", "triaging", "waiting", "resolved", "closed")      # core/policy.py `FIXED`: their names never change
STATE = ("owner", "terminal", "category", "timeout_h", "repeat_h", "escalate_to", "unless", "ask")
CHANGE_STATE = (*STATE, "ask_routes", "ask_held", "ask_replies", ("review", "by"), ("review", "rounds"))
HOLDS = ("go_paths", ("keys", "names"), "generated", "max_blob_mb", "known_red", ("steward", "agent"),
         ("steward", "merges"), ("steward", "canary", "issue"), ("steward", "canary", "every_days"),
         ("steward", "canary", "timeout_min"))         # what the merge check holds: one key, one field, on any screen
MARKS = (("fixes", "labels"), ("fixes", "projects"), ("fixes", "metadata"), ("asks", "title"), ("asks", "metadata"),
         ("asks", "status"), ("asks", "extra"))
SHIFT_TOP = (("starts_first",), ("keeps",), ("quiet", "below"), ("quiet", "passes"))
SERVICE = ("measures", "target", "window", "owner", "alert")         # a service's row, each column a field of it
ENDLESS = ("timeout_h", "repeat_h", "escalate_to")      # a wait, which the last state, the end, never has


def _keys(*parts) -> tuple[str, ...]:
    return tuple(x for p in parts for x in (p if isinstance(p, tuple) else (p,)))


# A setting on a tab of its page (`page.Field.part`): each state's on its own, the first state's at rest, and what
# belongs to no one state on the last two.
_tab = functools.partial(page.Field, part="tab")


FIELDS = (
    _tab(LIFECYCLE, ("change", "states", ROW), PRS),          # a state's name: renamed everywhere it is used
    *(_tab(LIFECYCLE, _keys("change", "states", ROW, k), PRS) for k in CHANGE_STATE),
    *(_tab(LIFECYCLE, ("change", "events", e), PRS) for e in forge_events()),
    _tab(LIFECYCLE, ("change", "unstarted_after_min"), PRS), _tab(LIFECYCLE, ("change", "red_retry"), PRS),
    *(_tab(SENSITIVE, _keys(k), PRS) for k in HOLDS), _tab(CLASSES, ("review_rounds",), PRS),
    *(_tab(LIFECYCLE, _keys("incident", "states", s, k), INCS) for s in INCIDENT for k in STATE
      if not (s == INCIDENT[-1] and k in ENDLESS)),
    *(_tab(LIFECYCLE, k, INCS) for k in MARKS),
    _tab(SHIFT, ("services", ROW), INCS), *(_tab(SHIFT, ("services", ROW, c), INCS) for c in SERVICE),
    _tab(SHIFT, ("triggers", ROW, "rows"), INCS),
    _tab(SHIFT, ("triggers", ROW, "starts_first"), INCS), *(_tab(SHIFT, k, INCS) for k in SHIFT_TOP),
)
CLOSE = "a state's close: the hours and the state work closes to change together, so they are changed in Files"
LIMITS = "a state's time limits, a table of whom it wakes and when, each a row of its own"
REPLY = ("what a person's reply does to an ask, and which asks reach them: the Inbox's rules, which no screen holds "
         "yet")
FILES_ONLY = {
    (LIFECYCLE, "change.states.[].close_after_h"): CLOSE, (LIFECYCLE, "change.states.[].close_to"): CLOSE,
    (LIFECYCLE, "change.states.[].limits"): LIMITS,
    **{(LIFECYCLE, f"incident.states.{s}.limits"): LIMITS for s in INCIDENT},
    **{(LIFECYCLE, f"incident.states.{INCIDENT[-1]}.{k}"): "a wait at the end, which a closed incident never has: the "
       "engine ends it there, and its card says nothing waits" for k in ENDLESS},
    **{(LIFECYCLE, f"asks.{k}"): REPLY for k in ("reach", "closed_days", "no_words", "also", "tell.role",
                                                 "tell.late_days", "tell.quiet", "roles")},
    (LIFECYCLE, "asks.quiet"): "the old form of which asks reach a person, which `asks.reach` replaces",
    (LIFECYCLE, "change.reruns"): "how many times a red commit's failed jobs run again, which no screen draws yet",
    (LIFECYCLE, "change.stands"): "why an open change stands where it does, rows that each say one sentence with its "
                                   "values, which no screen draws as a setting yet",
    (SHIFT, "triggers.[]"): "a new trigger, its rows written whole; each trigger's rows and what starts first are "
                            "changed here",
}


def drawn(policy: PolicySet, kind: str) -> list[tuple[str, tuple[str, ...]]]:
    """Every setting a read of `kind` (`change` or `incident`) draws, as (file, key), each state, event, service and
    trigger by its name."""
    if kind == "change":
        return [*((LIFECYCLE, ("change", "states", s)) for s in policy.change_states),
                *((LIFECYCLE, _keys("change", "states", s, k)) for s in policy.change_states for k in CHANGE_STATE),
                *((LIFECYCLE, ("change", "events", e)) for e in forge_events()),
                (LIFECYCLE, ("change", "unstarted_after_min")), (LIFECYCLE, ("change", "red_retry")),
                *((SENSITIVE, _keys(k)) for k in HOLDS), (CLASSES, ("review_rounds",))]
    r = policy.shift
    return [*((LIFECYCLE, _keys("incident", "states", s, k)) for s in INCIDENT for k in STATE),
            *((LIFECYCLE, k) for k in MARKS), *((SHIFT, k) for k in SHIFT_TOP),
            *(((SHIFT, ("services", s)) for s in r.services) if r else ()),
            *(((SHIFT, ("triggers", n, k)) for n in r.triggers for k in ("rows", "starts_first")) if r else ())]


_SETTINGS: dict = {}


def key_of(file: str, key) -> str:
    """A setting's key in a read's `settings`, as the page writes it (flowrules.js `frSet`: `JSON.stringify([file,
    ...key])`, with no space after a comma)."""
    return json.dumps([file, *key], separators=(",", ":"))


def settings(pg, policy: PolicySet, kind: str) -> dict:
    """What `/api/where` (cli/admin.py `Admin.where`) answers for each setting a read draws (`drawn`), by its file and
    key as the page writes it (`key_of`): one read for the screen, kept while the rules and connections.yml are the
    same (the repositories a path may name are connections.yml's). Each caller gets the answers it read, whatever
    another thread keeps meanwhile."""
    conns = page.text_of(pg.folder, CONNECTIONS) if pg.folder is not None else None
    at = (id(pg.admin), kind, policy.version, hash(conns))
    found = _SETTINGS.get(at)
    if found is None:
        found = {key_of(f, k): pg.admin.where(f, json.dumps(list(k))) for f, k in drawn(policy, kind)}
        if len(_SETTINGS) > 8:
            _SETTINGS.clear()
        _SETTINGS[at] = found
    return found


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept_changes(pg, policy: PolicySet):
    """Flows > Pull requests as the page keeps it (core.reads), with the rules' version alone."""
    return "flows-pull-requests", lambda snap, now: changes(policy, snap, report_reads.baseline(pg.state), now)


def kept_incidents(pg, policy: PolicySet):
    """Flows > Incidents as the page keeps it (core.reads), with the rules' version alone."""
    return "flows-incidents", lambda snap, now: incidents(policy, pg.connections(), snap, now, pg.folder)


def _served(call, kept, kind: str) -> dict:
    """One of the two screens: on the stack as stored, `mand admin` on a laptop from the rules alone (`read` False),
    each with its settings (`settings`)."""
    pg = call.page
    if pg.team is None:
        policy = pg.rules_here()
        return {**kept(pg, policy)[1](None, datetime.now(timezone.utc)), "settings": settings(pg, policy, kind)}
    policy = pg.team.rules()
    with pg.opened() as led:
        out = call.served(led, kept(pg, policy), policy.version)
    return {**out, "settings": settings(pg, policy, kind)}


def api_pull_requests(call) -> dict:
    """GET /api/flows-pull-requests: Flows > Pull requests (`changes`), a change's states and what the merge check
    holds, with where each value comes from and each setting it draws, and on the stack the changes in each state now
    and the wait for a first review per week."""
    return _served(call, kept_changes, "change")


def api_incidents(call) -> dict:
    """GET /api/flows-incidents: Flows > Incidents (`incidents`), an incident's states, its sources, how a fix and an
    ask are marked and the shift, with where each value comes from and each setting it draws, and on the stack the
    incidents in each state now."""
    return _served(call, kept_incidents, "incident")


SCREEN = page.Screen("flowrules", paths={"area:flows-pull-requests": "/flows/pull-requests", "area:flows-incidents": "/flows/incidents"},
                     views=("area:flows-pull-requests", "area:flows-incidents"),
                     get={"/api/flows-pull-requests": api_pull_requests, "/api/flows-incidents": api_incidents},
                     kept=(page.Kept(kept_changes, "/api/flows-pull-requests"),
                           page.Kept(kept_incidents, "/api/flows-incidents")),
                     fields=FIELDS, files_only=FILES_ONLY,
                     # no git connection reads the trailer: the adapters/github.py request STK-3667's follow-up
                     # recorded on STK-2618 (2026-11-20), drawn switched off until it is filed
                     not_built={"fix-trailer": {"what": "a fix marked by its commit's trailer, which no git connection "
                                                        "reads yet: the adapters/github.py read, STK-3667's follow-up",
                                                "issue": "STK-2618"}})
