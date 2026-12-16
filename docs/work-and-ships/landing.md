# Landing

Landing is how a change reaches main once its merge check passed. Mandately merges it as code, as the Integrator role
(`roles/integrator.md`), and wakes an agent only for what needs one. Your git connection's `merges` turns merging on,
lifecycle.yml's `change` block (`reruns`, `red_retry`, `waits`) and `main` block say what holds a change, and the
`refused` rows of selection.yml decide a change the forge would not merge. An agent that may not push lands too: its
commit becomes a pull request once the Reviewer passes it. Work > Pull requests shows each open change in a group by
whom it waits on, with its CI, review and go as three marks; open a row to read what its merge check said at its latest
commit and the rule that decides it. A change that waits for your go is open already, its go under its line. Under the
list, the record shows what Mandately did as the Integrator, latest first.

<!-- figure: pull-requests | Work > Pull requests on the watch week: each open change, and what its merge check said -->

## What is code, and what the agent does

Mandately merges as code, so nobody stands between a passed merge check and your main branch:

1. Each pass of `mand watch` posts the merge check on every open pull request.
2. A pull request whose check passed at its latest commit merges once every check your main branch requires is green
   at that commit. A check that is still running is waited for. A check you list in
   [`known_red`](../reviews/the-owners-paths.md#known-red) holds nothing. When the token cannot read which checks are required,
   nothing merges, and each pass of `mand watch` says so and names the access the token needs.
3. Pull requests merge in the order their checks passed, each at the commit its check judged. A push in between makes
   the forge refuse the merge, and the new commit needs its own merge check.
4. One pull request merges in each repository on each pass. The others there wait for the next pass, which reads your
   main branch again.
5. Each merge is on the [ledger](../reference/ledger-kinds.md), on the change's row, as done by Mandately for the Integrator, with
   what its merge check said at the merged commit: why it passed, and whether a box check was asked there, what it ran
   and its verdict. Each check keeps the same on the change's row at each commit it judges, a person's merge included.

## A required check that is red

When a check your main branch requires comes back red on a pull request, Mandately tells the agent of the role that may
`build` (a role named Lander first), on the change's issue. Your agents cannot open a run's log, so the note names each
red check, the step that failed and the last lines of its log. Some checks only collect other jobs' results, such as
one that `needs` them, and their own log says only which jobs went red. So under each check, the note names every other
job of the same run that failed, was cancelled or ran out of time. Each comes with its failed step and the last lines of
its log. A job GitHub stopped at its time limit is named "cancelled (time limit)". Any secret in those lines is redacted
first. When the log cannot be read, the note says so: on GitHub, reading it needs read access to actions.

Before that note, a red commit gets a fresh run, because a red can come from your main branch or a flaky job rather
than from the change. When your main branch requires branches to be up to date, and the change is behind it and
merges cleanly, Mandately brings it up to date through the forge, and the new commit's checks run. Otherwise the failed
jobs of the runs behind its red checks run again (on GitHub, that needs write access to actions), up to
[`reruns`](../reference/rules/lifecycle.md#change) times a commit, 2 by default. Bringing the change up to date spends none, so
the commit it makes gets its own. The agent hears the red only when it comes back on the last of them. When your git connection may not run them again, a person is asked once instead, with the run's page
and the command to run, and the change waits for their run. With asks off that pass, the agent hears the red at once. When a run behind the red is still going (on GitHub, "This workflow is already running"), nobody is asked and no re-run is counted: a later pass runs its failed jobs again once it has ended. A commit is brought up to date once, and a commit that
Mandately's own update made is never brought up to date again. After the note, an agent that reads the red as flaky
asks for its failed jobs again with its `rerun` tool. The Integrator runs them on its next pass while the commit has
re-runs left, and records the ask on the change's row either way. A change in
conflict with your main branch gets no fresh run: its agent hears the red at once. A change red only where main is red
waits for main first, as below. Set [`red_retry`](../reference/rules/lifecycle.md#change) to `false` to tell the agent at once.
The fresh run is on the ledger too, on the change's row.

Each commit gets one note, and the note is on the ledger, on the change's row. With no issue or no agent that may build,
each pass of `mand watch` names the red check instead. The change still waits for its checks.

A red with no verdict goes to CI, not to the agent. That is a check that was cancelled, or one that only collects other
jobs' results and failed because every red job under it was cancelled or ran out of time, with no failed test in its
own log. Its failed jobs run again, as a fresh run does, and the agent hears nothing: the change's code is not
what failed. Red again so, the change waits as `no_verdict`. The default pack's `no_verdict` row wakes the role that
builds 90 minutes on, and a `change.waits` row of yours can route it elsewhere, such as to a note or a person. With [`red_retry`](../reference/rules/lifecycle.md#change) set to `false`, nothing runs again and it waits so
at once. Which ends are a verdict is your `main` block's `red` list. A job that failed beside a cancelled one
is a verdict, and the agent hears it as above.

The note keeps the failed tests the logs name, read by [`test_line`](../reference/rules/lifecycle.md#the-main-block). When another
change was told the same failed tests, or a box check of another change or main failed them too, the red is not the
change's own: a `change.waits` row with `not red_elsewhere` wakes nobody for it. Once something after the note shows
the fix is on main, the red runs once more by itself, brought up to date or its failed jobs run again. Any of these
shows it:

- a merged change changed the file one of the failed tests is in;
- a merged change had one of the failed tests red itself;
- main's red in one of them closed;
- another change that had one of them red passes since.

Any other merge leaves the red as it is, so the run is still there when the fix merges. Each commit gets this run
once, and it is on the ledger, on the change's row.

## When main is red

A check your main branch requires can end red on main itself, after a merge. Mandately keeps that on the
[ledger](../reference/ledger-kinds.md#a-red-main), by the rows of [`main`](../reference/rules/lifecycle.md#the-main-block) in `lifecycle.yml`:

1. **It runs again once.** Mandately runs the failed jobs of that run again, the same way after a job that was
   cancelled, such as one that ran into its time limit. On GitHub this needs read and write access to actions.
   Without it the red is real at once, and its note names the run's page and the command a person runs.
2. **Green on the re-run is a flake.** The ledger keeps the check, the jobs and the tests that failed, each test with
   the line of its log that names it, and `mand health` counts it. From its second flake in 14 days, each one is one comment on the issue your rules name for
   that check, never an issue for each test.
3. **Red again is real.** Mandately wakes the agent of the role your rules name, once for that red. The note names the
   check, its run, the commit and the changes that wait for it. Under it, each job of that run that went red, as on a
   pull request: how it ended, its failed step and the end of its log. A job that names failed tests in its log lists
   each one with that line instead, such as pytest's `FAILED <test> - AssertionError: ...`, so the reason comes with
   it. It asks for an open issue for main's red. With no
   role named, each pass of `mand watch` says it once, and `mand health` lists it.
4. **Still red past its time limit** asks the person your rules name. Only a green run ends the red, so the ask offers
   `hold` alone, which ends its asks. Read [Timeouts](../reference/rules/lifecycle.md#timeouts).

Where your CI does not run on a push to main, a check has no verdict of its own at a fix's merge. Mandately then reads
that check on the pull request whose merge made main's head. Its verdict counts when its run checked exactly main's
files. That holds when the pull request's files are main's, and it held main as it was before the merge. Green there
ends the red at the merge, naming the pull request and its run, and nobody is asked at the time limit. Red there stays
red. A merge through a merge queue, or onto a main that moved, proves nothing: the red waits for main's own run. Main's
own run, once it reports, decides.

What a red main holds is narrow. A change that is green in its own checks merges as before. A change that is red only
in checks that are red on main too waits for main, and its agent is not told to fix a test it did not touch. The match
is by check and by job, or by test where the jobs' names differ: a pull request that runs fewer test files can name its
jobs `tests (1/1)` where main has `tests (2/3)`, so a change whose every failed test failed on main too waits as well.
Once main is green again, that change is brought up to date once, and its own checks decide. A change that is red in a
job of its own goes to its agent as above.

## Changes that land together

Some work spans changes that must reach main together, such as an API change and the app change that uses it. Give one
of the issues the board metadata `land_with`, naming the others: `land_with: WX-14, WX-15`. The issues named, and those
they name, are one set.

No change of the set merges until every issue in it has a pull request open or merged. Every open one must have passed
its merge check, with its required checks green. Then they merge in the order they passed, one in each repository on
each pass. While the set waits, the ledger records what it waits for, once for each commit.

When the forge will not merge a change, Mandately does what needs no judgement, once for each commit:

- **A branch behind its base** that merges cleanly is brought up to date through the forge, at the commit its merge
  check judged, with no agent. This happens only when being behind is why the forge refused it: your main branch
  requires branches to be up to date (on GitHub, the `strict` setting of branch protection's status checks, or a
  ruleset's strict status check policy), or the forge says so. The forge merges the base into the branch, so the branch
  has a new latest commit, and that commit gets its own merge check. The review and the `go` given before the update
  still count while the change adds and removes the same lines. Read [What stands when a change is brought up to
  date](../reviews/how-a-change-merges.md#what-stands-when-a-change-is-brought-up-to-date).
- **A branch behind a base that requires no such thing** stays as it is. The forge refused it for another reason, such
  as a required review, a ruleset or a merge queue. An update would only start its checks again, each time main
  moves.
- **A required check the forge says is expected**, while every required check is green at that commit (on GitHub,
  "2 of 2 required status checks are expected"), is read with whether the branch is behind its base. Behind it, a
  merge at that commit cannot pass: the change waits as `behind`, its record saying it must be brought up to date in
  place of the forge's words, and the `refused` rows below decide whether it is. Not behind, it waits as `pending` and
  is tried again on each pass, with nothing recorded and nobody woken.
- **A conflict with its base only over copies of main's files** is no agent's work. These are the copies a board's
  runtime made, as the Lander found them at the commit it landed (read
  [Work from agents the board starts](#work-from-agents-the-board-starts)). Mandately brings the change up to date
  itself, in its own copy of the repository. It leaves out the commits that only copy main, and merges your main
  branch in with each copy at main's version. It pushes the merge only while the change's branch is still at the
  commit its merge check judged. The new commit gets its own merge check, as after any update. The review and the
  `go` given before still count while the change adds and removes the same lines, the copies left out. Otherwise it
  waits for a new review. On GitHub this is the connection's `update_echoes`.
- **A conflict with its base** opens one recovery job. Mandately wakes the agent of the role that may `build` (a role
  named Lander first) on the change's issue. The request names the files changed on both sides since the branch left
  its base, and the issue's consent scope, which the agent resolves within. The forge does not say which files
  conflict, so these are the files to look at first. Where the change has copies of main too, it names only the files
  that conflict and are no copy.
- **Anything else** (a check that is not green, a refusal for another reason, a branch still refused after its update,
  a conflict with no agent that may build) wakes the Integrator on the change's issue, with the forge's reason.

A change whose merge check passed but none of whose required checks has started is not waiting for its checks. GitHub
runs a pull request's checks on its merge with the base, so a change in conflict gets none. Once lifecycle.yml's
`change.unstarted_after_min` has gone since it passed (10 in the default pack), Mandately asks the forge about it once
for that commit. If being behind is why and it merges cleanly, the branch
is brought up to date as above. If it conflicts, one recovery job goes to the agent that may build, naming the files
changed on both sides. If neither, nothing Mandately does starts its checks: a pull request that was retargeted or
marked ready gets no run where your CI runs only when one is opened, pushed to or reopened. Mandately says so on the
issue once for that commit and wakes the agent that may build, whose new commit starts them. A person's own change
gets the same note, and nobody is woken.

A change whose box check runs on its merge with the base (`cloud.merged`) can show a conflict sooner. Its merge check
waits for that box, so the forge never refuses it. The box check opens the same recovery job, once for that commit,
and the Integrator opens no second one there. Read
[When a check cannot run](test-boxes.md#when-a-check-cannot-run).

Each of these is on the ledger, on the change's row. Mandately tries the merge again on each pass. It writes no code
into a change itself: the forge's own update merges the base in, an agent resolves a conflict, and the merge over
copies of main takes main's files as they are.

Each pass also keeps on the change's row why it has not merged, by name: `pending`, `red`, `conflict`, `behind`,
`rule`, `refused`, `held`, `main_red`, `land_set`, `own`, `own_red`, `no_verdict` or `no_run`, with the forge's words. Your
`change.waits` rows read that reason, so a change that waits wakes only the role that can act on it. The default pack's `refused` row wakes the
Integrator again on a branch rule or a refusal that still stands an hour on, unless a run goes on the issue. A check
still running gets one note after 90 minutes, which wakes nobody, and so does a person's own change whose required
check is red, after an hour. A change whose issue, or an issue above it, is held
or parked merges nothing and wakes nobody until a `release` lifts it. Read [Why a passed change
waits](../reference/rules/lifecycle.md#why-a-passed-change-waits).

**A person's own change is theirs.** A pull request opened by someone `people.yml` names (the owner, or anyone who
holds a role) merges once its merge check passes and its required checks are green, and nothing above happens to it.
Mandately does not bring it up to date, opens no recovery job, tells no agent about a red check and wakes nobody: the
person who opened it rebases it or resolves it. A refused merge is recorded once for each commit on the change's row. It
counts as theirs by the login that opened it, even when its commits carry an agent's co-author line. A commit an agent
hands in whose author is such a person is that person's work, so the Lander never lands it as a second pull request.

### When a refused merge is brought up to date

Whether Mandately brings a refused change up to date, or leaves it, is a table of rows, `refused`, in Mandately's own
`selection.yml`. Each row names facts, a verdict and why, and the first row whose facts all hold decides:

| fact | what it reads |
|---|---|
| `own_change` | someone `people.yml` names opened it, as above |
| `behind` | the forge says being behind its base is why it would not merge, and it merges cleanly |
| `go_given` | a person's `go` counts for it at its latest commit, as the merge check counts one, or a person's `release` is on the issue it names |

`update` brings it up to date through the forge, once for each commit. For an agent's change a conflict gets one
recovery job, as above. For a person's own change the forge updates it only when being behind is why, and a conflict is
recorded on the change's row as theirs, naming the files changed on both sides, with nobody woken. `leave` leaves a
person's own change to them, and wakes the Integrator on an agent's. The record on the change's row ends with the
deciding row's why.

The rows are read again on each pass at a commit the Integrator already heard about, or a recovery job was opened for.
Once the branch falls behind its base there, it is still brought up to date once for that commit where a row says
`update`, and nobody is woken again.

The default rows keep what this page says above:

```yaml title="the default selection.yml"
refused:
  - {when: ["not own_change"], then: update,
     why: "An agent's change is brought up to date, or its conflict gets one recovery job"}
  - {when: [], then: leave, why: "A person's own change is theirs to bring up to date"}
```

A team whose people give their `go` and then wait for main can let Mandately bring their changes up to date. Write the
table into your own `selection.yml`, with this row above its last:

```yaml title=".mandately/selection.yml"
  - {when: [behind, go_given], then: update, why: "A person's go stands while a change is only brought up to date"}
```

The update makes a new latest commit, which needs its own merge check. The `go` given before it still counts while the
change adds and removes the same lines (`update_keeps` in `classes.yml`), so the change merges on a later pass with no
one asked again. A forge that cannot say whether being behind is why leaves the change to its person. When the forge has
not worked it out yet, Mandately asks again on the next pass.

Merging is off until you turn it on: set `merges` in the git connection, with `writes: true`. Read
[Connections](../integrations/github.md#its-settings). A team that merges its own way leaves it off, and Mandately only posts the
merge check.

## Work from agents that may not push

An agent in a zone that may not push holds no key that pushes to git. Its work still reaches a pull request:

1. The runner gives each job a folder of its own: `MANDATELY_LAND` in the agent's environment, and `{land}` in your
   command. Mount it in the agent's container at the same path, with `-v {land}:{land}`.
2. Before it ends, the agent writes its branch there as one bundle:

   ```bash
   git bundle create "$MANDATELY_LAND/work.bundle" HEAD
   ```

3. Once the run ends, the runner reads the bundle into its outbox, a git repository on its own machine. The run's row on
   the [ledger](../reference/ledger-kinds.md) names the commit.
4. The Reviewer reviews that commit on the issue. Once it passes, the runner pushes that exact commit to the branch
   `land/<issue>` and opens the pull request with your git connection's login. Your agents never hold that login.

A second review of the same commit opens nothing new. A review of a newer commit moves the open pull request to it.
Work in two repositories gets a review in each: the latest passed commit of each repository lands as its own pull
request, and a later review in one never replaces a review in the other. A
review of a commit that no run handed in is refused, and the issue's row on the ledger says why. From there, the pull
request merges as any other: read [What is code, and what the agent does](#what-is-code-and-what-the-agent-does).

The runner reads the bundle as data and runs nothing from the job's folder. Write the whole branch, as above: the runner
leaves out a bundle without the history it builds on, and the run's row says why.

To turn it on, set `writes: true` on the git connection in your `connections.yml`, and give `mand runner start` a
folder for its outbox:

```bash
mand runner start --outbox ~/mandately-outbox --model-key ANTHROPIC_API_KEY \
  --run "docker run --rm -v {land}:{land} --label mandately.zone={zone} {env} my-agent-image --headless"
```

The runner lands after each look for jobs. With `--once`, it lands once after the jobs that wait now, then stops.
With the git connection's writes off, it keeps the work in its outbox, lands none of it and says so.

The runner reads the issue and the Reviewer's review from the ledger your watch keeps. Run it on the watch's machine,
or set `MANDATELY_LEDGER_URL` to your stack's ledger, as `mand up` does. With a ledger of its own, it lands nothing.

## Work from agents the board starts

Agents your board starts itself, such as through a Multica daemon, are not runner jobs: read
[Agents the board starts](builders-and-the-runner.md#agents-the-board-starts). Their work lands without a push key too. Each agent commits on its own branch, `agent/<agent>/<issue>`, in its zone's
clone, and never pushes. A board's runtime may give one run a branch of its own, `agent/<agent>/<issue>-<12 hex>`,
which counts as the issue's too. Name the folders that hold those clones in `MANDATELY_ZONE_CLONES` in
`~/.config/mandately/env`: full paths separated by `:`, each folder with one clone per repository, named for it (`api`
for `wexby/api`). Then run `mand up` again. Your watch reads those folders and never writes them, and runs nothing an
agent left there.

Once the Reviewer passes a commit on one of the issue's branches, the watch pushes that commit to `land/<issue>` and
opens the pull request with your git connection's login, as the runner does. A review of a commit on none of the
issue's branches, or of one main has already (in its history, or with the same files as one of main's newest 300
commits), is refused: the issue's row on the ledger says why, and the reason
goes on the issue. A review of a commit that was the pull request's head before it was brought up to date is left
alone: it is that pull request already. A commit your git connection may not push, such as a change to
`.github/workflows/*` from a GitHub App without the `workflows` permission, is a person's to land. The issue hears it
once, with the `git push` and `gh pr create` commands to run, and a person is asked once. Mandately never pushes that
commit again. An issue with no
branch in those folders is left as it is: a person's pull request needs no landing.

A pull request the Lander opened that an agent or a bot closed without merging, while another change of its open issue
merged, is looked at once more (one a person closed stays closed): when no change of the issue is open in that repository, the pull request is reopened at the commit
the Reviewer passed, or, when main has that commit already, the reason goes on the issue and nobody is woken.

A board's runtime may commit on the agent's branch itself: Multica opens such a commit's subject with `chore(agent):`.
When one of those carries a file the issue's consent does not cover, that no other commit of the branch changes, and
that differs from main's, the watch tells the agent once per head to set those paths to main's version (`git show
origin/main:<path>`, never the branch before the runtime's commit). The review the issue's entry asks for waits until a
head carries none. A file the agent's own commits changed is theirs, and never named. A file whose content is main's at
one of main's latest 300 commits is a copy of main, and never named either: the runtime copied it, though main may have
changed it since. While the issue has an open pull request, the watch reads that pull request's head, not the agent's
branches, so a branch the runtime moved after the change opened asks nothing. A review passed anyway at a head that
still carries one is refused, naming the files.

The Lander keeps the copies of main it found at the commit it lands. The merge check leaves them out when it compares
the change's commits, so a look, a review and a `go` stand at a head whose only new files are such copies (read
[How a change merges](../reviews/how-a-change-merges.md)). A runtime commit that holds nothing but such copies is
left out of the land. A copy of an older main conflicts with main once main changed the file again, and one that
merges cleanly can put back lines main took out. The watch makes the branch again without that commit, each later
commit with its own author and message, and pushes the result in place of the commit the Reviewer passed. The pull
request says so, and its commit waits at the merge check for a review of its own. Review it as the commit you passed
with those commits skipped. A runtime commit that also changes another file stays. So does one whose files a later
commit that stays changes too. A later merge of main on the branch is made again with main's version of those files,
as the merge would have taken it without the copy. Nothing is left out when a file left out would not end as it is
where the change last met main, so the land never puts back main's older lines. A run that ends on a branch the change's head has moved past
asks for no new review: the review at the change's head counts for it.

