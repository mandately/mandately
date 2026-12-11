# people.yml

`people.yml` says who is accountable, who else holds each right, and which accounts are agents. Every verdict
reads it. How each right works, with an example, is on [People and rights](../../workspace-management/people-and-rights.md).

## Change it in the app

Settings > Company > People and rights holds every setting of `people.yml`.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/people.yml.json`, when these docs are built.

<!-- settings: people.yml -->

Under `roles`, each right names who holds it. `release` is who may start work that needs a release, `go` who may
let a held change merge, and `ship` who may ship. `session` is whose own sessions land their work without a go. The
other rights you may name are on [People and rights](../../workspace-management/people-and-rights.md#roles).

Under `ask_to`, each right names the one person its asks go to. The ask is theirs alone: it is on their Inbox and
Needs you, and its reminders name them. Anyone who holds its right may still answer it, the owner too. Read
[`ask_to`](../../workspace-management/people-and-rights.md#ask-to).

## The default

<!-- pack: people.yml -->
