# The app

`mand admin` opens the app on your machine, pointed at your team's stack: the same screens as the app on your
stack, on the same data, once you sign in with Multica. Your rules come from your checkout: the flows your work runs
through, then the people, classes, roles, zones and files they pick from. A change is one file's, made on that file's
page under Settings > Files or on a setting a screen shows. You see the lines it changes and what the check says, then
save the file to disk. Your rules change the way they always do: when you commit the change and its pull request merges.
Who may sign in is your board's workspace, `connections.yml` `board.workspace`, and what each person may do there is
`people.yml` `owner` and `roles`. How long a session lasts is `people.yml` `session_hours`.

<!-- figure: overview | Overview on a watch week: the status card, the first week, the three numbers and the tabs, with your words beside them. -->

## Open the app

::: steps
::: step Start it
Run it in the repository that holds your rules:

```bash
mand admin
```

It prints the page's address, with a token that only this run knows:

```text title="Output"
Rules in /home/ann/api/.mandately, your stack at http://localhost:8780: http://127.0.0.1:8765/#token=3vQx…
It reads your stack once you sign in with Multica, edits the rules files on disk and commits nothing. Ctrl+C stops it.
```

The address is an example. Pass `--port` to use a port other than 8765, and `--stack` to name your stack's page
([below](#from-your-machine-pointed-at-your-stack)). On a machine you reach over SSH, forward the
port first (`ssh -L 8765:127.0.0.1:8765` and the machine's name, or your editor's port forwarding), then open the
address on your own machine.
:::

::: step Open the address
Open the address it printed in your browser. Sign in with your Multica token, as on your stack's page. A banner under
the bar says "This page is `mand admin` on your machine, pointed at your stack at" and your stack's address. Another
says so when your rules fail the check.
:::
:::

## From your machine, pointed at your stack

`mand admin` finds your stack's page in this order:

1. `--stack` and the page's address, such as `mand admin --stack https://mandately.your-domain`. It takes HTTPS, or
   HTTP on your own machine only, so your Multica token never crosses the network in the clear.
2. `MANDATELY_UI_URL`, the name your stack's `deploy/.env` gives the same address. Set it in your shell or in
   `~/.config/mandately/env`, which every `mand` reads.
3. `http://localhost:8780`, your stack's page through the SSH tunnel `mand up` prints.

Nothing in `.mandately/` names it. You sign in on the page with your Multica token. `mand admin` sends the token to your
stack's sign-in once, and your stack checks it with your team's Multica, as on its own page. `mand admin` keeps only your
stack's session, in memory while it runs, and Sign out ends it on your stack too. Every screen then reads what your
stack's page reads, as you, with the rights `people.yml` gives you, and a word you give is kept on your stack as yours.

Your rules files are your checkout's. Save writes them to disk after the check, and you commit them, as before. Run the
same version of Mandately as your stack: your machine serves the page's own files.

When your stack does not answer, a banner under the bar says so once, with what to do: open the SSH tunnel `mand up` printed, or start
`mand admin` with `--stack` and your stack's address. Until then the page reads your rules on your machine alone. Each
screen, panel or count that comes from your stack says one line instead: "Not read yet: this comes from your stack.",
with the command that does the same in a terminal where there is one, such as `mand ready` on Setup check.

## On your stack

On a server where `mand up` runs Mandately's stack, the same page runs as a service of its own, apart from the watch,
on port 8780 of the server's loopback. It shows your rules as merged on main, so everyone on your team sees the same rules.

::: steps
::: step Open the app
`mand up` prints the SSH tunnel. Open it from your own machine, then visit `http://localhost:8780`.
:::

::: step Sign in with Multica
Paste your Multica token: a personal access token from your Multica settings, under API Tokens. With
`MULTICA_APP_URL` set, the page links there. Mandately sends the token to your team's own Multica only, the server the
watch reads your board from. It asks who the token belongs to, and lets you in when you are in the workspace your rules
name (`connections.yml` `board.workspace`). Without a session key on your stack, the token stays in memory while you
are signed in and is never written down. With `MANDATELY_SESSION_KEY`, your sign-in outlives a restart: the stack keeps
the token sealed with that key, never in the clear. The page says which under the field.
:::
:::

When the page cannot let you in, it says why in one line:

| what happened | what the page says |
|---|---|
| A wrong token | Multica did not accept it, or it is no Multica token: copy it again, or make a new one under API Tokens |
| An account not in the workspace | That account is not in your workspace: sign in with the account your team invited |
| An agent's account | `people.yml` lists it under `agents`, and agents never sign in here: sign in with your own account |
| Multica down | Multica did not answer, so your token was not checked: try again in a minute |
| Signed out | You are signed out: sign in with Multica again. Sign out, a session past `session_hours` and a token Multica no longer accepts end here |

Your first week starts on Overview: it says "Your first week has started" until the watch first reads your board, and
in the watch week until the baseline has measured your history (the bar says "the first pass is reading your
history"). While the watch week stands, Overview shows each step (rules merged, the baseline, the day of the watch
week, rules on after day 7), what fills each area, and the setup check's first missing piece with Open Integrations:
its fix, and the one command it runs as code, such as `mand wake install`. Every other screen opens with the same
first missing piece and Open Integrations, and one line on what fills that screen and when: Reports, for one, says your
baseline fills when the schedule measures your history, in minutes. Integrations and Setup check show the setup check
itself.

The bar shows you at its right end: your name over your rights, such as Ann Smith over "owner · signed in with
Multica". Anyone else reads their rights short: up to three by name, then how many more, such as Bo Lind over "release,
go, ship and 11 more", so the bar stays whole on a laptop. Your name is the one Multica gives. Where Multica gives only a
login, it is the name `people.yml` `aliases` give you, such as `Ann: ann@wexby.test`. Click it, or press Enter on it, to
open your menu, which names every right you hold and holds Sign out; Esc or a click elsewhere closes it. Your rights come from `people.yml`: the owner holds every right, someone under `roles` the
rights listed there, through `aliases` like anywhere else. Someone `people.yml` gives no right sees the page read-only. A token that is wrong, expired or for
another workspace is refused, and the page says which and names the Multica it asked.

A control you may not use is drawn switched off, and names who may use it and the rule that says so: "Only Ann Smith may
say ship, as `people.yml` `roles.ship` says." A person is a circle and an agent a square with its online dot, told apart
by shape, never by colour.

Every screen that lists who acts names them the same way. An agent reads by the role it acts as, such as Builder or
Reviewer. That is the role it was given the work as, else the role in your register whose agent `people.yml` names by
its id or an alias. An agent neither names reads by its id. Settings > Company's People and Record list
accounts rather than who acts: an agent's account reads by the name it was last pushed to your board as (`mand agents
push`, or Push to the board on Agents), else by an alias name, with its id as the name's title. A person who signed in
reads by the name Multica gave, in full. Where Multica gives only a login, they read by the name `people.yml` `aliases` give them, as in the bar. Anyone
else reads by that alias name, else by their whole `people.yml` id, such as ann@wexby.test.

On the stack, a change opens as a pull request instead of being saved: Open as a pull request, then a question that
names the file it changes, then a link to the pull request Mandately opened through the watch's git connection. The
change first passes the same check a save does: your rules load, the must-have rows stay, and a request of each impact
class still reaches done. Nothing is written on the server, and the owner's go merges it. A setting's change and a
file's own change under Settings, Files, both open this way: [A change, and where it goes](#a-change-and-where-it-goes)
and [Files](#files) say how.

Each screen that reads your ledger says when it read it: "As of 14:05." The page keeps what it read of
<!-- read again --> and the rules forming, for each person `people.yml` names, beside the ledger, so a screen opens from
what was kept without reading the whole ledger again. The watch reads none of them. After each pass that changed the
ledger, it tells the page, and the screen you have open is read again; any other is read again when you open it. A
clock moving is no change: the scheduler's and your runner's beats, a job's run, the minutes idle and the dashboards'
write are read each time a screen asks, so a screen you leave open with nothing on it changing reads nothing. The page
reads again at most once a second, and nothing while its tab is hidden: it catches up as you come back to it. A change
you make reads at once. Another week or slice on Reports, a search on Record and another ask's frames on a look keep
what you see, marked "Updating…", until the new read arrives. The page reads your ledger as it starts, so the first
screen after a restart does not wait for it, and after your first screen it reads ahead the screens opened most. The
numbers in the menu are counted on their own, from what changed, never from a kept screen. Inbox's number is what the
watch's last pass wrote on each piece of open work: whom it waits on. A step you set to Not now leaves it at once.
When the ledger has changed since, a screen is read as you open it, so it shows the ledger as it is now. A screen
kept over 15 minutes ago, with nothing changed since, opens as it was kept, with its time, and the page reads it again
beside you. What you say on the page shows at once. That covers a Not now, Never propose this, Undo or Propose on a rule forming, a change or
a move of a project, a step you set to Not now, an ask you tried again and a control issue you made. The issue page
reads one issue's lineage by index, so its time is that issue's, whatever your ledger's size, after a restart too.
It shows up to 300 lines of the lineage and 400 of what happened, where lines in a row that say the same count as one.
The same ask counts as one line whatever rule raised each, and the line names those rules. A longer history keeps its first lines as well as its newest, and says how many it leaves out.
The page folds each other issue's part of the lineage under that issue's line until you choose **Show all**. The 300
lines count what is folded too.
[The read tables](../reference/ledger-kinds.md#the-read-tables) says what is kept.

## How the app works

The menu on the left is arranged by the job. Every screen has its place there, built or not yet. It holds what you
use each day: Overview, Inbox and Projects on top, each with its icon, then three sections, Work, Agents and Reports.
Settings and flows, at its foot, swaps it for the settings menu: Back to work and You on top, then Setup, Company and
Flows. A screen of the settings menu opens it by itself, so the menu always shows where you are, and no screen keeps
a menu of its own. In these docs, a path such as Settings > Files names a screen of the settings menu.

A section's heading folds it, and the page remembers what you folded. Its links sit on a line that runs down from the
heading's arrow, and the screen you are on marks that line in the accent. With a mouse, a line of the menu is 32 pixels
high, so the whole menu fits a laptop's screen. On a touch screen each line is 44 pixels, the size of a fingertip.

The bar and the menu stay where they are while the page scrolls the window, so find in page, back and forward, and the
keys work as on any page. The menu scrolls on its own only when it is taller than the window.

<!-- area intro: Work where work is and why it waits -->
<!-- area intro: Company your company's rules, each a section of one screen -->
<!-- area intro: Flows your rules by where work runs -->
<!-- counted: 100 the Company screens -->
| area | what it holds |
|---|---|
<!-- areas -->

Beside <!-- counted -->, the menu counts what each holds. A count of 0 is left out. Inbox's count, what needs you, is drawn
in the accent. <!-- count says -->

The bar above is one row on a wide screen. It names your team's workspace and its first repository without the owner,
such as `wexby / api`, and how many more there are, such as `wexby / api +1` (`connections.yml` `board.workspace` and
`git.repos`; point at it for every repository in full). Then the state of your rules, Go to with `/` inside it, and you
with your rights. The bar stays at the top of the window as you scroll, on a phone too. The links to your board,
Hatchet and Grafana are on Overview, under Where the detail lives. The state is one of these:

- Rules on, with when the watch last read your board. It turns amber once that is older than `limits.watch` in
  `schedule.yml`, 15 minutes in the default pack.
- Watch week, day 3 of 7: someone said `watch` on your control issue. Mandately records and changes nothing until
  `rules on`.
- Hold, new work waits: who said `hold` on your control issue, and when, with Release beside it.

Press the state for the watch's last pass, as the pass kept it: its time, the events it read, the new entries it
recorded, the units of work the rules refused, and the credentials it removed before recording, by kind and field,
never the value. Before the first pass it says Not read yet. A credential removed turns it amber, with Rotate it; a
chain that does not hold turns it red (`core/passes.py` `pass:last`).

When something is down, a banner under the bar says what, what is safe and what to do, and names the rule it reads:

- The watch last read the board some time ago: nothing is lost, as events wait on the board. Check that the stack is
  up, or run `mand ready`.
- Multica did not answer the setup check: screens show what was read at the watch's last pass, and your words are kept
  and recorded on the next pass. Check that Multica is up, then run `mand ready`.
- Rules on, writes off for the board: `connections.yml` keeps the board's writes off, so Mandately posts nothing.

Two more say where this page reads, when that is not the usual. Your rules as merged on main that pass the check say
nothing:

- This page is `mand admin` on your machine, pointed at your stack: every screen reads your stack as you, and your rules
  files open and save in your checkout.
- The check found a mistake, and what it is: on your stack, in your rules as merged on main, fixed by a pull request.

Go to finds four things. Press `/` anywhere outside a field, or click the box, and start typing; Esc closes it, and Enter opens
the first result. The results come grouped:

| kind | found by | from |
|---|---|---|
| Issue | its key, such as WX-7, or words of its title, with its state | your ledger, as the watch last read it; your board's own search, read with your own token, only for a title the ledger holds no issue for |
| Screen | its name, such as Runner or Ships | the menu |
| Setting | its title, such as Sign-in length, or its key, such as `session_hours`, with its file | each rules file's schema, and the files under Files |
| Word | the word, such as `rollforward`, with what it does | Mandately's own words and your team's own in `lifecycle.yml` `words` |

An issue opens its issue page, or your board where only your board found it. A screen opens, and a word opens Overview,
where your words and the controls are. Signed out, Go to finds nothing.

A setting opens on the screen that holds it, the way you would open it yourself. Its tab, phase, drawer, page or row
opens, then the fold it sits in, and nothing else. Where it is one of many, such as a loop's or a connection's, the
first that holds it opens. It shows under the bar, with the heading of its fold or its tab. It is outlined in the accent
colour for 2 seconds, or not at all with reduced motion set. A part you may open without a right, such as a
connection's drawer, opens read-only. A part only a right opens, such as Edit rules, stays shut, and Go to stops at the
screen. A setting no screen holds opens its file.

On a phone, at 760 pixels wide or less, the bar holds Mandately, your mark and Menu, then the state, then Go to. Your
mark opens your menu, with your name, your rights and Sign out. The menu sits behind Menu, the same two menus as on a
wider screen, and Inbox comes first, then Overview. Words are
full-width buttons. The settings menu's screens and Record are read there and changed on a wider screen, which those
screens say.
A rules file's form reads whole there: each row of a table wraps, its fields over its buttons, and a long text shows in
a box that grows with it.

`mand admin` on your machine with no stack that answers opens on Issues. An area that is not built yet says what it will show and names the
issue that builds it. Any control that is not built yet is drawn switched off, with the words "Not built yet" and its
issue beside it. The issue's key links to your board when the stack has your board's address in `MULTICA_APP_URL`:
`MULTICA_APP_URL`, your workspace, then `issues/` and the key, the same shape as `notify.link`.

A word you give on the page, such as `hold` or `release`, follows one pattern: its button, then a question that says
what the word does, with the word and Cancel, then "You said hold on … at 21:52. Mandately records it on its next pass."
The word is recorded on the ledger as you, and nothing is posted on your board. The next pass of the watch reads it as
the same word said on the board: the same rights from `people.yml`, the same record and the same effect. A word you hold
no right for is drawn switched off where the screen knows its right, or refused at once, and the page names who holds
it.

A setting a screen lets you change follows one pattern too, drawn from its file's schema: its title, its help and the
field its value takes (a number, a text, a switch, a choice, a date, a list, a list whose order counts, a row of a
table, such as a plane or a live check, each of its values a field, a list of rows, or a rule table of When, Then and
Why rows, whose change across the table is one pull request). A role's, an agent's and a skill's file is set the same way, key by key between
its `---` lines, on Agents; its text below them changes in place as a whole, and a new file (New agent, New role, New
skill) shows the lines it adds before it opens. A choice another file keeps is read from that file: a model from
`prices.yml`, a zone from `zones.yml`, a skill from your team's. Under the field, the
layers say once where its value comes from: the default pack's file, the company's and your team's, each with its value
where it sets one and "no value" where it holds the file but not the key, or Mandately's own default with the file and
the constant in its code. The company layer is empty
until a second team joins: a screen of settings says so once, and a field shows that layer only when it holds a value.
The one whose value counts says "this one counts". A value nothing sets says "not set" once, with what that means: the
screen's own words, else the sentence the key's schema gives. A value no field fits yet is shown read-only, whole: on a
phone a long one wraps inside its box. Links
open the setting's page in these docs and its file in Files. Once you change it, the page shows the one line it changes
in the file as it is on main, what it changes in words and what the check says. The words are the screen's own, else
the setting's title with its new value and the one it replaces: "Hours it may wait: 48, was 24." Where Mandately's own
default gave the old value, the words name it, with its value where it is a constant: "Rounds of changes a review may
ask for: 3, was 2, Mandately's own default." Open as a
pull request opens it from your stack, titled `Rules: <file> <key>`. The answer says the change in words first, then the
pull request, the file and the key, and that the new value counts once the pull request merges, on the owner's go.
Discard puts the value back. Where your folder has no copy of the file, the pull request writes the default pack's file
with your change, and the page says so. A change the check refuses, a file that changed since you opened it, or a git
connection that opens no pull request is refused in words, and nothing opens. So is a change that sets a key no loader
reads yet, which would change nothing: the page names the file and the key, as "No loader reads <file> <key> yet",
and nothing opens. With no right in people.yml, each field
is switched off and says who can change settings, by the names people.yml gives them, unless its screen says why once
above it, as Company does. A lever, such as `pause` or
`capacity`, is said on your [control issue](../reference/words-and-levers.md#the-control-issue).

`mand admin` on your machine takes a word through your stack once you sign in there, as your stack's page does, and a
setting's pull request opens through your stack the same way. With no stack that answers, it takes no word and each
setting is read-only: give the word, or make the change, on your stack's page.

Rules forming sits on the Inbox's Rules forming tab and on each phase of Issues that a word ends. Each row is a rule
change that your answers are forming, with its count: "2 of 3" until you have given the same answer to the same ask on
3 issues, or the same answer that ends a phase (such as `ok` or `park`) on 3 items of one class, then "3 of 3: ready to
propose". Mandately opens the pull request on its next pass. Propose opens the same pull request now: the
button, a question that names the change, then a link to the pull request, which the owner approves. You edit no file by hand.
Propose is off when fewer than 3 answers are counted, when the git connection cannot open it yet, and for a person who
holds no right.

Two more buttons keep a change from opening before you want it. Each is kept on the [ledger](../reviews/rules-forming.md#rule-proposals-on-the-ledger)
as you, with the time, and the watch reads it on its next pass. Undo, beside each, takes it back.

- Not now, on a change ready to propose: Mandately goes on counting, and opens nothing on its own pass until the next
  same answer comes in. Propose still opens it at once.
- Never propose this, on any change still forming or ready: Mandately stops counting that answer to that ask. The row
  stays on the panel as "Never proposed", with the count it had. Undo counts it again, without the answers given
  while it stood.
[Rules forming](../reviews/rules-forming.md) says which answers count.

<!-- screens: app -->

## The flows

| flow | what you set there |
|---|---|
| Issues | how a piece of work moves, by its playbook: each phase, how it performed over the last 14 days, week by week, and in the watch week what the rules would have decided, its run budget, whose word ends it for each impact class, who does the work, the request template, the loops that act in it, and the rules that decide it |
| Pull requests | the states a pull request, or a push to main, moves through, the events that move it, how long it may wait in each, each a setting you change in place, and what the merge check holds, read-only |
| Ships | how merged work reaches users: the planes a change rides, the daily departure, the preflight, the deploy and the live check; each value of `ship.yml` is a setting you change in place |
| Incidents | an incident's five states, who holds each and how long it may wait, where incidents come from, how a fix is marked, and the shift, each a setting you change in place |
| Loops · On a schedule | every job Mandately runs again and again, how often, and the command it runs; the jobs Mandately needs show Must-have, with why, and cannot be removed. Loops (below) shows each with its runs and changes it in place, with the budget's and the key's states |

Each flow is a path of steps across the page, one row, with three lines on each step: its kind, its name and a keyword.
Choose a step and its settings open underneath in columns. Each column names its layer. Decide is what your team
changes, in words, on the step it changes. Connect is a bridge to your board or your git provider, set once and shown as
it stands. Core is the engine's rules, under Advanced.

<!-- screens: flows -->

### Advanced

What most teams never change sits collapsed under Advanced, marked Core, inside the step, phase or job it acts on. Show
opens it and Hide closes it. Every phase of Issues has one: its tables, one at a time, each with the file it is read
from, and below them the lifecycle editor. It holds every state of requests, builds, agent runs and steps, the kind
chosen by a switch, each with its category (backlog, unstarted, started, completed or cancelled: what the state means
whatever its name), how many sit in it now on your stack, and where its category comes from: set in your rules or in
the default pack, or Mandately's own default where `lifecycle.yml` leaves it out, with the key that sets it, such as
`.mandately/lifecycle.yml request.states.blocked.category`. Choose a state to read who holds it and how long it may
wait. Edit rules opens its values in place, each a setting: whether it ends the work, its category, who holds it, the
hours it may wait, the hours to the second ask, whom to ask then, the hours to the close and the state it closes to,
and under its own Advanced its ask, the routes and holds it waits behind and its review step. Below them are the kind's
own: a request's start and done states, the board statuses and the states a review's changes and pass move work to,
the minutes a run has to start and the events that move a run or a step. A block your `lifecycle.yml` leaves out is the
default pack's, and a change writes it into your file whole. The states of a pull request, an incident and a ship are
read-only here.

| where | what |
|---|---|
| Issues · the first phase | whose word starts the work, by class (`classes.yml`), and, with a `selection.yml`, the auto-release tables and the expedite ask |
| Issues · plan | with a `selection.yml`, who holds a slot, who may be admitted, who starts now, its class and the admission order; the plan's three checks (`playbooks.yml` `checks`) |
| Issues · build | what a change may touch, from its issue's consent; the lifecycle editor opens at a build's states |
| Issues · merge | whose go merges it, by class; the merge check, in its order; the owner's paths |
| Issues · ship | whose word ships it, by class; with a `selection.yml`, the trains; how long a ship may wait |
| Loops · On a schedule | how long a budget's month and a key's rotation may wait, beside the jobs that move them |

The merge check and what a change may touch are Mandately's own: no file changes them, so they are shown with every
row a must-have. The plan's three checks are rows of `playbooks.yml` `checks`, each a must-have too: a pack orders them
and never removes one, and the last row asks nothing. Edit rules opens their order, one choice, and each row's why, each
a setting. A file that names the three checks, or has none, runs Mandately's own rows.

A rule table, and a lifecycle's waits, are read-only until you choose Edit rules. Its must-have rows stay as they are:
each table's last row, Otherwise, and the rows that keep people's word (work whose class starts on a person's word is
never released for you; a task for a person, held work, work a person holds and a person already asked are never an
agent's). A change that removes one, changes one or puts a row above one is refused, and its message says what to do. A
row moved up or down shows once in its change: its lines, under how far it moves. A lifecycle your folder does not have
shows the default pack's; a change writes it into your file. Loops shows `lifecycle.yml` `writes` as the same table,
under Advanced, with no Edit rules to open first. Each row there is a setting: its change opens as a pull request of
`lifecycle.yml`, after the same check.

## Company, roles and zones

Every section of Settings, Company changes on Company itself: each value is a setting, in place. Connections show
there as your file has them, and change on each card of Integrations. Edit rules on a section opens the section's file
under Settings > Files, where a change opens as a pull request. Open its file, on a role's page and on an agent's page
under Agents, opens that role's or agent's file under Settings > Files too, and Agents' settings change each key in
place. Each section says it is a team rule that changes by pull request. A table of named rows has a button to add one,
such as Add a person, Add a model or Add a zone: it asks the new row's name, then shows its setting under the table.
Change on a row opens that row's setting there. The menu counts what each screen holds, as your rules are now.

People shows, for each person, a switch for each of `release`, `go` and `ship` (the owner's are ticked), every other
right your team adds as a switch on a line under them, and where the flows ask them: the phases their words end, and
for the owner the owner's paths and incidents. Each opens where it is asked. An agent's account shows on the same
table, and never signs in. Rights beyond the three words, under the table, says what each right your team adds lets a
person do (`people.yml` `rights`), each a setting. Add a right asks for its name and what it lets a person do.

Impact classes lists each class with whose word it needs, and Change on a class opens its row. Standing work, under the
table, lists the work that takes a class without anyone setting one: one issue by its key, or who files it and its
title, such as titles starting "Incident:" in Operations, filed by Ops. It is one setting, a row each, with its name,
issue, who files it, project, title and class.

Connections shows the board, git and the other connections `connections.yml` names, each value with where it comes
from. Each changes in place on its card on Integrations, where each alerts source, such as Grafana, Sentry or an uptime
probe, has a card of its own.

New role, on Agents > Roles, asks for the role's name, the default pack's role it starts from and who acts as it, then
shows the file it adds. Its model and zone are picked on its Settings tab, from `prices.yml`'s models and `zones.yml`'s
zones. A new model or zone is added on Prices or Zones, under Settings, Company.

On Flows > Pull requests, a state's Name renames it with every event that moves a change there, in one change. A rule
elsewhere that names the state, such as `start` or `done`, changes in Files.

## A change, and where it goes

A change belongs to one file. You make it on that file's page under Settings > Files, or on a setting a screen shows.
Each holds its own change, and nothing gathers changes from several screens.

A setting shows the line its change makes in the file as it is on main, what it changes in words and what the check
says. Then Open as a pull request opens that one file, or Discard takes the change back.

A file's page holds one change across its tabs. On Overview, a bar counts the changes not saved. Discard takes them
back, and Review and save, or Review the change on your stack, runs the check. The review says what each change does
in words, what the check says and the lines it changes in the file. Check again runs the check once more after
another edit. On Text, the whole file is yours to edit, with Check, Undo changes, and Delete file for a role's or an
agent's own file.

On your machine, Save writes the one file to `.mandately/` after the check, or Save into `.mandately/` when your folder
lacks it. It commits nothing: commit the file and open a pull request.

On your stack, Open as a pull request asks first, such as: "Open this as a pull request? It changes
`.mandately/people.yml`. Nothing is saved here; the owner's go merges it." Open the pull request opens it, and the page
names the pull request with a link to it. A change to `.mandately/` is among the owner's paths, so it waits for the owner's go.

Leaving a file's page with a change not saved asks first: Discard your changes? Keep editing stays on the page, and
Discard and leave drops the change. Closing the tab asks too.

<!-- screens: files -->

<!-- screens: terminal -->

## What it does and does not do

- It listens on `127.0.0.1` only, and answers only its own address. Each call carries the token from the address, so
  another site open in your browser can neither read nor change your rules.
- It writes only the rules files in `.mandately/` and its `roles/` and `agents/` folders, and only after the check. A
  file that changed on disk since the page read it is refused: discard your change and open the file's page again.
- On your machine, it commits nothing and opens no pull request from a file's page or a setting. It calls your stack's
  page alone, and only once you sign in there: every screen's read and every word go to your stack, as you, and your
  stack does what its own page does with them. Your token goes to your stack's sign-in once and is never kept. With no
  stack that answers, it asks your stack's address who is signed in each time the page loads, and reads nothing else
  from the network: the issue page and every screen that reads your ledger say "Not read yet".
- On your stack, it writes nothing on the server but your own settings on You, beside the ledger and never on it. A
  session cookie your browser keeps for that page replaces the token in the address. It calls your Multica, with your own token, to read who signed in and, on the issue page, the
  issue's description. It calls your git provider, through the watch's git connection, to open a pull request you
  asked for. On You, it ends a session of yours you sign out.
- On your stack, it leaves the ledger to the watch, the scheduled jobs and your agents. At most four of its reads hold
  a connection to the ledger at once, however many pages are open, and a read past them waits for a free one. A word
  you give or an action you take never waits behind them, and neither does the watch's pass. Your menu's counts are
  read once a pass for all your open pages. A page you close is let go within 15 seconds, even behind a proxy that
  keeps the connection half open.
