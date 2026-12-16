<!-- area: 1160 Flows Loops (every automation your rules run) -->
<!-- area: 1170 Flows Heals (what Mandately fixes by itself, and how often each fix holds) -->
<!-- counted: 90 Loops -->
<!-- in docs/workspace-management/the-app.md: flows 30 -->
### Loops

Loops, under Flows, shows every automation your rules run, in one list: each row of `lifecycle.yml` that Mandately acts
on when a fact holds (`reactions`, a state's `limits`, `run.wakes`), and each job of `schedule.yml`. A loop decides by
its rule row, never by a model; an agent does the work it hands out. On your stack it reads your ledger and says when it
was read: "As of 10:42", with Read again. `mand admin` on your machine shows the same once you sign in to your stack
there; with no stack that answers, it shows the loops your rules hold, without their runs.

The list is at `/flows/loops`, each of its tabs at its own address (`?tab=event`, `?tab=schedule`), and it reads each
loop's row alone: its name, what starts it, what it does and its last runs as marks. Choose a loop and its page opens at
once from its row (`/flows/loops/event%3Areactions.after`, its kind and key), then reads its own part. Its 3 sections
are each at their own address and read on their own: Overview (the plain address), Runs (`?tab=runs`) and Rule
(`?tab=rule`). A loop on an event shows its runs 50 at a time, newest first, with how many there are in all, Previous
50 and Next 50, and the page in the address (`?page=2`); J and K move along them. A job's Runs show its last run, its
next and Run it now from the loop's own read; its Rule reads its versions and what it changes in place.

| part | what it shows | the rule |
|---|---|---|
| All, On an event, On a schedule | how many loops run, and the table: each loop by its name with its rule and file under it, what starts it, what it does in one line, and its last runs as marks: a filled dot for done, a ring for skipped, a square for failed, an open square for a run a person stopped with Stop this run, after a square for each failed run before it | `lifecycle.yml` `reactions`, `schedule.yml` `jobs` |
| A loop's name and what it does | each loop's name as a person reads it, its rule's `title`, and its `does` line, each with its rule. A row or a job without them shows its own name and what it does in Mandately's words: its action, or the command it runs. Every loop of the default pack has both. | `lifecycle.yml` `reactions.<name>.title` and `.does`, `schedule.yml` `jobs.<name>.title` and `.does` |
| Last run failed | first on the page, each job whose last run failed: when, its exit code, the lines it printed last, Open in Hatchet where your stack links Hatchet, and Edit the rule | `core/queue.py` `schedule` |
| A loop on an event | what starts it (its fact, the kinds and states it reads, how many minutes after), what it checks (each hold it waits while, in words with its rule, such as "a hold stands on the work", and how many times it acts), what it does (move, wake, ask, assign, stop, restore or adopt), who acts (Mandately), its rule with where it comes from, and whether it acts on the board now or records only, such as in your watch week. On Runs, its runs from the ledger, newest first, 50 at a time: the issue, what it did (on one line, whole under the pointer), and when. What it did is said in words: who it woke by name or role, such as "Woke Builder", never an email address, and the time only beside it. A skipped run read its fact and acted on nothing: the fact came before the row first ran, or there was nobody to wake. | `lifecycle.yml` `reactions.<name>`, `lifecycle.yml` `writes`, `core/reactions.py` `RULES` |
| A loop on a schedule | its cadence and command, and for a must-have job the line `schedule.yml` gives it, on its row and in its panel, its last run with how long it took and who asked when it was a Run now, its next run, and what runs it: Mandately's stack for the watch, the dashboards and the baseline, the watch's pass for a `with: watch` job, else Hatchet or the queue (`mand schedule`). Each job of your own schedule is listed the same way. The jobs, their last runs, their next and what runs each are what `mand schedule --list` prints. | `schedule.yml` `jobs.<name>`, `core/schedule.py` `STACK_VERBS`, `core/queue.py` `schedule` |
| Run it now | on a job's Runs tab: your word that the job runs once, outside its time, kept on the ledger as you. Its scheduler, the queue or Hatchet, takes it within a minute and runs it once; that run is then its last run, with your name, and its next run stays as it was. A Run now that waits says who asked and when, so nobody asks twice. It needs `release` in `people.yml`; without it the button is off and names who may. On your stack, the watch service takes a Run now on the baseline job itself, as Measure again on Reports. Your stack refuses it in words, and keeps nothing, where nothing can take it now: the watch or the dashboards, which the stack runs in their own services, the baseline while the watch service is stopped or busy for over 5 minutes, a job run by timers of their own, one running now or one already asked. | `core/queue.py` `ask`, `core/queue.py` `take_stack`, `people.yml` `release` |
| Stop this run | on a job's Runs tab, after Run it now, while its last run has not finished: your word that its scheduler ends that one run, kept on the ledger as you. The queue ends it within 5 seconds, Hatchet within a minute. A run left half-done, which nothing runs any more, reads stopped at once. A Stop that waits says who asked and when, so nobody asks twice. The run is then its last run, stopped, with who asked and when, and never counts as failed. It ends this run only, never all work as `stop` on the control issue does. It needs `release` in `people.yml`, as Run it now does. Your stack refuses it in words, and keeps nothing, for the watch or the dashboards, which the stack runs in their own services, a job that is not running, and one already asked to stop. | `core/queue.py` `stop_run`, `people.yml` `release` |
| The watch's last pass | on the watch's own job: when it ran and how long it took, the events it read and the new transitions they made, the entries it recorded and on how many rows, the units of work your rules refused, each credential taken out before recording by its kind and field (never its value), and whether the chain holds over what it recorded, or where it breaks | `core/passes.py` `pass:last` |
| Edit the rule | the loop's rule as fields in its panel, each one setting: for a job its name, what it does, how often, at what time and on which day where its cadence takes them (how often a pick of the cadences the schedule reads, on which day a pick of the weekdays for a weekly job and of the days 1 to 28 for a monthly one), its command, the condition it runs on and its exit code for nothing to do; for a loop on an event its name, what it does, when it holds, what it does then, why, how many minutes after, within how many hours and how many times. Each field says where its value comes from, and a change shows the one line it makes and opens as a pull request. A must-have job's command stays as it is, with why, and so does a reaction's wait for a person's hold, pause or release, each term with what it means. | `schedule.yml` `jobs.<name>.<key>`, `lifecycle.yml` `reactions.<name>.<key>` |
| Turn it off, Turn it on | the change that removes the loop's job or row from its file, shown as its lines, then opened as a pull request; a change still waiting in its fields is dropped, and it says so. A loop of the default pack your file leaves out turns back on the same way. A must-have job stays on. | its file and key |
| Add a job | a new job's name, then its row: how often, its command and the rest, each a column | `schedule.yml` `jobs.<name>` |
| Advanced: when a pass writes to the board | the rows of `writes` as one rule table, as on Issues: in order, each fact with what it means, one row open at a time to change, a row moved up or down, added above the last row or removed, and the whole table one pull request; the rows that keep a hold, a stop, a pause, the watch week or the owner's adopt, and the last row, are must-haves, locked, each with a Must-have badge and its why once | `lifecycle.yml` `writes` |
| Advanced: when a job is late | how late, failing or slow a job or the watch is before Mandately tells you | `schedule.yml` `limits` |
| Advanced: when work is quiet and a finding comes back | how long work no rule moves is quiet before it is a crack, and how long a host session holds its work; when a finding that keeps coming back files one request, from how many times in how many days to the sections its plan fills, where it is filed and its consent, how long a heal must last to hold, and the target each upkeep number is read against; and the last line of what Mandately posts | `lifecycle.yml` `cracks`, `repeats`, `signature` |
| Advanced: who holds a budget and a key | each state of a budget's month, who holds it and how long it may wait before they are asked, again and then whom; each state of a key, who holds it | `lifecycle.yml` `spend.states`, `rotation.states` |
| Versions | among the last 8 commits of its file, those that changed the loop's own row, newest first, with what changed in it, such as "within_h changed" or "the row added". A loop of the default pack changes with Mandately. | the rules' history on main |
| Off | a loop of the default pack your own file leaves out: it does not run. Your file turns it back on. | its file and key |

Each change opens as a pull request; nothing changes until it merges. Where your `lifecycle.yml` has no `reactions`
or `writes` of its own, the default pack's run, and a change writes all of them into your file with your change. The
check refuses a change that removes a must-have job or changes what it runs, a cadence the schedule cannot read, a
change to a must-have `writes` row or a row above one, and a reaction that stops waiting for a person's hold, pause or
release; it says which, in words. A loop whose rule is no row Loops holds, such as a state's time limits, opens its
file in Files instead. Turn it off replaces a change still waiting in the loop's own fields, and says so. With no right
in `people.yml`, Edit the rule, Turn it off, Add a job, Run it now and Stop this run are switched off, every field is read only, and
Loops says why once, at its top. The ledger keeps
what a loop on an event did; a write the board refused is said in the watch's pass and tried again on the next. A job
keeps its last run only.

<!-- in docs/workspace-management/the-app.md: flows 35 -->
### Heals

Heals, under Flows at `/flows/heals`, shows what Mandately fixes by itself when the watch finds something wrong: each
row of `heals.yml`, yours beside the default pack's, one card each. On your stack it reads your ledger, says when it
was read, and shows how often each heal held. `mand admin` with no stack that answers shows the rows alone.

| part | what it shows and changes | the rule |
|---|---|---|
| Heals, last 7 days | how many heals ran over the last 7 days, how many are still inside the hours a heal must last, and the heals that hold: how many held of those that held or came back, against the target each heal is held to | `lifecycle.yml` `repeats.hold_h`, `repeats.targets.heals_held` |
| A heal | its name with its rule and where it comes from (your rules or the default pack); the finding it reads, by its kind as `mand health` names it; what it does, its `does` line or its action; when it checks: how long it waits, how long after each heal the finding must be gone, and how many heals at most; and who a finding still there goes to next | `heals.yml` `heals.<name>` |
| Its heals | over the last 7 days, its heals, how many held and how many came back on the same subject within the hours a heal must last, the share that held, amber under its target, and the day of its last heal. These are the numbers `mand report` and Overview's Running without a person read. | `core/metrics.py` `upkeep` |
| Off | a switch: on, the heal stops, and a finding it read goes on as the heal for other findings sends it. Its change writes `off: true` on the row in your `heals.yml`, as Files would, and opens as a pull request. | `heals.yml` `heals.<name>.off` |
| Change this heal | the whole row, folded at rest: its finding, its action, the text a wake says, how long it waits and checks, how many heals, who it goes to next and what a role may do by hand | `heals.yml` `heals.<name>` |
| The daily digest | when the one digest a day of the findings no heal fixed goes to the people their rows name | `heals.yml` `digest_at` |
| Commands a heal may run | folded at rest: each command, the pack's and yours, with what it acts on, whether it can be undone and who may run it | `heals.yml` `commands` |
| Standing consents | folded at rest: the commands a person agreed may run unasked, each on one kind of finding | `heals.yml` `consents` |

Each change opens as a pull request; nothing changes until it merges. A row of the default pack your file does not
have is written into your file with your change, as Files writes it. With no right in `people.yml`, every field is read
only, and Heals says why once, at its top.
