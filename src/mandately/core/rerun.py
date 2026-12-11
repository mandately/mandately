# SPDX-License-Identifier: BUSL-1.1
"""Rerun (STK-3111, board 24's Problem row): an agent's run that failed on the model's sign-in (core.intake `signin`),
started again on a person's ask, once the sign-in is proven.

The owner asks on the Inbox (`POST /api/rerun`, cli/inbox.py). `ask` keeps it as the mark `rerun:<issue>`, about the
failure the issue's row holds (its event), with who asked and when, and records `rerun.asked` on the issue's row as that
person. Nothing starts then: the stack's page runs beside the ledger, and the sign-in is on the daemon's machine.

`mand ready --rerun` runs there, as the schedule's job `rerun`, every minute. With no ask waiting it reads nothing more
and spends nothing. With one or more, it reads the rules and the board first, so a turn is spent only where a run can
start, then proves Claude Code's sign-in once, as `mand ready` does (cli/ready.py `signin`: one short Claude Code turn
in the daemon's environment), and `settle` acts on its answer:
- proven: each asked run starts again through the board, with the wake core.reactions uses (a comment that mentions
  the agent), and `rerun.started` is recorded as the person who asked;
- anything else (refused, signed out, or no answer the check can read): nothing starts, `rerun.failed` is recorded as
  the person with the check's own words, and the problem stays on the Inbox with them, for a new Rerun.
A wake the board did not take, the board's `dispatch` writes off, a `pause` or `stop` on the control issue, or a `hold`
on the issue start nothing either, and say so the same way. The problem itself stays until a run on the issue ends well
(core.intake clears it). An ask about a failure the issue no longer holds is dropped.

The proof before a run (STK-3115, board 27): any other run Mandately starts on an issue that holds the failure (an item
dispatch gives, a review or a Steward's request, a retried start, a run a pause or a usage limit stopped) waits for the
proof too. The watch's board is `gated`: each write that starts an agent's run on an issue (`STARTS`) asks `waits`
first, and while the issue's last failure is newer than the newest reading of the sign-in that read it (`proof`), or
that reading says the sign-in fails, the write raises `Waits`. Every caller already treats a write the board refused as
starting nothing and tries it again on its next pass, so nothing starts and the problem stays on the Inbox. The proof
comes from the daemon's machine, kept on the ledger as the setup check's reading (cli/ready.py `record`): its job
`rerun` proves the sign-in once for each failure newer than the newest try (`unproven`), and its job `signin` every
hour. A try is a reading from a machine that could make the turn (`tried`), read or not; a check where no daemon runs,
such as the one Integrations' Check again runs on the stack, is neither a try nor a proof, so it never stands in for
the daemon's. A run the board starts on its own, on a person's comment or assignment, is the board's, and the gate
cannot precede it.
"""
from __future__ import annotations

import json
import operator
from dataclasses import dataclass, field
from datetime import datetime, timezone

from mandately.adapters.base import (CAPABILITIES, CORE, DECLARED, DECLARED_READS, Board, WritesOff, methods,
                                      offers)
from mandately.core import agents as core_agents, commands, control, engine
from mandately.core.ledger import Ledger, Row, Transition

MARK = "rerun:"                         # `rerun:<issue>` -> the ask and what came of it, as JSON
ASKED, STARTED, FAILED = "rerun.asked", "rerun.started", "rerun.failed"
PROOF = "ready:"                        # the setup check's readings, a mark per machine (cli/ready.py `record`)
STARTS = ("assign", "wake", "rerun")    # the board's writes that start an agent's run on an issue (adapters/base.py)
POSTS = ("comment", "reply", "wake", "comment_files")    # the board's writes that post a comment, returning its id


@dataclass(frozen=True)
class Rerun:
    """A person's ask to rerun the agent's run on `issue`, and what came of it: `state` asked, started or failed,
    `checked` when the sign-in check answered, `why` its words when nothing started."""
    issue: str
    of: str                             # the failure it is about: the signin event on the issue's row
    by: str                             # the board's id for the person (their email)
    name: str
    at: datetime
    agent: str
    state: str = "asked"
    checked: datetime | None = None
    why: str = ""

    def value(self) -> str:
        return json.dumps({"of": self.of, "by": self.by, "name": self.name, "at": self.at.isoformat(),
                           "agent": self.agent, "state": self.state,
                           "checked": self.checked.isoformat() if self.checked else None, "why": self.why},
                          sort_keys=True)

    @classmethod
    def read(cls, issue: str, raw: str) -> Rerun:
        d = json.loads(raw)
        return cls(issue, d["of"], d["by"], d["name"], datetime.fromisoformat(d["at"]), d.get("agent") or "",
                   d.get("state") or "asked", datetime.fromisoformat(d["checked"]) if d.get("checked") else None,
                   d.get("why") or "")

    @property
    def event(self) -> str:
        return f"{MARK}{self.issue}@{self.at.isoformat()}"


@dataclass
class Result:
    started: list[str] = field(default_factory=list)        # the issues whose run started again
    failed: list[str] = field(default_factory=list)         # "<issue>: <why>", each starting nothing


def _problem(ledger: Ledger, issue: str) -> tuple[Row, dict] | None:
    """The open issue's row and the sign-in failure it holds, or None."""
    row = ledger.get(f"board:{issue}")
    if row is None or row.closed is not None or not row.data.get("signin"):
        return None
    return row, row.data["signin"]


def of(ledger: Ledger, issue: str) -> Rerun | None:
    """The rerun asked for the failure the issue holds now; None when none was, or it was about an earlier one."""
    raw = ledger.marks(f"{MARK}{issue}").get(f"{MARK}{issue}")
    found = _problem(ledger, issue)
    if not raw or found is None:
        return None
    r = Rerun.read(issue, raw)
    return r if r.of == found[1].get("event") else None


def ask(ledger: Ledger, issue: str, by: str, name: str, now: datetime) -> Rerun:
    """`name` (`by`, the board's id for them) asks to rerun the run that failed on `issue`: kept as the mark and as
    `rerun.asked` on its row, as them. ValueError, in words a person reads, when there is nothing to rerun or a rerun
    waits already; nothing is recorded then."""
    found = _problem(ledger, issue)
    if found is None:
        raise ValueError(f"No run on {issue} failed on the sign-in, so there is nothing to rerun. Nothing was "
                         "recorded.")
    row, signin = found
    before = of(ledger, issue)
    if before is not None and before.state == "asked":
        raise ValueError(f"A rerun of {issue} waits already: {before.name} asked for it. It starts once the setup "
                         "check on the daemon's machine proves the sign-in.")
    r = Rerun(issue, str(signin.get("event") or ""), by, name, now, str(signin.get("agent") or "the agent"))
    ledger.set_mark(f"{MARK}{issue}", r.value())
    ledger.record(Transition(row.id, now, row.state, by, "person", from_state=row.state, event=f"{r.event}#asked",
                             verdict="record", rule=ASKED,
                             reason=f"{name} asked on the Inbox to rerun {r.agent}'s run, once the setup check "
                                    "proves the sign-in."))
    return r


def asked(ledger: Ledger) -> list[Rerun]:
    """The reruns that wait for the sign-in check, oldest first; a mark about a failure no longer there is dropped."""
    out = []
    for mark, raw in sorted(ledger.marks(MARK).items()):
        issue = mark.removeprefix(MARK)
        r = of(ledger, issue)
        if r is None:
            ledger.set_mark(mark, None)
        elif r.state == "asked":
            out.append(r)
    return sorted(out, key=lambda r: (r.at, r.issue))


def settle(board: Board | None, ledger: Ledger, proven: bool, why: str, now: datetime,
           control_issue: str | None = None, writes: bool = True) -> Result:
    """Act on the sign-in check's answer for every rerun that waits: `proven`, or `why` it was not. Each started run
    and each failure is recorded on the issue's row as the person who asked, and kept on its mark for the Inbox.
    `writes` is the board's `dispatch` writes."""
    res = Result()
    levers = control.levers(control_issue, ledger)
    people: list | None = None
    for r in asked(ledger):
        row, signin = _problem(ledger, r.issue)
        if not proven:
            _end(ledger, row, r, FAILED, now, why, res)
            continue
        stopped = _stopped(r, row, levers, ledger, writes)
        if stopped:
            _end(ledger, row, r, FAILED, now, stopped, res)
            continue
        if not offers(board, "runs"):
            _end(ledger, row, r, FAILED, now, "your board cannot start an agent's run from Mandately", res)
            continue
        who = signin.get("agent_id")
        if not who:                         # a failure recorded before the agent's id was kept: found by its name
            if people is None:
                try:
                    people = list(board.people())
                except Exception:  # noqa: BLE001 - an unread board names no agent: the ask starts nothing, said so
                    people = []
            found = core_agents.named(r.agent, people)
            who = found.id if found else None
        if not who:
            _end(ledger, row, r, FAILED, now, f"your board has no agent named {r.agent} to start", res)
            continue
        try:
            board.wake(r.issue, who, wake_text(r))
        except WritesOff:
            _end(ledger, row, r, FAILED, now, "your board's writes are off in connections.yml", res)
            continue
        except Exception as err:  # noqa: BLE001 - a wake the board refused starts nothing, in its words
            _end(ledger, row, r, FAILED, now, f"your board did not start the run ({err})", res)
            continue
        _end(ledger, row, r, STARTED, now, "", res)
    return res


def _stopped(r: Rerun, row: Row, levers: control.Levers, ledger: Ledger, writes: bool) -> str:
    """Why the run may not start now, though the sign-in works; "" when it may."""
    if not writes:
        return "your board's `dispatch` writes are off in connections.yml"
    if not levers.may_start(control.class_of(r.issue, ledger)):
        return f"a `{levers.mode}` on your control issue holds new runs"
    if engine.held(engine.lineage(row.id, row.data.get("parent"), ledger), ledger):
        return f"{r.issue} is on hold"
    return ""


def wake_text(r: Rerun) -> str:
    """The wake's words on the issue."""
    return (f"Your last run here failed on the model's sign-in. {r.name} asked for a rerun, and the setup check "
            "has proven the sign-in. Start again from where the failed run stopped.")


def _end(ledger: Ledger, row: Row, r: Rerun, rule: str, now: datetime, why: str, res: Result) -> None:
    started = rule == STARTED
    done = Rerun(r.issue, r.of, r.by, r.name, r.at, r.agent, "started" if started else "failed", now, why)
    ledger.set_mark(f"{MARK}{r.issue}", done.value())
    reason = (f"The setup check proved the sign-in, so {r.agent}'s run started again on {r.name}'s ask." if started
              else f"Nothing started on {r.name}'s ask: {why}.")
    ledger.record(Transition(row.id, now, row.state, r.by, "person", from_state=row.state,
                             event=f"{r.event}#{done.state}", verdict="record", rule=rule, reason=reason))
    if started:
        res.started.append(r.issue)
    else:
        res.failed.append(f"{r.issue}: {why}")


# --- the proof before a run (STK-3115) -----------------------------------------------------------------------------------
class Waits(Exception):
    """A run Mandately would start on an issue whose last run failed on the model's sign-in, before a proof since: it
    starts nothing, and the pass that asked tries again on its next."""


def _at(raw: str) -> datetime:
    at = datetime.fromisoformat(raw)
    return at if at.tzinfo is not None else at.replace(tzinfo=timezone.utc)


def _failed_at(signin: dict) -> datetime:
    """When the issue's run last failed on the sign-in: core.intake keeps the first failure and the last since."""
    return max(_at(signin["at"]), _at(signin.get("last") or signin["at"]))


NO_DAEMON = "no_daemon"                 # a piece's reason where no daemon runs (cli/ready.py REASONS)
NO_DAEMON_SAID = "no daemon runs on this machine"   # the same, in a reading kept before it had a reason (STK-3076)


def no_daemon(piece: dict) -> bool:
    """Whether a piece was read where no daemon runs (the stack, a laptop), so the check could not try it."""
    return piece.get("reason") == NO_DAEMON or piece.get("detail") == NO_DAEMON_SAID


def tried(piece: dict) -> bool:
    """Whether a reading of the sign-in tried it: one from a machine that could make the turn, read or not. Not one
    where no daemon runs (`no_daemon`), nor a piece the check skipped."""
    return piece.get("state") != "skipped" and not no_daemon(piece)


def readings(ledger: Ledger, read: bool = True) -> list[dict]:
    """Every machine's last try at Claude Code's sign-in (`tried`), newest first: {at, state, detail, where}. `read`:
    only the tries that read it (ok or missing), not one that could not (unread)."""
    out = []
    for raw in ledger.marks(PROOF).values():
        try:
            d = json.loads(raw)
            at = _at(d["at"])
        except (ValueError, TypeError, KeyError):
            continue
        for p in d.get("pieces") or []:
            if isinstance(p, dict) and p.get("key") == "signin" and tried(p) \
                    and (not read or p.get("state") in ("ok", "missing")):
                out.append({"at": at, "state": p.get("state"), "detail": str(p.get("detail") or ""),
                            "where": str(d.get("where") or "")})
    return sorted(out, key=lambda r: r["at"], reverse=True)


def proof(ledger: Ledger) -> dict | None:
    """The newest reading of the sign-in that read it, on any machine; None when none did."""
    return next(iter(readings(ledger)), None)


def waits(ledger: Ledger, issue: str) -> str:
    """Why a run Mandately would start on `issue` waits for the sign-in check, in words a person reads; "" when it may
    start: the issue holds no sign-in failure, or the newest reading since says the sign-in works."""
    found = _problem(ledger, issue)
    if found is None:
        return ""
    p = proof(ledger)
    if p is not None and p["at"] >= _failed_at(found[1]):
        return "" if p["state"] == "ok" else f"it waits for Claude Code's sign-in: the setup check says {p['detail']}"
    return (f"it waits for Claude Code's sign-in: a run on {issue} failed on it, and the setup check on the daemon's "
            "machine has not proven it since")


def unproven(ledger: Ledger) -> list[str]:
    """The open issues whose last sign-in failure is newer than every machine's last try at the proof (`tried`), read
    or not: what the daemon's machine proves the sign-in for, once each. A check where no daemon runs is no try, so it
    never stands in for the daemon's."""
    newest = next(iter(readings(ledger, read=False)), None)
    out = []
    for row in ledger.rows(kind="request"):
        signin = row.data.get("signin")
        if row.closed is None and signin and (newest is None or _failed_at(signin) > newest["at"]):
            out.append(row.id.removeprefix("board:"))
    return sorted(out)


class Gated(Board):
    """The board, with each write that starts an agent's run on an issue (`STARTS`) asking `waits` first: while the
    issue waits for the sign-in check, the write raises `Waits` and the board is never called. Every other member of
    the board contract (adapters/base.py: `name`, `writes`, `CORE`, `DECLARED`, `DECLARED_READS` and each capability's
    methods) is the board's own, passed on by name, so the gated board declares the board's capabilities and offers
    nothing the contract does not name; a declared member set on it (the watch's `signature`) is set on the board. Each
    comment it posts (`POSTS`) keeps its id as a core.commands POSTED mark, so the pass that reads it back takes no word
    from it (core.commands `unsaid`)."""

    def __init__(self, board, ledger: Ledger) -> None:
        self._board, self._ledger = board, ledger


def _member(name: str) -> property:
    return property(operator.attrgetter(f"_board.{name}"), lambda self, value: setattr(self._board, name, value))


def _passed(name: str):
    def call(self, *args, **kwargs):
        return operator.methodcaller(name, *args, **kwargs)(self._board)
    call.__name__ = name
    return call


def _started(name: str):
    def start(self, ref, *args, **kwargs):
        why = waits(self._ledger, str(ref))
        if why:
            raise Waits(why)
        return operator.methodcaller(name, ref, *args, **kwargs)(self._board)
    start.__name__ = name
    return start


for _name in ("name", "writes", *DECLARED):
    setattr(Gated, _name, _member(_name))
def _kept(call):
    def post(self, ref, *args, **kwargs):
        if got := call(self, ref, *args, **kwargs):
            self._ledger.set_mark(f"{commands.POSTED}{got}", str(ref))
        return got
    post.__name__ = call.__name__
    return post


for _name in (*CORE, *DECLARED_READS, *(m for c in CAPABILITIES for m in methods(c))):
    _call = _started(_name) if _name in STARTS else _passed(_name)
    setattr(Gated, _name, _kept(_call) if _name in POSTS else _call)


def gated(board, ledger: Ledger):
    """The watch's board, gated (`Gated`); None stays None."""
    return None if board is None else Gated(board, ledger)
