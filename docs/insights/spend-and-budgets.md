# Spend and budgets

What your agents' work costs, and what each budget may spend. Each run's usage becomes its cost at the prices in
`prices.yml` `models`. Each budget in `prices.yml` `caps` is read against its cap once a day. You are asked once
when a budget nears its cap, never on every run. The settings themselves are on [prices.yml](../reference/rules/prices.md).

## Where you see it

On Spend, under Reports in the app: each budget this month, its pace and its cap, the bills by key, the tasks over
their cap and the runs without a cost. Every row names the rule that decides it, such as `prices.yml caps.agents`.

<!-- figure: spend | Reports, Spend: each budget this month against its cap, with the rule that sets it. -->

A budget past its cap is also a line of [What needs you](what-needs-you.md), with Spend to open it, and in
`mand health`. Cost per merged change, one of [the three numbers](the-three-numbers.md), counts the same spend.

## What a run costs

Each run your board reports keeps its usage by model on the ledger. The first name in `prices.yml` `models` that
matches the run's model prices it, per million tokens of each kind. A model with no match has no known cost, so its
runs count as unpriced, never as free. While any run is unpriced, a total is a lower bound, and it says so.

Without a `prices.yml` of your own, Mandately uses the default pack's: Anthropic's own API prices, with where and when
each was read. Read [`models`](../reference/rules/prices.md#models).

## How a budget is read

A budget takes `month`, `task` or both. Each one counts the agents' runs that finished this month, at their cost from
this file, and the bills your [spend connections](../integrations/spend-sources.md#the-sources) read for it, in this file's currency. A bill
that no budget names, that a budget not in `caps` names, or in another currency, is on the ledger and counts in no
budget. A run with no price counts as unpriced, never as free: the total is then a lower bound, and the reading names
the issues of those runs. A month in which every run is unpriced has no total, and the reading says what it needs.

## When you are asked

The first pass of `mand watch` each UTC day, from [`run_hour_utc`](../reference/rules/prices.md#run-hour-utc), reads every budget. It records one
`spend` row for each on the ledger: month to date, the pace to the month's end from its second day, and the cap. Once
the board's `writes` is `true`:

- A budget past its `warn` share, or whose pace reaches its cap before the month ends, gets one ask. Mandately files an
  issue for it and asks the owner there, once per budget each month. The pace counts after
  [`pace_min_days`](../reference/rules/prices.md#pace-min-days), and never with `pace: false`. With `asks: cap`, the ask comes at the cap instead.
- A task whose runs cost more than its budget's `task` cap gets one ask on its own issue.
- A budget with no total for [`unknown_days`](../reference/rules/prices.md#unknown-days) gets one ask, once, when you set that key.

With `writes: false`, the readings are recorded and nothing is posted. `mand health` names a budget past its cap.

A budget counts one source: runs and bills, as above, or the paid steps approved from it, as a pot: read [Paid steps from a pot](#paid-steps-from-a-pot).

## Seats and subscriptions

A seat your team pays for each month, such as an AI coding plan, goes in `prices.yml`
[`subscriptions`](../reference/rules/prices.md#subscriptions) with its list price.

The first pass of `mand watch` each UTC day records one `spend` row per seat and month on the ledger. It holds the
list price and what is billed, for the days of the month from the seat's first day. This month's row follows your file
each day, so an edit holds for the whole month. An earlier month's row stays as it was written.

The cost per merged change counts each seat's list price over the days of the window, so a week counts a week of it.
A seat is spend, like a bill your spend source reads. Once the window holds either, the runs' prices from `models` are
left out, so a run a seat already pays for counts once. If some of your agents run on API keys, connect a spend source,
so their bills count beside the seats. Budgets in `caps` count runs and bills only, never seats.

## Paid steps from a pot

A pot is a budget that counts the paid steps approved from it, such as an evaluation run, never a run or a bill. A
budget becomes one with [`counts: approved`](../reference/rules/prices.md#pots).

How a paid step is approved:

1. The agent that plans names it with the `plan` tool's `spend`: the pot, the estimate and what it buys. The plan's
   comment carries it as one line, such as `SPEND (cash): USD 3.50: one eval pass`.
2. The next pass of `mand watch` checks it against its pot: what the request and the month have approved, with it.
3. Inside the caps, the watch asks your Reviewer on the request. Its `reviewed: agree` approves the step.
4. Past a cap, or when the Reviewer objects or does not answer within `review_timeout_min` (60 minutes unless
   `selection.yml` says), the owner is asked once on the request. `go` approves the step. `hold` declines it, and the
   request is on hold until a later word.
5. The items that plan lists go to their agents once its step is approved. A step approved for another plan starts
   none of them.

One step waits per request: the next is checked once the one before it is settled. Nothing is checked while the
control issue's `hold`, `pause` or `stop` stands. The daily reading of a pot counts its approved steps, and asks
nobody, as each step past a cap was asked about already. `mand health` never names a pot past its cap. A
`pot <budget> <month>/<task>` word on the control issue sets a pot's caps, as any budget's.

## Box checks a pot pays for

A box check that costs money, such as one that calls a model provider, is priced by its pot's `box_checks` rows.

Each run that starts is one approved step from the pot. A run draws first on the paid steps of the same pot already
approved on its request, so a step and its runs count once: a step of USD 0.90 and its 3 runs of USD 0.30 count
USD 0.90, and a 4th run counts USD 0.30 more. A run with no step behind it counts in full.

Before such a check's box starts, and before each run on it, the [Minter](../work-and-ships/test-boxes.md#a-check-a-pot-pays-for)
checks the run. A run its request's approved steps still cover starts. Otherwise it counts the pot's month and the
request's task with what this run adds. Past either cap, no box starts and nothing runs. Its issue gets one comment a
month that names the pot, what it spent and its cap. The check runs once the pot has room: in a new month, or after you
raise the cap. Nobody is asked: the cap is your word already.

Another issue whose scope covers the files of a paid check is never asked to carry it with `verify_with`. The
change of the issue that asks for the check runs it, and the pot pays once.

## On the ledger

Spend is kept on your ledger as `spend` rows, read by Mandately itself, beside your board and your repositories:

- `spend`: one for each budget and month in your [caps](../reference/rules/prices.md#caps), read once a day: month to date, the
  pace to the month's end, the cap, and the runs with no price. These readings hold no cost of their own, so the cost
  per merged change still counts each run once. A `spend` row a connection writes with a cost, such as a provider's
  bill, counts both in its budget and in that measure. A paid step a plan names is a `spend` row of its own: read [Paid steps](#paid-steps).
  An estimate of your own, from [your database's costs](../integrations/spend-sources.md#your-database-s-costs) or
  [CI jobs](../integrations/spend-sources.md#ci-jobs), is one `spend` row per key and day, `est:<connection>:<key>:<day>`, with its
  amount as `estimate` and its measures as `parts`. It holds no cost, so no budget and no measure counts it. Your
  agents' cost per model and day needs no row of its own: each `run` row keeps its `usage` by model, priced by
  your [`models`](../reference/rules/prices.md#models) prices, and the day it ended.

### Paid steps

A paid step that a plan names from a [pot](../reference/rules/prices.md#pots) is one `spend` row, `pot:<request>:<the plan's
comment>`. It keeps the pot, the estimate, what it buys and the request it counts against. It holds no cost, so the
cost per merged change never counts an estimate. Its transitions carry these rules:

| rule | when |
|---|---|
| `spend.named` | the plan named it |
| `spend.over_pot` | it is past a cap, or no pot pays for its kind: the owner is asked |
| `spend.proposal` | it fits its pot: the Reviewer is asked |
| `spend.approved` | the Reviewer agreed, or the owner said `go`: the burn, by whoever approved it |
| `spend.declined` | the Reviewer objected or did not answer in time, the owner said `hold`, or its request closed |

The Reviewer's answer is recorded on the request's row as `spend.reviewed.agree`, `spend.reviewed.object` or
`spend.reviewed.late`. These are the control plane's `spend over pot`, `proposal spend`, `spend approved` and
`spend declined`.

## The rules behind it

- What a run costs: `prices.yml` `models`, and `core/metrics.py` `cost_per_merged_change` for the number.
- What each budget may spend, and when you are asked: `prices.yml` `caps`, read by `core/spend.py` `spend.read`.
- When it is read: `schedule.yml` `jobs.spend`, in the watch's first pass of each UTC day from `prices.yml`
  `run_hour_utc`.
- Where bills come from: `connections.yml` `spend`. Read [spend sources](../integrations/spend-sources.md#the-sources).
- A budget past its cap on What needs you: `core/health.py` `health.over_cap`.
