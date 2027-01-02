# Test boxes

A test box is a machine in your cloud where Mandately checks a change on a running copy of your product, before it
merges. Mandately does it as code, as the Minter role (`roles/minter.md`). Your connections.yml `cloud` section names
the cloud and how its boxes run, an issue's `verify` and `shots` metadata ask for a check, and people.yml `boxes` names
the boxes people keep for themselves. Agents > Runner shows the boxes that are up.

## How a box check runs

The Minter runs at the end of each pass of `mand watch`, once your rules name a cloud, Hetzner, AWS or Azure: read the
`cloud:` section on the [Connections](../integrations/cloud-for-test-boxes.md#its-settings) page. It needs writes on for the board and for the cloud.

1. You ask for a check in the issue's metadata: `verify`, `shots`, or both.
2. For each open pull request that names that issue, as the
   [merge check](../reviews/how-a-change-merges.md#which-issue-a-change-is-for) reads it, Mandately starts the change's box, or reuses
   it. The box boots on its own while the watch goes on.
3. On a later pass, it reads your compose file at the pull request's latest commit, makes the box's template from it
   and puts that commit's files on the box. Then it starts the check there, on its own.
4. On the box, the check takes the last check's services down, with their data, so each check starts clean. It runs
   `docker compose up` and waits until your services are healthy, then runs `verify` and takes the `shots`. Each step
   writes its exit code and the last of its output to a file.
5. A later pass reads those files and posts one verdict on the issue. The box stays up for the next commit, and goes
   once the pull request closes or the box sits unused.

Each pass of the watch takes seconds, because nothing waits for a box. Asks, merge checks and timeouts go out on time
while a check runs. After a restart, Mandately reads the check from the ledger and carries on: one box and one
verdict for each check.

### A repository no box readies

A box readies only the repositories that [`cloud.repos`](../integrations/cloud-for-test-boxes.md#its-settings) names: every repository
`git.repos` lists, unless you say otherwise. Name them when your box's `setup` or compose file readies one repository of
several. A pull request in another repository gets no box, whatever its issue asks. The Minter says why once on its
issue, such as "No box check for acme/docs#12: the box's setup readies only acme/api (`cloud.repos`)." Its
[merge check](../reviews/how-a-change-merges.md#what-else-holds-a-change) waits for no box check and says so. A filing is never asked
to carry the check of such a change (the `check` part of [What a filing names](who-starts-first.md#what-a-filing-names)).

### Checks a path runs

Some checks belong to the paths a change touches, not to the issue: a recorded call to a model provider, say, which any
change to the code that makes it can break. Name them in [`cloud.parts`](../integrations/cloud-for-test-boxes.md#its-settings):

```yaml title=".mandately/connections.yml"
cloud:
  parts:
    - {paths: ["api:app/*", "api:src/*"], issues: [WX-40]}
```

A pull request that touches one of those paths runs WX-40's own `fixture` and `verify` as a part of its box check, as
if its issue named WX-40 in `verify_with`. It runs only WX-40's own part, never the checks WX-40 names in its own
`verify_with`: a row names the one check a path needs. Each part runs once, whatever else names it. A pull request whose issue asks for no check gets one of these parts alone. Its
[merge check](../reviews/how-a-change-merges.md#what-else-holds-a-change) reads the same paths, less those whose content equals the base
branch's tip, and waits for that check. A filing whose scope covers those paths is never asked for those checks (the
`check` part of [What a filing names](who-starts-first.md#what-a-filing-names)). A repository no box readies gets none.

### Paths no box check reads

Some paths no check reads, such as your docs. Name them in [`cloud.unboxed`](../integrations/cloud-for-test-boxes.md#its-settings):

```yaml title=".mandately/connections.yml"
cloud:
  unboxed: ["docs/*", "*.md"]
```

A pull request that touches only these paths adds no check by its paths: no [`cloud.parts`](../integrations/cloud-for-test-boxes.md#its-settings)
row runs, and no check its issue's `verify_with` names. Its issue's own `verify`, `fixture` or `shots` still runs, and
its merge check waits for that verdict. An issue that asks none of its own gets no box check. A pull request that
touches other paths too [keeps its pass](#a-pass-carries-over-an-update) when a new commit changes only these. A filing is asked for no
other issue's check by these paths.

The entries read in order, as a `.gitignore` reads them: the last entry that matches a path decides. An entry that
starts with `!` puts back a path an earlier entry took out, so one pattern can cover every doc page and still keep the
few a check reads:

```yaml title=".mandately/connections.yml"
cloud:
  unboxed: ["*docs/*.md", "*AGENTS.md", "!api:docs/box-setup.md"]
```

Here a change to any doc page or `AGENTS.md` adds no box check by its paths, but one to `docs/box-setup.md` in `api`
still does. A
plain entry after the `!` entry takes the path out again. A `!` entry for another repository puts nothing back here.

### A check a pot pays for

A check that costs money each run, such as one that records a model provider's answers, can draw on a pot: a row of
its [`box_checks`](../reference/rules/prices.md#pots) names a pattern of its command and what a run costs. A run that a
paid step approved on its request still covers starts and counts nothing more. Otherwise, before its box starts and
before each run, the Minter counts the pot's month and the request's task with this run. Past either cap, nothing
starts, and the issue says so once a month, such as "No box check of acme/api@1a2b3c4d5e6f starts: the recordings pot
has spent USD 4.80 of its USD 5.00 cap for December 2026, and a run costs USD 0.30." Each run that starts counts
against the pot past what its request's approved steps cover.

A row that says `record: true` prices a record run, one that records what the next head replays. Its pass never merges
the change: the merge check waits for the check at the next head, and says so on the pull request, such as "Waits for
the box check at a new head: the pass at acme/api@1a2b3c4d5e6f was a record run (prices.yml
`caps.recordings.box_checks`); commit its recordings and put `verify` back, and it merges once the check passes at that
head." Half an hour on, the default `box` row wakes the role that builds to do so. A row that does not say so, such as a check that calls a model provider each run, is the change's own check,
and its pass merges as any other.

### Ask for a check

| metadata | what it asks for |
|---|---|
| `verify` | a shell command, run in your repository's folder on the box, such as `scripts/check.sh` |
| `shots` | the pages to frame in a browser on the box, such as `/ @ 390,1280; /login#form` |
| `fixture` | a shell command that makes the rows the check needs, such as a seed script. It runs before `verify` and before the `shots`, and a fixture that fails fails the check |
| `recheck` | any value: change it to check the same commit again |
| `verify_timeout` | seconds `verify` may run, up to 3,600; 1,500 unless you say otherwise |
| `verify_with` | the issues whose check this one runs too, as keys separated by commas, such as `WX-12, WX-15`. Each runs its own `fixture` and `verify` after this issue's, and its `verify_timeout` adds to one limit for the whole check, up to 10,800 seconds. When a filing asks for several issues' checks at once, the 10,800 seconds is counted across all of them, not per check, from the parts its own check runs, those a [`cloud.parts`](#checks-a-path-runs) row runs on its files included, and checks with the same command count it once (the `check` part of [What a filing names](who-starts-first.md#what-a-filing-names)) |

A check is a list of parts, each named by its issue: this issue's own `fixture` and `verify`, then those of each issue
`verify_with` names, and the issues those name in turn. The parts run one after another, so the whole check may run the
sum of their seconds, up to 10,800 (3 hours). A part runs once: parts with the same name, or the same `fixture` and
`verify`, run as one. It runs as the first of them, the verdict names the rest beside it, such as "WX-12 (also WX-15,
WX-16)", and its seconds count once: the largest of theirs. When your change needs another issue's check, name that
issue in `verify_with`. Never paste its command into your `verify`: a pasted command runs as part of yours, so a release
candidate that carries both issues runs it twice. A `verify` written before `verify_with` runs as one part, as it did.

A part `verify_with` names runs only where it can find something. At each head, Mandately compares the files your pull
request touches with those each named issue's changes touched. A part whose issue's changes share no file with yours
is left out at that head, and the verdict says so: "Left out at this head: WX-9, which `verify_with` names, as no
change of its touched a file this change touches and a box check reads." A shared file that `cloud.unboxed` names,
such as a doc page, brings a part only when its issue has a `fixture`, whose rows your `shots` may show. Its merge
check reads the same files, so it waits for no such part. A part stays when its issue has no change yet, or a
[`cloud.parts`](#checks-a-path-runs) row runs it by its paths.

A command in `verify` finds the folder `$CHECK_OUT`. Up to 8 text files of at most 1 MB each that it leaves there go
on the verdict: first the files its output names by their path, such as `$CHECK_OUT/summary.txt`, in the order it
names them, then the files at the top of the folder before those in its subfolders, each by name. Print your
summary's path, and the limit leaves out the bulk, not the summary. The names are read from the whole output, so with
`verify_with` each part's summary counts, the first part's first. When a check of several parts fails, the files the
failing part names go first, then the rest in that order. Each part's output starts with a line such as
`Mandately runs part 2 of 3: WX-8`. A PNG it leaves there is a frame: it goes on the verdict after the frames of
`shots`, within the same 20 frames of at most 10 MB each. `$MANDATELY_FILES` names the folder that holds the commit's
files. `$MANDATELY_PATHS` names a file of the paths the change itself changes against main at the check, one per line.
A file the change holds exactly as main holds it is left out. It is unset when Mandately knows no paths, such as before
the merge check reads the commit, so your command can fall back to its own diff.

`shots` lists pages, separated by `;`. Each is a route, then `#` and a CSS selector to frame only that part, then `@`
and the widths in pixels, from 200 to 4,000. Without widths, each page is framed at 390, 768 and 1,280. Up to 20 frames
go on the verdict. A page that fails to load, or is wider than the screen at any width, fails the check.

When the connection to your server drops before a page answers, as it does while a dev server restarts, the box waits
up to 60 seconds for the server to answer again. Then it opens the page once more. A page that fails to load after that
fails the check, and so does every page of a server that does not answer within that time. The verdict counts the pages
opened again, such as `Shots: 54 frames, none failed, 3 opened again.`

A change is checked once per latest commit, `verify`, `shots` and `recheck`. A new commit, or a new `recheck`, runs the
check again on the same box. A commit that only brings the pull request up to date with its base keeps the pass: read
[A pass carries over an update](#a-pass-carries-over-an-update).

### The verdict

The verdict is one comment on the issue. Its first line says what happened:

```text
Verified on box: FAIL (exit 3) for acme/api@1a2b3c4d5e6f at 7 December 2026 09:12 UTC
```

`pass` or `FAIL`, then the exit code of `verify`, or 1 when only the shots failed. Below it come the last 60 lines of
what `verify` wrote, with credentials removed, and the frames and files. A board that takes attached files gets them
on the comment. Multica's connection takes none yet, so the verdict names them, and they stay on the box until its
next check. A verdict the board did not take is posted again on a later pass. Its files are read from the box again
while it still holds them. Otherwise, the verdict says they were not attached.

The ledger keeps each box as a row of the kind `box`, with every check run on it. The verdict is also recorded on the
pull request's row.

### A pass carries over an update

When your base branch requires pull requests to be up to date, each move of it updates the open ones. A box check
that passed is not run again for that alone. The pass carries to the new commit when `verify`, `shots` and `recheck` are
the same, and one of these holds:

- the pull request's own files, against where it branched off, are the same at both commits, as your git host lists
  them, less each file whose content equals your base branch's tip. Such a file is an echo of main and never the
  change's own, as the [merge check](../reviews/how-a-change-merges.md) reads it too. So a board runtime's commit that copies main's
  newer files onto a builder's branch is an update like any other. The files your
  [`built`](../reference/rules/classes.md#built) rows name are left out too, so a merge of main that only rebuilds them is an
  update like any other. So are [paths no box check reads](#paths-no-box-check-reads), unless the pull request touches
  nothing else;
- with `merged: true`, the new commit merges onto your base branch to exactly the files the check ran on, where your git
  connection can tell. That is so when main changed a file the pull request changes too, the check ran on the two
  merged, and the update then made the same merge.

The issue gets the verdict for the new commit, with a line naming the commit the check ran at:

```text
Verified on box: pass (exit 0) for acme/api@4d5e6f7a8b9c at 7 December 2026 09:40 UTC

Carried over from 1a2b3c4d5e6f: the check ran at that commit, and what a box check reads of this change is the same at
4d5e6f7a8b9c.
```

A check still running when the pull request is updated this way goes on, and its pass is the new commit's verdict. A
FAIL never carries: it stays the verdict of the commit it ran at, and the new commit is checked. A commit that changes
the pull request's own files in any other way is checked again, as before. When your git host lists no files for a pull
request, only the second rule carries a pass.

A carried pass ran the same change on an older base, and your CI still runs at the new commit. To check every commit
on a box, set `carry: false` in the `cloud:` section.

### When a check cannot run

Sometimes the check cannot run at all. Then there is no verdict, and never a FAIL. The issue gets one line saying why,
and Mandately tries again on a later pass, up to 3 times for the same commit, at least 10 minutes apart. When the
last try fails too, the issue gets one more line: no verdict will come for that commit. To check it again, push a new
commit, or give `recheck` a new value. A check cannot run when:

- the compose file asks for something a box cannot have, or something the template cannot read (below);
- on a box made from your own image, `setup` failed or ran past its time. The issue's line carries the last 20 lines
  of its output, with credentials removed;
- with `merged: true`, the pull request does not merge onto its base branch. This one gets a single try (below);
- the box did not boot within 15 minutes;
- your services never become healthy;
- the check ran past its time: each step's limit, and 5 minutes more;
- the files could not be put on the box, or the box was lost;
- a new commit arrived while the check ran, one that changes the pull request's own files, or any commit with
  `carry: false`. The issue gets one line saying so, and the new commit is checked instead;
- Mandately itself hit an error while checking that pull request. The watch's pass names it too, and goes on with
  every other pull request and every delete.

A pull request in conflict with its base branch gets one try for each commit, as another try cannot fix a conflict.
The issue's line names the files that conflict. Mandately then opens the recovery job a merge in conflict gets: it
wakes the agent of the role that may `build` on the issue, with those files and the issue's consent scope (read
[Landing](landing.md)). That happens once for each commit. The commit that
resolves the conflict is checked like any new commit, with no `recheck`. A person's own pull request stays theirs:
nobody is woken.

### A failed check that runs again

Some failures are the box's, not the change's: a sign-up limit, a dropped connection, a check whose own setup did not
come up. Name them in `cloud.reruns`, and such a failure is no FAIL. The check runs again by itself, on the same box:

```yaml title=".mandately/connections.yml"
cloud:
  reruns:
    - name: the sign-up limit
      match: 'RATE-LIMITED:.*retry after (?P<at>\d{4}-\d{2}-\d{2} \d{2}:\d{2}) UTC'
      after_min: 5
      times: every
    - name: its own setup
      match: '^SETUP-FAIL: '
      after_min: 5
      then: Fix the check, not the change, then give `recheck` a new value.
```

| key | what it is |
|---|---|
| `name` | what failed, as the issue's line says it: "its check failed on the sign-up limit" |
| `match` | a regular expression that `verify`'s output must hold, read line by line. A list means every one of them. A group named `at` that holds a UTC time, such as `2026-12-07 10:30`, makes the re-run wait until then |
| `unless` | optional: expressions the output must not hold |
| `after_min` | optional: the minutes the re-run waits; 0 without it, the next pass |
| `times` | optional: how many re-runs one commit gets for this name before a failure is the FAIL; 1 without it, `every` for no limit. `every` needs an `after_min`, so a check that always fails this way never runs back to back |
| `then` | optional: a sentence the FAIL carries once the re-runs are used, such as who fixes what |
| `only` | optional: `candidate` keeps the row to a [release candidate](#the-release-candidate)'s check, `change` to a change's. Without it, both |

The first row that matches decides. The issue gets one line saying what failed and when the check runs again, with
the last 20 lines of the output. No verdict is posted, so nothing is sent back to the builder. Until the re-run is
due, the box runs nothing and is not counted as unused, and a new commit waits for that time too. A pass on the re-run
is the verdict. A re-run still owed when its box goes down runs on the next box, at its time. Rows that share a `name` share its count.

The re-run finds `$MANDATELY_RERUN`, the row's name, and `$MANDATELY_RERUN_OF`, a file holding the output of the run
before it. A check can read them to run again only what failed.

Without `cloud.reruns`, every failed check is a FAIL.

### A FAIL that runs again after a fix

A FAIL keeps the last lines of its output on the change's record, and the failed tests they name, read by your
[`test_line`](../reference/rules/lifecycle.md#the-main-block). Once something after the FAIL shows the fix is on main, the check
runs again once by itself. Any of these shows it:

- a merged change changed the file a failed test is in, such as the fix for a flaky spec;
- a merged change failed one of the same tests itself, in its box check or its red;
- main's red in one of them closed;
- another change whose box check or red failed one of them passes since.

Any other merge leaves the FAIL as it is, so the run is still there when the fix merges.

The commit then gets a `recheck` of Mandately's own, `again:<what showed the fix>` after your issue's value, so it
is a new check, and the issue gets one line saying why. Each commit runs again so once: a FAIL on that run stands, and
a new commit or a new `recheck` of yours checks again as before. A FAIL whose output names no failed test stays as it
is.

An agent that reads a FAIL as a flake asks for the same with its `rerun` tool. The commit gets the `recheck`
`again:rerun`, and the check runs again once at that commit. When a required GitHub check is red there too, with
re-runs left, the Integrator runs its failed jobs again in the same call, and a later `rerun` goes to those jobs alone.
A second FAIL at that commit stands. It is the change's to fix, or a new commit checks again.

### Hold a box for a look

To look at a change on its box yourself, say `ready` on the change's issue. The box is yours for `cloud.hold_hours`,
4 unless you say otherwise, from when it is up. It stays up unused, and past `cloud.max_hours`. The issue gets one
line saying until when, with how to reach the box: the sentence in `cloud.look`, where `{name}`, `{id}`, `{address}`
and `{issue}` are filled in, else the box's name.

- Say `done` when you have finished, and the box goes down at once. Its verdict stays.
- Say `ok` when your look is done and the box need not go at once: the hold ends, and the box goes once it sits unused.
- When the hold runs out, the issue gets one reminder. The box goes down `cloud.grace_hours` after it, 1 unless you
  say otherwise. `box <hours>` keeps it longer.
- A box that went down comes back on `ready`, or on `box <hours>`, while its pull request is open. It is readied with
  the latest commit and not checked again, and the issue's line comes once it is up. A `ready` holds the box it brought
  up or found up, never a later one.

A hold is for one pull request's box: another box of the same issue going down leaves it. A box that cannot be
readied for a look after 3 tries goes at once, and a new `ready` tries again.

A person holding `accept` in `people.yml` may say `ready`, and the owner. Anyone else's is recorded as refused. `done`
and `ok` count only from the person whose `ready` stands, so neither word is taken from the other things it answers.

### The look kit

A change whose issue's consent says `check: visual` waits for a person's look. The shots help that look:

- Each frame is measured in the page before it is taken: text under WCAG AA contrast, each margin, padding and gap off
  `cloud.grid` (4 pixels unless you say otherwise) and, with `cloud.tokens`, each colour your design tokens' file does
  not hold. The verdict sums them in one line. A measure fails nothing: only a route that fails or a page wider than
  the screen does.
- With `cloud.before: true`, the box frames the same shots at the change's base commit first: the commit it was merged
  onto with `cloud.merged`, else its base branch's tip. The base is readied as the head is, then the head is readied
  and checked, so the box ends at the head for a person's `ready`. The verdict carries both, the base's as
  `before/<name>`. A base that does not come up fails nothing: the verdict says why it has no frames before.

The look's page, opened from its ask in the Inbox, shows the kit: each frame beside its frame before, the consent's
`visual` reference, what each frame measured and, when the look says nothing should change, a comparison pixel by
pixel. `mand look <issue>` prints the same for a deputy or a script. Read [the look kit](../workspace-management/the-app.md#the-look-kit).

### The release candidate

With a `candidate` row in `ship.yml`, the Minter also checks the commit a deploy is about to ship, on a box of its own,
before the deploy starts. It runs the parts of the carried requests' checks, each part once, and the deploy's own
`verify` last, and posts the verdict on the issue the `ship` was said on. Parts with the same name, or the same
`fixture` and `verify`, run as one, such as a part two requests name by `verify_with`. The parts run one after another,
so the whole check may run the sum of their seconds: each part's `verify_timeout` and the row's `timeout`, up to 10,800
seconds (3 hours). The box goes once it sits unused, like any box. While it is up, `ready`, `done` and `box <hours>` on
that issue hold it as they hold a change's; once it is down, it does not come back. Read
[The release candidate](ships-and-the-daily-departure.md#the-release-candidate).

### A box made from your own image

Some teams keep a machine image with their services built and their data loaded, such as a golden image refreshed
each week. A box made from it needs no build. Name the image in your cloud's `image`, and the command that readies a
box in `cloud.setup`:

```yaml title=".mandately/connections.yml"
cloud:
  kind: aws
  writes: true
  image: {tags: [role=test-box, golden]}
  disk_gb: 100
  setup: bash tools/box/setup.sh
  folder: /srv/app
  setup_timeout: 2700
  merged: true
```

Each check then takes these steps:

1. Mandately starts the box from the newest image that carries those tags, before it reads any file.
2. Once the box answers, it puts the commit's files in a folder of their own, which `$MANDATELY_FILES` names.
   `$MANDATELY_PATHS` names a file beside it that lists the paths the change itself changes against main, when
   Mandately knows them.
3. It runs `setup` in that folder, as root, for up to `setup_timeout` seconds. Your command moves the files to where
   your services read them, and restarts what it must.
4. It runs `verify` in `cloud.folder`, else in the commit's folder, then takes the shots on the port `cloud.web` names.

No compose file is read, and nothing is built that `setup` does not build. Each check starts from the box as the last
one left it, so `setup` brings it back to a known state. A `setup` that fails or runs past its time gives no verdict,
and never a FAIL.

Before each check, Mandately stops every program the last check started, even one in a session of its own, such as a
dev server. It finds them by `MANDATELY_BOX_CHECK`, which each one inherits from the check. Your Docker containers and
the services the box started at boot keep running, and so does a program started with a clean environment
(`env -i`).

With `merged: true`, the box gets the pull request merged onto its base branch as that branch is at the check. The
verdict names the base commit it was merged onto. A pull request that does not merge gets no verdict and one line
saying so. A box with a compose file reads that file from the merge too.

### The template

The template is made from your compose file: `cloud.compose`, else the first of `compose.yml`, `compose.yaml`,
`docker-compose.yml` and `docker-compose.yaml`. The same compose file always gives the same template. It holds:

- the box's startup script, which installs Docker and Compose and nothing else;
- an override that publishes each of your ports on the box's own loopback address only;
- the services to wait for, and which of them have a health check;
- the port the browser reads for the shots: `cloud.web`, else the first port a service publishes on a fixed host port.

Mandately reads the compose file as Compose does. A value such as `${WEB_PORT:-8080}` takes its variable from the env
file `cloud.env_file` names, else from the `.env` beside the compose file. A service that `extends` another service in
the same file gets that service's ports, health check and env files.

A box gets only what your repository holds at that commit, plus the test env file `cloud.env_file` names. Secrets
never go to a box. These are refused with one line naming the file, the service and the key:

| in your compose file | why |
|---|---|
| a network, volume or config marked `external` | the box has nothing made outside it |
| an `env_file` that is not in the repository | the box gets only what the repository holds |
| `secrets:` | secrets never go to a box |
| `network_mode: host` | it would publish every port on the box's public address |
| a top-level `include`, or an `extends` with a `file` | Mandately reads one compose file, so it cannot check what another adds |
| a variable that is required and not set, or a `$` that starts no variable | the template would differ from what runs; write a lone `$` as `$$` |
| a port it cannot read, such as one whose variable is not set | it could not be kept off the box's public address |
| a service, network, volume or config whose name YAML reads as a number or another value that is not text, such as `1:` | a name is text; put it in quotes |
| a file over 256 KB, over 200,000 values once its aliases (`*name`) are expanded, nested over 50 levels, or with `${...}` inside `${...}` over 10 deep | Mandately reads a compose file within fixed bounds, so one pull request cannot stall the watch |

The env file `cloud.env_file` names is refused too when a key in it is named like a credential and has a value.

### When a box is deleted

A box is deleted through your cloud when its pull request merges or closes, after `cloud.idle_hours` unused (1 unless
you say otherwise), or once it is past its until, `cloud.max_hours` after it started (48). Each box carries its until
and its cost tag, `cloud.cost`, as labels in your cloud, so its bill groups the boxes. At most `cloud.max_boxes` boxes
run at once (2); a change waits for a free one, with one line on its issue saying so, and the change that has waited
longest gets the next. A change whose issue waits on
what lifecycle.yml [`waits.box`](../reference/rules/lifecycle.md#waits) names, by default an `after` still open, gets no box
until the wait is over, with one line on its issue saying so: its check cannot pass yet. A box in your cloud that carries this ledger's label, and that no open row names, is deleted too: one left over
from a restart, for example.

A delete that fails is tried again on every pass. A box still up past its time is a line in `mand health`, because
it costs money until it goes.

To keep a box up for a look of your own, say `box 24` on its change's issue: the box stays up 24 hours from the word,
unused or not, and past `cloud.max_hours`. Say from 1 to 999 hours; a later, shorter word never shortens what an
earlier one gave. A person holding `box` in `people.yml` and the owner may say it. Anyone else's word, one with no
hours, or one on an issue that never had a box is recorded as refused and changes nothing. On an issue whose box went
down, the word brings one back first ([Hold a box for a look](#hold-a-box-for-a-look)). The box's row takes the new until,
which `mand health` reads; the label in your cloud keeps the one it was made with.

## Reach the boxes

Every box carries two labels beside Mandately's own: `mandately-cost`, its cost tag, and `mandately-until`, the time it
is deleted at, `max_hours` after it started (such as `20261207T110000Z`, in UTC). Hetzner shows them as labels, AWS and
Azure as tags.

Mandately reaches each box over SSH, as root, with the key in `MANDATELY_BOX_KEY` on the machine that runs the watch,
else `~/.ssh/mandately_boxes`. Make one once with `ssh-keygen -t ed25519 -N '' -f ~/.ssh/mandately_boxes`. Let only that
machine reach port 22 of the boxes: a firewall, security group or network security group of yours does that, and the
cloud's own setting names it, such as Hetzner's `firewall` (read
[Each cloud's own settings](../integrations/cloud-for-test-boxes.md#each-cloud-s-own-settings)). Each box's host key is kept the first time Mandately reaches it. On the central stack, `mand up` carries your
cloud's keys and the box key into the watch: read Test boxes in the stack's guide (`deploy/README.md`).

## A person's own box

A person can keep a box of their own: a machine in your cloud that they work on, with their branch and their data on
its disk. You name it in [`people.yml`](../workspace-management/people-and-rights.md#boxes), under `boxes`, with its issue and its hours. The
Minter makes it the first time it starts, from the same startup script as a test box.

1. When the person's hours start, the box starts. When they end, it stops, and its disk is kept.
2. On the box's issue, the person says `up` to start it now. It runs 3 hours, or the hours `up 6` names, at most 24.
   When the day's hours end later than that, it runs until then. An `up` that runs into the person's next hours
   never stops the box during them: the end of those hours does.
3. `down` stops it now.

The box's own person, a person holding `box` in `people.yml`, and the owner may say these. Anyone else's word, an
agent's or one in an edited comment changes nothing, and the ledger records it as refused. Each word gets one note on
the issue. When the hours start or end, the issue gets a note only if the box changed.

Each start or end of the hours counts once. When the watch was down past several of them, only the newest counts. A
box newly named waits for its next start, or an `up`.

A stopped box costs only its disk on AWS and Azure. Hetzner bills a server that is off in full, so there the hours keep
the disk and save nothing. A box still booting or still stopping is asked again on a later pass.

The Minter never deletes a person's own box, and it never counts against `cloud.max_boxes`. It carries the label
`mandately-keep` in your cloud. When the person no longer needs it, delete it in your cloud yourself. Taking it out of
`people.yml` leaves it as it is.

A person who has a machine already, made in your cloud by hand, names it under `machine`, by its id or its name. The
Minter then starts and stops that machine, and its notes say where it answers. It never makes a box for that person,
and never deletes one. When it cannot find the machine, it says so on the issue and makes nothing in its place. A box
it made before the person named their machine is left as it is, and the note says so: delete it when nobody needs it.

## A team's Mac

A team can share one machine that runs only on a dedicated host, such as a Mac. You name it in
[`people.yml`](../workspace-management/people-and-rights.md#boxes), under `boxes`, with `kind: mac_host`, its issue, its image, its zone and its
host's instance type. Your cloud bills the host from the moment it is allocated, whether the Mac runs or not, for at least 24
hours. So the Minter allocates the host only on a word, and releases it on its own.

1. On the Mac's issue, `up` allocates the host, starts the Mac on it from the image, and posts where it answers.
2. The host is released at the end of its 24 hours. `up 30` keeps it for 30 hours from the word instead, at most 168.
3. A second `up` while the Mac is up allocates nothing. Its note says who has the Mac and until when. Its hours move
   the release later when they reach past it.
4. `down` takes back the hours any `up` asked past the 24. After the 24 hours, the Mac is removed and the host released
   at once. Before them, the note says when the window ends: the Mac stays usable until then.
5. An hour before the release, the issue gets one note. `up <hours>` then keeps it longer.

A person holding `box` in `people.yml` and the owner may say these. Anyone else's word, an agent's or one in an edited
comment changes nothing. Each allocation, start, scheduled release and release is a note on the issue and a record in
the ledger. The release's record carries the host's hours and the cost tag, so a month's hours read from the ledger.
The host and the Mac carry the label `mandately-keep` and the cost tag in your cloud, and the box's `tags`. When your
cloud login may act only on hosts with a tag of yours, name that tag there: without it, the cloud refuses the host.

A Mac newly named takes the words said after the watch first reads it. Take it out of `people.yml` only once its host
is released: a box taken out is left as it is, and its host costs until you release it in your cloud.

Before it allocates a host, the Minter checks what the Mac needs: the image, and on AWS with `subnet` set, one of
those subnets in the host's zone. When one is missing, nothing is allocated and the note names it: say `up` again once
it is there. When your cloud's quota of hosts is full, nothing is allocated and the note says so: say `up` again once
it has room. If the Mac fails to start once the host is allocated, the note gives the error, once for each new error,
and a later pass tries again. A host your cloud does not release yet, because it is still taking the Mac away, is asked
again on a later pass.

It needs a cloud connection with dedicated hosts. AWS has them, and its login needs `ec2:AllocateHosts`,
`ec2:DescribeHosts` and `ec2:ReleaseHosts` beside the rest. The Mac runs in the first subnet of the connection's
`subnet` that is in the host's zone, with its `security_group`, and gets a public address when `address` is `public`.
With `subnet` set, the login also needs `ec2:DescribeSubnets` to read each subnet's zone. Without `subnet`, the Mac
runs in your default VPC's subnet in that zone.

