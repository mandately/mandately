# SPDX-License-Identifier: BUSL-1.1
"""The projects a team works towards, as the Projects page reads them (STK-3075; decisions UI6, UI7 and UI9 in
the operating company's docs/operating-company-runbook/11_ui_gaps.md, boards 20 and 21). A read of the ledger, never a count of its
own: each project with the stage it is at (core.checks `stage`) and its outcome list as its `## Outcomes` block last
said (core.checks marks), where each outcome item stands (core.outcomes `outcome_items`, check 2's `path_state`) and
where the issues serving it are in their playbook's phases (core.phases `where`: done, now, next, or off at the
project's stage), an item with no live path flagged by check 1's and check 2's own tests, the findings the watch keeps
open on the project's issues and its own row (core.checks `OPEN`: a changed list is one finding there, whatever the
requests that carry it), the asks about its list a person answers with a word, its zoom
(core.zoom), the changes to its list, and its moves between stages.

A project is a board project the watch has read: every project an issue event named carries its block, or none. One
with no block has no outcome list, and the page says how to give it one.

A change from the page (STK-3106): a person who holds `release`, the right a changed list asks (core.checks `NEEDS`),
adds, rewords, reorders or removes the items of a project's outcome list, or sets its zoom, as their word. `check`
refuses it before anything is kept: a project the page does not show, one with no block, a list or zoom the block cannot
hold, or a person without the right, named with who holds it. `say` keeps it on the ledger as that person, a mark
`projects:change:<when>:<id>`, as core.words keeps a word. The watch's next pass (`write`, after it records the pass's
events) checks the right again, reads the project's block on the board as it is now, keeps its stage, puts the new list
or zoom in it and writes it there (the board's `project_block` and `set_project_block`, with all of the board's writes
on). Only then does the ledger take it: the project's marks, as an issue event carrying the new block keeps them, so
core.checks reads the new list on that pass; each open request that carries the list agrees it, as a person's `release`
on a check 1 ask does; and each of them records `outcomes.changed`, or `zoom.set`, with the person as the actor. The
last change written, or dropped, is kept per project (`projects:said:<project>`), so a project no request carries shows
it too. A change the board did not take waits for the next pass.

A move between stages (STK-3055): the project's stage is its row's (core.checks opens it at the stage its block
names). A person says one of the exit words of the stage it is at (playbooks.yml `projects.stages`), on the page, and
`check_move` refuses it unless the stage's `who` for the project's class (`class_of`: its open requests' highest)
names them (core.phases `may_say`). `say` keeps it as a change, and the watch's next pass records it, whatever the
board's writes: one transition on the project's row, `projects.moved`, from the stage to the next, with the person as
the actor and the word in its reason. A move the person no longer holds the right for, or one from a stage the project
has left, is dropped with why. The block on the board then takes the new stage, so it reads true there, once the
board's writes are on (`projects:write:<project>`, kept until then); after its start, a project's stage on the board
is Mandately's to write, and a hand edit of it moves nothing.

Milestones (UI25, STK-3822): named checkpoints in the outcome list, each the requests it groups and its done-when, as
its block last said (core.checks `matrix_of`). `milestones` gives each with where its requests stand, and reached once
every request it names is closed and one of them done, as of the last close: read from the requests' own rows, so no
record of its own. A person who holds `release` adds, rewords or removes them on the page, as a change to the list
(`check`, `say`, `write`), written in the block on the next pass.

How long a project may stay (STK-3108): a stage's `stay` (playbooks.yml) is the whole days a project may be at it,
counted from its start or its last move (`entered`). Each pass (`stays`, in core.watch) finds a project past it, and
records it once on the project's row, whatever the board's writes: `projects.stay`, verdict `ask`, Mandately's own. With
the writes on, outside the watch week, it files one issue for it and asks there, in the one ask shape (core.asks), the
people the stage's `who` names for the project's class (`class_of`; the owner for `alone` or a role, as a move is a
person's word): its exit word, said on the Projects page, moves it on; `go` keeps it where it is. Once per project and
stage: never again on a later pass, and asked anew only after it moves on and stays too long at the next stage, when
the earlier ask, unanswered, closes as moved. Each stage's evidence over 90 days is core.metrics `stages`.
"""
from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from mandately.adapters.base import offers
from mandately.core import asks, checks, intake, metrics, outcomes, phases, words, zoom
from mandately.core.events import Actor, Event
from mandately.core.ledger import BASE, VIA, Ledger, Row, Transition
from mandately.core.lines import and_list
from mandately.core.playbooks import CLASS, Block, BlockError, block, block_text, stage_name, zoom_of
from mandately.core.policy import PolicySet
from mandately.core.roles import Role

WINDOW = timedelta(days=90)         # the changes to a list, and each stage's evidence, the page shows
STATE = {checks.DONE: "true", checks.IN_WORK: "in work", checks.WAITING: "waiting", "dropped": "dropped",
         outcomes.NOT_SERVED: "no path"}
NO_REQUEST = "no request"           # an item of a list no released request carries yet
ON_LIST = ("outcomes", "the outcome list")      # a check 1 finding's subject when it is about the list itself
RIGHT = checks.NEEDS                # who changes a list or a zoom from the page: the people a changed list asks
CHANGE = "projects:change:"         # a change given on the page that waits for a pass: <when, UTC>:<id> -> its JSON
SAID = "projects:said:"             # the last change a pass wrote or dropped, per project: <project> -> its JSON
EVENT = "ui:project:"               # the event id of a change given on the page: ui:project:<id>
TO_WRITE = "projects:write:"        # a stage a move recorded that the block on the board does not say yet: <project>
SERVES = "projects:serves:"         # an issue's `serves` a changed list moved, not on the board yet: <key> -> its JSON
MOVED = "projects.moved"            # a project's move between stages: a transition on its row
STAYED = "projects.stay"            # a project past its stage's `stay`: a transition on its row, verdict `ask`
STAY = "stay"                       # its row's data: the stay it asked about, {stage, since, issue, ask}
MAX_ITEMS = 30                      # the items of one list
MAX_ITEM = 200                      # one item, in characters
WEEKS = 5                           # outcome items over time (`burnup`): this many ISO weeks, this one last
BURNUP_RULE = {"file": "core/outcomes.py", "key": "outcome_items"}    # when an outcome item is done
MATRIX_RULE = {"file": "core/phases.py", "key": "phases.matrix_full"}  # an epic's matrix and its gaps


def names(ledger: Ledger) -> list[str]:
    """Every project the watch has read a block for, or none, in name order."""
    return sorted(k.removeprefix(checks.MARK) for k in ledger.marks(checks.MARK))


def _phases(rows: list[Row], policy: PolicySet, ledger: Ledger, s: phases.Seen) -> dict | None:
    """Where the issues serving an item are in their playbook's phases (core.phases `where`): the playbook of the first
    that has one, each of its phases in order, done once every issue of that playbook has ended it, now the phase the
    least advanced is in, and off where the project's stage does not turn it on. A cancelled issue is left out while
    one is not."""
    found = [w for r in rows if (w := phases.where(r, policy, ledger, s=s)) is not None]
    if not found:
        return None
    same = [w for w in found if w.playbook == found[0].playbook]
    live = [w for w in same if not w.closed] or same

    def reached(w: phases.Where) -> int:
        return next((i for i, st in enumerate(w.steps) if st.state not in (phases.DONE, phases.OFF)), len(w.steps))
    k, stopped = min(reached(w) for w in live), all(w.closed for w in live)
    steps = []
    for i, st in enumerate(live[0].steps):
        state = phases.OFF if st.state == phases.OFF else phases.DONE if i < k else \
            phases.NOW if i == k and not stopped else phases.NEXT
        steps.append({"name": st.name, "optional": st.optional, "on": state != phases.OFF, "state": state})
    return {"playbook": found[0].playbook, "now": next((x["name"] for x in steps if x["state"] == phases.NOW), None),
            "phases": steps}


def _no_path(item: dict, policy: PolicySet, ledger: Ledger, today: str, waiting: set[str],
             register: list[Role] | None) -> str:
    """Why the item has no live path, by check 1's test (nothing serves it) and check 2's (`checks.dead`); "" when it
    has one."""
    if item["state"] == outcomes.NOT_SERVED:
        return "No open or done issue serves it."
    if item["state"] != checks.WAITING:
        return ""
    for key in item["served_by"]:
        row = ledger.get(f"board:{key}")
        w = checks.wait_of(row, policy, ledger, today, register) if row is not None and row.closed is None else None
        lapsed = checks.dead(w, row, ledger, today, waiting) if w is not None else None
        if lapsed:
            return f"{key} waits, and {lapsed[0]}."
    return ""


def _findings(rows: list[Row]) -> tuple[dict[str, list[str]], list[dict]]:
    """The open findings the watch keeps on the project's issues: by check, the issues each is about; and the asks on
    the list itself (check 1, b and c), each with the request a word is said on and the replies it takes."""
    by = {c: [] for c in checks.CHECKS}
    asks = []
    for r in rows:
        for fid, kept in (r.data.get(checks.OPEN) or {}).items():
            check, subject = kept.get("check"), str(kept.get("subject") or "")
            if check not in by:
                continue
            key = subject if checks.ISSUE.fullmatch(subject) else str(kept["request"])     # kept by every finding
            if key not in by[check]:
                by[check].append(key)
            f = checks.Finding.of(kept)
            if f is not None and check == checks.SERVES and subject in ON_LIST:
                asks.append({"id": fid, "issue": f.issue, "what": f.what, "found": f.found,
                             "options": [list(o) for o in f.options], "recommended": f.recommended,
                             "if_no_answer": f.if_no_answer})
    return {c: sorted(v) for c, v in by.items()}, sorted(asks, key=lambda a: (a["issue"], a["id"]))


def read(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None = None) -> list[dict]:
    """Each project the watch has read, with a block first, in name order: its stage and its moves between stages,
    its outcome items and where each stands, the checks' open findings, the asks on its list, its zoom, and the changes
    to its list in the last 90 days."""
    today = now.date().isoformat()
    asked = checks.asked(policy, ledger)
    requests = list(ledger.rows(kind="request"))
    pending = waiting(ledger)
    out = []
    for name in names(ledger):
        listed = checks.outcome_list(name, ledger) or []
        stage = checks.stage(name, ledger)
        mine = [r for r in requests if r.data.get("project") == name]
        row = ledger.get(f"{checks.PROJECT}{name}")     # a changed list's finding is on it (core.checks `_list_changed`)
        found, asks = _findings([r for r in mine if r.closed is None] + ([row] if row is not None else []))
        raw = ledger.marks(f"{zoom.PROJECT_ZOOM}{name}").get(f"{zoom.PROJECT_ZOOM}{name}")
        project = {"name": name, "stage": stage, "stage_name": stage_name(stage), "listed": listed,
                   "zoom": [z for z in (raw or "").split(",") if z], "findings": found, "asks": asks,
                   "open": sum(1 for r in mine if r.closed is None), "moves": moves(name, ledger),
                   "stuck": policy.playbooks.stuck(stage) if stage and policy.playbooks else "",
                   "unwritten": ledger.marks(f"{TO_WRITE}{name}").get(f"{TO_WRITE}{name}")}
        line = outcomes.outcome_items(policy, ledger, now - WINDOW, now, outcomes.Scope(name, True), now, register) \
            if listed else None
        value = (line or {}).get("value")
        if value:
            items, s = [], phases.seen(ledger)
            for it in value["items"]:
                served = [r for k in it["served_by"] if (r := ledger.get(f"board:{k}")) is not None]
                items.append({"text": it["item"], "state": STATE.get(it["state"], it["state"]),
                              "served_by": it["served_by"],
                              "waits": [w["on"] for w in value["waits"] if w["item"] == it["item"]],
                              "no_path": _no_path(it, policy, ledger, today, asked, register),
                              "phases": _phases(served, policy, ledger, s)})
            project.update(items=items, requests=value["requests"], changes=value["changes"])
        else:
            project.update(items=[{"text": t, "state": NO_REQUEST, "served_by": [], "waits": [], "no_path": "",
                                   "phases": None} for t in listed], requests=[], changes=[])
        last = said(name, ledger)
        if last and datetime.fromisoformat(last["at"]) >= now - WINDOW and (last["state"] == "dropped" or (
                (last.get("list") or last.get("marked")) and not last.get("requests"))):  # else its requests' records
            project["changes"] = sorted([*project["changes"], {
                "request": None, "at": last["at"], "rule": "outcomes.changed" if last["state"] == "written"
                else "projects.dropped", "by": last["by"], "reason": _said_reason(last, policy)}], key=lambda c: c["at"])
        project["milestones"] = milestones(name, policy, ledger)
        project["waiting"] = [c.view() for _, c in pending if c.project == name]
        project["true"] = sum(1 for i in project["items"] if i["state"] == "true")
        project["flagged"] = sum(1 for i in project["items"] if i["no_path"])
        out.append(project)
    return sorted(out, key=lambda p: (not p["listed"], p["name"].lower()))


def at_stage(projects: list[dict], policy: PolicySet) -> dict[str, int]:
    """How many projects each stage holds now, every stage of the pack's path named."""
    return {st.name: sum(1 for p in projects if p["stage"] == st.name) for st in _path(policy)}


def _path(policy: PolicySet):
    return policy.playbooks.projects if policy.playbooks else ()


def who_ends(policy: PolicySet, stage: dict) -> dict[str, str]:
    """Whose word ends `stage` (one of `stages`) for each class of classes.yml, `*` read for a class the stage does not
    name, else the owner's (STK-5028, from cli/stages.py, which Flows > Projects draws by it)."""
    if not stage["exit"]:
        return {}
    w = stage["who"]
    return {k: w.get(k, w.get("*", "owner")) for k in policy.classes}


def stages(policy: PolicySet) -> list[dict]:
    """The pack's stages in order, as the page draws the path: each with its exit words, who says them by class, the
    optional phases it turns on (`<playbook>.<phase>`), the days a project may stay (`stay`, None for no limit), and the
    stage it moves on to."""
    path = _path(policy)
    return [{"name": st.name, "exit": list(st.exit), "who": dict(st.who or {}),
             "turns_on": [f"{pb}.{ph}" for pb, ph in st.turns_on], "stay": st.stay,
             "milestones": [{"name": n, "done_when": w} for n, w in st.milestones],
             "next": path[i + 1].name if i + 1 < len(path) else None} for i, st in enumerate(path)]


def moves(project: str, ledger: Ledger) -> list[dict]:
    """The project's start and its moves between stages, oldest first, as its row's transitions say them."""
    return [{"at": t.at.isoformat(), "rule": t.rule.partition("@")[0], "from": t.from_state, "to": t.to_state,
             "by": t.actor if t.actor_type == "person" else None, "verdict": t.verdict, "reason": t.reason}
            for t in sorted(ledger.transitions(f"{checks.PROJECT}{project}"), key=lambda t: t.at)
            if t.rule.partition("@")[0] in (checks.STARTED, MOVED)]


def class_of(project: str, policy: PolicySet, ledger: Ledger) -> str:
    """The project's class, by which a stage's `who` is read: the highest class of its open requests, else of all its
    requests, else the highest of classes.yml, as unsure counts higher."""
    mine = [r for r in ledger.rows(kind="request") if r.data.get("project") == project]
    found = [r.impact or policy.default_class for r in ([r for r in mine if r.closed is None] or mine)]
    return min(found, key=lambda k: zoom._rank(k, policy)) if found else next(iter(policy.classes))


def _whose(policy: PolicySet, who: str) -> str:
    """Who says a stage's exit words, as a sentence names them."""
    if who == "owner":
        return "the owner"
    if who in policy.roles or who in ("release", "go", "ship"):
        return f"whoever holds `{who}`"
    return f"the {who}"


def _people(policy: PolicySet, who: str) -> tuple[str, list[str]]:
    """(the right a person answers with, the people who hold it) for a stage's `who`: the right itself, or the owner's
    for `alone` or a role, as only a person moves a project on."""
    right = who == "owner" or who in policy.roles or who in ("release", "go", "ship")
    needs = who if right else "owner"
    return needs, [p for p in words.holders(policy, needs) if not policy.is_agent(p)]


def mover(policy: PolicySet, ledger: Ledger, actor: str, project: str) -> dict | None:
    """What moves the project on from the stage it is at, for the person `actor` (their id on the board): the words,
    the stage it moves to, who says them for its class, and whether `actor` may, with why not; None for a project with
    no block, or one at the end of its path or stuck (`Playbooks.stuck`)."""
    st_name = checks.stage(project, ledger)
    st = policy.playbooks.stage(st_name) if st_name and policy.playbooks else None
    nxt = policy.playbooks.next_stage(st_name) if st else None
    if st is None or nxt is None or not st.exit:
        return None
    klass = class_of(project, policy, ledger)
    who = (st.who or {}).get(klass) or "owner"
    person = policy.person(actor)
    may = not policy.is_agent(person) and phases.may_say(policy, who, person, True)
    why = ""
    if policy.is_agent(person):
        why = f"{person} is an agent's account. Only a person moves a project on."
    elif not may:
        held = _people(policy, who)[1]
        says = f"{and_list(held)} may say it" if held else f"Nobody may say it yet: people.yml names no {who}"
        why = (f"For class {klass} work, {stage_name(st.name)} ends on the word of {_whose(policy, who)}, and you are "
               f"not. {says}.")
    return {"words": list(st.exit), "from": st.name, "to": nxt.name, "class": klass, "who": who, "may": may,
            "why": why}


# --- a change from the page -------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Change:
    id: str
    project: str
    outcomes: tuple[str, ...] | None    # the new list, in order; None leaves the list as it is
    zoom: tuple[str, ...] | None        # the new zoom, () for none; None leaves the zoom as it is
    actor: str                          # the person's id on the board: their Multica email
    name: str
    at: datetime
    word: str | None = None             # a move: the exit word said; None for a change to the list or the zoom
    move: tuple[str, str] | None = None     # a move: (the stage it leaves, the stage it moves to)
    milestones: tuple | None = None     # the new milestones, (name, keys, done when) in order; None leaves them

    def json(self) -> str:
        return json.dumps({"id": self.id, "project": self.project, "outcomes": self.outcomes, "zoom": self.zoom,
                           "actor": self.actor, "name": self.name, "at": self.at.isoformat(), "word": self.word,
                           "move": list(self.move) if self.move else None, "milestones": self.milestones})

    @classmethod
    def read(cls, raw: str) -> "Change":
        d = json.loads(raw)
        return cls(d["id"], d["project"], None if d["outcomes"] is None else tuple(d["outcomes"]),
                   None if d["zoom"] is None else tuple(d["zoom"]), d["actor"], d["name"],
                   datetime.fromisoformat(d["at"]), d.get("word"), tuple(d["move"]) if d.get("move") else None,
                   None if d.get("milestones") is None else tuple((n, tuple(k), w) for n, k, w in d["milestones"]))

    def view(self) -> dict:
        return {"id": f"{EVENT}{self.id}", "outcomes": self.outcomes, "zoom": self.zoom, "by": self.actor,
                "name": self.name, "at": self.at.isoformat(), "word": self.word,
                "move": list(self.move) if self.move else None, "milestones": self.milestones}


def holders(policy: PolicySet) -> list[str]:
    """The people who may change a project's list or zoom from the page."""
    return [p for p in words.holders(policy, RIGHT) if not policy.is_agent(p)]


def no_right(policy: PolicySet, actor: str) -> str:
    """Why `actor` may not change a project's list or zoom, in the words the page shows; "" when they may."""
    who = policy.person(actor)
    if policy.is_agent(who):
        return f"{who} is an agent's account. Only a person changes a project's outcome list or zoom."
    if policy.has_role(who, RIGHT):
        return ""
    held = holders(policy)
    may = f"{and_list(held)} may change it" if held else "Nobody may change it yet: people.yml gives it to no one"
    return f"Changing a project's outcome list or zoom needs `{RIGHT}` in people.yml, and you hold none. {may}."


def _items(given: object) -> tuple[str, ...]:
    if not isinstance(given, list) or not all(isinstance(i, str) for i in given):
        raise words.Refused("Send the outcome list as a list of items.")
    items = tuple(i.strip() for i in given)
    if not items:
        raise words.Refused("An outcome list needs at least one item. Remove the project's block on your board to "
                            "drop its list.")
    if len(items) > MAX_ITEMS:
        raise words.Refused(f"An outcome list holds at most {MAX_ITEMS} items. Split the project, or join items.")
    for i in items:
        if not i:
            raise words.Refused("An outcome item is empty. Write what must be true, or remove the item.")
        if "\n" in i or "\r" in i or len(i) > MAX_ITEM:
            raise words.Refused(f"Write each outcome item on one line, in at most {MAX_ITEM} characters.")
    twice = next((i for n, i in enumerate(items) if i in items[:n]), None)
    if twice is not None:
        raise words.Refused(f"`{twice}` is on the list twice. Keep one.")
    return items


def _zoom(given: object, policy: PolicySet) -> tuple[str, ...]:
    if isinstance(given, list) and all(isinstance(z, str) for z in given):
        given = ", ".join(given)
    if not isinstance(given, str):
        raise words.Refused("Send the zoom as one class, such as C, or phases, such as plan or plan, build.")
    try:
        found = zoom_of(given)
    except ValueError:
        raise words.Refused(f"`{given}` is neither a class nor phases. Choose one class, such as C, or phases, such "
                            "as plan or plan, build.") from None
    named = {k.lower(): k for k in policy.classes}
    if len(found) == 1 and found[0].lower() in named:
        return (named[found[0].lower()],)       # a class as classes.yml names it, whatever its length or case
    if len(found) == 1 and CLASS.match(found[0]):
        raise words.Refused(f"{found[0]} is not one of your classes. Choose one of {', '.join(policy.classes)}.")
    return found


def check(policy: PolicySet, ledger: Ledger, actor: str, project: object, outcomes_: object = None,
          zoom_: object = None, milestones_: object = None) -> tuple[str, tuple | None, tuple | None, tuple | None]:
    """(the project, the new list, zoom and milestones, each None where it is left as it is) for a change `actor` (their
    id on the board) gives on the page, or words.Refused in the words the page shows (words.NoRight for a missing
    right). Nothing is kept here."""
    if not isinstance(project, str) or project not in names(ledger):
        raise words.Refused(f"Mandately has not read a project named {project or 'that'} on your board. Choose one "
                            "from the list.")
    if checks.stage(project, ledger) is None:
        raise words.Refused(f"{project} has no outcome list yet. Write its `## Outcomes` block on your board, and "
                            "the watch reads it on its next pass.")
    if outcomes_ is None and zoom_ is None and milestones_ is None:
        raise words.Refused("Send the new outcome list, the new zoom, the milestones, or more than one.")
    items = None if outcomes_ is None else _items(outcomes_)
    zoomed = None if zoom_ is None else _zoom(zoom_, policy)
    if milestones_ is not None and not (isinstance(milestones_, list) and len(milestones_) <= MAX_ITEMS and all(
            isinstance(m, str) and "\n" not in m for m in milestones_)):
        raise words.Refused(f"Send at most {MAX_ITEMS} milestones, each on one line.")
    try:        # each a line as the block writes it (`<name>: <keys>; done when <test>`), read back as the block reads it
        marked = None if milestones_ is None else block(block_text(Block("new_development", ("-",))) + "\nmilestone:\n"
                                                         + "".join(f"- {m}\n" for m in milestones_)).milestones
    except BlockError as e:
        raise words.Refused("Write each milestone as its name, a colon, its requests by key and when it is done, such as "
                            "`Refunds: WX-12, WX-13; done when support uses it on 10 orders`. Name each once.") from e
    if items is not None:
        back = block(block_text(Block("new_development", items)))
        odd = next((i for i, b in zip(items, back.outcomes) if i != b), None) if back else None
        if back is None or odd is not None or len(back.outcomes) != len(items):
            raise words.Refused(f"`{odd or items[0]}` reads differently once written on your board. Write it in "
                                "plain words.")
    now_zoom = tuple(z for z in (ledger.marks(f"{zoom.PROJECT_ZOOM}{project}").get(f"{zoom.PROJECT_ZOOM}{project}") or "")
                     .split(",") if z)
    same_list = items is None or list(items) == checks.outcome_list(project, ledger)
    if same_list and (zoomed is None or zoomed == now_zoom) and (marked is None or [
            {"name": n, "requests": list(k), "done_when": w} for n, k, w in marked]
            == (checks.matrix_of(project, ledger) or {}).get("milestones", [])):
        raise words.Refused(f"That is what {project} has now, so nothing was recorded.")
    why = no_right(policy, actor)
    if why:
        raise words.NoRight(f"{why} Nothing was recorded.")
    return project, items, zoomed, marked


def check_move(policy: PolicySet, ledger: Ledger, actor: str, project: object,
               word: object) -> tuple[str, str, tuple[str, str]]:
    """(the project, the word, (the stage it leaves, the stage it moves to)) for an exit word `actor` (their id on the
    board) says on the page, or words.Refused in the words the page shows (words.NoRight for a person whose word it is
    not, naming whose it is). Nothing is kept here."""
    if not isinstance(project, str) or project not in names(ledger):
        raise words.Refused(f"Mandately has not read a project named {project or 'that'} on your board. Choose one "
                            "from the list.")
    at = checks.stage(project, ledger)
    if at is None:
        raise words.Refused(f"{project} has no outcome list yet. Write its `## Outcomes` block on your board, and "
                            "the watch reads it on its next pass.")
    stuck = policy.playbooks.stuck(at) if policy.playbooks else ""
    if stuck:
        raise words.Refused(f"{project} is at {stage_name(at)}, and {stuck}. Nothing was recorded.")
    m = mover(policy, ledger, actor, project)
    if m is None:
        raise words.Refused(f"{project} is at {stage_name(at)}, the last of your stages. Nothing follows it, so "
                            "nothing was recorded.")
    said = str(word or "").strip().strip("`").lower()
    if said not in m["words"]:
        raise words.Refused(f"`{said or word}` does not end {stage_name(at)}. Say {_or(m['words'])}.")
    if any(c.word and c.project == project for _, c in waiting(ledger)):
        raise words.Refused(f"A move of {project} waits for the watch's next pass already, so nothing was recorded.")
    if not m["may"]:
        raise words.NoRight(f"{m['why']} Nothing was recorded.")
    return project, said, (m["from"], m["to"])


def _or(items: list[str]) -> str:
    items = [f"`{i}`" for i in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " or " + items[-1]


def say(ledger: Ledger, actor: str, name: str, project: str, items: tuple[str, ...] | None,
        zoomed: tuple[str, ...] | None, marked: tuple | None = None, at: datetime | None = None,
        word: str | None = None, move: tuple[str, str] | None = None) -> Change:
    """Keep a change given on the page, as the person, until the watch's next pass writes it: a list, a zoom, the
    milestones, or a move between stages (`word` and `move`). Call `check`, or `check_move`, first."""
    at = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    c = Change(secrets.token_hex(8), project, items, zoomed, actor, name or actor, at, word, move, marked)
    ledger.set_mark(f"{CHANGE}{at.isoformat()}:{c.id}", c.json())
    return c


def waiting(ledger: Ledger) -> list[tuple[str, Change]]:
    """(the mark, the change) for each change given on the page that waits for a pass, oldest first."""
    out = []
    for name, raw in sorted(ledger.marks(CHANGE).items()):
        try:
            out.append((name, Change.read(raw)))
        except (ValueError, KeyError, TypeError):
            ledger.set_mark(name, None)         # nothing a pass could write: dropped
    return out


def waiting_on(found: list[dict], ledger: Ledger) -> list[dict]:
    """Projects as a stored screen holds them (`read`), with the changes that wait for a pass read again from their
    marks: a list, a zoom or a move a person gave on the page shows at once, before the screen is read again."""
    pending = waiting(ledger)
    return [{**p, "waiting": [c.view() for _, c in pending if c.project == p["name"]]} for p in found]


def said(project: str, ledger: Ledger) -> dict | None:
    """The last change from the page a pass wrote or dropped for `project`, or None."""
    raw = ledger.marks(f"{SAID}{project}").get(f"{SAID}{project}")
    return json.loads(raw) if raw else None


@dataclass
class Written:
    written: list[str]                  # the projects whose block a pass wrote
    failed: list[str]                   # what the board did not take, each tried again: "<project>: <why>"


def _zoom_says(z: tuple[str, ...], policy: PolicySet) -> str:
    return "no zoom" if not z else f"class {z[0]}" if zoom.is_class(z, policy) else ", ".join(z)


def read_blocks(board, ledger: Ledger, now: datetime) -> list[str]:
    """Every project's block as the board holds it now (`project_blocks`, one read each pass), kept as an issue event
    of the project keeps it (core.checks `note`, core.zoom `note`): so a list, stage or zoom written on the board shows
    on the Projects page within a pass, though no issue of the project moved (STK-3081: a project was read only from
    its issues' events, so a quiet one never showed its list). A project with no block is kept only when the ledger
    knows it already, so a removed block clears and a project nobody gave one stays off the page. A board without
    the `projects` capability, or one that fails to answer, leaves every project as last read. The names kept, in name
    order."""
    if not offers(board, "projects"):
        return []
    try:
        found = board.project_blocks() or {}
    except Exception:  # noqa: BLE001 - the board's own failure: the blocks stay as last read, and the pass goes on
        return []
    known = {k.removeprefix(checks.MARK) for k in ledger.marks(checks.MARK)}
    kept = []
    for name, text in sorted(found.items()):
        text = str(text or "")
        if not text.strip() and name not in known:
            continue
        e = Event("board", "project.read", now, name, Actor("mandately", "Mandately", "bot"),
                  {"project": name, "outcomes_block": text}, id=f"projects:read:{name}")
        checks.note(e, ledger)
        zoom.note(e, ledger)
        kept.append(name)
    return kept


def write(board, policy: PolicySet, ledger: Ledger, now: datetime, writing: bool) -> Written:
    """Each change waiting from the page, oldest first: a move between stages recorded on the ledger whatever the
    board's writes; a list or a zoom written on the board, then kept on the ledger (above). With `writing` off, or a
    board without the `projects` capability, a list or a zoom waits, and so does the new stage in the block."""
    res = Written([], [])
    can = writing and offers(board, "projects")
    for mark, c in waiting(ledger):
        if c.word is not None:
            _move(mark, c, policy, ledger, now)
            continue
        why = no_right(policy, c.actor)
        if why:
            _drop(mark, c, f"{c.name} holds no `{RIGHT}` now", now, ledger)
            continue
        if not can:
            continue
        try:
            now_block = _read(board, c.project)
        except Exception as err:  # noqa: BLE001 - the board's own words; the change waits for the next pass
            res.failed.append(f"{c.project}: the outcome list from the page, {err}")
            continue
        stage = checks.stage(c.project, ledger) or (now_block.stage if now_block else None)
        if stage is None:
            _drop(mark, c, f"{c.project} has no `## Outcomes` block on the board now", now, ledger)
            continue
        listed = tuple(checks.outcome_list(c.project, ledger) or ())
        new = Block(stage, c.outcomes if c.outcomes is not None else (now_block.outcomes if now_block else listed),
                    c.zoom if c.zoom is not None else (now_block.zoom if now_block else ()),
                    inventory=now_block.inventory if now_block else (), done=now_block.done if now_block else (),
                    dropped=now_block.dropped if now_block else (), milestones=c.milestones
                    if c.milestones is not None else now_block.milestones if now_block else ())
        text = block_text(new)
        try:
            board.set_project_block(c.project, text)
        except Exception as err:  # noqa: BLE001 - WritesOff, a refusal or a server error: it waits for the next pass
            res.failed.append(f"{c.project}: the outcome list from the page, {err}")
            continue
        _keep(c, new, text, listed, policy, ledger)
        ledger.set_mark(mark, None)
        ledger.set_mark(f"{TO_WRITE}{c.project}", None)     # the block says the stage it is at now
        res.written.append(c.project)
    for name, to in sorted(ledger.marks(TO_WRITE).items()) if can else ():
        project = name.removeprefix(TO_WRITE)
        try:
            now_block = _read(board, project)
        except Exception as err:  # noqa: BLE001 - the board's own words; the stage waits for the next pass
            res.failed.append(f"{project}: the stage from a move, {err}")
            continue
        if now_block is None:                   # nothing to write the stage in: its block is gone, or wrong
            ledger.set_mark(name, None)
            continue
        new = Block(to, now_block.outcomes, now_block.zoom, inventory=now_block.inventory, done=now_block.done,
                    dropped=now_block.dropped, milestones=now_block.milestones)
        try:
            board.set_project_block(project, block_text(new))
        except Exception as err:  # noqa: BLE001 - WritesOff, a refusal or a server error: it waits for the next pass
            res.failed.append(f"{project}: the stage from a move, {err}")
            continue
        checks.note(Event("board", "project.changed", now, project, Actor("mandately", "Mandately", "bot"),
                          {"project": project, "outcomes_block": block_text(new)},
                          id=f"{TO_WRITE}{project}@{now.isoformat()}"), ledger)
        ledger.set_mark(name, None)
        res.written.append(project)
    for name, raw in sorted(ledger.marks(SERVES).items()) if can and offers(board, "issues") else ():
        key, said = name.removeprefix(SERVES), json.loads(raw)
        try:
            board.set_metadata(key, {said["mark"]: said["to"]})
            board.comment(key, said["say"])
        except Exception as err:  # noqa: BLE001 - WritesOff, a refusal or a server error: it waits for the next pass
            res.failed.append(f"{key}: its `{said['mark']}` from a change to the outcome list, {err}")
            continue
        ledger.set_mark(name, None)
    return res


def _read(board, project: str) -> Block | None:
    """The project's block as the board holds it now; None for none, or one with a mistake, which a write makes whole
    again."""
    text = board.project_block(project)
    try:
        return block(text, project) if text else None
    except BlockError:
        return None


def _move(mark: str, c: Change, policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Record a move given on the page on the project's row, once: from the stage it leaves to the next, as the
    person's word; or, when it no longer holds (the person's right, the stage, the word), refused with why."""
    ledger.set_mark(mark, None)
    row = ledger.get(f"{checks.PROJECT}{c.project}")
    left, to = c.move or ("", "")
    at = checks.stage(c.project, ledger)
    m = mover(policy, ledger, c.actor, c.project) if row is not None else None
    why = ("its row is not on the ledger" if row is None else
           f"it is at {stage_name(at)} now, not {stage_name(left)}" if at != left else
           f"{stage_name(left)} ends on {_or(m['words'])} now" if m is not None and c.word not in m["words"] else
           f"{stage_name(left)} has no way out now" if m is None or m["to"] != to else
           f"for class {m['class']} work {stage_name(left)} ends on the word of {_whose(policy, m['who'])}"
           if not m["may"] else "")
    if row is None:
        return
    rule = policy.rule(MOVED)
    if why:
        ledger.record(Transition(row.id, c.at, row.state, c.actor, "person", from_state=row.state,
                                 event=f"{EVENT}{c.id}", data={VIA: words.SAID_IN}, verdict="refuse", rule=rule,
                                 reason=f"{c.name} said `{c.word}` on the page to move {c.project} on, and {why}, so "
                                        "it stays where it is."))
        return
    if not ledger.record(Transition(row.id, c.at, to, c.actor, "person", from_state=left, event=f"{EVENT}{c.id}",
                                    data={VIA: words.SAID_IN}, verdict="proceed", rule=rule,
                                    reason=f"{c.name} said `{c.word}` on the page: {c.project} moves from "
                                           f"{stage_name(left)} to {stage_name(to)}.")):
        return
    row.state, row.updated = to, max(row.updated, c.at)
    ledger.put(row)
    ledger.set_mark(f"{TO_WRITE}{c.project}", to)


def _keep(c: Change, new: Block, text: str, listed: tuple[str, ...], policy: PolicySet, ledger: Ledger) -> None:
    """The ledger takes what the board now holds: the project's marks, each request's agreed list, open or closed,
    with each plan line read by its number kept by its item's words first (core.checks `resolve`), each issue's
    `serves` the change moved (`_renumber`), and the records naming the person on each open request."""
    zname = f"{zoom.PROJECT_ZOOM}{c.project}"
    was_zoom = tuple(z for z in (ledger.marks(zname).get(zname) or "").split(",") if z)
    e = Event("board", "project.changed", c.at, c.project, Actor(c.actor, c.name, "person"),
              {"project": c.project, "outcomes_block": text, "said_in": words.SAID_IN}, id=f"{EVENT}{c.id}")
    checks.note(e, ledger)
    zoom.note(e, ledger)
    list_moved = c.outcomes is not None and c.outcomes != listed
    zoom_moved = c.zoom is not None and c.zoom != was_zoom
    moved = _moved(listed, new.outcomes) if list_moved else {}
    reqs = []
    for req in list(ledger.rows(kind="request")):
        oc = req.data.get("outcomes")
        if req.data.get("project") != c.project or not oc:
            continue
        key, agrees = req.id.removeprefix("board:"), list_moved and list(new.outcomes) != oc.get("agreed")
        if agrees:
            checks.resolve(req, policy, ledger)     # words reworded in place: the plan line keeps its item
            oc["served"] = {k: (moved.get(listed.index(w) + 1) or (0, w))[1] if w in listed else w
                            for k, w in (oc.get("served") or {}).items()}
            oc["agreed"] = list(new.outcomes)
            oc["dropped"] = [d for d in oc.get("dropped") or [] if d in oc["agreed"]]
            ledger.put(req)
        if req.closed is not None:
            continue
        reqs.append(key)
        if agrees:
            ledger.record(Transition(req.id, c.at, req.state, c.actor, "person", from_state=req.state,
                                     event=f"{EVENT}{c.id}#outcomes:{key}", verdict="record", rule="outcomes.changed",
                                     data={VIA: words.SAID_IN, BASE: f"{EVENT}{c.id}"},
                                     reason=f"{c.name} changed the outcome list of {c.project} on the page: "
                                            f"{checks._numbered(new.outcomes)}."))
        if zoom_moved:
            ledger.record(Transition(req.id, c.at, req.state, c.actor, "person", from_state=req.state,
                                     event=f"{EVENT}{c.id}#zoom:{key}", verdict="record", rule="zoom.set",
                                     data={VIA: words.SAID_IN, BASE: f"{EVENT}{c.id}"},
                                     reason=f"{c.name} set the zoom of {c.project} on the page: "
                                            f"{_zoom_says(new.zoom, policy)}."))
    ledger.set_mark(f"{SAID}{c.project}", json.dumps({**c.view(), "state": "written", "requests": reqs,
                                                      "outcomes": list(new.outcomes), "zoom": list(new.zoom),
                                                      "list": list_moved, "zoomed": zoom_moved,
                                                      "marked": c.milestones is not None}))
    _renumber(c, moved, listed, policy, ledger)


def _moved(was: tuple[str, ...], now: tuple[str, ...]) -> dict[int, tuple[int, str] | None]:
    """Each item of the list `was` a change moved, removed or reworded, by its number: (its number in `now`, its words
    there), or None once removed. Words gone from the list are reworded when new words stand at their place, else
    removed."""
    out = {}
    for n, o in enumerate(was, 1):
        k = now.index(o) + 1 if o in now else n if n <= len(now) and now[n - 1] not in was else 0
        if (k, now[k - 1] if k else o) != (n, o):
            out[n] = (k, now[k - 1]) if k else None
    return out


def _renumber(c: Change, moved: dict, listed: tuple[str, ...], policy: PolicySet, ledger: Ledger) -> None:
    """Each issue of the project, open or closed, whose `serves` names an item the change moved: its new number, or
    none once its item was removed, on its row at once and on the board by the next pass that writes (`SERVES`), with
    one line on the issue naming the person's change."""
    mark = intake._serves_mark(policy)
    for row in [*ledger.rows(kind="request"), *ledger.rows(kind="build")]:
        n = str((row.data.get("metadata") or {}).get(mark) or "").strip()
        if not n.isdigit() or row.data.get("project") != c.project or int(n) not in moved \
                or (moved[int(n)] or (0,))[0] == int(n):     # reworded in place: its number stands
            continue
        to = moved[int(n)]
        said = str(to[0]) if to else ""
        row.data.setdefault("metadata", {})[mark] = said
        ledger.put(row)
        ledger.set_mark(f"{SERVES}{row.id.removeprefix('board:')}", json.dumps({"mark": mark, "to": said, "say": (
            f"{c.name} changed the outcome list of {c.project} on the page. \"{to[1]}\" is item {to[0]} now, so this "
            f"issue's `{mark}` is {to[0]}." if to else
            f"{c.name} removed \"{listed[int(n) - 1]}\" from the outcome list of {c.project} on the page. This issue "
            f"serves no item now: set its `{mark}` to the number of the item it serves.")}))


def _said_reason(last: dict, policy: PolicySet) -> str:
    """The last change from the page, as the page's list of changes says it."""
    if last["state"] == "dropped":
        return f"{last['name']}'s change from the page was not written, as {last['why']}."
    said = ([f"{last['name']} changed the outcome list on the page: {checks._numbered(last['outcomes'])}."]
            if last.get("list") else [])
    return " ".join(said + ([f"{last['name']} set the zoom on the page: {_zoom_says(tuple(last['zoom']), policy)}."]
                            if last.get("zoomed") else []) +
                    ([f"{last['name']} changed the milestones on the page."] if last.get("marked") else []))


def _drop(mark: str, c: Change, why: str, now: datetime, ledger: Ledger) -> None:
    """A change the pass may not write: kept as dropped, with why, where the page shows the last change."""
    ledger.set_mark(f"{SAID}{c.project}", json.dumps({**c.view(), "state": "dropped", "why": why,
                                                      "dropped_at": now.isoformat()}))
    ledger.set_mark(mark, None)


# --- milestones (UI25, STK-3822) ---------------------------------------------------------------------------------------
def milestones(project: str, policy: PolicySet, ledger: Ledger) -> list[dict]:
    """The project's milestones as its block last said, in order: each with its done-when, its requests and where each
    stands (open, done, or cancelled: closed in another state; unknown: a key the ledger has no row for), how many are
    done, and when it was reached (`reached`): once every request it names is closed and one of them done, the last
    close; None until then."""
    return [{**m, "requests": [{"key": k, "state": st} for k, st in zip(m["requests"], states)],
             "done": states.count("done"), "reached": max(r.closed for r in rows).isoformat()
             if "done" in states and all(st in ("done", "cancelled") for st in states) else None}
            for m in (checks.matrix_of(project, ledger) or {}).get("milestones") or []
            for rows in [[ledger.get(f"board:{k}") for k in m["requests"]]]
            for states in [["unknown" if r is None else "open" if r.closed is None else "done"
                            if r.state == policy.done_state else "cancelled" for r in rows]]]


# --- how long a project may stay at a stage (STK-3108) ------------------------------------------------------------------
def entered(project: str, ledger: Ledger) -> datetime | None:
    """When the project came to the stage it is at: its start, or its last move (core.metrics `stays`); None for a
    project with no row."""
    found = metrics.stays(ledger, project).get(project)
    return found[-1]["since"] if found else None


def overstayed(policy: PolicySet, ledger: Ledger, now: datetime) -> list[dict]:
    """Each project past its stage's `stay` at `now`, in name order: {project, stage, since, days, stay}. A project
    whose block left the board, or at a stage without `stay`, is never past it."""
    out = []
    for row in ledger.rows(kind="project"):
        name = row.id.removeprefix(checks.PROJECT)
        at = checks.stage(name, ledger)
        st = policy.playbooks.stage(at) if at and policy.playbooks else None
        since = entered(name, ledger) if st is not None and st.stay and row.closed is None else None
        if since is not None and now - since >= timedelta(days=st.stay):
            out.append({"project": name, "stage": st.name, "since": since, "days": (now - since).days,
                        "stay": st.stay})
    return sorted(out, key=lambda o: o["project"])


def stays(board, policy: PolicySet, ledger: Ledger, now: datetime, post, writes: bool) -> list[str]:
    """Each project past its stage's `stay` (`overstayed`), recorded once on its row, and with `writes`, asked once on an
    issue filed for it; the ask about an earlier stay closes as moved once the project moved on. What the board did not
    take, as "<what>: <why>", each tried again on the next pass."""
    failed: list[str] = []
    late = {o["project"]: o for o in overstayed(policy, ledger, now)}
    for row in list(ledger.rows(kind="project")):
        name = row.id.removeprefix(checks.PROJECT)
        kept, o = row.data.get(STAY) or {}, late.get(name)
        since = entered(name, ledger)
        if kept and kept.get("since") != (since.isoformat() if since else None):
            _settled(row, kept, name, now, ledger)
            kept = {}
        if o is None:
            continue
        if kept.get("since") != o["since"].isoformat():
            st = policy.playbooks.stage(o["stage"])
            kept = row.data[STAY] = {"stage": o["stage"], "since": o["since"].isoformat()}
            ledger.put(row)
            ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                     event=f"{row.id}@{o['since'].isoformat()}#stay", verdict="ask",
                                     rule=policy.rule(STAYED), reason=_stayed(name, st, o, policy, ledger)))
        if writes and board is not None and not kept.get("ask"):
            _ask_stay(row, o, board, policy, ledger, now, post, failed)
    return failed


def _stayed(name: str, st, o: dict, policy: PolicySet, ledger: Ledger) -> str:
    """Why a project past its stage's `stay` asks, in one or two sentences."""
    whose = _whose(policy, _people(policy, (st.who or {}).get(class_of(name, policy, ledger)) or "owner")[0])
    return (f"{name} has been at {stage_name(st.name)} for {_days(o['days'])}, and your rules let a project stay "
            f"{_days(st.stay)}. {whose[0].upper()}{whose[1:]} is asked to move it on.")


def _days(n: int) -> str:
    return f"{n} day" if n == 1 else f"{n} days"


def _settled(row: Row, kept: dict, name: str, now: datetime, ledger: Ledger) -> None:
    """Close the ask about an earlier stay: the project moved on, so nobody needs asking about it any more."""
    ask = ledger.get(kept["ask"]) if kept.get("ask") else None
    if ask is not None and ask.closed is None:
        asks.moot(ask, f"{name} moved on from {stage_name(kept['stage'])}. Nobody needs asking about it any more.",
                  now, f"{row.id}@{kept['since']}#moved", ledger)
    del row.data[STAY]
    ledger.put(row)


def _ask_stay(row: Row, o: dict, board, policy: PolicySet, ledger: Ledger, now: datetime, post,
              failed: list[str]) -> None:
    """One ask per project and stay, on an issue filed for it, to the people the stage's `who` names for its class."""
    if not offers(board, "issues"):
        return                                  # a board that cannot file an issue
    name, kept = o["project"], row.data[STAY]
    st, nxt = policy.playbooks.stage(o["stage"]), policy.playbooks.next_stage(o["stage"])
    klass = class_of(name, policy, ledger)
    needs, who = _people(policy, (st.who or {}).get(klass) or "owner")
    at, title = stage_name(st.name), f"{name} has been at {stage_name(st.name)} for {_days(o['days'])}"
    if not kept.get("issue"):
        if asks.issue_for(board, kept, "issue", title, f"{_stayed(name, st, o, policy, ledger)}\n\nFiled by "
                          f"Mandately from playbooks.yml. The ask below waits for {', '.join(who) or 'nobody'}.",
                          failed, f"project {name}") is None:
            return
        ledger.put(row)
    rule = policy.rule(STAYED)
    move = (f"say {_or(list(st.exit))} on the Projects page", f"{name} moves on to {stage_name(nxt.name)}, and this "
            "ask closes") if st.exit and nxt else (f"give {at} an `exit` in playbooks.yml",
                                                    "a person can then move it on from the Projects page")
    ask = asks.Ask(ref=kept["issue"], needs=needs, who=who, on_issue=True,
                   what=f"{title}. Your rules let a project stay {_days(st.stay)}.",
                   why=f"For class {klass} work, {at} asks {_whose(policy, needs)} once a project stays longer "
                       f"({rule}).",
                   move=move, options=[("go", f"{name} stays at {at}, and this ask closes")], recommended=move[0],
                   if_no_answer=f"{name} stays at {at}. Nobody is asked again until it moves on and stays too long "
                                "at the next stage.",
                   word="go")
    made = asks.tried(ask, Event("board", "projects.stay", now, kept["issue"], asks.ASKER,
                                 id=f"{row.id}@{kept['since']}#ask"), rule, now, post, ledger, failed)
    if made is not None:
        kept["ask"] = made.id
        ledger.put(row)


# --- what the Projects page draws of each project (STK-5028, from cli/projects.py) ---------------------------------
def burnup(project: dict, policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """Outcome items over time: for each of the last WEEKS ISO weeks, this one last, the items of the list done by the
    week's end (an item is done when no issue that serves it is open: in the week of the last close done of those that
    closed done, a cancelled one left out, as check 2's path calls it done) and the list's scope (its items less those
    a person's word dropped, as the list reads now; none before the project's row opened)."""
    done_at = []
    for it in project["items"]:
        if it["state"] != checks.DONE:
            continue
        closes = [r.closed for k in it["served_by"] if (r := ledger.get(f"board:{k}")) is not None and r.closed
                  and r.state == policy.done_state]
        if closes:
            done_at.append(max(closes))
    scope = sum(1 for it in project["items"] if it["state"] != "dropped")
    row = ledger.get(f"{checks.PROJECT}{project['name']}")
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    weeks = []
    for i in range(WEEKS - 1, -1, -1):
        since = monday - timedelta(weeks=i)
        until = min(since + timedelta(weeks=1), now)
        started = row is None or row.opened < until
        weeks.append({"week": f"W{since.isocalendar().week}", "since": since.isoformat(),
                      "done": sum(1 for d in done_at if d < until), "scope": scope if started else 0})
    return {"weeks": weeks, "rule": BURNUP_RULE}


def burnup_across(policy: PolicySet, ledger: Ledger, now: datetime, register: list[Role] | None = None,
                  project: str | None = None) -> dict:
    """Outcome items over time across projects (Reports, STK-5767): each project with an outcome list as `burnup` counts
    it (only `project` when given), and their weeks summed: the items done of every list and their scope, week by
    week. Each project's weeks are the rows behind each sum."""
    each = [{"name": p["name"], "weeks": burnup(p, policy, ledger, now)["weeks"]}
            for p in read(policy, ledger, now, register) if p["items"] and project in (None, p["name"])]
    weeks = [{"week": w["week"], "since": w["since"], "done": sum(e["weeks"][i]["done"] for e in each),
              "scope": sum(e["weeks"][i]["scope"] for e in each)} for i, w in enumerate(each[0]["weeks"])] if each else []
    return {"weeks": weeks, "projects": each, "rule": BURNUP_RULE}


def matrices(project: str, policy: PolicySet, ledger: Ledger, s: phases.Seen) -> list[dict]:
    """The matrix of each epic of the project as a grid, by key: each top-level request of the project, not
    cancelled, whose project names a matrix for it (core.phases `matrix_named`), or that holds one. Its rows are the
    inventory lines of the outcome item it serves, its columns its definition of done, each cell as mapped (a key, or
    `n/a: <reason>`), and its gaps, in words (core.phases `matrix_gaps`); [] when the project names no inventory."""
    m = checks.matrix_of(project, ledger)
    if m is None or not m["inventory"]:
        return []
    out = []
    for r in epics(project, ledger):
        if r.closed is not None and r.state != policy.done_state:
            continue
        if not (r.data.get("matrix") or phases.matrix_named(r, policy, ledger) is True):
            continue
        cols = phases.columns(r, policy, ledger, m)[0]
        n = phases.outcome_number(r, policy, ledger)
        mine = r.data.get("matrix") or {}
        cells = mine.get("cells") or {}
        rows = [{"row": e["row"], "from": e.get("from"),
                 "cells": {c: str((cells.get(e["row"]) or {}).get(c) or "").strip() for c in cols}}
                for e in m["inventory"] if n is not None and e.get("serves") == n]
        gaps = phases.matrix_gaps(r, policy, ledger, s) or []
        out.append({"request": r.id.removeprefix("board:"), "title": r.data.get("title") or "", "outcome": n,
                    "columns": cols, "rows": rows, "gaps": gaps, "full": not gaps, "mapped": bool(mine),
                    "at": mine.get("at"), "by": mine.get("by"), "rule": MATRIX_RULE})
    return out


def epics(project: str, ledger: Ledger) -> list[Row]:
    """The project's top-level requests, by key: the work a matrix maps, never an item under it."""
    return sorted((r for r in ledger.rows(kind="request")
                   if r.data.get("project") == project and not intake.sub_issue(r)), key=lambda r: r.id)
