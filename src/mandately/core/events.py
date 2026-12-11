# SPDX-License-Identifier: BUSL-1.1
"""The one shape every adapter turns its source into. The core reads only this.

An adapter maps its vendor's objects (a Multica issue, a GitHub pull request) to `Event`s. Keep `kind` to the
names below so the engine and the reports can rely on them; put anything vendor-specific in `data`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# The event kinds the core understands. An adapter may emit others; the engine records them and decides nothing.
BOARD_KINDS = (
    "issue.created",    # data: title, project, labels, impact (if the board carries it)
    "issue.status",     # data: from, to (the board's own status names)
    "issue.assigned",   # data: assignee, assignee_type
    "issue.comment",    # data: text (may be a command: release, go, ship)
)
GIT_KINDS = (
    "pr.opened",        # data: repo, number, title, branch, paths, issue (a board ref the PR names, if any)
    "pr.review",        # data: state (approved, changes_requested, commented)
    "pr.merged",        # data: repo, number, paths, merged_by, issue; on any pr. or push. kind, fixes_incident
                        # (the incident it fixes, as a `Fixes-Incident:` trailer names it) when the forge reads one
    "pr.closed",        # data: repo, number (closed without merge)
    "push.main",        # data: repo, sha, paths (a change that reached main without a pull request)
    "pr.comment",       # data: text (may be a command: go, hold), edited
    "pr.head",          # data: repo, number, sha, dated (an open pull request's head, at when it was pushed:
                        # `pushed` when the forge says, else `seen`, when a watch pass first saw it)
)
# Where a change's issue key was found (`issue_from`) when the change names its issue: its title, its branch, or the
# board's run its branch names (an agent's branch on Multica, STK-3065). A key only in the description (`body`) names
# it for the record and carries no class and no approval: anyone can write one there.
NAMES_ISSUE = ("title", "branch", "run")
# An agent's run, from a runner or a board's own runtime (Multica's daemon). Its unit is `<request>/runs/<job id>`.
RUN_KINDS = (
    "run.queued",       # data: job_id, request (the board unit it works on), agent, zone: made, and not started yet
    "run.started",      # data: job_id, request, agent, runner
    "run.refused",      # data: job_id, request, rule (refused before the agent started)
    "run.finished",     # data: job_id, request, agent, outcome (ok, failed, cancelled, timed_out), minutes, usage
)
# A step: one thing only a person can do, on their own machine (core.steps). Its unit is the board issue that holds it.
STEP_KINDS = (
    "step.opened",      # data: step_id, request, person (whose step it is), what, command, expected, reply, filed_by
    "step.closed",      # data: step_id, request, result (ok, failed, cancelled)
)   # and core.steps `UNMATCHED`, the reply word without the text `expect` names: recorded, and the step stays open;
#   and core.steps `PERSON`, its person set on the board since: its row names them, and the step stays where it is
ACTOR_TYPES = ("person", "agent", "bot")


def utc(dt: datetime) -> datetime:
    """Every time in the core is timezone-aware UTC."""
    if dt.tzinfo is None:
        raise ValueError("naive datetime: adapters must give timezone-aware times")
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class Actor:
    id: str                 # the source's own id or login
    name: str
    type: str = "person"    # one of ACTOR_TYPES

    def __post_init__(self) -> None:
        if self.type not in ACTOR_TYPES:
            raise ValueError(f"actor type {self.type!r} is not one of {ACTOR_TYPES}")


@dataclass(frozen=True)
class Event:
    source: str             # "board" or "git"
    kind: str               # one of BOARD_KINDS / GIT_KINDS, or the adapter's own
    at: datetime            # when it happened, UTC
    ref: str                # the unit it concerns: a board key ("WX-12") or "repo#123"
    actor: Actor
    data: dict = field(default_factory=dict)
    id: str = ""            # the source's event id when it has one (dedupe); else derived

    def __post_init__(self) -> None:
        if self.source not in ("board", "git"):
            raise ValueError(f"event source {self.source!r} must be 'board' or 'git'")
        object.__setattr__(self, "at", utc(self.at))
        if not self.id:
            object.__setattr__(self, "id", f"{self.source}:{self.kind}:{self.ref}:{self.at.isoformat()}")
