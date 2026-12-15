"""The scheduler (STK-2679): one contract (adapters/base.py `Scheduler`) and its conformance check, which the default
queue (core/queue.py) and Hatchet (adapters/hatchet.py, against a stand-in for hatchet_sdk) both pass; the due time each
job last fell at; the queue running the default pack's jobs once per due time with its last runs on the ledger; Hatchet's
workflows; and `mand schedule` on one machine, with nothing else installed. Hatchet live is in integration/."""
from __future__ import annotations

import importlib
import os
import subprocess
import sys
import threading
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from mandately import cli
from mandately.adapters.base import Scheduler
from mandately.adapters.conformance import check_scheduler
from mandately.adapters.hatchet import HatchetScheduler
from mandately.cli import common
from mandately.cli import local
from mandately.cli import schedule as schedule_cli
from mandately.core import queue, schedule
from mandately.core.ledger import SQLiteLedger
from mandately.core import lines as core_lines
from test_cli import fake_sources, merge_init, repo, sh, write_answers  # noqa: F401 - fixtures

SRC = Path(__file__).resolve().parents[1] / "src"
UTC = timezone.utc
T = datetime(2026, 11, 16, 9, 0, tzinfo=UTC)          # a Monday
DEFAULT = schedule.load("/no/such/folder")             # the default pack's schedule


def at(job: str, every: str, **kw) -> schedule.Job:
    return schedule.Job(name=job, every=every, run="mand watch --once", **kw)


# --- the contract --------------------------------------------------------------------------------------------------
class FakeWorkflow:
    def __init__(self, cfg: dict) -> None:
        self.cfg, self.tasks = cfg, {}

    def task(self, **kw):
        def register(fn):
            self.tasks[kw["name"]] = (fn, kw)
            return fn
        return register


class FakeHatchet:
    """hatchet_sdk.Hatchet as far as the scheduler uses it: workflows on a cron with tasks, and a worker."""

    def __init__(self) -> None:
        self.workflows, self.started = [], []

    def workflow(self, **kw) -> FakeWorkflow:
        self.workflows.append(FakeWorkflow(kw))
        return self.workflows[-1]

    def worker(self, name: str, workflows=None):
        hatchet = self
        return types.SimpleNamespace(start=lambda: hatchet.started.append((name, list(workflows or []))))


SDK = types.SimpleNamespace(Hatchet=FakeHatchet, ConcurrencyExpression=lambda **kw: kw,
                            ConcurrencyLimitStrategy=types.SimpleNamespace(CANCEL_NEWEST="CANCEL_NEWEST"))


def test_the_default_queue_conforms():
    s = queue.Queue(SQLiteLedger(), lambda argv: 0)
    assert isinstance(s, Scheduler)
    assert check_scheduler(lambda ledger, run: queue.Queue(ledger, run)) == []


def test_hatchet_conforms_against_a_stand_in_client():
    assert check_scheduler(lambda ledger, run: HatchetScheduler(ledger, run, sdk=SDK)) == []


def test_the_check_names_a_scheduler_that_runs_a_job_twice_for_one_due_time():
    class Twice(queue.Queue):
        def fire(self, job, due):
            if job not in self.jobs:
                raise ValueError(job)
            code = self.run(self.jobs[job].run.split())
            self.ledger.set_mark(f"schedule:{job}", queue.Run(job, due, due, due, code).mark())
            return "done" if code == 0 else "failed"
    problems = check_scheduler(lambda ledger, run: Twice(ledger, run))
    assert any("ran a command it must skip" in p for p in problems)


def test_hatchet_is_imported_only_when_a_scheduler_is_made(monkeypatch):
    monkeypatch.setitem(sys.modules, "hatchet_sdk", None)       # as if it were not installed
    importlib.reload(importlib.import_module("mandately.adapters.hatchet"))
    with pytest.raises(ModuleNotFoundError):
        HatchetScheduler(SQLiteLedger(), lambda argv: 0)


# --- when a job falls due ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("job, now, due", [
    (at("w", "10 seconds"), T + timedelta(seconds=25), T + timedelta(seconds=20)),
    (at("w", "30 seconds"), T + timedelta(minutes=1, seconds=29), T + timedelta(minutes=1)),
    (at("w", "minute"), T + timedelta(seconds=59), T),
    (at("w", "10 minutes"), T + timedelta(minutes=19), T + timedelta(minutes=10)),
    (at("w", "hour"), T + timedelta(minutes=59), T),
    (at("w", "2 hours"), T + timedelta(hours=1, minutes=5), T + timedelta(hours=1)),      # 10:00, an even hour
    (at("w", "2 hours"), T + timedelta(hours=2, minutes=5), T + timedelta(hours=1)),
    (at("w", "day", at="09:00"), T - timedelta(minutes=1), T - timedelta(days=1)),
    (at("w", "day", at="09:00"), T, T),
    (at("w", "week", at="09:00", day="friday"), T, T - timedelta(days=3)),
    (at("w", "week", at="09:00", day="monday"), T - timedelta(minutes=1), T - timedelta(days=7)),
    (at("w", "month", at="04:00", day="1"), datetime(2026, 1, 1, 3, tzinfo=UTC), datetime(2025, 12, 1, 4, tzinfo=UTC)),
    (at("w", "month", at="04:00", day="1"), datetime(2026, 3, 1, 4, tzinfo=UTC), datetime(2026, 3, 1, 4, tzinfo=UTC)),
])
def test_a_job_falls_due_at_the_last_time_its_cadence_names(job, now, due):
    assert schedule.last_due(job, now, UTC) == due


def test_a_daily_time_stays_on_the_wall_clock_across_the_change_from_summer_time():
    ams = ZoneInfo("Europe/Amsterdam")                   # summer time ended at 03:00 on 25 October 2026
    job = at("d", "day", at="09:00")
    # 08:30 on 25 October, the day of the change: the last 09:00 was on the 24th, still summer time (UTC+2)
    assert schedule.last_due(job, datetime(2026, 10, 25, 7, 30, tzinfo=UTC), ams) == datetime(2026, 10, 24, 7, tzinfo=UTC)
    assert schedule.last_due(job, datetime(2026, 10, 25, 8, 30, tzinfo=UTC), ams) == datetime(2026, 10, 25, 8, tzinfo=UTC)


def test_the_due_times_are_the_times_cron_runs_the_job():
    def matches(field: str, value: int) -> bool:
        return field == "*" or (field.startswith("*/") and value % int(field[2:]) == 0) or field == str(value)
    for job in queue.runnable(DEFAULT):
        for minutes in range(0, 60 * 24 * 9, 37):
            due = schedule.last_due(job, T + timedelta(minutes=minutes), UTC)
            mi, hh, dom, _, dow = schedule.cron(job).split()
            assert matches(mi, due.minute) and matches(hh, due.hour) and matches(dom, due.day)
            assert matches(dow, (due.weekday() + 1) % 7), (job.name, due)


# --- the queue -----------------------------------------------------------------------------------------------------
def test_the_queue_runs_each_of_the_default_jobs_once_per_due_time_in_the_schedules_order():
    ran = []
    s = queue.Queue(SQLiteLedger(), lambda argv: ran.append(" ".join(argv)) or 0, clock=lambda: T, tz=UTC)
    assert s.start(DEFAULT) == ["watch", "baseline", "dashboards", "leaks", "isolation", "skills", "notices", "rerun", "signin",
                                "retention", "report", "departure", "defaults"]
    assert s.tick(T) == {"watch": "done", "baseline": "done", "dashboards": "done", "leaks": "done", "isolation": "done", "skills": "done",
                         "notices": "done", "rerun": "done", "signin": "done", "retention": "done",
                         "report": "done", "departure": "done", "defaults": "done"}  # each runs now
    assert ran == ["mand watch --once", "mand baseline --if-none", "mand dashboards --once", "mand leaks", "mand runner check", "mand skills push", "mand health --push",
                   "mand ready --rerun", "mand ready --signin", "mand retention --apply", "mand report",
                   "mand departure", "mand defaults --propose"]
    assert s.tick(T + timedelta(seconds=30)) == {}                                 # the same due times
    assert s.tick(T + timedelta(minutes=1)) == {"watch": "done", "rerun": "done"}
    assert s.tick(T + timedelta(minutes=10)) == {"watch": "done", "isolation": "done", "skills": "done",
                                                 "notices": "done", "rerun": "done"}
    # the machine is off from 09:10 to 11:00: each job runs once for the latest due time it missed
    assert s.tick(T + timedelta(hours=2)) == {"watch": "done", "baseline": "done", "dashboards": "done", "leaks": "done", "isolation": "done",
                                              "skills": "done", "notices": "done", "rerun": "done", "signin": "done"}
    assert len(ran) == 29 and s.runs()["isolation"].due == T + timedelta(hours=2)
    assert {r.state for r in s.runs().values()} == {"done"}


def test_the_queue_ticks_each_minute_or_at_the_shortest_cadence_in_seconds():
    """STK-4785: a job every 10 seconds runs every 10 seconds on the queue, which ticks at that cadence."""
    for jobs, step in (("jobs:\n  r:\n    every: minute\n    run: mand report\n", 60),
                       ("jobs:\n  r:\n    every: minute\n    run: mand report\n"
                        "  w:\n    every: 10 seconds\n    run: mand watch --once\n", 10)):
        now, ran, slept = [T + timedelta(seconds=3)], [], []

        def sleep(secs: float) -> None:
            slept.append(secs)
            now[0] += timedelta(seconds=secs)
            if len(slept) == 6:
                raise KeyboardInterrupt
        s = queue.Queue(SQLiteLedger(), lambda argv: ran.append(argv[1]) or 0, clock=lambda: now[0], tz=UTC,
                        sleep=sleep)
        s.start(schedule.parse(jobs))
        with pytest.raises(KeyboardInterrupt):
            s.serve()
        assert slept == [step - 3] + [step] * 5
        assert ran.count("watch") == (6 if step == 10 else 0) and ran.count("report") == (1 if step == 10 else 6)


def test_a_failed_job_is_on_the_ledger_and_the_queue_goes_on():
    def run(argv):
        if argv[1] == "runner":
            return 2
        if argv[1] == "report":
            raise FileNotFoundError("mand")
        return 0
    s = queue.Queue(SQLiteLedger(), run, clock=lambda: T, tz=UTC)
    s.start(DEFAULT)
    assert s.tick(T) == {"watch": "done", "baseline": "done", "dashboards": "done", "leaks": "done", "isolation": "failed", "skills": "done",
                         "notices": "done", "rerun": "done", "signin": "done", "retention": "done",
                         "report": "failed", "departure": "done", "defaults": "done"}
    runs = s.runs()
    assert (runs["isolation"].state, runs["isolation"].exit) == ("failed", 2)
    assert (runs["report"].state, runs["report"].exit) == ("failed", 127)
    assert s.tick(T) == {}                               # a failed run is not retried for its due time


def test_a_run_left_half_done_shows_as_unfinished_and_the_next_due_time_runs_again(tmp_path):
    path = tmp_path / "ledger.db"

    def killed(argv):
        raise KeyboardInterrupt                          # the process stops mid-run
    s = queue.Queue(SQLiteLedger(path), killed, clock=lambda: T, tz=UTC)
    s.start(DEFAULT)
    with pytest.raises(KeyboardInterrupt):
        s.tick(T)
    ran = []
    again = queue.Queue(SQLiteLedger(path), lambda argv: ran.append(argv) or 0, clock=lambda: T, tz=UTC)
    again.start(DEFAULT)
    assert again.runs()["watch"].state == "unfinished" and again.runs()["watch"].finished is None
    assert again.tick(T) == {"baseline": "done", "dashboards": "done", "leaks": "done", "isolation": "done", "skills": "done", "notices": "done",
                             "rerun": "done", "signin": "done", "retention": "done",
                             "report": "done", "departure": "done",
                             "defaults": "done"}                                  # watch's due time is taken
    assert again.tick(T + timedelta(minutes=1)) == {"watch": "done", "rerun": "done"}


def test_serve_ticks_at_the_start_of_each_minute():
    clock = [T + timedelta(seconds=20)]
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 3:
            raise KeyboardInterrupt
        clock[0] += timedelta(seconds=seconds)
    ran = []
    s = queue.Queue(SQLiteLedger(), lambda argv: ran.append(argv[1]) or 0, clock=lambda: clock[0], tz=UTC,
                    sleep=sleep)
    s.start(DEFAULT)
    with pytest.raises(KeyboardInterrupt):
        s.serve()
    assert slept == [40, 60, 60] and ran.count("watch") == 3


# --- Hatchet -------------------------------------------------------------------------------------------------------
def test_hatchet_gets_one_cron_workflow_per_runnable_job_with_one_run_at_a_time():
    s = HatchetScheduler(SQLiteLedger(), lambda argv: 0, sdk=SDK)
    assert s.start(DEFAULT) == ["watch", "baseline", "dashboards", "leaks", "isolation", "skills", "notices", "rerun", "signin",
                                "retention", "report", "departure", "defaults"]
    wfs = s.client.workflows
    assert [(w.cfg["name"], w.cfg["on_crons"]) for w in wfs] == [
        ("mandately-watch", ["* * * * *"]), ("mandately-baseline", ["0 * * * *"]),
        ("mandately-dashboards", ["*/15 * * * *"]),
        ("mandately-leaks", ["0 * * * *"]),
        ("mandately-isolation", ["*/10 * * * *"]),
        ("mandately-skills", ["*/10 * * * *"]), ("mandately-notices", ["*/5 * * * *"]),
        ("mandately-rerun", ["* * * * *"]), ("mandately-signin", ["0 * * * *"]),
        ("mandately-retention", ["0 3 * * *"]),
        ("mandately-report", ["0 9 * * 5"]), ("mandately-departure", ["30 18 * * *"]),
        ("mandately-defaults", ["0 6 1 * *"]),
        ("mandately_run_now", ["* * * * *"])]                 # the beat that takes a Run now (STK-4491)
    assert all(w.cfg["concurrency"] == {"expression": "'constant'", "max_runs": 1, "limit_strategy": "CANCEL_NEWEST"}
               for w in wfs)
    assert all(list(w.tasks) == [w.cfg["name"].removeprefix("mandately-")] for w in wfs)
    assert all(kw["execution_timeout"] >= timedelta(minutes=30) for w in wfs for _, kw in w.tasks.values())
    s.serve()
    assert s.client.started == [("mandately", wfs)]


def test_a_hatchet_task_runs_on_its_own_thread_for_its_cron_time_in_utc_and_once(tmp_path):
    path = tmp_path / "ledger.db"
    SQLiteLedger(path)
    ran = []
    s = HatchetScheduler(lambda: SQLiteLedger(path), lambda argv: ran.append(argv) or 0, sdk=SDK,
                         clock=lambda: T + timedelta(minutes=3, seconds=4))
    s.start(DEFAULT)
    task = {w.cfg["name"]: w.tasks for w in s.client.workflows}["mandately-isolation"]["isolation"][0]
    got = []
    for _ in range(2):                                  # Hatchet starts it twice for one cron time
        t = threading.Thread(target=lambda: got.append(task(None, None)))
        t.start()
        t.join()
    assert got == [{"outcome": "done"}, {"outcome": "skipped"}] and ran == [["mand", "runner", "check"]]
    assert s.runs()["isolation"].due == T


# --- mand schedule -------------------------------------------------------------------------------------------------
@pytest.fixture
def merged(repo, fake_sources):  # noqa: F811 - the fixtures from test_cli
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    return repo


def test_mand_schedule_runs_the_default_jobs_on_one_machine(merged, monkeypatch, capsys):
    ran = []
    real = queue.Queue                  # one fixed minute: two passes a minute boundary apart would both run the watch
    monkeypatch.setattr(queue, "Queue", lambda *a, **k: real(*a, **{**k, "clock": lambda: T}))
    monkeypatch.setattr(schedule_cli, "job_runner", lambda root: lambda argv: ran.append(" ".join(argv)) or 0)
    assert cli.main(["-C", str(merged), "schedule", "--once"]) == 0
    assert ran == ["mand watch --once", "mand baseline --if-none", "mand dashboards --once", "mand leaks", "mand runner check", "mand skills push", "mand health --push",
                   "mand ready --rerun", "mand ready --signin", "mand retention --apply", "mand report",
                   "mand departure", "mand defaults --propose"]
    out = capsys.readouterr().out
    assert "watch, due" in out and "report, due" in out and out.count(": done.") == 13
    assert cli.main(["-C", str(merged), "schedule", "--once"]) == 0
    assert len(ran) == 13                                # the same minute: nothing is due again
    assert cli.main(["-C", str(merged), "schedule", "--list"]) == 0
    listed = capsys.readouterr().out
    assert "watch" in listed and "`mand watch --once`. Last run: done" in listed
    assert "digest" in listed and "done by the notices job's pass" in listed
    assert "done by the watch job's pass" in listed


def test_a_failed_job_makes_the_pass_exit_non_zero(merged, monkeypatch):
    monkeypatch.setattr(schedule_cli, "job_runner", lambda root: lambda argv: 1 if argv[1] == "report" else 0)
    assert cli.main(["-C", str(merged), "schedule", "--once"]) == 1


def test_a_teams_own_schedule_on_main_reaches_the_machine_and_its_jobs_run_as_processes(merged, monkeypatch, capsys):
    sh(merged, "git", "checkout", "--quiet", "-B", "main", "origin/main")
    (merged / ".mandately" / "schedule.yml").write_text("jobs:\n  version:\n    every: hour\n    run: mand --version\n")
    sh(merged, "git", "add", ".mandately/schedule.yml")
    sh(merged, "git", "commit", "--quiet", "-m", "our schedule")
    sh(merged, "git", "push", "--quiet", "origin", "HEAD:main")
    assert "schedule.yml" in local.OPTIONAL_FILES
    monkeypatch.setenv("PYTHONPATH", str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    assert cli.main(["-C", str(merged), "schedule", "--once"]) == 0
    assert "version, due" in capsys.readouterr().out
    ledger, _ = common._ledger(cli.parser().parse_args(["-C", str(merged), "schedule"]), merged)
    assert queue.runs(ledger)["version"].state == "done"
    assert set(queue.runs(ledger)) == {"version"}


def test_a_command_of_the_teams_own_runs_in_the_checkout_with_the_jobs_environment(merged, monkeypatch, capsys):
    """STK-3063: a job's `run` that is not `mand` runs as written, in the rules' checkout, with this process's
    environment (the tokens of ~/.config/mandately/env among it), and the ledger keeps its exit."""
    sh(merged, "git", "checkout", "--quiet", "-B", "main", "origin/main")
    (merged / "scripts").mkdir()
    (merged / "scripts" / "ok.sh").write_text('pwd > ran.txt; printf %s "$JOB_TOKEN" >> ran.txt\n')
    (merged / "scripts" / "fail.sh").write_text("exit 3\n")
    (merged / ".mandately" / "schedule.yml").write_text(
        "jobs:\n  ok:\n    every: hour\n    run: sh scripts/ok.sh\n"
        "  broken:\n    every: hour\n    run: sh scripts/fail.sh\n"
        "  gone:\n    every: hour\n    run: scripts/no-such-script\n")
    sh(merged, "git", "add", ".mandately/schedule.yml", "scripts")
    sh(merged, "git", "commit", "--quiet", "-m", "our own jobs")
    sh(merged, "git", "push", "--quiet", "origin", "HEAD:main")
    monkeypatch.setenv("JOB_TOKEN", "from-the-env-file")
    assert cli.main(["-C", str(merged), "schedule", "--list"]) == 0
    listed = capsys.readouterr().out
    assert "`sh scripts/ok.sh`. Last run: not run yet." in listed
    assert cli.main(["-C", str(merged), "schedule", "--once"]) == 1             # a job failed
    out = capsys.readouterr().out
    assert "ok, due" in out and "broken, due" in out and out.count(": failed.") == 2
    assert (merged / "ran.txt").read_text().splitlines() == [str(merged.resolve()), "from-the-env-file"]
    ledger, _ = common._ledger(cli.parser().parse_args(["-C", str(merged), "schedule"]), merged)
    runs = queue.runs(ledger)
    assert (runs["ok"].state, runs["ok"].exit) == ("done", 0)
    assert (runs["broken"].state, runs["broken"].exit) == ("failed", 3)
    assert (runs["gone"].state, runs["gone"].exit) == ("failed", 127)         # a command that cannot start
    assert cli.main(["-C", str(merged), "schedule", "--list"]) == 0
    listed = capsys.readouterr().out
    assert "`sh scripts/ok.sh`. Last run: done" in listed and "exit 3" in listed


def test_the_runner_starts_mand_with_this_mandately_and_any_other_command_as_written(tmp_path, monkeypatch, capfd):
    """It returns the exit code and what the command printed last, which also goes on to its own output; a command of
    the team's own hears this Mandately as MANDATELY_MAND, and its job's name as MANDATELY_JOB (STK-3484)."""
    seen = []
    real = subprocess.Popen

    def popen(argv, **kw):
        seen.append((argv, kw["cwd"], kw["env"].get("MANDATELY_JOB"), kw["env"]["MANDATELY_MAND"]))
        code = "import sys; print('line 1', flush=True); print('nothing to check', file=sys.stderr); sys.exit(3)"
        return real([sys.executable, "-c", code if argv[0] == "python3" else "print('ok')"], **kw)
    monkeypatch.setattr(schedule_cli.subprocess, "Popen", popen)
    run = schedule_cli.job_runner(tmp_path)
    mand = f"{sys.executable} -m mandately.cli -C {tmp_path}"
    assert run(["mand", "report"]) == (0, "ok\n")
    assert run.for_job("facts")(["python3", "scripts/x.py", "--act"]) == (3, "line 1\nnothing to check\n")
    assert seen == [([sys.executable, "-m", "mandately.cli", "-C", str(tmp_path), "report"], tmp_path, None, mand),
                    (["python3", "scripts/x.py", "--act"], tmp_path, "facts", mand)]
    assert capfd.readouterr().out == "ok\nline 1\nnothing to check\n"


def test_a_private_key_longer_than_the_lines_the_runner_keeps_is_not_kept_in_part(tmp_path):
    """The runner keeps only the last lines a command printed, and the mark keeps only the last of those: a private key
    block longer than that would lose its BEGIN line, and with it what redact matches, leaving raw key lines in the
    schedule mark. The runner keeps none of the block's lines, only redact's mark for it, and holds nothing more for a
    block whose END never comes, so a command that then prints on and on still costs only the last lines."""
    body = [f"MIIEow{i:02d}AbCdEfGhIjKlMnOpQrStUvWxYz0123456789+/AbCdEfGhIjKlMnOp" for i in range(26)]
    pem = ["-----BEGIN RSA PRIVATE KEY-----", *body, "-----END RSA PRIVATE KEY-----", "done"]
    run = schedule_cli.job_runner(tmp_path)
    code, said = run([sys.executable, "-c", f"print({chr(10).join(pem)!r})"])
    assert code == 0
    kept = queue.tail(said)
    assert not any(b in said for b in body) and not any(b in kept for b in body)
    assert kept.endswith("[redacted:private-key]\ndone")
    code, said = run([sys.executable, "-c", f"print({chr(10).join(pem[:-2] + ['log line'] * 5000)!r})"])
    assert code == 0 and said == "[redacted:private-key]"


def test_one_queue_per_ledger(merged, capsys):
    args = cli.parser().parse_args(["-C", str(merged), "schedule"])
    _, state = common._ledger(args, merged)
    held = schedule_cli._lock(state)
    try:
        assert cli.main(["-C", str(merged), "schedule", "--once"]) == 1
        assert "Another mand schedule is running on this ledger" in capsys.readouterr().err
    finally:
        held.close()


def test_hatchet_without_its_extra_says_how_to_install_it(merged, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "hatchet_sdk", None)
    assert cli.main(["-C", str(merged), "schedule", "--with", "hatchet"]) == 1
    assert "pip install 'mandately[hatchet]'" in capsys.readouterr().err
    assert cli.main(["-C", str(merged), "schedule", "--with", "hatchet", "--once"]) == 2


def test_python_m_mandately_cli_runs_mand():
    r = subprocess.run([sys.executable, "-m", "mandately.cli", "--version"], capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": str(SRC)})
    assert r.returncode == 0 and r.stdout.startswith("mandately ")


# --- mand schedule install and remove (STK-2804) ------------------------------------------------------------------
@pytest.fixture
def system(monkeypatch, tmp_path):
    """systemctl, loginctl and tmux as far as install, remove and installed use them: each call recorded, the timers'
    state and a tmux session (its folder) kept."""
    calls, state = [], {"session": None, "command": "", "active": set(), "linger": "no", "enable_fails": False}
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USER", "wx")

    def run(argv):
        calls.append(argv)
        out, code = "", 0
        if argv[:2] == ["tmux", "list-sessions"]:
            if state["session"] is None:
                return subprocess.CompletedProcess(argv, 1, "", "no server running on /tmp/tmux-1000/default")
            out = f"mandately-old\t/srv/old\n{schedule_cli.SESSION}\t{state['session']}\t{state['command']}\n"
        elif argv[:2] == ["tmux", "new-session"]:
            state["session"], state["command"] = argv[argv.index("-c") + 1], argv[-1]
        elif argv[:2] == ["tmux", "kill-session"]:
            assert argv[3] == "=mandately"                  # by its exact name, never a prefix
            state["session"] = None
        elif argv[:3] == ["systemctl", "--user", "enable"]:
            if state["enable_fails"]:
                return subprocess.CompletedProcess(argv, 1, "", "Failed to enable unit")
            state["active"] |= set(argv[4:])
        elif argv[:3] == ["systemctl", "--user", "disable"]:
            state["active"] -= set(argv[4:])
        elif argv[:3] == ["systemctl", "--user", "is-active"]:
            said = ["active" if t in state["active"] else "inactive" for t in argv[3:]]
            out, code = "\n".join(said) + "\n", 0 if all(x == "active" for x in said) else 3
        elif argv[0] == "loginctl":
            out = state["linger"] + "\n"
        return subprocess.CompletedProcess(argv, code, out, "")
    monkeypatch.setattr(schedule_cli, "_run", run)
    monkeypatch.setattr(schedule_cli.shutil, "which", lambda name: f"/usr/bin/{name}")
    return calls, state, tmp_path / "config" / "systemd" / "user"


TIMERS = {f"mandately-{n}.timer" for n in ("watch", "baseline", "dashboards", "leaks", "isolation", "skills", "notices", "rerun",
                                           "signin", "retention", "report", "departure", "defaults")}


def test_install_writes_a_timer_per_runnable_job_for_this_checkout_and_remove_takes_them_out(merged, system, capsys):
    calls, state, units = system
    assert schedule_cli.installed(merged) == (None, "", "")
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0
    names = {f"mandately-{n}.{k}" for n in ("watch", "baseline", "dashboards", "leaks", "isolation", "skills", "notices", "rerun",
                                            "signin", "retention", "report", "departure", "defaults")
             for k in ("service", "timer")}
    assert {f.name for f in units.iterdir()} == names
    service = (units / "mandately-watch.service").read_text()
    assert f"WorkingDirectory={merged}\n" in service and "ExecStart=/usr/bin/mand watch --once\n" in service
    assert "EnvironmentFile=-" in service and service.rstrip().endswith("mand watch --once")
    assert ["systemctl", "--user", "daemon-reload"] in calls
    enable = next(c for c in calls if c[2:4] == ["enable", "--now"])
    assert sorted(enable[4:]) == sorted(TIMERS)
    out = capsys.readouterr().out
    assert (f"Installed 13 jobs as systemd timers in {units}: watch, baseline, dashboards, leaks, isolation, skills, notices, rerun, "
            "signin, retention, report, departure, defaults.") in out
    assert "there is no ~/.config/mandately/env" in out.lower() or "there is no /" in out.lower()
    assert "loginctl enable-linger $USER" in out
    assert schedule_cli.installed(merged) == ("systemd", "the timers stop when you sign out, and after a restart "
                                              "until you sign in", "Run loginctl enable-linger $USER.")
    state["linger"] = "yes"
    assert schedule_cli.installed(merged) == ("systemd", "", "")

    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0          # again: the same files, nothing else
    assert {f.name for f in units.iterdir()} == names
    other = merged.parent / "other"
    other.mkdir()
    sh(other, "git", "init", "--quiet")
    assert cli.main(["-C", str(other), "schedule", "remove"]) == 0
    assert f"The timers here run in {merged}" in capsys.readouterr().out
    assert {f.name for f in units.iterdir()} == names                       # another checkout's are left alone
    assert schedule_cli.installed(other)[1] == f"the systemd timers here run the schedule of another checkout, {merged}"

    assert cli.main(["-C", str(merged), "schedule", "remove"]) == 0
    assert list(units.iterdir()) == []
    disable = [c for c in calls if c[2:4] == ["disable", "--now"]][-1]
    assert sorted(disable[4:]) == sorted(TIMERS)
    assert "Stopped the schedule: removed 13 systemd timers." in capsys.readouterr().out
    assert schedule_cli.installed(merged) == (None, "", "")


def test_installed_reads_what_runs_not_the_files(merged, system, capsys):
    _, state, units = system
    state["linger"], state["enable_fails"] = "yes", True
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 1                # enable failed: files, no timers
    assert "systemd refused to start the timers (Failed to enable unit)" in capsys.readouterr().err
    how, problem, fix = schedule_cli.installed(merged)
    assert how == "systemd" and fix == "Run mand schedule install again."
    assert problem == ("the timers are installed, and baseline, dashboards, defaults, departure, isolation, leaks, notices, report, "
                       "rerun, retention, signin, skills, watch are not running")
    state["enable_fails"] = False
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0                # again mends it
    assert schedule_cli.installed(merged) == ("systemd", "", "")
    state["active"].discard("mandately-report.timer")                               # turned off by hand
    assert schedule_cli.installed(merged)[1] == "the timers are installed, and report is not running"


def test_installed_says_so_when_systemd_does_not_answer(merged, system, monkeypatch):
    _, state, _ = system
    state["linger"] = "yes"
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0
    real = schedule_cli._run
    monkeypatch.setattr(schedule_cli, "_run", lambda argv: subprocess.CompletedProcess(
        argv, 1, "", "Failed to connect to bus") if argv[2:3] == ["is-active"] else real(argv))
    how, problem, fix = schedule_cli.installed(merged)
    assert how == "systemd" and "systemd does not answer for this user" in problem and "list-timers" in fix


def test_install_refuses_units_another_checkout_made(merged, system, capsys):
    _, _, units = system
    units.mkdir(parents=True)
    (units / "mandately-watch.service").write_text("[Service]\nWorkingDirectory=%h/src/your-repo\n")
    (units / "mandately-watch.timer").write_text("[Timer]\n")
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 1
    home = os.environ["HOME"]
    assert (f"The schedule is installed for another checkout, {home}/src/your-repo. One machine runs one schedule: "
            "run mand schedule remove in that checkout first.") in capsys.readouterr().err
    assert {f.name for f in units.iterdir()} == {"mandately-watch.service", "mandately-watch.timer"}
    assert cli.main(["-C", str(merged), "schedule", "install", "--tmux"]) == 1      # nor tmux beside them
    assert "installed for another checkout" in capsys.readouterr().err


def test_without_systemd_install_starts_the_schedule_in_tmux(merged, system, monkeypatch, capsys):
    calls, state, units = system
    monkeypatch.setattr(schedule_cli, "has_systemd", lambda: False)
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0
    new = next(c for c in calls if c[:2] == ["tmux", "new-session"])
    assert new[2:7] == ["-d", "-s", "mandately", "-c", str(merged)]
    drop = " ".join(f"-u {k}" for k in local.TOKEN_KEYS)            # the shell's and the tmux server's tokens
    assert new[7] == f"env {drop} /usr/bin/mand -C {merged} schedule"
    out = capsys.readouterr().out
    assert "Started mand schedule in the tmux session mandately" in out and "multica and gh sign-ins" in out
    assert not units.exists() and schedule_cli.installed(merged) == ("tmux", "", "")
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0                # again: nothing new
    assert "runs already in the tmux session mandately, for this checkout" in capsys.readouterr().out
    assert sum(c[:2] == ["tmux", "new-session"] for c in calls) == 1
    monkeypatch.setattr(schedule_cli, "has_systemd", lambda: True)
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 1                # nor systemd beside it
    assert "runs here in the tmux session mandately already" in capsys.readouterr().err
    assert not units.exists()
    assert cli.main(["-C", str(merged), "schedule", "remove"]) == 0
    assert state["session"] is None and "ended the tmux session mandately" in capsys.readouterr().out


def test_remove_ends_only_the_session_of_its_own_checkout(merged, system, monkeypatch, capsys):
    calls, state, _ = system
    state["session"] = "/srv/another-repo"
    assert schedule_cli.installed(merged)[1] == ("the tmux session mandately runs the schedule of another checkout, "
                                                 "/srv/another-repo")
    assert cli.main(["-C", str(merged), "schedule", "remove"]) == 0
    assert state["session"] == "/srv/another-repo" and not any(c[1:2] == ["kill-session"] for c in calls)
    assert "The tmux session mandately runs in /srv/another-repo; run this there." in capsys.readouterr().out
    monkeypatch.setattr(schedule_cli, "has_systemd", lambda: False)
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 1
    assert "runs the schedule of another checkout, /srv/another-repo" in capsys.readouterr().err


def test_neither_systemd_nor_tmux_says_what_to_install(merged, system, monkeypatch, capsys):
    monkeypatch.setattr(schedule_cli, "has_systemd", lambda: False)
    monkeypatch.setattr(schedule_cli.shutil, "which", lambda name: None if name == "tmux" else f"/usr/bin/{name}")
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 1
    assert ("Neither systemd nor tmux runs on this machine, so nothing can keep the jobs running. Install tmux"
            in capsys.readouterr().err)
    assert schedule_cli.installed(merged) == (None, "", "")


def test_a_path_with_a_space_or_a_percent_reaches_the_shell_and_systemd_whole(merged, system, monkeypatch, capsys):
    calls, state, units = system
    monkeypatch.setattr(schedule_cli.shutil, "which", lambda name: "/opt/my tools/mand" if name == "mand" else
                        f"/usr/bin/{name}")
    assert schedule_cli._mand() == "'/opt/my tools/mand'"
    odd = merged.parent / "50% done"
    odd.mkdir()
    jobs = schedule.load("/no/such/folder")
    made = schedule.systemd_units(jobs, repo=schedule_cli._escape(str(odd)), env="-/home/wx/env",
                                  mand=schedule_cli._escape(schedule_cli._mand()))
    service = made["mandately-watch.service"]
    assert f"WorkingDirectory={merged.parent}/50%% done\n" in service
    assert "ExecStart='/opt/my tools/mand' watch --once\n" in service
    units.mkdir(parents=True)
    for name, text in made.items():
        (units / name).write_text(text)
    assert set(schedule_cli._ours(odd).values()) == {str(odd)}                        # read back as the path
    state["active"] |= TIMERS
    state["linger"] = "yes"
    assert schedule_cli.installed(odd) == ("systemd", "", "")

    for f in units.iterdir():
        f.unlink()
    monkeypatch.setattr(schedule_cli, "has_systemd", lambda: False)
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0
    command = next(c for c in calls if c[:2] == ["tmux", "new-session"])[7]
    assert f"'/opt/my tools/mand' -C {merged} schedule" in command
    import shlex
    assert shlex.split(command)[-4:] == ["/opt/my tools/mand", "-C", str(merged), "schedule"]


def test_install_takes_only_tmux(merged, system, capsys):
    assert cli.main(["-C", str(merged), "schedule", "install", "--unmerged"]) == 2
    assert "takes only --tmux" in capsys.readouterr().err
    assert cli.main(["-C", str(merged), "schedule", "--tmux", "--once"]) == 2


# --- mand schedule install --with hatchet (STK-3203) ---------------------------------------------------------------
@pytest.fixture
def worker(merged, system, monkeypatch):
    """The Hatchet worker's needs met: hatchet_sdk installed, and its token in the tokens file, as mand up writes it."""
    monkeypatch.setattr(schedule_cli, "has_hatchet", lambda: True)
    local.write_private(local.env_file(), "HATCHET_CLIENT_TOKEN=a.b.c\nHATCHET_CLIENT_HOST_PORT=127.0.0.1:7077\n"
                                          "HATCHET_CLIENT_TLS_STRATEGY=none\n")
    return system


def test_install_with_hatchet_keeps_one_worker_running_and_remove_takes_it_out(merged, worker, monkeypatch, capsys):
    calls, state, units = worker
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 0
    assert sorted(f.name for f in units.iterdir()) == [schedule_cli.WORKER, "mandately-notices.service", "mandately-notices.timer"]   # one service, not a timer per job, and the one job that also runs outside it
    env = local.env_file()
    assert (units / schedule_cli.WORKER).read_text() == (
        "[Unit]\nDescription=Mandately: the schedule's jobs, run by a Hatchet worker\n\n"
        f"[Service]\nType=simple\nWorkingDirectory={merged}\nEnvironmentFile=-{env}\n"
        "ExecStart=/usr/bin/mand schedule --with hatchet\nRestart=always\nRestartSec=10\n\n"
        "[Install]\nWantedBy=default.target\n")
    assert ["systemctl", "--user", "enable", "--now", schedule_cli.WORKER] in calls
    out = capsys.readouterr().out
    assert (f"Installed the Hatchet worker as the systemd service {schedule_cli.WORKER} in {units}: watch, baseline, "
            "dashboards, leaks") in out and "starts again whenever it stops" in out and "UTC" in out
    assert "loginctl enable-linger $USER" in out
    assert schedule_cli.installed(merged) == ("hatchet", "the Hatchet worker stops when you sign out, and after a "
                                              "restart until you sign in", "Run loginctl enable-linger $USER.")
    state["linger"] = "yes"
    assert schedule_cli.installed(merged) == ("hatchet", "", "")

    before = len(calls)
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 0     # again: nothing new
    assert "The Hatchet worker runs already as the systemd service" in capsys.readouterr().out
    assert not any(c[2:3] in (["enable"], ["restart"]) for c in calls[before:])
    monkeypatch.setattr(schedule_cli.shutil, "which", lambda name: f"/opt/new/{name}")       # an upgrade moved mand
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 0
    assert ["systemctl", "--user", "restart", schedule_cli.WORKER] in calls[before:]
    assert "ExecStart=/opt/new/mand schedule --with hatchet\n" in (units / schedule_cli.WORKER).read_text()

    state["active"].discard(schedule_cli.WORKER)                                     # stopped for good
    how, problem, fix = schedule_cli.installed(merged)
    assert (how, problem) == ("hatchet", "the Hatchet worker is installed, and not running")
    assert f"journalctl --user -u {schedule_cli.WORKER}" in fix
    state["active"].add(schedule_cli.WORKER)

    other = merged.parent / "other"
    other.mkdir()
    sh(other, "git", "init", "--quiet")
    assert schedule_cli.installed(other)[1] == ("the Hatchet worker's systemd service here runs the schedule of "
                                                f"another checkout, {merged}")

    assert cli.main(["-C", str(merged), "schedule", "remove"]) == 0
    assert list(units.iterdir()) == []
    assert ["systemctl", "--user", "disable", "--now", schedule_cli.WORKER, "mandately-notices.timer"] in calls
    assert "Stopped the schedule: removed the Hatchet worker's systemd service." in capsys.readouterr().out
    assert schedule_cli.installed(merged) == (None, "", "")


def test_the_queue_and_the_hatchet_worker_refuse_each_other(merged, worker, monkeypatch, capsys):
    calls, state, units = worker
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0                     # the queue's timers
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 1
    assert ("The schedule runs here with the systemd timers already, on this machine's queue. To run it on the "
            "Hatchet worker instead, run mand schedule remove first.") in capsys.readouterr().err
    assert schedule_cli.WORKER not in {f.name for f in units.iterdir()}
    assert cli.main(["-C", str(merged), "schedule", "remove"]) == 0

    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 0
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 1
    assert ("The schedule runs here with the Hatchet worker's systemd service already, on the Hatchet worker. To run "
            "it on this machine's queue instead, run mand schedule remove first.") in capsys.readouterr().err
    assert sorted(f.name for f in units.iterdir()) == [schedule_cli.WORKER, "mandately-notices.service", "mandately-notices.timer"]
    assert cli.main(["-C", str(merged), "schedule", "install", "--tmux", "--with", "hatchet"]) == 1    # nor tmux
    assert "with the Hatchet worker's systemd service already. To run it in tmux" in capsys.readouterr().err
    assert cli.main(["-C", str(merged), "schedule", "remove"]) == 0

    monkeypatch.setattr(schedule_cli, "has_systemd", lambda: False)                  # the same in tmux
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 0
    command = next(c for c in calls if c[:2] == ["tmux", "new-session"])[7]
    assert command.endswith(f"/usr/bin/mand -C {merged} schedule --with hatchet") and "-u HATCHET_CLIENT_TOKEN" in command
    assert "Started the Hatchet worker in the tmux session mandately" in capsys.readouterr().out
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 0
    assert "runs already in the tmux session mandately" in capsys.readouterr().out
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 1
    assert ("mand schedule runs here in the tmux session mandately already, on the Hatchet worker. To run it on this "
            "machine's queue instead, run mand schedule remove first.") in capsys.readouterr().err
    assert cli.main(["-C", str(merged), "schedule", "remove"]) == 0
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0                     # the queue in tmux
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 1
    assert "already, on this machine's queue. To run it on the Hatchet worker instead" in capsys.readouterr().err


def test_install_with_hatchet_needs_hatchet_and_its_token_first(merged, system, monkeypatch, capsys):
    _, _, units = system
    monkeypatch.setattr(schedule_cli, "has_hatchet", lambda: False)
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 1
    assert "pip install 'mandately[hatchet]'" in capsys.readouterr().err
    monkeypatch.setattr(schedule_cli, "has_hatchet", lambda: True)
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 1   # no tokens file
    err = capsys.readouterr().err
    assert "The Hatchet worker reads its token from" in err and "run mand up: it writes it" in err
    assert not units.exists()


def test_mand_up_keeps_the_hatchet_worker_installed_for_its_checkout(merged, worker, capsys):
    _, _, units = worker
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 0
    said = []
    assert schedule_cli.install_here(merged, said.append) is True
    assert sorted(f.name for f in units.iterdir()) == [schedule_cli.WORKER, "mandately-notices.service", "mandately-notices.timer"]     # only the outside job's timer beside it
    assert any("The Hatchet worker runs already" in s for s in said)


def test_list_shows_each_jobs_last_run_under_hatchet(merged, worker, monkeypatch, capsys):
    """The worker's runs go through core.queue.fire, so `--list` reads them from the ledger as under the queue."""
    args = cli.parser().parse_args(["-C", str(merged), "schedule"])
    _, state = common._ledger(args, merged)
    s = HatchetScheduler(lambda: local.open_ledger(state), lambda argv: 0 if argv[1] == "watch" else 4, sdk=SDK,
                         clock=lambda: T)
    s.start(DEFAULT)
    assert s.fire("watch", T) == "done" and s.fire("report", T) == "failed"
    assert cli.main(["-C", str(merged), "schedule", "--list", "--with", "hatchet"]) == 0
    listed = capsys.readouterr().out
    assert listed.startswith("Hatchet runs these jobs, so their times are UTC.")
    assert "`mand watch --once`. Last run: done" in listed and "exit 4" in listed
    assert "`mand leaks`. Last run: not run yet." in listed
    assert cli.main(["-C", str(merged), "schedule", "install", "--with", "hatchet"]) == 0
    capsys.readouterr()
    assert cli.main(["-C", str(merged), "schedule", "--list"]) == 0                   # the worker installed says it too
    assert capsys.readouterr().out.startswith("Hatchet runs these jobs")


# --- a failed job run again, a job the worker does not hold, the worker started again (STK-4126) ----------------------
def test_a_failed_run_is_run_again_for_its_due_time_only_when_asked_and_its_record_cleared():
    """STK-3765 item 5: `mand schedule --only <job>` found the failed run for that due time and skipped, so a job fixed
    by hand read failed until its next due time."""
    led, job, codes = SQLiteLedger(), at("isolation", "10 minutes"), [2, 2, 0]
    run = lambda argv: codes.pop(0)                     # noqa: E731
    assert queue.fire(led, job, T, run, lambda: T) == "failed"
    assert queue.fire(led, job, T, run, lambda: T) == "skipped"             # the scheduler never retries it
    assert queue.fire(led, job, T, run, lambda: T, again=True) == "failed"
    assert (queue.runs(led)["isolation"].streak, len(codes)) == (2, 1)
    assert queue.fire(led, job, T, run, lambda: T, again=True) == "done"
    last = queue.runs(led)["isolation"]
    assert (last.state, last.failing, last.streak) == ("done", None, 0)
    assert queue.fire(led, job, T, run, lambda: T, again=True) == "skipped"  # a done run is never run again


def test_mand_schedule_only_again_runs_the_failed_job_and_names_the_way_without_it(merged, monkeypatch, capsys):
    codes = [1, 0]
    monkeypatch.setattr(schedule_cli, "job_runner", lambda root: lambda argv: codes.pop(0))
    assert cli.main(["-C", str(merged), "schedule", "--only", "report"]) == 1
    capsys.readouterr()
    assert cli.main(["-C", str(merged), "schedule", "--only", "report"]) == 0
    out = capsys.readouterr().out
    assert ": skipped." in out and "To run it again and replace that record, run mand schedule --only report --again" \
        in out
    assert cli.main(["-C", str(merged), "schedule", "--only", "report", "--again"]) == 0
    assert ": done." in capsys.readouterr().out and codes == []
    assert cli.main(["-C", str(merged), "schedule", "--again"]) == 2
    assert "--again goes with --only" in capsys.readouterr().err


def test_mand_schedule_take_runs_the_baseline_run_now_once_with_the_state_folder_and_says_it_runs(merged, tmp_path,
                                                                                                  monkeypatch, capsys):
    """STK-4595: the stack's baseline loop (deploy/entrypoint.sh) runs `mand schedule --state /state --take` each
    minute: it says on the ledger that it takes a Run now on the baseline job, and runs the one that waits once, as
    `mand baseline --replace --state /state`, so it measures into the stack's state folder."""
    ran, state = [], tmp_path / "state"
    monkeypatch.setattr(schedule_cli, "job_runner", lambda root: lambda argv: ran.append(argv) or 0)
    take = ["-C", str(merged), "schedule", "--state", str(state), "--take"]
    assert cli.main(take) == 0 and ran == []
    led = local.open_ledger(state)
    assert set(led.marks(queue.TAKES)) == {f"{queue.TAKES}baseline"}
    led.set_mark(f"{queue.ASKED}baseline", queue.Asked("baseline", "ann@wexby.test", "Ann Smith", T).mark())
    capsys.readouterr()
    assert cli.main(take) == 0 and cli.main(take) == 0
    assert ran == [["mand", "baseline", "--replace", "--state", str(state)]]            # once, never twice
    assert capsys.readouterr().out.count("baseline, asked to run now: done.") == 1
    assert queue.ran_now(local.open_ledger(state))["baseline"][1] == "Ann Smith"
    assert cli.main([*take, "--once"]) == 2
    assert "--take runs the Run now" in capsys.readouterr().err


BUFFER = schedule.Job(name="buffer-daily", every="day", at="06:00", run="scripts/buffer-posts.sh")


def test_stk_4126_health_names_a_job_the_running_worker_never_read():
    """buffer-daily joined the schedule on main at about 00:23 on 2026-11-23, and the Hatchet worker, running since
    11-20, had read the schedule only as it started: the job never ran, and nothing said why."""
    from mandately.core import health
    led, jobs = SQLiteLedger(), [at("watch", "minute"), BUFFER]
    queue.hold(led, "hatchet", [jobs[0]], T - timedelta(days=3))
    assert queue.unheld(jobs, queue.held(led)) == {"buffer-daily": "new"}
    found = health.failed_jobs(led, T, jobs, timedelta(minutes=15))
    assert found.units == ["buffer-daily"] and found.data["jobs"][0]["unheld"] == "new"
    line = core_lines.health_line(found, T, 24)
    assert "buffer-daily, new in the schedule since the Hatchet worker started at" in line
    assert "so it does not run it" in line
    assert "runs in a terminal or tmux" in line and "run `mand schedule --with hatchet` again" in line   # no service
    assert "systemctl" not in line
    queue.hold(led, "hatchet", [jobs[0]], T - timedelta(days=3), restarts=True)          # the worker's service
    line = core_lines.health_line(health.failed_jobs(led, T, jobs, timedelta(minutes=15)), T, 24)
    assert "its service starts it again by itself" in line
    assert "systemctl --user restart mandately-hatchet-worker.service" in line
    queue.hold(led, "queue", [jobs[0]], T - timedelta(days=3))                           # a queue in a terminal
    line = core_lines.health_line(health.failed_jobs(led, T, jobs, timedelta(minutes=15)), T, 24)
    assert "since the scheduler started at" in line and "The queue reads the schedule as it starts" in line
    assert "run `mand schedule` again" in line and "systemctl" not in line and "Hatchet" not in line
    queue.hold(led, "hatchet", [jobs[0], schedule.Job(name="buffer-daily", every="day", at="07:00",
                                                     run=BUFFER.run)], T)
    assert queue.unheld(jobs, queue.held(led)) == {"buffer-daily": "changed"}     # another time: read again
    queue.hold(led, "hatchet", jobs, T)
    assert queue.unheld(jobs, queue.held(led)) == {} and health.failed_jobs(led, T, jobs, timedelta(minutes=15)) \
        is None
    assert queue.unheld(jobs, None) == {}               # timers run each job as the schedule is: nothing kept


def test_the_worker_starts_again_once_a_run_ends_with_none_going_and_never_mid_run(tmp_path):
    path = tmp_path / "ledger.db"
    SQLiteLedger(path)
    changed, stopped, seen = [None], [], []
    s = HatchetScheduler(lambda: SQLiteLedger(path), lambda argv: 0, sdk=SDK, clock=lambda: T,
                         changed=lambda: seen.append(1) or changed[0], stop=lambda: stopped.append(1))
    s.start(DEFAULT)
    assert s.fire("isolation", T) == "done" and stopped == [] and len(seen) == 1     # nothing changed
    changed[0] = "the schedule merged on main changed (buffer-daily new)"
    s._going = 1                                        # another run still going: it waits for that one's end
    assert s.fire("leaks", T) == "done" and stopped == []
    s._going = 0
    assert s.fire("skills", T) == "done" and stopped == [1] and s.stopping == changed[0]
    assert s.fire("report", T) == "stopping" and stopped == [1]                      # once


def test_a_run_that_comes_while_the_worker_is_ending_neither_runs_nor_records(tmp_path):
    """Once the worker is ending, a run would be cut 2 s later, left `unfinished`, and the worker that starts next
    would skip its due time (`prev.due >= due`): it is left to that worker instead."""
    path = tmp_path / "ledger.db"
    SQLiteLedger(path)
    ran, said = [], []
    s = HatchetScheduler(lambda: SQLiteLedger(path), lambda argv: ran.append(argv) or 0, sdk=SDK, clock=lambda: T,
                         said=lambda job, due, outcome: said.append(outcome),
                         changed=lambda: "its own code changed", stop=lambda: None)
    s.start(DEFAULT)
    assert s.fire("isolation", T) == "done" and s.stopping == "its own code changed"
    ran.clear(), said.clear()
    assert s.fire("report", T) == "stopping" and ran == [] and said == [] and s._going == 0
    assert "report" not in s.runs()
    after = HatchetScheduler(lambda: SQLiteLedger(path), lambda argv: ran.append(argv) or 0, sdk=SDK,
                             clock=lambda: T)
    after.start(DEFAULT)
    assert after.fire("report", T) == "done" and len(ran) == 1                      # the next worker runs it


def test_changed_names_a_new_job_on_main_and_its_own_code(merged, monkeypatch):
    args = cli.parser().parse_args(["-C", str(merged), "schedule", "--with", "hatchet"])
    jobs = schedule_cli._jobs(args, merged)
    changed = schedule_cli._changed(args, merged, jobs)
    assert changed() is None
    sh(merged, "git", "checkout", "--quiet", "-B", "main", "origin/main")
    (merged / ".mandately" / "schedule.yml").write_text(
        "jobs:\n  buffer-daily:\n    every: day\n    at: '06:00'\n    run: mand --version\n")
    sh(merged, "git", "add", ".mandately/schedule.yml")
    sh(merged, "git", "commit", "--quiet", "-m", "buffer-daily")
    sh(merged, "git", "push", "--quiet", "origin", "HEAD:main")
    assert "buffer-daily new" in changed()
    monkeypatch.setattr(schedule_cli, "_code", lambda: "another")
    assert changed() == "its own code changed"


def test_changed_names_a_new_job_when_another_rules_file_is_newer_than_the_worker(merged):
    """STK-5258: a worker reads the rules with the code it started with. Once lifecycle.yml held what only a newer
    Mandately reads, the whole rules no longer read, and a job merged since waited 3 hours for a change to the worker's
    own code."""
    args = cli.parser().parse_args(["-C", str(merged), "schedule", "--with", "hatchet"])
    changed = schedule_cli._changed(args, merged, schedule_cli._jobs(args, merged))
    sh(merged, "git", "checkout", "--quiet", "-B", "main", "origin/main")
    rules = merged / ".mandately"
    lines = (rules / "lifecycle.yml").read_text().splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.startswith("format:"))
    lines[at] = "format: 999\n"                         # a layout only a newer Mandately reads
    (rules / "lifecycle.yml").write_text("".join(lines))
    (rules / "schedule.yml").write_text("jobs:\n  lean-docker:\n    every: hour\n    run: mand --version\n")
    sh(merged, "git", "add", ".mandately")
    sh(merged, "git", "commit", "--quiet", "-m", "lean-docker, and rules only a newer Mandately reads")
    sh(merged, "git", "push", "--quiet", "origin", "HEAD:main")
    with pytest.raises(local.CliError):
        schedule_cli._jobs(args, merged)                # the whole rules: refused by this code
    assert "lean-docker new" in changed()


def test_remove_and_timers_drop_the_jobs_a_worker_held(merged, system, capsys):
    """A worker's held jobs, left on the ledger after it was removed, would name every later job as one it lacks."""
    args = cli.parser().parse_args(["-C", str(merged), "schedule"])
    ledger, _ = common._ledger(args, merged)
    queue.hold(ledger, "hatchet", [], T)
    assert cli.main(["-C", str(merged), "schedule", "remove"]) == 0
    assert queue.held(common._ledger(args, merged)[0]) is None
    queue.hold(common._ledger(args, merged)[0], "hatchet", [], T)
    assert cli.main(["-C", str(merged), "schedule", "install"]) == 0
    assert queue.held(common._ledger(args, merged)[0]) is None
