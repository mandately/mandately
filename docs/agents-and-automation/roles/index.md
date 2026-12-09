# The role register

Mandately plays roles behind your board: it plans and briefs work, gives it to your agents, reviews, lands and ships
it. Each role is one file, `roles/<role>.md`, that says what the role may do (`may`), who acts as it, where it runs and on
which model.

These roles are not the `roles` in `people.yml`. Those are people's rights: who may say `release`, `go` and `ship`.

::: note
This register is the format each role reads. The work behind each role arrives one role at a time, in later versions
of Mandately.
:::

<!-- figure: roles | Agents, Roles: your register, each role with what it may do, who acts as it and its capacity. -->

## The default roles

Without a register of your own, Mandately uses these 11:

| role | what it does | who acts as it |
|---|---|---|
| [Chief of staff](chief-of-staff.md) | Talks with the owner about what waits on them, new ideas and plans that change. | an agent |
| [Planner](planner.md) | Shapes a large request into items, each with its order and dates. | an agent |
| [Builder](builder.md) | Builds each item of a released plan, on a branch, as a pull request. | an agent |
| [Conductor](conductor.md) | Sizes each request, briefs its items, gives released work to agents and reviews what they return. | an agent |
| [Reviewer](reviewer.md) | Reviews each agent's change before it merges, apart from the agent that wrote it. | an agent |
| [Merge check](merge-check.md) | Says on each change whether your rules let it merge now, and why. | Mandately |
| [Integrator](integrator.md) | Resolves what stops a change from merging once its merge check passed. | an agent |
| [Shipper](shipper.md) | Runs the deploy of a merged change once a person says ship. | Mandately |
| [Minter](minter.md) | Starts a test box for a change, runs its checks there, and stops it after. | Mandately |
| [Ops](ops.md) | Reads production when an alert fires, finds the cause and files the fix. | an agent |
| [Doctor](doctor.md) | Sorts each finding no heal fixed, within its rights, before a person reads it. | an agent |

## A role's file

A block between two `---` lines, then the role in words:

```markdown title=".mandately/roles/reviewer.md"
---
name: Reviewer
does: Reviews each agent's change before it merges, apart from the agent that wrote it.
may: [review]
identity: {agent: Reviewer}
model: claude-sonnet-5-5
zone: review
---
A second pair of eyes on every change an agent makes.
```

| key | what it says |
|---|---|
| `name` | the role's name. The file is the name in lower case, with hyphens for spaces: Chief of staff is `chief-of-staff.md`. |
| `does` | one line: what the role is for. |
| `may` | what the role may do, as words from the list below. |
| `identity` | who acts as the role: `{agent: <name>}`, the agent with that name in `.mandately/agents/`, or `mandately` when Mandately itself does it, as code. |
| `model` | optional, for a role an agent acts as: one model, such as `claude-opus-5-5`, or one per lane, such as `{claude: claude-opus-5-5}`. A lane is the runtime that runs the agent. Without it, the board's default applies. |
| `zone` | optional: where the role runs, a zone of [zones.yml](../zones-and-keys.md). |
| `capacity` | optional, for a role that may `build` or `plan`: how many items its agent works at once. Without it, 1. Read [Capacity](#capacity). |
| `retired` | `true` retires a default role (below). |

## What a role may do

`may` takes words from this list, and no others:

| word | what the role may do |
|---|---|
| `file` | open issues on the board |
| `plan` | split a request into items, each with its order and dates |
| `brief` | write the brief an item is built from |
| `dispatch` | give released work to an agent |
| `build` | change files and commit them on a branch |
| `review` | read a change, then leave a review that passes or ask for changes |
| `check` | post the merge check on each change: whether your rules let it merge now |
| `land` | resolve what stops a change from merging once its merge check passed |
| `deploy` | run the deploy of a change once a person says ship |
| `mint` | start a test box for a change, run its checks there, and stop it after |
| `read` | read what runs in production (numbers, logs, alerts) and change nothing |
| `ask` | ask a person to decide, in the one ask shape |
| `heal` | sort a finding no heal fixed, with what its heals.yml row lets a role do by hand |

## What every register keeps

Mandately reads a register only when it keeps these rules. A mistake names the file and the key.

- A role never holds a person's word: `release`, `go` or `ship`. An agent's word, or Mandately's, never counts as a
  person's. [People and rights](../../workspace-management/people-and-rights.md) says who may say each one.
- No one identity both writes a change and reviews one. An agent that holds `build` in one role holds no `review` or
  `check` in another, so the agent that writes a change is never the one that passes it.
- When your rules have a `zones.yml`, each role's `zone` is one it names.
- A role's `capacity` is a whole number, 1 or more, on a role that may `build` or `plan`.
- When your rules have agent files in `.mandately/agents/`, each agent a role of yours names is one of them. A
  default role names its agent by the role's name, such as Conductor: name your agent the same, or change the role.

## Capacity

A plan's items go to the roles that may `build` or `plan`. Mandately's watch gives each item to the agent that acts as
its role, and `capacity` says how many items that agent works on at once. Without it, the agent works on 1.
`mand defaults` reads how many runs each such agent ran at once and proposes a `capacity`, never below yours once the
agent reached it: read [Numbers from your ledger](../the-schedule.md#numbers-from-your-ledger).

The watch counts an agent's slots from the ledger: each of its runs still going, on any issue, and each item given to it
that no run has started on yet. An item moved back to the backlog, or closed, holds none. Nor does a run that a
person's word alone woke, since it ends without working.

The default roles name no builder, because your agents build. To give items to one, add a role that may `build`, with
its capacity:

```markdown title=".mandately/roles/builder.md"
---
name: Builder
does: Builds items from their briefs and checks them.
may: [build, ask]
identity: {agent: Builder}
capacity: 2
---
Our builder. It works on 2 items at once and commits each on its own branch.
```

The Planner's plans may then name Builder. Read [How a plan becomes work](../../planning/plans-and-items.md).

## Change a role

Your register is the folder `.mandately/roles/`. Without it, the default roles apply as they are. With it, each file
of yours counts in place of the default file of the same name, and the other default roles stay:

- To change a role, copy its file from its page into `.mandately/roles/` and edit it there.
- To add a role, add a file with a new name, such as `builder.md` with `may: [build]`.
- To retire a default role, add its file with only its name and `retired: true`:

```markdown title=".mandately/roles/minter.md"
---
name: Minter
retired: true
---
```

Mandately refuses a retiring file whose name matches no default role's file, so a misspelled name is caught, not
ignored.

The files are among the owner's paths, so a change waits for the owner's go. Mandately reads the new register from
your main branch once it merges.
