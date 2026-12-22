# SPDX-License-Identifier: BUSL-1.1
"""The read side of the ledger (STK-3176): what the stack's screens read, kept beside the ledger, outside its hash chain,
so a screen opens in about a second and the issue page in a few hundred milliseconds whatever the ledger's size.

The evidence stays the ledger's rows and transitions; everything here is made from them and made again when it is
missing or its version changed (`VERSION`). Four parts:

- `Snapshot`: the ledger read once into memory, the same `Ledger` contract for reading (rows in the order the store
  gives them, transitions by time then seq), with what the reports derive from it kept once per snapshot (`memo`):
  each row's transitions, the board issues, the oversight acts. A screen reads it as it reads the ledger, so it shows
  the same numbers; it never writes rows or transitions (marks and cursors go to the ledger it was read from).
- The change feed (`read_changes`): every insert, update or delete of a row or a transition that changes something adds
  the row's id, and every mark that changes its key, by triggers on the ledger's tables, whoever writes (the watch, the
  page, a `mand` command); a write that leaves every column as it was adds nothing, and so does a mark that only says a
  clock moved (`BEATS`). A snapshot moves on by reading only the rows the feed names since it was read
  (`Keeper.advance`), so a pass costs its own changes.
- `Shared`: the ledger as one pass of the watch reads it (STK-3484): one snapshot for every step of the pass, moved on
  by the feed between passes and by the pass's own writes within one, so a row is read from the store once a pass. A
  write of the dashboards reads through one too (cli/dashboards.py `write_rows`, STK-4414).
- The read tables: `read_lineage`, each row by the issues it belongs to on the issue page (its own issue, a parent's
  child, an ask, a run, a pull request, an act of oversight), so the page reads one issue's lineage, timeline and
  minutes by index, kept current by the feed without the snapshot (`Keeper.link`); and `read_store`, each screen as it
  was last read (Overview, Flows, Inbox, Projects, Agents' days, rules forming, the typical cost of work), stamped with
  the feed's position, the rules' version and the time. A request is served the stored screen with that time while
  the feed has not moved past it; once it has, the screen is read in the request, as of the new position, once for the
  requests that ask at once (`Keeper.screen`; the typical cost of work, which the issue page reads, is served however
  far the ledger moved, its re-read queued). A screen is read when a page asks for it, never after a pass
  (STK-4782): the watch reads no screen, and only says that its pass moved the ledger (`Keeper.passed`, `PASSED` in
  read_store); the page, a process of its own (STK-4709), hears it (`Keeper.follow`), its push says so, and each page
  asks again for the screen it shows, read then and kept by the feed's position it was read at.

SQLite and Postgres alike: the same tables, the triggers in each store's own form.
"""
from __future__ import annotations

import bisect
import gc
import heapq
import json
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable, Iterator

from mandately.core.ledger import Row, SQLiteLedger, Transition, _dt, _iso, counted
from mandately.evidence import chain

VERSION = "3"               # the read tables' own version: a change to what they hold or how they are made moves it
#                             (3: the SQLite triggers read the transitions' `data`, ledger schema 4)
ROW_COLUMNS = "id, kind, state, owner, opened, updated, closed, impact, consent, cost, outcome, refs, data"
TRANSITION_COLUMNS = ("seq, row_id, at, to_state, actor, actor_type, from_state, event, verdict, rule, reason, agrees, "
                      "hash, data")


def _postgres(ledger) -> bool:
    """Is it the Postgres store? Told by its placeholder style, never by importing the adapter."""
    return getattr(ledger, "PLACEHOLDER", "?") == "%s"


def _ph(ledger) -> str:
    return getattr(ledger, "PLACEHOLDER", "?")


# --- the snapshot --------------------------------------------------------------------------------------------------
class ReadOnly(TypeError):
    """A snapshot records nothing: a screen reads."""


class Snapshot:
    """The ledger read into memory: `rows`, `get` and `transitions` as the store answers them, `memo` for what is
    derived from them once per snapshot. `live` is the ledger whose marks and cursors it reads and keeps (a screen's own
    connection); rows and transitions are never written through it."""

    def __init__(self, rows: dict[str, Row], order: dict[str, tuple], by_row: dict[str, list[tuple[tuple, Transition]]],
                 live=None, mark: int = 0):
        self._rows = rows                       # id -> Row
        self._order = order                     # id -> its sort key: (opened, rowid) in SQLite, (opened, id) in Postgres
        self._by_row = by_row                   # row id -> [((at, seq), Transition)], in that order
        self.live = live
        self.mark = mark                        # the change feed's position it was read at
        self._memo: dict[Any, Any] = {}
        self._lock = threading.Lock()
        self._sorted: list[Row] | None = None
        self._all: list[tuple[tuple, Transition]] | None = None

    # the Ledger contract, for reading
    def get(self, row_id: str) -> Row | None:
        return self._rows.get(row_id)

    def _ordered(self) -> list[Row]:
        if self._sorted is None:
            self._sorted = sorted(self._rows.values(), key=lambda r: self._order[r.id])
        return self._sorted

    def rows(self, kind: str | None = None, since: datetime | None = None, open_only: bool = False) -> Iterator[Row]:
        for r in (self._open(kind) if open_only else self._kind(kind)):
            if since is None or r.updated >= since:
                yield r

    def _kind(self, kind: str | None) -> list[Row]:
        if kind is None:
            return self._ordered()
        return self.memo(("rows", kind), lambda: [r for r in self._ordered() if r.kind == kind])

    def _open(self, kind: str | None) -> list[Row]:
        """The open rows of `kind` (`closed` unset): what a step reads when it wants open work, once per snapshot. A row
        the pass writes clears the memo, so one it closes is gone from the next read (STK-4742)."""
        return self.memo(("open", kind), lambda: [r for r in self._kind(kind) if r.closed is None])

    def _every(self) -> list[tuple[tuple, Transition]]:
        if self._all is None:
            self._all = sorted((e for ts in self._by_row.values() for e in ts), key=lambda e: e[0])
        return self._all

    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]:
        found = self._by_row.get(row_id, []) if row_id else self._every()
        start = bisect.bisect_left(found, (since, 0), key=lambda e: e[0]) if since else 0
        for _, t in found[start:]:
            yield t

    def chain(self):
        return self.live.chain()

    def cursor(self, name: str):
        return self.live.cursor(name) if self.live is not None else None

    def marks(self, prefix: str) -> dict[str, str]:
        """The marks under `prefix`, read once a snapshot and kept until it writes one (`set_mark`): a screen asks for a
        project's stage mark once for each of its issues, each a query of the store (STK-4742: the rules forming read
        thousands a time). A copy, so a reader may change what it gets."""
        if self.live is None:
            return {}
        if self.memo is None:                   # a Part keeps nothing derived: each read is the store's
            return self.live.marks(prefix)
        return dict(self.memo(("marks", prefix), lambda: self.live.marks(prefix)))

    def set_mark(self, name: str, value: str | None) -> None:
        if self.live is not None:
            self.live.set_mark(name, value)
            if self.memo is not None:
                with self._lock:
                    for key in [k for k in self._memo if isinstance(k, tuple) and k and k[0] == "marks"]:
                        self._memo.pop(key, None)

    def set_cursor(self, name: str, at: datetime) -> None:
        raise ReadOnly("a snapshot of the ledger keeps no cursor")

    def put(self, row: Row) -> None:
        raise ReadOnly("a snapshot of the ledger writes no row")

    def record(self, t: Transition) -> bool:
        raise ReadOnly("a snapshot of the ledger records no transition")

    def erase(self, row_id: str, record: Transition):
        raise ReadOnly("a snapshot of the ledger erases nothing")

    # what is derived from it, once
    def memo(self, key, make: Callable[[], Any]):
        """`make()`'s value under `key`, made once for this snapshot. What it returns is shared: never change it."""
        try:
            return self._memo[key]
        except KeyError:
            pass
        value = make()
        with self._lock:
            return self._memo.setdefault(key, value)

    def over(self, live) -> "Snapshot":
        """The same snapshot, reading and keeping marks and cursors on `live` (another thread's own connection)."""
        s = Snapshot.__new__(Snapshot)
        s.__dict__.update(self.__dict__)
        s.live = live
        return s

    def __len__(self) -> int:
        return len(self._rows)


def memo(ledger, key, make: Callable[[], Any]):
    """`make()` once per snapshot when `ledger` is one, else `make()`: how the reports keep what they derive."""
    keep = getattr(ledger, "memo", None)
    return keep(key, make) if keep is not None else make()


def by_row(ledger) -> dict[str, list[Transition]]:
    """Each row's transitions without erasure records, in the ledger's order (core.metrics `_by_row`, core.engine
    `history`), once per snapshot. Shared: never change what it returns."""
    def make() -> dict[str, list[Transition]]:
        out: dict[str, list[Transition]] = {}
        for t in ledger.transitions():
            if not chain.is_erasure(t):
                out.setdefault(t.row_id, []).append(t)
        return out
    return ledger.memo("by_row", make)


def peek(ledger, kind: str | None = None, open_only: bool = False) -> list[Row]:
    """The rows of `kind` as the store holds them, never copied: for a reader that changes none of them (an index, a
    count, a test of a field). A pass's `Shared` view hands each row out as a copy, so a step may change the row it
    read and put it back; copying every row of a large kind was most of a pass's time (STK-4742). Any other ledger
    reads as it does."""
    if isinstance(ledger, Shared) and not ledger.plain:
        return list(ledger._view().rows(kind, None, open_only))
    return list(ledger.rows(kind, None, open_only))


def look(ledger, row_id: str) -> Row | None:
    """The row `row_id` as the store holds it, never copied: `peek` for one row, for a reader that changes none (a
    lineage climbed for its ids, STK-4782)."""
    return ledger._view().get(row_id) if isinstance(ledger, Shared) and not ledger.plain else ledger.get(row_id)


def mine(ledger, row: Row | None) -> Row | None:
    """A row read by `peek` or `look`, as the reader's own to change and put back: the copy a pass's `Shared` would have
    handed out for it (`Shared.rows`, `get`), so a step reads the rows it may change through `peek` and copies only
    those it goes on to use (STK-4782); any other ledger handed out its own already."""
    if row is not None and isinstance(ledger, Shared) and ledger.copies and not ledger.plain:
        return _copy(row)
    return row


def index(ledger, name, make: Callable[[], Any]):
    """`make()` once per snapshot of the ledger, kept until the pass next writes (`memo`), else `make()` each call: a
    lookup a step builds from `peek` instead of reading a whole kind on every call. Shared: never change it."""
    keep = getattr(ledger, "memo", None)
    return make() if keep is None else keep(("index", name), make)


def kept(ledger, name: str, policy, make: Callable[[], Any]):
    """`make()` once per snapshot and rules (`policy`, held for the snapshot's life), else `make()`."""
    keep = getattr(ledger, "memo", None)
    if keep is None:
        return make()
    ledger.memo(("policy", id(policy)), lambda: policy)
    return keep((name, id(policy)), make)


def _s(text: str | None) -> str | None:
    """One copy of a word the ledger repeats on every row (a state, an actor, a rule): a snapshot holds them all."""
    return None if text is None else sys.intern(text)


def _decode_rows(found) -> tuple[dict[str, Row], dict[str, tuple]]:
    """Rows as the store's `_row` reads them, each with its place in the store's order: (opened, rowid) in SQLite,
    (opened, id) in Postgres. A stored time is its ISO text in UTC, so its order is its datetime's."""
    rows, order = {}, {}
    for raw in found:
        key, r = raw[0], raw[1:]
        row = SQLiteLedger._row(r)
        row.id, row.kind, row.state, row.owner = _s(row.id), _s(row.kind), _s(row.state), _s(row.owner)
        rows[row.id] = row
        order[row.id] = (row.opened, key)
    return rows, order


def _decode_transitions(found, by_row: dict[str, list]) -> None:
    """Transitions as the store's `_transition` reads them, each keyed by (at, seq), the store's order."""
    for r in found:
        t = Transition(row_id=_s(r[1]), at=_dt(r[2]), to_state=_s(r[3]), actor=_s(r[4]), actor_type=_s(r[5]),
                       from_state=_s(r[6]), event=r[7], verdict=_s(r[8]), rule=_s(r[9]), reason=r[10],
                       agrees=None if r[11] is None else bool(r[11]), hash=r[12] or "",
                       data=json.loads(r[13]) if r[13] else {})
        by_row.setdefault(t.row_id, []).append(((t.at, r[0]), t))


def read(ledger, live=None) -> Snapshot:
    """The whole ledger, read once: two queries on a store, its own reads on any other `Ledger`."""
    db = getattr(ledger, "db", None)
    if db is None:                              # any other Ledger: its own order, by position
        rows = {}
        order = {}
        for i, r in enumerate(ledger.rows()):
            rows[r.id], order[r.id] = r, (r.opened, i)
        by_row: dict[str, list] = {}
        for i, t in enumerate(ledger.transitions()):
            by_row.setdefault(t.row_id, []).append(((t.at, i), t))
        return Snapshot(rows, order, by_row, live or ledger)
    mark = position(ledger)
    key = "id" if _postgres(ledger) else "rowid"
    counted(ledger, "rows")
    counted(ledger, "transitions")
    rows, order = _decode_rows(db.execute(f"SELECT {key}, {ROW_COLUMNS} FROM rows").fetchall())
    by_row = {}
    _decode_transitions(db.execute(f"SELECT {TRANSITION_COLUMNS} FROM transitions ORDER BY at, seq").fetchall(),
                        by_row)
    return Snapshot(rows, order, by_row, live or ledger, mark)


# --- the change feed and the read tables ----------------------------------------------------------------------------
# The feed names every row whose row or transitions changed, and every mark (a `meta` key that is no cursor) that
# changed. A write that leaves every column as it was is no change (an upsert of the same value, a pass that records
# nothing), so it moves no screen; nor is a mark that only says a clock moved (`BEATS`). Kept KEEP_FEED, then pruned.
# The marks a clock moves (STK-5468): the scheduler's beat (core.notify BEAT), each job's last run and a run's minute
# (core.queue MARK, ALIVE), the stack's word that it takes a Run now (core.queue TAKES), a person's runner's look and the
# Run it runs (core.steps RUNNER, TAKEN), the minutes idle (core.idle MARK, NOW) and the dashboards' write
# (`DASHBOARDS`). Each is read on every request, never from a stored screen: by the header, the menu's counts, or a
# screen on top of its stored read (its `said`: Loops' and Reports' runs, the Inbox's Run, Overview's and Reports' idle
# minutes, Integrations' scheduler beat); or by the watch, whose findings on them are rows. So each moves the feed no
# more than a cursor does, and a screen open with nothing on it changing reads nothing (a working team's stack moved
# every screen 61 to 105 times an hour).
BEATS = ("beat:", "schedule:", "running:", "stack:takes:", "step:runner:", "step:taken:", "idle:", "dashboards:wrote")


def _differ(columns: str) -> str:
    """SQLite's test that an UPDATE changed something: any of `columns` differs, NULL included."""
    return " OR ".join(f"OLD.{c} IS NOT NEW.{c}" for c in columns.split(", "))


# The test that a `meta` key a trigger reads (`NEW.key`, `OLD.key`) is a change: neither a cursor nor a beat (`BEATS`).
COUNTED = {k: " AND ".join(f"{k} NOT LIKE '{p}%'" for p in ("cursor:", *(f"mark:{b}" for b in BEATS)))
           for k in ("NEW.key", "OLD.key")}


SQLITE = """
CREATE TABLE IF NOT EXISTS read_changes (seq INTEGER PRIMARY KEY AUTOINCREMENT, row_id TEXT NOT NULL,
  at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')));
CREATE TABLE IF NOT EXISTS read_store (key TEXT PRIMARY KEY, version TEXT NOT NULL, rules TEXT NOT NULL,
  mark INTEGER NOT NULL, at TEXT NOT NULL, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS read_lineage (row_id TEXT NOT NULL, key TEXT NOT NULL, how TEXT NOT NULL,
  PRIMARY KEY (row_id, key, how));
CREATE INDEX IF NOT EXISTS read_lineage_key ON read_lineage (key, how);
CREATE TRIGGER IF NOT EXISTS read_rows_in AFTER INSERT ON rows BEGIN
  INSERT INTO read_changes (row_id) VALUES (NEW.id); END;
CREATE TRIGGER IF NOT EXISTS read_rows_up AFTER UPDATE ON rows WHEN {rows} BEGIN
  INSERT INTO read_changes (row_id) VALUES (NEW.id); END;
CREATE TRIGGER IF NOT EXISTS read_rows_moved AFTER UPDATE OF id ON rows WHEN OLD.id <> NEW.id BEGIN
  INSERT INTO read_changes (row_id) VALUES (OLD.id); END;
CREATE TRIGGER IF NOT EXISTS read_rows_out AFTER DELETE ON rows BEGIN
  INSERT INTO read_changes (row_id) VALUES (OLD.id); END;
CREATE TRIGGER IF NOT EXISTS read_transitions_in AFTER INSERT ON transitions BEGIN
  INSERT INTO read_changes (row_id) VALUES (NEW.row_id); END;
CREATE TRIGGER IF NOT EXISTS read_transitions_up AFTER UPDATE ON transitions WHEN {transitions} BEGIN
  INSERT INTO read_changes (row_id) VALUES (NEW.row_id); END;
CREATE TRIGGER IF NOT EXISTS read_transitions_moved AFTER UPDATE OF row_id ON transitions WHEN OLD.row_id <> NEW.row_id
  BEGIN INSERT INTO read_changes (row_id) VALUES (OLD.row_id); END;
CREATE TRIGGER IF NOT EXISTS read_transitions_out AFTER DELETE ON transitions BEGIN
  INSERT INTO read_changes (row_id) VALUES (OLD.row_id); END;
CREATE TRIGGER IF NOT EXISTS read_meta_in AFTER INSERT ON meta WHEN {new} BEGIN
  INSERT INTO read_changes (row_id) VALUES ('meta:' || NEW.key); END;
CREATE TRIGGER IF NOT EXISTS read_meta_up AFTER UPDATE ON meta
  WHEN {new} AND (OLD.key IS NOT NEW.key OR OLD.value IS NOT NEW.value) BEGIN
  INSERT INTO read_changes (row_id) VALUES ('meta:' || NEW.key); END;
CREATE TRIGGER IF NOT EXISTS read_meta_out AFTER DELETE ON meta WHEN {old} BEGIN
  INSERT INTO read_changes (row_id) VALUES ('meta:' || OLD.key); END;
""".format(rows=_differ(ROW_COLUMNS), transitions=_differ(TRANSITION_COLUMNS), new=COUNTED["NEW.key"],
           old=COUNTED["OLD.key"])
SQLITE_TRIGGERS = ("read_rows_in", "read_rows_up", "read_rows_moved", "read_rows_out", "read_transitions_in",
                   "read_transitions_up", "read_transitions_moved", "read_transitions_out", "read_meta_in",
                   "read_meta_up", "read_meta_out")
POSTGRES = """
CREATE TABLE IF NOT EXISTS read_changes (seq BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  row_id TEXT COLLATE "C" NOT NULL, at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS read_store (key TEXT COLLATE "C" PRIMARY KEY, version TEXT NOT NULL, rules TEXT NOT NULL,
  mark BIGINT NOT NULL, at TEXT NOT NULL, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS read_lineage (row_id TEXT COLLATE "C" NOT NULL, key TEXT COLLATE "C" NOT NULL,
  how TEXT COLLATE "C" NOT NULL, PRIMARY KEY (row_id, key, how));
CREATE INDEX IF NOT EXISTS read_lineage_key ON read_lineage (key, how);
CREATE OR REPLACE FUNCTION read_row_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND OLD IS NOT DISTINCT FROM NEW THEN RETURN NULL; END IF;
  IF TG_OP = 'DELETE' OR TG_OP = 'UPDATE' AND OLD.id IS DISTINCT FROM NEW.id THEN
    INSERT INTO read_changes (row_id) VALUES (OLD.id); END IF;
  IF TG_OP <> 'DELETE' THEN INSERT INTO read_changes (row_id) VALUES (NEW.id); END IF;
  RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION read_transition_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND OLD IS NOT DISTINCT FROM NEW THEN RETURN NULL; END IF;
  IF TG_OP = 'DELETE' OR TG_OP = 'UPDATE' AND OLD.row_id IS DISTINCT FROM NEW.row_id THEN
    INSERT INTO read_changes (row_id) VALUES (OLD.row_id); END IF;
  IF TG_OP <> 'DELETE' THEN INSERT INTO read_changes (row_id) VALUES (NEW.row_id); END IF;
  RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION read_meta_changed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND OLD IS NOT DISTINCT FROM NEW THEN RETURN NULL; END IF;
  IF TG_OP <> 'INSERT' AND {old} THEN
    INSERT INTO read_changes (row_id) VALUES ('meta:' || OLD.key); END IF;
  IF TG_OP <> 'DELETE' AND {new} THEN
    INSERT INTO read_changes (row_id) VALUES ('meta:' || NEW.key); END IF;
  RETURN NULL;
END $$;
""".format(new=COUNTED["NEW.key"], old=COUNTED["OLD.key"])
POSTGRES_TRIGGERS = (("read_rows_changed", "rows", "read_row_changed"),
                     ("read_transitions_changed", "transitions", "read_transition_changed"),
                     ("read_meta_changed", "meta", "read_meta_changed"))
_SETUP_LOCK = 7_317_100_202     # one process makes the read tables at a time (pg_advisory_xact_lock)
TABLES = ("read_changes", "read_store", "read_lineage")
KEEP_FEED = 600.0               # seconds the feed keeps an entry: longer than any keeper waits between two reads
GAP_WAIT = 60.0                 # seconds a gap in Postgres' feed is read again: a write that took its seq commits late
CHUNK = 500                     # ids in one IN (...)


def _tables(ledger) -> set[str]:
    if _postgres(ledger):
        return {r[0] for r in ledger.db.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()")}
    return {r[0] for r in ledger.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def ensure(ledger) -> bool:
    """Make the change feed and the read tables in the ledger's database, with the triggers in this VERSION's form;
    True when they were just made or made again for a new VERSION (and so hold nothing current yet: the caller reads
    the ledger whole, as it does while `_version` is None). Never touches the ledger's own tables but by the triggers on
    them."""
    if set(TABLES) <= _tables(ledger) and _triggers(ledger) and _version(ledger) in (None, VERSION):
        return False                            # None: made, and not read whole yet (the caller reads it whole)
    if _postgres(ledger):
        with ledger.db.transaction():
            ledger.db.execute("SELECT pg_advisory_xact_lock(%s)", (_SETUP_LOCK,))
            ledger.db.execute(POSTGRES)         # CREATE OR REPLACE: a new VERSION's functions replace the old
            have = {r[0] for r in ledger.db.execute(
                "SELECT t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
                "WHERE c.relnamespace = current_schema()::regnamespace")}
            for name, table, fn in POSTGRES_TRIGGERS:
                if name not in have:
                    ledger.db.execute(f"CREATE TRIGGER {name} AFTER INSERT OR UPDATE OR DELETE ON {table} "
                                      f"FOR EACH ROW EXECUTE FUNCTION {fn}()")
    else:       # a trigger is made again only once dropped; the write lock first, so two at once wait, not fail
        ledger.db.executescript("BEGIN IMMEDIATE;" + "".join(f"DROP TRIGGER IF EXISTS {n};" for n in SQLITE_TRIGGERS) +
                                SQLITE + "COMMIT;")
    return True


def _version(ledger) -> str | None:
    """The VERSION the read tables were made by, None before they were."""
    if "read_store" not in _tables(ledger):
        return None
    r = ledger.db.execute(f"SELECT version FROM read_store WHERE key = {_ph(ledger)}", ("version",)).fetchone()
    return r[0] if r else None


def _triggers(ledger) -> bool:
    """Are the feed's triggers there, passing by the beats `BEATS` names now? A list of beats that changed makes them
    again, in place: the stored screens stand (they say how far the feed had got)."""
    if _postgres(ledger):
        have = {r[0] for r in ledger.db.execute(
            "SELECT t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
            "WHERE c.relnamespace = current_schema()::regnamespace")}
        return {n for n, _, _ in POSTGRES_TRIGGERS} <= have and COUNTED["NEW.key"] in (ledger.db.execute(
            "SELECT prosrc FROM pg_proc WHERE proname = 'read_meta_changed' AND pronamespace = "
            "current_schema()::regnamespace").fetchone() or [""])[0]
    made = ledger.db.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger' AND name = 'read_meta_out'").fetchone()
    return made is not None and COUNTED["OLD.key"] in made[0]


def position(ledger) -> int:
    """The change feed's position: its last entry's seq, 0 while the ledger has no feed."""
    db = getattr(ledger, "db", None)
    if db is None or "read_changes" not in _tables(ledger):
        return 0
    r = db.execute("SELECT max(seq) FROM read_changes").fetchone()
    return int(r[0] or 0)


def prune(ledger) -> None:
    """Drop what the feed has kept longer than KEEP_FEED, its last entry kept so `position` holds; nothing while the
    ledger has no feed. The page's keeper prunes as it reads, and the watch after every pass (cli/watch.py)."""
    if getattr(ledger, "db", None) is None or "read_changes" not in _tables(ledger):
        return
    if _postgres(ledger):
        ledger.db.execute("DELETE FROM read_changes WHERE at < now() - make_interval(secs => %s) "
                          "AND seq < (SELECT max(seq) FROM read_changes)", (KEEP_FEED,))
    else:
        ledger.db.execute("DELETE FROM read_changes WHERE at < strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?) "
                          "AND seq < (SELECT max(seq) FROM read_changes)", (f"-{int(KEEP_FEED)} seconds",))
        ledger.db.commit()


def settle() -> None:
    """Keep the collector's full sweeps out of the next pass (STK-4896): what is alive now is swept once and set aside
    (`gc.freeze`), so a collection in the pass walks what the pass made, not the read the watch keeps from pass to pass
    (`Shared`). That read is most of the watch's objects (about 580,000 on a ledger of 34,000 rows), a full collection
    walked them in 0.5 to 0.75 s, and a pass made enough objects for about seven, each landing in whichever step ran
    (scripts/pass_bench.py `Collections`). The sweep unfreezes first, so what the last one set aside and the pass let go
    is freed here: a freeze alone would keep it for the process's life. The watch calls it after every pass, outside
    the pass (cli/watch.py), where the one sweep takes what one collection in the pass took."""
    gc.unfreeze()
    gc.collect()
    gc.freeze()


def _in(ledger, ids: list[str]) -> Iterator[tuple[list[str], str]]:
    ph = _ph(ledger)
    for i in range(0, len(ids), CHUNK):
        part = ids[i:i + CHUNK]
        yield part, ",".join([ph] * len(part))


def _fetch(ledger, ids: list[str], transitions: bool = True) -> tuple[list, list]:
    """The rows and (with `transitions`) the transitions of `ids`, as the store holds them now."""
    key = "id" if _postgres(ledger) else "rowid"
    rows, trans = [], []
    for part, marks in _in(ledger, ids):
        rows += ledger.db.execute(f"SELECT {key}, {ROW_COLUMNS} FROM rows WHERE id IN ({marks})", part).fetchall()
        if transitions:
            trans += ledger.db.execute(f"SELECT {TRANSITION_COLUMNS} FROM transitions WHERE row_id IN ({marks}) "
                                       "ORDER BY at, seq", part).fetchall()
    return rows, trans


def named(ledger, prefix: str) -> list[Row]:
    """The rows whose ids start with `prefix`, as the store holds them now, read by its index on ids (any other `Ledger`:
    from its rows): what a screen reads on top of its stored value, at the cost of those rows alone."""
    if getattr(ledger, "db", None) is None or isinstance(ledger, Snapshot):
        return [r for r in ledger.rows() if r.id.startswith(prefix)]
    ph = _ph(ledger)
    key = "id" if _postgres(ledger) else "rowid"
    found = ledger.db.execute(f"SELECT {key}, {ROW_COLUMNS} FROM rows WHERE id >= {ph} AND id < {ph}",
                              (prefix, f"{prefix}\uffff")).fetchall()
    return list(_decode_rows(found)[0].values())


# --- the issue page's lineage -------------------------------------------------------------------------------------
def relations(row: Row) -> list[tuple[str, str]]:
    """The issues a row belongs to on the issue page (core.issues `_Index`, core.metrics `oversight`), as (key, how):
    `issue` its own, `child` the issue it is under, `ask`, `run` and `change` the issue it is one of, `act` the issue an
    act of oversight on it counts for, `review` the issue whose review names it as the change."""
    from mandately.core import issues, metrics
    out: list[tuple[str, str]] = []
    if issues._board(row):
        out.append((issues._key(row.id), "issue"))
        parent = row.data.get("parent") or (row.data.get("request") if row.kind == "step" else None)
        if parent:
            out.append((str(parent).upper(), "child"))
    elif row.kind == "ask":
        out += [(issues._key(ref), "ask") for ref in row.refs[:1]]
    elif row.kind == "run":
        key = row.data.get("request") or next((issues._key(x) for x in row.refs if x.startswith("board:")), None)
        if key:
            out.append((str(key).upper(), "run"))
    elif row.kind == "land":
        named = {row.data["issue"]} if row.data.get("issue") else set()
        named |= {issues._key(x) for x in row.refs if x.startswith("board:")}
        out += [(str(k).upper(), "change") for k in named]
    if row.kind in ("ask", "request", "step", "land"):
        try:
            act = metrics._issue_key(row)
        except (AttributeError, TypeError):
            act = None
        if act:
            out.append((str(act), "act"))
    return list(dict.fromkeys(out))


def reviewed(row: Row) -> list[str]:
    """The change rows a request's reviews name (core.metrics `oversight` reads when each was opened)."""
    return [str(r["change"]) for r in row.data.get("reviews") or [] if isinstance(r, dict) and r.get("change")]


class Part(Snapshot):
    """Part of the ledger, read by index for one issue's page: the rows its lineage holds, with their transitions. A
    row it does not hold is read from the ledger (`get`, a row's `transitions`); a read of every row sees only its
    part, which is all the page counts. It keeps nothing derived (`memo` is None), and `given` holds what the read store
    answered for the whole ledger (the typical cost of work)."""
    memo = None

    def __init__(self, rows, order, by_row, live, given: dict):
        super().__init__(rows, order, by_row, live)
        self.given = given

    def get(self, row_id: str) -> Row | None:
        found = self._rows.get(row_id)
        return found if found is not None or row_id in self._rows else self.live.get(row_id)

    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]:
        if row_id and row_id not in self._rows:
            return self.live.transitions(row_id, since)
        return super().transitions(row_id, since)


def given(ledger, key: str):
    """What the read store answered for `key` on a `Part`, else None."""
    return (getattr(ledger, "given", None) or {}).get(key)


# --- the keeper ----------------------------------------------------------------------------------------------------
UP = 12                         # issues above one the page climbs (core.issues UP_MAX, core.engine `lineage`'s depth)
MAX_AGE = 900.0                 # seconds a stored screen counts as current while nothing changed: a watch that stopped
#                                 passing must still show on Overview as one (core.health `watch`), so it is queued again
LINEAGE = "lineage"             # read_store's key for how far `read_lineage` has read the feed (its `mark`)
PASSED = "passed"               # read_store's key where the watch says its last pass moved the ledger (`passed`), its
#                                 `mark` the feed's position then: the page's push says the ledger moved (cli/events.py)
POLL = 1.0                      # seconds between two reads of read_store by a page apart from the watch (`follow`)
LOG = 4096                      # moves of the ledger the keeper remembers what changed in (`since`, STK-5469)
EVERY = "*"                     # a read's word for every kind of row (`touches`)


def touches(reads: tuple[str, ...] | None, change: tuple | None) -> bool:
    """Does `change` (`Keeper.since`: the kinds of row, the marks and the issues it changed; None for everything) touch
    a read that names what it reads (`reads`: kinds of row, `*` for every kind, `mark:<prefix>` for marks; None names
    nothing, so everything touches it)?"""
    return reads is None or change is None or any(
        any(m.startswith(r[5:]) for m in change[1]) if r.startswith("mark:") else r in change[0] or r == EVERY
        and change[0] for r in reads)


def _gaps(ledger, gaps: dict[int, float], seen: set[int], low: int, high: int) -> None:
    """Postgres hands out a seq when a write starts and shows it when it commits, so an entry may show after a later
    one: each seq not seen yet is read again for GAP_WAIT seconds (one a write that rolled back took never shows)."""
    if not _postgres(ledger):
        gaps.clear()
        return
    now = time.monotonic()
    for s in list(gaps):
        if s in seen or now - gaps[s] > GAP_WAIT:
            del gaps[s]
    for s in range(low + 1, high + 1):
        if s not in seen and s not in gaps:
            gaps[s] = now


def _feed(ledger, since: int, gaps: dict[int, float]) -> tuple[list[str], int]:
    """The ids the feed names after `since` up to its position now (and at the seqs in `gaps`, which it keeps), with
    that position."""
    mark = position(ledger)
    if mark == since and not gaps:
        return [], mark
    ph = _ph(ledger)
    q = f"SELECT seq, row_id FROM read_changes WHERE seq > {ph} AND seq <= {ph}"
    args: list = [since, mark]
    if gaps:
        q += f" OR seq IN ({','.join([ph] * len(gaps))})"
        args += sorted(gaps)
    found = ledger.db.execute(q, args).fetchall()
    _gaps(ledger, gaps, {s for s, _ in found}, since, mark)
    return sorted({r for _, r in found}), mark


def _pruned(ledger, since: int, gaps: dict) -> bool:
    """Has the feed been pruned past `since`? Then what changed in between is gone."""
    r = ledger.db.execute("SELECT min(seq) FROM read_changes").fetchone()
    return r[0] is not None and int(r[0]) > since + 1 and not gaps


def _low(mark: int, gaps: dict) -> int:
    """How far the feed has been read with nothing left out: below the first seq Postgres has not shown yet."""
    return min(min(gaps) - 1, mark) if gaps else mark


class Keeper:
    """The read side of one ledger, for the stack's page and the watch beside it: the snapshot, moved on by the change
    feed, the lineage kept in `read_lineage`, and each screen in `read_store`. Its locks: `lock`, one thread moves the
    snapshot at a time; one for each screen (`_held`), so its read is made once for the requests that ask at once while
    another screen is read beside it (STK-5469: a 9 s Reports held the Inbox's 0.3 s); `link_lock`, one moves the
    lineage at a time, so an issue page never waits for a screen. The menu's counts and /api/words never wait on `lock`
    (`moved_on`). What each move of the snapshot changed is kept in `log` (`since`), for the page's push, under
    `log_lock`, which a move and `since` take together, so a version never names a move without its change.

    A request never reads the ledger whole once its screen is stored: `screen` serves the stored one while the feed
    has not moved past it, and once it has, reads it then, as of the feed's new position (`refresh`: one read for the
    requests that ask at once, the others wait for it and take it). Only a screen stored at the feed's position that is
    older than MAX_AGE (or, on Postgres, has a gap the feed has not shown) is served as stored with one re-read queued
    (`queue`, in the keeper's own thread, on a connection of its own from `opened`). The watch reads no screen: after a
    pass it says the ledger moved (`passed`), which the page apart from it hears (`follow`). The issue page brings
    `read_lineage` on by the feed (`link`), without the snapshot."""

    def __init__(self, clock: Callable[[], datetime] | None = None, opened: Callable[[], Any] | None = None):
        self.snap: Snapshot | None = None
        self.taken: tuple[Snapshot, dict] | None = None     # the snapshot and its gaps as `advance` last left them
        self.lock = threading.RLock()               # the snapshot
        self._screens: dict[str, threading.RLock] = {}     # a screen, read on the snapshot (`_held`)
        # what each move of the snapshot changed, (n, change): `since`; `epoch` tells this process's moves from others'
        self.log: deque[tuple[int, tuple | None]] = deque(maxlen=LOG)
        self.moves, self.epoch, self.rules_heard, self.log_lock = 0, f"{time.time_ns():x}", None, threading.Lock()
        self.link_lock = threading.RLock()          # the lineage: `linked`, `link_gaps`, read_lineage and LINEAGE
        self.gaps: dict[int, float] = {}            # Postgres: a seq the snapshot has not seen yet, and since when
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.reads = 0                              # screens read again (for the tests and the watch's line)
        self.opened = opened                        # () -> a context giving a ledger: the queue's own connection
        self.failed: Callable[[str], None] | None = None   # told why a queued re-read failed
        self.linked: int | None = None              # how far read_lineage has read the feed, in this process
        self.link_gaps: dict[int, float] = {}       # Postgres: a seq read_lineage has not seen yet
        self._queued: dict[str, tuple[str, Callable]] = {}
        self._working: set[str] = set()            # the keys the queue's thread reads now
        self._asked: dict[str, int] = {}            # how often each key was queued, so a request sees its own (`reading`)
        self._queue_lock = threading.Lock()
        self._worker: threading.Thread | None = None
        # told (key, as of) each time the queue keeps a screen anew, and (PASSED, as of) each time the watch's pass
        # moved the ledger: the page's push, cli/events.py (the UI kit's plan, STK-4284, step 1)
        self.listeners: list[Callable[[str, str], None]] = []
        self.heard: str | None = None               # PASSED's time when `passed` wrote it or `follow` last read it
        self._heard_lock = threading.Lock()

    # the snapshot and the lineage
    def advance(self, ledger) -> Snapshot:
        """The snapshot as the ledger is now: read whole the first time, after the read tables were made or their
        version changed, or once the feed was pruned past it; else moved on by the rows the feed names since. The
        lineage is moved on with it (`link`), so it never falls KEEP_FEED behind while the watch passes."""
        with self.lock:
            made = ensure(ledger)
            other = _version(ledger) != VERSION
            if made or other or self.snap is None or _pruned(ledger, self.snap.mark, self.gaps):
                self._rebuild(ledger, drop=other)
            else:
                ids, mark = _feed(ledger, self.snap.mark, self.gaps)
                if mark == self.snap.mark and not ids:
                    self.taken = (self.snap, dict(self.gaps))
                    return self.snap
                self.snap = self._moved(ledger, ids, mark)
            self.link(ledger)                           # under `link_lock` alone: an issue page waits for this only
            prune(ledger)
            self.taken = (self.snap, dict(self.gaps))
            return self.snap

    def moved_on(self, ledger, wait: bool = True) -> tuple[Snapshot, dict] | None:
        """The snapshot and its gaps moved on by the feed (`advance`) when `lock` is free, else as `advance` last left
        them: never a wait on a screen being read (the menu's counts, /api/words), nor on another thread's move. The
        first call, before any snapshot, reads it with `wait`, else gives None (the caller reads the ledger itself)."""
        if self.lock.acquire(blocking=False):
            try:
                self.advance(ledger)
            finally:
                self.lock.release()
        elif self.taken is None and wait:
            self.advance(ledger)
        return self.taken

    def link(self, ledger) -> None:
        """`read_lineage` as the ledger is now, for the issue page, without the snapshot: moved on by the rows the feed
        names since it last read the feed (`LINEAGE`), each read by id. Made whole from the rows alone (never the
        snapshot) only when `LINEAGE` is missing or of another VERSION (the read tables just made, or made again), or
        when the feed was pruned past it (no page and no watch read the feed for KEEP_FEED). Under `link_lock` only:
        never waits for a screen being read, nor for the snapshot."""
        with self.link_lock:
            ensure(ledger)
            if self.linked is None:
                kept = self.stored(ledger, LINEAGE)
                if kept is None or kept["version"] != VERSION:
                    return self._relink(ledger)
                self.linked, self.link_gaps = kept["mark"], {}
            if _pruned(ledger, self.linked, self.link_gaps):
                return self._relink(ledger)
            ids, mark = _feed(ledger, self.linked, self.link_gaps)
            rows = [i for i in ids if not i.startswith("meta:")]
            if rows:
                found, _ = _decode_rows(_fetch(ledger, rows, transitions=False)[0])
                self._write(ledger, lambda: self._relate(ledger, rows, found))
            if mark != self.linked or rows:
                self._linked(ledger, _low(mark, self.link_gaps))
            self.linked = mark

    def _relate(self, ledger, ids: list[str], rows: dict[str, Row]) -> None:
        """read_lineage for the rows `ids` as `rows` holds them now (a row not there is gone)."""
        ph = _ph(ledger)
        for part, marks in _in(ledger, ids):
            ledger.db.execute(f"DELETE FROM read_lineage WHERE row_id IN ({marks})", part)
        self._many(ledger, f"INSERT INTO read_lineage VALUES ({ph},{ph},{ph}) ON CONFLICT DO NOTHING",
                   [(rid, k, how) for rid, row in rows.items() for k, how in relations(row)])

    def _linked(self, ledger, mark: int, drop: bool = False) -> None:
        """Keep how far read_lineage has read the feed: never back, but after a rebuild (`drop`)."""
        ph = _ph(ledger)
        keep = "" if drop else " WHERE read_store.mark < excluded.mark"
        self._write(ledger, lambda: ledger.db.execute(
            f"INSERT INTO read_store VALUES ({ph},{ph},{ph},{ph},{ph},{ph}) ON CONFLICT (key) DO UPDATE SET "
            f"version = excluded.version, mark = excluded.mark, at = excluded.at{keep}",
            (LINEAGE, VERSION, "", mark, _iso(self.clock()), "{}")))

    def _relink(self, ledger) -> None:
        """read_lineage made whole from the rows alone (the transitions are not read)."""
        mark = position(ledger)
        key = "id" if _postgres(ledger) else "rowid"
        rows, _ = _decode_rows(ledger.db.execute(f"SELECT {key}, {ROW_COLUMNS} FROM rows").fetchall())
        rel = [(rid, k, how) for rid, row in rows.items() for k, how in relations(row)]
        ph = _ph(ledger)

        def write():
            ledger.db.execute("DELETE FROM read_lineage")
            self._many(ledger, f"INSERT INTO read_lineage VALUES ({ph},{ph},{ph}) ON CONFLICT DO NOTHING", rel)
        self._write(ledger, write)
        self._linked(ledger, mark, drop=True)
        self.linked, self.link_gaps = mark, {}

    def _rebuild(self, ledger, drop: bool) -> Snapshot:
        """The snapshot read whole; with `drop` (a new VERSION), the stored screens dropped too, but a lineage `link`
        already made in this VERSION (the lineage is `link`'s alone, made again by it when its VERSION differs). A
        stored screen otherwise stands: it says how far the feed had got when it was read."""
        mark = position(ledger)
        snap = read(ledger)
        snap.mark = mark
        ph = _ph(ledger)

        def write():
            if drop:
                ledger.db.execute(f"DELETE FROM read_store WHERE NOT (key = {ph} AND version = {ph})", (LINEAGE, VERSION))
            ledger.db.execute(f"INSERT INTO read_store VALUES ({ph},{ph},{ph},{ph},{ph},{ph}) ON CONFLICT (key) DO "
                              "UPDATE SET version = excluded.version, mark = excluded.mark, at = excluded.at",
                              ("version", VERSION, "", mark, _iso(self.clock()), "{}"))
        self._write(ledger, write)
        self.gaps.clear()
        self.snap = snap
        self._moved_by(None)                            # read whole: everything may have changed
        return snap

    def _moved(self, ledger, ids: list[str], mark: int) -> Snapshot:
        """A new snapshot: the old one with the rows `ids` (and marks, named `meta:<key>`) read again. Their lineage is
        `link`'s, after it."""
        old, changed = self.snap, ids
        rows, order, by_row = dict(old._rows), dict(old._order), dict(old._by_row)
        ids = [i for i in ids if not i.startswith("meta:")]
        found_rows, found_trans = _fetch(ledger, ids) if ids else ([], [])
        for i in ids:
            rows.pop(i, None)
            order.pop(i, None)
            by_row.pop(i, None)
        fresh_rows, fresh_order = _decode_rows(found_rows)
        rows.update(fresh_rows)
        order.update(fresh_order)
        fresh: dict[str, list] = {}
        _decode_transitions(found_trans, fresh)
        by_row.update(fresh)
        hit = [r for r in (*(old._rows.get(i) for i in ids), *fresh_rows.values()) if r is not None]
        marks = [i.removeprefix("meta:mark:") for i in changed if i.startswith("meta:")]
        self._moved_by(None if any(m.startswith("meta:") for m in marks) else    # a meta key no mark: everything
                       (frozenset(r.kind for r in hit), frozenset(marks), frozenset(k for r in hit for k, _ in relations(r))))
        return Snapshot(rows, order, by_row, ledger, mark)

    def _moved_by(self, change: tuple | None) -> None:
        """Note what a move changed (`since`): (kinds, marks, issues), None for everything. Under `log_lock`: two moves
        at once never share a number, and `since` sees a move's number with its change or neither."""
        with self.log_lock:
            self.moves += 1
            self.log.append((self.moves, change))

    def since(self, version: str | None) -> tuple[str, tuple | None]:
        """What changed after `version` (one this keeper gave, `<epoch>.<n>`), as one change, (kinds of row, marks,
        issues), with the version now: None for everything (a read of the whole ledger or new rules in between, or a
        version of another process or older than `log` holds), and no change for no version."""
        epoch, _, n = (version or "").partition(".")
        with self.log_lock:                             # the count and the log as one: a move after them is the next's
            moves, log = self.moves, list(self.log)
        n = int(n) if n.isdigit() and epoch == self.epoch and int(n) <= moves else -1
        newer = [c for m, c in log if m > n]
        change = None if version and (n < 0 or len(newer) < moves - n or None in newer) else tuple(
            frozenset().union(*(c[i] for c in newer if version)) for i in range(3))
        return f"{self.epoch}.{moves}", change

    @staticmethod
    def _many(ledger, sql: str, args: list) -> None:
        if not args:
            return
        if _postgres(ledger):
            with ledger.db.cursor() as cur:
                cur.executemany(sql, args)
        else:
            ledger.db.executemany(sql, args)

    @staticmethod
    def _write(ledger, work: Callable[[], Any]) -> None:
        """`work()` in one transaction of the ledger's database."""
        if _postgres(ledger):
            with ledger.db.transaction():
                work()
        else:
            try:
                work()
                ledger.db.commit()
            except BaseException:
                ledger.db.rollback()
                raise

    # the screens
    def stored(self, ledger, key: str, value: bool = True) -> dict | None:
        """What `read_store` holds for `key`: {version, rules, mark, at, value}, or None. With `value` False, all but the
        value, which is neither read nor parsed: what `fresh` needs, at a fraction of a large screen's cost (STK-4742)."""
        if "read_store" not in _tables(ledger):
            return None
        cols = "version, rules, mark, at, value" if value else "version, rules, mark, at"
        r = ledger.db.execute(f"SELECT {cols} FROM read_store WHERE key = {_ph(ledger)}", (key,)).fetchone()
        if r is None:
            return None
        out = {"version": r[0], "rules": r[1], "mark": int(r[2]), "at": r[3]}
        if value:
            out["value"] = json.loads(r[4])
        return out

    def fresh(self, ledger, kept: dict | None, rules: str) -> bool:
        """Is a stored screen still what the ledger reads? Same version and rules, nothing changed since, not too old."""
        if kept is None or kept["version"] != VERSION or kept["rules"] != rules:
            return False
        age = (self.clock() - datetime.fromisoformat(kept["at"])).total_seconds()
        return kept["mark"] == position(ledger) and not self.gaps and age < MAX_AGE and _version(ledger) == VERSION

    def keep(self, ledger, key: str, rules: str, mark: int, at: datetime, value=None, text: str | None = None,
             tell: bool = True) -> None:
        """Store the screen `key` read at `at`: its `value`, or `text`, the value already written as JSON; with `tell`,
        the listeners hear it."""
        ph = _ph(ledger)
        text = json.dumps(value, default=str) if text is None else text
        self._write(ledger, lambda: ledger.db.execute(
            f"INSERT INTO read_store VALUES ({ph},{ph},{ph},{ph},{ph},{ph}) ON CONFLICT (key) DO UPDATE SET "
            "version = excluded.version, rules = excluded.rules, mark = excluded.mark, at = excluded.at, "
            "value = excluded.value", (key, VERSION, rules, mark, _iso(at), text)))
        if tell:
            self._tell([(key, _iso(at))])

    def _tell(self, kept: list[tuple[str, str]]) -> None:
        for key, at in kept:
            for told in list(self.listeners):
                told(key, at)

    def passed(self, ledger, rules: str = "") -> bool:
        """The watch after a pass (STK-4782): say that the ledger moved, once for each position of the change feed and
        version of the rules (`rules`: a merge of the rules moves no row, yet changes what a screen says), as `PASSED`
        in read_store with that position (`mark`) and version, and tell this process's listeners. No screen is read:
        each page asks again for the screen it shows, which is read then (`screen`). Whether it said so (False:
        nothing moved since it last did)."""
        ensure(ledger)
        mark, at = position(ledger), self.clock()
        kept = self.stored(ledger, PASSED, value=False)
        if kept is not None and kept["mark"] == mark and kept["rules"] == rules:
            return False
        if kept is None or kept["rules"] != rules:      # new rules, or the first pass: everything may read otherwise
            self._moved_by(None)
        ph = _ph(ledger)
        self._write(ledger, lambda: ledger.db.execute(
            f"INSERT INTO read_store VALUES ({ph},{ph},{ph},{ph},{ph},{ph}) ON CONFLICT (key) DO UPDATE SET "
            "version = excluded.version, rules = excluded.rules, mark = excluded.mark, at = excluded.at",
            (PASSED, VERSION, rules, mark, _iso(at), "{}")))
        with self._heard_lock:
            self.heard = _iso(at)
        self._tell([(PASSED, _iso(at))])
        return True

    def follow(self, ledger) -> bool:
        """The page apart from the watch (STK-4709): tell the listeners once each time the watch said its pass moved
        the ledger (`passed`) since the last call, its snapshot moved on first, so what the pass changed is in `log`
        (STK-5469); none on the first call, which notes where it stands. A ledger with no read_store yet has heard no
        pass (""), so the first pass, which makes it, is told. Whether it told."""
        if not self.heard and "read_store" not in _tables(ledger):         # once it is there, it stays
            with self._heard_lock:
                self.heard = ""
            return False
        r = ledger.db.execute(f"SELECT at, rules FROM read_store WHERE key = {_ph(ledger)}", (PASSED,)).fetchone()
        at, rules = r if r is not None else ("", "")
        with self._heard_lock:
            first, was, self.heard = self.heard is None, self.heard, at
        if self.rules_heard not in (None, rules):       # new rules move no row, yet change what a screen says
            self._moved_by(None)
        self.rules_heard = rules
        if first or at == was:
            return False
        # what the pass changed, in `log` before a stream asks; with no snapshot yet to move on, everything
        self._moved_by(None) if self.snap is None else self.advance(ledger)
        self._tell([(PASSED, at)])
        return True

    def screen(self, ledger, key: str, rules: str, compute: Callable[[Snapshot, datetime], Any],
               now: datetime | None = None, said: Callable[[Any, Any], Any] | None = None,
               moved: bool = True, wait: bool = True, again: bool = True) -> tuple[Any, str | None]:
        """The screen `key` for a request, and when it was read: the stored one for these rules while the change feed
        has not moved past it; else read now (`refresh`), as of the feed's position, and stored by it: once for the
        requests that ask at once (the others wait on its lock, `_held`, then take what it stored). A stored screen at
        the feed's position that is older than MAX_AGE (or, on Postgres, has a gap the feed has not shown) is served as
        stored, with one re-read queued (`queue`); so is one the feed moved past with `moved` False (the typical cost of work,
        which the issue page reads and never waits for), and with `again` False none is queued (a past week, which never
        changes). With `wait` False a screen with nothing to serve is not read in the request but queued, and the answer
        is (None, None): a slow part of a page, built behind it, whose push says when it is kept (STK-5472).
        `said(value, ledger, at)`, when given, reads on top of the
        stored screen what people said on the page since it was read at `at`, from those rows and marks alone, so a
        person's own word shows at once (each screen's `said_on`, cli/page.py `Call.screen`). After a pass the page asks
        again for the screen it shows (`passed`), and so a screen is read again only when someone looks at it after the
        ledger moved."""
        found = None
        if not ensure(ledger) and _version(ledger) == VERSION:
            kept = self.stored(ledger, key, value=False)
            if kept is not None and kept["version"] == VERSION and kept["rules"] == rules \
                    and (not moved or kept["mark"] == position(ledger)):
                if again and not self.fresh(ledger, kept, rules):
                    self.queue(key, rules, compute)
                found = self.stored(ledger, key)            # with its value (one stored meanwhile is as current)
        if found is None and not wait and self.opened is not None:     # with no queue of its own, read in the request
            return self.queue(key, rules, compute), None
        value, at = (found["value"], found["at"]) if found is not None else \
            self.refresh(ledger, key, rules, compute, now)
        return (said(value, ledger, datetime.fromisoformat(at)) if said else value), at

    def refresh(self, ledger, key: str, rules: str, compute: Callable[[Snapshot, datetime], Any],
                now: datetime | None = None, need: bool = True, tell: bool = False) -> tuple[Any, str]:
        """The screen `key` as the ledger reads now, and when it was read: the stored one while it is current, else
        `compute(snapshot, now)` on the snapshot moved on, stored for the next read. `rules` is the rules' version the
        screen is read with; `now`, when given, the time it is read at (one for all the screens of a refresh, so what
        they share is read once). A request reads through it (`screen`) when nothing current is stored for it, and the
        queue. `need` False: the caller keeps the screen and reads no value (the queue), so a current one is not parsed
        and a new one is written as JSON once, never parsed back (STK-4742). `tell`: the listeners hear the read kept
        anew (the queue's, which no request waited for); a request's own read tells nobody, as its answer carries it
        and every other page asks again on the push that the ledger moved."""
        ensure(ledger)
        kept = self.stored(ledger, key, value=False)
        if self.fresh(ledger, kept, rules):
            return (self.stored(ledger, key)["value"] if need else None), kept["at"]
        with self._held(key):
            kept = self.stored(ledger, key, value=False)    # read again by the thread that held the lock meanwhile
            if self.fresh(ledger, kept, rules):
                return (self.stored(ledger, key)["value"] if need else None), kept["at"]
            snap = self.advance(ledger)
            now = now or self.clock()
            text = json.dumps(compute(snap.over(ledger), now), default=str)
            self.keep(ledger, key, rules, snap.mark, now, text=text, tell=tell)
            self.reads += 1
            return (json.loads(text) if need else None), _iso(now)

    def _held(self, key: str) -> threading.RLock:
        """The screen `key`'s own lock: one request reads it, the others wait and take what it stored (`setdefault` is
        one step under the interpreter's lock, so two at once get the same)."""
        return self._screens.setdefault(key, threading.RLock())

    def queue(self, key: str, rules: str, compute: Callable[[Snapshot, datetime], Any]) -> None:
        """Read the screen `key` again in the keeper's own thread, beside the requests that serve it as stored: queued
        once however often it is asked for, and read once the re-read in hand ends. Nothing without `opened`."""
        if self.opened is None:
            return
        with self._queue_lock:
            self._queued[key] = (rules, compute)
            self._asked[key] = self._asked.get(key, 0) + 1
            if self._worker is None:
                self._worker = threading.Thread(target=self._work, name="mand-reads-queue", daemon=True)
                self._worker.start()

    def _work(self) -> None:
        while True:
            with self._queue_lock:
                if not self._queued:
                    self._worker, self._working = None, set()
                    return
                work, self._queued = self._queued, {}
                self._working = set(work)
            try:
                with self.opened() as led:
                    now = self.clock()
                    for key, (rules, compute) in work.items():
                        self.refresh(led, key, rules, compute, now, need=False, tell=True)
            except Exception as e:  # noqa: BLE001 - the stored screen is served meanwhile; the next open queues it again
                if self.failed is not None:
                    self.failed(str(e) or type(e).__name__)

    def asked(self, key: str) -> int:
        """How often the screen `key` was queued so far: a request takes it before it reads the screen and gives it to
        `reading` after."""
        with self._queue_lock:
            return self._asked.get(key, 0)

    def reading(self, key: str, since: int | None = None) -> bool:
        """Is the screen `key` queued, or being read again? The page then reads it once more a moment later. With
        `since`, what `asked` gave before the request read it, a re-read queued meanwhile counts too, even one the queue
        has already ended: the queue can read a fast screen before the request asks, and the request's answer still
        says it reads, so the page asks again (a fast part did, under load in CI)."""
        with self._queue_lock:
            return key in self._queued or key in self._working or \
                (since is not None and self._asked.get(key, 0) > since)

    def settle(self, timeout: float = 120.0) -> None:
        """Wait until the queued re-reads are done (the tests)."""
        while True:
            with self._queue_lock:
                worker = self._worker
            if worker is None:
                return
            worker.join(timeout)

    # the issue page
    def part(self, ledger, key: str, policy) -> Part | None:
        """The part of the ledger the issue `key`'s page reads, by index; None when the ledger holds no such issue."""
        self.link(ledger)                               # the lineage as the ledger is now, by the feed
        row = ledger.get(f"board:{key}")
        if row is None:
            return None
        ids, keys = {row.id}, set()
        cur, seen = row, {row.id}
        for _ in range(UP):                             # up: the issues above it
            parent = cur.data.get("parent") or (cur.data.get("request") if cur.kind == "step" else None)
            up = ledger.get(f"board:{str(parent).upper()}") if parent else None
            if up is None or up.id in seen:
                break
            seen.add(up.id)
            ids.add(up.id)
            cur = up
        ph = _ph(ledger)
        frontier = [cur.id.removeprefix("board:")]
        while frontier:                                 # down: every issue under the topmost one
            keys.update(frontier)
            nxt = []
            for part, marks in _in(ledger, sorted({k for f in frontier for k in (f, f.upper())})):
                for rid, in ledger.db.execute(f"SELECT row_id FROM read_lineage WHERE how = 'child' AND key IN "
                                              f"({marks})", part).fetchall():
                    ids.add(rid)
                    nxt.append(rid.removeprefix("board:"))
            frontier = [k for k in nxt if k not in keys]
        keys |= {i.removeprefix("board:") for i in ids if i.startswith("board:")}
        every = sorted({k for k in keys} | {k.upper() for k in keys})
        for part, marks in _in(ledger, every):          # what belongs to each: asks, runs, changes, acts
            ids.update(r[0] for r in ledger.db.execute(
                f"SELECT row_id FROM read_lineage WHERE key IN ({marks})", part).fetchall())
        found_rows, found_trans = _fetch(ledger, sorted(ids))
        rows, order = _decode_rows(found_rows)
        more = sorted({c for r in rows.values() for c in reviewed(r)} - set(rows))
        if more:                                        # the changes the reviews name: when each was opened
            extra, extra_trans = _fetch(ledger, more)
            r2, o2 = _decode_rows(extra)
            rows.update(r2)
            order.update(o2)
            found_trans += extra_trans
        by_row: dict[str, list] = {}
        _decode_transitions(found_trans, by_row)
        return Part(rows, order, by_row, ledger, {"issues.typical": self.typical(ledger, policy)})

    def typical(self, ledger, policy) -> dict:
        """What agent runs typically cost each playbook and class (core.issues `typical`), over the whole ledger: the
        stored one for these rules however old (a typical cost moves slowly; the queue reads it again once the ledger
        moved), else read now."""
        return self.screen(ledger, TYPICAL, policy.version, typical_of(policy), moved=False)[0]


TYPICAL = "typical"


def typical_of(policy) -> Callable[[Snapshot, datetime], Any]:
    """The typical cost of work as a stored screen reads it (core.issues `typical`)."""
    from mandately.core import issues
    return lambda snap, now: issues.typical(policy, issues._Index(snap))


# --- kept aside ------------------------------------------------------------------------------------------------------
ASIDE = "aside:"                # read_store's keys for what is kept aside; the mark's prefix on a ledger with no store


def set_aside(ledger, key: str, value, at: datetime | None = None) -> None:
    """Keep `value` (JSON) under `key` beside the ledger, in `read_store`, or drop it when `value` is None: for what
    changes on every pass and is no evidence (core.passes: how long each step took). Outside the change feed, so
    keeping it moves no screen, and outside the hash chain; it goes when the read tables are made again for a new
    VERSION. A ledger that is not a store keeps it as a mark."""
    if getattr(ledger, "db", None) is None:
        ledger.set_mark(f"{ASIDE}{key}", None if value is None else json.dumps(value, sort_keys=True))
        return
    ensure(ledger)
    ph = _ph(ledger)
    if value is None:
        Keeper._write(ledger, lambda: ledger.db.execute(f"DELETE FROM read_store WHERE key = {ph}", (f"{ASIDE}{key}",)))
        return
    at = at or datetime.now(timezone.utc)
    Keeper._write(ledger, lambda: ledger.db.execute(
        f"INSERT INTO read_store VALUES ({ph},{ph},{ph},{ph},{ph},{ph}) ON CONFLICT (key) DO UPDATE SET "
        "version = excluded.version, at = excluded.at, value = excluded.value",
        (f"{ASIDE}{key}", VERSION, "", 0, _iso(at), json.dumps(value, sort_keys=True))))


def aside(ledger, prefix: str) -> dict[str, Any]:
    """What `set_aside` keeps under the keys that start with `prefix`, by key; {} before anything was kept."""
    if getattr(ledger, "db", None) is None:
        found = [(k.removeprefix(ASIDE), v) for k, v in ledger.marks(f"{ASIDE}{prefix}").items()]
    elif "read_store" not in _tables(ledger):
        return {}
    else:
        ph = _ph(ledger)
        found = [(k.removeprefix(ASIDE), v) for k, v in ledger.db.execute(
            f"SELECT key, value FROM read_store WHERE key >= {ph} AND key < {ph}",
            (f"{ASIDE}{prefix}", f"{ASIDE}{prefix}\uffff")).fetchall()]
    out = {}
    for key, raw in sorted(found):
        try:
            out[key] = json.loads(raw)
        except ValueError:
            continue
    return out


# --- the chain's tail and the readings --------------------------------------------------------------------------------
# What `mand watch`, `mand verify`'s chain check, `mand leaks`, `mand dashboards` and the stack's services say in a
# terminal, as the watch and the commands keep it (UI17, STK-4492): a screen reads `readings`, never runs a command or
# checks the chain in a request. The chain is read by seq from the last link the last check held (`tail`), so a pass
# checks that link again and what it recorded, and never reads the chain whole (core.passes).
DASHBOARDS = "dashboards:wrote"     # the mark `mand dashboards` keeps after each write: {at, numbers, health}


def last_seq(ledger) -> int | None:
    """The seq of the chain's last entry, a transition or what retention left of one: 0 on an empty ledger, None on a
    ledger that is not a store (no seq to read by)."""
    db = getattr(ledger, "db", None)
    if db is None:
        return None
    r = db.execute("SELECT max(s) FROM (SELECT max(seq) AS s FROM transitions UNION ALL "
                   "SELECT max(seq) AS s FROM erased) m").fetchone()
    return int(r[0] or 0)


def tail(ledger, start: int) -> tuple[str, list[tuple[int, Transition | chain.Erased]]] | None:
    """The chain from seq `start` on: the hash its first entry links to (the stored hash of the last entry before
    `start`, chain.GENESIS when there is none) and every entry at or after `start` in seq order, as `ledger.chain()`
    gives them. Read by seq, never whole; None on a ledger that is not a store."""
    db = getattr(ledger, "db", None)
    if db is None:
        return None
    ph = _ph(ledger)
    before = [r for table in ("transitions", "erased") for r in db.execute(
        f"SELECT seq, hash FROM {table} WHERE seq < {ph} ORDER BY seq DESC LIMIT 1", (start,)).fetchall()]
    prev = (max(before)[1] or "") if before else chain.GENESIS
    kept = [(r[0], SQLiteLedger._transition(r[1:])) for r in db.execute(
        f"SELECT {TRANSITION_COLUMNS} FROM transitions WHERE seq >= {ph} ORDER BY seq", (start,)).fetchall()]
    gone = [(seq, chain.Erased(h or "")) for seq, h in db.execute(
        f"SELECT seq, hash FROM erased WHERE seq >= {ph} ORDER BY seq", (start,)).fetchall()]
    return prev, list(heapq.merge(kept, gone, key=lambda e: e[0]))


def erased(ledger) -> int | None:
    """How many entries retention removed from the chain, each leaving its link; None on a ledger that is not a
    store."""
    db = getattr(ledger, "db", None)
    return None if db is None else int(db.execute("SELECT count(*) FROM erased").fetchone()[0] or 0)


def readings(ledger) -> dict[str, Any]:
    """What the terminal reads, as it was kept (STK-4492), for a screen: `pass`, the watch's last pass (core.passes
    `pass:last`: when, how long, what it read and recorded, the units refused, the redactions by kind and field, and
    `chain`, the chain's check over what it recorded); `leaks`, `mand leaks`'s last scan (evidence.leaks `SCAN`: when,
    the files read, the findings by kind and place); `dashboards`, `mand dashboards`' last write (`DASHBOARDS`: when,
    the numbers and health lines); `scheduler`, the scheduler's beat (core.notify `BEAT`); and `ledger`, the store
    that answered (`postgres` or `sqlite`, None on any other). Each is None until it was first kept. `ledger` may be
    a screen's snapshot. Reads the `aside:pass:last` entry and three marks by name: never the chain, never a whole
    table."""
    from mandately.core import notify, passes
    from mandately.evidence import leaks
    if getattr(ledger, "db", None) is None and getattr(ledger, "live", None) is not None:
        ledger = ledger.live                    # a screen's snapshot: what is kept aside is its store's
    marks = {}
    for name in (leaks.SCAN, DASHBOARDS, notify.BEAT):
        raw = ledger.marks(name).get(name)
        try:
            got = json.loads(raw) if raw else None
        except ValueError:
            got = None
        marks[name] = got if isinstance(got, dict) else None
    db = getattr(ledger, "db", None)
    return {"pass": passes.last(ledger), "leaks": marks[leaks.SCAN], "dashboards": marks[DASHBOARDS],
            "scheduler": marks[notify.BEAT],
            "ledger": None if db is None else "postgres" if _postgres(ledger) else "sqlite"}


# --- one read for a pass --------------------------------------------------------------------------------------------
def _own(v):
    """A copy of a row's JSON value (its data, consent or refs), so the one who reads it may change it."""
    kind = type(v)
    if kind is dict:
        return {k: _own(x) for k, x in v.items()}
    return [_own(x) for x in v] if kind is list else v


def _copy(row: Row) -> Row:
    """A row as the store hands it out: the reader's own, to change and put back."""
    return Row(row.id, row.kind, row.state, row.opened, row.updated, row.owner, row.closed, row.impact,
               _own(row.consent), row.cost, row.outcome, list(row.refs), _own(row.data))


class Shared:
    """The ledger as one pass of the watch reads it (STK-3484): every step of the pass reads the same `Snapshot`, so a
    row is read from the store once however many steps read it, and what the reports derive from it (`memo`) is made
    once. It fulfils the `Ledger` contract. Writes go to the ledger itself (`live`); a row the pass wrote, or whose
    transition it recorded, is read again from the store before the next read, so a step reads what an earlier step
    wrote as the store keeps it. What others wrote meanwhile (the page, a `mand` command, a scheduled job) is read at
    the start of the next pass, by the change feed, at the cost of those rows alone; `fresh` reads it sooner.

    A row is handed out as a copy, as the store hands out a new one for each read: a step may change the row it read
    and put it back. A reader that changes no row it reads (a write of the dashboards) takes them as the snapshot holds
    them, as a screen does (`copies=False`): the copies were most of such a write's time (STK-4414). Transitions are
    handed out as they are: nothing changes one. The marks are read once a pass, and kept as the pass sets them.

    A ledger that is not a store (no database of its own, so no change feed) is read as it is: `Shared` then only
    passes each call on. `seed` is the page's `Keeper`, for the menu's counts (cli/page.py `Page.counting`): the first
    read then starts from its snapshot, so the page reads the ledger whole once. `move(live)` gives a read kept from
    call to call the connection of the next."""

    def __init__(self, live, seed: "Keeper | None" = None, copies: bool = True):
        self.live = live
        self.copies = copies
        self.plain = getattr(live, "db", None) is None
        self.snap: Snapshot | None = None
        self.gaps: dict[int, float] = {}
        self.seed = seed
        self._touched: set[str] = set()
        self._marks: dict[str, str] | None = None
        self.scans: dict[str, int] = {}             # this pass's reads of every row of a kind, by kind ("" for all)
        self.fetched = 0                            # this pass's reads of the store: the whole, the feed, a row again

    @classmethod
    def of(cls, ledger) -> "Shared":
        """`ledger` when it is one already, at the start of its next pass; else one over it."""
        return (ledger if isinstance(ledger, cls) else cls(ledger)).begin()

    def __getattr__(self, name: str):
        if name == "memo":                          # a ledger that is not a store keeps nothing derived (`memo()`)
            raise AttributeError(name)
        return getattr(self.live, name)             # the store's own: its database, its placeholder, its close

    def move(self, live) -> "Shared":
        """The same read on another connection to the same store, at the start of its next read (`begin`)."""
        self.live = live
        if self.snap is not None:
            self.snap.live = live
        return self.begin()

    # a pass
    def begin(self) -> "Shared":
        """The start of a pass: what changed in the store since the last one is read again, by the change feed; the
        whole on the first pass, after the feed was made or pruned past the last read, and after an erasure."""
        self.scans, self.fetched, self._marks = {}, 0, None
        if self.plain:
            return self
        made = ensure(self.live)
        if self.snap is None and self.seed is not None and not made:
            taken = self.seed.moved_on(self.live, wait=False)   # never waits on a screen the keeper reads
            if taken is not None:                   # the page's snapshot: its rows are shared, the dicts our own
                base, gaps = taken
                self.snap = Snapshot(dict(base._rows), dict(base._order), dict(base._by_row), self.live, base.mark)
                self.gaps = dict(gaps)
        if made or self.snap is None or _pruned(self.live, self.snap.mark, self.gaps):
            self.snap, self.gaps, self._touched = read(self.live), {}, set()
            self.fetched += 1
            return self
        ids, mark = _feed(self.live, self.snap.mark, self.gaps)
        self._touched.update(i for i in ids if not i.startswith("meta:"))
        self.snap.mark = mark
        self.snap._memo = {}                        # a mark another wrote may be behind what was derived
        return self

    def fresh(self) -> None:
        """Read what others wrote since the pass began: before a step that shares its marks with a command outside the
        watch (core.notify, with `mand health --push`)."""
        if not self.plain and self.snap is not None:
            scans, fetched = self.scans, self.fetched
            self.begin()
            self.scans, self.fetched = scans, fetched + 1

    def _view(self) -> Snapshot:
        if self.snap is None:
            self.begin()
        s = self.snap
        if self._touched:
            ids, self._touched = sorted(self._touched), set()
            found_rows, found_trans = _fetch(self.live, ids)
            self.fetched += 1
            for i in ids:
                s._rows.pop(i, None)
                s._order.pop(i, None)
                s._by_row.pop(i, None)
            rows, order = _decode_rows(found_rows)
            s._rows.update(rows)
            s._order.update(order)
            again: dict[str, list] = {}
            _decode_transitions(found_trans, again)
            s._by_row.update(again)
            s._sorted, s._all, s._memo = None, None, {}
        return s

    @property
    def memo(self):
        """What is derived from the pass's read, made once until the pass writes (core.reads `memo`, `kept`); None on
        a ledger that is not a store, where each call makes it."""
        return None if self.plain else self._keep

    def _keep(self, key, make: Callable[[], Any]):
        return self._view().memo(key, make)

    # the Ledger contract
    def get(self, row_id: str) -> Row | None:
        if self.plain:
            return self.live.get(row_id)
        row = self._view().get(row_id)
        return _copy(row) if row is not None and self.copies else row

    def rows(self, kind: str | None = None, since: datetime | None = None, open_only: bool = False) -> Iterator[Row]:
        if not open_only:
            self.scans[kind or ""] = self.scans.get(kind or "", 0) + 1
        if self.plain:
            yield from self.live.rows(kind, since, open_only)
            return
        for row in list(self._view().rows(kind, since, open_only)):    # a list: a put inside the loop moves the snapshot
            yield _copy(row) if self.copies else row

    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]:
        if self.plain:
            yield from self.live.transitions(row_id, since)
            return
        yield from list(self._view().transitions(row_id, since))

    def put(self, row: Row) -> None:
        self.live.put(row)
        self._touched.add(row.id)

    def record(self, t: Transition) -> bool:
        new = self.live.record(t)
        self._touched.add(t.row_id)
        return new

    def erase(self, row_id: str, record: Transition):
        try:
            return self.live.erase(row_id, record)
        finally:
            self.snap = None                        # read whole again: an erasure removes transitions of other rows

    def chain(self):
        return self.live.chain()

    def cursor(self, name: str):
        return self.live.cursor(name)

    def set_cursor(self, name: str, at: datetime) -> None:
        self.live.set_cursor(name, at)

    def marks(self, prefix: str) -> dict[str, str]:
        if self.plain:
            return self.live.marks(prefix)
        if self._marks is None:
            self._marks = dict(self.live.marks(""))
            self.fetched += 1
        return {k: v for k, v in self._marks.items() if k.startswith(prefix)}

    def set_mark(self, name: str, value: str | None) -> None:
        self.live.set_mark(name, value)
        if self._marks is not None:
            if value is None:
                self._marks.pop(name, None)
            else:
                self._marks[name] = value
        if self.snap is not None:
            self.snap._memo = {}

    def differs(self) -> str | None:
        """How the pass's read differs from the store now, as one line, or None: what the tests hold every pass to
        (MANDATELY_CHECK_SHARED), so a step that changes a row it read without putting it back fails there."""
        if self.plain:
            return None
        mine, store = self._view(), read(self.live)
        for rid in sorted(set(mine._rows) | set(store._rows)):
            if mine._rows.get(rid) != store._rows.get(rid):
                return f"row {rid}: the pass reads {mine._rows.get(rid)!r}, the store holds {store._rows.get(rid)!r}"
            a, b = [t for _, t in mine._by_row.get(rid, [])], [t for _, t in store._by_row.get(rid, [])]
            if a != b:
                return f"transitions of {rid}: the pass reads {len(a)}, the store holds {len(b)}"
        if [r.id for r in mine.rows()] != [r.id for r in store.rows()]:
            return "the rows' order differs from the store's"
        if self._marks is not None and self._marks != dict(self.live.marks("")):
            return "the marks differ from the store's"
        return None


def held(ledger, whole: bool = False):
    """`ledger` keeping what `memo`, `index` and `kept` make until the ledger next changes: a command's run (cli/common.py
    `_ledger`), as a pass's `Shared` keeps its memo until a write. The memo is kept at the change feed's position
    (`position`) and cleared whole once the feed has moved, by a write of the command's own or of anyone's, so the
    command reads what it wrote and the long-lived watch keeps nothing an older position made; a mark a clock moves
    (`BEATS`) moves no feed, as it moves no screen. Rows are read as before, one kind at a time: nothing is read whole.
    Without a feed (a ledger no watch has read) it keeps nothing.
    `whole`: a command that reads most of the ledger, and some kinds of it many times over, reads it as the watch's pass
    does (`Shared`): once whole, then only the rows it wrote again. `mand departure` read every merge again for each
    deploy, and every change again for each place it filed a train for: 40 minutes on 2026-12-21 (STK-6140)."""
    if whole:
        return Shared.of(ledger)
    if getattr(ledger, "db", None) is None or "read_changes" not in _tables(ledger):
        return ledger                           # no feed: nothing would clear what it kept (`position` reads 0)
    kept, at = {}, [position(ledger)]

    def keep(key, make: Callable[[], Any]):
        if at[0] != (now := position(ledger)):  # the feed moved: what any of it read may have changed, as Shared's write
            kept.clear()
            at[0] = now
        return kept[key] if key in kept else kept.setdefault(key, make())
    ledger.memo, ledger._memo = keep, kept
    return ledger


def once(ledger):
    """`ledger` as one pass of the watch reads it (`Shared`, as cli/dashboards.py `write_rows`): a command that reads
    the findings or the cracks makes each lookup the waits build (`index`) once. On the bare ledger every call made it
    again: `mand health` and `mand inbox --write` read every merge on the ledger once per change a wait asked about,
    8.9 million rows in one `mand health` of 6 minutes on 2026-12-04, where the watch's pass takes 2 seconds for the
    same findings. It changes no row it reads, so it takes them uncopied, as a screen does."""
    return Shared(ledger, copies=False).begin()
