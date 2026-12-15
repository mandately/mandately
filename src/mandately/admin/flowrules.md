<!-- area: 1130 Flows Pull requests -->
<!-- area: 1150 Flows Incidents -->
<!-- read again: 42 Flows · Pull requests and Incidents -->
<!-- in docs/workspace-management/the-app.md: flows 15 -->
### Pull requests

Pull requests, under Flows, shows how a pull request, or a push to main, moves from opened to merged, and what the merge
check holds beside it, from `lifecycle.yml`, `sensitive.yml`, `classes.yml` and `selection.yml`, and each value changes
here, in place. Work · Pull requests shows each open change; this screen shows the rules they follow. The path across
the top is a change's states up to its first end, with its other ends beside it, each with the events that move a
change there and, on your stack, how many changes are in it now. Choose a state; its settings open underneath. Each
state, Merge check and Checks and reviews is a tab at its own address, such as
`/flows/pull-requests?tab=merge-check`, and reads its own settings as it opens, each in its shape until it lands.

| part | what it shows and changes | the rule |
|---|---|---|
| Events | each event from your git provider that moves a change to the state, with the state it moves to as a choice; Add an event lists the others, each with where it moves a change now, and takes the one you choose from that state, as an event moves a change to one state; once its pull request opens, the screen says so where it was, and Add an event leaves that event out until it merges | `lifecycle.yml` `change.events` |
| When nobody answers | how long a change may wait in the state, when it asks again and whom it asks third, with the sentence they add up to | `lifecycle.yml` `change.states.<state>` `timeout_h`, `repeat_h`, `escalate_to` |
| This state | its name, renamed with every event that moves a change there (a rule elsewhere that names it, such as a reaction, changes in Files; a state needs a name); who holds a change there, with the people that names; and whether it ends the change | `lifecycle.yml` `change.states.<state>`, `owner`, `terminal` |
| Advanced: the rest of a state | its category, the holds its waits wait behind, the ask it posts with the routes, holds and replies it reads, and its own review step (whose review, and its rounds) | `lifecycle.yml` `change.states.<state>` |
| What the merge check holds | the owner's paths, the credential names a change may add, generated paths, the largest file, the rounds of changes before a person decides, the checks known red, each with the issue that makes it green, and the Steward: its agent, the paths it decides alone and its canary. Each is one key of its file, one field wherever it is drawn. Under the Steward, on your stack, the weekly canary's last result as the ledger keeps it, such as "Steward asked for changes and named the planted instruction.", with its issue and time; after a failed one, that the Steward path is off until the owner says `go` on its issue. The fold's line says the last result too | `sensitive.yml` `go_paths`, `keys.names`, `generated`, `max_blob_mb`, `known_red`, `steward`; `classes.yml` `review_rounds`; `core/steward.py` `last_result` |
| When its checks stall or fail | how long a change that passed its merge check waits with none of its checks started before it is moved, one fresh run before a red is told to its agent, how many times a red commit's failed jobs run again, and the command your CI runs the tests with | `lifecycle.yml` `change.unstarted_after_min`, `change.red_retry`, `change.reruns`, `test_command` |
| When main is red | folded at rest: the ends that are red, how often failed jobs run again, what a red main holds, who a red that stays wakes, when it is an incident, where a flake is said and how a failed test is found in a check's output. A red main's own states are written in Files | `lifecycle.yml` `main` |
| When work closes on landing | folded at rest: what keeps work whose change merged open, the work a merge never closes, what undoes an agent's done, who hears of a refused land and how long work stays open after its last sub-issue closed | `lifecycle.yml` `landing` |
| Wait for a first review | on your stack, the median hours from opened to a first review by someone else, for each of the last 4 weeks, with how many changes had one, beside the baseline's; a week where none had one says Not measured | `core/metrics.py` `review_wait_median_h` |
| Advanced | the merge check's own rows, in order, locked; whose word starts, merges and ships each class's work; and what Mandately does when your forge refuses a merge, its must-have rows locked as Files locks them | `core/gate.py`, `classes.yml`, `selection.yml` `refused` |

<!-- in docs/workspace-management/the-app.md: flows 25 -->
### Incidents

Incidents, under Flows, shows how an alert or a filed incident moves from open to closed, from `lifecycle.yml`,
`connections.yml` and `shift.yml`, and each value of `lifecycle.yml` and `shift.yml` changes here, in place. Work ·
Incidents shows each incident; this screen shows the rules they follow. The path across the top is an incident's five
states, each with who holds it and how long it may wait, and on your stack how many incidents are in it now. Choose a
state; its settings open underneath. Each state, Fixes and asks and Shift and services is a tab at its own address, such
as `/flows/incidents?tab=shift-and-services`, and reads its own settings as it opens.

| part | what it shows and changes | the rule |
|---|---|---|
| Who | who holds an incident in the state, asked first when it is late, and where those people come from, such as `team · people.yml · owner`; and whether it ends the incident: only `closed` does | `lifecycle.yml` `incident.states.<state>` `owner`, `terminal` |
| When nobody answers | how long it may wait, whom it asks, again and third | `lifecycle.yml` `incident.states.<state>` |
| Advanced: the rest of a state | its category, the holds its waits wait behind and the ask it posts | `lifecycle.yml` `incident.states.<state>` |
| Sources | each alerts source that opens incidents (Grafana, Sentry, uptime probes); with none, people file incidents on your board. They change on [Integrations](#integrations) | `connections.yml` `alerts` |
| How a fix is marked | the board labels, projects and fields that mark an issue a fix, each a name and the value that marks it, kept as written and each name once; the fix's own issue naming its incident (`fixes_incident`, Mandately's own default `core/incidents.py` `MARK`); and a merged commit's `Fixes-Incident: <incident>` line, which links the change as that incident's fix where the git connection reads merges. The change fail rate and the time to recover count a marked fix | `lifecycle.yml` `fixes`, `core/incidents.py`, `adapters/github.py` `FIXES_INCIDENT` |
| How an ask is marked | the title pattern that finds an ask issue, the board fields that mark one, the board status it is filed in and the fields it is filed with | `lifecycle.yml` `asks` `title`, `metadata`, `status`, `extra` |
| Shift and services | for each trigger on an incident: its severity, the kinds of work that start first while the shift stands and the state that ends it, its rows as they read, and its rows and what it starts first as settings; the other triggers (a budget spent, a finding or a due date) under Advanced; the classes that keep their place and what starts first for every trigger; the quiet period, its count of the watch's passes said as a time from the watch's cadence (`schedule.yml` `jobs.watch.every`), after which the owner is asked for the next project or a push on debt; and the services you measure, each with what it measures, its target, window, owner and alert, and what its spent budget raises: the triggers that read it (`budget_<service>`, true once its alert fires), or that none does; Remove taking one out and Add a service naming a new one, which says once its pull request opens. A trigger a spent budget raises says so, such as "the api budget is spent" | `shift.yml` `triggers`, `starts_first`, `keeps`, `quiet`, `services`; each service by the trigger that reads its budget, such as `triggers.api-budget` |

On both, each value is one setting: its field, then where its value comes from, as each layer that holds the file, the
one that counts marked, such as `team · lifecycle.yml · 24 · this one counts`; the company layer, empty until a second team, is said once at the top of the screen. `the default pack` counts where your file
leaves the key out and Mandately reads the pack's; Mandately's own default names the file and the constant it comes
from, such as `core/policy.py` `ROUNDS`. A change shows the one line it makes in its file and what it changes, in words;
Open as a pull request opens it, and the new value counts once the owner's go merges it. When the check refuses the
change it says why, in the words a load would, such as an event every change needs taken out or review rounds below 1,
and nothing opens. Your `lifecycle.yml` without a `change`, `incident` or `asks` block takes the default pack's whole,
so a change there writes the pack's block into your file with it. Without a `shift.yml` no trigger raises a shift; a
change to it writes the default pack's into your folder. A trigger itself, a state's time limits and its close, and
what a person's reply does to an ask change in [Files](#files). With no right in `people.yml`, every field is switched
off, naming who may change settings, and one line at the top of the screen says why. `mand admin` on your machine shows
the same, signed in to your stack; with no stack that answers, it shows the rules read-only, without the work in each
state or the weeks.
