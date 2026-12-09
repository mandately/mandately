# SPDX-License-Identifier: Apache-2.0
"""Hatchet as the scheduler (https://hatchet.run): each runnable job of the schedule becomes a Hatchet workflow on a
cron, with at most one run of it at a time, and a worker that runs its command. It fulfils `base.Scheduler`.

    pip install 'mandately[hatchet]'      # hatchet-sdk; the default queue (core/queue.py) needs nothing

`hatchet_sdk` is imported when a scheduler is made, never at `import mandately`. The client reads its token and
server from the environment, as Hatchet's own docs say, and this adapter never reads them. On a server where `mand up`
runs the stack, `mand up` writes them into Mandately's tokens file for the stack's Hatchet (cli/up.py
`worker_settings`), and `mand schedule install --with hatchet` keeps the worker running (STK-3203).

- One workflow per job, named `mandately-<job>`, with the job's cron (`core.schedule.cron`) and one task.
- At most one run per job at a time: the workflow's concurrency is 1, and a run that comes while one is still going is
  cancelled (Hatchet's CANCEL_NEWEST), so runs never pile up behind a slow one.
- A run goes through `core.queue.fire`, so its last run is a ledger mark like the queue's, and a run that Hatchet
  starts twice for one due time (a retry, a second worker) runs once.
- Hatchet reads crons in UTC, so the schedule's times are UTC under Hatchet, where the queue reads them in the
  machine's time.
- A person's Run now (core.queue `ask`, STK-4491) is taken by a beat: one more workflow, `mandately_run_now` (no job's
  name has an underscore), on a cron of every minute, hands each job asked to run to that job's own workflow
  (`run_no_wait`), so the job's one run at a time holds for it too. Each run of a job's workflow takes a Run now that
  waits before its due time (core.queue `take`, which drops the mark first): two beats that hand one job off twice run
  it once, and a hand-off Hatchet cancels while the job runs leaves the mark for the next beat.
- A person's Stop this run (core.queue `stop_run`, STK-4762; never the board's `stop` lever) is taken by the same beat,
  beside its hand-offs (`_stop_runs`): for a job whose run goes on this worker, it drops the word's mark first, so a
  second beat stops nothing, hands the word to that run, whose watch (core.queue `fire`) ends its command and keeps it
  as stopped with who asked, and asks Hatchet to cancel that workflow run (`runs.cancel`), so Hatchet reads it
  cancelled and the job's one run at a time is free. A word asked before that run began was for an earlier one, and is
  dropped without acting. Hatchet's own cancel never ends a task's thread here (its `enable_force_kill_sync_threads`
  stays off), so the run ends its command itself and keeps its mark.
- The worker reads the schedule when it starts. Given `changed`, it asks it after each run that leaves no other run
  going, and when it names a change (a job added or changed, the worker's own code), it says so and ends the process
  (`stop`), so the service manager starts it again on the schedule and code as they are now (STK-4126; the control
  plane's host worker did the same, `hatchet/host_worker.py` `exit_if_changed`). A run in flight is never cut, and
  once the worker is ending, a run Hatchet starts neither runs nor leaves a mark ("stopping"), so the worker that
  starts next, or the clock watch, runs that due time.
"""
from __future__ import annotations

import importlib
import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Callable, Sequence

from mandately.core import queue
from mandately.core.schedule import Job, cron, last_due

ADAPTER = "HatchetScheduler"
TASK_TIMEOUT = timedelta(hours=1)       # Hatchet's own default is 60 seconds, shorter than a first watch pass
BEAT = "mandately_run_now"              # the workflow that hands each Run now to its job's workflow, every minute
EVERY_MINUTE = "* * * * *"
STOP_AFTER = 2.0                        # seconds between a run's end and the process ending, so Hatchet hears the end


def _stop() -> None:
    """End the worker's process once Hatchet has heard the last run's end; its service manager starts it again."""
    threading.Timer(STOP_AFTER, os._exit, (0,)).start()


def _now() -> datetime:
    return datetime.now(timezone.utc)


class HatchetScheduler:
    """`ledger` is a ledger or a function that opens one; Hatchet runs a task on a thread of its own, so give a
    function for a SQLite ledger. `run` takes a job's command as its words and returns its exit code. `sdk` is the
    `hatchet_sdk` module (a test passes a stand-in), and `client` a `hatchet_sdk.Hatchet` (default: one made from the
    environment). `changed` returns what changed since the worker started (None when nothing did), and `stop` ends the
    process (default: `_stop`); without `changed`, the worker runs what it read until it is stopped."""

    name = "hatchet"

    def __init__(self, ledger, run: Callable[[list[str]], int], sdk=None, client=None, worker: str = "mandately",
                 clock: Callable[[], datetime] = _now,
                 said: Callable[[str, datetime, str], None] | None = None,
                 changed: Callable[[], str | None] | None = None, stop: Callable[[], None] = _stop) -> None:
        self.sdk = sdk if sdk is not None else importlib.import_module("hatchet_sdk")
        self.client = client if client is not None else self.sdk.Hatchet()
        self.ledger, self.run, self.worker_name, self.clock = ledger, run, worker, clock
        self.said = said or (lambda job, due, outcome: None)
        self.changed, self.stop = changed, stop
        self.jobs: dict[str, Job] = {}
        self.workflows: list = []
        self.of_job: dict[str, object] = {}     # each job's own workflow, which the beat hands a Run now to
        self.on_worker: dict[str, tuple[object, object]] = {}   # each job's run going on this worker: (its token, the
        #                                         context Hatchet gave it), which the beat hands a Stop this run to
        self._handed: dict[object, queue.Asked] = {}    # a run's token -> the Stop this run the beat handed it
        self._going = 0                         # runs in flight: Hatchet runs each task on a thread of its own
        self._lock = threading.Lock()
        self.stopping: str | None = None        # what changed, once the worker is ending for it

    def start(self, jobs: Sequence[Job]) -> list[str]:
        self.jobs = {j.name: j for j in queue.runnable(jobs)}
        one_at_a_time = self.sdk.ConcurrencyExpression(
            expression="'constant'", max_runs=1, limit_strategy=self.sdk.ConcurrencyLimitStrategy.CANCEL_NEWEST)
        self.workflows, self.of_job = [], {}
        for job in self.jobs.values():
            wf = self.client.workflow(name=f"mandately-{job.name}", on_crons=[cron(job)], concurrency=one_at_a_time)
            wf.task(name=job.name, execution_timeout=TASK_TIMEOUT)(self._task(job))
            self.workflows.append(wf)
            self.of_job[job.name] = wf
        beat = self.client.workflow(name=BEAT, on_crons=[EVERY_MINUTE], concurrency=one_at_a_time)
        beat.task(name=BEAT, execution_timeout=TASK_TIMEOUT)(self._beat)
        self.workflows.append(beat)
        return list(self.jobs)

    def _task(self, job: Job):
        """What Hatchet runs on the job's cron, or on the beat's hand-off: a Run now that waits on the job, else the
        job for the due time its cron last fell at (in UTC)."""
        def task(input, ctx) -> dict:            # noqa: A002 - Hatchet passes the run's input and context
            token = object()
            with self._lock:
                self.on_worker[job.name] = (token, ctx)
            halt = lambda: self._handed.pop(token, None)    # noqa: E731 - the Stop this run the beat handed this run
            try:
                return {"outcome": self.take(job.name, halt)
                        or self.fire(job.name, last_due(job, self.clock(), timezone.utc), halt)}
            finally:
                with self._lock:
                    if self.on_worker.get(job.name, (None,))[0] is token:
                        del self.on_worker[job.name]
                    self._handed.pop(token, None)
        task.__name__ = job.name.replace("-", "_")
        return task

    def _beat(self, input, ctx) -> dict:         # noqa: A002 - Hatchet passes the run's input and context
        """Every minute: hand each job a person asked to run now (core.queue `asked`) to its own workflow, and run each
        heal's command that waits (core.queue `take_heals`); the jobs handed, by name, the heals run, and the runs a Stop
        this run was handed to (`_stop_runs`), where there are any."""
        if self.stopping is not None:
            return {"handed": []}
        handed = [job for job in queue.asked(self.ledger) if job in self.of_job]
        for job in handed:
            self.of_job[job].run_no_wait()
        ran = queue.take_heals(self.ledger, self.run, self.clock)
        stopped = self._stop_runs()
        return {"handed": handed, **({"heals": ran} if ran else {}), **({"stopped": stopped} if stopped else {})}

    def _stop_runs(self) -> list[str]:
        """Each person's Stop this run (core.queue `stops`) on a job whose run goes on this worker: its mark dropped
        first (core.queue `took`), then, for a word asked since that run began, the word handed to the run, which ends
        its command, and Hatchet asked to cancel the workflow run. The jobs whose runs were handed one."""
        out = []
        for job in queue.stops(self.ledger):
            with self._lock:
                going = self.on_worker.get(job)
            if going is None:                   # its run goes elsewhere, or ended: whoever holds it takes the word
                continue
            word, last = queue.took(self.ledger, queue.STOP_RUN, job), queue.runs(self.ledger).get(job)
            if word is None or last is None or last.state != "unfinished" or word.at < last.started:
                continue
            token, ctx = going
            with self._lock:
                self._handed[token] = word
            run_id = getattr(ctx, "workflow_run_id", None)
            if run_id:
                try:
                    self.client.runs.cancel(run_id)
                except Exception as e:  # noqa: BLE001 - the run ends its command all the same; Hatchet's own reason
                    print(f"Hatchet did not cancel {job}'s run {run_id} ({e}). The run ends its command itself.",
                          flush=True)
            out.append(job)
        return out

    def fire(self, job: str, due: datetime, halt: Callable[[], queue.Asked | None] | None = None) -> str:
        return self._going_run(job, lambda: (due, queue.fire(self.ledger, self.jobs[job], due, self.run, self.clock,
                                                             halt=halt)))

    def take(self, job: str, halt: Callable[[], queue.Asked | None] | None = None) -> str | None:
        """Run a person's Run now on `job` that waits (core.queue `take`): its outcome, "stopping" while the worker
        ends, or None when none waits. `halt`: where its run hears a Stop this run (the beat's hand-off)."""
        return self._going_run(job, lambda: queue.take(self.ledger, self.jobs[job], self.run, self.clock, halt))

    def _going_run(self, job: str, go: Callable[[], tuple[datetime, str] | None]) -> str | None:
        """`go()`'s run counted as going, once the worker is not ending: (its due time, its outcome) or None when it
        ran nothing."""
        if job not in self.jobs:
            raise ValueError(f"{job} is not a job this scheduler runs")
        with self._lock:
            if self.stopping is not None:       # ending: a run started now would be cut, and its due time then skipped
                return "stopping"
            self._going += 1
        try:
            got = go()
        finally:
            with self._lock:
                self._going -= 1
                last = self._going == 0
        if got is None:
            return None
        if got[1] != "skipped":
            self.said(job, *got)
        if last:
            self.restart_if_changed()
        return got[1]

    def restart_if_changed(self) -> str | None:
        """With no run going: what `changed` names, after which the process ends (`stop`) to start again on it; None
        when nothing changed, a run is going, or the worker is ending already."""
        if self.changed is None or self.stopping is not None:
            return None
        why = self.changed()
        with self._lock:
            if not why or self._going:
                return None
            self.stopping = why
        print(f"The Hatchet worker stops to start again: {why}. Its service starts it on the schedule and code as "
              "they are now.", flush=True)
        self.stop()
        return why

    def runs(self) -> dict[str, queue.Run]:
        return queue.runs(self.ledger)

    def serve(self) -> None:
        """Register the workflows with Hatchet and run them in a worker until stopped. Blocks."""
        self.client.worker(self.worker_name, workflows=self.workflows).start()
