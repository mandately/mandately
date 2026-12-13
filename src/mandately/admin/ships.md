<!-- area: 430 Work Ships -->
<!-- counted: 40 Ships -->
<!-- count says: 20 Beside Ships, it is the trains that wait for a word: one that failed, one stopped by its preflight, one that departed and has no `ship` yet, and what waits on main for `ship`. -->
<!-- in docs/workspace-management/the-app.md: app 70 -->
## Ships

Ships, under Work, shows each train from main to your users, short by design. It reads your ledger, so it comes from
your stack, on its page or through `mand admin`, and says when it was read: "As of 10:42", with Read again. A train is
what one `ship` puts on its way: every request its deploys carry, in every repository your git connection deploys.
Each train's board issue holds its exact list, its ask and the deploy's proof, so the page links the issue and lists
only the first 6 changes, with Show all for the rest. Every row names the rule that decides it, with its file, such as
`ship.yml smoke` or `core/shipper.py shipper.train`.

From the top:

| part | what it shows | the rule |
|---|---|---|
| A train that departed | the first row, while the departure's train has no `ship` yet: "Departed 17:30, pinned at 9923319, 17 changes; its candidate is checking on mandately-0d22e6cedf, read by 19:39; the ship ask comes when it passes." Under it each repository at its pin, with its candidate's box and the time its result is read by, and Show its changes. Once every candidate passed: "Candidate passed; the ship ask is open on WX-506", with Ship all, which says `ship all` on that issue. Where the record holds no time for the departure, the line starts with when its ask was posted instead: "Asked 18:02". A candidate that failed keeps the train pinned on top, with what failed: it waits for a fix and a `repin`, a `hold`, or the next departure. Repin and Hold say those words on the train's issue. Where that issue is your control issue, Hold is left out: `hold` there stops agents getting new work and ends no wait. | `core/shipper.py` `shipper.pin` and `shipper.told`, `core/commands.py` `repin`, `ship.yml` `candidate`, `selection.yml` `train_file`, `schedule.yml` `jobs.departure.at`, `people.yml` `roles.ship` |
| A ship that failed | pinned on top: the train, the place that failed and its steps: preflight, deploy and live check, each with its result and time, and what the live check answered. Then how many changes rode, with the issue to answer on, the first 6 of them and Show all, and the replies of the ask on its issue: Roll back, Roll forward and Hold. Nothing changes until someone answers. | `ship.yml` `smoke` and `deploy`, `people.yml` `roles.ship` |
| A preflight that failed | pinned on top: "Preflight failed: migrations-check. Train 3 stopped before its deploy. Nothing was deployed.", how many changes waited on it, the first 6 of them and Show all, and the ask's replies: `ship` again, or Hold | `ship.yml` `preflight` |
| What waits on main | one line, "Next: 3 changes, departs 18:30, ask on WX-506": the changes merged and not shipped whose class waits for a person's `ship`, only in the repositories your git connection deploys (a deploy workflow in `connections.yml`), as the departure names them, the departure's next time, and the issue of its ask, which holds the exact list. While a train that departed waits above it, only what merged after that train's pin, "one ask when it departs", and no Ship all: the ask that stands is that train's. Under it its steps: the preflight, each repository's deploy workflow and the live check. Then who may say `ship`, and Ship all, which says `ship all` on the departure's ask, or on your control issue while none is open. With nothing waiting: "Nothing waits on main." | `core/shipper.py` `shipper.owed`, `schedule.yml` `jobs.departure.at`, `classes.yml` `ship`, `ship.yml` `preflight`, `connections.yml` `git.deploy_workflows`, `ship.yml` `smoke`, `people.yml` `roles.ship` |
| Trains | every train, newest first, numbered in the order the ledger holds them, one row each: "Train 4 · 53 changes · 2 requests", its state with its time (riding, waits for ship, stopped and by what: a later train took it, held, or shipped by another deploy, failed and where, shipped) and its board issue, its own where `selection.yml`'s train tables file one, else the issue its `ship` was said on. A row opens to the issue that holds its exact list, its ask and the deploy's proof, who said `ship` and when, its first 6 changes with Show all, and each place, a repository or one of its deploy workflows, with its pin, its steps, why it stands as it does, and its own issue. A live check that finds a change not live fails its step, as a failed check does. | `core/shipper.py` `shipper.train`, `lifecycle.yml` `ship.states`, `selection.yml` `train_file` |
| Deploys per week | the deploys that succeeded in each of the last 5 weeks, this one last | `core/metrics.py` `dora` |

The trains draw at once. Deploys per week reads on its own, as it takes longest, so the chart shows its shape in grey
until it lands. A change on your ledger updates the page in place, with no blank page between.

Roll back, Roll forward, `ship`, Ship all, Repin and Hold follow the pattern for a word above: kept on the ledger as you, said on the
train's issue, and recorded on the watch's next pass. A word you said shows as said at once. Only a person who holds
`ship` in `people.yml` may say `ship`, `rollback`, `rollforward` or `repin`. For anyone else the buttons are switched off, naming
who may. How a train moves is the [ship path](../work-and-ships/ships-and-the-daily-departure.md#the-ship-path).
