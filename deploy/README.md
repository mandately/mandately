# The central stack

One server runs Mandately for your team. This folder is everything it needs. It is a Docker Compose stack of 5
services:

- `postgres`: one Postgres server with 2 databases, `hatchet` and `mandately`, each with its own login, and a login
  for Grafana that may only read. It listens on the server's loopback, so every `mand` on the server reads the
  stack's ledger.
- `hatchet`: Hatchet Lite, the job runner, queueing on Postgres. Its dashboard, and its port for a worker on this
  server (7077), listen on the server's loopback only.
- `mandately`: `mand watch` against the repository that holds your rules, with the ledger in the `mandately`
  database, at the cadence of the `watch` job in your rules' `schedule.yml` (every minute in the default pack), each
  pass starting that long after the last one started. After each pass it reads again the screens people keep in view:
  Overview, the Inbox and those the menu counts from. The `page` service then reads again any other screen someone
  opened in the last 30 minutes.
- `page`: Mandately's page, apart from the watch: your rules as merged on main, behind each person's Multica sign-in.
  It listens on the server's loopback only, on port 8780. A fault in the page never slows the watch, and
  `docker compose restart page` takes seconds while the watch goes on passing. A word given on the page waits for the
  watch's next pass, and a change a pass makes reaches an open page within seconds.
- `dashboards`: `mand dashboards`, at schedule.yml's `dashboards` cadence (every 15 minutes by default), each write
  starting that long after the last one started. It writes the numbers from the ledger, per day, per week and for
  your baseline, and the lines of `mand health`, into the `mandately` database, and your own pages from
  `.mandately/grafana/dashboards/` on main into the `team_grafana` volume.
- `grafana`: Grafana with 6 dashboards: "Headline numbers", "Flow", "Delivery", "What the rules said", "Escapes,
  learning and scripts" and "Health", and your own pages and datasources from your rules ("Your own pages and
  datasources" in docs/insights/grafana-pages-and-slicing.md). It listens on the server's loopback only. When `dashboards` has written nothing for
  an hour, the health dashboard's first line says when its lines were read.

A nightly backup copies both databases (the ledger with them), Hatchet's keys and the watch's state folder into one
archive with a manifest, encrypted to your key. A restore puts it all back on a new server and checks it against that manifest.

Hatchet Lite is meant for low volume, in Hatchet's own words. No port of the stack faces the internet: Postgres,
Hatchet's dashboard and its port for workers, Grafana and Mandately's page listen on `127.0.0.1` only. Postgres is there for `mand` on the server, which keeps
one ledger and one watch, the stack's: read [Where the ledger lives](#where-the-ledger-lives).

Grafana draws what `mand dashboards` wrote and counts nothing itself, so a number on a dashboard is the number `mand
report` and `mand headline` show for the same window.

## What you need

- A Linux server with Docker Engine and its compose plugin (`docker compose version` answers).
- `git`, `gpg` and `openssl` on the server.
- Your rules merged on your repository's main branch: run `mand init` first. Read the install guide in
  `docs/getting-started/`, and what the stack runs in `docs/getting-started/turn-your-rules-on.md`.
- The tokens `mand init` asked you for: your Multica token and a GitHub token that can read your repositories.

## Install

### With `mand up`

On the server, as a user in the `docker` group, in the checkout of the repository that holds your rules:

```bash
pipx install 'mandately[postgres]'
mand up
```

`mand up` writes this folder's files into `~/.local/share/mandately/stack`, from the installed package, and builds the
mandately image there from the same package. It makes `.env` (mode 600) with a new password for each database and
sign-in. It takes the tokens from `~/.config/mandately/env`, and asks for any that is missing at a prompt that hides
what you type. Then it starts the stack and names the ports and the SSH tunnel for Mandately's page, Hatchet and
Grafana.

Every key reaches the stack one way. Put each in `~/.config/mandately/env`, under the name its connection reads: the
team chat's webhook, an alerts or spend source's token, the cloud's keys. Each `mand up` in your checkout reads your
rules on main. Your `keys.yml`, with Mandately's own rows for the stack's keys, says which service holds each key.
`mand up` writes each into that service's file in the stack's folder (mode 600), which only that service reads:
`connections.env` for the watch, `dashboards.env` for the dashboards and `grafana.env` for Grafana. A connection's
variable goes in as `MANDATELY_<KIND>_<NAME>`, so the stack's own `GRAFANA_URL` and your Grafana alerts source's never
clash. A file or folder goes in by its path, mounted read-only for the service that holds it. When two connections
read one name, such as the boxes' AWS keys and the AWS bill's, give one of them its own value as
`MANDATELY_<KIND>_<NAME>` in `~/.config/mandately/env`, for example `MANDATELY_AWS_COSTS_AWS_ACCESS_KEY_ID`. `mand up`
names each key your rules need that the file lacks. Run outside your checkout, it carries the stack's own keys only,
and the rest of each file stays as it was. No compose file of your own is needed to give a service a key.

Every git call in the stack asks one credential helper, `python3 -m mandately.adapters.gitcred`: the clone of your
rules and its fetches, and the git connection's fetch, push and archive. It answers with the git connection's
credential, Mandately's GitHub App's token when it has one, else `GITHUB_TOKEN`, read on each call and never stored.
It answers GitHub's host only, or your GitHub Enterprise server's. An ssh remote keeps the server's own access.

It starts Mandately's stack only, never Multica. When Multica runs on this server from Multica's own compose file, it
finds Multica's backend. Grafana, Hatchet, Postgres and Mandately's page then move to free ports when 3000, 8888,
7077, 5432 or 8780 is taken. The
`mandately`
service joins Multica's network, in `compose.override.yml`, and reads Multica there. Both stacks have a service called
`postgres`, so on that network the watch reaches its own as `mandately-postgres`.

Until your rules are on main, it starts `postgres`, `hatchet` and `grafana` only. Run it again after the merge. A later
run keeps `.env` and the volumes, fills only a setting that is missing, and builds the image of the installed version.
When the database volume is there and `.env` lost its passwords, it stops, so the stack never gets a password its
database lacks.

Each run that starts the stack writes what it was built from into `built-from` in this folder: the commit pip
recorded when Mandately was installed from git, else the version. On a server that runs Mandately from a checkout of
this repository, the schedule's `follow-main` job (`mand up --follow <checkout>`, every 10 minutes) compares it with
the checkout's main. Behind, it installs main with pip and runs `mand up --no-prompt`, which asks nothing at a prompt.
The watch finishes the pass it is in before it stops, for at most `stop_grace_period` (15 minutes, enough for a
pass while the watch's cadence is 5 minutes or less, the healthcheck's three intervals; a slower watch can have a longer
pass that a stop or a recreate cuts off). A change that needs a person
is said once, in the schedule's log and on the team chat: a ledger migration, `mand up` stopping, or a service not
healthy after the start. Read [Keep the stack at a checkout's main](../docs/workspace-management/upgrades.md#keep-the-stack-at-a-checkout-s-main).

The one setting a later run replaces in `.env` is `GITHUB_TOKEN`, and only on an owner's choice. A `GITHUB_TOKEN` in
`~/.config/mandately/env` other than the stack's is a token of Mandately's own: each run writes it into `.env` and the
watch's file as `MANDATELY_OWN_GITHUB_TOKEN`, so Integrations' Test reads it. Once an owner chooses Use its own token
there, the next run makes it `GITHUB_TOKEN` and restarts the watch and the dashboards on it. Your agents keep pushing with their own
sign-in.

It also makes the stack's ledger the one every `mand` on the server reads: it writes `MANDATELY_LEDGER_URL`, for
`127.0.0.1` and the Postgres port, into `~/.config/mandately/env` (mode 600). An address already in that file stays as
it is. A ledger file in the checkout's state folder is copied in once, after Postgres starts and before the watch does.
The schedule on the server leaves the watch to the stack, and `mand up` stops the watch timer of an earlier
`mand schedule install`. `mand` reads the ledger with psycopg, which `mandately[postgres]` installs: without it,
`mand up` stops before it starts anything.

Once Hatchet is up, it makes a token for a Hatchet worker on this server with `hatchet-admin token create`, as
Hatchet's docs say for a self-hosted Hatchet. It writes the token into `~/.config/mandately/env` as
`HATCHET_CLIENT_TOKEN`, with `HATCHET_CLIENT_HOST_PORT` (`127.0.0.1` and `HATCHET_GRPC_PORT`) and
`HATCHET_CLIENT_TLS_STRATEGY=none`, and never prints it. The token lasts 10 years, where Hatchet's default is 90 days.
A token already in that file stays as it is, with the address beside it. Then `mand schedule install --with hatchet`
keeps the worker running, and it runs your schedule's jobs on this Hatchet, the watch left out. A worker installed
before `mand up` is started again, so it reads the new settings.

The steps below that run in `/opt/mandately/deploy` run in `~/.local/share/mandately/stack` instead, such as
`docker compose logs mandately` and the backup. `docker compose` there reads `compose.override.yml` by itself.

### From a checkout

1. Check out this repository at `/opt/mandately`.

   ```bash
   sudo git clone https://github.com/mandately/mandately /opt/mandately
   ```

2. Make your settings file from the example, readable by root only.

   ```bash
   cd /opt/mandately/deploy && sudo install -m 600 .env.example .env
   ```

3. Fill in `.env`. Each database password takes letters and digits only, since it goes into a connection URL. Make
   each one with `openssl rand -hex 24`, `GRAFANA_DB_PASSWORD` included. Set `HATCHET_ADMIN_EMAIL` and
   `HATCHET_ADMIN_PASSWORD` for your sign-in to Hatchet's dashboard. That password needs 8 to 64 letters and digits,
   with an upper-case letter, a lower-case letter and a digit. Set `GRAFANA_ADMIN_PASSWORD` for your sign-in to
   Grafana. Set `MANDATELY_RULES_REPO` to your rules repository's https URL.
   Then put the tokens in the services' own files beside `.env`, mode 600, one `NAME=value` per line:
   `MULTICA_TOKEN` and `GITHUB_TOKEN` in `connections.env`, and `GITHUB_TOKEN` in `dashboards.env`.

4. Start the stack and wait until every service is healthy.

   ```bash
   sudo docker compose up -d --build --wait
   ```

5. Check the watch. The log says what it reads, then one line per pass.

   ```bash
   sudo docker compose logs mandately
   ```

   You will see `Watching 1 board and 2 repositories. Recording, changing nothing.`, with your own numbers.

6. Measure your baseline once, before the watch week.

   ```bash
   sudo docker compose run --rm mandately baseline
   ```

7. Open Hatchet's dashboard through an SSH tunnel from your own machine, then visit `http://localhost:8888`.

   ```bash
   ssh -L 8888:127.0.0.1:8888 you@your-server
   ```

   Sign in with `HATCHET_ADMIN_EMAIL` and `HATCHET_ADMIN_PASSWORD`. Hatchet makes that user on its first start, in
   place of the default login its docs show.

8. Open Grafana the same way, then visit `http://localhost:3000`.

   ```bash
   ssh -L 3000:127.0.0.1:3000 you@your-server
   ```

   Sign in as `admin`, or the `GRAFANA_ADMIN_USER` you set, with `GRAFANA_ADMIN_PASSWORD`. Anonymous access and sign-up
   are off. It opens on the headline numbers. They appear after the first write, within 15 minutes of the start.

9. Fill the dashboards with the weeks before today, once. Give the day your watch began.

   ```bash
   sudo docker compose run --rm dashboards dashboards --once --since 2026-11-16
   ```

   Each later write covers the last 35 days. What needs a person is also on the command line:

   ```bash
   sudo docker compose run --rm mandately health
   ```

## Open the page

Mandately's page runs in the `page` service, apart from the watch, once your rules are on main. It shows your rules
as merged there, and each person signs in with their own Multica token. What they may do comes from `people.yml`:
the owner holds every right, someone under `roles` the rights listed there, and anyone else in your Multica workspace
sees the page read-only. A token for another workspace, a wrong one and an expired one are refused. Saving from the
page is not built yet: change your rules with `mand admin` in your own checkout, then open a pull request.

1. Open a tunnel from your own machine, then visit `http://localhost:8780`.

   ```bash
   ssh -L 8780:127.0.0.1:8780 you@your-server
   ```

2. Paste your Multica token: a personal access token from your Multica settings, under API Tokens. It goes to your
   Multica only, to read who you are. A sign-in lasts `session_hours` from `people.yml` (12 in the default pack). The
   page asks Multica about the token again every `session_recheck_min` (10 minutes), so a token you revoke there ends its
   sign-in within that time. A restart of the stack keeps each sign-in: the stack keeps it in its state volume, with
   the token sealed by `MANDATELY_SESSION_KEY`, which `mand up` writes once into `.env` and never shows. Neither the
   token nor the sign-in cookie is written in the clear. A new or missing key signs everyone out.

The page links to Hatchet and Grafana at `HATCHET_URL` and `GRAFANA_URL`, and to your board at `MULTICA_APP_URL`
when you set it in `.env`.

### Behind your own proxy

To open the page without a tunnel, put your own proxy in front of `127.0.0.1:8780`, with TLS, on a name of its own.

1. Point the proxy at `http://127.0.0.1:8780`, and keep the `Host` header the browser sent. With Caddy:

   ```text
   mandately.your-domain {
     reverse_proxy 127.0.0.1:8780
   }
   ```

2. Set `MANDATELY_UI_URL=https://mandately.your-domain` in `.env`. The page then answers on that name too, and its
   sign-in cookie travels over HTTPS only.

3. Recreate the service, so it reads the new setting.

   ```bash
   docker compose up -d mandately
   ```

The page answers on `localhost`, `127.0.0.1` and that name only. A call from another site is refused by its origin,
so the page stays yours even with the proxy in front.

### The signed record

The owner exports the signed record from Overview in one click: the export `mand export` writes, as one zip. The
service signs it with an SSH key your team keeps for signing. The key stays your file: the service passes its path to
`ssh-keygen` and never copies it.

1. Make a signing key for the stack. It has no passphrase, as nobody types one at the page, and the service's user
   (uid 10001) reads it.

   ```bash
   sudo mkdir -p /etc/mandately
   sudo ssh-keygen -t ed25519 -N '' -C wexby-labs -f /etc/mandately/signing_key
   sudo chown 10001 /etc/mandately/signing_key
   ```

2. Set `MANDATELY_EXPORT_KEY=/etc/mandately/signing_key` and `MANDATELY_EXPORT_SIGNER=wexby-labs` in `.env`. The
   signer is the name your auditor finds your public key under.

3. Recreate the page's service. It mounts the key read-only.

   ```bash
   docker compose up -d page
   ```

Give your auditor `/etc/mandately/signing_key.pub` as an allowed signers file, as the docs' ledger page says under
Export. Each export is a row on the ledger that says who exported it and when. Until both settings are set, the button
is off and says what to set.

### Mandately's GitHub App

A rule for main can require `mandately/merge-check` from Mandately's GitHub App alone, as the install guide's "Require
the check from Mandately's App" says. The stack then posts the check as the App. Its private key stays your file,
readable by you alone and by the services' user (uid 10001), through one ACL entry.

1. Put the App's 3 settings in `~/.config/mandately/env`: `MANDATELY_GITHUB_APP_ID`, `MANDATELY_GITHUB_APP_KEY`, the
   path of the key, and `MANDATELY_GITHUB_APP_INSTALLATION`.
2. Check that no account on this server has uid 10001. A grant to the uid is a grant to that account too, and the App
   can write checks and settings on your repos.

   ```bash
   getent passwd 10001
   ```

   It should print nothing. If it names an account, give that account another uid before the next step.
3. Let the services' user read the key. `setfacl` comes with the `acl` package (`sudo apt install acl`).

   ```bash
   chmod 600 ~/.config/mandately/app.pem
   setfacl -m u:10001:r ~/.config/mandately/app.pem
   ```

4. Run `mand up`. It writes the 3 settings into `connections.env` and `dashboards.env`, the key as its path on this
   server, and says so. The `mandately`, `page` and `dashboards` services mount the key read-only at that path, and
   nothing copies it.

`mand up` writes the 3 settings again on each run, from that file, and leaves them out when the file names no App. It also
says when the services' user cannot read the key, and when uid 10001 is an account on this server. Without the
settings, the stack posts the check with `GITHUB_TOKEN`. When you replace the key with a new file, recreate the
three services, as a mount keeps the file it started with:

```bash
docker compose up -d --force-recreate mandately page dashboards
```

### Test boxes

With a `cloud:` section in your rules, the watch starts test boxes. It needs your cloud's keys and Mandately's box key,
the SSH key it reaches each box with.

1. Put your cloud's keys in `~/.config/mandately/env`, under the names its connection reads: `AWS_ACCESS_KEY_ID` and
   `AWS_SECRET_ACCESS_KEY` with `AWS_REGION`, `HCLOUD_TOKEN`, or `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and
   `AZURE_CLIENT_SECRET`.
2. Make the box key once, unless `MANDATELY_BOX_KEY` in that file names another, and let the services' user read it,
   as for the App's key:

   ```bash
   ssh-keygen -t ed25519 -N '' -f ~/.ssh/mandately_boxes
   setfacl -m u:10001:r ~/.ssh/mandately_boxes
   ```

3. Run `mand up` in your checkout. It writes the keys your `cloud:` section's connection reads into `connections.env`,
   the watch's file, as `MANDATELY_<KIND>_<NAME>`, so the backup's AWS keys below keep theirs, and the box key's path. It mounts the box
   key and its `.pub` read-only at their paths for the watch. Each box's host key is kept in the stack's state.

## Backups

One backup is one file, `mandately-<time>.tar.gpg`. It holds:

- `mandately.dump` and `hatchet.dump`: each database, from `pg_dump` in custom format, with its table list.
- `hatchet-config.tar`: the keys Hatchet generated on first start. Without them, Hatchet cannot read its restored data.
- `state.tar`: the watch's state folder, copied online while the watch runs, with the SQLite ledger of a stack set
  up before the ledger moved into Postgres.
- `manifest.json`: the versions, the sha256 of each file and the tables in each dump. For the ledger in the
  `mandately` database, its rows per table and its last entry and hash, counted in the dump's own snapshot, and whether
  its hash chain holds. The same for a SQLite ledger in the state folder.

Each dump and its table count come from one snapshot of the database, so both agree while Hatchet adds tables. The
backup then reads each dump to its end, and an upload is read back from the bucket by its size. A dump or an upload
that fails these checks fails the backup.

### Set up the key

The server encrypts with your public key. The private key stays off the server, so the server can write backups
but never read one back.

1. On your own machine, make a key and keep it somewhere safe, such as your password manager.

   ```bash
   gpg --quick-gen-key "Mandately backups" default default never
   ```

2. Export its public half and copy it to the server, into `/opt/mandately/deploy/backup-key.asc`.

   ```bash
   gpg --armor --export "Mandately backups" > backup-key.asc
   ```

3. In `.env`, set `BACKUP_GPG_KEY=/opt/mandately/deploy/backup-key.asc`. Set `BACKUP_GPG_FINGERPRINT` to the
   fingerprint `gpg --fingerprint "Mandately backups"` shows. A key file with any other fingerprint stops the
   backup, so a swapped file never receives your data.

### Take one, then every night

1. Take a backup now and read its last line.

   ```bash
   sudo /opt/mandately/deploy/backup.sh
   ```

2. Run it every night at 02:30 UTC with the systemd timer.

   ```bash
   cd /opt/mandately/deploy
   sudo cp mandately-backup.service mandately-backup.timer /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now mandately-backup.timer
   ```

   On a server without systemd, copy `mandately-backup.cron` to `/etc/cron.d/mandately-backup` instead. Each run's
   output is in `journalctl -u mandately-backup` (or `/var/log/mandately-backup.log` with cron).

The server keeps the newest 7 backups in `/var/backups/mandately` (`BACKUP_DIR` and `BACKUP_KEEP` change that).

### Off the server

Set `BACKUP_S3_URI` to `s3://<bucket>/<prefix>`, with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and
`AWS_DEFAULT_REGION`. For a store other than AWS, also set `BACKUP_S3_ENDPOINT` to its URL. Each backup is uploaded
after it is written, by the AWS CLI's own image, so the server needs no CLI. Only an encrypted file is uploaded:
with `BACKUP_S3_URI` set and no key, the backup stops before it starts. How long the bucket keeps backups is the
bucket's lifecycle rule.

Without a key, backups stay on the server, unencrypted and readable by root only.

### Grafana

Grafana has nothing of its own to back up. Its data source and its 6 dashboards come from the files in `grafana/`, and
its volume holds sign-in sessions only. The numbers it draws are in the `mandately` database, which the backup holds,
and `mand dashboards` writes them again from the ledger on its next pass. An edit made in Grafana is refused: change a
dashboard in `grafana/build.py`, run it, and restart Grafana. Your own pages come again from main on that pass too, and
your own datasources from main at the next `mand up`, with their secrets from `~/.config/mandately/env`, which it
writes into `grafana.env` in the stack's folder for Grafana alone.

## Restore

On a new server, restore before the stack first starts. `restore.sh` starts Postgres alone and puts everything
back. Then it checks the result against the manifest and leaves the stack stopped.

1. Do steps 1 to 3 of the install. Your old `.env` works, and so do new passwords.

2. Copy the backup to the server, then import your private key as root, for the restore only.

   ```bash
   sudo gpg --import mandately-backups-private.asc
   ```

3. Restore. It exits with status 0 only when every check passed.

   ```bash
   sudo /opt/mandately/deploy/restore.sh mandately-20261116T023000Z.tar.gpg
   ```

4. Start the stack, then remove the private key from the server.

   ```bash
   cd /opt/mandately/deploy && sudo docker compose up -d --wait
   sudo gpg --delete-secret-keys "Mandately backups"
   ```

The restore checks each file's sha256 before it writes anything. Then it checks each database has the tables the
backup counted, and the ledger's rows per table, its last entry and its hash chain, in the `mandately` database and in
any SQLite file in the state folder. A difference stops it with a
message that names it.

A stack that already holds data is left as it is. To delete that data and restore the backup over it, add
`--replace`. To keep the private key off the server, decrypt the backup on your own machine with `gpg --decrypt`.
Then copy the `.tar` to the server and give that to `restore.sh`.

### Rehearse it

Run a whole recovery on a separate copy of the stack, on any server with Docker.

```bash
sudo /opt/mandately/deploy/rehearse.sh
```

It brings up a copy named `mandately-rehearsal`, with its own volumes, passwords and throwaway key. It checks that
Grafana is healthy, reads the `mandately` database and has its 6 dashboards. It seeds the copy and backs it up. Then it
deletes the copy with its volumes, restores it from the backup and compares every table's row count and the ledger.
Last, it checks Grafana again. It can run beside your own stack and leaves it as it is. The copy's Postgres uses
`127.0.0.1:15432`, its Hatchet dashboard `127.0.0.1:18888`, its port for workers `127.0.0.1:17077` and its Grafana
`127.0.0.1:13000`.

## Upgrades

Every image is pinned to a version in `compose.yml` and `Dockerfile`, so an upgrade is a change to those files.
A stack that follows a checkout's main (`mand up --follow`, above) upgrades on its own, except for a ledger migration,
which it names and leaves to you.
Take a backup first, check out the new version, migrate the ledger with `docker compose run --rm mandately upgrade`
(it says what would change; `upgrade --apply` makes the change), then start the stack again.
The steps, and what changes in each release, are in [Upgrades](../docs/workspace-management/upgrades.md).

A stack set up before Grafana has no login for it in Postgres, since the databases were made on its first start. Add
`GRAFANA_DB_PASSWORD` and `GRAFANA_ADMIN_PASSWORD` to `.env`, then make the login once, before you start the new
version.

```bash
cd /opt/mandately/deploy && sudo docker compose up -d --wait postgres
sudo sh -c '. ./.env && docker compose exec -T postgres psql -U postgres -v ON_ERROR_STOP=1 \
  -v password="$GRAFANA_DB_PASSWORD"' <<'SQL'
CREATE ROLE grafana LOGIN PASSWORD :'password';
GRANT CONNECT ON DATABASE mandately TO grafana;
SQL
```

## Where the ledger lives

The ledger is in the `mandately` database. The `mandately` and `dashboards` services open it through
`MANDATELY_LEDGER_URL`, which `compose.yml` builds from `MANDATELY_DB_PASSWORD` in `.env`. Grafana's login reads only
the 2 tables `mand dashboards` writes, never the ledger. Every `mand` on the server opens the same ledger on
`127.0.0.1:${POSTGRES_PORT}` (default 5432), through the `MANDATELY_LEDGER_URL` that `mand up` writes into
`~/.config/mandately/env`. With a stack from a checkout, write that line yourself, with the `mandately` login and its
password from `.env`. When 5432 is taken on the server, set `POSTGRES_PORT` in `.env`. To see where the ledger is and
how much it holds:

```bash
cd /opt/mandately/deploy && sudo docker compose exec mandately mand ledger --state /state
```

The `mandately` service's healthcheck runs the same command with `--watched`. The service is healthy once the watch
has opened its ledger, and while it passes. Once its last pass is older than 3 of its intervals (the `watch` job's
`every` in your rules' `schedule.yml`, every minute in the default pack), and at least 15 minutes, Docker marks it
unhealthy. After a start, it
counts from the start until the first pass. While the watch waits for your rules to merge, the service stays healthy.

### Move an existing stack

A stack set up before this version kept its ledger as the file `ledger.db` in the `mandately_state` volume. Upgrade it
as in [Upgrades](#upgrades), backup first. The upgrade's `--apply`, or else the watch when it starts, copies the file
into the `mandately` database, checks the copy against the file and says how many rows and transitions it copied. The
file stays in the volume, unchanged, and nothing reads it after the copy. To see the copy's line and check the ledger:

```bash
cd /opt/mandately/deploy && sudo docker compose logs mandately | grep Copied
sudo docker compose exec mandately mand ledger --state /state
```

Until the copy, `mand dashboards` stops with a message that names the file, since the empty ledger would show nothing,
and Docker starts it again until the watch has made the copy. The copy goes into an empty ledger only: a database that holds entries
is never written over.
