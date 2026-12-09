# SPDX-License-Identifier: BUSL-1.1
"""Seats (STK-3036): a seat at its usage limit gets no new work until its reset, the runs the limit stopped run again
once after it, and an idle seat may run another seat's agents meanwhile. Carried over from the control plane
(its tools/usage_limit.py, the seat rows of cp/controlrows.py, tools/auto_lend.py and tools/lend_ops.py).

A seat is the name routing.yml gives the subscription an agent's runs use (core.routing), stamped on each `run` row
(`seat`, core.engine). Without a routing.yml there are no seats, and a limit holds nothing: its runs still run again.

The limit. A finished run whose error says a usage limit was hit ("You've hit your session limit · resets 3pm (UTC)")
stopped on it: deferred work, not a failed try, so `mand health` does not count it as a failed run. Two scopes, as the
control plane reads them. A seat's limit stops every agent on that seat until the reset its error names, plus 2
minutes; one whose reset cannot be read holds for FALLBACK. A model's own limit ("You've reached your Fable limit")
stops only that model, so it holds no seat; its run runs again at its own reset. Each pass of the watch records each
such run once (rule `seats.limit` on the run's row, `data.limit` its seat and reset), and a seat's limit on the seat's
row, `seat:<name>` (state `limited`, rule `seats.limited`, once for each reset; a later reset moves it on). At the reset
the pass records `seats.reset` and the seat is free again. Every reader reads a limit against the clock as well, so a
pass that runs late never holds a seat past its reset.

The hold. While a seat is at its limit, dispatch gives no item to an agent on it (core.dispatch), and `mand health`
says so, with the runs that wait. Items already given and runs already queued are left as they are: a queued run that
stops on the limit too is recorded as one more stopped run.

Once after the reset. A run the limit stopped runs again (the board's `rerun`, its `runs` capability, as core.control
starts a cancelled run) once its seat is free again, or, for a model's limit or a run on no seat, once its reset has
passed. Only while it is due, by the one rule for every run Mandately stops (core.control `again`, the control plane's
`rerun_due`): its issue is open, no newer run of the same agent on that issue has started since (a person woke it, or
it ran again already), and its reset is no more than STALE ago (a baseline that replays an old limit starts nothing);
and not while the control issue's `hold`, `stop` or `pause` (a pause lets expedite work run) or a `hold` on its tree
stands, which the run waits out unsettled. Each stopped run is settled once, started or not, with rule `seats.rerun` on
its row and the reason; a write the board refused is tried again on the next pass.

The lend. A `lend` row in routing.yml (`{from: ops, to: lead, max_hours: 5}`) lets the seat `from` run the agents of the
seat `to` while `to` sits out a limit that resets within `max_hours`. It is lent when `from` is idle (no run on it is
going), at no limit of its own and not lent already, and `to` is not lent to already; the rows are tried in order. A seat people.yml names as a person's deputy's (core.deputies)
is never lent: its subscription acts for that person alone (STK-4843).
A move (`move`) puts a seat's agents on the subscription of seat `onto` (onto their own seat, it gives them back):
what a seat is, decided here (STK-3623): the key in an agent's env (`SEAT_VARIABLE`), read from the file `<onto>.token`
among those MANDATELY_SEAT_TOKENS names on the watch's machine (`key`), never from the repository or the ledger, and a
`seat` attribute in its telemetry (`TELEMETRY`, `seated`) that names `onto`. The agents of routing.yml's `other_seat`
run on their runtime's own login, so a move onto it takes the key away unless a file holds one for it. The board only
sets and removes those keys in each agent's env, every other key as it is (its `update_agent` `env`, the `agents`
capability, adapters/base.py), and the key goes to the board and nowhere else. The agents are the board's that
routing.yml puts on the seat (`seat_of`, by their names on the board or the names people.yml's aliases give their ids),
never a guess from the words in a name (STK-3100: a hand return that matched a word in agents' names found none once
they had plain names). A board without the `agents` capability lends nothing, and the pass line says so. A lend is
recorded on the lender's row (state `lent`, rule `seats.lent`, `data.lent` {to, until, at}). While it stands, the
borrowed agents are not held by their own seat's limit: their runs are stamped with the lender's seat (core.engine reads
`at`), so a limit they hit is the lender's, which then holds the lender's own agents and the borrowed ones alike. The
runs their own limit stopped run again on the lend's pass. At the borrower's reset, or once the row is gone from
routing.yml, the agents go back (rule `seats.returned`), and a seat given back before its reset is held again until
then.

Nothing here posts on the board; the pass line (core.watch) names each seat held and each lend.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Mapping, Sequence
from zoneinfo import ZoneInfo

from mandately.adapters.base import offers
from mandately.core import deputies
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicySet
from mandately.core.reads import mine, peek

KIND = "seat"                   # a seat's row: `seat:<name>`
PREFIX = "seat:"
FREE, LIMITED, LENT = "free", "limited", "lent"
LIMIT, LIMITED_RULE, RESET = "seats.limit", "seats.limited", "seats.reset"
RERUN, LENT_RULE, RETURNED = "seats.rerun", "seats.lent", "seats.returned"
BOT = Actor("mandately", "Mandately", "bot")
UTC = timezone.utc
FALLBACK = timedelta(hours=5)   # a limit whose reset cannot be read holds this long (the control plane's)
STALE = timedelta(days=1)       # a stopped run whose reset passed longer ago than this does not run again
SETTING = "MANDATELY_SEAT_TOKENS"   # the files of the seats' keys, `<seat>.token` each, `:`-separated full paths
SEAT_VARIABLE = "CLAUDE_CODE_OAUTH_TOKEN"    # the env key that holds the key of an agent's seat
TELEMETRY = "OTEL_RESOURCE_ATTRIBUTES"  # where a `seat` attribute names the seat, for the team's own usage telemetry
SEAT_ATTRIBUTE = re.compile(r"(^|,)\s*((?:[\w.-]+\.)?seat)=[^,]*")    # `seat=` or `<namespace>.seat=` in TELEMETRY

LIMIT_RE = re.compile(r"(?:hit|reached) your [\w\s-]*limit", re.I)    # a seat's or a model's
MODEL_LIMIT_RE = re.compile(r"(?:hit|reached) your (?:[\w-]+\s+)*?(?P<model>fable|opus|sonnet|haiku)\b[\w\s-]*limit",
                            re.I)
RESET_RE = re.compile(r"resets\s+(?:(?P<mon>[a-z]{3})[a-z]*\.?\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?"
                      r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)?\s*(?:\((?P<tz>[^)]+)\))?", re.I)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


# --- reading a limit from a run's error (the control plane's tools/usage_limit.py) ---------------------------------
def read_reset(error: str, failed_at: datetime) -> datetime | None:
    """The reset a usage-limit error names (+2 min), or None when it names none that can be read. failed_at: aware."""
    m = RESET_RE.search(error or "")
    if not m:
        return None
    try:
        tz = ZoneInfo(m["tz"].strip()) if m["tz"] and m["tz"].strip().upper() != "UTC" else UTC
    except Exception:  # noqa: BLE001 - a zone the machine does not know reads as UTC
        tz = UTC
    h, mi = int(m["h"]), int(m["m"] or 0)
    if m["ap"]:
        h = h % 12 + (12 if m["ap"].lower() == "pm" else 0)
    if h > 23 or mi > 59:
        return None
    local = failed_at.astimezone(tz)
    if m["mon"] and m["mon"].lower()[:3] in MONTHS:
        cand = datetime(local.year, MONTHS.index(m["mon"].lower()[:3]) + 1, int(m["day"]), h, mi, tzinfo=tz)
        if cand < local - timedelta(days=1):
            cand = cand.replace(year=cand.year + 1)
    else:
        cand = local.replace(hour=h, minute=mi, second=0, microsecond=0)
        if cand <= local:
            cand += timedelta(days=1)
    cand = cand.astimezone(UTC)
    if not failed_at <= cand <= failed_at + timedelta(days=8):
        return None
    return cand + timedelta(minutes=2)


def model_limit(error: str) -> str | None:
    """The model a model's own usage limit names ("Fable"), or None: no limit, or a seat's."""
    m = MODEL_LIMIT_RE.search(error or "")
    return m["model"].capitalize() if m else None


def stopped(row: Row) -> bool:
    """Did this finished run stop on a usage limit, a seat's or a model's?"""
    return row.kind == "run" and bool(LIMIT_RE.search(str(row.data.get("error") or "")))


def _ended(row: Row) -> datetime:
    return row.closed or row.updated


# --- the seats' rows -----------------------------------------------------------------------------------------------
def _row(seat: str, ledger: Ledger) -> Row | None:
    return ledger.get(f"{PREFIX}{seat}")


def _until(d: dict | None) -> datetime | None:
    return datetime.fromisoformat(d["until"]) if d and d.get("until") else None


def limit_of(seat: str | None, ledger: Ledger, now: datetime) -> datetime | None:
    """The reset of the limit the seat sits out at `now`, or None."""
    row = _row(seat, ledger) if seat else None
    until = _until(row.data.get("limit")) if row is not None else None
    return until if until and until > now else None


def lend_to(seat: str, ledger: Ledger) -> tuple[str, dict] | None:
    """(the lender, its lend {to, until, at}) while a seat runs the agents of `seat`, else None."""
    for row in ledger.rows(kind=KIND):
        lent = row.data.get("lent")
        if lent and lent.get("to") == seat:
            return row.id.removeprefix(PREFIX), lent
    return None


def on(seat: str | None, ledger: Ledger) -> str | None:
    """The seat whose subscription the agents of `seat` run on now: the lender while one is lent to it."""
    if not seat:
        return seat
    lent = lend_to(seat, ledger)
    return lent[0] if lent else seat


def held(seat: str | None, ledger: Ledger, now: datetime) -> datetime | None:
    """The reset until which the agents of `seat` get no new work, or None: the limit of the seat they run on."""
    return limit_of(on(seat, ledger), ledger, now)


def at(seat: str | None, ledger: Ledger, when: datetime) -> str | None:
    """The seat a run of an agent of `seat` that started at `when` used: the lender of a lend to `seat` that stood
    then, else `seat`. core.engine stamps it on the run's row, so a limit hit on a lent seat is the lender's."""
    if not seat:
        return seat
    for row in ledger.rows(kind=KIND):
        last = None
        for t in ledger.transitions(row.id):
            if t.rule in (LENT_RULE, RETURNED) and t.at <= when and (last is None or t.at >= last.at):
                last = t
        lender = row.id.removeprefix(PREFIX)
        if last is not None and last.rule == LENT_RULE and last.data.get("to") == seat:   # the lender's own row
            return lender
    return seat


def _state(row: Row) -> str:
    return LENT if row.data.get("lent") else LIMITED if row.data.get("limit") else FREE


def _put(seat: str, ledger: Ledger, now: datetime) -> Row:
    row = _row(seat, ledger)
    if row is None:
        row = Row(id=f"{PREFIX}{seat}", kind=KIND, state=FREE, opened=now, updated=now, data={"seat": seat})
    return row


def _move(row: Row, ledger: Ledger, at_: datetime, event: str, rule: str, reason: str,
          data: dict | None = None) -> None:
    """Keep the row's state from its data, and record the change once (by its event id), with `data` (a lend: the seat
    it is to)."""
    was = row.state
    row.state, row.updated = _state(row), max(row.updated, at_)
    ledger.put(row)
    ledger.record(Transition(row.id, at_, row.state, BOT.id, BOT.type, from_state=was, event=event, verdict="record",
                             rule=rule, reason=reason, data=data or {}))


def _clock(when: datetime, policy: PolicySet) -> str:
    from mandately.core import control      # control's clock, read at call time
    return control.clock(when, policy.tz)


# --- one pass -----------------------------------------------------------------------------------------------------
@dataclass
class Result:
    lines: list[str] = field(default_factory=list)      # each seat held and each lend, for the pass line
    rerun: int = 0                                      # stopped runs started again
    failed: list[str] = field(default_factory=list)     # writes the board refused, tried again: one sentence each


def record(policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Record each run that stopped on a usage limit once, a seat's limit on its row, and each reset that has come."""
    for r in peek(ledger, "run"):
        if r.closed is None or "limit" in r.data or not stopped(r):
            continue
        r = mine(ledger, r)
        error, ended = str(r.data.get("error") or ""), _ended(r)
        model = model_limit(error)
        seat = None if model else r.data.get("seat")
        until = read_reset(error, ended) or ended + FALLBACK
        r.data["limit"] = {"seat": seat, "model": model, "until": until.isoformat()}
        ledger.put(r)
        who = f"the {seat} seat's" if seat else f"its model's ({model})" if model else "its"
        then = f"Its seat's agents get no new items until {_clock(until, policy)}, and it" if seat else "It"
        ledger.record(Transition(r.id, ended, r.state, BOT.id, BOT.type, from_state=r.state,
                                 event=f"seat:limit:{r.id}", verdict="record", rule=LIMIT,
                                 reason=f"The run stopped on {who} usage limit. {then} runs again once after the "
                                        "reset."))
        if not seat or until <= now:
            continue                            # no seat, or a limit read after its reset: nothing to hold
        row = _put(seat, ledger, ended)
        was = _until(row.data.get("limit"))
        if was is not None and was >= until:
            continue                            # a limit already recorded holds as long
        row.data["limit"] = {"until": until.isoformat(), "since": ended.isoformat(), "run": r.id}
        _move(row, ledger, ended, f"seat:limited:{seat}@{until.isoformat()}", LIMITED_RULE,
              f"The {seat} seat is at its usage limit until {_clock(until, policy)} (the run {r.id} stopped on it): "
              "its agents get no new items until then.")
    for row in list(ledger.rows(kind=KIND)):
        until = _until(row.data.get("limit"))
        if until is not None and until <= now:
            row.data.pop("limit")
            seat = row.id.removeprefix(PREFIX)
            _move(row, ledger, until, f"seat:reset:{seat}@{until.isoformat()}", RESET,
                  f"The {seat} seat's usage limit reset: its agents get new items again.")


def _idle(seat: str, ledger: Ledger) -> bool:
    """No run on the seat is going."""
    return not any(r.closed is None and r.data.get("seat") == seat for r in ledger.rows(kind="run"))


def on_seat(board, policy: PolicySet, seat: str) -> list[str]:
    """The board's ids of the agents whose runs use seat `seat`, by routing.yml (`seat_of`): their names on the board,
    or the names people.yml's aliases give their ids, as core.engine stamps a run's seat."""
    return [str(a["id"]) for a in board.agents() if a.get("id") and policy.routing.seat_of(
        str(a.get("name") or ""), policy.person(str(a.get("actor") or ""))) == seat]


# --- a move: what a seat is (the control plane's tools/lend_ops.py `seat_envs`, `seat_lend_envs` and `apply`) ------
def files(setting: str | None) -> list[Path]:
    """The key files MANDATELY_SEAT_TOKENS names, `:`-separated."""
    return [Path(p.strip()) for p in (setting or "").split(":") if p.strip()]


def key(seat: str, keys: Sequence[Path], own_login: bool = False) -> str | None:
    """The key of seat `seat` from its file `<seat>.token` among `keys`; None for the runtime's own login (`own_login`,
    the seat is routing.yml's `other_seat`, and no file). Raises LookupError when there is no key to read."""
    found = [p for p in keys if p.name == f"{seat}.token"]
    if not found:
        if own_login:
            return None
        raise LookupError(f"no key for the {seat} seat: {SETTING} names no {seat}.token" if keys
                          else f"no key for the {seat} seat: {SETTING} names no file")
    try:
        got = found[0].read_text().strip()
    except OSError as e:
        raise LookupError(f"the {seat} seat's key in {found[0]} could not be read ({e.strerror})") from e
    if not got:
        raise LookupError(f"{found[0]} holds no key for the {seat} seat")
    return got


def seated(onto: str, seat_key: str | None) -> Callable[[Mapping[str, str]], dict[str, str | None]]:
    """What a move onto seat `onto` sets in an agent's env, given its env as the board shows it (a value the board hides
    left out): the seat's key, or none for the runtime's own login (`seat_key` None), and its telemetry's `seat`
    attribute renamed `onto`, where the board shows it."""
    def change(env: Mapping[str, str]) -> dict[str, str | None]:
        out: dict[str, str | None] = {SEAT_VARIABLE: seat_key}
        attrs = env.get(TELEMETRY)
        if isinstance(attrs, str):
            out[TELEMETRY] = SEAT_ATTRIBUTE.sub(rf"\1\2={onto}", attrs)
        return out
    return change


def move(board, onto: str, agents: Sequence[str], keys: Sequence[Path], own_login: bool = False) -> None:
    """Run the agents `agents` (board ids) on seat `onto`'s subscription from now: its key (`key`) and its name in their
    telemetry (`seated`), set in each agent's env by the board's `update_agent`. Nothing is read for no agent."""
    if not agents:
        return
    change = seated(onto, key(onto, keys, own_login))
    for agent in agents:
        board.update_agent(agent, env=change)


def lend(board, policy: PolicySet, ledger: Ledger, now: datetime, out: Result, keys: Sequence[Path] = ()) -> bool:
    """Give back each lend that is over, then lend by routing.yml's `lend` rows, each seat's key from its file among
    `keys` (MANDATELY_SEAT_TOKENS). False when the board's writes are off or it cannot move seats (nothing more is tried
    this pass)."""
    rows = policy.routing.lend if policy.routing is not None else ()
    moves = offers(board, "agents")
    for row in list(ledger.rows(kind=KIND)):
        lent = row.data.get("lent")
        if not lent:
            continue
        lender, to, until = row.id.removeprefix(PREFIX), lent["to"], _until(lent)
        kept = any(x.lender == lender and x.to == to for x in rows)
        if kept and until is not None and until > now:
            continue
        if not moves:
            out.lines.append(f"The {lender} seat still runs the {to} seat's agents: your board cannot move them back.")
            continue
        try:
            move(board, to, on_seat(board, policy, to), keys, own_login=to == policy.routing.other_seat)
        except NotImplementedError:
            return False
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again next pass
            out.failed.append(f"The {to} seat's agents were not moved back from the {lender} seat: "
                              f"{str(err).rstrip('.')}")
            continue
        row.data.pop("lent")
        then = "its limit has reset" if not until or until <= now else \
            f"the lend row is gone from routing.yml, and its own limit stands until {_clock(until, policy)}"
        _move(row, ledger, now, f"seat:returned:{lender}>{to}@{now.isoformat()}", RETURNED,
              f"The {to} seat's agents are back on the {to} seat: {then}.")
    kept = deputies.seats(policy)               # a deputy's seat is its person's alone: never lent (core.deputies)
    for rule in rows:
        if rule.lender in kept:
            continue
        until = limit_of(rule.to, ledger, now)
        lender = _row(rule.lender, ledger)
        if until is None or until - now > timedelta(hours=rule.max_hours) or lend_to(rule.to, ledger) or \
                limit_of(rule.lender, ledger, now) or (lender is not None and lender.data.get("lent")) or \
                not _idle(rule.lender, ledger):
            continue                            # not at a short limit, lent to already, or the lender is not free
        if not moves:
            out.lines.append(f"The {rule.to} seat is at its usage limit until {_clock(until, policy)}. Nothing is "
                             f"lent: your board cannot move a seat's agents, which {rule.name} needs.")
            continue
        agents: list[str] = []
        try:
            agents = on_seat(board, policy, rule.to)
            if not agents:
                raise LookupError(f"no agent on your board is on the {rule.to} seat by routing.yml")
            move(board, rule.lender, agents, keys, own_login=rule.lender == policy.routing.other_seat)
        except NotImplementedError:
            return False
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again next pass
            if agents:              # what a lend that failed part way moved goes back, as no row says it is lent
                try:
                    move(board, rule.to, agents, keys, own_login=rule.to == policy.routing.other_seat)
                except Exception:  # noqa: BLE001 - said below; the agents moved stay until a later move
                    pass
            out.failed.append(f"The {rule.lender} seat was not lent to the {rule.to} seat: {str(err).rstrip('.')}")
            continue
        row = _put(rule.lender, ledger, now)
        row.data["lent"] = {"to": rule.to, "until": until.isoformat(), "at": now.isoformat()}
        _move(row, ledger, now, f"seat:lent:{rule.lender}>{rule.to}@{now.isoformat()}", LENT_RULE,
              f"The {rule.to} seat is at its usage limit until {_clock(until, policy)}: its agents run on the "
              f"{rule.lender} seat until then, by {rule.name}, and go back by themselves.", {"to": rule.to})
    return True


def due(r: Row, policy: PolicySet, ledger: Ledger, now: datetime,
        levers=None) -> tuple[bool, str | None]:
    """Whether a stopped run runs again now: (may it now, why it never will, or None while it may later). Once its seat
    or its own reset is free, the one rule for every run Mandately stops (core.control `again`, `levers` read from the
    ledger without them): the control issue's `hold`, `stop` or `pause` and a `hold` on its tree hold it while they
    stand (STK-3669's run was started again at 00:02:30Z on 2026-11-19 under the owner's pause of 11-18 14:11Z), and
    its issue closed or a newer run of its agent there settles it."""
    lim = r.data["limit"]
    until = _until(lim)
    if (lim.get("seat") and held(lim["seat"], ledger, now)) or (not lim.get("seat") and until and until > now):
        return False, None                      # its seat still sits out a limit, or its own reset has not come
    from mandately.core import control           # it reaches this module through core.asks
    lv = levers or control.levers(control.at_issue(ledger), ledger)
    go, never = control.again(str(r.data.get("request") or ""), str(r.data.get("agent") or ""), r.opened, policy,
                              ledger, lv, own=r.id)
    if not go:
        return go, never
    if until and now - until > STALE:
        return False, f"its limit reset at {_clock(until, policy)}, over a day ago"
    return True, None


def rerun(board, policy: PolicySet, ledger: Ledger, now: datetime, out: Result) -> None:
    """Start each stopped run again once it is due (the module docstring), or settle it once it never will be."""
    from mandately.core import control           # it reaches this module through core.asks
    again, levers = offers(board, "runs"), control.levers(control.at_issue(ledger), ledger)
    for r in peek(ledger, "run"):
        if not r.data.get("limit") or r.data["limit"].get("rerun"):
            continue
        r = mine(ledger, r)                     # the row to change, and its `limit` with it
        lim = r.data["limit"]
        go, never = due(r, policy, ledger, now, levers)
        ref, job = str(r.data.get("request") or ""), str(r.data.get("job_id") or "")
        if never is None and go and (not ref or not job):
            never = "it names no issue or no run to start again"
        if never is not None:
            lim["rerun"] = f"not: {never}"
            ledger.put(r)
            ledger.record(Transition(r.id, now, r.state, BOT.id, BOT.type, from_state=r.state,
                                     event=f"seat:rerun:{r.id}", verdict="record", rule=RERUN,
                                     reason=f"The run {job or r.id} does not run again: {never}."))
            continue
        if not go or not again:
            continue
        try:
            board.rerun(ref, job)
        except NotImplementedError:
            return
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again next pass
            out.failed.append(f"The run {job} on {ref} was not started again after its usage limit: "
                              f"{str(err).rstrip('.')}")
            continue
        lim["rerun"] = now.isoformat()
        ledger.put(r)
        ledger.record(Transition(r.id, now, r.state, BOT.id, BOT.type, from_state=r.state,
                                 event=f"seat:rerun:{r.id}", verdict="record", rule=RERUN,
                                 reason=f"Started the run {job} on {ref} again: its usage limit has reset."))
        out.rerun += 1


def run(board, policy: PolicySet, ledger: Ledger, now: datetime, keys: Sequence[Path] = ()) -> Result:
    """One pass, before dispatch: record the limits and resets (always), then, with a board (the watch gives it where
    the gate writes `dispatch`, core.writing), give back and make lends, with the seats' keys from the files `keys`
    (`files`), and start the stopped runs that are due. `board` None: the ledger alone."""
    out = Result()
    record(policy, ledger, now)
    if board is not None and lend(board, policy, ledger, now, out, keys):
        rerun(board, policy, ledger, now, out)
    for row in ledger.rows(kind=KIND):
        seat = row.id.removeprefix(PREFIX)
        until, lent = limit_of(seat, ledger, now), row.data.get("lent")
        if lent:
            out.lines.append(f"The {seat} seat runs the {lent['to']} seat's agents until "
                             f"{_clock(_until(lent), policy)}.")
        if until is not None and not lend_to(seat, ledger):
            out.lines.append(f"The {seat} seat is at its usage limit until {_clock(until, policy)}: its agents get "
                             "no new items until then.")
    return out


def waiting(ledger: Ledger) -> list[Row]:
    """The stopped runs not settled yet: each runs again once after its reset."""
    return [r for r in ledger.rows(kind="run") if (r.data.get("limit") or {}) and not r.data["limit"].get("rerun")]
