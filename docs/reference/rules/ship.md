# ship.yml

`ship.yml` says what Mandately checks around a deploy that a person's `ship` starts. It names the data planes
the deploy carries, the checks before and after it, how its run must end, and the release candidate a test box
checks first. How a ship runs is on
[Ships and the daily departure](../../work-and-ships/ships-and-the-daily-departure.md#the-ship-path).

## Change it in the app

Flows > Ships holds the ship path: the planes, the checks before and after a deploy, the pin and the release
candidate.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/ship.yml.json`, when these docs are built.

<!-- settings: ship.yml -->

## The default

The default pack has no `ship.yml`. Without one, a deploy waits for no plane and runs no check.
