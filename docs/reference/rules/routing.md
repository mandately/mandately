# routing.yml

`routing.yml` says which agent takes each item, by its role, kind of work, lane and repository, and the seat
each agent's runs use. The file is optional. How the routes read is on
[How rules work](../../workspace-management/how-rules-work.md#routing), and the seats on
[Seats](../../agents-and-automation/seats.md).

## Change it in the app

Agents > Roles holds the routes, the lanes, the seats and the lending of a seat.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/routing.yml.json`, when these docs are built.

<!-- settings: routing.yml -->

## The default

The default pack has no `routing.yml`. Without one, an item goes to the agent of the role its plan names.
