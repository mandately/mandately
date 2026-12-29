# SPDX-License-Identifier: BUSL-1.1
"""Needs you: whom each piece of open work waits on, decided on every pass and written on its row (STK-4878), so the
number beside Inbox in the menu is one read of the open rows (`count`), never the Inbox's own read.

The one reading of what a person's Inbox lists under "Blocked until you answer" (cli/inbox.py `data` draws it from
`found`, item for item): in its order, the runs that failed on the model's sign-in (the owner's), the ships that failed
while their ask stands (for whoever holds `ship`), the asks open for them (but those that fold into such a ship, and a
late wait's whose work closes on its own: `settles`), the releases they may give (`ready`, but those an open ask of
theirs brings), their steps, the ask issues and strays assigned to them, host-session work nobody took (for whom its
ask is, else the owner's), and work whose `Waits on:` words name them; then each issue once, the rest left off by the
rules the control plane's bucket() left them off by (`listed`, `off_needs`), and work whose wait is theirs from a day to
come kept for that day (`later`, `dated`).

The pass ends with `keep`: on each open row (an ask, a step, a request or a build), `data.needs_you` is
{person: [the kinds of their items on it]}, written only where it changed and dropped where nothing waits; a failed
ship's item is kept on the ask it stands for, which is open while it waits. The first pass after the upgrade writes it
on every open row that waits on someone, and `KEPT`, a mark set once (one set on each pass would move the change feed,
and every open page with it, when nothing changed), says the rows hold it; before that the count reads `found`. A step
its person set to Not now (core.steps `later`) is kept on its row and left out at the read, since the page sets it
between passes. What the rows say is as of the watch's last pass, which the push after it tells an open page.

Ported from the control plane's cp-needs-you (cp/steps/needs_you.py:473 `buckets` at ec376dc5): it read every open
issue into one bucket with the actor who moves it, on every pass, wrote them down (buckets.json), and counted them by
bucket (:795).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from mandately.core import asks, checks, engine, intake, reads, selection, shipper, steps, timeouts
from mandately.core.checks import ISSUE
from mandately.core.lines import _ago
from mandately.core.ledger import Ledger, Row, key_of as _key
from mandately.core.policy import PolicySet
from mandately.core.waits import own_release, stands

FIELD = "needs_you"         # on an open row: {person: [the kinds of their Inbox items on it]}
KEPT = "needs_you:kept"     # a mark, set once: a pass wrote them; none before the first pass that did
KINDS = ("ask", "step", "request", "build")     # the kinds of row an item is kept on


def _sorted(rows) -> list[Row]:
    return sorted(rows, key=lambda r: (r.opened, r.id))


def need(kind: str, row: Row, issue: str, *, id: str | None = None, on: Row | None = None) -> dict:
    """One item: its kind, the row it is about, its issue, its id on the Inbox (its ask's own, else `<kind>:<issue>`)
    and the row it is kept on (`on`, else `row`)."""
    return {"id": id or f"{kind}:{issue}", "kind": kind, "issue": issue, "row": row, "on": (on or row).id}


# --- what each kind of item is read from ----------------------------------------------------------------------------
def ships(policy: PolicySet, ledger: Ledger, person: str) -> tuple[list[dict], set[str]]:
    """Each ship that failed while its ask stands (core.shipper `failed`), for whoever holds `ship`, with the ask it
    stands for (`ask`); and the ids of the asks on its issue, so those are not listed twice."""
    if not policy.has_role(person, "ship"):
        return [], set()
    out, skip = [], set()
    for row, ask in shipper.failed(ledger):
        issue = row.data["word"]["issue"]
        skip |= {a.id for a in asks.waiting(issue, ledger)}
        out.append({**need("ship_failed", row, issue, id=row.id, on=ask), "ask": ask})
    return out, skip


def closes_at(row: Row, policy: PolicySet, ledger: Ledger) -> datetime | None:
    """When the late work a timeout's ask is about closes on its own: its last round's time plus `close_after_h`, once
    that round is asked; None while another round comes first, or when the state closes nothing."""
    late = ledger.get(str((row.data.get("timeout") or {}).get("row") or ""))
    w = timeouts.wait(late, policy, ledger) if late is not None else None
    if w is None or w.close_to is None or w.round + 1 < w.rounds:
        return None
    done = timeouts.marks(w, ledger)
    return done[w.round] + timedelta(hours=w.close_after or 0) if w.round in done else None


def asked(policy: PolicySet, ledger: Ledger, person: str, skip: set[str]) -> tuple[list[dict], list[dict]]:
    """The asks open for `person`, oldest first: (those that block until they answer, a late wait's whose work closes
    on its own, which settles)."""
    now_, settles = [], []
    for row in _sorted(ledger.rows(kind="ask", open_only=True)):
        if row.closed is not None or person not in asks.whom(row.data) or row.id in skip:
            continue
        n = need("ask", row, _key(row.refs[0]) if row.refs else _key(row.id), id=row.id)
        late = not row.data.get("asked_by") and row.data.get("timeout")
        (settles if late and closes_at(row, policy, ledger) is not None else now_).append(n)
    return now_, settles


def replies(row: Row) -> list[str]:
    """The words an ask's buttons say, `hold` aside: an agent's or the quiet period's own replies, else its shape's
    options but an `appetite <n>` (a number to choose), else the word it waits for."""
    if row.data.get("asked_by") or not row.data.get("timeout") and row.data.get("replies"):
        return list(row.data.get("replies") or [])
    shape = row.data.get("shape")
    if shape and shape.get("options"):
        return [reply for reply, does in shape["options"] if asks.counted((reply, does)) is None]
    return [asks.word(str(row.data.get("needs") or ""))]


def releases(policy: PolicySet, ledger: Ledger, person: str, now: datetime, asks_: list[dict]) -> list[dict]:
    """The requests that wait for this person's `release` (core.intake `waiting_release`), oldest first, but those an
    open ask of theirs already brings."""
    in_ask = {n["issue"] for n in asks_ if "release" in replies(n["row"])}
    return [need("release", row, _key(row.id)) for row in intake.waiting_release(policy, ledger, person, now)
            if _key(row.id) not in in_ask]


def listed_releases(policy: PolicySet, ledger: Ledger, person: str, now: datetime,
                    control_issue: str | None = None) -> list[dict]:
    """The releases on this person's Needs you, which Overview's `release` counts and the Inbox draws: those that wait
    for their `release` but those an open ask brings (`releases`), each left off as Needs you leaves it off (`listed`,
    which reads an item's kind, id and issue alone). From cli/inbox.py `releases` (STK-5028)."""
    asked_ = asked(policy, ledger, person, ships(policy, ledger, person)[1])[0]
    return listed(releases(policy, ledger, person, now, asked_), policy, ledger, person, now, None, control_issue, [])


def signins(policy: PolicySet, ledger: Ledger, person: str) -> list[dict]:
    """The issues whose agent run failed on the model's sign-in (core.intake `signin`), for the owner."""
    return [need("signin", r, _key(r.id)) for r in _sorted(ledger.rows(kind="request", open_only=True))
            if r.closed is None and r.data.get("signin")] if person in policy.owner else []


def own_steps(policy: PolicySet, ledger: Ledger, person: str, hidden: dict[str, dict],
              today: str = "") -> list[dict]:
    """The open steps that name this person (core.steps `owner`), oldest first, but those they set to Not now until a
    later time (`hidden`, core.steps `later`) and those that wait for an `after` or a day (core.steps `waiting`, read
    at `today`, YYYY-MM-DD or an instant, the clock's when ""), which come on the first pass after it is met
    (STK-5655)."""
    out, today = [], today or checks.instant(datetime.now(timezone.utc))
    for row in _sorted(ledger.rows(kind="step", open_only=True)):
        key = _key(row.id)
        if row.closed is not None or steps.owner(policy, row) != person or \
                key in hidden and policy.person(str(hidden[key]["by"])) == person or \
                steps.waiting(row, policy, ledger, today) is not None:
            continue
        out.append(need("step", row, key))
    return out


def ask_issues(policy: PolicySet, ledger: Ledger, person: str) -> list[dict]:
    """The ask issues on the board assigned to this person (lifecycle.yml `asks`), as the control plane's bucket() listed
    an issue assigned to a person (cp/steps/needs_you.py:427 at ec376dc5, `people.assigned`). One assigned to nobody
    asks nobody: a train's issue waits unassigned until its `ship` ask is posted there (core.shipper `_file_ticket`)."""
    return [need("ask_issue", r, _key(r.id)) for r in _sorted(ledger.rows(kind="request", open_only=True))
            if r.closed is None and (r.data.get("route") or {}).get("kind") == "ask" and r.data.get("assignee")
            and policy.person(str(r.data["assignee"])) == person]


def strays(policy: PolicySet, ledger: Ledger, person: str) -> list[dict]:
    """The open issues still assigned to this person that intake recorded as strays (core.intake `open_strays`)."""
    return [need("stray", r, _key(r.id)) for r in intake.open_strays(policy, ledger, person)]


PUT_BACK = "host.put_back"      # host work a session took and left, put back as nobody's take (core.heals `put back`)


def taken(rid: str, policy: PolicySet, ledger: Ledger) -> bool:
    """Has a session taken the host work (a take note, core.engine `TAKEN`) or moved it into the start state from
    another, since the last time a heal put it back (PUT_BACK)? A `release` alone takes nothing: released host work
    still waits for a session, as the control plane's bucket() listed it (`host_queued` and `released_lineage`,
    cp/steps/needs_you.py:433-436 at ec376dc5, STK-3502). Nor does any other event on work that sits in the start
    state (a comment, a metadata edit, the put back itself), which records that state as its `to_state` too: as the
    control plane read a take, its take note or a move out of backlog or todo (tools/request_state.py:49, :322-335 at
    ec376dc5, STK-2124). Read as a take, each comment undid the put back (STK-6487). Put back, the row is there, so a
    move records the state it left (core.engine `apply`): a record that names none moves nothing."""
    hist = engine.history(rid, ledger)
    back = max((t.at for t in hist if t.rule == PUT_BACK), default=None)
    return any((t.rule == engine.TAKEN and t.verdict == "proceed" or
                t.to_state == policy.start_state and t.from_state != t.to_state
                and (back is None or t.from_state is not None)) and (back is None or t.at > back) for t in hist)


def held(row: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> bool:
    """Does a host session hold the host work on `row`: one took it (`taken`) and the work's last event is less than
    lifecycle.yml `cracks.session_min` ago? A session runs for hours with nothing on the board (STK-5188, read as left
    26 minutes after its take note, STK-5191); quiet past that, the session left it (STK-3187, STK-3388, STK-3765). New:
    the control plane had no session length, as its list kept host work with no wait on the owner's, taken or not
    (cp/steps/needs_you.py:433-436 at ec376dc5, tools/request_state.py:293-301 `host_queued`)."""
    return intake.kind_of(row) == "host" and now - row.updated < policy.session_for and \
        taken(row.id, policy, ledger)


def changing(policy: PolicySet, ledger: Ledger) -> set[str]:
    """The keys of the issues an open change names (a `land` row neither merged, reverted nor closed, as
    core.closing's `is_open` reads it, by its `issue` or a board ref): the change moves them, through its checks and
    its merge (STK-5135, read as moved by nobody while a pull request naming it was open)."""
    done = {policy.change_state("pr.merged"), policy.change_state("push.main"),
            policy.change_state("change.reverted")} - {None}
    out: set[str] = set()
    for r in ledger.rows(kind="land", open_only=True):
        if r.closed is None and r.state not in done:
            out |= {str(r.data["issue"]).upper()} if r.data.get("issue") else set()
            out |= {x.removeprefix("board:").upper() for x in r.refs if x.startswith("board:")}
    return out


def hosts(policy: PolicySet, ledger: Ledger, person: str) -> list[dict]:
    """Host-session work nobody took yet, or that a heal put back once the session that took it left it (`taken`,
    PUT_BACK): for whom its host session's ask is (core.asks `host_person`: the work's person where people.yml
    `ask_to` names `filer`, STK-5344), else the owner's, as a host session ran on the owner's machine."""
    return [need("host", r, _key(r.id)) for r in _sorted(ledger.rows(kind="request", open_only=True))
            if r.closed is None and (r.data.get("route") or {}).get("kind") == "host"
            and not taken(r.id, policy, ledger)
            and person in ([h] if (h := asks.host_person(policy, _key(r.id), ledger)) else policy.owner)]


def waits(policy: PolicySet, ledger: Ledger, person: str, today: str, skip: set[str]) -> list[dict]:
    """Open work whose `Waits on:` words name the person (core.checks `wait_of`, by people.yml's names and aliases):
    only they move it (STK-3042 B46), but for a wait that names an issue or a day, which `off_needs` leaves off. An
    issue another item shows is left to that item (`skip`), and an ask issue is an ask or nothing (`ask_issues`): its
    `waiting_on` is lifecycle.yml `asks.extra`'s, naming whom its ask goes to (STK-3995, a train's issue with no ask
    open)."""
    out = []
    for kind in ("request", "build"):
        for row in _sorted(ledger.rows(kind=kind, open_only=True)):
            key = _key(row.id)
            if row.closed is not None or key in skip or not row.id.startswith("board:") or \
                    (row.data.get("route") or {}).get("kind") == "ask":
                continue
            w = checks.wait_of(row, policy, ledger, today)
            if w is not None and w.on and person in {policy.person(p) for p in w.people}:
                out.append({**need("waits", row, key), "wait": w})
    return out


# --- what is not on Needs you ----------------------------------------------------------------------------------------
# The control plane's bucket() (cp/steps/needs_you.py:421-470 at ec376dc5, STK-3435) left these off STK-697's Needs you,
# one rule each, read from the ledger and the rules. A stray (assigned to the person) is theirs before the last three,
# as `people.assigned` came before them there (:427). Host-session work is theirs before `after`, as `host_queued` came
# before it there (:433-436); parked work and a wait leave it off, as they left `host_queued` (tools/request_state.py
# :293-301). Steps and the asks themselves are never left off.
OFF = ("standing", "asked", "after", "parked", "waits")
OFF_FOR = {"release": OFF, "host": ("standing", "asked", "parked", "waits"), "waits": OFF,
           "stray": ("standing", "asked")}
STARTS = "starts "      # off_needs' reason for a wait of the person's that starts on a day to come


def asked_children(policy: PolicySet, ledger: Ledger) -> dict[str, str]:
    """Each issue an open ask child is under, by key: that child's key. An ask issue under it (core.asks `is_issue`),
    or the own issue an open ask was posted on (`child`, core.asks `on_child`)."""
    out: dict[str, str] = {}
    for r in _sorted(ledger.rows(kind="request", open_only=True)):
        if r.closed is None and r.data.get("parent") and asks.is_issue(r, policy):
            out.setdefault(str(r.data["parent"]).upper(), _key(r.id))
    for r in _sorted(ledger.rows(kind="ask", open_only=True)):
        if r.closed is None and r.data.get("child") and r.refs:
            out.setdefault(_key(r.refs[0]).upper(), str(r.data["child"]))
    return out


def standing(row: Row, control_issue: str | None) -> bool:
    """Is the issue standing work: a classes.yml `standing` row names it, or it is the control issue (`off_needs`)."""
    route = row.data.get("route") or {}
    return "standing" in (route.get("start"), route.get("read")) or \
        _key(row.id).upper() == str(control_issue or "").upper()


def _starts(row: Row, today: str, policy: PolicySet) -> str | None:
    """Its start date while that is still to come (core.selection's reading, as `row_wait` reads it)."""
    return selection._start_to_come(row.data, row.data.get("metadata") or {}, today, policy)


def off_needs(row: Row, policy: PolicySet, ledger: Ledger, person: str, today: str, asked: dict[str, str],
              rules: tuple[str, ...] = OFF, control_issue: str | None = None) -> str | None:
    """Why the issue on `row` is not on `person`'s Needs you, though an item would list it, in a few words; None when it
    is. The rules, in bucket()'s order, each with its line there (which of them an item's kind runs: `OFF_FOR`):
      standing  a classes.yml `standing` row names it, or it is the control issue (connections.yml `control`), where
                the team's words are said (:425, whose standing issues held the control issue)
      asked     an ask child of it is open (`asked_children`, :414-416), or an ask to this person on it: it is
                listed once, as the ask
      after     its `after` names an open issue (:443; core.checks `after_of`, the one reading of `after`);
                host-session work is listed before it (:433-436)
      parked    it is parked (:445; core.checks `is_parked`: the `parked` mark)
      waits     it waits on someone else, or on a day to come (:446, :449; core.checks `wait_of`, the marks intake
                routes on); a wait on this person is theirs (`waits`), from its start date when
                that is still to come (`STARTS`, `dated`): bucket() parked work on a start date to come (:431-432 for
                host-session work, :447) before it read its wait (:449). A wait on another issue, or on a day to come,
                is nobody's however its words name them, while it stands (core.waits `stands`): their part of it is
                that issue, an ask or a step, listed by itself once it is their turn. bucket() read a name alone, as
                a wait named no issue then; here it listed STK-6065 beside its own step STK-6076, and STK-6222 two
                weeks before its step's day. A wait for the work's own release is its release's item, never off"""
    key = _key(row.id).upper()
    if "standing" in rules and standing(row, control_issue):
        return "standing work"
    if "asked" in rules and key in asked:
        return f"its ask is {asked[key]}"
    if "after" in rules:
        after = [k.upper() for k in ISSUE.findall(checks.after_of(row, policy))]
        if any((r := ledger.get(f"board:{k}")) is not None and r.closed is None for k in after):
            return f"after {checks.after_of(row, policy)}"
    if "parked" in rules and checks.is_parked(row, policy):
        return "parked"
    w = checks.wait_of(row, policy, ledger, today) if "waits" in rules and not own_release(row, policy, ledger) else None
    if w is not None and w.on and person not in {policy.person(p) for p in w.people}:
        return f"waits on {w.on}"
    start = _starts(row, today, policy) if w is not None and w.on else None
    if start:                                   # a wait of this person's, from its start date
        return f"{STARTS}{start}"
    days = sorted(d for d in (w.days if w is not None and not w.on else ()) if d > today)
    return f"waits until {days[0]}" if days else \
        stands(row, policy, ledger, today, ("date", "person")) if w is not None else None


def dated(row: Row, policy: PolicySet, ledger: Ledger, person: str, today: str) -> dict | None:
    """The day work whose wait is `person`'s becomes theirs, with its wait's words, {day, then}: its start date, while
    that is to come (core.selection's reading, as `row_wait` reads it); None without one, or for a wait on someone
    else. The control plane's bucket() parked such work on its start date (cp/steps/needs_you.py:431-432 for host-session
    work, :447) before it read its wait (:449), and its page listed it on that day, under Coming to you, when that wait
    was a person's (:668-672). `off_needs` leaves it off Needs you; `found` returns it as `later`."""
    w = checks.wait_of(row, policy, ledger, today)
    if w is None or not w.on or person not in {policy.person(p) for p in w.people}:
        return None
    day = _starts(row, today, policy)
    return {"day": day, "then": w.on} if day else None


def listed(items: list[dict], policy: PolicySet, ledger: Ledger, person: str, now: datetime,
              asked: dict[str, str] | None = None, control_issue: str | None = None,
              later: list[dict] | None = None) -> list[dict]:
    """The items that stay on Needs you: each kind `OFF_FOR` names left off by its rules (`off_needs`) or when an item
    before it names its issue already, so each issue is listed once; and an ask issue that is the own issue of an open
    ask to this person, or the issue it was posted on (a train's `ship` ask, core.shipper), left to that ask's item, so
    an ask is listed once (STK-3994, a train's issue given to the owner with its `ship` ask on 21 November 2026).
    `asked`: `asked_children`, when the caller read it already. `later`: where an item left off for a wait of this
    person's that starts on a day to come goes, with that day and the wait's words (`coming`, `dated`)."""
    today = now.date().isoformat()     # a day: these read a wait's whole days (core.checks `wait_of`)
    mine = [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and person in asks.whom(r.data)]
    own = {str(r.data["child"]).upper() for r in mine if r.data.get("child")} | \
        {_key(ref).upper() for r in mine for ref in r.refs}
    asked = {**{_key(ref).upper(): _key(ref) for r in mine for ref in r.refs},
             **(asked_children(policy, ledger) if asked is None else asked)}
    out, listed, ids = [], set(), {r.id for r in mine}      # an ask's own item (its id is its row's) is never left off
    for i in items:
        rules = OFF_FOR.get(i["kind"]) if i["id"] not in ids else None
        if i["kind"] == "ask_issue" and i["issue"].upper() in own or rules and i["issue"] in listed:
            continue
        row = ledger.get(f"board:{i['issue']}") if rules else None
        why = off_needs(row, policy, ledger, person, today, asked, rules, control_issue) if row is not None else None
        if why:
            day = dated(row, policy, ledger, person, today) if later is not None and why.startswith(STARTS) else None
            if day is not None:
                later.append({**i, "coming": day})
            continue
        listed.add(i["issue"])
        out.append(i)
    return out


# --- one person's Needs you -----------------------------------------------------------------------------------------
@dataclass
class Found:
    now: list = field(default_factory=list)         # Needs you, in the order found (the Inbox ranks it)
    ready: list = field(default_factory=list)       # the releases among them, as read before the rest (its batch)
    later: list = field(default_factory=list)       # left off until a start date to come, each with `coming`
    settles: list = field(default_factory=list)     # a late wait's asks whose work closes on its own


def found(policy: PolicySet, ledger: Ledger, person: str, now: datetime, control_issue: str | None = None,
          make: Callable[[dict], Any] | None = None, hidden: dict[str, dict] | None = None) -> Found:
    """What waits on `person` now (the module's reading), each item `make(need)` (the item as `need` gives it when
    None). `hidden`: the steps out of their Inbox (core.steps `later` at `now` when None)."""
    make = make or (lambda n: n)
    failed, skip = ships(policy, ledger, person)
    mine, settles = asked(policy, ledger, person, skip)
    children = asked_children(policy, ledger)
    out = Found(settles=[make(n) for n in settles])
    asks_ = [make(n) for n in mine]
    out.ready = listed([make(n) for n in releases(policy, ledger, person, now, mine)], policy, ledger, person,
                          now, children, control_issue, out.later)
    got = [*map(make, signins(policy, ledger, person)), *map(make, failed), *asks_, *out.ready,
           *map(make, own_steps(policy, ledger, person, steps.later(ledger, now) if hidden is None else hidden,
                                checks.instant(now))),
           *map(make, ask_issues(policy, ledger, person)), *map(make, strays(policy, ledger, person)),
           *map(make, hosts(policy, ledger, person))]
    got += map(make, waits(policy, ledger, person, now.date().isoformat(), {i["issue"] for i in got}))
    out.now = listed(got, policy, ledger, person, now, children, control_issue, out.later)
    return out


# --- kept on the rows, and counted ----------------------------------------------------------------------------------
def people(policy: PolicySet, ledger: Ledger, today: str) -> set[str]:
    """Everyone an item can wait on: people.yml's people, and whoever an open ask, step, route, ask issue, stray or
    wait names."""
    out = {*policy.holders(None), *policy.aliases.values()}
    for r in reads.peek(ledger, "ask", open_only=True):
        out.update(asks.whom(r.data))
    for r in reads.peek(ledger, "step", open_only=True):
        out.add(steps.owner(policy, r) or "")
    for kind in ("request", "build"):
        for r in reads.peek(ledger, kind, open_only=True):
            out.update((r.data.get("route") or {}).get("holders") or [])
            if r.data.get("assignee"):
                out.add(policy.person(str(r.data["assignee"])))
            if (r.data.get("stray") or {}).get("owner"):
                out.add(r.data["stray"]["owner"])
            w = checks.wait_of(r, policy, ledger, today) if r.id.startswith("board:") else None
            out.update(policy.person(p) for p in (w.people if w is not None and w.on else ()))
    out.discard("")
    return out


def keep(policy: PolicySet, ledger: Ledger, now: datetime, control_issue: str | None = None) -> int:
    """Write on each open row whom it waits on (`FIELD`), where that changed; how many rows were written."""
    want: dict[str, dict[str, list[str]]] = {}
    for person in sorted(people(policy, ledger, now.date().isoformat())):
        for n in found(policy, ledger, person, now, control_issue, hidden={}).now:
            want.setdefault(n["on"], {}).setdefault(person, []).append(n["kind"])
    written = 0
    for kind in KINDS:
        for row in reads.peek(ledger, kind, open_only=True):
            if row.data.get(FIELD) == want.get(row.id):
                continue
            mine = ledger.get(row.id)
            if want.get(row.id):
                mine.data[FIELD] = want[row.id]
            else:
                mine.data.pop(FIELD, None)
            ledger.put(mine)
            written += 1
    if not ledger.marks(KEPT):
        ledger.set_mark(KEPT, now.isoformat())
    return written


def count(policy: PolicySet, ledger: Ledger, person: str, now: datetime) -> int | None:
    """How many items wait on `person` now, as the rows say (`keep`), but their steps set to Not now since; None before
    a pass wrote them (`KEPT`)."""
    if not ledger.marks(KEPT):
        return None
    hidden = steps.later(ledger, now)
    n = 0
    for kind in KINDS:
        for row in reads.peek(ledger, kind, open_only=True):
            kinds = (row.data.get(FIELD) or {}).get(person)
            if kinds:
                key = _key(row.id)
                n += len(kinds) - (kind == "step" and key in hidden and policy.person(str(hidden[key]["by"])) == person)
    return n


# --- the order of what needs a person (STK-5028, from cli/inbox.py) --------------------------------------------------
def waiting_on(policy: PolicySet, ledger: Ledger) -> dict[str, list[str]]:
    """The open issues that wait on each issue, by key, each list by number: those under it (their `parent`) and those
    whose `after` names it (core.checks `after_of`). How many is how much the item blocks (`rank`)."""
    out: dict[str, set[str]] = {}
    for r in ledger.rows(kind="request", open_only=True):
        if r.closed is not None:
            continue
        on = {str(r.data["parent"]).upper()} if r.data.get("parent") else set()
        on |= {k.upper() for k in ISSUE.findall(checks.after_of(r, policy))}
        for k in on:
            out.setdefault(k, set()).add(_key(r.id))
    return {k: sorted(v, key=by_number) for k, v in out.items()}


def by_number(key: str) -> tuple[str, int]:
    """An issue key's place in a list by number: its prefix, then its number."""
    prefix, _, n = key.rpartition("-")
    return prefix, int(n) if n.isdigit() else 0


def rank(items: list[dict], blocked: dict[str, list[str]], now: datetime, classes: list[str]) -> list[dict]:
    """Problems first, the oldest first; then by how many open issues wait on the item (`waiting_on`; the issues
    themselves are its `holds`), more impact (`classes`, classes.yml's order; an item with no class last), and the
    longest wait. Each item says why it sits where it does."""
    for i in aged(items, now):
        i["holds"] = list(blocked.get(i["issue"].upper(), ()))
        i["blocks"] = len(i["holds"])
        if i["rank"]:
            continue
        i["rank"] = f"blocks {i['blocks']:,} {'issue' if i['blocks'] == 1 else 'issues'}" if i["blocks"] else \
            f"waiting {i['age']}" if i["age"] else ""

    def order(i: dict):
        since = datetime.fromisoformat(i["since"]) if i["since"] else now
        k = i["klass"] or ""
        klass = classes.index(k) if k in classes else len(classes)        # no class: last
        return (not i["problem"], -i["blocks"], 0 if i["problem"] else klass, since, i["id"])   # problems: oldest first
    return sorted(items, key=order)


def aged(items: list[dict], now: datetime) -> list[dict]:
    """Each item with how long it has waited, as the page says it: "40 minutes", "3 hours", "2 days"."""
    for i in items:
        i["age"] = _ago(datetime.fromisoformat(i["since"]), now) if i["since"] else ""
    return items
