# Integrations

Integrations, under Settings in the app, shows each tool Mandately connects to, by what each connection does: Board,
Code, Agents' model, Scheduler, Alerts, Spend, Team chat and Cloud for test boxes. Each card says whether its
connection works, proven by a real check where Mandately has one. The connections are your rules, in
`connections.yml`.

<!-- figure: integrations | Settings, Integrations: the setup check on top, then each connection with its status. -->

## A connection

A connection is how Mandately reads one tool, and writes to it once your rules are on. Each is a section of
`connections.yml`, with its page here:

| section | what it connects | its page |
|---|---|---|
| `board` | your board, where work is tracked | [Multica](multica.md) |
| `git` | your repositories, their pull requests, checks and deploys | [GitHub](github.md) |
| `alerts` | the sources whose alerts become incidents | [Alerts](alerts.md) |
| `spend` | the bills a budget counts | [Spend sources](spend-sources.md) |
| `notify` | your team chat, for what needs a person now | [Team chat](team-chat.md) |
| `cloud` | the cloud your test boxes run in | [Cloud for test boxes](cloud-for-test-boxes.md) |

`mand init` writes the file from your answers to questions 1 and 2. With the rules on, it sets `writes: true` on the
board and on git: the board's posts its asks, git's posts the merge check. In the watch week both are `false`.

```yaml title=".mandately/connections.yml"
board:
  kind: multica
  workspace: acme
  writes: true
git:
  kind: github
  repos:
    - acme/api
    - acme/web
  writes: true
  issue_prefix: ACME
```

On top of Integrations is the setup check, the one `mand ready` runs. It says "Nothing is missing.", or the first
missing piece and its fix.

## What a card says

Each card says one status, and its panel says the rule that decides it: `connections.yml` and its section, the setup
check's pieces (`cli/ready.py`), or the watch's marks.

| status | what proves it |
|---|---|
| Connected, Proven, Required on main | the setup check read it, the watch's last pass read the source, or the watch read its bills |
| Online | your schedule's jobs started on time |
| To fix | the setup check found it missing, the watch could not connect it, or a chat did not take a notice: the panel says why, in words |
| Not checked yet | nothing has proven it yet: the next check or the watch's next read does |
| Once your rules are on | it works once your rules are on, as in the watch week |
| Not used by your rules | your rules leave it out, so a connection you need and lack stands out |

Read [Integrations](../workspace-management/the-app.md#integrations) in the app's guide for each card's panel.

## Not used by your rules

A card your rules leave out says Not used by your rules. It has Connect, or Add a source for an alerts or spend
source: one setting of its new entry, which starts from its connection alone, so its line shows at once. It opens as a
pull request, as every change to your rules does. A team chat or a cloud your rules name another of takes that one's
place: its connection and its own keys change, and the keys Mandately reads there, such as the notice rules, stay.

## Change a connection

A connection's settings change in its panel. Each key of its entry in `connections.yml` is one setting, and each says
where its value comes from, such as `team · connections.yml · alerts.1.environment`. A change shows its one line and
opens as a pull request. A secret is named, never entered: its value is set on your server, in
`~/.config/mandately/env`, and `mand up` carries it into your stack. With no right in `people.yml`, every setting and
Connect are switched off, and one line says why.

## Where tokens live

A token is never in `connections.yml`. Mandately reads each one on the machine that runs the watch, together with the
host it was issued for, and sends it only there. Each connection's page names its tokens, and `keys.yml` names who
holds each.

A setting not listed on a connection's page stops the connection, so a token, or the place it goes, cannot be set by
a change to your rules.
