# Asks

An ask is a request for a person's word, raised when a decision falls outside your rules. It is always complete:
what waits, why it needs a person, the choices, and what happens with no answer. You are asked only at the edge.

## When Mandately asks

Your rules give each event a verdict. Work that needs a person's word gets the verdict ask: a `release` to start it,
or a `go` to merge its change. Who is asked comes from `people.yml`.

In the watch week, Mandately records each ask your rules would raise, and posts nothing. Once your board connection
has `writes: true`, each ask goes to one person: the one `ask_to` in `people.yml` names for its right, else the owner.
Everyone who holds the right may still answer it. Read [`ask_to`](../workspace-management/people-and-rights.md#ask-to).

Mandately files the ask as an issue of its own, under the work it is about, titled `<issue> ask: <what>`. It is
assigned to that person, so it is in their Inbox, and the ask is its one comment. Nobody is mentioned, and the work
keeps whoever holds it. When your board refuses to assign it to them, Mandately files it unassigned, says so in its
description, and the ask's comment mentions them instead. A word said on the ask issue counts for the work. Your board
marks an ask issue as [`asks`](../reference/rules/lifecycle.md#asks) in `lifecycle.yml` says. An ask issue is not part of the work: it never keeps the
work open, and work whose change merges closes with its ask open.

The ask issue's description names the person by the name your board gives them and says where to reply. It is filed in
the status `asks.status` names, and with the metadata `asks.extra` adds, when your rules set them. Each issue key and
pull request in the ask's sentences is a link, when your board and forge offer one: not the ones in code, in the
`Reply:` line or in the issue's title. Everything Mandately itself posts on your board ends with one line, the
[`signature`](../reference/rules/lifecycle.md#signature), so a person can tell it from a colleague's comment made from the same
account.

Some asks stay on the work itself, mentioning that one person: when they hold the work already, when your board files
no issues, or when your rules mark no ask issue. An ask never starts an agent's run.

Which asks reach a person's board Inbox is a rule of yours: the rows of [`asks.reach`](../reference/rules/lifecycle.md#asks) in
`lifecycle.yml`. Each row names facts of the ask, such as the right it needs or the hold it is for, and says `inbox`
or `page`; the first row whose facts all hold decides. An ask on the page is posted nowhere. It waits on your
[Inbox](../workspace-management/the-app.md#inbox) on the stack, until someone looks. The default pack posts every ask.

For example, these rows keep a release decision on the page, and send a request held at its appetite to its person:

```yaml title=".mandately/lifecycle.yml"
asks:
  reach:
    - {when: [holds_work], then: inbox, why: a hold that stops work}
    - {when: [needs_release], then: page, why: release decisions wait on the stack}
    - {when: [], then: inbox, why: every other ask}
```

Mandately reads an ask on the page again on every pass. Once a row says `inbox`, after a `go` on the held work or a
long wait, it posts the ask then, once.

## Its shape

Every ask has the same 4 parts:

1. What waits, and why it needs a person.
2. The choices, with the one Mandately recommends first.
3. What happens with no answer.
4. The exact reply that decides it.

## Other asks

The same shape carries 5 more kinds of ask:

- A wait past its time: work that stayed in a state longer than its `timeout_h`. Read [Timeouts](../reference/rules/lifecycle.md#timeouts).
- An agent's ask: your agents raise one through Mandately's `ask` tool, which refuses an ask that is not clear. Read
  [How an agent's ask closes](#how-an-agent-s-ask-closes). An agent may also ask another agent's role your rules name,
  such as the Conductor: that ask is agent work, and no person is asked.
- A key that is due: one ask for each day a key in `keys.yml` is due to be rotated. Read [`keys.yml`](../reference/rules/keys.md).
- A request that used its appetite: it is held, and one ask names its count of agent runs. Read
  [When a request uses its appetite](../planning/appetite-and-zoom.md#when-a-request-uses-its-appetite).
- Consent: work whose `## Consent` block holds what only a person agrees to, such as a path that always needs the
  owner's go, gets one release ask that lists those lines alone. A change that needs a line its issue's consent lacks
  gets one ask, and the reply `widen` writes the line. Read [Consent](consent.md#consent-at-release).

## How an ask closes

An ask closes on the first reply that answers it, from a person who holds the right. A `release`, `go` or `ship` ask
takes its word, a word your rules read as that word (such as `expedite` for `release`), or `hold`. A `go` on a
release or a ship ask answers nothing: it is kept on the ask, which stays open. A ship ask that offers no `hold`, such
as the one for all the merged work that waits, takes `ship` alone: a `hold` there is kept the same way. An agent's `decide`
or `test` ask takes one of its replies, `hold`, or the person's own words. A word Mandately reads for something else,
such as `go` or `widen` on a look, takes none unless one of the ask's replies starts with it: it does what it does,
and the ask stays open. `hold` takes an agent's
ask of any kind, with or without its reason after it: `hold: CI is pending`. A reply takes one of the ask's replies
when it starts with it: "ok" and "ok. Three small follow-ups" take `ok`, while "ok, but change the colour" and "ok but
not yet" take none, as a comma or "but" qualifies the word. A reply counts as the ask prints it: in backticks, in bold,
or as the board's editor escapes it. A question back, a `/note` or an edited
comment leaves it open. The reply counts on the ask issue or on the work, and a reply in an ask's thread answers that
ask alone. A word said for the work on another issue counts too, such as `release` for several issues on your control
issue. Mandately reads every open ask on each pass, so an answer already on the record closes its ask. The word that raised an ask never answers it: when your `ship` leaves a deploy waiting for another, the ask waits for that other `ship`. The ledger keeps the reply, who said it and when. An ask the board did not take is posted again on the next
pass, and the ledger keeps why, in the board's own words. It is dropped when the word came another way, or the work closed first.

A `hold` that answers an ask for a `go` or a `ship` holds what the ask asked: that merge, or that deploy. A later `go`
or `ship` from a person lifts it, as the ask offered. A `hold` on a release ask, or on the work itself, holds the work
until a `release`. Read [`hold`](../reference/rules/lifecycle.md#hold).

Each reply an ask offers is heard on the issue the ask is posted on, and does there what it does on the work. A `repin`
said on an ask's own issue is for the train the ask is about: the one its `repin` reply names, such as `repin WX-12`,
else the one its question names. A `drop` said there drops the outcome items of the work the ask is about. An ask
about a filing that lacks a part closes once the issue lacks nothing, on the next pass after the edit.

An ask also closes when its work is done or cancelled. An agent's ask answered on its ask issue wakes the agent on its
work, since a reply there reaches only the person asked.

Three more replies close an ask, by your rules' `asks` keys ([lifecycle.yml](../reference/rules/lifecycle.md#asks)):

- A person closes or cancels its ask issue on your board. The ask is answered as closed, and the ledger keeps who
  closed it. Nothing moves on the work: closing an issue is no word. The merge check's ask for a change's word stays
  open: the change still waits for it.
- A no on an ask for a `go` that offers `go`, such as "not yet". The ask closes as declined, and the work stays where
  it is. An ask for another word, such as `done`, stays open: "not yet" there is a reply that answers nothing.
- `appetite <n>` or `class <name>` on a release ask. Neither releases the work.

A reply that answers nothing, such as a question back, is kept on the ask, which stays open. So is a reply that comes
after the answer, for a few days. Each tells the agent that asked, or, for Mandately's own ask, the agent your rules
name, once. A reply that is one of the ask's own replies answers through what reads that word, and tells nobody:
`done` on a step's ask closes the step, as the same reply on the step does, when the step's own person says it.

A word said on an ask issue under your control issue is for that ask alone, never for the control issue, where `hold`
stops new work. A `hold` there closes the ask when the ask offers `hold`. On the ship ask, which offers `ship all`
alone, it answers nothing. A `## Consent` block posted there counts for that ask issue alone, or
for the work an agent's ask there is about. A `ship all` on the ship ask's issue ships what waits, as before. With
the train tables in `selection.yml`, the ship ask is on the train's own issue instead, asked there alone: read
[The train's issue](../work-and-ships/ships-and-the-daily-departure.md#the-train-s-issue).

The host-session ask can take any reply: with `dismiss` in your rules' `hosts`, a reply other than `go` or `hold`
closes it and wakes nobody. Read [Host sessions](../reference/rules/lifecycle.md#hosts).

The same ask is asked once. While one is open for a person, an equal one for them, with the same first line, waits and
is posted once the first closes. An incident's ask asked again while it fires is not a second ask: it takes the place
of the one before, which closes ([connections](../integrations/alerts.md#reset-start-or-wait)).

A change asked again for its word, after a push that changes its files, is asked on the ask issue it had: opened
again if it was closed, given back to the person, with one more comment. So is a change that still waits for the word
after another ask about it closed its ask. The new ask's question opens with "Asked again", the change's latest commit
and why. It is not the question answered before, so the
[`asked_again`](../reference/rules/lifecycle.md#work-that-does-not-flow) finding leaves it alone. Read
[Where it asks](../reviews/how-a-change-merges.md#where-it-asks).

## How an agent's ask closes

The `ask` tool ends each ask it posts with the line "Asked through Mandately's `ask` tool." The watch knows the ask by
that line, whoever's Multica login posted it, so an ask from a session started by hand is recorded too. Mandately's own
asks never carry it.

While an equal ask of an agent's is open on its issue, the tool posts nothing. Once a person answered it, the agent may
ask the same question again, as an answer that was no verdict needs, such as a step to do first. The new ask then
opens with "Asked again:", who answered, their reply and when, and the tool tells the agent that answer. Its question
is not the one answered, so the [`asked_again`](../reference/rules/lifecycle.md#work-that-does-not-flow) finding
leaves it alone and still finds an ask posted again word for word.

The watch records the ask on the ledger when it reads the comment. A `release`, `go` or `ship` ask closes on its word, or
on `hold`. Its word is one of its replies, the word alone, or a word your rules read as it, such as `expedite` for
`release`. A `decide` or `test` ask closes on one of its replies, `hold`, or the person's own words, such as a `## Consent`
block. A word Mandately reads for something else, such as `go`, `release` or `widen`, answers neither unless one of
its replies starts with that word: the ask stays open. A question back, a `/note` or an edited comment leaves it open too. The reply counts on the ask issue or on the agent's issue, and a
reply in one ask's thread answers that ask alone.

The reply counts from a person it asked, or from anyone who holds its right, the owner among them. That right is
`accept` for a `test` ask and `decide` for a `decide` ask ([people.yml](../workspace-management/people-and-rights.md#roles)). The ledger keeps the reply, who gave it and
when, and `brief` tells the agent. A reply on the ask issue wakes the agent on its own issue, with one comment that
names the reply and the person, as your board names them. So does an answer given on the stack's Inbox, which your
board never sees. A word said on the ask issue counts for the work too: `brief` and `plan` read it from the board, in
the agent's own run.

A reply that answers nothing, such as a question back, is kept on the ask, which stays open. A reply that comes after
the answer is kept too, up to `tell.late_days` after it. Each wakes the agent once, as an answer does, unless
the reply already mentions the agent. A word that took none of the replies is told with the replies the ask takes, so
the agent can say them to the person. A reply on the work the agent holds starts its run by itself. Read
[asks](../reference/rules/lifecycle.md#asks).

An ask your rules keep off the board, a row of [`asks.reach`](../reference/rules/lifecycle.md#asks) that says `page`, is posted
nowhere. The fact `agent_ask` holds for every ask an agent makes, so a row can send them all to the board. The `ask`
tool keeps one on the page on the stack's ledger, where the person who decides answers it on their Inbox, and says
which row kept it. Once a row says `inbox`, the watch posts it. Where the tool's server has no stack's ledger, it posts
the ask on the board as any other, and says that too.

### Asking an agent

An agent that is stuck on something only another agent decides, such as a send-back or a new plan, asks that agent's
role with `ask`'s `to`, such as `to: Conductor`. Your rules name the roles it may ask, in `lifecycle.yml` `asks.roles`;
any other is refused, with why. The ask is agent work: it wakes that role's agent on the issue and no person is asked.
It closes on that agent's next comment on the issue, when another agent's run starts there, the asker's or another
agent's, or on a new plan for the work. A comment that `ask` or `plan` posted is the tool's, not that agent's answer: a
plan closes the ask as a new plan and wakes nobody. When that comment answers without mentioning the asker, Mandately wakes the
asker with it, in the words of a person's reply: "Conductor replied `look` on STK-12 to your ask about STK-12". An
answer that mentions the asker starts its run on the board itself, so Mandately adds no wake.

## Your board's Inbox

The owner's Inbox on your board holds asks only: an issue assigned to the owner is one that needs their word. A step
for them, host-session work and a release are rows of their [Inbox](../workspace-management/the-app.md#inbox) on the stack, never an
assignment. A step is filed with nobody assigned, and names its person. Each pass with writes on unassigns the owner
from any other open issue, unless they assigned it to themselves.

Once an ask closes, the next pass takes it off your board. Its ask issue is closed, and the person it asked leaves it
in the same step: a closed ask issue is assigned to nobody. One closed earlier that someone still holds is unassigned
once, in the same pass. Each person it asked who still holds the work issue is unassigned there, unless another ask on
that issue still waits on them, or they assigned the issue to themselves. Each person it no longer waits on is
unsubscribed from the issue, so later comments there stay out of their Inbox.

Mandately can also archive your Inbox rows on your board. It needs your own Multica token for that:

1. Make a personal access token in your Multica, and save it in a file on the server that runs your watch.
2. Name the file in `MANDATELY_INBOX_TOKENS` in `~/.config/mandately/env`. Separate several files with `:`.
3. Run `mand up` again. If it names a `setfacl` command, run it: your stack can then read the file, and nobody else.

Each pass then archives your rows on issues that no longer wait on you, and keeps the rest. An issue waits on the
owner while an ask to them is open on it, or while it is assigned to them. It waits on anyone else while their
[Inbox](../workspace-management/the-app.md#inbox) on the stack shows it, or while it is assigned to them. Your token goes to your own Multica
only, and Mandately uses it for your Inbox only.

## Fewer asks over time

When people answer the same ask the same way on 3 issues, the watch proposes a change to your rules. The owner
decides: with the default pack, the change waits for their `go`. Read [Rules forming](../reviews/rules-forming.md).

## Read more

- [Answer what waits for you](answer-what-waits-for-you.md): your asks in the app's Inbox, each reply a button.
- [Words and levers](../reference/words-and-levers.md): the words people use, and who may say each.
- [`lifecycle.yml`](../reference/rules/lifecycle.md#asks): how your board marks an issue that asks for a word.
