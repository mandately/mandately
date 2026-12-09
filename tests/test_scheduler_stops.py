"""A stopped scheduler is told once, and its restart tells nothing more (STK-3484).

The real case, 14 November 2026 (UTC), a team's schedule of about 21 jobs on a Hatchet worker. The worker stopped at
16:36:36, after the minute jobs started at 16:36:00, and at 16:52:21 one notice said the schedule had stopped. The
worker started again at 16:56:26 and ran each job at its next due time, never the ones it missed: the minute jobs at
once, for 16:56. The watch's pass whose `now` was 16:56:21 read the notices after they had started, so the one notice no
longer held, and the jobs every 5 and 10 minutes, which had missed 16:40 and would run next at 17:00, were told one by
one: eight notices in one pass for a stop already told. All eight were gone at 17:00, when those jobs ran.

The control plane this is carried over from told a stopped clock once (its tools/clock_watch.py) and had no rule per job,
so nothing is ported: this corrects Mandately's own rule. The scheduler's gap (no start of its jobs for more than twice
its shortest cadence) is kept on the ledger whether it was told or not: a stop shorter than `limits.silent` is never
told, yet after it the same burst came (the orchestrator's review).

The same day the worker stopped at 21:42:44 and started again at 22:02:50: one notice, and nothing at the restart. Then,
with a job started every minute, the beat recorded two gaps that were none: the readings come at their own times, 40 to
80 seconds apart, so two in a row saw starts at 22:03:00 and 22:05:01, then 22:07:00 and 22:09:00, and the rule then
read a gap from that jump. Each moved `resumed` on, so a job that stopped for good after them was not told while they
kept coming. A gap now opens only at a reading that finds the scheduler silent, and closes at the first that sees it
start again.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from mandately.core import notify, queue, schedule
from mandately.core.ledger import SQLiteLedger

from test_job_notices import Chat
from test_reads import team_rules

UTC = timezone.utc
MINUTE = timedelta(minutes=1)
FIVE = ("prodread", "liveness", "waiting")
TEN = ("isolation", "skills", "agent-data", "restart-idle", "follow-main")
LIVE = ("limits:\n  silent: 15 minutes\n  failing: 30 minutes\njobs:\n"
        + "".join(f"  {n}:\n    every: minute\n    run: scripts/{n}.py\n" for n in ("rerun", "hostfetch"))
        + "".join(f"  {n}:\n    every: 5 minutes\n    run: scripts/{n}.py\n" for n in FIVE)
        + "".join(f"  {n}:\n    every: 10 minutes\n    run: scripts/{n}.py\n" for n in TEN)
        + "  facts-daily:\n    every: day\n    at: \"06:05\"\n    run: scripts/facts_daily.py\n"
        + "  notices:\n    every: 5 minutes\n    run: mand health --push\n    outside: true\n")


def at(h: int, m: int, s: int = 0) -> datetime:
    return datetime(2026, 11, 14, h, m, s, tzinfo=UTC)


STOPPED, STARTED = at(16, 36, 36), at(16, 56, 26)       # the real stop
SCHEDULER = f"schedule.silent:scheduler:{at(16, 36).isoformat()}"


@pytest.fixture
def pol(tmp_path):
    return team_rules(tmp_path)


def live(pol, stops=((STOPPED, STARTED),), until=at(17, 20), daily="06:05", dead=None, skipped=(), on=True,
         led=None, start=at(16, 30), reads=None, lag=None):
    """The worker and the watch, minute by minute from `start` to `until`. The worker is up but in its `stops`
    (stopped, started), runs each job for its due times while it is up, and on starting runs at once the jobs due in
    that minute, as the live worker ran the minute jobs for 16:56 at 16:56:26; it skips the minutes in `skipped`, and a
    job in `dead` runs no more from that time. The outside job's own timer runs it on its due times. The watch's pass
    each minute has `now` 21 seconds in, and its notices step runs after that minute's jobs started, as on the live
    stack. With `reads`, the readings come at those times instead (the watch's passes and `mand health --push`, each at
    its own time), each after every start up to its time and none after, to the last of them; and the worker starts the
    jobs of a minute `lag(minute)` into it, as the live worker started them at 22:05:01.763365. Returns the ledger, each
    push as (the reading's now, its key), the scheduler's beat mark after each reading, and the chat."""
    jobs = schedule.parse(LIVE.replace("06:05", daily))
    led, chat, tz, dead = led or SQLiteLedger(), Chat(), pol.tz, dead or {}
    late = lag or (lambda m: timedelta())

    def fire(job, due, t):
        queue.fire(led, job, due, lambda argv: 0, iter([t, t + timedelta(seconds=2)]).__next__)
    if not queue.runs(led):
        for job in jobs:                                # before the first minute: each job ran for its last due time
            due = schedule.last_due(job, start - MINUTE, tz)
            fire(job, due, due)
    starts, m = [], start                               # (when a reading sees it, job, due, started)
    while m <= (reads[-1] if reads else until):
        for job in jobs:
            due = schedule.last_due(job, m, tz)
            if due != m:
                continue
            if job.outside:
                t = m                                   # its own timer runs it when the scheduler does not
            elif m in skipped:
                continue
            elif all(not (a <= m < b) for a, b in stops):
                t = m + late(m)
            else:                                       # on starting, the jobs due in its first minute
                t = next((b for _, b in stops if m <= b < m + MINUTE), None)
            if t is not None and not (job.name in dead and t >= dead[job.name]):
                starts.append((m if reads is None else t, job, due, t))
        m += MINUTE
    starts.sort(key=lambda s: s[0])
    passes = reads or [start + k * MINUTE + timedelta(seconds=21) for k in range((until - start) // MINUTE + 1)]
    pushed, beats, i = [], {}, 0
    for now in passes:
        while i < len(starts) and starts[i][0] <= now:
            fire(*starts[i][1:])
            i += 1
        led.set_cursor("watch:board", now)              # the watch passes
        before = len(chat.got)
        notify.run([chat], notify.Settings(), pol, led, now, on, jobs)
        pushed += [(now, n.key) for n in chat.got[before:]]
        beats[now] = {k: json.loads(v) for k, v in led.marks("beat:").items()}
    return led, pushed, beats, chat


GAPS = (75, 45, 55, 65, 75, 75, 40, 60, 80, 50, 70, 45, 65, 55, 80, 40)   # seconds between readings, in turn
LAGS = {at(22, 3): 158_676, at(22, 5): 1_763_365, at(22, 6): 189_899, at(22, 7): 114_523, at(22, 9): 534_152,
        at(22, 10): 1_503_681}          # the live worker's starts after the minute, in microseconds, 2026-11-14


def jittered(first: datetime, until: datetime) -> list[datetime]:
    """Readings from `first` to `until`, 40 to 80 seconds apart in GAPS' irregular turn."""
    out = [first]
    while out[-1] + timedelta(seconds=GAPS[(len(out) - 1) % len(GAPS)]) <= until:
        out.append(out[-1] + timedelta(seconds=GAPS[(len(out) - 1) % len(GAPS)]))
    return out


def lag(m: datetime) -> timedelta:
    """How late the worker starts the jobs of minute `m`: the live worker's own where the ledger showed them, else
    under 2 seconds in an irregular turn."""
    return timedelta(microseconds=LAGS.get(m, m.minute * 389_000 % 1_900_000))


def straddles(beats) -> list[tuple[datetime, datetime]]:
    """The pairs of readings in a row whose newest starts are more than 2 minutes and less than 3 apart, while the
    scheduler ran every minute: the readings straddled a minute."""
    seen = [datetime.fromisoformat(b[notify.BEAT]["beat"]) for b in beats.values()]
    return [(a, b) for a, b in zip(seen, seen[1:]) if 2 * MINUTE < b - a < 3 * MINUTE]


def told(led) -> list[str]:
    """The keys of the schedule.silent notices whose marks are still on the ledger."""
    return [k.split(":", 2)[2] for k in led.marks("notify:") if k.split(":", 2)[2].startswith("schedule.silent")]


# --- the real case --------------------------------------------------------------------------------------------------
def test_the_real_stop_is_one_notice_and_its_restart_tells_nothing(pol):
    led, pushed, _, chat = live(pol)
    assert pushed == [(at(16, 52, 21), SCHEDULER)]
    assert chat.got[0].text == ("The schedule has stopped: none of its jobs has started since 14 November 2026 16:36 "
                                "UTC, and 2 missed their time (`rerun`, `hostfetch`). Check that `mand schedule` is "
                                "running.")
    assert told(led) == []
    runs = queue.runs(led)
    assert all(runs[n].due >= at(17, 0) for n in ("rerun", "hostfetch", *FIVE, *TEN))     # every job ran again


def test_a_job_that_stays_stopped_after_the_restart_is_told_once_when_it_missed_its_next_time(pol):
    """It missed 17:00, a due time after the restart: by 17:15 the stop is no reason, and it is told on its own."""
    _, pushed, _, chat = live(pol, dead={"follow-main": STARTED})
    assert pushed == [(at(16, 52, 21), SCHEDULER),
                      (at(17, 15, 21), f"schedule.silent:follow-main:{at(16, 30).isoformat()}")]
    assert chat.got[1].text == ("The scheduled job `follow-main` last ran for 14 November 2026 16:30 UTC, and missed 14 "
                                "November 2026 17:00 UTC. Check that `mand schedule` is running.")


def test_a_daily_run_the_stop_took_is_told_on_its_own(pol):
    """The worker runs each job at its next due time, so a daily run that fell inside the stop comes again only the
    next day: told at once, once, while the jobs every 5 and 10 minutes are not."""
    _, pushed, _, chat = live(pol, daily="16:45", until=at(17, 40))
    assert pushed == [(at(16, 52, 21), SCHEDULER),
                      (at(17, 0, 21), f"schedule.silent:facts-daily:{(at(16, 45) - timedelta(days=1)).isoformat()}")]
    assert chat.got[1].text == ("The scheduled job `facts-daily` last ran for 13 November 2026 16:45 UTC, and missed 14 "
                                "November 2026 16:45 UTC. Check that `mand schedule` is running.")


def test_without_a_stop_a_job_that_stopped_is_told_once_after_the_limit(pol):
    _, pushed, _, _ = live(pol, stops=(), dead={"agent-data": at(16, 41)})
    assert pushed == [(at(17, 5, 21), f"schedule.silent:agent-data:{at(16, 40).isoformat()}")]


# --- a stop shorter than the limit ------------------------------------------------------------------------------------
def test_a_stop_shorter_than_the_limit_tells_nothing_before_or_after(pol):
    """Three minutes across 16:40, and just under 15 (the orchestrator's review): the minute jobs never reach the limit,
    so the stop is not told, and the jobs every 10 minutes, which missed 16:40 and 16:50, run next at 17:00. On main's
    code they were told one by one from 16:55: five notices for a stop that nobody was told about and that was over."""
    led, pushed, _, _ = live(pol, stops=((at(16, 38, 36), at(16, 41, 36)),))
    assert pushed == []
    led, pushed, beats, _ = live(pol, stops=((STOPPED, at(16, 51, 30)),))
    assert pushed == [] and told(led) == []
    runs = queue.runs(led)
    assert {n: runs[n].due for n in TEN} == dict.fromkeys(TEN, at(17, 20))       # each ran at 17:00, and on since
    assert beats[at(16, 51, 21)][notify.BEAT]["gap"] == {"since": at(16, 36).isoformat(),
                                                             "resumed": at(16, 51, 30).isoformat()}
    _, pushed, _, _ = live(pol, stops=((STOPPED, at(16, 51, 30)),), dead={"follow-main": at(16, 51, 30)})
    assert pushed == [(at(17, 15, 21), f"schedule.silent:follow-main:{at(16, 30).isoformat()}")]


def test_one_skipped_minute_is_no_gap(pol):
    _, pushed, beats, _ = live(pol, stops=(), skipped={at(16, 40)}, until=at(17, 0))
    assert pushed == [] and all("gap" not in b[notify.BEAT] for b in beats.values())
    assert [beats[at(16, m, 21)][notify.BEAT]["beat"] for m in (39, 40, 41)] == \
        [at(16, 39).isoformat(), at(16, 39).isoformat(), at(16, 41).isoformat()]


# --- two stops ------------------------------------------------------------------------------------------------------
def test_two_stops_in_a_row_are_two_notices_and_a_job_stopped_between_them_is_told_once(pol):
    """`skills` runs at 17:00 and stops for good: the first stop's gap does not hide it, and it is told once, on its
    own. The second stop is one notice of its own, with `skills` left out of it (it missed a time before the
    scheduler's last start), so its notice stays, and nothing is told again at the second restart."""
    second = (at(17, 30, 36), at(17, 55, 26))
    led, pushed, _, chat = live(pol, stops=((STOPPED, STARTED), second), dead={"skills": at(17, 5)}, until=at(18, 30))
    assert pushed == [(at(16, 52, 21), SCHEDULER), (at(17, 25, 21), f"schedule.silent:skills:{at(17, 0).isoformat()}"),
                      (at(17, 46, 21), f"schedule.silent:scheduler:{at(17, 30).isoformat()}")]
    assert "2 missed their time (`rerun`, `hostfetch`)" in chat.got[2].text
    assert told(led) == [f"schedule.silent:skills:{at(17, 0).isoformat()}"]   # still silent, still told once


def test_a_second_stop_before_the_jobs_had_their_chance_is_one_with_the_first(pol):
    """Back at 16:56:26, stopped again at 16:58:36 before 17:00, the first time the jobs every 5 and 10 minutes could
    run: they are part of the second stop's one notice, and nothing is told when it ends. Had the first gap gone 30
    minutes after it ended, by the clock, it would have gone during the second stop, and those eight told one by one."""
    second = (at(16, 58, 36), at(17, 21, 26))
    led, pushed, beats, _ = live(pol, stops=((STOPPED, STARTED), second), until=at(17, 55))
    assert pushed == [(at(16, 52, 21), SCHEDULER),
                      (at(17, 14, 21), f"schedule.silent:scheduler:{at(16, 58).isoformat()}")]
    assert beats[at(17, 21, 21)][notify.BEAT] == {"beat": at(17, 21, 26).isoformat(), "gap": {
        "since": at(16, 36).isoformat(), "resumed": at(17, 21, 26).isoformat()}}
    assert told(led) == []


# --- readings at their own times ------------------------------------------------------------------------------------
READS = jittered(at(16, 30, 30), at(17, 30))        # 16:30:30, 16:31:45, 16:32:30, ... 17:29:35
LAST = at(16, 36) + lag(at(16, 36))                 # the minute jobs' start before the stop: 16:36:00.704


def test_readings_a_minute_apart_find_no_gap_while_the_scheduler_runs(pol):
    """The live case, 14 November 2026 after the restart: the scheduler started its jobs every minute and the readings
    came 40 to 80 seconds apart, so the one at 22:03:50 saw 22:03:00.158676 and the next, at 22:05:05, saw
    22:05:01.763365, 2 minutes 1.6 seconds later; 22:07:00.114523 then 22:09:00.534152 likewise. The first rule read
    each such pair as a gap and moved `resumed` on each time. No reading found the scheduler silent: there is none."""
    reads = jittered(at(22, 3, 50), at(22, 27, 30))
    _, pushed, beats, _ = live(pol, stops=(), start=at(22, 0), reads=reads, lag=lag)
    assert straddles(beats) == [(m + lag(m), n + lag(n)) for m, n in (
        (at(22, 3), at(22, 5)), (at(22, 7), at(22, 9)), (at(22, 11), at(22, 13)), (at(22, 22), at(22, 24)))]
    assert pushed == [] and [b[notify.BEAT] for b in beats.values() if "gap" in b[notify.BEAT]] == []


def test_a_real_stop_read_at_their_own_times_is_one_gap_and_one_notice(pol):
    """The real stop, read 40 to 80 seconds apart. The gap opens at 16:38:40, the first reading more than 2 minutes
    after the last start (16:36:00.704), and closes at 16:57:05, the first to see a start after it: the restart's
    16:56:26 had no reading before 16:57:01.273 started, so that is its `resumed`. It goes at 17:28:45, the first
    reading whose beat is 30 minutes past that. The readings straddle a minute three times after the restart: none is
    a gap."""
    led, pushed, beats, _ = live(pol, reads=READS, lag=lag)
    assert min(r for r in READS if r - LAST > 2 * MINUTE) == at(16, 38, 40)
    gaps, before = [], "none"
    for now, b in beats.items():
        if b[notify.BEAT].get("gap") != before:
            before = b[notify.BEAT].get("gap")
            gaps.append((now, before))
    resumed = at(16, 57) + lag(at(16, 57))
    assert gaps == [(at(16, 30, 30), None), (at(16, 38, 40), {"since": LAST.isoformat()}),
                    (at(16, 57, 5), {"since": LAST.isoformat(), "resumed": resumed.isoformat()}),
                    (at(17, 28, 45), None)]
    assert pushed == [(at(16, 52), f"schedule.silent:scheduler:{LAST.isoformat()}")] and told(led) == []
    assert [b for _, b in straddles(beats)] == [at(17, m) + lag(at(17, m)) for m in (2, 4, 8)]


def test_a_job_that_stops_five_minutes_after_the_restart_is_told_once_on_time(pol):
    """`liveness` runs for 17:00 and stops for good at 17:01:26, 5 minutes after the restart. It missed 17:05, so it is
    told at 17:20:30, the first reading at or after 17:20. The first rule moved `resumed` to 17:08:01.212 with the false
    gaps after the restart, and told it only at 17:25:45, once it had missed 17:10 too."""
    _, pushed, _, chat = live(pol, reads=READS, lag=lag, dead={"liveness": at(17, 1, 26)})
    assert pushed == [(at(16, 52), f"schedule.silent:scheduler:{LAST.isoformat()}"),
                      (at(17, 20, 30), f"schedule.silent:liveness:{at(17, 0).isoformat()}")]
    assert chat.got[1].text == ("The scheduled job `liveness` last ran for 14 November 2026 17:00 UTC, and missed 14 "
                                "November 2026 17:05 UTC. Check that `mand schedule` is running.")


def test_without_a_stop_a_job_that_stopped_is_told_on_time_whatever_the_readings(pol):
    """`agent-data` runs for 16:40 and stops for good: it missed 16:50, so it is told at 17:05:00, a reading on the dot.
    The first rule read six straddled minutes as gaps from 16:44:00, and told it only at 17:25:45."""
    _, pushed, beats, _ = live(pol, stops=(), reads=READS, lag=lag, dead={"agent-data": at(16, 41)})
    assert len(straddles(beats)) == 6
    assert pushed == [(at(17, 5), f"schedule.silent:agent-data:{at(16, 40).isoformat()}")]


# --- the mark -------------------------------------------------------------------------------------------------------
def test_the_beat_moves_a_gap_opens_closes_once_and_goes_after_twice_the_limit(pol):
    """The gap opens at the first pass that finds no start for more than 2 minutes, and stays open, with no `resumed`,
    until the pass that sees the scheduler start again."""
    _, _, beats, _ = live(pol, until=at(17, 40))
    beat = {now: b[notify.BEAT] for now, b in beats.items()}
    opened = {"since": at(16, 36).isoformat()}
    gap = {"since": at(16, 36).isoformat(), "resumed": STARTED.isoformat()}
    assert beat[at(16, 35, 21)] == {"beat": at(16, 35).isoformat()}                 # before the stop
    assert beat[at(16, 37, 21)] == {"beat": at(16, 36).isoformat()}                 # 1:21 since the last start
    assert beat[at(16, 38, 21)] == {"beat": at(16, 36).isoformat(), "gap": opened}  # 2:21: it opens
    assert beat[at(16, 45, 21)] == {"beat": at(16, 36).isoformat(), "gap": opened}  # during it
    assert beat[at(16, 56, 21)] == {"beat": STARTED.isoformat(), "gap": gap}        # the pass that saw it start again
    assert beat[at(17, 10, 21)] == {"beat": at(17, 10).isoformat(), "gap": gap}
    assert [b.get("gap") for b in beat.values() if b.get("gap")] == [opened] * 18 + [gap] * 31     # open from 16:38,
    assert beat[at(17, 26, 21)]["gap"] == gap and beat[at(17, 27, 21)] == {"beat": at(17, 27).isoformat()}  # to 17:26


def test_the_watch_week_keeps_the_beat_and_pushes_nothing(pol):
    """With writes off nothing is pushed and no notice's mark is kept, but the beat is: so the first pass with writes on,
    here 16:58, knows the gap and tells nothing. Without the beat kept in the watch week it would have seen no gap,
    and told the eight jobs."""
    led, pushed, beats, _ = live(pol, on=False, until=at(16, 57))
    assert pushed == [] and led.marks("notify:") == {}
    gap = {"since": at(16, 36).isoformat(), "resumed": STARTED.isoformat()}
    assert beats[at(16, 57, 21)][notify.BEAT]["gap"] == gap
    _, pushed, _, _ = live(pol, led=led, start=at(16, 58))
    assert pushed == []


def test_the_watch_and_the_pass_outside_it_keep_the_same_beat(pol, monkeypatch):
    """Both call `run` (the watch's pass and `mand health --push`), each at its own time. At the restart the first to
    read the runs closes the gap, the other reads the same and writes nothing, and neither tells a job."""
    led, pushed, _, _ = live(pol, until=at(16, 55))
    jobs = schedule.parse(LIVE)
    for name in ("rerun", "hostfetch"):                 # the worker starts again
        queue.fire(led, next(j for j in jobs if j.name == name), at(16, 56), lambda argv: 0, lambda: STARTED)
    writes, real = [], led.set_mark
    monkeypatch.setattr(led, "set_mark", lambda name, value: (writes.append(name), real(name, value)))
    chat = Chat()
    for now in (at(16, 56, 30), at(16, 56, 40), at(16, 56, 40)):    # health --push, then the watch, then again
        notify.run([chat], notify.Settings(), pol, led, now, True, jobs)
    assert writes.count(notify.BEAT) == 1 and chat.got == [] and pushed == [(at(16, 52, 21), SCHEDULER)]
    assert json.loads(led.marks(notify.BEAT)[notify.BEAT]) == {"beat": STARTED.isoformat(), "gap": {
        "since": at(16, 36).isoformat(), "resumed": STARTED.isoformat()}}
