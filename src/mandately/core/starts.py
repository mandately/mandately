# SPDX-License-Identifier: BUSL-1.1
"""Checked starts: an assignment or a mention that should start an agent's run, and whether one did (STK-3040).

Mined from the control plane's `tools/mentions.py`: a mention that started no run showed no error, and
nobody could tell it had been missed (its gap f1ba5897, 2026-10-10). There the board's answer to the post says what
each mention did; Multica keeps no such answer, so here the evidence is the run itself, as the board reports it
(`run.started`, on the issue's `<issue>/runs/<task>` row).

Three moments expect a run of one agent on one issue:
- dispatch gives a planned item to an agent (core.dispatch): the agent it gave it to;
- an agent's comment mentions another agent: each agent the comment links to, as the board connection reads them
  (`mentions` on the comment event: [{id, name}], the actor ids it emits). A person's mention is theirs to follow;
- an ask's own issue is filed for a person's deputy, an agent (core.asks `on_child`, which wakes it): the deputy, from
  the filing (`issue.created`, with the assignee it was filed with).

Each is kept on the issue's row while it waits (`data.starts`, one entry per agent: who, how, since when, the event
that expected it). The numbers are lifecycle.yml `run.starts` (core.policy `Starts`): `within_min`, `retries` and
`every_min`. A pass of the watch, writes on or off, settles each entry once it is `within_min` old (`every_min` past
its last retry, after one), after the pass's events are recorded and before dispatch, so an item given in this pass
is first checked by a later one:
- a run of that agent on that issue opened since, or one still live then (the comment went to a run already working):
  it started, and the entry goes;
- the issue closed, or the item was given to someone else since: the entry goes;
- else the board is asked once (`runs_since`, a read a board may offer): a run queued or running now, or one that
  started since, counts as started (the control plane's PENDING: a run already queued takes the mention);
- else it started no run. That is recorded once on the issue's row (`starts.none`), and core.health shows it
  (`unstarted`) until a run starts or the issue closes. With the board's `dispatch` writes on, outside the watch week,
  with no `hold`, `pause` or `stop` standing (core.control) and the agent's seat not at its usage limit (core.seats),
  it is retried through the board's `wake` (one comment that mentions that agent alone), up to `retries` times, each
  recorded as `starts.retried` and kept on the entry (`retried`, the last one's time, and `tries`): no pass retries it
  past `retries`. The control plane dispatched a build with no run again 3 times, 20 minutes apart
  (policy/lifecycle.yml:523, `released.state.retry.20`). A retry the board refused is tried on the next pass, as a
  write dispatch could not make is.

A run that starts after the retry, or later for any reason, clears the entry and its health line.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mandately.adapters.base import offers
from mandately.core.events import Actor, Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core import deputies, seats
from mandately.core.policy import PolicySet
from mandately.core.reads import mine, peek

BOT = Actor("mandately", "Mandately", "bot")
KEY = "starts"                  # the row's entries: {agent id: {name, via, since, event, missed, retried, tries}}
NONE, RETRIED = "starts.none", "starts.retried"


@dataclass
class Result:
    missed: list[str] = field(default_factory=list)     # "<issue>: <agent>, by <via>", recorded this pass
    retried: int = 0                                    # of those and earlier ones, retried once through `wake`
    failed: list[str] = field(default_factory=list)     # retries the board did not take, tried again: "<issue>: <why>"


def expect(row: Row, agent: Actor, via: str, at: datetime, event: str, ledger: Ledger) -> None:
    """Keep on `row` that a run of `agent` should start there, from `at` on; an entry already waiting stays as it is."""
    starts = row.data.setdefault(KEY, {})
    if agent.id in starts:
        return
    starts[agent.id] = {"name": agent.name, "via": via, "since": at.isoformat(), "event": event, "missed": None,
                        "retried": None}
    ledger.put(row)


def heard(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger) -> None:
    """After the watch recorded `event` (its transition `t`): an agent's comment that mentions other agents expects a
    run of each, from the comment's time; an ask's own issue filed for a person's deputy expects its run, from the
    filing."""
    row = ledger.get(f"board:{event.ref}") if t is not None else None
    if row is None or row.closed is not None:
        return
    if event.kind == "issue.created" and row.data.get("assignee_type") == "agent" and policy.is_ask(row.data) and \
            (d := deputies.of_actor(policy, str(row.data["assignee"]))):
        expect(row, Actor(str(row.data["assignee"]), f"{d.person}'s deputy", "agent"), "assignment", event.at,
               event.id, ledger)
    if event.kind != "issue.comment" or event.actor.type != "agent" or event.data.get("edited"):
        return
    for m in event.data.get("mentions") or []:
        if isinstance(m, dict) and m.get("id") and m["id"] != event.actor.id:
            expect(row, Actor(str(m["id"]), str(m.get("name") or m["id"]), "agent"), "mention", event.at, event.id,
                   ledger)


def started(key: str, agent: str, since: datetime, policy: PolicySet, ledger: Ledger) -> bool:
    """Is there a run of `agent` on issue `key` on the ledger that opened at or after `since`, or was live then?"""
    who = policy.person(agent)
    for r in ledger.rows(kind="run"):
        if r.data.get("request") != key or policy.person(str(r.data.get("agent") or "")) != who:
            continue
        if r.opened >= since or r.closed is None or r.closed >= since:
            return True
    return False


def missed(ledger: Ledger) -> list[tuple[Row, dict]]:
    """Every entry recorded as having started no run, on an open issue, oldest miss first: (its row, the entry with
    its agent's id as `agent`)."""
    out = [(r, {**e, "agent": a}) for r in ledger.rows(kind="request", open_only=True) if r.closed is None
           for a, e in (r.data.get(KEY) or {}).items() if e.get("missed")]
    return sorted(out, key=lambda x: (x[1]["missed"], x[0].id, x[1]["agent"]))


def tries(e: dict) -> int:
    """How many times the entry was retried: an entry kept before `tries` has at most its one `retried`."""
    return int(e.get("tries") or (1 if e.get("retried") else 0))


def settle(board, policy: PolicySet, ledger: Ledger, now: datetime, retry: bool) -> Result:
    """Settle every entry `within_min` old or more, or `every_min` past its last retry (see above). `retry`: may this
    pass retry through the board's `wake` (the board's `dispatch` writes on, outside the watch week, no hold, pause or
    stop standing); an agent whose seat sits out a usage limit is retried on a pass after the reset."""
    res, rows = Result(), policy.run_starts
    for row in peek(ledger, "request"):
        if not row.data.get(KEY):
            continue
        row = mine(ledger, row)
        key = row.id.removeprefix("board:")
        before = json.loads(json.dumps(row.data[KEY]))
        starts = json.loads(json.dumps(row.data[KEY]))
        for agent, e in list(starts.items()):
            since = datetime.fromisoformat(e["retried"] or e["since"])
            if row.closed is not None or _given_away(row, agent, e, policy):
                del starts[agent]
                continue
            if now - since < timedelta(minutes=rows.every_min if e["retried"] else rows.within_min):
                continue
            if started(key, agent, since, policy, ledger) or _on_board(board, key, agent, since, policy):
                del starts[agent]
                continue
            if e["missed"] is None:
                e["missed"] = now.isoformat()
                _record(row, NONE, f"{key}#{KEY}:{agent}@{e['since']}", now, ledger,
                        f"{_what(key, e)} started no run.")
                res.missed.append(f"{key}: {e['name']}, by {e['via']}")
            n = tries(e) + 1
            if n <= rows.retries and retry and not _seat_held(agent, e, policy, ledger, now):
                why = _retry(board, key, agent, e, n, rows.retries)
                if why is None:
                    e["retried"], e["tries"] = now.isoformat(), n
                    _record(row, RETRIED, f"{key}#{KEY}:{agent}@{e['since']}#retried" + (f".{n}" if n > 1 else ""),
                            now, ledger, f"Woke {e['name']} on {key} once more, as no run started. Mandately retries "
                            "once only." if rows.retries == 1 else f"Woke {e['name']} on {key} again, as no run "
                            f"started: {n} of {rows.retries} times.")
                    res.retried += 1
                elif why:
                    res.failed.append(f"{key}: {why}")
        if starts == before:
            continue
        if starts:
            row.data[KEY] = starts
        else:
            row.data.pop(KEY)
        ledger.put(row)
    return res


def _given_away(row: Row, agent: str, e: dict, policy: PolicySet) -> bool:
    """An assignment's entry ends when the item is given to someone else (or nobody) since."""
    if e["via"] != "assignment":
        return False
    now = row.data.get("assignee")
    return now is not None and policy.person(str(now)) != policy.person(agent)


def _on_board(board, key: str, agent: str, since: datetime, policy: PolicySet) -> bool:
    """Does the board say a run of `agent` on `key` is queued or running, or started at or after `since`? A board
    without the `runs` capability, or one that cannot answer, says no: the entry is a miss, as the control plane's
    `pending`."""
    if not offers(board, "runs"):
        return False
    try:
        return policy.person(agent) in {policy.person(a) for a in board.runs_since(key, since)}
    except Exception:  # noqa: BLE001 - unread is not started: a false miss costs one retry
        return False


def _seat_held(agent: str, e: dict, policy: PolicySet, ledger: Ledger, now: datetime) -> bool:
    """Does the agent's seat (routing.yml) sit out a usage limit (core.seats)? Its retry waits for the reset, as
    dispatch's items do."""
    seat = policy.routing.seat_of(e["name"], policy.person(agent)) if policy.routing is not None else None
    return bool(seat) and seats.held(seat, ledger, now) is not None


def _retry(board, key: str, agent: str, e: dict, n: int = 1, of: int = 1) -> str | None:
    """Wake `agent` on `key` once more, the `n`th of `of` retries, on a pass whose gate lets it (`settle`'s `retry`:
    core.writing, the `runs` capability included): None when the board took it; "" when this board cannot, so nothing
    changes; else why the board refused it."""
    try:
        board.wake(key, agent, text(key, e, n, of))
    except NotImplementedError:
        return ""
    except Exception as err:  # noqa: BLE001 - a retry the board refused is tried again on the next pass
        return str(err)
    return None


def text(key: str, e: dict, n: int = 1, of: int = 1) -> str:
    """The retry's comment, to the agent: what started no run, and that this is the one retry, or the `n`th of `of`."""
    lead = f"{key} was given to you" if e["via"] == "assignment" else f"You were mentioned on {key}"
    return f"{lead} at {_at(e['since'])}, and no run of yours started. " + (
        "Mandately wakes you once more, and only this once." if of == 1 else
        f"Mandately wakes you again, {n} of {of} times.")


def _what(key: str, e: dict) -> str:
    """What expected the run, as the record says it."""
    if e["via"] == "assignment":
        return f"Giving {key} to {e['name']} at {_at(e['since'])}"
    return f"Mentioning {e['name']} on {key} at {_at(e['since'])}"


def _record(row: Row, rule: str, event: str, now: datetime, ledger: Ledger, reason: str) -> None:
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=event,
                             verdict="record", rule=rule, reason=reason))


def _at(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H:%M UTC on %-d %B %Y")
