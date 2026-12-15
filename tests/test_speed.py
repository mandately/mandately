# SPDX-License-Identifier: BUSL-1.1
"""The page's speed check (STK-5468, the epic STK-5450): each view's first read on the fixture ledger, its answer
gzipped as the page sends it (cli/admin.py `_send`) and the time the stack takes to build it with nothing stored, held to
the record main keeps (`RECORD`) and to the limits every view is to come under.

- The fixture ledger: the Busy scenario's (tests/stack_page.py `scenario`: the made week of 120 requests with a real
  ledger's long data), its history copied back in time to TIMES as long (tests/test_reads.py `grow`: 11,420 rows and
  42,808 transitions, near a working team's 38,500), read at `MADE`, signed in as Ann, the owner.
- A view's first read: each read the page keeps for a screen (tests/stack_page.py `kept_routes`, every `page.Kept`, the
  rules forming included) and the reads a view opens with that the page builds in each request (`MORE`).
- Its size: the answer's bytes gzipped at cli/admin.py `GZIP_LEVEL`. Its time: the CPU time the request takes in this
  process, where the stack's server runs as a thread (`time.process_time`), with every stored screen behind the ledger
  (a mark moved first), the least of `ROUNDS`, scaled by the record's time for every view over this run's (`scaled`),
  for a faster or slower box. The wall clock follows the box's load: on one box the whole moved from 5.6 to 8.2 s, and
  a view's share past GROW in 2 of 5 runs of the same code; two runs side by side under a load of 7 took 5,445 and
  5,672 ms of CPU, each large view within 6%. So a view that grows against the others fails here, and a change that
  slows every view alike is the pass lane's and the limits' to catch. The collector's full sweeps (generation 2) are
  taken out of every time (`sweep`, as scripts/pass_bench.py `Collections` takes them out of a pass's steps): one walks
  every object the process holds, not the view's, took 160 to 220 ms here and landed in about half the rounds of
  `/api/flows`' and `/api/forming`'s builds, so whether a round had one moved a build by 15% (STK-5662).
- It fails when a view's size moves more than GROW from its record (bigger or smaller: the record is main's, so a change
  that moves one records it, `MAND_SPEED_RECORD=1`), or its time grows more than GROW (or NOISE times this run's spread)
  and FLOOR_MS past its record; when a view is over `LIMIT_KB` or `LIMIT_MS` and `NOT_YET` does not name it; and when a
  view `NOT_YET` names is under both by GROW (take it off: the list only shrinks; build 4b's second item, STK-5474,
  emptied it, and a view over a limit now fails).
- A time over its record is timed again, `ROUNDS` more of every view, up to `AGAIN` times, each view's least kept: a
  moment of the box's passes, and a view that grew is slower in every round.
- A time is read against the runner's own noise, not one run against main's record alone (STK-5816): its limit is GROW
  or NOISE times this run's spread (`spread`), whichever is more. The spread is how far this run's times sit from their
  records once scaled, the median over every time the record holds at FLOOR_MS or more: beside other loads a view's share
  moves, and six runs here (two alone, four at once on 8 cores) put it at 2.4 to 5.1%, the furthest time 13% off (a view of
  tens of ms, which FLOOR_MS covers), the builds behind 9% at most. A quiet run is judged by GROW as before; a noisy one
  widens the limit with its noise. A view that grew stands out of the spread, and the median holds while one view or a few
  move: the Flows build 20% slower (1642 ms against 1368) fails while the spread is under 8%, 24% slower under 10%.
- A view whose answer carries a file `.publish-exclude` keeps private (`PRIVATE`) has its size held to the record only
  where that file is in the copy: the published tree's tests run without it (tests/publish_test.sh).
- A slow part built behind its page (cli/page.py `Kept.behind`, the rules forming, STK-5472) answers as kept and is read
  again in the keeper's queue: its first read is what the page waits for, timed as any view's, and the queue's build
  (`built`, its CPU time while the queue settles, never in another view's time) is held to its record as a time is, not
  to the limits.

`MAND_SPEED_RECORD=1 python3 -m pytest tests/test_speed.py` writes this run's numbers as the record; `MAND_SPEED_OUT=<file>`
writes them to a file of their own (the before and after of a change). The record's times are each view's median of four
runs, three beside the suite at `-n 4` (`MAND_SPEED_OUT`; a full suite, or since STK-5662 a twelfth part of it each,
`--shard K/12`): a run alone puts the large views low, and a full suite's load raised them 3 to 7%."""
from __future__ import annotations

import gc
import gzip
import json
import os
import statistics
import time
from pathlib import Path

import pytest

from mandately.cli import admin
from mandately.core import passes, reads
from mandately.core.ledger import SQLiteLedger
from stack_page import kept_routes, made_weeks, scenario, scenario_files  # noqa: F401 - fixtures
from test_signin import call, multica, sign_in  # noqa: F401 - fixtures

RECORD = Path(__file__).parent / "fixtures" / "speed.json"
MORE = ("/api/issue?key=WX-3", "/api/issue-history?key=WX-3", "/api/files", "/api/you", "/api/upgrade",
        *(f"/api/{r}?name=Launch" for r in ("project", "project-progress", "project-changes")),
        *(f"/api/loop{r}?loop=event:reactions.after" for r in ("", "-rule", "-runs")),
        "/api/files?tab=how-work-moves", "/api/connection?key=github",
        "/api/flows-pull-requests-settings?part=open", "/api/flows-incidents-settings?part=open",
        "/api/flows-ships-settings?part=deploy",
        *(f"/api/file-{r}?path=lifecycle.yml" for r in ("head", "form", "text", "pack", "versions")),
        "/api/roles", "/api/skills", "/api/record-standards", *(f"/api/agent{r}?path=agents/builder.md" for r in (
            "", "-work", "-capabilities", "-settings")), *(f"/api/role{r}?path=roles/builder.md" for r in ("", "-settings")))
ROUNDS = 4
AGAIN = 2
TIMES = 10
GROW = 0.10                     # the most a view may move from its record: 10%
FLOOR_MS = 50                   # and its time by this much too, as a run of tens of milliseconds moves that much
NOISE = 2                       # or a time by this many times this run's spread, where that is more (`spread`)
MARGIN = 0.25                   # a view NOT_YET names comes off once under both limits by this much: one near a limit
#                                 moves across it from run to run (Work > Ships: 258 to 367 ms)
LIMIT_KB, LIMIT_MS = 50, 300    # every view's first read is to come under both (STK-5450's done-when)
# The views over a limit on the fixture, each with the build that brings it under: empty since STK-5474 (4b's second
# item), when Flows > Issues drew its diagram first and Work > Ships read its deploys behind it.
NOT_YET: dict[str, str] = {}
# Record's Standards shows each pack's standards mapping (cli/record.py `standards`), private until the lawyer's read
# (STK-2972): its own read since STK-5473.
PRIVATE = {"/api/record-standards": Path(admin.__file__).parents[1] / "packs" / "default" / "standards.yml"}


def _moved(srv) -> None:
    """A change of the ledger, so every stored screen is behind it and the next read of each builds it."""
    led = SQLiteLedger(srv.ledger)
    try:
        led.set_mark("speed:round", str(time.perf_counter_ns()))
    finally:
        led.db.close()


def _passed(srv) -> None:
    """The watch's pass, kept as a pass keeps it (core.passes `LAST`) at the stack's clock: the read tables' first build
    drops it, and on a stack the watch's next pass keeps it again within a minute, so a past week settles (cli/overview.py
    `settled`) and the numbers keep it once."""
    led = SQLiteLedger(srv.ledger)
    try:
        reads.set_aside(led, passes.LAST, {"at": srv.keeper.clock().isoformat()})
    finally:
        led.db.close()


def measure(srv, out: dict[str, dict] | None = None) -> dict[str, dict]:
    """Each view's first read on the fixture ledger: {route: {"kb": its answer gzipped, "ms": its least time with
    nothing stored}}; given `out`, ROUNDS more of every view, each least time kept."""
    if out is None:
        from test_reads import grow
        led = SQLiteLedger(srv.ledger)
        try:
            grow(led, TIMES)
        finally:
            led.db.close()
        out = {}
    h = sign_in(srv, "tok-ann")[0]
    routes = [*kept_routes(), *MORE]
    queued: dict = {}                                   # a part built behind: held here, built after its answer
    srv.keeper.queue = lambda key, rules, compute: queued.update({key: (rules, compute)})
    swept, began = [0.0], [0.0]                         # the full sweeps' CPU ms so far, and the open one's start

    def sweep(phase: str, info: dict) -> None:
        if info["generation"] == 2:
            if phase == "start":
                began[0] = time.process_time()
            else:
                swept[0] += (time.process_time() - began[0]) * 1000

    def cpu() -> float:
        """The process's CPU ms without the collector's full sweeps (module docstring)."""
        return time.process_time() * 1000 - swept[0]
    gc.callbacks.append(sweep)
    try:
        for n in range(ROUNDS + 1):                     # the first warm: the snapshot read, every module loaded
            _moved(srv)
            for r in routes:
                t0 = cpu()
                status, _, data = call(srv, "GET", r, headers=h)
                took = cpu() - t0
                assert status == 200, (r, data)
                t1 = cpu()
                with srv.keeper.opened() as led:        # its build, on its own clock and in no other view's time
                    for key, (rules, compute) in queued.items():
                        srv.keeper.refresh(led, key, rules, compute, need=False, tell=True)
                built = cpu() - t1
                if n:
                    kb = len(gzip.compress(json.dumps(data).encode(), admin.GZIP_LEVEL)) / 1000
                    got = out.setdefault(r, {"kb": round(kb, 1), "ms": took})
                    got["ms"] = round(min(got["ms"], took))
                    if queued:
                        got["built"] = round(min(got.get("built", built), built))
                queued.clear()
            if not n:
                _passed(srv)                            # the watch passed since the first build, as on a stack
    finally:
        gc.callbacks.remove(sweep)
    return out


def scaled(views: dict[str, dict], record: dict) -> dict[str, dict]:
    """`views` with each time scaled by the record's time for every view over this run's (module docstring)."""
    factor = sum(v["ms"] for v in record["views"].values()) / max(1, sum(v["ms"] for v in views.values()))
    return {r: {**v, **{k: v[k] * factor for k in ("ms", "built") if k in v}} for r, v in views.items()}


def spread(views: dict[str, dict], record: dict) -> float:
    """This run's spread: the median of how far each time `scaled` sits from its record, over the times the record holds
    at FLOOR_MS or more (module docstring); 0 where there are none."""
    far = [abs(v[k] / was[k] - 1) for r, v in scaled(views, record).items() if (was := record["views"].get(r))
           for k in ("ms", "built") if k in v and was.get(k, 0) >= FLOOR_MS]
    return statistics.median(far) if far else 0.0


def judge(views: dict[str, dict], record: dict, unsized=()) -> list[str]:
    """What fails, in words: each view (its time `scaled`) against its record, by GROW or NOISE times this run's
    `spread`, and against the limits, and the list of views not moved yet against what is over them; a view `unsized`
    names is not held to its record's size."""
    noise = spread(views, record)
    wrong, grow = [], max(GROW, NOISE * noise)
    slower = f"this run's spread {noise:.0%}, more than {grow:.0%} slower"
    for r, v in sorted(scaled(views, record).items()):
        was, ms = record["views"].get(r), v["ms"]
        if was is None:
            wrong.append(f"{r}: no record; run MAND_SPEED_RECORD=1 python3 -m pytest tests/test_speed.py")
            continue
        if r not in unsized and abs(v["kb"] - was["kb"]) > max(GROW * was["kb"], 0.5):
            wrong.append(f"{r}: {v['kb']} KB gzipped against {was['kb']} KB on main, more than {GROW:.0%} apart; record "
                         "it with MAND_SPEED_RECORD=1 if the change means it")
        if ms > was["ms"] * (1 + grow) + FLOOR_MS:
            wrong.append(f"{r}: built in {ms:.0f} ms against {was['ms']} ms on main, {slower}")
        if "built" in was and v.get("built", 0) > was["built"] * (1 + grow) + FLOOR_MS:
            wrong.append(f"{r}: built behind in {v['built']:.0f} ms against {was['built']} ms on main, {slower}")
        if (v["kb"] > LIMIT_KB or ms > LIMIT_MS) and r not in NOT_YET:
            wrong.append(f"{r}: {v['kb']} KB gzipped and {ms:.0f} ms, over {LIMIT_KB} KB or {LIMIT_MS} ms, and not "
                         "named in NOT_YET")
        if r in NOT_YET and v["kb"] < LIMIT_KB * (1 - MARGIN) and ms < LIMIT_MS * (1 - MARGIN):
            wrong.append(f"{r}: {v['kb']} KB gzipped and {ms:.0f} ms, under both limits now: take it off NOT_YET")
    return wrong


@pytest.mark.parametrize("scenario", ["Busy"], indirect=True)
def test_each_views_first_read_holds_to_mains_record_and_the_limits(scenario):
    record = json.loads(RECORD.read_text())
    unsized = [r for r, f in PRIVATE.items() if not f.exists()]
    views = measure(scenario)
    for _ in range(AGAIN):
        if not any(w.endswith("slower") for w in judge(views, record, unsized)):
            break
        measure(scenario, views)
    for env, path in (("MAND_SPEED_OUT", os.environ.get("MAND_SPEED_OUT")), ("MAND_SPEED_RECORD", str(RECORD))):
        if os.environ.get(env):
            Path(path).write_text(json.dumps({"views": views}, indent=1, sort_keys=True) + "\n")
    assert judge(views, record, unsized) == []


def test_the_judge_names_a_view_that_grew_one_over_a_limit_and_one_listed_that_came_under(monkeypatch):
    monkeypatch.setitem(NOT_YET, "/api/flows", "a view not moved yet")
    record = {"views": {"/api/a": {"kb": 10, "ms": 100}, "/api/flows": {"kb": 120, "ms": 900},
                        "/api/b": {"kb": 2, "ms": 20}, "/api/c": {"kb": 3, "ms": 30}}}
    views = {"/api/a": {"kb": 11.5, "ms": 200}, "/api/flows": {"kb": 120, "ms": 1800},   # a box half as fast
             "/api/b": {"kb": 2, "ms": 280}, "/api/c": {"kb": 60, "ms": 60}, "/api/new": {"kb": 1, "ms": 0}}
    assert judge(views, record) == [
        "/api/a: 11.5 KB gzipped against 10 KB on main, more than 10% apart; record it with MAND_SPEED_RECORD=1 if the "
        "change means it",
        "/api/b: built in 126 ms against 20 ms on main, this run's spread 10%, more than 21% slower",
        "/api/c: 60 KB gzipped against 3 KB on main, more than 10% apart; record it with MAND_SPEED_RECORD=1 if the "
        "change means it",
        "/api/c: 60 KB gzipped and 27 ms, over 50 KB or 300 ms, and not named in NOT_YET",
        "/api/new: no record; run MAND_SPEED_RECORD=1 python3 -m pytest tests/test_speed.py"]
    assert judge({"/api/flows": {"kb": 1, "ms": 280}}, {"views": {"/api/flows": {"kb": 1, "ms": 280}}}) == []
    assert judge({"/api/flows": {"kb": 30, "ms": 100}}, {"views": {"/api/flows": {"kb": 120, "ms": 100}}}) == [
        "/api/flows: 30 KB gzipped against 120 KB on main, more than 10% apart; record it with MAND_SPEED_RECORD=1 if "
        "the change means it",
        "/api/flows: 30 KB gzipped and 100 ms, under both limits now: take it off NOT_YET"]
    # a view without its private file in this copy: its size goes unheld, its time and the limits still hold
    assert judge({"/api/a": {"kb": 6, "ms": 100}}, {"views": {"/api/a": {"kb": 9, "ms": 100}}}, ["/api/a"]) == []
    assert judge({"/api/a": {"kb": 60, "ms": 100}}, {"views": {"/api/a": {"kb": 9, "ms": 100}}}, ["/api/a"]) == [
        "/api/a: 60 KB gzipped and 100 ms, over 50 KB or 300 ms, and not named in NOT_YET"]
