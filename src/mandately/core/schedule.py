# SPDX-License-Identifier: BUSL-1.1
"""The schedule: every job Mandately runs again and again, and how often, as `schedule.yml`.

    jobs:
      watch:
        every: minute               # N seconds, minute, N minutes, hour, N hours, day, week or month
        run: mand watch --once      # the command it runs: `mand ...`, or a command of the team's own
      hygiene:
        every: hour
        run: python3 scripts/hygiene.py   # run as written, in the rules' checkout
      timeouts:
        every: minute
        later: STK-2688             # not runnable yet: the issue that builds it; nothing runs it until then
      runs:
        with: watch                 # done by that job's pass, at its cadence
      proposals:
        with: watch                 # a step of the pass with a cadence of its own: the first pass at or after each
        every: hour                 # due time does it, the others leave it out (the steps in PACED take one)
      report:
        title: Weekly report        # optional: its name as a person reads it on Loops (the job's own name without it)
        does: Writes the week's report.   # optional: one line on what it does, as Loops shows it
        every: week
        day: friday                 # for week a weekday (default monday), for month a day from 1 to 28 (default 1)
        at: "09:00"                 # for day, week and month: the time, quoted, in the machine's time zone

      dispatch:
        with: watch
        must: Released work reaches its agents here.   # a must-have: the page locks it, and a draft may not remove it

      baseline:
        every: hour
        run: mand baseline          # `unless: recorded`: runs only while no baseline is recorded. `mand baseline` is the
        unless: recorded            # only command that takes it, and the queue adds its `--if-none`; a person's Run now
                                    # measures again and replaces the recorded one (`Job.asked_run`, STK-4550)

      facts:
        every: day
        at: "05:55"
        run: scripts/facts.py
        empty: 3                    # the exit code its command ends with when it ran and had nothing to do though it
                                    # should have: told at once as `job.empty`, where any other code but 0 is a failure
      notices:
        every: 5 minutes
        run: mand health --push
        outside: true               # `mand schedule install` also gives it a timer of its own, outside the scheduler,
                                    # so it still runs, and tells, when the scheduler has stopped

    limits:                         # optional: when a late, failing or slow thing is told (core.notify, core.health)
      silent: 15 minutes            # a job's run this late after its due time: the job is silent
      failing: 30 minutes           # a job whose runs have failed for this long, the last one too: the job is failing
      slow: 15 minutes              # the watch's passes longer than its cadence for this long: the pass is slow
      watch_failing: 3 passes in 30 minutes   # this many failed passes of the watch within this long: it is failing

Optional, like prices.yml: a team's `.mandately/` without it gets the default pack's file, and one of its own replaces
that file whole (its `limits` too: a key a team's file leaves out takes LIMITS' value). `load` returns the list of jobs
(`Jobs`, with the file's `limits`) for a scheduler to read (adapters/base.py `Scheduler`: the
ledger-backed queue in core/queue.py, Hatchet in adapters/hatchet.py); `last_due` is the time a job last fell due, which
both read so a job runs once per due time; `crontab` and `systemd_units` render it for one machine, leaving out the jobs
that are not runnable yet and naming them in a comment. A mistake raises PolicyError naming the file, the line and the
key.

A job marked `must` is one the engine needs, such as `watch` and the jobs its pass does: the default pack marks them,
with why. The stack's page shows each with a Must-have badge instead of a remove button, and refuses a draft that
removes one (`must_haves`), as it does selection.yml's must-have rows.

A cadence in seconds (`10 seconds`: 5 at least, dividing the minute evenly) is for a job that must follow what changed
within seconds, such as the watch, whose pass then starts that long after the last one started (STK-4785). Mandately's
stack runs its watch and dashboards as loops that wait their cadence, to the second; on one machine the queue ticks at
the shortest such cadence, a systemd timer fires to the second, and cron, whose floor is a minute, runs the job's
line once for each part of the minute after a `sleep`. Hatchet's crons and its beat take whole minutes, so there a job
every N seconds runs once a minute.

A `run` is a command and its words, quoted as a shell quotes them, with no shell syntax (`|`, `&&`, `;`, `>`, `$`):
the queue and Hatchet run its words as a process (cli/schedule `job_runner`), and only cron's shell would read that
syntax, so a job that needs it runs a script. A `mand` command runs with the `mand` the schedule names; any other runs
as written, in the rules' checkout, with the jobs' environment.
"""
from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path

import yaml

from mandately.core import schema
from mandately.core.policy import DEFAULT_PACK, PolicyError
from mandately.core.yamlio import yaml_load

FILE = "schedule.yml"     # its keys, their shapes and their words: admin/schemas/schedule.yml.json
# The steps of the watch's pass that take a cadence of their own (`with: watch` and `every`): each is whole in itself,
# so a pass that leaves one out loses nothing a later step reads (core.passes `due`, core.watch).
PACED = ("proposals", "merge-check", "steward-canary", "boxes", "inboxes", "rotation", "stays")
# When a late, failing or slow thing is told, in seconds, where the file gives no `limits` key for it. `silent` is the
# stack's healthcheck's floor for the watch too (cli/up.py WATCH_PASSED); `failing` the control plane's rule for a step
# that failed every pass for 30 minutes (its dashboards' ledger-rules.yml `cp-three-failed-passes`).
LIMITS = {"silent": 15 * 60, "failing": 30 * 60, "slow": 15 * 60, "watch": 15 * 60}
# `watch_failing`: this many failed passes of the watch within this many seconds, good ones between them or not, is a
# failing watch (core.passes, STK-3765). New: the control plane's rule counted a step's failed passes in a row.
WATCH_FAILING = (3, 30 * 60)
LENGTH = re.compile(r"(0|[1-9][0-9]*) (minute|minutes|hour|hours)")
PASSES = re.compile(r"([1-9][0-9]*) (?:pass|passes) in (.+)")
UNITS = ("minute", "hour", "day", "week", "month")
SHORTEST = 5                            # the shortest cadence in seconds: a pass a second apart would read nothing new
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MAND = ("mand", "mandately")            # a command's first word that runs Mandately itself
SHELL = re.compile(r"[|&;<>()$`\\\n]")  # shell syntax: cron's shell reads it, the queue's process does not
PLAIN = "/usr/bin/env "                 # before a command of the team's own in a systemd unit, which finds a program
                                        # by an absolute path or a bare name only, never `scripts/hygiene.py`

# Where one machine keeps the checkout, the tokens and `mand`, as the install guide names them; cron reads $HOME,
# systemd's user units %h.
CRON_PATHS = {"repo": "$HOME/src/your-repo", "env": "$HOME/.config/mandately/env", "mand": "$HOME/.local/bin/mand"}
SYSTEMD_PATHS = {"repo": "%h/src/your-repo", "env": "%h/.config/mandately/env", "mand": "%h/.local/bin/mand"}


@dataclass(frozen=True)
class Job:
    name: str
    every: str              # 10 seconds, minute, 10 minutes, hour, 2 hours, day, week or month; a `with` job takes
    #                         its job's
    at: str = ""            # HH:MM for day, week and month; empty below a day
    day: str = ""           # a weekday for week, a day of the month (1 to 28) for month; else empty
    run: str = ""           # the command, `mand ...` or the team's own; empty when not runnable yet or done by another
    later: str = ""         # not runnable yet: the issue that builds it
    with_: str = ""         # done by this job's pass
    unless: str = ""        # recorded: the job's command is `mand baseline --if-none`, so it does nothing once one is
    must: str = ""          # a must-have the engine needs: why, as the page shows it (STK-3180); empty for any other
    paced: bool = False     # a `with` job with a cadence of its own: its pass does it once per due time (core.passes)
    empty: int | None = None    # the exit code that says it ran and had nothing to do though it should have
    outside: bool = False   # also run by a timer of its own, outside the scheduler, when the scheduler has stopped
    title: str = ""         # its name as a person reads it on Loops; empty when the file gives none, and Loops says
                            # the job's own name
    does: str = ""          # one line on what it does, as Loops shows it; empty when the file gives none

    @property
    def runnable(self) -> bool:
        return bool(self.run)

    @property
    def asked_run(self) -> str:
        """The command a person's Run now runs (core.queue `take`): the job's own, but for the baseline job (`unless:
        recorded`), whose timed runs keep `--if-none`, `mand baseline --replace`, which measures again and replaces the
        recorded baseline, as Reports' Measure again asks (STK-4550)."""
        if self.unless != "recorded":
            return self.run
        words = [w for w in shlex.split(self.run) if w != "--if-none"]
        return shlex.join(words if "--replace" in words else [*words, "--replace"])


@dataclass(frozen=True)
class Limits:
    """schedule.yml `limits`, as lengths of time: when core.notify and core.health tell what is late, failing or slow."""
    silent: timedelta = timedelta(seconds=LIMITS["silent"])
    failing: timedelta = timedelta(seconds=LIMITS["failing"])
    slow: timedelta = timedelta(seconds=LIMITS["slow"])
    watch: timedelta = timedelta(seconds=LIMITS["watch"])       # the watch's last pass this old: the watch is silent
    failing_passes: int = WATCH_FAILING[0]                      # this many failed passes of the watch
    failing_within: timedelta = timedelta(seconds=WATCH_FAILING[1])     # within this long: the watch is failing


class Jobs(list):
    """A schedule's jobs, in the file's order, with the file's `limits`."""

    def __init__(self, jobs=(), limits: Limits | None = None):
        super().__init__(jobs)
        self.limits = limits or Limits()


def limits_of(jobs) -> Limits:
    """The limits a list of jobs came with; LIMITS' for a plain list, or none."""
    return getattr(jobs, "limits", None) or Limits()


STACK_VERBS = ("watch", "dashboards", "baseline")    # what Mandately's stack's services run (`mand up`; the watch
#                                                      service starts the baseline while none is recorded), so no
#                                                      schedule does
STACK_TAKES = ("baseline",)     # of those, the ones whose service also takes a person's Run now (`mand schedule
#                                 --take`, deploy/entrypoint.sh's baseline loop, core.queue `take_stack`, STK-4595)


def _verb(run: str) -> str:
    words = [w for w in run.split()[1:] if not w.startswith("-")]
    return words[0] if words else ""


def stack_job(run: str) -> bool:
    """Whether a job's command (`mand watch --once`) is one Mandately's stack's services run (`STACK_VERBS`)."""
    return _verb(run) in STACK_VERBS


def stack_takes(run: str) -> bool:
    """Whether a job's command is one the stack's service runs and also takes a Run now on (`STACK_TAKES`)."""
    return _verb(run) in STACK_TAKES


def watched(jobs: Jobs) -> Jobs:
    """The jobs whose runs are watched (core.health `failed_jobs`, the setup check, the watch's `seen`): every one but
    the stack's own (`stack_job`), which the stack runs on its server and the watch's own silence tells. Before
    STK-3765 three copies in cli/ chose them."""
    return Jobs((j for j in jobs if not (j.runnable and is_mand(j.run) and stack_job(j.run))), limits_of(jobs))


def must_haves(directory: str | Path | None = None) -> dict[str, str]:
    """{job: why} for the must-have jobs: those the default pack's schedule marks `must`, and those the team's own
    `directory/schedule.yml` marks too. The page shows each locked, and a draft that removes one is refused."""
    out = {j.name: j.must for j in parse((DEFAULT_PACK / FILE).read_text()) if j.must}
    p = Path(directory) / FILE if directory is not None else None
    if p is not None and p.is_file():
        out.update({j.name: j.must for j in parse(p.read_text()) if j.must})
    return out


def load(directory: str | Path) -> Jobs:
    """The team's `directory/schedule.yml`, else the default pack's."""
    p = Path(directory) / FILE
    return parse((p if p.is_file() else DEFAULT_PACK / FILE).read_text())


def every(name: str, directory: str | Path | None = None) -> tuple[int, str]:
    """(seconds, words) between the starts of the passes of a loop the stack runs (`watch`, `dashboards`): the `name`
    job's cadence in the team's `directory/schedule.yml`, else in the default pack's (no file of its own, or one without
    that job), so the stack's loop and its healthcheck read one cadence (STK-3309, STK-3366). Raises PolicyError when the
    team's file has a mistake."""
    jobs = load(directory) if directory is not None else parse((DEFAULT_PACK / FILE).read_text())
    job = next((j for j in jobs if j.name == name), None)
    if job is None:
        job = next(j for j in parse((DEFAULT_PACK / FILE).read_text()) if j.name == name)
    return seconds(job.every), f"every {job.every}"


def seconds(every: str) -> int:
    """A cadence's length in seconds, for a loop that waits between its passes rather than for a time of day; a month
    counts 30 days."""
    unit, n = _cadence(every)
    if unit is None:
        raise ValueError(f"`{every}` is not a cadence")
    return n * {"seconds": 1, "minute": 60, "minutes": 60, "hour": 3600, "hours": 3600, "day": 86400, "week": 7 * 86400,
                "month": 30 * 86400}[unit]


def parse(text: str) -> Jobs:
    """A schedule's jobs, in the file's order, with its limits. Raises PolicyError naming the line and the key of the
    first problem."""
    try:
        doc = yaml_load(text) or {}
        lines = _lines(yaml.compose(text))
    except yaml.YAMLError as e:
        raise PolicyError(f"{FILE}: not valid YAML ({e})") from e

    def fail(path: tuple, message: str):
        line = next((lines[path[:i]] for i in range(len(path), 0, -1) if path[:i] in lines), None)
        raise PolicyError(f"{FILE}, line {line}: {message}" if line else f"{FILE}: {message}")

    if not isinstance(doc, dict):
        fail((), "must be a mapping at the top")
    try:
        doc = schema.read(FILE, doc)        # each key's shape: admin/schemas/schedule.yml.json
    except schema.Invalid as e:
        fail(tuple(k for k in re.split(r"\.|\[\d+\]", e.path) if k), str(e).split(": ", 1)[1])
    jobs = doc["jobs"]
    if isinstance(jobs, list):              # the schema reads a list there as the page's rows
        fail(("jobs",), "`jobs` maps each job's name to how often it runs and what it runs")
    lengths = {}
    for key, value in (doc.get("limits") or {}).items():
        if value is not None:
            n = PASSES.fullmatch(value.strip()) if key == "watch_failing" else None
            m = LENGTH.fullmatch(n.group(2) if n else value.strip())
            span = timedelta(seconds=int(m.group(1)) * (60 if m.group(2).startswith("minute") else 3600))
            if n:
                lengths.update(failing_passes=int(n.group(1)), failing_within=span)
            else:
                lengths[str(key)] = span

    parsed: dict[str, dict] = {}
    for name, spec in jobs.items():
        name = str(name)
        where = ("jobs", name)
        given = [k for k in ("run", "later", "with") if k in spec]
        if len(given) != 1:
            fail(where, f"jobs.{name} takes one of `run` (its command), `later` (the issue that builds it) or `with` "
                        f"(the job that does it)")
        how = given[0]
        value = spec[how]
        problem = _command_problem(value.strip()) if how == "run" else ""
        if problem:
            fail((*where, how), f"jobs.{name}.run {problem}")
        if "unless" in spec and (how != "run" or value.split()[0] not in MAND or value.split()[1:2] != ["baseline"]):
            fail((*where, "unless"), f"jobs.{name}.unless: `recorded` is for the job that runs `mand baseline`")
        must = spec.get("must", "")
        more = {"title": str(spec.get("title") or "").strip(), "does": str(spec.get("does") or "").strip()}
        if "empty" in spec:
            if how != "run":
                fail((*where, "empty"), f"jobs.{name}.empty is the exit code, from 1 to 255, with which the job's `run` "
                                        f"says it had nothing to do though it should have")
            more["empty"] = spec["empty"]
        if "outside" in spec:
            if how != "run":
                fail((*where, "outside"), f"jobs.{name}.outside is true or false, for a job with a `run`")
            more["outside"] = spec["outside"]
        if how == "with" and "every" not in spec:
            for key in ("at", "day"):
                if key in spec:
                    fail((*where, key), f"jobs.{name}.{key}: a job done `with` another runs when that one does, "
                                        f"unless it has an `every` of its own")
            parsed[name] = {"with_": value.strip(), "must": must.strip(), "title": more["title"], "does": more["does"]}
            continue
        if how == "with" and name not in PACED:
            fail((*where, "every"), f"jobs.{name}.every: a job done `with` another runs when that one does. Only "
                                    f"these steps of the watch's pass take a cadence of their own: {', '.join(PACED)}")
        if "every" not in spec:
            fail(where, f"jobs.{name}: missing `every`")
        every = spec["every"]
        unit, _ = _cadence(every)
        at, day = "", ""
        if unit in ("day", "week", "month"):
            at = spec.get("at", "00:00")
        elif "at" in spec:
            fail((*where, "at"), f"jobs.{name}.at is for a job that runs every day, week or month")
        if unit == "week":
            day = spec.get("day", "monday")
            if day not in WEEKDAYS:
                fail((*where, "day"), f"jobs.{name}.day is a weekday in lower case, like friday")
        elif unit == "month":
            day = spec.get("day", 1)
            if not isinstance(day, int):
                fail((*where, "day"), f"jobs.{name}.day is a day of the month from 1 to 28, so it comes every month")
        elif "day" in spec:
            fail((*where, "day"), f"jobs.{name}.day is for a job that runs every week or month")
        parsed[name] = {"every": str(every).strip(), "at": at, "day": str(day), how: value.strip(), "must": must.strip(),
                        **more}
        if how == "with":
            parsed[name]["with_"] = parsed[name].pop("with")
            parsed[name]["paced"] = True
        if "unless" in spec:
            parsed[name]["unless"] = spec["unless"]
            if "--if-none" not in value.split():
                parsed[name]["run"] += " --if-none"

    out = []
    for name, fields in parsed.items():
        host = fields.get("with_")
        if host is not None:
            if host not in parsed or "run" not in parsed[host]:
                fail(("jobs", name, "with"), f"jobs.{name}.with names `{host}`, which is not a job with a `run`")
            h = parsed[host]
            if not fields.get("paced"):
                fields = {"every": h["every"], "at": h["at"], "day": h["day"], "with_": host, "must": fields["must"],
                          "title": fields["title"], "does": fields["does"]}
        out.append(Job(name=name, **fields))
    return Jobs(out, Limits(**lengths))


def _command_problem(run: str) -> str:
    """What is wrong with a job's command, as the end of a sentence that starts `jobs.<name>.run`; "" when nothing."""
    if SHELL.search(run):
        return ("has shell syntax, which the queue does not read. Put the command in a script and run the script, "
                "like `scripts/nightly.sh`")
    try:
        words = shlex.split(run)
    except ValueError:
        return "has a quote that does not close"
    if words[0] in MAND and len(words) < 2:
        return "names a `mand` command, like `mand watch --once`"
    return ""


def is_mand(run: str) -> bool:
    """Whether a job's command runs Mandately itself (`mand watch --once`), not a command of the team's own."""
    return run.split(" ", 1)[0] in MAND


def _lines(node) -> dict[tuple, int]:
    """Each key's line in the file, by its path: ("jobs", "watch", "every") -> 9."""
    out: dict[tuple, int] = {}

    def walk(n, path: tuple) -> None:
        if isinstance(n, yaml.MappingNode):
            for k, v in n.value:
                out[(*path, str(k.value))] = k.start_mark.line + 1
                walk(v, (*path, str(k.value)))
    walk(node, ())
    return out


def _cadence(every) -> tuple[str | None, int]:
    """(unit, n) for N seconds, minute, N minutes, hour, N hours, day, week, month; (None, 0) for anything else. N
    divides the minute, the hour or the day evenly, so a cadence reads the same in cron and in systemd; seconds are
    SHORTEST at least."""
    if not isinstance(every, str):
        return None, 0
    s = every.strip()
    if s in UNITS:
        return s, 1
    m = re.fullmatch(r"([0-9]+) (seconds|minutes|hours)", s)
    if not m:
        return None, 0
    n, per = int(m.group(1)), 24 if m.group(2) == "hours" else 60
    if n < (SHORTEST if m.group(2) == "seconds" else 2) or n >= per or per % n:
        return None, 0
    return m.group(2), n


def last_due(job: Job, now: datetime, tz: tzinfo | None = None) -> datetime:
    """The latest time at or before `now` that `job` falls due on its cadence, in UTC. The cadence is read in `tz`, by
    default the machine's time zone, as cron and systemd read it; on wall-clock time, so a day stays a day across a
    change to summer time."""
    unit, n = _cadence(job.every)
    if unit is None:
        raise ValueError(f"{job.name}: `{job.every}` is not a cadence")
    wall = now.astimezone(tz).replace(tzinfo=None, microsecond=0)
    second, wall = wall.second, wall.replace(second=0)
    if unit == "seconds":
        due = wall.replace(second=second - second % n)
    elif unit == "minute":
        due = wall
    elif unit == "minutes":
        due = wall.replace(minute=wall.minute - wall.minute % n)
    elif unit == "hour":
        due = wall.replace(minute=0)
    elif unit == "hours":
        due = wall.replace(hour=wall.hour - wall.hour % n, minute=0)
    else:
        hh, mm = (int(x) for x in job.at.split(":"))
        due = wall.replace(hour=hh, minute=mm)
        if unit == "day":
            due -= timedelta(days=1) if due > wall else timedelta()
        elif unit == "week":
            due -= timedelta(days=(wall.weekday() - WEEKDAYS.index(job.day)) % 7)
            due -= timedelta(days=7) if due > wall else timedelta()
        else:
            due = due.replace(day=int(job.day))
            if due > wall:
                due = due.replace(year=due.year - (due.month == 1), month=due.month - 1 or 12)
    local = due.replace(tzinfo=tz) if tz is not None else due.astimezone()
    return local.astimezone(timezone.utc)


def next_due(j, now: datetime) -> datetime:
    """The first time after `now` that job `j` falls due on its cadence (`last_due` read forward; from cli/loops.py,
    STK-5028)."""
    step = timedelta(seconds=seconds(j.every))
    nxt = last_due(j, now + step)
    if nxt <= now:                                  # a month longer than the 30 days `seconds` counts
        nxt = last_due(j, now + 2 * step)
    while True:
        before = last_due(j, nxt - timedelta(minutes=1))
        if before <= now:
            return nxt
        nxt = before


# --- one machine: cron and systemd ------------------------------------------------------------------------------
def cron(job: Job) -> str:
    """The job's five crontab fields, in the machine's time; every minute for a cadence in seconds, cron's floor
    (`crontab` gives such a job a line for each part of the minute)."""
    unit, n = _cadence(job.every)
    hh, mm = (int(x) for x in (job.at or "00:00").split(":"))
    if unit in ("minute", "seconds"):
        return "* * * * *"
    if unit == "minutes":
        return f"*/{n} * * * *"
    if unit == "hour":
        return "0 * * * *"
    if unit == "hours":
        return f"0 */{n} * * *"
    if unit == "week":
        return f"{mm} {hh} * * {(WEEKDAYS.index(job.day) + 1) % 7}"
    return f"{mm} {hh} {job.day} * *" if unit == "month" else f"{mm} {hh} * * *"


def on_calendar(job: Job) -> str:
    """The job's systemd OnCalendar=, in the machine's time."""
    unit, n = _cadence(job.every)
    if unit == "seconds":
        return f"*-*-* *:*:00/{n}"
    if unit == "minute":
        return "*-*-* *:*:00"
    if unit == "minutes":
        return f"*-*-* *:00/{n}:00"
    if unit == "hour":
        return "*-*-* *:00:00"
    if unit == "hours":
        return f"*-*-* 00/{n}:00:00"
    if unit == "week":
        return f"{job.day[:3].capitalize()} *-*-* {job.at}:00"
    return f"*-*-{int(job.day):02d} {job.at}:00" if unit == "month" else f"*-*-* {job.at}:00"


def _when(job: Job) -> str:
    """The cadence in words: every minute, every week on friday at 09:00."""
    unit, _ = _cadence(job.every)
    on = {"week": f" on {job.day}", "month": f" on day {job.day}"}.get(unit, "")
    return f"every {job.every}{on}" + (f" at {job.at}" if job.at else "")


def _note(job: Job) -> str:
    """What a rendered file says about a job it leaves out."""
    if job.with_:
        return f"{job.name}: done by the {job.with_} job's pass" + (f", {_when(job)}" if job.paced else "")
    return f"{job.name}, {_when(job)}: not runnable yet ({job.later})"


def _command(job: Job, mand: str, percent: str, plain: str = "") -> str:
    """The job's command: a `mand` command with `mand` at the path given, any other as written after `plain`; a `%` in
    its words written as `percent`, since cron and systemd both read `%` as their own."""
    if is_mand(job.run):
        return mand + " " + job.run.split(" ", 1)[1].replace("%", percent)
    return plain + job.run.replace("%", percent)


def crontab(jobs: list[Job], repo: str = CRON_PATHS["repo"], env: str = CRON_PATHS["env"],
            mand: str = CRON_PATHS["mand"]) -> str:
    """The lines to add to a crontab: each runnable job in `repo`, with the tokens from `env`. A job every N seconds
    gets a line for each N seconds of the minute, each after a `sleep` of its offset, as cron starts nothing more often
    than a minute."""
    out = ["# Mandately's schedule, in this machine's time."]
    for j in jobs:
        if not j.runnable:
            out.append(f"# {_note(j)}")
            continue
        unit, n = _cadence(j.every)
        line = f"cd {repo} && set -a && . {env} && {_command(j, mand, chr(92) + '%')}"
        out += [f"# {j.name}, {_when(j)}"] + ([f"{cron(j)} sleep {k}; {line}" if k else f"{cron(j)} {line}"
                                               for k in range(0, 60, n)] if unit == "seconds" else
                                              [f"{cron(j)} {line}"])
    return "\n".join(out) + "\n"


def systemd_units(jobs: list[Job], repo: str = SYSTEMD_PATHS["repo"], env: str = SYSTEMD_PATHS["env"],
                  mand: str = SYSTEMD_PATHS["mand"]) -> dict[str, str]:
    """A user unit pair per runnable job: `mandately-<name>.service`, run once in `repo` with the tokens from `env`,
    and `mandately-<name>.timer`, which starts it on the job's cadence. `repo`, `env` and `mand` go in as given, since
    the defaults' %h is a specifier: a caller with real paths writes each % of them as %% (cli/schedule `_escape`)."""
    out = {}
    for j in jobs:
        if not j.runnable:
            continue
        out[f"mandately-{j.name}.service"] = (
            f"[Unit]\nDescription=Mandately: {j.name}\n\n"
            f"[Service]\nType=oneshot\nWorkingDirectory={repo}\nEnvironmentFile={env}\n"
            f"ExecStart={_command(j, mand, '%%', PLAIN)}\n")
        out[f"mandately-{j.name}.timer"] = (
            f"[Unit]\nDescription=Mandately: {j.name}, {_when(j)}\n\n"
            f"[Timer]\nOnCalendar={on_calendar(j)}\n"
            + ("AccuracySec=1s\n" if _cadence(j.every)[0] == "seconds" else "") +   # systemd's default is a minute
            "Persistent=true\n\n"
            f"[Install]\nWantedBy=timers.target\n")
    return out


def must_jobs(folder: Path) -> dict[str, str]:
    """{job: why} for the schedule's must-have jobs, for the page to lock; the default pack's when the folder's file does
    not read (the check names that mistake)."""
    try:
        return must_haves(folder)
    except PolicyError:
        return must_haves()


def schedule_problem(before: Path, after: Path) -> str | None:
    """The first must-have job (core.schedule `must_haves`) that the draft's schedule.yml `after` removes from the
    schedule in force in folder `before` (its own file, else the default pack's). None when the draft has no file of its
    own: the default pack's applies then, with every must-have in it."""
    if not (after / FILE).is_file():
        return None
    try:
        must = must_haves(before)
        had = {j.name for j in load(before)}
        doc = yaml_load((after / FILE).read_text())
    except (PolicyError, yaml.YAMLError):
        return None                             # the folder's check names the mistake
    jobs = doc.get("jobs") if isinstance(doc, dict) else None
    if not isinstance(jobs, dict):
        return None                             # no jobs to read: the folder's check names the mistake
    gone = next((n for n in must if n in had and n not in {str(k) for k in jobs}), None)
    return None if gone is None else f"schedule.yml: {gone} is a must-have job, so it stays. {must[gone]}"


def jobs_watched(rules):
    """The schedule's jobs that health reads for `failed_jobs`, from the rules folder (`watched`). None
    when the schedule has a mistake, which `mand schedule` names: then health reads the failed runs alone."""
    try:
        return watched(load(rules))
    except PolicyError:
        return None


def departure(folder, now: datetime) -> dict | None:
    """The departure's next time (schedule.yml `departure`), or None when the schedule has none (from cli/ships.py,
    STK-5028: Ships and Flows > Ships draw it)."""
    try:
        job = next((j for j in load(folder) if j.name == "departure" and j.runnable), None)
    except Exception:  # noqa: BLE001 - a schedule that does not load: its mistake is the Setup check's to say
        job = None
    if job is None or not job.at:
        return None
    last = last_due(job, now)
    return {"at": (last + timedelta(seconds=seconds(job.every))).isoformat(), "every": job.every,
            "time": job.at}
