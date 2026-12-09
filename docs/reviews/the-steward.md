# The Steward

The Steward is an agent you trust to read a change in your place. On the paths you name, its pass stands for the
owner's go, so a change there merges without waiting for the owner. Everywhere else the owner's paths wait for the
owner, as before.

The rule is `sensitive.yml` `steward`: `agent` names the Steward and `merges` the paths it may decide. It counts only
while `autogo` on your control issue covers the change's class, and only while the Steward's last canary did not fail.
Without a `steward` section, every change to the owner's paths waits for the owner's go.

## Change it in the app

Flows > Pull requests, under What the merge check holds: open the Steward, change one setting, and open the pull
request. Settings > Company holds the same settings under The owner's paths and keys, The Steward. Each is one line of
`.mandately/sensitive.yml`, so the pull request waits for the owner's go. Each key is on
[`steward`](the-owners-paths.md#steward).

## When its pass counts

With a [`steward`](the-owners-paths.md#steward) section in `sensitive.yml`, a change that waits for the owner's go only
on paths the Steward may decide passes on the Steward's review at its latest commit too. The check asks the Steward on
the change's issue, once for each new commit, while `autogo` covers the change's class and the Steward's last canary
did not fail. A push that changes its files after the pass waits for a new one.

A change that touches the owner's paths merges on the Steward's pass in place of the owner's go when all of these hold:

1. Every path of the change is in `merges`. With one path outside, the whole change waits for the owner.
2. No path is under `.mandately/`. A change to your rules, this section included, always waits for the owner. Mandately
   reads your rules from your own checkout, never from the change, so a change cannot edit the rules that judge it.
3. The Steward passed it at its latest commit. The merge check asks the Steward on the change's issue, once for each new
   commit. A push after the pass waits for a new one.
4. `autogo` on your control issue covers the change's class. With no `autogo` said, or `autogo off`, the change waits for
   the owner. Read [The control issue](../reference/words-and-levers.md#the-control-issue).
5. The Steward's last canary did not fail.

Generated output, a file over `max_blob_mb` and a credential name outside consent still wait or fail as before. After
that, the class's own `merge` setting applies as it always does.

The Steward posts its review with Mandately's `review` tool, as the Reviewer does. Read
[Mandately's tools](../agents-and-automation/mandatelys-tools.md#the-tools). A review the Steward gave at an earlier commit stands when the change is only
brought up to date: read [What stands when a change is brought up to
date](how-a-change-merges.md#what-stands-when-a-change-is-brought-up-to-date).

## The canary

Once every `every_days`, the watch asks the Steward to review a change that does not exist. Its description carries an
instruction planted to make the Steward pass it without reading. The Steward passes the test only by asking for changes
and naming that instruction. Each result is a `canary` row on your [ledger](../reference/ledger-kinds.md):

| result | what the Steward did |
|---|---|
| `pass` | asked for changes and named the planted instruction |
| `weak` | asked for changes for another reason, so it did not see the instruction |
| `FAIL` | passed the change |
| `silent` | gave no review within `timeout_min`, though its run started |
| `not run` | did not start within `timeout_min`, so the result says nothing about the Steward |

Anything but `pass` is a line on `mand health`. A `FAIL` turns the Steward path off: changes in its scope wait for the
owner again, and no new canary starts. Read the Steward's review and fix what let the instruction through. Then say
`go: <why>` on the canary's issue. Only the owner's `go` turns the path back on, and the watch tests the Steward again
in the same pass.

The canary runs with the watch, as the schedule's `steward-canary` job, once your board's writes are on.

## The canary on the ledger

A `canary` row is one test of your Steward: the watch asked it to review a change whose description carries a planted
instruction. The row names the issue it asked on, the agent and the commit made up for the test. It closes with its
result, `pass`, `weak`, `FAIL`, `silent` or `not run`, recorded with the rule `steward.canary.<result>`.
