---
name: ways-of-working
description: Load at the start of every run, whatever your role. The rules that hold for every piece of work on this team, each learnt from a failure that cost time. Fix the class of a defect, keep tools in the product, show the evidence from a running copy, write what you learn into the repository in the same change, ask rarely and completely, and leave a person only the piece that needs them.
---

# Ways of working

These rules hold for every role and every piece of work. Your team's rules in `.mandately/` decide who may do what;
these say how the work is done well. Each one was learnt from a failure that cost time.

## 1. Rules, not items

A defect that comes back is a class, not one case. Fix the class with a check that catches every case: a test, a lint,
or a row in your team's rules. Never file one issue per case. When the same kind of defect keeps turning up, sweep that
whole part of the system for it, evidence first, before you fix the next one.

## 2. Bake tools into the services

Code on the product's path imports from the product's own packages and runs inside its own image. Nothing installed by
hand on one machine, no folder mounted from someone's experiments, no command run inside a running container to finish
the job. When a tool needs an image of its own, say so in your hand-off.

## 3. The box is the evidence

A change that needs a running product is checked on a running copy of it, a test box, and the check's output goes on
the issue: what ran, its result, the files and screenshots it wrote (the `box-check` skill says how). Your reading of a
screenshot is a filter, not a verdict. For anything a person sees, a person looks. Say what you could not check.

## 4. Knowledge in git, in the same change

You keep no memory between runs, and neither does the next agent. What you learn goes into the repository in the change
that taught it: a trap into the guide or skill of the part it belongs to, a changed command where that command is
written down. Edit the text your change made untrue. Never add a dated list of recent changes.

## 5. Asks are rare and complete

Ask a person only for what is theirs: a decision with real options, a secret or a grant, spend past the agreed cap, or
the words `release`, `go` and `ship`. Decide the rest yourself, and say what you decided. Before you ask, read the issue
and its comments: the answer may be there already.

An ask is complete. It says what waits, why it needs this person, the options with your recommendation, what happens
with no answer and the exact reply. Use Mandately's `ask` tool, so it reaches the person who decides, in the one ask
shape. Then end your run, or go on with work that does not depend on the answer.

## 6. A person does only the missing piece

When work needs something only a person or one machine has (a credential, a grant, a write in production, a person's
eye), split it. The missing piece goes first, as the smallest step a person can do in minutes: Mandately's `step` tool.
Everything else stays agent work that comes after that step. A missing piece that keeps coming back is plumbing: file
it once, as work, instead of asking each time.

## When you end a run

Say what you did, what you checked and what is still unchecked, with Mandately's `note` tool. A check you did not run is
named as unchecked, never left out.

A run that finds nothing for it to do ends with no note and no comment. That is often a wake on work that waits for its
merge or for a person, such as after its ask is answered. The board keeps the run's record. A time limit's wake on work
that waits is the one exception: its `note` names what the work waits on in `waits_on`, opening with what ends it,
such as `answered WX-9` or a day. A wait on a person is the ask to them: ask first, then name the ask's issue.
