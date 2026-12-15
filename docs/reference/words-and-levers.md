# Words and levers

The words a person says on the board to decide, and the levers they move on your control issue. Who may say each is
`people.yml` `roles`, and a team's own word for one is `lifecycle.yml` `words`. The words are `core/commands.py`
`COMMANDS` and the levers `core/control.py`'s. Both are read when these docs are built, with the control the app gives
each (`cli/admin.py` `WORD_CONTROLS`), so a new word arrives here with its line.

## Every word

<!-- words -->

## The words people use

A person gives their word in a new comment on the issue or the pull request: the word alone on the first line, or the word, a colon and a note (`go: looks right`). A sentence that starts with the word decides nothing, and neither does an edited comment or an agent's.

One comment can give the word for several issues: the word, then their keys, separated by spaces or commas, on the first line (`release STK-2699 STK-2700`). It counts on each issue it names, wherever it is posted, and a note may follow after a colon. Anything else after the keys makes it a sentence again: "release STK-12 notes are in" decides nothing. `ship` may also name a change by its ref, such as `ship acme/api#7`. Mandately reads through the bold or italic your board's editor adds around a key or a comma, so `release STK-1**,** STK-2` names both issues, as do backticks around the word.

A person's `release` gets one answer on each issue it released, mentioning nobody: the word was read, the class of work it is admitted in when your `selection.yml` has a `class` table, and the consent it bound, each line of the `## Consent` block taken at the release with the block's digest. Work released already, a `release` on your control issue that names no issue, and a `release` given on your stack's page get none. In the watch week, the answer is recorded and not posted.

A person's new comment can start with one of these words and still read as a sentence, such as "release this once the tests pass". It decides nothing, and Mandately replies under it once, mentioning nobody. The reply says the comment decided nothing, quotes the words after the word that made it a sentence, and shows the form that works: `release STK-12 STK-13: your note`. An edited comment and an agent's get no reply. In the watch week, the reply is recorded and not posted.

Some teams ask for a word on an issue of its own. When `lifecycle.yml` says how such an ask issue is marked (`asks`), a word said on it counts on the issue it asks about and on each pull request its title names. See [`lifecycle.yml`](rules/lifecycle.md).

A review that passes on a pull request counts as a go when the reviewer holds the right to say go. A go counts for the commit it was given on: new commits need a new one. A path in `sensitive.yml` needs the owner's own go. A class that merges on `review` also merges once your Reviewer passes the change: see [Merge after the Reviewer's check](../reviews/how-a-change-merges.md#merge-after-the-reviewer-s-check).

## The words

### `release`

Starts work that needs a person's release. One comment can release several issues, by their keys.

### `go`

Lets a held change merge, or answers an ask for a go. It counts for the commit it was given on: a new commit needs a
new one.

### `hold`

Stops work until someone says the word again. Said on your control issue, agents get no new items until a plain
`release` there. An agent may say it too. Given as the reply to an ask for a `go` or a `ship`, it holds what that ask
asked, and the ask's own word lifts it. Read [`hold`](rules/lifecycle.md#hold).

### `ship`

Ships to users. `ship` may name changes by their ref, such as `ship acme/api#7`. `ship all` ships every request that
waits for a `ship` when you say it, wherever you say it, and work merged after the word waits for a word of its own. A
ship ask recommends it. Read [Shipper](../agents-and-automation/roles/shipper.md).

### `rollback`

After a deploy that failed, puts back the deploy before it. It may be typed as two words, `roll back`, and may name the
issues whose deploy it is for: `rollback STK-12`.

### `rollforward`

After a deploy that failed, keeps it: the fix ships with the next `ship`. It may be typed as two words, `roll forward`.

### `repin`

With `pin` in [`ship.yml`](rules/ship.md), main as it is now becomes the pin of a `ship` none of whose deploys started,
and the `ship` is asked again. Say it on the issue the `ship` was said on, or name that issue: `repin STK-12`. Only a
person says it.

### `appetite`

`appetite <n>` gives a request n more agent runs from now, and lifts its hold: `appetite 20`. Without a number it is a
sentence. Read [When a request uses its appetite](../planning/appetite-and-zoom.md#when-a-request-uses-its-appetite).

### `draft`

Before a request's release, gives it to the Planner once to draft its playbook, class, kind and consent. It starts no
work and lifts no hold. Read [The Planner's draft](../intake/write-a-request.md#the-planner-s-draft).

### `class`

`class <name>` sets the class of work of the issue it is said on, such as `class expedite`, one of `work_classes` in
[`classes.yml`](rules/classes.md): admission, the WIP and a `pause` read it. Read
[Classes of work](../intake/impact-classes.md#classes-of-work).

### `widen`

Answers the merge check's consent ask: Mandately writes the lines it names into the consent of the issue's request, as
yours. With no such ask open, it widens nothing. Read [Widen it with a reply](../intake/consent.md#widen-it-with-a-reply).

### On an incident

A person who holds `prod` in `people.yml` acts on an incident with a word on its issue, on the board or on Work >
Incidents, which says it there for you (STK-5767). The watch records each as yours, the rule `incident.word.<word>`,
and changes nothing for anyone else:

- `note: <what you found>` keeps a note on the incident.
- `triaged` marks it triaged by you, and moves it from open or waiting to triaging.
- `resolved` moves it to resolved. Whoever holds its issue is then asked to write the outcome and close it.
- `closed` closes its issue on your board as done, and the incident closes with it.
- `fix WX-59`, or a change such as `fix acme/api#12`, names its fix: the change fail rate and the time to recover
  count it.
- `incident sev2: checkout fails`, on your control issue, opens an incident. Its issue is filed for Ops with its triage
  note, as an alert's is: in the project, with the metadata and naming the triage guide of your first alerts source.

A red main's incident takes a note alone: it closes when main is green again. An issue a person filed under the
`incident` playbook takes a note and `closed`.

## The control issue

The first `mand agents push` with the board's writes on makes the control issue, tags it in the board's metadata and
finds it again by that tag, so there is nothing to name. To name another, set it in
[connections.yml](../integrations/multica.md#its-settings) (`control: ACME-1`). On Integrations, an owner can make it by hand.
A person says a word there, on a comment's first line, and the next pass of `mand watch` acts on it. Said on any other
issue, these words change nothing. In the app on your stack, Overview gives the same words: each is recorded as the person
who gave it and acts on the next pass as if said here. That pass posts a copy of the word on this issue, mentioning
nobody, so that agents read it on the board too. Read [Overview](../workspace-management/the-app.md#overview).

| word | what it does | who may say it |
|---|---|---|
| `hold` | Agents get no new items. Asks, timeouts and the merge check go on. | a person who holds `hold`: the owner, or anyone `people.yml` gives a right while it names no `hold` |
| `release` | Ends the `hold`: agents get items again. | a person who holds `release` |
| `pause` | Only expedite work starts. Runs your board queued for other work are cancelled before they start, and run again at `resume`. Runs already going finish their turn. | a person who holds `pause`, or `release` while `people.yml` names no `pause` |
| `pause until 18:00` | The same pause, until 18:00 in your team's time zone, the next 18:00 after the word. It ends on its own then, or at `resume`. | as for `pause` |
| `stop` | Nothing starts, expedite work included. Every run your board queued is cancelled before it starts, once, and runs again at `resume`. Runs already going finish their turn. | a person who holds `stop`, or `release` while `people.yml` names no `stop` |
| `resume` | Ends the `pause` or the `stop`: work starts again, and the runs they cancelled run again, except those whose issue has closed. | a person who holds `resume`, or `release` while `people.yml` names no `resume` |
| `capacity Builder 3` | The Builder role takes 3 items at once, in place of the `capacity` in its role file. `0` gives it none. | a person who holds `release` |
| `capacity Builder` | The Builder role goes back to the `capacity` in its role file. | a person who holds `release` |
| `watch` | Back to the watch week: Mandately records what the rules would decide and posts nothing. No ask, no merge check, no merge or deploy, no item given to an agent, and Claude Code's hook stays silent. | a person who holds `release` |
| `rules on` | Ends the `watch`: Mandately posts again where `connections.yml` has `writes: true`. It never turns on a connection whose `writes` is off. | a person who holds `release` |
| `adopt` | Your team adopts Mandately, once: counts and time limits start at the next pass, not at the history your ledger holds, and with `adopt: true` in `connections.yml` the board's writes go on. A second `adopt` changes nothing. Read [Adopt a ledger with history](../workspace-management/upgrades.md#adopt-a-ledger-with-history). | a person who holds `release` |
| `shift` | Starts the shift: defects and risks start first, behind expedite work, as `shift.yml` sets. Read [The shift](../work-and-ships/the-shift.md#every-setting-in-shift-yml). | a person who holds `release` |
| `shift end` | Ends the shift, also one your rules raised. What raised that one does not raise it again. | a person who holds `release` |
| `project` or `debt` | Answers the quiet period's ask: the next project, or a push on debt. The ask closes with the word, and the work starts when you release it. With no such ask open, it changes nothing. An ask posted before 10 November 2026 offers `initiative`, which reads as `project`. | the owner |
| `autogo D` | Automatic go covers the classes the level names in [`levels`](rules/classes.md#levels), here class D: its changes merge as `classes.yml` says. A change in any other class waits for a person's `go`, even inside its consent. With the default levels, `autogo D+C` covers class C too, once the box check its issue asks for with `verify` passes at the change's head ([`autogo_on_check`](rules/classes.md#classes)). `autogo off` covers no class. | a person who holds `release` |
| `autogo` | Automatic go goes back to `classes.yml`: each class merges as its row says. | a person who holds `release` |
| `autoship D` | Automatic ship covers the classes the level names in [`levels`](rules/classes.md#levels), here class D: its work ships as `classes.yml` says. A deploy that carries a request in any other class waits for a `ship` naming that request. `autoship D+C` covers class C too. `autoship off` covers no class. | a person who holds `release` |
| `autoship` | Automatic ship goes back to `classes.yml`: each class ships as its row says. | a person who holds `release` |
| `split 70/30` | Admission reads a split of 70/30 (product/harness) in place of `params.split` in `selection.yml`: while product work waits, harness work holds at most 30% of the `wip` slots. The two numbers make 100. | a person who holds `release` |
| `split` | The split goes back to `selection.yml`. | a person who holds `release` |
| `autorelease off` | The release by delegation reads `autorelease off` in place of `params.autorelease` in `selection.yml`, as its rows say of it (`autorelease_off`). `autorelease` and the classes that start alone, with a slash between them in the order of `classes.yml` (`autorelease D/E` with the default classes), turns it on for those classes (`delegation_on`). | a person who holds `release` |
| `autorelease` | `autorelease` goes back to `selection.yml`. | a person who holds `release` |
| `pot agents 300/20` | The `agents` budget's caps are 300 a month and 20 a task, in place of its `month` and `task` in `prices.yml` `caps`, from the next spend reading. A budget with one cap takes one amount: `pot actions 12.5`. Each amount is above 0 and at most 100000, and a task's is no more than the month's. | a person who holds `release` |
| `pot agents` | The `agents` budget's caps go back to `prices.yml`. | a person who holds `release` |
| `release ACME-7` or `hold ACME-7` | Acts on the issues it names only, as on any other issue. A `hold` on the control issue stands until a plain `release` there. | as for `release` or `hold` |

A role is named as its role file names it, by the file's name, or by the agent that acts as it. A role your register
lacks, or one that takes no items, is refused.

Each word is recorded on the control issue's row in the ledger, with the change in words: "Builder takes 3 items at
once, was 2." The ledger alone says what is in effect: the latest word for each. A word from someone without the right,
or in an edited comment, is recorded as refused and changes nothing. The pass line of `mand watch` says each word in
effect, and `mand health` lists each one until a later word ends it.

Your team's time zone is `timezone` in [people.yml](../workspace-management/people-and-rights.md#timezone). Without it, `pause until` reads the time on
the clock of the machine that runs `mand watch`.

Cancelling and restarting runs needs your board's writes on, `dispatch` among them. With them off, a `pause` or `stop`
still keeps new items from agents. Each run cancelled and each run started again is recorded on the control issue's row
once, so a run is cancelled once for each `pause` or `stop`, however many passes see it waiting. A cancel or a restart
your board turns away is said on the pass line of `mand watch` and tried again on the next pass.

Your own word for `hold` or `release` counts here too, as `words` maps it: `freeze: hold`. A word of your own wins over
the control issue's word of the same spelling: with `pause: hold` in `words`, `pause` is a `hold`.

### Automatic go and automatic ship

`autogo` and `autoship` narrow what [classes.yml](rules/classes.md) lets through, and never widen it. Each level is a row of
[`levels`](rules/classes.md#levels): a word and the classes it covers. A class they cover merges or ships exactly as its row
says, so a row that waits for a `go` or a `ship` still waits. A class no level names (A, B and E with the default
levels) is never covered: while either word stands, its changes wait for a person's `go` and its deploys for a `ship`,
whatever its row says. A class with [`autogo_on_check`](rules/classes.md#classes) is covered at the merge only once the box
check its issue asks for passed at the change's head. A change a person lands from their own session needs no `go` under any level. With no word
said, `classes.yml` alone decides. To let a class through for good, change its row in a pull request.

### Values set from the control issue

`split`, `autorelease` and `pot` set a value of your rules from the control issue, in place of the one in
[selection.yml](../workspace-management/how-rules-work.md) or [prices.yml](rules/prices.md#caps), from the next pass of `mand watch` until the word alone goes
back to the file. The file itself never changes: to keep a value, change the file in a pull request and say the word
alone. A `split` or an `autorelease` without a `selection.yml`, or a `pot` for a budget `prices.yml` does not have, is
refused.

## Your team's own words

A word of your own (`words` in `lifecycle.yml`) is said by whoever may say the command it stands for, until you name a role of the same name in `people.yml`. Read [People and rights](../workspace-management/people-and-rights.md#roles) for the other rights you may name.
 Settings > Company > Words holds them, and
[`words`](rules/lifecycle.md#words) in `lifecycle.yml` is the file's key.
