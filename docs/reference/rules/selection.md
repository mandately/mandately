# selection.yml

`selection.yml` says how your control plane picks what starts next, written as rows. The watch compares it with
your rules, and starts and releases work by it. The file is optional. How the rows read is on
[Who starts first](../../work-and-ships/who-starts-first.md).

## Change it in the app

Flows > Issues holds every table and value of `selection.yml`, beside the playbook the work runs.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/selection.yml.json`, when these docs are built.

<!-- settings: selection.yml -->

## The default

<!-- pack: selection.yml -->
