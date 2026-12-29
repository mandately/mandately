# SPDX-License-Identifier: Apache-2.0
"""The contracts an adapter fulfils. The core depends on these, never on a vendor.

Day one (watch-only) needs reading: `events`, `people` and, for the merge check, `open_changes`. Writing (an ask as
a comment, a merge check as a commit status, an incident's issue) is for the rules-on week. A connection writes only when its section of
connections.yml says `writes: true`; until then every write raises `WritesOff`, so a watch-only week cannot change
anything on the team's board or repositories. A connection that cannot write at all raises NotImplementedError.

A board is one contract (`Board`): what every board does, what it declares with a default, and the capabilities it
offers whole (`CAPABILITIES`: issues, projects, runs, inbox, agents, stream), named in its `capabilities`. A caller
asks `offers(board, name)` before it calls a capability's method; `conformance.check_board` holds the board to each one
it declares (STK-3621).

A forge is one contract the same way (`Forge`): what every forge does, what it declares with a default, and the
capabilities it offers whole (`FORGE_CAPABILITIES`: propose, land, merge, deploy and the rest), named in its
`capabilities`. A caller asks the same `offers(forge, name)`; a board's names and a forge's differ, so one function
reads both, and `conformance.check_forge` holds a forge to each one it declares (STK-3707).

A scheduler runs the schedule (`core.schedule`): the ledger-backed queue by default (`core.queue`), Hatchet
(`hatchet.py`) for a team that runs it.

An alerts source (`Alerts`) only reads: the alerts firing now, and those that fired and cleared between two passes.
Three ship: Grafana's alert rules (`grafana.py`), Sentry's issues (`sentry.py`) and uptime probes (`probe.py`). The core
turns each into an incident (core.incidents).

A cloud starts and deletes the test boxes the Minter checks a change on (`core.minter`). It writes only with `writes:
true` in the `cloud:` section of connections.yml, like the others. A cloud account's machines (`Machines`: make, list,
delete, each machine with its cost tag and its `until`) become a cloud through `machines.MachineCloud`, which reaches
each one over SSH: Hetzner, AWS and Azure ship that way (STK-3010).

An approvals source (`Approvals`) puts one tool call an agent wants to make before a person and reads their answer, in
HumanLayer's shape (its `FunctionCall`: run_id, call_id, spec.fn, spec.kwargs; its `FunctionCallStatus`: requested_at,
responded_at, approved, comment, reject_option_name). Two rules come from Microsoft's Agent Governance Toolkit (its
ADR 0030): an answer is bound to the exact call by its digest, and no answer is never a yes (docs/interoperate.md).

A team chat (`Notify`) takes one notice at a time, for a person who must act now: Slack (`slack.py`) and Google Chat
(`googlechat.py`) ship, each through its incoming webhook. What is pushed, and when, is the core's (core.notify).
"""
from __future__ import annotations

import functools
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from types import MappingProxyType
from typing import BinaryIO, Callable, Collection, Iterable, Mapping, Protocol, Sequence, runtime_checkable

from mandately.core.events import Actor, Event
from mandately.core.queue import Run
from mandately.core.schedule import Job


class WritesOff(RuntimeError):
    """A write asked of a connection that a person has not turned writes on for: its section of connections.yml
    lacks `writes: true`."""

    def __init__(self, connection: str, section: str) -> None:
        super().__init__(f"{connection}: writes are off. To turn them on for the rules-on week, set `writes: true` "
                         f"under `{section}` in .mandately/connections.yml")


def refusal(connection, section: str) -> WritesOff | None:
    """The one refusal (STK-3622): the WritesOff a write asked of `connection` meets while its section of
    connections.yml lacks `writes: true` (`writes` is not True, a connection without it included), else None. Every
    write of every adapter goes through it (`refuse`): a board's by `Board` itself, each other connection's by a call at
    the top of the write. What the watch's pass may write is the core's question (core.writing), asked before any write;
    this is what still refuses a direct call."""
    return None if getattr(connection, "writes", False) is True else WritesOff(connection.name, section)


def refuse(connection, section: str) -> None:
    """Raise the one refusal (`refusal`) before a write reads or writes anything."""
    off = refusal(connection, section)
    if off is not None:
        raise off


class Refused(RuntimeError):
    """A merge the forge would not make, with its own reason (`why`): a conflict, a branch behind its base, a check
    that is not green. Nothing was merged. What a person or the Integrator agent must resolve, never a failed call.
    A deploy refused before any write (`what` "deployed"): its branch is at a commit nobody judged yet. `rule`: the
    forge named a rule of the branch as why (a required review or check, a ruleset), which core.integrator records as
    the reason `rule`, else `refused`. `expected`: of those, a required check that has not reported at the head, which
    core.integrator records as `behind` when the forge reads the change as behind its base, else `pending`."""

    def __init__(self, connection: str, ref: str, why: str, what: str = "merged", rule: bool = False,
                 expected: bool = False) -> None:
        self.why, self.rule, self.expected = why, rule, expected
        super().__init__(f"{connection}: {ref} was not {what}: {why}")


class Conflict(ValueError):
    """A change that does not merge onto its base branch (`merged_tree`): `files` changed on both sides. A ValueError,
    so a reader that only knows the change could not be merged reads it as before; core.minter reads the files, and
    the Integrator's recovery job names them (STK-5233)."""

    def __init__(self, why: str, files: Sequence[str] = ()) -> None:
        super().__init__(why)
        self.files = list(files)


RUN_GOING = "going"     # NotStarted's kind: a re-run turned away because the run is still going


class NotStarted(RuntimeError):
    """A deploy the forge did not start, for certain: a read before its write failed, or the forge turned the write
    away with an answer (a 4xx). Safe to ask again. Any other failure of a deploy's write (no answer, a 5xx) may have
    started it, so it is never asked again. `kind`: RUN_GOING for a re-run turned away because its run is still going,
    which the caller waits out and asks again once the run has ended (nothing counted, nobody asked); "" for any other.

    Why: GitHub answers a re-run of a run that still goes with a 403 that says "This workflow is already running", and
    every 403 was read as a missing `actions: write`, so a person was asked to re-run a run that was going (STK-4455,
    STK-4870). New: the control plane had no answer: it never re-ran CI itself (a re-run needed `actions: write`,
    STK-3979, STK-4118)."""
    kind = ""

    def __init__(self, connection: str, repo: str, why: str, kind: str = "") -> None:
        self.why, self.kind = why, kind
        super().__init__(f"{connection}: the deploy of {repo} did not start: {why}")


class Unpermitted(NotStarted):
    """A write the forge turned away because the connection's own identity lacks a permission (`permission`, in the
    forge's words: GitHub's `workflows` for a push that changes a workflow file, `actions: write` for a re-run).
    Nothing was written, and asking again turns it away again: a person makes the write with their own access
    (the owner, 2026-11-23: no new grant), so the caller records it once and asks a person once, never tries again
    (STK-4125: STK-4081's land was pushed every pass for 38 minutes, STK-4041 sat 3.5 hours with no word). `paths`:
    the files that need it, when the forge named them; `how`: the commands a person runs with their own access;
    `url`: where they act (a run's page)."""

    def __init__(self, connection: str, what: str, permission: str, why: str, paths: Sequence[str] = (),
                 how: Sequence[str] = (), url: str | None = None) -> None:
        self.why, self.permission, self.what = why, permission, what
        self.paths, self.how, self.url = list(paths), list(how), url
        RuntimeError.__init__(self, f"{connection}: {what} was turned away: {why}")


class PartlyFiled(RuntimeError):
    """The board filed the issue `key` and then did not set some of its metadata (`unset`, {key: value}). The issue
    exists, so the caller keeps `key` and never files it again; what is unset is set later on that same issue
    (`set_metadata`) or reported. A new issue for it would start a second run of its assignee."""

    def __init__(self, connection: str, key: str, unset: dict, why: object) -> None:
        self.key, self.unset = key, dict(unset)
        super().__init__(f"{connection}: filed {key}, but its metadata {', '.join(self.unset)} is not set: {why}")


class NotAllowed(RuntimeError):
    """A write the connection's login may not make: the board answered that only someone with more rights may (Multica:
    an agent's skills, for anyone but its owner or a workspace admin). Nothing was changed by it."""

    def __init__(self, connection: str, what: str) -> None:
        self.what = what
        super().__init__(f"{connection}: this login may not change {what}")


class Missing(RuntimeError):
    """What a cloud needs before it acts is not there (an image, a subnet in a zone): the message names it. Nothing was
    made or paid for."""


@runtime_checkable
class Board(Protocol):
    """A work board: Multica first, Linear and Jira later.

    One contract in three parts, so the engine counts on one surface (the control plane's `cp/board.py` `Board`):
    - what every board does: `name`, `writes`, and the methods below without a body, the reads `events`, `history`,
      `current_run`, `open_steps`, `people`, `link`, `issue` and `children`, and the write `comment`;
    - what every board declares, with the default a board that subclasses `Board` inherits: `capabilities`,
      `signature`, `change_link`, `account`, `issue_prefix`, `workspace`, `server`, `truncated`, and the reads
      `statuses`, `estimate` and `usage`;
    - its capabilities, each a small Protocol below (`CAPABILITIES`): a set of methods a board offers whole or not at
      all, named in its `capabilities`. A caller asks `offers(board, name)` before it calls one, never `getattr`, and
      `conformance.check_board` holds a board to every capability it declares (STK-3621).
    Each write refuses until writes are on, as `comment` does: a class that subclasses `Board` has each write it
    defines (`BOARD_WRITES`) call `refuse` first (`__init_subclass__`), so no board repeats the refusal (STK-3622)."""

    name: str
    writes: bool                    # connections.yml's `writes: true` for this section; False: every write refuses
    capabilities: frozenset[str] = frozenset()      # the names of CAPABILITIES this board offers whole
    signature: str | None = None
    """A line of text or None: the last line of every comment, reply and wake Mandately itself posts through this
    connection, so a person can tell its post from a colleague's from the same account (STK-3326). Only the watch sets
    it, from lifecycle.yml `signature`, on its own connection each pass: the `ask` tool's connection never has one, so
    a tool's ask still ends with its mark (core.asks `TOOL_MARK`). None: text is posted as it is."""
    change_link: Callable[[str], str] | None = None
    """The forge's `link(ref)`, which the watch gives its own board connection each pass (core.watch `_wire`), so an
    ask's sentences link a change too; None: a change stays text."""
    account: Actor | None = None
    """The account this connection signs in as (the Mandately account the team invited, listed under `agents` in
    people.yml); None where the board cannot say."""
    issue_prefix: str | None = None
    """The board's issue key prefix ("WX" for WX-12), what a pull request names to link its issue; None: unknown."""
    workspace: Mapping = MappingProxyType({})
    """The board's own record of the workspace it reads (Multica: id, slug and the rest); empty where it has none."""
    server: str = ""
    """The address of the board's server, for a person to read ("" for none)."""
    truncated: Sequence[str] = ()
    """The issues whose history the last read had cut short by the board, so a report can name them."""

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        for name in BOARD_WRITES:
            write = vars(cls).get(name)
            if callable(write) and not hasattr(write, "__refuses__"):
                setattr(cls, name, _refusing(write))

    def events(self, since: datetime, until: datetime | None = None) -> Iterable[Event]:
        """Every board event in [since, until), oldest first, as core `Event`s with source "board". A board that knows
        an issue's parent sends its key as `parent` with every event of the issue, None when it has none: an event
        without the key keeps the parent the ledger holds (core.intake)."""
        ...

    def history(self, ref: str) -> list[Event]:
        """Every board event of the one unit `ref` since it was filed, oldest first, in the same shapes as `events`;
        empty when the board has no such unit. What `mand brief` replays to tell a Claude Code session its issue after a
        compaction."""
        ...

    def current_run(self, ref: str | None, env: Mapping[str, str]) -> Actor | None:
        """The agent whose run this process belongs to, when the board's own runtime started it on `ref` (read from
        `env`, the process environment); None in a person's own session. A run the board cannot place is still an
        agent's: an unknown agent, never a person."""
        ...

    def open_steps(self, person: str, closed: Collection[str] = ()) -> list[dict]:
        """The open steps (core.steps) of `person`, an actor id this board emits (a step is filed unassigned and
        names its person, STK-3435): each with ref, title, what, command, expected, reply, request, filed_by,
        filed_at, edited_by and edited_at (the last change to the description, None when nobody changed it) and edits
        (each change to it, oldest first, as {by, at}: the runner refuses a step any outsider changed), but the
        keys in `closed`, the steps the ledger closed (such as one answered on the stack's page, which the board does
        not know). What `mand runner steps` works through."""
        ...

    def people(self) -> list[Actor]:
        """Members and agents of the workspace, with their type."""
        ...

    def comment(self, ref: str, text: str, mention: Sequence[str] = ()) -> str | None:
        """Post `text` as a comment on the unit `ref` (an ask, in the rules-on week) and return the comment's id.
        `mention` names people by the actor ids this board emits, so the board notifies them. A comment never starts
        an agent's run. Raises WritesOff until writes are on."""
        ...

    def link(self, key: str) -> str:
        """The markdown link to the issue `key` on this board, which the watch puts in an ask's sentences (core.asks
        `linked`, STK-3326) and the stack's pages in theirs; `key` as it is for one that is no issue of this board, and
        for every key on a board with no address for an issue."""
        ...

    def issue(self, ref: str) -> Event | None:
        """The one issue `ref` as the board holds it now: one `issue.edited` from the board itself at its last change,
        carrying what every event of the issue carries (`metadata`, `parent` and `start_date` among them), with an id
        `events` never gives; None for no such issue. The watch reads each open issue whose row lacks a mark the waits
        read once, so a start date set before the connection sent one holds its work from that pass on (STK-3457)."""
        ...

    def children(self, ref: str) -> list[dict]:
        """The sub-issues of issue `ref`, each {key, title, metadata}: where the watch's ledger is not at hand, `mand
        brief` finds the ask sub-issues to replay by them (core.brief)."""
        ...

    def statuses(self) -> list[dict]:
        """The board's statuses, [{key, name, category}] in its order; [] where it does not list them."""
        return []

    def estimate(self, since: datetime, until: datetime) -> dict | None:
        """What reading [since, until) will take, {issues, calls, minutes}, for `mand baseline` to say before it reads;
        None where the board cannot tell."""
        return None

    def usage(self) -> dict | None:
        """The calls made to the board so far, {calls}; None where the board does not count them."""
        return None


class Issues(Protocol):
    """`issues`: a board that files, moves and writes issues, and comments in more ways than `comment`."""

    def file_issue(self, title: str, description: str, project: str | None = None, assignee: str | None = None,
                   metadata: Mapping[str, str] | None = None, parent: str | None = None,
                   status: str | None = None) -> str:
        """An issue in `project` (else the connection's own), assigned to `assignee`, an actor id it emits (an agent's
        starts its run), with each metadata key set, under the issue `parent` when given, in the board status `status`
        when given (else the board's own first: a rule names an ask issue's, lifecycle.yml `asks.status`; ValueError
        for one the board lacks); its key. For an incident, a spend ask (STK-2691) and a plan's item, unassigned
        (STK-2685). Once the issue exists it never raises without its key: metadata not set raises PartlyFiled, which
        has it."""
        ...

    def file_step(self, request: str, person: str, title: str, description: str, blocks: str | None = None,
                  metadata: Mapping[str, str] | None = None) -> str:
        """A person's step under `request`, for Mandately's `step` tool; its key. `person` is an actor id it emits,
        kept as the step's person, never its assignee: a person's board Inbox holds asks only (STK-3435); `blocks`,
        what waits on it (issue keys, or `live`), kept as its metadata `blocks`; `metadata`, the marks it waits on
        (`after`, `after_kind`, a day: core.steps `waiting`), each kept as its metadata, which its events carry."""
        ...

    def set_metadata(self, ref: str, metadata: Mapping[str, str]) -> None:
        """Set each metadata key on the issue `ref`."""
        ...

    def close_issue(self, ref: str, status: str | None = None) -> bool:
        """Move the issue to the board status `status`, else to the board's done status, unless it is done or
        cancelled already (False): the watch's close on landing (STK-3027) and its timeout close, to `close_to`'s
        status (STK-3084)."""
        ...

    def close_step(self, ref: str) -> None:
        """Move a person's step to the board's done status, once its reply closed it on the ledger."""
        ...

    def move_issue(self, ref: str, status: str, unassign: bool = False) -> None:
        """Move the issue `ref` to the board status `status`: the work a review sent back (core.reactions); with
        `unassign`, nobody's in the same write, so no run starts: a `hold`'s tree (core.reactions `stop`)."""
        ...

    def reopen(self, ref: str, person: str, status: str | None = None) -> bool:
        """Give the issue `ref` to `person` (an actor id it emits: a member, or an agent such as a person's deputy) again
        and, when it is done or cancelled, move it to `status` (else the board's first todo status), in one write of
        what differs (False: nothing did): the merge check's ask asked again on its own ask issue (core.asks `again`).
        ValueError, before any write, for a status or person it lacks."""
        ...

    def set_description(self, ref: str, text: str, title: str | None = None) -> None:
        """Replace an issue's description, and its title when given, in one write: a person's Inbox written for a
        standup (cli/waiting), a train's issue as its list changes (core.shipper's train tables)."""
        ...

    def resolve_comment(self, comment: str) -> None:
        """Resolve a comment by its id: what a closed issue's `learnings` named (core.closing)."""
        ...

    def comment_files(self, ref: str, text: str, files: Mapping[str, bytes]) -> str | None:
        """`comment` with files attached, `files` {name: bytes}: the Minter's verdict with its frames and `$CHECK_OUT`
        files (STK-2690); without the capability the verdict names them."""
        ...

    def comment_images(self, ref: str, before: datetime, most: int, under: int) \
            -> tuple[datetime, dict[str, bytes | None]] | None:
        """The images attached to the latest comment on issue `ref` posted before `before` that has any: (when it was
        posted, {file name: its bytes, None for one that could not be read}), at most `most`, each under `under` bytes;
        None when no comment before then has one. The frames a visual change's look saw, for its train's issue
        (core.shipper `_frames`, STK-4019)."""
        ...

    def reply(self, ref: str, to: str, text: str) -> str | None:
        """A comment under the comment whose event id is `to`, mentioning nobody: intake's near-miss reply (STK-3317);
        without the capability, a comment on the issue."""
        ...


class Projects(Protocol):
    """`projects`: a board whose projects hold an `## Outcomes` block Mandately reads and writes (STK-3106,
    STK-3055)."""

    def project_block(self, project: str) -> str:
        """The project's `## Outcomes` block as written now ("" for none)."""
        ...

    def project_blocks(self) -> dict[str, str]:
        """Every project's block, by project name (STK-3081)."""
        ...

    def set_project_block(self, project: str, block: str) -> None:
        """Put `block` in the place of the project's block, the rest of its description as it is: a list, zoom or stage
        changed on the Projects page."""
        ...


class Runs(Protocol):
    """`runs`: a board whose agents run on its issues, which Mandately starts, reads and cancels."""

    def wake(self, ref: str, agent: str, text: str) -> str | None:
        """Post `text` on the unit `ref` so the board starts a run of the one agent `agent` (an actor id it emits),
        every other agent left alone; the comment's id: the merge check's review request (STK-2684)."""
        ...

    def assign(self, ref: str, agent: str) -> bool:
        """The issue to the agent (an actor id it emits), in a status that starts its run, in one write: the watch's
        dispatch (STK-2685). False, with nothing written, for an issue done or cancelled on the board, read right
        before the write (STK-3449)."""
        ...

    def task(self, ref: str, task_id: str) -> dict | None:
        """One agent run on `ref`, as its run events' data: trigger, trigger_comment, delivered; what `mand wake` reads
        (STK-2833)."""
        ...

    def queued_runs(self, running: bool = False) -> list[dict]:
        """The agents' runs the board queued and has not started: id, ref (its issue's key, "" for a run on none),
        agent (an actor id it emits) and status; what a `pause` or `stop` on the control issue cancels (core.control,
        STK-3039). With `running`, every run that has not ended: what a `hold` on a request cancels on its tree."""
        ...

    def cancel_run(self, ref: str, run_id: str) -> None:
        """Cancel that run on issue `ref`, queued or running."""
        ...

    def rerun(self, ref: str, run_id: str) -> None:
        """Start a run cancelled on `ref` again, at `resume`, or one a usage limit stopped, after its reset (core.seats,
        STK-3036)."""
        ...

    def runs_since(self, ref: str, since: datetime, ended: bool = False) -> list:
        """The agents with a run on `ref` live now or started at or after `since` (core.starts); with `ended`, each such
        run and each that ended since, as {id, agent, state, started, ended}, `state` `live`, `ok`, `failed` or
        `cancelled`: what ran on a tree since its hold (core.reactions)."""
        ...

    def run_ends(self, units: Collection[str]) -> list[Event]:
        """The `run.finished` of each run in `units` (the refs of its `run.started` events) that has ended, whenever it
        ended, with the id `events` gives it: the watch asks each pass for the runs its ledger holds with no end, so an
        end one pass missed is recorded by the next (STK-3398)."""
        ...

    def run_issue(self, agent: str, end: str) -> str | None:
        """The key of the issue whose run's id ends in `end`, among the runs of the agent whose name reads as `agent`
        in a branch; None when none does: an agent's branch names its run, and the board its issue (STK-3065)."""
        ...

    def tagged(self, mark: Mapping[str, str]) -> list[str]:
        """The keys of the open issues whose metadata holds every pair in `mark`, oldest first: how the control issue
        is found again by its tag (core.control)."""
        ...


class Inbox(Protocol):
    """`inbox`: a board whose people each have an Inbox, kept in step with the ledger (core.inboxes, STK-3042 B35)."""

    def with_token(self, token: str) -> Board:
        """The board as a person's own token sees it."""
        ...

    def inbox(self) -> list[dict]:
        """The rows of this token's person's Inbox not archived yet: id, ref, type, at."""
        ...

    def archive(self, row: str) -> None:
        """Archive one row of this token's person's Inbox."""
        ...

    def subscribers(self, ref: str) -> list[str]:
        """The members subscribed to an issue: whose Inbox it reaches."""
        ...

    def unsubscribe(self, ref: str, person: str) -> bool:
        """Drop the member `person`'s subscription to issue `ref`."""
        ...

    def unassign(self, ref: str, person: str, own: bool = True) -> bool:
        """Take the issue from the member `person` (an actor id it emits), only when they hold it; with `own` False,
        not when they assigned it to themselves."""
        ...


class Agents(Protocol):
    """`agents`: a board that keeps its agents' definitions, its skills, the repositories its runs check out and the
    MCP servers its agents reach, which `mand agents push`, `mand skills push`, `mand ready` and the Agents page read
    and set."""

    def agents(self) -> list[dict]:
        """The workspace's agents as their definitions push to them: id, actor, name, instructions, description, model,
        skills (names) and runtime (the id of the runtime it runs on)."""
        ...

    def update_agent(self, agent_id: str, instructions: str | None = None, description: str | None = None,
                     model: str | None = None, skills: Sequence[str] | None = None,
                     env: Callable[[Mapping[str, str]], Mapping[str, str | None]] | None = None) -> None:
        """Set what is given of an agent's definition. `env` sets or removes named keys in the agent's env, every other
        key as it is: given the env as the board shows it (a value it hides left out), it returns {key: the value to
        set, or None to remove it}. What a key means is the caller's: core.seats sets a seat's key and its telemetry
        with it, for routing.yml's `lend` rows (STK-3623)."""
        ...

    def create_agent(self, name: str, runtime_id: str, instructions: str = "", description: str = "",
                     model: str | None = None) -> str:
        """Make an agent on the runtime `runtime_id`; its id."""
        ...

    def runtimes(self) -> list[dict]:
        """The workspace's runtimes: id, name, status, provider, daemon, version and multica."""
        ...

    def skills(self) -> list[dict]:
        """The workspace's skills (STK-2732)."""
        ...

    def put_skill(self, name: str, description: str, content: str, files: Mapping[str, str], config: dict,
                  skill_id: str | None = None) -> str:
        """Make or update a workspace skill with its files; its id."""
        ...

    def repositories(self) -> list[str]:
        """The repositories the workspace registers, where an agent's run starts a checkout (STK-3019)."""
        ...

    def add_repositories(self, urls: Sequence[str]) -> list[str]:
        """Add to them; those added."""
        ...

    def mcp_servers(self) -> list[dict]:
        """The workspace's MCP library."""
        ...

    def add_mcp_server(self, name: str, config: dict) -> str:
        """Add a server to the library; its id."""
        ...

    def agent_mcp_servers(self, agent_id: str) -> list[str]:
        """The ids of the servers an agent reaches."""
        ...

    def give_mcp_server(self, agent_id: str, server_id: str) -> None:
        """Give an agent a server of the library."""
        ...


class Stream(Protocol):
    """`stream`: a board that pushes word of its changes over a connection of its own (STK-4776), so a change starts the
    watch's pass within seconds (core.push). A signal says only that something changed: the pass reads `events` from
    its cursor as ever, so a signal missed, late or out of order loses nothing, and the poll stays as the safety net."""

    def stream(self, heard: Callable[[frozenset[str]], None], down: Callable[[str | None], None]) -> Callable[[], None]:
        """Open the connection in a thread of its own and keep it open, connecting again after a drop with backoff,
        until the function it returns is called. `heard(keys)` on each change, `keys` the issue keys the board names
        for it (empty where it names none); `down(why)` when the connection drops or cannot open, `down(None)` each
        time it is open. A connection that fails never raises in the caller's thread."""
        ...


class SetProject(Protocol):
    """`set_project`: a board that puts an issue in one of its projects, the project a request's filing lacked, from the
    Planner's draft (core.tools `_draft`, STK-5446). A capability of its own, not a method of `issues`, so a board
    written for 0.1.x that declares `issues` still passes `check_board`; on a board without it the project stays the
    Planner's to set."""

    def set_project(self, ref: str, project: str) -> None:
        """Put the issue `ref` in the board project `project` (its name or id). ValueError for a project the board
        lacks."""
        ...


CAPABILITIES: dict[str, type] = {"issues": Issues, "projects": Projects, "runs": Runs, "inbox": Inbox,
                                 "agents": Agents, "stream": Stream, "set_project": SetProject}
# The writes of each capability; every other method of one is a read. Each raises WritesOff until writes are on.
WRITES: dict[str, tuple[str, ...]] = {
    "issues": ("file_issue", "file_step", "set_metadata", "close_issue", "close_step", "move_issue", "reopen",
               "set_description", "resolve_comment", "comment_files", "reply"),
    "projects": ("set_project_block",),
    "runs": ("wake", "assign", "cancel_run", "rerun"),
    "inbox": ("archive", "unsubscribe", "unassign"),
    "agents": ("update_agent", "create_agent", "put_skill", "add_repositories", "add_mcp_server", "give_mcp_server"),
    "stream": (),
    "set_project": ("set_project",)}
BOARD_WRITES = ("comment", *(w for ws in WRITES.values() for w in ws))     # every write a board may make
# The members of the contract every board has, by part (Board's docstring): what conformance checks and what a board
# that wraps another passes on (core.rerun `Gated`).
CORE = ("events", "history", "current_run", "open_steps", "people", "comment", "link", "issue", "children")
DECLARED = ("capabilities", "signature", "change_link", "account", "issue_prefix", "workspace", "server", "truncated")
DECLARED_READS = ("statuses", "estimate", "usage")


def _refusing(write: Callable) -> Callable:
    """`write`, refusing first while the board's writes are off (`refuse`)."""
    @functools.wraps(write)
    def refusing(self, *args, **kwargs):
        refuse(self, "board")
        return write(self, *args, **kwargs)
    refusing.__refuses__ = True
    return refusing


def _table(capability: str) -> type:
    """The Protocol of `capability`, a board's (CAPABILITIES) or a forge's (FORGE_CAPABILITIES), whose names differ.
    A name neither has is a KeyError, so a typo never reads as a connection without it."""
    if capability in CAPABILITIES:
        return CAPABILITIES[capability]
    if capability in FORGE_CAPABILITIES:
        return FORGE_CAPABILITIES[capability]
    raise KeyError(f"no capability {capability!r}: a board's is one of {', '.join(CAPABILITIES)}; a forge's one of "
                   f"{', '.join(FORGE_CAPABILITIES)}")


def methods(capability: str) -> tuple[str, ...]:
    """The methods a board or forge that declares `capability` offers, in the order its Protocol names them."""
    return tuple(n for n, v in vars(_table(capability)).items() if not n.startswith("_") and callable(v))


def offers(connection: Board | Forge | None, capability: str) -> bool:
    """Whether `connection`, a board or a forge, declared `capability` (a board's CAPABILITIES, a forge's
    FORGE_CAPABILITIES): what a caller asks before it calls one of its methods. False for no connection. A name no
    capability has is a KeyError, so a typo never reads as a connection without it."""
    _table(capability)
    return connection is not None and capability in connection.capabilities


@runtime_checkable
class Forge(Protocol):
    """A git provider: GitHub first, GitLab later.

    One contract in three parts, as a board's (`Board`), so the engine counts on one surface:
    - what every forge does: `name`, `writes`, and the methods below without a body, the reads `events` and
      `open_changes` and the writes `check` and `comment`;
    - what every forge declares, with the default a forge that subclasses `Forge` inherits: `capabilities`, `repos`,
      `merges`, `check_context`, `check_kind`, `app`, `run_issue`, and the reads `link`, `files_url`, `estimate`,
      `usage` and `unread_from`;
    - its capabilities, each a small Protocol below (`FORGE_CAPABILITIES`): a set of methods a forge offers whole or
      not at all, named in its `capabilities`. A caller asks `offers(forge, name)` before it calls one, never
      `getattr`, and `conformance.check_forge` holds a forge to every capability it declares (STK-3707).
    Each write raises WritesOff until writes are on, and NotImplementedError where the forge cannot make it."""

    name: str
    writes: bool                    # connections.yml's `writes: true` for this section; False: every write refuses
    capabilities: frozenset[str] = frozenset()      # the names of FORGE_CAPABILITIES this forge offers whole
    repos: Sequence[str] = ()
    """The repositories ("owner/name") the connection names: what the Lander lands in and main's checks are read for."""
    merges: str | None = None
    """How the forge merges a change (GitHub: merge, squash or rebase); None: it merges nothing, `merge` or not."""
    check_context: str | None = None
    """The merge check's own name on the forge, which a red required check never counts against; None: unnamed."""
    check_kind: str = "status"
    """How `check` posts the merge check ("status", or "run" for a check run), which the watch keeps in a posted
    check's mark, so a switch posts it once more."""
    app: object | None = None
    """The app the merge check comes from (GitHub: the GitHub App, its `permissions` as it gave them); None for a
    person's token."""
    run_issue: Callable[[str, str], str | None] | None = None
    """(the agent a branch names, its run id's end) -> that run's issue key: the board's `run_issue`, which the
    connection is given when the board has `runs` (cli/local.py), so an agent's branch names its issue (STK-3065)."""

    def events(self, since: datetime, until: datetime | None = None) -> Iterable[Event]:
        """Every pull request and main-branch event in [since, until), oldest first, source "git"."""
        ...

    def open_changes(self) -> list[dict]:
        """Every open change into a default branch, as the merge check needs it: ref, repo, number, sha (the head
        commit, where the check goes), paths, issue (a board ref, if it names one) and author (an Actor)."""
        ...

    def check(self, repo: str, sha: str, verdict: str, summary: str) -> None:
        """Post the merge check on commit `sha`: `verdict` is a `core.gate.Check` conclusion (success, pending or
        failure); `summary`'s first line is what the change's page shows. Raises WritesOff until writes are on."""
        ...

    def comment(self, ref: str, text: str, mention: Sequence[str] = ()) -> str | None:
        """Post `text` on the change `ref` ("owner/name#12"), for an ask about a change no board issue names, and
        return the comment's id. `mention` holds forge logins, so the forge notifies them. Raises WritesOff until
        writes are on."""
        ...

    def link(self, ref: str) -> str:
        """The markdown link to the change `ref` ("owner/name#12") on the forge's own host, which the watch puts in an
        ask's sentences (STK-3326); `ref` as it is for one that is no change of this connection's repos, and for every
        ref on a forge with no address for a change."""
        return ref

    def files_url(self, ref: str) -> str | None:
        """The address of the change's diff, its files view, on the forge's own host, which the merge check's ask
        names (core.gate); None for one that is no change of this connection's repos, and on a forge without one."""
        return None

    def estimate(self, since: datetime, until: datetime) -> dict | None:
        """What reading [since, until) will take, for `mand baseline` to say before it reads (GitHub: pull_requests,
        direct_commits, graphql_queries, rest_calls, minutes, budget and the calls left); None where it cannot tell."""
        return None

    def usage(self) -> dict | None:
        """The calls made to the forge so far, by kind ({rest, graphql} on GitHub), whose sum is every call; None where
        the forge does not count them."""
        return None

    def unread_from(self) -> datetime | None:
        """Where the earliest window this connection left unread begins, or None: a window it holds in memory for a
        later read (GitHub's quiet pass). The watch keeps it on the ledger and starts its next git read there
        (core.watch `UNREAD`), so a restart in between reads it again instead of losing it."""
        return None


class Propose(Protocol):
    """`propose`: a forge that opens a pull request of one file, for Mandately's `propose` tool (STK-2733)."""

    def propose(self, repo: str, path: str, text: str, title: str, body: str, branch: str) -> dict:
        """A pull request into the default branch, on the new branch `branch`, with one commit that sets the file
        `path` to exactly `text`: {ref, url, branch, number}. Raises WritesOff until writes are on, and ValueError,
        before any write, with the reason it cannot open one (`branch` there already among them). The branch is
        deleted again only when the forge refused a later write; after a server error or no answer it stays, since the
        forge may have done the write, and the next call on it raises ValueError."""
        ...


class ProposeFiles(Protocol):
    """`propose_files`: a forge that opens one pull request of several files (STK-2976, the page's Edit rules)."""

    def propose_files(self, repo: str, files: Mapping[str, str | None], title: str, body: str, branch: str) -> dict:
        """`propose` for several files in one pull request: `files` maps each path to its new text, or None to delete
        it. Every file is read before any write; a file that holds its text already is left out, and a draft in which
        all do raises ValueError. The branch and refusals are propose's."""
        ...


class Land(Protocol):
    """`land`: a forge that lands an agent's commit for it, the Lander's write (STK-3029)."""

    def land(self, repo: str, issue: str, sha: str, source: str, title: str, body: str, draft: bool = False) -> dict:
        """For an agent that may not push: push commit `sha`, unchanged, from the local git repository `source` to the
        branch `land/<issue>`, and open one pull request from it into the default branch, as the connection's own
        login: {ref, url, branch, number, state}. `draft`: the pull request it opens is a draft, which nothing merges
        or brings up to date until a person marks it ready (core.integrator); one already open keeps its own. `state`
        says what it did: "opened", "updated" (a pull request was
        open on the branch at another commit: its branch now points at `sha`), "open" (it was open at `sha` already:
        nothing written) or "reopened" (a pull request closed unmerged at `sha`, with none open on the branch, is open
        again, its branch at `sha`: the Lander's land again after such a close, core.lander `relands`). It pushes `sha`
        itself, never what a branch points at when it pushes; a branch left over with no open pull request is replaced
        only while it still points where it was read. Raises WritesOff until writes are on, ValueError before any write
        (a repository the connection does not name, a commit `source` does not hold), Refused when `sha` was the
        head of a merged pull request on the branch, or of a closed one while another is open there: that pull
        request's checks would count for it, and Unpermitted when the forge turned the push away for a permission its
        identity lacks (GitHub's `workflows`, for a change to `.github/workflows/*`), naming the files and the commands
        a person runs to land it. The branch is deleted again only when the forge refused the pull request.
        Never retried
        after a server error or no answer, and the branch then stays, since the forge may have opened it: the next call
        finds it "open", or, with none, pushes nothing and asks again."""
        ...


class Tree(Protocol):
    """`tree`: a forge that gives a commit's files, what the Minter puts on a test box (STK-2690)."""

    def tree(self, repo: str, sha: str) -> BinaryIO | bytes:
        """The files of commit `sha` as a tar archive (modes and links kept, no .git folder): a binary file open at its
        start, which the Minter closes (a temporary file, so a commit of gigabytes is never held in memory: STK-3042
        B33), or, for a small commit, the bytes. Raises ValueError when the commit cannot be read."""
        ...


class MergedTree(Protocol):
    """`merged_tree`: a forge that gives a change merged onto its base, for the Minter's `cloud.merged` (STK-3042
    B29)."""

    def merged_tree(self, repo: str, number: int,
                    sha: str) -> tuple[BinaryIO, str, str] | tuple[BinaryIO, str, str, str] | None:
        """Change `number` at its head `sha` merged onto its base branch as that branch is now: (its files as `tree`
        gives them, the base branch, the base's commit, and, from a forge that has one, an id only the same merged files
        share, by which a pass carries to a head that merges to the files it ran on: git's tree id); None while the
        forge has not made that merge yet. Raises
        Conflict naming the files changed on both sides when the change does not merge, and ValueError when the merge
        cannot be made for another reason."""
        ...


class Merge(Protocol):
    """`merge`: a forge that merges a change and brings one up to date, the Integrator's writes (STK-2689). It merges
    only while `merges` is set."""

    def merge(self, repo: str, number: int, sha: str) -> str | None:
        """Merge the change at its head `sha` only, so a push in between makes the forge refuse; the merge commit.
        Raises WritesOff until writes are on, and Refused with the forge's reason when it would not merge (a conflict,
        behind its base, a check not green)."""
        ...

    def update_branch(self, repo: str, number: int, sha: str) -> dict:
        """Bring the change up to date with its base, at its head `sha` only, after `merge` raised Refused (STK-2985):
        {"state": "updated"} once the forge took the update (a new head follows, which gets its own merge check and
        keeps the review and go of the same change, classes.yml `update_keeps`), {"state": "conflict", "files": [...]}
        when its base does not merge in, with the files changed on both sides since they parted (a forge may not name
        the conflicting ones). Writes no resolution. It updates only when being behind is why the forge refused the
        merge: the forge says so, or the base requires its branches to be up to date (on GitHub, protection's `strict`
        or a ruleset's strict status check policy). A change behind a base that requires no such thing was refused for
        another reason (a required review, a merge queue), and an update would only start its checks again, each time
        the base moves. Raises WritesOff and NotImplementedError as `merge` does, Refused when its head moved, it is
        neither behind nor in conflict, or being behind is not why it was refused, and any other error while the forge
        cannot say yet: tried again on the next pass. Never retried."""
        ...


class UpdateEchoes(Protocol):
    """`update_echoes`: a forge that brings a change up to date where its own update conflicts only over copies of
    main's files a board runtime made (K36, STK-5115), the Integrator's write after `update_branch` named a conflict."""

    def update_echoes(self, repo: str, number: int, sha: str, echoes: Sequence[str]) -> dict:
        """Bring the change up to date with its base at its head `sha` only, each file `echoes` names at the base's
        version and the commits since it parted from its base that change echoes only taken out: {"state": "updated",
        "sha": its new head, "dropped": the commits taken out} once it is pushed (a new head, which gets its own merge
        check as `update_branch`'s does), or {"state": "conflict", "files": [...]}, the files that conflict and are no
        echo, with nothing written. Raises WritesOff, NotImplementedError and Refused as `update_branch` does."""
        ...


class Behind(Protocol):
    """`behind`: a forge that says, without writing, whether `update_branch` would bring a change up to date."""

    def behind(self, repo: str, number: int, sha: str) -> bool | None:
        """True when being behind its base is why the forge would not merge the change at its head `sha`, as
        `update_branch` reads it, and it merges cleanly; False when its head moved, it is in conflict, it is not
        behind, or being behind is not why; None while the forge has not worked out whether it merges. The
        Integrator's `refused` table reads it as the fact `behind` (core.integrator, STK-3605); without the capability
        that fact is unread."""
        ...


class Started(Protocol):
    """`started`: a forge that says whether it started a run of a change's checks at a commit."""

    def started(self, repo: str, sha: str) -> bool:
        """Whether the forge started a run of the change's checks at commit `sha`, queued included: GitHub starts none
        for a change in conflict with its base, and a required check that sums the run's other jobs up reports only
        once they end, so every required check can be expected while the checks run. The Integrator reads it before
        it takes a change's checks for never started (lifecycle.yml `change.unstarted_after_min`); without the
        capability that is left to the required checks. Raises PermissionError when the token may not read it."""
        ...


class Unmet(Protocol):
    """`unmet`: a forge that reads which checks the default branch requires are not green at a commit."""

    def unmet(self, repo: str, sha: str) -> list[str]:
        """The checks the default branch requires that are not green at commit `sha` (the merge check left out), each
        "<name>: <state>"; [] when all are green. Raises PermissionError when the forge does not let it read which
        checks are required: the checks reported so far are not the required ones, so nothing merges."""
        ...

    def unmet_many(self, heads: Sequence[tuple[str, str]]) -> dict[tuple[str, str], list[str] | Exception]:
        """`unmet` for several (repo, sha) heads in one call, each its list or the error its read raised; a head left
        out is read on its own. The Integrator reads every change it may merge in a pass through it, so a pass does
        not wait for one answer after another (STK-3484)."""
        ...


class MainChecks(Protocol):
    """`main_checks`: a forge that says what main's required checks say at its head (STK-3385)."""

    def main_checks(self, repo: str) -> dict:
        """What the checks the default branch requires say at its head, the merge check left out: {sha, checks: {name:
        {state, run, url, jobs}}, required}. `state` is `success`, `running`, `expected` (never reported there) or
        the word the check ended with; for one that ended without passing, `run` is the forge's run behind it (None:
        nothing to run again) and `jobs` that run's jobs that did not pass. A run someone started by hand says nothing.
        core.mainline keeps each red on the ledger from it (lifecycle.yml `main`). "sha" None for a branch with no
        commit. With "required" True, `checks` are all the branch requires, so the open row of a check not among them
        closes; without it, they may be only the checks that reported. A required check that never reported at the head
        may carry `from`: {change, sha, run}, the verdict it had at the head `sha` of the pull request `change` whose
        merge made main's head, given only where that run checked main's exact tree (the same tree, and that head
        holds main's commit before the merge), with `run` None; a later report of main's own takes its place
        (STK-5601)."""
        ...


class Failures(Protocol):
    """`failures`: a forge that says why a check is red, for the agent that fixes it (STK-3031)."""

    def failures(self, repo: str, sha: str, names: Sequence[str]) -> dict[str, tuple]:
        """For each red check of `names` at commit `sha`: (steps, tail, jobs), the steps of its job that failed and the
        end of its log on one line: an agent cannot open a run's log. tail is None when the log cannot be read, and the
        steps are [] when the forge does not name them. jobs: the other jobs of the same run that went red, each (job,
        how it ended, steps, tail), for a check that only collects their results (STK-3587); a forge may leave it out
        and give (steps, tail). Never raises for a read the token may not make."""
        ...


class RedJobs(Protocol):
    """`red_jobs`: a forge that says what a commit is red in, job by job (STK-3385)."""

    def red_jobs(self, repo: str, sha: str) -> list[str]:
        """The checks at a commit that ended without passing, job by job: what a change is red in, compared with what
        is red on main (lifecycle.yml `main.holds`). Without the capability the required checks' names are
        compared."""
        ...


class RerunFailed(Protocol):
    """`rerun_failed`: a forge that runs a red run's failed jobs again, and names the runs behind red checks (STK-3385,
    STK-3609)."""

    def rerun_failed(self, repo: str, run: int) -> None:
        """Run the jobs of `run` that did not pass again, once per request; raises NotStarted when the forge turned it
        away (the red is then real at once, and its row says why), NotStarted of kind RUN_GOING when that was because
        the run is still going (a wait: asked again once it has ended), Unpermitted when that was for a permission its
        identity lacks (GitHub's `actions: write`), with the run's page and the command a person runs, and WritesOff
        until writes are on."""
        ...

    def red_runs(self, repo: str, sha: str, names: Sequence[str]) -> list:
        """The forge's runs behind the checks of `names` that ended without passing at commit `sha`, sorted, each once;
        a check with no such run (a status, another app's check) is left out. The Integrator runs their failed jobs
        again through `rerun_failed`, once, for a change red at a head that is not behind its base, before its agent is
        told. [] when none."""
        ...


class Deploy(Protocol):
    """`deploy`: a forge that starts the team's own deploy, the Shipper's write (STK-2689)."""

    def deploy(self, repo: str, sha: str, workflow: str | None = None, paths: Sequence[str] | None = None,
               behind: bool = False, base: str | None = None, requests: list[dict] | None = None,
               pinned: bool = False) -> dict:
        """Start the team's own deploy of `repo` at its default branch, where its credentials stay, while that branch
        is at `sha`, the commit the Shipper judged: {sha, workflow, branch[, inputs, values, environment, head]}.
        `base`, the commit the workflow's last successful deploy shipped, and `requests`, [{issue, metadata}] the
        deploy carries, are for the team's run inputs to read (STK-3042 B20); a forge that takes neither is fine.
        With `workflows`, it takes the `workflow` to start and the changes' `paths`, and answers with the `inputs` it
        sent (names only), optionally their `values` ({name: value}, which the Shipper reads only for ship.yml
        `deploy.nothing` and never records), and the `environment` its deploy comes back from. `behind` starts it at
        the commit the workflow it starts `after` shipped though the branch moved past it, and `pinned` (ship.yml
        `pin`) the same for the commit the departure fixed, when the workflow's inputs carry it, answering with the
        branch's `head` at the dispatch, where its deploy comes back. Raises WritesOff until writes are on; before any
        write, ValueError when the connection names no deploy for `repo`, or an input has no value, and Refused when
        the branch is at another commit (a merge nobody judged for `ship` yet). NotStarted when it did not start, for
        certain: a read before the write failed, or the forge answered the write with a 4xx. Any other failure of the
        write (no answer, a 5xx) may have started it: the Shipper never asks again. Never retried, so one call starts
        one deploy."""
        ...


class Workflows(Protocol):
    """`workflows`: a forge with several deploys for one repository (STK-3033), each a workflow of its own."""

    def workflows(self, repo: str, paths: Sequence[str] | None = None) -> list[str]:
        """The deploy workflows a deploy of changes with these `paths` (None: unknown, so every one) starts; [] when
        the connection names none for `repo`, which it then does not deploy."""
        ...

    def environment(self, repo: str, workflow: str) -> str | None:
        """The environment the deploy workflow `workflow` comes back from, each workflow's own, by which the Shipper
        counts what each one shipped."""
        ...

    def after(self, repo: str, workflow: str) -> str | None:
        """The workflow `workflow` starts after, so one `ship` starts it once that one shipped; None for none."""
        ...


class Inputs(Protocol):
    """`inputs`: a forge that tells the inputs a deploy would send before it starts (STK-3458)."""

    def inputs(self, repo: str, sha: str, workflow: str | None = None, paths: Sequence[str] | None = None,
               base: str | None = None, requests: list[dict] | None = None) -> dict[str, str]:
        """The inputs `deploy` would send with the same arguments, {name: value}, read before it starts and sent
        nowhere, so the Shipper knows whether it rolls nothing (ship.yml `deploy.nothing`) before a preflight run
        (`when`). Raises ValueError as `deploy` does; without the capability every preflight row is read as for a
        deploy that rolls."""
        ...


class RunWorkflow(Protocol):
    """`run_workflow`: a forge that starts a check after a deploy and reads its run (ship.yml `smoke` with a
    `workflow`, STK-3033)."""

    def run_workflow(self, repo: str, workflow: str) -> dict:
        """Start the workflow `workflow` at the default branch: {workflow, branch}; raises as `deploy`."""
        ...

    def workflow_run(self, repo: str, workflow: str, since: datetime, run: int | None = None,
                     skip: Sequence[int] = ()) -> dict | None:
        """The run `run`, or else the first run of `workflow` a dispatch created at or after `since` that is not one of
        `skip` (the runs other checks claimed): {id, state, url}, `state` `running` until it completed, then the
        forge's conclusion; None while the forge shows none."""
        ...


class RunJobs(Protocol):
    """`run_jobs`: a forge that shows a deploy's run, job by job, for ship.yml `deploy.steps` (STK-3458)."""

    def run_jobs(self, repo: str, workflow: str | None, since: datetime, run: int | None = None,
                 sha: str | None = None) -> dict | None:
        """The run `run` of the deploy workflow (None: the repository's only one), or else the first a dispatch
        created at or after `since`, one at the commit `sha` before any other: {id, url, attempt, done, jobs}, `jobs`
        [{name, conclusion, steps: [{name, conclusion}]}], each conclusion the forge's word or None before its end,
        and `done` only once the run and every job of it ended. None while the forge shows no such run."""
        ...


class InFlight(Protocol):
    """`in_flight`: a forge that shows the deploy runs still in flight, for ship.yml `preflight.in_flight: wait`
    (STK-3458)."""

    def in_flight(self, repo: str, workflow: str | None) -> list[dict]:
        """The runs of the deploy workflow that have not completed, [{id, url}]."""
        ...


class Rerun(Protocol):
    """`rerun`: a forge that runs named jobs of a deploy's run again (ship.yml `deploy.owed`, STK-3458)."""

    def rerun(self, repo: str, run: int, jobs: Sequence[str]) -> None:
        """Run the named jobs of a run again, with one request; raises as `deploy`."""
        ...


class DeploymentRun(Protocol):
    """`deployment_run`: a forge that names the run behind a deployment (STK-3458)."""

    def deployment_run(self, repo: str, deployment: str) -> str | None:
        """The run that created the deployment `deployment` (its id), as its statuses link to it; None when they link
        to none. Raises when the read fails. core.shipper `_same_run` asks it for a deployment read before the
        connection kept `run` on its events."""
        ...


class Rollback(Protocol):
    """`rollback`: a forge that starts the team's own rollback, on a `rollback` word (core.shipper)."""

    def rollback(self, repo: str, sha: str) -> dict | None:
        """Start the team's rollback of `repo` to the commit `sha` an earlier deploy shipped: {sha, workflow, ...}.
        Raises WritesOff until writes are on, ValueError, Refused or NotStarted when it surely did not start (tried
        again on the next pass); any other failure may have started it, and it is not asked again."""
        ...


class LastDeploys(Protocol):
    """`last_deploys`: a forge that reads what each repository last shipped (STK-3042 B41)."""

    def last_deploys(self, before: datetime, done: Collection[str] = ()) -> dict[str, list[Event]]:
        """For each repository the connection names and `done` lacks, each deploy stream's last success before
        `before`, as the deploy.finished `events` gives for it in a window that holds it (its id, its time), without
        previous_sha; a repository with none is named with []. The watch seeds its ledger with them once per
        repository, so a watch adopted after the team's last deploy knows what is shipped."""
        ...


class PastReverts(Protocol):
    """`past_reverts`: a forge that reads back the reverts that reached each repository before a time (STK-5268)."""

    def past_reverts(self, before: datetime, done: Collection[str] = ()) -> dict[str, list[Event]]:
        """For each repository the connection names and `done` lacks, the change.reverted `events` gives for each change
        that reached its default branch in a bounded lookback before `before` (its id, its time); a repository with
        none is named with []. The watch reads each repository back once, so a revert a newer reading of its form
        finds (STK-5251's `Reverts <sha>` line) counts though it merged before that reading."""
        ...


class SameAsBase(Protocol):
    """`same_as_base`: a forge that says which of a change's files its base already holds as they are (STK-3403)."""

    def same_as_base(self, repo: str, sha: str, base: str, files: list[dict], paths: Sequence[str] = ()) -> list[str]:
        """The change's paths whose content at its head `sha` equals what the commit `base`, its base branch's tip,
        holds: the merge check leaves them out, so a change behind its base is judged on what it changes there."""
        ...


class Sizes(Protocol):
    """`sizes`: a forge that reads a change's file sizes, for policy `max_blob`."""

    def sizes(self, repo: str, sha: str, paths: Sequence[str]) -> dict[str, int | None]:
        """{path: bytes} of each of `paths` that is a file at commit `sha`, None for one whose size it could not
        read."""
        ...


class Patches(Protocol):
    """`patches`: a forge that reads the diff of a file it listed without one, for a consent's `keys`."""

    def patches(self, repo: str, sha: str, paths: Sequence[str]) -> dict[str, str | None]:
        """{path: its unified diff} of each of `paths` in the change whose head is `sha`, from where it branched off
        the default branch; None for a path it cannot give."""
        ...


# Each forge capability is what one caller's fallback depends on: a forge without it takes that fallback (the
# getattr probes it replaced, STK-3707). One is named after its first method, and holds more only where a caller needs
# them together.
FORGE_CAPABILITIES: dict[str, type] = {
    "propose": Propose, "propose_files": ProposeFiles, "land": Land, "tree": Tree, "merged_tree": MergedTree,
    "merge": Merge, "update_echoes": UpdateEchoes, "behind": Behind, "started": Started, "unmet": Unmet, "main_checks": MainChecks, "failures": Failures,
    "red_jobs": RedJobs, "rerun_failed": RerunFailed, "deploy": Deploy, "workflows": Workflows, "inputs": Inputs,
    "run_workflow": RunWorkflow, "run_jobs": RunJobs, "in_flight": InFlight, "rerun": Rerun,
    "deployment_run": DeploymentRun, "rollback": Rollback, "last_deploys": LastDeploys, "past_reverts": PastReverts,
    "same_as_base": SameAsBase, "sizes": Sizes, "patches": Patches}
# The writes of each forge capability that has any; every other method of one is a read. Each raises WritesOff until
# writes are on.
FORGE_WRITES: dict[str, tuple[str, ...]] = {
    "propose": ("propose",), "propose_files": ("propose_files",), "land": ("land",),
    "merge": ("merge", "update_branch"), "update_echoes": ("update_echoes",), "rerun_failed": ("rerun_failed",), "deploy": ("deploy",),
    "run_workflow": ("run_workflow",), "rerun": ("rerun",), "rollback": ("rollback",)}
# The members of the contract every forge has, by part (Forge's docstring): what conformance checks and what a forge
# that wraps another passes on (core.adoption `Kept`).
FORGE_CORE = ("events", "open_changes", "check", "comment")
FORGE_DECLARED = ("capabilities", "repos", "merges", "check_context", "check_kind", "app", "run_issue")
FORGE_DECLARED_READS = ("link", "files_url", "estimate", "usage", "unread_from")
GIT_WRITES = ("check", "comment", *(w for ws in FORGE_WRITES.values() for w in ws))     # every write a forge may make


@dataclass(frozen=True)
class Alert:
    """One alert as its source shows it. `key` is stable for as long as the alert means the same thing: its rule and the
    labels that tell its instances apart, never a time. `ended` is None while it fires."""
    key: str
    name: str
    severity: str = ""
    summary: str = ""
    labels: dict = field(default_factory=dict)
    links: list = field(default_factory=list)
    started: datetime | None = None         # when it began firing, when the source says
    ended: datetime | None = None           # when it stopped firing; None while it fires


@dataclass(frozen=True)
class Reading:
    """The alerts firing now, and how many rules the source evaluated to say so: a reading of 0 rules is empty, and an
    empty reading never counts as an alert having cleared."""
    alerts: list
    rules: int


@runtime_checkable
class Alerts(Protocol):
    """An alerting source: Grafana, Sentry or uptime probes. It reads, and a read that fails raises: a failed read
    is never an empty one. A source that sees only the moment it reads (a probe) sets `between = False`: its
    `cleared()` is always empty, and the conformance check expects that. A source that may resolve an alert where it
    fired sets `resolves = True` and offers `resolve(key) -> str` (how it resolved it; raises when it could not), which
    core.incidents calls once its incident closes as done (adapters/sentry.py)."""

    name: str

    def firing(self) -> Reading:
        """The alerts firing now, each once."""
        ...

    def cleared(self, since: datetime, until: datetime) -> list[Alert]:
        """The alerts that began firing and stopped again inside [since, until), oldest first: those a pass every few
        minutes never sees firing. Each with its `ended` set."""
        ...


@runtime_checkable
class Scheduler(Protocol):
    """Runs the schedule's jobs on their cadence: the default queue first (core.queue), Hatchet next, others later.
    Each job's last run is a ledger mark (core.queue `fire`), so a job runs once per due time whichever scheduler runs
    it."""

    name: str

    def start(self, jobs: Sequence[Job]) -> list[str]:
        """Take the schedule (`core.schedule.load`) and set each runnable job to run its command on its cadence. Return
        the names of the jobs it runs, in the schedule's order: never a `later` job, which has no command yet, or a
        `with` job, which its host's pass does."""
        ...

    def fire(self, job: str, due: datetime) -> str:
        """Run the job `job` once for the due time `due`: "done", "failed", or "skipped" when a run for that due time
        or a later one is on the ledger, finished or not. Raises ValueError for a job it does not run."""
        ...

    def runs(self) -> dict[str, Run]:
        """Each job's last run, by job name, as the ledger keeps it: a run with no finish is still running or was
        left half-done."""
        ...

    def serve(self) -> None:
        """Run the jobs until stopped. Blocks."""
        ...


class BoxLost(RuntimeError):
    """The test box a call was for is gone: deleted outside Mandately, its machine failed, or its startup script failed
    (the cloud deletes that box). Nothing ran on it."""


class NotReady(RuntimeError):
    """The test box is still starting: its machine is booting, or its startup script has not finished. Nothing ran on
    it; ask again on a later pass."""


@dataclass(frozen=True)
class Ran:
    """What a script did on a test box."""

    exit: int                   # its exit code; 124 when it was stopped at its timeout
    output: str                 # what it wrote, standard output and standard error together


@runtime_checkable
class Cloud(Protocol):
    """Where test boxes run: a team's own cloud account (Hetzner first). Each box is one machine for one change; the
    Minter (core.minter) starts it, checks the change on it and deletes it. A person's own box (core.personal) is one
    machine a person keeps: the Minter makes it, stops it outside its hours and starts it again, and never deletes it.
    Paths on a box are relative to its work folder, where every script runs.

    Every call returns in seconds: the watch runs the Minter each minute, so nothing waits for a box. `create` returns
    before the box has booted, and the Minter starts each long step detached with a short `run`, then reads its result
    with `get` on a later pass.

    `create`, `run`, `put`, `stop`, `start` and `delete` raise WritesOff until the `cloud:` section of connections.yml
    says `writes: true`, and NotAllowed when the account refuses them. A call about a box that is gone raises BoxLost;
    one about a box still starting raises NotReady, and so does `run`, `put`, `files` or `get` on a stopped box."""

    name: str

    def create(self, name: str, startup: str, labels: Mapping[str, str]) -> str:
        """Ask for a box called `name`, with `labels`, that runs the shell script `startup` once as root when it boots,
        and return its id as soon as the cloud has it: before the box has booted. Until it has booted and `startup`
        finished, `run`, `put`, `files` and `get` raise NotReady. When `startup` failed, the cloud deletes the box,
        and they raise BoxLost with its output."""
        ...

    def run(self, box: str, script: str, timeout: int) -> Ran:
        """Run the shell script `script` in the box's work folder, with standard input closed, and stop it after
        `timeout` seconds. A process the script starts in a session of its own (`setsid`) and with its output away
        from the script's keeps running after `run` returns."""
        ...

    def put(self, box: str, archive: bytes | BinaryIO, into: str) -> None:
        """Unpack the tar archive `archive` into the folder `into`, replacing what was there. `archive` is its bytes, or
        a binary file holding it, read from its start as it goes to the box, never whole into memory (STK-3042 B33: a
        commit's files can be gigabytes); the caller closes the file."""
        ...

    def files(self, box: str, folder: str) -> dict[str, int]:
        """The files in `folder`, by their path in it: each file's size in bytes, and none of its bytes. {} when the
        folder is not there. What the Minter reads first, to fetch only the files a verdict can carry (STK-4281)."""
        ...

    def get(self, box: str, folder: str, most: int, only: Collection[str] | None = None) -> dict[str, bytes | None]:
        """The files in `folder`, by their path in it: each file's bytes, or None for one over `most` bytes, which is
        named and not fetched. With `only`, just those of its files that `only` names, and nothing else is fetched. {}
        when the folder is not there."""
        ...

    def stop(self, box: str) -> None:
        """Stop the box and keep its disk, so `start` brings it back as it was. A box stopping or stopped already counts
        as stopped; one still booting raises NotReady, to be stopped on a later pass."""
        ...

    def start(self, box: str) -> None:
        """Start a stopped box again, with its disk as it was, and return before it has booted: until then `run`,
        `put`, `files` and `get` raise NotReady. A box running or starting already counts as started; one still stopping
        raises NotReady, to be started on a later pass."""
        ...

    def delete(self, box: str) -> None:
        """Delete the box. A box that is gone already counts as deleted."""
        ...

    def boxes(self, labels: Mapping[str, str]) -> list[dict]:
        """Every box carrying all of `labels`, each as {id, name, labels, created}, `created` a timezone-aware datetime:
        how the Minter finds boxes left over from before a restart."""
        ...

    # Optional: machine(ref) -> {id, name, state, address} | None, the machine `ref` names by its id or its name (a
    # person's own, made by hand: people.yml `boxes` `machine`), its address where SSH reaches it; None when the
    # account has none, ValueError when several carry the name. core.personal starts and stops it, never more.
    #
    # Optional, for a team's host box (people.yml `boxes`, kind `mac_host`, core.personal): a machine that runs only on
    # a dedicated host (a Mac), the host billed from its allocation whether the machine runs or not. AWS has them:
    #   hosts(labels) -> [{id, state, type, zone, allocated, machines, labels}]: every host carrying all of `labels`
    #       that is not released, oldest first; `allocated` a timezone-aware datetime, `machines` the ids on it
    #   check_host(image, zone) -> the image's own id: reads only, before a host is allocated, so nothing is paid for
    #       what cannot start; Missing naming what is not there (no image `image` names, no network for `zone`)
    #   allocate_host(type, zone, labels) -> its id; NotAllowed past the account's host quota
    #   run_on_host(host, name, image, type, zone, labels) -> the machine's id, from `image` (the cloud's own way to
    #       name one), in the host's `zone`, with no startup script; NotReady while the host takes no machine yet
    #   release_host(id): NotReady while the cloud does not release it yet (a machine on it still being removed, its
    #       minimum not over); a host the cloud no longer has counts as released
    # Its machine is read with `machine` and removed with `delete`. Each write raises WritesOff as the others do.


# --- machines (STK-3010) -------------------------------------------------------------------------------------------
# The labels every machine carries beside the Minter's own: its cost tag, which the cloud's bill groups the test boxes
# by, and its `until`, the time past which the Minter deletes it. Each is a label (Hetzner), a tag (AWS, Azure). KEEP,
# `true`, marks a person's own box (core.personal): never deleted by the Minter's sweep, and on AWS one that powers
# itself off stops and keeps its disk. Its `until` is when its first stretch of hours ends, which nothing deletes it by.
COST, UNTIL, KEEP = "mandately-cost", "mandately-until", "mandately-keep"
STARTING, RUNNING, STOPPING, STOPPED, GONE = "starting", "running", "stopping", "stopped", "gone"
# A label key or value every cloud takes as it is (Hetzner's rule is the narrowest): letters, digits, `-`, `_` and
# `.`, starting and ending with a letter or a digit, at most 63 characters.
LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,61}[A-Za-z0-9])?")
STAMP = "%Y%m%dT%H%M%SZ"        # an `until` as a label: UTC, to the second, ISO 8601's basic form


def stamp(at: datetime) -> str:
    """`at` as the value of an UNTIL label, such as 20261207T110000Z."""
    return at.astimezone(timezone.utc).strftime(STAMP)


def until_of(labels: Mapping[str, str] | None) -> datetime | None:
    """The time an UNTIL label holds; None without one, or with one that is not a `stamp`."""
    try:
        return datetime.strptime(str((labels or {}).get(UNTIL) or ""), STAMP).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def tags(labels: Mapping[str, str]) -> dict[str, str]:
    """The labels a machine is made with, checked: the cost tag and an `until` among them, and each key and value one
    every cloud takes. Raises ValueError naming the first that is not, before anything is asked of a cloud."""
    out = {str(k): str(v) for k, v in labels.items()}
    for k, v in out.items():
        if not LABEL.fullmatch(k) or not LABEL.fullmatch(v):
            raise ValueError(f"the label {k}={v} is not one every cloud takes: letters, digits, '-', '_' and '.', "
                             "starting and ending with a letter or a digit, at most 63 characters")
    if COST not in out:
        raise ValueError(f"a machine carries its cost tag, the label {COST}")
    if until_of(out) is None:
        raise ValueError(f"a machine carries its until, the label {UNTIL}, as a time such as 20261207T110000Z")
    return out


@dataclass(frozen=True)
class Machine:
    """One machine in a cloud account, as `Machines` reads it."""

    id: str                     # the cloud's own id for it
    name: str
    labels: Mapping[str, str]
    created: datetime           # timezone-aware
    state: str                  # STARTING (asked for, booting or starting again), RUNNING, STOPPING, STOPPED (its
    #                             disk kept), or GONE (being deleted)
    address: str | None = None  # where SSH reaches it, once the cloud has given it one

    @property
    def cost(self) -> str | None:
        return self.labels.get(COST)

    @property
    def until(self) -> datetime | None:
        return until_of(self.labels)


@runtime_checkable
class Machines(Protocol):
    """A cloud account's machines: make one, read one, list them, stop and start one, delete one. Hetzner, AWS and
    Azure ship (`hetzner.py`, `aws.py`, `azure.py`); `machines.MachineCloud` makes any of them the `Cloud` the Minter uses, and
    reaches each machine over SSH. Every machine carries labels, among them its cost tag (COST) and its `until`
    (UNTIL), so the Minter's box rows are the same whichever cloud made the box.

    Every call returns in seconds: `make` and `start` return before the machine has booted. `make`, `stop`, `start`
    and `delete` raise WritesOff until writes are on (`writes`), and NotAllowed when the account refuses them, an
    account limit included. A read that fails raises: a failed read is never an empty one."""

    name: str
    writes: bool

    def make(self, name: str, user_data: str, labels: Mapping[str, str], key: str) -> str:
        """Ask for a machine called `name`, with `labels` (checked by `tags` first: without the cost tag or an
        `until` it raises ValueError and asks nothing), that runs the shell script `user_data` once as root at its
        first boot, and that root may reach over SSH with the public key `key`. Return its id as soon as the cloud has
        one: before it has booted. A machine made with KEEP stops when it powers itself off, and keeps its disk."""
        ...

    def machine(self, id: str) -> Machine | None:
        """The machine with this id; None when the cloud has none. One being deleted is GONE."""
        ...

    def machines(self, labels: Mapping[str, str]) -> list[Machine]:
        """Every machine carrying all of `labels` that is not GONE, oldest first."""
        ...

    def stop(self, id: str) -> None:
        """Stop the RUNNING machine and keep its disk (and on Azure free its compute: deallocated), so `start` brings
        it back as it was. Asked only of a RUNNING machine (machines.MachineCloud reads the state first)."""
        ...

    def start(self, id: str) -> None:
        """Start the STOPPED machine again. Asked only of a STOPPED machine."""
        ...

    def delete(self, id: str) -> None:
        """Delete the machine, with its disk and its addresses. One that is gone already counts as deleted."""
        ...


# --- spend (STK-2981) ----------------------------------------------------------------------------------------------
RESETS = ("daily", "weekly", "monthly")     # when a key's limit starts again; None: never


@dataclass(frozen=True)
class Bill:
    """What one key spent in one period, as the provider bills it: a UTC day where the provider reports days (the
    source's `period` is "day"), else the period it knows (OpenRouter: the UTC month so far). A later read of the same
    key and period gives its amount again, never a second bill. `limit` and `reset` are the key's spending limit as the
    provider holds it now. `parts` holds the measures the provider gives beside the cost, by name (GitHub's minutes and
    gross before the free minutes, AWS's usage before credits and its Bedrock part), never another bill. From a source
    that gives estimates (`estimates = True`), it is what the team measured itself, and `cost` is None for a measure
    with no price (CI's jobs, by their `parts`)."""
    key: str                    # the key (or project) billed, as the connection's `budgets` name it
    since: datetime             # the period, timezone-aware: [since, until)
    until: datetime
    cost: float | None          # in `currency`; None only from an estimates source, for a measure with no price
    currency: str               # ISO 4217, such as USD
    limit: float | None = None  # the key's spending limit, in `currency`; None when it has none
    reset: str | None = None    # when that limit starts again: one of RESETS, or None for never
    parts: Mapping[str, float] | None = None    # the measures beside the cost, by name; None when it gives none


def utc_days(since: datetime, until: datetime) -> list[tuple[datetime, datetime]]:
    """The UTC days that start inside [since, until), each as [its first moment, the next day's or `until`): the
    periods of a source with `period = "day"`."""
    day = since.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if day < since:
        day += timedelta(days=1)
    out = []
    while day < until:
        out.append((day, min(day + timedelta(days=1), until)))
        day += timedelta(days=1)
    return out


@runtime_checkable
class Spend(Protocol):
    """A provider's bill and limits: OpenRouter first, then the bills of the tools a team runs on (GitHub Actions, AWS,
    Hetzner, STK-3008) and the model gateways, Portkey, LiteLLM, Azure OpenAI and Anthropic (STK-3011). The core
    (core.spend) writes every bill `usage` returns as a `spend` row in its currency, which a budget counts when it names
    the key in prices.yml's currency (STK-3615), and lowers a named key's limit to the budget's month cap. Reading needs no writes; `set_limit` raises WritesOff until the `spend:` section of
    connections.yml says `writes: true`.

    Not every provider holds a limit Mandately may set: Hetzner has no spending limit, an AWS account none that stops a
    key, Azure none that stops a resource, and the Anthropic Admin API cannot set a workspace's. Such a source says so
    with `limits = False`, read with getattr, so a source without it still conforms (True). Then `set_limit` raises
    NotImplementedError before any write, whatever `writes` says, its bills carry no `limit` and no `reset`, and a cap
    on its budget shows on health and asks the owner; nothing at the provider stops the spend. A provider that holds
    whole amounts only says so with `limit_step` (Portkey: 1, whole dollars): its `set_limit` sets the step at or below
    the amount, never above.

    A provider that reports days says so with `period = "day"`, read with getattr (else "month"): its `usage` gives one
    bill per key and UTC day, today's so far, and a budget's month is the sum of its days. One whose past days are
    priced at today's prices (Hetzner's estimate, from today's inventory) says `reprices = True` too: the core writes
    each whole day once, so a resource deleted since never takes a day back.

    A provider that charges for each read counts its requests in `requests`, a dict of counts by period name (AWS Cost
    Explorer: by UTC day and month), read with getattr. The core keeps it on the ledger, a mark per connection, and
    gives it back before each read, so a cap on reads holds across a restart.

    A source of estimates, never a bill, says `estimates = True` (STK-3601: a product's own logged AI cost, the CI jobs
    a team ran), with empty `budgets` and `limits = False`: the core writes its bills as estimate rows no budget
    counts, whether or not prices.yml caps anything. One whose past days never change says `final = True` too, gives
    whole UTC days only, and is read from the day after the newest it gave, so a day costs one read."""

    name: str
    budgets: Mapping[str, str]      # a budget -> the key whose bill it counts and whose limit takes its month cap;
                                    # a budget not in prices.yml `caps` is read and recorded, counted by no cap

    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        """Every key's bill for the periods that start inside [since, until) the provider can say, each key and period
        once: each UTC day for a source with `period = "day"`. A read that fails raises: a failed read is never an
        empty one."""
        ...

    def set_limit(self, key: str, amount: float) -> float:
        """Set `key`'s spending limit to `amount` in the provider's currency, starting again each UTC month, and return
        the limit the provider now holds. Raises ValueError, before any write, for a key the provider does not have."""


@dataclass(frozen=True)
class ToolCall:
    """One tool call an agent asks a person to allow before it runs, in HumanLayer's shape (`FunctionCall`)."""

    run: str                        # the agent run that asks (HumanLayer's run_id)
    call: str                       # this request's own id, one per call (call_id)
    fn: str                         # the tool the agent would call (spec.fn)
    kwargs: dict                    # its arguments, exactly as it would call it (spec.kwargs)
    unit: str | None = None         # the board unit the run works on, when it names one
    reject_options: tuple = ()      # names of the ways to say no a person may pick (spec.reject_options)

    @property
    def digest(self) -> str:
        """SHA-256 over the call, its tool and arguments as sorted compact JSON: what an answer is bound to."""
        return hashlib.sha256(json.dumps({"fn": self.fn, "kwargs": self.kwargs}, sort_keys=True,
                                         separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class Answer:
    """Where one tool call stands, in HumanLayer's shape (`FunctionCallStatus`). `approved` is None until a person
    answers; a no carries its `comment`."""

    call: str                       # the ToolCall's id
    digest: str                     # the ToolCall's digest: the call this answer is for
    approved: bool | None = None
    requested_at: datetime | None = None
    responded_at: datetime | None = None
    comment: str | None = None
    reject_option: str | None = None    # which of the call's reject_options the person picked (reject_option_name)
    by: str | None = None           # who answered, an actor id the source emits


def allows(answer: Answer | None, call: ToolCall) -> bool:
    """May the agent make `call` now? Only on a yes given for this exact call: no answer, a no, or a yes for other
    arguments is a no."""
    return (answer is not None and answer.approved is True and answer.call == call.call
            and answer.digest == call.digest)


@runtime_checkable
class Approvals(Protocol):
    """Where a person allows or refuses one tool call: HumanLayer first, a team's own channel later."""

    name: str

    def request(self, call: ToolCall) -> Answer:
        """Put `call` before a person and return where it stands. Asking again for a call id already asked, with the
        same digest, returns where that one stands and asks nobody twice; with another digest it raises ValueError,
        before any write: one id is one call. Raises WritesOff until writes are on."""
        ...

    def answer(self, call: str) -> Answer | None:
        """Where the call with id `call` stands now; None for an id never asked."""
        ...


# --- notices to a team chat (STK-3037) -----------------------------------------------------------------------------
# What a notice is about: an ask that waits for a person, an incident opened or resolved, the watch or a scheduled job
# silent past its limit, a job that keeps failing, one that ran and had nothing to do, what a job says itself, the
# watch's passes longer than its cadence, a budget past its cap, a spend connection that reads no bills (core.notify).
NOTICE_KINDS = ("ask", "incident.opened", "incident.resolved", "watch.silent", "watch.failing", "source.silent",
                "schedule.silent", "job.failed", "job.empty", "job.said", "pass.slow", "chain.broken", "budget.over_cap",
                "spend.silent", "stack.behind", "run.loop", "finding.digest")
NOTICE_MOST = 1500          # the characters of a notice's text a chat is sent; the rest is cut


class NoAnswer(RuntimeError):
    """A chat that gave no answer: the connection dropped, was refused or timed out. The notice may have arrived."""


@dataclass(frozen=True)
class Notice:
    """One thing a person must act on now, as a chat shows it. `key` is stable for as long as the fact is the same, so
    the core pushes it once."""
    key: str
    kind: str                   # one of NOTICE_KINDS
    text: str                   # what a person reads, one or two sentences
    ref: str | None = None      # the board unit it is about, such as ACME-12
    link: str | None = None     # where that unit opens on the board
    at: datetime | None = None  # for what a job says: when it last said it, so a rule's `every_h` can push it again
    to: str | None = None       # for an ask: the one person it waits for (people.yml), whose own quiet hours hold it;
                                # the chat still goes to the team, never to them alone


@runtime_checkable
class Notify(Protocol):
    """A team chat: Slack and Google Chat first. Each takes the address it posts to from a variable on the machine,
    never from a rules file, and never shows it: not in a message, an error or a log.

    `push` sends one message for the notice, with its text (cut at NOTICE_MOST) and its link back to the board, and
    returns once the chat took it. It raises WritesOff until the `notify:` section of connections.yml says `writes:
    true`, NoAnswer when the chat gave none, and any other error when the chat refused it. It is never retried inside
    the call; the core tries a failed notice again on its next pass, and after a NoAnswer pushes nothing more to that
    chat in the same pass, so a chat that is down costs a pass one wait."""

    name: str
    writes: bool

    def push(self, notice: Notice) -> None:
        """Send one message for `notice`."""
        ...


# --- the time outside calls take ------------------------------------------------------------------------------------
OUTSIDE: dict[str, list] = {}       # the host called -> [calls, seconds, unchanged] since this process started


def outside(where: str, seconds: float, unchanged: bool = False) -> None:
    """One call to a service outside (a board, a forge, a cloud) took `seconds`; `unchanged` when it was a conditional
    read the service answered "not modified" (304). adapters.http counts each request here, so the watch's pass can
    say how much of a step's time was spent waiting on which service, and how many of its calls changed nothing
    (core.passes)."""
    got = OUTSIDE.setdefault(where, [0, 0.0, 0])
    got[0] += 1
    got[1] += seconds
    got[2] += 1 if unchanged else 0
