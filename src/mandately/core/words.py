# SPDX-License-Identifier: BUSL-1.1
"""A person's word given on the stack's page (STK-3069, decisions UI12 and UI5): written to the ledger as that person,
checked and acted on by the watch exactly as the same word said on the board.

The page posts nothing on the board: the ledger is the record (UI12). The watch, which takes the word, then posts its
own echo of it on the issue it was given on, as it echoes a word said for another issue (core.echo, STK-4058): the
agents' tools replay the board and never read the ledger, and without it they read work released on the page as not
released (STK-4049, STK-3064). `say` keeps the word on the ledger as a mark,
`ui:word:<when>:<id>`, with who said it, the issue it is said on and its text as the person would type it on the board
(`release`, `capacity Builder 2`, `pause until 18:00`, `appetite 20: one more round`). The next pass of the watch reads
each word that waits (`waiting`) as the `issue.comment` a board comment gives: the person's own id as its actor (their
Multica email, which people.yml's `aliases` map like any id on the board), the issue as its unit, and `ui:<id>` as its
event id. The pass records it through the engine and the control issue (core.control) as it records a comment, so the
same rights are checked (people.yml), the same transitions are written and the same effect follows: a dispatch held, a
lever moved, an ask closed. Then it drops the mark (`taken`); a word read twice is recorded once, by its event id.

`check` is the page's own check, before it keeps a word: text that is no command (core.commands), no lever word
(core.control), no reply an open ask on the issue offers (`ask_reply`: an agent's ask, core.asks, an exception's
ask with its own replies, core.zoom, or a check's `drop`, core.checks; the issue page's answer in place, STK-2980, and
the Inbox's buttons, STK-2971) and
no answer that ends a phase of the issue's playbook (core.phases `answer`, from whoever its `who` names, STK-3113), a
lever word on another issue than the control issue, a word on an issue the ledger has not read yet
(its class is not known), or a word the person holds no right for is refused, and nothing is kept. A refusal for a
right names who holds it. The watch checks again on its pass, so a right people.yml took away in between counts there.
A word on the control issue is taken before the ledger has read that issue: its row starts with the word.
A `draft` is refused, with why, where it gives the request to the Planner no more (core.plans `undraftable`: no
request, released, drafted or confirmed already, given to draft already, or assigned), or while one on it waits.
A reply to an ask is taken from the people the ask asks (its `who`), and the next pass closes the ask with it as the
same reply on the board does (core.asks `track` for an agent's ask, core.zoom `track` for an exception's). `widen`, a
command since STK-3326 (core.engine `_take_widen`), is such a reply first where an open ask offers it, as on the board;
else it is refused where no merge check's consent ask waits (core.engine `widening`), as the pass would refuse it.
A person's word on an incident (core.incidents `said`, STK-5767): `note: ...`, `triaged`, `resolved`, `closed` or
`fix <issue or change>` on an incident's issue, and `incident <severity>: <name>` on the control issue, is taken from a
person who holds `prod`, and refused with why where it would change nothing; the pass records it (core.incidents
`heard`) and echoes it on the issue, so Ops and the board read it.
`up` and `down` on a person's own box's issue (core.personal) are taken from the box's person, a person who holds `box`
and the owner (Agents > Runner's Stop, STK-3728), as the pass takes them on the board.
A step's reply word (core.steps, the Inbox's Done, STK-3110) is taken from the step's own person alone, on an open step
with no command, once: the pass reads it as the `step.closed` (result `ok`) the board's connection gives for the same
reply (`event`), after checking again that the step is open and theirs, and closes the step's row through the engine.

Where each word came from (`came_from`): `ui` for an event id that starts `ui:`, else `board`. `trail` lists the words on
the ledger, the page's and the board's, with the ones that wait for the next pass first.
"""
from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from mandately.core import (asks, checks, commands, control, engine, incidents, personal, phases, plans, steps,
                            zoom)
from mandately.core.events import Actor, Event
from mandately.core.ledger import BASE, VIA, Ledger, Row, Transition, base_of, forwarded
from mandately.core.lines import and_list
from mandately.core.policy import PolicySet

MARK = "ui:word:"               # a word that waits for the next pass: ui:word:<when, UTC>:<id> -> its JSON
EVENT = "ui:"                   # the event id of a word given on the page: ui:<id>
SAID_IN = "ui"                  # the event's data `said_in`, beside its text
MAX_TEXT = 1000                 # a word's text, with its note, in characters
_KEY = re.compile(rf"^{commands.KEY}$")
_BOOKKEEPING = (control.CANCEL, control.RERUN)      # the control issue's runs cancelled and started again: no word


class Refused(ValueError):
    """A word the page does not keep, with the words it shows."""


class NoRight(Refused):
    """A word the person holds no right for: the refusal names who holds it."""


@dataclass(frozen=True)
class Said:
    id: str
    ref: str                    # the issue, by key
    text: str                   # the word as typed on the board, with its note
    actor: str                  # the person's id on the board: their Multica email
    name: str
    at: datetime

    def json(self) -> str:
        return json.dumps({"id": self.id, "ref": self.ref, "text": self.text, "actor": self.actor, "name": self.name,
                           "at": self.at.isoformat()})

    @classmethod
    def read(cls, raw: str) -> "Said":
        d = json.loads(raw)
        return cls(d["id"], d["ref"], d["text"], d["actor"], d["name"], datetime.fromisoformat(d["at"]))

    def event(self) -> Event:
        """The comment the same word said on the board gives, with its own event id."""
        return Event("board", "issue.comment", self.at, self.ref, Actor(self.actor, self.name, "person"),
                     {"text": self.text, "edited": False, "said_in": SAID_IN}, id=f"{EVENT}{self.id}")


def holders(policy: PolicySet, right: str | None) -> list[str]:
    """Who holds `right` under people.yml, as the engine reads it (core.policy `holders`)."""
    return policy.holders(right)


def check(policy: PolicySet, actor: str, ref: str, text: str, ledger: Ledger,
          control_issue: str | None) -> tuple[str, str]:
    """(the word, as the engine names it, the issue's key) for a word `actor` (their id on the board) gives on the
    issue `ref`, or Refused in the words the page shows. Nothing is kept here."""
    ref = (ref or "").strip().upper()
    text = (text or "").strip()
    if not _KEY.fullmatch(ref):
        raise Refused(f"{ref or 'That'} is no issue key. Name the issue as your board does, such as WX-7.")
    if not text or len(text) > MAX_TEXT:
        raise Refused("Say one word, with a short note if you like.")
    on_control = bool(control_issue) and ref == str(control_issue).upper()
    step = steps.step_row(ledger, ref)
    if step is not None:
        return _step_reply(policy, actor, ref, text, step, ledger), ref
    box = personal.of_issue(ref, getattr(policy, "boxes", ()) or ())
    said_box = personal.word(text) if box is not None else None
    if said_box is not None:
        return _box_word(policy, actor, ref, said_box, box, ledger), ref
    incident = incidents.said(text, ref, ledger, control_issue)
    if incident is not None:
        return _incident_word(policy, actor, ref, incident), ref
    cmd = commands.parse(text, policy.words)
    if cmd is not None and cmd.word == "widen" and ask_reply(ref, text, ledger) is not None:
        cmd = None                  # a reply an open ask offers: its answer, as asks `track` takes it on the board
    elif cmd is not None and cmd.word == "widen" and not engine.widening(
            Event("board", "issue.comment", datetime.now(timezone.utc), ref, Actor(actor, actor), {"text": text}),
            cmd, policy, ledger):
        raise Refused(f"`widen` answers the merge check's consent ask, and none waits on {ref}: nothing was recorded.")
    lever = None if cmd is not None else control.parse(text)
    answer = None if cmd is not None or lever is not None else ask_reply(ref, text, ledger)
    row = ledger.get(f"board:{ref}")
    ends = phases.answer(row, text, policy, ledger) if cmd is None and lever is None and answer is None and \
        row is not None and row.kind == "request" else None
    if cmd is None and lever is None and answer is None and ends is None:
        raise Refused(f"`{text.splitlines()[0][:60]}` is no word Mandately reads. Say release, go, ship or hold, a "
                      "word that ends the phase the issue is in, or a word for the control issue.")
    if lever is not None and not on_control:
        where = f"your control issue, {control_issue}" if control_issue else \
            "your control issue, and your rules name none (connections.yml, the board's `control`)"
        raise Refused(f"`{lever.said}` counts only on {where}.")
    if not on_control and ledger.get(f"board:{ref}") is None:
        raise Refused(f"Mandately has not read {ref} on your board yet, so its class is not known. Say it after the "
                      "next pass, or on the board.")
    who = policy.person(actor)
    if policy.is_agent(who):
        raise Refused(f"{who} is an agent's account. Only a person gives a word here.")
    if answer is not None:
        said, asked = answer[0], list(answer[1].data.get("who") or [])
        if who not in asked and not (answer[1].data.get("asked_by") and asks.may_reply(policy, answer[1], who)):
            raise NoRight(f"`{said}` answers an ask put to {and_list(asked) if asked else 'nobody'}, so nothing was "
                          f"recorded. {and_list(asked) if asked else 'Nobody'} may say it.")
        return said, ref
    if ends is not None:
        book, phase, said = ends
        ok, whose = phases.may_answer(policy, book, phase, row.impact or policy.default_class, actor, True)
        if not ok:
            right = policy.is_right(whose)
            held = holders(policy, whose) if right else []
            named = "the owner" if whose == "owner" else f"whoever holds `{whose}`" if right else f"the {whose}"
            raise NoRight(f"`{said}` ends {phase.replace('_', ' ')} on the word of {named}, so nothing was recorded."
                          + (f" {and_list(held)} may say it." if held else ""))
        return said, ref
    if cmd is not None:
        said, right = cmd.word, cmd.right
    else:
        said, right = lever.said, "owner" if lever.lever == "quiet" else control.right(lever)
    ok = policy.has_role(who, right)
    if not ok:
        held = holders(policy, right)
        right = policy.right(right)
        why = "is the owner's answer" if right == "owner" else f"needs `{right}` in people.yml, and you hold none" \
            if right else "is for anyone people.yml names, and it does not name you"
        who_may = f"{and_list(held)} may say it" + (", as the owner in people.yml" if right == "owner" else "") \
            if held else "Nobody may say it yet: people.yml gives it to no one"
        raise NoRight(f"`{said}` {why}, so nothing was recorded. {who_may}.")
    if cmd is not None and cmd.word == "draft":     # core.dispatch `drafts`: a request, once, before its release
        why = plans.undraftable(row, policy, ledger) if row is not None else f"{ref} is no request."
        if why:
            raise Refused(f"{why} Nothing was recorded.")
        if any(s.ref == ref and (c := commands.parse(s.text, policy.words)) is not None and c.word == "draft"
               for _, s in waiting(ledger)):
            raise Refused(f"A draft on {ref} waits for the next pass already. Mandately records it then.")
    return said, ref


def _step_reply(policy: PolicySet, actor: str, ref: str, text: str, row, ledger: Ledger) -> str:
    """The reply word a step's own person gives on the page for an open step with no command, else Refused."""
    reply = str(row.data.get("reply") or "done")
    if row.closed is not None:
        raise Refused(f"{ref} is closed already, so nothing was recorded.")
    if row.data.get("command"):
        raise Refused(f"{ref} has a command, so it closes from `mand runner steps` on your own machine, which runs it. "
                      "This page runs no command. Nothing was recorded.")
    whose, who = steps.owner(policy, row), policy.person(actor)
    if whose != who:
        raise NoRight(f"{ref} is a step for {whose or 'nobody yet'}, so nothing was recorded. Only they can say "
                      f"{reply} on it.")
    if steps.result(row, text) != "ok":
        raise Refused(f"{ref} closes with `{reply}`. Say {reply} once you have done it.")
    if steps.lacks(row.data.get("expected"), text):     # the page carries no output to check (STK-4126)
        raise Refused(f"{ref} closes when what you did shows `{row.data['expected']}`. Reply {reply} on the board "
                      "with that output. Nothing was recorded.")
    if any(s.ref == ref for _, s in waiting(ledger)):
        raise Refused(f"You said {reply} on {ref} already. Mandately records it on its next pass.")
    return reply


def _incident_word(policy: PolicySet, actor: str, ref: str, said: tuple[str, str | None]) -> str:
    """A person's word on an incident (core.incidents `said`: a note, triaged, resolved, closed, a fix, or opening one
    on the control issue), taken from a person who holds `prod`, as core.incidents `heard` takes it on the pass."""
    word, why = said
    who = policy.person(actor)
    if policy.is_agent(who):
        raise Refused(f"{who} is an agent's account. Only a person gives a word here.")
    if not policy.has_role(who, incidents.PROD):
        held = holders(policy, incidents.PROD)
        raise NoRight(f"`{word}` on an incident needs `{incidents.PROD}` in people.yml, and you hold none, so nothing "
                      f"was recorded. {and_list(held) if held else 'Nobody'} may say it.")
    if why:
        raise Refused(f"{why} Nothing was recorded.")
    return word


def _box_word(policy: PolicySet, actor: str, ref: str, said: tuple[str, int | None], box, ledger: Ledger) -> str:
    """`up` or `down` on a person's own box's issue (core.personal, Agents > Runner's Stop, STK-3728): taken from the
    box's person, a person who holds `box` and the owner, as core.personal `track` takes it on the pass."""
    word = "up" if said[0] == personal.UP else "down"
    if ledger.get(f"board:{ref}") is None:
        raise Refused(f"Mandately has not read {ref} on your board yet, so `{word}` would change nothing. Say it after "
                      "the next pass, or on the board.")
    who = policy.person(actor)
    if policy.is_agent(who):
        raise Refused(f"{who} is an agent's account. Only a person gives a word here.")
    if who != box.person and not policy.has_role(who, personal.RIGHT) and not policy.has_role(who, "owner"):
        may = list(dict.fromkeys([*([] if box.host else [box.person]), *holders(policy, personal.RIGHT)]))
        raise NoRight(f"`{word}` on {box.whose} is for {'' if box.host else f'{box.person}, '}the owner or whoever "
                      f"holds `{personal.RIGHT}` in people.yml, so nothing was recorded. {and_list(may)} may say it.")
    if said[0] == personal.UP and said[1] == 0:
        raise Refused(f"Say how many hours, 1 to {personal.most_hours(box)}, such as `up 4`. Nothing was recorded.")
    return word


def ask_reply(ref: str, text: str, ledger: Ledger) -> tuple[str, object] | None:
    """(the reply, the ask's row) an open ask on the issue `ref` takes from `text`, as the watch's pass closes it with
    the same reply on the board: an agent's ask, the reply its first line takes (core.asks `takes`; asks `track` closes
    it); an exception's ask with its own replies, such as rework's `zoom` and `ok` or a shift's `ok` (core.zoom
    `reply`; zoom `track` closes it); the `drop` of a check's ask about unserved outcome items (core.checks `reply`;
    checks `answers` closes it); a server's incident ask, its `reset`, `start` or `wait` (core.incidents `reply`;
    incidents `track` closes it); any other open ask asked on `ref` (asks `own_issue`), one of the replies it offers
    as the rules that raised it gave them (its row's `offers`, core.asks `kept`), such as a time limit's `continue`,
    `park` or `cancel` (lifecycle.yml `ask_replies`, asks `_limit_reply` closes it) or the agents ask's `done` and
    `keep`, so an ask a team adds in its rules is answered on the page and by a person's deputy (core.deputies `judge`)
    with no code of its own (STK-4983: a deputy's `continue` was read as no word). A command word an ask offers
    (`release`, `go STK-1`, `ship all`, `appetite <n>`) is left to core.commands, which reads it for every caller.
    Else None."""
    line = text.strip().splitlines()[0] if text.strip() else ""
    for row in asks.asked(ref, ledger):
        if row.closed is None and row.state == "open":
            reply = next((r for r in row.data.get("replies") or [] if asks.takes(line, r)), None)
            if reply is not None:
                return reply, row
    for row in sorted(asks.waiting(ref, ledger), key=lambda r: (r.opened, r.id)):
        reply = zoom.reply(row, text) or checks.reply(row, text, ledger) or incidents.reply(row, text)
        if reply is not None:
            return reply, row
    for row in sorted(ledger.rows(kind="ask", open_only=True), key=lambda r: (r.opened, r.id)):
        if row.closed is not None or row.state != "open" or asks.own_issue(row) != ref:
            continue                            # read where it was asked (asks `own_issue`), as its closer reads it
        reply = next((r for r in offered(row) if asks.takes(line, r)), None)
        if reply is not None:
            return reply, row
    return None


def offered(row: Row) -> list[str]:
    """The replies the ask `row` offers that are no command word: its row's `offers` (core.asks `kept`), else, on a row
    kept before them, its own `replies` or its time limit's (core.timeouts `mark`)."""
    said = row.data.get("offers") or row.data.get("replies") or (row.data.get("timeout") or {}).get("replies") or []
    return [r for r in said if commands.parse(r) is None and commands.near_miss(r) is None]


def say(ledger: Ledger, actor: str, name: str, ref: str, text: str, at: datetime | None = None) -> Said:
    """Keep a word given on the page until the next pass of the watch reads it. Call `check` first."""
    at = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    s = Said(secrets.token_hex(8), ref.strip().upper(), text.strip(), actor, name or actor, at)
    ledger.set_mark(f"{MARK}{at.isoformat()}:{s.id}", s.json())
    return s


def event(s: Said, policy: PolicySet, ledger: Ledger) -> Event | None:
    """The event the watch's pass reads for a word given on the page: the comment the same word on the board gives
    (`Said.event`), or, for a step's reply word, the `step.closed` its board connection gives (result `ok`). None for
    a step reply that no longer holds: the step closed, has a command, or is no longer the speaker's."""
    row = steps.step_row(ledger, s.ref)
    if row is None:
        return s.event()
    if row.closed is not None or row.data.get("command") or steps.owner(policy, row) != policy.person(s.actor) \
            or steps.result(row, s.text) != "ok" or steps.lacks(row.data.get("expected"), s.text):
        return None
    return Event("board", "step.closed", s.at, s.ref, Actor(s.actor, s.name, "person"),
                 {"step_id": s.ref, "request": row.data.get("request"), "result": "ok", "said_in": SAID_IN},
                 id=f"{EVENT}{s.id}")


def events(said: list[tuple[str, Said]], policy: PolicySet, ledger: Ledger) -> list[Event]:
    """The events of the words that wait (`waiting`), for the pass: a step closed by the first reply given for it."""
    out, closed = [], set()
    for _, s in said:
        e = event(s, policy, ledger)
        if e is None or (e.kind == "step.closed" and e.ref in closed):
            continue
        closed |= {e.ref} if e.kind == "step.closed" else set()
        out.append(e)
    return out


def answered(e: Event, ledger: Ledger) -> bool:
    """A step's reply given on the page whose step an earlier event of the same pass closed (its board reply): it
    closes nothing more, so the pass records it no more."""
    if e.kind != "step.closed" or e.data.get("said_in") != SAID_IN:
        return False
    row = steps.step_row(ledger, e.ref)
    return row is not None and row.closed is not None


def waiting(ledger: Ledger, until: datetime | None = None) -> list[tuple[str, Said]]:
    """(the mark, the word) for each word given on the page that waits for a pass, oldest first; with `until`, only
    those given by then."""
    out = []
    for name, raw in sorted(ledger.marks(MARK).items()):
        try:
            s = Said.read(raw)
        except (ValueError, KeyError, TypeError):
            ledger.set_mark(name, None)         # nothing a person could act on: dropped
            continue
        if until is None or s.at <= until:
            out.append((name, s))
    return out


def taken(ledger: Ledger, marks: list[str]) -> None:
    """Drop the marks of the words a pass recorded."""
    for name in marks:
        ledger.set_mark(name, None)


def came_from(t: Transition) -> str:
    """Where a word on the ledger was given: `ui` on the stack's page, else `board`."""
    return "ui" if t.data.get(VIA) == SAID_IN else "board"


def _closes_step(t: Transition, ledger: Ledger) -> Row | None:
    """The step row a word given on the page closed with this transition, else None (an ask's reply, a route)."""
    if t.data.get(VIA) != SAID_IN or BASE in t.data:       # a page word's own transition, not a record made of it
        return None
    row = ledger.get(t.row_id)
    return row if row is not None and row.kind == "step" and row.closed == t.at and t.from_state != t.to_state \
        else None


def _is_word(t: Transition, ledger: Ledger) -> bool:
    if t.actor_type != "person" or t.rule in _BOOKKEEPING or forwarded(t):      # most transitions: no row read
        return False
    return t.rule.startswith(("command.", "control.", "step.", phases.ANSWER)) or _closes_step(t, ledger) is not None


def _word(t: Transition, ledger: Ledger) -> str:
    """The word a transition records: its rule's (`command.release`, `step.not_now`, an answer's
    `answer.change.design.ok`), or a step's reply word."""
    if t.rule.startswith(phases.ANSWER):
        return t.rule.rsplit(".", 1)[1].replace("_", " ")
    if t.rule.startswith(("command.", "control.", "step.")):
        return t.rule.split(".", 1)[1].replace("_", " ")
    row = _closes_step(t, ledger)
    return str((row.data.get("reply") if row is not None else None) or "done")


def trail(ledger: Ledger, now: datetime, days: int = 14, limit: int = 50, history: Ledger | None = None) -> list[dict]:
    """The words on the ledger in the last `days`, newest first, at most `limit`: those that wait for the next pass,
    then each one recorded, once per word (a `hold` on the control issue is the engine's and the lever's). Each says who
    said it, on which issue, when, where it came from, and what the rules made of it. `history`, where the recorded
    ones are read: the page's snapshot of the ledger (core.reads), whose two weeks of transitions are in memory, not
    fetched again on each call (36,895 on the stack, STK-4288), as of the page's last re-read; else `ledger`. Those
    that wait are the ledger's own."""
    history = ledger if history is None else history
    out = [{"id": f"{EVENT}{s.id}", "at": s.at.isoformat(), "who": s.actor, "name": s.name, "issue": s.ref,
            "word": s.text.splitlines()[0], "from": "ui", "waiting": True, "verdict": None, "reason": ""}
           for _, s in reversed(waiting(ledger))]
    seen: dict[str, dict] = {}
    for t in history.transitions(since=now - timedelta(days=days)):
        if not _is_word(t, history):
            continue
        base = base_of(t)
        word = _word(t, history)
        entry = {"id": base, "at": t.at.isoformat(), "who": t.actor, "name": t.actor,
                 "issue": t.row_id.split(":", 1)[1] if t.row_id.startswith("board:") else t.row_id, "word": word,
                 "from": came_from(t), "waiting": False, "verdict": t.verdict, "reason": t.reason}
        seen[base] = entry if base not in seen or t.rule.startswith("control.") else seen[base]
    recorded = sorted(seen.values(), key=lambda e: e["at"], reverse=True)
    return (out + recorded)[:limit]
