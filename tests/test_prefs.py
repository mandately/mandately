"""A person's own settings (core.prefs, STK-3904): one row per person beside the ledger, outside its chain, brought by the
step to schema 5 to a ledger the pre-release wrote, on SQLite and on Postgres (when MANDATELY_TEST_POSTGRES_DSN names a database).
Settings > You's calls are tests/screens/test_settings.py's."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mandately.core import ledger, migrations, prefs
from mandately.core.ledger import SQLiteLedger, Transition
from mandately.evidence import chain

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "upgrade" / "pre-release"
T0 = datetime(2026, 11, 19, 9, tzinfo=timezone.utc)


def _held(led) -> tuple:
    """What the ledger holds and the chain says: what a person's own settings must never change."""
    counts = tuple(led.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("rows", "transitions", "erased"))
    meta = led.db.execute("SELECT key, value FROM meta ORDER BY key").fetchall()
    return counts, [tuple(m) for m in meta], chain.verify(led.chain(), refill=migrations.fill)


def test_a_person_with_no_row_reads_the_defaults_and_a_change_keeps_only_what_it_names(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    assert prefs.get(led, "ann@wexby.test") == prefs.Prefs()
    got = prefs.put(led, "Ann@Wexby.test ", {"theme": "dark"}, T0)        # her sign-in's email, as Multica wrote it
    assert (got.theme, got.asks_only, got.quiet_from, got.updated) == ("dark", False, None, T0.isoformat())
    got = prefs.put(led, "ann@wexby.test", {"quiet": {"from": "22:00", "until": "07:00"}, "asks_only": True})
    assert (got.theme, got.asks_only, got.quiet_from, got.quiet_until) == ("dark", True, "22:00", "07:00")
    assert prefs.get(led, "ANN@wexby.test") == got                          # one row: the email lower-cased
    assert prefs.put(led, "ann@wexby.test", {"quiet": {"from": "", "until": ""}}).quiet_from is None
    led.db.close()


def test_one_persons_change_leaves_another_persons_row_as_it_was(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    bo = prefs.put(led, "bo@wexby.test", {"theme": "light", "quiet": {"from": "20:00", "until": "08:00"}}, T0)
    prefs.put(led, "ann@wexby.test", {"theme": "dark", "asks_only": True})
    assert prefs.get(led, "bo@wexby.test") == bo
    assert led.db.execute("SELECT count(*) FROM prefs").fetchone() == (2,)
    led.db.close()


@pytest.mark.parametrize("change, says", [
    ({}, "Send the setting you change."),
    ({"colour": "red"}, "colour is no setting of your own"),
    ({"theme": "blue"}, "A theme is light, dark or as your system."),
    ({"asks_only": "yes"}, "Asks only is on or off."),
    ({"quiet": {"from": "22:00"}}, "Quiet hours have a start and an end."),
    ({"quiet": {"from": "22:00", "until": ""}}, "Give your quiet hours a start and an end, or clear both."),
    ({"quiet": {"from": "25:00", "until": "07:00"}}, "A quiet hour is a time of day, such as 22:00."),
    ({"quiet": {"from": "07:00", "until": "07:00"}}, "start and end at the same time"),
])
def test_a_change_that_does_not_read_is_refused_and_keeps_nothing(tmp_path, change, says):
    led = SQLiteLedger(tmp_path / "ledger.db")
    with pytest.raises(ValueError, match=says):
        prefs.put(led, "ann@wexby.test", change)
    assert led.db.execute("SELECT count(*) FROM prefs").fetchone() == (0,)
    with pytest.raises(ValueError, match="the email they signed in with"):
        prefs.get(led, " ")
    led.db.close()


def test_quiet_hours_lists_each_person_who_set_them_and_raises_when_the_store_does_not_answer(tmp_path):
    """What core.notify holds a person's asks by (STK-3956): only the rows with both ends, by the key each is kept under."""
    led = SQLiteLedger(tmp_path / "ledger.db")
    assert prefs.quiet_hours(led) == {}
    prefs.put(led, "Ann@wexby.test", {"quiet": {"from": "22:00", "until": "07:00"}})
    prefs.put(led, "bo@wexby.test", {"theme": "dark", "asks_only": True})          # no quiet hours of his own
    assert prefs.quiet_hours(led) == {"ann@wexby.test": ("22:00", "07:00")}
    led.db.execute("DROP TABLE prefs")
    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        prefs.quiet_hours(led)
    led.db.close()


def test_a_persons_settings_are_outside_the_chain_the_rows_and_the_marks(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    led.record(Transition("board:WX-1", T0, "todo", "ann", "person", event="c:1", verdict="proceed", rule="intake"))
    led.set_mark("watch:last", T0.isoformat())
    before = _held(led)
    prefs.put(led, "ann@wexby.test", {"theme": "dark", "quiet": {"from": "22:00", "until": "07:00"}})
    assert _held(led) == before and before[2] == []
    assert [t.row_id for t in led.transitions()] == ["board:WX-1"]
    led.db.close()


def test_the_step_to_5_brings_the_0_1_0_ledger_a_prefs_table_with_its_entries_and_chain_kept(tmp_path):
    shutil.copy(FIXTURE / "ledger.db", tmp_path / "ledger.db")
    con = sqlite3.connect(tmp_path / "ledger.db")
    assert con.execute("SELECT 1 FROM sqlite_master WHERE name = 'prefs'").fetchone() is None      # the pre-release had none
    con.close()
    led = SQLiteLedger(tmp_path / "ledger.db")                   # opening migrates it: 3 to 4 to 5, and on
    assert led._version() == ledger.SCHEMA_VERSION
    counts, _, problems = _held(led)
    assert problems == [] and counts[2] > 0                       # the chain holds, retention's entries kept
    before = _held(led)
    prefs.put(led, "ann@wexby.test", {"theme": "dark"})
    assert _held(led) == before and prefs.get(led, "ann@wexby.test").theme == "dark"
    led.db.close()
    again = SQLiteLedger(tmp_path / "ledger.db")                  # current: nothing runs again, the row stays
    assert prefs.get(again, "ann@wexby.test").theme == "dark"
    again.db.close()


def test_the_step_to_5_run_on_a_ledger_that_has_the_table_changes_nothing(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    prefs.put(led, "ann@wexby.test", {"theme": "light"}, T0)
    led.db.execute("UPDATE meta SET value = '4' WHERE key = 'schema'")     # as if the version had not moved on
    led.db.commit()
    led.db.close()
    again = SQLiteLedger(tmp_path / "ledger.db")
    assert again._version() == ledger.SCHEMA_VERSION and prefs.get(again, "ann@wexby.test").updated == T0.isoformat()
    again.db.close()


def test_postgres_takes_the_step_to_5_when_asked_and_keeps_each_persons_row_apart(tmp_path, postgres_dsn):
    from mandately.adapters import postgres
    shutil.copy(FIXTURE / "ledger.db", tmp_path / "ledger.db")
    src, dsn = SQLiteLedger(tmp_path / "ledger.db"), postgres_dsn()
    prefs.put(src, "bo@wexby.test", {"theme": "light"}, T0)       # kept on a SQLite stack before the move
    dst = postgres.PostgresLedger(dsn)
    postgres.copy_from_sqlite(src, dst)
    src.db.close()
    assert prefs.get(dst, "bo@wexby.test").theme == "light"        # the copy brings each person's row
    dst.db.execute("DROP TABLE prefs")                             # as a ledger at schema 4 holds it
    dst.db.execute("UPDATE meta SET value = '4' WHERE key = 'schema'")
    dst.close()
    with pytest.raises(ledger.SchemaMismatch,
                       match=rf"schema 4, and this Mandately reads schema {ledger.SCHEMA_VERSION}\. Upgrade it once"):
        postgres.PostgresLedger(dsn)                               # never on open
    assert postgres.upgrade(dsn) == list(range(5, int(ledger.SCHEMA_VERSION) + 1)) and postgres.upgrade(dsn) == []
    led = postgres.PostgresLedger(dsn)
    before = _held(led)
    assert before[2] == []
    prefs.put(led, "Ann@wexby.test", {"theme": "dark", "asks_only": True})
    prefs.put(led, "bo@wexby.test", {"quiet": {"from": "20:00", "until": "08:00"}})
    assert _held(led) == before
    bo = prefs.get(led, "bo@wexby.test")                           # his row from the copy went with the table
    assert (prefs.get(led, "ann@wexby.test").theme, bo.theme, bo.quiet_from) == ("dark", "system", "20:00")
    led.close()
