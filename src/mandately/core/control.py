# SPDX-License-Identifier: BUSL-1.1
"""The control issue: one board issue where a person steers the running system with a word (STK-2682).

connections.yml names it in the board's section (`control: WX-1`). Without one there are no levers and nothing here
changes anything. A word counts only on that issue, and only on a comment's first line, as a command does
(core.commands): the word alone, a note after a colon or a spaced hyphen, or on the lines below. Said anywhere else,
these words are no command.

The levers, and the words that move them:

- hold: `hold` stops agents getting new work (core.dispatch gives no item to any agent), until `release`. Asks, intake,
  timeouts and the merge check go on. These are the engine's commands (`command.hold`, `command.release`); the lever
  is the `control.hold` or `control.release` this module records beside one said on the control issue itself. A word
  that names issues (`release WX-7`) acts on those issues only and never moves the lever, nor does a copy of a word
  said on another issue for this one. A team's own word for either (lifecycle.yml `words:`, such as `freeze: hold`)
  counts as it, and wins over a lever word of the same spelling: a team whose `words` make `pause` its `hold` keeps it.
- the mode: `pause` lets only expedite work start (core.dispatch gives an item only to a request whose class is
  `expedite`, KEEPS), and `stop` lets nothing start, expedite included, until `resume`. `pause until HH:MM` pauses until
  that time of day in the team's time zone (people.yml `timezone`, else the machine's), the next one after the word, and
  lifts itself then: the pass that finds it ran out records its `control.resume` (`expire`), so every reader reads the
  ledger as recorded. With the board's dispatch writes on, each pass also cancels, once, every run the board has queued
  and not started that may not start now (`cancel_runs`, the board's `queued_runs` and `cancel_run`, its `runs`
  capability): under `pause` a run whose issue is not expedite, under `stop` every one. Runs already going finish their
  turn; work given under the pause stops at its next wake-up, which is a queued run. A cancelled run is started again
  (`rerun`) once it may start, at `resume` or a `pause` after a `stop` for expedite work, by the one rule for every
  run Mandately stops (`again`): not while a `hold` stands on it, and never once its issue closed or its agent ran
  there since. Each cancel and each run started again is one transition on the control issue's row (`control.cancel`,
  `control.rerun`, verdict record; the event id `control:cancel:<issue>/<run>@<the word's event id>`, and the same with
  `rerun`), so a run is cancelled once for each `pause` or `stop`, however many passes see it queued.
- capacity: `capacity <role> <n>` gives the role `n` items at once in place of its `capacity` (core.roles), 0 or more;
  0 gives it none. `capacity <role>` alone goes back to the role's file. A role is named as its register names it, by
  its file's name, or by the agent that acts as it. A role the register lacks, or one that takes no items, is refused.
- watch: `watch` goes back to the watch week: each pass of the watch posts nothing (core.watch), as if every
  connection's writes were off, and `mand brief` stays silent. `rules on` goes back to what connections.yml says, and
  never turns on a connection whose `writes` is not `true` there: the file stays the ceiling.
- adopt: `adopt` is the owner's word that a running team adopts Mandately (core.adoption, STK-3285): the next pass
  records the adoption once, so counts and time limits start there, and the writes connections.yml turns on go on. A
  second `adopt` stands and changes nothing. `mand adopt --preview` shows first what that pass would do.
- shift: `shift` starts the shift (core.shift): admission takes the kinds of work in shift.yml's `starts_first` first
  (defects and risks without the file), behind the classes in its `keeps`, until `shift end`. `shift end` also ends
  every shift the rules raised that stands, and what raised one does not raise it again (STK-2762).
- the quiet period: `project` or `debt` is the owner's answer to the quiet period's ask (core.shift): the next
  project, or a push on debt. It closes that ask with the word (`ask.project`, `ask.debt`, core.asks) and moves no
  lever; starting the work stays a person's. Said while no ask waits for it, it is refused and changes nothing.
  `initiative`, the answer's word before STK-3055, reads as `project`, so an ask posted before then still closes.
- autogo: `autogo <level>` says which impact classes merge as classes.yml says (core.engine, which the merge check
  reads): each level is a row of classes.yml `levels`, a word and the classes it covers (the default pack's `off`, `D`
  and `D+C`), in any case and spacing. A class with `autogo_on_check` is covered only on its automated acceptance (the
  box check its issue asks for with metadata `verify` passed at the change's head, core.minter). A change of a class
  its level does not cover waits for a person's `go`, even when its row merges alone, on a review or inside its
  consent; one a person lands from their own session still needs none. `autogo` alone goes back to classes.yml.
- autoship: `autoship <level>` says which classes ship as classes.yml says (core.shipper), with the same levels. A
  deploy that carries a request of a class its level does not cover waits for a `ship` naming that request, given
  after its last change merged, as if its row said `ship: ship`. `autoship` alone goes back to classes.yml.
  Both are the control plane's words (its `tools/delegation.py`), whose levels were literals there (`AUTOGO`,
  `AUTOSHIP`, gate/gatekeeper.py `autogo_covers`); here they are rows (STK-3333). A class no level names is never
  covered, so while either word stands, its changes wait for a person's word whatever its row says. A lever only
  narrows what classes.yml lets through, never widens it: a covered class whose row waits for a word still waits.
  With no word said, the files alone decide. A level a word recorded that classes.yml no longer names covers nothing.
- the values (STK-3042 B50): `split <p>/<h>` sets selection.yml's `params.split` (product/harness, two whole numbers
  that make 100), `autorelease off`, or `autorelease` and the classes that start alone with a slash between them
  (`D/E` with the default pack's classes, core.policy `release_level`), its `params.autorelease`, and
  `pot <budget> <month>/<task>` (or one amount, for a budget with one cap) a budget's caps in prices.yml `caps`, each amount above 0 and at most
  POT_MAX, the task's no more than the month's. Each stands in place of the file's value from the next pass of the
  watch (`applied`, which the pass reads its rules through: admission, the release by delegation, the day's spend
  reading, the pot check of a plan's paid step), until the word alone (`split`, `autorelease`, `pot <budget>`) goes
  back to the file; the file itself is never changed. The control plane's words: its cp/steps/control.py kept `split`
  in its value `split`, and `pot` and `autorelease` in its value `delegation` (tools/delegation.py `parse`), each
  outranking its policy file until the next word. Its pots counted the paid steps it approved, and so does a budget
  with `counts: approved` here (core.spend, STK-3343): the word sets the caps the pot check reads. On any other budget
  it sets the caps the day's reading holds runs and bills to. A word for a budget prices.yml does not have, or a split
  or autorelease without a selection.yml, is refused.

Who may say them: `hold` as the engine says (a person who holds `hold`: the owner, or anyone people.yml names while it
names no `hold` role); `release`, `capacity`, `watch`, `rules on`, `adopt`, `shift`, `shift end`, `autogo`, `autoship`,
`split`, `autorelease` and `pot` a person who holds `release`; `pause`, `stop` and `resume` a person who holds the
right of the word's name, which is `release` while people.yml names no such role (core.policy `RIGHTS`; the control
plane's policy/people.json:11 gave each as a right of its own, STK-3318); `project` and `debt` the owner. Anyone else's
word, or one in an edited comment, is recorded as refused and changes nothing.

Each word is one transition on the control issue's row (a `hold` or `release` that stood has the engine's `command.*`
beside it; a refused one only that), its rule the lever's value: `control.hold`, `control.release`, `control.watch`,
`control.rules_on`, `control.adopt`, `control.shift`, `control.shift_end`, `control.project`, `control.debt`, `control.pause`,
`control.stop`, `control.resume`, `control.capacity` with the role's file and its number in the event id
(`<comment>#control:capacity:builder.md=3`; `=` alone goes back to the file), and `control.autogo` and
`control.autoship` with their level (`<comment>#control:autogo=D+C`; `=` alone goes back to classes.yml),
`control.split` and `control.autorelease` with their value (`<comment>#control:split=70/30`), and `control.pot` with the
budget and its month and task caps, either left empty when the budget has no such cap
(`<comment>#control:pot:agents=300/20`, `#control:pot:actions=12.5/`; `=` alone goes back to prices.yml). A `pause`
carries its end in the event id the same way, in UTC (`<comment>#control:pause=2026-11-16T17:00:00+00:00`; `=` alone
has none), and the `control.resume` its end records is the pause's event id and `#until`, said by Mandately at that
end. The reason says it in the glossary's words and is never read back, so its wording may change. A lever's value is
read from the ledger alone: its latest word that stood. The watch keeps the control issue's key as a mark (`MARK`), so
`mand health` finds the levers from the ledger too.

Without `control:` in connections.yml, the first `mand agents push` with the board's writes on makes the control
issue (`ensure`) with the tag `TAG` in its metadata, and every later pass finds it again by that tag (`find`): the file
still wins when it names one. Two tagged issues: the oldest is used and the push says so.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo

from mandately.adapters.base import PartlyFiled, offers
from mandately.core import asks, commands, schema, shift
from mandately.core.events import Actor, Event
from mandately.core.ledger import Ledger, Transition, forwarded, made_from
from mandately.core.policy import ALONE, PolicySet
from mandately.core.roles import Role, file_name

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")

SETTING = "control"             # the board's key in connections.yml
TAG = {"mandately": "control"}  # the metadata that marks the control issue the first push made, so it is found again
MARK = "control:issue"          # the ledger's mark: the control issue's key, set by each pass of the watch
RIGHT = "release"               # who may say capacity, watch, rules on, adopt, shift, shift end, autogo, autoship,
#                                 split, autorelease and pot; pause, stop and resume their own (`right`)
SUFFIX = "#control"             # a lever word's transition: the comment's event id and this
HOLD, RELEASE = "control.hold", "control.release"
WATCH, RULES_ON = "control.watch", "control.rules_on"
ADOPT = "control.adopt"         # the owner's word that a running team adopts Mandately (core.adoption)
CAPACITY = "control.capacity"
SHIFT, SHIFT_END = "control.shift", "control.shift_end"
PAUSE, STOP, RESUME = "control.pause", "control.stop", "control.resume"
CANCEL, RERUN = "control.cancel", "control.rerun"     # a queued run cancelled, and started again (bookkeeping)
KEEPS = ("expedite",)           # the classes a `pause` still starts (core.selection CLASSES)
BOT = Actor("mandately", "Mandately", "bot")    # who records a pause's end, a cancel and a run started again
ANSWERS = ("project", "debt")       # the owner's answers to the quiet period's ask (core.shift), read as words here
REPLIES = tuple(f"control.{a}" for a in ANSWERS)
AUTOGO, AUTOSHIP = "control.autogo", "control.autoship"
SPLIT, AUTORELEASE, POT = "control.split", "control.autorelease", "control.pot"     # the values (B50)
POT_MAX = 100000                # an amount above this is a typo (the control plane's delegation.parse bound)
_SHARE = re.compile(r"^(\d{1,3})\s*/\s*(\d{1,3})$")                                # `split 60/40`
_AMOUNT = re.compile(r"^\$?(\d{1,6}(?:\.\d{1,2})?)$")                              # `pot agents $300`
_NOTE = re.compile(r"^(?P<body>.*?)(?:\s*:\s*|\s+-\s+)(?P<note>.*)$")
_CAPACITY = re.compile(r"^(?P<role>.+?)(?:\s+(?P<n>[+-]?\d+(?:[.,]\d+)?))?$")
_UNTIL = re.compile(r"^until\s+(?P<at>\d{1,2}[:.]\d{2})(?!\d|[:.]\d)\s*(?P<rest>.*)$", re.I)  # `pause until 18:00`
# A lever word's record carries what it set in its data (STK-3335): capacity `file` and `n` (None: back to the file),
# autogo and autoship `level`, split and autorelease `value` ("" for both: back to the file), pot `budget` with `month`
# and `task` (neither: back to prices.yml), pause `until` ("" for no end); a cancelled run's and a run started again's
# `ref`, `run` and `word` (the pause's or stop's event id). Its event id is only what the dedupe needs.


Ending = "str | tuple[str, dict]"   # a lever word's event id ending, alone or with the values it sets (`track`)


@dataclass(frozen=True)
class Word:
    lever: str                  # capacity, watch, adopt, shift, quiet, autogo, autoship, split, autorelease, pot or mode
    said: str                   # the word as Mandately reads it: capacity, watch, rules on, adopt, shift, shift end,
    #                             project, debt, autogo, autoship, split, autorelease, pot, pause, stop, resume
    role: str = ""              # capacity: the role as typed; pot: the budget as typed
    n: str | None = None        # capacity: the number as typed; autogo, autoship, autorelease: the level as typed;
                                # split: the split; pot: the caps; None goes back to the file
    note: str = ""
    until: str = ""             # pause: the time of day as typed (`18:00`); "" for a pause with no end

    @property
    def rule(self) -> str:
        if self.lever in ("quiet", "mode"):
            return f"control.{self.said}"
        return {"watch": WATCH, "rules on": RULES_ON, "adopt": ADOPT, "shift": SHIFT, "shift end": SHIFT_END, "autogo": AUTOGO,
                "autoship": AUTOSHIP, "split": SPLIT, "autorelease": AUTORELEASE, "pot": POT}.get(self.said, CAPACITY)


def parse(text: str) -> Word | None:
    """The lever word a comment's first line carries, or None. `hold` and `release` are the engine's commands."""
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    m = commands._FIRST.match(lines[0].strip()) if lines else None
    if not m:
        return None
    word, raw = m.group("word").lower(), m.group("rest") or ""
    rest = commands._STRIP.sub("", raw).strip()
    until = _UNTIL.match(rest) if word == "pause" else None
    if until:                                       # its colon is the time's, never a note's
        tail = until.group("rest")
        if tail and not (tail.startswith(":") or tail.startswith("- ")):
            return None
        note = " ".join([tail[1:].strip(), *[ln.strip() for ln in lines[1:]]]).strip()
        return Word("mode", "pause", note=note, until=until.group("at").replace(".", ":"))
    split = _NOTE.match(rest)
    if rest.startswith(":") or rest.startswith("- "):
        body, note = "", rest[1:].strip()
    elif split:
        body, note = split.group("body").strip(), split.group("note").strip()
    else:
        body, note = rest, ""
    note = " ".join([note, *[ln.strip() for ln in lines[1:]]]).strip()
    if word == "watch" and not body:
        return Word("watch", "watch", note=note)
    if word == "rules" and body.lower() == "on":
        return Word("watch", "rules on", note=note)
    if word == "adopt" and not body:
        return Word("adopt", "adopt", note=note)
    if word == "shift" and body.lower() in ("", "end"):
        return Word("shift", f"shift {body.lower()}".strip(), note=note)
    if asks.replied(word) in ANSWERS and not body:
        return Word("quiet", asks.replied(word), note=note)
    if word in ("pause", "stop", "resume") and not body:
        return Word("mode", word, note=note)
    if word == "capacity" and (not raw or raw[0].isspace() or raw[0] == ":"):
        c = _CAPACITY.match(body)
        return Word("capacity", "capacity", c.group("role").strip() if c else "", c.group("n") if c else None, note)
    if word in ("autogo", "autoship", "split", "autorelease") and (not raw or raw[0].isspace() or raw[0] == ":"):
        return Word(word, word, n=body or None, note=note)
    if word == "pot" and (not raw or raw[0].isspace() or raw[0] == ":"):
        budget, _, caps = body.partition(" ")
        return Word("pot", "pot", budget.strip(), caps.strip() or None, note)
    return None


def level(typed: str | None, policy: PolicySet) -> str | None:
    """The level of classes.yml `levels` a word's value names, in any case and spacing, or None for any other."""
    v = re.sub(r"\s+", "", typed or "").lower()
    return next((w for w in policy.levels if w.lower() == v), None) if v else None


def _level_words(policy: PolicySet) -> dict[str, str]:
    """`autorelease`'s levels, as typed in any case -> as kept: `off`, and the classes that start alone (core.policy
    `release_level`)."""
    return {w.lower(): w for w in ("off", policy.release_level) if w}


@dataclass
class Levers:
    """What the control issue's words set, read from the ledger: at the files' values when nothing was said."""
    issue: str | None = None
    held: Transition | None = None              # the `hold` that stands, when the latest of hold and release is one
    capacity: dict[str, tuple[int, Transition]] = field(default_factory=dict)   # role file -> (n, the word), set ones
    watching: Transition | None = None          # the `watch` that stands, when the latest of watch and rules on is one
    back: bool = False                          # that `watch` came after a `rules on`: the header says Watch only
    adopted: Transition | None = None           # the first `adopt` that stood (core.adoption)
    shift: Transition | None = None             # a person's `shift` that stands, when the latest of shift and shift end
    shift_end: Transition | None = None         # the latest `shift end`: it ends every shift raised before it
    autogo: tuple[str, Transition] | None = None    # (its level, the word): an `autogo` with a level that stands
    autoship: tuple[str, Transition] | None = None  # (its level, the word): an `autoship` with a level that stands
    stopped: Transition | None = None           # the `pause` or `stop` that stands, when the latest of pause, stop and
    #                                             resume is one
    split: tuple[str, Transition] | None = None         # (the split, the word): a `split` with a value that stands
    autorelease: tuple[str, Transition] | None = None   # (off or the alone classes, the word): one that stands
    pots: dict[str, tuple[dict, Transition]] = field(default_factory=dict)  # budget -> ({month, task}, the word) set

    @property
    def mode(self) -> str:
        """run, pause or stop: what the latest of `pause`, `stop` and `resume` set."""
        return {PAUSE: "pause", STOP: "stop"}.get(self.stopped.rule, "run") if self.stopped else "run"

    @property
    def until(self) -> datetime | None:
        """When the `pause` that stands lifts itself; None for a pause with no end, a stop, or neither."""
        until = self.stopped.data.get("until") if self.stopped is not None and self.stopped.rule == PAUSE else None
        return datetime.fromisoformat(until) if until else None

    def may_start(self, klass: str | None) -> bool:
        """May work of class `klass` (core.selection's, None when not known) start now: always while running, only
        expedite under a pause, none under a stop."""
        return self.mode == "run" or (self.mode == "pause" and klass in KEEPS)

    def slots(self, role: Role) -> int:
        """How many items the role takes at once: its capacity word's, else its file's."""
        return self.capacity.get(file_name(role.name), (role.slots,))[0]

    def set_for(self, role: Role) -> bool:
        return file_name(role.name) in self.capacity

    def go_covers(self, klass: str, policy: PolicySet, accepted: bool = False) -> bool:
        """Does class `klass` merge as classes.yml says? Yes with no `autogo` standing; else only a class its level
        covers (classes.yml `levels`), a class with `autogo_on_check` only on its automated acceptance (`accepted`: its
        box check passed at the change's head, `on_check`)."""
        if self.autogo is None:
            return True
        return klass in policy.levels.get(self.autogo[0], ()) and (accepted or not on_check(klass, policy))

    def ship_covers(self, klass: str, policy: PolicySet) -> bool:
        """Does class `klass` ship as classes.yml says? Yes with no `autoship` standing; else only a class its level
        covers (classes.yml `levels`)."""
        return self.autoship is None or klass in policy.levels.get(self.autoship[0], ())

    @property
    def any(self) -> bool:
        return bool(self.held or self.capacity or self.watching or self.shift or self.autogo or self.autoship or
                    self.stopped or self.split or self.autorelease or self.pots)


def on_check(klass: str, policy: PolicySet) -> bool:
    """Is class `klass` covered by an `autogo` level only once its box check passed (classes.yml `autogo_on_check`)?"""
    c = policy.classes.get(klass)
    return c is not None and c.autogo_on_check


def levers(issue: str | None, ledger: Ledger) -> Levers:
    """The levers the control issue `issue` holds now: each one's latest word that stood (verdict proceed), read from
    its rule and data, never its reason or its event id."""
    out = Levers(issue)
    row = ledger.get(f"board:{issue}") if issue else None
    if row is None:
        return out
    hold = watch = said_shift = mode = on = None
    said: dict[str, tuple[int | None, Transition]] = {}
    auto: dict[str, Transition] = {}
    values: dict[str, Transition] = {}
    pots: dict[str, Transition] = {}
    for t in ledger.transitions(row.id):
        if t.verdict != "proceed" or forwarded(t):
            continue
        if t.rule == RULES_ON and (on is None or t.at < on):
            on = t.at                                # the first `rules on`
        if t.rule in (HOLD, RELEASE) and (hold is None or t.at >= hold.at):
            hold = t
        elif t.rule in (WATCH, RULES_ON) and (watch is None or t.at >= watch.at):
            watch = t
        elif t.rule == ADOPT and (out.adopted is None or t.at < out.adopted.at):
            out.adopted = t
        elif t.rule in (PAUSE, STOP, RESUME) and (mode is None or t.at >= mode.at):
            mode = t
        elif t.rule in (SHIFT, SHIFT_END) and (said_shift is None or t.at >= said_shift.at):
            said_shift = t
            if t.rule == SHIFT_END:
                out.shift_end = t
        elif t.rule == CAPACITY and (file := t.data.get("file")):
            if file not in said or t.at >= said[file][1].at:
                said[file] = (t.data.get("n"), t)
        elif t.rule in (AUTOGO, AUTOSHIP) and "level" in t.data:
            if t.rule not in auto or t.at >= auto[t.rule].at:
                auto[t.rule] = t
        elif t.rule in (SPLIT, AUTORELEASE) and "value" in t.data:
            if t.rule not in values or t.at >= values[t.rule].at:
                values[t.rule] = t
        elif t.rule == POT and (budget := t.data.get("budget")):
            if budget not in pots or t.at >= pots[budget].at:
                pots[budget] = t
    out.capacity = {f: (n, t) for f, (n, t) in said.items() if n is not None}
    out.held = hold if hold is not None and hold.rule == HOLD else None
    out.watching = watch if watch is not None and watch.rule == WATCH else None
    out.back = out.watching is not None and on is not None and on < out.watching.at
    out.shift = said_shift if said_shift is not None and said_shift.rule == SHIFT else None
    for rule, t in auto.items():
        lv = t.data["level"]
        setattr(out, rule.removeprefix("control."), (lv, t) if lv else None)
    for rule, t in values.items():
        v = t.data["value"]
        setattr(out, rule.removeprefix("control."), (v, t) if v else None)
    for budget, t in pots.items():
        if "month" in t.data:                   # the budget alone: back to prices.yml
            out.pots[budget] = ({k: t.data[k] for k in ("month", "task")}, t)
    out.stopped = mode if mode is not None and mode.rule in (PAUSE, STOP) else None
    return out


def right(w: Word) -> str:
    """The right a lever word needs beside the quiet period's answers: the mode's own (`pause`, `stop`, `resume`, which
    core.policy reads as `release` while people.yml names none), else `release`."""
    return w.said if w.lever == "mode" else RIGHT


def _items(n: int) -> str:
    return f"{n} item" if n == 1 else f"{n} items"


def _role(said: str, register: list[Role]) -> Role | None:
    """The role `said` names: by its name, its file's name or the agent that acts as it, in any case."""
    want = file_name(said)
    return next((r for r in register if want in (file_name(r.name), file_name(r.agent or ""))), None)


def _decide(w: Word, event: Event, policy: PolicySet, ledger: Ledger, register: list[Role],
            issue: str) -> tuple[str, str, Ending]:
    """(verdict, reason, the event id's ending) for a lever word said on the control issue: the ending alone, or with
    the values the word sets (the record's data)."""
    actor = policy.person(event.actor.id)
    if event.data.get("edited"):
        return "refuse", f"`{w.said}` is in an edited comment, so it changes nothing. Say it in a new one.", SUFFIX
    if event.actor.type != "person" or policy.is_agent(actor):
        return "refuse", f"{actor} is not a person; only a person may say `{w.said}`, so it changes nothing.", SUFFIX
    if w.lever == "quiet":
        if not policy.has_role(actor, "owner"):
            return "refuse", f"{actor} said `{w.said}`, which is the owner's answer, so it changes nothing.", SUFFIX
        if not any(w.said in map(asks.replied, r.data.get("replies") or []) for r in asks.waiting(issue, ledger)):
            return "refuse", f"No ask on {issue} waits for `{w.said}`, so it changes nothing.", SUFFIX
        what = "the next project" if w.said == "project" else "a push on debt"
        return "proceed", f"The owner's answer to the quiet period: {what}. It is recorded; starting it is a " \
                          "person's.", SUFFIX
    if not policy.has_role(actor, right(w)):
        return "refuse", f"{actor} said `{w.said}` without holding `{policy.right(right(w))}`, so it changes " \
                         "nothing.", SUFFIX
    if w.lever == "mode":
        return _mode(w, event, policy, ledger, issue)
    if w.lever == "shift":
        if w.said == "shift end":
            return "proceed", "The shift ends: admission goes back to its usual order, and what raised a shift that " \
                              "stood does not raise it again.", SUFFIX
        rules = policy.shift or shift.Rules()
        return "proceed", f"The shift starts: {shift._kinds_phrase(rules.starts_first, capital=False)} first, " \
                          f"{shift._keeps_phrase(rules.keeps)}, until `shift end`.", SUFFIX
    if w.lever == "watch":
        if w.said == "watch":
            return "proceed", "Back to the watch week: Mandately records and posts nothing until `rules on`.", SUFFIX
        return "proceed", "Rules on: Mandately posts again where connections.yml turns writes on.", SUFFIX
    if w.lever == "adopt":
        if levers(issue, ledger).adopted is not None:
            return "proceed", "Adopted already: the adoption stands as recorded, and this changes nothing.", SUFFIX
        return "proceed", "Adopted: the next pass records the adoption once, so counts and time limits start there, " \
                          "and the writes connections.yml turns on go on.", SUFFIX
    if w.lever in ("autogo", "autoship"):
        return _auto(w, policy, ledger, issue)
    if w.lever in ("split", "autorelease"):
        return _value(w, policy, ledger, issue)
    if w.lever == "pot":
        return _pot(w, policy, ledger, issue)
    takers = ", ".join(sorted(r.name for r in register if r.takes_items)) or "none"
    if not w.role:
        return "refuse", "Say which role and how many items at once, such as `capacity Builder 2`.", SUFFIX
    role = _role(w.role, register)
    if role is None:
        return "refuse", f"{w.role} is no role in your register, so nothing changed. The roles that take items: " \
                         f"{takers}.", SUFFIX
    if not role.takes_items:
        return "refuse", f"{role.name} takes no items, so its capacity changes nothing. The roles that take items: " \
                         f"{takers}.", SUFFIX
    if w.n is not None and not re.fullmatch(r"\+?\d+", w.n):
        return "refuse", f"{w.n} is not a whole number of 0 or more, so nothing changed. Say " \
                         f"`capacity {role.name} 2`.", SUFFIX
    was, key = levers(issue, ledger).slots(role), f"{SUFFIX}:capacity:{file_name(role.name)}="
    if w.n is None:
        return "proceed", f"{role.name} takes {_items(role.slots)} at once again, as its role file says, " \
                          f"was {was}.", (key, {"file": file_name(role.name), "n": None})
    return "proceed", f"{role.name} takes {_items(int(w.n))} at once, was {was}.", \
        (f"{key}{int(w.n)}", {"file": file_name(role.name), "n": int(w.n)})


def _classes(keys: tuple[str, ...]) -> str:
    return "no class" if not keys else f"class {keys[0]}" if len(keys) == 1 else \
        f"classes {', '.join(keys[:-1])} and {keys[-1]}"


def _or(words: list[str]) -> str:
    return ", ".join(words[:-1]) + f" or {words[-1]}" if len(words) > 1 else "".join(words)


def _auto(w: Word, policy: PolicySet, ledger: Ledger, issue: str) -> tuple[str, str, Ending]:
    """(verdict, reason, the event id's ending) for `autogo` or `autoship`: the level it sets, what that covers and
    what still waits, and the level it replaces."""
    go = w.lever == "autogo"
    name, word, verb = ("Automatic go", "go", "merge") if go else ("Automatic ship", "ship", "ship")
    stood = getattr(levers(issue, ledger), w.lever)
    was = f"Before, `{w.lever} {stood[0]}` stood." if stood else "Before, classes.yml alone decided."
    end = f"{SUFFIX}:{w.lever}="
    if w.n is None:
        return "proceed", f"{name} goes back to classes.yml: each class {verb}s as its row says. {was}", \
            (end, {"level": ""})
    lv = level(w.n, policy)
    if lv is None:
        return "refuse", f"`{w.n}` is no level of `{w.lever}`, so nothing changed. Say " \
                         f"{_or([f'`{w.lever} {x}`' for x in policy.levels])}.", SUFFIX
    covered = policy.levels[lv]
    if not covered:
        said = [f"{name} is off: every change waits for a person's `go` before it merges, except one a person lands "
                "from their own session." if go else
                f"{name} is off: a deploy waits for a `ship` naming each request it carries."]
    else:
        verbs = verb + ("s" if len(covered) == 1 else "")
        checked = tuple(k for k in covered if go and on_check(k, policy))
        said = [f"{name} covers {_classes(covered)}, which {verbs} as classes.yml says" +
                (f", {_classes(checked)} once the box check its issue asks for passes at the change's head." if checked
                 else "."),
                f"Every other class waits for a person's `{word}`" + (", even inside its consent." if go else ".")]
    kept = tuple(k for k in covered if not go and k in policy.classes and policy.classes[k].ship != ALONE)
    if kept:
        named = _classes(kept)
        said.append(f"{named[0].upper()}{named[1:]} still {'waits' if len(kept) == 1 else 'wait'} for a `ship`, as "
                    "classes.yml says.")
    return "proceed", " ".join([*said, was]), (f"{end}{lv}", {"level": lv})


def _value(w: Word, policy: PolicySet, ledger: Ledger, issue: str) -> tuple[str, str, Ending]:
    """(verdict, reason, the event id's ending) for `split` or `autorelease`: the value it sets in place of
    selection.yml's, and the one it replaces."""
    if not policy.selection:
        return "refuse", f"Your rules have no selection.yml, so `{w.lever}` changes nothing.", SUFFIX
    params = policy.selection.get("params") or {}
    stood, file = getattr(levers(issue, ledger), w.lever), params.get(w.lever)
    was = f"Before, `{w.lever} {stood[0]}` stood." if stood else \
        f"Before, selection.yml said {file}." if file is not None else "Before, selection.yml set none."
    end = f"{SUFFIX}:{w.lever}="
    if w.n is None:
        name = "Split" if w.lever == "split" else "`autorelease`"
        return "proceed", f"{name} goes back to selection.yml: {file if file is not None else 'none'}. {was}", \
            (end, {"value": ""})
    if w.lever == "autorelease":
        words = _level_words(policy)
        lv = words.get(re.sub(r"\s+", "", w.n).lower())
        if lv is None:
            return "refuse", f"`{w.n}` is no level of `autorelease`, so nothing changed. Say " \
                             f"{_or([f'`autorelease {x}`' for x in words.values()])}.", SUFFIX
        fact = "autorelease_off" if lv == "off" else "delegation_on"
        return "proceed", f"`autorelease {lv}` from the next pass: selection.yml's rows read it as `{fact}`. {was}", \
            (f"{end}{lv}", {"value": lv})
    m = _SHARE.match(w.n)
    if m is None or int(m[1]) + int(m[2]) != 100:
        return "refuse", f"`{w.n}` is no split, so nothing changed: say product/harness as two whole numbers that " \
                         "make 100, such as `split 60/40`.", SUFFIX
    value, wip = f"{int(m[1])}/{int(m[2])}", params.get("wip")
    holds = "with no `wip` in selection.yml, it holds nothing back" if wip is None else \
        f"harness work holds at most {int(wip) * int(m[2]) // 100} of {wip} slots while product work waits, and " \
        "borrows free slots only while none waits"
    return "proceed", f"Split {value} (product/harness) from the next admission: {holds}. {was}", \
        (f"{end}{value}", {"value": value})


def amount(x: float) -> str:
    """An amount as a person types it: 300, 12.5."""
    return f"{x:g}"


def typed(vals: dict) -> str:
    """A pot's caps as its word says them: `300/20`, or one amount for a budget with one cap."""
    return "/".join(amount(v) for v in (vals.get("month"), vals.get("task")) if v is not None)


def _caps_said(vals: dict, currency: str) -> str:
    unit = f" {currency}" if currency else ""
    return " and ".join(f"{amount(v)}{unit} a {k}" for k in ("month", "task") if (v := vals.get(k)) is not None)


def _pot(w: Word, policy: PolicySet, ledger: Ledger, issue: str) -> tuple[str, str, Ending]:
    """(verdict, reason, the event id's ending) for `pot <budget> <caps>`: the caps it sets in place of prices.yml's,
    and the ones it replaces."""
    if not w.role:
        return "refuse", "Say which budget and its caps, such as `pot agents 400/25`. Nothing changed.", SUFFIX
    budget = w.role.lower()
    caps = policy.caps.get(budget)
    if caps is None:
        return "refuse", f"{w.role} is no budget in prices.yml `caps`, so nothing changed. Its budgets: " \
                         f"{', '.join(sorted(policy.caps)) or 'none'}.", SUFFIX
    keys = [k for k in ("month", "task") if caps.get(k) is not None]
    file = {k: caps[k] for k in keys}
    stood = levers(issue, ledger).pots.get(budget)
    end, example = f"{SUFFIX}:pot:{budget}=", f"`pot {budget} {typed(file)}`"
    if w.n is None:
        was = f"Before, `pot {budget} {typed(stood[0])}` stood." if stood else "Before, prices.yml alone decided."
        return "proceed", f"The {budget} budget's caps go back to prices.yml: {_caps_said(file, policy.currency)}. " \
                          f"{was}", (end, {"budget": budget})
    parts = [p.strip() for p in w.n.split("/")]
    got = [_AMOUNT.match(p) for p in parts]
    if not all(got) or not all(0 < float(g[1]) <= POT_MAX for g in got):
        return "refuse", f"An amount is above 0 and at most {POT_MAX}, so nothing changed: say {example}.", SUFFIX
    if len(parts) != len(keys):
        if len(keys) == 2:
            return "refuse", f"The {budget} budget has a month and a task cap: say both, such as {example}. Nothing " \
                             "changed.", SUFFIX
        return "refuse", f"The {budget} budget has a {keys[0]} cap only: say one amount, such as {example}. Nothing " \
                         "changed.", SUFFIX
    vals = {k: float(g[1]) for k, g in zip(keys, got)}
    if len(vals) == 2 and vals["task"] > vals["month"]:
        return "refuse", f"A task's cap above the month's is a typo, so nothing changed: say `pot {budget} " \
                         "<month>/<task>`, the task's the smaller.", SUFFIX
    before = stood[0] if stood else file
    source = f"`pot {budget} {typed(stood[0])}`" if stood else "prices.yml"
    was = " and ".join(amount(before[k]) for k in keys if before.get(k) is not None)
    month, task = (amount(vals[k]) if k in vals else "" for k in ("month", "task"))
    return "proceed", f"The {budget} budget's caps from the next reading: {_caps_said(vals, policy.currency)}, was " \
                      f"{was} ({source}).", (f"{end}{month}/{task}", {"budget": budget, "month": vals.get("month"),
                                                                      "task": vals.get("task")})


def applied(policy: PolicySet, lv: Levers) -> PolicySet:
    """The rules as the control issue's values leave them for a pass: selection.yml's `params.split` and
    `params.autorelease`, and prices.yml's caps, each as the word that stands says. The same rules when no value stands;
    the file's rules are never changed."""
    if not (lv.split or lv.autorelease or lv.pots):
        return policy
    out = copy.copy(policy)
    if (lv.split or lv.autorelease) and policy.selection:
        params = (policy.selection.get("params") or {}).copy()
        for name in ("split", "autorelease"):
            if (stood := getattr(lv, name)) is not None:
                params[name] = stood[0]
        out.selection = schema.over(policy.selection, params=params)
    if lv.pots:
        out.caps = {b: dict(c) for b, c in policy.caps.items()}
        for budget, (vals, _) in lv.pots.items():
            if budget in out.caps:
                out.caps[budget].update({k: v for k, v in vals.items() if v is not None})
    return out


def _mode(w: Word, event: Event, policy: PolicySet, ledger: Ledger, issue: str) -> tuple[str, str, Ending]:
    """(verdict, reason, the event id's ending) for `pause`, `pause until HH:MM`, `stop` or `resume`."""
    if w.said == "stop":
        return "proceed", "Stopped: nothing starts, expedite work included, until `resume`. Runs not started yet are " \
                          "cancelled, and runs already going finish their turn.", SUFFIX
    if w.said == "resume":
        was = levers(issue, ledger).mode
        if was == "run":
            return "proceed", "Nothing was paused or stopped, so work goes on as it was.", SUFFIX
        return "proceed", f"Resumed: work starts again, and the runs the {was} cancelled run again.", SUFFIX
    if not w.until:
        return "proceed", "Paused: only expedite work starts, until `resume`. Other runs not started yet are " \
                          "cancelled, and run again then.", (f"{SUFFIX}:pause=", {"until": ""})
    h, m = (int(x) for x in w.until.split(":"))
    if h > 23 or m > 59:
        return "refuse", f"{w.until} is no time of day, so nothing changed. Say `pause until 18:00`.", SUFFIX
    end = next_time(h, m, event.at, policy.tz)
    return "proceed", f"Paused until {clock(end, policy.tz)}: only expedite work starts until then, or until " \
                      "`resume`. Other runs not started yet are cancelled, and run again then.", \
        (f"{SUFFIX}:pause={(until := end.astimezone(timezone.utc).isoformat())}", {"until": until})


def next_time(hour: int, minute: int, at: datetime, tz: tzinfo | None) -> datetime:
    """The first `hour:minute` after `at` on the wall clock of `tz` (None: the machine's time zone), as cron and the
    schedule read it, so a pause said at 17:00 until 09:00 ends the next morning."""
    wall = at.astimezone(tz).replace(tzinfo=None)
    day = wall.date() if (wall.hour, wall.minute, wall.second, wall.microsecond) < (hour, minute, 0, 0) else \
        wall.date() + timedelta(days=1)
    naive = datetime(day.year, day.month, day.day, hour, minute)
    return naive.replace(tzinfo=tz) if tz is not None else naive.astimezone()


def clock(at: datetime, tz: tzinfo | None) -> str:
    """`at` as a person reads it in the team's time zone: "18:00 on 16 November (Europe/Amsterdam)"."""
    local = at.astimezone(tz)
    return f"{local:%H:%M} on {local.day} {MONTHS[local.month - 1]} ({getattr(tz, 'key', None) or local.tzname()})"


def _hold(event: Event, t: Transition, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """The lever's own record of a `hold` or `release` that stood on the control issue (`t`, the engine's), with its
    reason; None for one that names issues, which acts on those issues only, and for a refused one, which the engine
    records already."""
    cmd = commands.parse(str(event.data.get("text", "")), policy.words)
    row = ledger.get(t.row_id)
    if cmd is None or cmd.targets or t.verdict != "proceed" or t.rule not in ("command.hold", "command.release") or \
            row is None:
        return None
    return Transition(row_id=row.id, at=t.at, to_state=row.state, from_state=row.state, actor=t.actor,
                      actor_type=t.actor_type, event=made_from(t, SUFFIX)[0], verdict=t.verdict,
                      rule=HOLD if t.rule == "command.hold" else RELEASE, reason=t.reason, data=made_from(t, SUFFIX)[1])


def track(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger, register: list[Role],
          issue: str | None) -> Transition | None:
    """Record the lever word a comment on the control issue `issue` carries, once: one `control.<word>` transition on
    its row, standing or refused (a refused `hold` or `release` is the engine's record alone). `t` is the comment's
    own transition (None when it was recorded already)."""
    if not issue or t is None or event.kind != "issue.comment" or event.ref.upper() != issue.upper():
        return None
    if t.rule.startswith("command."):
        out = _hold(event, t, policy, ledger)
        return out if out is not None and ledger.record(out) else None
    w = parse(str(event.data.get("text", "")))
    row = ledger.get(t.row_id)
    if w is None or row is None:
        return None
    verdict, reason, end = _decide(w, event, policy, ledger, register, issue)
    end, values = end if isinstance(end, tuple) else (end, {})
    eid, data = made_from(t, end, **values)
    out = Transition(row_id=row.id, at=t.at, to_state=row.state, from_state=row.state, actor=t.actor,
                     actor_type=t.actor_type, event=eid, verdict=verdict, rule=w.rule, reason=reason, data=data)
    return out if ledger.record(out) else None


def expire(issue: str | None, policy: PolicySet, ledger: Ledger, now: datetime) -> Transition | None:
    """Record the end of a `pause until` that ran out by `now`, once: Mandately's `control.resume`, at the pause's end,
    with the pause's event id and `#until`. None while no such pause stands."""
    lv = levers(issue, ledger)
    end, row = lv.until, ledger.get(f"board:{issue}") if issue else None
    if end is None or end > now or row is None or lv.stopped is None:
        return None
    out = Transition(row_id=row.id, at=end, to_state=row.state, from_state=row.state, actor=BOT.id, actor_type=BOT.type,
                     event=made_from(lv.stopped, "#until")[0], data=made_from(lv.stopped, "#until")[1],
                     verdict="proceed", rule=RESUME,
                     reason=f"The pause {lv.stopped.actor} said ended at {clock(end, policy.tz)}: work starts again, "
                            "and the runs it cancelled run again.")
    return out if ledger.record(out) else None


@dataclass
class Runs:
    """What one pass did to the board's runs: cancelled, started again, and the writes the board refused."""
    cancelled: int = 0
    rerun: int = 0
    failed: list[str] = field(default_factory=list)     # one sentence each, tried again on the next pass


def class_of(ref: str, ledger: Ledger) -> str | None:
    """The class of the issue `ref` as dispatch reads it (core.dispatch `_class_of`): the first admission's on it or
    above it, else metadata `class` on it or above it; None when the ledger has no row for it, or no class."""
    from mandately.core import dispatch          # dispatch reads this module
    row = ledger.get(f"board:{ref}")
    return dispatch._class_of(row, ledger) if row is not None else None


def again(ref: str, agent: str, since: datetime, policy: PolicySet, ledger: Ledger, lv: Levers,
          own: str = "") -> tuple[bool, str | None]:
    """May a run Mandately cancelled on issue `ref` start again now, through the board's `rerun`: (may it now, why it
    never will, or None while it may later). One rule for every run Mandately stops itself: a usage limit's (core.seats
    `due`), a `stop` or `pause` on the control issue (`cancel_runs`) and a `hold` on a request's tree (core.reactions
    `again`, STK-4262). Never once its issue closed, or once a run of its agent `agent` started on that issue after
    `since` and was not cancelled: a person woke it, or it ran again already, and the board's `rerun` would cancel that
    run. Not while the control issue's `hold`, `stop` or `pause` holds it (a pause lets expedite work run), or a `hold`
    stands on its issue or one above it (core.engine `held`). The control plane's `rerun_due` (tools/release_guard.py:
    578-592: its issue open and released, no newer run of its agent that was not cancelled). `own`: the stopped run's
    own row, never newer; `agent` "", a cancel recorded before STK-4262, reads no newer run."""
    from mandately.core import engine            # it reaches this module through core.asks
    row = ledger.get(f"board:{ref}") if ref else None
    if row is not None and row.closed is not None:
        return False, "its issue is closed"
    if lv.held is not None or not lv.may_start(class_of(ref, ledger)) or row is not None and engine.held(
            engine.lineage(row.id, row.data.get("parent"), ledger), ledger, policy):
        return False, None
    newer = next((x for x in ledger.rows(kind="run") if agent and x.id != own and x.opened > since
                  and x.data.get("request") == ref and x.data.get("agent") == agent
                  and x.data.get("outcome") != "cancelled"), None)
    if newer is not None:
        return False, f"a newer run of its agent on its issue started since ({newer.id})"
    return True, None


def runs(board, running: bool = False) -> list[dict]:
    """The board's runs that `cancel_runs` and a hold's stop (core.reactions `stop`) cancel: those it queued and no
    daemon started (`queued_runs`), and with `running` every run that has not ended, each with id, ref, agent and
    status. [] for a board without the `runs` capability; a failed read raises."""
    if not offers(board, "runs"):
        return []
    return list(board.queued_runs(running=True) if running else board.queued_runs())


def cancel_runs(board, policy: PolicySet, ledger: Ledger, issue: str | None, lv: Levers, now: datetime) -> Runs:
    """One pass of the mode over the board's runs (module docstring): cancel, once, each run the board queued that
    may not start now, and start again each cancelled one once `again` says it may, or settle it once it never will. Needs the
    board's `runs` capability (`queued_runs`, `cancel_run` and `rerun`); a board without it is left as it is. A write
    the board refused is tried again on the next pass; with writes off nothing is written."""
    out = Runs()
    row = ledger.get(f"board:{issue}") if issue else None
    if row is None:
        return out
    done = {t.event: t for t in ledger.transitions(row.id) if t.rule in (CANCEL, RERUN)}
    can = offers(board, "runs")

    def record(event: str, rule: str, reason: str, run: dict) -> None:
        t = Transition(row_id=row.id, at=now, to_state=row.state, from_state=row.state, actor=BOT.id,
                       actor_type=BOT.type, event=event, verdict="record", rule=rule, reason=reason, data=run)
        ledger.record(t)
        done[event] = t

    if lv.mode != "run" and lv.stopped is not None and can:
        try:
            waiting = runs(board)
        except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass
            out.failed.append(f"The runs your board queued were not read: {str(err).rstrip('.')}")
            waiting = []
        for r in waiting:
            ref, run = str(r.get("ref") or ""), str(r.get("id") or "")
            event = f"control:cancel:{ref}/{run}@{lv.stopped.event}"
            which = {"ref": ref, "run": run, "word": lv.stopped.event, "agent": str(r.get("agent") or "")}
            if not ref or not run or event in done:
                continue
            closed = (issue_row := ledger.get(f"board:{ref}")) is not None and issue_row.closed is not None
            if not closed and lv.may_start(class_of(ref, ledger)):
                continue                        # expedite work under a pause: it runs
            try:
                board.cancel_run(ref, run)
            except NotImplementedError:
                return out                      # this board cannot cancel: nothing changes
            except Exception as err:  # noqa: BLE001 - a write the board refused is tried again next pass
                out.failed.append(f"The run {run} on {ref} was not cancelled: {str(err).rstrip('.')}")
                continue
            then = "Its issue is closed, so it does not run again." if closed else \
                "It runs again once it may start."
            record(event, CANCEL, f"Cancelled the run {run} on {ref} before it started: `{lv.mode}` stands on {issue}. "
                                  f"{then}", which)
            out.cancelled += 1
    for t in list(done.values()):
        ref, run, word, agent = (str(t.data.get(k) or "") for k in ("ref", "run", "word", "agent"))
        event = f"control:rerun:{ref}/{run}@{word}"
        if t.rule != CANCEL or not ref or event in done:
            continue
        go, never = again(ref, agent, t.at, policy, ledger, lv)
        if never is not None:
            record(event, RERUN, f"The run {run} on {ref} does not run again: {never}.", t.data)
            continue
        if not can or not go:
            continue
        try:
            board.rerun(ref, run)
        except NotImplementedError:
            return out
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again next pass
            out.failed.append(f"The run {run} on {ref} was not started again: {str(err).rstrip('.')}")
            continue
        record(event, RERUN, f"Started the run {run} on {ref} again: it may start now.", t.data)
        out.rerun += 1
    return out


def effects(lv: Levers, register: list[Role], writes: bool, tz: tzinfo | None = None,
            policy: PolicySet | None = None) -> list[str]:
    """The levers not at the files' value, one sentence each, for the pass line of `mand watch`. `writes`: does any
    connection have its writes on in connections.yml (else the watch week changes nothing the files do not). `tz`: the
    team's time zone, for a pause's end (None: the machine's). `policy`: the files' rules, whose values a `split` or an
    `autorelease` stands in place of (None: not said)."""
    out = []
    if lv.held:
        out.append(f"On hold: {lv.held.actor} said `hold` on {lv.issue}, so agents get no new items until `release` "
                   "there.")
    if lv.mode == "stop":
        out.append(f"Stopped: {lv.stopped.actor} said `stop` on {lv.issue}, so nothing starts, expedite work included, "
                   "and runs not started yet are cancelled until `resume` there.")
    elif lv.mode == "pause":
        end = f"{clock(lv.until, tz)} or " if lv.until else ""
        out.append(f"Paused: {lv.stopped.actor} said `pause` on {lv.issue}, so only expedite work starts until "
                   f"{end}`resume` there.")
    for role in register:
        if lv.set_for(role) and lv.slots(role) != role.slots:
            out.append(f"{role.name} takes {_items(lv.slots(role))} at once, set on {lv.issue}; its role file says "
                       f"{role.slots}.")
    if lv.shift:
        out.append(f"Shift: {lv.shift.actor} said `shift` on {lv.issue}, so admission takes the shifted kinds of work "
                   "first until `shift end` there.")
    for lever, name, word in (("autogo", "Automatic go", "go"), ("autoship", "Automatic ship", "ship")):
        stood = getattr(lv, lever)
        if stood:
            covered = policy.levels.get(stood[0], ()) if policy is not None else ()
            what = f"{_classes(covered)} as classes.yml says and every other class on a person's `{word}`" if covered \
                else f"every {'change' if lever == 'autogo' else 'request'} on a person's `{word}`"
            out.append(f"{name}: {stood[1].actor} said `{lever} {stood[0]}` on {lv.issue}, so Mandately "
                       f"{'merges' if lever == 'autogo' else 'ships'} {what}, until `{lever}` there.")
    params = ((policy.selection or {}).get("params") or {}) if policy is not None else {}
    for lever, name in (("split", "Split"), ("autorelease", "Release by delegation")):
        if (stood := getattr(lv, lever)) is not None:
            file = "" if policy is None else f", in place of selection.yml's {params[lever]}" if lever in params else \
                ", where selection.yml sets none"
            out.append(f"{name}: {stood[1].actor} said `{lever} {stood[0]}` on {lv.issue}{file}, until `{lever}` there.")
    for budget, (vals, t) in sorted(lv.pots.items(), key=lambda x: x[1][1].at):
        out.append(f"Budget {budget}: {t.actor} said `pot {budget} {typed(vals)}` on {lv.issue}, in place of "
                   f"prices.yml's caps, until `pot {budget}` there.")
    if lv.watching and writes:
        out.append(f"The watch week: {lv.watching.actor} said `watch` on {lv.issue}, so nothing is posted until "
                   "`rules on` there.")
    return out


def at_issue(ledger: Ledger) -> str | None:
    """The control issue the watch last read, from its mark; None without one."""
    return ledger.marks(MARK).get(MARK)


TITLE = "Mandately control"
DESCRIPTION = (
    "Mandately's control issue. A person with the release right says one word in a comment here, and Mandately "
    "records what it did on this issue: hold and release (agents get no new work, then get it again), pause, stop and "
    "resume, capacity <role> <n>, watch and rules on, adopt, shift and shift end, autogo and autoship with a level "
    "classes.yml names, split <product>/<harness>, autorelease off or the classes that start alone, and pot <budget> "
    "<month>/<task>. A word counts only on this issue, on a comment's first line. Nothing else belongs here.")


def issue_of(configured: str | None, ledger: Ledger) -> str | None:
    """The control issue: the key connections.yml names, else the one the watch last found (its mark)."""
    return configured or at_issue(ledger)


def find(board) -> tuple[str | None, list[str]]:
    """(the control issue the board holds by its tag, the keys of any others): the oldest wins. (None, []) on a board
    that cannot list by metadata or holds none."""
    keys = list(board.tagged(TAG)) if offers(board, "runs") else []
    return (keys[0], keys[1:]) if keys else (None, [])


def resolve(configured: str | None, ledger: Ledger, board=None) -> str | None:
    """The control issue for a pass: the file's, else the ledger's mark, else the tagged one on the board."""
    return issue_of(configured, ledger) or (find(board)[0] if board is not None else None)


def ensure(board, ledger: Ledger, configured: str | None = None) -> tuple[str | None, str, list[str]]:
    """(the control issue, what was done: `named`, `found`, `made` or `none`, other tagged issues). The file's key, or
    the one the ledger holds, is kept and nothing is made; else the tagged issue is found; else, with the board's writes on, one is filed. `none`
    is a board that cannot file one. A WritesOff or the board's refusal is raised."""
    named = issue_of(configured, ledger)
    if named:
        keep(named, ledger)
        return named, "named", []
    key, others = find(board)
    if key:
        keep(key, ledger)
        return key, "found", others
    if not offers(board, "issues"):
        return None, "none", []
    try:
        key = board.file_issue(TITLE, DESCRIPTION, metadata=dict(TAG))
    except PartlyFiled as e:            # the issue exists: its mark finds it, and a second one is never filed
        keep(e.key, ledger)
        return e.key, "made", []
    keep(key, ledger)
    return key, "made", []


def keep(issue: str | None, ledger: Ledger) -> None:
    """Keep the control issue's key as the ledger's mark, so what reads the ledger alone finds the levers."""
    if ledger.marks(MARK).get(MARK) != issue:
        ledger.set_mark(MARK, issue)
