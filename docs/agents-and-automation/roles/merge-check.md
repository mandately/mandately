# Merge check

Says on each change whether your rules let it merge now, and why.

## The default

```markdown title="roles/merge-check.md"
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
```

Mandately itself does this role, as code, so it takes no agent and no model.

How the merge check reads a change is under Reviews: [How a change merges](../../reviews/how-a-change-merges.md) and
[The Steward](../../reviews/the-steward.md).

## Which issue a change is for

Read [Which issue a change is for](../../reviews/how-a-change-merges.md#which-issue-a-change-is-for) on How a change merges.

## A class that merges on `review`

Read [A class that merges on `review`](../../reviews/how-a-change-merges.md#a-class-that-merges-on-review) on How a change merges.

## A person's own session

Read [A person's own session](../../reviews/how-a-change-merges.md#a-person-s-own-session) on How a change merges.

## What stands when a change is brought up to date

Read [What stands when a change is brought up to date](../../reviews/how-a-change-merges.md#what-stands-when-a-change-is-brought-up-to-date) on How a change merges.

## What a change is judged on

Read [What a change is judged on](../../reviews/how-a-change-merges.md#what-a-change-is-judged-on) on How a change merges.

## The Steward

Read [The Steward](../../reviews/the-steward.md#when-its-pass-counts) on The Steward.

## What else holds a change

Read [What else holds a change](../../reviews/how-a-change-merges.md#what-else-holds-a-change) on How a change merges.

## Where it asks

Read [Where it asks](../../reviews/how-a-change-merges.md#where-it-asks) on How a change merges.

## Who posts it

Read [Who posts it](../../reviews/how-a-change-merges.md#who-posts-it) on How a change merges.

## What it may do

| word | what the role may do |
|---|---|
| `check` | post the merge check on each change: whether your rules let it merge now |

## Change it

Copy the file above into `.mandately/roles/merge-check.md` and edit it there, or retire the role. Read
[Change a role](index.md#change-a-role).
