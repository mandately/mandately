# SPDX-License-Identifier: BUSL-1.1
"""Close on landing: the board follows the work when it lands (STK-3027), as the control plane's close does (its
cp/steps/close.py and cp/closing.py `unfinished`).

A merge closes only the work it is for (STK-3311), as the control plane closed a build when its own land merged and a
request by its rule (its cp/steps/close.py on cp:landed). An item moves to done once the change for it merged: a `land`
row in the state `pr.merged` or `push.main` moves a change to, whose `issue` is the item (a key its title or branch
names; one only its description names never counts, core.engine `_issue`), unless lifecycle.yml `landing.leaves` names
what the item is (`left`, `LEAVES`). With `unreleased` there, a change counts only when it merged once the work
was released (`_Index.counts`): the control plane opened a land on a row from `released` on, never from `filed` (its
policy/lifecycle.yml:155-160), so a change that only names work nobody had released neither moves nor closes it,
before its release or after (STK-3449 closed itself two minutes after it was filed, on a runbook commit titled with
its key). By default that is a request with a plan, or one given to the role that plans
it (core.dispatch `planning`), and an epic (the playbook `epic`, core.playbooks): each moves to done once its last open
item closed, when at least one of its items is done and the work under it landed (a merged change names it or one of
the issues under it). Such work with no item to close by (`alone`: no sub-issue, and no plan or one that names only
itself) closes on its own change instead, a commit the Reviewer passed on it that merged, once nothing holds it and its
quiet time passed: the control plane's request whose own land merged moved to `landed` and closed 120 minutes on with
nothing open (its policy/lifecycle.yml:566-567, cp/closing.py:263-305 `anything_open`, which held a request planned
onto itself only from `planned` to `approved`). STK-4269, an epic planned onto itself, and STK-4480, standing work given
to plan, each stayed open after their own change merged until a person closed them (2026-12-01). A change that only
names such work, an item's built before its plan was filed, closes nothing (STK-3214). A sub-issue its parent's plan
does not list closes on its own change, as the control plane closed
every build at its landing (STK-3409: STK-3195, filed before its request's plan, stayed open after its merge). Both
are one rule, `due`, on every open board row, so a request whose last item a pass closes closes in the same pass, and
so does the request above it.

Work none of which landed, with nothing to land (a read: no commit, no change), closes on the Reviewer's pass with
nothing to land that still stands on it (core.review NONE, `standing`), once nothing holds it and no run on it is live
(`_nothing`, rule `close.nothing`), its note naming the review: the control plane's `approve --why` with nothing to land
(its cp/request.py:26, :885-886). Before STK-5124 nothing closed it: STK-5010 and STK-5121 stood in review until
core.health `machine_held` found them, and earlier reads closed only on a person's answer to an ask.

Host-session work (core.intake's `host` kind, the pack's `hosts:` marks) is never closed here: it is the session's
running record, and every change the session lands names it, so its session or a person closes it, as the control
plane's close left it (STK-3042, 2026-11-11: a team's switch issue closed twice on landing while it ran). Nor is a
parked issue (a park that stands, core.waits): nothing goes on under it, so a change that names it is another's, and a person
unparks or closes it (STK-180, the same day: an unrelated crash fix named it). Both are rows of `landing.leaves` too.

A person's step (core.steps) whose work closed after it was filed is cancelled (`over`, `_steps`, rule `close.step`):
its work is the issues its `blocks` names (not `live`), each closed, the last close after the step was filed. The
control plane's step was an ask's child, and an ask open on a row the board closed was answered "row closed" (its
cp/intake.py:2161-2171 `close_asks`, from `statuses` :2105) and its child closed on the board (:2543-2549
`mirror_answer`, cp/asks.py:250-263 `close_child`). `blocks` is new (the control plane's step had none), and it alone
is read: a step's request closing is no reason, since a step is often due after its request ships (STK-3654, STK-3534,
STK-3568: "after the deploy ...", each open on 2026-11-22 under a request about to close). A step with no `blocks`
waits for its person. A step filed when its work had closed already stays, as an ask raised about closed work stays
(core.asks `closed_with_work`). Cancelled, not done: its person did not do it. A step the board holds closed already is
recorded closed with no write. STK-3960 stayed on its person's Inbox for two days after the train it blocked (STK-3935)
was replaced.

A step its person closed (their reply word, the runner's, the Inbox's) is closed on the board too, once, within a day
(`_answered`, rule `close.step_done`): done, or the board's cancelled status for one they cancelled. The control plane
closed an answered ask's child the same way (cp/asks.py:250-263 `close_child`, from cp/intake.py:2543-2549
`mirror_answer`); here five closed steps stayed open on the board, the newest a day (STK-4187, STK-4154, STK-4121,
STK-4101, STK-4048, 2026-11-24). Once only, so a person who moves it back keeps it open.

Nothing closes while something on it is still open (`holding`), each a row of lifecycle.yml `landing.holds` (`HOLDS`):
a change that names it and is not merged or closed (a reverted change holds nothing and counts as no merge); a commit
the Reviewer passed that nothing carries yet, in any repository (`owed`); its `more_lands` mark, the word that another
change of it lands later (`_more_lands`); a sub-issue; a person's step; an `action:` line of its own consent, never a
copy an item carries, until a person's step that says it carries out the action is done (`action`, `_action`: STK-5370
and STK-5373 closed at their merges with the act their done-when named still to come, STK-5512); or, on a request (an
issue with sub-issues), an ask on its issue. An ask's own sub-issue (core.asks `is_issue`) is none of these: it is no work, so merged work with an
open ask closes, the ask closes with it (core.asks `closed_with_work`), and core.inboxes closes its issue; nor is it
closed here. Work that closes by its items (`by_items`) is also held by an agent's run on it that has not ended (`run`,
the control plane's cp/closing.py:114 `run_active`), and for lifecycle.yml `landing.quiet_min` after a sub-issue of it
closed or a person answered an ask on it (`quiet`, its cp/closing.py:46 `QUIET` of 120 minutes and :276-283 in
`anything_open`). Until STK-3449 a request closed in the pass its last item closed, on the premise that a plan files
every item when it is made; a later plan files items later, and STK-3326 closed twice on 2026-11-13 seconds before the
Conductor filed more under it.
A close ends every phase of the work's playbook (core.phases), so a phase not ended whose own rows say it waits holds it
too (`exit_check`, playbooks.yml `exit_check`, STK-3605: an epic's close note with its watch list), named as what it
lacks; it never undoes anyone's done, as `keeps_open` cannot name it. New: the control plane had no phases.

An agent's or a script's done does not stand while work under it is open (`undo`, lifecycle.yml
`landing.keeps_open`): the issue is moved back, once, with a note that says what is open. A person's done and anyone's
cancel close it whatever is open, as the control plane's did (its cp/intake.py:2122 `board_close`); what is left open
under closed work is a request of its own from then on (core.intake `orphaned`), or `mand health` shows it
(core.cracks `closed_parent`).

A merge is recorded (STK-3409, `settle`), as the control plane's gate recorded each one on its issue's row (its
gate/gatekeeper.py `record_merges` and `settle_merged`, policy/lifecycle.yml `gated -> merged`). In the pass that reads
a merge, before the time limits are read and before anything closes, the work it is for (never work `landing.leaves`
names, but for the work that closes by its items, `BY_ITEMS`: the gate recorded a merge on any row in review, a
planned request's included, and closed it only by its items, :3050 `record_merges`, STK-3231):
- moves to the state lifecycle.yml names for its kind (`request.merged`, `build.merged`; none: it stays where it is),
  from the states its `from` lists (none listed: any), with one `close.merged` transition for each merged change, so
  work whose change is on main no longer waits in the state where its review was asked for, and that state's time
  limit asks nobody about it (STK-3194 and STK-3228 were asked hours after their merges). A person who moves it back
  is respected: the same merge never moves it again;
- is recorded whole (`close.complete`, the control plane's `pair_landed`) once every change for it is on main: none
  open, no passed commit to land, no `more_lands`. If one of those comes after, the record is voided (`close.voided`,
  its `pair_voided`), and the next one is a new record;
- gets one `close.held` transition saying what holds its close, once for each merge and reason (the control plane's
  `not_done {why}`; a time in the reason is no new one: STK-3667 got one a minute on 2026-11-19, its
  "closed 13 min ago" counting up), so a person reads on the row why merged work is still open, and keeps the names
  of what holds it (`data.held`, the `landing.holds` rows that read it; none once nothing does), which a time limit
  of the state reads (lifecycle.yml `held`, `ask_held`, core.timeouts `reads`), with when those names last changed
  (`data.held_at`), from which a limit's `held only [...]` counts (core.reactions `_entered`, STK-4564);
- while it is open, carries the board mark `merged_sha` (`mark`, after the pass's closes): the commit its newest such
  merge made, cleared once none counts (its change reverted, or a person reopened it since). A run reads the board and
  never this ledger, and the issue keeps its review's status, so the mark is how the `plan` tool in a run sees that the
  work's own change merged (core.tools `_landed`, STK-5747: STK-4677 was planned 5 days after its merge).

A merge the ledger inherited, whose issue the adoption carried onto its change (core.adoption `carry`, STK-3231), is
recorded so, and closes nothing, neither as an item's change nor as a request's landed work (`_Index.closes`). The
control plane had no answer here: it inherited no merges, and its `record_merges` (:3050) recorded each merge as it
saw it. The rule is new because the old system already judged these merges and left the work open, and closing issues
on the live board is outside the carry's brief. It reads only the carry's own `carried` mark.

A person who reopens is respected: what closes the work (the newest merge, or the newest close of an item) must come
after the newest move of its row out of a closed state, so work a person moved back keeps its status until something new
lands or closes under it. Each close is one board write (the board's `close_issue`, its `issues` capability, which
leaves an issue already done or cancelled as it is) and then one transition on the row (rule `close.landed` for an item,
`close.items` for a request), with an id from what closed it (`<row>@<when>`), so a second pass or a restart moves
nothing twice. Nothing here ever moves work back. A write the board refused leaves the row as it was, and the next pass
tries again.

Each close then gets one note on its issue saying what closed it (STK-3042 B48): an item "Landed: <change> as <commit>
on main.", a request "Closed: finished work. ...". The note waits on the row (`close_note`) until the board takes it, so
a refused note is posted on a later pass, once. With lifecycle.yml's `learnings` row, any close (this module's, a
person's, an agent's) also resolves the board comments the issue's metadata key lists (comma-separated ids, the board's
optional `resolve_comment`), once, within a day of the close, and one note says which resolved and which could not.

core.watch runs it inside a pass once every board write is on, before dispatch, so an item whose `after` just closed
is given in the same pass; this module decides, writes and records.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import hashlib
import re

from mandately.adapters.base import offers
from mandately.core import (adoption, asks, consent, dispatch, engine, intake, lander, metrics, playbooks, plans,
                            reads, review, selection, steps, timeouts, waits)
from mandately.core.checks import ISSUE
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.lines import and_list
from mandately.core.policy import PolicySet
from mandately.core.review import PASS
from mandately.evidence import chain

ITEM, REQUEST = "close.landed", "close.items"   # the rules: an item whose change merged; a request whose items closed
NOTHING = "close.nothing"                       # the rule: work no change names, passed with nothing to land
MERGED, HELD = "close.merged", "close.held"     # a merge moved its work to the merged state; why it is not closed yet
MERGED_MARK = "merged_sha"                       # board metadata: the commit its own change merged as (`mark`)
CLOCK = re.compile(r"\b\d+(?= (?:min|minutes?|h|hours?|days?)\b)")   # a time in why it is held: no new reason
WHOLE, VOIDED = "close.complete", "close.voided"    # every change for it is on main; that record no longer stands
UNDONE = "close.undone"                         # an agent's or a script's done moved back: work under it is open
SET = ("change", "pass", "more_lands")          # the holds that say more of the work's changes are still to land
WHOLE_KEY = "landed_set"                        # on the row: the record that its set is whole, while it stands
OFF = ("", "false", "0", "no")                  # a `more_lands` mark that marks nothing
LEARNED = "close.learnings"                     # the comments a closed issue's `learnings` named, resolved once
RECENT = timedelta(days=1)                      # a close older than this resolves nothing
BOARD = ("request", "build")                    # the rows that are issues on the board
STEP = "close.step"                             # a person's step cancelled once its work closed (`_steps`)
STEP_DONE = "close.step_done"                   # a step its person closed, closed on the board once (`_answered`)
UNDONE_STEP = ("failed", "cancelled")           # a step closed so was not done: it does no action (`_action`)


@dataclass
class Result:
    closed: list[str] = field(default_factory=list)     # the issues moved to done, in the order they moved
    noted: list[str] = field(default_factory=list)      # the issues a close note or a learnings note went on
    failed: list[str] = field(default_factory=list)     # writes the board refused, tried again: "<issue> to done: why"


@dataclass(frozen=True)
class Close:
    row: Row
    rule: str           # ITEM or REQUEST
    at: datetime        # what closes it: the newest merge of a change that names it, or the newest close of an item
    why: str            # one sentence a person can read
    note: str = ""      # what the issue is told on the board

    @property
    def key(self) -> str:
        return f"{self.row.id}@{self.at.isoformat()}"


class _Index:
    """The ledger's rows a pass reads, once: the board's issues by key, their sub-issues, the changes and the steps
    that name them, and the asks on them."""

    def __init__(self, policy: PolicySet, ledger: Ledger, now: datetime | None = None) -> None:
        self.policy, self.ledger, self.now = policy, ledger, now    # without `now`, the quiet time holds nothing
        self.merged = {policy.change_state("pr.merged"), policy.change_state("push.main")} - {None}
        self.reverted = policy.change_state("change.reverted")
        self.marks = ledger.marks(lander.MARK)  # the commits the Lander landed or refused, by issue and repository
        self.heads: dict[str, set[str]] = {}    # by issue: the commits that are, or were landed as, a change's head
        self.carried: dict[str, set[str]] = {}  # by issue: the same, of its changes that did not close unmerged
        self.issues: dict[str, Row] = {}
        self.kids: dict[str, list[Row]] = {}
        self.under: dict[str, list[Row]] = {}   # every issue under one, an ask's own issue too: the quiet time's
        self.runs: dict[str, list[Row]] = {}    # by issue: the agents' runs on it that have not ended
        self.since: dict[str, datetime | None] = {}     # by row: when its work was released (`released_at`)
        self.lands: dict[str, list[Row]] = {}
        self.steps: dict[str, list[Row]] = {}
        self.blocked: dict[str, list[Row]] = {}     # by issue: the steps whose `blocks` names it (core.steps)
        self.asked: set[str] = set()
        self.answered: dict[str, list[Row]] = {}   # by issue: the asks on it a person answered, the quiet time's
        self.gone: set[str] = set()             # the issues that closed other than done: they left their plans
        for kind in BOARD:
            for r in ledger.rows(kind=kind):
                if r.id.startswith("board:"):
                    self.issues[_key(r)] = r
                    if r.closed is not None and r.state != done_state(r, policy):
                        self.gone.add(_key(r))
                    parent = str(r.data.get("parent") or "").upper()
                    if parent:
                        self.under.setdefault(parent, []).append(r)
                    if parent and not asks.is_issue(r, policy) and _key(r) not in self.gone:   # an ask's own issue
                        self.kids.setdefault(parent, []).append(r)      # is no work under it, nor a cancelled one
        for r in ledger.rows(kind="run", open_only=True):
            if r.closed is None and metrics.run_issue(r):
                self.runs.setdefault(metrics.run_issue(r), []).append(r)
        for r in ledger.rows(kind="land"):
            if r.data.get("issue"):
                key = str(r.data["issue"]).upper()
                self.lands.setdefault(key, []).append(r)
                self.heads.setdefault(key, set()).update(lander.heads_of(r))
                if r.state != policy.change_state("pr.closed"):
                    self.carried.setdefault(key, set()).update(lander.heads_of(r))
        for r in ledger.rows(kind="step"):
            for ref in r.refs:
                if ref.startswith("board:"):
                    self.steps.setdefault(ref.split(":", 1)[1].upper(), []).append(r)
            for key in dict.fromkeys(k.upper() for k in ISSUE.findall(str(r.data.get("blocks") or ""))):
                self.blocked.setdefault(key, []).append(r)
        for r in ledger.rows(kind="ask"):
            on = {ref.split(":", 1)[1].upper() for ref in r.refs if ref.startswith("board:")}
            if r.closed is None:
                self.asked.update(on)
            elif r.state in asks.ANSWERED:
                for key in on:
                    self.answered.setdefault(key, []).append(r)

    def is_merged(self, land: Row) -> bool:
        return land.state in self.merged

    def is_open(self, land: Row) -> bool:
        return land.closed is None and land.state != self.reverted and land.state not in self.merged

    def released_at(self, row: Row) -> datetime | None:
        """When the work on `row` was released (core.intake `released_at`), read once a pass."""
        if row.id not in self.since:
            self.since[row.id] = intake.released_at(row, self.policy, self.ledger)
        return self.since[row.id]

    def counts(self, land: Row, row: Row) -> bool:
        """Is the merged change `land` the work's own, so that it moves and closes `row`? With lifecycle.yml
        `landing.leaves` `unreleased`, only a change that merged once the work was released: the control plane opened a
        land on a row from `released` on, never from `filed` (its policy/lifecycle.yml:155-160), so a change that
        names work nobody had released is another's, before the release and after it (STK-3449: a runbook commit that
        named an issue two minutes old closed it)."""
        if not self.is_merged(land):
            return False
        if not any(r["then"] == "unreleased" for r in self.policy.landing_leaves):
            return True
        at = self.released_at(row)
        return at is not None and _merged_at(land) >= at

    def closes(self, land: Row, row: Row) -> bool:
        """Does the merged change `land` close `row`, as `counts` says: never one the ledger inherited, whose issue the
        adoption carried onto it (core.adoption `carry`): the old system judged that merge and left the work open."""
        return self.counts(land, row) and not adoption.carried(land)

    def landed(self, key: str, seen: frozenset = frozenset()) -> bool:
        """Did the work land: a merged change that counts for it (`closes`) names the issue `key` or an issue under it?
        Never one merged before that issue's release (`counts`): core.health `stuck` read such a change as landed work
        no rule closes, from the first pass after the release (STK-6430: STK-6007's plan document, merged before its
        release; STK-180's old changes that only named it)."""
        if key in seen or (row := self.issues.get(key)) is None:
            return False
        return any(self.closes(x, row) for x in self.lands.get(key, ())) or \
            any(self.landed(_key(k), seen | {key}) for k in self.kids.get(key, ()))


def _key(row: Row) -> str:
    return row.id.split(":", 1)[1].upper()


def _since(land: Row, at: datetime | None, ix: _Index) -> bool:
    """Did the change on `land` merge after `at` (a plan that named its own request, core.plans `self_planned_at`), by
    its merge's own record (core.plans `merged_at`); with no `at`, any merge counts?"""
    return at is None or (plans.merged_at(land, ix.merged, ix.ledger) or at) > at


def _merged_at(land: Row) -> datetime:
    """When a merged change merged: its close, or its last change when the team's merged state is not terminal."""
    return land.closed or land.updated


def done_state(row: Row, policy: PolicySet) -> str:
    """The state that means finished for the row's kind: lifecycle.yml's `request.done`, or a build's state of that
    name, else its first terminal state."""
    if row.kind == "build" and policy.build_states:
        if policy.done_state in policy.build_states:
            return policy.done_state
        return next((s for s, spec in policy.build_states.items() if spec.get("terminal")), policy.done_state)
    return policy.done_state


def reopened_at(row: Row, policy: PolicySet, ledger: Ledger) -> datetime | None:
    """When the row last moved out of a closed state, a person moving it back; None when it never did. The move
    Mandately made itself, when it undid an agent's done (`undo`), is none: the board's own event of it follows the
    `close.undone` record, and what merged before still counts for the work."""
    ends = {s for s, spec in timeouts.states(policy, row.kind).items() if spec.get("terminal")}
    out, undone = None, False
    for t in ledger.transitions(row.id):
        if chain.is_erasure(t):
            continue
        if t.rule == UNDONE:
            undone = True
        elif t.from_state in ends and t.to_state not in ends:
            if not undone and (out is None or t.at > out):
                out = t.at
            undone = False
        elif t.to_state in ends and t.from_state not in ends:
            undone = False                      # closed again since: a move out after this is someone's own
    return out


def owed(row: Row, ix: _Index) -> list[str]:
    """The commits the Reviewer passed for the row that nothing carries yet: the latest review of each repository
    (core.lander `latest`: a later review there, pass or changes, replaces the one before it, and one in another
    repository never does) that passed a commit which is the head of no change that is open or merged (one closed
    unmerged carries nothing), which main does not have (the Lander's `on_main`: in main's history, or main has its
    tree, runner.clones `landed`, so a board runtime's commit that replays main onto a merged branch is owed nothing,
    STK-5012 K39), and which the Lander has not refused before it became a change. The control plane held `landed` while a repository its approval named had neither a
    merged land PR nor `on_main`, open PR or none (its cp/lands.py:247-255 `unlanded`, gate/gatekeeper.py
    `settle_merged` "the land set is not complete"), and asked its owner 120 minutes into `merged`
    (policy/lifecycle.yml:563, `unless: lands_complete_or_gated`). Until STK-3280 a closed change's head counted as
    carried, so a merged set whose other land closed unmerged closed whole. A pass with nothing to land that stands
    (core.review `standing`) at the commit a pass before it named says that commit lands nothing: it is owed nothing.
    STK-5010, a read passed at a commit main had before that pass existed and passed with nothing to land there after,
    stood in review: no agent branch held the commit, so the Lander never looked it up (`on_main`), and it was owed."""
    key, out = _key(row), []
    heads, carried = ix.heads.get(key, set()), ix.carried.get(key, set())
    none = str((review.standing(row, ix.policy, ix.ledger) or {}).get("sha") or "").lower()
    for r, repo in lander.latest(row, ix.marks):
        sha = str(r["sha"]).lower()
        if r["word"] != PASS or sha in carried or (none and sha == none) or \
                (row.data.get(lander.ON_MAIN) or {}).get(repo or "") == sha or \
                (sha not in heads and repo is not None and ix.marks.get(lander.mark(key, repo)) == sha):
            continue
        out.append(f"{sha[:7]} passed and is not landed" + (f" in {repo}" if repo else ""))
    return out


def _more_lands(row: Row, ix: _Index) -> list[str]:
    """The row's `more_lands` mark (playbooks.yml `marks`), while it holds: the Reviewer's word that another change of
    the item lands later. Ported from the control plane (its cp/lineage.py `more_lands`): the item's own land branch
    (`land/<key>`) holds until a change on that branch merged since the row was last reopened, in any repository, and
    the item has merged twice since then; the same branch after a repository, `<owner/repo>:land/<key>`, until one
    merged in that repository and the item twice (the change row's `repo`); any other word holds until it is taken off;
    `false`, `0`, `no` or nothing marks nothing. Case does not count.

    Why not the first merge: the Lander lands every change of an item from `land/<key>`, so the mark that says another
    lands later, set before the first passes (the Conductor's role file), lifted at that first merge. 13 items closed so
    with their mark still on and one merge, among them STK-6016 (ST8), closed at its compose line with its prod switch
    still to come: the `after` of the work that waited for it was met, and the switch was filed as STK-6169.

    Why: work with changes in two repositories lifted the bare mark at the first repository's merge, or held when the
    second change's branch had another name (STK-4536 open 12 hours, STK-4628 4.4 hours; STK-5014 K38). New: the
    control plane had no per-repository answer: its cp/lineage.py:667-681 lifted on a merge in any repository of
    `TOP_LEVEL`."""
    waits = ix.policy.playbooks.waits if ix.policy.playbooks else playbooks.WAIT_MARKS
    mark = str((row.data.get("metadata") or {}).get(waits["more_lands"]) or "").strip().lower()
    if mark in OFF:
        return []
    key = _key(row)
    repo, _, branch = mark.rpartition(":")
    if branch == f"land/{key.lower()}" and (not repo or "/" in repo):
        back = reopened_at(row, ix.policy, ix.ledger)
        merged = [x for x in ix.lands.get(key, ()) if ix.is_merged(x) and (back is None or _merged_at(x) > back)]
        if len(merged) > 1 and any(     # never at its first merge: that is the change the mark was set beside
                str(x.data.get("branch") or (x.data.get("landed_for") or {}).get("branch") or "").lower() == branch
                and (not repo or str(x.data.get("repo") or _name(x).rpartition("#")[0]).lower() == repo)
                for x in merged):
            return []
        if repo:
            return [f"its `more_lands` mark says another change lands later in {repo}"]
    return ["its `more_lands` mark says another change lands later"]


def _open(rows: list[Row]) -> list[str]:
    return [f"{x.id.split(':', 1)[1]} is open" for x in rows if x.closed is None]


def by_items(row: Row, ix: _Index) -> bool:
    """Does the row close by its items (`close.items`), not by a change of its own: it has sub-issues, and a merge
    does not finish it (`landing.leaves`) or none that counts for it merged?"""
    key = _key(row)
    return bool(ix.kids.get(key)) and (bool(left(row, ix)) or not any(ix.closes(x, row) for x in ix.lands.get(key, ())))


def alone(row: Row, ix: _Index) -> bool:
    """Is the row work that closes by its items (`landing.leaves` names only BY_ITEMS) with none to close by: no
    sub-issue, and no plan or one that names only itself? Its own change closes it (module docstring). An item that
    closed other than done (cancelled, a duplicate) left its plan, and a sub-issue so closed is none (`_Index.gone`)."""
    key = _key(row)
    if ix.kids.get(key) or any(i.key.upper() not in (key, *ix.gone) for i in plans.items(row)):
        return False
    leaves = left(row, ix)
    return bool(leaves) and not set(leaves) - set(BY_ITEMS)


def _passed(land: Row, row: Row) -> bool:
    """Does the change on `land` carry a commit the Reviewer passed on the row's issue: its own work, as the control
    plane's land PR was of the row's approved commit (its cp/lands.py), not an item's that only names it?"""
    return bool(lander.heads_of(land) & {str(r["sha"]).lower() for r in row.data.get("reviews") or ()
                                         if r.get("word") == PASS})


def live(row: Row, ix: _Index, but: str | None = None) -> list[str]:
    """The agents' runs on the row that have not ended, in words; `but`: an agent whose own runs are left out. Ported
    from the control plane (its cp/closing.py:114 `run_active`, read by `_work` :224: "a run is active on it")."""
    who = [ix.policy.person(str(r.data.get("agent") or "")) or "an agent" for r in ix.runs.get(_key(row), ())]
    return [f"a run of {w} on it has not ended" for w in dict.fromkeys(who) if but is None or w != but]


def _quiet(row: Row, ix: _Index) -> list[str]:
    """The newest sub-issue of the row that closed less than lifecycle.yml `landing.quiet_min` ago, an ask's own issue
    and a person's step too, when the row closes by its items; and the newest merge of its own change, when its plan
    names it itself (core.plans `names_itself`) or it has no item to close by (`alone`). Ported from the control plane (its cp/closing.py:46 `QUIET`, 120
    minutes, and :276-283: "a request whose last child just closed gets its whole 2 h clock", over every board
    descendant of the request, its steps included; its request in `landed` closed 120 minutes on, unless anything was
    open, policy/lifecycle.yml:566-567, where only a build closed at once, :572): a plan made after an item closed
    files its items later (STK-3326 closed in the pass its last item closed, 21 seconds before the Conductor's run that
    planned the next one started), a step's close is often what answers it (STK-3657 closed 39 s after its step
    STK-3782, STK-3211 59 s after STK-3218, on 2026-11-17), and a word on work planned onto itself comes after its
    merge (STK-3977 closed 31 s after its own change merged, 57 s before a person's `changes` on its visual ask, on
    2026-11-21). An ask on it a person answered counts from its answer, as its own issue's close would: the reply
    closes the ask in the pass that reads it, before core.inboxes closes its issue on the board, and the agent the
    reply wakes has no run yet (STK-5295: STK-5129 closed 7 s after a `changes` on its ask, before the Conductor sorted
    the points)."""
    quiet, got = ix.policy.landing_quiet, quiet_from(row, ix) if ix.now is not None else None
    if got is None or ix.now - got[0] >= quiet:
        return []
    at, what = got
    ago, minutes = max(int((ix.now - at).total_seconds() // 60), 0), int(quiet.total_seconds() // 60)
    tail = f"it stays open {minutes} min after its own change merged" if what.startswith("its change") else \
        f"{minutes} min after {'an answer' if what.startswith('an ask') else 'a sub-issue closed'} more of its work " \
        "may still be filed"
    return [f"{what} {ago} min ago, and {tail}"]


def quiet_from(row: Row, ix: _Index) -> tuple[datetime, str] | None:
    """What the row's quiet time counts from (`_quiet`), however long ago: the newest close under it, answer to an ask
    on it or merge of its own change, with what it was; None when no quiet time reads the row. Its quiet time ends
    lifecycle.yml `landing.quiet_min` after it."""
    if not ix.policy.landing_quiet:
        return None
    items, own = by_items(row, ix), plans.names_itself(row) or alone(row, ix)
    if not items and not own:
        return None
    key = _key(row)
    ended = [(k.closed, f"{_key(k)} closed") for k in (*ix.under.get(key, ()), *ix.steps.get(key, ()))
             if items and k.closed is not None]
    ended += [(a.closed, ANSWERED) for a in ix.answered.get(key, ()) if items or own]
    ended += [(plans.merged_at(x, ix.merged, ix.ledger) or _merged_at(x), f"its change {_name(x)} merged")
              for x in (_merges(row, ix) if own else ())]
    return max(ended) if ended else None


def _action(row: Row, ix: _Index) -> list[str]:
    """The `action:` lines of the row's own consent (core.consent `of_row`) that no person's step has carried out yet:
    none once a step on it or on work under it (its `board:` ref or its `blocks` names one) that says it carries out the
    action (core.steps `does_action`) is done, closed with neither `failed` nor `cancelled` (`UNDONE_STEP`, the results
    the step's connection gives). An action is a person's act, so the work whose consent names one is not finished at
    its merge, nor at its last item's close, until that step says it was done. A line an issue above it names too is
    a copy, as the `plan` tool gives each item its request's consent: it holds the request, never the item.

    Why: STK-5370 and STK-5373 each closed at their merge (`close.landed`, "nothing on it is open") while part of their
    done-when came after it: a hand-started rehearsal run on a hosted runner, and the owner's start of the release run
    their consent's `action:` line names, with its tag, PyPI upload and smoke install (2026-12-10 and 2026-12-11,
    STK-5512). Not every step done carries it out: STK-5494, the dry run that blocked STK-5373, was done 19 s before it closed,
    and STK-5515, the trusted publisher's setup that blocked STK-5369, before the publish (STK-5511). New: the control
    plane had no answer; it closed a build at its landing (its policy/lifecycle.yml:572) with nothing open under it
    (cp/closing.py:263-305 `anything_open`) and read no consent line there."""
    said = lambda line: " ".join(line.split()).rstrip(".").lower()        # noqa: E731
    lines = [b for kind, b in consent.of_row(row.consent).other if kind == "action" and b]
    above = {said(b) for rid in engine.lineage(row.id, row.data.get("parent"), ix.ledger)[1:]
             for kind, b in consent.of_row(getattr(ix.ledger.get(rid), "consent", {})).other if kind == "action"} \
        if lines else set()
    lines = [b for b in lines if said(b) not in above]
    work = [_key(row), *selection.below(ix.under, _key(row), _key)] if lines else []
    if not lines or any(s.closed is not None and steps.does_action(s) and
                        str(s.data.get("result") or s.state) not in UNDONE_STEP
                        for k in work for s in (*ix.steps.get(k, ()), *ix.blocked.get(k, ()))):
        return []
    return [f"its consent names an action, {x.rstrip('.')}, and no person's step that carries it out is done"
            for x in lines]


QUIET = "quiet_time"                            # the fact of the quiet time (`_quiet`, `only_quiet`)
ANSWERED = "an ask on it was answered"          # what the quiet time counts from, when it is an answer (`quiet_from`)
# What may hold the close of work whose change merged: the facts lifecycle.yml's `landing.holds` rows read
# (policy LANDING_FACTS), each its reasons in words, none when it does not hold.
HOLDS = {
    "change_open": lambda row, ix: [f"{x.id.split(':', 1)[1]} is open" for x in ix.lands.get(_key(row), ())
                               if ix.is_open(x)],
    "pass_owed": owed,
    "more_lands": _more_lands,
    "sub_issue_open": lambda row, ix: _open(ix.kids.get(_key(row), [])),
    "step_open": lambda row, ix: _open(ix.steps.get(_key(row), [])),
    "action_unstepped": _action,
    "ask_open": lambda row, ix: ["an ask on it is open"] if ix.kids.get(_key(row)) and _key(row) in ix.asked else [],
    "run_live": lambda row, ix: live(row, ix) if by_items(row, ix) else [],
    "quiet_time": _quiet,
    "exit_waits": lambda row, ix: _phases().holds(row, ix.policy, ix.ledger),
}
# The work a merge never moves or closes: the facts lifecycle.yml's `landing.leaves` rows read (policy LEAVE_FACTS).
LEAVES = {
    "host_work": lambda row, ix: (row.data.get("route") or {}).get("kind") == "host",
    "parked_stands": lambda row, ix: bool(waits.held(row, ix.policy, ix.ledger, "", ("parked",))),
    "planned": lambda row, ix: (bool(row.data.get("plan")) and not plans.onto_itself(row, ix.gone)) or   # onto itself
               (not row.data.get("plan") and bool(dispatch.planning(row))),    # alone, its own change closes it
    "epic": lambda row, ix: playbooks.named(row.data.get("playbook")) == playbooks.EPIC,
    "released": lambda row, ix: ix.released_at(row) is not None,
}
BY_ITEMS = ("planned", "epic")                  # of these, the work that closes by its items instead (`close.items`)


def _phases():
    from mandately.core import phases           # it reads core.intake and core.engine, which read this module's peers
    return phases


def _read(table, readers: dict, row: Row, ix: _Index, given: dict | None = None) -> tuple[list[dict], selection.Facts]:
    got = selection.Facts({name: (lambda f=f: f(row, ix)) for name, f in readers.items()}, given)
    return selection.every(table, got), got


def holds(row: Row, ix: _Index) -> list[tuple[str, str]]:
    """What still holds the open row, each with the verdict of the lifecycle.yml `landing.holds` row that reads it, in
    the rows' order: every row that holds, each reason its fact gives. Empty when nothing does."""
    rows, got = _read(ix.policy.landing_holds, HOLDS, row, ix)
    return [(r["then"], why) for r in rows for why in (selection.said(r, got) or [r["why"]])]


def only_quiet(row: Row, ix: _Index) -> bool:
    """Does the open row's close wait only for its quiet time: the `quiet_time` fact holds (`_quiet`: `quiet_from`
    inside lifecycle.yml `landing.quiet_min`), and every `landing.holds` row that holds reads it? core.reactions'
    `quiet_time` hold, by the landing fact's name, so one fact has one meaning (STK-5012, K27).

    Why: STK-4160 and STK-4392 woke the Conductor 60 minutes into `admitted` with every item closed, while the request
    only waited out its 120 minutes before it closed: `items_open` no longer held it, and the request's limit read no
    quiet time. Ported from the control plane, which dropped the stall while a family's children were all closed
    (cp/lineage.py:176-178, cp/steps/timeouts.py:1041-1046, `children_wait: [planned, building]`,
    policy/lifecycle.yml:685)."""
    if not _quiet(row, ix):
        return False
    rows, _ = _read(ix.policy.landing_holds, HOLDS, row, ix)
    return bool(rows) and all((QUIET, True) in map(selection.term, r["when"]) for r in rows)


def finished(row: Row, ix: _Index) -> str | None:
    """When the open row's work was finished, for what waits on it (core.waits `finished_at`), ISO: the merge or the
    last item's close that closes it (`due`) once its quiet time, all that still holds it (`only_quiet`), is out. None
    while that time counts from an answer to an ask on it: the agent the answer wakes may still file or change its work
    (STK-5129)."""
    got = due(row, ix.policy, ix.ledger, ix, []) if only_quiet(row, ix) else None
    return got.at.isoformat() if got and quiet_from(row, ix)[1] != ANSWERED else None


def holding(row: Row, ix: _Index) -> list[str]:
    """What still holds the open row, in words: an open change that names it, a passed commit not landed, its
    `more_lands` mark, an open sub-issue or step, and on a request an open ask on its issue, each when lifecycle.yml
    `landing.holds` names it. Empty when nothing does."""
    return [why for _, why in holds(row, ix)]


def left(row: Row, ix: _Index) -> list[str]:
    """The verdicts of the lifecycle.yml `landing.leaves` rows that hold on the row: why a merge does not move or close
    it. With none, a merged change for the row finishes it (`close.landed`): by default a request with a plan or given
    to plan it, and an epic, close by their items (`close.items`), and host-session and parked work by a person. A
    sub-issue its parent's plan does not list is finished by its own change, as the control plane closed every build at
    its landing (its policy/lifecycle.yml `{kinds: [build], state: landed, after: 0, fire: close}`): STK-3195, filed
    before its request's plan, stayed open after its change merged."""
    return [r["then"] for r in _read(ix.policy.landing_leaves, LEAVES, row, ix)[0]]


def _merges(row: Row, ix: _Index) -> list[Row]:
    """The merged changes that name the row and count for it: those merged since it was last reopened."""
    at = plans.self_planned_at(row, ix.ledger) if plans.names_itself(row) else None   # planned onto itself: its
    merged = [x for x in ix.lands.get(_key(row), ()) if ix.counts(x, row) and _since(x, at, ix)]
    back = reopened_at(row, ix.policy, ix.ledger) if merged else None          # own build counts from its plan
    return sorted((x for x in merged if back is None or _merged_at(x) > back), key=_merged_at)


def _recorded(row: Row, ix: _Index) -> list[Row]:
    """The merged changes `settle` records on the open row (`_merges`): none on an ask's own issue or on work
    lifecycle.yml `landing.leaves` names, but for the work that closes by its items (`BY_ITEMS`)."""
    if row.closed is not None or not ix.lands.get(_key(row)) or asks.is_issue(row, ix.policy) or \
            set(left(row, ix)) - set(BY_ITEMS):
        return []
    return _merges(row, ix)


def mark(board, ix: _Index, res: Result) -> None:
    """Keep the board mark `MERGED_MARK` on each open issue true: the commit its newest merge `settle` records merged
    as, or nothing once none counts (its change reverted, or a person reopened the issue since), written only where it
    differs. A run reaches the board and never the watch's ledger, and the board's status of merged work is the one its
    review had (`merged` names a state no status need mean), so this is what tells a replay of the board that the work's
    own change merged: the `plan` tool refuses items under it (core.tools `_landed`, STK-5747). Ported from nothing:
    the control plane's agents read its ledger's files, where the row was `merged` (its cp/request.py:89 `LEDGER`,
    :408-422 `not_plannable`, :309 `PAST`), and it kept no such mark on the board. A write the board refused is tried
    again on the next pass."""
    for row in ix.issues.values():
        if row.closed is not None:
            continue
        merged = _recorded(row, ix)
        want = str(merged[-1].data.get("merged_sha") or _name(merged[-1])) if merged else ""
        meta = row.data.get("metadata") or {}
        if str(meta.get(MERGED_MARK) or "") == want:
            continue
        try:
            board.set_metadata(_key(row), {MERGED_MARK: want})
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - written on the next pass
            res.failed.append(f"{_key(row)}'s {MERGED_MARK} mark: {err}")
            continue
        row.data["metadata"] = {**meta, MERGED_MARK: want}
        ix.ledger.put(row)


def _name(land: Row) -> str:
    return land.id.split(":", 1)[1]


def settle(policy: PolicySet, ledger: Ledger, now: datetime, ix: _Index | None = None) -> list[str]:
    """Record each merge on the work it is for, before anything closes (module docstring, "A merge is recorded"): the
    move to lifecycle.yml's `merged` state, whether every change for it is on main, and why it is not closed yet.
    Returns the issues it moved. Each record is once: a second pass or a restart adds nothing."""
    ix, moved = ix or _Index(policy, ledger, now), []
    for row in ix.issues.values():
        if row.closed is None and row.data.get(waits.FINISHED) != (at := finished(row, ix)):
            row.data[waits.FINISHED] = at           # what waits on it goes on now, not at its close
            ledger.put(row)
        merged = _recorded(row, ix)
        if not merged:
            continue
        last, seen = merged[-1], {t.event for t in ledger.transitions(row.id)}
        to, frm = policy.merged_to.get(row.kind), policy.merged_from.get(row.kind) or ()
        undone = sum(t.rule == UNDONE for t in ledger.transitions(row.id))
        key = f"{row.id}@merged:{last.id}" + (f":{undone}" if undone else "")   # anew after an agent's done was undone
        if to and row.state != to and (not frm or row.state in frm) and key not in seen:
            was, row.state = row.state, to
            ledger.put(row)
            ledger.record(Transition(row.id, now, to, asks.ASKER.id, asks.ASKER.type, from_state=was, event=key,
                                     verdict="record", rule=MERGED,
                                     reason=f"Its change {_name(last)} merged as "
                                            f"{str(last.data.get('merged_sha') or '')[:8]}. Moved to `{to}`: it no "
                                            "longer waits for a review."))
            moved.append(_key(row))
        why = holds(row, ix)
        more = [text for name, text in why if name in SET]
        names = [_name(x) for x in merged]
        if more and row.data.get(WHOLE_KEY):
            n = sum(t.rule == VOIDED for t in ledger.transitions(row.id))
            row.data.pop(WHOLE_KEY)
            ledger.put(row)
            ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                     event=f"{row.id}@voided:{n}", verdict="record", rule=VOIDED,
                                     reason=f"Not whole after all: {'; '.join(more)}. The record that every change "
                                            "for it is on main no longer stands."))
        elif not more and (row.data.get(WHOLE_KEY) or {}).get("changes") != names:
            n = sum(t.rule == WHOLE for t in ledger.transitions(row.id))    # none yet, or work reopened since: anew
            row.data[WHOLE_KEY] = {"at": now.isoformat(), "changes": names}
            ledger.put(row)
            ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                     event=f"{row.id}@whole:{n}", verdict="record", rule=WHOLE,
                                     reason=f"Every change for it is on main: {', '.join(names)}."))
        held = list(dict.fromkeys(name for name, _ in why))    # by name, for a time limit's `held` (core.timeouts)
        if row.data.get("held", []) != held:
            if held:                                    # and since when, for a limit's `held only` (core.reactions)
                row.data["held"], row.data[timeouts.HELD_AT] = held, now.isoformat()
            else:
                row.data.pop("held", None)
                row.data.pop(timeouts.HELD_AT, None)
            ledger.put(row)
        if why:
            said = "; ".join(text for _, text in why)
            key = f"{row.id}@held:{_name(last)}:{hashlib.sha256(CLOCK.sub('#', said).encode()).hexdigest()[:12]}"
            if key not in seen:
                ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                         event=key, verdict="record", rule=HELD,
                                         reason=f"Not closed after {_name(last)} merged: {said}."))
    return moved


def due(row: Row, policy: PolicySet, ledger: Ledger, ix: _Index, held: list | None = None) -> Close | None:
    """The close of the open board row `row`, when it is due now; else None. `held`: what holds it (`holding`), where
    the caller read it already, as core.health `stuck` reads `settle`'s record."""
    if row.closed is not None or row.kind not in BOARD:
        return None
    if not ix.lands.get(_key(row)) and not ix.landed(_key(row)):
        return _nothing(row, policy, ledger, ix)    # nothing of it landed: only a pass with nothing to land closes it
    if holding(row, ix) if held is None else held:
        return None
    leaves = left(row, ix)
    if set(leaves) - set(BY_ITEMS):
        return None                             # a session's own record, or parked: its session or a person closes it
    if asks.is_issue(row, policy):
        return None                             # an ask's own issue: core.inboxes closes it with its ask
    key = _key(row)
    at = plans.self_planned_at(row, ix.ledger) if plans.names_itself(row) else None   # its own build, from its plan
    own = not leaves or alone(row, ix)                   # with nothing to close by, its own change closes it
    merged = [x for x in ix.lands.get(key, ()) if ix.closes(x, row) and _since(x, at, ix)
              and (not leaves or _passed(x, row))] if own else []
    kids = [k for k in ix.kids.get(key, ()) if k.closed is not None]
    done = [k for k in kids if k.state == done_state(k, policy)]
    if merged:
        last = max(merged, key=_merged_at)
        at = max([_merged_at(last), *(k.closed for k in kids)])
        c = Close(row, ITEM, at, f"Its change {last.id.split(':', 1)[1]} merged, and nothing on it is open.",
                  f"Landed: {last.id.split(':', 1)[1]} as {str(last.data.get('merged_sha') or '')[:8]} on main.")
    elif done and ix.landed(key) and (not plans.names_itself(row) or plans.own_landed(row, policy, ledger)):
        last = max(kids, key=lambda k: k.closed)
        c = Close(row, REQUEST, last.closed, f"Its last item {_key(last)} closed, its work landed, and nothing on it "
                                             f"is open.", "Closed: finished work. Every item under it is closed, its "
                                                          "work landed, and nothing on it is open.")
    else:
        return None
    back = reopened_at(row, policy, ledger)
    if back is not None and c.at <= back:
        return None                             # moved back by a person since: it keeps its status
    if any(t.event == c.key for t in ledger.transitions(row.id)):
        return None
    return c


def _nothing(row: Row, policy: PolicySet, ledger: Ledger, ix: _Index) -> Close | None:
    """The close of work that no change names, by the Reviewer's pass with nothing to land that still stands on it
    (core.review `standing`), once no `landing.holds` row holds it and no run on it is live: work with no item to close
    by (no plan, or one that names only itself, `alone`), neither host-session nor parked work, nor an ask's own issue.
    Its close names the review, as a merge's names the change. Ported from the control plane's `approve --why` with
    nothing to land, which closed the build once nothing was unfinished (its cp/request.py:26, :885-886,
    cp/closing.py:12-14 `unfinished`: open sub-issues, `more_lands`, a run still active). Before, no rule closed it
    (STK-5010, STK-5121: core.health `machine_held`)."""
    p = review.standing(row, policy, ledger)
    leaves = left(row, ix) if p is not None else []
    if p is None or set(leaves) - set(BY_ITEMS) or (leaves and not alone(row, ix)) or asks.is_issue(row, policy) or \
            holding(row, ix) or live(row, ix):
        return None
    c = Close(row, NOTHING, datetime.fromisoformat(p["at"]),
              f"{p['name']} passed it with nothing to land ({p['event']}), and nothing on it is open.",
              f"Closed: {p['name']} passed it with nothing to land (review {p['event']}), and nothing on it is open.")
    back = reopened_at(row, policy, ledger)
    if back is not None and c.at <= back or any(t.event == c.key for t in ledger.transitions(row.id)):
        return None                             # moved back by a person since, or closed so already
    return c


def record(c: Close, policy: PolicySet, now: datetime, ledger: Ledger) -> Row:
    """Move the row to done on the ledger, with one transition."""
    row, was, state = c.row, c.row.state, done_state(c.row, policy)
    row.state, row.closed, row.outcome, row.updated = state, now, state, max(row.updated, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, state, asks.ASKER.id, asks.ASKER.type, from_state=was, event=c.key,
                             verdict="record", rule=c.rule, reason=f"{c.why} Moved to `{state}` on the board."))
    return row


def run(board, policy: PolicySet, ledger: Ledger, now: datetime) -> Result:
    """Move each board row whose work landed to done, on the board and then on the ledger, items before the requests
    above them, until nothing more is due, and mark the merged work still open (`mark`), and cancel each step whose work
    closed; then post the close notes and resolve the learnings (module docstring). A board without the `issues`
    capability moves nothing."""
    res = Result()
    if not offers(board, "issues"):
        return res
    try:
        _close(board, board.close_issue, policy, ledger, now, res)
        _steps(board, policy, ledger, now, res)
        _answered(board, policy, ledger, now, res)
        _learnings(board, policy, ledger, now)
        _notes(board, ledger, res)
    except NotImplementedError:
        pass                                    # this board cannot write: nothing more moves
    return res


def closed_by(row: Row, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """The transition that closed the row: its newest move into a closed state from one that is not; None."""
    ends = {s for s, spec in timeouts.states(policy, row.kind).items() if spec.get("terminal")}
    return max((t for t in ledger.transitions(row.id) if t.to_state in ends and t.from_state and
                t.from_state not in ends and not chain.is_erasure(t)), key=lambda t: t.at, default=None)


def undo(board, policy: PolicySet, ledger: Ledger, now: datetime, ix: _Index, res: Result) -> None:
    """An agent's or a script's done does not stand while work under it is open (lifecycle.yml `landing.keeps_open`):
    the issue is moved back to the status it had (the board's `move_issue`), once for each such done, with
    one `close.undone` transition and one note that says what is open. The board's own event of the move reopens the
    row, as a person's reopen does.

    Ported from the control plane, which kept the row open instead (its cp/intake.py:2122 `board_close`: "A done by
    no person (an agent or a script) closes a request or build row past dispatch only once nothing holds it", the
    guard its cp/closing.py:229 `unfinished` names: an open sub-issue, a live run, a land PR not merged, an unlanded
    change of its own; policy/lifecycle.yml:185-190). Here the row follows the board, so the board is moved back. A
    person's done closes it whatever is open, and so does anyone's cancel, as there; Mandately's own closes are held
    by `landing.holds` before they are made. The run of the agent that closed it holds nothing: it is the run that
    said done. Only a close of the last day is read. Unlike the control plane, work nobody started is not let
    through: here its row never lags the board, which is what that exception was for (its STK-1409). That the board
    is moved back, where the control plane left the board done and kept its own row open, is the operating team's
    owner's decision of 2026-11-13, as the orchestrating session relayed it on STK-3449. So is the second, of the
    same day: an account the rules list under `agents:` is no person here, also when a person's host session writes
    through it, as the control plane counted it (its policy/people.json held people only, and cp/intake.py `mover`
    was None for any other account). The first move-back on that team's stack was such a close (STK-2845, closed by
    a host session with its device check STK-2848 open); only a person's own done overrides.

    Work closed from a state no board status means (`merged`) goes back to the status it had before that state
    (`_status_before`); the board's event then reads it into that status's state, and `settle` moves it to `merged`
    again for the same merge. The move back is no reopen for `reopened_at`, so what merged before still closes the
    work once nothing holds it."""
    if not policy.landing_keeps_open or not offers(board, "issues"):
        return
    for row in list(ix.issues.values()):
        if row.closed is None or row.closed < now - RECENT or row.state != done_state(row, policy) or \
                asks.is_issue(row, policy):
            continue
        t = closed_by(row, policy, ledger)
        if t is None or t.actor_type == "bot" or (t.actor_type == "person" and not policy.is_agent(t.actor)):
            continue                            # Mandately's own close, or a person's: it stands
        key = f"{row.id}@undone:{t.event}"
        if any(x.event == key for x in ledger.transitions(row.id)):
            continue
        rows, got = _read(selection.only(policy.landing_holds, policy.landing_keeps_open), HOLDS, row, ix,
                          {"run_live": live(row, ix, but=t.actor)})   # a run but the agent's that closed it
        why = [w for r in rows for w in (selection.said(r, got) or [r["why"]])]
        status = _status_before(row, t, policy, ledger)
        if not why or status is None:
            continue
        ref, what, who = row.id.split(":", 1)[1], "; ".join(why), t.actor
        for a in _names(board):                 # agents and accounts by their names on the board, as a person reads
            what, who = what.replace(policy.person(a.id), a.name), a.name if policy.person(a.id) == who else who
        try:
            board.move_issue(ref, status)
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
            res.failed.append(f"{ref} back to {status}: {err}")
            continue
        ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                 event=key, verdict="record", rule=UNDONE,
                                 reason=f"{who} moved it to `{row.state}` while {what}. Moved back to "
                                        f"`{status}` on the board: an agent's done stands once nothing under it "
                                        "is open."))
        row.data["close_note"] = (f"Not closed: {who} moved it to {row.state} while {what}. Mandately moved it "
                                  f"back to {status}. It closes once those are closed, or a person closes it.")
        ledger.put(row)


def _status_before(row: Row, closed: Transition, policy: PolicySet, ledger: Ledger) -> str | None:
    """The board status the row had before the close `closed`: the one that means the state it closed from, else,
    for a state no board status means (the `merged` state a merge moves work to while its issue keeps its status),
    the one of the newest state before it that has one. None when no state it was in has one."""
    hist = sorted((t for t in ledger.transitions(row.id) if not chain.is_erasure(t) and t.at <= closed.at),
                  key=lambda t: t.at, reverse=True)
    for state in dict.fromkeys([closed.from_state, *(s for t in hist for s in (t.to_state, t.from_state) if s)]):
        ends = timeouts.states(policy, row.kind).get(state, {}).get("terminal")
        status = None if ends else timeouts.status_of(policy, row.kind, state)
        if status is not None:
            return status
    return None


def _names(board) -> list:
    """Everyone on the board that has a name, for a note: its agents, and the accounts a script or a session writes
    as (STK-2845's note named the session account by its address). None when the board cannot be read now."""
    try:
        return [a for a in board.people() if a.name and a.name != a.id]
    except Exception:  # noqa: BLE001 - a note with ids in place of names is still the note
        return []


def _close(board, write, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    ix, tried = _Index(policy, ledger, now), set()
    undo(board, policy, ledger, now, ix, res)   # an agent's done with work open under it, before anything closes
    settle(policy, ledger, now, ix)             # each merge on its work's row, before anything closes
    while True:
        found = [c for row in ix.issues.values() if row.id not in tried
                 for c in [due(row, policy, ledger, ix)] if c is not None]
        if not found:
            mark(board, ix, res)                # on the work still open: closed work takes no plan anyway
            return
        for c in sorted(found, key=lambda c: (c.at, c.row.id)):
            tried.add(c.row.id)
            ref = c.row.id.split(":", 1)[1]
            try:
                moved = write(ref)
            except NotImplementedError:
                raise                           # this board cannot write: nothing moves
            except Exception as err:  # noqa: BLE001 - a write the board refused must not stop the pass
                res.failed.append(f"{ref} to done: {err}")
                continue
            if moved is False:
                continue                        # done or cancelled on the board already: its own event follows
            row = record(c, policy, now, ledger)    # the same row the index holds: its request sees it closed
            res.closed.append(ref)
            if c.note:
                row.data["close_note"] = c.note     # posted by `_notes`, on this pass or a later one
                ledger.put(row)


def over(row: Row, ledger: Ledger) -> tuple[list[str], datetime] | None:
    """Why the open step on `row` is over: the issues its `blocks` names (not `live`), all closed, and the last close,
    after the step was filed (the module docstring); None while any is open, when all had closed before, or when it
    blocks nothing (its request closing is no reason: a step is often due after its request ships). The watch's
    stale_steps reads the same (core.health `_stale_steps`)."""
    blocks = str(row.data.get("blocks") or "").strip()
    keys = list(dict.fromkeys(k.upper() for k in ISSUE.findall(blocks)))
    work = [ledger.get(f"board:{k}") for k in keys]
    if row.closed is not None or blocks.lower() == "live" or not work or \
            any(w is None or w.closed is None for w in work) or max(w.closed for w in work) < row.opened:
        return None
    return keys, max(w.closed for w in work)


def _steps(board, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Cancel each open step whose work closed (`over`): on the board (its cancelled status), then on the ledger with one
    `close.step` transition, and a note on the step saying why. One the board holds closed already is recorded so; a
    write the board refused leaves it open, and the next pass tries again."""
    due = [(row, f"{and_list(o[0])} closed")
           for row in sorted(ledger.rows(kind="step"), key=lambda r: (r.opened, r.id))
           if (o := over(row, ledger)) is not None]
    if not due:
        return
    cancelled = next((s["key"] for s in board.statuses() if s.get("category") == "cancelled"), None)
    state = policy.step_state("step.closed", "cancelled") or "cancelled"
    for row, why in due:
        ref = row.id.split(":", 1)[1]
        try:
            moved = board.close_issue(ref, cancelled)  # None: a board with no cancelled status closes it as done
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - a write the board refused must not stop the pass
            res.failed.append(f"{ref} to cancelled: {err}")
            continue
        was = row.state
        row.state, row.closed, row.outcome, row.updated = state, now, state, max(row.updated, now)
        row.data["result"] = "cancelled"
        if moved is not False:
            row.data["close_note"] = f"Cancelled: {why} after this step was filed, so nothing waits on it now."
        ledger.put(row)
        ledger.record(Transition(row.id, now, state, asks.ASKER.id, asks.ASKER.type, from_state=was,
                                 event=f"{row.id}@{STEP}", verdict="record", rule=STEP,
                                 reason=f"{why} after it was filed: nothing waits on it now. " +
                                 ("Cancelled on the board." if moved is not False else
                                  "The board holds it closed already.")))
        res.closed.append(ref)


def _answered(board, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Close on the board each step its person closed in the last day (`RECENT`): done, or the cancelled status for one
    they cancelled, then one `close.step_done` transition, so it is written once (the module docstring). A step `_steps`
    cancelled was closed there; a write the board refused is tried again on the next pass."""
    due = [row for row in sorted(ledger.rows(kind="step"), key=lambda r: (r.closed or now, r.id))
           if row.closed is not None and now - row.closed <= RECENT
           and not any(t.rule in (STEP, STEP_DONE) for t in ledger.transitions(row.id))]
    cancelled = next((s["key"] for s in board.statuses() if s.get("category") == "cancelled"), None) if due else None
    for row in due:
        ref = row.id.split(":", 1)[1]
        status = cancelled if row.data.get("result") == "cancelled" else None
        try:
            moved = board.close_issue(ref, status)     # None: the board's done status
        except NotImplementedError:
            raise
        except Exception as err:  # noqa: BLE001 - a write the board refused must not stop the pass
            res.failed.append(f"{ref} to {status or 'done'}: {err}")
            continue
        ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                 event=f"{row.id}@{STEP_DONE}", verdict="record", rule=STEP_DONE,
                                 reason="Its person closed this step: " + ("closed on the board." if moved else
                                                                           "the board holds it closed already.")))
        if moved:
            res.closed.append(ref)


def _notes(board, ledger: Ledger, res: Result) -> None:
    """Post each note still waiting on its row, once: a note the board refused waits for the next pass."""
    for kind in (*BOARD, "step"):
        for row in [reads.mine(ledger, r) for r in reads.peek(ledger, kind) if r.data.get("close_note")]:
            note = row.data.get("close_note")
            if not note:
                continue
            ref = row.id.split(":", 1)[1]
            try:
                board.comment(ref, note)
            except NotImplementedError:
                raise
            except Exception as err:  # noqa: BLE001 - a note the board refused is posted on the next pass
                res.failed.append(f"{ref}: its close note: {err}")
                continue
            row.data.pop("close_note")
            ledger.put(row)
            res.noted.append(ref)


def _learnings(board, policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Resolve, once, the comments a closed issue's `learnings` metadata names (module docstring); the note that says
    so waits on the row for `_notes`."""
    key = policy.learnings_key
    if not key or not offers(board, "issues"):
        return
    for kind in BOARD:
        for row in ledger.rows(kind=kind):
            ids = [x.strip() for x in str((row.data.get("metadata") or {}).get(key) or "").split(",") if x.strip()]
            if row.closed is None or row.closed < now - RECENT or not ids or \
                    any(t.rule == LEARNED for t in ledger.transitions(row.id)):
                continue
            done, failed = [], []
            for c in ids:
                try:
                    board.resolve_comment(c)
                    done.append(c)
                except NotImplementedError:
                    raise
                except Exception:  # noqa: BLE001 - named in the note; the close stands
                    failed.append(c)
            said = " ".join(x for x in (f"Resolved the comments its {key} name: {', '.join(done)}." if done else "",
                                        f"Could not resolve: {', '.join(failed)}." if failed else "") if x)
            ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                     event=f"{row.id}#learnings", verdict="record", rule=LEARNED, reason=said))
            row.data["close_note"] = " ".join(x for x in (row.data.get("close_note") or "", said) if x)
            ledger.put(row)
