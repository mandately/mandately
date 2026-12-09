"""Hatchet as the scheduler, live (adapters/hatchet.py, STK-2679): a worker registers a job on a cron of every minute,
Hatchet starts it, and its run lands on the ledger as done, once for its due time. Runs on the rehearsal stack
(STK-2694) with MANDATELY_TEST_HATCHET=1 and Hatchet's own client settings in the environment, see README.md here.
"""
from __future__ import annotations

import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from mandately.core import queue
from mandately.core.ledger import SQLiteLedger

SRC = Path(__file__).resolve().parents[2] / "src"

WORKER = """\
import sys
sys.path.insert(0, {src!r})
from mandately.adapters.hatchet import HatchetScheduler
from mandately.core import schedule
from mandately.core.ledger import SQLiteLedger

# Hatchet's worker starts its listener in a spawned process, which imports this file again: without the guard the
# worker starts twice and Python stops it (STK-2694). `mand`, a console script, has the guard already.
if __name__ == "__main__":
    jobs = schedule.parse("jobs:\\n  {job}:\\n    every: minute\\n    run: mand --version\\n")
    s = HatchetScheduler(lambda: SQLiteLedger({db!r}), lambda argv: 0, worker={job!r})
    s.start(jobs)
    s.serve()
"""


@pytest.fixture
def hatchet():
    import hatchet_sdk         # with the variable set, a missing extra fails the run rather than skipping it
    client = hatchet_sdk.Hatchet()
    made = []
    yield client, made
    for name in made:          # leave no cron behind in the tenant
        for wf in client.workflows.list(workflow_name=name).rows or []:
            client.workflows.delete(wf.metadata.id)


def test_hatchet_runs_a_job_on_its_cron_and_the_ledger_keeps_its_run(hatchet, tmp_path):
    _, made = hatchet
    job = f"probe-{uuid.uuid4().hex[:8]}"
    made.append(f"mandately-{job}")
    db = tmp_path / "ledger.db"
    SQLiteLedger(db)
    script = tmp_path / "worker.py"
    script.write_text(WORKER.format(src=str(SRC), job=job, db=str(db)))
    worker = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True)
    try:
        run, deadline = None, time.monotonic() + 180       # the next minute, and time to register and start
        while time.monotonic() < deadline and worker.poll() is None:
            run = queue.runs(SQLiteLedger(db)).get(job)
            if run is not None and run.state == "done":
                break
            time.sleep(5)
        assert worker.poll() is None, worker.stdout.read()
        assert run is not None and run.state == "done", "no run of the job reached the ledger in 3 minutes"
        assert run.due.second == 0 and run.due.microsecond == 0 and run.exit == 0
    finally:
        worker.terminate()
        worker.wait(timeout=30)
