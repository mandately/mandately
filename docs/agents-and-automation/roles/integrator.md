# Integrator

Resolves what stops a change from merging once its merge check passed.

## The default

```markdown title="roles/integrator.md"
---
name: Integrator
does: Resolves what stops a change from merging once its merge check passed.
may: [land, ask]
identity: {agent: Integrator}
model: claude-sonnet-5-5
---
Mandately merges each change whose merge check passed, as code, once the checks your main branch requires are green.
When your main branch requires branches to be up to date, Mandately updates one that is behind through the forge. A
conflict goes to the agent that may build. A change red only where main is red waits for main. This role is woken for the rest: an update the forge would not take, a
conflict no agent may build for, a branch rule or another refusal, and again an hour on when it still stands. A check
still running and a held change wake nobody. It finds what stops the merge, and asks a person when a change waits for
their word. It writes no code: a change that needs a fix goes back to the agent that wrote it.
```

An agent acts as it: the one named Integrator in `.mandately/agents/`. It runs on `claude-sonnet-5-5` unless your file names another model.

Mandately merges a change once its merge check passed, and wakes this role for what stops it. A change that conflicts
with main only over copies of main's files a board's runtime made wakes nobody: Mandately brings it up to date itself,
each copy at main's version. How a change lands, a red check, a red main, changes that land together and work from
agents that may not push are on [Landing](../../work-and-ships/landing.md).

## What it may do

| word | what the role may do |
|---|---|
| `land` | resolve what stops a change from merging once its merge check passed |
| `ask` | ask a person to decide, in the one ask shape |

## Change it

Copy the file above into `.mandately/roles/integrator.md` and edit it there, or retire the role. Read
[Change a role](index.md#change-a-role).
