# On a Multica you run

Your team has a Multica workspace already, and a daemon that runs your agents. Add Mandately to it in one sitting.
Give it a GitHub token and an account on your board, answer 3 questions, and merge the pull request with your rules.
For the first week it only watches: it records what your rules would decide, and changes nothing on the board or in
git.

The rules these steps write:

- `owner` in [`people.yml`](../workspace-management/people-and-rights.md#owner): who is accountable, your second answer.
- `go_paths` in [`sensitive.yml`](../reviews/the-owners-paths.md#go-paths): the paths that always need the owner's go, your third.
- `writes` in [`connections.yml`](../integrations/multica.md#its-settings): `false` for the watch week, `true` with the
  rules on.

## Before you start

If you already use Multica, start here. You need three things.

### A machine that stays on for the week

- Linux or macOS, with Python 3.11 or newer, git and pipx. To get pipx, run `sudo apt install pipx` on Ubuntu or
  Debian, or `brew install pipx` on macOS.
- Outbound HTTPS to `api.github.com` and to your Multica server (Multica Cloud is `api.multica.ai`). Nothing connects
  in.
- `git fetch` works in the checkout that holds your rules, without a password prompt. With the GitHub command line
  signed in, `gh auth setup-git` does this.
- git knows your name and email, for the commits of the setup: `git config --global user.name` and `user.email`.
- Optional: the GitHub command line, `gh`, signed in. Mandately then opens the pull request for you.

### A GitHub token

It reads contents, pull requests and metadata in every repository in scope. Keep it in `~/.config/mandately/env`, as
in [Keep your tokens in one file](start-from-nothing.md#keep-your-tokens-in-one-file), or set it in the shell that runs Mandately:

```bash
export GITHUB_TOKEN=...
```

`GH_TOKEN` works too. Without either, Mandately uses the GitHub command line's sign-in, `gh auth login`. The person who runs the setup also needs to push a branch to the repository that holds the
rules.

Its calls count against the hourly limit of the GitHub account that owns it, 5,000 an hour, which that account's own
work shares. A token from an account kept for Mandately keeps them apart. When the limit is near, Mandately waits for
it to reset and goes on.

Once your rules are on, the token also posts the merge check, so it needs read and write access to commit statuses.
Then make the check required: on [Integrations](../workspace-management/the-app.md#integrations), an owner presses Require it on main, and
Mandately adds `mandately/merge-check` to what main requires, for each repository it watches. It never removes a check
that is already required. Or do it by hand: in your repository's settings on GitHub, add a branch protection rule for
your main branch that requires the status check `mandately/merge-check`. Only a repository admin can set it.

A token's status check can come from any account that may write to your repository, an agent's push account too. To
make main take the merge check from Mandately alone, give Mandately a GitHub App, as the next section says.

A fine-grained token needs these repository permissions, one row for each part you turn on:

| what Mandately does | permissions |
|---|---|
| reads your history and pull requests | Contents, Issues, Metadata and Pull requests: read. GitHub sets Metadata on every token |
| posts the merge check and its asks, and opens the pull requests it proposes or lands (`writes: true`) | Commit statuses, Contents and Pull requests: read and write |
| merges a change whose check passed (`merges`) | Contents: read and write. Administration: read, to see which checks your main branch requires, unless a ruleset requires `mandately/merge-check`. Actions: read, once main requires a check from GitHub Actions besides the merge check |
| starts your deploy on a person's `ship` (`deploy_workflows`) | Actions: read and write |
| runs the failed jobs of a red main again, once (`writes: true`) | Actions: read and write. Without it, a red on main is real at once, and its row says why |
| counts your deploys (`deploys: deployments`, the default) | Deployments: read, unless `deploys` names another source |
| counts your deploy workflow's runs (`deploys: workflow`) | Actions: read |

A fine-grained token cannot hold the Checks permission. So Mandately reads a check of GitHub Actions from your
workflow runs, and a check posted as a commit status needs nothing more. A check another app posts as a check run is
read with a GitHub App's token only, as [`connections.yml`](../reference/rules/connections.md#tokens) says, and `mand ready` names each one.

Without one, that part does nothing, and each pass of `mand watch` names the permission it lacked and where to add it.
`mand ready` checks each permission against a GitHub App's, and names any it lacks with the setting to change. GitHub
shows no permissions for a fine-grained token, so `mand ready` reads with each one your rules need. It names any the
token lacks, with where to add it. A write shows only when Mandately first writes, so the line lists the writes for you
to check. The token's Test on [Integrations](../workspace-management/the-app.md#integrations) reads the same list.

### Require the check from Mandately's App

Any account that may write to your repository can post a status check of any name. So while main requires
`mandately/merge-check` by its name alone, an agent's push account can post it too, and GitHub merges on it. A rule for
main can name the GitHub App a check must come from. Then only that App's check counts. A rule can name an App, never
a token.

1. In your organisation's settings on GitHub, under Developer settings, make a GitHub App for Mandately. Give it the
   repository permissions of the table above, and Checks: read and write. For Require it on main, add
   Administration: read and write.
2. Install it on each repository your rules name: `mand ready` names one its installation leaves out. Keep its private
   key on the machine that runs Mandately, readable by
   that user only. On a server that runs the stack, its services read it too, as
   [Run it on a server](turn-your-rules-on.md#run-it-on-a-server) says.
3. Set `MANDATELY_GITHUB_APP_ID` to the App's ID and `MANDATELY_GITHUB_APP_KEY` to the path of its key, as in
   [Keep your tokens in one file](start-from-nothing.md#keep-your-tokens-in-one-file). [`connections.yml`](../reference/rules/connections.md#tokens) has the rest.
4. Turn your rules on. Each pass of `mand watch` then posts the merge check as the App's check run. The first pass
   after you switch from a token to the App posts it on each open pull request. Later passes post it again only when a
   pull request's head or verdict changes.
5. Check that the App has Checks: read and write before an owner presses Require it on main. Without it, the App posts
   no check run, and every pull request waits for one. Then, on [Integrations](../workspace-management/the-app.md#integrations), an owner presses
   Require it on main. Main then requires
   `mandately/merge-check` from the App. A ruleset Mandately made before gets the App as its source while it is on for
   main; one that is off is left as it is, and Require it on main asks you to turn it on or delete it. A rule a person
   made stays as it is.

Or do it by hand: in the rule for your main branch on GitHub, set the source of `mandately/merge-check` to the App.
GitHub offers an App as a source once it has posted a check run in the repository. `mand ready` says ok on Branch
protection only once main requires the check from the App.

### A Multica account for Mandately

Add an account for Mandately to your workspace, and make it an admin of the workspace. The setup lists it among your
agents, so what it posts never counts as a person's work. Signed in to Multica as that account, make a personal access token in its settings, under
API Tokens: it starts with `mul_`. On the machine that runs the watch, keep it in `~/.config/mandately/env` beside the
GitHub token, or set it in the shell:

```bash
export MULTICA_TOKEN=mul_...
```

Or sign in with the `multica` command line instead: `multica login --token` asks for it.

Set `MULTICA_SERVER_URL` too, only if you run your own Multica server.

Why an admin: in Multica, a workspace owner or admin makes agents and adds servers to the workspace's MCP library. An
agent's owner or an admin changes that agent, its skills included. `mand agents push` and your schedule's `mand skills
push` run as this account. As an admin, it makes your agents and gives each one its tools and skills. The consent is
the owner's go on the pull request that changes an agent's file or a skill: the push carries out only what merged.

As a plain member, the account still sends your skills' content to the board on every pass. An owner or admin then
makes your agents and gives them Mandately's server by hand. Who holds a skill waits for a push by an admin or the
agent's owner: `mand skills push` or `mand agents push`. The pass names the agents that wait, once.

::: note
Mandately never writes a token to a file. `.mandately/connections.yml` names only the workspace and the repositories.
:::

## Set up

::: steps
::: step Install
<!-- if released -->
```bash
pipx install mandately
```

Both `mandately` and `mand` run Mandately. If your shell does not find `mand`, run `pipx ensurepath` and open a new
terminal.
<!-- else -->
::: note
Mandately is not released yet. This guide describes the first version, and `pipx install mandately` works once it is
out.
:::
<!-- end -->
:::

::: step Answer 3 questions
Run this inside the repository that will hold your rules, usually your main product repository:

```bash
mand init
```

It asks:

1. Which pack your rules start from: Solo founder, Small team or Regulated team. Press Enter for the default pack.
   See [Pick a pack](#pick-a-pack).
2. Who is accountable for the team's work. It suggests the GitHub account you are signed in with.
3. Which paths always need the owner's go before a change merges.

It assumes the rest, and names each assumption in the pull request, under "What Mandately assumed, change it in Flows":
the workspace the `multica` command is signed in to, the repository this checkout is on, the default register's
agents (a Planner, a Builder and a Reviewer), GitHub deployments to production, fixes marked by the labels `hotfix`
and `incident`, and no guides. When your board lacks an agent, `mand agents push` makes it there.

A workspace with no history gets its rules on at once: Mandately posts its asks and the merge check from the first day.
`mand init` writes `writes: true` under both `board:` and `git:` in `connections.yml`, so Integrations can require the
check on main without a hand edit. A workspace that has history gets one more question, "Watch for a week first, or
rules on now?", and Enter keeps the watch week, when Mandately only reads and both stay `false`. If it cannot read the board, it says why and stops. To set up with git only, run
`mand init --workspace none`. To answer from a file, for a script, see `mand init --help`: it takes every setting
above.

When the watch week ends, adopt your ledger before its writes go on, so the first pass acts only on what is true now:
read [Adopt a ledger with history](../workspace-management/upgrades.md#adopt-a-ledger-with-history).
:::

::: step Merge the pull request
`mand init` opens a pull request with 3 commits: the pack you picked, your answers, and Claude Code's hook with
Mandately's tools. A fourth commit adds the guides you chose in an answers file and the skills of your agents' roles,
when there are any. Review the second one and merge it. Nothing runs until you do.

With Mandately's stack on this server, there is nothing to run once it merges: the watch and the dashboards start by
themselves, within a minute.

Your answers include a short definition for each board agent you named, in `.mandately/agents/`. The hook and the
tools give a Claude Code session its brief, again after a compaction. [Read what they do](../agents-and-automation/index.md).
:::

::: step Give your agents Mandately's tools
Once your rules are on, one command makes each agent your files define and gives it Mandately's tools:

```bash
mand agents push
```

It registers each repository your rules name with your workspace, so your agents' runs start in a checkout of it. It
makes each agent in `.mandately/agents/` that your board lacks, on your Claude Code runtime. It adds Mandately's
server to your workspace's MCP library, then gives it to each agent. Both need the Mandately account as an admin. It also gives each agent the skills in `skills/`
that its file names. [Read what the tools do](../agents-and-automation/mandatelys-tools.md#the-tools).

The first push with the board's writes on also makes the control issue, the one issue where a person says `hold`,
`pause` or `capacity`, and tags it in the board's metadata. Mandately finds it again by that tag, so
`connections.yml` needs no `control:` line. It ends by naming the first piece `mand ready` finds missing.

In the watch week, Mandately changes nothing on your board, so the push waits for your rules to be on. Until then,
make your agents in Multica, and give them the server by hand: [read how](../agents-and-automation/mandatelys-tools.md#add-mandately-s-tools-to-multica).
Register your repositories too, as a workspace admin, with `multica repo add` and each repository's address.
Each tool answers that your rules are not on yet. Your schedule runs `mand skills push`, which keeps your skills up to
date: [read how a skill reaches your agents](../agents-and-automation/skills.md#how-a-skill-reaches-your-agents).

With Mandately's stack on this server, `mand up` has added the wake hook already, for the user that runs it. On
the machine where the daemon runs your agents, Mandately's server adds it in their first run. To add it there sooner,
or for another user that runs the daemon, add it and check that it runs. Run both where `mand` is on your PATH: the
hook keeps the path of `mand`, so the daemon's own PATH needs none.

```bash
mand wake install
mand wake check
```

Once your rules are on, the hook tells a run that a person's word wakes to end at once and post nothing: [read what
the wake hook does](../agents-and-automation/the-wake-hook-and-the-brief.md#when-a-person-speaks-on-an-issue).
:::

::: step Measure your baseline
```bash
mand baseline
```

It reads the last 90 days from git and your board, which takes a few minutes per month of history. A new board has
none, so the baseline reads git alone. Every report compares your week against it.

With Mandately's stack on this server, you run nothing: the stack measures the baseline once, when your rules are on
main and none is recorded, and tries again every hour if that failed. To measure again later, use Measure again on
Reports. Without the stack, your schedule's `baseline` job does the same on its machine.
:::

::: step Start your schedule
With Mandately's stack on this server, `mand up` has installed the schedule already: nothing to run. Otherwise:

```bash
mand schedule install
```

It starts every job your schedule names on this machine: the watch every minute, the isolation check every 10 minutes
and the report every Friday. They keep running after you close the terminal. With systemd, keep them running while you
are signed out, and after a restart:

```bash
loginctl enable-linger $USER
```

[Read how it runs](turn-your-rules-on.md#keep-the-watch-running).

The watch's first line says what it reads:

```text title="Output"
Watching 1 board and 2 repositories. Recording, changing nothing.
```

On a server where `mand up` runs Mandately's stack, the stack runs the watch, with its ledger, as often as your
schedule's watch job says, and the dashboards as often as its dashboards job says. The schedule runs every other job,
and says it leaves the stack's out:

```text title="Output"
Mandately's stack on this server runs the watch, baseline and dashboards jobs, so this schedule leaves them out.
```
:::

::: step Read the week
```bash
mand report
```

Your week beside last week and your baseline: what merged, what got done and how long it took. Run it any time.

The three numbers to read first are in `mand headline`: release to done, cost and oversight hours per merged change,
each with the count behind it and beside your baseline. Below them are the same outcome layer's lines as the report.
:::

::: step See what needs you
```bash
mand health
```

One line for each thing that needs a person: work past its time limit, agents' runs that failed, assignments and
mentions that started no run, runs a person's word woke that still spent, refusals by your rules, the same question
asked again while it still stood, and asks not posted. Also work assigned to you on the board that is neither an ask
nor a step, incidents with no triage note, budgets past their cap this month, a Steward canary that did not pass, seats
at their usage limit, projects whose stage has no way out, rule rows past their end, open work no rule gives to an
agent and whose marks say no wait, and a watch or an isolation check that went quiet. It also names work whose waits,
asks or steps no longer say what holds it ([Work that does not flow](../reference/rules/lifecycle.md#work-that-does-not-flow)).
Mandately's own alerts are lines too: a stack service gone quiet, the runner's queue, box setups and orphan boxes,
changes whose CI never started or that wait on a box verdict that will not come, and release candidates with no verdict
([heals](../reference/rules/heals.md#what-mandately-finds-about-itself)). Under a line, `On the ledger` says since when the watch has
kept that finding open, from its [finding rows](../reference/ledger-kinds.md#findings). When there is none:

```text title="Output"
Nothing needs you.
```
:::
:::

## Check the setup

`mand ready` checks each piece of the setup in the order this guide sets it up. It prints one line for each piece,
then the first one missing and its fix. It changes nothing in your setup: it keeps its result on your ledger, where
your stack's page shows it on [Integrations](../workspace-management/the-app.md#integrations). Its last line says whether it was kept there, and
if not, why: on a machine without your stack's ledger, set MANDATELY_LEDGER_URL to it. To prove Claude Code's sign-in,
it makes one short Claude Code turn on your model account.

Your stack's page shows the same pieces on Settings > Setup check, with Run the check:

<!-- figure: setup-check | Settings > Setup check: each piece in the order you set it up, the first one missing first, with its fix. -->

```text title="Output"
  ok       Multica: workspace wexby-labs on api.multica.ai, signed in as mandately@wexby.test with the token in ~/.config/mandately/env.
  ok       The Mandately account: an admin of the workspace.
  ok       The daemon: 1 Claude Code runtime online: Claude (wx-server).
  ok       Claude Code's sign-in: signed in for the daemon's user, and Claude answered one short turn.
  ok       mand on the daemon's PATH: /home/wx/.local/bin/mand.
  ok       Git push access: git may push to origin.
  ok       Your rules: on main, version 3f2a9c1b; the board's writes are off, the watch week.
  ok       The GitHub token: reads wexby-labs/api with the token in ~/.config/mandately/env.
  ok       The GitHub permissions: a classic token with the repo scope, which holds each permission the git connection uses.
  ok       git fetch: fetches origin without a prompt.
  missing  Mandately's tools on each agent: builder is not on the board.
  missing  Your repositories in Multica: wexby-labs/api is not registered with the workspace, so your agents' runs start without a checkout.
  missing  The schedule: nothing runs your jobs on this machine.
  note     Zones: your rules name no zones, so the isolation check has nothing to check yet.
           Add .mandately/zones.yml by pull request: each place your agents run, and what it may hold. Read rules/zones in the docs.
  later    Commit statuses: needed once your rules are on, to post the merge check.
  later    Branch protection: needed once your rules are on: main requires mandately/merge-check.

First missing: Mandately's tools on each agent. Your rules are not on yet: make each agent in Multica, and give it Mandately's server by hand, as the agents guide says.
Kept for your stack's page, as wx-server's check.
```

| piece | what it checks |
|---|---|
| Multica | the token or the `multica` sign-in, the server and your workspace |
| The Mandately account | that it is an admin or the owner of the workspace |
| The daemon | a runtime of the workspace that is online and runs Claude Code, and its Multica version beside the one this guide is tested with |
| Claude Code's sign-in | that the daemon on this machine holds a token or an API key in the right shape, and that Claude answers one short turn in the daemon's environment, on your model account |
| `mand` on the daemon's PATH | that the daemon on this machine finds `mand` |
| The wake hook | that the Claude Code settings of the daemon's user hold the [wake hook](../agents-and-automation/the-wake-hook-and-the-brief.md#install-the-wake-hook), and that it runs Mandately from the daemon's PATH |
| Git push access | that git on this machine may push to your repository, without a prompt |
| Your rules | that `.mandately/` is merged on main, and every file in it reads; and which of the board's [writes](../integrations/multica.md#one-write-at-a-time) are on |
| The GitHub token | that it reads each repository in your rules, and with a GitHub App that its installation covers each one. With Mandately's stack on this machine, it reads with the App or token the stack's watch has, and says so |
| The GitHub permissions | each permission the git connection uses with your settings, against the App's permissions or a classic token's scopes. A fine-grained token shows none, so the line reads with each and names any it lacks. A write shows only when Mandately writes, so the line lists the writes for you to check |
| git fetch | that git fetches your repository without a prompt |
| Mandately's stack | when `mand up` set one up on this machine: that each of its 6 services runs and is healthy, that its watch passed in the last 15 minutes, and that every `mand` here reads its ledger |
| Mandately's tools on each agent | each agent in `.mandately/agents/` on the board, with Mandately's server |
| Your repositories in Multica | that your workspace registers each repository your rules name, so a run starts in a checkout of it |
| The schedule | that the timers, the Hatchet worker or the tmux session of `mand schedule install` run for this checkout. Where none of them runs here, that each job's last run on your ledger is on time: within 2 of its cadences, leaving out the stack's own jobs. On a ledger with no job's run yet, that the watch ran in the last 10 minutes. With Mandately's stack on this machine, the stack's watch counts, and the schedule runs the other jobs |
| The team chat | when your rules name one in [`notify`](../integrations/team-chat.md#its-settings): that its section reads, and that this machine holds its webhook's address, and the stack's watch too when `mand up` set one up here. It posts nothing |
| The test boxes' cloud | when your rules name one in `cloud`: that the watch has the cloud's keys and the box key with its `.pub` beside it, on this machine or in the stack's watch. It starts nothing |
| The stack's keys | when `mand up` set up the stack here: that each service holds the keys [keys.yml](../workspace-management/key-rotation-and-leaks.md#when-a-key-is-missing) gives it, in its env file. A missing one is named by its row. The watch's GitHub, chat and cloud keys are on their own lines |
| Zones | whether your rules name where your agents run, in `zones.yml` |
| Commit statuses | that the token may post the merge check, once your rules are on |
| Branch protection | that your main branch requires `mandately/merge-check` from Mandately's GitHub App, once your rules are on, and that the token reads every other check it requires. With a token, it is a note: any account that may write to the repository can post the check |
| Project blocks | shown only when a project's block on your board is still headed `## Initiative`, the heading before 10 November 2026: a note naming each one. It reads the same as `## Outcomes`; rename the heading in the project's description |

Each line is `ok`, `missing`, or one of these:

- **unread**: it could not read the piece from here. Branch protection with a token that may only read is one; a
  board or GitHub that did not answer is another. The next line gives the command to check it by hand.
- **note**: the piece works with a choice the guide advises against, such as the Mandately account as a plain member.
  Or it is not needed yet, such as zones.
- **later**: the piece is needed once your rules are on.
- **skipped**: the piece needs one above it that is missing.

The tokens it checks are the ones your jobs read: `~/.config/mandately/env`, else your sign-ins. A token set in your
shell wins, and its line then says so.

Run it on the daemon's machine to check the daemon's PATH and Claude Code's sign-in. Before your rules name a workspace, it checks the one your
`multica` sign-in names, or the one you give with `--workspace`. Only a missing piece makes it exit with 1. To read the
result in a script, add `--json`.

## Pick a pack

A pack is a ready set of rules files your team starts from. The first question of `mand init` offers 3 packs, and
Enter keeps the default pack. In the default pack, work of classes A, B and C starts on a release, merges on a go and
ships on a `ship`. Classes D and E start and merge alone, and nothing waits on a timeout. Each of the 3 changes a few
of those values:

| pack | for | what it changes |
|---|---|---|
| Solo founder, `solo` | one person and their agents | Money merges alone once released. What users see starts alone, merges on your go and ships alone. A review or blocked work gets one ask a day. |
| Small team, `team` | 2 to 10 people and their agents | Class A ships on the owner's `ship` only. A review is asked for after 8 hours, then a day later. Blocked work asks its assignee after a day, again a day later, then the owner. |
| Regulated team, `regulated` | a team that must show a person's word on every change | Work with no class counts as B. Classes A and B ship on the owner's `ship` only. Internal changes merge on a go. Everything under `.github/` and `migrations/` needs the owner's go. Reviews, blocked work, failed deploys and incidents nobody triages are asked about within hours, then the owner. |

To name the pack yourself, run `mand init --pack team`: it skips the question. The first commit of the pull request
holds the pack's files whole, and `.mandately/README.md` says what the pack changed. A pack with a role register of its
own also puts its `roles/` folder there. With the default pack, `mand init` writes no `roles/`: the default roles apply
as they are. Change any value later by pull request, like any other rule.

Each file of a pack opens with `format`, the layout it is written in, such as `format: 5` in `people.yml`.
`mand upgrade` moves it on when a version changes the layout: read [`format`](../workspace-management/people-and-rights.md#format).
