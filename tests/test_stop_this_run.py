"""Stop this run on a job of schedule.yml (STK-4762), Run now's twin: a person's word, kept on the ledger as them (core.queue
`stop_run`), that the scheduler holding the job's run takes once and acts on by ending its command (core.queue `fire`'s
watch: the queue's and a timer's take it from the ledger, Hatchet's minute beat hands it to its run and asks Hatchet to
cancel the workflow run). The run reads stopped with who asked, never failed; a run left half-done closes as stopped at
once; the refusals read in words and keep nothing. Never the board's `stop` lever (core.control). The people are
test_signin's: Ann the owner, Bo with release, Cara with no right, Builder an agent."""
from __future__ import annotations

import os
import signal
import threading
import types
from datetime import datetime, timedelta, timezone

import pytest

from mandately.adapters.hatchet import BEAT, HatchetScheduler
from mandately.core import queue
from mandately.core.ledger import SQLiteLedger
from test_run_now import ANN, BO, CARA, JOBS, LEAKS, HandOffHatchet, T, held, pol, without_stack  # noqa: F401
from test_cli import fake_sources, repo  # noqa: F401 - test_scheduler's `merged` needs them
from test_scheduler import SDK, merged  # noqa: F401

UTC = timezone.utc
LEAKS_JOB = next(j for j in JOBS if j.name == "leaks")


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """A going run looks for a Stop this run every 10 ms here, not every 5 s."""
    monkeypatch.setattr(queue, "STOP_POLL", 0.01)
    monkeypatch.setattr(queue, "STOP_GRACE", 2.0)


def running(led, job="leaks", started=T):
    """`job`'s last run started at `started` and has not finished, as `fire` keeps it while the command runs."""
    led.set_mark(f"{queue.MARK}{job}", queue.Run(job, started.replace(second=0), started).mark())


class Blocking:
    """A job's command that runs until told to end (`stop`, as cli/schedule.py `job_runner` gives), or until `done`."""

    def __init__(self) -> None:
        self.started, self.ended, self.done = threading.Event(), threading.Event(), threading.Event()
        self.ran: list[list[str]] = []
        self.stopped: list[str] = []

    def __call__(self, argv: list[str]) -> tuple[int, str]:
        self.ran.append(argv)
        self.started.set()
        while not (self.ended.is_set() or self.done.is_set()):
            self.ended.wait(0.01)
        return (-15, "Terminated") if self.ended.is_set() else (0, "")

    def stop(self, job: str) -> None:
        self.stopped.append(job)
        self.ended.set()


def going(target) -> threading.Thread:
    t = threading.Thread(target=target, daemon=True)
    t.start()
    return t


# --- the word and its right -----------------------------------------------------------------------------------------
def test_a_stop_is_kept_on_the_ledger_as_the_person_who_holds_release(pol):
    led = SQLiteLedger()
    held(led)
    running(led)
    a, closed = queue.stop_run(pol, led, JOBS, "leaks", BO, "Bo Lind", T + timedelta(seconds=30))
    assert (a.job, a.by, a.name, a.at, closed) == ("leaks", BO, "Bo Lind", T + timedelta(seconds=30), False)
    assert queue.stops(led) == {"leaks": a} and queue.asked(led) == {}     # never a Run now
    assert queue.runs(led)["leaks"].state == "unfinished"                   # the scheduler holding it ends it


@pytest.mark.parametrize("who, name, status, says", [
    (CARA, "Cara Diaz", queue.NoRight, "Stopping a job's run needs `release` in people.yml, and you hold none, so "
                                       "nothing was stopped. ann@wexby.test and bo may stop it."),
    ("builder@wexby.test", "Builder", queue.NotNow, "builder@wexby.test is an agent's account. Only a person stops a "
                                                    "job's run."),
])
def test_a_stop_without_the_right_is_refused_naming_who_holds_it(pol, who, name, status, says):
    led = SQLiteLedger()
    held(led)
    running(led)
    with pytest.raises(status) as e:
        queue.stop_run(pol, led, JOBS, "leaks", who, name, T)
    assert str(e.value) == says and queue.stops(led) == {} and queue.runs(led)["leaks"].state == "unfinished"


@pytest.mark.parametrize("job, says", [
    ("nightly", "nightly is no job in schedule.yml, so nothing was stopped."),
    ("watch", "Mandately's stack runs watch in its own service. No scheduler can end that service's runs, so nothing "
              "was stopped."),
    ("dashboards", "Mandately's stack runs dashboards in its own service. No scheduler can end that service's runs, so "
                   "nothing was stopped."),
    ("leaks", "leaks is not running, so nothing was stopped."),             # never run
    ("digest", "digest is not running, so nothing was stopped."),           # a step of the notices pass
])
def test_a_job_with_no_run_to_stop_is_refused_in_words(pol, job, says):
    led = SQLiteLedger()
    held(led, without_stack())
    running(led, "watch")                                                   # the stack's own run: no scheduler ends it
    with pytest.raises(queue.NotNow) as e:
        queue.stop_run(pol, led, JOBS, job, ANN, "Ann Smith", T)
    assert str(e.value) == says and queue.stops(led) == {}


def test_a_job_whose_last_run_ended_or_that_was_asked_to_stop_already_is_refused_in_words(pol):
    led = SQLiteLedger()
    held(led)
    queue.fire(led, LEAKS_JOB, T.replace(second=0), lambda argv: 0, lambda: T)
    with pytest.raises(queue.NotNow) as e:
        queue.stop_run(pol, led, JOBS, "leaks", ANN, "Ann Smith", T)
    assert str(e.value) == "leaks is not running, so nothing was stopped." and queue.stops(led) == {}
    running(led, started=T + timedelta(hours=1))
    queue.stop_run(pol, led, JOBS, "leaks", BO, "Bo Lind", T + timedelta(hours=1, minutes=1))
    with pytest.raises(queue.NotNow) as e:
        queue.stop_run(pol, led, JOBS, "leaks", ANN, "Ann Smith", T + timedelta(hours=1, minutes=2))
    assert str(e.value) == ("Bo Lind asked at 10:01 UTC to stop leaks's run. It stops on the scheduler's next beat. "
                            "Nothing more was asked.")
    assert queue.stops(led)["leaks"].by == BO


def test_a_run_left_half_done_that_no_scheduler_holds_closes_as_stopped_at_once(pol):
    """Its scheduler died mid-run: its start and its last `running:` mark are older than ALIVE_FRESH, so no process
    ends it. The Stop closes its mark as stopped with who asked, and the runs in a row not done stay as they were."""
    led = SQLiteLedger()
    held(led)
    led.set_mark(f"{queue.MARK}leaks", queue.Run("leaks", T.replace(second=0), T, failing=T - timedelta(hours=1),
                                                 streak=1).mark())
    led.set_mark(f"{queue.ALIVE}leaks", (T + timedelta(minutes=2)).isoformat())
    now = T + timedelta(minutes=2) + queue.ALIVE_FRESH + timedelta(seconds=1)
    a, closed = queue.stop_run(pol, led, JOBS, "leaks", ANN, "Ann Smith", now)
    run = queue.runs(led)["leaks"]
    assert closed and (run.state, run.stopped, run.finished, run.exit) == ("stopped", ANN, now, None)
    assert (run.failing, run.streak) == (T - timedelta(hours=1), 1) and queue.stops(led) == {}
    with pytest.raises(queue.NotNow):                                       # closed: nothing more to stop
        queue.stop_run(pol, led, JOBS, "leaks", BO, "Bo Lind", now)
    assert queue.Run.read("leaks", run.mark()) == run


def test_a_run_saying_it_goes_is_left_to_its_scheduler(pol):
    led = SQLiteLedger()
    held(led)
    running(led)                                                            # started an hour before
    led.set_mark(f"{queue.ALIVE}leaks", (T + timedelta(minutes=59)).isoformat())
    _, closed = queue.stop_run(pol, led, JOBS, "leaks", ANN, "Ann Smith", T + timedelta(hours=1))
    assert not closed and set(queue.stops(led)) == {"leaks"} and queue.runs(led)["leaks"].state == "unfinished"


# --- the queue takes it once ----------------------------------------------------------------------------------------
def test_the_queue_ends_a_running_command_once_and_its_run_reads_stopped_with_who_asked(pol, tmp_path):
    path, cmd, now = tmp_path / "ledger.db", Blocking(), [T]
    led, said = SQLiteLedger(path), []
    s = queue.Queue(lambda: SQLiteLedger(path), cmd, clock=lambda: now[0], tz=UTC, said=lambda job, due, outcome: said.append(outcome))
    s.start([LEAKS_JOB])
    held(led)
    led.set_mark(f"{queue.MARK}leaks", queue.Run("leaks", T - timedelta(hours=1), T - timedelta(hours=1),
                                                 T - timedelta(hours=1), 3, failing=T - timedelta(hours=1),
                                                 streak=1).mark())
    got = []
    t = going(lambda: got.append(s.tick()))
    assert cmd.started.wait(5) and queue.runs(led)["leaks"].state == "unfinished"
    now[0] = T + timedelta(seconds=30)
    queue.stop_run(pol, led, JOBS, "leaks", BO, "Bo Lind", now[0])
    t.join(5)
    assert got == [{"leaks": "stopped"}] and cmd.stopped == ["leaks"] and said == ["stopped"]
    run = queue.runs(led)["leaks"]
    assert (run.state, run.stopped, run.exit, run.said, run.due) == ("stopped", BO, -15, "Terminated", T.replace(second=0))
    assert (run.failing, run.streak) == (T - timedelta(hours=1), 1)       # never counted as failed
    assert queue.stops(led) == {} and led.marks(queue.ALIVE) == {}
    assert s.tick() == {} and cmd.ran == [LEAKS]                            # its due time stays taken


def test_two_looks_at_one_stop_end_the_command_once(pol, tmp_path):
    """The word is dropped before the command is told to end: a second look finds nothing."""
    path, cmd = tmp_path / "ledger.db", Blocking()
    led = SQLiteLedger(path)
    held(led)
    running(led)
    queue.stop_run(pol, led, JOBS, "leaks", ANN, "Ann Smith", T)
    first = queue.took(led, queue.STOP_RUN, "leaks")
    assert first is not None and first.by == ANN and queue.took(led, queue.STOP_RUN, "leaks") is None
    got = []
    t = going(lambda: got.append(queue.fire(lambda: SQLiteLedger(path), LEAKS_JOB, T + timedelta(hours=1), cmd,
                                            lambda: T + timedelta(hours=1))))
    assert cmd.started.wait(5)
    cmd.done.set()
    t.join(5)
    assert got == ["done"] and cmd.stopped == []                            # the taken word ends nothing more


def test_a_stop_asked_before_the_run_began_is_dropped_without_ending_it(tmp_path):
    """A word left from an earlier run (it ended before its scheduler looked) never stops the job's next run."""
    path, cmd = tmp_path / "ledger.db", Blocking()
    led = SQLiteLedger(path)
    led.set_mark(f"{queue.STOP_RUN}leaks", queue.Asked("leaks", ANN, "Ann Smith", T - timedelta(minutes=5)).mark())
    got = []
    t = going(lambda: got.append(queue.fire(lambda: SQLiteLedger(path), LEAKS_JOB, T.replace(second=0), cmd,
                                            lambda: T)))
    assert cmd.started.wait(5)
    for _ in range(200):
        if not queue.stops(led):
            break
        threading.Event().wait(0.01)
    assert queue.stops(led) == {} and cmd.stopped == []
    cmd.done.set()
    t.join(5)
    assert got == ["done"] and queue.runs(led)["leaks"].stopped == ""


def test_a_going_run_says_it_goes_and_drops_that_once_it_ends(monkeypatch, tmp_path):
    monkeypatch.setattr(queue, "ALIVE_EVERY", 0.0)
    path, cmd = tmp_path / "ledger.db", Blocking()
    led = SQLiteLedger(path)
    t = going(lambda: queue.fire(lambda: SQLiteLedger(path), LEAKS_JOB, T.replace(second=0), cmd, lambda: T))
    assert cmd.started.wait(5)
    for _ in range(200):
        if led.marks(queue.ALIVE):
            break
        threading.Event().wait(0.01)
    assert led.marks(queue.ALIVE) == {f"{queue.ALIVE}leaks": T.isoformat()}
    cmd.done.set()
    t.join(5)
    assert led.marks(queue.ALIVE) == {}


def test_a_stopped_run_now_reads_stopped_with_who_asked_it_and_who_stopped_it(pol, tmp_path):
    path, cmd = tmp_path / "ledger.db", Blocking()
    led = SQLiteLedger(path)
    s = queue.Queue(lambda: SQLiteLedger(path), cmd, clock=lambda: T, tz=UTC)
    s.start([LEAKS_JOB])
    held(led)
    led.set_mark(f"{queue.MARK}leaks", queue.Run("leaks", T.replace(second=0), T, T, 0).mark())   # ran on its time
    queue.ask(pol, led, JOBS, "leaks", ANN, "Ann Smith", T)
    got = []
    t = going(lambda: got.append(s.take("leaks")))
    assert cmd.started.wait(5)
    queue.stop_run(pol, led, JOBS, "leaks", BO, "Bo Lind", T)
    t.join(5)
    run = queue.runs(led)["leaks"]
    assert got == ["stopped"] and (run.state, run.asked, run.stopped) == ("stopped", ANN, BO)


# --- Hatchet's beat hands it to the run and to Hatchet's cancel ---------------------------------------------------------
class Runs:
    """hatchet_sdk's `runs` client as far as the scheduler uses it: `cancel(run_id)`."""

    def __init__(self) -> None:
        self.cancelled: list[str] = []

    def cancel(self, run_id: str) -> None:
        self.cancelled.append(run_id)


class CancelHatchet(HandOffHatchet):
    def __init__(self) -> None:
        super().__init__()
        self.runs = Runs()


SDK_CANCELLING = types.SimpleNamespace(**{**vars(SDK), "Hatchet": CancelHatchet})


def task_of(wf, ctx=None):
    (fn, _), = wf.tasks.values()
    return lambda: fn(None, ctx)


def test_hatchets_beat_hands_a_stop_to_the_run_going_on_its_worker_and_cancels_it_once(pol, tmp_path):
    path, cmd, now = tmp_path / "ledger.db", Blocking(), [T]
    led = SQLiteLedger(path)
    s = HatchetScheduler(lambda: SQLiteLedger(path), cmd, sdk=SDK_CANCELLING, clock=lambda: now[0])
    s.start(without_stack())
    wf = {w.cfg["name"]: w for w in s.client.workflows}
    queue.hold(led, "hatchet", without_stack(), T - timedelta(hours=1))
    got = []
    ctx = types.SimpleNamespace(workflow_run_id="wr-leaks-0900")
    t = going(lambda: got.append(task_of(wf["mandately-leaks"], ctx)()))     # its cron at 09:00, on a thread
    assert cmd.started.wait(5)
    assert task_of(wf[BEAT])() == {"handed": []}                            # nothing asked: nothing stopped
    now[0] = T + timedelta(minutes=1)
    queue.stop_run(pol, led, without_stack(), "leaks", BO, "Bo Lind", now[0])
    assert task_of(wf[BEAT])() == {"handed": [], "stopped": ["leaks"]}
    assert task_of(wf[BEAT])() == {"handed": []}                            # a second beat: taken already
    t.join(5)
    assert got == [{"outcome": "stopped"}] and cmd.stopped == ["leaks"] and s.client.runs.cancelled == ["wr-leaks-0900"]
    run = s.runs()["leaks"]
    assert (run.state, run.stopped) == ("stopped", BO) and queue.stops(led) == {}
    assert s.on_worker == {} and s._handed == {}


def test_hatchets_beat_leaves_a_stop_for_a_run_going_elsewhere_and_drops_one_for_an_earlier_run(pol, tmp_path):
    path = tmp_path / "ledger.db"
    led = SQLiteLedger(path)
    s = HatchetScheduler(lambda: SQLiteLedger(path), Blocking(), sdk=SDK_CANCELLING, clock=lambda: T)
    s.start(without_stack())
    beat = next(w for w in s.client.workflows if w.cfg["name"] == BEAT)
    queue.hold(led, "hatchet", without_stack(), T - timedelta(hours=1))
    running(led)
    queue.stop_run(pol, led, without_stack(), "leaks", ANN, "Ann Smith", T)
    assert task_of(beat)() == {"handed": []} and set(queue.stops(led)) == {"leaks"}    # no run of it on this worker
    s.on_worker["leaks"] = (object(), None)                                 # a later run of it goes here now
    running(led, started=T + timedelta(hours=1))
    assert task_of(beat)() == {"handed": []} and queue.stops(led) == {}     # asked of the earlier run: dropped
    assert s.client.runs.cancelled == []


# --- the board's `stop` lever is another word -------------------------------------------------------------------------
def test_the_boards_stop_lever_is_left_as_it_was():
    """`stop` on the control issue still parses as the lever that stops all work until `resume` (tests/test_control.py
    holds what it does); the page's Stop this run is another word, on another mark."""
    from mandately.core import control
    w = control.parse("stop")
    assert (w.lever, w.said) == ("mode", "stop") and control.right(w) == "stop"       # its own right
    assert not queue.STOP_RUN.startswith("control") and queue.STOP_RUN != queue.ASKED


@pytest.mark.parametrize("command", ["sleep 30", "sh -c 'sleep 30; echo never'"])
def test_the_runner_mand_schedule_uses_ends_a_real_command_and_what_it_started_on_a_stop(pol, tmp_path, command):
    """cli/schedule.py `job_runner`: `stop(job)` ends that job's process group (SIGTERM), the command a shell started
    included, so the run reads stopped at once with its exit code; ending the shell alone would leave `sleep` holding the
    output open, and the run waiting out STOP_GRACE with no exit code (the control plane's cp-train, 2026-10-17)."""
    import time
    from mandately.cli.schedule import job_runner
    from mandately.core import schedule
    path = tmp_path / "ledger.db"
    led = SQLiteLedger(path)
    nap = schedule.Job(name="nap", every="hour", run=command)
    got = []
    t = going(lambda: got.append(queue.fire(lambda: SQLiteLedger(path), nap, T.replace(second=0), job_runner(tmp_path),
                                            lambda: T)))
    for _ in range(500):
        if queue.runs(led).get("nap"):
            break
        time.sleep(0.01)
    time.sleep(0.2)                                                         # the shell has started its `sleep`
    began = time.monotonic()
    led.set_mark(f"{queue.STOP_RUN}nap", queue.Asked("nap", ANN, "Ann Smith", T).mark())
    t.join(10)
    run = queue.runs(led)["nap"]
    assert got == ["stopped"] and (run.stopped, run.exit) == (ANN, -15)
    assert time.monotonic() - began < queue.STOP_GRACE


def test_a_scheduler_ending_mid_run_ends_its_command_and_leaves_the_run_half_done(tmp_path):
    """Ctrl-C on the queue reaches its own thread, never the command, which runs in a session of its own: the run's watch
    ends the command on the way out, and the run stays unfinished, as a run left half-done."""
    path, cmd = tmp_path / "ledger.db", Blocking()

    def interrupted():
        if cmd.started.is_set():
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        queue.fire(lambda: SQLiteLedger(path), LEAKS_JOB, T.replace(second=0), cmd, lambda: T, halt=interrupted)
    assert cmd.stopped == ["leaks"] and queue.runs(SQLiteLedger(path))["leaks"].state == "unfinished"


@pytest.mark.parametrize("sig", [signal.SIGHUP, signal.SIGTERM])
def test_a_scheduler_hung_up_or_killed_mid_run_ends_its_command_as_on_ctrl_c(tmp_path, sig):
    """`tmux kill-session` (SIGHUP) or a `kill` (SIGTERM) of a scheduler running `fire` in the foreground, inside
    core.queue `ending`: taken as Ctrl-C (`Ended`), so the run's watch ends the command, the run stays half-done, and
    the handlers before are put back."""
    path, cmd = tmp_path / "ledger.db", Blocking()
    before = signal.getsignal(sig)
    sent = []

    def signalled():
        if cmd.started.is_set() and not sent:
            sent.append(sig)
            os.kill(os.getpid(), sig)
    with pytest.raises(queue.Ended) as e, queue.ending():
        queue.fire(lambda: SQLiteLedger(path), LEAKS_JOB, T.replace(second=0), cmd, lambda: T, halt=signalled)
    assert isinstance(e.value, KeyboardInterrupt) and str(e.value) == signal.Signals(sig).name
    assert cmd.stopped == ["leaks"] and queue.runs(SQLiteLedger(path))["leaks"].state == "unfinished"
    assert signal.getsignal(sig) == before


@pytest.mark.parametrize("sig", [signal.SIGHUP, signal.SIGTERM])
def test_mand_schedules_queue_takes_a_hang_up_or_a_kill_as_ctrl_c(merged, monkeypatch, capsys, sig):
    """`mand schedule` (the queue's loop, here `--once`) runs inside core.queue `ending`: a SIGHUP (`tmux
    kill-session`, as `mand schedule remove` does) or a SIGTERM while the watch job's command runs ends that command
    as Ctrl-C does, the run stays half-done, and the process's handlers are as before."""
    from mandately import cli
    from mandately.cli import schedule as schedule_cli
    cmd, before = Blocking(), signal.getsignal(sig)

    def runner(root):
        def run(argv):
            threading.Timer(0.05, os.kill, (os.getpid(), sig)).start()     # the terminal closes mid-run
            return cmd(argv)
        run.stop = cmd.stop
        return run
    monkeypatch.setattr(schedule_cli, "job_runner", runner)
    assert cli.main(["-C", str(merged), "schedule", "--once"]) == 130      # as Ctrl-C: "Stopped."
    assert cmd.ran == [["mand", "watch", "--once"]] and cmd.stopped == ["watch"] and signal.getsignal(sig) == before
    capsys.readouterr()
    assert cli.main(["-C", str(merged), "schedule", "--list"]) == 0
    assert "`mand watch --once`. Last run: started" in capsys.readouterr().out     # half-done, never done


FOREGROUND = """
import sys
from datetime import datetime, timezone
from pathlib import Path
from mandately.cli.schedule import job_runner
from mandately.core import queue, schedule
from mandately.core.ledger import SQLiteLedger
root = Path(sys.argv[1])
nap = schedule.Job(name="nap", every="hour", run="sh -c 'echo $$ > nap.pid; sleep 60; echo never'")
now = lambda: datetime.now(timezone.utc)
with queue.ending():
    queue.fire(SQLiteLedger(root / "ledger.db"), nap, now(), job_runner(root), now)
"""


@pytest.mark.parametrize("sig", [signal.SIGHUP, signal.SIGTERM])
def test_a_real_scheduler_hung_up_or_killed_leaves_no_command_running(tmp_path, sig):
    """The review's case: a process running `fire` with cli/schedule.py `job_runner` (each command in a session of its
    own), sent SIGHUP or SIGTERM. Its command's whole group, the shell and the `sleep` it started, ends with it,
    never orphaned to overlap the job's next run; the run stays half-done."""
    import subprocess
    import sys
    import time
    from pathlib import Path
    src = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([src, os.environ.get("PYTHONPATH", "")])}
    parent = subprocess.Popen([sys.executable, "-c", FOREGROUND, str(tmp_path)], env=env, cwd=tmp_path,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pid = tmp_path / "nap.pid"
    for _ in range(1000):
        if pid.is_file() and pid.read_text().strip():
            break
        time.sleep(0.01)
    group = int(pid.read_text())
    time.sleep(0.2)                                                         # the shell has started its `sleep`
    os.killpg(group, 0)                                                     # the command's group is going
    parent.send_signal(sig)
    parent.wait(30)
    gone = False
    for _ in range(500):
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            gone = True
            break
        time.sleep(0.01)
    assert gone, f"the command's group {group} outlived its scheduler's {signal.Signals(sig).name}"
    assert queue.runs(SQLiteLedger(tmp_path / "ledger.db"))["nap"].state == "unfinished"


def test_a_command_run_on_the_schedulers_own_thread_ends_with_it(tmp_path):
    """A heal's command runs on the scheduler's own thread (core.queue `take_heals`), not under `fire`'s watch: when a
    SIGTERM (or SIGHUP, or Ctrl-C) interrupts that thread, cli/schedule.py `job_runner` ends the command's group, in its
    own session, before the interruption goes on, so nothing is left running."""
    import time
    from mandately.cli.schedule import job_runner
    run, pid = job_runner(tmp_path), tmp_path / "heal.pid"
    threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGTERM)).start()
    began = time.monotonic()
    with pytest.raises(queue.Ended), queue.ending():
        run(["sh", "-c", f"echo $$ > {pid}; sleep 60; echo never"])
    group = int(pid.read_text())
    gone = False
    for _ in range(500):
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            gone = True
            break
        time.sleep(0.01)
    assert gone and time.monotonic() - began < 30
