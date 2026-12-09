# Read your weekly report

Your weekly report is one week beside last week and your baseline: what merged, what got done, how long it took, and
what it cost in people's time and in money. This page says where the numbers come from and how to read a week, in the
order the report shows it. Each number's definition is on [How reports are derived](how-reports-are-derived.md).

## Where the numbers come from

A report reads the ledger for a window: by default the current week, beside last week and your baseline. Run
`mand report --last` for last week, or `--since` and `--until` for a period of your own.

Your baseline is the same numbers over your team's history before Mandately. `mand baseline` reads that history from
git and your board, records it on a ledger the same way the watch does, and measures it with the same definitions. So
a week and the baseline compare like with like. Read [The baseline](the-baseline.md).

A number with nothing to measure it from shows "not measured" and the reason, never 0. A window with nothing on the
ledger is not measured either: the ledger cannot tell a quiet week from one nobody watched.

## Open the report

In the app, open Reports, under Reports. It shows this week so far, and the week picker reads any of the 7 weeks
before it, from Monday. Its tabs are The week, Every number, More reports and By outcome.

<!-- figure: reports | Reports, The week: the three numbers beside last week and the baseline, each with the rule that counts it. -->

In a terminal, run:

```bash
mand report
```

| to read | run |
|---|---|
| last week, beside the week before it | `mand report --last` |
| one week by its number | `mand report --week 2026-W47` |
| a period of your own, beside the same length before it | `mand report --since 2026-11-01 --until 2026-11-15` |
| the numbers as data for a script of your own | `mand report --json` |

Your schedule writes the report each Friday at 09:00: the `report` job in `schedule.yml`. Flows > Loops in the app
shows it with its last and next run. Its `day` and `at` in your own `schedule.yml` move it.

## Read a week in order

1. **The three numbers.** Release to done, cost per merged change and oversight hours per merged change, each with the
   count behind it. Read them first: [The three numbers](the-three-numbers.md) says what each tells you.
2. **This week against last week.** Until the week ends on Sunday night, this week is a part week. Compare the per-week
   numbers, such as merged changes per week, not the totals.
3. **Against your baseline.** The baseline is your history before Mandately, measured the same way. A number well
   above or below it is worth a look at the issues behind it.
4. **Flow.** The work in progress at the end of the week, and the median hours in each state of your
   `lifecycle.yml`. A state whose hours grow is where work waits.
5. **What the rules said.** Each verdict of your rules, and where your team and your rules differed. A rule your team
   overrode again and again is one to change: read [Rules forming](../reviews/rules-forming.md).
6. **Delivery.** Once your ledger holds a deploy: deploys, change lead time, change fail rate and time to recover.
7. **More reports.** Changes that came back after their merge, what your team changed in how it works, and what
   Mandately's scripts did against your agents.
8. **By outcome.** For each project with work in the week: its outcome items, the run cost that serves an outcome, the
   mix of work against your intent, asks, and phases past their appetite. Shifts come first, for every project: each
   one raised by a trigger in `shift.yml`. The services you measure are in the same file, each with what it
   `measures` and its target.

## When a number says not measured

"Not measured" always comes with why, such as "No spend source is connected yet". It is never a 0. The reasons you
will meet first:

- The week has nothing on the ledger: the watch was not running, or the week has not started.
- Nothing in the week counts toward the number, such as a median of review waits in a week with no review.
- No source gives it yet, such as deploys before your git connection reads them, or cost before your runs carry a
  price. Read [Spend and budgets](spend-and-budgets.md).
- No person acted in the week, so oversight hours have nothing to count. Read [People's time](peoples-time.md).

## The rules behind it

- Each number: its definition in `core/metrics.py`, under its key, such as `core/metrics.py`
  `release_to_done_median_h`. Reports names it under each number.
- The week: `core/metrics.py` `recorded`, which says whether the ledger holds anything for it.
- When the report is written: `schedule.yml` `jobs.report`.
- The baseline beside it: `baseline.py` `capture`, and `schedule.yml` `jobs.baseline`.
