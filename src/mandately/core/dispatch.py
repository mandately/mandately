# SPDX-License-Identifier: BUSL-1.1
"""Dispatch: the watch gives each planned item to its role's agent, within the role's capacity (STK-2685), a request
a person said `draft` on to the Planner, to draft it before its release (`drafts`, STK-3118), and a released request
with no plan to the agent of the role that plans it (lifecycle.yml `reactions.plan`, run by core.reactions in this
pass: `unplanned`, STK-3042 B28).

The rule "only released work is assigned to an agent", enforced where the work is handed over. It reads only the plans
kept on the ledger (core.plans), and runs in the watch's pass once the board's writes are on, after intake and the
timeouts. For each plan, in the order requests are given out (`given_order`: with a selection.yml its `order.admission`,
class first, as the admission orders; else plan order), an item is given to the agent that acts as its role
(`Board.assign`, which also moves it to a status that starts the agent's run) when all of these hold:

- it is a sub-issue of the request (its `parent` on the board): a key a plan comment lists from another issue is
  reported in `unassigned`, never given;
- lifecycle.yml `holders` leaves it to be given out (`givable`: by default nobody holds it; a team's rows may give
  out what its squad holds, unless its work started, STK-3230), it is open, and it did not go to an agent to plan as a
  request of its own (`planning`: it was open under the request while that was closed, core.intake `orphaned`);
- it and its request are released, as intake's route reads them (core.intake `released`), neither waits on what
  lifecycle.yml `waits.holds` names (core.waits: an `after` still open, a day to come, a park or a person's wait that
  stands, or one of these on open work above it; a day gone by holds nothing), and neither is on hold (`engine.held`,
  on the item's own lineage);
- every item it waits on (`after`) is closed;
- its filing lacks no part (core.intake `filing`, selection.yml `filing`: its class, the outcome item it serves, its
  box check, and its consent where it was released alone, by the default pack's rows), each pass naming the wait in
  `unassigned` (STK-3605); work filed before the table first ran (the kind `before`) is given as before;
- its request's first phase has ended where that phase has rows (core.phases `unstarted`, playbooks.yml `exit_check`):
  a child epic a release above covers gives out nothing while its shape's rows still wait, each pass naming the wait
  in `unassigned` (STK-3605);
- it serves the outcome (core.checks `serves`): an item that serves nothing waits for a person's `release` on it;
- the plan comment that listed it named no paid step, or its own step is approved (core.spend `holds`, STK-3343: the
  control plane's `spend_wait`); another plan's approval starts nothing, and each pass names the wait in `unassigned`;
- the agent's seat (routing.yml) is not at its usage limit (core.seats `held`): after the reset, or once another seat
  is lent to it, a pass gives the item;
- the agent has a free slot: the role's `capacity` (core.roles, 1 without it, or what a `capacity` word on the control
  issue set, core.control) less the agent's live runs on the ledger
  (a run with no finish, on any issue) and the items given to it that no run of its has started on since. A run woken
  by a person's word alone (`woken_by: word`, core.metrics `counted_runs`) holds none, nor does a parked item (back in
  the lifecycle's first state) or a closed one. With a selection.yml, an item of a request admitted as expedite needs
  no free slot while its agent holds no other expedite item (`past_full`): it waits for no slot as it waits for no WIP,
  and the expedite limit bounds how many run at once.

While a `hold` on the control issue stands (core.control), nothing is given to any agent until its `release`. While a
`stop` stands there, nothing is given until `resume`; while a `pause` stands, only the items of a request whose class is
expedite (control.KEEPS) are given, until `resume` or the time the pause names.

While a shift stands (core.shift), the requests are taken in its order: the classes it keeps first, then the kinds of
work it starts first, then the rest, each group in plan order (with a selection.yml, in `order.admission` order). A
request's class here is the selection's, or without the file metadata `class` on it or above it. Nothing else changes:
the agents' slots, the WIP and the expedite limit stay as they are, and every request is still taken.

With a selection.yml (core.selection), a request's items are given only once the request is admitted: each pass, before
any item is given, the planned requests that are ready and hold no admission slot, with an item still to give, go
through `selection.admissions` in its order, and only an admitted one joins the requests that hold a slot. A request
holds its slot from its admission (or, from before the file, its first given item) until it closes, so the team-wide
WIP the rows read is never exceeded but by what the rows let through (expedite). The agent's slot above still applies:
an item needs both. Each decision is recorded on the request's row once, and again only when it changes (rule
`selection.admit.<verdict>`, the deciding row's `why` in the reason; `data.admission` keeps the latest, which `mand
health` reads for a request held because a fact could not be read). Without the file, nothing here changes.

While its work waits on no agent, a request gives its slot up (the control plane's A6, STK-3003). Each pass reads the
`admission` rows for every request that holds one, as holding it (selection.HOLDING); where they say `freed` (its
lineage waits, selection.lineage_wait: an ask to a person, a hold, a date, an `after` on other work, its own changes
waiting on a person's word, a box check or CI with no item open (`waits_on_no_agent.changes`), or every open item
waiting), the slot goes to the others and nothing more of the request is given (rule `selection.admit.freed`,
once; `data.freed` keeps the wait, kept current while it gives the slot up, so its items' wake says what it waits on
now). It stays admitted: once the same rows say `slot` again, it goes through `selection.admissions` with the requests
waiting for one, in the same order, read by those rows as holding a slot rather than by the first admission's (A8, A9,
which skip a request past its admission: STK-4013's request on 2026-11-22), so it takes a slot back only when the
`admit` rows find one free and never pushes another out (rule `selection.admit.retake`; until then its `block` is
recorded as any other), and only with work an agent can take now (`_agents_work`: an item to give, its own build, or
an item an agent was given whose work waits on nothing), never while it only waits out its own land or its items'
checks (STK-4671). Each pass keeps `data.freed` as it read it (`_keep_freed`): the wait now, cleared once it ended, and
since when it has asked for its slot back with none given (`back`), which core.health `freed_waits` reads (STK-4745).
Only `slot` keeps it: a `skip` (a task for a person, host-session work, a train, work no longer released: A1 to A4)
gives it up as `freed` does, as the control plane counted only its `slot` verdicts (tools/release_guard.py:640
`wip_slots`, policy/selection.yml A2: "host-session work waits in its queue for a session"); a fact that could not be
read keeps it.

With a routing.yml (core.routing), the agent is the one its first row that matches the item names, by the item's role,
kind of work, lane and repository, within the capacity of the role that agent acts as; a row whose agent is `none`
gives the item to no agent, and each pass reports it. An item no row matches goes to its role's agent, as without the
file (STK-3006).

Each assignment is recorded once on the item's row (`dispatch.assigned`, Mandately's own bookkeeping) and never made
again: a run a hold cancelled starts again through the board's `rerun` once the hold lifts (core.reactions `again`,
STK-4262), never by a second assignment. A write the board refused is tried again on the next pass. An issue the board holds done or cancelled when the write is made is given to nobody and keeps its status (the board's `assign` reads it first and answers False): the
ledger is as old as the pass's read, and its own event of the close follows (STK-3449). With writes off, nothing is read or written. Each
assignment also expects a run of that agent on the item (core.starts): a later pass checks that one started, and one
that did not shows on `mand health` and is retried as lifecycle.yml `run.starts` says.

At its admission (with a selection.yml, the rows' `admit`; without one, its first item given), a request that reads like
other open work gets one note naming it (core.twins), never a refusal; dispatch posts it at the end of its pass.

The rule keeps one named exception (decision UI16, STK-3118): a request that is not released yet goes to the Planner
once, to draft its playbook, class, kind and consent (core.plans), when a person who may release said `draft` on it
(the engine took the word: `command.draft`, proceed) and all of these hold, each pass, before any item is given:
- core.plans `undraftable` gives no reason: it is an open request, not released, with no draft, no confirmation and
  nobody assigned on the board, and it went to no agent to draft before;
- it is not on hold (`engine.held`);
- the drafting role has an agent on the board: the role named Planner when it may `plan`, else the first role of the
  register that may (`drafter`); its seat is not at its usage limit, and it has a free slot as above. A request given to
  draft holds the agent's slot until a run of its starts on it, or its draft comes.
While a `pause` stands, only an expedite request is given, as for items. Each is recorded once on the request's row
(`dispatch.draft`, `data.drafting`), never made again, and expects a run of the agent there (core.starts). Being given
to draft starts no work: the request stays unreleased, and its release still needs a person's word.

A released request whose open sub-issues another system filed is adopted first: they become its plan, and nothing is
filed (lifecycle.yml `reactions.adopt`, core.plans `adopt`, run by core.reactions in this pass before the plan
handoff, STK-3230). A released request that nobody planned goes to the agent of the role that plans (`planning_role`: the Conductor first,
else a role that may plan and dispatch, else the drafting role), once, each pass, after the drafts and before any item
is given (the default pack's row `plan: {on: request.unplanned, assign: planner, ...}`, which core.reactions runs here
with this pass's slots, STK-3042 B28: the control plane gave every released request to its Conductor to plan, and items
reach agents only through a plan). When all of these hold (`unplanned`, and the row's holds):
- it is an open request as intake routes it: not an item (a sub-issue), host-session work, an ask or a step, nor
  standing work a classes.yml `standing` row names by its key, or finds by who filed it and its title with `own_agent:
  true` (an inbox or an autopilot, whether or not a person also said `release` on it: such work has an agent of its
  own, `own_agent`), and not the control issue, where `release` is a lever word. Standing work a row finds by who filed
  it and its title without `own_agent` starts without a release and has no agent of its own, so it goes to plan as
  released work does (STK-4390: a fix for a red main sat 54 hours with nobody on it, never
  planned, given out or flagged, until a person took it; the control plane recorded the work an `unasked` row finds as
  released, cp/intake.py:1100, and so gave it to its Conductor to plan, and its standing issues were keys alone,
  tools/release_guard.py:1063 `standing_of`);
- it is released, waits on nothing (core.waits: so an `after` still open holds it, as the control plane held a
  request from dispatch, cp/lineage.py:735 `after_holds`) and is not on hold (`ready`), and no plan of it is on the
  ledger;
- its filing lacks no part (core.intake `filing`): one that does waits until each is there, each pass naming it in
  `unassigned` (`unfiled`, STK-3605; new: the control plane checked a request's consent at its release alone);
- `holders` leaves it to be given out (`givable`), it went to no agent to plan before, and no run of the planning
  role's agent is live on it (that run is planning it);
- it was not filed under its parent by an agent whose run on that parent is live (`_filing`): the `plan` tool files
  the items before the plan, which routes them items. The tool also marks each item it files (core.intake
  `PLAN_MARK`), which routes it an item from its filing whatever is read first (STK-3369); `_filing` stays for a
  board that takes no metadata at filing, and for the moment between an item's filing and its metadata on Multica;
- the agent's seat is not at its usage limit, and it has a free slot as above. A request given to plan holds the
  agent's slot until a run of its starts on it, or its plan comes.
While a `pause` stands, only an expedite request is given, as for items and drafts; a `hold` or a `stop` gives nothing.
Each is recorded once on the request's row (`dispatch.plan`, `data.planning`), never made again, plan or not, and
expects a run of the agent there (core.starts). A request the planning role's agent holds already is not given; the
board wakes that agent on the `release` itself, and that run is its cue to plan (`cue`): the wake hook (cli/wake.py)
lets it go on, as it ends a run any other word woke (STK-3312).
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from mandately.core import checks, control, engine, intake, metrics, plans, routing, seats, selection, spend, starts
from mandately.core import phases, reactions, twins, waits
from mandately.core import agents as core_agents
from mandately.core import shift as core_shift
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import SQUAD_FACT, PolicySet
from mandately.core.roles import Role

BOT = Actor("mandately", "Mandately", "bot")
RULE = "dispatch.assigned"
DRAFT_RULE = "dispatch.draft"           # a request given to the Planner to draft it, on a person's `draft`
PLAN_RULE = "dispatch.plan"             # a released request with no plan, given to the agent of the role that plans


def assigned(row: Row, ledger: Ledger) -> bool:
    """Was the item given to an agent by dispatch already?"""
    return any(t.rule == RULE for t in ledger.transitions(row.id))


def ready(row: Row, parent: str | None, policy: PolicySet, ledger: Ledger, now: datetime | None = None,
          mine: frozenset = frozenset()) -> bool:
    """May work on `row` start now (at `now`, the clock's without it): released, waiting on nothing lifecycle.yml
    `waits.holds` names (core.waits) and not on hold? `mine`: the keys of the work a reader asks for, whose own wait it
    would be (core.waits `own`): core.timeouts `waits_above` reads an item's request so."""
    today = checks.instant(now or datetime.now(timezone.utc))     # a wait on a time holds until it (STK-5555)
    return intake.released(row, policy, ledger) and waits.held(row, policy, ledger, today, mine=mine) is None and \
        not engine.held(engine.lineage(row.id, parent, ledger), ledger, policy)


def _runs(agent: str, policy: PolicySet, ledger: Ledger) -> list[Row]:
    """The agent's runs that count: those woken by a person's word alone have nothing to do."""
    return [r for r in metrics.counted_runs(ledger) if policy.person(str(r.data.get("agent") or "")) == agent]


def _used(agent: str, policy: PolicySet, ledger: Ledger) -> int:
    """The agent's slots in use: its live runs (only a live run holds a slot), and the items given to it that no run of
    its has started on since, still open and not parked."""
    runs = _runs(agent, policy, ledger)
    n = sum(1 for r in runs if r.closed is None)
    for row in ledger.rows(kind="request"):
        key = row.id.removeprefix("board:")
        for given, over in ((row.data.get("dispatched"), row.state == policy.first_state),   # an item, until parked
                            (plans.drafting(row), plans.draft(row)),        # a request given to draft, until its draft
                            (planning(row), row.data.get("plan"))):         # a request given to plan, until its plan
            if not given or over or row.closed is not None or policy.person(str(given.get("agent") or "")) != agent:
                continue
            since = datetime.fromisoformat(given["at"])
            if not any(r.data.get("request") == key and r.opened >= since for r in runs):
                n += 1                          # no run of its started on it since it was given
    return n


def _closed(key: str, ledger: Ledger) -> bool:
    row = ledger.get(f"board:{key}")
    return row is not None and row.closed is not None


def _after_met(key: str, rkey: str, code: bool, req: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Is the planned item's `after` on `key` met: on its own request `rkey`, that request's own land (core.plans
    `own_landed`, its own build: the request stays open while the item is); on another item, its close. An item whose
    `after_kind` mark is `code` (core.waits `for_code`) waits for the code instead, merged and live where it runs
    (core.waits `live_at`, the `after_live` fact): its own request's land once live, another item's code once live
    (core.waits `code_met`), its close only when it merged no change. Before STK-4278 the mark was read only by a
    `waits` row, which leaves out the request itself (its lineage) and stood behind this check's close: STK-4261
    (`after: STK-4233`, `after_kind: code`) waited for STK-4233's own land, then would have waited for its close. Until
    STK-4305 another item's close met it too, and an item closes at its merge: STK-4279 was given at STK-4278's close
    (seq 151291), before its code ran. New: the control plane lifted an `after` only on a close (cp/lineage.py:735
    `after_holds`)."""
    if key.upper() == rkey.upper():
        return plans.own_landed(req, policy, ledger) and (not code or waits.live_at(rkey, ledger) is not None)
    return waits.code_met(key, ledger) is not None if code else _closed(key, ledger)


def _givable(row: Row | None, policy: PolicySet, ledger: Ledger) -> bool:
    return row is not None and row.closed is None and givable(row, policy, ledger) and \
        not row.data.get("dispatched")


class _Holder(dict):
    """The facts `holders` reads, and `squad:<name>` by any squad's name: true for the squad that holds the work, in any
    case."""

    def __init__(self, held_by: str, facts: dict[str, bool]) -> None:
        super().__init__(facts)
        self.squad = held_by.strip().lower()

    def __missing__(self, name: str) -> bool:
        named = name[len(SQUAD_FACT):].strip().lower() if name.startswith(SQUAD_FACT) else None
        return bool(self.squad) and named == self.squad


def holder_facts(row: Row, policy: PolicySet, ledger: Ledger) -> dict[str, bool]:
    """What lifecycle.yml `holders` reads of the open work on `row`: who holds it on the board (`unheld`, `person`,
    `agent`, `squad`, and `squad:<name>` for the squad that does) and whether its work `started` (it moved into the
    start state once, so it is past what a plan starts)."""
    who, kind = str(row.data.get("assignee") or ""), row.data.get("assignee_type")
    return _Holder(who if who and kind == "squad" else "", {
        "unheld": not who, "person": bool(who) and kind == "person", "agent": bool(who) and kind == "agent",
        "squad": bool(who) and kind == "squad",
        "started": any(t.to_state == policy.start_state for t in ledger.transitions(row.id))})


def givable(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """May Mandately give the work on `row` out (to plan it, or to its role's agent), as lifecycle.yml `holders` says of
    who holds it on the board? Without the rows, only work nobody holds."""
    if plans.names_itself(row) and _planner_holds(row, policy):
        return True                             # its own plan ended the handoff that holds it (`gate`, STK-3460)
    if not policy.holder_rows:
        return not row.data.get("assignee")
    return selection.decide(list(policy.holder_rows), holder_facts(row, policy, ledger))[0] == "give"


def _planner_holds(row: Row, policy: PolicySet) -> bool:
    """Does the agent it was given to, to plan it (`planning`), hold the request on the board still?"""
    given = planning(row)
    return bool(given) and row.data.get("assignee_type") == "agent" and \
        policy.person(str(row.data.get("assignee") or "")) == policy.person(str(given.get("agent") or ""))


def holds_slot(req: Row, ledger: Ledger) -> bool:
    """Does an open request hold an admission slot: admitted, or one of its items given (before a selection.yml was),
    and not freed while its work waits on no agent?"""
    return req.closed is None and not req.data.get("freed") and (
        (req.data.get("admission") or {}).get("verdict") == "admit" or any(
            (r := ledger.get(f"board:{i.key}")) is not None and r.data.get("dispatched") for i in plans.items(req)))


def _holding(key: str, policy: PolicySet, ledger: Ledger, now: datetime):
    """What the `admission` rows say of a request that holds a slot or gave one up (selection.HOLDING): `slot`, a fact
    it could not read, or another verdict with why its work waits on no agent (selection.lineage_wait), when it does.
    -> (verdict, its row, the wait)."""
    got, row, _, fns = selection.admission(policy.selection, key, now, policy, ledger, holding=True)
    if got == "slot" or got is selection.NOT_COMPARED:
        return got, row, None
    wait = fns["lineage_waits"]()
    return got, row, wait if isinstance(wait, str) else None


def admit(policy: PolicySet, ledger: Ledger, now: datetime, levers: control.Levers,
          shift: core_shift.Shift | None = None) -> set[str]:
    """The live admission (core.selection): the keys of the planned requests that hold a slot after this pass, the
    ones it admitted included. Records each decision that changed on its request's row."""
    sel = policy.selection
    params = sel.get("params") or {}
    held: dict[str, Row] = {}
    cands: list[Row] = []
    retaking: set[str] = set()
    for req in plans.planned(ledger):
        key = req.id.removeprefix("board:")
        if holds_slot(req, ledger):
            got, row, wait = _holding(key, policy, ledger, now)
            if got == "slot" or got is selection.NOT_COMPARED:
                held[key] = req
            else:                                       # `freed`, or a `skip` (A1-A4): the slot goes to others
                _free(req, wait or row["why"].split(": ", 1)[-1], row["why"], now, ledger)
        elif req.closed is None and req.data.get("freed"):
            got, row, wait = _holding(key, policy, ledger, now)
            if got is selection.NOT_COMPARED:
                continue                                    # a fact it could not read: the rows said nothing new
            # an `after` naming one of its own items holds nothing for its slot, as selection.lineage_wait reads it
            # (`row_wait`'s `mine`): STK-4407's `after: STK-4462` named its own item, so `ready` read it as waiting
            # while lineage_wait did not, and it could take no slot back while that item was open (STK-4745)
            back = got == "slot" and ready(req, req.data.get("parent"), policy, ledger, now,
                                           frozenset(i.key.upper() for i in plans.items(req))) and \
                _agents_work(req, policy, ledger, now)
            if back:
                cands.append(req)                           # waits on an agent again: it asks for a slot back
                retaking.add(key)
            _keep_freed(req, None if got == "slot" else wait or row["why"].split(": ", 1)[-1], back, now, ledger)
        elif req.closed is None and ready(req, req.data.get("parent"), policy, ledger, now) and \
                levers.may_start(_class_of(req, ledger)) and \
                any(i.role and _givable(ledger.get(f"board:{i.key}"), policy, ledger) for i in plans.items(req)):
            cands.append(req)
    if not cands:
        return set(held)
    slots = [selection.Slot(k, (r.data.get("admission") or {}).get("class") or _class(k, policy, ledger, now),
                            selection.kind_of(k, ledger, params, policy)) for k, r in held.items()]
    rows = {r.id.removeprefix("board:"): r for r in cands}
    for a in selection.admissions(list(rows), slots, now, policy, ledger, "stop" if levers.held else "run", shift,
                                  frozenset(retaking)):
        if a.verdict == "admit" and rows[a.ref].data.get("freed"):
            _retake(rows[a.ref], a, now, ledger)
        else:
            _record(rows[a.ref], a, now, ledger)
        if a.verdict == "admit":
            held[a.ref] = rows[a.ref]
            twins.admitted(rows[a.ref], policy, ledger, now)     # a likely twin, named once (core.twins)
    return set(held)


def _keep_freed(req: Row, wait: str | None, back: bool, now: datetime, ledger: Ledger) -> None:
    """Keep `data.freed` as this pass read the freed request (STK-4745), written only when it changed: `wait`, what its
    work waits on now, None once that wait ended, so its items' wake and Overview never name an ended one; `back`, since
    when it has asked for its slot back (its wait ended and an agent has work, `_agents_work`) and none came, kept until
    it takes one (`_retake`) or that work goes. core.health `freed_waits` reads these alone: a request whose wait ended
    with no work for an agent, such as STK-3669 on 2026-12-03 with every item closed and its close held for a note,
    holds no slot by right and is no finding."""
    was = req.data["freed"]
    kept = {**{k: v for k, v in was.items() if k != "back"}, "wait": wait}
    if back:
        kept["back"] = was.get("back") or now.isoformat()
    if kept != was:
        req.data["freed"] = kept
        ledger.put(req)


def _agents_work(req: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> bool:
    """Has freed request `req` work an agent can take now, so it may ask for a slot back (A14): an item of its plan to
    give, its own build included (planned onto itself, core.plans `names_itself`), or one an agent was given, whose
    work waits on nothing (selection.lineage_wait: not an item `after` another still open, nor one whose change waits). The control plane's slot was an issue in todo or in progress that
    an agent held (tools/release_guard.py:629 `running`, :443 `agent_held`), so a request whose remaining work was its
    own land in review, or items past their build, held none. STK-3669 took its slot back at 19:36Z on 2026-12-02 ("A14:
    a slot is free") once no open sub-issue was left to wait, its 12 items closed and its own change waiting for a look,
    and held it with nothing running."""
    for i in plans.items(req):
        row = ledger.get(f"board:{i.key}")
        if row is not None and row.closed is None and (row.data.get("dispatched") or i.role and
                                                       _givable(row, policy, ledger)) and \
                selection.lineage_wait(i.key, now, policy, ledger) is None:
            return True
    return False


def _class_of(req: Row, ledger: Ledger) -> str | None:
    """An issue's class, as the shift's order and the mode (core.control) read it: the first admission's class on it or
    above it, else metadata `class` on it or above it. The admission is kept on the request's row only (`_record`), so
    an item of a request selection.yml admitted as expedite is expedite too. A request under a parent that plans
    nothing is its own: its parent's class is not read (core.checks `_own`)."""
    rows = checks._own([req, *(r for rid in engine.lineage(req.id, req.data.get("parent"), ledger)[1:]
                               if (r := ledger.get(rid)) is not None)])
    return next((c for r in rows for c in [(r.data.get("admission") or {}).get("class")] if c), None) or \
        next((c for r in rows for c in [(r.data.get("metadata") or {}).get(selection.CLASS_KEY)]
                  if c in selection.CLASSES), None)


def given_order(req: Row, policy: PolicySet, ledger: Ledger, shift: core_shift.Shift) -> tuple:
    """Where a request's items go when its agents' slots free (`run`): with a selection.yml, its `order.admission`, as
    the admission orders (selection `_order`: class first, so an expedite request admitted while its agent was full
    takes the agent's next free slot, where it waited behind every older request: STK-4907 on 2026-12-04, admitted
    expedite at 19:08 while the Lander's slots went to two older standard requests at 19:33 and 19:34); without one,
    plan order, a standing shift's groups first. A closed request comes last, in plan order: it gives nothing out."""
    if req.closed is not None:
        return (1,)
    klass = _class_of(req, ledger) or "standard"
    if not policy.selection:
        return (0, shift.group(klass, req.data.get("work_kind")))
    return (0, *selection._order(policy.selection, req.id.removeprefix("board:"), klass, policy, ledger, shift))


def _class(key: str, policy: PolicySet, ledger: Ledger, now: datetime) -> str:
    """The class of a request that holds a slot from before the file: its class row's, standard when not known."""
    sel = policy.selection
    klass = selection.class_of(sel, selection.issue_facts(key, now, policy, ledger, sel.get("params") or {}))[0]
    return klass if klass in selection.CLASSES else "standard"


def _record(row: Row, a: selection.Admission, now: datetime, ledger: Ledger) -> None:
    """Keep the decision on the request's row, and record it once: again only when the verdict or its row changes."""
    klass = a.klass if a.klass in selection.CLASSES else None
    said = {"verdict": a.verdict, "why": a.why, "table": a.table, "unknown": list(a.unknown)}
    last = row.data.get("admission") or {}
    if {k: last.get(k) for k in said} == said:
        return
    row.data["admission"] = {**said, "class": klass, "kind": a.kind, "at": now.isoformat()}
    ledger.put(row)
    key = row.id.removeprefix("board:")
    reason = {"admit": f"Admitted {key}, class {klass or 'not known'}: {a.why}.",
              "not_compared": f"{key} waits: the row \"{a.why}\" needs {', '.join(a.unknown)}, which Mandately "
                              "cannot read, so nothing admits it."}.get(a.verdict,
                                                                        f"Not admitted (`{a.verdict}`): {a.why}.")
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"admission:{key}@{now.isoformat()}", verdict="record", rule=a.rule, reason=reason))


def _free(row: Row, wait: str, why: str, now: datetime, ledger: Ledger) -> None:
    """The request gives its slot up (rule selection.FREED, once): its admission stands, kept with the wait on its row
    (`data.freed`), and nothing more of it is given until it takes a slot back (`_retake`)."""
    key = row.id.removeprefix("board:")
    row.data["freed"] = {"wait": wait, "at": now.isoformat()}
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"freed:{key}@{now.isoformat()}", verdict="record", rule=selection.FREED,
                             reason=f"{key} gives its slot up while its work waits on no agent ({wait}): {why}."))


def _retake(row: Row, a: selection.Admission, now: datetime, ledger: Ledger) -> None:
    """A freed request takes a slot again, as the rows admitted it (rule selection.RETAKE, once): the `admission` rows
    read as holding one said `slot`, and the `admit` rows found one free (selection `admissions`, `retaking`)."""
    key = row.id.removeprefix("board:")
    klass = a.klass if a.klass in selection.CLASSES else None
    row.data.pop("freed", None)
    row.data["admission"] = {"verdict": a.verdict, "why": a.why, "table": a.table, "unknown": list(a.unknown),
                             "class": klass, "kind": a.kind, "at": now.isoformat()}
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"retake:{key}@{now.isoformat()}", verdict="record", rule=selection.RETAKE,
                             reason=f"{key} takes its slot back, class {klass or 'not known'}: {a.why}."))


def _routed(row: Row, item: plans.Item, role: Role, policy: PolicySet, register: list[Role]) -> tuple[Role, str] | str:
    """The role whose agent takes the item, as routing.yml's first matching row says (core.routing), and the words that
    name the row; the item's own role and "" when the team has no routing.yml or no row matches. A string: why no agent
    takes it (a row that gives it to no agent)."""
    if policy.routing is None:
        return role, ""
    r = routing.route(policy.routing, routing.facts(row.data, row.consent, item.role, policy.routing))
    if r is None:
        return role, ""
    if r.agent is None:
        return f"{r.name} gives it to no agent"
    taker = next((x for x in register if x.agent and x.takes_items and x.agent.lower() == r.agent.lower()), None)
    if taker is None:                           # the register changed since the policy was read
        return f"{r.name} names {r.agent}, which acts as no role in your register that takes items"
    return taker, f", by {r.name}"


def drafter(register: list[Role]) -> Role | None:
    """The role whose agent drafts a request on a person's `draft`: the one named Planner when it may plan, else the
    first role of the register that may, with an agent."""
    may = [r for r in register if "plan" in r.may and r.agent]
    return next((r for r in may if r.name.lower() == "planner"), may[0] if may else None)


NOBODY_PLANS = "no role in your register may plan, so nobody plans it"


def agents_of(board) -> dict[str, Actor]:
    """The board's agents by their name in lower case, as dispatch looks a role's agent up."""
    return {a.name.strip().lower(): a for a in board.people() if a.type == "agent"}


def board_agent(role: Role, agents: dict[str, Actor], policy: PolicySet) -> Actor | None:
    """The agent on the board that acts as `role`, joined to the role's agent as the Agents screen joins it (core.agents
    `joined`): its name, people.yml's alias, or that name with a note in brackets (the owner's choice of 2026-11-16,
    STK-3765); None."""
    return core_agents.named(role.agent, agents.values(), policy.aliases)


def no_agent(role: Role, to: str = "") -> str:
    """Why no agent takes the work: the role's agent is not on the board. `to`: what it would do, "to plan it"."""
    return f"no agent named {role.agent} on the board" + (f" {to}" if to else "")


def item_role(row: Row, item: plans.Item, policy: PolicySet, register: list[Role]) -> tuple[Role, str] | str:
    """The role whose agent takes the item and the words that name its routing row (`_routed`), or why no role in the
    register takes it."""
    role = plans.role(item.role, register)
    if role is None or not role.agent or not role.takes_items:
        return f"{item.role} is no role in your register that takes items"
    return _routed(row, item, role, policy, register)


def elsewhere(parent: str | None, request: str) -> str:
    """Why a plan's item is never given: it is a sub-issue of another issue than the request whose plan lists it."""
    return f"it is under {parent or 'no issue'}, not {request}, so {request}'s plan does not give it"


def plan_gap(register: list[Role], agents: dict[str, Actor] | None, policy: PolicySet) -> str | None:
    """Why the plan handoff gives a released request with no plan to nobody, in its own words: no role may plan, or the
    planning role's agent is not on the board (read only with `agents`); None when it has an agent to give it to."""
    role = planning_role(register)
    if role is None:
        return NOBODY_PLANS
    if agents is not None and board_agent(role, agents, policy) is None:
        return no_agent(role, "to plan it")
    return None


def asked_to_draft(row: Row, ledger: Ledger) -> Transition | None:
    """The latest `draft` a person said on the request, or for it, that the engine took; None."""
    return max((t for t in ledger.transitions(row.id) if t.rule == engine.DRAFT and t.verdict == "proceed"
                and t.actor_type == "person"), key=lambda t: t.at, default=None)


def drafts(assign, people, policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
           levers: control.Levers, used: dict[str, int]) -> tuple[int, list[str]]:
    """Give each request a person said `draft` on to the drafting role's agent, once (the module's docstring): (how many
    it gave, "<request>: <why>" for each it could not give). `people` reads the board's agents once, by name; `used`
    the agents' slots in use, shared with the items' loop of the same pass. Raises WritesOff as `assign` does."""
    n, failed = 0, []
    for req in sorted(ledger.rows(kind="request", open_only=True), key=lambda r: (r.opened, r.id)):
        if req.closed is not None or plans.drafting(req) or plans.draft(req) or plans.confirmed(req):
            continue                            # read from the row, before its history
        said = asked_to_draft(req, ledger)
        if said is None or plans.undraftable(req, policy, ledger):
            continue                            # no `draft`, or it gives the request no more
        key = req.id.removeprefix("board:")
        if engine.held([req.id], ledger, policy) or not levers.may_start(_class_of(req, ledger)):
            continue                            # on hold, or not expedite while a `pause` stands
        role = drafter(register)
        if role is None:
            failed.append(f"{key}: no role in your register may plan, so nobody drafts it")
            continue
        try:
            agents = people()
        except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass
            return n, [*failed, f"agents: {err}"]
        who = board_agent(role, agents, policy)
        if who is None:
            failed.append(f"{key}: {no_agent(role, 'to draft it')}")
            continue
        if busy(who, role, policy, ledger, now, levers, used):
            continue                            # a later pass gives it: after the reset, or once a slot frees
        agent, slots = policy.person(who.id), levers.slots(role)
        try:
            given = assign(key, who.id)
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again next pass
            failed.append(f"{key}: {err}")
            continue
        if given is False:
            continue                            # done or cancelled on the board since the read: its own event follows
        used[agent] += 1
        n += 1
        req.data["drafting"] = {"agent": who.id, "name": who.name, "role": role.name, "at": now.isoformat(),
                                "by": said.actor, "word": said.event}
        ledger.put(req)
        ledger.record(Transition(req.id, now, req.state, BOT.id, BOT.type, from_state=req.state,
                                 event=f"dispatch:draft:{key}", verdict="record", rule=DRAFT_RULE,
                                 reason=f"Gave {key} to {who.name}, as {role.name}, to draft it before its release, on "
                                        f"{said.actor}'s `draft`: {used[agent]} of {slots} at once."))
        starts.expect(req, who, "assignment", now, f"dispatch:draft:{key}", ledger)   # checked on a later pass
    return n, failed


def planning_role(register: list[Role]) -> Role | None:
    """The role whose agent plans a released request that has no plan: the one named Conductor when it may plan, else
    the first that may plan and dispatch (a team's lead), else the drafting role (`drafter`); each with an agent."""
    may = [r for r in register if "plan" in r.may and r.agent]
    return next((r for r in may if r.name.lower() == "conductor"), None) or \
        next((r for r in may if "dispatch" in r.may), None) or drafter(register)


def planning(row: Row | None) -> dict | None:
    """Who a released request went to, to plan it, and when (core.reactions' plan handoff), or None."""
    return (row.data.get("planning") if row is not None else None) or None


def waits_for_plan(req: Row, policy: PolicySet, ledger: Ledger, control_issue: str | None,
                   now: datetime | None = None) -> bool:
    """Is `req` an open request, released, with no plan on the ledger and waiting for nothing else at `now`, whoever
    holds it on the board? Not standing work with an agent of its own (`own_agent`), nor the control issue."""
    return _plannable(req, policy, control_issue) and ready(req, req.data.get("parent"), policy, ledger, now)


def unplanned(req: Row, policy: PolicySet, ledger: Ledger, control_issue: str | None,
              now: datetime | None = None, filed: bool = True) -> bool:
    """Is `req` a released request that waits for its plan, and for nothing else (the module's docstring), read from
    its own row at `now`? Its filing lacks no part (core.intake `filing`), unless `filed` is false (`unfiled`). The
    planning agent's live run and its slot are the caller's to read."""
    if not givable(req, policy, ledger) or planning(req) or req.data.get("dispatched"):
        return False
    if not waits_for_plan(req, policy, ledger, control_issue, now) or _filing(req, policy, ledger):
        return False
    lacks = intake.filing(req, policy, ledger) if filed else None
    return lacks is None or not lacks.missing or lacks.needs == intake.BEFORE    # old work goes to plan as before


def unfiled(policy: PolicySet, ledger: Ledger, control_issue: str | None, now: datetime | None = None) -> list[str]:
    """"<request>: <why>" for each released request the plan handoff would give to plan but for a part its filing lacks
    (core.intake `filing`): it waits until each is there, a line in the pass's `unassigned` (STK-3605)."""
    out = []
    for req in ledger.rows(kind="request", open_only=True):
        if req.closed is None and unplanned(req, policy, ledger, control_issue, now, filed=False):
            lacks = intake.filing(req, policy, ledger)
            if lacks is not None and lacks.missing and lacks.needs != intake.BEFORE:
                out.append(f"{req.id.removeprefix('board:')}: {lacking(lacks, req, policy)}")
    return out


def lacking(f, row: Row, policy: PolicySet) -> str:
    """Why dispatch gives a work issue nothing while its filing lacks a part (core.intake `filing`)."""
    klass = str((row.data.get("route") or {}).get("klass") or policy.default_class)
    return f"it waits until it names {intake.lacking(f, klass)} (selection.yml `filing`)"


def _plannable(req: Row, policy: PolicySet, control_issue: str | None) -> bool:
    """Is `req` an open request with no plan, as intake routes it, that is neither standing work with an agent of its
    own (`own_agent`) nor the control issue?"""
    route = req.data.get("route") or {}
    key = req.id.removeprefix("board:")
    if req.closed is not None or route.get("kind") != "request" or req.data.get("plan") or \
            (control_issue and key.upper() == control_issue.upper()):
        return False
    return not own_agent(req, policy)


def own_agent(req: Row, policy: PolicySet) -> bool:
    """Is the issue `req` standing work with an agent of its own, which is never planned: one a classes.yml `standing`
    row names by its key, or finds by who filed it (in its project) and its title and says `own_agent: true` (an inbox,
    an autopilot)? Work a row without it finds by who filed it and its title has none: it is released as it is filed,
    and planned and given out as released work is (STK-4390)."""
    return policy.standing_class(req.id.removeprefix("board:"), req.data.get("title"), req.data.get("project"),
                                 req.data.get("creator"), own=True) is not None


def adoptable(req: Row, policy: PolicySet, ledger: Ledger, control_issue: str | None) -> bool:
    """Is `req` a released request with no plan that no adoption recorded yet, so that the open sub-issues another
    system filed under it may be adopted as its plan (core.reactions `request.adoptable`)? A wait, a hold and who holds
    it do not matter: adoption records the plan, and dispatch gives its items only when they may start."""
    return _plannable(req, policy, control_issue) and not req.data.get("adopted") and \
        intake.released(req, policy, ledger)


def _filing(req: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Was `req` filed under its parent by an agent whose run on that parent is still live? The `plan` tool files a
    plan's items before it posts the plan (core.tools `_plan`), so a pass between the two reads an item under work that
    plans nothing else as a request (core.intake `plans_under`). The plan routes it an item (`intake.named`) before
    that run ends; one the run leaves on no plan is a request from then on, and goes to plan."""
    parent, creator = req.data.get("parent"), req.data.get("creator")
    if not parent or not creator:
        return False
    return any(r.closed is None and metrics.run_issue(r) == str(parent).upper()
               for r in _runs(policy.person(str(creator)), policy, ledger))


def cue(word: str, key: str, agent: Actor, policy: PolicySet, ledger: Ledger, register: list[Role],
        control_issue: str | None = None, at: datetime | None = None) -> Role | None:
    """The role of `agent` that a person's `word` on issue `key` addresses, or None: the word is Mandately's, and a
    run it woke has nothing to do (cli/wake.py). One word addresses a role: a `release` on a request that waits for its
    plan is the planning role's cue (the plan handoff, core.reactions' `request.unplanned`, gives it to that agent when
    nobody holds it; when the agent holds it, the board wakes it on the word). The wake hook lets such a run go on, and
    the engine leaves it unmarked (core.engine `_woken_by_word`): one test for both. `at`: when the word was said, read
    as the request stood then, so the plan its run filed since is not there yet (`_planned_by`)."""
    req = ledger.get(f"board:{key}")
    role = planning_role(register)
    if word != "release" or req is None or role is None or not plans.acts_as(agent, role, policy):
        return None
    if at is not None and req.data.get("plan") and not _planned_by(req, ledger, at):
        req = replace(req, data={**req.data, "plan": None})
    return role if waits_for_plan(req, policy, ledger, control_issue, at) else None


def _planned_by(req: Row, ledger: Ledger, at: datetime) -> bool:
    """Had `req` a plan at `at`: a plan comment's (core.plans `track`) or an adoption's (`adopt`) record by then?"""
    return any(t.at <= at for t in engine.history(req.id, ledger) if t.rule in ("plan.filed", plans.ADOPTED))


class Unread(Exception):
    """The board's agents could not be read: `run` stops its pass, and names it (`agents: <why>`)."""


NO_SLOT, SEAT_OUT = "no_slot", "seat_out"      # `busy`: why an agent takes no more work now
WAITS_RULE, PASSED_OVER = "dispatch.waits", "passed_over"   # why a pass gave out no item: its rule, its row's key
SAID = {NO_SLOT: "its agent has no free slot", SEAT_OUT: "its agent's seat sits out a usage limit until it resets"}


# Whose act ends a reason dispatch holds work back for (`Held.ends`). core.health reads each but `agent`'s as a wait
# something named holds (`_named_wait`); `agent`'s, which only an agent's own fix ends, stays `stuck`, its reason in
# `blocks` (STK-5838)
ENDS = {"person": "a person's word", "issue": "another issue's close or its code going live",
        "pass": "Mandately's own pass", "planner": "the plan of the agent it was given to plan",
        "agent": "an agent's fix to the work or its plan"}


class Held(str):
    """Why `shut_why` or `held_back` holds work back, with whose act ends it (`ends`, an ENDS key). A plain string is a
    reason that names no such act: the pass's report says it (core.health reads it only with the register)."""
    def __new__(cls, text: str, ends: str) -> "Held":
        (held := super().__new__(cls, text)).ends = ends
        return held


class Quiet(Held):
    """Why `gate` or `shut_why` gives nothing out that the pass's report leaves out, a wait nobody need act on yet; kept
    on the item's row all the same (`passed_over`)."""


def _release_ends(row: Row) -> str:
    """Whose act ends the wait of work `ready` reads as not released: a person's release, where its route names people
    who may give it or it starts with its request's (core.intake `_start`); else nobody may release it, and only an
    agent's fix moves it (STK-5676: work no one may release is still found)."""
    return "person" if (route := row.data.get("route") or {}).get("holders") or route.get("start") == "parent" else \
        "agent"


def waiting(row: Row | None, policy: PolicySet, ledger: Ledger) -> bool:
    """Does the item wait for a pass to give it out at all: open, not a host session's (route `host`), not given,
    and held by nobody on the board (`givable`)? Only such an item is passed over
    (`passed_over`)."""
    return row is not None and row.closed is None and (row.data.get("route") or {}).get("kind") != "host" and \
        givable(row, policy, ledger) and not assigned(row, ledger)


def passed_over(row: Row | None, why: str, ledger: Ledger, now: datetime) -> None:
    """Why a pass gave the item `row` to nobody, on its row, once each time the reason changes: `data.passed_over` and a
    `dispatch.waits` transition naming it, which its time limit's wake, its ask and `mand health` quote. "" (done,
    assigned, not read yet) clears it. STK-3859: STK-3700 sat admitted and unassigned 22 hours while newer items were
    given out, and no pass said why. The control plane posted a skip once per plan as a /note on the child, and kept a
    wait in its pass summary only (cp/steps/dispatch.py:31-32, `skip` :415-430)."""
    if row is None or row.closed is not None:
        return
    said, last = SAID.get(why, why), (row.data.get(PASSED_OVER) or {}).get("why") or ""
    if said == last:
        return
    if said:
        row.data[PASSED_OVER] = {"why": said, "at": now.isoformat()}
    else:
        row.data.pop(PASSED_OVER, None)
    ledger.put(row)
    if said:
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"{WAITS_RULE}:{row.id}@{now.isoformat()}", verdict="record", rule=WAITS_RULE,
                                 reason=f"Not given out: {said}."))


def busy(who: Actor, role: Role, policy: PolicySet, ledger: Ledger, now: datetime, levers: control.Levers,
         used: dict[str, int], expedite: bool = False) -> str:
    """Why the agent `who`, acting as `role`, takes no more work now, or "": `SEAT_OUT`, its seat sits out a usage
    limit until the reset (core.seats); `NO_SLOT`, it has no free slot (`_used` against the role's capacity, read into
    `used` once a pass). An `expedite` item (`past_full`) needs no free slot while the agent holds no other."""
    agent = policy.person(who.id)
    seat = policy.routing.seat_of(who.name, agent) if policy.routing is not None else None
    if seat and seats.held(seat, ledger, now):
        return SEAT_OUT
    if agent not in used:
        used[agent] = _used(agent, policy, ledger)
    if expedite and not _holds_expedite(agent, policy, ledger):
        return ""
    return NO_SLOT if used[agent] >= levers.slots(role) else ""


def past_full(req: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Does an item of `req` go to its agent with no free slot: with a selection.yml, its request was admitted as
    expedite, so it waits for no slot, as it waits for no WIP (A13). The agent's slots fill with runs woken on work it
    already holds, which no capacity holds back: STK-4907 on 2026-12-04, admitted expedite at 19:08, was given out at
    21:03, after two `capacity` words, while the Lander's freed slots went to new runs. The expedite limit bounds how
    many such requests run at once, and an agent takes one such item at a time (`_holds_expedite`)."""
    return bool(policy.selection) and _class_of(req, ledger) == "expedite"


def _holds_expedite(agent: str, policy: PolicySet, ledger: Ledger) -> bool:
    """Does the agent hold an expedite item now: one given to it, open and not parked."""
    for row in ledger.rows(kind="request", open_only=True):
        given = row.data.get("dispatched")
        if given and row.closed is None and row.state != policy.first_state and \
                policy.person(str(given.get("agent") or "")) == agent and _class_of(row, ledger) == "expedite":
            return True
    return False


def shut_why(req: Row, policy: PolicySet, ledger: Ledger, now: datetime, levers: control.Levers,
             admitted: set[str] | None = None) -> str | None:
    """Why `run` gives none of the planned request `req`'s items now, or None when it may: "" when it is done; a
    `Quiet` reason when it waits, is not expedite while a `pause` stands, or is not one of `admitted` (the live
    admission's keys, `admit`; None without a selection.yml), kept on each item's row (`passed_over`), each with whose
    act ends it (ENDS: a person's release, or an agent's fix where no one may release it; a person's `resume`; the
    admission's own pass); else the wait of its first phase, which a release covers but whose rows still wait."""
    key = req.id.removeprefix("board:")
    if req.closed is not None:
        return ""
    if not ready(req, req.data.get("parent"), policy, ledger, now):
        return Quiet(f"its request {key} is not released, or a hold or a wait stands on it", _release_ends(req))
    if not levers.may_start(_class_of(req, ledger)):
        return Quiet("a `pause` stands, and its class of work is not expedite", "person")
    if admitted is not None and key not in admitted:
        why = not_admitted(req)
        return Quiet(f"its request {key} is not admitted now" + (f": {why}" if why else ""), "pass")
    shaping = phases.unstarted(req, policy, ledger)
    return None if shaping is None else \
        f"its {shaping.phase.replace('_', ' ')} does not end yet: {phases.lacks(shaping)}"


def not_admitted(req: Row, verdicts: tuple[str, ...] | None = None) -> str:
    """Why the request is not admitted, as its row keeps it: it gave its slot up (`freed`, with its wait), or the reason
    of its latest admission when that did not admit it (with `verdicts`, only one of them: `block`, `hold`); "" when
    its row says neither (an `admit` that stands names no reason). `shut_why` says it; core.reactions' `waits_admission`
    hold reads it, so the two read one row one way (STK-5012)."""
    adm, freed = req.data.get("admission") or {}, req.data.get("freed") or {}
    if freed:
        return f"it gave its slot up ({freed['wait']})" if freed.get("wait") else "it gave its slot up"
    if adm.get("why") and adm.get("verdict") != "admit" and (verdicts is None or adm.get("verdict") in verdicts):
        return f"{adm['why']} (selection.yml `{adm.get('table') or 'admit'}`)"
    return ""


def asks_slot(req: Row) -> bool:
    """Does the request that holds no slot ask the admission for one, as this pass's `admit` left its row: not given up
    while its work waits (`_keep_freed`: a freed one asks again with `back` alone), nor skipped by the `admission`
    rows (`_record`)? core.idle names its work as waiting for a place only then (STK-5745: on 2026-12-08 the Lander was
    found idle with STK-5227 waiting for a place while its request STK-4677 read "A8: nothing to admit")."""
    freed = req.data.get("freed")
    if freed:
        return bool(freed.get("back"))
    return (req.data.get("admission") or {}).get("verdict") != "skip"


def gate(req: Row, item: plans.Item, row: Row | None, policy: PolicySet, ledger: Ledger, register: list[Role],
         now: datetime, levers: control.Levers, agents, used: dict[str, int]) -> str | tuple[Actor, Role, str]:
    """Why `run` does not give the planned `item` (its row `row`) of the request `req` that may start (`shut_why`), or
    whom it gives it to: the agent, its role and the words of the routing row that names it. A string is why not: ""
    when nothing waits (not read yet, done, given and not given back by a hold, or held on the board, `holders`); a
    `Quiet` reason when it waits on no one to be told yet (no role, being planned, not released or held, its `after`
    open, or serving nothing), kept on its row (`passed_over`); `SEAT_OUT` or `NO_SLOT` when its agent takes
    no more work now (`busy`), so a later pass gives it, in plan order; else what the pass reports (filed under another issue, its filing lacking a
    part (STK-3605), its paid step not approved (core.delegation `spends`), no role or no agent to take it). `agents` reads the board's agents, once (`Unread` when it cannot); `used`: each agent's
    slots in use, read once a pass. core.reactions' `waits_slot` hold reads it too (STK-3803)."""
    if not waiting(row, policy, ledger):
        return ""                               # nothing waits: done, given, or someone holds it on the board
    routed = held_back(req, item, row, policy, ledger, register, now)
    if isinstance(routed, str):
        return routed
    who = board_agent(routed[0], agents(), policy)
    if who is None:
        return no_agent(routed[0])
    return busy(who, routed[0], policy, ledger, now, levers, used, past_full(req, policy, ledger)) or (who, *routed)


def held_back(req: Row, item: plans.Item, row: Row, policy: PolicySet, ledger: Ledger, register: list[Role],
              now: datetime) -> str | tuple[Role, str]:
    """Why `run` holds the waiting planned `item` (its row `row`) of `req` back, whoever its agent is and whatever
    slots it has free (`gate`'s reasons before the board's agents), or the role whose agent takes it and the words of
    its routing row (`item_role`). core.idle reads it before it names an item work an idle agent could take, so the
    watch's finding and dispatch read one rule (STK-5745: on 2026-12-12 the Lander was found idle with STK-5538 and
    then STK-5540 to give, while dispatch held each for the box check its filing lacked, `intake.filing`). Each `Held`
    says whose act ends it (ENDS), which core.health's `stuck` reads (`why_held`, STK-5838): an agent's fix for a plan
    line with no role, a paid step declined or work no one may release; the planning agent's plan while it is being
    planned; a person's release, word on its outcome item or approval of its paid step; another issue for its
    `after`."""
    if not item.role:
        return Quiet("its plan names no role for it", "agent")
    own = row.id == req.id                      # planned onto itself: its own build is the item (core.plans)
    if planning(row) and not own:
        return Quiet("it is being planned", "planner")
    parent, rkey = row.data.get("parent"), req.id.removeprefix("board:")
    if str(parent or "").upper() != rkey.upper() and not own:
        return elsewhere(parent, rkey)
    if not ready(row, parent, policy, ledger, now):
        return Quiet("it is not released, or a hold or a wait stands on it", _release_ends(row))
    code = waits.for_code(row, policy)
    after = [k for k in item.after if not _after_met(k, rkey, code, req, policy, ledger)]
    if after:
        return Quiet(f"it waits for {', '.join(after)}'s code to be live (its `after`)" if code else
                     f"it waits for {', '.join(after)} to close (its `after`)", "issue")
    lacks = intake.filing(row, policy, ledger)
    if lacks is not None and lacks.missing and lacks.needs != intake.BEFORE:     # old work: as before
        return lacking(lacks, row, policy)
    if not checks.serves(row, policy, ledger, register):
        return Quiet("the ask about the outcome item it serves waits for a person's word (core.checks)", "person")
    return Held(paid, "agent" if paid.endswith(spend.REPLAN) else "person") \
        if (paid := spend.holds(req, item.key, ledger)) else item_role(row, item, policy, register)


def listed(ledger: Ledger) -> dict[str, tuple[Row, plans.Item]]:
    """Each planned item by its key, upper case: (the request whose plan lists it, the item), the oldest plan's where
    two list it."""
    return {i.key.upper(): (req, i) for req in plans.planned(ledger)[::-1] for i in plans.items(req)[::-1]}


def why_held(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None, now: datetime,
             levers: control.Levers, items: dict[str, tuple[Row, plans.Item]] | None = None) -> str | None:
    """Why dispatch holds the open work on `row` back, read as `run` reads it and changing nothing: `shut_why` of the
    request it is, or of the request whose plan lists it (`items`, `listed`, read once for many rows), then `held_back`
    of that item, whoever holds it on the board; the admission as each request's row keeps it (`holds_slot`), never
    made here. A `Held` says whose act ends it. None when nothing holds it back, or it is no request and no plan lists
    it, or intake has not routed it (no row of the board's is so past its first event). core.health's `stuck` reads it
    (STK-5838), so the watch and dispatch read one gate."""
    req, item = (items if items is not None else listed(ledger)).get(row.id.removeprefix("board:").upper(),
                                                                     (None, None))
    req = req or (row if intake.kind_of(row) == "request" else None)
    if req is None or row.closed is not None or not row.data.get("route"):
        return None
    admitted = ({req.id.removeprefix("board:")} if holds_slot(req, ledger) else set()) \
        if policy.selection and req.data.get("plan") else None
    if (shut := shut_why(req, policy, ledger, now, levers, admitted)) is not None or item is None:
        return shut or None
    why = held_back(req, item, row, policy, ledger, register or [], now)
    return why if isinstance(why, str) and why else None


def run(board, policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
        levers: control.Levers | None = None, shift: core_shift.Shift | None = None,
        control_issue: str | None = None) -> tuple[int, list[str]]:
    """One dispatch pass: (how many items, requests to draft and requests to plan it gave to agents, "<item>: <why>"
    for each it could not give). `levers`: what the control issue's words set (core.control); the files' values without
    it. `shift`: the shift that stands (core.shift); none without it. `control_issue`: its key, never given to plan.
    The watch calls it only where the gate (core.writing) writes `dispatch` on a board with `runs` that no `hold` or
    `stop` holds (its rows `stopped`, ported from this function's own check, dispatch.py:479 at 4a3c6a51)."""
    levers = levers or control.Levers()
    shift = shift or core_shift.Shift()
    assign = board.assign
    used: dict[str, int] = {}
    read: dict[str, Actor] = {}

    def people() -> dict[str, Actor]:
        if not read:
            try:
                read.update(agents_of(board))
            except Exception as err:  # noqa: BLE001 - `run` stops its pass on it, the drafts and plans name it
                raise Unread(err) from err
        return read
    try:
        n, failed = drafts(assign, people, policy, ledger, register, now, levers, used)
    except NotImplementedError:
        return 0, []                            # this board cannot assign: nothing changes
    if any(f.startswith("agents: ") for f in failed):
        return n, failed                        # the board's agents could not be read: the next pass tries again
    planned = reactions.run(board, policy, ledger, register, now, "assign", ("dispatch",), levers, control_issue,
                            give=assign, people=people, used=used)      # the plan handoff, a row (core.reactions)
    m, more = planned.of("request.unplanned")
    n, failed = n + m, failed + more + unfiled(policy, ledger, control_issue, now) + \
        planned.of("request.adoptable")[1]     # an adoption gives nothing out itself
    if planned.stopped:
        return n, failed                        # writes turned off, this board cannot assign, or no agents were read
    admitted = admit(policy, ledger, now, levers, shift) if policy.selection else None
    for req in sorted(plans.planned(ledger), key=lambda r: given_order(r, policy, ledger, shift)):
        rkey = req.id.removeprefix("board:")
        shut = shut_why(req, policy, ledger, now, levers, admitted)
        if shut is not None:
            if shut and not isinstance(shut, Quiet):
                failed.append(f"{rkey}: {shut}")
            for item in plans.items(req) if req.closed is None else ():
                row = ledger.get(f"board:{item.key}")
                passed_over(row, shut if waiting(row, policy, ledger) else "", ledger, now)
            continue
        for item in plans.items(req):
            row = ledger.get(f"board:{item.key}")
            try:
                why = gate(req, item, row, policy, ledger, register, now, levers, people, used)
            except Unread as err:
                return n, [*failed, f"agents: {err}"]
            if isinstance(why, str):
                if why and not isinstance(why, Quiet) and why not in (NO_SLOT, SEAT_OUT):
                    failed.append(f"{item.key}: {why}")
                passed_over(row, why, ledger, now)
                continue                        # a wait (`gate`): a later pass gives it
            who, role, by = why
            agent, slots = policy.person(who.id), levers.slots(role)
            try:
                given = assign(item.key, who.id)
            except NotImplementedError:
                return n, failed                # this board cannot assign: nothing changes
            except Exception as err:  # noqa: BLE001 - a write the board refused is tried again next pass
                failed.append(f"{item.key}: {err}")
                continue
            if given is False:
                continue                        # done or cancelled on the board since the read: its own event follows
            used[agent] += 1
            n += 1
            event = f"dispatch:{item.key}"
            row.data["dispatched"] = {"agent": who.id, "at": now.isoformat(), "role": role.name}
            row.data.pop(PASSED_OVER, None)
            ledger.put(row)
            ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                     event=event, verdict="record", rule=RULE,
                                     reason=f"Gave {item.key} to {who.name}, as {role.name}{by}: {used[agent]} of "
                                            f"{slots} at once{', expedite past its slots' if used[agent] > slots else ''}."))
            starts.expect(row, who, "assignment", now, event, ledger)   # checked on a later pass
            if admitted is None:                # without a selection.yml its first given item admits the request
                twins.admitted(req, policy, ledger, now)
    return n, failed + twins.post(board, ledger)
