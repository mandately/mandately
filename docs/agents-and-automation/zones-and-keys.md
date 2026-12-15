# Zones and keys

Two files say what may sit where. `zones.yml` `zones` names the places your agents run, with the `keys` each may hold
and where it `writes`. `keys.yml` `keys` names every key your team holds and who holds each. Neither ever holds a
value: names only. Runner, under Agents in the app, shows each zone with what the last check found.

<!-- figure: runner | Agents, Runner: each zone, the keys it may hold by name, where it may write, and the last isolation check. -->

## Where your agents run

`zones.yml` names the places your agents run, and what each place may hold. `mand runner check` compares each place
with it. The file is optional, and the check runs only once your rules name a zone.

### `zones`

Each zone, by a name you choose, such as `agents`, with the settings below.

### `match`

Which containers are the zone. `{label: key=value}` takes every container that carries that Docker label, and
`{name: <glob>}` takes containers by name, such as `{name: "multica-daemon*"}`.

### `keys`

The credentials the zone may hold, by name, such as `MULTICA_TOKEN`. No value is ever written here. The runner reads
the values on its own machine, from the zone's file `~/.config/mandately/keys/<zone>.env` or its environment. Read
[Your keys stay with the runner](../work-and-ships/builders-and-the-runner.md#your-keys-stay-with-the-runner).

### `writes`

The only places inside its containers that the zone may write. Each is a path that starts with `/`.

### `push`

`true` when the zone may hold a credential that pushes to git, such as `GITHUB_TOKEN`. The default is `false`.

The work of a zone that may not push still reaches a pull request. Its agents leave their commits with the runner. Once
the Reviewer passes a commit, the runner pushes that commit and opens the pull request with your git connection's login,
which no agent holds. Read [Work from agents that may not push](../work-and-ships/landing.md#work-from-agents-that-may-not-push).

### `hooks`

Git hooks your own tools write into your agents' clones, one row each. The check passes by a file of that name whose
body is the one the row gives, and names any other. Each row gives:

- `name`: what writes it, for you to read.
- `hook`: the hook's file name, such as `prepare-commit-msg`.
- `sha256`: the digest of its body without its blank lines. In a clone that holds the hook, run
  `grep -v '^[[:space:]]*$' .git/hooks/<hook> | sha256sum`.

Mandately already knows the Co-authored-by hook the Multica daemon writes into the clones it makes, so it needs no row.

### What the check names

`mand runner check` reads each container of each zone from Docker. It names what a container should not hold, by name
and never by value:

| finding | what it means |
|---|---|
| `docker-socket` | the Docker socket is mounted, or a folder that holds it such as `/var/run`, which reaches the whole machine |
| `credentials-folder` | a folder of credentials is mounted, such as `~/.ssh`, `~/.aws` or the runner's keys folder, or a key file that `MANDATELY_SEAT_TOKENS` or `MANDATELY_DEPUTY_TOKENS` names, or a folder that holds one, such as a home folder or `/`, even read-only |
| `privileged` | the container runs privileged, on the host's network or process space, or with a wide capability |
| `push` | a push credential, in a zone that may not push |
| `secret` | a credential the zone does not list under `keys` |
| `write` | a place it may write that the zone does not list under `writes` |
| `hook` | a git hook in a workspace it can write, which a later git command there would run |
| `hooks-path` | `core.hooksPath` pointing anywhere but the repository's own `.githooks` |

A hook your own tools write is no finding once [`hooks`](#hooks) names it, and nor is the Multica daemon's
Co-authored-by hook. A file of that name with any other body is still a `hook`, even when it copies the hook's header.

`mand health` says what the last check found by zone and kind, counted, such as "1 `hook` in zone agents". The doctor's
wake about it says the same. Neither names a container, a path or a key.

It exits with 1 when it finds anything. Run it on each machine where your agents run, every 10 minutes from a
scheduler, so a finding reaches you within minutes.

### Write your zones

Container names and paths differ per machine, so start from `docker inspect` of your own containers. A zone for the
agents a Multica daemon starts. The daemon keeps its own settings in `/home/agent/.claude` and `/home/agent/.multica`,
volumes of its own, so both are in `writes`:

```yaml title=".mandately/zones.yml"
zones:
  agents:
    match: {name: "multica-daemon*"}
    keys: [CLAUDE_CODE_OAUTH_TOKEN, MULTICA_TOKEN]
    writes: [/home/agent/repos, /home/agent/multica_workspaces, /home/agent/.claude, /home/agent/.multica]
    push: false
```

`mand runner check` then names anything else its containers hold. Add it to the zone by pull request when the zone
should hold it, or take it out of the container.

A folder bound from the machine's own `~/.multica` is reported as `credentials-folder`, even when `writes` lists its
path inside the container. It hands the container the Multica sign-in of the person who owns the machine. Give the
daemon a login of its own instead: `MULTICA_TOKEN` in its environment, listed under `keys`, or a volume of its own.

## The keys your team holds

`keys.yml` names the keys your team holds, who holds each, and the day each is due to be rotated. `mand up` gives each
key to the part of the stack that holds it, and nothing else. When a key's due day comes, you are asked once to rotate
it. The file also says where the leak check looks for a credential your agents left behind. It is optional: without it,
the stack gets what your connections read, and nothing is asked.

The file holds names, holders and days, never a value. If anything in it has the shape of a credential, Mandately
refuses the file and names the key, without repeating what it found.

```yaml title=".mandately/keys.yml"
keys:
  SENTRY_AUTH_TOKEN: {held_by: stack:mandately}
  CLAUDE_CODE_OAUTH_TOKEN: {held_by: [runner:worker, runner:review]}
  OPENROUTER_API_KEY: {rotated: 2026-10-14, every: 90, held_by: runner:worker}
  DEPLOY_KEY: {due: 2027-01-31}
  STRIPE_SECRET_KEY: {held_by: outside:product}
scan:
  - ~/.claude/projects
  - /var/log/agents
```

### `keys`

Each key by the name your team gives it, such as `OPENROUTER_API_KEY`, with who holds it, the day it is due, or both.

### `held_by`

Who holds the key: one holder, or a list of them.

- `stack:<service>`: a service of Mandately's stack. `mandately` is the watch, `page` is Mandately's page, which reads
  the watch's file and holds what it holds, `dashboards` writes the dashboards' numbers, and `grafana` draws them. Each run of `mand up` writes the key from
  `~/.config/mandately/env` into that service's own file in the stack's folder: `connections.env`, `dashboards.env` or
  `grafana.env`. A file or folder goes by its path, mounted read-only at that path.
- `runner:<zone>`: a zone of [`zones.yml`](#where-your-agents-run). The zone must list the key under its `keys`.
- `outside:<holder>`: held where Mandately gives keys to nobody, such as your product's services or your CI. You
  choose the holder's name, such as `product` or `ci`. Mandately carries the key nowhere and checks it against
  nothing. The row is there so that a consent's `keys:` line can name the key.

Mandately's own rows name the stack's own keys: the GitHub token, or Mandately's GitHub App, for the watch and the
dashboards, and the Multica token, the folders of your agents' clones and your board's token files for the watch. You
never copy them. A row of yours with the same name changes only the settings it gives.

One of them is the doctor's own GitHub key, `MANDATELY_DOCTOR_GITHUB_TOKEN`, held by the stack. A person makes it, and
it pushes `land/*` branches only. The stack runs each command the doctor runs under its grants with this key, in place
of its own. Without it, the doctor pushes nothing. Read [What it runs under its grants](roles/doctor.md#what-it-runs-under-its-grants).

Mandately's own rows also name the keys the stack makes itself, each with `made` (below): the database passwords, the
sign-in passwords for Hatchet and Grafana, and the page's session key. Their holders are the stack's services that read
them, `postgres` and `hatchet` included.

Once your file names a `stack:` or `runner:` holder of its own, it is your whole list. Each key a connection in
[`connections.yml`](../reference/rules/connections.md) reads then needs a row, and Mandately refuses the rules until it has one. Without
holders of your own, the watch gets every key your connections read, and Grafana every secret your datasources name.

List every key your team holds, not only the stack's. A consent's `keys:` line may name only the keys this file
lists, so a key with no row is refused when someone drafts or confirms a request that names it. Without the file, any
name is taken.

### `made`

Only in Mandately's own rows: the stack makes the key itself. The first `mand up` makes it from random bytes and writes
it into the stack's `.env`, where the services that hold it read it. A later run keeps it. `mand up` never takes it from
`~/.config/mandately/env` or writes it into a service's own file.

```yaml
POSTGRES_PASSWORD: {held_by: stack:postgres, made: {as: hex, bytes: 24}}
```

- `as`: `hex`, letters and digits, or `base64url`.
- `bytes`: how many random bytes.
- `prefix`: optional, what goes before the random part, for a service's own password rule.

A row of yours may name the same key, for its holders outside the stack. Mandately refuses a `made` of yours.

A key Postgres holds stays in the database too. While the database is there, `mand up` makes no new one: it stops and
asks for the `.env` the stack was made with.

### `rotated`, `every` and `due`

The day the key is due to be rotated. Give either:

- `rotated` and `every`: the day it was last rotated, such as `2026-10-14`, and the number of days between rotations.
  It is due `every` days after `rotated`.
- `due`: a due day of its own, such as `2027-01-31`.

A key with a holder and no due day is never asked about.

### `scan`

The files and folders the leak check reads, such as your agents' transcripts and their runs' output. A folder is read
with everything in it. `~` is your home folder, and `*` matches several names.

## Read more

- [`keys.yml`](../reference/rules/keys.md): when a key is due, the leak check, and a key that is missing.
- [Builders and the runner](../work-and-ships/builders-and-the-runner.md): how the runner gives each agent its zone's keys.
- [Seats](seats.md): the subscriptions your agents' runs use.
