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

## A fix for a repeat request names its class

A [repeat request](../reference/rules/lifecycle.md#repeats) stands for a class that keeps coming back, so its fix
covers the class, not only the times the request lists. A repeated class becomes a rule row. Engine code is for a new
kind, an adapter, a reply binding or a verifier. The builder says which in one line of its end note, through `note`'s
`class_fix`:

```text
Class fix: verifier: every escape line on a code file, not only the three requests listed
```

The line opens with `rule row`, `new kind`, `adapter`, `reply binding` or `verifier`, then what it covers beyond the
times listed. Mandately refuses a pass of the work, or of any work under the request, when its commit adds lines to
your engine code (`repeats.engine` in `lifecycle.yml`) and no comment of its builder carries such a line. It counts
the lines net: those the commit adds to engine code, less those it deletes there. The builder is the work's assignee,
or the agent of a role that may `build`; a line the Reviewer, or anyone else, writes counts for nothing, and the
builder's last line is the one read. It refuses `rule row` beside engine code too, and a line that says no more than
its fix. A change of tests, docs or rules alone needs no line. Nor does a change that leaves the engine as long or
shorter: a rule row that takes engine code out passes, even where it edits a few lines around what it took out.
The review tool reads the commit with git, in the repository it runs in and the clones beside it. Where it finds the
commit in none of them, a line that names a fix other than `rule row` stands.

### Its plan names the class and a check beyond the times

Each repeat request gets two sections before anyone is asked to release it: `## The class`, what the times share
beyond themselves, and `## Done when`, a check that fails on a new time of the class
([A cause before a release](../reference/rules/lifecycle.md#a-cause-before-a-release)). Mandately refuses a pass of the
work, or of any work under the request, while either section holds only the words that ask for it. It refuses it too
while each line of the done-when names only issues the request lists: in its text, or in the comments Mandately added
with later times. A line that names no issue, or one the request never listed, is a check of the class. You word the
two sections in `repeats.sections` in `lifecycle.yml` ([`repeats`](../reference/rules/lifecycle.md#repeats)).

Where a request lacks their headings, the refusal says so, and its plan adds each under its heading. A drain, such as a
request to write back learnings, asks for no fix, so it needs neither section and its work passes without them.

## A release it checks

With `delegated_release: true` in `selection.yml` `params`, work in a class that starts `alone` waits for a release,
and the Reviewer gives it: its `reviewed: agree` on a proposal starts the work. An objection, or no answer in time,
asks the people who may say `release`. `people.yml` `release_by` names the roles whose check counts there. Read [Release after the Reviewer's check](../work-and-ships/who-starts-first.md#release-after-the-reviewer-s-check).
