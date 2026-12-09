# Security

Mandately runs on your team's machine or on your own server, and sends your code nowhere. It uses your own agent and
model accounts, and the credentials you give it stay on that machine. Your rules name each key your team holds by its
name only, in `keys.yml` `keys`: a value is never written to a rules file or to the ledger.

## Where it runs

`mand` runs on your machine, and Mandately's stack on a server of yours, beside your own Multica. No port of the stack
faces the internet: Postgres, Hatchet's dashboard, Grafana and Mandately's app listen on the server's loopback only.
You reach the app through your own tunnel or proxy, and sign in with your Multica account. How long a session lasts is
`people.yml` `session_hours`.

Your agents send code to their model providers, as they do without Mandately. Mandately itself sends it nowhere.

## What it reads and writes

- It reads your board and your repositories with the credentials you give it: environment variables, or the sign-in
  of the `multica` and `gh` command lines.
- In the watch week it only reads. A write to your board or to GitHub stays off until a person turns it on, by a pull
  request that changes `connections.yml` `writes`.
- It writes the ledger on your machine, outside your repository, or in the stack's Postgres. The watch removes anything
  with a credential's shape before it records an event, and keeps what it removed by kind and field, never the value.
- A rules file, or a change to one, that holds a credential's shape is refused, naming its kind.

## Secrets by name

The file `.mandately/connections.yml` names a workspace and repositories, never a token. Mandately's tokens on a
machine are in `~/.config/mandately/env`, readable only by you. On the stack's server, `mand up` gives each key to the
service that holds it, by its row in `keys.yml`, and to nothing else. Read
[Zones and keys](../agents-and-automation/zones-and-keys.md#the-keys-your-team-holds) for who holds each key, and
[Key rotation and leaks](key-rotation-and-leaks.md) for when one is due and how `mand leaks` finds one left behind.

## Where things live

| what | where |
|---|---|
| your rules | `.mandately/` in your repository, read from the main branch |
| the ledger, the baseline and a copy of the merged rules | `~/.local/share/mandately/<owner>-<repo>/`, or `$MANDATELY_HOME`. With Mandately's stack, the ledger is in its Postgres |
| Mandately's tokens on this machine | `~/.config/mandately/env`, readable only by you |
| the schedule's timers or Hatchet worker, with systemd | `~/.config/systemd/user/mandately-*` |
| Mandately's stack from `mand up`, and its settings | `~/.local/share/mandately/stack/`, with its `.env` readable only by you |

For `github.com/acme/api`, the folder is `~/.local/share/mandately/acme-api/`. The ledger is one SQLite file and it is
your record: back up its folder. It sits outside the repository, so `git clean` leaves it alone. To keep the ledger in
Postgres instead, set `MANDATELY_LEDGER_URL`, as in [A ledger in Postgres](backups-and-restore.md#a-ledger-in-postgres). On a
server with Mandately's stack, `mand up` sets it to the stack's ledger, and the stack's backups hold it.

## Report a problem

Report a vulnerability in private: open the
[Security tab of Mandately's repository](https://github.com/mandately/mandately/security) and choose "Report a
vulnerability". Please keep it off the public issues.

Tell us what you found, how to reproduce it, which version you ran (`mand --version`) and what an attacker could do
with it. We confirm that we received it, tell you what happens next, and credit you in the fix's notes unless you
prefer not.

Fixes go into the latest version. Update with `pipx upgrade mandately`, as [Upgrades](upgrades.md) says.
