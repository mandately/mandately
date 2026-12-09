# The three numbers

Three numbers tell you how your team works with its agents: release to done, cost per merged change and oversight
hours per merged change. Each one shows this week, last week and your baseline, with the count behind it. They are the
numbers `core/metrics.py` `HEADLINE` names, the first a team reads.

## Where you read them

On Overview in the app, under the status card; the page's header says when they were read: "As of 14:05."

<!-- figure: overview-numbers | Overview, the three numbers: a tile each with this week, the change from last week and the baseline. -->

The same three are at the top of Reports, and on the Headline numbers page in Grafana. In a terminal, run:

```bash
mand headline
```

It takes the same window as `mand report`: this week unless you add `--last`, `--week`, or `--since` and `--until`.
Below the three numbers, it prints the outcome layer's lines the report shows. Add `--json` for the numbers as data.

## What each one says

| number | what it counts | read it as |
|---|---|---|
| Release to done | For each issue done, the hours from its go-ahead to done: the latest `release` before done, else the move into your start state. The median. | How long work takes once a person said to start it. |
| Cost per merged change | The window's spend over its merged changes: your bills and seats, else your agents' runs at the prices in `prices.yml`. | What one change cost in money, never counted twice. |
| Oversight hours per merged change | The time people spent answering asks, doing their steps and reviewing changes, each act up to a cap, over the merged changes. | How much of your team's time one change took. |

Each definition in full, with what it leaves out, is on How reports are derived:
[release to done](../reference/report-measures.md#release-to-done-median-hours),
[cost per merged change](../reference/report-measures.md#cost-per-merged-change) and
[oversight hours per merged change](../reference/report-measures.md#oversight-hours-per-merged-change).

## Read them with their counts

A median of 2 issues says less than a median of 60, so each number shows the count it is over. For release to done,
that is the issues done with a go-ahead. For the other two, it is the merged changes.

A number with nothing to count shows why, never a 0:

- Release to done: no issue was done in the window after a go-ahead.
- Cost per merged change: nothing merged, or no run, bill or seat has a price. While a run has no price, the cost is a
  lower bound, and the number says so. Read [Spend and budgets](spend-and-budgets.md).
- Oversight hours: nothing merged, or no person answered an ask, closed a step or reviewed a change in the window.
  Read [People's time](peoples-time.md).

Your baseline is the same three over your history before Mandately. Until it is measured, Overview and Reports show
this week and last week alone. Read [The baseline](the-baseline.md).

## The rules behind them

- Which three: `core/metrics.py` `HEADLINE`. No rules key changes them.
- Release to done: `core/metrics.py` `release_to_done_median_h`, with the start state of your `lifecycle.yml`.
- Cost per merged change: `core/metrics.py` `cost_per_merged_change`, with the prices of `prices.yml` `models` and
  the seats of `prices.yml` `subscriptions`.
- Oversight hours: `core/metrics.py` `oversight_hours_per_merged`, with its caps in `core/metrics.py`
  `OVERSIGHT_CAPS`, Mandately's own default.
