# zones.yml

`zones.yml` names the places your agents run, and what each place may hold. `mand runner check` compares each
place with it. The file is optional. How to write your zones, and what the check names, is on
[Zones and keys](../../agents-and-automation/zones-and-keys.md#where-your-agents-run).

## Change it in the app

Settings > Company > Zones holds your zones.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/zones.yml.json`, when these docs are built.

<!-- settings: zones.yml -->

## The default

The default pack has no `zones.yml`. Without one, `mand runner check` has nothing to check, and a job queued
in a zone is refused.

## What the check names

What `mand runner check` names is on
[Zones and keys](../../agents-and-automation/zones-and-keys.md#what-the-check-names).

## Write it

How to write your zones is on [Zones and keys](../../agents-and-automation/zones-and-keys.md#write-your-zones).
