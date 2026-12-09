# SPDX-License-Identifier: BUSL-1.1
"""Cracks: open work no rule will move (STK-3306). Each person's Inbox text (cli/waiting) lists them for the owner,
and `mand health` names the cases it has no finding for.

Ported from the control plane's reader of what waits on a person (cp/steps/needs_you.py at ec376dc, line 11: "crack:
nobody will move it: a machine's wait past its due, or work no rule routes"; `row_move`, `script_move` and
`in_flight_bucket`). Each case reads the rule that would move the work, never a copy of it:

- closed_parent: open work under a closed issue that is still its item, or that intake never routed: dispatch gives
  out nothing of closed work (core.dispatch), and nothing asks for the release of an item. Not while someone holds it,
  nor while its marks name a wait (`parked`, `waits_on`). Intake routes a sub-issue a request of
  its own when its parent closes and on each of its own events (core.intake `orphaned`, `plans_under`), so this is
  work no event has reached since: under a parent that closed before the ledger began, or before that rule did
  (STK-3449: twelve such issues on 2026-11-13, two of them on `mand health`). The control plane's close named each
  part still open under closed work (`held`, its cp/intake.py:2122 `board_close`).
- unplanned_parent: an open, released item (intake's route `item`) that nobody holds, under a parent with no plan on the
  ledger that the plan handoff (core.dispatch `unplanned`) will never give out (host-session work, an item, an ask or a
  step, standing work a `standing` row names by its key or says has an agent of its own, `own_agent`, the control
  issue, or a closed issue). Dispatch gives out only
  a plan's items (core.dispatch), so nobody gives it out.
- no_taker: released work dispatch gives to no agent, in dispatch's own words: a request with no plan whose planning
  role has no agent (`dispatch.plan_gap`), standing work a row finds by who filed it and its title without
  `own_agent` included, which goes to plan as released work does (core.dispatch `own_agent`; until STK-4390 it was
  excused as standing work), or a plan's item whose role takes no items, whose routing row names no agent,
  whose role's agent is not on the board (`dispatch.item_role`, `no_agent`), or that is a sub-issue of another issue
  (`dispatch.elsewhere`). A `hold`, a `stop` or a `pause` on the control issue, a seat at its usage limit and a full
  agent are waits, not cracks: dispatch gives the work once they end. The board's agents are read only when the caller
  hands them in (`agents`); without the register, neither is read.
- unmapped: an open sub-issue that an adoption put on its request's plan (core.plans `adopt`, STK-3230) but could not
  map, in the words of lifecycle.yml `adoption`'s row that decided: no role can be read from it, or a person or an agent
  holds it, so it is on the plan for no agent; or its `after` names work outside the request, while that work is open.
  One list across requests, which the adoption made once: it goes once the plan names a role for it (the `plan` tool
  by its key), the outside work closes, or it closes. The control plane skipped such a child with one mention of its
  Conductor each (cp/steps/dispatch.py:677-689); a list for a person is new.
- unrouted: an open issue intake never routed (no `route` on its row: no event reached it since routes were kept,
  STK-2686), which the board's read of one issue (core.watch `_reads`) found no such issue for, so nothing will route
  it: nothing gives it out or asks for its release. The watch reads each such row once and intake routes it from what
  the board says (STK-3231: 27 rows on 2026-11-13, STK-3449's closing note); what that read cannot route is listed
  once, as `unmapped` is, until an event of the issue routes it. The control plane routed every open issue on every
  pass from the board's list (cp/intake.py:657-699); one the board no longer listed it never read: a list is new.
- unstarted: an item or a mention that started no run (core.starts) whose retries started none either (lifecycle.yml
  `run.starts`), `every_min` after the last: the control plane's "released build: its dispatch retries and stall are
  spent and no run started".
- unadmitted: released work the live admission holds because a selection row needs a fact Mandately cannot read
  (`data.admission`, verdict `not_compared`): the control plane's "released and never admitted".
- late: a wait past its state's `timeout_h` (core.timeouts `late`) that is a machine's or an agent's, not a person's
  (`timeouts.on_a_person`; a person's late wait is on the Inbox as its ask, needs_you.py:70). Not while a sub-issue of
  it is moving (an agent's run on it is live, or it moved within the grace), and not while it is a plan's item that
  dispatch has an agent for and has not given yet: a queue at its cap, not work nobody moves (needs_you.py:405-411).

An issue whose marks say in words what it waits on (`waits_on`, or a park) is no `unplanned_parent`, `no_taker` or
`unmapped` crack: someone said why nothing gives it out yet (STK-4118: STK-2883's `waiting_on` named STK-2618 while
`mand health` said no rule gives it out). The control plane read such an issue as parked, deliberately waiting, before
it read any crack (cp/steps/needs_you.py:9, "parked ... metadata `parked`, `waiting_on` someone else").

Each case but `late` is a crack once the issue has been quiet for lifecycle.yml `cracks.after_min` (the control plane's
NA_GRACE_MIN, 25 minutes): a run that just ended hands over to the next in a few minutes. Not while an open change
names it, nor while the host session that took it holds it (lifecycle.yml `cracks.session_min`, core.needs_you
`changing` and `held`, STK-5191), which also count as a sub-issue moving for `late`. Quiet since is the row's
last event (`Row.updated`). A late wait is past its own time already. One crack per issue, the first case in CASES
order, oldest quiet first. Nothing here writes.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from mandately.core import asks, checks, control, dispatch, plans, starts, timeouts, waits
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import PolicySet
from mandately.core.roles import Role

CASES = ("closed_parent", "unplanned_parent", "no_taker", "unmapped", "unrouted", "unstarted", "unadmitted", "late")
OWN = ("closed_parent", "unplanned_parent", "no_taker", "unmapped", "unrouted")     # the cases no other `mand health`
#                                                                                     finding names
#                                                                                     (core.health `cracks`)
SAID = ("unplanned_parent", "no_taker", "unmapped")    # not a crack while its marks say what it waits on (`_said_wait`)
NOT_PLANNED = {"host": "host-session work", "item": "an item", "ask": "an ask", "step": "a step"}


@dataclass(frozen=True)
class Crack:
    issue: str                  # the board issue's key
    title: str
    why: str                    # why no rule moves it, in a few words
    since: datetime             # quiet since: the issue's last event
    case: str                   # one of CASES


def find(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None = None,
         agents: dict[str, Actor] | None = None, control_issue: str | None = None) -> list[Crack]:
    """Every crack at `now`, oldest quiet first (the module's docstring). `register`: the team's roles, else the cases
    that read them are left out; `agents`: the board's agents by name in lower case (`dispatch.agents_of`), else
    whether a role's agent is on the board is not read; `control_issue`: its key, never given to plan."""
    control_issue = control_issue or control.at_issue(ledger)
    found: dict[str, Crack] = {}
    quiet = [*_closed_parents(policy, ledger, now), *_unplanned_parents(policy, ledger, control_issue, now),
             *(_no_taker(policy, ledger, register, agents, control_issue, now) if register is not None else []),
             *((row, f"{req.id.removeprefix('board:')}'s adoption could not map it: {why}", "unmapped")
               for req, row, why in plans.unmapped(ledger)),
             *_unrouted(ledger), *_unstarted(policy, ledger, now), *_unadmitted(ledger)]
    today, moving = now.date().isoformat(), _moved(policy, ledger, now)
    for row, why, case in quiet:
        if now - row.updated >= policy.crack_after and not (case in SAID and _said_wait(row, policy, ledger, today)) \
                and not moving(row):
            _keep(found, row, why, case)
    for row, why in _late(policy, ledger, now, register):
        _keep(found, row, why, "late")
    return sorted(found.values(), key=lambda c: (c.since, c.issue))


def _moved(policy: PolicySet, ledger: Ledger, now: datetime):
    """Whether something moves a row that no rule gives out: an open change names it, or the host session that took
    it holds it (core.needs_you `changing` and `held`, STK-5191)."""
    from mandately.core import needs_you            # it reaches core.dispatch, which this module reads
    changes = needs_you.changing(policy, ledger)
    return lambda row: row.id.removeprefix("board:").upper() in changes or needs_you.held(row, policy, ledger, now)


def _said_wait(row: Row, policy: PolicySet, ledger: Ledger, today: str) -> bool:
    """Do the issue's marks say in words what it waits on (`waits_on`, or a park): someone said why nothing gives it out
    yet, so it is a wait, not a crack (`SAID`)."""
    wait = checks.wait_of(row, policy, ledger, today)
    return wait is not None and bool(wait.text)


def _keep(found: dict[str, Crack], row: Row, why: str, case: str) -> None:
    key = row.id.removeprefix("board:")
    if key not in found or CASES.index(case) < CASES.index(found[key].case):
        found[key] = Crack(key, str(row.data.get("title") or ""), why, row.updated, case)


def _closed_parents(policy: PolicySet, ledger: Ledger, now: datetime) -> list[tuple[Row, str, str]]:
    """Open work under a closed issue that intake routed an item, or never routed, that nobody holds and that names
    no wait (the module's docstring; a wait as core.checks `wait_of` reads it)."""
    out = []
    for row in ledger.rows(kind="request", open_only=True):
        d, route = row.data, row.data.get("route") or {}
        parent = str(d.get("parent") or "")
        if row.closed is not None or not parent or route.get("kind") not in (None, "item") or d.get("assignee") or \
                d.get("dispatched") or d.get("planning") or asks.is_issue(row, policy):
            continue
        up = ledger.get(f"board:{parent}")
        if up is None or up.closed is None or checks.wait_of(row, policy, ledger, now.date().isoformat()) is not None:
            continue
        out.append((row, f"under {parent}, which closed: nothing gives out work left under closed work, and no event "
                         "has routed it a request of its own since", "closed_parent"))
    return out


def _unrouted(ledger: Ledger) -> list[tuple[Row, str, str]]:
    """Open issues intake never routed that the board's read found no such issue for (the module's docstring)."""
    from mandately.core import watch               # the watch reads this module
    read = ledger.marks(watch.READ)
    return [(r, "intake never routed it, and the board's read of it found no such issue: nothing gives it out or asks "
                "for its release", "unrouted")
            for r in ledger.rows(kind="request", open_only=True) if r.closed is None and r.id.startswith("board:") and "/" not in r.id
            and watch.ROUTE not in r.data and f"{watch.READ}{r.id.removeprefix('board:')}" in read]


def _open_items(ledger: Ledger) -> list[Row]:
    """Open items intake routed as items, that nobody holds and dispatch gave to nobody."""
    return [r for r in ledger.rows(kind="request", open_only=True) if r.closed is None and (r.data.get("route") or {}).get("kind") ==
            "item" and r.data.get("parent") and not r.data.get("assignee") and not r.data.get("dispatched")]


def never_planned(parent: Row, policy: PolicySet, control_issue: str | None) -> str | None:
    """Why the plan handoff (core.dispatch `unplanned`) never gives `parent` out, so it never has a plan, whoever holds
    it: None when it has one, when it went to an agent to plan, when intake has not routed it, or when it is a request
    (the handoff gives it once it is ready and nobody holds it, or whoever holds it plans it)."""
    d, route = parent.data, parent.data.get("route") or {}
    key = parent.id.removeprefix("board:")
    if d.get("plan") or dispatch.planning(parent) or not route:
        return None
    if parent.closed is not None:
        return "it closed"
    if route.get("kind") != "request":
        return f"it is {NOT_PLANNED.get(str(route.get('kind')), 'no request')}"
    if control_issue and key.upper() == control_issue.upper():
        return "it is the control issue"
    if dispatch.own_agent(parent, policy):
        return "it is standing work with an agent of its own"
    return None


def _unplanned_parents(policy: PolicySet, ledger: Ledger, control_issue: str | None,
                       now: datetime) -> list[tuple[Row, str, str]]:
    listed = {i.key.upper() for req in plans.planned(ledger) for i in plans.items(req)}
    out = []
    for row in _open_items(ledger):
        parent = str(row.data["parent"])
        p = ledger.get(f"board:{parent}")
        if p is None or row.id.removeprefix("board:").upper() in listed or \
                not dispatch.ready(row, parent, policy, ledger, now):
            continue                            # parent not read yet, a plan lists it (no_taker reads it), or it waits
        why = never_planned(p, policy, control_issue)
        if why:
            out.append((row, f"under {parent}, which has no plan and never gets one ({why}): dispatch gives out only "
                             "a plan's items", "unplanned_parent"))
    return out


def _no_taker(policy: PolicySet, ledger: Ledger, register: list[Role], agents: dict[str, Actor] | None,
              control_issue: str | None, now: datetime) -> list[tuple[Row, str, str]]:
    levers = control.levers(control.at_issue(ledger), ledger)
    if levers.held or levers.mode == "stop":
        return []                               # a person's word stops dispatch: a wait, not a crack
    out = []
    gap = dispatch.plan_gap(register, agents, policy)
    for req in ledger.rows(kind="request", open_only=True) if gap else ():    # dispatch `unplanned`: open work
        if dispatch.unplanned(req, policy, ledger, control_issue, now) and \
                levers.may_start(dispatch._class_of(req, ledger)):
            out.append((req, gap, "no_taker"))
    for req, item, row in _ungiven(policy, ledger, register, levers, now):
        rkey = req.id.removeprefix("board:")
        parent = row.data.get("parent")
        if str(parent or "").upper() != rkey.upper():
            out.append((row, dispatch.elsewhere(parent, rkey), "no_taker"))
            continue
        why = _item_gap(row, item, policy, register, agents)
        if why:
            out.append((row, why, "no_taker"))
    return out


def _ungiven(policy: PolicySet, ledger: Ledger, register: list[Role], levers: control.Levers, now: datetime):
    """(request, item, its row) for each plan item dispatch's pass reads and has not given: open, nobody holds it, its
    request and it ready, every `after` of it met as dispatch reads it (`dispatch._after_met`: for an `after_kind:
    code` item, another item's code live, not its close; STK-4305), and serving the outcome (one that serves nothing
    waits for a person's word, core.checks)."""
    for req in plans.planned(ledger):
        rkey = req.id.removeprefix("board:")
        if req.closed is not None or not dispatch.ready(req, req.data.get("parent"), policy, ledger, now) or \
                not levers.may_start(dispatch._class_of(req, ledger)):
            continue
        for item in plans.items(req):
            row = ledger.get(f"board:{item.key}") if item.role else None    # an adopted item for no agent: unmapped
            if row is None or row.closed is not None or not dispatch.givable(row, policy, ledger) or \
                    dispatch.assigned(row, ledger) or dispatch.planning(row):
                continue
            parent = row.data.get("parent")
            code = waits.for_code(row, policy)
            if str(parent or "").upper() == rkey.upper() and (
                    not dispatch.ready(row, parent, policy, ledger, now) or
                    not all(dispatch._after_met(k, rkey, code, req, policy, ledger) for k in item.after) or
                    not checks.serves(row, policy, ledger, register)):
                continue
            yield req, item, row


def _item_gap(row: Row, item: plans.Item, policy: PolicySet, register: list[Role],
              agents: dict[str, Actor] | None) -> str | None:
    """Why dispatch gives a ready item to no agent, in its own words; None when it has one."""
    routed = dispatch.item_role(row, item, policy, register)
    if isinstance(routed, str):
        return routed
    if agents is not None and dispatch.board_agent(routed[0], agents, policy) is None:
        return dispatch.no_agent(routed[0])
    return None


def _unstarted(policy: PolicySet, ledger: Ledger, now: datetime) -> list[tuple[Row, str, str]]:
    out, s = [], policy.run_starts
    after = {0: "", 1: ", nor after the one retry"}.get(s.retries, f", nor after its {s.retries} retries")
    for row, e in starts.missed(ledger):
        last = datetime.fromisoformat(e.get("retried") or e["since"])
        if starts.tries(e) >= s.retries and now - last >= timedelta(minutes=s.every_min if e.get("retried") else
                                                                     s.within_min):
            out.append((row, f"given to {e['name']} by {e['via']}, and no run started{after}", "unstarted"))
    return out


def _unadmitted(ledger: Ledger) -> list[tuple[Row, str, str]]:
    return [(r, f"the selection row \"{a.get('why')}\" needs {', '.join(a.get('unknown') or [])}, which Mandately "
                "cannot read, so nothing admits it", "unadmitted")
            for r in ledger.rows(kind="request", open_only=True)
            if r.closed is None and (a := r.data.get("admission") or {}).get("verdict") == "not_compared"]


def _late(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None) -> list[tuple[Row, str]]:
    out = []
    for w in timeouts.late(policy, ledger, now):
        if timeouts.on_a_person(w.row, policy, ledger):
            continue                            # a person's wait: its ask is on their Inbox
        key = timeouts.issue_of(w.row)
        row = ledger.get(f"board:{key}") if key else None
        if row is None or row.closed is not None:
            continue
        if _moving_child(key, policy, ledger, now) or _queued(row, policy, ledger, register):
            continue
        who = "an agent's run" if w.row.kind == "run" else f"`{w.row.state}`"
        out.append((row, f"{who} is past its time limit of {w.limit:g} h, and no person's word moves it"))
    return out


def _moving_child(key: str, policy: PolicySet, ledger: Ledger, now: datetime) -> bool:
    """Does a sub-issue of `key` move: an agent's run on it is live, it moved within the grace, an open change names
    it or the host session that took it holds it (`_moved`)? An ask's own issue is no work under it (`asks.is_issue`),
    so its filing moves nothing."""
    live = {str(r.data.get("request") or "").upper() for r in ledger.rows(kind="run", open_only=True) if r.closed is None}
    moving = _moved(policy, ledger, now)
    return any(r.closed is None and str(r.data.get("parent") or "").upper() == key.upper() and
               not asks.is_issue(r, policy) and
               (r.id.removeprefix("board:").upper() in live or now - r.updated < policy.crack_after or moving(r))
               for r in ledger.rows(kind="request"))


def _queued(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None) -> bool:
    """Is `row` a plan's item that dispatch has not given and has a role to give it to: a queue, not a crack?"""
    if register is None or row.data.get("assignee") or row.data.get("dispatched"):
        return False
    for req in plans.planned(ledger):
        item = next((i for i in plans.items(req) if i.key.upper() == row.id.removeprefix("board:").upper()), None)
        if item is not None:
            return not isinstance(dispatch.item_role(row, item, policy, register), str)
    return False
