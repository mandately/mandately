# playbooks.yml

`playbooks.yml` says how each piece of work gets from its goal to done. It names your playbooks: each one's phases,
what each phase produces, and the words that end it. The file is optional. Without one, Mandately uses the default
below, and a file of your own replaces it whole.

A playbook fixes the phases and their exits, never the order of the tasks inside them. How a large item splits is
your agents' plan.

## Change it in the app

Flows > Issues holds the playbooks, their phases, the board's marks and the checks, and Flows > Projects the
projects' stages.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Kind of work and playbook

Every item has a kind of work: feature, defect, risk or debt. The 4 come from the Flow Framework, and they are
Mandately's own: a pack names them and never adds or removes one.

| kind of work | what it is |
|---|---|
| feature | new value for your users, and the questions that decide it |
| defect | something that should work and does not |
| risk | security, privacy and compliance: patches, audits, the evidence a standard asks for |
| debt | upkeep that makes later work cheaper: upgrades, refactors, retired code |

Kind and playbook are set apart, when the item is shaped. A small feature runs the change playbook and is still a
feature. A defect found in production runs the incident playbook, and its fix runs the change playbook.

Mandately reads both from your board: the kind of work from the issue's metadata key `kind`, and the playbook from
`playbook`, unless `marks` names other keys. It records them on the item's row in the ledger from the first event that
carries them.

An item with no playbook runs the file's [`default`](#default), so every phase counts it. Nothing is written on your
board or on the item's row. A playbook that is set always wins.

### The playbook once called `feature`

The epic playbook was called `feature` until 9 November 2026. The name clashed with the kind of work `feature`, which
keeps its name. Mandately reads the old name as `epic` in 4 places:

- the playbook's key in `playbooks`
- a stage's `feature.<phase>` in its `turns_on`
- the `feature` line in `zoom.rework`
- the `playbook` mark on an issue, and a playbook already on a ledger row

A rule file that still says `feature` works as before, so nothing needs to change to keep the watch running. Run
[`mand upgrade`](../../workspace-management/upgrades.md) to see the note and `mand upgrade --apply` to rewrite the file, comments kept. A file
that holds both names is refused, and the mistake names the key. The row in the ledger gets no line of its own: the
playbook did not change, only its name.

### How a re-type shows

When a later event carries a different kind of work, the ledger gets a line of its own beside the event's, with the
rule `kinds.retyped` and the reason "Re-typed from defect to feature." A different playbook gets `playbooks.changed`.
Each is dated with the event that carried the change, which may come after the edit itself.

Your board does not record who changes an issue's metadata, so Mandately records the line as its own and says the board
did not record who. It never counts as a person's touch. A kind set for the first time after filing is kept on the row
with no line of its own.

A value outside the 4, such as `chore`, is kept as written and read as not typed. So is an item with no kind, and a
playbook your file does not name. An item with no playbook is not typed only when your file has no `default`.

## Settings

### `format`

The layout the file is written in. `mand upgrade` moves it on.

### `marks`

The board metadata keys Mandately reads from each item. Each one is optional and defaults to the key shown.

| mark | default | what it holds |
|---|---|---|
| `kind` | `kind` | the item's kind of work |
| `playbook` | `playbook` | the item's playbook |
| `serves` | `serves` | the outcome item a request serves: its number in its project's outcome list, or a standing issue's key. Read [What a filing names](../../work-and-ships/who-starts-first.md#what-a-filing-names) |
| `due` | `due` | its due date when the board's own due date is empty: the `class` fact `due_date` and the admission order read it |
| `after` | `after` | the issues the item waits on. Each one owns the wait. A day here waits on nothing. Read [When the issues it comes after close](#when-the-issues-it-comes-after-close) |
| `waits_on` | `waiting_on` | what it waits on, opening with what ends it: an ask answered, an issue released, closed or merged, its code live, or a day or a time, such as `answered WX-9: Ann's pick` or `2026-11-19`. Words on the board are written so on the next pass where they name what ends the wait (`WX-7's merge`); the rest hold nothing. Read [`waits`](lifecycle.md#waits) |
| `parked` | `parked` | why it is parked |
| `until` | `start_date` | the day the item may start. It dates a park, or a wait with nothing else to wait on |
| `more_lands` | `more_lands` | another change of the item lands later, so its first merge does not close it: `true`, its land branch (`land/wx-12`), or that branch after the repository it lands in (`wexby/api:land/wx-12`). Read [`more_lands`](lifecycle.md#more-lands) |
| `land_after` | `land_after` | the day before which its change does not merge, written `YYYY-MM-DD`. Any other mark holds the merge until it is written as a day. Read [`waits`](lifecycle.md#waits) |
| `after_kind` | `after_kind` | what the item waits for of the issues its `after` names: `code` for their code, live where it runs, else their close. A [`waits`](lifecycle.md#waits) row reads it as `mark.after_kind is code`, beside `after_live` |
| `public_pr` | `public_pr` | the outside pull request the item tries against main, such as `owner/repo#12`. Its change lands as a draft, and a [`waits`](lifecycle.md#waits) `merge` row keeps its merge check pending, "Trial". Read [A trial of an outside change](../../reviews/how-a-change-merges.md#a-trial-of-an-outside-change) |
| `zoom` | `zoom` | a request's zoom when its project has no outcome list: a class, such as `C`, or phases, such as `plan` |
| `type` | `type` | `product` or `harness`: which share of `wip` a request takes under selection.yml's `split`. It wins over `harness_projects`. Read [Starting work by the rows](../../work-and-ships/who-starts-first.md#starting-work-by-the-rows) |
| `released_at` | `released_at` | when another system released the item. The admission order's `released_at` and its release state read it before Mandately's own record |
| `held_at` | `held_at` | when another system held the item. Its release state reads it with `released_at`, and the later one wins |
| `release_pos` | `release_pos` | its place in another system's release order, a whole number, for the admission order's `release_pos` |
| `signature` | `signature` | a fault signature. Two issues that read alike are two pieces of work when theirs differ. Read [Likely duplicates](../../intake/likely-duplicates.md) |
| `severity` | `severity` | the severity of an incident a person filed on the board, which Incidents orders them by |

Two more marks say what an item is, by a metadata key and the value, or values, it holds. Each is read as a
[metadata term](../../work-and-ships/who-starts-first.md#reading-an-issue-s-metadata) is (`ledger_kind: ship` as `metadata.ledger_kind in [ship]`):

- `ship`: what marks a ship. The default is `{playbook: rollout}`.
- `host`: what marks an item only a person or one machine can do, which builds nothing. The default marks none.

```yaml
marks:
  ship: {ledger_kind: ship}
  host: {ledger_kind: [host, step]}
```

### `default`

Optional: the playbook of an item that has none, such as `default: change`. Both packs set it. Work filed before anyone
set a playbook then runs it, so Flows counts it from day one. Mandately reads the playbook wherever an item's playbook is
read, for past and new work alike: phases, appetite, checks, the issue page and the reports. It writes nothing to your
board and nothing to a row in the ledger.

A playbook that is set always wins, and so does one your file does not name, which reads as not typed. The name must be
one of your playbooks, or the file is refused and the mistake names the key. Without `default`, an item with no playbook
stays without one, and Flows counts it apart.

### `checks`

Optional: the rows of the 3 checks every plan change runs. They say which check asks on an issue where 2 find something.
Without `checks`, they are these, as in the default pack:

```yaml
checks:
  - {when: [not serves_outcome], then: ask_serves, why: every item serves the outcome}
  - {when: [not build_waits_on_building], then: ask_builds, why: building waits only on building}
  - {when: [not live_path], then: ask_live, why: every outcome item has a live path}
  - {when: [], then: none, why: nothing is asked where every check passes}
```

They are read on each issue a check finds something on, as the [selection rows](../../work-and-ships/who-starts-first.md) are: the
first row that holds decides. A fact such as `not live_path` holds when that check found something on the issue. A
row's `then` is the check that asks there, `ask_serves`, `ask_live` or `ask_builds`, or `none`. You choose the order of
the 3 checks' rows and their `why`. Each check keeps its one row, and the last row catches all and
asks nothing. A file written before the rows lists the names instead, `[serves_outcome, live_path,
build_waits_on_building]`. It reads as the rows above.

### `kinds`

Optional: the 4 kinds of work, `[feature, defect, risk, debt]`. When the file lists them, it lists all 4 and no other.

### `playbooks`

Each playbook by its name, one word in lower case, such as `change`. A playbook takes:

- `when`: one line, when an item runs it.
- `standing`: `true` for work that starts without a release, such as an incident. The default is `false`.
- `done`: optional, its definition of done: the columns of a matrix every project starts from, one word each, such as
  `[tests, docs, check, watch]`. Read [The matrix of a breakdown](#the-matrix-of-a-breakdown).
- `phases`: its phases, in order.

Each phase takes:

- `name`: one word in lower case, such as `build`, different from the playbook's other phases.
- `produces`: what the phase leaves behind, such as `[a pull request, a summary]`.
- `appetite`: optional, how many agent runs the phase may take before a person is asked, a whole number of 1 or more.
- `exit`: optional, the words that end the phase, such as `[ok, changes]`. Without it, the phase ends on its result.
- `who`: who says the exit words, by impact class. It is needed when the phase has an `exit`.
- `optional`: what turns the phase on, such as "a surface people see". Without it, the phase always runs.
- `exit_check`: optional, rows that say whether what the phase produces is on the record. Read
  [When what a phase produces is its exit](#when-what-a-phase-produces-is-its-exit).
- `again`: optional, rows that say whether work that ended the phase goes back to it. Read
  [When work goes back to be shaped again](#when-work-goes-back-to-be-shaped-again).

`who` maps a class from `classes.yml` to `alone`, a right from `people.yml` or a role from your register. `*` stands
for every class you do not name, and one name alone means every class:

```yaml
who: {"*": release, D: alone, E: alone}
```

A person's word, `release`, `go` or `ship`, is never a role's: an agent's word never counts as a person's. Write a word
such as `on` or `off` in quotes, as `"on"`, because YAML reads it as true or false.

The appetite numbers in the default, 3 runs to plan and 12 to build, are placeholders. `mand defaults` reads each
playbook's runs per item from your ledger and proposes yours: read
[Numbers from your ledger](../../agents-and-automation/the-schedule.md#numbers-from-your-ledger).

#### When a request uses its appetite

The watch holds a request that passed a phase's appetite, and asks the people who hold `release`. Read
[When a request uses its appetite](../../planning/appetite-and-zoom.md#when-a-request-uses-its-appetite).

### `zoom`

Optional: when a unit's items on a sensitive path count as a higher class, and when rework brings you in. Read
[Zoom and exceptions](#zoom-and-exceptions).

- `sensitive_d`: how many items of a unit in a class with [`sensitive_reads_as`](classes.md#classes) in `classes.yml`,
  each with a change merged on a path in `sensitive.yml`, make the unit read as that class. With the default classes,
  that many class D items make it read as class C.
- `rework`: a `window` of closed items, and a share for each playbook you name. You are asked when more than that share
  of the playbook's last `window` closed items had rework. Your answer stands for the playbook: when rework dips under
  the line and passes it again, you are asked again only if more of those items had rework than when you answered.
  Only work counts: a playbook's requests and the items planned under them. An item without a playbook of its own
  counts under its request's. An ask, a step and host-session work count under no playbook. A request Mandately opens
  again because its finding came back has no rework from that; a reopen by a person or an agent counts.

```yaml
zoom:
  sensitive_d: 3
  rework: {window: 20, change: 0.28, epic: 0.34}
```

The decisions over these numbers are rows of your `selection.yml`, `rework` (fact `over_line`) and `rollup` (fact
`sensitive_over`), read as the [selection rows](../../work-and-ships/who-starts-first.md) are; Mandately's own rows ask past the line
and roll a unit up at `sensitive_d`, and yours replace them. Without `zoom`, no unit counts its items on a sensitive
path, and rework asks nothing. Set the numbers from your first measured
month.

### `projects`

A project's stages, in `stages`: a path, in order, from the first to the last. Each stage has up to 6 keys:

| key | what it holds |
|---|---|
| `name` | one word in lower case letters, such as `business_as_usual`. A project's block writes it in words: business as usual |
| `exit` | the words that move a project on to the next stage, such as `[live]`. The last stage has none: a project ends there |
| `who` | who says them, by impact class, as a phase's `who`: `alone`, `owner`, a right in `people.yml` or a role. `*` is every other class |
| `turns_on` | the optional phases the stage turns on in every piece of work of a project at it |
| `stay` | optional: how many whole days a project may stay at the stage before it asks, such as `21`. The last stage has none |
| `milestones` | optional: the milestones the stage offers a project, each a `name` and a `done_when`, such as `{name: First customers, done_when: three teams use it for a week}`. Add a milestone on Projects offers each one ([milestones](../../planning/stages-and-milestones.md#milestones)) |

```yaml
projects:
  stages:
    - name: new_development
      exit: [live]
      who: {"*": owner}
      turns_on: []
    - name: business_as_usual
      exit: [retire]
      who: {"*": owner}
      turns_on: [check, switch_on]
    - name: retire
      turns_on: []
```

The default's 3 stages, and what each means for the product:

| stage | what done means |
|---|---|
| `new_development` | the product is live, with every item on its outcome list true |
| `business_as_usual` | the product keeps working and grows: every addition comes in as a feature request |
| `retire` | users moved off, data kept or deleted as your rules say, the service switched off |

Name your own stages, as many as your projects move through. A stage names a phase by its name, in every playbook that
has it, such as `check`. To name one playbook's phase only, write the playbook first, as `epic.switch_on`. A phase's own
condition still turns it on in any stage. Without `projects`, the path is the default's 3 stages, turning nothing on.

`who` is read at the project's class: the highest class of its open requests, or of all its requests once none is
open. A project with no request reads at your highest class. A stage before the last with no `exit` is a dead end, and
so is a stage your file does not name: [`mand health`](../../getting-started/on-a-multica-you-run.md#see-what-needs-you) names each project at one. Read
[How a project moves](../../planning/stages-and-milestones.md#how-a-project-moves).

`stay` counts from the project's start, or its last move. Once a project has been at a stage longer, the watch asks
once, on an issue it files for it, whoever the stage's `who` names for the project's class (the owner, where that is
`alone` or a role). Their exit word on the [Projects screen](../../planning/projects-and-outcome-lists.md#the-projects-screen) moves the project on. `go` keeps it
where it is. It is on the ledger as `projects.stay`, in the watch week too. It never asks twice about one stage: it
asks again only after the project moves on and stays too long at the next one, and the earlier ask, if unanswered,
then closes. A stage without `stay` never asks. The default leaves it out: set it from how long your projects take.

A file from before 10 November 2026 names the phases each stage turns on in a `stages` mapping of the default's 3
stages. It works as before: Mandately reads it as `projects`, each stage with the default's exit word, `live` or
`retire`, and the owner's word. Run [`mand upgrade`](../../workspace-management/upgrades.md) to see the note and `mand upgrade --apply` to write
it as `projects`, the comments above it kept. A file with both is refused.

### `mix`

What you intend the mix of work to be. It takes one key, `intent`: for each kind of work, the share of agents' run
cost you intend it to have, in percent. A kind you leave out has no intent. The shares add up to 100 at most.

```yaml
mix:
  intent: {feature: 60}
```

The report shows your intent beside the mix it measures, by run cost, in each project. Read
[Mix by run cost](../../insights/how-reports-are-derived.md#mix-by-run-cost). The intent is yours, stated, not measured, and it limits nothing:
agents still start any kind of work your rules allow. Without `mix`, the report says "Intent: not set."

## Which phase an item is in

Mandately reads which phase each item is in from what the ledger records. Nobody marks it. An item runs its own
playbook, or the playbook of the nearest issue above it. Its phases are the playbook's, in order. An optional phase
counts only when the stage of the item's project turns it on (`stages`, above). The others are off.

A phase ends on the first of these:

- one of its exit words, `release`, `go` or `ship`, said on the item after the phase before it ended. A word an earlier
  phase also ends on, such as `release` again for `follow_ups`, counts once every phase before it has ended. The first
  phase also ends when the item starts, or on a `release` above it that covers it
  ([impact classes](classes.md));
- any other exit word of the phase, such as `ok`, `on`, `stay_off`, `park`, `drop`, `adopt`, `stay` or `stop`: an
  answer. Say it alone on the first line of a comment on the item, as you say `go` (`stay off` with a space counts
  too). It counts for the first phase that has the word and has not ended on its own word or result, and only from
  whoever the phase's `who` names for the item's class: anyone for `alone`, the owner or a holder of the right, or an
  agent for a role of your register. `changes` sends a phase back: it is recorded and counted, and ends nothing;
- its result, for the phases named here:
  - `plan`: the plan that made the item, or the first start of an issue under it;
  - `build`: a pull request that names the item, or every issue under it closed, one of them done;
  - `review`: a review that passes on that pull request;
  - `merge`: that pull request merged;
  - `ship`: a deploy that shipped its merged change; for an item with issues under it, once it ships whole (below);
  - `measure`, `diagnose`: an agent's run on the item that finished well; `read`: another one after `measure` ended;
  - `alert`: the [incident](lifecycle.md#incidents) filed as the item opened; `close`: it resolved or closed;
  - `act`: every person's step on the item closed, one of them done;
  - `fix`: a pull request that names the item merged, or an issue under it closed done;
  - `collect`: the first issue filed under it, or the first train that carries it; `pin`: that train;
  - `verify`: a box check that passed on a change of it or of an issue under it; `live_check`: the train shipped.

An item with issues under it, such as an epic, ends its ship only once it ships whole. Every issue under it is
closed, and the `ship` came after the last one closed. A deploy ends it once every merged change of it and of them has
shipped. A `ship all` on a train reaches each request whose merged change rides it, an epic's own change too. That
change ships, and the epic stays in its build or ship phase until it ships whole. An issue under it whose `after` names
it comes after its ship, so it holds nothing.

An incident's issue counts for the `incident` playbook when it carries the playbook's mark, such as the alerts
connection's `metadata: {playbook: incident}`.

A phase that ended ends every phase before it, so a design or a check nobody answered ends when the phase after it
does. An item closed done has ended every phase. Its phase now is the first that has not ended. An item closed another
way is in none.

### When what a phase produces is its exit

A phase's `exit_check` rows say whether what it produces is on the record. They are read as the
[selection rows](../../work-and-ships/who-starts-first.md) are: each row has `when`, the facts that must all hold, each as the fact or as `not`
and the fact, `then`, its verdict, and `why`. The first row whose facts all hold decides, and the last row has no facts,
so it catches all.

- `end`: the phase ends as above.
- `wait`: its exit word is refused, and the refusal on the item says the row's `why` and what is missing; its result
  ends nothing yet; a close of the item waits, as [lifecycle.yml](lifecycle.md) `landing.holds` `exit_check` says,
  naming what the phase lacks; and a release by delegation waits too. Nobody's status is moved back.

The facts:

| Fact | Holds when |
|---|---|
| `before_rule` | the phase began before these rows first ran on your ledger: work already under way ends as before |
| `filed` | its filing lacks no part ([what a filing names](../../work-and-ships/who-starts-first.md#what-a-filing-names)) |
| `matrix_named` | its project's `## Outcomes` block lists an `inventory:`, and its matrix has a column |
| `matrix_full` | its matrix fills every cell of its rows, as [the matrix of a breakdown](#the-matrix-of-a-breakdown) says |
| `matrix_cells_full` | the same as `matrix_full`, except for an issue under it that no cell names: Mandately asks about that issue on the issue itself |
| `box_passed` | a box check passed on a change of the item, or of an issue under it |
| `box_asked` | the item, or an issue under it, asks a box check: `verify` or `shots` in its metadata, or `verify_with` naming an issue whose own check has a `verify`. A `fixture` alone asks none, nor a `verify_with` that names no issue with a check |
| `items_shipped` | it has no change of its own, and each item under it that its ship waits on is closed, with every change of the done ones merged and shipped. An item with no change needs no ship |
| `watch_listed` | a comment on it, since the phase began, holds a `## Watch` block: one line for each thing to watch after it closes, or `none:` and why |
| `ended_<phase>` | that phase, one before this one in the same playbook, has ended, or is off for the item, such as `ended_check`. Naming a phase that is not before it is a mistake, named with the playbook, the phase and the row |
| `planned` | its plan is filed |
| `body_changed` | its description changed after its plan and after the phase last ended, its first line kept: an edit to its body, not to the routing line a session rewrites |
| `matrix_moved` | the rows of its outcome item or the columns of its matrix changed since the phase last ended |

A phase that ends on its result ends from the pass on which its rows first say `end`, with one line on the item's
record; while they say `wait`, one line says what is missing. So does a first phase that a `release` above the item
covers, as one release of a request covers its child epics ([impact classes](classes.md) `released_with_parent`), or
that the item's start would end: each child's shape ends on that release once its own rows say `end`, on that pass or a
later one, with no `release` of its own, and none of its items is given to an agent before. Children picked up in
order wait on their `after`: each one's items go out once the one before it closes. The rows bind the item that runs the playbook as its own:
an epic's items run the epic's phases and meet none of its rows. A phase without rows ends as before.

The default `epic` has four:

```yaml
- name: shape
  exit_check:
    - {when: [before_rule], then: end, why: "It began before these rows first ran, so it ends as before"}
    - {when: ["not filed"], then: wait, why: "Its filing names every part its template asks for"}
    - {when: [matrix_named, "not matrix_full"], then: wait,
       why: "Its breakdown is a full matrix: every cell an item's key, or n/a with a reason"}
    - {when: [], then: end, why: "Its outcome items, its consent and its breakdown are on the record"}
```

Its `check` waits on `box_passed`, the live proof on the release candidate, when the epic or an item under it asks a box
check (`box_asked`). When nothing asks one, the owner's `ok` on its renders ends it. Either way the check ends on the
owner's `ok`: its rows only say whether that word is taken. Its `ship` waits on `ended_check`, so a held check holds the
ship, and a check that is off lets it through. An epic with no change of its own whose items each shipped
(`items_shipped`) has no release candidate left to check, so its ship ends with its items. Its `follow_ups` waits on
`watch_listed`, the close note with its watch list. A word is read against the rows of the phase it would end, so a `ship` said while the check is open is
refused, naming the check. Take a phase's rows out to turn its check off.

### When work goes back to be shaped again

A phase's `again` rows are read on every pass once it has ended, as `exit_check` rows are, with the same facts. `again`
sends the work back to the phase, `stay` leaves it:

- one line on the item's record says why, and from then the phase is the one it is in: what ended it and every phase
  after it count only from then;
- it is held, as an [appetite](#when-a-request-uses-its-appetite) holds: nothing more of it is given to an agent;
- the agent of the role that plans is woken on it once, to shape it again;
- once it is shaped again, by a new plan, matrix or draft, or a run of that agent that finished, and the phase's
  `exit_check` says `end`, the people who hold `release` are asked once. Their `release` lifts the hold and ends the
  phase again, its rows read as for any exit word; `hold` keeps it held.

The default epic's shape sends its work back when its description changed after its plan, when a cell of its matrix is
blank or lost its item, or when its project's inventory or definition of done changed after it was shaped:

```yaml
again:
  - {when: [before_rule], then: stay, why: "It began before these rows first ran"}
  - {when: [planned, body_changed], then: again, why: "Its description changed after its plan"}
  - {when: [planned, matrix_named, "not matrix_cells_full"], then: again,
     why: "A cell of its matrix is blank or lost its item"}
  - {when: [planned, matrix_moved], then: again,
     why: "Its project's inventory or definition of done changed after it was shaped"}
  - {when: [], then: stay, why: "Its plan stands"}
```

An issue filed under the epic after its plan, with no cell, sends nothing back: its `again` rows read
`matrix_cells_full`, not `matrix_full`. The people who hold `release` are asked about that issue, on the issue itself, as
[every item serves the outcome](#every-item-serves-the-outcome) says. A cell whose item closed other than done still
sends the epic back.

Flows · Issues counts each send-back as the phase sent back.

### The matrix of a breakdown

An epic's breakdown is a matrix, so it covers all of its scope and nothing outside it. Its rows come from an inventory
the project names, never from an agent's idea of the work; its columns are the definition of done; every cell holds the
key of the item that does it, or `n/a:` and why no item does.

The project's `## Outcomes` block lists the inventory, each line naming the outcome item it serves and the file and
heading it was copied from, so a script beside your project can read the source again and name a row the copy missed.
The columns are the playbook's `done`, then the block's own under `done:`, less those it drops under `dropped:`, each
with why:

```markdown
inventory:
- screen Overview, serves 1, from ui.md#overview
- rule file classes.yml, serves 2, from rules.md#classes
done:
- states: normal, empty, error and first run
dropped:
- watch: n/a, nothing runs after it ships
```

The rows of an item are the inventory lines of the outcome item it serves. The Planner maps them with Mandately's
`plan` tool (`matrix`), one comment on the item, and in a phase whose rows read the matrix, an epic's shape, it files
the items before the release, which they wait for. Each starts with that release, inside the epic's consent: none
needs a `release` of its own, and none shows in your Inbox as one. The matrix is read again on every pass. It is not
full while an inventory line names no outcome item or no source (`, from <file>#<heading>`), a drop has no why, a cell is blank or
names an issue that closed other than done, a row is no longer in the inventory, an issue under the item is in no
cell and its filing names none, or a column is missing. When a playbook's `done` gains a column, or the block adds one, each open matrix without it
gets one note naming it, once for each set of columns.

An item filed once the matrix is on the epic names the cell it fills: the `plan` tool's `cell`, an inventory line of
the epic's outcome item and a column. Mandately keeps it on the item, so that cell names it with no new matrix comment.

The Projects page shows each outcome item's phases this way, and the report's appetite line counts each agent run to
`plan` or `build` by the same reading ([Phases past their appetite](../../insights/how-reports-are-derived.md#phases-past-their-appetite)). Flows ·
Issues reads each phase's last 14 days the same way ([By playbook phase](../../insights/how-reports-are-derived.md#by-playbook-phase)).

When a person gives the same answer at the same phase on 3 items of one class, Mandately proposes that class's `who` on
that phase's line as `alone`, as a pull request: the phase then moves on with no word. A `go` and a `ship` are counted
by their asks instead, as [impact classes](classes.md) say.

## Projects on your board

A project's stage and outcome list are written in its description on your board, under `## Outcomes`, and so are its
milestones, under `milestone:`, each `<name>: <request>, <request>; done when <test>`. Read
[Projects and outcome lists](../../planning/projects-and-outcome-lists.md) and, for how a project moves from stage to
stage and how a milestone is reached, [Stages and milestones](../../planning/stages-and-milestones.md).

### How a project moves

A project moves to its next stage only on a person's exit word, said on the Projects screen. Read
[How a project moves](../../planning/stages-and-milestones.md#how-a-project-moves).

## Three checks on every plan change

Each time an agent's plan changes, Mandately runs 3 checks on it. It runs them again on each pass of the watch, because
a wait can run out while nothing changes. A plan that passes asks nothing.

| check | it asks when |
|---|---|
| `serves_outcome`: every item serves the outcome | an agent's own work starts and serves nothing, a planned item names no outcome item, an issue under a mapped request is in no cell, a plan change cancels every item that served an outcome item, or the outcome list changed |
| `live_path`: every outcome item has a live path | a wait names no owner, its day has gone by, or the issues it waits on closed and it still waits. A request [`repeats`](lifecycle.md#repeats) holds open until its class is quiet waits on Mandately, which closes it, so it asks nothing, and an ask raised on it before closes as moved |
| `build_waits_on_building`: building waits only on building | an item that builds waits on a ship or on someone outside your team, or a ship waits on a ship before its own builds are built |

A check that fails asks the people who may `release`, once, on the issue it is about. The same finding never asks
twice. If it changes, it asks again. Each finding is on the ledger with the rule `checks.<name>`, in the watch week too.
Asks reach your board only with its writes on, after the watch week. A finding recorded before then is asked on the
first pass that may post, if it still holds. When a finding no longer holds on a later pass, its ask closes.

A check's ask stops no work, except where it says so (a planned item that names no outcome item). Its request is
admitted and its items are given while the ask waits for an answer (read
[Starting work by the rows](../../work-and-ships/who-starts-first.md#starting-work-by-the-rows)).

Where 2 checks find something on one issue, one asks: the first of their rows in [`checks`](#checks). With the default
rows, an outcome item no item serves is `serves_outcome`'s, and a wait on a ship or an outside party is
`build_waits_on_building`'s. When the first check's finding no longer holds, the next one asks.

### Every item serves the outcome

An issue a person files or releases is their word, and so is one they move into the started state. A release by
delegation, on the Reviewer's agree, counts as a release here. Work serves when
that word is on the issue or on an issue above it. The request is the highest issue above an item, or the item itself,
that is a person's word and released. A section above it that nobody released is not the request. Standing work serves too: a `standing` row in `classes.yml`, or a
playbook with `standing: true`.

When the request's project has an outcome list, each item of its plan also names the outcome item it serves, by its
number in the list (read [Plans and items](../../planning/plans-and-items.md)). Mandately keeps the item's
words, so a later change to the list moves no item onto another one.

It asks when:

- an agent's own issue starts and serves nothing
- a planned item names no outcome item. No agent gets it until a person says `release` on it. An item that names
  one is released with its request, even without [`released_with_parent`](classes.md#released-with-parent), and so
  is an item of a [running plan](lifecycle.md#running-plans) Mandately took over
- an issue under a request whose matrix is on it is in no cell, and no cell its filing names holds it. It is asked
  about on the issue, never on the request, and the request stays as planned. Its work goes on while the ask waits. It
  closes once the matrix or the item's `cell` names it, or a person says `release` on it
- a plan change cancels every item that served an outcome item. One ask names each one. `release` lets the plan go
  on and keeps the list as agreed. `drop`, the ask's own reply, takes them off the list, so later plans are checked
  without them. An outcome item no item of the plan served is not asked about: the Projects page shows it with no path.
  Nor is one whose items your board marked duplicates of other work, while an open issue of the project serves it by
  its `serves` mark: the work moved, and the project still serves it
- the project's list differs from the list its requests agreed. This is one ask for the project, however many
  requests carry the list, posted on the oldest of them that no other check or ask is on, so one word answers one
  ask. While each of them has another ask, it waits until one is clear. `release` makes the new list the one later
  plans of each are checked against. Putting the list back closes the ask

A `drop` is recorded on the request's row, with the rule `outcomes.agreed`. A `release` that agrees a new list is
recorded the same way on the row of each request it agrees. `hold` stops the work of the request the ask is on until a
later word, and the list stays as agreed.

Without an outcome list, the request is the one outcome item, and it asks when every item of its plan is cancelled.

### Every outcome item has a live path

An outcome item is done, in work, or waiting. In work means an item that serves it is open and waits on nothing. A wait
needs an owner and a day it should pass. The owner is a person in `people.yml`, an agent or a role of your register, an
open issue it comes after or names, or main's state. A day is when the wait should pass, never its owner.

The `until` mark, your board's start date, says when an item may start. It is the day of a park, or of a wait with
nothing else to wait on. It never dates a wait on an issue the item comes after, or on `waits_on` words: those keep
only the days their own words name. An open issue owns its wait, whatever the start date.

It asks when:

- a wait names no owner, whatever its day, such as "Parked: until a measurement needs it" or "Parked: until 2026-11-20"
- the day has gone by and the item still waits on its owner
- the issues it waits on have closed and it still waits

An item a person already has an open ask about is left to that ask. Standing work has no end, so it is never checked. Your
board gives no reason for a cancel, so a cancel is never asked about.

### Building waits only on building

An item builds unless it is a ship, a `host` item, a step or an ask. The check reads released work only. It may wait
on:

- another build, or its merge
- main's state: a stale branch, a conflict, the land queue
- a person's word at an exit
- a measurement issue released before its run, so with its bar set

It asks when it waits on a ship, on a measurement whose bar is not set, or on someone outside your team: a `waits_on` mark
that names no person in `people.yml`, no agent or role of your register and no issue. A ship that waits on another ship asks for its own builds while they
are not built. Once they are built, the order of the ships is the rollout's.

### Where the waits come from

Mandately reads a wait from the metadata keys under [`marks`](#marks) alone, never from the item's first line: a
first line such as `Waits on:` or `Parked:` says it to people only. A key in a wait's words, such as `WX-12`, names an
issue. A day is written as `2026-11-19`. Which
waits hold work, and what answers them, is your lifecycle.yml's [`waits`](lifecycle.md#waits).

### When the issues it comes after close

Once every issue in an item's `after` has closed, done or cancelled, the item waits on them no more. On the next pass
of the watch, Mandately wakes it once:

- an item an agent holds: that agent's run starts, on the item
- an item a person holds: a comment on the item mentions them
- a planned item nobody holds: dispatch gives it to its role's agent
- else whoever holds the nearest issue above it, on that issue
- else the agent of the role that may `dispatch`, your Conductor

Host-session work, or an item whose holder above it is host-session work, is its session's: it gets a note, which
mentions nobody, and no agent is woken.

The item must be released and not on hold. An issue above the item is left out of its `after`, since it stays open
while the item is. A key Mandately has not read yet keeps the item waiting. Each wake is on the ledger with the rule
`after.lifted`, so a later pass or a restart wakes nobody again. When your board refuses a wake, the next pass tries
again. Waking needs the board's `dispatch` write, after the watch week. Your board keeps `after` as it was.

Mandately wakes an item only for a close it could have seen. The first pass with the `dispatch` write keeps its time.
When the last issue in an item's `after` closed before then, the item is recorded as lifted once and nobody is woken.
So on the first pass after you upgrade, or after the watch week, work that waited long ago stays quiet.

A day in `after` waits on nothing. `mand health` names each open item whose `after` holds a day. To keep an item back
until a day, give it a start date, the `until` mark.

## Zoom and exceptions

How much of the work reaches you, and the exceptions that ask. Read
[Appetite and zoom](../../planning/appetite-and-zoom.md).

### How much you see

Each item's class sets how much of it you read, by its `depth`. Read
[How much you see](../../planning/appetite-and-zoom.md#how-much-you-see).

### The roll-up

An item reads at its unit's class when that shows more than its own. Read
[The roll-up](../../planning/appetite-and-zoom.md#the-roll-up).

### Zoom in

A zoom on a project or a request shows you more of it, and asks nothing. Read
[Zoom in](../../planning/appetite-and-zoom.md#zoom-in).

### What brings you in

Each exception asks the people who may `release` once. Read
[What brings you in](../../planning/appetite-and-zoom.md#what-brings-you-in).

## Mistakes

If the file has a mistake, Mandately names the file and the key, such as:

```text
playbooks.yml: playbooks.change.phases[1].appetite is a whole number of agent runs, 1 or more
playbooks.yml: checks: `live_path` is missing. Every plan change runs all 3 checks, and a pack names all 3 or none
playbooks.yml: checks: each of the 3 checks has one row, in the order you choose, such as `{when: [not live_path], then: ask_live}`. The last row catches all and asks nothing: `{when: [], then: none}`
playbooks.yml: mix.intent.bug: `bug` is not a kind of work. The kinds are feature, defect, risk and debt
playbooks.yml: playbooks.feature and playbooks.epic are both here. `feature` is now called `epic`: keep one
playbooks.yml: projects.stages[2].exit: `retire` is the last stage, where a project ends, so nothing follows it. Take out its `exit`, or add the stage it moves on to
playbooks.yml: projects.stages[0].stay is a whole number of days, 1 or more, such as 21: how long a project may stay before it asks
```

Fix it by pull request. Read [`classes.yml`](classes.md) for the classes and [People and rights](../../workspace-management/people-and-rights.md) for the rights, and
[the role register](../../agents-and-automation/roles/index.md) for the roles.

## The default

<!-- pack: playbooks.yml -->
