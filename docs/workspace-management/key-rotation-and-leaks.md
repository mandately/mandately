# Key rotation and leaks

`keys.yml` `keys` names each key your team holds, by its name only, and the day each is due to be rotated: its own
`due`, or `rotated` and `every`. When that day comes, you are asked once, on the state `lifecycle.yml` `rotation` gives
it. The leak check reads the files `scan` lists for a credential your agents left behind. Every setting of the file is on
[Zones and keys](../agents-and-automation/zones-and-keys.md#the-keys-your-team-holds).

<!-- figure: record-keys | Record, Keys: each key by name, its state and its due day, and the last leak check. -->

## When a key is due

From its due day, the watch files an issue for the key and asks the owner on it, once for that due day. The ask
offers two replies:

- Rotate it, then change its line in `keys.yml` by pull request. Once it merges, the key's next due day applies and
  the ask closes.
- `go`: the key stays in use as it is, and the ask closes.

With no answer, the key stays in use, and nobody is asked again until its due day changes. In the watch week,
Mandately records that the key is due and asks nobody. Rotating the key itself stays with you.

To ask someone other than the owner, give the `due` state another `owner` in
[`lifecycle.yml`](../reference/rules/lifecycle.md#key-rotation).

## The leak check

```bash
mand leaks
```

It reads what was added to each file under `scan` since the last check, and names each credential it finds by its
kind and its place: the file, the line, and in a line of JSON the field. It never shows the value. It finds what the
ledger's redaction finds: keys by their shape, such as a model provider's, and passwords by their place, such as in a
database URL. A line still being written is read once it ends, or once its file has stopped growing, so a key
written across two checks is named once. Each check keeps on the ledger when it ran, how many files it read and what
it found, by kind and place, never the value.

The default schedule runs it every hour. When it finds something, it exits with 1, so the job shows as failed. Rotate
each key it names, then remove it from the file. The next check names only what is new. To read every file from its
start again, add `--again`. To read other files once, name them: `mand leaks ./run.log`.

## When a key is missing

`mand ready` names a key a service of the stack lacks by its row and the env file it is missing from, such as
`keys.yml: SENTRY_AUTH_TOKEN held_by stack:mandately: missing from connections.env`. It reads each service's file:
`connections.env` for the watch, `dashboards.env` and `grafana.env`. A key a connection reads counts only while your
rules turn that connection on. For GitHub, the App or the token is enough, so it names both rows only when both are
missing. Put the key in `~/.config/mandately/env` on the stack's server, then run `mand up` again in a checkout of your
rules.

A key the stack makes is named the same way, missing from `.env`, the stack's own settings file. For a key Postgres
holds, put back the `.env` the stack was made with. For any other, run `mand up` again: it makes a new one.
