<!-- area: 810 You your notices, sessions and theme, kept on your stack for you alone -->
<!-- area: 910 Setup Setup check (each piece in order with its fix, your stack and your ledger) -->
<!-- area: 930 Setup Upgrade (what this version changes) -->
<!-- area: 940 Setup Files (every rules file) -->
<!-- read again: 45 Setup check -->
<!-- in docs/workspace-management/the-app.md: app 130 -->
## Setup check

Setup check, under Setup in the settings menu, shows each piece your setup needs in the order `mand ready` checks it, from Multica and
the GitHub token to the merge check on main, your agents' tools, Claude Code's sign-in and the wake hook. On top it
says how many pieces are in place, such as "7 of 8 pieces", and the first one missing as a sentence with its fix, as
`mand ready` ends. With nothing missing, it names the first piece it could not read where it could have tried, such as
"The setup check could not read Multica." when the board did not answer. Where the fix is one command, such as `mand wake install`, it shows as code beside Copy the fix,
which copies the command alone; a fix made by hand, or with more than one command, shows its words with no Copy.
Below, each piece shows its state, what it read, when and where, its fix where it needs one, with its one command as
code, and the rule that decides it: the rules file and key it reads, such as `connections.yml git.repos`, or the line of
`mand ready` that checks it.

It reads the same check Integrations does: each machine that runs `mand ready` keeps its result on your ledger, and
each piece shows its newest reading that could read it. A piece that could not be read here, such as Claude Code's
sign-in on a stack that cannot see your daemon, is "not read", never missing. Run the check runs it on your stack and
keeps the result as your stack's, with who ran it: it needs a right in `people.yml`. Integrations shows each
connection's status from the same check. `mand admin` on your machine shows your stack's check once you sign in there;
with no stack that answers, run `mand ready` on your machine.

Two pieces run on another machine than your stack, and each says where, with the command that puts it in place there.
The wake hook runs on the machine that runs your agents' daemon: run `mand wake install` there, as the daemon's user.
Mandately's tools are `mand mcp`, which your agents' runtime starts for each run: `mand agents push` gives each agent
in `.mandately/agents/` the server, and the piece names each agent that lacks it.

Below the pieces, Your stack shows each service `mand up` starts, in its order, with its state and its last beat. The
page is served by the stack, so it starts and stops nothing: on your server, `mand up` starts the stack and `mand up
--stop` stops it, its data kept. Each has Copy the command.

| service | up while | its beat | the rule |
|---|---|---|---|
| Postgres | your ledger answers from it; with a SQLite ledger it is not used | when it answered this page | `cli/local.py` `open_ledger` |
| Hatchet | a job of your schedule starts on time; stopped once none has started since its last beat | a job's start | `core/notify.py` `beat` |
| The watch | its last whole pass is newer than `limits.watch` in `schedule.yml` | its last pass | `schedule.yml` `limits.watch` |
| The dashboards writer | its last write is newer than its cadence and `limits.silent` | its last write, with the numbers and health lines it wrote | `schedule.yml` `limits.silent` |
| Grafana | its address, which the page links to; the page cannot see it run | none | `cli/signin.py` `team_from` |

A service with nothing kept yet, such as the watch before its first pass, is waiting, never stopped. When your ledger
does not answer the page, Postgres is stopped and no piece is read. Your ledger says where it is, as `mand ledger` says
it: the SQLite file in the watch's state folder, or the Postgres ledger by host, port and database, never its password.
It counts the rows and transitions it holds and when the last was recorded, and Open Record lists its rows by kind.

## Upgrade

Upgrade, under Setup, shows what this version of Mandately changes, as `mand upgrade` says it before it applies
anything: "0.1.0 runs here. It moves the ledger to schema 5 and rewrites one rules file." The version line names where
it comes from: the package installed here (`__init__.py` `__version__`). The line under it names the ledger's schema
(`core/ledger.py` `SCHEMA_VERSION`) and the rules format (`core/policy.py` `RULES_FORMAT`).

| part | what it shows | the rule |
|---|---|---|
| Ledger | the schema your ledger is at, the one this version writes, and the steps between them | `core/migrations.py` `STEPS` |
| Your rules | each rules file on main that this version rewrites, what changes in it, and its diff | each rewrite's own key, such as `connections.yml board.writes` |
| What it says without a change | a path the default pack always asks the owner's go for that your `sensitive.yml` lacks, and the like: nothing is rewritten for it | each note's file and key |
| Apply on your server | `mand upgrade --apply`, with Copy the command | `cli/upgrade.py` |

Nothing is applied from the page. Back up your state folder, stop `mand watch`, then run `mand upgrade --apply` on your
server: the ledger moves on there, and the rewritten rules files wait in your folder. Open a pull request with them,
and the owner's go merges it. [Upgrades](upgrades.md) says what each version changes. With no right in `people.yml`,
one line at the top says the page is read-only for you; Copy the command only copies, so it stays.

## You

You, at the top of the settings menu, holds what is yours alone on the page.

| part | what it shows | the rule |
|---|---|---|
| Asks to you | the asks that wait for your word, by the rights `people.yml` gives you | `people.yml` `owner` and `roles` |
| Your team's chat | the quiet hours and rules your team's chat is pushed by | `connections.yml` `notify.quiet` and `notify.rules` |
| Your own | asks only, and quiet hours of your own in your team's time zone, with what each holds back | you, kept on your stack; the time zone is `people.yml` `timezone`; what quiet hours hold back is `core/notify.py` `own_quiet` |
| Your sessions | each session of yours now, with when it started, when Multica last said yes and when it ends, and Sign out | `people.yml` `session_hours` and `session_recheck_min` |
| Your theme | as your system, light or dark | you, kept on your stack |

Your own settings and your theme are kept on your stack for you alone, by the email you sign in to Multica with. Each
says where its value comes from: "you · your stack". Your theme follows you: the page opens in it in any browser you
sign in from, and after your stack restarts. Nobody else reads or changes them, and you change your own even when
`people.yml` gives you no right. They sit beside your ledger, never on it: the chain, the reports and the signed export
leave them out.

Your quiet hours hold back the asks that wait for you. In them, such an ask stays out of your team's chat. When they
end, it goes there, if it is still open. Every other notice follows your team's rules, and so does an ask whose rule in
`connections.yml` `notify.rules` says `quiet: false`. Asks only is kept, and holds nothing back until Mandately can send
a notice to you alone. The page says what each one holds back. If your stack cannot read your quiet hours, your asks
go out as usual, and the watch's pass says why.

If your stack does not answer, your own settings are read only and the page says why. Sign out on another session ends
it: that browser signs in again. Sign out here ends this one. `mand admin` on your machine holds one session on your
stack, the one you signed in with there; with no stack that answers, it has no sign-in, so your theme is kept in that
browser, and the page says so.
<!-- in docs/workspace-management/the-app.md: files 10 -->
## Files

Files, the last item of Setup, lists every rules file by what it decides, one section at a time: Who decides
(`/settings/files`), How work moves (`?tab=how-work-moves`), Who does the work, Connections and costs and Other, each
at its own address and its own read. Each file shows its title, whose it is (yours,
changed from the default pack or the same, or the default pack's that applies), its schema or "no schema yet", how many
versions it has with the last one's day and author, and Read its docs. A file the docs have no page for says so, by
name: "No docs page for `standards.yml` yet." A file with a schema also names the screens
that hold its keys, such as Settings > Company > People and rights for `people.yml`, each a link, and counts its keys
marked Files only: the keys no screen holds, which only its form here changes. Open a file by its name and its page
opens at once from its row, then reads its own part: four sections, each at its own address and its own read, Overview
(`/settings/files/lifecycle.yml`, a form for the file), Text (`?tab=text`), Default pack (`?tab=pack`, the lines where
your file differs from the pack's) and Versions (`?tab=versions`, each commit that changed it, with what it changed).
So a big file's text, the default pack's and its versions are read only when you open their section, and a change you
made in one section waits while you look at another. The form is where you start; Text, Default pack and Versions are
the advanced view. Use them for what no screen shows.

Every screen links a rules file it names to its docs page: the rule that decides a row, where a value comes from, and a
link that opens the file here. A small question mark after the file's name, Read about `people.yml`, opens the page in a
new tab. A role's, an agent's and a skill's file link their page too, a skill in `skills/` or `.claude/skills/` alike.
An engine file, such as `core/policy.py`, has no page, and a name inside a card that is itself a link has none either.

Above the form, the page says how many keys of the file are Files only, with the rules that decide it. Under each key of
the form, a line says where its value comes from, as every setting does: your team's file, the default pack's, or
Mandately's own default with its file and constant. Then either the screen that holds the key, as a link, or Files only
with why, such as "the command your CI runs the tests with, which no screen holds yet". A key whose rows a screen holds,
such as a plane of `ship.yml`, names the parts only Files changes, such as `planes.[].name`. `format`, which `mand
upgrade` writes, has no field: it is named under the form, Files only. Change a key, and a line under it says what the
change does, such as "Default playbook: change becomes epic.", before you review it.

A file your folder lacks says the default pack's applies. **Write it into your folder** puts the pack's text into
`.mandately/` as it is, so you can change it there: on your stack it opens as a pull request that adds the file, and
on your machine it saves the file. `guides.yml`, the guides `mand init` offers, is one of these: its form shows each
guide with its starter files, each by its path in your repository and its text.

The form shows every key the file may hold, each as its own field, drawn from the file's one definition (read
[How a file is checked](how-rules-work.md#how-a-file-is-checked)). A key your file leaves out has a box beside its name:
tick it to add the key. Untick the box of a key your file holds to take the key out. A list shows its rows as a table,
one line of fields each. A row that holds a list of rows of its own, such as a reaction's `rows` or a state's
`limits`, shows as a block of its fields instead, one under another. On a phone, each row of a table wraps: its
fields over its buttons, each field named where the row has more than one. A text longer than its field shows in a box
that grows with it, so every value and every button reads whole. Each field's help shows its first sentence, and
**Show all** opens the rest in place, such as every fact and hold a reaction's terms may name. A value that takes more
than one form names each in words, such as a reaction's Then: One action, or A list of actions. `lifecycle.yml` opens on its flow, each state's editor and, below them, that lifecycle's own
settings, such as where a review that asks for changes sends work, or who a run's end wakes. A change writes only the
key you changed, and every comment in the file stays. Before you save, the page says what each change does, such as
"Learnings › Metadata key: learnings becomes lessons.", then shows the lines it changes. Text is the whole file, for
an edit no form holds.

Files lists `routing.yml`, `ship.yml`, `zones.yml` and `keys.yml` even when your folder has none, marked Not set up:
Mandately runs without each until you add it. Set a value in its form and save, and the file is added with that key.
Add `selection.yml` by pull request, with the rows in [Who starts first](../work-and-ships/who-starts-first.md): each of its
tables is required, so its form starts from your file.

On your machine, Save writes the file to `.mandately/` after the check, and you commit it, also when `mand admin` is
signed in to your stack. On your stack, Save is Open
as a pull request: the file's new text, its form's changes or its delete, after a question that names the file. It runs
the same check as a save on your machine, and a request of each impact class must still reach done. Then Mandately opens one pull
request with the file, through the watch's git connection, and the page names it. Nothing is written on the server. A
change the check or the walk refuses opens nothing, and the page says why: for example "Nothing was opened. A request
of class C gets stuck at ship: nobody holds deploy." A value the file's schema refuses names the schema under the
check's words, such as `admin/schemas/people.yml.json`. A change to any rules file that holds a credential's
shape, such as a GitHub token or a Slack webhook's address, is refused on every screen and in Files, naming its kind
and never its value: name a secret by the setting that holds it, in `keys.yml`. A file changed on disk since the page read it opens nothing
either: open it again, and make your change there.
