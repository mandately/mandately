# Team chat

Optional: `connections.yml` `notify`, your team chat, so what needs a person now reaches them there, once, with a link
back to the board. Slack and Google Chat ship. The chat's webhook address is a key on the machine, `SLACK_WEBHOOK_URL`
or `GOOGLE_CHAT_WEBHOOK_URL`, never in the file.

## What it tells you

Each notice is one of these:

- `ask`: an ask on the board waits for a person's word.
- `incident.opened`: an alert fired and opened an incident, or fired again after its incident was resolved. Also a
  red main: a check your main branch requires stayed red after its re-runs, as your
  [`main.incident`](../reference/rules/lifecycle.md#the-main-block) rows say. It names the repository, the severity, each red check and
  its failing jobs with the last lines of their logs, such as `Incident: main of acme/api is red (sev 2, main)`. A
  rule's `match` on `, main\)` picks these out.
- `incident.resolved`: the incident's alert stopped firing; or main is green again, with how many minutes it was red.
- `watch.silent`: the watch has not passed for 15 minutes, or for your [`limits.watch`](../agents-and-automation/the-schedule.md#the-jobs).
- `watch.failing`: three passes of the watch failed whole within 30 minutes, good passes between them or not, or as
  your [`limits.watch_failing`](../agents-and-automation/the-schedule.md#the-jobs) says. It says what the last one said and where it failed.
- `source.silent`: a source in this file could not be connected, so the watch runs without it. It names the source
  and says why, such as a token that is not on the watch's machine.
- `schedule.silent`: a job on your schedule missed its time by 15 minutes, or by your
  [`limits.silent`](../agents-and-automation/the-schedule.md#the-jobs). When the scheduler itself stops, one notice says so in place of one for
  each job. Once it runs again, a job is told on its own only if it then misses a time, or if the run it missed will
  not come again soon, such as a daily job's.
- `job.failed`: a job on your schedule has failed for 30 minutes, its last run too, or for your `limits.failing`. It
  names the exit code and the last lines the run printed.
- `job.empty`: a job ran and had nothing to do though it should have: it ended with the exit code its
  [`empty`](../agents-and-automation/the-schedule.md#the-jobs) names, or said so itself.
- `job.said`: what a script of your own says with [`mand notice`](#what-your-own-scripts-say).
- `pass.slow`: the watch's passes have taken longer than its cadence for 15 minutes, or for your `limits.slow`. It
  names the slowest steps of the last pass.
- `chain.broken`: the watch's last pass found that the ledger's hash chain breaks. It names the seq where it breaks
  and why. Until the chain holds, `mand export` refuses the ledger. Once for each break.
- `budget.over_cap`: a budget in [`caps`](../reference/rules/prices.md#caps) passed its cap this month.
- `spend.silent`: a [spend connection](spend-sources.md) has read no bills, or no estimates, for the hours in
  [`no_reading_h`](../reference/rules/prices.md#no-reading-h). Only when you set that key.
- `stack.behind`: your stack runs older code than your Mandately checkout's main, and moving it needs a person. Only
  with the `follow-main` job: read [Upgrades](../workspace-management/upgrades.md).
- `run.loop`: an agent was started over and over on one issue, so the rule that woke it stopped waking it there. Once
  for each time it trips: read [Loops](../work-and-ships/who-starts-first.md#loops).
- `finding.digest`: the findings Mandately could not fix by itself, once a day at the
  [`digest_at`](../reference/rules/heals.md#digest-at) of your heals. Each line is one finding its [heal](../reference/rules/heals.md) row sent to people:
  since when, the heals that did not hold, who was woken first and whose word it waits for. Two findings in one day
  are one notice.

## Its settings

```yaml title=".mandately/connections.yml"
notify:
  kind: slack
  webhook: SLACK_WEBHOOK_URL
  writes: true
  link: https://multica.acme.example/acme/issues/{ref}
  quiet: {from: "22:00", until: "07:00"}
  rules:
    - {id: prod, when: [kind_incident.*], match: '\(probe\)', then: push, quiet: false, why: "prod is down for users"}
    - {id: asks, when: [kind_ask], then: hold, why: "the board notifies the people an ask is for"}
```

| setting | what it is |
|---|---|
| `kind` | `slack` or `googlechat` |
| `webhook` | the variable on this machine that holds your webhook's address: `SLACK_WEBHOOK_URL` or `GOOGLE_CHAT_WEBHOOK_URL` unless you say otherwise. Another name must start `SLACK_WEBHOOK` or `GOOGLE_CHAT_`. The address itself is never in this file |
| `writes` | `false` unless you say otherwise; `true` lets Mandately post to the chat. It needs every write of the board on too, and the watch week posts nothing |
| `link` | your board's address of an issue, with `{ref}` where its key goes. Each notice then links to its issue; without it, a notice names the issue |
| `quiet` | your quiet hours, such as `{from: "22:00", until: "07:00"}`, in the `timezone` of `people.yml`. A notice waits until they end, and is posted then if it still needs a person |
| `rules` | which notices are posted and which are held, read top to bottom: the first rule that holds decides. A notice no rule holds for is posted |
| `other_every_h` | for what a job says that no rule fits: said again, it is posted again once this many hours have passed. `6` unless you say |

Each rule has these keys:

- `id`: its name, in lower case, such as `prod`. Each notice's record names the rule that decided it.
- `when`: what must hold of the notice: its kind, as `kind_ask`, or a pattern of kinds, such as `kind_incident.*`. Put
  `not` before one where it must not hold, such as `not kind_ask`. Every kind when you leave it out.
- `match`: a regular expression the notice's text must hold, such as `\(probe\)` for an incident from a probe. A notice
  has no other data to choose by, so this is the one key that reads text.
- `then`: `push` posts the notice; `hold` posts nothing.
- `why`: why it is posted or held, for the person who reads the record later.
- `quiet`: `false` posts it in quiet hours too. `true` unless you say.
- `every_h`: for a rule that posts: the notice is posted again once this many hours have passed since it was last
  posted, such as `6`, while it still holds. A watch that stays silent is then told again every 6 hours, where without
  it you are told once. What a job says is posted again only when the job says it again, and without `every_h` each
  time it does.

Each rule is a row, read the same way as your [selection rows](../work-and-ships/who-starts-first.md): the first whose `when` and
`match` hold decides with its `then`. A rule written the first way, with `route` and `kind`, reads as its row:
`route: push, kind: incident.*` is `when: [kind_incident.*], then: push`. To write your rules as rows, run
`mand upgrade --apply`: read [Upgrades](../workspace-management/upgrades.md).

Hold what nobody must act on now. A push is for work that stopped, got lost or came out wrong. A planned wait, a retry
that worked, or a warning is on the board and on `mand health` already.

An incident's text names its severity and its source, such as `Incident: High error rate fired (critical, grafana).`
A rule's `match` can choose by either.

## What your own scripts say

A script your schedule runs tells a person through the same rules, with one command:

```bash
mand notice "Hygiene, urgent: the backup is 3 days old" "Last backup: 10 November. Run scripts/backup.sh by hand."
```

The first words are the summary, one line. The second, optional, are a few lines of detail. Mandately keeps what was
said on the ledger, and the next pass makes it a `job.said` notice. Your rules decide by its text, so start each
summary with what it is about and match on that: `match: '^Hygiene, urgent: '`. With `--kind job.empty` the script
says it had nothing to do though it should have.

The same summary said again is the same notice, whatever numbers it holds: a count or a time in it makes no new one.
Under a rule with `every_h` it is posted once every that many hours while the script keeps saying it; under a rule
without, each time. `mand health` lists everything your jobs said in the last day, the held ones too. Mandately
remembers what a script said for eight days after it last said it, so `every_h` can be up to a week (`168`).

A scheduled job's command finds `mand` in the variable `MANDATELY_MAND`, whatever its `PATH`: in a shell script,
`$MANDATELY_MAND notice "..."`. The command never fails the script that calls it. A script that must report a
failure says what failed, then ends with its own exit code, which your schedule keeps.

## Each notice once, and what failed to push

Each notice is posted once. Mandately records what it did with each notice on the ledger, for each chat: posted, held,
waiting for quiet hours, or not taken. A second pass posts nothing new. A notice is new again only when its fact is: an
incident that resolves twice, or a watch that stops again after it passed. A notice whose fact ended first is never
posted: an ask answered in your quiet hours, for one.

When the chat does not take a notice, `mand health` names it, and each pass tries again until it goes. A notice that
got no answer may have arrived, so it can show twice. Mandately sends a notice nowhere but the chat's own host, and no
message or error shows the address.

`mand watch` pushes at the end of each pass. A stopped watch cannot say so itself, so that notice comes from a pass
outside the watch, as a clock's watchdog runs outside the clock. That pass is `mand health --push`, which your schedule
runs every 5 minutes as the job `notices`. With Mandately's stack on your server, the stack runs the watch and your
schedule runs `notices`. Both passes push on the same terms and keep the same record, so each notice still goes once.
The watch tells a job that missed its time, and `notices` tells a watch that stopped.

A mistake in this section stops the watch, and the message names the file and the key. A webhook address missing on
the machine stops it too, and the message names the variable to set. `mand ready` names both.

## Tokens

The webhook's address is never in `connections.yml`. Mandately reads it on the machine that runs the watch, and
sends a notice only to the chat's own host:

| token | its host |
|---|---|
| `SLACK_WEBHOOK_URL`, or a variable that starts `SLACK_WEBHOOK` and the notices' `webhook` names: a Slack incoming webhook's address | `hooks.slack.com` |
| `GOOGLE_CHAT_WEBHOOK_URL`, or a variable that starts `GOOGLE_CHAT_` and the notices' `webhook` names: a Google Chat space's webhook address | `chat.googleapis.com` |
