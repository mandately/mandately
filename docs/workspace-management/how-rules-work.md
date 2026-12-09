# How rules work

Your rules are your team's mandate: a few files in `.mandately/` in your repository that say who may decide what.
Mandately reads them from your main branch, and every decision it records names the version it read. A change to
one is a pull request, and the files in `.mandately/` are among the owner's paths in `sensitive.yml` `go_paths`, so
it waits for the owner's go. Where each setting's value comes from, your file, the default pack or Mandately's own
default, is on [Settings and where a value comes from](settings-and-where-a-value-comes-from.md).

<!-- figure: files | Settings, Files: every rules file, whose it is, its schema and its versions. -->

## The files

| file | what it decides | page |
|---|---|---|
| `people.yml` | who is accountable, who else may say release, go and ship, and which accounts are agents | [People and rights](people-and-rights.md) |
| `classes.yml` | the impact classes, and whose word starts work and merges its changes in each | [`classes.yml`](../reference/rules/classes.md) |
| `sensitive.yml` | the paths that always need the owner's go, whatever the class | [The owner's paths](../reviews/the-owners-paths.md) |
| `lifecycle.yml` | the states work moves through, which board status means which, and how a fix is marked | [`lifecycle.yml`](../reference/rules/lifecycle.md) |
| `connections.yml` | the board and the repositories Mandately reads, and the cloud for test boxes, with no credentials | [`connections.yml`](../reference/rules/connections.md) |
| `prices.yml` | optional: what each model's tokens cost, so an agent's run has a cost | [`prices.yml`](../reference/rules/prices.md) |
| `zones.yml` | optional: the places your agents run, and what each may hold | [Zones](../agents-and-automation/zones-and-keys.md) |
| `keys.yml` | optional: the keys your team holds, by name, when each is due to be rotated, and where the leak check looks | [`keys.yml`](../reference/rules/keys.md) |
| `schedule.yml` | optional: every job Mandately runs again and again, and how often | [The schedule](../agents-and-automation/the-schedule.md#the-jobs) |
| `selection.yml` | optional: how your own control plane picks what starts next, so the watch compares it, and starts and releases work by it | [Selection rows](../work-and-ships/who-starts-first.md) |
| `shift.yml` | optional: the services you measure, and the events agreed beforehand that make defects and risks start first until each one's exit | [The shift](../work-and-ships/the-shift.md#every-setting-in-shift-yml) |
| `ship.yml` | optional: what Mandately checks around your deploy, from the word each data plane needs to the smoke checks after it | [The ship path](../work-and-ships/ships-and-the-daily-departure.md#the-ship-path) |
| `playbooks.yml` | optional: how each piece of work gets from its goal to done, the words that end each phase, the board marks for its kind of work and its waits, and the 3 checks every plan change runs | [`playbooks.yml`](../reference/rules/playbooks.md) |
| `routing.yml` | optional: which agent takes each item, by its kind of work, lane and repository, the seat each agent's runs use, and which seat is lent to one at its usage limit | [Routing](#routing) |
| `heals.yml` | optional: what Mandately fixes by itself when the watch finds something wrong, and how many times | [`heals.yml`](../reference/rules/heals.md) |
| `roles/` | optional: the roles Mandately plays behind your board, one file each | [The role register](../agents-and-automation/roles/index.md) |

## Change a rule

Edit the file and open a pull request. The rules are among the owner's paths, so the change waits for the owner's go.
Once it merges, the watch uses the new rules from its next pass.

If a file has a mistake, Mandately names the file and the path to the key, such as `lifecycle.yml:
cracks.after_min`. Fix it by pull request, then run the command again.

## How a file is checked

Each file has one definition of its keys: which keys it takes, what each holds and which values it allows. The
page's form for the file is drawn from it, and Mandately checks the file against it every time it reads your rules.
What one file cannot say on its own is checked after that, such as a right in `classes.yml` that `people.yml` names.

- A key with nothing after it (`retention:`) counts as left out, so its default applies. One key differs:
  `signature:` with nothing after it signs nothing, as `''` does. A key the block does not know is kept, and a block
  that takes only the keys it names refuses it. So a comma without quotes in a row, as in `why: the rest, as it says`,
  is a mistake: YAML reads ` as it says` as a key of its own, and the row would lose the rest of its `why`. Put the
  text in quotes.
- A named entry with nothing after it, such as a wake (`failed:`), is that entry with no settings. If it needs one, the
  mistake names the setting. A named entry that holds a value, such as an alias (`zz:`) or a word of your own
  (`expedite:`), is a mistake with nothing after it.
- An entry of a list with nothing after it (`- ` alone) is a mistake.
- A path counts the entries of a list from 0, so `limits[0]` is a state's first limit.
- A name is text. A key or a value that YAML reads as a number, a date or true or false, such as `2026:`, `yes:` or a
  label `2026-01-01`, is a mistake: put it in quotes. YAML reads `yes`, `true` and `on` as true, and `no`, `false` and
  `off` as false. A setting that takes a date, such as a key's `rotated`, takes it as you wrote it.
- A value with a set form must match it to its last character, so a line break after it is a mistake.
- A key the definition does not name stays as you wrote it, unless its block takes only the keys it names. Then the
  mistake names the key.
- On your stack's page, a change that sets a key no loader reads yet is refused, since it would change nothing. The page
  names the file and the key, as `No loader reads <file> <key> yet`, and nothing opens.

## What a rule decides

For each event, your rules give one of four verdicts:

| verdict | when |
|---|---|
| proceed | the rules let it happen without a person's word |
| ask | it needs a person's word: a release to start, or a go to merge |
| refuse | someone said a word they do not hold the right to say |
| record | there is nothing to decide, so it is only recorded |

In the watch week, Mandately records each verdict beside what your team did, and changes nothing.

Three checks also run on every plan change and on each pass of the watch. When one fails, it records an ask of its own,
with the rule `checks.serves_outcome`, `checks.live_path` or `checks.build_waits_on_building`. A person's answer about
an outcome list is recorded with `outcomes.agreed`. Read
[Three checks on every plan change](../reference/rules/playbooks.md#three-checks-on-every-plan-change).

## The words people use

This part is on its own page now: read [Words and levers](../reference/words-and-levers.md#the-words-people-use).

## Starting points

`mand init` starts your rules from the default pack, and you change it from there.

## Selection rows

`selection.yml` writes down which released work starts first, how many requests are in progress at once and why a
request waits, as rows. Every table and setting is on [Who starts first](../work-and-ships/who-starts-first.md).

## Routing

Your plan names a role for each item, and that role's agent takes it. `routing.yml` lets the item itself choose the
agent instead: its kind of work, its lane or its repository. The file is optional. Without one, every item goes to its
role's agent. `format` is the layout the file is written in, and `mand upgrade` moves it on.

```yaml title=".mandately/routing.yml"
lane:
  metadata: lane
  titles: {"shape:": planner}
routes:
  - {when: [lane is runner], then: Runner, why: mechanical work}
  - {when: [kind is defect], then: Lander, why: a defect needs judgement}
  - {when: [repository is acme/app, role is Builder], then: Mobile, why: the app's builds}
  - {when: ["lane in [stack, human]"], then: none, why: never an agent's}
seats:
  build: [Lander, Runner]
  ops: [Reviewer]
other_seat: lead
no_seat: [Scout]
lend:
  - {from: ops, to: lead}
```

Each row under `routes` is read as the [selection rows](../work-and-ships/who-starts-first.md) are: `when` lists at least one fact, `then`
names the agent and `why` says why. The first row whose facts all hold for an item decides. A fact is what it reads,
then `is <value>` or `in [a, b]`, compared in any case as a [metadata term](../work-and-ships/who-starts-first.md#reading-an-issue-s-metadata) is, each
optionally with `not` first:

| fact | what it reads |
|---|---|
| `role` | the role your plan names the item for |
| `kind` | its kind of work, as your board marks it: read [`playbooks.yml`](../reference/rules/playbooks.md) |
| `lane` | the lane your board marks it with, in the metadata key under `lane.metadata`, by default `lane`. A title that starts with a text under `lane.titles` puts the item on that lane, whatever the key says |
| `repository` | a repository the `scope:` lines of its consent name, by its short name or as owner/name |

A file written before rules format 4 named a fact and its value, or a list of them, beside `agent`, such as
`{lane: [stack, human], agent: none}`. It reads as before, and `mand upgrade --apply` writes it as a row,
`{when: ["lane in [stack, human]"], then: none, why: lane stack or human}`. The agent a row names acts as a role in your register that may build or plan. The item goes to that agent, within that
role's capacity. With `none`, no agent takes the item, and the watch names it on each pass so you can give it to
someone. An item that no row matches goes to its role's agent.

A seat is the subscription an agent's runs use, by its name, such as `build`. Each run on the ledger names its seat, so
a usage limit or a cost can be read per seat. A seat is only a name: the file never holds a token or a key.

An agent's seat is the one under `seats` that lists it. An agent that no seat lists takes `other_seat`, and an agent
under `no_seat` takes none. Without `other_seat`, an agent that no seat lists takes none too.

### Usage limits and lending a seat

A run can stop because its seat hit its usage limit: "You've hit your session limit · resets 3pm (UTC)". The watch
records it, and the seat sits out the limit until that reset, plus 2 minutes. If the reset cannot be read, the seat
waits 5 hours. Meanwhile no new item goes to an agent on that seat, and no reaction wakes one: a row's wake waits
for the first pass after the reset, since a run woken on that seat would stop at once. A row with `within_h` still
wakes, so its window never closes on a wake not made: the run it starts stops, and runs again after the reset. Items
already given stay with their agents.

Once the seat is free again, each run the limit stopped runs again, once. It does not run again when its issue has
closed, when its agent ran on that issue since, or when its reset passed more than a day ago. While a `hold`, `stop` or
`pause` stands on your control issue it waits, and runs once that is lifted; under a `pause`, expedite work runs. A
limit on one model
("You've reached your Fable limit") holds no seat: its run runs again at its own reset. `mand health` lists each seat
at its limit, with the runs that wait. A stopped run is deferred work, so it is not counted as a failed run.

A row under `lend` lends one seat to another while that seat sits out its limit. `from` is the seat lent and `to` the
seat whose agents it runs. Both are seats the file names. The seat is lent when:

- the `to` seat's limit resets within `max_hours`, 5 without it, so a weekly limit is never lent
- the `from` seat is idle: no run on it is going
- the `from` seat is at no limit of its own, and lent to no other seat

The rows are tried in order. While a seat is lent, the borrowed agents get items again, and their stopped runs run
again. Their new runs name the lender's seat, so a limit they hit holds the lender's own agents too. At the borrower's
reset, the agents go back. If you remove the row, they go back on the next pass, and their own limit holds until
its reset.

Your rules never hold a seat's token. Mandately reads it on the server that runs your watch, and your board's
connection sets it in each agent's environment. A board that cannot change an agent's environment lends nothing, and
each pass of the watch says so.

On Multica, an agent's seat is the Claude Code token in its environment, `CLAUDE_CODE_OAUTH_TOKEN`. A move takes the
agents this file puts on the seat, by their names on the board or the names your aliases give them. To let the watch
move them:

1. Save each seat's token in a file named after the seat, such as `ops.token`, on the server that runs your watch.
2. Name the files in `MANDATELY_SEAT_TOKENS` in `~/.config/mandately/env`. Separate several files with `:`.
3. Run `mand up` again. If it names a `setfacl` command, run it: your stack can then read the file, and nobody else.

The watch's Multica sign-in needs to be an owner or admin of the workspace, or the agents' owner: Multica lets nobody
else change an agent's environment. A move keeps every other variable as it is. The agents of `other_seat` run on
their runtime's own sign-in, so a move back to that seat takes the token away, unless a file holds one for it.

If the file has a mistake, Mandately names the file and the key. A row that names an agent or a role your register
lacks is a mistake too.

## The shift

`shift.yml` names the services you measure and the events that make defects and risks start first. Every trigger and
setting is on [The shift](../work-and-ships/the-shift.md#every-setting-in-shift-yml).

## The ship path

`ship.yml` says what Mandately checks around each deploy a person's `ship` starts: the planes, the preflight, the
release candidate, the deploy's run and the smoke checks. Every setting is on
[Ships and the daily departure](../work-and-ships/ships-and-the-daily-departure.md#the-ship-path).

## The schedule

`schedule.yml`, its jobs and its limits, is on [The schedule](../agents-and-automation/the-schedule.md#the-jobs).

## Numbers from your ledger

How `mand defaults` reads the numbers your rules need is on
[The schedule](../agents-and-automation/the-schedule.md#numbers-from-your-ledger).
