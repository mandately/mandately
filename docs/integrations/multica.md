# Multica

Multica is the board Mandately reads: your issues, their comments, statuses and metadata. Once your rules are on,
Mandately posts its asks there too. The rule is `connections.yml` `board`, and Mandately signs in with
`MULTICA_TOKEN`, the key `keys.yml` names for it.

```yaml title=".mandately/connections.yml"
board:
  kind: multica
  workspace: acme
  writes: true
```

## Its settings

| setting | what it is |
|---|---|
| `kind` | `multica` |
| `workspace` | your workspace's id or slug |
| `server` | the Multica server you expect, as a check: a token goes only to the server it came with, and a different one here stops the connection |
| `project` | one project to read, by id or name; else every project |
| `profile` | the `multica` command line profile whose sign-in to use; else the default one |
| `writes` | `false` in the watch week; `true` lets Mandately post its asks on the board (rules on is every connection's `writes`: `mand init` writes git's `true` beside it), and turns on the brief [Claude Code's hook](../agents-and-automation/index.md) gives a session after a compaction. When work waits for a person's word, `mand watch` posts one ask on the issue and mentions the people who can give it. The first reply from one of them closes the ask on the ledger: the word it asks for, `go` or `hold`. Work past its state's `timeout_h` is asked about too, as [Timeouts](../reference/rules/lifecycle.md#timeouts) describes: once, or again and then to another role. To turn the writes on one at a time, give each its own key: read [One write at a time](#one-write-at-a-time). Which board writes a pass makes is one table of rows, [`writes`](../reference/rules/lifecycle.md#writes) in `lifecycle.yml`, which reads this key |
| `control` | your control issue's key, such as `ACME-1`: the one issue where a person steers Mandately with a word, `hold`, `pause`, `stop`, `capacity`, `watch`, `adopt`, `shift`, `autogo`, `autoship`, `split`, `autorelease` or `pot`. Read [The control issue](../reference/words-and-levers.md#the-control-issue). Leave it out and Mandately finds the issue its first `mand agents push` made, by its tag |
| `adopt` | `true` keeps the board's writes off until a person who holds `release` says `adopt` on the control issue, for a team whose ledger holds history. `false`, the default, lets `writes` decide alone. Read [Adopt a ledger with history](../workspace-management/upgrades.md#adopt-a-ledger-with-history) |
| `steps` | the issue metadata that marks a step only a person can do, such as `{ledger_kind: step}` (the default); `mand runner steps` works through the ones that name you, posts your reply, and moves a step that worked to done |

## A change reaches the watch in seconds

Multica pushes each change on your board to the watch: a comment, a status, a metadata change or a run starts a pass
within seconds, or as soon as the pass under way ends. The watch connects out to the websocket Multica's own web page reads, signed in with the same token,
so no port is opened for it. It still reads the board at the `watch` job's cadence, so a change the push misses, or
makes while it is down, is read on the next pass. A pass the push starts reads your rules as the watch last fetched
them, and the pass at the cadence fetches them, so a rule merged on main is used from the cadence's next pass. The
watch keeps the changes it read that the push did not tell it of in the ledger mark `push:board` for a day. Once they
reach your schedule's [`limits.push_missed`](../agents-and-automation/the-schedule.md#the-jobs), 10 in a day by
default, `mand health` names them (`push_missed`): the push is not working. Fewer open nothing. A word given on
your stack's page starts a pass within seconds the same way.

## One write at a time

`writes` may also name each write of the board, so you turn them on one at a time. A write you leave out is off.

```yaml title=".mandately/connections.yml"
board:
  kind: multica
  workspace: acme
  writes:
    asks: true
    intake: false
    dispatch: false
    timeouts: false
    shipping: false
```

- `asks`: when work waits for a person's word, `mand watch` posts one ask on the issue.
- `intake`: one comment on an issue filed without the consent lines its class needs, and on an issue in the owner's
  inbox that is neither an ask nor a step. One reply under a person's comment that starts with a word such as `release`
  and decided nothing, with the form that works ([The words people use](../reference/words-and-levers.md#the-words-people-use)).
- `dispatch`: each item of a plan goes to its role's agent. An assignment or an agent's mention that started no run
  is woken again, as `run.starts` says, the agents a state's `limits` and the `reactions` rows name are woken, and the
  notes on a likely twin and on a plan's checks are posted.
- `timeouts`: work past its state's `timeout_h` is asked about. Work a timeout closes moves to its `close_to` status on
  the board, as [Close work that waits](../reference/rules/lifecycle.md#close-work-that-waits) describes.
- `shipping`: a person's `ship` runs your deploy. It needs git's `deploy_workflows` too.

A write that is off posts nothing and changes nothing on the board or on GitHub. The ledger still records every event,
so your reports count the same. Each key is the fact `step_on` of the rows that decide every board write, with the
watch week, the owner's `adopt` and the control issue's `hold`, `stop` and `pause`: read
[`writes`](../reference/rules/lifecycle.md#writes).

All 5 on is the same as `true`. The board's other writes come on only then: incident issues, spend and key asks,
the shift's posts on the control issue and its quiet-period ask, the asks zoom posts there (a shift's start or end,
and rework past its line), the [close on landing](../reference/rules/lifecycle.md#close-on-landing),
release by delegation, the Reviewer's and the Integrator's runs, the test boxes, and the
[notices to your team chat](team-chat.md). So do the session brief, the wake
hook, Mandately's tools, and every other command that writes to the board, such as `mand agents push`, `mand skills
push` and `mand runner steps`. Zoom's ask on the item, rework with no control issue,
comes on with `asks`, as the checks' asks do. `mand ready` says which writes are on.

`mand upgrade --apply` writes `writes: true` as the 5 keys, each `true`. The watch does the same as before, and you can
turn one off by pull request.

## Tokens

The token is never in `connections.yml`. Mandately reads it on the machine that runs the watch, together with the
server it was issued for, and sends it only there:

| token | its host |
|---|---|
| `MULTICA_TOKEN` | `MULTICA_SERVER_URL`, else Multica Cloud |
| the `multica` command line's sign-in | the server it signed in to |

To use your own Multica server, set its address on the machine, beside its token. Read
[Before you start](../getting-started/on-a-multica-you-run.md#before-you-start).
