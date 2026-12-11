# SPDX-License-Identifier: BUSL-1.1
"""Appetite: a request whose phase has passed its appetite is held, and a person is asked, before more runs are spent
(STK-3028, per phase since STK-3093). Carried over from the control plane's appetite duty (its
tools/release_guard.py), with one appetite per phase of a request in place of its ladder of brackets per class.

The appetites. A request's playbook (playbooks.yml, kept on its row as `playbook`, core.engine) gives each phase the
squad works an `appetite`, in agent runs: 3 to plan and 12 to build for the default pack's `change`. Each phase is
counted against its own appetite, never against their sum. Runs are attributed to `plan` and `build` only, so an
appetite on any other phase holds nothing. A request whose playbook the pack does not name, or whose playbook gives
neither phase an appetite, is never held for one; nor is standing work.

The count. The runs core.metrics `counted_runs` counts (a run woken by a person's word alone is left out), on the
request and on every issue below it: a run belongs to the request of its issue (core.checks `request_of`). Each run
counts to one phase, by core.phases' definition (`run_phase`, as core.zoom `runs_by_phase` counts): a run on the
request by the agent of a role that may plan is `plan`'s until the first issue under the request starts (moves into
the started state, or has a run); every other run on it, and every run on an issue under it, is `build`'s. Both phases
are counted from the latest `release` or `appetite <n>` that stood on the request, else from its first run, and never
from before the team adopted (core.adoption): a ledger seeded with history counts from the adoption, as the control
plane counted from the release its own ledger recorded (tools/release_guard.py:227 and :795, STK-1273).

A phase passes its appetite on its run past it: the 4th plan run or the 13th build run for `change`. Which phase a run
is in is known only once it ran (a planner's run before any issue started is the plan's), so the plan's 3 runs end in
build, never in a hold, and the hold comes on the run that passed.

`appetite <n>`, said on the request by a person who holds `appetite` (`release` while people.yml names none,
core.commands), gives the phase the request is in when it is said n runs from then, in place of its playbook's appetite,
until its next `release`, which gives it its playbook's again. The phase it is in is `build` once an issue under it has
started or one of its runs was the build's, else `plan`; the other phase keeps its playbook's appetite. Either word
starts both counts again and lifts a hold, as any later word does (core.engine `held`). Anyone else's is refused and
changes nothing, and so is `appetite 0`.

The hold. Each pass of the watch, with the board's `dispatch` write on and outside the watch week, runs `run` before
dispatch: an open request with a phase past its appetite, and that is not on hold, is held, whether or not the
`asks` write is on, as dispatch refuses an item that is not released whether or not its ask can be posted. The hold is a
`hold` on the request's row, said by Mandately (rule `command.hold`, verdict proceed, event
`appetite.hold:<key>@<time>`, data `held_by: appetite`), a ledger record and no board write, so dispatch gives none of
its items (core.dispatch `ready`): nothing more of it is handed over. Whatever reads the ledger reads it as any hold
(the admission, the merge check, the shipper). The runner and an agent's brief read the issue's own history from the
board (core.brief `read`), where this hold is not written, so they do not see it yet. Then, with the `asks` write on,
one ask on the request, in the one ask shape, to the people who hold `release`, naming the phase and its count:
`appetite <n>` raises that phase's appetite, `release` goes on with both counts started again, `hold` stops it. The ask
keeps the hold it is for (`asks.Ask.holds`), so lifecycle.yml `asks.reach` reads it as the ask of a hold that stops its
work (`holds_work`), and whether a person approved that work (`holds_approved_work`); an open one asked before it kept
its hold gets it from the hold that stands (STK-3557). While an ask of this rule on the request is open, no other is
posted; one the board did not take is posted again on the next pass (core.asks `unposted`). With `asks` off the hold
stands and its ask waits: the first pass with `asks` on posts it, as it posts any hold that stands without one. It
closes on the first of those words from a person who holds `release`, or as moved once the request closes. A `go` or a
`ship` lifts no hold (lifecycle.yml `hold.lifted_by`): the request stays held. Neither is a word the ask takes
(core.asks `takes_go`, the control plane's cp/intake.py:1586-1591): the ask stays open, and the reply is kept on it as
one that answers nothing; only `release` or `appetite` lets the request go on. Before STK-3557 a `go` closed the ask,
and the hold stood with no ask open.

The hold lifts when the count no longer supports it (STK-3285), on every pass with the `dispatch` write on: an appetite
raised in playbooks.yml, or a count that starts at the adoption, leaves no phase past its appetite. The lift is one
transition on the request, said by Mandately (rule `command.lift`, event `appetite.lift:<key>@<time>`), a later word
than the hold, so the request is not held; its open ask closes as moved, with the same note. It lifts only the
appetite's own hold while that is the latest word on the request and the issues above it: a person's `hold` never
lifts. And the ask shows the appetite that stands: the ask keeps the phase and appetite it named (`shows`), and an
open one that names another (the playbook's appetite changed, or the phase moved on) closes as moved and is asked
again, once for each.

Not carried over from the control plane: its ladder (a lineage that moved since the last bracket goes on to the next
by itself) and its exemption for work the Conductor approved.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from mandately.core import adoption, asks, checks, engine, metrics, phases, plans, reads, roles
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition, base_of
from mandately.core.playbooks import book_of
from mandately.core.policy import PolicySet
from mandately.core.roles import Role

RULE = "playbooks.appetite"     # the policy line the hold's ask cites
NEEDS = "release"               # the right whose holders are asked
RIGHT = "appetite"              # who may say `appetite <n>`: `release` while people.yml names none (core.policy RIGHTS)
HOLD = "appetite.hold:"         # the hold's event id: this, the request's key, `@` and the time it was held
HOLDER = "appetite"             # its data's engine.HELD_BY: the appetite said it
LIFT = "appetite.lift:"         # the lift's event id, the same way: the count no longer supports the hold
LIFTED = "command.lift"         # the lift's rule: a word later than the hold, said by Mandately (core.engine `held`)
WORD = "command.appetite"
PHASES = ("plan", "build")      # the phases core.zoom attributes runs to, in order


@dataclass(frozen=True)
class Phase:
    name: str                   # `plan` or `build`
    runs: int                   # its counted runs since the count started
    appetite: int               # the runs it may take: its playbook's, or what the `appetite <n>` that stands gave it
    said: bool = False          # its appetite is the `appetite <n>`'s

    @property
    def passed(self) -> bool:
        return self.runs > self.appetite


@dataclass(frozen=True)
class Count:
    request: str                # the request's key
    phases: tuple[Phase, ...]   # each phase its playbook gives an appetite, in PHASES' order
    playbook: str
    since: Transition | None    # the `release` or `appetite <n>` the count starts at; None: from its first run
    said: int | None = None     # n, when an `appetite <n>` set a phase's appetite
    adopted: datetime | None = None     # the adoption, when the count starts there, after `since` (core.adoption)

    @property
    def passed(self) -> Phase | None:
        """The first phase past its appetite; None while none is."""
        return next((p for p in self.phases if p.passed), None)

    @property
    def spent(self) -> bool:
        return self.passed is not None

    def phase(self, name: str) -> Phase | None:
        return next((p for p in self.phases if p.name == name), None)


@dataclass
class Result:
    held: list[str] = field(default_factory=list)       # "<key>: <runs> of <appetite> to <phase>", held on this pass
    lifted: list[str] = field(default_factory=list)     # the keys whose appetite hold lifted on this pass
    posted: int = 0                                     # asks posted on the board
    unposted: list[str] = field(default_factory=list)   # asks the board did not take, tried again: "<key>: <why>"


def budget(playbook: str | None, policy: PolicySet) -> dict[str, int] | None:
    """A playbook's appetites by phase, `plan` and `build` only, in that order. None for a playbook the pack does not
    name, a standing one, or one that gives neither phase an appetite."""
    book = policy.playbooks.playbooks.get(str(playbook or "")) if policy.playbooks else None
    if book is None or book.standing:
        return None
    own = {ph.name: ph.appetite for ph in book.phases if ph.appetite and ph.name in PHASES}
    return {name: own[name] for name in PHASES if name in own} or None


def said(t: Transition, ledger: Ledger) -> int | None:
    """The runs an `appetite <n>` that stood gave (its `n`), by its event id; a copy said for another issue reads the
    word it copies."""
    base = base_of(t)
    raw = ledger.marks(f"{engine.APPETITE_MARK}{base}").get(f"{engine.APPETITE_MARK}{base}")
    return int(raw) if raw and raw.isdigit() else None


def restart(req: Row, ledger: Ledger) -> Transition | None:
    """The latest `release` or `appetite <n>` that stood on the request: the count starts there."""
    last = None
    for t in engine.history(req.id, ledger):
        if t.verdict == "proceed" and (t.rule == WORD or engine._release_word(t)) and (last is None or t.at >= last.at):
            last = t
    return last


def counts(policy: PolicySet, ledger: Ledger, register: list[Role] | None = None) -> dict[str, Count]:
    """Each open request with an appetite and a counted run, by its key: each phase's runs since its count started,
    and its appetite."""
    register = roles.pack() if register is None else register
    planners = {a.lower() for a in plans.planners(register)}
    s = phases.seen(ledger)
    adopted = adoption.at(ledger)
    owner: dict[str, Row | None] = {}
    runs: dict[str, list[Row]] = {}                     # by request
    for r in metrics.counted_runs(ledger):
        key = str(r.data.get("request") or "")
        if not key:
            continue
        if key not in owner:
            row = reads.look(ledger, f"board:{key}")     # read for its lineage alone: never copied
            owner[key] = checks.request_of(row, policy, ledger, register) if row is not None else None
        req = owner[key]
        if req is not None and req.closed is None:
            runs.setdefault(req.id, []).append(r)
    out = {}
    for rid, rs in runs.items():
        req = ledger.get(rid)
        book = book_of(req.data.get("playbook"), policy.playbooks)
        own = budget(book, policy)
        if own is None or checks.standing(req, policy):
            continue
        key = rid.removeprefix("board:")
        first = phases.plan_ended(req, policy, ledger, s)
        phase = {r.id: phases.run_phase(r, s.boards.get(metrics.run_issue(r), req), policy, ledger, planners, s)
                 for r in rs}
        since = restart(req, ledger)
        n = said(since, ledger) if since is not None and since.rule == WORD else None
        given = None
        if n is not None:
            given = "build" if (first is not None and first <= since.at) or \
                any(phase[r.id] == "build" and r.opened < since.at for r in rs) else "plan"
            given = given if given in own else next(iter(own))
        begin = since.at if since is not None else None
        late = adopted if adopted is not None and (begin is None or adopted > begin) else None
        begin = late or begin
        out[key] = Count(key, tuple(
            Phase(name, sum(1 for r in rs if phase[r.id] == name and (begin is None or r.opened >= begin)),
                  n if name == given else appetite, name == given)
            for name, appetite in own.items()), book, since, n, late)
    return out


def standing_hold(req: Row, ledger: Ledger, policy: PolicySet | None = None) -> Transition | None:
    """The appetite's hold on the request, while no word that lifts a hold (core.engine `hold_word`) or another `hold`
    came after it there; else None."""
    t = engine.standing([req.id], ledger, policy)
    return t if t is not None and t.data.get(engine.HELD_BY) == HOLDER else None


def _source(c: Count, p: Phase) -> str:
    if p.said and c.since is not None:
        return f"the `appetite {c.said}` {c.since.actor} said"
    return f"its playbook `{c.playbook}`"


def _from(c: Count) -> str:
    if c.adopted is not None:
        return f"since the adoption of {c.adopted.day} {c.adopted:%B %Y}, {c.adopted:%H:%M} UTC"
    if c.since is None:
        return "since its first run"
    word = f"appetite {c.said}" if c.said is not None else "release"
    at = c.since.at
    return f"since the `{word}` of {at.day} {at:%B %Y}, {at:%H:%M} UTC"


def hold(c: Count, policy: PolicySet, ledger: Ledger, now: datetime) -> Transition | None:
    """Hold the request with a phase past its appetite: a `hold` on its row, said by Mandately. None when the ledger
    does not hold the request, holds this hold already, or no phase is past its appetite."""
    req, p = ledger.get(f"board:{c.request}"), c.passed
    if req is None or p is None:
        return None
    t = Transition(req.id, now, req.state, asks.ASKER.id, asks.ASKER.type, from_state=req.state,
                   event=f"{HOLD}{c.request}@{now.isoformat()}", verdict="proceed", rule="command.hold",
                   reason=f"Held at {p.runs} agent runs to {p.name} {_from(c)}: its {p.name} appetite is {p.appetite}, "
                          f"from {_source(c, p)}. Nothing more of it starts until a person who holds `release` says "
                          "`appetite <n>` or `release`.",
                   data={engine.HELD_BY: HOLDER})
    return t if ledger.record(t) else None


def ask_for(c: Count, policy: PolicySet, hold: str | None = None) -> asks.Ask:
    """The one ask a hold raises, to the people who hold `release`, naming the phase past its appetite (the first,
    when both are); `hold`, the hold's event, which the ask is the ask of (`asks.Ask.holds`)."""
    key, p = c.request, c.passed or c.phases[0]
    who = [x for x in asks.holders(policy, NEEDS) if not policy.is_agent(x)]
    own = ", ".join(f"{n} to {name}" for name, n in (budget(c.playbook, policy) or {}).items())
    return asks.Ask(
        ref=key, needs=NEEDS, who=who,
        what=f"{key} has passed its {p.name} appetite of {p.appetite} agent runs and is held. How should it go on?",
        why=f"{p.runs} agent runs to {p.name} {_from(c)}, on {key} and the issues below it. Its {p.name} appetite is "
            f"{p.appetite}, from {_source(c, p)}. A planner's run on {key} is the plan's until the first issue below "
            f"it starts; every other run is the build's. Runs a person's word alone woke are not counted. "
            f"({policy.rule(RULE)})",
        options=[("appetite <n>", f"{key} gets n more agent runs to {p.name} from now and goes on, such as "
                                  "`appetite 10`"),
                 ("release", f"{key} goes on, and each count starts again at its playbook's {own}"),
                 ("hold", f"{key} stays held, and nothing more runs on it until someone says otherwise")],
        recommended="none", none_because="it depends on what its last runs did, so read them first",
        if_no_answer=f"{key} stays held: none of its items goes to an agent and no agent run starts on it.",
        holds=hold)


def _open_asks(key: str, ledger: Ledger) -> list[Row]:
    return [r for r in asks.waiting(key, ledger) if str(r.data.get("rule") or "").startswith(f"{RULE}@")]


def _answer(policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Close each open appetite ask on an `appetite <n>` a person who holds `appetite` said since it was raised, or as
    moved once its request closed. `release` and `hold` close it as every ask for `release` (core.watch); a `go`
    answers nothing here (core.asks `takes_go`)."""
    for row in list(ledger.rows(kind="ask", open_only=True)):
        if row.closed is not None or not str(row.data.get("rule") or "").startswith(f"{RULE}@") or not row.refs:
            continue
        req = ledger.get(row.refs[0])
        since = datetime.fromisoformat(row.data["waiting_since"])
        by = next((t for t in ledger.transitions(row.refs[0], since=since) if t.rule == WORD and t.verdict == "proceed"
                   and t.actor_type == "person" and not policy.is_agent(t.actor)
                   and policy.has_role(t.actor, RIGHT)),
                  None) if req is not None else None
        if by is not None and row.state == "open":
            asks.answered(row, by, ledger)
        elif by is not None:
            asks.withdrawn(row, f"{by.actor} said `appetite` first.", by.at, by.event, ledger)
        elif req is None or req.closed is not None:
            asks.moot(row, "The request closed.", now, f"{row.data['event']}#closed", ledger)


def shows(c: Count) -> str:
    """What the ask of the hold names: the phase past its appetite (the first, when both are) and that appetite."""
    p = c.passed or c.phases[0]
    return f"{p.name}={p.appetite}"


def standing(req: Row, ledger: Ledger, policy: PolicySet | None = None) -> Transition | None:
    """The appetite's hold on the request while it is the latest word that stood on the request and the issues above
    it (core.engine `held` reads them all, passing by a `hold` its ask's own word lifted, STK-5335), so lifting it
    lifts no person's `hold`; else None."""
    t = standing_hold(req, ledger, policy)
    s = engine.standing(engine.lineage(req.id, req.data.get("parent"), ledger), ledger, policy) if t else None
    return t if s is not None and (s.row_id, s.event) == (t.row_id, t.event) else None


def lift(req: Row, c: Count | None, ledger: Ledger, now: datetime,
         policy: PolicySet | None = None) -> Transition | None:
    """Lift the appetite's hold on `req` that its count `c` (None: no counted run) no longer supports, with a note, and
    close its open ask as moved. None when no such hold stands, or the count still passes."""
    if c is not None and c.spent:
        return None
    t = standing(req, ledger, policy)
    if t is None:
        return None
    key = req.id.removeprefix("board:")
    now_ = ", ".join(f"{p.runs} of {p.appetite} to {p.name}" for p in c.phases) + f" {_from(c)}" if c else \
        "no counted run"
    why = f"The appetite's hold lifts: no phase is past its appetite now ({now_})."
    out = Transition(req.id, now, req.state, asks.ASKER.id, asks.ASKER.type, from_state=req.state,
                     event=f"{LIFT}{key}@{now.isoformat()}", verdict="proceed", rule=LIFTED, reason=why)
    if not ledger.record(out):
        return None
    for row in _open_asks(key, ledger):
        asks.moot(row, why, now, f"{row.data['event']}#lifted", ledger)
    return out


def run(poster, policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None = None,
        holding: bool = True, asking: bool = True) -> Result:
    """One pass (module docstring): close the asks a word answered; with `holding` (the board's `dispatch` write),
    lift each appetite hold the count no longer supports and hold each request with a phase past its appetite; with
    `asking` (its `asks` write), post the ask of each appetite hold that stands and has none showing the appetite that
    stands, through `poster(ref, text, who)` (the watch's), a hold an earlier pass recorded included."""
    res = Result()
    _answer(policy, ledger, now)
    found = counts(policy, ledger, register)
    for req in list(ledger.rows(kind="request", open_only=True)) if holding else ():
        if req.closed is None and \
                lift(req, found.get(req.id.removeprefix("board:")), ledger, now, policy) is not None:
            res.lifted.append(req.id.removeprefix("board:"))
    for c in found.values() if holding else ():
        req = ledger.get(f"board:{c.request}")
        if not c.spent or engine.held(engine.lineage(req.id, req.data.get("parent"), ledger), ledger, policy):
            continue
        if hold(c, policy, ledger, now) is not None:
            res.held.append(f"{c.request}: {c.passed.runs} of {c.passed.appetite} to {c.passed.name}")
    for c in found.values() if asking else ():
        req = ledger.get(f"board:{c.request}")
        t = standing_hold(req, ledger, policy)
        if t is None or not c.spent:
            continue
        for row in _open_asks(c.request, ledger):     # asked before an ask kept the hold it is for (STK-3557)
            if not row.data.get("holds") and asks.raised_by(row) == t.event:
                row.data["holds"] = t.event
                ledger.put(row)
        stale = [r for r in _open_asks(c.request, ledger) if r.data.get("shows") not in (None, shows(c))]
        for row in stale:
            asks.moot(row, f"The appetite that stands is {c.passed.appetite} to {c.passed.name}, so it is asked "
                           "again.", now, f"{row.data['event']}#{shows(c)}", ledger)
        if _open_asks(c.request, ledger):
            continue
        was = ledger.get(asks.row_id(c.request, Event("board", "appetite", t.at, c.request, asks.ASKER, id=t.event)))
        eid = t.event if was is None else f"{t.event}#{shows(c)}" \
            if was.data.get("shows") not in (None, shows(c)) else None
        raised = Event("board", "appetite", t.at, c.request, asks.ASKER, id=eid or t.event)
        if eid is None or ledger.get(asks.row_id(c.request, raised)) is not None:
            continue                            # asked about this hold and this appetite already, answered or closed
        made, why = asks.post(ask_for(c, policy, t.event), raised, policy.rule(RULE), now, poster, ledger,
                              {"shows": shows(c), **({"base": base_of(t)} if eid != t.event else {})})
        if made is not None and why is None:
            res.posted += 1
        elif why is not None:
            res.unposted.append(f"{c.request}: {why}")
    return res
