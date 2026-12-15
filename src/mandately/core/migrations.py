# SPDX-License-Identifier: BUSL-1.1
"""Ledger migrations: the ordered steps that bring a ledger from one schema version to the next, one list for both
stores (`core.ledger.SQLiteLedger`, `adapters.postgres`).

Schema 3 is the pre-release's (main at 1249ec9, 4 November 2026, never published), the first `STEPS` starts from; 0.1.0,
the first release, writes schema 5. What came before 3 is `SQLiteLedger`'s own, from before the pre-release.
A step from N to N+1 is appended to `STEPS` in the change that moves `ledger.SCHEMA_VERSION` to N+1 and updates
`ledger.SCHEMA` (and the Postgres `SCHEMA`), which a new ledger is created at; docs/reference/changelog.md gets its row.

Each step:
- is idempotent: `SCHEMA` has already created any new table when it runs, and a step run twice changes nothing more;
- runs in one transaction of its own, with the schema version moved on in it, so a failure part way leaves the ledger
  at N, as it was;
- is SQL both stores run (`sql`), or one function per store where they differ (`sqlite`, `postgres`), each given
  the connection's `execute`. The statements run one at a time, never as a script: a script commits on its own;
- leaves every `meta` key but `schema` alone: the cursors and the marks.

Around each step `run` checks what must not change: the count of rows, transitions and erased entries, the last seq
and its hash, the `meta` keys and values but `schema`, and what `evidence.chain.verify` says. Any difference undoes
the step, but one: a step may mend the chain, which broke before it and holds after (the step to 6), never break it or
move where it breaks. Filled data is outside the hash, so only data that reads as its event id says can mend it.
"""
from __future__ import annotations

import functools
import heapq
import json
import re
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Callable

from mandately.core import ledger
from mandately.evidence import chain

FIRST = "3"                 # the pre-release's schema (main at 1249ec9): the version STEPS starts from


@dataclass(frozen=True)
class Step:
    to: int                                         # the schema version it brings a ledger to, from the one before
    sql: tuple[str, ...] = ()                       # statements both stores run, in order
    sqlite: Callable[[Callable], None] | None = None    # or, where the stores differ, one function per store,
    postgres: Callable[[Callable], None] | None = None  # given the connection's execute

    def apply(self, store: str, execute: Callable) -> None:
        for stmt in self.sql:
            execute(stmt)
        own = {"sqlite": self.sqlite, "postgres": self.postgres}[store]
        if own is not None:
            own(execute)


def has_data(store: str, execute: Callable) -> bool:
    """Does the ledger's `transitions` table have the `data` column of schema 4?"""
    if store == "sqlite":
        return "data" in {r[1] for r in execute("PRAGMA table_info(transitions)").fetchall()}
    return execute("SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() AND "
                   "table_name = 'transitions' AND column_name = 'data'").fetchone() is not None


# --- 3 to 4: a transition carries its values in `data` (STK-3335) -----------------------------------------------------
# Before schema 4 a transition carried its values only in its event id, and its readers parsed them back out. These are
# those id shapes, the only place left that reads one: `fill` reads a transition recorded before schema 4 once, when the
# step fills its `data`, and again when `evidence.chain.verify` checks that filled data still reads the same (`refill`).
# A builder at schema 4 puts the same keys in `data` itself, so a ledger migrated and a ledger recorded at schema 4 read
# alike: the tests hold every builder to it (tests/conftest.py `_data_as_fill_reads`).
WORDS = ("command.", "control.", "step.", "answer.")    # the rules a word is recorded under (core.words `_is_word`)
# core.reactions: the rules its acts are recorded under (RULES), and those that name the reaction row after the row
ACTED = ("review.sent_back", "run.woken", "hosts.asked", "after.lifted", "dispatch.plan", "state.entered",
         "steps.asked", "agents.asked", "waits.replied", "change.waits", "hold.stopped", "hold.restored",
         "run.committed", "plan.adopted")
NAMED = ("state.entered", "change.waits", "hold.stopped", "hold.restored", "run.committed")


def _some(text: str) -> float | int | None:
    return None if text == "" else float(text)


@dataclass(frozen=True)
class Shape:
    """One old id shape: the rules a transition with it was recorded under, and its id's pattern, each value a named
    group. `{rule}` in the pattern stands for the transition's own rule. A rule is matched by its name, a prefix ending
    in `.` or `@` (a rule with its version, `command.go@81ac47b2`), or `*` for any."""
    rules: tuple[str, ...]
    id: str
    to: tuple[tuple[str, Callable], ...] = ()   # a group's value, converted; a group that did not match is left out
    keep: tuple[tuple[str, Any], ...] = ()      # what the shape alone says, unless a group says otherwise
    row: str = ""                               # the row id it is on starts with this
    state: str = ""                             # the state it moved the row to
    rule: str = ""                              # the rule's own pattern, where a name or prefix says too little
    after_row: bool = False                     # the pattern reads the id after `<the row id>#`


SHAPES: tuple[Shape, ...] = (
    # evidence.chain: an erasure record, `erase:3,5,9`, the seqs retention removed
    Shape(("*",), r"^erase:(?P<erased>[0-9,]*)$", (("erased", lambda s: sorted(int(x) for x in s.split(",") if x)),),
          state=chain.ERASED),
    # ledger FORWARDED: a word's copy for another issue, `<word>#for:<key>`, and an ask's record under a copy's id;
    # a record that only holds a copy's id inside its own (an act on a hold said for several issues) is no copy
    Shape((*WORDS, "ask."), r"^(?P<base>.*?)#for:(?P<for>.*)$"),
    # core.control: a lever word's record, `<comment>#control[:<lever>=<value>]`, and what it set (`levers`)
    Shape(("control.",), r"^(?!control:(?:cancel|rerun):)(?P<base>.*?)#control"),     # a cancel holds a word's id
    Shape(("control.capacity",), r"#control:capacity:(?P<file>[a-z0-9-]+\.md)=(?P<n>\d*)$",
          (("n", lambda s: int(s) if s else None),)),
    Shape(("control.autogo",), r"#control:autogo=(?P<level>[^#]*)$"),
    Shape(("control.autoship",), r"#control:autoship=(?P<level>[^#]*)$"),
    Shape(("control.split",), r"#control:split=(?P<value>[^#]*)$"),
    Shape(("control.autorelease",), r"#control:autorelease=(?P<value>[^#]*)$"),
    Shape(("control.pot",), r"#control:pot:(?P<budget>[a-z0-9-]+)=(?:(?P<month>[\d.]*)/(?P<task>[\d.]*))?$",
          (("month", _some), ("task", _some))),
    Shape(("control.pause",), r"#control:pause=(?P<until>[^#]*)$"),
    Shape(("control.cancel", "control.rerun"),
          r"^control:(?:cancel|rerun):(?P<ref>[^/]+)/(?P<run>[^@]+)@(?P<word>.+)$"),
    # core.words: a word given on the stack's page, `ui:<id>`; and a word's record made of it, under a word's rule
    Shape(("*",), r"^ui:[^#]*$", keep=((ledger.VIA, "ui"),)),
    Shape(WORDS, r"^(?P<base>ui:[^#]*)#", keep=((ledger.VIA, "ui"),)),
    # core.reactions: a later act on the same fact, `<fact>#<n>` from 2, unless the `#<n>` is a change's number
    # (core.closing's `<row>@merged:git:o/r#41`); the reaction row, `<row>#<name>@...` or `<id>#wake.<name>`; the note
    # that a hold keeps the fact; a loop's trip
    Shape(ACTED, r"^(?!.*git:[\w.-]+(?:/[\w.-]+)?#(?:[2-9]|[1-9]\d+)$)(?P<fact>.+)#(?:[2-9]|[1-9]\d+)$"),
    Shape(NAMED, r"^(?P<reaction>[^@#]+)@", after_row=True),
    Shape(("run.woken", "waits.replied"), r"#wake\.(?P<reaction>[^#]+)(?:#(?:[2-9]|[1-9]\d+))?$"),
    Shape(tuple(f"{r}.held" for r in ACTED), r"^(?P<fact>.+)#held$"),
    Shape(("reactions.tripped",), r"(?s)^loop@(?P<at>[^#]*)#(?P<row>[^#]*)#(?P<agent>[^#]*)#(?P<name>.*)$"),
    # core.timeouts: a wait's holds and lifts (`<entering event>#held.<n>`), its close; core.intake: a reply's record
    Shape(("timeout.held", "timeout.lifted"), r"^(?P<entered>.+)#(?:held|lifted)\.\d+$"),
    Shape(("timeout.",), r"^(?P<close>.+)#timeout\.close$", rule=r"\.close"),
    Shape(("intake.replied",), r"^(?P<base>.+)#replied$"),
    # core.shift: a step, `shift:<trigger>:<occurrence>#raised|ended`, the occurrence's `~<n>` off its row or item
    Shape(("shift.raised", "shift.ended"),
          r"^shift:(?P<trigger>[a-z0-9_-]+):(?P<subject>(?P<ref>.+?)(?:~[0-9]+)?)#(?:raised|ended)$"),
    # core.zoom: a read, `<event>#read:<point>:<by>`
    Shape(("zoom.read@",), r"^(?P<base>.*)#read:(?P<point>[^:]*)(?::(?P<by>.*))?$", keep=(("by", ""),)),
    # core.personal and core.minter: a box word, `<comment>#box[:<what>]`, its hours when it stands
    Shape(("box.up",), r"^(?P<base>.+)#box(?::up=(?P<hours>\d+))?$", (("hours", int),)),
    Shape(("box.down",), r"^(?P<base>.+)#box$"),
    Shape(("box.hours",), r"^(?P<base>.+)#box(?::hours=(?P<hours>\d+))?$", (("hours", int),)),
    *(Shape((f"box.{w}",), rf"^(?P<base>.+)#box:{w}$") for w in ("ready", "done", "ok")),
    # core.minter, on a box's row: a check's setup try, its start (and the re-run it is), a re-run it owes
    Shape(("minter.setup",), r"^box:(?P<key>[^#]+)#setup:(?P<n>\d+)$", (("n", int),)),
    Shape(("minter.started",), r"^box:(?P<key>[^#]+)#started:(?P<n>\d+)(?::rerun:(?P<rerun>\d+))?$",
          (("n", int), ("rerun", int))),
    Shape(("minter.rerun",), r"^box:(?P<key>[^#]+)#rerun:(?P<row>[a-z0-9-]+):(?P<n>\d+)$", (("n", int),)),
    # core.appetite HOLD and core.phases AGAIN_HOLD: a hold one of Mandately's own loops said (engine HELD_BY)
    Shape(("command.hold",), r"^appetite\.hold:", keep=(("held_by", "appetite"),)),
    Shape(("command.hold",), r"^phases\.again:", keep=(("held_by", "again"),)),
    # core.checks `answers`: `<word>#outcomes:<finding>`; core.selection `explain`: `<comparison>#explained`
    Shape(("outcomes.agreed",), r"^(?P<word>.*?)#outcomes:"),
    Shape(("selection.",), r"^(?P<base>.+)#explained$", rule=r"^selection\.[^.]+\.explained$"),
    # core.integrator: `integrator:<ref>:<sha>:<kind>...`; core.checks `Finding.id`
    Shape(("integrator.",), r"^integrator:[^:]+:(?P<sha>[^:]+):"),
    Shape(("checks.",), r"^checks:(?P<check>[^:]+):(?P<request>[^:]+):(?P<subject>[^:]+):[0-9a-f]{12}$"),
    # core.shipper: a train's step, `<word>#train:<place>:<rule>[:<time>]`, on its row
    Shape(("*",), r"#train:(?P<place>[^#]+?):{rule}(?::[^#]*)?$", row="mandately:train/"),
    # core.seats: a lend on the lender's row, `seat:lent:<lender>><to>@<time>`
    Shape(("seats.lent",), r"^seat:lent:[^>]+>(?P<to>[^@]+)@"),
)


def _reads(rule: str, rules: tuple[str, ...]) -> bool:
    return any(r == "*" or rule == r or (r.endswith((".", "@")) and rule.startswith(r)) for r in rules)


@functools.lru_cache(maxsize=None)
def _shapes_for(rule: str) -> tuple[Shape, ...]:
    """The shapes that read a transition recorded under `rule`: read once per rule (a ledger has a few hundred)."""
    return tuple(s for s in SHAPES if _reads(rule, s.rules) and (not s.rule or re.search(s.rule, rule)))


@functools.lru_cache(maxsize=None)
def _pattern(shape: str, rule: str) -> re.Pattern:
    return re.compile(shape.replace("{rule}", re.escape(rule)))


def _acts_row(data: dict) -> dict:
    """A row's data as schema 4 holds it, for the rows core.timeouts asks on: a time limit's ask names the wait it is
    for by its key (`timeout.wait`, `<the wait's event>#timeout`, `.2`, `.3`) and, at schema 4, by the wait's event
    beside it (`timeout.entered`). The data as it was when it needs nothing."""
    t = data.get("timeout")
    if not isinstance(t, dict) or "entered" in t or not isinstance(t.get("wait"), str):
        return data
    return {**data, "timeout": {**t, "entered": t["wait"].rsplit("#timeout", 1)[0]}}



def fill(t) -> dict:
    """The data of a transition recorded before schema 4, read from its event id by every shape that reads its rule
    (SHAPES), marked FILLED; {} when its id carries no value. Reads only the transition's own fields, never its
    `data`."""
    out: dict = {}
    for s in _shapes_for(t.rule):
        if not t.row_id.startswith(s.row) or (s.state and t.to_state != s.state):
            continue
        event = t.event
        if s.after_row:
            if not event.startswith(f"{t.row_id}#"):
                continue
            event = event[len(t.row_id) + 1:]
        m = _pattern(s.id, t.rule).search(event)
        if m is None:
            continue
        got = {k: v for k, v in m.groupdict().items() if v is not None}
        try:
            got.update({k: f(got[k]) for k, f in s.to if k in got})
        except ValueError:
            continue                            # a value the shape cannot read: the id holds none of it
        out.update({**dict(s.keep), **got})
    return {**out, chain.FILLED: 4} if out else {}


# An ask's row keeps what raised it (core.asks): before schema 4 only the raising event's id held it, which readers
# parsed. `fill_row` reads it once, for an ask row recorded before then, and the tests hold every ask row a raiser
# writes to it (tests/conftest.py `data_as_fill_reads`): `base`, the id of the transition the raising id was made from
# (the longest prefix of it, cut at a `#`, that is a transition's own id), as that transition's `base_of`; `departure`
# on a departure's ask (core.shipper DEPARTURE); `ship`, the repo and role of the Shipper's ask per range; and
# `reply_base`, the `base_of` of the transition that answered it.
DEPARTURE = "mandately:departure/"
AGAIN = ":again:"
SHIP_ASK = re.compile(r"#ship:(?P<repo>[^:@#]+):(?P<role>[^:@#]+)(?:@[^:@#]+)?$")


def fill_row(data: dict, transition: Callable[[str], dict | None]) -> dict:
    """What an ask row recorded before schema 4 keeps, read from its event id and reply; `transition(event_id)` is the
    data of a transition with that event id (filled), None when there is none. Only the keys its ids give."""
    out: dict = {}
    event = str(data.get("event") or "")
    cuts = [i for i, ch in enumerate(event) if ch == "#"]
    for i in reversed(cuts):
        made = transition(event[:i])
        if made is not None:
            out["base"] = made.get(ledger.BASE) or event[:i]
            break
    if AGAIN in event and data.get("rule") == "check.ask":     # the merge check's ask asked anew (core.watch AGAIN)
        out["base"] = event.split(AGAIN, 1)[0]
    if event.startswith(DEPARTURE):
        out["departure"] = True
    if (m := SHIP_ASK.search(event)) is not None:
        out["ship"] = {"repo": m["repo"], "role": m["role"]}
    if data.get("reply"):                       # the answering word's base; with no transition (removed by retention),
        made = transition(str(data["reply"]))   # its own id, a copy's cut where its key starts (ledger FORWARDED)
        out["reply_base"] = (made or {}).get(ledger.BASE) or str(data["reply"]).split(ledger.FORWARDED, 1)[0]
    return out


# A Mandately before schema 4 writes a transition without `data`: one still running when the step commits (a watch
# holding its connection) must fail at once, never leave an entry the fill did not read. So the column has no default:
# Postgres holds it NOT NULL, and SQLite, which cannot change a column, refuses such an insert by a trigger.
OLD_WRITER = ("This ledger is at schema 4, and a Mandately before it tried to record on it: stop it, and run the "
              "Mandately that moved the ledger.")
SQLITE_TO_4 = ("ALTER TABLE transitions ADD COLUMN data TEXT",
               "CREATE TRIGGER IF NOT EXISTS transitions_data BEFORE INSERT ON transitions WHEN NEW.data IS NULL "
               f"BEGIN SELECT RAISE(ABORT, '{OLD_WRITER}'); END")
POSTGRES_TO_4 = ('ALTER TABLE transitions ADD COLUMN data TEXT COLLATE "C"',)


def _to_4(store: str, placeholder: str) -> Callable[[Callable], None]:
    def step(execute: Callable) -> None:
        if not has_data(store, execute):
            for stmt in SQLITE_TO_4 if store == "sqlite" else POSTGRES_TO_4:
                execute(stmt)
        # every entry without data, and one recorded with none that its id says holds some: a step run again reads
        # what an old writer slipped in before the column was held
        fill_empty(execute, placeholder, "data IS NULL OR data = '{}'")
        if store == "postgres":
            execute("ALTER TABLE transitions ALTER COLUMN data SET NOT NULL")
        fill_rows(execute, placeholder)
    return step


def fill_empty(execute: Callable, placeholder: str, where: str = "data = '{}'") -> None:
    """Fill each entry `where` selects that its id says holds data (`fill`), marked FILLED, and give one with no data
    column value (NULL) an empty one: the step to 4, and the step to 6 for entries recorded with none since."""
    for r in execute(f"SELECT {ledger.BASE_COLUMNS}, data FROM transitions WHERE {where} ORDER BY seq").fetchall():
        d = fill(ledger.SQLiteLedger._transition(r[1:13]))
        if d or r[13] is None:
            execute(f"UPDATE transitions SET data = {placeholder} WHERE seq = {placeholder}",
                    (ledger.data_text(d), r[0]))


def fill_rows(execute: Callable, placeholder: str) -> None:
    """Give each ask row recorded before schema 4 what `fill_row` reads from its ids, once its transitions are filled:
    the step to 4, and a replay's copy of an older export (core.replay `load`). A key the row has is kept."""
    made: dict = {}                             # a transition's data by its event id, as filled
    for e, d in execute("SELECT event, data FROM transitions ORDER BY seq").fetchall():
        made.setdefault(e, json.loads(d or "{}"))
    for rid, d in execute("SELECT id, data FROM rows WHERE kind = 'ask' ORDER BY id").fetchall():
        was = json.loads(d or "{}")
        data = _acts_row(was)                   # a time limit's ask: the wait's event beside its key
        data = {**data, **{k: v for k, v in fill_row(data, made.get).items() if k not in data}}
        if data != was:
            execute(f"UPDATE rows SET data = {placeholder} WHERE id = {placeholder}",
                    (json.dumps(data, sort_keys=True), rid))


# --- 4 to 5: a person's own settings in `prefs`, beside the ledger and outside its chain (core.prefs, STK-3904) -------
# A table of its own: no row, transition or meta entry is written, so what `run` checks around the step stays the same.
POSTGRES_PREFS = """CREATE TABLE IF NOT EXISTS prefs (
  person TEXT COLLATE "C" PRIMARY KEY, theme TEXT COLLATE "C" NOT NULL DEFAULT 'system',
  asks_only INTEGER NOT NULL DEFAULT 0, quiet_from TEXT COLLATE "C", quiet_until TEXT COLLATE "C",
  updated TEXT COLLATE "C" NOT NULL
)"""


def _to_5(ddl: str) -> Callable[[Callable], None]:
    def step(execute: Callable) -> None:
        execute(ddl)
    return step


# --- 5 to 6: the entries recorded at schema 4 or 5 with no data whose event id says they hold some (STK-5810) --------
# `ask.withdrawn` recorded a bare `ui:<id>`, a word given on the stack's page, as its own id with no data until
# STK-5810, so `evidence.chain.verify` with the fill named the first of them and the signed export refused the ledger
# (10 entries on one team's stack, 2026-12-11 to 12-13). The step fills them from their ids as the step to 4 did: no
# link moves, and the chain holds again (`run` lets a step mend it). Nothing else is written.
def _to_6(placeholder: str) -> Callable[[Callable], None]:
    def step(execute: Callable) -> None:
        fill_empty(execute, placeholder)
    return step


STEPS: list[Step] = [Step(4, sqlite=_to_4("sqlite", "?"), postgres=_to_4("postgres", "%s")),
                     Step(5, sqlite=_to_5(ledger.PREFS), postgres=_to_5(POSTGRES_PREFS)),
                     Step(6, sqlite=_to_6("?"), postgres=_to_6("%s"))]


class MigrationError(RuntimeError):
    """A step changed what a migration must keep, or failed; the ledger was left at the version before it."""


def version_of(value: str | None) -> int | None:
    """A schema version as stored in `meta`, as a number; None when it is not one."""
    return int(value) if value is not None and value.isdigit() else None


def pending(current: str) -> list[Step]:
    """The steps from schema `current` to `ledger.SCHEMA_VERSION`, in order. Raises MigrationError when the list has a
    gap, so a ledger is never labelled with a version whose steps did not run."""
    have, want = int(current), int(ledger.SCHEMA_VERSION)
    steps = [s for s in STEPS if have < s.to <= want]
    if [s.to for s in steps] != list(range(have + 1, want + 1)):
        raise MigrationError(f"This Mandately has no complete list of steps from schema {current} to "
                             f"{ledger.SCHEMA_VERSION}. Nothing was changed.")
    return steps


def snapshot(execute: Callable, store: str = "sqlite") -> dict[str, Any]:
    """What a migration must keep, read through `execute` in the open transaction. Its chain check reads filled data
    again from each event id (`fill`), so a step that filled it wrongly is undone."""
    counts = {t: execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("rows", "transitions", "erased")}
    meta = [tuple(r) for r in execute("SELECT key, value FROM meta WHERE key <> 'schema' ORDER BY key").fetchall()]
    last = execute("SELECT seq, hash FROM (SELECT seq, hash FROM transitions UNION ALL SELECT seq, hash FROM erased) "
                   "AS links ORDER BY seq DESC LIMIT 1").fetchone()
    return {"counts": counts, "meta": meta, "last": tuple(last) if last else None,
            "chain": chain.verify(entries(execute, store), refill=fill)}


def entries(execute: Callable, store: str = "sqlite", erased: bool = True) -> list:
    """The chain's entries in seq order, read through `execute` at the ledger's own schema: a transition of a ledger
    before schema 4 reads as the step to 4 will fill it; `erased` False for a ledger from before retention."""
    carries = has_data(store, execute)
    kept = [(r[0], ledger.SQLiteLedger._transition(r[1:])) for r in execute(
        f"SELECT {ledger.TRANSITION_COLUMNS if carries else ledger.BASE_COLUMNS} FROM transitions ORDER BY seq"
    ).fetchall()]
    if not carries:
        for _, t in kept:
            t.data = fill(t)
    gone = [(s, chain.Erased(h)) for s, h in execute("SELECT seq, hash FROM erased ORDER BY seq").fetchall()] \
        if erased else []
    return list(heapq.merge(kept, gone, key=lambda e: e[0]))


def _differences(before: dict, after: dict) -> list[str]:
    out = [f"{t} went from {before['counts'][t]} to {after['counts'][t]}" for t in before["counts"]
           if before["counts"][t] != after["counts"][t]]
    if before["last"] != after["last"]:
        out.append(f"the last entry went from {before['last']} to {after['last']}")
    if before["meta"] != after["meta"]:
        out.append("the cursors or marks changed")
    if before["chain"] != after["chain"] and after["chain"]:      # mended is kept: it broke before and holds now
        out.append(f"the chain check went from {before['chain'] or 'holds'} to {after['chain'] or 'holds'}")
    return out


def run(store: str, execute: Callable, transaction: Callable[[], AbstractContextManager],
        read_version: Callable[[], str | None]) -> list[int]:
    """Bring a ledger to `ledger.SCHEMA_VERSION`, one step per transaction, and return the versions it reached.

    `transaction()` opens the store's write transaction (taking its locks); inside it the version is read again, so a
    step another process ran meanwhile is not run twice."""
    current = read_version()
    if version_of(current) is None:
        raise MigrationError(f"The ledger's schema is {current!r}, which is no version Mandately knows.")
    done = []
    for step in pending(current):
        with transaction():
            now = version_of(read_version())
            if now is not None and now >= step.to:
                continue
            before = snapshot(execute, store)
            try:
                step.apply(store, execute)
            except Exception as e:
                raise MigrationError(f"The step to schema {step.to} failed ({e}). The ledger is still at schema "
                                     f"{step.to - 1}, as it was.") from e
            execute("INSERT INTO meta VALUES ('schema', '%d') ON CONFLICT (key) DO UPDATE SET value = excluded.value"
                    % step.to)
            changed = _differences(before, snapshot(execute, store))
            if changed:
                raise MigrationError(f"The step to schema {step.to} changed what it must keep: {'; '.join(changed)}. "
                                     f"It was undone, and the ledger is still at schema {step.to - 1}.")
        done.append(step.to)
    return done
