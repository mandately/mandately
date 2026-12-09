# The baseline

Your baseline is your team's history before Mandately, measured with the same definitions as every week after it. So
a week beside the baseline compares like with like. `baseline.py` `capture` measures it, and the schedule's `baseline`
job runs it for you.

## What it measures

The baseline reads the last 90 days from git and your board. It records each event on your ledger the way the watch
does, with what your rules would have said about it, each event once. Then it measures that window with the
definitions of `core/metrics.py`: every number of [How reports are derived](../reference/report-measures.md).

A new board has no history, so the baseline reads git alone. Two numbers often have no source in your history, and
the baseline says why:

- Cost per merged change: "No spend source is connected yet, so model and agent costs are not on the ledger."
- Deploys: "Git shows merges, not deploys. Deploys need your release history, which is not connected yet."

Any other number with nothing in the window to count says "Nothing happened in this period to measure it from."

## Measure it

With Mandately's stack, you run nothing. The stack measures your baseline once your rules are on main and none is
recorded, and tries again every hour if that failed. Without the stack, your schedule's `baseline` job does the same on
its machine.

To measure it yourself, in the checkout of the repository that holds your rules:

```bash
mand baseline
```

It takes a few minutes per month of history. Once a baseline is recorded, it stays the reference, and the job
does nothing more: its row in `schedule.yml` says `unless: recorded`.

| to | add |
|---|---|
| measure another window than the last 90 days | `--days 180`, or `--since` and `--until` |
| measure again over a baseline already recorded | `--replace` |
| keep to a number of calls to GitHub | `--budget 2000` |
| measure only while none is recorded, as the schedule's job does | `--if-none` |

## Measure again

On Reports in the app, your baseline's card says when it was measured and over what window. Measure again asks the
schedule's `baseline` job to run now, and needs `release` in `people.yml`.

<!-- figure: reports-baseline | Reports, your baseline: when it was measured, over what window, and Measure again. -->

The job's scheduler measures your history again on its next beat and replaces the baseline, as
`mand baseline --replace` does in a terminal. Until the run ends, the card says who asked and when, so nobody asks
twice. After it, the card shows the new window and who asked, and your ledger keeps the run with both.

On Mandately's stack, the watch service measures the baseline itself and takes Measure again within a minute, once.
While that service is stopped, or busy for over 5 minutes, the page says so and keeps nothing.

## Where it is kept

The baseline is `baseline.json` in the folder `mand` keeps beside the ledger, `~/.local/share/mandately/<owner>-<repo>/`
unless you set `$MANDATELY_HOME`. What it read is on your ledger too, so the watch carries on from where the baseline
ended, and nothing is recorded twice.

## The rules behind it

- What it measures: `baseline.py` `capture`, with each number's definition in `core/metrics.py`.
- When it runs: `schedule.yml` `jobs.baseline`, every hour, `unless: recorded`.
- Measure again: `core/queue.py` `ask`, as a Run now on the `baseline` job, by a person who holds `release` in
  `people.yml`.
