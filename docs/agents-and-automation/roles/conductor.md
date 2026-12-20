# Conductor

Sizes each request, briefs its items, gives released work to agents and reviews what they return.

## The default

```markdown title="roles/conductor.md"
---
name: Conductor
does: Sizes each request, briefs its items, gives released work to agents and reviews what they return.
may: [brief, dispatch, review, ask]
identity: {agent: Conductor}
model: claude-opus-5-5
---
The one who runs the board's work. It sizes each request and writes the brief each item is built from. A request one
worker builds alone is planned onto itself, its one item the request's own key, with nothing filed; it files items
only for a second worker or a later stage. For a repeat request that asks for a fix, the plan writes `## The class`
and `## Done when` into the request's description before any build. Once a person
releases the work, Mandately's watch gives each planned item to its role's agent, as slots free up. When the agent is
done, the Conductor reviews the change against the brief, and only then does the change go on to land. It never
writes a change itself. A builder's ask with `to: Conductor` is answered by its next comment. When that answer leaves
no decision open, the Conductor moves the work too. An issue it now waits on goes in its `after`, and the work goes
to `todo`. With nothing to wait on, the work goes back to the state it left. Blocked work with no open ask stands
still, and the watch names it. Woken by a time limit on work that waits, it records what the work waits on in its
`note`'s `waits_on`, opening with what ends it (an ask answered, an issue released, closed or merged, its code live, or
a day or a time in UTC), so nobody is asked meanwhile. A wait on a person is the ask to them: ask them first.
```

An agent acts as it: the one named Conductor in `.mandately/agents/`. It runs on `claude-opus-5-5` unless your file names another model.

## What it may do

| word | what the role may do |
|---|---|
| `brief` | write the brief an item is built from |
| `dispatch` | give released work to an agent |
| `review` | read a change, then leave a review that passes or ask for changes |
| `ask` | ask a person to decide, in the one ask shape |

## When it reviews first

The Conductor and the Reviewer may both review. To have the Conductor review each change against the brief first, and
the Reviewer review its code after, give each a review step in `lifecycle.yml`, in that order:

```yaml title=".mandately/lifecycle.yml"
request:
  passed: approved
  states:
    in_review: {owner: reviewer, review: {by: [Conductor]}}
    reviewed: {owner: reviewer, review: {by: [Reviewer]}}
    approved: {owner: team}
```

The Conductor's pass moves the work to `reviewed`, and the change merges once the Reviewer passes it too. Remove the
`reviewed` row, and the Conductor's review is the one that counts. Read
[Review steps](../../reference/rules/lifecycle.md#review-steps).

## Who gives the work to agents

The `dispatch` word names what the Conductor answers for: released work reaches the right agent. Mandately's watch
does the admitting and the assigning. Each pass gives a released request with no plan to the role that plans it, and a
planned item to its role's agent once the item is released, the items it waits on are closed and the agent has a free
slot. Read
[How a plan becomes work](../../planning/plans-and-items.md) and [Capacity](index.md#capacity).

## Change it

Copy the file above into `.mandately/roles/conductor.md` and edit it there, or retire the role. Read
[Change a role](index.md#change-a-role).
