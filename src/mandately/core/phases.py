# SPDX-License-Identifier: BUSL-1.1
"""Which phase of its playbook a piece of work is in (STK-3107): the one definition the Projects page (core.projects),
the report's appetite line (core.outcomes `appetite`), the attribution of runs to phases (core.zoom `runs_by_phase`)
and the appetite's hold (core.appetite) read. Nothing is recorded for it but a phase's own exit word (an answer,
below) and the end of a phase whose own rows read its result (`settle`, below): each phase's end is read from what the
ledger already holds, so a ledger the watch filled before this definition reads the same.

The phases. An issue runs its playbook (core.zoom `playbook_of`: its own, else the nearest above it). Its phases are the
playbook's, in order; an optional one counts only when the stage of the issue's project turns it on (playbooks.yml
`projects.stages` `turns_on`, the stage the project is at, core.checks `stage`), and is left out otherwise.

A phase ends on the first of these:
- one of its exit words that the ledger records, said on the issue: `release`, `go` and `ship` (a person's word the
  engine took, or the Reviewer's release), said after the latest phase before it ended; a word an earlier phase also
  ends on (`release` again, in `follow_ups`) counts only once every phase before it has ended. The first phase also
  ends on a `release` said on an issue above it that covers it (classes.yml `released_with_parent`, core.engine), and on
  the issue's start (a move into the started state, or a host session's take), as a release does.
- a phase's own exit word, any other (`ok`, `on`, `stay_off`, `park`, `drop`, `adopt`, `stay`, `stop`, or a team's
  own): an answer (`answer`), which the engine records for the phase it ends (`answer.<playbook>.<phase>.<word>`), from
  whoever the phase's `who` names for the issue's class (`may_answer`). An answer in AGAIN (`changes`) sends the phase
  back: it is recorded and counted (`evidence`), and ends nothing.
- its result, where the ledger records one (RESULTS, by the phase's name): `plan`, the plan that made the issue (it
  has a parent on the ledger: from its opening), else the first start of an issue under it (the dispatch: a move into
  the started state, or its first run); `build`, a pull request that names it opened, or every issue under it closed
  with one done; `review`, a review approved such a pull request; `merge`, such a pull request merged; `ship`, a
  deploy that succeeded shipped its merged change (work with issues under it: every change of it and of them, below,
  "Shipped whole"). A run that finished well (`run`, an agent's run on the issue that ended `ok`) ends `measure`, `read` (one after the measure ended) and `diagnose`; an incident (core.incidents) whose
  issue it is ends `alert` when it opens and `close` when it resolves or closes; `act` ends once every person's step
  on the issue (core.steps) closed with one done; `fix`, once a pull request that names it merged or an issue under it
  closed done; `collect`, on the first issue filed under it or the first train (core.shipper) that carries it; `pin`,
  on that train, which judged the commits; `verify`, on a box check (core.minter) that passed on a change of it or of
  an issue under it; `live_check`, once that train shipped.

Shipped whole (STK-4188). A `ship` and a deploy end the ship of work with issues under it only once it shipped whole:
every build under it closed (`_items`: host-session work, a ship, a step and an item whose `after` names the work hold
none), and the word said after the last of them closed, or the deploys that shipped every merged change of it and of
each build closed done. A train's `ship all` is copied to each request with a merged change it ships (core.shipper `heard`), an epic
whose own change merged among them: on 2026-11-23 the `ship` on train STK-4094 reached STK-3668 so, with 13 of its 15
items open, and it read as in its follow-ups. The copy still lets that change ship; it ends no ship of the epic's.
Ported from the control plane, whose ship task waited while one of its request's builds was not done
(tools/shipper.py:3458-3460, `builds_of` :2601-2606, tools/request_state.py:278-291 `build_child`).

A phase that ended ends every phase before it: a design or a check nobody answered ends when what follows it does. An
issue closed done has ended every phase (each keeps the time its own word or result ended it). The phase it is in now is the first that has not ended; an issue closed
otherwise is in none. A phase the ledger can read nothing for, under a name of the team's own, ends only when a later
one does.

A run counts to `plan` or `build` only (`run_phase`): to `plan` when its agent may plan and its issue's plan had not
ended (`plan_ended`) when it opened; every other run to `build`.

`evidence` reads each phase's window through `where` (Flows · Issues, cli/flows.py): the items whose phase ended in
it by its own word or result, their time in it, what ended it, the items in it now, and the answers that sent it back.

A phase's own rows: what it produces is its exit check (STK-3605, the owner 2026-11-15, the filing contract's point
2). A phase may hold `exit_check` rows in playbooks.yml (core.playbooks PHASE_TABLES), `when / then / why` rows read by
core.selection `decide`, the one evaluator, with the facts `facts` reads (core.playbooks PHASE_FACTS). `exit_check`
says what they say for an issue now; they bind the issue that runs the playbook as its own (`owns`), never an item that
runs its parent's. While they say `wait`: a person's word that would end the phase is refused, naming the row's `why`
and what its facts found missing (`held` for `release`, `go` and `ship`, core.engine `exit_waits`; `waiting` for a
phase's own word, core.engine `_answer`), and core.intake says the refusal on the issue once (`_exit_refused`); a
release by delegation waits (core.delegation `held_back`); a word is read against the rows of the phase it would end,
as `where` counts it, so a `ship` said while a held check is open meets the ship's rows (`ended_check`, the generic
`ended_<phase>`); a close of the work, which ends every phase, waits
(lifecycle.yml `landing.holds` `exit_check`, `holds`), and never moves anyone's status back. A phase that ends on its
result ends only once its rows say `end`: `settle`, each pass, records ENDED, which `where` reads as its end from then
(the later of its result and that record), or, while they wait, WAITS once for each reason. So does a first phase that a
`release` above covers (a child epic its parent's release covers, classes.yml `released_with_parent`) or the issue's
start would end (`_unchecked`): neither was judged against the issue's own rows when it came, so a child's shape ends on
the cover once its rows say `end`, and core.dispatch gives none of its items before (`unstarted`). A child epic whose
shape holds rows has a plan of its own (`own_plan`, `plan_ended`). A phase that began before
the rows first ran on the ledger (`first_ran`, the fact `before_rule`) is never held when its rows start with that
fact, as the default pack's do. Not ported: the control plane had no playbooks, so no phase's end waited on what it
produces (new, said so in each reader).

Back to a phase (`again`): a phase may hold `again` rows too, read on every pass once it ended, with the same facts and
`planned`, `body_changed` (core.intake `_described`: a description's change with its first line kept, after its plan
and the phase's end) and `matrix_moved` (`shape_digest` against the one kept at the phase's end, `keep_shape`). An
`again` row reads `matrix_cells_full`, never `matrix_full`: a child filed after the plan without its cell is asked about
on the child (core.checks), and sent the whole epic back three times before (STK-3667 twice, STK-3668; STK-4159).
`again` records the send-back (AGAIN_RULE), from which `where` reads the phase as the one it is in, every end from it on
counted only after it (`sent_back`); holds the work as core.appetite holds (AGAIN_HOLD, its data's `held_by`
`again`); wakes the planning role's agent once; and, once the work was shaped again and the phase's `exit_check` says
`end`, asks the people who hold `release` once. Their `release` lifts the hold and ends the phase on its word. Flows
counts it as the phase sent back.

The matrix of a breakdown (the 100% rule, the operating company's docs/operating-company-runbook/14_program_view.md
piece 1, accepted by the owner on STK-3605): its rows are its project's inventory, copied into the project's
`## Outcomes` block (core.playbooks `Entry`: what it names, the outcome item it serves, the file and heading it was
copied from), its columns its playbook's `done` with the block's own less those it drops with why (`columns`), and
each cell an item's key or `n/a: <reason>`, as the `plan` tool posted it (core.plans `mapped`). `matrix_gaps` names
what keeps it from being full, read at the phase's exit and on every pass; `lacking` notes once per set of columns an
open matrix that lacks one its playbook or project names now.
"""
from __future__ import annotations

import hashlib
import json
import re
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timezone

from mandately.adapters.base import offers
from mandately.core import asks, checks, commands, engine, intake, metrics, minter, plans, reads, selection, zoom
from mandately.core.consent import unescape
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.playbooks import ENDED as ENDED_FACT, Phase
from mandately.core.policy import ALONE, PolicySet, lifts_hold

WORDS = zoom.WORDS                              # the exit words that are commands: a person's word on an issue
RESULTS = ("plan", "build", "review", "merge", "ship", "measure", "read", "alert", "diagnose", "act", "close", "fix",
           "collect", "pin", "verify", "live_check")     # the phases whose result the ledger records, by name
ANSWER = "answer."                              # an answer's rule: answer.<playbook>.<phase>.<word>
AGAIN = ("changes",)                            # an answer that sends its phase back: counted, it ends nothing
INCIDENT_ENDS = ("resolved", "closed")          # an incident's states (lifecycle.yml `incident`) that end `close`
TRAIN, SHIPPED = "mandately:train/", "shipped"  # a train's row (core.shipper TRAIN) and the state it ships in
BOX_PASS = "Verified on box: pass"              # a box check that passed, as core.minter's verdict line starts
DONE, NOW, NEXT, OFF = "done", "now", "next", "off"
END, WAIT = "end", "wait"                       # a phase's `exit_check` verdicts (core.playbooks PHASE_TABLES)
ENDED = "phases.ended."                         # a phase that ends on its result, ended once its rows said `end`:
#                                                 phases.ended.<playbook>.<phase>, on the issue (`settle`)
WAITS = "phases.waits."                         # its result on the ledger and its rows saying `wait`: once a reason
FIRST = ("phases", "playbooks")                 # core.reactions `table_first`: when a phase's rows first ran here
WATCH = "watch"                                 # on a row: the latest `## Watch` block said on the issue (`heard`)
OPEN = datetime.max.replace(tzinfo=timezone.utc)    # `_whole` of work with an issue under it open: not shipped whole yet
AGAIN_RULE = "phases.again."                    # work sent back to a phase: phases.again.<playbook>.<phase> (`again`)
AGAIN_HOLD = "phases.again:"                    # its hold's event: this, the issue's key, `@` and the time it was held
AGAIN_HOLDER = "again"                          # its hold's data engine.HELD_BY: a send-back said it
SHAPED = "shaped"                               # on a row: each again phase's matrix digest at its end (`matrix_moved`)
AGAIN_ASK = "playbooks.again"                   # the policy line the release ask of re-shaped work cites
WATCH_HEADING = re.compile(r"^\s{0,3}#{2,3}\s*\**\s*watch\b.*$", re.I)
WATCH_LINE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?P<line>\S.*?)\s*$")
NONE_LINE = re.compile(r"^\s*none\s*:\s*\S", re.I)    # `none: <reason>`: nothing to watch, and why


@dataclass(frozen=True)
class Step:
    name: str
    state: str                      # DONE, NOW, NEXT, or OFF: optional, and the stage does not turn it on
    optional: bool = False
    at: datetime | None = None      # when it ended; None for one a later phase ended, or one not ended
    by: str = ""                    # what ended it: a word, `start`, `plan`, `pull request`, `approval`, `merge`,
    #                                 `deploy`, `builds closed`, `run`, `alert`, `steps`, `resolved`, `fix`, `ship tasks`,
    #                                 `train`, `box check`, `live`, `done`; "" for one a later phase ended
    said_by: str = ""               # who said the word that ended it; "" for a result


@dataclass(frozen=True)
class Where:
    issue: str                      # the issue's key
    playbook: str
    steps: tuple[Step, ...]         # every phase of the playbook, in order
    closed: bool = False            # closed other than done: no phase is now

    @property
    def now(self) -> str | None:
        """The phase it is in now; None once every phase ended, or when it closed other than done."""
        return next((s.name for s in self.steps if s.state == NOW), None)


@dataclass
class Seen:
    """What the definition reads from the ledger, gathered once for many issues."""
    boards: dict[str, Row]                                      # board issues by key, upper-cased
    under: dict[str, list[Row]] = field(default_factory=dict)  # the issues directly under each, by its key
    runs: dict[str, list[Row]] = field(default_factory=dict)   # counted runs (core.metrics) by issue
    changes: dict[str, list[Row]] = field(default_factory=dict)    # change rows by the issue they name
    deploys: list[tuple[datetime, set[str]]] = field(default_factory=list)  # deploys that succeeded: when, shas
    incidents: dict[str, list[Row]] = field(default_factory=dict)  # incident rows by the issue each was filed as
    steps: dict[str, list[Row]] = field(default_factory=dict)      # a person's steps by the issue they are for
    trains: dict[str, list[Row]] = field(default_factory=dict)     # trains by each issue they carry or were said on
    deploying: set[str] = field(default_factory=set)               # the repositories a deploy names: one ships there


def seen(ledger: Ledger) -> Seen:
    """What the definition reads, gathered once: on a snapshot of the ledger (core.reads), once per snapshot, shared."""
    return reads.memo(ledger, "phases.seen", lambda: _seen(ledger))


def _seen(ledger: Ledger) -> Seen:
    boards = {_key(r): r for r in zoom._boards(ledger)}
    s = Seen(boards, changes=zoom._changes(ledger))
    for r in boards.values():
        if intake.sub_issue(r) and not asks.is_issue(r):    # a request under a parent is its own work, an ask's
            #                                                 issue no work: neither is the parent's
            s.under.setdefault(str(r.data["parent"]).upper(), []).append(r)
    for r in metrics.counted_runs(ledger):
        if issue := metrics.run_issue(r):
            s.runs.setdefault(issue, []).append(r)
    kept = metrics.carried(ledger)                  # a deploy behind main carried what it built, not main's head
    for d in ledger.rows(kind="ship"):
        if d.id.startswith(TRAIN):
            word = (d.data.get("word") or {}).get("issue")
            for k in {*((d.data.get("metadata") or {}).get("train_members") or []), *([word] if word else [])}:
                s.trains.setdefault(str(k).upper(), []).append(d)
            continue
        s.deploying.add(str(d.data.get("repo") or ""))
        if metrics._succeeded(d):
            ts = list(ledger.transitions(d.id))
            s.deploys.append((ts[0].at if ts else d.updated, metrics._shas(d, kept)))
    for r in ledger.rows(kind="incident"):
        if r.data.get("issue"):
            s.incidents.setdefault(str(r.data["issue"]).upper(), []).append(r)
    for r in ledger.rows(kind="step"):
        if r.data.get("request"):
            s.steps.setdefault(str(r.data["request"]).upper(), []).append(r)
    return s


def _key(row: Row) -> str:
    return row.id.removeprefix("board:").upper()


def plan_ended(row: Row, policy: PolicySet, ledger: Ledger, s: Seen | None = None) -> datetime | None:
    """When the issue's plan ended, by its result: its opening for an issue a plan above it made (a sub-issue of other
    work, core.intake `sub_issue`, with its parent on the ledger) that runs the playbook of the issue above it, else
    the first start of an issue under it; None while neither is so. An issue with a plan of its own (`own_plan`), such
    as a child epic whose shape holds rows, is not made by the plan above it in that sense: its own plan makes its
    builds (STK-3605)."""
    s = seen(ledger) if s is None else s
    if intake.sub_issue(row) and str(row.data["parent"]).upper() in s.boards and not own_plan(row, policy, ledger):
        return row.opened
    return min((t for c in s.under.get(_key(row), ()) if (t := zoom._started_at(c, policy, ledger, s.runs))),
               default=None)


def own_plan(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Does the issue plan its own work: it runs its playbook as its own (`owns`), and a phase before that playbook's
    `plan` holds rows the issue has to meet itself (playbooks.yml `exit_check`, such as an epic's shape)? Then the plan
    above it made the issue, not its builds, and its own shape and plan come first. A plan's build item, which runs
    the playbook its request does, or names one with no such phase, is made by the plan above it."""
    book = zoom.playbook_of(row, policy, ledger) if owns(row) else None
    if book is None:
        return False
    names = [p.name for p in book.phases]
    return any(p.exit_check for p in book.phases[:names.index("plan") if "plan" in names else len(names)])


def run_phase(run: Row, row: Row, policy: PolicySet, ledger: Ledger, planners: set[str],
              s: Seen | None = None) -> str:
    """The phase a counted run on the issue `row` counts to: `plan` when its agent may plan (`planners`, lower-cased)
    and the issue's plan had not ended when it opened; else `build`."""
    agent = str(run.data.get("agent") or "")
    planning = agent.lower() in planners or policy.person(agent).lower() in planners
    ended = plan_ended(row, policy, ledger, s)
    return "plan" if planning and (ended is None or run.opened < ended) else "build"


Found = tuple[datetime, str, str]               # when a phase ended, what ended it, and who said it ("" for a result)


def _first(found: list[Found], at: datetime | None) -> Found | None:
    return min((f for f in found if at is None or f[0] < at), default=None, key=lambda f: f[0])


def _change_moves(c: Row, ledger: Ledger, policy: PolicySet) -> dict[str, datetime]:
    """When a change opened, was approved and merged, each the first time."""
    opened, approved = policy.change_state("pr.opened"), policy.change_state("pr.approved")
    merged = zoom._merged(policy)
    out: dict[str, datetime] = {}
    for t in ledger.transitions(c.id):
        for what, hit in (("opened", t.to_state == opened), ("approved", t.to_state == approved),
                          ("merged", t.to_state in merged)):
            if hit and what not in out:
                out[what] = t.at
    out.setdefault("opened", c.opened)
    return out


def _ran(key: str, policy: PolicySet, s: Seen, after: datetime | None) -> list[Found]:
    """The issue's agent runs that finished well (`run`), each when it ended, after `after`."""
    ok = policy.run_state("run.finished", "ok")
    return [(r.closed, "run", "") for r in s.runs.get(key, ())
            if r.closed is not None and r.state == ok and (after is None or r.closed > after)]


def _moved(rows: list[Row], states: tuple[str, ...], by: str, ledger: Ledger) -> list[Found]:
    """The first move of each row into one of `states`."""
    out = []
    for r in rows:
        at = next((t.at for t in ledger.transitions(r.id) if t.to_state in states), None)
        out += [(at, by, "")] if at else []
    return out


def _result(name: str, row: Row, policy: PolicySet, ledger: Ledger, s: Seen, at: datetime | None,
            after: datetime | None = None) -> Found | None:
    """When the phase's result is on the ledger, and what it is (RESULTS); None while it is not, or for a phase whose
    result the ledger does not record. `after` is when the latest phase before it ended."""
    if name not in RESULTS:
        return None
    key = _key(row)
    if name == "plan":
        t = plan_ended(row, policy, ledger, s)
        return _first([(t, "plan", "")] if t else [], at)
    if name in ("measure", "read", "diagnose"):
        return _first(_ran(key, policy, s, after), at)
    if name == "alert":
        return _first([(i.opened, "alert", "") for i in s.incidents.get(key, ())], at)
    if name == "close":
        return _first(_moved(s.incidents.get(key, []), INCIDENT_ENDS, "resolved", ledger), at)
    if name == "act":
        mine, done = s.steps.get(key, []), policy.step_state("step.closed", "ok")
        if mine and all(r.closed is not None for r in mine) and any(r.state == done for r in mine):
            return _first([(max(r.closed for r in mine), "steps", "")], at)
        return None
    if name in ("collect", "pin", "live_check"):
        trains = s.trains.get(key, [])
        if name == "live_check":
            return _first(_moved(trains, (SHIPPED,), "live", ledger), at)
        found = [(t.opened, "train", "") for t in trains]
        if name == "collect":
            found += [(c.opened, "ship tasks", "") for c in s.under.get(key, ())]
        return _first(found, at)
    moves = [_change_moves(c, ledger, policy) for c in s.changes.get(key, ())]
    if name == "verify":
        return _first([(when, "box check", "") for when in _boxed(row, ledger, s)], at)
    if name == "fix":
        found = [(m["merged"], "fix", "") for m in moves if "merged" in m]
        found += [(c.closed, "fix", "") for c in s.under.get(key, ())
                  if c.closed is not None and c.state == policy.done_state]
        return _first(found, at)
    if name == "build":
        found = [(m["opened"], "pull request", "") for m in moves]
        under = s.under.get(key, [])
        if under and all(c.closed is not None for c in under) and any(c.state == policy.done_state for c in under):
            found.append((max(c.closed for c in under), "builds closed", ""))
        return _first(found, at)
    if name == "review":
        return _first([(m["approved"], "approval", "") for m in moves if "approved" in m], at)
    if name == "merge":
        return _first([(m["merged"], "merge", "") for m in moves if "merged" in m], at)
    items = _items(row, policy, s)
    if items:                                   # shipped whole: every change of it and its items (`_whole`)
        whole = _whole(row, policy, s)
        keys = [key, *(_key(c) for c in items if c.state == policy.done_state)]
        shas = {c.data["merged_sha"] for k in keys for c in s.changes.get(k, ()) if c.data.get("merged_sha")}
        firsts = [min((when for when, got in s.deploys if sha in got and (at is None or when < at)), default=None)
                  for sha in shas]
        if whole == OPEN or not firsts or None in firsts:
            return None
        return _first([(max(*firsts, whole), "deploy", "")], at)
    shas = {c.data["merged_sha"] for c in s.changes.get(key, ()) if c.data.get("merged_sha")}
    return _first([(when, "deploy", "") for when, got in s.deploys if shas & got], at)


def _items(row: Row, policy: PolicySet, s: Seen) -> list[Row]:
    """The issues directly under the work that its ship waits on, its builds: not host-session work or a step, not a
    ship or a host item by the pack's marks (playbooks.yml `marks`), and not one whose `after` names the work, which
    comes after its ship. Ported from the control plane's `build_child` (tools/request_state.py:278-291: no
    `step_child`, no `host_session`, no `after` naming the request)."""
    key, pb = _key(row), policy.playbooks
    return [c for c in s.under.get(key, ()) if (c.data.get("route") or {}).get("kind") not in ("host", "step")
            and not (pb and (selection.marked(c.data.get("metadata"), pb.ship)
                             or selection.marked(c.data.get("metadata"), pb.host)))
            and key not in checks.ISSUE.findall(checks.after_of(c, policy).upper())]


def _whole(row: Row, policy: PolicySet, s: Seen) -> datetime:
    """From when a `ship` ships the work whole and so ends its ship (module docstring, "Shipped whole"): the latest
    close of an issue under it that it waits on (`_items`), its opening when it has none; OPEN while one is open."""
    items = _items(row, policy, s)
    if any(c.closed is None for c in items):
        return OPEN
    return max((c.closed for c in items), default=row.opened)


def items_shipped(row: Row, policy: PolicySet, s: Seen) -> bool:
    """The fact `items_shipped`: no change names the work itself (open or merged), it has issues under it that its ship
    waits on (`_items`), each closed, and every change of the done ones merged and carried by a deploy that succeeded;
    one with no change, or with its changes in a repository no deploy names (`deploying`), needs no ship. Its items shipped one by one, so no release candidate of its own is left to check
    or ship. Ported from the control plane, which closed an epic by its items alone (cp/steps/close.py on cp:closed,
    cp/closing.py:263 `anything_open`): it had no phases, so nothing waited on a check of work already shipped.
    STK-3191 and STK-3126, each with every item shipped, were held by their ship's `not ended_check` row until a person
    closed them."""
    key, items = _key(row), _items(row, policy, s)
    if not items or any(c.closed is None for c in items) or \
            any(c.closed is None or c.data.get("merged_sha") for c in s.changes.get(key, ())):
        return False
    changes = [c for i in items if i.state == policy.done_state for c in s.changes.get(_key(i), ())]
    if any(c.closed is None and not c.data.get("merged_sha") for c in changes):
        return False                            # open: a merged state need not be terminal (core.closing `_merged_at`)
    shipped = {sha for _, got in s.deploys for sha in got}
    return all(c.data["merged_sha"] in shipped for c in changes
               if c.data.get("merged_sha") and metrics._repo(c) in s.deploying)


def _boxed(row: Row, ledger: Ledger, s: Seen) -> list[datetime]:
    """When a box check passed (core.minter's verdict) on a change of the issue or of an issue under it."""
    key = _key(row)
    mine = [c for k in (key, *(_key(u) for u in s.under.get(key, ()))) for c in s.changes.get(k, ())]
    return [t.at for c in mine for t in ledger.transitions(c.id)
            if t.rule == "minter.verdict" and t.reason.startswith(BOX_PASS)]


def _box_asked(row: Row, ledger: Ledger, s: Seen) -> bool:
    """The issue, or an issue under it, asks a box check that runs something, as core.minter `wanted` starts one: its
    `shots`, or a part (`parts_of`: its own `verify`, or one of an issue its `verify_with` names), read on the issues
    `_boxed` reads. A `verify_with` naming no issue with a check asks none (STK-4124). Ported from the control plane's
    `needs_box_verdict` (gate/gatekeeper.py:1065-1069), which asked for a box verdict only when the issue asked for
    one."""
    for r in (row, *s.under.get(_key(row), ())):
        meta = r.data.get("metadata") or {}
        got = minter.asks_of(meta)
        if got is not None and (got[1] is not None or minter.parts_of(_key(r), meta, ledger)):
            return True
    return False


def _said(row_ids: list[str], words: set[str], policy: PolicySet, ledger: Ledger, after: datetime | None,
          at: datetime | None, lifts: Row | None = None, ships_from: datetime | None = None) -> Found | None:
    """The first of `words` (commands) the engine took on these rows from `after` on. `lifts`: the issue whose hold a
    word that lifted it said then lets go on, and so ends nothing here (`lifting`). `ships_from`: a `ship` said before
    it ends nothing here (`_whole`)."""
    found = []
    for rid in row_ids:
        for t in engine.history(rid, ledger):
            word = "release" if engine._release_word(t) else t.rule.split(".", 1)[1] \
                if t.rule.startswith("command.") and t.verdict == "proceed" else None
            if word in words and (after is None or t.at >= after) and \
                    not (word == "ship" and ships_from is not None and t.at < ships_from) and \
                    not (lifts is not None and word in lifts_hold(policy) and lifting(lifts, policy, ledger, t.at)):
                found.append((t.at, word, t.actor))
    return _first(found, at)


def lifting(row: Row, policy: PolicySet, ledger: Ledger, at: datetime | None = None) -> bool:
    """Does a word that lifts a hold (lifecycle.yml `hold.lifted_by`), said on the issue at `at` (now: None), lift one
    that stands on it or above it (core.engine `standing`), and that no send-back said (`again`: its `release` ends the
    phase it sent the work back to)? Such a word lets the work go on, as the control plane's `unhold` did
    (cp/intake.py:1203); past the first phase it is no later phase's exit, so neither ends one (`where`) nor is refused
    by its rows (`held`): STK-3668, held by its appetite mid-build, read in its follow-ups once a `ship` said on a
    train that carried one of its items ended its ship, and its `release` was refused by the follow-ups' rows
    (STK-4171; that `ship` ends no ship of work not shipped whole since STK-4188, `_whole`). A `release` said before the work's first ends the first phase all the same: it releases the work."""
    t = engine.standing(engine.lineage(row.id, row.data.get("parent"), ledger), ledger, policy, before=at)
    return t is not None and t.data.get(engine.HELD_BY) != AGAIN_HOLDER


def answer_rule(playbook: str, phase: str, word: str) -> str:
    """The rule the engine records an answer under: answer.<playbook>.<phase>.<word>."""
    return f"{ANSWER}{playbook}.{phase}.{word}"


def read_answer(rule: str) -> tuple[str, str, str] | None:
    """(playbook, phase, word) from an answer's rule, else None."""
    parts = rule.split(".") if rule.startswith(ANSWER) else []
    return (parts[1], parts[2], parts[3]) if len(parts) == 4 else None


def _answered(row: Row, playbook: str, phase: str, words: set[str], ledger: Ledger,
              at: datetime | None) -> Found | None:
    """The first answer the engine took on the issue for this phase, one of `words`."""
    found = []
    for t in engine.history(row.id, ledger):
        got = read_answer(t.rule) if t.verdict == "proceed" else None
        if got and got[:2] == (playbook, phase) and got[2] in words:
            found.append((t.at, got[2], t.actor))
    return _first(found, at)


def _start(row: Row, policy: PolicySet, ledger: Ledger, at: datetime | None) -> Found | None:
    """The issue's start: its first move into the started state, or a host session's take."""
    return _first([(t.at, "start", "") for t in engine.history(row.id, ledger)
                   if t.to_state == policy.start_state or t.rule == engine.TAKEN and t.verdict == "proceed"], at)


def where(row: Row, policy: PolicySet, ledger: Ledger, at: datetime | None = None,
          s: Seen | None = None) -> Where | None:
    """Where the issue is in its playbook's phases at `at` (now, when None): each phase done, now, next or off. None for
    an issue whose playbook the pack does not name."""
    if getattr(ledger, "memo", None) is not None:   # a snapshot of the ledger (core.reads): once per issue and time
        return reads.kept(ledger, ("phases.where", row.id, at), policy, lambda: _where(row, policy, ledger, at, s))
    return _where(row, policy, ledger, at, s)


def _where(row: Row, policy: PolicySet, ledger: Ledger, at: datetime | None, s: Seen | None) -> Where | None:
    book = zoom.playbook_of(row, policy, ledger)
    if book is None:
        return None
    s = seen(ledger) if s is None else s
    stage = checks.stage(str(row.data["project"]), ledger) if row.data.get("project") else None
    turned = set(policy.playbooks.on_by_default(stage, book.name)) if stage and policy.playbooks else set()
    on = [p for p in book.phases if p.optional is None or p.name in turned]
    closed = row.closed is not None and (at is None or row.closed < at)
    done = closed and row.state == policy.done_state
    ends: dict[str, Found] = {}
    back = sent_back(row, book.name, [p.name for p in on], ledger, at)  # the phase it was last sent back to, and when
    for i, p in enumerate(on):                 # a done issue keeps when each phase ended, for `evidence`
        if back and i > back[0] and on[back[0]].name not in ends:
            continue                            # past the phase it was sent back to: nothing ends before that does
        before = [ends[q.name][0] for q in on[:i] if q.name in ends]
        after = max([*before, *([back[1]] if back and i >= back[0] else [])], default=None)    # from the send-back on
        earlier = {w for q in on[:i] for w in q.exit}
        all_ended = len(before) == i
        words = {w for w in p.exit if w in WORDS and (w not in earlier or all_ended)}
        own = {w for w in p.exit if w not in commands.COMMANDS and w not in AGAIN}
        unchecked = _unchecked(row, i, p, words, policy, ledger, s, at, after)
        if unchecked is not None and p.exit_check and owns(row):    # its rows end it: from the pass that read them
            unchecked = _settled(row, book.name, p.name, unchecked, ledger, at)    # saying `end` (`settle`)
        found = [unchecked, _said([row.id], words, policy, ledger, after, at, row if i else None,
                                  _whole(row, policy, s) if "ship" in words else None),
                 _answered(row, book.name, p.name, own, ledger, at) if own else None]
        if got := _first([f for f in found if f and not (back and i >= back[0] and f[0] < back[1])], at):
            ends[p.name] = got
    last = len(on) - 1 if done else max((i for i, p in enumerate(on) if p.name in ends), default=-1)
    steps = []
    for p in book.phases:
        if p not in on:
            steps.append(Step(p.name, OFF, True))
            continue
        i = on.index(p)
        state = DONE if i <= last else NOW if i == last + 1 and not closed else NEXT
        when, by, who = ends.get(p.name, (None, "done" if done else "", ""))
        steps.append(Step(p.name, state, p.optional is not None, when, by, who))
    return Where(_key(row), book.name, tuple(steps), closed and not done)


# --- a phase's own exit word, said on the issue ----------------------------------------------------------------------
def answer(row: Row, text: str, policy: PolicySet, ledger: Ledger) -> tuple[str, str, str] | None:
    """(the playbook, the phase, the word) a comment answers on the issue `row`: its first line is an exit word of a
    phase of the issue's playbook that is no command (commands.answer), said alone. The phase is the first that has the
    word and has not ended by its own word or result: one now or next, or one a later phase ended (a design ends when
    its build's pull request opens, and the `ok` on its render comes after). None for any other comment, an issue whose
    playbook the pack does not name, or a word whose phases all ended on their own."""
    book = zoom.playbook_of(row, policy, ledger)
    if book is None:
        return None
    words = {w for p in book.phases for w in p.exit if w not in commands.COMMANDS}
    said = commands.answer(text, words) if words else None
    if said is None:
        return None
    w = where(row, policy, ledger)
    steps = {s.name: s for s in w.steps} if w else {}
    for p in book.phases:
        st = steps.get(p.name)
        if said[0] in p.exit and st is not None and st.state != OFF and st.by == "":
            return book.name, p.name, said[0]
    return None


def may_answer(policy: PolicySet, playbook: str, phase: str, klass: str, actor: str, person: bool) -> tuple[bool, str]:
    """(may `actor` give the phase's answer for work of class `klass`, who the phase's `who` names). `alone` takes
    anyone's; the owner and a right in people.yml a person's who holds it; a role of the register an agent's, as the
    role is an agent's, or the owner's."""
    who = (policy.playbooks.who(playbook, phase, klass) if policy.playbooks else None) or "owner"
    return may_say(policy, who, actor, person), who


def may_say(policy: PolicySet, who: str, actor: str, person: bool) -> bool:
    """May `actor` say an exit word whose `who` (a phase's, or a project stage's, core.projects) is `who`? `alone`
    takes anyone's; the owner and a right in people.yml a person's who holds it; a role of the register an agent's, as
    the role is an agent's, or the owner's."""
    if who == ALONE:
        return True
    if policy.is_right(who):
        return person and policy.has_role(actor, who)
    return (not person and policy.is_agent(actor)) or (person and actor in policy.owner)


# --- a phase's own rows: what it produces is its exit check (STK-3605) ------------------------------------------------
@dataclass(frozen=True)
class Exit:
    """What a phase's `exit_check` rows say for one issue now (`exit_check`)."""
    playbook: str
    phase: str
    verdict: str                    # END or WAIT; END too where a fact the rows needed could not be read
    why: str                        # the deciding row's `why`
    missing: tuple[str, ...] = ()   # what the facts it names as missing found, in words: blank cells, items no cell names
    unknown: tuple[str, ...] = ()   # the facts it could not read, which hold nothing
    when: tuple[str, ...] = ()      # the deciding row's facts, as written

    @property
    def waits(self) -> bool:
        return self.verdict == WAIT


def first_ran(policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Keep when a phase's rows first ran on this ledger (core.reactions `table_first`), once: the watch's first pass
    whose rules give a phase rows, before it records an event. A phase that began before then is `before_rule`, as an
    issue filed before the filing check first ran is (core.intake `first_ran`): an upgrade holds no phase begun before
    it."""
    from mandately.core import reactions            # it reads core.dispatch, which reads core.intake
    if policy.playbooks and any(p.exit_check for b in policy.playbooks.playbooks.values() for p in b.phases):
        reactions.table_first(FIRST[0], ledger, now, of=FIRST[1])


def began(row: Row, w: Where, phase: str, ledger: Ledger | None = None) -> datetime:
    """When the issue began `phase`: the latest end of a phase before it, else the issue's opening; with `ledger`, no
    earlier than the latest send-back to it or to a phase before it (`sent_back`)."""
    names = [st.name for st in w.steps]
    i = names.index(phase) if phase in names else 0
    out = max((st.at for st in w.steps[:i] if st.at is not None), default=row.opened)
    back = sent_back(row, w.playbook, names, ledger) if ledger is not None else None
    return max(out, back[1]) if back is not None and back[0] <= i else out


def sent_back(row: Row, playbook: str, names: list[str], ledger: Ledger,
              at: datetime | None = None) -> tuple[int, datetime] | None:
    """(the place in `names` of the phase the issue was last sent back to, when) from its `again` records (`again`,
    AGAIN_RULE) before `at`; None when it never was."""
    found = [(t.at, t.rule.removeprefix(f"{AGAIN_RULE}{playbook}.")) for t in engine.history(row.id, ledger)
             if t.rule.startswith(f"{AGAIN_RULE}{playbook}.") and (at is None or t.at < at)]
    if not found:
        return None
    when, phase = max(found)
    return (names.index(phase), when) if phase in names else None


def outcome_number(row: Row, policy: PolicySet, ledger: Ledger) -> int | None:
    """The number of the outcome item the issue serves in its project's list: a request's playbooks.yml `marks.serves`
    metadata (core.intake), an item's `serves` on the plan that lists it (core.plans); None when it names none, or a
    standing issue's key."""
    mark = policy.playbooks.marks.get("serves", "serves") if policy.playbooks else "serves"
    said = str((row.data.get("metadata") or {}).get(mark) or "").strip()
    if said.isdigit():
        return int(said)
    parent = ledger.get(f"board:{row.data['parent']}") if row.data.get("parent") else None
    item = next((i for i in plans.items(parent) if i.key.upper() == _key(row)), None) if parent is not None else None
    return int(item.serves) if item is not None and item.serves and item.serves.isdigit() else None


def columns(row: Row, policy: PolicySet, ledger: Ledger, m: dict | None = None) -> tuple[list[str], list[str]]:
    """(the columns of the issue's matrix, what its project's block says of them that is missing): its playbook's
    `done` (core.playbooks `Playbook.done`), then the columns its project's block adds under `done:`, less those its
    `dropped:` leaves out. A drop without its why (`- watch: n/a, <why>`) leaves the column out and is named missing."""
    m = checks.matrix_of(str(row.data.get("project") or "").strip() or None, ledger) if m is None else m
    book = zoom.playbook_of(row, policy, ledger)
    own = [c["id"] for c in (m or {}).get("done") or ()]
    dropped = {c["id"]: c.get("why") for c in (m or {}).get("dropped") or ()}
    cols = [c for c in dict.fromkeys([*(book.done if book is not None else ()), *own]) if c not in dropped]
    return cols, [f"the block drops `{c}` without why (`- {c}: n/a, <why>`)" for c, why in dropped.items() if not why]


def matrix_named(row: Row, policy: PolicySet, ledger: Ledger):
    """Does the issue's project name a matrix for it: rows, its block's `inventory`, and columns, its playbook's `done`
    with its block's own (`columns`)? NOT_COMPARED while its block was not read since the watch first kept it."""
    m = checks.matrix_of(str(row.data.get("project") or "").strip() or None, ledger)
    return selection.NOT_COMPARED if m is None else bool(m["inventory"] and columns(row, policy, ledger, m)[0])


def matrix_gaps(row: Row, policy: PolicySet, ledger: Ledger, s: Seen | None = None,
                under: bool = True) -> list[str] | None:
    """What keeps the issue's matrix from being full, in words (the 100% rule, the operating company's
    docs/operating-company-runbook/14_program_view.md piece 1); [] when it is full or its project names none
    (`matrix_named`); None while the project's block was not read. Its rows are its project's inventory lines that
    serve its outcome item (`outcome_number`), its columns its playbook's definition of done with its project's own
    (`columns`); the matrix is the one the `plan` tool posted on it (core.plans `mapped`, `data.matrix`). Missing: an
    inventory line that names no outcome item (every issue of the project names it) or no source (`from
    <file>#<heading>`); a column the block drops without why; no matrix, or one for another outcome item; a column the
    matrix lacks (its playbook's or its project's columns changed since it was mapped); a blank cell; a cell that names
    an issue the ledger holds none of, or one closed other than done; a row the inventory no longer holds; and, with
    `under`, an issue under it that no cell names (`unnamed`). Without it, the fact `matrix_cells_full` reads them: a
    child filed without its cell is asked about on the child (core.checks), and its epic stays as planned (STK-4159)."""
    s = seen(ledger) if s is None else s
    m = checks.matrix_of(str(row.data.get("project") or "").strip() or None, ledger)
    if m is None:
        return None
    cols, out = columns(row, policy, ledger, m)
    if not (m["inventory"] and cols):
        return []
    out += [f"the inventory line `{e['row']}` names no outcome item (`, serves <n>`)" for e in m["inventory"]
            if not e.get("serves")]
    n = outcome_number(row, policy, ledger)
    if n is None:
        return out + ["it names no outcome item it serves, so no row of the inventory is its"]
    rows = [e for e in m["inventory"] if e.get("serves") == n]
    out += [f"the inventory line `{e['row']}` names no source (`, from <file>#<heading>`)" for e in rows
            if not e.get("from")]
    mine = row.data.get("matrix") or {}
    if not mine:
        return out + [f"no matrix is on it yet: the `plan` tool's `matrix` maps the {len(rows)} rows of outcome {n}"]
    if mine.get("outcome") != n:
        return out + [f"its matrix maps outcome {mine.get('outcome')}, and it serves outcome {n}"]
    lacking = [c for c in cols if c not in (mine.get("columns") or ())]
    out += [f"its matrix lacks the column{'s' * (len(lacking) != 1)} {', '.join(f'`{c}`' for c in lacking)}"] \
        if lacking else []
    cells = mine.get("cells") or {}
    blank = [f"`{e['row']}`: {c}" for e in rows for c in cols if c not in lacking and not str(
        (cells.get(e["row"]) or {}).get(c) or "").strip()]
    out += [f"{len(blank)} blank cell{'s' * (len(blank) != 1)}: " + "; ".join(blank[:5]) +
            (f"; and {len(blank) - 5} more" if len(blank) > 5 else "")] if blank else []
    named, bad = set(), []
    for r, row_cells in cells.items():
        for c, v in (row_cells or {}).items():
            v = str(v or "").strip()
            if not v or plans.NA.match(v):
                continue
            named.add(v.upper())
            got = s.boards.get(v.upper())
            if got is None or got.closed is not None and got.state != policy.done_state:
                bad.append(f"`{r}`: {c} names {v}, " + ("which is no issue the watch knows" if got is None else
                                                          f"which closed {got.state}"))
    out += bad
    listed = {e["row"] for e in rows}
    out += [f"its matrix maps `{r}`, which is no inventory line of outcome {n} now" for r in cells if r not in listed]
    if under:
        out += [f"{_key(u)} is under it, and no cell names it" for u in _unnamed(row, policy, s, named, listed, cols)]
    return out


def unnamed(row: Row, policy: PolicySet, ledger: Ledger, s: Seen | None = None) -> tuple[list[Row], int | None]:
    """(the issues directly under the issue that its matrix leaves out (`_unnamed`), the outcome item it maps): none
    while its project names no matrix for it, or no matrix of its outcome item is on it yet, as `matrix_gaps` reads."""
    s = seen(ledger) if s is None else s
    m = checks.matrix_of(str(row.data.get("project") or "").strip() or None, ledger)
    mine = row.data.get("matrix") or {}
    if m is None or not mine or not m["inventory"]:
        return [], None
    cols = columns(row, policy, ledger, m)[0]
    n = outcome_number(row, policy, ledger)
    if not cols or n is None or mine.get("outcome") != n:
        return [], None
    named = {str(v).strip().upper() for c in (mine.get("cells") or {}).values() for v in (c or {}).values()}
    listed = {e["row"] for e in m["inventory"] if e.get("serves") == n}
    return _unnamed(row, policy, s, named, listed, cols), n


def _unnamed(row: Row, policy: PolicySet, s: Seen, named: set[str], listed: set[str], cols: list[str]) -> list[Row]:
    """The issues directly under the issue, open or closed done, whose key no cell of its matrix holds (`named`), and
    whose filing names no cell of it either (core.plans `cell_of`: an inventory line in `listed` and a column in
    `cols`)."""
    return [u for u in s.under.get(_key(row), ()) if _key(u) not in named and
            not (u.closed is not None and u.state != policy.done_state) and
            not ((c := plans.cell_of(u)) and c[0] in listed and c[1] in cols)]


COLUMNS = "phases.columns"      # the note that a matrix lacks a column its playbook or project names now (`lacking`)


def lacking(policy: PolicySet, ledger: Ledger, now: datetime) -> list[tuple[str, str]]:
    """Each pass: every open issue whose matrix (`data.matrix`) lacks a column its playbook's `done` or its project's
    block names now, a playbook's definition of done changed on main among them, gets one note naming the columns, once
    for each set of columns (its event keyed by their digest), recorded on the issue. (key, text) of each note recorded
    this pass, for the watch to say on the issue."""
    out = []
    for row in list(seen(ledger).boards.values()):
        mine = row.data.get("matrix") or {}
        if row.closed is not None or not mine:
            continue
        cols = columns(row, policy, ledger)[0]
        missing = [c for c in cols if c not in (mine.get("columns") or ())]
        if not missing:
            continue
        key, digest = _key(row), hashlib.sha256(",".join(cols).encode()).hexdigest()[:12]
        book = zoom.playbook_of(row, policy, ledger)
        text = (f"The matrix of {key} lacks the column{'s' * (len(missing) != 1)} "
                f"{', '.join(f'`{c}`' for c in missing)}, which its playbook `{book.name if book else ''}` or its "
                f"project's block names now, so it is not full until each is mapped (the `plan` tool's `matrix`), or "
                "its block drops it with why.")
        if ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                    event=f"{COLUMNS}:{key}:{digest}", verdict="record", rule=COLUMNS, reason=text)):
            out.append((key, text))
    return out


def facts(row: Row, phase: str, policy: PolicySet, ledger: Ledger, s: Seen, w: Where) -> tuple[dict, dict]:
    """(the lazy facts of a phase's rows for the issue, what each fact found missing, by the fact): core.playbooks
    PHASE_FACTS, and `ended_<phase>` (ENDED_FACT) for a phase before it. A fact that cannot be read is NOT_COMPARED."""
    from mandately.core import reactions            # it reads core.dispatch, which reads core.intake
    found: dict[str, tuple[str, ...]] = {}

    def before_rule() -> bool:
        first = reactions.table_first(FIRST[0], ledger, of=FIRST[1])
        return first is None or began(row, w, phase, ledger) < first

    def filed() -> bool:
        f = intake.filing(row, policy, ledger)
        found["filed"] = tuple(f"{intake.WORDS[p]}" for p in f.missing) if f is not None else ()
        return f is None or not f.missing

    def full(fact: str = "matrix_full", under: bool = True):
        gaps = matrix_gaps(row, policy, ledger, s, under=under)
        if gaps is None:
            return selection.NOT_COMPARED
        found[fact] = tuple(gaps)
        return not gaps

    def watch_listed() -> bool:
        kept = row.data.get(WATCH) or {}
        return bool(kept) and datetime.fromisoformat(kept["at"]) >= began(row, w, phase, ledger)

    def body_changed() -> bool:
        """Its description changed with its first line kept (core.intake `_described`) after its plan was filed and
        after the phase last ended."""
        at = row.data.get(intake.BODY)
        planned_at = _planned_at(row, ledger)
        step = next((st for st in w.steps if st.name == phase), None)
        floor = max([t for t in (planned_at, step.at if step is not None else None) if t is not None], default=None)
        return bool(at) and planned_at is not None and datetime.fromisoformat(at) > floor

    def matrix_moved():
        """The rows or columns of its matrix differ from those kept when the phase ended (`keep_shape`); NOT_COMPARED
        while its project's block was not read."""
        kept, now = (row.data.get(SHAPED) or {}).get(phase), shape_digest(row, policy, ledger)
        return selection.NOT_COMPARED if now is None else kept is not None and kept.get("digest") != now

    def ended(name: str) -> bool:
        """`ended_<phase>`: that phase of its playbook has ended, or is off for it (its project's stage does not turn
        it on)."""
        st = next((x for x in w.steps if x.name == name), None)
        got = st is not None and st.state in (DONE, OFF)
        if not got:
            found[f"{ENDED_FACT}{name}"] = (f"its {name.replace('_', ' ')} phase has not ended",)
        return got

    return _Facts({"before_rule": before_rule, "filed": filed,
                   "matrix_named": lambda: matrix_named(row, policy, ledger), "matrix_full": full,
                   "matrix_cells_full": lambda: full("matrix_cells_full", under=False),
                   "box_passed": lambda: bool(_boxed(row, ledger, s)), "box_asked": lambda: _box_asked(row, ledger, s),
                   "items_shipped": lambda: items_shipped(row, policy, s), "watch_listed": watch_listed,
                   "planned": lambda: _planned_at(row, ledger) is not None, "body_changed": body_changed,
                   "matrix_moved": matrix_moved}, ended), found


class _Facts(dict):
    """A phase's facts by name, and `ended_<phase>` for any phase a row names (core.playbooks ENDED, ENDED_FACT)."""

    def __init__(self, fixed: dict, ended):
        super().__init__(fixed)
        self.ended = ended

    def __missing__(self, name: str):
        if name.startswith(ENDED_FACT):
            return lambda: self.ended(name[len(ENDED_FACT):])
        raise KeyError(name)


def _planned_at(row: Row, ledger: Ledger) -> datetime | None:
    """When the issue's plan was first filed (core.plans `track`, `plan.filed`); None while it has none."""
    if not row.data.get("plan"):
        return None
    return min((t.at for t in engine.history(row.id, ledger) if t.rule == "plan.filed"), default=None)


def shape_digest(row: Row, policy: PolicySet, ledger: Ledger) -> str | None:
    """A digest of the rows and columns of the issue's matrix as its project and playbook name them now: each inventory
    line of its outcome item with what it serves, and each column with its done when; None while the block was not
    read."""
    m = checks.matrix_of(str(row.data.get("project") or "").strip() or None, ledger)
    if m is None:
        return None
    n = outcome_number(row, policy, ledger)
    texts = {c["id"]: c["text"] for c in m.get("done") or ()}
    cols = [(c, texts.get(c, "")) for c in columns(row, policy, ledger, m)[0]]
    rows = sorted(e["row"] for e in m["inventory"] if e.get("serves") == n)
    return hashlib.sha256(json.dumps([rows, cols]).encode()).hexdigest()[:12]


def owns(row: Row) -> bool:
    """Does the issue run its playbook as its own, so the phases' rows are its to meet: it names one (core.engine keeps
    the mark on its row), or it is no item of a plan, which runs the playbook of the issue above it (core.zoom
    `playbook_of`)? An epic's items run its phases, and its own rows hold the epic alone. An issue intake has not routed
    yet is an item when it has a parent."""
    route = row.data.get("route")
    return bool(row.data.get("playbook")) or (route.get("kind") != "item" if route else not row.data.get("parent"))


def exit_check(row: Row, playbook: str, phase: Phase, policy: PolicySet, ledger: Ledger, s: Seen | None = None,
               w: Where | None = None) -> Exit | None:
    """What the phase's `exit_check` rows say for the issue now (core.selection `decide`, first match wins, the facts
    `facts` reads); None for a phase without rows. A row that a fact not read could make hold says END, naming it: what
    cannot be read holds nothing. None too for an item that runs the playbook of the issue above it (`owns`)."""
    if not phase.exit_check or not owns(row):
        return None
    s = seen(ledger) if s is None else s
    w = where(row, policy, ledger, s=s) if w is None else w
    fns, found = facts(row, phase.name, policy, ledger, s, w)
    verdict, decided, unknown = selection.decide(list(phase.exit_check), selection.Facts(fns))
    if verdict is selection.NOT_COMPARED:
        return Exit(playbook, phase.name, END, f"{decided['why']} (not compared)", unknown=tuple(unknown))
    missing = [m for t in decided.get("when") or () if not selection.term(t)[1] for m in found.get(selection.term(t)[0],
                                                                                                     ())]
    return Exit(playbook, phase.name, str(verdict), str(decided["why"]), tuple(missing),
                when=tuple(decided.get("when") or ()))


def waiting(row: Row, phase: str, policy: PolicySet, ledger: Ledger) -> Exit | None:
    """The exit check of the issue's phase `phase` when its rows say WAIT; None for anything else."""
    book = zoom.playbook_of(row, policy, ledger)
    ph = book.phase(phase) if book is not None else None
    e = exit_check(row, book.name, ph, policy, ledger) if ph is not None and ph.exit_check else None
    return e if e is not None and e.waits else None


def held(row: Row | None, word: str, policy: PolicySet, ledger: Ledger) -> Exit | None:
    """The exit check that refuses a person's `word` (`release`, `go`, `ship`) said on the issue now: the phase the word
    would end, as `where` counts it (the first phase, from the one it is in now, not ended and not off, whose exit has
    the word; a word an earlier phase also ends on counts only once every phase before it ended), when its rows say
    WAIT (core.engine). None for anything else, as for a word that ends no phase: a `release` that lifts a hold
    mid-build. So a `ship` said while a held check is the phase now is read against the ship's rows."""
    if row is None or row.kind != "request" or row.closed is not None:
        return None
    book = zoom.playbook_of(row, policy, ledger)
    if book is None or not any(p.exit_check for p in book.phases):
        return None
    w = where(row, policy, ledger)
    steps = list(w.steps) if w is not None else []
    for i, st in enumerate(steps):
        ph = book.phase(st.name)
        if st.state in (DONE, OFF) or word not in ph.exit:
            continue
        before = [q for q in steps[:i] if q.state != OFF]
        if any(word in book.phase(q.name).exit for q in before) and any(q.state != DONE for q in before):
            return None                         # it counts for this phase only once every phase before it ended
        if before and word in lifts_hold(policy) and lifting(row, policy, ledger):
            return None                         # it lifts a hold: the work goes on, and no later phase ends
        e = exit_check(row, book.name, ph, policy, ledger, w=w) if ph.exit_check else None
        return e if e is not None and e.waits else None
    return None


def lacks(e: Exit) -> str:
    """What a waiting exit check lacks, as one clause: the row's `why`, then what its facts found missing."""
    return e.why.rstrip(".") + (f" ({'; '.join(e.missing)})" if e.missing else "")


def refusal(ref: str, word: str, e: Exit, policy: PolicySet) -> str:
    """Why `word` said on `ref` was refused by its phase's rows, in the words its note says."""
    name = e.phase.replace("_", " ")
    return (f"`{word}` refused: {ref}'s {name} phase does not end until what it produces is on the record. "
            f"{lacks(e)}. ({policy.rule(f'playbooks.{e.playbook}.{e.phase}.exit_check')}) Say `{word}` again once "
            "it is there.")


def _unchecked(row: Row, i: int, p: Phase, words: set[str], policy: PolicySet, ledger: Ledger, s: Seen,
               at: datetime | None, after: datetime | None) -> Found | None:
    """The first end of the phase that no reading of its rows judged when it came: its result (RESULTS); and for the
    first phase a `release` said on an issue above that covers it (classes.yml `released_with_parent`, core.engine
    `_released_in`: a parent's release, or one word naming the issues), or the issue's start (`_start`). Its own exit
    words are judged when they are said (core.engine), so they are not among them."""
    found = [_result(p.name, row, policy, ledger, s, at, after)]
    if i == 0 and "release" in words:
        above = [r for r in engine._released_in(row.id, None, policy, ledger) if r != row.id]
        found.append(_said(above, {"release"}, policy, ledger, after, at) if above else None)
    if i == 0 and "release" in p.exit:
        found.append(_start(row, policy, ledger, at))
    return _first([f for f in found if f], at)


def _settled(row: Row, playbook: str, phase: str, result: Found, ledger: Ledger, at: datetime | None) -> Found | None:
    """A phase with rows that an unchecked end would end (`_unchecked`: a result, a cover, a start) ends once they said
    `end` (`settle`): from the later of that end and the record; None before it."""
    rule = f"{ENDED}{playbook}.{phase}"
    t = next((t for t in engine.history(row.id, ledger) if t.rule == rule and (at is None or t.at < at)), None)
    return (max(result[0], t.at), result[1], result[2]) if t is not None else None


def settle(policy: PolicySet, ledger: Ledger, now: datetime) -> int:
    """Each pass: for every open issue that runs its playbook as its own (`owns`), each phase with rows not ended on its
    own word that an unchecked end would end (`_unchecked`: its result; for the first phase a release above that covers
    it, or its start), not settled yet, is read against its rows. `end` records it ended (ENDED, which `where` reads
    from then: at this pass, or, when the deciding row holds `before_rule` or a fact could not be read, at the end it
    settles, so work begun before the rows ran ends when it ended before); `wait` records why once for each reason (WAITS), and that end ends nothing
    yet: a child epic its parent's release covers ends its shape on the first pass its rows say `end`, with no `release`
    of its own. The number recorded."""
    if not policy.playbooks or not any(p.exit_check for b in policy.playbooks.playbooks.values() for p in b.phases):
        return 0
    s, n = seen(ledger), 0
    for row in list(s.boards.values()):
        if row.closed is not None or not owns(row):
            continue
        book = zoom.playbook_of(row, policy, ledger)
        if book is None or not any(p.exit_check for p in book.phases):
            continue
        w = where(row, policy, ledger, s=s)
        on = [st for st in (w.steps if w is not None else ()) if st.state != OFF]
        for i, st in enumerate(on):
            ph = book.phase(st.name)
            if not ph.exit_check or st.by or \
                    any(t.rule == f"{ENDED}{book.name}.{ph.name}" for t in engine.history(row.id, ledger)):
                continue
            earlier = {x for q in on[:i] for x in book.phase(q.name).exit}
            words = {x for x in ph.exit if x in WORDS and (x not in earlier or all(q.state == DONE for q in on[:i]))}
            end = _unchecked(row, i, ph, words, policy, ledger, s, None, began(row, w, ph.name, ledger))
            if end is None:
                continue
            e = exit_check(row, book.name, ph, policy, ledger, s, w)
            key, name = _key(row), ph.name.replace("_", " ")
            if e.waits:
                digest = hashlib.sha256(lacks(e).encode()).hexdigest()[:8]
                n += ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type,
                                              from_state=row.state, event=f"{WAITS}{key}:{ph.name}:{digest}",
                                              verdict="record", rule=f"{WAITS}{book.name}.{ph.name}",
                                              reason=f"Its {end[1]} is on the record, and {name} does not end yet: "
                                                     f"{lacks(e)}."))
                continue
            as_before = "before_rule" in e.when or bool(e.unknown)     # old work, or a fact not read: as it was
            n += ledger.record(Transition(row.id, end[0] if as_before else now, row.state,
                                          asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                          event=f"{ENDED}{key}:{ph.name}", verdict="record",
                                          rule=f"{ENDED}{book.name}.{ph.name}",
                                          reason=f"Its {end[1]} ends {name}: {e.why}."))
    return n


def unstarted(row: Row, policy: PolicySet, ledger: Ledger) -> Exit | None:
    """The exit check of the first phase of the issue's own playbook while that phase has not ended (core.dispatch
    gives none of its items meanwhile): a child its parent's release covers whose rows still wait, with no matrix
    full, as for its own refused `release`. None for anything else."""
    book = zoom.playbook_of(row, policy, ledger) if owns(row) else None
    first = book.phases[0] if book is not None and book.phases else None
    if first is None or not first.exit_check:
        return None
    w = where(row, policy, ledger)
    st = w.steps[0] if w is not None and w.steps else None
    if st is None or st.state == DONE or st.state == OFF:
        return None
    e = exit_check(row, book.name, first, policy, ledger, w=w)
    return e if e is not None and e.waits else None


def holds(row: Row, policy: PolicySet, ledger: Ledger) -> list[str]:
    """What the issue's phases still lack before its close, which ends every phase (lifecycle.yml `landing.holds`
    `exit_check`, core.closing): each phase not ended, and not off, whose rows say WAIT, in words. Empty when none."""
    book = zoom.playbook_of(row, policy, ledger)
    if book is None or not any(p.exit_check for p in book.phases):
        return []
    s = seen(ledger)
    w = where(row, policy, ledger, s=s)
    out = []
    for st in w.steps if w is not None else ():
        ph = book.phase(st.name)
        if st.state in (DONE, OFF) or not ph.exit_check:
            continue
        e = exit_check(row, book.name, ph, policy, ledger, s, w)
        if e is not None and e.waits:
            out.append(f"its {ph.name.replace('_', ' ')} phase lacks it: {lacks(e)}")
    return out


def heard(event: Event, policy: PolicySet, ledger: Ledger) -> None:
    """Keep the latest `## Watch` block said on an issue (WATCH: when, by whom, its lines), a close note's watch list,
    which the fact `watch_listed` reads: a comment, not edited, with the heading and one line or more under it, each a
    thing to watch, or `none: <reason>`. Mandately's own comments are not read."""
    if event.kind != "issue.comment" or event.data.get("edited") or event.actor.id == asks.ASKER.id:
        return
    lines = unescape(str(event.data.get("text") or "")).splitlines()
    start = next((i for i, ln in enumerate(lines) if WATCH_HEADING.match(ln)), None)
    if start is None:
        return
    listed = []
    for ln in lines[start + 1:]:
        if ln.strip().startswith("#"):
            break
        m = WATCH_LINE.match(ln)
        if m:
            listed.append(m["line"])
        elif NONE_LINE.match(ln):
            listed.append(ln.strip())
    row = ledger.get(f"board:{event.ref}")
    if not listed or row is None or row.kind != "request":
        return
    row.data[WATCH] = {"at": event.at.isoformat(), "by": policy.person(event.actor.id), "event": event.id,
                       "lines": listed}
    ledger.put(row)


# --- back to a phase: work whose plan went stale goes back to be shaped again (STK-3605) -------------------------------
@dataclass
class Again:
    """What one pass of `again` did."""
    sent: list[str] = field(default_factory=list)       # "<key>: <phase>": sent back, and held, on this pass
    woken: list[str] = field(default_factory=list)      # the keys whose planner was woken to shape them again
    posted: int = 0                                     # release asks posted
    failed: list[str] = field(default_factory=list)     # "<key>: <why>", tried again on the next pass


def keep_shape(row: Row, phase: str, ended: datetime, policy: PolicySet, ledger: Ledger) -> None:
    """Keep the digest of the issue's matrix rows and columns as they stood when `phase` ended (SHAPED), once for each
    end, which `matrix_moved` reads against them."""
    kept = (row.data.get(SHAPED) or {}).get(phase) or {}
    digest = shape_digest(row, policy, ledger)
    if kept.get("at") == ended.isoformat() or digest is None:
        return
    row.data.setdefault(SHAPED, {})[phase] = {"at": ended.isoformat(), "digest": digest}
    ledger.put(row)


def standing_again(row: Row, ledger: Ledger, policy: PolicySet | None = None) -> Transition | None:
    """The hold a send-back put on the issue, while no word that lifts a hold, or another hold, came after it there."""
    t = engine.standing([row.id], ledger, policy)
    return t if t is not None and t.data.get(engine.HELD_BY) == AGAIN_HOLDER else None


def _again_of(row: Row, book: str, ledger: Ledger) -> Transition | None:
    """The latest send-back of the issue (AGAIN_RULE)."""
    return max((t for t in engine.history(row.id, ledger) if t.rule.startswith(f"{AGAIN_RULE}{book}.")),
               default=None, key=lambda t: t.at)


def again(board, poster, policy: PolicySet, ledger: Ledger, now: datetime, register: list | None = None,
          holding: bool = True, asking: bool = True) -> Again:
    """One pass: for every open issue that runs its playbook as its own (`owns`), each phase with `again` rows that has
    ended on its own word or result is read against them (core.selection `decide`, `facts`). `again` (with `holding`,
    the board's `dispatch` write) records the send-back on the issue (AGAIN_RULE, the deciding row's why), from which
    `where` reads the phase as now again, and holds it as core.appetite holds (a `hold` said by Mandately, AGAIN_HOLD),
    so nothing more of it is given out; the planning role's agent (core.dispatch `drafter`) is woken on it once to shape
    it again, after the hold's stop where a reaction stops held work (`_wake`), and `brief` tells it the hold is for that. Once it was shaped again (`_reshaped`) and the phase's own `exit_check` rows say `end`, one ask (with
    `asking`) goes to the people who hold `release`, in the appetite ask's shape: `release` lifts the hold and ends the phase on its word, which its rows
    read as any exit word. New (STK-3605): the control plane routed a "Shape:" title to its planner (cp/steps/
    dispatch.py:239-243 `lane_of`) and never sent a plan back when its brief changed."""
    res = Again()
    if not policy.playbooks or not any(p.again for b in policy.playbooks.playbooks.values() for p in b.phases):
        return res
    s = seen(ledger)
    for row in list(s.boards.values()):
        book = zoom.playbook_of(row, policy, ledger) if row.closed is None and owns(row) else None
        if book is None or not any(p.again for p in book.phases):
            continue
        w = where(row, policy, ledger, s=s)
        for st in w.steps if w is not None else ():
            ph = book.phase(st.name)
            if not ph.again or st.state != DONE or st.at is None:
                continue
            keep_shape(row, ph.name, st.at, policy, ledger)
            fns, found = facts(row, ph.name, policy, ledger, s, w)
            verdict, decided, _ = selection.decide(list(ph.again), selection.Facts(fns))
            if verdict != "again" or not holding:
                continue                        # NOT_COMPARED sends nothing back, as `stay` does
            _send_back(row, book.name, ph.name, st.at, str(decided["why"]), found, now, ledger, res)
            break
    _wake(board, register, policy, ledger, res)
    if asking:
        _ask(poster, policy, ledger, now, res)
    return res


def _send_back(row: Row, book: str, phase: str, ended: datetime, why: str, found: dict, now: datetime, ledger: Ledger,
               res: Again) -> None:
    key = _key(row)
    missing = [m for ms in found.values() for m in ms]
    words = why.rstrip(".") + (f" ({'; '.join(missing)})" if missing else "")
    name = phase.replace("_", " ")
    sent = Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                      event=f"{AGAIN_RULE}{key}:{phase}@{ended.isoformat()}", verdict="record",
                      rule=f"{AGAIN_RULE}{book}.{phase}", reason=f"Sent back to {name}: {words}.")
    if not ledger.record(sent):
        return
    ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                             event=f"{AGAIN_HOLD}{key}@{now.isoformat()}", verdict="proceed", rule="command.hold",
                             reason=f"Held: sent back to {name}. {words}. Nothing more of it starts until a person "
                                    "who holds `release` says `release` once it is shaped again.",
                             data={engine.HELD_BY: AGAIN_HOLDER}))
    row = ledger.get(row.id)
    row.data["again"] = {"event": sent.event, "phase": phase, "why": words, "woken": False}
    ledger.put(row)
    res.sent.append(f"{key}: {phase}")


def _wake(board, register: list | None, policy: PolicySet, ledger: Ledger, res: Again) -> None:
    """Wake the planning role's agent once on each issue a send-back holds and nobody was woken for yet. Where a
    reaction stops a held issue's tree (lifecycle.yml `stop: tree` on `hold.stands`), only once that stop is done
    (`_stopped`): it cancels every run going on the issue, and it runs after this pass, so a planner woken with the
    send-back was cancelled seconds later and the issue was shaped by nobody (all 7 send-backs from 17 November to 6
    December 2026: STK-3667, STK-3668, STK-4269, STK-3672)."""
    from mandately.core import dispatch, roles  # dispatch reads core.intake, which reads this module's peers
    stops = any(r.stop and r.on == "hold.stands" for r in policy.reactions)
    due = [r for r in ledger.rows(kind="request", open_only=True) if r.closed is None and (r.data.get("again") or {}).get("woken")
           is False and (not stops or _stopped(r))]
    if not due:
        return
    role = dispatch.drafter(register or [])
    agent = roles.agent_id(board, register, role.name) if role is not None else None
    for row in due:
        key, kept = _key(row), row.data["again"]
        if agent is None or not offers(board, "runs"):
            res.failed.append(f"{key}: no agent of a role that may plan is on the board to shape it again")
            continue
        text = (f"{key} was sent back to {kept['phase'].replace('_', ' ')}: {kept['why']}. Shape it again: bring its "
                "plan, and its matrix where its project lists an inventory, in line with its description, with the "
                "`plan` tool. Its release is asked of a person once what the phase produces is on the record.")
        try:
            board.wake(key, agent, text)
        except Exception as err:  # noqa: BLE001 - WritesOff, a refusal: the next pass wakes it
            res.failed.append(f"{key}: waking its planner to shape it again: {err}")
            continue
        kept["woken"] = True
        ledger.put(row)
        res.woken.append(key)


def _stopped(row: Row) -> bool:
    """Is the stop of the hold that stands on the issue done: kept whole on its row (core.reactions TREE), neither
    part way (`pending`) nor undone by a lift (`restored`)?"""
    from mandately.core import reactions            # it reads core.dispatch, which reads core.intake
    tree = row.data.get(reactions.TREE) or {}
    return bool(tree.get("hold")) and not tree.get("pending") and not tree.get("restored")


RESHAPES = ("plan.filed", "plan.matrix", "plan.drafted")     # the planner's records that shape work (core.plans)


def _reshaped(row: Row, since: datetime, policy: PolicySet, ledger: Ledger) -> bool:
    """Was the issue shaped again since `since`: a plan, a matrix or a draft kept on it (core.plans), or an agent's run
    on it that finished well (its planner read it and left it as it is)?"""
    if any(t.rule in RESHAPES and t.at > since for t in engine.history(row.id, ledger)):
        return True
    ok = policy.run_state("run.finished", "ok")
    return any(r.closed is not None and r.closed > since and r.state == ok for r in seen(ledger).runs.get(_key(row), ()))


def _ask(poster, policy: PolicySet, ledger: Ledger, now: datetime, res: Again) -> None:
    """One release ask for each issue a send-back holds that was shaped again since (`_reshaped`) and whose phase's own
    rows say `end` again, in the appetite ask's shape, once for each hold (its event), through the watch's poster."""
    for row in list(ledger.rows(kind="request", open_only=True)):
        t = standing_again(row, ledger, policy) if row.closed is None and row.data.get("again") else None
        book = zoom.playbook_of(row, policy, ledger) if t is not None else None
        sent = _again_of(row, book.name, ledger) if book is not None else None
        ph = book.phase(sent.rule.rsplit(".", 1)[1]) if sent is not None else None
        if ph is None:
            continue
        if not _reshaped(row, sent.at, policy, ledger):
            continue                            # its planner has not shaped it again yet
        e = exit_check(row, book.name, ph, policy, ledger)
        if e is not None and e.waits:
            continue                            # it is being shaped again: its rows say what it still lacks
        key = _key(row)
        raised = Event("board", "again", t.at, key, asks.ASKER, id=t.event)
        if ledger.get(asks.row_id(key, raised)) is not None:
            continue                            # asked about this hold already, answered or closed
        name = ph.name.replace("_", " ")
        who = [x for x in asks.holders(policy, "release") if not policy.is_agent(x)]
        ask = asks.Ask(
            ref=key, needs="release", who=who,
            what=f"{key} was sent back to {name} and is shaped again. Should it go on?",
            why=f"{row.data['again']['why']}. Its {name} is on the record again"
                + (f": {e.why.rstrip('.')}" if e is not None else "") + f". ({policy.rule(AGAIN_ASK)})",
            options=[("release", f"{key} goes on with the plan it was shaped again with"),
                     ("hold", f"{key} stays held, and nothing more of it runs until someone says otherwise")],
            recommended="release", if_no_answer=f"{key} stays held: none of its items goes to an agent.",
            holds=t.event)
        made, why = asks.post(ask, raised, policy.rule(AGAIN_ASK), now, poster, ledger)
        if made is not None and why is None:
            res.posted += 1
        elif why is not None:
            res.failed.append(f"{key}: its release ask: {why}")


# --- each phase's window, for Flows · Issues --------------------------------------------------------------------------
@dataclass(frozen=True)
class Performance:
    """One phase of one playbook over a window, read through `where`."""
    playbook: str
    phase: str
    ended: int = 0                              # items whose phase ended in the window, by its own word or result
    hours: tuple[float, ...] = ()               # each one's time in it: from the phase before's end, else its opening
    now: int = 0                                # items in it now (at the window's end)
    by: dict[str, int] = field(default_factory=dict)     # what ended it, each: a word, or its result (Step.by)
    again: int = 0                              # answers in AGAIN that sent it back in the window

    @property
    def median_h(self) -> float | None:
        return round(statistics.median(self.hours), 2) if self.hours else None

    @property
    def recorded(self) -> bool:
        """Anything recorded for the phase in the window, or an item in it now."""
        return bool(self.ended or self.now or self.again)


def evidence(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime,
             s: Seen | None = None) -> dict[tuple[str, str], Performance]:
    """Each playbook phase's window [since, until), by (playbook, phase), over every issue `where` places at `until`:
    the items whose phase ended in it by its own word or result (a phase a later one ended has no time of its own, and
    is not counted), their median time in it, what ended each, the items in it at `until`, and the answers in AGAIN
    said for it in the window. An issue counts toward its own playbook's phases, as `where` reads it."""
    s = seen(ledger) if s is None else s
    acc: dict[tuple[str, str], dict] = {}

    def slot(book: str, phase: str) -> dict:
        return acc.setdefault((book, phase), {"ended": 0, "hours": [], "now": 0, "by": {}, "again": 0})

    for row in s.boards.values():
        w = where(row, policy, ledger, until, s)
        if w is None:
            continue
        for i, st in enumerate(w.steps):
            if st.state == NOW:
                slot(w.playbook, st.name)["now"] += 1
            if st.at is None or not since <= st.at < until:
                continue
            began = max((e.at for e in w.steps[:i] if e.at is not None and e.at <= st.at), default=row.opened)
            x = slot(w.playbook, st.name)
            x["ended"] += 1
            x["hours"].append(round((st.at - began).total_seconds() / 3600, 2))
            x["by"][st.by] = x["by"].get(st.by, 0) + 1
        for t in engine.history(row.id, ledger):
            got = read_answer(t.rule) if t.verdict == "proceed" and since <= t.at < until else None
            if got and got[0] == w.playbook and got[2] in AGAIN:
                slot(got[0], got[1])["again"] += 1
            sent = t.rule.removeprefix(AGAIN_RULE).split(".") if t.rule.startswith(AGAIN_RULE) else ()
            if len(sent) == 2 and sent[0] == w.playbook and since <= t.at < until:    # Mandately sent it back
                slot(sent[0], sent[1])["again"] += 1
    return {k: Performance(k[0], k[1], v["ended"], tuple(v["hours"]), v["now"], v["by"], v["again"])
            for k, v in acc.items()}
