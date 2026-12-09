---
name: Shipper
does: Runs the deploy of a merged change once a person says ship.
may: [deploy]
identity: mandately
---
Mandately itself does this role, as code. It puts together what has merged and waits for a person's `ship`. Then it
runs the deploy, with credentials no agent holds, and records what went out.
