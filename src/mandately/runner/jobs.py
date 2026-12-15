# SPDX-License-Identifier: BUSL-1.1
"""Jobs: the runner pulls an agent's job, refuses one out of bounds before the agent starts, and reports each run to
the ledger (STK-2970). `mand runner start` runs it.

A job names the issue it works on, the agent, what it will change (`scope`, as consent writes it: `<repo>:<path>`)
and the credentials it is handed for the work (`keys`, by name). It never carries a command: the runner starts every
agent with its own, given when the runner starts, so whoever can queue a job cannot run anything on this machine.

Before the agent starts, the runner reads the issue from the board through the brief (core.brief `read`, the issue and
its ancestors) and refuses the job when one of these holds:
    unread    the board could not be read
    unknown   the board has no such issue
    closed    the issue is done or cancelled
    start     its class starts on a person's word (`release`) and nobody said it, on it or on an ancestor whose release
              covers it
    hold      a `hold` is the latest word on it or on an ancestor
    scope     it would change a path outside its consent that the merge check binds, or names a path that is no
              `<repo>:<path>` inside its repository
    keys      it would hold a credential its consent does not name
Its consent is the one the merge check reads (core.engine `consent_of`): the issue's blocks, each parent's under
classes.yml `consent_with_parent`, and every `widen` or bounds reply recorded above it, which `brief.read` copies from
the watch's ledger. A path is bound as the merge check binds it (core.engine `outside_consent`, which core.gate calls):
under classes.yml `consent_scope: held`, only a path sensitive.yml `go_paths` holds, under `all` every path, and never
one in `free_paths`. Its keys are read as the merge check reads a change's (core.gate `_keys_outside`: the consent's
`keys_outside`). So a job runs on a path its change will pass, and on one only a widening or the parent's block names
(STK-3557; the control plane's one reader, tools/preapproval.py:547 `lineage_consent`: "A child inherits its lineage's
consent").
    zone      it, or the runner's model keys, would hold a credential its zone (zones.yml) does not list; or it names
              no zone and the runner starts each agent in its job's zone (`{zone}` in the command)
    missing   it needs a credential this runner does not hold, or its zone's key file is open to other users
A job with no scope works within its issue's consent; either way the merge check on each change still checks every
path. A refusal is a `run` row closed as `refused`, with a `refuse` transition that names the rule and says why: `mand
health` lists it. A job in bounds reaches the ledger as the board's own runs do, through the engine: `run.started`
before the agent starts, `run.finished` with its outcome and minutes once it ends.

The keys stay with the runner (STK-3009). It holds the team's model keys and credentials on its own machine: each
zone's in a file of its own (keys.py), the rest in its own environment. An agent gets only a few plain settings (PATH,
HOME, ...), the runner's model keys and the job's keys, read when it starts, its zone's file first; a zone's file
reaches no agent of another zone. The command can start the agent in a container of its zone: in it, the word `{env}`
becomes `-e NAME` for each name the agent gets, so a value is handed through the environment and never on a command
line, and `{zone}` becomes the job's zone, as in `--label mandately.zone={zone}`, which `mand runner check` then
checks. An agent the runner starts as a plain process runs as the runner's own user and could read its files: give
each zone its container. Nothing written holds a value: a row names keys, never their values; the value of any key the
runner holds is cut out of every text it records and of the agent's output as the runner passes it on, and every
record then goes through the redaction (evidence.redact).

Where jobs come from: `Jobs`, `pull` (the next job, taken so no other pull gets it). The default is `LedgerJobs`, a
queue on the ledger's marks (`runner-job:`), which `put` fills; run one runner per ledger, as the schedule's queue. The
scheduler's contract (adapters/base.py `Scheduler`) runs the schedule's commands and has no agent jobs yet.

Landing for an agent that may not push (STK-3029): given an outbox (runner.outbox) and the git connection, a job whose
zone may not push (`push: false`, the default, and a job with no zone) gets a folder of its own for its work, as
`MANDATELY_LAND` and the word `{land}`. Once the run ends well, the runner reads the bundle the agent left there into
the outbox, and `run.finished` names its commit (`head`) and repository (`repo`: the job's, else the one its scope
names). `land` then lands each commit the Reviewer passed (core.lander): the agent never holds a push credential.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Iterator, Mapping, Protocol

from mandately.core import brief, consent, engine, lander, queue
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, Transition
from mandately.core.policy import PolicySet
from mandately.evidence import redact
from mandately.runner import keys as key_files
from mandately.runner.outbox import Outbox
from mandately.runner.zones import Zone

MARK = "runner-job:"
RULE = "runner"
RUNNER = Actor("mandately-runner", "Mandately runner", "bot")
# What an agent gets from the runner's environment besides its keys: plain settings, never a credential.
PLAIN = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TZ", "TMPDIR")
# What the runner tells every agent about its job: never a credential, so never cut from its output.
JOB_SETTINGS = ("MANDATELY_ISSUE", "MANDATELY_JOB", "MANDATELY_BRIEF", "MANDATELY_LAND")
ENV_WORD, ZONE_WORD = "{env}", "{zone}"     # in the runner's command: the agent's environment by name, the job's zone
LAND_WORD = "{land}"                        # and the folder it leaves its work in, for the Lander (STK-3029)
REASONS = ("unread", "unknown", "closed", "start", "hold", "scope", "keys", "zone", "missing")


def entry_path(path: str) -> str | None:
    """`path` as a consent entry keeps it: None with a `..` segment or a leading `/`, else without a leading `./`.
    The same rule as core.consent `parse` (core/consent.py was outside STK-2970's consent; one helper there would
    serve both)."""
    if ".." in path.split("/") or path.startswith("/"):
        return None
    return re.sub(r"^(?:\./)+", "", path)


@dataclass(frozen=True)
class Job:
    id: str
    issue: str                                      # the board issue it works on, like WX-12
    agent: str                                      # the agent it starts, as the board names it
    scope: tuple[str, ...] = ()                     # what it will change: <repo>:<path or glob>
    keys: tuple[str, ...] = ()                      # the credentials it is handed for the work, by name
    zone: str | None = None                         # where it runs, a zone of zones.yml
    repo: str | None = None                         # the repository it works in, owner/name, where its work lands

    def entries(self) -> list[tuple[str, str]]:
        """Its scope as (repo, path); a malformed entry is ("", entry), which no consent covers. An entry is held to
        the rule consent's own entries are (`entry_path`), so `..` cannot step out of what a consent glob covers."""
        out = []
        for s in self.scope:
            m = consent.ENTRY.match(s.strip())
            path = entry_path(m.group("path")) if m else None
            out.append((m.group("repo"), path) if m and path is not None else ("", s))
        return out

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @classmethod
    def read(cls, value: str | Mapping) -> Job:
        d = json.loads(value) if isinstance(value, str) else dict(value)
        if not isinstance(d, Mapping) or not d.get("issue") or not d.get("agent"):   # JSON that is no object names none
            raise ValueError("a job names its issue and its agent")
        return cls(str(d.get("id") or uuid.uuid4().hex[:12]), str(d["issue"]).upper(), str(d["agent"]),
                   tuple(map(str, d.get("scope") or ())), tuple(map(str, d.get("keys") or ())), d.get("zone"),
                   d.get("repo"))

    def lands_in(self) -> str | None:
        """The repository its work lands in: its own `repo`, else the one repository its scope names."""
        named = {r for r, _ in self.entries() if r}
        return self.repo or (named.pop() if len(named) == 1 else None)


class Jobs(Protocol):
    """Where a runner takes its jobs from."""

    def pull(self) -> Job | None:
        """The next job, taken so no other pull gets it; None when none waits."""
        ...


class LedgerJobs:
    """The default queue: each waiting job is a ledger mark `runner-job:<queued at>:<id>`, oldest first. A job pulled
    is the runner's from then on, and its run row says what became of it."""

    def __init__(self, ledger, clock: Callable[[], datetime] | None = None) -> None:
        self.ledger, self.clock = ledger, clock or _now

    def put(self, job: Job) -> str:
        """Queue `job`; returns its id."""
        self.ledger.set_mark(f"{MARK}{self.clock().isoformat()}:{job.id}", job.to_json())
        return job.id

    def queued(self) -> Iterator[tuple[str, Job | None]]:
        """Each mark of the queue, oldest first, with its job: None for a mark that is no job."""
        for name, value in sorted(self.ledger.marks(MARK).items()):
            try:
                yield name, Job.read(value)
            except (ValueError, TypeError):
                yield name, None

    def waiting(self) -> list[Job]:
        return [job for _, job in self.queued() if job is not None]

    def pull(self) -> Job | None:
        for name, job in self.queued():
            self.ledger.set_mark(name, None)
            if job is not None:                 # a mark that is no job: dropped, never a stopped runner
                return job
        return None


@dataclass(frozen=True)
class Refusal:
    reason: str                                     # one of REASONS
    rule: str                                       # the rule behind it, as a transition cites it
    text: str                                       # one sentence: what is out of bounds and what to do


@dataclass(frozen=True)
class Outcome:
    job: str
    issue: str
    result: str                                     # refused, ok, failed, timed_out
    refusal: Refusal | None = None
    exit: int | None = None


def bounds(job: Job, row: Row | None, issue_ledger, policy: PolicySet, held: Iterable[str],
           model_keys: Iterable[str] = (), zones: Iterable[Zone] = (), zoned: bool = False) -> Refusal | None:
    """Why `job` may not start, the first reason found; None when it is in bounds. `row` and `issue_ledger` are the
    issue as `brief.read` gives them, whose consent is read as the merge check reads it (core.engine `consent_of`),
    `held` the names of the credentials this runner holds for the job, and `zoned` whether the runner starts each agent
    in its job's zone."""
    if row is None:
        return Refusal("unknown", f"{RULE}.unknown", f"The board has no issue {job.issue}. Queue the job on the issue "
                                                     "the work is for.")
    if row.closed is not None:
        return Refusal("closed", f"{RULE}.closed", f"{job.issue} is {row.state.replace('_', ' ')}, so no agent starts "
                                                   "on it. Reopen it to start one.")
    for rule, said in brief.stops(row, policy, issue_ledger):
        reason = "hold" if rule == "command.hold" else "start"
        return Refusal(reason, rule, f"{job.issue} may not start yet. {said}")
    issue, entries = row.id.removeprefix("board:"), job.entries()
    bound = {(r, p) for r in dict.fromkeys(r for r, _ in entries if r)     # each repo's paths, as the merge check binds
             for p in engine.outside_consent(issue, r, [x for y, x in entries if y == r], policy, issue_ledger)}
    outside = [f"{r}:{p}" if r else p for r, p in entries if not r or (r, p) in bound]
    if outside:
        return Refusal("scope", "consent.scope", f"The job would change {', '.join(outside)}, which {job.issue}'s "
                                                 "consent does not cover. Queue it within the consent, or widen the "
                                                 "consent in a comment by someone who may release.")
    names = list(dict.fromkeys(job.keys))
    c = engine.consent_of(issue, policy, issue_ledger) or consent.Consent()     # read as core.gate `_keys_outside`
    extra = c.keys_outside(names)
    if extra:
        return Refusal("keys", "consent.keys", f"The job would hold {', '.join(extra)}, which {job.issue}'s consent "
                                               "does not name. Queue it without them, or name them in the consent.")
    if zoned and not job.zone:
        return Refusal("zone", f"{RULE}.zone", "This runner starts each agent in its job's zone, and the job names "
                                               "none. Queue it again with the zone it runs in.")
    if job.zone:
        zone = next((z for z in zones if z.name == job.zone), None)
        if zone is None:
            return Refusal("zone", f"{RULE}.zone", f"The job runs in zone {job.zone}, which zones.yml does not name. "
                                                   "Name the zone, or queue the job in one it names.")
        unlisted = [k for k in dict.fromkeys([*model_keys, *names]) if k not in zone.keys]
        if unlisted:
            return Refusal("zone", f"{RULE}.zone", f"Zone {zone.name} does not list {', '.join(unlisted)} under "
                                                   "`keys`. Add them to zones.yml by pull request, or run the job "
                                                   "elsewhere.")
    have = set(held)
    missing = [k for k in dict.fromkeys([*model_keys, *names]) if k not in have]
    if missing:
        return Refusal("missing", f"{RULE}.missing", f"This runner holds no {', '.join(missing)}. Set it in the "
                                                     "runner's environment, then queue the job again.")
    return None


def environment(job: Job, model_keys: Iterable[str], own: Mapping[str, str], issue_brief: str,
                held: Mapping[str, str] | None = None) -> dict[str, str]:
    """What the agent starts with: the plain settings from the runner's own environment, the runner's model keys and
    the job's keys from what it holds for the job (`held`, keys.held; default its own environment), and the job's
    issue, id and brief."""
    held = own if held is None else held
    env = {k: own[k] for k in PLAIN if k in own}
    env.update({k: held[k] for k in (*model_keys, *job.keys) if k in held})
    env.update({"MANDATELY_ISSUE": job.issue, "MANDATELY_JOB": job.id, "MANDATELY_BRIEF": issue_brief})
    return env


def expand(command: Iterable[str], job: Job, env: Mapping[str, str]) -> list[str]:
    """The runner's command for `job`: the word `{env}` becomes `-e NAME` for each name in the agent's environment but
    the plain settings (docker's form, which reads the value from the environment it is started with), `{zone}` the
    job's zone, and `{land}` the folder it leaves its work in (`MANDATELY_LAND`)."""
    out: list[str] = []
    for word in command:
        if word == ENV_WORD:
            for k in env:
                if k not in PLAIN:
                    out += ["-e", k]
        else:
            out.append(word.replace(ZONE_WORD, job.zone or "").replace(LAND_WORD, env.get("MANDATELY_LAND", "")))
    return out


Launch = Callable[[list[str], Mapping[str, str], "float | None"], int]    # (command, environment, timeout) -> exit


def launch(command: list[str], env: Mapping[str, str], timeout: float | None, out=None) -> int:
    """Start the agent and wait for it: its exit code; 124 when it ran past `timeout` seconds and was stopped, with
    every process it started (it runs in a session of its own: SIGTERM, then SIGKILL to what is left after core.queue
    STOP_GRACE seconds). A `docker run` client passes the SIGTERM on to its container. That session hears none of the
    terminal's signals, so the caller takes SIGHUP and SIGTERM itself (core.queue `ending`), and an interrupted wait
    ends the agent the same way. What it prints is passed on line by line to `out` (default the runner's own output),
    with the value of every key it was handed cut out, so the runner's log never holds one."""
    hide = [v for k, v in env.items() if k not in PLAIN and k not in JOB_SETTINGS]
    out = out or sys.stdout

    def passed_on() -> None:
        for line in p.stdout:
            out.write(scrub(line, hide))
            out.flush()

    p = subprocess.Popen(command, env=dict(env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         errors="replace", start_new_session=True)
    try:
        reader = threading.Thread(target=passed_on, daemon=True)
        reader.start()
        code = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _end(p)
        code = 124
    except BaseException:
        _end(p)                 # the runner stopped (Ctrl-C, `Ended`): in its own session, the agent never heard it
        raise
    reader.join(timeout=5)
    return code


def _end(p: subprocess.Popen) -> None:
    """Stop `p` and every process it started: SIGTERM to its group, then SIGKILL to what of it outlived the grace, or
    at once when the wait is interrupted."""
    try:
        _signal(p, signal.SIGTERM)
        until = time.monotonic() + queue.STOP_GRACE
        while time.monotonic() < until:
            p.poll()                    # the group outlives its leader while a process it started runs on
            if not _signal(p, 0):
                break
            time.sleep(0.1)
    finally:
        _signal(p, signal.SIGKILL)
        p.wait()


def _signal(p: subprocess.Popen, sig: int) -> bool:
    """Send `sig` to `p`'s group: False once none of it is left."""
    try:
        os.killpg(p.pid, sig)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def scrub(text: str, values: Iterable[str]) -> str:
    """`text` with each value of a key the runner holds cut out, then redacted (evidence.redact)."""
    for v in sorted({v for v in values if v and len(v) >= 4}, key=len, reverse=True):
        text = text.replace(v, redact.MARK.format("named-secret"))
    return redact.text(text)[0]


def event_id(job_id: str, kind: str) -> str:
    """The event id of the runner's record of `kind` (`run.started`) for the job `job_id`: what the ledger's dedupe
    needs, and what a reader compares whole (cli/runner_page.py `_took`), never parses."""
    return f"runner:{job_id}:{kind.split('.', 1)[1]}"


@dataclass
class Runner:
    """Pulls jobs from `jobs` and starts each in bounds with `command`. `board` reads the issue (`history`), `ledger`
    takes the records, `env` is the runner's own environment, `model_keys` the names of the keys every agent gets."""
    board: object
    policy: PolicySet
    ledger: object
    jobs: Jobs
    command: list[str]
    name: str = "runner"
    env: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))
    model_keys: tuple[str, ...] = ()
    zones: tuple[Zone, ...] = ()
    keys_dir: Path | None = None                    # each zone's key file (keys.py); default keys.folder()
    register: list | None = None
    timeout: float | None = None
    run: Launch | None = None                       # default: `launch`
    clock: Callable[[], datetime] = _now
    outbox: Path | None = None                      # where the work of agents that may not push waits (outbox.py)
    forge: object | None = None                     # the git connection the Lander pushes and opens pull requests with

    def _event(self, kind: str, job: Job, actor: Actor, at: datetime, **data) -> Event:
        base = {"job_id": job.id, "request": job.issue, "agent": job.agent, "runner": self.name}
        if job.zone:
            base["zone"] = job.zone
        return Event("board", kind, at, f"{job.issue}/runs/{job.id}", actor, {**base, **data},
                     id=event_id(job.id, kind))

    def held(self, job: Job) -> dict[str, str]:
        """Every key the runner holds for `job`: its own environment, with the job's zone's file over it. Raises
        keys.Open when that file is open to other users."""
        return key_files.held(self.env, self.keys_dir or key_files.folder(self.env), job.zone)

    def _secrets(self, job: Job) -> list[str]:
        """The values no record may hold: every key the runner holds, by its name or as a model or job key, and every
        value in the job's zone's file."""
        named = {*self.model_keys, *job.keys}
        try:
            own = key_files.zone_file(self.keys_dir or key_files.folder(self.env), job.zone)
        except key_files.Open:
            own = {}
        return [v for k, v in {**self.env, **own}.items() if k in named or k in own or redact.SECRET_KEY.match(k)]

    def refuse(self, job: Job, why: Refusal, impact: str | None) -> None:
        """The refusal on the ledger: a run row closed as `refused` and its `refuse` transition. Once per job."""
        rid = f"board:{job.issue}/runs/{job.id}"
        if self.ledger.get(rid) is not None:
            return
        at = self.clock()
        e, _ = redact.event(self._event("run.refused", job, RUNNER, at, rule=why.rule))
        row = Row(id=rid, kind="run", state="refused", opened=at, updated=at, closed=at, outcome="refused",
                  impact=impact, refs=[f"board:{job.issue}"],
                  data={k: e.data[k] for k in engine.RUN_DATA if k in e.data} | {"refused": why.reason,
                                                                                 "keys": list(job.keys)})
        self.ledger.put(row)
        self.ledger.record(Transition(rid, at, "refused", RUNNER.id, RUNNER.type, event=e.id, verdict="refuse",
                                      rule=why.rule, reason=scrub(why.text, self._secrets(job))))

    def take(self, job: Job) -> Outcome:
        """One job: refused, or started and waited for, with its records on the ledger."""
        try:
            row, issue_ledger = brief.read(self.board, job.issue, self.policy, self.register, ledger=self.ledger)
        except Exception as err:  # noqa: BLE001 - a board that cannot be read starts nothing
            row, issue_ledger = None, None
            why = Refusal("unread", f"{RULE}.unread", scrub(f"The board could not be read for {job.issue} "
                                                            f"({type(err).__name__}: {err}), so no agent started. "
                                                            "Queue the job again.", self._secrets(job)))
        else:
            try:
                held = self.held(job)
            except key_files.Open as err:
                held, why = {}, Refusal("missing", f"{RULE}.missing", f"Zone {job.zone}'s key file {err.path} can be "
                                        "read by other users on this machine, so the runner reads none of it. Run "
                                        f"chmod 600 {err.path}, then queue the job again.")
            else:
                why = bounds(job, row, issue_ledger, self.policy, held.keys(), self.model_keys, self.zones,
                             zoned=any(ZONE_WORD in w for w in self.command))
        if why is not None:
            self.refuse(job, why, row.impact if row is not None else None)
            return Outcome(job.id, job.issue, "refused", why)
        text = brief.brief_text(job.issue, None, row, self.policy, issue_ledger)
        box = Outbox(self.outbox) if self.outbox is not None and not self.pushes(job) else None
        agent = Actor(job.agent, job.agent, "agent")
        began = self.clock()
        engine.apply(self._event("run.started", job, agent, began), self.policy, self.ledger)
        error = None
        try:
            start = self.run or launch
            env = environment(job, self.model_keys, self.env, text, held)
            if box is not None:
                env["MANDATELY_LAND"] = str(box.hand_off(job.id))
            code = int(start(expand(self.command, job, env), env, self.timeout))
        except Exception as err:  # noqa: BLE001 - an agent that cannot start is a failed run, never a stopped runner
            code, error = 127, scrub(f"{type(err).__name__}: {err}", self._secrets(job))
        ended = self.clock()
        outcome = "ok" if code == 0 else "timed_out" if code == 124 else "failed"
        data = {"outcome": outcome, "minutes": round((ended - began).total_seconds() / 60, 2)}
        if error:
            data["error"] = error
        if box is not None and outcome == "ok":
            sha, why = box.take(job.issue, job.id)
            data.update({"head": sha, "repo": job.lands_in()} if sha else {"bundle": why} if why else {})
        engine.apply(self._event("run.finished", job, agent, ended, **data), self.policy, self.ledger)
        return Outcome(job.id, job.issue, outcome, exit=code)

    def pushes(self, job: Job) -> bool:
        """May `job`'s agent push itself: its zone says `push: true`? A job with no zone may not."""
        zone = next((z for z in self.zones if z.name == job.zone), None) if job.zone else None
        return zone is not None and zone.push

    def land(self) -> lander.Result:
        """Land each commit the Reviewer passed that a run of this runner handed in (core.lander); nothing without an
        outbox and a git connection."""
        if self.outbox is None or self.forge is None:
            return lander.Result()
        return lander.run(self.forge, str(Outbox(self.outbox).repo), self.name, self.policy, self.ledger,
                          self.clock())

    def drain(self) -> list[Outcome]:
        """Every job that waits, one at a time."""
        out = []
        while (job := self.jobs.pull()) is not None:
            out.append(self.take(job))
        return out

    def serve(self, every: float = 30, sleep: Callable[[float], None] = time.sleep,
              said: Callable[[Outcome], None] | None = None) -> None:
        """Pull and run jobs until stopped (KeyboardInterrupt), looking again every `every` seconds when none waits."""
        while True:
            for o in self.drain():
                if said:
                    said(o)
            self.land()
            sleep(every)
