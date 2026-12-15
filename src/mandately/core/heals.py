# SPDX-License-Identifier: BUSL-1.1
"""Heals (STK-4540): what Mandately fixes by itself about a finding the watch keeps on the ledger (core.health `keep`),
by heals.yml's rows (core.policy `_heals`: the default pack's, and a team's beside them, a row of the same name in
place of the pack's). A row reads one kind of finding (`finding is <kind>`) and the holds it waits behind, and takes
one action of ACTIONS on the finding's subject, or wakes someone with its `text`. It runs through the reactions
executor (core.reactions, the fact `finding.open`), so it has the executor's `once`, `max`, `after_min`, holds, write
gate and loop breaker: one act per finding spell and row, its event `<finding row>@<spell's since>#heal.<row>`, a
later one `#2` on.

A finding row moves as a row acts on it (core.health STATES): `open`, or `verifying` from its `verify_at` on, to
`healing` as the act is recorded (`healed`: HEALING, `attempts` counted up, the row's name kept as `heal` and its acts
in this spell as `tries`), then at once to `verifying` (VERIFYING), with `verify_at` the row's `verify_min` minutes on
and `escalate` the row's. The watch's pass resolves it on the first pass that finds it no more (core.health `keep`),
unless a run goes on its work in a spell a heal acted on: then its spell stands until the run ends (`_run_keeps`).

Verify and escalate (STK-4542), the job model (core.queue's `failing` and `streak`, core.notify's one notice a spell)
at the level of the system. After `keep`, the same pass reads each finding still there whose heal came in an earlier
pass and whose `verify_at` has come (`verify`): the heal did not hold. Its row keeps `failing_since`, when the first
heal of the spell was found not to hold, and `streak`, how many in a row did not (UNHEALED). While the row that healed
last has heals left (`tries` under its `max`), the finding is `open` again and that row heals it again (`due`). Once it
has none, the finding is `escalated` (ESCALATED), once a spell (core.health `keep` sets each spell anew, `spell` its
count): its `escalated` holds when, the row, and who it goes to of the row's `escalate`, in its order. A row may also
do `escalate` itself (ACTIONS), with no heal of its own: the kinds nothing fixes by rule go on at once, or `after_min`
on. A finding no row reads goes on too, so a kind added later is never silent (STK-4996), nor a finding whose kind's
rows all leave it out by their `when` (STK-5010: `machine_held` naming nothing that held its work went nowhere for
19 hours): the default pack's `other_kinds` row reads `finding is other`, which core.policy `_others` makes each finding
no other row reads (core.reactions `row_reads`), the team's rows included, of every kind but those a person hears of
another way (core.health OPS, TOLD and LEVERS). It sends them on past their kind's normal time, at least an hour after
first seen, to the doctor and then the owner's digest; a team turns it off (`off: true`) or reads a finding in a row
of its own. The control plane listed every open hygiene finding in its daily digest (tools/hygiene.py:947-960), which
was its answer for a kind no rule fixed.
- The roles of the register an agent acts as (the doctor role first, in the default pack) are woken on the finding's
  issue, each once a spell, through the reactions executor (`finding.escalated`, core.policy `_escalations`), with its
  holds and its write gate (`passed_on`, PASSED_ON). A role the register does not name, names with no agent, or whose
  agent is on no board the watch reads, is passed by: no wake, nothing to wait for.
- The people with the rights the row names (people.yml, such as `owner`) read it in one daily digest (core.notify
  `digest`, never one notice a finding): from `people_at`, the time the last role was woken and the row's `verify_min`
  more, or the escalation itself when no role is woken. A row whose `escalate` names no right reaches no person.
The control plane kept its hygiene findings by first-seen day and told a person in its daily digest, an urgent new one
at once (tools/hygiene.py:936 `merge`, :947 `digest_lines`, :2083-2093); it had no answer for a heal's outcome: nothing
verified a fix, and no agent was woken on a finding before a person.

The doctor's hand (STK-4543): the agent of a role that may `heal` (core.roles MAY, the default pack's Doctor), woken on
a finding that went on, sorts it through the `heal` tool (core.tools), which calls `sort`, never the board itself:
- `wait`: a real wait, recorded in the issue's `waits_on` mark, so the finding clears on a later pass. A wait on a day
  (one its words name, ISO or in prose, with no person and no open issue) is recorded with the day first, YYYY-MM-DD,
  which core.waits reads as the day (`_dated`, STK-5060). It names what ends it, as core.health `stale_waits` reads a
  wait: an issue by its key (its merge or its ask), a day still to come, or a person or agent of people.yml (`_wait`).
- `upkeep`: one act its row lets a role do by hand (`by_hand`: the row's `by_hand`, else its own `then`), on the
  finding's subject as a heal does it (ACTIONS), or `wake <role>`, a role of the register told what the doctor says,
  on the finding's issue, else on the control issue (a finding about an agent, `idle_with_work`).
  Never `cancel step` (a person's step is theirs) and never while a hold a person set stands (HELD): a hold is never
  lifted by hand.
- `person` and `defect`: what a person must do, or the escape triage's class (`one-off`, `repeated` with two real
  instances, `design`): its people read it in the next digest (`people_at` now), with the doctor's words.
A row's `clears_by` names which of `wait` and its acts clear its kind (`_clears`, STK-5255): any other is refused,
naming those that do; a row without one refuses none, and one whose `clears_by` is empty takes none, as nothing done by
hand clears its kind (STK-5364); `person` and `defect` are always taken. An act that changes nothing (`Nothing`: it
had nothing to do, or the board cannot make its write) is refused too, naming the sorts that clear it, never recorded
as a fix by hand (STK-5364: on 2026-12-10 `look again` on STK-5027's `late` finding dropped nothing and was recorded
as a fix). Its acts by hand are
only those (`by_hand`), so its wake offers none the tool refuses (STK-5340). The tool sorts the finding the wake names
(its id, which the agent gives as `finding`), else the one the role's last wake on the issue was about (`to_sort`): one
that cleared or is not escalated now is refused saying so, never swapped for another left on the issue. The wake says what
raised the finding (`raised`): the refusal's own words, a late work's limit, what holds a close. A role woken that
records no sort in UNSORTED is woken once more (`unsorted`, core.reactions `_escalated`), and the digest says its wakes
went unsorted (core.notify `_digest_line`). STK-5241's record of 2026-12-08 held 23 doctor wakes: 5 got no sort, 2 a
sort that could not clear them, and 11 a wait whose words nothing ended. The control plane had no doctor to port from.
Each sort is recorded on the finding row (SORTED, `escalated.sorted`); the finding stays `escalated` until a pass finds
it no more, so a fix by hand that did not hold still reaches the digest. A sort whose words name a part after `->`, as
an escape line does (core.repeats `escape_class`), records it as the finding's class (CLASS), and a `defect` that names
none is refused (STK-5238). A code or rules file with no key (lifecycle.yml `repeats.keyed`) is no class: a `defect`
that names one is refused, saying what to add, and any other sort that names one records no class, so its spell counts
under its finding's own kind and cause (STK-5622). A `wait` or an `upkeep` is a fix by hand, and is also recorded as a heal on the finding's
spell (HEALING, `hand` in its data, as `healed` records a rule's heal, with its class), so core.repeats counts it as a
time its class came back: only a heals.yml row's heal is a heal working. A `wait` on a day, a person of people.yml or
open work other than the finding's own is a real wait (`real_wait`, REAL), which core.repeats leaves out. Before
STK-5238 a spell fixed by hand counted as a heal working, and the same fix of one kind by hand again and again filed a
request for a heals.yml row (STK-5011). New: the control plane had no agent for its findings (its hygiene script fixed
by rule or told a person).

The actions, each general, each on the finding's subject as the ledger holds it (an issue, an ask, a step or a
change), each giving what it did in a sentence a person reads. One that has nothing to do, or that this board cannot
make, says so and counts as the heal: the finding then waits to verify, never retried on every pass. Its record says
it changed nothing (NOTHING), so a pass that finds the finding no more after it is no heal that held: when it is the
spell's last heal, core.repeats counts the spell as though no heal came, a time the finding came back unless it cleared
within its kind's normal time (STK-5745: in the week to 2026-12-14, 18 of 23 `idle_with_work`
heals changed nothing, and 20 came back within 48 hours, each clear read as a heal working). A write the board
refused raises Failed, and the next pass tries again with nothing recorded (core.reactions `_one`).
- `wake <whom>`: core.reactions' own wake (a role of the register, `holder`, `assignee` or `filer`), told the row's `text`
  (`said`: the finding's names and its facts', such as `machine_held`'s `{holds}`), on the finding's issue, else on
  the control issue the watch reads. A row kept before its kind gave a fact the text names (`finished_open`'s `holds`
  came with mandately#675) still wakes: on the finding and the row's `why`, saying which fact is not kept yet, never
  a raw `{name}` and never a KeyError that stops the pass's wake phase ahead of core.health `keep` (STK-5081).
- clear wait: the issue's `waits_on` mark taken off (or the wait mark the finding's facts name, `mark`).
- after own: the issue's own items (an issue below it) its `waits_on` mark names added to its `after`, and the mark
  taken off when it names nothing else (no other issue, person or agent).
- set date: the dates its `after` names (core.checks `dates_of`) moved to its `until` mark, the latest of them, unless
  that mark holds a later day; its `after` keeps its issues. And a person's wait whose words name one day still to
  come that no open work holds (core.waits `dated`) opened with that day, YYYY-MM-DD, which core.waits reads as the
  day (`day_to_come`), as `wait_kinds` says this heal does (STK-5145). A wait that names several such days, or a person
  of people.yml beside its one day, stays as it is, and the heal says so: the default pack's next row wakes the
  Conductor on it, naming the days.
- close ask: an ask that closed whose own issue is still open has that issue closed (core.inboxes closes it as the ask
  closes; this is the one it missed): the finding's ask, or the ask its facts name when it is about the ask's own
  issue (core.health `ask_issues`). An open ask whose reason ended (core.health `stale_asks`) is ended by rule, never
  with a person's word (`_ended`): a note saying why on its issue, then the ask closed as `moved`, a departure's `ship`
  ask as the departure ends one with nothing left to ship (STK-5252). The control plane ended a timeout ask whose rule
  no longer held so, with a note on its issue (cp/steps/timeouts.py:736-779 `expire_asks`).
- cancel step: a person's step still open is moved to the board's cancelled status: the finding says its reason ended.
- look again: the marks a read keeps (the finding's facts' `marks`, else the board read of its issue, core.watch
  READ) dropped, so the next pass reads it again.
- rerun check: the box check of the finding's change runs again at its head, through the Minter's own recheck mark
  (core.minter AGAIN), once per head.
- drop above: the issues of its own lineage taken out of the finding's issue's `after` (core.health `stuck`, core.waits
  `lineage`): that work stays open while it is, so that part held nothing (core.waits `on_itself`). The rest stays.
- put back: host-session work a session took and left (core.health `unclear`) put back as host work nobody took
  (core.needs_you PUT_BACK, a ledger record): it is on the owner's Inbox to take again (core.needs_you `hosts`) until a
  session's take note or a move to the start state takes it, and no longer unclear. Host work with no mover goes to its
  person: the Conductor can move neither a session's work nor a person's host work (STK-5191). Ported from the control
  plane's needs-you list, which kept host work with no wait on the owner's list, "start a host session", taken or
  not (cp/steps/needs_you.py:433-436 at ec376dc5, tools/request_state.py:293-301 `host_queued`).
- give work: for an agent idle with work (core.idle, STK-4672), the slots (places in progress) the finding's facts name
  are freed where the request's work still waits on no agent (core.dispatch `_free`, the A6 record, rule `selection.admit.freed`), and the
  next requests are admitted (core.dispatch `admit`); the same pass's dispatch, which runs right after the heals, gives
  out their items. The default pack's next row wakes the Conductor when that did not hold.
- run <command>: a command the team declares in heals.yml `commands` (core.policy HealCommand: its words, the kinds of
  finding it may act on, whether it can be undone, who may run it, and whether it acts in production), run on the
  finding's subject by Mandately's stack as a job (core.queue `take_heals`), never in an agent's container. Its words
  are filled in one by one from the finding (`{subject}`, `{issue}`, `{kind}`) and its facts (`{name}`, `{repo}`,
  ...), so a value is one word and never an option. The limits, as the consent rules have them (`guard`): one that
  acts in production always asks; one with a `cost` never runs as the stack unasked; one that can be undone runs; one
  that cannot runs where heals.yml `consents` names it and its object (the command and the kind of finding). Past
  those, where the doctor's grant names it (an agent's `action: heal <command> on <kind>` line of people.yml
  `consent`, core.deputies, STK-4843, or `on any` for a command that only reads, `reads`, STK-4996), it runs as the
  doctor (core.doctor, STK-4666: the Never list, then its cap, its own key, an act row citing the grant), as the
  doctor's hand runs it (`_doctors_run`); else it asks once. A command with `grant_only` runs only that way: never as
  the stack and never asking, as the team's own rules ask its person (a land the App may not push, core.permits; the
  agents to push, lifecycle.yml's `agents_differ`), so with no grant its heal says nothing ran (STK-4996). The ask goes to
  the holders of the command's `by` on an issue filed for the ask alone, as core.spend's asks are: never on the
  finding's own issue, where a `go` would also merge a change, nor on the control issue, where a `hold` would hold the
  whole team. One per spell and command (`_ask`), and a holder's `go` runs it on the next pass
  (`settle`); `hold`, or the finding clearing first, runs nothing. The queue keeps each run's end as a mark, which
  `settle` records on the finding's row. Such a heal acts when the command runs, not when it is asked for: while its
  ask is open or the stack has not run it (`waits`), no heal comes again and `verify` passes it by, and once it ran,
  or the answer runs nothing, `verify_at` is the row's `verify_min` on from then. The control plane's only acts of its own were two that could be undone,
  each written to its log first (tools/hygiene.py:107-111, :513-561), and it took an `action:` consent only with an
  exact object (policy/consent.yml:92-95) and a production reset only on a person's reply (cp/watch/prod.py:12-15).

The one-off heals Mandately had before this table each stay in place, each already a rule row of its own file that acts
on its own fact before any finding exists; a heal row on its finding would act a second time:
- a run that never started is woken again (core.starts `settle`): lifecycle.yml `run.starts` (`within_min`, `retries`,
  `every_min`), minutes after the assignment or mention, before dispatch gives more; `unstarted` is the record of its
  miss, read after its retries.
- a run with no end is closed `dead` (core.timeouts `end`): lifecycle.yml run states' `timeout_h` and `close_to`, a
  ledger-only close with no board write, on every pass.
- the Integrator brings a change behind its base up to date (core.integrator `_update`): its rows' `behind` fact, read
  from the forge inside the merge check's pass at the change's head.
- the Minter runs a flaky box check again (core.minter `_rerun`, `again`): connections.yml `cloud.reruns` rows, inside
  the box check, before it gives a verdict.
- the Lander lands a closed change again (core.lander `relands`): once per closed land, inside its own pass.
- the loop breaker (core.reactions `_breaker`): selection.yml `params.loop`, a hold inside this executor, heals included;
  its trip is the `loops` finding.
"""
from __future__ import annotations

import json
import shlex
import string
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Sequence

from mandately.adapters.base import PartlyFiled, offers
from mandately.core import asks, checks, doctor, engine, intake, metrics, minter, queue
from mandately.core import agents as core_agents
from mandately.core import waits as core_waits
from mandately.core.events import Actor, Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.lines import and_list
from mandately.core.playbooks import WAIT_MARKS
from mandately.core.policy import HealCommand, PolicySet, Reaction, reads_only
from mandately.core.roles import MANDATELY, Role

HEALING, VERIFYING = f"{metrics.FINDINGS}healing", f"{metrics.FINDINGS}verifying"   # the rules of a finding's moves
UNHEALED, ESCALATED = f"{metrics.FINDINGS}unhealed", f"{metrics.FINDINGS}escalated"
PASSED_ON = f"{metrics.FINDINGS}passed_on"      # a role of `escalate` woken about it (`passed_on`)
WOKE = "woke"                                   # a PASSED_ON record's data: the role it woke (`to_sort`, STK-5340)
RUN, RAN = f"{metrics.FINDINGS}run", f"{metrics.FINDINGS}ran"     # a command's ask and run, and its end, recorded
ASKED = "asked"                         # a finding row's data: the ask of a `run` that waits, {issue, ask, command,
#                                         words}, the issue filed for the ask alone
ASKED_OPEN = "asked_open"               # a finding row's data: that issue, once its ask closed, until the board closes it
QUEUED = "queued"                       # a finding row's data: the command a `run` gave the stack, {command, at}, until
#                                         `settle` records its end
PLAIN = doctor.PLAIN                    # what `{subject}` leaves off a finding's subject: the issue, change or name
SORTED = f"{metrics.FINDINGS}sorted"            # a role it went to sorted it by hand (`sort`, STK-4543)
SORTS = ("wait", "upkeep", "person", "defect")
HAND = ("clear wait", "after own", "set date", "close ask", "look again", "rerun check", "drop above")   # `wake <role>`
HELD = ("paused", "on_hold")                    # a hold a person set (core.reactions HOLDS): never lifted by hand
ESCAPES = ("one-off", "repeated", "design")     # the escape triage's classes (a defect's `says` opens with one)
HAND_FIX = "hand"                               # a heal's data: what a role did by hand (`hand`), its act or its sort
CLASS = "class"                                 # a sort's data: the class it names, `<path>[: <key>]` (core.repeats)
REAL = "real"                                   # a fix by hand's data: what a `wait` waits on, when it is a real one
NOTHING = "nothing"                             # a heal's data: its act changed nothing (`Nothing`), so a clear after
#                                                 it is no heal's (core.repeats `Spell.out`)
UNSORTED = timedelta(minutes=60)                # a role woken on a finding that recorded no sort by then is woken once
#                                                 more, and the digest says its wakes went unsorted (`unsorted`)
BOT = Actor(MANDATELY, "Mandately", "bot")


class Failed(Exception):
    """A write the board refused: said in the pass's result and tried again on the next pass, with nothing recorded."""


class Nothing(str):
    """What an act says when it changed nothing: it had nothing to do, or this board cannot make its write. A heals.yml
    row's heal counts it as its heal (the module doc); the doctor's hand is refused it (`sort`, STK-5364)."""


def due(row: Row, now: datetime) -> bool:
    """Does a heal read the open finding row `row` now: `open`, or `verifying` from its `verify_at` on, unless its
    `run` has not acted yet (`waits`)?"""
    return row.state == "open" or (row.state == "verifying" and not waits(row)
                                   and str(row.data.get("verify_at") or "") <= now.isoformat())


def waits(row: Row) -> str:
    """Why finding row `row` is not verified yet though its `verify_at` came, or "": its `run` waits for the answer of
    its ask (ASKED) or for the stack to run it (QUEUED). Its heal acts once it ran, so `verify_at` counts from then
    (`settle`, `_answered`). Or a run goes on its work, which keeps its spell (core.health `_run_keeps`, STK-4887): it
    is read once the run ended and the pass finds it again."""
    if (row.data.get(ASKED) or {}).get("ask"):
        return "its ask is not answered yet"
    return "a run goes on its work" if row.data.get("run_on") else \
        "the stack has not run its command yet" if row.data.get(QUEUED) else ""     # RUN_ON: core.health


def work_of(subject: Row | None, ledger: Ledger) -> Row | None:
    """The issue a heal acts on for a finding about `subject`: an issue itself, a run's issue, an ask's own issue (else
    the issue it is about), a change's issue; None for a subject that is no issue and has none."""
    if subject is None:
        return None
    key = metrics.run_issue(subject) if subject.kind == "run" else \
        str(subject.data.get("child") or "") or (subject.refs[0].removeprefix("board:") if subject.refs else "") \
        if subject.kind == "ask" else str(subject.data.get("issue") or "") if subject.kind == "land" else None
    return (subject if subject.id.startswith("board:") else None) if key is None else \
        ledger.get(f"board:{key.upper()}") if key else None


def said(r: Reaction, f) -> str:
    """What a row's wake says on finding fact `f`: its `text` with the finding's names and its facts' (core.health
    TEXT_FACTS, such as `{holds}` of a `machine_held` finding), else the finding and its issue. A fact the text names
    that the row has not kept yet (a row kept before its kind gave it): the finding and its issue, and which fact is not
    kept yet (STK-5081)."""
    names = {**{str(k): str(v) for k, v in (f.data.get("facts") or {}).items()}, "issue": f.issue, "kind": f.data["finding"], "subject": f.data["subject"] or f.data["finding"],
             "since": f"{f.at:%H:%M} UTC on {f.at.day} {f.at:%B}", "attempt": int(f.row.data.get("attempts") or 0) + 1,
             "max": r.max}
    plain = f"The watch finds {f.data['finding']} on {names['subject'].removeprefix('board:')}: {r.rows[-1]['why']}."
    if not r.text:
        return plain
    lacks = list(dict.fromkeys(n for _, n, _, _ in string.Formatter().parse(r.text)
                               if n is not None and n not in names))
    return plain + f" The watch has not kept its {and_list(f'`{n}`' for n in lacks)} on this finding yet, so " \
        "this wake cannot name it; the watch keeps it while it finds this." if lacks else r.text.format_map(names)
    # `lacks`: a row kept before its kind gave the fact, which core.health `keep` keeps


def healed(r: Reaction, f, event: str, did: str, data: dict, now: datetime, ledger: Ledger) -> None:
    """Record the heal `r` made on finding fact `f` (`did`, what it did) and move the finding row: to `healing` as the
    act (its `event`, carrying `data`, and NOTHING when `did` is a `Nothing`), then to `verifying` until `verify_at`."""
    row, was = f.row, f.row.state
    row.state, row.updated = "healing", now
    ledger.record(Transition(row.id, now, "healing", BOT.id, BOT.type, from_state=was, event=event, verdict="record",
                             rule=HEALING, reason=str(did), data={**data, NOTHING: True} if isinstance(did, Nothing)
                             else data))
    at = now + timedelta(minutes=r.verify_min)
    row.state = "verifying"
    tries = {**(row.data.get("tries") or {}), r.name: int((row.data.get("tries") or {}).get(r.name) or 0) + 1}
    row.data.update(attempts=int(row.data.get("attempts") or 0) + 1, heal=r.name, verify_at=at.isoformat(),
                    escalate=list(r.escalate), tries=tries, healed_at=now.isoformat())
    ledger.put(row)
    ledger.record(Transition(row.id, now, "verifying", BOT.id, BOT.type, from_state="healing", event=f"{event}#verifying",
                             verdict="record", rule=VERIFYING, data=data,
                             reason="It clears on the first pass of the watch that finds it no more" +
                             (", as found no more, not healed: this heal changed nothing" if isinstance(did, Nothing)
                              else "") +
                             (f"; from {at:%H:%M} UTC a heal may come again." if r.verify_min else ".")))


# --- verify and escalate (the module doc) -----------------------------------------------------------------------------
def verify(policy: PolicySet, ledger: Ledger, register: list[Role] | None, now: datetime,
           board=None) -> tuple[int, int]:
    """After core.health `keep` in the watch's pass: each finding still there that was healed in an earlier pass, from
    its `verify_at` on, did not heal. It is `open` again while the row that healed it has heals left, else `escalated`
    (on `board`, to the roles an agent there acts as, `escalate`). Returns how many did not heal and how many of them
    were escalated."""
    unhealed = escalated = 0
    rows = {r.name: r for r in policy.heals}
    for row in ledger.rows(kind="finding", open_only=True):
        d = row.data
        healed_at = str(d.get("healed_at") or d.get("verify_at") or now.isoformat())     # a heal before STK-4542
        if row.closed is not None or row.state != "verifying" or str(d.get("verify_at") or "") > now.isoformat() \
                or healed_at >= now.isoformat() or waits(row):
            continue                    # healed in this pass, still verifying, or its run not done: a later pass reads it
        streak, since = int(d.get("streak") or 0) + 1, d.get("failing_since") or now.isoformat()
        d.update(streak=streak, failing_since=since)
        unhealed += 1
        r = rows.get(str(d.get("heal") or ""))
        tried = int((d.get("tries") or {}).get(str(d.get("heal") or "")) or 0)
        if r is not None and tried < r.max:
            row.state, row.updated = "open", now
            ledger.put(row)
            ledger.record(Transition(row.id, now, "open", BOT.id, BOT.type, from_state="verifying",
                                     event=f"{row.id}@{d.get('since')}#unhealed.{streak}", verdict="record",
                                     rule=UNHEALED, data={"streak": streak, "failing_since": since},
                                     reason=f"It is still there after heal {tried} of {r.max}"
                                            f" (`{r.name}`), so it is healed again."))
            continue
        escalate(row, r.escalate if r is not None else tuple(d.get("escalate") or ()),
                 r.verify_min if r is not None else 0, f"{_heals(streak)} did not hold since {_at(since)}",
                 policy, ledger, register, now, by=str(d.get("heal") or ""), board=board)
        escalated += 1
    return unhealed, escalated


def escalate(row: Row, to: Sequence[str], verify_min: float, why: str, policy: PolicySet, ledger: Ledger,
             register: list[Role] | None, now: datetime, by: str, event: str = "", data: dict | None = None,
             board=None) -> str:
    """Move finding row `row` to `escalated`, once a spell, to `to` (a heal row's `escalate`; `by` that row): its roles
    an agent acts as are woken, its rights read it in the digest from `people_at` (the module doc). On `board`, a role
    no agent there acts as is passed by too, as a role the register lacks is: the default pack's Doctor on a board with
    no such agent (STK-4543), whose wake would fail on every pass and keep its people from it. Returns the record's
    reason: `why`, and who it goes to."""
    named = [e for e in dict.fromkeys(to) if not policy.is_right(e) and any(
        g.name.lower() == e.lower() and g.agent for g in register or ())]
    roles = [e for e in named if _on_board(e, register, policy, board)]
    rights = [e for e in dict.fromkeys(to) if policy.is_right(e)]
    left = [e for e in dict.fromkeys(to) if e not in named and e not in rights]
    absent = [e for e in named if e not in roles]
    was = row.state
    row.state, row.updated = "escalated", now
    row.data["escalated"] = {"at": now.isoformat(), "by": by, "roles": roles, "rights": rights, "woke": [],
                             "verify_min": verify_min, "people_at": None if roles or not rights else now.isoformat()}
    ledger.put(row)
    goes = [*(f"the {g} role" for g in roles), *(f"the people who hold `{g}`" for g in rights)]
    said = (f"{why}. It goes to " + and_list(goes) + (", in that order" if roles and rights else "")
            if goes else f"{why}. Its row names nobody it goes to, so it stays on `mand health`")
    if left:
        said += f". Your register has no role {and_list(f'`{e}`' for e in left)} an agent acts as, so " + \
            ("it is" if len(left) == 1 else "they are") + " passed by"
    if absent:
        said += f". No agent on your board acts as {and_list(f'`{e}`' for e in absent)}, so " + \
            ("it is" if len(absent) == 1 else "they are") + " passed by"
    ledger.record(Transition(row.id, now, "escalated", BOT.id, BOT.type, from_state=was,
                             event=event or f"{row.id}@{row.data.get('since')}#escalated", verdict="record",
                             rule=ESCALATED, reason=said + ".", data=data or {}))
    return said + "."


def _on_board(name: str, register: list[Role] | None, policy: PolicySet, board) -> bool:
    """Does an agent on `board` act as the register's role `name`? True with no board, or one whose people are not read
    now: its wake then says why on its own pass."""
    role = next(g for g in register or () if g.name.lower() == name.lower() and g.agent)
    if board is None:
        return True
    try:
        return core_agents.named(role.agent, board.people(), policy.aliases) is not None
    except Exception:  # noqa: BLE001 - an unread board passes nobody by: the wake reads it again
        return True


def passed_on(r: Reaction, f, event: str, did: str, data: dict, now: datetime, ledger: Ledger) -> None:
    """Record the wake of role `r.wake` about escalated finding fact `f` (`did`, what it did); once every role it goes
    to was woken, its people read it from the row's `verify_min` on (`people_at`). A wake again because the first went
    unsorted (`unsorted`) is kept as such, and its people read it from now at the latest."""
    row = f.row
    e = dict(row.data.get("escalated") or {})
    e["woke"] = [*dict.fromkeys([*(e.get("woke") or ()), r.wake])]
    e["woke_at"] = {r.wake: now.isoformat(), **(e.get("woke_at") or {})}    # its first wake: `unsorted` counts from it
    if e.get("rights") and set(e.get("roles") or ()) <= set(e["woke"]) and not e.get("people_at"):
        e["people_at"] = (now + timedelta(minutes=float(e.get("verify_min") or 0))).isoformat()
    if f.data.get("unsorted"):                  # woken again with no sort: its people read it now, and that it went so
        e["unsorted"] = [*dict.fromkeys([*(e.get("unsorted") or ()), r.wake])]
        e["people_at"] = min(e.get("people_at") or now.isoformat(), now.isoformat()) if e.get("rights") else None
    row.data["escalated"], row.updated = e, now
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=event,
                             verdict="record", rule=PASSED_ON, reason=did, data={**data, WOKE: r.wake}))


def unsorted(row: Row, role: str) -> datetime | None:
    """When role `role`, woken on escalated finding row `row`, is woken once more because no sort was recorded on it
    since its first wake (UNSORTED, the module doc): its first wake and UNSORTED on; None once one was, or none woke
    it."""
    e = row.data.get("escalated") or {}
    woke = (e.get("woke_at") or {}).get(role)
    return None if not woke or any(str(s.get("at") or "") >= woke for s in e.get("sorted") or ()) else \
        datetime.fromisoformat(woke) + UNSORTED


def people_at(row: Row) -> datetime | None:
    """From when the people a finding row goes to read it in the digest (the module doc); None while they do not."""
    at = (row.data.get("escalated") or {}).get("people_at") if row.state == "escalated" else None
    return datetime.fromisoformat(at) if at else None


def passed(f, x) -> str:
    """`escalate`: the row's own `escalate`, with no heal of its own (the module doc): the finding goes on now. The row
    is the one the fact carries (core.reactions REACTION)."""
    r = next(h for h in x.policy.heals if h.name == f.carries.get("reaction"))
    why = f"Nothing fixes {f.data['finding']} by rule" + (f", and it has stood {_stood(f.row, x.ledger, x.now)}"
                                                         if r.normal else "")
    return escalate(f.row, r.escalate, r.verify_min, why,
                    x.policy, x.ledger, x.register, x.now, by=r.name, event=f.event, data=f.carries, board=x.board)


def _stood(row: Row, ledger: Ledger, now: datetime) -> str:
    """How long finding row `row`'s spell has stood against its kind's normal time (core.repeats `stood`)."""
    from mandately.core import repeats              # it reads this module
    return repeats.stood(str(row.data.get("kind") or ""), _cause(row, ledger),
                         datetime.fromisoformat(str(row.data["since"])), now, ledger)


def _cause(row: Row, ledger: Ledger) -> str:
    """The cause finding row `row`'s spell's `seen` transition kept (core.health CAUSE), or "" for none."""
    from mandately.core import health               # it reads this module
    return next((str(t.data.get(health.CAUSE) or "") for t in sorted(ledger.transitions(row.id), key=lambda t: t.at,
                                                                     reverse=True) if t.rule == health.SEEN), "")


def raised(row: Row, ledger: Ledger) -> str:
    """What raised finding row `row`'s spell, as the wake of a role it goes to says it (STK-5255): the words of the
    refusal whose rule is its cause (`refused`), else that cause (a late work's state and limit), and what holds its
    work's close (the facts' `holds`, of `machine_held` and `finished_open`) and what a check found (the facts' `found`:
    the zones and kinds of `isolation`, STK-5774); "" when none is kept. STK-4436's `refused` reached the doctor
    without the refusal's words, so it could not see Mandately had refused its own post; STK-5774's `hook` was sorted
    twice as a person's piece, as its wake named no zone or kind."""
    cause, subject = _cause(row, ledger), str(row.data.get("subject") or "")
    refusal = next((t.reason for t in sorted(ledger.transitions(subject), key=lambda t: t.at, reverse=True)
                    if t.verdict == "refuse" and t.rule.split("@", 1)[0] == cause and t.reason), "") \
        if cause and subject else ""
    facts = row.data.get("facts") or {}
    holds = str(facts.get("holds") or "").strip()
    found = f"{facts['found']}." if facts.get("found") else ""
    said = f"`{cause}` refused it: {refusal.strip().rstrip('.')}." if refusal else f"{cause}." if cause else ""
    return " ".join(w for w in (said, found, holds) if w)


def said_on(r: Reaction, f, x=None) -> str:
    """What the wake of a role a finding goes to says (`finding.escalated`): the finding, its heals and since when, how
    long it has stood against its normal time, what raised it (`raised`), what is asked of the role, the finding's id
    the `heal` tool takes in `finding` (`to_sort`), and what its row lets it do by hand that clears it (`by_hand`) and
    what clears it. `x`, the pass: without it, the first sentences alone."""
    d = f.row.data
    tried = int(d.get("attempts") or 0)
    heals_said = f"{_heals(tried)} did not hold, the last `{d.get('heal')}`" if tried else "no rule fixes it"
    said = (f"No sort was recorded on it since your wake at {_at(f.data['unsorted'])}, so you are woken once more. "
            if f.data.get("unsorted") else "")
    said += (f"The watch finds {f.data['finding']} on {(f.data['subject'] or 'the system').removeprefix('board:')} "
             f"since {_at(str(d.get('since') or ''))}, and {heals_said}.")
    if x is not None and d.get("since"):
        said += f" It has stood {_stood(f.row, x.ledger, x.now)}."
    if x is not None and (cause := raised(f.row, x.ledger)):
        said += f" What raised it: {cause}"
    said += " Sort it within your rights: record a real wait, do the upkeep, or say on it what needs a person."
    if x is not None:
        row = next((h for h in x.policy.heals if h.name == r.of_heal), None)
        acts = by_hand(row)
        said += f" Name it in the `heal` tool's `finding`: `{f.row.id}`."
        said += (f" By hand, its row lets you {and_list(f'`{a}`' for a in acts)}." if acts else
                 " Its row lets you do nothing by hand: sort it " +
                 ("`wait`, `person` or `defect`." if _takes("wait", row) else "`person` or `defect`."))
        if row is not None and row.clears_by:
            said += f" What clears it: {and_list(f'`{a}`' for a in row.clears_by)}; else `person` or `defect`."
    return said


def _heals(n: int) -> str:
    return "1 heal" if n == 1 else f"{n} heals"


def _at(iso: str) -> str:
    at = datetime.fromisoformat(iso)
    return f"{at:%H:%M} UTC on {at.day} {at:%B}"


# --- the actions: each (f, x) -> what it did, f a core.reactions Fact on a finding, x its _Pass ------------------------
def _issue(f) -> str:
    """The key of the issue the finding is about (`work_of`), "" for none."""
    row = f.data.get("issue")
    return row.id.removeprefix("board:") if row is not None else ""


def _md(f) -> dict:
    return (f.data["issue"].data.get("metadata") if f.data.get("issue") is not None else None) or {}


def _none(f) -> str:
    return Nothing(f"{(f.data['subject'] or f.data['finding']).removeprefix('board:')} is no issue, so nothing is "
                   "changed.")


def _write(x, key: str, what: str, write):
    """Make the board's write `write()` on issue `key`: what it returned, else why it could not, as this board cannot
    `what`. A write the board refused raises Failed."""
    if not offers(x.board, "issues"):
        return f"this board cannot {what}"
    try:
        return write()
    except NotImplementedError:
        return f"this board cannot {what}"
    except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
        raise Failed(f"{key}: {err}") from err


def _set(f, x, values: dict[str, str]) -> str | None:
    """Set board metadata on the finding's issue: None when it did, else why it could not."""
    return _write(x, _issue(f), "set an issue's metadata", lambda: x.board.set_metadata(_issue(f), values))


def _close(f, x, key: str, status: str | None = None) -> str | bool:
    """Close issue `key` on the board, at `status` or its first done status: True when it moved, False when it was
    done or cancelled already, else why it could not."""
    return _write(x, key, "close an issue", lambda: bool(x.board.close_issue(key, status)))


def clear_wait(f, x) -> str:
    issue = _issue(f)
    if not issue:
        return _none(f)
    name = str(f.data["facts"].get("mark") or "waits_on")
    key = core_waits._marks(x.policy).get(name, core_waits._marks(x.policy)["waits_on"])
    words = str(_md(f).get(key) or "").strip()
    if not words:
        return Nothing(f"{issue} has no `{key}` mark, so there is no wait to clear.")
    why = _set(f, x, {key: ""})
    return Nothing(f"{issue}'s `{key}` mark stays, as {why}.") if why else f"Took {issue}'s `{key}` mark off: {words}"


def after_with(row: Row | None, policy: PolicySet, keys: Sequence[str]) -> str:
    """The work's `after` (core.checks `after_of`) with `keys` added behind what it holds, each issue once: the one value
    every writer that puts the work's own items in its `after` sets: `after own`, a wait that names an open ask under
    the work (`_wait`, which core.tools `note` writes through), and the `ask` tool for the ask it files under the work
    (core.tools `_ask_posted`). What it held stays as written, a day included, which `set date` moves (STK-5801)."""
    have = checks.after_of(row, policy).strip().rstrip(",").strip() if row is not None else ""
    return ", ".join([*([have] if have else []), *(k for k in dict.fromkeys(k.upper() for k in keys)
                                                    if k not in checks.ISSUE.findall(have.upper()))])


def own_items(issue: str, words: str, ledger: Ledger) -> list[str]:
    """The issues `words` name that are under the work `issue`, each once: what `after own` moves into its `after`, and
    of them the open asks a wait written through core.tools puts there as it is written (`_wait`, STK-5801)."""
    return [k for k in dict.fromkeys(checks.ISSUE.findall(words)) if (r := ledger.get(f"board:{k}")) is not None
            and f"board:{issue}" in engine.lineage(r.id, r.data.get("parent"), ledger)[1:]]


def after_own(f, x) -> str:
    issue = _issue(f)
    if not issue:
        return _none(f)
    marks = core_waits._marks(x.policy)
    key, after_key = marks["waits_on"], marks["after"]
    words = str(_md(f).get(key) or "")
    own = own_items(issue, words, x.ledger)
    if not own:
        return Nothing(f"{issue}'s `{key}` mark names none of its own items, so nothing is moved.")
    rest = words
    for k in own:
        rest = rest.replace(k, "")
    other = checks.ISSUE.findall(rest) or checks._people(rest, x.policy) or checks._agents(rest, x.policy, x.register)
    values = {after_key: after_with(f.data["issue"], x.policy, own)}
    if not other:
        values[key] = ""
    why = _set(f, x, values)
    return Nothing(f"{issue}'s marks stay, as {why}.") if why else \
        f"Made {', '.join(own)}, named in {issue}'s `{key}` mark, its `{after_key}`" + \
        (", and took the mark off." if not other else "; the mark names more, so it stays.")


def set_date(f, x) -> str:
    issue = _issue(f)
    if not issue:
        return _none(f)
    marks, row, today = core_waits._marks(x.policy), f.data["issue"], checks.instant(x.now)    # as dispatch (STK-5555)
    after_key, until_key, on_key = marks["after"], marks["until"], marks["waits_on"]
    dates, values, said = checks.dates_of(row, x.policy), {}, []
    days, words = core_waits.dated(row, x.policy, x.ledger, today), core_waits.person_words(row, x.policy)
    if not dates and not days:
        return Nothing(f"{issue}'s `{after_key}` names no date, so nothing is moved.")
    if dates:
        day = max(dates)
        now = checks.DAY.findall(str(_md(f).get(until_key) or row.data.get("start_date") or ""))[:1]
        values[after_key] = ", ".join(dict.fromkeys(checks.ISSUE.findall(checks.after_of(row, x.policy))))
        if not now or now[0] < day:
            values[until_key] = day
        said.append(f"Moved {', '.join(dates)} from {issue}'s `{after_key}` to its `{until_key}`, " + (
            f"{day}: it waits for that day." if until_key in values else f"which holds a later day, {now[0]}, already."))
    who = checks._people(words, x.policy) if days else []
    if len(days) == 1 and not who:
        values[on_key] = f"{days[0]}: {words}"
        said.append(f"Opened {issue}'s `{on_key}` mark with the day it names, {days[0]}: it waits for that day.")
    elif days:
        said.append(f"{issue}'s `{on_key}` mark names " + (
            f"{and_list(who)} beside {days[0]}. It stays as it is, as it may wait on them." if len(days) == 1 else
            f"{len(days)} days still to come, {and_list(days)}. It stays as it is, as Mandately picks no day."))
    why = _set(f, x, values) if values else None
    return Nothing(f"{issue}'s marks stay, as {why}.") if why else " ".join(said) if values else Nothing(" ".join(said))


def close_ask(f, x) -> str:
    a = f.data.get("row")
    if (a is None or a.kind != "ask") and f.data["facts"].get("ask_row"):   # an ask's own issue (`ask_issues`)
        a = x.ledger.get(str(f.data["facts"]["ask_row"]))
    if a is None or a.kind != "ask":
        return Nothing(f"{(f.data['subject'] or f.data['finding']).removeprefix('board:')} is no ask, so no issue is "
                       "closed.")
    child = str(a.data.get("child") or "").upper()
    if a.closed is None and f.data["finding"] == "stale_asks" and f.data["facts"].get("why"):    # its reason ended
        return _ended(a, str(f.data["facts"]["why"]), f, x)
    if a.closed is None:
        return Nothing(f"The ask is still open, so {child or 'its issue'} stays open.")
    if not child:
        return Nothing("The ask has no issue of its own, so none is closed.")
    moved = _close(f, x, child)
    return Nothing(f"{child} stays open, as {moved}.") if isinstance(moved, str) else \
        f"Closed {child}, the issue of an ask that is `{a.state}`." if moved else \
        Nothing(f"{child} was done or cancelled on the board already.")


def _ended(a: Row, why: str, f, x) -> str:
    """End the open ask `a` whose reason ended (`why`, core.health `stale_asks`) by rule, never with a person's word:
    one note saying why on its own issue, else the issue it is about, then the ask closed as `moved` (core.asks
    `moot`), whose issue core.inboxes closes in the same pass. A departure's `ship` ask ends as the departure ends one
    with nothing left to ship (core.shipper `depart`): its train issues get their line (`_end_tickets`) in place of the
    note, and an ask of the same trains that waits for its release candidates' pass ends with it (`_end_ask`), so
    their records end too. A note the board refused is tried again on the next pass, with nothing closed."""
    from mandately.core import shipper          # it reads core.reactions, which runs this module's rows
    said = f"This ask needs no answer now: {why}. Mandately closed it by rule."
    issues = dict(a.data.get("issues") or {}) if a.data.get("departure") else {}
    if not issues:
        on = str(a.data.get("child") or a.refs[0].removeprefix("board:")).upper()
        _write(x, on, "comment", lambda: x.board.comment(on, said))     # a board that cannot comment closes it unsaid
    asks.moot(a, f"{why}.", x.now, f"{a.id}#stale", x.ledger)
    if issues:
        line = f"{why[:1].upper()}{why[1:]}."
        shipper._end_tickets({"issues": issues, "event": asks.raised_by(a), "kind": "departure"}, line, x.ledger)
        for name, rec in shipper._pending_marks(x.ledger):
            if rec.get("issues") and set(rec["issues"].values()) <= set(issues.values()):
                shipper._end_ask(name, rec, line, x.now, x.ledger)
    return f"Closed the ask on {a.refs[0].removeprefix('board:')} as moved: {why}."


def cancel_step(f, x) -> str:
    s = f.data.get("row")
    if s is None or s.kind != "step":
        return f"{(f.data['subject'] or f.data['finding']).removeprefix('board:')} is no step, so nothing is cancelled."
    key = s.id.removeprefix("board:")
    try:
        status = next((st["key"] for st in x.board.statuses() if st.get("category") == "cancelled"), None)
    except NotImplementedError:
        status = None
    except Exception as err:  # noqa: BLE001 - an unread board is read again on the next pass
        raise Failed(f"{key}: {err}") from err
    if status is None:
        return f"Your board has no cancelled status, so {key} stays open."
    moved = _close(f, x, key, status)
    why = str(f.data["facts"].get("why") or "what it was for ended")
    return f"{key} stays open, as {moved}." if isinstance(moved, str) else f"Cancelled the step {key}: {why}." \
        if moved else f"{key} was done or cancelled on the board already."


def look_again(f, x) -> str:
    from mandately.core import watch            # its board reads: core.watch reads this module through the executor
    marks = [str(m) for m in f.data["facts"].get("marks") or ()] or ([f"{watch.READ}{_issue(f)}"] if _issue(f) else [])
    dropped = [m for m in marks if m in x.ledger.marks(m)]
    for m in dropped:
        x.ledger.set_mark(m, None)
    return f"Dropped what Mandately kept of {', '.join(f'`{m}`' for m in dropped)}, so the next pass reads it again." \
        if dropped else Nothing("Mandately keeps no read of it, so there is nothing to look up again.")


def put_back(f, x) -> str:
    from mandately.core import needs_you        # it reaches core.dispatch, which reaches core.reactions
    row = f.data.get("issue")
    if row is None:
        return _none(f)
    issue = _issue(f)
    if (row.data.get("route") or {}).get("kind") != "host":
        return Nothing(f"{issue} is no host-session work, so there is no take to put back.")
    if not needs_you.taken(row.id, x.policy, x.ledger):
        return Nothing(f"Nobody took {issue}, so it is on the owner's Inbox already.")
    x.ledger.record(Transition(row.id, x.now, row.state, BOT.id, BOT.type, from_state=row.state,
                               event=f"{row.id}@{needs_you.PUT_BACK}:{x.now.isoformat()}", verdict="record",
                               rule=needs_you.PUT_BACK, reason="The session that took it left it: it is host work "
                               "nobody took again, on the owner's Inbox until a session takes it."))
    return f"Put {issue} back on the owner's Inbox as host work to take again: the session that took it left it."


def drop_above(f, x) -> str:
    issue = _issue(f)
    if not issue:
        return _none(f)
    row, key = f.data["issue"], core_waits._marks(x.policy)["after"]
    named, up = checks.ISSUE.findall(checks.after_of(row, x.policy).upper()), core_waits.lineage(row, x.ledger)
    above = [k for k in dict.fromkeys(named) if k in up]
    why = _set(f, x, {key: ", ".join([*dict.fromkeys(k for k in named if k not in above),
                                      *checks.dates_of(row, x.policy)])}) if above else None
    return Nothing(f"{issue}'s `{key}` names no work above it, so nothing is moved.") if not above else \
        Nothing(f"{issue}'s `{key}` stays, as {why}.") if why else \
        f"Took {and_list(above)} out of {issue}'s `{key}`: work above it stays open while it is, so it held nothing."


def rerun_check(f, x) -> str:
    c = f.data.get("row")
    if c is None or c.kind != "land":
        return Nothing(f"{(f.data['subject'] or f.data['finding']).removeprefix('board:')} is no change, so no check "
                       "runs again.")
    ref, sha = c.id.removeprefix("git:"), str(c.data.get("head_sha") or "")
    if not sha:
        return Nothing(f"Mandately holds no head of {ref}, so no check runs again.")
    if json.loads(x.ledger.marks(minter.AGAIN).get(minter.AGAIN + ref) or "{}").get("sha") == sha:
        return Nothing(f"The box check of {ref} runs again at {sha[:7]} already, so it is not asked again.")
    x.ledger.set_mark(minter.AGAIN + ref, json.dumps({"sha": sha, "fix": f"heal.{f.data['finding']}",
                                                      "at": x.now.isoformat()}))
    return f"Asked the box check of {ref} to run again at {sha[:7]}: the Minter's next pass runs it."


def give_work(f, x) -> str:
    from mandately.core import dispatch, selection     # dispatch reaches core.notify, which reads core.health
    freed, words = [], []
    for key in f.data["facts"].get("slots") or ():
        req = x.ledger.get(f"board:{str(key).upper()}")
        wait = selection.lineage_wait(str(key), x.now, x.policy, x.ledger) if req is not None else None
        if wait and dispatch.holds_slot(req, x.ledger):
            dispatch._free(req, wait, f"heal.{f.data['finding']}: its work waits on no agent", x.now, x.ledger)
            freed.append(str(key))
    if freed:
        words.append(f"Freed the place in progress of {and_list(freed)}, whose work waits on no agent")
    if x.policy.selection:
        before = {r.id for r in x.ledger.rows(kind="request") if dispatch.holds_slot(r, x.ledger)}
        dispatch.admit(x.policy, x.ledger, x.now, x.levers)
        took = sorted(r.id.removeprefix("board:") for r in x.ledger.rows(kind="request")
                      if r.id not in before and dispatch.holds_slot(r, x.ledger))
        if took:
            words.append(f"admitted {and_list(took)}")
    said = "; ".join(words) or "No place in progress was held by work that waits on no agent, and no request was " \
        "admitted"
    said = said[:1].upper() + said[1:] + ". This pass's dispatch gives out the items it can."
    return said if words else Nothing(said)


def guard(c: HealCommand, kind: str, policy: PolicySet) -> str | None:
    """Why command `c` asks before the stack runs it as itself on a finding of `kind`, or None when it runs unasked
    (module docstring). Only a doctor's grant, within its cap, runs a paid one unasked (`run`)."""
    if c.prod:
        return "it acts in production, which always asks"
    if c.cost:
        return f"it costs {c.cost} a run, and no cap a person set covers it"
    return None if c.undo or (c.name, kind) in policy.heal_consents else \
        f"it cannot be undone, and no standing consent in heals.yml or people.yml names it on {kind}"


def words_of(c: HealCommand, f) -> tuple[list[str], str]:
    """Command `c`'s words for finding fact `f`, each name filled in alone, and "" ; or [] and the name it lacks."""
    subject = str(f.data["subject"] or "")
    names = {**{str(k): str(v) for k, v in (f.data.get("facts") or {}).items()}, "kind": f.data["finding"],
             "issue": _issue(f), "subject": next((subject.removeprefix(p) for p in PLAIN if subject.startswith(p)),
                                                 subject)}
    out = []
    for w in c.words:
        for _, name, _, _ in string.Formatter().parse(w):
            if name is not None and (not names.get(name) or names[name].startswith("-")):
                return [], name
        out.append(w.format_map(names))
    return out, ""


def _queued(c: HealCommand, words: list[str], f, x, by: str) -> str:
    """Ask the stack to run `words` for the finding (core.queue `heal`), once, and keep that it waits (QUEUED): what it
    did, in a sentence."""
    ran = queue.heal(x.ledger, f.row.id, c.name, words, f.data["finding"], by, x.now)
    f.row.data[QUEUED] = {"command": c.name, "at": x.now.isoformat()}
    x.ledger.put(f.row)
    return f"Asked Mandately's stack to run `{' '.join(words)}`: its scheduler runs it within a minute." if ran else \
        f"`{' '.join(words)}` waits for the stack to run it already."


def run(f, x) -> str:
    r = next(h for h in x.policy.heals if h.name == f.carries.get("reaction"))
    c, kind = x.policy.heal_commands[r.command], f.data["finding"]
    words, lacks = words_of(c, f)
    if lacks:
        return f"The finding gives no {{{lacks}}} that can be a word of {c.name}, so it does not run."
    why, barred = guard(c, kind, x.policy), None
    if why is None and not c.grant_only:
        return _queued(c, words, f, x, MANDATELY) + (" It can be undone." if c.undo else
                                                     f" A standing consent names it on {kind}.")
    if not c.prod and any(doctor.grant(c.name, kind, x.policy, w, c.reads) for w in x.policy.standing_consent):
        try:
            people = x.board.people() if x.board is not None else ()
        except Exception as err:  # noqa: BLE001 - an unread board runs nothing now and asks no one: the next pass reads it
            raise Failed(f"{c.name}: {err}") from err
        doc = doctor.grantee(c.name, kind, x.policy, x.register, people, c.reads)
        if doc is not None:
            who, role = doc
            barred = doctor.bar(c, words, kind, x.policy, who, x.ledger, x.now, whose=f"{role}'s")
            if barred is None:
                return _doctors_run(c, words, f, x, who, role, r.rows[0]["why"], r.name) \
                    or f"`{' '.join(words)}` waits for the stack to run it already."
            why = barred[0]
    # a grant_only command is never the stack's, never an ask: the team's own rules ask the person
    return f"{c.name} runs only as the doctor under its grant, and " + (
        f"{barred[0]}, so nothing runs." if barred else f"no grant names it on {kind}, so nothing runs.") \
        if c.grant_only else _ask(c, words, why, f, x)


def _ask(c: HealCommand, words: list[str], why: str, f, x) -> str:
    """Ask the holders of `c.by` once in the finding's spell whether `words` run, on an issue filed for the ask alone (as
    core.spend's): a `hold` there holds that issue, never the control issue's whole team. What it did."""
    subject = str(f.data["subject"] or f.data["finding"]).removeprefix("found:")
    kept = f.row.data.get(ASKED) or {}
    if kept.get("ask") and kept.get("command") == c.name:
        return f"{c.name} was asked about on {kept.get('issue')} already, so it waits for the answer."
    if x.post is None or not offers(x.board, "issues"):
        return f"{c.name} asks before it runs, as {why}, and this board files no issue to ask on, so it does not run."
    key = kept.get("issue")
    if not key:
        try:
            key = x.board.file_issue(f"Run {c.name} on {subject}?",
                                     f"The watch finds {f.data['finding']} on {subject}. heals.yml's {c.name} would run "
                                     f"`{' '.join(words)}`, and asks first.\n\nFiled by Mandately for the ask below.")
        except PartlyFiled as err:              # the issue exists: keep its key, never file it again
            key = err.key
        except NotImplementedError:
            return f"{c.name} asks before it runs, as {why}, and this board files no issue to ask on, so it does not run."
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
            raise Failed(f"{c.name}: {err}") from err
        f.row.data[ASKED] = {"issue": key}
        x.ledger.put(f.row)
    event = Event("board", "finding.open", x.now, key, asks.ASKER, id=f"{f.row.id}@{f.row.data.get('since')}#run.{c.name}")
    ask = asks.Ask(ref=key, needs=c.by, word="go", who=asks.holders(x.policy, c.by), on_issue=True,
                   what=f"Run `{' '.join(words)}` on {subject}, found as {f.data['finding']}?",
                   why=f"heals.yml's {c.name} asks before it runs, as {why}." + (f" It is for {c.why}." if c.why else ""),
                   options=[("go", f"Mandately's stack runs `{' '.join(words)}` once"),
                            ("hold", "nothing runs, and the finding waits for a person")],
                   recommended="go", if_no_answer="Nothing runs. The finding stays open on Overview.")
    made, unposted = asks.post(ask, event, RUN, x.now, x.post, x.ledger)
    if made is None:
        raise Failed(f"{key}: this board does not post the ask of {c.name}")
    f.row.data[ASKED] = {"issue": key, "ask": made.id, "command": c.name, "words": words}
    x.ledger.put(f.row)
    return f"Asked {', '.join(ask.who)} on {key} whether `{' '.join(words)}` runs, as {why}." + \
        (f" The board did not take it yet ({unposted}): each pass posts it again." if unposted else "")


def settle(policy: PolicySet, ledger: Ledger, now: datetime, board=None) -> int:
    """Each pass with dispatch on: the asks of a `run` that were answered or became moot, and the runs the stack ended
    (core.queue `heals_ran`), each recorded on its finding's row. A holder's `go` asks the stack to run it once; `hold`
    or another close runs nothing; a finding that cleared first closes its ask as moved. The issue filed for the ask
    is closed on `board` once its ask closed, tried again each pass until the board takes it (`ASKED_OPEN`). Once the
    command ran, or the answer runs nothing, the heal has acted: `verify_at` is the row's `verify_min` on from now
    (`_rearm`). How many it recorded."""
    n = 0
    for row in ledger.rows(kind="finding"):
        n += _answered(policy, row, ledger, now)
        if row.data.get(ASKED_OPEN) and board is not None and offers(board, "issues"):
            try:
                board.close_issue(row.data[ASKED_OPEN])
                row.data.pop(ASKED_OPEN)
                ledger.put(row)
            except Exception:  # noqa: BLE001 - a close the board refused is tried again on the next pass
                pass
    for rid, done in queue.heals_ran(ledger).items():
        row = ledger.get(rid)
        if done.get("as") == doctor.KIND:
            doctor.ran(rid, done, ledger, now)
        if row is not None:
            out = f": {done['said']}" if done.get("said") else "."
            row.data.pop(QUEUED, None)
            again = _rearm(policy, row, now)
            out += ("" if not again or out.endswith((".", "!", "?")) else ".") + again
            ledger.put(row)
            ledger.record(Transition(rid, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                     event=f"{rid}#{RAN}@{done['started']}", verdict="record", rule=RAN,
                                     reason=f"Mandately's stack ran `{' '.join(done['words'])}`, exit {done['exit']}"
                                     + out, data={"command": done["command"], "exit": done["exit"]}))
            n += 1
        queue.heal_kept(ledger, rid)
    from mandately.core import notify           # notify reads this module
    doctor.close(ledger, notify.digest_time(policy, now) - timedelta(days=1), now)   # in the last digest
    return n


def _rearm(policy: PolicySet, row: Row, now: datetime) -> str:
    """Finding row `row`'s heal acted now: while it is `verifying`, `verify_at` is its heal row's `verify_min` on, read
    from the next pass (`healed_at`). What it says on the record: from when, or ""."""
    if row.closed is not None or row.state != "verifying":
        return ""
    r = next((h for h in policy.heals if h.name == row.data.get("heal")), None)
    at = now + timedelta(minutes=r.verify_min if r is not None else 0)
    row.data.update(verify_at=at.isoformat(), healed_at=now.isoformat())
    return f" From {at:%H:%M} UTC a heal may come again." if r is not None and r.verify_min else ""


def _answered(policy: PolicySet, row: Row, ledger: Ledger, now: datetime) -> int:
    """The ask of a `run` on finding row `row`, once it closed: a holder's `go` asks the stack to run the command
    (QUEUED), any other close runs nothing and the heal has acted (`_rearm`), and a finding that cleared first closes
    it as moved. 1 when it recorded that, else 0."""
    asked = row.data.get(ASKED)
    a = ledger.get(asked["ask"]) if asked and asked.get("ask") else None
    if a is None:
        return 0
    if a.closed is None and row.closed is not None:
        asks.moot(a, "The finding cleared, so nothing needs to run.", now, f"{a.id}#cleared", ledger)
    if a.closed is None:
        return 0
    said = a.data.get("word")
    if a.state == "answered" and said == "go":
        ran = queue.heal(ledger, row.id, asked["command"], asked["words"], str(row.data.get("kind")),
                         str(a.data.get("by")), now)
        row.data[QUEUED] = {"command": asked["command"], "at": now.isoformat()}
        why = f"{a.data.get('by')} said `go`: asked Mandately's stack to run `{' '.join(asked['words'])}`." if ran \
            else f"`{' '.join(asked['words'])}` waits for the stack to run it already."
    else:
        why = f"Nothing runs: the ask closed as {a.state}" + (f", {a.data.get('by')} said `{said}`." if said else ".")
        why += _rearm(policy, row, now)
    row.data[ASKED_OPEN] = row.data.pop(ASKED)["issue"]
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{a.id}#{RUN}", verdict="record", rule=RUN, reason=why,
                             data={"command": asked["command"]}))
    return 1


ACTIONS = {"clear wait": clear_wait, "after own": after_own, "set date": set_date, "close ask": close_ask,
           "cancel step": cancel_step, "look again": look_again, "rerun check": rerun_check, "give work": give_work,
           "put back": put_back, "drop above": drop_above, "escalate": passed, "run": run}


# --- the doctor's hand (the module doc, STK-4543) ---------------------------------------------------------------------
class Refusal(Exception):
    """What a role may not do by hand on a finding: the message says why and what to do instead; nothing changed."""


def by_hand(r: Reaction | None) -> tuple[str, ...]:
    """What a role a finding of heals.yml row `r` went to may do on it by hand: the row's `by_hand`, else its own
    `then` when a role may do that by hand (never `cancel step` or `escalate`), each only when it clears the kind
    (`_takes`). So the wake offers only an act the `heal` tool takes (STK-5340): a team's `ci_kick` row kept `by_hand:
    [rerun check]` beside `clears_by: [run pr_reopen]`, and its wake offered `rerun check`, which the tool refused."""
    if r is None:
        return ()
    then = str(r.rows[0]["then"]) if r.rows else ""
    return tuple(a for a in r.by_hand or ((then,) if then in HAND or then.startswith("wake ") else ()) if _takes(a, r))


def about(issue: str, ledger: Ledger, control: str | None = None) -> list[Row]:
    """The findings about issue `issue` (`work_of` their subject), those that cleared too; on the control issue
    `control`, also those about no issue, whose roles are woken there."""
    out = []
    for row in ledger.rows(kind="finding"):
        subject = str(row.data.get("subject") or "")
        work = work_of(ledger.get(subject) if subject else None, ledger)
        if (work.id.removeprefix("board:") if work else control or "").upper() == issue.upper():
            out.append(row)
    return out


def _up(row: Row) -> bool:
    return row.closed is None and row.state == "escalated"


def to_sort(issue: str, ledger: Ledger, named: str | None, role: str, control: str | None = None) -> Row:
    """The finding a `heal` call of role `role` on issue `issue` sorts (STK-5340): the one `named` names, by its id or
    its kind, as the wake names it (`said_on`); with none named, the one the role's last wake on the issue was about
    (`_last_woken`), else the one that went on. Refusal when that one cleared or is not `escalated` now, saying so,
    never another left on the issue in its place: on 2026-12-08 the doctor's `clear wait` for STK-5255's `stale_waits`,
    which had cleared, was taken for its `refused` finding of 15:31, the one left, and refused as no act of that row.
    Refusal too when none, or more than one, went on and none is named."""
    named = " ".join(str(named or "").split())
    rows = about(issue, ledger, control)
    up = [r for r in rows if _up(r)]
    if named:
        mine = [r for r in rows if named in (r.id, r.data.get("kind"))]
    elif len(up) > 1:
        mine = up
    else:
        last = _last_woken(rows, ledger, role)
        mine = [last] if last is not None else up
    live = [r for r in mine if _up(r)]
    if len(live) == 1:
        return live[0]
    ids = lambda rs: and_list(f"`{r.id}`" for r in rs)    # noqa: E731
    if live:
        raise Refusal(f"{issue} has {len(live)} findings that went on to a role" +
                      (f" of kind `{named}`" if named else "") + f". Name one in `finding`: {ids(live)}.")
    if not mine:
        raise Refusal(f"{issue} has no finding that went on to a role" + (f" of kind `{named}`" if named else "") +
                      (f". Name one in `finding`: {ids(up)}." if up else ". Nothing waits for you on it."))
    gone = max(mine, key=lambda r: r.updated)
    what = f"the `{gone.data.get('kind')}` finding on " \
        f"{str(gone.data.get('subject') or 'the system').removeprefix('board:')}"
    said = (f"{what} cleared at {_at(gone.closed.isoformat())}: the watch finds it no more, so nothing is left to sort "
            "on it" if gone.closed is not None else
            f"{what} is `{gone.state}` now, not escalated: a heal of its row acts on it first, and you are woken on it "
            "again if that does not hold")
    others = [r for r in up if r not in mine]
    raise Refusal(said + (f". No other finding is sorted in its place: name one in `finding` to sort it, {ids(others)}."
                          if others else ". End your run: nothing else on it waits for you."))


def _last_woken(rows: list[Row], ledger: Ledger, role: str) -> Row | None:
    """Of finding rows `rows`, the one whose wake of role `role` came last (PASSED_ON, its WOKE; a wake recorded before
    STK-5340 named no role, and counts for any), or None when none was woken."""
    wakes = [(t.at, n, r) for r in rows for n, t in enumerate(ledger.transitions(r.id))
             if t.rule == PASSED_ON and str(t.data.get(WOKE) or role).lower() == role.lower()]
    return max(wakes, key=lambda w: (w[0], w[1]))[2] if wakes else None


def sort(row: Row, how: str, act: str, says: str, by: Actor, role: Role, policy: PolicySet, ledger: Ledger,
         register: list[Role], board, now: datetime, control: str | None = None) -> str:
    """The agent `by`, acting as `role`, sorts the finding row `row` that went on, by hand (`how`, one of SORTS; `act`
    for `upkeep`; `says`, its words). Records it, a `wait` or an `upkeep` also as a heal on the spell (`hand`), and
    returns what it did. Raises Refusal for what it may not do, and Failed for a write the board refused, with nothing
    recorded. `control` is the control issue, where a wake about a finding with no issue goes."""
    e = dict(row.data.get("escalated") or {})
    r = next((h for h in policy.heals if h.name == e.get("by")), None)
    subject = str(row.data.get("subject") or "")
    found = ledger.get(subject) if subject else None
    f = SimpleNamespace(row=row, data={"finding": str(row.data.get("kind") or ""), "subject": subject, "row": found,
                                       "issue": work_of(found, ledger), "facts": row.data.get("facts") or {}})
    x = SimpleNamespace(board=board, policy=policy, ledger=ledger, register=register, now=now, control=control)
    kind = f.data["finding"]
    if how == "upkeep":
        ran = " ".join(str(act or "").split()).lower().startswith("run ")
        act = " ".join(str(act).split()) if ran else _act(act, r, kind)
        if ran and not getattr(policy.heal_commands.get(act[4:].split(" ", 1)[0]), "reads", False):
            _clears(act, r, kind)               # a command that only reads changes nothing, so it claims no clear
        held = _held(f, x)
        if held:
            raise Refusal(f"a hold a person set stands on it: {held}. A role never lifts one by hand. Sort it "
                          "`person`, naming the hold, so the people it goes to decide.")
        did = _granted_run(act[4:].strip(), f, x, by, role, says) if ran else \
            _wake(act, f, x, says) if act.startswith("wake ") else ACTIONS[act](f, x)
        if isinstance(did, Nothing):
            raise Refusal(f"`{act}` changes nothing on `{kind}`: {did} {_instead(act, r, 'Its')}")
    elif how == "wait":
        _clears("wait", r, kind)
        act, did = "", _wait(f, x, says)
    elif how in ("person", "defect"):
        act, did = "", _person(how, e, says, role, kind, policy.repeats)
        if e.get("rights"):
            e["people_at"] = now.isoformat()
    else:
        raise Refusal(f"`{how}` is no way to sort a finding: {and_list(f'`{s}`' for s in SORTS)}.")
    from mandately.core import repeats          # it reads this module's records: imported here
    part = repeats.escape_class(says)
    named = {CLASS: part} if part and not repeats.keyless(part, policy.repeats) else {}     # a whole file: no class
    e["sorted"] = [*(e.get("sorted") or ()), {"at": now.isoformat(), "by": by.id, "role": role.name, "sort": how,
                                              "act": act, "says": says, "did": did}]
    row.data["escalated"], row.updated = e, now
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, by.id, by.type, from_state=row.state,
                             event=f"{row.id}@{row.data.get('since')}#sorted.{len(e['sorted'])}", verdict="record",
                             rule=SORTED, reason=did, data={"sort": how, "act": act, "says": says, "role": role.name,
                                                            **named}))
    if how in ("wait", "upkeep"):
        real = real_wait(says, f, x) if how == "wait" else ""
        hand(row, how, act, did, by, role, ledger, now, {**named, **({REAL: real} if real else {})})
    return did


def hand(row: Row, how: str, act: str, did: str, by: Actor, role: Role, ledger: Ledger, now: datetime,
         more: dict | None = None) -> None:
    """Record a fix by hand (`wait`, or `upkeep` with `act`) as a heal on finding row `row`'s spell, as `healed`
    records a rule's: HEALING. Its `attempts` stay the rules' heals, which the digest and a wake count. The row stays
    where it is (`escalated`): a pass that finds it no more resolves it. `hand` in its data names what was done, which
    core.repeats counts as a time its class came back (HAND_FIX); `more` the class the sort named (CLASS) and what a
    real wait waits on (REAL), which core.repeats leaves out."""
    ledger.record(Transition(row.id, now, row.state, by.id, by.type, from_state=row.state,
                             event=f"{row.id}@{row.data.get('since')}#hand@{now.isoformat()}", verdict="record",
                             rule=HEALING, reason=did, data={HAND_FIX: act or how, "sort": how, "role": role.name,
                                                             **(more or {})}))


def triage(says: str) -> str:
    """The word an escape line or a `defect` opens with, lower case: one of ESCAPES where the triage gave one
    (`repeated (WX-3, WX-9) -> ...` gives `repeated`). core.metrics `upkeep` counts escape lines by it."""
    return says.removeprefix("Escape class:").strip().split(" ", 1)[0].strip(".,:").lower()


def real_wait(says: str, f, x) -> str:
    """What a `wait` sorted by hand waits on, when it is a real wait: "a day" (one still to come it names, as `_dated`
    reads it), "a person" (of people.yml) or "open work" (an issue it names, other than the finding's own, that is
    not closed: a party outside the work); "" for none, a wait nothing outside the rules holds, which core.repeats
    counts as a fix by hand (STK-5238)."""
    own = _issue(f).upper()
    if checks.DAY.match(words := _dated(says, x.policy, x.ledger, checks.instant(x.now))) or checks.opens_at(words):
        return "a day"
    return "a person" if checks._people(says, x.policy) else "open work" if any(
        (r := x.ledger.get(f"board:{k}")) is None or r.closed is None for k in checks.ISSUE.findall(says.upper())
        if k != own) else ""


def _act(act: str, r: Reaction | None, kind: str) -> str:
    """The act as its row names it, when the row lets a role do it by hand; else Refusal."""
    said = " ".join(str(act or "").split())
    if said.lower() == "cancel step":
        raise Refusal("a person's step is theirs: a role never cancels one by hand. Sort it `person`, saying why its "
                      "reason ended, so the person closes it.")
    _clears(said, r, kind)                      # its row's `clears_by` lies within what it lets a role do (core.policy)
    allowed = by_hand(r)
    got = next((a for a in allowed if a.lower() == said.lower()), None)
    if got is None:
        lets = and_list(f"`{a}`" for a in allowed) if allowed else "nothing by hand"
        raise Refusal(f"`{said or 'nothing'}` is not yours to do on `{kind}`: its row " +
                      (f"`{r.name}` lets a role do {lets}" if r is not None else "is gone from your rules") +
                      ". Sort it `wait`, `person` or `defect` instead.")
    return got


def _clears(act: str, r: Reaction | None, kind: str) -> None:
    """Refusal for a wait or an act that does not clear a finding of `kind`: one its row's `clears_by` does not name
    (STK-5255), saying which do. A row with no `clears_by` refuses none; an empty one takes none. STK-5216's
    `after_ancestor` (now `stuck`) was sorted a `wait` on 2026-12-08, which cannot clear it, and the wait held the work
    and its parent for 5 hours."""
    if not _takes(act, r):
        raise Refusal(f"`{act}` does not clear `{kind}`: {_instead(act, r)}")


def _instead(act: str, r: Reaction | None, its: str = "its") -> str:
    """The sorts that clear a finding of row `r` but `act`, as a refusal of `act` names them (`_clears`, `sort`), its
    first word `its`."""
    others = [a for a in (r.clears_by or () if r is not None else ()) if a.lower() != act.lower()]
    return "Sort it `wait`, naming what ends it, or `person` or `defect`." if r is None or r.clears_by is None else \
        f"{its} row `{r.name}` clears it by {and_list(f'`{a}`' for a in others)}. Sort it so, or `person` or " \
        "`defect` when none of them fits." if others else f"{its} row `{r.name}` names nothing " + \
        ("else " if r.clears_by else "") + "done by hand that clears it. Sort it `person` or `defect`."


def _takes(act: str, r: Reaction | None) -> bool:
    """Does a wait or an act clear the kind of row `r`, by its `clears_by` (`_clears`): any, for a row without one."""
    said = " ".join(act.split()[:2]).lower()
    return r is None or r.clears_by is None or any(a.lower() == said for a in r.clears_by)


def _held(f, x) -> str | None:
    """Why a hold a person set holds the finding's issue (HELD), or None."""
    from mandately.core import reactions        # it runs this module's rows: imported here, as core.watch is
    return reactions.standing(f.data["issue"] or f.row, HELD, reactions.reading(x.policy, x.ledger, x.now))


def _granted_run(name: str, f, x, by: Actor, role: Role, says: str) -> str:
    """`run <command>` by hand: a command of heals.yml `commands` the stack runs as the doctor (core.doctor), only
    under a grant of its standing consent that names it and the finding's kind, never one on the Never list, and
    within the cap of a paid one. Its act is a row of its own citing the grant. A command that only reads (`reads`)
    takes words of the doctor's own after its name, such as `run mand_read ledger --kind ask`, while they still only
    read (core.policy `reads_only`)."""
    try:
        name, *extra = shlex.split(name) or [""]
    except ValueError as err:
        raise Refusal(f"`{name}` does not read as words ({err}), so nothing runs.") from None
    c, kind = x.policy.heal_commands.get(name), f.data["finding"]
    if c is None:
        raise Refusal(f"`{name}` is no command of heals.yml `commands`, so nothing runs.")
    if kind not in c.objects:
        raise Refusal(f"{c.name} acts on {and_list(c.objects)}, and this finding is `{kind}`.")
    if extra and not c.reads:
        raise Refusal(f"{c.name} runs as heals.yml writes it: only a command that reads (`reads: true`) takes words of "
                      "yours.")
    words, lacks = words_of(c, f)
    if lacks:
        raise Refusal(f"the finding gives no {{{lacks}}} that can be a word of {c.name}, so it does not run.")
    words = [*words, *extra]
    if c.reads and (why := reads_only(words)):
        raise Refusal(f"`{' '.join(words)}` would change something: {why}. Only a command that reads runs on `any`.")
    barred = doctor.bar(c, words, kind, x.policy, by.id, x.ledger, x.now)
    if barred:
        raise Refusal(f"{barred[0]}. {barred[1]}")
    did = _doctors_run(c, words, f, x, by.id, role.name, says)
    if did is None:
        raise Refusal("a command for this finding waits for the stack to run it already. Call heal after it ran.")
    return did


def _doctors_run(c: HealCommand, words: list[str], f, x, who: str, role: str, says: str, rule: str = "") -> str | None:
    """Ask the stack to run `words` as the doctor, agent `who` acting as `role` (core.queue `heal`, as core.doctor
    runs it: its own key, never the stack's), once, and record its act citing its grant, with its spend (core.doctor
    `record`): what it did, in a sentence; None when a command for the finding waits already. The caller checked it
    (core.doctor `bar`). `rule`: the heals.yml row that asked for it, else it was asked by hand."""
    kind = f.data["finding"]
    line = doctor.grant(c.name, kind, x.policy, who, c.reads)
    _, spend, amount = doctor.capped(c.cost, x.policy, who, x.ledger, x.now)
    if not queue.heal(x.ledger, f.row.id, c.name, words, kind, who, x.now, as_=doctor.KIND):
        return None
    f.row.data[QUEUED] = {"command": c.name, "at": x.now.isoformat()}
    x.ledger.put(f.row)
    doctor.record(f.row, who, role, c.name, words, kind, says, line, (spend, amount), x.ledger, x.now, rule)
    return (f"Asked Mandately's stack to run `{' '.join(words)}` as {role}, under "
            + (f"its grant `{line}`" if rule else f"your grant `{line}`")
            + (f", for {c.cost}" if amount else "") + ": its scheduler runs it within a minute.")


def _wake(act: str, f, x, says: str) -> str:
    """`wake <role>` by hand: the role's agent woken on the finding's issue, else on the control issue as a heal's own
    wake (`finding.open`), told `says`."""
    name, issue = act.removeprefix("wake ").strip(), _issue(f) or x.control or ""
    role = next((g for g in x.register or () if g.name.lower() == name.lower() and g.agent), None)
    if role is None:
        raise Refusal(f"your register has no role {name} an agent acts as, so nobody is woken.")
    if not issue:
        raise Refusal(f"{_none(f)} Sort it `person` instead.")
    if not offers(x.board, "runs"):
        raise Refusal("this board cannot wake an agent. Sort it `person` instead.")
    try:
        agent = core_agents.named(role.agent, x.board.people(), x.policy.aliases)
        if agent is None:
            raise Refusal(f"no agent on your board acts as {role.name}, so nobody is woken.")
        x.board.wake(issue, agent.id, says)
    except Refusal:
        raise
    except Exception as err:  # noqa: BLE001 - a write the board refused: nothing recorded, the caller tries again
        raise Failed(f"{issue}: {err}") from err
    return f"Woke {role.name} on {issue}: {says}"


def _wait(f, x, says: str) -> str:
    """A real wait, recorded in the issue's `waits_on` mark: a wait on a day or a time (`_dated`) opens with it. Never
    one on the work itself or above it (core.waits `on_itself`, STK-5240). It names what ends it, as core.health
    `stale_waits` reads a wait (core.waits `reason`, `_ended`): an issue by its key (its merge or its ask included), a
    day or a time in UTC still to come, or a person or an agent of people.yml; else Refusal, as is one whose issues all
    closed already. 11 of the doctor's waits from 2026-12-05 to 12-08 named nothing that ends them. An agent a time
    limit woke records its answer the same way, through core.tools `note`'s `waits_on` (`f` there holds the issue's row
    alone, STK-5309). A time is read to the minute: STK-5452's wait on a wakeup at 07:24Z could name only its day, so
    it ended at midnight and the time limit fired before the wakeup ran (STK-5555)."""
    issue = _issue(f)
    if not issue:
        raise Refusal(f"{_none(f)} Sort it `person` instead.")
    if up := core_waits.on_itself(f.data["issue"], x.policy, x.ledger, says):
        raise Refusal(f"the wait names {and_list(up)}: {issue} itself or work above it, open while {issue} is, so "
                      "the wait never ends and Mandately reads it as nothing. Name what it waits on outside its own "
                      "lineage.")
    key, today = core_waits._marks(x.policy)["waits_on"], checks.instant(x.now)
    words = _dated(says, x.policy, x.ledger, today)
    if not checks.ISSUE.findall(words.upper()) and not core_waits.reason(words, x.policy, today):
        raise Refusal("a wait names what ends it, as the watch reads one: an issue by its key, its merge or its ask "
                      "(such as WX-7, or WX-7's merge), a day or a time in UTC still to come (2026-12-14, or "
                      "2026-12-14T07:30Z), or a person of people.yml. Name one.")
    if core_waits._ended(words, x.policy, x.ledger, today=today):
        raise Refusal(f"every issue it names is closed, so the wait would end as it is written: "
                      f"{and_list(checks.ISSUE.findall(words.upper()))}. Name what it waits on now.")
    after_key, asked = core_waits._marks(x.policy)["after"], [     # the open asks it names its `after` does not hold
        k for k in own_items(issue, words.upper(), x.ledger) if k not in checks.ISSUE.findall(
            checks.after_of(f.data["issue"], x.policy).upper()) and (r := x.ledger.get(f"board:{k}")).closed is None
        and intake.kind_of(r) == "ask"]
    why = _set(f, x, {key: words, **({after_key: after_with(f.data["issue"], x.policy, asked)} if asked else {})})
    if why:
        raise Refusal(f"{issue}'s `{key}` mark stays as it was, as {why}.")
    return f"Recorded what {issue} waits on, in its `{key}` mark: {words}" + (
        f" It opens with the {'time' if (at := checks.opens_at(words)) else 'day'}, {at or words[:10]}, so the work "
        "waits until then and goes on it." if words != says else "") + (
        f" It names {and_list(asked)}, {'an open ask' if len(asked) == 1 else 'open asks'} under {issue}, now in its "
        f"`{after_key}` too: it waits for the answer." if asked else "")


def _dated(says: str, policy: PolicySet, ledger: Ledger, today: str) -> str:
    """The words a `wait` records: the latest day to come they name (core.checks `days_in`, ISO or in prose) first, as
    YYYY-MM-DD, or a time in UTC (`times_in`) as YYYY-MM-DDTHH:MMZ, read against `today` (an `instant` where the
    caller has the clock), when they name one, no person of people.yml and no issue still open, so core.waits reads the wait as
    that day (`day_to_come`) and lets the work go on it; as said else, a wait on a person or on open work. STK-4821's
    wait of 2026-12-06, "Waits on a date: ... resets 10 Dec 00:00 UTC ... (STK-5045) ...", was read as a wait on a
    person, its day unread, and found stale in the same minute as STK-5045 had closed (STK-5060)."""
    if checks.DAY.match(says) or checks.opens_at(says) or checks._people(says, policy):
        return says
    if any((r := ledger.get(f"board:{k}")) is None or r.closed is None for k in checks.ISSUE.findall(says.upper())):
        return says
    day = max((d for d in (*checks.days_in(says, today), *checks.times_in(says)) if checks.to_come(d, today)),
              default="").removesuffix("T00:00Z")      # a day's start is the day
    return f"{day}: {says}" if day else says


def _person(how: str, e: dict, says: str, role: Role, kind: str, conf) -> str:
    """A person's piece, or a defect by its escape class, which names a code or rules file with its key (`conf`:
    lifecycle.yml `repeats`, core.repeats `keyless`): said to the people it goes to, in the next digest."""
    if how == "defect":
        first = triage(says)
        if first not in ESCAPES:
            raise Refusal("a defect opens with its escape class: `one-off`, `repeated` with its two real instances, "
                          "or `design`, work for Mandately.")
        if first == "repeated" and len(set(checks.ISSUE.findall(says))) < 2:
            raise Refusal("a repeated class names its two real instances first, such as repeated (WX-3, WX-9).")
        from mandately.core import repeats      # it reads this module's records: imported here
        if not (part := repeats.escape_class(says)):
            raise Refusal("a defect names its class, the part that failed, after `->`: a file and its rule key, such "
                          "as `repeated (WX-3, WX-9) -> .mandately/lifecycle.yml: reactions.red`. Mandately counts "
                          "each time the class comes back on one standing request for it.")
        if repeats.keyless(part, conf):
            raise Refusal(f"a defect names the part that failed, and `{part}` is a whole file, which groups defects "
                          "that share nothing. Add the function, the rule key or the rule's words in a code span after "
                          "it, such as `-> .mandately/lifecycle.yml: reactions.red`.")
    who = and_list(["the owner" if g == "owner" else f"whoever holds `{g}`" for g in e.get("rights") or ()])
    return (f"{role.name} sorted `{kind}` as " + ("a defect" if how == "defect" else "a person's piece") + ": "
            + says.rstrip(".") + "." + (f" It goes to {who} in the next digest." if who else
                                        " Its row names no right to read it, so it stays on `mand health`."))
