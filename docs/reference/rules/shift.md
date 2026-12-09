# shift.yml

`shift.yml` says which kinds of work start first while something agreed beforehand is wrong, and when that ends.
The file is optional. How a shift is raised and ended is on [The shift](../../work-and-ships/the-shift.md).

## Change it in the app

Flows > Incidents holds the services you measure, the triggers that raise a shift and what starts first.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/shift.yml.json`, when these docs are built.

<!-- settings: shift.yml -->

## The default

<!-- pack: shift.yml -->
