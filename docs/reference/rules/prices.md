# prices.yml

`prices.yml` says what an agent's tokens cost, so each run's usage becomes its cost. The file is optional. Without
one, Mandately uses the default below: Anthropic's own API prices, with where and when each was read.

## Change it in the app

Settings > Company > Prices and budgets holds the models' prices and the budgets' caps.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

### `currency`

The currency of every price in the file, such as `USD`.

### `models`

Each model by the name your board reports, such as `claude-opus-5-5`, with its prices per million tokens:

- `input`: the tokens sent to the model.
- `output`: the tokens the model writes.
- `cache_read`: the tokens read from the prompt cache.
- `cache_write`: the tokens written to the prompt cache.
- `source`: where the price was read.
- `as_of`: the date it was read.

A name may use `*` to match several models, such as `claude-sonnet-*`. The first name that matches a run's model sets
its price. A model with no match has no known cost, so its runs count as unpriced, never as free.

### `caps`

Optional: what each budget may spend, in the file's currency. Without it, nothing is read against a cap. Caps go in
your own `prices.yml`, which replaces the default whole, so it lists your models too. Each budget has a name of your
own, such as `agents`, and takes:

- `month`: what it may spend in a calendar month, in UTC.
- `task`: what the agents' runs on one task may cost, all of them together.
- `warn`: the share of the month's cap at which you are asked, 0.7 unless you say otherwise.
- `pace`: `false` when the pace to the month's end should not ask you, only the month so far; `true` unless you
  say. Use it for a bill that is 0 most months, where one early charge would read as a whole month's pace.
- `asks`: when you are asked. `warn`, unless you say: at the `warn` share, or when the pace reaches the cap. `cap`: at
  the cap. The `warn` share is then a report on the ledger, and asks nobody.
- `stops_work`: `true` when the provider stops the work at the cap, such as a CI spending limit; `false` unless you
  say. The ask then says so. With `asks: cap`, a pace that reaches the cap asks you too, before the work stops.
- `models`: the models whose runs it counts, `*` matching several, such as `[claude-haiku-*]`; else every run.
- `runs`: `false` when the budget counts only bills, never the agents' runs; `true` unless you say. Use it for a bill
  your agents' runs do not pay, such as your CI or your cloud, or when your agents run on a subscription. Such a budget
  takes a `month` cap, and no `task` or `models`, which count runs.

How each budget is read every day, and when you are asked about it, is on
[Spend and budgets](../../insights/spend-and-budgets.md#how-a-budget-is-read).

```yaml title=".mandately/prices.yml"
caps:
  agents:
    month: 400
    task: 25
  haiku:
    month: 50
    warn: 0.9
    models: [claude-haiku-*]
  ci:
    month: 10
    runs: false
    asks: cap
    stops_work: true
```

### Pots

A pot is a budget for the paid steps your agents' plans need, such as an evaluation run or an hour of a GPU. It counts
what was approved from it, as estimates, never a run or a bill. The default has no pots, so no plan spends from one
until your rules add it. A budget becomes a pot with:

- `counts: approved`: it counts the paid steps approved from it. Without it, a budget counts `usage`: runs and bills.
- `kinds`: other kinds of paid step that draw on it, such as `[aws, azure]` when your cloud credit is paid from cash.

A pot takes `month`, `task` or both, and no `models` or `runs`. Its `task` cap counts every step approved on one
request, its sub-issues included. Its `month` cap counts every step approved in the calendar month, in UTC.

```yaml title=".mandately/prices.yml"
caps:
  cash:
    month: 50
    task: 20
    counts: approved
    kinds: [aws, azure]
  gpu:
    task: 100
    counts: approved
```

How a paid step is approved from a pot, one step at a time, is on
[Spend and budgets](../../insights/spend-and-budgets.md#paid-steps-from-a-pot).

A pot can pay for box checks that cost money too, such as a check that calls a model provider. Its `box_checks` rows
each give a `match`, a regular expression found in the check's command, and `per_run`, what one run costs. The
first row whose `match` is in a check's command prices it, pots taken in the file's order. A row that says
`record: true` prices a record run, one that records what the next head replays: its pass never merges the change,
which waits for the check at the next head, the one that commits the recordings. Without it, the check is the
change's own, and its pass merges as any other.

```yaml title=".mandately/prices.yml"
caps:
  recordings:
    month: 5
    counts: approved
    box_checks:
      - {match: "record --grep", per_run: 0.30, record: true}
```

How the Minter holds such a check to its pot is on
[Spend and budgets](../../insights/spend-and-budgets.md#box-checks-a-pot-pays-for).

### `run_hour_utc`

The hour of the day, in UTC, from which spend is read: a whole number from 0 to 23. 0 unless you say, so the first
pass after midnight reads it. If no pass runs in that hour, the next pass reads it. The asks still to post go out on
every pass.

```yaml title=".mandately/prices.yml"
run_hour_utc: 5
```

### `pace_min_days`

The days of the month before the pace to the month's end warns or asks you. 1 unless you say, so the pace counts from
the month's second day. Raise it when one busy early day would read as a whole month's pace. The reading shows the
pace from the second day either way.

```yaml title=".mandately/prices.yml"
pace_min_days: 3
```

### `no_reading_h`

The hours a [spend connection](../../integrations/spend-sources.md#the-sources) may go without reading its bills, or its estimates, before you
get a notice. Off unless you say. The notice is `spend.silent`, sent once for each silence to your team chat by the
[notices](../../integrations/team-chat.md#its-settings) rules. A failed read also shows in the watch's log.

```yaml title=".mandately/prices.yml"
no_reading_h: 48
```

### `unknown_days`

The days a budget may have no total before you are asked. Off unless you say. A budget has no total when none of the runs it
counts has a cost and no bill counts for it. The reading says what it needs. The ask comes once for each budget: an ask in an earlier month
holds it.

```yaml title=".mandately/prices.yml"
unknown_days: 30
```

### `backfill_from`

The day the first read of a [spend connection](../../integrations/spend-sources.md#the-sources) that bills by day reaches back to. The month's
first day unless you say. Set it to keep each day's bills from before you connected, such as last month's. The read
covers the earlier months once, then each day reads this month's days. A budget counts its own month's days only, so
an earlier day never changes this month's total.

```yaml title=".mandately/prices.yml"
backfill_from: 2026-10-01
```

### `subscriptions`

Optional: the seats and plans your team pays for each month, such as an AI coding plan for each person or agent
account. Mandately counts each one at its list price, beside what you are billed for it. So the cost per merged change
shows what the work costs, even while credits pay for it. Each seat has a name of your own, such as `claude-ann`, and
takes:

- `list`: its list price a month, in the file's currency.
- `billed`: what you are billed for it a month. The list price unless you say, and 0 when `covered_by` says.
- `covered_by`: what pays the difference, in a few words, such as `credits`.
- `since`: its first day. Without it, Mandately counts it from the start of last month.
- `provider` and `plan`: optional words that name it, such as `Anthropic` and `Max 5x`.
- `source`: where the list price was read.
- `as_of`: the date it was read.

How a seat counts in the cost per merged change is on
[Spend and budgets](../../insights/spend-and-budgets.md#seats-and-subscriptions).

```yaml title=".mandately/prices.yml"
subscriptions:
  claude-ann:
    list: 100
    covered_by: credits
    plan: Max 5x
    source: "https://claude.com/pricing"
    as_of: 2026-10-19
  claude-agents:
    list: 100
    since: 2026-10-14
    source: "https://claude.com/pricing"
    as_of: 2026-10-19
```

### `format`

The layout this file is written in. A file without it is format 1. Leave it as it is: when a new version of Mandately
changes the layout, `mand upgrade --apply` rewrites the file and this number. Read more on the
[Upgrades](../../workspace-management/upgrades.md) page.

## The default

<!-- pack: prices.yml -->

## Change it

Your own `prices.yml` replaces the default whole, so it lists every model your agents use. With a discount of 10% on
Claude Opus 5.5 and Claude Sonnet 5.5:

```yaml title=".mandately/prices.yml"
currency: USD
models:
  claude-opus-5-5:   {input: 3.60, output: 18, cache_read: 0.18, cache_write: 4.50, source: "our contract", as_of: 2026-11-01}
  claude-sonnet-5-5: {input: 1.80, output: 9,  cache_read: 0.09, cache_write: 2.25, source: "our contract", as_of: 2026-11-01}
```
