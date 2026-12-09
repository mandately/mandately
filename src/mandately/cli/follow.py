# SPDX-License-Identifier: BUSL-1.1
"""`mand up --follow CHECKOUT`: the stack `mand up` set up on this server follows a Mandately checkout's main on its
own (STK-3350). A row of the team's schedule.yml runs it (`follow-main`, every 10 minutes); `cli/up.py` only hands it
the run.

Each run compares what the stack was built from (`built-from` in the stack's folder, which `mand up` writes once its
compose up succeeded: the installed package's commit, `up.built_from`) with the checkout's `origin/main`, which the
server's own fetch keeps current. It fetches nothing. Behind, it installs that commit into this `mand`'s own
environment with pip, from the checkout by its commit, so the package records the commit (pip's direct_url.json); then
it runs the new `mand up --no-prompt`, which writes the stack's files and image from the new package and recreates the
services that changed, `--wait` holding it to their healthchecks. Every extra the environment has (postgres, hatchet)
is kept. The watch finishes the pass in hand before it stops (`cli/watch.py` `_Stop`, compose.yml's
`stop_grace_period`: at most 15 minutes, which covers a pass while the watch's cadence is 5 minutes or less, the
healthcheck's three intervals; a slower watch can have a longer pass that a recreate cuts off), so a recreate does not
cut a land or a merge in half within that time.

Once per change: the state file `follow.json` in the stack's folder keeps the main commit last tried and what came of
it. A commit tried once is never tried again, whatever came of it; a newer main is a new change. A stopped service is
left alone and the run tries again on the next tick, said once.

What needs a person is named once, as one line on the log and one notice on the team chat (core.notify
`stack.behind`, from a `follow:` mark on the stack's ledger, pushed by the watch or `mand health --push`, as the rules
in connections.yml `notify` say). Each, and its fix:
- the ledger moves to another schema: main's `core/ledger.py` SCHEMA_VERSION against the stack's ledger. Applying a
  migration is a person's decision (`mand upgrade --apply`, docs/workspace-management/upgrades.md), so nothing is installed;
- pip could not install the commit;
- `mand up` stopped: a setting it would ask for at a prompt, a lost password, docker compose failing or a service not
  healthy after the recreate. Its whole output is in `follow.log` in the stack's folder;
- the schedule's Hatchet worker runs its loop from the code it started with. Each job is a process of its own, so it
  runs the new package at once; a change to the loop's own files (`WORKER_CODE`) waits until the worker starts again.
  The job never restarts it (a restart stops every job the worker runs, this one included): the worker, as a service,
  ends itself once a run ends with no other going and starts again on the new loop (cli/schedule.py `_changed`,
  STK-4126), so the run's line says so and no person is asked.

Once the stack runs main, the run keeps the commit and the time on the stack's ledger, as the mark `runs:<repo>`
(core.waits RUNS, `<repo>` the checkout's origin as `owner/name`, or, for an origin that is a folder, that folder's
own: STK-4168), once per commit: what an `after` on a fix's code reads to know the fix is live where it runs
(core.waits `after_live`, STK-4129). A stack found at main with no mark for it gets one with the time it was found.
Beside it, `runs:<repo>@<commit>` keeps the first time the stack ran each commit, never written again: `runs:<repo>`'s
time moves on with each newer commit, and a change is live since the first commit built with it ran (core.waits
`runs`, STK-4305).

Not for a team that installs a released package: its upgrade is a pin change (deploy/README.md "Upgrades"), so the
default pack names the row in a comment only.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from mandately.cli import local
from mandately.cli.local import CliError

STATE = "follow.json"           # in the stack's folder: the main commit last tried, and what came of it
LOG = "follow.log"              # in the stack's folder: the last try's whole output
MAIN = "refs/remotes/origin/main"   # the checkout's main, as its own fetch keeps it; never a branch of its own
MARK = "follow:"                # the stack's ledger marks core.notify reads: what needs a person, by its commit
STACK, WORKER = f"{MARK}stack", f"{MARK}worker"
RUNS = "runs:"                  # the stack's ledger mark of the commit it runs, by repository (core.waits RUNS)
ORIGIN = re.compile(r"^(?:(?!file:)[a-z][a-z0-9+.-]*://[^/]+/|[^@/\s]+@[^:/\s]+:)(?P<repo>[^/\s]+/[^/\s]+?)"
                    r"(?:\.git)?/*$")  # `owner/name` of an origin's URL (https://host/owner/name.git, git@host:owner/name)
FOLDER = re.compile(r"^(?:file://[^/]*)?(?P<path>[^:]+)$")    # an origin that is a folder on this machine
HOPS = 5                        # folders read through, origin by origin, before one names a repository
LEDGER = "src/mandately/core/ledger.py"     # SCHEMA_VERSION, read at main's commit
SCHEMA = re.compile(r'^SCHEMA_VERSION = "(\d+)"', re.M)
WORKER_CODE = ("src/mandately/adapters/hatchet.py", "src/mandately/cli/schedule.py", "src/mandately/core/schedule.py",
               "src/mandately/core/queue.py")   # the schedule's own loop: a long-running worker keeps them in memory
INSTALL_TIMEOUT = 15 * 60
UP_TIMEOUT = 50 * 60            # a schedule job gets an hour; a recreate waits for a pass to end (stop_grace_period)


@dataclass
class Tick:
    """What one run did: `live`, `named` (a person's piece, once), `waiting` (a retry next run) or `nothing`."""
    outcome: str
    line: str = ""


def short(commit: str) -> str:
    return commit[:8]


def _git(run, checkout: Path, *args: str) -> str:
    r = run(["git", "-C", str(checkout), *args])
    if r.returncode != 0:
        why = (r.stderr or r.stdout or "").strip().splitlines()
        raise CliError(f"git could not read {checkout} ({why[-1] if why else 'no reason given'}). Check that it is a "
                       "checkout of Mandately whose origin is fetched, then run this again.")
    return r.stdout.strip()


def main_commit(run, checkout: Path) -> str:
    """The checkout's main, as its origin was last fetched: `refs/remotes/origin/main`, never its own branch."""
    return _git(run, checkout, "rev-parse", "--verify", "--quiet", f"{MAIN}^{{commit}}")


def schema_at(run, checkout: Path, commit: str) -> str | None:
    """The ledger schema the Mandately at `commit` writes (core/ledger.py SCHEMA_VERSION); None when not found."""
    m = SCHEMA.search(_git(run, checkout, "show", f"{commit}:{LEDGER}"))
    return m[1] if m else None


def installed_commit() -> str | None:
    """The commit this environment's Mandately was installed from, as pip records a VCS install (direct_url.json);
    None for a released package or a folder."""
    try:
        raw = metadata.distribution("mandately").read_text("direct_url.json")
        return (json.loads(raw).get("vcs_info") or {}).get("commit_id") if raw else None
    except (metadata.PackageNotFoundError, ValueError, AttributeError):
        return None


def extras() -> list[str]:
    """The extras this environment has: each of the package's whose requirements are all installed, so an install
    keeps postgres and hatchet where the server had them."""
    try:
        dist = metadata.distribution("mandately")
    except metadata.PackageNotFoundError:
        return []
    have = []
    for extra in dist.metadata.get_all("Provides-Extra") or []:
        reqs = [r for r in dist.requires or [] if re.search(rf"extra\s*==\s*[\"']{re.escape(extra)}[\"']", r)]
        names = [re.match(r"[A-Za-z0-9._-]+", r)[0] for r in reqs]
        if names and all(_has(n) for n in names):
            have.append(extra)
    return have


def _has(name: str) -> bool:
    try:
        metadata.distribution(name)
        return True
    except metadata.PackageNotFoundError:
        return False


def requirement(checkout: Path, commit: str, kept: list[str]) -> str:
    """Mandately at `commit` from the checkout, as pip installs it from git: by its commit, so the package records it.
    `file://localhost/`: the form older pips also read."""
    return f"mandately{'[' + ','.join(kept) + ']' if kept else ''} @ git+file://localhost{checkout}@{commit}"


def _within(long, argv: list[str], timeout: int) -> subprocess.CompletedProcess:
    """`long(argv, timeout)`; past its time, an exit of 124 that says so, so the try is kept and never made twice."""
    try:
        return long(argv, timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 124, "", f"It ran past {timeout // 60} minutes and was stopped.\n")


def install(long, checkout: Path, commit: str) -> tuple[bool, str]:
    """`commit` installed into this `mand`'s environment: its dependencies first, then the package itself in place
    (pip keeps a same-version package from a URL as it is, so it is reinstalled without its dependencies). (done,
    pip's output)"""
    req = requirement(checkout, commit, extras())
    pip = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-input"]
    said = ""
    for argv in ([*pip, req], [*pip, "--force-reinstall", "--no-deps", req]):
        r = _within(long, argv, INSTALL_TIMEOUT)
        said += (r.stdout or "") + (r.stderr or "")
        if r.returncode != 0:
            return False, said
    return True, said


def up_argv(args) -> list[str]:
    """The new `mand up`, unattended: a process of its own, so it writes the stack from the package just installed."""
    return [sys.executable, "-m", "mandately.cli", *(["-C", args.repo] if getattr(args, "repo", None) else []), "up",
            "--no-prompt", *(["--dir", args.dir] if args.dir else [])]


def _last(text: str) -> str:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip() and not ln.startswith("  ")]
    return lines[-1].rstrip(".") if lines else "no reason given"


def read_state(d: Path) -> dict:
    try:
        return json.loads((d / STATE).read_text())
    except (OSError, ValueError):
        return {}


def write_state(d: Path, commit: str, outcome: str, why: str, now: datetime, runs: str | None = None) -> None:
    local.write_private(d / STATE, json.dumps({"commit": commit, "outcome": outcome, "why": why,
                                               "at": now.isoformat(), **({"runs": runs} if runs else {})},
                                              indent=2) + "\n")


def origin_repo(run, checkout: Path, hops: int = HOPS) -> str | None:
    """The checkout's origin as `owner/name`, as the git connection names a repository. An origin that is a folder (a
    clone of the server's own clone, as the stack's checkout is: STK-4168) names the repository its own origin names,
    read through at most `hops` folders; None when none names one."""
    r = run(["git", "-C", str(checkout), "remote", "get-url", "origin"])
    url = (r.stdout or "").strip() if r.returncode == 0 else ""
    if m := ORIGIN.search(url):
        return m["repo"]
    folder = FOLDER.match(url)
    return origin_repo(run, checkout / folder["path"], hops - 1) if folder and hops > 0 else None


def _runs(run, url: str | None, checkout: Path, d: Path, commit: str, now: datetime) -> bool:
    """The mark `runs:<repo>` for `commit` on the stack's ledger, and `runs:<repo>@<commit>` unless kept already, the
    first time the stack ran it, which a newer commit never moves (core.waits `runs`, STK-4305): True once kept (the
    state file says so after)."""
    repo = origin_repo(run, checkout)
    value = {"commit": commit, "at": now.isoformat()}
    return bool(repo) and _mark(url, f"{RUNS}{repo}", value, first=f"{RUNS}{repo}@{commit}") == ""


def stopped(d: Path, run) -> list[str]:
    """The watch and the dashboards services that are not running (stopped, exited, paused, or never made): each is
    left alone, as the control plane's restart_idle leaves a stopped container."""
    from mandately.cli import up as up_cli
    r = run(up_cli.compose(d, "ps", "--all", "--format", "json"))
    if r.returncode != 0:
        raise CliError(f"docker compose could not list the stack's services ({_last(r.stderr or r.stdout)}).")
    text = (r.stdout or "").strip()
    try:
        rows = json.loads(text) if text.startswith("[") else [json.loads(x) for x in text.splitlines() if x.strip()]
    except ValueError as e:
        raise CliError("docker compose ps said something this run could not read.") from e
    up = {x.get("Service") for x in rows if x.get("State") == "running"}
    return [s for s in ("mandately", "dashboards") if s not in up]


def _mark(url: str | None, name: str, value: dict | None, first: str | None = None) -> str:
    """The `follow:` mark on the stack's ledger, set or dropped, and the mark `first` set to the same value where the
    ledger has none; "" when done, else why not."""
    if not url:
        return "the stack's .env names no database password"
    from mandately.adapters import postgres
    try:
        led = postgres.PostgresLedger(url)
        try:
            text = json.dumps(value, sort_keys=True) if value is not None else None
            if first and text and first not in led.marks(first):
                led.set_mark(first, text)
            led.set_mark(name, text)
        finally:
            led.close()
    except Exception as e:  # noqa: BLE001 - the log line goes out whatever the ledger says
        return f"{type(e).__name__}: {e}"
    return ""


def follow(args, io) -> int:
    """One run of the job, as the module's docstring says: each action one line, and nothing said with nothing to do."""
    tick = run_once(args, io)
    if tick.line:
        io.out(tick.line)
    return 0 if tick.outcome in ("live", "waiting", "nothing") else 1


def run_once(args, io, now: datetime | None = None) -> Tick:
    from mandately.cli import up as up_cli
    now = now or datetime.now(timezone.utc)
    d = up_cli.stack_dir(args.dir)
    if not (d / ".env").is_file() or not (d / up_cli.OVERRIDE).is_file():
        raise CliError(f"No stack in {up_cli._home(d)} to follow. Run mand up once, then this job keeps it at main.")
    checkout = Path(args.follow).expanduser().resolve()
    main = main_commit(io.run, checkout)
    built = up_cli.built_from(d)
    state = read_state(d)
    values = local.read_env_file(d / ".env")
    url = up_cli.ledger_url(values) if values.get("POSTGRES_PORT") and values.get("MANDATELY_DB_PASSWORD") else None
    if built == main:
        if state.get("outcome") == "named":       # a person brought it to main: the notice's fact no longer holds
            _mark(url, STACK, None)
            write_state(d, main, "live", "a person ran mand up", now)
            state = read_state(d)
        if state.get("runs") != main and _runs(io.run, url, checkout, d, main, now):
            write_state(d, main, state.get("outcome") or "live", state.get("why") or "", now, runs=main)
        return Tick("nothing")
    if state.get("commit") == main and state.get("outcome") in ("live", "named"):
        return Tick("nothing")                    # tried once: never a second try for the same commit

    def wait(why: str) -> Tick:
        said = state.get("commit") == main and state.get("outcome") == "waiting" and state.get("why") == why
        write_state(d, main, "waiting", why, now)
        return Tick("waiting", "" if said else (f"{now:%H:%M} Main is at {short(main)} and the stack runs "
                                                f"{short(built) if built else 'an unknown build'}: {why}. The next "
                                                "run tries again."))

    def named(why: str, fix: str) -> Tick:
        write_state(d, main, "named", why, now)
        text = (f"The stack runs {short(built) if built else 'an unknown build'}, and main is at {short(main)}, "
                f"which needs a person: {why}. {fix}")
        kept = _mark(url, STACK, {"commit": main, "text": text, "at": now.isoformat()})
        lost = f" The team chat hears nothing of it: the stack's ledger took no mark ({kept})." if kept else ""
        return Tick("named", f"{now:%H:%M} {text} Not tried again for {short(main)}.{lost}")

    down = stopped(d, io.run)
    if down:
        return wait(f"{' and '.join(down)} {'is' if len(down) == 1 else 'are'} not running, and a stopped service is "
                    "left alone")
    want = schema_at(io.run, checkout, main)
    try:
        from mandately.adapters import postgres
        have = postgres.schema_of(url) if url else None
    except Exception as e:  # noqa: BLE001 - an unreachable ledger is the stack's, tried again next run
        return wait(f"the stack's ledger could not be read ({type(e).__name__}: {e})")
    if have is not None and want is not None and have != want:
        return named(f"its ledger moves from schema {have} to schema {want}",
                     "Stop the schedule's worker and timers and the watch, back up the database, install main into "
                     f"this mand ({sys.executable} -m pip install '{requirement(checkout, main, extras())}') and run "
                     "mand upgrade --apply --postgres, as the upgrade guide says. Then run mand up and start the "
                     "worker again.")
    before = installed_commit()
    if before != main:
        done, said = install(io.long, checkout, main)
        (d / LOG).write_text(said)
        if not done:
            return named(f"pip could not install it ({_last(said)})",
                         f"Read pip's output in {up_cli._home(d / LOG)}, fix it, then install main and run mand up.")
        io.out(f"{now:%H:%M} Installed main at {short(main)} from {checkout}.")
    r = _within(io.long, up_argv(args), UP_TIMEOUT)
    (d / LOG).write_text((r.stdout or "") + (r.stderr or ""))
    if r.returncode != 0:
        return named(f"mand up stopped ({_last(r.stderr or r.stdout)})",
                     f"Read its output in {up_cli._home(d / LOG)}, fix it, then run mand up.")
    after = up_cli.built_from(d)
    if after != main:
        return named(f"mand up ran, and the stack says it was built from {after or 'nothing it recorded'}",
                     f"Read its output in {up_cli._home(d / LOG)}, then run mand up.")
    write_state(d, main, "live", "", now, runs=main if _runs(io.run, url, checkout, d, main, now) else None)
    _mark(url, STACK, None)                       # an older commit's notice: its fact no longer holds
    was = short(built) if built else "an unknown build"
    line = f"{now:%H:%M} Recreated the stack at main, {short(main)}: it ran {was}."
    moved = _worker_moved(io.run, checkout, before, main)
    if moved:
        line += (f" Main at {short(main)} changes the schedule's own loop ({', '.join(moved)}). Each job runs the new "
                 "code already; the Hatchet worker starts again by itself once this run ends with no other going, and "
                 "runs the new loop from then. Nobody needs to restart it.")
    _mark(url, WORKER, None)                      # an older notice to restart it by hand no longer holds
    return Tick("live", line)


def _worker_moved(run, checkout: Path, before: str | None, main: str) -> list[str]:
    """The schedule's own loop files that changed between the installed commit and main, when a long-running Hatchet
    worker runs them on this machine; [] when none did, no worker runs, or the installed commit is not known."""
    from mandately.cli import schedule as schedule_cli
    if not before or not schedule_cli._worker(schedule_cli._ours()):
        return []
    r = run(["git", "-C", str(checkout), "diff", "--name-only", before, main, "--", *WORKER_CODE])
    return [ln for ln in (r.stdout or "").split() if ln] if r.returncode == 0 else []
