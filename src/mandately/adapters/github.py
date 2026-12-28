# SPDX-License-Identifier: Apache-2.0
"""GitHub: pull requests into each repository's default branch, commits that reached it without one, the open pull
requests the merge check is for, and, once writes are on, the merge check itself: a check run when the connection is a
GitHub App, a commit status otherwise.

Connection (`.mandately/connections.yml`, section `git`, kind `github`; these keys and no others):
    repos          [owner/name, ...] (required)
    issue_prefix   the board's issue key prefix ("WX"): a pull request naming WX-12 in its title, branch or description
                   links to that issue. Without it, a key is read from the title and description only.
    api            the API root; default https://api.github.com (GitHub Enterprise: https://<host>/api/v3). The token
                   must be that host's: GITHUB_API_URL names the host of GITHUB_TOKEN or GH_TOKEN (github.com when
                   unset), and the gh login is asked for that host's own token; a mismatch stops the connection
    agent_markers  words that, in a commit's co-author line, mark the commit as an agent's work; default
                   AGENT_MARKERS below. List every tool that writes your code (`mand init` asks), plus any bot.
    deploys        what counts as a deploy: `deployments` (GitHub deployments, the default), `releases` (published
                   releases, not drafts or pre-releases), `workflow` (runs of the GitHub Actions workflows `workflows`
                   names) or `none`
    environments   the deployment environments that are deploys; default [production], any case
    workflows      with `deploys: workflow`, the workflows whose runs on the default branch are deploys, each by its
                   name or its file ([deploy] or [deploy.yml]), any case; default the files `deploy_workflows` names
                   for each repository, so a workflow Mandately starts is not named twice
    writes         true to post the merge check (the rules-on week); default false, and `check`, `comment`,
                   `propose`, `land`, `merge`, `update_branch` and `deploy` raise WritesOff
    check_context  the merge check's name on a pull request, which branch protection can require; default
                   mandately/merge-check
    merges         how the Integrator merges a change whose merge check passed: `squash`, `merge` or `rebase`;
                   default false, and Mandately merges nothing (a team that merges its own way keeps doing so)
    deploy_workflows  {owner/name: workflow file}: the GitHub Actions workflow that deploys each repository, started
                   by `workflow_dispatch` at its default branch once a person says `ship`; default none. A repository
                   may map a list instead, one entry per workflow (STK-3033): `workflow`, the `paths` that choose it
                   (path patterns; an entry without them takes the rest), the `inputs` it is started with (each a
                   literal, `{sha}` in it the commit, or `{run: <command>}`, a team script's output) and the
                   `environment` its deploy comes back from, which each entry of a list of more than one names, each
                   its own
The token is a GitHub App's, when MANDATELY_GITHUB_APP_ID and MANDATELY_GITHUB_APP_KEY (the path to its private key,
readable by this user only, and by the stack's user, uid 10001, through an ACL entry: `shared_with`) are set, with
MANDATELY_GITHUB_APP_INSTALLATION when the App has more than one; it has a rate limit of its own, so a team whose token
is shared (with CI, with people's own `gh`) gives Mandately an App.
Else GITHUB_TOKEN, else GH_TOKEN, else `gh auth token --hostname <api's host>`. A token and its host come from the
machine together, never from the repository. Reading needs read access to the repositories' contents, issues, pull
requests and metadata, to deployments for `deploys: deployments` (the default), and to actions for `deploys: workflow`;
with writes on, also write access to commit statuses and pull requests, and an App's to checks. The token is never
written anywhere. `NEEDS`, near the end of this module, names the permission each API call uses (adapters/needs.py,
STK-3224), and `mand ready` checks them against the App's.

What becomes an event (kind, data), the default branch only:
    a pull request opened              pr.opened   repo, number, title, branch, paths, issue, issue_from, author,
                                                   author_type
    an open pull request's head        pr.head     repo, number, sha, dated (pushed, seen): at its branch's latest
                                                   push, from the repository's events, when that push made it the
                                                   head, else when a pass first saw it (GitHub keeps no push time on
                                                   a commit); a `go` given before it is for an older commit
    a review submitted                 pr.review   repo, number, state (approved, changes_requested, commented,
                                                   dismissed), review_id, commit_id (the head it reviewed)
    a review dismissed later           pr.review   the same, state dismissed, at the time it was dismissed
    a comment on the conversation      pr.comment  repo, number, text, edited (changed after it was posted)
    merged                             pr.merged   repo, number, title, paths, merged_by, sha (the merge commit), head
                                                   (the last commit of the pull request), issue, issue_from, author,
                                                   author_type, fixes_incident (below)
    closed without merging             pr.closed   repo, number
    a commit no pull request brought   push.main   repo, sha, title, paths, issue, issue_from, author, author_type,
                                                   pushed_by (the login GitHub says pushed it, when it can say),
                                                   fixes_incident (below)
    a deploy that finished             deploy.finished  repo, environment, sha, state (success, failure, error), via
                                                   (deployment, release, workflow), tag, workflow, previous_sha,
                                                   direction, commits, commits_truncated, run
    a change undone by a later one     change.reverted  repo, reverted_sha, by, by_sha
Every event also carries `opened`, when its pull request (or direct commit, deployment, release or run) was opened. A
pull request is `<owner>/<name>#<number>`; a direct commit `<owner>/<name>@<sha, 12>`; a deploy
`<owner>/<name>/deployments/<id>`, `<owner>/<name>/releases/<tag>` or `<owner>/<name>/actions/runs/<id>`. `paths` holds
a renamed file's old path too, so a sensitive path cannot leave by a rename. `labels` on pr.opened and pr.merged are the
pull request's label names. `fixes_incident` names the incidents a `Fixes-Incident: <incident>` trailer names
(`FIXES_INCIDENT`): in a merged pull request's commits' messages or its description (a squash's message is made of one
of them), or in a direct commit's message; the change it is on is that incident's fix (core.incidents `named`).
`issue_from` says where the issue key was found (title, branch, run or body): a key only in the body carries no class or
approval in the core. `run` is an agent's branch in Multica's shape, `agent/<agent>/<the
last 12 characters of its run id>`, whose issue the board's runs name (`run_issue`, STK-3065): whoever connects both
sets it to the board's `run_issue`, so the owner's `go` on that issue counts though the pull request's title names no
key. An approval holds for the commit it reviewed (`commit_id`); the merge check compares it with the head the change
has now (`open_changes` `sha`) or had when it merged (`head`).

Deploys: each GitHub deployment to one of `environments` that reached a final state, at that state's time (every one,
even several of one commit from one workflow run), or each published release, or each completed run of one of
`workflows` on the default branch (STK-3104), at the time it finished, with its conclusion as the state: success,
failure, error for timed_out and startup_failure; a run cancelled, skipped or waiting for approval is no deploy. A run
started again counts once, at its latest attempt (its event id names the attempt, so the watch records the new one). Its
`environment` is the one `deploy_workflows` names for that workflow, else the workflow's name, so each workflow is a
stream of its own and a deploy the Shipper started comes back to it; `workflow` is the workflow's file. `previous_sha`
is the commit of the last successful deploy to the same environment before it, looked for up to LOOKBACK before the
window; `direction` is GitHub's compare of the two (ahead, behind for a rollback, identical for a repeat, diverged) and
`commits` what it shipped since: [{sha, authored, committed}], at most 250 (`commits_truncated` says when there were
more). A deployment whose statuses link to a GitHub Actions run (`log_url`, else `target_url`: `.../actions/runs/<id>/
job/...`) names that run (`run`, its id): one run may create several deployments of one deploy. The first deploy found
has no previous_sha. `last_deploys(before)` gives each environment's last success before a
time the same way, without previous_sha, for a ledger that never read it (STK-3042 B41).

Reverts: a change that reached the default branch with GitHub's "Reverts <owner>/<name>#<n>" description, or a
"This reverts commit <sha>" line in its commits, gives a change.reverted for each change it undoes. Its ref is the
reverted change (its pull request when the commit belongs to one), at the time the revert landed, by whoever landed it;
`by` and `by_sha` are the revert's own ref and commit. A revert is read when its change merges; `past_reverts(before)`
reads each repository's again over the LOOKBACK before a time, the same events, so the watch reads them back once and a
revert merged before this connection read its form counts (STK-5268).

Who made a change (`author_type`): `bot` for a GitHub app or bot account; `agent` when any of its commits carries an
agent's co-author line (an agent session under a person's account; the policy's `agents` list can name more logins);
else `person`. Actors are GitHub logins. Making an agent-made change (opening it, pushing it) is the agent session's
act, so its actor is typed `agent` even under a person's login, and it never counts as that person's touch, as
The operating team's own baseline counts it. Reviewing, commenting on, merging or closing a change stays the person's act.

Writing: `check` posts a commit status on the pull request's head commit: success when it may merge, pending while
it waits for a person's word, failure when a file is outside the consent of the issue it names (core.gate). Its
description is the summary's first line, within GitHub's 140 characters. Posting the same check again is harmless, so
a failed post is retried. `comment` posts an ask on a pull request that names no board issue, mentioning the people
it is for; it is not retried after a server error, so an ask is never posted twice. The token then also needs write
access to pull requests. `propose` opens a pull request that sets one file to a given text, for Mandately's `propose`
tool (core.tools): a new branch, one commit, the pull request, never a write to the default branch. The branch is
deleted again only when GitHub refused the commit or the pull request (a 4xx); after a server error or no answer GitHub
may have done it, so the branch stays, and the next `propose` on that branch raises ValueError (an equal proposal is
open) instead of opening a second one. The token then also needs write access to contents.

Landing (STK-3029), with writes on: `land` takes a commit an agent made where it may not push, held in a git repository
on this machine (the runner's outbox, core.lander), pushes that commit unchanged to `land/<issue>` and opens the pull
request, as this connection's login: the Lander's identity, which no agent holds. The push goes over HTTPS with the
connection's token, which the one credential helper hands git (adapters/gitcred.py: never on a command line, in a URL
or in a file), or to `git_remote` with the machine's own git access when the connection sets one and is no GitHub App: an App's push is always the App's, so the
branch comes from the same login as the pull request, also where the machine has no git access of its own (the
stack, STK-3042 B23). Before any write it reads the pull requests on the branch: one
open at that commit already is the answer (nothing written), one open at another commit has its branch moved to it,
with a lease on the head it read, and a commit that was the head of a closed or merged one is refused, since that pull
request's checks would count for it. A branch with no open pull request is replaced only while it points where it was
read. The branch is deleted again only when GitHub refused the pull request (a 4xx). After a server error or no answer
GitHub may have opened it, so the branch stays: the next land finds that pull request open at the commit, or, with none,
the branch at the commit already, so the push writes nothing and the pull request is asked for again. The token then
also needs write access to contents and pull requests.

Merging and deploying (STK-2689), with writes on: `merge` merges a pull request at the head the merge check judged, by
`merges`, so a push in between makes GitHub refuse it; GitHub's own refusal (a conflict, a branch behind its base, a
check not green) raises `Refused` with GitHub's message. `update_branch` (STK-2985) brings a pull request whose merge
GitHub refused up to date with its base, at the head the merge check judged (`expected_head_sha`), when being behind is
why it was refused: GitHub's `mergeable_state` is `behind`, or it is behind and its base requires branches to be up to
date (branch protection's required status checks `strict`, or a ruleset's `strict_required_status_checks_policy`), and
it merges cleanly. Behind a base that requires no such thing, a refusal is for another reason (a required review, a
ruleset, a merge queue: `blocked`), and an update would only make a new head that voids the merge check and every
review and `go`, again each time the base moves; it raises `Refused` instead. When GitHub says it does not merge
(`mergeable` false, or a 422 on the update), it reports a conflict and names the files changed on both sides since the
branch left its base, read from two compares (GitHub names no conflicting file, and a compare lists at most 300). It
never pushes a resolution. `behind` (STK-3605) is the same reading with no write: whether `update_branch` would bring
the pull request up to date at that head now, None while GitHub has not worked out whether it merges; the Integrator's
`refused` table reads it (core.integrator). `unmet` reads the checks the default
branch requires at a commit, from its commit statuses and check runs, and names those not green; requirements it cannot
read (branch protection is read with administration access, or from a ruleset that requires the merge check) raise
PermissionError, so nothing merges on the checks that happen to have reported. `deploy` takes the commit the Shipper judged, refuses
(`Refused`, before any write) when the default branch's head is another, and starts the repository's workflow in
`deploy_workflows` on that branch (`workflow_dispatch`); the deploy's credentials stay in GitHub. `workflow_dispatch`
takes a branch, not a commit, so a merge in the moment between the head's read and the dispatch still rides along; its
deploy then comes back at another commit and is not linked to the word. `merge` and `deploy` are never retried after a
server error, so one call merges once and starts one deploy; nor is `update_branch`.

More than one deploy workflow per repository (STK-3033): `workflows(repo, paths)` names the ones a deploy of changes
with those paths starts, in the connection's order: each whose `paths` one of them matches (fnmatch, as ship.yml's
planes), and each without `paths` when a path matches no entry's `paths`. Every one when the paths are unknown (None)
or no entry names paths, so a repository with one workflow starts it for any change. `deploy(repo, sha, workflow,
paths)` starts the one named with its `inputs`: a literal (`{sha}` in it becomes the commit), or `{run: <command>}`,
run on this machine before any read of GitHub (no shell, INPUT_TIMEOUT, in the repository's folder `folder`, the one
`mand -C` names, which `local.git_access` gives: the stack's watch runs from another, STK-3042 B20; with PATH, HOME,
LANG and MANDATELY_REPO, MANDATELY_SHA, MANDATELY_WORKFLOW and MANDATELY_PATHS, the changed paths one per line: the
carried changes' as the Shipper gives them, else, when one of them is unknown, the files git shows changed in the
folder between the workflow's last shipped commit and this one (`_range_paths`, STK-3438), unset when neither is
known; and no token), whose output, trimmed, is the value; a command that fails raises ValueError, before any
write. The answer names the inputs it sent (names only) and the entry's `environment`, by which the Shipper links the
deploy that comes back to it. A repository with more than one entry names an `environment` in each, each its own
(NotConnected otherwise), so every deploy that comes back is one workflow's: `environment(repo, workflow)` names it,
and the Shipper counts what each workflow shipped by it.

A check after a deploy (ship.yml `smoke` with a `workflow`, STK-3033): `run_workflow(repo, workflow)` starts it at the
default branch, answering as `deploy` does (NotStarted, or as it came after a 5xx or no answer), and
`workflow_run(repo, workflow, since, run, skip)` reads the run `run` names, or else the first run a dispatch of it
created at or after `since` that is not one of `skip` (the runs other checks claimed): its `id`, its `state`, `running`
until it completed, then GitHub's conclusion, and its `url`; None while GitHub shows none. The Shipper keeps the `id`
on the check once read, so two checks of one workflow started together each read their own run.

The token then also needs write access to contents and to actions, and read access to administration unless a ruleset
requires the merge check.

Reading a check (STK-3019): commit statuses first, and check runs only for a required check no status names. A
fine-grained token cannot hold the Checks permission at all, so on GitHub's 403 the check runs of GitHub Actions are
read from the commit's workflow runs instead, each job by its name (read access to actions); a check run another app
posts is read with a GitHub App's token only, and `unseen_checks(repo, names)` names each required check the token
cannot see, for `mand ready`. `main_checks` reads nothing more when the default branch requires no check but the merge
check.

A red check's evidence (STK-3031): `failures(repo, sha, names)` gives, for each check of `names` that is a GitHub
Actions job at commit `sha`, the steps that failed and the end of the job's log (`log_tail`: its last 30 lines, at most
800 characters, cut after the last error, the runner's timestamps and colour codes left out), read with read access to
actions. An agent cannot open a run's log, so the Integrator hands it this. A check that is no Actions job, or whose
log the token may not read, has no tail, and the note says the log was not readable. GitHub sends a log from its
storage on another host; that address is fetched without the token (`Client.download`). A required check that only
collects other jobs' results (`needs`) says in its log only which went red, so each other job of its run and attempt
that ended `failure`, `cancelled` or `timed_out` comes with it, by name, with how it ended ("cancelled (time limit)"
where GitHub stopped it at its time limit), its failed steps and its log's end (STK-3587; the control plane's gate
quoted every red job on the head, gate/gatekeeper.py:1309-1325).

The merge check's source (STK-3166): any account that may write to a repository can post a commit status of any name,
so a requirement of the merge check's name alone lets an agent's push account turn it green. A requirement can name the
GitHub App it must come from: a ruleset's `required_status_checks[].integration_id` ("The optional integration ID that
this status check must originate from", docs.github.com/en/rest/repos/rules) and branch protection's `checks[].app_id`
("The ID of the GitHub App that must provide this check", docs.github.com/en/rest/branches/branch-protection). GitHub's
docs confirm it for a check run only: an App may be chosen as a check's source when it "must have recently submitted a
check run" (docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/
available-rules-for-rulesets, "Require status checks to pass"), and they say nowhere that a commit status is pinned.
So with an App the merge check is a check run, which only an App can post (Checks: read and write), and with a token a
commit status, which no requirement can tie to Mandately. `source()` is the App's id; `required_sources(repo, branch)`
gives each required check with the Apps it must come from (None for any writer), `merge_check_required` says whether
the merge check is required from this App, from any writer, or not at all, and `protect` names the App. Reading stays
STK-3019's below: the merge check as a check run is read where no status names it.

Who posted a check (`identities` in connections.yml, STK-2968, explained in docs/integrations/github.md): the GitHub
logins that act, kept apart: `gate`, whose status is the merge check; `lander`, who merges; `agents`, the list the
agents push with (an App's login ends in `[bot]`). An agent's login may be neither the gate's nor the lander's. With it, `unmet` and `main_checks` read each status with its poster (the full list of a
commit's statuses, not the combined one, which names nobody) and each check run with its App. A status or check run
from one of `agents` is left out, so an agent cannot turn a required check green, and a merge check that the `gate`
did not post is unmet, so the Integrator never merges on it.

The merge check's facts (STK-2968): `open_changes` gives each file's `patch`, `additions`, `status` and blob `sha` as
GitHub's file list has them (`files`), read with the paths, at no extra call; `patch` is None where GitHub gives none
(a binary file, or a diff too large to show). Three reads cost calls and are made only when asked: `main_checks(repo)`,
what the checks the default branch requires say at its head (read again until each is green there; core.mainline
keeps main's red on the ledger, so a check still running is judged by its last verdict there), `same_as_base(repo,
sha, base, files, paths)`, the change's paths whose content equals the base's tip (one compare per head and tip), and
`sizes(repo, sha, paths)`, each file's size at a commit (one
GraphQL query per 100 files, each path read once per commit; None for a file whose size GitHub did not give, which
the merge check holds). The watch makes them (core.watch).

Reading: pull requests come newest change first and paging stops at the first one last changed before the window.
That order is GitHub's and can lag, so a pull request the window's comments name that the listing did not reach is
read by its number: a comment fetched is never dropped (on 2026-11-19 the owner's `go` on mandately#416 was, #416
listed fifth behind pull requests changed before the window).
Direct commits are the default branch's first-parent chain in the window less the pull requests' merge commits; a
commit left over is checked once against the pull requests it belongs to (a rebase merge leaves several).

What a watch pass asks GitHub (STK-4775: 42 calls in a pass of a team's stack in which nothing had changed). Each
repository is probed first (`_probe`): its open pull requests and its events, each a conditional read with the ETag of
the last answer, which GitHub answers "not modified" (304) at no cost to the rate limit while the list is the same. A
repository is quiet when both lists are unchanged, nothing was written to it since it was last read whole (a re-run or
a deploy shows in neither list), its last open query found no check running and no new commit still without checks,
and that read is under FRESH old: the pass then reads nothing more of it, and its answers kept from earlier passes
stand, so a pass where nothing changed costs two calls a repository. Else it is read whole: first the open query
(`_open`, one GraphQL query): its default branch, and each check's state at each open pull request's head and at the
default branch's RECENT latest commits, where a deploy runs; then its window, from where the first quiet pass since its
last whole read began (the window a quiet pass left unread, which the watch keeps on the ledger: `unread_from`, so a
restart reads it again). A check that is running, or a commit first listed under
SETTLING ago that has no check yet, keeps the repository read whole on each pass, so a check that finishes is seen on
the next pass. What a check reads at a commit (its statuses, its check runs, its GitHub Actions runs and jobs) is kept
by the commit and read again only when the open query lists another state of its checks there (its print) or a write
went to the repository; what it reads of the repository (its default branch, its tip, its requirements) is kept
until it is read whole again. A pull request's files stay kept by its head, as before. Of the reads GitHub refused,
only a refusal for good is kept (`_final`: a 403 that is no rate limit, a 404, a 409); a server error or a rate limit
is asked again. An open query that fails keeps nothing: each commit is read live on that pass, and the repository is
read whole on the next, since a failed read is no verdict. A server that sends no ETag is read whole on every pass, as
is a repository with more open pull requests than one page.
"""
from __future__ import annotations

import json
import base64
import shutil
import time
import os
import re
import shlex
import subprocess
import tempfile
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatch
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import BinaryIO, Callable, Collection, Iterable, Iterator, Sequence

from mandately.adapters.base import (FORGE_CAPABILITIES, RUN_GOING, Conflict, Forge, NotStarted, Refused, Unpermitted,
                                     refuse)
from mandately.adapters import gitcred, gitwork
from mandately.adapters import http as _http
from mandately.adapters import needs
from mandately.adapters.http import Client, HttpError, NotConnected, Transport, origin
from mandately.core.events import Actor, Event

ADAPTER = "GitHubForge"
API = "https://api.github.com"
TRAILER = "co-authored" + "-by"     # in two parts, so a scan of this source for co-author lines skips the pattern
# The one list of what marks a commit as an agent's: a word in its co-author line. A team extends it in its connection.
AGENT_MARKERS = ["claude", "copilot", "codex", "cursor", "devin", "aider", "openhands", "jules", "[bot]"]
# A failed job's log, as the control plane's tools/ci_logs.py reads it: its last lines, the runner's noise left out.
TAIL_LINES, TAIL_CHARS = 30, 800
LOG_NOISE = re.compile(r"^\ufeff?(\d{4}-\d\d-\d\dT[\d:.]+Z )?|\x1b\[[0-9;]*[A-Za-z]")    # timestamps, colour codes
EXIT_LINE = re.compile(r"##\[error\]Process completed with exit code \d+\.")   # the runner's line, not the job's
TIME_LIMIT = re.compile(r"has exceeded the maximum execution time of")  # GitHub's own line for a job at its time limit
FAILED_STEP = ("failure", "timed_out", "cancelled")


def agent_pattern(markers: list[str]) -> re.Pattern:
    """A co-author line naming one of `markers`, in any case."""
    words = "|".join(re.escape(str(m)) for m in markers if str(m).strip())
    return re.compile(rf"(?im)^{TRAILER}:.*({words})" if words else r"(?!)")
REPO = re.compile(r"^[\w.-]+/[\w.-]+$")
# Upper-case words with a number that are not issue keys, for when the board's prefix is unknown.
NOT_KEYS = {"UTF", "SHA", "ISO", "RFC", "CVE", "HTTP", "TLS", "PEP", "GPT", "ES", "MD", "AES", "RSA", "WCAG", "ECMA"}
# Multica's branch for an agent's run: agent/<agent>/<the last 12 characters of the run's id> (STK-3065)
RUN_BRANCH = re.compile(r"^agent/([^/]+)/([0-9a-fA-F]{12})$")
CHECK_CONTEXT = "mandately/merge-check"
DEPLOY_SOURCES = ("deployments", "releases", "workflow", "none")
FINAL = ("success", "failure", "error")         # a deployment status that ends it
RUN_STATES = {"success": "success", "failure": "failure", "timed_out": "error", "startup_failure": "error"}  # a run's
#                                                 conclusion as a deploy's state; any other conclusion is no deploy
LOOKBACK = timedelta(days=30)                   # how far before the window a deploy's predecessor is looked for
ACTIVITY_SLACK = timedelta(days=1)              # how far before the window a push of its commits is looked for
NO_SHA = "0" * 40                               # what GitHub names as `before` when a push created the branch
LONGEST_DEPLOY = timedelta(days=1)              # a deployment created this long before the window may end inside it
REVERTS_PR = re.compile(r"(?im)^\s*Reverts\s+([\w.-]+/[\w.-]+)#(\d+)")
REVERTS_SHA = re.compile(r"(?i)\bThis reverts commit ([0-9a-f]{7,40})\b")
# a revert written by hand, a line that opens `Reverts <sha>`: "Reverts f277a74a6 (#1780, STK-4462)." matched neither
# form above, so #1780 stayed merged on the ledger and its train asked for a `ship` of it (STK-5251)
REVERTS_LINE = re.compile(r"(?im)^\s*Reverts\s+(?:commit\s+)?([0-9a-f]{7,40})\b")
# A commit's trailer naming the incident a change fixes (core.incidents MARK), as `git interpret-trailers` writes it:
# `Fixes-Incident: WX-58` on a line of its own, the incident's issue key or its row id, several split as core.incidents
# `named` splits them.
FIXES_INCIDENT = re.compile(r"(?im)^\s*Fixes-Incident:[ \t]*(\S[^\n]*?)\s*$")
MARK = "fixes_incident"         # its key on pr.merged and push.main (core/events.py), kept on the change's row
CHECK_STATES = ("success", "pending", "failure")       # a core.gate.Check conclusion; GitHub's own status words
CHECK_SUMMARY = 65535                                     # the most a check run's summary may hold
LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
PR_REF = re.compile(r"^([\w.-]+/[\w.-]+)#(\d+)$")
SHA = re.compile(r"^[0-9a-f]{40}$")
ISSUE = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$")      # an issue's key, the name of its land branch: land/<key>
# git's line for a push GitHub refused because the token may not change a workflow file: an App's lacks `workflows`,
# an OAuth or personal token the `workflow` scope (STK-4125)
WORKFLOW_REFUSED = re.compile(r"refusing to allow .*? to create or update workflow `(?P<path>[^`]+)` without "
                              r"`(?P<permission>workflows?)`")
FLOW_KEYS = ("workflow", "paths", "inputs", "environment", "after")   # an entry of a repository's `deploy_workflows`
FLOWS = "github: `deploy_workflows` maps a repository (owner/name) to its deploy workflow's file"
INPUT_TIMEOUT = 60                                # seconds a deploy input's command may run
LIVE = timedelta(minutes=5)                       # a window ending this close to now is a live read
FRESH = timedelta(hours=1)          # the longest a repository goes unread whole while its probe says nothing changed: a
                                    # check run again by hand, or a rule changed, shows in no list the probe reads
SETTLING = timedelta(minutes=10)    # a new commit with no check yet keeps its repository read whole this long
RECENT = 10                         # the default branch's latest commits whose checks the open query reads
OPEN_PAGE = 25                      # open pull requests an open query reads
RUNNING = "running"                 # a check's state in a print while it has not finished
SEER = Actor("github", "GitHub", "bot")


_GONE: set[tuple[str, int]] = set()     # pull requests a comment named that GitHub no longer has: said once


def http_notify(message: str) -> None:
    _http.notify(message)           # who reports what the watch saw on GitHub (a pull request's head)
REVIEW_STATES = {"APPROVED": "approved", "CHANGES_REQUESTED": "changes_requested", "COMMENTED": "commented",
                 "DISMISSED": "dismissed"}


def _ts(s: str | None) -> datetime | None:
    if not s:
        return None
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _own(pr: dict) -> bool:
    """Whether a pull request's head is in its own repository: the same repository id as its base. A name is not
    an identity (GitHub answers to any letter case and to a renamed repository's old name); a deleted fork's head
    has no repository and is a fork's."""
    head_id = ((pr.get("head") or {}).get("repo") or {}).get("id")
    return head_id is not None and head_id == ((pr.get("base") or {}).get("repo") or {}).get("id")


SETTINGS = ("repos", "issue_prefix", "api", "agent_markers", "deploys", "environments", "workflows", "writes",
            "check_context", "merges", "deploy_workflows", "identities")
IDENTITIES = ("gate", "lander", "agents")
RED = ("failure", "error", "timed_out")             # a status or check run that makes the default branch red
MERGE_METHODS = ("squash", "merge", "rebase")       # GitHub's `merge_method`
GREEN = ("success", "neutral", "skipped")           # a check run's conclusion that lets a change merge
UNMET_AT_ONCE = 8                                   # heads whose required checks are read side by side
REPOS_AT_ONCE = 4                                   # repositories whose events are read side by side
COMPARED_AT_MOST = 300                              # the files GitHub's compare lists before it cuts the list
ACTIONS_RUN = re.compile(r"/actions/runs/(\d+)")    # a check run's link to its GitHub Actions workflow run


def _run_of(check_run: dict) -> int | None:
    """The GitHub Actions workflow run a check run (or a job read in its place) belongs to, else None."""
    if check_run.get("run_id"):
        return int(check_run["run_id"])
    m = ACTIONS_RUN.search(str(check_run.get("details_url") or check_run.get("html_url") or ""))
    return int(m.group(1)) if m else None


def _passed(check_run: dict) -> bool:
    return check_run.get("status") == "completed" and check_run.get("conclusion") in GREEN


def _refused(e: Exception) -> bool:
    """GitHub answered a write with a 4xx: it was turned away, so nothing of it was done. A 5xx or no answer at all
    (TransportError) may come after GitHub did it, so what it needed must stay."""
    return isinstance(e, HttpError) and 400 <= e.status < 500


def _final(e: HttpError) -> bool:
    """GitHub refused a read for good, so asking again at the same commit gets the same answer: a 403 that is no rate
    limit, a 404 or a 409 (an empty repository). A 5xx or a rate limit is read again the next time it is asked."""
    return e.status in (403, 404, 409) and not e.limited


# GitHub's words when a rule of the base branch refused a merge: a ruleset ("Repository rule violations found"), a
# required review or check ("At least 1 approving review is required", "Required status check ci is expected"),
# branch protection or a merge queue. Any other refusal ("Pull Request is not mergeable") is no rule it names.
RULE_SAID = re.compile(r"\brules?\b|\brequired\b|protected branch|merge queue|approving review", re.I)
# Of those, GitHub's words when a required check has not reported at the head ("Required status check "check" is
# expected.", "2 of 2 required status checks are expected."). Under a strict rule (branches must be up to date) GitHub
# says this of a branch behind its base with every check green at its head (mandately#673 and #676, 2026-12-06).
EXPECTED_SAID = re.compile(r"required status checks?\b.*?\b(?:is|are) expected", re.I | re.S)


def _said(e: HttpError) -> str:
    """GitHub's own message in a refusal, else the status."""
    try:
        said = json.loads(e.body or b"{}").get("message")
    except (ValueError, AttributeError):
        said = None
    return str(said) if said else f"HTTP {e.status}"


def gh_token(hostname: str | None = None, timeout: int = 15) -> str | None:
    """The GitHub CLI's token for `hostname` (github.com when None), when `gh` is installed and signed in there (also
    cli/up.py `gh_token`, the stack's)."""
    try:
        p = subprocess.run(["gh", "auth", "token", *(["--hostname", hostname] if hostname else [])],
                           capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    token = p.stdout.strip() if p.returncode == 0 else ""
    return token or None


def _user(u: dict | None) -> Actor:
    if not u:
        return Actor("ghost", "ghost")              # GitHub's name for a deleted account
    login = u.get("login") or "ghost"
    bot = u.get("type") == "Bot" or login.endswith("[bot]")
    return Actor(login, login, "bot" if bot else "person")


def _flows(flows: object, repos: list[str]) -> dict[str, list[dict]]:
    """`deploy_workflows`, checked: {owner/name: [{workflow, paths, inputs, environment}]}. A repository's one workflow
    file is a list of one entry with no paths, no inputs and no environment."""
    if not isinstance(flows, dict):
        raise NotConnected(FLOWS)
    out: dict[str, list[dict]] = {}
    for repo, spec in flows.items():
        entries = [spec] if isinstance(spec, str) else spec
        if not isinstance(entries, list) or not entries:
            raise NotConnected(FLOWS)
        out[str(repo)] = [_flow(e, f"github: deploy_workflows.{repo}[{i}]") for i, e in enumerate(entries)]
        if str(repo) not in repos:
            raise NotConnected(f"github: `deploy_workflows` names {repo}, which is not one of `repos`")
        names = [f["workflow"] for f in out[str(repo)]]
        twice = next((n for n in names if names.count(n) > 1), None)
        if twice:
            raise NotConnected(f"github: deploy_workflows.{repo} names {twice} twice")
        _after(str(repo), out[str(repo)])
        if len(names) > 1:                      # each deploy comes back to its workflow by its environment
            envs = [(f["environment"] or "").lower() for f in out[str(repo)]]
            bare = next((f["workflow"] for f in out[str(repo)] if not f["environment"]), None)
            if bare:
                raise NotConnected(f"github: deploy_workflows.{repo} lists {len(names)} workflows, so each names the "
                                   f"`environment` its deploy comes back from, and {bare} names none")
            again = next((f["environment"] for f, e in zip(out[str(repo)], envs) if envs.count(e) > 1), None)
            if again:
                raise NotConnected(f"github: deploy_workflows.{repo} names the environment {again} twice, so a deploy "
                                   "there could not be told apart")
    return out


def _after(repo: str, flows: list[dict]) -> None:
    """Each entry's `after`, checked: another deploy workflow of `repo`, with an input that carries `{sha}` (its deploy
    starts at the commit that one shipped, which main may have moved past), and no two waiting for each other."""
    after = {f["workflow"]: f["after"] for f in flows if f["after"]}
    for i, f in enumerate(flows):
        where, first = f"github: deploy_workflows.{repo}[{i}].after", f["after"]
        if not first:
            continue
        if first == f["workflow"]:
            raise NotConnected(f"{where} names its own workflow")
        if first not in {g["workflow"] for g in flows}:
            raise NotConnected(f"{where} names {first}, which is no deploy workflow of {repo}")
        if not any(isinstance(v, str) and "{sha}" in v for v in f["inputs"].values()):
            raise NotConnected(f"{where}: {f['workflow']} starts at the commit {first} shipped, which main may have "
                               "moved past, so one of its inputs carries `{sha}`")
    for start in after:
        seen, w = [start], after[start]
        while w in after and w not in seen:
            seen.append(w)
            w = after[w]
        if w == start:
            raise NotConnected(f"github: deploy_workflows.{repo}: {_and(seen)} each wait for the other through "
                               "`after`")


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _ship_workflows(workflows: object, deploys: str, flows: dict[str, list[dict]]) -> list[str] | None:
    """`workflows`, checked: the names or files of the workflows whose runs are deploys, folded to lower case; None
    when `deploy_workflows` names them (each repository's own). Only `deploys: workflow` reads it."""
    if workflows is None:
        if deploys == "workflow" and not flows:
            raise NotConnected("github: `deploys: workflow` counts the runs of the workflows `workflows` names, "
                               "such as [deploy], and names none")
        return None
    if deploys != "workflow":
        raise NotConnected(f"github: `workflows` names the workflows whose runs are deploys, which only `deploys: "
                           f"workflow` reads, and `deploys` is {deploys}")
    if not isinstance(workflows, list) or not workflows or not all(isinstance(w, str) and w.strip() for w in workflows):
        raise NotConnected("github: `workflows` lists the workflows whose runs are deploys, by name or file, such as "
                           "[deploy]")
    return [w.strip().lower() for w in workflows]


def _flow(e: object, where: str) -> dict:
    """One deploy workflow entry, checked; a plain file name is an entry of its own."""
    if isinstance(e, str):
        e = {"workflow": e}
    if not isinstance(e, dict) or set(e) - set(FLOW_KEYS):
        raise NotConnected(f"{where} takes {', '.join(f'`{k}`' for k in FLOW_KEYS[:-1])} and `{FLOW_KEYS[-1]}`")
    workflow = e.get("workflow")
    if not isinstance(workflow, str) or not workflow.strip():
        raise NotConnected(FLOWS if set(e) == {"workflow"} else f"{where}.workflow is the workflow's file")
    paths = e.get("paths")
    if paths is not None and (not isinstance(paths, list) or not paths
                              or not all(isinstance(x, str) and x for x in paths)):
        raise NotConnected(f"{where}.paths is a list of path patterns")
    inputs = e.get("inputs") or {}
    if not isinstance(inputs, dict):
        raise NotConnected(f"{where}.inputs maps an input's name to its value")
    checked: dict[str, object] = {}
    for name, v in inputs.items():
        if not isinstance(name, str) or not name.strip():
            raise NotConnected(f"{where}.inputs maps an input's name to its value")
        if isinstance(v, dict):
            if not {"run"} <= set(v) <= {"run", "files"} or not isinstance(v["run"], str) or not v["run"].strip():
                raise NotConnected(f"{where}.inputs.{name} is a value, or `run:` and the command that prints it")
            files = v.get("files", [])
            if not isinstance(files, list) or not all(isinstance(f, str) and f.strip() for f in files):
                raise NotConnected(f"{where}.inputs.{name}: `files:` lists the repository's files its command reads, "
                                   "such as [app/app.config.ts]")
            checked[name] = {"run": v["run"].strip(), **({"files": [f.strip() for f in files]} if files else {})}
        elif isinstance(v, bool):
            checked[name] = "true" if v else "false"
        elif isinstance(v, (str, int, float)):
            checked[name] = str(v)
        else:
            raise NotConnected(f"{where}.inputs.{name} is a value, or `run:` and the command that prints it")
    env = e.get("environment")
    if env is not None and (not isinstance(env, str) or not env.strip()):
        raise NotConnected(f"{where}.environment names the deployment environment its deploy comes back from")
    after = e.get("after")
    if after is not None and (not isinstance(after, str) or not after.strip()):
        raise NotConnected(f"{where}.after names the deploy workflow it starts after, by its file")
    return {"workflow": workflow.strip(), "paths": list(paths) if paths else None, "inputs": checked,
            "environment": env.strip() if env else None, "after": after.strip() if after else None}


def run_input(command: str, env: dict, folder: Path | None = None) -> str:
    """A deploy input's command, run with no shell in `folder` (the repository's, else this process's) and only
    `env`: its output, trimmed. ValueError when it did not run or exited with anything but 0, with the last line of its
    standard error, which says why (STK-3042 B20)."""
    try:
        p = subprocess.run(shlex.split(command), capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL,
                           timeout=INPUT_TIMEOUT, cwd=folder)
    except subprocess.TimeoutExpired as err:
        raise ValueError(f"`{command}` ran past {INPUT_TIMEOUT} seconds") from err
    except (OSError, ValueError) as err:
        raise ValueError(f"`{command}` did not run ({type(err).__name__})") from err
    if p.returncode:                            # its last line of errors says why, as a team script writes it
        said = next((x.strip() for x in reversed(p.stderr.splitlines()) if x.strip()), "")
        raise ValueError(f"`{command}` exited {p.returncode}" + (f": {said[:300]}" if said else ""))
    return p.stdout.strip()


class GitHubForge(Forge):
    name = "github"
    capabilities = frozenset(FORGE_CAPABILITIES) - {"rollback"}    # every capability but a rollback of its own

    def __init__(self, repos: list[str], issue_prefix: str | None = None, api: str = API,
                 agent_markers: list[str] | None = None, deploys: str = "deployments",
                 environments: list[str] | None = None, workflows: list[str] | None = None, writes: bool = False,
                 check_context: str = CHECK_CONTEXT,
                 merges: str | bool = False, deploy_workflows: dict | None = None, identities: dict | None = None,
                 token: str | None = None, transport: Transport | None = None, env: dict | None = None,
                 clock=None, graphql: bool = True, clones: Path | None = None, git_remote: str | None = None,
                 folder: Path | None = None) -> None:
        env = os.environ if env is None else env
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        bad = [r for r in repos or [] if not REPO.match(str(r))]
        if not repos or bad:
            raise NotConnected(f"github: `repos` lists owner/name pairs{f' ({bad} is not one)' if bad else ''}")
        app = None
        if token is not None:                       # given in code: the caller pairs it with its host
            token_api = api
        elif env.get(APP_ID):
            app, token_api = GitHubApp.from_env(env, api, transport), env.get("GITHUB_API_URL") or API
            token = "github-app"                    # each request reads the App's current token instead
        elif env.get("GITHUB_TOKEN") or env.get("GH_TOKEN"):
            token, token_api = env.get("GITHUB_TOKEN") or env.get("GH_TOKEN"), env.get("GITHUB_API_URL") or API
        else:
            host = urllib.parse.urlsplit(api).hostname or ""
            token = gh_token(None if origin(api) == origin(API) else host) if transport is None else None
            token_api = api
        if not token:
            raise NotConnected("github: no token. Set GITHUB_TOKEN (read access to contents, pull requests and "
                               "metadata) or sign in with `gh auth login`")
        if origin(api) != origin(token_api):
            raise NotConnected(f"github: connections.yml sets `api` to {origin(api)}, but your GitHub token is for "
                               f"{origin(token_api)}. A token goes only to the host it was issued for: set "
                               "GITHUB_API_URL with GITHUB_TOKEN on this machine, or sign in there with "
                               "`gh auth login --hostname`")
        if not isinstance(writes, bool):
            raise NotConnected(f"github: `writes` is true or false, not {writes!r}")
        self.writes, self.check_context = writes, str(check_context or CHECK_CONTEXT)
        if merges is not False and merges not in MERGE_METHODS:
            raise NotConnected(f"github: `merges` is false or one of {', '.join(MERGE_METHODS)}, not {merges!r}")
        self.merges = merges or None
        self.deploy_workflows = _flows(deploy_workflows or {}, [str(r) for r in repos])
        self.gate, self.lander, self.agents = _identities(identities)
        if deploys not in DEPLOY_SOURCES:
            raise NotConnected(f"github: `deploys` is one of {', '.join(DEPLOY_SOURCES)}, not {deploys!r}")
        envs = ["production"] if environments is None else environments
        if not isinstance(envs, list) or not all(str(e).strip() for e in envs):
            raise NotConnected("github: `environments` lists deployment environment names")
        self.deploys, self.environments = deploys, {str(e).strip().lower() for e in envs}
        self.ship_workflows = _ship_workflows(workflows, deploys, self.deploy_workflows)
        self.repos = [str(r) for r in repos]
        self.agent_markers = list(AGENT_MARKERS if agent_markers is None else agent_markers)
        self.trailer = agent_pattern(self.agent_markers)
        self.prefix = (issue_prefix or "").strip().upper() or None
        self.run_issue: Callable[[str, str], str | None] | None = None     # (agent, run id's end) -> its issue's key
        self.http = Client(api, {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                 "X-GitHub-Api-Version": "2022-11-28"}, transport)
        self.app = app                      # the GitHub App the merge check comes from; None with a token
        if app is not None:
            app.repo = str(repos[0])
            self.http.auth = app.token
        self.graphql = graphql
        # main's commits' files come from a blobless clone under `clones`, reached as `git_remote` (`{repo}` in it),
        # by git's own protocol and the machine's own git access; without them, a commit's files are a REST call
        self.clones, self.git_remote = (Path(clones) if clones else None), git_remote
        self.folder = Path(folder) if folder else None     # where a deploy input's `run:` command runs (B20)
        self.graphql_calls, self.graphql_seconds = 0, 0.0
        self._clone_failed: set[str] = set()
        root = api.rstrip("/")
        self.graphql_url = root[:-len("/v3")] + "/graphql" if root.endswith("/api/v3") else root + "/graphql"
        self._branches: dict[str, str] = {}
        self._required: dict[tuple[str, str], set[str] | None] = {}    # (repo, branch) -> its required checks, a pass
        self._facts: dict[tuple[str, int, str], tuple[list[str], str, list[dict]]] = {}  # -> paths, maker, files
        self._main: dict[str, tuple[str, dict, bool]] = {}  # repo -> (its default branch's head, its checks, required)
        self._lender: dict[str, tuple[str, tuple[int, str] | None]] = {}  # repo -> (main's head, the change that lends)
        self._same: dict[tuple[str, str, str], dict] = {}   # (repo, head, base tip) -> the base's files since they parted
        self._sizes: dict[tuple[str, str], dict[str, int | None]] = {}     # (repo, commit) -> {path: bytes or None}
        self._patches: dict[tuple[str, str], dict[str, str]] = {}     # (repo, head) -> {path: its diff from the base}
        # what a watch pass asks first of each repository and keeps between passes (the module's "What a watch pass
        # asks GitHub", STK-4775)
        self._probes: dict[str, dict] = {}      # repo -> its last probe: {pulls, base, events, tagged}
        self._unread: dict[str, datetime] = {}  # repo -> where the first window a quiet pass left unread began
        self._read_at: dict[str, datetime] = {}     # repo -> when it was last read whole
        self._pending: dict[str, bool | None] = {}  # repo -> its last open query found a check running or settling
        self._dirty: dict[str, datetime] = {}   # repo written to -> until when it is read whole (`_wrote`)
        self._whole: dict[str, int] = {}        # repo -> its whole reads and writes, counted: what its answers hold for
        # each by repository, which a thread of `events` replaces whole: repo -> {commit: its checks' states, by the
        # open query}, {commit: when an open query first listed it}, {commit, or None for the repository: (what its
        # answers hold for, {url: answer})}
        self._prints: dict[str, dict[str, tuple]] = {}
        self._seen: dict[str, dict[str, datetime]] = {}
        self._kept: dict[str, dict[str | None, tuple[object, dict]]] = {}
        self.http.wrote = self._wrote

    # --- what the token may do, for the setup check (STK-2804) ---------------------------------------------------
    def access(self, repo: str) -> dict:
        """What this token may do in `repo`, read without writing: {"branch": its default branch, "push": whether it
        may push (None when GitHub does not say), "statuses": whether it may post a commit status (a classic token's
        scopes say: repo or repo:status, or public_repo in a public repository; for an App, whether its installation
        token may write check runs, which is how it posts the merge check, from the permissions GitHub gave with the
        token (STK-3167); None for a fine-grained token, or an App whose token came without them), "scopes": a classic
        token's scopes, None for any other credential}. Raises HttpError when the token may not read the
        repository."""
        data, headers = self.http.request(self.http.url(f"/repos/{repo}"))
        perms = (data or {}).get("permissions") or {}
        scopes = headers.get("x-oauth-scopes")
        statuses = None
        granted = getattr(self.app, "permissions", None) if self.app is not None else None
        if isinstance(granted, dict):
            statuses = granted.get("checks") == "write"
        elif scopes is not None:
            have = {s.strip() for s in scopes.split(",") if s.strip()}
            public = (data or {}).get("private") is False or (data or {}).get("visibility") == "public"
            statuses = bool(have & {"repo", "repo:status"} or (public and "public_repo" in have))
        return {"branch": (data or {}).get("default_branch") or "main",
                "push": perms.get("push") if "push" in perms else None, "statuses": statuses,
                "scopes": None if scopes is None else sorted({s.strip() for s in scopes.split(",") if s.strip()})}

    def installed(self) -> set[str] | None:
        """The repositories the App's installation covers, as owner/name in lower case (GitHub answers to any case);
        None with a token. The App reads through one installation, so a repository of `repos` it does not cover is
        a 404 on every pass (STK-3212)."""
        if self.app is None:
            return None
        return {str(r.get("full_name") or "").lower()
                for r in self._listing("/installation/repositories", {"per_page": 100}, "repositories")}

    def source(self) -> int | None:
        """The id of the GitHub App this connection posts the merge check as, which a requirement names as its source;
        None with a token, whose commit status no requirement can pin."""
        return self.app.ident() if self.app is not None else None

    def required_checks(self, repo: str, branch: str) -> set[str] | None:
        """The status checks a change to `branch` of `repo` must pass, from its rulesets (which a token that may only
        read can see) and its branch protection; None when the protection could not be read and the rulesets do not
        require the merge check."""
        found = self.required_sources(repo, branch)
        return None if found is None else set(found)

    def required_sources(self, repo: str, branch: str) -> dict[str, set[int | None]] | None:
        """{check: where it must come from} for each status check a change to `branch` of `repo` must pass: a GitHub
        App by its id (a ruleset's `integration_id`, branch protection's `app_id`), None for any account that may
        write to the repository. From its rulesets, then its branch protection, which is not read when the rulesets
        require the merge check already (from this connection's App, when it is one). None when the protection could
        not be read and the rulesets do not require the merge check."""
        found: dict[str, set[int | None]] = {}

        def add(context, app) -> None:
            found.setdefault(str(context), set()).add(app if isinstance(app, int) and app > 0 else None)
        try:
            for rule in self._keep(repo, None, f"/repos/{repo}/rules/branches/{urllib.parse.quote(branch, safe='')}") \
                    or []:
                if isinstance(rule, dict) and rule.get("type") == "required_status_checks":
                    for c in (rule.get("parameters") or {}).get("required_status_checks") or []:
                        if c.get("context"):
                            add(c["context"], c.get("integration_id"))
        except HttpError as e:
            if e.status not in (403, 404):
                raise
        if self.check_context in found and (self.app is None or self._sourced(found[self.check_context])):
            return found
        try:
            d = self._keep(repo, None, f"/repos/{repo}/branches/{urllib.parse.quote(branch, safe='')}/protection/"
                           "required_status_checks") or {}
        except HttpError as e:
            said = str(e).lower()
            if e.status == 404 and ("not protected" in said or "not enabled" in said):
                return found                    # GitHub says so: nothing required there
            if e.status in (403, 404):
                return found if self.check_context in found else None   # protection is an admin's to read
            raise
        for c in d.get("contexts") or []:
            add(c, None)
        for c in d.get("checks") or []:
            if isinstance(c, dict) and c.get("context"):
                add(c["context"], c.get("app_id"))
        return found

    def _sourced(self, sources: set[int | None]) -> bool:
        """Whether `sources` names this connection's App; False when its id cannot be read, so only a caller that needs
        the source (`merge_check_required`, `protect`) meets that error, never one that reads the check names."""
        try:
            return self.source() in sources
        except (NotConnected, HttpError, _http.TransportError):
            return False

    def merge_check_required(self, repo: str, branch: str,
                             found: dict[str, set[int | None]] | None = None) -> str | None:
        """How a change to `branch` of `repo` must pass the merge check: "app" when a requirement names this
        connection's App as its source, "any" when it is required but not from it (from any writer, and always with a
        token), "no" when it is not required; None when that could not be read. `found` is `required_sources`'
        answer, when read already."""
        found = self.required_sources(repo, branch) if found is None else found
        if found is None:
            return None
        if self.check_context not in found:
            return "no"
        return "app" if self.app is not None and self.source() in found[self.check_context] else "any"

    def up_to_date_required(self, repo: str, branch: str) -> bool:
        """Whether a change to `branch` of `repo` must be up to date with it before it merges: a ruleset's required
        status checks with `strict_required_status_checks_policy`, or branch protection's `strict`. False when
        neither says so, or neither can be read (branch protection is an admin's to read)."""
        b = urllib.parse.quote(branch, safe="")
        try:
            for rule in self._keep(repo, None, f"/repos/{repo}/rules/branches/{b}") or []:
                if (isinstance(rule, dict) and rule.get("type") == "required_status_checks"
                        and (rule.get("parameters") or {}).get("strict_required_status_checks_policy") is True):
                    return True
        except HttpError as e:
            if e.status not in (403, 404):
                raise
        try:
            d = self._keep(repo, None, f"/repos/{repo}/branches/{b}/protection/required_status_checks") or {}
        except HttpError as e:
            if e.status in (403, 404):
                return False
            raise
        return d.get("strict") is True

    RULESET_NAME = "Mandately merge check"

    def protect(self, repo: str, branch: str | None = None) -> dict:
        """Make `branch` of `repo` (its default branch unless named) require the merge check: its own ruleset, named
        RULESET_NAME, with the one required status check `check_context`, which names this connection's App as its
        source when it posts as one (`integration_id`), so no other account's check counts. It adds and changes
        nothing else: branch protection and every ruleset a person made stay as they are, so no required check is ever
        removed; its own ruleset that requires the check from any writer gets the App, while it is on and takes the
        branch. Reads both first (`required_sources`): {"repo", "branch", "made": False} when the merge check is
        required already (from the App, when it is one). Raises WritesOff while the rules are not on (the check is not posted then, so requiring
        it would block every merge), Refused when a ruleset of that name exists and does not require it on the branch,
        PermissionError, saying what to do by hand, when the token may not administer the repository or the App's id
        cannot be read."""
        refuse(self, "git")
        if repo not in self.repos:
            raise ValueError(f"github: {repo} is not one of this connection's repos")
        branch = branch or self._branch(repo)
        by_hand = (f"In {repo}'s settings on GitHub, add a branch protection rule for {branch} that requires "
                   f"{self.check_context}" + (", with Mandately's GitHub App as its source" if self.app else "")
                   + ". Only a repository admin can.")
        try:
            app = self.source()
        except (NotConnected, HttpError, _http.TransportError) as e:
            raise PermissionError(f"github: could not read the ID of Mandately's GitHub App "
                                  f"({str(e).removeprefix('github: ')}). Set {APP_ID} to the App ID its settings on "
                                  f"GitHub show. {by_hand}") from e
        try:
            required = self.required_sources(repo, branch)
        except HttpError:
            required = None
        have = (required or {}).get(self.check_context)
        if have is not None and (app is None or app in have):
            return {"repo": repo, "branch": branch, "made": False}
        check: dict = {"context": self.check_context, **({"integration_id": app} if app else {})}
        try:
            for r in self.http.get(f"/repos/{repo}/rulesets", params={"includes_parents": "false"}) or []:
                if isinstance(r, dict) and r.get("name") == self.RULESET_NAME:
                    # With an App, its own ruleset gets the App only while it is on and GitHub applies it to `branch`
                    # (its rule is among the branch's rules): a ruleset that is off, or that takes other branches,
                    # would hold the App and require nothing here. With a token, its own ruleset requiring the check
                    # returned above.
                    ruleset = (self.http.get(f"/repos/{repo}/rulesets/{r.get('id')}") or {}
                               if app and have is not None and self._applies(repo, branch, r.get("id")) else {})
                    rules = (ruleset.get("rules") or []) if ruleset.get("enforcement") == "active" else []
                    mine = [c for rule in rules if isinstance(rule, dict)
                            and rule.get("type") == "required_status_checks"
                            for c in (rule.get("parameters") or {}).get("required_status_checks") or []
                            if isinstance(c, dict) and c.get("context") == self.check_context]
                    if not mine:
                        raise Refused("github", repo, f"a ruleset named {self.RULESET_NAME} exists and does not "
                                      f"require {self.check_context} on {branch}. Turn it on, or delete it, in "
                                      f"{repo}'s settings on GitHub", "protected")
                    for c in mine:
                        c["integration_id"] = app
                    self.http.send("PUT", f"/repos/{repo}/rulesets/{r.get('id')}", {"rules": rules},
                                   idempotent=True)
                    return {"repo": repo, "branch": branch, "made": True}
            self.http.send("POST", f"/repos/{repo}/rulesets", {
                "name": self.RULESET_NAME, "target": "branch", "enforcement": "active",
                "conditions": {"ref_name": {"include": [f"refs/heads/{branch}"], "exclude": []}},
                "rules": [{"type": "required_status_checks", "parameters": {
                    "strict_required_status_checks_policy": False,
                    "required_status_checks": [check]}}]})
        except HttpError as e:
            if e.status in (403, 404):
                raise PermissionError(f"github: the token may not administer {repo}. {by_hand}") from e
            raise
        return {"repo": repo, "branch": branch, "made": True}

    def _applies(self, repo: str, branch: str, ruleset: object) -> bool:
        """Whether GitHub applies ruleset `ruleset` (an id) to `branch` of `repo` and it requires the merge check
        there: one of the branch's rules, which lists only the rules of active rulesets that take the branch, is its
        required status checks rule naming `check_context`."""
        for rule in self.http.get(f"/repos/{repo}/rules/branches/{urllib.parse.quote(branch, safe='')}") or []:
            if (isinstance(rule, dict) and rule.get("type") == "required_status_checks"
                    and rule.get("ruleset_id") == ruleset
                    and any(isinstance(c, dict) and c.get("context") == self.check_context
                            for c in (rule.get("parameters") or {}).get("required_status_checks") or [])):
                return True
        return False

    # --- the merge check -----------------------------------------------------------------------------------------
    @property
    def check_kind(self) -> str:
        """How `check()` posts the merge check: "run" (a check run) with an App, "status" (a commit status) with a
        token. The watch keeps it in a posted check's mark, so a switch to an App posts its check run once."""
        return "run" if self.app is not None else "status"

    def check(self, repo: str, sha: str, verdict: str, summary: str) -> None:
        """Post the merge check on commit `sha` of `repo`, named `check_context`: a check run when the connection is a
        GitHub App, which a requirement can name as its source (the module's "The merge check's source"), else a
        commit status. A pending check is a check run in progress, and each post is a new check run: GitHub counts
        the latest of a name."""
        refuse(self, "git")
        if repo not in self.repos:
            raise ValueError(f"github: {repo} is not one of this connection's repos")
        if not SHA.match(str(sha)):
            raise ValueError("github: a merge check goes on a full commit sha (40 hex characters)")
        state = str(verdict)
        if state not in CHECK_STATES:
            raise ValueError(f"github: {verdict!r} is not a merge check conclusion ({', '.join(CHECK_STATES)})")
        line = next((ln.strip() for ln in str(summary).splitlines() if ln.strip()), "").replace("`", "")
        if self.app is not None:
            self.http.send("POST", f"/repos/{repo}/check-runs", {
                "name": self.check_context, "head_sha": sha,
                **({"status": "in_progress"} if state == "pending" else {"status": "completed", "conclusion": state}),
                "output": {"title": line or self.check_context,
                           "summary": (str(summary).strip() or line or self.check_context)[:CHECK_SUMMARY]}},
                idempotent=True)
            return
        self.http.send("POST", f"/repos/{repo}/statuses/{sha}", {
            "state": state, "context": self.check_context,
            "description": line if len(line) <= 140 else line[:139] + "\u2026"}, idempotent=True)

    def link(self, ref: str) -> str:
        """The markdown link to pull request `ref` ("owner/name#12") on this connection's host,
        `[owner/name#12](https://github.com/owner/name/pull/12)`, which GitHub also serves for an issue's number; `ref`
        as it is when it is no pull request of this connection's repos."""
        url = self._pull_url(ref)
        return f"[{ref}]({url})" if url else str(ref)

    def files_url(self, ref: str) -> str | None:
        """The address of the files view of pull request `ref` ("owner/name#12") on this connection's host, where a
        person reads its diff: `https://github.com/owner/name/pull/12/files`, which the merge check's ask names
        (core.gate; the control plane's "review it at <PR>/files", gate/gatekeeper.py:435). None for a ref that is no
        pull request of this connection's repos."""
        url = self._pull_url(ref)
        return f"{url}/files" if url else None

    def _pull_url(self, ref: str) -> str | None:
        """Pull request `ref`'s address on this connection's host, None when it is no pull request of its repos."""
        m = PR_REF.match(str(ref))
        if not m or m.group(1) not in self.repos:
            return None
        root = self.http.base.removesuffix("/api/v3")
        host = "https://github.com" if origin(root) == origin(API) else root
        return f"{host}/{m.group(1)}/pull/{m.group(2)}"

    def comment(self, ref: str, text: str, mention: Sequence[str] = ()) -> str | None:
        """Post `text` on pull request `ref` ("owner/name#12"), mentioning the logins `mention` names, so GitHub
        notifies them; the new comment's id. Not retried after a server error, so an ask is never posted twice."""
        refuse(self, "git")
        m = PR_REF.match(str(ref))
        if not m or m.group(1) not in self.repos:
            raise ValueError(f"github: {ref} is not a pull request (owner/name#number) in this connection's repos")
        if not str(text).strip():
            raise ValueError("github: a comment needs text")
        logins = [str(x).lstrip("@") for x in dict.fromkeys(mention) if str(x).strip()]
        tags = " ".join(f"@{x}" if LOGIN.match(x) else x for x in logins)    # a bot's login cannot be mentioned
        posted = self.http.send("POST", f"/repos/{m.group(1)}/issues/{m.group(2)}/comments",
                                {"body": f"{tags}\n\n{text}" if tags else str(text)})
        return str(posted["id"]) if isinstance(posted, dict) and posted.get("id") is not None else None

    # --- the Integrator and the Shipper (STK-2689) -------------------------------------------------------------------
    def unmet(self, repo: str, sha: str) -> list[str]:
        """The checks `repo`'s default branch requires that are not green at commit `sha`, each "<name>: <state>",
        the merge check left out. Raises PermissionError when the requirements cannot be read: the checks reported so
        far are not the ones required (right after a push, none has reported), so nothing merges on them."""
        branch = self._branch(repo)
        required = self._required_once(repo, branch)
        if required is None:
            raise PermissionError(f"github: could not read which checks {repo} requires on {branch}, so nothing "
                                  "merges there. Reading its branch protection needs a token with read access to "
                                  "administration")
        names = required - {self.check_context}
        foreign: list[str] = []
        statuses = None
        if self.gate:       # the merge check counts only as the gate's own status or check run
            statuses = self._statuses(repo, sha)
            poster = statuses.get(self.check_context, ("", ""))[1]
            if self.check_context not in statuses and self.app is not None:     # an App's is a check run
                poster = next((f"{(r.get('app') or {}).get('slug') or ''}[bot]" for r in
                               reversed(self._check_runs(repo, sha)) if r.get("name") == self.check_context), "")
            if poster.lower() != self.gate.lower():
                foreign = [f"{self.check_context}: posted by {poster or 'nobody'}, not {self.gate}"]
        if not names:       # only the merge check, judged already: nothing to read (STK-2697: a token without
            return foreign  # read access to checks could not merge a change no other check was required for)
        states = self._states(repo, sha, statuses, names)
        return foreign + [f"{n}: {states.get(n, 'expected')}" for n in sorted(names) if states.get(n) != "success"]

    def unmet_many(self, heads: Sequence[tuple[str, str]]) -> dict[tuple[str, str], list[str] | Exception]:
        """`unmet` for each (repo, sha) of `heads`, or the error its read raised, read side by side, UNMET_AT_ONCE at
        a time: each is two or three requests GitHub takes about 0.4 seconds to answer, so sixteen open changes read
        one after the other took 19 seconds of every pass of the watch (STK-3484). What a repository requires is read
        before the reads start, once."""
        heads = list(dict.fromkeys(heads))

        def one(head: tuple[str, str]) -> list[str] | Exception:
            try:
                return self.unmet(*head)
            except Exception as err:  # noqa: BLE001 - each head's error is its own, as `unmet` raises it
                return err
        if len(heads) < 2:
            return {h: one(h) for h in heads}
        for repo in dict.fromkeys(r for r, _ in heads):
            try:
                self._required_once(repo, self._branch(repo))
            except Exception:  # noqa: BLE001 - each of its heads then says so itself
                pass
        if self.http.auth is not None:
            self.http.auth()                    # an App's token is renewed here, not by each read at the same time
        with ThreadPoolExecutor(max_workers=min(UNMET_AT_ONCE, len(heads))) as pool:
            return dict(zip(heads, pool.map(one, heads)))

    def _required_once(self, repo: str, branch: str) -> set[str] | None:
        """`required_checks`, read once a pass for the pass's own reads (`unmet`, `main_red`): it was a request for
        every open change. A requirement changed on GitHub is seen on the next pass, as a renamed branch is."""
        key = (repo, branch)
        if key not in self._required:
            self._required[key] = self.required_checks(repo, branch)
        return self._required[key]

    def _statuses(self, repo: str, sha: str) -> dict[str, tuple[str, str]]:
        """{context: (state, the login that posted it)} of the latest status of each context at commit `sha`. With
        `identities`, from the full list, whose statuses name their poster; else from the combined status, which
        does not (the login is "")."""
        out: dict[str, tuple[str, str]] = {}
        if self.gate or self.agents:
            listed = self._keep(repo, sha, f"/repos/{repo}/commits/{sha}/statuses", {"per_page": 100}, listed=True)
        else:
            listed = (self._keep(repo, sha, f"/repos/{repo}/commits/{sha}/status", {"per_page": 100}) or {}
                      ).get("statuses")
        for st in listed or []:                             # newest first: the latest status of each context
            out.setdefault(str(st.get("context")), ("success" if st.get("state") == "success" else
                                                    str(st.get("state") or "pending"),
                                                    str((st.get("creator") or {}).get("login") or "")))
        return out

    def _states(self, repo: str, sha: str, statuses: dict[str, tuple[str, str]] | None = None,
                names: set[str] | None = None) -> dict[str, str]:
        """{check: state} at commit `sha`, from its statuses (`statuses`, when read already) and check runs:
        `success` when green. With `names`, the checks wanted, the check runs are read only when a status lacks one of
        them. A status or check run one of the agents' identities posted is left out."""
        agents = {a.lower() for a in self.agents}
        listed = self._statuses(repo, sha) if statuses is None else statuses
        states = {c: state for c, (state, by) in listed.items() if by.lower() not in agents}
        if names is not None and not set(names) - set(states):
            return states
        for run in self._check_runs(repo, sha):           # oldest first: a re-run's result replaces the first
            if f"{(run.get('app') or {}).get('slug') or ''}[bot]".lower() in agents:
                continue
            done = run.get("status") == "completed"
            states[str(run.get("name"))] = "success" if done and run.get("conclusion") in GREEN else \
                str(run.get("conclusion") if done else run.get("status") or "pending")
        return states

    def _check_runs(self, repo: str, sha: str) -> list[dict]:
        """The check runs at commit `sha`, oldest first: name, status, conclusion and app. A token GitHub refuses the
        Checks API (403: a fine-grained token cannot hold that permission) gets the jobs of the commit's GitHub Actions
        workflow runs instead, whose names are their check runs' names; a rate limit is raised as it is. Raises
        PermissionError when it may read neither."""
        try:
            runs = (self._keep(repo, sha, f"/repos/{repo}/commits/{sha}/check-runs", {"per_page": 100}) or {}
                    ).get("check_runs")
            return sorted(runs or [], key=lambda r: r.get("id") or 0)
        except HttpError as e:
            if e.status != 403 or e.limited:
                raise
        return self._actions_jobs(repo, sha)

    def _actions_jobs(self, repo: str, sha: str) -> list[dict]:
        """The jobs of commit `sha`'s GitHub Actions workflow runs, oldest first, as check runs of `github-actions`.
        Raises PermissionError when the token may not read them."""
        try:
            flows = (self._keep(repo, sha, f"/repos/{repo}/actions/runs", {"head_sha": sha, "per_page": 100})
                     or {}).get("workflow_runs") or []
            jobs = []
            for flow in sorted(flows, key=lambda r: r.get("id") or 0):
                got = self._keep(repo, sha, f"/repos/{repo}/actions/runs/{flow['id']}/jobs", {"per_page": 100}) or {}
                jobs += [{**j, "app": {"slug": "github-actions"}}
                         for j in sorted(got.get("jobs") or [], key=lambda j: j.get("id") or 0)]
            return jobs
        except HttpError as e:
            if e.status != 403 or e.limited:
                raise
            raise PermissionError(f"github: the token may read neither the check runs nor the GitHub Actions runs of "
                                  f"{repo}, so the checks its main branch requires are unread. Give it read access "
                                  "to actions") from e

    def unseen_checks(self, repo: str, names: set[str] | list[str]) -> list[str]:
        """Of the checks `names` that `repo`'s default branch requires, those its head shows to this token neither as
        a commit status nor, when GitHub refuses it the check runs (a fine-grained token), as a GitHub Actions job,
        sorted: a check run another app posts, which `main_checks` never sees red (STK-3019; a GitHub App's token reads
        it, STK-2872). [] when the token reads the check runs, or the branch has no commit. Raises PermissionError
        when it may read neither the check runs nor the Actions runs."""
        branch = self._branch(repo)
        try:
            head = self._keep(repo, None, f"/repos/{repo}/commits/{urllib.parse.quote(branch, safe='')}") or {}
        except HttpError as e:
            if e.status in (404, 409):
                return []
            raise
        sha = str(head.get("sha") or "")
        wanted = set(names) - {self.check_context} - set(self._statuses(repo, sha) if sha else {})
        if not sha or not wanted:
            return []
        try:
            self._keep(repo, sha, f"/repos/{repo}/commits/{sha}/check-runs", {"per_page": 1})
            return []
        except HttpError as e:
            if e.status != 403:
                raise
        return sorted(wanted - {str(j.get("name")) for j in self._actions_jobs(repo, sha)})

    def main_checks(self, repo: str) -> dict:
        """What the checks `repo`'s default branch requires (each one reported, when the requirements cannot be read)
        say at its head, the merge check left out: {"sha", "checks": {name: {"state", "run", "url", "jobs"}},
        "required"}. `state` is `success`, `running` while the check runs or waits, `expected` when it never reported
        there, else the word it ended with (`failure`, `error`, `timed_out`, `cancelled`, ...). For a GitHub Actions
        job that ended without passing, `run` is its workflow run and `jobs` that run's jobs that did not pass, the
        names a re-run of the failed jobs runs again. A run someone dispatched by hand is a trial and says nothing (the
        control plane's MAIN_TRIAL_EVENTS, gate/gatekeeper.py:1763). Read again on each call until every check is green
        at the head, then kept for it. "required" is True when `checks` are the checks the branch requires, False when
        the requirements could not be read and they are the checks that reported. A default branch with no commit
        (GitHub answers 404 or 409) has no head: "sha" is None."""
        branch = self._branch(repo)
        try:
            head = self._keep(repo, None, f"/repos/{repo}/commits/{urllib.parse.quote(branch, safe='')}") or {}
        except HttpError as e:
            if e.status in (404, 409):
                return {"sha": None, "checks": {}}
            raise
        sha = str(head.get("sha") or "")
        if not sha:
            return {"sha": None, "checks": {}}
        if repo in self._main and self._main[repo][0] == sha:
            return {"sha": sha, "checks": dict(self._main[repo][1]), "required": self._main[repo][2]}
        required = self._required_once(repo, branch)
        wanted = None if required is None else set(required) - {self.check_context}
        if wanted is not None and not wanted:   # only the merge check: nothing more to read (STK-3019: a fine-grained
            self._main[repo] = (sha, {}, True)  # token's 403 on check runs kept every merge check from posting)
            return {"sha": sha, "checks": {}, "required": True}
        out = self._checks_at(repo, sha, wanted)
        names = set(out) - {self.check_context} if wanted is None else wanted
        checks = {n: out.get(n) or {"state": "expected", "run": None, "url": None, "jobs": []} for n in sorted(names)}
        checks.update(self._lent(repo, branch, head, [n for n, c in checks.items() if c["state"] == "expected"]))
        if all(c["state"] == "success" and not c.get("from") for c in checks.values()):
            self._main[repo] = (sha, checks, wanted is not None)    # a lent verdict is never kept: main's own decides
        return {"sha": sha, "checks": checks, "required": wanted is not None}

    def _checks_at(self, repo: str, sha: str, wanted: set[str] | None, every_run: bool = False) -> dict[str, dict]:
        """{name: {state, run, url, jobs}} of what reported at commit `sha`, as `main_checks` gives each: its statuses,
        then, unless they hold every name `wanted`, its check runs, a run dispatched by hand left out where one did not
        pass, and what an agent's identity posted left out. With `every_run`, `run` is a passed check's run too."""
        agents = {a.lower() for a in self.agents}
        out: dict[str, dict] = {c: {"state": "running" if state == "pending" else state, "run": None, "url": None,
                                    "jobs": []}
                                for c, (state, by) in self._statuses(repo, sha).items() if by.lower() not in agents}
        if wanted is None or wanted - set(out):
            runs = [r for r in self._check_runs(repo, sha)
                    if f"{(r.get('app') or {}).get('slug') or ''}[bot]".lower() not in agents]
            if any(_run_of(r) and not _passed(r) for r in runs):
                runs = [r for r in runs if _run_of(r) not in self._trials(repo, sha)]
            latest = {str(r.get("name")): r for r in runs}         # oldest first: a re-run's result replaces the first
            for name, r in latest.items():
                done = r.get("status") == "completed"
                state = "success" if _passed(r) else str(r.get("conclusion") or "failure") if done else "running"
                run = _run_of(r)
                out[name] = {"state": state, "run": run if every_run or state not in ("success", "running") else None,
                             "url": r.get("html_url") or r.get("details_url"),
                             "jobs": sorted(n for n, x in latest.items() if run and _run_of(x) == run
                                            and x.get("status") == "completed" and not _passed(x))
                             if state not in ("success", "running") else []}
        return out

    def _lent(self, repo: str, branch: str, head: dict, names: list[str]) -> dict[str, dict]:
        """For the checks of `names`, which never reported at main's head: the verdict each has at the head of the pull
        request whose merge made that head, where its run checked main's exact tree (STK-5601). A repository whose CI
        runs only on pull requests and a schedule otherwise has no verdict at a fix's merge until its next
        scheduled run. The proof: the head's tree is the pull request head's, and that head holds main's commit before
        the merge (the head's first parent), so the run on it checked the same tree whether it ran on the head or on
        GitHub's merge of it with its base. A merge queue's or a squash onto a moved main fails it and lends nothing.
        Each lent check carries `from`: {change, sha, run}; one still running on the change lends nothing. The run is
        None, so nothing runs a merged pull request's jobs again; a later run of main's own reports at the head and
        takes its place."""
        sha = str(head.get("sha") or "")
        tree = str(((head.get("commit") or {}).get("tree") or {}).get("sha") or "")
        parents = [str(p.get("sha") or "") for p in head.get("parents") or []]
        if not names or not tree or not parents or not parents[0]:
            return {}
        kept = self._lender.get(repo)
        if kept and kept[0] == sha:
            made = kept[1]
        else:
            decided, made = self._lender_of(repo, branch, sha, tree, parents[0])
            if decided:                         # a link GitHub has not made yet is read again on the next pass
                self._lender[repo] = (sha, made)
        if made is None:
            return {}
        number, at = made
        got = self._checks_at(repo, at, set(names), every_run=True)
        return {n: {**got[n], "run": None, "from": {"change": number, "sha": at, "run": got[n]["run"]}}
                for n in names if n in got and got[n]["state"] != "running"}

    def _lender_of(self, repo: str, branch: str, sha: str, tree: str,
                   parent: str) -> tuple[bool, tuple[int, str] | None]:
        """(decided, lender) for `_lent`: lender is (number, head) of the pull request merged into `branch` as commit
        `sha` whose head has the tree `tree` and holds `parent`, else None. Decided once GitHub links `sha` to a merged
        pull request with a head, whatever its facts prove, or refuses the read for good (no such commit, no access);
        undecided while it links none yet (it links a merge to its pull request a while after it, so that answer is
        never kept and the next pass reads it again). Any other failure raises, and the next pass reads it again."""
        try:
            prs = self.http.get(f"/repos/{repo}/commits/{sha}/pulls") or []
            pr = next((p for p in prs if p.get("merged_at") and p.get("merge_commit_sha") == sha
                       and (p.get("base") or {}).get("ref") == branch), None)
            at = str(((pr or {}).get("head") or {}).get("sha") or "")
            if not at:
                return False, None
            same = str(((self._keep(repo, at, f"/repos/{repo}/git/commits/{at}") or {}).get("tree") or {}).get("sha")
                       or "") == tree           # another tree proves nothing
            holds = same and (self._keep(repo, at, f"/repos/{repo}/compare/{parent}...{at}") or {}).get("status") in (
                "ahead", "identical")           # else its run may have checked it with an older main merged in
        except HttpError as e:
            if not _final(e):
                raise
            return True, None
        return True, (int(pr["number"]), at) if holds else None

    def _trials(self, repo: str, sha: str) -> set[int]:
        """The workflow runs at commit `sha` that someone dispatched by hand: a trial, never main's verdict. Empty when
        the token may not list the runs."""
        try:
            flows = (self._keep(repo, sha, f"/repos/{repo}/actions/runs", {"head_sha": sha, "per_page": 100})
                     or {}).get("workflow_runs") or []
        except HttpError as e:
            if e.status != 403:
                raise
            return set()
        return {int(f["id"]) for f in flows if f.get("event") == "workflow_dispatch" and f.get("id")}

    def red_jobs(self, repo: str, sha: str) -> list[str]:
        """The checks at commit `sha` that ended without passing, by name, sorted: its statuses and check runs, the
        latest of each name, the merge check and what an agent's identity posted left out. What a change is red in,
        job by job, where the default branch requires only a check that sums them up."""
        agents = {a.lower() for a in self.agents}
        red = {c for c, (state, by) in self._statuses(repo, sha).items() if state in RED and by.lower() not in agents}
        latest = {str(r.get("name")): r for r in self._check_runs(repo, sha)
                  if f"{(r.get('app') or {}).get('slug') or ''}[bot]".lower() not in agents}
        red |= {n for n, r in latest.items() if r.get("status") == "completed" and not _passed(r)}
        return sorted(red - {self.check_context})

    def started(self, repo: str, sha: str) -> bool:
        """Whether GitHub started a pull request's GitHub Actions run at commit `sha`, queued or later (base.py
        `started`): it starts none for a pull request in conflict with its base, while a required check that needs the
        run's other jobs reports only once they end. Raises PermissionError when the token may not list the runs."""
        try:
            got = self._keep(repo, sha, f"/repos/{repo}/actions/runs", {"head_sha": sha, "event": "pull_request",
                                                                       "per_page": 1}) or {}
        except HttpError as e:
            if e.status != 403:
                raise
            raise PermissionError(f"github: the token may not list {repo}'s GitHub Actions runs, so whether a change's "
                                  f"checks started at {sha[:7]} is unread. Give it read access to actions") from e
        return bool(got.get("total_count") or got.get("workflow_runs"))

    def red_runs(self, repo: str, sha: str, names: Sequence[str]) -> list[int]:
        """The GitHub Actions workflow runs behind the checks of `names` that ended without passing at commit `sha`
        (each name's latest check run, what an agent's identity posted left out), sorted, each once: what
        `rerun_failed` runs again. A status, or a check run that is no Actions job, has none."""
        agents, wanted = {a.lower() for a in self.agents}, {str(n) for n in names}
        latest = {str(r.get("name")): r for r in self._check_runs(repo, sha)
                  if f"{(r.get('app') or {}).get('slug') or ''}[bot]".lower() not in agents}
        return sorted({run for n, r in latest.items() if n in wanted and r.get("status") == "completed"
                       and not _passed(r) and (run := _run_of(r))})

    def rerun_failed(self, repo: str, run: int) -> None:
        """Run the jobs of workflow run `run` that did not pass again, in that run (a new attempt of it), and the jobs
        that wait on them. NotStarted when GitHub turned the request away with a 4xx (a token without write access to
        actions, a run too old to run again), of kind RUN_GOING when its 403 says the run is still going ("This workflow
        is already running": asked again once it has ended, STK-4870); no answer or a 5xx raises as it came."""
        refuse(self, "git")
        try:
            self.http.send("POST", f"/repos/{repo}/actions/runs/{int(run)}/rerun-failed-jobs", {})
        except HttpError as err:
            if err.status >= 500:
                raise
            if err.status == 403 and b"already running" in (err.body or b"").lower():   # a wait, nobody's (STK-4870)
                raise NotStarted("github", repo, f"run {run} is still going, so GitHub runs its failed jobs again only "
                                                 f"once it has ended: {err}", kind=RUN_GOING) from err
            if err.status == 403:               # the token may not: a person re-runs it (STK-4125)
                raise Unpermitted("github", f"the re-run of {repo}'s run {run}", "actions: write",
                                  f"GitHub turned the re-run of run {run}'s failed jobs away: {err}. It needs write "
                                  "access to actions", how=[f"gh run rerun {int(run)} --failed --repo {repo}"],
                                  url=f"{self._web()}/{repo}/actions/runs/{int(run)}") from err
            raise NotStarted("github", repo, f"GitHub turned the re-run of run {run}'s failed jobs away: {err}. "
                                             "It needs write access to actions") from err

    def same_as_base(self, repo: str, sha: str, base: str, files: list[dict], paths: Sequence[str] = ()) -> list[str]:
        """The paths of a change at head `sha` whose content there equals what the commit `base` (its base branch's
        tip) holds: of `files` (as `open_changes` lists them: path, status, blob), each whose blob is the base's, or
        that both removed; and of `paths`, a renamed file's earlier name the base removed too. GitHub lists a pull
        request's files against the commit it parted from its base at, so a file the base has since taken as it is
        still shows there (STK-3403). One compare per head and base tip, kept; [] when the change is not behind, or
        the base changed so many files that the list may be cut (then every path is judged)."""
        key = (repo, sha, base)
        if key not in self._same:
            got = self.http.get(f"/repos/{repo}/compare/{sha}...{base}") or {}
            listed = got.get("files") or []
            theirs = {str(f["filename"]): (None if f.get("status") == "removed" else str(f.get("sha") or ""))
                      for f in listed if f.get("filename")} if got.get("ahead_by") and len(listed) < COMPARED_AT_MOST \
                else {}
            self._same = {k: v for k, v in self._same.items() if k[:2] != key[:2]}     # one base tip per head
            self._same[key] = theirs
        theirs = self._same[key]
        mine = {str(f.get("path")): f for f in files}
        out = [p for p, f in mine.items() if p in theirs and (
            theirs[p] is None if f.get("status") == "removed" else bool(f.get("sha")) and theirs[p] == f.get("sha"))]
        return out + [str(p) for p in paths if p not in mine and p in theirs and theirs[p] is None]

    def failures(self, repo: str, sha: str, names: list[str]) -> dict[str, tuple[list[str], str | None, list[tuple]]]:
        """{check: (the steps that failed, the end of its log, the other jobs)} for each of `names` at commit `sha`,
        from its GitHub Actions job (the latest attempt). The other jobs are those of the same run and attempt that
        ended `failure`, `cancelled` or `timed_out`, but none of `names`, which have their own entries: each (job, how
        it ended, its failed steps, the end of its log), in the run's order. A check that only collects other jobs'
        results (`needs`) says in its own log only which went red (STK-3587). How it ended is GitHub's word, "cancelled
        (time limit)" for a job GitHub stopped at its time limit. ([], None, []) for a check that is no Actions job
        there, and None for a log the token may not read. Never raises for a read it may not make: the caller says the
        log was not readable."""
        out: dict[str, tuple[list[str], str | None, list[tuple]]] = {str(n): ([], None, []) for n in names}
        try:
            jobs = self._actions_jobs(repo, sha)
        except (PermissionError, HttpError):
            return out
        read: dict[object, tuple[list[str], str | None, bool]] = {}

        def evidence(job: dict) -> tuple[list[str], str | None, bool]:
            """(its failed steps, the end of its log, whether the log says it hit its time limit), read once a call."""
            if job.get("id") not in read:
                steps = [str(st.get("name")) for st in job.get("steps") or [] if st.get("conclusion") in FAILED_STEP]
                try:
                    log = self.http.download(f"/repos/{repo}/actions/jobs/{job['id']}/logs").decode("utf-8", "replace")
                except (HttpError, _http.TransportError, KeyError):
                    log = ""
                read[job.get("id")] = (steps, log_tail(log) or None, bool(TIME_LIMIT.search(log)))
            return read[job.get("id")]

        for name in out:
            job = next((j for j in reversed(jobs) if str(j.get("name")) == name), None)
            if job is None:
                continue
            others = []
            for j in jobs:
                if str(j.get("name")) in out \
                        or (j.get("run_id"), j.get("run_attempt")) != (job.get("run_id"), job.get("run_attempt")) \
                        or j.get("status") != "completed" or j.get("conclusion") not in FAILED_STEP:
                    continue
                steps, text, limit = evidence(j)
                limited = j.get("conclusion") == "timed_out" or limit
                ended = "cancelled (time limit)" if limited else str(j["conclusion"])
                others.append((str(j.get("name")), ended, steps, text))
            steps, text, _ = evidence(job)
            out[name] = (steps, text, others)
        return out

    def sizes(self, repo: str, sha: str, paths: list[str]) -> dict[str, int | None]:
        """{path: bytes} of each of `paths` that is a file at commit `sha`: by GraphQL, 100 files a query, else one
        contents read a file. A path that is no file there (removed, a folder, a submodule) is left out; a file whose
        size GitHub did not give (a null `byteSize`) is None, so the merge check holds it instead of taking it for no
        file (STK-3012). A commit's sizes do not change, so each path is read once per commit, and an unread size
        again on the next call."""
        known = self._sizes.setdefault((repo, sha), {})
        todo = [p for p in dict.fromkeys(paths) if p not in known]
        unread: set[str] = set()
        if todo:                                # kept only once read: a failed read is not taken for no file
            got = self._read_sizes(repo, sha, todo)
            unread = {p for p, n in got.items() if n is None}
            known.update({p: got.get(p) for p in todo if p not in unread})
        return {p: known.get(p) for p in paths if p in unread or known.get(p) is not None}

    def patches(self, repo: str, sha: str, paths: list[str]) -> dict[str, str | None]:
        """{path: its unified diff} of each of `paths` in the change whose head is `sha`, from where it branched off the
        default branch (the merge base, as GitHub diffs a pull request) to the head: for a file whose patch GitHub left
        out (a diff too large to show), so the merge check reads its credential names (core.gate) instead of holding it.
        Read with git in the blobless clone `merged_tree` keeps, with this connection's own access; a blob comes over as
        git reads it. None for a path git could not give: no clone here, a fetch refused, a binary file. A head's diffs
        do not change, so each is read once."""
        known = self._patches.setdefault((repo, sha), {})
        todo = [p for p in dict.fromkeys(paths) if p not in known]
        if todo and self.clones and self.git_remote and repo in self.repos and re.fullmatch(r"[0-9a-f]{40}", sha):
            try:
                known.update(self._read_patches(repo, sha, todo))
            except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
                pass                            # unread: the merge check holds the file, as before
        return {p: known.get(p) for p in paths}

    def _read_patches(self, repo: str, sha: str, paths: list[str]) -> dict[str, str]:
        """{path: diff} for each of `paths` git diffs as text, from the merge base of the default branch and `sha`."""
        d, _, env = self._merges(repo, self._branch(repo), sha)
        out: dict[str, str] = {}
        for path in paths:
            diff = _run(TREES_GIT + ["-C", str(d), "diff", "--no-color", "--no-ext-diff", "--no-renames",
                                     f"refs/mandately/base...{sha}", "--", path], env)
            body = diff[diff.find("\n@@") + 1:] if "\n@@" in diff else ""
            if body and not re.search(r"^Binary files .* differ$", diff, re.M):
                out[path] = body
        return out

    def _read_sizes(self, repo: str, sha: str, paths: list[str]) -> dict[str, int | None]:
        """{path: bytes, or None for a file of no size given}; a path that is no file is left out."""
        out: dict[str, int | None] = {}
        if not self.graphql:
            for path in paths:
                try:
                    got = self.http.get(f"/repos/{repo}/contents/{urllib.parse.quote(path)}", {"ref": sha})
                except HttpError as e:
                    if e.status == 404:
                        continue
                    raise
                if isinstance(got, dict) and got.get("type") == "file":
                    out[path] = got["size"] if isinstance(got.get("size"), int) else None
            return out
        owner, name = repo.split("/", 1)
        for i in range(0, len(paths), 100):
            part = paths[i:i + 100]
            fields = " ".join(f"f{k}: object(expression: $e{k}) {{ ... on Blob {{ byteSize }} }}"
                              for k in range(len(part)))
            args = "".join(f", $e{k}: String!" for k in range(len(part)))
            data = self.query(f"query($owner: String!, $name: String!{args}) "
                              f"{{ repository(owner: $owner, name: $name) {{ {fields} }} }}",
                              {"owner": owner, "name": name, **{f"e{k}": f"{sha}:{p}" for k, p in enumerate(part)}})
            got = (data or {}).get("repository") or {}
            for k, path in enumerate(part):
                blob = got.get(f"f{k}") or {}  # null: no object there; {}: a tree or a submodule, not a blob
                if "byteSize" in blob:
                    out[path] = blob["byteSize"] if isinstance(blob["byteSize"], int) else None
        return out

    def merge(self, repo: str, number: int, sha: str) -> str | None:
        """Merge pull request `number` of `repo` at its head `sha` only, by `merges`: the merge commit."""
        refuse(self, "git")
        if not self.merges:
            raise NotImplementedError("github: `merges` is off, so Mandately merges nothing")
        if repo not in self.repos:
            raise ValueError(f"github: {repo} is not one of this connection's repos")
        if not SHA.match(str(sha)):
            raise ValueError("github: a merge names its head by a full commit sha (40 hex characters)")
        try:
            done = self.http.send("PUT", f"/repos/{repo}/pulls/{int(number)}/merge",
                                  {"sha": sha, "merge_method": self.merges})
        except HttpError as e:
            if e.status == 405:                     # GitHub's answer for a pull request it will not merge
                said = _said(e)
                raise Refused("github", f"{repo}#{number}", said, rule=bool(RULE_SAID.search(said)),
                              expected=bool(EXPECTED_SAID.search(said))) from e
            raise
        return str(done["sha"]) if isinstance(done, dict) and done.get("sha") else None

    def update_branch(self, repo: str, number: int, sha: str) -> dict:
        """Bring pull request `number` of `repo` up to date with its base, at its head `sha` only: {"state": "updated"}
        once GitHub took the update (its new head follows), or {"state": "conflict", "files": [...]} when it cannot
        merge its base in, with the files changed on both sides since they parted (GitHub does not name the
        conflicting ones). It updates only when being behind is why GitHub refused it (`_why_behind`); else it raises
        Refused, as it does when its head is no longer `sha`, or it is neither behind nor in conflict. RuntimeError
        while GitHub has not worked out whether it merges. Never retried after a server error."""
        refuse(self, "git")
        if not self.merges:
            raise NotImplementedError("github: `merges` is off, so Mandately updates nothing")
        ref = f"{repo}#{number}"
        what, base, why = self._why_behind(repo, number, sha, "an update")
        if what == "conflict":
            return {"state": "conflict", "files": self._both_sides(repo, base, sha)}
        if what == "unknown":
            raise RuntimeError(f"github: {why}")
        if what == "other":
            raise Refused("github", ref, why, "updated")
        try:
            self.http.send("PUT", f"/repos/{repo}/pulls/{int(number)}/update-branch", {"expected_head_sha": sha})
        except HttpError as e:
            if e.status == 422:                     # GitHub's answer for a merge of the base it cannot make
                return {"state": "conflict", "files": self._both_sides(repo, base, sha)}
            raise
        return {"state": "updated"}

    def update_echoes(self, repo: str, number: int, sha: str, echoes: Sequence[str]) -> dict:
        """Bring pull request `number` of `repo` up to date with its base at its head `sha` only, where GitHub's own
        update conflicts, over the files `echoes` names, copies of main a board runtime made (K36, STK-5115): in the
        clone `merged_tree` keeps, the commits since it parted from its base that change echoes only are taken out
        (adapters.gitwork `drop`), the base's tip is merged in with each echo at the tip's version (`merge`), and the
        merge commit is pushed to the pull request's branch while that branch is still at `sha`. {"state": "updated",
        "sha": the new head, "dropped": the commits taken out}, or {"state": "conflict", "files": [...]}, the files
        that conflict and are no echo, with nothing pushed. Raises as `update_branch` does, and Refused for a branch in
        another repository, which the connection cannot push to."""
        refuse(self, "git")
        if not self.merges:
            raise NotImplementedError("github: `merges` is off, so Mandately updates nothing")
        if not self.clones or not self.git_remote:
            raise NotImplementedError("github: this machine keeps no clone of the repository to merge in")
        ref = f"{repo}#{number}"
        pr = self.http.get(f"/repos/{repo}/pulls/{int(number)}") or {}
        head, base = pr.get("head") or {}, str((pr.get("base") or {}).get("ref") or self._branch(repo))
        if head.get("sha") != sha:
            raise Refused("github", ref, f"its head moved to {str(head.get('sha') or 'nothing')[:7]}", "updated")
        if (head.get("repo") or {}).get("full_name", repo) != repo:
            raise Refused("github", ref, "its branch is in another repository, which this connection does not push to",
                          "updated")
        d, tip, reach = self._merges(repo, base, sha)

        def git(*args: str, input: str | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
            return subprocess.run(TREES_GIT + ["-C", str(d), *args], input=input, capture_output=True, text=True,
                                  timeout=900, env={**reach, **(env or {})})
        mine, dropped = gitwork.drop(git, sha, _run(TREES_GIT + ["-C", str(d), "merge-base", sha, tip]).strip(), echoes)
        new, files = gitwork.merge(git, mine, tip, echoes, MERGER)
        if new is None:
            return {"state": "conflict", "files": files}
        self._push(repo, str(d), new, str(head.get("ref")), sha)
        return {"state": "updated", "sha": new, "dropped": dropped}

    def behind(self, repo: str, number: int, sha: str) -> bool | None:
        """Would `update_branch` bring pull request `number` of `repo` up to date at its head `sha` now: being behind
        its base is why GitHub would not merge it, and it merges cleanly (`_why_behind`)? None while GitHub has not
        worked out whether it merges. A read: it writes nothing, whatever `writes` and `merges` say."""
        what, _, _ = self._why_behind(repo, number, sha, "a read")
        return None if what == "unknown" else what == "behind"

    def _why_behind(self, repo: str, number: int, sha: str, act: str) -> tuple[str, str, str]:
        """GitHub's word on pull request `number` of `repo` at its head `sha`, the one reading `update_branch` and
        `behind` share: (what, its base branch, why). `what` is "behind" (being behind its base is why GitHub would not
        merge it, and it merges cleanly: GitHub says so, `mergeable_state` behind, or it is behind and the base
        requires its branches to be up to date, `up_to_date_required`), "conflict" (`mergeable` false or
        `mergeable_state` dirty), "unknown" (GitHub has not worked out yet whether it merges), or "other" (its head
        moved, it is neither behind nor in conflict, or being behind is not why GitHub refused it), `why` saying which.
        `act` names the caller in a mistake: ValueError for a repository the connection does not name or a head that
        is no full commit sha."""
        if repo not in self.repos:
            raise ValueError(f"github: {repo} is not one of this connection's repos")
        if not SHA.match(str(sha)):
            raise ValueError(f"github: {act} names its head by a full commit sha (40 hex characters)")
        ref = f"{repo}#{number}"
        pr = self.http.get(f"/repos/{repo}/pulls/{int(number)}") or {}
        head = str((pr.get("head") or {}).get("sha") or "")
        if head != sha:
            return "other", "", f"its head moved to {head[:7] or 'nothing'}"
        base = str((pr.get("base") or {}).get("ref") or self._branch(repo))
        if pr.get("mergeable") is False or pr.get("mergeable_state") == "dirty":
            return "conflict", base, f"it conflicts with {base}"
        if pr.get("mergeable") is None:
            return "unknown", base, f"GitHub has not worked out yet whether {ref} merges"
        if pr.get("mergeable_state") != "behind":   # GitHub's word that being behind is why it would not merge
            ahead = self.http.get(f"/repos/{repo}/compare/{sha}...{urllib.parse.quote(base, safe='')}") or {}
            if not ahead.get("ahead_by"):
                return "other", base, f"it is neither behind {base} nor in conflict with it"
            if not self.up_to_date_required(repo, base):     # behind, but GitHub refused it for another reason
                return "other", base, (f"{base} does not require its branches to be up to date, so being behind it "
                                       "is not why GitHub refused the merge")
        return "behind", base, f"it is behind {base}"

    def _both_sides(self, repo: str, base: str, sha: str) -> list[str]:
        """The files changed both on `base` and on the branch at `sha` since they parted, sorted."""
        b = urllib.parse.quote(base, safe="")
        mine = _file_paths((self.http.get(f"/repos/{repo}/compare/{b}...{sha}") or {}).get("files") or [])
        theirs = _file_paths((self.http.get(f"/repos/{repo}/compare/{sha}...{b}") or {}).get("files") or [])
        return sorted(set(mine) & set(theirs))

    def workflows(self, repo: str, paths: Sequence[str] | None = None) -> list[str]:
        """The deploy workflows of `repo` a deploy of changes with these `paths` starts, in the connection's order:
        each whose `paths` one of them matches, and each with no `paths` when one of them matches no entry's `paths`.
        Every one when `paths` is None (unknown) or no entry names paths; [] when the connection names none."""
        flows = self.deploy_workflows.get(repo) or []
        if paths is None or not any(f["paths"] for f in flows):
            return [f["workflow"] for f in flows]

        def hit(path: str, f: dict) -> bool:
            return any(fnmatch(path, g) for g in f["paths"] or [])
        rest = any(not any(hit(p, f) for f in flows) for p in paths)
        return [f["workflow"] for f in flows if (any(hit(p, f) for p in paths) if f["paths"] else rest)]

    def after(self, repo: str, workflow: str) -> str | None:
        """The deploy workflow of `repo` that `workflow` starts after, as its entry's `after` names it, else None: one
        `ship` starts it once that one shipped, at the commit that one shipped."""
        return next((f["after"] for f in self.deploy_workflows.get(repo) or [] if f["workflow"] == workflow), None)

    def environment(self, repo: str, workflow: str) -> str | None:
        """The deployment environment the deploy workflow `workflow` of `repo` comes back from, as the connection names
        it: required, and its own, where the repository has several."""
        return next((f["environment"] for f in self.deploy_workflows.get(repo) or [] if f["workflow"] == workflow), None)

    def deploy(self, repo: str, sha: str, workflow: str | None = None, paths: Sequence[str] | None = None,
               behind: bool = False, base: str | None = None, requests: list[dict] | None = None,
               pinned: bool = False) -> dict:
        """Start `repo`'s deploy workflow `workflow` (its only one when None) at its default branch, with its inputs,
        while that branch is at `sha`, the commit the Shipper judged: {sha, workflow, branch}, with `inputs` (the names
        sent), `values` (each input's value as sent, which the Shipper reads for ship.yml `deploy.nothing` and never
        records) and `environment` when the entry has them. `paths` are the changes' paths, for an input's command. With
        `behind`, a workflow whose entry has `after` (and so an input that carries `{sha}`) starts at `sha` though the
        branch moved past it: the commit the workflow it starts after shipped. With `pinned` (ship.yml `pin`), a
        workflow with an input that carries `{sha}` starts `sha` the same way, the commit the departure fixed, and one
        without raises Refused: it builds only its branch's head. The answer then names that head (`head`), where its
        deployment comes back. Its head elsewhere raises Refused,
        before any write; an input whose command fails, ValueError, before any read; a failed head read, or a 4xx on
        the dispatch, NotStarted. No answer or a 5xx on the dispatch raises as it came: the run may have started."""
        refuse(self, "git")
        flow = self._flow(repo, workflow)
        workflow = flow["workflow"]
        if not SHA.match(str(sha)):
            raise ValueError("github: a deploy names the commit it ships by a full commit sha (40 hex characters)")
        inputs = self._inputs(repo, sha, flow, paths, base, requests)
        try:
            branch = self._branch(repo)
            head = (self.http.get(f"/repos/{repo}/git/ref/heads/{urllib.parse.quote(branch)}") or {})["object"]["sha"]
        except Exception as err:  # noqa: BLE001 - a failed read comes before any write: nothing started
            raise NotStarted("github", repo, f"could not read its default branch's head: {err}") from err
        builds = any(isinstance(v, str) and "{sha}" in v for v in flow["inputs"].values())   # a run of that commit
        if head != sha and pinned and not builds:
            raise Refused("github", repo, f"{workflow} builds only {branch}'s head, which is at {head[:7]}, past the "
                                          f"pinned commit {sha[:7]}", "deployed")
        if head != sha and not (behind and flow["after"]) and not pinned:   # a merge Mandately has not read: unjudged
            raise Refused("github", repo, f"{branch} is at {head[:7]}, a commit Mandately has not read yet, not at "
                                          f"{sha[:7]}, the newest merge it judged", "deployed")
        try:
            self.http.send("POST", f"/repos/{repo}/actions/workflows/{urllib.parse.quote(workflow, safe='')}"
                                   "/dispatches", {"ref": branch, **({"inputs": inputs} if inputs else {})})
        except HttpError as err:
            if err.status >= 500:                   # the run may have started: never asked again
                raise
            raise NotStarted("github", repo, f"GitHub turned the dispatch away: {err}") from err
        return {"sha": sha, "workflow": workflow, "branch": branch,
                **({"inputs": sorted(inputs), "values": dict(inputs)} if inputs else {}),
                **({"environment": flow["environment"]} if flow["environment"] else {}),
                **({"head": head} if head != sha else {})}

    def _flow(self, repo: str, workflow: str | None) -> dict:
        """The deploy workflow entry `workflow` of `repo` (its only one when None); ValueError when the connection names
        none, or several and `workflow` is None."""
        flows = self.deploy_workflows.get(repo) or []
        if not flows:
            raise ValueError(f"the git connection names no deploy for {repo} under `deploy_workflows`")
        if workflow is None and len(flows) > 1:
            raise ValueError(f"the git connection names {len(flows)} deploy workflows for {repo}, so a deploy names "
                             "the one it starts")
        flow = flows[0] if workflow is None else next((f for f in flows if f["workflow"] == workflow), None)
        if flow is None:
            raise ValueError(f"the git connection names no deploy workflow {workflow} for {repo}")
        return flow

    def inputs(self, repo: str, sha: str, workflow: str | None = None, paths: Sequence[str] | None = None,
               base: str | None = None, requests: list[dict] | None = None) -> dict[str, str]:
        """The inputs `deploy` would send for a deploy of `repo` at `sha` by `workflow`, with the same arguments, read
        before it starts and sent nowhere: the Shipper reads whether it rolls nothing (ship.yml `deploy.nothing`)
        before a preflight run that is only for some deploys (`when`). ValueError as `deploy` raises it, before any
        read of GitHub; a read, so it works with writes off too."""
        return self._inputs(repo, sha, self._flow(repo, workflow), paths, base, requests)

    def _inputs(self, repo: str, sha: str, flow: dict, paths: Sequence[str] | None, base: str | None = None,
                requests: list[dict] | None = None) -> dict[str, str]:
        """A deploy workflow's inputs for a deploy of `repo` at `sha`: each literal with `{sha}` in it made the commit,
        and each command's output. A command also gets MANDATELY_BASE, the commit the workflow's last successful deploy
        shipped (unset before the first), and MANDATELY_REQUESTS, the requests the deploy carries as JSON
        ([{issue, metadata}]), the Shipper's (STK-3042 B20). Without `paths` (a carried change's are unknown) and with
        a base, MANDATELY_PATHS is the files git shows changed between the base and `sha` (`_range_paths`, STK-3438). The files an input names (`files:`) are brought first, at
        `sha` and at the base, with this process's own access: in a blobless clone (the stack's) a file's contents come
        from the remote on first read, which a command given no token cannot do. ValueError names an input whose
        command failed."""
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ}
        env.update({"MANDATELY_REPO": repo, "MANDATELY_SHA": sha, "MANDATELY_WORKFLOW": flow["workflow"]})
        if paths is None and base:
            paths = self._range_paths(base, sha)
        if paths is not None:
            env["MANDATELY_PATHS"] = "\n".join(paths)
        if base:
            env["MANDATELY_BASE"] = base
        if requests is not None:
            env["MANDATELY_REQUESTS"] = json.dumps(requests, sort_keys=True)
        wanted = sorted({f for v in flow["inputs"].values() if isinstance(v, dict) for f in v.get("files", [])})
        if wanted and self.folder is not None:      # a read that fails changes nothing: the command says what it lacks
            lines = [f"{at}:{f}\n" for at in (sha, base) if at for f in wanted]
            subprocess.run(["git", "-C", str(self.folder), "cat-file", "--batch"], input="".join(lines).encode(),
                           capture_output=True, timeout=INPUT_TIMEOUT)
        out = {}
        for name, v in flow["inputs"].items():
            if isinstance(v, dict):
                try:
                    out[name] = run_input(v["run"], env, self.folder)
                except ValueError as err:
                    raise ValueError(f"the input `{name}` of {flow['workflow']} has no value: {err}") from err
            else:
                out[name] = v.replace("{sha}", sha)
        return out

    def _range_paths(self, base: str, sha: str) -> list[str] | None:
        """The files git shows changed between `base` and `sha` in the repository's folder, sorted: a deploy input's
        paths when the Shipper could not give them (a carried change merged while it was off, STK-3438), as the
        team's previous system diffed the range from the last shipped commit. Names only, with no rename detection,
        so a blobless clone reads its trees and brings no file. None, so the command gets no paths, as before, when
        there is no folder, git lacks one of the commits, or the read fails: never a guess."""
        if self.folder is None or not SHA.match(str(base)) or not SHA.match(str(sha)):
            return None
        try:
            p = subprocess.run(["git", "-C", str(self.folder), "diff", "--name-only", "--no-renames", "-z", base, sha],
                               capture_output=True, timeout=INPUT_TIMEOUT, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if p.returncode:
            return None
        return sorted({x for x in p.stdout.decode("utf-8", "replace").split("\0") if x})

    # --- a check after a deploy (ship.yml `smoke`, STK-3033) ---------------------------------------------------------
    def run_workflow(self, repo: str, workflow: str) -> dict:
        """Start the workflow `workflow` of `repo` at its default branch, a check after a deploy: {workflow, branch}.
        A failed read of the branch, or a 4xx on the dispatch, raises NotStarted; no answer or a 5xx raises as it came:
        the run may have started."""
        refuse(self, "git")
        if repo not in self.repos:
            raise ValueError(f"{repo} is not one of the git connection's repos")
        try:
            branch = self._branch(repo)
        except Exception as err:  # noqa: BLE001 - a failed read comes before any write: nothing started
            raise NotStarted("github", repo, f"could not read its default branch: {err}") from err
        try:
            self.http.send("POST", f"/repos/{repo}/actions/workflows/{urllib.parse.quote(workflow, safe='')}"
                                   "/dispatches", {"ref": branch})
        except HttpError as err:
            if err.status >= 500:
                raise
            raise NotStarted("github", repo, f"GitHub turned the dispatch of {workflow} away: {err}") from err
        return {"workflow": workflow, "branch": branch}

    def workflow_run(self, repo: str, workflow: str, since: datetime, run: int | None = None,
                     skip: Sequence[int] = ()) -> dict | None:
        """The run `run` of `workflow`, or else the first run a dispatch of it created at or after `since` that is not
        one of `skip`, the runs other checks claimed: {id, state, url}, `state` `running` until it completed, then
        GitHub's conclusion. None while GitHub shows no such run."""
        if run is not None:
            r = self.http.get(f"/repos/{repo}/actions/runs/{int(run)}") or {}
        else:
            runs = (self.http.get(f"/repos/{repo}/actions/workflows/{urllib.parse.quote(workflow, safe='')}/runs",
                                  {"event": "workflow_dispatch", "created": f">={_iso(since)}", "per_page": 100})
                    or {}).get("workflow_runs") or []
            runs = [r for r in runs if (_ts(r.get("created_at")) or since) >= since and r.get("id") not in set(skip)]
            if not runs:
                return None
            r = min(runs, key=lambda r: (_ts(r.get("created_at")) or since, r.get("id") or 0))
        done = r.get("status") == "completed"
        return {"id": r.get("id"), "state": (r.get("conclusion") or "unknown") if done else "running",
                "url": r.get("html_url")}

    # --- a deploy's run: its jobs and steps, the runs in flight, one job again (ship.yml `deploy.steps`, STK-3458) ---
    def run_jobs(self, repo: str, workflow: str | None, since: datetime, run: int | None = None,
                 sha: str | None = None) -> dict | None:
        """The run `run` of the deploy workflow `workflow` (the repository's only one when None), or else the first run
        a dispatch of it created at or after `since`, one at the commit `sha` before any other (a run started by hand
        at another commit in the same minute is not the deploy's): {id, url, attempt, done, jobs: [{name, conclusion,
        steps: [{name, conclusion}]}]}, its latest attempt's jobs. `done` once the run completed and every job ended:
        a job read before its end (no conclusion yet, or one that passed or failed with a step still without its
        conclusion and no failed step) is not done, as GitHub may show a run completed a moment before its last job.
        None while GitHub shows no such run."""
        if run is None:
            workflow = workflow or self._only_workflow(repo)
            runs = (self.http.get(f"/repos/{repo}/actions/workflows/{urllib.parse.quote(workflow, safe='')}/runs",
                                  {"event": "workflow_dispatch", "created": f">={_iso(since)}", "per_page": 100})
                    or {}).get("workflow_runs") or []
            runs = [r for r in runs if (_ts(r.get("created_at")) or since) >= since]
            runs = [r for r in runs if sha and (r.get("head_sha") == sha or sha in str(r.get("display_title") or ""))] \
                or runs                     # a pinned run's head is main at the dispatch; its name has what it built
            if not runs:
                return None
            run = min(runs, key=lambda r: (_ts(r.get("created_at")) or since, r.get("id") or 0)).get("id")
        r = self.http.get(f"/repos/{repo}/actions/runs/{int(run)}") or {}
        jobs = (self.http.get(f"/repos/{repo}/actions/runs/{int(run)}/jobs", {"per_page": 100}) or {}).get("jobs") or []

        def ended(j: dict) -> bool:
            steps = j.get("steps") or []
            if not j.get("conclusion") or j.get("status") not in (None, "completed"):
                return False
            if j["conclusion"] not in ("success", "failure"):
                return True                     # cancelled or skipped: its steps that never started have no conclusion
            return any(st.get("conclusion") == "failure" for st in steps) or all(st.get("conclusion") for st in steps)
        return {"id": r.get("id") or int(run), "url": r.get("html_url"), "attempt": int(r.get("run_attempt") or 1),
                "done": r.get("status") == "completed" and all(ended(j) for j in jobs),
                "jobs": [{"name": str(j.get("name")), "conclusion": j.get("conclusion") or None,
                          "steps": [{"name": str(st.get("name")), "conclusion": st.get("conclusion") or None}
                                    for st in j.get("steps") or []]} for j in jobs]}

    def in_flight(self, repo: str, workflow: str | None) -> list[dict]:
        """The runs of the deploy workflow `workflow` (the repository's only one when None) that have not completed,
        newest first: [{id, url}]."""
        workflow = workflow or self._only_workflow(repo)
        runs = (self.http.get(f"/repos/{repo}/actions/workflows/{urllib.parse.quote(workflow, safe='')}/runs",
                              {"per_page": 30}) or {}).get("workflow_runs") or []
        return [{"id": r.get("id"), "url": r.get("html_url")} for r in runs if r.get("status") != "completed"]

    def rerun(self, repo: str, run: int, jobs: Sequence[str]) -> None:
        """Run the jobs named `jobs` of the run `run` again, in that run (a new attempt of it), with one request: one
        job by its own re-run, several by the run's re-run of its failed jobs, since GitHub takes no second re-run
        while the first goes. NotStarted when the run lacks one of them, or GitHub turned the request away with a 4xx;
        no answer or a 5xx raises as it came."""
        refuse(self, "git")
        try:
            held = (self.http.get(f"/repos/{repo}/actions/runs/{int(run)}/jobs", {"per_page": 100}) or {}).get("jobs")
        except Exception as err:  # noqa: BLE001 - a failed read comes before any write: nothing started
            raise NotStarted("github", repo, f"could not read the jobs of run {run}: {err}") from err
        ids = {str(j.get("name")): j.get("id") for j in held or [] if j.get("id")}
        missing = [j for j in jobs if j not in ids]
        if missing or not jobs:
            raise NotStarted("github", repo, f"run {run} holds no job named {', '.join(missing) or 'at all'}")
        try:
            if len(jobs) == 1:
                self.http.send("POST", f"/repos/{repo}/actions/jobs/{int(ids[jobs[0]])}/rerun", {})
            else:
                self.http.send("POST", f"/repos/{repo}/actions/runs/{int(run)}/rerun-failed-jobs", {})
        except HttpError as err:
            if err.status >= 500:
                raise
            raise NotStarted("github", repo, f"GitHub turned the run of {', '.join(jobs)} again away: {err}") from err

    def _only_workflow(self, repo: str) -> str:
        """The one deploy workflow the connection names for `repo`; ValueError when it names none or several."""
        flows = self.deploy_workflows.get(repo) or []
        if len(flows) != 1:
            raise ValueError(f"the git connection names {len(flows)} deploy workflows for {repo}, so a read names one")
        return flows[0]["workflow"]

    # --- a proposal --------------------------------------------------------------------------------------------------
    def propose(self, repo: str, path: str, text: str, title: str, body: str, branch: str) -> dict:
        """Open a pull request into `repo`'s default branch that sets the file `path` to exactly `text`: the new branch
        `branch` from the default branch's head, one commit, then the pull request: ref, url, branch and number.
        Raises ValueError, before any write, for a repository this connection does not name, a path that is no file
        or a file that already holds `text`, or a branch that is there already. A later write GitHub refused (a 4xx)
        deletes the branch again. Not retried after a server error, and the branch then stays, since GitHub may have
        done the write: the next call on that branch raises ValueError (an equal proposal is open), so a proposal is
        never opened twice, and one GitHub never opened is not opened by this call again either."""
        return self.propose_files(repo, {path: text}, title, body, branch)

    def propose_files(self, repo: str, files: dict[str, str | None], title: str, body: str, branch: str) -> dict:
        """`propose` for several files at once (STK-2976: a draft from the page's Edit rules): one pull request on the
        new branch `branch` that sets each path of `files` to exactly its text, or deletes it where its text is None,
        one commit a file. Every file is read before any write: ValueError for a path that is no file, a delete of a
        file that is not there, or a draft in which every file holds its text already (a file that holds it is left
        out). The branch and the refusals are `propose`'s."""
        refuse(self, "git")
        if repo not in self.repos:
            raise ValueError(f"{repo} is not one of the git connection's repos")
        if not files:
            raise ValueError("a proposal changes at least one file")
        base = self._branch(repo)
        head = (self.http.get(f"/repos/{repo}/git/ref/heads/{urllib.parse.quote(base)}") or {})["object"]["sha"]
        writes = []
        for path, text in files.items():
            where = f"/repos/{repo}/contents/{urllib.parse.quote(path)}"
            try:
                now = self.http.get(where, {"ref": head})
            except HttpError as e:
                if e.status != 404:
                    raise
                now = None                          # a new file
            if now is not None and (not isinstance(now, dict) or now.get("type") != "file"):
                raise ValueError(f"{path} is no file in {repo}")
            if text is None and not now:
                raise ValueError(f"{path} is not on {base}, so there is nothing to delete")
            if text is not None and now and now.get("encoding") == "base64" and \
                    base64.b64decode(now.get("content") or "") == text.encode():
                continue
            writes.append((path, where, text, now))
        if not writes:
            raise ValueError(f"{', '.join(files)} on {base} {'holds' if len(files) == 1 else 'hold'} this text already")
        try:
            self.http.send("POST", f"/repos/{repo}/git/refs", {"ref": f"refs/heads/{branch}", "sha": head})
        except HttpError as e:
            if e.status == 422:                     # GitHub's answer for a branch that is there
                raise ValueError(f"the branch {branch} is there already: an equal proposal is open") from e
            raise
        try:
            for path, where, text, now in writes:
                if text is None:
                    self.http.send("DELETE", where, {"message": f"{title}\n\n{body}", "branch": branch, "sha": now["sha"]})
                else:
                    self.http.send("PUT", where, {"message": f"{title}\n\n{body}", "branch": branch,
                                                  "content": base64.b64encode(text.encode()).decode(),
                                                  **({"sha": now["sha"]} if now else {})})
            pr = self.http.send("POST", f"/repos/{repo}/pulls", {"title": title, "head": branch, "base": base,
                                                                  "body": body})
        except HttpError as e:
            if _refused(e):
                self._drop(repo, branch)
            raise
        n = pr["number"]
        return {"ref": f"{repo}#{n}", "url": pr.get("html_url"), "branch": branch, "number": n}

    # --- the Lander's land (STK-3029) ---------------------------------------------------------------------------------
    def land(self, repo: str, issue: str, sha: str, source: str, title: str, body: str, draft: bool = False) -> dict:
        """Push commit `sha`, unchanged, from the local repository `source` to `land/<issue>` and open one pull request
        from it into `repo`'s default branch: ref, url, branch, number and state ("opened", "updated", "open" or
        "reopened"). `draft`: the pull request it opens is a draft (GitHub's `draft`); one it finds open or reopens
        keeps its own. Raises ValueError before any write, Refused when `sha` was the head of a merged pull request on
        the branch, or of a closed one while another is open there; a closed one at `sha` with none open is reopened,
        its branch put back at `sha` first (STK-2237's recheck, core.lander `relands`). A pull request GitHub refused (a 4xx)
        deletes the branch again. Not retried after a server error or
        no answer, and the branch then stays: the next land finds the pull request open at `sha` ("open"), or the
        branch at `sha` with none, so the push writes nothing and the pull request is asked for again ("opened").
        Unpermitted when GitHub refused the push for a permission the token lacks (a change to `.github/workflows/*`
        without `workflows`), with the commands a person runs to push the commit and open the pull request."""
        try:
            return self._land(repo, issue, sha, source, title, body, draft)
        except Unpermitted as err:
            if not err.how:
                err.how = [f"git push {self._ssh(repo)} {sha}:refs/heads/land/{issue}",
                           f"gh pr create --repo {repo} --head land/{issue} --title {shlex.quote(title)} "
                           f"--body {shlex.quote(f'Lands {issue} at {sha}.')}{' --draft' if draft else ''}"]
            raise

    def _land(self, repo: str, issue: str, sha: str, source: str, title: str, body: str, draft: bool = False) -> dict:
        refuse(self, "git")
        if repo not in self.repos:
            raise ValueError(f"{repo} is not one of the git connection's repos")
        if not SHA.match(str(sha)):
            raise ValueError("github: a land names its commit by a full commit sha (40 hex characters)")
        if not ISSUE.match(str(issue)):
            raise ValueError(f"github: {issue!r} is not an issue's key, so it names no land branch")
        if subprocess.run(["git", "-C", str(source), "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).returncode:
            raise ValueError(f"the outbox at {source} holds no commit {sha[:7]}, so there is nothing to push")
        branch = f"land/{issue}"
        base = self._branch(repo)
        listed = self.http.get(f"/repos/{repo}/pulls", {"head": f"{repo.split('/')[0]}:{branch}", "state": "all",
                                                        "per_page": 100}) or []
        opened = [p for p in listed if p.get("state") == "open"]
        for p in listed:
            if p.get("state") != "open" and (p.get("head") or {}).get("sha") == sha:
                if p.get("merged_at") or opened:
                    raise Refused("github", f"{repo}#{p['number']}", f"{sha[:7]} was the head of "
                                  f"{repo}#{p['number']}, which is closed: its checks would count for a new pull "
                                  "request", "landed")
                return self._reopen(repo, str(source), sha, branch, p)
        if opened:
            pr = opened[0]
            head, state = str((pr.get("head") or {}).get("sha") or ""), "open"
            if head != sha:
                self._push(repo, str(source), sha, branch, head)
                state = "updated"
            n = pr["number"]
            return {"ref": f"{repo}#{n}", "url": pr.get("html_url"), "branch": branch, "number": n, "state": state}
        try:
            left = (self.http.get(f"/repos/{repo}/git/ref/heads/{urllib.parse.quote(branch)}") or {})["object"]["sha"]
        except HttpError as e:
            if e.status != 404:
                raise
            left = ""                               # no branch yet
        self._push(repo, str(source), sha, branch, left)
        try:
            pr = self.http.send("POST", f"/repos/{repo}/pulls", {"title": title, "head": branch, "base": base,
                                                                  "body": body, **({"draft": True} if draft else {})})
        except HttpError as e:
            if _refused(e):
                self._drop(repo, branch)
            raise
        n = pr["number"]
        return {"ref": f"{repo}#{n}", "url": pr.get("html_url"), "branch": branch, "number": n, "state": "opened"}

    def _reopen(self, repo: str, source: str, sha: str, branch: str, pr: dict) -> dict:
        """Reopen the closed pull request `pr`, whose head was `sha`, its branch put back at `sha` first: a land of the
        same commit is that pull request, so its checks stay its own (`land`)."""
        try:
            left = (self.http.get(f"/repos/{repo}/git/ref/heads/{urllib.parse.quote(branch)}") or {})["object"]["sha"]
        except HttpError as e:
            if e.status != 404:
                raise
            left = ""                               # its branch was deleted
        if left != sha:
            self._push(repo, source, sha, branch, left)
        n = pr["number"]
        self.http.send("PATCH", f"/repos/{repo}/pulls/{n}", {"state": "open"})
        return {"ref": f"{repo}#{n}", "url": pr.get("html_url"), "branch": branch, "number": n, "state": "reopened"}

    def _drop(self, repo: str, branch: str) -> None:
        """Delete `branch` after GitHub refused the write that needed it; a failure here is not the one to report."""
        try:
            self.http.send("DELETE", f"/repos/{repo}/git/refs/heads/{urllib.parse.quote(branch)}", {})
        except Exception:                           # noqa: BLE001 - the refusal is the one to report
            pass

    def _git_env(self, remote: str) -> dict:
        """git's environment for a command that reaches `remote`: no prompt, and over http(s) the one credential helper
        (adapters/gitcred.py, STK-3321), handed this connection's own token (the App's when it has one, else its
        token), so a fetch, a merge, an archive or a push reads and writes with the connection's access, not the
        machine's: in the stack the machine's git holds no sign-in, and a box check's fetch asked for a user name and
        gave up (STK-3195). An ssh or local remote keeps the machine's own access."""
        if not remote.startswith(("https://", "http://")):
            return gitcred.env(remote)
        auth = self.http.headers.get("Authorization", "")
        return gitcred.env(remote, self.http.auth() if self.http.auth else (auth.split(" ", 1)[1] if " " in auth
                                                                              else ""))

    def _push(self, repo: str, source: str, sha: str, branch: str, lease: str) -> None:
        """Push commit `sha` of `source` to `branch` while the branch is at `lease` ("" while there is none): the
        commit itself, never what a branch of `source` points at. The token goes to git in its environment; a GitHub
        App's always, never the machine's own access."""
        if self.git_remote and self.app is None:
            url = self.git_remote.format(repo=repo)     # the machine's own git access
        else:
            url = self._remote(repo)
        env = self._git_env(url)
        r = subprocess.run(["git", "-C", source, "push", "--quiet", "--no-verify",
                            f"--force-with-lease=refs/heads/{branch}:{lease}", url, f"{sha}:refs/heads/{branch}"],
                           capture_output=True, text=True, timeout=900, env=env)
        if r.returncode:
            said = (r.stderr or r.stdout).strip().splitlines()
            held = [m for line in said if (m := WORKFLOW_REFUSED.search(line))]
            if held:                            # the token may not change a workflow file: a person pushes it
                paths = sorted({m.group("path") for m in held})
                raise Unpermitted("github", f"the push of {sha[:7]} to {branch}", held[0].group("permission"),
                                  f"GitHub refused to let this connection change {', '.join(f'`{p}`' for p in paths)} without "
                                  f"`{held[0].group('permission')}` permission", paths=paths)
            # git's last line is "error: failed to push some refs": the line that says why is GitHub's rejection
            why = next((line for line in said if "rejected" in line), said[-1] if said else f"exit {r.returncode}")
            raise RuntimeError(f"github: the push of {sha[:7]} to {branch} failed: {why.strip()}")

    def _web(self) -> str:
        """This connection's web host: https://github.com, or a GitHub Enterprise server's own."""
        root = self.http.base.removesuffix("/api/v3")
        return "https://github.com" if origin(root) == origin(API) else root

    def _remote(self, repo: str) -> str:
        """`repo`'s https address on this connection's host, where a push goes with a token."""
        return f"{self._web()}/{repo}.git"

    def _ssh(self, repo: str) -> str:
        """`repo`'s SSH address on this connection's host, where a person pushes with their own key. GitHub scopes no
        SSH push, while an https push through `gh`'s token is turned away for a workflow file as the App's was: `gh auth
        login` does not ask for the `workflow` scope (STK-4183: the person's https push would have been refused too)."""
        return f"git@{urllib.parse.urlsplit(self._web()).hostname}:{repo}.git"

    def open_changes(self) -> list[dict]:
        """Every open pull request into a default branch: ref, repo, number, sha (its head), title, paths, files
        (each file's path, status, patch, additions and blob sha), issue, author (an Actor), author_type and draft
        (a draft pull request, which the Integrator never merges). A pull request's files and commits are read once per head commit."""
        out: list[dict] = []
        seen: set = set()
        for repo in self.repos:                 # read again, but what a watch pass probed with ETags (`_probe`)
            if not (self._probes.get(repo) or {}).get("tagged"):
                self._branches.pop(repo, None)
                self._required = {k: v for k, v in self._required.items() if k[0] != repo}
        for repo in self.repos:
            branch = self._branch(repo)
            for pr in self._open_pulls(repo, branch):
                n, head = pr["number"], (pr.get("head") or {})
                author = _user(pr.get("user"))
                key = (repo, n, head.get("sha") or "")
                seen.add(key)
                if key not in self._facts:
                    listed = list(self.http.pages(f"/repos/{repo}/pulls/{n}/files", {"per_page": 100}))
                    self._facts[key] = (_file_paths(listed), self._author_type(repo, n, author), _files(listed))
                paths, maker, files = self._facts[key]
                out.append({"ref": f"{repo}#{n}", "repo": repo, "number": n, "sha": head.get("sha"),
                            "title": pr.get("title") or "", "paths": paths, "files": files,
                            "draft": bool(pr.get("draft")),
                            **dict(zip(("issue", "issue_from"),
                                       self.issue_source(pr.get("title"), head.get("ref"), pr.get("body")))),
                            "author": Actor(author.id, author.name, "agent") if maker == "agent" else author,
                            "author_type": maker})
        self._facts = {k: v for k, v in self._facts.items() if k in seen}      # only what is still open
        self._same = {k: v for k, v in self._same.items() if k[:2] in {(r, s) for r, _, s in seen}}
        return out

    def _branch(self, repo: str) -> str:
        if repo not in self._branches:
            self._branches[repo] = (self._keep(repo, None, f"/repos/{repo}") or {})["default_branch"]
        return self._branches[repo]

    # --- events --------------------------------------------------------------------------------------------------
    def events(self, since: datetime, until: datetime | None = None) -> Iterator[Event]:
        until = until or datetime.now(timezone.utc)
        out: list[Event] = []
        if not self._live(since, until):    # a watch pass reads each repository's default branch as `_quiet` says
            self._branches = {}             # read once per read: a renamed default branch is seen on the next one
        self._required = {}
        repos = list(self.repos)
        if len(repos) < 2:
            for repo in repos:
                out.extend(self._repo_events(repo, since, until))
        else:                               # each repository's reads are its own: side by side, REPOS_AT_ONCE at a
            if self.http.auth is not None:  # time. Two repositories read one after the other took 11 seconds of every
                self.http.auth()            # pass of the watch (STK-3484); an App's token is renewed here, once
            with ThreadPoolExecutor(max_workers=min(REPOS_AT_ONCE, len(repos))) as pool:
                for got in pool.map(lambda repo: self._repo_events(repo, since, until), repos):
                    out.extend(got)
        out.sort(key=lambda e: (e.at, e.id))
        return iter(out)

    def _repo_events(self, repo: str, since: datetime, until: datetime) -> list[Event]:
        live = self._live(since, until)
        if live and self._quiet(repo):          # nothing changed since the last pass: only the heads, as listed
            self._unread.setdefault(repo, since)
            return self._heads(repo, self._branch(repo), since, until)
        heads_since, since = since, min(since, self._unread.pop(repo, since))   # and the window a quiet pass left
        branch = self._branch(repo)
        comments = self._comments(repo, since, until)
        out: list[Event] = []
        landed: set[str] = set()
        listed = list(self._pull_requests(repo, since))
        reached = {pr["number"] for pr, _ in listed}
        listed += [(self._named_pr(repo, n), {}) for n in sorted(comments) if n not in reached]
        for pr, facts in listed:                # and each one a comment names that the listing did not reach
            if not pr.get("number") or (pr.get("base") or {}).get("ref") != branch:
                continue
            if pr.get("merged_at") and pr.get("merge_commit_sha"):
                landed.add(pr["merge_commit_sha"])
            out.extend(self._pr_events(repo, pr, since, until, comments.get(pr["number"], []), facts))
        out.extend(self._pushes(repo, branch, since, until, landed))
        out.extend(self._deploys(repo, since, until))
        out.extend(self._heads(repo, branch, heads_since, until))
        return out

    def _live(self, since: datetime, until: datetime) -> bool:
        """Does the window `since`..`until` hold the present: a watch pass's read, not a replay of history?"""
        now = self.clock()
        return since <= now and until >= now - LIVE

    def _quiet(self, repo: str) -> bool:
        """A watch pass's first read of `repo` (the module's "What a watch pass asks GitHub"): its probe, and, when it
        is to be read whole and its probe was conditional, the open query. True when the pass reads nothing more of
        it. Its default branch is read again on each pass that reads it whole: before the probe without ETags, after
        it with them (the open query names it, else the window's read)."""
        if not (self._probes.get(repo) or {}).get("tagged"):
            self._branches.pop(repo, None)
        quiet = self._probe(repo)
        if not quiet and self._probes[repo]["tagged"]:
            self._branches.pop(repo, None)
            try:
                if self.graphql:
                    self._open(repo)
            except (HttpError, _http.TransportError):
                self._pending[repo] = None      # unread: the next pass reads it whole again, and this one reads
                self._prints.pop(repo, None)    # each commit live, since a failed read is no verdict (control
                self._kept[repo] = {}           # plane gate/gatekeeper.py:1776)
        return quiet

    def _probe(self, repo: str) -> bool:
        """Read `repo`'s open pull requests and its events, each asked with the ETag of the last answer, and keep them
        for the pass (`_probes`). True (quiet) when both are unchanged, nothing was written to it since it was last
        read whole, its last open query found nothing running or settling, and that read is under FRESH old. Else it
        is read whole now: what was kept of the repository as a whole goes (`_kept`), and its time is noted. A
        listing of more than one page is read whole and is never quiet."""
        branch = self._branch(repo)
        pulls, new, headers = self.http.conditional(f"/repos/{repo}/pulls", {"state": "open", "base": branch,
                                                                             "per_page": 100})
        pulls = list(pulls) if isinstance(pulls, list) else []
        if _http.next_link(headers.get("link")):        # more than a page: read whole, never quiet
            pulls = list(self.http.pages(f"/repos/{repo}/pulls", {"state": "open", "base": branch, "per_page": 100}))
            new = None
        try:
            events, said, _ = self.http.conditional(f"/repos/{repo}/events", {"per_page": 100})
        except HttpError:                       # a server or token that cannot read the events names no push
            events, said = [], None
        now = self.clock()
        tagged = new is not None and said is not None
        quiet = tagged and not new and not said and repo not in self._dirty and self._pending.get(repo) is False \
            and now - self._read_at.get(repo, now - FRESH) < FRESH
        self._probes[repo] = {"pulls": pulls, "base": branch, "tagged": tagged,
                              "events": events if isinstance(events, list) else []}
        if not quiet:
            self._whole[repo] = self._whole.get(repo, 0) + 1
            if self._dirty.get(repo, now) <= now:
                self._dirty.pop(repo, None)
            self._read_at[repo] = now
        return quiet

    def _open(self, repo: str) -> None:
        """The open query (OPEN_QUERY): `repo`'s default branch, and each check's state at each open pull request's
        head and at the default branch's RECENT latest commits, each commit's as its print (`_print`). A commit's
        answers kept under another print go (`_keep`). The repository stays pending, read whole on the next pass
        too, while a check runs, or a commit first listed under SETTLING ago has no check yet."""
        owner, name = repo.split("/", 1)
        now, after, prints = self.clock(), None, {}
        while True:
            data = (self.query(OPEN_QUERY, {"owner": owner, "name": name, "first": OPEN_PAGE, "recent": RECENT,
                                            "after": after}) or {}).get("repository") or {}
            ref = data.get("defaultBranchRef") or {}
            if ref.get("name"):
                self._branches[repo] = str(ref["name"])
            commits = [c for c in (((ref.get("target") or {}).get("history") or {}).get("nodes") or [])]
            conn = data.get("pullRequests") or {}
            commits += [(c.get("commit") or {}) for pr in conn.get("nodes") or []
                        for c in (pr.get("commits") or {}).get("nodes") or []]
            prints.update({str(c["oid"]): self._print(c) for c in commits if c.get("oid")})
            page = conn.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                break
            after = page.get("endCursor")
        seen = self._seen.get(repo) or {}
        self._seen[repo] = seen = {sha: seen.get(sha, now) for sha in prints}
        self._prints[repo] = prints
        self._kept[repo] = {k: v for k, v in (self._kept.get(repo) or {}).items() if k is None or k in prints}
        self._pending[repo] = any(state == RUNNING for p in prints.values() for _, state, _ in p) or \
            any(not p and now - seen[sha] < SETTLING for sha, p in prints.items())

    def _print(self, commit: dict) -> tuple:
        """A commit's checks as the open query lists them, the merge check left out: (name, state, run id) of each
        check run and commit status, sorted, its state RUNNING until it finished. A run started again is a new id."""
        out = set()
        for suite in (commit.get("checkSuites") or {}).get("nodes") or []:
            for run in (suite.get("checkRuns") or {}).get("nodes") or []:
                done = run.get("status") == "COMPLETED"
                out.add((str(run.get("name") or ""), str(run.get("conclusion") or "").lower() if done else RUNNING,
                         run.get("databaseId") or 0))
        for st in (commit.get("status") or {}).get("contexts") or []:
            state = str(st.get("state") or "").lower()
            out.add((str(st.get("context") or ""), RUNNING if state in ("pending", "expected") else state, 0))
        return tuple(sorted(x for x in out if x[0] != self.check_context))

    def _wrote(self, url: str) -> None:
        """A write to one of the repositories (`Client.wrote`): what is kept of it goes, and its next pass reads it
        whole, since what a write starts shows in no list the probe reads; one to its GitHub Actions (a deploy, a run
        again) keeps it read whole for SETTLING, until the run it starts lists its jobs, which the open query reads."""
        path = urllib.parse.urlsplit(url).path
        repo = next((r for r in self.repos if f"/repos/{r}/" in path + "/"), None)
        if repo is not None:
            self._dirty[repo] = self.clock() + (SETTLING if f"/repos/{repo}/actions/" in path else timedelta(0))
            self._whole[repo] = self._whole.get(repo, 0) + 1
            self._kept[repo] = {}

    def _keep(self, repo: str, sha: str | None, path: str, params: dict | None = None, listed: bool = False):
        """GET `path` of `repo` (every page, as a list, when `listed`), or the answer kept from when it was last read,
        while it holds: an answer at commit `sha` while the open query gives the commit the same print, one about
        the repository (`sha` None) until it is read whole again or written to. Kept only once a watch pass probed the
        repository with ETags (`_probe`) and its open query answered. A refusal for good (`_final`) is kept, and
        raised again; any other failure is read again the next time it is asked."""
        url = self.http.url(path, params)
        read = (lambda: list(self.http.pages(url))) if listed else (lambda: self.http.get(url))
        probe = self._probes.get(repo)
        mark = None if not probe or not probe["tagged"] else \
            (self._prints.get(repo) or {}).get(sha) if sha else ("whole", self._whole.get(repo, 0))
        if mark is None:
            return read()
        kept = self._kept.setdefault(repo, {})
        slot = kept.get(sha)
        if slot is None or slot[0] != mark:
            slot = kept[sha] = (mark, {})
        if url not in slot[1]:
            try:
                slot[1][url] = read()
            except HttpError as e:
                if _final(e):
                    slot[1][url] = e
                raise
        if isinstance(slot[1][url], HttpError):
            raise slot[1][url]
        return slot[1][url]

    def _named_pr(self, repo: str, n: int) -> dict:
        """The pull request #`n` a window comment names that the listing did not reach, read by its number; {} for
        one GitHub no longer has (deleted, or moved to another repository), said once, so the rest of the pass goes
        on."""
        try:
            return self.http.get(f"/repos/{repo}/pulls/{n}") or {}
        except HttpError as e:
            if e.status != 404:
                raise
            if (repo, n) not in _GONE:
                _GONE.add((repo, n))
                http_notify(f"{repo}: a comment names pull request #{n}, which GitHub no longer has (deleted or "
                            "moved), so its comments are not read.")
            return {}

    def _heads(self, repo: str, branch: str, since: datetime, until: datetime) -> list[Event]:
        """Each open pull request's head, at when it was pushed: a commit keeps no push time, so it is the latest push
        to the pull request's branch the repository's events list, when that push made this commit the head (`dated`
        pushed), else the moment this pass sees it (`dated` seen): a push not listed yet, or listed no more, is never
        guessed from an older one. A head is never held back for its push to be listed: until it is recorded, a go
        would count for code it never saw. The time stays inside the window, so a push before it is dated at its
        start. A head is the repository's own when its repository is the base's by id (a name differs in letter case
        or after a rename; a deleted fork's is null): only then do the repository's pushes date it. The id names the
        head and the push, so a head already recorded is never recorded again, and one pushed again (back from a later
        commit) is. Only a read whose window holds the present reports heads (a watch pass);
        a replay of history has no moment it saw them."""
        now = self.clock()
        if not self._live(since, until):
            return []
        seen = min(now, until - timedelta(microseconds=1))
        prs = [pr for pr in self._open_pulls(repo, branch, True) if (pr.get("head") or {}).get("sha")]
        pushed = self._pushed(repo) if prs else {}
        out = []
        for pr in prs:
            head, ref = pr["head"], f"{repo}#{pr['number']}"
            own = _own(pr)                                              # a fork's pushes are the fork's
            sha, last = head["sha"], pushed.get(f"refs/heads/{head.get('ref')}") if own else None
            at = last[1] if last and last[0] == sha else None
            out.append(Event("git", "pr.head", max(since, min(seen, at or seen)), ref, SEER,
                             {"repo": repo, "number": pr["number"], "sha": sha, "dated": "pushed" if at else "seen",
                              "opened": pr["created_at"]},
                             id=f"github:{ref}:head:{sha}" + (f":{_iso(at)}" if at else "")))
        return out

    def _open_pulls(self, repo: str, branch: str, probed: bool = False) -> list[dict]:
        """The open pull requests into `branch` of `repo`: as this pass's probe read them (`probed`: the pass probed
        it just now), or as a probe with ETags read them, else read now."""
        probe = self._probes.get(repo)
        if probe is not None and probe["base"] == branch and (probed or probe["tagged"]):
            return list(probe["pulls"])
        return list(self.http.pages(f"/repos/{repo}/pulls", {"state": "open", "base": branch, "per_page": 100}))

    def _pushed(self, repo: str) -> dict[str, tuple[str, datetime]]:
        """Each branch's latest push the repository's events list: ref -> (the head it pushed, when), from the newest
        page as the pass's probe read it, asked with its ETag, so an unchanged list costs no rate limit. GitHub keeps
        90 days and at most 300 events and may list a push late. A server or token that cannot read the events names
        none."""
        listed = (self._probes.get(repo) or {}).get("events")
        out: dict[str, tuple[str, datetime]] = {}
        for e in listed if isinstance(listed, list) else []:          # newest first
            p = (e.get("payload") or {}) if e.get("type") == "PushEvent" else {}
            t = _ts(e.get("created_at")) if p.get("ref") and p.get("head") else None
            if t and (p["ref"] not in out or t > out[p["ref"]][1]):
                out[p["ref"]] = (p["head"], t)
        return out

    def unread_from(self) -> datetime | None:
        """Where the first window a quiet pass left unread began, across the repositories (`_unread`): kept in this
        object alone, it was lost when the watch restarted before the repository's next whole read, and the watch's
        cursor had moved past it, so what only that window held never reached the ledger (three of the operating
        team's six pushes straight to main from 2026-12-02 to 12-03). The watch now keeps it (core.watch `UNREAD`)."""
        return min(self._unread.values()) if self._unread else None

    def usage(self) -> dict:
        """The calls this connection has made: REST and GraphQL, for a read's closing line."""
        return {"rest": self.http.calls - self.graphql_calls, "graphql": self.graphql_calls}

    def estimate(self, since: datetime, until: datetime) -> dict:
        """What reading [since, until) will take, counted from the window itself: the pull requests changed in it (a
        search a repository, from the search limit), main's commits and which of them came without a pull request (the
        same GraphQL history the read uses), the deployments or the deploy workflows' runs (their listing) and the calls
        left (`/rate_limit`, free). REST then counts what the read will call: a repository's few fixed reads, a page of
        comments for about 25 pull requests, a renamed file's pull request now and then (one in ten), two calls a
        deployment (its statuses and what it shipped), and a direct commit's files where no clone answers. `budget` is
        the most the read should make: the estimate and a quarter more. Its own calls are counted in."""
        start_calls, started = self.http.calls, time.monotonic()
        gql_calls0, gql_secs0 = self.graphql_calls, self.graphql_seconds
        prs = commits = direct = deploys = 0
        cloned = bool(self.clones and self.git_remote)
        for repo in self.repos:
            found = self.http.get("/search/issues", {"q": f"repo:{repo} is:pr updated:>={since:%Y-%m-%d}",
                                                     "per_page": 1}) or {}
            prs += int(found.get("total_count") or 0)
            if self.graphql:
                c, d = self._count_commits(repo, self._branch(repo), since, until)
                commits, direct = commits + c, direct + d
            if self.deploys in ("deployments", "workflow"):
                deploys += len((self._deployments if self.deploys == "deployments" else self._workflow_runs)(
                    repo, since, until))
        queries = (-(-prs // PR_PAGE) + -(-commits // 100) + len(self.repos)) if self.graphql else 0
        rest = (len(self.repos) * 6 + prs // 25 + prs // 10 + deploys * (1 if self.graphql else 2)
                + (0 if self.graphql else prs * 4 + direct * 2) + (0 if cloned and self.graphql else direct)
                + (len(self.repos) + direct // 100 if direct else 0))        # who pushed: 100 pushes a call
        res = (self.http.get("/rate_limit") or {}).get("resources") or {}
        core, gql = res.get("core") or {}, res.get("graphql") or {}
        left, limit = int(core.get("remaining") or 0), int(core.get("limit") or 5000)
        keep = _http.reserve(limit, "hour")
        free_now, per_hour = max(0, left - keep), max(1, limit - keep)
        resets = 0 if rest <= free_now else -(-(rest - free_now) // per_hour)
        to_reset = max(0.0, float(core.get("reset") or 0) - self.http.clock())
        # the pace of this machine's calls, measured on the estimate's own (a guess where it made none of a kind)
        gql_n, gql_s = self.graphql_calls - gql_calls0, self.graphql_seconds - gql_secs0
        rest_n = self.http.calls - start_calls - gql_n
        rest_s = max(0.0, time.monotonic() - started - gql_s)
        per_query = gql_s / gql_n if gql_n else 2.0
        per_call = rest_s / rest_n if rest_n else 0.4
        seconds = queries * per_query + rest * per_call + (to_reset + (resets - 1) * 3600 if resets else 0.0)
        spent = self.http.calls - start_calls
        return {"pull_requests": prs, "commits": commits, "direct_commits": direct, "deployments": deploys,
                "graphql_queries": queries, "rest_calls": rest, "rest_left": left, "reserve": keep,
                "graphql_left": int(gql.get("remaining") or 0), "reset": core.get("reset"), "resets": resets,
                "waits": bool(resets), "minutes": max(1, round(seconds / 60)), "cloned": cloned,
                "budget": int((rest + queries) * 1.25) + 50 + spent}

    def _count_commits(self, repo: str, branch: str, since: datetime, until: datetime) -> tuple[int, int]:
        """(main's commits in the window, those that came without a pull request), from GraphQL history."""
        owner, name = repo.split("/", 1)
        total = direct = 0
        after = None
        while True:
            data = self.query(HISTORY_QUERY, {"owner": owner, "name": name, "ref": f"refs/heads/{branch}",
                                             "since": _iso(since), "until": _iso(until), "after": after})
            hist = ((((data or {}).get("repository") or {}).get("ref") or {}).get("target") or {}).get("history") or {}
            for c in hist.get("nodes") or []:
                total += 1
                prs = (c.get("associatedPullRequests") or {}).get("nodes") or []
                direct += not any(p.get("mergedAt") and p.get("baseRefName") == branch for p in prs)
            page = hist.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                return total, direct
            after = page.get("endCursor")

    def query(self, text: str, variables: dict) -> dict | None:
        """One GraphQL query's `data`. GitHub answers a spent GraphQL limit with 200 and an error of type
        RATE_LIMITED: it is waited out to the reset, like a REST one; any other error raises HttpError."""
        for _ in range(3):
            started = time.monotonic()
            data, headers = self.http.request(self.graphql_url, "POST", {"query": text, "variables": variables})
            self.graphql_calls += 1
            self.graphql_seconds += time.monotonic() - started
            errors = (data or {}).get("errors")
            if not errors:
                return (data or {}).get("data")
            if not any(e.get("type") == "RATE_LIMITED" for e in errors):
                raise HttpError("POST", self.graphql_url, 200, json.dumps(errors[:1]).encode())
            wait = max(60.0, float(headers.get("x-ratelimit-reset") or 0) - self.http.clock() + 1)
            http_notify(f"{urllib.parse.urlsplit(self.graphql_url).netloc}: GraphQL rate limit reached; waiting "
                        f"{wait / 60:.0f} minutes for it to reset.")
            self.http.sleep(wait)
        raise HttpError("POST", self.graphql_url, 200, b"GraphQL rate limit still spent after waiting")

    def _pull_requests(self, repo: str, since: datetime) -> Iterator[tuple[dict, dict]]:
        """Every pull request last changed at or after `since`, newest change first, with what is known of it
        already (`facts`, from GraphQL: one query a page instead of four REST calls a pull request); anything a fact
        lacks is read over REST when it is needed."""
        if self.graphql:
            yield from graphql_pull_requests(self, repo, since)
            return
        older = False                           # a page is read whole (graphql_pull_requests)
        for i, pr in enumerate(self.http.pages(f"/repos/{repo}/pulls", {"state": "all", "sort": "updated",
                                                                        "direction": "desc", "per_page": REST_PAGE})):
            if _ts(pr["updated_at"]) >= since:
                yield pr, {}
            older = older or _ts(pr["updated_at"]) < since
            if older and (i + 1) % REST_PAGE == 0:
                return

    def _pr_events(self, repo: str, pr: dict, since: datetime, until: datetime, comments: list[dict],
                   facts: dict | None = None) -> list[Event]:
        n, ref = pr["number"], f"{repo}#{pr['number']}"
        facts = facts or {}
        inside = lambda t: t is not None and since <= t < until      # noqa: E731
        opened, merged, closed = _ts(pr["created_at"]), _ts(pr.get("merged_at")), _ts(pr.get("closed_at"))
        author = _user(pr.get("user"))
        common: dict = {"repo": repo, "number": n, "opened": pr["created_at"]}
        made: dict = {}
        if inside(opened) or inside(merged):
            made = {"title": pr.get("title") or "", "author": author.id,
                    "author_type": facts.get("maker") or self._author_type(repo, n, author),
                    "labels": [lb.get("name") for lb in pr.get("labels") or [] if lb.get("name")]}
            issue, where = self.issue_source(pr.get("title"), (pr.get("head") or {}).get("ref"), pr.get("body"))
            if issue:
                made["issue"], made["issue_from"] = issue, where
            made["paths"] = facts["paths"] if facts.get("paths") is not None else self._paths(repo, n)
        out = []
        if inside(opened):
            maker = Actor(author.id, author.name, "agent") if made["author_type"] == "agent" else author
            out.append(Event("git", "pr.opened", opened, ref, maker,
                             {**common, **made, "branch": (pr.get("head") or {}).get("ref")},
                             id=f"github:{ref}:opened"))
        reviews = facts["reviews"] if facts.get("reviews") is not None else \
            list(self.http.pages(f"/repos/{repo}/pulls/{n}/reviews", {"per_page": 100}))
        for r in reviews:
            at = _ts(r.get("submitted_at"))
            if r.get("state") in REVIEW_STATES and inside(at):
                out.append(Event("git", "pr.review", at, ref, _user(r.get("user")),
                                 {**common, "state": REVIEW_STATES[r["state"]], "review_id": r["id"],
                                  "commit_id": r.get("commit_id")}, id=f"github:{ref}:review:{r['id']}"))
        out.extend(self._dismissals(repo, ref, n, reviews, common, inside, facts.get("dismissals")))
        for c in comments:
            out.append(Event("git", "pr.comment", _ts(c["created_at"]), ref, _user(c.get("user")),
                             {**common, "text": c.get("body") or "", "edited": _edited(c)},
                             id=f"github:{ref}:comment:{c['id']}"))
        if inside(merged):
            merger = facts["merged_by"] if "merged_by" in facts else \
                (self.http.get(f"/repos/{repo}/pulls/{n}") or {}).get("merged_by")
            by = _user(merger)
            fixes = fixes_incident([pr.get("body") or "", *self._messages(repo, pr, facts)])
            out.append(Event("git", "pr.merged", merged, ref, by,
                             {**common, **made, "merged_by": by.id, "sha": pr.get("merge_commit_sha"),
                              "head": (pr.get("head") or {}).get("sha"), **({MARK: fixes} if fixes else {})},
                             id=f"github:{ref}:merged"))
            texts = self._revert_texts(repo, pr, facts)
            if texts:
                out.extend(self._reverts(repo, ref, pr.get("merge_commit_sha"), merged, by, texts, pr["created_at"]))
        elif merged is None and inside(closed):
            closer = facts["closed_by"] if "closed_by" in facts else \
                (self.http.get(f"/repos/{repo}/issues/{n}") or {}).get("closed_by")
            out.append(Event("git", "pr.closed", closed, ref, _user(closer or pr.get("user")),
                             common, id=f"github:{ref}:closed"))
        return out

    def _dismissals(self, repo: str, ref: str, n: int, reviews: list[dict], common: dict, inside,
                    known: list[dict] | None = None) -> list[Event]:
        """A review dismissed later, at the time it was dismissed: the review keeps its first time, so only the pull
        request's events say when (read only when one of its reviews is dismissed, unless GraphQL brought them)."""
        dismissed = {r["id"]: r for r in reviews if r.get("state") == "DISMISSED"}
        if not dismissed:
            return []
        out = []
        events = known if known is not None else self.http.pages(f"/repos/{repo}/issues/{n}/events", {"per_page": 100})
        for e in events:
            rid = (e.get("dismissed_review") or {}).get("review_id")
            at = _ts(e.get("created_at"))
            if e.get("event") == "review_dismissed" and rid in dismissed and inside(at):
                out.append(Event("git", "pr.review", at, ref, _user(e.get("actor")),
                                 {**common, "state": "dismissed", "review_id": rid,
                                  "commit_id": dismissed[rid].get("commit_id")},
                                 id=f"github:{ref}:review:{rid}:dismissed"))
        return out

    def _comments(self, repo: str, since: datetime, until: datetime) -> dict[int, list[dict]]:
        """The window's conversation comments on pull requests, by number: one paged read for the repository."""
        out: dict[int, list[dict]] = {}
        for c in self.http.pages(f"/repos/{repo}/issues/comments", {"since": _iso(since), "sort": "created",
                                                                     "direction": "asc", "per_page": 100}):
            at = _ts(c.get("created_at"))
            m = re.search(r"/pull/(\d+)", c.get("html_url") or "")
            if m and at and since <= at < until:
                out.setdefault(int(m.group(1)), []).append(c)
        return out

    def _pushes(self, repo: str, branch: str, since: datetime, until: datetime, landed: set[str]) -> list[Event]:
        """Commits that reached the branch without a pull request, along its first parents."""
        if self.graphql:
            return self._pushes_graphql(repo, branch, since, until, landed)
        commits = list(self.http.pages(f"/repos/{repo}/commits", {"sha": branch, "since": _iso(since),
                                                                   "until": _iso(until), "per_page": 100}))
        by_sha = {c["sha"]: c for c in commits}
        chain, c = [], commits[0] if commits else None
        while c is not None:                                         # first parents: what landed on the branch
            chain.append(c)
            parents = c.get("parents") or []
            c = by_sha.get(parents[0]["sha"]) if parents else None
        out, pushers = [], None
        for c in chain:
            sha, at = c["sha"], _ts(c["commit"]["committer"]["date"])
            if sha in landed or not since <= at < until:
                continue
            prs = self.http.get(f"/repos/{repo}/commits/{sha}/pulls") or []
            if any(p.get("merged_at") and (p.get("base") or {}).get("ref") == branch for p in prs):
                continue                                             # part of a pull request (a rebase merge)
            if pushers is None:
                pushers = self._pushers(repo, branch, since, [(x["sha"], ((x.get("parents") or [{}])[0]).get("sha"))
                                                              for x in reversed(chain)])
            detail = self.http.get(f"/repos/{repo}/commits/{sha}") or {}
            out.extend(self._push_events(repo, sha, at, c.get("author"), c["commit"]["author"],
                                         c["commit"].get("message") or "", _file_paths(detail.get("files") or []),
                                         pushers.get(sha)))
        return out

    def _pushes_graphql(self, repo: str, branch: str, since: datetime, until: datetime,
                        landed: set[str]) -> list[Event]:
        """The same commits, listed with their authors' logins and pull requests over GraphQL (100 a query); their
        files from the clone, else a REST call each."""
        owner, name = repo.split("/", 1)
        commits, after = [], None
        while True:
            data = self.query(HISTORY_QUERY, {"owner": owner, "name": name, "ref": f"refs/heads/{branch}",
                                             "since": _iso(since), "until": _iso(until), "after": after})
            hist = ((((data or {}).get("repository") or {}).get("ref") or {}).get("target") or {}).get("history") or {}
            commits += hist.get("nodes") or []
            page = hist.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                break
            after = page.get("endCursor")
        by_sha = {c["oid"]: c for c in commits}
        chain, c = [], commits[0] if commits else None
        while c is not None:                                         # first parents: what landed on the branch
            chain.append(c)
            parents = (c.get("parents") or {}).get("nodes") or []
            c = by_sha.get(parents[0]["oid"]) if parents else None
        direct = []
        for c in chain:
            at = _ts(c["committedDate"])
            if c["oid"] in landed or not since <= at < until:
                continue
            prs = (c.get("associatedPullRequests") or {}).get("nodes") or []
            if any(p.get("mergedAt") and p.get("baseRefName") == branch for p in prs):
                continue                                             # part of a pull request (a rebase merge)
            direct.append((c, at))
        files = self._clone_files(repo, branch, since) if direct else {}
        pushers = self._pushers(repo, branch, since, [
            (c["oid"], (((c.get("parents") or {}).get("nodes") or [{}])[0]).get("oid")) for c in reversed(chain)
        ]) if direct else {}
        out = []
        for c, at in direct:
            sha, author = c["oid"], c.get("author") or {}
            paths = files.get(sha)
            if paths is None:
                paths = _file_paths((self.http.get(f"/repos/{repo}/commits/{sha}") or {}).get("files") or [])
            out.extend(self._push_events(repo, sha, at, _commit_user(author), author, c.get("message") or "", paths,
                                         pushers.get(sha)))
        return out

    def _pushers(self, repo: str, branch: str, since: datetime,
                 chain: list[tuple[str, str | None]]) -> dict[str, str]:
        """{sha: login} for the commits along the branch's first parents (`chain`, oldest first, each with its first
        parent) that a push brought, from GitHub's activity for the branch: who pushed, from which commit to which,
        100 pushes a call, back to a day before `since`. The push that created the branch is listed apart (GitHub
        calls it branch_creation, from no commit) and is read, one call more, only when the branch's first commit is in
        the window. A commit's author is whatever the pusher wrote; the pusher is the account GitHub let push. A force
        push, a push older than GitHub keeps (about a year), or a server without the activity API names nobody."""
        pushes: dict[str | None, tuple[str | None, str]] = {}    # before (None: the branch's creation) -> (after, who)
        kinds = ("push", "branch_creation") if any(parent is None for _, parent in chain) else ("push",)
        try:
            for kind in kinds:
                for a in self.http.pages(f"/repos/{repo}/activity", {"ref": f"refs/heads/{branch}",
                                                                     "activity_type": kind, "per_page": 100}):
                    if _ts(a["timestamp"]) < since - ACTIVITY_SLACK:
                        break
                    before = None if a.get("before") in (None, "", NO_SHA) else a["before"]
                    if before is not None or kind == "branch_creation":
                        pushes.setdefault(before, (a.get("after"), _user(a.get("actor")).id))
        except HttpError as e:
            if e.status not in (403, 404, 410):
                raise
            http_notify(f"{repo}: GitHub did not list who pushed to {branch} ({e.status}), so a direct commit names "
                        "its author only and no pusher.")
            return {}
        out, current = {}, None
        for sha, parent in chain:
            if parent in pushes:
                current = pushes[parent]
            if current:
                out[sha] = current[1]
                if current[0] == sha:
                    current = None
        return out

    def tree(self, repo: str, sha: str) -> BinaryIO:
        """The files of commit `sha` as a tar archive, for the Minter's test box (STK-2690): fetched by its sha into a
        blobless clone of its own under `clones` (never the watch's, whose history a shallow fetch would cut), unless
        the clone holds it already (STK-5154), and archived by git, so modes and links are kept. The archive is a temporary file under `clones`, open at its start,
        never held in memory (STK-3042 B33: one team's commit is 1.36 GB); closing it deletes it, and so does the
        process ending. Raises ValueError when there is no clone or git cannot fetch the commit."""
        return self._archive(repo, sha, self._fetch_commit(repo, sha))

    def merged_tree(self, repo: str, number: int, sha: str) -> tuple[BinaryIO, str, str, str] | None:
        """Pull request `number` at head `sha` merged onto its base branch as that branch is now, for the Minter's
        `cloud.merged` (STK-3042 B29): (its files as a tar archive in a temporary file, as `tree` gives them, the base
        branch, the base's commit, the merged files' tree id). Merged here, with `git merge-tree --write-tree` in a blobless clone of its own that keeps the history,
        never GitHub's test merge, which GitHub makes on a push to the pull request and does not make again when its base
        moves (one was 5 commits behind main). Raises Conflict (a ValueError) when the change does not merge, naming
        the files, and ValueError when git cannot fetch or merge."""
        branch = self._branch(repo)
        try:
            d, on, env = self._merges(repo, branch, sha)
            r = subprocess.run(TREES_GIT + ["-C", str(d), "merge-tree", "--write-tree", "--name-only", "--no-messages",
                                            on, sha], capture_output=True, text=True, timeout=900, env=env)
        except (OSError, subprocess.SubprocessError, RuntimeError) as e:
            raise ValueError(f"git could not merge {repo}@{sha[:12]} onto {branch} ({str(e)[:200]})") from e
        lines = r.stdout.splitlines()
        if r.returncode == 1 and lines:
            files = [x for x in lines[1:] if x.strip()]
            shown = ", ".join(files[:10]) + (f" and {len(files) - 10} more" if len(files) > 10 else "")
            raise Conflict(f"it does not merge onto {branch} at {on[:12]}: conflicts in {shown or 'its files'}", files)
        if r.returncode != 0 or not lines or not re.fullmatch(r"[0-9a-f]{40}", lines[0]):
            raise ValueError(f"git could not merge {repo}@{sha[:12]} onto {branch} "
                             f"({(r.stderr or r.stdout).strip()[-200:] or f'exit {r.returncode}'})")
        return self._archive(repo, lines[0], d), branch, on, lines[0]

    def _merges(self, repo: str, branch: str, sha: str) -> tuple[Path, str, dict]:
        """(the folder, the tip of `branch`, git's environment) of the blobless clone `merged_tree` and `update_echoes`
        merge in, under `clones`, which keeps the history: `branch` and commit `sha` fetched into it first. ValueError
        for no clone or no commit; RuntimeError when git cannot fetch."""
        if repo not in self.repos or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError(f"{repo}@{sha[:12]} is not a commit of a repository this connection reads")
        if not self.clones or not self.git_remote:
            raise ValueError("this machine keeps no clone of the repository: run Mandately in a checkout whose origin "
                             "is on GitHub")
        d = self.clones / (repo.replace("/", "-") + ".merges.git")
        base = "refs/mandately/base"
        env = self._git_env(self.git_remote.format(repo=repo))
        if not (d / "HEAD").exists():
            d.parent.mkdir(parents=True, exist_ok=True)
            _run(TREES_GIT + ["init", "--quiet", "--bare", str(d)])
            _run(TREES_GIT + ["-C", str(d), "remote", "add", "origin", self.git_remote.format(repo=repo)])
        _run(TREES_GIT + ["-C", str(d), "fetch", "--quiet", "--filter=blob:none", "--no-tags", "origin",
                          f"+refs/heads/{branch}:{base}", sha], env)
        return d, _run(TREES_GIT + ["-C", str(d), "rev-parse", base]).strip(), env

    def _fetch_commit(self, repo: str, sha: str) -> Path:
        """Fetch commit `sha` into a blobless clone of its own under `clones`, and give the clone's folder. A commit the
        clone holds already is not fetched again: each first try that failed with "shallow file has changed since we
        read it" asked again for a commit the clone held (STK-5154). The check refuses every transport, so git does not
        fetch a commit the clone lacks by itself, its whole history with it; a fetch that fails on that one error is
        tried once more at once."""
        if repo not in self.repos or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError(f"{repo}@{sha[:12]} is not a commit of a repository this connection reads")
        if not self.clones or not self.git_remote:
            raise ValueError("this machine keeps no clone of the repository: run Mandately in a checkout whose origin "
                             "is on GitHub")
        d = self.clones / (repo.replace("/", "-") + ".trees.git")
        try:
            if not (d / "HEAD").exists():
                d.parent.mkdir(parents=True, exist_ok=True)
                _run(TREES_GIT + ["init", "--quiet", "--bare", str(d)])
                _run(TREES_GIT + ["-C", str(d), "remote", "add", "origin", self.git_remote.format(repo=repo)])
            elif not subprocess.run(["git", "-c", "protocol.allow=never", "-C", str(d), "cat-file", "-e",
                                     f"{sha}^{{commit}}"], capture_output=True, timeout=60).returncode:
                return d
            fetch = TREES_GIT + ["-C", str(d), "fetch", "--quiet", "--filter=blob:none", "--depth=1", "origin", sha]
            try:
                _run(fetch, self._git_env(self.git_remote.format(repo=repo)))
            except RuntimeError as e:
                if "shallow file has changed" not in str(e):
                    raise
                _run(fetch, self._git_env(self.git_remote.format(repo=repo)))
        except (OSError, subprocess.SubprocessError, RuntimeError) as e:
            raise ValueError(f"git could not fetch {repo}@{sha[:12]} ({str(e)[:200]})") from e
        return d

    def _archive(self, repo: str, sha: str, d: Path) -> BinaryIO:
        """`sha`'s files as a tar archive, written by git straight into a temporary file with no name under `clones`,
        which is gone once closed or once the process ends: no archive is read into memory, and none is left behind."""
        out = tempfile.TemporaryFile(dir=self.clones)
        try:
            r = subprocess.run(TREES_GIT + ["-C", str(d), "archive", "--format=tar", sha], stdout=out,
                               stderr=subprocess.PIPE, timeout=900,       # its blobs come from the remote as it reads
                               env=self._git_env(self.git_remote.format(repo=repo) if self.git_remote else ""))
            if r.returncode != 0:
                raise ValueError(f"git could not archive {repo}@{sha[:12]} "
                                 f"({r.stderr.decode(errors='replace')[-200:]})")
        except (OSError, subprocess.SubprocessError) as e:
            out.close()
            raise ValueError(f"git could not archive {repo}@{sha[:12]} ({str(e)[:200]})") from e
        except BaseException:
            out.close()
            raise
        out.seek(0)
        return out

    def _clone_files(self, repo: str, branch: str, since: datetime) -> dict[str, list[str]]:
        """{sha: paths} of the branch's first-parent commits since `since`, from a blobless, shallow, bare clone kept
        under `clones` and fetched each time; {} (so REST answers) when there is none or git cannot reach the repo.
        No hook of the repository runs: the clone is bare and hooks are off."""
        if not self.clones or not self.git_remote or repo in self._clone_failed:
            return {}
        d = self.clones / (repo.replace("/", "-") + ".git")
        boundary = (since - timedelta(days=2)).strftime("%Y-%m-%d")
        # core.quotePath off: git's listing otherwise quotes an accented name, which then names no file the rules see
        git = ["git", "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=always", "-c",
               "core.quotePath=false"]
        env = self._git_env(self.git_remote.format(repo=repo))
        try:
            if not (d / "HEAD").exists():
                d.parent.mkdir(parents=True, exist_ok=True)
                _run(git + ["clone", "--quiet", "--bare", "--filter=blob:none", f"--shallow-since={boundary}",
                            "--single-branch", "--branch", branch, self.git_remote.format(repo=repo), str(d)], env)
            else:
                _run(git + ["-C", str(d), "fetch", "--quiet", "--filter=blob:none", f"--shallow-since={boundary}",
                            "origin", f"+refs/heads/{branch}:refs/heads/{branch}"], env)
            log = _run(git + ["-C", str(d), "log", "--first-parent", "--diff-merges=first-parent", "--name-status",
                              "-M", "--format=%x00%H", f"--since={boundary}", f"refs/heads/{branch}"], env)
        except (OSError, subprocess.SubprocessError, RuntimeError) as e:
            self._clone_failed.add(repo)
            http_notify(f"{repo}: could not read its commits with git ({str(e)[:120]}); reading their files over the "
                        "API instead.")
            return {}
        out: dict[str, list[str]] = {}
        for block in log.split("\0")[1:]:
            sha, _, rest = block.partition("\n")
            paths: list[str] = []
            for line in rest.splitlines():
                parts = line.split("\t")
                if len(parts) < 2:
                    continue
                for path in (parts[2], parts[1]) if parts[0][:1] in "RC" and len(parts) > 2 else (parts[1],):
                    if path not in paths:
                        paths.append(path)
            out[sha.strip()] = paths
        return out

    def _push_events(self, repo: str, sha: str, at: datetime, user: dict | None, git_author: dict, message: str,
                     paths: list[str], pushed_by: str | None = None) -> list[Event]:
        """A commit that reached the branch without a pull request: its push.main, and any revert it is."""
        who = _user(user) if user else Actor((git_author.get("email") or "unknown").lower(),
                                             git_author.get("name") or "")
        kind = "bot" if who.type == "bot" else "agent" if self.trailer.search(message) else "person"
        who = Actor(who.id, who.name, "agent") if kind == "agent" else who
        title, _, body = message.partition("\n")
        issue, where = self.issue_source(title, None, body)
        return [Event("git", "push.main", at, f"{repo}@{sha[:12]}", who,
                      {"repo": repo, "sha": sha, "title": title, "opened": _iso(at), "paths": paths, "author": who.id,
                       "author_type": kind, **({"issue": issue, "issue_from": where} if issue else {}),
                       **({"pushed_by": pushed_by} if pushed_by else {}),
                       **({MARK: fixes} if (fixes := fixes_incident([message])) else {})},
                      id=f"github:{repo}@{sha}:push"),
                *self._reverts(repo, f"{repo}@{sha[:12]}", sha, at, who, [message], _iso(at))]

    # --- deploys -------------------------------------------------------------------------------------------------
    def _deploys(self, repo: str, since: datetime, until: datetime) -> list[Event]:
        if self.deploys == "none":
            return []
        out, last_ok, compared = [], {}, {}
        for r in self._runs(repo, since, until):
            env = r["environment"].lower()
            prev = last_ok.get(env)
            if since <= r["at"] < until:
                more = {}
                if prev:
                    if (prev, r["sha"]) not in compared:
                        compared[(prev, r["sha"])] = self._compare(repo, prev, r["sha"])
                    more = {"previous_sha": prev, **compared[(prev, r["sha"])]}
                out.append(self._finished(repo, r, more))
            if r["state"] == "success":
                last_ok[env] = r["sha"]
        return out

    def last_deploys(self, before: datetime, done: Collection[str] = ()) -> dict[str, list[Event]]:
        """For each repository the connection names and `done` lacks, each deploy stream's last success before
        `before` (each environment's), as `events` gives it in a window that holds it (its id, its time), without
        previous_sha: what a ledger that never read it is seeded with, a watch adopted after the team's last deploy
        or a ledger that started empty (STK-3042 B41). Looked for as far back as a deploy's predecessor is (LOOKBACK);
        a repository with none is named with []. {} with `deploys: none`."""
        if self.deploys == "none":
            return {}
        out: dict[str, list[Event]] = {}
        for repo in [r for r in self.repos if r not in set(done)]:
            last = {r["environment"].lower(): r for r in self._runs(repo, before, before)
                    if r["state"] == "success" and r["at"] < before}
            out[repo] = sorted((self._finished(repo, r, {}) for r in last.values()), key=lambda e: (e.at, e.ref))
        return out

    def _runs(self, repo: str, since: datetime, until: datetime) -> list[dict]:
        """The deploys `deploys` reads that ended before `until`, back to each stream's last success before `since`,
        oldest first."""
        read = {"deployments": self._deployments, "releases": self._releases, "workflow": self._workflow_runs}
        return sorted(read[self.deploys](repo, since, until), key=lambda r: (r["at"], r["ref"]))

    def _finished(self, repo: str, r: dict, more: dict) -> Event:
        """The deploy.finished of a deploy `_runs` read, with `more` (its previous_sha and what it shipped)."""
        data = {"repo": repo, "environment": r["environment"], "sha": r["sha"], "state": r["state"], "via": r["via"],
                "opened": r["opened"], **({"tag": r["tag"]} if r.get("tag") else {}),
                **({"workflow": r["workflow"]} if r.get("workflow") else {}),
                **({"run": r["run"]} if r.get("run") else {}), **more}
        return Event("git", "deploy.finished", r["at"], r["ref"], r["actor"], data,
                     id=f"github:{r['ref']}{r.get('attempt', '')}:finished")

    def _deployments(self, repo: str, since: datetime, until: datetime) -> list[dict]:
        """Deployments to `environments` that ended before `until`, back to the last success before the window."""
        out: list[dict] = []
        settled: set[str] = set()           # environments whose last success before the window is found
        listing = self._graphql_deployments(repo) if self.graphql else \
            self.http.pages(f"/repos/{repo}/deployments", {"per_page": 100})
        for d in listing:                   # newest first
            env, created = str(d.get("environment") or ""), _ts(d["created_at"])
            if created < since - LOOKBACK or (created < since - LONGEST_DEPLOY and settled >= self.environments):
                break
            if env.lower() not in self.environments or created >= until or (created < since and env.lower() in settled):
                continue
            statuses = d["statuses"] if "statuses" in d else \
                list(self.http.pages(f"/repos/{repo}/deployments/{d['id']}/statuses", {"per_page": 100}))
            final = min((st for st in statuses if st.get("state") in FINAL), key=lambda st: st["created_at"],
                        default=None)
            if final is None or _ts(final["created_at"]) >= until:
                continue
            at = _ts(final["created_at"])
            if at < since and final["state"] == "success":
                settled.add(env.lower())
            run = _deployment_run(statuses)
            out.append({"ref": f"{repo}/deployments/{d['id']}", "environment": env, "sha": d["sha"],
                        "state": final["state"], "via": "deployment", "at": at, "opened": d["created_at"],
                        "actor": _user(d.get("creator")), **({"run": run} if run else {})})
        return out

    def deployment_run(self, repo: str, deployment: str) -> str | None:
        """The GitHub Actions run whose job created the deployment `deployment` (its id) of `repo`, as its statuses link
        to it (`run` on a deploy.finished); None when they link to none. Raises when the read fails."""
        return _deployment_run(self.http.pages(f"/repos/{repo}/deployments/{deployment}/statuses",
                                               {"per_page": 100}))

    def _workflow_runs(self, repo: str, since: datetime, until: datetime) -> list[dict]:
        """Completed runs on the default branch of the workflows that are deploys, finished before `until`, back to
        each workflow's last success before the window."""
        branch, out = self._branch(repo), []
        named = self.ship_workflows if self.ship_workflows is not None else \
            [f["workflow"].lower() for f in self.deploy_workflows.get(repo) or []]
        envs = {f["workflow"].lower(): f["environment"] for f in self.deploy_workflows.get(repo) or []
                if f.get("environment")}
        for flow in self._listing(f"/repos/{repo}/actions/workflows", {"per_page": 100}, "workflows"):
            file = str(flow.get("path") or "").rsplit("/", 1)[-1]
            if not ({str(flow.get("name") or "").lower(), file.lower()} & set(named)):
                continue
            env = envs.get(file.lower()) or str(flow.get("name") or file)
            settled = False
            for r in self._listing(f"/repos/{repo}/actions/workflows/{flow['id']}/runs",
                                   {"branch": branch, "status": "completed", "per_page": 100,
                                    "created": f">={_iso(since - LOOKBACK)}"}, "workflow_runs"):    # newest first
                created = _ts(r.get("created_at"))
                if created is None or created < since - LOOKBACK or (created < since - LONGEST_DEPLOY and settled):
                    break
                state, at = RUN_STATES.get(str(r.get("conclusion") or "")), _ts(r.get("updated_at"))
                if state is None or at is None or at >= until or r.get("head_branch") != branch or \
                        (at < since and settled):
                    continue
                if at < since and state == "success":
                    settled = True
                attempt = int(r.get("run_attempt") or 1)
                out.append({"ref": f"{repo}/actions/runs/{r['id']}", "environment": env, "sha": r.get("head_sha"),
                            "state": state, "via": "workflow", "workflow": file, "at": at,
                            "opened": r.get("run_started_at") or r.get("created_at"),
                            "actor": _user(r.get("triggering_actor") or r.get("actor")),
                            **({"attempt": f"/attempts/{attempt}"} if attempt > 1 else {})})
        return out

    def _listing(self, path: str, params: dict, key: str) -> Iterator[dict]:
        """Every item of a GitHub list that wraps each page in an object (`{total_count, <key>: [...]}`)."""
        url: str | None = self.http.url(path, params)
        while url:
            data, headers = self.http.request(url)
            yield from ((data or {}).get(key) or [])
            url = _http.next_link(headers.get("link"))

    def _graphql_deployments(self, repo: str) -> Iterator[dict]:
        """The repository's deployments, newest first, 50 a query with their statuses, in the REST shape."""
        owner, name = repo.split("/", 1)
        after = None
        while True:
            data = self.query(DEPLOY_QUERY, {"owner": owner, "name": name, "after": after})
            conn = ((data or {}).get("repository") or {}).get("deployments") or {}
            for d in conn.get("nodes") or []:
                yield {"id": d.get("databaseId"), "environment": d.get("environment"), "sha": d.get("commitOid"),
                       "created_at": d.get("createdAt"), "creator": _gql_user(d.get("creator")),
                       "statuses": [{"state": str(st.get("state") or "").lower(), "created_at": st.get("createdAt"),
                                     "log_url": st.get("logUrl")}
                                    for st in (d.get("statuses") or {}).get("nodes") or []]}
            page = conn.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                return
            after = page.get("endCursor")

    def _releases(self, repo: str, since: datetime, until: datetime) -> list[dict]:
        """Published releases before `until`, back to the last one before the window."""
        out: list[dict] = []
        for r in self.http.pages(f"/repos/{repo}/releases", {"per_page": 100}):      # newest first
            if r.get("draft") or r.get("prerelease") or not r.get("published_at"):
                continue
            at, tag = _ts(r["published_at"]), r["tag_name"]
            if at >= until:
                continue
            sha = (self.http.get(f"/repos/{repo}/commits/{urllib.parse.quote(tag, safe='')}") or {}).get("sha")
            out.append({"ref": f"{repo}/releases/{tag}", "environment": "release", "sha": sha, "state": "success",
                        "via": "release", "tag": tag, "at": at, "opened": r.get("created_at") or r["published_at"],
                        "actor": _user(r.get("author"))})
            if at < since:
                break                       # the window's first release has its predecessor
        return out

    def _compare(self, repo: str, base: str, head: str) -> dict:
        """What a deploy of `head` shipped after one of `base`: direction and commits (GitHub's compare)."""
        if base == head:
            return {"direction": "identical", "commits": [], "commits_truncated": False}
        try:
            c = self.http.get(f"/repos/{repo}/compare/{base}...{head}") or {}
        except HttpError as e:
            if e.status in (404, 422):      # a commit no longer in the repository: nothing to compare
                return {}
            raise
        commits = [{"sha": x["sha"], "authored": x["commit"]["author"]["date"],
                    "committed": x["commit"]["committer"]["date"]} for x in c.get("commits") or []]
        return {"direction": c.get("status"), "commits": commits,
                "commits_truncated": (c.get("total_commits") or 0) > len(commits)}

    # --- reverts -------------------------------------------------------------------------------------------------
    def past_reverts(self, before: datetime, done: Collection[str] = ()) -> dict[str, list[Event]]:
        """For each repository the connection names and `done` lacks, the change.reverted `events` gives for each pull
        request merged into its default branch, and each commit pushed there, in the LOOKBACK before `before`, at the
        time it landed: what the watch reads back once (STK-5268), as REVERTS_LINE came after #1938 had
        reverted #1780 by such a line, and the watch reads a revert only when its change merges. A repository with none
        is named with []."""
        since, out = before - LOOKBACK, {}
        for repo in [r for r in self.repos if r not in set(done)]:
            branch, found, landed = self._branch(repo), [], set()
            for pr, facts in self._pull_requests(repo, since):
                merged = _ts(pr.get("merged_at"))
                if (pr.get("base") or {}).get("ref") != branch or merged is None or not since <= merged < before:
                    continue
                landed.add(pr.get("merge_commit_sha"))
                texts = self._revert_texts(repo, pr, facts)
                if texts:
                    merger = facts["merged_by"] if "merged_by" in facts else \
                        (self.http.get(f"/repos/{repo}/pulls/{pr['number']}") or {}).get("merged_by")
                    found += self._reverts(repo, f"{repo}#{pr['number']}", pr.get("merge_commit_sha"), merged,
                                           _user(merger), texts, pr["created_at"])
            found += [e for e in self._pushes(repo, branch, since, before, landed) if e.kind == "change.reverted"]
            out[repo] = sorted(found, key=lambda e: (e.at, e.id))
        return out

    def _revert_texts(self, repo: str, pr: dict, facts: dict) -> list[str]:
        """Where a merged pull request may say what it undoes: its description and its commits' messages, when its
        title opens with a revert or its description names one; else [], as every form `_reverts` reads says
        "revert"."""
        body = pr.get("body") or ""
        if not (re.match(r"(?i)\s*revert", pr.get("title") or "") or "revert" in body.lower()):
            return []
        return [body, *self._messages(repo, pr, facts)]

    def _messages(self, repo: str, pr: dict, facts: dict) -> list[str]:
        """A pull request's commits' messages: the query's (`facts`), else read over REST once and kept in `facts`."""
        if facts.get("messages") is None:
            facts["messages"] = [(c.get("commit") or {}).get("message") or "" for c in
                                 self.http.pages(f"/repos/{repo}/pulls/{pr['number']}/commits", {"per_page": 100})]
        return facts["messages"]

    def _reverts(self, repo: str, by: str, by_sha: str | None, at: datetime, actor: Actor, texts: list[str],
                 opened: str) -> list[Event]:
        """A change.reverted for each change that the change `by` says it undoes."""
        found: dict[str, dict] = {}
        for text in texts:
            for m in REVERTS_PR.finditer(text):
                if m.group(1) == repo:
                    pr = self.http.get(f"/repos/{repo}/pulls/{m.group(2)}") or {}
                    found.setdefault(f"{repo}#{m.group(2)}", {"reverted_sha": pr.get("merge_commit_sha"),
                                                             "opened": pr.get("created_at") or opened})
            for m in (*REVERTS_SHA.finditer(text), *REVERTS_LINE.finditer(text)):
                target = self._reverted(repo, m.group(1))
                if target:
                    found.setdefault(target[0], target[1])
        found.pop(by, None)
        return [Event("git", "change.reverted", at, ref, actor,
                      {"repo": repo, "by": by, "by_sha": by_sha, "opened": d.get("opened") or opened,
                       **({"reverted_sha": d["reverted_sha"]} if d.get("reverted_sha") else {})},
                      id=f"github:{by}:reverts:{ref}") for ref, d in found.items()]

    def _reverted(self, repo: str, sha: str) -> tuple[str, dict] | None:
        """The change a reverted commit belongs to: its pull request into the default branch, else the commit."""
        try:
            c = self.http.get(f"/repos/{repo}/commits/{sha}") or {}
        except HttpError as e:
            if e.status in (404, 422):
                return None
            raise
        full = c.get("sha") or sha
        branch = self._branch(repo)
        for p in self.http.get(f"/repos/{repo}/commits/{full}/pulls") or []:
            if p.get("merged_at") and (p.get("base") or {}).get("ref") == branch:
                return f"{repo}#{p['number']}", {"reverted_sha": full, "opened": p.get("created_at")}
        return f"{repo}@{full[:12]}", {"reverted_sha": full,
                                       "opened": ((c.get("commit") or {}).get("committer") or {}).get("date")}

    # --- the change's facts --------------------------------------------------------------------------------------
    def _paths(self, repo: str, n: int) -> list[str]:
        return _file_paths(self.http.pages(f"/repos/{repo}/pulls/{n}/files", {"per_page": 100}))

    def _author_type(self, repo: str, n: int, author: Actor) -> str:
        if author.type == "bot":
            return "bot"
        for c in self.http.pages(f"/repos/{repo}/pulls/{n}/commits", {"per_page": 100}):
            if self.trailer.search((c.get("commit") or {}).get("message") or ""):
                return "agent"
        return "person"

    def issue_source(self, title: str | None, branch: str | None, body: str | None) -> tuple[str | None, str | None]:
        """(the issue key, where it was found: title, branch, run or body). A key in the body alone is anyone's to write
        after the fact, so the core gives it no class and no approval (review of 2026-11-03, finding 4). `run`: the
        branch is an agent's in Multica's shape and the board's runs name its issue, read after the title and the
        branch, before the body."""
        rx = re.compile(rf"(?<![A-Za-z0-9]){re.escape(self.prefix)}-(\d+)(?!\d)", re.I) if self.prefix else None
        for where, text in (("title", title), ("branch", branch)):
            key = self._key(rx, text) if rx or where == "title" else None
            if key:
                return key, where
        key = self._run_key(branch)
        if key:
            return key, "run"
        key = self._key(rx, body)
        return (key, "body") if key else (None, None)

    def _key(self, rx: re.Pattern | None, text: str | None) -> str | None:
        """The first issue key in `text`: the board's prefix when the connection names one, else any key."""
        if rx is not None:
            m = rx.search(text or "")
            return f"{self.prefix}-{m.group(1)}" if m else None
        for m in re.finditer(r"\b([A-Z][A-Z0-9]{1,9})-(\d+)\b", text or ""):
            if m.group(1) not in NOT_KEYS:
                return f"{m.group(1)}-{m.group(2)}"
        return None

    def _run_key(self, branch: str | None) -> str | None:
        """The issue of the board run an agent's branch names (`agent/<agent>/<12 hex>`, Multica's shape), through
        `run_issue`; None without one, or when the board cannot say now (a later read tries again)."""
        m = RUN_BRANCH.match(branch or "")
        if not m or not callable(self.run_issue):
            return None
        try:
            return self.run_issue(m.group(1), m.group(2).lower())
        except Exception:  # noqa: BLE001 - a board that did not answer leaves the change naming no issue, this read
            return None


# --- GraphQL: a page of pull requests with what each needs, in one query --------------------------------------------
PR_PAGE = 20                # pull requests a query: small enough for GitHub's ten-second query limit
REST_PAGE = 100             # pull requests a REST page, read whole
PR_QUERY = """
query($owner: String!, $name: String!, $first: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: $first, after: $after, orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title body createdAt updatedAt mergedAt closedAt baseRefName headRefName headRefOid
        mergeCommit { oid }
        author { __typename login }
        mergedBy { __typename login }
        labels(first: 50) { nodes { name } }
        files(first: 100) { totalCount nodes { path changeType } }
        commits(first: 100) { totalCount nodes { commit { message } } }
        reviews(first: 100) {
          totalCount
          nodes { databaseId state submittedAt commit { oid } author { __typename login } }
        }
        timelineItems(last: 50, itemTypes: [CLOSED_EVENT, REVIEW_DISMISSED_EVENT]) {
          totalCount
          nodes {
            __typename
            ... on ClosedEvent { createdAt actor { __typename login } }
            ... on ReviewDismissedEvent { createdAt actor { __typename login } review { databaseId } }
          }
        }
      }
    }
  }
}
"""


def fixes_incident(texts: Iterable[str]) -> str | None:
    """The incidents a change's commit messages and description name in a `Fixes-Incident:` trailer (FIXES_INCIDENT),
    each once, in the order found, joined by a space as core.incidents `named` splits them; None for none."""
    found: list[str] = []
    for text in texts:
        for m in FIXES_INCIDENT.finditer(text or ""):
            found += [n for n in m.group(1).replace(",", " ").split() if n not in found]
    return " ".join(found) or None


def log_tail(log: str, lines: int = TAIL_LINES, chars: int = TAIL_CHARS) -> str:
    """The end of a failed job's own output, on one line (the control plane's ci_logs.tail). A job's log runs on past
    its failure (the post-job steps), so it is cut after its last `##[error]` line; the runner's timestamps, colour
    codes, group markers and its bare `Process completed with exit code N.` go; the last `lines` lines remain, joined by
    ` | `, cut to `chars` from the end."""
    rows = [LOG_NOISE.sub("", ln).strip() for ln in log.splitlines()]
    errors = [i for i, r in enumerate(rows) if r.startswith("##[error]")]
    rows = rows[:errors[-1] + 1] if errors else rows
    rows = [r.replace("##[error]", "error: ").replace("##[group]", "") for r in rows
            if r and r != "##[endgroup]" and not EXIT_LINE.fullmatch(r)]
    text = " | ".join(rows[-lines:])
    return text if len(text) <= chars else "..." + text[-chars:]


def _gql_user(a: dict | None) -> dict | None:
    """A GraphQL actor as the REST API gives it: a bot's login carries `[bot]`, so ids match whichever API read them."""
    if not a:
        return None
    login = a.get("login") or "ghost"
    if a.get("__typename") == "Bot":
        return {"login": login if login.endswith("[bot]") else f"{login}[bot]", "type": "Bot"}
    return {"login": login, "type": "User"}


def _complete(conn: dict | None) -> bool:
    return bool(conn) and (conn.get("totalCount") or 0) <= len(conn.get("nodes") or [])


def _gql_facts(forge, node: dict) -> dict:
    """What the REST path reads a call at a time, where the query brought all of it: a list cut short (over 100), or
    a renamed file (GraphQL gives no old path, which a sensitive path could leave by), is left for REST."""
    facts: dict = {}
    files = node.get("files") or {}
    if _complete(files) and not any(f.get("changeType") == "RENAMED" for f in files.get("nodes") or []):
        facts["paths"] = _file_paths({"filename": f["path"]} for f in files["nodes"])
    commits = node.get("commits") or {}
    messages = [(c.get("commit") or {}).get("message") or "" for c in commits.get("nodes") or []]
    if (node.get("author") or {}).get("__typename") == "Bot":
        facts["maker"] = "bot"
    elif any(forge.trailer.search(m) for m in messages):
        facts["maker"] = "agent"
    elif _complete(commits):
        facts["maker"] = "person"
    if _complete(commits):
        facts["messages"] = messages
    reviews = node.get("reviews") or {}
    if _complete(reviews):
        facts["reviews"] = [{"id": r.get("databaseId"), "state": r.get("state"), "submitted_at": r.get("submittedAt"),
                             "commit_id": (r.get("commit") or {}).get("oid"), "user": _gql_user(r.get("author"))}
                            for r in reviews.get("nodes") or []]
    facts["merged_by"] = _gql_user(node.get("mergedBy"))
    timeline = node.get("timelineItems") or {}
    if _complete(timeline):
        items = timeline.get("nodes") or []
        closes = [i for i in items if i.get("__typename") == "ClosedEvent"]
        facts["closed_by"] = _gql_user(closes[-1].get("actor")) if closes else None
        facts["dismissals"] = [{"event": "review_dismissed", "created_at": i.get("createdAt"),
                                "actor": _gql_user(i.get("actor")),
                                "dismissed_review": {"review_id": (i.get("review") or {}).get("databaseId")}}
                               for i in items if i.get("__typename") == "ReviewDismissedEvent"]
    return facts


def _rest_pr(node: dict) -> dict:
    """A GraphQL pull request in the REST shape the readers take."""
    return {"number": node["number"], "title": node.get("title") or "", "body": node.get("body") or "",
            "user": _gql_user(node.get("author")),
            "labels": [{"name": lb.get("name")} for lb in (node.get("labels") or {}).get("nodes") or []],
            "base": {"ref": node.get("baseRefName")},
            "head": {"ref": node.get("headRefName"), "sha": node.get("headRefOid")},
            "created_at": node.get("createdAt"), "updated_at": node.get("updatedAt"), "merged_at": node.get("mergedAt"),
            "closed_at": node.get("closedAt"), "merge_commit_sha": (node.get("mergeCommit") or {}).get("oid")}


def graphql_pull_requests(forge, repo: str, since: datetime) -> Iterator[tuple[dict, dict]]:
    """Pull requests last changed at or after `since`, newest change first, a page of PR_PAGE a query. A page is read
    whole, and paging stops after one that held an older pull request: GitHub's order lags, so one changed in the
    window can come after an older one (mandately#416 on 2026-11-19)."""
    owner, name = repo.split("/", 1)
    after = None
    while True:
        data = forge.query(PR_QUERY, {"owner": owner, "name": name, "first": PR_PAGE, "after": after})
        conn = ((data or {}).get("repository") or {}).get("pullRequests") or {}
        nodes = conn.get("nodes") or []
        yield from ((_rest_pr(n), _gql_facts(forge, n)) for n in nodes if _ts(n["updatedAt"]) >= since)
        page = conn.get("pageInfo") or {}
        if not page.get("hasNextPage") or any(_ts(n["updatedAt"]) < since for n in nodes):
            return
        after = page.get("endCursor")


HISTORY_QUERY = """
query($owner: String!, $name: String!, $ref: String!, $since: GitTimestamp!, $until: GitTimestamp!, $after: String) {
  repository(owner: $owner, name: $name) {
    ref(qualifiedName: $ref) {
      target {
        ... on Commit {
          history(first: 100, since: $since, until: $until, after: $after) {
            pageInfo { hasNextPage endCursor }
            nodes {
              oid committedDate message
              author { email name user { login } }
              parents(first: 1) { nodes { oid } }
              associatedPullRequests(first: 5) { nodes { mergedAt baseRefName } }
            }
          }
        }
      }
    }
  }
}
"""
def _deployment_run(statuses) -> str | None:
    """The run a deployment's statuses link to (`log_url`, else `target_url`: `.../actions/runs/<id>/job/...`)."""
    return next((m.group(1) for st in statuses
                 if (m := ACTIONS_RUN.search(str(st.get("log_url") or st.get("target_url") or "")))), None)


# The open query (`_open`): the default branch's name, and the checks at its RECENT latest commits and at each open pull
# request's head, every check run of each check suite (one a check that is a GitHub App's, a workflow's job, a deploy)
# and every commit status
OPEN_QUERY = """
query($owner: String!, $name: String!, $first: Int!, $recent: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef { name target { ... on Commit { history(first: $recent) { nodes { ...checks } } } } }
    pullRequests(states: OPEN, first: $first, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes { commits(last: 1) { nodes { commit { ...checks } } } }
    }
  }
}
fragment checks on Commit {
  oid
  status { contexts { context state } }
  checkSuites(first: 20) { nodes { checkRuns(first: 50) { nodes { databaseId name status conclusion } } } }
}
"""
DEPLOY_QUERY = """
query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    deployments(first: 50, after: $after, orderBy: {field: CREATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        databaseId environment commitOid createdAt
        creator { __typename login }
        statuses(first: 100) { nodes { state createdAt logUrl } }
      }
    }
  }
}
"""
BOT_EMAIL = re.compile(r"^(?:\d+\+)?(?P<login>[^@]+\[bot\])@users\.noreply\.github\.com$", re.I)


# --- a GitHub App's installation token: a rate limit of its own, refreshed before it expires -----------------------
APP_ID, APP_KEY = "MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY"
APP_INSTALLATION = "MANDATELY_GITHUB_APP_INSTALLATION"
APP_EARLY = 300             # seconds before its expiry that an installation token is replaced
STACK_UID = 10001           # the stack's services' user (deploy/Dockerfile), which reads the key through one ACL entry
ACL = "system.posix_acl_access"                 # Linux's xattr of a file's ACL: a version, then 8-byte entries
ACL_USER, ACL_GROUP_OBJ, ACL_GROUP, ACL_MASK = 0x02, 0x04, 0x08, 0x10


# --- what the connection needs (adapters/needs.py, STK-3224): each API call above with the App permission it uses -----
def _deploying(on: str) -> Callable[[dict], bool]:
    return lambda s: (s.get("deploys") or "deployments") == on


def _shipping(s: dict) -> bool:
    return bool(s.get("deploy_workflows"))


NEEDS = (
    needs.Permission("metadata", "read", (
        "GET /repos/{repo}", "GET /repos/{repo}/events", "GET /repos/{repo}/activity",
        "GET /repos/{repo}/rules/branches/{branch}", "GET /repos/{repo}/rulesets", "GET /repos/{repo}/rulesets/{id}",
        "GET /search/issues", "GET /installation/repositories")),
    needs.Permission("pull_requests", "read", (
        "GET /repos/{repo}/pulls", "GET /repos/{repo}/pulls/{n}", "GET /repos/{repo}/pulls/{n}/reviews",
        "GET /repos/{repo}/pulls/{n}/commits", "GET /repos/{repo}/pulls/{n}/files", "GET /repos/{repo}/commits/{sha}/pulls",
        "graphql repository.pullRequests")),
    needs.Permission("contents", "read", (
        "GET /repos/{repo}/commits", "GET /repos/{repo}/commits/{sha}", "GET /repos/{repo}/compare/{base}...{head}",
        "GET /repos/{repo}/git/ref/heads/{branch}", "GET /repos/{repo}/git/commits/{sha}", "GET /repos/{repo}/contents/{path}",
        "graphql repository.ref", "graphql repository.object", "graphql repository.defaultBranchRef")),
    needs.Permission("issues", "read", (        # closed_by, a dismissal's events, the conversation's comments
        "GET /repos/{repo}/issues/{n}", "GET /repos/{repo}/issues/{n}/events", "GET /repos/{repo}/issues/comments"),
        probe="/repos/{repo}/issues"),          # the comments read with Pull requests alone: the list needs Issues
    needs.Permission("deployments", "read", (
        "GET /repos/{repo}/deployments", "GET /repos/{repo}/deployments/{id}/statuses", "graphql repository.deployments"),
        when=_deploying("deployments")),
    needs.Permission("contents", "read", ("GET /repos/{repo}/releases",), when=_deploying("releases")),
    needs.Permission("actions", "read", (
        "GET /repos/{repo}/actions/workflows", "GET /repos/{repo}/actions/workflows/{id}/runs"),
        when=lambda s: _deploying("workflow")(s) or _shipping(s)),
    needs.Permission("actions", "read", (       # a check's run, and a deploy's run with its jobs and steps
        "GET /repos/{repo}/actions/runs/{id}", "GET /repos/{repo}/actions/runs/{id}/jobs"), when=_shipping),
    # the checks main requires, with writes on: commit statuses, then check runs (an App's), else Actions' jobs
    needs.Permission("statuses", "read", (
        "GET /repos/{repo}/commits/{sha}/statuses", "GET /repos/{repo}/commits/{sha}/status"), when=needs.writes),
    needs.Permission("checks", "read", ("GET /repos/{repo}/commits/{sha}/check-runs",), when=needs.writes, by="app"),
    needs.Permission("actions", "read", (       # a token's way to the check runs, and a red check's log tail
        "GET /repos/{repo}/actions/runs", "GET /repos/{repo}/actions/runs/{id}/jobs",
        "GET /repos/{repo}/actions/jobs/{id}/logs"), when=needs.writes, required=False),
    needs.Permission("administration", "read", (    # branch protection, read when no ruleset requires the merge check
        "GET /repos/{repo}/branches/{branch}/protection/required_status_checks",), required=False),
    needs.Permission("checks", "write", ("POST /repos/{repo}/check-runs",), when=needs.writes, by="app"),
    needs.Permission("statuses", "write", ("POST /repos/{repo}/statuses/{sha}",), when=needs.writes, by="token"),
    needs.Permission("pull_requests", "write", (      # a land's reopen of its closed pull request: PATCH
        "POST /repos/{repo}/issues/{n}/comments", "POST /repos/{repo}/pulls",
        "PUT /repos/{repo}/pulls/{n}/update-branch", "PATCH /repos/{repo}/pulls/{n}"), when=needs.writes),
    needs.Permission("contents", "write", (     # propose, land (and its push), merge
        "POST /repos/{repo}/git/refs", "DELETE /repos/{repo}/git/refs/heads/{branch}",
        "PUT /repos/{repo}/contents/{path}", "DELETE /repos/{repo}/contents/{path}",
        "PUT /repos/{repo}/pulls/{n}/merge"), when=needs.writes),
    needs.Permission("actions", "write", (      # a deploy and a check started, an owed job run again
        "POST /repos/{repo}/actions/workflows/{id}/dispatches", "POST /repos/{repo}/actions/jobs/{id}/rerun",
        "POST /repos/{repo}/actions/runs/{id}/rerun-failed-jobs"),
                     when=lambda s: needs.writes(s) and _shipping(s)),
    needs.Permission("actions", "write", (      # main's failed jobs run again once (core.mainline), and a red
        "POST /repos/{repo}/actions/runs/{id}/rerun-failed-jobs",), when=needs.writes, required=False),   # change's
    #                                             (core.integrator); without it a red is real at once
    needs.Permission("administration", "write", (   # an owner's Require it on main, on the stack's page
        "POST /repos/{repo}/rulesets", "PUT /repos/{repo}/rulesets/{id}"), required=False),
    needs.Permission("", "read", (              # the App's own token, and GitHub's count of what is left
        "GET /app", "GET /repos/{repo}/installation", "POST /app/installations/{id}/access_tokens",
        "GET /rate_limit")),
    # the credential, on the machine: an App's three, else a token and its host; `mand ready`'s github line reads them
    # (the stack's own: mand up sets them for the watch, the page and the dashboards, never in connections.env)
    *(needs.Variable(k, required=False, stack=True) for k in (APP_ID, APP_INSTALLATION, "GITHUB_TOKEN", "GH_TOKEN",
                                                              "GITHUB_API_URL")),
    needs.File(APP_KEY, "", required=False, stack=True, what="the App's key",
               without="the stack posts the merge check with GITHUB_TOKEN", unread="the watch cannot reach GitHub",
               goes_with=(APP_ID, APP_INSTALLATION),
               said=f"The stack posts the merge check as Mandately's GitHub App {{{APP_ID}}}, with the key in "
                    "{paths}."),
)


def refused(e: BaseException) -> str | None:
    """The call GitHub refused for a permission, as NEEDS names its calls: `graphql repository.deployments` for a
    GraphQL query's FORBIDDEN field, `GET /repos/a/b/deployments` for a REST 403 that is no rate limit; None for any
    other failure (STK-5447: the watch said only the raw GraphQL error)."""
    if not isinstance(e, HttpError):
        return None
    if e.status == 200:                         # a GraphQL error: query() raises its first, as GitHub gave it
        try:
            first = (json.loads(e.body or b"[]") or [{}])[0]
        except (ValueError, TypeError, IndexError):
            return None
        if not isinstance(first, dict) or first.get("type") != "FORBIDDEN":
            return None
        at = [x for x in (first.get("path") or []) if isinstance(x, str)]
        if len(at) < 2 or at[0] != "repository":
            return None
        return f"graphql repository.{at[1]}"
    if e.status != 403 or e.limited:
        return None
    method, _, rest = str(e).partition(" ")
    path = rest.partition(": HTTP")[0]
    at = path.find("/repos/")
    return f"{method} {path[at:]}" if at >= 0 else None


def acl_users(path: Path) -> dict[int, int] | None:
    """The users a file's ACL names, each with its read, write and execute bits as the ACL's mask leaves them, and the
    owning group's own bits under the key -1 (with an ACL, a stat's group bits are the mask); None when the file has
    no ACL beyond its mode. Read from the file's metadata, never its contents."""
    try:
        raw = os.getxattr(path, ACL)
    except (AttributeError, OSError):           # no ACL, a filesystem without them, or not Linux
        return None
    entries = [(int.from_bytes(raw[i:i + 2], "little"), int.from_bytes(raw[i + 2:i + 4], "little"),
                int.from_bytes(raw[i + 4:i + 8], "little")) for i in range(4, len(raw) - 7, 8)]
    mask = next((perm for tag, perm, _ in entries if tag == ACL_MASK), 0o7)
    out = {uid: perm & mask for tag, perm, uid in entries if tag == ACL_USER}
    out[-1] = max([perm & mask for tag, perm, _ in entries if tag in (ACL_GROUP_OBJ, ACL_GROUP)] or [0])
    return out


def shared_with(path: Path) -> bool:
    """Whether a key file grants anything to a user beyond its owner, this user and the stack's (STACK_UID): its group
    or every user by its mode, any other user or a group by its ACL. The stack's user reads a key its owner keeps
    private through one ACL entry (`setfacl -m u:10001:r`), which the mode alone shows as a group's read."""
    mode = path.stat().st_mode
    users = acl_users(path)
    if users is None:
        return bool(mode & 0o077)
    allowed = {STACK_UID, os.getuid()}
    return bool(mode & 0o007 or users.pop(-1) or any(perm for uid, perm in users.items() if uid not in allowed))


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class GitHubApp:
    """An installation token for a GitHub App, made on this machine: a JSON web token signed with the App's private
    key by `openssl` (so Mandately needs no cryptography library), exchanged for an installation's token, which lasts
    an hour and is replaced five minutes before it ends. The key is read only by openssl, never into Python."""

    def __init__(self, app_id: str, key: Path, api: str, installation: str | None = None,
                 transport: Transport | None = None, clock=time.time, openssl: str | None = None) -> None:
        self.app_id, self.key, self.installation, self.repo = str(app_id), Path(key), installation, ""
        self.http = Client(api, {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
                           transport, clock=clock)
        self.clock, self.openssl = clock, openssl or shutil.which("openssl")
        self._token, self._expires = "", 0.0
        self._ident: int | None = None
        self.permissions: dict | None = None        # the installation token's, as GitHub gives them when it mints one

    @classmethod
    def from_env(cls, env, api: str, transport: Transport | None = None) -> "GitHubApp":
        key = Path(env.get(APP_KEY) or "")
        if not env.get(APP_KEY) or not key.is_file():
            raise NotConnected(f"github: {APP_ID} is set, so {APP_KEY} must be the path to the App's private key "
                               "file")
        if shared_with(key):
            raise NotConnected(f"github: the App's private key {key} can be read by other users of this machine; "
                               f"run chmod 600 {key}")
        if not os.access(key, os.R_OK):
            raise NotConnected(f"github: this user (uid {os.getuid()}) cannot read the App's private key {key}. On "
                               f"Mandately's stack, let its user read the key on the server, and nobody else: setfacl "
                               f"-m u:{STACK_UID}:r <the key's path on the server>")
        app = cls(env[APP_ID], key, env.get("GITHUB_API_URL") or API, env.get(APP_INSTALLATION), transport)
        if not app.openssl:
            raise NotConnected("github: a GitHub App's token is signed with openssl, which this machine lacks")
        return app

    def jwt(self) -> str:
        """The App's own token, valid ten minutes (a minute back, for a clock that runs ahead)."""
        now = int(self.clock())
        signing = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + "." + _b64url(
            json.dumps({"iat": now - 60, "exp": now + 540, "iss": self.app_id}).encode())
        r = subprocess.run([self.openssl, "dgst", "-sha256", "-sign", str(self.key)], input=signing.encode(),
                           capture_output=True, timeout=30)
        if r.returncode != 0:
            raise NotConnected("github: openssl could not sign with the App's private key "
                               f"({r.stderr.decode(errors='replace').strip()[:120]})")
        return signing + "." + _b64url(r.stdout)

    def ident(self) -> int:
        """The App's id, which a required check names as its source: MANDATELY_GITHUB_APP_ID when it is that number,
        else, for an App named by its client id (which signs a token too), GitHub's answer to the App's own token."""
        if self.app_id.isdigit():
            return int(self.app_id)
        if self._ident is None:
            self.http.headers = {**self.http.headers, "Authorization": f"Bearer {self.jwt()}"}
            found = (self.http.get("/app") or {}).get("id")
            if not isinstance(found, int):
                raise NotConnected("github: GitHub did not give the App's id")
            self._ident = found
        return self._ident

    def token(self) -> str:
        """The installation's current token, made or replaced when it is near its end."""
        if self._token and self.clock() < self._expires - APP_EARLY:
            return self._token
        auth = {"Authorization": f"Bearer {self.jwt()}"}
        self.http.headers = {**self.http.headers, **auth}
        if not self.installation:
            found = self.http.get(f"/repos/{self.repo}/installation") or {}
            self.installation = str(found.get("id") or "")
            if not self.installation:
                raise NotConnected(f"github: the App is not installed on {self.repo}; install it there")
        made = self.http.send("POST", f"/app/installations/{self.installation}/access_tokens", {},
                              idempotent=True) or {}
        self._token = str(made.get("token") or "")
        self.permissions = made.get("permissions") if isinstance(made.get("permissions"), dict) else None
        expires = _ts(made.get("expires_at"))
        self._expires = expires.timestamp() if expires else self.clock() + 3600
        if not self._token:
            raise NotConnected("github: GitHub gave the App no installation token")
        return self._token


def _commit_user(author: dict) -> dict | None:
    """A commit's GitHub account as REST gives it: its user's login, or a bot's from its noreply address; None when
    the address belongs to no account (the commit is then its address, as over REST)."""
    if (author.get("user") or {}).get("login"):
        return {"login": author["user"]["login"], "type": "User"}
    m = BOT_EMAIL.match(author.get("email") or "")
    return {"login": m.group("login"), "type": "Bot"} if m else None


# git in the clone a commit's files are read from (`tree`, `merged_tree`): no hook runs, and a local remote is allowed
TREES_GIT = ["git", "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=always"]
# Who writes the merge commit of `update_echoes`, as git's settings: the stack's git has no identity of its own
MERGER = {f"GIT_{who}_{part}": value for who in ("AUTHOR", "COMMITTER")
          for part, value in (("NAME", "Mandately"), ("EMAIL", "mandately@users.noreply.github.com"))}


def _run(cmd: list[str], env: dict | None = None) -> str:
    # never a user name or password prompt on the terminal: a clone without access fails at once (STK-2798); `env`,
    # a connection's `_git_env`, carries its own access to the remote
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900,
                       env=env or {**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else
                           f"exit {r.returncode}")
    return r.stdout


def _edited(c: dict) -> bool:
    """A comment changed after it was posted. GitHub does not say by whom, so the core takes no command from it."""
    a, b = _ts(c.get("created_at")), _ts(c.get("updated_at"))
    return bool(a and b and (b - a).total_seconds() > 1)


def _files(listed: list[dict]) -> list[dict]:
    """What the merge check reads of each file of a pull request: path, status, patch (None where GitHub gives
    none), additions, deletions and blob sha."""
    return [{"path": f["filename"], "status": f.get("status"), "patch": f.get("patch"),
             "additions": int(f.get("additions") or 0), "deletions": int(f.get("deletions") or 0), "sha": f.get("sha")}
            for f in listed if f.get("filename")]


def _identities(raw) -> tuple[str | None, str | None, list[str]]:
    """(gate, lander, agents) from the connection's `identities`, checked."""
    if raw is None:
        return None, None, []
    if not isinstance(raw, dict) or set(raw) - set(IDENTITIES):
        raise NotConnected("github: `identities` names the logins that act: `gate`, `lander` and `agents`")
    gate, lander, agents = raw.get("gate"), raw.get("lander"), raw.get("agents") or []
    for key, login in (("gate", gate), ("lander", lander)):
        if login is not None and not (isinstance(login, str) and _login(login)):
            raise NotConnected(f"github: `identities.{key}` is one GitHub login, not {login!r}")
    if not isinstance(agents, list) or not all(isinstance(a, str) and _login(a) for a in agents):
        raise NotConnected("github: `identities.agents` lists the GitHub logins your agents push with")
    both = sorted({a.lower() for a in agents} & {str(x).lower() for x in (gate, lander) if x})
    if both:
        raise NotConnected(f"github: `identities.agents` names {both[0]}, which is also the gate's or the lander's: "
                           "an agent's login may neither post the merge check nor merge")
    return gate, lander, list(dict.fromkeys(agents))


def _login(s: str) -> bool:
    return bool(LOGIN.match(s.removesuffix("[bot]")))


def _file_paths(files) -> list[str]:
    out: list[str] = []
    for f in files:
        for k in ("filename", "previous_filename"):
            if f.get(k) and f[k] not in out:
                out.append(f[k])
    return out
