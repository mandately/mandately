"""A SQLite ledger copied into Postgres (adapters/postgres.py `copy_from_sqlite`, STK-2678): every row, transition,
seq, hash and cursor arrives unchanged, the chain verifies alike, the reports read the same, and Postgres goes on
recording where SQLite stopped; writers at once never fork its chain. Runs on the rehearsal stack (STK-2694), see
README.md here.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from mandately.adapters import postgres
from mandately.adapters.postgres import PostgresLedger, copy_from_sqlite
from mandately.core import policy, watch
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.evidence import chain
from test_properties import BoardSource, GitSource, history, numbers, pack

T0 = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)


@pytest.fixture
def watched(tmp_path):
    """A SQLite ledger on disk from two watch passes over a morning of work, with its policy."""
    pol = policy.load(pack(tmp_path))
    evs = history()
    board = BoardSource([e for e in evs if e.source == "board"])
    forge = GitSource([e for e in evs if e.source == "git"])
    led = SQLiteLedger(tmp_path / "ledger.db")
    watch.run_once(pol, led, board, forge, start=T0, now=T0 + timedelta(hours=2))
    watch.run_once(pol, led, board, forge, now=T0 + timedelta(hours=6))
    return pol, led


def meta(led) -> list[tuple]:
    return sorted(led.db.execute("SELECT key, value FROM meta").fetchall())


def test_a_sqlite_ledger_copies_into_postgres_unchanged(watched, postgres_dsn):
    pol, src = watched
    dsn = postgres_dsn()
    dst = PostgresLedger(dsn)
    counts = copy_from_sqlite(src, dst)
    assert counts == {"rows": len(list(src.rows())), "transitions": len(list(src.chain())), "meta": len(meta(src)),
                      "erased": 0}
    assert {t.event for t in src.transitions()} >= {e.id for e in history()}     # every event, and the watch's own
    assert {"schema", "cursor:watch:board", "cursor:watch:git"} <= {k for k, _ in meta(src)}   # and the watch's marks
    assert list(dst.chain()) == list(src.chain())                               # seq, every field, every hash
    assert list(dst.rows()) == list(src.rows()) and list(dst.transitions()) == list(src.transitions())
    assert meta(dst) == meta(src)
    assert chain.verify(dst.chain()) == [] == chain.verify(src.chain())
    assert numbers(pol, dst) == numbers(pol, src)
    # a second process opens the copy as a current ledger and goes on where SQLite stopped
    again = PostgresLedger(dsn)
    nxt = Transition("board:WX-3", T0 + timedelta(hours=7), "done", "ann", "person", "in_review", event="e-next")
    assert again.record(nxt) and src.record(nxt)
    assert list(again.chain())[-1] == list(src.chain())[-1]
    assert list(again.chain())[-1][0] == counts["transitions"] + 1
    assert chain.verify(again.chain()) == []
    again.close()
    dst.close()


def test_a_broken_chain_is_copied_broken_at_the_same_seq(watched, postgres_dsn):
    _, src = watched
    src.db.execute("UPDATE transitions SET reason = 'edited later' WHERE seq = 5")
    src.db.commit()
    dst = PostgresLedger(postgres_dsn())
    copy_from_sqlite(src, dst)
    assert chain.verify(dst.chain()) == chain.verify(src.chain()) != []
    assert "seq 5" in chain.verify(dst.chain())[0]
    dst.close()


def test_the_copy_goes_only_into_an_empty_ledger_and_changes_nothing_when_refused(watched, postgres_dsn):
    _, src = watched
    dst = PostgresLedger(postgres_dsn())
    dst.put(Row("board:X-1", "request", "todo", T0, T0))
    with pytest.raises(ValueError, match="already holds 1 rows, 0 transitions and 0 erased entries"):
        copy_from_sqlite(src, dst)
    assert [r.id for r in dst.rows()] == ["board:X-1"] and list(dst.chain()) == []
    assert dst.cursor("watch:board") is None
    dst.close()


def test_a_copy_that_differs_is_undone_whole(watched, postgres_dsn, monkeypatch):
    _, src = watched
    dst = PostgresLedger(postgres_dsn())
    monkeypatch.setattr(postgres, "_same", lambda a, b: False)
    with pytest.raises(RuntimeError, match="was undone"):
        copy_from_sqlite(src, dst)
    assert list(dst.rows()) == [] and list(dst.chain()) == []
    assert dst.db.execute("SELECT key FROM meta").fetchall() == [("schema",)]
    src.record(Transition("board:WX-3", T0 + timedelta(hours=7), "done", "ann", "person", event="e-after"))
    assert chain.verify(src.chain()) == []                     # the source was only read
    dst.close()


def test_a_large_ledger_copies_whole(tmp_path, postgres_dsn):
    src = SQLiteLedger(tmp_path / "large.db")
    for i in range(3000):
        at = T0 + timedelta(seconds=i)
        src.put(Row(f"board:L-{i}", "request", "todo", at, at, data={"i": i, "text": "é" * (i % 7)}))
        for to in ("in_progress", "done"):
            src.record(Transition(f"board:L-{i}", at, to, "ann", "person", event=f"e{i}"))
    dst = PostgresLedger(postgres_dsn())
    assert copy_from_sqlite(src, dst) == {"rows": 3000, "transitions": 6000, "meta": 1, "erased": 0}
    assert list(dst.chain()) == list(src.chain()) and chain.verify(dst.chain()) == []
    dst.close()


def test_writers_at_once_never_fork_the_chain(postgres_dsn):
    import threading
    dsn = postgres_dsn()
    PostgresLedger(dsn).close()                                  # the tables, before the writers race

    def write(w: int) -> None:
        led = PostgresLedger(dsn)
        for i in range(50):
            led.record(Transition(f"board:W-{i % 5}", T0 + timedelta(seconds=i), f"s{w}", "ann", "person",
                                  event=f"e{i}"))
            led.record(Transition("board:W-0", T0, "shared", "ann", "person", event=f"same{i}"))   # all race on it
        led.close()
    threads = [threading.Thread(target=write, args=(w,)) for w in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    led = PostgresLedger(dsn)
    entries = list(led.chain())
    assert len(entries) == 4 * 50 + 50 and chain.verify(entries) == []
    assert [s for s, _ in entries] == list(range(1, len(entries) + 1))      # no seq spent on a repeat
    led.close()
