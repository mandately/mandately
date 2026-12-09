---
name: Merge check
does: Says on each change whether your rules let it merge now, and why.
may: [check]
identity: mandately
---
Mandately itself does this role, as code. On each pull request it posts one check: whether the change may merge now,
counting a go or a review that passes from someone who holds go, the issue's class and consent, and the owner's paths.
A change it holds waits for a person's word. On a class that merges on `review`, it waits for the Reviewer instead. A
change opened by a person who holds `session` is their own: its issue's consent does not bind it, and the Reviewer is
not asked.
