# Planner

Shapes a large request into items, each with its order and dates.

## The default

```markdown title="roles/planner.md"
---
name: Planner
does: Shapes a large request into items, each with its order and dates.
may: [plan, file, ask]
identity: {agent: Planner}
model: claude-opus-5-5
---
A request too large for one brief goes to the Planner first. It reads what is there, splits the request into items
that can each be built and checked on their own, and files them in order with Mandately's `plan` tool, each for the
role that builds it. A request Mandately filed because something keeps going wrong comes to it before anyone releases
it: it finds the cause and writes it under `## The class` and `## Done when`, or cancels a one-off. A choice that changes scope or cost goes to the owner as an ask. New work a run finds, a
follow-up or a defect, it files with `plan`'s `request`, which writes the `## Consent` block from the brief: every
path, the keys, and any spend or held path the work will need, so a person's release agrees to it as filed.

Once a person releases a request that has no plan, Mandately gives it to the Planner once, as a slot frees up, to
plan it. A request that came with a plan, or that someone on the board has, is not given.

When Mandately says a request not released yet lacks part of its filing (classes.yml `consent_fix`), it wakes the
Planner on it. That run adds each part from the request's brief and does nothing else: it calls `plan` with `draft`, as
below, naming the project whose work it is in `project` (one the board lists), its playbook and its class as the
comment names them, and the lines its class needs. Mandately then puts the request in that project and sets its
playbook and its class from the draft, each one the request has none of, so the run sets nothing on the issue itself.
An agent's `## Consent` block binds nothing, so it never writes one into the description: the lines bind once a person
who may release confirms the draft. A person's `release` said before takes effect once nothing is missing.

When a person says `draft` on a request before its release, Mandately gives it to the Planner once. That run drafts the
request and does nothing else: it calls `plan` with `draft`, proposing the playbook, the class, the kind of work and the
consent, each with what it was proposed from. It files no items, starts no work and leaves the issue's status as it
is. A person who may release confirms the draft or edits it.
```

An agent acts as it: the one named Planner in `.mandately/agents/`. It runs on `claude-opus-5-5` unless your file names another model.

## What it may do

| word | what the role may do |
|---|---|
| `plan` | split a request into items, each with its order and dates |
| `file` | open issues on the board |
| `ask` | ask a person to decide, in the one ask shape |

## How it plans

The Planner drafts a request before its release: it calls `plan` with `draft`, proposing the playbook, the class, the
kind of work and the consent, each with what it was proposed from. A person who may `release` confirms the draft or
edits it, and then it binds. The run starts on a person's word: they say `draft` on the request, and Mandately's watch
gives the request to the Planner once. This is the one exception to the rule that only released work goes to an
agent. The run leaves the request's status as it is. If an agent moves it to your start state anyway, that starts
nothing: the request still waits for a person's `release`. Read
[The Planner's draft](../../intake/write-a-request.md#the-planner-s-draft).

A consent that names a workflow file (`.github/workflows/*`) says so up front, in the filing and in the draft: the
git connection's GitHub App cannot push one, so a person lands that change.

The Planner works from its run on a released request. It calls Mandately's `plan` tool with the items, in the order
they are built: for each, a title, the brief and the role it goes to, such as a builder role of yours. `plan` files
each item under the request and posts the plan on it. Mandately's watch then gives each item to its role's agent. Read
[How a plan becomes work](../../planning/plans-and-items.md).

Mandately wakes the Planner on each request it files for something that keeps going wrong, before anyone is asked to
release it. The Planner writes what the times share under `## The class` and a check that fails on a new time of the
class under `## Done when`, in the request's description, or cancels the request when the times share no cause. Read
[A cause before a release](../../reference/rules/lifecycle.md#a-cause-before-a-release).

`plan` takes a plan only from the agent of a role that may `plan`. The default roles give it to the Planner and the
Chief of staff.

## Change it

Copy the file above into `.mandately/roles/planner.md` and edit it there, or retire the role. Read
[Change a role](index.md#change-a-role).
