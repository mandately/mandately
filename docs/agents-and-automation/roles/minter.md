# Minter

Starts a test box for a change, runs its checks there, and stops it after.

## The default

```markdown title="roles/minter.md"
---
name: Minter
does: Starts a test box for a change, runs its checks there, and stops it after.
may: [mint]
identity: mandately
---
Mandately itself does this role, as code. When a change needs checking on a running copy of your product, it starts a
test box, runs the change's checks there and posts the result on the issue. It stops the box when the work is done or
the box sits idle.
```

Mandately itself does this role, as code, so it takes no agent and no model.

How a box check runs, a person's own box and a team's Mac are on [Test boxes](../../work-and-ships/test-boxes.md).

## What it may do

| word | what the role may do |
|---|---|
| `mint` | start a test box for a change, run its checks there, and stop it after |

## Change it

Copy the file above into `.mandately/roles/minter.md` and edit it there, or retire the role. Read
[Change a role](index.md#change-a-role).
