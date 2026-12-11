# SPDX-License-Identifier: BUSL-1.1
"""Zoom and exceptions (STK-2763): how much of the work a person sees, and what brings them in. The design is the
outcome layer's (the operating company's docs/operating-company-runbook/08_outcome_layer.md "Zoom", its page pages/playbooks.html
"Zoom and exceptions", and the review 08b, recommendation 7). Watching and deciding are apart: a zoom makes reads,
never asks, and only an exception asks.

Depth. An item's class sets how much of it reaches the people who hold `release`, as reads: classes.yml `depth` of
its class (the default pack's A and B `full`, C `accept`, D and E `result`; core.policy, STK-3333):

- `full` (`FULL`): every point the ledger records: each plan change, each `release`, `go` and `ship` said on it, its
  merged change and its close.
- `accept` (`ACCEPT`): its release and its acceptance: the `release`, the `go` and the `ship`, its merged change and its
  close. These are the points such an item is asked about already; an item of a `result` class read at an `accept`
  class is read there instead.
- `result` (`RESULT`): a merged change, and the close, done or cancelled.

A depth never adds an ask: it decides which reads are made.

The roll-up. The unit is the item's project (a board project whose `## Outcomes` block has an outcome list,
core.checks), else its request with the issues under it (core.checks `request_of`), else the top of its lineage. The
unit's class is its highest item's; with playbooks.yml `zoom.sensitive_d` set to n, n or more of its items of a class
with classes.yml `sensitive_reads_as` (the default pack's D, as C) whose change merged with a path in sensitive.yml make
it at least that class. Each item reads at its unit's depth when that is deeper than its own.

The zoom. A person sets it on the project, `zoom:` in `## Outcomes` (core.playbooks), or, on a request whose project
has no outcome list, with the board mark the pack names (playbooks.yml `marks.zoom`). Its value is a class, the depth to read
the unit's items at (an item of a `full` class stays at its own), or phases: `plan` reads every plan change, `build` every merged change,
and any other phase of the item's playbook its exit words that Mandately reads (`release`, `go`, `ship`). A zoom on
phases reads those points and nothing else; items of a `full` class still read at their own depth. A zoom never asks, never
assigns anyone and never changes who decides.

A read is a transition on the item's row, `zoom.read@<version>` with the verdict `record`, at the event that made it,
recorded once whether the board's writes are on or off. Its event id is `<the event's id>#read:<point>:<by>`, and its
data carries the `point` and `by`: the class whose depth it read at, `zoom` for a zoom on phases, or `rework` (below).
Nothing is posted for a read: the `inbox` tool lists those of the last `READ_DAYS` days, apart from the asks
(core.tools), and then it leaves.

The exceptions. Each brings the people who hold `release` in with one ask, in the one ask shape (core.asks), and is a
transition on the issue it is posted on, with the verdict `ask` and the rule `zoom.<kind>@<version>`, recorded once
whether or not the board's writes are on. Its event id is fixed by the occurrence (`Finding.id`), so the same one never
asks twice. With writes on, outside the watch week, the watch posts each that still holds and has no ask yet, before
dispatch (`post`); one that no longer holds closes its ask as moved (`settle`). An ask on the control issue (a shift's,
and the rework ask when it goes there) is posted only with all five of the board's writes on, as the shift's own posts
are (core.policy `Writes`); an ask on the item itself (rework with no control issue) with `asks`, as the checks' asks
are. One held back is still recorded, and posted on the first pass that may post it while it holds.

- A check fails: the check's own ask (core.checks). Nothing is added here; the inbox marks it `check`.
- A request passes its appetite: core.appetite's hold and its one ask (STK-3028), on the request, against its
  playbook's appetites added up. Nothing is added here; the inbox marks that ask `appetite` (its rule `APPETITE`).
  `runs_by_phase` attributes an item's counted runs (core.metrics `counted_runs`) to `plan` and `build` by core.phases'
  definition (`run_phase`): on a request, a run by the agent of a role that may plan is `plan`'s until the first issue
  under it starts (moves into the started state, or has a run); every other run on it, and every run on an issue under
  it, is `build`'s. It asks nothing.
- Cost passes its line: a task's runs past its budget's `task` cap ask once already (core.spend). Nothing is added; the
  inbox marks that ask `cost`.
- Rework passes its line: an item had rework when the Reviewer asked for changes on it or a review asked for changes
  on its pull request, it went back into review a second time, or it was reopened (`rework`), by a person or a role:
  the repeats loop opening a request again for its class is no rework (`_own_reopens`, STK-5330). Only work counts
  (`work_of`): a playbook's requests and the items planned under them, each by its own playbook, else its request's,
  never the pack's default for an item that has none (STK-5330: build items counted as `change` under an `epic`). An
  ask's own issue, a step and host-session work are no playbook's items. With playbooks.yml
  `zoom.rework`, a playbook's rate over its last `window` closed items that passes its line asks once per crossing, on
  the control issue (core.control), else on the item that crossed it. Its reply `zoom` reads each plan change of that
  playbook's items while a crossing stands; `ok` changes nothing. A reply stands for its playbook up to the rate it
  was asked at (`accepted`), not for that crossing alone: a later crossing at that rate or under asks nothing, and a
  `zoom` reads its plan changes again. A rate that dips under its line and crosses again is the one the person
  answered about (17 asks on one control issue in 6 days, though 3 were answered `ok`, STK-5112). Once more items of
  the window had rework than that, it asks again, its question naming the reply it passed. A crossing nobody answered
  asks again at the next crossing. Rules stay pull requests (core.proposals): the ask never changes classes.yml or
  delegation.
- A shift starts or ends: each `shift.raised` and `shift.ended` the rules recorded (core.shift) asks once on the control
  issue. A start offers `ok` (it stands until its exit) and `shift end`; an end offers `ok` and `shift`, the control
  issue's words (core.control). An end a person's `shift end` made asks nothing. Those asks, and the rework ask,
  close on one of their replies from a person who holds `release` (`ok` and `zoom` are read here, `reply`, on the
  issue's comments and on the words given on the stack's page, core.words).

What the exceptions would ask once writes go on is the preview's (core.adoption `preview`, STK-3285), which replaced
the shadow read `would_ask`; `reads` gives the reads by depth and zoom.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from mandately.core import asks, checks, commands, control, engine, intake, metrics, plans, selection, shift
from mandately.core import reads as read_side
from mandately.core.events import Event
from mandately.core.ledger import BASE, Ledger, Row, Transition, forwarded, given_in, made_from
from mandately.core.playbooks import CLASS, Playbook, book_of, zoom_of
from mandately.core.policy import ACCEPT, FULL, RESULT, PolicySet
from mandately.core.roles import Role

POINTS = {FULL: ("plan", "release", "go", "ship", "merged", "closed"),
          ACCEPT: ("release", "go", "ship", "merged", "closed"),
          RESULT: ("merged", "closed")}
WORDS = ("release", "go", "ship")           # the exit words the ledger records as a person's word on the item
PHASE_POINTS = {"plan": "plan", "build": "merged"}     # phases that end on their result, and the point that records it
READ, KINDS = "zoom.read", ("check", "appetite", "cost", "rework", "shift")
APPETITE = "playbooks.appetite"           # core.appetite's RULE: its ask's rule
READ_DAYS = 7                               # a read leaves the inbox this many days after it was made
NEEDS = "release"                           # every exception asks the people who hold the right that releases
PROJECT_ZOOM = "zoom:initiative:"             # a ledger mark: a project's zoom as its block last said (its name from
#                                             before STK-3055, kept so a ledger keeps its zooms)
REWORK = "zoom:rework:"                     # a ledger mark: a playbook's rework crossing that stands, JSON
REVIEW_STATUS = "in_review"                 # the board status a second return to review is counted on


def _key(row: Row) -> str:
    return row.id.removeprefix("board:")


def _rank(klass: str | None, policy: PolicySet) -> int:
    """A class's place, highest first (A is 0), in classes.yml's order; an unknown one after them all."""
    order = list(policy.classes)
    k = klass or policy.default_class
    return order.index(k) if k in order else len(order)


def higher(a: str | None, b: str | None, policy: PolicySet) -> str:
    """The higher of two classes: its depth is the deeper."""
    a, b = a or policy.default_class, b or policy.default_class
    return a if _rank(a, policy) <= _rank(b, policy) else b


# --- the unit and its roll-up ----------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Unit:
    kind: str                       # project or request
    key: str                        # the project's name, or the request's key
    items: tuple[Row, ...]          # every issue of it, open or closed
    own: str                        # its highest item's class
    klass: str                      # its class after the roll-up
    sensitive_d: int                # its items merged on a sensitive path of a class with `sensitive_reads_as`
    zoom: tuple[str, ...]           # its zoom: one class, or phases; () for none


def _boards(ledger: Ledger) -> list[Row]:
    return list(read_side.memo(ledger, "zoom.boards",
                               lambda: [r for r in read_side.peek(ledger, "request") if "/" not in _key(r)]))


def _merged(policy: PolicySet) -> set[str]:
    return {policy.change_state("pr.merged"), policy.change_state("push.main")} - {None}


def _changes(ledger: Ledger) -> dict[str, list[Row]]:
    """Each issue's change rows, by the issue its title or branch names (`data.issue`) or a ref."""
    def make() -> dict[str, list[Row]]:
        out: dict[str, list[Row]] = {}
        for r in read_side.peek(ledger, "land"):
            for k in metrics.change_issues(r):
                out.setdefault(k, []).append(r)
        return out
    return {k: list(v) for k, v in read_side.memo(ledger, "zoom.changes", make).items()}


def on_sensitive(row: Row, policy: PolicySet, changes: dict[str, list[Row]]) -> bool:
    """Did a change of the issue merge with a path in sensitive.yml? Its paths as the merge brought them."""
    merged = _merged(policy)
    return any(c.state in merged and policy.sensitive(list(c.data.get("paths") or []))
               for c in changes.get(_key(row).upper(), ()))


def unit_of(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None = None,
            changes: dict[str, list[Row]] | None = None) -> Unit:
    """The unit the issue belongs to, rolled up: its project with an outcome list, else its request and the issues
    under it."""
    changes = _changes(ledger) if changes is None else changes
    project = row.data.get("project")
    boards = _boards(ledger)
    if project and checks.outcome_list(project, ledger):
        items = [r for r in boards if r.data.get("project") == project]
        kind, key = "project", str(project)
        zoom = tuple(z for z in (ledger.marks(f"{PROJECT_ZOOM}{project}").get(f"{PROJECT_ZOOM}{project}") or "")
                     .split(",") if z)
    else:
        req = checks.request_of(row, policy, ledger, register) or checks._own(checks._lineage(row, ledger))[-1]
        kind, key = "request", _key(req)
        under, seen = {_key(req)}, True
        while seen:                                 # every issue whose own lineage reaches the request, but an
            seen = False                            # ask's own issue (`asks.is_issue`): no work, and no class
            for r in boards:
                if _key(r) not in under and intake.sub_issue(r) and str(r.data["parent"]).upper() in under and \
                        not asks.is_issue(r, policy):
                    under.add(_key(r))
                    seen = True
        items = [r for r in boards if _key(r) in under]
        marks = policy.playbooks.zoom_mark if policy.playbooks else "zoom"
        try:
            zoom = zoom_of((req.data.get("metadata") or {}).get(marks))
        except ValueError:
            zoom = ()                               # a mark Mandately cannot read: no zoom
    own = min((r.impact or policy.default_class for r in items or [row]), key=lambda k: _rank(k, policy))
    lines = policy.playbooks.lines if policy.playbooks else None
    counts: dict[str, int] = {}                     # a class read higher -> its items merged on a sensitive path
    for r in items:
        reads_as = policy.classes[k].sensitive_reads_as if (k := r.impact or policy.default_class) in policy.classes \
            else ""
        if reads_as and on_sensitive(r, policy, changes):
            counts[k] = counts.get(k, 0) + 1
    klass = own
    for k, n in counts.items():
        if lines and lines.sensitive_d and selection.decide(policy.tables["rollup"],
                                                            {"sensitive_over": n >= lines.sensitive_d})[0] == "reads_higher":
            klass = higher(klass, policy.classes[k].sensitive_reads_as, policy)
    return Unit(kind, key, tuple(items), own, klass, sum(counts.values()), zoom)


def book_name(row: Row, policy: PolicySet, ledger: Ledger) -> str:
    """The name of the item's playbook: its own, else the nearest one above it in its own work (its request's), else
    the pack's `default`; "" for none."""
    return book_of(next((r.data["playbook"] for r in checks._own(checks._lineage(row, ledger))
                         if r.data.get("playbook")), None), policy.playbooks)


def playbook_of(row: Row, policy: PolicySet, ledger: Ledger) -> Playbook | None:
    """The item's playbook (`book_name`); None for one the pack does not name."""
    return policy.playbooks.playbooks.get(book_name(row, policy, ledger)) if policy.playbooks else None


def is_class(zoom: tuple[str, ...], policy: PolicySet) -> bool:
    """Is the zoom one of classes.yml's classes (`C`), not phases?"""
    return len(zoom) == 1 and zoom[0] in policy.classes


def depth(klass: str | None, policy: PolicySet) -> str:
    """How much of an item of class `klass` is read: its classes.yml `depth`; RESULT for a class the file lacks."""
    c = policy.classes.get(klass or policy.default_class)
    return c.depth if c is not None else RESULT


def _phase_points(row: Row, phases: tuple[str, ...], policy: PolicySet, ledger: Ledger) -> set[str]:
    book = playbook_of(row, policy, ledger)
    out = {PHASE_POINTS[p] for p in phases if p in PHASE_POINTS}
    for p in phases:
        ph = book.phase(p) if book else None
        out |= {w for w in (ph.exit if ph else ()) if w in WORDS}
    return out


def reads_for(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None = None,
              changes: dict[str, list[Row]] | None = None) -> list[tuple[str, set[str]]]:
    """Why each point of the item is read, in order: (`zoom`, its points) for a zoom on phases, (`rework`, {plan}) while
    its playbook's rework ask was answered `zoom`, and (the class it reads at, its depth's points)."""
    unit = unit_of(row, policy, ledger, register, changes)
    rolled = higher(row.impact, unit.klass, policy)
    out: list[tuple[str, set[str]]] = []
    z = unit.zoom
    if is_class(z, policy):
        rolled = higher(rolled, z[0], policy)
    elif z and not CLASS.match(z[0]):              # one letter is a class the file lacks: no zoom
        out.append(("zoom", _phase_points(row, z, policy, ledger)))
        if depth(rolled, policy) != FULL:
            rolled = None                           # the zoom says what is read; A and B keep their own depth
    book = playbook_of(row, policy, ledger)
    if book is not None and book.name in zoomed(ledger):
        out.append(("rework", {"plan"}))
    if rolled is not None:
        out.append((rolled, set(POINTS[depth(rolled, policy)])))
    return out


# --- reads -----------------------------------------------------------------------------------------------------------
def note(event: Event, ledger: Ledger) -> None:
    """Keep the zoom of the event's project, when the event carries its block; a block with a mistake is left as the
    last one read, as core.checks leaves its list."""
    from mandately.core.playbooks import BlockError, block
    text = checks.block_of(event)
    if text is None:
        return
    try:
        found = block(text) if text.strip() else None
    except BlockError:
        return
    name = f"{PROJECT_ZOOM}{event.data['project']}"
    value = ",".join(found.zoom) if found and found.zoom else None
    if ledger.marks(name).get(name) != value:
        ledger.set_mark(name, value)


def _points(event: Event, t: Transition, planned: Row | None, policy: PolicySet,
            ledger: Ledger) -> list[tuple[str, str, str]]:
    """(issue, point, what happened) for each point the event recorded."""
    out: list[tuple[str, str, str]] = []
    if planned is not None:
        filed = next((x for x in ledger.transitions(planned.id) if x.event == f"{event.id}#plan"), None)
        out.append((_key(planned), "plan", filed.reason if filed else "its plan changed."))
    row = ledger.get(t.row_id)
    if row is None:
        return out
    if event.source == "board" and row.kind == "request" and t.verdict == "proceed" and \
            t.rule.startswith("command.") and (word := t.rule.split(".", 1)[1]) in WORDS:
        out.append((_key(row), word, f"{t.actor} said `{word}`."))
        for x in ledger.transitions(since=event.at):        # the same word, said for other issues
            if forwarded(x) and x.data[BASE] == event.id and x.rule == t.rule and x.row_id.startswith("board:"):
                out.append((x.row_id.removeprefix("board:"), word, f"{t.actor} said `{word}` on {event.ref}."))
    if row.kind == "land" and t.to_state in _merged(policy) and t.from_state not in _merged(policy) and \
            row.data.get("issue"):
        out.append((str(row.data["issue"]).upper(), "merged", f"{row.id.removeprefix('git:')} merged."))
    if event.source == "board" and row.kind == "request" and row.closed is not None and t.to_state == row.state and \
            policy.terminal(t.to_state) and not (t.from_state and policy.terminal(t.from_state)):
        out.append((_key(row), "closed", "done." if t.to_state == policy.done_state else f"{t.to_state}."))
    return out


def track(event: Event, t: Transition | None, planned: Row | None, policy: PolicySet, ledger: Ledger,
          register: list[Role] | None = None) -> int:
    """After the watch recorded `event` (its transition `t`, and the plan it changed, `planned`): keep the project's
    zoom and what a merge or a review brought, close an exception's ask a person's `ok` or `zoom` answers, and record
    the item's read when the event is a point its depth or zoom reads. How many reads it recorded."""
    if t is None:
        return 0
    note(event, ledger)
    _keep(event, t, ledger)
    _answer(event, t, policy, ledger)
    n, changes = 0, None
    for issue, point, what in _points(event, t, planned, policy, ledger):
        row = ledger.get(f"board:{issue}")
        if row is None or "/" in issue:
            continue
        changes = _changes(ledger) if changes is None else changes
        by = next((b for b, pts in reads_for(row, policy, ledger, register, changes) if point in pts), None)
        if by is None:
            continue
        why = {"zoom": "its zoom", "rework": "the rework zoom"}.get(by, f"class {by}'s depth")
        eid, data = made_from(t, f"#read:{point}:{by}", point=point, by=by)    # `t` is the event's (core.engine)
        n += ledger.record(Transition(row.id, event.at, row.state, asks.ASKER.id, asks.ASKER.type,
                                      from_state=row.state, event=eid, verdict="record", rule=policy.rule(READ),
                                      reason=f"{issue}, read at {why}: {what}", data=data))
    return n


def _keep(event: Event, t: Transition, ledger: Ledger) -> None:
    """Keep on a change's row each review that asked for changes (`changes_requested`, its event id): `rework` reads
    them. The paths its merge brought, which the roll-up reads, the engine keeps as it records the merge (core.engine
    `_learn`)."""
    row = ledger.get(t.row_id)
    if row is None or row.kind != "land":
        return
    if event.kind == "pr.review" and event.data.get("state") == "changes_requested" and \
            event.id not in (row.data.get("changes_requested") or []):
        row.data.setdefault("changes_requested", []).append(event.id)
        ledger.put(row)


def reply(row: Row, text: str) -> str | None:
    """The reply an exception's ask (`row`, its rule `zoom.`) takes from a comment `text`, as its pass reads it: the word
    on the first line (`ok`, `zoom`), with nothing after it but a note (`: ...` or `- ...`), when it is one of the ask's
    replies and the ask waits (posted, or still to post); else None. The stack's word path takes the same (core.words)."""
    if row.closed is not None or row.state not in ("open", "unposted") or \
            not str(row.data.get("rule") or "").startswith("zoom."):
        return None
    lines = [ln for ln in str(text or "").strip().splitlines() if ln.strip()]
    m = commands._FIRST.match(lines[0].strip()) if lines else None
    rest = commands._STRIP.sub("", m.group("rest") or "").strip() if m else ""
    if m is None or (rest and not (rest.startswith(":") or rest.startswith("- "))):
        return None
    word = m.group("word").lower()
    return word if word in (row.data.get("replies") or []) else None


def _answer(event: Event, t: Transition, policy: PolicySet, ledger: Ledger) -> None:
    """Close each exception ask on the comment's issue that takes the word on its first line (`reply`), from a person
    who holds `release`: on the board, or given on the stack's page (core.words). `shift` and `shift end` are the
    control issue's words: `settle` reads those."""
    if event.kind != "issue.comment" or event.data.get("edited") or event.actor.type != "person":
        return
    who = policy.person(event.actor.id)
    if policy.is_agent(who) or not policy.has_role(who, NEEDS):
        return
    text = str(event.data.get("text") or "")
    for row in asks.waiting(event.ref, ledger):
        word = reply(row, text)
        if word is not None and row.opened <= event.at:
            asks.answered(row, Transition(row.id, event.at, row.state, who, "person", event=event.id,
                                          data=given_in(event),
                                          rule=f"zoom.{word}"), ledger)


# --- exceptions ------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Finding:
    kind: str                       # rework or shift
    issue: str                      # the issue it is posted on
    id: str                         # its event id: fixed by the occurrence
    found: str                      # what was found, one sentence
    what: str                       # the ask's question
    options: tuple[tuple[str, str], ...]
    recommended: str
    if_no_answer: str
    replies: bool = False           # its options are its own replies (`ok`, `zoom`, `shift`, `shift end`)
    control: bool = False           # posted on the control issue: only with all five writes (`post`)

    def ask(self, policy: PolicySet) -> asks.Ask:
        who = [p for p in asks.holders(policy, NEEDS) if not policy.is_agent(p)]
        return asks.Ask(ref=self.issue, needs=NEEDS, who=who, what=self.what,
                        why=f"{self.found} ({policy.rule(f'zoom.{self.kind}')})", options=list(self.options),
                        recommended=self.recommended, if_no_answer=self.if_no_answer, own_replies=self.replies)


def _ids(row_id: str, ledger: Ledger) -> dict[str, Transition]:
    return {t.event: t for t in ledger.transitions(row_id)}


def _started_at(row: Row, policy: PolicySet, ledger: Ledger, runs: dict[str, list[Row]]) -> datetime | None:
    """When the issue started: it moved into the started state, or its first run opened."""
    at = [t.at for t in ledger.transitions(row.id) if t.to_state == policy.start_state]
    at += [r.opened for r in runs.get(_key(row), ())]
    return min(at, default=None)


def runs_by_phase(policy: PolicySet, ledger: Ledger, register: list[Role]) -> dict[tuple[str, str], int]:
    """Each item's counted runs by phase: {(issue, phase): n}, phase `plan` or `build`, as core.phases `run_phase`
    counts each."""
    from mandately.core import phases     # it reads this module's playbooks, starts and changes
    planners = {a.lower() for a in plans.planners(register)}

    def make() -> dict[tuple[str, str], int]:
        s = phases.seen(ledger)
        out: dict[tuple[str, str], int] = {}
        for issue, mine in s.runs.items():
            row = s.boards.get(issue)
            if row is None:
                continue
            for r in mine:
                phase = phases.run_phase(r, row, policy, ledger, planners, s)
                out[(issue, phase)] = out.get((issue, phase), 0) + 1
        return out
    return dict(read_side.kept(ledger, ("zoom.runs_by_phase", frozenset(planners)), policy, make))


def rework(row: Row, policy: PolicySet, ledger: Ledger, changes: dict[str, list[Row]] | None = None) -> tuple[str, ...]:
    """The rework the item had, each signal once: `changes` (the Reviewer asked for changes, or a review on its pull
    request did), `review again` (it went back into review a second time) and `reopened` (by anyone but the repeats
    loop, `_own_reopens`). () for none. The one definition every read of rework takes."""
    changes = _changes(ledger) if changes is None else changes
    ts = engine.history(row.id, ledger)
    review = policy.state_for(REVIEW_STATUS) or REVIEW_STATUS
    out = []
    if any(t.rule == "reviewer.changes" and t.verdict == "proceed" for t in ts) or \
            any(c.data.get("changes_requested") for c in changes.get(_key(row).upper(), ())):
        out.append("changes")
    if sum(1 for t in ts if t.to_state == review and t.from_state != review) >= 2:
        out.append("review again")
    if int(row.data.get("reopened") or 0) > _own_reopens(ledger).get(_key(row).upper(), 0):
        out.append("reopened")
    return tuple(out)


def _own_reopens(ledger: Ledger) -> Counter:
    """How often the repeats loop opened each request again for its class (core.repeats: `findings.repeat_reopened`,
    and `findings.repeat_refused`, a close it moved back), by the request's key: the engine counts each move back from
    a close in `reopened`, and these are Mandately's own, no rework."""
    from mandately.core import repeats     # it reads this module's neighbours: imported when read
    return read_side.memo(ledger, "zoom.own_reopens", lambda: Counter(
        str(r.data.get("issue")).upper() for r in read_side.peek(ledger, repeats.KIND)
        for t in ledger.transitions(r.id) if t.rule in (repeats.REOPENED, repeats.REFUSED)))


def work_of(row: Row, policy: PolicySet, ledger: Ledger) -> str:
    """The playbook whose work the issue is, for the rework read: a request's or an item's playbook (`book_name`: an
    item with none of its own takes its request's). "" for an ask's own issue, a step or host-session work, which no
    playbook plans: core.intake's route, read through the pack's marks (`asks.is_issue`, `is_host`)."""
    return "" if intake.kind_of(row) not in ("request", "item") or asks.is_issue(row, policy) or \
        policy.is_host(row.data) else book_name(row, policy, ledger)


def _works(policy: PolicySet, ledger: Ledger) -> dict[str, str]:
    """Each board row's `work_of`, by its id."""
    return read_side.kept(ledger, "zoom.works", policy, lambda: {r.id: work_of(r, policy, ledger)
                                                                 for r in _boards(ledger)})


def _closed(playbook: str, policy: PolicySet, ledger: Ledger) -> list[Row]:
    """The playbook's closed work (`work_of`), in the order it closed."""
    works = _works(policy, ledger)
    return sorted((r for r in _boards(ledger) if r.closed is not None and works[r.id] == playbook),
                  key=lambda r: (r.closed, r.id))


def rework_rate(playbook: str, window: int, policy: PolicySet, ledger: Ledger,
                changes: dict[str, list[Row]] | None = None) -> tuple[int, list[Row]] | None:
    """(how many had rework, the items) over the playbook's last `window` closed items; None before it has that many."""
    closed = _closed(playbook, policy, ledger)[-window:]
    if len(closed) < window:
        return None
    changes = _changes(ledger) if changes is None else changes
    return sum(1 for r in closed if rework(r, policy, ledger, changes)), closed


def _over(k: int, window: int, line: float, policy: PolicySet) -> bool:
    return selection.decide(policy.tables["rework"], {"over_line": k / window > line})[0] == "ask"


def _asked_at(playbook: str, policy: PolicySet, ledger: Ledger) -> dict[str, Row]:
    """The playbook's items by the event id a rework crossing at each asks under (`_rework`): an ask is found by its
    whole id, never by reading the playbook or the item back out of it (STK-3335). An ask from before STK-5330 named
    any issue by its own playbook, else the pack's default, and its answer still stands."""
    works = _works(policy, ledger)
    return {f"{REWORK}{playbook}:{_key(r)}": r for r in _boards(ledger)
            if playbook in (works[r.id], book_of(r.data.get("playbook"), policy.playbooks))}


def answered(playbook: str, policy: PolicySet, ledger: Ledger) -> Row | None:
    """The rework ask of the playbook a person answered last, `ok` or `zoom`, at any crossing; None when nobody did."""
    ids = _asked_at(playbook, policy, ledger)
    asked = [a for a in read_side.peek(ledger, "ask") if a.closed is not None and a.data.get("by")
             and str(a.data.get("rule") or "").startswith("zoom.rework@") and a.data.get("event") in ids
             and a.data.get("word") in (a.data.get("replies") or ())]
    return max(asked, key=lambda a: (a.closed, a.id), default=None)


def accepted(a: Row, playbook: str, policy: PolicySet, ledger: Ledger,
             changes: dict[str, list[Row]] | None = None) -> int:
    """How many of the playbook's last `window` closed items had rework at the crossing the answer `a` was asked at
    (its event names the item whose close crossed): the rate the person answered about. A reply binds the playbook up
    to that rate, not the crossing it was asked at. At least the fewest that pass the line, when that item no longer
    reads as closed."""
    lines = policy.playbooks.lines
    w, line, closed = lines.window, lines.rework[playbook], _closed(playbook, policy, ledger)
    least = next((k for k in range(w + 1) if _over(k, w, line, policy)), w)
    item = _asked_at(playbook, policy, ledger).get(a.data["event"])
    at = next((i for i, r in enumerate(closed) if item is not None and r.id == item.id), None)
    if at is None or at + 1 < w:
        return least
    changes = _changes(ledger) if changes is None else changes
    return max(least, sum(1 for r in closed[at - w + 1:at + 1] if rework(r, policy, ledger, changes)))


def _crossing(playbook: str, ledger: Ledger) -> dict | None:
    raw = ledger.marks(f"{REWORK}{playbook}").get(f"{REWORK}{playbook}")
    return json.loads(raw) if raw else None


def zoomed(ledger: Ledger) -> set[str]:
    """The playbooks whose items read each plan change: their rework crossing stands and its ask was answered `zoom`,
    at this crossing or at an earlier one whose answer stands (`accepted`: the crossing's mark names that ask)."""
    out = set()
    for name, raw in ledger.marks(REWORK).items():
        st = json.loads(raw)
        ask = ledger.get(asks.row_id(st["issue"], Event("board", "zoom", datetime.fromisoformat(st["at"]),
                                                          st["issue"], asks.ASKER, id=st["event"])))
        if ask is not None and ask.data.get("word") == "zoom":
            out.add(name.removeprefix(REWORK))
    return out


def _rework(policy: PolicySet, ledger: Ledger, now: datetime, issue: str | None) -> list[Finding]:
    """Each playbook's rework over its line: a crossing begins once, and ends (its mark dropped) when it falls back. A
    crossing begun while a person's answer stands (`answered`, `accepted`) asks nothing: its mark names that answer's
    ask (`answered`, `upto` the rate it took), so a `zoom` there reads each plan change again, until the rate passes
    `upto`."""
    lines = policy.playbooks.lines if policy.playbooks else None
    if not lines or not lines.window or not lines.rework:
        for name in ledger.marks(REWORK):
            ledger.set_mark(name, None)
        return []
    out, changes = [], _changes(ledger)
    for name in list(ledger.marks(REWORK)):
        if name.removeprefix(REWORK) not in lines.rework:
            ledger.set_mark(name, None)
    for book, line in sorted(lines.rework.items()):
        got = rework_rate(book, lines.window, policy, ledger, changes)
        st = _crossing(book, ledger)
        if got is None or not _over(got[0], lines.window, line, policy):
            if st is not None:
                ledger.set_mark(f"{REWORK}{book}", None)
            continue
        k, items = got
        if st is not None and st.get("answered") and k > st["upto"]:
            st = None                               # past the rate the answer took: a new crossing
        if st is None:
            last = _key(items[-1])
            st = {"event": f"zoom:rework:{book}:{last}", "issue": issue or last, "at": now.isoformat(), "k": k}
            a = answered(book, policy, ledger)
            upto = accepted(a, book, policy, ledger, changes) if a is not None else 0
            if a is not None and k <= upto:
                st = {**st, "event": a.data["event"], "issue": a.refs[0].removeprefix("board:"),
                      "at": a.opened.isoformat(), "answered": True, "upto": upto}
            elif a is not None:                     # past the rate it answered: the question names that answer
                st = {**st, "since": a.closed.isoformat(), "word": a.data["word"]}
            ledger.set_mark(f"{REWORK}{book}", json.dumps(st, sort_keys=True))
        if st.get("answered"):
            continue                                # a person's answer for the playbook stands: nobody is asked
        m, pct = lines.window, round(100 * line)
        d = datetime.fromisoformat(st["since"]) if st.get("since") else None
        again = f" again, above the rate of the `{st['word']}` of {d.day} {d:%B %Y}" if d else ""
        out.append(Finding("rework", st["issue"], st["event"],
                           f"{st['k']} of the last {m} {book} items that closed had rework, past the line of {pct}%.",
                           f"Rework on {book} items passed its line{again}. Should each of their plan changes reach "
                           "you?",
                           (("zoom", f"each plan change of a {book} item reaches you as a read while rework is past "
                                     f"its line, until more than {st['k']} of {m} have rework"),
                            ("ok", f"nothing changes, and nobody asks again until more than {st['k']} of {m} have "
                                   "rework")),
                           "zoom", "nothing changes. Nobody is asked again until rework falls under its line and "
                                   "passes it again.", replies=True, control=st["issue"] == issue))
    return out


def _shift(policy: PolicySet, ledger: Ledger, levers: control.Levers | None) -> list[Finding]:
    """One ask for each start and end of a shift the rules recorded, while it still holds."""
    issue = levers.issue if levers is not None else control.at_issue(ledger)
    row = ledger.get(f"board:{issue}") if issue else None
    if row is None:
        return []
    rules = policy.shift or shift.Rules()
    st = shift.standing(issue, ledger, rules, levers)
    ts = list(ledger.transitions(row.id))
    words = [t for t in ts if t.verdict == "proceed" and t.rule in (control.SHIFT, control.SHIFT_END)
             and not forwarded(t)]
    raised = {step[:2]: t for t in ts if t.rule == shift.RAISED and (step := shift.step_of(t))}
    out = []
    for n, t in enumerate(ts):
        if t.rule == shift.RAISED and (step := shift.step_of(t)) and step[:2] in st.open:
            out.append(Finding("shift", issue, f"zoom:{t.event}", t.reason,
                               f"A shift started on {issue}. Should it stand until its exit?",
                               (("ok", "it stands until its exit"),
                                ("shift end", "it ends now, and what raised it does not raise it again")),
                               "ok", "the shift stands until its exit.", replies=True, control=True))
        elif t.rule == shift.ENDED and not st.standing and \
                not any(x.rule in (shift.RAISED, shift.ENDED) and x.at > t.at for x in ts[n + 1:]):
            began = raised.get(step[:2]) if (step := shift.step_of(t)) else None
            if any(w.rule == control.SHIFT_END and w.at <= t.at and (began is None or w.at >= began.at)
                   for w in words):
                continue                            # a person's `shift end` ended it: nobody is asked about it
            out.append(Finding("shift", issue, f"zoom:{t.event}", t.reason,
                               f"A shift ended on {issue}. Should admission stay in its usual order?",
                               (("ok", "admission stays in its usual order"),
                                ("shift", "the shift starts again until `shift end`")),
                               "ok", "admission stays in its usual order.", replies=True, control=True))
    return out


def evaluate(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role],
             levers: control.Levers | None = None) -> list[Finding]:
    """Every exception that holds at `now`: rework past its line, a shift's start or end."""
    issue = levers.issue if levers is not None else control.at_issue(ledger)
    issue = issue if issue and ledger.get(f"board:{issue}") is not None else None
    return [*_rework(policy, ledger, now, issue), *_shift(policy, ledger, levers)]


def record(f: Finding, at: datetime, policy: PolicySet, ledger: Ledger) -> bool:
    """Record the exception on its issue's row, once: False when the ledger has it already, or not the issue."""
    rid = f"board:{f.issue}"
    row = ledger.get(rid)
    if row is None:
        return False
    return ledger.record(Transition(rid, at, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                    event=f.id, verdict="ask", rule=policy.rule(f"zoom.{f.kind}"), reason=f.found))


def settle(found: list[Finding], policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Close the ask of each exception that no longer holds as moved, and each shift ask a person answered with the
    control issue's word (`shift`, `shift end`) as answered."""
    ids = {f.id for f in found}
    words = {control.SHIFT: "shift", control.SHIFT_END: "shift end"}
    for row in list(ledger.rows(kind="ask", open_only=True)):
        if row.closed is not None or not str(row.data.get("rule") or "").startswith("zoom."):
            continue
        issue = row.refs[0].removeprefix("board:") if row.refs else ""
        since = datetime.fromisoformat(row.data["waiting_since"])
        replies = row.data.get("replies") or []
        said = next((t for t in ledger.transitions(f"board:{issue}", since=since)
                     if t.verdict == "proceed" and not forwarded(t) and words.get(t.rule) in replies
                     and policy.has_role(t.actor, NEEDS)), None)
        if said is not None and row.state == "open":
            asks.answered(row, replace(said, rule=f"zoom.{words[said.rule]}"), ledger)
        elif not replies and asks.reply(issue, NEEDS, since, policy, ledger) is not None:
            continue                                # a person's word answered it: the watch closes it so
        elif row.data.get("event") not in ids:
            asks.moot(row, "What it asked about changed.", now, f"{row.data['event']}#settled", ledger)


def sweep(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role],
          levers: control.Levers | None = None) -> tuple[list[Finding], int]:
    """The watch's pass: every exception that holds at `now`, each recorded once, and the asks of those that no longer
    hold closed. (The exceptions that hold, how many were recorded new.)"""
    found = evaluate(policy, ledger, now, register, levers)
    new = sum(record(f, now, policy, ledger) for f in found)
    settle(found, policy, ledger, now)
    return found, new


def post(found: list[Finding], poster, policy: PolicySet, ledger: Ledger, now: datetime,
         control: bool) -> tuple[int, list[str]]:
    """Post the ask of each exception that holds and has none yet, not when a person gave the word since it was found.
    A rework ask is posted on a closed item when there is no control issue: the item whose close crossed the line. An
    ask on the control issue is posted only when `control` (the watch gives it all five writes on, outside the watch
    week); the rest are left for a later pass. (How many were posted, "<issue>: <why>" for each the board did not take.)"""
    n, failed = 0, []
    for f in found:
        if f.control and not control:
            continue                                # the control issue's asks wait for all five writes
        row = ledger.get(f"board:{f.issue}")
        t = _ids(row.id, ledger).get(f.id) if row is not None else None
        if t is None or (row.closed is not None and f.kind != "rework"):
            continue
        raised = Event("board", "zoom", t.at, f.issue, asks.ASKER, id=f.id)
        if ledger.get(asks.row_id(f.issue, raised)) is not None:
            continue
        if not f.replies and asks.reply(f.issue, NEEDS, raised.at, policy, ledger) is not None:
            continue
        made, why = asks.post(f.ask(policy), raised, policy.rule(f"zoom.{f.kind}"), now, poster, ledger)
        if made is not None and why is None:
            n += 1
        elif why is not None:
            failed.append(f"{f.issue}: {why}")
    return n, failed


# --- the read --------------------------------------------------------------------------------------------------------
def kind_of(rule: str) -> str | None:
    """The exception an ask's rule says raised it: check, appetite, cost, rework or shift; None for any other ask."""
    if rule.startswith("checks."):
        return "check"
    if rule.startswith(f"{APPETITE}@"):
        return "appetite"
    if rule.startswith("zoom.") and (k := rule.split("@", 1)[0].split(".", 1)[1]) in KINDS:
        return k
    if rule.startswith("prices.yml: caps.") and rule.split("@", 1)[0].endswith(".task"):
        return "cost"
    return None


def reads(ledger: Ledger, since: datetime | None = None) -> list[dict]:
    """The reads recorded since `since`, oldest first: {issue, point, by, what, at}."""
    out = []
    for t in ledger.transitions(since=since):
        if not t.rule.startswith(f"{READ}@") or "point" not in t.data:
            continue
        out.append({"issue": t.row_id.removeprefix("board:"), "point": t.data["point"], "by": t.data["by"],
                    "what": t.reason, "at": t.at})
    return out


def inbox_reads(ledger: Ledger, now: datetime) -> list[dict]:
    """The reads the inbox shows at `now`: those of the last READ_DAYS days."""
    return reads(ledger, now - timedelta(days=READ_DAYS))


