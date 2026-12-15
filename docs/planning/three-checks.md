# Three checks

Three checks run on every plan change. Each time an agent's plan changes, Mandately checks it against what you asked
for. A plan that passes asks nothing. A plan that fails one brings you in, once, with an ask.

The rules this page reads: the 3 checks and which one asks first, `checks` in
[`playbooks.yml`](../reference/rules/playbooks.md#checks), and each project's outcome list, its `## Outcomes` block (read
[Projects and outcome lists](projects-and-outcome-lists.md)). Each finding is on the ledger with the rule
`checks.<name>`, such as `checks.live_path`.

## Every item serves the outcome

Every item serves an outcome you wrote down. An outcome is a person's word: an issue you filed or released, or the
outcome list of the project it sits in. Only a person changes the outcome list.

You are asked when:

- an agent starts work of its own that no person filed or released
- a planned item names no item of the outcome list. No agent gets it until you say `release` on it. An item that
  names one starts with its request's release
- a plan change cancels every item that served an outcome item. `release` lets the plan go on and keeps the list as
  agreed. `drop` takes those items off the list. An outcome item no item of this plan served is not asked about: the
  Projects page shows it with no path. Nor is one whose items your board marked duplicates of other work, while an
  open issue of the project serves it
- the outcome list changed after you released the work. Your board does not record who edited it. You are asked
  once for the project, however many requests carry the list, and one `release` agrees the new list for all of them.
  A change made on your stack's Projects page is recorded as its person's word, and asks nothing

Standing work, such as an incident, serves without a word.

## Every outcome item has a live path

Each outcome item is done, in work, or waiting. A wait needs an owner and a day it should pass. The owner is a person, an
agent or a role, an open issue, or main's state.

You are asked when:

- a wait names no owner, such as "Parked: until 2026-11-20"
- its day has gone by, and it still waits
- the issues it waits on closed, and it still waits

## Building waits only on building

A build may wait on another build, on main's state, on a person's word at an exit, or on a measurement whose bar was set
before it ran.

You are asked when a build waits on anything else: a ship, a measurement with no bar, or someone outside your team.

## What you see when one fails

An ask, on the issue it is about. It mentions the people who hold `release`, and says what was found, the rule, your
choices and what happens with no answer. Here, WX-14 waits on WX-12, a rollout:

```text title="the ask on WX-14"
ASK (release): WX-14 waits on the ship WX-12. Should it build now instead?
WX-14 builds, and it waits on WX-12, which is a ship. (checks.build_waits_on_building@ed467090)

Options:
- build it now and keep it switched off until the ship: this ask closes (recommended)
- `release`: WX-14 waits for the ship, and nobody is asked again about this wait
- `hold`: WX-14 stays where it is until someone says otherwise

If no answer: WX-14 waits for the ship. Nobody is asked again about this wait.
Reply: build it now and keep it switched off until the ship or `release` or `hold`.
```

The first choice is a change on your board: take the wait off WX-14. When a later pass finds the wait gone, the ask
closes. `release` keeps the wait as it is, and `hold` stops WX-14 until a later word.

The same finding never asks twice. A changed one asks again. Each finding is on the ledger, in the watch week too. Asks
reach your board once your rules are on, and a finding from the watch week is asked then if it still holds.

## Read more

- [Three checks on every plan change](../reference/rules/playbooks.md#three-checks-on-every-plan-change): each check in full, and
  which one asks when 2 see the same gap.
- [Where the waits come from](../reference/rules/playbooks.md#where-the-waits-come-from): the first lines and metadata a wait is
  read from.
- [Projects on your board](projects-and-outcome-lists.md#projects-on-your-board): how to write a project's outcome list.
- [Ask](../intake/asks.md): the shape every ask takes.
- [Events past their expected pass](../insights/how-reports-are-derived.md#events-past-their-expected-pass): the report's line for waits that
  should have passed by now.
- [Builds waiting on a rollout or an outside party](../insights/how-reports-are-derived.md#builds-waiting-on-a-rollout-or-an-outside-party): the
  report's line for builds that wait on more than building, and for how long.
