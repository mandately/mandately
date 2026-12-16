# How reports are derived

Every number `mand report` and `mand headline` show is derived from the [ledger](../reference/glossary.md#ledger), and from nothing
else. Each number has one definition, and the baseline, every report and the dashboards all use it: each is on
[Report measures](../reference/report-measures.md). This page says how the rest of a report is derived, in the order a
report shows it. Each part is the definition in `core/metrics.py`, under its key, such as `core/metrics.py` `flow`: the
rule that decides it. How to read a week, and where it comes from, is on
[Read your weekly report](read-your-weekly-report.md).

## The numbers

This part is on its own page now: read [Report measures](../reference/report-measures.md#the-numbers).

<!-- measures moved: ../reference/report-measures.md -->

### Runs a person's word woke

This part is on its own page now: read [Runs a person's word woke](../reference/report-measures.md#runs-a-person-s-word-woke).

## Flow

The work in progress and the time it spends in each state, read from your issues on the ledger:

- Work in progress at the end: issues started before the window ends, and not in a final state when it ends.
- Time in each state: for each state, the median hours an issue spent in it, over the spells that ended in the window.
  A spell runs from the first move into a state to the first move into another. A comment or a new assignee in between
  neither starts nor ends one.

## Delivery

DORA's four measures, from your deploys joined to the changes each one shipped. The report shows them once the ledger
holds a deploy. The first is [Deploys](#deploys), above.

### Deploys per week

Deploys over the window's length in weeks. When your source holds deploys only from a date after the window starts,
the weeks count from that date, and the report names it.

### Change lead time, median hours

For each change a deploy in the window shipped first, the hours from when the change was opened to that deploy. A
change joins a deploy when its merge commit is among the deploy's commits. Commits that join no change are counted,
not timed.

### Change fail rate

Of the deploys in the window that shipped new changes, the share that failed. A deploy failed when a later deploy
rolled back from it or a change it shipped was reverted. It also failed when an incident's fix names it, or when the
next deploy carried a fix. A fix is a change, or the issue it names, marked by `fixes` in your `lifecycle.yml`. Until
anything carries that mark or names an incident, only reverts and rollbacks show a failure. Then the report shows "no
signal" when there were none, and "at least" before the share when there were some.

An incident's fix is a change that names the incident: the metadata `fixes_incident` on its issue, set to the
incident's issue, as the triage note asks Ops to set it. A change whose own record carries `fixes_incident` counts the
same: a merged commit's `Fixes-Incident: WX-58` line sets it. So does a fix a person named on the incident, with
`fix WX-59` on its issue or on Work > Incidents. Once the fix ships, the deploy live when the incident opened is the failed change. That is the last deploy
that shipped new changes before the incident opened, where the fix shipped. A change that names an incident counts
this way only, never as the next deploy's fix.

While an incident that opened in the window waits for its fix, the change fail rate and the time to recover are open.
The report shows them as not measured, or as "no signal" before anything carries a fix mark. An incident waits while a
fix it names is still to merge or ship. An open incident also waits while it has no fix that is open or merged: none
named yet, or every fix it named closed without merging. Under Delivery, the report names each incident and why. Its
data holds the same (`mand report --json`, `by_incident` and `open_because` under `delivery`). An incident closed with
no fix named, or with every fix closed without merging, is no change failure.

### Time to recover, median hours

For each failed deploy, the hours from it to the first later deploy that fixed it: the rollback, the deploy that
shipped the revert, or the one that shipped the fix. For a deploy an incident's fix names, the hours run from the
incident's opening instead, the first of its incidents when there are several. A failed deploy with no such deploy yet
is counted, not timed.
A deploy whose run failed is listed apart, since DORA does not count it as a failed change.

## What the rules said

What your rules said about each event in the window, by verdict:

| line | counts |
|---|---|
| Went ahead without a person | proceed |
| Needed a person's word | ask, with how many agreed with what your team did and how many did not. With no ask, it says there is nothing to compare. |
| Refused | refuse |
| Recorded only | record |

Below them, where your team and your rules differed: for each rule, how many times and on how many issues or changes.
Work started again after a pause is judged again, so one issue can count more than once there. A word said for several
issues counts once.

## Training records

Once the ledger holds a training record, the report shows who is current and who is due at the window's end. Read
[Training records](../workspace-management/training-records.md).

## Changes that came back

Of the changes merged in the window, the ones a later record showed were wrong. A change merged in the window can come
back after it ends, so this report reads the whole ledger.

- Merged changes that came back: a change came back when it was reverted after its merge, or when the issue it is for
  moved from done back to a state that is not final. Shown with the merged changes it is counted of, such as 2 of 14.
- Share of merged changes that came back: the changes that came back over the merged changes. "Not measured" while
  nothing merged.
- Came back: reverted, and Came back: issue reopened: how many came back each way. A change found both ways counts in
  each.
- Incidents: incidents that opened in the window, smoke tests left out. The ledger links no alert to the change behind
  it, so incidents stand beside the changes that came back, never in them.

Below them, each change that came back and what found it. Then the same count, split 3 ways. By impact class: the
change's, else its issue's. By repository, else the issue's board project. And by what your rules said at the merge:
went ahead without a person, needed a person's word, or recorded only, as in the watch week.

Last, each class with a [repeat request](../reference/rules/lifecycle.md#repeats), whether its fixes hold: the changes
merged for its request or the work under it, the times its class came back after the first of them merged, and the
lines they added to your engine code (`repeats.engine`), net: the lines added less the lines deleted, as the review
counts them. A number below 0 means the fixes left the engine shorter. The lines are read from each change as the
merge check last read it. "Engine lines unread" stands where a change was read before Mandately kept both counts. The monthly escapes review
reads it from `mand report`.

## Learning

What your team changed in how it works, read from the ledger.

- New versions of your rules: versions of your rules that a verdict first named in the window. The first version on
  the ledger is left out: it is where the record starts, not a change.
- Rule changes from repeated asks, merged: rule changes Mandately proposed because an ask kept getting the same
  answer, merged in the window. Each is a decision that became a rule. A rule widened on the watch's comparisons is
  left out: no ask was repeated.
- Skills changed: pushes of a new version of one of your team's skills in the window. The first push of each skill is
  left out.
- Skills changed after a run: of those, the ones that came after a run of an agent that held the version before. That
  run finished between the earlier version's push and this one: these are changes learned from runs.
- Agents changed, and Agents changed after a run: the same for your agents' definitions.

## Scripts and agents

What Mandately's scripts did in the window, against what your agents did.

- Moves by Mandately's scripts: the moves Mandately made as code, on any unit of work but an agent's run. Its own
  records, such as a redaction or a playbook read from your board, are left out, and so are erasures. A word said for
  several issues counts once. The report splits the moves by the part of Mandately its rules name, such as `minter` or
  `ask`.
- Moves by agents: the moves your agents made on the same units of work. An agent is an account your board marks as an agent, or
  one `people.yml` names.
- Share of moves by scripts: moves by scripts over moves by scripts and agents. "Not measured" while there are
  neither.
- Tokens per agent run, median: the tokens of each of your agents' runs that finished in the window, every kind added
  up. The median, over the runs that reported their usage. As in every count of runs, a run a person's word woke is
  left out.
- Tokens avoided by scripts: an estimate. For each part of Mandately, the units of work it moved times the median
  tokens of the run that would have moved them instead, one run per unit. That run is one of the agent named like the
  part, such as an agent Integrator for `integrator`, else any of your agents. "Not measured" while no run in the
  window reported its usage.

## Running without a person

Whether Mandately runs without a person stepping in, a day and over the last 7 whole days against the 7 before, each
number against its target: escape lines a day, repeat requests opened again, heals that hold, fixes by hand by a
person and the owner's answers a day. `mand health --json` gives them under `upkeep`. Each is counted as its source
counts it, and each target is a row of your rules: read
[Running without a person](../reference/rules/lifecycle.md#running-without-a-person).

## Issue age

The issues open at the end of the window: opened before it and not closed by then, an ask's issue left out. Each is
counted by how long it had been open then, in 6 buckets: under a day, 1 to 3 days, 3 to 7 days, 1 to 2 weeks, 2 to 4
weeks and over 4 weeks, with the median days open. Over a slice, its issues only.

## The rows behind a number

Each number opens the rows it counts, and Export as CSV gives the same rows as a file. They are counted by the same
function that counts the number, never another way: a count's rows, a median's spans with their hours, a share's
rows with what it reads of each, and a ratio's rows over merged changes, which open their own rows. A report section
counts your whole team, so its rows do too. Training records count people, so their rows are one per person: a person
due on any topic is due, with the topics that lapsed.

In the file, a value that starts with `=`, `+`, `-` or `@` is written after a `'`, so a spreadsheet shows it as text
and never runs it. The file starts with a byte-order mark, so a spreadsheet reads every title's letters.

## One slice of the work

Each number can be read for one slice of your work: one project, kind of work, impact class, playbook or agent. A
number keeps its definition above. The slice changes only which issues count, with their changes, runs, deploys and
incidents.

An issue is in a slice by what it holds:

- Project: its board project, else the project of the nearest issue above it.
- Kind of work: its own, else the kind of the nearest issue above it.
- Impact class: its own, else the class of the nearest issue above it.
- Playbook: its own, else the playbook of the nearest issue above it, else your file's
  [`default`](../reference/rules/playbooks.md#default).
- Agent: each agent whose runs worked on the issue itself, so an issue two agents worked on is in both slices. As in
  every count of runs, a run a person's word woke is left out.

An issue with no value, such as an issue in no project, is in a slice of its own: none. So the slices of one fact hold
every issue once, and their counts add up to the whole. By agent, they add up when one agent worked on each issue.

The rest follows its issue:

- A change counts in the slice of each issue it names.
- A run counts with its issue. By agent, only that agent's own runs count.
- A deploy counts in the slice of each change it carried. A deploy that carried two slices' changes counts in both,
  and when it failed, it failed in both.
- An incident counts with its issue, and with each change or issue of the slice that names it.
- An ask or a step counts with its issue.

What names no issue counts only in the whole report: a change with no issue, a bill, a seat, or a repeat deploy that
carried nothing new. So a slice's [Cost per merged change](#cost-per-merged-change) is the cost of its runs, as in a
window with no bills. The fix marks that [Change fail rate](#change-fail-rate) looks for are counted over your whole
ledger.

## By playbook phase

Flows · Issues on your stack's page shows how each phase of a playbook went over the last 14 days. An item counts for
the playbook its request runs. A phase with nothing recorded in the window says so in place of numbers.

- Released: of the playbook's requests that are no item of other work (with no parent, or under a parent that plans
  nothing, such as host-session work or a closed issue), those whose first `release` falls in the window, said by a
  person or, on a proposal, by the Reviewer. Median wait for release: for each of them, the hours from filed to that
  `release`. Waiting now: the open requests that nobody has released or started yet, on their own or with their
  parent (a request under host-session work a session took is released with it).
- Items and runs per item, for plan and build: the items with an agent run that started in the window, and for each
  of them, its agent runs in that phase, median. On a request, a run by an agent whose role may plan counts for plan
  until the first item under it starts. Every other run counts for build. As in every count of runs, a run a
  person's word woke is left out.
- Merged, and the median from opened to merged: [Merged changes](#merged-changes) and
  [Opened to merged](#opened-to-merged-median-hours), counted the same way, over the changes that name one of the
  playbook's items.
- Median in review: [Time in each state](#flow), for the state your board's review maps to, over the playbook's items.
- Ships and failed: [Deploys](#deploys), and the deploys whose run failed, of all your work. A deploy carries every
  playbook's changes.
- Incidents opened, closed, and the median from opened to closed: the incidents opened in the window, those closed in
  it, and for each closed one, the hours from opened to closed. An incident is its own item, so every one counts.
- Every other phase, read by [which phase an item is in](../reference/rules/playbooks.md#which-phase-an-item-is-in), over every item
  that runs the playbook: Ended, the items whose phase ended in the window on its own word or result (a phase a later
  one ended has no time of its own, and is left out); Median time in it, for each of them, the hours from the end of
  the phase before it, else from filed; In it now, the open items in that phase. Then each exit word, with the items
  it ended: Said ok, Switched on, Stayed off, Released, Parked, Dropped, Adopted, Stayed, Stopped. Sent back counts
  each `changes` said in the window.

Items with no playbook run your file's [`default`](../reference/rules/playbooks.md#default), so a phase counts them. Without a
`default`, they are counted apart, and no phase counts them.

## By project stage

Flows · Projects on your stack's page shows how each stage went over the last 90 days, from each project's start and
its moves between stages on your ledger. A project's stay at a stage runs from its start, or the move that brought it
there, to the move that took it on. A move that was refused moves nothing.

- Projects: the projects at the stage at any time in the window.
- Median in stage: of the stays at the stage that ended in the window, the days from start to end, median. While none
  ended, it says so.
- Back from the next stage: the projects moved back to the stage from the stage after it in the window. A project
  only moves forward today, so this reads 0.

## By agent

Agents on your stack's page shows what each agent did over the last 14 days, from the runs on your ledger that started
in that window.

- Runs: the agent's runs. Of them, finished, failed and still running. A run failed when it ended failed or timed out,
  or in the state your lifecycle gives a failed run. A run a usage limit stopped is counted apart: it waits for the
  limit to reset, and it did not fail.
- Issues: the issues those runs worked on, each once.
- Minutes, tokens and cost: their minutes as your board reported them, their tokens over the runs that reported usage,
  and their cost over the runs with a price. While a run with usage has no price, the cost is a lower bound.
- Woken by a word: as in every count of runs, a run a person's word woke is left out of the runs. It is counted on its
  own line.

## By the outcome layer's rules

The report also reads your rules for outcomes, playbooks and kinds of work. Read [`playbooks.yml`](../reference/rules/playbooks.md). These
lines come last, once for every project on your board with work in the window. A project with an outcome list gets
the outcome items line first. [`mand headline`](#the-numbers) shows the same lines below its
3 numbers.

Each line names its window and what it reads. A line with nothing to read shows "Not measured" and what it needs,
never 0. An agent's run belongs to the project of the issue it ran for, and an ask to its issue's project. Shifts are
for every project at once, so they come first.

### Outcome items

For a project with an outcome list: each item of the list, by where it stands now. The list is the one agreed on the
project's requests that carry a plan, each item once.

- True: no item that serves it is open.
- In work: an item that serves it is open and waits on nothing.
- Waiting: each open item that serves it waits. The report names what each one waits on.
- Dropped: a person's word let it leave the list.
- Not served: no item serves it, or each one that did was cancelled.

These follow [Every outcome item has a live path](../reference/rules/playbooks.md#every-outcome-item-has-a-live-path). Below them,
each change to the list in the window and whose word it was. Your board does not record who edits a project, so a
change made there shows "no person's word on the record". "Not measured" until a request takes the list, when it is
released.

### Work that serves an outcome

The run cost of agents' runs that finished in the window, by what their issue serves:

- An outcome: the issue is a person's word, or its lineage reaches one. On a plan, it names an outcome item.
- A standing row: the issue, or one above it, is standing work.
- Neither: an agent's own work that nobody asked for.

The share is outcome and standing over all the cost. The test is the one in
[Every item serves the outcome](../reference/rules/playbooks.md#every-item-serves-the-outcome). "Not measured" while no run finished
in the window, or none has a price. While a run has no price, the cost is a lower bound, and the report says so.

### Mix by run cost

The same run cost by the kind of work of the run's issue: feature, defect, risk, debt and not typed, as shares. An
issue with no kind takes the kind of the nearest issue above it that has one. Beside it, your intent from
[`mix`](../reference/rules/playbooks.md#mix), or "Intent: not set".

### Re-typed

How many issues changed their kind of work in the window, from the ledger's `kinds.retyped` lines. An issue re-typed
twice counts once, and each of its changes shows under it. Read
[How a re-type shows](../reference/rules/playbooks.md#how-a-re-type-shows).

### Mix by people's minutes

The mix by the minutes people spend: the minutes [Oversight hours per merged change](#oversight-hours-per-merged-change)
counts, by the kind of work of the issue each act was for. It shows "Not measured" while nobody answered, closed a step
or reviewed a change in the window.

### Shifts

Each shift raised in the window, by the trigger in `shift.yml` that raised it, and how long it lasted. One still
standing counts up to the window's end, or to now. What kept moving is the issues that changed state while it stood, by
kind of work. A person's `shift` on the control issue is left out: it is a lever, not a raised shift. "Not measured"
while no shift was raised and none can be: `shift.yml` has no trigger, or the watch reads no control issue.

### Events past their expected pass

The issues found in the window with no live path, by the check
[Every outcome item has a live path](../reference/rules/playbooks.md#every-outcome-item-has-a-live-path), because their owner's day
to pass has gone by. Under it, "Waits with no owner or no expected pass" counts the issues found with a wait that names
no owner, or neither an owner nor a day it should pass: these have no day to be past. An issue found both ways counts
on both lines, once each. A finding recorded before Mandately kept how its wait lapsed is counted apart.

### Cancels of serving work

The issues that serve an outcome or a standing row and were cancelled in the window. Their reason shows "Not measured":
your board records no reason for a cancel.

### Builds waiting on a rollout or an outside party

The builds found waiting on a ship or on an outside party, by the check
[Building waits only on building](../reference/rules/playbooks.md#building-waits-only-on-building), that waited in the window.
Each build counts once, and once under each wait it was found on. A finding counts from the pass of the watch that
found it to the pass that found it no longer waits, or to the window's end. When what was found changes, the check
finds it again for the same build, so a build's hours are the hours in the window that any of its findings covers,
each hour once. A finding recorded before Mandately kept which wait it was is counted apart.

### Asks

The asks answered in the window: how many, and the minutes from the start of the wait to the word, the median. Then
the same for each person who answered.

For each kind of exit, the word the ask waited for, such as `release` or `go`: the share given unchanged. A word
given unchanged is the reply the ask recommended. A word given unchanged nearly every time is a rule you can write
instead. Asks keep their recommended reply from this version of Mandately on. An exit whose asks carry none shows
"Not measured".

### Phases past their appetite

Agents' runs in each phase of a playbook above its `appetite`, for each request an agent run in the window was for.
Each run counts to `plan` or `build`: a run on the request by an agent whose role may plan counts for plan until the
first issue under it starts, and every other run counts for build. The count is every run before the window's end, on
the request and on the issues under it, against its playbook's appetite for that phase.

Beside them, the phase each of those runs' issues is in at the window's end, as the Projects page shows it
([which phase an item is in](../reference/rules/playbooks.md#which-phase-an-item-is-in)). "Not measured" while no run in the window
was on an issue with a playbook.

### Rework by playbook

The issues sent back in the window, by their playbook. An issue was sent back when the Reviewer asked for changes,
or when it moved into a review state for the second time or more. A review state is one your `lifecycle.yml` gives to
the reviewer.

## Read more

- [Read your weekly report](read-your-weekly-report.md): a week, in the order to read it.
- [The baseline](the-baseline.md): what your history is measured from.
- [Grafana pages and slicing](grafana-pages-and-slicing.md): the same numbers on Grafana, and one slice of the work.
- [Your first week](../getting-started/your-first-week.md#what-a-report-shows): what a report shows, in brief.
- [Retention](../workspace-management/retention.md): how long the ledger keeps each row.
- [Keep, export and verify](../workspace-management/keep-export-and-verify.md): the signed export.
