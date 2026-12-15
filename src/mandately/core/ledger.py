# SPDX-License-Identifier: BUSL-1.1
"""The ledger: one row per unit of work, the same shape for every kind, and a transition for every change.

The ledger is the record, not the orchestrator. Every report reads it and nothing else. A team may add states,
owners, timeouts or a kind in its policy; it never changes the row shape.

Core kinds: request (a piece of work on the board), build (a sub-issue), run (an agent's run), land (a change on its
way to main), ship (a release), spend (a budget's month: core.spend's daily reading, with no cost of its own, or a
bill a connection writes with its cost), incident (an alert that fired, with its board issue: core.incidents), step
(one thing a person does), ask (a person's word asked for on the
board, open until someone who holds the right replies: core.asks), agent (an agent's definition, with each version
pushed to the board: core.agents), skill (one of the team's skills, with each version pushed and the agents holding
it: core.skills), box (a test box the Minter started for a change, with each check run on it: core.minter), proposal
(a change to the rules the watch proposed because an ask kept getting the same answer, with its pull request, and a
person's Not now or Never propose this on a pattern forming, which never closes: core.proposals), literacy (one person's training record: the topic, the date, an evidence reference and the date it is
valid until: core.metrics.literacy), rotation (one of the team's keys, by name only, with the day it is due to be
rotated: evidence.rotation), canary (one test of the Steward with a planted instruction, and its result:
core.steward), export (one signed export of the ledger made from the stack's page: who made it and when, the signer and
what it held: cli/admin.py `record`), project (a board project with an outcome list: its state the stage it is at,
each move a transition on a person's exit word: core.checks opens it, core.projects moves it), main (a check the
default branch requires that ended red on it, or with no verdict, open until it is green there again: core.mainline),
finding (one thing `mand health` finds, by its kind and subject, from when it was first seen to when it was last seen,
resolved once a pass of the watch finds it no more: core.health `keep`), repeat (a kind of finding back so often
that the watch files one request for it, open until that request closes: core.repeats).
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Protocol

from mandately.evidence import chain

KINDS = ("request", "build", "run", "land", "ship", "spend", "incident", "step", "ask", "agent", "skill", "box",
         "proposal", "literacy", "rotation", "canary", "seat", "export", "draft", "project", "main", "finding",
         "repeat", "deputy", "doctor", "train")    # `train`: a train's or a departure's record (core.trains)
VERDICTS = ("proceed", "ask", "refuse", "record")
# A word said on one row for others (`release STK-2 STK-3`, a `go` on an ask issue) is recorded again on each row it
# is for, under the event id `<event>#for:<ref>`: a copy, which the reports count once, where it was said. The copy
# carries the ref in `data[FOR]` and the word's own id in `data[BASE]`: nothing reads either back out of its id.
FORWARDED = "#for:"
BASE = "base"       # a transition's data key: the id of the word or comment its own id was made from by a suffix (a
#                     copy for another issue, a lever word's record, a box word's): what `base_of` reads
FOR = "for"         # a forwarded copy's data key: the issue key it was recorded for (FORWARDED)
VIA = "via"         # a word's data key: where it was given, `ui` on the stack's page (core.words); none on the board
DEPUTY = "deputy"   # a word's data key: the deputy whose word counted as its person's (core.deputies)
ALLOWED_BY = "allowed_by"   # beside it: the standing consent lines that allowed it


def base_of(t) -> str:
    """The event id transition `t` was made from: its data's `base`, else its own event id."""
    return (t.data or {}).get(BASE) or t.event


def key_of(row_id: str) -> str:
    """The issue a row's id names: `board:WX-1/asks/...` names WX-1."""
    return row_id.removeprefix("board:").split("/", 1)[0]


def forwarded(t) -> bool:
    """Is `t` a word's copy for another issue (FORWARDED), which the reports count once, where it was said?"""
    return FOR in (t.data or {})


def given_in(event) -> dict:
    """The data of a transition recorded under incoming event `event`'s own id: where it was given (`via`), as its
    `said_in` says (core.words), and, for a deputy's word that counts as its person's (core.deputies `stand_in`), the
    deputy and what allowed it; else nothing."""
    data = getattr(event, "data", None) or {}
    said = data.get("said_in")
    return {**({VIA: str(said)} if said else {}),
            **({DEPUTY: str(data[DEPUTY]), ALLOWED_BY: str(data.get(ALLOWED_BY) or "")} if data.get(DEPUTY) else {})}


def carried(t) -> dict:
    """What a record made under transition `t`'s own event id keeps of `t`'s data: its base, the issue a copy is for,
    and where it was given, so it reads as `t` does (an ask answered by a word's copy is that copy's record)."""
    return {k: t.data[k] for k in (BASE, FOR, VIA) if k in (t.data or {})}


def made_from(t, suffix: str, **values) -> tuple[str, dict]:
    """The event id and data of a record made from transition `t` (a word's, a comment's): `t`'s id with `suffix`, as
    the dedupe needs it, and data that carries `t`'s base and where it was given (`via`), and `values`."""
    keep = {VIA: t.data[VIA]} if VIA in (t.data or {}) else {}
    return f"{t.event}{suffix}", {**keep, BASE: base_of(t), **values}


def copy_for(event_id: str, key: str, t=None) -> tuple[str, dict]:
    """The event id and data of a word's copy for issue `key`: `<event_id>#for:<key>`, and both values as data, with
    where the word was given when `t` is its transition."""
    via = {VIA: t.data[VIA]} if t is not None and VIA in (t.data or {}) else {}
    return f"{event_id}{FORWARDED}{key}", {**via, BASE: event_id, FOR: key}


def _iso(dt: datetime | None) -> str | None:
    return None if dt is None else dt.astimezone(timezone.utc).isoformat()


def _dt(s: str | None) -> datetime | None:
    return None if s is None else datetime.fromisoformat(s)


def counted(ledger, table: str) -> None:
    """Count one read of every row of `table`, or of every mark (`meta`), on the store's `full_reads`: what a test
    holds a pass of the watch and a dashboards write to (STK-4414). Nothing on a ledger that keeps no count."""
    seen = getattr(ledger, "full_reads", None)
    if seen is not None:
        seen[table] = seen.get(table, 0) + 1


@dataclass
class Row:
    id: str                         # stable: "<source>:<ref>", e.g. "board:WX-12", "git:api#41"
    kind: str                       # one of KINDS
    state: str                      # the policy's state name
    opened: datetime
    updated: datetime
    owner: str | None = None        # who the current wait is on (a person, an agent, a team)
    closed: datetime | None = None
    impact: str | None = None       # the policy's impact class, when known
    consent: dict = field(default_factory=dict)
    cost: float | None = None       # in the policy's currency
    outcome: str | None = None      # done, cancelled, merged, reverted...
    refs: list[str] = field(default_factory=list)   # other rows it belongs to or names
    data: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"row kind {self.kind!r} is not one of {KINDS}")


@dataclass
class Transition:
    row_id: str
    at: datetime
    to_state: str
    actor: str                      # who made it happen
    actor_type: str                 # person, agent, bot
    from_state: str | None = None
    event: str = ""                 # the event id that caused it
    verdict: str = "record"         # what the policy says about it: one of VERDICTS
    rule: str = ""                  # the policy line behind the verdict ("classes.D.merge")
    reason: str = ""                # one sentence a person can read
    agrees: bool | None = None      # watch mode: did what happened match the verdict? None when nothing to judge
    hash: str = ""                  # its link in the ledger's hash chain (evidence.chain), set when recorded
    data: dict = field(default_factory=dict)    # the values it carries, by key: what a reader reads, never the event
    #                                 id, which is only what the dedupe needs (schema 4; evidence.chain on its hash)


class Ledger(Protocol):
    def put(self, row: Row) -> None: ...
    def get(self, row_id: str) -> Row | None: ...
    def rows(self, kind: str | None = None, since: datetime | None = None, open_only: bool = False) -> Iterator[Row]: ...
    def record(self, t: Transition) -> bool: ...
    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]: ...
    def chain(self) -> Iterator[tuple[int, Transition]]: ...
    def erase(self, row_id: str, record: Transition) -> list[int] | None: ...
    def cursor(self, name: str) -> datetime | None: ...
    def set_cursor(self, name: str, at: datetime) -> None: ...
    def marks(self, prefix: str) -> dict[str, str]: ...
    def set_mark(self, name: str, value: str | None) -> None: ...


# A person's own settings (core.prefs): beside the ledger and outside its chain, one row per signed-in person.
PREFS = """CREATE TABLE IF NOT EXISTS prefs (
  person TEXT PRIMARY KEY, theme TEXT NOT NULL DEFAULT 'system', asks_only INTEGER NOT NULL DEFAULT 0,
  quiet_from TEXT, quiet_until TEXT, updated TEXT NOT NULL
)"""
SCHEMA = """
CREATE TABLE IF NOT EXISTS rows (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, state TEXT NOT NULL, owner TEXT,
  opened TEXT NOT NULL, updated TEXT NOT NULL, closed TEXT, impact TEXT,
  consent TEXT NOT NULL DEFAULT '{}', cost REAL, outcome TEXT,
  refs TEXT NOT NULL DEFAULT '[]', data TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS transitions (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  row_id TEXT NOT NULL REFERENCES rows(id), at TEXT NOT NULL,
  from_state TEXT, to_state TEXT NOT NULL, actor TEXT NOT NULL, actor_type TEXT NOT NULL,
  event TEXT NOT NULL DEFAULT '', verdict TEXT NOT NULL, rule TEXT NOT NULL DEFAULT '',
  reason TEXT NOT NULL DEFAULT '', agrees INTEGER, hash TEXT, data TEXT NOT NULL,
  UNIQUE (row_id, event, to_state)
);
CREATE INDEX IF NOT EXISTS transitions_at ON transitions(at);
CREATE INDEX IF NOT EXISTS rows_open ON rows(kind) WHERE closed IS NULL;
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS erased (seq INTEGER PRIMARY KEY, hash TEXT NOT NULL);
""" + PREFS + ";\n"
SCHEMA_VERSION = "6"        # 2: transitions carry their link in the hash chain; 3: retention leaves `erased` entries;
#                             4: transitions carry their values in `data` (core.migrations, the step to 4);
#                             5: a person's own settings in `prefs`, outside the chain (core.prefs, the step to 5);
#                             6: entries recorded since with no data their ids give are filled (the step to 6)
# A new version comes with its step in core.migrations.STEPS and its row in docs/reference/changelog.md.


class SchemaMismatch(RuntimeError):
    """The ledger is at a schema this Mandately does not open: newer than it reads, or older and not upgraded yet."""


def newer_message(store: str, version: str) -> str:
    return (f"This {store} ledger is at schema {version}, newer than this Mandately, which reads schema "
            f"{SCHEMA_VERSION}. A newer Mandately wrote it, so use that version, or a later one. Nothing was changed.")


# The link the next transition hangs from: the last entry's hash, whether it was kept or removed by retention.
LAST_LINK = ("SELECT hash FROM (SELECT seq, hash FROM transitions UNION ALL SELECT seq, hash FROM erased) "
             "ORDER BY seq DESC LIMIT 1")
BASE_COLUMNS = "seq, row_id, at, to_state, actor, actor_type, from_state, event, verdict, rule, reason, agrees, hash"
TRANSITION_COLUMNS = BASE_COLUMNS + ", data"     # BASE_COLUMNS alone: a ledger before schema 4, which has no `data`


def rows_sql(ledger, columns: str, mark: str, kind: str | None, since: datetime | None,
             open_only: bool) -> tuple[str, list]:
    """The query and arguments of a store's `rows`, before its order, with the driver's placeholder `mark` (`?`, `%s`).
    `open_only` reads through the index `rows_open`; anything else reads the table whole, counted (`counted`)."""
    q, args = f"SELECT {columns} FROM rows WHERE 1=1", []
    if kind:
        q, args = q + f" AND kind = {mark}", args + [kind]
    if since:
        q, args = q + f" AND updated >= {mark}", args + [_iso(since)]
    if open_only:
        q += " AND closed IS NULL"           # open work, not the ledger whole (STK-4742)
    else:
        counted(ledger, "rows")             # no index serves a kind or a time: each reads the table whole
    return q, args


def transitions_sql(ledger, mark: str, row_id: str | None, since: datetime | None) -> tuple[str, list]:
    """The query and arguments of a store's `transitions`, before its order, as `rows_sql`."""
    q, args = f"SELECT {TRANSITION_COLUMNS} FROM transitions WHERE 1=1", []
    if row_id:
        q, args = q + f" AND row_id = {mark}", args + [row_id]
    if since:
        q, args = q + f" AND at >= {mark}", args + [_iso(since)]
    if not row_id and not since:
        counted(ledger, "transitions")
    return q, args


def schema_of(db) -> str | None:
    """The schema version a store's `meta` holds, or None before it holds one."""
    r = db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
    return r[0] if r else None


def data_text(data: dict) -> str:
    """A transition's data as the stores keep it: sorted JSON."""
    return json.dumps(data or {}, sort_keys=True, ensure_ascii=False)


OPEN_WAIT_S = 5.0     # how long an open waits for another connection's lock: sqlite3's default busy timeout


class SQLiteLedger:
    """The ledger in one SQLite file: what a self-hosted install uses. Postgres comes with the hosted core."""
    PLACEHOLDER = "?"           # its parameters' style, for a reader beside the ledger (core.reads)

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.full_reads: dict[str, int] = {}    # reads of every row of a table, by table (`counted`)
        self.db = sqlite3.connect(str(path), timeout=OPEN_WAIT_S)
        # Write-ahead logging: a reader (`mand report`) never waits for a writer (`mand watch`), and a record costs
        # no fsync of its own. The file keeps -wal and -shm companions beside it; copy the ledger with them.
        self._wal()
        self.db.execute("PRAGMA synchronous=NORMAL")
        self._refuse_newer()
        if not self._current():             # reads only, so opening a current ledger never takes a write lock
            self.db.executescript(SCHEMA)
            self._migrate()

    def _wal(self) -> None:
        """Switch the file to WAL, waiting while another connection holds it. SQLite answers the switch "database is
        locked" at once, without the busy timeout, when another open of a new file is writing the schema: the switch
        holds a read lock while it asks for the write lock, and waiting there could deadlock. A failed switch changed
        nothing, so it is tried again until OPEN_WAIT_S has passed (STK-3120: six threads opening one new file failed
        20 times in 150 rounds)."""
        deadline = time.monotonic() + OPEN_WAIT_S
        while True:
            try:
                self.db.execute("PRAGMA journal_mode=WAL")
                return
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) or time.monotonic() >= deadline:
                    raise
                time.sleep(0.01)

    def _refuse_newer(self) -> None:
        """A ledger a newer Mandately wrote is left as it is: migrating it here would label it with an older schema."""
        has_meta = self.db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'meta'").fetchone()
        version = self._version() if has_meta else None
        if version is not None and not (version.isdigit() and int(version) <= int(SCHEMA_VERSION)):
            raise SchemaMismatch(newer_message("SQLite", version))

    def _current(self) -> bool:
        """The ledger is at SCHEMA_VERSION: nothing to create or migrate. An unhashed transition in a current ledger
        stays unhashed, for `chain.verify` to name: linking it on open would hide an edit."""
        tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {"rows", "transitions", "meta", "erased"} <= tables:
            return False
        if "hash" not in {r[1] for r in self.db.execute("PRAGMA table_info(transitions)")}:
            return False
        return self._version() == SCHEMA_VERSION

    def _version(self) -> str | None:
        return schema_of(self.db)

    def _migrate(self) -> None:
        """Bring an older ledger to SCHEMA_VERSION: to schema 3 by the steps from before any release, then by
        `core.migrations.STEPS`, one transaction each. 1 to 2 adds the hash column and links the transitions recorded
        before the chain existed, in seq order, once: the schema version moves on in the same transaction, so a later
        open links nothing. 2 to 3 adds the `erased` table (SCHEMA creates it) and changes no entry. Safe to run again
        after a failure part way."""
        from mandately.core import migrations

        if "hash" not in {r[1] for r in self.db.execute("PRAGMA table_info(transitions)")}:
            self.db.execute("ALTER TABLE transitions ADD COLUMN hash TEXT")
            self.db.commit()
        if self._version() in (None, "1", "2"):
            with self._write():
                if self._version() in (None, "1"):     # only a ledger from before the chain is linked
                    prev = chain.GENESIS
                    for seq, t in list(self._entries(BASE_COLUMNS)):
                        if not t.hash:
                            t.hash = chain.link(prev, t)
                            self.db.execute("UPDATE transitions SET hash = ? WHERE seq = ?", (t.hash, seq))
                        prev = t.hash
                self.db.execute("INSERT INTO meta VALUES ('schema', ?) ON CONFLICT(key) DO UPDATE SET value = "
                                "excluded.value", (migrations.FIRST,))
        migrations.run("sqlite", self.db.execute, self._write, self._version)

    @contextmanager
    def _write(self) -> Iterator[None]:
        """One write transaction: committed when the block ends, rolled back when it raises."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def put(self, row: Row) -> None:
        self.db.execute(
            "INSERT INTO rows VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "kind=excluded.kind, state=excluded.state, owner=excluded.owner, updated=excluded.updated, "
            "closed=excluded.closed, impact=excluded.impact, consent=excluded.consent, cost=excluded.cost, "
            "outcome=excluded.outcome, refs=excluded.refs, data=excluded.data",
            (row.id, row.kind, row.state, row.owner, _iso(row.opened), _iso(row.updated), _iso(row.closed),
             row.impact, json.dumps(row.consent, sort_keys=True), row.cost, row.outcome,
             json.dumps(row.refs), json.dumps(row.data, sort_keys=True)))
        self.db.commit()

    def get(self, row_id: str) -> Row | None:
        cur = self.db.execute("SELECT * FROM rows WHERE id = ?", (row_id,))
        r = cur.fetchone()
        return None if r is None else self._row(r)

    def rows(self, kind: str | None = None, since: datetime | None = None, open_only: bool = False) -> Iterator[Row]:
        """The rows, read whole before the first is handed on, as the Postgres ledger reads them: a statement left open
        while its caller puts a row would make that put upgrade a read older than another connection's write, which
        SQLite refuses at once with "database is locked", whatever the busy timeout (STK-3765: the watch's pass beside
        the stack's page). `open_only`: the open rows alone (`closed` unset), read through the index `rows_open`, where a
        caller wants open work: the closed ones are most of a ledger (STK-4742)."""
        q, args = rows_sql(self, "*", "?", kind, since, open_only)
        for r in self.db.execute(q + " ORDER BY opened", args).fetchall():
            yield self._row(r)

    def record(self, t: Transition) -> bool:
        """Append a transition. The same event moving the same row to the same state is recorded once; returns
        False for that repeat, so a re-read of the same history changes nothing."""
        if t.verdict not in VERDICTS:
            raise ValueError(f"verdict {t.verdict!r} is not one of {VERDICTS}")
        t = replace(t, at=t.at.astimezone(timezone.utc), agrees=None if t.agrees is None else bool(t.agrees))
        self.db.execute("BEGIN IMMEDIATE")      # the last link and the new one in one write: no fork
        try:
            last = self.db.execute(LAST_LINK).fetchone()
            cur = self.db.execute(
                "INSERT OR IGNORE INTO transitions (row_id, at, from_state, to_state, actor, actor_type, event, "
                "verdict, rule, reason, agrees, hash, data) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (t.row_id, _iso(t.at), t.from_state, t.to_state, t.actor, t.actor_type, t.event, t.verdict, t.rule,
                 t.reason, None if t.agrees is None else int(t.agrees),
                 chain.link(last[0] if last and last[0] else chain.GENESIS, t), data_text(t.data)))
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        return cur.rowcount == 1

    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]:
        q, args = transitions_sql(self, "?", row_id, since)
        for r in self.db.execute(q + " ORDER BY at, seq", args).fetchall():      # read whole, as `rows`
            yield self._transition(r[1:])

    def chain(self) -> Iterator[tuple[int, Transition | chain.Erased]]:
        """Every transition with its seq, in the order recorded, and an `Erased` entry for each one retention removed:
        what `evidence.chain.verify` reads."""
        yield from self._links()

    def _entries(self, columns: str = TRANSITION_COLUMNS) -> Iterator[tuple[int, Transition]]:
        counted(self, "transitions")
        for r in self.db.execute(f"SELECT {columns} FROM transitions ORDER BY seq").fetchall():
            yield r[0], self._transition(r[1:])

    def _links(self) -> Iterator[tuple[int, Transition | chain.Erased]]:
        """Every entry in seq order: the transitions kept, and what retention left of those it removed."""
        kept, gone = self._entries(), iter(self.db.execute("SELECT seq, hash FROM erased ORDER BY seq").fetchall())
        k, g = next(kept, None), next(gone, None)
        while k or g:
            if g is None or (k is not None and k[0] < g[0]):
                yield k
                k = next(kept, None)
            else:
                yield g[0], chain.Erased(g[1])
                g = next(gone, None)

    def erase(self, row_id: str, record: Transition) -> list[int] | None:
        """Remove a row and its transitions, and append `record`, the erasure record, in one write. Each transition
        removed leaves its seq and hash in `erased`, so the chain holds; `record` gets the event id and the data that
        name those seqs. An earlier erasure record of the same row id is kept. Returns the seqs removed, or None when
        there is no such row."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.db.execute("SELECT 1 FROM rows WHERE id = ?", (row_id,)).fetchone() is None:
                self.db.rollback()
                return None
            seqs = [s for s, t in ((r[0], self._transition(r[1:])) for r in self.db.execute(
                f"SELECT {TRANSITION_COLUMNS} FROM transitions WHERE row_id = ? ORDER BY seq", (row_id,)).fetchall())
                if not chain.erased_seqs(t)]
            for s in seqs:
                self.db.execute("INSERT INTO erased SELECT seq, hash FROM transitions WHERE seq = ?", (s,))
                self.db.execute("DELETE FROM transitions WHERE seq = ?", (s,))
            self.db.execute("DELETE FROM rows WHERE id = ?", (row_id,))
            t = replace(record, row_id=row_id, at=record.at.astimezone(timezone.utc), to_state=chain.ERASED,
                        event=chain.erasure_event(seqs), data={**record.data, **chain.erasure_data(seqs)})
            last = self.db.execute(LAST_LINK).fetchone()
            self.db.execute(
                "INSERT INTO transitions (row_id, at, from_state, to_state, actor, actor_type, event, verdict, rule, "
                "reason, agrees, hash, data) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (t.row_id, _iso(t.at), t.from_state, t.to_state, t.actor, t.actor_type, t.event, t.verdict, t.rule,
                 t.reason, None if t.agrees is None else int(t.agrees),
                 chain.link(last[0] if last and last[0] else chain.GENESIS, t), data_text(t.data)))
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        return seqs

    @staticmethod
    def _transition(r: tuple) -> Transition:
        """A transition from its columns after `seq`, as TRANSITION_COLUMNS reads them (BASE_COLUMNS: no data)."""
        return Transition(row_id=r[0], at=_dt(r[1]), to_state=r[2], actor=r[3], actor_type=r[4], from_state=r[5],
                          event=r[6], verdict=r[7], rule=r[8], reason=r[9], agrees=None if r[10] is None else bool(r[10]),
                          hash=r[11] or "", data=json.loads(r[12]) if len(r) > 12 and r[12] else {})

    def cursor(self, name: str) -> datetime | None:
        """Where a reader stopped (e.g. "watch:board"), so the next pass starts there."""
        r = self.db.execute("SELECT value FROM meta WHERE key = ?", (f"cursor:{name}",)).fetchone()
        return None if r is None else datetime.fromisoformat(r[0])

    def set_cursor(self, name: str, at: datetime) -> None:
        self.db.execute("INSERT INTO meta VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (f"cursor:{name}", _iso(at)))
        self.db.commit()

    def marks(self, prefix: str) -> dict[str, str]:
        """The marks whose names start with `prefix`, by name: what a pass last did outside the ledger (e.g. the merge
        check last posted on a change, "check:<ref>"). Beside the cursors, never a row, so no report counts them."""
        if not prefix:
            counted(self, "meta")
        rows = self.db.execute("SELECT key, value FROM meta WHERE key >= ? AND key < ?",
                               (f"mark:{prefix}", f"mark:{prefix}\uffff")).fetchall()
        return {k.removeprefix("mark:"): v for k, v in rows}

    def set_mark(self, name: str, value: str | None) -> None:
        """Keep the mark `name`, or drop it when `value` is None."""
        if value is None:
            self.db.execute("DELETE FROM meta WHERE key = ?", (f"mark:{name}",))
        else:
            self.db.execute("INSERT INTO meta VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                            (f"mark:{name}", value))
        self.db.commit()

    @staticmethod
    def _row(r: tuple) -> Row:
        return Row(id=r[0], kind=r[1], state=r[2], owner=r[3], opened=_dt(r[4]), updated=_dt(r[5]),
                   closed=_dt(r[6]), impact=r[7], consent=json.loads(r[8]), cost=r[9], outcome=r[10],
                   refs=json.loads(r[11]), data=json.loads(r[12]))
