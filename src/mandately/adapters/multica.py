# SPDX-License-Identifier: Apache-2.0
"""The Multica board: each issue's timeline as core events, the workspace's people and statuses, and, once writes are
on, asks posted as comments. It is the `Board` of adapters/base.py with every capability declared (`issues`,
`projects`, `runs`, `inbox` and `agents`), and conformance.check_board holds it to each (STK-3621).

Connection (`.mandately/connections.yml`, section `board`, kind `multica`; these keys and no others):
    workspace   the workspace id or slug (required)
    server      the Multica server the team expects; checked, never followed: the token goes only to the server it
                was issued for (MULTICA_SERVER_URL beside MULTICA_TOKEN, else the multica CLI login's own server, else
                Multica Cloud), and a different `server` here stops the connection
    project     a project id or name to read; else every project
    profile     the multica CLI profile whose login to use (`multica --profile <name>`); else the default login
    writes      true to post asks as comments (the rules-on week); default false, and `comment` raises WritesOff
    steps       the issue metadata that marks a person's step (core.steps), as {key: value}; default
                {ledger_kind: step}
The token is MULTICA_TOKEN, else the CLI's login: the same names the multica CLI reads, so a machine where the CLI is
signed in needs nothing more. The token and its server come from the machine together, never from the repository; the
token is never written anywhere. Its account is who the asks come from: list it
under `agents` in people.yml, so its comments never count as a person's.

Writing: `comment` posts on the issue with the people it names mentioned, so Multica notifies them, and with every
agent of the workspace suppressed, so an ask never starts an agent's run. From a run a comment started on that issue
(`MULTICA_TASK_ID`, the run's `trigger_comment_id`), `comment` and `wake` post a reply under that comment: Multica
0.8.1 refuses such a run a top-level comment (HTTP 409, "set parent_id ... to the triggering comment"), and 0.6.2
takes either (STK-3019). A mention of an agent or of an id the
board does not know is written as plain text. A failed post is not retried after a server error, so an ask is never
posted twice. Two more writes, for Mandately's tools and `mand agents push` (STK-2675): `file_step` files a person's
step as a sub-issue (marked with `steps`, unassigned, its person in its `step_person` metadata, since the owner's
Inbox holds asks only: STK-3435), and `update_agent` sets an agent's instructions,
description, model and skills, and sets or removes named keys in its custom env. `agents` reads each agent's own copy
of these. For `mand skills push` (STK-2732), `put_skill` makes or updates a workspace skill with its files, and
`skills` lists them. For a team that starts from nothing (STK-2804): `runtimes` lists the workspace's runtimes,
`create_agent` makes an agent on one of them, open to every member of the workspace, `mcp_servers` and
`add_mcp_server` read and add to the workspace's MCP library, and `agent_mcp_servers` and `give_mcp_server` read and
give an agent its servers; `role` is the login's role in the workspace (owner, admin or member); `repositories` and
`add_repositories` read and add to the workspace's repository registry, as `multica repo add` does: a run starts in a
checkout of a repository the workspace registers, and in an empty folder without one (STK-3019); `child_done_off`
turns off Multica's wake of a parent's agent when its sub-issues close, for `mand start` (STK-5500).
Before any workspace, `MulticaServer` makes what `mand start` needs on a Multica
server of the team's own (STK-3079): an account by its emailed sign-in code, a workspace, invitations, and a personal
access token, each call as Multica 0.8.1 serves it. For incidents and spend asks (STK-2691), `file_issue` files an issue in a
project, assigned to a member or an agent (which starts its run), with its metadata set; when the issue is filed and a
metadata key still fails after its retries, it raises PartlyFiled with the issue's key, and `set_metadata` sets the
rest on that issue later; `set_project` puts an issue in a project, the one a request's filing lacked, from the
Planner's draft (STK-5446). For the merge check's review request (STK-2684), `wake` posts on the issue mentioning one
agent, so Multica starts that agent's run, with every other agent suppressed; the watch also uses it for the one retry
of an assignment or a mention that started no run, which it reads live with `runs_since` (STK-3040). Mandately's
`plan` tool files a plan's items through `file_issue` too, under their request (`parent`) and unassigned (STK-2685).
For a project's outcome list, zoom or stage changed on the Projects page (core.projects, STK-3106, STK-3055),
`project_block` reads a project's `## Outcomes` block as its description holds it now, and `set_project_block` puts a
new one in its place, every other line of the description as it is;
for the watch's dispatch,
`assign` gives an issue to an agent and, when its status is not in the todo category, moves it to the board's first todo
status in the same write, so the agent's run starts (on Multica an agent's issue in backlog parks). For a `pause` or
`stop` on the control issue (STK-3039), `queued_runs` reads the runs not started yet from the workspace's task snapshot,
`cancel_run` cancels one and `rerun` starts a cancelled one again, each by the issue's board id. Every write raises
WritesOff until writes are on, refused by the board contract itself (adapters/base.py `Board`); `update_agent`, `create_agent`,
`add_mcp_server`, `give_mcp_server`, `add_repositories` and `child_done_off` raise NotAllowed when the board refuses
the login the change (HTTP 403). The write that closes work is `close_issue` (STK-3027): it moves an issue to the board's first done
status, and leaves one already done or cancelled as it is; the watch's close on landing (core.closing) moves an item
whose change merged and a request whose last item closed, and `close_step` moves a person's step its reply closed.
Three small things for how a person reads Mandately's posts (STK-3326): `signature`, an attribute the watch sets from
lifecycle.yml on its own connection, ends every comment, reply and wake the connection posts (`_signed`, the one place;
the `ask` tool's connection has none, so its ask still ends with its mark); `link(key)` gives the markdown link
`[WX-12](/<workspace slug>/issues/WX-12)` for a key of this board's prefix and the key itself for any other; and
`file_issue` takes the board `status` to file in (an ask issue's, lifecycle.yml `asks.status`), refusing one the board
lacks.
For keeping each person's board Inbox in step with the ledger (core.inboxes, STK-3042 B35), `unassign` takes an issue
from one member, and only from them (with `own` False, only an assignment someone else made, `assigned_by`), `subscribers` and `unsubscribe` read and drop a member's subscription to an issue,
and `with_token` gives the same board as another account of the workspace, a person's own token, whose `inbox` reads
that account's rows not archived yet and `archive` archives one of them: a token reads and archives its own Inbox only.
For routing.yml's `lend` rows (core.seats, STK-3042 B38), core.seats decides what a seat is (its key and its telemetry
in an agent's custom env) and sets it through `update_agent`'s `env` (STK-3623): Multica replaces a custom env whole,
so every other key goes back as `****`, which it keeps as it is.

What becomes an event (timeline entry -> kind, data):
    created                       issue.created    status (the key it was created in), description (as it reads
                                                   now: the board keeps no older version), and the assignee it was
                                                   filed with (assignee, assignee_type), which Multica's timeline
                                                   records no change for: the first change's `from`, else the
                                                   issue's own (STK-3230)
    status_changed                issue.status     from, to (status keys, as `statuses()` lists them)
    duplicate_marked              issue.status     from, to (the cancelled status it moved to), duplicate_of
    assignee_changed              issue.assigned   assignee, assignee_type (person, agent, squad; None: unassigned)
    a comment or a reply          issue.comment    text, and mentions ([{id, name}], the agents its links name,
                                                   when it names any); a reply, reply_to (the event id of the
                                                   comment it is under) and reply_to_comment (that comment's id)
    any other change by a person  issue.edited     action (Multica's name for it: description_updated, ...)
An issue marked as a step (`steps`) is a person's step instead, and its timeline gives (data: step_id, request (its
parent issue), person (its `step_person` metadata, else its assignee), title, what, command, expected, reply from its
`## Step` section, and its metadata, whose `after`, `after_kind` and day marks it waits on, core.steps `waiting`):
    created                       step.opened      the above, and filed_by
    its person's reply, or        step.closed      step_id, request, result: ok (the reply word, or a done status),
    a done or cancelled status,                    failed (a reply starting `failed`), cancelled (marked a duplicate
    or marked a duplicate                          too, STK-3407)
    its person's reply word,      step.unmatched   step_id, request, reply, expected: the step stays open
    without the text its                           (core.steps `lacks`, STK-4126)
    `expect` names
    changed with no entry in      step.person      the above, as it is now: its `step_person` set on the board
    the window (a metadata set)                    moves the step to its new person (STK-5344)
An agent's run on an issue (as Multica's daemon reports it) adds, with the unit `<issue>/runs/<task id>`:
    made, and no daemon has       run.queued       job_id, request (the issue), agent, runner, trigger, attempt,
    started it                                     and, when the board says, trigger_comment (the event id of the
                                                   comment that woke it) and delivered (those of the comments the
                                                   run was given)
    started                       run.started      the same
    ended (any status but         run.finished     the same, and outcome (ok for completed, cancelled, failed for
    RUN_ACTIVE's)                                  any other word), minutes, usage (per model: provider, model and
                                                   its input, output, cache read and cache write tokens), error
Every board event also carries the issue's title, project (its name), labels, metadata (the issue's whole metadata, as
the board keeps it now), its parent's key (`parent`, None when it has none, so a parent removed on the board is gone
from the ledger at the next event), when it was filed (`opened`) and, when the board keeps one, its impact class
(metadata `impact`), its due and start dates (`due_date`, `start_date`; None when unset, read by core.selection) and
its stage and place on the board (`stage`, `position`, as Multica keeps them; an adopted plan's order, core.plans),
so an issue first seen through a later event is still classified, and a policy can name the board's
projects, labels or metadata that mark a fix. When the description has a `## Consent` section, its lines come too, as
written (`consent_block`): the core reads the bounds from them; its `scope:` lines outside that section come as
`brief_scope` (core.consent `brief`), the paths its brief says it reaches, and the paths it names in backticks there as
`brief_paths` (core.plans `paths_in`). The headings it holds come as `headings`, an empty list when it has none, so a
request the watch filed for a class that keeps coming back shows whether its cause is written on it (core.repeats
`unsorted`). When the description changed since the filing, by
anyone, an agent included, `described` says when it last did (the timeline's `description_updated`), so a replay of the
history knows a block it gives may have come later than the event (core.brief `dated`, STK-3854). Agent and system
bookkeeping (task_completed, wakeup_triggered, ...) is left out: nobody decided anything there. The two events dated
at the issue's last change, `updated_at` (a change with no timeline entry, and `issue`'s read), also carry who holds it
then (`assignee`, `assignee_type`, None when nobody): Multica keeps no entry for an unassignment made through its API
(STK-4118). An older event never does, as a replay of the history reads who held it then from `issue.assigned`.

Actors: a member is their email in lower case (`multica-member:<user id>` when the board shows none, never a display
name), an agent `multica-agent:<agent id>` with its name as the actor's name (anyone may name an agent after a person,
so a name never carries a right), the server itself `multica` (a bot). These are the ids a team writes in people.yml
(or maps there with `aliases`). A comment changed after it was posted is marked `edited`: the core takes no command
from it.

Reading: issues come newest change first (`sort=updated_at`), and paging stops at the first one last changed before
the window, so a watch pass costs one page, a timeline per changed issue, a page of runs per agent and the runs of
each issue where one started or ended. Setting an
issue's metadata leaves no timeline entry, only its `updated_at`: an issue changed in the window with no entry in it
gives one `issue.edited` event (`metadata_updated`) from the board itself, so a metadata-only change (a `recheck`, a
`verify`, a routing key) reaches the rules on the next pass (STK-3042 B57). `history(ref)` reads
one issue whole: three requests (the issue, its timeline, its runs). `issue(ref)` reads one issue as it stands now, in
one request: one `issue.edited` (`read`) from the board itself at its last change, with what every event carries, for
open work whose ledger row lacks a mark because its last event came before this connection sent it, such as a start
date before 2026-11-06 (core.watch reads each such issue once, STK-3457). Multica caps a timeline at 2000 entries
(header `X-Timeline-Truncated`); such issues are listed in `truncated` so a report can name them.

Runs are read from the agents, never through the issues that changed (STK-3398): a run starts and ends without
changing its issue, so a read by changed issue lost the end of each run that outlived its last comment (11 Lander runs
in a day held its slots), and both ends of a run on an issue nothing else touched. Each pass lists every agent's runs,
newest first, RUNS_READ a page (the control plane's cp-intake read every agent's newest 50 each pass, cp/intake.py
`tasks_of`, cp/runs.py `PER_AGENT`), back to the first page that reaches before the window, so a baseline over months
reads them all. A run's issue is named from the pass's changed issues, else read once and kept; a run on no issue, or
on an issue outside the connection's project, is left out. An agent's list says that a run started or ended and when;
the run's own record, with its token usage, is its issue's (`_whole`): only the issues with a run that started or
ended in the window are read for it. Any status but RUN_ACTIVE's is an end, `failed` unless the
board says completed or cancelled (cp/runs.py `ACTIVE`, cp/intake.py `run_end`). `run_ends(units)` gives the end of
each run a ledger still holds without one, whenever it ended, from the same lists: the watch asks it every pass
(core.watch), so an end one pass missed is recorded by the next, as cp-intake recorded each pass what a listed run
still lacked (cp/intake.py `run_rows`, `run_ended`). A run no longer among its agent's newest RUNS_READ is left to the
ledger's own time limit, as it was there. The account reads the runs of the agents Multica lists for it: a workspace
admin, as the install guide makes Mandately's account, is listed every agent, private ones too (checked on a board
with 9 private agents of another member, 2026-11-13). Whether a plain member is listed another member's private agent
is not checked; an agent the account is not listed gives no runs.

A run the board made that no daemon has started is recorded too, as `run.queued` at the time it was made (the control
plane filed a run's row at first sight, `dispatched` until a daemon took it, cp/intake.py `run_row`): it holds its
agent's slot, and a team's `run.states.queued` row can end one that never starts (the control plane's `dispatched`
after 1440 minutes, policy/lifecycle.yml:593). Once a daemon starts it, `run.started` follows and nothing else
changes. One that ends without starting (cancelled, or failed waiting for its folder) gives `run.finished` with 0
minutes, through `run_ends` alone: to a ledger that holds its row. So a run read only after it started gives no
`run.queued`, and one the board made and cancelled before any pass read it (Multica does that within a second, 5 times
on 2026-11-13) leaves nothing, as before.

`run_issue(agent, end)` names the issue of an agent's run from the branch Multica gives it, `agent/<agent>/<the last
12 characters of the run id>` (STK-3065): the agent whose name reads as `<agent>` (any other agent when none does), its
newest RUN_PAGE runs, and the key of the issue of the one whose id ends so. The GitHub connection asks it for a pull
request whose title names no issue (`cli.local.connect` joins them), so a `go` on that issue counts for it.

The board pushes its changes (`stream`, STK-4776): the websocket Multica's own web page reads its live updates from
(`/ws`, Multica's server/internal/realtime/hub.go `HandleWebSocket`), signed in as this connection is, by a first frame
`auth` that carries the token, which the server answers `auth_ack`. Each frame of a change the watch reads (STREAMED)
is a signal with the keys of the issues it names: an issue's `identifier`, or the key of an `issue_id`, read once and
kept. Other frames (an agent's status, a run's progress, the Inbox, chat) are no signal. The server pings every 54
seconds, so a connection silent for STREAM_IDLE seconds is taken as dropped; a drop is said, and the connection is
opened again after STREAM_BACKOFF seconds, doubled while it fails, to STREAM_MOST.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Collection, Iterator, Mapping, Sequence

from mandately.adapters.base import CAPABILITIES, Board, NotAllowed, PartlyFiled, refuse
from mandately.adapters.http import Client, HttpError, NotConnected, Transport, TransportError, origin
from mandately.adapters import needs, websocket
from mandately.core import consent, plans, playbooks
from mandately.core import steps as core_steps
from mandately.core.events import Actor, Event

ADAPTER = "MulticaBoard"
SETTINGS = ("workspace", "server", "project", "profile", "writes", "steps")   # connections.yml's keys; never a token
INBOX_FILES = "MANDATELY_INBOX_TOKENS"     # the files of the people's own board tokens (core.inboxes SETTING)
# adapters/needs.py: the board's token and server are the stack's own, which mand up sets; the people's board tokens
# are files on the machine, mounted read-only for the watch alone (STK-3042 B35; STK-3225)
NEEDS = (needs.Variable("MULTICA_TOKEN", required=False, stack=True),
         needs.Variable("MULTICA_SERVER_URL", required=False, stack=True),
         needs.File(INBOX_FILES, "", required=False, many=True, what="the board token in",
                    without="the watch keeps no board Inbox with it"))
# the frames of `/ws` that are a change the watch reads (`stream`): an issue's, its metadata's, a comment's, and a run
# that was made, started or ended (Multica's server/pkg/protocol/events.go)
STREAMED = ("issue:", "issue_metadata:", "comment:", "task:queued", "task:running", "task:completed", "task:failed",
            "task:cancelled")
STREAM_IDLE = 90                        # seconds with no frame, not even the server's ping, before a drop is taken
STREAM_BACKOFF, STREAM_MOST = 1, 60     # seconds before the stream opens again after a drop, doubled while it fails
KEPT = "****"                           # a custom env value Multica keeps as it is, and shows for one it hides
STEP_MARK = {"ledger_kind": "step"}      # the metadata that marks an issue as a person's step, unless `steps` says
STEP_PERSON = "step_person"             # the metadata that names a step's person: a step is filed unassigned (STK-3435)
STEP_BLOCKS = "blocks"                  # the metadata that names what waits on a step: issue keys, or `live`
OPEN_PAGES = 5                            # how many pages of a person's open steps `open_steps` reads at most
PROFILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
CLOUD = "https://api.multica.ai"     # Multica Cloud, the multica CLI's own default
PAGE = 100
RUN_PAGE = 200                            # an agent's newest runs `run_issue` reads: the most Multica gives a page
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
CORE_ACTIONS = {"created": "issue.created", "status_changed": "issue.status", "assignee_changed": "issue.assigned"}
DUPLICATE = "duplicate_marked"      # Multica's entry for an issue marked a duplicate, which it cancels (`_duplicate`)
DESCRIBED = "description_updated"   # Multica's entry for a change to the description, by anyone (`described`)
ASSIGNEE_TYPES = {"member": "person", "agent": "agent", "squad": "squad"}
SYSTEM = Actor("multica", "Multica", "bot")
TASK_ENV = "MULTICA_TASK_ID"         # set by Multica's daemon in every agent run it starts
RUNS_READ = 50                            # an agent's runs `events` reads a page, newest first: the control plane's
#                                           cp/runs.py PER_AGENT (its busiest agent ran about 15 an hour)
RUN_CURSOR = "x-agent-tasks-next-cursor"  # the response header naming the next, older page of an agent's runs
RUN_OUTCOMES = {"completed": "ok", "failed": "failed", "cancelled": "cancelled"}
# Multica's statuses of a run that has not ended (the control plane's cp/runs.py ACTIVE): any other is an end, and one
# RUN_OUTCOMES does not name reads `failed` (cp/intake.py `run_end`). `waiting_local_directory` is a run waiting for
# its folder before it starts.
RUN_ACTIVE = ("queued", "dispatched", "waiting_local_directory", "running")
NOT_STARTED = ("queued", "dispatched")     # a run Multica holds that no daemon has started (`queued_runs`)
USAGE = ("provider", "model", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
EPOCH, END = datetime(1970, 1, 1, tzinfo=timezone.utc), datetime.max.replace(tzinfo=timezone.utc)
STEP_HEADING = re.compile(r"^#{2,3}\s*step\s*$", re.I)
HEADING = re.compile(r"^#{1,3}\s")
# a comment's link to an agent, which starts its run
MENTION = re.compile(r"\[@?[^\]]*\]\(\s*mention://agent/([^)\s]+)\s*\)")


def consent_block(description: str | None) -> str | None:
    """The lines under a description's `## Consent` (or older `## Pre-approved`) heading, up to the next heading, as
    written; None when it has none. The core finds the heading, so both read it alike; parsing the lines is the core's
    too: an editor's escapes (`\\*`) and all are passed on unchanged."""
    return consent.section(description) or None


def outcomes_block(description: str | None) -> str:
    """A project description's `## Outcomes` block (or its older `## Initiative`) with its heading, up to the next
    heading, as written; "" when it has none. Reading the block is the core's (core.playbooks `block`)."""
    lines = (description or "").splitlines()
    start = next((i for i, line in enumerate(lines) if playbooks.HEADING.match(line)), None)
    if start is None:
        return ""
    end = next((j for j in range(start + 1, len(lines)) if consent.NEXT_HEADING.match(lines[j])), len(lines))
    return "\n".join(lines[start:end]).strip("\n")


def with_outcomes(description: str | None, block: str) -> str:
    """The description with its `## Outcomes` block (or its older `## Initiative`), up to the next heading, replaced by
    `block`; the block added at its end when it has none. Every other line stays as written."""
    lines = (description or "").splitlines()
    start = next((i for i, line in enumerate(lines) if playbooks.HEADING.match(line)), None)
    if start is None:
        return "\n\n".join(x for x in ((description or "").rstrip("\n"), block) if x) + "\n"
    end = next((j for j in range(start + 1, len(lines)) if consent.NEXT_HEADING.match(lines[j])), len(lines))
    tail = lines[end:]
    return "\n".join([*lines[:start], *block.splitlines(), *([""] if tail else []), *tail]) + "\n"


HEADS = re.compile(r"^#+[ \t]+(\S.*?)[ \t#\r]*$", re.M)     # a heading of a description, as `headings` carries it


def first_line(description: str | None) -> str | None:
    """The description's first line that holds text, as it reads now: the board keeps no older version of it, so an
    event read later carries the line the issue has at the read, not the one it had when the event happened."""
    return next((line.strip() for line in (description or "").splitlines() if line.strip()), None)


def repository_key(url: str) -> str:
    """A repository URL as `host/owner/name` in lower case, so its https and ssh forms, with or without `.git`, match."""
    u = str(url).strip().lower()
    u = re.sub(r"^[a-z+]+://", "", u)
    u = re.sub(r"^[^@/]+@", "", u)
    u = u.replace(":", "/", 1) if ":" in u.split("/", 1)[0] else u
    return u.rstrip("/").removesuffix(".git")


def same_repository(a: str, b: str) -> bool:
    return repository_key(a) == repository_key(b)


def section(description: str | None, heading: re.Pattern) -> str | None:
    """The lines under the first heading `heading` matches, up to the next heading; None when there is none."""
    lines = (description or "").splitlines()
    for i, line in enumerate(lines):
        if heading.match(line.strip()):
            body = []
            for rest in lines[i + 1:]:
                if HEADING.match(rest.strip()):
                    break
                body.append(rest.rstrip())
            text = "\n".join(body).strip("\n")
            return text or None
    return None


def _slug(name) -> str:
    """A name as Multica writes it in an agent's branch: lower case, each run of other characters one hyphen."""
    return re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")


def _ts(s: str) -> datetime:
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _run_times(r: dict) -> list[datetime]:
    """When the run `r` started and when it ended, as far as the board says, or, for one not started and not ended,
    when it was made: what places it in a window."""
    if r.get("started_at"):
        return [_ts(r[k]) for k in ("started_at", "completed_at") if r.get(k)]
    waits = str(r.get("status")) in RUN_ACTIVE or not r.get("completed_at")
    return [_ts(r["created_at"])] if waits and r.get("created_at") else []


def cli_login(profile: str | None = None, home: Path | None = None) -> dict:
    """The multica CLI's stored login (server_url, token, workspace_id), or {} when there is none."""
    if profile is not None and (not PROFILE.match(str(profile)) or ".." in str(profile)):
        raise NotConnected(f"multica: `profile` is a profile's name, like wx, not {profile!r}")
    root = (home or Path.home()) / ".multica"
    path = root / "profiles" / profile / "config.json" if profile else root / "config.json"
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def own_login(login: dict, env: dict) -> tuple[str | None, str]:
    """(token, server) of a board connection that has no token given in code: MULTICA_TOKEN with MULTICA_SERVER_URL
    beside it, else the multica CLI's stored login (`cli_login`); the server is Multica Cloud only when neither names
    one."""
    if env.get("MULTICA_TOKEN"):
        return env["MULTICA_TOKEN"], env.get("MULTICA_SERVER_URL") or CLOUD
    return login.get("token"), login.get("server_url") or CLOUD


def board_server(server: str | None = None, profile: str | None = None, env: dict | None = None,
                 home: Path | None = None) -> str:
    """The Multica server the board connection of connections.yml (`server`, `profile`) talks to, found as
    `MulticaBoard` finds it, without its token: `server` when it names one (the connection refuses a token for any
    other), else `own_login`'s. A person's token is sent here and nowhere else (cli/signin.py, STK-3177)."""
    env = os.environ if env is None else env
    return str(server) if server else own_login(cli_login(profile, home), env)[1]


class MulticaServer:
    """A Multica server before any workspace: what `mand start` makes there for a team that starts from nothing
    (STK-3079), each call as Multica 0.8.1 serves it (server/cmd/server/router.go at v0.8.1). A person signs in with a
    code sent to their email (`send_code`, then `verify_code`, which makes the account the first time and gives a
    session token); with that session they make a workspace (`create_workspace`), invite people to it (`invite`), take
    an invitation (`invitations`, `accept`), name themselves (`name`) and make a personal access token (`create_token`),
    which Multica lets only a person's session make. Every call takes the session it acts as; nothing is kept here.
    A call the server answers with an error raises HttpError, which `mand start` turns into the step to do by hand."""

    def __init__(self, server: str, transport: Transport | None = None) -> None:
        self.http = Client(server, {}, transport, retries=2)

    def _as(self, session: str, method: str, path: str, body: dict | None = None):
        url = self.http.url(path)
        got, _ = self.http.request(url, method, body, retry_failures=method == "GET",
                                   extra={"Authorization": f"Bearer {session}"})
        return got

    def send_code(self, email: str) -> None:
        """Ask the server to send a sign-in code to `email`: by email when it has a mail service, else to its backend's
        log, as `[DEV] Verification code for <email>: <code>`."""
        self.http.request(self.http.url("/auth/send-code"), "POST", {"email": email}, retry_failures=False)

    def verify_code(self, email: str, code: str) -> str:
        """The session token for `email` and its `code`; the account is made at its first sign-in."""
        got, _ = self.http.request(self.http.url("/auth/verify-code"), "POST", {"email": email, "code": code},
                                   retry_failures=False)
        token = str((got or {}).get("token") or "")
        if not token:
            raise NotConnected("multica: the sign-in gave no session")
        return token

    def me(self, session: str) -> dict:
        return self._as(session, "GET", "/api/me") or {}

    def name(self, session: str, name: str) -> None:
        self._as(session, "PATCH", "/api/me", {"name": name})

    def workspaces(self, session: str) -> list[dict]:
        return list(self._as(session, "GET", "/api/workspaces") or [])

    def create_workspace(self, session: str, name: str, slug: str) -> dict:
        """The workspace `slug` made with this session's person as its owner, or the one of theirs it names already."""
        have = next((w for w in self.workspaces(session) if w.get("slug") == slug), None)
        return have or self._as(session, "POST", "/api/workspaces", {"name": name, "slug": slug}) or {}

    def invite(self, session: str, workspace_id: str, email: str, role: str = "member") -> bool:
        """Invite `email` to the workspace as `role` (member or admin); False when they are a member or invited already."""
        try:
            self._as(session, "POST", f"/api/workspaces/{workspace_id}/members", {"email": email, "role": role})
        except HttpError as e:
            if e.status == 409:
                return False
            raise
        return True

    def invitations(self, session: str) -> list[dict]:
        """The invitations that wait for this session's person: id, workspace_id, role."""
        return list(self._as(session, "GET", "/api/invitations") or [])

    def accept(self, session: str, invitation_id: str) -> None:
        self._as(session, "POST", f"/api/invitations/{invitation_id}/accept", {})

    def create_token(self, session: str, name: str) -> str:
        """A personal access token for this session's person, `mul_...`, that does not expire."""
        got = self._as(session, "POST", "/api/tokens", {"name": name}) or {}
        token = str(got.get("token") or "")
        if not token.startswith("mul_"):
            raise NotConnected("multica: the server made no personal access token")
        return token


class MulticaBoard(Board):
    name = "multica"
    capabilities = frozenset(CAPABILITIES)          # every capability of the contract (adapters/base.py)

    def __init__(self, workspace: str, server: str | None = None, project: str | None = None,
                 profile: str | None = None, writes: bool = False, steps: dict | None = None,
                 token: str | None = None,
                 transport: Transport | None = None, env: dict | None = None, home: Path | None = None) -> None:
        env = os.environ if env is None else env
        self.env = env
        login = cli_login(profile, home)
        self.workspace_ref = str(workspace)
        self.project_ref = project
        if not isinstance(writes, bool):
            raise NotConnected(f"multica: `writes` is true or false, not {writes!r}")
        self.writes = writes
        self.signature: str | None = None           # the last line of what Mandately posts here, set by the watch
        mark = STEP_MARK if steps is None else steps
        if not isinstance(mark, dict) or not mark or not all(isinstance(v, str) for v in mark.values()):
            raise NotConnected("multica: `steps` names the metadata that marks a person's step, like "
                               "{ledger_kind: step}")
        self.step_mark = {str(k): v for k, v in mark.items()}
        self._categories: dict[str, str] | None = None
        self._parents: dict[str, str | None] = {}
        self._run_issues: dict[str, str] = {}       # a run id's last 12 characters -> its issue's key
        self._keys: dict[str, str | None] = {}      # an issue's board id -> its key, read once (`inbox`)
        self._run_refs: dict[str, str | None] = {}  # a run's issue's board id -> its key, None when not ours
        self._listed: dict[str, dict] | None = None  # the agents' runs the last `events` read, by id (`run_ends`)
        if token is not None:                       # given in code: the caller pairs it with its server
            home_server = server or CLOUD
        else:
            token, home_server = own_login(login, env)
        if not token:
            raise NotConnected("multica: no token. Set MULTICA_TOKEN or sign in with the multica CLI")
        if server and origin(server) != origin(home_server):
            raise NotConnected(f"multica: connections.yml names the board server {origin(server)}, but your Multica "
                               f"token is for {origin(home_server)}. A token goes only to the server it was issued "
                               f"for: sign in to {origin(server)} with the multica CLI, or set MULTICA_SERVER_URL "
                               "with MULTICA_TOKEN on this machine")
        server = home_server
        self.http = Client(server, {"Authorization": f"Bearer {token}"}, transport)
        self._ws: dict | None = None
        self._actors: dict[tuple[str, str], Actor] | None = None
        self._unknown: set[tuple[str, str]] = set()     # ids the map was read again for and still lacked
        self._squads: dict[str, str] | None = None
        self._project_id: str | None = None
        self._project_names: dict[str, str] | None = None
        self._blocks: dict[str, str] = {}           # a project's `## Outcomes` block, "" when it has none
        self.truncated: list[str] = []      # issues whose timeline the server cut short, last read

    # --- the workspace -------------------------------------------------------------------------------------------
    @property
    def workspace(self) -> dict:
        if self._ws is None:
            ref = self.workspace_ref
            spaces = self.http.get("/api/workspaces") or []
            found = [w for w in spaces if ref in (w.get("id"), w.get("slug"))]
            if not found:
                names = ", ".join(sorted(str(w.get("slug")) for w in spaces)) or "none"
                raise NotConnected(f"multica: workspace {ref!r} is not one this token can read ({names})")
            self._ws = found[0]
            self.http.headers["X-Workspace-ID"] = self._ws["id"]
        return self._ws

    @property
    def server(self) -> str:
        """The address of the Multica server this connection's token is for."""
        return self.http.origin

    @property
    def issue_prefix(self) -> str:
        """The workspace's issue key prefix ("WX" for WX-12): what a pull request names to link its issue."""
        return str(self.workspace.get("issue_prefix") or "")

    def _get(self, path: str, params: dict | None = None):
        ws = self.workspace["id"]
        return self.http.get(path, {**(params or {}), "workspace_id": ws})

    def statuses(self) -> list[dict]:
        """The workspace's statuses: [{key, name, category}], in the board's order."""
        d = self._get("/api/issue-statuses") or {}
        return [{"key": s["key"], "name": s.get("name") or s["key"], "category": s.get("category") or s["key"]}
                for s in d.get("statuses") or []]

    @property
    def account(self) -> Actor:
        """The account the token belongs to. When it is the Mandately account the team invited, list it under
        `agents` in people.yml, so its own comments are never counted as a person's."""
        me = self.http.get("/api/me") or {}
        aid = (me.get("email") or me.get("name") or me.get("id") or "").lower()
        return Actor(aid, me.get("name") or aid, "person")

    def people(self) -> list[Actor]:
        """Members (by email) and agents (by name) of the workspace."""
        return sorted({a for a in self._actor_map().values()}, key=lambda a: (a.type, a.id))

    def comment(self, ref: str, text: str, mention: Sequence[str] = ()) -> str | None:
        """Post `text` on issue `ref` ("WX-12"), mentioning the people `mention` names; the new comment's id."""
        if not str(text).strip():
            raise ValueError("multica: a comment needs text")
        tags = " ".join(self._mention(m) for m in dict.fromkeys(str(m) for m in mention if str(m).strip()))
        text = self._signed(text)
        body = {"content": f"{tags}\n\n{text}" if tags else str(text),
                "suppress_agent_ids": sorted(aid for kind, aid in self._actor_map() if kind == "agent"),
                **self._thread(ref)}
        posted = self.http.send("POST", f"/api/issues/{urllib.parse.quote(str(ref), safe='')}/comments", body,
                                {"workspace_id": self.workspace["id"]})
        return (posted or {}).get("id") if isinstance(posted, dict) else None

    def comment_files(self, ref: str, text: str, files: Mapping[str, bytes]) -> str | None:
        """`comment` with `files` attached ({name: bytes}), mentioning nobody: the Minter's verdict with its frames and
        the files its check left (STK-3459). Each file goes to Multica's `/api/upload-file` as a form (`file`, and
        `issue_id`, the issue's own id), and the comment names the ids that came back in `attachment_ids`, as Multica's
        own `--attachment` does. A folder in a name becomes part of the file's
        name (`shots/01-390.png` is `shots-01-390.png`). An upload the board refuses raises before any comment is
        posted, so the caller's retry posts one comment, never two; the files that went up before it stay unlinked on
        the board. The control plane attached a verdict's frames the same way (its tools/boxminter.py:2069)."""
        if not str(text).strip():
            raise ValueError("multica: a comment needs text")
        key = urllib.parse.quote(str(ref), safe="")
        issue = self._get(f"/api/issues/{key}") or {}
        if not isinstance(issue, dict) or not issue.get("id"):
            raise ValueError(f"multica: {ref} is no issue this board gives an id for, so no file can be attached")
        ids = []
        for name, data in files.items():
            boundary = "mandately-" + secrets.token_hex(16)
            filename = re.sub(r'[\\/"\r\n]+', "-", str(name)).strip("-") or "file"
            form = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                    "Content-Type: application/octet-stream\r\n\r\n").encode() + bytes(data) + (
                f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="issue_id"\r\n\r\n{issue["id"]}\r\n'
                f"--{boundary}--\r\n").encode()
            raw, _ = self.http.raw(self.http.url("/api/upload-file", {"workspace_id": self.workspace["id"]}), "POST",
                                   form, {"Content-Type": f"multipart/form-data; boundary={boundary}"},
                                   retry_failures=False)
            try:
                got = json.loads(raw or b"null")
            except ValueError:
                got = None
            if not isinstance(got, dict) or not got.get("id"):
                raise ValueError(f"multica: the board took {filename} and gave no id for it, so it cannot be attached")
            ids.append(str(got["id"]))
        body = {"content": self._signed(text), "attachment_ids": ids,
                "suppress_agent_ids": sorted(aid for kind, aid in self._actor_map() if kind == "agent"),
                **self._thread(ref)}
        posted = self.http.send("POST", f"/api/issues/{key}/comments", body, {"workspace_id": self.workspace["id"]})
        return (posted or {}).get("id") if isinstance(posted, dict) else None

    def comment_images(self, ref: str, before: datetime, most: int, under: int) \
            -> tuple[datetime, dict[str, bytes | None]] | None:
        """The images of the latest comment on issue `ref` posted before `before` that has any, as `comment_files`
        attaches them: (when it was posted, {file name: its bytes}), from `/api/issues/<ref>/comments` and each file's
        `/api/attachments/<id>/download`. Only those Multica lists as `image/*` and under `under` bytes, at most
        `most`; a file the download refuses, or one larger than it said, is None. None when no comment before then
        has one, or the workspace has no such issue. The control plane read a verdict's frames the same way (its
        tools/shipper.py:1064-1095)."""
        try:
            got = self._get(f"/api/issues/{urllib.parse.quote(str(ref), safe='')}/comments") or []
        except HttpError as e:
            if e.status == 404:
                return None
            raise
        got = got.get("comments") or [] if isinstance(got, dict) else got

        def images(c: dict) -> list[dict]:
            return [a for a in c.get("attachments") or [] if isinstance(a, dict) and a.get("id")
                    and str(a.get("content_type") or "").startswith("image/")]
        shown = [c for c in got if isinstance(c, dict) and c.get("created_at") and _ts(c["created_at"]) < before
                 and images(c)]
        if not shown:
            return None
        last = max(shown, key=lambda c: (_ts(c["created_at"]), str(c.get("id") or "")))
        out: dict[str, bytes | None] = {}
        for a in [a for a in images(last) if int(a.get("size_bytes") or 0) < under][:most]:
            name = str(a.get("filename") or a["id"])
            name = name if name not in out else f"{a['id']}-{name}"
            try:
                data = self.http.download(f"/api/attachments/{urllib.parse.quote(str(a['id']), safe='')}/download",
                                          {"workspace_id": self.workspace["id"]})
                out[name] = data if len(data) < under else None
            except (HttpError, TransportError, ValueError):     # named as missing by the caller
                out[name] = None
        return _ts(last["created_at"]), out

    def _signed(self, text: str) -> str:
        """`text` as this connection posts it: ending with its `signature` line, when the watch gave it one. The one
        place Mandately's own posts are signed, since every one of them goes through `comment`, `reply`, `wake` or
        `comment_files`; a connection that was given none (a tool's, a person's session) posts the text as it is."""
        text = str(text)
        return f"{text.rstrip()}\n\n{self.signature}" if self.signature and text.strip() else text

    def link(self, key: str) -> str:
        """The markdown link to issue `key` ("WX-12") on this board, `[WX-12](/<workspace>/issues/WX-12)`, as the web
        page reads it; `key` as it is when it is no issue of this workspace (a key of another prefix, or none)."""
        prefix = self.issue_prefix
        slug = self.workspace.get("slug")
        if not prefix or not slug or not str(key).startswith(f"{prefix}-") or not str(key)[len(prefix) + 1:].isdigit():
            return str(key)
        return f"[{key}](/{slug}/issues/{key})"

    def reply(self, ref: str, to: str, text: str) -> str | None:
        """Post `text` on issue `ref` ("WX-12") under the comment whose event id is `to` (`multica:<comment id>`, as
        `events` names it), mentioning nobody and starting no agent; the new comment's id."""
        if not str(text).strip():
            raise ValueError("multica: a comment needs text")
        if not str(to).startswith("multica:") or not str(to)[len("multica:"):]:
            raise ValueError(f"multica: {to} is no comment this board emitted")
        body = {"content": self._signed(text), "parent_id": str(to)[len("multica:"):],
                "suppress_agent_ids": sorted(aid for kind, aid in self._actor_map() if kind == "agent")}
        posted = self.http.send("POST", f"/api/issues/{urllib.parse.quote(str(ref), safe='')}/comments", body,
                                {"workspace_id": self.workspace["id"]})
        return (posted or {}).get("id") if isinstance(posted, dict) else None

    def wake(self, ref: str, agent: str, text: str) -> str | None:
        """Post `text` on issue `ref` ("WX-12") mentioning the agent `agent` (`multica-agent:<id>`), so Multica starts
        its run, with every other agent suppressed; the new comment's id. Raises ValueError for an agent the workspace
        does not have."""
        if not str(text).strip():
            raise ValueError("multica: a comment needs text")
        found = [(aid, a) for (kind, aid), a in self._actor_map().items() if kind == "agent" and a.id == str(agent)]
        if not found:
            raise ValueError(f"multica: this workspace has no agent {agent}")
        aid, a = found[0]
        body = {"content": f"[@{a.name}](mention://agent/{aid})\n\n{self._signed(text)}",
                "suppress_agent_ids": sorted(x for kind, x in self._actor_map() if kind == "agent" and x != aid),
                **self._thread(ref)}
        posted = self.http.send("POST", f"/api/issues/{urllib.parse.quote(str(ref), safe='')}/comments", body,
                                {"workspace_id": self.workspace["id"]})
        return (posted or {}).get("id") if isinstance(posted, dict) else None

    def _thread(self, ref: str) -> dict:
        """{"parent_id": the comment that started this run} when Multica's daemon started this process on issue `ref`
        with a comment, so a post there is a reply under it; {} in a person's session, or in a run an assignment or
        another issue started, or when the runs cannot be read: the post goes top-level, as before, and a 409 from it
        says why."""
        task = self.env.get(TASK_ENV)
        if not task:
            return {}
        try:
            runs = self._get(f"/api/issues/{urllib.parse.quote(str(ref), safe='')}/task-runs") or []
        except (HttpError, TransportError):     # a side read: it never stops the post it only places
            return {}
        run = next((r for r in runs if isinstance(r, dict) and r.get("id") == task), None)
        return {"parent_id": str(run["trigger_comment_id"])} if run and run.get("trigger_comment_id") else {}

    def file_step(self, request: str, person: str, title: str, description: str, blocks: str | None = None,
                  metadata: Mapping[str, str] | None = None) -> str:
        """File a person's step under issue `request` ("WX-12"), marked as a step (`steps`) and as the member
        `person`'s (an actor id this board emits) in its `step_person` metadata: its `## Step` section is in
        `description`. It is filed unassigned, so it never reaches their board Inbox, which holds asks only (STK-3435):
        their step shows in the stack's Inbox and on their runner. `blocks`, what waits on it (issue keys, or `live`),
        is its `blocks` metadata, which a rule may ask its person on at once (core.reactions), and each of `metadata`,
        the marks it waits on (core.steps `waiting`), is set too. Its key ("WX-31")."""
        who = str(person).lower()
        if not any(kind == "member" and a.id == who for (kind, _), a in self._actor_map().items()):
            raise ValueError(f"multica: {person} is not a member of this workspace")
        parent = self._get(f"/api/issues/{urllib.parse.quote(str(request), safe='')}") or {}
        if not parent.get("id"):
            raise ValueError(f"multica: no issue {request} to file the step under")
        mark = {**self.step_mark, STEP_PERSON: who, **({STEP_BLOCKS: blocks} if blocks else {}),
                **{str(k): str(v) for k, v in (metadata or {}).items() if v}}
        body = {"title": str(title), "description": str(description), "parent_issue_id": parent["id"],
                "status": "todo", "metadata": mark}
        made = self.http.send("POST", "/api/issues", body, {"workspace_id": self.workspace["id"]})
        key = (made or {}).get("identifier") if isinstance(made, dict) else None
        if not key:
            raise ValueError("multica: the board filed the step but returned no key")
        # Multica keeps no `metadata` sent with a new issue (v0.6.2), and without the mark `mand runner steps` never
        # shows the step (STK-2756): each key goes through the issue's metadata endpoint.
        for k, v in mark.items():
            path = f"/api/issues/{urllib.parse.quote(key, safe='')}/metadata/{urllib.parse.quote(k, safe='')}"
            self.http.send("PUT", path, {"value": v, "type": "string"}, {"workspace_id": self.workspace["id"]},
                           idempotent=True)
        return key

    def file_issue(self, title: str, description: str, project: str | None = None, assignee: str | None = None,
                   metadata: Mapping[str, str] | None = None, parent: str | None = None,
                   status: str | None = None) -> str:
        """File an issue in `project` (an id or name; else the connection's `project`, else none), assigned to
        `assignee` (an actor id this board emits: a member's email or `multica-agent:<id>`; None leaves it unassigned),
        with each `metadata` key set, and under the issue `parent` ("WX-7") when given. Assigning it to an agent is what
        starts the agent's run. It is filed in `status` (a status key the board lists), else in `todo`: a rule names
        the status of an ask issue (lifecycle.yml `asks.status`). Its key ("WX-31")."""
        if status is not None and status not in {st["key"] for st in self.statuses()}:
            raise ValueError(f"multica: this board has no status `{status}` to file the issue in")
        body: dict = {"title": str(title), "description": str(description), "status": status or "todo"}
        if parent:
            up = self._get(f"/api/issues/{urllib.parse.quote(str(parent), safe='')}") or {}
            if not up.get("id"):
                raise ValueError(f"multica: no issue {parent} to file the issue under")
            body["parent_issue_id"] = up["id"]
        pid = self._project_id_of(str(project)) if project else self._project()
        if pid:
            body["project_id"] = pid
        if assignee:
            who = next(((kind, uid) for (kind, uid), a in self._actor_map().items() if a.id == str(assignee).lower()
                        or a.id == str(assignee)), None)
            if who is None:
                raise ValueError(f"multica: {assignee} is not a member or an agent of this workspace")
            body["assignee_type"], body["assignee_id"] = who
        made = self.http.send("POST", "/api/issues", body, {"workspace_id": self.workspace["id"]})
        key = (made or {}).get("identifier") if isinstance(made, dict) else None
        if not key:
            raise ValueError("multica: the board filed the issue but returned no key")
        unset, why = self._put_metadata(key, metadata or {})   # Multica keeps no `metadata` sent with a new issue
        if unset:
            raise PartlyFiled("multica", key, unset, why)       # the issue exists: its key must not be lost
        return key

    def _project_row(self, project: str) -> dict:
        pid = self._project_id_of(str(project))
        rows = self._get("/api/projects") or []
        rows = rows if isinstance(rows, list) else rows.get("projects") or []
        found = next((p for p in rows if isinstance(p, dict) and p.get("id") == pid), None)
        if found is None:
            raise NotConnected(f"multica: no project {project!r} in this workspace")
        return found

    def project_block(self, project: str) -> str:
        """The `## Outcomes` block of `project` (its name or id) as its description holds it now, "" when it has none:
        what the watch reads before it writes a change from the Projects page (core.projects)."""
        return outcomes_block(self._project_row(project).get("description"))

    def project_blocks(self) -> dict[str, str]:
        """Every project's `## Outcomes` block as its description holds it now, by the project's name ("" for one with
        none), in one read: what the watch reads each pass (core.projects `read_blocks`), so a block written on the
        board shows on the Projects page within a pass, whether or not an issue of the project moved (STK-3081)."""
        rows = self._get("/api/projects") or []
        rows = rows if isinstance(rows, list) else rows.get("projects") or []
        return {str(p.get("title") or p.get("name") or p["id"]): outcomes_block(p.get("description"))
                for p in rows if isinstance(p, dict) and p.get("id")}

    def set_project_block(self, project: str, block: str) -> None:
        """Put `block` in place of the `## Outcomes` block of `project` (its name or id), or at the end of its
        description when it has none, the rest of the description as it is (`with_outcomes`). Raises WritesOff until
        writes are on."""
        found = self._project_row(project)
        text = with_outcomes(found.get("description"), block)
        self.http.send("PUT", f"/api/projects/{urllib.parse.quote(str(found['id']), safe='')}", {"description": text},
                       {"workspace_id": self.workspace["id"]}, idempotent=True)

    def set_metadata(self, ref: str, metadata: Mapping[str, str]) -> None:
        """Set each `metadata` key on issue `ref` ("WX-31"): what `file_issue` could not set when it filed it. Raises
        when a key is still not set after its retries; setting a key again is harmless."""
        unset, why = self._put_metadata(str(ref), metadata)
        if unset:
            raise RuntimeError(f"multica: the metadata {', '.join(unset)} is not set: {why}")

    def set_project(self, ref: str, project: str) -> None:
        """Put issue `ref` ("WX-31") in the project `project` (its name or id): the project a request's filing lacked,
        from the Planner's draft (core.tools `_draft`, STK-5446). Raises ValueError for a project the workspace lacks,
        and WritesOff until writes are on."""
        try:
            pid = self._project_id_of(str(project))
        except NotConnected as e:
            raise ValueError(str(e)) from e
        self.http.send("PUT", f"/api/issues/{urllib.parse.quote(str(ref), safe='')}", {"project_id": pid},
                       {"workspace_id": self.workspace["id"]}, idempotent=True)

    def assign(self, ref: str, agent: str) -> bool:
        """Give issue `ref` ("WX-31") to the agent `agent` (an actor id this board emits, `multica-agent:<id>`), so its
        run starts: an issue whose status is not in the todo category moves to the board's first todo status in the
        same write, since an agent's issue in backlog parks. True when it was given; False, with nothing written, when
        the issue is in a done or cancelled status, which it keeps: the board is read right before the write, so
        an issue closed or cancelled since the watch last read it is never moved back to todo (STK-3449: STK-3465,
        cancelled 32 seconds after dispatch decided, was moved `cancelled -> todo` and given to the Lander two seconds
        later). Raises ValueError for an agent the workspace lacks."""
        uid = next((aid for (kind, aid), a in self._actor_map().items() if kind == "agent" and a.id == str(agent)),
                   None)
        if uid is None:
            raise ValueError(f"multica: {agent} is not an agent of this workspace")
        path = f"/api/issues/{urllib.parse.quote(str(ref), safe='')}"
        body: dict = {"assignee_type": "agent", "assignee_id": uid}
        statuses = self.statuses()
        now = (self._get(path) or {}).get("status")
        if any(st["key"] == now and st["category"] in ("done", "cancelled") for st in statuses):
            return False
        if not any(st["key"] == now and st["category"] == "todo" for st in statuses):
            todo = next((st["key"] for st in statuses if st["category"] == "todo"), None)
            if todo is not None:
                body["status"] = todo
        self.http.send("PUT", path, body, {"workspace_id": self.workspace["id"]}, idempotent=True)
        return True

    def queued_runs(self, running: bool = False) -> list[dict]:
        """The agents' runs Multica queued that no daemon has started yet (`queued`, `dispatched`), across the
        workspace: id, ref (the issue's key, "" for a run on no issue), agent (`multica-agent:<id>`) and status. With
        `running`, every run that has not ended (RUN_ACTIVE): what a `hold` on a request cancels on its tree (the
        control plane's tools/release_guard.py:116 `ACTIVE_TASK`, :1518)."""
        rows = self._get("/api/agent-task-snapshot") or []
        keys: dict[str, str] = {}
        out = []
        for t in rows if isinstance(rows, list) else []:
            if not isinstance(t, dict) or not t.get("id") or t.get("status") not in (RUN_ACTIVE if running
                                                                                     else NOT_STARTED):
                continue
            issue = str(t.get("issue_id") or "")
            if issue and issue not in keys:
                keys[issue] = str((self._get(f"/api/issues/{urllib.parse.quote(issue, safe='')}") or {})
                                  .get("identifier") or "")
            out.append({"id": str(t["id"]), "ref": keys.get(issue, ""),
                        "agent": self._actor("agent", t.get("agent_id")).id, "status": t["status"]})
        return out

    def cancel_run(self, ref: str, run_id: str) -> None:
        """Cancel the run `run_id` on issue `ref` ("WX-12"), queued or running. A run asked to stop may still end its
        own way: what it did is read from its runs (`runs_since`). Raises WritesOff until writes are on, and the
        board's answer when it refuses."""
        self.http.send("POST", f"/api/issues/{self._issue_id(ref)}/tasks/{urllib.parse.quote(str(run_id), safe='')}"
                       "/cancel", {}, {"workspace_id": self.workspace["id"]})

    def rerun(self, ref: str, run_id: str) -> None:
        """Start the run `run_id` on issue `ref` again, once it was cancelled: Multica queues a new run of the same
        agent for the same trigger. Raises WritesOff until writes are on."""
        self.http.send("POST", f"/api/issues/{self._issue_id(ref)}/rerun", {"task_id": str(run_id)},
                       {"workspace_id": self.workspace["id"]})

    def _issue_id(self, ref: str) -> str:
        """The board's own id of issue `ref`, which a run's endpoints take in place of its key."""
        found = (self._get(f"/api/issues/{urllib.parse.quote(str(ref), safe='')}") or {}).get("id")
        if not found:
            raise ValueError(f"multica: there is no issue {ref}")
        return urllib.parse.quote(str(found), safe="")

    def _put_metadata(self, key: str, metadata: Mapping[str, str]) -> tuple[dict, Exception | None]:
        """Put each key through the issue's metadata endpoint: (the keys not set, with their values; the last error)."""
        unset: dict = {}
        why: Exception | None = None
        for k, v in metadata.items():
            path = f"/api/issues/{urllib.parse.quote(key, safe='')}/metadata/{urllib.parse.quote(str(k), safe='')}"
            try:
                self.http.send("PUT", path, {"value": str(v), "type": "string"}, {"workspace_id": self.workspace["id"]},
                               idempotent=True)
            except Exception as err:  # noqa: BLE001 - the issue exists; the caller decides what a key not set means
                unset[str(k)], why = str(v), err
        return unset, why

    def close_issue(self, ref: str, status: str | None = None) -> bool:
        """Move issue `ref` ("WX-12") to the board status `status`, else to the board's first done status: the write
        that closes work. True when it moved; False when the board has no done status, or the issue is in a done or
        cancelled status already, which it keeps, so a cancelled issue never becomes done. Raises WritesOff until
        writes are on, and ValueError, before any write, for a `status` the board does not have."""
        statuses = self.statuses()
        if status is not None and not any(s["key"] == status for s in statuses):
            raise ValueError(f"multica: there is no status {status}")
        done = status or next((s["key"] for s in statuses if s["category"] == "done"), None)
        if done is None:
            return False
        path = f"/api/issues/{urllib.parse.quote(str(ref), safe='')}"
        now = (self._get(path) or {}).get("status")
        if any(s["key"] == now and s["category"] in ("done", "cancelled") for s in statuses):
            return False
        self.http.send("PUT", path, {"status": done}, {"workspace_id": self.workspace["id"]}, idempotent=True)
        return True

    def reopen(self, ref: str, person: str, status: str | None = None) -> bool:
        """Give issue `ref` ("WX-31") to `person` (an actor id this board emits: a member, or an agent such as a
        person's deputy, as `file_issue` takes) again and, when it is in a done or cancelled status, move it to `status`
        (a status key the board lists), else to the board's first todo status, in one write: an ask issue asked again
        (core.asks `again`; the control plane's cp/asks.py:221-222 and :242-243, backlog and assigned). An open issue
        keeps its status. Only what differs is written: True when it wrote, False, with nothing written, when it was
        open and theirs already. Raises WritesOff until writes are on, and ValueError, before any write, for a status
        the board lacks or a person who is no member or agent. Until STK-5570 it found a member alone, so an ask asked
        again for a deputy that is an agent was never posted (STK-6238, 28 December 2026)."""
        statuses = self.statuses()
        if status is not None and status not in {st["key"] for st in statuses}:
            raise ValueError(f"multica: this board has no status `{status}` to reopen the issue in")
        kind, uid = next(((kind, u) for (kind, u), a in self._actor_map().items()
                          if a.id in (str(person).lower(), str(person))), (None, None))
        if uid is None:
            raise ValueError(f"multica: {person} is not a member or an agent of this workspace")
        path = f"/api/issues/{urllib.parse.quote(str(ref), safe='')}"
        now = self._get(path) or {}
        body: dict = {}
        if any(st["key"] == now.get("status") and st["category"] in ("done", "cancelled") for st in statuses):
            body["status"] = status or next((st["key"] for st in statuses if st["category"] == "todo"), "todo")
        if now.get("assignee_type") != kind or now.get("assignee_id") != uid:
            body["assignee_type"], body["assignee_id"] = kind, uid
        if not body:
            return False
        self.http.send("PUT", path, body, {"workspace_id": self.workspace["id"]}, idempotent=True)
        return True

    def move_issue(self, ref: str, status: str, unassign: bool = False) -> None:
        """Move issue `ref` to the board status `status`: work a review sent back goes back to where it is built
        (core.reactions). With `unassign`, it is nobody's in the same write, so no run starts on it: a `hold`'s tree
        (core.reactions `stop`). Raises WritesOff until writes are on."""
        body = {"status": str(status), **({"assignee_type": None, "assignee_id": None} if unassign else {})}
        self.http.send("PUT", f"/api/issues/{urllib.parse.quote(str(ref), safe='')}", body,
                       {"workspace_id": self.workspace["id"]}, idempotent=True)

    def close_step(self, ref: str) -> None:
        """Move the step `ref` to the board's first done status (`close_issue`), once its person's reply said it
        worked. The reply closes it on the ledger; without this it stayed open on the board for a person to move
        (STK-2756). Raises WritesOff until writes are on."""
        self.close_issue(ref)

    # --- a person's Inbox and subscriptions (core.inboxes, STK-3042 B35) ------------------------------------------
    def unassign(self, ref: str, person: str, own: bool = True) -> bool:
        """Take issue `ref` ("WX-12") from the member `person` (an actor id this board emits): True when it was
        theirs and is now nobody's; False, with nothing written, when someone else or nobody holds it. With `own`
        False, an assignment they made themselves stays theirs (False): only one someone else made is taken, as read
        from the issue's timeline (`assigned_by`). Raises WritesOff until writes are on."""
        path = f"/api/issues/{urllib.parse.quote(str(ref), safe='')}"
        now = self._get(path) or {}
        who = str(person).lower()
        if now.get("assignee_type") != "member" or not now.get("assignee_id") \
                or self._actor("member", str(now["assignee_id"])).id != who:
            return False
        if not own and self.assigned_by(ref, now) == who:
            return False
        if self._is_step(now) and not (now.get("metadata") or {}).get(STEP_PERSON):
            # a step filed assigned, before STK-3435: its person moves to its metadata first, or it would have none
            unset, why = self._put_metadata(str(ref), {STEP_PERSON: who})
            if unset:
                raise RuntimeError(f"multica: {ref}'s person could not be kept on it, so it stays assigned: {why}")
        self.http.send("PUT", path, {"assignee_type": None, "assignee_id": None},
                       {"workspace_id": self.workspace["id"]}, idempotent=True)
        return True

    def assigned_by(self, ref: str, issue: dict | None = None) -> str | None:
        """Who made the current assignment of issue `ref` (an actor id this board emits): the actor of the timeline's
        last change to its assignee, else its creator when it was filed assigned; None when nobody holds it. `issue`
        is the issue as just read, when the caller has it."""
        issue = issue if issue is not None else (self._get(f"/api/issues/{urllib.parse.quote(str(ref), safe='')}")
                                                 or {})
        holder = issue.get("assignee_id")
        if not holder:
            return None
        entries = self._get(f"/api/issues/{urllib.parse.quote(str(ref), safe='')}/timeline") or []
        made = [e for e in entries if isinstance(e, dict) and e.get("action") == "assignee_changed"
                and (e.get("details") or {}).get("to_id") == holder]
        if made:
            last = max(made, key=lambda e: (e.get("created_at") or "", e.get("id") or ""))
            return self._actor(last.get("actor_type"), last.get("actor_id")).id
        return self._actor(issue.get("creator_type"), issue.get("creator_id")).id

    def subscribers(self, ref: str) -> list[str]:
        """The members subscribed to issue `ref`, as the actor ids this board emits; agents left out."""
        rows = self._get(f"/api/issues/{self._issue_id(ref)}/subscribers") or []
        return sorted({self._actor("member", str(r["user_id"])).id for r in rows if isinstance(r, dict)
                       and r.get("user_type") == "member" and r.get("user_id")})

    def unsubscribe(self, ref: str, person: str) -> bool:
        """Unsubscribe the member `person` (an actor id this board emits) from issue `ref`, so its activity no longer
        reaches their Inbox: True when they were subscribed, False, with nothing written, when they were not or are
        no member. Raises WritesOff until writes are on."""
        who = str(person).lower()
        uid = next((u for (kind, u), a in self._actor_map().items() if kind == "member" and a.id == who), None)
        if uid is None:
            return False
        issue = self._issue_id(ref)
        rows = self._get(f"/api/issues/{issue}/subscribers") or []
        if not any(isinstance(r, dict) and r.get("user_type") == "member" and r.get("user_id") == uid for r in rows):
            return False
        self.http.send("POST", f"/api/issues/{issue}/unsubscribe", {"user_id": uid, "user_type": "member"},
                       {"workspace_id": self.workspace["id"]}, idempotent=True)
        return True

    def set_description(self, ref: str, text: str, title: str | None = None) -> None:
        """Replace issue `ref`'s description with `text`, and its title with `title` when given, in one write: a
        person's Inbox written for their standup (cli/waiting), a train's issue as its list changes (core.shipper).
        Raises WritesOff until writes are on."""
        self.http.send("PUT", f"/api/issues/{urllib.parse.quote(str(ref), safe='')}",
                       {"description": str(text), **({"title": str(title)} if title is not None else {})},
                       {"workspace_id": self.workspace["id"]}, idempotent=True)

    def resolve_comment(self, comment: str) -> None:
        """Resolve the comment `comment` by its id, as `multica issue comment resolve` does: what a closed issue's
        learnings named (core.closing). Raises WritesOff until writes are on."""
        self.http.send("POST", f"/api/comments/{urllib.parse.quote(str(comment), safe='')}/resolve", {},
                       {"workspace_id": self.workspace["id"]}, idempotent=True)

    def with_token(self, token: str) -> "MulticaBoard":
        """This board as another account of the workspace reads and writes it: the same server, workspace, project and
        writes, with `token`, a person's own, so their Inbox is read and archived as theirs. The token goes to this
        board's server and nowhere else."""
        return MulticaBoard(self.workspace_ref, server=self.http.base, project=self.project_ref, writes=self.writes,
                            steps=self.step_mark, token=token, transport=self.http.transport, env={})

    def inbox(self) -> list[dict]:
        """The rows of this token's own Inbox that are not archived, oldest first: id, ref (its issue's key), type
        (Multica's: new_comment, mentioned, assignee_changed, status_changed, ...) and at. A row on no issue, or on
        one this token cannot read, is left out. A token reads its own account's Inbox only."""
        rows = self._get("/api/inbox") or []
        out = []
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict) or r.get("archived") or not r.get("id") or not r.get("issue_id") \
                    or not r.get("created_at"):
                continue
            ref = self._key_of(str(r["issue_id"]))
            if ref:
                out.append({"id": str(r["id"]), "ref": ref, "type": str(r.get("type") or ""),
                            "at": _ts(r["created_at"])})
        return sorted(out, key=lambda r: (r["at"], r["id"]))

    def archive(self, row: str) -> None:
        """Archive the row `row` of this token's own Inbox; Multica may archive its issue's other rows with it. Raises
        WritesOff until writes are on."""
        self.http.send("POST", f"/api/inbox/{urllib.parse.quote(str(row), safe='')}/archive", {},
                       {"workspace_id": self.workspace["id"]}, idempotent=True)

    def _key_of(self, issue_id: str) -> str | None:
        """The key ("WX-12") of the issue with the board's own id `issue_id`, read once and kept: an issue's key never
        changes. None for an issue this token cannot read."""
        if issue_id not in self._keys:
            try:
                found = self._get(f"/api/issues/{urllib.parse.quote(issue_id, safe='')}") or {}
            except HttpError as e:
                if e.status not in (403, 404):
                    raise
                found = {}
            self._keys[issue_id] = str(found.get("identifier") or "") or None
        return self._keys[issue_id]

    def agents(self) -> list[dict]:
        """The workspace's agents as their definitions push to them: id, actor (the actor id runs carry), name,
        instructions, description, model and skills (names), and runtime, the id of the runtime each runs on, from the
        list (an agent's own read leaves it out). Archived agents are left out."""
        out = []
        for ag in self._get("/api/agents") or []:
            if ag.get("archived_at"):
                continue
            one = self._get(f"/api/agents/{urllib.parse.quote(str(ag['id']), safe='')}") or {}
            skills = one.get("skills") or []
            out.append({"id": ag["id"], "actor": f"multica-agent:{ag['id']}", "name": one.get("name") or ag.get("name"),
                        "instructions": one.get("instructions") or "", "description": one.get("description") or "",
                        "model": one.get("model") or "",
                        "skills": [k.get("name") if isinstance(k, dict) else str(k) for k in skills],
                        "runtime": ag.get("runtime_id") or one.get("runtime_id")})
        return out

    def agent_list(self) -> list[dict]:
        """The workspace's agents from its list alone, archived left out: id, actor and name. One call where `agents`
        makes one for each agent as well, for a count that needs no more."""
        return [{"id": ag["id"], "actor": f"multica-agent:{ag['id']}", "name": ag.get("name")}
                for ag in self._get("/api/agents") or [] if not ag.get("archived_at")]

    def update_agent(self, agent_id: str, instructions: str | None = None, description: str | None = None,
                     model: str | None = None, skills: Sequence[str] | None = None,
                     env: Callable[[Mapping[str, str]], Mapping[str, str | None]] | None = None) -> None:
        """Set what is given of agent `agent_id`'s instructions, description, model and skills (by name: each must be a
        skill of the workspace). `env` sets or removes named keys in its custom env: given the env as Multica shows it
        (a value it hides left out), it returns {key: the value to set, or None to remove it}. Multica replaces a custom
        env whole, so every other key goes back as `****`, which it keeps as it is; a value goes to this board's server
        and is never written anywhere. Raises WritesOff until writes are on, and NotAllowed when the board refuses this
        login the change (HTTP 403: Multica lets only an agent's owner or a workspace admin change it, and only them or
        a workspace owner read or change its custom env)."""
        ids = None
        if skills is not None:
            known = {str(k.get("name")): k["id"] for k in self._get("/api/skills") or [] if isinstance(k, dict)}
            missing = [n for n in skills if n not in known]
            if missing:
                raise ValueError(f"multica: no skill named {missing[0]} in this workspace")
            ids = [known[n] for n in skills]
        body = {k: v for k, v in (("instructions", instructions), ("description", description), ("model", model))
                if v is not None}
        path, ws = f"/api/agents/{urllib.parse.quote(str(agent_id), safe='')}", {"workspace_id": self.workspace["id"]}
        what = "this agent"
        try:
            if body:
                self.http.send("PUT", path, body, ws, idempotent=True)
            if ids is not None:
                what = "this agent's skills"
                self.http.send("PUT", f"{path}/skills", {"skill_ids": ids}, ws, idempotent=True)
            if env is not None:
                what = "this agent's env"
                have = (self.http.get(f"{path}/env", ws) or {}).get("custom_env") or {}
                change = env({k: v for k, v in have.items() if isinstance(v, str) and v != KEPT})
                out = {k: KEPT for k in have if k not in change}
                out.update({k: v for k, v in change.items() if v is not None})
                self.http.send("PUT", f"{path}/env", {"custom_env": out}, ws, idempotent=True)
        except HttpError as e:
            if e.status != 403:
                raise
            raise NotAllowed("multica", what) from e

    # --- a team's agents, from nothing (STK-2804) ----------------------------------------------------------------
    def role(self) -> str | None:
        """The login's role in the workspace: owner, admin or member; None when the board does not say."""
        me = self.http.get("/api/me") or {}
        for mem in self._get(f"/api/workspaces/{self.workspace['id']}/members") or []:
            if me.get("id") and mem.get("user_id") == me.get("id"):
                return mem.get("role")
        return None

    def repositories(self) -> list[str]:
        """The URLs of the repositories the workspace registers: a run starts in a checkout of one of them."""
        ws = self._get(f"/api/workspaces/{self.workspace['id']}") or {}
        return [str(r["url"]) for r in ws.get("repos") or [] if isinstance(r, dict) and r.get("url")]

    def add_repositories(self, urls: Sequence[str]) -> list[str]:
        """Register each of `urls` the workspace lacks (by `same_repository`), as `multica repo add` does: the
        workspace's whole list goes back with them added. The URLs added. Multica lets only a workspace owner or admin
        change it."""
        ws = self._get(f"/api/workspaces/{self.workspace['id']}") or {}
        have = [r for r in ws.get("repos") or [] if isinstance(r, dict) and r.get("url")]
        new: list[str] = []
        for url in urls:
            if not any(same_repository(url, h) for h in [*(r["url"] for r in have), *new]):
                new.append(str(url))
        if new:
            self._write("PATCH", f"/api/workspaces/{self.workspace['id']}",
                        {"repos": [*have, *({"url": u} for u in new)]}, "the workspace's repositories")
        return new

    def child_done_off(self) -> bool:
        """Turn off Multica's `child_done` wake for the workspace, so a sub-issue that closes (an ask its reply
        answered) runs no agent on its parent, a run whose output Multica would post itself (STK-5500). The rule's own
        write, as Multica 0.8.1 serves it: `PUT /api/system-wakeups/child_done` with `{"enabled": false}`
        (server/internal/handler/issue_system_wakeup.go:291) merges `system_wakeup_child_done: false` into the
        workspace's settings, every other key kept, and turns off each issue's rule nobody changed by hand
        (server/internal/service/issue_wakeup_system.go:776); a PATCH of the workspace's `settings` would replace the
        object and reach only rules made after it (issue_wakeup_system.go:132). True when it wrote; False when the
        workspace's rule is off already, with no write. Multica lets only a member who is the workspace's owner or
        admin change it: NotAllowed otherwise."""
        refuse(self, "agents")                  # a board-setup write, as `add_repositories` is
        if any(isinstance(r, dict) and r.get("rule") == "child_done" and r.get("enabled") is False
               for r in self._get("/api/system-wakeups") or []):
            return False
        self._write("PUT", "/api/system-wakeups/child_done", {"enabled": False}, "the workspace's child_done wake")
        return True

    def first_project(self, title: str, description: str) -> str | None:
        """Make the project `title` when the workspace has none, as `multica project create` does: its title, or None
        when the workspace has a project already. A request names its board project (selection.yml `filing`), and a new
        board has none to name (STK-5210)."""
        rows = self._get("/api/projects") or []
        rows = rows if isinstance(rows, list) else rows.get("projects") or []
        if any(isinstance(p, dict) and p.get("id") for p in rows):
            return None
        self._write("POST", "/api/projects", {"title": title, "description": description}, "a project")
        return title

    def runtimes(self) -> list[dict]:
        """The workspace's runtimes, as the daemons report them: id, name, status (online, offline), provider (claude,
        codex, ...), daemon (its id), version (the agent tool's, as "2.1.280 (Claude Code)") and multica (the daemon's
        multica command line, as "0.8.1"; "" when it does not say)."""
        rows = self._get("/api/runtimes") or []
        rows = rows if isinstance(rows, list) else rows.get("runtimes") or []
        return [{"id": r["id"], "name": r.get("custom_name") or r.get("name") or r["id"], "status": r.get("status"),
                 "provider": r.get("provider"), "daemon": r.get("daemon_id"),
                 "version": (r.get("metadata") or {}).get("version") or "",
                 "multica": str((r.get("metadata") or {}).get("cli_version") or "")}
                for r in rows if isinstance(r, dict) and r.get("id")]

    def _write(self, method: str, path: str, body: dict, what: str):
        """A write that the board may refuse this login: NotAllowed on HTTP 403, naming `what`."""
        try:
            return self.http.send(method, path, body, {"workspace_id": self.workspace["id"]})
        except HttpError as e:
            if e.status != 403:
                raise
            raise NotAllowed("multica", what) from e

    def create_agent(self, name: str, runtime_id: str, instructions: str = "", description: str = "",
                     model: str | None = None) -> str:
        """Make the agent `name` on the runtime `runtime_id`, which every member of the workspace may assign work to;
        its id. Its skills and servers are given after, as for any agent."""
        body = {"name": name, "runtime_id": runtime_id, "instructions": instructions, "description": description,
                "permission_mode": "public_to", "invocation_targets": [{"target_type": "workspace"}]}
        if model:
            body["model"] = model
        made = self._write("POST", "/api/agents", body, "the workspace's agents")
        aid = (made or {}).get("id") if isinstance(made, dict) else None
        if not aid:
            raise ValueError(f"multica: the board made the agent {name} but returned no id")
        self._actors = None                     # the new agent is an actor from now on
        return str(aid)

    def mcp_servers(self) -> list[dict]:
        """The workspace's MCP library: id, name and config (the server's entry, such as {command, args})."""
        rows = self._get(f"/api/workspaces/{self.workspace['id']}/mcp-servers") or []
        rows = rows if isinstance(rows, list) else rows.get("servers") or rows.get("mcp_servers") or []
        return [{"id": str(r["id"]), "name": str(r.get("name") or ""),
                 "config": r.get("config") if isinstance(r.get("config"), dict) else {}}
                for r in rows if isinstance(r, dict) and r.get("id")]

    def add_mcp_server(self, name: str, config: dict) -> str:
        """Add the server `name` with its entry `config` to the workspace's MCP library; its id. Multica lets only a
        workspace owner or admin add one."""
        made = self._write("POST", f"/api/workspaces/{self.workspace['id']}/mcp-servers",
                           {"name": name, "config": config}, "the workspace's MCP library")
        sid = (made or {}).get("id") if isinstance(made, dict) else None
        if not sid:
            found = [s["id"] for s in self.mcp_servers() if s["name"] == name]
            if not found:
                raise ValueError(f"multica: the board added the MCP server {name} but returned no id")
            sid = found[0]
        return str(sid)

    def agent_mcp_servers(self, agent_id: str) -> list[str]:
        """The ids of the library's servers agent `agent_id` has and uses (one turned off is left out)."""
        rows = self._get(f"/api/agents/{urllib.parse.quote(str(agent_id), safe='')}/mcp-servers") or []
        rows = rows if isinstance(rows, list) else rows.get("servers") or rows.get("mcp_servers") or []
        out = []
        for r in rows:
            if isinstance(r, dict) and r.get("enabled", True) is not False:
                sid = r.get("server_id") or (r.get("server") or {}).get("id") or r.get("id")
                if sid:
                    out.append(str(sid))
        return out

    def give_mcp_server(self, agent_id: str, server_id: str) -> None:
        """Give agent `agent_id` the library's server `server_id`; its next run starts it."""
        self._write("POST", f"/api/agents/{urllib.parse.quote(str(agent_id), safe='')}/mcp-servers",
                    {"server_id": server_id}, "this agent's MCP servers")

    def skills(self) -> list[dict]:
        """The workspace's skills: id, name, description and config (the board's own settings of each; a skill pushed
        from a repository carries `mandately` there, with its path and version)."""
        out = []
        for k in self._get("/api/skills") or []:
            if not isinstance(k, dict) or not k.get("id"):
                continue
            if "config" not in k:                       # the list may leave it out: read the one skill
                try:
                    k = {**k, **(self._get(f"/api/skills/{urllib.parse.quote(str(k['id']), safe='')}") or {})}
                except HttpError as e:
                    if e.status != 404:                 # gone since the list: it has no config
                        raise
            out.append({"id": k["id"], "name": str(k.get("name") or ""), "description": k.get("description") or "",
                        "config": k.get("config") if isinstance(k.get("config"), dict) else {}})
        return out

    def put_skill(self, name: str, description: str, content: str, files: Mapping[str, str], config: dict,
                  skill_id: str | None = None) -> str:
        """Make the workspace skill `name` (or update `skill_id`) hold `content` as its SKILL.md and exactly `files`
        ({path: text}) as its supporting files: a file it has that `files` does not name is deleted. Its id. Raises
        WritesOff until writes are on.

        The version in `config` (`mandately.version`) says the skill holds all of it, and `mand skills push` sends
        nothing to a skill that has its version: so the skill goes first without it, then its files, and the version
        last. A push stopped on the way leaves no version, and the next pass sends the skill again."""
        ws = {"workspace_id": self.workspace["id"]}
        body = {"name": name, "description": description, "content": content, "config": config}
        mark = config.get("mandately") if isinstance(config.get("mandately"), dict) else {}
        first = {**body, "config": {**config, "mandately": {k: v for k, v in mark.items() if k != "version"}}} \
            if "version" in mark else body
        if skill_id is None:
            made = self.http.send("POST", "/api/skills", first, ws)
            skill_id = (made or {}).get("id") if isinstance(made, dict) else None
            if not skill_id:
                raise ValueError(f"multica: the board made the skill {name} but returned no id")
            have = []
        else:
            self.http.send("PUT", f"/api/skills/{urllib.parse.quote(str(skill_id), safe='')}", first, ws,
                           idempotent=True)
            have = self._get(f"/api/skills/{urllib.parse.quote(str(skill_id), safe='')}/files",
                             {"include": "metadata"}) or []
            have = have.get("files") or [] if isinstance(have, dict) else have
        path = f"/api/skills/{urllib.parse.quote(str(skill_id), safe='')}/files"
        for p, text in sorted(files.items()):
            self.http.send("PUT", path, {"path": p, "content": text}, ws, idempotent=True)
        for f in have:
            if isinstance(f, dict) and f.get("id") and f.get("path") not in files:
                self.http.send("DELETE", f"{path}/{urllib.parse.quote(str(f['id']), safe='')}", {}, ws,
                               idempotent=True)
        if first is not body:
            self.http.send("PUT", f"/api/skills/{urllib.parse.quote(str(skill_id), safe='')}", body, ws,
                           idempotent=True)
        return str(skill_id)

    def _mention(self, actor_id: str) -> str:
        """Multica's mention for a member, which notifies them; an agent or an unknown id as plain text."""
        for (kind, uid), a in self._actor_map().items():
            if a.id == actor_id.lower() and kind == "member":
                return f"[@{a.name}](mention://member/{uid})"
        return f"@{actor_id}"

    # --- the stream (STK-4776) ------------------------------------------------------------------------------------
    stream_connect = staticmethod(websocket.connect)    # (url, headers, timeout) -> an open websocket; a test's own

    def stream(self, heard: Callable[[frozenset[str]], None],
               down: Callable[[str | None], None]) -> Callable[[], None]:
        """The workspace's live updates, in a thread of its own (the module docstring's "The board pushes its
        changes"): each frame of STREAMED is `heard` with the keys of the issues it names; a drop is `down` with why,
        and each open `down(None)`. Returns the function that closes it."""
        stop, held = threading.Event(), []

        def close() -> None:
            while held:
                try:
                    held.pop().close()
                except OSError:
                    pass

        def run() -> None:
            wait = STREAM_BACKOFF
            while not stop.is_set():
                try:
                    held.append(self._stream_open())
                    if stop.is_set():
                        break
                    down(None)
                    wait = STREAM_BACKOFF
                    while not stop.is_set():
                        keys = self._streamed(held[0].recv())
                        if keys is not None:
                            heard(keys)
                except Exception as e:  # noqa: BLE001 - said and opened again; the poll reads every change meanwhile
                    close()
                    if stop.is_set():
                        break
                    down(f"{type(e).__name__}: {e}" if str(e) else type(e).__name__)
                    stop.wait(wait)
                    wait = min(wait * 2, STREAM_MOST)
            close()

        def closing() -> None:
            stop.set()
            close()
        threading.Thread(target=run, name="mand-stream", daemon=True).start()
        return closing

    def _stream_open(self):
        """The websocket at `/ws`, signed in: Multica answers `auth_ack` to the token, or an error and closes."""
        query = urllib.parse.urlencode({"workspace_id": self.workspace["id"], "client_platform": "mandately"})
        ws = self.stream_connect("ws" + self.http.base.removeprefix("http") + "/ws?" + query,
                                 {"User-Agent": "mandately"}, STREAM_IDLE)
        try:
            token = self.http.headers["Authorization"].removeprefix("Bearer ")
            ws.send(json.dumps({"type": "auth", "payload": {"token": token}}))
            got = json.loads(ws.recv())
            if not isinstance(got, dict) or got.get("type") != "auth_ack":
                why = got.get("error") if isinstance(got, dict) else None
                raise NotConnected(f"multica: the stream did not take the sign-in ({why or 'no answer'})")
            ws.settimeout(STREAM_IDLE)
        except BaseException:
            ws.close()
            raise
        return ws

    def _streamed(self, text: str) -> frozenset[str] | None:
        """The keys of the issues the frame `text` names, when it is a change the watch reads (STREAMED); else None."""
        try:
            msg = json.loads(text)
        except ValueError:
            return None
        kind = msg.get("type") if isinstance(msg, dict) else None
        if not isinstance(kind, str) or not kind.startswith(STREAMED):
            return None
        payload = msg.get("payload")
        found = [d for d in ([payload, *payload.values()] if isinstance(payload, dict) else []) if isinstance(d, dict)]
        keys = {d["identifier"] for d in found if isinstance(d.get("identifier"), str) and d["identifier"]}
        for d in found:
            if isinstance(d.get("issue_id"), str) and d["issue_id"]:
                try:
                    keys.add(self._key_of(d["issue_id"]) or "")
                except (HttpError, TransportError):     # a signal all the same: the pass reads the change
                    pass
        return frozenset(keys - {""})

    # --- events --------------------------------------------------------------------------------------------------
    def events(self, since: datetime, until: datetime | None = None) -> Iterator[Event]:
        until = until or datetime.now(timezone.utc)
        self.truncated = []
        self._project_names = None              # the projects are read again each pass: an outcome list may change
        out: list[Event] = []
        changed: dict[str, str] = {}            # the board's id of each issue changed in the window -> its key
        for issue in self._changed_issues(since):
            out.extend(self._issue_events(issue, since, until))
            if issue.get("id"):
                changed[str(issue["id"])] = issue["identifier"]
        self._listed = {}
        touched: dict[str, list[dict]] = {}     # each issue with a run that started or ended in the window, and those
        for r in self._agent_runs(since):
            if not r.get("id"):
                continue
            self._listed.setdefault(str(r["id"]), r)
            if not any(since <= t < until for t in _run_times(r)):
                continue                        # nothing of it in the window: its issue is not read
            ref = self._run_ref(r, changed)
            if ref:
                touched.setdefault(ref, []).append(r)
        for ref in sorted(touched):
            out.extend(self._run_events(ref, self._whole(ref, touched[ref]), since, until))
        out.sort(key=lambda e: (e.at, e.id))
        return iter(out)

    def _whole(self, ref: str, listed: Sequence[dict]) -> list[dict]:
        """The runs `listed` (from their agents' lists) as the issue `ref` lists them: an agent's list says that a
        run started or ended and when, and leaves out its token usage, which the issue's list has (one request an
        issue, 2026-11-13: `usage` absent from every run of `/api/agents/<id>/tasks`, there on `/task-runs`). A run
        its issue does not list is taken as its agent's list gave it."""
        whole = {str(r.get("id")): r for r in self._issue_runs(ref)}
        return [whole.get(str(r["id"]), r) for r in listed]

    def run_ends(self, units: Collection[str]) -> list[Event]:
        """The `run.finished` of each run in `units` (`<issue>/runs/<run id>`, the runs a ledger holds with no end
        from this board) that the board shows ended, whenever it ended, oldest first: the same event `events` gives in
        the window of its end, so one a pass missed is recorded by the next (STK-3398). Found among the agents' runs the
        pass's `events` listed (asked first, it lists each agent's newest RUNS_READ), then read whole from its issue:
        one request for each issue with an end to give, none while every run asked for is still going. A run still
        going, and one no longer listed, gives nothing."""
        if self._listed is None:
            self._listed = {str(r["id"]): r for r in self._agent_runs(END) if r.get("id")}
        ended: dict[str, list[dict]] = {}
        for unit in dict.fromkeys(str(u) for u in units):
            ref, _, task = unit.partition("/runs/")
            r = self._listed.get(task) if ref else None
            if r is not None and r.get("completed_at") and str(r.get("status")) not in RUN_ACTIVE:
                ended.setdefault(ref, []).append(r)
        out: list[Event] = []
        for ref in sorted(ended):
            out.extend(e for e in self._run_events(ref, self._whole(ref, ended[ref]), EPOCH, END, held=True)
                       if e.kind == "run.finished")
        out.sort(key=lambda e: (e.at, e.id))
        return out

    def history(self, ref: str) -> list[Event]:
        """The one issue `ref` (WX-12, or the board's id for it), every event since it was filed; empty when the
        workspace has no such issue."""
        try:
            issue = self._get(f"/api/issues/{urllib.parse.quote(ref)}")
        except HttpError as e:
            if e.status == 404:
                return []
            raise
        if not issue or ref not in (issue.get("identifier"), issue.get("id")) or not issue.get("identifier"):
            return []
        ref = issue["identifier"]
        self.truncated = []
        out = self._issue_events(issue, EPOCH, END)
        out += self._run_events(ref, self._issue_runs(ref), EPOCH, END)
        return sorted(out, key=lambda e: (e.at, e.id))

    def issue(self, ref: str) -> Event | None:
        """The one issue `ref` (WX-12) as Multica holds it now: one `issue.edited` from the board itself at its last
        change (`updated_at`), carrying what every event of the issue carries (`_common`: its metadata, parent, start
        and due dates, first line, consent lines, ...), with `action: read`. Its id is its own for that change
        (`multica:<board id>@<updated_at>#read`), never one `events` gives, so the ledger records it once. None when
        the workspace has no such issue, or it is a person's step, whose events carry none of these. One request, and
        one for a parent not read yet. What the watch reads once for open work whose row lacks a mark because no event
        of it came since the connection began to send it (core.watch `_reads`, STK-3457)."""
        try:
            got = self._get(f"/api/issues/{urllib.parse.quote(ref)}")
        except HttpError as e:
            if e.status == 404:
                return None
            raise
        changed = (got or {}).get("updated_at") or (got or {}).get("created_at")
        if not got or got.get("identifier") != ref or not got.get("id") or not changed or self._is_step(got):
            return None
        return Event("board", "issue.edited", _ts(changed), ref, SYSTEM,
                     {**self._common(got), **self._held_by(got), "action": "read"},
                     id=f"multica:{got['id']}@{changed}#read")

    def _common(self, issue: dict) -> dict:
        """What every event of an issue carries, as the board holds it now (the module docstring's "Every board event
        also carries"): its title, project, labels, metadata, parent, when it was filed, its due and start dates, its
        stage and place on the board, and what its description and filer give."""
        common = {"title": issue.get("title", ""), "project": self._project_name(issue.get("project_id")),
                  "opened": issue.get("created_at"), "metadata": dict(issue.get("metadata") or {}),
                  "labels": [lb.get("name", lb) if isinstance(lb, dict) else lb for lb in issue.get("labels") or []],
                  "due_date": issue.get("due_date"), "start_date": issue.get("start_date"),
                  "headings": HEADS.findall(issue.get("description") or "")}
        impact = (issue.get("metadata") or {}).get("impact")
        if impact:
            common["impact"] = impact
        text = issue.get("description")
        common |= {k: v for k, v in (
            ("consent_block", consent_block(text)), ("brief_scope", consent.brief(text)),
            ("brief_paths", plans.paths_in(consent.outside(text))), ("first_line", first_line(text))) if v}
        for k in ("stage", "position"):         # its stage and its place on the board: a plan adopted keeps that order
            if issue.get(k) is not None:
                common[k] = issue[k]
        common["parent"] = self._parent(issue)      # None when it has none: a parent removed is gone (STK-3308)
        if issue.get("project_id") in self._blocks:     # its project's outcome list, for the checks (core.checks)
            common["outcomes_block"] = self._blocks[issue["project_id"]]
        if issue.get("creator_id"):             # who filed it, as people.yml names people and agents (no extra call)
            common["creator"] = self._actor(issue.get("creator_type"), issue.get("creator_id")).id
        return common

    def children(self, ref: str) -> list[dict]:
        """The sub-issues of issue `ref`, each as {key, title, metadata}; empty when the workspace has no such issue.
        What `mand brief` reads to find an issue's ask sub-issues where the watch's ledger is not at hand (core.brief
        `read`). Multica answers a list, or the sub-issues grouped by stage (`stages`, each with its `issues`, and
        `unstaged`), as `multica issue children` prints them."""
        try:
            got = self._get(f"/api/issues/{urllib.parse.quote(ref)}/children")
        except HttpError as e:
            if e.status == 404:
                return []
            raise
        if isinstance(got, dict):
            got = [*(i for s in got.get("stages") or [] for i in (s.get("issues") or [])),
                   *(got.get("unstaged") or []), *(got.get("issues") or [])]
        return [{"key": i["identifier"], "title": i.get("title") or "", "metadata": dict(i.get("metadata") or {})}
                for i in got or [] if isinstance(i, dict) and i.get("identifier")]

    def current_run(self, ref: str | None, env: Mapping[str, str]) -> Actor | None:
        """The agent whose run this is, when Multica's daemon started it: its task id (`MULTICA_TASK_ID`) among the
        issue's runs. A task id this issue does not list is still an agent's run, of an agent not known here."""
        task = env.get(TASK_ENV)
        if not task:
            return None
        if ref:
            try:
                runs = self._get(f"/api/issues/{urllib.parse.quote(ref)}/task-runs") or []
            except HttpError as e:
                if e.status != 404:
                    raise
                runs = []
            for r in runs:
                if r.get("id") == task:
                    return self._actor("agent", r.get("agent_id"))
        return Actor(f"multica-task:{task}", "an agent run", "agent")

    def task(self, ref: str, task_id: str) -> dict | None:
        """The one run `task_id` among the runs of issue `ref` (WX-12, or the board's id for it), as its run events
        carry it: job_id, agent, trigger (what woke it: comment, assignment, ...), trigger_comment and delivered. None
        when the issue does not list it."""
        try:
            runs = self._get(f"/api/issues/{urllib.parse.quote(ref)}/task-runs") or []
        except HttpError as e:
            if e.status == 404:
                return None
            raise
        r = next((r for r in runs if r.get("id") == task_id), None)
        return self._run_data(ref, r, self._actor("agent", r.get("agent_id"))) if r else None

    def run_issue(self, agent: str, end: str) -> str | None:
        """The key of the issue whose run's id ends in `end`, among the newest runs of the agent whose name reads as
        `agent` in a branch (Builder: builder), or of every agent when no name reads so; None when none does."""
        end = end.lower()
        if end not in self._run_issues:
            agents = [a for a in self._get("/api/agents") or [] if not a.get("archived_at")]
            named = [a for a in agents if _slug(a.get("name")) == agent.lower()] or agents
            for a in named:
                got = self._get(f"/api/agents/{urllib.parse.quote(str(a['id']), safe='')}/tasks",
                                {"limit": RUN_PAGE}) or []
                runs = got if isinstance(got, list) else got.get("tasks") or got.get("runs") or []
                run = next((r for r in runs if str(r.get("id") or "").lower().endswith(end) and r.get("issue_id")),
                           None)
                if run is not None:
                    issue = self._get(f"/api/issues/{urllib.parse.quote(str(run['issue_id']), safe='')}") or {}
                    if issue.get("identifier"):
                        self._run_issues[end] = issue["identifier"]
                    break
        return self._run_issues.get(end)

    def estimate(self, since: datetime, until: datetime) -> dict:
        """What reading [since, until) will take: the issues changed in it (the same listing the read pages
        through) and the calls that means (a timeline an issue, and the list of agents with at least a page of runs
        an agent), at this server's pace, measured on the listing itself."""
        started, calls0 = time.monotonic(), self.http.calls
        changed = list(self._changed_issues(since))
        pages = self.http.calls - calls0
        per_call = (time.monotonic() - started) / pages if pages else 0.2
        parents = {i["parent_issue_id"] for i in changed if i.get("parent_issue_id")} - set(self._parents)
        agents = sum(1 for kind, _ in self._actor_map() if kind == "agent")
        calls = pages + len(changed) + 1 + agents + len(parents)  # and one read for each parent's key
        return {"issues": len(changed), "calls": calls, "minutes": max(1, round(calls * per_call / 60))}

    def usage(self) -> dict:
        return {"calls": self.http.calls}

    def _changed_issues(self, since: datetime) -> Iterator[dict]:
        params = {"limit": PAGE, "sort": "updated_at", "direction": "desc"}
        pid = self._project()
        if pid:
            params["project_id"] = pid
        offset = 0
        while True:
            page = (self._get("/api/issues", {**params, "offset": offset}) or {}).get("issues") or []
            for issue in page:
                if _ts(issue["updated_at"]) < since:
                    return
                yield issue
            if len(page) < PAGE:
                return
            offset += len(page)

    def _issue_events(self, issue: dict, since: datetime, until: datetime) -> list[Event]:
        ref = issue["identifier"]
        entries, headers = self.http.request(self.http.url(f"/api/issues/{ref}/timeline",
                                                           {"workspace_id": self.workspace["id"]}))
        if headers.get("x-timeline-truncated"):
            self.truncated.append(ref)
        entries = sorted(entries or [], key=lambda e: (e["created_at"], e.get("id", "")))
        first_status = next((e["details"].get("from") for e in entries if e.get("action") == "status_changed"
                             and (e.get("details") or {}).get("from")), issue.get("status"))
        if self._is_step(issue):
            return self._step_events(issue, entries, since, until)
        common = self._common(issue)
        # the description's last change, by anyone (core.brief `dated`): entries are oldest first, so the last one stays
        common.update({"described": e["created_at"] for e in entries if e.get("action") == DESCRIBED})
        out = []
        for e in entries:
            at = _ts(e["created_at"])
            if not since <= at < until:
                continue
            kind, data = self._kind(e, first_status)
            if kind == "issue.created":             # the brief as filed, for the plan's environment (core.environment)
                data["description"] = issue.get("description") or ""
                data.update(self._filed_with(issue, entries))
            if kind:
                out.append(Event("board", kind, at, ref, self._actor(e.get("actor_type"), e.get("actor_id")),
                                 {**common, **data}, id=f"multica:{e['id']}"))
        changed = _ts(issue["updated_at"]) if issue.get("updated_at") else None
        dup = self._duplicate(issue, entries, since, until, changed, common)
        if dup is not None:
            out.append(dup)
        if not out and changed is not None and since <= changed < until:
            # changed in the window and nothing in its timeline: a metadata set, which Multica records only in
            # `updated_at` (STK-3042 B57). One event carries the metadata as the board keeps it; an entry in the
            # window would carry it already. Multica does not say who set it, so it comes from the board itself.
            out.append(Event("board", "issue.edited", changed, ref, SYSTEM,
                             {**common, **self._held_by(issue), "action": "metadata_updated"},
                             id=f"multica:{issue['id']}@{issue['updated_at']}"))
        return out

    def _filed_with(self, issue: dict, entries: list[dict]) -> dict:
        """Who the issue was filed assigned to, as `issue.assigned` names them; {} when nobody. Multica records an
        assignment made at filing in no timeline entry (STK-2024, filed into its squad's hands, had none), so the first
        change's `from` says it, else the issue's own assignee. The control plane read the board's assignee itself
        (cp/steps/dispatch.py:678)."""
        first = next((e.get("details") or {} for e in entries if e.get("action") == "assignee_changed"), None)
        kind, who = (first.get("from_type"), first.get("from_id")) if first is not None else \
            (issue.get("assignee_type"), issue.get("assignee_id"))
        if kind not in ASSIGNEE_TYPES or not who:
            return {}
        return {"assignee": self._squad(who) if kind == "squad" else self._actor(kind, who).id,
                "assignee_type": ASSIGNEE_TYPES[kind]}

    def _held_by(self, issue: dict) -> dict:
        """Who holds the issue on the board now, as `issue.assigned` names them: None for both when nobody does, for the
        events dated at its last change. Multica records no timeline entry when an issue is unassigned through its API
        (STK-151's owner, 2026-11-19), so the ledger read it as still assigned to the owner (STK-4118). The control
        plane read the assignee from the board's own issue on every pass (cp/steps/needs_you.py:369)."""
        kind, who = issue.get("assignee_type"), issue.get("assignee_id")
        if kind not in ASSIGNEE_TYPES or not who:
            return {"assignee": None, "assignee_type": None}
        return {"assignee": self._squad(who) if kind == "squad" else self._actor(kind, who).id,
                "assignee_type": ASSIGNEE_TYPES[kind]}

    def _duplicate(self, issue: dict, entries: list[dict], since: datetime, until: datetime,
                   changed: datetime | None, common: dict) -> Event | None:
        """The close Multica makes when an issue is marked a duplicate: its status moves to cancelled, and the
        timeline says `duplicate_marked`, never `status_changed`. One `issue.status` event for the newest such entry,
        while the issue is still in a cancelled status and no status change came after it, by whoever marked it, with
        the issue it duplicates (`duplicate_of`). At the entry's own time when that is in the window; else, when the
        issue changed in the window, at that change: an entry read late, which an earlier reader dropped. Its id is
        the entry's, so it is recorded once however often it is read. Until STK-3449 the entry was read as an edit or
        not at all, and the ledger kept the issue open: 8 open rows on 2026-11-13 were cancelled on the board, each
        marked a duplicate (STK-2161, STK-2162, STK-2261, STK-3184, STK-806 under closed parents, where nothing gave
        them out; the control plane read the board's own status, its cp/intake.py:2097)."""
        if self._category(issue.get("status")) != "cancelled":
            return None
        status = [e for e in entries if e.get("action") in ("status_changed", DUPLICATE)]
        if not status or status[-1].get("action") != DUPLICATE:
            return None
        e = status[-1]
        at = _ts(e["created_at"])
        if not since <= at < until:
            at = changed if changed is not None and since <= changed < until else None
        if at is None:
            return None
        was = next((x["details"].get("to") for x in reversed(status[:-1]) if (x.get("details") or {}).get("to")), None)
        of = (e.get("details") or {}).get("original_identifier")
        return Event("board", "issue.status", at, issue["identifier"],
                     self._actor(e.get("actor_type"), e.get("actor_id")),
                     {**common, "from": was, "to": issue["status"], **({"duplicate_of": of} if of else {})},
                     id=f"multica:{e['id']}")

    # --- a person's steps ------------------------------------------------------------------------------------------
    def _is_step(self, issue: dict) -> bool:
        md = issue.get("metadata") or {}
        return all(str(md.get(k)) == v for k, v in self.step_mark.items())

    def _category(self, status: str | None) -> str:
        if self._categories is None:
            self._categories = {s["key"]: s["category"] for s in self.statuses()}
        return self._categories.get(str(status), str(status))

    def _parent(self, issue: dict) -> str | None:
        pid = issue.get("parent_issue_id")
        if not pid:
            return None
        if pid not in self._parents:
            try:
                self._parents[pid] = (self._get(f"/api/issues/{urllib.parse.quote(str(pid))}") or {}).get("identifier")
            except HttpError as e:
                if e.status != 404:
                    raise
                self._parents[pid] = None
        return self._parents[pid]

    def _assignee(self, issue: dict) -> Actor | None:
        kind, who = issue.get("assignee_type"), issue.get("assignee_id")
        return self._actor(kind, who) if kind in ("member", "agent") and who else None

    def _step_person(self, issue: dict) -> str | None:
        """Whose step it is: its `step_person` metadata, else (a step filed before STK-3435) its assignee."""
        named = str((issue.get("metadata") or {}).get(STEP_PERSON) or "").strip().lower()
        who = self._assignee(issue)
        return named or (who.id if who else None)

    def _step_fields(self, issue: dict) -> dict:
        step = core_steps.parse(section(issue.get("description"), STEP_HEADING))
        blocks = str((issue.get("metadata") or {}).get(STEP_BLOCKS) or "").strip()
        return {"step_id": issue["identifier"], "request": self._parent(issue), "person": self._step_person(issue),
                "title": issue.get("title", ""), "what": step.what if step else issue.get("title", ""),
                "command": step.command if step else None, "expected": step.expected if step else None,
                **({"returns": step.returns} if step and step.returns else {}),
                **({"action": step.action} if step and step.action else {}),
                "reply": step.reply if step else "done", **({"blocks": blocks} if blocks else {}),
                "metadata": dict(issue.get("metadata") or {})}

    def _step_events(self, issue: dict, entries: list[dict], since: datetime, until: datetime) -> list[Event]:
        """A step's timeline: its filing, then what closed it (its person's reply, or a done or cancelled status), and
        its person as it is now when it changed with no entry in the window (`step.person`). An
        entry `duplicate_marked` is the cancel Multica makes of an issue marked a duplicate (`_duplicate`), so it closes
        a step as cancelled too: until STK-3407 a step marked a duplicate stayed open on the ledger, and on its person's
        Inbox, for a week after the board cancelled it."""
        ref, base = issue["identifier"], self._step_fields(issue)
        out = []
        for e in entries:
            at = _ts(e["created_at"])
            if not since <= at < until:
                continue
            actor = self._actor(e.get("actor_type"), e.get("actor_id"))
            result = None
            text = e.get("content") or ""
            if e.get("action") == "created":
                out.append(Event("board", "step.opened", at, ref, actor, {**base, "filed_by": actor.id},
                                 id=f"multica:{e['id']}"))
                continue
            if e.get("type") == "comment" and base["person"] and actor.id == base["person"]:
                result = core_steps.closes(base["reply"], text)    # its first word through the markup
                if result == "ok" and core_steps.lacks(base["expected"], text, base["command"]):
                    out.append(Event("board", core_steps.UNMATCHED, at, ref, actor,
                                     {"step_id": ref, "request": base["request"], "reply": base["reply"],
                                      "expected": base["expected"]}, id=f"multica:{e['id']}"))
                    continue
            elif e.get("action") == "status_changed":
                category = self._category((e.get("details") or {}).get("to"))
                result = {"done": "ok", "cancelled": "cancelled"}.get(category)
            elif e.get("action") == DUPLICATE:
                result = "cancelled"
            if result:
                out.append(Event("board", "step.closed", at, ref, actor,
                                 {"step_id": ref, "request": base["request"], "result": result},
                                 id=f"multica:{e['id']}"))
        changed = _ts(issue["updated_at"]) if issue.get("updated_at") else None
        if not out and base["person"] and changed is not None and since <= changed < until:
            # a metadata set, such as a step handed to another person, leaves no entry (`issue.edited` above): the step
            # takes the person it names now, so their Inbox shows it and no longer the one it was filed for (STK-5344)
            out.append(Event("board", core_steps.PERSON, changed, ref, SYSTEM,
                             base, id=f"multica:{issue['id']}@{issue['updated_at']}"))
        return out

    def tagged(self, mark: Mapping[str, str]) -> list[str]:
        """The keys of the open issues whose metadata holds every pair in `mark`, oldest first: how the control issue
        is found again by its tag (core.control). Done and cancelled issues are left out."""
        found, offset = [], 0
        for _ in range(OPEN_PAGES):
            page = (self._get("/api/issues", {"limit": PAGE, "offset": offset, "sort": "created_at",
                                              "direction": "asc", "metadata": json.dumps(dict(mark))})
                    or {}).get("issues") or []
            for issue in page:
                md = issue.get("metadata") or {}
                if all(str(md.get(k)) == v for k, v in mark.items()) and issue.get("identifier") \
                        and self._category(issue.get("status")) not in ("done", "cancelled"):
                    found.append(issue["identifier"])
            if len(page) < PAGE:
                break
            offset += len(page)
        return found

    def open_steps(self, person: str, closed: Collection[str] = ()) -> list[dict]:
        """The open steps of `person` (an actor id this board emits; `_step_person`), newest change first: each one's
        fields, who filed it and when, who last changed its description and when (None if nobody has), and each change
        to it, oldest first (`edits`: by and at). A step
        its person already answered (the reply word or `failed`) is closed, whatever the board's status says, and so
        is each key in `closed`: the steps the ledger closed, such as one answered on the stack's page (STK-3110)."""
        closed = {str(k).upper() for k in closed}
        out, offset = [], 0
        for _ in range(OPEN_PAGES):
            page = (self._get("/api/issues", {"limit": PAGE, "offset": offset, "sort": "updated_at",
                                              "direction": "desc", "metadata": json.dumps(self.step_mark)})
                    or {}).get("issues") or []
            for issue in page:
                if (not self._is_step(issue) or self._step_person(issue) != str(person).lower()
                        or issue["identifier"].upper() in closed
                        or self._category(issue.get("status")) in ("done", "cancelled")):
                    continue
                entries = self.http.get(self.http.url(f"/api/issues/{issue['identifier']}/timeline",
                                                      {"workspace_id": self.workspace["id"]})) or []
                # its person's reply closes it on the ledger while the issue stays open: the runner offered it
                # again on every run (STK-2756), so a step is open here only as the ledger reads it
                if any(e.kind == "step.closed" for e in self._step_events(issue, entries, EPOCH, END)):
                    continue
                filed = next((e for e in entries if e.get("action") == "created"), None)
                edits = [e for e in entries if e.get("action") == "description_updated"]
                actor = lambda e: self._actor(e.get("actor_type"), e.get("actor_id")).id   # noqa: E731
                out.append({**self._step_fields(issue), "ref": issue["identifier"],
                            "filed_by": actor(filed) if filed else None,
                            "filed_at": filed["created_at"] if filed else issue.get("created_at"),
                            "edited_by": actor(edits[-1]) if edits else None,
                            "edited_at": edits[-1]["created_at"] if edits else None,
                            "edits": [{"by": actor(e), "at": e.get("created_at")} for e in edits]})
            if len(page) < PAGE:
                break
            offset += len(page)
        return out

    def runs_since(self, ref: str, since: datetime, ended: bool = False) -> list:
        """The agents (actor ids) with a run on issue `ref` that is queued or running now, or started at or after
        `since`: whether an assignment or a mention started a run, read live (core.starts), since a queued run gives
        no event until it starts. With `ended`, each such run, and each that ended at or after `since`, as a dict: id,
        agent, state (`live`, else its RUN_OUTCOMES word, `failed` for one it does not name), started and ended (ISO
        8601, or None): what ran on a tree since its hold (core.reactions `restore`). [] for an issue the board lacks."""
        try:
            runs = self._get(f"/api/issues/{urllib.parse.quote(str(ref), safe='')}/task-runs") or []
        except HttpError as e:
            if e.status == 404:
                return []
            raise
        out: list = []
        for r in runs:
            if not isinstance(r, dict) or not r.get("agent_id"):
                continue
            begun, done = r.get("started_at"), r.get("completed_at")
            live = not done and str(r.get("status")) not in RUN_OUTCOMES
            if not (live or (begun and _ts(begun) >= since) or (ended and done and _ts(done) >= since)):
                continue
            agent = self._actor("agent", r["agent_id"]).id
            out.append({"id": str(r.get("id") or ""), "agent": agent, "started": begun, "ended": done,
                        "state": "live" if live else RUN_OUTCOMES.get(str(r.get("status")), "failed")}
                       if ended else agent)
        return out if ended else list(dict.fromkeys(out))

    def _issue_runs(self, ref: str) -> list[dict]:
        """The runs of the one issue `ref`, as Multica lists them; none for an issue the board lacks."""
        try:
            runs = self._get(f"/api/issues/{urllib.parse.quote(ref)}/task-runs") or []
        except HttpError as e:
            if e.status == 404:
                return []
            raise
        return [r for r in runs if isinstance(r, dict)]

    def _agent_runs(self, since: datetime) -> Iterator[dict]:
        """Every agent's runs, newest first, RUNS_READ a page, back to the first page whose oldest run was made
        before `since` (the module docstring's "Runs are read from the agents"). An agent archived before `since` ran
        nothing in the window and is not read; one removed since the list was read has none."""
        ws = self.workspace["id"]
        for ag in self._get("/api/agents") or []:
            if not isinstance(ag, dict) or not ag.get("id") or \
                    (ag.get("archived_at") and _ts(ag["archived_at"]) < since):
                continue
            path, before = f"/api/agents/{urllib.parse.quote(str(ag['id']), safe='')}/tasks", None
            while True:
                params = {"limit": RUNS_READ, "workspace_id": ws, **({"before": before} if before else {})}
                try:
                    got, headers = self.http.request(self.http.url(path, params))
                except HttpError as e:
                    if e.status == 404:
                        break
                    raise
                rows = got if isinstance(got, list) else (got or {}).get("tasks") or (got or {}).get("runs") or []
                rows = [r for r in rows if isinstance(r, dict)]
                yield from rows
                made = [_ts(r["created_at"]) for r in rows if r.get("created_at")]
                before = headers.get(RUN_CURSOR)
                if not before or len(rows) < RUNS_READ or not made or min(made) < since:
                    break

    def _run_ref(self, r: dict, changed: Mapping[str, str]) -> str | None:
        """The key of the issue the run `r` is on: from the issues changed in this pass, else read once and kept (an
        issue's key never changes). None for a run on no issue, on an issue this token cannot read, or on one outside
        the connection's project."""
        issue_id = str(r.get("issue_id") or "")
        if not issue_id:
            return None
        if issue_id in changed:
            return changed[issue_id]
        if issue_id not in self._run_refs:
            try:
                found = self._get(f"/api/issues/{urllib.parse.quote(issue_id, safe='')}") or {}
            except HttpError as e:
                if e.status not in (403, 404):
                    raise
                found = {}
            pid = self._project()
            ours = not pid or found.get("project_id") == pid
            self._run_refs[issue_id] = (str(found.get("identifier") or "") or None) if ours else None
        return self._run_refs[issue_id]

    def _run_events(self, ref: str, runs: Sequence[dict], since: datetime, until: datetime,
                    held: bool = False) -> list[Event]:
        """`runs` of the issue `ref`, as Multica's daemon reports them: run.started, and run.finished with the
        outcome, the minutes and the token usage per model, each when it falls in [since, until). A run's unit is
        `<issue>/runs/<task id>`. A run no daemon has started is run.queued while the board holds it so; once it ended
        without starting, its run.finished is given only with `held` (a ledger holds its row, `run_ends`), so a run
        the board made and cancelled before any pass read it leaves nothing."""
        out = []
        for r in runs:
            task, begun, made = r.get("id"), r.get("started_at"), r.get("created_at")
            done, status = r.get("completed_at"), str(r.get("status"))
            ended = bool(done) and status not in RUN_ACTIVE
            if not task or not (begun or made) or (not begun and ended and not held):
                continue
            agent = self._actor("agent", r.get("agent_id"))
            unit, at = f"{ref}/runs/{task}", _ts(begun or made)
            data = self._run_data(ref, r, agent)
            word = "started" if begun else "queued"
            if since <= at < until and (begun or not ended):
                out.append(Event("board", f"run.{word}", at, unit, agent, data, id=f"multica:run:{task}:{word}"))
            if not ended:
                continue
            end, outcome = _ts(done), RUN_OUTCOMES.get(status, "failed")
            if since <= end < until:
                ran = round((end - at).total_seconds() / 60, 1) if begun else 0.0
                fin = {**data, "outcome": outcome, "minutes": ran,
                       "usage": [{k: u.get(k) for k in USAGE} for u in r.get("usage") or []]}
                if r.get("error"):
                    fin["error"] = str(r["error"])[:200]
                if r.get("failure_reason"):                 # the daemon's word for it: agent_error.provider_auth_...
                    fin["reason"] = str(r["failure_reason"])[:80]
                out.append(Event("board", "run.finished", end, unit, agent, fin, id=f"multica:run:{task}:finished"))
        return out

    @staticmethod
    def _run_data(ref: str, r: dict, agent: Actor) -> dict:
        """A run's data on its events: who ran it for which issue, what woke it, and the comments it was given, each
        named by its comment event's id (`multica:<comment id>`), so the ledger joins a run to the word that woke it."""
        data = {"job_id": r.get("id"), "request": ref, "agent": agent.id, "runner": "multica", "trigger": r.get("kind"),
                "attempt": r.get("attempt")}
        if r.get("trigger_comment_id"):
            data["trigger_comment"] = f"multica:{r['trigger_comment_id']}"
        if r.get("delivered_comment_ids") is not None:
            data["delivered"] = [f"multica:{c}" for c in r["delivered_comment_ids"]]
        return data

    def _kind(self, e: dict, first_status: str | None) -> tuple[str | None, dict]:
        if e.get("type") == "comment":
            edited = (e.get("revision") or 1) > 1 or bool(e.get("updated_at") and e["updated_at"] != e["created_at"])
            data = {"text": e.get("content") or "", "edited": edited}
            if e.get("parent_id"):              # a reply in a comment's thread: that comment's event id (core.asks),
                data["reply_to"] = f"multica:{e['parent_id']}"    # and the board's own id of it
                data["reply_to_comment"] = str(e["parent_id"])
            agents = [self._actor("agent", a) for a in dict.fromkeys(MENTION.findall(data["text"]))]
            if agents:                          # the agents it mentions, whose runs it should start (core.starts)
                data["mentions"] = [{"id": a.id, "name": a.name} for a in agents]
            return "issue.comment", data
        action, d = e.get("action"), e.get("details") or {}
        if action == "created":
            return "issue.created", {"status": first_status}
        if action == "status_changed":
            return "issue.status", {"from": d.get("from"), "to": d.get("to")}
        if action == "assignee_changed":
            to_type = d.get("to_type")
            who = self._actor(to_type, d.get("to_id")).id if d.get("to_id") else None
            if to_type == "squad" and d.get("to_id"):
                who = self._squad(d["to_id"])
            return "issue.assigned", {"assignee": who, "assignee_type": ASSIGNEE_TYPES.get(to_type) if who else None}
        if action == DUPLICATE:
            return None, {}                     # the close it makes is one event of its own (`_duplicate`)
        if e.get("actor_type") == "member":
            return "issue.edited", {"action": action}
        return None, {}

    # --- who -----------------------------------------------------------------------------------------------------
    def _actor_map(self) -> dict[tuple[str, str], Actor]:
        if self._actors is None:
            m: dict[tuple[str, str], Actor] = {}
            for mem in self._get(f"/api/workspaces/{self.workspace['id']}/members") or []:
                aid = (mem.get("email") or "").lower() or f"multica-member:{mem['user_id']}"     # never a display name
                m[("member", mem["user_id"])] = Actor(aid, mem.get("name") or aid, "person")
            for ag in self._get("/api/agents") or []:              # an agent by its id: anyone may name an agent
                m[("agent", ag["id"])] = Actor(f"multica-agent:{ag['id']}", ag.get("name") or ag["id"], "agent")
            self._actors = m
        return self._actors

    def _actor(self, actor_type: str | None, actor_id: str | None) -> Actor:
        if actor_type not in ("member", "agent") or not actor_id:
            return SYSTEM
        key = (actor_type, actor_id)
        known = self._actor_map().get(key)
        if known is None and key not in self._unknown:
            # An agent made, or a member who joined, since the map was read: a week-long watch reads it again, once
            # for each id it lacks (STK-2697: a Planner made after the watch connected was not the Planner, so its
            # plan counted for nothing)
            self._unknown.add(key)
            self._actors = None
            known = self._actor_map().get(key)
        if known:
            return known
        # someone who has left the workspace, or an archived agent: their id stays, marked by its source
        return Actor(f"multica-{actor_type}:{actor_id}", actor_id, "person" if actor_type == "member" else "agent")

    def _squad(self, squad_id: str) -> str:
        if self._squads is None:
            try:
                rows = self._get("/api/squads") or []
                self._squads = {s["id"]: s.get("name") or s["id"] for s in rows if isinstance(s, dict)}
            except RuntimeError:
                self._squads = {}
        return self._squads.get(squad_id, f"multica-squad:{squad_id}")

    def _project_name(self, project_id: str | None) -> str | None:
        """A project's name, read once a pass (`events`) with its `## Outcomes` block; its id when the board does not
        say."""
        if not project_id:
            return None
        if self._project_names is None:
            try:
                rows = self._get("/api/projects") or []
            except RuntimeError:
                rows = []
            rows = rows if isinstance(rows, list) else rows.get("projects") or []
            self._project_names = {p["id"]: p.get("title") or p.get("name") or p["id"] for p in rows
                                   if isinstance(p, dict) and p.get("id")}
            self._blocks = {p["id"]: outcomes_block(p.get("description")) for p in rows
                            if isinstance(p, dict) and p.get("id")}
        return self._project_names.get(project_id, project_id)

    def _project(self) -> str | None:
        if not self.project_ref:
            return None
        if self._project_id is None:
            self._project_id = self._project_id_of(self.project_ref)
        return self._project_id

    def _project_id_of(self, ref: str) -> str:
        """A project's id, from its id or its name."""
        if UUID.match(ref):
            return ref
        rows = self._get("/api/projects") or []
        rows = rows if isinstance(rows, list) else rows.get("projects") or []
        hit = [p for p in rows if ref.lower() in (str(p.get("title", "")).lower(), str(p.get("name", "")).lower())]
        if not hit:
            raise NotConnected(f"multica: no project named {ref!r} in this workspace")
        return hit[0]["id"]
