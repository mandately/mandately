"""Mandately reads its ledger once, not in full every few seconds (STK-4414).

The case: on 29 November 2026 a team's database ran at about 45% CPU for a 191 MB ledger. One write of its dashboards
read `rows` whole 1,182 times and `transitions` 261 times, once for each day, week and family of numbers it wrote, and
took 11 minutes of a 15-minute cadence.

Each store counts every read of a whole table, and of every mark (core.ledger `counted`). These tests hold a pass of
the watch and a write of the dashboards to a fixed budget of them, whatever the ledger holds and however many days
are written.
"""
from __future__ import annotations

from datetime import timedelta

from mandately.cli import dashboards
from mandately.core import reads, watch
from mandately.core import roles as core_roles
from mandately.core import schedule as core_schedule
from test_passes import NOW, OpenBoard
from test_reads import GitSource, copy, grow, made, team_rules  # noqa: F401 - `made` is a fixture

PASS = {"meta": 1}                                  # a pass after the first: its marks, once (core.reads `Shared`)
FIRST = {"rows": 1, "transitions": 1, "meta": 1}    # the first pass, and a dashboards write: the ledger, once


def test_a_pass_of_the_watch_reads_no_table_whole_once_it_has_read_the_ledger(made, tmp_path, monkeypatch):
    monkeypatch.delenv("MANDATELY_CHECK_SHARED")    # the tests' own check reads the store whole after each pass
    path, folder, _ = made
    pol = team_rules(folder)
    for times in (1, 4):
        led = copy(path, tmp_path / f"l{times}.db")
        grow(led, times)
        shared = reads.Shared(led)
        watch.run_once(pol, shared, OpenBoard("multica"), GitSource("github", []), now=NOW)
        assert led.full_reads == FIRST, times
        for minute in (1, 2):
            led.full_reads.clear()
            watch.run_once(pol, shared, OpenBoard("multica"), GitSource("github", []),
                           now=NOW + timedelta(minutes=minute))
            assert led.full_reads == PASS, (times, minute)


def test_a_dashboards_write_reads_the_ledger_once_whatever_it_writes(made, tmp_path):
    path, folder, _ = made
    pol, rules = team_rules(folder), folder / ".mandately"
    for times, days in ((1, 7), (4, 35)):
        led = copy(path, tmp_path / f"l{times}.db")
        grow(led, times)
        dashboards.write_rows(pol, led, rules, NOW - timedelta(days=days), NOW, None, 24)
        assert led.full_reads == FIRST, (times, days)


def test_a_dashboards_write_says_what_each_read_of_the_store_said(made, tmp_path):
    """The numbers from the one read are the numbers each family read from the store before."""
    path, folder, _ = made
    pol, rules = team_rules(folder), folder / ".mandately"
    led = copy(path, tmp_path / "l.db")
    since = NOW - timedelta(days=14)
    jobs = core_schedule.jobs_watched(rules)
    before = (dashboards.store_rows(pol, led, since, NOW, None) + dashboards.schedule_rows(led, jobs, NOW),
              dashboards.health_rows(dashboards.health_data(pol, led, NOW, 24, jobs, core_roles.team_roles(rules))))
    assert led.full_reads["rows"] > 100                 # each day and family read the store whole
    assert dashboards.write_rows(pol, led, rules, since, NOW, None, 24) == before



def test_only_a_reader_that_changes_no_row_takes_the_rows_uncopied(made, tmp_path):
    """A pass's step may change the row it read and put it back, so it gets its own copy; a dashboards write changes
    none, and copying them was most of its time."""
    path, _, _ = made
    led = copy(path, tmp_path / "l.db")
    step, writer = reads.Shared(led).begin(), reads.Shared(led, copies=False).begin()
    rid = next(led.rows()).id
    assert step.get(rid) == step.get(rid) and step.get(rid) is not step.get(rid)
    assert writer.get(rid) is writer.get(rid) and next(writer.rows()) is next(writer.rows())


def test_open_only_reads_the_open_rows_alone_in_every_ledger_and_counts_no_whole_read(made, tmp_path):
    """STK-4742: a step that wants open work reads the open rows alone (`open_only`): the closed ones were most of the
    ledger, copied and parsed on every pass. The store, its snapshot and a pass's shared view answer alike, and the
    store's read is no read of the table whole."""
    path, _, _ = made
    led = copy(path, tmp_path / "l.db")
    kinds = {r.kind for r in led.rows() if r.closed is None} & {r.kind for r in led.rows() if r.closed is not None}
    assert kinds, "the made ledger holds a kind with open and closed rows"
    snap, shared = reads.read(led), reads.Shared(led).begin()
    for kind in sorted(kinds):
        want = [r.id for r in led.rows(kind) if r.closed is None]
        led.full_reads.clear()
        assert [r.id for r in led.rows(kind, open_only=True)] == want
        assert led.full_reads == {}
        assert [r.id for r in snap.rows(kind, open_only=True)] == want
        assert [r.id for r in shared.rows(kind, open_only=True)] == want


def test_a_row_the_pass_closes_leaves_its_next_open_read(made, tmp_path):
    """The shared view keeps each kind's open rows once a pass; a row a step closes and puts back is gone from the
    next read of them, as it is from the store's."""
    path, _, _ = made
    led = copy(path, tmp_path / "l.db")
    shared = reads.Shared(led).begin()
    row = next(r for r in shared.rows(open_only=True))
    assert row.id in {r.id for r in shared.rows(row.kind, open_only=True)}
    row.closed = NOW
    shared.put(row)
    assert row.id not in {r.id for r in shared.rows(row.kind, open_only=True)}
    assert row.id not in {r.id for r in led.rows(row.kind, open_only=True)}


def test_a_kept_screen_is_written_once_and_read_back_only_when_wanted(made, tmp_path):
    """The queue keeps a screen a request asked for again and reads no value (`need=False`): a current one is not
    parsed and a new one is written as JSON once."""
    path, _, _ = made
    led = copy(path, tmp_path / "l.db")
    keeper, calls = reads.Keeper(clock=lambda: NOW), []

    def compute(snap, now):
        calls.append(now)
        return {"n": len(calls), "at": now}

    assert keeper.refresh(led, "screen:t", "r1", compute, NOW, need=False)[0] is None
    kept = keeper.stored(led, "screen:t", value=False)
    assert "value" not in kept and keeper.fresh(led, kept, "r1")
    assert keeper.stored(led, "screen:t")["value"] == {"n": 1, "at": str(NOW)}
    assert keeper.refresh(led, "screen:t", "r1", compute, NOW)[0] == {"n": 1, "at": str(NOW)} and len(calls) == 1


def test_a_snapshot_reads_each_marks_prefix_once_until_it_writes_one(made, tmp_path):
    """STK-4742: a screen read a project's stage mark once for each of its issues, each a query of the store. A
    snapshot keeps each prefix's marks once, and a mark it writes is read again."""
    path, _, _ = made
    led = copy(path, tmp_path / "l.db")
    snap = reads.read(led)
    snap.live = led
    asked = []
    real = led.marks

    def counting(prefix):
        asked.append(prefix)
        return real(prefix)

    led.marks = counting
    first = snap.marks("stage:")
    assert snap.marks("stage:") == first and asked == ["stage:"]
    snap.set_mark("stage:x", "1")
    assert snap.marks("stage:")["stage:x"] == "1" and asked == ["stage:", "stage:"]
    snap.marks("stage:")["mine"] = "changed"                 # a copy: the reader's own
    assert "mine" not in snap.marks("stage:")
