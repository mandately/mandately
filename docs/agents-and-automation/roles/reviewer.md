# Reviewer

Reviews each agent's change before it merges, apart from the agent that wrote it.

## The default

```markdown title="roles/reviewer.md"
---
name: Reviewer
does: Reviews each agent's change before it merges, apart from the agent that wrote it.
may: [review]
identity: {agent: Reviewer}
model: claude-sonnet-5-5
---
A second pair of eyes on every change an agent makes. It reads the change and the issue it serves, then passes it or
asks for changes, with Mandately's `review` tool. It never changes code, so the agent that writes a change is never
the one that passes it. On a class that merges on `review`, the merge check asks it about each new commit. A commit
Mandately told the builder carries files outside its issue in a board runtime's own commits is not passed: it asks for
changes, since the Lander does not land it.
```

An agent acts as it: the one named Reviewer in `.mandately/agents/`. It runs on `claude-sonnet-5-5` unless your file names another model.

## How it reviews

Read [How it reviews](../../reviews/the-reviewer.md#how-it-reviews) on The Reviewer, under Reviews.

## What it may do

| word | what the role may do |
|---|---|
| `review` | read a change, then leave a review that passes or ask for changes |

## Change it

Copy the file above into `.mandately/roles/reviewer.md` and edit it there, or retire the role. Read
[Change a role](index.md#change-a-role).
