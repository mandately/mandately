# SPDX-License-Identifier: BUSL-1.1
"""`mand schedule`: run the schedule's jobs (core.schedule) on this machine with the default queue (core.queue), or
hand them to Hatchet (adapters/hatchet.py) with `--with hatchet`; `--list` shows each job, what runs it, its last run
and its next, as Flows > Loops does. `cli/__init__.py` only registers it.

`mand schedule install` keeps the jobs running on this machine without a terminal (STK-2804): with systemd, a user
service and timer per runnable job (core.schedule `systemd_units`, in this checkout, with this `mand`); without it, or
with `--tmux`, `mand schedule` in a tmux session called `mandately`, with the shell's tokens dropped. Either way each job
reads its tokens from ~/.config/mandately/env when that file exists (`local.load_env_file`), else the sign-ins.
`mand schedule install --with hatchet` keeps the Hatchet worker running instead (STK-3203): one user service, `WORKER`,
running `mand schedule --with hatchet` in this checkout with this `mand` and started again whenever it stops (`--tmux`
the same in the session), its client settings read from that file, where `mand up` writes them for the stack's Hatchet.
`mand schedule remove` stops and removes what install made for this checkout. One machine keeps one schedule: timers, a
worker or a session made for another checkout, or the other kind for this one (timers or a session beside it, the queue
beside Hatchet and the reverse), are refused, never overwritten; installing again what runs already changes nothing.
`installed` reads what runs (the timers or the worker active, the session's folder), not the files.

The schedule is the team's `schedule.yml` as merged on main (or in `.mandately/` with --unmerged), else the default
pack's. Each job's command runs as its own process in the repository, with this environment: a `mand` command with
this Mandately, a command of the team's own as written.

A job with `outside: true` (the default pack's `notices`, which tells a stopped watch and a stopped scheduler) also
gets a systemd timer of its own from `mand schedule install` (STK-3484), beside the Hatchet worker or among the queue's
timers. It runs `mand schedule --only <job>` half a minute after each due time: the run goes on the ledger like any
other, so it does nothing when the scheduler ran the job, and runs it when the worker, the session or Hatchet has
stopped. The control plane kept its tools/clock_watch.py in the host's crontab for the same reason, outside the Hatchet
clock it watched (its host/crontab). In tmux, with no systemd, install prints the crontab line to add.

The queue and the Hatchet worker read the schedule when they start, and keep the jobs they read on the ledger (core.queue
`hold`), which `mand health` compares with the schedule as merged now. The Hatchet worker installed as a service starts
again by itself once a run ends with no other going, when the schedule merged on main or its own loop's code
(`cli/follow.py` `WORKER_CODE`) changed since it started (`changed`, adapters/hatchet.py `restart_if_changed`, STK-4126).
`mand schedule --only <job> --again` runs a job again for the due time whose run failed, and its new run replaces the
record (STK-3765 item 5).

On a server where `mand up` set Mandately's stack up, the stack runs the watch (core.schedule `STACK_VERBS`): install, the
queue and Hatchet all leave those jobs out and say so in one line, and `leave_watch` stops a watch timer an install
made before the stack, so the server keeps one watch and one ledger (STK-3013). A person's Run now on the baseline job
there, Reports' Measure again, is taken by the stack's watch service: its baseline loop (deploy/entrypoint.sh) runs
`mand schedule --take` each minute, which says on the ledger that the service runs and runs the Run now that waits
once, `mand baseline --replace` with the stack's state folder, as the person who asked (core.queue `take_stack`,
STK-4595).
"""
from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from mandately.cli.common import Ending, _and, _ledger, _out, _root, _rules, _state
from mandately.cli import local
from mandately.cli.local import CliError

SCHEDULERS = ("queue", "hatchet")
ACTIONS = ("install", "remove")
SESSION = "mandately"                   # the tmux session `install` starts
WORKER = "mandately-hatchet-worker.service"     # the user service `install --with hatchet` writes
HATCHET = "hatchet"
OUTSIDE_AFTER = 30                      # seconds after a due time an `outside` job's own timer runs it


def options(verb, rules_opts) -> None:
    p = verb("schedule")
    p.add_argument("action", nargs="?", choices=ACTIONS,
                   help="install: keep the jobs running on this machine, with systemd timers or in tmux, or with "
                        "--with hatchet a Hatchet worker as a systemd service or in tmux; remove: stop them and remove "
                        "what install made")
    p.add_argument("--tmux", action="store_true", help="with install: run the jobs in tmux, even where systemd runs")
    p.add_argument("--once", action="store_true", help="run the jobs that are due now, then stop")
    p.add_argument("--only", metavar="JOB", help="run this one job now, for its latest due time, then stop: what an "
                                                  "`outside` job's own timer runs")
    p.add_argument("--again", action="store_true", help="with --only: run it again when its last run, for that due "
                                                         "time, failed or had nothing to do; the new run replaces it")
    p.add_argument("--list", action="store_true", help="list the jobs, their last and next runs; runs nothing")
    p.add_argument("--take", action="store_true",
                   help="on Mandately's stack: run once the Run now that waits on a job the stack runs itself (the "
                        "baseline's), and say this service takes them: what the stack's baseline loop runs each minute")
    p.add_argument("--with", dest="scheduler", choices=SCHEDULERS, default="queue",
                   help="queue: this machine runs the jobs, with nothing else installed (default); hatchet: Hatchet "
                        "runs them, with mandately[hatchet] installed")
    rules_opts(p)


def job_runner(root: Path):
    """A job's command, run in `root` as a process of its own: a `mand` command with this Mandately, any other as
    written, both with this process's environment (the tokens of `local.load_env_file` included). It returns the exit
    code and the last lines the command printed, which go on to this process's output as they come. A command of the
    team's own gets MANDATELY_MAND, this Mandately as a command line, so its script can say `$MANDATELY_MAND notice
    "<summary>"` whatever its PATH, and MANDATELY_JOB, the job's name, when the runner was made for one (`for_job`).
    `run.stop(job)` ends that job's command, as a person's Stop this run asks (core.queue `fire`): each command runs in a
    session of its own, so SIGTERM, then SIGKILL after core.queue STOP_GRACE seconds, reach its whole process group, the
    processes it started included; `run.stop_going()` ends each one going, as a scheduler that ends does. That session
    hears none of the terminal's signals, so whatever runs the commands takes SIGHUP and SIGTERM itself (core.queue
    `ending`). Ported from the control plane's runner (its hatchet/host_worker.py `fresh`): killing
    only the first process left the step under it running, holding its locks (cp-train, 2026-10-17)."""
    from collections import deque
    from mandately.core import queue, schedule
    mand = shlex.join([sys.executable, "-m", "mandately.cli", "-C", str(root)])
    going: dict[str, subprocess.Popen] = {}     # each job's command running now, by job, which `stop` ends

    def start(argv: list[str], job: str = "") -> tuple[int, str]:
        if argv[0] in schedule.MAND:
            argv = [sys.executable, "-m", "mandately.cli", "-C", str(root), *argv[1:]]
        env = {**os.environ, "MANDATELY_MAND": mand, **({"MANDATELY_JOB": job} if job else {})}
        last: deque[str] = deque(maxlen=queue.SAID_LINES * 4)
        with subprocess.Popen(argv, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              errors="replace", start_new_session=True) as p:
            going[job] = p
            try:
                for line in p.stdout:
                    sys.stdout.write(line)
                    last.append(line)
                sys.stdout.flush()
            except BaseException:
                end(p)                  # this thread interrupted mid-command (a heal run on the scheduler's own
                raise                   # thread, core.queue `take_heals`): its group, in its own session, with it
            finally:
                if going.get(job) is p:
                    del going[job]
        return p.returncode, "".join(last)

    def stop(job: str) -> None:
        end(going.get(job))

    def end(p) -> None:
        if p is None:
            return
        try:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(queue.STOP_GRACE)
            except subprocess.TimeoutExpired:
                pass
            os.killpg(p.pid, signal.SIGKILL)    # what of its group outlived the grace
        except ProcessLookupError:
            pass

    def run(argv: list[str]) -> tuple[int, str]:
        return start(argv)
    run.for_job = lambda job: (lambda argv: start(argv, job))
    run.stop = stop
    run.stop_going = lambda: [stop(job) for job in list(going)]
    return run


def _jobs(args, root: Path, fetch: bool = True):
    from mandately.core import schedule
    from mandately.core.policy import PolicyError
    _, rules = _rules(args, root, fetch)
    try:
        return schedule.load(rules)
    except PolicyError as e:
        raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e


def _at(d: datetime) -> str:
    """A time as a person reads it, in the machine's time: 16 November 09:00."""
    d = d.astimezone()
    return f"{d.day} {d:%B %H:%M}"


def _last(run) -> str:
    if run is None:
        return "not run yet"
    if run.state == "unfinished":
        return f"started {_at(run.started)} for {_at(run.due)}, not finished: still running, or stopped mid-run"
    if run.state == "stopped":
        return f"stopped {_at(run.finished)} for {_at(run.due)}, as {run.stopped} asked"
    if run.state in ("failed", "empty"):
        runs = f", {run.streak} runs in a row" if run.streak > 1 else ""
        said = f". It printed last: {' / '.join(run.said.splitlines())}" if run.said else ""
        how = "had nothing to do, though it should have," if run.state == "empty" else "failed"
        return f"{how} {_at(run.finished)} for {_at(run.due)}, exit {run.exit}{runs}{said}"
    return f"done {_at(run.finished)} for {_at(run.due)}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _list(jobs, runs, stack: frozenset = frozenset(), hatchet: bool = False) -> None:
    """Each job, what runs it, its last run and its next, as Flows > Loops' On a schedule says them (cli/loops.py:
    tests/screens/test_loops.py holds the two equal on the same ledger)."""
    from mandately.core import schedule
    if hatchet:
        _out("Hatchet runs these jobs, so their times are UTC. Each last run is on the ledger, as under the queue.")
    width = max(len(j.name) for j in jobs)
    now = _now()
    for j in jobs:
        when = schedule._when(j) if not j.with_ else f"with {j.with_}" + (f", {schedule._when(j)}" if j.paced else "")
        if j.name in stack:
            what = f"`{j.run}`, run by Mandately's stack on this server."
        elif j.runnable:
            what = f"`{j.run}`" + (", and by a timer of its own when the scheduler has stopped" if j.outside else "") + \
                f". Last run: {_last(runs.get(j.name))}."
        elif j.with_:
            what = (f"done by the {j.with_} job's pass." if not j.paced else
                    f"done by the first pass of the {j.with_} job at or after each due time.")
        else:
            what = f"not runnable yet ({j.later})."
        if not j.later and (not j.with_ or j.paced):
            what += f" Next run: {_at(schedule.next_due(j, now))}."
        _out(f"  {j.name:<{width}}  {when}: {what}")


def stack_jobs(jobs) -> list[str]:
    """The runnable jobs Mandately's stack on this machine runs already (core.schedule `watched` leaves them out); []
    without one."""
    from mandately.core import schedule
    if local.here() is None:
        return []
    kept = {j.name for j in schedule.watched(jobs)}
    return [j.name for j in jobs if j.name not in kept]


def _leave_out(jobs, names: list[str]):
    """The jobs without the stack's, and the one line that says so."""
    if names:
        one = len(names) == 1
        _out(f"Mandately's stack on this server runs the {_and(names)} {'job' if one else 'jobs'}, so "
             f"this schedule leaves {'it' if one else 'them'} out.")
    return [j for j in jobs if j.name not in names]


def leave_watch(out) -> None:
    """What an earlier `mand schedule install` left running of the stack's jobs, once the stack runs them: its
    systemd timers stopped and their files removed. A tmux session cannot be changed from here, so it hears how."""
    from mandately.core import schedule
    stopped = []
    for f in _ours():
        if f.suffix != ".service" or f.name == WORKER:
            continue
        start = next((ln.split("=", 1)[1] for ln in f.read_text().splitlines() if ln.startswith("ExecStart=")), "")
        if not start.startswith(schedule.PLAIN) and schedule.stack_job(_unescape(start)):
            stopped.append(f.stem)
    if stopped:
        _run(["systemctl", "--user", "disable", "--now", *(f"{n}.timer" for n in stopped)])
        for n in stopped:
            for kind in (".service", ".timer"):
                (unit_dir() / f"{n}{kind}").unlink(missing_ok=True)
        _run(["systemctl", "--user", "daemon-reload"])
        jobs = [n.removeprefix("mandately-") for n in stopped]
        out(f"Stopped the schedule's {_and(jobs)} {'timer' if len(jobs) == 1 else 'timers'}: the stack runs "
            f"{'it' if len(jobs) == 1 else 'them'} now. The schedule's other jobs go on.")
    elif _worker(_ours()):
        # started before the stack, it runs the watch too, or reads an older tokens file: started again, it leaves
        # the stack's jobs to the stack and reads the file as it is now
        if _run(["systemctl", "--user", "restart", WORKER]).returncode == 0:
            out("Started the schedule's Hatchet worker again, so it leaves the stack's jobs to the stack and reads "
                "its settings as they are now.")
    elif session_dir():
        again = "mand schedule install --with hatchet" if _session()[1] == HATCHET else "mand schedule install"
        out(f"The tmux session {SESSION} may run the schedule's watch too. Run mand schedule remove, then {again}, so "
            "it leaves the watch to the stack.")


def _lock(state: Path):
    """One queue per ledger: a second `mand schedule` on it would run each job twice."""
    try:
        import fcntl
    except ImportError:                 # no flock on this system: the ledger's marks still keep one run per due time
        return None
    f = open(state / "schedule.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        f.close()
        raise CliError("Another mand schedule is running on this ledger, so this one stops. Each job already "
                       "runs there.") from e
    return f


# --- install and remove: the jobs kept running without a terminal ---------------------------------------------------
def _run(argv: list[str]) -> subprocess.CompletedProcess:
    """A system command (systemctl, loginctl, tmux), its output captured; tests swap it."""
    try:
        return subprocess.run(argv, capture_output=True, text=True)
    except OSError as e:
        return subprocess.CompletedProcess(argv, 127, "", str(e))


def unit_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"


def has_systemd() -> bool:
    """A systemd user manager answers for this user."""
    return shutil.which("systemctl") is not None and _run(["systemctl", "--user", "show-environment"]).returncode == 0


def _session() -> tuple[str | None, str]:
    """(the folder the tmux session `mandately` runs in, or None when no such session runs; "hatchet" when it runs
    the Hatchet worker, else "queue"). Read by its exact name: tmux matches a target by its start otherwise, so
    `mandately-old` would answer for it."""
    if shutil.which("tmux") is None:
        return None, ""
    r = _run(["tmux", "list-sessions", "-F", "#{session_name}\t#{session_path}\t#{pane_start_command}"])
    if r.returncode:
        return None, ""                 # no tmux server, so no session
    for line in r.stdout.splitlines():
        name, where, command = (line.split("\t", 2) + ["", ""])[:3]
        if name == SESSION:
            return where, HATCHET if "--with hatchet" in command else "queue"
    return None, ""


def session_dir() -> str | None:
    """The folder the tmux session `mandately` runs in, or None when no such session runs."""
    return _session()[0]


def _same(where: str | None, root: Path) -> bool:
    return bool(where) and (where == str(root) or Path(where).resolve() == root.resolve())


def _mand() -> str:
    """This Mandately, by an absolute path a unit or a session can start without a shell's PATH, quoted for a shell and
    for systemd (both read single quotes)."""
    found = shutil.which("mand")
    return shlex.quote(found) if found else shlex.join([sys.executable, "-m", "mandately.cli"])


def _escape(value: str) -> str:
    """A path as systemd reads it in a unit: % starts a specifier there, so a % of the path is written %%."""
    return value.replace("%", "%%")


def _unescape(value: str) -> str:
    """A unit's path as a path: %% back to %, and %h, in units written by hand from an earlier guide, as the home."""
    return value.replace("%%", "\0").replace("%h", str(Path.home())).replace("\0", "%")


def _ours(root: Path | None = None) -> dict[Path, str]:
    """The unit files install made: {path: the checkout each runs in}, for `root` only when it is given."""
    out = {}
    d = unit_dir()
    for f in sorted(d.glob("mandately-*.service")) + sorted(d.glob("mandately-*.timer")) if d.is_dir() else []:
        service = f.with_suffix(".service")
        lines = service.read_text().splitlines() if service.is_file() else []
        where = _unescape(next((ln.split("=", 1)[1] for ln in lines if ln.startswith("WorkingDirectory=")), ""))
        if root is None or _same(where, root):
            out[f] = where
    return out


def _worker(units) -> bool:
    """Whether the unit files of `_ours` hold the Hatchet worker's service, not timers."""
    return any(f.name == WORKER for f in units)


def worker_unit(repo: str, env: str, mand: str) -> str:
    """The Hatchet worker as a user service: `mand schedule --with hatchet` in `repo`, with the tokens and Hatchet's
    client settings from `env`, started again whenever it stops, and with the user's services after a restart. Paths
    go in as `systemd_units` takes them: each % of a real path written as %%."""
    return (f"[Unit]\nDescription=Mandately: the schedule's jobs, run by a Hatchet worker\n\n"
            f"[Service]\nType=simple\nWorkingDirectory={repo}\nEnvironmentFile={env}\n"
            f"ExecStart={mand} schedule --with hatchet\nRestart=always\nRestartSec=10\n\n"
            f"[Install]\nWantedBy=default.target\n")


def outside_units(jobs, repo: str, env: str, mand: str) -> dict[str, str]:
    """A user unit pair per `outside` job: `mandately-<name>.service` runs `mand schedule --only <name>` once in `repo`,
    with the tokens from `env`, and `mandately-<name>.timer` starts it OUTSIDE_AFTER seconds after each due time of the
    job's cadence, so the scheduler's own run of it is on the ledger by then. Paths go in as `systemd_units` takes
    them."""
    from mandately.core import schedule
    out = {}
    for j in jobs:
        if not (j.runnable and j.outside):
            continue
        out[f"mandately-{j.name}.service"] = (
            f"[Unit]\nDescription=Mandately: {j.name}, outside the scheduler\n\n"
            f"[Service]\nType=oneshot\nWorkingDirectory={repo}\nEnvironmentFile={env}\n"
            f"ExecStart={mand} schedule --only {j.name}\n")
        out[f"mandately-{j.name}.timer"] = (
            f"[Unit]\nDescription=Mandately: {j.name}, {schedule._when(j)}, outside the scheduler\n\n"
            f"[Timer]\nOnCalendar={schedule.on_calendar(j).removesuffix(':00')}:{OUTSIDE_AFTER:02d}\n"
            f"Persistent=true\n\n[Install]\nWantedBy=timers.target\n")
    return out


def _outside_cron(jobs, root: Path, env: Path) -> list[str]:
    """The crontab lines that run the `outside` jobs where no systemd does."""
    from mandately.core import schedule
    return [f"{schedule.cron(j)} sleep {OUTSIDE_AFTER}; cd {shlex.quote(str(root))} && {_mand()} schedule --only {j.name}"
            for j in jobs if j.runnable and j.outside]


def _linger_off() -> bool:
    """systemd stops this user's timers when the user signs out, and starts them only at the next sign-in."""
    user = os.environ.get("USER") or ""
    return bool(user) and _run(["loginctl", "show-user", user, "-p", "Linger", "--value"]).stdout.strip() == "no"


def installed(root: Path) -> tuple[str | None, str, str]:
    """How the schedule runs for `root` without a terminal, read from what runs, not from the files: (how, problem,
    fix). how is "systemd" (timers), "hatchet" (the Hatchet worker's service) or "tmux" when it was installed for
    `root`, else None; problem says what keeps it from
    running ("" when it runs, and when nothing was installed anywhere), and fix how to mend it."""
    ours = _ours(root)
    if ours and _worker(ours):
        said = _run(["systemctl", "--user", "is-active", WORKER]).stdout.split()
        if len(said) != 1:
            return (HATCHET, "systemd does not answer for this user, so the Hatchet worker is not known to run",
                    f"Sign in to this machine as this user, then run systemctl --user status {WORKER}.")
        if said[0] != "active":
            return (HATCHET, "the Hatchet worker is installed, and not running",
                    f"Read why with journalctl --user -u {WORKER}, then run mand schedule install --with hatchet "
                    "again.")
        if _linger_off():
            return (HATCHET, "the Hatchet worker stops when you sign out, and after a restart until you sign in",
                    "Run loginctl enable-linger $USER.")
        timers = sorted(f.name for f in ours if f.suffix == ".timer")      # the jobs outside the worker
        states = _run(["systemctl", "--user", "is-active", *timers]).stdout.split() if timers else []
        stopped = [t.removeprefix("mandately-").removesuffix(".timer") for t, st in zip(timers, states)
                   if st != "active"]
        if stopped or len(states) != len(timers):
            return (HATCHET, f"the {'timer' if len(timers) == 1 else 'timers'} outside the worker "
                    f"({', '.join(stopped) or 'not known'}) {'is' if len(stopped) == 1 else 'are'} not running",
                    "Run mand schedule install --with hatchet again.")
        return HATCHET, "", ""
    if ours:
        timers = sorted(f.name for f in ours if f.suffix == ".timer")
        r = _run(["systemctl", "--user", "is-active", *timers])
        said = r.stdout.split()
        if len(said) != len(timers):
            return ("systemd", "systemd does not answer for this user, so its timers are not known to run",
                    "Sign in to this machine as this user, then run systemctl --user list-timers 'mandately-*'.")
        stopped = [t.removeprefix("mandately-").removesuffix(".timer") for t, st in zip(timers, said)
                   if st != "active"]
        if stopped:
            return ("systemd", f"the timers are installed, and {', '.join(stopped)} "
                    f"{'is' if len(stopped) == 1 else 'are'} not running", "Run mand schedule install again.")
        if _linger_off():
            return ("systemd", "the timers stop when you sign out, and after a restart until you sign in",
                    "Run loginctl enable-linger $USER.")
        return "systemd", "", ""
    where = session_dir()
    if _same(where, root):
        return "tmux", "", ""
    if where:
        return (None, f"the tmux session {SESSION} runs the schedule of another checkout, {where}",
                f"Run mand schedule remove in {where}, then mand schedule install here.")
    units = _ours()
    others = sorted(set(units.values()))
    if others:
        return (None, f"the {_kind(units)} here {'runs' if _worker(units) else 'run'} the schedule of another "
                f"checkout, {others[0]}",
                f"Run mand schedule remove in {others[0]}, then mand schedule install here.")
    return None, "", ""


def _kind(units) -> str:
    return "Hatchet worker's systemd service" if _worker(units) else "systemd timers"


def has_hatchet() -> bool:
    import importlib.util
    return importlib.util.find_spec("hatchet_sdk") is not None


def _hatchet_ready(env: Path) -> None:
    """What the worker needs before it is kept running, or it would stop and start again for good: hatchet_sdk, and
    its token in the tokens file (systemd and tmux both give it that file, never the shell's)."""
    if not has_hatchet():
        raise CliError("Hatchet is not installed. Run pip install 'mandately[hatchet]', then run this again.")
    if not local.read_env_file(env).get("HATCHET_CLIENT_TOKEN"):
        raise CliError(f"The Hatchet worker reads its token from {_home(env)}, and there is none there. On a "
                       "server where mand up runs the stack, run mand up: it writes it. With a Hatchet of your "
                       "own, put HATCHET_CLIENT_TOKEN in that file as Hatchet's docs say. Then run this again.")


def install(args, root: Path, jobs) -> int:
    from mandately.core import schedule
    hatchet = getattr(args, "scheduler", "queue") == HATCHET
    runnable = [j.name for j in jobs if j.runnable]
    where = session_dir()
    kind = _session()[1] if where else ""
    units = _ours()
    env = local.env_file()
    if hatchet:
        _hatchet_ready(env)
    this, other = ("the Hatchet worker", "this machine's queue") if hatchet else ("this machine's queue",
                                                                               "the Hatchet worker")
    if args.tmux or not has_systemd():
        if units:
            here = all(_same(w, root) for w in units.values())
            raise CliError(
                (f"The schedule runs here with the {_kind(units)} already. To run it in tmux instead, run mand "
                 "schedule remove first.") if here else
                (f"The schedule is installed for another checkout, {sorted(set(units.values()))[0]}. One machine "
                 "runs one schedule: run mand schedule remove in that checkout first."))
        if shutil.which("tmux") is None:
            raise CliError("Neither systemd nor tmux runs on this machine, so nothing can keep the jobs running. "
                           "Install tmux, then run this again, or run mand schedule in a terminal that stays open.")
        if _same(where, root) and (kind == HATCHET) != hatchet:
            raise CliError(f"mand schedule runs here in the tmux session {SESSION} already, on {other}. To run "
                           f"it on {this} instead, run mand schedule remove first.")
        if _same(where, root):
            _out(f"mand schedule runs already in the tmux session {SESSION}, for this checkout. To start it "
                 "again, such as after an upgrade, run mand schedule remove first.")
            return 0
        if where:
            raise CliError(f"The tmux session {SESSION} runs the schedule of another checkout, {where}. One "
                           "machine runs one schedule: run mand schedule remove in that checkout first.")
        drop = " ".join(f"-u {k}" for k in local.TOKEN_KEYS)
        command = f"env {drop} {_mand()} -C {shlex.quote(str(root))} schedule" + (" --with hatchet" if hatchet else "")
        r = _run(["tmux", "new-session", "-d", "-s", SESSION, "-c", str(root), command])
        if r.returncode:
            raise CliError(f"tmux could not start the session ({(r.stderr or r.stdout).strip()}).")
        for line in _outside_cron(jobs, root, env):
            _out("One job also runs outside the session, so it still tells you when the session has stopped. Add "
                 f"this line to your crontab (crontab -e):\n  {line}")
        _out((f"Started the Hatchet worker in the tmux session {SESSION}: {', '.join(runnable)}. Their times are "
              f"UTC, and it reads its token from {_home(env)}." if hatchet else
              f"Started mand schedule in the tmux session {SESSION}: {', '.join(runnable)}. "
              + (f"The jobs read their tokens from {_home(env)}." if env.is_file() else
                 f"There is no {_home(env)}, so the jobs use this user's multica and gh sign-ins."))
             + f" To look at it, run tmux attach -t {SESSION}. It stops when this machine restarts: run this "
             "again then.")
        return 0
    if where:
        raise CliError(
            (f"mand schedule runs here in the tmux session {SESSION} already. To run it with systemd instead, run "
             "mand schedule remove first.") if _same(where, root) else
            (f"The tmux session {SESSION} runs the schedule of another checkout, {where}. One machine runs one "
             "schedule: run mand schedule remove in that checkout first."))
    others = sorted({w for w in units.values() if not _same(w, root)})
    if others:
        raise CliError(f"The schedule is installed for another checkout, {others[0]}. One machine runs one "
                       "schedule: run mand schedule remove in that checkout first.")
    ours = _ours(root)
    if ours and _worker(ours) != hatchet:
        raise CliError(f"The schedule runs here with the {_kind(ours)} already, on {other}. To run it on {this} "
                       "instead, run mand schedule remove first.")
    d = unit_dir()
    if hatchet:
        return _install_worker(root, d, env, runnable,
                               outside_units(jobs, _escape(str(root)), f"-{_escape(str(env))}", _escape(_mand())))
    made = schedule.systemd_units(jobs, repo=_escape(str(root)), env=f"-{_escape(str(env))}", mand=_escape(_mand()))
    d.mkdir(parents=True, exist_ok=True)
    stale = [f for f in ours if f.name not in made]
    if stale:
        _run(["systemctl", "--user", "disable", "--now", *(f.name for f in stale if f.suffix == ".timer")])
        for f in stale:
            f.unlink()
    if not made:
        _out("No job is left for this machine to run.")
        return 0
    for name, text in made.items():
        (d / name).write_text(text)
    timers = [n for n in made if n.endswith(".timer")]
    for argv in (["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", *timers]):
        r = _run(argv)
        if r.returncode:
            raise CliError(f"systemd refused to start the timers ({(r.stderr or r.stdout).strip()}). The unit "
                           f"files are in {d}; run mand schedule remove to take them out.")
    _out(f"Installed {len(timers)} jobs as systemd timers in {d}: {', '.join(runnable)}. They run in {root}, and "
         "keep running after a restart.")
    if not env.is_file():
        _out(f"There is no {_home(env)}, so the jobs use this user's multica and gh sign-ins. To give them "
             "tokens, write that file, readable only by you.")
    if _linger_off():
        _out("To keep them running after you sign out, and after a restart, run loginctl enable-linger $USER.")
    return 0


def _install_outside(d: Path, root: Path, units: dict[str, str]) -> None:
    """The `outside` jobs' timers written and started beside the Hatchet worker; one the schedule no longer names is
    stopped and removed, and one that is there already as written is left as it is."""
    d.mkdir(parents=True, exist_ok=True)
    stale = [f for f in _ours(root) if f.name != WORKER and f.name not in units]
    if stale:
        _run(["systemctl", "--user", "disable", "--now", *(f.name for f in stale if f.suffix == ".timer")])
        for f in stale:
            f.unlink()
    changed = [n for n, text in units.items() if not (d / n).is_file() or (d / n).read_text() != text]
    for name in changed:
        (d / name).write_text(units[name])
    timers = [n for n in units if n.endswith(".timer")]
    running = not changed and timers and \
        _run(["systemctl", "--user", "is-active", *timers]).stdout.split() == ["active"] * len(timers)
    if running or (not timers and not stale):
        return                                  # as written and running: nothing to do
    steps = [["systemctl", "--user", "daemon-reload"]] + ([["systemctl", "--user", "enable", "--now", *timers]]
                                                          if timers else [])
    for argv in steps:
        r = _run(argv)
        if r.returncode:
            raise CliError(f"systemd refused to start a timer ({(r.stderr or r.stdout).strip()}). The unit files "
                           f"are in {d}; run mand schedule remove to take them out.")
    if timers:
        jobs = [t.removeprefix("mandately-").removesuffix(".timer") for t in timers]
        _out(f"Installed {len(timers)} {'timer' if len(timers) == 1 else 'timers'} outside the worker: "
             f"{', '.join(jobs)}. {'It runs its job' if len(timers) == 1 else 'They run their jobs'} when the "
             "worker has stopped.")


def _install_worker(root: Path, d: Path, env: Path, runnable: list[str], outside: dict[str, str] | None = None) -> int:
    """The Hatchet worker's service written and started; one that runs already as written is left as it is, and one
    whose file changed (a new `mand`, say) is started again on it. `outside`: the unit files of the jobs no scheduler
    runs, each a timer of its own beside the worker."""
    _install_outside(d, root, outside or {})
    unit = d / WORKER
    text = worker_unit(_escape(str(root)), f"-{_escape(str(env))}", _escape(_mand()))
    before = unit.read_text() if unit.is_file() else None
    running = _run(["systemctl", "--user", "is-active", WORKER]).stdout.split() == ["active"]
    if before == text and running:
        _out(f"The Hatchet worker runs already as the systemd service {WORKER}, for this checkout. To start it "
             f"again, run systemctl --user restart {WORKER}.")
        return 0
    d.mkdir(parents=True, exist_ok=True)
    unit.write_text(text)
    steps = [["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", WORKER]]
    if before is not None and running:
        steps.append(["systemctl", "--user", "restart", WORKER])     # on the file as it is now
    for argv in steps:
        r = _run(argv)
        if r.returncode:
            raise CliError(f"systemd refused to start the Hatchet worker ({(r.stderr or r.stdout).strip()}). Its "
                           f"unit file is {unit}; run mand schedule remove to take it out.")
    _out(f"Installed the Hatchet worker as the systemd service {WORKER} in {d}: {', '.join(runnable)}. It runs in "
         f"{root}, starts again whenever it stops, and keeps running after a restart. Hatchet reads the times in "
         f"UTC, and the worker reads its token from {_home(env)}.")
    if _linger_off():
        _out("To keep it running after you sign out, and after a restart, run loginctl enable-linger $USER.")
    return 0


def install_here(root: Path, out) -> bool:
    """`mand up` keeps the schedule running on its own machine (STK-3080): the team's jobs as merged on main, the default
    pack's until the rules are merged (the run of `mand schedule install` after the merge makes them the team's), on
    the queue, or on Hatchet when the Hatchet worker is what runs them for `root` already. A
    machine that cannot run it (no systemd or tmux, another checkout's schedule) hears why, and `mand up` goes on.
    True when the jobs are installed."""
    import argparse
    import contextlib
    import io
    import tempfile
    from mandately.core import schedule
    from mandately.core.policy import PolicyError
    buf = io.StringIO()
    try:
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(buf):
            try:
                rules = local.merged_rules(root, Path(t) / "rules")
            except CliError:
                rules = Path(t) / "default"
            jobs = schedule.load(rules)
            ours, where = _ours(root), session_dir()
            hatchet = _worker(ours) or (not ours and _same(where, root) and _session()[1] == HATCHET)   # as it runs
            code = install(argparse.Namespace(tmux=False, scheduler=HATCHET if hatchet else "queue"), root,
                           _leave_out(jobs, stack_jobs(jobs)))
    except PolicyError as e:
        out(f"Your rules have a mistake in {e}, so the schedule is not installed. Fix it by pull request, then run "
            "mand schedule install.")
        return False
    except CliError as e:
        for line in buf.getvalue().splitlines():
            out(line)
        out(f"{e} The schedule is not installed here: run mand schedule install when that is done.")
        return False
    for line in buf.getvalue().splitlines():
        out(line)
    return code == 0


def _home(p: Path) -> str:
    """A path under the home as ~/...: shorter to read, and what the guide names."""
    try:
        return "~/" + str(p.relative_to(Path.home()))
    except ValueError:
        return str(p)


def remove(root: Path) -> int:
    removed = []
    ours = _ours(root)
    if ours:
        _run(["systemctl", "--user", "disable", "--now",
              *(f.name for f in ours if f.suffix == ".timer" or f.name == WORKER)])
        for f in ours:
            f.unlink()
        _run(["systemctl", "--user", "daemon-reload"])
        removed.append("removed the Hatchet worker's systemd service" if _worker(ours) else
                       f"removed {sum(f.suffix == '.timer' for f in ours)} systemd timers")
    where = session_dir()
    if _same(where, root):
        _run(["tmux", "kill-session", "-t", f"={SESSION}"])
        removed.append(f"ended the tmux session {SESSION}")
    if not removed:
        others = sorted(set(_ours().values()))
        _out("Nothing to remove: no schedule is installed for this checkout"
             + (f". The {'Hatchet worker' if _worker(_ours()) else 'timers'} here "
                f"{'runs' if _worker(_ours()) else 'run'} in {others[0]}; run this there." if others else
                f". The tmux session {SESSION} runs in {where}; run this there." if where else "."))
        return 0
    _out(f"Stopped the schedule: {' and '.join(removed)}. Everything recorded stays on the ledger.")
    return 0


def cmd_schedule(args) -> int:
    from mandately.core import queue
    root = _root(args)
    if args.action == "remove":
        code = remove(root)
        _forget(args, root)
        return code
    if args.action == "install":
        if args.unmerged or args.state or args.once or args.list or args.only or args.again or args.take:
            raise CliError("mand schedule install runs the rules merged on main, on this machine's queue or with "
                           "Hatchet, so it takes only --tmux and --with.", 2)
        jobs = _jobs(args, root)
        code = install(args, root, _leave_out(jobs, stack_jobs(jobs)))
        if code == 0:
            if args.scheduler != HATCHET and installed(root)[0] == "systemd":
                _forget(args, root)             # timers read the schedule at each run: no worker holds its jobs
            args.ending = Ending(root, _state(args, root))
        return code
    if args.tmux:
        raise CliError("--tmux is for mand schedule install.", 2)
    if args.take:
        return _take(args, root)
    jobs = _jobs(args, root)
    stack = stack_jobs(jobs)
    if args.only:
        return _only(args, root, jobs)
    if args.again:
        raise CliError("--again goes with --only: mand schedule --only <job> --again.", 2)
    if not args.list:
        jobs = _leave_out(jobs, stack)
    # the schedule runs the watch, so it copies a SQLite file into an empty Postgres ledger as the watch would
    ledger, state = _ledger(args, root, copy=None if args.list else _out)
    if args.list:
        _list(jobs, queue.runs(ledger), frozenset(stack), args.scheduler == HATCHET or _worker(_ours(root)))
        return 0
    failed = []

    def said(job: str, due: datetime, outcome: str) -> None:
        _out(f"{datetime.now().astimezone():%H:%M} {job}, due {_at(due)}: {outcome}.")
        if outcome in ("failed", "empty"):
            failed.append(job)
    run = job_runner(root)
    if args.scheduler == "hatchet":
        if args.once:
            raise CliError("--once is for the queue. Hatchet runs each job on its cron, so leave --once out.", 2)
        try:
            from mandately.adapters.hatchet import HatchetScheduler
            changed = _changed(args, root, jobs) if os.environ.get("INVOCATION_ID") else None   # a systemd service
            s = HatchetScheduler(lambda: local.open_ledger(state), run, said=said, changed=changed)
        except ModuleNotFoundError as e:
            if (e.name or "").split(".")[0] != "hatchet_sdk":
                raise
            raise CliError("Hatchet is not installed. Run pip install 'mandately[hatchet]', then run this "
                           "again.") from e
        except Exception as e:  # noqa: BLE001 - the client's own reason: no token, no server
            raise CliError(f"Could not connect to Hatchet ({e}). Set its token as Hatchet's docs say, then run "
                           "this again.") from e
        names = s.start(jobs)
        queue.hold(ledger, HATCHET, jobs, datetime.now().astimezone(), restarts=changed is not None)
        _out(f"Hatchet runs {len(names)} jobs: {', '.join(names)}. Their times are UTC. Stop with Ctrl-C.")
        # Hatchet's worker takes SIGTERM and Ctrl-C itself and waits for its runs; SIGHUP (tmux kill-session) it leaves
        # to Python, which would end at once with each command still going in its session: end them first
        try:
            with queue.ending((signal.SIGHUP,)):
                s.serve()
        finally:
            getattr(run, "stop_going", lambda: None)()
        return 0
    lock = _lock(state)
    try:
        with queue.ending():                # SIGHUP and SIGTERM as Ctrl-C: a command going ends with the queue
            s = queue.Queue(ledger, run, said=said)
            names = s.start(jobs)
            if args.once:
                s.tick()
                return 1 if failed else 0
            queue.hold(ledger, "queue", jobs, datetime.now().astimezone())
            _out(f"Running {len(names)} jobs on this machine: {', '.join(names)}. Each runs once per due time, "
                 "and the ledger keeps its last run. Stop with Ctrl-C.")
            try:
                s.serve()
            except KeyboardInterrupt:
                _out("\nStopped. Each job's last run stays on the ledger.")
            return 0
    finally:
        if lock:
            lock.close()


def _forget(args, root: Path) -> None:
    """Drop the jobs a scheduler that kept running held (core.queue `forget`), so health compares nothing with them. A
    ledger that does not open is left as it is: the next scheduler that starts writes its own."""
    from mandately.core import queue
    try:
        ledger, _ = _ledger(args, root)
        queue.forget(ledger)
    except Exception:  # noqa: BLE001 - the schedule is removed or installed whatever the ledger says
        pass


def _code() -> str:
    """The schedule's own loop as installed (`cli/follow.py` `WORKER_CODE`), as one digest: a worker started on other
    code runs the old loop."""
    import hashlib
    import mandately
    from mandately.cli import follow
    h = hashlib.sha256()
    for name in follow.WORKER_CODE:
        f = Path(mandately.__file__).parent / name.removeprefix("src/mandately/")
        h.update(f.read_bytes() if f.is_file() else b"")
    return h.hexdigest()


def _changed(args, root: Path, jobs):
    """What a running Hatchet worker asks after a run (adapters/hatchet.py `restart_if_changed`): what changed since it
    started with `jobs`, in words, or None. A job added, removed or changed in the schedule merged on main (the stack's
    own left out, as at the start), or its own loop's code; a schedule that does not read now (a mistake, git not
    answering) keeps what runs."""
    from mandately.core import queue
    was, code = {j.name: queue.shape(j) for j in queue.runnable(jobs)}, _code()

    def changed() -> str | None:
        if _code() != code:
            return "its own code changed"
        try:
            now = _jobs(args, root)
        except Exception:  # noqa: BLE001 - a schedule that does not read now: the worker runs what it has
            return None
        mine = [j for j in now if j.name not in stack_jobs(now)]
        moved = queue.unheld(mine, {"jobs": was})
        gone = sorted(set(was) - {j.name for j in queue.runnable(mine)})
        said = [f"{n} {how}" for n, how in moved.items()] + [f"{n} removed" for n in gone]
        return f"the schedule merged on main changed ({', '.join(said)})" if said else None
    return changed


def _only(args, root: Path, jobs) -> int:
    """`mand schedule --only <job>`: run one job now for its latest due time, its run kept on the ledger as a
    scheduler keeps it (core.queue `fire`), then stop. What an `outside` job's own timer runs; it exits 1 when the run
    was not done, and 0 when a run for that due time is on the ledger already. With `--again`, a run for that due time
    that failed or had nothing to do runs once more, and the new run replaces its record (STK-3765 item 5); without it,
    such a run is named with the command that runs it again."""
    from datetime import timezone
    from mandately.core import queue, schedule
    job = next((j for j in jobs if j.name == args.only and j.runnable), None)
    if job is None:
        raise CliError(f"Your schedule has no job `{args.only}` with a `run`. See its jobs with mand schedule "
                       "--list.", 2)
    if args.once or args.list or args.scheduler != "queue":
        raise CliError("--only runs one job now, so it goes without --once, --list and --with.", 2)
    ledger, _ = _ledger(args, root)
    now = datetime.now(timezone.utc)
    due = schedule.last_due(job, now)
    with queue.ending():                    # a timer's stop (SIGTERM) or a closed terminal ends the command too
        outcome = queue.fire(ledger, job, due, job_runner(root), lambda: datetime.now(timezone.utc), again=args.again)
    _out(f"{datetime.now().astimezone():%H:%M} {job.name}, due {_at(due)}: {outcome}.")
    last = queue.runs(ledger).get(job.name)
    if outcome == "skipped" and not args.again and last is not None and last.state in ("failed", "empty") \
            and last.due == due.astimezone(timezone.utc):
        _out(f"Its last run, for {_at(due)}, {_last(last)}. To run it again and replace that record, run mand "
             f"schedule --only {job.name} --again.")
    return 1 if outcome in ("failed", "empty") else 0


def _take(args, root: Path) -> int:
    """`mand schedule --take`: one pass of the stack's baseline loop (deploy/entrypoint.sh, STK-4595). It says on the
    ledger that this service takes a Run now on each job the stack runs and takes one on, and runs the Run now that
    waits on it once (core.queue `take_stack`): a `mand` command with the state folder given here. It reads the
    schedule as last fetched, since the watch fetches it, and exits 1 when a run was not done."""
    from mandately.core import queue, schedule
    if args.once or args.list or args.only or args.again or args.scheduler != "queue":
        raise CliError("--take runs the Run now that waits on the stack's own jobs, so it goes without --once, --list, "
                       "--only, --again and --with.", 2)
    jobs = _jobs(args, root, fetch=False)
    ledger, state = _ledger(args, root)
    run = job_runner(root)

    def stated(argv: list[str]):
        given = args.state and argv[0] in schedule.MAND and "--state" not in argv
        return run([*argv, "--state", str(state)] if given else argv)
    with queue.ending():                    # the stack's service stopping (SIGTERM) ends the command too
        got = queue.take_stack(ledger, jobs, stated, lambda: datetime.now(timezone.utc))
    for job, outcome in got.items():
        _out(f"{datetime.now().astimezone():%H:%M} {job}, asked to run now: {outcome}.")
    return 1 if any(o in ("failed", "empty") for o in got.values()) else 0


COMMANDS = {"schedule": cmd_schedule}
