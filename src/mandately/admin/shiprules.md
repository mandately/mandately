<!-- area: 1140 Flows Ships -->
<!-- read again: 40 Flows · Ships -->
<!-- in docs/workspace-management/the-app.md: flows 20 -->
### Ships

Ships, under Flows, shows how merged work reaches your users, from `ship.yml`, `schedule.yml`, `classes.yml` and
`connections.yml`, and lets you change `ship.yml` in place. Work · Ships shows each train; this screen shows the rules
they follow. The path across the top is the ship path: Merged on main, the daily departure's time, a person's `ship`,
the preflight run, the deploy workflows and the live check. On your stack, it also shows how many requests wait for a
`ship` and how many trains ride now. Under the path, each of those values says where it comes from. Under it, one tab
for each stage: Departure (`/flows/ships`), A word (`?tab=word`), Before, Deploy and After, each at its own address. A
tab reads its own settings as it opens, each in its shape until it lands.

| part | what it shows | the rule |
|---|---|---|
| Planes | each plane: the paths a change rides it by, whose word its changes need before they ship (each person as a circle, or none of its own beside its class's `ship`), the workflow that deploys it with its environment, and the live checks read after it. Change on a plane's row opens its setting under the table: its paths and the paths it leaves out, whose word, whether only a `go` gives it, whether it is never rolled back, its note and its deploy workflow, picked from your git connection's. Add a plane asks for its name, then the same setting. With no planes, every change rides its repository's deploy. | `ship.yml` `planes` |
| The daily departure | its time and how often, and whose `ship` each impact class waits for, each with a link to where it is changed: the departure on Flows · Loops, a class's `ship` on Settings · Company | `schedule.yml` `jobs.departure.at`, `classes.yml` `ship`, `people.yml` `roles.ship` |
| Before and after | a setting each: whether the required checks are read, what a run already in flight does and how long the deploy waits for it, how long a deploy has, and what the ask after a failed live check recommends | `ship.yml` `preflight`, `deploy.within_min`, `deploy.recommend` |
| Where deploys run | your git connection's deploy workflows, by repository, and the environments a deployment counts in, with a link to Settings · Integrations, where they are changed | `connections.yml` `git.deploy_workflows`, `git.environments` |
| Preflight runs | each command your machine runs before a deploy, how long it may run and how long the deploy waits, with Change on its row and Add a run | `ship.yml` `preflight.runs` |
| Live checks | each check read once a deploy ends: its address and status, or its workflow, and the deploy it is read after, with Change on its row and Add a live check | `ship.yml` `smoke` |
| What is owed | how often an owed job runs again, how many times, and how long a try may take, as one setting: the three go together | `ship.yml` `deploy.owed` |
| Trains now | on your stack, the trains in each state and the requests that wait for a `ship` in the repositories your git connection deploys, with Work · Ships beside it | `lifecycle.yml` `ship.states`, `core/shipper.py` `shipper.owed` |
| Advanced | the train tables of `selection.yml`, read-only; then, each a setting, what a deploy's run must show and the release candidates (Change on a row, Add a row, Add a candidate), the words for a deploy's end, the paths no deploy ships, whether the departure pins the commit, when a `ship` ask is asked again, a deploy that rolls nothing and the word a train's issue calls each deploy workflow by; and Edit rules | each row's file |

Each value says where it comes from, with the file and the key, such as `team · ship.yml · deploy.within_min`: `team`
for your own file, `default pack` for the default pack's file where you have none. Where your file leaves a key out,
Mandately's own default names the file and the constant in its code, such as `Mandately's own default · core/policy.py ·
_ship deploy.recommend`. "Not set" means the file leaves the key out. With no `ship.yml`, a line says so: a deploy then
waits for no plane, runs no preflight or live check, and has no time limit; a change here adds the file.

Each setting is the page's one setting pattern: change it, and the page shows the one line it changes in `ship.yml`, what
it changes in words and what the check says, then Open as a pull request. The check refuses, in words, a plane with no
paths and a live check whose address is no http or https address. It also refuses any row that names a deploy workflow
your git connection lacks. Nothing opens then. A few keys are changed in Files only: a plane's name, a row's `when` (its
Repository and Deploy workflow say the common two) and the values a live check's answer must hold.
Edit rules, under Advanced, opens `ship.yml` in [Files](#files), where the whole file's form is. With no right in
`people.yml`, each setting, Change and Add is switched off, and one line at the top of the screen says why. `mand admin`
on your machine shows the same, signed in to your stack; with no stack that answers, the rules, read-only, without the
trains. How a train moves is the [ship path](../work-and-ships/ships-and-the-daily-departure.md#the-ship-path).
