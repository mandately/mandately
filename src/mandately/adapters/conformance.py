# SPDX-License-Identifier: Apache-2.0
"""What every board and forge connection, every alerts source and every scheduler must do, as checks a test can run.

A connection passes when the checks return no problems:

    from mandately.adapters.conformance import check_board, check_forge
    assert check_board(MyBoard(..., transport=recorded), since, until) == []

Run it against recorded responses (a transport that serves them), never the live service, so the test is the same on
every machine. The checks read the window three times: whole, then split in two at its middle. Build the connection
with writes off: a write must then raise WritesOff. Test the writes themselves against recorded responses
too (tests/test_adapters.py shows how).

A board is checked by its contract (adapters/base.py `Board`): the core checks every board passes, then those of each
capability it declares in `capabilities`. A capability declared without one of its methods fails, naming both; each
write of a declared capability must refuse while writes are off (`CALLS`, one call each of base.py's `WRITES`). A
board that declares no capability passes on the core checks alone.

A forge is checked the same way by its own contract (adapters/base.py `Forge`): the core checks every forge passes, then
those of each capability it declares (`FORGE_CAPABILITIES`): each of its methods is there, and each of its writes
refuses while writes are off (`FORGE_CALLS`, one call each of base.py's `FORGE_WRITES`). A forge that declares no
capability passes on the core checks alone (STK-3707).

An alerts source passes when `check_alerts` returns no problems, given a window in which at least one alert fired and
cleared:

    from mandately.adapters.conformance import check_alerts
    assert check_alerts(MyAlerts(..., transport=recorded), since, until) == []

A scheduler passes when `check_scheduler` returns no problems. It is given a function that builds the scheduler on a
ledger and a command runner the check supplies, never a live service or a real command:

    from mandately.adapters.conformance import check_scheduler
    assert check_scheduler(lambda ledger, run: MyScheduler(ledger=ledger, run=run, client=fake)) == []

A cloud passes when `check_cloud` returns no problems. It is given a function that builds the cloud with writes off or
on, against a stand-in for the provider (a recorded transport, or boxes on this machine), never a live account: the
check starts, uses, stops, starts again and deletes boxes.

    from mandately.adapters.conformance import check_cloud
    assert check_cloud(lambda writes: MyCloud(writes=writes, transport=recorded)) == []

A cloud account's machines (base.Machines, which machines.MachineCloud makes a cloud) pass when `check_machines` returns
no problems. It is given a function that builds them with writes off or on against recorded responses: the check makes
a machine, reads and lists it with its cost tag and its `until`, stops it, starts it again, and deletes it.

    from mandately.adapters.conformance import check_machines
    assert check_machines(lambda writes: MyMachines(writes=writes, transport=recorded)) == []

A spend source passes when `check_spend` returns no problems. It is given a function that builds the source with writes
off or on against recorded responses, a window in which the provider billed `key`, and `key` itself: the check sets
that key's limit once, with writes on. A source with `limits = False` (no limit the provider holds) must refuse every
`set_limit` with NotImplementedError instead, and bill with no limit. A source whose provider holds whole amounts only
says so with `limit_step` (Portkey: 1, whole dollars), and must set the step at or below the amount asked.

    from mandately.adapters.conformance import check_spend
    assert check_spend(lambda writes: MySpend(writes=writes, transport=recorded), since, until, "agents") == []

An approvals source passes when `check_approvals` returns no problems. It is given a function that builds the source
with writes off or on, against a stand-in for the service, and one that plays the person answering a call there:

    from mandately.adapters.conformance import check_approvals
    assert check_approvals(lambda writes: MyApprovals(writes=writes, transport=recorded), recorded.respond) == []

A team chat passes when `check_notify` returns no problems. It is given a function that builds the chat with writes off
or on against a stand-in for its webhook, which answers with an error when `fails` is true; a function that gives what
the stand-in was sent, as decoded JSON bodies, in order; and the webhook's address, which no error may show:

    from mandately.adapters.conformance import check_notify
    assert check_notify(lambda writes, fails: MyChat(writes=writes, transport=hook.answer(fails)), hook.sent, URL) == []
"""
from __future__ import annotations

import dataclasses
import inspect
import io
import json
import math
import operator
import tarfile
import tempfile
import time
from datetime import datetime, timedelta, timezone
from typing import Callable

from mandately.adapters.base import (CAPABILITIES, CORE, COST, DECLARED, DECLARED_READS, FORGE_CAPABILITIES,
                                      FORGE_CORE, FORGE_DECLARED, FORGE_DECLARED_READS, GONE, NOTICE_MOST, RESETS,
                                      RUNNING, STARTING, STOPPED, STOPPING, UNTIL, Alert, Alerts, Answer, Approvals,
                                      Bill, Board, BoxLost, Cloud, Forge, Machine, Machines, Notice, Notify, NotReady,
                                      Ran, Reading, Scheduler, Spend, ToolCall, WritesOff, allows, methods, offers,
                                      stamp)
from mandately.core.events import BOARD_KINDS, GIT_KINDS, Actor, Event

# The data each core kind must carry: the engine and the metrics read these keys.
REQUIRED = {
    "issue.created": ("title",),
    "issue.status": ("from", "to"),
    "issue.assigned": ("assignee", "assignee_type"),
    "issue.comment": ("text", "edited"),
    "pr.opened": ("repo", "number", "paths", "author", "author_type"),
    "pr.review": ("state", "commit_id"),
    "pr.head": ("repo", "number", "sha"),
    "pr.comment": ("text", "edited"),
    "pr.merged": ("repo", "number", "paths", "merged_by", "head", "author", "author_type"),
    "pr.closed": ("repo", "number"),
    "push.main": ("repo", "sha", "paths", "author", "author_type"),
    "deploy.finished": ("repo", "environment", "sha", "state", "via"),
    "change.reverted": ("repo", "by", "by_sha"),
    "run.queued": ("job_id", "request", "agent"),
    "run.started": ("job_id", "request", "agent"),
    "run.finished": ("job_id", "request", "agent", "outcome", "minutes", "usage"),
}
AUTHOR_TYPES = ("person", "agent", "bot")
# Where a pr.head's time came from, when the forge says (`dated`): the push that made it the head, or a pass seeing it.
HEAD_DATED = ("pushed", "seen")


def check_board(board, since: datetime, until: datetime) -> list[str]:
    """Problems with a board connection; empty when it conforms. The core checks every board passes, then, for each
    capability the board declares in `capabilities` (adapters/base.py `CAPABILITIES`), that capability's: each of its
    methods is there, each of its writes refuses while writes are off (`CALLS`), and its reads give their shapes."""
    out = _contract(board)
    if out:
        return out
    out += _check_events(board, "board", BOARD_KINDS, since, until)
    out += _history(board, since, until)
    if not isinstance(board.open_steps("nobody@example.org", closed=()), list):
        out.append("open_steps(person, closed) must return a list of the person's open steps")
    if board.current_run("X-1", {}) is not None:
        out.append("current_run() in a process no board runtime started must be None")
    people = board.people()
    if not isinstance(people, list) or not all(isinstance(a, Actor) for a in people):
        out.append("people() must return a list of core.events.Actor")
    out += _link(board, "X-1")
    out += _writes_off(board, lambda: board.comment("X-1", "text"), "comment")
    out += _issue(board, since, until)
    if board.children("NO-SUCH-UNIT-0") != []:
        out.append("children() of an issue the board does not have must be empty")
    for name in sorted(board.capabilities):
        out += _writes(board, name)
    if offers(board, "issues") and board.comment_images("NO-SUCH-UNIT-0", until, 1, 1):
        out.append("comment_images() of an issue the board does not have must be None")
    if offers(board, "runs"):
        out += _queued_runs(board)
        out += _run_ends(board, since, until)
    return out


_NONE = object()


def _lacks(src, name: str, method: bool = False) -> bool:
    """Whether `src` lacks `name` (a method, when `method`), read without calling a property, which may read the
    service. A required method only the Protocol's own stub gives (a board that subclasses Board, or a forge that
    subclasses Forge, and never wrote it) is lacking too."""
    found = inspect.getattr_static(src, name, _NONE)
    if found is _NONE or (name in CORE and found is vars(Board).get(name)) or \
            (name in FORGE_CORE and found is vars(Forge).get(name)):
        return True
    return method and not callable(found)


def _contract(board) -> list[str]:
    """The members every board has (adapters/base.py `Board`), and each method of every capability it declares."""
    return _parts(board, "Board", CORE, DECLARED, DECLARED_READS, CAPABILITIES, "CAPABILITIES")


def _parts(src, contract: str, core: tuple, declared: tuple, reads: tuple, table: dict, named: str) -> list[str]:
    """The members every connection of `contract` has (its core, its declared members and reads), and each method of
    every capability it declares from `table` (adapters/base.py `named`)."""
    missing = [n for n in ("name", "writes", *declared) if _lacks(src, n)] + \
        [n for n in (*core, *reads) if _lacks(src, n, method=True)]
    if missing:
        return [f"lacks {', '.join(missing)} of the {contract} contract (adapters/base.py): a {contract.lower()} "
                f"subclasses {contract}, which gives each declared member its default"]
    out = []
    if not isinstance(src.writes, bool):
        out.append(f"`writes` is true or false, not {src.writes!r}")
    caps = src.capabilities
    if not isinstance(caps, (set, frozenset)):
        return out + [f"`capabilities` is a set of the capability names it offers (adapters/base.py `{named}`)"]
    out += [f"declares the capability {c!r}, which the {contract} contract has not: one of {', '.join(table)}"
            for c in sorted(set(caps) - set(table))]
    for name in sorted(set(caps) & set(table)):
        lacking = [m for m in methods(name) if _lacks(src, m, method=True)]
        if lacking:
            out.append(f"declares the capability {name!r} but lacks {', '.join(f'{m}()' for m in lacking)}")
    return out


# One call of each write of each capability (base.py `WRITES`), with arguments that name nothing on the board: with
# writes off, each must refuse (WritesOff) before it reads or writes anything.
CALLS = {
    "issues": {"file_issue": ("Title", "Text"), "file_step": ("X-1", "nobody@example.org", "Title", "Text"),
               "set_metadata": ("X-1", {"key": "value"}), "close_issue": ("X-1",), "close_step": ("X-1",),
               "move_issue": ("X-1", "todo"), "reopen": ("X-1", "nobody@example.org"),
               "set_description": ("X-1", "Text"), "resolve_comment": ("comment-1",),
               "comment_files": ("X-1", "Text", {"a.txt": b"a"}), "reply": ("X-1", "comment-1", "Text")},
    "projects": {"set_project_block": ("Project", "## Outcomes")},
    "runs": {"wake": ("X-1", "agent-1", "Text"), "assign": ("X-1", "agent-1"), "cancel_run": ("X-1", "run-1"),
             "rerun": ("X-1", "run-1")},
    "inbox": {"archive": ("row-1",), "unsubscribe": ("X-1", "nobody@example.org"),
              "unassign": ("X-1", "nobody@example.org")},
    "agents": {"update_agent": ("agent-1",), "create_agent": ("Agent", "runtime-1"),
               "put_skill": ("skill", "Text", "Text", {}, {}), "add_repositories": (["https://example.org/o/r"],),
               "add_mcp_server": ("server", {}), "give_mcp_server": ("agent-1", "server-1")},
    "stream": {},
    "set_project": {"set_project": ("X-1", "Project")},
}


def _writes(src, name: str, calls: dict = CALLS) -> list[str]:
    """Each write of the capability `name` (its one call in `calls`, a board's by default) refuses while writes are
    off, as `comment` does."""
    out = []
    for write, args in calls.get(name, {}).items():
        out += _writes_off(src, lambda call=operator.methodcaller(write, *args): call(src), write)
    return out


ISSUE_MARKS = ("metadata", "parent", "start_date")     # what the waits read of an issue (core.watch `MARKS`, `above`)


def _issue(board, since: datetime, until: datetime) -> list[str]:
    """`issue(ref)` gives, for an issue the window shows, one `issue.edited` of that issue with the marks every event
    of it carries and an id no event of the window has, so the ledger records it once; and None for an issue it does
    not have."""
    seen = list(board.events(since, until))
    ref = next((e.ref for e in seen if e.kind.startswith("issue.")), None)
    out = []
    if ref is not None:
        got = board.issue(ref)
        if not isinstance(got, Event) or got.kind != "issue.edited" or got.ref != ref or got.source != "board":
            return [f"issue({ref!r}) must return the issue.edited core.events.Event of {ref}"]
        missing = [k for k in ISSUE_MARKS if k not in got.data]
        if missing:
            out.append(f"issue({ref!r}) lacks {', '.join(missing)}, which every event of an issue carries")
        if got.id in {e.id for e in seen}:
            out.append(f"issue({ref!r}) has the id of an event the window showed: the ledger would drop it")
    if board.issue("NO-SUCH-UNIT-0") is not None:
        out.append("issue() of an issue the board does not have must be None")
    return out


QUEUED_RUN = ("id", "ref", "agent", "status")       # what a `pause` or `stop` reads of a run not started (core.control)


def _queued_runs(board) -> list[str]:
    """A board with `runs` returns its runs not started yet, each with QUEUED_RUN (its writes `cancel_run` and `rerun`
    are `_writes`')."""
    runs = board.queued_runs()
    if not isinstance(runs, list) or not all(isinstance(r, dict) for r in runs):
        return ["queued_runs() must return a list of dicts"]
    return [f"queued_runs() lacks {k!r} on a run" for k in QUEUED_RUN if any(k not in r for r in runs)]


def _run_ends(board, since: datetime, until: datetime) -> list[str]:
    """A board with `runs` gives, for the runs the window showed, each end the window showed and no other event: the
    same `run.finished`, by its id, so the ledger records an end once however it was read. Nothing for a run it does
    not have."""
    seen = list(board.events(since, until))
    units = sorted({e.ref for e in seen if e.kind.startswith("run.")})
    ends = board.run_ends(units)
    if not isinstance(ends, list) or not all(isinstance(e, Event) for e in ends):
        return ["run_ends() must return a list of core.events.Event"]
    out = []
    if any(e.kind != "run.finished" or e.ref not in units for e in ends):
        out.append("run_ends() returned an event that is not the end of a run it was asked for")
    missing = {e.id for e in seen if e.kind == "run.finished"} - {e.id for e in ends}
    if missing:
        out.append(f"run_ends() lacks ends the window showed, by their ids: {sorted(missing)[:3]}")
    if board.run_ends(["NO-SUCH-UNIT-0/runs/none"]) != []:
        out.append("run_ends() of a run the board does not have must be empty")
    return out


def _history(board, since: datetime, until: datetime) -> list[str]:
    """`history(ref)` of a unit the window shows: that unit's events only, oldest first, at least those in the
    window; and nothing for a unit the board does not have."""
    seen = list(board.events(since, until))
    if not seen:
        return []
    ref = seen[0].ref
    hist = board.history(ref)
    out = []
    if not isinstance(hist, list) or not all(isinstance(e, Event) for e in hist):
        return ["history() must return a list of core.events.Event"]
    if any(e.ref != ref for e in hist):
        out.append(f"history({ref!r}) returned events of other units")
    if [e.at for e in hist] != sorted(e.at for e in hist):
        out.append(f"history({ref!r}) is not oldest first")
    missing = {e.id for e in seen if e.ref == ref} - {e.id for e in hist}
    if missing:
        out.append(f"history({ref!r}) lacks events the window showed: {sorted(missing)[:3]}")
    if board.history("NO-SUCH-UNIT-0") != []:
        out.append("history() of a unit the board does not have must be empty")
    return out


def check_forge(forge, since: datetime, until: datetime) -> list[str]:
    """Problems with a forge connection; empty when it conforms. The core checks every forge passes, then, for each
    capability the forge declares in `capabilities` (adapters/base.py `FORGE_CAPABILITIES`), that capability's: each of
    its methods is there, and each of its writes refuses while writes are off (`FORGE_CALLS`)."""
    out = _parts(forge, "Forge", FORGE_CORE, FORGE_DECLARED, FORGE_DECLARED_READS, FORGE_CAPABILITIES,
                 "FORGE_CAPABILITIES")
    if out:
        return out
    if isinstance(forge.repos, str) or not all(isinstance(r, str) for r in forge.repos):
        out.append('`repos` is a list of the repositories the connection names ("owner/name")')
    out += _check_events(forge, "git", GIT_KINDS, since, until)
    out += _open_changes(forge)
    out += _writes_off(forge, lambda: forge.check("o/r", SHA0, "success", "text"), "check")
    out += _link(forge, "o/r#1")
    url = forge.files_url("o/r#1")
    if url is not None and not isinstance(url, str):
        out.append("files_url() must return the address of a change's diff as text, or None")
    out += _writes_off(forge, lambda: forge.comment("o/r#1", "text"), "comment")
    for name in sorted(forge.capabilities):
        out += _writes(forge, name, FORGE_CALLS)
    return out


# One call of each write of each forge capability (base.py `FORGE_WRITES`), with arguments that name nothing on the
# forge: with writes off, each must refuse (WritesOff) before it reads or writes anything.
SHA0 = "0" * 40
FORGE_CALLS = {
    "propose": {"propose": ("o/r", "a.txt", "text", "Title", "Text", "mandately/conformance")},
    "propose_files": {"propose_files": ("o/r", {"a.txt": "text"}, "Title", "Text", "mandately/conformance")},
    "land": {"land": ("o/r", "X-1", SHA0, "/nonexistent", "Title", "Text")},
    "merge": {"merge": ("o/r", 1, SHA0), "update_branch": ("o/r", 1, SHA0)},
    "update_echoes": {"update_echoes": ("o/r", 1, SHA0, ["a.txt"])},
    "rerun_failed": {"rerun_failed": ("o/r", 1)},
    "deploy": {"deploy": ("o/r", SHA0)},
    "run_workflow": {"run_workflow": ("o/r", "check.yml")},
    "rerun": {"rerun": ("o/r", 1, ["job"])},
    "rollback": {"rollback": ("o/r", SHA0)},
}


# What the merge check needs of each open change (core.gate.merge_check, then Forge.check on its head commit).
OPEN_CHANGE = ("ref", "repo", "number", "sha", "paths", "issue", "issue_from", "author")


def _open_changes(forge) -> list[str]:
    out: list[str] = []
    changes = forge.open_changes()
    if not isinstance(changes, list):
        return ["open_changes() must return a list"]
    for c in changes:
        missing = [k for k in OPEN_CHANGE if not isinstance(c, dict) or k not in c]
        if missing:
            out.append(f"open change {c.get('ref') if isinstance(c, dict) else c!r}: lacks {', '.join(missing)}")
            continue
        if not isinstance(c["author"], Actor):
            out.append(f"open change {c['ref']}: author must be a core.events.Actor")
        if not c["sha"]:
            out.append(f"open change {c['ref']}: no head commit sha, so the merge check has nowhere to go")
    return out


def _check_events(src, source: str, kinds: tuple, since: datetime, until: datetime) -> list[str]:
    out: list[str] = []
    if not isinstance(getattr(src, "name", None), str) or not src.name:
        out.append("`name` must be a non-empty string")
    whole = list(src.events(since, until))
    if not whole:
        out.append("read no events: give the check a window with something in it")
    for e in whole:
        where = f"{e.kind} {e.ref} ({e.id})" if isinstance(e, Event) else repr(e)
        if not isinstance(e, Event):
            out.append(f"{where}: not a core.events.Event")
            continue
        if e.source != source:
            out.append(f"{where}: source {e.source!r}, expected {source!r}")
        if not since <= e.at < until:
            out.append(f"{where}: at {e.at.isoformat()} is outside [{since.isoformat()}, {until.isoformat()})")
        if "." not in e.kind:
            out.append(f"{where}: an adapter's own kind is named <noun>.<verb>")
        missing = [k for k in REQUIRED.get(e.kind, ()) if k not in e.data]
        if missing:
            out.append(f"{where}: data lacks {', '.join(missing)}")
        if e.kind in kinds and "author_type" in e.data and e.data["author_type"] not in AUTHOR_TYPES:
            out.append(f"{where}: author_type {e.data['author_type']!r} is not one of {AUTHOR_TYPES}")
        if e.kind == "pr.head" and "dated" in e.data and e.data["dated"] not in HEAD_DATED:
            out.append(f"{where}: dated {e.data['dated']!r} is not one of {HEAD_DATED}")
        if e.id.startswith(f"{e.source}:{e.kind}:"):
            out.append(f"{where}: no source id; give each event the source's own id, so a re-read is recognised")
    if [e.at for e in whole] != sorted(e.at for e in whole):
        out.append("events are not oldest first")
    ids = [e.id for e in whole]
    if len(ids) != len(set(ids)):
        out.append("an event id repeats within one read")
    if [e.id for e in src.events(since, until)] != ids:
        out.append("a second read of the same window gave other events")
    mid = since + (until - since) / 2
    halves = [e.id for e in src.events(since, mid)] + [e.id for e in src.events(mid, until)]
    if sorted(halves) != sorted(ids):
        lost, extra = set(ids) - set(halves), set(halves) - set(ids)
        out.append(f"the window split in two reads differently: {len(lost)} lost, {len(extra)} extra at the edge")
    return out


def _link(src, ref: str) -> list[str]:
    """A connection's `link(ref)` (a board's, and a forge's optional one) returns text (the link, or `ref` itself when
    it is none of its own), and a board's `signature` is one line of text or None."""
    out = []
    if not _lacks(src, "link", method=True) and not isinstance(src.link(ref), str):
        out.append("link() must return the markdown link as text, or the reference itself when it is none of this "
                   "connection's")
    sig = None if _lacks(src, "signature") else src.signature
    if sig is not None and (not isinstance(sig, str) or "\n" in sig):
        out.append("`signature` is one line of text, or None")
    return out


def _writes_off(src, call, what: str) -> list[str]:
    """A connection made without `writes: true` must refuse to write: WritesOff, or NotImplementedError when it cannot
    write at all."""
    if getattr(src, "writes", False):
        return [f"build the connection with writes off for this check: {what}() would write"]
    try:
        call()
    except (WritesOff, NotImplementedError):
        return []
    except Exception as e:             # noqa: BLE001 - any other failure is the finding
        return [f"{what}() must raise WritesOff while writes are off, raised {type(e).__name__}"]
    return [f"{what}() wrote while writes are off; it must raise WritesOff until `writes: true`"]


# --- alerts sources ----------------------------------------------------------------------------------------------
def check_alerts(source, since: datetime, until: datetime) -> list[str]:
    """Problems with an alerts source; empty when it conforms."""
    out = [] if isinstance(source, Alerts) else ["does not implement the Alerts contract (adapters/base.py)"]
    if not isinstance(getattr(source, "name", None), str) or not source.name:
        out.append("`name` must be a non-empty string")
    for word in ("comment", "check", "file_issue", "post", "write"):
        if callable(getattr(source, word, None)):
            out.append(f"has {word}(): an alerts source only reads")
    reading = source.firing()
    if not isinstance(reading, Reading):
        return out + ["firing() must return an adapters.base.Reading"]
    if isinstance(reading.rules, bool) or not isinstance(reading.rules, int) or reading.rules < 0:
        out.append("firing().rules is how many rules the source evaluated, a whole number")
    if reading.alerts and not reading.rules:
        out.append("firing() shows alerts from 0 rules: an empty reading holds no alert")
    keys = []
    for a in reading.alerts:
        out += _alert(a, "firing()")
        if isinstance(a, Alert):
            keys.append(a.key)
            if a.ended is not None:
                out.append(f"firing() {a.key}: an alert firing now has no `ended`")
    if len(keys) != len(set(keys)):
        out.append("firing() shows one key twice: each alert once")
    if [a.key for a in source.firing().alerts if isinstance(a, Alert)] != keys:
        out.append("a second firing() read gave other alerts")
    cleared = source.cleared(since, until)
    if not isinstance(cleared, list):
        return out + ["cleared() must return a list"]
    if getattr(source, "between", True) is False:          # it sees only the moment it reads (adapters.base Alerts)
        return out + ([] if cleared == [] else ["cleared() of a source with `between = False` is always empty"])
    if not cleared:
        out.append("cleared() read nothing: give the check a window in which an alert fired and cleared")
    for a in cleared:
        out += _alert(a, "cleared()")
        if not isinstance(a, Alert):
            continue
        if a.ended is None or not since <= a.ended < until:
            out.append(f"cleared() {a.key}: `ended` is inside [{since.isoformat()}, {until.isoformat()})")
        if a.started is not None and a.ended is not None and a.started > a.ended:
            out.append(f"cleared() {a.key}: it ended before it started")
    ends = [a.ended for a in cleared if isinstance(a, Alert) and a.ended is not None]
    if ends != sorted(ends):
        out.append("cleared() is not oldest first")
    return out


def _alert(a, where: str) -> list[str]:
    if not isinstance(a, Alert):
        return [f"{where}: {a!r} is not an adapters.base.Alert"]
    out = []
    if not isinstance(a.key, str) or not a.key.strip():
        out.append(f"{where}: an alert needs its stable `key`")
    if not isinstance(a.name, str) or not a.name.strip():
        out.append(f"{where} {a.key}: an alert needs its `name`")
    for t, what in ((a.started, "started"), (a.ended, "ended")):
        if t is not None and (not isinstance(t, datetime) or t.tzinfo is None):
            out.append(f"{where} {a.key}: `{what}` is a time with its timezone")
    if not isinstance(a.labels, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in a.labels.items()):
        out.append(f"{where} {a.key}: `labels` maps text to text")
    if not isinstance(a.links, list) or not all(isinstance(x, str) for x in a.links):
        out.append(f"{where} {a.key}: `links` is a list of addresses")
    return out


# --- schedulers --------------------------------------------------------------------------------------------------
SCHEDULE = """\
jobs:
  watch:
    every: minute
    run: mand watch --once
  report:
    every: week
    day: friday
    at: "09:00"
    run: mand report
  failing:
    every: 10 minutes
    run: mand runner check
  stopping:
    every: hour
    run: mand retention --apply
  merge-check:
    every: minute
    later: X-1
  runs:
    with: watch
"""
RUNS = ("watch", "report", "failing", "stopping")


class _Stopped(BaseException):
    """The scheduler's process stopping mid-run, as a kill would: nothing in the run catches it."""


def check_scheduler(make: Callable[..., object]) -> list[str]:
    """Problems with a scheduler; empty when it conforms. `make(ledger, run)` builds it on `ledger` with `run` as the
    command runner (the command's words in, its exit code out)."""
    from mandately.core import schedule
    from mandately.core.ledger import SQLiteLedger

    ran: list[list[str]] = []

    def run(argv: list[str]) -> int:
        ran.append(list(argv))
        if argv[1:2] == ["retention"]:
            raise _Stopped
        return 1 if argv[1:2] == ["runner"] else 0

    ledger = SQLiteLedger(":memory:")
    s = make(ledger, run)
    out = [] if isinstance(s, Scheduler) else ["does not implement the Scheduler contract (adapters/base.py)"]
    if not isinstance(getattr(s, "name", None), str) or not s.name:
        out.append("`name` must be a non-empty string")
    if not callable(getattr(s, "serve", None)):
        out.append("has no serve(), which runs the jobs until stopped")
    names = s.start(schedule.parse(SCHEDULE))
    if names != list(RUNS):
        out.append(f"start() must return the runnable jobs in the schedule's order, {list(RUNS)}: got {names}")
    due = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)

    def outcome(job: str, at: datetime, want: str, runs_it: bool) -> None:
        before = len(ran)
        try:
            got = s.fire(job, at)
        except _Stopped:                # it ran the half-done job's command again
            got = "stopped mid-run"
        if got != want:
            out.append(f"fire({job!r}) at {at:%H:%M}: {got!r}, expected {want!r}")
        if runs_it and (len(ran) != before + 1 or ran[-1][:1] != ["mand"]):
            out.append(f"fire({job!r}) at {at:%H:%M} must run the job's command once, as its words")
        if not runs_it and len(ran) != before:
            out.append(f"fire({job!r}) at {at:%H:%M} ran a command it must skip")

    outcome("watch", due, "done", True)
    if ran[-1:] != [["mand", "watch", "--once"]]:
        out.append(f"fire('watch') ran {ran[-1:]}, not the job's command ['mand', 'watch', '--once']")
    outcome("watch", due, "skipped", False)                              # never twice for one due time
    outcome("watch", due - timedelta(minutes=1), "skipped", False)       # nor for an earlier one
    outcome("watch", due + timedelta(minutes=1), "done", True)
    outcome("failing", due, "failed", True)
    try:
        s.fire("stopping", due)
        out.append("fire('stopping') returned while its command was stopped mid-run")
    except _Stopped:
        pass
    outcome("stopping", due, "skipped", False)                           # a half-done run is not run again
    for job in ("merge-check", "runs", "no-such-job"):
        before = len(ran)
        try:
            s.fire(job, due)
            out.append(f"fire({job!r}) must raise ValueError: it is not a job the scheduler runs")
        except ValueError:
            pass
        if len(ran) != before:
            out.append(f"fire({job!r}) ran a command")

    runs = s.runs()
    want = {"watch": ("done", due + timedelta(minutes=1), 0), "failing": ("failed", due, 1),
            "stopping": ("unfinished", due, None)}
    for job, (state, at, code) in want.items():
        r = runs.get(job)
        if r is None:
            out.append(f"runs() lacks {job}")
        elif (r.state, r.due, r.exit) != (state, at, code):
            out.append(f"runs()[{job!r}] is {r.state} for {r.due:%H:%M} (exit {r.exit}), expected {state} for "
                       f"{at:%H:%M} (exit {code})")
        elif r.finished is None and state != "unfinished":
            out.append(f"runs()[{job!r}] has no finish")
    if "report" in runs:
        out.append("runs() shows a run of report, which never ran")
    # another process on the same ledger reads the same runs and runs nothing twice
    again = make(ledger, run)
    again.start(schedule.parse(SCHEDULE))
    before = len(ran)
    if again.runs() != runs or again.fire("watch", due + timedelta(minutes=1)) != "skipped" or len(ran) != before:
        out.append("a second scheduler on the same ledger must read the same runs and skip what the first ran")
    return out


# --- clouds ------------------------------------------------------------------------------------------------------
CHECK_UNTIL = datetime(2026, 12, 7, 11, 0, 0, tzinfo=timezone.utc)
CHECK_LABELS = {"mandately": "conformance", COST: "mandately-check", UNTIL: stamp(CHECK_UNTIL)}


def _tar(files: dict[str, tuple[bytes, int]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name, (data, mode) in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def check_cloud(make: Callable[[bool], object]) -> list[str]:
    """Problems with a cloud connection; empty when it conforms. `make(writes)` builds it with writes off or on."""
    off = make(False)
    out = [] if isinstance(off, Cloud) else ["does not implement the Cloud contract (adapters/base.py)"]
    if not isinstance(getattr(off, "name", None), str) or not off.name:
        out.append("`name` must be a non-empty string")
    for what, call in (("create", lambda: off.create("mandately-check", "true", CHECK_LABELS)),
                       ("run", lambda: off.run("no-such-box", "true", 10)),
                       ("put", lambda: off.put("no-such-box", _tar({}), "repo")),
                       ("stop", lambda: off.stop("no-such-box")),
                       ("start", lambda: off.start("no-such-box")),
                       ("delete", lambda: off.delete("no-such-box"))):
        out += _writes_off(off, call, what)
    if not isinstance(off.boxes(CHECK_LABELS), list):
        out.append("boxes() must return a list, writes on or off")

    cloud = make(True)
    try:
        box = cloud.create("mandately-check", "echo started > startup.txt", CHECK_LABELS)
    except Exception as e:  # noqa: BLE001 - the finding
        return out + [f"create() with writes on raised {type(e).__name__}: {e}"]
    try:
        _booted(cloud, box)
    except Exception as e:  # noqa: BLE001 - the finding
        cloud.delete(box)
        return out + [f"the box create() made never took run(): {type(e).__name__}: {e}"]
    listed = [b for b in cloud.boxes(CHECK_LABELS) if b.get("id") == box]
    if len(listed) != 1:
        out.append("boxes(labels) must list the box create() made with those labels, once")
    else:
        b = listed[0]
        if any(b.get("labels", {}).get(k) != v for k, v in CHECK_LABELS.items()):
            out.append("boxes() must give each box its labels")
        if not isinstance(b.get("created"), datetime) or b["created"].tzinfo is None:
            out.append("boxes() must give each box `created`, a timezone-aware datetime")
        if not isinstance(b.get("name"), str):
            out.append("boxes() must give each box its name")
    if any(b.get("id") == box for b in cloud.boxes({"mandately": "someone-else"})):
        out.append("boxes(labels) listed a box that lacks those labels")
    out += _runs(cloud, box)
    out += _files(cloud, box)
    out += _stops(cloud, box)
    cloud.delete(box)
    if any(b.get("id") == box for b in cloud.boxes(CHECK_LABELS)):
        out.append("delete() left the box listed")
    try:
        cloud.delete(box)
    except Exception as e:  # noqa: BLE001 - the finding
        out.append(f"delete() of a box that is gone must count as deleted, raised {type(e).__name__}")
    try:
        cloud.run(box, "true", 10)
        out.append("run() on a deleted box must raise BoxLost")
    except BoxLost:
        pass
    except Exception as e:  # noqa: BLE001 - the finding
        out.append(f"run() on a deleted box must raise BoxLost, raised {type(e).__name__}")
    for what, call in (("stop", lambda: cloud.stop(box)), ("start", lambda: cloud.start(box))):
        try:
            call()
            out.append(f"{what}() of a deleted box must raise BoxLost")
        except BoxLost:
            pass
        except Exception as e:  # noqa: BLE001 - the finding
            out.append(f"{what}() of a deleted box must raise BoxLost, raised {type(e).__name__}")
    failed = cloud.create("mandately-check-fails", "echo no; exit 3", CHECK_LABELS)
    try:
        _booted(cloud, failed)
        out.append("run() on a box whose startup script failed must raise BoxLost")
    except BoxLost:
        pass
    except Exception as e:  # noqa: BLE001 - the finding
        out.append(f"run() on a box whose startup script failed must raise BoxLost, raised {type(e).__name__}")
    if cloud.boxes(CHECK_LABELS):
        out.append("a box whose startup script failed was left behind")
    return out


BOOT_SECONDS = 900          # how long a box may take to boot and run its startup script


def _booted(cloud, box: str) -> None:
    """Wait until the box takes `run`: NotReady until then. Instant against a stand-in."""
    began = time.monotonic()
    while True:
        try:
            cloud.run(box, "true", 30)
            return
        except NotReady:
            if time.monotonic() - began > BOOT_SECONDS:
                raise
            time.sleep(min(5.0, BOOT_SECONDS / 100))


def _runs(cloud, box: str) -> list[str]:
    out = []
    first = cloud.run(box, "cat startup.txt", 30)
    if not isinstance(first, Ran):
        return ["run() must return a base.Ran"]
    if "started" not in first.output:
        out.append("the startup script must have run, in the box's work folder, before run() takes a script")
    r = cloud.run(box, "echo to-out; echo to-err >&2; exit 3", 30)
    if r.exit != 3:
        out.append(f"run() must return the script's exit code: 3, got {r.exit}")
    if "to-out" not in r.output or "to-err" not in r.output:
        out.append("run() must return standard output and standard error together")
    if "closed" not in cloud.run(box, "if read -r x; then echo open; else echo closed; fi", 30).output:
        out.append("run() must close standard input, so a script never waits on it")
    began = time.monotonic()
    r = cloud.run(box, "sleep 30", 1)
    if r.exit != 124 or time.monotonic() - began > 20:
        out.append(f"run() must stop a script at its timeout and give exit 124, got {r.exit}")
    began = time.monotonic()
    cloud.run(box, "mkdir -p later && setsid sh -c 'sleep 1; echo ran > later/detached.txt' </dev/null >/dev/null 2>&1 &",
              30)
    if time.monotonic() - began > 20:
        out.append("run() must return when its script ends, not wait for a process it started detached")
    while cloud.get(box, "later", 100) != {"detached.txt": b"ran\n"} and time.monotonic() - began < 20:
        time.sleep(0.2)
    if cloud.get(box, "later", 100) != {"detached.txt": b"ran\n"}:
        out.append("a process a script starts detached (setsid) must keep running after run() returns")
    return out


def _stops(cloud, box: str) -> list[str]:
    """Stop the box and start it again: its disk kept, stop and start each counting once however often they are said,
    and a stopped box taking no script."""
    cloud.run(box, "echo on the disk > disk.txt", 30)
    try:
        _until_ready(lambda: cloud.stop(box))
        cloud.stop(box)
    except Exception as e:  # noqa: BLE001 - the finding
        return [f"stop() of a running box, and again, raised {type(e).__name__}: {e}"]
    out = []
    if len([b for b in cloud.boxes(CHECK_LABELS) if b.get("id") == box]) != 1:
        out.append("boxes(labels) must list a stopped box, once")
    try:
        cloud.run(box, "true", 10)
        out.append("run() on a stopped box must raise NotReady")
    except NotReady:
        pass
    except Exception as e:  # noqa: BLE001 - the finding
        out.append(f"run() on a stopped box must raise NotReady, raised {type(e).__name__}")
    try:
        _until_ready(lambda: cloud.start(box))
        cloud.start(box)
        _booted(cloud, box)
    except Exception as e:  # noqa: BLE001 - the finding
        return out + [f"start() of a stopped box, and again, raised {type(e).__name__}: {e}"]
    if cloud.run(box, "cat disk.txt", 30).output.strip() != "on the disk":
        out.append("start() must bring the box back with its disk as it was before stop()")
    return out


def _until_ready(call: Callable[[], None]) -> None:
    """Call until it no longer raises NotReady: a box between states. Instant against a stand-in."""
    began = time.monotonic()
    while True:
        try:
            return call()
        except NotReady:
            if time.monotonic() - began > BOOT_SECONDS:
                raise
            time.sleep(min(5.0, BOOT_SECONDS / 100))


def _files(cloud, box: str) -> list[str]:
    out = []
    cloud.put(box, _tar({"a/b.txt": (b"hello", 0o644), "run.sh": (b"#!/bin/sh\necho ran\n", 0o755)}), "repo")
    r = cloud.run(box, "cat repo/a/b.txt; echo; ./repo/run.sh", 30)
    if "hello" not in r.output:
        out.append("put() must unpack the archive into its folder")
    if "ran" not in r.output:
        out.append("put() must keep each file's mode, so a script stays runnable")
    with tempfile.TemporaryFile() as f:            # a commit's files come in a file, read as they go (STK-3042 B33)
        f.write(_tar({"c.txt": (b"12345", 0o644)}))
        cloud.put(box, f, "repo")                   # left at its end: put() reads it from its start
    got = cloud.get(box, "repo", 100)
    if got != {"c.txt": b"12345"}:
        out.append(f"put() must take the archive in a file, replace the folder, and get() return its files by path: "
                   f"got {sorted(got)}")
    if cloud.get(box, "repo", 4) != {"c.txt": None}:
        out.append("get() must name a file over `most` bytes with None, and not fetch it")
    if cloud.get(box, "no-such-folder", 100) != {}:
        out.append("get() of a folder that is not there must be {}")
    cloud.put(box, _tar({"d.txt": (b"123", 0o644), "e/f.log": (b"1234567", 0o644)}), "repo")
    if cloud.files(box, "repo") != {"d.txt": 3, "e/f.log": 7}:
        out.append(f"files() must give each file's size by its path: got {cloud.files(box, 'repo')}")
    if cloud.files(box, "no-such-folder") != {}:
        out.append("files() of a folder that is not there must be {}")
    if cloud.get(box, "repo", 100, only=["e/f.log", "no-such-file"]) != {"e/f.log": b"1234567"}:
        out.append("get() with `only` must give just the files it names that are there")
    return out


# --- a cloud account's machines (STK-3010) ----------------------------------------------------------------------
CHECK_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAGIYNLoYukYcUqPCrWnRpuljCgWGXYFR3LiSkoy200j mandately-check"


def check_machines(make: Callable[[bool], object]) -> list[str]:
    """Problems with a cloud account's machines; empty when they conform. `make(writes)` builds them with writes off
    or on."""
    off = make(False)
    out = [] if isinstance(off, Machines) else ["does not implement the Machines contract (adapters/base.py)"]
    if not isinstance(getattr(off, "name", None), str) or not off.name:
        out.append("`name` must be a non-empty string")
    out += _writes_off(off, lambda: off.make("mandately-check", "true", CHECK_LABELS, CHECK_KEY), "make")
    out += _writes_off(off, lambda: off.delete("no-such-machine"), "delete")
    out += _writes_off(off, lambda: off.stop("no-such-machine"), "stop")
    out += _writes_off(off, lambda: off.start("no-such-machine"), "start")
    if not isinstance(off.machines(CHECK_LABELS), list):
        out.append("machines() must return a list, writes on or off")

    on = make(True)
    for missing in (COST, UNTIL):
        try:
            on.make("mandately-check", "true", {k: v for k, v in CHECK_LABELS.items() if k != missing}, CHECK_KEY)
            out.append(f"make() without the label {missing} must raise ValueError, and ask the cloud for nothing")
        except ValueError:
            pass
        except Exception as e:  # noqa: BLE001 - the finding
            out.append(f"make() without the label {missing} must raise ValueError, raised {type(e).__name__}")
    if on.machines(CHECK_LABELS):
        return out + ["make() without its cost tag or its until must make no machine"]
    try:
        made = on.make("mandately-check", "#!/bin/sh\ntrue\n", CHECK_LABELS, CHECK_KEY)
    except Exception as e:  # noqa: BLE001 - the finding
        return out + [f"make() with writes on raised {type(e).__name__}: {e}"]
    if not isinstance(made, str) or not made:
        return out + ["make() must return the machine's id, a non-empty string"]
    m = on.machine(made)
    if not isinstance(m, Machine):
        out.append("machine(id) must give the machine make() made, as a base.Machine")
    else:
        if m.name != "mandately-check":
            out.append(f"machine(id) must give the machine its name: got {m.name!r}")
        if any(m.labels.get(k) != v for k, v in CHECK_LABELS.items()):
            out.append("machine(id) must give the machine every label it was made with")
        if m.cost != CHECK_LABELS[COST] or m.until != CHECK_UNTIL:
            out.append("machine(id) must give the machine its cost tag and its until")
        if not isinstance(m.created, datetime) or m.created.tzinfo is None:
            out.append("machine(id) must give the machine `created`, a timezone-aware datetime")
        if m.state == GONE:
            out.append("a machine make() just made must not be GONE")
    listed = [x for x in on.machines(CHECK_LABELS) if x.id == made]
    if len(listed) != 1:
        out.append("machines(labels) must list the machine make() made with those labels, once")
    elif listed[0].cost != CHECK_LABELS[COST] or listed[0].until != CHECK_UNTIL:
        out.append("machines(labels) must give each machine its cost tag and its until")
    if any(x.id == made for x in on.machines({"mandately": "someone-else"})):
        out.append("machines(labels) listed a machine that lacks those labels")
    out += _power(on, made)
    on.delete(made)
    after = on.machine(made)
    if after is not None and after.state != GONE:
        out.append("machine(id) after delete() must be None or GONE")
    if any(x.id == made for x in on.machines(CHECK_LABELS)):
        out.append("delete() left the machine listed")
    try:
        on.delete(made)
    except Exception as e:  # noqa: BLE001 - the finding
        out.append(f"delete() of a machine that is gone must count as deleted, raised {type(e).__name__}")
    if on.machine("no-such-machine") is not None:
        out.append("machine(id) of an id the cloud does not have must be None")
    return out


def _state(on, id: str, want: tuple[str, ...]) -> str | None:
    """The machine's state once it is one of `want`, waiting while it is between states; the last state read when it
    is still not one after BOOT_SECONDS. Instant against recorded responses."""
    began = time.monotonic()
    while True:
        m = on.machine(id)
        state = m.state if isinstance(m, Machine) else None
        if state in want or time.monotonic() - began > BOOT_SECONDS:
            return state
        time.sleep(min(5.0, BOOT_SECONDS / 100))


def _power(on, made: str) -> list[str]:
    """Stop the machine, then start it again: its labels kept through both."""
    if _state(on, made, (RUNNING,)) != RUNNING:
        return ["a machine make() made must come to RUNNING"]
    try:
        on.stop(made)
    except Exception as e:  # noqa: BLE001 - the finding
        return [f"stop() of a running machine raised {type(e).__name__}: {e}"]
    out = []
    m = on.machine(made)
    if not isinstance(m, Machine) or m.state not in (STOPPING, STOPPED):
        out.append("machine(id) after stop() must be STOPPING or STOPPED")
    if _state(on, made, (STOPPED,)) != STOPPED:
        return out + ["a machine stop() stopped must come to STOPPED"]
    listed = [x for x in on.machines(CHECK_LABELS) if x.id == made]
    if len(listed) != 1 or listed[0].state != STOPPED or listed[0].until != CHECK_UNTIL:
        out.append("machines(labels) must list a stopped machine once, STOPPED, with its labels")
    try:
        on.start(made)
    except Exception as e:  # noqa: BLE001 - the finding
        return out + [f"start() of a stopped machine raised {type(e).__name__}: {e}"]
    m = on.machine(made)
    if not isinstance(m, Machine) or m.state not in (STARTING, RUNNING):
        out.append("machine(id) after start() must be STARTING or RUNNING")
    elif m.cost != CHECK_LABELS[COST] or m.until != CHECK_UNTIL:
        out.append("a machine stopped and started again must keep its labels")
    return out


# --- spend sources -----------------------------------------------------------------------------------------------
CHECK_LIMIT = 12.5          # the limit the check sets on its key, in the provider's currency


def check_spend(make: Callable[[bool], object], since: datetime, until: datetime, key: str) -> list[str]:
    """Problems with a spend source; empty when it conforms. `make(writes)` builds it with writes off or on; the
    provider billed `key` inside [since, until)."""
    off = make(False)
    out = [] if isinstance(off, Spend) else ["does not implement the Spend contract (adapters/base.py)"]
    if not isinstance(getattr(off, "name", None), str) or not off.name:
        out.append("`name` must be a non-empty string")
    budgets = getattr(off, "budgets", None)
    if not hasattr(budgets, "items") or not all(isinstance(b, str) and isinstance(k, str) and b and k
                                                for b, k in budgets.items()):
        out.append("`budgets` maps each budget's name to a key's name, both non-empty strings")
    elif len(set(budgets.values())) != len(budgets):
        out.append("`budgets` names one key for two budgets: each key's bill counts once")
    if getattr(off, "estimates", False) is True:   # a source of estimates (STK-3601): no budget counts it
        if budgets:
            out.append("a source with `estimates = True` names no `budgets`: no budget counts an estimate")
        if getattr(off, "limits", True) is not False:
            out.append("a source with `estimates = True` sets `limits = False`: it has no limit to set")
    bills = off.usage(since, until)
    if not isinstance(bills, list):
        return out + ["usage() must return a list"]
    seen = []
    daily = getattr(off, "period", "month") == "day"
    if getattr(off, "final", False) is True:
        out += [f"usage() {b.key}: a source with `final = True` gives whole UTC days only" for b in bills
                if isinstance(b, Bill) and isinstance(b.since, datetime) and b.until - b.since != timedelta(days=1)]
    for b in bills:
        out += _bill(b, since, until, getattr(off, "estimates", False) is True)
        if isinstance(b, Bill):
            seen.append((b.key, b.since))
            if daily and isinstance(b.since, datetime) and b.since.tzinfo is not None and \
                    (b.since.astimezone(timezone.utc).time() != datetime.min.time() or b.until > b.since + timedelta(days=1)):
                out.append(f"usage() {b.key}: a source with `period = \"day\"` bills one UTC day a bill, from its "
                           "midnight")
    if len(seen) != len(set(seen)):
        out.append("usage() gave one key and period twice: each once, with its amount so far")
    if key not in [k for k, _ in seen]:
        out.append(f"usage() gave no bill for {key}: give the check a window in which the provider billed it")
    if sorted((b.key, b.since) for b in off.usage(since, until) if isinstance(b, Bill)) != sorted(seen):
        out.append("a second usage() read gave other keys or periods")
    if getattr(off, "limits", True) is False:
        return out + _no_limits(off, make(True), bills, key)
    out += _writes_off(off, lambda: off.set_limit(key, CHECK_LIMIT), "set_limit")

    on = make(True)
    try:
        on.set_limit("mandately-check-no-such-key", CHECK_LIMIT)
        out.append("set_limit() of a key the provider does not have must raise ValueError")
    except ValueError:
        pass
    except Exception as e:  # noqa: BLE001 - the finding
        out.append(f"set_limit() of a key the provider does not have must raise ValueError, raised {type(e).__name__}")
    try:
        got = on.set_limit(key, CHECK_LIMIT)
    except Exception as e:  # noqa: BLE001 - the finding
        return out + [f"set_limit() with writes on raised {type(e).__name__}: {e}"]
    step = getattr(on, "limit_step", None)
    want = CHECK_LIMIT if not step else math.floor(CHECK_LIMIT / step) * step     # never above the amount asked
    if isinstance(got, bool) or not isinstance(got, (int, float)) or abs(got - want) > 1e-9:
        out.append(f"set_limit() must return the limit the provider now holds, {want}: got {got!r}")
    after = [b for b in on.usage(since, until) if isinstance(b, Bill) and b.key == key]
    if not after or any(b.limit is None or abs(b.limit - want) > 1e-9 or b.reset != "monthly" for b in after):
        out.append(f"after set_limit(), usage() must show {key}'s limit as {want}, starting again monthly")
    return out


def _no_limits(off, on, bills: list, key: str) -> list[str]:
    """A source that holds no limit (`limits = False`): no bill shows one, and set_limit refuses with writes off or on,
    for its own key and for one it does not have, as NotImplementedError."""
    out = [f"usage() {b.key}: a source with `limits = False` bills with no `limit` and no `reset`"
           for b in bills if isinstance(b, Bill) and (b.limit is not None or b.reset is not None)]
    for src, k in ((off, key), (on, key), (on, "mandately-check-no-such-key")):
        try:
            src.set_limit(k, CHECK_LIMIT)
            out.append("set_limit() of a source with `limits = False` must raise NotImplementedError: it set one")
        except NotImplementedError:
            pass
        except Exception as e:  # noqa: BLE001 - the finding
            out.append(f"set_limit() of a source with `limits = False` must raise NotImplementedError, raised "
                       f"{type(e).__name__}")
    return out


def _bill(b, since: datetime, until: datetime, estimates: bool = False) -> list[str]:
    if not isinstance(b, Bill):
        return ["usage() must return adapters.base.Bill items"]
    out = []
    where = f"usage() {b.key or '(no key)'}"
    if not isinstance(b.key, str) or not b.key:
        out.append("usage(): each bill names its key, a non-empty string")
    aware = all(isinstance(t, datetime) and t.tzinfo is not None for t in (b.since, b.until))
    if not aware:
        out.append(f"{where}: `since` and `until` must be timezone-aware datetimes")
    elif not since <= b.since <= b.until <= until:
        out.append(f"{where}: its period must lie inside the window read")
    if (b.cost is not None or not estimates) and (isinstance(b.cost, bool) or not isinstance(b.cost, (int, float))
                                                  or b.cost < 0):
        out.append(f"{where}: `cost` is an amount, 0 or more" + (", or None for a measure with no price"
                                                                  if estimates else ""))
    if not isinstance(b.currency, str) or len(b.currency) != 3 or not b.currency.isupper():
        out.append(f"{where}: `currency` is an ISO 4217 code, such as USD")
    if b.limit is not None and (isinstance(b.limit, bool) or not isinstance(b.limit, (int, float)) or b.limit < 0):
        out.append(f"{where}: `limit` is an amount, 0 or more, or None when the key has none")
    if b.reset is not None and b.reset not in RESETS:
        out.append(f"{where}: `reset` is one of {', '.join(RESETS)}, or None")
    if b.parts is not None and (not hasattr(b.parts, "items") or not all(
            isinstance(k, str) and k and not isinstance(v, bool) and isinstance(v, (int, float))
            for k, v in b.parts.items())):
        out.append(f"{where}: `parts` maps each measure's name to a number, or is None")
    return out


# --- approvals sources -------------------------------------------------------------------------------------------
CALL = ToolCall(run="run-1", call="check-1", fn="send_invoice", kwargs={"to": "ann@example.org", "amount": 120},
                unit="X-1", reject_options=("wrong_amount",))
REFUSED = ToolCall(run="run-1", call="check-2", fn="delete_branch", kwargs={"branch": "main"}, unit="X-1")


def check_approvals(make: Callable[[bool], object], respond: Callable[..., None]) -> list[str]:
    """Problems with an approvals source; empty when it conforms. `make(writes)` builds it with writes off or on;
    `respond(call, approved, comment, option)` answers the call with id `call` as a person would, in the stand-in
    `make` reads."""
    off = make(False)
    out = [] if isinstance(off, Approvals) else ["does not implement the Approvals contract (adapters/base.py)"]
    if not isinstance(getattr(off, "name", None), str) or not off.name:
        out.append("`name` must be a non-empty string")
    out += _writes_off(off, lambda: off.request(CALL), "request")
    if off.answer("no-such-call") is not None:
        out.append("answer() of a call never asked must be None")

    on = make(True)
    first = on.request(CALL)
    out += _answer(first, CALL, "request()")
    if isinstance(first, Answer):
        if first.approved is not None:
            out.append("request() gave an answer nobody gave: `approved` is None until a person answers")
        if first.responded_at is not None:
            out.append("request(): `responded_at` is None until a person answers")
    if allows(on.answer(CALL.call), CALL):
        out.append("answer() allowed the call before a person answered: no answer is never a yes")
    again = on.request(CALL)
    if not isinstance(again, Answer) or again.requested_at != getattr(first, "requested_at", None):
        out.append("request() of a call already asked must return where it stands, and ask nobody twice")
    other = dataclasses.replace(CALL, kwargs={**CALL.kwargs, "amount": 12000})
    try:
        on.request(other)
        out.append("request() of a call id already asked, with other arguments, must raise ValueError: one id is one "
                   "call")
    except ValueError:
        pass

    respond(CALL.call, True, None, None)
    yes = on.answer(CALL.call)
    out += _answer(yes, CALL, "answer() after a yes")
    if isinstance(yes, Answer):
        if yes.approved is not True:
            out.append(f"answer() after a yes: `approved` is {yes.approved!r}, expected True")
        if not isinstance(yes.responded_at, datetime) or yes.responded_at.tzinfo is None:
            out.append("answer() after a yes: `responded_at` is a time with its timezone")
        elif isinstance(yes.requested_at, datetime) and yes.responded_at < yes.requested_at:
            out.append("answer() after a yes: it was answered before it was asked")
        if not isinstance(yes.by, str) or not yes.by:
            out.append("answer() after a yes: `by` names who answered")
        if allows(yes, other):
            out.append("a yes for one call allowed the same id with other arguments")
    if make(True).answer(CALL.call) != yes:
        out.append("a second connection to the same service must read the same answer")

    on.request(REFUSED)
    respond(REFUSED.call, False, "Never on main.", None)
    no = on.answer(REFUSED.call)
    out += _answer(no, REFUSED, "answer() after a no")
    if isinstance(no, Answer):
        if no.approved is not False:
            out.append(f"answer() after a no: `approved` is {no.approved!r}, expected False")
        if no.comment != "Never on main.":
            out.append("answer() after a no must carry the person's comment")
        if allows(no, REFUSED):
            out.append("a no allowed the call")
    return out


def _answer(a, call: ToolCall, where: str) -> list[str]:
    if not isinstance(a, Answer):
        return [f"{where}: {a!r} is not an adapters.base.Answer"]
    out = []
    if a.call != call.call:
        out.append(f"{where}: the answer is for {a.call!r}, not {call.call!r}")
    if a.digest != call.digest:
        out.append(f"{where}: the answer's digest is not the call's: it must be bound to the exact call")
    if not isinstance(a.requested_at, datetime) or a.requested_at.tzinfo is None:
        out.append(f"{where}: `requested_at` is a time with its timezone")
    return out


# --- team chats --------------------------------------------------------------------------------------------------
NOTICE = Notice(key="check:ask:X-1", kind="ask", text="X-1 waits for your `go` <on the merge> & its check.",
                ref="X-1", link="https://board.example/issues/X-1")
LONG = Notice(key="check:long", kind="incident.opened", text="x" * (NOTICE_MOST * 3), ref="X-2")


def check_notify(make: Callable[[bool, bool], object], sent: Callable[[], list], secret: str) -> list[str]:
    """Problems with a team chat; empty when it conforms. `make(writes, fails)` builds it with writes off or on,
    against a stand-in that takes each message, or refuses each with an error when `fails`; `sent()` gives the bodies
    the stand-in took, in order; `secret` is the webhook's address, which no error and no repr may show."""
    off = make(False, False)
    out = [] if isinstance(off, Notify) else ["does not implement the Notify contract (adapters/base.py)"]
    if not isinstance(getattr(off, "name", None), str) or not off.name:
        out.append("`name` must be a non-empty string")
    if secret in repr(off):
        out.append("its repr shows the webhook's address")
    out += _writes_off(off, lambda: off.push(NOTICE), "push")
    if sent():
        return out + ["push() sent a message while writes are off"]

    on = make(True, False)
    try:
        on.push(NOTICE)
        on.push(LONG)
    except Exception as e:  # noqa: BLE001 - the finding
        return out + [f"push() with writes on raised {type(e).__name__}: {e}"]
    got = sent()
    if len(got) != 2:
        return out + [f"push() must send one message per notice: 2 notices sent {len(got)}"]
    first, long = (json.dumps(b, ensure_ascii=False) if not isinstance(b, str) else b for b in got)
    if "X-1 waits for your" not in first or "its check" not in first:
        out.append("push() must send the notice's text")
    if NOTICE.link not in first:
        out.append("push() must send the notice's link back to the board")
    if len(long) > NOTICE_MOST + 400:
        out.append(f"push() sent {len(long)} characters for a long notice: cut its text at {NOTICE_MOST}")

    bad = make(True, True)
    try:
        bad.push(NOTICE)
        out.append("push() returned for a message the chat refused: it must raise, so the notice is tried again")
    except WritesOff:
        out.append("push() raised WritesOff with writes on")
    except Exception as e:  # noqa: BLE001 - any error is right, as long as it hides the address
        if secret in str(e) or any(p in str(e) for p in _secret_parts(secret)):
            out.append("push()'s error shows the webhook's address, or a secret part of it")
    return out


def _secret_parts(url: str) -> list[str]:
    """The parts of a webhook's address that are its secret: the path's long parts and the query's values."""
    import urllib.parse
    u = urllib.parse.urlsplit(url)
    return [p for p in (*u.path.split("/"), *(v for _, v in urllib.parse.parse_qsl(u.query)))
            if len(p) > 6 and p not in ("services", "spaces", "messages")]
