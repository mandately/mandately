# SPDX-License-Identifier: BUSL-1.1
"""Idle with work (STK-4672): an agent with a free slot and no live run while there is work it could take, read from
the ledger alone in the watch's pass (core.health `idle_with_work`), and the minutes it stays so, by day and agent.

`read(policy, ledger, now, register)` gives each agent of the register that takes items (a role that builds or plans,
core.roles `takes_items`) and is idle now: no live run of its (core.metrics `counted_runs`, a run a person's word alone
woke holding none, as core.dispatch counts) and a free slot (core.dispatch `_used` under its role's slots, a
`capacity` word's included). The work it could take is each open item of a plan (core.plans) that dispatch waits to
give (core.dispatch `waiting`) to its role, as routing.yml routes it (core.dispatch `item_role`), released with its
request, whose `after` items are met and whose work waits on no agent (core.selection `lineage_wait`): work that waits
on a person, a day, another issue or a check is no work it could take. Nor is work dispatch holds back whoever takes
it, read from dispatch's own rules, after the reasons a person set below (core.dispatch `shut_why` and `held_back`: a
filing that lacks a part, a first phase not ended, an outcome it does not serve yet, being planned), nor work whose
request the admission's rows skip (core.dispatch `asks_slot`), so what is named `give` is what the pass's dispatch
gives (STK-5745: in the week to 2026-12-14, 20 of 23 heals of this finding came back within 48 hours, the work held by
its filing's box check, its first phase or its request's `skip`, which this module did not read). What holds such an
item, first match:

- a reason a person set or a limit, named and never a finding (REASONS): a park on it or its request (lifecycle.yml
  `waits.holds` `parked`), a `hold` on it or above it, or the appetite's hold, which is a spend cap (core.appetite), a
  `hold`, `pause` or `stop` on the control issue (core.control; a `pause` holds all but expedite), a paid step not
  approved (core.spend `holds`), its agent's seat at its usage limit (core.seats), a request not admitted outside the
  admission windows (selection.yml `params.windows`), or a full WIP (`params.wip`) whose slots are each held by work
  an agent acts on (`wip`), or by work that only waits out its quiet time (lifecycle.yml `landing.quiet_min`, `quiet`);
- else nothing a person set: its request waits for a slot that a request holds while its work waits on no agent (A6,
  core.selection `lineage_wait`, STK-4671's reading: its own land on a person's look, its items on a box check or CI),
  `slot`; its request waits for a slot while one is free, `admit`; or it may be given now, `give`.

An agent with work of the second kind is idle with work: core.health names it, `facts.why` saying what holds the work,
a reason a person set on its other work included, and `facts.slots` the requests that hold a slot while their work
waits on no agent, which each pass's admission frees (core.dispatch `admit`, the A6 row). An agent whose work is all of
the first kind is named by its reasons only. Nothing waiting is nothing.

`record` keeps the measure on each pass (core.health `keep`): the minutes since the pass before, at most STEP (a watch
that stopped is the `watch` finding's, not idle time), split at midnight UTC, added to the day's mark `idle:<day>`,
{agent: {role, idle, held: {reason: minutes}, waits: {why: minutes}}}; an agent idle with work adds to `idle`, one held
only to each reason that holds its work. An idle minute also counts under why its work waits (`waits`, WAITS: the first
that any of its work holds), so each idle minute has its reason, as each held one has (STK-4996). The last pass's
reading is the mark NOW. `minutes(ledger, day)` reads a day back (`mand health`, the dashboards' `idle.*` rows), and the
signed export carries the marks (evidence.export MARKS, STK-4996), so a day is read off a copy of the stack's ledger
too. The control plane counted no idle time: its `slot_waits` (cp/lineage.py:491-534, the WIP rule D64) freed a slot
held by waiting work, which core.dispatch's A6 is, and its `idle_lineage` (cp/steps/invariants.py:636-664 at 1f1b912d^)
named a lineage that held a slot with nothing recorded for 4 hours, which core.health `slots` is; it had no answer for
an agent idle while work waited, which this is new for.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mandately.core import (agents, appetite, checks, control, dispatch, engine, intake, metrics, plans, seats, selection,
                            spend, waits)
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import PolicySet
from mandately.core.reads import peek
from mandately.core.roles import Role

REASONS = ("hold", "pause", "stop", "seat", "window", "quiet", "spend", "park", "wip")
SAID = {"hold": "a `hold`", "pause": "a `pause`", "stop": "a `stop`", "seat": "its seat's usage limit",
        "window": "the admission windows", "quiet": "a request's quiet time", "spend": "a spend cap",
        "park": "a park", "wip": "the in-progress limit"}
MARK, NOW = "idle:", "idle:now"         # the day's measure `idle:<YYYY-MM-DD>`, and the last pass's reading
WAITS = ("give", "admit", "slot")       # why work nothing a person set holds waits, first match: an item that may be
#                                         given now, a request that waits while a place is free, or for a place another
#                                         request holds with work that waits on no agent (`Idle.work`'s `waits`)
STEP = timedelta(minutes=15)            # the most one pass adds: core.health WATCH_AFTER, the watch's own floor


@dataclass
class Idle:
    agent: str                          # its id, as people.yml resolves it (`policy.person`)
    role: str
    work: list[dict] = field(default_factory=list)          # {key, request, waits}: nothing a person set holds it
    slots: list[dict] = field(default_factory=list)         # {key, wait}: slots held by work that waits on no agent
    held: dict[str, list[str]] = field(default_factory=dict)    # reason -> the items it holds

    @property
    def subject(self) -> str:
        return agents.row_id(self.agent)

    def why(self) -> str:
        """What holds its work, in words a person reads (`facts.why`, core.notify's digest)."""
        out = []
        for w in self.work:
            out.append(f"{w['key']} waits for a place in progress, and " + ", ".join(
                f"{s['key']} holds one while its work waits on no agent ({s['wait']})" for s in self.slots)
                if w["waits"] == "slot" else f"{w['key']} waits for a place in progress while one is free"
                if w["waits"] == "admit" else f"{w['key']} can be given now")
        out += [f"{', '.join(keys)} {'is' if len(keys) == 1 else 'are'} held by {SAID[r]}"
                for r, keys in self.held.items()]
        return "; ".join(out)


def read(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None) -> list[Idle]:
    """Each agent of the register idle now with work it could take, or held only by a reason a person set (module
    doc), in the order the plans name their items; [] without a register."""
    levers = control.levers(control.at_issue(ledger), ledger)
    live = {policy.person(str(r.data.get("agent") or "")) for r in metrics.counted_runs(ledger) if r.closed is None}
    who = _agents(policy, ledger, register or [])
    sel = policy.selection
    params = (sel or {}).get("params") or {}
    today, got, used, memo = checks.instant(now), {}, {}, {}     # as dispatch reads a wait (STK-5555)

    def slots() -> tuple[bool, list[dict], bool]:          # read once, and only for work that waits for a place
        if not memo:
            memo["slots"] = _slots(policy, ledger, now, params)
        return memo["slots"]
    for req in plans.planned(ledger):
        for item in plans.items(req) if req.closed is None else ():
            row = ledger.get(f"board:{item.key}")
            if not dispatch.waiting(row, policy, ledger):
                continue
            routed = dispatch.item_role(row, item, policy, register or [])
            if isinstance(routed, str):
                continue                                    # no role takes it, or a routing row gives it to no agent
            role = routed[0]                                # the role whose agent dispatch gives it to
            agent = who.get(role.name)
            if agent is None:
                continue                                    # no id its runs carry: whether it runs is not known
            if agent not in used:
                used[agent] = dispatch._used(agent, policy, ledger)
            if agent in live or used[agent] >= levers.slots(role):
                continue
            hold = _hold(req, item, row, role, agent, policy, ledger, register or [], now, today, levers, sel, params,
                         slots)
            if hold is None:
                continue
            idle = got.setdefault(agent, Idle(agent, role.name))
            if hold in REASONS:
                idle.held.setdefault(hold, []).append(item.key)
            else:
                idle.work.append({"key": item.key, "request": req.id.removeprefix("board:"), "waits": hold})
                idle.slots = [*slots()[1]] if hold == "slot" else idle.slots
    return list(got.values())


def _hold(req: Row, item: plans.Item, row: Row, role: Role, agent: str, policy: PolicySet, ledger: Ledger,
          register: list[Role], now: datetime, today: str, levers: control.Levers, sel, params: dict,
          slots) -> str | None:
    """What holds an item the agent could take (module doc): a REASONS name, `slot`, `admit` or `give`; None when it is
    no work an agent could take now."""
    rkey = req.id.removeprefix("board:")
    if not (intake.released(row, policy, ledger) and intake.released(req, policy, ledger)):
        return None
    held = [got[0] for r in (row, req) if (got := waits.read(policy.waits_holds, r, policy, ledger, today))]
    if "parked" in held:
        return "park"
    if (t := engine.standing(engine.lineage(row.id, row.data.get("parent"), ledger), ledger, policy)) is not None:
        return "spend" if t.data.get(engine.HELD_BY) == appetite.HOLDER else "hold"
    if held or any(not dispatch._after_met(k, rkey, waits.for_code(row, policy), req, policy, ledger)
                   for k in item.after) or selection.lineage_wait(item.key, now, policy, ledger) is not None:
        return None                                         # it waits on a person, a day, other work or a check
    if levers.held is not None or not levers.may_start(dispatch._class_of(req, ledger)):
        return "hold" if levers.held is not None else levers.mode
    seat = policy.routing.seat_of(role.agent, agent) if policy.routing is not None else None
    if seat and seats.held(seat, ledger, now):
        return "seat"
    if spend.holds(req, item.key, ledger):
        return "spend"
    if dispatch.shut_why(req, policy, ledger, now, levers) is not None or \
            isinstance(dispatch.held_back(req, item, row, policy, ledger, register, now), str):
        return None                                         # dispatch holds it back, whoever takes it (module doc)
    if sel is None or dispatch.holds_slot(req, ledger):
        return "give"
    if not dispatch.asks_slot(req):
        return None                                         # the admission reads its work as waiting (module doc)
    if not selection.in_window(now, params):
        return "window"
    full, waiting, quiet = slots()
    return "admit" if not full else "slot" if waiting else "quiet" if quiet else "wip"


def _slots(policy: PolicySet, ledger: Ledger, now: datetime, params: dict) -> tuple[bool, list[dict], bool]:
    """(whether every WIP slot is held, the holders whose work waits on no agent past a quiet time, whether one waits
    out only its quiet time)."""
    held = [r for r in plans.planned(ledger) if dispatch.holds_slot(r, ledger)]
    wip = params.get("wip")
    waiting, quiet = [], False
    for r in held:
        key = r.id.removeprefix("board:")
        if (wait := selection.lineage_wait(key, now, policy, ledger)) is None:
            continue
        if _quiet(r, policy, ledger, now):
            quiet = True
        else:
            waiting.append({"key": key, "wait": wait})
    return wip is not None and len(held) >= int(wip), waiting, quiet


def _quiet(req: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> bool:
    """Does the request only wait out its quiet time: every issue under it closed, the last less than lifecycle.yml
    `landing.quiet_min` ago (core.selection `lineage_wait` reads it so)?"""
    key = req.id.removeprefix("board:").upper()
    kids = [r for r in ledger.rows(kind="request") if str(r.data.get("parent") or "").upper() == key]
    return bool(policy.landing_quiet and kids and all(k.closed is not None for k in kids)
                and now - max(k.closed for k in kids) < policy.landing_quiet)


def _agents(policy: PolicySet, ledger: Ledger, register: list[Role]) -> dict[str, str]:
    """Each role's agent by the id its runs carry: the agent the ledger's last push named so (core.agents `named`),
    else the one dispatch last gave the role's work to, else the role's agent as people.yml's aliases or `agents` name
    it. A role whose agent none of these names is left out: its runs could not be told from another's."""
    pushed = [Actor(r.id.removeprefix("agent:"), str(r.data["name"]), "agent")
              for r in ledger.rows(kind="agent") if r.data.get("name")]
    given = {str(g["role"]).lower(): str(g["agent"]) for g in sorted(
        (g for r in peek(ledger, "request") for g in (r.data.get("dispatched"), r.data.get("planning"))
         if isinstance(g, dict) and g.get("agent") and g.get("role")), key=lambda g: str(g.get("at") or ""))}
    out = {}
    for role in register:
        if role.agent:
            hit = agents.named(role.agent, pushed, policy.aliases)
            agent = hit.id if hit else given.get(role.name.lower()) or (
                role.agent if role.agent in policy.aliases or role.agent in policy.agents else None)
            if agent:
                out[role.name] = policy.person(agent)
    return out


# --- the measure ------------------------------------------------------------------------------------------------------
def record(ledger: Ledger, now: datetime, got: list[Idle], last: datetime | None) -> None:
    """Add the minutes since the pass before (`last`, at most STEP ago) to the day's mark (module doc), and keep this
    pass's reading as NOW. A pass that finds nobody idle and reads as the one before writes nothing, so it moves no
    screen (core.reads: a mark is a change, a cursor is not)."""
    at = max(last, now - STEP) if last is not None else now
    while got and at < now:                                 # the minutes up to each midnight on that midnight's day
        end = min(now, datetime.combine(at.date() + timedelta(days=1), datetime.min.time(), at.tzinfo))
        key, add = f"{MARK}{at.date().isoformat()}", (end - at).total_seconds() / 60
        day = json.loads(ledger.marks(key).get(key) or "{}")
        for i in got:
            a = day.setdefault(i.agent, {"role": i.role, "idle": 0, "held": {}})
            if i.work:
                a["idle"] = round(a["idle"] + add, 1)
                why = next(w for w in WAITS if w == "slot" or any(x["waits"] == w for x in i.work))
                a.setdefault("waits", {})[why] = round(a.get("waits", {}).get(why, 0) + add, 1)
            for r in () if i.work else i.held:
                a["held"][r] = round(a["held"].get(r, 0) + add, 1)
        ledger.set_mark(key, json.dumps(day, sort_keys=True))
        at = end
    said = json.dumps([{"agent": i.agent, "role": i.role, "work": [w["key"] for w in i.work], "held": i.held}
                       for i in got], sort_keys=True)
    if (ledger.marks(NOW).get(NOW) or "[]") != said:
        ledger.set_mark(NOW, said)


def minutes(ledger: Ledger, day: str) -> dict[str, dict]:
    """The day's measure (`record`): {agent: {role, idle, held: {reason: minutes}, and, once idle with work, waits:
    {why: minutes}}}; {} for a day with none."""
    key = f"{MARK}{day}"
    return json.loads(ledger.marks(key).get(key) or "{}")


def days(ledger: Ledger) -> list[str]:
    """The days with a measure, oldest first."""
    return sorted(k.removeprefix(MARK) for k in ledger.marks(MARK) if k != NOW)
