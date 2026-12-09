# schedule.yml

`schedule.yml` names every job Mandately runs again and again, and how often, in the machine's time. Your own
file replaces the default pack's whole. How the jobs run is on
[The schedule](../../agents-and-automation/the-schedule.md), and every job with every event row on
[Loops](../../agents-and-automation/loops.md).

## Change it in the app

Flows > Loops holds each job and the limits that say when a job is late or quiet.

Change one field there, and the app shows the one line it changes, then opens the pull request. It waits
for the owner's go, as every file in `.mandately/` does.

Settings > Files shows the whole file as it reads, with its history, and changes the keys no screen holds.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/schedule.yml.json`, when these docs are built.

<!-- settings: schedule.yml -->

## The default

<!-- pack: schedule.yml -->
