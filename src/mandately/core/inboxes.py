# SPDX-License-Identifier: BUSL-1.1
"""Each person's board Inbox kept in step with the ledger (STK-3042 B35, in place of the control plane's inbox
keeper): in one direction, the ledger decides and the board follows; nothing a person does on the board changes the
ledger here.

What waits on a person is what the stack's Inbox shows them (cli/inbox.py `shown`: its items now and those that settle
on their own), and an open issue the ledger shows assigned to them. On the board, an owner's Inbox holds asks only
(`asked`): what waits on them there is each open ask to them (the issue it is on, and its own ask issue) and an ask
issue for them; their steps, host-session work, releases and the rest are rows of the stack's Inbox alone. A pass with
every board write on, outside the watch week, ends with the keeper (`run`), given each person's own board
(`Keep.people`) and that reading (`Keep.shown`):

1. An ask that closed (answered, held, or moved on before an answer, its work closed or cancelled among them;
   core.asks) is settled once, at the first pass that sees it closed: its own ask issue, when it was posted on one
   (core.asks `on_child`), is closed with the board's `close_issue`; each person it asked who holds its issue on the
   board is unassigned, unless another ask on that issue still asks them, the issue is their step, or they assigned it to themselves (a person's own choice is never
   undone: on 2026-11-12 the first pass took STK-151, the control issue, from the owner, who had held it since
   October), and each person it asked is unsubscribed from the issue once it no longer waits on them. The ask's row keeps what was done (`data.inbox`), with one `ask.inbox` transition when it
   changed the board, so it is settled once. A write the board refused leaves it unsettled, and the next pass tries
   again, for a day (`SETTLE`). The ask's own issue is closed with the person leaving it in the same step (the control
   plane's `close_child`: done and unassigned), under the same guard, unless an open ask was asked on it again since
   (`asked_again`, core.watch `_check_asks`): that issue stays open and theirs. An ask settled before that (its issue
   closed, its person still on it) is caught once from its own row, whenever it was settled (`_left_behind`): the
   ledger does not hold who an ask issue Mandately filed is assigned to, so only the ask's row names the issue and the
   person.
2. Assigned to the owner means they must act, and nothing else is assigned to them (STK-3435, the control plane's
   rule, its README "Inbox = asks only"): an open issue the ledger shows assigned to an owner (people.yml `owner`) that
   is not an ask issue (core.asks `is_issue`), and an open step of theirs (a step filed assigned, before steps were
   filed unassigned), is unassigned on the board, unless they assigned it to themselves (the same guard as step 1).
   Their step, their host-session work and the rest stay rows of the stack's Inbox (cli/inbox.py), never an
   assignment. Each assignment is tried once (`data.inbox_kept`, the assignment it read); a write the board refused
   is tried again on the next pass, and an unassignment is one `inbox.unassigned` transition on the issue's row.
   They are unsubscribed from it too, as from any issue that no longer waits on them. The same step takes a closed ask
   issue (core.asks `is_issue`) from whoever still holds it, an owner or anyone else: a closed ask issue is assigned to
   nobody. That is the one catch-up, with the same mark and guard, never a second sweep: the ones closed before `settle`
   unassigned the ask's own issue are taken once, and listed with the asks that closed (`Result.unassigned`).
3. Each person whose own board token the server holds: each row of their Inbox not archived yet, on an issue that does
   not wait on them, is archived with their token, and they are unsubscribed from that issue. An issue with a row from
   the last `OVERLAP` waits for the next pass, since its event may not be on the ledger yet and Multica may archive an
   issue's rows together. MANDATELY_INBOX_TOKENS names the files that hold the tokens, one each (`files`), which
   `mand up` mounts read-only for the stack's watch alone; a token goes to the watch's board server and nowhere else.
   Its person is the account the board says it belongs to, never a file's name, and only the owner and a person
   people.yml gives a right has an Inbox kept (`has_right`).

An issue a person was unassigned from on this pass no longer waits on them for that assignment alone (`ASSIGNED`: the
Inbox's items there only because they hold the issue), so its rows are archived on the same pass. A person whose token
the server does not hold keeps their own Inbox rows: only steps 1 and 2 reach them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Collection, Mapping

from mandately.adapters.base import Board, WritesOff, offers
from mandately.core import asks, steps
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicySet

SETTING = "MANDATELY_INBOX_TOKENS"  # the files of the people's own board tokens, which `mand up` carries to the watch
OVERLAP = timedelta(minutes=1)      # the watch's re-read (core.watch): a row this new may come from an unrecorded event
SETTLE = timedelta(days=1)          # how long a closed ask is tried again when the board refused a write
CLOSED = ("answered", "held", "moved")      # a posted ask that is over (a `withdrawn` one was never posted)
ASSIGNED = frozenset({"stray", "ask_issue"})    # the Inbox's items there only because the person holds the issue
RULE = "ask.inbox"
UNASSIGNED = "inbox.unassigned"     # the rule on an issue's row once step 2 took it from the owner
KEPT = "inbox_kept"                 # on an issue's row: the owner's assignment step 2 read, so it is tried once


@dataclass(frozen=True)
class Keep:
    """What the keeper needs beside the watch's board: each person's own board (`people`: their id in people.yml ->
    the board as their own token reads and writes it), and what the stack's Inbox shows a person (`shown`: person ->
    {issue: the kinds of its items})."""
    people: Mapping[str, object]
    shown: Callable[[str], Mapping[str, Collection[str]]]


@dataclass
class Result:
    unassigned: list[str] = field(default_factory=list)     # "<issue>: <person>", as an ask there closed
    unheld: list[str] = field(default_factory=list)         # "<issue>: <owner>": not an ask, so not theirs to hold
    unsubscribed: list[str] = field(default_factory=list)   # "<issue>: <person>"
    archived: list[str] = field(default_factory=list)       # "<issue>: <person>": their Inbox rows there archived
    failed: list[str] = field(default_factory=list)         # what the board refused, tried again on the next pass


def run(board: Board, keep: Keep, policy: PolicySet, ledger: Ledger, now: datetime) -> Result:
    """Settle the asks that closed, unassign what is not the owner's to hold, then archive each person's Inbox rows that
    no longer wait on them (the module's three steps). A board that cannot write changes nothing."""
    k = _Keeper(board, keep, policy, ledger, now)
    try:
        k.settle()
        k.unhold()
        k.archive()
    except (WritesOff, NotImplementedError):
        pass                                    # writes are off, or this board cannot write: nothing more changes
    return k.res


class _Keeper:
    def __init__(self, board: Board, keep: Keep, policy: PolicySet, ledger: Ledger, now: datetime) -> None:
        self.board, self.keep, self.policy, self.ledger, self.now = board, keep, policy, ledger, now
        self.res = Result()
        self.gone: dict[str, set[str]] = {}         # person -> the issues they were unassigned from on this pass
        self._shown: dict[str, Mapping[str, Collection[str]]] = {}
        self._held: dict[str, set[str]] | None = None
        self._ids: dict[str, str] | None = None

    # --- reads ---------------------------------------------------------------------------------------------------
    def board_id(self, person: str) -> str | None:
        """The board's own actor id for a person people.yml names, None when they are no member of the board."""
        if self._ids is None:
            self._ids = {self.policy.person(a.id): a.id for a in self.board.people() if a.type == "person"}
        return self._ids.get(person)

    def waits(self, person: str) -> set[str]:
        """The issues that wait on `person` on the board now (the module's reading): an owner's asks, anyone else's
        Inbox in the stack; and what the ledger shows they hold."""
        if self._held is None:
            self._held = held(self.policy, self.ledger)
        gone = self.gone.get(person, set())
        if person in self.policy.owner:
            return asked(self.policy, self.ledger, person) | (self._held.get(person, set()) - gone)
        if person not in self._shown:
            self._shown[person] = self.keep.shown(person)
        shown = {ref for ref, kinds in self._shown[person].items() if not (ref in gone and set(kinds) <= ASSIGNED)}
        return shown | (self._held.get(person, set()) - gone)

    # --- 1. the asks that closed ---------------------------------------------------------------------------------
    def settle(self) -> None:
        inbox, issues = offers(self.board, "inbox"), offers(self.board, "issues")
        if not inbox and not issues:
            return
        rows = list(self.ledger.rows(kind="ask"))
        asking = {(r.refs[0], p) for r in rows if r.closed is None and r.refs for p in r.data.get("who") or []}
        again = asked_again(rows)
        due = [r for r in rows if r.closed is not None and r.state in CLOSED and r.refs and "inbox" not in r.data
               and r.closed >= self.now - SETTLE]
        for row in sorted(due, key=lambda r: (r.closed, r.id)):
            ref = row.refs[0].removeprefix("board:")
            unit = self.ledger.get(row.refs[0])
            taken, dropped, left, failed = [], [], [], False
            child = str(row.data.get("child") or "") or None
            if child in again:
                child = None                    # asked on again (core.watch `_check_asks`): it stays open, theirs
            to = str(row.data.get("to") or "") or None
            if child and issues:       # the ask's own sub-issue closes with it (core.asks `on_child`)
                try:
                    self.board.close_issue(child)
                except NotImplementedError:
                    raise
                except Exception as err:  # noqa: BLE001 - one refused write never stops the pass
                    self.res.failed.append(f"{child}: closing the ask's issue: {err}")
                    failed = True
            for person in sorted({p for p in row.data.get("who") or [] if not self.policy.is_agent(p)}):
                bid = self.board_id(person)
                if bid is None:
                    continue
                if child and issues and inbox and not failed and person == (to or person):
                    try:                        # the person leaves the ask's own issue as it closes (cp/asks.py close_child)
                        if self.board.unassign(child, bid, own=False):
                            self.gone.setdefault(person, set()).add(child)
                            self.res.unassigned.append(f"{child}: {person}")
                            left.append(person)
                    except NotImplementedError:
                        raise
                    except Exception as err:  # noqa: BLE001 - one refused write never stops the pass
                        self.res.failed.append(f"{child}: unassigning {person}: {err}")
                        failed = True
                        continue
                if inbox and (row.refs[0], person) not in asking and not (unit and unit.kind == "step"):
                    try:
                        if self.board.unassign(ref, bid, own=False):
                            self.gone.setdefault(person, set()).add(ref)
                            self.res.unassigned.append(f"{ref}: {person}")
                            taken.append(person)
                    except NotImplementedError:
                        raise
                    except Exception as err:  # noqa: BLE001 - one refused write never stops the pass
                        self.res.failed.append(f"{ref}: unassigning {person}: {err}")
                        failed = True
                        continue
                if inbox and ref not in self.waits(person):
                    gone = self._unsubscribe(ref, person, bid)
                    failed = failed or gone is None
                    dropped += [person] if gone else []
            if not failed:
                self._settled(row, ref, taken, dropped, child if issues else None,
                              left if child and issues and inbox else None)
        if inbox:
            self._left_behind(rows, self.board.unassign)

    def _left_behind(self, rows: list[Row], unassign) -> None:
        """The asks settled before the person left the ask's own issue with it: each one's person (`to`, else each it
        asked) is taken from that issue once, whenever it was settled, under the same guard. The ledger does not hold
        who an ask issue Mandately filed is assigned to, so step 2 cannot find these: the ask's row names the issue and
        the person. `data.inbox.child_unassigned` keeps who left, so each is tried once; a write the board refused is
        tried again on the next pass."""
        again = asked_again(rows)
        for row in sorted(rows, key=lambda r: (r.closed or self.now, r.id)):
            done = row.data.get("inbox")
            child = str(row.data.get("child") or "") or None
            if row.closed is None or not isinstance(done, dict) or not child or done.get("closed") != child \
                    or "child_unassigned" in done or child in again:
                continue
            to = str(row.data.get("to") or "") or None
            left, failed = [], False
            for person in sorted({p for p in ([to] if to else row.data.get("who") or [])
                                  if not self.policy.is_agent(p)}):
                bid = self.board_id(person)
                if bid is None:
                    continue
                try:
                    if unassign(child, bid, own=False):
                        self.gone.setdefault(person, set()).add(child)
                        self.res.unassigned.append(f"{child}: {person}")
                        left.append(person)
                except NotImplementedError:
                    raise
                except Exception as err:  # noqa: BLE001 - one refused write never stops the pass
                    self.res.failed.append(f"{child}: unassigning {person}: {err}")
                    failed = True
            if failed:
                continue
            done["child_unassigned"] = left
            self.ledger.put(row)
            if left:
                self.ledger.record(Transition(row.id, self.now, row.state, asks.ASKER.id, asks.ASKER.type,
                                              from_state=row.state, event=f"{row.id}#inbox.child", verdict="record",
                                              rule=RULE, reason=f"Unassigned {_names(left)} from {child}, the ask's "
                                                                "own issue, closed when the ask was over."))

    def _settled(self, row: Row, ref: str, taken: list[str], dropped: list[str], closed: str | None = None,
                 left: list[str] | None = None) -> None:
        """Keep on the ask's row what settling it did (`left`: who left its own issue; None when this pass could not
        take anyone from it, so `_left_behind` still tries), and record it when it changed the board."""
        row.data["inbox"] = {"at": self.now.isoformat(), "unassigned": taken, "unsubscribed": dropped,
                             **({"closed": closed} if closed else {}),
                             **({"child_unassigned": list(left)} if left is not None else {})}
        self.ledger.put(row)
        if not taken and not dropped and not closed and not left:
            return
        places = [(left, closed), (taken, ref)]
        if left and taken and left == taken:
            places = [(taken, f"{closed} and {ref}")]
        said = ([f"closed {closed}"] if closed else []) \
            + [f"unassigned {_names(who)} from {where}" for who, where in places if who] \
            + ([f"unsubscribed {_names(dropped)}"] if dropped else [])
        said = [", ".join(said[:-1]) + " and " + said[-1] if len(said) > 1 else said[0]]
        said[0] = said[0][0].upper() + said[0][1:]
        self.ledger.record(Transition(row.id, self.now, row.state, asks.ASKER.id, asks.ASKER.type,
                                      from_state=row.state, event=f"{row.id}#inbox", verdict="record", rule=RULE,
                                      reason=" ".join(said) + ", now that the ask is over."))

    # --- 2. nothing but asks assigned to the owner ---------------------------------------------------------------
    def unhold(self) -> None:
        if not offers(self.board, "inbox"):
            return
        for row, person, seen in held_by_owner(self.policy, self.ledger):
            bid = self.board_id(person)
            ref = row.id.removeprefix("board:")
            if bid is None:
                continue
            if ref in self.gone.get(person, set()):     # taken with its ask on this pass: read, not written again
                row.data[KEPT] = seen
                self.ledger.put(row)
                continue
            try:
                taken = self.board.unassign(ref, bid, own=False)
            except NotImplementedError:
                raise
            except Exception as err:  # noqa: BLE001 - one refused write never stops the pass
                self.res.failed.append(f"{ref}: unassigning {person}: {err}")
                continue
            row.data[KEPT] = seen
            self.ledger.put(row)
            if not taken:
                continue                        # theirs by their own choice, or nobody's on the board any more
            self.gone.setdefault(person, set()).add(ref)
            closed_ask = row.closed is not None
            (self.res.unassigned if closed_ask else self.res.unheld).append(f"{ref}: {person}")
            if ref not in self.waits(person):
                self._unsubscribe(ref, person, bid)
            what = "a step" if row.kind == "step" else "neither an ask nor a step"
            why = ("its ask is over, and a closed ask issue is assigned to nobody." if closed_ask else
                   f"it is {what}, and the owner's board Inbox holds asks only. It stays on their Inbox in the stack.")
            self.ledger.record(Transition(row.id, self.now, row.state, asks.ASKER.id, asks.ASKER.type,
                                          from_state=row.state, event=f"{row.id}#{UNASSIGNED}@{seen}",
                                          verdict="record", rule=UNASSIGNED,
                                          reason=f"Unassigned {person} from {ref}: {why}"))

    # --- 3. each person's own Inbox ------------------------------------------------------------------------------
    def archive(self) -> None:
        for person, own in sorted(self.keep.people.items()):
            try:
                rows = own.inbox()
            except (WritesOff, NotImplementedError):
                raise
            except Exception as err:  # noqa: BLE001 - one person's Inbox never stops the pass
                self.res.failed.append(f"{person}'s Inbox: could not read it: {err}")
                continue
            by_ref: dict[str, list[dict]] = {}
            for r in rows:
                by_ref.setdefault(r["ref"], []).append(r)
            if not by_ref:
                continue
            waits = self.waits(person)
            fresh = self.now - OVERLAP
            for ref, rs in sorted(by_ref.items()):
                if ref in waits or any(r["at"] >= fresh for r in rs):
                    continue
                if not self._archive(own, person, ref, rs):
                    continue
                self.res.archived.append(f"{ref}: {person}")
                bid = self.board_id(person)
                if bid is not None and offers(self.board, "inbox"):
                    self._unsubscribe(ref, person, bid)

    def _archive(self, own, person: str, ref: str, rows: list[dict]) -> bool:
        """Archive `person`'s rows on `ref`, newest first. Multica may archive an issue's rows together, so a refusal
        after the first row went is the group's, not a failure."""
        done = False
        for r in sorted(rows, key=lambda r: (r["at"], r["id"]), reverse=True):
            try:
                own.archive(r["id"])
                done = True
            except (WritesOff, NotImplementedError):
                raise
            except Exception as err:  # noqa: BLE001 - one refused write never stops the pass
                if not done:
                    self.res.failed.append(f"{ref}: archiving {person}'s Inbox rows: {err}")
                break
        return done

    def _unsubscribe(self, ref: str, person: str, bid: str) -> bool | None:
        """Unsubscribe `person` from `ref`: True when they were subscribed, False when they were not, None when the
        board refused it (a line in `failed`)."""
        try:
            gone = self.board.unsubscribe(ref, bid)
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - one refused write never stops the pass
            self.res.failed.append(f"{ref}: unsubscribing {person}: {err}")
            return None
        if gone:
            self.res.unsubscribed.append(f"{ref}: {person}")
        return bool(gone)


def files(setting: str | None) -> list[Path]:
    """The token files MANDATELY_INBOX_TOKENS names: `:`-separated full paths, each a file holding one person's own
    board token. Raises ValueError for a path that is not a full one."""
    out = []
    for part in (setting or "").split(":"):
        part = part.strip()
        if not part:
            continue
        if not part.startswith("/"):
            raise ValueError(f"{SETTING} names token files by their full path, `:`-separated, not {part!r}")
        out.append(Path(part))
    return out


def has_right(policy: PolicySet, person: str) -> bool:
    """Is `person` someone the keeper keeps an Inbox for: the owner, or a person people.yml gives a right, never an
    agent."""
    return not policy.is_agent(person) and (person in policy.owner
                                            or any(person in holders for holders in policy.roles.values()))


def held(policy: PolicySet, ledger: Ledger) -> dict[str, set[str]]:
    """The open issues the ledger shows assigned to a person, by person (people.yml's id)."""
    out: dict[str, set[str]] = {}
    for r in ledger.rows(kind="request"):
        who = r.data.get("assignee")
        if r.closed is None and who and r.data.get("assignee_type") == "person" and not policy.is_agent(str(who)):
            out.setdefault(policy.person(str(who)), set()).add(r.id.removeprefix("board:"))
    return out


def asked(policy: PolicySet, ledger: Ledger, person: str) -> set[str]:
    """The issues an open ask to `person` is on, with each one's own ask issue (core.asks `on_child`), and the open ask
    issues assigned to them, or to nobody for an owner: what an owner's board Inbox holds."""
    out = set()
    for r in ledger.rows(kind="ask", open_only=True):
        if r.closed is None and person in (r.data.get("who") or []):
            out |= {ref.removeprefix("board:") for ref in r.refs}
            out |= {str(r.data["child"])} if r.data.get("child") else set()
    for r in ledger.rows(kind="request", open_only=True):
        if r.closed is None and asks.is_issue(r, policy):
            who = policy.person(str(r.data["assignee"])) if r.data.get("assignee") else None
            if who == person or (who is None and person in policy.owner):
                out.add(r.id.removeprefix("board:"))
    return out


def asked_again(rows: list[Row]) -> set[str]:
    """The ask issues an open ask is asked on (its `child`): an issue the merge check asked on again for a new diff
    (core.watch `_check_asks`) after an earlier ask there closed. It stays open and its person stays on it, whatever
    the closed ask would close or take, and whatever the ledger read of it before the reopen."""
    return {str(r.data["child"]) for r in rows if r.closed is None and r.data.get("child")}


def held_by_owner(policy: PolicySet, ledger: Ledger) -> list[tuple[Row, str, str]]:
    """(row, the person, the assignment read) for each issue step 2 tries to take from a person: an open one the ledger
    shows assigned to an owner that is no ask issue, their open step, and a closed ask issue (core.asks `is_issue`)
    that anyone still holds (the ask's own issue closes with it, and its person leaves it as it closes: `settle`; the
    ones closed before that are found here), but an assignment tried already (`KEPT`), and an ask issue an open ask was
    asked on again (`asked_again`), which the board reopened for it."""
    out = []
    again = asked_again(list(ledger.rows(kind="ask")))
    for r in ledger.rows(kind="request"):
        who = r.data.get("assignee")
        if not who or r.data.get("assignee_type") != "person" or asks.is_issue(r, policy) != (r.closed is not None):
            continue                            # open work and a closed ask issue, never an open ask issue
        if r.closed is not None and r.id.removeprefix("board:") in again:
            continue                            # asked on again: reopened, theirs
        person = policy.person(str(who))
        seen = f"{who}@{(r.data.get('stray') or {}).get('event') or ''}"   # a new assignment is a new stray event
        if r.closed is not None or person in policy.owner:
            if not policy.is_agent(person) and r.data.get(KEPT) != seen:
                out.append((r, person, seen))
    for r in ledger.rows(kind="step"):
        person = steps.owner(policy, r)
        if r.closed is None and person in policy.owner and not policy.is_agent(person) and KEPT not in r.data:
            out.append((r, person, "step"))
    return sorted(out, key=lambda x: (x[0].opened, x[0].id))


def _names(people: list[str]) -> str:
    return people[0] if len(people) == 1 else ", ".join(people[:-1]) + " and " + people[-1]
