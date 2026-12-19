# SPDX-License-Identifier: BUSL-1.1
"""Waits (STK-3457): the one reading of what holds work, read by dispatch (the plan handoff, the admission and the
items, `dispatch.ready`), the release by delegation, the WIP slots (core.selection `row_wait`, `lineage_wait` and the
`after_holds` fact), the box minter and the merge check. Work that waits does not move, and a wait that ends lets it
move. The waits are the pack's marks (playbooks.yml `marks`, core.checks), which intake's route reads too (core.intake
`waits`: since STK-3280 never the first line); which of them hold, and what answers them, are lifecycle.yml's `waits:` rows (STK-3634), read by
core.selection `decide`: `holds` (what keeps work from being planned, admitted or given out), `box` (what keeps a
change's test box from starting) and `merge` (what keeps a change of the work from merging). A reader that asks for
some waits reads the rows whose verdict it names (selection `only`). The facts (`facts`), each with its words:

    after_open          an open issue the `after` mark names (for a plain `after`, one not `done`), less the work's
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
    day_to_come         a day still to come: a `waits_on` mark that opens with one, or the start date (the `until` mark, else the board's own). A day gone by holds nothing: each is read
                        against the day of the call, so the first pass on the day lets the work go, with no event. A
                        `waits_on` mark that opens with a time in UTC (`2026-12-12T07:24Z`) holds until that minute
                        for a reader that has the clock (`today` an instant, core.checks `instant`: the time limits,
                        dispatch and the slots), and until its day for one that reads the day alone (STK-5555). A
                        row that holds no start date because its last event came before the board sent one is read
                        from the board once (core.watch `_reads`).
    parked_mark         the `parked` mark (core.checks `is_parked`).
    person_wait         the `waits_on` mark's words, unless they open with a day. Its days still to come, where no
                        open work holds it, are what core.health `dated_waits` names (`dated`).
    above_waits         the rows of the waits asked for but `after` and `above`, read on each open issue above it in
                        turn: a closed issue above holds nothing, and neither does its `after`.
    released_since_park a release on the work itself after the park was written: a person's `release`, the
                        Reviewer's agreed release, or a host session's take (core.engine `_release_word`, `TAKEN`). A
                        release only of the work above it, or work that starts alone, keeps the wait; so does a move
                        into the start state.
    released_since_wait the same, after the person's wait was written.
    named_closed        a person's wait whose words name issues and no reason of their own (`reason`: a person of
                        people.yml, an agent, a day still to come, ISO or in prose), once every one of them closed;
                        or one a step or an ask answered, whatever else its words name (`answered`). For
                        a reader that names the work it reads the wait for (`mine`), those count as closed: a request
                        whose `Waits on:` names its own item holds nothing for that item (core.timeouts `waits_above`).
                        So does the work itself and every issue above it, which stay open while it is (`on_itself`).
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
change. On a row read before then, a wait counts as standing since the work was filed. Until STK-3280 a wait the first
line carried stood instead until a release after its first event since (STK-1880 and STK-2286: a release that lifted
Mandately's own appetite hold answered no `Waits on:` line); the route reads the marks alone now, so a route's wait and
a mark's are one wait, answered one way.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone

from mandately.core import checks, engine, plans, reads, selection
from mandately.core.ledger import Ledger, Row
from mandately.core.playbooks import WAIT_MARKS
from mandately.core.policy import PolicySet

SINCE = "wait_since"            # a row's data: when its wait's words last changed (core.intake `_waited`)
RUNS = "runs:"                  # a mark per repository: the commit its running system runs, since when ({commit, at})


def _marks(policy: PolicySet) -> dict[str, str]:
    return policy.playbooks.waits if policy.playbooks else WAIT_MARKS


def _words(row: Row, key: str, policy: PolicySet) -> str:
    return str((row.data.get("metadata") or {}).get(_marks(policy)[key]) or "").strip()


def for_code(row: Row, policy: PolicySet) -> bool:
    """Does the work wait for the code of the issues its `after` names, not their close: its `after_kind` mark says
    `code` (the planner's `after_kind`, core.tools)? core.dispatch `gate` reads it for a planned item's `after`, its own
    request's included, which `after_left` leaves out (STK-4278)."""
    return _words(row, "after_kind", policy).lower() == "code"


def after_left(row: Row, policy: PolicySet, ledger: Ledger, mine: frozenset = frozenset()) -> list[str]:
    """The issues the work's `after` names that it still waits for, less its own lineage and `mine` (`after_open`):
    each one not `done` or, for work that waits for their code (`for_code`), each open one or closed one whose merged
    code is not live yet (`code_met`). Before STK-4305 only the open ones: an issue closes at its merge, before any
    deploy, so `[after_open, mark.after_kind is code, not after_live]` held nothing past the merge (STK-4280)."""
    up = lineage(row, ledger)
    keys = dict.fromkeys(k for k in checks.ISSUE.findall(checks.after_of(row, policy).upper())
                         if k not in up and k not in mine)
    code = for_code(row, policy)
    return [k for k in keys if (r := ledger.get(f"board:{k}")) is not None and
            ((r.closed is None or code_met(k, ledger) is None) if code else not done(k, ledger))]


def lineage(row: Row, ledger: Ledger) -> set[str]:
    """The work's own lineage as upper-case keys: itself and the issues above it, which stay open while it is."""
    return {r.removeprefix("board:").upper() for r in engine.lineage(row.id, row.data.get("parent"), ledger)}


def on_itself(row: Row, policy: PolicySet, ledger: Ledger, words: str | None = None) -> list[str]:
    """The issues of the work's own lineage (`lineage`) its `after` names, or its person's wait with no reason of its
    own (`reason`): each stays open while the work is, so a wait on it never ends, and `after_left` and `named_closed`
    read it as nothing, for dispatch and the WIP slots alike. `words`: a wait about to be written, read in place of the
    marks (core.heals `_wait` refuses it, core.intake `_wait_above` says so). New (STK-5240): STK-5216's `after` named
    its parent STK-5214, the Doctor's wait on it held it, STK-5214 gave its slot up, and both stood still five hours;
    the control plane dropped only an `after` on its own lineage (cp/intake.py:84-86).
    Its marks' `after` on its parent request planned onto itself is none (`own_request`; the control plane's `own_work`,
    cp/closing.py:144-155). STK-5390 (`after: STK-5169`, `after_kind: code`) was told to take out the wait that kept it
    from starting before STK-5169's contract was live (STK-5391)."""
    person, up = person_words(row, policy) if words is None else words, lineage(row, ledger)
    after = "" if words is not None else checks.after_of(row, policy)
    own = own_request(row, ledger) if after else None
    said = [*(k for k in checks.ISSUE.findall(after.upper()) if k != own),
            *checks.ISSUE.findall(("" if reason(person, policy) else person).upper())]
    return [k for k in dict.fromkeys(said) if k in up]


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


def done(key: str, ledger: Ledger) -> bool:
    """Is a plain `after` on issue `key` met, for core.dispatch `_after_met` and the WIP slots: it closed, or every
    change of it closed, one merged, and only its quiet days (core.repeats `held_quiet`) hold it open (STK-5557 held
    STK-5601, STK-5927). Control plane: only at a close (cp/lineage.py:735 `after_holds`, cp/closing.py:46)."""
    from mandately.core import repeats      # it reads core.health, which reaches core.dispatch: read at the call
    row, k = ledger.get(f"board:{key.upper()}"), key.upper()
    return row is not None and (row.closed is not None or merged(k, ledger) and k in repeats.held_quiet(ledger) and
                                all(c.closed is not None for c in changes(k, ledger)))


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
    """Each repository's deploys that came back and shipped, a train's left out, each read with the cut of the commit
    it built (core.shipper `_cuts`): a rollback ships nothing it took out (`change_live`)."""
    from mandately.core import shipper           # core.shipper reads this module
    out: dict = {}
    for d in reads.peek(ledger, "ship"):
        if d.data.get("state") == "success" and d.data.get("via") != "train":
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
    first pass on it, with no event: the `waits_on` mark's and the start date's, which are the route's date too
    (core.intake `waits`). A `waits_on` mark that opens with a time in UTC (core.checks `opens_at`) holds until that
    minute where `today` is an instant (core.checks `instant`), as the time limits and dispatch read it, and until its
    day elsewhere (STK-5555)."""
    start = checks.DAY.findall(_words(row, "until", policy) or str(row.data.get("start_date") or ""))[:1]
    days = []
    words = _words(row, "waits_on", policy)
    on = checks.opens_at(words) or (m.group(0) if (m := checks.DAY.match(words)) else "")
    if on:
        days.append((on, "waits until"))
    days += [(start[0], "starts on")] if start else []
    day, how = max(((d, h) for d, h in days if checks.to_come(d, today)), default=(None, None))
    return f"{how} {day}" if day else None


def _answered(row: Row, ledger: Ledger) -> bool:
    """Was the wait answered by a release on the work itself since it was written (module docstring)? It was written
    when its words last changed (`data.wait_since`, core.intake `_waited`). On a row read before that was kept, it
    counts from the work's filing, as a mark's always did: since STK-3280 the route's wait is the marks' (a route read
    off a first line had stood whatever was released before)."""
    since = row.data.get(SINCE)
    since = datetime.fromisoformat(since) if since else None
    return any((engine._release_word(t) or t.rule == engine.TAKEN and t.verdict == "proceed")
               and (since is None or t.at >= since) for t in engine.history(row.id, ledger))


def reason(words: str, policy: PolicySet, today: str = "") -> str:
    """What a person's wait waits on of its own, beside the issues it cites: a person or an agent of people.yml (no
    reader of a wait has the register, so health and dispatch read the same: STK-5060), or a day still to come
    (core.checks `days_in`: an ISO day or one written in prose, read against `today`, the day of the call when it is
    "", or an instant, core.checks `instant`), or a time in UTC still to come (`times_in`); the first of them, "" when
    its words name none. A wait with one stands while it does, whatever the issues it cites say:
    they are its evidence (STK-5060: STK-4821's wait of 2026-12-06 cited the closed STK-5045 while it waited for an
    agent's seat to reset on 10 Dec, and the Doctor's wait was found stale the minute it was written)."""
    who = checks._people(words, policy) or checks._agents(words, policy, None)
    if who:
        return who[0]
    today = today or datetime.now(timezone.utc).date().isoformat()
    return max((d for d in (*checks.days_in(words, today), *checks.times_in(words)) if checks.to_come(d, today)),
               default="")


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


def _ended(words: str, policy: PolicySet, ledger: Ledger, mine: frozenset = frozenset(), today: str = "") -> bool:
    """`closed`: the words name issues and no reason of their own (`reason`: a person, an agent, a day to come), and
    every one of them closed or one of `mine` (upper case keys), the work the wait is read for: a wait on that work
    itself is no wait for it."""
    keys = checks.ISSUE.findall(words.upper())
    return bool(keys) and not reason(words, policy, today) and \
        all(k in mine or (r := ledger.get(f"board:{k}")) is not None and r.closed is not None for k in keys)


def answered(row: Row, policy: PolicySet, ledger: Ledger, mine: frozenset = frozenset()) -> tuple[str, ...]:
    """`named_closed`, beside `_ended`: the steps and asks (core.intake `kind_of`) that answered a person's wait on
    the work, whatever else its words name (a person, a day, a later part): each one its words name by key, and each
    step whose `blocks` names the work, that closed (done or cancelled) since the wait was written (`wait_since`, else
    the work's filing), once every issue its words name and every step that blocks it closed, or is one of `mine`. A
    step or an ask that closed before the wait was written is its evidence, and answers nothing; () else. The wait is
    over, and core.reactions `_after` wakes whoever holds the work to go on or write what it waits on now. New
    (STK-5723): a wait that named a step and a person never ended (`reason`), and nothing woke its holder; STK-5263
    stood about three hours after its step STK-5464 closed, STK-5301 13 minutes after STK-5687, and STK-5171 15
    minutes after STK-5709 was cancelled. The control plane had no answer: a person's release alone ended a person's
    wait there (cp/intake.py:731 `person_wait`), and its after-lift woke only on an `after` (cp/afterlift.py)."""
    from mandately.core import intake            # it reads this module's readers through core.checks
    words = person_words(row, policy)
    if not words:
        return ()
    since = row.data.get(SINCE)
    since = datetime.fromisoformat(since) if since else row.opened
    key = row.id.removeprefix("board:").upper()
    named = {k: ledger.get(f"board:{k}") for k in dict.fromkeys(checks.ISSUE.findall(words.upper())) if k not in mine}
    named |= {s.id.removeprefix("board:").upper(): s for s in reads.peek(ledger, "step")
              if key in checks.ISSUE.findall(str(s.data.get("blocks") or "").upper())}
    return () if any(r is None or r.closed is None for r in named.values()) else \
        tuple(k for k, r in named.items() if intake.kind_of(r) in ("step", "ask") and r.closed >= since)


def facts(row: Row, policy: PolicySet, ledger: Ledger, today: str, names=None,
          mine: frozenset = frozenset()) -> dict:
    """The facts lifecycle.yml's `waits` rows read on `row` (module docstring), each a reader of its words or a yes:
    `today`, YYYY-MM-DD or an instant (core.checks `instant`); `names`, the waits a reader asks for (`above_waits`
    reads those of them the work above has); `mine`, upper-case
    keys an `after` naming them holds nothing for, nor a person's wait that names only them and closed ones."""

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
            "person_wait": lambda: f"waits on {w}" if (w := person_words(row, policy)) else None,
            "above_waits": lambda: _above(row, policy, ledger, today, names),
            "released_since_park": lambda: _answered(row, ledger),
            "released_since_wait": lambda: _answered(row, ledger),
            "named_closed": lambda: _ended(person_words(row, policy), policy, ledger, mine | lineage(row, ledger),
                                           today) or bool(answered(row, policy, ledger, mine | lineage(row, ledger))),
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
                                                                   upper)) is not None:
            return f"{rid.removeprefix('board:')} above it {got[1]}"
    return None


def person_words(row: Row, policy: PolicySet) -> str:
    """The words of a person's wait on the work: its `waits_on` mark unless it opens with a day or a time; "" else."""
    mark = _words(row, "waits_on", policy)
    return mark if not (checks.DAY.match(mark) or checks.opens_at(mark)) else ""


def dated(row: Row, policy: PolicySet, ledger: Ledger, today: str, asked: set[str] | None = None) -> list[str]:
    """The days still to come a person's wait on the work names (`person_words`, core.checks `days_in`: ISO or in
    prose), in order, each once, when no open work holds it; [] else. Open work holds it, so its days are context:
    an issue its words name that is open (an ask's own issue among them; a key the ledger lacks counts as open, as
    `_ended` reads it), an issue its `after` names that is open (`after_left`), or an open ask on the work that waits
    on a person (core.checks `asked`; `asked`, that set, where the caller read it once). Read by core.health
    `dated_waits`, core.wait_kinds `held_kind` and core.heals `set date`. STK-5141 waited on a person's reply to the
    open ask STK-5142, after it, and said "with no reply by 2026-12-14 the set expires": an expiry nobody waits for,
    found as a dated wait that no heal could clear (STK-5145)."""
    words = person_words(row, policy)
    days = sorted({d for d in checks.days_in(words, today) if checks.to_come(d, today)}) if words else []
    if not days:
        return []
    key = row.id.removeprefix("board:").upper()
    if any(k != key and ((r := ledger.get(f"board:{k}")) is None or r.closed is None)
           for k in checks.ISSUE.findall(words.upper())):
        return []
    return [] if after_left(row, policy, ledger) or row.id in (checks.asked(policy, ledger) if asked is None else
                                                                 asked) else days


def replied_on(row: Row, policy: PolicySet, ledger: Ledger) -> str:
    """The words of the person's wait a reply on the work answers, where the control plane flagged one
    (cp/intake.py:731 `person_wait`): host-session work in any open state, or work not released, or released by no
    person's `release` on its own row; "" when there is none. A wait whose issues all closed with no reason of its
    own (`closed`, `reason`) is over. Its
    host-session branch read no wait where metadata `waiting_on` was set, the old ask keeper's mark: here an open ask
    on the work holds the wake instead (core.reactions `ask_open`).
    Only work routed a request, an item or host-session work has one (cp/intake.py:743, a `request` or `build` row or
    host-session work): an ask's own issue, whose `waiting_on` names the person asked, and a step never do (there an
    ask child or a person's step was a `step`, tools/request_state.py `STEP_KINDS`)."""
    from mandately.core import intake            # it reads this module's readers through core.checks
    kind = intake.kind_of(row)
    words = person_words(row, policy)
    if kind not in ("request", "item", "host") or not words or row.closed is not None or \
            read(policy.waits_holds, row, policy, ledger, "", ("person",),
                  given={"released_since_wait": False}) is None:
        return ""
    return words if kind == "host" or not intake.released(row, policy, ledger) or not intake._released(row.id, ledger) \
        else ""


def held(row: Row | None, policy: PolicySet, ledger: Ledger, today: str, names=None,
         mine: frozenset = frozenset()) -> str | None:
    """Why the work on `row` waits, in a few words a person reads, or None when no row of lifecycle.yml's
    `waits.holds` asked for (`names`, every one without it) holds it. `today`: YYYY-MM-DD, or an instant (core.checks `instant`)."""
    if row is None:
        return None
    got = read(policy.waits_holds, row, policy, ledger, today, names, mine)
    return got[1] if got else None


def box(row: Row | None, policy: PolicySet, ledger: Ledger, today: str) -> str | None:
    """Why a change of the work on `row` gets no test box yet (lifecycle.yml `waits.box`), or None (core.minter)."""
    got = read(policy.waits_box, row, policy, ledger, today) if row is not None else None
    return got[1] if got else None


def merge(row: Row, policy: PolicySet, ledger: Ledger, today: str, names=None) -> tuple[str, str] | None:
    """(the verdict, its words) of lifecycle.yml `waits.merge` on the work a change is for: what keeps the change
    from merging (core.gate, core.integrator), or None."""
    return read(policy.waits_merge, row, policy, ledger, today, names)
