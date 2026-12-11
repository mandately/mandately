# Write a request

A request is an issue on your board that asks for a piece of work. It names what the work is and what it may touch, so
a person can release it with one word and agents can do it within what was agreed. The parts it must name are your
`selection.yml` `filing` rows and each playbook's template; the lines its consent needs are `classes.yml` `consent`.

## The parts a request names

Mandately reads each part from the issue, when it is filed and each time it is edited:

| part | what holds it |
|---|---|
| project | it is in a board project |
| playbook | how the work runs, such as `change` or `epic`: the board field `playbooks.yml` `marks.playbook` names |
| class | how much it can affect: its `impact` field, a label or its first line. Read [Impact classes](impact-classes.md#how-work-gets-its-class) |
| outcome | the outcome item of its project it serves, where the project has an outcome list (its `serves` field) |
| consent | a `## Consent` block with each line its class needs |
| check | a box check of its own, where its scope covers files another issue's box check covers and that check's commands read |

A part that is missing is named in one comment on the issue. The work waits until each part is there: a `release` of
it is refused, naming each part. Read [What a filing names](../work-and-ships/who-starts-first.md#what-a-filing-names) for each part in
full.

## The kind and the playbook

The playbook says how the work runs: its phases, what each produces and the word that ends each one. The default pack
has `change` for one piece of work, `epic` for an outcome that splits into several builds, `measurement`, `incident`
and `rollout`. Read [Playbooks](../planning/playbooks.md).

The kind of work says what it counts as in reports: feature, defect, risk or debt. It is set at filing, in the board
field `playbooks.yml` `marks.kind` names, and a later change is recorded. Read
[Kinds of work](../planning/kinds-of-work.md).

You can leave both to the Planner: its draft proposes them, below.

## The consent block

The consent is what a person agrees to when they release the work: the files it may change, the keys it may use and
any other line its class needs, such as a spend. It is a `## Consent` section at the end of the description:

```markdown title="A request's description"
The orders page shows each order's delivery date.

## Consent
scope: acme/shop:src/orders/*
keys: none
```

`scope:` and `keys:` bind the work: the merge check and the runner refuse what goes outside them. A person's
`release` agrees to the whole block. Read [Consent](consent.md) for each kind of line and how a reply widens it.

## The Planner's draft

Nobody picks a request's playbook, class and kind of work by hand. When the agent of a role that may `plan` is run on
a request before its release, it calls `plan` with `draft`. It reads the request, your repository and your rules, and
proposes:

- the playbook, how the work runs: `change`, `epic`, `measurement`, `incident`, `rollout`, or one your rules add
- the class, whose word ends each phase, shown by its name
- the kind of work, what it counts as in reports. It is plain for an incident (a defect) and an epic (a feature).
  For the other playbooks the Planner proposes one and says why, and the person is asked
- the consent: the paths it may change, the keys it may use by the names `keys.yml` lists, and any other line its
  class needs, such as `spend` or `visual`

Each comes with what it was proposed from, in one line.

A draft starts on a person's word. Someone who may `release` says `draft` on the request, on your board or on the
stack's page. On its next pass, Mandately's watch gives the request to the Planner once: it assigns the request to the
Planner's agent, within its capacity, and the run drafts it. This is the one exception to the rule that only released
work goes to an agent. A `draft` starts no work and lifts no hold. The run leaves the request's status as it is, and an
agent's move to your start state after a `draft` starts nothing: the request still waits for a person's `release`.

Mandately refuses a `draft`, and says why, when the issue is not a request (a build carries its request's consent), when
it is released, closed or assigned already, or when it was drafted or given to the Planner before. Until a draft
comes, a release starts the work with the consent its description holds.

The draft is one comment on the request:

```text title="the draft on WX-7"
Draft for WX-7, for a person who may release to confirm:
Playbook: change. From: one piece of work in one lane
Class: C (what users see). From: the orders page changes
Kind: feature, asked. From: it adds something shop owners asked for

Nobody picks these by hand: a person who may release confirms them or edits them, on the issue page or in a comment, and then they bind.

## Consent
scope: acme/shop:src/orders/*
keys: none

Drafted through Mandately's `plan` tool.
```

The watch keeps the draft on the ledger, and the issue page shows it as a form. An agent's consent block binds
nothing. A person who may `release` confirms the draft or edits it first, then says `release` with it: on the issue
page with **Confirm and release**, or in a comment on the board that says `release`, then the `## Consent` block,
then their values under `## Draft confirmed` (`playbook:`, `class:` and `kind:` lines). On its next pass the watch
records the release, takes their block as the request's consent and sets the class, playbook and kind they gave. The
same comment from someone who may not release binds nothing, and its `release` is refused.

`plan` refuses a draft, with the reason, and posts nothing when the request is released already, a person confirmed
its draft already, the playbook or class is not in your rules, a kind contradicts a plain playbook, a path is no
`<repository>:<path>`, a key is not in `keys.yml`, the consent lacks a line its class needs, or the text looks like it
holds a credential.

## New work an agent files

An agent that finds new work, such as a follow-up, a defect or a request of its own, files it with `plan` and
`request`, from its run on the issue where it found it. The call gives the new issue's title and brief, its class, and
its consent: every path the work will change, the keys it will use (`[]` for none), and every other line its class
needs or the work will need, such as a spend. `plan` writes the `## Consent` block into the new issue's description,
so the work carries it from its filing, and a person's `release` agrees to it as filed. Nobody is asked to paste a
block later.

`plan` refuses the filing, with the reason, and files nothing, when a line its class needs is missing (read
[`consent`](../reference/rules/classes.md#consent)), the class is not in your rules, a path is no `<repository>:<path>`, a key is not
in `keys.yml`, the brief has its own consent heading, or the text looks like it holds a credential. Where your rules
name a [deputy](../workspace-management/people-and-rights.md#deputy), it also refuses a path that covers one only a person answers
for and reaches past it, such as `src/*` over a [`never_deputy`](../reviews/the-owners-paths.md#never-deputy) path, unless a `scope:`
line of the brief names that path: the reason names the line to narrow.

The new issue has no parent. It starts in the board status of your first request state, where your board's connection
takes a status, with metadata `impact` set to its class and any marks the call gives, such as `size`. What happens next
is in [Consent at release](consent.md#consent-at-release).

## Read more

- [How work comes in](how-work-comes-in.md): where a request is filed, and what happens after.
- [Consent](consent.md): each line of the block, and what checks it.
- [Impact classes](impact-classes.md): whose word each class needs.
