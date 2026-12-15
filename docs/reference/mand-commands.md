# mand commands

Every `mand` command, what it does, and where the app does the same. A command marked terminal only is for a script,
a hook or your server, and its line says why. The list is read from `cli/__init__.py` `VERBS` and
`cli/admin.py` `VERB_SCREENS` when these docs are built, so a new command arrives here with its line.

The app and the terminal read the same rules and the same ledger. A word given in either counts the same.

## The commands

<!-- commands -->

Each one takes `--help` for its options.

On your board, `mand start` registers your repository, makes a first project when the board has none, and turns off
Multica's wake for finished sub-issues: each ask is a sub-issue of its work, and that wake would run the work's agent
when you answer it. Multica lets only a workspace owner or admin change that wake, so the Mandately account is an
admin. It changes none of the workspace's other settings.

## What the commands take

| command | option | what it does |
|---|---|---|
| `mand start` | `OWNER/NAME` | the GitHub repository that holds your rules, instead of this checkout's or the question |
| `mand start` | `--board` | `here` or `cloud`: Multica on this server or Multica Cloud, instead of the question |
| `mand start` | `--workspace` | your workspace's slug, instead of your repository's name |
| `mand start` | `--account-email` | the Mandately account's email, an address your team reads. Without it, `mand start` takes `mandately@` and the owner's domain, or asks when that domain is a public one, such as gmail.com |
| `mand init` | `--owner` | who is accountable, suggested at the question |
| `mand init` | `--pack` | starts your rules from a pack, `default`, `solo`, `team` or `regulated`, and skips the first question |
| `mand init` | `--no-push` | makes the branch on your machine only, for a rehearsal |
| `mand ready` | `--json` | prints each piece of the setup as JSON |
| `mand ready` | `--rerun` | checks Claude Code's sign-in only, and only while a rerun asked on the [Inbox](../workspace-management/the-app.md#inbox) waits or a run failed on the sign-in since the last check; once it is proven, starts each asked run again through your board. Your schedule runs it every minute |
| `mand ready` | `--signin` | checks Claude Code's sign-in only, with one short Claude Code turn, and keeps it for the watch and your stack's page. Your schedule runs it every hour |
| `mand ready` | `--workspace` | the workspace to check before your rules name one |
| `mand up` | `--rules-repo` | the https address of the repository that holds your rules, when you run it outside its checkout |
| `mand up` | `--admin-email` | your sign-in to Hatchet's dashboard, instead of git's `user.email` |
| `mand up` | `--dir` | the stack's folder, instead of `~/.local/share/mandately/stack` |
| `mand up` | `--no-prompt` | asks nothing at a prompt: a setting it would ask for stops it, named. It leaves this machine's schedule and wake hook as they are, as the `follow-main` job runs it from the schedule |
| `mand up` | `--follow` | a Mandately checkout's folder: when the stack runs older code than its main, installs main and starts the stack again on it. Read [Keep the stack at a checkout's main](../workspace-management/upgrades.md#keep-the-stack-at-a-checkout-s-main) |
| `mand baseline` | `--days` | measures another window than the last 90 days |
| `mand baseline` | `--replace` | measures again over a baseline already recorded |
| `mand baseline` | `--budget` | the most calls to GitHub it may make; else its estimate and a quarter more, or twice what the last try spent when that try stopped on its estimate |
| `mand report` | `--last` | shows last week instead of this one, beside the week before it |
| `mand report` | `--json` | prints the numbers as JSON |
| `mand defaults` | `--since` | reads from this date, such as `2026-08-01`, instead of the last 90 days |
| `mand defaults` | `--propose` | opens the numbers that differ from your rules as one pull request on your rules' repository, while no earlier one is open. Your schedule runs it on the first of each month |
| `mand schedule install` | `--tmux` | starts the jobs in tmux, even where systemd runs |
| `mand schedule install` | `--with hatchet` | keeps a Hatchet worker running the jobs, as one systemd service or in tmux, instead of the timers |
| `mand schedule` | `--once` | runs the jobs that are due now, then stops |
| `mand schedule` | `--list` | lists each job and its last run, and runs nothing |
| `mand schedule` | `--only <job>` | runs one job now, for its latest time, then stops |
| `mand schedule --only` | `--again` | runs the job again when its run for that time failed, and replaces that record |
| `mand schedule` | `--with hatchet` | hands the jobs to Hatchet instead of running them here |
| `mand headline` | `--last` | shows last week instead of this one |
| `mand headline` | `--json` | prints the 3 numbers and the outcome layer's lines as JSON |
| `mand inbox --write` | `--dry-run` | prints each person's Inbox text, the owner's with its [cracks](rules/lifecycle.md#cracks), and writes nothing |
| `mand health` | `--hours` | reads failed runs, runs a person's word woke that still spent, refusals and asks over another window than the last 24 hours |
| `mand health` | `--json` | prints what needs you as JSON, and under `upkeep` the [numbers that say whether Mandately runs without a person](rules/lifecycle.md#running-without-a-person) |
| `mand health` | `--push` | posts what needs a person now to your [team chat](../integrations/team-chat.md#its-settings), a stopped watch included, instead of printing it; your schedule runs it every 5 minutes |
| `mand agents check` | `NAME` | checks only the agents named, instead of every file |
| `mand agents check` | `--unmerged` | checks the files in `.mandately/` instead of the ones merged on main; `mand agents push` sends only what is merged |
| `mand agents push` | `--runtime` | the runtime a new agent runs on, by name or id, when more than one Claude Code runtime is online |
| `mand skills check` | `--unmerged` | checks the files in `skills/` instead of the ones merged on main; `mand skills push` sends only what is merged |
| `mand wake install` | `--print` | prints the hook's entry for a managed settings file, and changes no file |

Without the GitHub command line, `mand init` prints the link that opens its pull request. After each pass,
`mand watch` prints one line: events read, how many needed a person's word, and how many differed from your rules.
