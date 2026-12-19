# heals.yml

`heals.yml` says what Mandately fixes by itself when the watch finds something wrong. Each thing `mand health` names
is a finding, kept on the ledger by its kind and its subject: an issue, an ask, a step or a change. A heal is a row
that reads one kind of finding and takes one action from Mandately's own list. It acts at most `max` times while the
finding stands, and the record shows each time.

The file is optional. Mandately's own rows heal a date written in an item's `after`, a request that holds its slot
with no run, blocked work with no open ask, work no person moves, open work with no mover, a step whose run did not work, and an agent idle while work waits for it. Four more send work that is late, work nobody moves, a run
that never started and a question asked again straight to the doctor and the owner. Eleven more read
[work that does not flow](#work-that-does-not-flow). One sends on the kinds one write on the board clears, one sends
[counts of the last day](#counts-of-the-last-day) to the owner alone, and one sends on
[any other finding](#a-finding-no-row-reads). A file of yours adds its rows to those. A row of yours with the same name
takes the place of Mandately's, and `off: true` turns Mandately's row off. A file of yours may also name commands of
your own that a row runs, such as the script that takes a test box down.

```yaml title=".mandately/heals.yml"
digest_at: "08:30"
heals:
  dated_after:
    when: [finding_open, finding is dated_after, not on_hold]
    then: set date
    why: nothing waits on a date written in an after, and the start date keeps an item back
  slots:
    when: [finding_open, finding is slots, not paused, not on_hold]
    then: wake Conductor
    why: a request has held its slot with no agent's run on it or under it
    text: "{issue} has held its slot with no agent's run on it or under it.{moved} Move it on, park it with why, or give its slot back."
    verify_min: 60
  machine_held:
    when: [finding_open, finding is machine_held, 'held in [change, pass, more_lands, sub_issue, action, run, exit_check, unpassed, review]', not paused, not on_hold]
    then: wake Conductor
    why: work that landed, or work in review no change names, has stood still in a state no person moves, and what holds its close is nothing a person must do
    text: "{work} has stood still in `{state}`. {holds} Do what it names, or record what it waits on with your `note`'s `waits_on`."
    verify_min: 60
  late:
    when: [finding_open, finding is late, not paused]
    then: wake Conductor
    why: work past its time limit
    text: "{issue} is past its time limit. Move it on, or record what it waits on with your `note`'s `waits_on`."
    max: 2
    verify_min: 120
    escalate: [doctor, owner]
    by_hand: [wake Conductor]
```

A row may run a command of your own, which Mandately's stack runs as a job:

```yaml title=".mandately/heals.yml"
commands:
  box_down:
    run: tools/testbox/testbox.sh down {name}
    object: [orphan_boxes]
    why: an orphan test box costs money
  reopen:
    run: tools/pr.sh reopen {repo} {number}
    object: [ci_unstarted]
    undo: true
consents:
  - command: box_down
    object: orphan_boxes
    why: a test box with no open box row, up over an hour
heals:
  orphan_box:
    when: [finding_open, finding is orphan_boxes]
    then: run box_down
    after_min: 60
    why: a test box with no open box row
  ci_kick:
    when: [finding_open, finding is ci_unstarted]
    then: run reopen
    why: a pull request whose CI never started
```

## Change it in the app

Flows > Heals holds each heal: the finding it reads, what it does, when it checks, who it goes to next and how often
its heals held over the last 7 days, with a switch that turns it off. Under the heals, it holds the daily digest's time,
the commands a heal may run and the standing consents. Overview's Running without a person shows the heals that hold
beside the other numbers of [running without a person](lifecycle.md#running-without-a-person).

Change one field there, and the app shows the lines it changes, then opens the pull request. It waits for the owner's
go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history.

## What Mandately finds about itself

Each alert Mandately raises about its own work is a finding, so a row may heal it:

| kind | what it finds |
|---|---|
| `failed_jobs` | a job of your schedule that failed, had nothing to do, or missed its time |
| `watch`, `failing_passes`, `slow_pass`, `unconnected` | the watch gone quiet, failing, slow, or without a source |
| `broken_chain` | the ledger's hash chain breaks, as the watch's last pass found: the seq where it breaks, and why |
| `push_missed` | changes on your board in the last day that the board's push did not tell the watch of, which it read on its next pass |
| `stack` | a service of your stack gone quiet: the scheduler, or the dashboards with no write for 45 minutes |
| `isolation` | the runner's isolation check found something, or went quiet |
| `runner` | a job on the runner's queue that no runner took within 2 minutes |
| `boxes` | a test box still up past its time |
| `box_setup` | a box check whose setup cannot ready a box, such as a missing script (exit 127). A pull request in conflict with its base is left out once the agent that may build has its recovery job for that commit |
| `orphan_boxes` | a test box up with no open box row: one whose delete failed, or one your check reports |
| `ci_unstarted` | a change that passed its merge check and whose CI never started at its head |
| `held_merges` | a change whose merge waits for a box verdict that will not come, as its box setup was given up |
| `unverdicted` | a release candidate with no box verdict: its box could not be readied, or its own check ran past the time its box gives it. Each train is timed from its own check, never from the box of the train before |
| `orphan_pulls` | a pull request on no open work, as your check reports it |
| `dirty_checkout` | a shared checkout with changes in it, as your check reports it |

Two more name what your doctor may do under a [grant](#the-doctor-s-grants):

| kind | what it finds |
|---|---|
| `unpushed_lands` | a passed commit your git connection may not push, such as a change to a workflow file, which a person was asked to land. It is never also `refused` |
| `agents_differ` | the agents on your board that differ from their files on main, as your `agents_differ` [reaction](lifecycle.md#reactions) last read them |

Your own checks report the last three of the first table. A check of yours, run each hour by [`schedule.yml`](../../agents-and-automation/the-schedule.md#the-jobs), says what it
found of one kind, the whole list each run:

```bash
mand notice "Test boxes up with no box row" --found orphan_boxes --subject test-rec --subject test-x
```

A subject the next list leaves out is found no more, and a list with no `--subject` says it found nothing. A list
stands for 25 hours at most. Each subject's name is the finding's `{name}`, which a command may use.

A product alert, such as a full disk, an expiring certificate or an error in Sentry, is the kind `alerts`. It stays
with Ops through the [alerts connection](../../integrations/alerts.md), which files its issue and gives it to Ops. Its finding
says it is Ops', and no heal acts on it: the rules refuse a row or a command that names it.

## What happens to a finding

1. A pass of the watch finds it, and its row opens on the ledger.
2. Each row whose terms hold acts on it. The finding is `healing` while the action runs, then `verifying`.
3. The first pass that finds it no more resolves it. Nobody is told. A `slots` finding a row acted on stays while an
   agent's run goes on its work, often the run the row woke. Once that run ends, the finding is checked again, so
   one heal is one wake, however many runs follow it.
4. From `verify_min` minutes after the heal, a finding still there did not heal. It is `open` again, and the row heals
   it again, up to its `max`. A [`run`](#when-a-command-runs) heals once its command has run: until then the finding
   is not healed again or escalated.
5. Still there after the row's last heal, it is `escalated`, once while it stands. It goes to who the row's `escalate`
   names, in order.
6. Each role of your register in that list is woken on the finding's issue, such as your doctor. A role your register
   does not have, has with no agent, or whose agent is not on your board, is passed by.
7. The people who hold each right in that list, such as `owner`, read it in the next daily digest in your team chat, at
   [`digest_at`](#digest-at). A role woken first has the row's `verify_min` before then.

Each heal is recorded on the finding's row, with what it did. A heal that had nothing to do, or that your board cannot
make, says so on the record and counts as one of its times. A write your board refused is tried again on the next pass,
and nothing is recorded until it is made. Each heal that did not hold, each move to `escalated` and each role woken is
recorded too. The row keeps `failing_since`, when the first heal of the spell did not hold, and `streak`, how many in a
row did not. A finding that clears and comes back starts a new spell, and goes on again only once its new heals fail.

[Overview](../../workspace-management/the-app.md#overview)'s Healing, last 7 days, shows the heals and how many held, the time to heal,
how many went on and the repeats filed, then each finding a heal is working on or that went on. Each opens its own page,
with where its spell stands and every move on its row, newest first.

## Blocked work with no open ask

One of Mandately's rows reads [`blocked_unasked`](lifecycle.md#work-that-does-not-flow):

```yaml title="Mandately's own row"
heals:
  blocked_unasked:
    when: [finding_open, finding is blocked_unasked, not paused, not on_hold]
    then: wake assignee
    why: blocked work no open ask holds, often after the role a `to` ask went to answered it
    text: "{issue} is blocked with no open ask, as the watch has found since {since}. If a person must decide, ask them with `ask`. If it waits on another issue, set that issue in its `after` and move it out of blocked: that issue's close wakes it. Otherwise move it on."
    verify_min: 60
    escalate: [doctor, owner]
    by_hand: [wake Conductor, set date]
    clears_by: [wake Conductor, set date, wait]
```

Work most often stands like this after a builder asked a role, such as `to: Conductor`, and set its work `blocked`. The
role's answer closes the ask within minutes. If that answer leaves the work waiting on another issue or a run, nothing
holds it, and nobody moves it. The row wakes the agent that holds the work, with the ways out. An hour on, a finding
still there goes to the doctor, then the owner's digest.

Mandately never moves work out of `blocked` itself: the agent or the role that answered moves it.

## A step that did not work

One of Mandately's rows reads [`failed_steps`](lifecycle.md#work-that-does-not-flow):

```yaml title="Mandately's own row"
heals:
  failed_steps:
    when: [finding_open, finding is failed_steps, not paused, not on_hold]
    then: wake filer
    why: a person's step ran on their machine and did not work, so its command needs fixing
    text: "{step}, the step you filed for {request}, ran on its person's machine and did not work: {exit}. ..."
    verify_min: 60
    escalate: [doctor, owner]
    by_hand: [wake Conductor]
```

A person runs a step's command on their own machine with `mand runner steps`. When the command exits other than 0,
or its output lacks the text the step's `expect` names, the step stays open on their Inbox. The runner sends only the
result: the exit code and whether the expected text was there. The output never leaves the person's machine, not even
with its secrets cut out. Running the command again shows it.

The row wakes the agent that filed the step, on the step. It names the command, its exit code and what it expected. It
says the person can run the command in their own terminal to see what it prints. It asks the agent to fix the
command, file the step again and cancel the old one. Once the old step closes, or a run of it works, the finding
clears. An hour on, a finding still there goes to the doctor, then the owner's digest. A step a person filed wakes
nobody, and goes straight on after that hour.

The `step` tool also refuses the commands [`step.refuse`](lifecycle.md#step-refuse) names as they are filed, such as a
command that posts its own output to the board, or a `; rm` after the command, which hides its exit code.

## An agent idle with work

Mandately's row `idle_with_work` reads [`idle_with_work`](lifecycle.md#agents-idle-with-work):

```yaml title="Mandately's own row"
heals:
  idle_with_work:
    when: [finding_open, finding is idle_with_work, not paused]
    then: wake Conductor
    why: an agent with a free slot has had no run for 10 minutes while work waits that nothing a person set holds
    text: "{subject} is idle with work waiting, as the watch has found since {since}. Give it the work, or record what the work waits on."
    after_min: 10
    verify_min: 30
    escalate: [doctor, owner]
    by_hand: [wake Conductor]
    clears_by: [wake Conductor]
```

Each pass already gives out what it can. Its admission frees the places held by work that waits on no agent, as your
[`selection.yml`](selection.md) rows say, and admits the next requests. Its dispatch then gives out their items. So an
agent is often idle for a pass or two while a place changes hands. That clears by itself, and the row waits 10 minutes
before it acts. Still idle then, it wakes your Conductor on your control issue. Half an hour
after that, the finding goes to the doctor, then the owner's digest, with what holds the work.

By hand, the doctor may only do what the row's [`by_hand`](#by-hand) names: wake your Conductor, which goes to your
control issue as the finding is about an agent, not an issue. A wait needs an issue, so the `heal` tool refuses one
here. The doctor wakes nobody while a hold a person set stands.

## Work that does not flow

Mandately's own rows read each kind of [work that does not flow](lifecycle.md#work-that-does-not-flow) that an
action fixes, and send the rest on to the doctor, then the owner's digest:

| kind | Mandately's row does |
|---|---|
| `own_item_waits` | `after own`: makes the items a wait names under the work its `after`, and takes the wait off when it names nothing else. A wait that also names a person stays. An open ask in the `after` is found no more, so a wait on the person it asked clears the finding on the next pass. The agents' `ask` tool puts the ask issue it files in the work's `after` itself. The tool `note` and the doctor's `wait` do the same for an open ask their wait names. This row is the net for any other writer, such as a mark set by hand. |
| `stale_waits` | `clear wait`: takes off the wait whose reason ended: every issue it names closed, or a person it names acted on the work since it was written. A wait that names a person, an agent or a day still to come stays on, whatever the issues it cites say, until that person acts. Where a reply wakes your Conductor, a comment of that person's leaves the wait on for it to read, whether the reply row or the comment's own mention woke it, and only a word of theirs that took effect, such as a `release`, ends the wait; and a wait counts from when it was written, never from before an issue it names was filed. |
| `dated_waits` | `set date`: opens a person's wait with the one day still to come it names, as `2026-12-10: <its words>`, so the work waits for that day. A wait that names several such days, or a person beside its day, stays as it is. Half an hour after it was first seen, the row `dated_wait_days` wakes your Conductor on it, naming the days. |
| `stuck` | `wake Conductor`: tells your Conductor, in the pass that finds it, what blocks open work that would stay open even if every wait it names ended. By hand, the doctor clears it by `wake Conductor`, `clear wait` or `drop above`, which takes the work above out of the `after` |
| `finished_open` | `wake Conductor`: tells your Conductor what holds the close of a request whose items are all closed |
| `ask_issues` | `close ask`: closes the issue of an ask that is over. An open ask whose issue closed goes on. |
| `stale_asks` | `close ask`: closes an open ask whose reason ended, with a note on its issue saying why. A `ship` ask ends as the departure ends one with nothing left to ship: its train issue gets that line. Nobody's word answers it, so no `hold` stands after it. |
| `freed_waits` | sends it on half an hour after first seen. Each pass's admission gives the request a place back when your rules let it, so one still without a place waits on a rule or a person. |
| `idle_wakes` | sends it on half an hour after first seen |
| `held_admissions` | sends it on an hour after first seen |
| `asked_again` | sends it on an hour after first seen |
| `unpushed_lands` | `run land_push`: lands it as your doctor, under its [grant](#the-doctor-s-grants) |
| `agents_differ` | `run agents_push`: pushes the agent files on main to your board as your doctor, under its grant. Its finding names each file at its version. A later merge of another version is a new difference, so the push before it held. |

With no grant, the last two run nothing and ask nobody: a person was asked already. A heal that did not hold goes on
30 minutes later, or 60 for `stuck`, `finished_open`, `unpushed_lands` and the Conductor's wake on `dated_waits`. Each row names `escalate: [doctor,
owner]`, and the doctor may do by hand what its `by_hand` names. Read each row under [The default](#the-default).

By hand, the doctor may do this on the kinds that go straight on, or whose command needs its grant. Of that, only what
[`clears_by`](#clears-by) names clears the kind, so the `heal` tool takes only that:

| kind | `by_hand` | `clears_by` | what it is for |
|---|---|---|---|
| `held_admissions` | none | none | the fact its selection row needs comes from a person's word or a change to the row, so the doctor sorts it `person` |
| `asked_again` | `wake Conductor` | `wake Conductor` | tell your Conductor the answer a person gave before, so it closes the ask's own issue |
| `agents_differ` | `look again` | `look again`, `run agents_push` | read your board's agents again after a push by hand, rather than wait for the next timed read |
| `unpushed_lands` | none | `run land_push` | only landing the commit clears it, and only `run land_push` under the doctor's grant does that |
| `refused` | `wake Conductor` | `wake Conductor` | tell your Conductor the refusal, whose words the doctor's wake carries |
| `moves` | `wake Conductor` | `wake Conductor` | tell your Conductor the one write on the board that clears it |
| `counts` | none | none | a count of the last day: the doctor is never woken on it |
| `other_kinds` | none | none | no one act clears every kind it reads, so the doctor sorts it `person` or `defect` |

The `heal` tool also refuses an act that changes nothing, such as `look again` where Mandately keeps no read, or
`clear wait` on work with no wait. It names the sorts that clear the finding instead. Each act a row of Mandately's
own names in `clears_by` is proven to clear its kind by a test, `tests/test_clears_by.py` and the files beside it.

A `run` by hand is held to the doctor's [grant](#the-doctor-s-grants), not to `by_hand`. So the doctor may still
`run agents_push` or `run land_push` under its grant.

## A finding no row reads

A finding that no row reads goes on by itself, so none is ever silent. That is a finding of a kind no row names, such
as a new kind, and a finding whose kind has rows that all leave it out by their `when`. Mandately's row `other_kinds`
reads `finding is other`. `refused` has a row of its own, so it names what clears it, and it waits the same normal
time. So does `moves`, for the kinds one write on the board clears: `strays`, `unreleased_work`, `twins`,
`standing_closed`, `box_setup` and `held_merges`. The rest have no act that clears them all, so `other_kinds` names
none:

```yaml title="Mandately's own row"
heals:
  other_kinds:
    when: [finding_open, finding is other, not paused]
    then: escalate
    why: no other row reads it
    after_min: 60
    escalate: [doctor, owner]
    by_hand: []
    clears_by: []
```

`other` stands for each finding that no other row reads, your rows included. Nobody chose a time for those findings, so
the row waits the normal time of each one's kind: of that kind's past times that cleared on their own, 9 in 10 cleared within it
([`repeats.normal`](lifecycle.md#repeats)). It waits at least its `after_min`, an hour, and a kind with too little
history waits just that. Past it, a finding goes to the doctor, then to the owner's digest. So a kind that clears by
itself stays quiet, and one that outlasts its normal time goes on. The doctor's wake says how long the finding has
stood against its normal time, and what its row lets the doctor do by hand. Three groups are left out, as a person
hears of them another way:

- a product alert, `alerts`, which is Ops';
- a kind that a notice of its own tells, such as `failed_jobs` or `watch`;
- a word a person said that stands, such as a `hold` on your control issue.

To change it, write a row named `other_kinds` in your file. To turn it off, give it `off: true`. A row of yours that
reads a finding takes it out of `other`. Each finding it sends on starts one run of your doctor.

## Counts of the last day

Some kinds count what happened in the last day. No act clears them: each one clears when what it counted leaves the
day. Mandately's row `counts` reads them, and sends them to the owner's daily digest an hour after first seen. It wakes
no doctor, as nothing a doctor does would clear them:

| kind | what it counts |
|---|---|
| `word_runs` | runs that only a word woke, with nothing for the agent after it, that spent over 2,000 output tokens: the wake hook did not end them |
| `failed_runs` | agents' runs that failed |
| `push_missed` | changes the board's stream did not push, which the watch read on its next pass |

```yaml title="Mandately's own row"
heals:
  counts:
    when: [finding_open, 'finding in [word_runs, failed_runs, push_missed]', not paused]
    then: escalate
    why: it counts what happened in the last day, so no act clears it and only the day's end does
    after_min: 60
    escalate: [owner]
    by_hand: []
    clears_by: []
```

A kind of your own that counts a window belongs in a row like this one: `escalate` names a right, and no role.

## The doctor's grants

The doctor runs a command only under a grant: an `action: heal <command> on <kind>` line of its standing consent in
[people.yml](../../workspace-management/people-and-rights.md#consent). Mandately's own commands cover what a person
does most often by hand:

| command | runs | on |
|---|---|---|
| `agents_push` | `mand agents push` | `agents_differ` |
| `land_push` | `mand runner land --issue {issue} --sha {sha} --repository {repo}` | `unpushed_lands` |
| `mand_read` | `mand`, followed by the doctor's own words | any kind |

`agents_push` and `land_push` are [`grant_only`](#grant-only): Mandately's rows run them as the doctor at once, and
with no grant they run nothing. `land_push` lands the commit with the doctor's own key, `MANDATELY_DOCTOR_GITHUB_TOKEN`. Its change then waits for its
merge check like any other, so a workflow file still waits for the owner's `go`. `mand_read` [only reads](#reads): a
grant may name it `on any`, such as `action: heal mand_read on any`. The doctor then runs `run mand_read ledger --kind
ask`, or another verb that only reads.

## The doctor sorts it

The doctor is the default role that may `heal`: name your agent for it in your register ([The doctor](../../agents-and-automation/roles/doctor.md)).
Woken on a finding, it sorts it with Mandately's `heal` tool, and the record shows each sort:

- `wait`: a real wait. It writes what the work waits on in the issue's `waits_on` mark, so the finding clears. Its words
  name what ends it, as the watch reads a wait: an issue by its key (its merge or its ask), a day or a time in UTC
  still to come, or a person or agent of `people.yml`. A wait on a day (its words name one, such as 10 Dec, and no
  person and no open issue) is written with the day first, as `2026-12-10: ...`, so the work waits until that day and
  goes on it. A time in UTC is written the same way, as `2026-12-10T07:30Z: ...`, so a wait on a wakeup later in the
  day ends at that minute, not at midnight.
- `upkeep`: one act the row's [`by_hand`](#by-hand) names, such as `clear wait` or `wake Conductor`.
- `person`: what a person must do. The next digest names the finding with the doctor's words.
- `defect`: its escape class first, `one-off`, `repeated` with its two real instances, or `design`, then the class
  after `->`: the part that failed, a file and its rule key, such as
  `repeated (WX-3, WX-9) -> .mandately/lifecycle.yml: reactions.red`. The next digest names it too.

Any sort may name its class after `->`, and the finding then counts in that class. A `defect` without one is refused.
A code or rules file needs its key ([`keyed`](lifecycle.md#repeats)): a `defect` that names a whole file is refused,
saying what to add, and another sort that names one counts in its finding's own class.

Its wake says what raised the finding: a refusal's own words, the time limit a late work passed, or what holds a
close. It ends with the finding's id, which the doctor names in the `heal` tool's `finding`, what the row lets the doctor
do by hand that clears it, and what clears it.

The tool refuses, and changes nothing, when the run's agent acts as no role that may `heal`, when the act is not one the
row names, when a wait or an act does not clear the kind ([`clears_by`](#clears-by)), when a wait names nothing that
ends it or only closed issues, when it is `cancel step`, when a `hold`, `pause` or `stop` a person said stands on the
work, or when the words are a command only a person says, such as `release`. It refuses too when the finding named in
`finding` (or, with none named, the one the doctor's last wake on the issue was about) cleared or is not escalated now,
and sorts no other in its place. A refusal records no sort.

A role woken on a finding that records no sort within 60 minutes is woken once more. Its people then read the finding
in the next digest, which says that the wakes went unsorted. A fix by hand that did not hold stays `escalated`, so the
digest still names it. A `wait` or an `upkeep` is recorded on the finding as a fix by hand. It counts as a time its
class came back, unless the `wait` is a real one: on a day, a person or open work elsewhere. When a class keeps coming
back, Mandately files one request for its cause itself ([`repeats`](lifecycle.md#repeats)), so the doctor counts
nothing. The `propose` tool still takes `.mandately/heals.yml` from the doctor's run alone.

## The daily digest

Once a day, at [`digest_at`](#digest-at), your team chat gets one notice, `finding.digest`, never one for each finding.
It names each finding that went on to people since the digest before and still stands: since when, the heals that did
not hold, who was woken first and whose word it waits for. Where a finding knows what holds it, such as a `pause` a
person said, the line says that too, and so do the doctor's words for a person's piece or a defect, or that the
doctor's wakes went unsorted. A finding that
cleared before the digest is left out. When none is left, there is
no digest that day. Your [notice rules](../../integrations/team-chat.md) can hold it, as for any notice.

Heals ask the same `writes` rows as every other write: while writes are off, and in the watch week, nothing is changed.
A `pause` or a `hold` holds a row that names it, such as `not paused`. The loop breaker in `selection.yml` stops a wake
that keeps starting one agent on one issue.

## Settings

### `heals`

Each row by its own name, such as `dated_after`. A finding is read by each row in the file's order: Mandately's rows
first, then yours.

### `when`

The terms that must all hold, in a list:

- `finding_open` first: a finding stands.
- `finding is <kind>`, or `finding in [<kinds>]`: the kinds of finding it reads, as `mand health --json` names them,
  such as `dated_after`, `slots` or `late`. Every row names at least one, and never `alerts`, which is Ops'.
  `finding is other` reads [each finding no other row reads](#a-finding-no-row-reads). It stands alone, and such a row runs
  no command.
- `work is <state>`, or `work in [<states>]`: optional, the state of the finding's issue.
- `route is <route>`, or `route in [<routes>]`: optional, how Mandately routed the finding's issue: `request`, `item`,
  `host` (host-session work), `ask` or `step`. The default pack's `unclear` rows read it: host work goes back to your
  Inbox, and other work wakes your Conductor.
- `held in [<holds>]`, `held is <hold>` or `held only [<holds>]`: optional, what holds the close of the finding's issue
  once its change merged, by the names of your [`landing`](lifecycle.md#landing) holds, as a reaction's `held` reads
  them. Work whose change has not merged holds none of them, so such a row leaves it alone: the default pack's
  `machine_held` row wakes your Conductor only about work that landed, where a state's own limits and rules name
  nothing else. One more hold comes from the finding itself: `unpassed`, work in review that no change names, whose
  review run ended without [passing it with nothing to land](../../reviews/the-reviewer.md#pass-work-with-nothing-to-land)
  or sending it back. The default
  pack's `machine_held` row reads it too, and its `{holds}` asks your Conductor to pass the work so or send it back.
  The row also reads `action`: landed work whose consent names an action no person's step has carried out, so your
  Conductor files that step.
  Work in review whose review is still to come holds `review`: no reviewer's run since the hand-in, no send-back and
  no open change. The same row wakes your Conductor to review it or send it back. A time limit of its state that reads
  it wakes whom it names instead, and a head that carries files outside the work waits for its worker first.
- The holds it waits behind, each after `not`, such as `not paused` or `not on_hold`: the holds a reaction in
  [`lifecycle.yml`](lifecycle.md) may name.

### `then`

The one action it takes. `escalate` takes none of its own: the finding goes straight on to who
[`escalate`](#escalate) names, `after_min` minutes after it was first seen. Use it for a kind no action fixes.

| `then` | what it does |
|---|---|
| `wake <whom>` | wakes a role of your register, `holder` (who holds the issue, else the issue above it), `assignee` or `filer` (the agent that filed the issue, such as a step's), on the finding's issue, and tells them the row's `text`. A finding with no issue wakes them on your control issue. |
| `clear wait` | takes the issue's `waits_on` mark off, so those words hold it no more |
| `after own` | makes the issue's own items, named in its `waits_on` mark, its `after`, and takes the mark off when it names nothing else |
| `set date` | moves the dates the issue's `after` names to its `until` mark, the day it may start, unless that mark holds a later day. It also opens a person's wait that names one day still to come, with no open work holding it, with that day. |
| `close ask` | closes the issue of an ask that is answered or moot. On a `stale_asks` finding, it closes the open ask itself, with a note saying why. |
| `cancel step` | moves a person's step to your board's cancelled status, as its reason ended |
| `look again` | drops a read Mandately keeps that found nothing, so the next pass reads it again |
| `rerun check` | runs the box check of the finding's change again at its head, once per head |
| `put back` | puts host-session work a session took and left back on an Inbox, as host work nobody took: the Inbox of the person its host ask goes to, which is the work's person where people.yml [`ask_to`](../../workspace-management/people-and-rights.md#ask-to) names `filer`, else the owner. It stays there until a session takes it again. |
| `drop above` | takes the issues above the finding's issue out of its `after`, keeping the rest. Work above stays open while the work under it is, so that part held nothing. |
| `run <command>` | runs a command of yours from [`commands`](#commands) on the finding's subject, as a job of your stack, within [the limits below](#when-a-command-runs) |
| `escalate` | no heal: sends the finding on to who `escalate` names |

The marks are the ones your [`playbooks.yml`](playbooks.md#marks) names.

### `why`

Why the row acts, in a few words. Every row says why.

### `text`

For `wake`: what the woken agent or person is told. It may name `{issue}`, `{kind}`, `{subject}`, `{since}` (when the
finding was first seen), `{attempt}` and `{max}`. A row that reads only `slots` may also name `{moved}`: Mandately's
last move on the idle work, such as the request it opened again, as a sentence of its own, or nothing when it made
none. A row that reads only `machine_held` may also name `{work}`, the
issue or deploy, `{state}`, the state it stands in, and `{holds}`, a sentence that says what holds its close, such as
a phase's [`exit_check`](lifecycle.md#landing). A row that reads only `failed_steps` may also name `{step}`, the
step, `{request}`, its request, `{command}`, the command that ran, as a code block of its own, `{exit}`, its exit
code, and `{expected}`, what it expected. None of these holds the command's output, which stays on the person's
machine.
Without `text`, the wake says the finding's kind, its subject and the row's `why`.

### `after_min`

How many minutes after the finding was first seen the row acts, and between two of its heals. Without it, on the first
pass that reads the finding. Or `normal`: the kind's normal time from its own history
([`repeats.normal`](lifecycle.md#repeats)), at least `repeats.min_open_min`. Of Mandately's own rows, only `refused`
and `moves` wait `normal`, as `other_kinds` did for their kinds; each other row's minutes were chosen for its kind.

```yaml title=".mandately/heals.yml"
heals:
  twin:
    when: [finding_open, finding is twins, not paused]
    then: wake Conductor
    why: two issues look alike
    after_min: normal
```

### `max`

How many times it heals while the finding stands. Without it, once. A finding that clears and comes back starts again
from none.

### `verify_min`

How many minutes after a heal the finding must be gone. Until then no heal comes again. Without it, the next pass reads
whether it cleared. For a `run`, the minutes start when your stack ran the command, or when its ask closed with no run. It is also how long the roles in `escalate` have, once woken, before the digest names the finding.

### `escalate`

Who a finding still there after the row's last heal goes to, in order: a role of your register, such as `doctor`,
then a right of [`people.yml`](../../workspace-management/people-and-rights.md), such as `owner`. Each role is woken on the finding's issue once while it
stands, told the finding, its heals and what it may do. Each right reads it in the daily digest. Without it, the finding
goes to nobody and stays on `mand health`. A row that does `escalate` names it.

### `by_hand`

What a role the finding goes to, such as the doctor, may do on it by hand with the `heal` tool: `wake <role>` (a role
of your register, told what the doctor says, on the finding's issue or else your control issue), `clear wait`, `after own`, `set date`, `close ask`, `look again`,
`rerun check` or `drop above`. Without it, the row's own `then`, when it is one of those. `cancel step` is never done by hand: a
person's step is theirs to close. Of these, a row with [`clears_by`](#clears-by) lets a role do only those it names: the
wake offers no other, and the `heal` tool refuses it. A row that does `escalate` with no `by_hand` lets a role do nothing by hand, so it
records a wait or tells a person.

### `clears_by`

Which sorts by hand clear the row's kind: `wait`, a real wait recorded on the work, for a kind the watch leaves out
while a wait holds the work; the acts of [`by_hand`](#by-hand) that do; and a `run <command>` that does. The `heal`
tool refuses any other wait or act on the finding and says which would clear it. It refuses an act that changes
nothing too. A person's piece and a defect are always taken. Without it, any wait, and any act its row lets a role do
by hand. Empty, `clears_by: []`, nothing done by hand clears the kind: the tool takes only a person's piece and a
defect.

```yaml title=".mandately/heals.yml"
heals:
  crack:
    when: [finding_open, finding is cracks]
    then: escalate
    why: work nobody moves
    escalate: [doctor, owner]
    by_hand: [clear wait, wake Conductor]
    clears_by: [wake Conductor, wait]
```

Each act it names is in `by_hand`, or the row's own `then` without one; a `run` names a command of
[`commands`](#commands). Every row of Mandately's own names it.

### `digest_at`

When the daily digest goes to your team chat, as `"HH:MM"` in your time zone (`timezone` in
[`people.yml`](../../workspace-management/people-and-rights.md)). Mandately's own rows set `"09:00"`. Beside the findings, it lists each command the doctor
ran under its grants that day, with the grant and the doctor's reason.

### `off`

`true` on a row with the name of one of Mandately's rows turns that row off.

### `title` and `does`

Optional words for a person: the row's name, such as Date in an after, and one line on what it does. Without them, the
row's own name and its action say it.

### `commands`

Your own commands a row may `run`, each by its name, such as `box_down`. Mandately's stack runs each one as a job: the
scheduler that runs your schedule takes it within a minute, or the stack's watch service where no scheduler keeps
running. It never runs in an agent's container. Each run's end, its exit code and its last lines, goes on the finding's
record.

#### `run`

The command, run in your rules' checkout as written, with no shell. A word may name `{subject}`, `{issue}`, `{kind}`,
or a name the finding gives, such as `{name}` for a box, or `{repo}`, `{number}` and `{sha}` for a change. Each name
fills one word alone, so a value never splits into two. A value that is empty or starts with `-` runs nothing.

#### `object`

The kinds of finding it may act on, such as `[orphan_boxes]`. The finding's subject is its object. A row may run it
only on these kinds. A command that [only reads](#reads) may leave it out, and then acts on any kind.

#### `grant_only`

`true` when only the doctor runs it, under its grant. It never runs as your stack and never asks a person, as your own
rules ask them already. With no grant, its heal says nothing ran, and the finding goes on as its row says.

#### `reads`

`true` when it runs a `mand` verb that changes nothing: `health`, `ledger`, `headline` or `report`, never with
`--push` or a short start of it such as `--pu` or `--p`, which `mand` reads as `--push`. Your rules refuse it on any
other command. A grant may name such a command `on any` kind, and the doctor may
add words of its own after its name, such as `run mand_read ledger --kind ask`. Those words are held to the same verbs.

#### `undo`

`true` when what it does can be undone, such as reopening a pull request. Leave it out when it cannot be undone.

#### `by`

The right of [`people.yml`](../../workspace-management/people-and-rights.md) whose holders may run it, such as `owner` or `release`. They are asked when it
asks. Without it, the owner.

#### `prod`

`true` when it acts in production. It then always asks.

#### `why`

What it is for, in a few words. An ask says it.

#### `cost`

What one run costs, such as `0.30 USD`. A command with a cost runs unasked only as the doctor, under its grant and
within the `spend:` line a person set in its standing consent, and never past it. That holds by hand and by a row.
Anywhere else it asks, even when it can be undone or a row of `consents` names it. Leave it out for a command that
costs nothing.

### `consents`

What a person agreed to once, so a command that cannot be undone runs without asking. Each row names one command and
the one kind of finding it may act on:

#### `command`

The command, by its name in `commands`.

#### `object`

The one kind of finding it may act on unasked, one of the command's own.

Its `why` says in words what was agreed, such as "a test box with no open box row, up over an hour". The file changes
by pull request like any rule, so the consent is recorded where the change merged.

The doctor's grant is another way: an `action: heal <command> on <kind>` line under the doctor's agent in
[people.yml `consent`](../../workspace-management/people-and-rights.md#consent), such as `action: heal box_down on orphan_boxes`. A command a grant names
runs as the doctor, with its own key, and never as your stack: read
[What it runs under its grants](../../agents-and-automation/roles/doctor.md#what-it-runs-under-its-grants). Only a
command that [only reads](#reads) may be granted `on any` kind.

### When a command runs

The limits read in this order, as the consent rules do:

1. A command with `prod: true` asks, every time.
2. A command with a [`cost`](#cost) never runs as your stack unasked: only step 5 runs it.
3. A command that can be undone runs.
4. A command that cannot be undone runs where a row of `consents` names it and the finding's kind.
5. Where the doctor's grant names the command and the finding's kind, it runs as the doctor: its never list first, then
   its cap. Its act is a `doctor` row on the ledger, in the next daily digest. When the never list or the cap stops
   it, it asks.
6. Anywhere else it asks once in the finding's spell.

The ask goes to the holders of the command's `by`, on an issue Mandately files for it alone. So a `go` there merges no
change, and a `hold` there holds nothing else. Its replies are `go`, which runs it once on the next pass, and `hold`,
which runs nothing. A finding that clears first closes its ask as moved, and nothing runs. Once the ask closes, its
issue closes too.

The doctor may also run a command by hand on a finding that went on to it, under its own grant: read
[What it runs under its grants](../../agents-and-automation/roles/doctor.md#what-it-runs-under-its-grants).

While the ask waits for its answer, or the command waits for your stack to run it, the finding waits too. It is not
healed again or escalated, however long that takes. Its [`verify_min`](#verify-min) starts once the command has run,
or once the ask closed with no run.

### `format`

The layout the file is written in. Leave it out, or as `mand upgrade` writes it.

## The default

<!-- pack: heals.yml -->
