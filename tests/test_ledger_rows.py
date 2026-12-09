"""`mand ledger --kind <kind>` (STK-3663): one kind's rows, read-only, so a caller (a team's own script, a standup)
reads the ledger through a verb and never imports `local.open_ledger` or `rows(kind=...)` itself. With `--json` each
row is exactly the keys of ROW, in that order, kept across versions: a change to it is a breaking change in
docs/workspace-management/upgrades.md. Bare `mand ledger` and `--watched` are the stack's healthcheck and keep their text and exit codes."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_ledger_store import SHOWN, URL, stand  # noqa: F401 - the Postgres stand-in

ROW = ["id", "kind", "state", "opened", "updated", "closed", "owner", "refs", "data"]


def at(day: int, hour: int = 9) -> datetime:
    return datetime(2026, 11, day, hour, tzinfo=timezone.utc)


ROWS = [
    Row(id="sentry:1", kind="incident", state="open", opened=at(10), updated=at(14), owner="ops",
        refs=["board:WX-3"], data={"source": "sentry", "title": "Render failed"}, impact="B", cost=1.5),
    Row(id="sentry:2", kind="incident", state="resolved", opened=at(11), updated=at(12), closed=at(12),
        outcome="resolved", data={"source": "sentry"}),
    Row(id="grafana:7", kind="incident", state="open", opened=at(12), updated=at(15, 8)),
    Row(id="board:WX-3", kind="request", state="released", opened=at(9), updated=at(15)),
]


def seed(led) -> None:
    for r in ROWS:
        led.put(r)
    led.record(Transition(row_id="sentry:1", at=at(16, 9), to_state="open", actor="watch", actor_type="bot",
                          event="sentry:1:opened"))


@pytest.fixture
def state(tmp_path, monkeypatch) -> Path:
    """A state folder holding the SQLite ledger of ROWS, and no Postgres URL."""
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    d = tmp_path / "state"
    d.mkdir()
    led = SQLiteLedger(d / "ledger.db")
    seed(led)
    led.db.close()
    return d


def run(capsys, state: Path, *args: str) -> tuple[int, str, str]:
    rc = cli.main(["-C", str(state.parent), "ledger", "--state", str(state), *args])
    out, err = capsys.readouterr()
    return rc, out, err


def listed(capsys, state: Path, *args: str) -> list[dict]:
    rc, out, err = run(capsys, state, "--kind", "incident", "--json", *args)
    assert rc == 0 and not err, err
    return json.loads(out)


# --- the contract -------------------------------------------------------------------------------------------------
def test_json_lists_one_kinds_rows_with_the_pinned_keys_in_order(state, capsys):
    got = listed(capsys, state)
    assert [list(r) for r in got] == [ROW] * 3                          # every row, the same keys, in this order
    assert [r["id"] for r in got] == ["sentry:1", "sentry:2", "grafana:7"]     # oldest opened first
    assert got[0] == {"id": "sentry:1", "kind": "incident", "state": "open", "opened": "2026-11-10T09:00:00+00:00",
                      "updated": "2026-11-14T09:00:00+00:00", "closed": None, "owner": "ops", "refs": ["board:WX-3"],
                      "data": {"source": "sentry", "title": "Render failed"}}
    assert got[1]["closed"] == "2026-11-12T09:00:00+00:00" and got[2]["owner"] is None and got[2]["refs"] == []


def test_open_leaves_out_the_closed_rows(state, capsys):
    assert [r["id"] for r in listed(capsys, state, "--open")] == ["sentry:1", "grafana:7"]


def test_since_keeps_the_rows_updated_at_or_after_then(state, capsys):
    assert [r["id"] for r in listed(capsys, state, "--since", "2026-11-14T09:00")] == ["sentry:1", "grafana:7"]
    assert [r["id"] for r in listed(capsys, state, "--since", "2026-11-15")] == ["grafana:7"]
    assert [r["id"] for r in listed(capsys, state, "--since", "2026-11-12", "--open")] == ["sentry:1", "grafana:7"]
    assert listed(capsys, state, "--since", "2026-11-16") == []


def test_a_kind_with_no_rows_is_an_empty_list(state, capsys):
    assert run(capsys, state, "--kind", "spend", "--json")[:2] == (0, "[]\n")
    assert run(capsys, state, "--kind", "spend") == (0, "No spend rows.\n", "")


def test_without_json_one_line_per_row(state, capsys):
    rc, out, err = run(capsys, state, "--kind", "incident")
    assert rc == 0 and not err
    assert out.splitlines() == [
        "sentry:1  open, waits on ops, opened 10 November 2026, updated 14 November 2026",
        "sentry:2  resolved, closed 12 November 2026",
        "grafana:7  open, opened 12 November 2026, updated 15 November 2026",
    ]
    rc, out, _ = run(capsys, state, "--kind", "incident", "--open", "--since", "2026-11-15")
    assert out == "grafana:7  open, opened 12 November 2026, updated 15 November 2026\n"


def test_the_list_writes_nothing(state, capsys):
    before = (state / "ledger.db").read_bytes()
    listed(capsys, state)
    run(capsys, state, "--kind", "incident", "--open")
    led = SQLiteLedger(state / "ledger.db")
    try:
        assert len(list(led.chain())) == 1 and len(list(led.rows())) == 4
    finally:
        led.db.close()
    assert (state / "ledger.db").read_bytes() == before


def test_the_flags_need_a_kind_and_a_known_one(state, capsys):
    for args in (["--json"], ["--open"], ["--since", "2026-11-12"]):
        rc, out, err = run(capsys, state, *args)
        assert rc == 2 and not out and "Name the kind of rows with --kind, like --kind incident." in err
    rc, out, err = run(capsys, state, "--kind", "incidents")
    assert rc == 2 and not out and "incidents is not a kind of row. The kinds are request, build," in err
    rc, out, err = run(capsys, state, "--kind", "incident", "--watched")
    assert rc == 2 and not out and "--watched reads the watch, not rows: run it without --kind." in err
    rc, _, err = run(capsys, state, "--kind", "incident", "--since", "last week")
    assert rc == 2 and "last week is not a date." in err


def test_without_a_ledger_the_flags_exit_1_with_todays_line(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    empty = tmp_path / "empty"
    empty.mkdir()
    want = (f"mand ledger: No ledger yet at {empty / 'ledger.db'}. Run mand baseline or mand watch first.\n")
    for args in ([], ["--kind", "incident"], ["--kind", "incident", "--json", "--open"],
                 ["--kind", "incident", "--since", "2026-11-12"]):
        assert run(capsys, empty, *args) == (1, "", want)
    assert not (empty / "ledger.db").exists()


# --- the ledger's address stays off the output --------------------------------------------------------------------
def test_no_ledger_address_in_the_rows(state, capsys):
    for args in (["--json"], [], ["--open"]):
        rc, out, err = run(capsys, state, "--kind", "incident", *args)
        assert rc == 0 and str(state) not in out + err and "ledger.db" not in out + err


def test_on_postgres_the_same_rows_and_no_url(tmp_path, monkeypatch, capsys, stand):  # noqa: F811
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    d = tmp_path / "pg-state"
    d.mkdir()
    rc, out, err = run(capsys, d, "--kind", "incident", "--json")
    assert (rc, out) == (1, "") and f"No ledger yet at {SHOWN}." in err and "s3cretpass" not in err
    led = stand.Ledger(URL)
    seed(led)
    led.close()
    got = listed(capsys, d)
    assert [list(r) for r in got] == [ROW] * 3 and [r["id"] for r in got] == ["sentry:1", "sentry:2", "grafana:7"]
    for args in (["--json"], ["--open"]):
        rc, out, err = run(capsys, d, "--kind", "incident", *args)
        assert rc == 0 and "postgres" not in out + err and "s3cretpass" not in out + err
    for led in stand.ledgers[1:]:                                       # each the verb opened, closed again
        with pytest.raises(sqlite3.ProgrammingError):
            led.db.execute("SELECT 1")
    assert not (d / "ledger.db").exists()


def test_on_a_real_postgres_the_rows_are_the_same(tmp_path, monkeypatch, capsys, postgres_dsn):
    """The same list from the Postgres store itself (skips where MANDATELY_TEST_POSTGRES_DSN is unset, as in CI)."""
    from mandately.adapters.postgres import PostgresLedger
    dsn = postgres_dsn()
    led = PostgresLedger(dsn)
    seed(led)
    led.close()
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    want = listed(capsys, _sqlite(tmp_path))
    monkeypatch.setenv("MANDATELY_LEDGER_URL", dsn)
    d = tmp_path / "pg-state"
    d.mkdir()
    assert listed(capsys, d) == want
    assert [r["id"] for r in listed(capsys, d, "--open", "--since", "2026-11-14T09:00")] == ["sentry:1", "grafana:7"]
    rc, out, err = run(capsys, d, "--kind", "incident")
    assert rc == 0 and dsn not in out + err


def _sqlite(tmp_path: Path) -> Path:
    d = tmp_path / "sqlite-state"
    d.mkdir()
    led = SQLiteLedger(d / "ledger.db")
    seed(led)
    led.db.close()
    return d


# --- bare `mand ledger` keeps its text ----------------------------------------------------------------------------
def test_bare_ledger_and_watched_keep_their_text_and_exit_codes(state, capsys):
    want = (f"The ledger is {state / 'ledger.db'}. It holds 4 rows and 1 transition, the last recorded at 09:00 UTC on "
            "16 November 2026.\n")
    assert run(capsys, state) == (0, want, "")
    rc, out, err = run(capsys, state, "--watched")
    assert out == want and rc in (0, 1)


def test_passes_says_how_near_real_time_the_watch_was_over_the_last_day(state, capsys):
    """STK-4785: the day's check reads its numbers with one command: the passes' median and 95th percentile, how many
    ran longer than the cadence, and each source's seconds from a change to its record, each "at most" its bin."""
    from datetime import timedelta
    from mandately.core import passes
    rc, out, _ = run(capsys, state, "--passes")
    assert rc == 0 and out.startswith("No pass of the watch is kept since ")
    led = SQLiteLedger(state / "ledger.db")
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    t = [0.0]
    for k, (took, board) in enumerate([(2.5, [0.8, 3.5]), (11.0, []), (1.5, [2.0]), (99.0, [])]):
        t[0] = 0.0
        at = now + timedelta(seconds=10 * k) if k < 3 else now - timedelta(days=2)     # the last outside the day
        steps = passes.Steps(led, at, every=10, clock=lambda: t[0])
        for lag in board:
            steps.heard("board", at - timedelta(seconds=lag))
        t[0] = took
        steps.end()
    led.db.close()
    rc, out, _ = run(capsys, state, "--passes")
    assert rc == 0, out
    lines = out.strip().splitlines()
    assert lines[0].startswith("The watch's passes in the 1 hour from ") and lines[0].endswith(
        ": 3 passes, median at most 3 s, 95th percentile at most 12 s. 1 pass ran longer than the cadence.")
    assert lines[1:] == ["A change on the board to its record: 3 changes, median at most 2 s, 95th percentile at "
                         "most 4 s.", "A change in git to its record: none counted yet."]
    rc, out, _ = run(capsys, state, "--passes", "--json")
    got = json.loads(out)
    assert (got["passes"], got["over"], got["pass"], got["git"]) == (3, 1, {"n": 3, "median": 3, "p95": 12},
                                                                      {"n": 0, "median": None, "p95": None})
    rc, out, _ = run(capsys, state, "--passes", "--since", (now - timedelta(days=3)).date().isoformat())
    assert "4 passes" in out and "95th percentile at most 120 s" in out
    rc, _, err = run(capsys, state, "--passes", "--kind", "incident")
    assert rc == 2 and "--passes reads the watch's passes" in err
