# sensitive.yml

`sensitive.yml` names the paths that always need the owner's go, whatever the class of the work, and the keys a
change may never use alone. How the merge check reads it is on
[The owner's paths](../../reviews/the-owners-paths.md).

## Change it in the app

Settings > Company > The owner's paths and keys holds every path and key. Flows > Pull requests shows the ones
the merge check reads, beside it.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/sensitive.yml.json`, when these docs are built.

<!-- settings: sensitive.yml -->

## The default

<!-- pack: sensitive.yml -->
