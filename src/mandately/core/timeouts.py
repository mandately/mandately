# SPDX-License-Identifier: BUSL-1.1
"""Timeouts: work that has waited in a state longer than its `timeout_h` (lifecycle.yml) is late, and the person the
wait is on gets an ask: one per round of the wait, three rounds at most.

A state with `timeout_h` may be a request's (`request.states`), a build's (`build.states`), a change's
(`change.states`), an agent run's (`run.states`), a person's step's (`step.states`), a train's (`ship.states`), a
budget's month (`spend.states`), an incident's (`incident.states`) or a red main's (`main.states`). A row's wait began at the transition that moved it into its
current state: the latest one whose `to_state` is the row's state and whose `from_state` differs. It is late once
more than `timeout_h` hours have passed since then. A wait entered before the team adopted (core.adoption, STK-3285) counts
from the adoption, so a ledger seeded with history asks nobody about a state its watch never chased; a run's end by the
clock (below) does not, and ends a run past its limit at once.

The state's `owner` says whom the wait is on: `owner` (or no `owner` key) the policy's owner; `assignee` the issue's
assignee when that is a person, else the owner (an agent, a squad or nobody); any other word the people who hold that
role (`asks.holders`, the owner always among them). The state's `ask` (`owner` or a people.yml role) names whom its
rounds ask instead, the word the ask names staying the state's `owner`, and its `ask_routes` the work they ask about,
by the route intake gave it (every route without it). A person is asked; an agent is woken, before that, by the
state's `limits` (core.reactions), which count on the same spell, wait behind the same holds and read the routes each
names. An ask's own issue is never read, whatever the rows say (`reads`): it is not work, and its ask has the reminder.

A state's time limits, its rounds here and its `limits`, wait while a hold stands that its `unless` names, from the
executor's one table of holds (core.reactions `HOLDS`, read through `standing`; that module imports this one, and
neither reads the other's names at import time, so the cycle resolves): a pause of the control issue (`paused`: under a
`pause` expedite work goes on, under a `stop` nothing), a `hold` on the work or above it (`on_hold`), an open
sub-issue (`items_open`), and the others. A request's or a build's also waits, whatever its state says, while the work
waits on something else its board issue names (`waits_elsewhere`, lifecycle.yml's `waits.holds` rows as core.waits
reads them, the one reading: an `after` on open work, the pack's `waits_on` or `parked` mark, a start date to come; a
wait those rows answer, such as one on issues that all closed, holds nothing), or on what only Mandately or a person
off the board ends: a repeat request's quiet days (core.repeats `held_quiet`), a trial's contributor once its latest
review asks for changes (core.reactions `_own_wait`). Such work is never
late, so nobody is asked about its time in the state; `mand health` and the Inbox read the same. A `hold` and an open
ask keep their own rules below where the state's `unless` does not name `on_hold`: a `hold` from anyone asked answers
the wait's ask and ends its rounds, and an open ask keeps the work from closing. With the board's writes on, a pass
records once, on the row, when such a hold begins (`timeout.held`, `<the entering event>#held.<n>`, its reason the
hold's in a few words) and when it lifts (`timeout.lifted`, `#lifted.<n>`), each with the entering event in its data
(`entered`): an open timeout ask closes as moved, naming the hold, and from the lift every limit counts again, a new
wait whose key is the lift's event, with rounds of its own (the control plane's `lifted` and `rearmed`,
cp/steps/timeouts.py:1065-1075). A limit with `counts: work` counts its minutes from the lift too, and its `max` over
the work's whole time in the state (core.reactions `counted`, STK-3803).

The first round comes once the wait passes `timeout_h`. A state with `repeat_h` has a second: the same people are asked
again `repeat_h` hours after the first round. One with `escalate_to` too (a role in people.yml, or `owner`) has a third,
`repeat_h` hours after the second, which asks the people who hold that role instead (STK-2969). Each round counts from
when the one before it was recorded, so a pass that runs late moves the next one with it.

The ask goes on the board issue: the request or build itself, the issue a budget's ask was filed on, else the issue
a change, run, step, train or incident refs. Its row id comes from
the wait and the round (`board:<issue>/asks/<the entering event>#timeout`, then `#timeout.2` and `#timeout.3`), and the
late row gets one `timeout.<block>.<state>` transition per round, so a second pass, a restart or a re-read changes
nothing. The ask's row keeps the wait's event beside its key (`timeout.entered`). A row with no issue gets the
transitions alone. Leaving the state and coming back later is a new wait, and starts again at the first round. A new
round's ask closes the one before it (`repeated`, or `withdrawn` if it was never posted), so a wait has one open ask.
The ask closes when the row leaves the state or closes (`withdrawn` if it was never posted, else `moved`), or on a
`hold` from anyone asked in any round of the wait, which also ends its rounds.

An ask offers only what a reply can carry out. A request's, a build's, a change's, a run's, a step's, a train's or an
incident's ask offers its move: the person makes it on the board (a status, a merge, a step's reply, an issue's close,
a train's word). A red main and a budget's month have no such move (`UNMOVED`): only a green run on main moves the one,
and the spend Mandately reads the other. Their ask says so, recommends no reply and offers `hold` alone, kept on its row
as its reply (`mark`), so core.asks `_limit_reply` takes it where the ask was posted, on an ask issue under the control
issue too, where the word is carried nowhere else (core.engine `_change_alone`), and the watch records what it did
(core.watch `_limit_replies`); like a `hold` on the work, it ends the wait's rounds (`_next`). Before (STK-5600,
2026-12-12), a late main red's ask recommended moving the check out of `red`, and the owner's click on it in the Inbox
wrote nothing. The control plane had no ask for a red main: it was an urgent hygiene finding with no reply
(tools/hygiene.py:407 `assess_ci`), and its time limits asked about requests and land changes only
(cp/steps/timeouts.py:537-558).

Work a wake did not move (STK-3605). Where a state's own ask does not read the work (no `timeout_h`, or `ask_routes`
or `ask_held` leave it out) and one of its `limits` does, selection.yml's `stalled` table (core.selection OWN, the
default pack's where the team's lacks it) says whether a person is asked once (`stalled`). Its fact `wake_spent` holds
once the last of those limits has nothing more to do in the spell (`spent_act`: it woke its agent its `max` times, or
recorded that it wakes nobody, the work having entered before it first ran), that limit's `after_min` has passed since
its last act, and no hold of the state stands, nor one the limit's own `unless` names (a run going on an item is no
stall), nor a wait above the work (`waits_above`: the request it is part of may not start, as dispatch reads it, on
an `after`, a park, a day to come, a person's wait or a hold, or the item's own `after` on it); `item` and `request` are
the route intake gave the work. The woken agent's answer is a wait it records (core.tools `note`'s `waits_on`, the
`waits_on` mark, as the doctor's `wait`): on an issue or a day it holds the state (`waits_elsewhere`) until it ends,
when the limit wakes again; one that opens with people of people.yml holds nothing, and they are asked in the owner's
place (`named`). On `ask` the work has a wait of one round from that act, `after_min` long, keyed as a state's wait:
it asks whom the state's `ask` names, else its `owner`, with the state's `ask_replies`, else the request asks' three
(STALLED), so its posting, its replies, its reminder and its close once the work leaves the state are those of the
state's own asks. A reader without the clock reads such a wait once it is asked (`wait`). The control plane had none: its released build
stalled to its Conductor at 100 minutes and nobody was asked after (policy/lifecycle.yml:524), and STK-3230 sat in
`admitted` 74 hours so (2026-11-12 to 11-15). So this is new.

A request's or a build's state with `close_after_h` and `close_to` closes the work its last round left waiting
(STK-3005), as the control plane closes stale work (its cp/closing.py, cp/steps/close.py): `close_after_h` hours after
the last round was recorded, the row moves to `close_to`, a terminal state, with one transition whose id is the wait's
(`<the entering event>#timeout.close`, the wait's event in its data: `close`), so a second pass or a restart closes
nothing twice. The clock also counts from the newest close of anything under the work (a sub-issue, a change or a step
that names it), so work whose last piece just closed gets its whole `close_after_h`. Nothing closes while something
still holds the work open (`holding`): a `hold` from anyone asked in the wait, an open ask on its issue, or an open
sub-issue, change or step.
After the close, the work's issue moves on the board to the board status that means `close_to` (STK-3084): the first
in lifecycle.yml's `board_status` (a build's own, when it has one). One `<the close's id>.board` transition records it,
so a second pass or a restart writes nothing. No board status means `close_to`, or the issue is done or cancelled on the
board already: nothing is written, and the transition says why. A write the board refused leaves the close on the
ledger as it is, and the next pass tries it once more (`TRIES` in all); a second refusal is recorded, and the issue
keeps its status on the board.
A later board event that moves the row to a state that is not terminal brings it back (core.engine `apply`, which
counts it in `reopened`), and its wait starts again at the first round. The board's own event for the move to
`close_to` is a terminal state, so it brings nothing back, whoever the board names for it.

A run's state with `timeout_h` and `close_to` (no `close_after_h`) ends a run no end was seen for by the clock (`ENDS`),
as the control plane did (its cp/steps/timeouts.py `dead`, policy/lifecycle.yml's run rows, STK-2391): once the run has
been in the state past `timeout_h`, the row moves to `close_to`, a terminal state, with the same one transition a
request's close has (`close`, `<the entering event>#timeout.close`), and every reader that counts a run with no close as
going (an agent's slot, a seat's idle) reads it as ended. Nobody is asked first, nothing holds it open and nothing is
written to the board: a run is an agent's, and no work on the board (`end`). A later end the board reports
for it keeps the first close (core.engine `apply` keeps `closed` and `outcome`); a later start brings it back.
core.watch runs it inside a pass, with the board's writes on (a run's end by the clock, writes on or off); this
module decides and records, never posts.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

from mandately.core import adoption, asks, checks, control, dispatch, intake, plans, reactions, selection, waits
from mandately.core.events import Event
from mandately.core.ledger import VIA, Ledger, Row, Transition, carried, made_from
from mandately.core.lines import said_hours
from mandately.core.policy import ROUTED, PolicySet
from mandately.core.reads import mine, peek
from mandately.evidence import chain

# A row kind with states, and the lifecycle.yml block that names them.
BLOCKS = {"request": "request", "build": "build", "land": "change", "run": "run", "step": "step", "ship": "ship",
          "spend": "spend", "incident": "incident", "main": "main"}
SUFFIX = "#timeout"
FIRST, AGAIN, ESCALATE = 0, 1, 2       # a wait's rounds: its first ask, the repeat, the ask to `escalate_to`
CLOSES = ("request", "build")          # the kinds a wait may close: the work on the board
ENDS = ("run",)                        # the kinds the clock ends at the limit, nobody asked: an agent's, never work
TRIES = 2                              # writes of a close's board status: on its pass, then once more on the next
UNDER = ("land", "step")               # the kinds that name the work they are part of in their refs
OTHERS = ("request", "build")          # the kinds whose limits wait while they wait on something else, whatever
#                                        their state says (the hold `waits_elsewhere`)
WAITING = (*OTHERS, "step")             # and a person's step, until it is offered (core.steps `waiting`, STK-5655)
HELD, LIFTED = "timeout.held", "timeout.lifted"     # the records of a hold beginning and lifting
HELD_AT = "held_at"     # on merged work: when its `held` last changed (core.closing), a `held only` limit's clock
#                         (core.reactions `_held_since`)
ENTERED = "entered"     # their data key, and a time limit's ask's (`timeout`): the entering event the wait is for
CLOSE = "close"         # a close's data key: the event of the wait it closes (`close`)
NAMED = ("ship", "spend", "incident", "main")    # the kinds whose states Mandately names: no `ask_routes`, `ask_held` or
#                                                  `ask_replies` in their schema (core.policy `_waits`)
STALLED = ("continue", "park", "cancel")    # the replies of the `stalled` table's ask where its state names none: the
#                                             request asks' (cp/steps/timeouts.py:550-558 `ASK (decide)`)
UNMOVED = {"main": "it leaves `{state}` once the check is green on main",     # the kinds whose state nobody moves
           "spend": "it moves as Mandately reads the budget's spend"}       # on the board, and what moves it: their
#                                         time limit's ask offers `hold` alone, kept on its row as its reply (STK-5602)


@dataclass(frozen=True)
class Wait:
    row: Row
    block: str                  # the lifecycle.yml block: request, build, change, run, step, ship, spend or incident
    since: datetime             # when the row moved into its state
    event: str                  # the event that moved it there: the wait's key
    limit: float                # the state's timeout_h
    repeat: float | None = None     # the state's repeat_h: hours between one round and the next
    escalate_to: str | None = None  # the state's escalate_to: the role the last round asks
    round: int = FIRST          # the round it is in: FIRST, AGAIN or ESCALATE
    close_after: float | None = None    # the state's close_after_h: hours from the last round to the close
    close_to: str | None = None         # the state's close_to: the terminal state the wait closes to
    clock: bool = False                 # it ends at its limit with no round (ENDS): a run no end was seen for
    replies: tuple[str, ...] = ()       # the state's ask_replies: its asks' own words (`ask_for`, `replied`)
    entered: datetime | None = None     # when its spell began, where its limits' first run moved `since` later
    stalled: str = ""                   # the `stalled` row's `why` when that table asks about it (`stalled`): `since`
    #                                     is then its last limit's last act, and `limit` that limit's `after_min`

    @property
    def rounds(self) -> int:
        """How many rounds the state gives a wait: 1, 2 with `repeat_h`, 3 with `escalate_to` too; none when the clock
        ends it."""
        if self.clock:
            return 0
        return FIRST + 1 if self.repeat is None else (ESCALATE + 1 if self.escalate_to else AGAIN + 1)

    @property
    def key(self) -> str:
        return key(self.event, self.round)

    def hours(self, now: datetime) -> float:
        return (now - self.since).total_seconds() / 3600

    def late(self, now: datetime) -> bool:
        return self.hours(now) > self.limit


def key(event: str, round: int) -> str:
    """A round's key: the id of its ask's event and of its transition on the late row."""
    return f"{event}{SUFFIX}" + (f".{round + 1}" if round else "")


def states(policy: PolicySet, kind: str) -> dict[str, dict]:
    """The states a row kind moves through, as the policy names them; empty for a kind without states."""
    return {"request": policy.states, "build": policy.build_states, "land": policy.change_states,
            "run": policy.run_states, "step": policy.step_states, "ship": policy.ship_states,
            "spend": policy.spend_states, "incident": policy.incident_states,
            "main": policy.main_states}.get(kind, {})


def wait(row: Row, policy: PolicySet, ledger: Ledger, now: datetime | None = None, x=None) -> Wait | None:
    """The open row's current wait, when its state has a `timeout_h` that asks about it, in the last round recorded for
    it (the first when none is); else the wait the `stalled` table gives it (`stalled`, read at `now` with `x`); else
    None, also while another wait holds its limit (`timeout.held`, the module's words). It counts from the state's
    entry, or from the last `timeout.lifted` since."""
    spec = states(policy, row.kind).get(row.state) or {}
    limit = spec.get("timeout_h")
    if row.closed is not None or row.kind not in BLOCKS:
        return None
    ask_routes, ask_held, replies = asking(row, spec)
    if limit is None or not reads(row, ask_routes, policy, ask_held):
        return stalled(row, policy, ledger, now, x)
    entered = entering(row, ledger)
    if entered is None:
        return None
    event, since, holding, _ = spell(row, entered, ledger)
    if holding is not None:
        return None
    repeat = spec.get("repeat_h")
    after = spec.get("close_after_h") if row.kind in CLOSES else None     # a kind's state that closes work has one
    if row.kind in ENDS and spec.get("close_to") is not None:
        return Wait(row, BLOCKS[row.kind], since, event, float(limit), close_to=str(spec["close_to"]), clock=True)
    since = adoption.since(since, adoption.at(ledger))   # a wait entered before the adoption counts from it
    begun = reactions.began(row, policy, ledger)        # a state with limits: from their first run, never earlier,
    if begun is False:                                  # so its old work is woken before anyone is asked
        return None
    entered = since if begun is not None and begun > since else None
    since = max(since, begun) if begun is not None else since
    closes = after is not None
    w = Wait(row, BLOCKS[row.kind], since, event, float(limit),
             None if repeat is None else float(repeat), spec.get("escalate_to") if repeat is not None else None,
             close_after=float(after) if closes else None, close_to=str(spec["close_to"]) if closes else None,
             replies=("hold",) if row.kind in UNMOVED else replies, entered=entered)
    done = marks(w, ledger)
    return replace(w, round=max(done)) if done else w


def stalled(row: Row, policy: PolicySet, ledger: Ledger, now: datetime | None = None, x=None) -> Wait | None:
    """The wait selection.yml's `stalled` table (core.selection OWN) gives the open row whose state's own ask does not
    read it (`asked_after`) and one of whose state's limits does (`limited`), when its rows say `ask`: one round,
    counted from the last act of the last such limit (`spent_act`) and that limit's `after_min` long, keyed as a
    state's wait, with the state's `ask_replies` (else STALLED); it asks whom the state's `ask` names, else its owner
    (`owners`). None when the rows say `wait`, or a fact they need cannot be read, and while another wait holds the
    state (`timeout.held`). Before its round is recorded, `wake_spent` reads the clock (`now`) and the holds (`x`, one
    core.reactions `reading`, made here without it): the state's (`held_by`) and that limit's own `unless`, as the
    executor reads a limit's (`standing`), so an item with a run going is not asked about (`run_going`); and a wait
    above the work (`waits_above`), so an item whose request waits on an `after` is not asked about either. The ask
    comes once the hold lifts, `after_min` past the act, as the limit acts once its hold lifts. A reader without `now`
    gets the wait only once it was asked; once asked in the spell, the fact held, and the wait stands until the spell
    ends."""
    if not policy.stalled or row.closed is not None or asked_after(row, policy) or not limited(row, policy):
        return None
    entered = entering(row, ledger)
    if entered is None:
        return None
    event, since, holding, _ = spell(row, entered, ledger)
    if holding is not None:
        return None
    hist = list(ledger.transitions(row.id))
    act = spent_act(row, event, since, policy, ledger, hist)
    asked_ = any(t.event == key(event, FIRST) for t in hist)

    def wake_spent():
        if asked_:
            return True
        if act is None:
            return False
        if now is None:
            return selection.NOT_COMPARED
        if now - act[1].at <= timedelta(minutes=act[0].after_min):
            return False
        x_ = x if x is not None else reactions.reading(policy, ledger, now)
        return held_by(row, x_) is None and reactions.standing(row, act[0].unless, x_) is None and \
            waits_above(row, policy, ledger, now) is None

    verdict, chosen, _ = selection.decide(list(policy.stalled), selection.Facts({
        "wake_spent": wake_spent, "item": lambda: intake.kind_of(row) == "item",
        "request": lambda: intake.kind_of(row) == "request"}))
    if verdict != "ask":
        return None
    replies = asking(row, states(policy, row.kind).get(row.state) or {})[2] or STALLED
    return Wait(row, BLOCKS[row.kind], act[1].at if act else since, event, act[0].after_min / 60 if act else 0.0,
                replies=tuple(replies), entered=since, stalled=str(chosen["why"]))


def spent_act(row: Row, event: str, since: datetime, policy: PolicySet, ledger: Ledger,
              hist: list[Transition] | None = None) -> tuple | None:
    """(the last of the row's state's `limits` that reads it, its last act) in the spell whose wait's key is `event`,
    begun at `since`, once that limit has nothing more to do there: it acted its `max` times, or recorded once that the
    work entered before it first ran (core.reactions `_spent`, as core.health's late work reads it); None before, or
    without such a limit. Its acts are core.reactions' `state.entered` records of the spell (`<row>#<its name>@<event>`,
    then `#2` on: core.reactions `act_of`), whatever they say: it woke someone, or nobody and why. A limit with
    `counts: work` counts them over the work's time in the state (core.reactions `counted`), and its last act must fall
    in this spell: one from before a hold's lift asks nobody again after it (STK-3803). `hist`: the row's transitions,
    when read."""
    mine = _limits_of(row, policy)
    if not mine:
        return None
    r = mine[-1]
    ev = reactions.counted(r, row.id, event)
    acts = sorted((t for t in (ledger.transitions(row.id) if hist is None else hist)
                   if t.rule == reactions.RULES["state.entered"] and reactions.act_of(t, ev)),
                  key=lambda t: (t.at, t.event))
    if not acts or (r.counts == "work" and acts[-1].at < since):
        return None
    kept = json.loads(ledger.marks(reactions.ROWS).get(reactions.ROWS) or "{}")
    first = ledger.marks(reactions.FIRST).get(reactions.FIRST)
    return (r, acts[-1]) if reactions._spent(r, ev, since, acts, kept, first) else None


def marks(w: Wait, ledger: Ledger) -> dict[int, datetime]:
    """The rounds of the wait recorded so far, each with when."""
    keys = {key(w.event, r): r for r in range(w.rounds)}
    return {keys[t.event]: t.at for t in ledger.transitions(w.row.id) if t.event in keys}


def spell(row: Row, entered: Transition, ledger: Ledger) -> tuple[str, datetime, Transition | None, int]:
    """The row's current spell in its state, read from the records of other waits since `entered`: (its wait's key,
    since when, the `timeout.held` that holds it now or None, how many holds the state has had). A spell begins at the
    entry, and again at each lift. A hold's and a lift's record name the entry in their data (ENTERED)."""
    first = entered.event or f"{row.id}@{entered.at.isoformat()}"
    event, since, holding, n = first, entered.at, None, 0
    for t in sorted(ledger.transitions(row.id, since=entered.at), key=lambda t: (t.at, t.event)):
        if t.rule not in (HELD, LIFTED) or t.data.get(ENTERED) != first:
            continue
        if t.rule == HELD:
            holding, n = t, n + 1
        else:
            event, since, holding = t.event, t.at, None
    return event, since, holding, n


def holds(row: Row, policy: PolicySet) -> tuple[str, ...]:
    """The holds in front of the row's time limits in its state: its named wait first for a request, a build or a
    step (`waits_elsewhere`), then those the state's `unless` names."""
    spec = states(policy, row.kind).get(row.state) or {}
    return tuple(dict.fromkeys([*(("waits_elsewhere",) if row.kind in WAITING else ()), *(spec.get("unless") or ())]))


def asking(row: Row, spec: dict) -> tuple:
    """A state's `ask_routes`, `ask_held` and `ask_replies`: (None, None, ()) in a state Mandately names, which takes
    none of them."""
    if row.kind in NAMED:
        return None, None, ()
    return spec.get("ask_routes"), spec.get("ask_held"), tuple(spec.get("ask_replies") or ())


def reads(row: Row, routes, policy: PolicySet, held=(), only=()) -> bool:
    """Does a time limit that names `routes` (a limit's own, or a state's `ask_routes` for its asks) and `held` (a
    limit's own, or a state's `ask_held`) read the row? Never an ask's own issue, whatever the rows say: it is not work,
    and its ask has the reminder (asks.is_issue). With `routes`, only work intake routed so (core.intake `kind_of`: a
    row it has not routed is an item when it has a parent, else a request; a request planned onto itself is an item,
    as the control plane's `own_work` timed its own build, cp/closing.py:144-155); without them, every route. With `held`,
    only merged work that one of them holds open now (core.closing `settle` keeps their names, `data.held`): an open
    change, a step or a sub-issue has clocks of its own, so a row names what its own clock is for. With `only` (a
    limit's `held only [...]`), only merged work that one or more of them hold and nothing else: `exit_check` alone,
    never beside an open sub-issue (STK-4564)."""
    if row.kind in ROUTED and asks.is_issue(row, policy):
        return False
    now = set(row.data.get("held") or ())
    return (not routes or route_of(row) in routes) and (not held or bool(now & set(held))) and \
        (not only or bool(now) and now <= set(only))


def route_of(row: Row) -> str:
    """The route a time limit reads the row by (`reads`; a reaction's `route` term, core.reactions): intake's, but a
    request planned onto itself is an item, its own build an item's (STK-3460)."""
    return "item" if plans.names_itself(row) else intake.kind_of(row)


def asked_after(row: Row, policy: PolicySet) -> bool:
    """Does the row's state ask about it once its time is up (`timeout_h`, for the work `ask_routes` and `ask_held`
    name)? Its limits then count from their first run, as its asks do (core.reactions)."""
    spec = states(policy, row.kind).get(row.state) or {}
    routes, held, _ = asking(row, spec)
    return spec.get("timeout_h") is not None and reads(row, routes, policy, held)


def limited(row: Row, policy: PolicySet) -> bool:
    """Does a time limit of the row's state read it: its asks (`timeout_h`, for the routes `ask_routes` names) or one
    of its `limits` (for the routes each names)?"""
    spec = states(policy, row.kind).get(row.state) or {}
    named = [*([asking(row, spec)[:2]] if spec.get("timeout_h") is not None else []),
             *((r.routes, r.held, r.held_only) for r in policy.reactions if r.limit and r.kinds == (row.kind,)
               and r.states == (row.state,))]
    return any(reads(row, routes, policy, *held) for routes, *held in named)


def held_by(row: Row, x) -> str | None:
    """Why the open row's time limits in its state wait now, in a few words (core.reactions `standing`), or None when
    no hold of `holds` stands. `x`: one reading of what the holds read, for every row (core.reactions `reading`). A
    wait that names a person (`named`) holds none of them: that person is asked in the owner's place."""
    names = holds(row, x.policy) if row.closed is None else ()
    names = names[1:] if names[:1] == ("waits_elsewhere",) and named(row, x.policy, x.ledger, checks.instant(x.now)) \
        else names
    return reactions.standing(row, names, x) if names else None


def named(row: Row, policy: PolicySet, ledger: Ledger, today: str = "") -> list[str]:
    """The people of people.yml the work's own wait opens with (core.waits `person_words`, before its first colon, as a
    `Waits on:` line names whom: `ann: the copy`; a person named after it is the wait's context, such as STK-4541's
    "Mandately's merge check: CI at 4c6c07f7 ... (both looks answered ok by the owner)"), where the `stalled` table reads
    the work (no state ask of its own does, `asked_after`) and a person's wait is the first of its own waits that holds
    it (core.waits `read`, as core.reactions `waits_elsewhere` reads them): the `stalled` ask goes to them, never to the
    owner in their place (`_owners`), and the wait holds none of the work's time limits (`held_by`), so they are asked
    when the owner would have been. [] for any other wait, which holds them, so nobody is asked while it stands, and
    the limits wake again once it ends (`note`'s lift). `today`: YYYY-MM-DD or an instant (core.checks `instant`), the
    clock's instant when "", so a wait on a time holds until it (STK-5555). New (STK-5309): the control plane's stall asked nobody after its Conductor's wake (its policy/lifecycle.yml:524)."""
    got = None if row.kind not in OTHERS or row.closed is not None or asked_after(row, policy) else waits.read(
        policy.waits_holds, row, policy, ledger, today or checks.instant(datetime.now(timezone.utc)),
        reactions.OWN_WAITS)
    return sorted({policy.person(p) for p in checks._people(waits.person_words(row, policy).split(":", 1)[0],
                                                            policy)}) if got is not None and got[0] == "person" else []


def waits_above(row: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> str | None:
    """The key of the open request the row is part of (its parent) while that request's work may not start at `now`, or
    the row's own `after` on it is not met, as dispatch reads them before it gives one of its items (core.dispatch
    `ready`: released, waiting on nothing
    lifecycle.yml `waits.holds` names, so neither on an `after` on open work, a park, a day to come nor a person's wait,
    and no hold on it or above it); None when it may, or the row has no open parent. The `stalled` table's `wake_spent`
    reads it (`stalled`).

    Why dispatch's reading of the parent: core.waits `above` reads a date, a park or a person's wait on open work above,
    never its `after` ("neither does its `after`"), and core.selection `lineage_wait` reads that same `above` with its
    ancestors' holds, so neither holds an item whose request waits on an `after`. Dispatch reads `ready` on the request
    whose plan lists the item, the item's parent, before it gives it (its pass and core.cracks `_ungiven`), and on no
    issue further up, so that is the one reading that holds such an item: the item is not asked about while it would not
    be given. So does the item's own `after` on that request, as dispatch reads it there (core.dispatch `_after_met`:
    the request's own land, its code live for `after_kind: code`), which core.waits `after_left` leaves out as the
    work's own lineage: STK-4261 and STK-4878 were asked about while their request's code was not on main (2026-11-25,
    12-04; STK-5309). An issue further up counts as that `ready` reads it (a hold, and a date, a park or a person's wait
    through `above`), never by its own `after` or release: an umbrella issue above a request may never be released
    itself.
    The row's own key is `mine` there (core.waits): an `after` or a `Waits on:` of the request that names only the item
    and closed issues is a wait on the item, never one that holds it, or the item could not move until it moved
    (STK-1880's `Waits on: STK-2024, the 14-day read ...` above STK-2024, whose ask the owner answered `park`).
    Found live on STK-3333, item 2 of STK-3297's plan, which waits on STK-3296 by an `after`: the `stalled` rows asked
    about it (STK-3617, 2026-11-15) while its request still waited so, and the owner parked it. The control plane held
    a row's state timers while an ancestor's hold or park stood (cp/lineage.py:231 `inherited`,
    cp/steps/timeouts.py:79-81) and read no `after` above; its stall asked nobody, so the ask this guards is new."""
    parent = row.data.get("parent")
    up = ledger.get(f"board:{parent}") if parent else None
    key = up.id.removeprefix("board:") if up is not None else ""
    if up is None or up.closed is not None or dispatch.ready(up, up.data.get("parent"), policy, ledger, now,
                                                            frozenset({row.id.removeprefix("board:")})) and (
            key.upper() not in checks.ISSUE.findall(checks.after_of(row, policy).upper())
            or dispatch._after_met(key, key, waits.for_code(row, policy), up, policy, ledger)):
        return None
    return key


def note(policy: PolicySet, ledger: Ledger, now: datetime, levers: control.Levers | None = None) -> int:
    """Record, on each open row a time limit of its state reads (`limited`), when a hold in front of them begins
    (`timeout.held`) and when it lifts (`timeout.lifted`), once each: with the board's writes on, before the pass's
    asks and wakes. `levers`: the control issue's, read from the ledger without them. How many it recorded."""
    n, x = 0, reactions.reading(policy, ledger, now, levers)
    for kind in BLOCKS:
        for row in ledger.rows(kind=kind, open_only=True):
            if row.closed is not None or not holds(row, policy) or not limited(row, policy):
                continue
            entered = entering(row, ledger)
            if entered is None:
                continue
            _, _, holding, held_n = spell(row, entered, ledger)
            why = held_by(row, x)
            first = entered.event or f"{row.id}@{entered.at.isoformat()}"
            if why and holding is None:
                event, data = _made(entered, first, f"#held.{held_n + 1}")
                t = Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                               event=event, verdict="record", rule=HELD,
                               reason=f"Its time limit in `{row.state}` waits: {why}.", data=data)
            elif not why and holding is not None:
                event, data = _made(entered, first, f"#lifted.{held_n}")
                t = Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                               event=event, verdict="record", rule=LIFTED,
                               reason=f"It waits on its state's owner again, so its time limit in `{row.state}` "
                                      "counts from here.", data=data)
            else:
                continue
            n += ledger.record(t)
    return n


def _made(entered: Transition, first: str, suffix: str) -> tuple[str, dict]:
    """A hold's or a lift's event id and data (`note`): the entry's id with `suffix` and the entry in its data
    (ENTERED); an entry by a word given on the page as a record made of that word (core.ledger `made_from`)."""
    if VIA in entered.data:
        return made_from(entered, suffix, **{ENTERED: first})
    return f"{first}{suffix}", {ENTERED: first}


def entering(row: Row, ledger: Ledger) -> Transition | None:
    """The transition that moved the row into the state it is in: the latest into it from another state."""
    found = None
    for t in ledger.transitions(row.id):
        if t.to_state == row.state and t.from_state != t.to_state and not chain.is_erasure(t) and \
                (found is None or t.at >= found.at):
            found = t
    return found


def late(policy: PolicySet, ledger: Ledger, now: datetime, levers: control.Levers | None = None) -> list[Wait]:
    """Every open row past its state's `timeout_h` at `now`, longest wait first, each in the round it is in: the next
    one once `repeat_h` hours have passed since the last was recorded and nobody asked has said `hold`. A wait the
    clock ends (`ends`) is not late: it has no round; nor is one a hold of its state holds (`held_by`). `levers`: the
    control issue's, read from the ledger without them."""
    out, x = [], reactions.reading(policy, ledger, now, levers)
    for kind in BLOCKS:
        for row in ledger.rows(kind=kind, open_only=True):      # `wait` is None for a closed row
            w = wait(row, policy, ledger, now, x)
            if w is not None and not w.clock and w.late(now) and held_by(row, x) is None:
                out.append(_next(w, policy, ledger, now))
    return sorted(out, key=lambda w: (w.since, w.row.id))


def _next(w: Wait, policy: PolicySet, ledger: Ledger, now: datetime) -> Wait:
    done = marks(w, ledger)
    if not done or w.round + 1 >= w.rounds or now - done[w.round] <= timedelta(hours=w.repeat or 0):
        return w
    if (issue := issue_of(w.row)) is not None and held(issue, asked(w, policy, ledger), w.since, policy, ledger) \
            is not None or any(r.data.get("took") == "hold" for r in _asks_of(w, ledger)):
        return w                                # a `hold` ends the rounds, or one its ask took (`UNMOVED`)
    return replace(w, round=w.round + 1)


def recorded(w: Wait, ledger: Ledger) -> bool:
    """Has this round of the wait been recorded already (and its ask, when it has an issue)?"""
    return any(t.event == w.key for t in ledger.transitions(w.row.id))


def issue_of(row: Row) -> str | None:
    """The board issue an ask about the row goes on: a request's or a build's own key, the issue a budget's ask was
    filed on (core.spend), else the issue it refs."""
    if row.kind in ("request", "build"):
        return row.id.split(":", 1)[1] if row.id.startswith("board:") else None
    if row.kind == "spend" and row.data.get("ask_issue"):
        return str(row.data["ask_issue"])
    ref = next((r for r in row.refs if r.startswith("board:")), None)
    return ref.split(":", 1)[1] if ref else None


def owners(row: Row, policy: PolicySet, ledger: Ledger) -> tuple[str, list[str]]:
    """Whom the row's wait is on now, for its next round: the word the ask names (`ASK (<word>)`) and the people it
    asks, never an agent. The state's `owner`, or the `escalate_to` role once the rounds before the last are recorded."""
    w = wait(row, policy, ledger)
    if w is not None and w.rounds == ESCALATE + 1 and len(marks(w, ledger)) == ESCALATE:
        word = str(w.escalate_to)
        return word, [p for p in asks.holders(policy, word) if not policy.is_agent(p)]
    return _owners(row, policy, ledger)


def _owners(row: Row, policy: PolicySet, ledger: Ledger) -> tuple[str, list[str]]:
    """The state's `owner`, as the people it names, or as its `ask` names them; the people the work's wait names in
    their place, where the `stalled` table reads it (`named`)."""
    word = _word(row, policy)
    if who := named(row, policy, ledger):
        return word, who
    to = (states(policy, row.kind).get(row.state) or {}).get("ask")
    if to:
        return word, [p for p in asks.holders(policy, str(to)) if not policy.is_agent(p)]
    if word == "assignee":
        who = _assignee(row, policy, ledger)
        if who:
            return word, [who]
        word = "owner"                          # an agent, a squad or nobody: the owner
    return word, [p for p in asks.holders(policy, word) if not policy.is_agent(p)]


def _word(row: Row, policy: PolicySet) -> str:
    return str((states(policy, row.kind).get(row.state) or {}).get("owner") or "owner")


def _assignee(row: Row, policy: PolicySet, ledger: Ledger) -> str | None:
    """The person the row's issue is assigned to; None when an agent, a squad or nobody holds it."""
    issue = issue_of(row)
    unit = row if row.kind in ("request", "build") else (ledger.get(f"board:{issue}") if issue else None)
    who = unit.data.get("assignee") if unit else None
    if who and unit.data.get("assignee_type") == "person" and not policy.is_agent(str(who)):
        return policy.person(str(who))
    return None


def on_a_person(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Is the row's wait a person's, as its state's `owner` names it before the owner stands in: `owner`, an assignee
    who is a person, or a people.yml role a person holds? An agent's run, an agent or nobody holding the issue, and a
    role no person holds (a register role such as the Reviewer) are a machine's or an agent's (core.cracks).

    A wait the state hands to `owner` or to a role is a person's only while a person's Needs you lists the work
    (`_listed`): what a person must do is on their Inbox (core.needs_you), so work it lists for nobody is waited on by
    nobody, whatever its state says, and the findings that leave out a person's wait (core.health `machine_held`,
    core.cracks `late`) find it. STK-3669, STK-3670 and STK-4538 sat released in the state that waits for a `release`
    after a hold and its release (the hold moves the work to backlog), with nothing on anyone's Inbox, and no finding
    named them: each closed only after a session mentioned the Conductor by hand (2026-12-03 and 2026-12-06). An
    assignee who is a person holds the work in hand."""
    if row.kind == "run":
        return False
    word = _word(row, policy)
    if word == "assignee":
        return _assignee(row, policy, ledger) is not None
    return person_word(word, policy) and _listed(row, ledger)


def person_word(word: str, policy: PolicySet) -> bool:
    """Does a state's `owner` word hand its wait to a person: `owner`, or a people.yml role a person holds?"""
    return word == "owner" or any(not policy.is_agent(p) for p in policy.roles.get(word) or [])


def _listed(row: Row, ledger: Ledger) -> bool:
    """Does a person's Needs you list the work: its row, or an open ask or step on its issue, as the pass keeps it on
    each open row (core.needs_you `keep`)? True for a kind of row Needs you keeps nothing on, and before a pass kept it
    (core.needs_you KEPT), as the state's word alone read it then."""
    from mandately.core import needs_you     # needs_you reads this module
    if row.kind not in ("request", "build") or not ledger.marks(needs_you.KEPT):
        return True
    if row.data.get(needs_you.FIELD):
        return True
    key = issue_of(row)
    return key is not None and any(r.closed is None and r.data.get(needs_you.FIELD) and f"board:{key}" in r.refs
                                   for kind in ("ask", "step") for r in peek(ledger, kind, open_only=True))


def subject(row: Row) -> str:
    """The late unit, in a few words."""
    issue = issue_of(row)
    if row.kind in ("request", "build"):
        return issue or row.id
    if row.kind == "land":
        return row.id.split(":", 1)[1]
    if row.kind == "spend":
        return f"the {row.data['budget']} budget" if row.data.get("budget") else "a budget"
    if row.kind == "incident":
        what = f"the incident {row.data.get('name')}" if row.data.get("name") else "an incident"
    elif row.kind == "main":
        what = f"main's check `{row.data.get('check')}` in {row.data.get('repo')}"
    elif row.kind == "ship":
        what = "a train"
    else:
        what = "an agent's run" if row.kind == "run" else "a step"
    return f"{what} on {issue}" if issue else what


def ask_for(w: Wait, needs: str, who: list[str], policy: PolicySet, now: datetime,
            ledger: Ledger | None = None) -> asks.Ask:
    """The ask a late wait raises in its round, in the fixed shape: how long it has waited, its limit, the rule, and
    who is asked next if nobody answers. A state with its own replies (`ask_replies`) asks as the control plane's
    ask_text did, naming whom its first limit woke and when (`woke`, read on `ledger`); a wait the `stalled` table gave
    asks so too (`_stalled_ask`)."""
    if w.stalled:
        return _stalled_ask(w, needs, who, policy, now, ledger)
    what, state = subject(w.row), w.row.state
    first = what[:1].upper() + what[1:] if w.row.kind not in ("request", "build", "land") else what  # a key keeps its case
    at = f"lifecycle.yml: {w.block}.states.{state}"
    spell = (now - (w.entered or w.since)).total_seconds() / 3600     # from its spell, where its limits counted later
    waited = f"{first} has waited {said_hours(spell)} in `{state}`. Its limit is {said_hours(w.limit)}."
    passed = (w.row.data.get("passed_over") or {}).get("why")     # core.dispatch `passed_over`
    waited += f" Not given out: {passed}." if passed else ""
    if w.round == ESCALATE:
        what_ = f"{waited} Nobody moved it after 2 asks."
        why = f"Your rules ask `{w.escalate_to}` when work still waits after 2 asks ({policy.rule(f'{at}.escalate_to')})."
    elif w.round == AGAIN:
        what_ = f"{waited} This is the second ask."
        why = (f"Your rules let work wait {said_hours(w.limit)} in `{state}`, then ask again after {said_hours(w.repeat or 0)} "
               f"({policy.rule(f'{at}.repeat_h')}).")
    else:
        what_ = waited
        why = f"Your rules let work wait {said_hours(w.limit)} in `{state}` ({policy.rule(f'{at}.timeout_h')})."
    if w.round + 1 >= w.rounds and w.close_to:
        then = f"In {said_hours(w.close_after or 0)}, it moves to `{w.close_to}`."
    elif w.round + 1 >= w.rounds:
        then = "Nobody is asked again while it waits there."
    elif w.round + 1 == ESCALATE:
        then = f"In {said_hours(w.repeat or 0)}, the people who hold `{w.escalate_to}` are asked."
    else:
        then = f"You are asked again in {said_hours(w.repeat or 0)}."
    if w.row.kind in UNMOVED:                   # nothing on the board moves it, so no move is offered (STK-5602)
        return asks.Ask(ref=issue_of(w.row) or "", needs=needs, who=who,
                        what=f"{what_} Nothing on the board moves it: {UNMOVED[w.row.kind].format(state=state)}.",
                        why=why, options=[("hold", f"nobody is asked about it again while it stays in `{state}`, and "
                                                   "this ask closes")],
                        recommended="none", none_because="no reply moves it; `hold` only ends these asks",
                        if_no_answer=f"it stays in `{state}`. {then}")
    if w.replies:                               # the state's own replies (`ask_replies`): the control plane's
        means = _means(w, policy)               # ask_text (cp/steps/timeouts.py:550-558)
        woken = woke(w, policy, ledger) if ledger is not None else None
        did = f": its time limit woke {woken[0]} on it at {woken[1]:%H:%M} UTC on {woken[1].day} {woken[1]:%B} " \
            f"(lifecycle.yml {woken[2]})" if woken else ""
        return asks.Ask(ref=issue_of(w.row) or "", needs=needs, who=who, word="decide",
                        what=f"{what_} Decide how it goes on.",
                        why=f"{why} The step that owns `{state}` did not move it{did}.",
                        options=[(r, means[r]) for r in w.replies],
                        recommended="continue" if "continue" in w.replies else w.replies[0],
                        if_no_answer=f"it stays in `{state}`. {then}")
    move = f"move {what} out of `{state}`"
    return asks.Ask(ref=issue_of(w.row) or "", needs=needs, who=who, what=what_, why=why,
                    move=(move, "this ask closes"), recommended=move,
                    options=[("hold", "the work stops where it is until a later word, and this ask closes")],
                    if_no_answer=f"it stays in `{state}`. {then}")


def _stalled_ask(w: Wait, needs: str, who: list[str], policy: PolicySet, now: datetime,
                 ledger: Ledger | None) -> asks.Ask:
    """The ask of a wait the `stalled` table gave (`stalled`), in the state's own ask's shape with its replies (the
    control plane's ask_text, cp/steps/timeouts.py:550-558): how long the work waited in its spell, what its last limit
    did and when (`spent_act`, read on `ledger`), and the deciding row's `why`. Nobody is asked again in the spell."""
    what, state = subject(w.row), w.row.state
    first = what[:1].upper() + what[1:] if w.row.kind not in ("request", "build", "land") else what  # a key keeps its case
    spell = (now - (w.entered or w.since)).total_seconds() / 3600
    act = spent_act(w.row, w.event, w.entered or w.since, policy, ledger) if ledger is not None else None
    did = ""
    if act is not None:
        r, t = act
        at = f"{t.at:%H:%M} UTC on {t.at.day} {t.at:%B}"
        did = f"Its time limit woke {r.wake} on it at {at} (lifecycle.yml {r.key}), and it has not moved since. " \
            if t.reason.startswith("Woke ") else \
            f"Its time limit ran at {at} (lifecycle.yml {r.key}): {t.reason} It has not moved since. "
    means = _means(w, policy)
    return asks.Ask(ref=issue_of(w.row) or "", needs=needs, who=who, word="decide",
                    what=f"{first} has waited {said_hours(spell)} in `{state}`, and a wake did not move it. Decide how it "
                         "goes on.",
                    why=f"{did}{w.stalled} ({policy.rule('selection.yml: stalled')}).",
                    options=[(r, means[r]) for r in w.replies],
                    recommended="continue" if "continue" in w.replies else w.replies[0],
                    if_no_answer=f"it stays in `{state}`. Nobody is asked again while it waits there.")


def _means(w: Wait, policy: PolicySet) -> dict[str, str]:
    """What each of a state's own replies does (`replied`): `continue` wakes the role its first limit names, `park`
    parks the work with the reply's words, `cancel` moves it to the state that means cancelled."""
    role, end = first_wake(w.row, policy) or "nobody", cancelled_state(w.row, policy) or "cancelled"
    return {"continue": f"{role} carries it on: it is woken on this work",
            "park": "it is parked and waits; say until when after the word, and that is its park's words",
            "cancel": f"it moves to `{end}`, which closes it"}


def first_wake(row: Row, policy: PolicySet) -> str | None:
    """Who the first of the row's state's `limits` that reads it wakes (lifecycle.yml), or None without one."""
    r = _first_limit(row, policy)
    return r.wake if r is not None else None


def _first_limit(row: Row, policy: PolicySet):
    """The first of the row's state's `limits` that reads it (its `routes` and `held`), as core.reactions runs it."""
    return next(iter(_limits_of(row, policy)), None)


def _limits_of(row: Row, policy: PolicySet) -> list:
    """The row's state's `limits` that read it (their `routes` and `held`), in the order core.reactions runs them."""
    return [r for r in policy.reactions if r.limit and r.kinds == (row.kind,) and r.states == (row.state,)
            and reads(row, r.routes, policy, r.held, r.held_only)]


def woke(w: Wait, policy: PolicySet, ledger: Ledger) -> tuple[str, datetime, str] | None:
    """Whom the first limit of the wait's state woke on its work in this spell, when, and the limit's key; None when
    it woke nobody yet. Its acts are core.reactions' `state.entered` records of the spell's event; one that woke
    someone opens with "Woke" (`_did`), which is read here for the ask's words alone."""
    r = _first_limit(w.row, policy)
    if r is None:
        return None
    event = reactions.counted(r, w.row.id, w.event)
    act = next((t for t in sorted(ledger.transitions(w.row.id), key=lambda t: t.at)
                if t.rule == reactions.RULES["state.entered"] and reactions.act_of(t, event)
                and t.reason.startswith("Woke ")), None)
    return (str(r.wake), act.at, r.key) if act is not None else None


def cancelled_state(row: Row, policy: PolicySet) -> str | None:
    """The state that means the row's work is cancelled: the first terminal state of its kind that is not done."""
    return next((s for s, v in states(policy, row.kind).items() if (v or {}).get("terminal")
                 and s != policy.done_state), None)


REPLIED = "timeout.replied"             # the act of a reply that took one of a time limit's ask's own words


def replied(ledger: Ledger) -> list[Row]:
    """The time limits' asks answered with one of their state's own replies (core.asks `took`, lifecycle.yml
    `ask_replies`) whose act is not done yet (`acted`, kept once the watch did it or said why it could not)."""
    return [mine(ledger, r) for r in peek(ledger, "ask") if r.closed is not None and
            (r.data.get("timeout") or {}).get("replies") and r.data.get("took") in r.data["timeout"]["replies"]
            and not r.data.get("acted")]


def acted(ask: Row, why: str, policy: PolicySet, now: datetime, ledger: Ledger) -> None:
    """Record, once, what the reply on the time limit's ask `ask` did, or why it did nothing."""
    ask.data["acted"] = now.isoformat()
    ledger.put(ask)
    ledger.record(Transition(ask.id, now, ask.state, asks.ASKER.id, asks.ASKER.type, from_state=ask.state,
                             event=f"{ask.id}#{ask.data['took']}", verdict="record", rule=REPLIED, reason=why))


def raised_by(w: Wait) -> Event:
    """The event a wait's ask is raised by, for the ask's row (`asks.row_id`): the wait's own key, at its start."""
    return Event("board", "timeout", w.since, issue_of(w.row) or w.row.id, asks.ASKER, id=w.key)


def record(w: Wait, needs: str, who: list[str], policy: PolicySet, now: datetime, ledger: Ledger) -> None:
    """Record on the late row, once for this round of the wait, that it passed its limit and whom it is on."""
    names = ", ".join(who) or "nobody"
    again = {AGAIN: " Asked again.", ESCALATE: f" Asked `{w.escalate_to}` after 2 asks."}.get(w.round, "")
    why = (f"Waited {said_hours(w.hours(now))} in `{w.row.state}` since its last time limit acted, past that limit's "
           f"{said_hours(w.limit)}. {w.stalled}.") if w.stalled else \
        f"Waited {said_hours(w.hours(now))} in `{w.row.state}`, past its limit of {said_hours(w.limit)}.{again}"
    ledger.record(Transition(w.row.id, now, w.row.state, asks.ASKER.id, asks.ASKER.type, from_state=w.row.state,
                             event=w.key, verdict="record", rule=policy.rule(f"timeout.{w.block}.{w.row.state}"),
                             reason=f"{why} It is on {names} (`{needs}`)."))


def mark(row: Row, w: Wait, ledger: Ledger) -> None:
    """Note on an ask's row which wait and round it is for, so a later pass knows when that wait ended, and close the
    ask of the round before it: one open ask per wait."""
    row.data["timeout"] = {"row": w.row.id, "state": w.row.state, "wait": w.key, ENTERED: w.event,
                           **({"replies": list(w.replies)} if w.replies else {})}
    ledger.put(row)
    for old in pending(ledger):
        t = old.data["timeout"]
        if old.id == row.id or t["row"] != w.row.id or t.get(ENTERED) != w.event:
            continue
        if old.state == "unposted":
            asks.withdrawn(old, "a later ask took its place.", max(old.updated, row.opened), f"{w.key}#ask", ledger)
            continue
        at = max(old.updated, row.opened)
        old.state, old.closed, old.outcome, old.updated = "repeated", at, "repeated", at
        ledger.put(old)
        ledger.record(Transition(old.id, at, "repeated", asks.ASKER.id, asks.ASKER.type, from_state="open",
                                 event=f"{w.key}#ask", verdict="record", rule="ask.repeated",
                                 reason="A later ask about the same wait took its place."))


def asked(w: Wait, policy: PolicySet, ledger: Ledger) -> list[str]:
    """Everyone asked in any round of the wait so far: the state's owners, and those of the asks on the ledger. Each
    ask's `who`, those who may answer it, not whose it is (core.asks `whom`): a `hold` from any of them ends the wait."""
    return sorted({*_owners(w.row, policy, ledger)[1],
                   *(p for r in _asks_of(w, ledger) for p in r.data.get("who") or [])})


def _asks_of(w: Wait, ledger: Ledger) -> list[Row]:
    """The asks of every round of the wait, open or closed."""
    return [r for r in ledger.rows(kind="ask") if (r.data.get("timeout") or {}).get("row") == w.row.id
            and r.data["timeout"].get(ENTERED) == w.event]


def pending(ledger: Ledger) -> list[Row]:
    """The timeout asks still open or unposted."""
    return [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.data.get("timeout")]


def ended(ask: Row, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """How the wait a timeout ask is for ended, if it has: the transition that moved its row out of the state, or one
    standing for it when the row is gone or closed. None while the wait goes on."""
    t = ask.data["timeout"]
    row = ledger.get(t["row"])
    if row is not None and row.closed is None and row.state == t["state"]:
        entered = entering(row, ledger)
        holding = spell(row, entered, ledger)[2] if entered is not None else None
        if holding is not None:
            return holding                      # another wait holds the limit: the ask is moot meanwhile
    w = wait(row, policy, ledger) if row is not None else None
    if w is not None and w.event == t.get(ENTERED):
        return None
    since = datetime.fromisoformat(ask.data["waiting_since"])
    for x in (ledger.transitions(t["row"], since=since) if row is not None else ()):
        if x.from_state == t["state"] and x.to_state != t["state"] and not chain.is_erasure(x):
            return x
    at = row.closed if row is not None and row.closed else ask.updated
    return Transition(t["row"], at, row.state if row else "", asks.ASKER.id, asks.ASKER.type,
                      event=f"{ask.data['event']}#ask")


def hold(ask: Row, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """The first `hold` on the ask's issue since the wait began, from one of the people asked in any of its rounds."""
    t = ask.data["timeout"]
    row = ledger.get(t["row"])
    w = wait(row, policy, ledger) if row is not None else None
    who = set(ask.data.get("who") or [])
    if w is not None and w.event == t.get(ENTERED):
        who.update(asked(w, policy, ledger))
    return held(ask.refs[0].removeprefix("board:"), sorted(who),
                datetime.fromisoformat(ask.data["waiting_since"]), policy, ledger)


def held(issue: str, who: list[str], since: datetime, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """The first `hold` said on `issue` since `since`, as a command that stood, by a person among `who`."""
    for t in ledger.transitions(f"board:{issue}", since=since):
        if t.rule == "command.hold" and t.verdict == "proceed" and t.actor_type == "person" and \
                not policy.is_agent(t.actor) and policy.person(t.actor) in who:
            return t
    return None


def moved(ask: Row, by: Transition, ledger: Ledger) -> None:
    """Close the posted timeout ask `ask`: the wait it was about ended, as `by` shows, recorded under `by`'s own id with
    what `by`'s data keeps of it (ledger `carried`), as `asks.answered` records a reply, so a word given on the stack's
    page reads there as it does on `by` (STK-5810)."""
    state = ask.data["timeout"]["state"]
    at = max(ask.updated, by.at)
    ask.state, ask.closed, ask.outcome, ask.updated = "moved", at, "moved", at
    ledger.put(ask)
    why = f"{by.reason} Nobody needs asking about it meanwhile." if by.rule == HELD else \
        f"The work left `{state}`, so nobody needs asking any more."
    ledger.record(Transition(ask.id, at, "moved", asks.ASKER.id, asks.ASKER.type, from_state="open",
                             event=by.event or f"{ask.data['event']}#ask", data=carried(by) if by.event else {},
                             verdict="record", rule="ask.moved", reason=why))


# --- closing work its last round left waiting (STK-3005) ------------------------------------------------------------
def close_key(w: Wait) -> str:
    """The id of the close's transition on the row: one per wait."""
    return f"{w.event}{SUFFIX}.close"


def under(row: Row, ledger: Ledger) -> list[Row]:
    """What the work is made of: its sub-issues (their `parent`; an ask's own issue is none, `asks.is_issue`, its ask
    is), and the changes and steps that name it."""
    issue = issue_of(row)
    if issue is None:
        return []
    out = [r for kind in CLOSES for r in ledger.rows(kind=kind)
           if str(r.data.get("parent") or "").upper() == issue.upper() and not asks.is_issue(r)]
    return out + [r for kind in UNDER for r in ledger.rows(kind=kind) if f"board:{issue}" in r.refs]


def holding(w: Wait, policy: PolicySet, ledger: Ledger) -> list[str]:
    """What still holds the wait's work open, so it does not close; empty when nothing does: a `hold` from anyone
    asked in the wait, an open ask on its issue (a person's word or an agent's question, never the wait's own), and an
    open sub-issue, change or step."""
    issue = issue_of(w.row)
    if issue is None:
        return []
    out = []
    said = held(issue, asked(w, policy, ledger), w.since, policy, ledger)
    if said is not None:
        out.append(f"{said.actor} said `hold`")
    if any(r.closed is None and f"board:{issue}" in r.refs and not r.data.get("timeout")
           for r in ledger.rows(kind="ask")):
        out.append("an ask on it is open")
    out += [f"{r.id.split(':', 1)[1]} is open" for r in under(w.row, ledger) if r.closed is None]
    return out


def due(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Wait]:
    """Every open request or build whose wait closes at `now`, longest wait first: its state has `close_after_h`,
    every round of the wait is recorded, `close_after_h` hours have passed since the last round and since the newest
    close of anything under it, and nothing holds it open (`holding`)."""
    out = []
    for kind in CLOSES:
        for row in ledger.rows(kind=kind, open_only=True):      # `wait` is None for a closed row
            w = wait(row, policy, ledger)
            if w is None or w.close_after is None:
                continue
            done = marks(w, ledger)
            if len(done) < w.rounds:
                continue
            start = max([done[w.rounds - 1], *(r.closed for r in under(row, ledger) if r.closed is not None)])
            if now - start > timedelta(hours=w.close_after) and not holding(w, policy, ledger):
                out.append(w)
    return sorted(out, key=lambda w: (w.since, w.row.id))


def ends(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Wait]:
    """Every open row whose wait the clock ends at `now` (`ENDS`), longest wait first: its state has `timeout_h` and
    `close_to`, and it has been there past `timeout_h`."""
    out = [w for kind in ENDS for row in ledger.rows(kind=kind, open_only=True)
           if (w := wait(row, policy, ledger)) is not None and w.clock and w.late(now)]
    return sorted(out, key=lambda w: (w.since, w.row.id))


def end(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Row]:
    """End each wait `ends` finds, once (`close`), with no note: the pass's step for them, writes on or off, since
    it writes only the ledger. The rows it ended."""
    return [close(w, None, policy, now, ledger) for w in ends(policy, ledger, now)]


def close_note(w: Wait, policy: PolicySet, now: datetime) -> str:
    """The one note a close posts on the work's issue: what moved, why, the rule, and how to bring it back."""
    what, state, asks_ = subject(w.row), w.row.state, f"{w.rounds} ask" + ("" if w.rounds == 1 else "s")
    return (f"{what} moved to `{w.close_to}`. It waited {said_hours(w.hours(now))} in `{state}`, and nobody moved it "
            f"after {asks_}.\nYour rules close work that still waits {said_hours(w.close_after or 0)} after its last ask "
            f"({policy.rule(f'lifecycle.yml: {w.block}.states.{state}.close_after_h')}).\n"
            f"To bring it back, move it to an open status on the board.")


def close(w: Wait, note: str | None, policy: PolicySet, now: datetime, ledger: Ledger) -> Row:
    """Move the wait's row to `close_to`, once for the wait, with the note's comment id (`note`) when one was posted."""
    row, state = w.row, w.row.state
    row.state, row.closed, row.outcome, row.updated = w.close_to, now, w.close_to, max(row.updated, now)
    row.data["timeout_close"] = {"wait": close_key(w), "from": state, "to": w.close_to, "comment": note}
    ledger.put(row)
    why = (f"No end was seen in {said_hours(w.hours(now))} in `{state}`, past its limit of {said_hours(w.limit)}. Ended as "
           f"`{w.close_to}`.") if w.clock else \
        (f"Waited {said_hours(w.hours(now))} in `{state}`, {said_hours(w.close_after or 0)} past its last ask, and nothing "
         f"held it open. Closed to `{w.close_to}`.")
    ledger.record(Transition(row.id, now, str(w.close_to), asks.ASKER.id, asks.ASKER.type, from_state=state,
                             event=close_key(w), verdict="record", rule=policy.rule(f"timeout.{w.block}.{state}.close"),
                             reason=why, data={CLOSE: w.event}))
    return row


# --- the board follows the close (STK-3084) -------------------------------------------------------------------------
def board_key(close: str) -> str:
    """The id of the transition that records a close's board status: one per close."""
    return f"{close}.board"


def board_status(row: Row, policy: PolicySet) -> str | None:
    """The board status a close moves the row's issue to: the one that means the row's `close_to` (`status_of`)."""
    return status_of(policy, row.kind, row.data["timeout_close"]["to"])


def status_of(policy: PolicySet, kind: str, state: str) -> str | None:
    """The board status that means `state` for work of `kind`: the first lifecycle.yml maps to it, a build's own
    `board_status` when it has one; None when no board status means it."""
    statuses = policy.build_status if kind == "build" and policy.build_status else policy.board_status
    return next((s for s, st in statuses.items() if st == state), None)


def unmoved(ledger: Ledger) -> list[Row]:
    """The rows a wait closed whose issue the board has not followed yet: still in `close_to` from that close, with no
    person's move since, and no `.board` transition."""
    out = []
    for kind in CLOSES:
        for row in peek(ledger, kind):
            tc = row.data.get("timeout_close")
            if not tc or row.closed is None or row.state != tc["to"] or issue_of(row) is None:
                continue
            moves = [t for t in ledger.transitions(row.id) if t.from_state != t.to_state and not chain.is_erasure(t)]
            if any(t.event == board_key(tc["wait"]) for t in ledger.transitions(row.id)):
                continue
            if moves and max(moves, key=lambda t: t.at).event == tc["wait"]:
                out.append(mine(ledger, row))
    return sorted(out, key=lambda r: (r.closed, r.id))


def followed(row: Row, status: str | None, why: str, policy: PolicySet, now: datetime, ledger: Ledger) -> None:
    """Record, once for the close, what became of the row's board status: `status` written, or `why` nothing was."""
    tc = row.data["timeout_close"]
    tc["board"] = status
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                             event=board_key(tc["wait"]), verdict="record",
                             rule=policy.rule(f"timeout.{BLOCKS[row.kind]}.{tc['from']}.close.board"), reason=why))


def refused(row: Row, why: str, policy: PolicySet, now: datetime, ledger: Ledger) -> bool:
    """Count a write of the close's board status the board refused. True when it is tried again on the next pass;
    False once it has been tried `TRIES` times, which is recorded, the issue keeping its status on the board."""
    tc = row.data["timeout_close"]
    tc["refused"] = int(tc.get("refused") or 0) + 1
    ledger.put(row)
    if tc["refused"] < TRIES:
        return True
    followed(row, None, f"The board refused the move to `{tc['to']}` {tc['refused']} times, last: {why}. The issue "
                        f"keeps its status on the board.", policy, now, ledger)
    return False
