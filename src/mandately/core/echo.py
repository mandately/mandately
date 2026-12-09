# SPDX-License-Identifier: BUSL-1.1
"""A word said for other issues, echoed on each of them (STK-3235), and a word given on the stack's page, echoed on its
issue (STK-4058), so the agents' tools read both as the watch does.

A word may name the issues it is for (`release WX-2 WX-3`, core.commands `targets`), said on any issue. The watch copies
it to each issue it names (core.engine `_for`, `_forward`). The agents' tools replay the board instead of the watch's
ledger (core.brief `read`), and the board offers no way to find a word said elsewhere for an issue: they read an issue,
its ancestors and the control issue only. So the watch says it on each issue it names.

1. In each pass, a person's word the engine took (`proceed`) and copied to an issue it names, said on an issue that is
   neither the control issue nor that issue, is heard (`heard`).
2. With every board write on, outside the watch week, the pass posts ONE comment on each named issue (`post`): the word,
   who said it, and where (the issue and the comment's event id), in the shape `TEXT` gives. It mentions nobody, and the
   Multica connection suppresses every agent, so it wakes nobody. It is posted once per (comment, named issue) and
   recorded on that issue's row (`ECHOED`), so a later pass posts nothing again. With the writes off, or in the watch
   week, nothing is posted and nothing waits; an echo the board refused waits as a ledger mark (`PENDING`) and is tried
   again on each later pass.
3. The watch never takes the echo as a word: its first line is no command (core.commands `parse`), and it comes from
   the account the watch posts as, which people.yml lists under `agents`, whose words the engine refuses.
4. In a replay of the board (core.brief `replay`), the echo records the word on the issue it is on as the watch recorded
   it (`replayed`): the same rule and verdict, the person it names as the speaker, at the original comment's time, under
   the event id the watch's copy has, so it is never counted twice. It counts only from that account, unedited, on the
   issue it names, for a person who holds the word's right. The same text from a person or another agent counts for
   nothing. A `hold` echoed for a later comment than a `release` reads as on hold, as core.engine `held` reads it.

A word given on the stack's page (core.words) is on the watch's ledger alone: the page posts nothing on the board
(UI12), and an agent's run has no ledger, so the replay never heard it (STK-4049, STK-3064: `plan` refused work released
on the page until someone said `release` on the board). So the pass that records a page word the engine did not refuse
echoes it on the issue it was given on, the control issue included, in the same shape with `the page` (`PAGE`) where
the issue would be and its own event id (`ui:<id>`) as the comment: every word the page takes, a command, a reply to an
ask, a word that ends a phase or a lever word, as its first line, and the rest of what was given, its note or the
consent block and values a confirmed draft carries (core.plans `confirm_text`), quoted below it (`FULL`), where no
reader takes it for a heading. Posted, recorded and retried as in 2. The replay reads
that echo as the page word itself (`unfolded`): the comment the word stands for, by the person, at the time they gave
it, under its own event id, through everything the replay does with a comment, so a release, a hold, an ask's reply and
a lever count as the watch counted them, and a replay that holds the word already (core.brief `page_words`) records it
once. A page word that names other issues is echoed on each of them as well (1). A page word's `release` posts no
answer on the board, so its echo carries what it bound on each issue it released, naming it, as the answer to a
release said on the board does (core.intake `bound_text`), and a replay keeps the block it bound past a later edit of
the description (core.brief `dated`, STK-4144). Not echoed: a step's reply word, which
the watch reads as the step's `step.closed` and no comment gives, and a word whose first line holds a backtick, which
the shape cannot carry.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from mandately.core import commands
from mandately.core.events import Actor, Event
from mandately.core.ledger import FORWARDED, Ledger, Transition, base_of, copy_for
from mandately.core.policy import PolicySet

BOT = Actor("mandately", "Mandately", "bot")
ECHOED = "echo.posted"          # the echo posted on the named issue's row, once per (comment, named issue)
PENDING = "echo:"               # a mark per echo the board refused: `echo:<event>#for:<key>` -> the echo, as JSON
SUFFIX = "#echo:"               # the echo's transition: `<event>#echo:<key>`
PAGE = "the page"               # where a word given on the stack's page was said, in the echo's text
TEXT = ("Said on {on} for {key}: `{word}`, by {by} at {at} (comment {comment}).\n"
        "It counts here as if it was said here. Mandately posts it so that the agents' tools, which read the board, "
        "read it too.")
FULL = "In full, as given on the page:"     # before the quoted rest of a page word of more than one line
LINE = re.compile(r"^Said on (?P<on>[A-Za-z][A-Za-z0-9_]*-\d+|the page) for (?P<key>[A-Za-z][A-Za-z0-9_]*-\d+): "
                  r"`(?P<word>[^`]+)`, by (?P<by>\S+) at (?P<at>\S+) \(comment (?P<comment>[^\s()]+)\)\.$")


@dataclass(frozen=True)
class Echo:
    key: str            # the issue it is said for, and posted on
    on: str             # the issue the word was said on, or PAGE
    word: str           # the command (core.commands COMMANDS), never a team's own word for it; on PAGE, the first
    #                     line of the word as it was given
    by: str             # the person who said it, as the rules name them
    at: datetime        # when they said it
    comment: str        # the event id of the comment they said it in
    rest: str = ""      # on PAGE, what was given after its first line
    bound: str = ""     # a page word's `release`: what it bound on each issue it released (core.intake `bound_text`)

    def text(self) -> str:
        quoted = "\n".join(f"> {ln}" if ln.strip() else ">" for ln in self.rest.splitlines())
        return TEXT.format(on=self.on, key=self.key, word=self.word, by=self.by, at=self.at.isoformat(),
                           comment=self.comment) + (f"\n\n{FULL}\n{quoted}" if quoted else "") + \
            (f"\n\n{self.bound}" if self.bound else "")

    def mark(self) -> str:
        return f"{PENDING}{self.comment}{FORWARDED}{self.key}"

    def event(self) -> str:
        return f"{self.comment}{SUFFIX}{self.key}"

    def said(self) -> Event:
        """The comment a page word stands for (core.words `Said.event`): the word, by the person, at the time they gave
        it, under its own event id."""
        from mandately.core import words            # it reads the engine and the asks
        return Event("board", "issue.comment", self.at, self.key, Actor(self.by, self.by, "person"),
                     {"text": "\n".join(filter(None, (self.word, self.rest))), "edited": False,
                      "said_in": words.SAID_IN}, id=self.comment)


def heard(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger,
          control: str | None = None) -> list[Echo]:
    """The echoes a recorded word needs: for a word given on the stack's page that the watch did not refuse (the
    engine, or a lever's own record, core.control), one on the issue it was given on; and one for each issue it names
    that the engine copied it to, when a person said it on a board issue that is neither the control issue `control`
    nor that issue, and the engine took it."""
    if t is None or event.source != "board" or event.kind != "issue.comment" or t.actor_type != "person" \
            or policy.is_agent(t.actor):
        return []
    on = str(event.ref).upper()
    given = str(event.data.get("text", "")).strip().splitlines() or [""]
    first, rest = given[0].strip(), "\n".join(given[1:]).rstrip()
    refused = t.verdict == "refuse" or any(x.verdict == "refuse" and base_of(x) == str(event.id)
                                           for x in ledger.transitions(t.row_id))    # a lever's own record, too
    page = _on_page(event)
    bound = _bound(event, t, policy, ledger) if page and not refused else {}
    out = [Echo(on, PAGE, first, t.actor, t.at, str(event.id), rest, "\n\n".join(bound.values()))] \
        if page and not refused and first and "`" not in first else []
    cmd = commands.parse(str(event.data.get("text", "")), policy.words)
    if cmd is None or t.verdict != "proceed" or not t.rule.startswith("command.") or on == (control or "").upper():
        return out
    for key in dict.fromkeys(k.upper() for k in cmd.targets):
        copy = copy_for(str(event.id), key)[0]
        if key != on and any(x.event == copy for x in ledger.transitions(f"board:{key}")):
            out.append(Echo(key, on, cmd.word, t.actor, t.at, str(event.id), bound=bound.get(key, "")))
    return out


def _bound(event: Event, t: Transition, policy: PolicySet, ledger: Ledger) -> dict[str, str]:
    """What a page word's `release` bound on each issue it released (core.intake `released_by`), by key, as the answer
    to a release on the board says it, naming the issue (core.intake `bound_text`): its echo carries it, as the page
    posts nothing on the board, so a replay of the board keeps a released issue's description block past a later edit
    (core.brief `dated`). Before, the brief dropped it (STK-4144); the control plane posted the bound block on every
    release (cp/intake.py:1175)."""
    from mandately.core import intake           # it reads the engine, which reads this module through core.words
    row = ledger.get(t.row_id)
    if row is None:
        return {}
    return {r.id.removeprefix("board:").upper(): intake.bound_text(r.consent, r.id.removeprefix("board:"))
            for r in intake.released_by(event, t, row, policy, ledger)}


def _on_page(event: Event) -> bool:
    """Was `event` a word given on the stack's page (core.words: said in `ui`, under its own `ui:<id>`)?"""
    from mandately.core import words
    return event.data.get("said_in") == words.SAID_IN and str(event.id or "").startswith(words.EVENT)


def post(echoes: list[Echo], board, ledger: Ledger, now: datetime) -> list[str]:
    """Post this pass's echoes and those an earlier pass could not, each once, through the board's `comment`; each
    posted one recorded on its issue's row. What the board refused, as "<issue>: <why>", kept to try again."""
    waiting = {m: _load(v) for m, v in ledger.marks(PENDING).items()}
    for m in [m for m, e in waiting.items() if e is None]:
        ledger.set_mark(m, None)                # a mark this module cannot read: nothing to post
    todo = {e.mark(): e for e in [*(e for e in waiting.values() if e is not None), *echoes]}
    failed = []
    for m, e in todo.items():
        rid = f"board:{e.key}"
        row = ledger.get(rid)
        if row is None or any(x.event == e.event() for x in ledger.transitions(rid)):
            if m in waiting:                    # gone, or posted already: it waits no more
                ledger.set_mark(m, None)
            continue
        try:
            board.comment(e.key, e.text())
        except NotImplementedError:
            return failed                       # this board cannot write: nothing waits
        except Exception as err:  # noqa: BLE001 - a post the board refused is tried again on the next pass
            ledger.set_mark(m, _dump(e))
            failed.append(f"{e.key}: the `{e.word}` said for it on {e.on}: {err}")
            continue
        ledger.record(Transition(rid, now, row.state, BOT.id, BOT.type, from_state=row.state, event=e.event(),
                                 verdict="record", rule=ECHOED,
                                 reason=f"Said on {e.key}: the `{e.word}` {e.by} " +
                                 ("gave on the page." if e.on == PAGE else f"said for it on {e.on}.")))
        if m in waiting:
            ledger.set_mark(m, None)
    return failed


def _dump(e: Echo) -> str:
    return json.dumps({"key": e.key, "on": e.on, "word": e.word, "by": e.by, "at": e.at.isoformat(),
                       "comment": e.comment, "rest": e.rest, "bound": e.bound})


def _load(value: str | None) -> Echo | None:
    try:
        d = json.loads(value or "")
        return Echo(d["key"], d["on"], d["word"], d["by"], datetime.fromisoformat(d["at"]), d["comment"],
                    str(d.get("rest") or ""), str(d.get("bound") or ""))
    except (ValueError, KeyError, TypeError):
        return None


# --- the replay of the board (the agents' tools) --------------------------------------------------------------------
def posted(event: Event, policy: PolicySet) -> Echo | None:
    """The echo the watch posted (`post`), when `event` is that comment: not edited, by the account the watch posts as
    (a board member people.yml lists under `agents`, as core.delegation `posted` reads it), its first line in the shape
    `TEXT` gives, for the issue it is on, a command word, or, said on PAGE, under a page word's own event id, with the
    rest quoted after `FULL`. None for anything else: the same text from a person or an agent counts for nothing."""
    from mandately.core import words
    if event.kind != "issue.comment" or event.data.get("edited") or event.actor.type != "person" \
            or not policy.is_agent(event.actor.id):
        return None
    lines = [ln.strip() for ln in str(event.data.get("text") or "").splitlines() if ln.strip()]
    m = LINE.match(lines[0]) if lines else None
    page = m is not None and m.group("on") == PAGE
    if m is None or m.group("key").upper() != str(event.ref).upper() or \
            not (m.group("comment").startswith(words.EVENT) if page else m.group("word") in commands.COMMANDS):
        return None
    try:
        at = datetime.fromisoformat(m.group("at"))
    except ValueError:
        return None
    return Echo(m.group("key").upper(), PAGE if page else m.group("on").upper(), m.group("word"), m.group("by"), at,
                m.group("comment"), _rest(str(event.data.get("text") or "")) if page else "")


def _rest(text: str) -> str:
    """The rest of a page word its echo quotes after `FULL`, unquoted; "" with none."""
    lines = text.splitlines()
    at = next((i for i, ln in enumerate(lines) if ln.strip() == FULL), None)
    out = []
    for ln in lines[at + 1:] if at is not None else ():
        if not ln.startswith(">"):
            break
        out.append(ln[2:] if ln.startswith("> ") else ln[1:])
    return "\n".join(out).rstrip()


def unfolded(events: Iterable[Event], policy: PolicySet) -> list[Event]:
    """`events` with, for each echo of a page word among them (`posted` on PAGE), the comment the word stands for
    (`Echo.said`), in time order, so a replay records the word as the watch recorded it, through all it does with a
    comment. A word whose event id `events` holds already (core.brief `page_words`, from the watch's ledger) is not
    added again."""
    events = list(events)
    have = {e.id for e in events if e.id}
    more = []
    for e in events:
        said = posted(e, policy)
        if said is not None and said.on == PAGE and said.comment not in have:
            have.add(said.comment)
            more.append(said.said())
    return sorted([*events, *more], key=lambda e: e.at) if more else events


def _may(by: str, word: str, policy: PolicySet) -> bool:
    """May the person `by` say `word`, as the engine reads it (core.engine `decide`)? A person, never an agent, who
    holds its right (core.policy `has_role`: `hold` anyone people.yml names while it names no `hold`)."""
    return not policy.is_agent(by) and policy.has_role(by, commands.COMMANDS[word])


def replayed(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger) -> None:
    """In a replay of the board (core.brief `replay`, what the agents' tools read): record the word an echo carries on
    the issue it is on, as the watch's copy (core.engine `_forward`): the same rule, `proceed`, the person as speaker,
    at the time they said it, under the copy's event id, so a replay that holds the comment itself counts it once.
    Nothing for an event recorded already, for anything `posted` refuses, for a page word's echo, which `unfolded`
    reads, or for a person who lacks the word's right."""
    e = posted(event, policy) if t is not None else None
    row = ledger.get(t.row_id) if e is not None and e.on != PAGE else None
    if row is None or not _may(e.by, e.word, policy):
        return
    eid, data = copy_for(e.comment, e.key)
    if any(x.event == eid for x in ledger.transitions(row.id)):
        return
    ledger.record(Transition(row_id=row.id, at=e.at, to_state=row.state, from_state=row.state, actor=e.by,
                             actor_type="person", event=eid, verdict="proceed", rule=f"command.{e.word}",
                             reason=f"{e.by} said `{e.word}` (said on {e.on}, echoed by the watch)", agrees=None,
                             data=data))
