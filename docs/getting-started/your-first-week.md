# Your first week

For the first week, Mandately only watches. It records what your rules would decide beside what your team did, and
changes nothing on your board or in git. At the end of the week, you read what it recorded, and decide when to turn
your rules on.

The rules this page reads:

- `writes` in [`connections.yml`](../integrations/multica.md#its-settings): `false` for the watch week.
- The `report` job in [`schedule.yml`](../agents-and-automation/the-schedule.md#the-jobs): the day your report runs.

## What the watch records

Each pass of the watch reads every new event on your board and in git: an issue filed or released, a pull request, a
review, a merge, a person's word. It records each one on your ledger with what your rules say about it: whose word it
needs, and whether your team did the same. Nothing is posted, and nobody is asked.

Your baseline is measured once, from the last 90 days of git and your board, so every report has your own history
to compare against. Overview shows the day of the week, and what your rules would have asked:

<!-- figure: overview | Overview in the watch week: the day of 7, and the decisions your rules would have asked a person for. -->

## What a report shows

Your schedule runs the report every Friday, and `mand report` shows it any time. Reports, in the app, shows the
same week beside the week before it and your baseline, read from the same ledger.

- Your measures for the week, beside last week and your baseline: merged changes, issues done, release to done and
  the others. Until the week ends on Sunday night, this week is a part week, so compare the per-week measures. A
  week with nothing on the ledger shows "not measured".
- Flow: work in progress and the time in each state, for the same three.
- Delivery, once deploys are on the ledger: deploys, change lead time, change fail rate and time to recover. Every
  deploy that succeeded counts, as in DORA, including one that repeats the commit before it; the report says how
  many did.
  When your source holds deploys only from a later date than the window's start, deploys per week counts from that
  date, and the report names it.
- What your rules said, and where your team and your rules differed: for each rule, how many times and on how many
  issues or changes. Work started again after a pause is judged again, so one issue can count more than once.
- The changes that came back after their merge, what your team changed in how it works, and what Mandately's scripts
  did against your agents.
- By the outcome layer's rules, for each project with work in the week: the outcome items of its outcome list, the run
  cost that serves an outcome, the mix of work against your intent, shifts, waits, asks and rework. Read
  [By the outcome layer's rules](../insights/how-reports-are-derived.md#by-the-outcome-layer-s-rules).
- Agents' runs: a run that a person's word woke has nothing to do, so the ledger marks it and every count of runs
  leaves it out. Its cost, if it spent any, stays in the cost per merged change.

A number with nothing to measure it from shows "not measured" and the reason, never 0. Oversight hours count the
answers, steps and reviews people gave, each up to a cap, by the rule in [People's time](../insights/peoples-time.md).

[How reports are derived](../insights/how-reports-are-derived.md) gives each number's definition.

## Decide when to turn your rules on

Read where your team and your rules differed, rule by rule. Each difference is one of two things:

- **Your rules would have asked, and your team decided alone.** If a person should decide that work, the rule is right,
  and turning it on brings the ask. If not, change the rule by pull request, so it leaves that work to your team.
- **Your rules would have let it go, and your team stopped it.** Add the path to `go_paths`, or raise the work's
  class, so the rule asks next time.

When what is left is what you want a person asked about, turn your rules on: read
[Turn your rules on](turn-your-rules-on.md). There is no deadline: the watch goes on recording until you do.

## Try it first

Rehearse on your machine without touching your main branch. A rehearsal keeps its own ledger, apart from the real one.

```bash
mand init --no-push
git switch mandately/init
mand watch --once --unmerged --since 2026-11-09
mand report --unmerged
```

Pick a `--since` date a few days back. To answer the questions from a file, for a script, see `mand init --help`.
