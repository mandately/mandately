# SPDX-License-Identifier: BUSL-1.1
"""One pass of the watch: read what happened since the last pass, oldest first, and record it.

Board and git events are merged in time order so a merge is judged after the review and the status change that came
before it. Each source keeps its own cursor on the ledger; a pass re-reads from a minute before the cursor, and the
ledger's own idempotence drops what it already holds, so a late event near the edge is not lost.

A run's end is asked for until it is recorded (STK-3398, the control plane's cp-intake, which recorded each pass what
every listed run still lacked, cp/intake.py `run_rows` and `run_ended`): each pass hands the board the runs the ledger
holds with no end from it, and records the `run.finished` the board gives for any of them, whenever the run ended
(`_run_ends`, the board's `run_ends`, its `runs` capability). Those are the open ones, so an end one pass missed frees
its agent's slot on the next, and those the time limit ended (core.timeouts), so their minutes, usage and error are
still recorded; the limit's close stays. How long a run stays listed is the board's; one it no longer lists is left to
that limit.

An issue whose row lacks what the waits read is read from the board once (STK-3457, the control plane's cp-intake,
which read the waits of every open issue on every pass from the board's list, cp/intake.py:657-699 `dependencies` and
`start_date`: "one already on the issue when its row is filed is recorded in that pass"). A board sends an issue's marks
with each of its events, and the engine keeps the latest on the row (core.engine `BOARD_MARKS`), so a row whose last
event came before the board connection sent one has none: on 2026-11-14, 21 of 128 open request rows had no start
date, and a start date alone on such an issue held nothing until a new event came. Two of them had one on the board,
STK-2438's 19 November and STK-2312's 8 December; each waited all the same, on a `waiting_on` mark that opens with the
same day.
Each pass, writes on or off, hands the board's `issue` read the open issues whose rows lack one of `MARKS`,
`READS` at most, and records the `issue.edited` it gives among the pass's events, so intake routes it and core.waits
reads its day on every pass after (`_reads`). An open row intake never routed is read the same way (STK-3231: 27 rows
no event had touched since the cutover, STK-3449), and one the board has no such issue for is listed once for a person
(core.cracks `unrouted`). Each is read once: the ledger keeps a mark (`board-read:<key>`) for every
issue the board answered, with an event or with none, so a mark the board does not send is not asked for again. A read
that failed is named in `unfiled` and read again on the next pass; an issue whose new event this pass carries the marks
is left to that event. A board without `issue` reads nothing, and such a row waits for its next event, as before.
An open stray in the owner's Inbox (core.intake `open_strays`) is read so on every pass, never marked: who holds it is
the board's, and Multica keeps no entry for an unassignment made through its API (STK-4118).

A person's word given on the stack's page (core.words, STK-3069) waits on the ledger until the next pass, which reads
it among the board's events as the comment the same word on the board gives, records it the same way, with the same
rights and the same effect, and then drops what waited. Nothing of it is posted on the board. A project's outcome list
or zoom changed on the page (core.projects, STK-3106) waits the same way; with every board write on, outside the watch
week, the pass writes it in the project's `## Outcomes` block on the board after it records its events, and before the
checks run on time, so they read the new list; a write the board did not take is tried again on the next pass. A move
between stages given there is recorded on the same pass whatever the writes, and its stage written in the block once
they are on. A step's
reply word given there is read as the `step.closed` the board gives for it (core.words `event`), and closes the step's
row once; a step's Not now (core.steps) is dropped once its time has come or the step has closed.

Once the board's connection has `writes: true` (the rules-on week), a pass also asks (core.asks). Work on an issue that
waits for a person's word, and has not had it, gets one ask, to ONE of the people who hold the right (people.yml
`ask_to`, else the owner): on a board that files issues, its own sub-issue `<issue> ask: <what>`, assigned to them,
with the ask as its one comment and no mention (a person's deputy's wakes it), the work's holder unchanged (`_post`,
core.asks `on_child`; the control plane's "Inbox = asks only"); on work they hold, or where the rules mark no ask issue,
a comment on the issue. An ask
the rows of lifecycle.yml `asks.reach` keep on the page (core.asks `reach`) is asked on the stack's Inbox alone, and
each later pass reads it against the rows again (`_reread`): once a row says `inbox` (a person's `go` came on the work
it holds, the ask grew old), it is posted then, once, and its row says so; one in the inbox never goes back to the
page. The ask is opened on the ledger with its comment and its sub-issue. A later reply on the issue or the sub-issue
from one who holds the right closes it, as does one said for the issue on another issue (`release STK-2`, core.engine
`_forward`), on that pass or any later one (`_unanswered`), and an agent's ask
answered on its sub-issue wakes the agent on its work (core.asks `woken`). Its sub-issue closed on the board by a person
answers it as closed (core.asks `closed_on_board`). A reply that answers nothing, or comes after the answer, is kept on
the ask's row, and with writes on the agent it is for is told once (`_tell`). An ask is posted once: the event that
raised it is recorded once, a second ask waits while one for the same word is open, an equal one for the same person
(the same first line) waits while one stands (core.asks `repeat`), and none is posted when the word came before the pass
ended or the issue is closed. An open ask whose issue closes or is cancelled closes with it (core.asks
`closed_with_work`), and the Inbox keeper closes its sub-issue (core.inboxes). The merge check's ask for a change's
word, asked again on a new diff, goes on the ask issue it had, reopened (`_check_asks`). An ask the board did not take
(it refused the post, or its members could not be read, or none of the holders is one) waits on the ledger as unposted,
and each later pass tries it again until it is posted, or the word came or the issue closed first. The stack's Inbox
tries one again at once (`retry`, STK-3112), under the lock the watch holds for its pass, so the two never post the same
ask. With writes off, nothing is posted.

An agent posts its own asks, through Mandately's `ask` tool (core.tools). Each pass, writes on or off, opens one on the
ledger when it reads the agent's comment, and closes it when it reads the reply that answers it (core.asks `track`).
The same way, a call of a tool whose record is the watch's ledger (`explain`, `heal`, `rerun`), made in an agent's run
that holds no ledger, comes as the agent's comment: each pass, writes on or off, keeps it as it records the comment, and
once every board write is on, runs it as that agent with this ledger and says on the issue what it did (core.tools
`heard`, `answer`; STK-4971).

After each board event it records, a pass, writes on or off, runs intake (core.intake): the issue's route (kind,
class, how it starts, what it waits for), recorded when new or changed; a filing without the consent lines its class
needs, an issue in the owner's inbox that is neither an ask nor a step, and an agent's run that failed on the model's
sign-in (STK-3065), each recorded once. With writes on, each of those three also gets one comment on its issue,
mentioning nobody, once the pass's events are recorded.

With writes on, a pass then chases late work (core.timeouts): a request, change, run or step that has waited in a state
longer than its `timeout_h` gets one ask, on its board issue, to the person the wait is on, posted and retried as
above. The late row gets one `timeout.<block>.<state>` transition for the wait, also when it has no issue to ask on,
and the pass result does not count it among its asks. The ask closes when the work leaves the state or closes, on a
`hold` from one of the people it asked, or once a hold its state's `unless` names begins (core.timeouts `note`, which
records it, and its end, with the board's `timeouts` or `dispatch` writes on, the control issue's levers given); coming
back to the state later, or the hold's end, is a new wait. A request's or build's state
with `close_after_h` and `close_to` then closes the work its last ask left waiting, with one note on its issue that
mentions nobody, unless something still holds it open (core.timeouts `due`, STK-3005); a note the board refused leaves
the work as it was, and the next pass tries again. With writes off, nothing is posted or recorded.

With an alerts connection, each pass also reads the alerts (core.incidents): an alert that fires becomes an `incident`
row, and with the board's writes on, an issue assigned to the agent that acts as Ops, with its triage note. With caps
in prices.yml, the first pass of each UTC day from its `run_hour_utc` reads spend against them, the bills of the spend
connections first (connections.yml `spend`, core.spend), and with writes on, a budget about to pass its cap asks the
owner once a month.
With the team's keys.yml, each pass reads each key's due day (evidence.rotation), and with writes on, a key that is due
asks once for each due day; a project past its stage's `stay` (core.projects `stays`) asks once for that stay, on an
issue filed for it. With writes off, all four record on the ledger and post nothing.

With every board write on, a pass then closes on landing (core.closing, STK-3027), before dispatch: an issue whose
change merged moves to done on the board, and a request whose last item closed, once its work landed. Nothing closes
while a change, a sub-issue or a step under it is open, a person who moved the work back keeps it where they put it
until something new lands, and each moves once. A write the board refused is named in `unfiled` and tried again on the
next pass.

With selection.yml's `delegated_release` on and writes on, a pass then releases work by delegation (core.delegation,
STK-3000), after intake and the timeouts and before dispatch: it settles the proposal that waits on the Reviewer's
answer, releasing on its `agree` and asking a person who may release on an objection or no answer in time, and puts
one request the selection rows let start to the Reviewer. With every board write on, it then settles and checks the
paid steps the plans name (core.delegation `spends`, STK-3343), with or without selection.yml: the pot check, the
Reviewer's agree inside the pot, the owner's ask past it, and `spend.approved` as the burn; none is checked while the
control issue holds or its mode is not `run`.

With every board write on, outside the watch week, a pass also says on each issue a word names a person's word said
for it on another issue (`release WX-2 WX-3`), other than the control issue: one comment per (comment, named issue),
mentioning nobody, recorded on the issue's row (core.echo, STK-3235), so the agents' tools, which read the board, read
it as the watch does. An echo the board refused is tried again on the next pass; with writes off nothing is posted.

With writes on, a pass then runs the rule rows of lifecycle.yml `reactions:` (core.reactions, STK-3294), after intake,
the timeouts and the release by delegation and before dispatch: the rows that only ask (`hosts.ask`) with the board's
`asks` write, the rows that move or wake with its `dispatch` write, and the plan handoff inside dispatch. Each fact acts
once: an `after` that has come (STK-3026) wakes whoever holds the item, or the issue above it, else the role that
dispatches, and a planned item nobody holds is woken by dispatch giving it; a run that ended with nobody moving its work
wakes a role (`run.wakes`); a review that asks for changes sends the work back (`request.changes`); work that entered a
state wakes whom its row names, and work in it past a limit of the state (`limits`) wakes whom the limit names; an
open ask is reminded on its own issue; a `hold` on a request, a person's or the appetite's (recorded earlier in the
same pass), cancels its tree's runs and moves it to backlog, and the word that lifts it puts the tree back. Each entry is timed as the step `reactions`. A write the board refused is tried again on the next pass, and a fact from before the
executor's first pass on the ledger is recorded without a wake, so an upgrade wakes nobody for an old one. A date in
`after` waits on nothing; `mand health` names it.

An agent's plan (core.plans) is kept on its request's row when the pass records the comment the `plan` tool posted,
writes on or off. With writes on, a pass then gives each planned item to its role's agent (core.dispatch), after
intake and the timeouts: once it and its request are released, it waits on nothing, the items it waits on are closed
and the agent has a free slot. Each item is given once; a write the board refused is tried again on the next pass.
With writes off, nothing is read or written.

With the board's `dispatch` write on, the pass holds, before dispatch, each request that has used its appetite: its
playbook's run budget, or what an `appetite <n>` said on it gave (core.appetite, STK-3028). The hold is a `hold` on the
request, recorded on the ledger with the `asks` write on or off, so dispatch gives none of its items. With `asks` on,
one ask goes to the people who hold `release`: raise it with `appetite <n>`, go on with `release`, or stop it with
`hold`. With `asks` off, the hold's ask waits, and the first pass with `asks` on posts it.

Each pass, before dispatch and writes on or off, ends each run no end was seen for past its `run` state's `timeout_h`,
when that state has a `close_to` (core.timeouts `end`): one transition on the run's row and nothing on the board, so
the run holds no slot and its seat is idle again. Nobody is asked about it.

Each pass, before dispatch, records the agents' runs that stopped on a usage limit and each seat's limit and reset
(core.seats, STK-3036), writes on or off, and dispatch gives nothing to an agent whose seat sits out its limit. With the
board's `dispatch` write on, outside the watch week, it also lends and gives back seats as routing.yml's `lend` rows
say, and starts each stopped run again once after its reset. The pass line names each seat held and each lend.

Each item given, and each agent's comment that mentions another agent, expects a run of that agent on the issue
(core.starts, STK-3040). A later pass, writes on or off, before it gives more, checks that a run started; one that did
not is recorded once and shown by `mand health`, and with the `dispatch` writes on it is woken again through the
board's `wake`, as often as lifecycle.yml `run.starts` says: not while a `hold`, `pause` or `stop` stands, nor while
the agent's seat sits out its limit. A request that reads like other open work when dispatch admits it gets one note naming that
work (core.twins), posted by dispatch, never a refusal. With lifecycle.yml `test_command`, a plan whose items' briefs
give checks that differ from it gets one note on its request (core.environment), posted with the `dispatch` writes on.

A check runs on every plan change (core.checks, STK-2761): after each event the pass records, on the plan the event
changed or the agent's issue it started, and once a pass on every open request. Each finding is recorded once, writes on
or off; with writes on, outside the watch week, the ask of every open finding not yet asked (this pass's, or one an
earlier pass recorded without posting) is posted to the people who hold `release` before dispatch, and dispatch gives no
agent a planned item that serves nothing.

Zoom and exceptions (core.zoom, STK-2763): after each event the pass records, writes on or off, the item it touched gets
a read when its depth or zoom reads that point (a plan change, a person's `release`, `go` or `ship`, a merged change, a
close), recorded and never posted. After the shift, once a pass, each exception that brings a person in is recorded
once: rework past its line, a shift's start or end (a request past its appetite is core.appetite's hold and ask). With
writes on, outside the watch week, each that holds and has no ask yet is posted to the people who hold `release` before
dispatch, after the checks' asks: one on the item itself (rework with no control issue) with `asks`, one on the
control issue (a shift's start or end, rework there) only with all five writes, as the shift's own posts; one that no
longer holds closes its ask as moved.

Once the git connection has `writes: true`, each pass also posts the merge check (core.gate) on every open change's
head commit, after the pass's events are recorded, so a push is on the ledger before its change is judged. A check is
posted when its commit, conclusion or first line differ from the last one posted for that change. The ledger keeps that
as a mark (`check:<ref>`, a hash of the three) for every open change, whether or not the change has a row yet, so a
pull request that has not moved since before the watch began is posted once, not on every pass; a mark is dropped once
its change is no longer open. A post the forge refused is not kept, so the next pass posts it again. With writes off,
the open changes are not even read. The check reads what the forge read of each change's files (each with its size at
the head, read only when sensitive.yml sets `max_blob_mb`) and the checks main requires that are red, once per
repository and pass (STK-2968). A change whose sizes, or whose repository's main, the forge could not read is not
judged on that pass: its last check stands, it is not merged, and the pass names the read in `unchecked`. Beside the
mark, the change's row keeps what the check says at its head (`data.judged`: the head, the conclusion, its reason by
name, core.gate `Check.why`, and since when), anew only when one of the three changes, and `unjudged` for a head the
check could not read yet: the time a change has stood at one verdict, which its clocks read (core.reactions
`change.waits`).

Each pass, writes on or off, also proposes rule changes (core.proposals): the same ask answered the same way on three
issues becomes a pull request that changes that one line of `.mandately/classes.yml`, opened once through the git
connection in the rules' repository (`rules_repo`). It merges on the owner's go. With the git connection's writes off,
or no rules repository, the proposal is recorded once and nothing is opened. `mand watch --unmerged` passes none: its
rules are the working tree's, and a pull request built from them would carry every edit not yet merged. With
selection.yml `params.widen`, the same pass also proposes a widening on evidence (STK-3002): a class's `start` set to
`alone` once the watch's comparisons of its admissions with the control plane's meet that counted bar, every
difference explained (core.selection `explain`).

When a change's class merges on `review` and it waits only for the Reviewer (core.gate `ReviewRequest`), the pass also
asks the Reviewer on the change's issue, once per head commit, through the board's `wake` write (its `runs` capability),
which starts that one agent's run (STK-2684). A review whose rounds of changes went past classes.yml `review_rounds`
asks the people who hold `release` instead, once, on the issue (core.review `rounds_ask`), and nobody is asked to review
it again until one of them says `release` (STK-3030). The ledger keeps the commit asked about as a mark
(`review:<ref>`), dropped with the change; a request the board did not take is not kept, so the next pass asks again.
With the board's writes off, or a board without the `runs` capability, nobody is asked and the check still waits.

With a Steward in sensitive.yml (core.steward, STK-3032), a change that waits only for the owner's go on paths the
Steward may decide gets the same kind of request, sent to the Steward once per head commit (the mark `steward:<ref>`,
dropped with the change), and the Steward's pass at the head merges it. With the board's writes on, each pass also runs
the Steward's canary, after the merge checks: it settles the canary that waits, from the ledger, and asks a new one
once every `every_days` while the Steward path is on (`steward.canary`). In the watch week it only settles.

Once the git connection merges (`merges`, with writes on), the pass then merges each open change whose merge check it
posted as `success` at its head, when the checks the default branch requires are green there, in the order the changes
passed, and wakes the Integrator agent once per head about a merge the forge refused (core.integrator, STK-2689). With
the board's writes on too and a forge that deploys, a person's `ship` then runs the team's deploy and the deploy that
comes back is recorded as one `ship` row naming what it carried; a deploy that carries a request whose class needs a
person's `ship` waits for it and asks (core.shipper).

With every board write on, outside the watch week, and given each person's own board (`inbox`), the pass then keeps
each person's board Inbox in step with the ledger (core.inboxes, STK-3042 B35): an ask that closed unassigns the people
it asked who still hold its issue, and unsubscribes those it no longer waits on, once; an open issue assigned to the
owner that is neither an ask issue nor theirs by their own choice is unassigned, since the owner's board Inbox holds
asks only (STK-3435); and each row of a person's Inbox on an issue that no longer waits on them is archived with their
own token. A write the board refused is named in
`unkept` and tried again on the next pass.

With a control issue (connections.yml's board `control:`, core.control), each pass records the lever words said on it
and acts on them in the same pass, after the pass's events are recorded. While its `hold` stands, dispatch gives no item
to any agent; a `capacity` word sets how many items a role takes at once; a `split`, `autorelease` or `pot` stands in
place of selection.yml's or prices.yml's value, and the rest of the pass reads its rules so (core.control `applied`):
admission, the release by delegation, the day's spend reading. A `pause` lets only expedite work be given and
a `stop` nothing, until `resume`; a `pause until` that ran out is recorded as its `resume` first. With the board's
`dispatch` writes on, the pass then cancels each queued run that may not start, once, and starts again each cancelled
run that may (core.control `cancel_runs`), before dispatch. Then, writes on or off, the pass reads the
shift (core.shift): a trigger in shift.yml that matches raises it, its exit or a person's `shift end` ends it, each
step recorded on the control issue's row and, with writes on, posted there; while it stands, dispatch takes the
shifted kinds of work first. It runs before dispatch and before the alerts are read, so an incident a pass opens raises
the shift on the next pass. The same step measures the quiet period and asks the owner once when it starts.

After `watch`, the pass runs as if every connection's writes were off: no ask, intake comment, timeout, close on
landing, dispatch, incident issue, spend ask, rule proposal, merge check, review request, merge, deploy or test box,
until `rules on`; a `ship` said in that week is not kept. The pass's events are still recorded, and a reply still
closes an ask on the ledger. The ledger keeps the control issue's key as a mark, and `levers` in the pass result says
each lever not at the files' value.

A person's `adopt` on the control issue (core.adoption, STK-3285) is recorded once by the pass that reads it, after the
pass's events and before the asks: from it, counts and time limits start at the adoption. With connections.yml's
`board.adopt`, until that word stands, the pass runs as in the watch week whatever the writes, and its levers line says
it waits for the word. `mand adopt --preview` runs this pass with `first`, every write kept, on a ledger it never writes.
The same step carries the issue onto the changes the ledger inherited, once, said or not (core.adoption `carry`).

Each repository's reverts are read back once (STK-5268): a forge with `past_reverts` gives the change.reverted of every
change that reached the default branch in a bounded lookback before the pass's window, and the pass records those whose
change the ledger holds and has not recorded reverted by that change (`_past_reverts`), among its events; the ledger
keeps a mark (`reverts-read:<repo>`) for each repository read, and a failed read is named in `unfiled` and tried again
on the next pass. A watch's first pass reads none back: its ledger holds no change from before its window. A reading of
a revert's form the forge learns later otherwise never reaches a revert merged before it: #1938 reverted #1780
on 2026-12-07 by a line STK-5251 taught GitHub to read the day after, and its train asked for a `ship all` of #1780.
The same step gives a change a revert reopened before the engine kept its merge time that time back, once
(core.engine `keep_merge_times`).

The board's `writes` may also turn its writes on one at a time (core.policy `Writes`, STK-2984): `asks`, `intake`,
`dispatch`, `timeouts` and `shipping` each turn on the part above that bears the name, and a part whose key is off posts
and changes nothing, as with writes off, while the pass still records every event. The board's other writes (incident
issues, spend and key asks, the shift's posts and its quiet-period ask, zoom's asks on the control issue, the close on
landing, release by delegation, the Reviewer's and the Integrator's runs, the Minter's, the notices to a team chat) need
all five, as `true` gives.

All of this is one decision (core.writing, STK-3622): each part of the pass asks the pass's `Gate` for its step before it
writes to the board, and lifecycle.yml `writes` rows decide from the board's `writes`, the step's key, the watch week, the
`adopt` wait and the control issue's `hold`, `stop` and `pause`. A part the gate skips is handed no board, or not run.

Given a cloud connection, a pass ends with the Minter's (core.minter): a test box for each open change whose issue asks
for a check, one verdict on the issue, and the boxes that are done deleted. It takes seconds: the box boots and the
check runs on the box on their own, and a later pass reads the result. It needs the board's and the cloud's writes on.
An error in the Minter's pass is a line in its `errors`, never the pass's: the cursors still move. The same pass
brings each person's own box (people.yml `boxes`, core.personal) to what its hours and its `up` and `down` words want.

Every run the pass starts on an issue (a dispatch, a request, a retry, a run started again) goes through the board
`rerun.gated` wraps (STK-3115): on an issue whose last run failed on the model's sign-in, it starts only once the setup
check on the daemon's machine has proven the sign-in since, and a later pass tries it again until then.

Once the cursors have moved, the pass keeps what `mand health` finds as finding rows (core.health `keep`, STK-4539): it
opens a row for each thing found, moves the last seen of each it finds again and resolves each it finds no more. It
writes the ledger only, never the board, so no write gate holds it; a failure is a line in `unfiled`, and the next pass
reads it all again. Then it reads each finding a heal of an earlier pass was to fix and is still there (core.heals
`verify`, STK-4542): healed again while its row has heals left, else `escalated`, which a later pass's reactions wake
its roles on and the daily digest tells its people (core.notify). Then a kind of finding back so often (lifecycle.yml
`repeats`) files one request on the board, with the board's other writes (`other`), and its later returns are added to
it (core.repeats, STK-4544).
"""
from __future__ import annotations

import functools
import hashlib
import inspect
import json
import os
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Sequence

from mandately.adapters.base import Alerts, Board, Forge, WritesOff, offers
from mandately.core import (adoption, appetite, asks, boxes, checks, closing, commands, control, delegation, deputies,
                            dispatch, echo, ends, engine, environment, gate, inboxes, incidents, intake, minter,
                            needs_you, notify, passes, personal, plans, projects, proposals, reactions, reads, rerun,
                            review, seats, ship_summary, shift, spend, starts, steward, timeouts, twins, words, writing,
                            zoom)
from mandately.core import heals, health, integrator, lander, mainline, phases, playbooks, push, queue, repeats, shipper
from mandately.core import tools
from mandately.core import roles as core_roles
from mandately.core import steps as core_steps
from mandately.core.engine import Verdict
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import TRAIN_FACTS, PolicySet, Writes
from mandately.core.reads import peek
from mandately.core.roles import Role
from mandately.evidence import rotation

OVERLAP = timedelta(minutes=1)
SEEDED = "deploys-seeded:"          # a repository whose last deploys before the watch's window the ledger holds (B41)
REVERTS = "reverts-read:"           # a repository whose reverts before the watch's window were read back (STK-5268)
# Where the earliest window the forge's quiet passes left unread begins (its `unread_from`): the git read of the next
# pass starts there, so a window kept only in the forge's memory is read after a restart. Three of the operating team's
# six pushes straight to main from 2026-12-02 to 12-03 never reached the ledger: the watch restarted after a quiet pass
# had left their window unread, and its cursor had moved past it.
UNREAD = "watch-git-unread"
# What a board sends with every event of an issue that the waits read (core.waits: the marks, and the start date), whose
# absence on an open row says no event of it came since the board began to send it (`_reads`, STK-3457). The parent is
# not one: Multica sent `parent` only for an issue with one until 2026-11-13 (STK-3308), so a row without the key had
# none, as the waits read a missing parent; 20 of the 41 open request rows without it on 2026-11-14 held a start date.
MARKS = ("metadata", "start_date")
ROUTE = "route"                     # and the route intake keeps (core.intake), which an old row may lack (STK-3231)
READ = "board-read:"                # an issue whose row lacked a mark, read from the board once (`_reads`)
READS = 10                          # at most this many such issues read a pass: one board request each (Multica: one,
#                                     and one more for a parent not read yet), so a backlog of rows filled before the
#                                     board sent a mark (21 on 2026-11-14) is read over a few passes, each pass short


@dataclass
class PassResult:
    # A list named `un...` is what a pass could not do: `mand watch` says each with its line in cli NOT_DONE, and a new
    # one fails tests/test_cli.py until it has one (STK-3026).
    read: int = 0           # events read from the sources
    recorded: int = 0       # new transitions on the ledger
    asks: int = 0           # of those, verdicts that needed a person's word
    disagreements: int = 0  # of those, where what happened did not match the verdict
    posted: int = 0         # asks posted on the board
    answered: int = 0       # asks a reply closed
    unposted: list[str] = field(default_factory=list)   # asks the board did not take, tried again: "<issue>: <why>"
    checks: int = 0         # merge checks posted on changes
    unchecked: list[str] = field(default_factory=list)  # checks the forge did not take, tried again: "<ref>: <why>"
    intake: intake.Result = field(default_factory=intake.Result)   # routes, consent lines and the owner's inbox
    incidents: int = 0      # incidents' issues filed on the board
    unfiled: list[str] = field(default_factory=list)    # alerts reads, incident and spend writes that did not work
    boxes: minter.BoxResult | None = None               # the Minter's pass, when a cloud is given
    proposals: proposals.Result = field(default_factory=proposals.Result)  # rule changes proposed or recorded
    reviews: int = 0        # review requests posted to the Reviewer
    run_wakes: int = 0      # runs that ended with nobody moving their work, whose role's agent was woken
    sent_back: int = 0      # reviews that asked for changes, their work moved back and its agent woken (core.reactions)
    woken: int = 0          # work that entered a state a `state.entered` row wakes someone on (core.reactions)
    stewards: int = 0       # review requests posted to the Steward (core.steward)
    canary: steward.Result = field(default_factory=steward.Result)     # the Steward's canary this pass
    spends: delegation.Result = field(default_factory=delegation.Result)       # the plans' paid steps (STK-3343)
    delegation: delegation.Result = field(default_factory=delegation.Result)   # releases by delegation
    lifted: int = 0         # items whose `after` came, woken once (core.reactions)
    unlifted: list[str] = field(default_factory=list)   # wakes the board did not take, tried again: "<item>: <why>"
    assigned: int = 0       # planned items given to their role's agent (core.dispatch)
    plan_checks: int = 0    # findings of the plan check recorded (core.checks); their asks count in `posted`
    reads: int = 0          # reads recorded for a depth or a zoom (core.zoom), never posted
    exceptions: int = 0     # exceptions recorded (core.zoom): rework, a shift; their asks count in `posted`
    unassigned: list[str] = field(default_factory=list)  # items it could not give, tried again: "<item>: <why>"
    held: list[str] = field(default_factory=list)       # requests held past their appetite: "<key>: <runs> of <budget>"
    not_started: list[str] = field(default_factory=list)   # assignments and mentions this pass found had started no
                                                         # run (core.starts): "<issue>: <agent>, by <how>"
    restarted: int = 0      # of those and earlier ones, woken once more through the board's `wake`
    levers: list[str] = field(default_factory=list)     # the control issue's levers not at the files' value (core.control)
    #                                                     and each run a lever could not cancel or start again; each
    #                                                     seat at its usage limit and each lend (core.seats)
    cancelled: int = 0      # queued runs a `pause` or `stop` cancelled (core.control)
    rerun: int = 0          # cancelled runs started again once they may start, and runs a usage limit stopped
    #                         started again after its reset (core.seats)
    shift: list[str] = field(default_factory=list)      # the shift the rules raised that stands (core.shift)
    merged: int = 0         # changes merged for the Integrator (core.integrator)
    integrator: int = 0     # Integrator runs started about a merge the forge refused
    unmerged: list[str] = field(default_factory=list)   # merges not made, tried again: "<ref>: <why>"
    shipped: int = 0        # deploys started on a person's `ship` (core.shipper)
    closed: int = 0         # requests and builds a wait closed (core.timeouts `due`)
    landed: list[str] = field(default_factory=list)     # issues moved to done as their work landed (core.closing)
    lands: lander.Result = field(default_factory=lander.Result)    # reviewed work landed from the zones' clones
    unlanded: list[str] = field(default_factory=list)   # lands not made, tried again: "<issue>: <why>" (core.lander)
    unshipped: list[str] = field(default_factory=list)  # deploys, replies and asks not made, tried again
    notices: notify.Result = field(default_factory=notify.Result)  # notices pushed to a team chat (core.notify); those
    #                                                     it did not take are in `unfiled` too
    inboxes: inboxes.Result = field(default_factory=inboxes.Result)    # each person's board Inbox kept in step
    unkept: list[str] = field(default_factory=list)     # Inbox writes the board refused, tried again (core.inboxes)
    findings: tuple[int, int] = (0, 0)  # finding rows opened and resolved (core.health `keep`)
    failed_heals: tuple[int, int] = (0, 0)  # findings a heal did not fix, and of them escalated (core.heals `verify`)
    steps: dict = field(default_factory=dict, compare=False)   # the pass as it was timed, with what it recorded and
    #                                                     the chain's check (core.passes `pass:last`), which `mand
    #                                                     watch` prints: kept apart, so two passes compare without it


# Where each fact's acts and refusals are counted in the pass result: (its count, its list of what was not done)
REACTED = {"after.closed": ("lifted", "unlifted"), "run.ended": ("run_wakes", "unlifted"),
           "run.committed": ("run_wakes", "unlifted"),
           "review.changes": ("sent_back", "unposted"), "host.blocks": (None, "unposted"),
           "step.blocks": (None, "unposted"), "state.entered": ("woken", "unlifted"),
           "agents.differ": (None, "unposted"), "wait.replied": ("woken", "unlifted"),
           "hold.stands": (None, "unlifted"), "hold.lifted": ("woken", "unlifted"),
           **{f: ("woken", "unlifted") for f in TRAIN_FACTS}}     # a train's facts (core.trains)


def _reacted(res: PassResult, got: reactions.Result) -> None:
    for fact, (count, failed) in REACTED.items():
        n, lines = got.of(fact)
        if count:
            setattr(res, count, getattr(res, count) + n)
        setattr(res, failed, getattr(res, failed) + lines)


def _reading_ends(fn):
    """`fn`, a pass, run with a rule row's end read on its ledger at its `now` (core.ends `reading`), so a row of
    selection.yml whose issue closed is passed by from this pass on."""
    sig = inspect.signature(fn)

    @functools.wraps(fn)
    def run(*args, **kwargs):
        given = sig.bind(*args, **kwargs)
        given.arguments["now"] = given.arguments.get("now") or datetime.now(timezone.utc)
        with ends.reading(given.arguments["ledger"], given.arguments["now"]):
            return fn(*given.args, **given.kwargs)
    return run


@_reading_ends
def run_once(policy: PolicySet, ledger: Ledger, board: Board | None = None, forge: Forge | None = None,
             start: datetime | None = None, now: datetime | None = None,
             alerts: "Alerts | list[tuple[Alerts, incidents.Settings]] | None" = None,
             incident: incidents.Settings | None = None, roles: list[Role] | None = None, cloud=None,
             box_settings: boxes.Settings | None = None, rules_repo: str | None = None,
             control_issue: str | None = None, keys: rotation.Keys | None = None,
             writes: Writes | None = None, spending: Sequence = (), chats: Sequence = (),
             notice: notify.Settings | None = None, jobs: Sequence = (), lands=None,
             inbox: inboxes.Keep | None = None, first: bool = False, adopt: bool = False,
             cadence: int | None = None, began: float | None = None, seat_keys: Sequence[Path] = (),
             pushed: push.Wake | None = None) -> PassResult:
    """Read every source since its cursor (or `start` on the first pass), record each event, move the cursors.
    `alerts` and `incident` are the alerts connection and its settings, or `alerts` the list of (source, settings)
    `local.connect_alerts` gives for each source of `alerts:` (STK-3042 M1); `roles` the role register (the default pack's
    when not given), which names the agent that acts as Ops, the roles that may plan and the agents that take a plan's
    items; `cloud` and `box_settings` the Minter's; `rules_repo` the repository the rules are read from
    (`owner/name`), where a rule change is proposed; `control_issue` the key of the control issue (core.control); `keys`
    the team's keys.yml (evidence.rotation), its keys' rows left as they are when not given; `writes` which of the
    board's writes are on (core.policy `writes`, STK-2984), all five when not given, so the board's own `writes`
    decides; `spending` the spend connections (adapters.base `Spend`) whose bills the day's spend reading takes, read
    once a UTC day in the first pass of the day from prices.yml `run_hour_utc` (core.spend, STK-3008); `chats` the
    team chats (adapters.base `Notify`) and `notice` the rules of connections.yml `notify` (core.notify, STK-3037), pushed to at the end of the pass, with
    `jobs` the schedule's jobs (core.schedule), so a job that missed its time is pushed too (STK-3094); `lands` the
    zones' clones (runner.clones `Clones`), from which the pass lands the work the Reviewer passed of runs a board's own
    daemon started (core.lander `run_clones`, STK-3042 B23), before it posts the merge checks, and reads the heads a
    worker's run ended with, for a `run.committed` row (core.reactions `keep_heads`), and the files a worker's head
    carries outside its issue, which a hand-in's wake waits on (`keep_strays`); `inbox` each person's
    own board and what the stack's Inbox shows them, by which the pass keeps their board Inbox in step with the ledger
    (core.inboxes, STK-3042 B35), after the deploys; `seat_keys` the files of the seats' keys a lend moves agents
    with (core.seats `files`, MANDATELY_SEAT_TOKENS); `adopt` connections.yml's `board.adopt`: writes wait for the
    owner's `adopt` (core.adoption); `first` runs it as the first writing pass, the watch week and that wait set aside:
    `preview`, on a ledger it never writes; `cadence` the seconds between the starts of two passes
    (schedule.yml's `watch` cadence) and `began` the monotonic time this one started at, by which the pass says whether
    it fitted (core.passes); `pushed` what the board's stream signalled (core.push), against which the board events
    the pass reads are counted for `push_missed`.

    Every step reads one read of the ledger (core.reads `Shared`, STK-3484): `ledger` as it is when it is one already
    (the watch keeps one from pass to pass), else one made over it for this pass. Each step is timed, and a step with a
    cadence of its own in the schedule runs once per due time (core.passes)."""
    now = now or datetime.now(timezone.utc)
    ledger = reads.Shared.of(ledger)                    # one read of the ledger for every step of the pass
    steps = passes.Steps(ledger, now, jobs, policy.tz, cadence, began)
    lap = steps.lap
    _wire(board, forge, policy)                         # the rules' signature and the forge's links, on its connection
    board = rerun.gated(board, ledger)                  # a run after a sign-in failure waits for its proof
    register = core_roles.pack() if roles is None else roles
    sources: list[tuple[str, Board | Forge]] = [(n, s) for n, s in (("board", board), ("git", forge)) if s]
    if not sources:
        raise ValueError("watch needs a board, a git provider, or both")
    lap("read")
    projects.read_blocks(board, ledger, now)           # every project's block as the board holds it (STK-3081)
    events: list[Event] = []
    seeded: tuple[list[str], str | None] = ([], None)
    read_back: tuple[list[str], str | None] = ([], None)
    marked: tuple[list[str], list[str]] = ([], [])
    board_read, board_after = [], ledger.cursor("watch:board")
    unread = ledger.marks(UNREAD).get(UNREAD) if forge is not None else None
    for name, src in sources:
        since = ledger.cursor(f"watch:{name}")
        since = (since - OVERLAP) if since else start
        if name == "git" and since is not None and unread:
            since = min(since, datetime.fromisoformat(unread))
        if since is None:
            raise ValueError(f"first pass for {name}: give a start time (the baseline covers what came before)")
        new = name == "git" and ledger.cursor("watch:git") is None
        read = _read(src.events(since, now))
        events.extend(read)
        if name == "board":
            board_read = read
            events.extend(_run_ends(src, ledger, events))
            found, answered, failed = _reads(src, ledger, events, policy)
            events.extend(found)
            marked = (answered, failed)
        if name == "git":
            found, seeded = _last_deploys(src, since, ledger)
            events.extend(found)
            found, read_back = _past_reverts(src, since, ledger, new)
            events.extend(found)
    said = words.waiting(ledger, now)                   # the words given on the stack's page, as the board's comments
    events.extend(words.events(said, policy, ledger))   # a step's reply word, as the step.closed the board gives
    events.sort(key=lambda e: (e.at, 0 if e.source == "board" else 1))
    res = PassResult(read=len(events))
    gate = writing.Gate.of(board, policy, writes)       # every board write is asked of it (core.writing), first as the
    #                                                     files say, then with the control issue's levers (below)
    asking = gate.may("asks")                           # the asks the events raise, decided before the levers are read
    raised: list[tuple[Event, Verdict, Transition]] = []
    woken: list[tuple[str, str, str]] = []              # agents whose ask a reply on its sub-issue answered
    ships: list[tuple[Event, Transition]] = []
    echoes: list[echo.Echo] = []
    lap("record")
    intake.first_ran(policy, ledger, now)               # when the filing check first ran here (`before_rule`)
    phases.first_ran(policy, ledger, now)               # when a phase's own rows first ran here (`before_rule`)
    for e in events:
        if words.answered(e, ledger):                   # a step's reply from the page, its board reply read first
            continue
        e = commands.unsaid(e, policy, ledger)          # Mandately's own post: no reader takes a word from it
        e = deputies.stand_in(e, policy, ledger)        # a deputy's word, as its person's where it may count
        w = asks.relayed(e, policy, ledger)             # as the word readers take it: an agent's reply to an ask of
        #                                                 its role is that ask's word alone; the rest read all of `e`
        v = engine.decide(w, policy, ledger) if asking and e.source == "board" else None   # apply's
        t = engine.apply(w, policy, ledger, register)
        deputies.escaped(w, policy, ledger)             # a person sent back what a deputy passed: set it back
        if t is None:
            continue
        steps.heard(e.source, e.at)                     # its seconds from when it happened to its record (STK-4785)
        res.recorded += 1
        res.asks += t.verdict == "ask"
        res.disagreements += t.agrees is False
        if v is not None and v.needs and t.verdict == v.verdict == "ask" and t.rule == v.rule and t.agrees is not True:
            raised.append((w, v, t))
        tracked = asks.track(e, t, policy, ledger)      # an agent's ask, or a person's answer to one
        tools.heard(e, t, policy, ledger)               # an agent's call its run had no ledger for (`answer`)
        repeats.heard(e, policy, ledger)                # an escape line or a learning: a spell lifecycle.yml counts
        res.answered += bool(tracked and tracked.closed)
        woken += [k for k in [asks.woken(tracked, e)] if k is not None]
        intake.record(e, t, policy, ledger, res.intake, register)   # its issue's route, consent lines, the owner's inbox
        environment.heard(e, t, policy, ledger)           # an item's brief against the team's test command
        planned = plans.track(e, t, policy, ledger, register, res.intake)     # an agent's plan, on its request's row
        asks.replanned(planned, e, ledger)                # a new plan answers an ask to a role about its items
        plans.heard(e, t, policy, ledger, register)       # the Planner's draft, or a person's confirmation of it
        plans.mapped(e, t, policy, ledger, register)      # the Planner's matrix of a breakdown, on its issue's row
        phases.heard(e, policy, ledger)                   # a close note's watch list, which a phase's rows read
        environment.planned(planned, e.at, policy, ledger)        # its items' lines, one note on the request
        res.plan_checks += len(checks.track(e, t, planned, policy, ledger, register))   # the plan check
        res.reads += zoom.track(e, t, planned, policy, ledger, register)     # a read, when its depth or zoom reads it
        starts.heard(e, t, policy, ledger)                # an agent's mention of another agent expects its run
        twins.heard(e, t, ledger)                         # the keys its first line cites, for the twin note
        control.track(w, t, policy, ledger, register, control_issue)    # a lever word on the control issue
        personal.track(w, t, policy, ledger)            # `up` or `down` on a person's own box
        minter.track(w, t, policy, ledger)              # `box <hours>` on a change's issue: its test box stays up
        incidents.track(w, t, policy, ledger)           # `reset`, `start` or `wait` on a server's incident (STK-3347)
        incidents.heard(w, t, policy, ledger, control_issue)    # a person's note, triage, close or fix (STK-5767)
        echoes += echo.heard(w, t, policy, ledger, control_issue)     # a word said here for other issues
        ships.append((w, t))
    intake.kept(policy, ledger, now, res.intake)        # a release kept for its filing, once that lacks nothing
    intake.refiled(policy, ledger, now, res.intake)     # a released filing whose gap came from outside it (STK-6067)
    lap("control")
    words.taken(ledger, [name for name, _ in said])    # recorded: they wait no more
    core_steps.expire(ledger, now)                      # a step's Not now whose time came: back in its Inbox
    control.keep(control_issue, ledger)
    control.expire(control_issue, policy, ledger, now)  # a `pause until` that ran out: its `resume`, recorded once
    levers = control.levers(control_issue, ledger)
    adoption.record(levers.adopted, ledger, now)        # the owner's `adopt`: counts and time limits start here, once
    adoption.carry(ledger, now)                         # the changes the ledger inherited name their issue, once
    engine.keep_merge_times(policy, ledger, now)        # a change a revert reopened keeps its merge's time, once
    gate = gate.read(levers, ledger, adopt, first, _may_check(forge))  # the watch week and the `adopt` wait, as every
    #                                                                   writer outside the pass reads them too
    quiet = gate.quiet                                  # the forge's and the cloud's writes wait the same way
    res.levers = control.effects(levers, register, gate.declared or _may_check(forge) or
                                 getattr(cloud, "writes", False) is True, policy.tz, policy) + \
        ([adoption.WAITS] if gate.adopting else [])
    policy = control.applied(policy, levers)            # a `split`, `autorelease` or `pot` that stands, from here on
    shipping = gate.may("shipping") and shipper.may_ship(forge)
    every = gate.may("other")                           # the board's writes beyond the five: incidents, spend, ...
    lap("projects")
    wrote = projects.write(board, policy, ledger, now, every)  # lists, zooms and moves from the page
    res.unfiled += wrote.failed
    lap("checks")
    res.plan_checks += len(checks.sweep(policy, ledger, now, register))
    phases.settle(policy, ledger, now)                  # a phase that ends on its result ends once its rows say so

    def post(ref: str, text: str, who: list, ask: asks.Ask | None = None) -> tuple:
        return _post(ref, text, list(who), board, policy, ask, ledger)
    # the shift, before dispatch: an incident this pass opens (below) raises it on the next pass
    lap("shift")
    shifted = shift.run(policy, ledger, register, levers, now, board, post, every)
    res.shift, res.unfiled = shifted.lines, res.unfiled + shifted.failed
    lap("zoom")
    exceptions, res.exceptions = zoom.sweep(policy, ledger, now, register, levers)    # after the shift's steps
    lap("asks")
    for e, t in ships if shipping else ():
        shipper.heard(e, t, policy, ledger, forge)        # a person's `ship`, noted once
    asking = gate.may("asks")
    if gate.may("intake"):
        intake.post(res.intake, board, policy, ledger, register, post if asking else None, now)   # intake's
        #                                                 comments; a filing that lacks a part tells whoever filed it
    if asking:                                          # a matrix that lacks a column named since: one note each set
        for key, text in phases.lacking(policy, ledger, now):
            try:
                board.comment(key, text)
            except NotImplementedError:
                break
            except Exception as err:  # noqa: BLE001 - one refused note never stops the pass; it stands on the record
                res.unposted.append(f"{key}: the note on its matrix's columns: {err}")
    if gate.declared:
        for ref in sorted(_unanswered(ledger)):
            res.answered += _close(ref, policy, ledger)
    asks.closed_with_work(ledger)                       # an ask on work closed or cancelled since closes with it
    asks.closed_on_board(policy, ledger, now)           # an ask whose own issue a person closed on the board
    if asking:
        for row in asks.unposted(ledger):
            _retry(row, board, policy, ledger, now, res)
        for row in asks.on_page(ledger):                 # kept on the page: a row may say `inbox` now (STK-3557)
            _reread(row, board, policy, ledger, now, res)
        wakes = gate.may("asks", "runs")                # the `runs` capability's `wake`
        for work, agent, text in woken if wakes else ():     # the reply came on the ask's sub-issue
            try:
                board.wake(work, agent, text)
            except NotImplementedError:
                break
            except Exception as err:  # noqa: BLE001 - one refused wake never stops the pass
                res.unposted.append(f"{work}: waking the agent its ask's reply is for: {err}")
        if wakes:
            _tell(board, policy, ledger, register, now, res)    # a reply that answered nothing, or came late
        res.unposted += asks.mark_go(board, policy, ledger, now)    # a host session's `go`, on its item
        for e, v, t in raised:
            _ask(e, v, t, board, policy, ledger, now, res)
    lap("sent")
    if every:                                           # the calls agents' runs sent, run as each agent's tool would
        res.unposted += tools.answer(board, policy, ledger, register, control_issue, now)
    lap("closing")
    if every:                                             # each merge on its work's row, before the time limits: work
        closing.settle(policy, ledger, now)               # whose change merged no longer waits for its review
    lap("timeouts")
    if gate.may("timeouts") or gate.may("dispatch"):    # the holds in front of the asks below and the wakes
        timeouts.note(policy, ledger, now, levers)        # of the states' limits (core.reactions), on the ledger
    if gate.may("timeouts"):
        reactions.limits_first(policy, ledger, now)      # a state's asks count from its limits' first run
        _timeouts(board, policy, ledger, now, res, levers)
        _limit_replies(board, policy, ledger, register, now, res)     # `continue`, `park` or `cancel` on one
    lap("asks")
    if asking:
        posted, unposted = checks.post(post, policy, ledger, now)   # this pass's findings, and any an earlier one kept
        res.posted, res.unposted = res.posted + posted, res.unposted + unposted
        posted, unposted = zoom.post(exceptions, post, policy, ledger, now, every)  # the exceptions', after the checks'
        res.posted, res.unposted = res.posted + posted, res.unposted + unposted
    lap("closing")
    if every:                                             # the board follows the work that landed, before dispatch
        got = closing.run(board, policy, ledger, now)
        res.landed, res.unfiled = got.closed, res.unfiled + got.failed
    if every:                                             # each word said elsewhere, on the issues it names
        res.unfiled += echo.post(echoes, board, ledger, now)
    lap("delegation")
    if every:
        res.delegation = delegation.run(board, policy, ledger, now, levers.held is not None or levers.mode != "run",
                                        post)
    if every:                                            # a plan's paid step: the pot, the Reviewer or the owner
        res.spends = delegation.spends(board, policy, ledger, now, levers.held is not None or levers.mode != "run",
                                       post)
        res.unfiled += res.spends.failed
    if asking:                                           # work filed as expedite: one release ask at once (B45)
        fast = delegation.expedite(board, policy, ledger, now, post)
        res.delegation.asked += fast.asked
        res.delegation.failed += fast.failed
    acts = gate.allowed(("asks", "dispatch"))           # the writes the reactions' actions may make
    dispatching = gate.may("dispatch")
    lap("reactions")
    if asking:                                           # the rows that ask: host work released work waits on (B49)
        _reacted(res, reactions.run(board, policy, ledger, register, now, "ask", acts, levers, control_issue, post))
    lap("appetite")
    if dispatching or asking:                            # before dispatch: the run past the budget never starts
        fed = appetite.run(post, policy, ledger, now, register, holding=dispatching, asking=asking)
        res.held, res.posted, res.unposted = fed.held, res.posted + fed.posted, res.unposted + fed.unposted
        back = phases.again(board, post, policy, ledger, now, register, holding=dispatching, asking=asking)
        res.held, res.posted, res.unposted = res.held + back.sent, res.posted + back.posted, res.unposted + back.failed
        #                                                 work sent back to a phase: held, its planner woken, asked
    lap("runs")
    timeouts.end(policy, ledger, now)                   # a run no end was seen for past its limit, on every pass
    if lands is not None and board is not None and not quiet:   # the heads a worker's run ended with, from the clones
        repos = list(forge.repos) if forge is not None else []
        res.unlifted += reactions.keep_heads(lands, repos, board, policy, ledger, now)
        res.unlifted += reactions.keep_strays(lands, repos, board, policy, ledger, now,
                                              gate.may("dispatch"))    # what a hand-in's wake waits on
    # the seats' usage limits, recorded on every pass; with dispatch on, the lends and the runs a limit stopped
    held = seats.run(gate.board_for("dispatch"), policy, ledger, now, seat_keys)
    res.levers += held.lines + [f"{why}. Tried again on the next pass." for why in held.failed]
    res.rerun += held.rerun
    # the runs earlier assignments and mentions should have started, before this pass gives more (core.starts)
    lap("dispatch")
    started = starts.settle(board, policy, ledger, now, gate.may("dispatch", "runs", held_by=("stop", "pause")))
    res.not_started, res.restarted = started.missed, started.retried
    if dispatching:
        ran = control.cancel_runs(board, policy, ledger, control_issue, levers, now)
        res.cancelled, res.rerun = ran.cancelled, res.rerun + ran.rerun
        res.levers += [f"{why}. Tried again on the next pass." for why in ran.failed]
        # the rows that move or wake: an `after` that came, a run that ended, a review that asks for changes, an entry,
        # a state's limit, an open ask's reminder
        lap("reactions")
        _reacted(res, reactions.run(board, policy, ledger, register, now, "wake", acts, levers, control_issue, post))
        heals.settle(policy, ledger, now, board)          # a heal's command a person said `go` to, and its run's end
        back = reactions.again(board, policy, ledger, now, levers)    # the runs a released hold cancelled, again
        res.rerun += back.rerun
        res.levers += [f"{why}. Tried again on the next pass." for why in back.failed]
        lap("dispatch")
        if gate.may("dispatch", "runs", held_by=("stop",)):
            res.assigned, res.unassigned = dispatch.run(board, policy, ledger, register, now, levers, shifted.shift,
                                                        control_issue)
    res.unassigned += started.failed
    if dispatching:
        res.unassigned += environment.post(board, ledger)  # the plans' environment notes (core.environment)
    lap("incidents")
    each = alerts if isinstance(alerts, list) else [(alerts, incident)] if alerts is not None else []
    for source, conf in each:
        got = incidents.run(source, conf or incidents.Settings(source.name), register, board, policy, ledger, now,
                            post, every, start=start)       # each source of `alerts:` on its own (M1)
        res.incidents += got.filed
        res.unfiled += got.failed
    # the incidents people opened, filed as the first alerts source's are, and the issues they closed
    got = incidents.people(register, board, policy, ledger, now, post, every,
                           next((c for _, c in each if c is not None), incident))
    res.incidents, res.unfiled = res.incidents + got.filed, res.unfiled + got.failed
    lap("spend")
    res.unfiled += spend.run(board, policy, ledger, now, post, every, sources=spending)
    lap("rotation")
    if keys is not None and steps.due("rotation"):        # a caller that read no keys.yml retires no key
        res.unfiled += rotation.run(board, policy, ledger, now, post, every, keys)
    lap("stays")
    if steps.due("stays"):
        res.unfiled += projects.stays(board, policy, ledger, now, post, every)   # past a stage's `stay`
    lap("proposals")
    if steps.due("proposals"):
        res.proposals = proposals.run(policy, ledger, None if quiet else forge, rules_repo, now)   # the same word, again
    lap("lands")
    if lands is not None and not quiet:                   # the Lander's land, before the checks read the changes
        res.lands = lander.run_clones(forge, lands, policy, ledger, now)
        res.unlanded = list(res.lands.failed)
    whole = gate.board_for("other")                     # the board for its writes beyond the five
    if whole is not None:                               # a land the Lander refused, said on its issue once
        _, untold = lander.tell(whole, policy, ledger, register, post if asking else None, now)   # and asks a
        #                                                 person once to land what the git connection may not push
        res.unlanded += untold
    lap("merge-check")
    if _may_check(forge) and not quiet and steps.due("merge-check"):
        judged = _checks(forge, policy, ledger, res, whole, gate.board_for("asks"), now)
        if judged is not None:                            # the Integrator's merges (STK-2689)
            got = integrator.run(forge, whole, judged[0], judged[1], policy, ledger, register, now,
                                  post if asking else None)
            res.merged, res.integrator, res.unmerged = got.merged, got.woken, got.failed
            mainline.tell(whole, judged[0], policy, ledger, register, now, judged[2])     # a red that stayed, a flake
            res.unchecked += judged[2].failed
    lap("steward-canary")
    if steps.due("steward-canary"):
        res.canary = steward.canary(whole, policy, ledger, now, control_issue, every)
        res.unfiled += res.canary.failed
    lap("shipping")
    if shipping:                                          # the Shipper's deploys (STK-2689)
        shipped = shipper.run(board, forge, policy, ledger, now, post, register)
        res.shipped, res.unshipped = shipped.dispatched, shipped.failed
    lap("deputies")
    if board is not None:                               # a decline a deputy said before the watch read it, once an ask
        deputies.catch_up(board, policy, ledger, now)
    lap("inboxes")
    if inbox is not None and every and steps.due("inboxes"):   # each person's board Inbox, after the asks
        try:
            res.inboxes = inboxes.run(board, inbox, policy, ledger, now)
            res.unkept = list(res.inboxes.failed)
        except Exception as err:  # noqa: BLE001 - the keeper's pass must not keep the cursors from moving
            res.unkept = [f"the Inbox keeper stopped: {err}"]
    lap("boxes")
    if cloud is not None and not quiet and steps.due("boxes"):
        try:
            res.boxes = minter.run_once(ledger, whole, forge, cloud, box_settings, now, policy, register)
            personal.run_once(policy.boxes, ledger, whole, cloud, box_settings, now, res.boxes)
        except Exception as err:  # noqa: BLE001 - the Minter's pass must not keep the cursors from moving
            res.boxes = minter.BoxResult(errors=[f"the test boxes' pass stopped: {err}"])
    lap("cursors")
    queue.seen(ledger, jobs, now)                         # since when each job is in the schedule: one never run is late
    for repo in seeded[0]:
        ledger.set_mark(f"{SEEDED}{repo}", now.isoformat())
    if seeded[1]:
        res.unfiled.append(seeded[1])
    for repo in read_back[0]:
        ledger.set_mark(f"{REVERTS}{repo}", now.isoformat())
    if read_back[1]:
        res.unfiled.append(read_back[1])
    for key in marked[0]:                                 # read once: what the board answered is on the ledger
        ledger.set_mark(f"{READ}{key}", now.isoformat())
    res.unfiled += marked[1]
    push.keep(ledger, pushed, board_read, board_after, now)    # what the stream missed of what the pass read
    for name, _ in sources:
        ledger.set_cursor(f"watch:{name}", now)
    left = forge.unread_from() if forge is not None else None    # the window the forge left unread outlives it
    if (left.isoformat() if left is not None else None) != unread:
        ledger.set_mark(UNREAD, left.isoformat() if left is not None else None)
    lap("health")                                         # after the cursors: this pass is the watch's last
    try:
        res.findings = health.keep(policy, ledger, now, jobs or None, register)
        res.failed_heals = heals.verify(policy, ledger, register, now, board)
    except Exception as err:  # noqa: BLE001 - a reader that fails must not stop the pass; the next one tries again
        res.unfiled.append(f"the findings were not kept on the ledger: {err}")
    try:
        res.unfiled += repeats.run(board, policy, ledger, now, every)   # a kind back so often: one request
    except Exception as err:  # noqa: BLE001 - as the findings: the next pass reads it all again
        res.unfiled.append(f"no request was filed for the findings that keep coming back: {err}")
    lap("notices")
    if chats:                                             # after the cursors: what this pass recorded, and nothing of
        ledger.fresh()                                    # the marks `mand health --push` set since this pass began
        res.notices = notify.run(chats, notice or notify.Settings(), policy, ledger, now, every, jobs)
        res.unfiled += res.notices.failed                 # its own silence, which a pass outside the watch tells
    lap("needs")
    try:
        needs_you.keep(policy, ledger, now, control_issue)    # whom each open row waits on, as this pass left it
    except Exception as err:  # noqa: BLE001 - as the findings: the pass keeps its record, the next pass writes them
        res.unfiled.append(f"whom each open row waits on was not kept: {err}")
    res.steps = steps.end(res.read, res.recorded)     # with what it recorded and the chain's check over it
    if os.environ.get("MANDATELY_CHECK_SHARED"):          # the tests: the pass's read is the store's, every pass
        differs = ledger.differs()
        if differs:
            raise AssertionError(f"The pass's read of the ledger differs from the store: {differs}")
    return res


def preview(policy, ledger: Ledger, board=None, forge=None, now: datetime | None = None, adopted: bool = False,
            **pass_args) -> adoption.Pass:
    """The first writing pass on `ledger` at `now` (core.adoption's docstring, step 1), on an adoption `Draft` with
    every write `Kept`: as it runs now, or with `adopted`, as it runs once the team adopted at `now`. `pass_args` go to
    `run_once` as the watch gives them (roles, control_issue, writes, keys, ...). The ledger is never written. It is
    the watch's, not core.adoption's, so adoption, which the pass reads, never imports the pass (STK-3765)."""
    now = now or datetime.now(timezone.utc)
    draft = adoption.Draft(ledger)
    if adopted and adoption.at(draft) is None:
        draft.set_mark(adoption.MARK, now.isoformat())
    kept = [adoption.Kept(c, name) for c, name in ((board, "board"), (forge, "git")) if c is not None]
    b = next((k for k in kept if k._connection == "board"), None)
    f = next((k for k in kept if k._connection == "git"), None)
    run_once(policy, draft, b, f, now=now, first=True, **pass_args)
    return adoption.read(draft, kept)


def _read(it: Iterable[Event]) -> list[Event]:
    return list(it)


def _run_ends(board, ledger: Ledger, read: list[Event]) -> list[Event]:
    """The ends the board gives for its runs the ledger holds with none (the module docstring's "A run's end is asked
    for until it is recorded"): the open ones and those the time limit ended, but the ends this pass's window read
    already. None from a board without the `runs` capability."""
    if not offers(board, "runs"):
        return []
    units = [r.id.removeprefix("board:") for r in peek(ledger, "run")
             if r.id.startswith("board:") and (r.closed is None or (
                 "timeout_close" in r.data and "outcome" not in r.data))]
    have = {e.id for e in read}
    return [e for e in board.run_ends(units) if e.id not in have] if units else []


def _reads(board, ledger: Ledger, read: list[Event], policy: PolicySet | None = None
           ) -> tuple[list[Event], list[str], list[str]]:
    """What the board gives for each open issue whose row lacks one of MARKS or its ROUTE (the module docstring's "An
    issue whose row lacks"), READS of them at most, each once: (the events it gave; the keys it answered for, an event or no such
    issue, marked once the pass recorded them; a line for each read that failed, read again on the next pass). An issue
    is left to its event when this pass's read holds a new one that carries the marks. With `policy`, each open stray
    in the owner's Inbox (core.intake `open_strays`) is read too, on every pass and READS at most, never marked: who
    holds it is the board's, and an unassignment Multica keeps no entry for reaches the ledger only so (STK-4118, STK-151
    on `mand health` as assigned to the owner days after it was not); its read is kept only when the board's holder
    differs from the row's, so a quiet pass records nothing. Nothing without a board."""
    if board is None:
        return [], [], []
    done = ledger.marks(READ)
    lacking = [r.id.removeprefix("board:") for r in ledger.rows(kind="request", open_only=True)
               if r.closed is None and r.id.startswith("board:") and "/" not in r.id
               and (any(k not in r.data for k in MARKS) or ROUTE not in r.data)
               and f"{READ}{r.id.removeprefix('board:')}" not in done]
    held = {r.id.removeprefix("board:"): (r.data.get("assignee"), r.data.get("assignee_type"))
            for r in (intake.open_strays(policy, ledger) if policy is not None else [])}
    strays = [k for k in held if k not in lacking][:READS]
    if not lacking and not strays:
        return [], [], []
    waiting = set(lacking)
    coming = {e.ref for e in read if e.source == "board" and e.ref in waiting and all(k in e.data for k in MARKS)
              and not any(t.event == e.id for t in ledger.transitions(f"board:{e.ref}"))}
    events, answered, failed = [], [], []
    for key in [k for k in lacking if k not in coming][:READS] + strays:
        try:
            got = board.issue(key)
        except Exception as err:  # noqa: BLE001 - an issue the board could not read never stops the pass
            failed.append(f"{key}'s " + ("holder, as a stray in the owner's Inbox" if key in strays else
                                         "start date and metadata, which its row lacks") +
                          f": {err}. Read again on the next pass.")
            continue
        if key not in strays:
            answered.append(key)
        if got is not None and (key not in strays or (got.data.get("assignee"), got.data.get("assignee_type")) !=
                                held[key]):     # a stray's read is recorded only when its holder changed
            events.append(got)
    return events, answered, failed


def _last_deploys(forge, before: datetime, ledger: Ledger) -> tuple[list[Event], tuple[list[str], str | None]]:
    """Each deploy stream's last success before this pass's window, for each repository the ledger was never seeded
    with (the forge's `last_deploys` capability, STK-3042 B41): a watch adopted after the team's last deploy, or a ledger
    that started empty, then knows what is shipped, and the Shipper never owes the whole history. The events, and (the
    repositories read, marked once the pass recorded them; why the read failed, tried again on the next pass)."""
    if not offers(forge, "last_deploys"):
        return [], ([], None)
    try:
        found = forge.last_deploys(before, [k.removeprefix(SEEDED) for k in ledger.marks(SEEDED)])
    except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass moving its cursors
        return [], ([], f"the last deploys before the watch's window: {err}. Read again on the next pass.")
    return [e for evs in found.values() for e in evs], (sorted(found), None)


def _past_reverts(forge, before: datetime, ledger: Ledger, new: bool = False
                  ) -> tuple[list[Event], tuple[list[str], str | None]]:
    """The reverts of each repository not yet read back that reached its default branch before this pass's window (the
    forge's `past_reverts` capability, STK-5268), as the change.reverted events for a change the ledger holds and has
    not recorded reverted by that change, and (the repositories read, marked once the pass recorded them; why the read
    failed, tried again on the next pass). A first pass (`new`) reads none back and marks every repository read."""
    if not offers(forge, "past_reverts"):
        return [], ([], None)
    done = [k.removeprefix(REVERTS) for k in ledger.marks(REVERTS)]
    left = [r for r in forge.repos if r not in done]
    if new or not left:
        return [], (left, None)
    try:
        found = forge.past_reverts(before, done)
    except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass moving its cursors
        return [], ([], f"the reverts before the watch's window: {err}. Read again on the next pass.")
    out = []
    for e in (e for evs in found.values() for e in evs if e.kind == "change.reverted"):
        row = ledger.get(f"{e.source}:{e.ref}")
        if row is not None and row.kind == "land" and row.data.get("reverted_by") != e.data.get("by"):
            out.append(e)
    return out, (sorted(found), None)


def _may_check(forge: Forge | None) -> bool:
    """Could this forge take a merge check? A forge whose writes are off is never asked, and its open changes are not
    read. The forge's own: the board's writes are the gate's (core.writing)."""
    return forge is not None and forge.writes is not False


def _checks(forge: Forge, policy: PolicySet, ledger: Ledger, res: PassResult, board: Board | None = None,
            asker: Board | None = None, now: datetime | None = None
            ) -> tuple[list[dict], list[dict], mainline.Result] | None:
    """Post the merge check on each open change whose check differs from the last one posted for it, ask the role of
    the review state each head commit waits at, its work moved back to that state first when a push its reviews do not
    carry left it in a later one (core.engine `back_to`), and, with the board's asks on (`asker`), post the ask each
    check forms on its change's issue (`_check_asks`). Before it judges them, the pass moves main's own checks on the
    ledger (core.mainline), takes out of each change the files whose content equals its base's tip (`_net`), and keeps
    on each change's row which of its heads hold the same change (core.engine `note_change`). The open changes, those
    whose posted check is `success` at their head (core.integrator), and what the pass read of main; None when the
    forge did not read or take them."""
    try:
        changes = forge.open_changes()
    except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass moving its cursors
        res.unchecked.append(f"open changes: {err}")
        return None
    main = mainline.run(forge, changes, policy, ledger, now or datetime.now(timezone.utc))
    changes = [_net(forge, c, main.heads.get(c["repo"]), res) for c in changes]
    passing: list[dict] = []
    judged: list[tuple[dict, gate.Check]] = []
    posted = ledger.marks("check:")
    now = now or datetime.now(timezone.utc)
    for c in changes:
        ref, sha = c["ref"], c.get("sha")
        if not sha:
            continue
        before = len(res.unchecked)
        files = _files(forge, c, policy, res, ledger)
        if files is False:                      # what the check needs was not read: it is judged on the next pass
            _judged(ref, sha, "", UNJUDGED, ledger, now, res.unchecked[before:][-1:], fresh=True)
            continue
        row = ledger.get(f"git:{ref}")
        # A file the forge listed without its diff counts by its lines, read from git, not by its blob, which moves
        # whenever main changes it elsewhere: GitHub left the patch of mandately#684's tests/test_site.py out behind
        # 14 site pages of 84 KB each, and the look was asked again at 3 of Mandately's merges of main (STK-5197).
        shown = _patched(forge, c, c.get("files") or [])
        mine = _echoed({**c, "files": shown} if shown else c, row)
        noted = engine.note_change(row, sha, engine.change_of(mine, policy), mine, policy)
        if minter.keep_seen(row, c) or noted:   # what health and autogo read the box check's key from (STK-5021)
            ledger.put(row)
        check = gate.merge_check(ref, list(c.get("paths") or []), policy, ledger, c.get("issue"), c.get("author"),
                                 c.get("issue_from") or "title", sha, files=files,
                                 main_red=main.red.get(c["repo"], ()), diff=_files_url(forge, ref),
                                 listed=minter.listed(c))
        asked = (sha, *engine.kept(row, sha, "review", policy))     # asked once for a change, not once per update
        if check.review is not None:            # a push its reviews do not carry: the work back where the check waits
            engine.back_to(check.review.issue, check.review.state, ref, sha, now, reactions.BOT, policy, ledger)
        if check.review is not None and offers(board, "runs"):    # `board`: the gate's, None while it skips `other`
            _request_review(check.review, board, policy, ledger, res, asked, now)
        if check.steward is not None and offers(board, "runs"):
            _request_steward(check.steward, board, policy, ledger, res, asked)
        judged.append((c, check))
        mark = _mark(sha, check.conclusion, check.summary.splitlines()[0] if check.summary else "",
                     forge.check_kind)
        if posted.get(f"check:{ref}") == mark:
            passing += [c] if check.conclusion == "success" else []
            _judged(ref, sha, check.conclusion, check.why, ledger, now, box=check.box, then=check.then)
            continue                            # posted already: nothing changed
        try:
            forge.check(c["repo"], sha, check.conclusion, check.summary)
        except (WritesOff, NotImplementedError):
            return None                         # writes are off, or this forge cannot write: nothing changes
        except Exception as err:  # noqa: BLE001 - a post the forge refused is tried again on the next pass
            res.unchecked.append(f"{ref}: {err}")
            continue
        res.checks += 1
        ledger.set_mark(f"check:{ref}", mark)
        _judged(ref, sha, check.conclusion, check.why, ledger, now, box=check.box, then=check.then)
        passing += [c] if check.conclusion == "success" else []
    if asker is not None:
        _check_asks(judged, {c["ref"] for c in changes}, asker, policy, ledger, now, res)
    open_refs = {f"check:{c['ref']}" for c in changes}
    for name in posted.keys() - open_refs:      # merged or closed: its mark goes with it
        ledger.set_mark(name, None)
    for prefix in ("review:", "steward:"):
        for name in ledger.marks(prefix).keys() - {f"{prefix}{c['ref']}" for c in changes}:
            ledger.set_mark(name, None)
    return changes, passing, main


UNJUDGED = "unjudged"        # a head the merge check could not judge: what it needs was not read (`_files`)


def _judged(ref: str, sha: str, conclusion: str, why: str, ledger: Ledger, now: datetime, error: list[str] = (),
            fresh: bool = False, box: dict | None = None, then: str = "") -> None:
    """Keep on the change's row what its posted merge check says at its head (`data.judged`: the head, the conclusion,
    the reason, core.gate `Check.why`, and since when), anew only when one of the three changes, so the time a change
    has stood at one verdict is on the ledger for its clocks (core.reactions `change.waits`). `fresh`: only for a head
    with nothing kept yet (`unjudged`, with the pass's line, `error`). A change with no row yet keeps nothing. `box`:
    the check's box part (core.gate `box_part`), kept beside them and moved in place, its time left as it stands, so a
    merge says what the check required at its head (STK-3280); `then`, what it waits for once the box passes (core.gate
    `Check.then`), likewise. The same judgment again after a word or an answer the reactions wait on (core.reactions
    `overtaken`) keeps when (`at`), so they read it from then on, its `since` left as it stands (STK-4933)."""
    row = ledger.get(f"git:{ref}")
    j = (row.data.get("judged") or {}) if row is not None else {}
    if row is None or (fresh and j.get("sha") == sha):
        return
    if (j.get("sha"), j.get("conclusion"), j.get("why")) == (sha, conclusion, why):
        moved = box is not None and j.get("box") != box or j.get("then", "") != then
        if box is not None:
            j["box"] = box
        if then:
            j["then"] = then
        else:
            j.pop("then", None)
        if reactions.overtaken(row, j, ledger) is not None:
            j["at"], moved = now.isoformat(), True
        if moved:
            ledger.put(row)
        return
    row.data["judged"] = {"sha": sha, "conclusion": conclusion, "why": why, "since": now.isoformat(),
                          **({"box": box} if box is not None else {}), **({"then": then} if then else {}),
                          **({"error": error[-1].split(": ", 1)[-1]} if error else {})}
    ledger.put(row)


def _files_url(forge: Forge, ref: str) -> str | None:
    """The address of change `ref`'s diff on the forge (its declared `files_url`), which a word's ask names; None from
    a forge without one (the contract's default), or when it gave none."""
    try:
        return forge.files_url(ref)
    except Exception:  # noqa: BLE001 - an ask without the link is still the ask
        return None


def _net(forge: Forge, c: dict, base: str | None, res: PassResult) -> dict:
    """Change `c` less the files whose content at its head equals its base branch's tip `base` (the forge's
    `same_as_base`): what it changes against main now. The forge lists a pull request's files against the commit it
    parted from its base at, so a change behind its base still shows files main has since taken as they are: they
    failed its consent and asked for the owner's go (STK-3403). Unchanged from a forge that cannot say, when main was
    not read, and, with a line in the pass result, when the compare failed: it is then judged whole."""
    try:
        return minter.net(forge, c, base)       # the Minter's clean update reads the change the same way (STK-4049)
    except Exception as err:  # noqa: BLE001 - judged whole, as before
        res.unchecked.append(f"{c['ref']}: could not compare it with its base's tip, so every file is judged: {err}")
        return c


def _echoed(c: dict, row) -> dict:
    """Change `c` with the files the Lander found to be copies of main at the head it landed (core.lander `_echoes`,
    kept in `landed_for`) named for its fingerprint (core.engine `MAIN_ECHOES`), while that head is its head (K36)."""
    echoes = engine.echoes_at(row, c.get("sha"))
    return {**c, engine.MAIN_ECHOES: echoes} if echoes else c


CHECK_RULE = "check.ask"     # the rule a word's ask the merge check forms is kept under on its row
AGAIN = ":again:"              # a merge check ask asked again once another ask moved it (`_anew`)


def _check_asks(judged: list[tuple[dict, gate.Check]], open_refs: set[str], board: Board, policy: PolicySet,
                ledger: Ledger, now: datetime, res: PassResult) -> None:
    """Post the ask each merge check forms (`check.ask`: a word its rules need, the owner's `go` on a held path, the
    consent lines it misses, or the look of host-session work, gate `_host_look`, whose row keeps its replies and the
    mark `look`, so a reply is read as an agent's look is) on its change's issue, through the ask rows (core.asks), so
    it reaches the people who give it and their Inbox, not only the check's text (STK-3313: #1487 waited hours with its
    `go` ask in GitHub alone). Once each (`check.once`): a word's at each head commit, a consent ask for each set of
    missing lines. An open one closes when its change closes or no longer waits for it: answered when the word came,
    `held` by a `hold` (a consent ask's only word: a `go` changes nothing there), else `moved`.

    A word's ask for a change asked before, on a new diff, is asked on the ask issue the last asking filed, as the
    control plane's gate did (cp/asks.py:203-247 `open_child`, :221-222 and :242-243; gate/gatekeeper.py:447-472
    `ask_target`): moved out of done or cancelled, given to the one person again, and one more comment that opens with
    why it is asked again (`_again`, gate/gatekeeper.py:419-420). Each asking keeps its own row, pointing at that one
    issue (`again_on`), so each answer is recorded. A no or a closed ask issue leaves the change waiting until such a
    new diff, never asked again at the same one (gate/gatekeeper.py:787-811 `reask_due`, STK-2053;
    cp/intake.py:1720-1723).

    A change that names no issue is asked on an ask issue under the control issue (core.control), the departure's ship
    ask's place (core.shipper), so it reaches the person: the control plane had no such ask (a person's pull request
    that named no issue failed its check, gate/gatekeeper.py:3477-3500 `person_stray`). A word said on that ask issue
    is for that change alone (core.engine `_for`), and is read there, never on the control issue (`_heard_on`). With no
    control issue it keeps its ask in its check."""
    want: dict[str, tuple[asks.Ask, Event, str, list[str], str | None]] = {}    # change -> (its ask, on its issue;
    #                                               raised by; rule; a consent ask's lines, gate `lines_of`; its head)
    under = control.at_issue(ledger)
    for c, check in judged:
        issue = gate.counted(c.get("issue"), c.get("issue_from") or "title")
        if not issue and check.conclusion != "failure":
            issue = under                       # names none: under the control issue, when there is one
        if check.ask is not None and check.once and issue:
            raised = _anew(issue, Event("git", "check.ask", now, c["ref"], asks.ASKER,
                                        id=f"check:{c['ref']}:{hashlib.sha256(check.once.encode()).hexdigest()[:12]}"),
                           ledger)
            want[c["ref"]] = (replace(check.ask, ref=issue, merges=c["ref"]), raised,
                              gate.CONSENT_RULE if check.conclusion == "failure" else CHECK_RULE, gate.lines_of(check),
                              c.get("sha"))
    seen = {c["ref"] for c, _ in judged}
    for row in [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.data.get("change")]:
        change = str(row.data["change"])
        stands = change in want and asks.row_id(want[change][0].ref, want[change][1]) == row.id
        if change in open_refs and (change not in seen or stands) and not _held(row, policy, ledger):
            continue                            # still asked, or its change was not judged this pass
        _settle_check_ask(row, change, change in open_refs, policy, ledger, now)
    for ref, (ask, raised, rule, lines, sha) in want.items():    # a consent ask keeps its lines, for a `widen` to write
        got = ledger.get(asks.row_id(ask.ref, raised))
        if got is not None:
            if lines and got.closed is None and not got.data.get("lines"):     # asked before asks kept their lines
                got.data["lines"] = lines
                ledger.put(got)
            continue                            # asked once already: at this head, or for these lines
        if rule == CHECK_RULE and any(r.data.get("needs") == ask.needs and not r.data.get("replies")
                                      and (ask.ref != under or r.data.get("change") == ref)
                                      for r in asks.waiting(ask.ref, ledger)):
            continue                            # one ask for the word on the issue is enough (under the control
            #                                     issue, one for each change)
        asked = raised.data.get("base") or raised.id       # the check's own asking, of which `raised` is anew
        # the merge check's earlier askings of the word about the change that reached someone (posted, not
        # withdrawn), oldest first: each was at an earlier diff, since one at this diff is asked once (`check.once`)
        before = sorted((r for r in ledger.rows(kind="ask") if r.data.get("change") == ref
                         and r.data.get("rule") == CHECK_RULE and r.data.get("needs") == ask.needs
                         and r.state not in ("unposted", "withdrawn")), key=lambda r: r.opened) \
            if rule == CHECK_RULE else []
        if before:                              # asked before, at an earlier diff or moved by another ask: again, on
            child = next((str(r.data["child"]) for r in reversed(before) if r.data.get("child")    # the same ask issue
                          and r.refs[0] == f"board:{ask.ref}"), None)
            # its question opens with why, naming the head, so core.health `_asked_again` never reads it as one a
            # person answered at an earlier one (STK-5112), as the shipper's `_asked_before` and the ask tool's do
            same = any(asks.raised_by(r) == asked for r in before)
            ask = replace(ask, what=f"{_again(ask, policy, same, sha)} {ask.what}", again_on=child)
        data = {"change": ref, **({"lines": lines} if lines else {}), **({"base": asked} if asked != raised.id else {}),
                **({"again_on": ask.again_on} if ask.again_on else {}),
                **({asks.LOOK: True, "replies": ask.replies, "what": ask.what} if ask.needs == "test" else {})}
        row, why = asks.post(ask, raised, rule, now, lambda key, text, who, a=None: _post(key, text, list(who), board,
                                                                                         policy, a, ledger),
                             ledger, data=data)
        if row is None:
            return                              # the board does not write: the next pass asks
        res.posted += why is None
        res.unposted += [f"{ask.ref}: {why}"] if why else []


def _anew(issue: str, raised: Event, ledger: Ledger) -> Event:
    """`raised`, the merge check's asking of a word, or a new asking of it once another ask about the change moved its
    row, unanswered (`_settle_check_ask`): a change that waits on a person's word keeps an open ask. Ported from the
    control plane, which re-asked a go ask that waited on nobody (policy/lifecycle.yml:622, `cp:go_due` unless
    `go_unasked`, STK-2797); on 2026-11-19 mandately#416's go ask moved for a consent ask and was never asked again."""
    work = ledger.get(f"board:{issue}")
    if work is not None and work.closed is not None:
        return raised                           # an issue that closed asks nothing again (asks.closed_with_work)
    n, ev = 0, raised
    while (got := ledger.get(asks.row_id(issue, ev))) is not None and got.state == "moved":
        n += 1
        ev = replace(raised, id=f"{raised.id}{AGAIN}{n}", data={**raised.data, "base": raised.id})   # asked anew
    return ev


def _again(ask: asks.Ask, policy: PolicySet, moved: bool = False, head: str | None = None) -> str:
    """What a word's ask asked again on a new diff opens its question with (`shape.what`), naming the new head: the
    control plane's "Asked again: no `go` carries to this new head (a go carries over only a clean rebase with the same
    patch-ids)" (gate/gatekeeper.py:419-420, the line under its question, which named the head: :416 "at head
    `ae51fce1`"), by what classes.yml `update_keeps` carries; or, `moved`, at the same diff once the ask another one
    moved is wanted again (`_anew`). Each asking's question then differs from one a person answered before, so core.health
    `_asked_again` passes it by (STK-5112); a row asked before this kept the line in its `why`."""
    word, at = asks.word(ask.needs), f" at `{head[:7]}`" if head else ""
    if moved:
        return f"Asked again{at}: another ask about this change closed, and it still waits for a `{word}`."
    keeps = (f"A `{word}` carries over only an update that adds and removes the same lines." if word in
             policy.update_keeps else f"A `{word}` counts only at the commit it was given at (classes.yml "
                                      "`update_keeps`).")
    return f"Asked again{at}: the change has a new commit, and no `{word}` carries to it. {keeps}"


def _heard_on(row: Row, ledger: Ledger) -> str | None:
    """The issue whose words answer the merge check's ask `row`: its work issue, where a word said on its ask issue is
    recorded too (core.engine `_for`); but for a change that names no issue, asked under the control issue, its own
    ask issue alone, since a word on the control issue is a lever there (core.control), never this change's: None
    while that ask issue is not filed yet."""
    work = row.refs[0].removeprefix("board:") if row.refs else None
    if row.data.get("change") and work is not None and work == control.at_issue(ledger):
        return str(row.data["child"]) if row.data.get("child") else None
    return work


def _held(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Did a person it asks say `hold` on the issue of the consent ask `row` since it was asked?"""
    if row.data.get("rule") != gate.CONSENT_RULE or not asks.readable(row):
        return False
    by = asks.reply(row.refs[0].removeprefix("board:"), row.data["needs"],
                    datetime.fromisoformat(row.data["waiting_since"]), policy, ledger, raised=asks.raised_by(row))
    return by is not None and by.rule == "command.hold"


def _settle_check_ask(row: Row, change: str, still_open: bool, policy: PolicySet, ledger: Ledger,
                      now: datetime) -> None:
    """Close the merge check's ask `row` (`_check_asks`): its change closed, or no longer waits for it."""
    heard = _heard_on(row, ledger)
    by = asks.reply(heard, row.data["needs"], datetime.fromisoformat(row.data["waiting_since"]), policy,
                    ledger, raised=asks.raised_by(row)) if heard and asks.readable(row) else None
    if by is not None and row.data.get("rule") == gate.CONSENT_RULE and by.rule != "command.hold":
        by = None                               # a `go` or a `release` widens no consent
    if by is not None and row.state == "open":
        asks.answered(row, by, ledger)
    elif by is not None:
        asks.withdrawn(row, f"{by.actor} said `{by.rule.split('.', 1)[1]}` first.", by.at, by.event, ledger)
    else:
        asks.moot(row, f"{change} closed." if not still_open else f"{change} no longer waits for this.", now,
                  f"{row.data['event']}#settled", ledger)


def _files(forge: Forge, c: dict, policy: PolicySet, res: PassResult, ledger: Ledger | None = None
           ) -> list[dict] | None | bool:
    """What the forge read of each file of change `c`, each with its `size` at the head when sensitive.yml sets
    `max_blob_mb` (`size_unread` when the forge gave a file but not its size); None from a forge that gives no files;
    False, with a line in the pass result, when the sizes could not be read. A file whose added lines the forge's list
    left out (a diff too large to show) gets them from the forge's `patches`, read from the change's commits, when the
    issue's consent binds keys: only there does the merge check read them, and hold a file it could not."""
    files = c.get("files")
    if files is None:
        return None
    files = [dict(f) for f in files]
    _unshown(forge, c, files, ledger, policy)
    live = [str(f.get("path")) for f in files if f.get("status") != "removed"]
    if policy.max_blob is None or not live or not offers(forge, "sizes"):
        return files
    try:
        sizes = forge.sizes(c["repo"], c["sha"], live)
    except Exception as err:  # noqa: BLE001 - a change whose sizes are unread waits for the next pass
        res.unchecked.append(f"{c['ref']}: could not read its files' sizes: {err}")
        return False
    for f in files:
        f["size"] = sizes.get(str(f.get("path")))
        if str(f.get("path")) in sizes and f["size"] is None:
            f["size_unread"] = True             # a file whose size the forge did not give: held, never let through
    return files


def _unshown(forge: Forge, c: dict, files: list[dict], ledger: Ledger | None, policy: PolicySet) -> None:
    """Fill in `patch` for each of `files` the forge listed without one and with lines added, from its `patches`, when
    change `c`'s issue binds keys (`_patched`). A path it cannot give, or a forge that cannot read them, leaves the patch
    None: the merge check holds that file for the owner, as before."""
    if ledger is None or all(f.get("patch") is not None for f in files):
        return
    bounds = engine.consent_of(c.get("issue"), policy, ledger)
    if bounds is not None and bounds.keys is not None:
        files[:] = _patched(forge, c, files)


def _patched(forge: Forge, c: dict, files: list) -> list:
    """`files` of change `c` with the diff of each the forge listed without one and with lines added (a diff too large
    to show), read from the change's commits by its `patches`, less the newline git ends it with, as a forge's own
    patch ends; `files` itself when there is none to read, a forge that cannot, or a read that failed. A path it cannot
    give (a binary, no clone, a fetch refused) stays as listed."""
    want = [str(f.get("path")) for f in files if isinstance(f, dict) and f.get("patch") is None
            and (f.get("additions") or 0) > 0 and f.get("status") != "removed"]
    if not want or not offers(forge, "patches"):
        return files
    try:
        got = forge.patches(c["repo"], c["sha"], want) or {}
    except Exception:  # noqa: BLE001 - unread: as the forge listed it
        return files
    return [{**f, "patch": got[p].rstrip("\n")} if isinstance(f, dict) and f.get("patch") is None
            and got.get(p := str(f.get("path"))) else f for f in files]


def _request_review(req: gate.ReviewRequest, board: Board, policy: PolicySet, ledger: Ledger,
                    res: PassResult, asked: tuple[str, ...] = (), now: datetime | None = None) -> None:
    """Ask the role of the review state the change waits at (`req.reviewers`, STK-3590) to review it at its head
    commit, on its issue, unless that state was asked about that commit already, or about one of `asked`: the earlier
    heads that hold the same change. Its agent is the board's agent that people.yml lists under `agents` for it (core.review
    `by_reviewer`). One wake per head per step: while the work is in that review state, a lifecycle.yml row that woke
    someone as it entered the state and named this head was the ask, and nothing is posted; a head it did not name (an
    issue's other change) is asked here. A request posted there records that row's act as done, so it wakes nobody
    after it (core.reactions `entry_woke`, `named`, `asked_at_entry`). STK-3280's close measurement counted the wakes
    such a second ask costs. While the work is in an earlier review state, because another change of its issue waits
    there, nobody is asked yet: the work's entry into this state names every head it reviews, once."""
    mark = f"review:{req.ref}"
    if ledger.marks("review:").get(mark) in {replace(req, sha=h).asked for h in (req.sha, *asked)}:
        return                                  # asked about this commit already, or about the same change
    work = ledger.get(f"board:{req.issue}") if req.issue else None
    try:
        kind = engine._kind(req.issue, ledger)
        step = next((s for s in policy.review_states(kind) if s.state == req.state), policy.review_states(kind)[0])
        names = [s.state for s in policy.review_states(kind)]
        if work is not None and step.state and work.state in names and \
                names.index(work.state) < names.index(step.state):
            return                              # another change of the issue waits at an earlier step: the entry asks
        entry = step.state if work is not None and step.state and work.state == step.state else ""
        if entry and reactions.entry_woke(work, entry, req.sha, policy, ledger):
            _asked_at(req, mark, work, ledger)  # the state's entry wake named this head
            return
        ids = [a.id for a in board.people() if review.by_reviewer(a, policy, policy.reviewers_of(kind, step))]
    except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass posting the checks
        res.unchecked.append(f"{req.ref}: the review request: could not read who is on the board: {err}")
        return
    if not ids:
        res.unchecked.append(f"{req.ref}: the review request: {' or '.join(req.reviewers)} is not an agent on the "
                             "board that people.yml lists under agents")
        return
    try:
        board.wake(req.issue, ids[0], req.text())
    except NotImplementedError:
        return                                  # this board cannot start a run: it waits
    except Exception as err:  # noqa: BLE001 - a request the board refused is tried again on the next pass
        res.unchecked.append(f"{req.ref}: the review request: {err}")
        return
    res.reviews += 1
    if entry:
        reactions.asked_at_entry(work, entry, req.ref, req.sha, " or ".join(req.reviewers), policy, ledger,
                                 now or datetime.now(timezone.utc))
    _asked_at(req, mark, ledger.get(f"board:{req.issue}") if req.issue else None, ledger)


def _asked_at(req: gate.ReviewRequest, mark: str, row: Row | None, ledger: Ledger) -> None:
    """Keep that the review state `req` waits at was asked at its head: the mark, and on its work's row the head a
    review was asked at, by repository (core.reactions REVIEW_ASKED)."""
    ledger.set_mark(mark, req.asked)
    if row is not None:
        row.data.setdefault(reactions.REVIEW_ASKED, {})[req.ref.rsplit("#", 1)[0]] = req.sha
        ledger.put(row)


def _request_steward(req: steward.Request, board: Board, policy: PolicySet, ledger: Ledger, res: PassResult,
                     asked: tuple[str, ...] = ()) -> None:
    """Ask the Steward to review the change at its head commit, on its issue, unless it was asked about that commit
    already, or about one of `asked`: the earlier heads that hold the same change. The Steward is the board's agent
    that people.yml lists under `agents` for `steward.agent`."""
    mark = f"steward:{req.ref}"
    if ledger.marks("steward:").get(mark) in (req.sha, *asked):
        return                                  # asked about this commit already, or about the same change
    try:
        ids = [a.id for a in board.people() if steward.is_steward(a, policy)]
    except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass posting the checks
        res.unchecked.append(f"{req.ref}: the Steward's review request: could not read who is on the board: {err}")
        return
    if not ids:
        res.unchecked.append(f"{req.ref}: the Steward's review request: {req.agent} is not an agent on the board that "
                             "people.yml lists under agents")
        return
    try:
        board.wake(req.issue, ids[0], req.text())
    except NotImplementedError:
        return                                  # this board cannot start a run: it waits
    except Exception as err:  # noqa: BLE001 - a request the board refused is tried again on the next pass
        res.unchecked.append(f"{req.ref}: the Steward's review request: {err}")
        return
    res.stewards += 1
    ledger.set_mark(mark, req.sha)


def _mark(sha: str, conclusion: str, line: str, kind: str = "status") -> str:
    """What a posted check is kept as: a hash of its commit, conclusion and first line, so the mark holds no name. A
    check run (`kind` "run", a GitHub App's) is in the hash too, a status's is not: a mark kept for a status stays
    equal, and the first pass after a switch to an App posts its check run on each open change once."""
    return hashlib.sha256(json.dumps([sha, conclusion, line] + ([kind] if kind == "run" else [])).encode()
                          ).hexdigest()[:16]


def _unanswered(ledger: Ledger) -> set[str]:
    """The issues of the open asks `_close` reads (core.asks `waiting`): their work and their ask issues. Every pass
    reads each one, so a reply on the ledger closes its ask whenever it was recorded: on the issue, on its ask issue,
    or said for it on another (core.engine `_forward`, where the word is recorded on each issue it names). Until
    STK-3868 a pass read only the issues its own words were said on, and from STK-3590 the issues they named: the
    `release` said on the control issue for STK-3638, STK-3646, STK-3677 and STK-3688 at 11:20Z on 2026-11-16 came
    before that, so their release asks stayed open, read as each request's own wait (core.selection `row_wait`), and
    the admission said "A8: nothing to admit" on every pass after, while their items waited for an agent. The control
    plane read a release decision from the issue's state on every run (cp/steps/needs_you.py:465-467 `bucket`).
    Read so, an ask must never close on the word that raised it (core.asks `own`): a `ship` that raised the ask for
    the `ship` it still misses opens it at that word's time. A row without what a reply is read against is passed by
    (core.asks `readable`), so it never stops the pass."""
    return {ref.removeprefix("board:") for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.state == "open"
            and not r.data.get("timeout") and not r.data.get("asked_by") and asks.readable(r)
            for ref in r.refs if ref.startswith("board:")}


def _close(ref: str, policy: PolicySet, ledger: Ledger) -> int:
    """Close each posted ask on issue `ref` that a reply answers; how many closed. An unposted one is `_retry`'s."""
    n = 0
    for row in asks.waiting(ref, ledger):
        if row.state != "open" or row.data.get("rule") == gate.CONSENT_RULE or not asks.readable(row):
            continue                            # a consent ask closes by the merge check alone (`_check_asks`)
        if row.data.get("change") and _heard_on(row, ledger) != ref and row.refs[0] == f"board:{ref}":
            continue                            # asked under the control issue: a word there is a lever, not its answer
        by = asks.reply(ref, row.data["needs"], datetime.fromisoformat(row.data["waiting_since"]), policy, ledger,
                        row.data.get("replies"), asks.also(row, policy), asks.raised_by(row))
        if by is not None:
            asks.answered(row, by, ledger)
            n += 1
    return n


def _tell(board: Board, policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
          res: PassResult) -> None:
    """Tell each agent a heard reply is for (core.asks `untold`): the agent that asked, or the agent of lifecycle.yml
    `asks.tell`'s role, on the work, once, through the board's `wake` (the control plane's mirror, cp/intake.py:2584).
    Nobody is woken where the board starts the agent's run itself: a reply that mentions it, or one on the work it
    holds; nor where no agent acts as the role. A wake the board refused is tried again for a day (core.inboxes
    SETTLE)."""
    people = None
    for row, h in asks.untold(ledger, now - inboxes.SETTLE):
        work = row.refs[0].removeprefix("board:")
        if h["tell"].get("agent"):
            agent = h["tell"]["agent"]
        else:
            if people is None:
                people = {role: core_roles.agent_id(board, register, role) for role in [policy.ask_tell] if role}
            agent = people.get(h["tell"].get("role"))
        unit = ledger.get(row.refs[0])
        holds = unit is not None and policy.person(str(unit.data.get("assignee") or "")) == policy.person(str(agent))
        why = ("no agent acts as " + str(h["tell"].get("role")) if agent is None else
               "the mention starts its run" if agent in (h.get("mentions") or []) else
               "the board starts its run on the work it holds" if h.get("on") == work and holds else None)
        if why is not None:
            asks.told(row, h["comment"], why, ledger)
            continue
        try:
            board.wake(work, agent, asks.tell_text(row, h))
        except NotImplementedError:
            return
        except Exception as err:  # noqa: BLE001 - one refused wake never stops the pass; tried again for a day
            res.unposted.append(f"{work}: telling the agent of a reply on {h.get('on')}: {err}")
            continue
        asks.told(row, h["comment"], now.isoformat(), ledger)


def _ask(e: Event, v: Verdict, t: Transition, board: Board, policy: PolicySet, ledger: Ledger, now: datetime,
         res: PassResult) -> None:
    """Post the ask the event `e` raised, unless nobody needs asking any more, and open it on the ledger. A word said
    after the event stops it when the ask takes that word, read as its row will be (core.asks `also_asked`): a `go`
    stops the review-rounds ask, which offers it, and never a class's start ask (STK-3557)."""
    req = ledger.get(t.row_id)
    if req is None or req.closed is not None:
        return                                  # done or cancelled since
    if any(r.data.get("needs") == v.needs and not r.data.get("replies") for r in asks.waiting(e.ref, ledger)):
        return                                  # one ask for the word is enough (one with replies of its own is not it)
    who = [p for p in asks.holders(policy, v.needs) if not policy.is_agent(p)]
    capped = v.rule.startswith(f"{review.ROUNDS}@")    # a review past its rounds: another, take it over, or stop
    ask = review.rounds_ask(e.ref, v, who) if capped else asks.for_verdict(e.ref, v, who, f"Work on {e.ref}")
    if ask is None or asks.reply(e.ref, v.needs, e.at, policy, ledger,
                                 more=asks.also_asked(ask, v.rule, policy)) is not None:
        return                                  # or the word it takes came later in the window
    if capped:                                  # the merge check waits for a person on its open change (core.gate)
        ask = replace(ask, merges=next((r.id.removeprefix("git:") for r in ledger.rows(kind="land", open_only=True)
                                        if r.closed is None and r.data.get("issue") == e.ref), None))
    try:
        comment, why = _post(e.ref, ask.text(), who, board, policy, ask, ledger)
    except NotImplementedError:
        return                                  # this board cannot write: nothing changes
    if why is None:
        asks.opened(ask, e, v.rule, comment, now, ledger)
        res.posted += 1
    else:                                       # on the ledger, so the next pass tries again
        asks.turned_away(ask, e, v.rule, why, now, ledger)
        res.unposted.append(f"{e.ref}: {why}")


def _reread(row: Row, board: Board, policy: PolicySet, ledger: Ledger, now: datetime, res: PassResult) -> None:
    """Read an open ask the rows kept on the page against lifecycle.yml `asks.reach` again, as long open as it is
    (STK-3557): when a row now says `inbox`, post it as it was asked (`_deliver`, past the equal-ask check), once, and
    record it on its row (core.asks `reached`). An agent's ask is posted without the `ask` tool's own last line, so the
    watch never reads it as a new ask. A ship ask is posted with its summary as the ledger reads now (core.shipper
    `summary_now`), not the copy worked out when it was raised. A board that refused it leaves it on the page for the
    next pass."""
    ask = asks.from_row(row)
    got, decided = asks.reach(policy, ask, ledger, now, row.opened)
    if got != "inbox":
        return
    fresh = shipper.summary_now(row, policy, ledger, now)
    if fresh is not None:                       # a ship ask's summary, as the ledger reads when it is posted
        ask, row.data["summary"] = replace(ask, details=ship_summary.text(fresh)), fresh
    ref = row.refs[0].removeprefix("board:")
    try:
        posted, why = _deliver(ref, replace(ask, tool=False).text(), asks.whom(row.data), board, policy,
                               ask, ledger)
    except NotImplementedError:
        return                                  # this board cannot write: it waits on the page
    if why is None:
        asks.reached(row, posted, asks.note(decided), now, ledger)
        res.posted += 1
    else:
        res.unposted.append(f"{ref}: {why}")


def _retry(row: Row, board: Board, policy: PolicySet, ledger: Ledger, now: datetime, res: PassResult) -> None:
    """Post an ask the board did not take on an earlier pass, or withdraw it when nobody needs asking any more."""
    ref = row.refs[0].removeprefix("board:")
    req = ledger.get(row.refs[0])
    heard = _heard_on(row, ledger)              # under the control issue, where a word is a lever: its own issue alone
    by = asks.reply(heard, row.data["needs"], datetime.fromisoformat(row.data["waiting_since"]), policy, ledger,
                    row.data.get("replies"), asks.also(row, policy), asks.raised_by(row)) \
        if heard and asks.readable(row) else None
    if by is not None and (row.data.get("rule") != gate.CONSENT_RULE or by.rule == "command.hold"):
        asks.withdrawn(row, f"{by.actor} said `{by.rule.split('.', 1)[1]}` first.", by.at, by.event, ledger)
        return
    if req is None or req.closed is not None:
        asks.withdrawn(row, "the work closed first.", now, f"{row.data['event']}#ask", ledger)
        return
    try:
        comment, why = _post(ref, row.data["text"], asks.whom(row.data), board, policy, asks.from_row(row), ledger)
    except NotImplementedError:
        return                                  # this board cannot write: it waits
    if why is None:
        asks.posted(row, comment, now, ledger)
        res.posted += 1
    else:
        asks.still_unposted(row, why, ledger)
        res.unposted.append(f"{ref}: {why}")


def _timeouts(board: Board, policy: PolicySet, ledger: Ledger, now: datetime, res: PassResult,
              levers: control.Levers | None = None) -> None:
    """Close the work whose last ask left it waiting, then the timeout asks whose wait ended, that a hold of its state
    holds (core.timeouts `note`, before this) or that a `hold` answered, post those still unposted, then ask once for
    each wait that went past its limit and that no hold of its state holds (`levers`: the control issue's)."""
    _closes(board, policy, ledger, now, res)
    for row in timeouts.pending(ledger):
        _settle_timeout(row, board, policy, ledger, now, res)
    for w in timeouts.late(policy, ledger, now, levers):
        if not timeouts.recorded(w, ledger):
            _chase(w, board, policy, ledger, now, res)


def _limit_replies(board: Board, policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
                   res: PassResult) -> None:
    """Do, once, what a reply that took one of a time limit's ask's own words asks (core.timeouts `replied`), on the
    work's issue: `hold`, the one reply of a kind nothing on the board moves (core.timeouts `UNMOVED`), only ends the
    wait's rounds; `continue` wakes the agent of the role the state's first limit names; `park` writes the issue's
    `parked` mark (playbooks.yml `marks`) with the rest of the reply as its words, which core.waits then holds it by;
    `cancel` moves the issue to the board status that means its kind's cancelled state. The control plane's
    (cp/steps/timeouts.py:550-558: "`continue` (the Conductor carries it on), `park` (it waits; say until when),
    `cancel` (close it)"). Work that closed or left the state first, a role no agent acts as, or a board that cannot
    make the write is recorded and does nothing; a write the board refused is tried again on the next pass."""
    for ask in timeouts.replied(ledger):
        t, word = ask.data["timeout"], str(ask.data["took"])
        work, issue = ledger.get(t["row"]), ask.refs[0].removeprefix("board:")
        by, rest = ask.data.get("by") or "A person", str(ask.data.get("text") or "")[len(word):].strip(" .,:-")
        if work is None or work.closed is not None or work.state != t["state"]:
            timeouts.acted(ask, f"{issue} left `{t['state']}` first, so `{word}` did nothing.", policy, now, ledger)
            continue
        try:
            if word == "hold":                  # a kind nothing on the board moves (timeouts `UNMOVED`): its rounds end
                why = f"{by} replied `hold`: nobody is asked again about {timeouts.subject(work)} while it stays in " \
                    f"`{t['state']}`."
            elif word == "continue":
                role = timeouts.first_wake(work, policy)
                agent = core_roles.agent_id(board, register, role) if offers(board, "runs") else None
                if agent is None:
                    why = f"No agent acts as {role} on this board, so nobody was woken."
                else:
                    board.wake(issue, agent, f"{by} replied `continue` to the time limit's ask on {issue}: it has "
                                             f"been `{t['state']}` too long. Carry it on: move it on, ask a person, or "
                                             "record what it waits on with your `note`'s `waits_on`.")
                    why = f"{by} replied `continue`: woke {role} on {issue}."
            elif word == "park":
                key = (policy.playbooks.waits if policy.playbooks else playbooks.WAIT_MARKS)["parked"]
                said = rest or f"parked by {by}"
                board.set_metadata(issue, {key: said})
                work.data.setdefault("metadata", {})[key] = said
                ledger.put(work)
                why = f"{by} replied `park`: {issue} is parked ({said})."
            else:
                end = timeouts.cancelled_state(work, policy)
                status = timeouts.status_of(policy, work.kind, end) if end else None
                if status is None:
                    why = f"No board status means `{end or 'cancelled'}`, so {issue} keeps its status."
                else:
                    board.move_issue(issue, status)
                    why = f"{by} replied `cancel`: {issue} moved to `{status}` on the board."
        except (NotImplementedError, AttributeError):
            timeouts.acted(ask, f"This board cannot make the write `{word}` needs, so it did nothing.", policy, now,
                           ledger)
            continue
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
            res.unposted.append(f"{issue}: the `{word}` its time limit's ask was answered with: {err}")
            continue
        timeouts.acted(ask, why, policy, now, ledger)


def _settle_timeout(row: Row, board: Board, policy: PolicySet, ledger: Ledger, now: datetime,
                    res: PassResult) -> None:
    """Close the timeout ask `row` when its wait ended or a `hold` answered it, else post it when it is unposted."""
    by = timeouts.ended(row, policy, ledger)
    if by is not None:
        if row.state == "unposted":
            asks.withdrawn(row, f"the work left `{row.data['timeout']['state']}` first.", max(row.updated, by.at),
                           by.event or f"{row.data['event']}#ask", ledger)
        else:
            timeouts.moved(row, by, ledger)
        return
    hold = timeouts.hold(row, policy, ledger)
    if hold is not None:
        if row.state == "unposted":
            asks.withdrawn(row, f"{hold.actor} said `hold` first.", hold.at, hold.event, ledger)
        else:
            asks.answered(row, hold, ledger)
            res.answered += 1
        return
    if row.state == "unposted":
        _retry_timeout(row, board, policy, ledger, now, res)


@dataclass(frozen=True)
class Retried:
    """What trying one unposted ask again now did (`retry`). `outcome` is one of RETRIED; `why` the board's refusal
    (`refused`), why nobody needs asking any more (`withdrawn`), or the state an ask already left `unposted` for
    (`done`); `at` when it was posted or closed."""
    outcome: str
    why: str | None = None
    at: datetime | None = None


RETRIED = ("posted", "refused", "withdrawn", "done", "off", "watching", "kept")


def retry(row_id: str, board: Board | None, policy: PolicySet, ledger: Ledger, now: datetime,
          writes: Writes | None = None, control_issue: str | None = None) -> Retried:
    """Try the ask `row_id` the board did not take again now, outside a pass: the Inbox's Try again now on the stack's
    page (STK-3112). The caller holds the lock the watch holds for its pass, so the row read here is the one the last pass
    left, and the pass and the page never post the same ask. Only an ask still `unposted` is posted, with the pass's own
    checks first (`_retry`; a timeout ask's in `_settle_timeout`): `posted`; `refused`, kept for the next pass;
    `withdrawn`, when the word came or the work closed first; `done` when it left `unposted` already, so a second press
    posts nothing; `off` when the board's writes for it are off (connections.yml `writes`), `watching` in the watch week
    (core.control), and `kept` when it was not posted and stays for the next pass."""
    row = ledger.get(row_id)
    if row is None or row.kind != "ask":
        raise KeyError(row_id)
    if row.closed is not None or row.state != "unposted":
        return Retried("done", row.state, row.closed or row.updated)
    timeout = bool(row.data.get("timeout"))
    step, gate = "timeouts" if timeout else "asks", writing.Gate.of(board, policy, writes)
    if not gate.may(step):
        return Retried("off")
    levers = control.levers(control_issue, ledger)
    if not gate.at(levers, levers.watching is not None).may(step):
        return Retried("watching")
    _wire(board, None, policy)                  # the page's connection posts as the watch's does: signed
    res = PassResult()
    (_settle_timeout if timeout else _retry)(row, board, policy, ledger, now, res)
    after = ledger.get(row_id)
    if after.state == "open":
        return Retried("posted", None, after.updated)
    if after.closed is not None:
        why = next((t.reason for t in ledger.transitions(row_id) if t.rule == "ask.withdrawn"), "")
        return Retried("withdrawn", why.removeprefix("Not posted: "), after.closed)
    if res.unposted:
        return Retried("refused", res.unposted[-1].split(": ", 1)[-1], now)
    return Retried("kept")


def _closes(board: Board, policy: PolicySet, ledger: Ledger, now: datetime, res: PassResult) -> None:
    """Close each wait that is due (core.timeouts `due`) with its one note, posted first: a note the board refused
    leaves the work open until a later pass. Then move each closed issue on the board (`_follow`)."""
    for w in timeouts.due(policy, ledger, now):
        issue, note = timeouts.issue_of(w.row), None
        if issue is not None and ledger.get(f"board:{issue}") is not None:
            try:
                note = board.comment(issue, timeouts.close_note(w, policy, now))
            except NotImplementedError:
                return                          # this board cannot write: nothing closes
            except Exception as err:  # noqa: BLE001 - a post the board refused must not stop the pass recording
                res.unposted.append(f"{issue}: the note that closes it: {err}")
                continue
        timeouts.close(w, note, policy, now, ledger)
        res.closed += 1
    _follow(board, policy, ledger, now, res)


def _follow(board: Board, policy: PolicySet, ledger: Ledger, now: datetime, res: PassResult) -> None:
    """Move the issue of each row a wait closed to the board status that means its `close_to` (core.timeouts
    `unmoved`), with the board's `close_issue`, and record it once. A board without the `issues` capability moves
    nothing; a refused write leaves the close on the ledger and is tried once more on the next pass."""
    if not offers(board, "issues"):
        return
    for row in timeouts.unmoved(ledger):
        issue, to = timeouts.issue_of(row), row.data["timeout_close"]["to"]
        status = timeouts.board_status(row, policy)
        if status is None:
            timeouts.followed(row, None, f"No board status means `{to}`, so the issue keeps its status on the board.",
                              policy, now, ledger)
            continue
        try:
            moved = board.close_issue(issue, status=status)
        except NotImplementedError:
            return                              # this board cannot write: nothing moves
        except Exception as err:  # noqa: BLE001 - a write the board refused must not stop the pass recording
            again = timeouts.refused(row, str(err), policy, now, ledger)
            res.unposted.append(f"{issue}: the move to `{status}` on the board: {err}" +
                                ("" if again else ". It is not tried again."))
            continue
        timeouts.followed(row, status if moved is not False else None,
                          f"Moved to `{status}` on the board." if moved is not False else
                          "Done or cancelled on the board already, so the issue keeps its status there.",
                          policy, now, ledger)


def _chase(w: timeouts.Wait, board: Board, policy: PolicySet, ledger: Ledger, now: datetime,
           res: PassResult) -> None:
    """Ask once about the late wait `w` on its issue, and record its timeout on the late row."""
    needs, who = timeouts.owners(w.row, policy, ledger)
    issue = timeouts.issue_of(w.row)
    if issue is not None and ledger.get(f"board:{issue}") is None:
        issue = None                            # an issue the ledger does not hold is not asked on
    if issue is not None:
        if timeouts.held(issue, who, w.since, policy, ledger) is not None:
            return                              # they said `hold` already: nobody is chased
        ask = timeouts.ask_for(w, needs, who, policy, now, ledger)
        try:
            comment, why = _post(issue, ask.text(), who, board, policy, ask, ledger)
        except NotImplementedError:
            return                              # this board cannot write: nothing changes
        rule = policy.rule(f"timeout.{w.block}.{w.row.state}")
        kept = asks.raised_from(w.event, w.row.id, ledger)     # the word or record that entered the state
        if why is None:
            row = asks.opened(ask, timeouts.raised_by(w), rule, comment, now, ledger, kept)
            res.posted += 1
        else:                                   # on the ledger, so the next pass tries again
            row = asks.turned_away(ask, timeouts.raised_by(w), rule, why, now, ledger, kept)
            res.unposted.append(f"{issue}: {why}")
        timeouts.mark(row, w, ledger)
    timeouts.record(w, needs, who, policy, now, ledger)


def _retry_timeout(row: Row, board: Board, policy: PolicySet, ledger: Ledger, now: datetime, res: PassResult) -> None:
    """Post a timeout ask the board did not take on an earlier pass, its hours as they stand now."""
    late = ledger.get(row.data["timeout"]["row"])
    w = timeouts.wait(late, policy, ledger) if late is not None else None
    if w is None:
        return
    ref = row.refs[0].removeprefix("board:")
    text = timeouts.ask_for(w, row.data["needs"], asks.whom(row.data), policy, now, ledger).text()
    try:
        comment, why = _post(ref, text, asks.whom(row.data), board, policy, asks.from_row(row), ledger)
    except NotImplementedError:
        return                                  # this board cannot write: it waits
    if why is None:
        asks.posted(row, comment, now, ledger)
        res.posted += 1
    else:
        asks.still_unposted(row, why, ledger)
        res.unposted.append(f"{ref}: {why}")


def _post(ref: str, text: str, who: list[str], board: Board, policy: PolicySet, ask: asks.Ask | None = None,
          ledger: Ledger | None = None) -> tuple[asks.Posted | None, str | None]:
    """Deliver the ask `text` about issue `ref` to ONE of `who` (core.asks `to`, people.yml `ask_to`): (how, a
    `Posted`, None), or (None, why it was not posted) when the board refused it, the person is not on the board, or an
    equal ask is open for them (`asks.repeat`). On a board that files issues it is a sub-issue `<ref> ask: <what>`
    assigned to them, marked as an ask issue, with the ask as its one comment and no mention, or for a person's deputy
    a comment that wakes it (`asks.on_child`); on work
    they hold already, the comment on `ref` itself, never on the control issue, which is no one's work (core.control:
    an ask about it goes on its sub-issue, as the control plane's ship ask went on its own); on a board that cannot
    file one or rules that mark no ask issue
    (`asks.files`), for an ask whose replies are words only its own issue reads (`own_replies`, core.control), and on
    an issue filed for the ask alone (`on_issue`, or a row that keeps it as its ask's issue, `asks.alone`), the
    comment on `ref` mentioning them. The merge check's ask asked again (`again_on`, `_check_asks`) goes on the ask
    issue the last asking filed, reopened and given to them again (core.asks `again`), on a board that can (`reopen`).
    An ask the rows of lifecycle.yml `asks.reach` keep on the page (core.asks `reach`) is posted nowhere, and its
    `Posted` names the row. Asked only where the gate writes (core.writing): raises NotImplementedError when this
    board cannot write, and WritesOff for a write the gate never saw on a board whose writes are off."""
    if ask is not None:
        got, decided = asks.reach(policy, ask, ledger)
        if got == "page":
            return asks.Posted(None, quiet=True, why=asks.note(decided)), None
    return _deliver(ref, text, who, board, policy, ask, ledger)


def _deliver(ref: str, text: str, who: list[str], board: Board, policy: PolicySet, ask: asks.Ask | None = None,
             ledger: Ledger | None = None) -> tuple[asks.Posted | None, str | None]:
    """Post the ask `text` about issue `ref` to ONE of `who` as `_post` says, the rows read already: on its own
    sub-issue, on work the person holds, or a comment mentioning them; (None, why it was not posted) otherwise."""
    person = asks.person_for(policy, ask.needs if ask is not None else None, who, ref, ledger)
    unit = ledger.get(f"board:{ref}") if ledger is not None else None
    deputy = deputies.routed(policy, ledger, person, ask.needs if ask is not None else None,
                             unit.impact if unit is not None else None, ref)
    try:
        ids = asks.board_ids(board, policy, [person] if person else [])
        if deputy is not None:                  # its person's deputy holds it on the board (core.deputies)
            ids = deputies.board_ids(board, policy, deputy) or ids
    except Exception as err:  # noqa: BLE001 - an ask that notifies nobody is not posted
        return None, f"could not read who is on the board: {err}"
    if not ids:
        return None, f"nobody who can give the word is on the board: {', '.join(who) or 'nobody holds it'}"
    same = asks.repeat(person, text, ledger, ask.replaces if ask is not None else None) if ledger is not None else None
    if same is not None:
        return None, f"an equal ask is open for {person}: {same.id}"
    text = asks.linked(text, board.link, board.change_link)   # after `repeat`
    if board.signature != policy.signature:
        board.signature = policy.signature      # a connection no pass set up (`mand departure`'s): signed as the watch's
    holder = unit.data.get("assignee") if unit is not None and unit.data.get("assignee_type") == "person" else None
    if deputy is not None:
        holder = None                           # routed to the deputy: asked where it is told, never as their own work
    if ledger is not None and ref == control.at_issue(ledger):
        holder = None                           # the control issue is where people steer, never their work: its asks
        #                                         go on a sub-issue as any other (the departure's of 13 November 2026)
    try:
        if holder is not None and policy.person(str(holder)) == person:
            return asks.Posted(board.comment(ref, text), None, person), None     # their own work: asked on it
        if not asks.files(board, policy) or (ask is not None and (ask.own_replies or ask.on_issue)) or \
                (ledger is not None and asks.alone(ref, ledger)):
            got = asks.Posted(board.comment(ref, text, mention=ids), None, person)
        elif ask is not None and ask.again_on and offers(board, "issues"):
            got = asks.again(board, policy, ask.again_on, person, ids[0], text, deputy is not None)
        else:
            what = ask.what if ask is not None else text.split("\n", 1)[0].split(": ", 1)[-1]   # the title, for display
            got = asks.on_child(board, policy, ref, person, ids[0], what, text, deputy is not None)
        return (replace(got, deputy=deputy.board) if deputy is not None else got), None    # its row keeps where it went
    except NotImplementedError:
        raise
    except Exception as err:  # noqa: BLE001 - a post the board refused must not stop the pass recording
        return None, f"the board refused it: {err}"


def _wire(board: Board | None, forge: Forge | None, policy: PolicySet) -> None:
    """Give the watch's own board connection what Mandately's posts need from outside it, each pass: the rules'
    `signature` (lifecycle.yml; the connection ends each post with it, and only the watch's connection is given one,
    so the `ask` tool's posts stay an agent's own) and the forge's `link`, which `_post` reads to link a change
    (`change_link`)."""
    if board is None:
        return
    board.signature = policy.signature
    if forge is not None:
        board.change_link = forge.link
