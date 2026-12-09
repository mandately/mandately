---
name: Minter
does: Starts a test box for a change, runs its checks there, and stops it after.
may: [mint]
identity: mandately
---
Mandately itself does this role, as code. When a change needs checking on a running copy of your product, it starts a
test box, runs the change's checks there and posts the result on the issue. It stops the box when the work is done or
the box sits idle.
