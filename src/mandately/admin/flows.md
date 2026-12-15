<!-- area: 1120 Flows Issues -->
<!-- read again: 20 Flows -->
<!-- in docs/workspace-management/the-app.md: flows 10 -->
### Issues

Issues shows how a piece of work moves, by its playbook (`playbooks.yml`). Above the path, the playbook switch chooses
one, such as `change` or `epic`, and beside it the class switch chooses an impact class by its name, such as "what users
see". The path is the playbook's phases. An optional phase is hatched, and its condition says what turns it on. Each
phase says the words that end it and who says them for the chosen class, with a circle for each person who may, and, on
your stack, its first number of the last 14 days. Every row names the rule that decides it, with its file and key, and
every value says where it comes from: your rules or the default pack, its file and its key.

The playbook, phase and class you choose are in the address, such as `/flows/issues?playbook=change&phase=build&class=C`,
so Back, a new tab and a link you send all open them. The switches and the path draw at once, from `playbooks.yml`,
`classes.yml` and `people.yml`. The last 14 days take longest, so they are read behind the page: each phase's numbers
show their shape in grey until they land. A phase's loops, its Advanced and the request template read
`lifecycle.yml`, `selection.yml` and `sensitive.yml` only once they are drawn, each in its own shape until it lands.

Choose a phase and it opens underneath:

| part | what it shows, and what you can do | the rule |
|---|---|---|
| The phase | its name, what it produces and the file it is kept in, and the rule changes your answers are forming at it, with Propose (above): at release, merge and ship the line of `.mandately/classes.yml`, at any other phase its `who` line in `.mandately/playbooks.yml` | `playbooks.yml` `playbooks.<playbook>.phases` |
| How this performs · last 14 days | each of the 2 weeks as a bar: the items whose phase ended in it. Under the bars, the 14 days: for the first phase, releases and the wait for them; for plan and build, the items and their runs, and those past their budget; for review, the time in review; for merge, the merged changes; for ship, the ships; for an incident, those opened and closed. Every other phase gives the items it ended, their median time in it, the items in it now and what ended each, such as Parked or Sent back. A phase whose every count is nothing says "Nothing recorded for this phase in the last 14 days." [How reports are derived](../insights/how-reports-are-derived.md#by-playbook-phase) gives each number's definition. | `core/phases.py` `evidence` |
| What the rules would have decided · watch week | while your watch week stands, the decisions the rules made at this phase since the watch began: how many would have gone ahead alone, how many would have asked, and how many times your team did the same. Each decision counts at the phase the issue was in when it was made; the word that ended a phase counts at that phase. | the rules that judged them, such as `classes.yml` `classes.C.start` |
| Its budget | for plan and build, the run budget: the runs an agent may spend before a person is asked, a setting: change it and the page shows the one line, what it changes, and Open as a pull request. With Change whose word or Edit rules, what the phase produces, what turns it on, the rows its exit is checked by and the rows that run it again are settings too. | `playbooks.yml` `playbooks.<playbook>.phases.<phase>.appetite`, `produces`, `optional`, `exit_check`, `again` |
| What ends it, and whose word | the words that end the phase and who says them for each class: nobody, the owner, whoever holds a right, or a role. Change whose word opens them in place: the exit words, and whose word for every other class and for each class, a choice of `alone`, the owner, a right or a role. Each opens as a pull request of its own. | `playbooks.yml` `playbooks.<playbook>.phases.<phase>.exit`, `who` |
| Who does the work | the roles that may do the phase, with a way to give it another role, and the agent behind each: where it runs, online or not, and whether its sign-in is proven, as Agents reads them | `roles/*.md` `may` |
| The request template | what a request of this playbook starts with: the questions the Planner asks, and what an item of its plan names, by kind of filing; the consent lines each class needs, the chosen class marked, with a link to where they are set (Settings, Company, Impact classes); and the board metadata that routes it. A person still types a wish; the Planner fills the rest. Read only here: the chosen playbook's template changes under Advanced at the first phase, with What a filing names. Under Advanced, the board marks: each metadata key Mandately reads, a setting, and what marks a ship or a host-session item: one line says where it comes from, with "no fields" where it has none, then each field with its values, with a way to add a field. | `selection.yml` `params.filing.needs.<playbook>`, `classes.yml` `classes.<class>.consent`, `playbooks.yml` `marks` |
| Loops on this phase | each loop that acts in the phase: what starts it and what it does, each a link to Loops, then the loops that act on every phase, and All loops. A `reactions` row acts where its states are, else where its fact happens. Beside them, the loops a phase's own rules set: its run budget's hold, what sends it back (`again`), what its word waits for (`exit_check`), and for plan and build a run that did not start and who a run's end wakes. | `lifecycle.yml` `reactions.<name>`, `run.starts`, `run.wakes`; `playbooks.yml` the phase's `appetite`, `again`, `exit_check` |
| Advanced | the rule tables that decide the phase, and the lifecycle editor, below; the tables of `selection.yml`, each with the values it reads, are changed in place (below) | each table's file, such as `selection.yml` `admission` |
| The playbook, and every playbook | under Advanced below the phase: when the playbook runs, whether it starts without a release and its definition of done; the default playbook, the zoom lines and each kind's share of the mix, each a setting. The four kinds of work are Mandately's own and change in Files only. | `playbooks.yml` `playbooks.<playbook>`, `default`, `zoom`, `mix` |
| What holds work and who takes it | under Advanced below the playbook: what each wait holds back (work, a change's test box, a merge), who holds work, what a plan adopts, where no plan is filed, what lifts a hold, the learnings' key, and how host-session work is taken, each a setting. The marks of host-session work stay in Files, as a mark may name a list of values. | `lifecycle.yml` `waits`, `holders`, `adoption`, `plans`, `hold`, `learnings`, `hosts` |

Under Advanced, each table of `selection.yml` sits at the phase it decides. At release: the auto-release's pass, its
rule and who it may propose, expedite asks, what a filing names and the widening on evidence. At plan: who holds a
place in progress, who may be admitted, what starts now, the class of service, the rework line and the sensitive
roll-up. At build: the loop breaker and work a wake did not move. At merge: refused merges. At ship: the train's
tables. A table shows where your file or the default pack holds it; a control plane's tables come all together, so a
file without them shows none of them.

Each row reads #, When, Then and Why, and names its rule, such as `selection.yml admission[3]`. A must-have row is
locked and says why: the last row, which catches everything, and a row that keeps a person's word. A row that reads
`metadata.host_session` says Host-session work. The tables are read-only until Edit rules. Then a row moves up or down
past rows that are not must-haves, Change opens it (each fact off, yes or not, the terms over the issue's metadata where
the table reads them, its verdict and its why), and × removes it. + Add a row puts a new row just above the last row, which
catches everything, and below every other must-have, since the first row that matches decides. The table is one setting: its lines, what the change does in words and Open as a pull request, one pull request for
the whole table. The check refuses, in words, a must-have moved or removed, a fact the table does not know, a table
without its last row, and a table that leaves work of a class stuck before done.

Under each table, the values it reads are settings too, each with where its value comes from: the order its keys sort in,
the windows (days, from and until), the time zone, work in progress, the expedite limit, the product and harness split,
the auto-release's projects and sizes, delegation, release by delegation, standing issues, work that counts as
released, the loop breaker's numbers, the widening's numbers, what waits on no agent and the chosen playbook's request
template. The facts the auto-release reads from `classes.yml` say which classes start alone now, each with its rule;
a class's start changes on Settings > Company.

Each value of `playbooks.yml` and of `lifecycle.yml`'s requests, builds, agent runs and steps is a setting (read how a
setting works under [How the app works](#how-the-app-works)): its change opens as a pull request from your stack, and `mand admin` signed
in to your stack opens it there. The check refuses a phase left with no exit word while its `who` stays, an exit word
nobody says, a state no event reaches, and a word for a class that nobody holds: a request of that class would never
get past the phase. Under Advanced, the tables of `classes.yml`, `sensitive.yml` and `selection.yml` and the values
they read are settings too. With no right in `people.yml`, every field, Change whose word and Edit rules are switched
off. One line at the top of the screen says why. A phase's name, its `exit_check` and `again` rows, a state's time
limits, the playbooks themselves and the order of their phases change in Files.
