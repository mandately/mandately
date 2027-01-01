# SPDX-License-Identifier: BUSL-1.1
"""Intake: every issue that comes in on the board gets one route, a filing that lacks what its kind of work names is
named (STK-3605), and the owner's inbox is kept to asks (STK-2686). The watch calls `record` after each board event it
records, whoever filed the issue: the agent that files work writes its first line and its consent block, and intake
checks what was filed. Each record is dated at its event, so a history read in one pass or in many leaves the same
ledger, but for a filing read again on a pass (`refiled`), dated at that pass. With writes on, the watch then calls
`post` once a pass for the comments.

A route says how an issue runs, in four parts:

    kind    request; item (a sub-issue of work that plans it, `plans_under`); ask (an issue the team asks a person
            on, lifecycle.yml `asks:`); step (a person's step, the board connection's `steps` mark); host (a person's
            host-session work, lifecycle.yml `hosts:`, a request or a sub-issue). An issue under a parent that plans
            nothing (host-session work, an ask, a step, a closed issue, or one the ledger does not hold) is a request:
            it is planned and given out as one (STK-3308). When a close that stands (a person's, or a cancel) leaves
            sub-issues open, each one routed an item is routed again, as a request, at the close (`orphaned`,
            STK-3449); when the work is reopened, those that got no plan of their own are its items again (`adopted`)
    class   its impact class, and where it was read (PolicySet.impact_read: impact, label, standing, first line,
            default; a step's is its request's)
    start   release     it waits for a person's word (its class's `start` right), and the route names who holds it;
                        also once a person released it on its own row
            standing    a classes.yml `standing` row names it
            parent      released with its parent (classes.yml `released_with_parent`): an ancestor not closed
                        before it was filed was released or started, a host session's take included; an item, or a
                        request under work that plans nothing, alike. Also an item filed ahead of its request's
                        release (`filed_ahead`): its parent is a request or an item not released yet, whose plan names
                        it or whose `plan` tool filed it as its item (an epic's shape files its items before its
                        release, core.tools `_breaks_down`); it starts with that release, works inside its consent, and
                        is checked as its item (`filing`), never as work released alone nor shown as a release of its
                        own. An item no plan names under such a request waits for a release of its own, as before
            take        host-session work: it starts when a person's session takes it (its take note or its move to
                        the start state, core.engine `_host`), with no release word, and the take covers its
                        sub-issues as a release does
            alone       its class starts without anyone's word; an ask and a step start alone too, being the word
                        asked for and the thing a person does
            review      its class starts alone, and the release by delegation is on (selection.yml
                        `delegated_release`, core.delegation): it starts once the Reviewer agrees to its proposal, or on
                        a person's `release`, and the route names who holds that
    wait    none; date (a `waits_on` mark that opens with a day, such as `2026-11-19`, or a start date later than
            the event read: the `until` mark, else the board's own); person (the `waits_on` mark: its words before
            the first colon, semicolon, bracket or full stop); parked (the `parked` mark holds words). The route is
            the reading of the marks, not the hold by itself:
            what holds work, and what answers a wait, is core.waits, which reads when the wait was written from
            `data.wait_since`, kept here each time its words change (`_waited`)

A wait is routed from the pack's marks alone (playbooks.yml `marks`: `waits_on`, `parked`, `until`), never from the
description's first line (AGENTS.md rule 5; STK-3280, decided 2026-11-21 on the operating team's rule: "Mandately
routes by these [metadata], not the first line"). The control plane read `Waits on:` and `Parked:` off the
first line too (cp/intake.py:463 `carried`, :479 `board_parks`); a first line now says it to people only.

On the ledger, a route is a transition on the issue's row (`intake.routed`, Mandately's own bookkeeping) and the row's
`data.route`. It is recorded when the issue is new to intake or its route changed, never twice for the same route.
Every event of the issue is read: its filing, a change to its first line, metadata, labels, parent or assignee, a
word that released it. A board connection sends the issue's marks as they read now with each event (a board keeps no
older first line), its `parent` included, None when it has none: a parent removed on the board is none from that
event on, never the one the row kept. An event without them keeps the last route and reads only how the work starts
again. A plan kept later on the parent (core.plans `track`) routes the sub-issues it names as items again (`named`),
and so does the `plan` tool's own mark on an item it files (metadata `plan`, the request's key: `PLAN_MARK`,
STK-3369), which routes it an item from its filing, whenever the plan comment and the planning run are read.

Six checks follow, recorded with writes on or off; with the board connection's `writes: true` each also gets one
comment on the issue, mentioning nobody:

- incomplete (`intake.incomplete`): a work issue whose filing lacks a part its kind of work names (`filing`, STK-3605,
  the owner 2026-11-15: "the issue is the harness"). selection.yml's own table `filing` (core.selection OWN; the
  default pack's rows where a team's file has none) gives each kind of issue a set of parts, `params.filing.needs`:
  its board project, its playbook (playbooks.yml `marks.playbook`, never the `default`), its class (read from the
  issue, not the policy's default), the outcome item it serves (an item: core.checks `serves`, its plan line while it
  is filed ahead of its request's release, `_item_serves`; a request: its
  project's outcome list has none, or `marks.serves` names an item of it or a standing issue), its consent lines (the
  kinds its class needs, classes.yml `consent`, its parents' under `consent_with_parent`, as the merge check reads
  them), and its own box check where its own work reaches a path another issue's box check covers, in a folder that
  check's commands name, where they name any folder of its change (`_read_by`, STK-5486; its open change's
  files, else its brief's own `scope:` lines, else, for a request or host work, its consent's, else its parents', a
  wildcard line of them reaching only a path its brief names in backticks, STK-5306; core.minter's named parts, each
  counted once by command, and `shots`: each part of that check one of its own by name, which `verify_with` naming the
  issue gives, and each page of its `shots` framed by its own, in any order, STK-5737; an item with no open change
  and no brief `scope:` line lacks those lines instead, where the block its request's plan copied into it reaches another issue's check, STK-5228),
  unless its change merged, its own box check passed under what it asks now, or its parts and the other's would run
  past the longest a check's parts may run, which its comment then says, or a pot prices a part of the other's
  (`_covered`; its own parts are counted from the start, those connections.yml `cloud.parts` runs on its own paths
  included, so a later pass never asks a check an earlier one said would not fit, STK-5406). This generalises
  the consent check at filing of STK-3326, one part of it: there is one place that decides what a filing lacks.
  Once per version (the set, the parts, the consent kinds and checks they read, and the description's block),
  recorded with every part in its reason and named in one comment on the issue with how to add each (`filing_text`).
  The filing is read on each event of the issue, and again on every pass for open work that is released (`refiled`,
  STK-6067), as dispatch reads it: a part that goes missing with no event of the issue (another issue's box check
  opens or changes, an `after` lifts, its parent closes) is a new version, recorded and told on that pass.
  It is told once the filing has settled: on the first pass that records no event of the issue, while that version is
  still its last check, so a key a filing writes after its issue (Multica's metadata, one call a key) is read first
  and never named (`post`, STK-5343); until then nobody is woken or asked. Whoever filed it is told: with classes.yml
  `consent_fix` naming a role, the text of a request not released yet wakes that role's agent on it instead of the
  comment, to add them from its brief (`post`, `_woken`; STK-3326): the control plane's one wake of its Conductor per
  version of the block (cp/intake.py `consent_route`, :539 `refusal_wake`, STK-2634); else an agent that filed it is
  woken with the text; else the comment is posted, and a person who filed it, as people.yml names them, gets one ask
  for that version (`_ask_filer`), which a later version closes as moved. Until it lacks nothing it waits: a person's
  `release` is refused (core.engine `filing_gaps`), no proposal by delegation (core.delegation), no item given and no
  request handed to plan (core.dispatch). The default pack's rows check an issue filed before the table first ran on
  the ledger, and not edited since (`before_rule`, `first_ran`, `_edited`), as it was checked before: its consent lines
  alone, with the same version, comment and refusal, and nothing held by dispatch (the kind `before`, `_before`);
  host-session work and standing work are not checked. An ask,
  a step, a closed issue and a board read are never checked; the project, playbook, class, outcome and check parts are
  new where the control plane checked consent alone.
- refused (`intake.release_refused`, STK-3326): a person's `release` refused because the filing of the issue it is
  for lacks a part (core.engine `filing_gaps`, classes.yml `consent_enforce`). Once per word and issue, answered on that
  issue naming every part (core.engine `refusal`): the control plane's "Release refused" note (cp/intake.py:983
  `consent_refused`), which named the consent lines alone.
- stray (`inbox.stray`): an issue assigned to the owner (people.yml `owner`) that is neither an ask issue nor a step.
  Once per assignment. The comment says the owner's inbox holds asks only, and the Inbox keeper unassigns it on a pass
  with writes on, unless the owner assigned it to themselves (core.inboxes, STK-3435). It stays open while the owner
  holds it and it is open (`open_strays`).
- sign-in (`intake.signin`, STK-3065): an agent's run on the issue failed on the model's sign-in (the board's reason
  `agent_error.provider_auth...`, or the provider's own refusal in the run's error), so every run on that daemon fails
  the same way. The comment says, for the owner, what failed and the step that fixes it, in place of the provider's raw
  401. Once per issue until a run on it ends well; then a new failure is a new comment. A failure again before that
  keeps its time (`last`), and a run Mandately starts there waits for a proof of the sign-in after it (core.rerun).
- near miss (`intake.near_miss`, STK-3317): a person's new comment whose first word is a command word, read as a
  sentence (core.commands `near_miss`) and taken by nothing else: no lever word (core.control), no reply to an open ask
  (core.words `ask_reply`, or one core.asks `track` closed with it), no phase's exit word. The reply, under the comment
  where the board offers `reply` (else on the issue), says it decided nothing, the text that made it a sentence and the
  form that works (`near_miss_text`). Once per comment. Ported from the control plane's near-miss go, told the forms
  once under the person's comment (tools/inbox_keeper.py:339 `NEAR_GO_REPLY`, posted by cp/intake.py:2590), which read
  only `go` naming a change; this reads every command word.
- released (`intake.released`, STK-3326): a person's `release` (or a team's word for it) that stood, on each issue it
  released for the first time: the issues it names, else its own or an ask issue's work, never the control issue,
  where a bare `release` is a lever, and not a word given on the stack's page, which posts nothing on the board
  (core.words). The answer says the word was read, the class of work it is admitted in (the
  selection's `class` rows, as a release by delegation says it, core.delegation), and the consent it bound: each line
  of its row's consent (Row.consent, the block taken at the release and the blocks a releaser posted) with their
  digest (`release_text`). Once per release and issue. The control plane posted three notes for the same facts:
  "Released ...", "Consent at release (sha256 ...)" and, at admission, "Admitted: class ..." (cp/intake.py:1838,
  :1173 `preapprove`).

A person's new comment on open work that waits on a person, where the control plane flagged such a wait (core.waits
`replied_on`), is recorded once per comment (`intake.replied`), with writes on or off and posting nothing: the fact
core.reactions' `wait.replied` reads, which may wake a role's agent to read the reply (cp/intake.py:1433
`person_wait_reply`).

A comment the board refused waits as a mark (`intake:<check>:<issue>`), as does a filing's first notice until its
issue settles (`post`), and each pass with writes on tries it again until it is posted, the issue closes, or the
comment no longer applies: each post, the first or a retry, checks first that the stray is still open in the owner's
inbox, that the filing version it is about still lacks those parts, or that no run on the issue has ended well since
the sign-in failed.
With writes off nothing waits: the watch week only records.

After the comments, `post` writes on the board the class of work a person's word set (core.engine `_take_class`), as
the issue's metadata (core.selection `CLASS_KEY`, the board's `set_metadata`), once per word and only where the board
showed another class or none, so the board and the ledger hold one class (`_write_class`): the control plane's
`board_class` (cp/intake.py:776-793, C4b, STK-2758). A write the board refused waits as the mark `class:<issue>` and
is tried again on the next pass with writes on; in the watch week nothing is written.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timezone

from mandately.adapters.base import Board, offers
from mandately.core import asks, commands, consent, control, delegation, engine, plans, reads, roles, selection
from mandately.core import steps as core_steps
from mandately.core.boxes import pages
from mandately.core.events import NAMES_ISSUE, Actor, Event
from mandately.core.ledger import BASE, VIA, Ledger, Row, Transition
from mandately.core.lines import and_list, or_list
from mandately.core.policy import ALONE, ROUTES, PolicySet

KINDS = ROUTES                  # a row's `routes` and a state's `ask_routes` name them (core.policy)
STARTS = ("release", "standing", "parent", "alone", "review", "take")
WAITS = ("none", "date", "person", "parked")
INTAKE = Actor("mandately", "Mandately", "bot")
DAY = re.compile(r"^(?P<day>\d{4}-\d{2}-\d{2})(?!\d)")
WHOM_END = re.compile(r"\s*(?:[:;(]|\.(?:\s|$))")
ON_MAX = 80                     # a person wait keeps at most this much of the words that name whom
ISSUE_KINDS = ("issue.created", "issue.status", "issue.assigned", "issue.comment", "issue.edited")
# a run that failed on the model's sign-in: the daemon's reason, or the provider's refusal in the run's error
SIGNIN_REASON = "agent_error.provider_auth"
SIGNIN_ERROR = re.compile(r"failed to authenticate|invalid (api key|bearer)|oauth token|\bapi error: 40[13]\b", re.I)
MARK = "intake:"                # a comment the board refused, or a filing's held notice: `intake:<check>:<issue>` ->
                                # its text; a near miss's `intake:near_miss:<issue>#<comment's event id>`, one per
                                # comment
SETTLING = "settling"           # in a mark's JSON: a filing's first notice, held until its issue settles (`post`)
NEAR_MISS = "near_miss"
UNMATCHED = "unmatched"         # a step's reply word without the text its `expect` names: the event id -> the note's id
ABOVE = "wait_above"            # a wait or an `after` on the work itself or above it, refused (`_wait_above`)
REPLY, REPLIED = "replied", "intake.replied"   # a person's reply on work under a person's wait (`_replied`)
RELEASE = "released"            # a release's answers on a row: the `release`'s event id -> the comment's id
RELEASED = "intake.released"    # a person's `release` answered on an issue it released (`_release`)
REFUSED = "release_refused"     # a release refused for its filing on a row: the word's event id -> the comment's id
REFUSED_RULE = "intake.release_refused"     # a person's `release` refused for the parts its filing lacks (`_refused`)
EXIT_REFUSED_RULE = "intake.exit_refused"   # a person's word refused by its phase's rows (`_exit_refused`, STK-3605)
HELD = "held-release"           # a release kept until its filing's gaps close: on its row, and the mark
#                                 `held-release:<issue>` the pass reads (`_keep`, `_kept`)
KEPT = "kept_from"              # a kept release's data: the event id of the word it keeps (`_kept`)
CLASS_OWED = "class:"           # a class a person's word set that the board refused to take: `class:<issue>` -> JSON
# the form a near-miss reply shows, by command: {w} the word as typed, {p} the issue's key prefix
FORMS = {"ship": "{w} {p}-12 acme/api#7: your note", "appetite": "{w} 20: your note",
         "rollback": "{w} {p}-12: your note", "rollforward": "{w} {p}-12: your note",
         "class": "{w} expedite: your note"}
FORM = "{w} {p}-12 {p}-13: your note"
UNREAD_MAX = 60                 # a near-miss reply quotes at most this much of the text it could not read


@dataclass(frozen=True)
class Route:
    kind: str                   # one of KINDS
    klass: str                  # the impact class
    read: str                   # where the class was read (policy.CLASS_SOURCES, `request` for a step, or
                                # `confirmed`: a person's confirmation of the Planner's draft, core.plans)
    start: str                  # one of STARTS
    holders: tuple[str, ...]    # who may give the word, when start is `release`
    wait: str                   # one of WAITS
    on: str | None = None       # the date, or the words naming whom; None for none and parked

    def data(self) -> dict:
        d = asdict(self)
        d["holders"] = list(self.holders)
        return d

    def text(self, ref: str, parent: str | None, ahead: bool = False) -> str:
        """The route as one sentence a person reads, on the ledger. `ahead`: an item filed ahead of its request's
        release (`filed_ahead`), which starts with it."""
        what = {"request": f"{ref} is a request" + (f" under {parent}" if parent else ""),
                "item": f"{ref} is an item under {parent}",
                "ask": f"{ref} is an ask", "step": f"{ref} is a step",
                "host": f"{ref} is host-session work" + (f" under {parent}" if parent else "")}[self.kind]
        source = {"default": "the default", "request": "its request"}.get(self.read, f"its {self.read}")
        start = {"release": f"it starts on a `release` from {', '.join(self.holders) or 'nobody'}",
                 "standing": "it is standing work, which starts without a release",
                 "parent": "it starts with its parent's release" if ahead else "it was released with its parent",
                 "alone": "it starts without anyone's word",
                 "review": "it starts once the Reviewer agrees to its release, or on a `release` from "
                           f"{', '.join(self.holders) or 'nobody'}",
                 "take": "it starts when a host session takes it"}[self.start]
        wait = {"none": "", "date": f" It waits until {self.on}.", "person": f" It waits on {self.on}.",
                "parked": " It is parked."}[self.wait]
        return f"{what}, class {self.klass} from {source}: {start}.{wait}"


def route(e: Event, row: Row, policy: PolicySet, ledger: Ledger) -> Route:
    """The route of the issue `e` is about, its row `row`, as the ledger stands after `e`. An event that carries none
    of the issue's marks (a status change from a board that sends only the status) keeps the last route's kind, class
    and wait, and reads only how it starts again."""
    d = e.data
    if row.kind == "step":
        klass, read = row.impact or policy.default_class, "request" if d.get("request") else "default"
        return Route("step", klass, read, "alone", (), "none")
    prev = row.data.get("route")
    parent = d["parent"] if "parent" in d else row.data.get("parent")      # None from the board: it has none
    if prev and not carries_marks(e):
        standing = prev["start"] == "standing"
        kind, klass, read, wait, on = prev["kind"], prev["klass"], prev["read"], prev["wait"], prev["on"]
    else:
        klass, read = policy.impact_read(d.get("impact"), d.get("labels"), d.get("first_line"), key=e.ref,
                                         title=d.get("title"), project=d.get("project"), creator=d.get("creator"))
        if plans.kept(row, "class", klass) != klass:    # a person confirmed another class, and the board kept its mark
            klass, read = plans.kept(row, "class", klass), "confirmed"
        marks = {"metadata": d.get("metadata", row.data.get("metadata")),
                 "title": d.get("title", row.data.get("title")), "first_line": d.get("first_line")}
        kind = "ask" if policy.is_ask(marks) else "host" if policy.is_host(marks) else \
            "item" if plans_under(parent, row, ledger) else "request"
        if row.closed is not None and prev and {kind, prev["kind"]} == {"item", "request"}:
            kind = prev["kind"]                 # closed work is what it was when it closed, whatever its parent is now
        md, mk = d.get("metadata", row.data.get("metadata")) or {}, selection.marks_of(policy)
        wait, on = waits(md.get(mk["waits_on"]), md.get(mk["parked"]), md.get(mk["until"]), e.at,
                         d.get("start_date", row.data.get("start_date")))
        standing = policy.standing_class(e.ref, d.get("title"), d.get("project"), d.get("creator")) is not None
    start, holders = _start(kind, klass, standing, row, parent, policy, ledger)
    return Route(kind, klass, read, start, holders, wait, on)


def plans_under(parent: str | None, row: Row, ledger: Ledger) -> bool:
    """Does the parent `parent` plan the issue on `row` under it, so that it is an item? It is open, and its plan
    names the issue (core.plans `items`), the `plan` tool marked the issue as its item when it filed it (`PLAN_MARK`),
    or it is work that plans its sub-issues, a request or an item as intake routed it (its plan, filed once it is
    released, names them). It plans nothing when it is host-session work, an ask or a step (a person's, which nobody
    plans), closed, or not on the ledger.

    Ported from the control plane, where a child no plan names went to an agent by its own Lane (cp/steps/dispatch.py
    `lane_of` and `route`, :210 and :237, from `orphans` :635), but only under an in-flight parent (`IN_FLIGHT`, :118):
    here such a child is a request, planned and given out as one. Closed work plans nothing more, whenever it closed:
    the control plane's close left each part still open "a row of its own under its own rules" (cp/intake.py:2122
    `board_close`), and dispatch gives out nothing of a closed request, so a sub-issue left open under one is a
    request too (STK-3449: STK-3184, STK-3206 and STK-809 stayed items of closed work, given to nobody). Only open
    work moves so: a closed sub-issue keeps the kind it closed with (`route`), or every item of a finished request
    would read as a request at its next comment."""
    up = ledger.get(f"board:{parent}") if parent else None
    if up is None or up.closed is not None:
        return False
    key = row.id.removeprefix("board:").upper()
    if any(i.key.upper() == key for i in plans.items(up)) or marked(row, parent):
        return True
    return up.kind == "request" and kind_of(up) in ("request", "item")


PLAN_MARK = "plan"              # metadata on an item the `plan` tool filed: the key of the request whose plan it is on


def marked(row: Row, parent: str | None) -> bool:
    """Did the `plan` tool file the issue on `row` as an item of `parent`'s plan (its metadata `plan` names it)? The
    tool files a plan's items before it posts the plan (core.tools `_plan`), so under work that plans nothing else
    (host-session work) a pass between the two read each item as a request and gave it to the planning role, whose
    assignment stuck (STK-3368, STK-3369). The mark routes it an item from its filing, whatever is read first."""
    mark = str((row.data.get("metadata") or {}).get(PLAN_MARK) or "").strip().upper()
    return bool(mark) and mark == str(parent or "").upper()


def kind_of(row: Row) -> str:
    """What the issue on `row` is, as intake routed it (KINDS); a step's own row is a step. A row intake has not routed
    reads as before routes were kept: an item when it has a parent, else a request."""
    if row.kind == "step":
        return "step"
    return (row.data.get("route") or {}).get("kind") or ("item" if row.data.get("parent") else "request")


def sub_issue(row: Row) -> bool:
    """Is the issue on `row` part of other work: it has a parent and is not routed a request? An issue under a parent
    that plans nothing is a request (`plans_under`), counted as top-level work wherever that is counted."""
    return bool(row.data.get("parent")) and kind_of(row) != "request"


def carries_marks(e: Event) -> bool:
    """Does the event carry what routes its issue (as a board connection sends with every event of an issue)?"""
    return any(k in e.data for k in ("impact", "labels", "first_line", "metadata", "title", "creator"))


def _start(kind: str, klass: str, standing: bool, row: Row, parent: str | None, policy: PolicySet,
           ledger: Ledger) -> tuple[str, tuple[str, ...]]:
    """How the work starts, and who holds the word when a person's release starts it."""
    right = policy.classes[klass].start
    if kind == "ask":
        return "alone", ()
    holders = tuple(_holders(policy, right if right != ALONE else "release"))
    if _released(row.id, ledger):
        return "release", holders
    if standing:
        return "standing", ()
    if kind == "host":
        return "take", ()
    if kind in ("item", "request") and engine.released(row.id, parent or "", policy, ledger, own=False):
        return "parent", ()                     # a request under a host session's take too (cp/intake.py:823)
    if kind == "item" and filed_ahead(row, parent, policy, ledger) is not None:
        return "parent", ()                     # it starts with its request's release, whatever its class's right
    if right == ALONE:
        return ("review", holders) if selection.delegates(policy) else ("alone", ())
    return "release", holders


def filed_ahead(row: Row, parent: str | None, policy: PolicySet, ledger: Ledger) -> Row | None:
    """The request the item on `row` was filed ahead of: its parent `parent`, open, routed a request or an item and not
    released yet (`released`), whose plan names the item (core.plans `items`) or whose `plan` tool filed it as its item
    (`marked`). An epic in shape has its items filed before its release (core.tools `_breaks_down`, STK-3605): each
    starts with that release (`_start`: `parent`), works inside its consent and is checked as its item (`filing`), and
    neither waits for a `release` of its own nor shows as one (`waiting_release`); dispatch gives it out once the
    release covers it (core.engine `released`). None for any other issue: an item no plan names waits for its own, as
    before. New (STK-3667: 30 items filed ahead of an epic's release were each checked as released alone, and their
    filing notes started 28 Planner runs): the control plane filed no items before a release. It extends the control
    plane's rule for released work, a sub-issue filed under released work in flight rides its request's release (D36,
    cp/steps/dispatch.py:636-637, core.checks `_rides`), to the items a plan names before that release."""
    up = ledger.get(f"board:{parent}") if parent else None
    if up is None or up.closed is not None or kind_of(up) not in ("request", "item") or released(up, policy, ledger):
        return None
    key = row.id.removeprefix("board:").upper()
    return up if marked(row, parent) or any(i.key.upper() == key for i in plans.items(up)) else None


def waits(waits_on: str | None, parked: str | None, until: str | None, at: datetime,
          start_date: str | None = None) -> tuple[str, str | None]:
    """(the wait, the date or whom) the `waits_on` and `parked` marks' words and a start date hold, the metadata's
    under the `until` mark first (as core.waits reads it first), else the board's own (`start_date`, an issue's field
    on Multica, which the control plane read, cp/intake.py:687); ("none", None) when nothing."""
    on = str(waits_on or "").strip()
    if on:
        day = DAY.match(on)
        if day:
            return "date", day.group("day")
        whom = WHOM_END.split(on, maxsplit=1)[0].strip().rstrip(".")
        return "person", (whom[:ON_MAX].rstrip() or None)
    if str(parked or "").strip():
        return "parked", None
    start = str(until or start_date or "")
    day = DAY.match(start)
    if day:
        try:
            if date.fromisoformat(day.group("day")) > at.date():
                return "date", day.group("day")
        except ValueError:
            pass
    return "none", None


def _holders(policy: PolicySet, right: str) -> list[str]:
    """The people who hold `right`, never an agent: the owner, and the people the role names (core.policy
    `holders`)."""
    return [p for p in sorted(policy.holders(right)) if not policy.is_agent(p)]


def _released(rid: str, ledger: Ledger) -> bool:
    """Did a person release the work on its own row (said there, or said for it elsewhere and copied to it)?"""
    return any(t.rule == "command.release" and t.verdict == "proceed" for t in ledger.transitions(rid))


def released(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Is the work on `row` released, as its route reads it: standing work and work that starts alone are, and work that
    starts on a release (or with its parent, on the Reviewer's or on a host session's take) is once it was released,
    taken or started, on its own row or on an ancestor whose release covers it, or has a standing ancestor that covers
    it, started or not (`engine.released`, the one reading the agreement check uses too). A row intake has not routed
    is not. Whether it waits (the route's `wait`) and whether
    it is on hold (`engine.held`) are the caller's to read."""
    r = row.data.get("route")
    if not r:
        return False
    if r.get("start") in ("standing", "alone"):
        return True
    return engine.released(row.id, row.data.get("parent"), policy, ledger)


def standing_keys(policy: PolicySet) -> set[str]:
    """The keys of the standing issues: selection.yml `params.standing`, and each classes.yml `standing` row that names
    an issue (core.policy `Standing.issue`)."""
    return {str(k).upper() for k in ((policy.selection or {}).get("params") or {}).get("standing") or []} | \
        {s.issue.upper() for s in policy.standing if s.issue}


def unreleased(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Is the work on `row` a routed request or item that nobody released (`released`), unless it is a standing issue
    (`standing_keys`), the control issue (core.control `at_issue`, no work at all) or a `draft` gave it to the Planner
    (core.plans `drafting`)? The one reading of work that waits for its release, which `post` moves back to the filed
    state (`_filed_back`) and core.health `unreleased_work` names where that move missed it."""
    return bool(row.data.get("route")) and kind_of(row) in ("request", "item") and \
        row.id.removeprefix("board:").upper() not in standing_keys(policy) | {str(control.at_issue(ledger)).upper()} \
        and not plans.drafting(row) and not released(row, policy, ledger)


def released_at(row: Row, policy: PolicySet, ledger: Ledger) -> datetime | None:
    """When the work on `row` was released, as `released` reads it: at its filing for standing work and work that
    starts alone, else at the earliest release, take or start on its row or on an ancestor whose release covers it
    (`engine.released_at`). None while it is not released, or intake has not routed it."""
    r = row.data.get("route")
    if not r:
        return None
    if r.get("start") in ("standing", "alone"):
        return row.opened
    return engine.released_at(row.id, row.data.get("parent"), policy, ledger)


# --- the pass ---------------------------------------------------------------------------------------------------------
@dataclass
class Result:
    routed: int = 0             # routes recorded, new or changed
    incomplete: int = 0         # filings recorded without a part their kind of work names (`filing`)
    strays: int = 0             # issues recorded in the owner's inbox that are neither an ask nor a step
    signins: int = 0            # agent runs recorded as failed on the model's sign-in
    near_misses: int = 0        # people's comments that start with a command word and decided nothing
    commented: int = 0          # comments posted on the board for the six checks
    uncommented: list[str] = field(default_factory=list)   # comments the board did not take: "<issue>: <why>"
    due: list[tuple[str, str, str, str, str]] = field(default_factory=list)   # (mark, issue, text, row key, of) to post
    touched: set[str] = field(default_factory=set)      # issues with an event recorded this pass, but for its reads
    classes: list[tuple[str, str, str]] = field(default_factory=list)   # (issue, class, the word's event) to write


def record(e: Event, t: Transition | None, policy: PolicySet, ledger: Ledger, res: Result,
           register: list[roles.Role] | None = None) -> None:
    """After the watch recorded `e` (its transition `t`; None when the ledger had it already): the issue's route when
    new or changed, a filing that lacks a part (`filing`), an assignment to the owner that is a stray. Each at the
    event's own time, so how a history is split into passes changes nothing, but for the moment the filing check first
    ran (`first_ran`). What needs a comment waits in `res.due`. `register`: the team's roles (the default pack's when
    not given), whose agents a reply's wake would wake (`_replied`)."""
    if t is not None and e.source == "board" and e.kind == "run.finished":
        _signin(e, policy, ledger, res)
    if t is None or e.source != "board" or "/runs/" in e.ref or \
            (e.kind not in ISSUE_KINDS and not e.kind.startswith("step.")):
        return
    row = ledger.get(f"board:{e.ref}")
    if row is None:
        return
    if e.data.get("action") != "read":
        res.touched.add(e.ref)                      # a filing's notice waits for a pass without one (`post`)
    r = route(e, row, policy, ledger)
    fresh = row.data.get("route") is None
    if row.data.get("route") != r.data():
        _routed(e, row, r, policy, ledger)
        res.routed += 1
    if carries_marks(e):
        _waited(e, row, fresh, policy, ledger)
        _wait_above(e, row, policy, ledger)
    if t.from_state and t.from_state != t.to_state and (row.closed is not None) != policy.terminal(t.from_state):
        # it closed, or it was reopened: what is open under it is its own work now, or its items again
        if row.closed is None:
            res.routed += adopted(e, policy, ledger)
        elif _stands(t, policy):
            res.routed += orphaned(e, policy, ledger)
    _edited(e, row, ledger)
    _described(e, row, ledger)
    _filing(e, row, policy, ledger, res)             # it reads the row: a `## Consent` comment counts too
    _kept(row, e.at, policy, ledger, res)           # a release kept for its filing, once that lacks nothing
    if e.kind == "issue.assigned":
        _stray(e, row, policy, ledger, res)
    if e.kind == core_steps.UNMATCHED:
        _unmatched(e, row, ledger, res)
    if e.kind == "issue.comment":
        _replied(e, row, policy, ledger, roles.pack() if register is None else register)
        said = core_steps.on_ask(e, row, policy, ledger)    # a step's reply on its ask issue, which the engine applied
        if said is not None and said.kind == core_steps.UNMATCHED and (step := ledger.get(f"board:{said.ref}")):
            _unmatched(said, step, ledger, res)
        _near_miss(e, t, row, policy, ledger, res)
        _release(e, t, row, policy, ledger, res)
        _class(e, t, row, policy, ledger, res)
        _refused(e, t, row, policy, ledger, res)
        _exit_refused(e, t, row, policy, ledger, res)


def post(res: Result, board: Board | None, policy: PolicySet, ledger: Ledger, register: list | None = None,
         asker=None, now: datetime | None = None) -> None:
    """With writes on: post the comments the board refused on an earlier pass, then this pass's, each mentioning
    nobody and each only while it still applies (`_applies`); a refused one that no longer applies is dropped. A filing
    that lacks a part tells whoever filed it (`_woken`, `_ask_filer`): on a request not released yet, the agent of the
    role classes.yml `consent_fix` names (`register`, the watch's role register) is woken on its issue with the text,
    to add them, instead of the comment (`_fixer`); else an agent that filed it is woken so; else the comment names
    them, and a person who filed it, as people.yml names them, is asked once for that version through `asker` (the
    watch's poster, core.asks `post`) at `now`.

    The first notice of a filing's version waits until the filing has settled: it is kept as its mark (`SETTLING`)
    and told on the first pass that records no event of its issue (`res.touched`, the watch's own read aside), if that
    version is still the issue's last check and still lacks a part; nobody is woken or asked before then. A version
    read on a pass with no event of its issue (a plan on its parent named it, core.plans `track`) is told at once. A
    board may write a new issue in several calls: Multica keeps no metadata sent with a new issue, so the filing writes
    each key after it (adapters/multica.py `file_issue`), and a pass can read the issue between them (STK-5342: told
    it lacked its `playbook` and `serves` 14 s after its filing, as the last key landed, STK-5343). Each key that
    lands is an event of the issue, read again as a new version, so the notice names only what is still missing, a
    pass late and never lost. A pass with no event of the issue is the settle, not a fixed time: ported from the
    control plane's `consent_route` (cp/intake.py:1019-1022), which read a request again once `CONSENT_SETTLE` (2
    minutes, :153) old and on each board update; the pass needs no time value of a team's own. A comment the board
    refused is tried again as before, unheld."""
    _answered_by_edit(policy, ledger, now or datetime.now(timezone.utc))
    due = res.due or ledger.marks(MARK)
    fixer = _fixer(board, policy, register) if due else {}
    agents = _agents(board) if due else (lambda _: None)
    for mark, raw in sorted(ledger.marks(MARK).items()):
        ref = mark.split(":", 2)[2].split("#", 1)[0]
        row = ledger.get(f"board:{ref}")
        held = json.loads(raw)
        if row is None or not _applies(row, held["key"], held.get("of"), policy, ledger):
            ledger.set_mark(mark, None)
            continue
        if held.get(SETTLING) and ref in res.touched:
            continue                                # still being written: it waits for a pass without an event of it
        wake = _woken(row, held["key"], fixer, policy, ledger, agents)
        _comment(mark, ref, _fixed(ref, held["text"], held["key"], wake, policy, ledger), row, held["key"],
                 held["of"], board, ledger, res, wake)
        if held.get(SETTLING) and held["key"] == CHECKED and wake is None:
            _ask_filer(row, held["of"], asker, policy, ledger, now or datetime.now(timezone.utc), res)
    for mark, ref, text, key, of in res.due:
        row = ledger.get(f"board:{ref}")
        if row is None or not _applies(row, key, of, policy, ledger):
            continue
        if key == CHECKED and ref in res.touched:   # a filing's first notice waits for it to settle (above)
            if board is not None:
                ledger.set_mark(mark, json.dumps({"text": text, "key": key, "of": of, SETTLING: True}))
            continue
        wake = _woken(row, key, fixer, policy, ledger, agents)
        _comment(mark, ref, _fixed(ref, text, key, wake, policy, ledger), row, key, of, board, ledger, res, wake)
        if key == CHECKED and wake is None:
            _ask_filer(row, of, asker, policy, ledger, now or datetime.now(timezone.utc), res)
    for mark, raw in sorted(ledger.marks(CLASS_OWED).items()):     # a class the board refused on an earlier pass
        held = json.loads(raw)
        _write_class(mark.removeprefix(CLASS_OWED), held["class"], held["of"], board, ledger, res)
    for ref, klass, of in res.classes:
        _write_class(ref, klass, of, board, ledger, res)
    from mandately.core import waits                    # it reads core.checks, which reads this module
    res.uncommented += waits.rewrite(board, policy, ledger, now or datetime.now(timezone.utc))   # a wait in words
    _filed_back(board, policy, ledger, res, now or datetime.now(timezone.utc))


def _filed_back(board: Board | None, policy: PolicySet, ledger: Ledger, res: Result, now: datetime) -> None:
    """Mandately alone decides that work starts: unreleased work (`unreleased`) that nobody holds, in the state the
    board's `todo` means, goes back to the filed state (core.selection `_filed`, the board's backlog), on the board and
    on the ledger, with one note saying what starts it (none on a plan's item filed ahead of its request's release:
    the request's own note says it, and a note on each item would wake the Planner, STK-3667). A filer that leaves out
    the status puts new work in the board's default, `todo` (Multica has no setting for it), and a person's drag there
    is no release either, so each such move goes back the same way. Only once its filing has settled, on a pass that
    records no event of the issue (`post`): a board writes a new issue's metadata after it, and that may route it an
    ask. A move the board refused
    is tried again on the next pass, as the row still reads `todo`, and a refused note waits as its mark while the work
    stays there unreleased (`_applies`). Released work, standing issues, a plan's items under a released request and
    work a person or an agent holds stay where they are.

    Ported from the control plane's todo_leak (cp/steps/invariants.py:1116-1137 before STK-2582 deleted it, with
    tools/release_guard.py:438-443 `todo_leak` at 1f1b912d^, STK-938), which moved unreleased work in `todo` that no
    person held back to backlog once it found it; here intake moves it before admission or the watch reads it, and
    core.health `unreleased_work` stays as the detector for any path this misses, an agent's hold included. The control
    plane counted a person's assignment as a release (release_guard.py:419-431 `persons_assignment` at 1f1b912d^);
    here only a `release` releases (STK-4757, the owner's word of 19 December 2026: a person's move is not a release),
    so a person's assignment neither releases the work nor moves it: a person who holds it works it, and no agent is
    given it."""
    todo, filed = policy.state_for("todo"), policy.state_for("backlog")
    for ref, seen in [(k, r) for r in (reads.peek(ledger, "request", True) if todo and filed and todo != filed and
                                       offers(board, "issues") else ()) if r.state == todo and
                      not r.data.get("assignee") and (k := r.id.removeprefix("board:")) not in res.touched and
                      unreleased(r, policy, ledger)]:
        try:
            board.move_issue(ref, "backlog")
        except Exception as err:  # noqa: BLE001 - its row still reads `todo`: tried again on the next pass
            res.uncommented.append(f"{ref}: the move back to `backlog`: {err}")
        else:
            ledger.put(row := replace(ledger.get(seen.id), state=filed, updated=now))   # a copy: `seen` is the store's
            ledger.record(Transition(row.id, now, filed, INTAKE.id, INTAKE.type, from_state=todo, rule="intake.filed",
                                     event=f"{row.id}#filed@{now.isoformat()}", reason=f"Nobody released {ref}, so it "
                                     f"moved from `{todo}` back to `{filed}`, where work waits for its release."))
            if row.data["route"]["start"] != "parent":    # a plan's item filed ahead: its request's note says it,
                _comment(f"{MARK}filed_back:{ref}", ref, f"Moved back to `backlog`, as nobody released {ref} yet. "
                         "A move on the board is no release: " + (  # and one on each would wake the Planner (STK-3667)
                             "it starts on a person's `release` on this issue, or once the Reviewer agrees to release "
                             "it." if row.data["route"]["start"] == "review" else
                             "it starts on a person's `release` on this issue."),
                         row, "filed_back", now.isoformat(), board, ledger, res)


def _applies(row: Row, key: str, of: str | None, policy: PolicySet, ledger: Ledger) -> bool:
    """Does a comment still say something true of the issue? A stray's (`of` its assignment's event) while that
    assignment is the open stray; a move back's (`_filed_back`) while the work is still in the filed state and nobody
    released it; an incomplete block's (`of` its description version) while the issue's last check is that version
    and found kinds missing."""
    if row.closed is not None:
        return False
    if key == "stray":
        return _is_open_stray(row, policy) and row.data["stray"].get("event") == of
    if key == "signin":
        return (row.data.get("signin") or {}).get("event") == of
    if key in (NEAR_MISS, RELEASE, REFUSED, UNMATCHED):     # its comment, while no reply or answer is posted
        missed = row.data.get(key) or {}
        return of in missed and missed[of] is None
    return row.state == policy.state_for("backlog") and unreleased(row, policy, ledger) if key == "filed_back" else \
        (check := row.data.get(CHECKED) or {}).get("version") == of and bool(check.get("parts", check.get("missing")))


PLANNED = "planned"                 # the `action` of the read of an item's filing when a plan names it (`named`)


def named(e: Event, keys: list[str], policy: PolicySet, ledger: Ledger, res: Result | None = None) -> int:
    """After a plan on the issue `e` is about was kept (core.plans `track`, `e` its comment): each issue it names that
    is a sub-issue of it is routed again, as its item, at the plan's time, where that changes its route: one routed a
    request (filed before the plan named it, under work that plans nothing else, such as host-session work), and an
    item the plan names ahead of its request's release (`filed_ahead`), which then starts with it. With `res` (the
    watch's), the filing of each one routed again or filed ahead is read again at the plan's time (`_filing`): its kind
    of filing may have changed, and the plan line is what an item filed ahead serves (`_item_serves`). Closed work
    plans nothing: none is routed. How many it routed."""
    up = ledger.get(f"board:{e.ref}")
    if up is not None and up.closed is not None:
        return 0
    n = 0
    for key in keys:
        row = ledger.get(f"board:{key}")
        prev = row.data.get("route") if row is not None else None
        if not prev or prev["kind"] not in ("request", "item") or \
                str(row.data.get("parent") or "").upper() != e.ref.upper():
            continue
        ahead = filed_ahead(row, row.data["parent"], policy, ledger) is not None
        if prev["kind"] == "item" and not ahead:
            continue                            # any other item keeps its route until its own next event
        start, holders = _start("item", prev["klass"], prev["start"] == "standing", row, row.data["parent"], policy,
                                ledger)
        r = Route("item", prev["klass"], prev["read"], start, holders, prev["wait"], prev["on"])
        moved = r.data() != prev
        if moved:
            _routed(e, row, r, policy, ledger)
            n += 1
        if res is not None and (moved or ahead):
            _filing(Event("board", "issue.edited", e.at, key, e.actor, {"action": PLANNED}, id=f"{e.id}#{key}"), row,
                    policy, ledger, res)
    return n


def _stands(t: Transition, policy: PolicySet) -> bool:
    """Does the close `t` records stand: a person's, a cancel, or any close where lifecycle.yml `landing.keeps_open`
    does not name `sub_issue`? An agent's or a script's done with a sub-issue open is moved back (core.closing
    `undo`), so what is under it stays its items."""
    return t.actor_type == "person" and not policy.is_agent(t.actor) or t.to_state != policy.done_state or \
        "sub_issue" not in policy.landing_keeps_open


def orphaned(e: Event, policy: PolicySet, ledger: Ledger) -> int:
    """After the issue `e` is about closed (`e` the move that closed it): each open sub-issue of it routed an item is
    routed again, as a request, at the close's time, released with its parent as before (`_start`), so it is planned
    and given out as any request (`plans_under`: closed work plans nothing more). How many it routed."""
    return _under(e, "item", "request", policy, ledger)


def adopted(e: Event, policy: PolicySet, ledger: Ledger) -> int:
    """After the issue `e` is about was reopened (`e` the move): each open sub-issue of it routed a request that it
    plans again (`plans_under`) is routed again, as an item, at the reopen's time, as its own next event would route
    it. One that got a plan of its own, or went to an agent to plan, stays the request it became. How many."""
    return _under(e, "request", "item", policy, ledger)


def _under(e: Event, was: str, to: str, policy: PolicySet, ledger: Ledger) -> int:
    n = 0
    for row in ledger.rows(kind="request", open_only=True):
        prev = row.data.get("route")
        if row.closed is not None or not prev or prev["kind"] != was or \
                str(row.data.get("parent") or "").upper() != e.ref.upper():
            continue
        if to == "item" and (row.data.get("plan") or row.data.get("planning") or
                             not plans_under(row.data["parent"], row, ledger)):
            continue
        start, holders = _start(to, prev["klass"], prev["start"] == "standing", row, row.data["parent"], policy,
                                ledger)
        _routed(e, row, Route(to, prev["klass"], prev["read"], start, holders, prev["wait"], prev["on"]), policy,
                ledger)
        n += 1
    return n


def _routed(e: Event, row: Row, r: Route, policy: PolicySet, ledger: Ledger) -> None:
    digest = hashlib.sha256(json.dumps(r.data(), sort_keys=True).encode()).hexdigest()[:8]
    row.data["route"] = r.data()
    ledger.put(row)
    parent = row.data.get("parent")
    ahead = r.kind == "item" and r.start == "parent" and filed_ahead(row, parent, policy, ledger) is not None
    ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                             event=f"{e.id}#route:{digest}", verdict="record", rule="intake.routed",
                             reason=r.text(row.id.removeprefix("board:"), parent, ahead)))


def _waited(e: Event, row: Row, fresh: bool, policy: PolicySet, ledger: Ledger) -> None:
    """Keep when the wait now on the issue was written (`data.wait_since`): the time its words, the route's wait and the
    `parked` and `waits_on` marks, last changed (`data.wait_words`); the route's `on` alone is not compared, as it is the
    `waits_on` mark's reading (a route read off a first line before STK-3280 named it in the line's words). A release
    answers only a wait it came after (core.waits). On a row read before they were kept, the words are dated at its
    last route before this event, as a mark's always were: the route reads the marks alone since STK-3280."""
    from mandately.core.playbooks import WAIT_MARKS
    marks = policy.playbooks.waits if policy.playbooks else WAIT_MARKS
    md, route = row.data.get("metadata") or {}, row.data.get("route") or {}
    words = [route.get("wait"), route.get("on"), *(str(md.get(marks[k]) or "").strip() for k in ("parked", "waits_on"))]
    kept = row.data.get("wait_words")
    if kept is not None and [kept[0], *kept[2:]] == [words[0], *words[2:]]:    # the route's `on` is the mark's reading
        return
    at = e.at
    if kept is None and not fresh:
        at = max((t.at for t in ledger.transitions(row.id) if t.rule == "intake.routed" and t.at < e.at), default=e.at)
    row.data.update(wait_words=words, wait_since=at.isoformat())
    ledger.put(row)


# --- the filing (STK-3605) --------------------------------------------------------------------------------------------
INCOMPLETE = "intake.incomplete"    # a filing recorded without a part its kind of work names (the rule since STK-2686)
FILING_ASK = "intake.filing"        # the one ask to the person who filed it, once per version
CHECKED = "consent_check"           # the row key of the last version read: its `version`, the set the rows gave
#                                     (`set`), the parts it lacks (`parts`), the consent kinds it lacks (`missing`, read
#                                     by cli/inbox and core.issues) and the comment's id (`comment`)
EDITED = "edited_at"                # the row key: when the issue was last edited, as the board reports it (`_edited`)
BEFORE = "before"                   # the kind of filing of work filed before the table first ran: its consent alone,
#                                     read as it was before STK-3605 (`_before`)
WORDS = {"project": "its board project", "playbook": "its playbook", "class": "its class",
         "outcome": "the outcome item it serves", "consent": "its consent lines", "check": "its own box check",
         "cause": "its cause"}


@dataclass(frozen=True)
class Filing:
    """What a work issue's filing lacks, as selection.yml's `filing` rows and its playbook's template read it."""
    needs: str                              # its kind of filing: the deciding row's verdict, of FILING_KINDS
    why: str                                # that row's `why`
    missing: tuple[str, ...] = ()           # the parts it lacks, in the set's order
    lacks: tuple[str, ...] = ()             # the consent kinds its class needs that its consent has no line of
    checks: tuple[tuple[str, str, str], ...] = ()   # each box check its scope calls for: (the issue that asks it,
    #                                                 the metadata it lacks of it, a path both touch)
    unknown: tuple[str, ...] = ()           # parts whose fact could not be read: never named missing
    book: str = ""                          # the playbook whose template it was read against
    parts: tuple[str, ...] = ()             # the parts that template names for its kind
    widens: tuple[str, ...] = ()            # its own `scope:` entries outside its parents' scope (`_widens`)
    unasked: tuple[tuple[str, str, str, int], ...] = ()     # each box check its scope covers that it is not asked
    #                                                 for, as `checks`, with the seconds both checks' parts would take
    wide: tuple[tuple[str, tuple[str, ...]], ...] = ()     # its own `scope:` entries that cover a path no deputy
    #                                                 answers for, which its brief names none of, each with those paths
    since: str = ""                         # when the times its cause is missing for came (core.repeats `unsorted`)


def first_ran(policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Keep when the `filing` table first ran on this ledger (core.reactions `table_first`), once: the watch's first
    pass that loads it, before it records an event. An issue filed before then, and not edited since, is `before_rule`,
    as core.reactions holds a fact from before it first ran ("before this rule first ran on this ledger, so it wakes
    nobody"): an upgrade names nothing on old work."""
    from mandately.core import reactions            # it reads core.dispatch, which reads this module
    if policy.filing[0]:
        reactions.table_first("filing", ledger, now)


def _edited(e: Event, row: Row, ledger: Ledger) -> None:
    """Keep when the issue was last edited (`EDITED`): an `issue.edited` event, a change to its description, its
    metadata or another of its fields as the board reports it (Multica's `description_updated`, `metadata_updated`,
    and the rest), never the watch's own read of it (`action: read`)."""
    if e.kind != "issue.edited" or e.data.get("action") == "read":
        return
    kept = row.data.get(EDITED)
    if kept is None or datetime.fromisoformat(kept) < e.at:
        row.data[EDITED] = e.at.isoformat()
        ledger.put(row)


FIRST_LINE = "first_line"            # the row key: the description's first line as the last event that carried it read
BODY = "body_changed_at"            # the row key: when its description last changed with its first line kept (`_described`)
WROTE = "described_at"              # the row key: when its description last changed, its first line or not
BRIEF = "brief_scope"               # the row key and the event's: its brief's own `scope:` lines (core.consent `brief`)
HEADS = "headings"                  # the row key and the event's: the headings its description holds (core.repeats)
NAMED = "brief_paths"               # the row key and the event's: the paths its brief names in backticks (`_covered`)


def _described(e: Event, row: Row, ledger: Ledger) -> None:
    """Keep the description's first line as each event carries it (`FIRST_LINE`), and when its body changed (`BODY`):
    an `issue.edited` whose board action is a description's change (Multica's `description_updated`) and whose first
    line is the one kept before it, so the edit is to its body, not to the routing line a session or the board rewrites
    (STK-3605: a description that changes after its plan sends an epic back to shape, core.phases `again`). An event
    carries the first line as the description reads when it was read, so a change of both in one read counts as the
    first line's. The first line is kept as text, and routes nothing (AGENTS.md rule 5: no metadata holds it). So are
    the brief's own `scope:` lines (`BRIEF`), as the same read gives them, None when it gives none: what `_covered`
    reads first, and no consent; and the paths the brief names in backticks (`NAMED`, core.plans `paths_in`), which a
    wildcard `scope:` line counts there only for; and the headings it holds (`HEADS`), which say whether a request
    lifecycle.yml `repeats` filed has its cause on it, as when it last changed at all does for one opened again
    (`WROTE`; core.repeats `unsorted`)."""
    line = e.data.get("first_line")
    if line is None:
        return
    kept, changed = row.data.get(FIRST_LINE), False
    for k in (BRIEF, NAMED, HEADS):
        if row.data.get(k) != e.data.get(k):
            row.data[k], changed = e.data.get(k), True
    if e.kind == "issue.edited" and e.data.get("action") == "description_updated":
        for k in (WROTE, BODY) if kept == line else (WROTE,):
            if row.data.get(k) is None or datetime.fromisoformat(row.data[k]) < e.at:
                row.data[k], changed = e.at.isoformat(), True
    if kept != line:
        row.data[FIRST_LINE], changed = line, True
    if changed:
        ledger.put(row)


def _before_rule(row: Row, ledger: Ledger) -> bool:
    """Was the issue filed before the `filing` table first ran on this ledger (`first_ran`), with no edit since? On a
    ledger it never ran on, every issue was: a replay of the board for an agent's tool (core.brief `replay`) holds no
    mark unless the watch's ledger gives it one, and it then holds back nothing the watch would not."""
    from mandately.core import reactions            # it reads core.dispatch, which reads this module
    at = reactions.table_first("filing", ledger)
    if at is None:
        return True
    edited = row.data.get(EDITED)
    return row.opened < at and not (edited and datetime.fromisoformat(edited) >= at)


def filing(row: Row, policy: PolicySet, ledger: Ledger) -> Filing | None:
    """What the issue on `row` lacks: its kind of filing, as the `filing` rows read it (core.selection OWN, `decide`),
    the parts its playbook's template names for that kind (`params.filing.needs`: the template of its own playbook,
    else of the nearest above it, else of playbooks.yml `default`, core.zoom `playbook_of`), and each of them whose fact
    is false (core.selection FILING_PARTS). The check is the filing's, the issue's template, never a phase's. None when
    it is not checked: no rows, a closed issue, an ask (an ask's own issue as Mandately filed it too, `_for_an_ask`), a
    step, the control issue (`_control`), an issue intake has not routed, or a fact the rows needed that could not be
    read (which holds nothing, as before), or work released on its own row (`_bound`): what binds it was read at its
    release, and an edit since, a new box check elsewhere or a changed outcome list asks nothing more of it (STK-4147:
    STK-3237's routing line, edited a week after its release, filed two box-check asks; the control plane read a
    request only while its row was `filed`, cp/intake.py:1015 `consent_route`). An incident's
    issue is standing work (`_incident`). The one place that decides what a filing lacks:
    intake's check on each event (`_filing`) and on each pass (`refiled`), a person's `release` (core.engine
    `filing_gaps`), the release by delegation (core.delegation) and dispatch (core.dispatch) all read it. Ported from the control plane's consent check
    at filing (cp/intake.py `consent_route`, :539 `refusal_wake`, :983 `consent_refused`), which read the consent lines
    alone: the project, playbook, class, outcome and check parts and the templates are new (STK-3605, the owner
    2026-11-15)."""
    rows, needs = policy.filing
    route = row.data.get("route") or {}
    if not rows or row.kind != "request" or row.closed is not None or \
            route.get("kind") not in ("request", "item", "host") or _for_an_ask(row, ledger) or _control(row, ledger) \
            or _bound(row, policy, ledger):
        return None
    from mandately.core import checks, repeats, zoom  # each reads this module
    kinds = {"request": lambda: route["kind"] == "request", "item": lambda: route["kind"] == "item",
             "host": lambda: route["kind"] == "host",
             "standing": lambda: route.get("start") == "standing" or checks.standing(row, policy) or
             _incident(row, ledger),
             "released_with_parent": lambda: route.get("start") == "parent",
             "before_rule": lambda: _before_rule(row, ledger)}
    verdict, decided, _ = selection.decide(list(rows), selection.Facts(kinds))
    if verdict is selection.NOT_COMPARED:
        return None
    book = zoom.playbook_of(row, policy, ledger)
    name = book.name if book is not None else ""
    parts = list(((needs.get(name) or {}).get(verdict) or []) if verdict != "none" else [])
    klass = str(route.get("klass") or policy.default_class)
    lacks = _lacks(row, klass, policy, ledger)
    widens = _widens(row, policy, ledger) if verdict != BEFORE and "consent" in parts else []
    wide = _wide(row, policy, ledger) if verdict != BEFORE and "consent" in parts else []
    found: dict = {}

    def covered():
        if "checks" not in found:
            found["checks"], found["unasked"] = _covered(row, policy, ledger)
        return found["checks"]
    facts = {"has_project": lambda: bool(str(row.data.get("project") or "").strip()),
             "has_playbook": lambda: _has_playbook(row, policy),
             "has_class": lambda: route.get("read") not in (None, "default"),
             "serves_outcome": lambda: _item_serves(row, route, policy, ledger) if route["kind"] == "item" else
             _serves(row, policy, ledger),
             "consent_complete": lambda: not lacks and not widens and not wide,
             "scope_has_check": lambda: not covered(),
             "cause_sorted": lambda: since is None}
    # a released one keeps its release and its plan: the agent that planned it is woken (core.repeats `_reopen`)
    since = None if "cause" not in parts or released(row, policy, ledger) else repeats.unsorted(row, policy, ledger)
    missing, unknown = [], []
    for part in parts:
        got = facts[selection.FILING_PARTS[part]]()
        if got is selection.NOT_COMPARED:
            unknown.append(part)
        elif not got:
            missing.append(part)
    return Filing(str(verdict), str(decided["why"]), tuple(missing), tuple(lacks) if "consent" in missing else (),
                  tuple(covered()) if "check" in missing else (), tuple(unknown), name, tuple(parts),
                  tuple(widens) if "consent" in missing else (), tuple(found.get("unasked") or ()),
                  tuple(wide) if "consent" in missing else (), since.isoformat() if since else "")


def _bound(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Is the work on `row` past its filing: started (core.engine `started`), and where its route waits for a word
    (`release`, or the Reviewer's under `review`), given that word or a host session's take on its own row? Work
    started with nobody's word still waits for one, which a filing that lacks a part refuses (core.engine
    `filing_gaps`), so it is read until then."""
    if not engine.started(row.id, policy, ledger):
        return False
    return (row.data.get("route") or {}).get("start") not in ("release", "review") or any(
        engine._release_word(t) or t.rule == engine.TAKEN and t.verdict == "proceed"
        for t in engine.history(row.id, ledger))


def _for_an_ask(row: Row, ledger: Ledger) -> bool:
    """Is the issue an ask's own, as Mandately filed it: an ask's sub-issue (core.asks `on_child`), or an issue filed
    for one ask alone (a budget's, a stay's, a key's rotation, a train's: core.asks `on_issue` and `alone`)? No
    filing check reads it, as none reads an issue intake routes an ask: a board that sends no metadata with its events
    (a test's board, an older connection) gives intake no ask mark to read there."""
    def make() -> frozenset:
        keys = {str((r.data.get("ask") or {}).get("issue") or "").upper() for kind in asks.ALONE
                for r in reads.peek(ledger, kind)}
        for a in reads.peek(ledger, "ask"):
            keys.add(str(a.data.get("child") or "").upper())
            if a.data.get("on_issue") and a.refs:
                keys.add(a.refs[0].removeprefix("board:").upper())
        return frozenset(keys - {""})
    return row.id.removeprefix("board:").upper() in reads.memo(ledger, "intake.ask_issues", make)


def _control(row: Row, ledger: Ledger) -> bool:
    """Is the issue the control issue the watch last read (core.control `at_issue`)? It is no work: a person's words
    there are levers, a bare `release` among them (`_release`), so no filing check reads it, whenever it reached the
    ledger, before the rows run, so no pack's rows can forget it. Before, only the `before_rule` row left it out, so one
    filed after the check first ran had its `release` refused for a project, playbook, class and outcome (STK-3763).
    New: the control plane had no rule for it, as its check never met the case. Its Control issue (policy/pickup.yml:126
    `control_issue`) was standing work (:195), filed on 2026-09-27, before its check at filing read new requests only
    (cp/intake.py:820-821 `consent_route`, STK-2634), and its lever words were a kind of their own (:1866-1871)."""
    from mandately.core import control              # it reads this module, through core.plans
    key = control.at_issue(ledger)
    return bool(key) and row.id.removeprefix("board:").upper() == key.upper()


def _incident(row: Row, ledger: Ledger) -> bool:
    """Is the issue an incident's, filed by Mandately from an alert (core.incidents: its `incident` row names it)? It is
    standing work, as the incident playbook is."""
    found = reads.memo(ledger, "intake.incident_issues", lambda: frozenset(
        str(r.data.get("issue") or "").upper() for r in ledger.rows(kind="incident")))
    return row.id.removeprefix("board:").upper() in found


def _lacks(row: Row, klass: str, policy: PolicySet, ledger: Ledger) -> list[str]:
    """The consent kinds class `klass` needs (classes.yml `consent`) that the issue's consent has no line of: its own
    blocks, and under classes.yml `consent_with_parent` each parent's above it, as the merge check reads them
    (core.engine `consent_of`), the reading a person's `release` met before STK-3605 (core.engine `consent_gaps` until
    STK-6252, now part of `release_refused`). None once the work started: its description's block no longer changes
    what binds (core.engine `_take_consent`), so no edit could add a line, and the merge check asks for a held path
    itself. The control plane read the consent lines at filing
    only while the issue was filed (cp/intake.py:1015); STK-3432 and STK-3442 were asked for a block written after
    their release (STK-3747)."""
    required = policy.consent_of(klass)
    if not required:
        return []
    out = consent.lacks(engine.consent_of(row.id.removeprefix("board:"), policy, ledger) or consent.Consent(),
                        required)
    return [] if out and engine.started(row.id, policy, ledger) else out


def _widens(row: Row, policy: PolicySet, ledger: Ledger) -> list[str]:
    """The `scope:` entries of the issue's own blocks (core.consent `of_row`) that its parents' scope does not hold
    (core.consent `inside`), as `<repo>:<path>`, when classes.yml `consent_with_parent` binds it by theirs and they bind
    a scope (each parent's as core.engine `consent_of_row` reads it). None once the work started, as `_lacks`. The
    merge check reads an issue's consent and its parents' as one (core.engine `consent_of`), so a sub-issue's own line
    only narrows what its parent agreed to. Ported from the control plane's release check (tools/preapproval.py:594-597
    `release_problems`: "scope `r:p` is not inside the parent's scope (a child only narrows it)", `_inside` :557), whose
    gate read the union too (:547 `lineage_consent`); from 2026-11-15 to 11-21, 5 sub-issues released on their own
    widened their parent's scope (STK-3280)."""
    own = consent.of_row(row.consent).scope
    if not policy.consent_with_parent or not own or engine.started(row.id, policy, ledger):
        return []
    up = consent.Consent()
    for rid in engine.lineage(row.id, row.data.get("parent"), ledger)[1:]:
        if (parent := ledger.get(rid)) is not None:
            up = up | engine.consent_of_row(parent, ledger)
    return [f"{r}:{p}" for r, p in own if not consent.inside(up, r, p)] if up.scope else []


def _wide(row: Row, policy: PolicySet, ledger: Ledger) -> list[tuple[str, tuple[str, ...]]]:
    """The `scope:` entries of the issue's own blocks (core.consent `of_row`) that are wider than its work where it
    counts (`wide`), its brief read from its description (`BRIEF`). None once the work started, as `_widens`."""
    if not policy.deputies or engine.started(row.id, policy, ledger):
        return []
    return wide(consent.of_row(row.consent).scope, row.data.get(BRIEF), policy)


def wide(scope: tuple[tuple[str, str], ...] | None, brief: str | None,
         policy: PolicySet) -> list[tuple[str, tuple[str, ...]]]:
    """The entries of `scope`, as `<repo>:<path>`, wider than a path a person's deputy never answers for (core.deputies
    `power_held`: the rules' power files and sensitive.yml `never_deputy`): each covers such a path and reaches past it,
    and no `scope:` line of the brief names it (`brief`: those of its description outside its `## Consent` block,
    core.consent `brief`; text, AGENTS.md rule 5). Each comes with the paths it covers so. An entry inside such a path
    (`mandately:ui/src/kit/setting.tsx` under `mandately:ui/*`) names it on purpose, and is never one. An ask about
    such work never goes to a deputy (core.deputies `route`), so a line wider than the work keeps every ask on it with
    the person (STK-5242: the `mandately:src/*` lines of STK-4968, STK-5026 and STK-5232, none of whose work touched the
    admin app). Only where people.yml names a deputy: the filing check (`_wide`) and the `plan` tool's `request`
    (core.tools `_file`). New: the control plane had no deputy."""
    if not policy.deputies or not scope:
        return []
    from mandately.core import deputies             # it reads core.engine, which reads this module
    named = {g for r, p in consent.parse(brief).scope or () for g in deputies.power_held(r, p, policy)}
    out = []
    for r, p in scope:
        held = tuple(g for g in deputies.power_held(r, p, policy) if g not in named and not _within(g, r, p))
        if held:
            out.append((f"{r}:{p}", held))
    return out


def _within(held: str, repo: str, path: str) -> bool:
    """Is the scope entry `repo:path` inside the held path `held` (`<repo>:<glob>`, or a path or glob of any repo)?"""
    m = consent.ENTRY.match(held)
    return consent.inside(consent.Consent(scope=((m["repo"], m["path"]) if m else (repo, held),)), repo, path)


def _has_playbook(row: Row, policy: PolicySet) -> bool:
    """Does the issue's playbooks.yml `marks.playbook` metadata name one of the pack's playbooks (core.engine keeps it
    on the row as `playbook`, a person's confirmed value included)? Never the `default` an issue with none runs."""
    from mandately.core import playbooks
    book = playbooks.named(row.data.get("playbook"))
    return bool(book) and (policy.playbooks is None or book in policy.playbooks.playbooks)


def _item_serves(row: Row, route: dict, policy: PolicySet, ledger: Ledger):
    """Does an item serve the outcome? As check 1 reads it (core.checks `serves`: its lineage reaches a person's word),
    but for an item filed ahead of its request's release (`filed_ahead`): until that release no word of a person may be
    above it (STK-3667 was filed by an agent's account), so its plan line is read, as the release will read it
    (core.checks `planned_serves`). NOT_COMPARED while the plan does not list it yet (the `plan` tool files its items
    before it posts the plan): it is read again when the plan names it (`named`)."""
    from mandately.core import checks                 # it reads this module
    up = filed_ahead(row, row.data.get("parent"), policy, ledger) if route.get("start") == "parent" else None
    if up is None:
        return checks.serves(row, policy, ledger)
    said = checks.planned_serves(row, up, policy, ledger)
    return selection.NOT_COMPARED if said is None else said


def _serves_mark(policy: PolicySet) -> str:
    return policy.playbooks.marks.get("serves", "serves") if policy.playbooks else "serves"


def _serves(row: Row, policy: PolicySet, ledger: Ledger):
    """Does a request name the outcome item it serves? When its project has no outcome list, it is its own outcome item
    (core.checks); else its playbooks.yml `marks.serves` metadata gives an item's number in the list agreed for it
    (core.checks `outcomes`), not one a person let go, or a standing issue's key. NOT_COMPARED while the project's list
    was never read."""
    from mandately.core import checks                 # it reads this module
    project = str(row.data.get("project") or "").strip()
    listed = checks.outcome_list(project, ledger) if project else []
    if listed is None:
        return selection.NOT_COMPARED
    if not listed:
        return True
    oc = row.data.get("outcomes") or {}
    agreed = oc.get("agreed") or listed
    said = str((row.data.get("metadata") or {}).get(_serves_mark(policy)) or "").strip()
    if said.isdigit():
        return 1 <= int(said) <= len(agreed) and agreed[int(said) - 1] not in (oc.get("dropped") or [])
    return bool(said) and policy.standing_key(said.upper()) is not None


def _covered(row: Row, policy: PolicySet, ledger: Ledger) -> tuple[list[tuple[str, str, str]],
                                                                     list[tuple[str, str, str, int]]]:
    """Each box check of another issue whose change touched a path the issue's own work reaches, that the issue
    does not ask itself: (the issue that asks it, what the issue lacks of it as metadata to set, the first such path),
    one for each check. The ledger's own record of each check is its box row (core.minter: refs the change and the
    issue, `data.issue`), and the change's row keeps its paths. A check is a list of named parts (core.minter
    `parts_of`: an issue's own `fixture` and `verify`, then those its `verify_with` names), and an issue asks another's
    check itself when each of that check's parts is one of its own by name (or by an equal command: one part each), and
    its own `shots` frame each of the other's pages, in any order (`_uncarried`); what it lacks is
    `verify_with` naming that issue, never its command pasted, and the pages its `shots` do not frame, never the
    other's value whole. The paths are the work's own (STK-5021, K8): once a change of the issue is open, the files it
    touches (`_changed`, core.minter `own_paths`, as the merge check reads them), so a check whose change touched none
    of them is not asked; before that, its brief's own `scope:` lines (`BRIEF`: those of its description outside its
    `## Consent` block, core.consent `brief`), else, for a request or host work, its own consent's (core.engine
    `consent_of_row`), never a parent's, a path in them as the merge check matches one (core.consent `covers`). A
    parent's scope still binds the merge check; only this read changed. A path only a wildcard line reaches (a `*`, `?` or `[`, or a folder ending in `/`) counts
    only where its brief names it in backticks (`NAMED`: the board's `brief_paths`, core.plans `paths_in` over its
    description outside `## Consent`); a path a line names exactly counts as it is. STK-5297's brief had
    `scope:` lines for `compiler/tests/*` and `api/tests/*` and named none of the files under them that STK-3804's,
    STK-3930's, STK-3945's and STK-3064's changes touched, and was asked those four checks, about 3 hours of other
    suites at every head (STK-5306). Before, the scope was the lineage's, so STK-4394, an item that changed one file of the mandately repository, was
    asked 17 checks of another repository its request's wide scope met. Then it was its consent's, but
    the `plan` tool writes its request's block into each item it files (core.tools `_plan`), so STK-5131, whose brief
    named two paths of the api, was asked three checks through a runbook page only its request's block named
    (STK-5136). An item (its route's `kind`) with no open change and no brief `scope:` line has no path of its own,
    so it is asked none, and nothing more of it: its request's block says nothing of the paths it will change, and an
    item that reads or changes no file needs no box (STK-5844: STK-5010, an item that opened no change, was asked
    four checks through its request's block; until then such an item was told to add `scope:` lines instead,
    STK-5228). A path connections.yml `cloud.unboxed` names (core.policy `boxless`) is no box check's: it asks none,
    so an item whose own paths are all such pages (a doc-only item) is asked none either. An issue with no `scope:`
    line and no open change touches no path.
    New: the control plane read only an issue's own `verify` (gate/gatekeeper.py:1065-1069), so STK-3374
    changed files STK-3195's and STK-3401's check covers, asked none, and its change merged with no box check on
    2026-11-14. Until STK-4124 the overlap was a substring of the `verify` strings, so STK-4051's chain split into
    subshells no longer held STK-3064's command and sat 8 hours in `admitted`.

    A check reaches only what its parts read (`_reads`): of the paths of its change the issue reaches, one counts only
    where a part of that check (its own `fixture` and `verify`, and those its `verify_with` names) was written for a
    change that touched the path too (core.minter `changed_by`: the changes of the issue the part is the own part of, as
    `apart` reads them), and names the path's first segment in its command, compared with the first segments of that
    issue's own paths alone (`_read_by`);
    where its command names none of them (a bare `npm test`), every such path counts. A check with `shots` of its own
    frames its pages for its own change, so its paths all count, as before. STK-5476, a one-key copy fix to
    `app/src/i18n/locales/*/chat.json`, was asked STK-4052's check because STK-4052's change touched that file too,
    though its `verify` ran only renderer tests, the admin e2e and a renderer script (`-w /app` inside its image names
    no `app/`): up to an hour of other suites at every head. A part borrowed through `verify_with` reads what its own
    issue's change touched, not what the borrowing change did (STK-5844): STK-5119 and STK-5227 were asked ten
    factory checks through `scripts/mandately/factory.py`, each a `verify_with` chain whose only part was STK-4051's
    renderer tests, admin e2e and clip measure, and STK-5208 nine such chains (STK-5208's line: "It should not follow
    `verify_with` chains"); and a shared file one part's change touched but its command does not read is none of
    its: STK-5725's `tests/contract/env_allowlist.json` (and STK-5401's `api/app/config.py`) asked STK-4051's check,
    whose command named `tests` only in the text it echoes, which names no folder (`_ECHO`). The paths `cloud.parts`
    reads (`ruled`) are not narrowed.

    Second, the checks it is not asked for, as the same three with the seconds its parts, those of the checks asked
    before it and that check's would take together (each part's `verify_timeout`, once by command, the larger where
    two parts share one, as core.minter `parts_of` runs them: `_seconds`): past the longest a check's parts may run
    (core.minter MAX_CANDIDATE_TIMEOUT), no box could run them all. The count starts from every part the issue's own
    check will run: its own `verify` and `verify_with` (`mine`) and the `cloud.parts` its own paths reach (below: its
    open change's files, else its `scope:` lines as `touches` reads them, `_reached`, `_ruled`). The limit is counted
    across every check one pass asks, in the order the box rows were opened, oldest first: each check asked adds its
    parts to the issue's, and a later check that would take them past it is not asked (STK-4567: STK-4393 was asked 17 checks
    at once, each fitting alone, whose parts together came to about 54,000 seconds, and its box ran out of time). A
    check whose parts are all there already adds nothing. Counted by name before, three checks of one command took
    10,800 seconds where their one part runs 3,600, so STK-5130, STK-5131 and STK-5132 were each asked three checks,
    then, once those were set and ran as one part, three more a minute later (STK-5136): one pass asks what fits.
    Until STK-5406 the `cloud.parts` were added only inside the loop, at a row that still lacked something and whose
    change hit those paths, so the total hung on which rows were met: STK-5401's first note asked STK-4051's check and
    said STK-4234's would not fit, and once STK-4051 was set and its row skipped, the replay parts went uncounted and
    the second note asked STK-4234's. Nothing is asked of an issue whose change merged (`_merged`), or
    whose own box check passed under what it asks now (`_passed`): the overlap is then the other issue's to cover, and
    a new `verify` would change the key its passed verdict is read by (STK-4096: STK-4028 was asked three times, the
    last after its change merged).

    Only a box row of a change in a repository a box readies counts (core.policy `readies`, connections.yml
    `cloud.repos`), matched against a `scope:` line in that repository: a box check of a change no box readies has no
    verdict to share (STK-4628: STK-4536's check of a mandately change, whose box exited 127 on every try, was asked of
    every mandately request whose scope covered its pages).

    A part connections.yml `cloud.parts` runs by itself on a change that touches the paths its scope covers there
    (core.policy `box_parts`) is one of its own: a check those parts hold is never asked for by hand, read per box row
    from the paths of that row's change the issue reaches, and they count toward its seconds from the start, read from
    all its own paths (STK-4783: a change to the compiler or the api ran no replay check unless its issue named one).

    A check with a part a pot prices (core.spend `box_pot`: its own `verify` or a part its `verify_with` names, as a
    prices.yml `box_checks` row matches its command) is never asked of another issue, nor counted toward its seconds:
    a paid run belongs to the one change whose issue asks it, paid once (STK-4854: a replay record carried through
    `verify_with` would run and draw on the pot again at every head of an unrelated change). New: the control plane
    priced no box check and read only an issue's own `verify` (gate/gatekeeper.py:1065-1069)."""
    from mandately.core import minter, spend        # each reads core.asks, which reads the engine
    key = row.id.removeprefix("board:")
    bound = consent.parse(row.data.get(BRIEF))      # text: its brief's own lines, never its consent (AGENTS.md rule 5)
    if not bound.scope and (row.data.get("route") or {}).get("kind") != "item":
        bound = engine.consent_of_row(row, ledger)  # a request's own block: an item's is its request's copy
    files = _changed(key, policy, ledger)
    if files is None and not bound.scope:
        return [], []
    boxes = reads.memo(ledger, "intake.boxes", lambda: list(ledger.rows(kind="box")))
    meta = row.data.get("metadata") or {}
    own, mine = minter.asks_of(meta), minter.parts_of(key, meta, ledger)
    if _merged(key, policy, ledger) or _passed(key, own, mine, boxes, meta, ledger):
        return [], []

    named = frozenset(row.data.get(NAMED) or ())    # text: the paths its brief names (AGENTS.md rule 5)
    exact = consent.Consent(scope=tuple((r, p) for r, p in bound.scope or ()
                                        if not engine.WILD.search(p) and not p.endswith("/")))  # a line naming one path

    def touches(repo: str, path: str) -> bool:      # a path of another check's change this issue's change reaches
        if policy.boxless(repo, [path]):
            return False                            # no box check reads it (`cloud.unboxed`)
        if files is not None:
            return (repo, path) in files
        return bound.covers(repo, path) and (path in named or exact.covers(repo, path))
    checks, unasked = [], []
    seen: set[str] = set()
    owned = minter.changed_by(ledger)
    reach = files if files is not None else _reached(bound, exact, named)
    took_by = _seconds(minter.parts_of(key, meta, ledger, _ruled(reach, policy)))   # its own check's, from the start
    for box in boxes:
        issue = str(box.data.get("issue") or "")
        if not issue or issue.upper() == key.upper() or issue in seen or box.data.get("personal"):
            continue
        other = ledger.get(f"board:{issue}")
        theirs = (other.data.get("metadata") if other is not None else None) or {}
        asked, parts = minter.asks_of(theirs), minter.parts_of(issue, theirs, ledger)
        if any(spend.box_pot(p.command, policy) for p in parts):
            seen.add(issue)                         # a paid part is its own issue's to run, once: never carried
            continue
        lacks = _uncarried(issue, own, mine, asked, parts) if asked is not None else []
        if not lacks:
            continue
        for ref in box.refs:
            change = ledger.get(ref) if ref.startswith("git:") else None
            repo = str(change.data.get("repo") or "") if change is not None else ""
            if not repo or not policy.readies(repo):    # no box readies it: its check is nobody's to carry
                continue
            hits = [str(p) for p in minter.own_paths(change) if touches(repo, str(p))]
            ruled = policy.box_parts(repo, hits)    # what a change of the issue on those paths runs by itself
            if hits and ruled:
                lacks = _uncarried(issue, own, minter.parts_of(key, meta, ledger, ruled), asked, parts)
                if not lacks:
                    seen.add(issue)
                    break
            hit = next((h for h in hits if asked[1] or any(_reads(p, repo, h, owned) for p in parts)), None)
            if hit:
                seen.add(issue)
                more = _seconds(parts, took_by) if "verify_with" in lacks[0] else {}
                took = sum(more.values()) if more else 0
                if took > minter.MAX_CANDIDATE_TIMEOUT:
                    unasked.append((issue, " and ".join(lacks), hit, took))
                else:
                    took_by = more or took_by
                    checks.append((issue, " and ".join(lacks), hit))
                break
    return checks, unasked


_WORDS = re.compile(r"[\s'\"`;&|()<>{}=,]+")  # what splits a command into the words that may name a folder
_ECHO = re.compile(r"""\becho\s+("[^"]*"|'[^']*')""")  # an echo's quoted text: words a person reads, naming no folder


def _read_by(parts: list, paths: list[str]) -> frozenset[str]:
    """The folders of a change's own `paths` (each path's first segment) that a part of its check names in its command
    (`_covered`): a word of it, split on whitespace, quotes and `;&|()<>{}=,`, less a leading `./`, that is the folder
    or starts with `<folder>/`. A word that starts with `/`, or a URL, names no folder of the repository: `docker run -w
    /app` reads no `app/`; nor does the quoted text an `echo` prints for a person (`_ECHO`): STK-4051's
    `echo "=== STK-4051: STK-3064's renderer tests in the built image ..."` named no `tests/`. Empty when the commands name none of them (a bare `npm test`): then which paths they read is
    unknown. The words are the control plane's (tools/boxminter.py:3943 PATH_WORD, :3945 `named_paths`), which read
    them only to carry a paid check over a head that changed docs alone."""
    words = {w.removeprefix("./") for part in parts for w in _WORDS.split(_ECHO.sub(" ", part.command or ""))
             if w and not w.startswith("/") and "://" not in w}
    return frozenset(f for f in {p.split("/", 1)[0] for p in paths} if f in words or
                     any(w.startswith(f"{f}/") for w in words))


def _reads(part, repo: str, path: str, owned: dict[str, frozenset[tuple[str, str]]]) -> bool:
    """Does `part` of a box check read `path` of `repo`: a path the changes of the issues it is the own part of touched
    (`owned`, core.minter `changed_by`: its name and those it also stands for), in a folder its command names
    (`_read_by`), or in any folder where it names none of theirs?"""
    mine = [p for name in (part.name, *part.also) for r, p in owned.get(name.upper(), ()) if r == repo]
    return path in mine and (not (read := _read_by([part], mine)) or path.split("/", 1)[0] in read)


def _reached(bound: consent.Consent, exact: consent.Consent, named: frozenset[str]) -> frozenset[tuple[str, str]]:
    """The (repository, path) pairs an issue with no open change reaches by its `scope:` lines `bound`, as `_covered`
    reads them: each line naming one path (`exact`), and each path its brief names (`named`) under a line of it."""
    lines = bound.scope or ()
    return frozenset({(r, p) for r, p in exact.scope or ()}
                     | {(r, p) for p in named for r, _ in lines if bound.covers(r, p)})


def _ruled(reach: frozenset[tuple[str, str]], policy: PolicySet) -> tuple[str, ...]:
    """The issues whose own part connections.yml `cloud.parts` runs on a change that touches `reach` (core.policy
    `box_parts`, by repository), each once, less the paths no box check reads (`cloud.unboxed`)."""
    by: dict[str, list[str]] = {}
    for repo, path in sorted(reach):
        if not policy.boxless(repo, [path]):
            by.setdefault(repo, []).append(path)
    return tuple(dict.fromkeys(k for repo, paths in by.items() for k in policy.box_parts(repo, paths)))


def _seconds(parts: list, took: dict[str, int] | None = None) -> dict[str, int]:
    """`took` with the seconds each part of `parts` may run, by its command: a command met again runs once, within the
    larger `verify_timeout`, as core.minter `parts_of` runs it."""
    out = dict(took or {})
    for p in parts:
        out[p.command] = max(out.get(p.command, 0), p.timeout)
    return out


def _changed(key: str, policy: PolicySet, ledger: Ledger) -> frozenset[tuple[str, str]] | None:
    """The files the open changes of issue `key` touch, as (repository, path) (core.minter `own_paths`, as the merge
    check reads them), less those no box check reads (`cloud.unboxed`); None while it has no open change that lists
    its paths, or one whose list may be cut."""
    from mandately.core import minter               # it reads core.asks, which reads the engine
    out, seen = set(), False
    for r in reads.memo(ledger, "intake.open_changes", lambda: _open_changes(ledger)).get(key.upper(), ()):
        if minter.cut(minter.at_row(r)):
            return None
        repo = str(r.data.get("repo") or r.id.removeprefix("git:").split("#", 1)[0])
        seen = True
        out.update((repo, p) for p in minter.own_paths(r) if not policy.boxless(repo, [p]))
    return frozenset(out) if seen else None


def _open_changes(ledger: Ledger) -> dict[str, list[Row]]:
    """The open changes that list their paths (core.minter `own_paths`, those the merge check last read), by the key of
    the issue their title or branch names, in upper case."""
    from mandately.core import minter               # it reads core.asks, which reads the engine
    out: dict[str, list[Row]] = {}
    for r in reads.peek(ledger, "land", open_only=True):
        issue = str(r.data.get("issue") or "").upper()
        if issue and (r.data.get("issue_from") or "title") in NAMES_ISSUE and minter.own_paths(r):
            out.setdefault(issue, []).append(r)
    return out


def _uncarried(issue: str, own: tuple | None, mine: list, asked: tuple, theirs: list) -> list[str]:
    """What an issue that asks the box check `own` with the parts `mine` (core.minter `asks_of`, `parts_of`) lacks of
    the check of `issue` (`asked`, its parts `theirs`), as the metadata to set: `verify_with` naming that issue when a
    part of it is not one of `mine` by name, nor by an equal command, and the pages of its `shots` that its own do not
    frame. A page is no command. Each `shots` is read as its pages (core.boxes `pages`: route, selector and width), so
    a list that holds every asked page in another order, without repeats or at more widths lacks nothing, and the lack
    names only the pages to add. Before, the other's value had to be text inside its own, so STK-5540 (12 pages in one
    list, 2026-12-12) and STK-5734 (2026-12-14) were asked again for pages they held, and their workers pasted the
    other checks' values whole, each page framed twice (STK-5737). With no `shots` of its own, or a value that does
    not parse, it is read as text, as before."""
    names, commands = {p.name for p in mine}, {p.command for p in mine}
    out = [f"`verify_with: {issue}`"] if any(p.name not in names and p.command not in commands for p in theirs) else []
    held = own[1] if own is not None else None
    wanted, framed = pages(asked[1] or ""), pages(held or "")
    if wanted is None or framed is None:            # none of its own, or a value that does not parse: as text
        if asked[1] is not None and (held is None or asked[1] not in held):
            out.append(f"`shots: {asked[1]}`")
    elif missing := [f"{r}{'#' + s if s else ''} @ {w}" for r, s, w in wanted if (r, s, w) not in framed]:
        out.append(f"`shots` with `{'; '.join(missing)}` added to its pages")
    return out


def _merged(key: str, policy: PolicySet, ledger: Ledger) -> bool:
    """Did a change that names the issue merge: a change row (`land`) that names it (core.metrics `change_issues`: its
    title or branch, or a board ref) in the state lifecycle.yml's `change` moves a merged pull request or a push to
    main to? A change reverted since is in another state, and counts no more."""
    from mandately.core import metrics              # it reads core.policy, as this module does
    merged = {policy.change_state("pr.merged"), policy.change_state("push.main")} - {None}
    return key.upper() in reads.kept(ledger, "intake.merged_issues", policy, lambda: frozenset(
        k for r in ledger.rows(kind="land") if r.state in merged for k in metrics.change_issues(r)))


def _passed(key: str, own: tuple | None, mine: list, boxes: list[Row], meta: dict | None = None,
            ledger: Ledger | None = None) -> bool:
    """Did the issue's own box check pass under what it asks now (`own`, core.minter `asks_of`, and its parts `mine`,
    `parts_of`): a box row of it whose verdict (core.minter `_record`) is a pass, at a commit whose key under its
    current `verify`, `shots`, `recheck`, `fixture` and parts is the verdict's key (core.minter `Want.key`)? The
    parts a `cloud.parts` row added for the change's paths are those the verdict names (`ruled`), read with its
    metadata `meta` on `ledger`, less those it left out at its head (`left`, core.minter `apart`)."""
    from mandately.core import minter               # it reads core.asks, which reads the engine
    if own is None:
        return False
    verify, shots, fixture, recheck, timeout = own
    for box in boxes:
        v = box.data.get("verdict")
        if str(box.data.get("issue") or "").upper() != key.upper() or not isinstance(v, dict) or not v.get("passed") \
                or not v.get("sha"):
            continue
        ruled = v.get("ruled") if ledger is not None else None
        left = set(v.get("left") or ())            # the parts the verdict left out at its head (core.minter `apart`)
        named = tuple(p for p in (minter.parts_of(key, meta or {}, ledger, ruled) if ruled else mine)
                      if p.name != key.upper() and p.name not in left)
        if minter.Want("", "", str(v["sha"]), key, verify, shots, recheck, timeout, fixture=fixture,
                       parts=named).key == v.get("key"):
            return True
    return False


def _filing(e: Event, row: Row, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """Record, once per version, what a work issue's filing lacks (`filing`): its set, the parts it lacks, the consent
    kinds and the box checks those parts read, and its description's consent block, as one digest kept on the row
    (`CHECKED`). A version that lacks a part is recorded (`intake.incomplete`, its reason naming every part) and named
    on the issue in one comment (`post`); a later version closes the ask of the one before as moved. A board read is no
    filing (cp/intake.py:1004-1062, :1160-1172, STK-3457)."""
    if e.data.get("action") == "read":
        return
    from mandately.core import checks               # it reads this module
    checks.note(e, ledger)                          # its project's outcome list, which core.checks keeps after this too
    f = filing(row, policy, ledger)
    if f is None:
        _settled(e, row, policy, ledger)
        return
    if f.needs == BEFORE:
        _before(e, row, f, policy, ledger, res)
        return
    version = _version(f, row)
    if (row.data.get(CHECKED) or {}).get("version") == version:
        return
    klass = str((row.data.get("route") or {}).get("klass") or policy.default_class)
    row.data[CHECKED] = {"version": version, "playbook": f.book, "set": f.needs, "parts": list(f.missing),
                         "missing": _lacks(row, klass, policy, ledger), "comment": None}
    ledger.put(row)
    _moved(row, e, ledger)
    if not f.missing:
        return
    ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                             event=f"{e.id}#incomplete:{version}", verdict="record", rule=INCOMPLETE,
                             reason=f"It lacks {lacking(f, klass)}, which the `{f.book}` playbook's template names "
                                    f"(selection.yml `filing`: {f.why})."))
    res.incomplete += 1
    res.due.append((f"{MARK}consent:{e.ref}", e.ref, filing_text(e.ref, f, policy, ledger), CHECKED, version))


def _version(f: Filing, row: Row) -> str:
    """The version of a filing `_filing` records (`CHECKED`): its set, the parts it lacks, the consent kinds and the
    box checks those parts read, and its description's consent block, as one digest; and, for a cause it lacks, since
    when, so a request opened again with its cause still unwritten is told of again."""
    return hashlib.sha256(json.dumps([f.book, f.needs, list(f.missing), list(f.lacks), [list(c) for c in f.checks],
                                      row.consent.get("description") or "", *([list(f.widens)] if f.widens else []),
                                      *([[[w, list(h)] for w, h in f.wide]] if f.wide else []),
                                      *([[list(c) for c in f.unasked]] if f.unasked else []),
                                      *([f.since] if f.since else [])]
                                     ).encode()).hexdigest()[:12]


REREAD = "reread"                   # the `action` of a pass's read of released work's filing (`refiled`)


def refiled(policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Each pass, the filing of each open work issue that is released read again (`_filing`) where it is no longer the
    version its row last recorded (`CHECKED`). Dispatch reads `filing` live on every pass and holds the work while it
    lacks a part (core.dispatch `held_back`), and a part can go missing with no event of the issue: another issue's box
    check opens or changes (its `verify`, `shots`, `verify_timeout`), a `cloud.parts` row, an `after` that lifts. Read
    so, the gap is recorded and told on the pass dispatch starts holding the work for it, at once, as on any pass with
    no event of the issue (`post`), and a gap that closed so leaves no notice standing (`_applies`). AGENTS.md "Keeping
    the engine general and lean" item 9; STK-6067: STK-5539 and STK-6009 were held for another issue's box check with
    no notice until the 100-minute limit, 18 hours on for STK-6009. Ported from the control plane, which read a
    request's consent again on each board update and once `CONSENT_SETTLE` old (cp/intake.py:1004-1022); it had no
    reader for gaps from other issues' checks, so this extends it. Old work (`BEFORE`) is read on its events alone."""
    for row in ledger.rows(kind="request", open_only=True):
        if row.closed is None and released(row, policy, ledger) and (f := filing(row, policy, ledger)) is not None \
                and f.needs != BEFORE and (row.data.get(CHECKED) or {}).get("version") != _version(f, row):
            key = row.id.removeprefix("board:")
            _filing(Event("board", "issue.edited", now, key, INTAKE, {"action": REREAD},
                          id=f"{REREAD}:{key}@{now.isoformat()}"), row, policy, ledger, res)


def _before(e: Event, row: Row, f: Filing, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """A filing from before the table first ran (`BEFORE`, its template naming `consent`): the consent check at filing
    as it was before STK-3605, so old work meets the same check, posts the same comment and keeps the same version on
    its row (STK-3326's `_consent`, the host session's decision 2026-11-15: no regression on old work). Once per
    version of its description's block, read from an event that carries the issue's marks; a request or an item whose
    class needs consent kinds, and not one released with its parent. No ask goes to the person who filed it."""
    route = row.data.get("route") or {}
    klass = str(route.get("klass") or policy.default_class)
    required = policy.consent_of(klass) if "consent" in f.parts else None
    if not required or route.get("kind") not in ("request", "item") or route.get("start") == "parent" or \
            not carries_marks(e):
        return
    block = e.data.get("consent_block")
    missing = consent.missing(block, required)
    version = hashlib.sha256(json.dumps([block or "", missing]).encode()).hexdigest()[:12]
    if (row.data.get(CHECKED) or {}).get("version") == version:
        return
    row.data[CHECKED] = {"version": version, "set": BEFORE, "parts": ["consent"] if missing else [],
                         "missing": missing, "comment": None}
    ledger.put(row)
    if not missing:
        return
    lines = _kinds(missing)
    reason = (f"No `## Consent` block: class {klass} needs {lines}." if block is None else
              f"The `## Consent` block lacks {lines}, which class {klass} needs.")
    ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                             event=f"{e.id}#incomplete:{version}", verdict="record", rule=INCOMPLETE, reason=reason))
    res.incomplete += 1
    res.due.append((f"{MARK}consent:{e.ref}", e.ref,
                    incomplete_text(e.ref, klass, list(required), missing, block is not None,
                                    bool(policy.consent_fix) and route.get("kind") == "request"), CHECKED, version))


def incomplete_text(ref: str, klass: str, required: list[str], missing: list[str], has_block: bool,
                    fix: bool = False) -> str:
    """The comment on old work (`_before`) filed without the consent lines its class needs, as before STK-3605.
    `fix`: it wakes the agent of the role classes.yml `consent_fix` names (`post`), which writes the block, so the
    text says what to write and that nothing starts before it: no release by delegation, and a person's `release` is
    refused (core.engine `filing_gaps`)."""
    if fix:
        lacks = "has no `## Consent` block" if not has_block else f"has a `## Consent` block without {_kinds(missing)}"
        return (f"{ref} {lacks}, and class {klass} work lists {_kinds(required)} there before it starts. Write the "
                "block into its description from its brief, one `kind: bound` line each: every path it will change "
                "(`scope: <repo>:<path>`), the keys it will use (`keys: none` for none), and any spend, go path or "
                "action it needs. It is not released until the block is there, and nobody is asked to paste it.")
    if not has_block:
        return (f"{ref} has no `## Consent` block. Class {klass} work lists its bounds there before it starts: "
                f"{_kinds(required)}. Add the block to the description, one `kind: bound` line for each.")
    return (f"The `## Consent` block on {ref} lacks {_kinds(missing)}. Class {klass} work lists {_kinds(required)} "
            "there. Add the missing lines to the description.")


def _moved(row: Row, e: Event, ledger: Ledger, why: str = "was edited, and the filing is read again") -> None:
    """Close as moved each open ask to the person who filed the issue (`_ask_filer`) about an earlier version of it."""
    for a in ledger.rows(kind="ask", open_only=True):
        if a.closed is None and a.refs[:1] == [row.id] and a.data.get("rule") == FILING_ASK:
            asks.moot(a, f"{row.id.removeprefix('board:')} {why}.", e.at, f"{e.id}#{a.id}", ledger)


def _settled(e: Event, row: Row, policy: PolicySet, ledger: Ledger) -> None:
    """Work released since its last filing check, which `filing` reads no more (`_bound`, STK-4147): what that check
    found lacking holds nothing now, so its row lacks nothing (`CHECKED`, read by cli/inbox and core.issues) and an
    open ask to the person who filed it closes as moved, as the check's next version did before."""
    check = row.data.get(CHECKED)
    if not check or not (check.get("parts") or check.get("missing")) or not _bound(row, policy, ledger):
        return
    row.data[CHECKED] = {**check, "parts": [], "missing": []}
    ledger.put(row)
    _moved(row, e, ledger, "was released, and its filing is no longer read")


def _answered_by_edit(policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Each pass, close as moved each open ask to the person who filed an issue (`_ask_filer`) that no longer asks
    anything true: its issue's last filing check (`CHECKED`) is not the version it asked about, or its filing lacks
    nothing now (`filing`). `_moved` closes it on the edit that records a new version; this reads it again on
    every pass, so an edit that answered it closes it whatever that pass read (AGENTS.md "Keeping the engine general
    and lean" item 9). STK-4090: the edit that narrowed STK-4089's scope answered its ask at 14:41Z, and a person
    closed it at 15:12Z; why that edit closed nothing could not be told, as the host's ledger export ends before it
    (STK-4116). A filing that cannot be read now (`filing` None) leaves its ask as it is."""
    for a in ledger.rows(kind="ask", open_only=True):
        if a.closed is not None or a.data.get("rule") != FILING_ASK or not a.refs:
            continue
        row, key = ledger.get(a.refs[0]), a.refs[0].removeprefix("board:")
        if row is None or row.closed is not None:
            continue                                # core.asks `closed_with_work` closes it
        if (row.data.get(CHECKED) or {}).get("version") != a.id.rsplit(":", 1)[-1]:     # `filing:<key>:<version>`
            why = f"{key} was edited, and the filing is read again."
        else:
            f = filing(row, policy, ledger)
            if f is None or f.missing:
                continue
            why = f"{key} was edited, and its filing lacks nothing now."
        asks.moot(a, why, now, f"{a.id}#answered", ledger)


def lacking(f: Filing, klass: str) -> str:
    """The parts a filing lacks, as one phrase: the consent lines by kind, the box checks by issue."""
    words = []
    for part in f.missing:
        if part == "consent" and (f.lacks or f.widens or f.wide):
            words += [f"the `## Consent` lines {_kinds(list(f.lacks))} that class {klass} needs"] if f.lacks else []
            words += [f"a `scope:` inside its parent's, where {_kinds(list(f.widens))} "
                      f"{'is' if len(f.widens) == 1 else 'are'} outside it (a sub-issue only narrows it)"] \
                if f.widens else []
            words += [f"a `scope:` no wider than its work, where {_kinds([w for w, _ in f.wide])} "
                      f"{'covers' if len(f.wide) == 1 else 'cover'} a path only a person answers for, which its brief "
                      "names none of"] if f.wide else []
        elif part == "check" and f.checks:
            words.append(f"its own box check, as the check of {and_list([c[0] for c in f.checks])} covers its scope")
        else:
            words.append(WORDS[part])
    return and_list(words)


def wide_text(line: str, held: tuple[str, ...], brief: str | None) -> str:
    """Why the `scope:` entry `line` (`wide`) is wider than its work, and how to narrow it: to the brief's own `scope:`
    lines inside it where it has some, else to the folders the work changes."""
    r, _, p = line.partition(":")
    inner = [f"{br}:{bp}" for br, bp in consent.parse(brief).scope or ()
             if consent.inside(consent.Consent(scope=((r, p),)), br, bp)]
    to = f"to {_kinds(inner)}, as its brief names" if inner else "to the folders the work changes"
    return (f"`{line}` covers {and_list([f'`{h}`' for h in held])}, a path only a person answers for (sensitive.yml "
            "`never_deputy`, or the rules' power files). Its brief names no path there, so every ask on it goes to the "
            f"person, never to their deputy. Narrow the line {to}. Where the work does change such a path, name it in "
            "a `scope: <repo>:<path>` line of its brief, outside `## Consent`.")


def filing_text(ref: str, f: Filing, policy: PolicySet, ledger: Ledger, fix: bool = False) -> str:
    """The comment on an issue whose filing lacks a part (`filing`): each part it lacks, with how to add it. `fix`: it
    wakes an agent (classes.yml `consent_fix`'s, or the agent that filed it, `post`), which writes them from the brief,
    so the text says so and that nobody is asked to paste them. A box check its scope covers that it is not asked for
    (`_covered`) is named with why, when the comment names other parts."""
    from mandately.core import checks, minter, repeats      # each reads this module
    row = ledger.get(f"board:{ref}")
    data = row.data if row is not None else {}
    klass = str((data.get("route") or {}).get("klass") or policy.default_class)
    lines = []
    for part in f.missing:
        if part == "project":
            lines.append("Its board project: put it in the project whose work it is.")
        elif part == "playbook":
            books = list(policy.playbooks.playbooks) if policy.playbooks else []
            mark = policy.playbooks.marks.get("playbook", "playbook") if policy.playbooks else "playbook"
            lines.append(f"Its playbook: set its `{mark}` metadata to " + (
                f"one of {or_list([f'`{b}`' for b in books])}." if books else "the playbook it runs."))
        elif part == "class":
            lines.append(f"Its class: set its `impact` metadata to one of {or_list([f'`{c}`' for c in policy.classes])}.")
        elif part == "outcome" and (data.get("route") or {}).get("kind") == "item":
            lines.append("The outcome item it serves: the plan of its request names it on its line (`, serves <n>`), "
                         "or a person says `release` on it.")
        elif part == "outcome":
            project = str(data.get("project") or "")
            listed = checks.outcome_list(project, ledger) or []
            items = "; ".join(f"{n}. {i}" for n, i in enumerate(listed, 1))
            lines.append(f"The outcome item it serves: set its `{_serves_mark(policy)}` metadata to the number of an "
                         f"item of the outcome list of {project} ({items}), or to a standing issue's key.")
        elif part == "consent":
            need = policy.consent_of(klass) or ()
            read = engine.consent_of(ref, policy, ledger)       # as `_lacks` read it: a comment's, a parent's
            has = "it has no `## Consent` block" if read is None or read == consent.Consent() else \
                f"its block lacks {_kinds(list(f.lacks))}" if f.lacks else ""
            if has:
                lines.append(f"Its consent lines: class {klass} work lists {_kinds(list(need))} in its `## Consent` "
                             f"block, one `kind: bound` line each, and {has}.")
            if f.widens:
                lines.append(f"Its `scope:` inside its parent's: {_kinds(list(f.widens))} "
                             f"{'is' if len(f.widens) == 1 else 'are'} outside the scope of the issue above it, and a "
                             "sub-issue only narrows it. Take it out, or widen the parent's consent first.")
            for line, held in f.wide:
                lines.append(f"Its `scope:` no wider than its work: {wide_text(line, held, data.get(BRIEF))}")
        elif part == "check":
            for issue, what, path in f.checks or (("another issue", "`verify_with` naming it", "a path"),):
                named = (", beside any key it names already. Its check then runs that issue's `verify` once, as a "
                         "part, and that issue's `verify_timeout` adds to its check's one limit, up to "
                         f"{minter.MAX_CANDIDATE_TIMEOUT:,} seconds. Never paste its command") \
                    if "verify_with" in what else ""
                lines.append(f"Its own box check: its scope covers `{path}`, which the box check of {issue} "
                             f"covers. Set its metadata {what}{named}.")
        elif part == "cause":
            lines.append(f"Its cause: {repeats.sort_text(policy)}")
    with_asked = "With the checks asked above, its" if f.checks else "Its"     # the limit spans them (STK-4567)
    for issue, what, path, took in f.unasked:
        lines.append(f"Not asked: the box check of {issue} ({what}), though its scope covers `{path}`, which that "
                     f"check covers. {with_asked} parts and that check's would run about {-(-took // 60)} minutes "
                     f"together, past the {minter.MAX_CANDIDATE_TIMEOUT // 60} minutes a check's parts may run.")
    template = f"the `{f.book}` playbook's template" if f.book else "its template"
    head = f"{ref} is filed without what {template} names for it ({f.why}):"
    if fix and f.missing != ("cause",):
        tail = ("Add each from its brief: for the consent lines, every path it will change (`scope: <repo>:<path>`), "
                "the keys it will use (`keys: none` for none), and any spend, go path or action it needs. It waits "
                "until each is there, and nobody is asked to paste them.")
    else:
        tail = "It waits until each is there."
    return head + "\n" + "\n".join(f"- {ln}" for ln in lines) + "\n" + tail


def _fixer(board: Board | None, policy: PolicySet, register: list | None) -> dict[bool, str | None]:
    """The board id of the agent that adds what a filing lacks: under False the one that acts as the role classes.yml
    `consent_fix` names (the register's role, its agent by name on the board), and under True the one that writes a
    repeat request's cause, the role that drafts (core.dispatch `drafter`). None for a role that is not named or has
    no agent there, and neither with no register or a board that cannot wake."""
    from mandately.core import dispatch             # it reads this module
    if not register or not offers(board, "runs"):
        return {}
    drafts = dispatch.drafter(register)             # a failed read of the board leaves the comment, as before
    return {sorts: roles.agent_id(board, register, role) for sorts, role in (
        (False, policy.consent_fix), (True, drafts.name if drafts else None))}


def _agents(board: Board | None):
    """A reader of the board's agents, by id, read once and only when asked: an agent that filed an issue is woken on it
    only where the board can wake one and lists it (a failed read wakes nobody, and the comment is posted)."""
    got: dict = {}

    def agent(creator) -> str | None:
        if not creator or not offers(board, "runs"):
            return None
        if "ids" not in got:
            try:
                got["ids"] = {a.id for a in board.people() if a.type == "agent"}
            except Exception:  # noqa: BLE001 - a failed read wakes nobody: the comment names the parts
                got["ids"] = set()
        return str(creator) if str(creator) in got["ids"] else None
    return agent


def _woken(row: Row, key: str, fixer: dict[bool, str | None], policy: PolicySet, ledger: Ledger, agents) -> str | None:
    """Whom a filing's comment wakes instead (`key` CHECKED), on a request not released yet (`_fixer`): the drafting
    role's agent where its cause is among what it lacks (core.repeats `unsorted`), else the `consent_fix` role's, the
    control plane's one wake of its Conductor per version of the block (cp/intake.py `consent_route`, :539
    `refusal_wake`, STK-2634), now for every part a filing lacks; else the agent that filed it, as people.yml names it
    and the board lists it (`agents`), so the agent that filed it adds them (new, STK-3605: the owner's "an agent
    woken"). None for anything else, which is a comment."""
    if key != CHECKED:
        return None
    who = fixer.get("cause" in ((row.data.get(CHECKED) or {}).get("parts") or ())) or fixer.get(False)
    if who is not None and kind_of(row) == "request" and not released(row, policy, ledger):
        return who
    if (row.data.get(CHECKED) or {}).get("set") == BEFORE:
        return None                             # old work: the comment, as before STK-3605 (`_before`)
    creator = row.data.get("creator")
    return agents(creator) if creator and policy.is_agent(policy.person(str(creator))) else None


def _fixed(ref: str, text: str, key: str, wake: str | None, policy: PolicySet, ledger: Ledger) -> str:
    """A filing's text for the agent a wake reaches (`filing_text` with `fix`), or `text` as it is."""
    row = ledger.get(f"board:{ref}") if key == CHECKED and wake else None
    if row is not None and (row.data.get(CHECKED) or {}).get("set") == BEFORE:
        return text                             # old work keeps its text (`_before`, `incomplete_text`)
    f = filing(row, policy, ledger) if row is not None else None
    return filing_text(ref, f, policy, ledger, fix=True) if f is not None and f.missing else text


def _ask_filer(row: Row, version: str, asker, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Ask the person who filed the issue (its `creator`, someone people.yml names: the owner or a person who holds a
    right), once for each version of its filing that lacks a part, in the one ask shape (core.asks), through the watch's
    poster `asker`: add them, or `hold` it. A later version closes it as moved (`_moved`). New: the control plane
    named a consent filing's gaps on the issue and woke its Conductor (cp/intake.py `consent_route`), and asked no
    person (STK-3605, the owner 2026-11-15: "a person asked once")."""
    who = policy.person(str(row.data.get("creator") or ""))
    check = row.data.get(CHECKED) or {}
    if asker is None or not who or policy.is_agent(who) or check.get("version") != version or not check.get("parts") \
            or check.get("set") == BEFORE \
            or not (who in policy.owner or any(who in (ps or ()) for ps in policy.roles.values())):
        return
    key = row.id.removeprefix("board:")
    raised = Event("board", "intake.filing", now, key, asks.ASKER, id=f"filing:{key}:{version}")
    if ledger.get(asks.row_id(key, raised)) is not None:
        return
    klass = str((row.data.get("route") or {}).get("klass") or policy.default_class)
    f = Filing(str(check.get("set") or ""), "", tuple(check["parts"]), tuple(check.get("missing") or ()))
    move = "add them to the issue"
    ask = asks.Ask(ref=key, needs="decide", who=[who],
                   what=f"{key} is filed without {lacking(f, klass)}. Will you add them?",
                   why=f"You filed it, and its comment says how to add each ({policy.rule('selection.filing')}).",
                   options=[("hold", f"{key} stays as filed and waits, and nobody asks about it again")],
                   recommended=move, move=(move, "the next edit is read, and this ask closes"),
                   if_no_answer=f"{key} waits until they are there.")
    _, why = asks.post(ask, raised, FILING_ASK, now, asker, ledger)
    if why is not None:
        res.uncommented.append(f"{key}: the ask to {who}: {why}")


def stray_text(ref: str, owner: str) -> str:
    """The comment on an issue assigned to the owner that is neither an ask nor a step."""
    return (f"{ref} is assigned to {owner}, and the owner's inbox holds asks only. When this work needs the owner, "
            "file an ask or a step for that one thing, and assign the work to whoever does it.")


def _kinds(kinds: list[str]) -> str:
    return and_list(f"`{k}`" for k in kinds)


def _stray(e: Event, row: Row, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """Record an assignment to the owner of an issue that is neither an ask nor a step, once."""
    who = e.data.get("assignee")
    if not who or e.data.get("assignee_type") != "person" or policy.person(str(who)) not in policy.owner or \
            row.kind != "request" or policy.is_ask({"metadata": e.data.get("metadata", row.data.get("metadata")),
                                                    "title": e.data.get("title", row.data.get("title"))}):
        return
    owner = policy.person(str(who))
    if not ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                                    event=f"{e.id}#stray", verdict="record", rule="inbox.stray",
                                    reason=f"Assigned to {owner}, and it is neither an ask nor a step.")):
        return
    row.data["stray"] = {"at": e.at.isoformat(), "event": e.id, "owner": owner, "comment": None}
    ledger.put(row)
    res.strays += 1
    res.due.append((f"{MARK}stray:{e.ref}", e.ref, stray_text(e.ref, owner), "stray", e.id))


def signin_failed(data: dict) -> bool:
    """Did this run fail on the model's sign-in? The board's reason when it gives one, else the run's error."""
    if data.get("outcome") != "failed":
        return False
    reason = str(data.get("reason") or "")
    return reason.startswith(SIGNIN_REASON) if reason else bool(SIGNIN_ERROR.search(str(data.get("error") or "")))


def signin_text(ref: str, agent: str) -> str:
    """The comment, for the owner, on an issue whose agent run failed on the model's sign-in."""
    return (f"{agent}'s run on {ref} failed: your model account refused Claude Code's sign-in on the daemon's machine. "
            "Until that is fixed, every agent run there fails the same way. To fix it, make the token again as the "
            "install guide's step \"Give the daemon Claude Code\" says, then run `mand ready` on that machine.")


def _signin(e: Event, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """Record, once per issue until a run on it ends well, a run that failed on the model's sign-in; a run that ended
    well clears it, so the next failure is new."""
    ref = e.ref.split("/runs/", 1)[0]
    row = ledger.get(f"board:{ref}")
    if row is None or row.closed is not None:
        return
    if e.data.get("outcome") == "ok":
        if row.data.pop("signin", None) is not None:
            ledger.put(row)
        return
    if not signin_failed(e.data):
        return
    if row.data.get("signin"):                  # failed again: the proof before a run must come after it (core.rerun)
        if e.at > datetime.fromisoformat(row.data["signin"].get("last") or row.data["signin"]["at"]):
            row.data["signin"]["last"] = e.at.isoformat()
            ledger.put(row)
        return
    agent = e.actor.name or e.actor.id
    if not ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                                    event=f"{e.id}#signin", verdict="record", rule="intake.signin",
                                    reason=f"{agent}'s run failed on the model's sign-in.")):
        return
    row.data["signin"] = {"at": e.at.isoformat(), "event": e.id, "agent": agent, "comment": None,
                          "agent_id": e.actor.id if e.actor.type == "agent" else None}     # whom a rerun wakes
    ledger.put(row)
    res.signins += 1
    res.due.append((f"{MARK}signin:{ref}", ref, signin_text(ref, agent), "signin", e.id))


def near_miss_text(ref: str, said: str, unread: str, words: dict[str, str] | None = None) -> str:
    """The reply under a comment whose first word `said` is a command word and which decided nothing: why, quoting
    the text after the word that made it a sentence (`unread`), and the form that works."""
    word = said if said in commands.COMMANDS else (words or {}).get(said, said)
    form = FORMS.get(word, FORM).format(w=said, p=ref.rsplit("-", 1)[0])
    found = " ".join(unread.replace("`", "").split())
    found = found if len(found) <= UNREAD_MAX else found[:UNREAD_MAX - 3].rstrip() + "..."
    if word == "appetite":
        why = f"after `{said}` it found `{found}`, where the number of runs goes" if found else \
            f"`{said}` needs the number of runs after it"
        return (f"This comment decided nothing: {why}. To give the word, put the number after it, with any note after "
                f"a colon: `{form}`.")
    if word == "class" and said == "class":     # `class <name>`: the name, then any note
        why = f"after `{said}` and its class it found `{found}`" if found else f"`{said}` needs the class after it"
        return (f"This comment decided nothing: {why}. To give the word, put the class after it, with any note after "
                f"a colon: `{form}`.")
    what = "issues or changes" if word == "ship" else "issues"
    return (f"This comment decided nothing: Mandately read `{said}` as the start of a sentence, because of `{found}` "
            f"after it. To give the word, put it alone on the first line. To name {what} or add a note: `{form}`.")


def _replied(e: Event, row: Row, policy: PolicySet, ledger: Ledger, register: list[roles.Role]) -> None:
    """Record, once per comment, a person's new comment on open work under a person's wait (core.waits `replied_on`):
    the fact core.reactions' `wait.replied` reads, since a comment's own transition cannot be told from an edit's, the
    comment's id in its data (BASE). It posts nothing. Not for a comment that mentions an agent that fact wakes
    (`_mentions_woken`)."""
    from mandately.core import waits                    # it reads core.checks, which reads this module
    if e.data.get("edited") or e.actor.type != "person" or policy.is_agent(e.actor.id) or \
            _mentions_woken(e, policy, register):
        return
    words = waits.replied_on(row, policy, ledger)
    if words:
        ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                                 event=f"{e.id}#{REPLY}", verdict="record", rule=REPLIED,
                                 reason=f"{policy.person(e.actor.id)} replied on {e.ref}, which waits on {words}.",
                                 data={**({VIA: str(e.data["said_in"])} if e.data.get("said_in") else {}),
                                       BASE: e.id}))


def _mentions_woken(e: Event, policy: PolicySet, register: list[roles.Role]) -> bool:
    """Does the comment `e` mention the agent of a role a `wait.replied` reaction wakes (lifecycle.yml's `reply` row:
    the Conductor)? Its mention woke that agent already, and a reply's wake would wake it a second time: the control
    plane woke nobody "when the reply already mentions that agent" (cp/intake.py:1433-1437 `person_wait_reply`,
    :1528-1529 `waker`). STK-5358: on STK-5263 a person's comment that mentioned the Conductor woke it, and the `reply`
    row woke it again 12 s later, a run that read the comment as the look its wait was for."""
    woken = {str(r.wake).lower() for r in policy.reactions if r.on == "wait.replied" and r.wake}
    said = [Actor(str(m.get("id") or ""), str(m.get("name") or ""), "agent") for m in e.data.get("mentions") or []]
    return any(plans.acts_as(a, g, policy) for g in register if g.name.lower() in woken for a in said)


def _near_miss(e: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """Record, once per comment, a person's new comment that starts with a command word and decided nothing."""
    from mandately.core import control, words      # both read this module, through core.plans
    text = str(e.data.get("text") or "")
    if e.data.get("edited") or e.actor.type != "person" or policy.is_agent(e.actor.id) or \
            t.rule.startswith(("command.", "answer.")):
        return
    missed = commands.near_miss(text, policy.words)
    if missed is None or control.parse(text) is not None or words.ask_reply(e.ref, text, ledger) is not None or \
            any(r.data.get("reply") == e.id for r in asks.asked(e.ref, ledger)):
        return
    said, unread = missed
    if not ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                                    event=f"{e.id}#{NEAR_MISS}", verdict="record", rule=f"intake.{NEAR_MISS}",
                                    reason=f"`{said}` was read as a sentence, so it decided nothing.")):
        return
    row.data.setdefault(NEAR_MISS, {})[e.id] = None
    ledger.put(row)
    res.near_misses += 1
    res.due.append((f"{MARK}{NEAR_MISS}:{e.ref}#{e.id}", e.ref, near_miss_text(e.ref, said, unread, policy.words),
                    NEAR_MISS, e.id))


def _wait_above(e: Event, row: Row, policy: PolicySet, ledger: Ledger) -> None:
    """Refuse, once for the issues it names, a wait or an `after` its marks name on the work itself or above it (core.waits
    `on_itself`): recorded with why, and core.waits reads it as nothing; core.health `stuck` wakes the Conductor on it
    with the same why (STK-5240)."""
    from mandately.core import waits            # it reads this module's readers through core.checks
    if names := waits.on_itself(row, policy, ledger):
        ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                                 event=f"{row.id}#{ABOVE}:{','.join(names)}", verdict="record", rule=f"intake.{ABOVE}",
                                 reason=f"Its wait names {', '.join(names)}: itself or work above it, open while it "
                                        "is, so the wait never ends. Read as nothing."))


def _unmatched(e: Event, row: Row, ledger: Ledger, res: Result) -> None:
    """Record, once per reply, a step's reply word that lacks the text its `expect` names (core.steps `lacks`): the
    step stays open, and its note says what was missing (STK-4126). New: the control plane took a step's reply word
    as done and checked no output."""
    expected, reply = str(e.data.get("expected") or ""), str(e.data.get("reply") or "done")
    if not ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                                    event=f"{e.id}#{UNMATCHED}", verdict="record", rule=f"intake.{UNMATCHED}",
                                    reason=f"`{reply}` came without `{expected}`, so the step stays open.")):
        return
    where = str(e.data.get("on") or e.ref)          # the issue the reply was said on: the step, or its ask issue
    said_on = ledger.get(f"board:{where}") or row
    said_on.data.setdefault(UNMATCHED, {})[e.id] = None
    ledger.put(said_on)
    res.due.append((f"{MARK}{UNMATCHED}:{where}#{e.id}", where, unmatched_text(reply, expected), UNMATCHED, e.id))


def unmatched_text(reply: str, expected: str) -> str:
    """The reply under a step's reply word whose text lacks what the step's `expect` names."""
    return (f"This step stays open: the reply `{reply}` does not show `{expected}`, which the step's output holds when "
            f"it worked. Reply `{reply}` again with the whole output that shows it, or reply `failed` if it did not "
            "work.")


def _release(e: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """Record, once per release, a person's `release` (or a team's word for it) that stood, on each issue it released
    for the first time: the issues it names, else its own or an ask issue's work (core.engine `_for`), never the
    control issue, where a bare `release` is a lever (core.control, the mark the watch's last pass kept), nor work
    released before, by this row's word or an ancestor's (`engine.released_at`), nor for a word given on the stack's
    page, which posts nothing on the board (core.words): its echo carries what it bound instead (core.echo). Each
    issue it released (`released_by`) gets one answer on its issue, mentioning nobody (`release_text`), wherever the
    word stood: refused on its own issue for that block's missing lines, it still answers each other issue it released
    (core.engine `_refused_for`, STK-3326). The control plane answered every release (cp/intake.py:1838, and its
    consent and admission notes)."""
    from mandately.core import words                    # it reads this module, through core.plans
    if t.rule != "command.release" or e.data.get("edited") or e.data.get("said_in") == words.SAID_IN:
        return                                          # a word given on the page posts nothing on the board (UI12)
    cmd = commands.parse(str(e.data.get("text") or ""), policy.words)
    word = cmd.right if cmd is not None and cmd.right in policy.words else "release"
    for r in released_by(e, t, row, policy, ledger):
        key, eid = r.id.removeprefix("board:"), e.id
        if not ledger.record(Transition(r.id, e.at, r.state, INTAKE.id, INTAKE.type, from_state=r.state,
                                        event=f"{e.id}#{RELEASE}", verdict="record", rule=RELEASED,
                                        reason=f"{t.actor}'s `{word}` is answered on {key}.")):
            continue
        r.data.setdefault(RELEASE, {})[eid] = None
        ledger.put(r)
        res.due.append((f"{MARK}{RELEASE}:{key}#{e.id}", key,
                        release_text(key, t.actor, word, e.ref, _admitted(key, e.at, policy, ledger), r.consent),
                        RELEASE, e.id))


def released_by(e: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger) -> list[Row]:
    """The issues a person's `release` (or a team's word for it), the comment `e` recorded as `t` on `row`, released
    for the first time: the issues it names, else its own or an ask issue's work (core.engine `_for`), each as the word
    stood there, never the control issue, where a bare `release` is a lever (core.control, the mark the watch's last
    pass kept), nor an ask issue, a closed issue or work released before, by this row's word or an ancestor's
    (`engine.released_at`). Refused on its own issue for that block's missing lines, it may still have released another
    it names (core.engine `_refused_for`, STK-3326). Read for a word said on the board (`_release`) and for one given
    on the stack's page, whose echo carries what each release bound (core.echo `heard`, STK-4144)."""
    from mandately.core import control                  # it reads this module, through core.plans
    from mandately.core.ledger import copy_for
    if t.rule != "command.release" or e.data.get("edited") or not engine._person(t, policy):
        return []
    cmd = commands.parse(str(e.data.get("text") or ""), policy.words)
    own = not (cmd and cmd.targets) and e.ref != control.at_issue(ledger)   # a named issue's, or the lever
    out = []
    for rid in dict.fromkeys([row.id, *engine._for(e, t, row, policy, ledger)]):
        r = ledger.get(rid)
        eid = e.id if rid == row.id else copy_for(e.id, rid.split(':', 1)[1])[0]
        stood = any(x.event == eid and x.rule == t.rule and x.verdict == "proceed" for x in ledger.transitions(rid))
        if r is None or not stood or not rid.startswith("board:") or r.kind not in ("request", "build") or \
                r.closed is not None or policy.is_ask(r.data) or (rid == row.id and not own) or \
                engine.released_at(rid, None, policy, ledger) != e.at:
            continue
        out.append(r)
    return out


def _class(e: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """A class of work a person's word set (core.engine `_take_class`), on each row it set: to be written on the board's
    metadata after the records (`post`, `_write_class`)."""
    if engine.class_said(e, t, policy) is None:
        return
    for rid in dict.fromkeys([row.id, *engine._for(e, t, row, policy, ledger)]):
        r = ledger.get(rid)
        kept = (r.data.get("class_word") or {}) if r is not None else {}
        if kept.get("event") == e.id:
            res.classes.append((rid.removeprefix("board:"), str(kept["class"]), e.id))


def _write_class(ref: str, klass: str, of: str, board: Board | None, ledger: Ledger, res: Result) -> None:
    """Write the class a person's word set (`of`, its event) on issue `ref`'s board metadata (core.selection
    `CLASS_KEY`, through the board's `set_metadata`), once per word, so the board and the ledger hold one class: the
    control plane's `board_class` (cp/intake.py:776-793, C4b, STK-2758), which wrote the class in force on a board that
    showed another or none, because a class in one place only went unread by what reads the board (STK-2600's
    expedite release). Nothing when a later word set another, the issue closed, or the board shows it already. A write
    the board refused waits as the mark `class:<issue>` and is tried again on the next pass; with writes off, or a
    board that keeps no metadata, nothing is written and nothing waits."""
    mark = f"{CLASS_OWED}{ref}"
    row = ledger.get(f"board:{ref}")
    kept = dict((row.data.get("class_word") or {}) if row is not None else {})
    if row is None or row.closed is not None or kept.get("event") != of or kept.get("written") or \
            kept.get("board") == klass:
        ledger.set_mark(mark, None)
        return
    if not offers(board, "issues"):
        return
    try:
        board.set_metadata(ref, {selection.CLASS_KEY: klass})
    except NotImplementedError:
        return                                  # this board cannot write: nothing is written, and nothing waits
    except Exception as err:  # noqa: BLE001 - a write the board refused waits for the next pass
        ledger.set_mark(mark, json.dumps({"class": klass, "of": of}))
        res.uncommented.append(f"{ref}: its class of work on the board: {err}")
        return
    row.data["class_word"] = {**kept, "written": True, "board": klass}      # the board shows it now: kept once
    ledger.put(row)
    ledger.set_mark(mark, None)


def _refused(e: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """Record, once per word and issue, a person's `release` refused because the issue's filing lacks a part
    (core.engine `filing_gaps`: the word on its own issue, or on each issue it was said for), and answer it there,
    mentioning nobody, naming every part (core.engine `refusal`). The control plane's one "Release refused" note per
    release word (cp/intake.py:983 `consent_refused`), which named the consent lines alone. A word refused for want of
    the right is not this one."""
    from mandately.core.ledger import copy_for
    cmd = commands.parse(str(e.data.get("text") or ""), policy.words)
    if t.rule != "command.release" or cmd is None or e.data.get("edited") or not engine._person(t, policy) or \
            not policy.has_role(policy.person(t.actor), cmd.right):
        return
    for rid in dict.fromkeys([row.id, *engine._for(e, t, row, policy, ledger)]):
        eid = e.id if rid == row.id else copy_for(e.id, rid.split(':', 1)[1])[0]
        said = next((x for x in ledger.transitions(rid) if x.event == eid), None)
        r = ledger.get(rid)
        gaps = engine.filing_gaps(rid, policy, ledger, e.at) if said is not None and said.verdict == "refuse" else []
        if r is None or not gaps or e.id in (r.data.get(REFUSED) or {}):
            continue
        key = rid.removeprefix("board:")
        f = filing(r, policy, ledger)
        why = f"the block lacks {_kinds(list(f.lacks))}" if f is not None and f.needs == BEFORE else \
            engine.lacking(key, gaps, policy, ledger)           # old work: the words of before STK-3605
        if not ledger.record(Transition(rid, e.at, r.state, INTAKE.id, INTAKE.type, from_state=r.state,
                                        event=f"{e.id}#{REFUSED}", verdict="record", rule=REFUSED_RULE,
                                        reason=f"{t.actor}'s `release` was refused: {why}.")):
            continue
        r.data.setdefault(REFUSED, {})[e.id] = None
        ledger.put(r)
        word = cmd.right if cmd.right in policy.words else "release"
        _keep(r, {"by": t.actor, "type": t.actor_type, "at": e.at.isoformat(), "event": eid, "word": word,
                  "consent": _bound_now(r)} if engine.keeps(gaps) else None, ledger)   # one refused for its consent
        #                                                                                drops the word kept before
        res.due.append((f"{MARK}{REFUSED}:{key}#{e.id}", key, engine.refusal(key, gaps, policy, ledger), REFUSED,
                        e.id))


def _bound_now(row: Row) -> str:
    """The digest of the consent blocks a release of `row` would bind now (`digest`), so a kept release (`HELD`) takes
    effect only on the block the person saw when they said it."""
    return digest([b for b in [row.consent.get("description"), *[c.get("text") for c in row.consent.get("comments")
                                                                 or []]] if b])


def _kept(row: Row, at: datetime, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """A person's `release` refused only for filing gaps outside its consent lines (core.engine `keeps`), kept on its
    row (`_keep`), takes effect at `at` once the filing lacks nothing (core.engine `filing_gaps`): recorded as that
    person's `release` with `proceed` (`command.release`, its data naming the word it keeps), and answered on the issue
    as a release is (`release_text`), mentioning nobody. The word is dropped, with nothing recorded, once the work is
    released or closed, a `hold` was said after the word, or its consent blocks are not the ones it was said on
    (`_bound_now`). Read on each event of the issue (`record`) and on each pass (`kept`), never for another row. New
    (STK-4739): the control plane refused the release and woke its Conductor to fix the filing before anyone said it
    again (cp/intake.py:539 `refusal_wake`, :1039); it kept no word."""
    h = row.data.get(HELD)
    if not h or at <= (said := datetime.fromisoformat(h["at"])):
        return
    key = row.id.removeprefix("board:")
    hold = engine.standing([row.id], ledger, policy)
    if row.closed is not None or engine.released(row.id, None, policy, ledger) or \
            (hold is not None and hold.at > said) or h.get("consent") != _bound_now(row):
        _keep(row, None, ledger)
        return
    if engine.filing_gaps(row.id, policy, ledger, at):
        return
    eid = f"{h['event']}#kept"
    _keep(row, None, ledger)
    if not ledger.record(Transition(row.id, at, row.state, h["by"], h["type"], from_state=row.state, event=eid,
                                    verdict="proceed", rule="command.release", data={KEPT: h["event"]},
                                    reason=f"{h['by']}'s `{h['word']}`, said at {said:%H:%M} UTC on {said.day} "
                                           f"{said:%B}, takes effect now: {key}'s filing lacks nothing.")):
        return
    ledger.record(Transition(row.id, at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                             event=f"{eid}#{RELEASE}", verdict="record", rule=RELEASED,
                             reason=f"{h['by']}'s kept `{h['word']}` is answered on {key}."))
    row.data.setdefault(RELEASE, {})[eid] = None
    ledger.put(row)
    res.due.append((f"{MARK}{RELEASE}:{key}#{eid}", key,
                    f"{h['by']}'s `{h['word']}`, said at {said:%H:%M} UTC on {said.day} {said:%B}, takes effect now: "
                    f"{key}'s filing lacks nothing.\n" + release_text(key, h["by"], h["word"], key,
                                                                       _admitted(key, at, policy, ledger), row.consent),
                    RELEASE, eid))


def kept(policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Each pass, each kept release (`HELD`) read again (`_kept`), so a gap a change elsewhere closed (an outcome list,
    another issue's box check) starts the work without an event on its own issue (AGENTS.md "Keeping the engine general
    and lean" item 9). Reads the marks alone, and only their rows."""
    for name in sorted(ledger.marks(f"{HELD}:")):
        row = ledger.get(f"board:{name.removeprefix(f'{HELD}:')}")
        if row is None or not row.data.get(HELD):
            ledger.set_mark(name, None)
        else:
            _kept(row, now, policy, ledger, res)


def _keep(row: Row, word: dict | None, ledger: Ledger) -> None:
    """Keep `word`, a release refused for its filing (`_refused`), on its row as `HELD`, with the mark of that name the
    pass reads (`kept`), or drop both when it is None."""
    if word is None and HELD not in row.data:
        return
    if word is None:
        row.data.pop(HELD)
    else:
        row.data[HELD] = word
    ledger.put(row)
    ledger.set_mark(f"{HELD}:{row.id.removeprefix('board:')}", "1" if word is not None else None)


def _exit_refused(e: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger, res: Result) -> None:
    """A person's word refused by the rows of the phase it would end (playbooks.yml `exit_check`, STK-3605: a `release`,
    `go` or `ship`, core.engine `exit_waits`, or a phase's own word, core.phases `waiting`), from someone who may say
    it: recorded once and said on the issue, mentioning nobody, in the words of its refusal, as a release refused for
    its filing is (`_refused`). Read again here, at the word's own time, so it says what refused it."""
    from mandately.core import phases           # it reads this module
    if t.verdict != "refuse" or e.data.get("edited") or not engine._person(t, policy) or \
            e.id in (row.data.get(REFUSED) or {}):
        return
    who = policy.person(t.actor)
    if t.rule.startswith("command."):
        cmd = commands.parse(str(e.data.get("text") or ""), policy.words)
        if cmd is None or not policy.has_role(who, cmd.right) or engine.filing_gaps(row.id, policy, ledger) or \
                engine.exit_waits(row.id, cmd.word, policy, ledger) is None:
            return
    else:
        got = phases.read_answer(t.rule)
        if got is None or not phases.may_answer(policy, got[0], got[1], row.impact or policy.default_class, who,
                                                True)[0] or phases.waiting(row, got[1], policy, ledger) is None:
            return
    if not ledger.record(Transition(row.id, e.at, row.state, INTAKE.id, INTAKE.type, from_state=row.state,
                                    event=f"{e.id}#{REFUSED}", verdict="record", rule=EXIT_REFUSED_RULE,
                                    reason=f"{t.actor}'s word was refused: {t.reason}")):
        return
    row.data.setdefault(REFUSED, {})[e.id] = None
    ledger.put(row)
    key = row.id.removeprefix("board:")
    res.due.append((f"{MARK}{REFUSED}:{key}#{e.id}", key, t.reason, REFUSED, e.id))


def _admitted(key: str, at: datetime, policy: PolicySet, ledger: Ledger) -> str | None:
    """The class of work the selection's `class` rows read for `key` at `at` (core.selection `class_of`), the class it
    is admitted in, as the release by delegation says it (core.delegation `_release`); None without a selection.yml
    or a class it names."""
    sel = policy.selection
    if not sel or not sel.get("class"):
        return None
    klass = selection.class_of(sel, selection.issue_facts(key, at, policy, ledger, sel.get("params") or {}))[0]
    return klass if klass in selection.CLASSES else None


def release_text(key: str, who: str, word: str, said_on: str, klass: str | None, given: dict) -> str:
    """The answer to a release on issue `key`: who said which word, and where when not there; the class of work it is
    admitted in (`klass`, None without one); and the consent it bound (`bound_text`)."""
    where = f", said on {said_on}" if said_on != key else ""
    head = f"Released {key} on {who}'s `{word}`{where}."
    if klass:
        head += f" It is admitted as {klass} work: it starts in class order, within the WIP."
    return f"{head} `hold` stops it.\n{bound_text(given)}"


def bound_text(given: dict, key: str | None = None) -> str:
    """The consent a release bound, as its answer on the issue says it: the consent the row holds (Row.consent `given`:
    its description's block taken at the release, and the blocks people who may release posted), each bound on a line
    with the blocks' digest, the control plane's `Consent at release (sha256 ...)` (cp/intake.py:1175,
    tools/preapproval.py:227-233), which a replay of the board reads (core.brief `dated`). Every release says it: a
    person's on the board (`release_text`), the release by delegation (core.delegation, the control plane's
    auto-release note, cp/intake.py:944-974) and a word given on the stack's page, in its echo (core.echo), which names
    the issue (`key`), as it may stand on another issue (the control issue)."""
    of = f" of {key}" if key else ""
    blocks = [b for b in [given.get("description"), *[c.get("text") for c in given.get("comments") or []]] if b]
    if not blocks:
        return f"{key or 'It'} had no `## Consent` block at release: your rules alone bound its changes."
    bound = consent.of_row(given)
    lines = [f"scope: {repo}:{path}" for repo, path in bound.scope or ()]
    lines += [] if bound.keys is None else [f"keys: {', '.join(bound.keys) or 'none'}"]
    lines += [f"{kind}: {text}" for kind, text in bound.other]
    return (f"Consent at release{of} (sha256 `{digest(blocks)}`), which binds; later edits to the description do "
            "not:\n" + "\n".join(f"- {line}" for line in lines))


# the line of `bound_text` that names the digest of the consent a release bound, and the issue where it stands
# elsewhere: Mandately's own text, which a replay of the board reads to know a description's block is the one bound
# (core.brief `dated`)
BOUND_LINE = re.compile(r"^Consent at release (?:of (?P<key>[A-Za-z][A-Za-z0-9_]*-[0-9]+) )?"
                        r"\(sha256 `(?P<digest>[0-9a-f]{12})`\)", re.M)


def digest(blocks: list[str]) -> str:
    """The digest of the consent blocks a release bound (`release_text`): the description's, then the comments'."""
    return hashlib.sha256("\n".join(blocks).encode()).hexdigest()[:12]


def _comment(mark: str, ref: str, text: str, row: Row, key: str, of: str, board: Board | None, ledger: Ledger,
             res: Result, wake: str | None = None) -> None:
    """Post `text` on issue `ref`, mentioning nobody, and keep its id under `row.data[key]`; a refused post waits as
    the mark `mark` for the next pass, with what it is about (`of`) for `_applies` to check again. A near miss's reply
    goes under its comment (`of`, its event id) where the board offers `issues` (`reply`), and its id is kept by that
    comment.
    With `wake` (an agent's board id, `_woken`), the text wakes that agent on the issue instead."""
    if board is None:
        return
    reply = key in (NEAR_MISS, UNMATCHED) and offers(board, "issues")
    try:
        comment = board.wake(ref, wake, text) if wake else board.reply(ref, of, text) if reply else \
            board.comment(ref, text)
    except NotImplementedError:
        return                                  # this board cannot write: nothing changes
    except Exception as err:  # noqa: BLE001 - a post the board refused waits for the next pass
        ledger.set_mark(mark, json.dumps({"text": text, "key": key, "of": of}))
        res.uncommented.append(f"{ref}: {err}")
        return
    row.data.setdefault(key, {})[of if key in (NEAR_MISS, RELEASE, REFUSED, UNMATCHED) else "comment"] = comment
    ledger.put(row)
    ledger.set_mark(mark, None)
    res.commented += 1


# --- reads ------------------------------------------------------------------------------------------------------------
def _is_open_stray(row: Row, policy: PolicySet) -> bool:
    stray, who = row.data.get("stray"), row.data.get("assignee")
    return bool(stray) and row.closed is None and who is not None and policy.person(str(who)) == stray["owner"] \
        and row.data.get("assignee_type") == "person" and not policy.is_ask(row.data)


def open_strays(policy: PolicySet, ledger: Ledger, person: str | None = None) -> list[Row]:
    """The open issues still assigned to the owner (or to `person`, one of the owners) that intake recorded as strays,
    oldest assignment first."""
    return sorted([r for r in ledger.rows(kind="request", open_only=True) if _is_open_stray(r, policy)
                   and (person is None or r.data["stray"]["owner"] == person)],
                  key=lambda r: (r.data["stray"]["at"], r.id))


def waiting_release(policy: PolicySet, ledger: Ledger, person: str, now: datetime | None = None) -> list[Row]:
    """The open requests and items whose route waits for a release `person` may give, not released or started yet
    (`released`: an item released with its request needs no word of its own), or waiting for a new release of their own
    since (core.waits `own_release`), oldest first. Work that waits for the
    Reviewer (`review`) is listed too, unless Mandately puts it to the Reviewer (core.delegation): a proposal of its
    own waits on it, the rows make it a candidate at `now` and the `auto_pass` rows let a pass propose (the next pass
    proposes it), or its release ask is open (the person has it as that ask).
    So D and E work the rows never propose (not filed ready, a person assigned, an item whose parent is not released)
    waits here for a person's `release`, never unseen. Where people.yml `ask_to` names `filer`, it is listed only to
    the holder a `release` ask about it goes to (core.asks `for_work`), so the row and the ask agree; every holder may
    still say `release` (STK-5344: STK-5293 was listed to its filer and the owner). A request lifecycle.yml `repeats`
    filed is listed once its cause is written on it, or once the time an agent has for that is up (core.repeats
    `sorting`)."""
    from mandately.core.repeats import sorting          # each reads this module
    from mandately.core.waits import own_release
    now = now or datetime.now(timezone.utc)
    routed = [r for r in ledger.rows(kind="request", open_only=True) if r.closed is None
              and (r.data.get("route") or {}).get("start") in ("release", "review")
              and person in r.data["route"].get("holders", [])
              and (not released(r, policy, ledger) or own_release(r, policy, ledger))
              and not sorting(r, policy, ledger, now)
              # a holder already: listed to the one its ask goes to, where `ask_to` says
              and asks.for_work(policy, "release", r.id.removeprefix("board:"), ledger,
                                r.data["route"]["holders"]) in (None, person)]
    review = [r for r in routed if r.data["route"]["start"] == "review"]
    delegated: set[str] = set()
    if review and selection.delegates(policy):
        delegated = {p.row.id for p in delegation.waiting(ledger)}
        if delegation.proposes(policy):
            delegated |= {c[0].id for c in delegation.candidates(policy, ledger, now)}
    delegated |= {r.id for r in review if any(a.data.get("rule") == selection.ASKED
                                              for a in asks.waiting(r.id.removeprefix("board:"), ledger))}
    return sorted([r for r in routed if r.id not in delegated], key=lambda r: (r.opened, r.id))
