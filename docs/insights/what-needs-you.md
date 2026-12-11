# What needs you

Mandately reads your ledger for what needs a person now: work past its time limit, a run that failed, an ask your
board did not take, a budget past its cap. It looks for <!-- findings count --> kinds of finding, each with the one
action that clears it. When it finds none, it says "Nothing needs you." `core/health.py` `check` decides each one.

## Where you see it

On Overview in the app, under What is off. Each finding is one line with its action, and the rule that found it, such
as `core/health.py health.late`. A finding that names several issues lists them, one a line, each with its own hours.

Under each line, three more say what to expect:
- Its normal time: of the times this kind cleared on its own in the last 14 days, 9 in 10 cleared within it, by
  default ([`repeats.normal`](../reference/rules/lifecycle.md#repeats)). With fewer than 5 such times, it has none
  yet, and the line says how many it has.
- What happens next: the `heals.yml` row that reads it and what that row does, or who hears of it another way, such
  as Ops for a product alert.
- Its repeat request, while one is open: the request Mandately filed because this kind keeps coming back
  ([`lifecycle.yml` `repeats`](../reference/rules/lifecycle.md#repeats)).

<!-- figure: overview-busy | Overview on a busy week: what is off, one card per subject, each with the one action that clears it. -->

Overview's status card says how many things are off, with Open the Inbox. When nothing is off and your Inbox is empty, it says
"Nothing needs you", with how many open issues move on time; with items in your Inbox, "Nothing is off".

In a terminal, run:

```bash
mand health
```

It prints one line for each finding, and "Nothing needs you." when there are none. Failed runs, refusals and asks are
read over the last 24 hours: `--hours 72` reads 3 days. Add `--json` for the findings as data, each with its state and
age.

The Health page in Grafana shows the same lines. With a team chat in your rules, the schedule's `notices` job pushes
them there every 5 minutes, a stopped watch too: read [Team chat](../integrations/team-chat.md#its-settings).

## Each finding and what clears it

The list is the code's, in the order `mand health` prints it: `core/health.py` `KINDS`. Each action opens the screen
that holds the finding's row. Read [The app](../workspace-management/the-app.md#overview) for what each screen does.

<!-- findings -->

## What happens to a finding

Each pass of the watch keeps its findings on your ledger, one row for each kind and what it is about. A finding is
open while the watch finds it, and resolved once a pass finds it no more. Read [Findings](../reference/ledger-kinds.md#findings).

Some findings Mandately clears by itself, by a row of your `heals.yml`: it gives waiting work to an idle agent, for
one. A heal that did not hold is tried again up to its row's `max`, then passed to the roles its `escalate` names.
Read [heals.yml](../reference/rules/heals.md).

A kind of finding that keeps coming back files one request on your board: `lifecycle.yml`
[`repeats`](../reference/rules/lifecycle.md#repeats).

## The rules behind it

- What is found: `core/health.py` `check`, each kind as `core/health.py` `health.<kind>`, such as `health.late`.
- What clears each kind: `core/overview_reads.py` `ACTIONS`.
- When work is late: `lifecycle.yml` `timeout_h` on each state.
- When a job is late, failing or silent: `schedule.yml` `limits`.
- When a budget is past its cap: `prices.yml` `caps`. Read [Spend and budgets](spend-and-budgets.md).
