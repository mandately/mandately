# SPDX-License-Identifier: BUSL-1.1
"""Reactions (STK-3294): one executor for lifecycle.yml's rule rows (core.policy `Reaction`): "when this fact holds on
a row: move, wake, ask or assign, once", and a `hold`'s tree stopped and restored (`stop`, `restore`, STK-3356). It replaced five deciders that each repeated one skeleton (core.sendback,
core.runends, core.hostasks, core.afterlift and dispatch's `to_plan`), and records what it does under their rules and
event ids (RULES), which the ledger already holds. Each fact's reader says what the fact is and which rule of a team's
previous system (the control plane) it ports; each hold says why where it is defined (HOLDS).
It also runs heals.yml's rows (core.policy `_heals`, core.heals, STK-4540): `finding.open`, a finding the watch keeps
(core.health `keep`), each row's action of core.heals' registry or its wake, the finding moved to `healing`, then
`verifying` (`heals.healed`), with every rule here: once per spell, `max`, `after_min`, the holds and the gate; and
`finding.escalated`, a finding no heal fixed, on which each role of its row's `escalate` is woken once a spell
(core.policy `_escalations`, `heals.passed_on`, STK-4542).

In one place for every row: a fact on closed work never acts, and one older than `within_h` is never read. One that
happened before the executor first ran on this ledger (the mark FIRST, kept on its first pass with writes on: the
earliest mark of the deciders it replaced, else then) is recorded once and never acted on, so an upgrade, or a new
ledger that reads a team's history, wakes nobody for an old fact. A state is a standing condition, so a `state.entered`
row also counts from its own first run (ROWS, `row_first`): a row a team adds, a state's limit or the reminder, wakes
nobody for work that sat in the state before it. A condition that holds now (host work that blocks, a request with no
plan) has no time and is not held back so. A fact acts `after_min` minutes past it, at most `max` times, each repeat
`after_min` past the one before. A hold that stands keeps the fact for a later pass.

A state's `limits` are rows of the same type (core.policy `_limits`), on `state.entered`: a state's own `unless` stands
in front of them and of its `timeout_h` asks, recorded on the row while it stands (core.timeouts `note`, which reads
the holds here, `standing`), and a spell starts again where it lifts, so every limit counts its minutes from the lift.
Its `max` counts as its `counts` says (`counted`): `spell`, without it, anew in each spell; `work`, over the work's
whole time in the state, so neither a lift nor a way out and back acts it again (STK-3803). Work still in a state after
its last limit acted, with no ask to come, is named by core.health (`spent`).

An agent is never woken about its own run or entry, but a limit, minutes later, wakes it whoever entered: the
control plane's stall mentioned its Conductor whoever had moved the row (cp/steps/timeouts.py:1119). A wake reaches an
agent through the board's `wake`, which starts its run, and a person through a comment that mentions them; a board
that cannot start a run wakes nobody, and says so once. With a board that cannot make a write, nothing is recorded
and the entry acts on nothing more; any other refusal is said in the pass result and tried again on the
next pass, with nothing recorded. Each act is one transition on the fact's row, its event the fact's own id, so a
second pass or a restart does nothing twice; a later act on the same fact is `<its id>#<n>`, and carries the fact's id
in its data (FACT), as each act carries the row's name where its id names it (REACTION). An open ask a row posted
closes as moved once its fact ended for good (`over`). The watch enters the executor once for each of the board's
writes the rows' actions need, with the steps the write gate lets through (core.writing, STK-3622: rows whose actions
need a step it skips are not read), and dispatch for the `assign` row (core.dispatch `run`).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Callable, Iterator

from mandately.adapters.base import offers
from mandately.core import (agents, appetite, asks, checks, closing, control, dispatch, engine, heals, intake, lander,
                            mainline, metrics, minter, old_rules, plans, reads, review, seats, selection, starts, steps, timeouts,
                            trains, waits)
from mandately.core.checks import ISSUE
from mandately.core.events import Actor, Event
from mandately.core.ledger import BASE, VIA, Ledger, Row, Transition, base_of
from mandately.core.lines import and_list, said_hours
from mandately.core.policy import (ACTS, ASKED, FILER, HEAL_UNREAD, HOLDERS_OF, HOLDS as HOLD_NAMES, NOTE, STARTS,
                                   TRAIN_FACTS, WAITS, PolicySet, Reaction, catches, lifts_hold)
from mandately.core.roles import WRITES as WRITES_CHANGE, Role

BOT = Actor("mandately", "Mandately", "bot")
FIRST = "reactions:first"           # the mark: when the executor first ran on this ledger, ISO 8601
ROWS = "reactions:rows"             # the mark: when each `state.entered` row first ran here, by its key, as JSON
OLD_FIRST = ("sendback:first", "runends:first", "afterlift:first")     # the marks of the deciders it replaced
HOLDERS = ("agent", "person", "member")     # an assignee a wake reaches: an agent's run, or a person's mention
LEFT = "Left where it is"
WRITES = {"move": "dispatch", "wake": "dispatch", "assign": "dispatch", "ask": "asks",   # each action's board write
          "stop": "dispatch", "restore": "dispatch", "adopt": "dispatch"}     # adopt writes the ledger alone
TIMED = ("review.changes", "run.ended", "after.closed", "state.entered", "agents.differ",   # facts with a time
         "wait.replied", "change.waits", "hold.stands", "hold.lifted", "run.committed", "finding.open",
         "finding.escalated", *TRAIN_FACTS)
ROWED = ("state.entered", "change.waits",   # standing conditions: each row counts from its own first run (`row_first`)
         "hold.stands", "hold.lifted", "run.committed",     # `run.committed`: its heads are read from it (`keep_heads`)
         *TRAIN_FACTS)                      # a row a team adds acts on a train's facts from its own first run on
RULES = {"review.changes": "review.sent_back", "run.ended": "run.woken", "host.blocks": "hosts.asked",
         "after.closed": "after.lifted", "request.unplanned": "dispatch.plan",     # core.dispatch PLAN_RULE
         "state.entered": "state.entered", "step.blocks": "steps.asked", "agents.differ": "agents.asked",
         "wait.replied": "waits.replied", "change.waits": "change.waits", "hold.stands": "hold.stopped",
         "hold.lifted": "hold.restored", "run.committed": "run.committed",
         "request.adoptable": plans.ADOPTED, "finding.open": heals.HEALING, "finding.escalated": heals.PASSED_ON,
         **{f: f for f in TRAIN_FACTS}}     # a train's: recorded under its own name, on the train's record
HEADS = "heads"                     # on a worker's run row: its issue's agent branches when it ended (`keep_heads`)
ECHOES = "echoes"                   # beside HEADS: {head: a reviewed commit it makes the same change as} (`keep_heads`)
BEHIND = "behind"                   # beside HEADS: {head: the open change's head it is an ancestor of} (`keep_heads`)
STRAYS = "strays"                   # on work handed in: the files its worker's heads carry outside it (`keep_strays`)
STRAYED = "strays.noted"            # the rule of the note that names them to the worker, once per head
REVIEW_ASKED = "review_asked"       # on a work's row: the head a review was last asked at, by repository (core.watch)
FULL_SHA = re.compile(r"\b[0-9a-f]{40}\b")     # a commit an entry wake named (`named`, `entry_woke`)
TREE = "held_tree"                  # on a held request's row: what its hold's stop moved and cancelled (`_stop`)
AGAIN = "hold.rerun"                # a run a hold's stop cancelled, started again after its release or settled (`again`)
DIFFER = "agents.differ"            # the mark: `agents.differ`'s reading, kept from pass to pass (`_differs`)
TRIPPED = "reactions.tripped"       # the breaker's trip, on the item's row (`_breaker`)
TRIP = "loop@"                      # its event: loop@<the trip's time>#<row>#<agent>#<the agent's board name>, the
#                                     four in its data (`at`, `row`, `agent`, `name`)
REACTION = "reaction"               # an act's data key: the row's name, where its event names it (`counted`, `#wake.`)
FACT = "fact"                       # a record's data key: the fact's own id, under another (`<fact>#<n>`, `#held`)
TRAIN_FACT = "train_fact"           # an act's on a train's fact: the id of that fact's record (core.trains `fact`)
# The rules under the names of the deciders it replaced, for the readers that name them so
sendback, runends, hostasks = (SimpleNamespace(RULE=RULES[f]) for f in ("review.changes", "run.ended", "host.blocks"))
afterlift = SimpleNamespace(RULE=RULES["after.closed"], FIRST=FIRST)


@dataclass
class Fact:
    """A fact a row's reader found: the row its act is recorded on, and the work it is about."""
    row: Row
    work: Row                   # the action is on its issue
    event: str                  # the record's event id: one act per fact
    at: datetime | None         # when it happened; None for a condition that holds now
    by: str = ""                # who made it happen: never woken about it
    run: Row | None = None      # `run.ended`: the run
    data: dict = field(default_factory=dict)    # what its words read
    carries: dict = field(default_factory=dict)     # what its acts' records carry in their data (`_carried`)

    @property
    def issue(self) -> str:
        return self.work.id.removeprefix("board:")


@dataclass(frozen=True)
class Target:
    """Who an action reaches, on the issue `on`: an agent (`actor`), a person (`who`), dispatch (it gives the item in
    the same pass), a note that mentions nobody (`note`: host-session work, its session's) or nobody (`why`)."""
    kind: str
    on: str = ""
    actor: Actor | None = None
    who: str = ""               # how the record names who it reached
    role: Role | None = None    # the register's role it reached them as
    why: str = ""
    ids: tuple[str, ...] = ()   # the board's ids a person's comment mentions, when not `who`


@dataclass
class Result:
    done: dict[str, int] = field(default_factory=dict)          # by fact: the facts acted on
    failed: dict[str, list[str]] = field(default_factory=dict)  # by fact: "<issue>: <why>", tried again next pass
    stopped: bool = False       # writes were off, or the board could not make one: nothing more was done

    def of(self, *facts: str) -> tuple[int, list[str]]:
        return sum(self.done.get(f, 0) for f in facts), [x for f in facts for x in self.failed.get(f, [])]


class _Stop(Exception):
    """Writes are off, the board cannot make this write, or its agents could not be read (the reason, said in the
    pass): the entry stops and records nothing more; the next pass tries again."""


FAILED = object()               # a write the board refused


class _Pass:
    """One entry of the executor: what it reads once (the board's agents, its queued runs, the cancelled runs)."""

    def __init__(self, board, policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
                 levers: control.Levers, control_issue: str | None, post, give, people, used) -> None:
        self.board, self.policy, self.ledger, self.register, self.now = board, policy, ledger, register, now
        self.levers, self.control_issue, self.post, self.give = levers, control_issue, post, give
        self._people, self.used = people, used if used is not None else {}
        self._agents: dict[str, Actor] | None = None
        self._queued: dict[str, set[str]] | None = None
        self._cancelled: set[str] | None = None
        self._open: dict[str, list[str]] | None = None
        self._runs: dict[str, list[Row]] | None = None
        self._closing: closing._Index | None = None
        self.differs: dict | None = None        # `agents.differ`'s reading this pass (`_differs`)

    def agents(self) -> dict[str, Actor]:
        """The board's agents by their name in lower case, read once (core.dispatch `agents_of`)."""
        if self._agents is None:
            try:
                self._agents = self._people() if self._people else dispatch.agents_of(self.board)
            except Exception as err:  # noqa: BLE001 - a failed read stops the entry: the next pass reads again
                raise _Stop(f"agents: {err}") from err
        return self._agents

    def name(self, agent: str) -> str:
        """An agent's name on the board, by its id; the person its id is without one."""
        p = self.policy.person(agent)
        return next((a.name for a in self.agents().values() if self.policy.person(a.id) == p), p)

    def open_under(self, row: Row) -> list[str]:
        """The keys of the open sub-issues that carry the work on `row` (core.timeouts `under`: never an ask's own
        issue), read once for every row."""
        if self._open is None:
            self._open = {}
            for kind in timeouts.CLOSES:
                for r in self.ledger.rows(kind=kind):
                    up = str(r.data.get("parent") or "").upper()
                    if up and r.closed is None and not asks.is_issue(r):
                        self._open.setdefault(up, []).append(r.id.removeprefix("board:"))
        issue = timeouts.issue_of(row)
        return self._open.get(issue.upper(), []) if issue else []

    def closing(self) -> closing._Index:
        """What the closes read (core.closing `_Index`), read once for every row: the `quiet_time` hold's."""
        if self._closing is None:
            self._closing = closing._Index(self.policy, self.ledger, self.now)
        return self._closing

    def runs_of(self, work: Row) -> list[Row]:
        """The runs on the work's issue (core.metrics `run_issue`), read once for every row."""
        return self.runs_for(work.id.removeprefix("board:"))

    def runs_for(self, issue: str) -> list[Row]:
        """The runs on issue `issue`, by `run_issue`, from the pass's one read of them, never copied (core.reads
        `peek`: the pass shares them, so never change one). Copying every run on each call was a large part of a
        pass (STK-4742)."""
        if self._runs is None:
            self._runs = {}
            for r in reads.peek(self.ledger, "run"):
                self._runs.setdefault(metrics.run_issue(r), []).append(r)
        return self._runs.get(issue.upper(), [])

    def queued(self) -> dict[str, set[str]]:
        """The issues a run is queued on, each with the agents whose runs they are (by `policy.person`): the board's
        `queued_runs` (its `runs` capability), which the ledger does not hold yet."""
        if self._queued is None:
            self._queued = {}
            for q in self.board.queued_runs() if offers(self.board, "runs") else ():
                self._queued.setdefault(str(q.get("ref") or "").upper(), set()).add(
                    self.policy.person(str(q.get("agent") or "")))
        return self._queued

    def cancelled(self) -> set[str]:
        """`<ISSUE>/<RUN ID>` of each run Mandately cancelled itself and starts again by itself: one the control issue's
        `pause` or `stop` cancelled (core.control `cancel_runs`), or a hold's stop (TREE, `again`, STK-4262)."""
        if self._cancelled is None:
            key = self.control_issue or control.at_issue(self.ledger)
            row = self.ledger.get(f"board:{key}") if key else None
            self._cancelled = {f"{t.data['ref']}/{t.data['run']}".upper()
                               for t in (self.ledger.transitions(row.id) if row is not None else ())
                               if t.rule == control.CANCEL and t.data.get("ref")} | {
                f"{c['ref']}/{c['id']}".upper() for r in self.ledger.rows(kind="request")
                for c in (r.data.get(TREE) or {}).get("cancelled") or ()}
        return self._cancelled


def first_ran(ledger: Ledger, now: datetime) -> datetime:
    """When the executor first ran on this ledger, kept on its first pass: on a ledger the deciders it replaced ran on,
    the earliest of their marks, so a fact one of them could have seen is still acted on, and no older one is."""
    kept = ledger.marks(FIRST).get(FIRST)
    if kept:
        return datetime.fromisoformat(kept)
    at = min((datetime.fromisoformat(v) for m in OLD_FIRST for v in [ledger.marks(m).get(m)] if v), default=now)
    ledger.set_mark(FIRST, at.isoformat())
    return at


def run(board, policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime, phase: str,
        writes=("asks", "dispatch"), levers: control.Levers | None = None, control_issue: str | None = None,
        post=None, give=None, people=None, used: dict[str, int] | None = None) -> Result:
    """One entry (module docstring): the rows of `phase` (`ask` for rows that only ask, `assign`, else `wake`) whose
    actions' board writes are all in `writes`, the steps the pass's write gate lets through (core.writing `Gate.allowed`,
    STK-3622). `post` is the watch's ask poster; `give`, `people` and `used` are dispatch's assign, its read of the
    board's agents and the agents' slots in use, for the `assign` row."""
    res = Result()
    rows = sorted((r for r in (*policy.reactions, *policy.heals, *policy.escalations)  # heals.yml's too (core.heals)
                   if _phase(r) == phase and {WRITES[a] for a in ACTS if getattr(r, a)} | (
                       {"dispatch"} if r.heal else set()) <= {*writes}),
                  key=lambda r: not r.adopt)    # adoption first: a request it adopts is planned, never handed to plan
    if not rows or board is None:
        return res
    x = _Pass(board, policy, ledger, register, now, levers or control.Levers(), control_issue, post, give, people, used)
    since = first_ran(ledger, now) if any(r.on in TIMED for r in rows) else now
    for r in rows:
        try:
            if r.ask:
                _ended(r, x)
            first = row_first(r, x.ledger, x.now, since) if r.on in ROWED else since
            for f in FACTS[r.on].read(r, x):
                _one(r, f, x, first, res)
        except _Stop as stop:
            res.failed.setdefault(r.on, []).extend(stop.args)
            res.stopped = True
            break
    return res


def row_first(r: Reaction, ledger: Ledger, now: datetime, first: datetime) -> datetime:
    """When the `state.entered` or `change.waits` row `r` first ran on this ledger (ROWS), never before the executor
    did (`first`): the first pass that read it, or the executor's first run when the ledger holds an act of it from
    before ROWS (its name in the act's data, REACTION)."""
    kept = json.loads(ledger.marks(ROWS).get(ROWS) or "{}")
    if r.key not in kept:
        ran = any(t.rule == RULES[r.on] and t.data.get(REACTION) == r.name for t in ledger.transitions())
        kept[r.key] = (first if ran else now).isoformat()
        ledger.set_mark(ROWS, json.dumps(kept, sort_keys=True))
    return max(first, datetime.fromisoformat(kept[r.key]))


def table_first(name: str, ledger: Ledger, now: datetime | None = None, of: str = "selection") -> datetime | None:
    """When the rules file `of`'s table `name` first ran on this ledger (selection.yml's `filing`, core.intake; a
    phase's rows in playbooks.yml, core.phases `first_ran`, STK-3605), kept in ROWS under `<of>.<name>`, the one place a
    rule's first run is kept: with `now`, kept then on its first call (the watch's first pass that loads the table);
    None while it never ran."""
    kept = json.loads(ledger.marks(ROWS).get(ROWS) or "{}")
    key = f"{of}.{name}"
    if key not in kept and now is not None:
        kept[key] = now.isoformat()
        ledger.set_mark(ROWS, json.dumps(kept, sort_keys=True))
    return datetime.fromisoformat(kept[key]) if key in kept else None


def limits_first(policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Keep when the limit rows of each state that asks (`timeout_h`) first ran (`row_first`), before a pass's time
    limit asks read it (core.watch): a state's asks count from there (core.timeouts `wait`, `began`), so at install its
    old work is woken before its owner is asked, and a pass whose writes run no limit still asks in time."""
    rows = [r for r in policy.reactions if r.limit
            and (timeouts.states(policy, r.kinds[0]).get(r.states[0]) or {}).get("timeout_h") is not None]
    first = first_ran(ledger, now) if rows else now
    for r in rows:
        row_first(r, ledger, now, first)


def began(row: Row, policy: PolicySet, ledger: Ledger) -> datetime | bool | None:
    """When the limit rows of the row's state first ran here, the earliest (ROWS); False when the state has limits
    and none ran yet; None when it has none (core.timeouts `wait`)."""
    keys = [r.key for r in policy.reactions if r.limit and r.kinds == (row.kind,) and r.states == (row.state,)]
    if not keys:
        return None
    kept = json.loads(ledger.marks(ROWS).get(ROWS) or "{}")
    ran = [datetime.fromisoformat(kept[k]) for k in keys if k in kept]
    return min(ran) if ran else False


def read(r: Reaction, policy: PolicySet, ledger: Ledger, now: datetime) -> list[Fact]:
    """The facts row `r` reads now, before its holds and whether it acted on them: a read of the ledger only."""
    x = _Pass(None, policy, ledger, [], now, control.Levers(), None, None, None, None, None)
    return list(FACTS[r.on].read(r, x))


def _phase(r: Reaction) -> str:
    return "assign" if r.assign or r.adopt else "wake" if r.wake or r.move or r.stop or r.restore or r.heal else "ask"


def _v(kind: str, why: str = "", f: Fact | None = None, t: Target | str | None = None, fresh: bool = False,
       event: str = "", trip: Transition | None = None) -> tuple:
    """What `verdict` decides (kind, why, f, t, fresh, event, trip): `kind` `skip` (the row does not read the fact, or
    it is too old), `before` (it came before the row first ran: recorded once, no act), `wait` (its time has not come,
    or it acted its `max` times), `held` (`why` names the hold that stands), `failed` (`why` says why it cannot act),
    `quiet` (its own run or act, its seat out, no slot, or the loop breaker, whose record is `trip`) or `act` (as
    `event` on `f`, reaching `t`, `fresh` when a run of `t` started on it since)."""
    return kind, why, f, t, fresh, event, trip


def _wait_min(r: Reaction, f: Fact, x: _Pass, hist: list[Transition]) -> float:
    """The minutes row `r` waits after fact `f`: its `after_min`, or for a heals.yml row that waits the normal time
    (`normal`) its finding's kind's and cause's (core.repeats `waits`), the cause its spell's `seen` transition names."""
    if not r.normal:
        return r.after_min
    from mandately.core import health, repeats     # both read this module
    cause = next((str(t.data.get(health.CAUSE) or "") for t in sorted(hist, key=lambda t: t.at, reverse=True)
                  if t.rule == health.SEEN), "")
    return repeats.waits(r, x.policy, x.ledger, str(f.data.get("finding") or ""), cause)


def verdict(r: Reaction, f: Fact, x: _Pass, since: datetime) -> tuple:
    """The decision on one fact of row `r` (module docstring), as `_one` acts on it: reads only, records nothing."""
    rule, to = RULES[r.on], []
    if f.work.closed is not None or not row_reads(r, f, x, to):
        return _v("skip")                          # its rows do not read the fact: its fields are not theirs
    if r.on == "state.entered" and r.wake and not r.limit and f.work.kind in timeouts.OTHERS:
        strays = f.work.data.get(STRAYS) or {}          # `keep_strays`: work handed in whatever the row's `unless`
        if strays.get("files"):
            return _v("skip", "strays")            # held: its worker puts them back first
        if strays.get("clean") and f.at is not None and f.at < (clean := datetime.fromisoformat(strays["clean"])):
            f = replace(f, at=clean)                    # its head came clean then: `within_h` counts from there
    if f.at is not None and r.within_h is not None and f.at < x.now - timedelta(hours=r.within_h):
        return _v("skip", "too old")               # too old: never read
    hist = list(x.ledger.transitions(f.row.id))
    fired = spell = [t for t in hist if t.rule == rule and act_of(t, f.event)]
    if f.at is not None and f.at < since and r.limit and timeouts.asked_after(f.row, x.policy):
        # a limit of a state that asks after it counts from its first run, as the asks do (core.timeouts `wait`): old
        # work is woken before its owner is asked. A record of the spell from before that is no act (part 1 recorded
        # it so): an act comes `after_min` past the first run at the earliest. It still holds its event (`spell`)
        fired = [t for t in fired if t.at >= since + timedelta(minutes=r.after_min)]
        f = replace(f, at=since, data={**f.data, "entered": f.at})
    if f.at is not None and f.at < since:
        return _v("skip" if fired else "before", f=f)
    last = max([t.at for t in fired] + ([f.at] if f.at is not None else []), default=None)
    if len(fired) >= r.max or (last is not None and last + timedelta(minutes=_wait_min(r, f, x, hist)) > x.now):
        return _v("wait")
    try:
        got = selection.Facts(_facts(r, f, x, to))
        _, row, _ = selection.decide([*r.rows, CATCH], got)
        held = next((n for n, want in map(selection.term, r.rows[-1]["when"]) if not want and got[n]), "a hold") \
            if row is CATCH else None
    except _Stop:
        raise
    except Exception as err:  # noqa: BLE001 - the board's queued runs could not be read: tried again next pass
        return _v("failed", f"{f.issue}: {err}")
    t, fresh = (to or [None])[0], row is not CATCH and old_rules.NOBODY in ([row["then"]] if isinstance(
        row["then"], str) else row["then"])         # the `run_since` row: a run of whom it reaches started since
    if held in ("seat_out", "no_slot"):
        return _v("quiet", held)                   # its seat sits out a usage limit, or no slot: a later pass
    if held is not None:
        return _v("held", held, f, t)              # held: a later pass reads it again
    event = f.event if not spell else f"{f.event}#{len(spell) + 1}"
    if any(h.event == event and h.to_state == f.row.state for h in hist):
        # the ledger records an event once (core.ledger `record`): an act it could not record would be made again on
        # every pass, so none is made
        return _v("failed", f"{f.issue}: {event} is recorded already, so {r.key} does not act")
    if t is None and (r.wake or r.assign):
        t = _target(r, "assign" if r.assign else "wake", f, x)
    if isinstance(t, str):
        return _v("failed", t)
    if t is not None and t.actor is not None:
        agent = x.policy.person(t.actor.id)
        if f.by and agent == x.policy.person(f.by):
            return _v("quiet", "its own run or act")   # never woken about its own run or act
        if t.role is not None and r.assign and agent not in x.used:
            x.used[agent] = dispatch._used(agent, x.policy, x.ledger)       # dispatch's give counts its slots
    if r.wake and not r.heal and r.within_h is None and not fresh and _seat_out(t, x):
        return _v("quiet", "seat_out")             # `_seat_out`: woken after its seat's reset, by a later pass
    if r.wake and t is not None and t.kind == "agent" and not fresh:
        may, trip = _breaker(r, f, t, x)
        if not may:
            return _v("quiet", "loop", trip=trip)  # it loops on that item: no board write (`_breaker`)
    return _v("act", f=f, t=t, fresh=fresh, event=event)


CATCH = {"when": [], "then": None, "why": "no row holds"}     # what `verdict` reads a reaction's rows over
HOLD_FACTS = HOLD_NAMES         # the holds a row may name `not`: HOLDS, and `run_since`, `seat_out`, `no_slot`


def _seat_out(t: Target | str | None, x: _Pass) -> bool:
    """Does the agent `t` reaches run on a seat that sits out a usage limit now (routing.yml `seats`, core.seats `held`:
    the lender's limit while a seat is lent to its own)? The hold `seat_out` a row names, and, for a wake, `verdict`'s
    own: a run woken there stops at once on the limit, so a wake waits for a pass after the reset, as dispatch's items
    (core.dispatch `busy`) and a stopped run's retry (core.starts `_seat_held`) do. A row with `within_h` still wakes,
    so its window never closes on a wake not made: the run it starts runs again once after the reset (core.seats
    `RERUN`); so does a heal's wake, which moves its finding on (core.heals). On 2026-12-06 `reactions.look` woke the
    Lander on mandately#685, #686 and #690 between 15:03 and 15:27, while the build seat sat out its weekly limit and
    no lend held: each run stopped at once, and the second wake of each found `idle_wakes`."""
    if not isinstance(t, Target) or t.kind != "agent" or t.actor is None or x.policy.routing is None:
        return False
    seat = x.policy.routing.seat_of(t.actor.name, x.policy.person(t.actor.id))
    return bool(seat and seats.held(seat, x.ledger, x.now))


def row_reads(r: Reaction, f: Fact, x: _Pass, to: list | None = None) -> bool:
    """Do `r`'s rows read the fact `f`: does one match it, its holds aside (HOLD_FACTS), which hold it and never leave
    it unread?"""
    return selection.decide([*r.rows, CATCH], selection.Facts(
        _facts(r, f, x, [] if to is None else to), dict.fromkeys(HOLD_FACTS, selection.NOT_COMPARED)))[1] is not CATCH


def _unread(r: Reaction, f: Fact, x: _Pass) -> bool:
    """`unread` (policy HEAL_UNREAD): no heal row on `r`'s fact but one that reads `finding is other` reads the finding
    `f` (`row_reads`), so that row takes it (core.policy `_others`); two such rows each take it, as neither reads the
    other."""
    kind = f.data.get("finding")
    return not any(row_reads(h, f, x) for h in x.policy.heals if h.on == r.on and kind in h.kinds and not catches(h))


def _facts(r: Reaction, f: Fact, x: _Pass, to: list) -> dict:
    """The facts a reaction's rows read on `f`, each when a row reads it: its own fact, its fields (old_rules
    FIELDS_5: what its reader reads by), the holds (HOLDS), and those of whom it would reach (`_target`, kept in `to`):
    `run_since`, a run of theirs started on it since; `seat_out`, their seat sits out a usage limit; `no_slot`, their
    role has no free slot."""
    def target():
        if not to:
            to.append(_target(r, "assign" if r.assign else "wake", f, x) if r.wake or r.assign else None)
        return to[0]

    def agent():
        return x.policy.person(t.actor.id) if isinstance(t := target(), Target) and t.actor is not None else None

    def no_slot() -> bool:
        if not agent() or to[0].role is None:
            return False
        if agent() not in x.used:
            x.used[agent()] = dispatch._used(agent(), x.policy, x.ledger)
        return x.used[agent()] >= x.levers.slots(to[0].role)
    return {r.on.replace(".", "_"): lambda: True, "kind": lambda: f.row.kind, "state": lambda: f.row.state,
            "work": lambda: f.work.state,
            "route": lambda: timeouts.route_of(f.work if f.row.kind == "finding" else f.row),  # a finding's: its issue's
            "held": lambda: tuple((f.work if f.row.kind == "finding" else f.row).data.get("held") or
                                  (f.data.get("facts") or {}).get("held") or ()),   # a finding's own (core.health)
            "waits": lambda: f.data.get("why"),
            "finding": lambda: f.data.get("finding") or "", HEAL_UNREAD: lambda: _unread(r, f, x),
            **{h: (lambda h=h: HOLDS[h](f, x)) for h in HOLDS}, "run_since": lambda: _since(f, x, target()),
            "seat_out": lambda: _seat_out(target(), x), "no_slot": no_slot}


def _one(r: Reaction, f: Fact, x: _Pass, since: datetime, res: Result) -> None:
    """Act on one fact as its row says, once (module docstring), as `verdict` decides."""
    w, rule = FACTS[r.on], RULES[r.on]
    kind, why, v, t, fresh, event, trip = verdict(r, f, x, since)
    if trip is not None:
        x.ledger.record(trip)
    if kind == "before":
        _record(v, v.event, rule, w.before(r, v, since, x), x)
    elif kind == "failed":
        res.failed.setdefault(r.on, []).append(why)
    elif kind == "held" and w.held is not None:
        _say_held(r, v, why, t, x, res)
    if kind != "act":
        return
    f, issue, moved, said = v, v.issue, LEFT, ""
    if r.assign:
        _assign(r, f, t, event, x, res)
        return
    if r.adopt:
        plans.adopt(f.work, [c for c in (x.ledger.get(k) for k in f.data["children"]) if c is not None],
                    set(f.data["under"]), x.policy, x.ledger, x.register, x.now, event, _carried(f, event))
        res.done[r.on] = res.done.get(r.on, 0) + 1
        return
    if r.stop:
        _stop(r, f, event, x, res)
        return
    if r.restore and _restore(r, f, x, res) is FAILED:
        return
    if r.heal and not r.wake:                   # an action of core.heals' registry
        try:
            did = heals.ACTIONS[r.heal](f, x)
        except NotImplementedError:
            raise _Stop from None
        except heals.Failed as err:
            res.failed.setdefault(r.on, []).append(str(err))
            return
        res.done[r.on] = res.done.get(r.on, 0) + 1
        if r.heal != "escalate":                # `escalate` moved it on itself (`heals.passed`)
            heals.healed(r, f, event, did, _carried(f, event), x.now, x.ledger)
        return
    if r.move:
        status = timeouts.status_of(x.policy, f.work.kind, r.move)
        if f.work.state != r.move and status is not None and offers(x.board, "issues"):
            if _write(lambda: x.board.move_issue(issue, status), f"{issue}: the move {w.back}`{status}`", r.on, res) is FAILED:
                return
            moved = f"Moved to `{status}`"
    if t is not None:
        if fresh:
            t = Target("nobody", why=f"a run started on it {w.since}")
        elif t.kind == "agent" and not offers(x.board, "runs"):
            t = Target("nobody", why="this board cannot start an agent's run")
        said = w.said(r, f, t, x) if t.kind in ("agent", "person", "note") else ""
        if t.kind == "nobody" and not fresh and w.nobody is not None and \
                _write(lambda: x.board.comment(issue, w.nobody(r, f, t, x)), issue, r.on, res) is FAILED:
            return                                      # said once on the issue: why nobody is woken
        if t.kind == "agent" and _write(lambda: x.board.wake(t.on, t.actor.id, said), issue, r.on, res) is FAILED:
            return
        if t.kind == "note" and _write(lambda: x.board.comment(t.on, said), issue, r.on, res) is FAILED:
            return
        if t.kind == "person" and _write(lambda: x.board.comment(t.on, said, mention=list(t.ids) or [t.who]), issue,
                                         r.on, res) is FAILED:
            return
    unposted = _ask(r, f, event, x) if r.ask else None
    res.done[r.on] = res.done.get(r.on, 0) + 1
    if r.heal and r.on == "finding.escalated":  # a role a finding goes to, woken (core.heals)
        heals.passed_on(r, f, event, w.did(r, f, t, moved, said, x), _carried(f, event), x.now, x.ledger)
    elif r.heal:                                # a heal's wake: the finding moves on (core.heals)
        heals.healed(r, f, event, w.did(r, f, t, moved, said, x), _carried(f, event), x.now, x.ledger)
    else:
        _record(f, event, rule, w.did(r, f, t, moved, said, x), x)
    if r.restore:                       # its tree is restored: a later stop starts from what stands then
        f.work.data[TREE] = {**f.data["tree"], "restored": x.now.isoformat()}
        x.ledger.put(f.work)
    if unposted:
        res.failed.setdefault(r.on, []).append(f"{issue}: the ask: {unposted}")


def _say_held(r: Reaction, f: Fact, hold: str, t: Target | str | None, x: _Pass, res: Result) -> None:
    """Say on the issue, once per fact, that a hold keeps the row's wake and that it comes once the hold lifts (the
    fact's `held` words; recorded under `<rule>.held`, which is no act of the row, so the wake still comes). The
    control plane only logged it, "the worker waits" (cp/steps/dispatch.py:817-819)."""
    event, rule = f"{f.event}#held", f"{RULES[r.on]}.held"
    if any(h.event == event and h.rule == rule for h in x.ledger.transitions(f.row.id)):
        return
    line = FACTS[r.on].held(r, f, SAID[hold](f, x) if hold in SAID else f"`{hold}` holds it", t, x)
    if _write(lambda: x.board.comment(f.issue, line), f.issue, r.on, res) is FAILED:
        return
    _record(f, event, rule, line, x)


def _target(r: Reaction, act: str, f: Fact, x: _Pass) -> Target | str:
    """Who the row's `act` reaches (core.policy WHO, `filer` the agent that filed the work, or a register role's
    name), or "<issue>: <why>" nobody does. A change's fact with no issue to act on (`nowhere`) reaches nobody."""
    who, role = getattr(r, act), None
    if f.data.get("nowhere"):
        return Target("nobody", why=f.data["nowhere"])
    if who == ASKED:
        return _asked(f, x)
    if who == NOTE:                     # a change's notice: on its issue, mentioning nobody
        return Target("note", f.issue)
    if who == "assignee":
        a, kind = str(f.work.data.get("assignee") or ""), f.work.data.get("assignee_type")
        if a and kind in ("person", "member"):          # a person's work is left alone, as dispatch's `givable` does
            who = _plain(x.policy.person(a), x, "")         # its people.yml id, never an email (STK-3867)
            return Target("nobody", why=f"it is assigned to {who}, a person" if who else "it is assigned to a person")
        a = a if kind == "agent" else ""
        if a and not any(x.policy.person(g.id) == x.policy.person(a) for g in x.agents().values()):
            return Target("nobody", why=f"it is assigned to {a}, which is no agent on your board")
        if a:
            return Target("agent", f.issue, Actor(a, x.name(a), "agent"), x.name(a))
        b = _builder(f, x)
        return Target("agent", f.issue, b, b.name) if b is not None else \
            Target("nobody", why="it is assigned to no agent, and no agent that builds has run on it")
    if who == FILER:                    # the agent that filed the issue: a step's `filed_by`, else the issue's creator
        a = str(f.work.data.get("filed_by") or f.work.data.get("creator") or "")
        g = next((g for g in x.agents().values() if x.policy.person(g.id) == x.policy.person(a)), None) if a else None
        if g is None:                   # a person's own filing: nobody is woken, and its escalation goes on
            return Target("nobody", why=f"it was filed by {_plain(x.policy.person(a), x, 'a person')}, who is no "
                                        "agent on your board" if a else "the board names nobody who filed it")
        return Target("agent", f.issue, Actor(g.id, x.name(g.id), "agent"), x.name(g.id))
    if who == "holder":                 # the item's holder, else the nearest above it, else the role that dispatches
        if _session_work(f.work):
            return Target("note", f.issue, why="host-session work")     # its session's (`_session_work`)
        if f.work.data.get("assignee_type") not in HOLDERS and _planned(f.work, x.ledger):
            return Target("dispatch", f.issue)          # dispatch gives it in the same pass
        for rid in f.data.get("lineage") or engine.lineage(f.work.id, f.work.data.get("parent"), x.ledger):
            h = x.ledger.get(rid)
            if h is not None and h.data.get("assignee") and h.data.get("assignee_type") in HOLDERS and _session_work(h):
                return Target("note", f.issue, why=f"host-session work under {rid.removeprefix('board:')}")
            if h is not None and h.data.get("assignee") and h.data.get("assignee_type") in HOLDERS:
                a, on = str(h.data["assignee"]), rid.removeprefix("board:")
                return Target("agent", on, Actor(a, a, "agent"), a) if h.data["assignee_type"] == "agent" else \
                    Target("person", on, who=a)
        role = next((g for g in x.register if "dispatch" in g.may and g.agent), None)
        if role is None:
            return Target("nobody", f.issue, why="nobody holds it or an issue above it, and no role dispatches")
    else:
        role = dispatch.planning_role(x.register) if who == "planner" else \
            next((g for g in x.register if g.name.lower() == who.lower() and g.agent), None)
        if role is None:
            return f"{f.issue}: {dispatch.NOBODY_PLANS}" if who == "planner" else \
                f"{f.issue}: {r.key} names {who}, which is no role of your register that an agent acts as"
    a = dispatch.board_agent(role, x.agents(), x.policy)
    return f"{f.issue}: {dispatch.no_agent(role, 'to plan it' if act == 'assign' else 'to wake')}" if a is None else \
        Target("agent", f.issue, a, role.agent, role)


def _builder(f: Fact, x: _Pass) -> Actor | None:
    """`assignee` on work assigned to nobody or to a squad (a person's work wakes nobody, `_target`): the agent of the
    latest run on it whose role in the register writes a change (core.roles WRITES), on the board; None. Work a
    builder took on a mention, never by its assignment, is still its builder's: the control plane mentioned the agent of the row's newest run, else its builder
    (cp/steps/dispatch.py:806-808, `run_agent` :199, `built_by` :872). On STK-2024 the Runner built on mentions and
    the issue was assigned to nobody, so two `changes` reviews, on 2026-11-12 and 2026-11-15, woke nobody (STK-3702)."""
    builders = {x.policy.person(a.id): a for g in x.register if g.agent and set(g.may) & set(WRITES_CHANGE)
                for a in [dispatch.board_agent(g, x.agents(), x.policy)] if a is not None}
    runs = sorted(x.runs_of(f.work), key=lambda r: (r.opened, r.id), reverse=True)
    return next((builders[p] for r in runs if (p := x.policy.person(str(r.data.get("agent") or ""))) in builders),
                None)


def _session_work(row: Row) -> bool:
    """Is the work host-session work, as intake routed it? Its session reads a note there, and no agent is woken: the
    control plane's after-lift left host work, or work whose holder above it is host work, a /note (cp/afterlift.py:237
    `decide`, STK-958; its `conductors_step` woke the Conductor where an `after_note` named an issue above that is not
    host work, a mark Mandately does not have)."""
    return (row.data.get("route") or {}).get("kind") == "host"


def _asked(f: Fact, x: _Pass) -> Target:
    """`asked`: the people the ask `f.work` is for (core.asks `whom`: its `to`, else its `who`), mentioned on its own
    issue (its sub-issue, else the issue it is about); nobody when it waits on the stack's Inbox alone, or its issue is
    closed on the board (the control plane reminded no ask whose child was closed there, cp/steps/timeouts.py:1181
    `child_open`)."""
    a = f.work
    on = str(a.data.get("child") or "") or (a.refs[0].removeprefix("board:") if a.refs else "")
    if a.data.get("quiet") or not on:
        return Target("nobody", why="it is asked on the stack's Inbox alone")
    own = x.ledger.get(f"board:{on}")
    if own is not None and own.closed is not None:
        return Target("nobody", why=f"{on}, where it is asked, is closed on the board")
    people = [p for p in asks.whom(a.data) if not x.policy.is_agent(p)]
    try:
        ids = tuple(asks.board_ids(x.board, x.policy, people))
    except Exception as err:  # noqa: BLE001 - a failed read stops the entry, as `_Pass.agents` does
        raise _Stop(f"people: {err}") from err
    return Target("person", on, who=", ".join(people), ids=ids) if ids else \
        Target("nobody", why="nobody it is for is on the board")


def _planned(row: Row, ledger: Ledger) -> bool:
    """Is the item one of its request's planned items, which dispatch gives?"""
    req = ledger.get(f"board:{row.data.get('parent')}") if row.data.get("parent") else None
    key = row.id.removeprefix("board:").upper()
    return req is not None and any(i.key.upper() == key for i in plans.items(req))


def _write(call: Callable, what: str, on: str, res: Result):
    """One write to the board: its answer, or FAILED when the board refused it (said in `res`, tried again on the next
    pass): one failed write never stops the pass (the control plane's tools/release_guard.py:922-925). A board that
    cannot make it stops the entry: nothing is recorded. Writes off never come here: the gate (core.writing) let the
    entry's steps through, `run`'s `writes`."""
    try:
        return call()
    except NotImplementedError:
        raise _Stop from None
    except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
        res.failed.setdefault(on, []).append(f"{what}: {err}")
        return FAILED


def act_of(t: Transition, fact: str) -> bool:
    """Is `t` an act on the fact whose id is `fact`: the first, under the fact's id, or a later one (FACT)?"""
    return t.event == fact or t.data.get(FACT) == fact


def _carried(f: Fact, event: str) -> dict:
    """The data of a record about `f` under `event`: what the fact carries, and under another id than the fact's (a
    later act, `<fact>#<n>`, or the note that a hold keeps it, `<fact>#held`) the fact's id."""
    return {**f.carries, **({FACT: f.event} if event != f.event else {})}


def _record(f: Fact, event: str, rule: str, reason: str, x: _Pass) -> None:
    x.ledger.record(Transition(f.row.id, x.now, f.row.state, BOT.id, BOT.type, from_state=f.row.state, event=event,
                               verdict="record", rule=rule, reason=reason, data=_carried(f, event)))


def _ask(r: Reaction, f: Fact, event: str, x: _Pass) -> str | None:
    """Ask the row's `ask` (the owner, or a step's person, else the owner; on a train's fact, `holders of` a right: each
    person who holds it, for the reply the fact recommends, as core.shipper `_raise` asks them) in core.asks' shape: the
    word and replies the fact names in its data (`word`, `options`; the owner's `go` or `hold` without), its `why` and
    `if_no`. A host session's ask goes to the work's person in the owner's place, for a `go` (core.asks `host_person`).
    Why the board did not take it, kept unposted for the next pass, or None."""
    d, person = f.data, steps.owner(x.policy, f.row) if r.ask == "person" else None
    right = r.ask.removeprefix(HOLDERS_OF) if r.ask.startswith(HOLDERS_OF) else None
    host = asks.host_person(x.policy, f.issue, x.ledger) if r.on == "host.blocks" else None
    word = None if right else d.get("word") or "go"
    who = [p for p in asks.holders(x.policy, right) if not x.policy.is_agent(p)] if right else \
        [person or host] if person or host else [p for p in x.policy.owner if not x.policy.is_agent(p)]
    ask = asks.Ask(ref=f.issue, needs=right or d.get("needs") or ("go" if host else "owner"), word=word, who=who,
                   what=FACTS[r.on].said(r, f, None, x), why=d.get("why") or f"(lifecycle.yml {r.key})",
                   options=d.get("options") or [("go", "it goes on"),
                                                ("hold", "it waits until someone says otherwise")],
                   recommended=d.get("recommended") or word, if_no_answer=d.get("if_no") or "It waits.",
                   details=d.get("details"), on_issue=bool(d.get("on_issue")))
    made, unposted = asks.post(ask, Event("board", r.on, x.now, f.issue, asks.ASKER, id=event), RULES[r.on], x.now,
                               x.post, x.ledger)
    if made is None:
        raise _Stop                                     # the board does not write: the next pass asks
    return unposted


def _ended(r: Reaction, x: _Pass) -> None:
    """An open ask of the row whose fact ended for good closes as moved (`over`)."""
    over = FACTS[r.on].over
    for a in [a for a in x.ledger.rows(kind="ask", open_only=True) if over and a.closed is None and a.data.get("rule") == RULES[r.on]]:
        row = x.ledger.get(a.refs[0]) if a.refs else None
        why = over(r, row, x) if row is not None else None
        if why:
            asks.moot(a, why, x.now, f"{a.id}#taken", x.ledger)     # one closed with its work is closed already


def _assign(r: Reaction, f: Fact, t: Target, event: str, x: _Pass, res: Result) -> None:
    """Give a released request with no plan to the planning role's agent, once (core.dispatch's plan handoff): not
    while that agent's run on it is live (it is planning it); its slot is held until a run of its starts on it, or its
    plan comes (core.dispatch `_used`), and a run of it is expected there (core.starts)."""
    agent, key = x.policy.person(t.actor.id), f.issue
    if any(metrics.run_issue(run) == key.upper() and run.closed is None
           for run in dispatch._runs(agent, x.policy, x.ledger)):
        return
    given = _write(lambda: x.give(key, t.actor.id), f"{key}", r.on, res)
    if given is FAILED or given is False:
        return                              # refused, or done or cancelled on the board since the read
    x.used[agent] += 1
    res.done[r.on] = res.done.get(r.on, 0) + 1
    f.work.data["planning"] = {"agent": t.actor.id, "name": t.actor.name, "role": t.role.name, "at": x.now.isoformat()}
    x.ledger.put(f.work)
    _record(f, event, RULES[r.on], f"Gave {key} to {t.actor.name}, as {t.role.name}, to plan it: it is released and "
                                   f"has no plan. {x.used[agent]} of {x.levers.slots(t.role)} at once.", x)
    starts.expect(f.work, t.actor, "assignment", x.now, event, x.ledger)     # checked on a later pass


# --- the holds: each a pure read of the fact's work, the ledger and the control issue's levers ----------------------
def _runs_on(f: Fact, x: _Pass) -> list[Row]:
    return list(x.runs_for(f.issue))


def _going(f: Fact, x: _Pass) -> bool:
    """A run goes on the issue: one the ledger holds as started and not ended, or one the board holds queued."""
    return any(r.closed is None for r in _runs_on(f, x)) or f.issue.upper() in x.queued()


def _since(f: Fact, x: _Pass, t: Target | str | None) -> bool:
    """`run_since`: a run of the agent the row reaches (`t`, `_target`) started on the issue since the fact, or one of
    its runs the board queued there and no daemon started yet, which comes after it. Another agent's run never counts:
    the reviewer's own, which posted the review, nor a Conductor's. It drops the wake and the record says nobody is
    woken, as the control plane's send-back mentioned the worker only "unless a run had acted on it since"
    (cp/steps/dispatch.py `pending_changes` :306, `changes` :803, the worker's `built`). A row that reaches no agent
    has no run since. Until STK-3702 any agent's run counted."""
    if f.at is None or not isinstance(t, Target) or t.actor is None:
        return False
    agent = x.policy.person(t.actor.id)
    return any(r.opened >= f.at and x.policy.person(str(r.data.get("agent") or "")) == agent
               for r in _runs_on(f, x)) or agent in x.queued().get(f.issue.upper(), ())


def _ours(t: Transition, x: _Pass) -> bool:
    """Mandately's own record: its own (a bot's), or its board account's coming back, a member people.yml lists under
    `agents` (`mand init` writes it so; core.engine `_person`)."""
    return mine(t, x.policy)


def mine(t: Transition, policy: PolicySet) -> bool:
    return t.actor_type == BOT.type or (t.actor_type == "person" and policy.is_agent(t.actor))


# --- the breaker: a wake that loops (STK-3356) ----------------------------------------------------------------------
def _breaker(r: Reaction, f: Fact, t: Target, x: _Pass) -> tuple[bool, Transition | None]:
    """May row `r` wake the agent `t.actor` on the item `t.on` now? selection.yml's `loop` table decides (core.selection
    `decide`, OWN; the default pack's where the team's file has none, core.policy `_loop`), on three facts read from the
    ledger each pass, never a mark: `over_line`, the agent's runs there (the `run` rows by their `agent` and `request`,
    by `opened`, since the trip's reset when one was reset) number more than `params.loop.runs` within `window_min`
    minutes before now; `tripped`, a trip of this row for this agent is on the item's record (TRIPPED); `reset`, a record
    on the item after that trip that is not that agent's own nor Mandately's (`resets`). `trip` records the trip once
    on the item's row, its event naming the trip's time (the run that crossed the line), the row, the agent and its
    board name, and wakes nobody; `stopped` wakes nobody; `act` goes on. It counts runs, not the rows' own records: on
    2026-11-14 a time limit's acts went unrecorded (part 2 of STK-3356, fixed by mandately#310) and it woke the
    Conductor on every pass, 51 runs on STK-3373, 17 on STK-3321 and 8 on STK-3312 in 79 minutes, and nobody heard of it
    for an hour. The control plane had no such count: its rules could not loop by design, each timeout firing at most
    `max` times per spell counted from its own records (cp/steps/timeouts.py:1-20, `fired_at`, D30) and its dispatch
    mentioning the Conductor once per built version (cp/steps/dispatch.py:845-870), and its "dead loop" read was the
    opposite case, a step whose passes stopped (its Grafana `ledger-loops.json`, "Last ok pass per step"). So this is
    new: a backstop for when a rule's own `max` fails. It stops further wakes only, never a run going (core.health
    `loops` and core.notify `run.loop` tell a person, once per trip). Returns (whether it may, the trip to record or None):
    `verdict` decides and records nothing, `_one` records it."""
    lp = x.policy.loop
    if lp is None:
        return True, None
    agent = x.policy.person(t.actor.id)
    item = x.ledger.get(f"board:{t.on}") or f.work
    trip, reset = tripped(item, r.key, agent, x.policy, x.ledger)
    runs = _started(item, agent, reset if trip is not None else None, x.now, x.policy, x.runs_of(item))
    window = timedelta(minutes=lp.window_min)
    inside = [o for o in runs if o > x.now - window]
    got = selection.decide(list(lp.rows), selection.Facts({
        "tripped": lambda: trip is not None, "reset": lambda: reset is not None,
        "over_line": lambda: len(inside) > lp.runs}))[0]
    trip = None
    if got == "trip":
        at, n = next((o, c) for o in inside if (c := sum(1 for p in runs if o - window < p <= o)) > lp.runs)
        name = x.name(t.actor.id)
        trip = (Transition(item.id, x.now, item.state, BOT.id, BOT.type, from_state=item.state,
                                   event=f"{TRIP}{at.isoformat()}#{r.key}#{agent}#{name}", verdict="record",
                                   rule=TRIPPED, reason=f"{name} was started {n} times on {_key(item)} within "
                                   f"{lp.window_min} minutes, the last at {_when(at)}: more than {lp.runs}. "
                                   f"{r.key} wakes nobody more there until a person speaks on it or something else "
                                   "happens to it.", data={"at": at.isoformat(), "row": r.key, "agent": agent,
                                                           "name": name}))
    return got == "act", trip


def _started(item: Row, agent: str, since: datetime | None, now: datetime, policy: PolicySet,
             runs: list[Row]) -> list[datetime]:
    """When `agent`'s runs on the item started, oldest first: those after `since`, up to `now`."""
    return sorted(o.opened for o in runs if policy.person(str(o.data.get("agent") or "")) == agent
                  and (since is None or o.opened > since) and o.opened <= now)


def _trip(t: Transition) -> dict | None:
    """A trip's record read back from its data (`_breaker`): its time, row, agent and the agent's board name."""
    if t.rule != TRIPPED or "row" not in t.data:
        return None
    d = t.data
    return {"at": datetime.fromisoformat(d["at"]), "row": d["row"], "agent": d["agent"], "name": d["name"]}


def resets(t: Transition, agent: str, policy: PolicySet) -> bool:
    """Does the record `t` on a tripped item reset the trip of `agent`? A person's record (a comment, a word), never
    Mandately's own nor its board account's (`mine`); a move of the item's state; any other actor's record (a review, a
    merge, another agent's note). Never the agent's own that moves nothing: its runs' comments are the loop itself."""
    return not (t.rule == TRIPPED or mine(t, policy)) and (t.actor_type == "person" or t.from_state != t.to_state
                                                           or policy.person(t.actor) != agent)


def tripped(item: Row, key: str, agent: str, policy: PolicySet, ledger: Ledger) -> tuple[dict | None,
                                                                                           datetime | None]:
    """The latest trip of row `key` for `agent` on the item (`_trip`), and when the first record after it reset it
    (`resets`): (None, None) without a trip, (trip, None) while it stands."""
    hist = list(ledger.transitions(item.id))
    trip = None
    for t in hist:
        d = _trip(t)
        if d is not None and d["row"] == key and d["agent"] == agent:
            trip = d
    return (None, None) if trip is None else \
        (trip, next((t.at for t in hist if t.at > trip["at"] and resets(t, agent, policy)), None))


def trips(policy: PolicySet, ledger: Ledger) -> list[dict]:
    """The breaker's trips that stand on open work (`_breaker`), oldest first, one per item, row and agent: the item's
    key, the row, the agent and its board name, the trip's time and how many runs it counted then within `window_min`.
    One goes once its trip is reset, or the item closes (core.health `loops`, core.notify `run.loop`)."""
    lp, out = policy.loop, []
    window = timedelta(minutes=lp.window_min) if lp is not None else timedelta(0)
    runs = None
    for kind in timeouts.CLOSES:
        for item in ledger.rows(kind=kind, open_only=True):
            if item.closed is not None:
                continue
            seen = {(d["row"], d["agent"]) for t in ledger.transitions(item.id) if (d := _trip(t)) is not None}
            for key, agent in sorted(seen):
                trip, reset = tripped(item, key, agent, policy, ledger)
                if trip is None or reset is not None:
                    continue
                if runs is None:
                    runs = {}
                    for o in ledger.rows(kind="run"):
                        runs.setdefault(metrics.run_issue(o), []).append(o)
                began = _started(item, agent, None, trip["at"], policy, runs.get(_key(item).upper(), []))
                out.append({**trip, "issue": _key(item), "runs": sum(1 for o in began if o > trip["at"] - window),
                            "window_min": lp.window_min if lp is not None else None})
    return sorted(out, key=lambda d: (d["at"], d["issue"], d["row"]))


HOLDS: dict[str, Callable[[Fact, _Pass], bool]] = {
    # the control issue's `hold` stands, or its mode does not let work of the row's class start (core.control
    # `may_start`): under a `pause` only expedite work goes on, under a `stop` nothing, as the control plane's guard ran
    # it (cp/controlrows.py:67 `may_run`, cp/steps/control.py:151 "only expedite starts")
    "paused": lambda f, x: x.levers.held is not None or not x.levers.may_start(dispatch._class_of(f.work, x.ledger)),
    "on_hold": lambda f, x: bool(engine.held(engine.lineage(f.work.id, f.work.data.get("parent"), x.ledger), x.ledger,
                                             x.policy)),
    "unreleased": lambda f, x: not intake.released(f.work, x.policy, x.ledger),
    "waits_elsewhere": lambda f, x: _own_wait(f, x) is not None,
    "run_going": _going,
    "usage_stopped": lambda f, x: f.run is not None and seats.stopped(f.run),     # core.seats starts it again
    "control_cancelled": lambda f, x: f.run is not None and f"{f.issue}/{f.run.data.get('job_id')}".upper()
    in x.cancelled(),
    # something came from the run's own agent on the issue since the run started: a note, an ask, a step or a move; or
    # the run ended with a new commit, which a `run.committed` row reads (`new_heads`): its words are that row's
    "left_something": lambda f, x: f.run is not None and (_said(f.run, f.work, f.by, x) or bool(
        f.run.data.get(HEADS)) and (any(t.rule == RULES["run.committed"] for t in x.ledger.transitions(f.run.id))
                                    or bool(new_heads(f.run, f.work, x.runs_of(f.work))))),
    # since the run started, an agent's record on the work (the worker's, the Conductor's) or a move of it that is not
    # Mandately's own; never a person's plain comment (cp/steps/timeouts.py:1225, "it filed something (a `blocked`, an
    # ask), or the Conductor moved the row since")
    "moved_since": lambda f, x: f.run is not None and any(
        t.at >= f.run.opened and (t.actor_type == "agent" or (t.from_state != t.to_state and not _ours(t, x)))
        for t in x.ledger.transitions(f.work.id)),
    # the Reviewer's review stands at every head the work was handed in at (`_reviewed_at_head`); `passed_at_head`, a
    # pass does: the control plane's review moved a row out of `built` (policy/lifecycle.yml:151-152)
    "reviewed_at_head": lambda f, x: _reviewed_at_head(f, x),
    "passed_at_head": lambda f, x: _reviewed_at_head(f, x, (review.PASS,)),
    # the closed change is one the Lander lands again (core.lander `lands_again`, the control plane's recheck)
    "lands_again": lambda f, x: lander.lands_again(f.row, x.policy, x.ledger),
    # an open sub-issue carries the work (cp/steps/timeouts.py:1265 `children_work`)
    "items_open": lambda f, x: bool(x.open_under(f.work)),
    # the work is parked or has a day to come, its `after` names open work, or an ask on it waits on a person (core.waits,
    # core.asks; not the plan check's own, core.checks `own`, nor an agent's ask to a role, which is agent work, as
    # selection's `row_wait` reads it: cp/lineage.py:389 AGENT_ASKS) or the comment answered one (its own answer tells
    # the asker, core.asks; a fact with no comment, as `change.waits`, answered none: an ask closed with its work or on
    # the board keeps no `reply`, and held the `look` row for good, STK-4933): the control plane's reply wake waited for each
    # (cp/intake.py:1441-1447 `person_wait_reply`: `lineage.parked`, `asks_on`, the `after` flag on open work)
    "parked": lambda f, x: waits.held(f.work, x.policy, x.ledger, checks.instant(x.now), ("parked", "date"))
    is not None,
    "after_open": lambda f, x: waits.held(f.work, x.policy, x.ledger, checks.instant(x.now), ("after",)) is not None,
    # (on a change that waits for its look, only an ask for its look at that head, or its issue's own wait: `_look_held`)
    "ask_open": lambda f, x: _look_held(f, x) if f.row.kind == "land" and f.data.get("why") == "look" else any(
        f.work.id in a.refs and (a.closed is None and not checks.own(a, x.policy, x.ledger)
                                 and not a.data.get("to_role")
                                 or f.data.get("comment") is not None and a.data.get("reply") == f.data.get("comment"))
        for a in x.ledger.rows(kind="ask")),
    # the comment is a command word the engine read (its own transition's rule; the control plane's is_command, :1445)
    "command": lambda f, x: any(t.event == f.data.get("comment") and t.rule.startswith(("command.", "answer."))
                                for t in x.ledger.transitions(f.work.id)),
    "waits_slot": lambda f, x: _waits_slot(f, x),
    # a change's red is not its own making (core.integrator `shared`): the failed tests its builder was told at its
    # head failed in another change's red, in another change's failed box check or on main too (STK-4129: the product
    # #1678 and #1679 on 2026-11-23, red in the same eleven tests from a library release)
    "red_elsewhere": lambda f, x: _red_elsewhere(f, x),
    # a change that waits for its box check has nothing for its builder at its head: the check's verdict is still to
    # come (queued for a free box, running, held by its issue's wait, its second run or a re-run due), as against a
    # FAIL, a check stopped at its time limit or a record run's pass (core.minter `verdict_in`); `box_queued`, it waits
    # for a free box (core.minter `_waits`). STK-4097 on 2026-11-23: woken at 18:31 ("all 4 in use") and at 21:05 (its
    # second run due)
    "box_due": lambda f, x: f.row.kind == "land" and (f.data.get("judged") or {}).get("why") == "box"
    and not minter.verdict_in(f.data.get("judged") or {}),
    "box_queued": lambda f, x: f.row.kind == "land" and (f.data.get("judged") or {}).get("why") == "box"
    and not minter.verdict_in(f.data.get("judged") or {}) and minter.queued(f.row.id.removeprefix("git:"), x.ledger),
    # the Reviewer passed a newer commit of the change's issue, which the Lander moves the change to (core.lander
    # `moves_to`): what the change waits for at its head is the old head's (STK-4278, finding A)
    "passed_newer": lambda f, x: f.row.kind == "land" and lander.moves_to(f.row, f.work, x.ledger) is not None,
    # the work, or open work above it, waits on a person: an open step of theirs, or an open ask to them (`_person`)
    "person_waits": lambda f, x: _person(f, x) is not None,
    # the item's request waits for its admission and holds no slot: not released, not admitted (`block`, `hold`), or
    # it gave its slot up (`_waits_admission`)
    "waits_admission": lambda f, x: _waits_admission(f, x) is not None,
    # the work's close waits only for its quiet time (core.closing `only_quiet`, lifecycle.yml `landing.holds`)
    "quiet_time": lambda f, x: closing.only_quiet(f.work, x.closing()),
    # every head the work was handed in at is on main already (`_head_on_main`)
    "head_on_main": lambda f, x: _head_on_main(f, x),
}
# `run_since` (`_since`) drops the wake and records it; `seat_out` and `no_slot` read the agent the action reaches:
# its seat's usage limit (core.seats) and its free slots (core.dispatch `_used`), in `_one`; `waits_slot` reads the
# item's own role's agent (`_waits_slot`)


def _look_held(f: Fact, x: _Pass) -> bool:
    """`ask_open` on a change that waits for its look (`change.waits`, why `look`): an open `ASK (test)` asks for its
    look at the head its merge check judged (core.gate `look_asked`), as the check reads it, or its issue's own wait
    stands (`waits_elsewhere`: an `after` on open work, a day to come, a person's wait), which the look's ask waits
    behind, so every row that reads the look's ask reads the wait too, whatever its own holds name; any other open ask
    on its work leaves the look unasked, so the row wakes its builder to ask it (STK-5570: STK-6501's iPhone try held
    STK-6497's look wake on 2026-12-29, and a session asked the look at 03:42Z).

    Why: a builder woken while its issue waits can only say it waits (STK-5058, `idle_wakes`). `reactions.look` woke
    the Lander on the product's #2411 (STK-6578) at 10:10Z and 10:40Z on 2026-12-30 while its `waiting_on` was `merged
    STK-6458`, which ended at 11:12Z, and on the product's #2434 (STK-6594) at 02:09Z and 02:40Z on 2026-12-31 while it
    waited `after STK-6647`. Ported from the control plane, which asked a ship task's look only once the builds it
    waited on were done (tools/shipper.py:1146-1156 `look_wait`, :1219-1221); it read no person's wait there."""
    from mandately.core import gate     # core.gate reads core.engine, which this module's readers share
    return _own_wait(f, x) is not None or gate.look_asked(gate.visual(f.work.id, x.ledger) or [f.work.id], f.row,
                                                          f.data["judged"]["sha"], x.ledger) is not None


def _person(f: Fact, x: _Pass) -> str | None:
    """`person_waits` (STK-4278): the key of an open step (a person's, core.steps) or of the issue an open ask to a person
    is on (core.asks: not one the plan check raised, core.checks `own`, nor an agent's ask to a role), on the work or
    on open work above it (its lineage), as core.selection `row_wait` reads a person's wait; None. A step that waits
    (core.steps `waiting`: its `after` or its day still to come) is no one's to do yet, as the Inbox reads it: one that
    waits for this very change's merge held its wake for good (STK-6125: its step STK-6131 came after STK-6127 and
    STK-6128, and the box FAILs of #2201, #2205, #2206 and #2208 woke nobody from 12:14Z on 2026-12-21).

    Why: on 2026-11-25 `reactions.box` woke STK-4233's builder at 22:08Z (seq 150084) on the FAIL the Conductor's pass
    at cc4921d expected until a person's step, STK-4266's re-record, ran; its request had given its slot up for that
    step (seq 150073). STK-4179 likewise waited on step STK-4231 when its box woke it at 13:30Z. A run woken so can
    only say it waits. New: the control plane's box FAIL mentioned its Conductor with no such check
    (tools/boxminter.py:3151-3166); its step and ask waits held only the slots and the admission (cp/lineage.py:470,
    :451-456, :537)."""
    line = {rid.upper() for rid in engine.lineage(f.work.id, f.work.data.get("parent"), x.ledger)
            if (r := x.ledger.get(rid)) is not None and r.closed is None}
    on = lambda r: next((ref.removeprefix("board:") for ref in r.refs if ref.upper() in line), None)    # noqa: E731
    step = next((r for r in x.ledger.rows(kind="step", open_only=True) if r.closed is None and on(r)
                 and steps.waiting(r, x.policy, x.ledger, checks.instant(x.now)) is None), None)
    if step is not None:
        return step.id.removeprefix("board:")
    ask = next((r for r in x.ledger.rows(kind="ask", open_only=True) if r.closed is None and on(r) and not r.data.get("to_role")
                and not checks.own(r, x.policy, x.ledger)), None)
    return on(ask) if ask is not None else None


def _waits_admission(f: Fact, x: _Pass) -> str | None:
    """`waits_admission` (STK-5012, K5): why the item's request (the item itself when its plan names it itself) waits
    for its admission, or None. It holds no slot (core.dispatch `holds_slot`), and it is not released (the selection
    rows' fact `released`, the A4 row's), its latest admission did not admit it (`block` or `hold`: a full WIP, the
    windows, the split cap), or it gave its slot up (`freed`), each read from its row as core.dispatch `shut_why`
    reads it (`not_admitted`). An admission that skipped it for another reason (an A8 "nothing to admit") holds
    nothing: such a skip can be a defect, and the item's wake is how it is seen. Without a selection.yml, None.

    Why: the 100-minute item limit woke the Conductor on STK-4342 to STK-4385 (2026-11-28 and 11-29), STK-4746 to
    STK-4814 (12-03) and STK-4829 and STK-4830 (12-04), each an item whose request waited for a WIP slot: `waits_slot`
    reads an item whose request may start, so it held nothing. Ported from the control plane, which held its state
    stalls while a family held no slot (cp/lineage.py:537 `children_hold_no_slot`, policy/lifecycle.yml:518-519
    `unless: holds_no_slot`), and whose request waiting for WIP was still `released`, with no timer."""
    row = f.work
    if not x.policy.selection:
        return None
    req = row if plans.names_itself(row) else \
        x.ledger.get(f"board:{row.data.get('parent')}") if row.data.get("parent") else None
    if req is None or req.closed is not None or dispatch.holds_slot(req, x.ledger) or \
            not any(i.key.upper() == _key(row).upper() for i in plans.items(req)):
        return None
    if why := dispatch.not_admitted(req, ("block", "hold")):
        return why
    params = x.policy.selection.get("params") or {}
    return f"its request {_key(req)} is not released" \
        if selection.issue_facts(_key(req), x.now, x.policy, x.ledger, params)["released"]() is False else None


def _head_on_main(f: Fact, x: _Pass) -> bool:
    """`head_on_main` (STK-5012, K39): every head the work was handed in at (`handed_heads`) is on main already: the
    head of a change of it that merged, or a commit the Lander found main has (core.lander ON_MAIN: runner.clones
    `landed`, by ancestry or by its tree). A board runtime's commit whose tree is main's is never handed in at all
    (runner.clones `Clones.heads` leaves it out). False with no head known.

    Why: STK-4417, merged as the product's #1766 on 2026-11-29, moved back to `built` on 2026-12-03 at 03:47Z when the
    Runner's runtime commit b32f21a6 (the tree of main's b5b09122) became its head, and the `built` rows woke the
    Conductor twice for a head that carried nothing (STK-4140, 4075, 3725 and 3720 likewise, with the asks STK-4207,
    4368, 3978, 3884 and 4695). Ported from the control plane, which read such a commit as on main
    (gate/gatekeeper.py:977-990 `landed_on_main`, tools/runtime_commits.py:64-93 `landed_cut`)."""
    heads = handed_heads(f.work, x)
    if not heads:
        return False
    key, merged = _key(f.work).upper(), {x.policy.change_state("pr.merged"), x.policy.change_state("push.main")} - {None}
    on = {h for r in x.ledger.rows(kind="land") if r.state in merged and str(r.data.get("issue") or "").upper() == key
          for h in lander.heads_of(r)}
    on |= {str(sha).lower() for sha in (f.work.data.get(lander.ON_MAIN) or {}).values()}
    return all(h in on for h in heads)


def _red_elsewhere(f: Fact, x: _Pass) -> bool:
    """`red_elsewhere`: the change's red told at its head names failed tests that failed elsewhere too (core.integrator
    `shared`), since `main.flaky_days` before it was told."""
    from mandately.core import integrator       # core.integrator reads core.gate, which reads this module's readers
    j = f.data.get("judged") or {}
    if f.row.kind != "land" or not j.get("sha"):
        return False
    ref = f.row.id.removeprefix("git:")
    t = integrator.told_at(ref, str(j["sha"]), x.ledger)
    return t is not None and bool(t.data.get("tests")) and bool(integrator.shared(
        str(f.row.data.get("repo") or ""), ref, list(t.data["tests"]), t.at - timedelta(days=x.policy.main.flaky_days),
        x.policy, x.ledger))


def handed_heads(work: Row, x: _Pass) -> dict[str, tuple[str, ...]]:
    """The heads the work was handed in at, as the ledger knows them now, as full commits in lower case: each open
    change's head (`head_sha`), and the heads the latest run on it that ended with one carries (a runner's `head`, else
    the zones' clones' HEADS, `keep_heads`), never a reviewer's run. Each with the earlier heads of its change that hold
    the same change (core.engine `kept`: classes.yml `update_keeps` naming `review`), at which a review counts for it
    too, as the merge check counts one; a run's head that only adds main's files to a reviewed commit with that commit
    (ECHOES); a run's head that an open change's head descends from (a head that change had, core.lander `heads_of`,
    or an ancestor the clones found, BEHIND) with that change's head, whose review speaks for it. Empty when none is
    known.

    Why the ancestor: a run's branch left at an older commit of the change, which another run's branch or the
    Integrator's update had moved past, woke a review the change's head had already passed (K19: STK-3800, STK-4268).
    New: the control plane re-approved only a land head (policy/lifecycle.yml:165, :178), never a run's head."""
    key = _key(work)
    out: dict[str, tuple[str, ...]] = {}
    had: dict[str, set[str]] = {}               # each open change's head: the heads it had, each an ancestor of it
    for c in x.ledger.rows(kind="land", open_only=True):
        if c.closed is None and c.data.get("issue") == key:
            head = str(c.data.get("head_sha") or "").lower()
            out[head] = tuple(str(k).lower() for k in engine.kept(c, head, "review", x.policy))
            had[head] = lander.heads_of(c) - {head}
    ended = sorted((r for r in x.runs_of(work) if r.closed is not None and (r.data.get("head") or r.data.get(HEADS))
                    and not x.policy.is_reviewer(str(r.data.get("agent") or ""))), key=lambda r: (r.closed, r.id))
    if ended:
        last = ended[-1].data
        echoes = last.get(ECHOES) or {}             # a head that only adds main's files: its reviewed commit counts
        behind = {str(h).lower(): str(c).lower() for h, c in (last.get(BEHIND) or {}).items() if str(c).lower() in had}
        for h in ({str(last["head"]).lower()} if last.get("head") else
                  {str(sha).lower() for branches in last[HEADS].values() for sha in branches.values()}):
            also = [str(echoes[h]).lower()] if echoes.get(h) else []
            also += [c for c, before in had.items() if h in before or behind.get(h) == c]
            out.setdefault(h, tuple(dict.fromkeys(also)))
    return {h: also for h, also in out.items() if FULL_SHA.fullmatch(h)}


def _reviewed_at_head(f: Fact, x: _Pass, words: tuple[str, ...] = review.WORDS) -> bool:
    """`reviewed_at_head` (STK-3865): the latest review by the Reviewer (people.yml `review_by`, else the reviewers the
    policy resolves) at every head the work was handed in at (`handed_heads`), by its full commit or an earlier head
    of its change that holds the same change, says one of `words`: either word for `reviewed_at_head`, a pass for
    `passed_at_head`. With no head known, the latest such review given since the work entered its state does.

    Why: on STK-3715 on 2026-11-17 the builder's own request woke the review, and `reactions.built` then woke the
    Conductor again for the same head, once a minute after its `changes` at 01f661cd and once after its pass at 89c0a287:
    two paid runs that could only answer "already reviewed". The control plane woke the Conductor once per built version,
    by the head its `built` carried, and its worker's end-of-run comment woke nobody (cp/steps/dispatch.py:845-870,
    `post_once(..., "woken", ...)` with `log[-1].payload["head"]`). STK-3280: its review moved the row out of `built`,
    head or no head (policy/lifecycle.yml:151-152), so neither the built wake nor the state's 60-minute stall and
    180-minute ask (:527-528) read it after, and a restack stayed `gated` (:162). Mandately woke 11 times about a head
    the Integrator's clean update made (STK-3976), and on work passed with no head known (STK-3901, STK-2024)."""
    mine = [r for r in f.work.data.get("reviews") or [] if x.policy.is_reviewer(str(r.get("by") or ""))]
    heads = handed_heads(f.work, x)
    if heads:
        found = [max((r for r in mine if any(review.at(str(r["sha"]), k) for k in (h, *also))),
                     key=lambda r: r["at"], default=None) for h, also in heads.items()]
        return all(r is not None and r["word"] in words for r in found)
    entered = timeouts.entering(f.work, x.ledger)
    since = [r for r in mine if entered is not None and datetime.fromisoformat(r["at"]) >= entered.at]
    return bool(since) and max(since, key=lambda r: r["at"])["word"] in words


def _waits_slot(f: Fact, x: _Pass) -> bool:
    """`waits_slot` (STK-3803): the item waits on a slot of its own role's agent alone. Dispatch's own checks say so
    (core.dispatch `shut_why` and `gate`, which its pass gives by): its request may start and the item waits on
    nothing but its agent, which has no free slot (`NO_SLOT`); or that agent has a slot, freed within
    `run.starts.within_min`, so dispatch gives the item in this pass, after the wakes. An item dispatch gave holds as
    long, while its run is due (core.starts checks it from then). Once a slot has been free longer and the item is still not given, or given
    and still here, it holds nothing: a free slot with no dispatch is a stall; so does a seat that sits out a usage
    limit (`SEAT_OUT`). Each pass reads it again, so the item is held in plan order while the
    slots stay full. The queue is not read without the register and the board's agents (a state's own `unless`,
    core.timeouts `standing`): there only a give that just happened holds.

    Why: on 2026-11-17 at 02:49Z the 100-minute limit for items woke the Conductor 12 times on STK-3721 to STK-3735,
    each waiting only for a Lander slot (capacity 2), and the wakes tripped STK-3667's appetite hold (STK-3791). The
    control plane held its state stalls while a family waited on no agent (cp/lineage.py:537 `children_hold_no_slot`,
    read at cp/steps/timeouts.py:668-669 `holds_no_slot`, on `admitted`: policy/lifecycle.yml:518); its released build
    stalled at 100 minutes behind no slot hold (:524), so the item's own role's slot is new."""
    row, grace = f.work, timedelta(minutes=(x.policy.run_starts or STARTS).within_min)
    if given := row.data.get("dispatched"):            # its run is due
        return x.now < datetime.fromisoformat(given["at"]) + grace
    req = row if plans.names_itself(row) else \
        x.ledger.get(f"board:{row.data.get('parent')}") if row.data.get("parent") else None     # its own plan, when
    item = next((i for i in plans.items(req) if i.key.upper() == _key(row).upper()), None) if req else None  # onto itself
    if item is None or not x.register or (x.board is None and x._people is None) or \
            (x.policy.selection and not dispatch.holds_slot(req, x.ledger)) or \
            dispatch.shut_why(req, x.policy, x.ledger, x.now, x.levers) is not None:
        return False
    why = dispatch.gate(req, item, row, x.policy, x.ledger, x.register, x.now, x.levers, x.agents, x.used)
    return why == dispatch.NO_SLOT if isinstance(why, str) else any(     # no free slot: it waits in plan order
        r.closed is not None and r.closed > x.now - grace               # a slot just freed: dispatch gives it now
        for r in dispatch._runs(x.policy.person(why[0].id), x.policy, x.ledger))


OWN_WAITS = ("after", "date", "parked", "person")   # the waits of its own `waits_elsewhere` reads (lifecycle.yml rows)


def _own_wait(f: Fact, x: _Pass) -> tuple[str, str] | None:
    """`waits_elsewhere`: the work waits on what it names itself (an `after` on open work, a day to come, a park, a
    person's wait), as lifecycle.yml's `waits.holds` rows read them (core.waits `read`, the one reading dispatch, the
    admission and the slots read), or on what only Mandately or a person outside the board ends: (the wait, its words),
    or None. A person ends a park, a person's wait and a trial's; the clock a day, another issue an `after`, and
    Mandately alone a repeat request's quiet days (`quiet`): core.repeats holds such a request open, its work done,
    until its class reads zero for `repeats.quiet_days`, as the slots, `stuck` and the Projects page read it (`held_quiet`). A
    trial of an outside pull request (core.lander `_trial`) whose latest review (core.lander `latest`) asks for changes
    is never sent back (`_review`): only the contributor's next head, merge or close ends it (`trial`).

    Why: before STK-3280 the marks were read here as written (core.checks `wait_of`), so a wait the rows answer held
    on: STK-3237's `Waits on: STK-3236` held its time limits from 2026-11-17 though STK-3236 had closed on 11-13
    (`named_closed`). The `building` limit woke the Conductor at 240 minutes on the trial of mandately/mandately#7
    (STK-5757, 2026-12-14), and would on a repeat request in its quiet days (STK-5794): the control plane dropped a
    stall while a row waited on a person or the clock, or its children carried the work (cp/steps/timeouts.py:1030-1046,
    cp/lineage.py:176-178); it had no trials. A person's step waits on its `after` and its day alone (core.steps
    `waiting`), so its due time counts from when it is offered (STK-5655)."""
    if f.work.kind == "step":
        words = steps.waiting(f.work, x.policy, x.ledger, checks.instant(x.now))
        return ("after" if words.startswith("after") else "date", words) if words else None
    from mandately.core import repeats      # it reads core.health, which reads this module: read at the call
    got = waits.read(x.policy.waits_holds, f.work, x.policy, x.ledger, checks.instant(x.now), OWN_WAITS)
    if got is None and _key(f.work).upper() in repeats.held_quiet(x.ledger):
        return "quiet", (f"waits until lifecycle.yml `repeats` closes it, once its class reads zero for "
                         f"{x.policy.repeats.get('quiet_days')} days")
    said = [r for r, _ in lander.latest(f.work, x.ledger.marks(lander.MARK))] if got is None and (
        pr := lander._trial(f.work, x.policy)) else []
    return ("trial", f"waits on the contributor's next head on {pr}") if said and max(
        said, key=lambda r: r["at"])["word"] == review.CHANGES else got


def _waits(f: Fact, x: _Pass) -> str:
    then, words = _own_wait(f, x) or ("", "")
    if f.work.kind == "step":
        return f"its person sees it {words}" if then == "after" else f"it waits: {words}"
    return {"after": f"it waits on {words.removeprefix('after ')}", "parked": f"it is {words}"}.get(then, f"it {words}")


# What each hold says when it holds a state's time limits (core.timeouts `note`), in a few words
SAID: dict[str, Callable[[Fact, _Pass], str]] = {
    "paused": lambda f, x: "a `hold` stands on your control issue" if x.levers.held is not None else
    f"a `{x.levers.mode}` stands on your control issue" + (", and it is not expedite work"
                                                           if x.levers.mode == "pause" else ""),
    "on_hold": lambda f, x: engine.held(engine.lineage(f.work.id, f.work.data.get("parent"), x.ledger), x.ledger,
                                        x.policy) + " said `hold` on it or on an issue above it",
    "unreleased": lambda f, x: "it is not released",
    "waits_elsewhere": _waits,
    "run_going": lambda f, x: "a run goes on it",
    "reviewed_at_head": lambda f, x: "the Reviewer's review stands at its head",
    "passed_at_head": lambda f, x: "the Reviewer passed it at its head",
    "lands_again": lambda f, x: "the Lander lands it again",
    "items_open": lambda f, x: f"{and_list(k := x.open_under(f.work))} {'is' if len(k) == 1 else 'are'} open under it",
    "waits_slot": lambda f, x: "it waits for a free slot of its role's agent",
    "parked": lambda f, x: waits.held(f.work, x.policy, x.ledger, checks.instant(x.now), ("parked", "date")),
    "after_open": lambda f, x: waits.held(f.work, x.policy, x.ledger, checks.instant(x.now), ("after",)),
    "ask_open": lambda f, x: _waits(f, x) if f.row.kind == "land" and f.data.get("why") == "look" and _own_wait(f, x)
    else "`ask_open` holds it",       # (the words of a hold SAID does not name: `_say_held`, `owed`)
    "red_elsewhere": lambda f, x: "its failed tests failed elsewhere too",
    "box_due": lambda f, x: "its box check's verdict is still to come",
    "box_queued": lambda f, x: "its box check waits for a free test box",
    "passed_newer": lambda f, x: f"the Reviewer passed {(lander.moves_to(f.row, f.work, x.ledger) or '')[:7]}, which "
                                 "the Lander moves it to",
    "person_waits": lambda f, x: f"it waits on a person's step or ask ({_person(f, x)})",
    "waits_admission": lambda f, x: f"it waits for its admission: {_waits_admission(f, x)}",
    "quiet_time": lambda f, x: f"its close waits only for its quiet time: {closing.holding(f.work, x.closing())[0]}",
    "head_on_main": lambda f, x: "every head it was handed in at is on main already",
}


def reading(policy: PolicySet, ledger: Ledger, now: datetime, levers: control.Levers | None = None) -> _Pass:
    """One reading of what the holds read, for a state's time limits over every row (core.timeouts `note`, `late`):
    the control issue's levers (`levers`, read from the ledger without them) and the open sub-issues, each read once."""
    return _Pass(None, policy, ledger, [], now, levers or control.levers(control.at_issue(ledger), ledger), None, None,
                 None, None, None)


def standing(row: Row, holds: tuple[str, ...], x: _Pass) -> str | None:
    """Why the first of `holds` that stands holds `row` now, in a few words, or None: the one table of holds (HOLDS)
    read for a state's time limits (core.timeouts), through one reading (`reading`)."""
    f = Fact(row, row, "", None)
    return next((SAID[h](f, x) if h in SAID else f"`{h}` holds it" for h in holds if h in HOLDS and HOLDS[h](f, x)),
                None)


@dataclass(frozen=True)
class Owed:
    """What a `change.waits` row still owes one open change (`owed`): the row (`key`), the hold that keeps its wake
    (`hold`, a name of HOLDS, and `held`, its words) or when its wake comes (`at`), and the words a reader names it by
    (`says`)."""
    key: str
    change: str
    hold: str | None
    at: datetime | None
    says: str
    held: str = ""


def owed(key: str, policy: PolicySet, ledger: Ledger, now: datetime) -> Owed | None:
    """The first `change.waits` row whose wake on an open change of issue `key` is still Mandately's to make at `now`,
    or None: a row that reads the change's reason at its head (`_change_waits`, `row_reads`) and has not acted on it,
    whose `after_min` has not passed yet, whose wake is due on the watch's next pass, or that a hold keeps (`hold`, in
    SAID's words). A fact from before the row first ran, which it never acts on, and a row that woke whom it reaches
    already, owe nothing: the move is that agent's. One reading for the slot count (core.selection `change_wait`, a wake
    a person's wait keeps) and the watch's `slots` (core.health `_named_wait`), so neither calls a change an agent's
    while its rows keep the agent's wake back, nor a wait one a row has woken an agent for (STK-5802: STK-5401's box
    FAIL at 16:54Z on 2026-12-13, its `reactions.box` wake held by `person_waits` on its request's open step STK-5456,
    which `change_wait` read as the Lander's: `slots` woke the Conductor six hours on, twice). Reads only. Ported from
    the control plane, which held a land's stall while what it judged was about to change (cp/steps/timeouts.py:950-952,
    :698-704 `judgement_queued`)."""
    x = reading(policy, ledger, now)
    kept, first = json.loads(ledger.marks(ROWS).get(ROWS) or "{}"), ledger.marks(FIRST).get(FIRST)
    for r in policy.reactions:
        if r.on != "change.waits" or r.key not in kept:     # a row that never ran acts on nothing older than its run
            continue
        start = max(datetime.fromisoformat(s) for s in (kept[r.key], first) if s)
        for f in _change_waits(r, x):
            if f.issue.upper() != key.upper() or f.at is None or f.at < start or not row_reads(r, f, x):
                continue
            hist = list(ledger.transitions(f.row.id))
            if any(t.rule == RULES[r.on] and act_of(t, f.event) for t in hist):
                continue                                    # it woke whom it reaches: their move now
            ref, rule = f.row.id.removeprefix("git:"), f"lifecycle.yml `{r.key}`"
            try:
                got = selection.Facts(_facts(r, f, x, []))
                held = next((n for n, want in map(selection.term, r.rows[-1]["when"]) if not want and got[n]), None) \
                    if selection.decide([*r.rows, CATCH], got)[1] is CATCH else None
            except Exception:  # noqa: BLE001 - a hold that reads the board (`run_since`): the pass's wake to make
                held = None
            if held is not None:
                try:
                    why = SAID[held](f, x) if held in SAID else f"`{held}` holds it"
                except Exception:  # noqa: BLE001 - its words could not be read: the hold's name says it
                    why = f"`{held}` holds it"
                return Owed(r.key, ref, held, None,
                            f"{ref} waits on `{f.data['why']}`, and {rule} keeps its wake: {why}", why)
            at = max(f.at + timedelta(minutes=_wait_min(r, f, x, hist)), now)
            does = "notes it on its issue" if r.wake == NOTE else f"wakes {r.wake}" if r.wake else "acts on it"
            return Owed(r.key, ref, None, at, f"{ref} waits on `{f.data['why']}`, and {rule} {does} at {at:%H:%M} UTC")
    return None


def spent(policy: PolicySet, ledger: Ledger) -> list[tuple[Row, datetime, float]]:
    """Work still in a state after the last of the limits that read it (their `routes` and `held`) acted their `max`
    times in the current spell (or was recorded as from before the row first ran), where no ask round of the state
    reads it (no `timeout_h`, or its `ask_routes` or `ask_held` leave the work out), so no ask comes after them: (its
    row, since when its spell runs, the minutes its last limit acted at). No clock ends in silence: core.health names
    it. Where an ask round reads the work, the ask is the notice. Never an incident: core.health `alerts` names each
    open one, and Ops has it (health.OPS), so `late` would name it twice and send it on to the doctor. Beside them, an open change whose `change.waits` rows
    for its merge check's reason acted their `max` at its head and that still waits there (since when it has)."""
    by: dict[tuple[str, str], list[Reaction]] = {}
    for r in policy.reactions:
        if r.limit:
            by.setdefault((r.kinds[0], r.states[0]), []).append(r)
    kept, first = json.loads(ledger.marks(ROWS).get(ROWS) or "{}"), ledger.marks(FIRST).get(FIRST)
    out = []
    for (kind, state), limits in by.items():
        if kind == "incident":          # each open incident is named by core.health `alerts`, Ops', on which no heal acts
            continue
        for row in ledger.rows(kind=kind):
            mine = [r for r in limits if timeouts.reads(row, r.routes, policy, r.held, r.held_only)] \
                if row.closed is None and row.state == state else []
            asked_ = timeouts.asked_after(row, policy)
            entered = timeouts.entering(row, ledger) if mine and not asked_ else None
            if entered is None:
                continue
            spell, since, holding, _ = timeouts.spell(row, entered, ledger)
            done = [t for t in ledger.transitions(row.id) if t.rule == RULES["state.entered"]]
            if holding is None and all(_spent(r, counted(r, row.id, spell), since, done, kept, first)
                                       for r in mine):
                out.append((row, since, max(r.after_min * r.max for r in mine)))
    waits = [r for r in policy.reactions if r.on == "change.waits"]
    for row in ledger.rows(kind="land", open_only=True) if waits else ():   # a change still at the reason its last row
        #                                                                     acted on
        j = row.data.get("judged") or {}
        why, at = waits_why(j)
        mine = [r for r in waits if why in r.why] if row.closed is None and at else []
        done = [t for t in ledger.transitions(row.id) if t.rule == RULES["change.waits"]] if mine else []
        since = datetime.fromisoformat(at) if mine else None
        if mine and all(_spent(r, waited(row, r, j, why), since, done, kept, first) for r in mine):
            out.append((row, since, max(r.after_min * r.max for r in mine)))
    return out


def counted(r: Reaction, row: str, spell: str) -> str:
    """The event a state's limit `r` records its acts on the row `row` under, and counts its `max` over (`_entered`):
    with `counts: spell`, the default, the spell's (`<row>#<its name>@<spell>`), so the spell a hold's lift begins acts
    it anew; with `counts: work`, the work's own (`<row>#<its name>@work`), one count for its whole time in the state,
    across holds, their lifts and each way out and back (STK-3803: after STK-3667's hold was released at 08:00Z on
    2026-11-17, the 100-minute limit woke the Conductor again on the items it had woken on before the hold). The
    control plane counted every timeout per spell (policy/lifecycle.yml:475) and owed a stall again after a wait ended
    (cp/lifecycle.py:552 `rearmed`): `spell` keeps that, and `work` is new."""
    return f"{row}#{r.name}@{'work' if r.counts == 'work' else spell}"


def _spent(r: Reaction, event: str, since: datetime, done: list[Transition], kept: dict, first: str | None) -> bool:
    """Has the limit `r` nothing more to do in the spell whose fact is `event`: acted its `max` times, or recorded once
    as from before it first ran (`_one`), which it never acts on? `done`: the records of its rule on the row."""
    n = sum(1 for t in done if act_of(t, event))
    ran = [datetime.fromisoformat(v) for v in (kept.get(r.key), first) if v]
    return n >= r.max or (n > 0 and len(ran) == 2 and since < max(ran))


# --- the facts: each a read of the ledger, and the words of what it does -----------------------------------------
def _key(row: Row) -> str:
    return row.id.removeprefix("board:")


def _review(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`review.changes`: a counted `changes` review (the Reviewer's, within the review rounds: a round past the cap is
    a person's, core.review), each repository's latest on its own (core.lander `latest`, STK-3377: a newer pass in one
    repository never hides the `changes` in another). The control plane's lifecycle moved the work from its review
    state back to building on the send-back, and its dispatch mentioned the worker once per send-back with the
    reasons, unless a run had acted on it since (cp/steps/dispatch.py `changes` 793-821, `changes_text` 321).

    A round past the cap a person answered with `release` (core.review `rounds_ask`: "another round: the builder
    answers the findings") is handed on too, once, from the time of that word (core.engine `released_since`), so a run
    before it does not drop the wake; `go` and `hold` hand nothing on. Before, such a round was never counted, and the
    builder was never told (STK-4197, STK-4213). The control plane mentioned the worker on every send-back
    (cp/steps/dispatch.py:793-821), its cap a Conductor's instruction alone (agents/conductor.md:113).

    A trial of an outside pull request (its `public_pr` mark, core.lander `_trial`) is never sent back: it carries
    the contributor's head and nothing else, and its findings reach the contributor through the public mirror, so a
    builder's fix on top would be reviewed as theirs (STK-5786: on STK-5758 the Runner put a private commit on the
    contributor's head). New: the control plane had no trials."""
    marks, counted = x.ledger.marks(lander.MARK), f"{review.RULE}.{review.CHANGES}"
    for kind in r.kinds:
        for row in x.ledger.rows(kind=kind):
            sends = row.closed is None and not lander._trial(row, x.policy)     # a trial is never sent back
            for rv, _ in lander.latest(row, marks) if sends else ():
                if rv["word"] != review.CHANGES or not rv.get("event"):
                    continue
                ts = list(x.ledger.transitions(row.id))
                at = datetime.fromisoformat(rv["at"])
                if not any(t.event == rv["event"] and t.rule == counted and t.verdict == "proceed" for t in ts):
                    past = any(t.event == rv["event"] and t.rule.startswith(f"{review.ROUNDS}@") for t in ts)
                    at = engine.released_since(ts, at, x.policy) if past else None
                    if at is None:                  # a round past the cap is a person's, until their `release`
                        continue
                yield Fact(row, row, f"{row.id}#sent_back@{rv['event']}", at,
                           data={"said": _review_text(_key(row), rv), "sha": rv["sha"],    # no `by`: its assignee
                                 "comment": rv["event"]})                                  # is woken, whoever


def _asked_at(f: Fact) -> str:
    """Which `changes` review a line on the issue is about: its commit and its comment."""
    return f"at `{f.data['sha'][:12]}` (review comment {f.data['comment']})"


def _review_text(issue: str, rv: dict) -> str:
    """What the woken agent is told: who asked, at which commit, the review's comment (by its event id, as the board
    adapter names it: `multica:<id>`), and its findings."""
    comment = rv.get("event") or ""
    head = (f"{rv.get('name') or 'The Reviewer'} asked for changes on {issue} at `{rv['sha'][:12]}` (its review "
            f"comment {comment}). Fix them on the same branch, then hand it in for review again")
    return f"{head}:\n{rv['findings']}" if rv.get("findings") else f"{head}."


def _worker_work(run: Row, policy: PolicySet, ledger: Ledger) -> Row | None:
    """The work `run` is on, when it is the run of the agent the work is assigned to (the worker's run), else None: a
    Conductor's or a Reviewer's run on it is never read as the worker's."""
    issue, agent = str(run.data.get("request") or "").upper(), str(run.data.get("agent") or "")
    work = ledger.get(f"board:{issue}") if issue and agent else None
    return work if work is not None and work.data.get("assignee_type") == "agent" and \
        policy.person(str(work.data.get("assignee") or "")) == policy.person(agent) else None


def _run_ended(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`run.ended`: a worker's run that ended, the issue's assignee's, never another agent's on it. A failed run woke
    the control plane's Conductor at once with its error quoted, one that filed nothing after a grace, so the work is
    started again or parked, never left (cp/steps/timeouts.py `failed_run`, `empty_run` 1213-1250)."""
    cut = x.now - timedelta(hours=r.within_h) if r.within_h else None
    for run in x.ledger.rows(kind="run"):
        if run.closed is None or (cut is not None and run.closed < cut):
            continue
        work = _worker_work(run, x.policy, x.ledger)
        if work is not None:                                # the worker's run alone
            yield Fact(run, work, f"{run.id}#wake.{r.name}", run.closed, str(run.data["agent"]), run,
                       carries={REACTION: r.name})


def _said(run: Row, work: Row, agent: str, x: _Pass) -> bool:
    """Did something come from the run's own agent on the work since the run started: a comment, whatever its words
    (one that only says how the run went too), an ask, a step or a move?"""
    return any(t.at >= run.opened and x.policy.person(t.actor) == x.policy.person(agent)
               for t in x.ledger.transitions(work.id))


def new_heads(run: Row, work: Row, runs: list[Row]) -> list[tuple[str, str, str]]:
    """The commits the worker's run `run` ended with that no review saw, as (repository, branch, commit): each head of
    its agent's branches of the issue when it ended (HEADS) that no review of the work names (`reviews`), that is not
    the head a review was last asked at in its repository (REVIEW_ASKED), that no earlier run of `runs` (the
    issue's) ended with there, that does not only add main's files to a reviewed commit (ECHOES, `keep_heads`), and that
    is not behind an open change's head a review names (BEHIND, K19), so a run that committed nothing, whose runtime
    only copied main's files, or whose branch was left behind the reviewed change, has none. One per commit, on its
    first branch by name."""
    reviewed = {str(v.get("sha") or "").lower() for v in work.data.get("reviews") or []}
    # REVIEW_ASKED is kept where the watch asks the Reviewer itself (core.watch `_request_review`). `reactions.built`'s
    # wake keeps none: work handed in has left `building`, and the review then asked records its own sha (`reviews`)
    asked = {repo: str(sha).lower() for repo, sha in (work.data.get(REVIEW_ASKED) or {}).items()}
    before = {(repo, str(sha).lower()) for o in runs if o.id != run.id and o.closed is not None
              and (o.closed, o.id) < (run.closed, run.id) for repo, b in (o.data.get(HEADS) or {}).items()
              for sha in b.values()}
    echoes = {str(h).lower() for h, e in (run.data.get(ECHOES) or {}).items() if str(e).lower() in reviewed}
    echoes |= {str(h).lower() for h, c in (run.data.get(BEHIND) or {}).items() if str(c).lower() in reviewed}
    out: list[tuple[str, str, str]] = []
    for repo, branches in sorted((run.data.get(HEADS) or {}).items()):
        for branch, sha in sorted(branches.items()):
            s = str(sha).lower()
            if s not in reviewed and s not in echoes and asked.get(repo) != s and (repo, s) not in before and \
                    not any((repo, s) == (o[0], o[2]) for o in out):
                out.append((repo, branch, s))
    return out


def _committed(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`run.committed`: a worker's run that ended with a commit on its agent's branch of the issue that no review saw
    (`new_heads`, read from the zones' clones when it ended: `keep_heads`) and with nothing from its agent on the issue
    since it started (`_said`): one fact per commit. The control plane woke its review on the builder's typed `done`
    (cp/request.py:906-909: `Summary:`, `Changed:`, `Head:`, `Checks:`), whether or not the builder moved its issue;
    here a run that committed and ended without its note and without moving its issue to review woke nobody, and the
    commit sat unreviewed (STK-3356). An empty run's wake counts the commit as something the run left
    (`left_something`), so the two never fire for one run."""
    cut = x.now - timedelta(hours=r.within_h) if r.within_h else None
    for run in x.ledger.rows(kind="run"):
        if run.closed is None or not run.data.get(HEADS) or (cut is not None and run.closed < cut):
            continue
        work = _worker_work(run, x.policy, x.ledger)
        if work is None or work.closed is not None or (r.work and work.state not in r.work):
            continue
        agent = str(run.data["agent"])
        if _said(run, work, agent, x):
            continue
        for repo, branch, sha in new_heads(run, work, x.runs_of(work)):
            yield Fact(run, work, f"{run.id}#{r.name}@{repo}:{sha}", run.closed, agent, run,
                       data={"repo": repo, "branch": branch, "sha": sha}, carries={REACTION: r.name})


def keep_heads(clones, repos: list[str], board, policy: PolicySet, ledger: Ledger, now: datetime) -> list[str]:
    """Keep on each worker's run a `run.committed` row reads the heads of its agent's branches of its issue in the
    zones' clones (runner.clones `Clones.heads`, by repository and branch: HEADS), read once, in the first pass that
    sees it ended: a run that ended in one of the row's `states`, on open work in its `work`, since the row first ran on
    this ledger (`row_first`), while no later run of its agent started on the issue. The branches are the agent's by
    its name on the board (`_Pass.name`, from the run's `agent` id), as a branch writes it: another agent's branch of
    the issue holds that agent's work, never the worker's. No read without clones or such a row, nor for another
    agent's run or work in another state. A clone git cannot read, or a board whose agents could not be read, is a line
    ("<issue>: <why>"), and the next pass reads it again."""
    rows = [r for r in policy.reactions if r.on == "run.committed"]
    if not rows or not clones:
        return []
    first = first_ran(ledger, now)
    since = {r.key: row_first(r, ledger, now, first) for r in rows}
    x = _Pass(board, policy, ledger, [], now, control.Levers(), None, None, None, None, None)
    failed = []
    for run in ledger.rows(kind="run"):
        if run.closed is None or HEADS in run.data:
            continue
        work = _worker_work(run, policy, ledger)
        if work is None or work.closed is not None or not any(
                run.closed >= since[r.key] and (not r.states or run.state in r.states)
                and (not r.work or work.state in r.work) for r in rows):
            continue
        agent = policy.person(str(run.data["agent"]))
        if any(o.opened > run.opened and policy.person(str(o.data.get("agent") or "")) == agent
               for o in x.runs_of(work)):
            continue                                    # a later run of its agent started: the heads are that one's
        try:
            named = x.name(str(run.data["agent"]))
        except _Stop as err:                            # read again on the next pass
            return [*failed, f"{_key(work)}: the heads its run {run.id.rsplit('/', 1)[-1]} ended with: the board's "
                             f"agents could not be read: {str(err).removeprefix('agents: ')}"]
        try:
            heads = clones.heads(_key(work), repos, named)
        except Exception as err:  # noqa: BLE001 - a clone git could not read is read again on the next pass
            failed.append(f"{_key(work)}: the heads its run {run.id.rsplit('/', 1)[-1]} ended with: the zones' clones "
                          f"could not be read: {err}")
            continue
        run.data[HEADS] = heads
        if same := _echoes(clones, work, heads, failed):
            run.data[ECHOES] = same
        if back := _behind(clones, work, heads, ledger, failed):
            run.data[BEHIND] = back
        ledger.put(run)
    return failed


def _behind(clones, work: Row, heads: dict[str, dict[str, str]], ledger: Ledger, failed: list[str]) -> dict[str, str]:
    """{head: the open change's head} for each of `heads` that a head an open change of the work had (core.lander
    `heads_of`, its latest included) descends from, as the zones' clones read it (runner.clones `Clones.behind`): a run's
    branch left behind the change, whose review speaks for it (`handed_heads`, K19). A clone git could not read is a
    line in `failed`, and the head then asks for its review as before."""
    key, out = _key(work), {}
    changes = [(str(c.data.get("repo") or ""), str(c.data.get("head_sha") or "").lower(), lander.heads_of(c))
               for c in ledger.rows(kind="land", open_only=True) if c.closed is None and c.data.get("issue") == key
               and c.data.get("head_sha")]
    for repo, sha in sorted({(r, str(h).lower()) for r, b in heads.items() for h in b.values()} if changes else ()):
        for crepo, head, had in changes:
            if crepo != repo or sha in had:
                continue                        # another repository's change, or a head it had: `handed_heads` reads it
            try:
                if clones.behind(clones.find(key, sha, [repo]), sha, sorted(had)):
                    out[sha] = head
                    break
            except Exception as err:  # noqa: BLE001 - asked for its review, as before
                failed.append(f"{key}: whether {sha[:12]} is behind {head[:12]}: the zones' clones could not be read: "
                              f"{err}")
    return out


def _echoes(clones, work: Row, heads: dict[str, dict[str, str]], failed: list[str]) -> dict[str, str]:
    """{head: the commit a review of the work saw that it makes the same change as} for each of `heads` no review saw
    that only adds echoes of main to a reviewed commit before it on its branch (runner.clones `Clones.echoes`): a
    board runtime's commit of main's newer files. A review stands at such a head (`handed_heads`), and a run that ended
    with it committed nothing new (`new_heads`), so it asks for no new review (STK-4049: on STK-4028 one woke the
    Conductor, whose pass moved the change and dropped its box check). The reviewed commits are tried newest first. A
    clone git could not read is a line in `failed`, and the head then asks for its review as before."""
    reviewed = list(dict.fromkeys(str(v["sha"]).lower() for v in sorted(
        work.data.get("reviews") or [], key=lambda v: str(v.get("at") or ""), reverse=True) if v.get("sha")))
    out: dict[str, str] = {}
    for repo, sha in sorted({(r, str(h).lower()) for r, b in heads.items() for h in b.values()} if reviewed else ()):
        try:
            if sha not in reviewed and (same := clones.echoes(clones.find(_key(work), sha, [repo]), sha, reviewed)):
                out[sha] = same
        except Exception as err:  # noqa: BLE001 - asked for its review, as before
            failed.append(f"{_key(work)}: whether {sha[:12]} only adds main's files to a reviewed commit: the zones' "
                          f"clones could not be read: {err}")
    return out


def keep_strays(clones, repos: list[str], board, policy: PolicySet, ledger: Ledger, now: datetime,
                tell: bool = True) -> list[str]:
    """Keep on work handed in (open, held by an agent, in a state a `state.entered` row wakes someone on:
    `_entry_events`) the files its worker's heads carry outside it in a board runtime's own commits (runner.clones
    `Clones.strays`, against the issue's consent, core.engine `covers_of`), read again whenever its heads change
    (STRAYS: the heads, the files by repository, and when a head first came clean after some). Its heads are its
    worker's agent branches, each read at its open change's head where the change still speaks for it (`_stray_heads`).
    While some stand, that row's wake waits, whatever its `unless` says (`_one`), and with `tell` the worker is told
    once per head (`_tell_strays`); the wake then comes once a head carries none, its `within_h` counted from then. A
    runtime commit carried another session's files into worker branches (STK-3548), and the review was asked anyway:
    the control plane only asked the worker to name them in its report (agents/_base.md:39), so this is new. No read
    without clones. A clone git cannot read, or a board whose agents could not be read, is a line ("<issue>: <why>"), and the
    next pass reads it again."""
    if not clones:
        return []
    x = _Pass(board, policy, ledger, [], now, control.Levers(), None, None, None, None, None)
    failed = []
    for kind in timeouts.OTHERS:
        for work in ledger.rows(kind=kind, open_only=True):
            if work.closed is not None or work.data.get("assignee_type") != "agent" or \
                    not _entry_events(work, str(work.state), policy, ledger):
                continue
            key, why = _key(work), "the files its head carries outside it"
            try:
                heads = _stray_heads(clones, key, repos, x, work)
                kept = work.data.get(STRAYS) or {}
                if kept.get("heads") != heads:
                    files: dict[str, list[str]] = {}
                    for repo, branches in sorted(heads.items()):
                        covers = engine.covers_of(key, repo, policy, ledger)
                        for sha in sorted(set(branches.values())):
                            if got := clones.strays(clones.find(key, sha, [repo]), sha, covers):
                                files[repo] = sorted({*files.get(repo, ()), *got})
                    clean = now.isoformat() if not files and kept.get("files") else kept.get("clean")
                    kept = {"heads": heads, "files": files, "at": now.isoformat(),
                            **({"clean": clean} if clean else {})}
                    work.data[STRAYS] = kept
                    ledger.put(work)
            except _Stop as err:                        # read again on the next pass
                return [*failed, f"{key}: {why}: the board's agents could not be read: "
                                 f"{str(err).removeprefix('agents: ')}"]
            except Exception as err:  # noqa: BLE001 - a clone git could not read is read again on the next pass
                failed.append(f"{key}: {why}: the zones' clones could not be read: {err}")
                continue
            if kept["files"] and tell:
                failed += _tell_strays(work, kept, board, x, now)
    return failed


def _stray_heads(clones, key: str, repos: list[str], x: _Pass, work: Row) -> dict[str, dict[str, str]]:
    """The heads `keep_strays` reads for work `key`, by repository and branch: the heads of its worker's agent branches
    in each of `repos` (runner.clones `Clones.heads`), each read at its open change's head in that repository (its land
    row's `head_sha`, under the change's branch) where the branch head is one of the change's heads (core.lander
    `heads_of`), is behind one (`Clones.behind`), or is past one by the runtime's own commits alone
    (`Clones.carried_past`). A branch head with a commit of the builder's own past the change's head (its fix after a
    `changes` round, its merge of main after a conflict) is read as itself, and so is every branch of a repository
    without an open change. A repository with an open change and no branch head is read at the change's head; one on
    no agent branch (an update the forge made) carries nothing the clones can name, so nothing is said while it stands.

    Why: the builder was told about strays on its branch's head, a runtime commit past the change it handed in, while
    that change carried none, and the review waited for a head that carried none of them (K35: STK-4049, STK-4530,
    STK-4635 at risk). Read at the change's head alone, a builder's later commits and a second repository went unread.
    New: the control plane had no stray check."""
    changes: dict[str, list[tuple[str, set[str]]]] = {}
    for c in x.ledger.rows(kind="land", open_only=True):
        if c.closed is None and c.data.get("issue") == key and c.data.get("head_sha"):
            changes.setdefault(str(c.data.get("repo") or ""), []).append((str(c.data["head_sha"]).lower(),
                                                                          lander.heads_of(c)))
    out: dict[str, dict[str, str]] = {}
    for repo, branches in clones.heads(key, repos, x.name(str(work.data.get("assignee") or ""))).items():
        for branch, sha in branches.items():
            at = next((head for head, had in changes.get(repo, ()) if sha.lower() in had), None)
            if at is None and changes.get(repo):
                found = clones.find(key, sha, [repo])
                at = next((head for head, had in changes[repo]
                           if clones.behind(found, sha, sorted(had)) or clones.carried_past(found, sha, sorted(had))),
                          None)
            if at is None:
                out.setdefault(repo, {})[branch] = sha
            else:
                out.setdefault(repo, {})[f"land/{key.lower()}"] = at
    for repo, mine in sorted(changes.items()):
        if repo in repos:
            out.setdefault(repo, {f"land/{key.lower()}": mine[0][0]})
    return out


def _tell_strays(work: Row, kept: dict, board, x: _Pass, now: datetime) -> list[str]:
    """Tell the worker, once per head, the files to set to main's version (`keep_strays`; core.lander
    `SET_TO_MAIN`): a wake, on a board that starts runs."""
    heads = sorted({sha for branches in kept["heads"].values() for sha in branches.values()})
    event, key = f"{work.id}#strays@{','.join(heads)}", _key(work)
    if any(t.event == event for t in x.ledger.transitions(work.id)):
        return []
    where = "; ".join(f"{', '.join(f'`{p}`' for p in files)} in {repo}" for repo, files in kept["files"].items())
    text = (f"The runtime's own commits on your branch of {key} carry files outside it. "
            f"{lander.SET_TO_MAIN[0].upper()}{lander.SET_TO_MAIN[1:]}: {where}. Commit that on the same branch, and keep the runtime's commits: never rebase or reset past "
            "them. The review waits for a head that carries none of them.")
    who = str(work.data.get("assignee") or "")
    try:
        if offers(board, "runs"):
            board.wake(key, who, text)
        else:
            board.comment(key, text)
    except NotImplementedError:
        return []                                       # this board cannot write: it waits
    except Exception as err:  # noqa: BLE001 - a note the board refused is posted on the next pass
        return [f"{key}: the note on the files its head carries outside it: {err}"]
    x.ledger.record(Transition(work.id, now, work.state, BOT.id, BOT.type, from_state=work.state, event=event,
                               verdict="record", rule=STRAYED, reason=f"Told {x.name(who)}: {text}"))
    return []


def _run_text(r: Reaction, f: Fact, t: Target | None, x: _Pass) -> str:
    said = f"{x.name(f.by)}'s run {_task(f)} on {f.issue} ended `{f.run.state}`"
    if "left_something" in r.unless:
        return (f"{said} with nothing from it on the issue since it started, and no run is going on it now. Read what "
                "it left, then start it again or park the issue.")
    err = next((ln.strip() for ln in str(f.run.data.get("error") or "").splitlines() if ln.strip()), "no error text")
    return f"{said}, and no run is going on it now. Start it again or park the issue. Its error: {err}"


def _task(f: Fact) -> str:
    return str(f.run.data.get("job_id") or f.run.id.rsplit("/", 1)[-1])


def host_blocks(row: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> str | None:
    """The request host-session item `row` blocks, or None: the request is released and not on hold; the item is open,
    untaken (core.engine `started`, which a take note counts) and held by no person; it is not parked (metadata
    `parked`, a wait whose end has not come, core.waits `ended_at`, or a start date to come); what its `after` names (its metadata's and its plan item's) is
    closed; and no open item of the request that is not host work comes before it in the plan."""
    data, md = row.data, row.data.get("metadata") or {}
    req = ledger.get(f"board:{data['parent']}") if data.get("parent") else None
    if row.closed is not None or (data.get("route") or {}).get("kind") != "host" or req is None \
            or req.closed is not None:
        return None
    if engine.started(row.id, policy, ledger) or data.get("assignee_type") in ("person", "member"):
        return None
    marks, on = selection.marks_of(policy), waits.ref(row, policy)    # a wait holds while its end has not come
    if md.get(marks["parked"]) or on is not None and waits.ended_at(on, row, policy, ledger, checks.instant(now)) is None or \
            str(data.get("start_date") or md.get(marks["until"]) or "")[:10] > now.date().isoformat():
        return None
    if not intake.released(req, policy, ledger) or engine.held(engine.lineage(req.id, req.data.get("parent"), ledger),
                                                               ledger, policy):
        return None
    key = _key(row).upper()
    mine = next((i for i in plans.items(req) if i.key.upper() == key), None)
    after = {k.upper() for k in ISSUE.findall(checks.after_of(row, policy))} | {k.upper() for k in (mine.after if mine
                                                                                                   else ())}
    if any((r := ledger.get(f"board:{k}")) is None or r.closed is None for k in after):
        return None
    if mine is not None and any(i.order < mine.order and (r := ledger.get(f"board:{i.key}")) is not None and
                                r.closed is None and (r.data.get("route") or {}).get("kind") != "host"
                                for i in plans.items(req)):
        return None                             # earlier work of the request comes first
    return str(data["parent"])


def _host(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`host.blocks`: host-session work (lifecycle.yml `hosts:`) that released work waits on and no session has taken
    (`host_blocks`). Only a person's host session does it, so nothing else moves the request until one takes it; the
    ask went only for host work that blocks released work, never for every host item."""
    for row in x.ledger.rows(kind="request"):
        request = host_blocks(row, x.policy, x.ledger, x.now)
        if request is not None:
            # lifecycle.yml `hosts.how` and `hosts.dismiss`: how to start a session and what `go` does, under Details
            # (the control plane's HOST_ASK_WHY, cp/steps/timeouts.py:565-572)
            how = (x.policy.host_how or "").replace("{key}", _key(row)).replace("{request}", request)
            how = f"{how} Any other reply closes this ask and wakes nobody.".strip() if x.policy.host_dismiss else how
            yield Fact(row, row, f"{row.id}#host_ask", None, data={
                "request": request, "options": [("go", "a session takes it next"),
                                                ("hold", "it waits until someone says otherwise")],
                "if_no": f"{request} waits for a session.",
                "why": f"Only a person's host session does it, so nothing else moves {request} until one takes it. "
                       "(lifecycle.yml hosts.ask)", **({"details": how} if how else {})})


def _steps(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`step.blocks`: an open step whose filer marked what waits on it (board metadata `blocks`, the `step` tool's:
    issue keys, or `live` when the running system needs it), not put off by its person's Not now (core.steps `later`).
    The owner's rule (2026-11-14): a step the live system needs before it can run again is an ask to him at once, like
    host work that blocks released work. It mirrors the control plane's ask for host work that blocks
    (policy/lifecycle.yml:585 `host_blocks`, cp/steps/needs_you.py:526 `blocks`); there a step was an ask child
    already, so asking at once had no rule of its own, and here it is new (STK-3494: a step the watch needed sat where
    the owner never saw it). The ask offers the step's own reply word and `failed`. A step that waits for an `after`
    or a day (core.steps `waiting`) is asked on once it is offered (STK-5655)."""
    off = steps.later(x.ledger, x.now)
    for row in x.ledger.rows(kind="step"):
        blocks, key = str(row.data.get("blocks") or "").strip(), _key(row)
        if row.closed is not None or not blocks or key in off or \
                steps.waiting(row, x.policy, x.ledger, checks.instant(x.now)) is not None:
            continue
        keys = ISSUE.findall(blocks)
        waits = "the running system needs it" if blocks.lower() == "live" else \
            f"{', '.join(keys)} {'waits' if len(keys) == 1 else 'wait'} on it"
        reply = str(row.data.get("reply") or "done")
        yield Fact(row, row, f"{row.id}#step_ask", None, data={
            "waits": waits, "needs": reply, "word": reply,
            "options": [(reply, "it is done, and what waits on it goes on"),
                        ("failed", "it did not work: say what happened")],
            "why": f"Only a person can do it, and {waits}. (lifecycle.yml {r.key})",
            "if_no": "The running system waits for it." if blocks.lower() == "live" else
                     f"{', '.join(keys)} {'waits' if len(keys) == 1 else 'wait'} for it."})


def _host_over(r: Reaction, row: Row, x: _Pass) -> str | None:
    if row.closed is None and not engine.started(row.id, x.policy, x.ledger):
        return None
    how = "closed" if row.closed is not None else "taken by a session"
    return f"{_key(row)} was {how}, so it needs no session now."


def _agents(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`agents.differ`: agents on the board differ from their files as the watch reads the rules now, each file changed
    since the version last pushed to its agent (`_differs`), so a merged change is behind it, never an edit on the board
    alone. Its time is when the watch first read the difference (the pass has no git to know the merge's), and it
    stands, whatever changes meanwhile, until they match: one ask, on a sub-issue of the control issue. The control
    plane's `agents` check (tools/hygiene.py:825-857, 2003-2030, STK-1553) asked the owner once per episode, once a
    merged change 20 minutes old was behind it, and closed the ask at the first clean check. Its second reply is `keep`,
    which is no command, never `hold`: a command said on an ask's issue is carried to the work it asks for (core.engine
    `_for`), here the control issue, where a `hold` is the word that stops every agent getting new work (core.control).
    Either reply leaves the ask open: it closes itself once the agents match."""
    key = x.control_issue or control.at_issue(x.ledger)
    row = x.ledger.get(f"board:{key}") if key else None
    got = _differs(r, x) if row is not None else {}
    if got.get("since"):
        names, one = and_list(got["differ"]), len(got["differ"]) == 1
        yield Fact(row, row, f"{DIFFER}@{got['since']}", datetime.fromisoformat(got["since"]), data={
            "names": names, "one": one, "needs": "done", "word": "done",
            "options": [("done", "you pushed them, and the agents on the board match their files on main"),
                        ("keep", f"{'it keeps its' if one else 'they keep their'} old instructions for now: say why")],
            "why": f"Only a person runs the push, and until then {names} {'runs on its' if one else 'run on their'} "
                   f"old instructions. (lifecycle.yml {r.key})",
            "if_no": f"{names} {'keeps its' if one else 'keep their'} old instructions. This ask closes itself at the "
                     "first pass after the agents on the board match their files.",
            "details": r.details or "On your stack's page, open Agents and press Push to the board on each agent that "
                                    "differs, or run `mand agents push` in your repository."})


def _differs(r: Reaction, x: _Pass) -> dict:
    """`agents.differ`'s reading, once a pass, kept on the ledger (DIFFER): `key`, the files not at the version last
    pushed to their agent (the ledger's `agent` rows); `read`, when the board was read for them; `differ`, those whose
    board copy differs; `since`, when a difference that still stands was first read. The board is read only for a key
    not read before, and while a difference stands, once `after_min` passed since the last read or the ask came due
    after it (the control plane read it only with an episode open or its files changed, hygiene.py:2012)."""
    if x.differs is not None:
        return x.differs
    was = json.loads(x.ledger.marks(DIFFER).get(DIFFER) or "{}")
    last = {str(a.data.get("name") or "").lower(): a.data.get("version")
            for a in sorted(x.ledger.rows(kind="agent"), key=lambda a: a.updated)}
    stale = [d for d in x.policy.agent_files if last.get(d.name.lower()) != d.version]
    key, kept = " ".join(f"{d.name}@{d.version}" for d in stale), was if stale else {}
    since, read = (datetime.fromisoformat(was[k]) if was.get(k) else None for k in ("since", "read"))
    wait = timedelta(minutes=r.after_min)
    if stale and offers(x.board, "agents") and (was.get("key") != key or since is not None and (
            read + wait <= x.now or read < since + wait <= x.now)):
        try:
            live = {a["name"].lower(): a for a in x.board.agents() if a.get("name")}
            listed = x.board.skills()
        except Exception as err:  # noqa: BLE001 - a failed read stops the entry, as `_Pass.agents` does
            raise _Stop(f"agents: {err}") from err
        # `mand agents check`'s comparison; with no git here, the team's skills are the ledger's last skills push
        team = {str(s.data.get("name")) for s in x.ledger.rows(kind="skill") if s.state == "pushed"}
        ours = team | {k["name"] for k in listed or () if (k.get("config") or {}).get("mandately")}
        differ = [d.name for d in stale
                  if d.name.lower() in live and agents.differences(d, live[d.name.lower()], team, ours)[0]]
        kept = {"key": key, "read": x.now.isoformat(), "differ": differ,
                "since": (was.get("since") or x.now.isoformat()) if differ else None}
    if x.board is not None and kept != was:
        x.ledger.set_mark(DIFFER, json.dumps(kept) if kept else None)
    x.differs = kept
    return kept


def _after(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`after.closed`: an open item whose `after` issues have all closed (core.checks `after_of`), so it waits no more
    (cp/afterlift.py). An entry naming the item itself or an issue above it is dropped, since that issue stays open
    while the item is; a key the ledger does not hold keeps the wait (a typo, or an issue the watch has not read yet). A
    date is no dependency: nothing waits on a date (the owner, 2026-11-08), and `mand health` names it. The fact names
    the issues lifted, so an `after` changed later to name others waits, and wakes, anew; the board's `after` stays.
    An open issue whose code is live (core.waits `live_at`) lifts it too, where lifecycle.yml's `waits.holds` rows no
    longer hold the work's `after` (a row of `[after_open, not after_live]`, STK-4129): at the time it went live, under
    the same fact, so its close later wakes nobody again. Work whose `after_kind` mark says `code` (core.waits
    `for_code`) is lifted only by each issue's code live, or the close of one that merged no change (core.waits
    `code_met`), at the latest of those times: before STK-4305 a close lifted it, and an issue closes at its merge
    (STK-4279 was lifted at STK-4278's close, seq 151290, before its code ran).
    Each issue's end is the one rule that ends a wait (core.waits `ended_at`): its close, or its work finished with only
    its quiet time or quiet days left, as dispatch reads it. A wait whose end came is lifted the same way, once its `after` holds nothing, under
    a fact of its own (`_wait_answered`, STK-5723: a wait on a step and a person held STK-5263, STK-5301 and STK-5171
    after the step closed, and nothing woke them), and a wait that names nothing that ends it is said once (STK-6056)."""
    for row in x.ledger.rows(kind="request", open_only=True):
        keys = list(dict.fromkeys(k.upper() for k in ISSUE.findall(checks.after_of(row, x.policy))))
        if row.closed is None and (wait := _wait_answered(row, x)) is not None:
            yield wait
        if row.closed is not None or not keys:
            continue
        lineage = engine.lineage(row.id, row.data.get("parent"), x.ledger)
        up = {rid.removeprefix("board:").upper() for rid in lineage}
        deps, own = tuple(k for k in keys if k not in up), tuple(k for k in keys if k in up)
        rows = [x.ledger.get(f"board:{k}") for k in deps]
        code = waits.for_code(row, x.policy)
        closes = [waits.ended_at(waits.Ref("closed", k), row, x.policy, x.ledger) for k in deps]   # the one rule
        live: tuple[str, ...] = ()
        if deps and None not in rows and (code or None in closes):
            if waits.held(row, x.policy, x.ledger, checks.instant(x.now), ("after",)) is not None:
                continue
            closes = [waits.ended_at(waits.Ref("live" if code else "closed", k), row, x.policy, x.ledger) or
                      (None if code else waits.live_at(k, x.ledger)) for k in deps]
            live = tuple(k for k, c in zip(deps, rows) if (waits.merged(k, x.ledger) if code else c.closed is None))
        if deps and None not in closes and not _reply_woke([k for k, c in zip(deps, closes) if c == max(closes)],
                                                           row, x.ledger):
            yield Fact(row, row, f"after:{_key(row)}:{','.join(deps)}", max(closes),
                       data={"deps": deps, "own": own, "lineage": lineage, "live": live,
                             "how": "finished" if any(c.closed is None for c in rows) else "closed"})


def _reply_woke(keys: list[str], row: Row, ledger: Ledger) -> bool:
    """Are the issues `keys` (those that closed last of what the work waited for) each the own issue of an agent's ask on
    the work that a person answered, asked by the agent that holds it? That reply woke it (core.asks `woken`, or the
    board's own run on a reply on the work), so the lift that follows wakes nobody again: the `ask` tool puts its ask in
    the work's `after` (core.tools `_ask_posted`, STK-5801), and the reply, the ask's `after` and a wait naming it each
    woke the agent, three wakes for one answer. An ask that closed some other way woke nobody: moved, or its issue
    closed on the board, which answers it as `closed` and wakes nobody (core.asks `closed_on_board`); its close lifts
    the work as any issue's."""
    return bool(keys) and set(keys) <= {str(a.data.get("child") or "").upper() for a in asks.asked(_key(row), ledger)
                                        if a.state == "answered" and a.outcome != "closed" and a.data.get("by")
                                        and row.data.get("assignee")
                                        and a.data.get("asker_id") == str(row.data["assignee"])}


def _wait_answered(row: Row, x: _Pass) -> Fact | None:
    """`_after`'s fact for open work whose wait ended (core.waits `ended_at`, the one rule that ends a wait: its ask
    answered, the issue it names released, closed or merged, its code live), once its `after` holds nothing; or whose
    wait names nothing that ends it (core.waits `ref`), which holds nothing, said once for those words, from when they
    were written (STK-6056): work routed a request, an item or host-session work, as core.waits `replied_on` reads. A
    wait on a day or a time wakes its holder when it comes, as the `note` tool tells the agent who writes it: in a state
    no time limit reads, nothing else woke anyone, and `stuck` named the work instead (STK-5838: STK-5570 at 00:30 on
    2026-12-29). A start date, which is no wait of the mark, still ends with no wake."""
    words = waits.mark(row, x.policy)
    if not words or intake.kind_of(row) not in ("request", "item", "host"):
        return None
    r, data = waits.ref_of(words), {"own": (), "lineage": engine.lineage(row.id, row.data.get("parent"), x.ledger),
                                    "live": (), "wait": words}
    if r is None:
        since = datetime.fromisoformat(row.data[waits.SINCE]) if row.data.get(waits.SINCE) else row.opened
        return Fact(row, row, f"after:{_key(row)}:words:{since.isoformat()}", since, data={**data, "deps": ()})
    at = waits.ended_at(r, row, x.policy, x.ledger, checks.instant(x.now)) if r.on else None
    if at is None or waits.held(row, x.policy, x.ledger, checks.instant(x.now), ("after",)) is not None:
        return None
    return None if _reply_woke([r.on], row, x.ledger) else \
        Fact(row, row, f"after:{_key(row)}:wait:{r.on}", at, data={**data, "deps": (r.on,), "end": r.kind})


ENDED = {"answered": "ask was answered", "released": "release came", "closed": "closed", "merged": "change merged",
         "live": "code is live where it runs", "day": "time came"}   # how a wait's end came (core.waits `ENDS`, or a
#                                                                          day), in `_after`'s words
NO_END = ("names nothing that ends it, so it holds nothing: Mandately ends a wait when what it opens with happens "
          "(answered WX-9, released WX-7, closed WX-7, merged WX-7, live WX-7, or a day)")


def _after_ended(f: Fact) -> str:
    """How the issues an item came after ended: closed, or, for those still open, their fix live where it runs."""
    deps, live = f.data["deps"], f.data.get("live") or ()
    if f.data.get("wait"):
        return f"\"{f.data['wait']}\", which {NO_END}" if not deps else \
            f"{', '.join(deps)}, whose {ENDED.get(f.data.get('end'), 'end came')}, so its wait (\"{f.data['wait']}\") is over"
    if not live:
        return f"{', '.join(deps)}, which {'has' if len(deps) == 1 else 'have'} {f.data.get('how', 'closed')}"
    done = [k for k in deps if k not in live]
    return (f"{', '.join(deps)}: {', '.join(live)} {'has its' if len(live) == 1 else 'have their'} fix merged and live "
            "where it runs" + (f", and {', '.join(done)} closed" if done else ""))


def _after_text(r: Reaction, f: Fact, t: Target | None, x: _Pass) -> str:
    item = "This item" if t is None or t.on == f.issue else f"{f.issue}, under this issue,"
    return f"{item} {'waited on' if f.data.get('wait') else 'came after'} {_after_ended(f)}. It waits on nothing " \
        "now" + (". It is host-session work, so no agent is woken: the session that takes it reads this here."
                 if t is not None and t.kind == "note" else
                 ": pick it up, or write what it waits on now." if f.data.get("wait") else ": pick it up.")


def _after_did(r: Reaction, f: Fact, t: Target | None, moved: str, said: str, x: _Pass,
               before: datetime | None = None) -> str:
    live = f.data.get("live") or ()
    out = (f"{f.issue}'s wait {NO_END}." if not f.data["deps"] else f"{', '.join(f.data['deps'])}'s "
           f"{ENDED.get(f.data.get('end'), 'end came')}, so {f.issue}'s wait on it is over.") if f.data.get("wait") else \
        f"{', '.join(f.data['deps'])} {f.data.get('how', 'closed')}, so {f.issue} waits on nothing." if not live else \
        f"{', '.join(live)} {'is' if len(live) == 1 else 'are'} merged and live, so {f.issue} waits on nothing."
    if f.data["own"]:
        out += f" Its `after` also named {', '.join(f.data['own'])}, its own lineage, which stays open while it is."
    if before is not None:            # the times are the facts' and the record's own (`at`), never in its words
        return out + " The last of them closed before this rule first ran on this ledger: nobody was woken."
    if t.kind == "dispatch":
        return out + " Dispatch gives it to its role's agent."
    if t.kind == "note":
        return out + f" {t.why[0].upper()}{t.why[1:]}: left a note, nobody woken."
    if t.kind == "nobody":
        return out + f" {t.why[0].upper()}{t.why[1:]}: nobody was woken."
    return out + (f" Nobody holds it or an issue above it: woke {t.who}, as the role that dispatches." if t.role is not
                  None else f" Woke {_whom(t, x)}{'' if t.on == f.issue else f' on {t.on}'}.")


def _replied(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`wait.replied`: a person's comment on open work that waits on a person, once per comment (core.intake
    `_replied` records it, as the ledger cannot tell a comment's own transition from an edit's), while the wait still
    stands (core.waits `replied_on`). The control plane woke its Conductor once per such reply, its line kept, the next
    reply waking it again (cp/intake.py:1433 `person_wait_reply`, :731 `person_wait`, STK-1616)."""
    for row in x.ledger.rows(kind="request", open_only=True):
        if row.closed is not None or not waits.mark(row, x.policy):
            continue                                    # no wait: its history is not read
        hist = engine.history(row.id, x.ledger)
        said = [t for t in hist if t.rule == intake.REPLIED]
        words = waits.replied_on(row, x.policy, x.ledger) if said else ""
        for t in said if words else ():
            comment = base_of(t)                        # the comment's own id, in the record's data (core.intake)
            by = next((c.actor for c in hist if c.event == comment), "")      # the comment's own transition: its person
            yield Fact(row, row, f"{comment}#wake.{r.name}", t.at, by, data={"words": words, "comment": comment},
                       carries={REACTION: r.name, **({VIA: t.data[VIA], BASE: comment} if VIA in t.data else {})})


def _unplanned(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`request.unplanned`: a released request nobody planned (core.dispatch `unplanned`). The control plane gave every
    released request to its Conductor to plan, and items reach agents only through a plan (STK-3042 B28)."""
    for req in sorted(x.ledger.rows(kind="request", open_only=True), key=lambda r: (r.opened, r.id)):
        if dispatch.unplanned(req, x.policy, x.ledger, x.control_issue, x.now):
            yield Fact(req, req, f"dispatch:plan:{_key(req)}", None)


def _adoptable(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`request.adoptable`: a released request with no plan whose open sub-issues another system filed, before this
    executor first ran here (FIRST; `now` on a ledger it never ran on): a team's running plan, which the `adopt` row
    records as the request's plan (core.plans `adopt`). Ported from the control plane, whose plan named existing
    children by key (cp/request.py:8 `plan --children STK-a:<lane>`, kept as the `planned` payload, cp/lineage.py:88-99
    `plan_children`, `plan_lanes`) and whose dispatch gave them in plan order (cp/steps/dispatch.py:594 `plans`, :693
    `child`); a released child no plan named went to its lane's agent all the same (:635 `orphans`). Its plan was its
    own ledger's, so it had no adoption: that is new. A sub-issue the `plan` tool marked as its item (core.intake
    `PLAN_MARK`) is Mandately's own plan's, whose comment comes."""
    first = x.ledger.marks(FIRST).get(FIRST)
    before = datetime.fromisoformat(first) if first else x.now
    under: dict[str, list[str]] = {}            # each issue's open sub-issues filed before
    siblings: dict[str, list[str]] = {}         # and all of its sub-issues: an `after` on one of them stays
    requests = []
    for row in reads.peek(x.ledger, "request"):
        requests.append(row)
        parent = str(row.data.get("parent") or "").upper()
        if parent:
            siblings.setdefault(parent, []).append(_key(row).upper())
        if parent and row.closed is None and row.opened < before and not intake.marked(row, parent):
            under.setdefault(parent, []).append(row.id)
    for req in sorted(requests, key=lambda r: (r.opened, r.id)):
        key = _key(req).upper()
        if under.get(key) and dispatch.adoptable(req, x.policy, x.ledger, x.control_issue):
            req = reads.mine(x.ledger, req)
            yield Fact(req, req, f"adopt:{_key(req)}", None, data={"children": under[key], "under": siblings[key]})


def _found(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`finding.open` (heals.yml, core.heals): each finding row the watch keeps (core.health `keep`) of a kind the row
    reads that stands now, `open` or `verifying` from its `verify_at` on (`heals.due`), at the time its spell began,
    one fact per spell and row (`_on`). A product alert's finding is Ops' (`owner: ops`, core.health OPS): no heal
    reads it."""
    for row in x.ledger.rows(kind="finding", open_only=True):
        kind, since = str(row.data.get("kind") or ""), str(row.data.get("since") or "")
        if row.closed is not None or kind not in r.kinds or not since or not heals.due(row, x.now) or \
                row.data.get("owner") == "ops":
            continue
        yield _on(row, x, f"{row.id}@{since}#heal.{r.name}", datetime.fromisoformat(since), r)


def _escalated(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`finding.escalated` (core.heals `escalate`): each finding row the row `r.of_heal` escalated in its spell, still
    `escalated`, whose roles to wake name `r.wake`, at the time it went on: one fact per spell and role (`_on`), and
    one more core.heals UNSORTED after that role's wake while no sort was recorded on it since (core.heals
    `unsorted`)."""
    for row in x.ledger.rows(kind="finding", open_only=True):
        e = row.data.get("escalated") or {}
        if row.closed is not None or row.state != "escalated" or e.get("by") != r.of_heal or \
                r.wake not in (e.get("roles") or ()) or str(row.data.get("kind") or "") not in r.kinds:
            continue
        fact = _on(row, x, f"{row.id}@{row.data.get('since')}#to.{r.name}", datetime.fromisoformat(e["at"]), r)
        yield fact
        if (again := heals.unsorted(row, r.wake)) is not None:      # no sort since its wake: once more (STK-5255)
            yield replace(fact, event=f"{fact.event}.unsorted", at=again,
                          data={**fact.data, "unsorted": row.data["escalated"]["woke_at"][r.wake]})


def _on(row: Row, x: _Pass, event: str, at: datetime | None, r: Reaction | None = None) -> Fact:
    """The fact a heal row reads on the finding row `row`. Its work is the issue the finding is about
    (`heals.work_of`), else the control issue, where a wake about a finding with no issue goes, else the finding's own
    row, which reaches nobody."""
    subject = str(row.data.get("subject") or "")
    found = x.ledger.get(subject) if subject else None
    issue = heals.work_of(found, x.ledger)
    work = issue or (x.ledger.get(f"board:{x.control_issue}") if x.control_issue else None)
    return Fact(row, work or row, event, at, data={"finding": str(row.data.get("kind") or ""), "subject": subject,
                                                   "row": found, "issue": issue, "facts": row.data.get("facts") or {},
                                                   **({} if work else {"nowhere": "the finding names no issue, and the "
                                                                                  "watch reads no control issue"})},
                carries={REACTION: r.name} if r is not None else {})


def acting(row: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> Reaction | None:
    """The heals.yml row that acts on the open finding row `row`: the first of its kind's own rows that reads it, else
    the row that reads what no other row reads (core.policy `_others`); None when none does. Overview's Next says it
    (STK-5240: a `machine_held` card said its own row's line while that row's `held in [...]` left it out)."""
    x, kind = reading(policy, ledger, now), str(row.data.get("kind") or "")
    f = _on(row, x, "", None)
    return next((h for h in sorted(policy.heals, key=catches) if kind in h.kinds and row_reads(h, f, x)), None)


def _entered(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`state.entered`: a row of `kinds` entered one of `states`. The fact is its current spell there (core.timeouts
    `entering` and `spell`: a spell begins at the entry and again when a wait that held it lifts), so work that leaves
    and comes back reacts again, unless a limit counts over the work (`counted`); while a hold its state names stands
    (`timeout.held`), nothing; only work of the routes the row names, and never an ask's own issue (core.timeouts
    `reads`). The control plane woke its Conductor
    once per built version within 60 minutes (cp/steps/dispatch.py:845-870, `WAKE_WINDOW` :116), and stalled to it at
    its states' limits (policy/lifecycle.yml:518-527). On `kinds: [ask]`, an ask row's spell `open`: the control plane
    reminded an ask open a day (:587 `nudge`)."""
    for kind in r.kinds:
        for peeked in reads.peek(x.ledger, kind):     # only a row in one of its states is copied (STK-4782)
            if not ((peeked.closed is None or kind == "land") and peeked.state in r.states):
                continue
            row = reads.mine(x.ledger, peeked)
            read = timeouts.reads(row, r.routes, x.policy, r.held, r.held_only)
            entered = timeouts.entering(row, x.ledger) if read else None
            if entered is None:
                continue
            spell, since, holding, _ = timeouts.spell(row, entered, x.ledger)
            work, nowhere = _issue_row(row, x)
            at = _held_since(r, row, since)
            if holding is None:                         # its acts' event: the spell's, or the work's (`counted`)
                yield Fact(row, work, counted(r, row.id, spell), at, "" if r.after_min else entered.actor,
                           data={"lifted": since != entered.at, **({"only": list(r.held_only)} if at != since else {}),
                                 **nowhere}, carries={REACTION: r.name})


def _held_since(r: Reaction, row: Row, since: datetime) -> datetime:
    """When a limit's spell counts from: its start (`since`), or for a limit that reads `held only [...]` the later
    time at which what holds the merged work's close last changed (core.timeouts `HELD_AT`, which core.closing
    writes), so that `exit_check` alone counts from when the quiet time beside it ended, not from the merge
    (STK-4564). It is no new spell: a limit that acted in it acts no more there. The control plane's merged stall
    counted from the state's entry (policy/lifecycle.yml:564) and had no exit rows to wait out (STK-3605): counting
    from the change is new."""
    at = row.data.get(timeouts.HELD_AT) if r.held_only else None
    return max(since, datetime.fromisoformat(at)) if at else since


def _entry_events(work: Row, state: str, policy: PolicySet, ledger: Ledger) -> list[tuple[Reaction, str]]:
    """The rows that wake someone as work like `work` enters `state` (`state.entered` with a `wake`, never a state's
    limit), each with the event its act records in the work's current spell there (`_entered`); none while the work is
    in another state or a hold stands on its spell."""
    rows = [r for r in policy.reactions if r.on == "state.entered" and r.wake and not r.limit and work.kind in r.kinds
            and state in r.states and timeouts.reads(work, r.routes, policy, r.held, r.held_only)]
    entered = timeouts.entering(work, ledger) if rows and work.state == state else None
    if entered is None:
        return []
    spell, _, holding, _ = timeouts.spell(work, entered, ledger)
    return [] if holding is not None else [(r, f"{work.id}#{r.name}@{spell}") for r in rows]


def _acts(work: Row, event: str, ledger: Ledger) -> list[Transition]:
    return [t for t in ledger.transitions(work.id) if t.rule == RULES["state.entered"] and act_of(t, event)]


def entry_woke(work: Row, state: str, sha: str, policy: PolicySet, ledger: Ledger) -> bool:
    """Did a row that wakes on entering the review state `state` wake someone on `work` in its spell there about the
    head commit `sha`? Then the merge check's request for that head asks nobody again (core.watch `_request_review`):
    one wake per head per step (STK-3590). The wake named the head when its record names the commit (`named`); one that
    named no commit (no head was known when it fired, as when a builder's hand-in names them) stands for every head. A
    record that woke someone opens with "Woke" (`_did`), as core.timeouts `woke` reads it."""
    return any(t.reason.startswith("Woke ") and (sha.lower() in t.reason or not FULL_SHA.search(t.reason))
               for _, event in _entry_events(work, state, policy, ledger) for t in _acts(work, event, ledger))


def asked_at_entry(work: Row, state: str, ref: str, sha: str, who: str, policy: PolicySet, ledger: Ledger,
                   now: datetime) -> None:
    """The merge check's request asked `who` to review `ref` at `sha` while `work` is in the review state `state`
    (core.watch `_request_review`): each row that wakes on entering `state` and has not acted in this spell records its
    act as done, so it wakes nobody again (STK-3590)."""
    for r, event in _entry_events(work, state, policy, ledger):
        if not _acts(work, event, ledger):
            ledger.record(Transition(work.id, now, work.state, BOT.id, BOT.type, from_state=work.state, event=event,
                                     verdict="record", rule=RULES["state.entered"],
                                     reason=f"The merge check asked {who} to review {ref} at {sha[:7]}, so "
                                            f"lifecycle.yml {r.key} wakes nobody again in `{state}`.",
                                     data={REACTION: r.name}))


NAMES_ISSUE = {"land": "change", "incident": "incident", "ship": "deploy", "spend": "budget"}   # rows that are no issue


def _issue_row(row: Row, x: _Pass) -> tuple[Row, dict]:
    """The work a fact on `row` acts on: the row itself, but for a row that is no issue (NAMES_ISSUE: a change, an
    incident, a deploy, a budget's month), the issue it names (core.timeouts `issue_of`: its first board ref, a
    budget's ask issue), whose closing ends the fact; with none the ledger holds, the row itself and why nobody is
    reached (`nowhere`, `_target`). An incident state's limit, which loads since STK-4357, woke on the incident's own
    row id, no issue on the board, so nobody was reached: the control plane mentioned its Ops agent on the incident's
    issue at the first resolve (tools/grafana_alerts.py:14-16, STK-1810)."""
    what = NAMES_ISSUE.get(row.kind)
    if what is None:
        return row, {}
    issue = timeouts.issue_of(row)
    work = x.ledger.get(f"board:{issue}") if issue else None
    return (work, {}) if work is not None else (row, {"nowhere": f"the {what} names no issue the ledger holds"})


def waits_why(judged: dict) -> tuple[str | None, str | None]:
    """Why a change waits at its head, and since when, as a `change.waits` row reads it: for a change that passed its
    merge check, the forge's reason when the Integrator kept one (`judged.waits`, core.integrator `_wait`: pending,
    red, behind, ...), else the merge check's own (core.watch `_judged`)."""
    w = judged.get(WAITS) or {}
    return (str(w["why"]), w.get("since")) if judged.get("why") == "passed" and w.get("why") else \
        (judged.get("why"), judged.get("since"))


# The merge check's reasons that a person's word or the Reviewer answers (core.gate `Check.why`, core.integrator
# WORD_WAITS and `review`), and the records that answer one: an ask's answer, a command word, a widened consent, a review
ANSWERED = ("look", "go", "consent", "review")
ANSWERS = ("ask.answered", "command.", "answer.", "consent.", "reviewer.")


def overtaken(row: Row, judged: dict, ledger: Ledger) -> datetime | None:
    """When a word or an answer (ANSWERS) was recorded on change `row`, on its issue or on work above it, or an ask
    there was answered, after the merge check last judged the change (`judged.since`, or `judged.at` when it judged the
    same again since: core.watch `_judged`), while it waits for a reason one answers (ANSWERED); else None. The
    reactions run before the merge check in a pass, and the check runs on a cadence of its own, so until it judges
    again, what the change waits for is unknown: a `change.waits` row wakes nobody on it (STK-4933). On 2026-12-03
    `reactions.look` woke the builder of the product's #1847 at 18:00:11, 50 s after the `ok` (seq 174173), and those of
    its #1828 and of mandately#600 within 5 minutes of theirs: each run could only say the look was answered."""
    if judged.get("why") not in ANSWERED or not judged.get("since"):
        return None
    at = max(datetime.fromisoformat(s) for s in (judged["since"], judged.get("at")) if s)
    ref = next((r for r in row.refs if r.startswith("board:")), None)
    work = ledger.get(ref) if ref else None
    line = [row.id] + (engine.lineage(work.id, work.data.get("parent"), ledger) if work is not None else [])
    said = [t.at for rid in line for t in ledger.transitions(rid, since=at) if t.at > at and t.rule.startswith(ANSWERS)]
    said += [a.closed for a in ledger.rows(kind="ask", since=at) if a.state == "answered" and a.closed is not None
             and a.closed > at and set(line) & set(a.refs)]
    return max(said, default=None)


def leaving(row: Row, judged: dict, work: Row | None, ledger: Ledger) -> bool:
    """Is the head the merge check judged change `row` at (`judged.sha`) one the change is leaving: no longer its head
    (a commit came since, which the check has not judged yet), or the Lander moves it to a newer commit the Reviewer
    passed (core.lander `moves_to`, on its issue `work`)? What the change waits for there is the old head's, so a
    `change.waits` row wakes nobody on it, whatever its holds name. On 2026-12-12 at 09:45 `reactions.look` woke the
    Lander on mandately#803 at `0008e8e` (STK-5469), though the Conductor had passed `115ab1c` at 09:44 and the
    Lander moved the change there at about 09:45; the `passed_newer` hold that kept such a wake for `red` (STK-4278)
    was in no other row. Ported from the control plane's gate, which held a check at a head about to move as pending
    and asked nobody about it (gate/gatekeeper.py:657-670 `update_pending`, :673-678 `hold_for_update`)."""
    return str(row.data.get("head_sha") or judged["sha"]).lower() != str(judged["sha"]).lower() or \
        lander.moves_to(row, work, ledger) is not None


def _change_waits(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`change.waits`: an open change whose merge check has said the same at one head since `since`, for one of the
    reasons the row names (`why`): core.watch keeps the check's head, conclusion and reason on the change's row
    (`data.judged`), anew when one of them changes, and `unjudged` for a head it could not judge; for a change that
    passed, the forge's reason the Integrator keeps there stands in place of `passed` (`waits_why`), so a row reads why
    it has not merged. One fact per head and reason (`<row>#<name>@<sha>:<why>`), and per box check (`waited`), so a
    new head, a new reason or a new box check starts anew; the work is the change's issue (`_issue_row`). None while a
    word or an answer since the check's last judgment waits for it to judge again (`overtaken`), or the change is
    leaving the head it judged (`leaving`). The control plane's land rows (policy/lifecycle.yml :617-632, a rule per
    `why` and `each: head`), fired on the row and said on its issue (cp/steps/timeouts.py:943-972 `fire_land`), which
    held a stall while a request about the issue waited to be recorded, "so the state the stall would judge is about to
    end" (:950-952, :698-704 `judgement_queued`): here, a word not yet judged."""
    for row in x.ledger.rows(kind="land", open_only=True):
        j = row.data.get("judged") or {}
        why, since = waits_why(j)
        if row.closed is not None or why not in r.why or not since or not j.get("sha") or \
                overtaken(row, j, x.ledger) is not None:
            continue
        work, nowhere = _issue_row(row, x)
        if leaving(row, j, work, x.ledger):
            continue
        yield Fact(row, work, waited(row, r, j, why), datetime.fromisoformat(since),
                   data={"judged": j, "why": why, **nowhere}, carries={REACTION: r.name})


def waited(row: Row, r: Reaction, judged: dict, why: str) -> str:
    """The event of row `r`'s act on change `row` waiting for `why` at the head its merge check judged: one per head and
    reason, and for a box check one per check (its key, core.gate `box_part`), so a FAIL after a re-run with a new
    `verify` or `recheck`, or a record run's pass after a FAIL, wakes anew at the same head (STK-5968: STK-5887's second
    FAIL at 00:05Z on 2026-12-17 and its record pass at 02:15Z woke nobody, its wake spent at 23:40Z). Ported from the
    control plane, whose box minter mentioned its Conductor on every FAIL, with no limit per commit
    (tools/boxminter.py:3145-3168)."""
    key = (judged.get("box") or {}).get("key") if why == "box" else None
    return f"{row.id}#{r.name}@{judged.get('sha')}:{why}" + (f":{key}" if key else "")


def _change_text(r: Reaction, f: Fact, t: Target | None, x: _Pass) -> str:
    """What the woken are told of a change that waits, by its reason (`waits_why`): the change, its head, how long, and
    what to do, as the control plane's land stall said them (cp/steps/timeouts.py:508-534 `LAND_STALL_WHY`,
    `land_stall_text`). A review asked again is the merge check's own request once more (core.gate `ReviewRequest`); a
    passed change says why the forge has not merged it, in the forge's words (`FORGE_TEXT`), or, with no reason kept,
    the Integrator's last record on it since, and never asks anyone to merge it: Mandately merges what passed. A record
    run's pass says what its builder does next, as the merge check says it (core.gate `_box_waits`)."""
    from mandately.core.gate import ReviewRequest     # core.gate reads core.engine, which this module's readers share
    j, why, ref, on = f.data["judged"], f.data.get("why") or f.data["judged"]["why"], f.row.id.removeprefix("git:"), \
        f.issue
    sha, minutes = str(j["sha"]), int((x.now - f.at).total_seconds() // 60)
    rule = f"lifecycle.yml {r.key}"
    if why == "review":
        return (f"Asked again: {ref} has waited {minutes} minutes for a review at `{sha[:7]}` ({rule}).\n"
                + ReviewRequest(ref, on, sha, ()).text())
    if why in FORGE_TEXT:
        said = str((j.get(WAITS) or {}).get("detail") or "").rstrip(".")
        what, then = FORGE_TEXT[why]
        return (f"{ref} passed its merge check at `{sha[:7]}` and has not merged: {what} for {minutes} minutes"
                + (f" ({said})" if said else "") + f" ({rule}). {then.format(on=on)}")
    if why == "passed":
        last = [t for t in x.ledger.transitions(f.row.id) if t.rule.startswith("integrator.") and t.at >= f.at]
        said = f" The Integrator's last record on it: {last[-1].reason}" if last else \
            " The Integrator recorded nothing on it since."
        return (f"{ref} passed its merge check at `{sha[:7]}` {minutes} minutes ago and has not merged, and the forge "
                f"gave no reason Mandately reads ({rule}).{said} Say on {on} what holds it.")
    if why == "box" and (j.get("box") or {}).get("record"):
        return (f"{ref}'s box check at `{sha[:7]}` was a record run and passed {minutes} minutes ago ({rule}). Commit "
                f"its recordings on its branch and put `verify` back on {on}: it merges once the check passes at that "
                "head.")
    if why == "unjudged":
        err = f": {j['error']}" if j.get("error") else ""
        return (f"Mandately could not judge {ref} at `{sha[:7]}` for {minutes} minutes{err} ({rule}). That is the "
                f"watch failing, not the work: read its pass lines (`mand health`), and say on {on} if it stands.")
    return (f"{ref} has waited {minutes} minutes at `{sha[:7]}` (its merge check: {why}) ({rule}). Move it on, or "
            f"say on {on} what it waits on.")


# What a change that passed and has not merged is told, by the forge's reason (core.policy FORGE_WAITS): what holds
# it, then what the one woken does. `{on}` is the change's issue. Mandately merges it itself once nothing holds it.
FORGE_TEXT = {
    "pending": ("a required check has not finished",
                "Nobody is woken: Mandately merges it once the check is green. A check that stays queued points at "
                "the runners."),
    "red": ("a required check is red",
            "Fix it on its branch, within the consent of {on}. When it is red on main too, say so on {on}."),
    "conflict": ("it conflicts with its base branch",
                 "Resolve the conflict on its branch, within the consent of {on}. Write no new feature."),
    "behind": ("it is behind its base branch",
               "Mandately brings it up to date, and the new commit needs its own merge check."),
    "rule": ("a rule of its base branch holds it",
             "Find the rule the forge names and resolve it, or ask a person on {on} when it needs their word. Write no "
             "new code."),
    "refused": ("the forge refused the merge",
                "Find what stops the merge and resolve it, or ask a person on {on} when it needs their word. Write no "
                "new code."),
    "held": ("its issue, or one above it, is held or parked",
             "It waits for a `release` there. Nobody is woken."),
    "main_red": ("it is red only where main is red",
                 "It waits for main, and Mandately brings it up to date once main is green."),
    "no_verdict": ("a required check ended with no verdict (a job was cancelled, or stopped at its time limit)",
                   "Its failed jobs ran again once by themselves. If they end with no verdict again, run them again "
                   "or find what cancels them; the change's code is not what failed. Write no new code for it."),
    "land_set": ("it waits to land with its set", "It merges once each change of its set passed."),
    "own": ("it is a person's own change",
            "It is theirs to bring up to date or fix. Nobody is woken."),
    "own_red": ("a required check is red on a person's own change",
                "It is theirs to fix on its branch, or to say on {on} why it stays red. No agent is woken."),
    "no_run": ("no run of its checks started at its head",
               "A new commit on its branch starts them, or a person closes and reopens it."),
}


def _entered_text(r: Reaction, f: Fact, t: Target | None, x: _Pass) -> str:
    """An ask's reminder, in the control plane's words (cp/steps/timeouts.py:1146-1150); a limit's wake: the issue (on a
    row that is no issue, such as an incident, "The incident on <issue>": `_issue_row`), its state, how long, the rule,
    and what it expects, as the control plane's stall said them (`stall_text` :497-506),
    and in a review state each head still waiting there (`named`), as the control plane's re-ask named its land (:621);
    else `<issue> is <state>`, and what its owner does there: a state its lifecycle gives the reviewer is reviewed, and
    a review state is reviewed at each head that waits there (`named`: every change of the issue, by its ref and
    commit), a state a pass moved the work into with the `review` tool, as the merge check's request says (core.gate
    `ReviewRequest`, which then asks nobody again about a head this named: core.watch `_request_review`)."""
    if f.row.kind == "land" and f.row.closed is not None:
        return (f"{f.row.id.removeprefix('git:')}, a change of {f.issue}, was closed without merging (lifecycle.yml "
                f"{r.key}). If {f.issue} still needs it, open a new change or reopen this one; else say on {f.issue} "
                "why it ends here.")
    if f.row.kind == "ask":
        work = f.row.refs[0].removeprefix("board:") if f.row.refs else f.issue
        return (f"Reminder: this ask has had no answer for {said_hours((x.now - f.at).total_seconds() / 3600)} "
                f"({work}, lifecycle.yml {r.key}). Reply on it, or say it no longer applies.")
    if r.after_min:
        only = [f"`{h}`" for h in f.data.get("only") or ()]
        since = f", since only {and_list(only)} held its close," if only else \
            ", since the wait that held it ended," if f.data.get("lifted") else ""
        at = f.data.get("entered") or f.at
        heads = named(f.row, x.policy, x.ledger)
        waits = f" It waits for a review of {_which(heads)}." if heads else ""
        passed = (f.row.data.get(dispatch.PASSED_OVER) or {}).get("why")
        waits += f" Not given out: {passed} ({dispatch.WAITS_RULE})." if passed else ""
        what = NAMES_ISSUE.get(f.row.kind) if f.row.kind != "land" and f.work is not f.row else None
        return (f"{f'The {what} on {f.issue}' if what else f.issue} has been `{f.row.state}` for "
                f"{int((x.now - at).total_seconds() // 60)} minutes{since} "
                f"and has not moved (lifecycle.yml {r.key}). Move it on, ask a person, or park it with the reason. Or "
                f"record what it waits on in your `note`'s `waits_on`, opening with what ends it: "
                f"an ask by its issue, an issue's release, close or merge, or a day.{waits}")
    owner = (timeouts.states(x.policy, f.row.kind).get(f.row.state) or {}).get("owner")
    heads = named(f.row, x.policy, x.ledger)
    one, which = len(heads) == 1, _which(heads)
    passers = sorted({who for _, _, who in heads if who})
    if heads and passers:
        return (f"{f.issue} is {f.row.state}: review {which}, the {'commit' if one else 'commits'} "
                f"{' and '.join(passers)} passed, and give your verdict with Mandately's `review` tool at "
                f"{'that commit' if one else 'each commit'}.")
    return f"{f.issue} is {f.row.state}: " + (f"review {which}." if heads and owner == "reviewer" else
                                             "review it." if owner == "reviewer" else "pick it up.")


def _which(heads: list[tuple[str, str, str]]) -> str:
    return " and ".join(f"{ref + ' at ' if ref else 'it at '}`{sha}`" for ref, sha, _ in heads)


def named(work: Row, policy: PolicySet, ledger: Ledger) -> list[tuple[str, str, str]]:
    """The heads the entry wake of a review state names (STK-3590): (the change, its head commit, who passed it in the
    state before, "" in the first). Each open change of the work's issue whose head waits at the state the work is in
    and has no review there yet (core.engine `waiting`), so an issue with two changes (two repositories, a submodule
    and its parent) names both; with no change known, in a state a pass moved the work into, the latest commit that
    pass named, without a change. The merge check's request for a head the wake named asks nobody again
    (`entry_woke`)."""
    names = [s.state for s in policy.review_states(work.kind)] if work.kind in ("request", "build") else []
    if not work.state or work.state not in names:
        return []
    before = names[names.index(work.state) - 1] if names.index(work.state) else None
    passes = [r for r in work.data.get("reviews") or [] if r.get("word") == review.PASS and before is not None
              and r.get("state") == before]

    def passer(sha: str) -> str:
        return max((r for r in passes if review.at(r["sha"], sha)), key=lambda r: r["at"], default={}).get("name", "")

    changes = engine.waiting(work.id.removeprefix("board:"), policy, ledger)
    if changes:
        return [(ref, sha, passer(sha)) for ref, sha, state, last in changes if state == work.state and last is None]
    last = max(passes, key=lambda r: r["at"], default=None)
    return [("", str(last["sha"]).lower(), last["name"])] if last is not None else []


def _lineage(row: Row, x: _Pass) -> list[str]:
    return engine.lineage(row.id, row.data.get("parent"), x.ledger)


def _lifts(row: Row, x: _Pass, since: datetime | None = None) -> list[Transition]:
    """The words that lifted a hold on the row or above it (core.engine `hold_word`, not a `hold`), at or after
    `since`, oldest first."""
    return sorted((t for rid in _lineage(row, x) for t in engine.history(rid, x.ledger)
                   if engine.hold_word(t, x.policy) and t.rule != engine.HOLD and (since is None or t.at >= since)),
                  key=lambda t: t.at)


def _stands(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`hold.stands`: a `hold` that stands on an open request, said on it (a person's, an agent's or the appetite's,
    core.appetite): the first of its own since the last word that lifted one on it or above it (core.engine `held`),
    so a second `hold` on held work is no new fact, and a hold above it is that issue's own. The control plane's
    hold (tools/release_guard.py:1498 `hold`, cp/intake.py:1855, once per hold flag); one per hold, by its event. A
    `hold` given as the reply to an ask for a `go` or a `ship` holds that merge or that deploy alone (core.engine
    `bound`, STK-5335), so it stops no tree: `held` passes it by, and so does `own` where a hold above the request
    stands."""
    for row in x.ledger.rows(kind="request", open_only=True):
        if row.closed is not None or not engine.held(_lineage(row, x), x.ledger, x.policy):
            continue
        lifted, mine = _lifts(row, x), engine.history(row.id, x.ledger)
        bound = engine.bound(mine)
        own = [t for t in mine if t.rule == engine.HOLD and t.verdict != "refuse" and t.event not in bound
               and (not lifted or t.at >= lifted[-1].at)]
        if own:
            h = min(own, key=lambda t: t.at)
            yield Fact(row, row, f"{row.id}#{r.name}@{h.event}", h.at, data={"hold": h}, carries={REACTION: r.name})


def _lifted(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`hold.lifted`: the hold whose stop is kept on an open request's row (TREE) was lifted by a later word that lifts
    a hold, on it or above it (lifecycle.yml `hold.lifted_by`, or the appetite's own lift): the control plane's
    `unhold` on a `release` or `appetite` (cp/intake.py:1184, :1852, tools/release_guard.py:1538). A stop kept for a
    `hold` given as the reply to an ask for a `go` or a `ship` (one stopped before its ask was read, or before
    STK-5335) is restored too by the word that ask asked, once no other hold stands (core.engine `answers`). Once per
    hold; a stop the board refused part way (`pending`) is restored as far as it went."""
    for row in x.ledger.rows(kind="request", open_only=True):
        tree = row.data.get(TREE) or {}
        if row.closed is not None or not tree.get("hold") or tree.get("restored"):
            continue
        lift = next(iter(_lifts(row, x, datetime.fromisoformat(tree["at"]))), None)
        if lift is None and not engine.held(_lineage(row, x), x.ledger, x.policy):
            lift = engine.answers(engine.history(row.id, x.ledger), x.policy).get(tree["hold"])
        if lift is not None:
            yield Fact(row, row, f"{row.id}#{r.name}@{tree['hold']}", lift.at, data={"tree": tree, "lift": lift},
                       carries={REACTION: r.name})


def _backlog(policy: PolicySet, kind: str) -> tuple[str | None, str | None]:
    """The state the board's backlog means for work of `kind`, and its board status."""
    state = (policy.build_status if kind == "build" and policy.build_status else policy.board_status).get("backlog")
    return state, timeouts.status_of(policy, kind, state) if state else None


def _why(h: Transition, x: _Pass) -> str:
    """Why the tree is held, in the control plane's words: `<who>'s hold`, or the appetite's reason."""
    return "appetite: " + h.reason.split(": ", 1)[0].removeprefix("Held at ") \
        if h.data.get(engine.HELD_BY) == appetite.HOLDER else \
        f"{_plain(x.policy.person(h.actor), x, 'a person')}'s hold"


def _stop(r: Reaction, f: Fact, event: str, x: _Pass, res: Result) -> None:
    """`stop: tree` (tools/release_guard.py:1498-1535 `hold`): ask the board to cancel every run not ended on the
    request and its open sub-issues (core.control `runs`, the board's `cancel_run`); move each sub-issue in one of
    `moves` to backlog, nobody's, and the request too; keep on its row what moved from where and what was cancelled
    (TREE: `hold`, `at`, `moved` {key: state}, `own`, the state the request itself left, `cancelled`, `refused`); one
    note that says what it asked to stop, never that it stopped. A cancel the board refuses is kept and said, and the
    rest goes on; any other write it refuses stops here, keeping what it did as pending (no record), and the next pass
    goes on from there. What an earlier hold moved and its release never restored is kept too, its `own` among it, and
    so is each run it cancelled that has not started again (`again`), marked `earlier`, so this hold's release starts
    it."""
    h, row, key = f.data["hold"], f.work, f.issue
    was = row.data.get(TREE) or {}
    mine = was if was.get("hold") == h.event else {}
    moved = dict(was.get("moved") or {}) if was and not was.get("restored") else {}
    kids = {k: c for k in x.open_under(row) if (c := x.ledger.get(f"board:{k}")) is not None}
    moved.update({k: c.state for k, c in kids.items() if c.state in r.moves})
    cancelled = list(mine.get("cancelled") or [{**c, "earlier": True} for c in was.get("cancelled") or ()
                                               if not c.get("again")])
    refused = dict(mine.get("refused") or {})
    state, status = _backlog(x.policy, row.kind)
    own = mine.get("own") or (was.get("own") if was and not was.get("restored") else None) or \
        (row.state if row.state != state else None)
    keep = {"hold": h.event, "by": h.actor, "at": h.at.isoformat(), "moved": moved, "cancelled": cancelled,
            "refused": refused, **({"own": own} if own else {})}

    def pending() -> None:
        row.data[TREE] = {**keep, "pending": True}
        x.ledger.put(row)

    tree = {key.upper(), *(k.upper() for k in kids)}
    try:
        going = [q for q in control.runs(x.board, running=True) if str(q.get("ref") or "").upper() in tree]
    except Exception as err:  # noqa: BLE001 - a failed read: tried again on the next pass
        res.failed.setdefault(r.on, []).append(f"{key}: its runs were not read: {err}")
        return
    for q in going if offers(x.board, "runs") else ():
        run, ref, who = str(q.get("id") or ""), str(q.get("ref") or ""), str(q.get("agent") or "")
        try:
            x.board.cancel_run(ref, run)
        except NotImplementedError:
            raise _Stop from None
        except Exception as err:  # noqa: BLE001 - kept and said: the rest goes on
            refused[run] = {"ref": ref, "agent": who, "answer": str(err)}
            continue
        refused.pop(run, None)
        cancelled[:] = [c for c in cancelled if c["id"] != run] + [{"id": run, "ref": ref, "agent": who}]
        pending()                                       # a board write went through: what it did is kept
    mv = x.board.move_issue if offers(x.board, "issues") else None
    for k, c in sorted(kids.items()) if mv is not None else ():
        state, status = _backlog(x.policy, c.kind)
        if c.state in r.moves and status is not None:
            if _write(lambda: mv(k, status, unassign=True), f"{k}: the move to `{status}`", r.on, res) is FAILED:
                return
            pending()
    if mv is not None and status is not None and (row.state != state or row.data.get("assignee")):
        if _write(lambda: mv(key, status, unassign=True), f"{key}: the move to `{status}`", r.on, res) is FAILED:
            return
        pending()
    names = [x.name(c["agent"]) if c["agent"] else "a run" for c in cancelled if not c.get("earlier")]
    ran = f"cancel asked for {len(names)} run(s) ({', '.join(names)})" if names else "no run was active"
    no = [f"{x.name(v['agent']) if v['agent'] else 'a run'}'s run {k} on {v['ref']}: {v['answer']}"
          for k, v in refused.items()]
    word = next(iter(lifts_hold(x.policy)), "release")
    note = (f"Held ({_why(h, x)}): {ran}, back to backlog. `{word}` resumes it."
            + (f" Your board refused to cancel {'; '.join(no)}." if no else ""))
    if _write(lambda: x.board.comment(key, note), f"{key}: the note", r.on, res) is FAILED:
        return
    row.data[TREE] = keep
    x.ledger.put(row)
    res.done[r.on] = res.done.get(r.on, 0) + 1
    out = ", ".join(f"{k} (from `{v}`)" for k, v in sorted(moved.items())) or "no sub-issue"
    _record(f, event, RULES[r.on], f"Stopped {key}'s tree ({_why(h, x)}): {ran}"
            + (f", and the board refused {len(no)}" if no else "") + f"; {out} and {key} in backlog, nobody's.", x)


def _restore(r: Reaction, f: Fact, x: _Pass, res: Result):
    """`restore: tree` (tools/release_guard.py:1538-1560 `unhold`): each sub-issue the stop moved that is still in
    backlog goes back to its state's board status, nobody's, so no run starts from the move; one a person moved since
    stays where they put it. The request itself goes back to the state it left (`own`) the same way: the control
    plane's hold was a flag on the request's row and never moved its state (tools/release_guard.py:1501-1510
    `led.flag`), so its clocks ran again once the flag lifted; here the row follows the board, and a request left in
    backlog read as waiting for a `release` that had come (STK-3669, STK-3670, STK-4538, 2026-12-06). The runs the
    stop cancelled start again on their own (`again`, STK-4262: the control plane's release left them to the
    Conductor). What ran on the tree since the hold is read from the board (`_ran`), never assumed: the Conductor,
    woken once with both, decides on the rest. FAILED when the board refused a move (tried again next pass)."""
    tree, back = f.data["tree"], []
    mv = x.board.move_issue if offers(x.board, "issues") else None
    for k, state in sorted((tree.get("moved") or {}).items()):
        c = x.ledger.get(f"board:{k}")
        status = timeouts.status_of(x.policy, c.kind, state) if c is not None else None
        if c is None or c.closed is not None or c.state != _backlog(x.policy, c.kind)[0] or status is None or \
                mv is None:
            continue
        if _write(lambda: mv(k, status), f"{k}: the move back to `{status}`", r.on, res) is FAILED:
            return FAILED
        back.append(f"{k} to `{status}`")
    own, row = tree.get("own"), x.ledger.get(f.work.id)
    status = timeouts.status_of(x.policy, row.kind, own) if own and row is not None else None
    if status is not None and mv is not None and row.closed is None and row.state == _backlog(x.policy, row.kind)[0]:
        if _write(lambda: mv(f.issue, status), f"{f.issue}: the move back to `{status}`", r.on, res) is FAILED:
            return FAILED
        back.append(f"{f.issue} to `{status}`")
    keys = {f.issue, *(tree.get("moved") or {}), *(c["ref"] for c in tree.get("cancelled") or ()),
            *x.open_under(f.work)}
    f.data.update(restored=back, ran=_ran(x, sorted(keys), datetime.fromisoformat(tree["at"])))
    return back


def _ran(x: _Pass, keys: list[str], at: datetime) -> str:
    """What the release tells about the runs on the tree since the hold at `at`, read from the board's
    `runs_since(..., ended=True)`: the control plane's `runs_since_hold` (tools/release_guard.py:1561-1596, STK-1964,
    STK-2789: a cancel asked is no run stopped; whole seconds, as the board stamps a run's end), each case said, and
    that the runs the hold cancelled start again (`again`)."""
    since = at.replace(microsecond=0)
    try:
        rows = [(k, q) for k in keys for q in x.board.runs_since(k, since, ended=True)] \
            if offers(x.board, "runs") else None
    except Exception:  # noqa: BLE001 - unread: no claim either way
        rows = None
    if rows is None:
        return ("Read the issue's runs before any new `plan`: whether the hold stopped them is unknown here. Mandately "
                f"starts each run it cancelled again, {AGAIN_UNLESS}.")

    def when(v):
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).replace(microsecond=0) if v else None

    def who(k, q, more=""):
        return f"{k} ({x.name(q['agent']) if q.get('agent') else 'a run'}{more})"

    after = [(k, q) for k, q in rows if q["state"] == "live" or (q.get("ended") and when(q["ended"]) >= since)]
    live = [who(k, q) for k, q in after if q["state"] == "live"]
    ended = [who(k, q, (", started before the hold" if (when(q.get("started")) or since) < since else "")
                 + f", `{q['state']}`") for k, q in after if q["state"] in ("ok", "failed")]
    gone = [who(k, q) for k, q in after if q["state"] == "cancelled"]
    said = (live and f"Still running, the hold did not stop it: {', '.join(live)}. Let it end; a new `plan` now starts "
                     "a second run.",
            ended and f"Finished after the hold, so not cancelled: {', '.join(ended)}. Its result is on the issue: read "
                      "it before any new `plan`.",
            gone and f"The hold cancelled {', '.join(gone)}: Mandately starts each run again, {AGAIN_UNLESS}.")
    return " ".join(filter(None, said)) or "The hold cancelled no run: continue from where the work stands."


AGAIN_UNLESS = "unless its issue closed, a person took or moved it, or its agent ran there since"   # `again`


def again(board, policy: PolicySet, ledger: Ledger, now: datetime, levers=None) -> control.Runs:
    """Start each run a hold's stop cancelled (TREE `cancelled`) again, once its release restored the tree (`restored`),
    through the board's `rerun`: the same agent for the same trigger, as a run a usage limit stopped (core.seats) and
    one a control `stop` or `pause` cancelled (core.control `cancel_runs`) start again, by their one rule (core.control
    `again`), with a run of its agent the board queued there counted as newer. Never a run that went on through the
    hold and ended its own way (its run row not `cancelled`), one still running waits for its end, and one on an issue
    a person now holds, or that is not back in the state the stop moved it from, stays as it is: what a person did
    during the hold stands, as the restore leaves it (`_restore`). A run started again takes no slot first: it held
    its agent's before the hold, as a run a usage limit stopped (core.seats). A release more than `seats.STALE` ago
    starts nothing (a tree restored before this rule, or a baseline that replays an old hold). Each is settled
    once, started or not (`again` on its entry: when, or `not: <why>`), with one `hold.rerun` record on the held
    issue's row. A write the board refused is tried again on the next pass; a board without `runs` is left as it is.

    Why (STK-4262): from 2026-11-15 to 11-25, 15 holds cancelled 60 runs and nothing started one again. The Conductor
    re-mentioned 17 by hand within 5 minutes; 33 waited longer, 3,446 minutes in all, 5 until the next hold, and on
    11-25 the conflict fixes of mandately#495, #497 and #514 waited 110 minutes for a session. The control plane's
    release started no run and left it to the Conductor (tools/release_guard.py:1538-1560 `unhold`); its rule for a
    run started again is the usage limit's (`rerun_due`, :578-592), applied here to a hold. It replaces STK-3863's
    hand-back through dispatch, which covered only an item dispatch gave and never fired on the stack."""
    out = control.Runs()
    restored = [reads.mine(ledger, r) for r in reads.peek(ledger, "request") if (r.data.get(TREE) or {}).get("restored")]
    todo = [(row, row.data[TREE], c) for row in restored for c in row.data[TREE].get("cancelled") or ()
            if not c.get("again")]
    if not todo or not offers(board, "runs"):
        return out
    try:
        queued = {(str(q.get("ref") or "").upper(), str(q.get("agent") or "")) for q in control.runs(board)}
    except Exception as err:  # noqa: BLE001 - a failed read: tried again on the next pass
        out.failed.append(f"The runs your board queued were not read: {str(err).rstrip('.')}")
        return out
    lv = levers or control.levers(control.at_issue(ledger), ledger)
    for row, tree, c in todo:
        ref, run, agent = (str(c.get(k) or "") for k in ("ref", "id", "agent"))
        ran, issue = ledger.get(f"board:{ref}/runs/{run}"), ledger.get(f"board:{ref}")
        if ran is not None and ran.closed is None:
            continue                        # the cancel it asked has not ended it yet
        end = (ran.data.get("outcome") or ran.outcome) if ran is not None else "cancelled"
        was = next((v for k, v in (tree.get("moved") or {}).items() if str(k).upper() == ref.upper()), None)
        mine = issue is not None and issue.closed is None   # open: what a person did to it during the hold stands
        go, never = (False, "its hold lifted over a day ago") if \
            now - datetime.fromisoformat(tree["restored"]) > seats.STALE else \
            (False, f"it went on through the hold and ended `{end}`") if end != "cancelled" else \
            (False, "a person holds its issue") if mine and issue.data.get("assignee_type") in ("person", "member") \
            else (False, f"its issue moved to `{issue.state}` during the hold") if mine and was and \
            issue.state not in (was, _backlog(policy, issue.kind)[0]) else \
            (False, "a run of its agent is queued there") if (ref.upper(), agent) in queued else \
            control.again(ref, agent, datetime.fromisoformat(tree["at"]), policy, ledger, lv)
        if go:
            try:
                board.rerun(ref, run)
            except NotImplementedError:
                return out
            except Exception as err:  # noqa: BLE001 - a write the board refused is tried again next pass
                out.failed.append(f"The run {run} on {ref} was not started again after its hold: {str(err).rstrip('.')}")
                continue
            out.rerun += 1
        elif never is None:
            continue                        # something holds it: it starts once that lifts
        c["again"] = now.isoformat() if go else f"not: {never}"
        ledger.put(row)
        key = row.id.removeprefix("board:")
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"hold:rerun:{ref}/{run}@{tree['hold']}", verdict="record", rule=AGAIN,
                                 reason=f"Started the run {run} on {ref} again after {key}'s hold." if go else
                                 f"The run {run} on {ref} does not run again after {key}'s hold: {never}."))
    return out


# --- a train's facts (core.trains, STK-4960) -------------------------------------------------------------------------
def _train(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`train.<kind>` (core.trains KINDS): each fact the Shipper recorded about a place of a train or of a departure
    that waits for its pass, on the train's record, at its time and acted on at the place's train issue (one the ledger
    does not hold is passed by), once for each row. A person's word (`repin`, `ship`) never wakes that person. The
    control plane's ship timers were rows of this kind (its policy/lifecycle.yml:574-577)."""
    kind = r.on.removeprefix("train.")
    for rec in x.ledger.rows(kind="train"):
        for t in trains.facts(rec, x.ledger):
            work = x.ledger.get(f"board:{t.data.get('issue')}") if t.data.get("fact") == kind else None
            if work is not None:
                yield _train_fact(r, x, rec, work, t.event, t.at, str(t.data.get("by") or ""), dict(t.data),
                                  t.reason)


def _fixed(r: Reaction, x: _Pass) -> Iterator[Fact]:
    """`train.fixed`: a place of an open train (or of a departure that waits) whose release candidate FAILED, with no
    pass or `repin` there since, and a fix merged after the FAIL: an issue whose metadata `fixes_main` (core.mainline
    FIXES) names the place's repository, by its full or short name, with a change merged since (its land row, core.plans
    `merged_at`). At the fix's merge, once for each FAIL. On 2026-12-04 STK-4907's fix merged at 21:41 and the web train
    STK-4901 waited on its failed pin, asked of nobody, until its owner said `repin` at 22:04; draft mandately#646 asked
    for the `repin` in the Shipper's code (`_fixed`), which this fact and the default pack's `repin` row replace. The
    control plane took a `repin` only when said (its tools/shipper.py:601-657): asking for one is new."""
    merged = {x.policy.change_state("pr.merged"), x.policy.change_state("push.main")} - {None}
    for rec in x.ledger.rows(kind="train", open_only=True):
        if rec.closed is not None:
            continue
        last: dict[str, Transition] = {}
        for t in trains.facts(rec, x.ledger):
            if t.data.get("fact") in ("passed", "failed", "repin"):
                last[t.data["place"]] = t
        for place, t in last.items():
            work = x.ledger.get(f"board:{t.data.get('issue')}")
            if t.data["fact"] != "failed" or work is None:
                continue
            repo = str(t.data.get("repo") or place.split(" (", 1)[0])
            fix = _fix_for({repo, repo.rsplit("/", 1)[-1]}, t.at, merged, x)
            if fix is not None:
                key, at = fix
                yield _train_fact(r, x, rec, work, f"{t.event}:fixed", at, "", {**t.data, "fix": key},
                                  f"The release candidate of {place} at {str(t.data.get('sha') or '')[:7]} FAILED its "
                                  f"box check, and its fix {key} has merged since.")


def _fix_for(names: set[str], since: datetime, merged: set[str], x: _Pass) -> tuple[str, datetime] | None:
    """The first change merged after `since` whose issue's metadata `fixes_main` names one of `names`: (its issue, when
    it merged); None."""
    found = []
    for land in x.ledger.rows(kind="land", since=since):
        issue = x.ledger.get(f"board:{str(land.data.get('issue') or '').upper()}") if land.state in merged else None
        named = str(((issue.data.get("metadata") or {}) if issue is not None else {}).get(mainline.FIXES) or "")
        at = plans.merged_at(land, merged, x.ledger) if set(named.replace(",", " ").split()) & names else None
        if at is not None and at > since:
            found.append((at, str(land.data.get("issue")).upper()))
    return (min(found)[1], min(found)[0]) if found else None


def _train_fact(r: Reaction, x: _Pass, rec: Row, work: Row, event: str, at: datetime, by: str, data: dict,
                said: str) -> Fact:
    """A train's fact on its record `rec`, acted on at the train issue `work`, with what a row's ask offers there
    (core.trains ASKS: never `hold` on the control issue, where that word is the lever that stops agents) and whether
    that issue is a train's own, asked on itself (core.shipper `_raise`)."""
    from mandately.core import shipper     # it reads core.policy, which this module reads
    options, recommended, why, if_no = trains.ASKS[data["fact"] if r.on != "train.fixed" else "fixed"]
    key = work.id.removeprefix("board:")
    if key == control.at_issue(x.ledger):
        options = [o for o in options if o[0] != "hold"]
    return Fact(rec, work, f"{event}@{r.name}", at, by,
                data={**data, "said": said, "options": options, "recommended": recommended, "if_no": if_no,
                      "why": f"{why} (lifecycle.yml {r.key})", "on_issue": shipper._ticket(key, x.ledger) is not None},
                carries={REACTION: r.name, TRAIN_FACT: event, "place": data.get("place"), "issue": key})


def _train_over(r: Reaction, row: Row, x: _Pass) -> str | None:
    """Why an open ask a train's row posted on the issue `row` is over: no open train or departure has a fact there any
    more, or, for `train.fixed`, its place no longer waits on its FAIL (re-pinned, passed, held or superseded)."""
    if r.on == "train.fixed":
        holds = any(f.work.id == row.id for f in _fixed(r, x))
    else:
        issue = row.id.removeprefix("board:")
        holds = any(rec.closed is None and any(t.data.get("issue") == issue for t in trains.facts(rec, x.ledger))
                    for rec in x.ledger.rows(kind="train", open_only=True))
    return None if holds else "The train it was about no longer waits on it."


def _restore_text(r: Reaction, f: Fact, t: Target | None, x: _Pass) -> str:
    lift = f.data["lift"]
    by = "its appetite no longer holds it" if lift.rule == engine.LIFT else \
        f"{_plain(x.policy.person(lift.actor), x, 'a person')} said `{lift.rule.split('.', 1)[1]}`"
    what = "restored " + (", ".join(f.data["restored"]) or "nothing (no issue the hold moved is still in backlog)")
    held = _when(datetime.fromisoformat(f.data["tree"]["at"]))
    return f"{f.issue} is released again after its hold (held at {held}; {by}): {what}. {f.data['ran']}"


def _restore_did(r: Reaction, f: Fact, t: Target | None, moved: str, said: str, x: _Pass) -> str:
    out = f"Restored {', '.join(f.data['restored']) or 'nothing'} after {f.issue}'s hold; the runs it cancelled start " \
          "again on their own."
    return out if t is None else f"{out} {_did(r, f, t, LEFT, said, x)}"


def _did(r: Reaction, f: Fact, t: Target | None, moved: str, said: str, x: _Pass) -> str:
    """The record of what a row did: the move, and who it woke and what they were told, or why nobody."""
    if t is None:
        return f"{moved}."
    if t.kind == "nobody":
        why = f"{t.why}, so nobody is woken."
        return f"{moved}; {why}" if r.move else why[0].upper() + why[1:]
    if t.kind == "note" and r.wake == NOTE:
        return f"Posted a note on {t.on}, mentioning nobody: {said}"
    woke = f"woke {_whom(t, x)}: {said}"
    return f"{moved} and {woke}" if r.move and moved != LEFT else woke[0].upper() + woke[1:]


def _whom(t: Target, x: _Pass) -> str:
    """Who a record says a row woke, in words a person reads (STK-3867): an agent by its board name, a role's agent by
    the role's, a person by their people.yml id; never an email address, which reads as the owner, or as its agent or
    a person. The board's own mention keeps `t.who`."""
    return (t.who if t.role is not None else _plain(x.name(t.actor.id), x, "its agent")) if t.kind == "agent" else \
        and_list([_plain(x.policy.person(p), x, "a person") for p in t.who.split(", ") if p])


def _plain(name: str, x: _Pass, other: str) -> str:
    """`name`, or for an email address the owner when people.yml names it so, else `other`; a capital `other` opens a
    sentence, and so does the owner then."""
    owner = "The owner" if other[:1].isupper() else "the owner"
    return name if "@" not in name else owner if name in x.policy.owner else other


def _when(at: datetime) -> str:
    """A time in a line a person reads, as core.timeouts says one: 14:11 UTC on 18 November."""
    return f"{at:%H:%M} UTC on {at.day} {at:%B}"


def _before(what: Callable[[Fact, _Pass], str]):
    return lambda r, f, since, x: f"{what(f, x)} before this rule first ran on this ledger, so it wakes nobody."


@dataclass(frozen=True)
class _Kind:
    """A fact's reader and its words: what the woken or asked are told, the record once it acted, the record of a fact
    from before the executor first ran, and why an open ask of it ended for good (core.asks `closed_with_work` closes
    one whose work closed)."""
    read: Callable
    said: Callable = lambda r, f, t, x: ""
    did: Callable = _did
    before: Callable = lambda r, f, since, x: ""
    over: Callable | None = None
    back: str = "to "           # the move's words in a refusal: "the move back to `in_progress`"
    since: str = "since"        # `run_since`'s words: "a run started on it after the review"
    nobody: Callable | None = None      # the line said on the issue, once, when nobody can be woken (`_one`)
    held: Callable | None = None        # the line said on the issue, once, while a hold keeps the wake (`_say_held`)


FACTS: dict[str, _Kind] = {
    "review.changes": _Kind(_review, lambda r, f, t, x: f.data["said"], back="back to ", since="after the review",
                            before=lambda r, f, since, x: "The review came before this rule first ran on this ledger, "
                                                          "so it sends nothing back.",
                            nobody=lambda r, f, t, x: f"Nobody is woken to make the changes asked for {_asked_at(f)}: "
                                                      f"{t.why}.",
                            held=lambda r, f, why, t, x: f"The changes asked for {_asked_at(f)} wait: {why}. "
                            f"{_whom(t, x) if isinstance(t, Target) and t.kind == 'agent' else 'Its builder'} is woken "
                            "once that lifts."),
    "run.ended": _Kind(_run_ended, _run_text, before=_before(lambda f, x: f"{x.name(f.by)}'s run {_task(f)} ended")),
    "run.committed": _Kind(_committed, lambda r, f, t, x: f"{x.name(f.by)}'s run {_task(f)} on {f.issue} ended "
                           f"`{f.run.state}` with commit `{f.data['sha'][:12]}` on `{f.data['branch']}` in "
                           f"{f.data['repo']}, and no note: review it, or start the run again.",
                           before=_before(lambda f, x: f"{x.name(f.by)}'s run {_task(f)} ended with commit "
                                                       f"`{f.data['sha'][:12]}`")),
    "host.blocks": _Kind(_host, lambda r, f, t, x: f"{f.issue} is host-session work that {f.data['request']} waits on, "
                                                   "and no session has taken it.",
                         lambda r, f, t, moved, said, x: f"Asked {asks.host_person(x.policy, f.issue, x.ledger) or 'the owner'}"
                                                         f" for a host session: {f.data['request']} waits on it.",
                         over=_host_over),
    "step.blocks": _Kind(_steps, lambda r, f, t, x: str(f.row.data.get("what") or f.row.data.get("title") or f.issue),
                         lambda r, f, t, moved, said, x: "Asked " + (
                             (steps.owner(x.policy, f.row) if r.ask == "person" else None) or "the owner")
                         + f" for {f.issue} at once: {f.data['waits']}."),
    "agents.differ": _Kind(_agents, lambda r, f, t, x: "Push the agent files merged on main to the board.",
                           lambda r, f, t, moved, said, x: "Asked the owner to push the agent files merged on main: "
                           f"{f.data['names']} {'differs from its file' if f.data['one'] else 'differ from theirs'} on "
                           "the board.",
                           over=lambda r, row, x: None if _differs(r, x).get("since") else
                           "The agents on the board match their files merged on main, so nothing waits for the push."),
    "after.closed": _Kind(_after, _after_text, _after_did,
                          lambda r, f, since, x: _after_did(r, f, None, LEFT, "", x, since)),
    "request.unplanned": _Kind(_unplanned),
    "request.adoptable": _Kind(_adoptable),
    "wait.replied": _Kind(_replied, lambda r, f, t, x: f"{_plain(x.policy.person(f.by), x, 'A person')} replied on "
                          f"{f.issue}, which waits on {f.data['words']}. Read the reply, then move the work on or "
                          "leave it waiting.",
                          before=_before(lambda f, x: f"{_plain(x.policy.person(f.by), x, 'A person')}'s reply on "
                                                      f"{f.issue} came")),
    "state.entered": _Kind(_entered, _entered_text, since="since it entered",
                           before=_before(lambda f, x: f"{f.issue} entered `{f.row.state}`")),
    "change.waits": _Kind(_change_waits, _change_text, since="since it waited",
                          before=_before(lambda f, x: f"{f.row.id.removeprefix('git:')} waited at "
                                                      f"`{str(f.data['judged']['sha'])[:7]}`")),
    "hold.stands": _Kind(_stands, before=lambda r, f, since, x: f"The `hold` on {f.issue} came before this rule first "
                                                                "ran on this ledger, so it stops nothing."),
    "hold.lifted": _Kind(_lifted, _restore_text, _restore_did,
                         before=lambda r, f, since, x: f"The hold on {f.issue} lifted before this rule first ran on "
                                                       "this ledger, so nothing is restored."),
    "finding.open": _Kind(_found, lambda r, f, t, x: heals.said(r, f),
                          before=lambda r, f, since, x: f"The finding {f.data['finding']} was first seen before this "
                                                        "rule first ran on this ledger, so it heals nothing."),
    "finding.escalated": _Kind(_escalated, lambda r, f, t, x: heals.said_on(r, f, x),
                               before=lambda r, f, since, x: f"The finding {f.data['finding']} went on before this "
                                                             "rule first ran on this ledger, so nobody is woken."),
    **{f: _Kind(_fixed if f == "train.fixed" else _train, lambda r, f, t, x: f.data["said"], over=_train_over,
                before=lambda r, f, since, x: f"{f.data['said']} That came before this rule first ran on this ledger, "
                                              "so it acts on nothing.")
       for f in TRAIN_FACTS},
}
