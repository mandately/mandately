"""Where `mand` keeps its ledger (cli/local.py `open_ledger`, STK-2958): the SQLite file in the state folder by default,
the Postgres ledger at MANDATELY_LEDGER_URL when it is set, for every verb alike; the file copied in once, kept, and the
URL never printed with its password. CI has no Postgres, so a stand-in plays `adapters.postgres` here: a SQLite file
per URL, with the adapter's names. The copy itself on a real Postgres is integration/test_postgres_store.py's."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from mandately import cli
from mandately.adapters import postgres
from mandately.cli import local
from mandately.cli import watch as watch_cli
from mandately.core.ledger import SCHEMA_VERSION, SchemaMismatch, SQLiteLedger
from test_cli import fake_sources, merge_init, repo, sh, write_answers  # noqa: F401 - fixtures

URL = "postgresql://mandately:s3cretpass@postgres:5432/mandately?sslmode=disable"
SHOWN = "postgresql://mandately:[redacted:url-password]@postgres:5432/mandately?sslmode=disable"


class Stand:
    """The Postgres adapter's surface `cli.local` uses, over one SQLite file per URL; `opened` counts the ledgers
    opened and `closed` the ones closed, so a verb that leaves a connection open shows."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.opened, self.closed, self.copies, self.ledgers = folder, 0, 0, 0, []
        stand = self

        class Ledger(SQLiteLedger):
            def __init__(self, dsn: str) -> None:
                stand.opened += 1
                stand.ledgers.append(self)
                super().__init__(stand.path(dsn))

            def close(self) -> None:
                stand.closed += 1
                self.db.close()
        self.Ledger = Ledger

    def path(self, dsn: str) -> Path:
        return self.folder / f"pg-{abs(hash(dsn))}.db"

    def schema_of(self, dsn: str) -> str | None:
        if not self.path(dsn).is_file():
            return None
        return sqlite3.connect(self.path(dsn)).execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0]

    @staticmethod
    def empty(led) -> bool:
        return not led.db.execute("SELECT EXISTS (SELECT 1 FROM rows) OR EXISTS (SELECT 1 FROM transitions) "
                                  "OR EXISTS (SELECT 1 FROM erased)").fetchone()[0]

    @staticmethod
    def held(led) -> dict[str, int]:
        return {t: led.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("rows", "transitions",
                                                                                       "erased")}

    def copy_from_sqlite(self, src, dst) -> dict[str, int]:
        """As the adapter's: into an empty ledger only, every table value for value, and the counts back."""
        assert not any(self.held(dst).values())
        self.copies += 1
        dst.db.execute("DELETE FROM meta")
        counts = {}
        for t in ("rows", "transitions", "meta", "erased"):
            got = src.db.execute(f"SELECT * FROM {t}").fetchall()
            if got:
                dst.db.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(got[0]))})", got)
            counts[t] = len(got)
        dst.db.commit()
        return counts


@pytest.fixture
def stand(tmp_path, monkeypatch) -> Stand:
    s = Stand(tmp_path)
    monkeypatch.setattr(postgres, "PostgresLedger", s.Ledger)
    monkeypatch.setattr(postgres, "schema_of", s.schema_of)
    monkeypatch.setattr(postgres, "held", s.held)
    monkeypatch.setattr(postgres, "empty", s.empty)
    monkeypatch.setattr(postgres, "copy_from_sqlite", s.copy_from_sqlite)
    return s


@pytest.fixture
def team(repo, fake_sources, capsys):  # noqa: F811 - the fixtures imported above
    """A repository whose rules are merged on main, with its state folder; nothing printed so far."""
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    capsys.readouterr()
    return repo, local.state_dir(repo)


def run(capsys, repo: Path, *args: str) -> tuple[int, str, str]:
    rc = cli.main(["-C", str(repo), *args])
    out, err = capsys.readouterr()
    return rc, out, err


def counts(led) -> tuple[int, int]:
    try:
        return len(list(led.rows())), len(list(led.chain()))
    finally:
        led.db.close()


def file_ledger(state: Path) -> list:
    led = SQLiteLedger(state / "ledger.db")
    try:
        return list(led.chain())
    finally:
        led.db.close()


# --- the choice ---------------------------------------------------------------------------------------------------
def test_without_the_url_the_ledger_is_the_file_in_the_state_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert local.ledger_url() is None and not local.has_ledger(tmp_path)
    led = local.open_ledger(tmp_path)
    assert isinstance(led, SQLiteLedger) and (tmp_path / "ledger.db").is_file()
    assert local.has_ledger(tmp_path) and local.ledger_name(tmp_path) == str(tmp_path / "ledger.db")
    monkeypatch.setenv("MANDATELY_LEDGER_URL", "")          # set but empty, as compose leaves an unset key: the file
    assert local.ledger_url() is None


def test_with_the_url_the_ledger_is_postgres_and_no_file_is_made(tmp_path, monkeypatch, stand):
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    assert not local.has_ledger(tmp_path)                   # asked without creating one
    assert stand.opened == 0
    led = local.open_ledger(tmp_path)
    assert isinstance(led, stand.Ledger) and stand.path(URL).is_file() and not (tmp_path / "ledger.db").exists()
    assert local.has_ledger(tmp_path)


@pytest.mark.parametrize("url, shown", [
    (URL, SHOWN),
    ("host=postgres dbname=mandately user=mandately password=s3cretpass", None),
    ("postgresql://mandately@postgres/mandately", "postgresql://mandately@postgres/mandately"),
])
def test_the_url_is_named_without_its_password(tmp_path, monkeypatch, url, shown):
    monkeypatch.setenv("MANDATELY_LEDGER_URL", url)
    name = local.ledger_name(tmp_path)
    assert "s3cretpass" not in name and (shown is None or name == shown)


def test_a_database_that_does_not_answer_is_a_message_without_the_password(tmp_path, monkeypatch):
    class OperationalError(Exception):
        pass
    OperationalError.__module__ = "psycopg"

    def refuse(dsn):
        raise OperationalError(f'connection to "{dsn}" failed: password authentication failed')
    monkeypatch.setattr(postgres, "PostgresLedger", refuse)
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    with pytest.raises(local.CliError) as e:
        local.open_ledger(tmp_path)
    assert "Could not open the Postgres ledger" in str(e.value) and "s3cretpass" not in str(e.value)
    assert "MANDATELY_LEDGER_URL" in str(e.value)


def test_a_postgres_ledger_at_another_schema_is_a_message(tmp_path, monkeypatch):
    def older(dsn):
        raise SchemaMismatch("This Postgres ledger is at schema 2, and this Mandately reads schema 3.")
    monkeypatch.setattr(postgres, "PostgresLedger", older)
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    with pytest.raises(local.CliError, match="schema 2"):
        local.open_ledger(tmp_path)


def test_an_open_of_a_copied_ledger_reads_no_table(tmp_path, monkeypatch, stand):
    """`open_ledger` runs on every open. A stack keeps its old file after the copy, and the copied mark settles it in
    one key: no count and no look into a table (STK-4414: three whole-table counts on each open, about 84 a minute)."""
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    SQLiteLedger(tmp_path / "ledger.db").db.close()               # the old file, kept in the state folder
    pg = stand.Ledger(URL)
    pg.set_mark(local.COPIED, json.dumps({"from": str(tmp_path / "ledger.db")}))
    pg.close()

    def refuse(led):
        raise AssertionError("an open of a copied ledger read a table")
    monkeypatch.setattr(postgres, "held", refuse)
    monkeypatch.setattr(postgres, "empty", refuse)
    assert isinstance(local.open_ledger(tmp_path), stand.Ledger)


# --- the verbs ----------------------------------------------------------------------------------------------------
def test_watch_report_headline_health_and_ledger_all_use_the_postgres_ledger(team, monkeypatch, stand, capsys):
    repo, state = team
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    rc, out, err = run(capsys, repo, "ledger")
    assert rc == 1 and f"No ledger yet at {SHOWN}." in err
    rc, out, _ = run(capsys, repo, "watch", "--once", "--since", "2026-10-12")
    assert rc == 0 and "recorded 4 new" in out
    assert f"The ledger is {SHOWN}." in out and "s3cretpass" not in out
    assert not (state / "ledger.db").exists()               # nothing written to the file
    for verb in (["report", "--since", "2026-10-12", "--until", "2026-10-13"],
                 ["headline", "--since", "2026-10-12", "--until", "2026-10-13"], ["health"]):
        rc, out, err = run(capsys, repo, *verb)
        assert rc == 0, err
        assert f"from the ledger at {SHOWN}" in out and "s3cretpass" not in out
    rc, out, _ = run(capsys, repo, "report", "--since", "2026-10-12", "--until", "2026-10-13", "--json")
    assert json.loads(out)["measures"]["merged_changes"] == 1
    rows, transitions = counts(SQLiteLedger(stand.path(URL)))
    rc, out, _ = run(capsys, repo, "ledger")
    assert rc == 0 and out.startswith(f"The ledger is {SHOWN}. It holds {rows} rows and {transitions} transitions, the "
                                      "last recorded at ")
    assert stand.copies == 0


def test_without_the_url_mand_ledger_names_the_file(team, monkeypatch, capsys):
    repo, state = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert run(capsys, repo, "ledger")[0] == 1
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0
    rows, transitions = counts(SQLiteLedger(state / "ledger.db"))
    rc, out, _ = run(capsys, repo, "ledger")
    assert rc == 0 and f"The ledger is {state / 'ledger.db'}. It holds {rows} rows and {transitions} transitions" in out


def test_mand_ledger_watched_fails_once_the_watchs_passes_stop(team, monkeypatch, capsys):
    """The stack's healthcheck (STK-3202): `mand ledger --watched` exits 1 once the last pass, or the watch's start
    before its first, is older than three intervals and at least 15 minutes. The interval is the one the watch wrote
    from schedule.yml's watch job, else the default pack's (STK-3309)."""
    import os
    from datetime import datetime, timedelta, timezone
    from mandately.cli import up as up_cli
    repo, state = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0
    assert not (state / up_cli.WATCH_STARTED).exists()                 # one pass is no watch that keeps passing
    assert not (state / up_cli.WATCH_EVERY).exists()
    assert run(capsys, repo, "ledger", "--watched")[0] == 0
    led = SQLiteLedger(state / "ledger.db")
    old = datetime.now(timezone.utc) - timedelta(minutes=20)
    led.set_cursor("watch:board", old)
    led.set_cursor("watch:git", old)
    led.db.close()
    assert run(capsys, repo, "ledger")[0] == 0                         # without --watched, as before
    rc, out, err = run(capsys, repo, "ledger", "--watched")
    assert rc == 1 and out.startswith("The ledger is ") and "more than 15 minutes ago" in err
    (state / up_cli.WATCH_EVERY).write_text("600\n")                   # a watch every 10 minutes: three passes are 30
    assert run(capsys, repo, "ledger", "--watched")[0] == 0
    (state / up_cli.WATCH_EVERY).unlink()
    (state / up_cli.WATCH_STARTED).write_text("")                      # a watch that started just now
    assert run(capsys, repo, "ledger", "--watched")[0] == 0
    then = old.timestamp()
    os.utime(state / up_cli.WATCH_STARTED, (then, then))
    assert run(capsys, repo, "ledger", "--watched")[0] == 1

    clock = Clock(passes=1)
    clock.watch(monkeypatch)
    monkeypatch.setattr(watch_cli, "time", clock)                      # the stack's watch, stopped after one pass
    assert run(capsys, repo, "watch")[0] == 0
    assert (state / up_cli.WATCH_STARTED).stat().st_mtime > then + 600
    assert (state / up_cli.WATCH_EVERY).read_text() == "60\n"           # the default pack's watch: every minute
    assert run(capsys, repo, "ledger", "--watched")[0] == 0


class Clock:
    """The watch's clock and its wait for the next pass (cli/watch.py's `time`), with no real time passing: `took` is
    how long each pass takes, and the wait after the `passes`-th pass stops the watch."""

    def __init__(self, passes: int, took=lambda n: 0):
        self.t, self.passes, self.took, self.starts, self.slept = 0.0, passes, took, [], []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        if len(self.starts) >= self.passes or len(self.slept) > 20:    # never a test that waits for ever
            raise KeyboardInterrupt
        self.t += seconds

    def watch(self, monkeypatch) -> None:
        """Time each pass: its start, then `took` seconds; the wait between passes (core.push `Wake`) is this clock's,
        woken by nothing."""
        from mandately.core import push, watch
        real = watch.run_once
        monkeypatch.setattr(push.Wake, "wait", lambda wake, seconds: self.sleep(seconds) or False)

        def run_once(*a, **kw):
            self.starts.append(self.t)
            self.t += self.took(len(self.starts))
            return real(*a, **kw)
        monkeypatch.setattr(watch, "run_once", run_once)


def merge_schedule(repo: Path, every: str, job: str = "watch") -> None:
    """A schedule.yml whose `job` (the watch, or the dashboards) runs `every`, merged on origin's main, where the stack's
    loops read their rules."""
    sh(repo, "git", "checkout", "--quiet", "-B", "main", "origin/main")
    (repo / ".mandately" / "schedule.yml").write_text(f"jobs:\n  {job}:\n    every: {every}\n    run: mand {job} --once\n")
    sh(repo, "git", "add", ".mandately/schedule.yml")
    sh(repo, "git", "commit", "--quiet", "-m", f"{job} every {every}")
    sh(repo, "git", "push", "--quiet", "origin", "main")


def test_the_watch_passes_at_its_schedules_cadence_timed_from_each_passs_start(team, monkeypatch, capsys):
    """STK-3309: with schedule.yml's watch `every: minute` and a pass of 20 s, the next pass starts 60 s after the
    first's start, not 80 s; a cadence changed in the rules takes effect at the next pass; a pass longer than its
    cadence starts the next at once and says so once; the cadence is written where the healthcheck reads it."""
    from mandately.cli import up as up_cli
    repo, state = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    merge_schedule(repo, "minute")
    took = {1: 20, 2: 20, 3: 150, 4: 150, 5: 10}

    def pass_took(n):
        if n == 1:                                                      # merged during the first pass
            merge_schedule(repo, "2 minutes")
        return took[n]
    clock = Clock(passes=5, took=pass_took)
    clock.watch(monkeypatch)
    monkeypatch.setattr(watch_cli, "time", clock)
    rc, out, err = run(capsys, repo, "watch", "--since", "2026-10-12")
    assert rc == 0, err
    assert clock.starts == [0, 60, 180, 330, 480]       # 60 after 0, not 80; then 2 minutes; then at once, twice
    assert clock.slept == [40, 100, 110]                # no wait before the 4th and 5th; the wait after the 5th stops
    assert out.count("The watch passes every minute, as schedule.yml's watch job says.") == 1
    assert out.count("The watch passes every 2 minutes, as schedule.yml's watch job says.") == 1
    assert err.count("longer than the time between passes (every 2 minutes, schedule.yml), so the next starts at "
                     "once.") == 1                      # said once while passes run long, not on each
    assert "The pass took 150 seconds" in err
    assert (state / up_cli.WATCH_EVERY).read_text() == "120\n"
    assert up_cli.watch_every(state) == 120


def test_a_schedule_mistake_never_stops_the_watch_which_passes_at_the_default_cadence(team, monkeypatch, capsys):
    repo, state = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    merge_schedule(repo, "7 minutes")
    clock = Clock(passes=2, took=lambda n: 5)
    clock.watch(monkeypatch)
    monkeypatch.setattr(watch_cli, "time", clock)
    rc, out, err = run(capsys, repo, "watch", "--since", "2026-10-12")
    assert rc == 0 and clock.starts == [0, 60]
    assert err.count("Until it is fixed, the watch passes at the default pack's cadence, every minute. Run mand "
                     "schedule to see the mistake.") == 1
    assert "jobs.watch.every: `7 minutes` is not a cadence" in err


def test_the_dashboards_write_at_their_schedules_cadence_timed_from_each_writes_start(team, monkeypatch, stand, capsys):
    """STK-3366: with schedule.yml's dashboards job every 15 minutes and a write of 20 s, the next write starts 900 s
    after the first's start, not 920 s; a cadence changed in the rules takes effect at the next write; a write longer
    than its cadence starts the next at once and says so once; a failed write names the cadence it waits."""
    from mandately.cli import dashboards
    from mandately.cli import up as up_cli
    repo, state = team
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0
    took = {1: 20, 2: 20, 3: 2000, 4: 2000, 5: 10}
    clock = Clock(passes=5)

    def write_store(db, m, h, now, v):                                  # the write: its start, then how long it took
        clock.starts.append(clock.t)
        n = len(clock.starts)
        if n == 1:                                                      # merged during the first write
            merge_schedule(repo, "30 minutes", job="dashboards")
        clock.t += took[n]
        if n == 5:
            raise RuntimeError("the database went away")

    class Db:
        def close(self):
            pass
    monkeypatch.setattr(dashboards, "_connect", lambda: Db())
    monkeypatch.setattr(dashboards, "write_store", write_store)
    monkeypatch.setattr(dashboards, "time", clock)
    rc, out, err = run(capsys, repo, "dashboards")
    assert rc == 0, err
    assert clock.starts == [0, 900, 2700, 4700, 6700]   # 900 after 0, not 920; then 30 minutes; then at once, twice
    assert clock.slept == [880, 1780, 1790]             # no wait before the 4th and 5th; the wait after the 5th stops
    assert out.count("The dashboards write every 15 minutes, as schedule.yml's dashboards job says.") == 1
    assert out.count("The dashboards write every 30 minutes, as schedule.yml's dashboards job says.") == 1
    assert err.count("longer than the time between writes (every 30 minutes, schedule.yml), so the next starts at "
                     "once.") == 1                      # said once while writes run long, not on each
    assert "The write took 2000 seconds" in err
    assert ("The write failed (the database went away). Trying again at the next write (every 30 minutes)."
            in err)
    assert not (state / up_cli.WATCH_EVERY).exists()     # the watch's cadence file is the watch's alone


def test_the_watch_finishes_its_pass_on_sigterm_then_stops(team, monkeypatch, capsys):
    """compose's stop or recreate sends SIGTERM: the pass in hand ends, nothing waits for the next (STK-3350); while
    it waits, the wait ends at once (core.push `Wake`, which a SIGTERM pokes)."""
    import os
    import signal
    import threading
    import time

    from mandately.core import push, watch
    repo, _ = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    real, passes = watch.run_once, []

    def a_pass(*a, **kw):
        os.kill(os.getpid(), signal.SIGTERM)                # mid-pass
        res = real(*a, **kw)
        passes.append(res)
        return res
    sleep = watch_cli.time.sleep

    def no_wait(seconds):                                   # the watch's wait for its next pass, and only it
        if seconds >= 30:                                   # the default cadence, a minute, less the pass's time
            pytest.fail("waited for a next pass")
        sleep(seconds)
    monkeypatch.setattr(watch, "run_once", a_pass)
    monkeypatch.setattr(watch_cli.time, "sleep", no_wait)
    before = signal.getsignal(signal.SIGTERM)
    assert cli.main(["-C", str(repo), "watch", "--since", "2026-10-12"]) == 0
    out = capsys.readouterr().out
    assert len(passes) == 1 and " read " in out and "Stopped between passes" in out
    assert signal.getsignal(signal.SIGTERM) == before

    monkeypatch.setattr(watch, "run_once", real)            # SIGTERM while it waits: it stops at once
    monkeypatch.setattr(watch_cli.time, "sleep", sleep)
    real_wait, waited = push.Wake.wait, []

    def waiting(wake, seconds):
        assert seconds >= 30                                # the wait for the next pass
        threading.Timer(0.2, os.kill, (os.getpid(), signal.SIGTERM)).start()
        began = time.monotonic()
        woken = real_wait(wake, seconds)
        waited.append(time.monotonic() - began)
        return woken
    monkeypatch.setattr(push.Wake, "wait", waiting)
    assert cli.main(["-C", str(repo), "watch"]) == 0
    assert "Stopped between passes" in capsys.readouterr().out and len(waited) == 1 and waited[0] < 5


@pytest.fixture(scope="class")
def frozen():
    """What the watch's sweep froze, checked once the test's own fixtures are torn down: a test cannot see its teardown,
    and a class-scoped fixture's teardown runs after them, in the class's last test's teardown."""
    seen = []
    yield seen
    import gc
    assert seen and seen[0] > 0 and gc.get_freeze_count() == 0


class TestAWatchPastAPassLeavesNothingFrozen:
    """A watch run in-process past one pass sweeps and freezes (core/reads.py `settle`, STK-4896); conftest's
    `collector_thawed` unfreezes after the test, so the worker's later tests collect as usual."""

    def test_the_test_process_collects_as_usual_once_the_watch_test_ends(self, frozen, team, monkeypatch, capsys):
        import gc
        import os
        import signal

        from mandately.core import watch
        repo, _ = team
        monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
        real = watch.run_once

        def a_pass(*a, **kw):
            os.kill(os.getpid(), signal.SIGTERM)            # mid-pass: the pass ends, the sweep runs, the wait stops
            return real(*a, **kw)
        monkeypatch.setattr(watch, "run_once", a_pass)
        assert cli.main(["-C", str(repo), "watch", "--since", "2026-10-12"]) == 0
        assert "Stopped between passes" in capsys.readouterr().out
        frozen.append(gc.get_freeze_count())                # the sweep ran and set the watch's objects aside


# --- moving a ledger ----------------------------------------------------------------------------------------------
def test_the_first_watch_copies_the_file_into_an_empty_postgres_ledger_once_and_keeps_it(team, monkeypatch, stand,
                                                                                         capsys):
    repo, state = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0     # a SQLite ledger, as today
    before = file_ledger(state)

    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    rc, out, err = run(capsys, repo, "report", "--since", "2026-10-12")          # a reader never copies
    assert rc == 1 and f"The ledger is still the file {state / 'ledger.db'}" in err
    assert "mand watch or mand upgrade --apply" in err and stand.copies == 0

    rc, out, _ = run(capsys, repo, "watch", "--once")
    assert rc == 0 and stand.copies == 1
    rows, transitions = counts(SQLiteLedger(state / "ledger.db"))
    assert (f"Copied the ledger in {state / 'ledger.db'} into the Postgres ledger at {SHOWN}: {rows} rows, "
            f"{transitions} transitions, ") in out and "0 erased entries. The file stays as it was" in out
    assert "recorded 0 new" in out                          # the copy carried the cursors: the watch goes on
    pg = SQLiteLedger(stand.path(URL))
    assert list(pg.chain()) == before                       # every seq, field and hash
    mark = json.loads(pg.marks(local.COPIED)[local.COPIED])
    assert mark["from"] == str(state / "ledger.db") and mark["transitions"] == transitions
    assert file_ledger(state) == before                     # the file is kept, as it was

    rc, out, _ = run(capsys, repo, "watch", "--once")
    assert rc == 0 and stand.copies == 1 and "Copied" not in out
    rc, out, _ = run(capsys, repo, "report", "--since", "2026-10-12", "--until", "2026-10-13", "--json")
    assert rc == 0 and json.loads(out)["measures"]["merged_changes"] == 1


def test_an_empty_file_is_copied_once_too(tmp_path, monkeypatch, stand):
    """The mark, not the counts, says a copy happened: an empty file is not copied again on every start."""
    SQLiteLedger(local.new_ledger_file(tmp_path / "ledger.db")).db.close()
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    said = []
    local.open_ledger(tmp_path, copy=said.append).close()
    local.open_ledger(tmp_path, copy=said.append).close()
    assert stand.copies == 1 and len(said) == 1 and "0 rows, 0 transitions" in said[0]
    local.open_ledger(tmp_path).close()                     # a reader opens it too, once it is copied


def test_a_postgres_ledger_that_holds_entries_is_never_copied_over(tmp_path, monkeypatch, stand):
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    from datetime import datetime, timezone

    from mandately.core.ledger import Row
    at = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)
    local.open_ledger(tmp_path).put(Row(id="board:WX-1", kind="request", state="doing", opened=at, updated=at))
    SQLiteLedger(local.new_ledger_file(tmp_path / "ledger.db")).db.close()
    local.open_ledger(tmp_path, copy=pytest.fail).close()
    assert stand.copies == 0


def test_a_failed_copy_is_a_message_and_closes_the_ledger(tmp_path, monkeypatch, stand):
    SQLiteLedger(local.new_ledger_file(tmp_path / "ledger.db")).db.close()
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)

    def differs(src, dst):
        raise RuntimeError("The copy of rows differs from the SQLite ledger, so it was undone.")
    monkeypatch.setattr(postgres, "copy_from_sqlite", differs)
    with pytest.raises(local.CliError, match="stopped: The copy of rows differs"):
        local.open_ledger(tmp_path, copy=print)
    assert stand.opened == stand.closed == 1


def test_dashboards_close_the_ledger_after_each_write(team, monkeypatch, stand, capsys):
    from mandately.cli import dashboards
    repo, state = team
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0
    written = []

    class Db:
        def close(self):
            written.append("closed")
    monkeypatch.setenv("MANDATELY_DATABASE_URL", "postgresql://dashboards")     # named; _connect is the fake
    monkeypatch.setattr(dashboards, "_connect", lambda: Db())
    monkeypatch.setattr(dashboards, "write_store", lambda db, m, h, now, v: written.append(len(m)))
    opened = stand.opened
    assert run(capsys, repo, "dashboards", "--once")[0] == 0
    assert written and stand.opened == opened + 1
    with pytest.raises(sqlite3.ProgrammingError):           # closed after the pass: no connection held between
        stand.ledgers[-1].db.execute("SELECT 1")
    pg = SQLiteLedger(stand.path(URL))
    assert pg.get("board:WX-1") is not None


def test_each_dashboards_pass_draws_the_teams_merged_pages_into_the_volume(team, monkeypatch, stand, capsys, tmp_path):
    """STK-3042 B54: the stack's dashboards service writes the team's pages from main (cli/grafana.py) for Grafana."""
    from mandately.cli import dashboards, grafana
    repo, state = team
    sh(repo, "git", "checkout", "--quiet", "-B", "pages", "origin/main")
    page = repo / ".mandately" / "grafana" / "dashboards" / "Team" / "summary.json"
    page.parent.mkdir(parents=True)
    page.write_text(json.dumps({"uid": "team-summary", "title": "Summary"}))
    sh(repo, "git", "add", ".mandately/grafana")
    sh(repo, "git", "commit", "--quiet", "-m", "a page")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    monkeypatch.setenv(grafana.TEAM_ENV, str(tmp_path / "team-grafana"))
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0

    class Db:
        def close(self):
            pass
    monkeypatch.setenv("MANDATELY_DATABASE_URL", "postgresql://dashboards")     # named; _connect is the fake
    monkeypatch.setattr(dashboards, "_connect", lambda: Db())
    monkeypatch.setattr(dashboards, "write_store", lambda db, m, h, now, v: None)
    rc, out, _ = run(capsys, repo, "dashboards", "--once")
    assert rc == 0 and "Grafana draws 1 of your pages from main: 1 written, 0 taken away." in out
    drawn = tmp_path / "team-grafana" / "dashboards" / "Team" / "summary.json"
    assert json.loads(drawn.read_text())["uid"] == "team-summary"


def test_mand_upgrade_shows_then_makes_the_copy(team, monkeypatch, stand, capsys):
    repo, state = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    rc, out, _ = run(capsys, repo, "upgrade")
    assert rc == 0 and stand.copies == 0 and not stand.path(URL).exists()
    assert (f"Ledger: the file {state / 'ledger.db'} (schema {SCHEMA_VERSION}) is not in Postgres yet. Applying "
            f"copies it into the Postgres ledger at {SHOWN} and keeps the file.") in out
    assert "back up your state folder and the database, stop mand watch, then run mand upgrade --apply." in out
    rc, out, _ = run(capsys, repo, "upgrade", "--apply")
    assert rc == 0 and stand.copies == 1 and "Copied the ledger in" in out
    rc, out, _ = run(capsys, repo, "upgrade")
    assert rc == 0 and f"Ledger: the Postgres ledger at {SHOWN}, schema {SCHEMA_VERSION}. Nothing to migrate." in out
    assert "mand upgrade --apply" not in out


def test_mand_upgrade_with_the_url_and_no_ledger_anywhere(tmp_path, monkeypatch, stand, capsys):
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    work = tmp_path / "work"
    work.mkdir()
    rc = cli.main(["-C", str(work), "upgrade", "--state", str(tmp_path / "state")])
    assert rc == 0 and f"Ledger: none yet in the Postgres database at {SHOWN}. Nothing to migrate." in \
        capsys.readouterr().out
    assert not stand.path(URL).exists()


def test_mand_upgrade_changes_a_postgres_ledger_named_only_by_the_tokens_file_on_postgres_alone(tmp_path, monkeypatch,
                                                                                               stand, capsys):
    """STK-3335: the tokens file names the ledger every mand on the machine reads, the stack's among them. A run meant
    for another ledger once migrated that one: an upgrade into it is said on purpose, with --postgres."""
    tokens = tmp_path / "env"
    tokens.write_text(f"MANDATELY_LEDGER_URL={URL}\n")
    monkeypatch.setenv("MANDATELY_ENV_FILE", str(tokens))
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)         # so the address the file gives is taken back after
    monkeypatch.delenv("MANDATELY_LEDGER_URL")
    monkeypatch.setattr(postgres, "schema_of", lambda dsn: "3")
    moved = []
    monkeypatch.setattr(postgres, "upgrade", lambda dsn: moved.append(dsn) or [4])
    work = tmp_path / "work"
    work.mkdir()
    args = ["-C", str(work), "upgrade", "--state", str(tmp_path / "state")]
    assert cli.main(args) == 0 and "then run mand upgrade --apply --postgres." in capsys.readouterr().out
    assert cli.main([*args, "--apply"]) == 1 and not moved
    assert (f"The Postgres ledger's address came from {tokens}, not from this shell, so it is the ledger every mand on "
            "this machine reads. To migrate it or copy into it, run mand upgrade --apply --postgres. Nothing was "
            "changed.") in capsys.readouterr().err
    assert cli.main([*args, "--apply", "--postgres"]) == 0 and moved == [URL]


def test_mand_upgrade_migrates_an_older_postgres_ledger_with_apply_only(tmp_path, monkeypatch, stand, capsys):
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    monkeypatch.setattr(postgres, "schema_of", lambda dsn: "3")
    moved = []
    steps = list(range(4, int(SCHEMA_VERSION) + 1))                  # each real step from the pre-release's schema
    monkeypatch.setattr(postgres, "upgrade", lambda dsn: moved.append(dsn) or steps)
    work = tmp_path / "work"
    work.mkdir()
    args = ["-C", str(work), "upgrade", "--state", str(tmp_path / "state")]
    assert cli.main(args) == 0 and not moved
    assert (f"Ledger: the Postgres ledger at {SHOWN}, schema 3. Applying migrates it to schema {SCHEMA_VERSION}, in "
            f"{len(steps)} steps.") in capsys.readouterr().out
    assert cli.main([*args, "--apply"]) == 0 and moved == [URL]
    out = capsys.readouterr().out
    assert f"migrated the Postgres ledger at {SHOWN} from schema 3 to schema {SCHEMA_VERSION}." in out
    assert "with data read from their event ids. The chain still holds." in out      # read back after the step
    assert "Nothing to migrate" not in out and "Applying migrates" not in out


def test_mand_upgrade_refuses_a_newer_postgres_ledger(tmp_path, monkeypatch, stand, capsys):
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    monkeypatch.setattr(postgres, "schema_of", lambda dsn: "99")
    work = tmp_path / "work"
    work.mkdir()
    assert cli.main(["-C", str(work), "upgrade", "--state", str(tmp_path / "state"), "--apply"]) == 1
    assert "newer than this Mandately" in capsys.readouterr().err


def test_the_mcp_inbox_reads_the_postgres_ledger_and_explains_a_missing_one(tmp_path, monkeypatch, stand):
    from mandately.cli import mcp
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    led, why = mcp.watch_ledger(tmp_path)
    assert led is None and why == f"there is none in the Postgres database at {SHOWN}"
    local.open_ledger(tmp_path).close()
    led, why = mcp.watch_ledger(tmp_path)
    assert why is None and isinstance(led, stand.Ledger)
    SQLiteLedger(local.new_ledger_file(tmp_path / "ledger.db")).db.close()
    stand.path(URL).unlink()
    led, why = mcp.watch_ledger(tmp_path)
    assert led is None and why == f"it is still the file {tmp_path / 'ledger.db'}, which mand watch copies into the " \
                                  f"Postgres database at {SHOWN}"
    assert stand.copies == 0 and not stand.path(URL).exists()         # read only: no empty ledger made


def test_no_verb_builds_the_ledger_path_itself():
    """Every verb opens or looks for the ledger through cli/local.py, so the URL reaches them all (STK-2958)."""
    src = Path(cli.__file__).parent
    builders = [f"{p.name}:{i}" for p in sorted(src.glob("*.py")) if p.name != "local.py"
                for i, line in enumerate(p.read_text().splitlines(), 1)
                if '"ledger.db"' in line]
    assert builders == []


def test_the_watch_opens_the_postgres_ledger_again_after_its_server_went_away(team, monkeypatch, stand, capsys):
    """psycopg marks a connection closed when the server ends it: the next pass opens the ledger again, instead of
    failing on the dead connection until someone restarts the watch."""
    repo, _ = team
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)

    class Gone:                         # the first connection, as psycopg leaves it after a server restart
        closed = True

        def __init__(self, db):
            self._db = db

        def __getattr__(self, name):
            return getattr(self._db, name)
    real = stand.Ledger.__init__

    def init(self, dsn):
        real(self, dsn)
        if len(stand.ledgers) == 1:
            self.db = Gone(self.db)
    monkeypatch.setattr(stand.Ledger, "__init__", init)
    rc, out, _ = run(capsys, repo, "watch", "--once", "--since", "2026-10-12")
    assert rc == 0 and stand.opened == 2 and "recorded 4 new" in out


# --- backup and restore -------------------------------------------------------------------------------------------
def state_backup():
    import importlib.util
    spec = importlib.util.spec_from_file_location("state_backup", Path(__file__).parents[1] / "deploy" /
                                                  "state_backup.py")
    sb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sb)
    return sb


def test_the_backup_checks_the_postgres_ledger_where_it_lives(team, monkeypatch, stand, capsys):
    """deploy/state_backup.py: the backup's figures for the Postgres ledger (what lib.sh LEDGER_SQL counts in the
    dump's snapshot) with the chain's check, and the restore's check against them."""
    sb = state_backup()
    repo, _ = team
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    assert sb.describe_postgres(URL) is None and sb.ledger_check({"ledger": None}) == []
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0
    now = sb.describe_postgres(URL)
    pg = SQLiteLedger(stand.path(URL))
    last = list(pg.chain())[-1]
    meta = pg.db.execute("SELECT count(*) FROM meta").fetchone()[0]       # the cursors, and the marks a pass keeps
    assert meta >= 3
    assert now == {"tables": {"erased": 0, "meta": meta, "rows": len(list(pg.rows())), "transitions": last[0]},
                   "schema_version": SCHEMA_VERSION, "last_seq": last[0], "last_hash": last[1].hash, "chain": []}
    counted = {k: v for k, v in now.items() if k != "chain"}          # LEDGER_SQL's line: no chain
    manifest = {"ledger": sb.ledger_describe(json.dumps(counted))}
    assert manifest["ledger"] == now and sb.ledger_describe("") is None
    assert sb.ledger_check(manifest) == []
    pg.db.execute("UPDATE transitions SET reason = 'edited' WHERE seq = 1")
    pg.db.execute("DELETE FROM rows WHERE id = (SELECT id FROM rows LIMIT 1)")
    pg.db.commit()
    n = counted["tables"]["rows"]
    assert sb.ledger_check(manifest) == [
        f"the Postgres ledger: table rows has {n - 1} rows, the backup had {n}",
        "the Postgres ledger: the chain breaks at seq 1: the entry, or the one before it, changed after it was recorded"]
    stand.path(URL).unlink()
    assert sb.ledger_check(manifest) == ["the Postgres ledger is missing from the mandately database"]
    monkeypatch.delenv("MANDATELY_LEDGER_URL")
    with pytest.raises(SystemExit, match="MANDATELY_LEDGER_URL is not set"):
        sb.ledger_check(manifest)


def test_the_schedule_copies_the_file_as_the_watch_it_runs_would_and_a_listing_does_not(team, monkeypatch, stand,
                                                                                        capsys):
    from mandately.cli import schedule as schedule_cli
    repo, state = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert run(capsys, repo, "watch", "--once", "--since", "2026-10-12")[0] == 0
    monkeypatch.setenv("MANDATELY_LEDGER_URL", URL)
    monkeypatch.setattr(schedule_cli, "job_runner", lambda root: lambda argv: 0)
    rc, _, err = run(capsys, repo, "schedule", "--list")
    assert rc == 1 and "still the file" in err and stand.copies == 0
    rc, out, _ = run(capsys, repo, "schedule", "--once")
    assert rc == 0 and stand.copies == 1 and "Copied the ledger in" in out


def test_the_postgres_ledger_reads_its_schema_on_the_connection_it_holds(monkeypatch):
    """Opening a Postgres ledger reads its schema on the connection it already holds, and opens no other from it: the
    module's own `schema_of(dsn)` once shadowed the shared `schema_of(db)`, so every open on a host failed with
    "'Connection' object has no attribute 'encode'" while the Postgres tests skip in CI (2026-12-11)."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    db.execute("INSERT INTO meta VALUES ('schema', ?)", (SCHEMA_VERSION,))
    monkeypatch.setattr(postgres, "_connect", lambda dsn: pytest.fail(f"opened a connection from {type(dsn).__name__}"))
    led = object.__new__(postgres.PostgresLedger)
    led.db = db
    assert led._version() == SCHEMA_VERSION
