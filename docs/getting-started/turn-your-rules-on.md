# Turn your rules on

After the watch week, your rules decide: Mandately posts its asks on your board and the merge check on each pull
request. One key turns them on, `writes` in `connections.yml`, under `board:` and under `git:`. You change it by pull
request, like any rule, and it merges on the owner's go. Your schedule keeps the watch running before and after.

The rules this page reads:

- `writes` and `adopt` in [`connections.yml`](../integrations/multica.md#its-settings): whether Mandately posts, and whether
  it waits for the owner's `adopt` first.
- `writes` in [`lifecycle.yml`](../reference/rules/lifecycle.md#writes): the rows that decide each write to your board.

## When the watch week ends

::: steps
::: step Read your first week
Read what the watch recorded and where your team and your rules differed: [Your first week](your-first-week.md) says
where. If a rule would have asked too often, or too rarely, change it first, by pull request.
:::

::: step Adopt a ledger with history
Your ledger holds the watch week. Before the writes go on, adopt it, so the first pass acts only on what is true now:
read [Adopt a ledger with history](../workspace-management/upgrades.md#adopt-a-ledger-with-history).
:::

::: step Set writes to true
In `.mandately/connections.yml`, set `writes: true` on the board and on git, then open the pull request:

```yaml title=".mandately/connections.yml"
board:
  kind: multica
  workspace: acme
  writes: true
git:
  kind: github
  repos:
    - acme/api
  writes: true
```

Once it merges, the watch's next pass posts its asks and the merge check. To turn the board's writes on one at a time,
read [One write at a time](../integrations/multica.md#one-write-at-a-time).
:::

::: step Require the merge check on main
On [Integrations](../workspace-management/the-app.md#integrations), an owner presses Require it on main, and Mandately adds
`mandately/merge-check` to what main requires. With a GitHub App, read
[Require the check from Mandately's App](on-a-multica-you-run.md#require-the-check-from-mandately-s-app) first.
:::

::: step Give your agents Mandately's tools
With the board's writes on, `mand agents push` makes each agent your files define and gives it Mandately's tools:

```bash
mand agents push
```

Its first push also makes the control issue, where a person says `hold`, `pause` or `capacity`.
:::
:::

<!-- figure: integrations | Settings > Integrations: each connection with whether it works, and the merge check that main requires. -->

To watch again for a while, a person who holds `release` says `watch` on the
[control issue](../reference/words-and-levers.md#the-control-issue). The header then says Watch only, and Mandately posts nothing
until someone says `rules on`.

## Keep the watch running

Your schedule names every job Mandately runs again and again: the watch every minute, the isolation check every 10
minutes, the [retention](../workspace-management/retention.md#remove-it) removal every night at 03:00 and the report every Friday. The default
schedule is in your rules' docs: read [The schedule](../agents-and-automation/the-schedule.md#the-jobs).

Install the schedule on the daemon's machine. Two of its jobs prove Claude Code's sign-in there. Each proof is one
short Claude Code turn on your team's model account:

- `signin` runs `mand ready --signin` every hour: 24 turns a day. For fewer, give it a longer `every` in a
  `schedule.yml` of your own, such as `6 hours` for 4 a day. Your file replaces the default whole, so start from the
  default.
- `rerun` runs `mand ready --rerun` every minute. After an agent's run fails on the model's sign-in, it proves the
  sign-in once. When you ask on the Inbox to rerun that run, it proves the sign-in, then starts the run again. With
  neither, it checks nothing and spends nothing.

On an issue whose last run failed on the sign-in, a run Mandately starts waits for a proof since that says it works.
That covers an item dispatch gives, a review request and a run started again. A failed proof starts nothing, and the
problem stays on your Inbox. Your board starts some runs on its own, on a person's comment or assignment: those go
ahead without the proof.

Set MANDATELY_LEDGER_URL on the daemon's machine to your stack's ledger, so the watch and Integrations read each proof.

### Start it

Run this in your repository's checkout, as the user who holds the credentials:

```bash
mand schedule install
```

On Linux with systemd, it writes a service and a timer for each job into `~/.config/systemd/user`, then starts the
timers. Each timer starts its job on time, and a job never runs twice at once. Then keep them running while you are
signed out, and after a restart:

```bash
loginctl enable-linger $USER
```

Without systemd, such as on macOS, it starts `mand schedule` in a tmux session called `mandately`. There, the jobs
run in a queue, one at a time and once each time they fall due. The ledger keeps each one's last run. The session
keeps running after you close the terminal, until the machine restarts. To look at it, run `tmux attach -t mandately`.

Either way, each job reads its tokens from `~/.config/mandately/env`, else this user's `multica` and `gh` sign-ins:
read [Keep your tokens in one file](start-from-nothing.md#keep-your-tokens-in-one-file). A command of your own in the schedule
gets them the same way, as variables of its environment, and runs in this checkout. One machine runs one
schedule, for one checkout. Running the install again changes nothing while the schedule runs.

With Mandately's stack on the machine, the stack runs the watch, so the schedule leaves it out. The same holds for
`mand schedule` in a terminal and `mand schedule --with hatchet`. One machine runs one watch:
[read why](#run-it-on-a-server).

To see when each job last ran, and runs next:

- with systemd, run `systemctl --user list-timers 'mandately-*'`. To read what a job printed, run
  `journalctl --user -u mandately-report`.
- in tmux, or with the Hatchet worker, run `mand schedule --list`. A run shown as not finished stopped midway, for
  example in a restart. Its job runs again at its next time.

`mand ready` checks that the timers, the Hatchet worker or the session run, not only that they were installed.

### Stop it

```bash
mand schedule remove
```

It stops the timers or the Hatchet worker and removes their files, or ends the tmux session, for this checkout only.
Everything recorded stays on the ledger.

### Where your agents run

The isolation check reads `zones.yml` in your rules: each place your agents run, and what it may hold. Until your
rules have one, the check notes it on each pass and the schedule goes on. `mand ready` notes it too, and counts nothing
missing for it. [Read about zones](../reference/rules/zones.md).

::: note
The jobs fetch your rules with git, so give git a deploy key or a credential helper that works without a terminal.
With the GitHub command line installed, `gh auth setup-git` sets one up. If a fetch fails, the watch says so once,
keeps using the rules it last fetched, and says when fetching works again.
:::

### The queue or Hatchet

`mand schedule install` runs the jobs on this machine, with systemd's timers or the queue in tmux. Hatchet can run
them instead, with `mand schedule install --with hatchet`.

| | this machine, the default | Hatchet |
|---|---|---|
| Start it with | `mand schedule install` | `mand schedule install --with hatchet` |
| Who runs the jobs | systemd's timers, or the queue in tmux | a Hatchet worker, with one workflow for each job on its cron, and one more, `mandately_run_now`, every minute, that takes a Run now and a Stop this run |
| What it needs | nothing beyond Mandately | `pip install 'mandately[hatchet]'`, a Hatchet server, and its client settings in `~/.config/mandately/env` |
| The schedule's times | the machine's own | UTC |
| Choose it when | one machine runs Mandately | your server runs Mandately's stack, or your team runs Hatchet already, and you want each run in its dashboard |

With systemd, `mand schedule install --with hatchet` writes one service, `mandately-hatchet-worker`, into
`~/.config/systemd/user` and starts it. The service runs `mand schedule --with hatchet` in this checkout, and systemd
starts it again whenever it stops. Without systemd, or with `--tmux`, Hatchet's worker runs in the tmux session `mandately`.
To read what it printed, run `journalctl --user -u mandately-hatchet-worker`.

Hatchet's worker reads its client settings from `~/.config/mandately/env`, as Hatchet's docs name them:
`HATCHET_CLIENT_TOKEN`, and for a Hatchet of your own its address and TLS settings. On a server where `mand up` runs
Mandately's stack, `mand up` writes them for the stack's Hatchet: [read how](#run-it-on-a-server). Without a token
there, the install stops and says so.

One machine runs one schedule, so the queue and Hatchet refuse each other: to switch, run `mand schedule remove`
first. With the queue or Hatchet, a job runs at most once at a time and once for each time it falls due. It also runs
once when a person asks it to run now, between its times. The ledger keeps its last run, and `mand schedule --list`
shows it with what runs the job and its next run, as Flows > Loops on your stack's page does. To run the jobs that are
due now, once, run `mand schedule --once`.

Run now is a word a person gives on your stack's page, Run it now on a job's Runs tab under Flows > Loops
(`POST /api/jobs/<name>/run`), and it needs `release` in `people.yml`. The ledger keeps it as that person. The queue or Hatchet takes it within a minute and runs the job once,
with who asked on its run. That run counts for the time the job last fell due, so its next time runs as before. Run now on the baseline job
measures again and replaces the recorded baseline (`mand baseline --replace`), where its own runs measure only while
none is recorded: that is Measure again on Reports. The
timers of systemd cannot take a Run now, as each job runs at its own time. To run jobs now, run the queue in tmux
(`mand schedule install --tmux`) or Hatchet. On a server where `mand up` runs Mandately's stack, the stack's watch
service takes a Run now on the baseline job itself, within a minute, once, as the person who asked: Measure again works
there too. The page refuses a Run now for the watch or the dashboards, which the stack runs itself, for the baseline
while the watch service is stopped or busy for over 5 minutes, and for a job running now or one already asked. It says
why and keeps nothing.

Stop this run is Run now's twin: it ends one job's run that is going, from your stack's page, Stop this run on the
job's Runs tab under Flows > Loops, right after Run it now and only while the run is going
(`POST /api/jobs/<name>/stop`). It needs `release` in `people.yml` too. It ends this one run, and is never the word
`stop` on the control issue, which stops all work until `resume`. The ledger keeps it as that person. The queue, or a job's own timer, ends the job's
command, and what it started, within 5 seconds. A Hatchet worker ends it within a minute, and cancels that workflow run in Hatchet. Each takes
the word once. The run then reads stopped, with who asked, and never counts as failed. A run left half-done has nothing
left running, as whatever ran it stopped mid-run: Stop this run closes it as stopped at once. The page refuses a stop
for the watch or the dashboards, which the stack runs itself, for a job that is not running, and for one already asked
to stop. It says why and keeps nothing.

The queue and the Hatchet worker read the schedule when they start, and keep the jobs they read on the ledger.
`mand health` names a job your schedule on main has and the running one does not: one added, or one whose time or
command changed since it started, and how to start it again. The Hatchet worker's service starts again by itself
after a run ends with no other going, once the schedule on main or its own code changed. A queue, or a Hatchet worker
you run in a terminal or tmux, does not: once no job runs, stop it with Ctrl-C and run `mand schedule` (with
`--with hatchet` for Hatchet's worker) again.

A failed run stays on the ledger until the job's next time. To run it again now, once you have fixed it, run
`mand schedule --only <job> --again`. Its new run replaces the failed one.

## Run it on a server

The schedule on one machine is all a team needs. A team that wants dashboards, or its ledger in Postgres, can run
Mandately's server stack. The stack then runs the watch instead of the schedule, and the schedule runs the other jobs.
`mand up` starts it, a Docker Compose stack of 6 services:

| service | what it does |
|---|---|
| `postgres` | one Postgres server with 2 databases, `hatchet` and `mandately`, on the server's port 5432 for every `mand` there |
| `hatchet` | the job runner, with its dashboard on the server's port 8888 and its port for workers on 7077 |
| `mandately` | `mand watch`, with the ledger in the `mandately` database |
| `page` | Mandately's page on the server's port 8780, behind each person's Multica sign-in, apart from the watch: a restart of the page takes seconds and never waits for a pass |
| `dashboards` | `mand dashboards`, at schedule.yml's `dashboards` cadence (every 15 minutes by default): the numbers and the health lines, into the `mandately` database |
| `grafana` | 6 dashboards on the server's port 3000: "Headline numbers", "Flow", "Delivery", "What the rules said", "Escapes, learning and scripts" and "Health". "Health" shows the lines of `mand health`, each job of your schedule with its last run, and how long the watch's pass and each of its steps took, by the hour |

Run it on a Linux server with Docker, as a user in the `docker` group, in the checkout of the repository that holds
your rules:

<!-- if released -->
```bash
pipx install 'mandately[postgres]'
mand up
```
<!-- else -->
::: note
Mandately is not released yet. Once it is, `pipx install 'mandately[postgres]'`, then `mand up`, start the stack.
:::
<!-- end -->

`mand up` writes the stack's files into `~/.local/share/mandately/stack` and builds Mandately's image there, from the
package you installed. The stack's settings are in `.env` in that folder, readable by you only. It runs Mandately
only, never Multica:

- When Multica runs on the same server, from Multica's own self-hosting guide, `mand up` finds it. Its web app holds
  port 3000, so Grafana moves to a free port, and Hatchet too when 8888 is taken. The watch joins Multica's network
  and reads Multica there.
- With Multica Cloud, or Multica on another server, the stack joins no network. The watch reads the
  `MULTICA_SERVER_URL` in `~/.config/mandately/env`, or Multica Cloud.

The server keeps one watch and one ledger, the stack's:

- `mand up` writes the ledger's address, `MANDATELY_LEDGER_URL`, into `~/.config/mandately/env`. Every `mand` on the
  server reads it there: the ones you run, the schedule's jobs and your agents' tools. An address already in that file
  stays as it is.
- A ledger file that `mand` kept on this server before is copied into the stack's ledger once, before the watch
  starts. The file stays as it was, and nothing writes to it after that.
- The schedule leaves the watch to the stack. When `mand schedule install` ran before `mand up`, `mand up` stops the
  schedule's watch timer.
- `mand` needs psycopg to read the ledger, which `mandately[postgres]` installs. Without it, `mand up` stops before it
  starts anything, and says how to add it.

To stop the stack, run `mand up --stop` on the server. It stops the 6 services and keeps their data and the stack's
folder, and `mand up` starts them again. The stack's page shows each service with its last beat on Settings > Setup
check, and names both commands there: the page is served by the stack, so it starts and stops nothing itself.

Every key reaches the stack one way. Put each in `~/.config/mandately/env`, under the name its connection reads. Each
`mand up` in your checkout reads [`keys.yml`](../reference/rules/keys.md) on main, with Mandately's own rows for the stack's keys. It
writes each key into the file of the service that holds it, in the stack's folder: `connections.env` for the watch,
`dashboards.env` for the dashboards and `grafana.env` for Grafana. Only that service reads its file.

- A variable of a connection, such as the team chat's webhook or an alerts source's token, goes in as
  `MANDATELY_<KIND>_<NAME>`. Each connection then reads its own: your Grafana alerts source's `GRAFANA_URL` is never the
  stack's own Grafana. When two connections read one name, give one its own value under that longer name, such as
  `MANDATELY_AWS_COSTS_AWS_ACCESS_KEY_ID`.
- A file or folder, such as the App's key, the box key or a seat's key, goes in by its path, mounted read-only for the
  services that hold it.
- The stack's GitHub and Multica tokens go to the watch, and the GitHub token to the dashboards too.
- A key your rules need that the file lacks is named, with where to put it. Nothing else from the file goes in.

Every git call the stack makes asks one credential helper, which answers with the git connection's credential: the
App's token when it has one, else its token. An ssh remote keeps the server's own access.

To run the schedule's jobs on the stack's Hatchet, and see each run in its dashboard:

1. Run `mand up`. Once Hatchet is up, it makes a token for a Hatchet worker and writes it into
   `~/.config/mandately/env`, with Hatchet's address on the server's loopback and TLS off. It never prints the token.
   A token already in that file stays as it is.
2. Install Hatchet's client beside Mandately: `pipx inject mandately 'hatchet-sdk>=1.45'`.
3. Run `mand schedule install --with hatchet` in your checkout. Hatchet's worker leaves the watch to the stack, as the
   timers do.

`mand schedule --list` then shows each job's last run, and Hatchet's dashboard each run. When Hatchet's worker was installed
before `mand up`, `mand up` starts it again, so it leaves the watch to the stack and reads the new settings.

Mandately's page, Grafana and Hatchet's dashboard listen on the server's loopback only. `mand up` prints the SSH tunnel
for all 3. On the page, each person signs in with their own Multica token, and `people.yml` says what they may do:
[The app](../workspace-management/the-app.md#on-your-stack) says how. To open it without a tunnel, put your own proxy in front: the
stack's `README.md`, "Behind your own proxy", has the steps.

A second run keeps the settings and the data, and starts what is not running. After `pipx upgrade mandately`, it
builds the new version's image. Hatchet, Grafana and Postgres listen on the server's loopback only. When a port is
taken, such as 5432 by another Postgres, `mand up` picks the next free one. `mand up` ends with the
ports and the tunnel to open them from your own machine, such as:

```bash
ssh -L 3001:127.0.0.1:3001 -L 8888:127.0.0.1:8888 you@your-server
```

Then visit `http://localhost:3001`, with the Grafana port `mand up` named. Sign in as `admin`, or the
`GRAFANA_ADMIN_USER` you set, with the `GRAFANA_ADMIN_PASSWORD` in the stack's `.env`. Anonymous access and sign-up
are off. The dashboards draw the numbers `mand report` shows, written from the ledger, so both agree for the same
window. `mand ready` checks that each service of the stack runs and is healthy.

### Your own pages and datasources

Your own Grafana pages beside Mandately's, the datasources they read and a Grafana sign-in for each person are on
[Grafana pages and slicing](../insights/grafana-pages-and-slicing.md#your-own-pages-and-datasources).

Backups and restore are on [Backups and restore](../workspace-management/backups-and-restore.md).

To move the stack to a GitHub token of Mandately's own, apart from the sign-in your agents push with:

1. Put the token in `~/.config/mandately/env` on the server, as `GITHUB_TOKEN`.
2. Run `mand up`. It brings the token to the stack for a test and says so. The stack still uses the token it had.
3. On your stack's page, open Integrations, then GitHub, and choose Test. Each permission should read.
4. As an owner, choose Use its own token, then confirm. Your choice is kept on the ledger as yours.
5. Run `mand up` again. It makes the token the stack's `GITHUB_TOKEN` and restarts the watch and the dashboards on it.

Mandately's posts and reads then use that token. Your agents' pushes stay on your sign-in. The token goes from the file
to the stack's `.env` and the services' files only: never on a command line, the page or the ledger. A token that changes in the file after your
choice waits for a new Test and a new choice.

To post the merge check from the stack as Mandately's GitHub App, as
[Require the check from Mandately's App](on-a-multica-you-run.md#require-the-check-from-mandately-s-app) says:

1. Put the App's 3 settings in `~/.config/mandately/env` on the server: `MANDATELY_GITHUB_APP_ID`,
   `MANDATELY_GITHUB_APP_KEY`, the path of its key, and `MANDATELY_GITHUB_APP_INSTALLATION`.
2. Check that no account on the server has uid 10001, the stack's services' user. A grant to the uid is a grant to
   that account too, and the App can write checks and settings on your repos.

   ```bash
   getent passwd 10001
   ```

   It should print nothing. If it names an account, give that account another uid before the next step.
3. Keep the key readable by you only, and let the stack's services read it too. `setfacl` comes with the `acl` package
   (`sudo apt install acl`).

   ```bash
   chmod 600 ~/.config/mandately/app.pem
   setfacl -m u:10001:r ~/.config/mandately/app.pem
   ```

4. Run `mand up`. It writes the 3 settings into the watch's and the dashboards' files, the key as its path on the
   server, and says that the stack posts the merge check as the App. Both mount the key read-only. Nothing copies it.

Integrations' GitHub App card on your stack's page then reads In use. Each `mand up` writes the 3 settings again from
that file. Without them, the stack posts the check with `GITHUB_TOKEN`. The stack's guide has the rest.

The `mandately` service is healthy while its watch passes, as often as your schedule's watch job says. Once the last
pass is older than 3 of those intervals, and at least 15 minutes, Docker marks it unhealthy, and `mand ready` names the
service.
