"""The ledger's contract (`core.ledger.Ledger`), held by every store: SQLite (the default, run in CI) and Postgres
(adapters/postgres.py, run when MANDATELY_TEST_POSTGRES_DSN names a database; CI has none, STK-2678). Each store keeps
the same values, the same order and the same hash chain, so the reports read alike from either.
"""
from __future__ import annotations

import dataclasses
import inspect
from datetime import datetime, timedelta, timezone

import pytest

from mandately.core import policy, watch
from mandately.core.ledger import SCHEMA_VERSION, Ledger, Row, SQLiteLedger, Transition
from mandately.evidence import chain
from test_properties import BoardSource, GitSource, history, numbers, pack

T0 = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)
CET = timezone(timedelta(hours=1))
STORES = ("sqlite", "postgres")


def ledger_class(kind: str) -> type:
    if kind == "sqlite":
        return SQLiteLedger
    from mandately.adapters.postgres import PostgresLedger      # imports without psycopg; opening one needs it
    return PostgresLedger


class Store:
    """new() opens an empty ledger; reopen(led) opens the same one again, as a second process would."""

    def __init__(self, request, tmp_path):
        self.kind, self.tmp, self.opened, self.n = request.param, tmp_path, [], 0
        if self.kind == "postgres":
            self.dsn = request.getfixturevalue("postgres_dsn")

    def new(self):
        self.n += 1
        where = self.tmp / f"ledger{self.n}.db" if self.kind == "sqlite" else self.dsn()
        return self._open(where)

    def reopen(self, led):
        return self._open(led._where)

    def _open(self, where):
        led = ledger_class(self.kind)(where)
        led._where = where
        self.opened.append(led)
        return led

    def close(self):
        for led in self.opened:
            (led.close if hasattr(led, "close") else led.db.close)()


@pytest.fixture(params=STORES)
def store(request, tmp_path):
    s = Store(request, tmp_path)
    yield s
    s.close()


def full_row(**kw) -> Row:
    base = dict(id="board:WX-1", kind="request", state="todo", opened=T0.astimezone(CET), updated=T0 + timedelta(
        microseconds=250_000), owner="ann", closed=None, impact="C", consent={"scope": ["api/*"], "keys": "none"},
        cost=0.1 + 0.2, outcome=None, refs=["git:o/api#1"], data={"title": "Café, 東京", "n": [1, {"b": None}]})
    return Row(**{**base, **kw})


def tr(row_id="board:WX-1", minutes=0, to="in_progress", event="e1", **kw) -> Transition:
    return Transition(row_id, T0 + timedelta(minutes=minutes), to, kw.pop("actor", "ann"), kw.pop("actor_type", "person"),
                      event=event, **{"verdict": "proceed", **kw})


# --- the contract itself -----------------------------------------------------------------------------------------

CONTRACT = sorted(n for n, v in vars(Ledger).items() if callable(v) and not n.startswith("_"))


@pytest.mark.parametrize("kind", STORES)
def test_every_store_holds_every_member_of_the_ledger_contract_with_its_parameters(kind):
    # read from the protocol, so a member added to Ledger fails here for each store that lacks it (STK-2678: erase)
    assert {"put", "record", "chain", "erase"} <= set(CONTRACT)
    cls = ledger_class(kind)
    assert [n for n in CONTRACT if not callable(getattr(cls, n, None))] == []
    params = lambda f: list(inspect.signature(f).parameters)
    assert {n: params(getattr(cls, n)) for n in CONTRACT} == {n: params(getattr(Ledger, n)) for n in CONTRACT}


# --- rows ---------------------------------------------------------------------------------------------------------

def test_a_row_comes_back_as_it_was_put(store):
    led = store.new()
    row = full_row()
    led.put(row)
    got = led.get(row.id)
    assert got == row
    assert got.opened.tzinfo is not None and got.opened.utcoffset() == timedelta(0)      # kept in UTC
    assert led.get("board:none") is None


def test_putting_a_row_again_updates_it_and_keeps_when_it_was_opened(store):
    led = store.new()
    led.put(full_row())
    led.put(full_row(state="done", opened=T0 + timedelta(days=1), updated=T0 + timedelta(hours=2), closed=T0 +
                     timedelta(hours=2), owner=None, cost=None, outcome="done", refs=[], data={}))
    got = led.get("board:WX-1")
    assert (got.state, got.opened, got.closed, got.owner, got.cost, got.outcome, got.refs, got.data) == (
        "done", T0, T0 + timedelta(hours=2), None, None, "done", [], {})
    assert len(list(led.rows())) == 1


def test_rows_filter_by_kind_and_by_time_to_the_microsecond_in_the_order_opened(store):
    led = store.new()
    led.put(full_row(id="git:o/api#1", kind="land", opened=T0 + timedelta(minutes=2), updated=T0 + timedelta(
        seconds=1)))
    led.put(full_row(id="board:WX-2", opened=T0 + timedelta(minutes=1), updated=T0))
    led.put(full_row(id="board:WX-1", opened=T0, updated=T0 + timedelta(microseconds=500_000)))
    assert [r.id for r in led.rows()] == ["board:WX-1", "board:WX-2", "git:o/api#1"]
    assert [r.id for r in led.rows(kind="request")] == ["board:WX-1", "board:WX-2"]
    # ISO times compare as text: 09:00:00+00:00 sorts before 09:00:00.500000+00:00 only in byte order
    assert [r.id for r in led.rows(since=T0)] == ["board:WX-1", "board:WX-2", "git:o/api#1"]
    assert [r.id for r in led.rows(since=T0 + timedelta(microseconds=1))] == ["board:WX-1", "git:o/api#1"]
    assert [r.id for r in led.rows(kind="request", since=T0 + timedelta(microseconds=600_000))] == []


def test_a_row_of_another_kind_is_refused_before_it_reaches_a_store():
    with pytest.raises(ValueError):
        full_row(kind="ticket")


# --- transitions --------------------------------------------------------------------------------------------------

def test_a_transition_is_recorded_once(store):
    led = store.new()
    led.put(full_row())
    assert led.record(tr()) is True and led.record(tr()) is False
    assert led.record(tr(to="done")) is True                         # the same event, another state
    assert [t.to_state for t in led.transitions("board:WX-1")] == ["in_progress", "done"]
    with pytest.raises(ValueError):
        led.record(tr(event="e2", verdict="maybe"))
    assert len(list(led.chain())) == 2


def test_transitions_come_back_whole_in_time_order(store):
    led = store.new()
    led.put(full_row())
    led.put(full_row(id="board:WX-2"))
    a = tr(minutes=5, event="e1", from_state="todo", rule="classes.C.start@1", reason="Ann released it.", agrees=True)
    b = Transition("board:WX-2", (T0 + timedelta(minutes=1)).astimezone(CET), "in_progress", "claude", "agent",
                   event="e2", verdict="ask", agrees=False)
    c = tr(minutes=1, event="e3", to="in_review", verdict="record", agrees=None)     # same time as b, recorded later
    for t in (a, b, c):
        assert led.record(t)
    got = list(led.transitions())
    assert [t.event for t in got] == ["e2", "e3", "e1"]
    strip = lambda t: dataclasses.replace(t, hash="")
    assert strip(got[2]) == a and strip(got[0]) == b and strip(got[1]) == c
    assert [t.agrees for t in got] == [False, None, True]
    assert all(t.at.utcoffset() == timedelta(0) for t in got)
    assert [t.event for t in led.transitions("board:WX-1")] == ["e3", "e1"]
    assert [t.event for t in led.transitions(since=T0 + timedelta(minutes=2))] == ["e1"]
    assert [t.event for t in led.transitions("board:WX-2", since=T0 + timedelta(minutes=2))] == []


def test_every_transition_is_linked_in_the_order_recorded_with_the_same_hashes_in_every_store(store):
    led = store.new()
    led.put(full_row())
    recorded = [tr(minutes=m, event=f"e{m}", agrees=(m % 2 == 0)) for m in (3, 1, 2)]
    for t in recorded:
        led.record(t)
    led.record(recorded[0])                                          # a repeat adds no link
    prev, want = chain.GENESIS, []
    for t in recorded:
        prev = chain.link(prev, t)
        want.append(prev)
    entries = list(led.chain())
    assert [t.hash for _, t in entries] == want
    assert [s for s, _ in entries] == sorted(s for s, _ in entries)
    assert chain.verify(entries) == []


# --- erasure (core.retention) ------------------------------------------------------------------------------------

def erasure(minutes=60) -> Transition:
    return Transition("board:WX-1", T0 + timedelta(minutes=minutes), chain.ERASED, "mandately", "bot", "done",
                      verdict="record", rule="retention.request@1", reason="Closed past its period.")


def erased_ledger(led):
    """WX-1 with three transitions and WX-2 with one between them, then WX-1 erased: seqs 1, 2 and 4 go, and 5
    records it."""
    led.put(full_row())
    led.put(full_row(id="board:WX-2"))
    for t in (tr(event="e1"), tr(event="e2", to="in_review"), tr("board:WX-2", event="e3"), tr(event="e4", to="done")):
        assert led.record(t)
    return led, led.erase("board:WX-1", erasure())


def test_an_erased_row_leaves_its_seqs_and_hashes_and_the_chain_still_holds(store):
    reference, _ = erased_ledger(SQLiteLedger())
    led, seqs = erased_ledger(store.new())
    assert seqs == [1, 2, 4]
    assert led.get("board:WX-1") is None and [r.id for r in led.rows()] == ["board:WX-2"]
    entries = list(led.chain())
    assert [(s, isinstance(t, chain.Erased)) for s, t in entries] == [(1, True), (2, True), (3, False), (4, True),
                                                                       (5, False)]
    record = entries[-1][1]
    assert (record.row_id, record.to_state, record.event, chain.erased_seqs(record)) == (
        "board:WX-1", chain.ERASED, "erase:1,2,4", [1, 2, 4])
    assert [t.event for t in led.transitions()] == ["e3", "erase:1,2,4"]
    assert chain.verify(entries) == [] and entries == list(reference.chain())
    # the next record links after the erasure record, at the seq after it
    nxt = tr("board:WX-2", minutes=90, event="e5", to="done")
    assert led.record(nxt) and reference.record(nxt)
    entries = list(led.chain())
    assert entries[-1][0] == 6 and entries[-1][1].hash == chain.link(record.hash, nxt)
    assert chain.verify(entries) == [] and entries == list(reference.chain())
    # an id with no row is not erased and nothing changes
    assert led.erase("board:none", erasure()) is None and list(led.chain()) == entries


def test_a_second_erasure_of_the_same_id_keeps_the_first_record(store):
    led, first = erased_ledger(store.new())
    led.put(full_row())                                              # the row comes back
    assert led.record(tr(minutes=120, event="e6"))
    second = led.erase("board:WX-1", erasure(minutes=180))
    assert second == [6] and not set(first) & set(second)
    assert [t.event for t in led.transitions("board:WX-1")] == ["erase:1,2,4", "erase:6"]
    assert chain.verify(led.chain()) == []


def test_an_erasure_and_a_record_after_reopening_link_after_the_last_erased_entry(store):
    led, _ = erased_ledger(store.new())
    again = store.reopen(led)
    assert again.record(tr("board:WX-2", minutes=90, event="e5", to="done"))
    assert [s for s, _ in again.chain()] == [1, 2, 3, 4, 5, 6] and chain.verify(again.chain()) == []


# --- cursors, marks and reopening ---------------------------------------------------------------------------------

def test_a_cursor_is_kept_and_moved(store):
    led = store.new()
    assert led.cursor("watch:board") is None
    led.set_cursor("watch:board", T0.astimezone(CET))
    led.set_cursor("watch:board", T0 + timedelta(hours=1))
    led.set_cursor("watch:git", T0)
    assert (led.cursor("watch:board"), led.cursor("watch:git")) == (T0 + timedelta(hours=1), T0)


def test_a_mark_is_kept_replaced_listed_by_prefix_and_dropped(store):
    led = store.new()
    assert led.marks("check:") == {}
    led.set_mark("check:git:o/api#1", "a1")
    led.set_mark("check:git:o/api#1", "b2")                          # replaced, not added
    led.set_mark("check:git:o/api#2", "c3")
    led.set_mark("checked:git:o/api#3", "d4")                        # another prefix that shares the first letters
    led.set_mark("ask:board:WX-1", "e5")
    led.set_cursor("check:git:o/api#9", T0)                          # a cursor of the same name is not a mark
    assert led.marks("check:") == {"check:git:o/api#1": "b2", "check:git:o/api#2": "c3"}
    assert led.marks("ask:") == {"ask:board:WX-1": "e5"}
    led.set_mark("check:git:o/api#1", None)
    led.set_mark("check:git:o/api#7", None)                          # dropping a mark that was never kept
    assert led.marks("check:") == {"check:git:o/api#2": "c3"}
    assert store.reopen(led).marks("check:") == {"check:git:o/api#2": "c3"}
    assert led.cursor("check:git:o/api#9") == T0 and list(led.rows()) == []         # never a row


def test_a_second_process_reads_and_continues_the_same_ledger(store):
    led = store.new()
    led.put(full_row())
    led.record(tr(event="e1"))
    led.set_cursor("watch:board", T0)
    again = store.reopen(led)
    assert again.get("board:WX-1") == full_row() and again.cursor("watch:board") == T0
    assert again.record(tr(event="e1")) is False and again.record(tr(event="e2"))
    assert chain.verify(led.chain()) == [] and len(list(led.chain())) == 2
    assert again.db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0] == SCHEMA_VERSION


def test_a_row_put_while_reading_rows_and_transitions_lands_beside_another_processs_write(store):
    """13 loops of the pass put a row inside a loop over `rows` (core/closing.py, core/seats.py, ...). With the read
    left open, SQLite refused that put at once ("database is locked") when the stack's page wrote meanwhile (STK-3765:
    test_inbox's watch pass, 2 CI runs)."""
    led = store.new()
    for n in (1, 2):
        led.put(full_row(id=f"board:WX-{n}"))
        led.record(tr(row_id=f"board:WX-{n}", event=f"e{n}"))
    page = store.reopen(led)
    for i, row in enumerate(led.rows(kind="request")):
        page.put(full_row(id=f"board:WX-{10 + i}", kind="box"))
        led.put(dataclasses.replace(row, state="done"))
    for i, t in enumerate(led.transitions()):
        page.record(tr(row_id=f"board:WX-{10 + i}", event=f"p{i}"))
        led.record(tr(row_id=t.row_id, minutes=1, to="done", event=f"d{i}"))
    assert [r.state for r in page.rows(kind="request")] == ["done", "done"] and len(list(page.transitions())) == 6


# --- the core on each store ---------------------------------------------------------------------------------------

def test_the_watch_records_the_same_ledger_and_the_same_numbers_in_every_store(store, tmp_path):
    pol = policy.load(pack(tmp_path))
    evs = history()
    board = BoardSource([e for e in evs if e.source == "board"])
    forge = GitSource([e for e in evs if e.source == "git"])
    reference, led = SQLiteLedger(), store.new()
    for target in (reference, led):
        watch.run_once(pol, target, board, forge, start=T0, now=T0 + timedelta(hours=2))
        watch.run_once(pol, target, board, forge, now=T0 + timedelta(hours=6))

    def entries(x):
        return [(s, t) for s, t in x.chain()]
    own = [t for _, t in led.chain() if not t.rule.startswith(("intake.", "inbox.", "zoom."))]  # intake's, zoom's aside
    assert entries(led) == entries(reference) and len(own) == len(evs)
    assert list(led.rows()) == list(reference.rows())
    assert numbers(pol, led) == numbers(pol, reference)
    assert led.cursor("watch:board") == reference.cursor("watch:board") == T0 + timedelta(hours=6)


# --- Postgres only ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("store", ["postgres"], indirect=True)
def test_postgres_keeps_text_in_byte_order_whatever_the_database_collation(store):
    led = store.new()
    loose = led.db.execute(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = current_schema() "
        "AND data_type = 'text' AND collation_name IS DISTINCT FROM 'C'").fetchall()
    assert loose == []
    kinds = dict(led.db.execute(
        "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = current_schema() "
        "AND column_name IN ('cost', 'seq', 'agrees')").fetchall())
    assert kinds == {"cost": "double precision", "seq": "bigint", "agrees": "integer"}


@pytest.mark.parametrize("store", ["postgres"], indirect=True)
def test_a_copy_of_an_erased_sqlite_ledger_verifies_the_same_and_goes_on_alike(store, tmp_path):
    from mandately.adapters.postgres import copy_from_sqlite
    src, _ = erased_ledger(SQLiteLedger(tmp_path / "erased.db"))
    dst = store.new()
    counts = copy_from_sqlite(src, dst)
    assert (counts["transitions"], counts["erased"]) == (2, 3)
    assert list(dst.chain()) == list(src.chain()) and chain.verify(dst.chain()) == [] == chain.verify(src.chain())
    nxt = tr("board:WX-2", minutes=90, event="e5", to="done")
    assert dst.record(nxt) and src.record(nxt)
    assert list(dst.chain()) == list(src.chain()) and list(dst.chain())[-1][0] == 6
    src.db.close()


@pytest.mark.parametrize("store", ["postgres"], indirect=True)
def test_postgres_refuses_a_ledger_from_another_schema_version(store):
    from mandately.adapters.postgres import SchemaMismatch
    led = store.new()
    led.db.execute("UPDATE meta SET value = '99' WHERE key = 'schema'")
    with pytest.raises(SchemaMismatch, match="schema 99"):
        store.reopen(led)
