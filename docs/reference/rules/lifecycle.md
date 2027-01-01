# lifecycle.yml

`lifecycle.yml` names the states work moves through, maps your board's statuses to them, and says how your team marks
a fix for something a deploy broke. The measures read it: flow time, work in progress, time in each state and the
change fail rate. It can also say how long the ledger keeps a closed row of each kind.

## Change it in the app

Each part of `lifecycle.yml` is on the screen of the work it moves. Flows > Issues holds the requests, builds,
runs and steps, and under Every playbook what each wait holds, who holds work, what a plan adopts, where no plan is
filed, what lifts a hold, the learnings' key and how host-session work is taken. Flows > Pull requests holds the
changes, and on Checks and reviews their re-runs, the test command, how a red main is read and when work closes on
landing. Flows > Incidents holds the incidents with their asks and fixes. Flows > Loops holds the reactions, the
budgets, key rotation, the writes, when quiet work is a crack, when a finding that keeps coming back files its
request, and the signature. Now > Inbox holds which asks reach a person, what a reply does to one, and what the step
tool refuses. Reports > Record > Retention holds how long rows are kept, and Settings > Company > Words your team's
own words.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Every kind of work

Each kind of row on the [ledger](../ledger-kinds.md) that waits on someone has a block here, with its states. Give any
state an `owner` and a `timeout_h`, and a person is asked when work waits there too long. Give it `limits`, and an
agent is woken first. Read [Timeouts](#timeouts).

| kind on the ledger | block | its states |
|---|---|---|
| `request` | `request` | yours, mapped from your board's statuses |
| `build` | `build` | yours, mapped from your board's statuses |
| `land` | `change` | yours, moved by your git provider's events |
| `run` | `run` | yours, moved by your board's run events |
| `step` | `step` | yours, moved by your board's step events |
| `ship` | `ship` | Mandately's: `riding`, `stopped`, `failed`, `shipped` |
| `spend` | `spend` | Mandately's: `open`, `warned`, `past_cap`, `unknown`, `closed` |
| `incident` | `incident` | Mandately's: `open`, `triaging`, `waiting`, `resolved`, `closed` |
| `rotation` | `rotation` | Mandately's: `current`, `due`, `retired`; the `due` owner is asked once for each due day |

The other kinds have no lifecycle: `ask`, `agent`, `skill`, `box`, `proposal`, `literacy` and `canary`. An ask closes
when someone answers it, a canary when it has its result, and the others are records.

Where the states are yours, Mandately checks 2 things when it loads the file. Each state must be reachable: a board
status or an event moves work into it. And at least one reachable state must be `terminal`, so work in every other
state has a way to end. Where the states are Mandately's, keep the names and give each one an owner and a wait.

A file written before a block existed takes the block from the default below.

### Categories

Each state has a category: what it means, whatever its name. Any team's states then read the same way. There are 5
categories: `backlog`, `unstarted`, `started`, `completed` and `cancelled`. Give a state its category with `category`:

```yaml title=".mandately/lifecycle.yml"
request:
  states:
    triage: {owner: team, category: unstarted}
    shipped: {terminal: true, category: completed}
```

The default pack gives every state of every block its category. A state without one takes it in this order:

1. A `terminal` state is `cancelled` when its name says cancel, such as `cancelled`. It is also `cancelled` when a
   state's `close_to` names it: work that waited too long closes there. Any other terminal state is `completed`.
2. A request's or a build's state takes the category of the board status that maps to it in `board_status`, where
   that status is named as your board's category: `backlog` is `backlog`, `todo` is `unstarted`, `done` is
   `completed` and `cancelled` is `cancelled`. `in_progress`, `in_review` and `blocked` are `started`. Where 2 such
   statuses map to a state, the first in the file decides.
3. Any other state is `started`.

So a file written before categories existed loads as it is.

## Requests

A request is a piece of work on your board. Its settings sit under `request`.

### `start`

The state that starts work. Moving work into it is where its class's `start` right applies. Flow time runs from the
release, or from the move into this state when the work needed none.

### `done`

The state that means finished. Flow time ends here, and the work counts as done.

### `states`

Each state your work can be in. A state may carry:

- `owner`: who holds work in this state: `owner`, `team`, `assignee`, `reviewer`, or a right in `people.yml`,
  such as `release`, `go`, `ship` or one of your roles. Any other word is refused when your rules load, naming the
  state.
- `terminal`: `true` when work in this state is over, done or cancelled.
- `category`: what the state means, whatever its name: `backlog`, `unstarted`, `started`, `completed` or
  `cancelled`. Without it, the state takes one. Read [Categories](#categories).
- `timeout_h`: how many hours work may wait in this state. Past it, the person the wait is on gets an ask. Read
  [Timeouts](#timeouts). `mand defaults` reads how long your work waited in each state and proposes a `timeout_h` for
  each state that has one: read [Numbers from your ledger](../../agents-and-automation/the-schedule.md#numbers-from-your-ledger).
- `repeat_h`: how many hours after that ask the same people are asked again. It needs a `timeout_h`.
- `escalate_to`: a role in `people.yml`, or `owner`. When the work still waits `repeat_h` hours after the second ask,
  the people who hold this role are asked. It needs a `repeat_h`.
- `close_after_h`: how many hours after the last ask work that still waits here closes. It needs a `timeout_h` and a
  `close_to`. Read [Close work that waits](#close-work-that-waits).
- `close_to`: the state work moves to when it closes, such as `cancelled`. It is a terminal state of the same block.
  In a run's states it needs only a `timeout_h`. Read [End a run with no end](#end-a-run-with-no-end).
- `ask`: whom the `timeout_h` asks go to when that is not the state's `owner`: `owner`, or a role in `people.yml`. It
  needs a `timeout_h`.
- `ask_routes`: on a request's or a build's state, the work its `timeout_h` asks are about, by the route intake gave
  it, such as `[request]`. Every route without it. It needs a `timeout_h`. Read [Routes](#routes).
- `ask_held`: on a request's or a build's state, the merged work its `timeout_h` asks are about, by what holds its
  close, such as `[pass]`. Every merged work without it. It needs a `timeout_h`. Read [`merged`](#merged).
- `ask_replies`: the replies its `timeout_h` asks offer instead of moving the work or `hold`: one or more of
  `continue`, `park` and `cancel`. Read [Decide how it goes on](#decide-how-it-goes-on).
- `limits`: the agents woken before anyone is asked. Read [Wake an agent first](#wake-an-agent-first).
- `review`: on a request's or a build's state, a review step: work here waits for the review of the roles `by` names,
  such as `{by: [Reviewer]}`, and its pass moves the work on. Read [Review steps](#review-steps).
- `unless`: the holds the state's limits and its asks wait behind, from the table in [Reactions](#reactions). Read
  [What holds a time limit](#what-holds-a-time-limit). A limit takes more of its own, such as `waits_slot` on a limit
  for items: an item that waits only for its role's free slot is not stalled.

Every state of every block takes these keys, the states Mandately names too.

### `board_status`

Your board's statuses, each mapped to a state. `mand init` maps your board's own by category: a status goes where
the pack maps its category, else to the state of that name. Else it goes to the first state of the same
[category](#categories), such as `started` for a board's `in_review`. A status with no mapping keeps the board's own
word.

### `changes`

The state a review that asks for changes sends the work back to, the one where it is built: the default pack's is
`changes: in_progress`, for requests and builds. Leave it out to send nothing back, and nobody is told of the
changes. When the Reviewer asks for changes, Mandately moves the issue to the board status that means
that state and wakes the agent the issue is assigned to. Work assigned to nobody or to a squad wakes the agent of its
latest run whose role may `build`, the one that built it on a mention. Work a person holds wakes nobody: it is theirs,
and the issue says so. The agent is told who asked, at which commit and in which comment, and the review's findings,
so it fixes them on the same branch and hands the work in again. The review state's time limit then no longer
counts, because the work is back where it is built.

Each review sends the work back once. A round past `review_rounds` sends nothing back until a person decides it: their
`release` sends it back once, from the time of their word, and a `go` or a `hold` sends nothing. Nothing is
sent back while the work, or a request above it, is on hold, while the work is parked, has a day to come or comes
`after` open work, or while the control issue's `hold` or `stop` stands. A `pause` holds back only work that is not
expedite. While it waits, Mandately says so once on the issue, and it sends the work back once the wait ends, however
long that takes. When a run of the agent it would wake started on the issue after the review, or waits in your board's
queue, the issue is moved and nobody is woken. A run of the reviewer or of any other agent counts for nothing here.
When nobody can be woken (no agent built it, the agent it is assigned to is not on your board, or your board starts no
runs), Mandately says why once on the issue. A move or a wake your board turns away is tried again on the next pass.
It needs your board's writes on, `dispatch` among them. Without `changes`, nothing is sent back. It is a row of
[Reactions](#reactions): two rows, `{when: [review_changes, run_since, not paused, not on_hold, not parked, not
after_open], then: [move <state>, nobody]}` and `{when: [review_changes, not paused, not on_hold, not parked, not
after_open, not run_going], then: [move <state>, wake assignee]}`.

### `passed`

Optional: the state a pass of the last review step moves the work to, such as `passed: approved`. It is a state of the
same block that is no review step and does not end the work. No board status needs to mean it: the issue keeps the
status it was handed in with. Without it, the work stays in its last review step after the pass, and that step's time
limits go on counting. Read [Review steps](#review-steps).

### Review steps

Who reviews a change, and in what order, is a row in your states. A state with `review` is a review step:

```yaml title=".mandately/lifecycle.yml"
request:
  passed: approved
  states:
    in_review: {owner: reviewer, review: {by: [Conductor]}}
    reviewed: {owner: reviewer, review: {by: [Reviewer]},
               limits: [{after_min: 30, then: wake Reviewer, why: a review waits, max: 3}]}
    approved: {owner: team}
```

1. Work handed in for review enters the first step, `in_review` here. The merge check asks that step's role, the
   Conductor, to review the change at its latest commit.
2. Its pass moves the work to the next step, `reviewed`, and the merge check asks the Reviewer at the same commit.
   The steps run in the order the file lists them.
3. The pass of the last step moves the work to `passed`. The change merges once each step passed its latest commit, in
   that order, each pass after the one before it.
4. A `changes` from any step sends the work back where [`changes`](#changes) says, and counts a round of that step.

A push after a review asks every step again, from the first. The work moves back to the first step the push left
unpassed, so that step's time limits count again and a later step's stay quiet. A pass given before the step before
it passed counts for nothing. Each step's role is woken once per commit: a [Reactions](#reactions) row that wakes it
as the work enters the step and the merge check's request are one wake, and whichever comes first, the other wakes
nobody.

When an issue has more than one change, for example one in each of two repos, each change's latest commit goes
through the steps on its own. The work moves to the next step once every change passed this one. The wake as it
enters the next step names each change and its commit, and a later time limit names the ones still waiting. The
merge check asks only about a commit that wake did not name.

Each step counts its own rounds of changes: `review.rounds`, else
[`review_rounds`](classes.md#review-rounds). Each step may carry its own time limits, which stop once a pass moves the
work on.

`by` names roles of your [role register](../../agents-and-automation/roles/index.md). A step without `by` takes the roles in
[`review_by`](../../workspace-management/people-and-rights.md#review-by), else every role that may `review`. A file whose states name no `review` has one
step: the state the reviewer owns, as before. To add, remove or reorder a step, add, remove or move its row. Name
the last step's `passed` state, or `review`, in [`merge`](classes.md#classes), so removing a step stays one row.

## Builds

A build is a sub-issue: one piece of a request's work, such as one item of an agent's plan.

### `build`

The `states` a build moves through, its `board_status` and its `changes`, as for a request, with the same keys on each
state. A build starts and ends inside its request, so it takes no `start` or `done`. Mandately records a sub-issue as a request today. This block holds a
build's states for a connection that records sub-issues as builds.

## Changes

A change is a pull request, or a push to your default branch. On the ledger it is a `land` row, and `change` is its
lifecycle.

### `change`

The `states` a change moves through, and the `events` from your git provider that move it. Rename the states as you
like. The events are the connection's: `pr.opened`, `pr.review`, `pr.approved`, `pr.merged`, `push.main`,
`pr.closed` and `change.reverted`. `pr.opened` and `pr.merged` must be there.

Optional: `unstarted_after_min`, the minutes after a change passed its merge check, with none of its required checks
started, before Mandately asks the forge why: 10 in the default pack. GitHub runs no checks on a pull request that
conflicts with its base, so such a change is not waiting for its checks. It is brought up to date when being behind is
why and it merges cleanly, or when it conflicts only over copies of main's files a board's runtime made, and otherwise
its conflict goes to the agent that may build, once for each commit. When neither
applies, such as a pull request retargeted or marked ready, which starts no run, the issue hears it once and the agent
that may build is woken: its reason is `no_run`. Read [Integrator](../../agents-and-automation/roles/integrator.md). Without it, the change
waits for its checks.

Optional: `red_retry`, whether a change whose required check is red at a commit gets fresh runs there before its
agent is told: `true` in the default pack, and on when left out. It is brought up to date when your main branch
requires branches to be up to date and the change is behind it and merges cleanly, and otherwise its failed jobs run
again, up to `reruns` times for the commit. A red on the last of them goes to the agent. A commit is brought up to
date once, which spends none of its re-runs, and a commit that Mandately's own update made is never brought up to date
again. With `false`, the agent is told at once.

Optional: `reruns`, how many times the failed jobs of a commit's red checks run again: 2 in the default pack and when
left out. The Integrator runs them again before the agent is told, and after that on the agent's ask through its
`rerun` tool, while the commit has re-runs left. Bringing a change up to date spends none of them, and neither does
a re-run the forge turns away because its run is still going: it runs on a later pass, once the run has ended. With
`0`, a red goes to the agent after its update, or at once.
Read [A required check that is red](../../work-and-ships/landing.md#a-required-check-that-is-red).

Optional: `stands`, why each open change stands where it does on Work > Pull requests. Each row has `when` (facts that
must all hold, each optionally `not`), `then` (whom the change waits on: `person`, `agent`, `rule` or `none`) and
`why`. It may have `say` (the sentence), `rule` (the file and key that decide it, such as `classes.yml review_rounds`;
without it, the merge check's own), `clears` (who clears it) and `word` (the word a person may give on its issue). The first row that holds decides, and
the last row, with `when: []`, catches all. Each names values in braces, filled in when the row decides; a value
alone, such as `{builder}`, is given whole. Left out, the default pack's rows decide.

| facts | what holds |
|---|---|
| the merge check's reason | `passed`, `go`, `review`, `changes` (changes asked), `rounds` (past the review rounds), `consent`, `hold`, `steward` (waits for the Steward), `parked`, `cancelled`, `land_after`, `trial` (a trial of an outside pull request), `box` (its test box check), `look` (a person's `ok` to its look), `unjudged` |
| its required checks, once the merge check passed | `ci_red`, `ci_main` (red only where main is red too), `ci_unstarted`, `ci_with` (green, waiting for the changes it lands with), `ci_refused` (the forge did not merge it), `ci_own` (a person's own change), `ci_running` |
| besides | `steward_passed`, `steward_changes` (the Steward asked for changes on an owner's path), `owner_paths` (a path waits for the owner's go), `consent_keys` (only credential names are outside the consent), `box_record` (its box check at this commit was a record run that passed) |

The values a row fills in: `sha`, `issue`, `class`, `ci_names`, `ci_names_or`, `lands_with`, `with_said`,
`forge_said`, `review_passed`, `stewards`, `changes_by`, `owners`, `go_from`, `reviewers_or`, `round`, `round_n`,
`rounds_of`, `rounds_set`, `consent_lines`, `held_by`, `steward_name` and `day`. Given whole: `ci_rule`, the rule
the checks' mark names; `builder`, `reviewers`, `steward_agent`, `go_people`, `release_people` and `go_holders`, who
clears it; `go_word` and `widen_word`, the word. For `look`, `look_from` names the people its look ask goes to, and
`look_people`, given whole, is who clears it.

```yaml title=".mandately/lifecycle.yml"
change:
  stands:
    - {when: [ci_red], then: agent, rule: "{ci_rule}", clears: "{builder}",
       say: "A required check is red at {sha}: {ci_names_or}. Its builder was told what failed.",
       why: its builder fixes a red check}
    # ...
    - {when: [], then: none, rule: core/gate.py gate.merge_check, say: "The watch has not judged this head yet.",
       why: the watch has not judged it}
```

## Agent runs

A run is one agent working on one issue, from its start to its finish. Your board reports the runs of the agents it
starts.

### `run`

The `states` a run moves through, and the `events` that move it. `run.started` moves a run into its first state.
`run.finished` moves it by the run's outcome: `ok`, `failed`, `cancelled` or `timed_out`. Rename the states as you
like. Both events must be there.

Optional: `run.queued`, for a run your board has made that no agent has started yet. It moves the run into the state
you name, `queued` in the default pack. Without the event in your file, such a run is still recorded, as `queued`.
Optional too: `run.refused`, the state a run takes when it was refused before its agent started.

Optional: `wakes`, the run ends that wake an agent, so work never stays with nobody moving it. Each row has a name
of your own:

```yaml title=".mandately/lifecycle.yml"
run:
  wakes:
    failed: {when: [run_ended, state is failed, not paused, not usage_stopped, not control_cancelled, not on_hold,
                    not run_going], then: wake Conductor, why: a run failed, within_h: 24}
    empty: {when: [run_ended, 'state in [done, cancelled]', not paused, not usage_stopped, not control_cancelled,
                   not on_hold, not run_going, not left_something], then: wake Conductor, why: a run left nothing,
            after_min: 12, within_h: 24}
```

Each is a `run_ended` row of [Reactions](#reactions), `when`, `then: wake <role>` and `why`:

- `state is <end>` or `state in [...]`: the run's end states that wake, terminal states of the block.
- `wake <role>`: the role in your register whose agent is woken on the run's issue.
- `after_min`: the minutes past the run's end it waits, 0 unless you say otherwise; `within_h`, how old an end may
  be, 24 as `mand upgrade` writes it.
- `not left_something`: wake only when nothing came from the run's agent on the issue since the run started: no
  comment, note, ask or step.
- `work is <state>` or `work in [...]`: optional, the states its work is in when the run's end counts, such as
  `work is building`. Without it, any open work counts.
- More holds from [Reactions](#reactions), each `not` and the hold, such as `not waits_elsewhere`. Before rules format
  5 a row named `states`, `role`, `empty`, `work` and `unless`, and the holds `paused`, `usage_stopped`,
  `control_cancelled`, `on_hold` and `run_going` went with every row; `mand upgrade` writes them into each.

Only the run of the agent the issue is assigned to counts, and the woken agent is never woken about its own run. A
failed run's wake quotes its error. Nobody is woken while a run goes on the issue, for a run a usage limit stopped or
your `pause`, `stop` or a `hold`'s stop cancelled (each starts again by itself), while the work or an issue above it is
on hold, or once
the issue is closed. Your control issue's `hold` and `stop` hold every wake, and its `pause` holds work that is not
expedite. Each run wakes once, and a run that ended before the rule first ran wakes nobody. Without `wakes`, nothing
is woken. Each row is a `run.ended` row of [Reactions](#reactions).

Optional: a `timeout_h` and a `close_to` on a state, to end a run whose end your board never reported, or one nothing
started. Read [End a run with no end](#end-a-run-with-no-end).

`starts`: how soon a run must start once an item is given to an agent, or another agent's comment mentions one, and
how often the agent is woken again when none did:

```yaml title=".mandately/lifecycle.yml"
run:
  starts: {within_min: 5, retries: 1, every_min: 5}
```

- `within_min`: the minutes after the assignment or the mention by which a run of that agent must have started.
- `retries`: how many times the agent is woken again, with one comment that mentions it alone. 0 wakes nobody.
- `every_min`: the minutes between one retry and the next, and after the last before it counts as spent.

Each miss is recorded once, and `mand health` shows it until a run starts or the issue closes. A retry waits while a
`hold`, `pause` or `stop` stands, or the agent's seat is at its usage limit. Without `starts`, your file takes the
default pack's, which tries once after 5 minutes.

What a run's tokens cost comes from [prices.yml](prices.md).

## Steps

A step is one thing only a person can do, on their own machine, filed as an issue of its own.

### `step`

The `states` a step moves through, and the `events` that move it. `step.opened` moves a step into its first state.
`step.closed` moves it by the step's result: `ok`, `failed` or `cancelled`. Rename the states as you like. Both events
must be there.

A step marked a duplicate on your board is cancelled. A step is also cancelled once every issue its `blocks` names
(never `live`) closed after it was filed: nothing waits on it then. Mandately cancels it on your board with a note that
says why, and the ledger records it under the rule `close.step`. Its request closing is no reason, since a step is often
due after its request ships, and a step that blocks nothing waits for its person. A step filed after the issues it
blocks closed stays open: it was filed for that closed work on purpose. In the watch week, or with one of the board's
writes off, it stays open.

A run of a step that did not work stays open on its person's Inbox: its command exited other than 0, its output
lacked the text `expect` names, or a file it sends back (`returns`) was missing, too big or not sent. The runner sends only the result, never the output, which stays on the person's
machine. The watch names it as [`failed_steps`](#work-that-does-not-flow), and its
[heal](heals.md#a-step-that-did-not-work) wakes the agent that filed it to fix the command.

### `step.conditions`

Optional: the `do` an agent's `step` tool refuses to file when the step names no `after` and no day, each a `pattern`
and `why`. A `pattern` is a regular expression, searched for anywhere in the step's `do`. The refusal tells the agent
the row's `why`, so `why` says which mark to set. A step with a mark waits as work does: its person sees it once that
is met. Read [A step that waits](../../work-and-ships/steps-for-a-person.md#a-step-that-waits). Without
`conditions`, your file takes the default pack's row:

```yaml title="The default pack's row"
step:
  conditions:
    - pattern: '^\W*(?i:after|once|when|as soon as)\b'
      why: "`do` opens with what the step waits for, so its person would see it before that is met. ..."
```

It refuses a `do` that opens with After, Once, When or As soon as, in any case and after any markup, such as "Once
WX-12 has merged, upload the key". Such a step reached its person the moment it was filed, its due time running. A
`step` block of yours with its own `conditions` replaces this row. Name `conditions: []` to refuse none.

### `step.refuse`

Optional: the commands an agent's `step` tool refuses to file, each a `pattern` and `why`. A `pattern` is a regular
expression, searched for anywhere in the command. The refusal tells the agent the row's `why`, so `why` says what to
write instead. Without `refuse`, your file takes the default pack's rows:

```yaml title="The default pack's rows"
step:
  refuse:
    - pattern: '--(?:content|description)-(?:stdin|file)\b'
      why: "`--content-stdin`, `--content-file` and their `--description` forms post what the command wrote to the board, ..."
    - pattern: '--(?:content|description)(?:=|\s+)(?:"[^"]*[$`]|[$`])'
      why: "`--content` or `--description` with `$(...)`, backticks or a variable posts what the command printed to the board, ..."
    - pattern: '--attachment\b'
      why: "`--attachment` sends a file from its person's machine that their card never names. ..."
    - pattern: '^(?:[^''"\\;]|\\.|''[^'']*''|"(?:[^"\\]|\\.)*"|;(?!\s*rm\b))*;\s*rm\b'
      why: "a `; rm` after the command makes the whole command exit as `rm` does, ..."
```

The first two refuse a command that posts its own output to your board, as a note or a description: from a file,
from its input, or from `$(...)`. A step's output never leaves its person's machine, not even scrubbed, and the runner
posts none of it. So the agent makes the command check what it needs and print a line `expect` names, writes what it
needs back to a file named in `returns`, or asks the person to reply with what they saw. The third refuses a file the
command attaches itself: the agent names the file in `returns` instead, so the person's card names it before they run
it, and their runner attaches it to the request after a run that worked. Four steps attached their own files before
6 December 2026. Literal text and a new issue are still filed. The fourth refuses a `; rm` outside quotes, which makes the whole command exit 0 after a failure. A step on 5 December 2026 did both: its
note went to a `mktemp` file, and a trailing `; rm -f` hid the refusal. A `step` block of yours with its own `refuse`
replaces these rows. Name `refuse: []` to refuse none.

## Trains

A train is everything one `ship` puts in front of users: each request its deploys carry, in every repository. Read
[The ship path](../../work-and-ships/ships-and-the-daily-departure.md#the-ship-path) for what Mandately checks around each deploy.

### `ship`

Optional: the `states` a train moves through. Mandately moves it between them, so the 4 names stay as they are. Give
a state an `owner` and a `timeout_h` to be asked when a train waits there too long. Without the block, the default
above applies.

- `riding`: its deploys are running.
- `stopped`: a deploy waits for a person's word, came back skipped or cancelled, or took too long to come back.
- `failed`: a deploy or its smoke check failed. A person says `rollback` or `rollforward`.
- `shipped`: every deploy came back a success. Only this state is `terminal`.

A deploy's own row keeps your git provider's word for how it ended, such as `success`, and is closed when it arrives.

## Budgets

A budget's month is its spend against its cap in [prices.yml](prices.md), read once a day.

### `spend`

Optional: the `states` a budget's month moves through. Mandately moves it between them, so the 5 names stay as they
are. Give a state an `owner` and a `timeout_h` to be asked when a budget stays there too long. Its ask offers `hold`
alone: read [Timeouts](#timeouts). Without the block, the default above applies.

- `open`: under its warn share.
- `warned`: past its warn share, or its pace reaches the cap before the month ends.
- `past_cap`: it reached the cap.
- `unknown`: its runs have no cost yet, so it has no total.
- `closed`: the month ended. Only this state is `terminal`.

The ask about a budget goes on the issue Mandately filed for it. A budget with no issue yet gets no ask, and the
ledger still records that it waited too long.

## Incidents

An incident is an alert that fired, with its issue on your board for the [Ops](../../agents-and-automation/roles/ops.md) agent. It comes from
your [alerts connection](../../integrations/alerts.md). Where it comes from, its severity and how the fix is marked are on
[Incidents](../../work-and-ships/incidents.md).

### `incident`

Optional: the `states` an incident moves through. Mandately moves it between them, so the 5 names stay as they are.
Give a state an `owner` and a `timeout_h` to be asked when an incident waits there too long. Its `limits` wake an agent
first, in the same rows as any state's: read [Wake an agent first](#wake-an-agent-first). They act on the incident's
issue, so `then: wake assignee` on `resolved` wakes the agent that holds it, such as Ops, to write the outcome and
close it; with `counts: work`, once per incident. Without the block, the default above applies.

- `open`: on the ledger, with no issue yet. The board's writes are off, or the board did not take the issue.
- `triaging`: its issue is with the Ops agent, or with the person it was assigned to.
- `waiting`: nobody triages it, so the owner was asked.
- `resolved`: the alert stopped firing. The issue stays open until someone writes the outcome and closes it.
- `closed`: its issue closed, and the incident keeps the issue's outcome. Only this state is `terminal`.

## Main's checks

A check your main branch requires can end red on main itself. Each such red is a row on the ledger until the check is
green there again, main no longer requires it, `sensitive.yml` lists it as known red, or `git.repos` no longer lists
its repository. Read [When main is red](../../work-and-ships/landing.md#when-main-is-red).

### The `main` block

Optional. Without the block, the default above applies.

- `red`: the ends that make a check red on main, such as `failure` and `timed_out`. Any other end, such as `cancelled`,
  is no verdict: the check keeps the last one it had.
- `rerun`: how many times the failed jobs of its run are run again at a commit before anyone is told, 1 by default.
  It also runs again after an end with no verdict. With 0, nothing runs again. A re-run the forge turns away because
  the run is still going counts for nothing: it runs on a later pass, once the run has ended.
- `holds`: rows over the fact `own_change` (a person `people.yml` names opened the change). A row whose `then` is
  `same_check` makes a change that is red only in checks that are red on main wait for main, brought up to date once
  main is green; by default, every change no person opened. With only the catch-all, `none`, main holds nothing. A
  change that is green in its own checks never waits for main.
- `wake`: the role whose agent hears a red that stays after the re-run, such as `{role: Reviewer}`. It is woken once
  for that red, on the issue whose merge made the commit. Without it, the red is in `mand health` and in the pass's
  lines.
- `incident`: when a repository's red main is an incident, as rows. The first row whose facts all hold gives the
  severity, such as `sev 2`, or `none`. The facts: `red`, a check is red after its re-runs; `no_verdict`, one ended
  with no verdict after them, such as a job cancelled at its time limit; `rerunning`, one's failed jobs are running
  again. The incident is open while a row gives a severity, and your [team chat](../../integrations/team-chat.md#its-settings) hears it as
  `incident.opened`. Once the rows say `none`, it closes with the minutes main was red, and the chat hears
  `incident.resolved`. The issue that fixes it names the repository in its metadata `fixes_main`, which
  [`selection.yml`](../../workspace-management/how-rules-work.md) rows read as the fact `fixes_red_main`. A block of your own without `incident` takes the
  default rows: `sev 2` for `red` and for `no_verdict`. To turn it off, keep only `{when: [], then: none, why: ...}`.
- `flaky`: where a check that keeps passing on its re-run is said. Each entry has a `repo`, a `check` (the check's or
  a job's name, or a pattern such as `e2e*`) and the `issue` that fixes it. From the second flake in `flaky_days`, 14
  by default, each one is one comment on that issue.
- `test_line`: a pattern with one group that reads a failed test's name from a job's log, line by line, such as
  `'^(?:FAILED|ERROR)\s+(\S+)'` for pytest. The flake's record keeps those names, and so do a change's red and a
  failed box check, which Mandately compares with other reds to find one that is not the change's own. A red on main
  and its flake comment name each test with the line that matched, such as `FAILED <test> - AssertionError: ...`.
- `states`: Mandately moves the row, so the 4 names stay as they are. Give `red` an `owner` and a `timeout_h` to be
  asked when main stays red too long. Only a green run moves it out of `red`, so its ask offers `hold` alone: read
  [Timeouts](#timeouts).

The states:

- `rerun`: the check ended red or with no verdict, and its failed jobs are running again.
- `red`: still not green after that, or nothing could run it again. Someone has to look.
- `flaky`: it passed when run again at the same commit. This state is `terminal`.
- `green`: it passed at a later commit, or after an end with no verdict. A row also closes as `green` without a pass
  once main no longer requires its check, `sensitive.yml` lists the check as known red, or `git.repos` no longer lists
  its repository. This state is `terminal`.

```yaml title=".mandately/lifecycle.yml"
main:
  red: [failure, error, timed_out, startup_failure]
  rerun: 1
  holds:
    - {when: [not own_change], then: same_check, why: an agent's change red only where main is red}
    - {when: [], then: none, why: a red main holds nothing}
  wake: {role: Reviewer}
  incident:
    - {when: [red], then: sev 2, why: "main stayed red after its re-runs"}
    - {when: [no_verdict], then: sev 2, why: "a check ended with no verdict after its re-runs"}
    - {when: [], then: none, why: "main is green, or its re-run has not ended yet"}
  flaky:
    - {repo: api, check: 'e2e*', issue: WX-12}
  flaky_days: 14
  states:
    rerun: {}
    red: {owner: owner, timeout_h: 2}
    flaky: {terminal: true}
    green: {terminal: true}
```

## Key rotation

Each key your team names in [`keys.yml`](keys.md) is a row on the ledger, with the day it is due to be rotated.

### `rotation`

Optional: the `states` a key moves through. Mandately moves it between them, so the three names stay as they are.
The `due` state's `owner` is who is asked when a key falls due: `owner`, or a role in `people.yml`. Without the block,
the default above applies.

- `current`: its due day is ahead.
- `due`: its due day has come, and it waits to be rotated.
- `retired`: `keys.yml` no longer names it. Only this state is `terminal`.

## Fixes

### `fixes`

How your team marks a fix for something a deploy broke. A change carrying the mark, on itself or on the issue it
names, means the deploy before it failed. Any one match counts:

- `labels`: a label on the pull request or the issue.
- `projects`: a board project that holds only incidents.
- `metadata`: a board field and the value, or a list of values, that marks a fix, or `"*"` for any value. Each is read
  as a [metadata term](../../work-and-ships/who-starts-first.md#reading-an-issue-s-metadata) is: in any case, without the spaces around it.

Until a change or an issue carries the mark, the change fail rate shows no signal.

How Ops marks the fix of an incident is on [Incidents](../../work-and-ships/incidents.md#mark-the-fix).

## Asks

### `asks`

Optional. How your board marks an ask issue: an issue of its own that asks a person for their word on other work. A
word said on an ask issue that stands (a `release`, `go`, `hold` or `ship` from a person who holds it) also counts on
the issue it is a sub-issue of, and on each change its title names as `<repo>#<number>`. A change Mandately has not
read yet is skipped. Either mark is enough:

- `metadata`: a board field and the value, or a list of values, that marks an ask issue, or `"*"` for any value, read
  as a [metadata term](../../work-and-ships/who-starts-first.md#reading-an-issue-s-metadata) is.
- `title`: a regular expression that finds an ask issue by its title.

```yaml title=".mandately/lifecycle.yml"
asks:
  metadata: {ledger_kind: ask}
  title: '\bask:'
```

Mandately files each ask it raises as an ask issue, with the `metadata` mark, under the work it is about
([Ask](../../intake/asks.md#when-mandately-asks)). The default pack marks one with `ledger_kind: ask`. With no
`metadata` mark, Mandately's asks are comments on the work.

#### Which asks reach a person

`reach` says which asks reach a person's board Inbox and which wait on your Inbox on the stack alone. It is a list
of rows, read as the [selection rows](../../work-and-ships/who-starts-first.md) are: the first row whose facts all hold decides, and
the last row catches all.

- `when`: the facts that must all hold. Write `not` before a fact for its opposite. A row with none holds always.
- `then`: `inbox` posts the ask on its own ask issue, assigned to its one person. `page` posts it nowhere: it waits on
  your Inbox on the stack and on the person's Inbox text.
- `why`: why the row decides so, in a few words. An ask's record names the row that decided.

The facts Mandately reads for each ask:

| Fact | Holds when |
|---|---|
| `needs_<right>` | the ask is for that right, such as `needs_release`, `needs_go` or `needs_owner`; a team's own word, such as `expedite`, reads as the command it stands for |
| `expedite` | its work, or work above it, is of the class `expedite`, or it is the ask `expedite_ask` rows raise in `selection.yml` |
| `holds_work` | it is the ask of a hold that stops its work now, such as a request held at its appetite |
| `holds_approved_work` | `holds_work`, and a person said `release` or `go` on the work or work above it, or `go` on an open change of it, while the hold stands. An agent's word, a release by delegation and the Reviewer's agree count for nothing here |
| `blocks_merge` | an open change waits for its answer to merge: the merge check's asks, and a review past its rounds |
| `agent_ask` | an agent asked it, through the `ask` tool |
| `proposed` | its work was put to the Reviewer for a release by delegation, and was not released by it |
| `deputy` | the person it goes to has a deputy whose answer to it can count: people.yml names one for them, nothing set it back, the ask is for no word a deputy never gives, and its work's consent is inside their standing consent. Mandately then posts it to the deputy, not to them. Never an ask of a role, nor one on an issue filed for it alone, such as a budget's |
| `waited_<n>h` | it has waited at least n hours, n a whole number, such as `waited_24h` |

A row that names any other fact, a `needs_` right your rules do not name, or no catch-all last row stops the rules
from loading, and the mistake names the row.

```yaml title=".mandately/lifecycle.yml"
asks:
  metadata: {ledger_kind: ask}
  reach:
    - {when: [expedite], then: inbox, why: work filed as expedite is asked at once}
    - {when: [holds_work], then: inbox, why: a hold that stops work}
    - {when: [blocks_merge], then: inbox, why: a change waits for the answer to merge}
    - {when: [needs_release], then: page, why: release decisions wait on the stack}
    - {when: [], then: inbox, why: every other ask}
```

Here a release decision waits on the stack, and every hold, change and other ask reaches its person. To send only the
hold of work a person released or gave a `go`, write `holds_approved_work` in place of `holds_work`.

With a deputy (people.yml `deputy`), put `{when: [deputy], then: inbox, why: its deputy answers it}` above the
`needs_release` row: a release decision the deputy may give goes to it on the board, and the rest wait on the stack.

The default pack posts every ask, with the one row `{when: [], then: inbox}`.

Mandately reads each ask that waits on the stack again on every pass. Once a row says `inbox`, it posts the ask then,
once, and its record names the row. A `go` on the held work or a long wait can do that. An ask posted on the board
stays there.

`quiet` is the old form of `reach`: a list of rights, such as `[release]`. It still reads, as one row for each right
before the `reach` rows: `{when: [needs_release, not expedite], then: page}`. `mand upgrade` names it and prints the rows
to write instead.

- `status`: the board status an ask issue is filed in, such as `backlog`. Without it, your board's own first status.
  A status your board lacks stops the ask from being filed, and Mandately names it.
- `extra`: more metadata to file an ask issue with, beside its `metadata` mark, such as
  `{host_session: false, waiting_on: '{person}'}`. `{person}` is who the ask waits on, as `people.yml` names them. It
  only fills in a field: no ask issue is found by it. Your wait mark, `waiting_on` by default, is written as a wait,
  `answered: <person>`: the ask's own issue waits on its own answer.

```yaml title=".mandately/lifecycle.yml"
asks:
  metadata: {ledger_kind: ask}
  status: backlog
  extra: {waiting_on: '{person}'}
```

Five more keys say what a person's reply does to an ask, beside answering it. Each one you leave out takes the
default pack's value.

- `closed_days`: a person who closes or cancels an ask issue on your board answers its ask as closed. The ledger keeps
  who closed it. Nothing moves on the work and nobody is woken: closing an issue is no word. This holds for a close
  up to this many days old, 7 in the default pack; `0` turns it off. The merge check's ask waits for its word
  whatever its issue's state.
- `no_words`: the words that say no to an ask for a `go`. A reply whose first line holds one closes the ask as
  declined. The work stays where it is, and the change still waits for a `go`. Write `no` in quotes: YAML reads a
  bare `no` as false. The default pack's: `["no", not, "don't", dont, hold, stop, wait, decline, declined, later,
  never]`.
- `also`: the words that answer an ask for a right beside its own word and `hold`. A `go` answers only an ask for a
  `go`, or one that offers it: on a release or a ship ask it is a reply that answers nothing. A ship ask that offers no
  `hold` takes `ship` alone. The default pack's
  `{release: [appetite, class]}` closes a release ask on `appetite <n>` or `class <name>`, which release nothing.
- `tell`: who hears of a reply that answers nothing, such as a question back, or one that comes after the answer.
  Such a reply is kept on the ask, which stays open. An agent's ask tells that agent, once. Mandately's own ask tells
  the agent of `role`, such as `Conductor`; without `role`, nobody. `late_days` is how long after the answer a reply on
  the ask's own issue still counts: 3 in the default pack. `quiet` lists the replies nobody hears of: `near_miss` (a
  sentence that starts with a word, on Mandately's own ask), `bounds` (consent lines, as a bounds reply or a
  `## Consent` block, which Mandately reads itself), `late_word` (a late word Mandately reads) and `mentioned` (a reply
  that mentions the agent, whose run it starts).
- `roles`: the roles an agent may ask instead of a person, through the `ask` tool's `to`, such as `[Conductor]`. Such
  an ask is agent work: no person is asked and no work waits on it. The default pack names none. Read
  [Asking an agent](../../intake/asks.md#asking-an-agent).

```yaml title=".mandately/lifecycle.yml"
asks:
  metadata: {ledger_kind: ask}
  tell: {role: Conductor}
  roles: [Conductor]
```

Without `asks`, the default pack's applies.

### `writes`

Optional: whether a pass of `mand watch` makes each write to your board. Mandately asks these rows before every board
write, so one table decides them all. A write the rows skip asks nothing of your board; the pass still records every
event, so your reports count the same.

Each write is asked with its step: one of the 5 keys of the board's `writes` in `connections.yml` (`asks`, `intake`,
`dispatch`, `timeouts`, `shipping`), or `other`. The step `other` holds every board write beyond them: incident issues,
spend and key asks, the shift's posts, the [close on landing](#close-on-landing) and release by delegation. So do the
Reviewer's, the Integrator's and the Minter's runs, the notices to your team chat and each person's board Inbox. Read
[One write at a time](../../integrations/multica.md#one-write-at-a-time).

It is a list of rows, read as the [selection rows](../../work-and-ships/who-starts-first.md) are: the first row whose facts all hold
decides, and the last row catches all.

- `when`: the facts that must all hold. Write `not` before a fact for its opposite. A row with none holds always.
- `then`: `write` makes the write. `skip` asks nothing of your board.
- `why`: why the row decides so, in a few words.

The facts Mandately reads for each write:

| Fact | Holds when |
|---|---|
| `declared` | the board's section of `connections.yml` says `writes: true`, or names the writes one at a time, and your board offers what the write needs, such as starting an agent's run |
| `watching` | a `watch` stands on the [control issue](../words-and-levers.md#the-control-issue): the watch week |
| `adopting` | the board's writes wait for the owner's `adopt` ([Adopt a ledger with history](../../workspace-management/upgrades.md#adopt-a-ledger-with-history)) |
| `stopped` | the write starts work, and a `hold` or a `stop` stands on the control issue: giving out a plan's items |
| `paused` | the write starts an agent's run again, and a `pause` stands on the control issue: the one retry of a run that never started |
| `step_on` | `connections.yml` turns the write's step on |
| `every` | all 5 steps are on, as `writes: true` gives |

A row that names any other fact, or no catch-all last row, stops the rules from loading, and the mistake names the row.
The default pack's rows:

```yaml title=".mandately/lifecycle.yml"
writes:
  - {when: [not declared], then: skip, why: "the board's writes are off, or it cannot make this one"}
  - {when: [watching], then: skip, why: the watch week writes nothing}
  - {when: [adopting], then: skip, why: "writes wait for the owner's adopt"}
  - {when: [stopped], then: skip, why: a hold or a stop starts no work}
  - {when: [paused], then: skip, why: a pause starts no run again}
  - {when: [step_on], then: write, why: "connections.yml turns this step's writes on"}
  - {when: [every], then: write, why: "all five on turn on the board's other writes"}
  - {when: [], then: skip, why: "connections.yml leaves this step's writes off"}
```

A command that writes to your board outside a pass, such as `mand agents push`, needs the board's `writes: true`. Your
board connection itself refuses any write while its writes are off, and the command says so.

Without `writes`, the default pack's rows apply.

### `signature`

Optional: the line that ends everything Mandately itself posts on your board, a comment, a reply or a note, so a person
can tell it from a colleague's comment made from the same account. The default is `Posted by Mandately.`; `''`, or
nothing after `signature:`, signs nothing. What an agent posts through Mandately's `ask` tool is the agent's own, so it
carries no signature.

Mandately takes no word from its own posts. A comment that ends with this line, or one its watch posted, counts as no
`release`, `go`, `up` or reply.

```yaml title=".mandately/lifecycle.yml"
signature: '- posted by Mandately'
```

## Host sessions

### `hosts`

Optional. How your board marks host-session work: work a person does in their own session with an agent. Such work
starts when the session takes it, without a `release`. Either mark is enough:

- `metadata`: a board field and the value, or a list of values, that marks it, read as a
  [metadata term](../../work-and-ships/who-starts-first.md#reading-an-issue-s-metadata) is: in any case, without the spaces around it.
- `first_line`: a regular expression that finds it by the first line of its description.

The session takes the work with a note, a comment that `note` finds, or by moving it to your start state. The ledger
records the take with whoever the board names. A note in an edited comment takes nothing. With `released_with_parent`
on in [classes.yml](classes.md#released-with-parent), the take also releases the work's sub-issues. Nobody plans
host-session work, so each sub-issue under it is a request of its own. Once released, it goes to the role that plans,
as any request does ([How a plan becomes work](../../planning/plans-and-items.md)).

```yaml title=".mandately/lifecycle.yml"
hosts:
  metadata: {host_session: ["true", "yes"]}
  first_line: '(?i)^host session\b'
  note: '(?i)^taken by a host session'
  ask: blocking
  dismiss: true
  go_metadata: {host_go: '{time}'}
  how: 'Open the dev machine in your session app and say "work {key}".'
```

With `ask: blocking`, host-session work that released work waits on asks the owner for a session, at once and once.
It asks when the work's request is released and not on hold, nobody has taken the work, no person holds it, it is not
parked, what its `after` names is closed, and no other open work of the request comes before it in the plan. The
owner's `go` or `hold` answers it, and a session's take closes it. The owner's Inbox lists host-session work nobody
took, with the ask or without it. Where people.yml [`ask_to`](../../workspace-management/people-and-rights.md#ask-to)
names `filer`, the ask and the Inbox row go where an ask for `go` goes: the work's person when they hold `go`, else the
next `ask_to` match, then the owner. Whoever it goes to answers it with `go` or `hold`.
It is the row `{when: [host_blocks], then: ask owner}` of [Reactions](#reactions). Three more keys shape that ask, each off
without it:

- `dismiss`: `true`, and any other reply closes the ask as dismissed and wakes nobody. Without it, the ask stays open
  until a `go`, a `hold` or a session's take.
- `go_metadata`: the board fields a `go` on the ask writes on the host-session work, each a field and its text.
  `{time}` in the text is the time of the `go`, such as `2026-11-14T17:52:00+00:00`. A session's start brief can read
  it to take that work first. A write your board refuses is tried again on the next pass.
- `how`: the text the ask shows under Details: how to start a session and what a `go` does. `{key}` in it is the
  host-session work, and `{request}` the work that waits on it.

Without `hosts`, host-session work waits for a `release`, as other work does.

## Words

### `words`

Optional. Your team's own words for Mandately's commands, when people already use one: each word maps to `release`,
`go`, `hold` or `ship`, and counts exactly as that command. The people who may say it are those who hold its command,
or, once [people.yml](../../workspace-management/people-and-rights.md#roles) names a role of the word's name, those who hold that. A word is one word in lower
case.
It can't replace one of Mandately's own words.

```yaml title=".mandately/lifecycle.yml"
words:
  expedite: release
```

A word may also set a class of work, one of `work_classes` in [classes.yml](classes.md#work-classes): give it
`command` and `class`. With the mapping below, `expedite` releases work not released yet and sets its class to
expedite; on work released already it only sets the class: no second release, and a `hold` still stands. A word with
a `class` and no `command` only sets the class, as `class <name>` does.

```yaml title=".mandately/lifecycle.yml"
words:
  expedite: {command: release, class: expedite}
```

Without `words`, only `release`, `go`, `hold` and `ship` decide anything.

## Holds

### `hold`

The words that end a `hold` on an issue. A `hold` stops new work on the issue and the issues below it: no item goes to
an agent, and no run starts there. It stands until a person says one of the words in `lifted_by` on the issue or on an
issue above it. Any other word leaves it standing: a `go` or a `ship` said after a `hold` lifts nothing, except as
below.

A `hold` given as the reply to an ask for a `go` or a `ship` holds what that ask asked: on the merge check's ask, that
merge; on a ship ask, that deploy. The ask's own word lifts it too: a person's later `go` lifts the `hold` they gave a
`go` ask. Such a `hold` stops no tree: its work's runs go on and nothing moves to backlog. Mandately reads which ask a
reply answered from the ask's row on the ledger, never from the comment's words. A `hold` said on the issue itself, or
given to a release ask, stands until a word in `lifted_by`.

- `lifted_by`: the commands whose word lifts a hold, such as `release` and `appetite`. Any of `release`, `go`, `ship`,
  `rollback`, `rollforward`, `appetite` and `draft`, never `hold` itself. A team's own word (`words`) counts as the
  command it stands for.

```yaml title=".mandately/lifecycle.yml"
hold:
  lifted_by: [release, appetite]
```

A hold Mandately puts on a request that used its appetite lifts the same way, and also on its own once its count no
longer passes ([When a request uses its appetite](../../planning/appetite-and-zoom.md#when-a-request-uses-its-appetite)). Once lifted, the
work counts as released again. A request that gave up its in-progress place while held takes one again when one is
free. A `release` that lifts a hold is no exit of a later phase, so that phase's exit check leaves it alone. The merge
check still lets a `go` merge a change on hold: the `go` approves that change and starts no work.

Without `hold`, the default pack's applies: `release` and `appetite`.

## Waits

### `waits`

What a wait holds. Work that waits is not given to plan, admitted or given to an agent, and a wait that ends lets it go
on the next pass. Mandately reads each wait from the marks your [playbooks.yml](playbooks.md#marks) names, never from
an issue's first line: a first line such as `Waits on: ...` or `Parked: ...` says it to people only.

A wait in the `waits_on` mark opens with what ends it, then a colon and words for people, such as
`answered WX-9: Ann's pick of the covers`:

| it opens with | it ends when |
|---|---|
| `answered WX-9` | the ask on WX-9 is answered, on its own issue, on the work it asks about or on that work's parent, or WX-9 closes. On an ask's own issue, `answered` alone: its own answer |
| `released WX-7` | WX-7 is released, by a word on it or on the work above it. On the work itself, by a release said on it after the wait was written |
| `closed WX-7` | WX-7 closes, or its work is finished and only its quiet time or its quiet days are left |
| `merged WX-7` | a change of WX-7 merges, or WX-7 closes |
| `live WX-7` | WX-7's code is live where it runs, or WX-7 closes with no change |
| `2026-11-19` or `2026-11-19T07:30Z` | that day, or that minute in UTC, comes |

Mandately writes every wait this way: the `note` tool's `waits_on`, the doctor's `wait`, a plan's `waits_on` and the
mark an ask's own issue is filed with. Each reads what ends the wait in the words it is given, such as `WX-7's merge`
or a day written as 10 Dec. It refuses a wait that names nothing that ends it. A wait on a person is the ask to them:
ask them first, then name the ask's issue. One rule ends every wait when what it opens with happens, read from the
record on every pass. A wait set on the board in words, with no reference, is read the same way on the next pass:
one that names what ends it, such as `WX-7's merge`, is written back on the board as `merged WX-7: WX-7's merge` and
holds; one that names nothing that ends it, such as `Ann's copy`, holds nothing. The `after` row of
[Reactions](#reactions) says so once on the work and wakes whoever holds it. When a wait's end comes, a day or a time
included, the same row wakes whoever holds the work, so it goes on.

`waits` holds three tables of rows, each row `when` (facts that must all hold, each optionally `not`), `then` (what it
decides) and `why`; the first row that holds decides, and the last row, with `when: []`, catches all. A reader that asks
for some waits only, such as the test box asking whether an `after` holds, reads the rows whose `then` it asks for.

- `holds`: the waits that hold work. `then` is `after`, `date`, `parked`, `person`, `above`, or `none` for the
  catch-all.
- `box`: a change gets no test box while its issue waits so. One line on its issue says so, once for each wait, and
  its box starts once the wait is over. `then` takes the same names as `holds`.
- `merge`: a change does not merge while its issue waits so. `cancelled` fails the merge check; `parked`,
  `land_after` and `trial` keep it waiting. `then` is one of those, or `none`. `trial` is for an issue that tries an
  outside pull request, its `public_pr` mark: its check stays pending at every head. Read
  [A trial of an outside change](../../reviews/how-a-change-merges.md#a-trial-of-an-outside-change).

The facts, each with the words a person reads when its row decides:

| fact | holds when | words |
|---|---|---|
| `after_open` | an open issue its `after` names. For work whose `after_kind` mark is `code`, also a closed issue whose merged code is not live yet: an issue closes at its merge, before any deploy. An issue above the work is left out, since it stays open while the work is. A key your ledger does not hold, and a day, hold nothing here | after WX-12 |
| `after_live` | every issue `after_open` names has its code merged and live where it runs: each of its changes merged, none open, and each shipped by a deploy of its repository that came back, or in a commit your stack ran, which `mand up --follow` keeps for Mandately's own checkout under the repository its origin names (an origin that is a folder, by that folder's own origin). A change is live from the first time the stack ran a commit built with it, and a newer commit leaves that time as it was. A row reads it for work that waits for that code, such as work whose `after_kind` mark is `code` | |
| `day_to_come` | a day still to come: its start date, the `until` mark, or a wait that opens with one, such as `2026-11-19`. A day gone by holds nothing. Mandately reads each day on every pass, so the first pass on that day lets the work go on with nothing new on your board. A wait that opens with a time in UTC, such as `2026-11-19T07:30Z`, holds the work until that minute. An open issue whose record holds no start date, because its last change came before your board connection sent one, is read from your board once | waits until 2026-11-19 |
| `parked_mark` | the `parked` mark holds words | parked: its reason |
| `person_wait` | a wait that opens with an issue's end, `answered`, `released`, `closed`, `merged` or `live`, and its end has not come. A wait that only the close of the work itself or an issue above it ends never ends, so it holds nothing, and Mandately refuses to write one. A request's wait on an item of its own plan holds none of its items, nor its slot, and neither does its `after` on one: its close still waits for it | waits on answered WX-9: Ann's pick |
| `above_waits` | open work above it waits, as the `holds` rows asked for but `after` and `above` read that work. A closed issue above it holds nothing, and neither does its wait on an item of its own plan | WX-3 above it parked |
| `released_since_park` | a release said on the work itself after the park was written: a person's `release`, a release by delegation, or a host session's take. A release of the work above it, or work that starts alone, does not count, and neither does a move into the start state. A wait Mandately found standing when it first dated it is not answered by a release from before | |
| `released_since_wait` | the wait's end came, as `named_closed` reads it: the name rows written before 20 December 2026 read beside `person_wait` | |
| `named_closed` | the wait's end came, read by the one rule above. Rows written before 20 December 2026 read it beside `person_wait`, which holds only while the end has not come, so both read the same. New: a team's previous system read a wait that names only an issue as no wait at all | |
| `ended_undone` | its issue ended in a state that is final and not done, such as cancelled | |
| `land_after_to_come` | the day its `land_after` mark names is still to come. The mark is a day written `YYYY-MM-DD`, alone or as the date of a date-time. Any other mark, such as `Dec 20` or `12/20/2026`, holds the merge until it is written as a day, and the check says so | 2026-11-19 |

```yaml title=".mandately/lifecycle.yml"
waits:
  holds:
    - {when: [after_open], then: after, why: an issue its after mark names is still open}
    - {when: [day_to_come], then: date, why: its day is still to come}
    - {when: [parked_mark, not released_since_park], then: parked, why: it is parked}
    - {when: [person_wait, not released_since_wait, not named_closed], then: person, why: it waits on someone}
    - {when: [above_waits], then: above, why: open work above it waits}
    - {when: [], then: none, why: nothing holds it}
  box:
    - {when: [after_open], then: after, why: an issue its after mark names is still open}
    - {when: [], then: none, why: nothing keeps its test box}
  merge:
    - {when: [ended_undone], then: cancelled, why: 'its issue ended undone: it does not merge'}
    - {when: [parked_mark, not released_since_park], then: parked, why: 'its issue is parked: it merges once that ends'}
    - {when: [land_after_to_come], then: land_after, why: its land_after mark's day is still to come}
    - {when: [mark.public_pr], then: trial, why: 'a trial of an outside pull request: the import brings it in after the public merge'}
    - {when: [], then: none, why: nothing keeps it from merging}
```

Take a row out and that wait holds nothing; take `not released_since_park` out of the park's row and a release no
longer ends a park. A table you leave out takes the default pack's, shown above. A `hold` is not a wait: read
[Holds](#holds).

A row can also read the work's own metadata, a mark or its title, as a [metadata term](../../work-and-ships/who-starts-first.md#reading-an-issue-s-metadata).
So an `after` can end when the fix it waits for is live, for the work that waits for that code, while every other
`after` waits for the other issue's work to finish: its change merged, or its last item closed, and nothing else holds
its close. The issue itself closes some time later, two hours, say, while it waits for `quiet_min`. No `after` waits
for that, unless the last thing on it was a person's answer to an ask. Two kinds of work wait for code. A train waits for its fix's, which its `train_members` metadata shows.
Any other item says so with its [`after_kind`](playbooks.md#marks) mark: `code` when it waits for the code of the
issues its `after` names, not for their work to finish. The Planner sets it with `after_kind: code` on an item of its
[plan](../../planning/plans-and-items.md), or anyone sets the metadata on the board:

```yaml title=".mandately/lifecycle.yml"
waits:
  holds:
    - {when: [after_open, metadata.train_members, not after_live], then: after, why: a train waits for its fix's code}
    - {when: [after_open, mark.after_kind is code, not after_live], then: after, why: it waits for the code its after names, live where it runs}
    - {when: [after_open, not metadata.train_members, not mark.after_kind is code], then: after, why: an issue its after mark names is still open}
```

When such a wait ends, the `after` row of [Reactions](#reactions) wakes whoever holds the work, as it does for a close.

Mandately gives out a planned item only once its `after` is met, whatever the rows say. With `after_kind: code`, that
too is the code, not the close: another item's code once it is merged and live, or the request's own change once it
merged after the plan and is live. Another item's close meets it only when that item merged no change, as a read-only
item does, since it has no code to go live. An item closes at its merge, so its close alone would let the work start
before its code runs. A request stays open while its items are, so an item after the request itself always waits for
the request's own change, never its close. An item without the mark waits for the other item's work to finish, and for the
request's own change to merge. The `after` row of [Reactions](#reactions) reads the same: with the mark, it wakes the
holder once the code is live, not at the merge.

Before rules format 3, `waits` held lists of these names, read in a fixed order, and `answers` (`release`, `closed`)
listed what ends a park or a person's wait. A file of format 2 reads as the rows its names stand for, in that order,
with `release` and `closed` as the `not released_since_...` and `not named_closed` terms; `mand upgrade --apply` writes
them into the file.

## Verdicts

### `verdicts`

What Mandately decides on each event it records: proceed, ask a person, refuse, or only record. Each verdict is kept
on the ledger with the rule it cites and one sentence a person reads, and an `ask` names the right or role whose word
it needs.

`verdicts` holds five tables of rows. Each row has `when` (facts that must all hold, each optionally `not`), `then`
(the verdict) and `why`, and may have `rule` (the rule the record cites), `say` (what the record says) and `needs`
(whose word an ask needs). The first row that holds decides, and the last row, with `when: []`, catches all. `rule`,
`say` and `needs` name values in braces, such as `{actor}` or `{impact}`, filled in when the row decides;
`@{version}` is the version of your rules.

- `start`: read when work moves into the start state. Who may start it: a person who holds the class's `start` right,
  the Reviewer's release when the release is delegated, or a host session's take.
- `merge`: read when a change merges or a push reaches main. The paths that need the owner's go, the owner's consent
  and the Steward. `then: "{land}"` gives what `land` decided, whole.
- `land`: read inside `merge`, the class's own merge: a control lever (`autogo`), a class that merges alone, a person's
  own session, the reviews and the consent given at release.
- `comment`: read on a comment. A judged admission, proposal or ask (`{judged}`), a review, a host session's take, and
  a person's words (`release`, `draft`, `appetite`, `class`, `widen`, ...). A comment with no word may be a phase's
  exit word: `then: "{answer}"`.
- `answer`: read inside `comment`. A phase's exit word, and whose word ends the phase.

Every other event is recorded.

The facts:

| table | facts |
|---|---|
| `start` | `start_state` (a move into the start state), `draft_run` (an agent's move while the work is being drafted), `host_take`, `starts_alone` (the class's `start` is `alone`, or the work's route starts without anyone's word: standing work, an ask), `awaits_review` (its route waits for the Reviewer's release), `released`, `holds_start` (a person who holds the start right) |
| `merge` | `sensitive_path` (a path that needs the owner's go), `owner_consent` (those paths are named in the consent the owner released), `steward_passed`, `land_proceeds` (what `land` decided is proceed) |
| `land` | `lever` (an `autogo` that does not cover the class), `merge_alone`, `session` (a person's own session landed it), `merge_by_review`, `review_passed` (every review step passed at its head), `inside_consent` |
| `comment` | `judged`, `review` (a review word), `steward_review`, `edited`, `by_reviewer`, `past_rounds` (changes asked past the review rounds), `nothing_lands` (a pass with nothing to land), `lands_pending` (a change or a builder's commit lands for the issue: what, in words), `take`, `command` (a word Mandately reads), `by_agent`, `word_hold`, `holds_word` (the person holds the word's right), `class_word_released` (a team word with a class, said on released work), `draft`, `undraftable`, `appetite`, `appetite_n`, `class_cmd`, `class_known`, `widen`, `widens` (a consent ask it widens), `own` (said on its own issue, not an ask's), `release_word`, `filing_gaps`, `issue_comment`, `exit_waits` (the phase it would end waits on what it produces) |
| `answer` | `answer_found` (a phase's exit word), `answer_held` (what the phase produces is not on the record yet), `answer_ok` (whoever the phase names said it) |

The values a row fills in: `actor`, `ref`, `impact`, `version`, `start_right`, `held_n`, `held_first`, `consent_by`,
`consent_lines`, `steward_name`, `steward_sha`, `land_reason`, `author`, `review_passes`, `review_who`, `merge_right`,
`paths_n`, `name`, `review_word`, `review_said`, `review_sha`, `review_sha7`, `round_n`, `rounds`, `word`, `said_right`,
`right`, `right_or_role`, `word_class`, `class_named`, `classes_listed`, `widened`, `widen_on`, `refusal`,
`answer_who`, `answer_rule`, `answer_refusal`, `answer_word`, `phase_name`, `book` and `whose`. A fact that gives
words, such as `undraftable` or `exit_waits`, is a value too.

```yaml title=".mandately/lifecycle.yml"
verdicts:
  start:
    - {when: [not start_state], then: record, why: only a move into the start state starts work}
    # ...
    - {when: [holds_start], then: proceed, rule: "classes.{impact}.start@{version}",
       say: "{actor} holds `{start_right}` for class {impact}.", why: a person who holds the class's start right}
    - {when: [], then: ask, rule: "classes.{impact}.start@{version}",
       say: "Class {impact} work starts on a `{start_right}` from a person who holds it.", needs: "{start_right}",
       why: it waits for the class's start right}
```

A table you leave out takes the default pack's: [lifecycle.yml](https://github.com/mandately/mandately/blob/main/src/mandately/packs/default/lifecycle.yml)
holds all five. Who holds a right is your [classes.yml](classes.md) and [people.yml](../../workspace-management/people-and-rights.md), which the facts read:
change those to change who decides, and these rows to change what a decision needs.

## The control issue

This part is on its own page now: read [The control issue](../words-and-levers.md#the-control-issue).

### Automatic go and automatic ship

This part is on its own page now: read
[Automatic go and automatic ship](../words-and-levers.md#automatic-go-and-automatic-ship).

### Values set from the control issue

This part is on its own page now: read
[Values set from the control issue](../words-and-levers.md#values-set-from-the-control-issue).

## Timeouts

A `timeout_h` on a state limits how long work may wait in it, in every block above. The wait starts when the work
moves into the state.

Once your board connection has `writes: true`, each pass of `mand watch` looks for work past its limit. It posts one
ask on the work's board issue: the request or build itself, the issue a change, run, step, train or incident names, or
a budget's issue. The ask mentions the people the wait is on, from the state's `owner`:

- `owner`, or no `owner`: the owner in `people.yml`.
- `assignee`: the person the issue is assigned to. When an agent, a team or nobody holds it, the owner.
- Any other word: the people who hold that role in `people.yml`, and the owner.

A state's `ask` names whom its asks go to instead: `owner`, or a role in `people.yml`. A person is asked, never an
agent: give the state `limits` to wake an agent first (read [Wake an agent first](#wake-an-agent-first)). The ask says
how long the work has waited and its limit. It closes when the work leaves the state or closes, when one of the people
asked says `hold`, or when a hold of the state, or something else its issue names, begins to hold the work.

A state with only `timeout_h` gets one ask per wait. Give it `repeat_h` and `escalate_to` to keep asking while the
work waits:

1. Past `timeout_h`: the people the wait is on are asked.
2. `repeat_h` hours later: the same people are asked again.
3. `repeat_h` hours after that: the people who hold the `escalate_to` role are asked, and the owner.

Without `escalate_to`, the work gets 2 asks. Each ask counts from the one before it, so a pass that runs late moves the
next one with it. A new ask closes the one before it, so each wait has one open ask. Each ask says who is asked next
if nobody answers.

Each ask offers what a reply can carry out. For a request, a build, a change, a run, a step, a train or an incident,
that is the move a person makes on the board, recommended, and `hold`. A red main and a budget's month move only by
what Mandately reads: a green run of the check on main, and the budget's spend. Their ask says what moves them,
recommends no reply and offers `hold` alone. Said on the work's issue or on the ask's own issue, that `hold` closes the
ask, and the ledger records it.

A `hold` from anyone asked so far closes the open ask and ends the asks for that wait. After the last ask, later passes
post nothing more, and the ledger records each ask. Work that leaves the state and comes back starts a new wait, from
the first ask. Work with no board issue gets no ask, and its lateness is still recorded. With `writes: false`, nothing
is posted or recorded.

A review that waits 4 hours asks the reviewers. 8 hours later they are asked again, and 8 hours after that, the leads:

```yaml title=".mandately/lifecycle.yml"
request:
  states:
    in_review: {owner: reviewer, timeout_h: 4, repeat_h: 8, escalate_to: lead}
```

This needs a `lead` role in [people.yml](../../workspace-management/people-and-rights.md).

### Wake an agent first

A state's `limits` wake an agent before any person is asked, as a team's lead agent is told that work stalled. Each
row wakes once `after_min` minutes have passed in the state:

```yaml title=".mandately/lifecycle.yml"
request:
  states:
    in_review: {owner: reviewer, unless: [paused, on_hold], timeout_h: 3, ask: owner,
                limits: [{after_min: 60, when: [not run_going], then: wake Reviewer, why: a review waits}]}
```

- `after_min`: the minutes in the state before it wakes, above 0.
- `then: wake <whom>`: `assignee`, the agent the work is assigned to; on work assigned to nobody or to a squad, the
  agent of its latest run whose role may `build`; on a person's work, nobody. `holder`, whoever holds it or the nearest
  issue above it; `filer`, the agent that filed it, and nobody when a person filed it; or a role in your register,
  whose agent is woken. A person is mentioned in a comment. `why` says why.
- `max`: how many times it wakes, each `after_min` after the one before; 1 without it.
- `counts`: what `max` counts over. `spell`, without it: each spell in the state, so it wakes again once a hold ends.
  `work`: the work's whole time in the state. Once it has woken `max` times, the end of a hold wakes nobody again, nor
  does the work leaving the state and coming back, such as a hold's stop and its release.
- `title` and `does`: optional, its name in words and one line on what it does, as Loops shows them, as for a row of
  [Reactions](#reactions).
- `when`: optional, more terms for this row alone, beside the state's own (its fact, its kind and its state, and the
  state's `unless`):
  - `not` and a hold, such as `not run_going`: a review that is running is not stalled. An item that waits only for a
    free slot of its role's agent is not stalled either: `not waits_slot`. Nor is an item whose request waits for its
    admission: `not waits_admission`. A request whose items have all closed waits out its quiet time before it
    closes: `quiet_time` in its state's `unless` holds that wait.
  - `route is <route>` or `route in [...]`: on a request's or a build's state, the work it wakes about, by the route
    intake gave it, such as `route is item`. Every route without it. Read [Routes](#routes).
  - `held is <hold>` or `held in [...]`: on a request's or a build's state, the merged work it wakes about, by what
    holds its close, such as `held is more_lands`. Read [`merged`](#merged).
  - `held only [...]`: the merged work that those holds alone keep open, one or more of them and nothing else, such
    as `held only [exit_check]`. Its minutes count from when what holds the close last changed, not from the entry.

A review that waits an hour wakes the Reviewer, and one that still waits at 3 hours asks the owner. Add
`passed_at_head` to the state's `unless` (`unless: [paused, on_hold, passed_at_head]`), and work the Reviewer passed is
neither woken nor asked about while it waits for its merge; a new head the pass does not cover counts from where it
came. The woken agent is
told the issue, its state, how long it has been there, the rule, and what is expected: move it on, ask a person, or
park it with the reason. Or it records what the work waits on in its `note`'s `waits_on`, opening with what ends it:
read [Work that waits on something else](#work-that-waits-on-something-else). A limit on a change, an incident, a
deploy or a budget's month acts
on the issue it names, and `assignee` is the agent that issue is given to; one that names no issue the ledger holds
wakes nobody, and says why. Each row is a `state.entered` row of [Reactions](#reactions), named
by its state, its action and its minutes (`in_review.wake.60`), so moving rows around the list changes nothing. Two
rows of one state that wake at the same minutes are a mistake. An agent is woken by a limit whoever moved the work into
the state.

Work still in a state after the last limit that reads it woke, with no `timeout_h` ask to come for it, is named by
`mand health` as late work: no time limit ends in silence. Work whose state ends in an ask is named once, after its ask.
An item that stays there is asked about once more: `after_min` after that limit woke its agent, a person is asked how
it goes on, by the `stalled` rows of [selection.yml](../../work-and-ships/who-starts-first.md#work-a-wake-did-not-move).

In a state with `limits` and a `timeout_h`, the agent is always woken before anyone is asked, also for work that sat in
the state before its limits first ran on your ledger: its limits count from their first run, and so do its asks. Add
limits to a state that has held work for a day, and that work wakes the agent an hour after the first pass, and asks
the owner 3 hours after it, as new work would. A limit of a state with no `timeout_h` wakes nobody about work from
before its first run.

### Decide how it goes on

A state's `ask_replies` give its `timeout_h` asks the replies a team decides with, each with what it does:

```yaml title=".mandately/lifecycle.yml"
request:
  states:
    in_review: {owner: reviewer, unless: [paused, on_hold], timeout_h: 3, ask: owner,
                ask_replies: [continue, park, cancel],
                limits: [{after_min: 60, when: [not run_going], then: wake Reviewer, why: a review waits}]}
```

The ask is headed `ASK (decide)`. It says how long the work waited and that the step that owns the state did not move
it, naming whom its first limit woke and when, and recommends `continue`.

- `continue`: the agent of the role the state's first limit wakes is woken on the work, once. It needs `limits`.
- `park`: the work's `parked` mark is set to the rest of the reply, such as `park until Monday`, so it waits as any
  parked work does. Read [Work that waits on something else](#work-that-waits-on-something-else).
- `cancel`: the issue moves to the board status that means the first terminal state that is not `done`, such as
  `cancelled`.

A reply counts from a person who is asked or holds the ask's right, on the issue it was asked on. Work that left the
state first is left where it is, and the ask's row says why.

### Routes

Intake gives every issue a route: `request`, `item` (a sub-issue of work that plans it), `ask` (an issue the team asks
a person on), `step` (a person's step) or `host` (a person's host-session work). An issue intake has not routed is an
`item` when it has a parent, else a `request`. A state's time limits read every route, unless a row names its own:
`routes` on a row of `limits`, and `ask_routes` beside `ask` for its asks. A request that waits to start wakes the
lead agent at 60 minutes and asks the owner at 3 hours, and an item at 100 minutes, with no ask of its state: 100
minutes after that wake, the `stalled` rows ask the owner once
([Work a wake did not move](../../work-and-ships/who-starts-first.md#work-a-wake-did-not-move)):

```yaml title=".mandately/lifecycle.yml"
request:
  states:
    todo: {owner: team, unless: [paused, on_hold, items_open], timeout_h: 3, ask: owner, ask_routes: [request],
           limits: [{after_min: 60, when: [route is request], then: wake Conductor, why: a request waits},
                    {after_min: 100, when: [route is item], then: wake Conductor, why: an item waits}]}
```

An ask's own issue is never read, whatever the rows say: it is not work, and its ask has its own reminder. It gets no
limit, no ask about its time, and no record that a hold began.

### What holds a time limit

A state's `unless` names the holds its limits and its asks wait behind, from the table in [Reactions](#reactions):
`paused` while your control issue's `hold` or `stop` stands, or its `pause` and the work is not expedite; `on_hold`
while a `hold` stands on the work or on an issue above it; `items_open` while an open sub-issue carries the work. A
row of `limits` adds holds of its own.

While a hold stands, the work is not late: nobody is woken or asked, the ledger records once that the hold began, and
an open ask about the work's time closes, saying what holds it. Once the hold ends, the ledger records that too, and
every limit and ask of the state counts again from then: work held by a pause for 5 hours is woken an hour after the
`resume`, not at it. Each limit wakes its `max` anew, unless it says `counts: work`. Then a limit that woke before
the hold wakes nobody after it, and nobody is asked about that wake: `mand health` names the work as late.

### Work that waits on something else

A request or a build that waits on something else is not late, so nobody is asked about its time in the state.
Its issue names the wait with:

- an `after` on work that is still open,
- the `parked` mark, or a `waits_on` mark that opens with what ends it ([`waits`](#waits)), until that ends,
- a start date still to come.

Two waits need no mark, as only Mandately or someone outside your board ends them:

- a request held open for its class's quiet days: [`repeats`](#repeats) closes it once nothing of its class is found
  for `quiet_days`,
- a [trial of an outside change](../../reviews/how-a-change-merges.md#a-trial-of-an-outside-change) whose latest review
  asks for changes: the contributor's next commit, merge or close ends it.

The marks are the metadata keys your [playbooks.yml](playbooks.md#marks) names. An open ask about the work's time closes
on the next pass, and says what the work waits on. While it waits, the work gets no ask, no limit wakes anyone, and it
does not close by itself. Once the wait ends, its time limits count again from then, as a new wait with its own asks.
A `hold` and an open ask keep the rules above, unless the state's `unless` names `on_hold`.

### Why work is not given out

Each pass of dispatch that gives a released item to nobody keeps why on the item's row, once each time the reason
changes: a `dispatch.waits` record, "Not given out: ...", naming what decided it (its request not admitted now, with
the `selection.yml` row's reason; its agent with no free slot; its seat out until a reset; its `after` still open;
a hold or a wait on it; the ask about the outcome item it serves). Work someone holds on the board is not waiting,
and says nothing. A second pass with
the same reason records nothing; the reason is cleared once the item is given. Its time limit's wake and its ask quote
the reason, and `mand health`'s "Work past its time limit" line names it beside the work. Before, most of these
reasons were left unsaid, and STK-3700 waited 22 hours with nothing on its row to say why.

### Close work that waits

Give a request's or a build's state `close_after_h` and `close_to`, and work that still waits after its last ask closes
by itself. Its asks end, and it moves to the `close_to` state:

1. The asks above come first, each one in its turn. The last ask says when the work closes.
2. `close_after_h` hours after the last ask, the work moves to `close_to`.
3. One note on the work's issue says why, and mentions nobody.

The work stays open while something still holds it:

- One of the people asked said `hold`.
- An ask on its issue is open, a person's word or an agent's question.
- A sub-issue, a change or a step of it is open. An ask issue is not a sub-issue of the work.

When the last of those closes, the work gets its whole `close_after_h` again. Each wait closes once: later passes and
a restart close nothing more. After the close, the issue moves on your board to the first status `board_status` maps
to `close_to`, once. To bring the work back, move its issue to any open status on the board, the one it had before
included. The ledger counts it as reopened, and its wait starts again from the first ask. Mandately's own move brings
nothing back. A state without `close_after_h` never closes work. A note the board refused leaves the work open, and
the next pass tries again. A move the board refused leaves the work closed, and the next pass tries it once more.

A review is asked about after 4 hours and again 8 hours later. 24 hours after that, it is cancelled:

```yaml title=".mandately/lifecycle.yml"
request:
  states:
    in_review: {owner: reviewer, timeout_h: 4, repeat_h: 8, close_after_h: 24, close_to: cancelled}
```

### End a run with no end

A run holds its agent's slot until it ends. Each pass of `mand watch` reads your agents' runs from your board. It also
asks again for the end of every run the ledger still holds open. So an end one pass missed is recorded by the next, at
the time the run ended.

A run your board never ends, or no longer lists, would hold its slot for good. Give a run's state a `timeout_h` and a
`close_to`, and a run no end was seen for ends by itself:

1. `timeout_h` hours after it moved into the state, the run moves to `close_to`, a terminal state of the `run` block.
2. Its agent's slot is free on the same pass, and so is its seat.

Nobody is asked first, as a run is an agent's, and nothing is written to your board. Each pass of `mand watch` does
this, with your board's writes on or off. Each run ends once: later passes and a restart end nothing more. An end your
board reports later is recorded on the run, with its minutes, tokens and error, and the ledger keeps the first end's
time. A new start brings the run back, and its limit counts from that start. The default pack sets no limit, as runs
can be long.

A run with no end after 4 hours ends as `lost`, a state of its own:

```yaml title=".mandately/lifecycle.yml"
run:
  states:
    started: {timeout_h: 4, close_to: lost}
    lost: {terminal: true}
```

A run is `queued` from the time your board makes it until an agent starts it, and it holds its agent's slot while it
waits. Give `queued` a limit the same way, and a run nothing started ends by itself:

```yaml title=".mandately/lifecycle.yml"
run:
  states:
    queued: {timeout_h: 24, close_to: lost}
    lost: {terminal: true}
```

A queued run that is cancelled or fails before it starts ends with 0 minutes.

## Cracks

A crack is open work no rule will move. Mandately lists each one on the owner's Inbox text (people.yml
[`waiting`](../../workspace-management/people-and-rights.md#waiting)), with why nobody moves it:

- Open work under a closed issue that is still its item, or that Mandately never routed. Nothing gives out the items
  of closed work. A sub-issue left open when its parent closes becomes a request of its own at that close, and on
  each of its own events. So this is work no event has reached since: its parent closed before your ledger began.
  Close it, say what it waits on, or comment on it, and it is routed.
- A released item under an issue that never gets a plan. Agents get only a plan's items, so nobody gives it out. Such
  an issue is host-session work, an item, an ask, a step, standing work or the control issue.
- Released work no agent gets. No role in your register may plan the request, or the role that plans has no agent on
  your board. Or a plan's item names a role that takes no items or has no agent. The reason is the one the watch gives
  in its log.
- A sub-issue that adoption put on its request's plan but could not map: no role can be read from it, someone holds
  it, or its `after` names work outside the request. Read [Running plans](#running-plans).
- Open work Mandately never routed, which your board no longer has. Mandately reads each open issue it never routed
  from your board once, and routes it from what the board says. One your board no longer has stays on this list until
  your board sends an event for it.
- An item or a mention that started no run, nor after its one retry.
- Released work held because a row of `selection.yml` needs a fact Mandately cannot read.
- An agent's wait past its `timeout_h`: its state's `owner` is an agent, the role of an agent, or nobody. A person's
  wait is on their Inbox as its ask. A wait whose sub-issue moves is no crack, nor an item waiting for a free agent. A new ask issue under the work is not a
  sub-issue that moves.

A `hold`, a `stop` or a `pause` on the control issue, a full agent and a seat at its usage limit are waits, not cracks.
`mand health` names the first 5 kinds above; the others are its late work, its starts with no run and its held
admissions.

### Work that does not flow

`mand health` also names work whose waits, asks or steps no longer say what holds it. Each pass of the watch keeps
each one as a [finding row](../ledger-kinds.md#findings) of its kind, and resolves the row once the thing is gone. Your rules
set none of these: each reads the marks, asks and states your rules already name. A wait is no finding of its own:
one rule ends it when what it opens with happens ([`waits`](#waits)).

| kind | what it names | it goes when |
|---|---|---|
| `stuck` | An open request or item that would stay open even if every wait it names ended, with what blocks it. Its wait or `after` names the work itself or work above it, which stays open while it is, so Mandately reads that wait as nothing. An item's `after` on its own request planned onto itself is a real wait: the item starts once that request's own change lands, or once that change is live when its `after_kind` is `code`. Or its work landed, nothing holds its close and no rule of [Close on landing](#close-on-landing) closes it, counted from the end of its `quiet` time. Its finding names a missing pass from the reviewer only when no merged change of it carries one. Or it is work `machine_held` would count 6 hours past its limit with nothing it names holding it, and no time limit of its state reads it. The 6 hours count from when its last hold ended, so work is never named in the minute its wait ends. Work that dispatch holds back is read with dispatch's own checks: a reason that a person, another issue or Mandately's own pass ends holds it, such as not released yet, a `pause`, not admitted yet, being planned, an `after` on its plan line still open, an open ask about the outcome item it serves, or a paid step not approved yet. A reason that only an agent's fix ends keeps it `stuck`, and its finding names that reason: a plan line with no role, a paid step that was declined, work that no one may release, or a planned item that [`holders`](#holders) keeps for the person who holds it on the board while its plan gives it to a role. A request [`repeats`](#repeats) holds open until its class is quiet is never `stuck`: Mandately closes it then. Its [heal](heals.md#work-that-does-not-flow) wakes your Conductor in the pass that finds it. | What blocks it goes, or it closes. |
| `unreleased_work` | A request or an item that nobody released. An agent or a squad holds it, or nobody holds it in the state your board's `todo` means. A `draft` that gave it to the Planner and a standing issue are left out. Mandately moves such work that nobody holds in `todo` back to backlog itself, with one note (none on a plan's item filed ahead of its request's release), on the pass after its filing or move settles, so this names what that missed, such as work an agent holds. | It is released, or a person holds it. |
| `twins` | Two open requests that read alike, as the note at an admission said, and that nothing tells apart now. | One of them closes, or they are told apart, such as by a different `signature` mark. |
| `standing_closed` | A standing issue that closed. It is named in `selection.yml` `params.standing`, or by its key in a `standing` row of [classes.yml](classes.md). | It opens again, or leaves those lists. |
| `blocked_unasked` | Work an agent or a squad holds in the state your board's `blocked` means, for 2 hours. No ask is open anywhere in its lineage, or in the lineage of an issue its `after` names. No day, park or person's wait holds it. The 2 hours count from the latest of when it entered that state and when a hold on it ended: an ask in either lineage closed, its wait's end came, or an issue its `after` names closed (or went live, when its `after_kind` is `code`). So the agent that a hold's end woke has 2 hours to move it. Its [heal](heals.md#blocked-work-with-no-open-ask) wakes the agent that holds it. | An ask opens, or it moves on. |
| `machine_held` | Work in a state no person moves that stood still for 6 hours, counted past its `timeout_h` when it has one. It stands still from the last time it moved: it entered its state, a run on it ended, an issue under it closed, or a hold on it ended. A hold ends when its wait's end came, the last issue its `after` names closed (or went live, when its `after_kind` is `code`), it or its request was released or admitted, a `resume` ended a `pause`, its paid step was approved, or an ask on it or above it was answered. Such a state's `owner` is `assignee` while an agent holds the work, or `reviewer`. A state whose `owner` is a person (`owner`, or a role a person holds) counts too while no person's Inbox lists the work, such as released work moved back to backlog. Merged work in the state [`merged`](#merged) moves it to counts too, as does a deploy still `riding`. Work in review that an agent holds counts after [`cracks.after_min`](#cracks) when no open change names it, counted from the last time it moved. Mandately waking someone on it or moving it counts, such as its review on the hand-in or a send-back. When no change names it at all, and its reviewer's run since the hand-in ended without passing it with nothing to land ([Close on landing](#close-on-landing)) or sending it back, that is named as its hold, `unpassed`, and the `machine_held` heal tells your Conductor to pass it so or send it back. When its review is still to come, with no reviewer's run since the hand-in and no send-back, its hold is `review`. The same heal then tells your Conductor to review it or send it back. A time limit of its state that reads it wakes whom it names instead, and a head that carries files outside the work waits for its worker first. Work counts only with nothing open under it, a person's step included, no run on it and nothing named holding it, and never a request [`repeats`](#repeats) holds open until its class is quiet. Work that dispatch holds back is held as for `stuck`, by a reason that a person, another issue or Mandately's own pass ends. So work that waits for its own release, with people who may give it, is held by that release, even before their Inbox lists it or while Mandately proposes it to your Reviewer instead. Once its change merged, it is read for what holds its close ([`landing`](#landing)): a person's open step or ask leaves it out, and with only its `quiet` time holding it, it counts from when that time ends. Any other hold, such as a phase's `exit_check`, is named on it, and the `machine_held` heal tells your Conductor. Such work 6 hours past its limit with nothing named holding it is `stuck`'s, unless a time limit of its state reads it. | It moves on, or a wait names what holds it. |
| `asked_again` | An open ask whose question a person answered before on the same issue, or that is open on another issue too. A time limit's and an incident's asks ask again by design. | The ask is answered or closed. |
| `ask_issues` | An ask and its own issue out of step for 15 minutes: the ask is over and its issue is open, or the issue closed and the ask is open. | Both are over, or both are open. |
| `stale_asks` | An open ask to a person, 15 minutes after its reason ended. The work it is about closed after it was asked, the change it waits on merged or closed, a change carries the commit it asks a person to land, or a departure's `ship` ask names nothing left to ship. Each place is read alone: a request its train names has nothing left there once each of its merged changes was reverted or shipped by that place's deploy, so an ask over two trains (cd-prod and eas-release) stands until both shipped. An ask over several trains that name no requests is left alone. An ask whose own issue closed is `ask_issues`. Its [heal](heals.md#work-that-does-not-flow) closes it with a note saying why. | The ask closes. |
| `stale_steps` | A person's step open 15 minutes after Mandately could cancel it and did not: every issue its `blocks` names closed, the last after the step was filed, as when your board refused the cancel. A step filed later is a later check. Its request closing counts nothing, and a step that blocks nothing is never found: a step is often due after its request ships. | The step is closed or cancelled. |
| `failed_steps` | An open step whose last run on its person's machine did not work: its command exited other than 0, or its output lacked the text `expect` names. It counts while the step's command is the one that ran. It names the step's request, the exit code and when, never the output, which stays on the person's machine. Its [heal](heals.md#a-step-that-did-not-work) wakes the agent that filed it. It outlives the runner's 24-hour note on the step. | A run of it works, its command changes, or it closes. |
| `idle_wakes` | A reaction that woke an agent again on one thing, where nothing but Mandately recorded anything on the work since the first wake. The note that a hold keeps a wake is no wake. | Anything else is recorded on the work, or it closes. |
| `unfound_passes` | A passed commit the Lander found on none of its issue's agent branches. Each pass looks for it again. | An agent branch holds it, or a newer review replaces it. |
| `untaken_words` | A word given on your stack's page that a pass since has not taken. A word its pass refused is a refusal, as on the board. | A pass takes it. |
| `unpushed_lands` | A passed commit of open work that your git connection may not push, such as a change to a workflow file. A person was asked to land it, and your doctor may land it under its [grant](heals.md#the-doctor-s-grants). It is never also a `refused` finding. | It lands, or its work closes. |
| `agents_differ` | The agents on your board that differ from their files on main, as your `agents_differ` [reaction](#reactions) last read them. Without that reaction, nothing reads them. | The agents on the board match their files. |
| `unclear` | Open work that names no mover, read after every other kind, so work another kind names is left to it. Work is clear while an agent runs on it, someone holds it, an ask is open on it or above it, a person's step is open on it, dispatch gives it out, it waits for a person's `release`, it is host-session work nobody took yet (the owner's, or the person its ask goes to), an open change names it, it waits on a day, an open issue or a person its marks name, or it is standing. Host-session work a session took is clear for [`cracks.session_min`](#cracks) after its last event, as a session can run for hours with nothing on your board. Anything else quiet for [`cracks.after_min`](#cracks) is unclear, such as host-session work a session took and left. The default pack's heal puts such host work back on your Inbox to take again, and wakes your Conductor about other work. Put back, it stays there until a session posts its take note or moves it into the start state from another state. A comment or an edit takes nothing. | It names what it waits on, someone takes it, or it closes. |

Each kind goes to a row of [heals.yml](heals.md#work-that-does-not-flow), which fixes it or sends it on to your doctor
and the owner's daily digest.

Other kinds name the rest. A request that holds its place with nothing moving is `slots` (selection.yml
`params.slot_limit_h`), and an ask asked again while it still stands is `repeated_asks`. A request
[`repeats`](#repeats) holds open until its class is quiet gives its place up, so it is never `slots`.
`slots` also leaves out work whose next move Mandately still owes: a [`change_waits`](#reactions) row's wake that
comes later, or that a hold keeps, and a run of an agent it woke or gave the work to. A row that keeps its wake for a
person's step or ask makes the change that person's in the count of places too. So does a change no row needs to wake
anyone on: one Mandately merges, brings up to date or judges again (`passed`, `behind`, `main_red`, `land_set`,
`unjudged`), and a person's own change (`own`, `own_red`). Work on hold waits on whoever said `hold`. A change that
waits for a person's `consent` or a round past `review_rounds` waits on that person once the ask is open. The `slots`
wake names Mandately's last move on the work, such as a request it opened again.

### Agents idle with work

`idle_with_work` names an agent that has a free slot and no run going while there is work it could take. That work is
an open item of a plan for the agent's role, as [routing.yml](../../workspace-management/how-rules-work.md#routing)
routes it, released with its request, that no agent holds yet. Its `after` items are closed, and it waits on no person,
day, other issue or check. One finding is kept for each such agent, by its id.

The finding reads the same rules as the pass that gives out items, so it names only work that pass would give. It
leaves out an item the pass holds back from every agent. Its filing may lack a part, such as its own box check. Its
request's first phase may not have ended, or the outcome item it serves may wait for a word. It also leaves out the
items of a request the admission's rows skip. The pass names its reason on the item instead.

Something a person set, or a limit, may hold that work. Then the agent is no finding, and `mand health` names the
reason:

| reason | what holds the work |
|---|---|
| `hold` | a `hold` on the work or above it, or on your control issue |
| `pause`, `stop` | a `pause` or a `stop` on your control issue (a `pause` lets expedite work go on) |
| `seat` | the agent's seat at its usage limit, until it resets ([routing.yml](../../workspace-management/how-rules-work.md#routing)) |
| `window` | its request is outside the admission windows (`selection.yml` `params.windows`) |
| `quiet` | every place in progress is held, one by a request that waits out its quiet time ([`landing`](#landing)) |
| `spend` | a spend cap: the request is past its appetite, or its paid step waits for a word |
| `park` | the item or its request is parked |
| `wip` | every place in progress is held by work an agent acts on (`selection.yml` `params.wip`) |

The finding says what holds the work instead. Its request may wait for a place in progress that another request holds
while its own work waits on no agent, such as its change on a box check. Its request may wait while a place is free.
Or nothing holds it at all. Each pass's admission frees those places and admits the next requests, and the same pass
gives out the items. Still idle 10 minutes on, Mandately's own [heal](heals.md#an-agent-idle-with-work) wakes your
Conductor.

Each pass also adds up the minutes. Each agent gets the minutes it was idle with work, and the minutes each reason held
its work, by day in UTC. A pass adds the minutes since the pass before, 15 at most, so a stopped watch adds no idle
time. `mand health` shows today's minutes. The dashboards keep each day's minutes as `idle.<agent>` and
`idle.<agent>.<reason>`.

### `cracks`

Optional. `after_min` is how long work must be quiet before it counts as a crack, in minutes: its last event on your
board is at least this old. A run that just ended hands over to the next in a few minutes, so a short wait is no crack.
A late wait counts at once, being past its own limit. Without the block, it is 25 minutes, as in the default.
Work an open change names is no crack: the change moves it.

`session_min`, also optional, is how long a host session holds the host-session work it took, in minutes after the
work's last event. A session can run for hours with nothing on your board. Past it, the session left the work, and
`mand health` names it `unclear`. Without it, it is 480 minutes, as in the default.

```yaml title=".mandately/lifecycle.yml"
cracks:
  after_min: 25
  session_min: 480
```

### `repeats`

Optional. When a class keeps coming back, Mandately files one request for it on your board and keeps that one
request for it. A class is its cause: the part that failed. A kind is what
[`mand health`](../../getting-started/on-a-multica-you-run.md#see-what-needs-you) names, such as `late` or `failed_runs`.
Where a kind names its cause, each cause is a class of its own: for `refused`, the rule that refused, such as the filing
check; for `late`, the wait's state and its limit; for `main`, the repository and its check; for `failed_jobs`, the
job, so one job failing never counts toward another's request. For `machine_held` it is
the row of your `lifecycle.yml` that holds the work: the `landing.holds` row that holds its close, `landing.holds.none`
for work that landed with nothing holding it, else its state's row, such as `request.states.built`. Any other kind is
one class.
A cause that names a file, with its rule key after it, is the same class as an escape line naming that part. So a
finding, a fix by hand and an escape line about `.mandately/lifecycle.yml: request.states.built` count together, on one
request. The doctor's sort can name the class too, and a `defect` sort must
([The doctor sorts it](heals.md#the-doctor-sorts-it)).
It counts each time the watch found it: the first time, and each time again after it cleared. Two late issues count
as 2 times. Things one pass finds together count once, and so do the times one thing is found again: one issue
blocked twice is 1 time. A job is the exception, as it is its own class: one job that failed twice is 2 times.
A time a heals.yml row cleared by rule does not count while the heal holds: that is a heal working. A heal holds
when its finding stays away from the same subject for `hold_h` hours. Where its kind names what it found, a finding of
something else is new, and the heal still held: `agents_differ` names each agent file at its version. A time that came back sooner counts for the row
instead, as the class `heals.yml:` and the row's name, such as `heals.yml: idle_with_work`. Each such time counts, one
subject's included. They count while the row's heals held under its `heals_held` target over the last 7 days
([Running without a person](#running-without-a-person)). So the row's one request is filed, or takes them as a
comment, and its own finding's class takes none of them. A row at or above its target leaves them out and says why.
Without the target, a heal counts as working. A heal that changed nothing says so on
its record, and the time it was tried in counts as though no heal came. A time that cleared on its own within
its kind's normal time does not count either: a timer or a retry did its work. A time fixed by hand counts, though it
cleared at once: a role, an agent or a person had to step in. The one exception is a `wait` the doctor recorded on a
day, a person or open work elsewhere: that is a real wait. So is a time the doctor sorted as a person's piece, and it
does not count either. A time counts only once it has ended, judged by how it ended: one still open counts nothing,
however long it stands, since its finding goes to the doctor and a person meanwhile.
Each kind's normal time comes from its own history over the last `days` days. Of its times that cleared on their own,
with no heal and nothing sent on, it is the `percentile`th, once there are `spells` of them. It is at least
`min_open_min` minutes, and a kind with fewer such times has just that. Each pass works it out again for every kind
and cause, and Overview shows it beside each kind. heals.yml's [`other_kinds`](heals.md#a-finding-no-row-reads) waits it too, before it
sends a finding on.
A word that stands on your control issue, such as a `hold` or a shift, never counts: you or your rules chose it. A
product alert (`alerts`) stays with Ops, whose [alerts connection](../../integrations/alerts.md) files its issue. It
counts by the alert, and its request waits while an incident of that alert is open. An incident of no alert, such
as a red main, counts nothing here: `main` counts a red main by its repository and check.
The request carries your `kind` mark as `defect` and your `signature` mark as `repeat:` and its class, such as
`repeat:refused:command.release` or `repeat:.mandately/lifecycle.yml: request.states.built`. So two of these requests
for different classes are never [likely duplicates](../../intake/likely-duplicates.md).

- `times`: how many times it must come back within `days` before the request is filed, such as 2. 0 files nothing.
- `days`: the days counted back from now, such as 14.
- `update_h`: the fewest hours between two comments on the request. Each later time it comes back is added there as a
  comment, with all the times since the last one.
- `min_open_min`: optional, the fewest minutes a time must have stayed open, once it ended, to count, such as 30,
  under a normal time too. Without it, 30, as in the default.
- `quiet_days`: optional, the days nothing of a class must be found before its request closes, such as 7. They count
  from the day its work last closed done. Without it, 7, as in the default.
- `hold_h`: optional, the hours a heal must hold, such as 24. A time a heals.yml row cleared holds when its finding is
  not found again on the same subject, and the same thing where its kind names it, within them
  ([Running without a person](#running-without-a-person)). Without
  it, 24, as in the default.
- `targets`: optional, what each number of [Running without a person](#running-without-a-person) is read against,
  each `at_most` or `at_least`. Without it, the default pack's rows below.
- `keyed`: optional, the code and rules files a class names with its key, as patterns where `*` takes any folders.
  A whole file groups defects that share nothing, so an escape line that names one with no key counts nothing, and
  the doctor's sort names its key too. Without it, `*.py`, `*.yml`, `.mandately/*.md` and `*packs/*.md`, as in the
  default.
- `engine`: optional, the files that are engine code, as patterns, such as `src/mandately/*.py`. A change for one of
  these requests that adds lines to them, net of the lines it deletes there, names its class fix
  ([A fix names its class](../../reviews/the-reviewer.md#a-fix-for-a-repeat-request-names-its-class)), and the
  [escapes report](../../insights/how-reports-are-derived.md#changes-that-came-back) counts those lines, net too.
  Without it, `src/mandately/*.py`, as in the default.
- `sections`: optional, the two sections that say a request's cause. Each has its `heading` and the words that ask
  for it (`asks`): `class`, what the times share beyond themselves, read from each time's own comment, and `done_when`,
  a check that fails on a new time of the class, not only on the times listed. An agent writes both before anyone is
  asked to release the request ([A cause before a release](#a-cause-before-a-release)). The review sends back a change
  while either section is missing or holds only the words that ask for it, or while each line of the done-when names
  only issues the request lists
  ([Its plan names the class](../../reviews/the-reviewer.md#its-plan-names-the-class-and-a-check-beyond-the-times)).
  A drain (`files: drain`) asks for no fix and needs neither.
  Without it, The class and Done when, with the default pack's words.
- `normal`: optional, how a kind's normal time is read: `spells`, the fewest times that cleared on their own before a
  kind has one, such as 5, and `percentile`, which of those times it is, such as 90. Without it, the 90th percentile
  of at least 5 times, as in the default.
- `project`: optional, the board project the request is filed in. Without it, the board connection's own.
- `playbook`, `class`, `serves` and `consent`: optional, what each request it files names, so your filing check takes
  it as a person's: its playbook, such as `change`, its impact class, such as `D`, the outcome item it serves, and the
  lines of its `## Consent` block, such as `scope: your-repo:.mandately/heals.yml` and `keys: none`. Without one, the
  request names nothing for it, and your filing check asks for it as for any request.
- `sources`: optional, one row for each way something keeps happening, below. Without it, the default pack's rows.
- `skip`: optional, the kinds that never file a request, such as `late`. Name a kind your board finds again by design:
  a wait you set, or work you hold open on purpose. Each time it is found is about that work, and the finding stays in
  `mand health`; a request about your rules would only be cancelled. A request already open for a kind you then skip
  gets no more comments, and its close stands. Without it, every kind counts.

```yaml title=".mandately/lifecycle.yml"
repeats:
  times: 2
  days: 14
  update_h: 24
  min_open_min: 30
  normal: {spells: 5, percentile: 90}
  quiet_days: 7
  skip: [late]
```

#### One table for everything that keeps happening

The findings are one source of `repeats`. The same table counts the others, so one rule decides when something seen
often enough becomes a request for a rule or a tool:

| Source | Each time is | Counted by | It files |
|---|---|---|---|
| `findings` | a time the watch found a kind of finding | its class | a request for a fix of its cause |
| `hand_fixes` | a `wait` or an `upkeep` the doctor did by hand, a heal on the finding | the finding's class | the same request as `findings`: the time counts there |
| `answers` | an ask answered the same way on another issue | the rule line and the word | a one-line rule change, as a pull request |
| `escapes` | a comment line that opens `Escape class:` | the part it names | a request for a rule row |
| `learnings` | a comment on the issue the row names | the issue | a request to write them back |

Each row takes `times` and `days`, else the block's, or `open`: how many must stand open since its last request
closed, in no window. `files` says what it files: `request`, `drain` (a request to write back what is open) or `rule`,
which only `answers` files. `issue` names the issue whose comments are your learnings. A row of yours replaces the
default pack's of its name, and `times: 0` turns it off. The default pack counts `findings` and `hand_fixes` at the
block's times and days, and `answers` at 3; `escapes` and `learnings` count only once you add their rows. With
`hand_fixes` off, a time fixed by hand counts as a heal working, as before.

An escape is a line of a comment that opens `Escape class:`, written by a person or an agent. It counts by the part of
your rules or of Mandately it names: the file its `->` points at, with the rule key after it, if any. A key in a code
span may be a phrase, such as a heading of an agent's brief. Write it so:

```text
Escape class: repeated (WX-12, WX-31) -> .mandately/lifecycle.yml: `reactions.red`
Escape class: one-off -> .mandately/agents/conductor.md: `Nothing waits on a date`
Escape class: design -> src/mandately/core/shipper.py: `read_rows`
```

The first counts as `.mandately/lifecycle.yml: reactions.red`, the second as
`.mandately/agents/conductor.md: Nothing waits on a date`, the third as `src/mandately/core/shipper.py: read_rows`. A
code or rules file (`keyed`) needs its key: the function, the rule key or the rule's words in a code span. A whole
file groups defects that share nothing, so a line that names one with no key counts nothing. Mandately tells its
writer once, in a comment on the issue it was written on, what to add. A request already open for a whole file takes no
more such lines, and closes on its quiet days. The word before `->` is your triage, and the count leaves it out. The same part on two issues files the request, whatever class
each line gave it. A line whose `->` points at no file, such as `Escape class: one-off` or `design -> mandately`,
counts nothing. A line quoted from another comment (`>`) or inside a fenced block is not counted again. Two lines on one
issue count once.

A learning is a comment on the `issue` the row names, not a reply in another comment's thread. Each one stands open
until the request to write them back closes. That request names their comments in your
[`learnings`](#learnings) mark, so its close resolves them. A learning written while it is open is added to it as a
comment.

```yaml title=".mandately/lifecycle.yml"
repeats:
  times: 2
  days: 14
  update_h: 24
  sources:
    findings: {}
    hand_fixes: {}
    answers: {times: 3, files: rule}
    escapes: {days: 14}
    learnings: {open: 5, issue: WX-79, files: drain}
```

The request is a defect, in your playbooks' `kind` mark. It is filed where a request waits for its release: your
board's `backlog` status, as `request.board_status` maps it. Your rules route it as any request a
person files: its filing check, its class and its release. It lists each time the kind was found for that cause: what
it was about, when it was found and when it cleared, the heals tried and the finding's row on the ledger. It also
lists the times left out, each with why. It is the one request for its class: Mandately files no other.

Its work closing is no proof the class is gone. Once its work closes done, the request waits until nothing of its
class is found for `quiet_days`. A done before then, by anyone, is moved back to the status it had, once for each
close, with a comment saying how long the class has been quiet. Mandately closes the request itself once the class has
been quiet for `quiet_days`. A cancel stands. When the class comes back after the request closed, as often as files a
request (`times` in `days` days), Mandately opens the same request again, where a request waits for its release, with
each time since as a comment. One time alone opens nothing. The comment wakes the agent that planned the request, or
else the agent it is assigned to, to plan the new times. Only a time that ended and counts opens it: a time still open
opens nothing, however long it stays, since a heal may still be working on it. Once a fix by hand clears it, it
counts; once a heal clears it, it never counts.

A request filed before the class rules closes as it did. If its kind comes back, it opens again. A drain of learnings
and a kind you `skip` close as before.
With your board's writes off, the request is recorded on the ledger as one Mandately would file.

Without the block, a kind found 2 times in 14 days for one cause files its request, as in the default.

#### A cause before a release

Each such request is filed with its times and no cause. Before anyone is asked to release it, Mandately wakes the agent
that plans your work ([the Planner](../../agents-and-automation/roles/planner.md)) on it, once. The agent reads each
time the request lists and the fixes made before, then does one of two things:

- The times share a cause: it writes the cause in the request's description, under `## The class` and `## Done when`
  (`sections`), puts the request in the project whose files need the fix, and comments what it recommends.
- They share none: it cancels the request on the board and says why in a comment. The request opens again if its class
  comes back.

Until the cause is there, a person's `release` waits and says so, and the request is not on anyone's Inbox. If nobody
wrote it within `update_h` hours, the request shows on the Inbox anyway, with what it lacks. A request that opens again
needs its description changed for the new times, unless it was released before: that release stands, and the agent that
planned it plans the new times. This is the part `cause` of
[your filing check](../../work-and-ships/who-starts-first.md): take it out of a template to file these requests as
any other.

#### Running without a person

Five numbers say whether Mandately runs without a person stepping in. `mand health --json` gives them under `upkeep`,
and `mand report` shows them as one section. Each is counted a day, and over the last 7 days against the 7 before:

| Number | What it counts | Target in the default pack |
|---|---|---|
| `escapes` | escape lines a day, as the `escapes` source keeps them, by the word each opens with: `one-off`, `repeated`, `design` | at most 10 |
| `reopened` | requests this block opened again, over those it filed | at most 0.2 |
| `heals_held` | of the times a heals.yml row cleared, those whose finding stayed away from the same subject for `hold_h` hours, for each row. A row under it files its request (above) | at least 0.9 for each row |
| `person_fixes` | times a person fixed upkeep by hand, as `hand_fixes` counts a fix by hand; the doctor's and other agents' are left out | at most 0 |
| `owner_answers` | the owner's decisions a day, as the report counts decisions | none |

A heal cleared fewer than `hold_h` hours ago is in no share yet. A share with nothing to share, such as no request
filed, meets its target while nothing it counts came. Each target is a row of `targets`, and a block of yours replaces
the default pack's rows. A number with no row shows with no target. Each day is read over the 7 days that end with
it, and the report says how many days in a row met every target.

```yaml title=".mandately/lifecycle.yml"
repeats:
  hold_h: 24
  targets:
    escapes: {at_most: 10}
    reopened: {at_most: 0.2}
    heals_held: {at_least: 0.9}
    person_fixes: {at_most: 0}
```

## Reactions

### `reactions`

Optional. What Mandately does once a fact holds on a row of your ledger: move the work, wake someone on it, ask the
owner, or give it to an agent. A row acts once for each fact, and each act is a record on the ledger. Each row has a
name of your own and is `when`, `then` and `why`, read as every table is: when all its terms hold, it does what
`then` says.

```yaml title=".mandately/lifecycle.yml"
reactions:
  after: {when: [after_closed, not unreleased, not on_hold], then: wake holder, why: its after closed}
  adopt: {when: [request_adoptable], then: adopt plan, why: its open sub-issues are its plan}
  plan: {when: [request_unplanned, not paused, not seat_out, not no_slot], then: assign planner, why: it has no plan}
  built:
    rows:
      - {when: [state_entered, 'kind in [request, build]', state is in_review, run_since, not paused, not on_hold,
                not waits_elsewhere, not reviewed_at_head], then: nobody, why: its reviewer's run started since}
      - {when: [state_entered, 'kind in [request, build]', state is in_review, not paused, not on_hold,
                not waits_elsewhere, not run_going, not reviewed_at_head], then: wake Reviewer, why: it was handed in}
    within_h: 1
  step: {when: [step_blocks], then: ask person, why: a step blocks other work}
  agents: {when: [agents_differ], then: ask owner, why: the board's agents differ from their files, after_min: 20,
           details: "cd ~/acme && mand agents push"}
  red: {when: [change_waits, 'waits in [red, conflict]', not run_going, not passed_newer], then: wake Builder,
        why: its builder fixes it, after_min: 60}
  box: {when: [change_waits, waits is box, not run_going, not box_due], then: wake Builder,
        why: its builder fixes it, after_min: 30}
  refused: {when: [change_waits, 'waits in [rule, refused]', not run_going], then: wake Integrator,
            why: the Integrator sees to it, after_min: 60}
  pending: {when: [change_waits, waits is pending], then: wake note, why: a check still runs, after_min: 90}
  repin: {when: [train_fixed], then: ask holders of ship, why: a fix merged on a train whose check failed}
```

- `when`: the terms that must all hold. First the fact, its name with `_` for `.`, one of these:
  - `after_closed`: every issue an item's `after` names has closed. An entry that names the item or an issue above it
    is left out. A key your ledger does not hold keeps the wait. A date in `after` waits on nothing. When the last to
    close is the ask issue of an agent's ask a person answered, the reply woke that agent already. When that agent
    holds the work, its close then wakes nobody again. An ask issue closed on the board with no reply wakes the
    holder as any close does.
  - `wait_replied`: a person's comment on open work that waits on a person: work not released yet, released by no
    person on its own issue, or host-session work. Once for each comment. A comment that mentions the agent of a role
    a `wait_replied` row wakes is none: its mention woke that agent already.
  - `request_unplanned`: a released request that nobody planned, that [`holders`](#holders) leaves to Mandately and
    that waits on nothing.
  - `request_adoptable`: a released request with no plan, with open sub-issues filed before Mandately first ran these
    rows on your ledger: a plan another system was running. A sub-issue your agents' `plan` tool filed is its own
    plan's, and never counts. Read [Running plans](#running-plans).
  - `review_changes`: your Reviewer asked for changes, within `review_rounds`, or past them once a person answered
    `release`. Each repository's latest review counts on its own.
  - `run_ended`: the run of the agent the work is assigned to ended in one of `states`.
  - `run_committed`: the run of the agent the work is assigned to ended in one of `states` with a commit no review
    saw, and nothing came from that agent on the issue since the run started: no comment, whatever its words, no ask,
    no step and no move. The commit is a head of that agent's own branches of the issue in your zones' clones
    (`MANDATELY_ZONE_CLONES`), `agent/<agent>/<issue>` with its name on your board as the branch writes it, when the
    run ended. It is not your default branch's tip nor a commit main has already (its tree is the tree of one of main's
    newest 300 commits, or of where it parted from main: a board runtime's commit that replays main onto a branch whose
    change merged), no review names it, it is not the head a review was last asked
    at, no earlier run on the issue ended with it, and it does not make the same change as a reviewed commit before it
    on its branch once the files equal to your default branch's tip are left out: a board runtime's commit that only
    copied main's newer files onto the branch commits nothing new. Another agent's branch of the issue never counts. Once for
    each commit. Without the zones' clones it never holds. A failed run has its own wake, so the default pack's
    example reads `done` and `cancelled`.
  - `host_blocks`: host-session work that released work waits on, which no session has taken.
  - `state_entered`: work of `kinds` entered one of `states`. Work that leaves the state and comes back acts again,
    and so does work a hold of its state held, from where the hold ended. With `kinds: [ask]` and `states: [open]`, an
    ask that is open: a row with `after_min: 1440` and `wake: asked` reminds it once a day after it was asked. On a
    request or a build, a row that wakes someone at the entry also waits, whatever its `unless`, while its builder's
    branch in the zones' clones carries files outside the issue in the board runtime's own commits: the builder is
    told once per head to set them to main's version (`git show origin/main:<path>`, or to remove one main does not
    have), never to the branch before the runtime's commit, and the wake comes, within `within_h`, from the first head
    that carries none (read [Work from agents the board starts](../../work-and-ships/landing.md#work-from-agents-the-board-starts)).
    A file the builder's own commits changed is never named. A file whose content equals your default branch at one
    of its latest 300 commits is an echo of main, never one of the change's own: it is not named here, and a head that
    only adds such files keeps its box check and asks for no new review. While the work has an open pull request, its
    head is read in place of a builder's branch that is at it, behind it, or past it by the board runtime's own
    commits alone. A branch with a commit of the builder's own past it, and a repository with no open pull request,
    are read at the branch. A run's head that the open pull request's head descends from counts as reviewed by the
    review at that head.
  - `step_blocks`: an open step that other work or the running system waits on: an agent's `step` tool set its
    `blocks` to the keys of the issues that wait, or to `live`. A step its person put off with Not now waits until
    that time.
  - `agents_differ`: agents on your board differ from their files in `.mandately/agents/` as merged on main, as
    `mand agents check` compares them, and each file changed since `mand agents push` (or Push to the board) last
    sent it. An edit made on the board alone is no such fact. Its time is when the watch first read the difference,
    and it holds until the agents match their files. The watch reads your board's agents only when a file changed
    since it was last sent or last read, then once every `after_min` while a difference stands.
  - `change_waits`: an open change whose merge check has said the same, for one of the reasons `why` names, at its
    head since the time it first said it. For a change that passed, the forge's reason it has not merged stands in
    place of `passed`, once Mandately read one: read [Why a passed change waits](#why-a-passed-change-waits). A new
    head or a new reason starts it anew. A word or an answer on the change, its issue or the work above it can come
    after the merge check last judged it. Then a change that waits for `look`, `go`, `consent` or `review` is no fact
    until the merge check judges it again, on its own cadence. So is a change that is leaving the head the merge check
    judged: a commit came since, or your Reviewer passed a newer commit the Lander moves it to (`passed_newer`). What
    it waited for there was the old head's. A judgment that stays the same counts from its first
    time. It acts on the issue the change names; a change that names none wakes
    nobody, and its record says so. `wake` alone acts on it.
  - `hold_stands`: a `hold` stands on an open issue, said on it: a person's, an agent's, or the one Mandately puts on
    a request past its appetite. A second `hold` on held work is no new fact, and a `hold` on an issue above it is that
    issue's own. A `hold` given as the reply to an ask for a `go` or a `ship` is none: it holds that merge or that
    deploy alone ([`hold`](#hold)). `stop` alone acts on it.
  - `hold_lifted`: the hold whose tree a `stop` row stopped was lifted, by a word `hold.lifted_by` names on the issue
    or above it, or by Mandately's own lift of its appetite hold. A tree stopped for a `hold` given as the reply to an
    ask for a `go` or a `ship` is restored by the word that ask asked too, once no other hold stands. Once for each
    hold.
  - A train's facts, each about one deploy of a train or of a daily ask that waits for its release candidates' pass,
    once for each time it happens: `train_passed`, `train_failed` and `train_stalled`, its release candidate passed,
    failed or has no verdict in time; `train_after_shipped`, `train_after_failed` and `train_after_stopped`, the deploy
    it starts after ended so; `train_deploy_failed` and `train_smoke_failed`; `train_repin` and `train_ship`, a person
    said that word on it; and `train_fixed`, a fix whose issue's metadata `fixes_main` names the deploy's repository
    merged after its release candidate failed, while it still waits. It acts on the train's issue, `wake` or `ask`
    alone. Read [Each train's record](../../work-and-ships/ships-and-the-daily-departure.md#each-train-s-record).
  Then the fields its fact is read by, each `<field> is <value>` or `<field> in [a, b]`:
  - `kind`: for `review_changes` and `state_entered`, the kinds of row it reads, `request` and `build` without it.
  - `state`: the state the row is in when the fact counts. For `run_ended` and `run_committed`, the run's end
    states. A `plan` row that says `state in [backlog, todo]` plans a request only before its work started.
  - `work`: for `run_ended` and `run_committed`, the states its work is in when the end counts, such as
    `work is building`.
  - `route`: for `state_entered` on requests and builds, the routes it reads (read [Routes](#routes)), every route
    without it. An ask's own issue is never read.
  - `held`: for `state_entered` on requests and builds, what holds the close of merged work it reads (read
    [`merged`](#merged)), any of them without it. `held only [a, b]` reads the work that one or more of them hold
    and nothing else.
  - `waits`: for `change_waits`, and needed there, the merge check's reasons it reads:

  | reason | the merge check |
  |---|---|
  | `passed` | passes, and the change has not merged |
  | `review` | waits for a review |
  | `changes` | waits for a new commit after a review asked for changes |
  | `rounds` | waits for a person after the review rounds ran out |
  | `go` | waits for a person's `go` |
  | `look` | waits for a person's `ok` to the look of a visual change |
  | `steward` | waits for the owner's `go` or the Steward's pass |
  | `consent` | fails: a path or a credential name outside its issue's consent |
  | `box` | waits for the box check, the box check failed, or its record run passed and the recordings wait to be committed. A change that also waits for its look waits for the box first. The look is asked with the box's frames, so `look` comes once the box passes |
  | `hold` | waits behind a `hold` |
  | `parked` | waits while its issue is parked |
  | `cancelled` | fails: its issue was cancelled |
  | `land_after` | waits for its issue's `land_after` day |
  | `trial` | waits for good: its issue tries an outside pull request, which merges where it was opened first |
  | `unjudged` | could not be judged at the head: what it needs was not read |

  A change that passed and has not merged reads by the forge's reason instead, once Mandately read one. Read
  [Why a passed change waits](#why-a-passed-change-waits).

  On a change, `state_entered` reads its own states: `{when: [state_entered, kind is land, state is closed], then:
  wake Conductor, why: it closed unmerged, within_h: 24}` wakes the Conductor on the change's issue when it was closed without merging, unless that
  issue is closed.
  Then `not` and each hold it waits behind, in the table below, such as `not on_hold`.
- `then`: what it does, the act and whom or where, or a list of two, such as `[move building, wake assignee]`:
  - `move <state>`: a state a board status means. The work's issue moves to that status.
  - `wake <whom>`: `assignee`, the agent the work is assigned to; on work assigned to nobody or to a squad, the agent of its
    latest run whose role may `build`; on a person's work, nobody, and the issue says why. Or `holder`: whoever holds the work, else the nearest issue above it that someone holds, else the role that may
    dispatch. Or `filer`: the agent that filed the work, such as a step's, and nobody when a person filed it. Or a
    role in your register, whose agent is woken.
    An agent's run starts on the issue, and a person is mentioned in a comment. Host-session work, or work whose
    holder above it is host-session work, gets a note on it instead, which mentions nobody: its session reads it. Or,
    on `kinds: [ask]` alone, `asked`: one comment on the ask's own issue that mentions the people it is for, never on
    an ask closed there or one that waits on your stack's Inbox alone. Or, with `change_waits` alone, `note`: one
    comment on the change's issue that mentions nobody and starts no run.
  - `ask owner`: asked once for a `go`, in the one ask shape. Or, with `step_blocks`, `ask person`: the step's
    person, else the owner, asked once for the step's own reply word or `failed`. Their reply on the step, or on the
    ask's own issue, closes the step, and the ask closes with it.
    Or, with a train's fact alone, `ask holders of <right>`, such as `ask holders of ship`: the people who hold that
    right, asked once on the train's issue for the word the fact needs: `repin` after a failure or a fix, `ship` after a
    pass, `rollback` or `rollforward` after a failed deploy or smoke check. Never `hold` on your control issue. The
    ask closes itself once the train no longer waits on the fact.
    With `agents_differ`, `ask owner` alone: asked once while the difference stands, on a sub-issue of your control
    issue, for `done` or `keep`, naming the agents that differ. The ask closes itself once they match their files.
  - `assign planner`, alone, with `request_unplanned`. The request goes to the agent of the role that plans.
  - `adopt plan`, alone, with `request_adoptable`. The request's open sub-issues become its plan, as
    [`adoption`](#adoption) reads each one, and nothing is filed. It comes before `plan` in each pass, so a request it
    adopts never goes to be planned again.
  - `stop tree`, alone, with `hold_stands`. Your board is asked to cancel every run on the held issue and its
    open sub-issues that has not ended, running ones too. Each sub-issue in one of `moves` goes to backlog, nobody's,
    and so does the held issue, so no run starts there. One note on the held issue says how many runs it asked to
    cancel, never that they stopped, and any cancel your board refused, with its answer. What moved from where and
    what was cancelled is kept on the issue's ledger row.
  - `restore tree`, with `hold_lifted`, alone or with a `wake`. Each sub-issue the `stop` moved that is still in
    backlog goes back to the state it was in, nobody's, so the move starts no run, and so does the held issue. One a
    person moved since stays where they put it. Each run the `stop` cancelled then starts again, through
    your board's rerun: the same agent, for the same comment or assignment, as a run a usage limit stopped or a
    `pause` cancelled starts again. Never a run that went on through the hold and ended its own way (a cancel asked is
    no run stopped), one on an issue that closed, that a person now holds or moved, or whose agent ran there since.
    While a `hold`, `stop` or `pause` on the control issue or another `hold` stands on it, it waits; a release more
    than a day old starts nothing. Each run is started or settled once, and recorded on the held issue as
    `hold.rerun`. The one woken is told what was restored and what ran on the tree since the hold, as your board
    lists the runs: still running, finished after the hold, or cancelled and starting again. They decide on the
    rest.
- `why`: why it does it, in a few words. Each table's rows say why.
- `rows`: in place of `when`, `then` and `why`, two rows when it names `run_since`: first the row that records the act
  as reaching nobody, `then: nobody` (a `move` stays: `[move building, nobody]`), whose `when` is the act's with
  `run_since` in place of `not run_going`; then the act's own row. `mand upgrade` writes them so.
- `after_min`: the minutes it waits past the fact, 0 without it.
- `within_h`: a fact older than this many hours is never read.
- `max`: how many times it acts on one fact, 1 without it. A repeat waits `after_min` after the one before.
- `moves`: for `hold_stands`, and needed there, the states of the open sub-issues its `stop` moves to backlog, such
  as `[todo, in_progress, in_review, blocked]`. A sub-issue in another state stays where it is.
- `title`: optional, the row's name as a person reads it, such as `After lifted`. Loops shows it, and without it the
  row's own name.
- `does`: optional, one line on what the row does, such as `Wakes whoever holds an item once every issue its after
  names has closed.` Loops shows it, and without it what the row does in Mandately's words. Neither changes what the
  row does. Every row of the default pack has both.
- `details`: for `agents_differ`, the text its ask shows under Details, such as the command that pushes your agents.
  Without it, the ask points at Push to the board on the Agents screen of your stack's page.

| hold | what holds the row |
|---|---|
| `paused` | your control issue's `hold` or `stop` stands, or its `pause` stands and the work is not expedite |
| `on_hold` | a `hold` stands on the work or on an issue above it |
| `unreleased` | the work is not released |
| `waits_elsewhere` | the work waits on what its marks name: a person, an issue, a date or a park, as the `waits` rows read it ([Waits](#waits)): a wait they answer, such as one on issues that have all closed, holds nothing. It also waits on a request's quiet days ([`repeats`](#repeats)) and on the contributor of a trial whose latest review asks for changes |
| `run_going` | a run goes on the work, or one waits in your board's queue |
| `run_since` | not a hold: the term of the row before the act's (`rows`), which holds when a run of the agent the row would wake started on the work since the fact, or waits in your board's queue. Another agent's run counts for nothing. Nobody is woken, and the record says so |
| `usage_stopped` | the run stopped on a usage limit. It starts again after the reset |
| `control_cancelled` | your `pause` or `stop`, or a `hold`'s stop, cancelled the run. It starts again by itself |
| `left_something` | the run's agent left a comment, note, ask or step on the work since the run started, or the run ended with a commit a `run.committed` row reads |
| `moved_since` | since the run started, an agent said something on the work, or someone other than Mandately moved it. A person's comment holds nothing |
| `reviewed_at_head` | the Reviewer's latest review at each head the work was handed in at (its open changes' heads and the commit its latest run ended with) stands: at that commit, or at an earlier head of its change that holds the same change, which a clean update of the change keeps (`update_keeps` in classes.yml). A commit the latest run ended with that only adds files equal to your default branch's tip to a reviewed commit before it (a board runtime's commit of main's newer files) counts as that reviewed commit. With no head known, a review given since the work entered its state holds it |
| `passed_at_head` | the same, where that latest review is a pass: work the Reviewer passed, which a state's time limits leave alone until a new head comes, as a pass moved the work on in the control plane. A `changes` that leaves the work where it is holds nothing |
| `lands_again` | on a closed change: the Lander lands it again, its pull request reopened at the commit the Reviewer passed, as a change of a merged set that an agent or a bot closed unmerged is (read [the runner](../../work-and-ships/builders-and-the-runner.md)). A `closed` row that names it gives that close one notice |
| `items_open` | an open sub-issue carries the work |
| `parked` | the work is parked, or has a day still to come ([Waits](#waits)) |
| `after_open` | the work's `after` names an issue still open |
| `ask_open` | an open ask on the work waits on a person, or the comment answered an ask there. On a change that waits for its look, only a `test` ask for its look at that commit: one opened since its lines last moved, or asked at the commit. It holds there too while the work's own wait stands, as `waits_elsewhere` reads it (an `after` on open work, a day to come, a person's wait): the look is asked once that wait ends, so a row that wakes the builder to ask it wakes nobody before |
| `command` | the comment the fact is about is a command word, such as `release` |
| `seat_out` | the agent's seat sits out a usage limit. A row that wakes an agent waits for its reset without naming it, unless the row has `within_h` or is a heal's |
| `no_slot` | the agent has no free slot |
| `waits_slot` | the item waits only for a free slot of its own role's agent, and dispatch gives it once one frees. A slot that freed, or an item given, within `run.starts` `within_min` holds it too. A slot free for longer, or an agent whose seat sits out a usage limit, holds nothing |
| `red_elsewhere` | on a change: the failed tests its builder was told at its commit failed elsewhere too, in another change's red, in another change's failed box check or on main, within `main.flaky_days`. Such a red is not the change's own, such as a new version of a library that broke a test everywhere |
| `box_due` | on a change that waits for its box check: no FAIL stands at its commit, as its verdict is still to come. It waits for a free test box, runs, waits for its issue's wait to end, or has a second run or a re-run due. A FAIL, a check stopped at its time limit or a record run's pass holds nothing |
| `box_queued` | the same, while its check waits for a free test box |
| `passed_newer` | on a change the Lander opened: your Reviewer passed a newer commit of its issue in its repository, which the Lander has neither landed nor refused yet, so its next pass moves the change there. What the change waits for at its old commit, a red check or a conflict, is that commit's, so `change_waits` holds no fact there and the default `red` row waits for the move. A newer commit found on no agent branch of the issue holds nothing |
| `person_waits` | the work, or open work above it, waits on a person: an open [step](#steps) of theirs, or an open ask to them. An agent's ask to a role, such as the Conductor, holds nothing |
| `waits_admission` | the item's request, or the item itself when its plan names it, holds no admission slot and waits for one: it is not released, or its latest admission in selection.yml did not admit it (`block` or `hold`, such as a full WIP, the windows or the split cap), or it gave its slot up. An admission that skipped it for another reason, such as "nothing to admit", holds nothing, so its wake shows the skip. Without a selection.yml, nothing |
| `quiet_time` | the work's close waits only for its quiet time: the `quiet_time` fact of [`landing.holds`](#close-on-landing) holds, and every row of it that holds reads that fact. Once the quiet time ends, or anything else holds the close too, such as an open change or an ask, it holds nothing |
| `head_on_main` | every head the work was handed in at is on your default branch already: the head of a change of it that merged, or a commit the Lander found main has, in its history or by its tree. A board runtime's commit whose tree is main's, made after the change merged, is no head at all: it carries nothing to review. With no head known, nothing |

A fact from before Mandately first ran these rows on your ledger is recorded once, and nothing is done about it. A
`state.entered`, `change.waits` or `run.committed` row counts from its own first run too, so a limit or a reminder you
add wakes nobody about work that sat in its state before it, nor a `run.committed` row about a run that ended before
it. A limit of a state with a `timeout_h` counts from its first run instead:
read [Wake an agent first](#wake-an-agent-first). An agent is never woken about its own run or act, but a state's limit wakes it whoever
moved the work there. A write your board turns away is tried again on the next pass. `move`,
`wake`, `assign`, `stop`, `restore` and `adopt` need your board's `dispatch` write, and `ask` its `asks` write. A `stop` whose
write your board turns away part way keeps what it did and goes on from there on the next pass.

Four settings above are rows of the same kind: [`changes`](#changes), each row of [`run.wakes`](#run),
[`hosts.ask`](#hosts) and each state's [`limits`](#wake-an-agent-first). Without `reactions`, your file takes the default pack's rows, `after`, `adopt`,
`plan`, `red`, `box`, `refused`, `no_verdict`, `pending` and `own_red`. Write `reactions: {}` to turn them off.

### Why a passed change waits

Mandately merges each change whose merge check passed, once the checks your main branch requires are green (read
[Integrator](../../agents-and-automation/roles/integrator.md)). When one has not merged, each pass of the watch keeps on the change's row why,
from what your forge said: its reason by name, the forge's words and since when. A `change.waits` row reads that
reason in place of `passed`, so it wakes the role that can act on it. A new reason at the same commit starts its time
anew. The same reason in new words keeps it.

| reason | what the forge said | the default pack's row |
|---|---|---|
| `pending` | a required check has not finished, named with its state, such as `ci: queued`, or the forge refused the merge for a required check it says is expected while the branch is not behind its base: tried again on each pass | `pending`: one note after 90 minutes, which wakes nobody |
| `red` | a required check is red, named | `red`: the role that builds, an hour on, unless a run goes on the issue |
| `conflict` | it conflicts with its base branch: a recovery job went to the role that builds | `red` |
| `behind` | it is behind its base branch: Mandately brought it up to date, or the forge refused the merge for a required check it says is expected and the change must be brought up to date first | none: its new commit needs its own merge check |
| `rule` | a rule of its base branch holds it, such as a required review, in the forge's words | `refused`: the Integrator, an hour on, unless a run goes on the issue |
| `refused` | the forge refused the merge for another reason, in its words | `refused` |
| `held` | a `hold` stands on the change, its issue or an issue above it, or one of them is parked | none: it merges once a `release` lifts it |
| `main_red` | it is red only where main is red, by check and job or by failed test | none: it waits for main |
| `no_verdict` | a required check is red only through jobs that ended with no verdict, such as a job that was cancelled or ran out of time. Its failed jobs ran again once by themselves | none |
| `land_set` | it waits to land with its set | none |
| `own` | it is a person's own change and no required check is red: the forge's reason in its words | none: it is theirs |
| `own_red` | it is a person's own change and a required check is red, named | `own_red`: one note on its issue after an hour, which wakes nobody |
| `no_run` | no run of its checks started `unstarted_after_min` after it passed, and it is neither behind nor in conflict: the issue heard it, and the role that builds was woken | none |

Mandately tells the role at once too: the role that builds about a red check or a conflict, the Integrator about a
refusal. A red check on an agent's change is told at once even while its merge check still waits on a person's
`look`, `go` or consent, unless main is red there too, so the word finds it fixed. So is one that waits for its box check
before its look, and one whose box check failed or passed as a record run. The rows are the reminder when
nothing moved. A held change merges nothing and wakes nobody until a `release`
or a `go` lifts the hold. When Mandately merges nothing (`merges` off), or the forge gives no reason it reads, the change keeps
`passed`. A merged change keeps nothing: the forge's merge closes its row.

### A failed box check

A change whose test box failed, or stopped at its time limit, goes back to the role that builds half an hour on: the
default `box` row. So does one whose record run passed: its builder commits the recordings and puts `verify` back, and
the change merges once the check passes at that commit. Each box check at a commit wakes once, so a new `verify` or
`recheck` that fails again, or a record run after a failure, wakes the builder again. A box check whose verdict is
still to come wakes nobody. A person's step or ask open on the work or above it holds nothing here. The builder is
woken all the same, and says on the issue when its fix waits for that person.

A required check that ended with no verdict after the Integrator ran its jobs again (`change.reruns`) goes back to the
role that builds 90 minutes on: the default `no_verdict` row. Its builder may run them again with the `rerun` tool,
while the commit has re-runs left, or find what cancels them.

## Running plans

A team moving onto Mandately has work in flight: released requests whose sub-issues another system filed and gave
out. On the first pass with your board's writes on, the `adopt` row of [Reactions](#reactions) takes each over. Who
holds work on your board, and what each sub-issue becomes, are two lists of rows. Each row has `when` (the facts that
must all hold, each optionally `not`), `then` and `why` (a few words). The first row that holds decides, and the last
catches all.

### `holders`

Optional, the default pack's rows unless you set it. Who holding open work on your board leaves it to Mandately to give
out: an item to its role's agent, a request to the role that plans it. `then` is `give` or `keep`: kept work stays
with whoever holds it.

The facts:

- `unheld`: nobody holds it.
- `person`, `agent`, `squad`: a person, an agent or a squad holds it.
- `squad:<name>`: the squad of that name holds it, in any case.
- `started`: it moved into the start state once, so its work started.

```yaml title=".mandately/lifecycle.yml"
holders:
  - {when: [started], then: keep, why: its work started}
  - {when: [unheld], then: give, why: nobody holds it}
  - {when: ["squad:delivery"], then: give, why: our squad holds what is released}
  - {when: [], then: keep, why: a person or an agent holds it}
```

The default pack gives out only work nobody holds. Name your squad when your board gives released work to one.

### `adoption`

Optional, the default pack's rows unless you set it. What each open sub-issue of an adopted request is on its plan.
`then` is one of these:

- `role`: the role its metadata `role` names.
- `lane`: the role whose agent [`routing.yml`](../../workspace-management/how-rules-work.md#routing) gives its lane.
- a role's name, such as `Builder`.
- `none`: on the plan for no agent. Its own route carries it: a host session, an ask's person, a step's person.
- `unmapped`: on the plan for no agent, and listed for a person.

The facts:

- `item`, `host`, `ask`, `step`, `request`: how intake routed it ([Routes](#routes)).
- `role`: its metadata `role` names a role of your register that takes items.
- `lane`, `lane_none`: routing.yml gives its lane to an agent, or to none.
- `held`: `holders` keeps it with whoever holds it.
- `started`: it moved into the start state once.
- `<key>=<value>`: its metadata `key` reads `value`, in any case, such as `ledger_kind=ship`.

```yaml title=".mandately/lifecycle.yml"
adoption:
  - {when: [host], then: none, why: host-session work is its session's}
  - {when: [held, not started], then: unmapped, why: a person or an agent holds it}
  - {when: [role], then: role, why: its metadata names its role}
  - {when: [lane], then: lane, why: routing.yml gives its lane to an agent}
  - {when: [], then: unmapped, why: no role can be read from it}
```

The plan lists every open sub-issue, in its stage, then in its order on your board, whether or not the other system's
plan named it: one it left in backlog goes out like the rest. An `after` stays where it names an issue under the
request. The adoption is one record on the request, `plan.adopted`, and dispatch reads the plan as any other: an item
goes out when it is released, what it waits on is closed and a slot is free.

An adopted item is released with its request. It names no outcome item it serves, so under a project with an outcome
list it needs no `release` of its own, and the [outcome check](playbooks.md#every-item-serves-the-outcome) asks
nothing about it.

What adoption could not map is listed once, across every request, as a crack on `mand health` and on the owner's
Inbox: a sub-issue no role takes, and one whose `after` names work outside its request. A sub-issue leaves the list
when your agents' `plan` tool names it by its `key` with a role, when that outside work closes, or when it closes.

## Close on landing

With every board write on, your board follows the work as it lands. A merge closes only the work it is for. Each pass
of `mand watch`:

1. An item moves to `done` on your board once its change merged. The change names the item in its title or its branch.
2. A request moves to `done` once its last open item closed, and the quiet time after that close has passed (120
   minutes in the default). At least one item is done, and a change of its work merged.

A request with a plan, or one given to the role that plans it, closes by its items only. A change that names the
request closes nothing, and moves it to [`merged`](#merged) when your rules name that state. An epic closes the same
way, by its builds. Such work with no item to close by closes on its own change instead: an epic planned onto itself,
or a request given to plan that never got items. Its own change carries a commit the Reviewer passed on it. It closes
once that change merged, nothing below holds it and its quiet time has passed. A sub-issue that its parent's plan
leaves out closes on its own change, as any item does.

Three kinds of work never close on a merge, whatever names them:

- [Host-session work](#host-sessions): its session or a person closes it.
- A parked issue: its `parked` mark holds words. You unpark it or close it.
- Work nobody released. A change that merged before the work was released is not its change, before the release or
  after it. So a commit that only mentions a new issue in its title never closes that issue. Work whose class starts
  without a word is released from its filing.

Work with nothing to land, such as a read or a replay, has no change to close it. The Reviewer passes it with nothing
to land: Mandately's `review` tool with `lands: none`, which posts "Review passed with nothing to land." on the issue.
It closes once nothing below holds it and no run on it is live, and its close note names the review. The pass counts
only from the Reviewer, while the work is in review where it was handed in. A later hand-in, or a later review, takes
it away. It is refused while a change that names the issue is open, or while a builder's branch of it ended their
latest run with a commit main lacks: review those at their head. Work with a plan of other items closes by its items
instead. Read [Pass work with nothing to land](../../reviews/the-reviewer.md#pass-work-with-nothing-to-land).

A title alone still closes some work. Released work that has no plan closes on the first merged change that names it
in its title or its branch, once nothing below is open: a top-level issue nobody planned, or a sub-issue its parent's
plan leaves out. So name an issue first in a title only on the change that finishes it, and name it in the
description of any other change. When another change of the same work is still to come, set its
[`more_lands`](#more-lands) mark: that is the hold for it.

The work stays open while something under it is open:

- A change that names it, until the change merges or closes. A reverted change holds nothing and counts as no merge.
- A commit the Reviewer passed that no change carries yet. Work in two repositories gets a review in each, and each
  repository's latest review counts on its own. The work stays open until each passed commit is a change, and that
  change merged.
- Its `more_lands` mark: another change of the item lands later. Read [`more_lands`](#more-lands).
- A sub-issue or a step of it. An ask issue is none: it is not part of the work, and it closes with its ask.
- An `action:` line of its own consent, until a person's step that carries out the action is done. An action is a
  person's act, such as starting a release run, so the merge alone does not finish the work. The step says so with
  `action: yes`, which the step tool writes when the agent sets `action`; a rehearsal or a setup step before the act
  does not. It counts when it is filed on the work or on work under it, or its `blocks` names one of them. The line
  holds the request it was released with: an item that carries a copy of its request's consent closes at its merge,
  as work whose consent names no action does.
- On a request, an ask on its issue.
- On work that closes by its items, an agent's run on it that has not ended. The run may still file work under it.
- On work that closes by its items, the quiet time: a sub-issue of it, a person's step or an ask's own issue among
  them, closed less than `quiet_min` ago. A plan made after an item closed files its items later, and the request is
  still open when they arrive. On a request planned onto itself, or work with no item to close by, its own change
  merged less than `quiet_min` ago too: a word on it, such as a person's look at what it shows, still finds it open.
  On either, a person's answer to an ask on it, less than `quiet_min` ago: the answer closes the ask at once, and the
  agent it wakes has no run on the work yet, so the work is still open when that agent sorts what the answer says.
- A phase of its playbook that has not ended and whose own rows wait, such as an epic's follow-ups without its close
  note: a close ends every phase. Read [When what a phase produces is its exit](playbooks.md#when-what-a-phase-produces-is-its-exit).

These lists are rows of `lifecycle.yml`. Read [`landing`](#landing).

So an item whose change merges closes while an ask on it is open. The ask then closes as `moved`, and its ask issue
closes too.

Each issue moves once. When you move it back to another status, it stays there. It moves again only when a new change
for it merges, or another item under it closes. An issue that is done or cancelled on your board keeps its status, and
Mandately never moves work back.

A change that names an issue only in its description closes nothing. Nor does a change your ledger holds from before
[adoption](../../workspace-management/upgrades.md#adopt-a-ledger-with-history) carried its issue onto it: your previous system judged that
merge and left the work open. Such a change still moves its work to `merged` and says what holds it, and a new change
or an item's close then closes the work as usual. The ledger records each move with its reason,
under the rule `close.landed` for an item, `close.items` for a request and `close.nothing` for work passed with nothing
to land. When the board refuses a move, the work stays
open, and the next pass tries again. In the watch week, or with one of the board's writes off, nothing moves: read
[One write at a time](../../integrations/multica.md#one-write-at-a-time).

Each move gets one note on its issue: "Landed: <change> as <commit> on main." on an item, "Closed: finished work."
on a request, and "Closed: <the Reviewer> passed it with nothing to land (review <its comment>)." on work with nothing
to land. A note the board refuses is posted on the next pass.

### A done by an agent while work is open

A person's done closes work whatever is open under it, and so does anyone's cancel. An agent's or a script's done
stands only once nothing in [`keeps_open`](#landing) is open under the work: a sub-issue, another agent's run, a
change, or a passed commit that is not landed. While one is open, Mandately moves the issue back to the status it had
and says why in one note, once for each such done. The ledger records it under the rule `close.undone`. The issue
closes once those are closed, or when a person closes it. The run of the agent that said done holds nothing.

An account that people.yml lists under `agents` is a script here, also when a person's own session writes through it.
Its done is moved back like an agent's. Only a done from a person's own account overrides.

Work closed from a state that no board status means, such as [`merged`](#merged), goes back to the status it had
before that state. The move back is not a reopen: a change that merged before it still closes the work once nothing
holds it.

### Open work under closed work

Closed work plans nothing more. A sub-issue that is still open when its parent closes becomes a request of its own at
that close: it keeps its class, and it is released as before where a release covers the sub-issues (classes.yml
`released_with_parent`). It is then planned and given out as any request. When you reopen the parent, the sub-issues
still open under it are its items again, unless one got a plan of its own in between. This holds for a close that
stands: a person's done, or a cancel. An agent's done that Mandately moves back changes nothing under the work.

A dispatch write never revives closed work. Your board is read right before an issue is given to an agent, and an
issue that is done or cancelled there by then is given to nobody.

### A merge is recorded

A merge is written on the row of the work it is for in the pass that reads it, before any time limit is read:

| rule | what it records |
|---|---|
| `close.merged` | the work moved to its [`merged`](#merged) state, with the change and its commit. Once for each merged change |
| `close.complete` | every change for the work is on main: no change is open, no passed commit waits to land, and `more_lands` marks nothing. It names the changes |
| `close.voided` | that record no longer stands: a change opened, a commit passed or `more_lands` was set after it |
| `close.held` | why the work is not closed yet, in words. Once for each merge and reason, so a new reason is a new record |

While the work is open, Mandately also keeps its metadata `merged_sha` on your board: the commit its newest merged
change made. It clears it to an empty value when that change is reverted, or when a person reopens the work after the
merge. An agent's run reads your board, not your ledger, so this is how its `plan` tool sees that the work merged
([`plans`](#plans)). Mandately writes it only when it changes.

### `merged`

```yaml
request:
  merged: merged
  states:
    merged: {owner: team}
```

`merged` names the state that work moves to once a change for it merged, until it closes. Set it and work whose change
is on main stops waiting in the state where its review was asked for, so that state's `timeout_h` asks nobody about
it. The state is one of `states` and is not terminal. No board status needs to mean it: the issue keeps its status on
your board until it closes. `build` takes the same key. Leave it out and the work stays in its state until it closes.
Work that closes by its items, a request with a plan or an epic, moves too when a change names it.

To move only work that has started, name the state under `to` and the states it moves from under `from`:

```yaml
request:
  merged: {to: merged, from: [in_progress, in_review]}
```

Work in any other state stays there when a change for it merges. Its row still says what holds its close.

The state takes time limits like any other, each read by what holds the close, by the names of
[`landing`](#landing): `held` on a row of `limits`, `ask_held` for its asks. An open change has its own clocks
(`change.waits` in [Reactions](#reactions)), a step and an ask wait on a person, and a sub-issue has its own limits, so
a team names what its own rows are for:

```yaml title=".mandately/lifecycle.yml"
request:
  states:
    merged: {owner: team, unless: [paused, on_hold], timeout_h: 2, ask: owner, ask_held: [pass],
             limits: [{after_min: 30, when: [held is more_lands], then: wake Conductor, why: more lands},
                      {after_min: 120, when: ['held in [pass, quiet, run]'], then: wake Conductor, why: it stays open}]}
```

`held is` and `held in` read work that one of the names holds, beside anything else. To wake about work that only
some holds keep open, write `held only [...]`: `held only [exit_check]` reads work whose playbook's exit check alone
holds it, never work that an open sub-issue holds too. Such a row counts its minutes from when what holds the close
last changed, so `after_min: 30` wakes 30 minutes after the quiet time beside the exit check ended, not 30 minutes
after the merge. It wakes once while the work stays in the state, as other rows do:

```yaml title=".mandately/lifecycle.yml"
request:
  states:
    merged: {owner: team, unless: [paused, on_hold],
             limits: [{after_min: 45, when: ['held only [exit_check]'], then: wake Conductor, why: only its exit check}]}
```

Each merged change moves the work once. Move it back yourself, to rework what is still open, and it stays where you
put it until another change for it merges.

### `landing`

```yaml
landing:
  holds:
    - {when: [change_open], then: change, why: a change that names it is still open}
    - {when: [pass_owed], then: pass, why: a commit the Reviewer passed no change carries yet}
    - {when: [more_lands], then: more_lands, why: 'its more_lands mark: another change lands'}
    - {when: [sub_issue_open], then: sub_issue, why: a sub-issue of it is open}
    - {when: [step_open], then: step, why: a person's step on it is open}
    - {when: [action_unstepped], then: action, why: "its consent names an action, and no person's step that carries it out is done"}
    - {when: [ask_open], then: ask, why: an ask on a request with sub-issues is open}
    - {when: [run_live], then: run, why: an agent's run on work that closes by its items is live}
    - {when: [quiet_time], then: quiet, why: 'a sub-issue of it closed, an ask on it was answered or its own change merged less than quiet_min ago'}
    - {when: [exit_waits], then: exit_check, why: a phase's exit rows say it waits}
    - {when: [], then: none, why: nothing holds its close}
  quiet_min: 120
  leaves:
    - {when: [host_work], then: host, why: 'host-session work: its session closes it'}
    - {when: [parked_stands], then: parked, why: 'parked work: a person unparks or closes it'}
    - {when: [planned], then: planned, why: a request with a plan closes by its items}
    - {when: [epic], then: epic, why: an epic closes by its builds}
    - {when: [not released], then: unreleased, why: "not released before the change merged: the change is another's"}
    - {when: [], then: none, why: a merge moves and closes it}
  keeps_open: [sub_issue, run, change, pass]
  refused: {role: Reviewer}
```

`holds` is rows of what holds the close of work whose change merged or whose items closed: `when` (facts, each
optionally `not`), `then` (the hold's name) and `why`, the last row catching all. Every row that holds is said, in the
rows' order, each with its fact's reasons; the record names each hold by its `then`. Take a row out and that hold holds
nothing.

| `then` | its fact | what holds the close |
|---|---|---|
| `change` | `change_open` | a change that names the work and is still open |
| `pass` | `pass_owed` | a commit the Reviewer passed that no change carries yet |
| `more_lands` | `more_lands` | the work's `more_lands` mark |
| `sub_issue` | `sub_issue_open` | an open sub-issue |
| `step` | `step_open` | a person's open step |
| `action` | `action_unstepped` | an `action:` line of its own consent, never a copy an item carries, until a person's step that says `action: yes` is done on it or on work under it, named with the line |
| `ask` | `ask_open` | on a request, an open ask on its issue |
| `run` | `run_live` | on work that closes by its items, an agent's run on it that has not ended |
| `quiet` | `quiet_time` | on work that closes by its items, a sub-issue (a step too) that closed less than `quiet_min` ago; on a request planned onto itself, or work with no item to close by, its own change that merged less than `quiet_min` ago; on either, an ask on it that a person answered less than `quiet_min` ago |
| `exit_check` | `exit_waits` | a phase of its playbook not ended whose own rows say it waits, named by what it lacks |

`quiet_min` is how long `quiet` holds, in minutes. 0, or no `quiet` row, holds nothing.

`leaves` is rows of the work a merge never moves or closes, read the same way.

| `then` | its fact | the work | what closes it |
|---|---|---|---|
| `host` | `host_work` | host-session work | its session, or a person |
| `parked` | `parked_stands` | a parked issue | a person |
| `planned` | `planned` | a request with a plan, or given to the role that plans it | its items |
| `epic` | `epic` | an epic | its builds |
| `unreleased` | `not released` | work nobody released, or released after the change merged | its own change, merged after its release |

With an `unreleased` row, only a change merged once the work was released counts as its own.

`keeps_open` lists what undoes an agent's or a script's done while it is open under the work: the `holds` rows whose
`then` it names, but `exit_check` and `action`, which hold Mandately's own close only and never move anyone's done back. Read [A done by an agent while work is open](#a-done-by-an-agent-while-work-is-open). Leave the list empty and
every done stands.

A file with no `landing` block takes these rows, and a block that leaves `holds`, `leaves`, `keeps_open` or
`quiet_min` out takes the default's. A fact that is not in the tables is a mistake, and `mand` names it. Before rules
format 3, `holds` and `leaves` were lists of the names in `then`; a file of format 2 reads as the rows they stand for,
in the list's order, and `mand upgrade --apply` writes them.

`refused` is optional. The Lander refuses a passed commit it cannot land: one that is on none of the issue's
branches, one that main has already (in its history, or with its tree), or one a person wrote. The issue's row on the ledger says why, and the reason
goes on the issue as one comment. Name a role and the reason wakes that role's agent on the issue instead, so someone
acts on it. A commit that main has already wakes nobody: there is nothing left to land. When nothing else of the issue
lands either, its reason says to pass the work with `lands: none`, which closes it. A commit your git connection
may not push, such as a change to `.github/workflows/*` from a GitHub App without `workflows`, is a person's to land.
Its reason and the commands go on the issue once, a person is asked once, and it is never pushed again. No role is
woken for it. [`mand health`](../../getting-started/on-a-multica-you-run.md#see-what-needs-you) names it as
`unpushed_lands` until it lands, never also as `refused`.

### `plans`

```yaml
plans:
  refuses: [closed, parked, run]
```

`refuses` lists the work your agents' `plan` tool files no plan on. Take a name out and a plan is filed there.

| name | no plan is filed on |
|---|---|
| `closed` | a closed issue. A person reopens it first. Also an item whose own change merged: nothing under merged work is given out, so the refusal names the request above it, which takes new items. An agent's run reads the item's metadata `merged_sha` for this, since your board shows merged work in the status of its review ([A merge is recorded](#a-merge-is-recorded)). A request whose own change merged still takes new items |
| `parked` | a parked issue, or work under one |
| `run` | an issue another agent's run is live on. The planner's own run refuses nothing |

A file with no `plans` block takes this row.

A plan may name the request itself as an item, for a request one agent builds alone: nothing is filed, and dispatch
gives the request to that item's role's agent, even while the planner the request went to still holds it. Its own
build is then an item's: the time limits that read items read it (so `waits_slot` and `run_going` hold them), an item
`after` it waits for its own change to merge, not for its close, and only a change merged after the plan named it
counts as that build. Planned onto itself alone, the request closes when that change merges, as an item does; with
items beside it, it closes by them once that change merged too. Once a review passed its own build, a plan names new
items only. The control plane built most requests this way (its `planned_onto_itself` and `own_work`).

An item named by its `key`, the request itself or a sub-issue filed already, takes what the plan gives it as a filed
item does. A brief is written into that issue's description as its `## Brief` section, in place of one there, else
just above its `## Consent` heading. The section ends with a line of its own (`<!-- mandately: end of brief -->`), so
the next brief replaces all of it, the brief's own `##` headings included, and the sections after it stay. A `## Brief`
written by hand has no such line and ends at its next heading. From the consent heading on, the description stays byte for byte, as the consent bound at
its release is hashed. Its `after`, `after_kind`, `waits_on` and `cell` are set as its metadata, each only where it
differs, and its title, role, `after` and `serves` go on the plan. A brief the description holds already is not written again. When the board does not write
the description, the brief goes under the item in the plan comment, and the tool says so.

### `more_lands`

Some work lands in two changes, one after the other. Your Reviewer marks it when it passes the first: the board
metadata key `more_lands` (`playbooks.yml` `marks`) on the item.

| the mark holds | the item stays open until |
|---|---|
| the item's own land branch, such as `land/wx-12` | a second change merged, one of them on that branch, in any repository |
| that branch after a repository, such as `wexby/api:land/wx-12` | a second change merged, one of them on that branch in that repository |
| any other words, such as `true` | the mark is taken off |
| `false`, `0`, `no`, or nothing | it holds nothing |

While the mark holds, the first merge closes nothing and `close.complete` is not recorded. The item's first merge
never lifts the mark: every change of an item lands from its land branch, so that merge is the change the mark was
set beside. Merges count from the item's last reopening. Work with a change in each of two repositories may name the
repository whose change lands last; the bare branch lifts at the second merge in either. Work with three or more
changes takes words, and the mark comes off when the last one passes. Case does not count.

### `learnings`

Optional: the metadata key that lists the comments a close resolves, such as the lessons an agent wrote down while it
worked. When an issue closes, by a landing, a person or an agent, each comment id in that key (separated by commas)
is resolved on your board, once, within a day of the close. The close's note says which comments were resolved and
which could not be. The default sets none, and then nothing is resolved.

```yaml title=".mandately/lifecycle.yml"
learnings:
  metadata: learnings
```

## Tests

### `test_command`

Optional: the one command your CI runs the tests with, on one line, such as `python -m pytest tests -q`. When a plan
names its items, the watch reads each brief's checks against it. A brief that runs the same tool on test files without
the command's arguments, or names test files without the command, gets one note on its request. Read
[The plan's checks and your test command](../../planning/plans-and-items.md#the-plan-s-checks-and-your-test-command).
The default sets none, and without it no brief is read.

```yaml title=".mandately/lifecycle.yml"
test_command: python -m pytest tests -q
```

## Retention

### `retention`

Optional: how many days the ledger keeps a closed row, per kind of row, such as `run: 90`. A row goes once it has been
closed for longer than its kind's period, and its removal is recorded on the ledger. A kind with no period is kept
forever, and the default sets none. The default schedule removes rows every night, so a period applies from the
night after it merges. [Retention](../../workspace-management/retention.md#remove-it) explains how a row is removed.

The kinds are the ledger's: `request`, `build`, `run`, `land`, `ship`, `spend`, `incident`, `step`, `ask`, `agent`,
`skill`, `box`, `proposal`, `literacy`, `rotation`, `canary`, `seat`, `export`, `draft`, `project`, `main`,
`finding`, one thing [`mand health`](../../getting-started/on-a-multica-you-run.md#see-what-needs-you) found, closed once the watch finds it no more,
`repeat`, the request filed for a kind of finding that keeps coming back ([`repeats`](#repeats)), closed with it, and
`deputy`, one act of a person's [deputy](../../workspace-management/people-and-rights.md#deputy), closed as it is recorded, and `doctor`, one command the
[doctor](../../agents-and-automation/roles/doctor.md#what-it-runs-under-its-grants) ran under its grants, closed the day after the digest that
lists it, and `train`, the record of a train or of a daily ask, closed with how it ended
([Each train's record](../../work-and-ships/ships-and-the-daily-departure.md#each-train-s-record)).

## The file's format

### `format`

The layout this file is written in. A file without it is format 1. Leave it as it is: when a new version of Mandately
changes the layout, `mand upgrade --apply` rewrites the file and this number. Read more on the
[Upgrades](../../workspace-management/upgrades.md) page.

## The default

<!-- pack: lifecycle.yml -->

## Change it

Your board's triage status counts as backlog, and a review should not wait more than a day:

```yaml title=".mandately/lifecycle.yml"
request:
  start: in_progress
  done: done
  states:
    backlog: {owner: owner}
    todo: {owner: team}
    in_progress: {owner: assignee}
    in_review: {owner: reviewer, timeout_h: 24}
    blocked: {owner: assignee}
    done: {terminal: true}
    cancelled: {terminal: true}
  board_status:
    triage: backlog
    backlog: backlog
    todo: todo
    in_progress: in_progress
    in_review: in_review
    blocked: blocked
    done: done
    cancelled: cancelled
```
