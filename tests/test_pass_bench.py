"""The pass benchmark (scripts/pass_bench.py, pass_budget.yml, CI's `pass` lane, STK-4786): one steady pass of the watch
on a made ledger, timed by the pass itself, the head's medians against the base's and the budget.

Held here, on the small fixture (`make --small`: the same generator, a few seconds to make):
- the same seed makes the same ledger, and its chain verifies, the copies set back in time included;
- a step made slower by a planted sleep fails the check, which names it with its seconds at the base and the head;
- the same code on both sides passes;
- the verdict at its edges: 10% slower and the floors, a step's growth, the budget's pass and steps;
- every step pass_budget.yml names is a step the pass times.
- a collection is taken out of the step it landed in and shown as the step `gc`.
The script and the budget are private (.publish-exclude), so these skip in the published tree."""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from conftest import ROOT, private

SCRIPT = ROOT / "scripts" / "pass_bench.py"
BUDGET = ROOT / "pass_budget.yml"
SRC = ROOT / "src"


def bench():
    spec = importlib.util.spec_from_file_location("pass_bench", private(SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "check", *args], capture_output=True, text=True)


@pytest.fixture(scope="module")
def made(tmp_path_factory) -> Path:
    """The small fixture, made once with this checkout's code, as `check` makes it."""
    pb = bench()
    folder = tmp_path_factory.mktemp("pass") / "fixture"
    p = pb.child(["make", str(folder), "--small"], SRC)
    assert p.returncode == 0, p.stderr[-3000:]
    return folder


def test_the_same_seed_makes_the_same_ledger_and_its_chain_verifies(made, tmp_path):
    pb = bench()
    first = json.loads((made / "fixture.json").read_text())
    p = pb.child(["make", str(tmp_path / "again"), "--small"], SRC)
    assert p.returncode == 0, p.stderr[-3000:]
    again = json.loads((tmp_path / "again" / "fixture.json").read_text())
    assert again["sha256"] == first["sha256"]
    assert again == first
    assert first["rows"] == pb.SMALL["rows"]           # the window and its copies set back in time
    assert first["kinds"]["request"][1] >= pb.SMALL["open_requests"]
    assert first["transitions"] > 3 * first["rows"]
    from mandately.core.ledger import SQLiteLedger
    from mandately.evidence import chain
    shutil.copy(made / "ledger.db", tmp_path / "ledger.db")
    assert chain.verify(SQLiteLedger(tmp_path / "ledger.db").chain()) == []


def holds_its_steps(got: dict) -> None:
    """The pass's seconds hold its steps: each step and the pass are rounded to the millisecond, a step with a pause
    taken out of it twice (`without_collections`), so the steps' sum can pass the pass by that and by no more. Held to
    1% of a 0.27 s pass with 18 steps, it went red on main 4 times, from that rounding and from pauses outside the pass
    counted in `gc` (STK-5232)."""
    steps = got["steps"]
    assert got["seconds"] >= sum(steps.values()) - 0.001 * (len(steps) + 1), got


def test_a_run_is_the_pass_s_own_record(made):
    pb = bench()
    p = pb.child(["run", str(made)], SRC)
    assert p.returncode == 0, p.stderr[-3000:]
    got = json.loads(p.stdout.strip().splitlines()[-1])
    assert got["read"] == got["recorded"] == len(json.loads((made / "minute.json").read_text()))
    assert got["checks"] == 2                           # the two changes pushed to in the minute, judged again
    assert {"record", "dispatch", "health", "merge-check"} <= set(got["steps"])
    holds_its_steps(got)


def test_a_step_made_slower_fails_the_check_and_is_named(made, tmp_path):
    slow = tmp_path / "slow"
    shutil.copytree(SRC / "mandately", slow / "mandately", ignore=shutil.ignore_patterns("__pycache__"))
    watch = slow / "mandately" / "core" / "watch.py"
    text = watch.read_text()
    assert text.count('    lap("dispatch")\n') >= 1
    watch.write_text(text.replace('    lap("dispatch")\n', '    lap("dispatch")\n    __import__("time").sleep(1.0)\n', 1))
    p = check("--base-src", str(SRC), "--head-src", str(slow), "--fixture", str(made), "--budget", str(tmp_path / "none"))
    assert p.returncode == 1, p.stdout + p.stderr
    grew = next(line for line in p.stdout.splitlines() if line.startswith("Steps that grew:"))
    assert re.search(r"`dispatch` \d+\.\d\d s at the base, \d+\.\d\d s at the head", grew), grew
    assert "FAILED: The pass took" in p.stdout
    assert "% slower, more than 10%." in p.stdout


def test_the_same_code_on_both_sides_passes(made, tmp_path):
    # The floors are raised here: the small pass takes about a second, and on a shared machine the same code moves by
    # tenths between runs; on CI's runner and the full ledger the defaults hold (pass_bench.py FLOOR, STEP_FLOOR).
    p = check("--base-src", str(SRC), "--head-src", str(SRC), "--fixture", str(made), "--budget", str(tmp_path / "none"),
              "--floor", "0.5", "--step-floor", "0.25")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Passed: within the budget and within 10% of the base." in p.stdout
    assert "| **the pass** |" in p.stdout


def _m(seconds: float, **steps: float) -> dict:
    return {"seconds": seconds, "steps": steps}


def test_the_verdict_at_its_edges():
    pb = bench()
    base = _m(10.0, record=3.0, health=2.0, tiny=0.01)
    assert pb.judge(_m(11.0, record=3.0, health=2.0, tiny=0.01), base, {}) == ([], [])     # 10%: not more
    fails, grew = pb.judge(_m(11.01, record=4.01, health=2.0, tiny=0.05), base, {})
    assert fails == ["The pass took 11.01 s against the base's 10.00 s: 10% slower, more than 10%."]
    assert grew == ["`record` 3.00 s at the base, 4.01 s at the head"]   # `tiny` grew 0.04 s: under STEP_FLOOR
    assert pb.judge(_m(0.59), _m(0.5), {}) == ([], [])                    # 18% slower, by under FLOOR
    assert pb.judge(_m(0.61), _m(0.5), {})[0]                             # by more than FLOOR
    fails, grew = pb.judge(_m(9.0, record=2.5, health=2.6), base, {"pass": 8.5, "steps": {"health": 2.5}})
    assert fails == ["The pass took 9.00 s, over its budget of 8.50 s.",
                     "The step `health` took 2.60 s, over its budget of 2.50 s."]
    assert grew == ["`health` 2.00 s at the base, 2.60 s at the head"]
    assert pb.judge(_m(20.0), None, {"pass": 21.0}) == ([], [])           # no base: the budget alone
    assert pb.judge(_m(20.0), None, {}) == ([], [])


def test_every_step_the_budget_names_is_a_step_the_pass_times():
    budget = yaml.safe_load(private(BUDGET).read_text())
    timed = set(re.findall(r'lap\("([\w-]+)"\)', (SRC / "mandately" / "core" / "watch.py").read_text()))
    timed |= {"start", "chain"}                         # core/passes.py: before the first lap, and `end`'s own
    assert isinstance(budget["pass"], (int, float)) and budget["pass"] > 0
    assert set(budget["steps"]) <= timed, set(budget["steps"]) - timed
    assert all(isinstance(v, (int, float)) and v > 0 for v in budget["steps"].values())


def test_a_collection_is_taken_out_of_the_step_it_landed_in():
    pb = bench()
    paused = pb.Collections()
    paused.paused("stop", {"generation": 2})            # a collection that began before it opened: not counted
    assert paused.by == {}
    paused.paused("start", {"generation": 2})           # before the pass made its Steps: outside its seconds
    paused.paused("stop", {"generation": 2})
    assert paused.by == {}
    paused.steps = type("Steps", (), {"name": "start"})()
    paused.paused("start", {"generation": 2})
    paused.paused("stop", {"generation": 2})
    paused.steps.name = "dispatch"
    paused.paused("start", {"generation": 2})
    paused.paused("stop", {"generation": 2})
    paused.steps.name = "end"                           # the pass's end: its seconds are taken, so outside them too
    paused.paused("start", {"generation": 2})
    paused.paused("stop", {"generation": 2})
    assert set(paused.by) == {"start", "dispatch"}      # STK-5232: counted, they put the steps over the pass on main
    by = {"dispatch": 0.6, "start": 0.1}
    steps = pb.without_collections({"dispatch": 0.87, "start": 0.15, "record": 2.0, "tiny": 0.001}, by)
    assert steps == {"dispatch": 0.27, "start": 0.05, "record": 2.0, "tiny": 0.001, "gc": 0.7}
    assert pb.without_collections({"dispatch": 0.2}, {"dispatch": 0.5}) == {"dispatch": 0.0, "gc": 0.5}
    assert pb.without_collections({"record": 1.0}, {}) == {"record": 1.0}


def test_a_run_shows_its_collections_as_a_step(made):
    pb = bench()
    p = pb.child(["run", str(made)], SRC)
    assert p.returncode == 0, p.stderr[-3000:]
    got = json.loads(p.stdout.strip().splitlines()[-1])
    assert got["steps"].get("gc", 0.0) >= 0.0
    holds_its_steps(got)
