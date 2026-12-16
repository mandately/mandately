# Loops

A loop is anything your rules run again and again, with no person asking each time. Each one decides by its rule row,
never by a model, and an agent does the work it hands out. Loops, under Flows in the app, shows them all in one list:
each row of `lifecycle.yml` `reactions` that acts when a fact holds, and each job of `schedule.yml` `jobs`. Before any
loop writes to your board, `lifecycle.yml` `writes` decides whether it may.

<!-- figure: loops | Flows, Loops: every automation your rules run, in one list, each with its rule and its last runs. -->

## Every loop of the default pack

Without files of your own, these run. A file of your own replaces the default pack's rows or jobs, and Loops lists
yours the same way. Each name and line is the row's own `title` and `does`, read from the default pack as it ships.

<!-- loops -->

## A loop on an event

A row of `lifecycle.yml` `reactions` acts once a fact holds on a row of your ledger: a run ended, a change waits on a
red check, a request has no plan. It is `when`, `then` and `why`: when all its terms hold, it does what `then` says.
It may move the work, wake someone on it, ask the owner, or give it to an agent. A row acts once for each fact, and
each act is a record on the ledger. Read [Reactions](../reference/rules/lifecycle.md#reactions) for every fact and every act.

The same kind of row decides what a run's end wakes, `lifecycle.yml` `run.wakes`, and what a state's time limit does.
Loops lists those too. A loop whose rule is no row Loops holds, such as a state's time limits, opens its file under
Settings, Files.

Each row waits while a person's word holds the work: a `hold`, a `pause` or work that waits for its `release`. The
app refuses a change that drops that wait.

## A loop on a schedule

A job of `schedule.yml` runs on a cadence: every minute, every 10 minutes, every day at 18:30. It runs a `mand`
command or one of your own, or it is a step of the watch's pass. The jobs Mandately needs are must-haves, each with
why, and stay on. Read [The schedule](the-schedule.md) for every setting of a job and when one counts as late.

## When a pass writes to the board

`lifecycle.yml` `writes` is one table that decides every write a pass of the watch makes to your board. Its rows skip a
write in the watch week, while a hold or a stop stands, and before the owner's adopt. A write the rows skip asks nothing
of your board, and the pass still records every event. Read [`writes`](../reference/rules/lifecycle.md#writes).

## On Loops in the app

Loops reads your ledger and says when it read it: "As of 10:42", with Read again. Each loop shows its name, what it
does and its rule, with its file. Its last runs are marks: a filled dot for done, a ring for skipped, a square for
failed, and an open square for a run a person stopped with Stop this run (`core/queue.py` `stop_run`). A job whose last
run failed comes first.

- **Its runs.** For a loop on an event, what it did, on which issue and when, newest first. For a job, its last run,
  how long it took, and its next run.
- **Run it now.** Your word that a job runs once, outside its time, kept on the ledger as you. It needs `release` in
  `people.yml` (`core/queue.py` `ask`).
- **Stop this run.** While a job's last run is still going, your word that its scheduler ends that one run, kept on the
  ledger as you. The run then reads stopped, never failed. It ends this run only, never all work as `stop` on the
  control issue does. It needs `release` in `people.yml`, as Run it now does (`core/queue.py` `stop_run`).
- **Edit the rule.** The loop's rule as fields. Each field says where its value comes from, and a change shows the one
  line it makes, then opens as a pull request.
- **Turn it off, Turn it on.** The change that removes the loop's row or job from its file, or puts a default pack's
  loop back, as a pull request. A must-have job stays on.

<!-- figure: loops-advanced | Flows, Loops, under Advanced: the hours a heal must last to hold, and the target each upkeep number is read against. -->

Read [The app](../workspace-management/the-app.md#loops) for each part of the screen.

## When a loop goes wrong

A rule that wakes an agent can wake it on every pass. Before a rule wakes an agent on an issue, Mandately counts that
agent's runs there. More than 5 in 60 minutes, and the rule wakes it there no more. Read
[Loops](../work-and-ships/who-starts-first.md#loops) on Who starts first for the breaker and its `loop` table.

## Read more

- [The schedule](the-schedule.md): every job, how often, and its limits.
- [Reactions](../reference/rules/lifecycle.md#reactions): each fact a row reads and each thing it does.
- [The app](../workspace-management/the-app.md#loops): every part of the Loops screen.
