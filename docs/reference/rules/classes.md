# classes.yml

Each piece of work has an impact class: how much it can do. The class says whose word starts the work, whose go
its change needs before it merges, and whose `ship` a deploy that carries it waits for.

## Change it in the app

Settings > Company > Impact classes holds each class and its settings, and Flows > Pull requests holds
`review_rounds`, beside the merge check it decides.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

### `default`

The class of work that carries none. The default pack uses C, one class above internal work.

### `classes`

One entry per class, each with:

- `name`: what the class covers, in a few words.
- `start`: whose word starts work in the class. `alone` means no one's. Otherwise name a right from people.yml:
  `owner`, `release`, `go`, `ship`, or a role you added there. With `delegated_release` in `selection.yml`, a class that
  starts `alone` waits for a release from your Reviewer or a person instead. Read [Release after the Reviewer's
  check](../../work-and-ships/who-starts-first.md#release-after-the-reviewer-s-check).
- `merge`: whose go a change in the class needs before it merges, in the same words as `start`. It may also be
  `review`: the change merges once every [review step](lifecycle.md#review-steps) passed it. Or it names a state of
  your lifecycle, such as `approved`: the change merges once the review steps before that state passed it. Read
  [Merge after the Reviewer's check](#merge-after-the-reviewer-s-check). `start` never takes `review`.
- `ship`: optional. Whose `ship` a deploy that carries the class's work waits for: `alone`, or a right from people.yml.
  Without it, the class ships alone, so a file written before this key reads as it did. Read [Ship on a person's
  word](#ship-on-a-person-s-word).
- `depth`: optional. How much of the class's work the people who hold `release` read: `full`, every point (each plan
  change, each `release`, `go` and `ship` said on it, its merged change and its close); `accept`, its release and its
  acceptance; `result`, its merged change and its close. Read [Zoom](playbooks.md#zoom).
- `autogo_on_check`: optional, `true` or `false`. While an `autogo` level names the class, its change merges as its row
  says only once the box check its issue asks for with `verify` or `verify_with` passed at the change's head.
- `sensitive_reads_as`: optional. A class: once [`zoom.sensitive_d`](playbooks.md#zoom) or more items of this class in
  one unit merged a change on a path in sensitive.yml, the unit reads as that class.

A class your file names without `depth`, `autogo_on_check` or `sensitive_reads_as` takes the value of the default
pack's class of the same name, so a file written before these keys reads as it did. A class the default pack does not
have reads `result`, `false` and none.

The classes that start `alone` are the classes a release by delegation covers: `selection.yml` reads them as
`impact_alone`, the others as `impact_on_word`, and `autorelease` names them with a slash between them (`D/E` with the
default classes).

A person who holds `release` can narrow `merge` and `ship` for a while with one word on the control issue, `autogo` or
`autoship`, and never widen them. Read [Automatic go and automatic ship](../words-and-levers.md#automatic-go-and-automatic-ship).

### `levels`

The words `autogo` and `autoship` take on the control issue, each with the classes it covers. A level with no classes
covers none. A file without `levels` takes the default pack's, less the classes it does not have.

```yaml title="the default classes.yml"
levels:                   # the words `autogo` and `autoship` take on the control issue, and the classes each covers
  "off": []               # quoted: YAML reads a bare off as false
  D: [D]
  D+C: [D, C]
```

A person says a level in any case and spacing: `autogo d + c` is `D+C`. A level a word set that the file no longer
names covers no class. Read [Automatic go and automatic ship](../words-and-levers.md#automatic-go-and-automatic-ship).

### `labels`

A board label that marks a class. Work also takes its class from the board's `impact` field, where the board has one.
A change takes the class of the issue it names.

### `text`

Optional. A pattern that reads the class from the first line of an issue's description, for a team that writes it
there, as in "Ready to release (impact D)". It is a regular expression with exactly one group, and that group gives
the class:

```yaml title=".mandately/classes.yml"
text: '\bimpact\s*\(?([A-E])\b'
```

An issue takes its class from the board's `impact` field first, then from a label, then from a `standing` row,
then from `text`, then from `default`. Mandately reads the first line as the board shows it when Mandately reads the issue: the board keeps no
older version of it.

### `standing`

Optional. Work that takes a class without anyone setting one, such as incidents a monitor files or a weekly check
that runs on its own. Each row names a `class` and either one issue by its key, or who files the work and its title:

- `issue`: the key of one issue, such as a standing check. Nothing else is read for it.
- `creator`: who files the work, written the way `people.yml` writes a person or an agent. On a Multica board that is
  a person's email, or `multica-agent:` and the agent's id.
- `title`: a regular expression that finds the work by its title.
- `project`: optional. The board project the work must be in.
- `own_agent`: optional, `false` unless you set it. When `true`, the work this row finds has an agent of its own, as
  an issue a row names by its key has. A row by `issue` takes no such key.
- `name`: optional. What the work is called, such as `Incident triage`. Impact classes on the page lists the row by it;
  nothing else reads it.

A row without `issue` needs both `creator` and `title`. A title alone would let anyone who can file an issue give it
the row's class, just by naming it that way. The first row that matches gives the class: its key, creator and project
are read as the [selection rows](../../work-and-ships/who-starts-first.md) read their facts, and its title's pattern is a text read
the row declares.

```yaml title=".mandately/classes.yml"
standing:
  - {name: Incident triage, project: Operations, title: '^Incident:', creator: alerts@wexby.test, class: E}
  - {issue: WX-12, class: E}
```

The first row that matches gives the class. The board's `impact` field and a label still come first.

Standing work starts without a release. An issue a row names by its key has an agent of its own, such as an inbox or
a weekly check, so Mandately never plans it or gives it out. Work a row finds by who filed it and its title has an
agent of its own when the row says `own_agent: true`, such as a report an agent files and then works itself. Mandately
never plans that work or gives it out either, and `mand health` never names it. Without `own_agent`, the work has no
agent of its own. While nobody holds it, Mandately gives it to the agent that plans, then gives out its plan's
items, as it does for released work. The admission rows still decide when its items start. If no agent can plan it,
`mand health` names it.

`mand defaults` finds issues that never close yet get runs nearly every week, and proposes a row by `issue` for each:
read [Numbers from your ledger](../../agents-and-automation/the-schedule.md#numbers-from-your-ledger).

### `released_with_parent`

Optional, `false` unless you set it. When `true`, a release given on an issue also releases its sub-issues, and
theirs, up to ten levels down. A sub-issue that starts without a release of its own then agrees with your rules when
its parent, or an ancestor above that, was released or started. A host session's take counts as a start
([`hosts`](lifecycle.md#hosts)). Standing work ([`standing`](#standing)) releases its sub-issues as soon as it is
filed, before anyone starts it. A sub-issue filed after its issue is done or cancelled waits for a release of its
own. Without it, an item on its request's plan that serves an outcome item is still released with the request
([Every item serves the outcome](playbooks.md#every-item-serves-the-outcome)).

```yaml title=".mandately/classes.yml"
released_with_parent: true
```

### `consent_stands_for_go`

Optional, `false` unless you set it. When `true`, a change whose class needs a go merges without one when it stays
inside the consent of the issue it names. The issue, or an ancestor whose release covers it, must have been released
or started, its consent must have a `scope:` line, and every path the change touches must be inside that scope. A path in `sensitive.yml` always waits
for the owner's go.

A change with a path outside the scope is not inside its consent: it waits for its class's word.
[`consent_scope`](#consent-scope) says whether the merge check fails it, whatever this key says.

Consent is the `## Consent` section of the issue's description as it stood when the work was released or started,
and any such section a person who may release posts in a comment later. Mandately reads `## Pre-approved` as the same
heading.

```yaml title=".mandately/classes.yml"
consent_stands_for_go: true
```

### `consent_stands_for_owner_go`

Optional, `false` unless you set it. When `true`, a path in [`go_paths`](../../reviews/the-owners-paths.md#go-paths) that the issue's consent
names as its file has the owner's go already, so a change to it asks the owner nothing more at the merge. It counts
only in consent an owner gave:

- the `## Consent` block of the description, taken when an owner's own `release` started the work. A release by
  someone else, a release by delegation, or a start before the owner's release gives it nothing, and nor does an edit
  to the description after the release;
- a `## Consent` block an owner posts in a comment, or the lines an owner's `widen` or typed reply adds, since.

A folder or a glob that only covers the path gives it nothing: name each file, as `scope: acme/api:infra/main.tf`. A
path in [`never_consent`](../../reviews/the-owners-paths.md#never-consent) always waits for the owner's own go, and a person's own session change
is never judged by consent. The rest of the change still needs what its class says, such as the Reviewer's pass.

```yaml title=".mandately/classes.yml"
consent_stands_for_owner_go: true
```

### `consent_scope`

Optional, `held` unless you set it. Which paths an issue's `scope:` lines bind at the merge check:

- `held`: only the paths in [`go_paths`](../../reviews/the-owners-paths.md#go-paths). A change to one outside the scope fails the check. Any
  other path outside the scope merges as its class says: on its class's word, or after the Reviewer's pass.
- `all`: every path. A change with any path outside the scope fails the check.

A failed check names the `scope:` line it needs. A `go` changes nothing there. It passes once the path leaves the
change, or once a person who may release says `widen` on the issue, and Mandately writes the line into the consent
of its request, or adds the line in a `## Consent` block there. The paths in
[`free_paths`](../../reviews/the-owners-paths.md#free-paths) are inside every scope, and a credential name outside a `keys:` line fails the
check under either value. The [runner](../../work-and-ships/builders-and-the-runner.md) binds a job's paths the same way, before its agent
starts.

```yaml title=".mandately/classes.yml"
consent_scope: held
```

### `update_keeps`

Optional, `[review, go]` unless you set it. What a change keeps when it is brought up to date with its base and still
adds and removes the same lines:

- `review`: the Reviewer's and the Steward's review given at the earlier commit.
- `go`: a person's `go` given since those lines last changed.

Without it, each update would ask for a new review or a new `go`, each time main moves. A push that changes what the
change adds or removes always asks again. Leave the list empty and every new commit is judged as new. Read [What stands
when a change is brought up to date](../../reviews/how-a-change-merges.md#what-stands-when-a-change-is-brought-up-to-date).

```yaml title=".mandately/classes.yml"
update_keeps: [review, go]
```

### `built`

Optional, none unless you set it. The files a command builds from their sources and your repo commits, such as an app
bundle named by its content, or pages written from Markdown. Each row has five keys:

- `name`: the row's name, such as `app`.
- `paths`: the built files, each a path or a glob. Write `<repo>:<glob>` for one repo. At least one.
- `from`: the files they are built from, each a path or a glob.
- `build`: the command that builds them, run from the repo's root.
- `check`: the command your CI runs to prove the built files match their sources.

A change brought up to date with its base whose only new difference is its built files is the same change. It keeps
what `update_keeps` names and the `ok` on its look, and its
[passed box check](../../work-and-ships/test-boxes.md#a-pass-carries-over-an-update) carries. So a merge of main that rebuilds the app
asks nobody again. A change to a source is a new change, as before. Your CI still
runs `check` at the new commit, so a built file that does not match its sources is red there.

A row with no built path is refused when the file loads, and so is a path that is both built and a source, in one row
or two. The message names the row.

```yaml title=".mandately/classes.yml"
built:
  - name: app
    paths: ["acme/api:web/dist/*"]
    from: ["acme/api:web/src/*"]
    build: cd web && npm run build
    check: python3 scripts/check_build.py
```

### `consent_with_parent`

Optional, `true` unless you set it. A sub-issue is bound by the consent of each issue above it, added to its own. So a
sub-issue filed with no `## Consent` block is held to its request's `scope:` and `keys:` lines. The merge check, the
[runner](../../work-and-ships/builders-and-the-runner.md) and the agents' tools read it the same way. A sub-issue's own `scope:` only narrows
what is above it: an entry outside its parents' scope (a path none of their entries covers, or a glob wider than
theirs) is named at filing, and a person's `release` of it is refused until it is taken out or the parent's consent
is widened first. With `false`, only the issue's own block binds its change, and an issue with none is bound by nothing.

```yaml title=".mandately/classes.yml"
consent_with_parent: true
```

### `own_go`

Optional, `true` unless you set it. Whether the `go` of the person who opened a change passes it. With `false`, a
second person's `go` is needed, and the check names who can give it. The owner's go on the
[owner's paths](../../reviews/the-owners-paths.md) is the owner's, whoever opened the change. A team of one keeps it `true`.

```yaml title=".mandately/classes.yml"
own_go: false
```

### `review_rounds`

Optional, 2 unless you set it. How many rounds of changes your Reviewer may ask for on an issue before a person
decides. Each [review step](lifecycle.md#review-steps) counts its own rounds, and a step's `review.rounds` sets its
own number. A round is one send-back: every `changes` your Reviewer gives until the work acts on them, whatever
commits they name. An issue with 2 changes, such as 2 repos that land together, spends one round when both go back at
once. A `changes` starts the next round once an agent that reviews nothing has started a run on the issue or moved it
since the round began, or a change got a new commit since then. The round after the last one asks a person instead of
going back to the builder. Read [Review rounds](../../reviews/review-rounds.md).

```yaml title=".mandately/classes.yml"
review_rounds: 2
```

### `work_classes`

Optional, none unless you set it. The classes of work a person may set on an issue with a word: `class expedite`, or
a word of your own in `lifecycle.yml` that sets one, such as `expedite` (read [Classes of work](../../intake/impact-classes.md#classes-of-work)).
Each is one word in lower case, two joined by `_`. Without the key, no word sets a class, and `class <name>` is refused
with that reason.

```yaml title=".mandately/classes.yml"
work_classes: [expedite, fixed_date, standard, intangible]
```

### `consent`

Optional, under a class. The kinds of line the `## Consent` block of an issue in the class must hold, so the work
says what it may touch before it starts. The consent lines are one part of what a filing names, which Mandately's
intake checks on each event of a request or item, and on every pass from its release until it starts ([What a filing names](../../work-and-ships/who-starts-first.md#what-a-filing-names)). When a kind is
missing, or the block is, it records that once for each version of the filing, and with writes on it posts one comment
on the issue that names every missing part and mentions nobody. That comment waits for a pass of the watch that
reads no change to the issue, so a part still being written is never named. With [`consent_fix`](#consent-fix) set, that text
wakes the agent of the role it names on a request instead, to add them. An item released with its parent works inside
its parent's consent and is not checked for its own. Once the work has started, its consent lines are not checked:
Mandately read its block when it started, and an edit to its description no longer changes it.

Until the filing holds every part, nothing releases the work: a release by delegation does not propose it, and a
person's `release` of it is refused, naming each missing part ([`consent_enforce`](#consent-enforce)). Your agents'
`plan` tool files no new work without them (read [Write a request](../../intake/write-a-request.md#new-work-an-agent-files)).

The kinds: `scope`, `keys`, `visual`, `copy`, `check`, `spend`, `action`, `decide`, `test` and `go`. A `scope:` line
counts once it names a `<repo>:<path>`; `keys: none` counts. Mandately refuses a kind it does not know, naming the file
and the class.

```yaml title=".mandately/classes.yml"
classes:
  B: {name: money, start: release, merge: go, consent: [scope, keys, spend]}
  C: {name: what users see, start: release, merge: go, consent: [scope, keys]}
  D: {name: internal and reversible, start: alone, merge: alone}
```

A class without the key is not checked. The default pack names none: add the key to the classes you want checked.

### `consent_delegated`

Optional, `[scope, keys]` unless you set it. The kinds of line a release by delegation may agree to, when your
`selection.yml` turns it on. Work whose block holds any other line, such as `spend:` or `action:`, or a `scope:` line
that names or covers a path in [`go_paths`](../../reviews/the-owners-paths.md#go-paths), is not put to the Reviewer. It gets one release ask
instead, to the person `people.yml` names for `release`. The ask lists those lines alone, each on its own line, and says
in one line that the rest is in the issue's block. The person's `release` agrees to the whole block as it stands, and
the block is recorded with it. Work whose block holds only these kinds is released by delegation as before, and nobody
is asked about its consent.

```yaml title=".mandately/classes.yml"
consent_delegated: [scope, keys]
```

### `consent_enforce`

Optional, `refuse` unless you set it. Whether a person's `release` of work whose filing lacks a part is refused: a
line its class needs ([`consent`](#consent)), or any other part its playbook's template names
([What a filing names](../../work-and-ships/who-starts-first.md#what-a-filing-names)):

- `refuse`: the release is refused, and one comment on the issue names each missing part. Said for several issues at
  once, it is refused for those that lack a part, and stands for the rest. When a consent line is among the parts, the
  person says `release` again once they are there. When only other parts are missing (a playbook, an outcome item, a
  box check), the `release` is kept: it takes effect once they are there, and a comment on the issue says so. A `hold`
  said since, or a changed `## Consent` block, drops it.
- `off`: the release stands, and the block binds as it is.

Only work that waits for a release is checked: an item released with its request works inside the request's consent,
and work that is released already, standing work and host-session work are not checked.

```yaml title=".mandately/classes.yml"
consent_enforce: refuse
```

### `consent_enforce_since`

Optional. The day `consent_enforce` began for your team. A release said on an earlier day stands, as your previous
system took it then. Without it, every release is read by `consent_enforce`.

```yaml title=".mandately/classes.yml"
consent_enforce_since: 2026-11-02
```

### `consent_fix`

The default pack names the Planner, whose agent `mand start` makes; take the line out to leave the parts to whoever
filed the request. The role whose agent adds what a request was filed without: its consent lines and
every other part its filing lacks ([What a filing names](../../work-and-ships/who-starts-first.md#what-a-filing-names)). Intake's text about the
missing parts wakes that role's agent on the request instead of a plain comment, once for each version of the filing,
while the request is not released. The agent adds them from the brief, and the work goes on from there. Nobody is asked
to paste a block. It takes one key, `role`: a role of your register, such as Planner.

```yaml title=".mandately/classes.yml"
consent_fix: {role: Planner}
```

### `format`

The layout this file is written in. A file without it is format 1. Leave it as it is: when a new version of Mandately
changes the layout, `mand upgrade --apply` rewrites the file and this number. Read more on the
[Upgrades](../../workspace-management/upgrades.md) page.

## Merge after the Reviewer's check

Read [Merge after the Reviewer's check](../../reviews/how-a-change-merges.md#merge-after-the-reviewer-s-check) on How a
change merges.

### Rounds of changes

Read [Rounds of changes](../../reviews/review-rounds.md#rounds-of-changes) on Review rounds.

## Ship on a person's word

Mandately runs your deploy when a person who holds `ship` says it on a request, once both connections write and the git
connection names your deploy workflow. Read [Shipper](../../agents-and-automation/roles/shipper.md). A class's `ship` says whose word the work
needs before it goes out:

```yaml title=".mandately/classes.yml"
classes:
  C: {name: what users see, start: release, merge: go, ship: ship}
  D: {name: internal and reversible, start: alone, merge: alone}
```

A deploy carries every change merged since the last successful deploy, and the requests they belong to. A change
belongs to the issue it names, as the [merge check](../../reviews/how-a-change-merges.md#which-issue-a-change-is-for) reads it. One that names an issue only in its description, or names none, is its
own request in your default class, and the reply for it is `ship` with its ref, such as `ship acme/api#7`. Before the
deploy starts, Mandately reads each of those requests:

1. A request in a class that ships alone goes out with the others.
2. A request in a class with a `ship` right needs that word from a person who holds it, given after its changes merged.
   A `ship` said earlier was for older code.
3. When one is missing, nothing starts. One person who holds the right gets one ask about the issue where `ship` was
   said, on its own ask issue as any ask. It names the requests that wait, and the reply is `ship all`: every request
   that waits when it is said. `ship` with keys ships only those.
4. A change on your main branch that Mandately has not read yet makes the deploy wait for the next pass, which reads
   it. Nothing goes out that these steps did not weigh.

The default pack gives A, B and C `ship: ship`; D and E ship alone. Once a day, the people who hold `ship` get one ask
that names the merged work waiting for their word. Read [The daily ask](../../work-and-ships/ships-and-the-daily-departure.md#the-daily-ask).

## Classes of work

How soon work goes, set with `class <name>`, is on [Impact classes](../../intake/impact-classes.md#classes-of-work).

## The default

The classes by name, whose word each needs, and how work gets its class are on
[Impact classes](../../intake/impact-classes.md#the-5-classes). The default pack's file:

<!-- pack: classes.yml -->

## Change it

Internal work now needs a release to start, and still merges alone:

```yaml title=".mandately/classes.yml"
classes:
  D: {name: internal and reversible, start: release, merge: alone}
```

Keep the other classes as they are. You can add a class, rename one or remove one: the classes are yours.

## Proposed changes

Read [Rules forming](../../reviews/rules-forming.md).
