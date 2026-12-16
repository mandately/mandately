# Ledger kinds

The [ledger](glossary.md#ledger) is the one record of every unit of work and every decision on it, one row for each
unit. This page lists each kind of row with the states your rules give it. Then it says what the rows of some kinds
hold, and what each pass keeps beside them. The kinds are `core/ledger.py` `KINDS` and their states the default pack's
`lifecycle.yml`, both read when these docs are built. A signed copy for an auditor is on
[Keep, export and verify](../workspace-management/keep-export-and-verify.md), and how long a closed row is kept on
[Retention](../workspace-management/retention.md).

## Every kind

<!-- ledger kinds -->

A kind with states of its own moves through them as your `lifecycle.yml` says. A team may add states, owners and
timeouts, and never changes the row's shape. Read [`lifecycle.yml`](rules/lifecycle.md#every-kind-of-work).

## Spend, incidents and keys

Three kinds of row come from Mandately's own reads, beside your board and your repositories:

- `incident`: one for each alert that fired, from your [alerts connection](../integrations/alerts.md). It names its
  issue on your board, moves through the [incident states](rules/lifecycle.md#incidents), and keeps every firing it
  saw, so a second read files nothing twice. Once its issue closes, it keeps the issue's outcome.
- `spend`: one for each budget and month in your caps, each seat and month, and each paid step a plan names. Read
  [Spend and budgets](../insights/spend-and-budgets.md#on-the-ledger).
- `rotation`: one for each key your [`keys.yml`](rules/keys.md) names, by its name only, with the day it is due to be
  rotated. It moves through the [key states](rules/lifecycle.md#key-rotation), and keeps the ask it raised for each
  due day, so nobody is asked twice.

## Rows of one kind

`mand ledger --kind incident` lists the incident rows, one line each, oldest first. It reads the ledger and changes
nothing, so your own scripts read rows through it, never by opening the ledger themselves.

- `--open` keeps the rows still open.
- `--since 2026-11-16` keeps the rows updated at or after that date or time, read as UTC.
- `--json` prints the rows as a JSON list.

Each row in the list has these keys, in this order:

| key | what it holds |
|---|---|
| `id` | the row's id, like `board:WX-12` |
| `kind` | the kind you asked for |
| `state` | its state in your rules |
| `opened` | when it opened, as ISO 8601 in UTC |
| `updated` | when it last changed, the same way |
| `closed` | when it closed, the same way, or `null` while it is open |
| `owner` | who the row waits on, or `null` |
| `refs` | the other rows it names, as a list |
| `data` | what its kind keeps, as an object |

This layout is kept across versions. A version that changes it names the change as a breaking one in
[the upgrade notes](../workspace-management/upgrades.md#what-an-upgrade-can-change). The keys inside `data` belong to each kind and sit outside
this promise. The list never names where your ledger is, so a Postgres address stays off it. `mand ledger` on its own
still says where the ledger is and how much it holds.

## Reading a change's row

A change on your repository is one `land` row. Two of its fields can be missing when your script reads them from
`mand ledger --kind land --json`:

- **When it merged.** A change merged before about 4 December 2026 has no `data.merged_at`. Its merge time is only on
  the row's `integrator.merged` transition. Read `data.merged_at`, and take the transition's time where it is missing.
  A window read from `data.merged_at` alone leaves out every earlier merge: one export, of 10 December 2026,
  gave 0 merges for 26 November to 3 December that way, and 82 with the transition's time.
- **Which files it changes.** An open change can have no `data.paths` while `data.seen.paths` holds the file listing
  your forge gave. Read `data.paths`, and fall back to `data.seen.paths` where it is missing. The same export held an open
  change like that.

## A red main

A `main` row is one red of a check your main branch requires, as it ended on main itself: the repository, the check,
the commit, how it ended, its run, the jobs that did not pass, and the steps and tests that failed. It opens when the
check ends red or with no verdict, and moves through the [main states](rules/lifecycle.md#the-main-block): run again, then
closed as a flake or as green, or kept as `red` until a later commit passes. It also closes as green once main no longer
requires the check, `sensitive.yml` lists it as known red, or `git.repos` no longer lists the repository; the row says
it closed with no pass, so no change takes it as a fix of its failed tests on main. It keeps who was woken about it, and
where a repeated flake was said. A change that waits for main names the row on its own row, once for each commit.

## Findings

A `finding` row is one thing [`mand health`](../getting-started/on-a-multica-you-run.md#see-what-needs-you) finds, kept by each pass of the watch.
There is one row for each kind of finding and what it is about: one per late issue, one per failed run, one for a
watch gone quiet. Its id is `finding:<kind>:<subject>`, or `finding:<kind>` when the finding is about no one thing.

| field | what it holds |
|---|---|
| `opened` | when a pass first saw it |
| `updated` | when it last opened or resolved |
| `state` | `open` while the watch finds it, `healing` and then `verifying` once a [heal](rules/heals.md) acted on it, `open` again when that heal did not hold, `escalated` once its row's heals are spent, `resolved` once a pass finds it no more |
| `data.kind` | the finding's kind, as `mand health --json` names it |
| `data.subject` | what it is about, such as `board:WX-12`, or empty |
| `data.since` | when its current spell began |
| `data.spell` | how many spells it has had, this one included |
| `data.attempts` | the heals tried in that spell |
| `data.tries` | those heals by row |
| `data.heal` | the heal row that last acted on it |
| `data.healed_at` | when that heal acted |
| `data.verify_at` | from when a heal may come again, if it is still there |
| `data.escalate` | that row's `escalate`, who a finding that did not heal goes to |
| `data.failing_since` | when the first heal of the spell was found not to hold |
| `data.streak` | how many heals in a row did not hold |
| `data.escalated` | once `escalated`: when (`at`), by which row (`by`), the roles to wake (`roles`) and those woken (`woke`), the rights (`rights`), and from when its people read it in the digest (`people_at`) |
| `data.facts` | what a heal reads of its subject, when its kind names any, such as a box's `name` |
| `data.owner` | `ops` on a product alert's finding (`alerts`), which Ops has and no heal acts on |
| `data.asked` | the ask of a heal's command that waits for a person's word: the issue filed for it, and the command's words |
| `data.last_seen` | on a resolved row, when a pass last saw it |

A pass that finds the same things again writes no row, so your stack's page reads nothing again for it. An open row was
last seen by the watch's last pass, which `mand health --json` gives as its `last_seen`. A resolved finding seen again
opens the same row for a new spell, with `since` and `attempts` set anew, and what its heals left cleared. Each
opening and each resolving is a transition on the row, and so is each heal, under `findings.healing`, with what it did,
and its move to `verifying`, under `findings.verifying`. A heal's command adds `findings.run`, a person's word on its
ask, and `findings.ran`, the command's end on your stack with its exit code. A heal that did not hold is
`findings.unhealed`, its move to `escalated` is `findings.escalated`, and each role woken about it is
`findings.passed_on`, the role in its `woke`. The dashboards and `mand health` still read what is wrong now themselves, and `mand health` adds
each finding's state and age from its rows.

The minutes an agent was [idle with work](rules/lifecycle.md#agents-idle-with-work) are kept beside the findings, one
mark a day, `idle:<YYYY-MM-DD>` in UTC. It holds each agent's role, its minutes idle with work, and the minutes each
reason a person set held its work. The mark `idle:now` holds the last pass's reading: each such agent, its work and
its reasons. A pass that finds nobody idle writes neither.

A kind of finding that keeps coming back files one request on your board ([`repeats`](rules/lifecycle.md#repeats)).
Each request is a `repeat` row, `repeat:<kind>/<round>`: round 1 for the first, and one more for each request filed
after the one before it closed.

| field | what it holds |
|---|---|
| `state` | `shadow` while your board cannot file it, `open` once filed, `closed` once its request closed, `lapsed` when it came back too few times before it could be filed |
| `refs` | the request it filed, such as `board:WX-40` |
| `data.kind` | the finding's kind |
| `data.issue` | the request's key |
| `data.rows` | the finding rows it names |
| `data.told` | when the last time it names began |
| `data.after` | when the request of the round before it closed: it counts only what came after |

Its transitions carry the rules `findings.repeat_would_file`, `findings.repeat_filed`, `findings.repeat_back` (a later
time added to the request as a comment), `findings.repeat_closed` and `findings.repeat_lapsed`.

## Paid steps

A paid step a plan names from a pot is one `spend` row, with the rules of its transitions: read
[Paid steps](../insights/spend-and-budgets.md#paid-steps) on Spend and budgets.

## The Steward's canary

Read [The canary on the ledger](../reviews/the-steward.md#the-canary-on-the-ledger) on The Steward.

## Seats

Each `seat` row and its transitions are on [Seats](../agents-and-automation/seats.md#seats-on-the-ledger).

## A run with no end

A run your board reported no end for, past its state's limit, ends on its own row with one transition,
`timeout.run.<state>.close`, to its `close_to` state. Read [End a run with no end](rules/lifecycle.md#end-a-run-with-no-end).

## Adoption

When a person says `adopt` on the control issue, the next pass records it once: the ledger's mark `adoption:at`, and
one transition, `adoption.recorded`, on the control issue's row. From it, counts and time limits start at the adoption
(read [Adopt a ledger with history](../workspace-management/upgrades.md#adopt-a-ledger-with-history)). A second `adopt` is recorded as said,
and changes nothing.

An appetite hold the count no longer supports lifts with one transition on the request, `command.lift`, said by
Mandately, whose reason gives each phase's count. Its open ask closes as `moved`. An ask about an appetite hold keeps
the phase and appetite it named; when the appetite that stands differs, the ask closes as `moved` and is asked again,
once for each appetite.

A merged change your ledger recorded before a change's row kept its issue names that issue only in its `refs`. The
first pass carries the issue onto each such row once, where the change's title or branch names it: `issue`,
`issue_from` and `carried`, the pass's time. The ledger's mark `adoption:carried` says it ran. A key only the change's
description named stays in `refs`. The merge then moves its work to `merged` and says what holds it, and closes
nothing (read [Close on landing](rules/lifecycle.md#close-on-landing)).

A released request whose open sub-issues another system filed gets them as its plan on the first pass with writes on:
one transition, `plan.adopted`, on the request, which names each item and its role, and the ones listed for a person.
Its row keeps the plan as a planner's would be kept, and what could not be mapped (`data.adopted`). Read
[Running plans](rules/lifecycle.md#running-plans).

`mand adopt --preview`, and Adoption on your stack's [Overview](../workspace-management/the-app.md#overview), run the watch's pass on a copy in
memory: they record nothing on the ledger and send nothing. The preview also reads the numbers your rules need from the
ledger, as `mand defaults` does, and opens no pull request.

## Reruns

Rerun on the [Inbox](../workspace-management/the-app.md#inbox), on a run that failed on the model's sign-in, is recorded on the issue's row as
the person who asked: `rerun.asked`. Once the setup check on the daemon's machine (`mand ready --rerun`) proves the
sign-in, the agent's run starts again through your board and records `rerun.started`. A failed check, or a board that
did not start the run, records `rerun.failed` with the reason, and nothing starts.

Any other run Mandately would start on that issue waits for a proof of the sign-in since the failure. Each pass of the
watch names it in its lines and tries again on the next. Nothing is recorded until the run starts. The proofs come from
`mand ready --signin` every hour and `mand ready --rerun` after a failure, each kept as that machine's setup check.
Only the daemon's machine can prove the sign-in. A check where no daemon runs, such as Check again on Integrations,
reads it as unread. It neither proves the sign-in nor replaces the proof that follows a failure.

## Rule proposals

Read [Rule proposals on the ledger](../reviews/rules-forming.md#rule-proposals-on-the-ledger) on Rules forming.

## Steps answered in the app

A person's step answered on your stack's [page](../workspace-management/the-app.md) is recorded on its `step` row as that person. Done closes
the row on the watch's next pass, as the same reply on the board does. Not now is a `step.not_now` transition that
leaves the step in its state, so its wait, and its `timeout_h`, go on.

## Training records

This part is on its own page now: read [Training records](../workspace-management/training-records.md).

## People's time

How oversight hours turn a person's acts into minutes, each act up to a cap, is on
[People's time](../insights/peoples-time.md).

## One issue's trail

On your stack's page, an issue's page has Export the trail: one file with the issue and everything in its lineage,
the issues above and under it, their asks, runs and pull requests, each row as the ledger holds it and every
transition with its link in the hash chain. A signed export (`mand export`, on [Keep, export and verify](../workspace-management/keep-export-and-verify.md#export))
vouches for the same links.

## The read tables

Your stack's page reads from tables beside the ledger, in the same database. `read_lineage` holds each row by the
issues it belongs to, so an issue's page reads its lineage, timeline and minutes by index. `read_store` holds each
screen as it was last read, with when, the rules it was read with and how far the ledger had got. The page shows a
screen as it was kept, with that time, until the ledger changes. Once it has, the page reads the screen again when you
open it.

They hold nothing the ledger does not. They are made from its rows and transitions, outside the hash chain, and made
again when they are missing or a newer Mandately reads them differently. Triggers on the ledger's tables write each
changed row's id to a third table, `read_changes`, whoever writes it, so the page reads only what changed since it last
read, and `read_lineage` follows it by id. An entry is kept 10 minutes. A write that leaves a row, a transition or a
mark as it was adds nothing, and the watch's cursors are left out, so a pass that records nothing changes no screen. So
are the marks that only say a clock moved (`core/reads.py` `BEATS`): the scheduler's beat, each job's last run and a
run's minute, the stack's word that it takes a Run now, a person's runner's look and the Run it runs, the minutes idle
and the dashboards' write. Every screen reads those as it is asked for, never from what was kept.

A copy of the ledger needs none of them. `mand up`'s copy of a SQLite ledger into Postgres leaves them out, and the
page makes them again on its first read. A backup keeps them, as it keeps every table of the database.

## What each pass keeps

Each pass of the watch keeps a record beside the ledger, as the read tables are kept: when it ran and how long it
took, the events it read and the new transitions they made (the two numbers `mand watch` prints for the pass), every
entry recorded while it ran and the rows those entries touched, the units of work the rules refused, and each
credential removed before recording, by its kind and field, never its value.

The record also holds the chain's check over what the pass recorded. The check starts at the last entry the pass
before checked, checks that entry again and follows the chain from there, so no pass reads the whole chain. It says
whether the chain holds, where it first breaks when it does not, and how many entries retention removed. A break
stands on every pass until it is explained, and `mand watch` names it. `mand retention --apply` still checks the whole
chain before it removes anything.

`mand dashboards` keeps the time of its last write on the ledger, and `mand leaks` what its last check found. Record
shows the chain's check on its Ledger tab and the last leak check on its Keys tab, as they were kept.

## Retention

This part is on its own page now: read [Retention](../workspace-management/retention.md).

### See what would go

This part is on its own page now: read [See what would go](../workspace-management/retention.md#see-what-would-go).

### Remove it

This part is on its own page now: read [Remove it](../workspace-management/retention.md#remove-it).

## Export

This part is on its own page now: read [Keep, export and verify](../workspace-management/keep-export-and-verify.md#export).

## Verify

This part is on its own page now: read [Keep, export and verify](../workspace-management/keep-export-and-verify.md#verify).

## Replay

This part is on its own page now: read [Keep, export and verify](../workspace-management/keep-export-and-verify.md#replay).

## What it covers

This part is on its own page now: read [Keep, export and verify](../workspace-management/keep-export-and-verify.md#what-it-covers).
