"""The watch's pass fits its cadence (STK-3484): every step reads one read of the ledger (core.reads `Shared`), each
step is timed and kept (core.passes), a step with a cadence of its own in schedule.yml runs once per due time, and
passes longer than the watch's cadence are told once (core.notify `pass.slow`, core.health `slow_pass`).

The case: on 13 November 2026 a team's pass took 74 to 88 seconds on a one-minute cadence, ten in a row, and only its
own log said so. One pass read 55,558 rows' transitions and 33,468 rows from the store, one statement each.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from mandately.adapters.base import Notice
from mandately.core import health, notify, passes, proposals, reads, schedule, watch
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core.policy import PolicyError
from conftest import FakeBoard
from mandately.adapters.base import BOARD_WRITES, CAPABILITIES
from mandately.core import lines as core_lines
from test_reads import (DAYS, START, BoardSource, GitSource, Source, copy, grow, made, make_history,  # noqa: F401 - `made` is a fixture
                        team_rules)

NOW = START + timedelta(days=DAYS, hours=2)


class Open(Source):
    """A board or a git connection whose writes are on, that takes every write and does nothing: the steps that only
    run with writes on read the ledger as they do on a team's board."""

    def __init__(self, name: str):
        super().__init__(name, [])
        self.writes = True

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class OpenBoard(Source, FakeBoard):
    """`Open` as a board: it offers every capability and takes each write, doing nothing."""
    capabilities = frozenset(CAPABILITIES)

    def __init__(self, name: str):
        super().__init__(name, [])
        self.writes = True


for _write in BOARD_WRITES:
    setattr(OpenBoard, _write, lambda self, *a, **k: None)


def statements(led: SQLiteLedger) -> list[str]:
    """Every statement the store runs from now on, as it runs them."""
    seen: list[str] = []
    led.db.set_trace_callback(seen.append)
    return seen


def reads_of(seen: list[str]) -> int:
    return sum(1 for q in seen if q.lstrip().upper().startswith("SELECT") and (" FROM rows" in q or " FROM transitions" in q))


def quiet_pass(pol, led, now: datetime, board=None, forge=None, **more) -> watch.PassResult:
    return watch.run_once(pol, led, board or BoardSource("multica", []), forge or GitSource("github", []), now=now, **more)


# --- one read of the ledger for every step --------------------------------------------------------------------------
def test_a_pass_reads_the_store_as_often_on_a_ledger_four_times_as_large(made, tmp_path):
    """The case's cost: a statement per row. A pass now reads the store a fixed number of times, whatever it holds."""
    path, folder, _ = made
    pol = team_rules(folder)
    counts = []
    for times in (1, 4):
        led = copy(path, tmp_path / f"l{times}.db")
        grow(led, times)
        # a grown ledger's copies keep the originals' links, so its chain breaks (core.health `broken_chain`): the
        # last link of the one not grown breaks too, so both passes find and keep the same
        led.db.execute("UPDATE transitions SET reason = 'changed' WHERE seq = (SELECT max(seq) FROM transitions)")
        led.db.commit()
        shared = reads.Shared(led)
        quiet_pass(pol, shared, NOW)                            # the first pass reads the ledger whole
        seen = statements(led)
        quiet_pass(pol, shared, NOW + timedelta(minutes=1))
        counts.append(reads_of(seen))
        led.db.set_trace_callback(None)
    assert counts[0] == counts[1], counts
    assert counts[0] <= 12, counts                              # the feed, and the rows the pass itself wrote


def test_no_step_reads_every_row_of_a_kind_once_for_each_row(made, tmp_path):
    """A step that reads every row of a kind inside a loop over rows makes the pass grow with the square of the
    ledger. With writes on, a pass reads each kind whole as often on a ledger four times as large."""
    path, folder, _ = made
    pol = team_rules(folder)
    scans = []
    for times in (1, 4):
        led = copy(path, tmp_path / f"l{times}.db")
        grow(led, times)
        shared = reads.Shared(led)
        watch.run_once(pol, shared, OpenBoard("multica"), GitSource("github", []), now=NOW)
        scans.append(dict(shared.scans))
    assert scans[0] == scans[1], {k: (scans[0].get(k), scans[1].get(k)) for k in set(scans[0]) | set(scans[1])
                                  if scans[0].get(k) != scans[1].get(k)}


def test_a_step_reads_what_an_earlier_step_of_the_same_pass_wrote(tmp_path):
    led = SQLiteLedger(tmp_path / "l.db")
    shared = reads.Shared(led).begin()
    at = NOW
    assert shared.get("board:WX-1") is None and list(shared.rows(kind="request")) == []
    shared.put(Row("board:WX-1", "request", "todo", at, at, data={"title": "First"}))
    assert shared.record(Transition("board:WX-1", at, "todo", "ann", "person", event="e1"))
    assert not shared.record(Transition("board:WX-1", at, "todo", "ann", "person", event="e1"))    # the same, once
    assert shared.get("board:WX-1").data == {"title": "First"}
    assert [r.id for r in shared.rows(kind="request")] == ["board:WX-1"]
    assert [t.event for t in shared.transitions("board:WX-1")] == ["e1"]
    assert shared.transitions("board:WX-1").__next__().hash == next(led.transitions("board:WX-1")).hash
    shared.set_mark("check:x", "1")
    assert shared.marks("check:") == {"check:x": "1"} == led.marks("check:")
    shared.set_mark("check:x", None)
    assert shared.marks("check:") == {} == led.marks("check:")
    assert shared.differs() is None


def test_a_row_a_step_reads_is_its_own_to_change(tmp_path):
    """The store hands out a new row for each read, so a step may change the one it read. So does the pass's read: a
    change that is not put back reaches no other step."""
    led = SQLiteLedger(tmp_path / "l.db")
    led.put(Row("board:WX-1", "request", "todo", NOW, NOW, refs=["a"], data={"plan": {"items": [1]}}))
    shared = reads.Shared(led).begin()
    mine = shared.get("board:WX-1")
    mine.data["plan"]["items"].append(2)
    mine.refs.append("b")
    mine.state = "done"
    [listed] = shared.rows(kind="request")
    listed.data["seen"] = True
    again = shared.get("board:WX-1")
    assert (again.state, again.refs, again.data) == ("todo", ["a"], {"plan": {"items": [1]}})
    assert shared.differs() is None
    shared.put(mine)                                            # put back: now it is the row
    assert shared.get("board:WX-1").data == {"plan": {"items": [1, 2]}} and shared.differs() is None


def test_what_another_wrote_is_read_at_the_start_of_the_next_pass(tmp_path):
    """The page, a `mand` command and a scheduled job write the same ledger. The pass reads their rows at its start, by
    the change feed, at the cost of those rows; `fresh` reads them sooner."""
    path = tmp_path / "l.db"
    led, other = SQLiteLedger(path), None
    led.put(Row("board:WX-1", "request", "todo", NOW, NOW))
    shared = reads.Shared(led).begin()
    assert shared.get("board:WX-1").state == "todo"
    other = SQLiteLedger(path)                                  # another process
    other.put(Row("board:WX-1", "request", "done", NOW, NOW))
    other.put(Row("board:WX-2", "request", "todo", NOW, NOW))
    other.record(Transition("board:WX-2", NOW, "todo", "ann", "person", event="e2"))
    other.set_mark("schedule:leaks", "{}")
    assert shared.get("board:WX-1").state == "todo" and shared.get("board:WX-2") is None    # this pass's read
    seen = statements(led)
    shared.begin()
    assert shared.get("board:WX-1").state == "done" and shared.get("board:WX-2").state == "todo"
    assert [t.event for t in shared.transitions("board:WX-2")] == ["e2"]
    assert shared.marks("schedule:") == {"schedule:leaks": "{}"}
    assert reads_of(seen) == 2                                  # the two rows and their transitions, nothing else
    led.db.set_trace_callback(None)
    other.set_mark("notify:chat:x", "{}")
    assert shared.marks("notify:") == {}
    shared.fresh()
    assert shared.marks("notify:") == {"notify:chat:x": "{}"}
    assert shared.differs() is None


def test_an_erasure_is_followed_by_a_whole_read(made, tmp_path):
    path, folder, _ = made
    led = copy(path, tmp_path / "l.db")
    shared = reads.Shared(led).begin()
    row = next(r for r in shared.rows(kind="request") if r.closed is not None)
    before = len(list(shared.transitions(row.id)))
    assert before
    shared.erase(row.id, Transition(row.id, NOW, row.state, "mandately", "bot", event="retention", rule="retention"))
    assert shared.differs() is None
    assert len(list(shared.transitions(row.id))) == len(list(led.transitions(row.id))) != before


def test_a_ledger_that_is_no_store_is_read_as_it_is():
    class Plain:
        def __init__(self):
            self.rows_, self.marks_ = {}, {}

        def get(self, rid):
            return self.rows_.get(rid)

        def rows(self, kind=None, since=None, open_only=False):
            return iter([r for r in self.rows_.values() if kind in (None, r.kind) and (not open_only or r.closed is None)])

        def put(self, row):
            self.rows_[row.id] = row

        def marks(self, prefix):
            return {k: v for k, v in self.marks_.items() if k.startswith(prefix)}

        def set_mark(self, name, value):
            self.marks_.pop(name, None) if value is None else self.marks_.__setitem__(name, value)

    plain = Plain()
    shared = reads.Shared.of(plain)
    shared.put(Row("board:WX-1", "request", "todo", NOW, NOW))
    assert shared.get("board:WX-1") is plain.get("board:WX-1") and shared.memo is None
    assert [r.id for r in shared.rows(kind="request")] == ["board:WX-1"] and shared.differs() is None
    reads.set_aside(shared, "pass:last", {"seconds": 1})        # kept as a mark where there is no store
    assert reads.aside(shared, "pass:") == {"pass:last": {"seconds": 1}}
    reads.set_aside(shared, "pass:last", None)
    assert reads.aside(shared, "pass:") == {} == plain.marks_


# --- each step is timed ---------------------------------------------------------------------------------------------
class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


def test_each_step_of_a_pass_is_timed_and_each_hour_is_summed(tmp_path):
    led = SQLiteLedger(tmp_path / "l.db")
    clock = Clock()
    for minute, (read, dispatch) in enumerate([(2.0, 10.5), (1.0, 30.25)]):
        steps = passes.Steps(led, NOW + timedelta(minutes=minute), every=60, clock=clock)
        steps.lap("read")
        clock.t += read
        steps.lap("dispatch")
        clock.t += dispatch
        steps.lap("read")                                       # a step's second lap adds to its first
        clock.t += 0.5
        kept = steps.end()
    assert kept == passes.last(led) == {"at": (NOW + timedelta(minutes=1)).isoformat(), "seconds": 31.75, "every": 60,
                                         "steps": {"read": 1.5, "dispatch": 30.25}, "skipped": []}
    assert passes.hours(led) == {f"{NOW:%Y-%m-%dT%H}": {
        "passes": 2, "seconds": 44.75, "longest": 31.75, "over": 0, "took": bins({15: 1, 45: 1}),
        "steps": {"read": [2, 4.0, 2.5], "dispatch": [2, 40.75, 30.25]}}}
    assert led.marks("pass:") == {}                             # kept aside: a pass that records nothing moves no screen


def bins(counts: dict) -> list[int]:
    """Counts by core.passes `EDGES`' bins, given by each bin's upper bound (None for the open last)."""
    edges = [*passes.EDGES, None]
    return [counts.get(e, 0) for e in edges]


# --- how near real time: each change's seconds to its record (STK-4785) ---------------------------------------------
def test_each_change_is_kept_with_its_seconds_to_its_record_and_a_window_reads_back_the_median_and_95th(tmp_path):
    """A made-up history of two hours: each pass's seconds and each change's from when it happened to its record, read
    back over a window as the median and the 95th percentile, each the upper bound of its bin ("at most")."""
    led, clock = SQLiteLedger(tmp_path / "l.db"), Clock()
    first, second = NOW.replace(minute=0), NOW.replace(minute=0) + timedelta(hours=1)
    history = [(first, 2, {"board": [1.2, 4.0]}), (first + timedelta(seconds=10), 3, {"board": [4.5], "git": [12, 14]}),
               (first + timedelta(seconds=20), 3, {}), (first + timedelta(seconds=30), 40, {"board": [7], "git": [50]}),
               (second, 1, {"board": [0.3]}), (second + timedelta(seconds=10), 1, {}),
               (second + timedelta(seconds=20), 2, {})]
    for at, took, heard in history:
        steps = passes.Steps(led, at, every=10, clock=clock)
        for source, lags in heard.items():
            for lag in lags:
                steps.heard(source, at - timedelta(seconds=lag))
        steps.heard("page", at - timedelta(hours=1))           # only the board's and git's are counted
        clock.t += took
        kept = steps.end()
    assert "lag" not in kept                                    # the last pass recorded nothing new
    assert passes.hours(led)[f"{first:%Y-%m-%dT%H}"]["lag"] == {"board": bins({2: 1, 4: 1, 5: 1, 8: 1}),
                                                                 "git": bins({12: 1, 15: 1, 60: 1})}
    day = passes.measures(led, first - timedelta(hours=20), second + timedelta(hours=1))
    assert day == {"hours": 2, "passes": 7, "over": 1, "pass": {"n": 7, "median": 2, "p95": 45},
                   "board": {"n": 5, "median": 4, "p95": 8}, "git": {"n": 3, "median": 15, "p95": 60}}
    assert passes.measures(led, second, second + timedelta(hours=1)) == {
        "hours": 1, "passes": 3, "over": 0, "pass": {"n": 3, "median": 1, "p95": 2},
        "board": {"n": 1, "median": 0.5, "p95": 0.5}, "git": {"n": 0, "median": None, "p95": None}}
    steps = passes.Steps(led, second + timedelta(minutes=1), every=10, clock=clock)
    steps.heard("board", second - timedelta(hours=3))           # past the last bound: said as more than it
    steps.heard("board", second + timedelta(minutes=1, seconds=2))  # a source's clock ahead of ours counts as 0
    assert steps.end()["lag"] == {"board": [2, 5430.0, 10860.0]}
    assert passes.spread(passes.hours(led)[f"{second:%Y-%m-%dT%H}"]["lag"]["board"]) == {
        "n": 3, "median": 0.5, "p95": None}


def test_a_pass_hears_each_change_it_records_and_none_it_read_again(made, tmp_path):
    from test_reads import BUILDER, OWNER, Event
    path, folder, _ = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "l.db")
    quiet_pass(pol, led, NOW)
    board = BoardSource("multica", [Event("board", "issue.created", NOW + timedelta(seconds=7), "WX-9001", OWNER,
                                          {"title": "A new request"}, id="board:new:1")])
    forge = GitSource("github", [Event("git", "pr.opened", NOW + timedelta(seconds=1), "wexby/api#9001", BUILDER,
                                       {"title": "A change", "head": "a" * 40}, id="git:new:1")])
    res = quiet_pass(pol, led, NOW + timedelta(seconds=10), board=board, forge=forge)
    lag = res.steps["lag"]
    assert lag["board"][0] == 1 and 3 <= lag["board"][1] < 10 and lag["git"][0] == 1 and 9 <= lag["git"][1] < 20
    again = quiet_pass(pol, led, NOW + timedelta(seconds=20), board=board, forge=forge)     # the overlap reads it again
    assert again.steps["read"] >= 1 and "lag" not in again.steps


def test_what_a_step_waited_on_outside_is_kept_with_it(tmp_path):
    """On the stack the merge check took 21 seconds of a 56 second pass (2026-11-14) and nothing said whether that was
    GitHub answering or the step's own work. Each request an adapter makes is counted (adapters.http, through
    adapters.base `outside`), and the pass keeps each step's share by host."""
    from mandately.adapters import base, http
    led, clock = SQLiteLedger(tmp_path / "l.db"), Clock()
    base.outside("board.test", 9.0)                             # before the pass: none of its steps'
    client = http.Client("https://forge.test", {}, transport=lambda method, url, headers, data: (200, {}, b"{}"))
    for minute in (0, 1):
        steps = passes.Steps(led, NOW + timedelta(minutes=minute), every=60, clock=clock)
        steps.lap("read")
        base.outside("board.test", 1.5)
        steps.lap("merge-check")
        client.get("/repos/acme/shop/pulls")                    # a real client's request counts itself
        base.outside("forge.test", 2.0)
        base.outside("board.test", 0.25)
        steps.lap("notices")
        kept = steps.end()
    assert kept["out"]["read"] == {"board.test": [1, 1.5]}
    calls, secs = kept["out"]["merge-check"]["forge.test"]
    assert calls == 2 and 2.0 <= secs < 2.5 and kept["out"]["merge-check"]["board.test"] == [1, 0.25]
    assert "notices" not in kept["out"]                         # a step that called nothing has no entry
    hour = passes.hours(led)[f"{NOW:%Y-%m-%dT%H}"]["out"]
    assert hour["read"] == {"board.test": [2, 3.0]} and hour["merge-check"]["forge.test"][0] == 4
    steps = passes.Steps(led, NOW + timedelta(minutes=2), clock=clock)
    steps.lap("read")
    assert "out" not in steps.end()                             # a pass that called nothing keeps none


def test_the_hours_are_kept_two_weeks(tmp_path):
    led = SQLiteLedger(tmp_path / "l.db")
    for hours in (0, 1, passes.KEEP_HOURS, passes.KEEP_HOURS + 2):
        passes.Steps(led, NOW + timedelta(hours=hours), clock=Clock()).end()
    assert list(passes.hours(led)) == [f"{NOW + timedelta(hours=h):%Y-%m-%dT%H}"
                                       for h in (passes.KEEP_HOURS, passes.KEEP_HOURS + 2)]


def test_a_real_pass_keeps_every_step_it_ran(made, tmp_path):
    path, folder, _ = made
    led = copy(path, tmp_path / "l.db")
    res = watch.run_once(team_rules(folder), led, OpenBoard("multica"), GitSource("github", []), now=NOW, cadence=60)
    assert res.steps == passes.last(led) and res.steps["every"] == 60
    assert {"dispatch", "proposals", "checks"} <= set(res.steps["steps"])     # a step under a millisecond is left out
    assert abs(sum(res.steps["steps"].values()) - res.steps["seconds"]) < 0.05
    assert passes.hours(led)[f"{NOW:%Y-%m-%dT%H}"]["passes"] == 1


# --- a step on a cadence of its own ---------------------------------------------------------------------------------
PACED = ("jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n"
         "  proposals:\n    with: watch\n    every: hour\n"
         "  rotation:\n    with: watch\n")


def test_a_step_with_a_cadence_of_its_own_runs_in_the_first_pass_of_each_due_time(made, tmp_path, monkeypatch):
    path, folder, _ = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "l.db")
    ran = []
    real = proposals.run
    monkeypatch.setattr(proposals, "run", lambda *a, **k: ran.append(a[-1]) or real(*a, **k))
    jobs = schedule.parse(PACED)
    hour = NOW.replace(minute=0)
    for minutes in (3, 4, 59, 60, 61, 125):
        res = quiet_pass(pol, led, hour + timedelta(minutes=minutes), jobs=jobs)
        assert ("proposals" in res.steps["skipped"]) == (minutes in (4, 59, 61))
    assert ran == [hour + timedelta(minutes=m) for m in (3, 60, 125)]
    ran.clear()
    for minutes in (126, 127):                                  # no cadence of its own: every pass, as before
        quiet_pass(pol, led, hour + timedelta(minutes=minutes), jobs=schedule.parse(PACED.replace("    every: hour\n", "")))
    assert len(ran) == 2


def test_with_the_watch_every_10_seconds_a_step_keeps_its_own_cadence(made, tmp_path, monkeypatch):
    """STK-4785: the watch passes every 10 seconds; a step that reads GitHub or the cloud keeps the cadence its row
    gives it (a merge check every 2 minutes), so the shorter cadence adds no call of theirs."""
    path, folder, _ = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "l.db")
    ran = []
    real = proposals.run
    monkeypatch.setattr(proposals, "run", lambda *a, **k: ran.append(a[-1]) or real(*a, **k))
    jobs = schedule.parse(PACED.replace("every: minute", "every: 10 seconds").replace("every: hour", "every: 2 minutes"))
    assert {j.name: j.every for j in jobs} == {"watch": "10 seconds", "proposals": "2 minutes", "rotation": "10 seconds"}
    start = NOW.replace(minute=0)
    for k in range(25):                                         # 4 minutes and 10 seconds of passes
        quiet_pass(pol, led, start + timedelta(seconds=10 * k), jobs=jobs)
    assert ran == [start + timedelta(minutes=m) for m in (0, 2, 4)]


def test_only_a_step_that_is_whole_in_itself_takes_a_cadence():
    jobs = {j.name: j for j in schedule.parse(PACED)}
    assert (jobs["proposals"].every, jobs["proposals"].with_, jobs["proposals"].paced) == ("hour", "watch", True)
    assert (jobs["rotation"].every, jobs["rotation"].paced) == ("minute", False)        # its job's cadence
    assert not jobs["proposals"].runnable                       # no scheduler runs it: the watch's pass does
    with pytest.raises(PolicyError, match="jobs.dispatch.every: a job done `with` another runs when that one does. "
                                          "Only these steps of the watch's pass take a cadence of their own: proposals"):
        schedule.parse(PACED + "  dispatch:\n    with: watch\n    every: 10 minutes\n")
    with pytest.raises(PolicyError, match="jobs.rotation.at: a job done `with` another runs when that one does"):
        schedule.parse(PACED + "    at: \"09:00\"\n")
    day = schedule.parse(PACED.replace("every: hour", "every: day\n    at: \"06:00\""))
    assert next((j.every, j.at) for j in day if j.name == "proposals") == ("day", "06:00")


def test_the_default_pack_proposes_rule_changes_once_an_hour():
    job = next(j for j in schedule.load(schedule.DEFAULT_PACK) if j.name == "proposals")
    assert (job.with_, job.every, job.paced) == ("watch", "hour", True)
    assert set(schedule.PACED) >= {j.name for j in schedule.load(schedule.DEFAULT_PACK) if j.paced}


# --- the limits are rows ---------------------------------------------------------------------------------------------
def test_the_limits_are_rows_of_the_schedule():
    assert schedule.load(schedule.DEFAULT_PACK).limits == schedule.Limits(
        silent=timedelta(minutes=15), failing=timedelta(minutes=30), slow=timedelta(minutes=15),
        watch=timedelta(minutes=15))
    assert schedule.parse(PACED).limits == schedule.Limits()    # a file without them: the defaults
    jobs = schedule.parse("limits:\n  silent: 45 minutes\n  slow: 2 hours\n  failing: 0 minutes\n  watch: 5 minutes\n"
                          "  watch_failing: 4 passes in 1 hour\n  push_missed: 1 change in a day\n" + PACED)
    assert jobs.limits == schedule.Limits(silent=timedelta(minutes=45), failing=timedelta(0), slow=timedelta(hours=2),
                                          watch=timedelta(minutes=5), failing_passes=4,
                                          failing_within=timedelta(hours=1), push_missed=1)
    assert schedule.limits_of([j for j in jobs]) == schedule.Limits()       # a plain list carries none
    for text, said in (("limits:\n  quiet: 5 minutes\n", "limits.quiet is not a limit (silent, failing, slow, watch, watch_failing, push_missed)"),
                       ("limits:\n  slow: soon\n", "limits.slow is a length of time, like 15 minutes or 2 hours"),
                       ("limits:\n  push_missed: 10\n", "limits.push_missed is a number of changes in a day, like 10"),
                       ("limits: 5\n", "`limits` maps silent, failing, slow and watch to a length of time, like 15 minutes, watch_failing")):
        with pytest.raises(PolicyError) as e:
            schedule.parse(text + PACED)
        assert said in str(e.value)


def test_a_job_is_silent_after_the_schedules_own_limit(tmp_path):
    from mandately.core import queue
    led = SQLiteLedger(tmp_path / "l.db")
    pol = team_rules(tmp_path)
    text = "jobs:\n  leaks:\n    every: hour\n    run: mand leaks\n"
    hour = NOW.replace(minute=0)
    led.set_mark("schedule:leaks", queue.Run("leaks", hour - timedelta(hours=1), hour - timedelta(hours=1),
                                             hour - timedelta(hours=1), 0).mark())

    def silent(jobs, minutes):
        return [n.kind for n in notify.notices(notify.Settings(), pol, led, hour + timedelta(minutes=minutes), jobs)
                if n.kind == "schedule.silent"]
    assert silent(schedule.parse(text), 14) == [] and silent(schedule.parse(text), 16) == ["schedule.silent"]
    longer = schedule.parse("limits:\n  silent: 40 minutes\n" + text)
    assert silent(longer, 16) == [] and silent(longer, 41) == ["schedule.silent"]
    found = health.check(pol, led, hour + timedelta(minutes=16), hour - timedelta(days=1), jobs=longer)
    assert "failed_jobs" not in [f.kind for f in found]
    found = health.check(pol, led, hour + timedelta(minutes=41), hour - timedelta(days=1), jobs=longer)
    assert "failed_jobs" in [f.kind for f in found]


# --- passes longer than the cadence are told, once ------------------------------------------------------------------
class Chat:
    name, writes = "chat", True

    def __init__(self):
        self.got: list[Notice] = []

    def push(self, n: Notice) -> None:
        self.got.append(n)


def slow_pass(led, at: datetime, took: float, every: int = 60) -> None:
    clock = Clock()
    steps = passes.Steps(led, at, every=every, clock=clock)
    steps.lap("proposals")
    clock.t += took * 0.5
    steps.lap("merge-check")
    clock.t += took * 0.3
    steps.lap("dispatch")
    clock.t += took * 0.2
    steps.end()


def test_passes_longer_than_the_cadence_are_told_once_they_have_lasted_the_limit(tmp_path):
    """The case: ten passes of 74 to 88 seconds on a one-minute cadence. One slow pass is no notice (a slow answer from
    the board); the limit's length of them is one notice, once, and it goes when a pass fits again."""
    led = SQLiteLedger(tmp_path / "l.db")
    pol = team_rules(tmp_path)
    chat, conf = Chat(), notify.Settings()
    jobs = schedule.parse("limits:\n  slow: 10 minutes\n" + PACED)

    def run(at):
        led.set_cursor("watch:board", at)                       # the watch passes: only its pace is told
        return notify.run([chat], conf, pol, led, at, True, jobs)
    slow_pass(led, NOW, 88)
    since = NOW.isoformat()
    assert passes.slow(led) == {"since": since, "every": 60, "seconds": 88.0,
                                "steps": [["proposals", 44.0], ["merge-check", 26.4], ["dispatch", 17.6]]}
    assert run(NOW + timedelta(minutes=1)).pushed == [] and chat.got == []
    for m in range(1, 10):
        slow_pass(led, NOW + timedelta(minutes=m), 74 + m)
    assert json.loads(led.marks(passes.SLOW)[passes.SLOW]) == {"since": since, "every": 60}     # set once: it stands
    assert run(NOW + timedelta(minutes=9)).pushed == []
    assert run(NOW + timedelta(minutes=10)).pushed == [f"chat: pass.slow:{since}"]
    [n] = chat.got
    assert (n.kind, n.text) == ("pass.slow", (
        "The watch's passes have taken longer than their cadence of 60 seconds since 2 November 2026 02:00 UTC: the "
        "last took 83 seconds. Its slowest steps: proposals 41.5 s, merge-check 24.9 s, dispatch 16.6 s. Give a slow "
        "step a cadence of its own in schedule.yml, or lengthen the watch's.").replace(
            "2 November 2026 02:00", f"{NOW.day} {NOW:%B %Y %H:%M}"))
    slow_pass(led, NOW + timedelta(minutes=11), 90)
    assert run(NOW + timedelta(minutes=12)).pushed == [] and len(chat.got) == 1          # once
    found = {f.kind: f for f in health.check(pol, led, NOW + timedelta(minutes=12), NOW - timedelta(days=1), jobs=jobs)}
    assert found["slow_pass"].at == NOW and found["slow_pass"].data["seconds"] == 90.0
    assert core_lines.health_line(found["slow_pass"], NOW, 24).startswith(
        "The watch's passes take too long: longer than their cadence of 60 seconds since ")
    slow_pass(led, NOW + timedelta(minutes=13), 41)             # a pass fits again
    assert passes.slow(led) is None and led.marks(passes.SLOW) == {}
    run(NOW + timedelta(minutes=14))
    assert led.marks("notify:") == {}                           # its mark goes with its fact
    slow_pass(led, NOW + timedelta(minutes=20), 70)             # a new spell is a new notice, after its own limit
    assert run(NOW + timedelta(minutes=31)).pushed == [f"chat: pass.slow:{(NOW + timedelta(minutes=20)).isoformat()}"]


def test_a_rule_row_decides_whether_slow_passes_are_pushed(tmp_path):
    led = SQLiteLedger(tmp_path / "l.db")
    pol = team_rules(tmp_path)
    slow_pass(led, NOW, 88)
    conf = notify.settings({"rules": [{"id": "slow", "when": ["kind_pass.slow"], "then": "hold",
                                       "why": "the health page shows it"}]})
    chat = Chat()
    led.set_cursor("watch:board", NOW + timedelta(minutes=16))
    res = notify.run([chat], conf, pol, led, NOW + timedelta(minutes=16), True, schedule.parse(PACED))
    assert res.held == [f"chat: pass.slow:{NOW.isoformat()}"] and chat.got == []


def test_a_pass_with_no_cadence_known_is_never_slow(tmp_path):
    led = SQLiteLedger(tmp_path / "l.db")
    slow_pass(led, NOW, 500, every=None)
    assert passes.slow(led) is None and passes.last(led)["seconds"] == 500.0
