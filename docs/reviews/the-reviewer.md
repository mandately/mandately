# The Reviewer

A second pair of eyes on every change an agent makes. The Reviewer reads the change and the issue it serves, then
passes it or asks for changes. It never changes code, so the agent that writes a change is never the one that passes
it.

The rules that make an agent the Reviewer: its role file, `roles/reviewer.md`, says `may: [review]`, and `people.yml`
lists its agent under `agents`. `people.yml` `review_by` names the roles whose review counts, and `classes.yml` `merge`
set to `review` lets a class merge on the Reviewer's pass alone. The role's file as the default pack ships it is on
[Reviewer](../agents-and-automation/roles/reviewer.md) in your role register.

## Change it in the app

Agents > Roles opens the Reviewer's role file: change its agent or its model, and open the pull request. Settings >
Company, under People, holds `review_by` and `release_by`. Each change is one line of a rules file, opened as a pull
request.

## Who acts as it

An agent acts as it: the one named Reviewer in `.mandately/agents/`. It runs on `claude-sonnet-5-5` unless your file
names another model.

## How it reviews

On a class that merges on `review`, the merge check asks the Reviewer on the change's issue, once for each new commit.
The request starts the Reviewer's run. The Reviewer posts its review with Mandately's `review` tool: `pass`, or
`changes` with its findings. The merge check counts it only from this role's agent, as `people.yml` lists it under
`agents`, and only at the change's latest commit. Read [Merge after the Reviewer's
check](how-a-change-merges.md#merge-after-the-reviewer-s-check).

After the rounds of changes your rules allow, the check asks a person instead of the Reviewer. Read
[Review rounds](review-rounds.md).

## Pass work with nothing to land

Some work changes no file: a read, a replay, a check of numbers. Its builder hands it in with no commit, so no change
names it and no merge closes it. The Reviewer passes it with the `review` tool and `lands: none`, which posts this line
on the issue:

```text
Review passed with nothing to land.
```

The work closes once nothing on it is open: a sub-issue, a person's step, an ask, a run. Its close note names the
review. If an earlier review passed the work at a commit, give that commit as `sha`. The line then names it, and the
earlier pass stops waiting for that commit to land. The pass counts only from the Reviewer, while the work is still in review where it was handed in. A later
hand-in, or a later review, takes it away.

Mandately refuses the pass while something of the work lands: a change that names the issue is open, or a builder's
branch of it ended their latest run with a commit main lacks. Review that at its head instead. Work in review that no
change names, whose review run ended without such a pass or a send-back, is found by `mand health` as work no person
moves, and its heal asks your Conductor to pass it with nothing to land or send it back. Read [Close on landing](../reference/rules/lifecycle.md#close-on-landing).

## A release it checks

With `delegated_release: true` in `selection.yml` `params`, work in a class that starts `alone` waits for a release,
and the Reviewer gives it: its `reviewed: agree` on a proposal starts the work. An objection, or no answer in time,
asks the people who may say `release`. `people.yml` `release_by` names the roles whose check counts there. Read [Release after the Reviewer's check](../work-and-ships/who-starts-first.md#release-after-the-reviewer-s-check).
