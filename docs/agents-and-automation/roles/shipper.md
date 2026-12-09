# Shipper

Runs the deploy of a merged change once a person says ship.

## The default

```markdown title="roles/shipper.md"
---
name: Shipper
does: Runs the deploy of a merged change once a person says ship.
may: [deploy]
identity: mandately
---
Mandately itself does this role, as code. It puts together what has merged and waits for a person's `ship`. Then it
runs the deploy, with credentials no agent holds, and records what went out.
```

Mandately itself does this role, as code, so it takes no agent and no model.

How a ship runs and the daily ask are on [Ships and the daily
departure](../../work-and-ships/ships-and-the-daily-departure.md), and what happens when a deploy goes wrong is on [Roll
back or forward](../../work-and-ships/roll-back-or-forward.md).

## What it may do

| word | what the role may do |
|---|---|
| `deploy` | run the deploy of a change once a person says ship |

## Change it

Copy the file above into `.mandately/roles/shipper.md` and edit it there, or retire the role. Read
[Change a role](index.md#change-a-role).
