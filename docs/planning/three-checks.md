# The plan's check

Each time an agent's plan changes, Mandately checks it against what you asked for: every item serves the outcome. A plan
that passes asks nothing. A plan that fails brings you in, once, with an ask.

The rules this page reads: each project's outcome list, its `## Outcomes` block (read
[Projects and outcome lists](projects-and-outcome-lists.md)). Each finding is on the ledger with the rule
`checks.serves_outcome`.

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

## What you see when it fails

An ask, on the issue it is about. It mentions the people who hold `release`, and says what was found, the rule, your
choices and what happens with no answer. Here, an agent started WX-14, which it filed itself:

```text title="the ask on WX-14"
ASK (release): WX-14 started, and it serves no outcome. Is it work you want?
agent-builder filed WX-14 and it started, and no person filed or released it or an issue above it. No standing row names it. (checks.serves_outcome@ed467090)

Options:
- `release`: WX-14 is work you asked for, and it goes on
- `hold`: WX-14 stops until someone says otherwise (recommended)

If no answer: WX-14 goes on as it is. Nobody is asked again about it.
Reply: `hold` or `release`.
```

The same finding never asks twice. A changed one asks again. Each finding is on the ledger, in the watch week too. Asks
reach your board once your rules are on, and a finding from the watch week is asked then if it still holds.

## A wait asks nobody

An item that waits is not asked about. Its wait names what ends it, such as another issue's close or a day, and Mandately
ends it when that happens. Read [Waits](../reference/rules/lifecycle.md#waits).

## Read more

- [The check on every plan change](../reference/rules/playbooks.md#the-check-on-every-plan-change): the check in full.
- [Projects on your board](projects-and-outcome-lists.md#projects-on-your-board): how to write a project's outcome list.
- [Ask](../intake/asks.md): the shape every ask takes.
