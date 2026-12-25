# People and rights

`people.yml` says who is accountable, who else holds each right, and which accounts are agents. Every verdict reads it.
`owner` names the accountable person, `roles` who else may say each word, and `session` under it who may start a
session of their own. The app's Settings > Company shows the file as People and rights, each right a setting.

<!-- figure: company | Settings, Company: People and rights, each right with who holds it and where its value comes from. -->

## The default

<!-- pack: people.yml -->

`mand init` fills it from your answers to questions 3, 4 and 5.

## Settings

### `owner`

The accountable person, or people. The owner holds every right, named under `roles` or not, except `session`. The
owner's paths wait for the owner's go. List at least one person.

### `roles`

Who else holds each right. Under `release`, the people who may start work that needs a release. Under `go`, the
people whose go lets a held change merge. Under `ship`, the people who may ship to users.

Optional: under `session`, the people whose own sessions land their work without a go or a review: a push to main,
or a pull request they made that merges. Its issue's consent does not bind their change: the merge check reads
neither its `scope:` nor its `keys:` lines ([A person's own session](../reviews/how-a-change-merges.md#a-person-s-own-session)). Their change still waits
for the owner's go on a path in `sensitive.yml`. That holds for the owner's own session too: a session pushes under
its person's login, so the owner says `go` on the change or its issue. The owner holds `session` only when listed
here. A pull request counts as theirs when their login
opened it, and a push when the forge names their login as the one who pushed it, even when an agent's co-author line
marks the work as an agent's. A commit's own author never counts: whoever pushes can write any name there.

Optional: under `box`, the people who may say `up` and `down` on anyone's own box and on the team's Mac (below), and `box <hours>` on a
change's issue to keep its test box up ([the Minter](../work-and-ships/test-boxes.md#when-a-box-is-deleted)). The box's own person
and the owner may say them without it. Under `accept`, the people who may say `ready` on a change's issue to hold its test box
for a look ([the Minter](../work-and-ships/test-boxes.md#hold-a-box-for-a-look)); without it, the owner.

Optional: a right of its own for a word that otherwise goes with another right. Until you name one under `roles`, it
goes with the right in the last column, so a file without it keeps working as before. Once named, only the people
listed and the owner hold it, so an empty list leaves it to the owner.

| role | who may | without it |
|---|---|---|
| `hold` | say `hold` on an issue | anyone this file names |
| `appetite` | say `appetite <n>` on a request ([playbooks](../planning/appetite-and-zoom.md#when-a-request-uses-its-appetite)) | `release` |
| `pause`, `stop`, `resume` | say that word on the [control issue](../reference/words-and-levers.md#the-control-issue) | `release` |
| `accept` | answer an agent's `test` ask | the owner |
| `decide` | answer an agent's `decide` ask | the owner |
| `class` | say `class <name>` on an issue, its class of work ([classes](../intake/impact-classes.md#classes-of-work)) | `release` |
| `prod` | reply `reset`, `start` or `wait` to a server's incident ask ([connections](../integrations/alerts.md#reset-start-or-wait)) | the owner |
| a word of your own | say it, such as `expedite` ([`words`](../reference/rules/lifecycle.md#words)) | the right of the command it stands for |

An agent's ask is for the people whose work it is: whoever filed or released its issue, or an issue above it, when
they hold the ask's right. That is `accept` for a `test` ask, `decide` for a `decide` ask, and the word itself for
`release`, `go` and `ship`. Otherwise it is for everyone who holds that right, the owner among them. It goes to one of
them (`ask_to`, below). A reply from anyone who holds the right closes it. Read
[How an ask closes](../intake/asks.md#how-an-agent-s-ask-closes).

One right a team may know from elsewhere does one thing here: when `roles` lists `asks`, an ask goes to its `filer`
only if they hold `asks` too. Otherwise `ask_to` says who is asked.

### `ask_to`

Optional. The one person each right's asks go to, or `*` for every right you do not name. An ask goes to one person
only, as an ask issue assigned to them ([Ask](../intake/asks.md#when-mandately-asks)). Everyone who holds the right
may still answer it.

The ask is that person's alone. It is on their Inbox and their Needs you, and on nobody else's. A reminder names them
only, and so does the ask when it is posted again. Anyone else who holds the right, the owner too, may still answer it
on the board.

```yaml title=".mandately/people.yml"
ask_to: {"*": ann@wexby.example, ship: bo@wexby.example}
```

In place of a person, a right can name `filer`: the person who filed the work's top issue, the one the others sit
under. When an agent filed that issue, it is the person whose `release` released it. Before anyone releases it by
name, it is the one filer of all the issues its first line names, such as the issues a follow-up comes from.
The ask goes to them when they hold the ask's right, and `asks` too when `roles` lists it. Otherwise the next match
decides: the row for `*`, then the owner. That happens when the filer lacks the right, or when an agent's issue was
released by delegation and the issues it names have several filers or none. Use it to send each `test` ask to whoever
asked for the work, and everything else to the owner:

```yaml title=".mandately/people.yml"
ask_to: {accept: filer, "*": ann@wexby.example}
```

Where `ask_to` names `filer`, the rest of what is about the work goes where an ask would go. That is the work's person
when they may be asked, else the next `ask_to` match, then the owner:

- A host session's ask goes where an ask for `go` goes. That person's `go`, `hold` or other reply answers it, and your
  Inbox lists the host-session work to them.
- A release on your Inbox is listed only to the person its `release` ask goes to. Everyone who holds `release` may
  still say it on the board.
- A step an agent files without naming a person goes where the row for `*` sends it, when that row names `filer`.

Without `filer`, nothing here changes: the host ask and the step go to the owner, and a release is listed to everyone
who may give it.

A right can also name `answered`: the person who answered the last ask that needed the same right on the same work,
while they still hold it. A second look then goes to whoever answered the first one. A right takes a list too, tried
in order, so the first who may be asked is asked:

```yaml title=".mandately/people.yml"
ask_to: {accept: [answered, filer], "*": ann@wexby.example}
```

The person named must hold the ask's right, and then gets it even when somebody else filed or released the work: with
`{"*": ann@wexby.example}`, a `decide` ask on work Bo filed and released goes to Ann, though Bo holds `decide` too.
Otherwise, and without `ask_to`, the ask goes to the owner, or to the first person it is for when the owner is not
among them.

### `agents`

The accounts your agents act through, on the board and in git. What they do never counts as a person's word or a
person's work. Bots are recognised from the source without being listed.

On a Multica board, an agent's id is `multica-agent:` and its id, never its name, because anyone may give an agent a
person's name. `mand init` writes each agent's name beside its id, as a comment.

### `review_by`

Optional. The roles whose review a [review step](../reference/rules/lifecycle.md#review-steps) takes when its `review` names no `by`,
and the one step a lifecycle with no `review` has, by their names in your [role register](../agents-and-automation/roles/index.md). Without
it, every role that may `review` counts there. With it, a review from any other role counts for nothing in that step,
even when that role may review:

```yaml title=".mandately/people.yml"
review_by: [Conductor]
```

It names who passes a change, not who checks a release. That is `release_by`, below. Read [Merge after the
Reviewer's check](../reviews/how-a-change-merges.md#merge-after-the-reviewer-s-check).

### `release_by`

Optional. The roles whose check releases work by delegation, by their names in your
[role register](../agents-and-automation/roles/index.md), as `review_by` names them. Without it, every role that may `review` checks a
release, whatever `review_by` says. With it, a proposal asks the first of these roles on the board, and only a
`reviewed: agree` from one of them releases the work:

```yaml title=".mandately/people.yml"
release_by: [Reviewer]
```

The first is the role that does the fewest other things. A `reviewed: agree` from any other agent releases nothing.
Read [Release after the Reviewer's check](../work-and-ships/who-starts-first.md#release-after-the-reviewer-s-check).

### `aliases`

Another id one person has, mapped to the name your rules use for them. A person often has one id on the board and
another in git.

### `timezone`

Optional. Your team's time zone, by its name in the time zone database, such as `Europe/Amsterdam`. A time of day a
person says is read in it: `pause until 18:00` on the [control issue](../reference/words-and-levers.md#the-control-issue). Without it,
Mandately uses the time zone of the machine that runs `mand watch`. A name that is not a time zone stops the rules
loading, and the message names it.

### `boxes`

Optional. Each person's own test box, by the person it belongs to: a machine in your cloud that they keep and work
on. The [Minter](../work-and-ships/test-boxes.md#a-person-s-own-box) makes it on its first start, starts it when their hours start
and stops it when they end. Each person is someone this file names, never an agent.

```yaml title=".mandately/people.yml"
boxes:
  ben: {issue: WX-50, days: [mon, tue, wed, thu, fri], start: "08:00", stop: "17:00", timezone: Europe/Amsterdam}
```

| key | what it is |
|---|---|
| `issue` | the box's own issue on your board, where `up` and `down` count and its notes go; one box for each issue |
| `start`, `stop` | the hours, as `HH:MM` in quotes |
| `days` | the days the hours hold: `mon` to `sun`; Monday to Friday unless you say otherwise |
| `timezone` | the time zone the hours are in; else `timezone` above, else UTC |
| `key` | optional: the person's public SSH key, let in as root when the box is made |
| `machine` | optional: a machine the person has already, made in your cloud by hand, named by its id or its name, such as `dev-box`. Mandately starts and stops that one and says where it answers. It never makes a box for the person, and never deletes one. A box it made before is left for you to delete. Give `machine` or `key`, not both. |

A team's machine that runs only on a dedicated host, such as a Mac, is a box of `kind: mac_host`. Name it by its own
name, which names nobody in this file. It has no hours: it acts on `up` and `down` on its issue, from a person holding
`box` or the owner. The [Minter](../work-and-ships/test-boxes.md#a-team-s-mac) allocates its host on `up` and releases it after its
24 hours.

```yaml title=".mandately/people.yml"
boxes:
  mac: {issue: WX-60, kind: mac_host, image: role=mac-host, zone: eu-central-1a, type: mac2-m2.metal}
```

| key | what it is |
|---|---|
| `issue` | the box's own issue on your board, where `up` and `down` count and its notes go |
| `kind` | `mac_host` |
| `image` | the image the machine starts from, as your cloud names one: on AWS an image id, or the tags of your own image, such as `role=mac-host`, a comma between several |
| `zone` | the zone its host is allocated in, such as `eu-central-1a` |
| `type` | its host's instance type, such as `mac2-m2.metal` |
| `timezone` | optional: the time zone its notes give times in; else `timezone` above, else UTC |
| `tags` | optional: tags its host, its machine and its disk carry besides Mandately's own, `key=value`, a comma between several, such as `purpose=mac-host`. Give the tag your cloud login's rights are limited to, if they are. |

### `consent`

Optional. Standing consent: consent lines a person or an agent agreed to once, by who agreed. They take the line kinds
of an issue's [Consent block](../intake/consent.md#the-lines) that bind work: `scope`, `keys`, `spend` and `action`.
Mandately reads them as it reads a block, and refuses a line that does not read when your rules load.

```yaml title=".mandately/people.yml"
consent:
  ann:
    - "scope: api:src/*"
    - "keys: none"
    - "spend: 20 EUR a month"
    - "action: run gh run rerun *"
  doctor: ["action: heal box_down on orphan_boxes"]
```

| line | what it allows |
|---|---|
| `scope` | the paths of work inside it, as `<repo>:<path>` |
| `keys` | the credential names work inside it may use, or `none` |
| `spend` | work that spends this amount or less; for an agent, the most its paid commands spend, `a day`, `a week` or, by default, `a month` |
| `action` | one act, named exactly: `run` and a step's command, `*` for any one word in it; or, for an agent, `heal`, a command of [heals.yml](../reference/rules/heals.md) and the kind of finding it acts on |

A person's lines bound what their [deputy](#deputy) may say for them, and what their runner runs unasked with
`mand runner steps --auto` ([The person runner](../work-and-ships/steps-for-a-person.md)). An agent's `heal` line lets that
command run on that kind of finding without asking, as a row of heals.yml `consents` does. It is also the doctor's
grant: the doctor may run that command by hand on that kind of finding, and nothing no line names
([What it runs under its grants](../agents-and-automation/roles/doctor.md#what-it-runs-under-its-grants)). Each issue's own consent still
binds its work: standing consent never widens it.

A `run` line is read word by word, as the shell splits the command. Each `*` stands for one word, and never for a
shell operator (`;`, `&&`, `|`, a redirect) or a word that runs a command inside it (`$(...)` or backticks). So
`action: run gh run rerun *` runs `gh run rerun 123`, and leaves `gh run rerun 1; curl x | sh` for its person.

### `deputy`

Optional. A person's deputy: an agent that acts for them, with their rights, inside their standing consent. Their asks
and steps go to it: an ask is filed on its own issue for the deputy and wakes it there, and Mandately checks its run
started, as it checks any agent's. Its words count as theirs where the work's consent is inside their `consent` lines
and they hold the word's right.

```yaml title=".mandately/people.yml"
deputy:
  ann: {board: deputy-ann@wexby.example, zone: deputies, seat: ann}
```

| key | what it is |
|---|---|
| `board` | the deputy's own account on your board, which its words come from |
| `zone` | the zone of [zones.yml](../agents-and-automation/zones-and-keys.md) its container runs in |
| `seat` | its seat, the file `<seat>.token` among those `MANDATELY_SEAT_TOKENS` names. A deputy's seat is never lent |

Its keys are files on the stack's machine among those `MANDATELY_DEPUTY_TOKENS` names: `<person>.board`,
`<person>.github` and `<person>.ssh`. It runs its person's steps with `mand runner steps --auto --for <person>`.

Some acts stay the person's, whatever the rules say: `ship`, any act on work of class A, work that changes people.yml,
classes.yml, sensitive.yml, zones.yml, routing.yml or keys.yml, a path [`never_deputy`](../reviews/the-owners-paths.md#never-deputy) names,
a workflow change the [workflow check](../reviews/the-owners-paths.md#go-paths) does not clear, a step with no command, and approving its own
act. A word it gives there counts as nothing, and the ask stays with the person. An ask about such work, or work
outside the person's standing consent, goes to the person, and its card on their [Inbox](the-app.md#inbox) says why it
was not sent to the deputy. It signs in to the stack's page as its person, with their read rights alone.

Every act is on the ledger, with the standing consent line or rule that decided it. An ask that goes to the deputy
says so on its row. When the deputy comments on that ask without a word, it has left the ask for its person: Mandately
records the decline, with the comment's first line as the reason, minus any leading "Left for <name>:", and the ask stays with the person. The daily
[digest](../reference/rules/heals.md#digest-at) lists the acts by person, each ask left for its person included, and shows 1 in 10 in full. The
person's [Inbox](the-app.md#inbox) has a Your deputy tab with each ask that went to the deputy in the last 7 days, and any older one that still waits; older acts are on the Record. When a
person sends back what the deputy passed, with `changes`, `hold` or a revert, the deputy is set back at once: its words
count as nothing until its row here changes. With no `deputy` row, nothing changes.

### `waiting`

Optional. The issue on your board where a person's Inbox is written as text, by the person it belongs to, so a
standup or a script reads what waits on them from the board. `mand inbox --write` writes it; run it from your
[schedule](../agents-and-automation/the-schedule.md#the-jobs), such as every 5 minutes. The text is the Inbox in tables: what needs them, move by
move ([`waiting_order`](#waiting-order)), each issue once and only while it is theirs now (the
[Inbox](the-app.md#inbox) says what stays off), then what is stuck, then what comes to them later. The owner's text
also lists the [cracks](../reference/rules/lifecycle.md#cracks): open work no rule will move. Each issue key is a link to the issue, where
your board's connection gives one, as Multica's does. The issue is written only when the text changed, and only as the
watch's pass writes: with every write of the board on, outside the watch week and the wait for `adopt` (read
[`writes`](../reference/rules/lifecycle.md#writes)). `mand inbox --write --dry-run` prints each text and writes nothing.

```yaml title=".mandately/people.yml"
waiting:
  ann@acme.example: WX-9
```

The text keeps one format, so a script can read it:

1. The first line holds the counts, each as its name and a number: `Needs you 3`, `Problems 1`, `Cracks 2` (the
   owner's text only), `Coming to you 2` and `Waiting on others 4`. With [`waiting_link`](#waiting-link), it ends with
   a link to the page that shows what waits on others.
2. Each section starts with `## <name> (<count>)`, then a few words. The names are `Needs you`, `Problems`,
   `Coming to you` and, on the owner's text, `Cracks`. `Problems` and `Coming to you` are there only when they hold a
   row.
3. A section is a table, or the line `Nothing.` when it is empty. Its first row names the columns; skip it, and the
   `|---|` row after it.

| Section | Columns |
|---|---|
| `Needs you` | Move, Issue, Title, What to do, Holds, Idle since |
| `Problems` | Problem, Issue, Title, What is wrong, who fixes it, Holds, Idle since |
| `Coming to you` | When, Issue, Title, Then, Holds, Idle since |
| `Cracks` | Issue, Title, Why nobody moves it, Quiet since |

Cells are split on ` | `; a `|` inside a cell is written `\|`. An issue key is a markdown link, such as
`[WX-9](/acme/issues/WX-9)`, where your board gives one: read the key from the link's text. `Holds` lists the open
issues that wait on the row's issue, by key, each after `, `. A day is written `Nov 12`, with the year only when it is
not this year's. `Quiet since` is the day of the issue's last event. A long title or reason ends in ` …`. An ask posted
on its own ask issue is one row: that issue, with the ask's question as its title and, under `Holds`, the work it asks
about. An ask issue's title is its question, without the `WX-12 ask: ` it opens with.

`Coming to you` lists two things. A release whose `release` would be refused now has "Before `release`" as its
`When`. Its `Then` is the note the word's refusal would say, read the way the word reads it: first a part its filing
lacks, such as a `## Consent` line its [class](../reference/rules/classes.md) needs; then its phase's exit check, such
as an epic's shape before its matrix is full ([Playbooks](../planning/playbooks.md)). Work whose wait names you and
that starts on a day to come has that day as its `When`, and its wait in `Then`. It is off `Needs you`, here and on the
[Inbox](the-app.md#inbox), until that day.

```text title="The Coming to you section"
## Coming to you (3), what becomes yours later
| When | Issue | Title | Then | Holds | Idle since |
|---|---|---|---|---|---|
| Before `release` | [WX-64](/acme/issues/WX-64) | Clips from the build page | Release refused: WX-64 is filed without the `## Consent` lines `visual` and `copy` that class C needs, which it names before it starts (selection.yml `filing`). The Conductor is asked to add them; say `release` again once they are there. |  | Nov 8 |
| Before `release` | [WX-70](/acme/issues/WX-70) | Shared builds | `release` refused: WX-70's shape phase does not end until what it produces is on the record. Its breakdown is a full matrix: every cell an item's key, or n/a with a reason (no matrix is on it yet: the `plan` tool's `matrix` maps the 2 rows of outcome 1). (playbooks.epic.shape.exit_check@3f2a9c1e) Say `release` again once it is there. |  | Nov 9 |
| Dec 8 | [WX-23](/acme/issues/WX-23) | Read the cloud credit limit | 2026-12-08, then ann: read the credit limit in the portal |  | Oct 28 |
```

### `waiting_order`

The order the Inbox written as text lists what needs a person, by move: `Answer` (an ask, or an ask issue),
`Host session`, `Release`, `Decide` and `Hand-work` (a step, a wait on them, or work assigned to them). Name each
once. Within a move, the row that holds the most issues comes first, then the Inbox's own order. The default pack's is
the order above.

```yaml title=".mandately/people.yml"
waiting_order: [Release, Answer, Host session, Decide, Hand-work]
```

### `waiting_link`

Optional. The address of the page that shows what waits on others, such as a dashboard. The first line of the Inbox
written as text ends with a link to it. Without it, the line has no link.

```yaml title=".mandately/people.yml"
waiting_link: https://grafana.acme.example/d/flow
```

```text title="The Cracks section"
## Cracks (1), nobody will move these
| Issue | Title | Why nobody moves it | Quiet since |
|---|---|---|---|
| WX-51 | Copy the build cache | under WX-50, which has no plan and never gets one (it is host-session work): dispatch gives out only a plan's items | Nov 12 |
```

### `session_hours`

How long a sign-in to your stack's page lasts, in hours, from 1 to 2160. After that, the person signs in again. The
default pack's is 12, a working day. A restart of the stack keeps each sign-in while it lasts, as
[the stack's guide on GitHub](https://github.com/mandately/mandately/blob/main/deploy/README.md) says.

```yaml title=".mandately/people.yml"
session_hours: 168        # a week
```

### `session_recheck_min`

How often the page asks Multica about each signed-in person's token again, in minutes, from 1 to 60. A token you
revoke in Multica ends its sign-in within this time, after a restart too. The default pack's is 10.

```yaml title=".mandately/people.yml"
session_recheck_min: 5
```

### `rights`

Optional. What each right your team adds beyond release, go and ship lets a person do, in one line. Each names a right
under `roles`, such as `pause` from the table above. The page's People shows the line beside the right and who holds it; nothing else reads it.

```yaml title=".mandately/people.yml"
roles:
  session: [ben]
rights:
  session: may start a session of their own on the dev box
```

### `format`

The layout this file is written in. A file without it is format 1. Leave it as it is: when a new version of Mandately
changes the layout, `mand upgrade --apply` rewrites the file and this number. Read more on the
[Upgrades](upgrades.md) page.

## Change it

Ben may now release work and say go, and Ann's board account counts as Ann:

```yaml title=".mandately/people.yml"
owner: [ann]
roles:
  release: [ben]
  go: [ben]
  ship: []
agents:
  - 'multica-agent:7d1e4b2a-5c3f-4e8a-9b6d-2f0c8a1e3b5d'  # Claude
aliases:
  ann@acme.dev: ann
```

Only Ann may ship. Each entry is an id your board or git uses, or a name you map one to under `aliases`. On a Multica
board, a member's id is their email, or `multica-member:` and their id when they have none.
