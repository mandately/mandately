# Ships and the daily departure

A person's `ship` puts merged work in front of your users. Mandately runs the deploy as code, as the Shipper role
(`roles/shipper.md`), once someone who holds `ship` in people.yml (`roles.ship`) says the word. What it checks around
each deploy is your `ship.yml`, and once a day the schedule's `departure` job asks for the `ship` that waits. Every
deploy a word starts rides one train. Flows > Ships shows the rules they follow and changes `ship.yml` in place.

Work > Ships opens with a line of numbers: the requests that ride the next departure, how many of the trains listed
failed, and the deploys this week. A train that needs a word comes first. That is one that departed and waits for its
pass or its `ship`, a ship that failed, or a preflight that failed. Then the next departure says when it leaves and
which requests ride it. It also says what is checked before and after its deploy, and the deploys per week sit beside
it. Under them, each train is one line, grouped by the week it left, the newest week first. A line shows the train's
number, its state, where it went, its requests and when it left. Its preflight, deploy and live check are three
segments: filled once passed, outlined when it did not run, dashed when it failed. A failure is also said in words on
the line. The chevron opens the train: why it ended, each step's checks with the rule it reads, who said `ship`, its
requests and changes, its deploy run and its issue. Each card and each opened train ends with one line naming the
rules it reads. A week folds by its heading and keeps its count, and your browser remembers it.

<!-- figure: ships | Work > Ships on the watch week: the next departure, the deploys of each week and the trains by week -->

## How a ship runs

The Shipper runs once both connections write: `writes: true` for the board and for git, and a deploy workflow named for
the repository under `deploy_workflows` in the git connection. Read [Connections](../integrations/github.md#its-settings).

1. A person who holds `ship` says it on a request: `ship` alone, `ship ACME-12 ACME-14` to name requests, or `ship
   all` for every request that waits for a `ship` when it is said. Said on an ask issue, it counts for the work the ask
   is about. A `ship` from an agent, or from a person without the right, starts nothing.
2. Mandately finds the request's changes that merged before the word and have not shipped. Nothing like that: it
   replies once on the issue, and starts nothing.
3. The deploy carries every change merged in that repository since its last successful deploy, and their requests.
   That deploy may come before Mandately started watching: the watch's first pass records each environment's last
   successful deploy from your git provider, up to 30 days back, so the first `ship` never carries your whole history.
   A change belongs to the issue it names, as the [merge check](../reviews/how-a-change-merges.md#which-issue-a-change-is-for) reads
   it. An issue key only in its description counts for nothing
   here, as at the merge check: anyone can write one there. Such a change, or one that names no issue, is its own
   request in your default class, named by its ref: `ship acme/api#7`.
4. Every request the word's deploys carry rides one train. The train is a `ship` row on the [ledger](../reference/ledger-kinds.md)
   that names its requests, who said `ship` and where, and how each repository went: `shipped`, `failed` or
   `stopped`. Your deploy is your main branch, so a request on it cannot step off the train.
5. Each request whose class needs a person's `ship` must have one, given after its changes merged. Read
   [Ship on a person's word](../reference/rules/classes.md#ship-on-a-person-s-word). Otherwise nothing starts, the train stops
   there, and one person who holds that right gets one ask that names the requests that wait. It is an ask like any
   other, on its own ask issue, assigned to them. Its reply is `ship all`, which ships what waits when it is said, so
   the ask stands while the range moves: a deploy that changes what runs, or a change that is code merging, posts
   nothing new. With `asks_again: departure` in `ship.yml` it closes instead, and the daily ask names what waits.
   With none waiting, it closes, and one line on the issue says a `ship` deploys without further words. Mandately
   never starts a deploy for an ask on its own: only a person's next `ship` does. A request on `hold` is left out of
   `ship all`, so while the train carries one, the ask names it and its hold: who said it, where and when. It also
   offers `release` with that request's key, which lifts the hold and leaves the ask open for the `ship all` that
   follows.
6. With a `ship.yml`, each data plane the deploy carries gets the word it needs, and the preflight runs. Read
   [The ship path](#the-ship-path). A plane that waits stops the train and asks its holders once.
   Their `go` starts the deploy on the next pass, and a `hold` ends the train there. A plane whose row says
   `word: go` waits for its own `go`: the `ship` that started the train does not pass it. A red preflight fails the
   train, and the people who hold `ship` are asked. When a person answered that ask and the new train fails the same
   way, the new ask opens with "Asked again:", their answer and its time. With a `candidate` row, the commit is checked on a test box
   first: the word stands, and the deploy starts on the box's pass. With `in_flight: wait`, the deploy waits while
   another run of the same workflow is in flight. With `preflight.runs`, your own machine runs each command first,
   as your schedule's `mand preflight` job, and the deploy starts once it passed. Read
   [Runs before a deploy](#runs-before-a-deploy).
7. Then Mandately starts your deploy workflow on your main branch, once per word. It starts it only while your main
   branch is at the newest merge Mandately has read, so every change in the deploy was weighed in step 3. A merge it
   has not read yet, such as one made in the same pass, makes the deploy wait for the next pass. The workflow holds
   the deploy's credentials, so no agent and no Mandately file does. With several workflows for one repository, the
   paths the changes touch choose which start, each with its own inputs. A workflow with `after` starts only once
   the workflow it names has shipped, at that one's commit. Read
   [Several deploy workflows](../integrations/github.md#several-deploy-workflows).
8. The deploy that comes back is one more `ship` row. It names the requests and changes it carried, who said `ship`
   and when, the commit and how it ended. A success runs your smoke checks: each URL must answer, and each check
   workflow must end in `success`. With `deploy.steps`, the deploy's run must also show each job and step your rows
   name, once it has ended. The train has shipped once they pass, and its row keeps each check with how it ended. A
   deploy your `deploy.nothing` says rolls nothing, such as one started with `services: none`, reads only the rows and
   smoke checks for it: those whose `when` names `nothing`, and those without `when`. Read
   [A deploy that rolls nothing](#a-deploy-that-rolls-nothing).

The deploy comes back as your git connection's `deploys` reads one: a GitHub deployment to one of your `environments`,
which a workflow job with `environment: production` makes, or with `deploys: workflow`, the deploy workflow's run.
Mandately links a deploy to the word that started it by its commit, so a deploy at another commit, such as one started
by hand, stays unlinked. With several workflows for one repository, it also matches the `environment` each one names.

With one workflow, a successful deploy ships every change that merged by the time the commit it built merged, or, when
Mandately did not see that commit merge, before the first deploy of it began. So a rollback, or a deploy of an older
commit, ships nothing that commit does not hold: those changes wait for your next `ship` again, and a `ship` said before
that deploy no longer counts for them. With several workflows, each ships on its own. A change has shipped once every
workflow its paths choose has a successful deploy whose commit holds it. So when the app's deploy fails and the web's
succeeds, your next `ship` carries the app's changes again and starts only the app's workflow.

One `ship` starts a deploy once. When Mandately stops while starting it, or GitHub gives no answer or a server error,
the deploy may have started: the next pass records that, and starts nothing. Say `ship` again if no deploy comes. When
GitHub turns the request away, or Mandately could not read your main branch first, nothing started, and the next pass
tries again.

## The daily ask

Merged work that waits for a `ship` does not wait for someone to remember it. Once a day, at 18:30 by default, the
schedule's `departure` job runs `mand departure`. It finds each request that merged and has not shipped, whose class
needs a `ship`, in each repository your git connection deploys. A request with a `ship` since its last change merged,
or on `hold`, is left out.

When one waits, one person who holds `ship` gets one ask about your
[control issue](../reference/words-and-levers.md#the-control-issue), on its own ask issue and assigned to them, as any ask. It
names the requests, and the reply is `ship all`: it ships every request that waits when it is said, also those merged
since the ask. Said on the ask issue or on the control issue, it is a `ship` like any other, and starts the deploy.
`ship` with keys, such as `ship ACME-12 ACME-14`, ships only those. The ask offers no `hold`, because on the control
issue that word stops agents getting new work. When nothing waits, nobody is asked.

Every ask for a `ship`, this one, a train's, a deploy's own and the one asked again after a `repin`, says what the
`ship` deploys, and the time the ledger was read for it:

- the train: each request, its class and title, and its merged changes;
- the looks: for each change whose check is `visual`, each reply to its look, who gave it, and whether a person or
  their [deputy](../workspace-management/people-and-rights.md#deputy) did; a look still open, or none yet, says so;
- each change to a path that always needs the owner's go, such as your infrastructure, and each change to a workflow,
  with its paths;
- the escapes so far: the merged changes that came back in the last 30 days, reverted or their issue reopened, and each
  deputy set back after one in those days, or still set back. A deputy whose row in people.yml changed since acts
  again, and the line says so.

The Inbox shows the same lines above the ask's replies, worked out again each time it reads the ask, since `ship all`
deploys what waits when it is said. An ask kept on the page and posted later carries them as the ledger reads then.

Work whose class ships `alone` needs no `ship`, but it reaches users only when a deploy carries it, and only a `ship`
starts one. So the job names such work when it changes code and has not shipped: in its ask when one is posted, and
on the control issue's record when none is. With `alone_wait_h` in `ship.yml`, `mand health` and Overview name it once
it has waited that many hours. A `ship` naming it, or `ship all`, starts its deploy.

With the train tables in `selection.yml`, the job first files each deploy's train as an issue of its own, in the
project your `train_file` rows name, and the ask goes on the issue your `train_ask` rows name instead, assigned to one
person. Your control issue gets no ask. Read [The train's issue](#the-train-s-issue). Unlike a control plane that hands each member to its train,
Mandately unassigns nobody: a request's assignee is whoever built it. For each change whose check is `visual`, the
train's issue names who said `ok` to its look, and carries the frames they looked at. With
[`look_paths`](../reviews/the-owners-paths.md#look-paths) set, that is each such change that touches one of those paths,
and each change of an item whose own `check` metadata says `visual`.

With `pin: true` and a `candidate` row in `ship.yml`, the job fixes the commit each repository ships and checks its
release candidates there first. It asks for no deploy's `ship` until that deploy's own check passed, and says why
meanwhile, on the control issue's row and on Overview. Then the watch posts the ask. A `ship` said before that still
counts, and the deploy follows the pass. A check that fails asks nobody: the role the row's `wake` names is woken on
the issue, and that deploy waits for a fix and a `repin`, or the next day's job. Each deploy waits only on its own
check, whatever the others are doing: once its check passed, it is asked about on an ask of its own, and that `ship`
starts it alone. The others keep waiting, still running or failed, and are asked about once their own check passes.
When every check passed together, one ask covers them all. A deploy that goes after another waits with it while that
one's check has not passed, or until that one has shipped. If that one's deploy fails or is cancelled after its
`ship`, the waiting deploy's row says so and names that deploy's issue, and `mand health` names it too. It goes once
that one ships: after a fix there, a `repin` on the waiting deploy's issue asks again, or the next day's job does.
From then on a `ship` on a deploy's own issue starts that deploy, never one still waiting for its check, and a `ship` that answers the ask about a failed preflight starts that deploy again. Read [The release candidate](#the-release-candidate).

While the ask is open and anything waits, the next day's job asks nothing more, even when what waits has changed. When
nothing waits any more, the open ask closes and no new one comes. The job asks only
with the board's `asks` and `shipping` writes on, and posts nothing in the watch week. To ask at another time, change
the job in your [schedule](../agents-and-automation/the-schedule.md#the-jobs). `mand defaults` reads how often your work merges and
proposes the job's `every`: read [Numbers from your ledger](../agents-and-automation/the-schedule.md#numbers-from-your-ledger).


## The ship path

`ship.yml` says what Mandately checks around each deploy a person's `ship` starts. The file is optional. Without one, a
deploy waits for no plane, runs no preflight or smoke check, and has no deadline. Read [How a ship runs](#how-a-ship-runs).
`format` is the layout the file is written in, and `mand upgrade` moves it on.

```yaml title=".mandately/ship.yml"
planes:
  migrations:
    paths: ["migrations/*"]
    unless: ["migrations/README.md"]
    needs: owner
    word: go
    rollback: never
    note: "Check that last night's backup verified."
    deploy: deploy.yml
  images: {paths: [Dockerfile, "docker/*"]}
  mobile: {paths: ["app/ios/*", "app/android/*"], needs: ship}
preflight:
  checks: required
  in_flight: wait
  wait_min: 120
  runs:
    - {name: smoke, run: "bash scripts/smoke.sh", limit_s: 1500, wait_min: 40, usd: 0.25, when: [rolled]}
deploy:
  within_min: 45
  recommend: rollforward
  nothing: {input: services, is: none}
  steps:
    - {job: deploy, step: Roll back, is: [skipped, absent], miss: not live}
    - {job: deploy, step: Roll out, is: success, miss: not live, when: [rolled]}
    - {job: deploy, step: Roll out, is: [skipped, absent], when: [nothing]}
    - {job: alerts, is: [success, skipped, absent], miss: owed}
  owed: {every_min: 60, tries: 6, within_min: 120}
smoke:
  - {url: "https://api.example.com/health", status: 200, json: {git_sha: "{sha}"}, tries: 3,
     when: [repo_acme/api, rolled]}
  - {workflow: live-check.yml, when: [repo_acme/api, deploy_deploy.yml]}
never_deploys:
  match: ['^(docs/|tests/|tools/)', '\.md$']
  unless: ['^docs/api/']
```

| setting | what it says |
|---|---|
| `planes` | the data planes your deploys carry, such as images, migrations, configuration, media or a mobile build. A change is on a plane when one of its `paths` matches and none of its `unless` does. Once you name planes, a change counts as code for the `ship` ask only when it is on one, so name a plane for everything a deploy ships. |
| `needs` | whose word a plane's changes wait for: `alone`, `owner`, or a right from people.yml. The word is a `go` or a `ship`, given after the plane's last change merged. The default is `alone`. |
| `word` | `go`: only a `go` gives the plane its word. The `ship` that started the train does not, so the plane's holder confirms it on its own. Without it, a `go` or a `ship` does. |
| `note` | one sentence the plane's ask adds, such as what to check before the `go`. |
| `deploy` | for a repository with several deploy workflows: the one that carries the plane, such as `deploy.yml`. A change is then on the plane only while that workflow still owes it. So a migration your API's deploy shipped yesterday asks for nothing again while your app's deploy still owes the same change. Without it, the plane is every workflow's. |
| `rollback` | `never`: a deploy that carried the plane is never rolled back, such as one with a database migration. After a failure the ask offers `rollforward` and `hold`, and says why. A `rollback` said anyway rolls nothing back. |
| `preflight` | what must hold before the deploy starts. `checks: required` means the checks your main branch requires are green at the commit. The default is `none`. `in_flight: wait` starts no deploy while a run of the same deploy workflow is in flight, and reads again on each pass. `wait_min` is how many minutes it waits before it stops and asks. Without `wait_min` it waits until the run ends. `runs` are commands your own machine runs before the deploy starts: read [Runs before a deploy](#runs-before-a-deploy). |
| `candidate` | the deploys whose commit is checked on a test box before they start: read [The release candidate](#the-release-candidate). The default is none. |
| `deploy` | `within_min`: how many minutes a deploy has to come back before Mandately asks, and how long what it checks afterwards has to end. `conclusions`: which of the git connection's words end a deploy for real, by default `success`, `failure` and `error`. `recommend`: the reply an ask recommends after a failed deploy, `rollback` (the default) or `rollforward`. |
| `steps` | what the deploy's run must show once it has ended: read [The deploy's run](#the-deploy-s-run). |
| `owed` | how an owed job is run again: every `every_min` minutes, up to `tries` times. A run again that has not ended after `within_min` minutes counts as a try. |
| `nothing` | the deploy input whose value says a deploy rolls nothing on purpose, such as `{input: services, is: none}` for a range that only changes what a later job installs. `repo` and `deploy` keep it to one repository, or to one deploy workflow. Read [A deploy that rolls nothing](#a-deploy-that-rolls-nothing). The default is none. |
| `never_deploys` | the paths no deploy ships, such as docs, tests and tooling. `match` and `unless` are lists of regular expressions, each searched in a path. A change whose every path matches one of `match` and none of `unless` is not code: it never asks again for a `ship` on its own. A change whose paths Mandately did not see is code. The default is none. |
| `pin` | `true`: the daily ask fixes the commit a `ship` deploys. Read [The pin](#the-pin). The default is `false`: each pass deploys the newest merge. |
| `alone_wait_h` | how many hours merged code whose class ships `alone` may wait for a deploy before `mand health` and Overview name it, such as `48`. Such work needs no `ship`, but rides only a deploy a `ship` starts. The [daily ask](#the-daily-ask) names it either way. The default is none: Health says nothing. |
| `train` | `kinds`: the word a train's own issue calls each deploy workflow by in its title, such as `{deploy.yml: web}`. Without one, the workflow file's name. Whether a train has an issue at all is your `selection.yml` train tables: read [The train's issue](#the-train-s-issue). |
| `asks_again` | what becomes of an open ask for a `ship` whose range moved (a deploy came back, or code merged). `change`, the default: it stands, since its reply, `ship all`, ships what waits when it is answered. `departure`: it closes, and the daily `departure` job's ask names what waits, as a release train's members never ask on their own. |
| `smoke` | checks run once a deploy succeeds: each `url` must answer its `status`, by default 200, and each `workflow` starts on your main branch and must end in `success`. With `json`, the answer must be a JSON object that holds each value, and `{sha}` there is the deployed commit: `json: {git_sha: "{sha}"}` proves the commit is live. `tries` is how many tries a URL gets, one on each pass, by default 1. `timeout` is how many seconds it waits for an answer, by default 10. `when` runs it only after the deploys whose facts it names: read [Which deploys read a row](#which-deploys-read-a-row). A check that fails, or a check workflow still running after `within_min`, fails the train and asks whether to roll back. |

Mandately keeps each merge's and each push's paths when it records it, with the Shipper on or off. A change whose
paths the git connection did not report has none on record: it counts as on every plane, so each plane asks for its
word. A plane's ask offers `go` with the issues whose changes are on it. A push to main that names no issue is
carried by the `go` said on the issue the ask is on. If the file has a mistake, Mandately names the file and the key.

### Runs before a deploy

Some checks before a deploy need what only your own machine has, such as your staging stack or your cloud sign-in: a
smoke test refreshed when it has gone stale, say. A `preflight.runs` row names one. Mandately does not run it where
the watch runs. It asks for it on the ledger, and a job of your [schedule](../agents-and-automation/the-schedule.md#the-jobs) on your machine, `run: mand
preflight` every minute, runs the command in your rules' checkout and writes the answer back.

| key | what it is |
|---|---|
| `name` | the run's name: lower case letters, digits and hyphens, like `smoke` |
| `run` | the command, as a schedule job's `run`: no shell syntax, so a command that needs it runs a script. It gets `MANDATELY_REPO`, `MANDATELY_SHA` (the commit the deploy ships) and `MANDATELY_WORKFLOW` |
| `limit_s` | the seconds the command may run. Past them it is stopped, and the run has failed |
| `wait_min` | how many minutes the deploy waits for the answer before its place stops and the people who hold `ship` are asked |
| `usd` | optional: what one run costs, in US dollars. The train's row shows it while the deploy waits |
| `when` | optional: the deploys that ask for the run, by their facts: read [Which deploys read a row](#which-deploys-read-a-row) |

Mandately asks right before it would start the deploy, once nothing is in flight, and once for each `ship`: never a
second run for the same word. An exit of 0 passes, and its last line is kept on the train's row. Any other exit fails
the deploy, and the people who hold `ship` get one ask with the command's last lines. A run that was started and never
finished, because the machine stopped, is not run again. It counts as a failure.

### The pin

With `pin: true`, the [daily ask](#the-daily-ask) fixes each repository's commit when it asks: the
newest merge then. A `ship` that answers it, or is said while it stands, deploys exactly that commit, and its release
candidate is checked at exactly that commit. A `ship` with no daily ask standing fixes the newest merge it was said
after. What merges later rides the next ship: it is not carried, and nobody is asked a `ship` for it now. The deploy
starts the pinned commit through your deploy workflow's `sha` input (an input whose value holds `{sha}`), even when your
main branch has moved on. A workflow without one builds only the branch's head, so once main moves past the pin its
deploy stops, and the people who hold `ship` are asked for a `repin`.

`repin` is a person's word, from someone who holds `ship`, said on the issue the `ship` was said on (or on its ask
issue) while that `ship` waits. It may name the train's issue instead, wherever it is said: `repin WX-12`. On the own
issue of an ask that offers it, `repin` is for the train the ask is about. That is the train its `repin` reply names,
else the one its question names. Main as it is now becomes the pin of each repository none of whose deploys has started.
The `ship` said before it no longer counts there, its open asks close as moved, the release candidate is checked at the
new pin, and the `ship` is asked again: "again, re-pinned (who at HH:MM UTC): it ships the new commit now". With a
`candidate` row, that ask waits for the new pin's pass, as the daily ask does. Said on the control issue while the
daily ask waits for its pass, `repin` moves the daily ask's commit the same way. Once a deploy of the repository has
started, `repin` changes nothing there and one line says so: a fix rides the next ship.

A change reverted before it shipped leaves the train together with the revert that undid it. Neither one's code is on
main, so no deploy carries either. The train's issue lists the change under Reverted, and one note there names the
revert. A revert of a change that already shipped stays on the train, since it undoes what runs.

Mandately learns of a revert when the revert merges, from the line in it that names what it undoes. Once per
repository, the watch also reads back the reverts of the 30 days before its window. It records each one whose change
the ledger holds and has not yet recorded as reverted. A revert merged before your connection could read its form then
still counts. A reverted change keeps the time it merged, so a pin from before the revert still holds it.

A pinned commit can still hold a change that main reverted after the pin. A deploy's inputs can also fail to read at
the pin. Either way a `ship` would deploy what main no longer carries, or stop before its deploy starts. So the ask on
the train's issue offers `repin` and `hold`, never `ship all`, and recommends `repin`. With no answer, the next daily
ask pins main and asks again. The watch reads each open daily ask again on every pass. A `ship all` ask whose train is
now in this state closes, and the `repin` is asked in its place.

Said on that train's issue, `repin` pins main as it is now, and the ask for a `ship` follows the release candidate's
pass there. A train left with nothing that waits for a `ship` ends: its ask closes with why, and its issue gets one
line, then closes as your `train_close` rows say (`nothing_left`). Work of a class that ships `alone` only rides along,
so it keeps no train.

### The release candidate

A `candidate` row has the commit a deploy is about to ship checked on a [test box](test-boxes.md) first. It needs
a `cloud:` section in connections.yml.

```yaml title=".mandately/ship.yml"
candidate:
  - {when: [deploy_app.yml], verify: "bash tools/app-suite.sh", timeout: 3600, wait_min: 120}
  - {wait_min: 120}
```

| key | what it is |
|---|---|
| `when` | optional: the deploys the row is for, by `repo_` and `deploy_` facts: read [Which deploys read a row](#which-deploys-read-a-row). `rolled` and `nothing` are read only later, so a row never names them. The first row whose facts hold for a deploy decides |
| `requests` | `true` runs the checks of the requests the deploy carries: each request's own part (its `fixture` and `verify`), the parts its `verify_with` names, and its `shots`. A page is framed once: an entry whose pages an earlier one frames already, such as `/a@390` after `/a @ 390`, is left out. A part runs once: parts with the same name, or the same `fixture` and `verify`, run as one, timed by the largest of their seconds. `false` leaves them out. `true` unless you say otherwise |
| `verify` | optional: the deploy's own check, such as an end-to-end suite. It runs last, so a failure there says the requests' checks passed |
| `timeout` | optional: the seconds the row's own `verify` may run, up to 3,600; 1,500 without it. The parts run one after another, so the whole check may run the sum of their seconds: each part's `verify_timeout` and this, up to 10,800 (3 hours) |
| `wait_min` | how many minutes a `ship` waits for the verdict before its place stops and the people who hold `ship` are asked. Every row needs it. A whole check that may run past 3,600 seconds adds those minutes to the wait. A box that cannot be readied after 3 tries stops the place sooner |
| `wake` | optional, with `pin: true`: the role whose agent is woken when the check fails, such as `Conductor`, from your [roles](../agents-and-automation/roles/index.md). Without it, nobody is woken: the verdict and the train's row say what failed |
| `stall_min` | optional, with `wake`: a run of the check with no verdict this many minutes past its start and the whole check's seconds wakes that role too, once for that run. A re-run counts from when a box starts it, or from when it became due while no box has. It needs `wake` |

When a person says `ship`, the word stands while the box checks the commit, and the deploy starts on the pass. The
verdict goes on the train's issue, which is the issue the word was said on, or the ask issue of the daily ask when the
word was said there, or with the train tables the train's own issue, and the train's row keeps the check with its
result. A deploy whose row leaves nothing to run starts as it did.

What a FAIL does depends on `pin`. Without it, a FAIL stops that deploy and asks the people who hold `ship`: land a
fix, or give `recheck` a new value on a request it carries, then say `ship` again. With `pin: true`, a FAIL asks
nobody and ends nothing. The deploy's place on the train stays open, reading "Waiting for the release candidate: it
FAILED at the commit, and the Conductor has it", and the role `wake` names is woken once on the train's issue, with
the verdict's lines: the check and how it ended, the last lines of its output, which name what failed, the commit and
the box. It is asked to fix what failed and land it, then ask for a `repin`, or to send the change that broke it back.
The word stands for the deploys that have not started. A deploy that goes after another waits while that one waits.
With the default pack's `repin` row, a fix filed with the metadata `fixes_main` naming the repository asks for that
`repin` itself: once it merges, the people who hold `ship` are asked for it on the train's issue, once. Read
[Each train's record](#each-train-s-record).

A pinned train that waits on a failed check ends in one of three ways, each with one line:

- a person's `hold` on the train's issue, unless that is your control issue, where `hold` stops agents getting new
  work and ends no train;
- a `repin`, which checks main again, and whose ask follows the pass there;
- the next daily ask, when it fixes a new commit: "Superseded by the departure of (when), which ships (the commit)".

Nothing else ends it.

A check that failed only for a reason your `cloud.reruns` rows name runs again at its time, with no verdict before it.
It runs while its train waits, also when the deploy it goes after waits on a failed check. When the train no longer
waits for it, the re-run is dropped, one line on the train's issue says so, and its box goes once it has sat idle.

A deploy that starts after another is checked at the commit it starts at, which is the commit the first one shipped.

A pass counts for a later commit while the deploy carries the same changes: when only other deploys' changes merged
since, or paths `never_deploys` names, the verdict carries over with a line saying so. A change of its own that merges
later is checked again. To check every commit, set `carry: false` in the `cloud:` section.

The [daily ask](#the-daily-ask) asks for the check as it posts, at the commit a `ship` would start
at then. The verdict is on that issue before the word comes, and a `ship` starts at once where it still counts. With
`pin: true`, the daily ask fixes its commit and asks for no deploy's `ship` until that deploy's own check there
passed: it says why it waits on the control issue's row and on Overview, such as "Not asking for a `ship` yet: waiting
for the release candidate check of acme/api at 1a2b3c4". A `ship` said before the pass still counts, and the deploy
follows the pass. A failed check wakes the role `wake` names, and its deploy waits for a fix and a `repin`, or the next
daily ask. Each deploy waits only on its own check, whatever the others are doing: once its check passed, it gets an
ask of its own, whose `ship` starts it alone, and the rest are asked about once theirs pass, whether they were still
running or failed. A deploy that goes after another (`after` in its workflow's entry) waits with it while that one's
check has not passed, or until that one has shipped. If that one's deploy fails or is cancelled after its `ship`, the
waiting deploy's row says so, such as "acme/api (app.yml) goes after acme/api (web.yml), whose deploy failed on
ACME-90", and `mand health` names it. After a fix there, a `repin` on the waiting deploy's issue asks again. A `ship`
on a deploy's own issue starts that deploy, never one still waiting for its check, and a `ship` that answers the ask
about a failed preflight starts that deploy again.

### The deploy's run

A deploy workflow can end green without doing its job: a roll that was skipped, a rollback that ran, a job after the
deploy that failed. `deploy.steps` names what the run must show. Mandately reads the run from your git connection once
the deploy came back, waits until the run and every job of it have ended, and then reads the rows in order.

| setting | what it says |
|---|---|
| `job` | a job of the deploy's run, by its name. |
| `step` | a step of that job, by its name. Without one, the row is about the job itself. |
| `is` | the conclusions that pass, in your git connection's words, such as `success` or `skipped`. `absent` passes a job or step the run does not hold. |
| `miss` | what a miss means. `failed`, the default: the deploy failed with its commit live, and the ask offers `rollback` and `rollforward`. `not live`: the commit is not live, because it was never rolled out or the workflow rolled it back, so the ask offers `ship` again and no rollback. `owed`: the train ships, and the job is run again as `owed` says. |
| `when` | which deploys read the row, by their facts: read [Which deploys read a row](#which-deploys-read-a-row). Without it, every deploy reads the row. |

A job's first row that misses says what the miss means for that job. So put the row that tells a rollback apart
before the row that asks for a green smoke step. The run as a whole means the worst of its jobs: `not live`, then
`failed`, then `owed`. A deploy that came back failed is read the same way, so a deploy your own workflow stopped before
the roll asks for a `ship` again, never for a rollback. A run that has not ended `within_min` minutes after the deploy
came back fails the train. A run that ended with no deploy at all, because a job before the deploy failed, fails the
train on the next pass, not at the deadline. A deploy that comes back later, from a run started again by hand, is
still linked to its train.

An owed job is one that could not do its work for a reason outside the commit, such as a service it could not reach.
The train ships, and its row says what is owed. Mandately runs the job again as `owed` says, never while another run
of the deploy workflow is in flight. When it passes, the train's row says so. When it fails for another reason, or is
still owed after the last try, the people who hold `ship` get one ask. Once a later deploy of another commit
succeeded, the job is not run again: that deploy's own run does it.

Mandately keeps each check on the train's row, under the place it was made for: each plane and whose word it had, the
preflight, the deploy's conclusion, each job and step of the run, each smoke check, each with how it ended. Where a
repository has several deploy workflows, each one's place lists only the planes of the changes it carries.

### A deploy that rolls nothing

Some ranges change nothing a deploy rolls out, such as alert rules and dashboards that a later job of the deploy
workflow installs. Your workflow can take an input for that, such as `services: none`: it builds and rolls nothing, its
own smoke steps are skipped, and your health endpoint still shows the commit that ran before. Read as a roll, such a run
looks like a roll that was skipped.

With `deploy.nothing`, Mandately reads the input values your git connection sent with the deploy. A deploy whose input
has that value rolls nothing. Mandately keeps only that fact, never an input's value. For that deploy the fact
`nothing` holds and `rolled` does not, so it reads the `deploy.steps` rows, `smoke` checks and `preflight.runs` rows
whose `when` names `nothing`, and those without `when`, and leaves out those naming `rolled`. So a row can say the roll
did not run, and that the later job did. Every other deploy reads the rows naming `rolled` and those without `when`, as
before. When it ships, the train's row says the deploy rolled nothing, as its input said.

### Which deploys read a row

A `deploy.steps` row, a `smoke` check, a `preflight.runs` row and a `candidate` row each say under `when` which deploys
read them: a list of facts that must all hold, each read the way the [selection rows](who-starts-first.md) read theirs.
Without `when`, every deploy reads the row.

| fact | holds for a deploy that |
|---|---|
| `rolled` | rolls something: every deploy without `deploy.nothing`, and one whose input says it rolls something |
| `nothing` | rolls nothing on purpose, as its input says: read [A deploy that rolls nothing](#a-deploy-that-rolls-nothing) |
| `repo_` and a repository | is of that repository, such as `repo_acme/api` |
| `deploy_` and a deploy workflow | runs that deploy workflow, such as `deploy_deploy.yml` |

Put `not` before a fact for the deploys it does not hold for, such as `not deploy_app.yml`. A row's `repo` and `deploy`
keys are the short way to write `repo_` and `deploy_`: `{repo: acme/api, when: [rolled]}` reads as `when:
[repo_acme/api, rolled]`. Rules from before this list say `when: rolled` in one word, which reads as `[rolled]`, and
`mand upgrade --apply` writes it as the list. A `preflight.runs` row is first read before Mandately knows whether the
deploy rolls nothing: whether it does is read only when a row of the deploy's repository and workflow could need it.

### The train's issue

A train can be a board issue of its own, where its `ship` is asked, its notes go and its proof closes it. Four tables
in your `selection.yml` decide each step, as rows read the same way as the [selection rows](who-starts-first.md): the
first row whose facts hold decides, and the last row catches all. They are Mandately's own tables, so your
`selection.yml` may hold them alone, without a control plane's. They come together, all four or none. Without them,
a train has no issue, and the `ship` ask goes on your control issue's sub-issue, as before.

```yaml title=".mandately/selection.yml"
train_file:
  - {when: [board_files, has_work], then: Operations, why: "trains are filed in Operations"}
  - {when: [], then: control, why: "no board to file on"}
train_reuse:
  - {when: [by_word], then: reuse, why: "a stopped train's issue takes its next ship"}
  - {when: [same_departure], then: reuse, why: "one issue per departure"}
  - {when: [same_commit], then: reuse, why: "the same commit is the same train"}
  - {when: [], then: supersede, why: "the next train takes its place"}
train_ask:
  - {when: [goes_after], then: follows, why: "it ships on the first train's ship"}
  - {when: [], then: ask, why: "a train asks"}
train_close:
  - {when: [shipped], then: close, why: "closed with its proof"}
  - {when: [superseded], then: close, why: "the next train took its place"}
  - {when: [held], then: close, why: "a person said hold"}
  - {when: [nothing_left], then: close, why: "nothing is left to ship"}
  - {when: [shipped_elsewhere], then: close, why: "another deploy shipped it"}
  - {when: [], then: open, why: "failed, stopped or waiting"}
```

| table | what its rows say | its facts |
|---|---|---|
| `train_file` | where a deploy's train issue is filed when its train forms: a board project's name, or `control`, for no issue of its own. A project the board does not know files nothing, and one line in the watch's output says why | `board_files`: your board files ask issues. `has_work`: the deploy has work at the train's commit |
| `train_reuse` | what becomes of the deploy's open train issue when its train forms again: `reuse` takes it, `supersede` files a new one and gives the old one one line naming it, `new` files a new one and leaves the old one as it is | `by_word`: a `ship` forms the train, not the daily ask. `same_departure`: the open issue is this daily ask's. `same_commit`: it is at the same commit |
| `train_ask` | whether the deploy's issue carries the `ship` ask (`ask`), or names the issue that does and carries none (`follows`) | `goes_after`: the deploy starts after another deploy of the train |
| `train_close` | whether the issue closes (`close`) or stays open (`open`) when its deploy moves or its train ends | `shipped`, `superseded`, `held` (a person's `hold`), `nothing_left` (nothing waits at its commit any more), `shipped_elsewhere` (another deploy shipped its changes), `failed`, `stopped`, `waiting` |

The daily ask files one issue for each deploy that has work at the commit it fixes: a repository, or each deploy
workflow of one. A `ship` with no daily ask standing files them itself, so the deploy's proof has a home. Each is
titled `Train <day> <kind>: <keys>`, by the requests that board it, with the `kind` your `ship.yml` `train.kinds` names.
A change with no issue is counted in words, never named, since a word said on an ask issue counts for the changes its
title names. It has no parent, and it is marked as an ask issue, so it is never taken for work. Mandately finds it
again on its ledger, never by a search of the board.

Its description is always in the same form: the range (the last shipped commit to the train's, and how many changes
merged since), what the deploy would be sent, as your git connection's inputs read them, its release candidate's check
and verdict, and every change at its commit, one line each. A change's line has its issue, title and class, its review
and box verdicts as your ledger keeps them ("none on record" where it keeps none), its look when its check is `visual`,
and whether its request boards the train or rides along, and why. Under Reverted, one line names each change a revert
undid, as [The pin](#the-pin) says. Who boards is your `train_board` rows. A request they
skip still deploys, since its commit is in the train's, and is listed as riding along. Two more tables, `train_departs`
and `train_wait`, are read and checked, and decide nothing: the schedule says when a train leaves, and every ship task
waits for its train. Each request that boards gets metadata `train` and one note: "Boarded the web train ACME-90: it
asks and ships for this request." Mandately unassigns nobody: a request's assignee is whoever built it. The description
is written again when it changes, after a `repin` or a new verdict, say.

A change whose check is `visual` was looked at before it merged. Its line says who said `ok` to its `ASK (test)`, on
which issue and when, or "none on record" until someone has. The check is the `check:` line of its issue's consent,
else of its request's. With [`look_paths`](../reviews/the-owners-paths.md#look-paths) set, a change that touches none of those paths asks no
look, and its line names none, unless its item's own `check` metadata says `visual`. The frames that were looked at go on the train's issue once, under a
line naming the change. They are the images of the latest comment with images on its issue or its request before that
ask: up to 20, each under 3 MB. A frame the board cannot give is named as missing, and the list is written all the
same. So whoever says `ship` sees what was looked at without leaving the train's issue.

The `ship` ask goes on the issue `train_ask` names, assigned to the one person asked. Its first line names the train
and its members, and it counts what the `ship` deploys and points at the list above it. Your control issue gets no
`ship` ask.

`ship`, `ship all`, `repin`, `hold`, `go`, `rollback` and `rollforward` said on a train's issue are for that train. A
`ship` said on your control issue still counts, and takes the train's issues. Every note about the train goes on its
issue: the word heard, the deploy started and its run, each stop or failure with why, the release candidate's verdict
and the role woken about it, and every ask about it. Once its deploy has shipped, the last note is its proof: the
commit, the run, the checks that passed and what it carried, and each request that boarded gets one note pointing at
it. A train that ends otherwise gets one line saying which. Whether the issue then closes is `train_close`'s rows.

### Each train's record

Mandately keeps a record of each train on your ledger, beside the train's own row: what happened at each of its
deploys, what the ship path decided there, and how the train ended. A daily ask that waits for its release
candidates' pass keeps one too, from its first pass to its end. Both are rows of the kind `train`, so the
[signed export](../workspace-management/keep-export-and-verify.md#export) carries them and [`mand replay`](../workspace-management/keep-export-and-verify.md#replay) reads them.

- **Facts.** Each is recorded once: a deploy's release candidate passed, failed or has no verdict in time; the deploy
  it starts after (its workflow's `after`) shipped, failed or stopped; its deploy or its smoke check failed; a person
  said `ship` or `repin` on it.
- **Decisions.** What the ship path did at each deploy, with the facts it read there: asked, waited and on what, woke a
  role, started the deploy, re-pinned it, or ended it shipped, failed or stopped. Each is recorded when it changes,
  never on every pass.
- **Outcome.** Once the train ends: shipped, failed, stopped or re-pinned, when, by whose word, and the checks and
  deploys each place ran. A daily ask's record ends `asked` once its ask is posted, or `superseded`, `held` or
  `nothing_left`, with why.

Each fact is a fact your `lifecycle.yml` [`reactions`](../reference/rules/lifecycle.md#reactions) rows can read, named
`train_` and the fact: `train_passed`, `train_failed`, `train_stalled`, `train_after_shipped`, `train_after_failed`,
`train_after_stopped`, `train_deploy_failed`, `train_smoke_failed`, `train_repin` and `train_ship`. One more,
`train_fixed`, holds once a fix merges for a deploy whose release candidate failed: an issue whose metadata
`fixes_main` names the deploy's repository, merged after the failure, while the deploy still waits on it. A row on a
train's fact wakes a role on the train's issue, or asks the people who hold a right there:

```yaml title=".mandately/lifecycle.yml"
reactions:
  repin: {when: [train_fixed], then: ask holders of ship, why: "a fix merged: a `repin` checks main again"}
  deploy: {when: [train_deploy_failed], then: wake Conductor, why: "its deploy failed"}
```

The default pack has the first row. The second is the kind a team adds: who is asked, woken or left waiting when
something happens to a train is a row of your rules. A row a team adds reads only what happens after its first pass.

