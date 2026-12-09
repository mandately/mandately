# Backups and restore

The ledger is your record, so keep a copy of it where your team cannot change it. On your machine, it is one folder.
On Mandately's stack, `deploy/backup.sh` takes the whole stack into one archive every night, encrypted to your key, and
`deploy/restore.sh` puts it back on a new server and checks it against that archive's manifest.

## On your machine

The ledger, the baseline and a copy of your merged rules live in one folder per repository,
`~/.local/share/mandately/<owner>-<repo>` unless you set `MANDATELY_HOME`. Copy it while the watch is stopped:

```bash
cp -a ~/.local/share/mandately/<owner>-<repo> ~/mandately-backup
```

To put it back, stop the watch and copy the folder back in its place. Your rules are in your repository, so git keeps
them.

## On your stack

One backup is one file, `mandately-<time>.tar.gpg`. It holds:

- `mandately.dump` and `hatchet.dump`: each database, from `pg_dump` in custom format, with its table list. The ledger
  is in the `mandately` database.
- `hatchet-config.tar`: the keys Hatchet generated on its first start. Without them, Hatchet cannot read its restored
  data.
- `state.tar`: the watch's state folder, copied while the watch runs.
- `manifest.json`: the versions, the SHA-256 of each file and the tables in each dump. For the ledger, its rows per
  table, its last entry and whether its hash chain holds, counted in the dump's own snapshot.

The backup reads each dump to its end before it keeps it, so a broken dump fails the backup, not the restore. Grafana
has nothing of its own to back up: its dashboards come from files, and its numbers from the ledger.

Run each command below in the stack's folder: `~/.local/share/mandately/stack` for a stack that `mand up` started, or
`/opt/mandately/deploy` for one run from a checkout.

### Set up the key

The server encrypts with your public key. The private key stays off the server, so the server writes backups and never
reads one back.

::: steps
::: step Make a key
On your own machine, make a key and keep it somewhere safe, where your team keeps its passwords:

```bash
gpg --quick-gen-key "Mandately backups" default default never
```
:::

::: step Give the server its public half
Export the public half and copy it into the stack's folder on the server, as `backup-key.asc`:

```bash
gpg --armor --export "Mandately backups" > backup-key.asc
```
:::

::: step Name it in the stack's settings
In the stack's `.env`, set `BACKUP_GPG_KEY` to the key file's path and `BACKUP_GPG_FINGERPRINT` to the fingerprint
`gpg --fingerprint "Mandately backups"` shows. A key file with another fingerprint stops the backup, so a swapped file
never receives your data.
:::
:::

Without a key, backups stay on the server, unencrypted and readable by root only.

### Take one, then every night

Take a backup now and read its last line:

```bash
sudo ./backup.sh
```

Then run it every night at 02:30 UTC with the systemd timer the folder holds. Its service runs
`/opt/mandately/deploy/backup.sh`: for a stack that `mand up` started, change that path in `ExecStart` to the stack's
folder first.

```bash
sudo cp mandately-backup.service mandately-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now mandately-backup.timer
```

On a server without systemd, copy `mandately-backup.cron` to `/etc/cron.d/mandately-backup` instead, with the same
path. The cron line reads the server's own time zone. Each run's output is in `journalctl -u mandately-backup`, or in
`/var/log/mandately-backup.log` with cron. The server keeps the newest 7 backups in `/var/backups/mandately`:
`BACKUP_DIR` and `BACKUP_KEEP` in `.env` change that.

### Off the server

Set `BACKUP_S3_URI` to `s3://<bucket>/<prefix>`, with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and
`AWS_DEFAULT_REGION`. For a store other than AWS, also set `BACKUP_S3_ENDPOINT` to its address. Each backup is uploaded
once it is written, and read back from the bucket by its size. Only an encrypted backup leaves the server: with
`BACKUP_S3_URI` set and no key, the backup stops before it starts. How long the bucket keeps backups is the bucket's
own rule.

## Restore

On a new server, restore before the stack first starts. `restore.sh` starts Postgres alone and puts everything back.
Then it checks the result against the manifest and leaves the stack stopped.

::: steps
::: step Set up the server
Set the stack up as for a new install, without starting it. Your old `.env` works, and so do new passwords.
:::

::: step Bring the backup and the key
Copy the backup to the server, then import your private key as root, for the restore only:

```bash
sudo gpg --import mandately-backups-private.asc
```
:::

::: step Restore
It exits with status 0 only when every check passed:

```bash
sudo ./restore.sh mandately-20261116T023000Z.tar.gpg
```
:::

::: step Start the stack, then remove the key
```bash
sudo docker compose up -d --wait
sudo gpg --delete-secret-keys "Mandately backups"
```
:::
:::

The restore checks each file's SHA-256 before it writes anything. Then it checks that each database has the tables the
backup counted, and the ledger's rows per table, its last entry and its hash chain. A difference stops it, with a
message that names it.

A stack that already holds data is left as it is. To delete that data and restore the backup over it, add `--replace`.
To keep the private key off the server, decrypt the backup on your own machine with `gpg --decrypt`, copy the `.tar` to
the server and give that to `restore.sh`.

### Rehearse it

Run a whole recovery on a separate copy of the stack, on any server with Docker:

```bash
sudo ./rehearse.sh
```

It brings up a copy named `mandately-rehearsal`, with its own volumes, passwords and a key it throws away. It seeds the
copy and backs it up, deletes the copy with its volumes, restores it from the backup and compares every table's row
count and the ledger. It runs beside your own stack and leaves it as it is.

## A ledger in Postgres

Set `MANDATELY_LEDGER_URL` to a Postgres database's address, and every `mand` keeps its ledger there instead of in the
SQLite file in the state folder. It needs psycopg: `pip install 'mandately[postgres]'`. The stack in `deploy/` sets the
address for you, to its `mandately` database. On its server, `mand up` writes that address into
`~/.config/mandately/env` too, so every `mand` there keeps one ledger, the stack's. The address is never printed with
its password:

```text title="Output"
Watching 1 board and 2 repositories. Recording, changing nothing. The ledger is postgresql://mandately:[redacted:url-password]@postgres:5432/mandately?sslmode=disable.
```

`mand ledger` says where the ledger is and how much it holds. It exits with 1 while there is no ledger to read.

Mandately never migrates a Postgres ledger when it opens it, because other processes may share the database. An
older one is refused with a message that says how to upgrade it. Back up the database, stop everything that writes
to it, then run `mand upgrade --apply` with the address set. It migrates the ledger one step at a time, as it does a
SQLite ledger, then says what the ledger holds and whether its chain holds. When the address comes from your tokens
file (`~/.config/mandately/env`, which `mand up` writes on the stack's server), add `--postgres`: that is the ledger
every `mand` on the machine reads, so a migration of it is said on purpose.

### Move a ledger into Postgres

When the address is set, the Postgres ledger is empty and the state folder still holds `ledger.db`, the first
`mand watch`, `mand schedule` (which runs the watch) or `mand upgrade --apply` copies the file in. It copies every row, transition, hash, cursor and mark, and
checks the copy against the file before it keeps it:

```text title="Output"
Copied the ledger in /state/ledger.db into the Postgres ledger at postgresql://mandately:[redacted:url-password]@postgres:5432/mandately?sslmode=disable: 120 rows, 480 transitions, 9 meta entries and 0 erased entries. The file stays as it was; the ledger is in Postgres from now on.
```

The counts are an example. The file stays where it was, unchanged, and nothing reads it after the copy. The copy goes
into an empty ledger only, once: a Postgres ledger that holds entries is never written over. Until the copy is made,
`mand report`, `mand headline`, `mand health` and the dashboards stop with a message that names the file, since the
empty ledger would report nothing.

## Read more

- [Security](security.md): where Mandately runs, and what it keeps where.
- [Upgrades](upgrades.md): back up first, then move the ledger and your rules to a new version.
- [Keep, export and verify](keep-export-and-verify.md): a signed copy of the ledger for an auditor.
