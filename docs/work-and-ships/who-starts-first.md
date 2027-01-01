# Who starts first

Released work starts once an agent is free to take it: each role takes as many items at once as `capacity` in its
file says, such as `roles/builder.md`. With `selection.yml`, your rules also decide which released request starts
first, how many are in progress at once (`params.wip`), when new work may start (`params.windows`) and why a request
waits. Work > Starting shows each role's slots in use, then each released request in a group by what it waits on: an
agent, a person, a rule, a date, a merge or a ship, or someone outside. Open a row to read why it waits and the rule
that decides it. `?waits=person` in its address opens that group alone.

<!-- figure: starting | Work > Starting on the watch week: each request that waits, and the rule that decides it -->

Some teams already run a control plane of their own that decides which work starts next, what gets released after a
review, and what ships together. `selection.yml` writes those choices down as rows. The watch checks them against
what your control plane did, and starts and releases work by them. Without the file, nothing here applies.

Each table is a list of rows. The first row whose facts all hold decides:

```yaml
auto_candidate:
  - {when: ["not backlog"], then: skip, why: "not in backlog"}
  - {when: [impact_on_word], then: skip, why: "work that starts on a person's word is never delegated"}
  - {when: [], then: skip, why: "the rest"}
```

A fact never names a class: `impact_alone` holds for work whose class starts `alone` in [classes.yml](../reference/rules/classes.md),
`impact_on_word` for work whose class starts on a person's word, and `delegation_on` while `autorelease` names the
classes that start alone.

Seven more tables are about a ship's train as a board issue of its own: `train_file`, `train_reuse`, `train_ask`,
`train_close` and `train_board` decide where it is filed, who boards it and when it closes, and `train_departs` and
`train_wait` are read and decide nothing. Read [The train's issue](ships-and-the-daily-departure.md#the-train-s-issue).

Two tables of Mandately's own read your playbooks' numbers: `rework`, whether rework past its line asks a person, and
`rollup`, whether a unit takes its items' higher class once enough of them merged on a sensitive path. Read
[Zoom and exceptions](../planning/appetite-and-zoom.md).

## A row's end

A row can say when it ends with `until`: a day, or the close of an issue. A rule for a while, such as no ships until a
migration is done, then ends on its own:

```yaml
auto_candidate:
  - {when: ["metadata.area is billing"], then: skip, why: "frozen until the move is done", until: WX-81 closed}
  - {when: ["metadata.size is L"], then: skip, why: "large work waits for the new quarter", until: 2027-01-01}
```

From the start of that day, in UTC, or from the watch's first pass after that issue closes, the watch passes the row
by, as if it were not in the file. `mand health` then names it each time, until you take it out of the file. The
last row of a table catches all and never ends, so it takes no `until`. An end you write in a comment is never read.

## Reading an issue's metadata

A row reads your board's metadata with one form of term, never a fact named for one of your words. In the tables
that read one issue (`admission`, `candidate`, `class`, `auto_rule`, `auto_candidate` and `expedite_ask`), a term
names what it reads, then how:

| term | holds when |
|---|---|
| `metadata.<key>` | the issue's metadata holds a value under that key: not missing, empty, false or 0 |
| `metadata.<key> is true` | the value is true, yes, 1 or on |
| `metadata.<key> is <text>` | the value is that text |
| `metadata.<key> is params.<path>` | the value is the text at that path of your `params` |
| `metadata.<key> in [a, b]` | the value is one of those texts |
| `metadata.<key> in params.<path>` | the value is one of the list at that path of your `params` |
| `metadata.<key> starts <text>` | the value begins with that text |

`mark.<name>` reads the key your [`marks`](../reference/rules/playbooks.md#marks) give that mark, such as `mark.waits_on`, so a row
follows your marks when you rename one. `title` reads the issue's title. It is a text read, and the row says so. Put
`holder.` first to read the issue whose release it rides, as the `class` facts read it: `holder.title starts
evaluate:`. Text compares in any case, without the spaces around it. Each term takes `not` in front, as a fact does.
A fact whose value is a text takes the same operators, such as `lane is runner` in [routing.yml](../workspace-management/how-rules-work.md#routing); without
an operator a fact holds or does not.

```yaml
auto_candidate:
  - {when: ["metadata.ledger_kind in [ship, ask, accept]"], then: skip, why: "a task for a person"}
  - {when: [defects_only_project, "not mark.kind is defect"], then: skip, why: "its project takes defects only"}
  - {when: [metadata.size in params.auto_release.sizes], then: candidate, why: "sized for the release"}
```

A file written before rules format 2 named facts for one team's words, such as `human_task`, `host_session`,
`routed_ready` or `size_listed`, and facts named for class letters, such as `impact_de`. It reads as before, each row
said with these terms, and `mand upgrade --apply` writes them into your file. A fact that held when any one of several
terms held becomes one row per term, in its place, with the same verdict and why. A file of format 2 that still names
one is refused, and the mistake names the terms that replace it. `parked`, which read the start date, is
`start_to_come`.

When your control plane says on the board that it admitted an issue, proposed one for release, or asked for an
expedite release, the watch reads the same table and records whether it agrees. Some facts only your control plane
knows, such as its run mode or a free slot. A row that needs one of those to decide is recorded as not compared, never
as a disagreement.

The watch reads only your control plane's own comments, from the ids you list under `params` as `control_plane`.
It reads the first line of each, so a person who quotes one is never taken for your control plane. A fact the watch
does not see, such as who filed an issue it holds no events for, is also recorded as not compared.

## Starting work by the rows

With `selection.yml`, an agent gets a planned item only once its request is admitted. Each pass of the watch reads the
`admission`, `class` and `admit` tables for every released request that holds no slot yet. It takes them in the order
that `order.admission` gives. The role's own capacity still applies, so an item needs a free slot and a free agent.

An item also waits for each issue its `after` names, and dispatch and the slots read that wait the same way. A plain
`after` on another item waits for its close, which is its merge. On the request itself, planned onto itself, it waits
for the request's own land, not its close: the request stays open while its items are. On another request it waits for
that request's close, unless [`repeats`](../reference/rules/lifecycle.md#repeats) holds it open until its class is
quiet: it then waits for its land, since that request closes days after its change merged. With `after_kind: code`,
the item waits until that code is live where it runs. Where your rules read a deploy, that is the deploy: production,
for a product repository. Leave `after_kind` out when the item needs only the merge.

An admitted request holds its slot while an agent has some of its work or could start on it. It gives the slot up when
all its open work waits on something no agent does. That is an open ask to a person, a hold, a date to come or other
open work. While a request has open items, an ask to a person on the request counts only through them. On a board that
files ask issues, the ask's own issue is one of them. An ask whose question names one item, and only that one, is that
item's wait. So the request keeps its slot while an agent can start on another item. A hold, a park or a date to come
on the request holds all its work. A request with no open items waits on its ask. A request
[`repeats`](../reference/rules/lifecycle.md#repeats) holds open until its class is quiet waits on
Mandately, even when it is planned onto itself: its work closed, and Mandately closes it. An ask that the [check on every plan change](../reference/rules/playbooks.md#the-check-on-every-plan-change)
raises is not a wait: the work goes on while it waits for an answer. So a request with such an ask is still admitted,
and keeps its slot. The one exception is the ask on a planned item that names no outcome item. No agent gets that item
until a person answers, so its ask is a wait like any other.
Then the next admitted request can start. When an agent can act on it again, it takes a slot back once one is free, in
the same order. It needs work an agent can take now for that: an item to give, its own build, or an item an agent
already has whose work waits on nothing. A request whose items are all closed has none: once it gave its slot up, it
does not take it back while its own change waits for a look. The `admission` rows that let a request hold a slot decide that, never the rows for a first admission,
which a request past its start, such as one in `merged`, never passes. It never pushes out the request that took its
place. The ledger records both moves on the request's row. While it waits, its items' notes say what it waits on now,
and a request the `admission` rows skip says its wait in the record, such as `A8: nothing to admit (an ask to ann)`.

These keys under `params` set what the `admit` table reads. Each is optional.

| key | what it sets | without it |
|---|---|---|
| `windows` | when new work may start, as a list such as `{days: weekdays, from: "09:00", to: "18:00"}`; `days` is `daily`, `weekdays`, `weekends` or a list of `mon` to `sun` | always open, as with an empty list |
| `timezone` | the time zone of the windows, such as `Europe/Amsterdam` | UTC |
| `wip` | how many requests hold a slot at once; expedite work is counted apart | no limit |
| `expedite_limit` | how many expedite requests run at once, beside `wip` | 1 |
| `split` | the shares of `wip` for product and internal work, such as `"60/40"`: internal work holds at most its share while product work waits | no split |
| `harness_projects` | the projects whose work is internal; `product` or `harness` under a request's [`type` mark](../reference/rules/playbooks.md#marks) wins | none |
| `waits_on_no_agent` | open work no agent acts on, so a request whose open work is all such gives its slot up: `states`, such as `[merged]` for merged work whose close waits on a person, and `kinds`, such as `[step]` for a person's steps, and `changes`, the merge check's reasons, such as `[look, go, box, pending]` for work whose open changes all wait for a person's look or `go`, a box check or their checks to finish (a box check that failed is its builder's to fix, so it waits on an agent; a change held until its issue's `land_after` day waits on no agent with or without them), and `rows`, [metadata terms](#reading-an-issue-s-metadata) that name such work, such as `{when: [metadata.host_session is true], then: wait, why: "host-session work: a session's"}`. Work in one of these states, or whose changes wait so, that still has open sub-issues is read through them: it keeps its slot while one of them needs an agent | only the waits above |
| `slot_limit_h` | after how many hours `mand health` names a request that still holds its slot while nothing runs on it or under it, with what its open work is in and what holds it. A request whose open work all waits on something named (a date, a person's step, a look or a go asked, a change waiting for what `waits_on_no_agent` `changes` names, a rule's wake still to come, a run of an agent Mandately woke, or dispatch holding it back for a reason that a person, another issue or Mandately's own pass ends) is left out | nothing is named |

`unasked` under `params` names work that counts as released when it is filed. Each row has its `creator` (an agent's
id or a member's email, as the board names them), a `project`, a `title_prefix` (the words its title starts with, such
as `Incident:`) or both, and its `class` of service.

The rows decide, so expedite work starts outside `wip` and the windows only where your `admit` rows say so. While a
`hold` stands on your control issue, nothing starts. Each decision is recorded on the ledger once, and again when it
changes.

The `class` table may read `fixes_red_main`: the request, an issue above it or an open issue under it names a
repository whose main is red now, an open [incident of a red main](../reference/rules/lifecycle.md#the-main-block), in its metadata
`fixes_main`. With `{when: [fixes_red_main], then: expedite, why: ...}` first, the fix takes the next slot outside
`wip` with no word, and its asks reach a person at once where your `asks.reach` rows read `expedite`. Once main is
green, the row no longer holds.

## The expedite ask

With an `expedite_ask` table, a request filed as expedite gets one ask for a `release` at once, so it reaches someone
who may release it without waiting for a look. The rows decide which requests, such as a request in backlog that is no
sub-issue, filed ready, with `recommended_class: expedite` in its metadata, and not released, held or held by a person.
A fact the watch cannot read asks nothing. Each request is asked once, and the ask goes to the owner and the people who
hold `release`.

## Release after the Reviewer's check

Set `delegated_release: true` under `params`, and work in a class that starts `alone` waits for a release instead.
Your Reviewer gives it, so a person is asked only when the Reviewer objects or gives no answer. This is how our own team
releases its D and E work.

1. Each pass, the watch reads `auto_pass`. It settles the proposal that waits, then proposes one request, one at a time.
2. It proposes the first request that the `auto_candidate` rows make a candidate, with `auto_rule` beneath them, in the
   `order.auto_release` order. It asks your Reviewer on the issue, which starts the Reviewer's run. Your Reviewer is
   the role [`release_by`](../workspace-management/people-and-rights.md#release-by) in `people.yml` names, or any role that may review without it.
3. The Reviewer answers in a new comment, with `reviewed: agree` or `reviewed: object: <reason>` on the first line.
4. `agree` releases the request. The ledger records the release as the Reviewer's, with its classes, and the issue
   gets one note that mentions nobody.
5. An objection, or no answer within `review_timeout_min`, asks the people who may say `release`. Their `release`
   starts the request, and `hold` keeps it where it is. The request is never proposed again.

The first answer after the proposal counts, when it came in time and its comment was not edited since. A request the
rows never make a candidate, such as one not filed ready or one a person holds, waits for a person's `release`. Each
person who may give it sees it under "Waiting for a release" in the agents' `inbox` tool, until a proposal or a release
ask takes it up. Where people.yml [`ask_to`](../workspace-management/people-and-rights.md#ask-to) names `filer`, only the
person a `release` ask about it goes to sees it there, often the work's person. Everyone who holds `release` may still
say it. With `released_with_parent` in `classes.yml`, a sub-issue starts with its request.

| key | what it sets | without it |
|---|---|---|
| `delegated_release` | `true`: work in a class that starts `alone` waits for a release, from your Reviewer on a proposal or from a person | that work starts alone |
| `auto_release` | which projects and sizes the rows may propose, from your control plane's own rules: `projects` (`all` for every project but those in `exclude` or `parked`), `defects_only` (projects where it takes defects only) and `sizes` (`S` unless you say otherwise) | nothing is proposed |
| `autorelease` | your control plane's delegation word: the classes that start alone, with a slash between them (`D/E` with the default classes), lets the rows propose their work (`delegation_on`), and `off` proposes nothing | only the size rule proposes |
| `review_timeout_min` | how many minutes a proposal waits for the Reviewer | 60 |

The proposals sort by `order.auto_release`, then by `order.auto_candidates` where the first puts two level. Each is a
list of keys, first key first: `project_released_longest_ago` (the project proposed from longest ago first) and
`oldest` for `auto_release`, and `oldest` for `auto_candidates`.

Proposals need the board's writes on. While a `hold` stands on your control issue, nothing new is proposed. Each
proposal, release and ask is recorded on the ledger once.

A row can need a fact Mandately cannot read, such as who filed an issue. Then the request waits rather than starting
on a guess. `mand health` names it, so you can change the row or give the items to an agent yourself.

## Widening on evidence

Once your rows have agreed with your control plane often enough, Mandately proposes that a class starts without a
release. Set the bar under `params`:

```yaml title=".mandately/selection.yml"
params:
  widen: {compared: 20, unexplained: 0}
```

The watch counts its comparisons of your control plane's admissions, per impact class. A comparison counts when the
rows agreed or differed. One that was not compared counts for neither. When a class reaches `compared`, and no more
than `unexplained` of its differences lack an explanation, the watch opens one pull request. It sets that class's
`start` to `alone` in `.mandately/classes.yml`.

The pull request names the counts, each explained difference with who explained it, and the issues compared. It
merges on the owner's go, as every rule change does. It is the same pull request as a
[proposed change](../reviews/rules-forming.md) from repeated asks, so a rule has one open at a time. The highest class
and any class above `default` are never proposed.

A difference is explained on the ledger, beside the comparison it explains: a `selection.<table>.explained` record on
the same issue, with the reason and who gave it. Comments are never read for it. To write one, run `mand explain` where
the watch keeps its ledger, with the issue and the reason:

```bash
mand explain WX-12 "The control plane read a release from before the board kept its stamp."
```

It takes only an admission or class difference, the comparisons the widening counts. It records the issue's one
difference without an explanation, under your git `user.email` or the name `--by` gives. When the issue holds more than
one, it lists them, and `--event` names the one you explain. An agent explains with its
[`explain` tool](../agents-and-automation/mandatelys-tools.md#the-tools). Each difference is explained once: a second explanation records nothing and
says who gave the first. An issue with no such difference has nothing to explain, and the command says so.

| key | what it sets | without it |
|---|---|---|
| `widen.compared` | how many comparisons of one class's admissions open a proposal | nothing is proposed |
| `widen.unexplained` | how many of their differences may go without an explanation | 0 |

Whether these numbers open a proposal is the `widen` table's rows, read as the other rows are, with the facts
`compared_enough` and `unexplained_over`: Mandately's own rows propose once a class was compared often enough and no
more of its differences went unexplained than you allow, and yours replace them.

Closed without a merge, the rule stays as it is. The watch counts again from the close, so it takes `compared` new
comparisons to propose it again.

## Loops

A rule that wakes an agent can go wrong and wake it on every pass. Each wake starts a full run, so a loop spends your
agents' seats and finishes nothing. Before a rule wakes an agent on an issue, Mandately counts that agent's runs there.
More than 5 in 60 minutes, and the rule wakes it there no more: the breaker trips. Your agents' runs are counted, not
what the rule recorded, so a rule that failed to record its own wakes still trips it.

The trip is on the issue's record once, with the rule, the agent and when. `mand health` names it, and your team chat
hears of it once (`run.loop`, [Notices](../integrations/team-chat.md#its-settings)). A run going is not stopped. The breaker stands until a
person comments on the issue, or something else happens to it: a move, a review, a merge. The agent's own runs and
Mandately's wakes never reset it. After a reset, it trips again only on new runs.

These are rows of the `loop` table, with facts Mandately reads from your ledger: `over_line`, `tripped` and `reset`.
Mandately's own `selection.yml` holds them, and you need no file of your own. To change them, write the table into
yours:

```yaml title=".mandately/selection.yml"
loop:
  - {when: [tripped, "not reset"], then: stopped, why: "the breaker stands"}
  - {when: [over_line], then: trip, why: "started too often on one issue"}
  - {when: [], then: act, why: "the rest wakes as its rule says"}
params:
  loop: {runs: 5, window_min: 60}
```

`params.loop` sets the line: more than `runs` runs in `window_min` minutes, 5 in 60 unless you say otherwise.

To turn it off, keep only the last row. A file that holds only the `loop` table leaves your control plane's tables out:
nothing else here applies.

## Refused merges

When your forge will not merge a change whose merge check passed, the `refused` table decides whether Mandately brings
it up to date or leaves it, with the facts `own_change`, `behind` and `go_given`. Mandately's own `selection.yml` holds
its rows: an agent's change is brought up to date, and a person's own change is theirs. Read
[When a refused merge is brought up to date](landing.md#when-a-refused-merge-is-brought-up-to-date).

## Work a wake did not move

A state's [limits](../reference/rules/lifecycle.md#wake-an-agent-first) wake an agent when work sits there, and its `timeout_h` asks a
person after. Where the state's ask does not read the work, such as an item in a state that asks about requests only,
the wake would be the last word. So once the last limit that reads the work has woken its agent, and the work has not
moved for that limit's `after_min` again, a person is asked once how it goes on.

The ask is the state's own: it asks whom the state's `ask` names, else its `owner`, headed `ASK (decide)`, with the
state's `ask_replies`, or `continue`, `park` and `cancel` when it has none. It says whom the limit woke and when, or
that it woke nobody because the work was there before the limit first ran. It is asked once while the work stays. A
move out of the state closes it, and a hold of the state that stands asks nothing. The work coming back to the state
starts again: woken first, asked after.

These are rows of the `stalled` table, with facts Mandately reads from your ledger: `wake_spent` (the last limit woke
its agent, its `after_min` has passed since, and no hold of the state stands), `item` and `request` (the route intake
gave the work). A hold the limit's own `unless` names counts too: an item with a run going on it is not asked about, and
its ask comes once the run ends. So does a wait above the work: an item is not asked about while its request waits on
another issue (its `after`), is parked or on hold, has a day to come or waits on a person, since none of its items is
given out then. The same holds while the item's own `after` names its request and that request's change is not
landed, or not live for `after_kind: code`, as dispatch reads it. The ask comes once that wait ends. A request whose
wait names the item itself does not hold it. Mandately's own `selection.yml` holds them.

The woken agent answers by recording what the work waits on, in its `note`'s `waits_on`: the work's `waits_on` mark,
as the doctor's `wait` writes it. It opens with what ends the wait: an ask answered, an issue released, closed or
merged, its code live, or a day still to come. While that stands, the state's limits wait and nobody is asked. Once it
ends, the limit wakes the agent again, and a wake that still moves nothing asks a person. A wait on a person is the ask
to them: the agent asks first, and the wait names the ask's issue. So nobody is asked twice. To change them, write the table into yours:

```yaml title=".mandately/selection.yml"
stalled:
  - {when: [wake_spent, item], then: ask, why: "an item a wake did not move asks a person once"}
  - {when: [], then: wait, why: "a request has its state's own asks"}
```

To turn it off, keep only the last row. `mand health` still names work whose last limit woke its agent.

## What a filing names

Every work issue names what its kind of work needs, when it is filed and each time it is edited: its board project, its
playbook, its class, the outcome item it serves, its consent lines, and a box check of its own where its scope covers
files another issue's box check covers and that check's commands read. Mandately checks this on every event of the issue and names everything it
lacks in one comment on it. Once the work is released, it checks again on every pass of the watch until the work starts. A part can go
missing with no change to the issue, such as when another issue's box check comes to cover its files: the pass that
finds it names it. The comment waits for the first pass of the watch that reads no change to the issue. A
board may write a new issue in several steps, such as its metadata one key at a time, so a part set seconds after
the filing is read first and never named. The work waits until each part is there: a person's `release` of it is
refused naming each part, no release by delegation proposes it, no agent is given it, and nobody is asked to plan it.
A `release` refused only for parts outside its consent lines is kept, and takes effect once they are there. Whoever
filed it is told: an agent is woken on it, and a person `people.yml` names gets one ask. With
[`consent_fix`](../reference/rules/classes.md#consent-fix), a request not released yet wakes that role's agent instead, to add the parts
from its brief. One that lacks its cause wakes the agent that plans your work. An ask, a step, a closed issue, an incident's issue, an issue Mandately files for one ask and the
[control issue](../reference/words-and-levers.md#the-control-issue) are never checked, and neither is work once it is released and started:
what binds it was read at its release, so an edit after that, or a box check another issue adds later, asks nothing
more of it.

The `filing` table's rows give an issue its kind of filing, and each playbook's template says what that kind names. The
template is the issue's own playbook's, else the playbook of the work above an item, else your playbooks.yml
`default`, so a request with no playbook is checked against the default's template and named as lacking one. The
facts the rows read: `request`, `item` and `host` (what Mandately reads the issue as), `standing` (a classes.yml
`standing` row names it, or its playbook is a standing one), `released_with_parent` (an item released with its
request) and `before_rule` (it was filed before the table first ran on your ledger, and nobody edited it since). The
kinds are `request`, `item` (released with its request), `item_alone` (released on its own), `before` and `none`.

An item that its request's plan names before the request is released, as an epic's shape files them, is released with
its request too: it starts with that release, works inside the request's consent, and never waits for a `release` of
its own. Until the release, the outcome item it serves is read from its line of the plan. An item that no plan names,
filed under a request not released yet, is released on its own.

| part | what holds it |
|---|---|
| `project` | it is in a board project |
| `playbook` | its playbooks.yml `marks.playbook` metadata names one of your playbooks; the `default` an issue with none runs does not count |
| `class` | its class is read from the issue: its `impact` metadata, a label, or its first line |
| `outcome` | an item: its request's plan names the outcome item it serves. A request: its project has no outcome list, or its `serves` metadata ([`marks`](../reference/rules/playbooks.md#marks)) gives an item's number in the list, or a standing issue's key |
| `consent` | its `## Consent` lines hold each kind its class needs ([`consent`](../reference/rules/classes.md#consent)), its parents' too under `consent_with_parent`, and its own `scope:` stays inside its parents' (a sub-issue only narrows it). Where your rules name a [deputy](../workspace-management/people-and-rights.md#deputy), no `scope:` line of its own covers a path only a person answers for ([`never_deputy`](../reviews/the-owners-paths.md#never-deputy), or people.yml, classes.yml, sensitive.yml, zones.yml, routing.yml or keys.yml) and reaches past it, unless a `scope:` line of its brief, outside `## Consent`, names that path. An ask about such work never goes to the deputy, so the comment names the line and what to narrow it to. A line inside such a path, such as `ui/src/a.tsx` under `ui/*`, names it on purpose and passes. Once the work has started, this part is not checked: an edit to its description no longer changes its consent |
| `check` | its own work touches no file another issue's box check covers, or its own check holds that one. Its own work is the files its open pull requests touch, once it has one. Before that, it is the `scope:` lines of its brief, outside its `## Consent` block: an item that changes one file is asked only the checks of that file. A line with a wildcard, such as `tests/*`, counts for a file only where its description names that file in backticks, such as `tests/a.py`, outside `## Consent`; a line that names the file counts as it is. A file counts only in a folder the other check's commands name, such as `app` in `cd app && npm test` or `app/` in `npm --prefix app/ test`. A word that starts with `/` names no folder: `docker run -w /app` reads no `app/`. Where its commands name none of the folders its change touched, such as a bare `npm test`, every file counts. The text an `echo` prints names no folder. A part another issue's `verify_with` borrows reads only the files its own issue's changes touched, as the box leaves it out at a head that touches none of them ([test boxes](test-boxes.md)). So a check made only of borrowed parts is asked for the files those parts were written for, never for the other files its own change touched. A request with no `scope:` line in its brief reads its own consent's lines in the same way, never its parent's. An item's block is its request's, so an item with none in its brief has no file of its own: it is asked no check, and lacks nothing for this part. A path in [`cloud.unboxed`](../integrations/cloud-for-test-boxes.md#its-settings) asks no other issue's check, so work whose own files are all such paths, such as docs, is asked none. Its own `verify`, `fixture` or `shots` still runs. Its own check holds one when each part of that check is one of its own parts by name, as naming the issue in `verify_with` makes it, or by an equal `verify`, and its own `shots` frame each of the other's pages at each of its widths. The order and any repeats count for nothing: `/b @ 390; /a @ 390,1280` frames `/a @ 390; /b@390`. The comment names only the pages it lacks, to add to its own `shots`. A command that only contains the other's, in a chain or in subshells, does not hold it: name the issue instead. It is not asked once a change of the issue merged. Nor once its own box check passed under what it asks now: the overlap is then the other issue's to cover. The 10,800 seconds a check's parts may run is counted across all the checks asked, not per check, each part once at its `verify_timeout`. Parts with the same command count once, at the larger `verify_timeout`, as the box runs them. The issue's own parts count from the start: its `verify`, the checks its `verify_with` names, and each part a [`cloud.parts`](../integrations/cloud-for-test-boxes.md#its-settings) row runs on its own files, so a later pass never asks for a check an earlier one said would not fit. The other checks are taken in the order their box rows were opened, and each one asked adds its parts to those. A check whose parts would take them past 10,800 seconds is not asked; one whose parts are all there already adds nothing. A comment that names other parts says why it was not asked. Only the box check of a change in a repository a box readies counts ([`cloud.repos`](../integrations/cloud-for-test-boxes.md#its-settings)). A part a [`cloud.parts`](../integrations/cloud-for-test-boxes.md#its-settings) row runs on those paths by itself is one of its own already. A check with a part a [pot](../reference/rules/prices.md#pots) pays for is never asked: its own issue's change runs it, and the pot pays once |
| `cause` | no part of a request a person or an agent filed. One [`repeats`](../reference/rules/lifecycle.md#repeats) filed for a class that keeps coming back has the cause written on it ([A cause before a release](../reference/rules/lifecycle.md#a-cause-before-a-release)) |

Mandately's own `selection.yml` holds these rows and a template for each of its playbooks:

```yaml title=".mandately/selection.yml"
filing:
  - {when: [host], then: none, why: "host-session work is a session's to shape"}
  - {when: [standing], then: none, why: "standing work starts without a release, and names nothing at filing"}
  - {when: [before_rule, item, released_with_parent], then: none, why: "not checked before either"}
  - {when: [before_rule], then: before, why: "only its consent is checked, as before"}
  - {when: [item, released_with_parent], then: item, why: "it works inside its request's consent"}
  - {when: [item], then: item_alone, why: "an item released alone names its own consent"}
  - {when: [], then: request, why: "a request names everything"}
params:
  filing:
    needs:
      change:
        request: [project, playbook, class, outcome, consent, check, cause]
        item: [class, outcome, check]
        item_alone: [class, outcome, consent, check]
        before: [consent]
      epic:
        request: [project, playbook, class, outcome, consent, cause]
        item: [class, outcome, check]
        item_alone: [class, outcome, consent, check]
        before: [consent]
      measurement:
        request: [project, playbook, class, outcome, consent, cause]
        item: [class, outcome]
        item_alone: [class, outcome, consent]
        before: [consent]
      incident: {}
      rollout: {}
```

An epic's own changes come from its items, so its request names no box check, and a measurement changes no code. A
kind a template leaves out names nothing, and `none` names nothing anywhere. A template you write in your own file
replaces that playbook's whole, and each playbook you leave out keeps Mandately's. Each key under `needs` is a
playbook your playbooks.yml names. Your upgrade changes nothing for work filed before it: its consent lines are
checked as they were, with the same comment, and the same `release` is refused. Take the two `before_rule` rows out to
check every part of every open issue. To check nothing, keep only a last row that gives `none`.

## A phase's exit check

The filing is checked once for the whole issue. What each phase of its playbook produces is checked where that phase
ends, by rows of the same shape kept on the phase in playbooks.yml (`exit_check`): an epic's shape waits on a full
matrix of its breakdown, its check on a box check that passed, its ship on its check, and its follow-ups on a close
note with a watch list.
Read [When what a phase produces is its exit](../reference/rules/playbooks.md#when-what-a-phase-produces-is-its-exit). The phase's
`again` rows send work back to it, such as an epic whose description changed after its plan: read
[When work goes back to be shaped again](../reference/rules/playbooks.md#when-work-goes-back-to-be-shaped-again).

## Mandately's own tables

Your rules read Mandately's own `selection.yml` for each table your file leaves out, and all of it while your
`.mandately/` has none: `loop`, `refused`, `stalled`, `rework`, `rollup`, `widen` and `filing`, with their numbers under
`params`. `format` is the layout the file is written in, and `mand upgrade` moves it on. Write a table into your own
file to change it.

<!-- pack: selection.yml -->
