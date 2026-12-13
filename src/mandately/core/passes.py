# SPDX-License-Identifier: BUSL-1.1
"""The steps of a pass of the watch, each timed and each on its cadence (STK-3484).

The control plane this is carried over from ran each step as a job of its own, on its own cadence, and kept every
step's pass as a row (`POST /ledger/pass {step, ok, duration_ms, summary}`, its cp/bridge.py). The watch runs its steps
in one pass, so the pass keeps the same record itself:

- Each step is timed. `lap(name)` starts a step; the time until the next lap is that step's. The last pass is kept as
  `pass:last` ({at, seconds, every, steps: {name: seconds}, skipped, out}), and each hour's passes are summed in
  `pass:hour:<hour>` ({passes, seconds, longest, over, steps: {name: [runs, seconds, longest]}}), kept KEEP_HOURS, for
  the pages. Both are kept aside (core.reads `set_aside`): beside the ledger, never a row or a mark, so no report counts
  them and a pass that records nothing still moves no screen.
- What a step waited on outside is kept with it: `out` ({step: {host: [calls, seconds]}}) in `pass:last` and summed in
  the hour, from the count every request adds to (adapters.base `outside`). A step's seconds less its `out` is its own
  work, so a slow step says whether to make fewer calls or to do less. A host that answered some of the calls "not
  modified" (a conditional read of what had not changed, which GitHub does not count against its rate limit) has a
  third number, those calls, apart from the rest: [calls, seconds, unchanged], `calls` counting them too (STK-4775).
- What the pass recorded is kept in `pass:last` with its times (STK-4492, UI17: a screen reads it, never `mand watch`'s
  terminal): `read`, the events read; `recorded`, the new transitions they made (the two numbers `mand watch` prints
  for the pass, cli/watch_lines.py `said`, read from this record); `transitions` and `rows`, every entry recorded on
  the ledger while the pass ran and the rows they touched; `refused`, the units of work the rules refused in them;
  `redactions` and `redacted`, the credentials core.engine removed before recording, by kind and field
  ([kind, field, count], at most NAMED_MOST pairs; never a value); and `chain`, the chain's check over those entries
  (evidence.chain `first_break`), read by seq from the last link the pass before held, that link checked again
  (core.reads `tail`), so no pass reads the chain whole: {holds, since (the seq the checks start from: the last entry
  before the watch's first kept check), upto and link (where the next pass starts, and the stored hash it holds
  there: the last entry that held, or a last link that broke), checked (the entries read now), erased (the entries
  retention removed, each leaving its link), and, when it does not hold, broke (the seq) and why}. A last link
  changed or gone since the pass before checked it breaks there, and a break stands on every pass until it is
  explained, as the check starts again at the last link that held. On a ledger that is not a store there is no seq
  to read by, and the record keeps `read` and `recorded` alone.
- A pass that fails whole (it raised before or while it ran: the rules did not load, the board gave no answer) is
  kept by the watch's loop (`failed`) in the mark `pass:failed`: {since, times, fired, last, why, trace}, `times` the
  failed passes within schedule.yml `limits.watch_failing`'s window of the last, `since` the first of the spell they
  make (a failed pass within the window of the one before stays in it), `fired` the time the spell first held the
  limit's number of failed passes within the window, and `trace` the last frames of where it raised (`trace`: file,
  line, function and its line of code, never a value). A pass that ends drops the mark once a whole window passed with
  no failed pass (`passed`). core.notify tells a spell that fired once (`watch.failing`, `failing`), good passes
  between its failed ones or not: from 14:05 to 19:41 on 2026-11-16 every other pass failed on one bug, and a count of
  failed passes in a row, reset by each good one, never reached 3 (STK-3765). One failed pass is a network's bad
  minute, which the next one heals.
- A source of the watch that cannot be connected (a chat, an alerts source, the cloud, a spend source whose token is
  not on this machine) is left out and the rest of the pass runs. Each is kept as the mark
  `unconnected:<where>` ({since, why}) by the watch's loop (`keep_unconnected`), told at once (`source.silent`) and
  shown by core.health, until it connects.
- A step has its own cadence when its `with: watch` job in schedule.yml gives one (`every`, and `at` for a day): `due`
  says whether the step runs in this pass, once per due time, as a scheduled job runs (core.queue). Its last due time is
  the mark `step:<name>`. A step with no cadence of its own runs every pass. Only the steps in PACED can wait a pass:
  each is whole in itself, so a pass without it loses nothing a later step reads.
- How near real time the watch is, as the pass's own numbers (STK-4785): `heard(source, happened)` takes each event of
  the board or git the pass recorded, with when it happened by its source, and the pass keeps the seconds from then to
  its record. `pass:last` keeps `lag` ({source: [events, median, longest]}), and each hour sums the passes' seconds
  (`took`) and each source's (`lag`: {source: counts}) as counts by EDGES, the upper bounds of their bins, the last
  one open. `measures` reads the hours of a window back: the passes' median and 95th percentile, each the upper bound
  of the bin it falls in, and each source's, with how many passes ran longer than the cadence. An event the pass read
  again and recorded nothing for (a page of the overlap) is not heard: only a new record counts.
- A pass longer than the watch's cadence sets the mark `pass:slow` ({since, every}), which stands from the first such
  pass until one fits again; how long the last one took and its slowest steps are `pass:last`'s. core.notify tells it
  once it has lasted schedule.yml's `limits.slow` (`pass.slow`), and core.health shows it.
"""
from __future__ import annotations

import json
import statistics
import time
import traceback
from bisect import bisect_left
from collections import Counter
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Callable, Sequence

from mandately.adapters.base import OUTSIDE
from mandately.core import reads, said
from mandately.evidence import chain, redact
from mandately.core.schedule import PACED, Job, Limits, last_due

LAST = "pass:last"
HOUR = "pass:hour:"
SLOW = "pass:slow"
STEP = "step:"
KEEP_HOURS = 14 * 24            # the hours of passes the pages can draw
SLOWEST = 3                     # the steps a slow pass names
FAILED = "pass:failed"
UNCONNECTED = "unconnected:"
WHY_MOST = 400
FRAMES = 5                      # the last frames of a failed pass's traceback that its record keeps
TRACE_MOST = 1000
REDACTED = "evidence.redacted"  # core.engine's rule for a credential it removed before recording an event
NAMED_MOST = 50                 # the (kind, field) pairs of a pass's redactions its record names, the most
SOURCES = ("board", "git")      # the sources whose events' time to their record a pass keeps (`heard`)
# The upper bounds of the bins the hours count the passes' seconds and the events' in, the last bin open (`measures`):
# whole seconds near the targets (a pass under 10 s, a board change within 5, a GitHub change within about 15).
EDGES = (0.5, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 45, 60, 90, 120, 180, 300, 600, 1800, 3600)


class Steps:
    """One pass's steps. `jobs` is the schedule (its `with` jobs name the steps that have a cadence), `every` the
    seconds between the starts of two passes (None when not known: nothing is called slow), `began` the monotonic time
    the pass started at, when the caller started it before this."""

    def __init__(self, ledger, now: datetime, jobs: Sequence[Job] = (), tz: tzinfo | None = None,
                 every: int | None = None, began: float | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.ledger, self.now, self.tz, self.every, self.clock = ledger, now, tz, every, clock
        self.paced = {j.name: j for j in jobs if j.with_ and j.paced and j.name in PACED}
        self.began = clock() if began is None else began
        self.at, self.name = self.began, "start"
        self.seconds: dict[str, float] = {}
        self.skipped: list[str] = []
        self.out: dict[str, dict[str, list]] = {}   # step -> host -> [calls, seconds, unchanged] it waited on outside
        self.outside = {k: _counts(v) for k, v in OUTSIDE.items()}
        self.before = reads.last_seq(ledger)        # the chain's last entry before the pass: what it records follows
        self.lags: dict[str, list[float]] = {}      # source -> seconds from each event it heard to its record

    def heard(self, source: str, happened: datetime) -> None:
        """An event of `source` that happened at `happened` is recorded now: its seconds to the record are kept, by the
        pass's clock from `now` (never below 0: a source's clock ahead of ours). Only the board's and git's."""
        if source in SOURCES:
            at = self.now + timedelta(seconds=self.clock() - self.began)
            self.lags.setdefault(source, []).append(max(0.0, (at - happened).total_seconds()))

    def lap(self, name: str) -> None:
        """The step `name` starts here; the step before it ends."""
        t = self.clock()
        self.seconds[self.name] = self.seconds.get(self.name, 0.0) + (t - self.at)
        for host, now in list(OUTSIDE.items()):
            now, was = _counts(now), self.outside.get(host) or [0, 0.0, 0]
            if now[0] > was[0]:
                got = self.out.setdefault(self.name, {}).setdefault(host, [0, 0.0, 0])
                for i in range(3):
                    got[i] += now[i] - was[i]
            self.outside[host] = now
        self.at, self.name = t, name

    def due(self, name: str) -> bool:
        """Does the step `name` run in this pass? Always, unless schedule.yml gives it a cadence of its own: then once
        per due time, the first pass at or after it. Asked once a pass; the answer is kept as the step's last run."""
        job = self.paced.get(name)
        if job is None:
            return True
        due = last_due(job, self.now, self.tz)
        raw = self.ledger.marks(f"{STEP}{name}").get(f"{STEP}{name}")
        try:
            last = datetime.fromisoformat(raw) if raw else None
        except ValueError:
            last = None
        if last is not None and last >= due:
            self.skipped.append(name)
            return False
        self.ledger.set_mark(f"{STEP}{name}", due.isoformat())
        return True

    def end(self, read: int | None = None, recorded: int | None = None) -> dict:
        """The pass ends: its steps' times are kept, and whether it fitted its cadence; given what it read, with what it
        recorded and the chain's check over it, timed as the step `chain` (`kept`). Returns `pass:last`."""
        kept = {}
        if read is not None:
            self.lap("chain")
            kept = recorded_in(self.ledger, self.before, read, recorded or 0, (last(self.ledger) or {}).get("chain"))
        self.lap("end")
        self.seconds.pop("end", None)
        total = self.clock() - self.began
        steps = {k: round(v, 3) for k, v in self.seconds.items() if v >= 0.0005}
        out = {step: {host: _said(n, s, u) for host, (n, s, u) in hosts.items()} for step, hosts in self.out.items()}
        lag = {k: [len(v), round(_median(v), 3), round(max(v), 3)] for k, v in sorted(self.lags.items())}
        record = {"at": self.now.isoformat(), "seconds": round(total, 3), "every": self.every, "steps": steps,
                  "skipped": self.skipped, **({"out": out} if out else {}), **({"lag": lag} if lag else {}), **kept}
        reads.set_aside(self.ledger, LAST, record, self.now)
        over = self.every is not None and total > self.every
        self._hour(total, steps, over, out)
        self._slow(over)
        return record

    def _hour(self, total: float, steps: dict[str, float], over: bool, out: dict[str, dict[str, list]]) -> None:
        hour = self.now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        name = f"{HOUR}{hour:%Y-%m-%dT%H}"
        kept = reads.aside(self.ledger, HOUR)
        h = kept.get(name) if isinstance(kept.get(name), dict) else {}
        h["passes"] = int(h.get("passes") or 0) + 1
        h["seconds"] = round(float(h.get("seconds") or 0) + total, 3)
        h["longest"] = round(max(float(h.get("longest") or 0), total), 3)
        h["over"] = int(h.get("over") or 0) + (1 if over else 0)
        h["took"] = _binned(h.get("took"), [total])
        for source, secs in self.lags.items():
            h.setdefault("lag", {})[source] = _binned((h.get("lag") or {}).get(source), secs)
        by = h.setdefault("steps", {})
        for step, s in steps.items():
            runs, secs, longest = by.get(step) or (0, 0.0, 0.0)
            by[step] = [runs + 1, round(secs + s, 3), round(max(longest, s), 3)]
        for step, hosts in out.items():
            kept_out = h.setdefault("out", {}).setdefault(step, {})
            for host, got in hosts.items():
                was, got = _counts(kept_out.get(host) or ()), _counts(got)
                kept_out[host] = _said(was[0] + got[0], was[1] + got[1], was[2] + got[2])
        reads.set_aside(self.ledger, name, h, self.now)
        oldest = f"{HOUR}{hour - timedelta(hours=KEEP_HOURS):%Y-%m-%dT%H}"
        for old in kept:
            if old < oldest:
                reads.set_aside(self.ledger, old, None)

    def _slow(self, over: bool) -> None:
        raw = self.ledger.marks(SLOW).get(SLOW)
        if not over:
            if raw is not None:
                self.ledger.set_mark(SLOW, None)
        elif raw is None:                           # set once: the mark stands as it is while the passes stay slow
            self.ledger.set_mark(SLOW, json.dumps({"since": self.now.isoformat(), "every": self.every},
                                                  sort_keys=True))


def _binned(kept, values, edges: tuple = EDGES) -> list[int]:
    """`kept`, the counts by the bins of `edges` (one more for the open last), with `values` counted in: a pass's
    seconds by EDGES, or a screen's time to content by cli/reports.py `SEEN_MS`."""
    counts = [int(x) for x in kept] if isinstance(kept, list) and len(kept) == len(edges) + 1 else [0] * (len(edges) + 1)
    for v in values:
        counts[bisect_left(edges, v)] += 1
    return counts


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def _bound(counts: list[int], share: float, edges: tuple = EDGES) -> float | None:
    """The upper bound of the bin of `edges` the `share` quantile of `counts` falls in (None for the open last bin, or
    none)."""
    n = sum(counts)
    if not n:
        return None
    rank, seen = share * n, 0
    for i, c in enumerate(counts):
        seen += c
        if seen >= rank:
            return edges[i] if i < len(edges) else None
    return None


def measures(ledger, since: datetime, until: datetime) -> dict:
    """How near real time the watch was from `since` to `until`, from the kept hours that start in that window (UTC
    hours, so a window is read by whole hours): {hours, passes, over, pass, board, git}, `pass` and each source as
    {n, median, p95}, each quantile the upper bound of its bin in EDGES ("at most"), None past the last bound or with
    nothing counted. `over` is how many passes ran longer than the cadence. Hours kept before the counts began
    (STK-4785) add to `passes` and `over` alone."""
    took, lag = [0] * (len(EDGES) + 1), {s: [0] * (len(EDGES) + 1) for s in SOURCES}
    read_hours, n, over = 0, 0, 0
    first = since.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for hour, h in sorted(hours(ledger).items()):
        at = datetime.fromisoformat(f"{hour}:00:00+00:00")
        if not (first <= at < until):
            continue
        read_hours, n, over = read_hours + 1, n + int(h.get("passes") or 0), over + int(h.get("over") or 0)
        took = [a + b for a, b in zip(took, _binned(h.get("took"), []))]
        for s in SOURCES:
            lag[s] = [a + b for a, b in zip(lag[s], _binned((h.get("lag") or {}).get(s), []))]
    return {"hours": read_hours, "passes": n, "over": over, "pass": spread(took), **{s: spread(lag[s]) for s in SOURCES}}


def spread(counts) -> dict:
    """{n, median, p95} of counts kept by EDGES' bins (an hour's `took`, or a source's `lag`), as `measures` gives them."""
    counts = _binned(counts, [])
    return {"n": sum(counts), "median": _bound(counts, 0.5), "p95": _bound(counts, 0.95)}


def _counts(kept) -> list:
    """[calls, seconds, unchanged] of a host's count as kept, which an older record kept without `unchanged`."""
    got = list(kept or ())
    return [int(got[0]) if got else 0, float(got[1]) if len(got) > 1 else 0.0, int(got[2]) if len(got) > 2 else 0]


def _said(calls: int, seconds: float, unchanged: int) -> list:
    """A host's count as a record keeps it: [calls, seconds], and `unchanged` only when some calls were."""
    return [calls, round(seconds, 3)] + ([unchanged] if unchanged else [])


def recorded_in(ledger, before: int | None, read: int, recorded: int, checked: dict | None) -> dict:
    """What a pass recorded after the chain's entry `before` and the chain's check over it (the module docstring),
    going on from `checked`, the pass before's. Only `read` and `recorded` on a ledger that is not a store."""
    out: dict = {"read": read, "recorded": recorded}
    if before is None:
        return out
    going = isinstance(checked, dict) and isinstance(checked.get("upto"), int) and checked["upto"] <= before
    start = checked["upto"] if going else before
    got = reads.tail(ledger, start)
    if got is None:
        return out
    prev, entries = got
    mine = [t for seq, t in entries if seq > before and not isinstance(t, chain.Erased)]
    found = Counter((str((t.data or {}).get("kind") or "credential"), str((t.data or {}).get("field") or ""))
                    for t in mine if t.rule == REDACTED)
    out.update(transitions=len(mine), rows=len({t.row_id for t in mine}),
               refused=len({t.row_id for t in mine if t.verdict == "refuse"}), redactions=sum(found.values()),
               redacted=[[kind, where, n] for (kind, where), n in sorted(found.items())][:NAMED_MOST],
               chain=_check(ledger, start, prev, entries, checked if going else None))
    return out


def _check(ledger, start: int, prev: str, entries: list, checked: dict | None) -> dict:
    """The chain's check over `entries`, from seq `start`, the last link the check before held (that link checked
    again), linked to `prev`: as `recorded_in` keeps it (the module docstring)."""
    from mandately.core import migrations
    was = (checked or {}).get("link")
    first = entries[0] if entries else None
    if was is not None and (first is None or first[0] != start):
        found = (start, f"seq {start}, the last link checked, is no longer on the ledger")
    elif was is not None and first[1].hash != was:
        found = (start, f"the chain breaks at seq {start}: the last link checked changed after it was checked")
    else:
        found = chain.first_break(entries, migrations.fill, prev)
    good = entries if found is None else [e for e in entries if e[0] < found[0]]
    upto, link = (good[-1][0], good[-1][1].hash) if good else (start, was)
    out = {"holds": found is None, "since": (checked or {}).get("since", start), "upto": upto, "link": link,
           "checked": len(entries), "erased": reads.erased(ledger)}
    return out if found is None else {**out, "broke": found[0], "why": found[1]}


def last(ledger) -> dict | None:
    """The last pass as it was kept, or None."""
    got = reads.aside(ledger, LAST).get(LAST)
    return got if isinstance(got, dict) else None


def slow(ledger) -> dict | None:
    """The passes longer than the watch's cadence that stand now, or None: {since, every}, with the last pass's
    `seconds` and its SLOWEST `steps` ([name, seconds], slowest first) when that pass was kept."""
    got = said._read(ledger.marks(SLOW).get(SLOW))
    if not got or not got.get("since"):
        return None
    took = last(ledger) or {}
    steps = sorted((took.get("steps") or {}).items(), key=lambda x: -x[1])[:SLOWEST]
    return {**got, "seconds": took.get("seconds"), "steps": [[k, round(v, 1)] for k, v in steps]}


def hours(ledger) -> dict[str, dict]:
    """Each kept hour's passes, by the hour's start in UTC (`2026-11-13T20`), oldest first."""
    return {k.removeprefix(HOUR): v for k, v in reads.aside(ledger, HOUR).items() if isinstance(v, dict)}


def trace(err: BaseException) -> str:
    """Where a failed pass raised: the last FRAMES frames of its traceback, one a line, `file:line in function: code`,
    the file from the package's folder on. Never a local's value."""
    lines = []
    for f in traceback.extract_tb(err.__traceback__)[-FRAMES:]:
        at = f.filename.replace("\\", "/")
        at = at[at.rindex("/mandately/") + 1:] if "/mandately/" in at else at.rsplit("/", 1)[-1]
        lines.append(f"{at}:{f.lineno} in {f.name}: {(f.line or '').strip()}")
    return "\n".join(lines + [f"{type(err).__name__}: {err}"])


def failed(ledger, now: datetime, why: str, where: str = "", limits: Limits | None = None) -> dict:
    """A pass failed whole: kept in its spell (the module docstring), with `why` and `where` (`trace`), each cut and
    anything shaped like a secret taken out."""
    limits = limits or Limits()
    was = said._read(ledger.marks(FAILED).get(FAILED)) or {}
    last = _when(was.get("last"))
    same = last is not None and now - last < limits.failing_within      # within the window of the one before
    times = [t for t in (was.get("times") or []) if same and now - datetime.fromisoformat(t) < limits.failing_within]
    times.append(now.isoformat())
    kept = {"since": was.get("since") if same and was.get("since") else now.isoformat(), "times": times,
            "fired": (was.get("fired") if same else None) or
            (now.isoformat() if len(times) >= limits.failing_passes else None),
            "last": now.isoformat(), "why": redact.text(" ".join(str(why).split()))[0][:WHY_MOST],
            "trace": redact.text(str(where))[0][-TRACE_MOST:]}
    ledger.set_mark(FAILED, json.dumps(kept, sort_keys=True))
    return kept


def passed(ledger, now: datetime | None = None, limits: Limits | None = None) -> None:
    """A pass ended: the spell of failed passes goes once a whole window passed with none (at once without `now`)."""
    got = said._read(ledger.marks(FAILED).get(FAILED))
    last = _when((got or {}).get("last"))
    if got is not None and (now is None or last is None or now - last >= (limits or Limits()).failing_within):
        ledger.set_mark(FAILED, None)


def failing(ledger, now: datetime | None = None, limits: Limits | None = None) -> dict | None:
    """The spell of failed passes that fired and stands at `now` (its last within the window), or None: {since, count
    (the failed passes within the window of its last), fired, last, why, trace, within}."""
    limits = limits or Limits()
    got = said._read(ledger.marks(FAILED).get(FAILED))
    last = _when((got or {}).get("last"))
    if not got or not got.get("fired") or last is None or (now is not None and now - last >= limits.failing_within):
        return None
    return {**got, "count": len(got.get("times") or []), "within": limits.failing_within}


def _when(raw) -> datetime | None:
    try:
        return datetime.fromisoformat(raw) if raw else None
    except (TypeError, ValueError):
        return None


def keep_unconnected(ledger, left: dict[str, str], now: datetime) -> None:
    """`left`: each source the watch could not connect in this pass, by where it is named in connections.yml, with
    why. One that is new is kept from now; one that connected goes."""
    marks = ledger.marks(UNCONNECTED)
    for where, why in left.items():
        was = said._read(marks.get(f"{UNCONNECTED}{where}")) or {}
        why = redact.text(" ".join(str(why).split()))[0][:WHY_MOST]
        if was.get("why") != why or not was.get("since"):
            ledger.set_mark(f"{UNCONNECTED}{where}", json.dumps({"since": was.get("since") or now.isoformat(),
                                                                 "why": why}, sort_keys=True))
    for name in marks.keys() - {f"{UNCONNECTED}{where}" for where in left}:
        ledger.set_mark(name, None)


def unconnected(ledger) -> list[dict]:
    """The sources left out of the watch now, oldest first: {where, since, why}."""
    out = [{"where": name.removeprefix(UNCONNECTED), **got} for name, raw in ledger.marks(UNCONNECTED).items()
           if (got := said._read(raw)) and got.get("since")]
    return sorted(out, key=lambda d: (d["since"], d["where"]))


