# Builders and the runner

The **runner** is the part of Mandately that runs on your team's machine, beside your agents, and takes work within
your rules. It sends your code nowhere, and your keys stay with it. A builder is the agent that does the work: the role
that may `build` takes each item of a released plan and opens its change. Its role file says how many items it takes
at once (`roles/builder.md` `capacity`), `zones.yml` says where it runs and what each place may hold, and the runner
checks each job against its issue's consent before any agent starts. Agents > Runner shows where your agents run, the
runner's jobs and the test boxes that are up.

<!-- figure: runner | Agents > Runner on the watch week: where your agents run, and what each place may hold -->

## The Builder

The Builder builds each item of a released plan, on a branch, as a pull request. It takes an item the Planner filed and
a person released, reads its brief, and changes the files inside the item's consent. It never reviews its own change:
the Reviewer does. When a decision stops it, it asks with `ask` and ends its run. In a zone that may not push, it ends
by writing its branch as one bundle, and the runner lands it: read
[Work from agents that may not push](landing.md#work-from-agents-that-may-not-push).

An agent acts as it: the one named Builder in `.mandately/agents/`. Its role may `build` and `ask`, and its `capacity`
says how many items its agent works on at once, 1 without it. Read [Builder](../agents-and-automation/roles/builder.md) for the default
pack's file as it ships, and [Capacity](../agents-and-automation/roles/index.md#capacity).

## The runner takes jobs within your rules

The runner sits on your machine, beside your agents. It takes each agent job that waits and checks it against its
issue before any agent starts. A job names its issue, the agent, the paths it will change and the keys it needs, by
name. A job never carries a command: the runner starts every agent with its own, so whoever queues a job runs nothing
on your machine.

1. Queue a job:

   ```bash
   mand runner queue --issue WX-12 --agent Claude --scope wexby/api:src/login/form.py --key STRIPE_TEST_KEY
   ```

2. Start the runner with the command that starts an agent:

   ```bash
   mand runner start --model-key ANTHROPIC_API_KEY --run "my-agent --headless"
   ```

   It looks for jobs every 30 seconds. Add `--once` to take the jobs that wait now, then stop, and `--timeout 2h` to
   stop an agent that runs longer, with everything it started.
   Add `--outbox <folder>` to land the work of agents in a zone that may not push. Read [Work from agents that may
   not push](landing.md#work-from-agents-that-may-not-push).

The runner reads the issue live from your board, with its parents, and refuses the job when:

- the board could not be read, or has no such issue
- the issue is done or cancelled
- its class starts on a `release` that nobody said, on it or on a parent whose release covers it
- a `hold` is the latest word on it or on a parent
- the job would change a path outside its consent that the merge check binds: with `consent_scope: held`, the default,
  only a path in `go_paths`, and never one in `free_paths`
- the job would hold a key its consent does not name
- its zone in `zones.yml` does not list a key the agent would hold
- the runner itself holds no such key

Its consent is the one the merge check reads: the issue's `## Consent` blocks, each parent's under
[`consent_with_parent`](../reference/rules/classes.md#consent-with-parent), and the lines a `widen` or a reply added. It binds a path
as the merge check does ([`consent_scope`](../reference/rules/classes.md#consent-scope)). So a job runs on a path the merge check
will pass. A refused job starts no agent. Your ledger keeps a refused run, with the rule and
one sentence on why, and `mand health` lists it. A job with no paths works within its issue's consent. Either way, the merge check on each pull
request still checks every path.

A job in bounds starts its agent, and the run reaches your ledger as your board's own runs do: when it started, how it
ended and how long it took. The agent reads its issue from `MANDATELY_ISSUE` and its brief from `MANDATELY_BRIEF`.

Run one runner per ledger: the jobs wait on the ledger, and 2 runners could take the same one.

## The runner checks where your agents run

`mand runner check` compares each place your agents run with your `zones.yml`. It names what a place should not hold,
such as a credential its zone does not list, or a push credential where pushing is not allowed. It reads names, never
a value. Read [`zones.yml`](../reference/rules/zones.md).

## Your keys stay with the runner

The runner holds your model keys and credentials on its own machine, and an agent gets only the ones it needs. Your
rules name the keys: each zone in `zones.yml` lists the keys it may hold. The values stay on the runner's machine:

- each zone's own keys in a file of its own, `~/.config/mandately/keys/<zone>.env`, one `KEY=value` per line
- the keys every zone shares, such as your model key, in the runner's environment

Each agent gets a few plain settings, the model keys you name and the keys its job names, and no other. A job in a zone
reads that zone's file first, then the environment. A zone's file reaches only that zone's agents. Make each file
readable by the runner's user only, with `chmod 600`: the runner reads no file other users can read, and refuses its
zone's jobs until you fix it.

Start each agent in a container of its zone, so it reaches its own keys and nothing else on the machine. In the
command you give `mand runner start`, the word `{env}` becomes `-e NAME` for each key the agent gets, and `{zone}`
becomes the job's zone:

```bash
mand runner start --model-key ANTHROPIC_API_KEY \
  --run "docker run --rm --label mandately.zone={zone} {env} my-agent-image --headless"
```

Docker reads each value from the runner's environment, so no value is on a command line. `mand runner check` then
checks that container against its zone. When an agent runs past `--timeout`, the runner sends SIGTERM to the `docker
run` client, which passes it on to the container. Add `--init`: without it, the agent runs as the container's first
program, which ends on SIGTERM only if it handles it. The runner kills the client if it still runs 10 seconds later,
and that does not stop the container: `docker stop` does. An agent the runner starts outside a container runs as the
runner's own user, and that user can read the key files.

The ledger names keys and never holds their values. The runner cuts the value of every key it holds out of what it
records, then the redaction runs over it. It cuts them out of the agent's output too, as it passes it on.

## Run it

The runner comes 2 ways. Each runs `mand runner start`.

- **The image.** Build it from the repository root with `docker build -t mandately-runner .`. It keeps a clone of your
  rules repository, from `MANDATELY_RULES_REPO`, and the ledger in `/state`. Mount your keys folder at `/keys`, owned
  by the image's user, uid 10001. To start agents in containers, it also needs the Docker socket. That reaches
  the whole machine, so keep the runner's container out of your agents' zones.
- **One file.** Run `python -m mandately.runner.binary` where Mandately is installed. It writes `dist/mand`, one file
  with Mandately and its one dependency inside. Copy it onto a machine with Python 3.11 or later and run
  `./mand --version`. It needs no other install.

## Agents the board starts

Agents your board starts itself, such as through a Multica daemon, are not runner jobs. They get your rules through
their brief and Mandately's tools, and their runs reach the ledger through the board connection. Read [Agents as files](../agents-and-automation/agents-as-files.md).
Their work lands without a push key too: read [Work from agents the board starts](landing.md#work-from-agents-the-board-starts).

## Read more

- [Steps for a person](steps-for-a-person.md): the same runner on a person's laptop.
- [Landing](landing.md): how a builder's change reaches main.
- [`zones.yml`](../reference/rules/zones.md): the places your agents run, and what each may hold.
- [`keys.yml`](../reference/rules/keys.md): the keys your team holds, and the leak check.
