# SPDX-License-Identifier: BUSL-1.1
"""The default scheduler: the schedule's jobs (core.schedule) run on this machine, each job's last run kept on the
ledger. It needs nothing installed beyond Mandately, and it fulfils the `Scheduler` contract (adapters/base.py) that
Hatchet's scheduler (adapters/hatchet.py) fulfils too.

Every scheduler runs a job through `fire`, which keeps the job's last run as the ledger mark `schedule:<job>`: the due
time it ran for, when it started, when it finished, its exit code and the last lines it printed (`said`, with anything
shaped like a secret taken out), and since when its runs have not been done (`failing`, with how many in a row). The
control plane this is carried over from kept each run as a row with its output's tail (its host/schedule header,
`cp.pass_log`), and told a step that failed every pass for 30 minutes; core.notify tells the same from this mark. A
mark is written before the command starts and again when it ends, so:
- a job never runs twice for one due time: a due time at or before the mark's is skipped, whatever happened to it;
- a run left half-done (its process stopped mid-run) keeps a mark with no finish, which `runs` shows as unfinished;
- a job that has never run runs on the first pass, then on its cadence; after a gap (the machine was off), the latest
  due time it missed runs once.

A job's exit code says how its run went: 0 is done; the code its schedule.yml row names under `empty` says it ran and
had nothing to do though it should have (a missing settings file, nothing to check); any other is a failure.

A job with `outside: true` also has a timer of its own, outside the scheduler (`mand schedule --only <job>`, installed
by `mand schedule install`): it goes through `fire` like any other run, half a minute after each due time, so it does
nothing when the scheduler ran the job, and runs it when the scheduler has stopped. So the pass that tells a stopped
scheduler does not stop with it. `seen` keeps when each runnable job was first in the schedule (`scheduled:<job>`), so a job that has never run is
told once its first due time has passed, as the control plane's rule counted from when a step entered its schedule.

A run that failed, or had nothing to do, is run again for the same due time only when a person asks (`again`, `mand
schedule --only <job> --again`, STK-3765 item 5): its new run replaces the record, so a job fixed by hand reads done.

Run now (STK-4491): a person who holds `release` (as the schedule's levers, core.control RIGHT) asks one job to run
once, outside its time, from the stack's page (`POST /api/jobs/<name>/run`, cli/admin.py), with no `mand schedule` in a
terminal. `ask` keeps the word on the ledger as the mark `run-now:<job>` ({by, name, at}), as the page keeps any word
as the person (core.words, UI5 and UI12), and refuses in words, keeping nothing: a person without the right (naming who
holds it), an agent's account, a job the schedule lacks, one with no command yet (`later`) or done by another job's
pass (`with`), one Mandately's stack runs in its own services (core.schedule STACK_VERBS, which the scheduler then
leaves out), which no scheduler can tell, but for a job whose service takes a Run now itself (core.schedule
`stack_takes`: the baseline's) while it says it runs, one no running scheduler holds (timers run each job at its time,
or the scheduler started before the job was there), one running now (its last run unfinished), and one already asked. The
scheduler that runs the job takes it on its next beat (`take`: the queue's tick, Hatchet's minute beat that hands it to
the job's own workflow): it drops the mark before the run, so a second beat finds nothing and the job runs once, never
twice, and runs it through `fire` for the time it is taken, as any run of the job, with who asked on its mark
(`Run.asked`). Its due time is then, so the time it last fell due counts as run and the next one runs as before: a job
asked a minute before its time runs once, not twice. A Run now runs the job's `asked_run` (core.schedule): its own
command, but the baseline job's (`unless: recorded`), whose timed runs keep `--if-none` and so do nothing once a
baseline is recorded, measures again and replaces it (`mand baseline --replace`: Reports' Measure again, STK-4550). The
run a Run now made is kept apart too (`NOW_RAN`, `ran_now`), with who asked by name, so a timed run after it, which
replaces the job's mark, never takes who asked off the ledger: the baseline's last lines name the window it measured.

Stop this run (STK-4762), Run now's twin: a person who holds the same right ends one job's run that is going, or one
left half-done, from the stack's page (`POST /api/jobs/<name>/stop`, cli/admin.py). It is never the board's `stop`
lever (core.control), which stops all work until `resume`. `stop_run` keeps the word as the mark `stop-run:<job>`
({by, name, at}) and refuses in words, keeping nothing: an agent's account, a person without the right (naming who
holds it), a job the schedule lacks, one Mandately's stack runs in its own service (core.schedule STACK_VERBS), whose
runs no scheduler can end, one whose last run is not unfinished, and one already asked to stop. `fire` runs a job's
command on a thread of its own and watches it from the caller's: every `STOP_POLL` seconds it looks for the word, and
every `ALIVE_EVERY` it keeps the mark `running:<job>` (`ALIVE`) to say the run is going. The scheduler holding the run
takes the word once, dropping its mark before acting, and ends the command through its runner (`run.stop(job)`, which
cli/schedule.py `job_runner` gives): the queue's run and a timer's (`mand schedule --only`) take it from the ledger in
that watch, and Hatchet's minute beat takes it, hands it to the run going on its worker and asks Hatchet to cancel
that workflow run (adapters/hatchet.py). A word asked before the run started is for an earlier run, and is dropped
without acting. The run then reads `stopped`, with who asked (`Run.stopped`), and keeps the runs in a row that were not
done as they were: a stopped run is never a failed one. A run whose `running:` mark and start are both older than
`ALIVE_FRESH` has no scheduler holding it (it was left half-done): `stop_run` closes it as stopped at once, so a stuck
job reads stopped, never running forever.

A job's command runs in a session of its own (cli/schedule.py `job_runner`), so the terminal's signals never reach it:
a scheduler running `fire` in the foreground (the queue's loop, `mand schedule --only` and `--take`) runs inside
`ending`, which takes SIGHUP (`tmux kill-session`, a closed terminal) and SIGTERM (`kill`) as Ctrl-C (`Ended`), so the
run's watch ends the command's group on the way out and the run stays half-done, never a command left running to
overlap the job's next run.

On Mandately's stack the baseline job is the stack's own (STACK_VERBS), so no scheduler holds it, and the watch
service's baseline loop takes a Run now on it instead (deploy/entrypoint.sh, `mand schedule --take`, `take_stack`,
STK-4595): each minute it keeps the mark `TAKES` (`stack:takes:<job>`, the time it last said it runs) and takes the
word that waits as `take` does, once, with who asked on its run. `ask` keeps a Run now on that job only while the mark
is fresh (`TAKES_FRESH`), and refuses it in words when the service is stopped, or busy for longer than that: the watch
and the dashboards, whose services take none, are refused as before. A job a scheduler holds is that scheduler's to
take, so the loop leaves it.

A scheduler that keeps running (the queue in a terminal or tmux, the Hatchet worker) reads the schedule once, when it
starts, so it keeps the mark `HELD` of the jobs it runs, each with its cron and command (`held`). core.health
`failed_jobs` names a job the schedule has and that mark lacks or holds as it was (STK-4126: `buffer-daily` was merged
while the worker ran, and never ran).

A heal's command (core.heals `run`, STK-4665) runs here too, never in an agent's container: `heal` keeps the command
a heals.yml row asked for, as the mark `heal-run:<finding row>` ({command, words, kind, by, at}; `as`, the doctor's
own run, which runs through core.doctor with the doctor's key, STK-4666), and the scheduler takes
it on its next beat (`take_heals`: the queue's tick, Hatchet's minute beat, or, with no scheduler that keeps running,
the stack's service that takes a Run now, `take_stack`), dropping the mark before the run, so it runs once. It runs the
words as written, in the rules' checkout with no shell, as a job's command runs, and keeps how it ended as the mark
`heal-ran:<finding row>` (the started and finished times, the exit code and the last lines it printed), which the watch's
next pass records on the finding's row and drops (core.heals `settle`).

Marks sit beside the cursors, never a row, so no report counts them. The queue runs one job at a time, in the
schedule's order; run one queue per ledger (`mand schedule` holds a lock for it).
"""
from __future__ import annotations

import json
import shlex
import signal
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Callable, Iterator, Sequence

from mandately.core.schedule import Job, cron, last_due, seconds

MARK = "schedule:"
SEEN = "scheduled:"                 # when a runnable job was first in the schedule: `seen`
ASKED = "run-now:"                  # a person's Run now that waits for the scheduler's next beat: run-now:<job> -> its
#                                     JSON {by, name, at} (`ask`, `take`); never under MARK, whose marks are runs
NOW_RAN = "ran-now:"                # the last run a person's Run now made of each job, kept past the timed runs that
#                                     replace its MARK: ran-now:<job> -> that run's mark with who asked by name (`take`)
TAKES = "stack:takes:"              # when the stack's service last said it takes a Run now on a job it runs:
#                                     stack:takes:<job> -> that time, ISO (`take_stack`); never under MARK
TAKES_FRESH = timedelta(minutes=5)  # the service says it each minute; older than this, it is stopped or busy, and
#                                     `ask` refuses a Run now on its job as it refuses any job the stack runs
HELD = "scheduler:held"             # the jobs a running scheduler read when it started: {by, at, jobs: {job: its cron and
#                                     command}}, as JSON (`held`); never under MARK, whose marks are runs
HEAL, HEALED = "heal-run:", "heal-ran:"     # a heal's command to run, and how its run ended, by finding row (`heal`)
STOP_RUN = "stop-run:"              # a person's Stop this run that waits for the scheduler holding the job's run:
#                                     stop-run:<job> -> its JSON {by, name, at} (`stop_run`); never the board's `stop`
ALIVE = "running:"                  # when a job's run going now last said so: running:<job> -> that time, ISO (`fire`)
ALIVE_EVERY = 60.0                  # seconds between those marks while a run goes
ALIVE_FRESH = timedelta(minutes=3)  # a run with no such mark, nor a start, as recent as this is left half-done
STOP_POLL = 5.0                     # seconds between a going run's looks for a Stop this run
STOP_GRACE = 10.0                   # seconds a stopped command has to end before it is killed, and its run waited for
STATES = ("done", "failed", "empty", "unfinished", "stopped")
OUTCOMES = ("done", "failed", "empty", "skipped", "stopped")
SAID_LINES, SAID_MOST = 5, 600      # the last lines of a run's output the mark keeps, and their most characters


@dataclass(frozen=True)
class Run:
    """A job's last run, as its ledger mark keeps it."""
    job: str
    due: datetime                   # the due time it ran for
    started: datetime
    finished: datetime | None = None
    exit: int | None = None         # the command's exit code; None until it finished
    empty: bool = False             # the exit code is the one the job's row names: it had nothing to do, and should have
    said: str = ""                  # the last lines the run printed, secrets taken out
    failing: datetime | None = None     # when the first of the runs in a row that were not done finished
    streak: int = 0                 # how many runs in a row were not done, this one included
    asked: str = ""                 # the person whose Run now this run was, by their id on the board; "" on its time
    stopped: str = ""               # the person whose Stop this run ended it, by their id on the board; "" otherwise

    @property
    def state(self) -> str:
        """done, failed, empty, stopped (a person ended it), or unfinished: started and not finished, so still running
        or left half-done."""
        if self.finished is None:
            return "unfinished"
        if self.stopped:
            return "stopped"
        return "done" if self.exit == 0 else "empty" if self.empty else "failed"

    def mark(self) -> str:
        d = {"due": self.due.isoformat(), "started": self.started.isoformat(),
             "finished": self.finished.isoformat() if self.finished else None, "exit": self.exit}
        if self.empty:
            d["empty"] = True
        if self.said:
            d["said"] = self.said
        if self.failing is not None:
            d.update(failing=self.failing.isoformat(), streak=self.streak)
        if self.asked:
            d["asked"] = self.asked
        if self.stopped:
            d["stopped"] = self.stopped
        return json.dumps(d, sort_keys=True)

    @classmethod
    def read(cls, job: str, value: str) -> Run:
        d = json.loads(value)
        return cls(job, datetime.fromisoformat(d["due"]), datetime.fromisoformat(d["started"]),
                   datetime.fromisoformat(d["finished"]) if d.get("finished") else None, d.get("exit"),
                   bool(d.get("empty")), str(d.get("said") or ""),
                   datetime.fromisoformat(d["failing"]) if d.get("failing") else None, int(d.get("streak") or 0),
                   str(d.get("asked") or ""), str(d.get("stopped") or ""))


def _open(ledger):
    """A ledger, or a function that opens one: a scheduler that runs jobs on other threads (Hatchet) opens its own
    there, since a SQLite connection stays on the thread that made it."""
    return ledger if callable(getattr(ledger, "marks", None)) else ledger()


def runs(ledger) -> dict[str, Run]:
    """Each job's last run, by job name."""
    return {name.removeprefix(MARK): Run.read(name.removeprefix(MARK), v)
            for name, v in _open(ledger).marks(MARK).items()}


def fire(ledger, job: Job, due: datetime, run: Callable[[list[str]], int],
         clock: Callable[[], datetime], again: bool = False, asked: str = "",
         halt: Callable[[], Asked | None] | None = None) -> str:
    """Run `job`'s command once for `due`, unless a run for that due time or a later one is on the ledger: "done",
    "failed" (a non-zero exit, or a command that could not start), "empty" (the exit code the job's row names),
    "stopped" (a person's Stop this run ended it) or "skipped". With `again`, a last run for that due time that failed
    or had nothing to do is run once more, and its record replaced. `run` returns the exit code, or the code and the last
    lines the command printed; one made for a job (`run.for_job(name)`) knows whose run it is, and `run.stop(name)`, where
    the runner has it, ends that run's command. `asked`: the person whose Run now this is (`take`), on its mark. `halt`:
    where the run hears a Stop this run (default: the ledger's `STOP_RUN` mark, taken once; Hatchet's beat hands its
    own)."""
    led = _open(ledger)
    due = due.astimezone(timezone.utc)
    raw = led.marks(f"{MARK}{job.name}").get(f"{MARK}{job.name}")
    prev = Run.read(job.name, raw) if raw is not None else None
    if prev is not None and prev.due >= due and not (again and prev.due == due and prev.state in ("failed", "empty")):
        return "skipped"
    # the runs in a row that were not done are the last mark's; a run left half-done keeps them as they were
    began = Run(job.name, due, clock(), failing=prev.failing if prev else None, streak=prev.streak if prev else 0,
                asked=asked)
    led.set_mark(f"{MARK}{job.name}", began.mark())
    named = getattr(run, "for_job", None)
    code, said, stop = _watched(led, job.name, began.started, (named(job.name) if named else run),
                                shlex.split(job.run), getattr(run, "stop", None), halt, clock)
    finished = clock()
    if stop is not None:                # a person ended it: never counted as a run that was not done
        ended = replace(began, finished=finished, exit=code, said=tail(said), stopped=stop.by)
    else:
        ended = Run(job.name, due, began.started, finished, code, empty=code != 0 and code == job.empty,
                    said=tail(said), failing=None if code == 0 else began.failing or finished,
                    streak=0 if code == 0 else began.streak + 1, asked=asked)
    led.set_mark(f"{MARK}{job.name}", ended.mark())
    return ended.state


def _watched(led, job: str, started: datetime, go: Callable[[list[str]], int], argv: list[str],
             end: Callable[[str], None] | None, halt: Callable[[], Asked | None] | None,
             clock: Callable[[], datetime]) -> tuple[int | None, str, Asked | None]:
    """Run `go(argv)` on a thread of its own while this one watches it (the ledger stays on the thread that opened it):
    every STOP_POLL seconds it looks for a Stop this run (`halt`, by default `took` of the job's `STOP_RUN` mark) and,
    hearing one asked since the run `started`, ends the command (`end(job)`) and waits STOP_GRACE for it; every
    ALIVE_EVERY it keeps `ALIVE`. (exit code, what it printed, the Stop that ended it or None). A command still going
    STOP_GRACE after its end (a process of its own that keeps the output open) is left, with no exit code."""
    got, done = {}, threading.Event()       # an Event, never Thread.join: in Python 3.11 a signal raised in a join leaves
    #                                         the thread read as ended (`is_alive` False) while it runs on

    def work() -> None:
        try:
            out = go(argv)
            got["out"] = (int(out[0]), str(out[1] or "")) if isinstance(out, tuple) else (int(out), "")
        except BaseException as e:  # noqa: BLE001 - handed back to the watching thread, which raises what it must
            got["error"] = e
        finally:
            done.set()
    threading.Thread(target=work, name=f"mandately-{job}", daemon=True).start()
    halt = halt or (lambda: took(led, STOP_RUN, job))
    stop, alive, said_at = None, False, time.monotonic()
    try:
        while True:
            done.wait(STOP_POLL if stop is None else STOP_GRACE)
            if done.is_set() or stop is not None:
                break
            if end is not None:
                heard = halt()
                if heard is not None and heard.at >= started:   # one asked before this run began was for an earlier one
                    stop = heard
                    end(job)
                    continue
            if time.monotonic() - said_at >= ALIVE_EVERY:
                led.set_mark(f"{ALIVE}{job}", clock().astimezone(timezone.utc).isoformat())
                alive, said_at = True, time.monotonic()
    except BaseException:
        if end is not None and not done.is_set():
            end(job)                    # the scheduler is ending (Ctrl-C, `Ended`): the command, in its own session, with it
        raise
    if alive:
        led.set_mark(f"{ALIVE}{job}", None)
    error = got.get("error")
    if error is not None and not isinstance(error, Exception):
        raise error                     # the process is ending (Ctrl-C): the run stays half-done
    if error is not None:               # a command that cannot start is a failed run, never a stopped scheduler
        return 127, f"The command could not start: {error}", stop
    code, said = got.get("out", (None, ""))
    return code, said, stop


class Ended(KeyboardInterrupt):
    """SIGHUP or SIGTERM, taken as Ctrl-C by a scheduler running `fire` in the foreground (`ending`)."""


@contextmanager
def ending(signals: Sequence[int] = (signal.SIGHUP, signal.SIGTERM)) -> Iterator[None]:
    """Take `signals` as Ctrl-C while inside: each raises `Ended` in the main thread, which `fire`'s watch ends the
    running command's group on, as on Ctrl-C (a command in a session of its own hears neither), and which a scheduler's
    Ctrl-C path then takes. The handlers before are put back after. Off the main thread, where Python sets no handler,
    nothing changes."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def ended(signum, frame) -> None:
        raise Ended(signal.Signals(signum).name)
    before = {s: signal.signal(s, ended) for s in signals}
    try:
        yield
    finally:
        for s, handler in before.items():
            signal.signal(s, handler)


def tail(text: str) -> str:
    """The last lines of a run's output, as the mark keeps them: SAID_LINES lines, SAID_MOST characters, with anything
    shaped like a secret taken out (evidence.redact)."""
    from mandately.evidence import redact
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()][-SAID_LINES:]
    return redact.text("\n".join(lines)[-SAID_MOST:])[0]


def shape(job: Job) -> str:
    """What a scheduler holds of a job once it started: its cron and its command. A change to either needs it started
    again."""
    return f"{cron(job)} {job.run}"


def hold(ledger, by: str, jobs: Sequence[Job], now: datetime, restarts: bool = False) -> None:
    """Keep the jobs a scheduler that keeps running (`by`: queue or hatchet) read as it started (`HELD`), and whether it
    starts again by itself when the schedule changes (`restarts`: the Hatchet worker as a service)."""
    _open(ledger).set_mark(HELD, json.dumps({"by": by, "at": now.isoformat(), "restarts": restarts,
                                             "jobs": {j.name: shape(j) for j in runnable(jobs)}}, sort_keys=True))


def forget(ledger) -> None:
    """No scheduler that keeps running runs here now (it was removed, or timers run each job): drop `HELD`."""
    _open(ledger).set_mark(HELD, None)


def held(ledger) -> dict | None:
    """The jobs the running scheduler read as it started: {by, at (a datetime), restarts, jobs: {job: shape}}; None
    when no scheduler that keeps running kept them (timers run each job as the schedule is then)."""
    raw = _open(ledger).marks(HELD).get(HELD)
    try:
        d = json.loads(raw) if raw else None
        return {**d, "at": datetime.fromisoformat(d["at"])} if d and isinstance(d.get("jobs"), dict) else None
    except (ValueError, KeyError, TypeError):
        return None


def unheld(jobs: Sequence[Job], kept: dict | None) -> dict[str, str]:
    """{job: `new` or `changed`}: the runnable jobs of `jobs` that the running scheduler (`kept`, `held`) lacks, or holds
    with another cron or command; {} when no scheduler kept its jobs."""
    if not kept:
        return {}
    have = kept["jobs"]
    return {j.name: "new" if j.name not in have else "changed" for j in runnable(jobs) if have.get(j.name) != shape(j)}


def runnable(jobs: Sequence[Job]) -> list[Job]:
    """The jobs a scheduler runs, in the schedule's order: never a `later` job (no command yet) or a `with` job (its
    host's pass does it)."""
    return [j for j in jobs if j.runnable]


def seen(ledger, jobs: Sequence[Job], now: datetime) -> dict[str, datetime]:
    """Keep when each job with a command was first in the schedule, and return it by job: the mark `scheduled:<job>`,
    set the first time a pass sees the job and dropped when the schedule no longer names it. A job that has never run
    counts as late from there (core.notify, core.health)."""
    led = _open(ledger)
    kept = {k.removeprefix(SEEN): v for k, v in led.marks(SEEN).items()}
    names = [j.name for j in jobs if j.runnable]
    out = {}
    for name in names:
        try:
            out[name] = datetime.fromisoformat(kept[name])
        except (KeyError, ValueError):
            out[name] = now
            led.set_mark(f"{SEEN}{name}", now.isoformat())
    for name in kept.keys() - set(names):
        led.set_mark(f"{SEEN}{name}", None)
    return out


def first_seen(ledger) -> dict[str, datetime]:
    """When each job was first in the schedule, as `seen` kept it; a job no pass has seen yet is not there."""
    out = {}
    for name, raw in _open(ledger).marks(SEEN).items():
        try:
            out[name.removeprefix(SEEN)] = datetime.fromisoformat(raw)
        except ValueError:
            continue
    return out


class NotNow(ValueError):
    """A Run now or a Stop this run the page does not keep, in the words it shows: nothing was asked."""


class NoRight(NotNow):
    """A Run now or a Stop this run from someone who holds no `release`: the words name who holds it."""


@dataclass(frozen=True)
class Asked:
    """A person's Run now or Stop this run on one job, as its mark keeps it until the scheduler takes it."""
    job: str
    by: str                         # the person's id on the board: their Multica email
    name: str
    at: datetime

    def mark(self) -> str:
        return json.dumps({"by": self.by, "name": self.name, "at": self.at.isoformat()}, sort_keys=True)

    @classmethod
    def read(cls, job: str, value: str) -> Asked:
        d = json.loads(value)
        return cls(job, str(d["by"]), str(d.get("name") or d["by"]), datetime.fromisoformat(d["at"]))


def asked(ledger, prefix: str = ASKED) -> dict[str, Asked]:
    """Each Run now (or, with `prefix` STOP_RUN, each Stop this run: `stops`) that waits for the scheduler's next beat,
    by job; a mark no one could act on is dropped."""
    led, out = _open(ledger), {}
    for name, raw in led.marks(prefix).items():
        try:
            out[name.removeprefix(prefix)] = Asked.read(name.removeprefix(prefix), raw)
        except (ValueError, KeyError, TypeError):
            led.set_mark(name, None)
    return out


def stops(ledger) -> dict[str, Asked]:
    """Each Stop this run that waits for the scheduler holding the job's run, by job."""
    return asked(ledger, STOP_RUN)


def took(ledger, prefix: str, job: str) -> Asked | None:
    """The word under `prefix` (ASKED or STOP_RUN) that waits on `job`, taken: its mark dropped before anyone acts on it,
    so a second beat finds nothing. None when none waits, or its mark cannot be read."""
    led = _open(ledger)
    raw = led.marks(f"{prefix}{job}").get(f"{prefix}{job}")
    if raw is None:
        return None
    led.set_mark(f"{prefix}{job}", None)
    try:
        return Asked.read(job, raw)
    except (ValueError, KeyError, TypeError):
        return None


def _hm(at: datetime) -> str:
    return f"{at.astimezone(timezone.utc):%H:%M} UTC"


def _may(policy, right: str) -> str:
    """Who holds `right`, as a refusal names them: the owner's at least, as people.yml names one."""
    held_by = policy.holders(right)
    return f"{', '.join(held_by[:-1])} and {held_by[-1]}" if len(held_by) > 1 else held_by[0]


def ask(policy, ledger, jobs: Sequence[Job], job: str, actor: str, name: str, now: datetime) -> Asked:
    """Keep `actor`'s Run now on `job` (`actor`: their id on the board, `name` as Multica names them) for the
    scheduler's next beat, or NotNow in the page's words, keeping nothing (each refusal: the module's docstring)."""
    from mandately.core import control
    from mandately.core.schedule import is_mand, stack_job, stack_takes
    who = policy.person(actor)
    if policy.is_agent(who):
        raise NotNow(f"{who} is an agent's account. Only a person asks a job to run now.")
    if not policy.has_role(who, control.RIGHT):
        raise NoRight(f"Running a job now needs `{control.RIGHT}` in people.yml, and you hold none, so nothing was "
                      f"asked. {_may(policy, control.RIGHT)} may ask it.")
    found = next((j for j in jobs if j.name == job), None)
    if found is None:
        raise NotNow(f"{job} is no job in schedule.yml, so nothing was asked.")
    if found.later:
        raise NotNow(f"{job} has no command yet: {found.later} builds it. Nothing was asked.")
    if found.with_:
        raise NotNow(f"{job} is a step of the {found.with_} job's pass, which does it at that job's time. It never "
                     "runs alone, so nothing was asked.")
    kept = held(ledger)
    holds = kept is not None and job in kept["jobs"]
    last = runs(ledger).get(job)
    running = last is not None and last.state == "unfinished"
    if not holds and is_mand(found.run) and stack_job(found.run):     # the scheduler leaves it to the stack's service
        if not stack_takes(found.run):
            raise NotNow(f"Mandately's stack runs {job} in its own service, at its own time. No scheduler can tell "
                         "that service to run it now, so nothing was asked.")
        said = _said(ledger, job)
        if not running and (said is None or now - said > TAKES_FRESH):
            raise NotNow(f"Mandately's stack runs {job} in its own service, which takes a Run now only while it runs. "
                         + ("That service has not said it runs, so nothing was asked. It starts with the stack's "
                            "watch." if said is None else
                            f"That service last said it runs at {_hm(said)}, so nothing was asked. It may be busy "
                            "with a run, or stopped: ask again in a few minutes."))
    elif kept is None:
        raise NotNow(f"No scheduler keeps running here to take it: {job} runs from a timer of its own, at its time. "
                     "Nothing was asked. `mand schedule install --with hatchet` or `mand schedule install --tmux` "
                     "keeps one running.")
    elif not holds:
        raise NotNow(f"The scheduler running here started before {job} was in the schedule, so it cannot run it yet. "
                     "It reads the schedule again when it starts. Nothing was asked.")
    if running:
        raise NotNow(f"{job} is running now: it started at {_hm(last.started)} and has not finished. Ask again once "
                     "it ends. Nothing was asked.")
    waiting = asked(ledger).get(job)
    if waiting is not None:
        raise NotNow(f"{waiting.name} asked {job} to run at {_hm(waiting.at)}. It runs once, on the scheduler's next "
                     "beat. Nothing more was asked.")
    a = Asked(job, actor, name or actor, now.astimezone(timezone.utc))
    _open(ledger).set_mark(f"{ASKED}{job}", a.mark())
    return a


def stop_run(policy, ledger, jobs: Sequence[Job], job: str, actor: str, name: str,
             now: datetime) -> tuple[Asked, bool]:
    """Keep `actor`'s Stop this run on `job` for the scheduler holding its run (`actor`: their id on the board, `name` as
    Multica names them): (the word, False); or, for a run left half-done that no scheduler holds (`_gone`), close it as
    stopped at once: (the word, True). NotNow in the page's words, keeping nothing (each refusal: the module's
    docstring). Never the board's `stop` lever, which stops all work."""
    from mandately.core import control
    from mandately.core.schedule import is_mand, stack_job
    who = policy.person(actor)
    if policy.is_agent(who):
        raise NotNow(f"{who} is an agent's account. Only a person stops a job's run.")
    if not policy.has_role(who, control.RIGHT):
        raise NoRight(f"Stopping a job's run needs `{control.RIGHT}` in people.yml, and you hold none, so nothing was "
                      f"stopped. {_may(policy, control.RIGHT)} may stop it.")
    found = next((j for j in jobs if j.name == job), None)
    if found is None:
        raise NotNow(f"{job} is no job in schedule.yml, so nothing was stopped.")
    kept = held(ledger)
    if found.runnable and is_mand(found.run) and stack_job(found.run) and not (kept and job in kept["jobs"]):
        raise NotNow(f"Mandately's stack runs {job} in its own service. No scheduler can end that service's runs, so "
                     "nothing was stopped.")
    led, last = _open(ledger), runs(ledger).get(job)
    waiting = stops(ledger).get(job)
    if last is None or last.state != "unfinished":
        if waiting is not None:         # asked of a run that ended before its scheduler looked: nothing to stop
            led.set_mark(f"{STOP_RUN}{job}", None)
        raise NotNow(f"{job} is not running, so nothing was stopped.")
    a = Asked(job, actor, name or actor, now.astimezone(timezone.utc))
    if _gone(led, last, now):
        led.set_mark(f"{MARK}{job}", replace(last, finished=a.at, stopped=actor).mark())
        led.set_mark(f"{STOP_RUN}{job}", None)
        return a, True
    if waiting is not None and waiting.at >= last.started:
        raise NotNow(f"{waiting.name} asked at {_hm(waiting.at)} to stop {job}'s run. It stops on the scheduler's "
                     "next beat. Nothing more was asked.")
    led.set_mark(f"{STOP_RUN}{job}", a.mark())
    return a, False


def _gone(ledger, run: Run, now: datetime) -> bool:
    """Whether `run`, unfinished, has no scheduler holding it: neither its start nor its last `ALIVE` mark is as recent
    as ALIVE_FRESH, so the process that ran it stopped mid-run."""
    raw = _open(ledger).marks(f"{ALIVE}{run.job}").get(f"{ALIVE}{run.job}")
    try:
        said = datetime.fromisoformat(raw) if raw else run.started
    except ValueError:
        said = run.started
    return now - max(said, run.started) > ALIVE_FRESH


def take(ledger, job: Job, run: Callable[[list[str]], int], clock: Callable[[], datetime],
         halt: Callable[[], Asked | None] | None = None) -> tuple[datetime, str] | None:
    """The Run now that waits on `job`, run once now (`fire` for the time it is taken, who asked on its mark, its
    `asked_run`, `halt` as `fire` takes it): (that time, its outcome), or None when none waits. The mark is dropped
    before the run, so a second beat runs nothing; the run it made is kept as `NOW_RAN` with who asked by name."""
    led = _open(ledger)
    a = took(led, ASKED, job.name)
    if a is None:
        return None
    now = clock()
    outcome = fire(led, replace(job, run=job.asked_run), now, run, clock, asked=a.by, halt=halt)
    made = led.marks(f"{MARK}{job.name}").get(f"{MARK}{job.name}")
    if outcome != "skipped" and made is not None:
        led.set_mark(f"{NOW_RAN}{job.name}", json.dumps({**json.loads(made), "name": a.name}, sort_keys=True))
    return now, outcome


def _said(ledger, job: str) -> datetime | None:
    """When the stack's service last said it takes a Run now on `job` (`TAKES`); None when it never did."""
    raw = _open(ledger).marks(f"{TAKES}{job}").get(f"{TAKES}{job}")
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def take_stack(ledger, jobs: Sequence[Job], run: Callable[[list[str]], int],
               clock: Callable[[], datetime]) -> dict[str, str]:
    """One pass of the stack's service that takes a Run now on a job it runs itself (`mand schedule --take`, each minute
    from deploy/entrypoint.sh): for each job of `jobs` it runs and takes a Run now on (core.schedule `stack_takes`) that
    no scheduler holds, keep `TAKES` now, then take the Run now that waits on it (`take`), once. {job: outcome} for each
    job that ran."""
    from mandately.core.schedule import is_mand, stack_takes
    led, kept = _open(ledger), held(ledger)
    out = {} if kept is not None else {f"heal {f}": o for f, o in take_heals(led, run, clock).items()}
    for job in runnable(jobs):
        if not (is_mand(job.run) and stack_takes(job.run)) or (kept is not None and job.name in kept["jobs"]):
            continue
        led.set_mark(f"{TAKES}{job.name}", clock().astimezone(timezone.utc).isoformat())
        got = take(led, job, run, clock)
        if got is not None:
            out[job.name] = got[1]
    return out


def heal(ledger, finding: str, command: str, words: list[str], kind: str, by: str, now: datetime,
         as_: str = "") -> bool:
    """Keep a heal's command for the scheduler's next beat (`HEAL`): False when one waits for that finding already.
    `as_` the doctor: it runs as the doctor (core.doctor), not as the stack."""
    led = _open(ledger)
    if led.marks(f"{HEAL}{finding}").get(f"{HEAL}{finding}") is not None:
        return False
    led.set_mark(f"{HEAL}{finding}", json.dumps({"command": command, "words": list(words), "kind": kind, "by": by,
                                                 "at": now.isoformat(), **({"as": as_} if as_ else {})},
                                                sort_keys=True))
    return True


def take_heals(ledger, run: Callable[[list[str]], int], clock: Callable[[], datetime]) -> dict[str, str]:
    """Run each heal's command that waits (`HEAL`) once, its mark dropped before the run, and keep how it ended
    (`HEALED`): {finding row: done or failed}."""
    led, out = _open(ledger), {}
    for name, raw in sorted(led.marks(HEAL).items()):
        led.set_mark(name, None)
        try:
            d = json.loads(raw)
            argv = [str(w) for w in d["words"]]
            if d.get("as") == "doctor":         # core.doctor: its own key, never the stack's
                from mandately.core import doctor
                argv = doctor.argv(argv)
        except (ValueError, KeyError, TypeError):
            continue                            # a mark this version cannot read runs nothing
        started = clock()
        try:
            got = run(argv)
            code, said = (int(got[0]), str(got[1] or "")) if isinstance(got, tuple) else (int(got), "")
        except Exception as e:  # noqa: BLE001 - a command that cannot start is a failed run, never a stopped scheduler
            code, said = 127, f"The command could not start: {e}"
        finding = name.removeprefix(HEAL)
        led.set_mark(f"{HEALED}{finding}", json.dumps({**d, "started": started.isoformat(),
                                                       "finished": clock().isoformat(), "exit": code,
                                                       "said": tail(said)}, sort_keys=True))
        out[finding] = "done" if code == 0 else "failed"
    return out


def heals_ran(ledger) -> dict[str, dict]:
    """How each heal's command the scheduler ran ended (`HEALED`), by finding row, until `heal_kept` drops it."""
    out = {}
    for name, raw in _open(ledger).marks(HEALED).items():
        try:
            out[name.removeprefix(HEALED)] = json.loads(raw)
        except ValueError:
            continue
    return out


def heal_kept(ledger, finding: str) -> None:
    """The end of a heal's run is on the finding's row now: drop its mark."""
    _open(ledger).set_mark(f"{HEALED}{finding}", None)


def ran_now(ledger) -> dict[str, tuple[Run, str]]:
    """The last run a person's Run now made of each job (`take`), with who asked by name, by job; a timed run after it
    leaves it."""
    out = {}
    for name, raw in _open(ledger).marks(NOW_RAN).items():
        job = name.removeprefix(NOW_RAN)
        try:
            out[job] = (Run.read(job, raw), str(json.loads(raw).get("name") or ""))
        except (ValueError, KeyError, TypeError):
            continue
    return out


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Queue:
    """The default scheduler: `tick` runs each job that is due, one at a time; `serve` ticks every minute.

    `run` takes a job's command as its words (["mand", "watch", "--once"]) and returns its exit code; `tz` is the
    zone the cadence is read in, by default the machine's, as cron reads it. `said(job, due, outcome)` hears each run.
    """

    name = "queue"

    def __init__(self, ledger, run: Callable[[list[str]], int], clock: Callable[[], datetime] = _now,
                 tz: tzinfo | None = None, sleep: Callable[[float], None] = time.sleep,
                 said: Callable[[str, datetime, str], None] | None = None) -> None:
        self.ledger, self.run, self.clock, self.tz, self.sleep = ledger, run, clock, tz, sleep
        self.said = said or (lambda job, due, outcome: None)
        self.jobs: dict[str, Job] = {}

    def start(self, jobs: Sequence[Job]) -> list[str]:
        self.jobs = {j.name: j for j in runnable(jobs)}
        return list(self.jobs)

    def fire(self, job: str, due: datetime) -> str:
        if job not in self.jobs:
            raise ValueError(f"{job} is not a job this scheduler runs")
        outcome = fire(self.ledger, self.jobs[job], due, self.run, self.clock)
        if outcome != "skipped":
            self.said(job, due, outcome)
        return outcome

    def take(self, job: str) -> str | None:
        """Run a person's Run now on `job` that waits (`take`): its outcome, or None when none waits."""
        if job not in self.jobs:
            raise ValueError(f"{job} is not a job this scheduler runs")
        got = take(self.ledger, self.jobs[job], self.run, self.clock)
        if got is None:
            return None
        self.said(job, *got)
        return got[1]

    def runs(self) -> dict[str, Run]:
        return runs(self.ledger)

    def tick(self, now: datetime | None = None) -> dict[str, str]:
        """One pass: each job asked to run now (`take`) or due by `now` (default: the clock) runs, in the schedule's
        order. The outcome of each job that ran, by name; a job already run for its latest due time is left out."""
        now = now or self.clock()
        out = {f"heal {f}": o for f, o in take_heals(self.ledger, self.run, self.clock).items()}
        for name, job in self.jobs.items():
            outcome = self.take(name)
            if outcome is None:
                outcome = self.fire(name, last_due(job, now, self.tz))
            if outcome != "skipped":
                out[name] = outcome
        return out

    def serve(self) -> None:
        """Tick at the start of every minute until stopped (KeyboardInterrupt), or at each part of it when a job runs
        every N seconds (core.schedule, STK-4785): every N seconds, the shortest such N."""
        step = min([seconds(j.every) for j in self.jobs.values()] + [60])
        while True:
            self.tick()
            now = self.clock()
            nxt = now.replace(microsecond=0) - timedelta(seconds=now.second % step) + timedelta(seconds=step)
            self.sleep(max((nxt - now).total_seconds(), 1 if step == 60 else 0.1))
