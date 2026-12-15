# Report measures

Every number `mand report` and `mand headline` show, in the order a report shows them, each with its definition. Each
label and its key are `core/metrics.py` `MEASURES`, read when these docs are built. Each definition is the one in
`core/metrics.py` under the number's key, such as `release_to_done_median_h`: the rule that decides it. How the rest of
a report is derived is on [How reports are derived](../insights/how-reports-are-derived.md), and how to read a week on
[Read your weekly report](../insights/read-your-weekly-report.md).

## The numbers

<!-- measures -->

The headline is the 3 numbers a team reads first. `mand headline` shows them for the week, each with the count behind
it, beside your baseline.

<!-- measure: merged_changes -->

Changes whose first merge into a main branch falls in the window, through a pull request or directly.

<!-- measure: merged_per_week -->

Merged changes over the length of the window, in weeks.

<!-- measure: agent_made_share -->

Of the merged changes, the share an agent or a bot made. Mandately reads the author in this order: whether the source marks the author as an agent,
where it does, then the agents `people.yml` names, then a login that ends in `[bot]`, then who made the
change's first move.

<!-- measure: issues_done -->

Issues whose last move to done falls in the window. An issue that was reopened and done again counts once, in the
window where it was last done.

<!-- measure: issues_done_per_week -->

Issues done over the length of the window, in weeks.

<!-- measure: release_to_done_median_h -->

For each issue done, the hours from its go-ahead to done. The go-ahead is the latest `release` that stood before done.
Without one, it is the latest move into the start state your `lifecycle.yml` names. The median, over the issues done
that had a go-ahead.

<!-- measure: filed_to_done_median_h -->

For each issue done, the hours from when it was filed on your board to done. The median.

<!-- measure: open_to_merge_median_h -->

For each merged change opened before it merged, the hours from when it was opened to its merge. A change pushed
straight to the main branch has no wait to measure. The median.

<!-- measure: review_wait_median_h -->

For each change whose first review by someone other than its author falls in the window, the hours from when it was
opened to that review. The median.

<!-- measure: person_touches_per_merged -->

Everything a person did on the record in the window, over the merged changes: each comment, word, review, status move
or commit of their own. Agents are left out, and the accounts `people.yml` joins as one person count as one. A word
said for several issues at once, such as `release WX-2 WX-3`, is one touch, where it was said.

<!-- measure: owner_touches_per_merged -->

The owner's own touches, counted the same way, over the merged changes.

<!-- measure: decisions_per_merged -->

The touches that are a person's word, over the merged changes: a word that stood, such as `release` or `go`, or a
review that approved a change.

<!-- measure: cost_per_merged_change -->

The window's spend over its merged changes. The spend is what the ledger holds for the window with a cost, such as your
spend source's bills, each for the days of the window it covers. Each seat in `prices.yml` `subscriptions` counts too,
at its list price for the days of the window. Without any, it is the cost of the agents' runs that finished in the
window: their usage, priced by `prices.yml`. Mandately never adds both, so nothing counts twice: a run on a seat is
already paid for by the seat. While a finished run has no price, the cost is a lower bound, and the report says so. Only
spend in the currency of `prices.yml` counts. A bill in another currency is left out, and its total for the window is
kept apart, by currency (`spend_other_currency`).

<!-- measure: oversight_hours_per_merged -->

The time people spend answering asks, doing their steps and reviewing changes, per merged change. The ledger records
when a person acted, not how long they looked, so one stated rule turns those times into minutes, each act up to a cap:

| act | counts from | to | at most |
|---|---|---|---|
| an answer to an ask | when the ask reached the person | their answer | 15 minutes |
| an answer on an ask issue | when the issue was filed | the first word a person gave on it | 15 minutes |
| a step | when the step opened | when it closed | 60 minutes |
| a person's review of a change | when the change got the commit reviewed | the review | 30 minutes |

A longer wait counts as the cap: waiting is not work. An agent's or a bot's act never counts, nor a cancelled step.
Each act counts in the window it fell in, once; the hours are their sum over the window's merged changes, "not
measured" when nothing merged or when no person acted in the window, never 0. Read [People's time](../insights/peoples-time.md).

<!-- measure: deploys -->

Deploys that succeeded in the window, rollbacks and repeats included, as DORA counts them. A repeat succeeded at the
same commit as the deploy before it in its stream, so it shipped nothing new, and the report says how many repeated.
Each repository and environment is its own stream. "Not measured" while the ledger holds no deploy at all.

### Runs a person's word woke

An agent's run that a person's word woke has nothing to do, so the ledger marks it, and every count of runs leaves it
out. Its cost, if it spent any, stays in the cost per merged change.

## Running without a person

Before the outcome layer's lines, `mand report` shows whether Mandately ran without a person stepping in: escape lines a day,
repeat requests opened again, heals that hold, fixes by hand by a person and the owner's answers a day. It shows the
last 7 whole days beside the 7 before, each target and whether the 7 days met it. Each number and its target are on
[Running without a person](rules/lifecycle.md#running-without-a-person).
