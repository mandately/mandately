<!-- area: 920 Setup Integrations (each connection and its status) -->
<!-- counted: 95 Integrations -->
<!-- count says: 50 Beside Integrations, it is what the setup check found to fix, such as "1 to fix", else the pieces it could not read, such as "1 not read", else "nothing missing". -->
<!-- in docs/workspace-management/the-app.md: app 120 -->
## Integrations

Integrations, under Setup in the settings menu, shows what Mandately connects to, by what each connection does: Board, Code, Agents'
model, Scheduler, Alerts, Spend, Team chat and Cloud for test boxes. It comes from your stack, on its page or through `mand admin`, and it says when
it was read ("as of"); it reads again as your ledger moves.

On top is the setup check, the one `mand ready` runs. It says "Nothing is missing.", with when and where it was read,
or the first missing piece and its fix, as `mand ready` ends, or the first piece it could not read, such as a board
that did not answer. The missing piece reads as a sentence: "The wake hook: not in ~/.claude/settings.json, so ...".
Where its fix is one command, the command shows as code beside Copy the fix, which copies the command alone, such as
`mand wake install`. A fix made by hand, or with more than one command, shows its words alone, with no Copy.
Show every piece lists each piece with
its state, when and where it was read, its fix where one is needed and its rule (`cli/ready.py` and the piece). Each
machine that runs the check keeps its result on your ledger: your server through `mand ready`, and your stack through
Run the check on this page. Each piece shows its newest reading that could read it. The stack cannot see your daemon,
so Claude Code's sign-in is proven by `mand ready` on the daemon's machine. Run the check needs a right in `people.yml`.

Each card says one status, proven by a real check where Mandately has one:

| status | what proves it |
|---|---|
| Connected, Proven, Required on main | the setup check read it (Multica, GitHub, Claude Code, the merge check, your team chat, the cloud), or the watch's last pass read the source (an alerts source: the watch moves its mark only once the source answered), or the watch read its bills (a spend source) |
| Online | your schedule's jobs started on time: the scheduler's beat on your ledger |
| On WX-1 | the control issue your controls are recorded on |
| To fix | the setup check found it missing, the watch could not connect it, or a chat did not take a notice: the panel says why, in words. An alerts source the watch read in no pass since its last good read says "The watch has not read Sentry since" that time. |
| Not checked yet | nothing has proven it yet: the next check or the watch's next read does. The watch only builds your team chat and the cloud, so the setup check alone proves them. |
| Once your rules are on | it works once your rules are on, as in the watch week |
| Not used by your rules | your rules leave it out, so a connection you need and lack stands out |

Choose a card and its panel opens at its own address (`/settings/integrations/sentry`); the first card to fix opens
first. The list holds each card's status alone, so the panel reads its own part as it opens, its settings and what the
watch keeps for it, in its own shape in grey until it lands. The panel says what the connection reads, the
last error in words where Mandately keeps them (a missing token, a notice a chat did not take, a check that failed),
with when it was found, each secret by name with whether it is found where Mandately runs and who `keys.yml` says
holds it, and the rules that decide its status (`connections.yml` and its section, the setup check's pieces, the
watch's marks). The words an alerts source answered when a read failed are kept nowhere, so the panel shows when the
watch last read it.

| card | the panel adds |
|---|---|
| GitHub | where Mandately's token comes from: your gh sign-in, a token of its own, or its GitHub App. A token of its own lists the permissions it needs, and Test reads each one with the token named `GITHUB_TOKEN`, one line each. Once each reads, an owner chooses Use its own token and confirms, and the next `mand up` moves the stack to it: [read how](../getting-started/turn-your-rules-on.md#run-it-on-a-server). |
| Merge check | who may post it: Mandately posts `mandately/merge-check` (or your `git.check_context`) as its GitHub App or as the GitHub token's account, and main requires it from that App alone, from any account that may write to the repository, an agent's push account too, or not at all, as the setup check read it. Then whether main requires it, and for an owner Require it on main, which adds that one rule, naming the App as its source where Mandately has one |
| Grafana, Sentry, Uptime probes | how each opens an incident and at what severity: Grafana at the severity its labels give, Sentry at its level, a probe with none; an incident is resolved once its alert stops, and closes when its issue closes, which for Sentry resolves it there too. Each card counts its own incidents opened this week |
| Claude Code | when your schedule checks the sign-in next, and Check again. Your schedule proves it every hour on the daemon's machine, and before every run that follows a failure: read [Keep the watch running](../getting-started/turn-your-rules-on.md#keep-the-watch-running). |
| Control issue | where your controls are recorded, a link to it on your board, or Make the control issue |
| Hatchet | when your schedule's last job started, and a link to its runs |
| Slack, Google Chat | Test, then its notices: each notice the watch keeps for the chat while its fact holds, pushed, held by a rule, waiting for quiet hours, or not taken. What the chat did not take comes first, with the chat's answer and how often each pass tried, as `mand health` names it (`unpushed_notices`). Each says the rule that decided it, with its `why`. Then the notice rules in the order they are read, each with its place in `connections.yml` `notify.rules`, and last the rule `other`, which pushes a notice no rule fits (`core/notify.py` `other_rule`). |
| the rest | Test, which builds the connection as the watch does |

A connection's settings change in its panel. Under Its settings, each key of its entry in `connections.yml` is one
setting: its connection, then each key that connection takes, such as Sentry's organisation and environment. Each says
where its value comes from (`team · connections.yml · alerts.1.environment · this one counts`), and a change shows its
one line and opens as a pull request, as every setting does (see [How the app works](#how-the-app-works)). Its connection is picked from
the ones this version of Mandately has for that section. A team chat's webhook variable is picked from the credential
names, `sensitive.yml` `keys.names` and the ones the cards read: a secret is named, never entered. Its value is set on
your server, in `~/.config/mandately/env`, and `mand up` carries it into your stack's `connections.env`.

The board's writes are a switch each: asks, intake, dispatch, timeouts and shipping. Where your file turns them all on
or off at once, a change to one writes each of them. Git's, the team chat's, the cloud's and a spend source's writes
are one switch each. A map, such as the board's step marks, a source's budgets or a repository's deploy workflows,
shows each entry as a setting by its name, and Add (Add a step mark, Add a budget, Add a repository) names a new one
first. A list of rows, such as the team chat's notice rules, shows each row as a setting, and Add a rule gives the row
after its last.

Each alerts and spend source is its own card. Its settings are its own place in `connections.yml` (`alerts.1.url`), so a
change to one source changes that source alone, and its other keys stay as the file has them. Advanced, under each
panel, holds the keys Mandately itself reads of its section, such as how a source's incidents are filed and closed or
how long a test box stays, and Edit rules, which opens `connections.yml` under Settings > Files. A value no field fits,
such as the image a test box starts from, shows with `connections.yml in Files` to change it.

A card your rules leave out has Connect, or Add a source for an alerts or spend source: one setting of its new entry,
which starts from its connection alone, so its line shows at once. It joins the list of sources, or, for a team chat or
a cloud your rules name another of, takes its place: its connection and its own keys change, and the keys Mandately
reads there, such as the notice rules, stay.

The check refuses a change the watch could not connect, in words, before anything opens: a repository not written as
owner/name, a connection this version of Mandately does not have for its section (a board that is not Multica), and a
repository's deploy workflows named for a repository your git connection does not list.

With no right in `people.yml`, Run the check, Check again, Test, every setting, Edit rules, Connect and Make the control
issue are switched off. So is the field with a secret's name, and one line above the setup check says why.
