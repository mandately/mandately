# SPDX-License-Identifier: BUSL-1.1
"""The report's lines by the outcome layer's rules (STK-2764), one definition each, over a ledger and a window
[since, until), per scope: a board project (a product: a team's control plane apart from its app), with
its outcome list when its `## Outcomes` block gives it one (core.checks `outcome_list`). The design is
the operating company's docs/operating-company-runbook/08_outcome_layer.md and its page pages/playbooks.html, "The report, by the
same rules". `mand report` and `mand headline` both print `lines`, through one formatter (cli/dashboards.py
`outcome_lines`): callers format, never recount.

Each line is a dict: its key and label (LINES), its scope, its window, its source (SOURCES: the rules and rows it
read), and either its numbers (`value`) or why it is not measured and what it needs (`not_measured`), never 0 for a
number nothing measured. A run belongs to the project of the issue it ran for (its request); an ask to its issue's.

- outcome items (a project with an outcome list): each item of the list agreed on the project's requests (those with a
  plan, all of them while none has one), once, by where it stands now (core.checks `path_state`, check 2's answer):
  true when no item serving it is open, in work, waiting (on which event), dropped by a person's word, or not served
  (no open or done item serves it: check 1's). Beside them, each change to the list in the window (`outcomes.changed`,
  `outcomes.agreed`) and whose word it was: the board does not record who edited a project, so a change with no
  person's word says so; a change from the Projects page is its person's (core.projects).
- serves: the run cost of the agent runs that finished in the window, by what their issue serves (core.checks
  `serving_what`, check 1's test): an outcome, a standing row, or neither. The share is outcome and standing over
  every priced run. A run with no issue on the ledger is counted apart.
- mix: the same run cost by the kind of work of the run's issue (its own kind, else the nearest issue above it with
  one), feature, defect, risk, debt and not typed, as shares, beside the owner's intent (playbooks.yml `mix.intent`),
  which is stated, not measured.
- retyped: the issues whose kind of work changed in the window (`kinds.retyped`), each once, with each of its changes.
- person minutes: the same mix by people's minutes: the minutes oversight hours count (core.metrics `oversight`: the
  asks people answered, their steps and their reviews, each capped by its rule) by the kind of work of their issue.
  Not measured while no person answered, closed or reviewed anything in the window.
- shifts (every project): each shift raised in the window (`shift.raised`), by its trigger, and how long it lasted, to
  its `shift.ended` or, still standing, to the window's end; what kept moving is the issues that changed state while it
  stood. A person's `shift` on the control issue is a lever, not a raised shift, and is left out. Not measured while
  no shift was ever raised and none can be: shift.yml has no trigger, or the watch reads no control issue.
- past pass: the issues check 2 found in the window with no live path (`checks.live_path`) because the day their wait
  should pass went by (`Finding.lapse`, PAST). Beside them, the issues it found with a wait that names no owner or no
  day it should pass, and apart, the findings recorded before a finding kept its lapse.
- cancels: the issues that serve an outcome or a standing row (`serving_what`) cancelled in the window. Their reason
  is not measured: the board records none.
- held builds: the builds check 3 found waiting on a rollout or an outside party (`checks.build_waits_on_building`,
  its `wait`) that waited during the window, each build once, under each wait it was found on. Its hours are the
  union, in the window, of its findings' spans, each from the pass that found it to the pass that found it no longer
  holds, or to the window's end: a finding whose words changed is found again under a new id, for the same build.
- asks: the asks answered in the window (`ask.<word>`): how many, the minutes from the wait's start to the word,
  median, per person who answered, and per kind of exit (the word the ask waited for) the share given unchanged: the
  word equals the reply the ask recommended. An ask recorded before asks kept their recommended reply is left out of
  that share.
- appetite: agent runs per phase above the phase's appetite (playbooks.yml), each run in the phase core.phases
  counts it to, per request a run in the window was for; beside them, the phase each of those runs' issues is in at
  the window's end, as the Projects page reads it (core.phases `where`). Not measured while no run in the window was
  on an issue with a playbook.
- rework: per playbook, the issues sent back in the window: the Reviewer asked for changes (`reviewer.changes`), or
  the issue entered a review state (lifecycle.yml: a state the reviewer owns) for the second time or more.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime

from mandately.core import appetite as appetites, asks, checks, control, intake, metrics, phases, plans, roles, shift
from mandately.core.engine import AGAIN, PASSED_ON
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.playbooks import KINDS, NOT_TYPED, book_of, work_kind
from mandately.core.policy import PolicySet
from mandately.core.roles import Role

LINES = [
    ("outcome_items", "Outcome items"),
    ("serves", "Work that serves an outcome"),
    ("mix", "Mix by run cost"),
    ("retyped", "Re-typed"),
    ("person_minutes", "Mix by people's minutes"),
    ("shifts", "Shifts"),
    ("past_pass", "Events past their expected pass"),
    ("cancels", "Cancels of serving work"),
    ("held_builds", "Builds waiting on a rollout or an outside party"),
    ("asks", "Asks"),
    ("appetite", "Phases past their appetite"),
    ("rework", "Rework by playbook"),
]
LABELS = dict(LINES)
# What each line reads, as the report names its source.
SOURCES = {
    "outcome_items": "the outcome lists on the requests, each item's live path, `outcomes.changed` and "
                     "`outcomes.agreed`",
    "serves": "agent runs with a cost, and what their issue serves (`checks.serves_outcome`)",
    "mix": "agent runs with a cost, the kind of work of their issue, and `mix.intent` in playbooks.yml",
    "retyped": "`kinds.retyped`",
    "person_minutes": "the asks people answered, their steps and their reviews, by the rule of oversight hours",
    "shifts": "`shift.raised`, `shift.ended` and the issues' moves",
    "past_pass": "the waits found with no live path (`checks.live_path`), and how each lapsed",
    "cancels": "the issues' moves to a cancelled state, and what they serve (`checks.serves_outcome`)",
    "held_builds": "the waits found on a rollout or an outside party (`checks.build_waits_on_building`)",
    "asks": "the asks answered (`ask.<word>`)",
    "appetite": "agent runs per phase (`core.phases`), and each phase's appetite in playbooks.yml",
    "rework": "`reviewer.changes` and the moves into a review state",
}
NO_PEOPLE_TIME = metrics.NO_PEOPLE_TIME
NO_RUNS = "No agent run finished in this window."
NO_PRICE = "No agent run that finished in this window has a price. It needs each model's price in prices.yml."
NO_PHASE = ("No agent run in this window was on an issue with a playbook. It needs a playbook on the issue, or on "
            "an issue above it.")
NO_APPETITE = "No phase of your playbooks has an appetite. It needs `appetite` on a phase in playbooks.yml."
NO_SHIFT = "No shift can be raised yet. It needs triggers in shift.yml, and a control issue the watch reads."
NO_REVIEW = ("Nothing marks a review. It needs a state the reviewer owns in lifecycle.yml, or a Reviewer in "
             "people.yml.")
NO_ASKS = "No ask was answered in this window."
NO_DEFAULT = "Its asks carry no recommended reply. Asks keep it from this version of Mandately on."
NO_CANCEL_REASON = "The board records no reason for a cancel."
NO_LIST = "No request of this project carries its outcome list yet. A request takes it when it is released."
NOT_SERVED = "not served"
STATES = (checks.DONE, checks.IN_WORK, checks.WAITING, "dropped", NOT_SERVED)
SERVES_KEYS = (checks.SERVES_OUTCOME, checks.SERVES_STANDING, "neither", "no issue")
BOARD = ("request", "build")


@dataclass(frozen=True)
class Scope:
    project: str | None             # a board project; None for issues with no project
    listed: bool = False            # the project has an outcome list (an `## Outcomes` block)


def _in(at: datetime, since: datetime, until: datetime) -> bool:
    return since <= at < until


def _median(xs: list[float], nd: int = 0) -> float | None:
    return round(statistics.median(xs), nd) if xs else None


def _key(row_id: str) -> str:
    return row_id.removeprefix("board:").split("/", 1)[0]


def _issue(row: Row, ledger: Ledger) -> Row | None:
    """The board issue a row belongs to: itself, or the issue a run, an ask or a step refs."""
    if row.kind in BOARD:
        return row
    ref = next((r for r in row.refs if r.startswith("board:")), None)
    return ledger.get(ref) if ref else None


def _project(row: Row | None) -> str | None:
    return str(row.data["project"]) if row is not None and row.data.get("project") else None


def _own(req: Row, policy: PolicySet, listed: list[str]) -> str | None:
    """The outcome item a request's own `serves` names, as filed: its number read in the list the request agreed, else
    in its project's list now (`listed`). None for a request neither shaped with a list (released while its project
    had one) nor done, or one that names no item."""
    n = str((req.data.get("metadata") or {}).get(intake._serves_mark(policy)) or "")
    shaped = (req.data.get("outcomes") or {}).get("agreed")
    ok = n.isdigit() and (shaped or req.closed is not None and req.state == policy.done_state)
    return (shaped or listed)[int(n) - 1] if ok and 0 < int(n) <= len(shaped or listed) else None


def _line(key: str, scope: Scope | None, since: datetime, until: datetime, value: dict | None = None,
          not_measured: str | None = None, **extra) -> dict:
    return {"key": key, "label": LABELS[key], "project": scope.project if scope else None,
            "since": since.isoformat(), "until": until.isoformat(), "source": SOURCES[key], "value": value,
            "not_measured": not_measured, **extra}


# --- scopes -----------------------------------------------------------------------------------------------------------
def scopes(ledger: Ledger, since: datetime, until: datetime) -> list[Scope]:
    """The projects a report shows: each with work on the ledger in the window, and each with an outcome list and a
    request shaped with its list that was open in the window. In name order, issues with no project last."""
    seen: set[str | None] = set()
    cache: dict[str, str | None] = {}
    for t in ledger.transitions(since=since):
        if t.at >= until or t.row_id in cache:
            continue
        row = ledger.get(t.row_id)
        cache[t.row_id] = _project(_issue(row, ledger)) if row else None
        if row is not None and (row.kind in BOARD or _issue(row, ledger) is not None):
            seen.add(cache[t.row_id])
    shaped = {str(_project(r)) for r in ledger.rows(kind="request")
              if r.data.get("outcomes") and _project(r) and (r.closed is None or r.closed >= since)
              and r.opened < until}
    seen |= shaped
    listed = {p for p in seen if p and checks.outcome_list(p, ledger)}
    return sorted((Scope(p, p in listed) for p in seen), key=lambda s: (s.project is None, s.project or ""))


def _in_scope(row: Row | None, scope: Scope) -> bool:
    return _project(row) == scope.project


# --- outcome items ----------------------------------------------------------------------------------------------------
def outcome_items(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, scope: Scope, now: datetime,
                  register: list[Role] | None = None) -> dict:
    """Where each outcome item of the project stands now (`path_state`), and each change to the list in the
    window with whose word it was. The items are those agreed on the project's requests that carry a plan (on all
    its requests while none does), each once, that its list on the board still names; an item is served by the plan
    items of every request that names it, and by a request of the project whose plan serves no item when its own
    `serves` names it (`_own`: one planned without naming an item, or done before any plan, as STK-809 and STK-4029
    were), and dropped once a person's word let it go on one of them. A plan line for the request itself serves what the
    request's own `serves` names, when that is an item of the list (STK-4451's line said 5, its `serves` 8). At the last
    stage (playbooks.yml `projects.stages`, such as retire: no `exit` and none after it), an item no done issue serves is
    dropped, by the word that moved the project there (`by`, its row's last move); a stage before the last with no
    `exit` is a dead end (playbooks `stuck`), which drops nothing. A request counts in the project it is in now,
    not the one it was shaped in (STK-3126 and STK-4351 put their lists on the projects they had left)."""
    mine = [r for r in ledger.rows(kind="request") if _project(r) == scope.project]
    reqs = sorted((r for r in mine if r.data.get("outcomes")), key=lambda r: r.id)
    as_of = min(until, now)
    if not reqs:
        return _line("outcome_items", scope, since, until, not_measured=NO_LIST, as_of=as_of.isoformat())
    today = as_of.date().isoformat()
    planned = [r for r in reqs if plans.items(r)]
    listed = checks.outcome_list(scope.project, ledger)
    agreed = [o for o in dict.fromkeys(o for r in planned or reqs for o in r.data["outcomes"].get("agreed") or [])
              if not listed or o in listed]     # a list a request kept from another project is not this one's
    dropped = {o for r in planned or reqs for o in r.data["outcomes"].get("dropped") or []}
    serving: dict[str, list[Row]] = {o: [] for o in agreed}

    def says(i: plans.Item, req: Row) -> str | None:   # a plan line for the request itself: its own `serves` first
        own = _own(req, policy, listed or []) if i.key.upper() == _key(req.id).upper() else None
        return own if own in serving else checks.serving(i, req.data.get("outcomes") or {}, policy)
    for req in planned:
        for i in plans.items(req):
            o, row = says(i, req), ledger.get(f"board:{i.key}")
            if o in serving and row is not None and row not in serving[o]:
                serving[o].append(row)
    for req in mine:
        if not any(says(i, req) in serving for i in plans.items(req)) \
                and (o := _own(req, policy, listed or [])) in serving and req not in serving[o]:
            serving[o].append(req)
    st = policy.playbooks.stage(at := checks.stage(scope.project, ledger)) if policy.playbooks else None
    moved = next((t.reason for t in sorted(ledger.transitions(f"{checks.PROJECT}{scope.project}"), key=lambda t: t.at,
                                           reverse=True) if t.to_state == at), "") \
        if st and not st.exit and policy.playbooks.next_stage(at) is None else None   # the last: a dead end drops none
    counts = {s: 0 for s in STATES}
    items, waits = [], []
    for o in agreed:
        served = serving[o]
        if o in dropped or moved is not None and not any(r.state == policy.done_state for r in served):
            state = "dropped"           # let go by a person's word, or by the one that moved it to its last stage
        elif all(r.closed is not None and r.state != policy.done_state for r in served):
            state = NOT_SERVED                  # nothing serves it, or each item that did was cancelled: check 1's
        else:
            state, on = checks.path_state(served, reqs[0], policy, ledger, today, register, own=False)
            waits += [{"item": o, "issue": _key(r.id), "on": _wait_words(w)} for r, w in on]
        counts[state] += 1
        items.append({"item": o, "state": state, "served_by": [_key(r.id) for r in served],
                      **({"by": moved} if moved and o not in dropped and state == "dropped" else {})})
    changes = []
    for req in reqs:
        for t in ledger.transitions(req.id, since=since):
            if t.at < until and t.rule in ("outcomes.changed", "outcomes.agreed"):
                changes.append({"request": _key(req.id), "at": t.at.isoformat(), "rule": t.rule,
                                "by": _whose_word(t, ledger), "reason": t.reason})
    changes.sort(key=lambda c: (c["at"], c["request"]))
    return _line("outcome_items", scope, since, until, {"counts": counts, "items": items, "waits": waits,
                                                        "changes": changes,
                                                        "requests": [_key(r.id) for r in planned or reqs]},
                 as_of=as_of.isoformat())


def _wait_words(w: checks.Wait) -> str:
    """What a wait is on, in a few words: its own words, else the issues it comes after, with the day it should
    pass."""
    on = w.text or (f"after {', '.join(w.issues)}" if w.issues else "")
    day = f"by {checks._day(max(w.days))}" if w.days else ""
    return ", ".join(x for x in (on, day) if x) or "an event with no owner"


def _whose_word(t: Transition, ledger: Ledger) -> str | None:
    """The person whose word a change to the list was (`outcomes.agreed` names the word it acted on in its data's
    `word`, core.checks `answers`, and a change from the Projects page, core.projects, is recorded as its person); None
    for a change the board did not say who made (`outcomes.changed` by the watch)."""
    if t.rule == "outcomes.changed" and t.actor_type == "person":
        return t.actor
    said = t.data.get("word") if t.rule == "outcomes.agreed" else None
    if not said:
        return None
    word = next((w for w in ledger.transitions(since=t.at) if w.event == said and
                 (w.rule.startswith("command.") or w.rule == checks.DROPPED)), None)
    return word.actor if word else None


# --- run cost: what it serves, and the mix ----------------------------------------------------------------------------
def _runs(ledger: Ledger, since: datetime, until: datetime, scope: Scope) -> list[tuple[Row, Row | None]]:
    """The agent runs that finished in the window in the scope, each with its issue (None when it has none)."""
    return [(r, issue) for r in ledger.rows(kind="run") if r.closed is not None and _in(r.closed, since, until)
            and _in_scope(issue := _issue(r, ledger), scope)]


def _priced(runs: list[tuple[Row, Row | None]]) -> tuple[list[tuple[Row, Row | None]], int, str | None]:
    """(the priced runs, how many have usage but no price, why the line is not measured or None)."""
    priced = [(r, i) for r, i in runs if r.cost is not None]
    unpriced = sum(1 for r, _ in runs if r.cost is None and r.data.get("usage"))
    why = NO_RUNS if not runs else NO_PRICE if not priced else None
    return priced, unpriced, why


def serves(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, scope: Scope,
           register: list[Role] | None = None) -> dict:
    """The run cost of work that serves an outcome or a standing row, against work that serves neither."""
    priced, unpriced, why = _priced(_runs(ledger, since, until, scope))
    if why:
        return _line("serves", scope, since, until, not_measured=why)
    cost = {k: 0.0 for k in SERVES_KEYS}
    said: dict[str, str | None] = {}
    for run, issue in priced:
        if issue is None:
            cost["no issue"] += run.cost
            continue
        if issue.id not in said:
            said[issue.id] = checks.serving_what(issue, policy, ledger, register)
        cost[said[issue.id] or "neither"] += run.cost
    total = sum(cost.values())
    served = cost[checks.SERVES_OUTCOME] + cost[checks.SERVES_STANDING]
    return _line("serves", scope, since, until, {"cost": {k: round(v, 6) for k, v in cost.items()},
                                                 "total": round(total, 6),
                                                 "share": round(served / total, 2) if total else None,
                                                 "runs": len(priced), "unpriced_runs": unpriced,
                                                 "currency": policy.currency})


def kind_of(row: Row, ledger: Ledger) -> str:
    """An issue's kind of work: its own, else the nearest issue above it with one; `not typed` when none has one."""
    seen, cur = set(), row
    while cur is not None and cur.id not in seen:
        seen.add(cur.id)
        kind = work_kind(cur.data.get("work_kind"))
        if kind != NOT_TYPED:
            return kind
        parent = cur.data.get("parent")
        cur = ledger.get(f"board:{str(parent).upper()}") if parent else None
    return NOT_TYPED


def mix(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, scope: Scope) -> dict:
    """The run cost by kind of work, as shares, beside the owner's intent."""
    intent = dict(policy.playbooks.intent) if policy.playbooks else {}
    priced, unpriced, why = _priced(_runs(ledger, since, until, scope))
    if why:
        return _line("mix", scope, since, until, not_measured=why, intent=intent)
    cost = {k: 0.0 for k in (*KINDS, NOT_TYPED)}
    for run, issue in priced:
        cost[kind_of(issue, ledger) if issue is not None else NOT_TYPED] += run.cost
    total = sum(cost.values())
    return _line("mix", scope, since, until, {"cost": {k: round(v, 6) for k, v in cost.items()},
                                              "share": {k: round(v / total, 2) if total else None
                                                        for k, v in cost.items()},
                                              "total": round(total, 6), "runs": len(priced),
                                              "unpriced_runs": unpriced, "currency": policy.currency},
                 intent=intent)


def retyped(ledger: Ledger, since: datetime, until: datetime, scope: Scope) -> dict:
    """The issues whose kind of work changed in the window, each once, with each of its changes, in the order of
    their first change."""
    found: dict[str, list[dict]] = {}
    for t in ledger.transitions(since=since):
        if t.at < until and t.rule.split("@", 1)[0] == "kinds.retyped" and _in_scope(ledger.get(t.row_id), scope):
            found.setdefault(_key(t.row_id), []).append({"at": t.at.isoformat(), "reason": t.reason})
    issues = [{"issue": k, "changes": v} for k, v in sorted(found.items(), key=lambda kv: (kv[1][0]["at"], kv[0]))]
    return _line("retyped", scope, since, until, {"count": len(issues), "issues": issues})


def person_minutes(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, scope: Scope) -> dict:
    """The mix by people's minutes: the minutes of oversight hours (core.metrics `oversight`) in the window, by the
    kind of work of the issue each was for."""
    minutes = {k: 0.0 for k in (*KINDS, NOT_TYPED)}
    found = [(o, issue) for o in metrics.oversight(policy, ledger, since, until)
             if _in_scope(issue := ledger.get(f"board:{o['issue']}") if o["issue"] else None, scope)]
    for o, issue in found:
        minutes[kind_of(issue, ledger) if issue is not None else NOT_TYPED] += o["minutes"]
    if not found:
        return _line("person_minutes", scope, since, until, not_measured=NO_PEOPLE_TIME)
    total = sum(minutes.values())
    return _line("person_minutes", scope, since, until, {"minutes": {k: round(v, 1) for k, v in minutes.items()},
                                                         "share": {k: round(v / total, 2) if total else None
                                                                   for k, v in minutes.items()},
                                                         "total": round(total, 1), "acts": len(found)})


# --- shifts -----------------------------------------------------------------------------------------------------------
def shifts(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, now: datetime) -> dict:
    """Each shift raised in the window, by trigger, how long it lasted (still standing: to the window's end), and the
    issues that changed state while it stood, by kind of work."""
    raised, ended = {}, {}
    for t in ledger.transitions():
        step = shift.step_of(t)
        if step is not None:
            (raised if step[2] == "raised" else ended).setdefault((t.row_id, step[0], step[1]), t)
    if not raised and (policy.shift is None or not policy.shift.triggers or control.at_issue(ledger) is None):
        return _line("shifts", None, since, until, not_measured=NO_SHIFT)
    end_of_window = min(until, now)
    found = []
    for (on, trigger, subject), t in sorted(raised.items(), key=lambda kv: kv[1].at):
        if not _in(t.at, since, until):
            continue
        stop = ended.get((on, trigger, subject))
        end = stop.at if stop is not None and stop.at < until else end_of_window
        moved = _moved(ledger, t.at, end, on)
        found.append({"trigger": trigger, "subject": subject, "raised": t.at.isoformat(),
                      "ended": stop.at.isoformat() if stop is not None and stop.at < until else None,
                      "hours": round(max(0.0, (end - t.at).total_seconds() / 3600), 1),
                      "kept_moving": len(moved),
                      "by_kind": {k: n for k in (*KINDS, NOT_TYPED) if (n := sum(1 for x in moved if x == k))}})
    return _line("shifts", None, since, until, {"count": len(found), "hours": round(sum(s["hours"] for s in found), 1),
                                                "shifts": found})


def _moved(ledger: Ledger, start: datetime, end: datetime, control: str) -> list[str]:
    """The kind of work of each issue that changed state in [start, end), the control issue left out."""
    ids = {t.row_id for t in ledger.transitions(since=start)
           if t.at < end and t.row_id != control and t.from_state is not None and t.to_state != t.from_state}
    rows = [r for rid in sorted(ids) if (r := ledger.get(rid)) is not None and r.kind in BOARD]
    return [kind_of(r, ledger) for r in rows]


# --- live paths and waits ---------------------------------------------------------------------------------------------
def past_pass(ledger: Ledger, since: datetime, until: datetime, scope: Scope) -> dict:
    """The issues check 2 found in the window with no live path because the day their wait should pass went by
    (`Finding.lapse` PAST); beside them, those whose wait names no owner or no day it should pass, and the findings
    recorded before a finding kept its lapse, apart. An issue found on both counts on both, once each."""
    lapses = checks.lapses_found(ledger)
    past, others, unknown = set(), set(), 0
    for t in ledger.transitions(since=since):
        if t.at >= until or t.verdict != "ask" or not t.rule.startswith(f"checks.{checks.LIVE}@") or \
                not _in_scope(ledger.get(t.row_id), scope):
            continue
        lapse = lapses.get(t.event)
        if lapse is None:
            unknown += 1                        # recorded before a finding kept its lapse
        else:
            (past if lapse == checks.PAST else others).add(_key(t.row_id))
    return _line("past_pass", scope, since, until, {"count": len(past), "issues": sorted(past),
                                                    "others": len(others), "other_issues": sorted(others),
                                                    "without_lapse": unknown})


def cancels(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, scope: Scope,
            register: list[Role] | None = None) -> dict:
    """The issues that serve an outcome or a standing row cancelled in the window. Their reason is not measured."""
    found = set()
    for t in ledger.transitions(since=since):
        if t.at >= until or t.to_state == t.from_state or t.to_state == policy.done_state or \
                not policy.terminal(t.to_state):
            continue
        row = ledger.get(t.row_id)
        if row is not None and row.kind in BOARD and _in_scope(row, scope) and \
                checks.serving_what(row, policy, ledger, register) is not None:
            found.add(_key(row.id))
    return _line("cancels", scope, since, until, {"count": len(found), "issues": sorted(found)},
                 note=NO_CANCEL_REASON)


def held_builds(ledger: Ledger, since: datetime, until: datetime, scope: Scope, now: datetime) -> dict:
    """The builds check 3 found waiting on a rollout or an outside party that waited during the window, each once,
    and for how long in the window: the union of its findings' spans, each from the pass that found it to the pass that
    found it no longer holds, or to the window's end. A finding whose words changed is found again under a new id; its
    build still counts once, and once under each wait it was found on."""
    kinds = checks.waits_found(ledger)
    end_of_window = min(until, now)
    found: dict[str, dict] = {}
    unknown = 0
    for t in ledger.transitions():
        if t.at >= until or t.verdict != "ask" or not t.rule.startswith(f"checks.{checks.BUILDS}@") or \
                not _in_scope(ledger.get(t.row_id), scope):
            continue
        kept = kinds.get(t.event)
        closed = datetime.fromisoformat(kept["closed"]) if kept and kept.get("closed") else None
        if closed is not None and closed < since:
            continue
        if kept is None:
            unknown += 1                    # recorded before a finding kept its wait
            continue
        if kept["wait"] not in (checks.ROLLOUT, checks.OUTSIDE):
            continue
        b = found.setdefault(_key(t.row_id), {"waits": [], "found": t.at, "spans": [], "closed": [], "open": False})
        b["waits"] += [] if kept["wait"] in b["waits"] else [kept["wait"]]
        end = closed if closed is not None and closed < end_of_window else end_of_window
        b["spans"].append((max(t.at, since), end))
        if closed is None or closed >= end_of_window:
            b["open"] = True
        else:
            b["closed"].append(closed)
    held = []
    for key, b in sorted(found.items(), key=lambda kv: (kv[1]["found"], kv[0])):
        held.append({"issue": key, "waits": [w for w in (checks.ROLLOUT, checks.OUTSIDE) if w in b["waits"]],
                     "found": b["found"].isoformat(),
                     "closed": None if b["open"] else max(b["closed"]).isoformat(),
                     "hours": round(_union_hours(b["spans"]), 1)})
    by = {w: sum(1 for h in held if w in h["waits"]) for w in (checks.ROLLOUT, checks.OUTSIDE)}
    return _line("held_builds", scope, since, until, {"count": len(held), "by_wait": by,
                                                      "hours": round(sum(h["hours"] for h in held), 1),
                                                      "builds": held, "without_wait": unknown})


def _union_hours(spans: list[tuple[datetime, datetime]]) -> float:
    """The hours the spans cover, each hour once, however they overlap."""
    total, reached = 0.0, None
    for start, end in sorted(s for s in spans if s[1] > s[0]):     # each span adds what lies past those before it
        total += max(0.0, (end - max(start, reached or start)).total_seconds())
        reached = max(end, reached or end)
    return total / 3600


# --- asks -------------------------------------------------------------------------------------------------------------
def _exit(row: Row) -> str:
    """The kind of exit an ask waited for: the word it asks for (the owner's is `go`), or an agent's ask's kind."""
    return str(row.data.get("needs")) if row.data.get("asked_by") else asks.word(str(row.data.get("needs") or ""))


def ask_lines(ledger: Ledger, since: datetime, until: datetime, scope: Scope) -> dict:
    """The asks answered in the window: how many, minutes to the word (median), per person who answered, and per kind
    of exit the share given unchanged."""
    answered = []
    for r in ledger.rows(kind="ask"):
        said, word = r.data.get("said_at"), r.data.get("word")
        if not said or not word or not _in(datetime.fromisoformat(said), since, until) or \
                not _in_scope(_issue(r, ledger), scope):
            continue
        minutes = (datetime.fromisoformat(said) - datetime.fromisoformat(r.data["waiting_since"])).total_seconds() / 60
        rec = r.data.get("recommended")
        if "took" in r.data and r.data["took"] is None:
            rec = None                          # a reply that took none of its replies: given unchanged or not, unknown
        answered.append({"by": str(r.data.get("by") or ""), "exit": _exit(r), "minutes": max(0.0, minutes),
                         "unchanged": None if not rec else asks.norm(str(word)) == asks.norm(str(rec))})
    if not answered:
        return _line("asks", scope, since, until, not_measured=NO_ASKS)

    def share(xs: list[dict]) -> dict:
        known = [a["unchanged"] for a in xs if a["unchanged"] is not None]
        return {"asks": len(xs), "with_default": len(known), "unchanged": sum(known),
                "share": round(sum(known) / len(known), 2) if known else None,
                "not_measured": None if known else NO_DEFAULT}
    people = {p: {"asks": len(xs), "minutes_median": _median([a["minutes"] for a in xs])}
              for p in sorted({a["by"] for a in answered}) if (xs := [a for a in answered if a["by"] == p])}
    exits = {e: share([a for a in answered if a["exit"] == e]) for e in sorted({a["exit"] for a in answered})}
    return _line("asks", scope, since, until, {"asks": len(answered),
                                               "minutes_median": _median([a["minutes"] for a in answered]),
                                               **{k: v for k, v in share(answered).items() if k != "asks"},
                                               "people": people, "exits": exits})


# --- appetite and rework ----------------------------------------------------------------------------------------------
def appetite(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, scope: Scope,
             register: list[Role] | None = None) -> dict:
    """Agent runs per phase above its appetite, by the phase each run counts to (core.phases `run_phase`): each request
    of the scope that an agent run finished in the window was for (core.checks `request_of`), with an appetite in its
    playbook, and its counted runs opened before the window's end, on it and on every issue under it, against each
    phase's appetite. Beside them, each issue those runs were on, with the phase it is in at the window's end
    (core.phases `where`), the answer the Projects page gives."""
    books = policy.playbooks.playbooks.values() if policy.playbooks else ()
    if not any(ph.appetite for pb in books for ph in pb.phases):
        return _line("appetite", scope, since, until, not_measured=NO_APPETITE)
    ran = [(r, i) for r, i in _runs(ledger, since, until, scope) if i is not None and not metrics.woken_by_word(r)]
    if not ran:
        return _line("appetite", scope, since, until, not_measured=NO_RUNS)
    register = roles.pack() if register is None else register
    planners = {a.lower() for a in plans.planners(register)}
    s = phases.seen(ledger)
    at = {}
    for _, issue in ran:
        if _key(issue.id) not in at and (w := phases.where(issue, policy, ledger, until, s)) is not None:
            at[_key(issue.id)] = w
    if not at:
        return _line("appetite", scope, since, until, not_measured=NO_PHASE)
    req_of: dict[str, Row | None] = {}

    def request(row: Row) -> Row | None:
        if row.id not in req_of:
            req_of[row.id] = checks.request_of(row, policy, ledger, register)
        return req_of[row.id]
    mine = {req.id for _, i in ran if (req := request(i)) is not None}
    runs: dict[str, dict[str, int]] = {}
    for r in metrics.counted_runs(ledger):
        row = s.boards.get(metrics.run_issue(r))
        req = request(row) if row is not None and r.opened < until else None
        if req is not None and req.id in mine:
            phase = phases.run_phase(r, row, policy, ledger, planners, s)
            runs.setdefault(req.id, {}).setdefault(phase, 0)
            runs[req.id][phase] += 1
    reqs = []
    for rid in sorted(mine):
        req = ledger.get(rid)
        book = book_of(req.data.get("playbook"), policy.playbooks)
        own = appetites.budget(book, policy)
        if own is None or checks.standing(req, policy):
            continue
        n = runs.get(rid, {})
        reqs.append({"request": _key(rid), "playbook": book,
                     "runs": {p: n.get(p, 0) for p in own}, "appetite": own,
                     "past": {p: n.get(p, 0) - a for p, a in own.items() if n.get(p, 0) > a}})
    return _line("appetite", scope, since, until, {
        "count": sum(1 for r in reqs if r["past"]), "requests": reqs,
        "issues": [{"issue": k, "playbook": w.playbook, "phase": w.now, "closed": w.closed}
                   for k, w in sorted(at.items())]})


def _entered(t, review: set[str]) -> bool:
    """Did `t` move work into a review state, other than a pass moving it on to the next (core.engine `PASSED_ON`) or a
    push moving it back to the step its merge check waits at (`AGAIN`): neither is a send-back?"""
    return t.to_state in review and t.from_state != t.to_state and t.rule not in (PASSED_ON, AGAIN)


def rework(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, scope: Scope) -> dict:
    """The issues sent back in the window, per playbook: the Reviewer asked for changes, or the issue entered a review
    state for the second time or more: the states a review is given in are those the reviewer owns, and lifecycle.yml's
    review states (STK-3590)."""
    review = {s for states in (policy.states, policy.build_states) for s, spec in states.items()
              if (spec or {}).get("owner") == "reviewer"} | \
        {rs.state for kind in ("request", "build") for rs in policy.review_states(kind) if rs.state}
    if not review and not policy.reviewers:
        return _line("rework", scope, since, until, not_measured=NO_REVIEW)
    books = policy.playbooks.playbooks if policy.playbooks else {}
    sent: dict[str, str] = {}
    candidates = {t.row_id for t in ledger.transitions(since=since) if t.at < until and
                  (t.rule.startswith("reviewer.changes") or _entered(t, review))}
    for rid in sorted(candidates):
        row = ledger.get(rid)
        if row is None or row.kind not in BOARD or not _in_scope(row, scope):
            continue
        entries = 0
        back = False
        for t in ledger.transitions(rid):
            if t.at >= until:
                break
            if _entered(t, review):
                entries += 1
                back = back or entries >= 2 and t.at >= since
            back = back or t.rule.startswith("reviewer.changes") and t.at >= since
        if back:
            book = book_of(row.data.get("playbook"), policy.playbooks)
            sent[_key(rid)] = book if book in books else NOT_TYPED
    by = {b: n for b in sorted(set(sent.values())) if (n := sum(1 for x in sent.values() if x == b))}
    return _line("rework", scope, since, until, {"count": len(sent), "by_playbook": by, "issues": sorted(sent)})


# --- the lines --------------------------------------------------------------------------------------------------------
def lines(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, now: datetime,
          register: list[Role] | None = None) -> dict:
    """Every line for the window: the shifts once, for every project, then each scope's lines in LINES order (outcome
    items only for a project with an outcome list). What `mand report` and `mand headline` print."""
    out = []
    for s in scopes(ledger, since, until):
        ls = [outcome_items(policy, ledger, since, until, s, now, register)] if s.listed else []
        ls += [serves(policy, ledger, since, until, s, register), mix(policy, ledger, since, until, s),
               retyped(ledger, since, until, s), person_minutes(policy, ledger, since, until, s),
               past_pass(ledger, since, until, s), cancels(policy, ledger, since, until, s, register),
               held_builds(ledger, since, until, s, now), ask_lines(ledger, since, until, s),
               appetite(policy, ledger, since, until, s, register), rework(policy, ledger, since, until, s)]
        out.append({"project": s.project, "outcome_list": s.listed, "lines": ls})
    return {"since": since.isoformat(), "until": until.isoformat(), "as_of": min(until, now).isoformat(),
            "currency": policy.currency, "shifts": shifts(policy, ledger, since, until, now), "scopes": out}
