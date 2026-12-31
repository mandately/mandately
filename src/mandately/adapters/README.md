# Connections

A connection reads a work board or a git provider and turns what happened into the events Mandately's core
understands. Once rules are on, it also brings asks and the merge check to where people work. Two ship today: Multica
and GitHub. This folder is Apache-2.0, so you can copy it to connect another board or git provider.

## The two that ship

| kind | reads | keys in `.mandately/connections.yml` | token |
|---|---|---|---|
| `multica` | each issue's history (filed, status, assignee, comments, edits), members, agents, statuses | `workspace` (id or slug), optional `server`, `project`, `profile`, `writes` | `MULTICA_TOKEN`, or the `multica` command line's sign-in |
| `github` | pull requests into each default branch (opened, reviews, comments, merged, closed), commits that reached it without one, reverts, deploys, and the open pull requests | `repos` (`owner/name` list), optional `issue_prefix`, `api`, `agent_markers`, `deploys`, `environments`, `workflows`, `writes`, `check_context`, `merges`, `deploy_workflows` | `GITHUB_TOKEN` or `GH_TOKEN`, or `gh auth login` |

A deploy is a GitHub deployment to one of `environments` (default `production`), or with `deploys: releases` a
published release, or with `deploys: workflow` a completed run of one of `workflows` on the default branch (by default
the workflows `deploy_workflows` names). Deploys and reverts give the four DORA measures.

In the watch week neither connection writes anything. For rules on, a person sets `writes: true` in each connection's
section of `.mandately/connections.yml`, in a pull request like any other change to the rules. Then:

- Multica posts each ask as a comment on its issue. It mentions the people the ask is for, so Multica notifies them,
  and it never starts an agent's run.
- With every write of the board on, Multica moves an issue to the board's first done status once its change merged,
  and a request once its last item closed (`close_issue`). With `timeouts` on, it moves an issue a timeout closed to the
  status that means `close_to` (`close_issue` with that `status`). It leaves an issue that is done or cancelled as it
  is, so a cancelled issue never becomes done.
- With every write of the board on, Multica writes a project's `## Outcomes` block once a person changed its outcome
  list or zoom on your stack's Projects page, or moved it on to its next stage there (`project_block`,
  `set_project_block`). It replaces only that block, and keeps the rest of the project's description as written.
- With every write of the board on, Multica puts a request whose filing lacked a project in the one the Planner's
  draft names (`set_project`). It sets a missing playbook and impact class from the same draft (`set_metadata`), and
  keeps any value already set.
- Multica reads your agents' runs from each agent's own list, every pass, because a run starts and ends without
  changing its issue. It reads the agents Multica lists for the account, and a workspace admin is listed every agent. Each pass also asks for the end of every run the ledger still holds open (`run_ends`). An end
  one pass missed is then recorded by the next. A board with `runs` gives the same event `events` gives for that end,
  and `check_board` holds it to that.
- Multica reads an open issue once, as it stands now (`issue`), when the ledger's record of it has no start date or no
  metadata because its last change came before the connection sent them, so a start date set back then holds its
  work. Every board's `issue` gives one `issue.edited` of that issue with its metadata, parent and start date, and an
  id no other event has, and `check_board` holds it to that.
- While a `pause` or `stop` stands on the control issue, Multica cancels each agent run it queued and has not started
  yet that may not start (`queued_runs`, `cancel_run`), and starts it again at `resume` (`rerun`). All three are in the
  `runs` capability, and `check_board` holds a board that declares it to each.
- A `hold` on a request, with the rule rows that stop its tree, has Multica cancel every run on the request and its
  open sub-issues that has not ended, running ones too (`queued_runs(running=True)`, `cancel_run`), and move those
  sub-issues to backlog, nobody's (`move_issue(..., unassign=True)`). Its release reads what ran on the tree since the
  hold (`runs_since(..., ended=True)`), since a run asked to stop may still end its own way.
- GitHub posts the merge check on each open pull request's latest commit, as a commit status named
  `mandately/merge-check` (or your `check_context`), or as a check run of that name when the connection is a GitHub
  App, each pass of `mand watch` and only when it changed. It passes when
  the change may merge, is pending while it waits for a person's word (naming the word and who can give it), and fails
  when a file is outside the consent of the issue it names (naming the `scope:` line it needs). Make it a required
  check in branch protection, so a change waiting for a `go` cannot merge. With an App, `protect` requires it from
  that App (`integration_id`), so another account's check of that name counts for nothing. An ask about a pull request that names no
  issue stays in its check, and, with a control issue, is filed on an ask issue under it. Each ask names the pull
  request's diff by its files view (`files_url`).
- When a pull request is asked again for its word on a new diff, Multica opens its earlier ask issue again and gives it
  back to the person asked, in one write (`reopen`), before the ask's comment.
- With the train tables in `selection.yml`, Multica files each deploy's train as an issue in the project the
  `train_file` rows name (`file_issue`), writes its title and description again as its list changes
  (`set_description` with `title`), gives it to the person its `ship` ask asks (`reopen`), sets `train` on each
  request that boards it (`set_metadata`), and closes it when the `train_close` rows say (`close_issue`).
- With `merges` (`squash`, `merge` or `rebase`), GitHub merges each pull request whose check passed, at the commit the
  check judged, once the checks the main branch requires are green there (`merge`, `unmet`). A refusal raises
  `Refused` with GitHub's reason, and the watch asks the Integrator agent (core.integrator). Required checks it cannot
  read (`unmet` raises PermissionError) merge nothing. A required check that came back red is told to the agent that
  builds, with the step that failed and the end of its log (`failures`, read access to actions); a log it cannot read
  is said to be unreadable, never an error. A check that only collects other jobs' results comes with each red job of
  its run, by name, with its own steps and log. Before that, a red pull request gets one fresh run at its commit: one
  behind a base that requires branches to be up to date, merging cleanly, is brought up to date (`update_branch`), and
  any other has the failed jobs of the runs behind its red checks run again (`red_runs`, `rerun_failed`). A re-run
  GitHub turns away with a 403 (no write access to actions) raises `Unpermitted`, with the run's page and the
  `gh run rerun` command a person runs, and the core asks a person once (core.permits). A 403 that says the run is
  still going ("This workflow is already running") raises `NotStarted` of kind `RUN_GOING` instead: the core asks
  nobody, counts no re-run and runs it again on a later pass, once the run has ended. A pull
  request whose required checks have all not reported yet is taken for one whose checks never started (a conflict)
  only when GitHub started no Actions run for it at that commit (`started`): a required check that needs the run's
  other jobs reports only once they end.
- Where GitHub's update would conflict and the core names the change's copies of main a board runtime made, GitHub
  brings it up to date in the clone `merged_tree` keeps (`update_echoes`): the commits that only copy main are taken
  out, the base's tip is merged in with each copy at the tip's version, and the merge is pushed to the pull request's
  branch while it is still at the head the core judged. A conflict over any other file pushes nothing and is named.
- What the main branch requires is read at its head on each pass (`main_checks`): each check's state, its GitHub
  Actions run and that run's jobs that did not pass. A run someone dispatched by hand is left out. A required check
  that never reported at the head (CI that does not run on a push to main) has the verdict it had on the pull request
  whose merge made the head, where that head's tree is main's and it holds main's commit before the merge, so its run
  checked main's exact tree (`from`, read with the commit's pull requests, its git commit and one compare, kept for
  the head once GitHub links the merge to its pull request; until then the next pass reads it again). Main's own report, once it comes, takes its place. The watch keeps a
  red on the ledger (core.mainline) and runs the failed jobs again once (`rerun_failed`, read and write access to
  actions; a token without it is turned away, and the red is real at once, its note naming the run's page and the
  command a person runs). `red_jobs` names what a change is red
  in, job by job, and `same_as_base` the files of a change that main's tip already holds with the same content (one
  compare for each head and tip).
- For an agent that may not push, the runner lands the commit the Reviewer passed (core.lander): GitHub pushes that
  commit, unchanged, from the runner's outbox to `land/<issue>` and opens the pull request as the connection's login
  (`land`). The token reaches git through its environment, never a command line. A commit that was the head of a closed
  pull request on the branch raises `Refused`, and a repository or commit it cannot use raises `ValueError`, each before
  any write. A push GitHub refuses because the token may not change a workflow file (an App without `workflows`, a
  token without the `workflow` scope) raises `Unpermitted`, naming the files and the `git push` and `gh pr create`
  commands a person runs. The core records it once, says it on the issue and asks a person once, and never pushes that
  commit again (core.lander, STK-4125). Any other refused push names GitHub's own reason, the `remote rejected` line.
- With `deploy_workflows`, a person's `ship` starts the repository's deploy workflow on its main branch (`deploy`,
  GitHub Actions' `workflow_dispatch`), only while that branch is at the commit the Shipper judged; at another, it
  raises `Refused` before any write. A failed read of that branch, or a 4xx on the dispatch, raises `NotStarted`, and
  the Shipper tries again; no answer or a 5xx may have started it, so it never does. The deploy's credentials stay in
  GitHub (core.shipper). A repository may list several workflows, each with the `paths` that choose it, its `inputs`
  (a literal, or a command's output) and the `environment` its deploy comes back from, required and its own in each:
  `workflows` names those a change's paths choose, `deploy` starts one by name, and `environment` names where each
  comes back, so the Shipper counts what each workflow shipped. `deploy` answers with the names of the inputs it sent
  and their `values`, which the Shipper reads only for ship.yml `deploy.nothing` and never records. A ship.yml `smoke` check that names a `workflow` is
  started with `run_workflow` and read with `workflow_run` until it concludes, by the run `id` it read first, never a
  run another check claimed (STK-3033). For ship.yml `deploy.steps`, `run_jobs` gives a deploy's run with its jobs and
  steps, `done` only once the run and every job of it ended; `in_flight` gives the runs of a deploy workflow that
  have not completed (`preflight.in_flight: wait`); and `rerun` runs the named jobs of a run again, with one request
  (`deploy.owed`)
  (STK-3458).

Until then, every write raises `WritesOff`, the one refusal (`base.refuse`): a board's through `Board` itself, every other
connection's from a call at the top of the write. Whether the watch's pass makes a board write is the core's to decide,
before it asks: one table of rows, `writes` in `lifecycle.yml`. Writing also needs a token that may write: comments on Multica; commit
statuses and pull requests on GitHub, contents for `land`, and contents and actions for `merges` and `deploy_workflows`, with read access to checks for `merges` and to administration unless a ruleset requires the merge check. Tokens stay in the environment or the vendor's own sign-in, never in a file.

For test boxes, GitHub also gives the files of a pull request's latest commit (`tree`), fetched into a clone of its
own beside the one the watch reads. Multica takes attached files (`comment_files`: each file to `/api/upload-file`, then the comment with its
`attachment_ids`), so a box verdict carries its frames and files. It also gives the images of an issue's latest comment that has some before a time
(`comment_images`: the comment's `attachments`, each from `/api/attachments/<id>/download`), so a train's issue carries
the frames a visual change's look saw.

Each module's docstring lists every event it emits and the data each carries.

## Write another connection

1. Implement `Board` or `Forge` from `base.py`. Give the class a `name`. A board subclasses `Board`, a forge subclasses
   `Forge`, and each declares what it offers, as the sections below say.
2. Turn each thing that happened into a `core.events.Event`. Use the kinds in `core/events.py` with the data
   `conformance.REQUIRED` lists. Anything else gets a kind of your own, named `<noun>.<verb>`.
3. Follow seven rules:
   - Return the window `[since, until)` oldest first, with timezone-aware times.
   - Keep the source's own id on each event (`<kind>:<id>`), so a second read is recognised and not recorded twice.
   - Use the ids people write in `people.yml` as actor ids: an email, a login, an agent's name.
   - Put `opened` (when the issue or change was filed at the source) on every event.
   - Write nothing unless the section says `writes: true`. A board that subclasses `Board` has this done for it: each
     write it defines refuses first. Any other connection calls `base.refuse(self, "<section>")` at the top of each
     write, which raises `base.WritesOff` until then. Raise `NotImplementedError` from a write your connection cannot
     do at all, and `base.NotAllowed` from one the source refuses this login, so the command can say who may make it.
   - Send writes with `http.Client.send`. It never retries a write the server may already have made, so an ask is
     never posted twice. Pass `idempotent=True` only for a write that is harmless to repeat, such as a status.
   - Never lose what a write made. A `file_issue` that filed the issue and then could not set its metadata raises
     `base.PartlyFiled` with the issue's key, so Mandately keeps the key, sets the metadata later with `set_metadata`,
     and never files that issue again.
   A forge's `link(ref)` is declared with a default: it returns the markdown link for a pull request, so an ask's
   sentences are clickable, and the reference as it is where there is none. A board's `link(key)` is part of its
   contract (below), and so is its
   `signature`, which the watch sets from `lifecycle.yml`: the last line of every comment, reply and wake the board
   posts for Mandately, so a person can tell them from a colleague's comment made from the same account.
4. Name the class in a module-level `ADAPTER`. The constructor's keyword arguments are the keys of its
   `connections.yml` section. Read tokens from the environment or the vendor's sign-in, never from that file.
   Raise `http.NotConnected` with what to set when something is missing.
5. Name what it needs in a module-level `NEEDS`, read through `needs.py` (below). `mand ready` checks each need where
   the watch runs, and `mand up` carries it into the stack's watch.
6. Test against recorded responses, not the live service. `tests/test_adapters.py` shows a fake transport. Your
   connection conforms when this passes:

   ```python
   from mandately.adapters.conformance import check_board   # or check_forge
   assert check_board(MyBoard(..., transport=recorded), since, until) == []
   ```

   Build the board with writes off. `check_board` runs the core checks, then the checks of each capability your board
   declares: each of its methods is there, each of its writes raises `WritesOff`, and its reads give their shapes. A
   capability declared without one of its methods fails with both names, as `declares the capability 'runs' but lacks
   rerun()`. A board that declares no capability passes on the core checks alone. `check_forge` does the same for a
   forge: the core checks, then each capability it declares, each write of one refusing while writes are off.
   `tests/test_board_contract.py` runs them against a small board and forge of each kind, Multica and GitHub.

The core never imports a connection, only `base.py`. A test fails if that changes.

### The board contract

A board is one contract, `Board` in `base.py`, in three parts. Mandately counts on all of it, so it never has to guess
what a board can do.

- **What every board does.** `name`, `writes` (true only with `writes: true` in its section), and the methods
  `events`, `history`, `current_run`, `open_steps`, `people`, `comment`, `link`, `issue` and `children`. A board with
  nothing for one of them answers empty: `link` gives the key as it is, and `issue` and `current_run` give None.
- **What every board declares, with a default.** `capabilities`, `signature`, `change_link`, `account`, `issue_prefix`,
  `workspace`, `server`, `truncated`, and the reads `statuses`, `estimate` and `usage`. Subclass `Board` and you have
  each default; set the ones your board knows.
- **Its capabilities.** Each is a small set of methods your board offers whole or leaves out whole. Name the ones it
  offers in `capabilities`, as Multica does with all seven:

| capability | what Mandately does with it | methods |
|---|---|---|
| `issues` | files asks, steps, incidents and plan items as issues, moves, closes and reopens them, sets their metadata and descriptions, replies under a comment, attaches files and reads a comment's images | `file_issue`, `file_step`, `set_metadata`, `close_issue`, `close_step`, `move_issue`, `reopen`, `set_description`, `resolve_comment`, `comment_files`, `comment_images`, `reply` |
| `projects` | reads and writes each project's `## Outcomes` block | `project_block`, `project_blocks`, `set_project_block` |
| `runs` | starts, reads and cancels your agents' runs, and finds the control issue by its tag | `wake`, `assign`, `task`, `queued_runs`, `cancel_run`, `rerun`, `runs_since`, `run_ends`, `run_issue`, `tagged` |
| `inbox` | keeps each person's board Inbox in step with the ledger | `with_token`, `inbox`, `archive`, `subscribers`, `unsubscribe`, `unassign` |
| `agents` | pushes your agent files, skills, repositories and Mandately's server to your board's agents, and lends seats | `agents`, `update_agent`, `create_agent`, `runtimes`, `skills`, `put_skill`, `repositories`, `add_repositories`, `mcp_servers`, `add_mcp_server`, `agent_mcp_servers`, `give_mcp_server` |
| `stream` | starts the watch's pass within seconds of a change on your board, and counts the changes the stream missed, a `push_missed` finding once they reach schedule.yml's `limits.push_missed`; the pass still reads `events` from its cursor | `stream` |
| `set_project` | puts a request whose filing lacked a project in the one the Planner's draft names | `set_project` |

Each method's docstring in `base.py` says what it gives and what it raises. Mandately asks `offers(board,
"runs")` before it calls a method of a capability, and leaves that work undone on a board without it: a board without
`issues` gets each ask as a comment, on one without `runs` Mandately starts no agent's run, one without `stream`
is read at the watch's cadence alone, and on one without `set_project` the Planner's run puts a request in its
project itself.

### The forge contract

A forge is one contract too, `Forge` in `base.py`, in the same three parts.

- **What every forge does.** `name`, `writes`, and the methods `events`, `open_changes`, `check` and `comment`.
- **What every forge declares, with a default.** `capabilities`, `repos`, `merges`, `check_context`, `check_kind`,
  `app`, `run_issue`, and the reads `link`, `files_url`, `estimate` and `usage`. Subclass `Forge` and you have each
  default; set the ones your forge knows.
- **Its capabilities.** Each is the methods one part of Mandately needs together, named after its first method. Name
  the ones your forge offers in `capabilities`. GitHub offers all but `rollback`:

| capability | what Mandately does with it | methods |
|---|---|---|
| `propose` | opens a pull request of one file, for the `propose` tool | `propose` |
| `propose_files` | opens one pull request of several files, from the page's rules editor | `propose_files` |
| `land` | opens a pull request of an agent's commit, for an agent that may not push | `land` |
| `tree` | puts a commit's files on a test box | `tree` |
| `merged_tree` | puts a change merged onto its base on a test box (`cloud.merged`) | `merged_tree` |
| `merge` | merges a change that passed, and brings one up to date with its base | `merge`, `update_branch` |
| `update_echoes` | brings a change up to date where it conflicts with its base only over copies of main's files a board runtime made | `update_echoes` |
| `behind` | reads whether bringing a change up to date would let it merge | `behind` |
| `started` | reads whether a change's checks started at its head, before a change with no checks reported is brought up to date | `started` |
| `unmet` | reads the required checks that are not green, at one head or several | `unmet`, `unmet_many` |
| `main_checks` | reads what main's required checks say at its head | `main_checks` |
| `failures` | tells an agent which step of a red check failed and how its log ends | `failures` |
| `red_jobs` | compares what a change is red in with what is red on main | `red_jobs` |
| `rerun_failed` | runs the failed jobs of a red run again, once | `rerun_failed`, `red_runs` |
| `deploy` | starts your own deploy on a `ship` | `deploy` |
| `workflows` | deploys one repository through several workflows, each to its own environment, in order | `workflows`, `environment`, `after` |
| `inputs` | reads what a deploy would be sent, before it starts | `inputs` |
| `run_workflow` | starts a check after a deploy and reads its run | `run_workflow`, `workflow_run` |
| `run_jobs` | reads a deploy's run job by job, for `deploy.steps` | `run_jobs` |
| `in_flight` | waits while a run of the deploy workflow is still in flight | `in_flight` |
| `rerun` | runs a deploy's owed jobs again | `rerun` |
| `deployment_run` | links a deployment to the run that made it | `deployment_run` |
| `rollback` | starts your own rollback on a `rollback` | `rollback` |
| `last_deploys` | learns what each repository last shipped, when the watch starts | `last_deploys` |
| `past_reverts` | reads each repository's reverts of the 30 days before the watch's window back, once | `past_reverts` |
| `same_as_base` | leaves out of the merge check the files main already holds as they are | `same_as_base` |
| `sizes` | holds a change whose files are larger than `max_blob` | `sizes` |
| `patches` | reads the diff of a file the forge listed without one, to check a consent's keys | `patches` |

Mandately asks the same `offers(forge, "merge")` before it calls a method of a capability, and leaves that work undone
on a forge without it: a forge without `merge` merges nothing, and one without `rollback` gets a comment naming the
commit to roll back to by hand. A board's capability names and a forge's are never the same.

### What a connection needs

A connection declares what it needs on the machine that runs it in `NEEDS`, beside `ADAPTER` and `SETTINGS`. Each
entry is one of three (`needs.py`):

| entry | what it names | what `mand ready` checks |
|---|---|---|
| `needs.Permission(name, level, calls)` | a GitHub App permission (`deployments`, `issues`, `checks`...) at `read` or `write`, and each API call that uses it: `GET /repos/{repo}/deployments`, or `graphql repository.deployments` for a field of a GraphQL query | the App's permissions as GitHub gives them with its token, or a classic token's scopes; a fine-grained token's are unread |
| `needs.Variable(name)` | a variable it reads, or with `setting` the one a section's key names, which must start with `prefix` | that it holds a value where the watch runs |
| `needs.File(variable, default, pair)` | a file whose path a variable names, else `default`, with the file `pair` names beside it | that both are files where the watch runs |

Each takes `when`, a test of the section, for a need that only some settings use: a write permission with
`writes: true`, `deployments` with `deploys: deployments`. A need with `required=False` is declared but never missing,
for a read the connection works around or a write only a person starts. Where the watch runs is this machine, or the
stack's watch when `mand up` set one up here.

`mand up` gives the stack's watch each variable and file a connection your rules turn on declares, from the tokens file
into `connections.env`. Once a team's `keys.yml` names holders of its own, each needs a row there that says who holds
it, such as `SENTRY_AUTH_TOKEN: {held_by: stack:mandately}`, and the rules are refused until it has one. A need with
`stack=True` is the stack's own, such as the git connection's App and token: Mandately's own rows hold it. Every git call
over https asks one credential helper, `gitcred.py`; a connection that runs git hands it its own token through
`gitcred.env`, never a header or a URL. Git starts the helper as a process of its own, with the same Python and
the same Mandately package as the connection, installed or run from a checkout (`gitcred.helper`).

`tests/test_needs.py` reads `github.py` and fails on an API call no `Permission` names, and on a named call it no longer
makes. So a new call that needs a new permission fails in CI, not on a team's machine. A connection to another API
can use the same guard.

## The alerts source

An alerts source tells Mandately which alerts fire, so each becomes an incident with its issue on the board (core
`incidents.py`). It reads, and one may also resolve an alert where it fired. Three ship today:

| kind | reads | keys in `.mandately/connections.yml`, section `alerts` | token |
|---|---|---|---|
| `grafana` | the alert rules firing now (`/api/prometheus/grafana/api/v1/rules`), and those that fired and cleared between two passes (`/api/v1/rules/history`) | optional `url`, `key_labels` | `GRAFANA_TOKEN`, with `GRAFANA_URL` beside it |
| `sentry` | the unresolved issues in one environment that Sentry calls new, regressed or escalating (`/api/0/organizations/<org>/issues/`, with each issue's activity for when it regressed), and those that began and were resolved between two passes | `org`; optional `url`, `environment`, `projects`, `since` | `SENTRY_AUTH_TOKEN`, with `SENTRY_URL` beside it, else sentry.io; optional `SENTRY_RESOLVE_TOKEN`, to resolve the issue of an incident closed as done |
| `probe` | each public address that fails its probe `tries` times in a row in one pass; nothing between two passes | `probes`; optional `control`, `tries`, `timeout` | none |

The section's other keys, `project`, `triage`, `resolve_after`, `metadata`, `down_after`, `reask_min`, `reopen_min`,
`refire_new_h` and `max_open`, are the core's: where each incident's issue is filed, the triage guide its note names,
how many quiet passes stop it, the metadata on its issue, and how often an alert reaches a person
(`docs/integrations/alerts.md`). A source keeps no count between reads: the core keeps them on the ledger. Filing
the issue is the board's write `file_issue`, so it needs the board's `writes: true`.

### Write another alerts source

1. Implement `Alerts` from `base.py`: `name`, `firing()` and `cleared(since, until)`.
2. Give each alert a stable `key`: its rule and the labels that tell its instances apart, never a time. The same
   alert keeps its key from one read to the next, and a new firing of it gives a new `started`.
3. `firing()` returns a `Reading`: the alerts firing now, and how many rules the source evaluated to say so. A read of
   0 rules is empty, and Mandately never takes an empty read to mean an alert stopped.
4. Raise when a read fails. Never return an empty list for a source you could not reach.
5. `cleared(since, until)` returns the alerts that fired and stopped inside the window, oldest first, each with its
   `ended`: those a pass every minute never sees firing. A source that sees only the moment it reads, like a probe,
   sets `between = False` and returns an empty list.
   A source that can resolve an alert where it fired sets `resolves = True` and offers `resolve(key)`, which returns
   how it resolved it and raises when it could not. Mandately calls it once an alert's incident closes as done, and
   again on each pass while it fails. Give that write a token of its own, never the read token.
6. Name the class in `ADAPTER` and the keys of its own in `SETTINGS`, as for a connection. Read the token from the
   environment, paired with its host.
7. Test against recorded responses. Your source conforms when this passes, over a window in which an alert fired
   and cleared (any window, for a source with `between = False`):

   ```python
   from mandately.adapters.conformance import check_alerts
   assert check_alerts(MyAlerts(..., transport=recorded), since, until) == []
   ```

## The spend source

A spend source gives a provider's bill, so a budget in `prices.yml` `caps` counts what was spent there (core
`spend.py`). Where the provider holds a spending limit, it also sets that limit to the budget's month cap. Two more
give estimates of your own, which no budget counts. 13 ship today:

| kind | reads and writes | keys in `.mandately/connections.yml`, section `spend` | token |
|---|---|---|---|
| `openrouter` | each key's spend this UTC month so far, with its limit (`GET /keys`); a key's limit, starting again each month (`PATCH /keys/{hash}`) | `budgets` (budget to key name), optional `url`, `writes` | `OPENROUTER_PROVISIONING_KEY`, with `OPENROUTER_API_URL` beside it, else openrouter.ai |
| `github_actions` | what GitHub bills each organization for Actions each UTC day, after the free minutes, with its `minutes` and `gross` (`GET /organizations/{org}/settings/billing/usage`); no limit | `budgets` (budget to organization) | `GITHUB_TOKEN` or `GH_TOKEN`, with `GITHUB_API_URL` beside it, else github.com |
| `aws_costs` | each account's cost each UTC day, what it is billed after credits and refunds (or before them, `count: usage`), with its `usage`, `billed` and, for one account, `bedrock`, in one daily Cost Explorer request (`GetCostAndUsage`, $0.01 a request); no limit | `budgets` (budget to 12-digit account), `count` | `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, optional `AWS_SESSION_TOKEN`, for Cost Explorer only |
| `hetzner_costs` | each project's cost each UTC day, estimated from its servers, primary IPs and images at Hetzner's price list, each whole day written once (`GET /pricing`, `/servers`, `/primary_ips`, `/images`); no limit | `budgets` (budget to project), optional `tokens` (project to the variable that holds its token) | `HCLOUD_TOKEN`, or a variable starting `HCLOUD_TOKEN_` that `tokens` names, for api.hetzner.cloud only |
| `portkey` | each virtual key's cost each UTC month, in cents (`GET /virtual-keys`, `GET /analytics/graphs/cost`); a virtual key's budget limit in whole dollars, starting again each month (`PUT /virtual-keys/{slug}`) | `budgets` (budget to virtual key name), optional `workspace`, `url`, `writes` | `PORTKEY_ADMIN_KEY`, with `PORTKEY_API_URL` beside it, else api.portkey.ai |
| `litellm` | each key's spend each UTC month from the proxy's daily activity, with its budget (`GET /key/list`, `GET /user/daily/activity`); a key's budget, starting again on the 1st (`POST /key/update`, `budget_duration: 30d`) | `budgets` (budget to key alias), optional `url`, `writes` | `LITELLM_ADMIN_KEY`, with `LITELLM_API_URL`, the proxy's address |
| `azure_openai` | each Azure OpenAI resource's cost each UTC day, from Cost Management (`POST .../Microsoft.CostManagement/query`, daily), every resource listed (`GET .../Microsoft.CognitiveServices/accounts`); no limit | `budgets` (budget to resource name), `subscription`, optional `currency` | `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET`, a service principal's, for login.microsoftonline.com and management.azure.com only |
| `azure_costs` | each Azure subscription's cost each UTC day, from Cost Management (`POST .../Microsoft.CostManagement/query`, daily, grouped by service and resource group), with each service and resource group's cost and each part `parts` names; no limit | `budgets` (budget to subscription), optional `currency`, `parts`, `streak` | `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET`, a service principal's with Cost Management Reader, for login.microsoftonline.com and management.azure.com only |
| `anthropic` | each workspace's cost each UTC day, from the Admin API cost report (`GET /v1/organizations/cost_report`, by workspace), every workspace listed; no limit | `budgets` (budget to workspace name) | `ANTHROPIC_ADMIN_KEY`, an Admin API key, for api.anthropic.com only |
| `openai` | each API key's cost each UTC day, from the organization costs API (`GET /v1/organization/costs`, by line item), each day's lines split by that day's tokens of each key (`GET /v1/organization/usage/completions`, by key and model), every key of every project listed; what no key's tokens explain bills `unsplit`; no limit | `budgets` (budget to key name) | `OPENAI_ADMIN_KEY`, an Admin API key, for api.openai.com only |
| `gcp_costs` | each group of Google Cloud services' cost each UTC usage day, after credits, with its `gross`, from the Cloud Billing export in one BigQuery query a read (`POST /bigquery/v2/projects/{project}/queries`); the groups by regular expression, every other service as `google_cloud`; no limit | `budgets` (budget to key), `table`, optional `services` (key to expression), `currency` | `GCP_BILLING_CREDENTIALS`, the path to a service account's JSON key (else `~/.config/mandately/gcp-billing.json`), which signs its token request to oauth2.googleapis.com, the token for bigquery.googleapis.com only |
| `postgres_costs` | an estimate per key and UTC day, from a query of your rules on each Postgres database you name, in a read-only transaction; never a bill, no limit | `databases` (name to the variable that holds its address), `query`, optional `leave_out`, `currency` | `DATABASE_URL`, or a variable starting `DATABASE_URL_` that `databases` names: a postgresql:// URL |
| `github_ci` | each whole UTC day's CI jobs: on each of your own runners, their jobs and hours; on GitHub's, their jobs and billed minutes by workflow (`GET /repos/{repo}/actions/runs`, `.../runs/{id}/jobs`); measures with no price, no limit | `repos`, optional `runners` (name to the start of its jobs' labels) | the GitHub App's, as the git connection's, else `GITHUB_TOKEN` or `GH_TOKEN`, with `GITHUB_API_URL` beside it, else github.com |

The day's spend reading writes every bill a source returns as a `spend` row in the bill's currency. A budget counts
the row when it names the key and the bill is in the currency of `prices.yml`. The reading then lowers each named
key's limit to the cap where it has none or a higher one. Setting a limit needs `writes: true` in the section and on
the board. Portkey holds whole dollars, so its limit is the cap rounded down. GitHub, AWS, Hetzner, Azure, Google Cloud
and the Anthropic and OpenAI Admin APIs hold no limit Mandately may set (`limits = False`): a budget past its cap there
shows on `mand health` and asks the owner, and nothing at the provider stops the spend. `mand watch` builds each source
in the section, one or a list, and passes them to the reading on its first pass each UTC day.

### Write another spend source

1. Implement `Spend` from `base.py`: `name`, `budgets`, `usage(since, until)` and `set_limit(key, amount)`. Subclass
   `usage.Source` for the parts every source shares. Its `_source` checks `budgets` and keeps the clock. `_key` and
   `_hosted` read the token beside its server. `usage.words` names each key, and `_one_each` refuses a budget that
   names a word two keys share. `_limit_key` comes before a limit is set, and `_pages` and `_read` page a list.
2. Return one `Bill` per key and period, with the period the provider can say, in its own currency. A provider that
   reports days sets `period = "day"` on the class and gives one bill per key and UTC day, from its midnight; the
   budget's month is the sum of its days. A provider with running totals only gives the month so far. A later read of
   a period gives its amount again, never a second bill. A provider that prices past days at today's prices, as
   Hetzner's estimate does from today's inventory, also sets `reprices = True`, and each whole day is written once.
   Measures beside the cost, such as minutes, go in the bill's `parts`, by name.
3. Raise when a read fails. Never return an empty list for a provider you could not reach.
4. In `set_limit`, call `base.refuse(self, "spend")` first, which raises `base.WritesOff` until `writes: true`, and
   raise `ValueError`, before any write, for a key the
   provider does not have. Set the limit to start again each UTC month, and return the limit the provider now holds.
   A provider with no spending limit sets `limits = False` and `no_limit`, the reason, on the class: its `set_limit`
   (`usage.Source`'s) raises `NotImplementedError`,
   its bills carry no `limit`, and Mandately never asks it to set one. A provider that holds whole amounts only sets
   `limit_step` (Portkey: 1) and sets the step at or below the amount asked, never above it.
5. Name the class in `ADAPTER` and the keys of its own in `SETTINGS`. Read the token from the environment, paired with
   its host.
6. A source of estimates of your own, never a bill, sets `estimates = True` and `limits = False`, with empty
   `budgets`. Its bills are written as estimate rows no budget counts, and a measure with no price gives `cost` None
   with its `parts`. One whose past days never change, as CI's jobs, also sets `final = True` and gives whole UTC days
   only: it is read from the day after the newest it gave.
7. Test against recorded responses, never the live provider: a live call is spend. Your source conforms when this
   passes, over a window in which the provider billed `key`:

   ```python
   from mandately.adapters.conformance import check_spend
   assert check_spend(lambda writes: MySpend(writes=writes, transport=recorded), since, until, key) == []
   ```

## Notices to a team chat

A team chat takes the notices that need a person now: an ask, an incident opened or resolved, the watch or a scheduled
job gone silent, a budget past its cap (core `notify.py`). Each is posted once, as the rules in the section's `rules`
say, outside its quiet hours. Two ship today:

| kind | posts | keys in `.mandately/connections.yml`, section `notify` | the webhook's address |
|---|---|---|---|
| `slack` | one message per notice to an incoming webhook (`POST https://hooks.slack.com/services/...`), its text escaped as Slack reads it | optional `webhook`, `writes` | `SLACK_WEBHOOK_URL`, or a variable starting `SLACK_WEBHOOK` that `webhook` names |
| `googlechat` | one message per notice to a space's webhook (`POST https://chat.googleapis.com/v1/spaces/.../messages`) | optional `webhook`, `writes` | `GOOGLE_CHAT_WEBHOOK_URL`, or a variable starting `GOOGLE_CHAT_` that `webhook` names |

The section's other keys, `link`, `quiet` and `rules`, are the core's: the board's address of an issue, the quiet hours
and which notices are posted or held. A webhook's address is its credential, so it is read on the machine, posted to
only at the chat's own host, and never shown in a message or an error. Each push is one request with no retry inside
it. A notice the chat did not take is tried again on the next pass and shows on `mand health` until it goes. After a
chat gives no answer, the pass posts nothing more to it, so a chat that is down costs a pass one wait.

### Write another team chat

1. Implement `Notify` from `base.py`: `name`, `writes` and `push(notice)`. A `Notice` has its text, the key of the issue
   it is about (`ref`) and the address that opens it (`link`).
2. Send one message per notice, with its text cut at `base.NOTICE_MOST` characters and its link back to the board.
3. Call `base.refuse(self, "notify")` first in `push`, which raises `base.WritesOff` until `writes: true`. Raise
   `base.NoAnswer` when the chat gave no answer, and any other error when
   it refused the message. Never retry inside `push`, and never return as if it went.
4. Read the address or the token from a variable on the machine, which the section may name, and post only to the
   chat's own host. Keep it out of every message, error and `repr`. `webhook.py` does all of this for a chat's incoming
   webhook: subclass `Webhook` and give its host, path and variable.
5. Name the class in `ADAPTER`, its keys in `SETTINGS`, and the variable it reads in `NEEDS`:
   `needs.Variable(<its default>, setting="webhook", prefix=<its prefix>)`, as `slack.py` does.
6. Test against recorded answers, never the live chat. `make(writes, fails)` builds your chat with writes off or on,
   against a stand-in that refuses each message when `fails`; `sent()` gives the bodies the stand-in took. Your chat
   conforms when this passes:

   ```python
   from mandately.adapters.conformance import check_notify
   assert check_notify(lambda writes, fails: MyChat(writes=writes, transport=hook.answer(fails)), hook.sent, URL) == []
   ```

## Where the ledger lives

The ledger is one SQLite file on the team's machine by default (`core.ledger.SQLiteLedger`), and that needs nothing
else installed. A hosted or shared install can keep it in Postgres instead (`postgres.PostgresLedger`), with the same
tables, the same schema version and the same hash chain:

```bash
pip install 'mandately[postgres]'   # psycopg 3; SQLite needs no extra
```

```python
from mandately.adapters.base import offers
from mandately.adapters.postgres import PostgresLedger, copy_from_sqlite
from mandately.core.ledger import SQLiteLedger

led = PostgresLedger("postgresql://mandately@db.example/mandately")
copy_from_sqlite(SQLiteLedger(".mandately/ledger.db"), led)   # into an empty ledger only
```

The copy keeps every row, transition, `seq`, hash, erased entry, cursor and mark as it was, in one transaction. It
never re-links the chain, so `evidence.chain.verify` gives the same answer on the copy as on the original. To keep
several ledgers in one database, give each its own schema: add `options=-csearch_path=<schema>` to the connection
string.

`mand` keeps its ledger here when `MANDATELY_LEDGER_URL` names the database: every verb opens the ledger through
`cli/local.py` `open_ledger`, and the first `mand watch`, `mand schedule` or `mand upgrade --apply` copies the state
folder's `ledger.db` into an empty Postgres ledger, once, and keeps the file.

### Write another store

1. Implement the `Ledger` contract in `core/ledger.py`: `put`, `get`, `rows`, `record`, `transitions`, `chain`,
   `erase`, `cursor`, `set_cursor`, `marks` and `set_mark`. A test in `tests/test_ledger_contract.py` reads the members
   from the protocol and fails for a store that lacks one.
2. Store the values exactly as `SQLiteLedger` does. Times are UTC ISO 8601 strings, compared in byte order, and JSON
   objects are written with sorted keys. Then `rows(since=...)` and `transitions(since=...)` select the same entries
   in every store.
3. In `record`, read the last hash and append the new transition in one locked write, linked with `evidence.chain.link`.
   Two writers at once then wait for each other, so the chain never forks. A repeat of the same row, event and state
   returns `False` and uses no `seq`.
4. Keep `seq` as the order transitions were recorded in. `chain()` returns them in that order, with an
   `evidence.chain.Erased` entry for each one retention removed.
5. In `erase`, move each removed transition's `seq` and hash to an `erased` table and append the erasure record, in
   the same locked write as `record`. The last link is then the last entry's hash, kept or erased alike.
6. Run the contract tests against it: add your store to the `store` fixture in `tests/test_ledger_contract.py`. Both
   stores that ship pass the same tests. The Postgres leg runs when `MANDATELY_TEST_POSTGRES_DSN` names a database,
   and skips without it.

## Who runs the schedule

The schedule (`schedule.yml`, `core/schedule.py`) names every job Mandately runs again and again. A scheduler runs
them. Two ship today:

| scheduler | runs the jobs | needs |
|---|---|---|
| `queue` (`core/queue.py`), the default | on this machine, one at a time, while `mand schedule` runs | nothing beyond Mandately |
| `hatchet` (`hatchet.py`) | as Hatchet workflows, one per job on its cron, at most one run of a job at a time | `pip install 'mandately[hatchet]'` and a Hatchet server |

Both keep each job's last run on the ledger, as a mark beside the cursors: the due time it ran for, when it started
and finished, and its exit code. So a job runs once per due time whichever scheduler runs it, and a run whose process
stopped midway shows as unfinished. To see them, run `mand schedule --list`.

### Write another scheduler

1. Implement `Scheduler` from `base.py`: `name`, `start`, `fire`, `runs` and `serve`.
2. In `start`, take `core.schedule.load`'s jobs and set each runnable one on its cadence: `core.schedule.cron` gives
   its five cron fields. Leave out a `later` job, which has no command yet, and a `with` job, which its host's pass
   does.
3. When a job's time comes, call `core.queue.fire` with the job and its due time, `core.schedule.last_due`. It skips a
   due time that already ran, keeps the run on the ledger and returns `done`, `failed` or `skipped`. Never run the
   command another way.
4. Take the command runner and the ledger as arguments, so a test can pass its own. A scheduler that runs jobs on
   threads of its own takes a function that opens the ledger, since a SQLite connection stays on its thread.
5. Import the vendor's library inside the class, never at the top of the module, so `import mandately` works without
   it. Add the library as an optional extra in `pyproject.toml`.
6. Test against a stand-in for the vendor's client. Your scheduler conforms when this passes:

   ```python
   from mandately.adapters.conformance import check_scheduler
   assert check_scheduler(lambda ledger, run: MyScheduler(ledger, run, client=fake)) == []
   ```

## Where test boxes run

A cloud starts the test boxes the Minter checks a change on (`core/minter.py`), and deletes them after. It also makes
each person's own box (`core/personal.py`), and stops and starts it by that person's hours. Three ship today, each a
cloud account's machines (`Machines` in `base.py`) that `machines.MachineCloud` reaches over SSH:

| kind | makes, reads, stops, starts and deletes | keys in `.mandately/connections.yml`, section `cloud` | credentials |
|---|---|---|---|
| `hetzner` | servers (`POST`, `GET` and `DELETE /servers`, the `shutdown` and `poweron` actions), with the box key as a project SSH key | optional `type`, `location`, `image`, `firewall`, `network`, `address`, `writes` | `HCLOUD_TOKEN` |
| `aws` | EC2 instances (`RunInstances` with a client token, `DescribeInstances`, `StopInstances`, `StartInstances`, `TerminateInstances`), signed with Signature Version 4 | `region`, optional `type`, `image`, `subnet`, `security_group`, `address`, `disk_gb`, `writes` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, optional `AWS_SESSION_TOKEN` |
| `azure` | virtual machines in one resource group, each with its network interface, public address and disk deleted with it; stopped by `deallocate` | `subscription`, `resource_group`, `location`, `subnet`, optional `size`, `image`, `address`, `disk_gb`, `writes` | `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` |

Every box carries its cost tag (`base.COST`) and its until (`base.UNTIL`) as labels, so the Minter's box rows are the
same whichever cloud made the box, and a box past its until is deleted through its cloud. A person's own box carries
`base.KEEP` too: the Minter never deletes it, and on AWS it stops when it powers itself off. SSH uses the key in
`MANDATELY_BOX_KEY`, else `~/.ssh/mandately_boxes`, and keeps each box's host key from the first call. A cloud goes in
the `cloud:` section of `.mandately/connections.yml`, with `writes: true` before it starts anything.

### Write another cloud

The short way is a cloud account's machines:

1. Implement `Machines` from `base.py`: `name`, `writes`, `make`, `machine`, `machines`, `stop`, `start` and `delete`.
   Check the labels with `base.tags` in `make`, before anything is asked: it refuses labels without the cost tag or an
   until.
2. In `make`, ask for the machine with the labels as the cloud's own labels or tags, the user data as the script it runs
   once as root at its first boot, and the SSH key for root where the cloud takes one. Return its id at once.
3. Give each machine its state (`STARTING`, `RUNNING`, `STOPPING`, `STOPPED`, `GONE`) and, once it has one, the address
   SSH reaches. `stop` keeps the disk; `MachineCloud` asks it only of a running machine, and `start` only of a stopped
   one.
4. Call `base.refuse(self, "cloud")` first in `make`, `stop`, `start` and `delete`, which raises `base.WritesOff` until
   writes are on. Raise `base.NotAllowed` for a refusal or an
   account limit (`machines.not_allowed`). A capacity refusal moves on to the next size or place you were given
   (`machines.first_free` does both in `make`).
5. Wrap it in `machines.MachineCloud`, name that class in `ADAPTER` and its settings in `SETTINGS`. Name each variable
   its credentials are read from in `NEEDS`, with `machines.BOX_KEY`, as `hetzner.py` does.
6. Test against recorded responses, never a live account. `tests/test_clouds.py` shows a stand-in for each of the
   three, and a stand-in `ssh`. Your machines conform when this passes:

   ```python
   from mandately.adapters.conformance import check_machines
   assert check_machines(lambda writes: MyMachines(writes=writes, transport=recorded)) == []
   ```

A cloud that reaches its boxes another way implements `Cloud` itself:

1. Implement `Cloud` from `base.py`: `name`, `create`, `run`, `put`, `files`, `get`, `stop`, `start`, `delete` and
   `boxes`.
2. Give each box a work folder. `run`, `put`, `files` and `get` take their paths relative to it.
3. Return from every call in seconds: the watch runs the Minter each minute. In `create`, ask for the machine with
   the labels you are given and a startup script it runs once, as root, when it boots. Return its id at once, before
   it has booted.
4. Until the box has booted and its startup script finished, raise `base.NotReady` from `run`, `put`, `files` and
   `get`. When the script fails, delete the machine, and raise `base.BoxLost` with its output.
5. In `run`, close standard input and stop the script at its timeout, with exit 124. Return a `base.Ran` with the exit
   code and the output, standard output and standard error together. A process the script starts with `setsid`, its
   output sent elsewhere, keeps running after `run` returns: that is how the Minter's long steps run.
6. Raise `base.BoxLost` for a call about a box that is gone. Treat a delete of such a box as done.
   `stop` keeps the disk, so `start` brings the box back as it was. Each counts once: a stopped box is stopped, a
   running one started. Raise `base.NotReady` for a box between states, and from `run`, `put`, `files` and `get` while
   stopped.
7. List boxes by label in `boxes`, each with its `created` time: that is how a restart finds the boxes it left.
8. Write nothing until the section says `writes: true`: `create`, `run`, `put`, `stop`, `start` and `delete` call
   `base.refuse(self, "cloud")` first, which raises `base.WritesOff` until then. Raise `base.NotAllowed` when the
   account refuses them.
9. Name the class in a module-level `ADAPTER`, and its settings in `SETTINGS`. Mandately keeps `compose`, `web`,
   `env_file`, `idle_hours`, `max_hours` and `max_boxes` for itself; every other key of the section goes to your
   class. Read the token from the environment, never from that file.
10. Test against a stand-in for the provider, never a live account. `tests/fake_cloud.py` keeps each box as a folder
    on the machine. Your cloud conforms when this passes:

    ```python
    from mandately.adapters.conformance import check_cloud
    assert check_cloud(lambda writes: MyCloud(writes=writes, transport=recorded)) == []
    ```

## A tool call that waits for a person

An approvals source puts one tool call an agent wants to make before a person, and reads their answer before the call
runs. The contract follows HumanLayer's shape (its `FunctionCall` and `FunctionCallStatus`), and two of its rules come
from Microsoft's Agent Governance Toolkit (`docs/integrations/other-tools-formats.md`). None ships yet, only the contract and its check:
HumanLayer is the first to write.

### Write another approvals source

1. Implement `Approvals` from `base.py`: `name`, `request(call)` and `answer(call)`. A `ToolCall` is the run, the
   call's own id, the tool (`fn`) and its arguments (`kwargs`), exactly as the agent would call it.
2. Return an `Answer` bound to the call: its `call` is the call's id and its `digest` is `ToolCall.digest`, the SHA-256
   of the tool and its arguments. A yes then holds only for those arguments: `base.allows` says no to the same id with
   others.
3. `request` asked again with the same id and the same digest returns where that call stands, and asks nobody twice.
   With the same id and another digest, it raises `ValueError` before any write: one id is one call.
4. No answer is never a yes. `approved` stays None, and `responded_at` empty, until a person answers. A no carries the
   person's `comment`, and `by` names who answered, as an actor id.
5. `answer` returns None for an id never asked. A second connection to the same service reads the same answer.
6. Write nothing until writes are on (`writes: true`): `request` calls `base.refuse(self, "<section>")` first, which
   raises `base.WritesOff` until then. Read the token
   from the environment or the vendor's sign-in, never from a file.
7. Test against a stand-in for the service, never a live account. `make(writes)` builds your source with writes off
   or on, and `respond(call, approved, comment, option)` answers a call in the stand-in as a person would. Your source
   conforms when this passes:

   ```python
   from mandately.adapters.conformance import check_approvals
   assert check_approvals(lambda writes: MyApprovals(writes=writes, transport=recorded), recorded.respond) == []
   ```
