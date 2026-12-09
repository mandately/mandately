# Retention

Each kind of row can have its own retention period, in days, under `retention` in `lifecycle.yml`. A row goes once it
has been closed for longer than its kind's period. A kind with no period is kept forever, and an open row is kept
however old it is. Until your team sets a period, nothing is removed.

```yaml title=".mandately/lifecycle.yml"
retention:
  run: 90         # an agent's run, 90 days after it finished
  step: 365       # a person's step
  request: 730    # a piece of work on the board
```

The kinds are `request`, `build`, `run`, `land`, `ship`, `spend`, `incident`, `step`, `ask`, `agent`, `skill`,
`box`, a test box the [Minter](../agents-and-automation/roles/minter.md) started, `proposal`, a change to your rules the watch proposed, and
`literacy`, a person's training record, `rotation`, one of your keys, `canary`, one test of your Steward, `seat`,
one of your seats' usage limits and lends, `export`, one signed record the owner exported from your stack's page, and
`draft`, the draft of your rules your team shares on your stack's page, `project`, a board project with an outcome
list, `main`, a red check on your main branch, `finding`, one thing `mand health` found, and `repeat`, the request
filed for a kind of finding that keeps coming back.
The file's
other settings are on the
[`lifecycle.yml`](../reference/rules/lifecycle.md) page. Like every rule, the period changes by pull request.

<!-- figure: record-retention | Record, Retention: the days each kind is kept, and how many rows go tonight. -->

## See what would go

```bash
mand retention
```

It lists each row past its period, with its kind and the day it closed. It removes nothing.

## Remove it

Your schedule removes them for you. Its default `retention` job runs this every day at 03:00:

```bash
mand retention --apply
```

So once a period merges in `lifecycle.yml`, the rows past it go the next night, with nobody running anything. Run
`mand retention` before the merge to see what will go. The job runs once
[your schedule runs](../getting-started/turn-your-rules-on.md#keep-the-watch-running).

To keep removal a step a person takes, add a `schedule.yml` of your own to `.mandately/`, without the `retention` job.
It replaces the default whole, so copy in the [default's](../agents-and-automation/the-schedule.md#the-jobs) other jobs. Once it merges, run
`mand schedule remove`, then `mand schedule install`. Then rows go only when someone runs `mand retention --apply`.

Each row goes with its transitions, and the ledger's hash chain still holds. Each transition removed leaves its place
in the chain and its hash, and nothing it said. The removal is itself a transition on the ledger: which row went,
which entries, under which rule and when.

If the chain is already broken, nothing is removed, so a removal never hides where it broke. Reports count what is
kept: a week that held a removed row is reported without it. The record of a removal is not counted as anything your
rules said, and a row that comes back after its removal, such as an issue reopened later, starts again from then.
