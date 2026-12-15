"""Run now on a job of schedule.yml (STK-4491): a person's word, kept on the ledger as them (core.queue `ask`), that the
scheduler running the job takes once on its next beat, outside the job's time (core.queue `take`): the queue's tick,
and Hatchet's beat handing it to the job's own workflow (against test_scheduler.py's stand-in for hatchet_sdk). The
refusals read in words and keep nothing. The page's one call, `POST /api/jobs/<name>/run`, runs on test_signin.py's
stack: Ann the owner, Bo with release, Cara with no right, Builder an agent."""
from __future__ import annotations

import threading
import types
from datetime import datetime, timedelta, timezone

import pytest

from mandately.adapters.hatchet import BEAT, HatchetScheduler
from mandately.core import policy, queue, schedule
from mandately.core.ledger import SQLiteLedger
from test_scheduler import SDK, FakeHatchet, FakeWorkflow
from test_signin import ACCOUNTS, CONNECTIONS, ENV, PEOPLE, call, multica, repo, sh, sign_in  # noqa: F401

UTC = timezone.utc
T = datetime(2026, 11, 16, 9, 0, 30, tzinfo=UTC)      # a Monday, half a minute past nine
JOBS = schedule.load("/no/such/folder")                # the default pack's schedule
# the default pack's schedule and a job not runnable yet, which the pack no longer holds (STK-5766)
LATER = schedule.parse((schedule.DEFAULT_PACK / schedule.FILE).read_text() + "  pager:\n    every: day\n    later: WX-58\n")
ANN, BO, CARA = "ann@wexby.test", "bo@wexby.test", "cara@wexby.test"
LEAKS = ["mand", "leaks"]                              # the leaks job's command: hourly, at minute 0


@pytest.fixture
def pol(tmp_path):
    d = tmp_path / ".mandately"
    d.mkdir()
    for name in ("classes.yml", "sensitive.yml", "lifecycle.yml"):
        (d / name).write_text((policy.DEFAULT_PACK / name).read_text())
    (d / "people.yml").write_text(PEOPLE)
    return policy.load(d)


def held(led, jobs=JOBS, by="queue"):
    """A scheduler that keeps running holds `jobs`, as `mand schedule` keeps them when it starts."""
    queue.hold(led, by, jobs, T - timedelta(hours=1))


def without_stack(jobs=JOBS):
    """The jobs a scheduler holds where Mandately's stack runs its own (cli/schedule.py `stack_jobs`)."""
    return [j for j in jobs if not (j.runnable and schedule.is_mand(j.run) and schedule.stack_job(j.run))]


# --- the word and its right -----------------------------------------------------------------------------------------
def test_a_run_now_is_kept_on_the_ledger_as_the_person_who_holds_release(pol):
    led = SQLiteLedger()
    held(led)
    a = queue.ask(pol, led, JOBS, "leaks", ANN, "Ann Smith", T)
    assert (a.job, a.by, a.name, a.at) == ("leaks", ANN, "Ann Smith", T)
    assert queue.asked(led) == {"leaks": a}
    b = queue.ask(pol, led, JOBS, "isolation", BO, "Bo Lind", T)        # release through people.yml's alias
    assert set(queue.asked(led)) == {"leaks", "isolation"} and b.by == BO


@pytest.mark.parametrize("who, name, status, says", [
    (CARA, "Cara Diaz", queue.NoRight, "Running a job now needs `release` in people.yml, and you hold none, so nothing "
                                       "was asked. ann@wexby.test and bo may ask it."),
    ("builder@wexby.test", "Builder", queue.NotNow, "builder@wexby.test is an agent's account. Only a person asks a job "
                                                    "to run now."),
])
def test_a_run_now_without_the_right_is_refused_naming_who_holds_it(pol, who, name, status, says):
    led = SQLiteLedger()
    held(led)
    with pytest.raises(status) as e:
        queue.ask(pol, led, JOBS, "leaks", who, name, T)
    assert str(e.value) == says and queue.asked(led) == {}


@pytest.mark.parametrize("job, says", [
    ("nightly", "nightly is no job in schedule.yml, so nothing was asked."),
    ("pager", "pager has no command yet: WX-58 builds it. Nothing was asked."),
    ("digest", "digest is a step of the notices job's pass, which does it at that job's time. It never runs alone, "
               "so nothing was asked."),
    ("dispatch", "dispatch is a step of the watch job's pass, which does it at that job's time. It never runs alone, so "
                 "nothing was asked."),
    ("watch", "Mandately's stack runs watch in its own service, at its own time. No scheduler can tell that service to "
              "run it now, so nothing was asked."),
    ("dashboards", "Mandately's stack runs dashboards in its own service, at its own time. No scheduler can tell that "
                   "service to run it now, so nothing was asked."),
])
def test_a_job_no_scheduler_can_run_now_is_refused_in_words(pol, job, says):
    led = SQLiteLedger()
    held(led, without_stack())
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, LATER, job, ANN, "Ann Smith", T)
    assert str(e.value) == says and queue.asked(led) == {}


def test_a_stack_verb_the_scheduler_holds_itself_runs_now(pol):
    """Without Mandately's stack on the machine, the queue runs the watch and the baseline: it can be told."""
    led = SQLiteLedger()
    held(led)
    assert queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", T).job == "baseline"


def test_a_job_no_running_scheduler_holds_is_refused_in_words(pol):
    led = SQLiteLedger()
    with pytest.raises(queue.NotNow) as e:                          # timers run each job: nothing takes a word
        queue.ask(pol, led, JOBS, "leaks", ANN, "Ann Smith", T)
    assert str(e.value) == ("No scheduler keeps running here to take it: leaks runs from a timer of its own, at its "
                            "time. Nothing was asked. `mand schedule install --with hatchet` or `mand schedule install "
                            "--tmux` keeps one running.")
    held(led, [j for j in JOBS if j.name != "leaks"])               # started before leaks was merged
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, JOBS, "leaks", ANN, "Ann Smith", T)
    assert str(e.value) == ("The scheduler running here started before leaks was in the schedule, so it cannot run it "
                            "yet. It reads the schedule again when it starts. Nothing was asked.")
    assert queue.asked(led) == {}


def test_a_job_running_now_or_asked_already_is_refused_in_words(pol):
    led = SQLiteLedger()
    held(led)
    leaks = next(j for j in JOBS if j.name == "leaks")
    started = T.replace(minute=0, second=5)
    led.set_mark("schedule:leaks", queue.Run("leaks", started.replace(second=0), started).mark())     # no finish
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, JOBS, "leaks", ANN, "Ann Smith", T)
    assert str(e.value) == ("leaks is running now: it started at 09:00 UTC and has not finished. Ask again once it "
                            "ends. Nothing was asked.")
    queue.fire(led, leaks, started.replace(second=0) + timedelta(hours=1), lambda argv: 0, lambda: T)
    queue.ask(pol, led, JOBS, "leaks", BO, "Bo Lind", T)
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, JOBS, "leaks", ANN, "Ann Smith", T + timedelta(seconds=10))
    assert str(e.value) == ("Bo Lind asked leaks to run at 09:00 UTC. It runs once, on the scheduler's next beat. "
                            "Nothing more was asked.")
    assert queue.asked(led)["leaks"].by == BO


# --- the queue takes it once ----------------------------------------------------------------------------------------
def test_the_queue_takes_a_run_now_once_on_its_next_beat_and_never_twice(pol):
    led, ran, now = SQLiteLedger(), [], [T]
    said = []
    s = queue.Queue(led, lambda argv: ran.append(argv) or 0, clock=lambda: now[0], tz=UTC,
                    said=lambda job, due, outcome: said.append((job, due, outcome)))
    s.start([j for j in JOBS if j.name == "leaks"])
    s.tick()                                                        # 09:00:30: leaks ran for 09:00, on its time
    assert ran == [LEAKS] and s.runs()["leaks"].asked == ""
    held(led)
    now[0] = T + timedelta(minutes=20)
    queue.ask(pol, led, JOBS, "leaks", BO, "Bo Lind", now[0])
    now[0] += timedelta(seconds=30)
    assert s.tick() == {"leaks": "done"} and ran == [LEAKS, LEAKS]  # the next beat: once, outside its time
    run = s.runs()["leaks"]
    assert (run.state, run.asked, run.due, run.started) == ("done", BO, now[0], now[0])
    assert queue.asked(led) == {} and said[-1] == ("leaks", now[0], "done")
    for _ in range(3):                                              # the beats after it: nothing more
        now[0] += timedelta(minutes=1)
        assert s.tick() == {}
    assert ran == [LEAKS, LEAKS]
    now[0] = T + timedelta(hours=1)                                 # 10:00:30: its time runs as before
    assert s.tick() == {"leaks": "done"} and ran == [LEAKS] * 3 and s.runs()["leaks"].asked == ""


def test_a_run_now_asked_just_before_the_jobs_time_runs_it_once_not_twice(pol):
    led, ran, now = SQLiteLedger(), [], [T - timedelta(minutes=1)]   # 08:59:30
    s = queue.Queue(led, lambda argv: ran.append(argv) or 0, clock=lambda: now[0], tz=UTC)
    s.start([j for j in JOBS if j.name == "leaks"])
    s.tick()
    held(led)
    queue.ask(pol, led, JOBS, "leaks", ANN, "Ann Smith", now[0])
    now[0] = T                                                      # 09:00:30, leaks is due for 09:00 too
    assert s.tick() == {"leaks": "done"} and ran == [LEAKS, LEAKS]
    now[0] += timedelta(minutes=1)
    assert s.tick() == {} and ran == [LEAKS, LEAKS] and s.runs()["leaks"].asked == ANN


def test_a_failed_run_now_is_on_the_ledger_as_any_failed_run_with_who_asked(pol):
    led = SQLiteLedger()
    s = queue.Queue(led, lambda argv: (2, "no transcripts folder"), clock=lambda: T, tz=UTC)
    s.start([j for j in JOBS if j.name == "leaks"])
    held(led)
    queue.ask(pol, led, JOBS, "leaks", ANN, "Ann Smith", T)
    assert s.take("leaks") == "failed" and s.take("leaks") is None
    run = queue.runs(led)["leaks"]
    assert (run.state, run.exit, run.said, run.asked, run.streak) == ("failed", 2, "no transcripts folder", ANN, 1)
    assert queue.Run.read("leaks", run.mark()) == run


# --- Measure again: Run now on the baseline job (STK-4550) ----------------------------------------------------------
BASELINE = next(j for j in JOBS if j.name == "baseline")
WINDOW = "Baseline of 18 August 2026 to 16 November 2026 saved in /state/baseline.json, in place of the one recorded before."


class History:
    """`mand baseline` as the scheduler runs it, on a machine whose baseline is recorded: `--if-none` does nothing, as
    cli/report.py `cmd_baseline` says it, and `--replace` measures again, its last line naming the window."""

    def __init__(self) -> None:
        self.ran: list[list[str]] = []
        self.measured = 0

    def __call__(self, argv: list[str]) -> tuple[int, str]:
        self.ran.append(argv)
        if "--if-none" in argv:
            return 0, "A baseline is recorded already in /state/baseline.json. Nothing to measure."
        self.measured += 1
        return 0, f"Measuring 18 August 2026 to 16 November 2026 from the board and git.\n\n{WINDOW}"


def test_run_now_on_the_baseline_job_replaces_the_recorded_baseline_once_and_its_timed_runs_do_nothing(pol):
    """Reports' Measure again: the baseline job's timed runs keep `--if-none`, so once a baseline is recorded they do
    nothing; a person's Run now on it runs `mand baseline --replace` (core.schedule `Job.asked_run`), once on the next
    beat and never on the beats after, and the run it made stays on the ledger (core.queue `NOW_RAN`) with who asked
    and the window it measured, past the timed run that then replaces the job's mark."""
    led, now, history = SQLiteLedger(), [T], History()
    s = queue.Queue(led, history, clock=lambda: now[0], tz=UTC)
    s.start([BASELINE])
    assert s.tick() == {"baseline": "done"} and history.ran == [["mand", "baseline", "--if-none"]]
    assert history.measured == 0 and queue.ran_now(led) == {}         # recorded already: its time measures nothing
    held(led)
    now[0] = T + timedelta(minutes=20)
    queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", now[0])
    for _ in range(3):                                              # the next beat, and two beats after it
        now[0] += timedelta(minutes=1)
        s.tick()
    assert history.ran[1:] == [["mand", "baseline", "--replace"]] and history.measured == 1
    asked_at = T + timedelta(minutes=21)
    run, name = queue.ran_now(led)["baseline"]
    assert (run.asked, name, run.state, run.started) == (ANN, "Ann Smith", "done", asked_at)
    assert run.said.splitlines()[-1] == WINDOW                        # the window it measured, on the ledger
    now[0] = T + timedelta(hours=1)                                 # 10:00:30: its time, with --if-none again
    assert s.tick() == {"baseline": "done"} and history.ran[-1] == ["mand", "baseline", "--if-none"]
    assert history.measured == 1 and s.runs()["baseline"].asked == ""
    assert queue.ran_now(led)["baseline"] == (run, "Ann Smith")       # the timed run leaves who asked


def test_measure_again_is_refused_in_words_while_the_baseline_job_runs_or_for_a_person_with_no_right(pol):
    led = SQLiteLedger()
    held(led)
    with pytest.raises(queue.NoRight) as e:
        queue.ask(pol, led, JOBS, "baseline", CARA, "Cara Diaz", T)
    assert str(e.value) == ("Running a job now needs `release` in people.yml, and you hold none, so nothing was asked. "
                            "ann@wexby.test and bo may ask it.")
    started = T.replace(second=5)
    led.set_mark("schedule:baseline", queue.Run("baseline", started.replace(second=0), started).mark())     # running
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", T + timedelta(minutes=3))
    assert str(e.value) == ("baseline is running now: it started at 09:00 UTC and has not finished. Ask again once it "
                            "ends. Nothing was asked.")
    assert queue.asked(led) == {}


# --- Measure again on Mandately's stack: its baseline loop takes it (STK-4595) ----------------------------------------
def test_on_the_stack_a_run_now_on_the_baseline_job_is_asked_once_and_taken_once_by_its_loop(pol):
    """No scheduler holds the baseline job on the stack (core.schedule STACK_VERBS): the watch service's baseline loop
    says each minute that it runs (core.queue `TAKES`) and takes the Run now that waits (`take_stack`, `mand schedule
    --take` from deploy/entrypoint.sh). A fresh mark lets `ask` keep the word; the loop's next pass runs `mand baseline
    --replace` once, as the person who asked, and its passes after it run nothing."""
    led, now, history = SQLiteLedger(), [T], History()
    held(led, without_stack())                                      # Hatchet or the queue holds the others
    assert queue.take_stack(led, JOBS, history, lambda: now[0]) == {} and history.ran == []
    assert led.marks(queue.TAKES) == {f"{queue.TAKES}baseline": T.isoformat()}     # the baseline's only
    now[0] = T + timedelta(minutes=1)
    a = queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", now[0])
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, JOBS, "baseline", BO, "Bo Lind", now[0])
    assert str(e.value) == "Ann Smith asked baseline to run at 09:01 UTC. It runs once, on the scheduler's next beat. " \
                           "Nothing more was asked."
    passes = []
    for _ in range(3):                                              # the loop's next pass, and two passes after it
        now[0] += timedelta(minutes=1)
        passes.append(queue.take_stack(led, JOBS, history, lambda: now[0]))
    assert passes == [{"baseline": "done"}, {}, {}]
    assert history.ran == [["mand", "baseline", "--replace"]] and history.measured == 1
    run, name = queue.ran_now(led)["baseline"]
    assert (run.asked, name, run.state, run.started) == (a.by, "Ann Smith", "done", T + timedelta(minutes=2))
    assert run.said.splitlines()[-1] == WINDOW and queue.asked(led) == {}


def test_on_the_stack_a_run_now_on_the_baseline_job_is_refused_in_words_while_its_loop_is_stale_or_never_said(pol):
    led = SQLiteLedger()
    held(led, without_stack())
    with pytest.raises(queue.NotNow) as e:                          # no loop has said it runs
        queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", T)
    assert str(e.value) == ("Mandately's stack runs baseline in its own service, which takes a Run now only while it "
                            "runs. That service has not said it runs, so nothing was asked. It starts with the stack's "
                            "watch.")
    queue.take_stack(led, JOBS, History(), lambda: T)               # said at 09:00:30
    late = T + queue.TAKES_FRESH + timedelta(seconds=1)
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", late)
    assert str(e.value) == ("Mandately's stack runs baseline in its own service, which takes a Run now only while it "
                            "runs. That service last said it runs at 09:00 UTC, so nothing was asked. It may be busy "
                            "with a run, or stopped: ask again in a few minutes.")
    assert queue.asked(led) == {}
    assert queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", late - timedelta(seconds=2)).job == "baseline"


def test_on_the_stack_a_baseline_run_going_is_named_as_running_even_with_its_loop_stale(pol):
    """The loop says nothing while it runs the baseline, which can take minutes: the run's own mark names it."""
    led = SQLiteLedger()
    held(led, without_stack())
    led.set_mark("schedule:baseline", queue.Run("baseline", T, T).mark())                         # started, no finish
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", T + timedelta(hours=1))
    assert str(e.value).startswith("baseline is running now: it started at 09:00 UTC")


@pytest.mark.parametrize("job", ["watch", "dashboards"])
def test_on_the_stack_the_watch_and_the_dashboards_still_refuse_and_the_loop_never_takes_them(pol, job):
    led, ran = SQLiteLedger(), []
    held(led, without_stack())
    led.set_mark(f"{queue.TAKES}{job}", T.isoformat())              # even a mark said for it
    with pytest.raises(queue.NotNow) as e:
        queue.ask(pol, led, JOBS, job, ANN, "Ann Smith", T)
    assert str(e.value) == (f"Mandately's stack runs {job} in its own service, at its own time. No scheduler can tell "
                            "that service to run it now, so nothing was asked.")
    led.set_mark(f"{queue.ASKED}{job}", queue.Asked(job, ANN, "Ann Smith", T).mark())
    assert queue.take_stack(led, JOBS, lambda argv: ran.append(argv) or 0, lambda: T) == {} and ran == []
    assert job in queue.asked(led)                                  # left as it was


def test_the_stack_loop_leaves_a_baseline_job_a_scheduler_holds(pol):
    """Without the stack, the queue or Hatchet holds the baseline job and takes its Run now: the loop, were one running,
    says nothing for it and runs nothing, so it never runs twice."""
    led, ran = SQLiteLedger(), []
    held(led)
    queue.ask(pol, led, JOBS, "baseline", ANN, "Ann Smith", T)
    assert queue.take_stack(led, JOBS, lambda argv: ran.append(argv) or 0, lambda: T) == {} and ran == []
    assert led.marks(queue.TAKES) == {} and "baseline" in queue.asked(led)


# --- Hatchet's hand-off -----------------------------------------------------------------------------------------------
class HandOff(FakeWorkflow):
    """A workflow that keeps each run its beat hands it (`run_no_wait`), as Hatchet queues one."""

    def __init__(self, cfg: dict) -> None:
        super().__init__(cfg)
        self.handed = 0

    def run_no_wait(self, input=None, options=None):  # noqa: A002 - Hatchet's own names
        self.handed += 1


class HandOffHatchet(FakeHatchet):
    def workflow(self, **kw) -> HandOff:
        self.workflows.append(HandOff(kw))
        return self.workflows[-1]


SDK_HANDING = types.SimpleNamespace(**{**vars(SDK), "Hatchet": HandOffHatchet})


def hatchet_on(path, ran, now):
    s = HatchetScheduler(lambda: SQLiteLedger(path), lambda argv: ran.append(argv) or 0, sdk=SDK_HANDING,
                         clock=lambda: now[0])
    s.start(without_stack())
    by_name = {w.cfg["name"]: w for w in s.client.workflows}
    return s, by_name


def task_of(wf):
    (fn, _), = wf.tasks.values()
    return lambda: fn(None, None)


def test_hatchets_beat_hands_a_run_now_to_the_jobs_own_workflow_which_runs_it_once(pol, tmp_path):
    path, ran, now = tmp_path / "ledger.db", [], [T]
    led = SQLiteLedger(path)
    s, wf = hatchet_on(path, ran, now)
    beat, leaks = wf[BEAT], wf["mandately-leaks"]
    assert beat.cfg["on_crons"] == ["* * * * *"] and beat.cfg["concurrency"]["max_runs"] == 1
    task_of(leaks)()                                                # its cron at 09:00: on its time
    assert ran == [LEAKS]
    queue.hold(led, "hatchet", without_stack(), T - timedelta(hours=1))
    assert task_of(beat)() == {"handed": []} and leaks.handed == 0  # nothing asked: nothing handed
    now[0] = T + timedelta(minutes=20)
    queue.ask(pol, led, without_stack(), "leaks", BO, "Bo Lind", now[0])
    assert task_of(beat)() == {"handed": ["leaks"]}
    assert task_of(beat)() == {"handed": ["leaks"]}                 # two beats before Hatchet ran the first hand-off
    assert leaks.handed == 2
    got = []
    for _ in range(leaks.handed):                                   # Hatchet runs each, one at a time, on a thread
        t = threading.Thread(target=lambda: got.append(task_of(leaks)()))
        t.start()
        t.join()
    assert got == [{"outcome": "done"}, {"outcome": "skipped"}] and ran == [LEAKS, LEAKS]
    assert (s.runs()["leaks"].asked, s.runs()["leaks"].due) == (BO, now[0])
    assert task_of(beat)() == {"handed": []} and queue.asked(led) == {}
    queue.heal(led, "finding:orphan_boxes:found:b", "box_down", LEAKS, "orphan_boxes", "mandately", now[0])
    assert task_of(beat)() == {"handed": [], "heals": {"finding:orphan_boxes:found:b": "done"}}    # a heal's command
    assert ran == [LEAKS, LEAKS, LEAKS] and task_of(beat)() == {"handed": []}                       # runs on the beat, once


def test_a_hand_off_hatchet_cancels_leaves_the_word_for_the_next_beat_and_an_ending_worker_hands_nothing(pol, tmp_path):
    path, ran, now = tmp_path / "ledger.db", [], [T]
    led = SQLiteLedger(path)
    s, wf = hatchet_on(path, ran, now)
    queue.hold(led, "hatchet", without_stack(), T - timedelta(hours=1))
    queue.ask(pol, led, without_stack(), "skills", ANN, "Ann Smith", T)
    assert task_of(wf[BEAT])()["handed"] == ["skills"]              # Hatchet cancels it: a skills run was going
    assert task_of(wf[BEAT])()["handed"] == ["skills"] and ran == []
    s.stopping = "schedule.yml changed on main"
    assert task_of(wf[BEAT])() == {"handed": []} and wf["mandately-skills"].handed == 2
    assert task_of(wf["mandately-skills"])() == {"outcome": "stopping"} and ran == []
    assert set(queue.asked(led)) == {"skills"}                      # the worker that starts next takes it


def test_hatchet_takes_a_run_now_on_the_baseline_job_with_replace_and_its_cron_keeps_if_none(pol, tmp_path):
    """Without Mandately's stack, the Hatchet worker holds the baseline job: its cron runs `--if-none`, and the run
    its beat hands it for a Run now `--replace`, once."""
    path, now, history = tmp_path / "ledger.db", [T], History()
    led = SQLiteLedger(path)
    s = HatchetScheduler(lambda: SQLiteLedger(path), history, sdk=SDK_HANDING, clock=lambda: now[0])
    s.start([BASELINE])
    wf = {w.cfg["name"]: w for w in s.client.workflows}
    task_of(wf["mandately-baseline"])()                             # its cron at 09:00
    queue.hold(led, "hatchet", [BASELINE], T - timedelta(hours=1))
    now[0] = T + timedelta(minutes=20)
    queue.ask(pol, led, JOBS, "baseline", BO, "Bo Lind", now[0])
    assert task_of(wf[BEAT])() == {"handed": ["baseline"]}
    for _ in range(wf["mandately-baseline"].handed + 1):            # the hand-off, then a run with nothing asked
        task_of(wf["mandately-baseline"])()
    assert history.ran == [["mand", "baseline", "--if-none"], ["mand", "baseline", "--replace"]]
    assert queue.ran_now(led)["baseline"][0].asked == BO and queue.asked(led) == {}


# --- the page's call: POST /api/jobs/<name>/run ---------------------------------------------------------------------
@pytest.fixture
def stack(repo, tmp_path, multica):  # noqa: F811 - test_signin's fixtures
    from mandately.cli import admin
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    held(led, without_stack())
    led.db.close()
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger = state / "ledger.db"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def test_run_now_on_the_page_is_kept_as_the_signed_in_person_and_the_next_beat_runs_it_once(stack, multica):
    h, _ = sign_in(stack, "tok-bo")
    status, _, data = call(stack, "POST", "/api/jobs/leaks/run", {}, headers=h)
    assert status == 200 and (data["job"], data["by"], data["name"]) == ("leaks", BO, "Bo Lind"), data
    assert set(multica.calls) <= {"/api/me", "/api/workspaces"}     # nothing posted on the board
    led = SQLiteLedger(stack.ledger)
    try:
        assert queue.asked(led)["leaks"].by == BO
        status, _, data = call(stack, "POST", "/api/jobs/leaks/run", {}, headers=h)
        assert status == 409 and data["error"].startswith("Bo Lind asked leaks to run at ")
        ran = []
        s = queue.Queue(led, lambda argv: ran.append(argv) or 0, tz=UTC)
        s.start(without_stack())
        s.tick()
        s.tick()
        assert ran.count(LEAKS) == 1 and queue.runs(led)["leaks"].asked == BO
    finally:
        led.db.close()


@pytest.mark.parametrize("token, job, status, says", [
    ("tok-cara", "leaks", 403, "Running a job now needs `release` in people.yml, and you hold none, so nothing was "
                               "asked. ann@wexby.test and bo may ask it."),
    ("tok-ann", "watch", 409, "Mandately's stack runs watch in its own service, at its own time. No scheduler can tell "
                              "that service to run it now, so nothing was asked."),
    ("tok-ann", "no%20such", 409, "no such is no job in schedule.yml, so nothing was asked."),
])
def test_run_now_on_the_page_is_refused_in_words_and_keeps_nothing(stack, token, job, status, says):
    h, _ = sign_in(stack, token)
    got, _, data = call(stack, "POST", f"/api/jobs/{job}/run", {}, headers=h)
    assert (got, data) == (status, {"error": says})
    led = SQLiteLedger(stack.ledger)
    try:
        assert queue.asked(led) == {}
    finally:
        led.db.close()


def test_run_now_needs_a_sign_in(stack):
    got, _, _ = call(stack, "POST", "/api/jobs/leaks/run", {})
    assert got in (401, 403)
