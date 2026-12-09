# Upgrades

A new version of Mandately keeps your ledger and your rules. `mand upgrade` shows what the new version changes in
them, and makes the change when you add `--apply`. Each rules file says the layout it is written in under `format`,
and the ledger keeps its schema: `mand upgrade` moves both on. Back up first: read
[Backups and restore](backups-and-restore.md).

<!-- figure: upgrade | Settings, Upgrade: what this version changes in your ledger and your rules, before anything is applied. -->

## What an upgrade can change

Three things can change between versions, and the [Changelog](../reference/changelog.md) says when each one did.

- **The ledger's schema**, the shape of the tables the ledger keeps. A new version migrates the ledger one step at a
  time. Each step keeps every row, every entry of the hash chain and where the watch stopped. A step that would change
  any of them is undone, and the ledger stays as it was.
- **The rules' format**, the layout of the files in `.mandately/`. Each file says its format under `format`. A new
  version still reads the older format, so your rules keep working until you change them by pull request.
- **The row layout** of `mand ledger --kind <kind> --json`, the keys of [each row](../reference/ledger-kinds.md#rows-of-one-kind) and
  their order. Your scripts read it, so a version that changes it names the change as a breaking one in the Changelog.

A version never opens a ledger or rules that a newer version wrote. It names both versions and stops, so nothing
goes backwards.

A new version can also add a path that the default pack always asks the owner's go for, such as `skills/*`. Your own
`.mandately/sensitive.yml` keeps the paths you chose, so `mand upgrade` names the new one and you add it by pull request.

## Upgrade on your machine

::: steps
::: step Stop the watch
Stop `mand watch` in its terminal with Ctrl+C, or stop the service that runs it.
:::

::: step Back up the state folder
The ledger and the baseline live in one folder per repository, `~/.local/share/mandately/<owner>-<repo>` unless you
set `MANDATELY_HOME`. Copy it while the watch is stopped:

```bash
cp -a ~/.local/share/mandately/<owner>-<repo> ~/mandately-backup
```
:::

::: step Install the new version
```bash
pipx upgrade mandately
```
:::

::: step See what changes
Run this inside the repository that holds your rules:

```bash
mand upgrade
```

It says which schema your ledger is at and which format your rules are in, and what the new version would change.
It changes nothing:

```text title="Output"
Mandately 0.1.0 writes ledger schema 5 and reads rules format 5.
Ledger: schema 3. Applying migrates it to schema 5, in 2 steps. A step that changes any entry is undone.
Rules: people.yml, classes.yml, sensitive.yml, lifecycle.yml and prices.yml in .mandately/, all in format 5. Nothing to rewrite.
To make these changes, back up your state folder, stop mand watch, then run mand upgrade --apply.
```

The version numbers are an example. When it says there is nothing to migrate and nothing to rewrite, start the watch
again: you are done.

It also names each path that the default pack always asks the owner's go for and your `.mandately/sensitive.yml`
lacks. An install made before your skills reached agents lacks `skills/*`, so a change to a skill merges without the
owner's go:

```text title="Output"
Rules: the default pack always asks the owner's go for `skills/*`, and your sensitive.yml lacks it. In the pack's words: your team's skills, each an instruction to every agent that holds it. To add it, open a pull request that puts "skills/*" under `go_paths` in .mandately/sensitive.yml. Applying leaves sensitive.yml as it is: if you left the path out on purpose, nothing needs to change.
```

Applying never adds the path. Which paths need the owner's go is the owner's call, so the change is a pull request
like any other change to your rules.

When your `.mandately/connections.yml` turns every write of the board on with `writes: true`, it says that this version
turns them on one at a time. Applying writes each as its own key, set to `true`, so the watch does the same as before.
Read [One write at a time](../integrations/multica.md#one-write-at-a-time).

When your `.mandately/connections.yml` gives notice rules the first way, with `route` and `kind`, it says that a rule
is a row now, with `when` and `then`. Your rules already read the first way so. Applying writes each rule as its row,
such as `when: [kind_incident.*], then: push`, comments kept. Read [Notices](../integrations/team-chat.md#its-settings).

When your `.mandately/playbooks.yml` still names the playbook `feature`, it says that the playbook is called `epic`
now. Your rules already read it so, and the watch does the same as before. Applying renames it in the playbook, its
stages and its rework line, comments kept. The kind of work `feature` keeps its name. Read
[The playbook once called `feature`](../reference/rules/playbooks.md#the-playbook-once-called-feature).

When your `.mandately/ship.yml` says a row's `when` in one word, such as `when: rolled`, it says that a row's `when` is
a list of facts now, which can also name a repository or a deploy workflow. Your rules already read the one word as its
list. Applying writes each as that list, such as `when: [rolled]`, comments kept. Read
[Which deploys read a row](../work-and-ships/ships-and-the-daily-departure.md#which-deploys-read-a-row).

When your `.mandately/lifecycle.yml` keeps a right's asks off the board with `asks.quiet`, it says that `quiet` is the
old form of `asks.reach`, and prints the rows your rules read it as. Your rules read the same either way, so applying
leaves the file as it is: to write the rows yourself, open a pull request. Read
[Which asks reach a person](../reference/rules/lifecycle.md#which-asks-reach-a-person).
:::

::: step Make the change
```bash
mand upgrade --apply
```

It migrates the ledger and says what it holds after the migration. It rewrites the rules files in `.mandately/` that
are in an older format. It also rewrites the board's `writes: true` as its 5 keys, the notice rules as rows, the
playbook `feature` as `epic` and each one-word `when` in ship.yml as a list.
Comments stay. It commits nothing.
:::

::: step Open a pull request
If it rewrote rules files, open a pull request with them. Mandately reads your rules from your main branch, so it
reads the older format until the pull request merges. The files are among the owner's paths, so the change waits for
the owner's go.
:::

::: step Start the watch again
```bash
mand watch
```
:::
:::

If a step fails, `mand upgrade --apply` says which one and why. The ledger stays at the schema it was at, and running
the command again is safe.

## Adopt a ledger with history

A team that runs already brings history: the watch week, your baseline, or a ledger copied from another system. It
holds releases weeks old with many runs since, and work that entered its state days ago. Your rules read all of it the
moment writes go on. So the first pass would ask about every late item and hold every request past its appetite, all
at once. Adopting shows you that pass first, then starts counts and time limits from your word.

::: steps
::: step Keep the writes off until your word
In `.mandately/connections.yml`, set `adopt: true` under `board:` and turn on the writes you want, by pull request. Each
pass of `mand watch` then records every event and posts nothing, and its pass line says the writes wait for `adopt`.
:::

::: step See what the first pass would do
```bash
mand adopt --preview
```

It runs the watch's own pass on your ledger, with every write to your board and your repositories kept, not sent.
Nothing is recorded. It shows the pass twice: as it would run now, and as it would run once you adopt. Each ask is
listed by its rule, then each write and each record. Then it reads the numbers your rules need from your ledger, as
[`mand defaults`](../agents-and-automation/the-schedule.md#numbers-from-your-ledger) does over the last 90 days: each appetite, time limit and
capacity, the ship cadence and standing work, each with its evidence. So before writes go on, you see what your own
work took beside your rules' placeholders. The preview opens no pull request; `mand defaults --propose` opens the
numbers that differ as one:

```text title="Output"
The first pass with writes on, as it would run now. Nothing was sent or recorded:
  4 asks, 1 hold, 0 holds lifted, 0 closes, 1 run ended, 0 items given, 0 merges, 0 deploys.
    ask playbooks.appetite: 1 (ACME-7)
    ask timeout.request.in_review: 3 (ACME-22, ACME-21, ACME-20)
    write board.comment: 4 (ACME-22, ACME-21, ACME-20, ACME-7)
    record command.hold: 1 (ACME-7)
    record timeout.end: 1 (ACME-9/runs/41)
Once adopted, with `adopt` on ACME-1, counts and time limits start then, and the same pass does:
  0 asks, 0 holds, 0 holds lifted, 0 closes, 1 run ended, 0 items given, 0 merges, 0 deploys.
    record timeout.end: 1 (ACME-9/runs/41)
Not shown: test boxes, team chat notices, the day's spend reading and the Lander's pull requests.

Your ledger from 18 August 2026 to 16 November 2026, read for the numbers your rules need.

Appetite
  `change` playbook, plan: nothing in the window, so nothing is proposed.
  `change` playbook, build: n 12, p50 42.5, p90 64.5, max 71 runs per item; top: ACME-7, ACME-8, ACME-12, ACME-11, ACME-10. Your rules say `12`; proposed: `65`.
...

1 number differs from your rules. Run `mand defaults --propose` to open them as one pull request.
```

The issue keys and numbers are an example, and the reading is shortened. `--json` gives the same as JSON: the
reading is under `defaults`, with each number that differs (its file, what your rules say now, what is proposed and
its evidence) and any left out because its key could not be changed in its file.

Your stack's page shows the same preview: open Adoption on [Overview](the-app.md#overview). It runs the same pass
with the watch's connections, and only shows: your word stays on the control issue.
:::

::: step Say `adopt`
On your control issue, a person who holds `release` says `adopt`. The next pass records the adoption once, and the
writes your `connections.yml` turns on go on.
:::
:::

From the adoption on:

- A request's appetite counts runs from its latest `release` or `appetite <n>`, or from the adoption when that came
  later.
- Work that entered its state before the adoption counts its time limit from the adoption.
- A hold your rules placed for an appetite lifts when the count no longer passes it, with a note. A person's `hold`
  stays until a person's word.
- A run past its time limit with no end still ends, as it always does.

On the first pass, each merged change your ledger holds from before a change's row kept its issue gets that issue,
where its title or branch names it. Its work moves to `merged` and says what holds it. Your previous system judged
that merge, so it closes nothing. An open issue that no event has reached since is read from your board once.

On the first pass with writes on, each released request your previous system was running becomes a plan: its open
sub-issues are its items, and nothing is filed. Who holds work on your board, and what each sub-issue becomes, are your
rows. Read [Running plans](../reference/rules/lifecycle.md#running-plans).

A second `adopt` changes nothing. Without `adopt: true`, an `adopt` said on the control issue still starts counts and
time limits there, and your writes go on as `connections.yml` says. Read
[What adoption records](../reference/ledger-kinds.md#adoption).

## Upgrade the stack

On a server that runs the stack from `deploy/`, back up first, then migrate the ledger before the watch starts again.
The stack keeps its ledger in its `mandately` database.

For a stack that `mand up` started, run each command below in `~/.local/share/mandately/stack`. In place of step 2,
run `pipx upgrade mandately`, then `mand up`: it writes the new version's files and builds its images. When the new
version reads a newer ledger, the watch stops at its start, so `mand up` says the stack could not start. Then do step
3 without `sudo`, and run `mand up` again. Every `mand` on that server reads the stack's ledger, so stop the schedule
with `mand schedule remove` before step 3, and start it with `mand schedule install` after.

1. Back up the stack.

   ```bash
   sudo /opt/mandately/deploy/backup.sh
   ```

2. Stop the watch, the page and the dashboards' writer, check out the new version and build the three. Each has
   its own image, so one left unbuilt keeps running the old version.

   ```bash
   cd /opt/mandately && sudo git pull && cd deploy
   sudo docker compose stop mandately page dashboards && sudo docker compose build mandately page dashboards
   ```

3. See what changes, then make the change.

   ```bash
   sudo docker compose run --rm mandately upgrade --state /state
   sudo docker compose run --rm mandately upgrade --state /state --apply
   ```

   A stack set up before its ledger moved into Postgres keeps it as the file `ledger.db` in its `mandately_state`
   volume. Then `mand upgrade` says the file is not in Postgres yet, and `--apply` copies it in, as in
   [Move a ledger into Postgres](backups-and-restore.md#move-a-ledger-into-postgres). If you skip this step, the watch makes the copy when it
   starts.

4. Start the stack again.

   ```bash
   sudo docker compose up -d --wait
   ```

5. Upgrade `mand` on every machine where a Multica daemon runs your agents. Your agents' tools are the `mand` on
   that daemon's PATH, not the stack's, so a tool a new version adds, such as `plan` or `review`, reaches your
   agents only from there. As the user the daemon runs as:

   ```bash
   pipx upgrade mandately
   ```

Run `mand up` in your checkout of the rules: it reads them on main to know which connections' secrets the watch
needs. A compose file you wrote to give the watch a variable, such as a chat's webhook, is no longer needed: take it
out, and its name from `COMPOSE_FILE` in the stack's `.env`. `mand up` empties the names an older version kept there
for your cloud's keys, the box key, your people's board tokens, your seats' keys, your Grafana datasources' secrets,
Mandately's GitHub App and your agents' clones: each is in its service's file now, `connections.env`, `dashboards.env`
or `grafana.env`, as [`keys.yml`](../reference/rules/keys.md) says who holds it.

The stack keeps its own copy of your rules, only to fetch them from your main branch. Change your rules on your own
machine, as above, by pull request.

Mandately's page runs in a service of its own, `page`, apart from the watch. On a stack set up before, the page ran
inside the watch. Your next `mand up` writes the new service and starts it on the same port, 8780, with nothing for
you to do. Your tunnel and your proxy stay as they were. A stack you run from `deploy/` gets the service at step 4,
from the new `compose.yml`.

### Keep the stack at a checkout's main

A server that runs Mandately from a checkout of its repository, not a released package, can keep the stack at that
checkout's main on its own. Add the `follow-main` job to your `.mandately/schedule.yml`, with the checkout's folder:

```yaml title=".mandately/schedule.yml"
jobs:
  # the default pack's jobs, then:
  follow-main:
    every: 10 minutes
    run: mand up --follow /srv/mandately
```

Every 10 minutes it compares the commit the stack was built from with the checkout's `origin/main`. Keep that fetched:
the job fetches nothing. When the stack is behind, it installs main into the `mand` that runs it, with pip, keeping
the extras you installed. Then it runs `mand up --no-prompt`, which builds the new images and starts the stack again.
The watch finishes the pass it is in before it stops, so no land or merge stops halfway. A stopped service is left
alone, and the job tries again on its next run.

Each main commit is tried once. A change that needs a person is said once, as one line in the schedule's log and one
[notice](../integrations/team-chat.md#its-settings) on your team chat, `stack.behind`:

- Main moves the ledger to another schema. Applying a migration is your call, and the code that runs it is main's,
  never the stack's: stop the schedule's Hatchet worker or timers and the watch, back up the database, install main into the
  `mand` that runs the stack (the notice gives the line), run `mand upgrade --apply --postgres`, then `mand up`, and
  start the Hatchet worker again.
- pip could not install it, or `mand up` stopped. The whole output is in `follow.log` in the stack's folder.
- Main changes the schedule's own loop, and a Hatchet worker runs it. Each job runs the new code at once. The
  Hatchet worker's service starts again by itself once a run ends with no other going, and runs the new loop from then. The
  line in the schedule's log says so, and nobody is asked.

`follow.json` in the stack's folder keeps the last commit tried and what came of it. A newer commit on main is tried
afresh. With a released package, upgrade by the steps above instead.

Once the stack runs main, the job keeps that commit and the time on the stack's ledger, by the checkout's repository,
such as `acme/mandately` for an origin of `https://github.com/acme/mandately.git`. That is how a wait on a fix's code
knows the fix is live ([`after_live`](../reference/rules/lifecycle.md#waits)). A checkout whose origin is a folder names no
repository, so nothing is kept for it.

## A ledger in Postgres

This part is on its own page now: read [Backups and restore](backups-and-restore.md#a-ledger-in-postgres).

### Move a ledger into Postgres

This part is on its own page now: read [Move a ledger into Postgres](backups-and-restore.md#move-a-ledger-into-postgres).

## What changes in each version

This part is on its own page now: read [Changelog](../reference/changelog.md).
