# SPDX-License-Identifier: BUSL-1.1
"""`mand runner`: where the agents run (check), the steps that wait for a person (steps), agents started on the jobs
that wait, refusing any out of bounds (start, STK-2970), a job queued for it (queue), and one passed commit landed that
the git connection may not push (land: the doctor's, heals.yml `land_push`, STK-4996)."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from mandately.cli import local
from mandately.cli.common import _err, _ledger, _out, _root, _rules, _state
from mandately.cli.local import CliError


def _line(prompt: str) -> str:
    """A line the person types; the end of input (a pipe that ran out, Ctrl-D) is Enter, which leaves the step
    (STK-2756: `mand runner steps` stopped on a traceback at the second step)."""
    try:
        return input(prompt)
    except EOFError:
        _out()
        return ""


def _seconds(s: str, least: int = 30) -> int:
    units = {"s": 1, "m": 60, "h": 3600}
    try:
        n = int(s[:-1]) * units[s[-1]] if s[-1] in units else int(s)
    except (ValueError, IndexError) as e:
        raise CliError(f"{s} is not an interval. Use seconds, or a number with s, m or h, like 5m.", 2) from e
    if n < least:
        raise CliError("Watch at most every 30 seconds, so the board and GitHub are not asked too often." if least == 30
                       else f"{s} is too short. Use at least {least} seconds.", 2)
    return n


def cmd_runner(args) -> int:
    from mandately.core.policy import PolicyError
    from mandately.runner import isolation, person, zones
    root = _root(args)
    if args.action == "queue":
        return _runner_queue(args, root)
    policy, rules = _rules(args, root)
    if args.action == "land":
        return _runner_land(args, root, policy, rules)
    if args.action == "start":
        return _runner_start(args, root, policy, rules)
    if args.action == "steps":
        return _runner_steps(args, root, policy, rules)
    try:
        named = zones.load(rules)
    except PolicyError as e:
        raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e
    if not named:       # a note, not a failure: the schedule runs this job every 10 minutes on every install (STK-2804)
        _out("Your rules name no zones yet, so there is nothing to check. To check where your agents run, add "
             ".mandately/zones.yml by pull request: each place your agents run, and what it may hold.")
        return 0
    try:
        results = isolation.check(named, isolation.docker_cli)
    except (RuntimeError, OSError, ValueError) as e:
        raise CliError(f"Could not read the containers ({e}). Is Docker running, and may this user use it?") from e
    found = 0
    for r in results:
        where = ", ".join(r.containers) if r.containers else "no running container"
        _out(f"Zone {r.zone}: {where}.")
        for f in r.findings:
            _out(f"  {f.kind}: {f.text}")
        if not r.findings:
            _out("  Nothing found." if r.containers else "  Nothing to check: start its containers, or fix its "
                                                         "`match` in zones.yml.")
        found += len(r.findings)
    code = 1 if found else 0
    try:                    # a side write: the results are printed and the exit decided before it, and it changes neither
        _keep_isolation(args, root, results)
    except Exception as e:  # noqa: BLE001 - a locked, unreadable or old ledger must not stop or change the check
        _err(f"Could not keep this check on the ledger for `mand health` ({e}). The results above stand, and the "
             "next check tries again.")
    return code


def _runner_steps(args, root: Path, policy, rules: Path) -> int:
    """`mand runner steps`: the steps that wait for you, each run on your typed `yes`; with `--auto`, those your standing
    consent runs, unasked; with `--watch`, again and again, each step you Run on the stack's page taken as your `yes`;
    with `--for <person>`, a person's steps, as their deputy (runner/person.py, core.deputies)."""
    import time

    from mandately.core import deputies
    from mandately.core import steps as core_steps
    from mandately.runner import person
    board, _ = local.connect({k: v for k, v in local.load_connections(rules).items() if k == "board"})
    if board is None:
        raise CliError("Your connections name no board, so there are no steps to read.")
    who = policy.person(board.account.id)
    if args.for_person:
        d = deputies.of_person(policy, args.for_person)
        if d is None:
            raise CliError(f"people.yml names no deputy for {args.for_person}, so nothing acts for them. Add their "
                           "`deputy` row by pull request, or run your own steps without --for.", 2)
        try:                # its own board account, from its key on this machine, never the connection's
            board = board.with_token(deputies.tokens(d.person, "board", os.environ.get("MANDATELY_DEPUTY_TOKENS")))
        except (LookupError, AttributeError) as e:
            raise CliError(f"Could not act as {d.person}'s deputy: {e}. Put its board token in the file "
                           f"{d.person}.board that MANDATELY_DEPUTY_TOKENS names.") from e
        if deputies.of_actor(policy, board.account.id) != d:
            raise CliError(f"The board token in {d.person}.board is {board.account.id}'s, and people.yml names "
                           f"{d.board} as {d.person}'s deputy. Nothing was run.", 2)
        who = d.person
    if args.watch and not local.has_ledger(_state(args, root)):
        raise CliError("--watch takes a person's Run from the stack's ledger, and this machine has none. Point "
                       "MANDATELY_LEDGER_URL at your stack's ledger, or run without --watch.", 2)
    if args.auto and not policy.standing_consent.get(who):
        _err(f"people.yml gives {who} no standing consent, so --auto runs nothing unasked.")
    account = _account_of(board, policy, who) if args.for_person else board.account.id
    interactive = not args.watch and not args.auto

    def take(ref: str) -> None:             # kept as taken while it runs, so the page says so (core.steps TAKEN)
        ledger, _ = _ledger(args, root)
        try:
            core_steps.take_run(ledger, ref, who, args.name or _host(), datetime.now(timezone.utc))
        finally:
            ledger.db.close()

    def told(o) -> None:                    # what became of a Run from the page, shown on its step (core.steps `ran`)
        try:
            ledger, _ = _ledger(args, root)
            try:
                core_steps.ran(ledger, o.ref, who, args.name or _host(), datetime.now(timezone.utc), o.result, o.exit,
                               o.matched, o.why)
            finally:
                ledger.db.close()
        except Exception as e:  # noqa: BLE001 - a side write: the reply on the board stands, and the look goes on
            _err(f"Could not show on the stack's page what became of the Run on {o.ref} ({type(e).__name__}). Its "
                 "reply on the board stands.")

    if not args.watch:          # each step in turn, each command in a checkout of its own (person.in_checkout)
        done = person.drain(board, policy, account, ask=_line if interactive else None, say=_out,
                            run=person.in_checkout(root), closed=_closed_steps(args, root), auto=args.auto,
                            for_person=who)
        if args.auto and not any(o.result != "skipped" for o in done):
            _out("Nothing ran: no step that waits is one your standing consent runs.")
        return 1 if any(o.result == "failed" for o in done) else 0
    side = person.Side()
    run = person.in_checkout(root, side)
    lines = policy.standing_consent.get(who, ()) if args.auto else ()

    tried: set[str] = set()     # the steps --auto ran that did not work: a failed step stays open (runner/person.py),
    #                             so each look would run it again; its person's Run runs it, or the next start

    def one(st: dict, mark: dict | None) -> None:     # one step's run, on a thread of its own (person.Side)
        try:
            out = person.drain(_OneStep(board, st), policy, account, ask=None, say=_out, run=run, auto=args.auto,
                               runs={st["ref"]: mark} if mark else None, for_person=who, take=take if mark else None,
                               told=told if mark else None)
            if mark is None and any(o.result not in ("ok", "skipped") for o in out):
                tried.add(str(st["ref"]).upper())
        except person.Stopped:
            _out(f"{st['ref']}: the runner stopped while it ran, so it gets no reply.")
        except Exception as e:  # noqa: BLE001 - one step's error ends its own run, never the others or the watch
            _err(f"{st['ref']}: this run failed ({type(e).__name__}: {e}).")

    def look() -> None:
        """Each Run from the page, and with --auto each step the standing consent runs, started side by side: up to
        person.CAP at once, the rest left for a later look (a Run left that long lapses, core.steps RUN_LAPSE). A Run
        of a step the board does not show open for you is taken, and said. Each Run still going here is seen again
        (core.steps `keep_running`), so its step keeps saying it runs."""
        going = side.going()
        ledger, _ = _ledger(args, root)
        try:
            core_steps.keep_watching(ledger, who, args.name or _host(), datetime.now(timezone.utc))
            core_steps.keep_running(ledger, who, going, datetime.now(timezone.utc))
            runs = core_steps.runs_asked(ledger, who, datetime.now(timezone.utc))
        finally:
            ledger.db.close()
        shown = {str(st["ref"]).upper(): st for st in board.open_steps(account, closed=_closed_steps(args, root))}
        for ref, mark in runs.items():
            if ref.upper() in going:
                continue
            st = shown.get(ref.upper())
            if st is None:
                take(ref)
                told(person.Outcome(ref, "refused", why="the board does not show the step open for you"))
                continue
            side.start(ref.upper(), lambda st=st, mark=mark: one(st, mark))
        asked = {ref.upper() for ref in runs}
        for key, st in shown.items():
            if key not in going | asked | tried and deputies.run_line(lines, st.get("command")):
                side.start(key, lambda st=st: one(st, None))
    every, started_on = _seconds(args.every, least=5), _installed()
    _out(f"Watching {who}'s steps every {every} s: a Run on the stack's page runs one here"
         + (", and so does each your standing consent runs" if args.auto else "")
         + f", up to {side.cap} at once, each in a checkout of its own. Ctrl-C stops.")
    try:
        while True:
            try:
                look()
            except Exception as e:  # noqa: BLE001 - a board, network or ledger error ends one look, never the watch
                _err(f"This look failed ({type(e).__name__}: {e}). Watching goes on: the next look is in {every} s.")
            _start_again_if_changed(started_on, side)
            time.sleep(every)
    except KeyboardInterrupt:
        side.stop()
        _out("Stopped watching.")
        return 0


def _installed() -> str:
    """What this environment's Mandately is now: the commit pip recorded for it (`follow.installed_commit`), which the
    stack's follow-main job moves to each main it installs, else its version, which `pipx upgrade` moves; "" when
    neither reads."""
    from importlib import metadata

    from mandately.cli import follow
    try:
        return follow.installed_commit() or metadata.version("mandately")
    except metadata.PackageNotFoundError:
        return ""


def _start_again_if_changed(started_on: str, side) -> None:
    """After a look of `--watch`: once Mandately as installed here is no longer what it started on (`_installed`)
    and no Run goes (person.Side), the runner starts again in place on the new one, as the same command with the same
    sign-in (`_reexec`), so a fix to the runner reaches its person without a hand restart. A Run still going keeps it
    on the old code until the Run ends. The schedule's Hatchet worker ends itself the same way once its code changed
    (cli/schedule.py `_changed`, STK-4126); this starts again itself, as a person's runner may have no service to start
    it. On 2026-12-06 the dev box's runner kept the code it started on at 15:13 while follow-main installed newer mains
    (at 17:40 and 18:40 among them), and mandately#704's fix waited for a person's restart."""
    now = _installed()
    if not started_on or not now or now == started_on or side.going():
        return
    _out(f"Mandately here changed ({started_on[:12]} to {now[:12]}), and no Run goes: the runner starts again on it.")
    side.stop()
    _reexec([sys.executable, "-m", "mandately.cli", *sys.argv[1:]])


def _reexec(argv: list[str]) -> None:
    sys.stdout.flush()
    sys.stderr.flush()
    os.execv(argv[0], argv)


class _OneStep:
    """The board as one Run's thread sees it (person.Side): only its own step open; the reply, the files a step sends
    back, the close and the capabilities person.drain reads are the board's own. STK-5083 on 2026-12-06: the first step
    with `returns` ran from the page, and its files were not sent (AttributeError), as this had no `comment_files`."""

    def __init__(self, board, step: dict):
        self._board, self._step = board, step
        self.capabilities = board.capabilities

    def open_steps(self, person, closed=()) -> list[dict]:
        return [self._step]

    def comment(self, ref, text, mention=()):
        return self._board.comment(ref, text, mention)

    def comment_files(self, ref, text, files):
        return self._board.comment_files(ref, text, files)

    def close_step(self, ref):
        return self._board.close_step(ref)


def _account_of(board, policy, who: str) -> str:
    """The board's id for the person `who` (people.yml's name), whose steps name it."""
    return next((a.id for a in board.people() if policy.person(a.id) == who), who)


def _host() -> str:
    import socket
    return socket.gethostname()


def _closed_steps(args, root: Path) -> set[str]:
    """The steps closed on the ledger, when this machine has one: a step answered on the stack's page (STK-3110) is
    closed there and open on the board. Without a ledger here, the board's list stands alone."""
    try:
        if not local.has_ledger(_state(args, root)):
            return set()
        ledger, _ = _ledger(args, root)
    except CliError as e:
        _err(f"Could not read the ledger ({e}). The steps below are your board's list alone.")
        return set()
    try:
        return {r.id.removeprefix("board:") for r in ledger.rows(kind="step") if r.closed is not None}
    finally:
        ledger.db.close()


def _runner_queue(args, root: Path) -> int:
    """Queue one job on the ledger, for `mand runner start` to take."""
    from mandately.runner import jobs
    if not args.issue or not args.agent:
        raise CliError("Name the job's issue and agent, like --issue WX-12 --agent Claude.", 2)
    job = jobs.Job.read({"issue": args.issue, "agent": args.agent, "scope": args.scope, "keys": args.key,
                         "zone": args.zone})
    ledger, _ = _ledger(args, root)
    jobs.LedgerJobs(ledger).put(job)
    _out(f"Queued job {job.id} on {job.issue} for {job.agent}. mand runner start takes it.")
    return 0


def _runner_land(args, root: Path, policy, rules: Path) -> int:
    """Land one passed commit the git connection may not push (core.lander `land_one`), from the zones' clones, with
    this process's GitHub key: the stack runs it as the doctor under its grant (heals.yml `land_push`, core.doctor),
    whose own key stands in for the connection's. Never the machine's own git access (`git_remote`), so the push is
    the key's."""
    from mandately.core import lander
    from mandately.runner import clones
    if not (args.issue and args.sha and args.land_repo):
        raise CliError("Name the commit to land, like --issue WX-12 --sha <its full sha> --repository wexby/api.", 2)
    conns = local.load_connections(rules)
    if "git" not in conns:
        raise CliError("Your connections name no git connection, so nothing can land.")
    ledger, state = _ledger(args, root)
    access = {k: v for k, v in local.git_access(root, state).items() if k != "git_remote"}
    forge = local.connect({"git": conns["git"]}, access, watch=True)[1]
    try:
        folders = clones.folders(os.environ.get(clones.SETTING))
        said = lander.land_one(forge, clones.Clones(folders, state / "git" / "lands") if folders else None,
                               args.issue, args.sha, args.land_repo, policy, ledger, datetime.now(timezone.utc))
    except ValueError as e:
        raise CliError(f"{e}.") from e
    _out(said)
    return 0


def _runner_start(args, root: Path, policy, rules: Path) -> int:
    """Start an agent on each job that waits, refusing any out of bounds before it starts, then land the work the
    Reviewer passed from the outbox (`--outbox`, core.lander). Exits 1 when a job was refused or its agent failed, or a
    land was refused or failed, with --once."""
    import shlex
    import socket

    from mandately.core import lander
    from mandately.core.policy import PolicyError
    from mandately.runner import jobs, zones
    try:
        command = shlex.split(args.run or "")
    except ValueError as e:
        raise CliError(f"The command in --run does not read ({e}). Check its quotes.", 2) from e
    if not command:
        raise CliError("Name the command that starts an agent, like --run \"my-agent --issue-from-env\".", 2)
    try:
        named = zones.load(rules)
    except PolicyError as e:
        raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e
    conns = local.load_connections(rules)
    board, _ = local.connect({k: v for k, v in conns.items() if k == "board"})
    if board is None:
        raise CliError("Your connections name no board, so no job can be checked against its issue.")
    if args.outbox and "git" not in conns:
        raise CliError("The outbox lands work through your git connection, and your connections name none. Add a "
                       "`git` section to connections.yml by pull request, or start without --outbox.")
    ledger, state = _ledger(args, root)
    forge = local.connect({"git": conns["git"]}, local.git_access(root, state))[1] if args.outbox else None
    if forge is not None and not lander.may_land(forge):
        _err("Your git connection's writes are off, so the runner keeps the work in the outbox and lands none of it. "
             "To land it, set `git.writes: true` in connections.yml by pull request.")
    runner = jobs.Runner(board, policy, ledger, jobs.LedgerJobs(ledger), command,
                         name=args.name or socket.gethostname(), model_keys=tuple(args.model_key), zones=tuple(named),
                         register=local.roles(root, args.unmerged),
                         timeout=_seconds(args.timeout, least=60) if args.timeout else None,
                         outbox=Path(args.outbox).expanduser().resolve() if args.outbox else None, forge=forge)

    def said(o) -> None:
        _out(job_line(o))

    if args.once:
        done = runner.drain()
        for o in done:
            said(o)
        if not done:
            _out("No jobs wait.")
        landed = runner.land()
        if landed.opened or landed.updated:
            _out(f"Pull requests for work the Reviewer passed: {landed.opened} opened, {landed.updated} moved to a "
                 "newer commit.")
        if landed.refused:
            _out(f"Reviewed commits not landed: {landed.refused}. Each issue's row on the ledger says why.")
        for f in landed.failed:
            _err(f"{f}. The next pass tries again.")
        return 1 if any(o.result != "ok" for o in done) or landed.refused or landed.failed else 0
    runner.serve(_seconds(args.every, least=5), said=said)
    return 0


def job_line(o) -> str:
    """What `mand runner start` says of one job it took (runner/jobs.py `Outcome`): refused with why, or how its run
    ended; Agents > Runner draws the same jobs from the ledger (cli/runner_page.py `jobs`)."""
    if o.refusal:
        return f"Refused job {o.job} on {o.issue}: {o.refusal.text}"
    return f"Job {o.job} on {o.issue}: {o.result.replace('_', ' ')}" + (f", exit code {o.exit}." if o.exit is not None
                                                                        else ".")


def _keep_isolation(args, root: Path, results) -> None:
    """Keep the check's counts on the ledger, as a mark, for `mand health` and Agents > Runner: each zone's containers
    and findings by kind, counted, never a name it read. A machine with no ledger keeps none. Only
    `cmd_runner` calls it, after the check has reported, and a failure here leaves the check's exit as it was."""
    from mandately.core import health
    if not local.has_ledger(_state(args, root)):
        return
    ledger, _ = _ledger(args, root)
    ledger.set_mark(health.ISOLATION, mark_of(results, datetime.now(timezone.utc)))


def mark_of(results, at: datetime) -> str:
    """The isolation check's mark (core.health `isolation_mark`) for `results` (runner.isolation `check`): its counts,
    and each zone's containers and findings by kind, counted."""
    from collections import Counter

    from mandately.core import health
    seen = {r.zone: {"containers": len(r.containers), "found": dict(Counter(f.kind for f in r.findings))}
            for r in results}
    return health.isolation_mark(at, len(results), sum(len(r.containers) for r in results),
                                 sum(len(r.findings) for r in results), seen)


def options(verb, rules_opts) -> None:
    p = verb("runner")
    p.add_argument("action", choices=["check", "steps", "start", "queue", "land"],
                   help="check: what each zone's containers hold, by name only; steps: the steps that wait for you, "
                        "one at a time, each run on your yes; start: start an agent on each job that waits, after "
                        "refusing any out of bounds; queue: queue a job for start; land: land a passed commit your "
                        "git connection may not push, with this machine's GitHub key")
    p.add_argument("--once", action="store_true", help="start: the jobs that wait now, then stop")
    p.add_argument("--watch", action="store_true",
                   help="steps: keep looking, and run each step you Run on the stack's page, as your yes")
    p.add_argument("--auto", action="store_true",
                   help="steps: run each step your standing consent runs (people.yml `consent`), unasked")
    p.add_argument("--for", dest="for_person", metavar="PERSON",
                   help="steps: a person's steps, as their deputy, with its own board token")
    p.add_argument("--every", default="30s", help="start, steps --watch: time between looks (default: 30s)")
    p.add_argument("--model-key", action="append", default=[], metavar="NAME",
                   help="start: a key from this runner's environment that every agent gets, like ANTHROPIC_API_KEY")
    p.add_argument("--timeout", metavar="INTERVAL", help="start: stop an agent that runs longer, like 2h")
    p.add_argument("--name", help="start, steps --watch: this runner's name on the ledger (default: the machine's)")
    p.add_argument("--outbox", metavar="FOLDER",
                   help="start: the folder where the work of agents that may not push waits for the Reviewer; "
                        "then your git connection opens its pull request")
    p.add_argument("--issue", help="queue: the issue the job works on; land: the issue of the commit")
    p.add_argument("--sha", help="land: the passed commit, by its full sha")
    p.add_argument("--repository", dest="land_repo", metavar="OWNER/NAME",
                   help="land: the commit's repository, like wexby/api")
    p.add_argument("--agent", help="queue: the agent it starts, as your board names it")
    p.add_argument("--scope", action="append", default=[], metavar="REPO:PATH",
                   help="queue: a path the job will change, as consent writes it")
    p.add_argument("--key", action="append", default=[], metavar="NAME",
                   help="queue: a credential the job is handed for the work, by name")
    p.add_argument("--zone", help="queue: the zone of zones.yml it runs in")
    p.add_argument("--run", metavar="COMMAND",
                   help="start: the command that starts an agent, in quotes; the agent reads its issue from "
                        "MANDATELY_ISSUE and its brief from MANDATELY_BRIEF")
    rules_opts(p)


COMMANDS = {"runner": cmd_runner}
