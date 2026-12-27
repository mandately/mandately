# SPDX-License-Identifier: BUSL-1.1
"""The check on every plan change (STK-2761): every item serves the outcome. When it fails it brings a person in with
one ask; a plan that passes asks nothing. The design is the outcome layer's (the operating company's
docs/operating-company-runbook/08_outcome_layer.md, its page pages/playbooks.html "Three checks on every plan change",
and the review 08b).

There were three. `live_path` and `build_waits_on_building` asked a person whether a wait was fine; they went on
2026-12-26 (the owner's word): of the 64 asks they raised since 2026-11-13, each of the 24 answered got `release`, the
wait as it was. A wait ends by itself when what it names happens (core.waits `ended_at`), one that names nothing that
ends it holds nothing and says so once (core.reactions `_wait_answered`), and work that stands still after is the time
limits' (core.timeouts) and the watch's findings' (core.health). What is not read any more: a park whose day went by.

`serves_outcome`. Work is a plan item, or an issue an agent filed. An issue a person filed or released, or moved
   into the started state, is that person's word, so it is an outcome in itself. A release by delegation (the
   Reviewer's agree on the watch's proposal, core.delegation) is read as a person's release here too, by core.engine
   `_release_word`, the reading the agents' tools replay from the board since STK-3219 (STK-3316: STK-3214, filed by
   the session account and released on the Reviewer's agree, was asked about as an agent's own work). An item serves
   when its lineage (itself and the issues above it, engine `lineage`) reaches such a word, or when it is standing
   work (a classes.yml `standing` row, or a playbook with `standing: true`). Its request is the highest issue of its
   lineage that is a person's word and released (`request_of`, the one definition every check reads): a section above
   it that nobody released is not it. When its request's project has an outcome list, a plan item must also name an
   item of the list it serves (`, serves <n>`, core.plans), or a standing issue's key. It asks when
   (a) agent work enters work while it serves nothing: an agent's issue moved into the started state, or a plan item
   that names nothing it serves (dispatch then gives it to no agent until a person says `release` on it, `serves`).
   A plan item that names what it serves is released with its request (`with_request`, core.engine `_released_in`),
   so it needs no `release` of its own, as a sub-issue under released work needs none where classes.yml sets
   `released_with_parent` (STK-3316: STK-3220 waited for a second `release`). So is an item adoption put on the plan
   (core.plans `adopt`), which names nothing it serves: a sub-issue of released work in flight rides its request's
   release (the control plane's D36, cp/steps/dispatch.py:636-637; STK-3230). That rule extends to the items a plan
   names before its request's release (an epic's shape, core.intake `filed_ahead`, STK-3667): each starts with that
   release, and until it its filing reads what it serves from its plan line (`planned_serves`), since no person's word
   need be above it yet; and an issue under a request whose matrix is on it (core.plans `mapped`) that no cell names,
   nor its own filing (the `plan` tool's `cell`, core.plans `cell_of`), while it is open and no person's word: it is
   asked about on the issue itself, and the request stays as planned (core.phases `unnamed`, the fact
   `matrix_cells_full`, STK-4159: an `again` row on `matrix_full` sent STK-3667 back to shape twice and STK-3668 once
   for such a child). New: the control plane had no matrix;
   (b) a plan change leaves an outcome item its plan served unserved and not done (every item of the plan that served
   it cancelled), with no person's word: one ask per plan change, naming every such item. Items cancelled as
   duplicates (the board's `duplicate_of`, which core.engine keeps on the row) while an open issue of the project
   outside the request serves that item (its `serves` mark) moved the work, and ask nothing (`_moved`, STK-493). An outcome item no item of
   this plan served is not asked about here: a one-item plan serves one outcome item, and the others are other
   requests' to serve, read on the Projects page (STK-3214, STK-3211's plan asked about 5 it never meant to serve); (c) the project's list differs from the list as agreed, with no person's word (an
   item the board's list no longer holds is then (c)'s, not (b)'s): one finding for the project, whatever the number of
   its requests that carry the list (`_list_changed`, STK-5765: one edit on the board asked 27 times on 2026-12-14).
   Without an outcome list the request is the one outcome item, and (b) asks when every item of its plan is cancelled.
Where it runs (core.watch): after each event the watch records, for the plan the event changed (core.plans `track`)
or the agent's issue it started, at the event's time; then once per pass for every open request. Each finding is a transition on the issue it is about (the item, or the request for an outcome item), or
for a changed list on its project's row (`project:<project>`, `Finding.row`), with the verdict `ask` and the rule
`checks.<name>@<version>`, recorded once whether or not the board's writes are on, and kept whole on that row while it
is open (`OPEN`). A changed list is asked on one open request that carries it (`Finding.issue`), where a word
answers it: the oldest where nothing else is found or asked, so one word never answers two asks (`_anchor`). Its event id is fixed by the check, the
request, the subject and what was found: the same finding never asks twice, and a changed one asks again. With writes
on, outside the watch week, the watch posts every open finding that has no ask yet before dispatch (`post`): this
pass's, and one an earlier pass recorded with writes off or in the watch week. It goes to the people who hold
`release`, in the one ask shape (core.asks). A finding that no longer holds on a later pass closes its ask as moved.

Outcome lists: the board connection reads its projects once a pass and sends each issue's project's `## Outcomes`
block (core.playbooks `block`) as `outcomes_block`; the latest list of each project is a ledger mark
(`initiative:<project>`, the name it was first kept under), the stage its block names another
(`project:stage:<project>`), and a block still headed `## Initiative` a third (`OLD_MARK`, which `mand ready` names).
The first block read with a stage gives the project its row (`project:<project>`, kind `project`, `projects.started`):
its state is the stage it is at, which only a person's exit word moves after that (core.projects), so `stage` reads
the row. A request keeps its
lists on its row (`data.outcomes`): the list as shaped when it is released (`outcomes.shaped`), the list later plans are
checked against (`agreed`), and the items a person let go (`dropped`). A list that differs is recorded once
(`outcomes.changed`). A person's `release` after the ask about a changed list, said on the request it is asked on, is
the recorded word (`outcomes.agreed` on every open request of the project that carries another list, each naming that
word): the new list becomes the agreed one for them all. After the ask about unserved items, `release` lets the plan
go on and leaves the agreed list as it is; only the ask's own reply, `drop` (`DROP`), takes the unserved
items off it (`outcomes.agreed`), from a person who holds `release`, said on the board (`track` keeps it as
`DROPPED`) or on the stack's page (core.words `ask_reply`, `reply`). A `hold` changes nothing (STK-3316: on STK-3208 a
`release` said to start the work dropped 4 outcome items).
A plan item names an outcome item by its number in the list agreed when the plan is read, kept as the item's words
(`served`), so a later change to the list moves no item. The board does not say who edited a project.

Waits are read from the marks the pack names (playbooks.yml `marks`: `after`, `waits_on`, `parked`, `until`, `ship`,
`host`) alone, as core.intake routes them, never from the first line (STK-3280). The board offers no reason for a cancel, so
a cancel is never asked about.

What the check would ask once writes go on is the preview's (core.adoption `preview`, STK-3285), which replaced the
shadow read `would_ask` that counted only the asks a ledger filled with writes off recorded.

The report reads the same definitions (core.outcomes, STK-2764): `serving` says what an issue serves (an outcome, a
standing row, or neither) and `path_state` where an outcome item stands.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from mandately.core import asks, commands, engine, intake, plans, reads
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition, made_from
from mandately.core.lines import and_list
from mandately.core.playbooks import WAIT_MARKS, BlockError, block, book_of, stage_name
from mandately.core.policy import PolicySet
from mandately.core.roles import Role

SERVES = "serves_outcome"       # the check's name, in its rule (`checks.serves_outcome`) and its event ids
NEEDS = "release"               # an ask goes to the people who hold the right that releases
MARK = "initiative:"            # a ledger mark: a project's outcome list as the board last sent it, JSON (its name
#                                 from before STK-3055, kept so a ledger keeps its lists)
STAGE_MARK = "project:stage:"   # a ledger mark: a project's stage as its block last said
OLD_MARK = "project:old:"       # a ledger mark: a project whose block is still headed `## Initiative`
PROJECT = "project:"            # a project's row: project:<project>, its state the stage it is at
STARTED = "projects.started"    # the transition that opens a project's row at the stage its block names
BLOCK_KEYS = ("outcomes_block", "initiative_block")     # the event's block, as a connection sends it (the older last)
OPEN = "checks"                 # a row's open findings: {event id: {check, subject, request, at, act}}
ISSUE = re.compile(r"\b[A-Z][A-Z0-9]*-[0-9]+\b")      # an issue's key, as a board writes it
CHANGE = re.compile(r"(?<![\w./-])(?:[\w.-]+/)?([\w.-]+#[0-9]+)(?![\w-])")   # a pull request: repo#n, org/repo#n
DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")     # a day alone: never the day inside a time (`TIME`)
TIME = re.compile(r"\b(\d{4}-\d{2}-\d{2})[T ]([01]\d|2[0-3]):([0-5]\d)(?::\d{2}(?:\.\d+)?)?\s?(?:Z|UTC|\+00:?00)(?!\w)",
                  re.I)                 # a time of day in UTC: 2026-12-12T07:24Z, 2026-12-12 07:24 UTC (STK-5555)
_MONTH = (r"(january|february|march|april|may|june|july|august|september|october|november|december"
          r"|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)\.?")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
PROSE_DAY = re.compile(rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MONTH}|{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?)(?!\w|:\d)"
                       r"(?:,?\s+(\d{4})\b)?", re.I)     # a day written in prose: "10 Dec", "December 10, 2026"
MAIN = re.compile(r"\b(?:main|stale branch|conflicts?|land queue|merge queue|rebase)\b", re.I)   # main's state
MATRIX_MARK = "matrix:"         # a ledger mark: a project's inventory and definition of done as its block last said,
#                                 JSON {inventory: [{row, serves, from}], done: [{id, text}], dropped: [{id, why}],
#                                 milestones: [{name, requests, done_when}]} (core.phases, STK-3605; UI25)
DROP = "drop"                   # the reply of the ask about unserved outcome items that takes them off the list
DROPPED = "outcomes.drop"       # a person's `drop` on an issue such an ask is open on, kept by `track` for `answers`


@dataclass(frozen=True)
class Finding:
    check: str                  # SERVES, or a check that is gone, on a finding an older version kept
    request: str                # the request it belongs to
    subject: str                # what it is about: an issue's key, `outcomes` or `the outcome list`
    found: str                  # what was found, one sentence: the evidence; a change to it is a new finding
    what: str                   # the ask's question, one sentence
    move: tuple[str, str] | None
    options: tuple[tuple[str, str], ...]
    recommended: str
    if_no_answer: str
    act: dict = field(default_factory=dict)     # what a person's `release` does: {"agree": [...]} or {"drop": [...]}
    started: bool = False       # an agent's issue that started serving nothing: settled by `serves`, not `evaluate`
    project: str = ""           # a changed list: the project whose row keeps it (`_list_changed`); its id reads the
    #                             new list and the request it is asked on, never the others `found` names

    @property
    def issue(self) -> str:
        """The issue it is posted on: its subject when that is an issue, else its request."""
        return self.subject if ISSUE.fullmatch(self.subject) else self.request

    @property
    def id(self) -> str:
        said = json.dumps([self.project, self.act]) if self.project else self.found
        found = hashlib.sha256(said.encode()).hexdigest()[:12]
        return f"checks:{self.check}:{self.request}:{self.subject}:{found}"

    @property
    def row(self) -> str:
        """The row that keeps it: its project's for a changed list, else its issue's."""
        return f"{PROJECT}{self.project}" if self.project else f"board:{self.issue}"

    def kept(self, at: datetime) -> dict:
        """The finding as its issue's row keeps it while it is open (`OPEN`), whole, so a later pass can post it."""
        return {"check": self.check, "subject": self.subject, "request": self.request, "at": at.isoformat(),
                "act": self.act, "started": self.started, "found": self.found, "what": self.what,
                "move": list(self.move) if self.move else None, "options": [list(o) for o in self.options],
                "recommended": self.recommended, "if_no_answer": self.if_no_answer,
                **({"project": self.project} if self.project else {})}

    @classmethod
    def of(cls, kept: dict) -> "Finding | None":
        """The finding a row keeps (`kept`); None for one kept without its ask's words."""
        return None if "what" not in kept else cls(kept["check"], kept["request"], kept["subject"], kept["found"], kept["what"],
                   tuple(kept["move"]) if kept.get("move") else None, tuple(tuple(o) for o in kept["options"]),
                   kept["recommended"], kept["if_no_answer"], dict(kept.get("act") or {}), bool(kept.get("started")),
                   str(kept.get("project") or ""))

    def ask(self, policy: PolicySet) -> asks.Ask:
        who = [p for p in asks.holders(policy, NEEDS) if not policy.is_agent(p)]
        return asks.Ask(ref=self.issue, needs=NEEDS, who=who, what=self.what,
                        why=f"{self.found} ({policy.rule(f'checks.{self.check}')})", options=list(self.options),
                        recommended=self.recommended, if_no_answer=self.if_no_answer, move=self.move)


# --- reading the board ------------------------------------------------------------------------------------------------
def block_of(event: Event) -> str | None:
    """The project block an event carries (`outcomes_block`, or `initiative_block` from an older connection), "" for a
    project with none; None when the event carries none, or names no project."""
    if not event.data.get("project"):
        return None
    key = next((k for k in BLOCK_KEYS if k in event.data), None)
    return None if key is None else str(event.data.get(key) or "")


def note(event: Event, ledger: Ledger) -> None:
    """Keep the outcome list of the event's project, when the event carries its block: [] when the project has none;
    its stage (`STAGE_MARK`) and whether its heading is the old one (`OLD_MARK`), dropped when it has none; and its row,
    opened at that stage the first time; and its inventory and definition of done, the rows and columns of its matrix
    (`MATRIX_MARK`, STK-3605), with its milestones (UI25). A block with a mistake is left as the last one read."""
    text = block_of(event)
    if text is None:
        return
    try:
        found = block(text) if text.strip() else None
    except BlockError:
        return
    name = str(event.data["project"])
    ledger.set_mark(f"{MARK}{name}", json.dumps(list(found.outcomes) if found else []))
    ledger.set_mark(f"{MATRIX_MARK}{name}", json.dumps({
        "inventory": [{"row": e.name, "serves": e.serves, "from": e.source} for e in (found.inventory if found else ())],
        "done": [{"id": k, "text": v} for k, v in (found.done if found else ())],
        "dropped": [{"id": k, "why": why} for k, why in (found.dropped if found else ())],
        "milestones": [{"name": n, "requests": list(keys), "done_when": w}
                       for n, keys, w in (found.milestones if found else ())]}, sort_keys=True))
    ledger.set_mark(f"{STAGE_MARK}{name}", found.stage if found else None)
    ledger.set_mark(f"{OLD_MARK}{name}", "1" if found and found.old else None)
    if found is not None and ledger.get(f"{PROJECT}{name}") is None:
        ledger.put(Row(id=f"{PROJECT}{name}", kind="project", state=found.stage, opened=event.at, updated=event.at,
                       data={"project": name, "start": found.stage}))
        ledger.record(Transition(f"{PROJECT}{name}", event.at, found.stage, "mandately", "bot",
                                 event=f"{event.id}#project:{name}", verdict="record", rule=STARTED,
                                 reason=f"The watch read the block of {name}: it starts at "
                                        f"{stage_name(found.stage)}."))


def stage(project: str | None, ledger: Ledger) -> str | None:
    """The stage the project is at: its row's, once it has one, while its block is on the board; None for a project
    with no block."""
    if not project or ledger.marks(f"{STAGE_MARK}{project}").get(f"{STAGE_MARK}{project}") is None:
        return None
    row = ledger.get(f"{PROJECT}{project}")
    return row.state if row is not None else ledger.marks(f"{STAGE_MARK}{project}")[f"{STAGE_MARK}{project}"]


def old_heading(ledger: Ledger) -> list[str]:
    """The projects whose block is still headed `## Initiative`, in name order."""
    return sorted(k.removeprefix(OLD_MARK) for k in ledger.marks(OLD_MARK))


def outcome_list(project: str | None, ledger: Ledger) -> list[str] | None:
    """The project's outcome list as the board last sent it; [] when it has none, None when not read."""
    raw = ledger.marks(f"{MARK}{project}").get(f"{MARK}{project}") if project else None
    return None if raw is None else list(json.loads(raw))


def matrix_of(project: str | None, ledger: Ledger) -> dict | None:
    """The project's inventory and its own columns as the board last sent its block (`MATRIX_MARK`): {inventory:
    [{row, serves, from}], done: [{id, text}], dropped: [{id, why}], milestones: [{name, requests, done_when}]}, each
    list empty when the block names none; None when not read since the watch first kept it (STK-3605)."""
    raw = ledger.marks(f"{MATRIX_MARK}{project}").get(f"{MATRIX_MARK}{project}") if project else None
    return None if raw is None else json.loads(raw)


def _md(row: Row) -> dict:
    return row.data.get("metadata") or {}


def _key(row: Row) -> str:
    return row.id.removeprefix("board:")


def _cancelled(row: Row, policy: PolicySet) -> bool:
    return row.closed is not None and row.state != policy.done_state


def filed_by_agent(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None = None) -> bool:
    """Did an agent file the issue? Its creator is one of people.yml's agents or the agent of a role in the register,
    or the filing the ledger holds was an agent's."""
    creator = row.data.get("creator")
    if not creator:
        return False
    who = policy.person(str(creator))
    if policy.is_agent(who) or any(r.agent and r.agent.lower() == who.lower() for r in register or ()):
        return True
    first = next(iter(engine.history(row.id, ledger)), None)
    return first is not None and first.from_state is None and first.actor == who and first.actor_type == "agent"


def _person_word(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None) -> bool:
    """Is the issue a person's word: filed by a person, released by one or by delegation (core.engine `_release_word`),
    or moved into the started state by one?"""
    if row.data.get("creator") and not filed_by_agent(row, policy, ledger, register):
        return True
    return any(engine._release_word(t) or
               t.to_state == policy.start_state and t.from_state != t.to_state and t.actor_type == "person" and
               not policy.is_agent(t.actor)
               for t in engine.history(row.id, ledger))      # a move into it: a comment there (a `hold`) is none


def is_request(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None = None) -> bool:
    """Can the issue be a request: a person's word and released, and not an ask or a step?"""
    return (row.data.get("route") or {}).get("kind") not in ("ask", "step") and "/" not in _key(row) and \
        _person_word(row, policy, ledger, register) and intake.released(row, policy, ledger)


def request_of(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None = None) -> Row | None:
    """The request the issue belongs to: the highest issue of its own lineage (itself and the issues above it, up to
    the first routed a request, `_own`) that is a person's word and released. A section above it that nobody released
    is not it, nor the work above a request under a parent that plans nothing. None when no issue is."""
    return reads.kept(ledger, ("checks.request_of", row.id, _register_key(register)), policy,
                      lambda: reads.mine(ledger, next((r for r in reversed(_own(_lineage(row, ledger, look=True)))
                                                       if is_request(r, policy, ledger, register)), None)))


_REGISTER: tuple = (None, ())


def _register_key(register: list[Role] | None) -> tuple:
    """The register as a memo's key reads it, made once for the register in hand (the pass's), never once a call: a
    pass asked `request_of` about every request and made the key from each role every time (STK-4785)."""
    global _REGISTER
    if _REGISTER[0] is not register:
        _REGISTER = (register, tuple(map(repr, register or ())))
    return _REGISTER[1]


def standing(row: Row, policy: PolicySet) -> bool:
    """Standing work: a classes.yml `standing` row names it, or its playbook is a standing one."""
    d = row.data
    book = policy.playbooks.playbooks.get(book_of(d.get("playbook"), policy.playbooks)) if policy.playbooks else None
    return policy.standing_class(_key(row), d.get("title"), d.get("project"), d.get("creator")) is not None or \
        bool(book and book.standing)


def _lineage(row: Row, ledger: Ledger, look: bool = False) -> list[Row]:
    """`row` and the rows above it, nearest first; with `look`, as the store holds them, never copied, for a reader that
    changes none (core.reads `look`)."""
    get = (lambda rid: reads.look(ledger, rid)) if look else ledger.get
    return [r for rid in engine.lineage(row.id, row.data.get("parent"), ledger) if (r := get(rid))]


def _own(lineage: list[Row]) -> list[Row]:
    """A lineage up to its first issue that is not part of other work (`intake.sub_issue`): a request under a parent
    that plans nothing (host-session work, a closed issue) is its own, and what is above it is the parent's work."""
    for n, r in enumerate(lineage):
        if not intake.sub_issue(r):
            return lineage[:n + 1]
    return lineage


def _plan_item(row: Row, lineage: list[Row]) -> tuple[Row, plans.Item] | None:
    """The plan that lists the issue, and its item there."""
    for req in lineage[1:]:
        item = next((i for i in plans.items(req) if i.key == _key(row)), None)
        if item is not None:
            return req, item
    return None


STANDING = object()              # what a plan item serves when it names a standing issue


def serving(item: plans.Item, outcomes: dict, policy: PolicySet):
    """What a plan item serves: the outcome item's words (its number, read in the list agreed when the plan was
    filed, `resolve`), STANDING for a standing issue's key, or None."""
    if not item.serves:
        return None
    if not item.serves.isdigit():
        return STANDING if policy.standing_key(item.serves.upper()) is not None else None
    said = (outcomes.get("served") or {}).get(item.key)
    if said is not None:
        return said
    n, agreed = int(item.serves), outcomes.get("agreed") or []
    return agreed[n - 1] if 1 <= n <= len(agreed) else None


def _names(item: plans.Item, outcomes: dict, policy: PolicySet) -> bool:
    """Does the plan item serve an outcome item of the agreed list that is not dropped, or a standing issue?"""
    said = serving(item, outcomes, policy)
    return said is STANDING or said in (outcomes.get("agreed") or []) and said not in (outcomes.get("dropped") or [])


def _rides(item: plans.Item, outcomes: dict, policy: PolicySet) -> bool:
    """Is the plan item released with its request? It is when it names what it serves (`_names`), or when adoption put
    it on the plan (core.plans `adopt`): a sub-issue filed under released work in flight needs no release of its own,
    and its `serves` is not guessed (the control plane's D36, cp/steps/dispatch.py:636-637)."""
    return bool(item.adopted) or _names(item, outcomes, policy)


def with_request(row_id: str, parent: str | None, policy: PolicySet, ledger: Ledger) -> str | None:
    """The row of the request whose release releases the issue as an item of its plan (core.engine `_released_in`):
    its parent, when the parent's plan lists it and it serves there an item of the agreed outcome list or a standing
    issue, or adoption put it there (`_rides`), or anything when the parent has no outcome list (the request is then
    the one outcome item).
    None for any other issue: an item that names nothing it serves waits for a `release` of its own (the module doc's (a)).
    `parent` is its parent's key, "" when it has none, None for the one its row keeps."""
    row = ledger.get(row_id)
    if parent is None:
        parent = row.data.get("parent") if row else None
    req = ledger.get(f"board:{parent}") if parent else None
    key = row_id.removeprefix("board:").upper()
    item = next((i for i in plans.items(req) if i.key.upper() == key), None) if req is not None else None
    if item is None:
        return None
    oc = req.data.get("outcomes")
    return req.id if not oc or _rides(item, oc, policy) else None


def planned_serves(row: Row, req: Row, policy: PolicySet, ledger: Ledger) -> bool | None:
    """Does the issue on `row`, filed ahead of the release of `req` as an item of its plan (core.intake `filed_ahead`),
    name on its plan line what it serves, as `with_request` reads it once `req` is released (`_rides`)? Read against the
    list `req` keeps, else the outcome list it is shaped with on its release (`shape`: its project's as the board last
    sent it): anything when the project has none (`req` is then the one outcome item). None while that is not known: the
    plan does not list it yet, or the project's list was never read."""
    oc = req.data.get("outcomes")
    if not oc:
        project = str(req.data.get("project") or "").strip()
        listed = outcome_list(project, ledger) if project else []
        if listed is None:
            return None
        if not listed:
            return True
        oc = {"agreed": listed}
    key = _key(row).upper()
    item = next((i for i in plans.items(req) if i.key.upper() == key), None)
    return None if item is None else _rides(item, oc, policy)


def resolve(req: Row, policy: PolicySet, ledger: Ledger) -> None:
    """Keep what each plan item's number names in the list as it is agreed now (`data.outcomes.served`), once: a later
    change to the list moves no item onto another outcome item."""
    oc = req.data.get("outcomes")
    if not oc:
        return
    served = oc.setdefault("served", {})
    new = {i.key: said for i in plans.items(req) if i.key not in served and i.serves and i.serves.isdigit()
           and isinstance(said := serving(i, oc, policy), str)}
    if new:
        served.update(new)
        ledger.put(req)


SERVES_STANDING, SERVES_OUTCOME = "standing", "outcome"     # what an issue serves (`serving_what`)


def serving_what(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None = None) -> str | None:
    """What the issue serves: SERVES_STANDING when it or an issue above it is standing work, SERVES_OUTCOME
    when its lineage reaches a person's word (a plan item under a request with an outcome list also names an item of
    it, unless a person released the item itself), None when it serves neither."""
    lineage = _lineage(row, ledger)
    if any(standing(r, policy) for r in lineage):
        return SERVES_STANDING
    if _person_word(row, policy, ledger, register):
        return SERVES_OUTCOME
    if not any(_person_word(r, policy, ledger, register) for r in lineage[1:]):
        return None
    planned = _plan_item(row, lineage)
    req = request_of(row, policy, ledger, register)
    outcomes = req.data.get("outcomes") if req else None
    return SERVES_OUTCOME if planned is None or not outcomes or _rides(planned[1], outcomes, policy) else None


def serves(row: Row, policy: PolicySet, ledger: Ledger, register: list[Role] | None = None) -> bool:
    """Does the issue serve the outcome? Standing work does; so does work whose lineage reaches a person's
    word (`serving_what`). Dispatch gives an item that serves nothing to no agent."""
    return serving_what(row, policy, ledger, register) is not None


# --- waits -----------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Wait:
    text: str                   # the words of a `Waits on:` or a park, as written; "" for a wait on issues or a day
    issues: tuple[str, ...]     # the issues it names
    people: tuple[str, ...]     # the people of people.yml it names
    agents: tuple[str, ...]     # the agents and roles it names: people.yml's agents, the register's roles and agents
    days: tuple[str, ...]       # the days it names; its `until` only for a park or a wait with no other event
    main: bool                  # it names main's state
    on: str                     # the `Waits on:` words alone ("" for a park): an outside party is read only there


def _people(text: str, policy: PolicySet) -> tuple[str, ...]:
    words = {w.lower() for w in re.findall(r"[\w.@+-]+", text)}
    named = {*policy.owner, *(p for ps in policy.roles.values() for p in ps), *policy.aliases, *policy.aliases.values()}
    return tuple(sorted(p for p in named if p and not policy.is_agent(p) and
                        (p.lower() in words or p.split("@", 1)[0].lower() in words)))


def _agents(text: str, policy: PolicySet, register: list[Role] | None) -> tuple[str, ...]:
    names = {*policy.agents, *(n for r in register or () for n in (r.name, r.agent) if n)}
    return tuple(sorted(n for n in names if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text, re.I)))


def times_in(text: str) -> list[str]:
    """The times of day in UTC the words name (`TIME`), YYYY-MM-DDTHH:MMZ, the one way a wait records one, in their
    order, each once. A time with no zone is read as no time: STK-5452's wait on a wakeup at 07:24Z could name only its
    day, so it ended at midnight and the time limit fired hours before the wakeup ran (STK-5555)."""
    return list(dict.fromkeys(f"{m[1]}T{m[2]}:{m[3]}Z" for m in TIME.finditer(text)))


def opens_at(text: str) -> str:
    """The time the words open with (`TIME`, YYYY-MM-DDTHH:MMZ), as a wait on a time opens with it; "" else."""
    return (times_in(m.group(0)) or [""])[0] if (m := TIME.match(text.strip())) else ""


def instant(now: datetime) -> str:
    """`now` in UTC to the minute, YYYY-MM-DDTHH:MMZ: the `today` of a reader that has the clock, so a time still to
    come later in the day holds (`to_come`)."""
    return f"{now.astimezone(timezone.utc):%Y-%m-%dT%H:%MZ}"


def to_come(when: str, today: str) -> bool:
    """Is `when` (a day, YYYY-MM-DD, or a time, `opens_at`) still to come at `today`: a day, or an instant (`instant`)?
    A day comes at its start, so it never is on its own day; a time read against a day alone counts as its day."""
    return when[:len(today)] > today


def days_in(text: str, today: str = "") -> list[str]:
    """The days the words name, YYYY-MM-DD, in their order: each ISO day (DAY) and each written in prose (PROSE_DAY,
    "10 Dec", "December 10, 2026"), a prose day with no year in the year that puts it nearest `today` (YYYY-MM-DD or an
    `instant`; the day of the call when ""). A day no calendar has is left out. The words a person or an agent writes name a day in
    prose as often as not: STK-4821's wait of 2026-12-06, "resets 10 Dec 00:00 UTC", read as no day (STK-5060)."""
    ref = date.fromisoformat(today[:10]) if DAY.fullmatch((today or "")[:10]) else datetime.now(timezone.utc).date()
    found = [(m.start(), m.group(0)) for m in DAY.finditer(text)]
    for m in PROSE_DAY.finditer(text):
        day, month = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        n = MONTHS.index(month.lower().rstrip(".")[:3]) + 1
        years = (int(m.group(5)),) if m.group(5) else (ref.year - 1, ref.year, ref.year + 1)
        got = []
        for y in years:
            try:
                got.append(date(y, n, int(day)))
            except ValueError:
                continue
        if got:
            found.append((m.start(), min(got, key=lambda d: abs((d - ref).days)).isoformat()))
    return list(dict.fromkeys(d for _, d in sorted(found)))


def is_parked(row: Row, policy: PolicySet) -> bool:
    """Is the issue parked: the pack's `parked` mark holds words (intake's route reads the same, STK-3280)?"""
    return bool(str(_md(row).get((policy.playbooks.waits if policy.playbooks else WAIT_MARKS)["parked"]) or "").strip())


def after_of(row: Row, policy: PolicySet) -> str:
    """The item's `after`, read from the pack's mark: the one reading of it (`wait_of`, core.reactions' `after.closed`,
    the stack's Inbox)."""
    return str(_md(row).get((policy.playbooks.waits if policy.playbooks else WAIT_MARKS)["after"]) or "")


def dates_of(row: Row, policy: PolicySet) -> list[str]:
    """The dates the item's `after` names (YYYY-MM-DD), in its order: no dependency, since nothing waits on a date (the
    owner, 2026-11-08), but a mistake `mand health` names (core.health `dated_after`)."""
    return list(dict.fromkeys(DAY.findall(after_of(row, policy))))


def wait_of(row: Row, policy: PolicySet, ledger: Ledger, today: str,
            register: list[Role] | None = None) -> Wait | None:
    """What the issue waits on, from the pack's marks (which core.intake's route reads too); None when it waits on
    nothing. An `after` on issues that are all closed, or on days gone by, holds nothing, and neither does a day that
    came, the route's or the start date's, read against `today` on each call (STK-3457). The `until` mark (the board's
    start date) is when the issue may start: it dates a park, or a wait with no other event (a date route, or the
    start date alone), never a wait on an `after` issue or on `waits_on` words, which keep the days their own words
    name, a time's day among them (`TIME`). A `waits_on` on an issue's end holds nothing once that end came (core.waits
    `ended_at`, the one rule that ends a wait): the Inbox, the checks, the cracks and the projects read it so as the
    passes do (STK-6124's release stayed off Needs you for 9 hours after STK-6123 closed, on "closed STK-6123").
    `today` is a day, YYYY-MM-DD, never an instant: its readers read whole days, and `dead` finds a day gone by from
    the day after it (STK-5555)."""
    marks = policy.playbooks.waits if policy.playbooks else WAIT_MARKS
    md = _md(row)
    after = after_of(row, policy)
    after_open = [k.upper() for k in ISSUE.findall(after)
                  if (r := ledger.get(f"board:{k.upper()}")) is None or r.closed is None]
    after_days = [d for d in DAY.findall(after) if d > today]
    on = str(md.get(marks["waits_on"]) or "").strip()
    from mandately.core import waits            # it reads this module: read at the call
    if on and (r := waits.ref(row, policy)) is not None and r.kind != "day" and \
            waits.ended_at(r, row, policy, ledger) is not None:
        on = ""                                 # its end came: core.waits `ended_at`, the one rule (STK-6124)
    parked = str(md.get(marks["parked"]) or "").strip()      # parked: `is_parked`
    until = DAY.findall(str(md.get(marks["until"]) or row.data.get("start_date") or ""))[:1]
    if not (after_open or after_days or on or parked or any(d > today for d in until)):
        return None                             # a start date that came holds nothing
    text = on or parked
    issues = tuple(dict.fromkeys([*after_open, *(k.upper() for k in ISSUE.findall(text))]))
    own = [*after_days, *DAY.findall(text), *(t[:10] for t in times_in(text))]     # the days its own words name
    days = tuple(sorted(set(own) if after_open or on or (after_days and not parked) else {*own, *until}))
    return Wait(text=text, issues=tuple(k for k in issues if k != _key(row)), people=_people(text, policy),
                agents=_agents(text, policy, register), days=days, main=bool(MAIN.search(text)), on=on)


def own(ask: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Is it an ask these checks raised that waits on nobody? One about the plan or the list does: work goes on
    meanwhile (each one's `if_no_answer`), so it is no wait of the issue it is on (`asked`; core.selection `row_wait`,
    STK-3229). Not one on an issue that serves nothing and no agent has yet: dispatch gives it to nobody until a person
    answers (`serves`, core.dispatch), so that one waits on its person."""
    if not str(ask.data.get("rule") or "").startswith("checks."):
        return False
    row = next((r for ref in ask.refs if (r := ledger.get(ref)) is not None), None)
    return row is None or bool(row.data.get("assignee")) or serves(row, policy, ledger)


def asked(policy: PolicySet, ledger: Ledger) -> set[str]:
    """The rows an open ask waits on a person for (not the check's own asks, `own`): such a wait is owned."""
    return {ref for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and not own(r, policy, ledger)
            for ref in r.refs}


def dead(w: Wait, row: Row, ledger: Ledger, today: str, waiting: set[str] = frozenset()) -> str:
    """Why nothing moves the wait, in a few words, as the Projects page says it of an outcome item (core.projects
    `_no_path`); "" while something does: a person of people.yml, an agent or role of the register, an open issue, an
    open pull request (`CHANGE`, which its merge check moves), main's state, or a day still to come, until that day has
    gone by. `waiting`: the rows an open ask already waits on a person for (`asked`). A request lifecycle.yml `repeats`
    holds open for its class's quiet days (core.repeats `held_quiet`) waits on Mandately, whatever its wait says: its
    day is the end of those days, which core.repeats moves on each time the class comes back and closes it on, so it
    never goes by (STK-5425)."""
    from mandately.core import repeats      # it reads core.health, which reads this module: read at the call
    if row.id in waiting or _key(row).upper() in repeats.held_quiet(ledger):
        return ""                               # a person is asked about it already, or Mandately closes it
    if w.days:
        return f"the day it should pass, {_day(max(w.days))}, has gone by" if max(w.days) < today else ""
    if w.people or w.agents or w.main or any((r := ledger.get(f"board:{k}")) is None or r.closed is None
                                             for k in w.issues) \
            or CHANGE.search(w.text) and any(c.id.rsplit("/", 1)[-1].lower() in CHANGE.findall(w.text.lower())
                                             for c in ledger.rows(kind="land", open_only=True)):
        return ""
    return f"it waits on {and_list(w.issues)}, which closed" if w.issues else \
        "it names no owner and no day it should pass"


# --- the check ------------------------------------------------------------------------------------------------------
def _started(row: Row, request: str, agent: str) -> Finding:
    key = _key(row)
    return Finding(SERVES, request, key,
                   f"{agent} filed {key} and it started, and no person filed or released it or an issue above it. "
                   "No standing row names it.",
                   f"{key} started, and it serves no outcome. Is it work you want?",
                   None, (("release", f"{key} is work you asked for, and it goes on"),
                          ("hold", f"{key} stops until someone says otherwise")),
                   "hold", f"{key} goes on as it is. Nobody is asked again about it.", started=True)


def _unplanned(row_key: str, request: str, said) -> Finding:
    found = (f"{row_key} is on the plan for {request}, and the outcome item it serves, \"{said}\", left the list."
             if isinstance(said, str) else
             f"{row_key} is on the plan for {request}, and it serves no item of the outcome list.")
    return Finding(SERVES, request, row_key, found,
                   f"{row_key} is planned, and it serves no outcome item. Is it work you want?",
                   None, (("release", f"{row_key} is work you asked for, and its agent gets it"),
                          ("hold", f"{row_key} stops until someone says otherwise")),
                   "hold", f"no agent gets {row_key}. It waits for your word.")


def _uncelled(req: Row, policy: PolicySet, ledger: Ledger) -> list[Finding]:
    """The check for the issues under a request whose matrix is on it: each that its matrix leaves out (core.phases
    `unnamed`), open, and no person's word, is asked about on itself, never on the request."""
    if not req.data.get("matrix"):
        return []
    from mandately.core import phases           # it reads this module
    under, n = phases.unnamed(req, policy, ledger)
    return [_no_cell(_key(u), _key(req), n) for u in under
            if u.closed is None and intake.kind_of(u) not in ("step", "host", "ask")
            and not _person_word(u, policy, ledger, None)]


def _no_cell(row_key: str, request: str, outcome: int | None) -> Finding:
    move = f"map {row_key} in the matrix of {request}, or give it its cell"
    return Finding(SERVES, request, row_key,
                   f"{row_key} is under {request}, and no cell of its matrix for outcome {outcome} names it, nor does "
                   "its filing.",
                   f"{row_key} is in no cell of the matrix of {request}. Is it work you want?",
                   (move, "this ask closes"),
                   (("release", f"{row_key} is work you asked for, and nobody is asked again about it"),
                    ("hold", f"{row_key} stops until someone says otherwise")),
                   move, f"{row_key} goes on as it is, and {request} stays as planned.")


def _dropped(request: str, items: list[str]) -> Finding:
    n = len(items)
    return Finding(SERVES, request, "outcomes",
                   f"No item of the plan for {request} serves "
                   f"{'this outcome item' if n == 1 else f'these {n} outcome items'}: {'; '.join(items)}.",
                   f"The plan for {request} leaves {n} outcome item{'s' * (n != 1)} unserved. Only you change the "
                   "list.",
                   ("plan an item that serves each one", "the next plan change is checked again"),
                   (("release", "the plan goes on, and the outcome list stays as agreed"),
                    (DROP, f"{'it leaves' if n == 1 else 'they leave'} the outcome list, and later plans are "
                           f"checked without {'it' if n == 1 else 'them'}"),
                    ("hold", f"work on {request} stops until someone says otherwise")),
                   "plan an item that serves each one",
                   "the list stays as agreed, and each plan change is checked against it.",
                   act={"drop": items})


def _list_changed(project: str, carry: list[Row], now: list[str], anchor: str) -> Finding:
    """One finding for a project whose list differs from the list its open requests agreed (`carry`, oldest first),
    kept on the project's row and asked on one of them (`anchor`, `_anchor`): the change, read against the list most of
    them agreed, and every request that carries it. Before STK-5765 each request asked on its own: one edit of a project on the
    board on 2026-12-14 put 27 asks in the owner's Inbox. New: the control plane had no outcome list."""
    lists = [list((r.data.get("outcomes") or {}).get("agreed") or []) for r in carry]
    agreed = max(lists, key=lists.count)        # the first of the most agreed, on a tie
    gone, new = [i for i in agreed if i not in now], [i for i in now if i not in agreed]
    parts = ["the list was removed"] if not now else ([f"removed: {'; '.join(gone)}"] if gone else []) + \
        ([f"added: {'; '.join(new)}"] if new else []) or ["the same items, in another order"]
    keys = [_key(r) for r in carry]
    n = len(keys)
    return Finding(SERVES, anchor, "the outcome list",
                   f"The outcome list of {project} changed with no person's word: {', '.join(parts)}. "
                   f"{n} open request{'s' * (n != 1)} carr{'ies' if n == 1 else 'y'} the list as agreed before: "
                   f"{and_list(keys)}.",
                   f"The outcome list of {project} changed. Only you change the list. Is the new one yours?",
                   ("put the list back as it was", "this ask closes"),
                   (("release", f"the new list is the one later plans for "
                                f"{anchor if n == 1 else f'all {n} requests'} are checked against"),),
                   "release", "plans are checked against the list as it was agreed, and nobody is asked again "
                              "about this change.",
                   act={"agree": now}, project=project)


def _anchor(project: str, carry: list[Row], now: list[str], out: list[Finding], ledger: Ledger) -> str | None:
    """The request a changed list is asked on, of those that carry it (`carry`, oldest first): the one it was asked on
    already, while it carries the list, so the same finding never asks twice; else the oldest where the check finds
    nothing else and no other ask is open, so a person's word there
    answers the list alone; else none yet, and the list is asked once one is clear. On the oldest whatever it held, a
    `release` meant for its wait agreed the list for every request (STK-5765)."""
    project_row = ledger.get(f"{PROJECT}{project}")
    rows = [project_row] if project_row is not None else carry          # where `record` keeps it
    ids = {Finding(SERVES, _key(r), "the outcome list", "", "", None, (), "", "", {"agree": now},
                   project=project).id: _key(r) for r in carry}
    if (at := next((ids[t.event] for r in rows for t in ledger.transitions(r.id) if t.event in ids), None)):
        return at
    lists = {fid for r in rows for fid, k in (r.data.get(OPEN) or {}).items() if k.get("project") == project}
    busy = {f.issue for f in out} | {ref.removeprefix("board:") for r in ledger.rows(kind="ask", open_only=True)
                                     if r.closed is None and not r.data.get("timeout") and not r.data.get("asked_by")
                                     and r.id.partition("/asks/")[2] not in lists for ref in r.refs}
    return next((_key(r) for r in carry if _key(r) not in busy), None)


def _tree(rows: list[Row], requests) -> tuple[dict[str, list[Row]], dict[str, str]]:
    """(each issue's open and closed children that are part of its work by its key, each issue's request: the highest
    issue of its own lineage (`_own`) that `requests(row)` holds a request for, `request_of`; the top of its own
    lineage when none is, a label only). A request under a parent is not the parent's child: it counts as its own."""
    by = {_key(r): r for r in rows}
    children: dict[str, list[Row]] = {}
    for r in rows:
        if intake.sub_issue(r) and not asks.is_issue(r):     # an ask's own issue is no build and no work of its parent
            children.setdefault(str(r.data["parent"]).upper(), []).append(r)
    top: dict[str, str] = {}
    for k, r in by.items():
        seen, cur = [k], r
        while intake.sub_issue(cur) and str(cur.data["parent"]).upper() in by and len(seen) <= 10:
            nxt = str(cur.data["parent"]).upper()
            if nxt in seen:
                break
            seen.append(nxt)
            cur = by[nxt]
        top[k] = next((s for s in reversed(seen) if requests(by[s])), seen[-1])
    return children, top


def evaluate(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None = None,
             only: str | None = None) -> list[Finding]:
    """What the check finds at `now` (the module doc's b and c, and a plan item that serves nothing), for every open
    request, or only for the request `only` and the issues under it."""
    rows = [r for r in reads.peek(ledger, "request") if "/" not in _key(r)]
    known: dict[str, bool] = {}

    def requests(r: Row) -> bool:
        if r.id not in known:
            known[r.id] = is_request(r, policy, ledger, register)
        return known[r.id]
    children, top = _tree(rows, requests)
    if only is not None:
        rows = [r for r in rows if top.get(_key(r)) == only]
    out: list[Finding] = []
    carry: dict[str, list[Row]] = {}
    for req in rows:
        if req.closed is not None or top[_key(req)] != _key(req) or not requests(req) or standing(req, policy):
            continue                            # an outcome is a request, its own; standing work has no end
        out += _outcomes(req, policy, ledger, children)
        oc, project = req.data.get("outcomes"), str(req.data.get("project") or "")
        listed = outcome_list(project, ledger) if oc else None
        if listed is not None and listed != oc.get("agreed"):
            carry.setdefault(project, []).append(req)
    if only is None:                            # a list is the project's: read over every request, once a pass
        for project, reqs in sorted(carry.items()):
            reqs, listed = sorted(reqs, key=lambda r: (r.opened, _key(r))), outcome_list(project, ledger) or []
            if (at := _anchor(project, reqs, listed, out, ledger)) is not None:
                out.append(_list_changed(project, reqs, listed, at))
    return out


def _outcomes(req: Row, policy: PolicySet, ledger: Ledger, children: dict[str, list[Row]]) -> list[Finding]:
    """What the check finds on one request's outcome items."""
    key, out = _key(req), _uncelled(req, policy, ledger)
    oc = req.data.get("outcomes")
    plan = plans.items(req)
    rows = {i.key: ledger.get(f"board:{i.key}") for i in plan}
    if oc:
        now = outcome_list(req.data.get("project"), ledger)     # a list that differs is its project's (`_found`)
        for i in plan:
            r = rows[i.key]
            if not _rides(i, oc, policy) and not (r and (r.closed is not None or
                                                         _person_word(r, policy, ledger, None))):
                out.append(_unplanned(i.key, key, serving(i, oc, policy)))
        agreed, dropped = list(oc.get("agreed") or []), list(oc.get("dropped") or [])
        paths = {o: [rows[i.key] for i in plan if serving(i, oc, policy) == o] for o in agreed if o not in dropped}
        # (b) asks only about what this plan served: an outcome item one of its items served, now with every item that
        # served it cancelled. An item no item of this plan ever served is not this plan's to keep: the project's
        # coverage is the Projects page's (core.outcomes, `path_state`), where other requests' items serve it.
        unserved = [o for o, rs in paths.items() if rs and not any(r is None or not _cancelled(r, policy) for r in rs)
                    and (now is None or now == oc.get("agreed") or o in now)   # one the board's list left is (c)'s
                    and not _moved(rs, o, req, oc, policy, ledger)]
        if plan and unserved:
            out.append(_dropped(key, unserved))
        return out
    if plan and all(r is not None and _cancelled(r, policy) for r in rows.values()) and \
            not any(c.closed is None for c in children.get(key, ())):
        out.append(Finding(SERVES, key, "outcomes",
                           f"Every item of the plan for {key} is cancelled, and {key} is open.",
                           f"The plan for {key} serves nothing now. Should {key} close?",
                           ("plan the items it needs", "the next plan change is checked again"),
                           (("release", f"{key} stays open as it is, and nobody is asked again about this plan"),
                            ("hold", f"work on {key} stops until someone says otherwise")),
                           "plan the items it needs", f"{key} stays open as it is."))
    return out


def _moved(rs: list[Row], outcome: str, req: Row, oc: dict, policy: PolicySet, ledger: Ledger) -> bool:
    """Did the work for `outcome` move rather than stop: each item of the plan that served it was cancelled as a
    duplicate (the board's `duplicate_of`, kept on its row), and an open issue of the request's project, neither the
    request nor an issue right under it, serves `outcome` by its `serves` mark (playbooks.yml `marks`), read in the
    project's list as the board last sent it? New: the control plane had no outcome check. STK-493's three items were
    cancelled as duplicates of the epic STK-4524, which serves the same outcome item, and the ask on them had a person
    say `release` again (2026-12-01)."""
    if not all(r.data.get("duplicate_of") for r in rs):
        return False
    project, key = str(req.data.get("project") or "").strip(), _key(req).upper()
    listed = outcome_list(project, ledger) or list(oc.get("agreed") or [])
    mark = policy.playbooks.marks.get("serves", "serves") if policy.playbooks else "serves"
    for kind in ("request", "build"):
        for r in ledger.rows(kind=kind):
            n = str(_md(r).get(mark) or "").strip()
            if r.closed is None and n.isdigit() and 1 <= int(n) <= len(listed) and listed[int(n) - 1] == outcome \
                    and str(r.data.get("project") or "").strip() == project and r.id != req.id \
                    and str(r.data.get("parent") or "").upper() != key:
                return True
    return False


DONE, IN_WORK, WAITING = "true", "in work", "waiting"     # where an outcome item stands (`path_state`)


def path_state(served: list[Row], policy: PolicySet, ledger: Ledger, today: str,
               register: list[Role] | None) -> tuple[str, list[tuple[Row, Wait]]]:
    """Where one outcome item, served by `served`, stands, as the report and the Projects page read it (core.outcomes):
    DONE when no item serving it is open, IN_WORK when an open one waits on nothing, else WAITING with each open
    item's wait."""
    waits = [(r, wait_of(r, policy, ledger, today, register)) for r in served if r.closed is None]
    return (DONE, []) if not waits else (IN_WORK, []) if any(w is None for _, w in waits) else (WAITING, waits)


# --- on the ledger -------------------------------------------------------------------------------------------------------
def record(f: Finding, at: datetime, policy: PolicySet, ledger: Ledger) -> bool:
    """Record the finding on its row (`Finding.row`: a changed list's project, else its issue), once: False when the
    ledger has it already, or not the row. A project with no row (its block never read whole) keeps it on the issue."""
    rid = f.row if ledger.get(f.row) is not None else f"board:{f.issue}"
    row = ledger.get(rid)
    if row is None or any(t.event == f.id for t in ledger.transitions(rid)):
        return False
    row.data.setdefault(OPEN, {})[f.id] = f.kept(at)
    ledger.put(row)
    ledger.record(Transition(rid, at, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state, event=f.id,
                             verdict="ask", rule=policy.rule(f"checks.{f.check}"), reason=f.found,
                             data={"check": f.check, "request": f.request, "subject": f.subject}))
    return True


def _holding(ledger: Ledger, open_only: bool = False) -> list[Row]:
    """The rows that keep open findings (`OPEN`), as the store holds them: requests and the issues under them, and
    projects, whose row keeps a changed list (`_list_changed`)."""
    return [r for kind in ("request", "project") for r in reads.peek(ledger, kind, open_only=open_only)
            if r.data.get(OPEN)]


def _on(kept: dict) -> str:
    """The issue a kept finding is asked on (`Finding.issue`)."""
    subject = str(kept.get("subject") or "")
    return subject if ISSUE.fullmatch(subject) else str(kept["request"])


def shape(req: Row, at: datetime, policy: PolicySet, ledger: Ledger, register: list[Role] | None = None) -> None:
    """Keep the outcome list a request was shaped with, once it is released and its project has one. Only a request,
    its own (`request_of`), is shaped."""
    if req.data.get("outcomes"):
        return
    project = req.data.get("project")
    now = outcome_list(project, ledger)
    if not now:
        return
    own = request_of(req, policy, ledger, register)
    if own is None or own.id != req.id:
        return
    req.data["outcomes"] = {"project": project, "shaped": now, "agreed": now, "dropped": []}
    ledger.put(req)
    ledger.record(Transition(req.id, at, req.state, asks.ASKER.id, asks.ASKER.type, from_state=req.state,
                             event=f"outcomes:{_key(req)}:shaped", verdict="record", rule="outcomes.shaped",
                             reason=f"Shaped with the outcome list of {project}: {_numbered(now)}."))


def changed(req: Row, at: datetime, ledger: Ledger) -> None:
    """Record once that the project's list differs from the agreed one."""
    oc = req.data.get("outcomes")
    now = outcome_list(req.data.get("project"), ledger) if oc else None
    if now is None or now == oc.get("agreed"):
        return
    digest = hashlib.sha256(json.dumps(now).encode()).hexdigest()[:12]
    ledger.record(Transition(req.id, at, req.state, asks.ASKER.id, asks.ASKER.type, from_state=req.state,
                             event=f"outcomes:{_key(req)}:changed:{digest}", verdict="record", rule="outcomes.changed",
                             reason=f"The outcome list of {req.data.get('project')} reads {_numbered(now) or 'nothing'}. The "
                                    "board did not record who changed it."))


def answers(row: Row, policy: PolicySet, ledger: Ledger) -> None:
    """Act on the first word a person gave on the issue each of the row's open findings is asked on, since it: on a
    changed list, `release` agrees the new list (`outcomes.agreed`) on every open request of the project that carries
    another (`_carriers`), one word for them all; on unserved items, `release` lets the plan go on with the list as
    agreed (a `go` is no word a release ask takes, core.asks `takes_go`), and `drop` (`DROPPED`) lets those items go
    (`outcomes.agreed`, and its ask closes with it); `hold` changes nothing. Each closes the finding. The agreement
    names the word it acted on in its data (`word`), so whose it was reads as that word's person (core.outcomes
    `_whose_word`)."""
    open_ = row.data.get(OPEN) or {}
    for fid, f in list(open_.items()):
        if not f.get("act"):
            continue
        since, issue = datetime.fromisoformat(f["at"]), _on(f)
        said = [w for w in (asks.reply(issue, NEEDS, since, policy, ledger),     # the first `drop` since, as `track`
                            next((t for t in ledger.transitions(row.id, since=since) if t.rule == DROPPED), None)
                            if "drop" in f["act"] else None) if w is not None]      # kept it (`DROPPED`)
        if not said:
            continue
        by = min(said, key=lambda t: t.at)
        del open_[fid]
        word = by.rule.split(".", 1)[1]
        if word == "hold" or ("drop" in f["act"]) != (word == DROP):
            reqs = []                   # a `release` on unserved items: the plan goes on, and the list stays
        elif f.get("project"):
            reqs = _carriers(str(f["project"]), list(f["act"]["agree"]), ledger)
        else:
            req = row if _key(row) == f["request"] else ledger.get(f"board:{f['request']}")
            reqs = [req] if req is not None and req.data.get("outcomes") else []
        eid, data = made_from(by, f"#outcomes:{fid}", word=by.event)
        for req in reqs:
            oc = req.data["outcomes"]
            if "agree" in f["act"]:
                oc["agreed"] = list(f["act"]["agree"])
                oc["project"] = req.data.get("project") or oc.get("project")     # the list of the project it is in now
                oc["dropped"] = [d for d in oc.get("dropped") or [] if d in oc["agreed"]]
                said = f"The outcome list is now {_numbered(oc['agreed']) or 'empty'}."
            else:
                oc["dropped"] = list(dict.fromkeys([*(oc.get("dropped") or []), *f["act"]["drop"]]))
                said = f"These leave the outcome list: {'; '.join(f['act']['drop'])}."
            if req is not row:
                ledger.put(req)
            ledger.record(Transition(req.id, by.at, req.state, asks.ASKER.id, asks.ASKER.type, from_state=req.state,
                                     event=eid, verdict="record", rule="outcomes.agreed",
                                     reason=f"{by.actor} said `{word}`. {said}", data=data))
        ledger.put(row)
        ask = ledger.get(asks.row_id(issue, Event("board", "checks", by.at, issue, asks.ASKER, id=fid)))
        if reqs and word == DROP and ask is not None and ask.closed is None:
            asks.answered(ask, by, ledger)      # a command's ask the watch closes (core.watch `_close`); this one here


def _carriers(project: str, agree: list[str], ledger: Ledger) -> list[Row]:
    """The open requests of `project` that carry an agreed list other than `agree`, each its own copy to change."""
    return [reads.mine(ledger, r) for r in reads.peek(ledger, "request", open_only=True)
            if r.closed is None and r.data.get("project") == project and r.data.get("outcomes")
            and r.data["outcomes"].get("agreed") != agree]


def reply(ask: Row, text: str, ledger: Ledger) -> str | None:
    """The reply `drop` a comment `text` gives the ask `ask` (posted, or still to post) about unserved outcome items
    (`_dropped`): the word alone on its first line, with a note after a colon or a spaced hyphen (core.commands
    `answer`), while the finding it asks about is open. None for anything else. The stack's word path takes the same
    (core.words `ask_reply`), and so a phase that ends on `drop` is not ended by it (core.engine `_answer`)."""
    issue = ledger.get(ask.refs[0]) if ask.closed is None and ask.refs else None
    kept = (issue.data.get(OPEN) or {}).get(ask.data.get("event")) if issue is not None else None
    return DROP if kept and "drop" in (kept.get("act") or {}) and commands.answer(text, (DROP,)) else None


def _heard(event: Event, row: Row, policy: PolicySet, ledger: Ledger) -> None:
    """Keep a person's `drop` said on the issue while a finding about unserved outcome items is open there (`DROPPED`,
    by the speaker, at the comment's time), for `answers` to act on: from a person who holds `release`, in a comment not
    edited, its first line the word alone (core.commands `answer`). Said on the ask's own sub-issue, it is kept on the
    work the ask is about (core.asks `works_of`): before, it was kept on the ask's issue, where no finding is open, and
    did nothing (STK-4116's check of the replies each ask offers found it)."""
    if event.kind != "issue.comment" or event.data.get("edited") or event.actor.type != "person":
        return
    who = policy.person(event.actor.id)
    if policy.is_agent(who) or not policy.has_role(who, NEEDS) or not commands.answer(
            str(event.data.get("text") or ""), (DROP,)):
        return
    for row in [row, *asks.works_of(event.ref, ledger)]:      # on the ask's own issue, for the work it is about
        if any("drop" in (f.get("act") or {}) and datetime.fromisoformat(f["at"]) <= event.at
               for f in (row.data.get(OPEN) or {}).values()):
            ledger.record(Transition(row.id, event.at, row.state, who, "person", from_state=row.state,
                                     event=f"{event.id}#{DROP}", verdict="record", rule=DROPPED,
                                     reason=f"{who} said `{DROP}`."))


def settle(found: list[Finding], policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None = None,
           only: str | None = None) -> None:
    """Close each open finding that no longer holds at `now`, and its ask as moved: one `evaluate` made over the same
    rows did not find it again, or, for an agent's started issue, it serves now or closed."""
    ids = {f.id for f in found}
    for row in [reads.mine(ledger, r) for r in _holding(ledger)]:
        open_ = row.data.get(OPEN) or {}
        gone = {}
        for fid, f in open_.items():
            if only is not None and f["request"] != only:
                continue
            holds = (row.closed is None and not serves(row, policy, ledger, register)) if f.get("started") \
                else fid in ids
            if not holds:
                gone[fid] = f
        if not gone:
            continue
        for fid, f in gone.items():
            del open_[fid]
            issue = _on(f)
            ask = ledger.get(asks.row_id(issue, Event("board", "checks", now, issue, asks.ASKER, id=fid)))
            if ask is None or ask.closed is not None or asks.reply(
                    issue, NEEDS, datetime.fromisoformat(ask.data["waiting_since"]), policy, ledger) is not None:
                continue                        # closed, or a person's word answered it: the watch closes it so
            asks.moot(ask, "What it asked about changed.", now, f"{fid}#settled", ledger)
        ledger.put(row)


def track(event: Event, t: Transition | None, planned: Row | None, policy: PolicySet, ledger: Ledger,
          register: list[Role]) -> list[Finding]:
    """After the watch recorded `event` (its transition `t`): keep the project's list and a person's `drop` (`_heard`),
    shape the request when it was released, then run the checks on the plan the event changed (`planned`, core.plans
    `track`) or the agent's issue it started, at the event's time. The new findings, each recorded once."""
    if t is None or event.source != "board":
        return []
    note(event, ledger)
    row = ledger.get(f"board:{event.ref}")
    if row is None:
        return []
    _heard(event, row, policy, ledger)
    req = request_of(row, policy, ledger, register)
    if req is not None:
        shape(req, event.at, policy, ledger, register)
    req = req or _own(_lineage(row, ledger))[-1]
    found: list[Finding] = []
    if planned is not None:
        resolve(planned, policy, ledger)
        changed(planned, event.at, ledger)
        found = evaluate(policy, ledger, event.at, register, only=_key(planned))
    elif event.kind == "issue.status" and row.state == policy.start_state and row.closed is None and \
            event.actor.type != "person" and filed_by_agent(row, policy, ledger, register) and \
            (row.data.get("route") or {}).get("kind") not in ("ask", "step") and \
            not serves(row, policy, ledger, register):
        who = event.data.get("creator") or row.data.get("creator")
        found = [_started(row, _key(req), policy.person(str(who)) if who else "An agent")]
    return [f for f in found if record(f, event.at, policy, ledger)]


def sweep(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None = None) -> list[Finding]:
    """The watch's pass: act on the people's words, shape what was released, record each list that changed, then run
    the checks on every open request at `now`. The new findings, each recorded once; the ones that no longer hold are
    closed."""
    # each kind read through core.reads `peek`, and only the rows a step goes on to change copied (`mine`): copying
    # every request, closed ones too, twice a pass was most of this step's own time (STK-4782)
    for row in _holding(ledger):                # requests first: a project's answer changes them
        answers(reads.mine(ledger, row), policy, ledger)
    for req in [r for r in reads.peek(ledger, "request", open_only=True) if "/" not in _key(r)]:
        shape(reads.mine(ledger, req), now, policy, ledger, register)
        resolve(ledger.get(req.id), policy, ledger)
        changed(ledger.get(req.id), now, ledger)
    found = evaluate(policy, ledger, now, register)
    settle(found, policy, ledger, now, register)
    return [f for f in found if record(f, now, policy, ledger)]


def post(poster, policy: PolicySet, ledger: Ledger, now: datetime) -> tuple[int, list[str]]:
    """Post the ask of every open finding (each row's `OPEN`) that has no ask yet, oldest first: found on this pass, or
    recorded on an earlier one that posted nothing (writes off, the watch week). Not when its issue closed or a person
    gave the word since it was found. (How many were posted, "<issue>: <why>" for each the board did not take.) One the
    board did not take waits on the ledger, and the watch's next pass tries it again (core.asks `unposted`)."""
    due = sorted(((kept["at"], fid, f) for row in _holding(ledger, open_only=True) if row.closed is None
                  for fid, kept in (row.data.get(OPEN) or {}).items() if (f := Finding.of(kept)) is not None),
                 key=lambda d: d[:2])
    n, failed = 0, []
    for at, _, f in due:
        at = datetime.fromisoformat(at)
        if asks.reply(f.issue, NEEDS, at, policy, ledger) is not None:
            continue
        raised = Event("board", "checks", at, f.issue, asks.ASKER, id=f.id)
        if ledger.get(asks.row_id(f.issue, raised)) is not None:
            continue
        made, why = asks.post(f.ask(policy), raised, policy.rule(f"checks.{f.check}"), now, poster, ledger)
        if made is not None and why is None:
            n += 1
        elif why is not None:
            failed.append(f"{f.issue}: {why}")
    return n, failed


def _numbered(items: list[str]) -> str:
    return "; ".join(f"{n}. {i}" for n, i in enumerate(items, 1))


def _day(day: str) -> str:
    """A day as a person reads it: 4 November 2026."""
    try:
        d = datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return day
    return f"{d.day} {d.strftime('%B %Y')}"
