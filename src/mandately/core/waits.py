# SPDX-License-Identifier: BUSL-1.1
"""Waits (STK-3457): the one reading of what holds work, read by dispatch (the plan handoff, the admission and the
items, `dispatch.ready`), the release by delegation, the WIP slots (core.selection `row_wait`, `lineage_wait` and the
`after_holds` fact), the box minter and the merge check. Work that waits does not move, and a wait that ends lets it
move. The waits are the pack's marks (playbooks.yml `marks`, core.checks), which intake's route reads too (core.intake
`waits`: since STK-3280 never the first line); which of them hold, and what answers them, are lifecycle.yml's `waits:` rows (STK-3634), read by
core.selection `decide`: `holds` (what keeps work from being planned, admitted or given out), `box` (what keeps a
change's test box from starting) and `merge` (what keeps a change of the work from merging). A reader that asks for
some waits reads the rows whose verdict it names (selection `only`). The facts (`facts`), each with its words:

    after_open          an open issue the `after` mark names (for a plain `after`, one not `finished_at`), less the work's
                        own lineage (itself and the issues above it) and, for a WIP slot, its own sub-issues; for work
                        that waits for their code (`for_code`), also a closed one whose merged code is not live yet
                        (`code_met`, STK-4305). A key the ledger does not hold, and a date, hold nothing here.
    after_live          every issue `after_open` names has its code merged and live where it runs (`live_at`):
                        each of its changes merged, none open, and each shipped by a deploy of its repository that
                        came back (core.shipper `_covers`) or in a commit its running system was built from (the
                        marks `runs:<repo>` and `runs:<repo>@<commit>`, which `mand up --follow` keeps for Mandately's
                        own checkout, read from the first time a commit built with it ran: `runs`). A row reads it
                        for work that waits for a fix's code, as `[after_open, not after_live]` (STK-4129), beside a
                        train's `metadata.train_members` or the `after_kind` mark's `code` (STK-4168).
    day_to_come         a day still to come: a wait on a day or a time (`Ref` kind `day`), or the start date (the
                        `until` mark, else the board's own). A day gone by holds nothing: each is read against the day
                        of the call, so the first pass on the day lets the work go, with no event. A wait on a time in
                        UTC (`2026-12-12T07:24Z`) holds until that minute for a reader that has the clock (`today` an
                        instant, core.checks `instant`: the time limits, dispatch and the slots), and until its day for
                        one that reads the day alone (STK-5555). A row that holds no start date because its last event
                        came before the board sent one is read from the board once (core.watch `_reads`).
    parked_mark         the `parked` mark (core.checks `is_parked`).
    person_wait         a wait on an issue (`Ref`: an ask, a release, a close, a merge, code live) whose end has not
                        come (`ended_at`, the one rule); its words. A wait whose words name nothing that ends it holds
                        nothing (`ref`), and core.reactions `_wait_answered` says so once on the work.
    above_waits         the rows of the waits asked for but `after` and `above`, read on each open issue above it in
                        turn: a closed issue above holds nothing, and neither does its `after`, nor its wait on an
                        item of its own plan (`own_work`).
    released_since_park a release on the work itself after the park was written (`ended_at` of `released` on itself): a
                        person's `release`, the Reviewer's agreed release, or a host session's take (core.engine
                        `_release_word`, `TAKEN`). A release only of the work above it, or work that starts alone, keeps
                        the park; so does a move into the start state.
    released_since_wait the wait's end came (`ended_at`), as `named_closed`: the names a team's older rows read.
    named_closed        the same; for a reader that names the work it reads the wait for (`mine`), a wait on that
                        work is over too: a request whose wait names its own item holds nothing for that item (core.timeouts
                        `waits_above`). So is a wait on the work itself or an issue above it that only their close ends
                        (`on_itself`), which never comes while the work is open.
    ended_undone        (merge) its issue ended in a terminal state that is not done.
    land_after_to_come  (merge) its `land_after` mark's day is still to come (an ISO day on the calendar, alone or
                        a date-time's date), or the mark is no such day, so it holds until it is written as one.

Ported from a team's previous system: an `after` held work from admission, dispatch and its test box (the control
plane's cp/lineage.py:735 `after_holds`, :726 `after_issues`, cp/intake.py:657 `dependencies`, tools/boxminter.py:752
`held`); a start date or a dated wait parked it until its day (cp/intake.py:680 `start_date`, :398 `waits_on_day`); a
park held the work below it (cp/lineage.py:232 `inherited`); and a first line's park or wait held only work its parent
carried, since a release on the work itself answered the line it was filed with (cp/intake.py:463 `carried`, :479
`board_parks`, STK-1273; a person's wait, :731 `person_wait`); a change merged only once its issue's park ended and its
`land_after` day came, and never for a cancelled issue (gate/gatekeeper.py:1045-1052). Two differences, each named
where it is read: a line written after the release is not answered by it (the control plane read only who released,
never when: STK-3216 got its `Waits on:` two days after its release, so its slot would go back, against the owner's word
of 2026-11-14), and `named_closed` is new (the control plane read a plain `Waits on: STK-N` as no wait at all,
tools/request_state.py:494). Before STK-3634 the waits were lists of names read in a fixed order (after, date, parked,
person, then above), with `answers` a list of its own; `mand upgrade` writes such lists as these rows.

A row may also read the work's own board metadata, a mark or its title, as an operator term (core.selection
OPERATOR: `metadata.train_members`, `mark.after_kind is code`), so `after_live` keeps to the work that waits for a fix's
code, a train or an item whose `after_kind` mark says `code` (the planner's `after_kind`, core.tools; STK-4168: STK-4130
found no board mark that said so), while every other `after` keeps the close. core.dispatch `gate` reads the same mark
(`for_code`) where it gives a planned item out, for an `after` on another item and on the item's own request, which
`after_open` leaves out (STK-4278: STK-4261 waited for STK-4233's land, then would have waited for its close). New: the control plane's `after` held until
each issue it named was done or cancelled (cp/lineage.py:735 `after_holds`, :600 `CLOSED`; cp/afterlift.py:10), and
the close waits `quiet_min` after the merge (cp/closing.py:46): on 2026-11-23 STK-4094's train waited two hours for
STK-4098, merged at 19:25 and live at 19:30 (STK-4119).

When a wait was written is `data.wait_since`, kept by core.intake each time the wait's words (the route's and the marks')
change. On a row read before then, a wait counts as standing since the work was filed.

A wait is a reference to what ends it, never words alone (STK-6056): the `waits_on` mark opens with one (`Ref`), written
by one function (`write`, for core.tools `note` and `plan`, core.heals `wait`, core.asks `filed_with` and a mark set on
the board in words, which `rewrite` writes back so on the next pass), and one rule
ends it when that thing closes (`ended_at`), read from the record on every pass: an ask answered (on the work, its parent
or its own issue), an issue released (by its own word or the work above it), closed or merged, its code live, or a day or
a time come. Before, each writer and reader worked out from the words on its own what ended a wait, and each missed a way
(`stale_waits`, `dated_waits`, `own_item_waits`, `freed_waits`, lifecycle.yml `reactions.after`, selection.py
`lineage_wait`, dispatch.py `_after_met`, `waits.holds`: 12 requests from 3 to 19 December 2026); STK-6036 waited on
a release that came on its parent, STK-6034 and STK-6033 on an ask that was answered, and none of them ended alone.
The control plane read a person's wait as ended only by a release on the work (cp/intake.py:731 `person_wait`) and a
day by its first words (:398 `waits_on_day`, :680 `start_date`); it had no answer for a wait on an ask or a merge.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timezone

from mandately.core import checks, engine, plans, reads, selection
from mandately.core.ledger import Ledger, Row
from mandately.core.playbooks import WAIT_MARKS
from mandately.core.policy import PolicySet

SINCE = "wait_since"            # a row's data: when its wait's words last changed (core.intake `_waited`)
FINISHED = "finished_at"        # an open row's data: since when only its quiet time holds it (core.closing `finished`)
RUNS = "runs:"                  # a mark per repository: the commit its running system runs, since when ({commit, at})


def _marks(policy: PolicySet) -> dict[str, str]:
    return policy.playbooks.waits if policy.playbooks else WAIT_MARKS


def _words(row: Row, key: str, policy: PolicySet) -> str:
    return str((row.data.get("metadata") or {}).get(_marks(policy)[key]) or "").strip()


ENDS = ("answered", "released", "closed", "merged", "live")     # what ends a wait on an issue; else a day or a time,
#                                                               each named by what happens, never a command word
OPENS = re.compile(r"^(answered|ask|released?|closed?|merged?|live)(?:\s+([A-Za-z][A-Za-z0-9]*-[0-9]+))?(?=\s*:|\s*$)",
                   re.I)
SAID = re.compile(r"\b([A-Z][A-Z0-9]*-[0-9]+)(?:'s|\u2019s)?\s+(ask|answer|release|close|merge|code)\b"
                  r"|\b(ask|answer|release|close|merge|code)\W{1,3}(?:of|on|for)\s+([A-Z][A-Z0-9]*-[0-9]+)\b", re.I)
ON_LINEAGE = ("released", "answered", "day")     # what a wait on the work itself or above it may wait for (`on_itself`)
SAID_ENDS = {"ask": "answered", "answer": "answered", "answered": "answered", "release": "released", "close": "closed",
             "merge": "merged", "code": "live"}         # what a wait's words call an end (`SAID`, `OPENS`), as ENDS names it
NAMES_ONE = ("a wait names what ends it: an ask answered, by its issue (answered WX-9: a wait on a person is the ask to "
             "them, so ask them first, with `ask`), an issue released, closed or merged (released WX-7, closed WX-7, "
             "merged WX-7), its code live (live WX-7), or a day or a time in UTC still to come (2026-12-14, "
             "2026-12-14T07:30Z)")


class Unwritable(ValueError):
    """Why a wait cannot be written (`write`): it names nothing that ends it, nothing outside the work's own lineage,
    or an end that came already."""


@dataclass(frozen=True)
class Ref:
    """What ends a wait: `kind`, one of ENDS on issue `on` (its key, upper case; "" for `answered` on an ask's own
    issue, which waits on its own answer, core.asks `filed_with`), or `day` on a day or a time (`on`, YYYY-MM-DD or
    YYYY-MM-DDTHH:MMZ). `words` are for a person to read, never read for what ends it."""
    kind: str
    on: str
    words: str = ""


def ref_of(text: str) -> Ref | None:
    """The reference a wait's mark opens with (`text`, the one form `write` writes): a time or a day, or one of ENDS
    with an issue's key (`ask`, `release`, `close` and `merge` read as theirs), then a colon and its words; None for
    words alone, which hold nothing."""
    said = " ".join(str(text or "").split())
    day = checks.opens_at(said) or (m.group(0) if (m := checks.DAY.match(said)) else "")
    if day:
        return Ref("day", day, _rest(said, checks.TIME.match(said) or m))
    m = OPENS.match(said)
    kind = SAID_ENDS.get(m.group(1).lower(), m.group(1).lower()) if m else ""
    if m is None or not m.group(2) and kind != "answered":
        return None
    return Ref(kind, (m.group(2) or "").upper(), _rest(said, m))


def _rest(said: str, m) -> str:
    return said[m.end():].strip().removeprefix(":").strip()


def text(r: Ref) -> str:
    """The mark's words for `r`, as `ref_of` reads them: its reference, then a colon and its words."""
    head = r.on if r.kind == "day" else f"{r.kind} {r.on}".strip()
    return f"{head}: {r.words}" if r.words else head


def mark(row: Row, policy: PolicySet) -> str:
    """The `waits_on` mark's words on the work, "" with none."""
    return _words(row, "waits_on", policy)


def ref(row: Row, policy: PolicySet) -> Ref | None:
    """The reference the work's wait opens with (`ref_of`), None with no wait or with words alone."""
    return ref_of(mark(row, policy))


def own_work(row: Row | None) -> frozenset:
    """The keys of the work's own plan, upper-case (as core.plans `names_itself` reads them): the readers that give its
    work out or count its slot read a wait or an `after` of it that names one as `mine` (core.dispatch `ready`,
    `_above`, core.selection `row_wait` and `lineage_wait`), so it holds none of its items, while its close still
    waits for it. STK-6169 waited 15 hours on STK-6003, whose close the Conductor's `note` recorded as waiting on
    STK-6169's merge, the item it planned that minute: the item waited on the request and the request on the item's
    merge (12-21 23:55 to 12-22 14:44). An ask under it is no item, and a wait on one still holds (STK-5801)."""
    return frozenset(str(i["key"]).upper() for i in (row.data.get("plan") or []) if i.get("key")) \
        if row is not None else frozenset()


def ended_at(r: Ref, row: Row, policy: PolicySet, ledger: Ledger, today: str = "",
             since: datetime | None = None) -> datetime | None:
    """The one rule that ends a wait (STK-6056): when `r`'s end came, read from the record, or None while it has not.
    `row` is the work that waits; `since`, when its wait was written (`data.wait_since`, else its filing). A day or a
    time comes at its start (`today`, a day or an instant, the clock's instant when ""); `answered` once the ask's issue
    closed or an ask on it was answered (on the work it asks about, on its parent, or on its own issue: core.asks records
    each answer on the ask's row); an ask posted on the issue itself, with no issue of its own, counts once answered
    after `since`; `released`, of another issue, once it was released (core.engine `released_at`: its own word, or one
    on the work above it that covers it), and of the work itself (`on` its key, or ""), at a release or a host
    session's take on its own row after `since` (a release only of the work above it keeps it); `closed` once the
    issue is finished (`finished_at`: closed, or with only its quiet time or quiet days left); `merged` at its first merged change, or
    its close; `live` once its code is live where it runs (`code_met`). A key the ledger does not hold keeps the wait."""
    if r.kind == "day":
        if checks.to_come(r.on, today or checks.instant(datetime.now(timezone.utc))):
            return None
        return datetime.fromisoformat(r.on.replace("Z", "+00:00")) if "T" in r.on else \
            datetime.combine(date.fromisoformat(r.on), time(), timezone.utc)
    own = row.id.removeprefix("board:").upper()
    key = r.on or own
    it = ledger.get(f"board:{key}")
    since = since or (datetime.fromisoformat(row.data[SINCE]) if row.data.get(SINCE) else row.opened)
    if it is None:
        return None
    if r.kind == "released":
        return engine.released_at(it.id, it.data.get("parent"), policy, ledger) if key != own else min(
            (t.at for t in engine.history(row.id, ledger) if t.at >= since and (
                engine._release_word(t) or t.rule == engine.TAKEN and t.verdict == "proceed")), default=None)
    if r.kind == "live":
        return code_met(key, ledger)
    if r.kind == "merged":
        return min((c.closed or c.updated for c in changes(key, ledger) if c.data.get("merged_sha")), default=it.closed)
    if r.kind == "answered":
        return min((a.closed for a in reads.peek(ledger, "ask") if a.closed is not None and (
            str(a.data.get("child") or "").upper() == key or not a.data.get("child") and a.refs[:1] == [it.id]
            and a.closed >= since)), default=None) if it.closed is None else it.closed
    return finished_at(key, ledger)


def over(row: Row, policy: PolicySet, ledger: Ledger, today: str = "", mine: frozenset = frozenset()) -> bool:
    """Is the work's wait on an issue over for this reader: its end came (`ended_at`), it names one of `mine` (the work
    the wait is read for, which is no wait for it), or the work itself or an issue above it that only their close ends
    (`on_itself`)? A wait on a day is `day_to_come`'s, and words alone hold nothing: both are over here."""
    r = ref(row, policy)
    return r is None or r.kind == "day" or r.on in mine or bool(on_itself(row, policy, ledger, after=False)) or \
        ended_at(r, row, policy, ledger, today) is not None


def write(says: str, row: Row | None, policy: PolicySet, ledger: Ledger, today: str) -> str:
    """The one writer of a wait (STK-6056): the mark's words for what `says` waits on, opening with its reference
    (`text`), for the work on `row` (None for an item not filed yet); Unwritable else. `says` opens with a reference
    (`ref_of`) or names one: an issue's end in its words (`SAID`: WX-7's merge, the answer on WX-9), else the first issue
    it names (`answered` when that issue is an ask's own, else `closed`), else a day or a time to come in its words, ISO
    or in prose (core.checks `days_in`, `times_in`); of those, the first whose end has not come. Never a wait that only a
    close of the work or an issue above it ends (`on_itself`), and never one on a person alone: that is an ask, raised
    first through the `ask` tool, whose issue the wait then names. `today`: YYYY-MM-DD or an instant."""
    said = " ".join(str(says or "").split())
    if (r := ref_of(said)) is not None:
        found = [Ref(r.kind, r.on, r.words)]
    else:
        keyed = [Ref(SAID_ENDS[end.lower()], key.upper(), said) for m in SAID.finditer(said)
                 for key, end in [(m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))]]
        keys = [k for k in dict.fromkeys(checks.ISSUE.findall(said.upper())) if k not in {x.on for x in keyed}]
        keyed += [Ref("answered" if (it := ledger.get(f"board:{k}")) is not None and _ask_issue(it) else "closed", k,
                      said) for k in keys]
        days = sorted(d for d in (*checks.days_in(said, today), *checks.times_in(said)) if checks.to_come(d, today))
        found = [*keyed, *([Ref("day", days[-1].removesuffix("T00:00Z"), said)] if days else [])]
    if not found:
        raise Unwritable(f"{NAMES_ONE}. It names none.")
    up = lineage(row, ledger) if row is not None else set()
    mine = [x for x in found if x.kind in ON_LINEAGE or x.on not in up]
    if not mine:
        raise Unwritable(f"it names {', '.join(x.on for x in found)}, the work itself or work above it, open while "
                         "the work is, so the wait would never end. Name what it waits on outside its own lineage.")
    if row is None:
        return text(mine[0])
    now = datetime.fromisoformat(today.replace("Z", "+00:00")) if "T" in today else datetime.now(timezone.utc)
    for x in mine:
        if ended_at(x, row, policy, ledger, today, since=now) is None:
            return text(x)
    raise Unwritable(f"what it names came already ({', '.join(text(Ref(x.kind, x.on)) for x in mine)}), so the wait "
                     "would end as it is written. Name what it waits on now.")


def rewrite(board, policy: PolicySet, ledger: Ledger, now: datetime) -> list[str]:
    """Each open wait in words alone, as the writers before STK-6056 wrote it (`STK-6016's merge`, `STK-6076, ...`),
    put through `write` and set on the board in the one form, and on its row, so every reader of the pass holds the work
    on it; its `wait_since` stays. Work routed a request, an item or host-session work, as core.reactions
    `_wait_answered` reads it. A mark `write` refuses stays words: it holds nothing, and `_wait_answered` says so once.
    Read on every pass (core.intake `post`), so the first one after the change rewrites what the board holds, and a
    wait a person writes so on the board later is read the same way. Each write the board refused, "<issue>: <why>", is
    tried again on the next pass; nothing with no board."""
    from mandately.core import intake            # it reads this module's readers through core.checks
    failed, key = [], _marks(policy)["waits_on"]
    for row in ledger.rows(kind="request", open_only=True) if board is not None else ():
        said = mark(row, policy)
        if not said or ref_of(said) is not None or intake.kind_of(row) not in ("request", "item", "host"):
            continue
        try:
            words = write(said, row, policy, ledger, checks.instant(now))
            board.set_metadata(row.id.removeprefix("board:"), {key: words})
        except Unwritable:
            continue
        except NotImplementedError:
            break                                   # this board cannot write: nothing is written
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
            failed.append(f"{row.id.removeprefix('board:')}: its wait in the one form: {err}")
            continue
        row.data["metadata"] = {**row.data["metadata"], key: words}
        if row.data.get("wait_words"):              # core.intake `_waited`: the board's echo of it is no new wait
            row.data["wait_words"] = [*row.data["wait_words"][:3], words]
        ledger.put(row)
    return failed


def _ask_issue(row: Row) -> bool:
    return (row.data.get("route") or {}).get("kind") == "ask"


def for_code(row: Row, policy: PolicySet) -> bool:
    """Does the work wait for the code of the issues its `after` names, not their close: its `after_kind` mark says
    `code` (the planner's `after_kind`, core.tools)? core.dispatch `gate` reads it for a planned item's `after`, its own
    request's included, which `after_left` leaves out (STK-4278)."""
    return _words(row, "after_kind", policy).lower() == "code"


def after_left(row: Row, policy: PolicySet, ledger: Ledger, mine: frozenset = frozenset()) -> list[str]:
    """The issues the work's `after` names that it still waits for, less its own lineage, the items of its own plan
    (`own_work`) and `mine` (`after_open`): each one not `done` or, for work that waits for their code (`for_code`), each
    open one or closed one whose merged code is not live yet (`code_met`). Before STK-4305 only the open ones: an issue
    closes at its merge, before any deploy, so `[after_open, mark.after_kind is code, not after_live]` held nothing past
    the merge (STK-4280). Its own items are left out here, for every reader (STK-6726): the plan tool writes a request's
    `after` on its own item as its mark (core.tools `_set_marks`), and `ready` and the retake path left that item out
    (core.dispatch, STK-6169, STK-4745) while the admission's `after_holds` (core.selection) did not, so STK-6638 held
    its own first admission from 19:17 past 22:00 on 2026-12-31: three readers, one rule."""
    up = lineage(row, ledger) | own_work(row)
    keys = dict.fromkeys(k for k in checks.ISSUE.findall(checks.after_of(row, policy).upper())
                         if k not in up and k not in mine)
    code = for_code(row, policy)
    return [k for k in keys if (r := ledger.get(f"board:{k}")) is not None and
            ((r.closed is None or code_met(k, ledger) is None) if code else finished_at(k, ledger) is None)]


def lineage(row: Row, ledger: Ledger) -> set[str]:
    """The work's own lineage as upper-case keys: itself and the issues above it, which stay open while it is."""
    return {r.removeprefix("board:").upper() for r in engine.lineage(row.id, row.data.get("parent"), ledger)}


def on_itself(row: Row, policy: PolicySet, ledger: Ledger, keys: str | None = None, after: bool = True) -> list[str]:
    """The issues of the work's own lineage (`lineage`) its `after` names (with `after`), or its wait names where only
    their close ends it (`ref`: never `released` or `answered`, which the work above it gives, nor a day): each stays
    open while the work is, so a wait on it never ends, and `after_left` and `named_closed` read it as nothing, for
    dispatch and the WIP slots alike. `keys`: the keys of an `after` about to be written, read in place of the marks (core.tools `_waits_back`
    refuses it; core.intake `_wait_above` says so; `write` refuses such a wait). New (STK-5240): STK-5216's `after`
    named its parent STK-5214, the Doctor's wait on it held it, STK-5214 gave its slot up, and both stood still five
    hours; the control plane dropped only an `after` on its own lineage (cp/intake.py:84-86).
    Its marks' `after` on its parent request planned onto itself is none (`own_request`; the control plane's `own_work`,
    cp/closing.py:144-155). STK-5390 (`after: STK-5169`, `after_kind: code`) was told to take out the wait that kept it
    from starting before STK-5169's contract was live (STK-5391)."""
    up = lineage(row, ledger)
    if keys is not None:
        return [k for k in dict.fromkeys(checks.ISSUE.findall(keys.upper())) if k in up]
    said = checks.after_of(row, policy) if after else ""
    own = own_request(row, ledger) if said else None
    r = ref(row, policy)
    named = [*(k for k in checks.ISSUE.findall(said.upper()) if k != own),
             *([r.on] if r is not None and r.kind not in ON_LINEAGE and r.on else [])]
    return [k for k in dict.fromkeys(named) if k in up]


def own_request(row: Row, ledger: Ledger) -> str | None:
    """The upper-case key of the work's parent request when that request's plan names the request itself (core.plans
    `self_planned_at`): an item's `after` on it waits for that request's own land, which core.dispatch `_after_met`
    reads, and ends. None for any other parent."""
    parent = row.data.get("parent")
    req = reads.look(ledger, f"board:{parent}") if parent else None      # read for its plan alone, as `lineage` does
    return str(parent).upper() if req is not None and plans.self_planned_at(req, ledger) is not None else None


def _after(row: Row, policy: PolicySet, ledger: Ledger, mine: frozenset) -> str | None:
    left = after_left(row, policy, ledger, mine)
    return f"after {', '.join(left)}" if left else None


def changes(key: str, ledger: Ledger) -> list[Row]:
    """Issue `key`'s changes: the `land` rows that name it (a ref `board:<KEY>`, or the change's `issue`), in the
    ledger's order, from an index kept once a snapshot (core.reads `index`). Shared: never change what it returns."""
    return _changes_by_key(ledger).get(key.upper(), [])


def _changes_by_key(ledger: Ledger) -> dict[str, list[Row]]:
    def make() -> dict[str, list[Row]]:
        out: dict[str, list[Row]] = {}
        for r in reads.peek(ledger, "land"):
            keys = {ref[6:] for ref in r.refs if ref.startswith("board:") and ref[6:] == ref[6:].upper()}
            if r.data.get("issue"):
                keys.add(str(r.data["issue"]).upper())
            for k in keys:
                out.setdefault(k, []).append(r)
        return out
    return reads.index(ledger, "waits.changes", make)


def merged(key: str, ledger: Ledger) -> bool:
    """Did issue `key` merge a change, so it has code to go live?"""
    return any(r.data.get("merged_sha") for r in changes(key, ledger))


def finished_at(key: str, ledger: Ledger) -> datetime | None:
    """When a plain `after` on issue `key` was met, for core.dispatch `_after_met` and the WIP slots, None while it is
    not: its close; or, while only its quiet time holds it open, the merge or last item's close that finished it
    (`FINISHED`, core.closing `finished`: 51 waits in the three weeks to 2026-12-26 each stood its 2 hours, STK-6310 on
    STK-6346 with every agent idle); or its last merge, where only its quiet days do (core.repeats `held_quiet`,
    STK-5557 held STK-5601, STK-5927). Control plane: only at a close (cp/lineage.py:735 `after_holds`,
    cp/closing.py:46 `QUIET`), so it stood the same 2 hours."""
    from mandately.core import repeats      # it reads core.health, which reaches core.dispatch: read at the call
    row, k = ledger.get(f"board:{key.upper()}"), key.upper()
    if row is None or row.closed is not None:
        return row and row.closed
    if row.data.get(FINISHED):
        return datetime.fromisoformat(row.data[FINISHED])
    mine = [c.closed for c in changes(k, ledger)]
    return max(mine) if merged(k, ledger) and k in repeats.held_quiet(ledger) and None not in mine else None


def live_at(key: str, ledger: Ledger) -> datetime | None:
    """When issue `key`'s code was live where it runs (`after_live`): the latest of its merged changes' `change_live`,
    None while one of its changes is open, it has none merged, or one is not live yet."""
    mine = changes(key, ledger)
    if not mine or any(r.closed is None for r in mine):
        return None
    times = [change_live(r, ledger) for r in mine if r.data.get("merged_sha")]
    return max(times) if times and None not in times else None


def code_met(key: str, ledger: Ledger) -> datetime | None:
    """When a wait for issue `key`'s code was met: its code live (`live_at`), or, for an issue that closed having
    merged no change (a read-only item has nothing to go live), its close; None while it waits. Its close alone never
    meets it: an item closes at its merge, before any deploy (STK-4305: STK-4279 was given out at STK-4278's close,
    seq 151290, while the stack ran a commit from before STK-4278's merge)."""
    row = ledger.get(f"board:{key.upper()}")
    return row.closed if row is not None and row.closed is not None and not merged(key, ledger) else \
        live_at(key, ledger)


def change_live(change: Row, ledger: Ledger) -> datetime | None:
    """When merged change `change` was first live: the end of the first deploy of its repository that came back and
    shipped it (core.shipper `_covers`), or the first time its running system ran a commit built with it (`runs` of
    its repository and `_built_from`); None."""
    from mandately.core import shipper           # core.shipper reads this module
    repo = change.data.get("repo")
    shipped = reads.index(ledger, "waits.shipped", lambda: _shipped(ledger))
    hits = [d.closed or d.updated for d in shipped.get(repo, ()) if shipper._covers(d, change)]
    hits += [at for commit, at in runs(str(repo or ""), ledger) if _built_from(commit, change, ledger)]
    return min(hits, default=None)


def runs(repo: str, ledger: Ledger) -> list[tuple[str, datetime]]:
    """(commit, since when) for each commit `repo`'s running system was seen to run: the mark `runs:<repo>`, the
    commit it runs now, and `runs:<repo>@<commit>`, the first time it ran each (cli/follow.py `_runs`). The first
    times are what a change's `change_live` reads: `runs:<repo>`'s time moves on with each newer commit, so before
    STK-4305 a change read the newest commit's time (STK-4168, 2fa56fc8, live since 2026-11-24, read
    2026-11-26T23:20:00Z). A change older than the first times reads `runs:<repo>`, as before."""
    out = []
    for name, value in ledger.marks(f"{RUNS}{repo}").items():
        if name != f"{RUNS}{repo}" and not name.startswith(f"{RUNS}{repo}@"):
            continue                            # another repository whose name starts with this one's
        mark = json.loads(value or "{}")
        if mark.get("commit") and mark.get("at"):
            out.append((str(mark["commit"]), datetime.fromisoformat(mark["at"])))
    return out


def _shipped(ledger: Ledger) -> dict:
    """Each repository's deploys that came back and shipped, a train's left out, and a deployment its run created
    beside a pinned deploy before it is linked (core.shipper `unlinked`), each read with the cut of the commit it built
    (core.shipper `_cuts`): a rollback ships nothing it took out (`change_live`)."""
    from mandately.core import shipper           # core.shipper reads this module
    out: dict = {}
    every = [d for d in reads.peek(ledger, "ship") if d.data.get("via") != "train"]
    heads = shipper.ran_past(every)
    for d in every:
        if d.data.get("state") == "success" and not shipper.unlinked(d, heads):
            out.setdefault(d.data.get("repo"), []).append(d)
    return {repo: shipper._cuts(ds, ledger) for repo, ds in out.items()}


def _merges(ledger: Ledger) -> dict:
    """Each repository's merges the ledger holds: (merge commit, when it merged), for `_built_from`."""
    out: dict = {}
    for r in reads.peek(ledger, "land"):
        if r.data.get("merged_sha"):
            out.setdefault(r.data.get("repo"), []).append((str(r.data["merged_sha"]), r.closed or r.updated))
    return out


def _built_from(commit: str, change: Row, ledger: Ledger) -> bool:
    """Was a system built from `commit` built with `change`: it is the change's merge commit, or the merge commit of a
    change of the same repository merged at or after it? Main's history is the merges the ledger holds, in order; a
    commit the ledger does not hold says nothing."""
    def same(sha) -> bool:
        return bool(sha) and (str(sha).startswith(commit) or commit.startswith(str(sha)))
    if same(change.data.get("merged_sha")):
        return True
    at = change.closed or change.updated
    merges = reads.index(ledger, "waits.merges", lambda: _merges(ledger))
    return any(same(sha) and when >= at for sha, when in merges.get(change.data.get("repo"), ()))


def _date(row: Row, policy: PolicySet, today: str) -> str | None:
    """The latest day still to come, read against `today` on each call, so a day that came holds nothing from the
    first pass on it, with no event: a wait on a day or a time (`ref`) and the start date, which are the route's date
    too (core.intake `waits`). A wait on a time in UTC (core.checks `opens_at`) holds until that minute where `today`
    is an instant (core.checks `instant`), as the time limits and dispatch read it, and until its day elsewhere
    (STK-5555)."""
    start = checks.DAY.findall(_words(row, "until", policy) or str(row.data.get("start_date") or ""))[:1]
    r = ref(row, policy)
    days = [(r.on, "waits until")] if r is not None and r.kind == "day" else []
    days += [(start[0], "starts on")] if start else []
    day, how = max(((d, h) for d, h in days if checks.to_come(d, today)), default=(None, None))
    return f"{how} {day}" if day else None


def land_after_day(row: Row, policy: PolicySet) -> str:
    """The day `row`'s `land_after` mark names, YYYY-MM-DD: an ISO day on the calendar, alone or as a date-time's
    date (`T`, `t` or a space after it); '"<mark>" is written as a day' for any other mark (prose, a US-style date, a
    day not on the calendar), so the hold says what to change; "" with no mark. The merge check (`facts`) and the
    open change's words (core.open_changes `day`) read the mark here, so the two say the same day."""
    mark = _words(row, "land_after", policy)
    day = re.match(r"\d{4}-\d{2}-\d{2}(?=[Tt ]|$)", mark)
    if day:
        try:
            return date.fromisoformat(day.group(0)).isoformat()
        except ValueError:
            pass
    return f'"{mark}" is written as a day' if mark else ""


def facts(row: Row, policy: PolicySet, ledger: Ledger, today: str, names=None,
          mine: frozenset = frozenset()) -> dict:
    """The facts lifecycle.yml's `waits` rows read on `row` (module docstring), each a reader of its words or a yes:
    `today`, YYYY-MM-DD or an instant (core.checks `instant`); `names`, the waits a reader asks for (`above_waits`
    reads those of them the work above has); `mine`, upper-case
    keys an `after` naming them holds nothing for, nor a wait on one of them (`over`)."""

    def parked() -> str | None:
        if not checks.is_parked(row, policy):
            return None
        mark = _words(row, "parked", policy)
        return f"parked: {mark}" if mark else "parked"

    def ended() -> str | None:
        return None if row.closed is None or not policy.terminal(row.state) or row.state == policy.done_state else \
            f"`{row.state}`"

    def land_after() -> str | None:
        day = land_after_day(row, policy)
        return day if day.startswith('"') or checks.to_come(day, today) else None
    return {selection.READ: lambda m: selection.holds(m, row.data, {}, selection.marks_of(policy)),
            "after_open": lambda: _after(row, policy, ledger, mine),
            "after_live": lambda: all(live_at(k, ledger) is not None for k in after_left(row, policy, ledger, mine)),
            "day_to_come": lambda: _date(row, policy, today),
            "parked_mark": parked,
            "person_wait": lambda: None if over(row, policy, ledger, today, mine) else f"waits on {mark(row, policy)}",
            "above_waits": lambda: _above(row, policy, ledger, today, names),
            "released_since_park": lambda: ended_at(Ref("released", ""), row, policy, ledger) is not None,
            "released_since_wait": lambda: over(row, policy, ledger, today, mine),
            "named_closed": lambda: over(row, policy, ledger, today, mine),
            "ended_undone": ended,
            "land_after_to_come": land_after}


def read(rows, row: Row, policy: PolicySet, ledger: Ledger, today: str, names=None, mine: frozenset = frozenset(),
          given: dict | None = None) -> tuple[str, str] | None:
    """(the verdict, its words) of the first of `rows` asked for (`names`, selection `only`) that holds on `row`; None
    when only the catch-all does (cli/starting.py reads lifecycle.yml `waits.holds` so, to name the wait)."""
    got = selection.Facts(facts(row, policy, ledger, today, names, frozenset(k.upper() for k in mine)), given)
    verdict, at, _ = selection.decide(selection.only(rows, names), got)
    return (str(verdict), str(selection.said(at, got) or at["why"])) if at.get("when") else None


def _above(row: Row, policy: PolicySet, ledger: Ledger, today: str, names=None) -> str | None:
    """`above_waits`: the first wait of those asked for but `after` and `above` that holds on open work above `row`,
    nearest first, in the words "STK-1 above it parked"."""
    upper = tuple(r["then"] for r in policy.waits_holds if r.get("when") and r["then"] not in ("after", "above")
                  and (names is None or r["then"] in names))
    for rid in engine.lineage(row.id, row.data.get("parent"), ledger)[1:] if upper else ():
        up = ledger.get(rid)
        if up is not None and up.closed is None and (got := read(policy.waits_holds, up, policy, ledger, today,
                                                                   upper, own_work(up))) is not None:
            return f"{rid.removeprefix('board:')} above it {got[1]}"
    return None


def replied_on(row: Row, policy: PolicySet, ledger: Ledger) -> str:
    """The words of the wait on an issue a reply on the work answers, where the control plane flagged one
    (cp/intake.py:731 `person_wait`): host-session work in any open state, or work not released, or released by no
    person's `release` on its own row, while its wait stands (lifecycle.yml `waits.holds`, `person`); "" when there is
    none. Its host-session branch read no wait where metadata `waiting_on` was set, the old ask keeper's mark: here an
    open ask on the work holds the wake instead (core.reactions `ask_open`).
    Only work routed a request, an item or host-session work has one (cp/intake.py:743, a `request` or `build` row or
    host-session work): an ask's own issue, whose `waiting_on` names the person asked, and a step never do (there an
    ask child or a person's step was a `step`, tools/request_state.py `STEP_KINDS`)."""
    from mandately.core import intake            # it reads this module's readers through core.checks
    kind = intake.kind_of(row)
    if kind not in ("request", "item", "host") or row.closed is not None or \
            read(policy.waits_holds, row, policy, ledger, "", ("person",)) is None:
        return ""
    return mark(row, policy) if kind == "host" or not intake.released(row, policy, ledger) or \
        not intake._released(row.id, ledger) else ""


def held(row: Row | None, policy: PolicySet, ledger: Ledger, today: str, names=None,
         mine: frozenset = frozenset()) -> str | None:
    """Why the work on `row` waits, in a few words a person reads, or None when no row of lifecycle.yml's
    `waits.holds` asked for (`names`, every one without it) holds it. `today`: YYYY-MM-DD, or an instant (core.checks `instant`)."""
    if row is None:
        return None
    got = read(policy.waits_holds, row, policy, ledger, today, names, mine)
    return got[1] if got else None


def stands(row: Row, policy: PolicySet, ledger: Ledger, today: str, names=None,
           mine: frozenset = frozenset()) -> str | None:
    """Why the work on `row` has nothing to do yet, for whoever shows people what needs them (`held`'s words), or None:
    the one gate of the watch's findings (core.health WAITED) and the Inbox (core.needs_you `off_needs`). It is `held`,
    but that a wait on an issue the ledger does not hold is passed over: nothing ends it, so what waits on it stays in
    sight. New: each reader read a wait its own way, or not at all. The Conductor recorded STK-6222's wait on its last
    step (`closed STK-6300`, 14 days away), and `finished_open`, which read no wait, went to the owner all the same,
    while the Inbox listed STK-6222 and STK-6065 to him because their waits' words named him."""
    r = ref(row, policy)
    if r is not None and r.kind != "day" and r.on and ledger.get(f"board:{r.on}") is None:
        names = [n for n in names or [h["then"] for h in policy.waits_holds] if n != "person"]
    return held(row, policy, ledger, today, names, mine)


def own_release(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Does the work wait for a release of its own that has not come (`released` on itself, or on no key)? Only the
    people who may release it end that, so it is theirs to see whatever release it had before (core.intake
    `waiting_release`): STK-5208, opened again on 21 December with its first round's release on its row, waited five
    days for a new one with nobody asked and nothing in anyone's Inbox."""
    return (r := ref(row, policy)) is not None and r.kind == "released" and \
        r.on in ("", row.id.removeprefix("board:").upper()) and ended_at(r, row, policy, ledger) is None


def box(row: Row | None, policy: PolicySet, ledger: Ledger, today: str) -> str | None:
    """Why a change of the work on `row` gets no test box yet (lifecycle.yml `waits.box`), or None (core.minter)."""
    got = read(policy.waits_box, row, policy, ledger, today) if row is not None else None
    return got[1] if got else None


def merge(row: Row, policy: PolicySet, ledger: Ledger, today: str, names=None) -> tuple[str, str] | None:
    """(the verdict, its words) of lifecycle.yml `waits.merge` on the work a change is for: what keeps the change
    from merging (core.gate, core.integrator), or None."""
    return read(policy.waits_merge, row, policy, ledger, today, names)
