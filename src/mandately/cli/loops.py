# SPDX-License-Identifier: BUSL-1.1
"""Flows > Loops on the stack's page (STK-3726; UI22 and UI32 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppLoops): every automation the rules run, as one list. A
loop decides by its rule row, never by a model; an agent does the work it hands out. Each loop's rule is changed in
place, one setting at a time (STK-4070, below), and each change opens as a pull request; nothing here writes.

`data(...)` reads, over the snapshot (core.reads), what the rules say and the watch keeps, never a count of its own:

- loops: two kinds, each with its rule (`rule`: the file and the key it is read from) and where that comes from
  (`from`: the team's own file, or the default pack's when the team's has none of it), and its words (`words`, STK-3867):
  its name as a person reads it (`title`: the row's or job's `title`, else its own name, read from its key) and one line
  on what it does (`does`: its `does`, else None and the screen says its action or command), each with its rule:
  - `event`: each of lifecycle.yml's rule rows core.reactions executes (core.policy `Reaction`: `reactions.<name>`,
    `request.changes`, `build.changes`, `run.wakes.<name>`, `hosts.ask` and each state's `limits`), with what starts it
    (`on`, `kinds`, `states`, `work`, `after_min`, `within_h`, `max`, and the holds `unless` names) and what it does
    (`move`, `wake`, `ask`, `assign`, `stop`, `restore`, `adopt`); whether the write gate lets its board write through
    now (core.writing `outside`, as Overview's bar reads it: the watch week records only); and its runs: the records
    core.reactions kept for it, under its fact's rule (`reactions.RULES`), newest first, each `done`, or `skipped` when
    it read the fact and acted on nothing (a fact from before the row first ran, nobody to wake, its breaker);
  - `schedule`: each job of schedule.yml (core.schedule), with its cadence (`every`, `at`, `day`), what it runs (`run`,
    or the job whose pass does it, `with`), the issue that builds a job not runnable yet (`later`), why it is a
    must-have (`must`); its last run as the scheduler keeps it (core.queue `runs`: due, start, end, exit code, the
    last lines it printed, how many runs in a row were not done, who asked when it was a Run now, and who asked when a
    Stop this run ended it: `stopped`, a run that is never a failed one), or for a step
    of the watch's pass with a cadence of its own its last due time (core.passes `step:<name>`); its next due time
    (core.schedule `last_due`); what runs it (`runs_on`: Mandately's stack for its own services' jobs, core.schedule
    STACK_VERBS; the watch's pass for a `with` job; else Hatchet where the stack links one, else the queue, `mand
    schedule`); a Run now that waits for the scheduler's next beat (`asked`, core.queue `ASKED`); a Stop this run that
    waits for the scheduler holding the job's run (`stopping`, core.queue `STOP_RUN`: who, when); and on the watch's own
    job its last pass (`pass`, core.passes `pass:last`: what it read, recorded, refused and redacted, and the chain's
    check, STK-4492). Each job, its last run, its next and what runs it are what `mand schedule --list` prints (STK-4499,
    held equal by tests/screens/test_loops.py);
  - `off`: a loop of the default pack the team's file leaves out, so it does not run.
- versions: each loop's commits from git, newest first, through `versions(file)` (cli/admin.py `versions` and `at`, the
  page's own history of the rules merged on main), each with what changed in its row: added, or the keys that changed.
  A loop of the default pack has none: it changes with Mandately.
- counts: the loops that run, all, on an event and on a schedule; `off`, the default pack's the team leaves out;
  and `failed`, the loops whose last run failed.
- edit: what each loop changes in place (`edit` on each loop: its file, its row's key, the fields it draws, its locks
  with why, and an `off` loop's row in the default pack, which Turn it on puts back), and what every loop shares
  (`shared`): lifecycle.yml's `writes` rows as one rule table, the kit's (STK-4156: its facts in words, its verdicts
  from the schema, each must-have with why), schedule.yml's `limits`, and the states of a budget (`spend`) and of a
  key (`rotation`), each with where its value comes from.

What it changes (STK-4070, outcome 2's item 8; UI22): schedule.yml's jobs and `limits`, and lifecycle.yml's
`reactions` and `writes` rows and its `spend` and `rotation` states, each value one setting in place (shell.js
`setting`, STK-4063) whose change opens as a pull request. Edit the rule draws the loop's fields in its panel; Turn it
off is the change that removes its row or job (cli/admin.py `/api/setting` with its `ops`), Turn it on puts a
default-pack loop the team's file leaves out back. `FIELDS` names each key it draws, a row's part as `[]`, and
`FILES_ONLY` each key of those blocks it draws as no field, with why. A must-have is locked, with why, and the page's
check refuses a change that breaks one (`KEEPS`, cli/page.py `Screen.keeps`): a must-have job removed (cli/admin.py
`schedule_problem`) or what it runs changed, a `writes` row that keeps a person's lever or the watch week changed,
removed or with a row above it, a reaction's hold on a person's word dropped; a cadence the schedule cannot read is the
schedule's own check. lifecycle.yml's blocks are read whole from the default pack where the team's file has none, so a
change to one writes the pack's whole block with it (cli/admin.py `whole`). The schedule before Loops (studio.js
`flow:schedule`: a job's cadence, time and command, a job removed or added, the budget and key states' holders and
waits) has no address since mandately d65db2f9 (STK-4288, after outcome 2's parity read, STK-4077): each change it made
is a setting or a change here (tests/screens/test_loops.py `TODAY`), and Settings > Files is each file's page.

The ledger keeps what an event loop did, never a write the board refused: that is said in the watch's pass and tried
again on the next (core.reactions `Result.failed`). A job keeps its last run only (core.queue `fire`). `ledger` None is
mand admin on a laptop: the rules only, `read` False. Every row names the rule that decides it, with its file (UI31).

Its calls (cli/page.py): `/api/loops` is Flows > Loops (STK-3726): every automation the rules run, each reactions row of
lifecycle.yml and each job of schedule.yml, with what starts it, what it does, its rule, its runs from the ledger, its
next run and its versions from git; read-only, with mand admin on a laptop reading the rules alone. A job's Run it now
is the stack's word `POST /api/jobs/<name>/run` (cli/admin.py, core.queue `ask`, STK-4491): `rules.run_now` and
`run_right` name the rule and the right it needs, the page draws it as a word (`Word`), and the stack refuses in words a
job no scheduler can take now. Stop this run is its twin (STK-4762, STK-4763), on a job whose last run is `unfinished`
or whose Stop waits (`stopping`): the stack's word `POST /api/jobs/<name>/stop` (core.queue `stop_run`), with
`rules.stop_run` and the same `run_right`; the scheduler holding the run ends it on its next beat, or the stack closes a
run left half-done as stopped at once, and the run is then the job's last, `stopped` with who asked. It ends that one
run, never the board's `stop` lever. What a job reads from marks alone (`jobs_now`) is read again on top of the stored screen
(`said`), so a Run now, and the run the scheduler then makes, show at once.

For a change here: each loop is named by its rule's `title` and `does` line with their keys (STK-3867: both optional,
empty when a file gives none, and the screen then says the loop's name and its action or command), its runs
core.reactions' records, said in words (who it woke by name or role, never an email address, the time left to the
record's own `at`; a line that woke someone opens with `Woke `, which core.timeouts and core.reactions `entry_woke` read,
so keep it). It is stored per control issue and the page's copies of schedule.yml and connections.yml (`kept_with`: the
rules' version holds neither). It is held on `make_loops` (tests/test_reads.py), which drives the
default pack's `after` row through the watch (one record skipped, two done) and two jobs through core.queue `fire` (one
done, one failed with its tail), served by the `loops_srv` fixture (tests/screens/test_loops.py). A reaction's record
names its fact's rule (core.reactions `RULES`), not its row: the read places it by the row's name in the event, else by
the record's kind; a write the board refused is never on the ledger, so an event loop has no failed mark. Each loop's
versions are the commits that changed its own key in the file, read once per head of the rules (`kept`, the page's
`versions`). The schedule before Loops (studio.js `flow:schedule`) went with today's page at d65db2f9 (STK-4288).
A setting the screen draws reads /api/where once and is kept across reads (loops.js `lpSet`): the read each second
redraws the panel, and a field drawn again would lose what a person typed.
"""
from __future__ import annotations

import functools
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import yaml

from mandately.cli import page
from mandately.core import control, passes, queue, reactions, reads, selection, writing
from mandately.core import policy as core_policy
from mandately.core import schedule as core_schedule
from mandately.core.ledger import Ledger, Transition
from mandately.core.policy import LIMITS, PolicySet, Reaction
from mandately.core.yamlio import yaml_load

TEAM, PACK = page.TEAM, page.PACK
LIFECYCLE, SCHEDULE = "lifecycle.yml", core_schedule.FILE
RUNS = 8                        # the runs a loop's panel lists, newest first
VERSIONS = 8                    # the commits of a loop's file read for what changed in its row
DOES = ("move", "wake", "ask", "assign", "stop", "restore", "adopt")
# A record of a fact a row read and acted on nothing: one from before the row first ran (each fact's `before` words in
# core.reactions FACTS), a wake that reached nobody (`_did`), the breaker's trip (TRIPPED). Read for display only.
SKIPPED = ("before this rule first ran", "nobody is woken", "so it wakes nobody")


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def data(policy: PolicySet, ledger: Ledger | None, folder: Path, now: datetime, *, conns: dict | None = None,
         control_issue: str | None = None, hatchet: str = "",
         versions: Callable[[str], list[dict]] | None = None, at: Callable[[str, str], str | None] | None = None) -> dict:
    """Everything Flows > Loops shows (above). `folder` holds the rules as merged (schedule.yml when the team keeps
    one), `conns` its connections.yml, `hatchet` the stack's Hatchet address, `versions(file)` the commits that changed
    a rules file and `at(sha, file)` its text there; `ledger` None reads the rules alone."""
    jobs, problem = _jobs(folder)
    team_jobs, origin = (folder / SCHEDULE).is_file(), _from_reactions(policy)
    loops = [event(r, policy, origin) for r in policy.reactions]
    loops += [job(j, team_jobs) for j in jobs]
    loops += off(policy, jobs, team_jobs)
    mine = [lp for lp in loops if lp["from"] == TEAM]
    history = {f: _history(f, [lp["rule"]["key"] for lp in mine if lp["rule"]["file"] == f], versions, at)
               for f in {lp["rule"]["file"] for lp in mine}} if versions is not None else {}
    for lp in loops:
        lp["versions"] = history.get(lp["rule"]["file"], {}).get(lp["rule"]["key"], [])
        lp["edit"] = edit(lp, folder)
    out = {"read": ledger is not None, "loops": loops, "problem": problem, "control": control_issue, "window": VERSIONS,
           "shared": shared(folder), "version": _version(policy, folder),
           "rules": {"reactions": rule(LIFECYCLE, "reactions"), "schedule": rule(SCHEDULE, "jobs"),
                     "writes": rule(LIFECYCLE, "writes"), "runs": rule("core/reactions.py", "RULES"),
                     "jobs": rule("core/queue.py", queue.MARK.rstrip(":")), "run_now": rule("core/queue.py", "ask"),
                     "stop_run": rule("core/queue.py", "stop_run")},
           "run_right": control.RIGHT}
    if ledger is not None:
        _read(out, policy, ledger, now, conns or {}, control_issue, hatchet)
    on = [lp for lp in loops if not lp.get("off")]
    out["counts"] = {"all": len(on), "event": sum(lp["kind"] == "event" for lp in on),
                     "schedule": sum(lp["kind"] == "schedule" for lp in on), "off": len(loops) - len(on),
                     "failed": sum(bool(lp.get("failed")) for lp in on)}
    return out


def _version(policy: PolicySet, folder: Path) -> str:
    """The rules a read was made over, lifecycle.yml's and schedule.yml's: the page draws its settings again for another
    (loops.js `lpSet`), so a field never sends a file's hash from before a merge."""
    return hashlib.sha256(f"{policy.version}{chr(0)}{page.text_of(folder, SCHEDULE) or ''}".encode()).hexdigest()[:16]


def _jobs(folder: Path) -> tuple[list, str | None]:
    try:
        return core_schedule.load(folder), None
    except core_policy.PolicyError as e:
        return [], f"{SCHEDULE} has a mistake: {e}"


@functools.lru_cache(maxsize=1)
def _pack() -> tuple[tuple[Reaction, ...], tuple]:
    """The default pack's event loops and jobs, as Mandately ships them: what a team's own file may leave out."""
    return core_policy.load(core_policy.DEFAULT_PACK).reactions, tuple(core_schedule.load(core_policy.DEFAULT_PACK))


def _from_reactions(policy: PolicySet) -> str:
    """Where lifecycle.yml's rows come from: the team's file when it has the block, else the default pack's
    (core.policy reads `reactions` from the default pack when the team's lifecycle.yml has none)."""
    raw = policy.source.get(LIFECYCLE)
    if raw is None:
        return PACK
    doc = yaml_load(raw) or {}         # display only: the file was held to its schema when the rules loaded
    return TEAM if isinstance(doc, dict) and "reactions" in doc else PACK


def words(file: str, key: str, name: str, title: str, does: str) -> dict:
    """A loop's words as a person reads them, each with its rule (STK-3867): its `title`, else its own name, read from
    its key; its `does` line, else None."""
    return {"title": {"text": title or name, "rule": rule(file, f"{key}.title" if title else key)},
            "does": {"text": does, "rule": rule(file, f"{key}.does")} if does else None}


def event(r: Reaction, policy: PolicySet, reacts: str) -> dict:
    """One of lifecycle.yml's rule rows as a loop: what starts it and what it does, with its rule. `reacts` is where
    the file's `reactions` block comes from (`_from_reactions`); its other rows are the file's own."""
    origin = reacts if r.key.startswith("reactions.") else TEAM if LIFECYCLE in policy.source else PACK
    return {"id": f"event:{r.key}", "kind": "event", "name": r.name, "rule": rule(LIFECYCLE, r.key), "from": origin,
            "words": words(LIFECYCLE, r.key, r.name, r.title, r.does),
            "on": r.on, "kinds": list(r.kinds), "states": list(r.states), "work": list(r.work),
            "after_min": r.after_min, "within_h": r.within_h, "max": r.max, "unless": list(r.unless),
            "does": {k: getattr(r, k) for k in DOES if getattr(r, k)}, "limit": r.limit,
            "acts_as": {"name": reactions.BOT.name, "kind": "agent", "rule": rule("core/reactions.py", "BOT")}}


def job(j, team: bool) -> dict:
    """One job of schedule.yml as a loop: its cadence, what it runs, and why it is a must-have."""
    return {"id": f"schedule:{j.name}", "kind": "schedule", "name": j.name, "rule": rule(SCHEDULE, f"jobs.{j.name}"),
            "from": TEAM if team else PACK, "words": words(SCHEDULE, f"jobs.{j.name}", j.name, j.title, j.does), "every": j.every, "at": j.at, "day": j.day, "run": j.run, "with": j.with_,
            "paced": j.paced, "later": j.later, "must": j.must, "outside": j.outside,
            "acts_as": {"name": reactions.BOT.name, "kind": "agent", "rule": rule(SCHEDULE, f"jobs.{j.name}.run")}}


def off(policy: PolicySet, jobs, team_jobs: bool) -> list[dict]:
    """The default pack's loops the team's own file leaves out: they do not run, and the file they would be read
    from turns them back on."""
    rows, pack_jobs = _pack()
    have = {r.key for r in policy.reactions}
    out = [{**event(r, policy, TEAM), "off": {"why": "Your lifecycle.yml leaves this row out, so it does not run.",
                                               "rule": rule(LIFECYCLE, r.key)}}
           for r in rows if r.key not in have and LIFECYCLE in policy.source]
    if team_jobs:
        named = {j.name for j in jobs}
        out += [{**job(j, True), "off": {"why": "Your schedule.yml leaves this job out, so it does not run.",
                                         "rule": rule(SCHEDULE, f"jobs.{j.name}")}}
                for j in pack_jobs if j.name not in named]
    return out


# --- what the watch keeps of each loop ------------------------------------------------------------------------------
def _read(out: dict, policy: PolicySet, ledger: Ledger, now: datetime, conns: dict, control_issue: str | None,
          hatchet: str) -> None:
    from mandately.cli import local         # the stack's files: never imported by a module the core reads
    levers = control.levers(control_issue, ledger)
    gate = writing.outside(policy, local.board_writes(conns), levers, ledger, local.board_adopt(conns))
    records = _records(policy, ledger)
    for lp in out["loops"]:
        if lp.get("off"):
            continue
        if lp["kind"] == "event":
            step = reactions.WRITES[_act(lp["does"])]
            verdict, why = gate.verdict(step)
            lp["writes"] = {"step": step, "now": verdict, "why": why, "rule": rule(LIFECYCLE, "writes")}
            lp["runs"] = records.get(lp["rule"]["key"], [])[:RUNS]
        else:
            _job_read(lp, now, hatchet)
    jobs_now(out, policy, ledger)


def _act(does: dict) -> str:
    return next((k for k in DOES if k in does), "wake")


def _key(row_id: str) -> str:
    """The issue or change a record is about: `board:WX-2/runs/b1` is WX-2, `git:wexby/api#12` wexby/api#12."""
    if row_id.startswith("board:"):
        return row_id.removeprefix("board:").split("/runs/")[0]
    return row_id.removeprefix("git:")


def _records(policy: PolicySet, ledger: Ledger) -> dict[str, list[dict]]:
    """Each event loop's records by its key, newest first: the transitions core.reactions kept under its fact's rule
    (`reactions.RULES`), placed at the row whose name the record's data carries (`reactions.REACTION`), else the one row
    on that fact for the record's kind; and each breaker's trip (TRIPPED, its data naming the row). Once per snapshot
    and rules."""
    def make() -> dict[str, list[dict]]:
        by_rule: dict[str, list[Reaction]] = {}
        for r in policy.reactions:
            by_rule.setdefault(reactions.RULES[r.on], []).append(r)
        out: dict[str, list[dict]] = {}
        for t in ledger.transitions():
            if t.rule == reactions.TRIPPED:
                key = str(t.data.get("row") or "")
                found = next((r for r in policy.reactions if r.key == key), None)
                mark = "skipped"
            elif t.rule in by_rule:
                found, mark = _owner(t, by_rule[t.rule], ledger), "skipped" if any(
                    s in t.reason for s in SKIPPED) else "done"
            else:
                continue
            if found is not None:
                out.setdefault(found.key, []).append({"issue": str(t.data.get("issue") or _key(t.row_id)),
                                                      "at": t.at.isoformat(), "mark": mark, "said": t.reason,
                                                      "by": reactions.BOT.name})     # a train's act: its issue
        for runs in out.values():
            runs.reverse()
        return out
    return reads.kept(ledger, "loops.records", policy, make)


def _owner(t: Transition, rows: list[Reaction], ledger: Ledger) -> Reaction | None:
    if len(rows) == 1:
        return rows[0]
    named = [r for r in rows if r.name == t.data.get(reactions.REACTION)]
    if len(named) == 1:
        return named[0]
    row = ledger.get(t.row_id)
    kind = [r for r in named or rows if row is not None and (not r.kinds or row.kind in r.kinds)]
    return (kind or named or rows)[0]


def _job_read(lp: dict, now: datetime, hatchet: str) -> None:
    j = core_schedule.Job(lp["name"], lp["every"], lp["at"], lp["day"], lp["run"], lp["later"], lp["with"],
                          paced=lp["paced"])
    if lp["later"]:
        lp["runs_on"] = {"kind": "later", "rule": rule(SCHEDULE, f"jobs.{j.name}.later")}
        return
    if j.with_:
        lp["runs_on"] = {"kind": "watch", "job": j.with_, "rule": rule(SCHEDULE, f"jobs.{j.name}.with")}
    elif core_schedule.is_mand(j.run) and core_schedule.stack_job(j.run):
        lp["runs_on"] = {"kind": "stack", "rule": rule("core/schedule.py", "STACK_VERBS")}
    elif hatchet:
        lp["runs_on"] = {"kind": "hatchet", "url": hatchet, "rule": rule("adapters/hatchet.py", "Scheduler")}
    else:
        lp["runs_on"] = {"kind": "queue", "rule": rule("core/queue.py", "fire")}
    if not j.with_ or j.paced:
        lp["next"] = core_schedule.next_due(j, now).isoformat()


def runs_watch(run: str) -> bool:
    """Whether a job's command is the watch's pass (`mand watch --once`), whose record core.passes keeps."""
    words = [w for w in run.split()[1:] if not w.startswith("-")]
    return core_schedule.is_mand(run) and words[:1] == ["watch"]


def jobs_now(out: dict, policy: PolicySet, ledger) -> dict:
    """What a job's panel reads from marks alone, so the stored read and a person's own Run now or Stop this run
    (`said`, `api_loops`) show it at once: each job's last run (core.queue `runs`, with who asked when it was a Run now,
    and who asked when a Stop this run ended it), or for a step of the watch's pass with a cadence of its own its last
    due time (core.passes `step:<name>`); the Run now that waits for the scheduler's next beat (core.queue `ASKED`: who,
    when), and the Stop this run that waits for the scheduler holding the job's run (core.queue `STOP_RUN`, `stopping`:
    who, when); and on the watch's own job its last pass (core.passes `pass:last`, as core.reads `readings` serves it:
    what it read, recorded, refused and redacted, and the chain's check). `failed` counted again. Never the chain, never a table whole."""
    done = queue.runs(ledger)
    steps = {k.removeprefix(passes.STEP): v for k, v in ledger.marks(passes.STEP).items()}
    waiting, stopping = {}, {}
    for prefix, into in ((queue.ASKED, waiting), (queue.STOP_RUN, stopping)):
        for name, raw in ledger.marks(prefix).items():
            try:
                into[name.removeprefix(prefix)] = queue.Asked.read(name.removeprefix(prefix), raw)
            except (ValueError, KeyError, TypeError):
                continue                            # a mark no one could act on: the scheduler drops it
    last_pass = None
    for lp in out["loops"]:
        if lp["kind"] != "schedule" or lp.get("off") or lp["later"]:
            continue
        lp.pop("last", None)
        lp["failed"] = False
        _last(lp, done.get(lp["name"]), steps.get(lp["name"]), policy)
        a = waiting.get(lp["name"])
        lp["asked"] = {"by": policy.person(a.by), "name": a.name, "at": a.at.isoformat()} if a else None
        a = stopping.get(lp["name"])
        lp["stopping"] = {"by": policy.person(a.by), "name": a.name, "at": a.at.isoformat()} if a else None
        if lp["run"] and runs_watch(lp["run"]):
            if last_pass is None:
                last_pass = reads.readings(ledger)["pass"] or {}
            lp["pass"] = _pass(last_pass)
    if "counts" in out:
        out["counts"]["failed"] = sum(bool(lp.get("failed")) for lp in out["loops"] if not lp.get("off"))
    return out


def _last(lp: dict, run: queue.Run | None, step: str | None, policy: PolicySet) -> None:
    if run is not None:
        lp["last"] = {"due": run.due.isoformat(), "started": run.started.isoformat(),
                      "finished": run.finished.isoformat() if run.finished else None,
                      "seconds": round((run.finished - run.started).total_seconds()) if run.finished else None,
                      "state": run.state, "exit": run.exit, "said": run.said, "streak": run.streak,
                      "asked": policy.person(run.asked) if run.asked else None,
                      "stopped": policy.person(run.stopped) if run.stopped else None}
        lp["failed"] = run.state in ("failed", "empty")
    elif step:
        lp["last"] = {"due": step, "state": "done", "rule": rule("core/passes.py", f"{passes.STEP}{lp['name']}")}


def _pass(kept: dict) -> dict | None:
    """The watch's last pass as its job's panel says it (core.passes `pass:last`), or None before the first."""
    if not kept.get("at"):
        return None
    chain = kept.get("chain") or None
    return {"at": kept["at"], "seconds": kept.get("seconds"), "read": kept.get("read"),
            "recorded": kept.get("recorded"), "transitions": kept.get("transitions"), "rows": kept.get("rows"),
            "refused": kept.get("refused"), "redactions": kept.get("redactions"),
            "redacted": kept.get("redacted") or [],
            "chain": {k: chain.get(k) for k in ("holds", "checked", "erased", "broke", "why")} if chain else None,
            "rule": rule("core/passes.py", passes.LAST)}


# --- versions from git ----------------------------------------------------------------------------------------------
def _history(file: str, keys: list[str], versions: Callable[[str], list[dict]],
             at: Callable[[str, str], str | None] | None) -> dict[str, list[dict]]:
    """{key: the commits that changed its row, newest first}, over the file's last VERSIONS commits: each with its
    sha, date and subject, and what changed (`added`, `removed`, or the keys of the row that changed). The oldest
    commit of the window is compared with the one before it, so a row is `added` only where the version before it
    lacks the key (or the file starts there). A loop's key is its path in the file (`reactions.after`, `jobs.report`):
    a commit where the row is on neither side is no version of it. A row held under no path (`_pathless`: a state's
    `limits` and `run.wakes`, read into rows by core.policy) takes every commit of the file, `changed` None."""
    listed = versions(file)[:VERSIONS + 1]
    commits = listed[:VERSIONS]
    docs = [_doc(at(c["sha"], file)) if at is not None else None for c in listed]
    out: dict[str, list[dict]] = {}
    for key in keys:
        found = out.setdefault(key, [])
        pathless = _pathless(key) and (not docs or _value(docs[0], key) is _MISSING)
        for i, c in enumerate(commits):
            now = _value(docs[i], key)
            then = _value(docs[i + 1], key) if i + 1 < len(docs) else _MISSING
            if pathless:
                changed = None
            elif docs[i] is None or now is _MISSING and then is _MISSING or now == then:
                continue                        # unread, the row on neither side, or unchanged: no version of it
            elif then is _MISSING:
                changed = ["added"]
            elif now is _MISSING:
                changed = ["removed"]
            else:
                changed = sorted(k for k in {*_keys(now), *_keys(then)} if _get(now, k) != _get(then, k)) or ["changed"]
            found.append({"sha": c["sha"], "short": c["short"], "at": c["at"], "author": c["author"],
                          "subject": c["subject"], "changed": changed})
    return out


def _pathless(key: str) -> bool:
    """A row core.policy reads into a Reaction from no path of its own: a state's `limits` (`<block>.states.<state>.
    limits.<action>.<minutes>`) and `run.wakes.<name>`, a list's row."""
    return LIMITS in key or key.startswith("run.wakes.")


_MISSING = object()


def _doc(text: str | None):
    """A version of a rules file, for its rows' changes only; YAML 1.1 reads a bare `on` as true, so it is `on` here."""
    if text is None:
        return None
    try:
        return _on(yaml_load(text) or {})
    except yaml.YAMLError:
        return None


def _on(node):
    if isinstance(node, dict):
        return {("on" if k is True else str(k)): _on(v) for k, v in node.items()}
    return [_on(v) for v in node] if isinstance(node, list) else node


def _value(doc, key: str):
    node = doc
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return _MISSING
        node = node[part]
    return node


def _keys(v) -> set[str]:
    return set(v) if isinstance(v, dict) else set()


def _get(v, k: str):
    return v.get(k, _MISSING) if isinstance(v, dict) else v



# --- what it changes in place (STK-4070) --------------------------------------------------------------------------------
ROW = "[]"
# Each key a loop's panel draws as a field (shell.js `setting`), in the order it draws them.
JOB_KEYS = ("title", "does", "every", "at", "day", "run", "later", "with", "unless", "empty", "outside")
LIMIT_KEYS = ("silent", "failing", "slow", "watch", "watch_failing")
REACTION_KEYS = ("title", "does", "when", "then", "why", "after_min", "within_h", "max")
STATE_KEYS = {"spend": ("owner", "timeout_h", "repeat_h", "escalate_to", "ask"), "rotation": ("owner",)}
FIELDS = (                                                             # a job's and a reaction's on its loop's own page
    *(page.Field(SCHEDULE, ("jobs", ROW, k), "area:loops", part="item") for k in JOB_KEYS),
    *(page.Field(SCHEDULE, ("limits", k), "area:loops") for k in LIMIT_KEYS),
    *(page.Field(LIFECYCLE, ("reactions", ROW, k), "area:loops", part="item") for k in REACTION_KEYS),
    page.Field(LIFECYCLE, ("writes",), "area:loops"),                # one rule table, as selection.yml's (STK-4156)
    *(page.Field(LIFECYCLE, (b, "states", ROW, k), "area:loops") for b, keys in STATE_KEYS.items() for k in keys),
)
_FIXED = "Mandately names each of its states, and only its last one ends the work, always"
_KEY_STATE = "a key's states take who holds them only: a key's asks come on its due day (keys.yml)"
FILES_ONLY = {
    (SCHEDULE, "jobs.[].must"): "why a must-have job keeps its command: its loop shows it beside the command it locks",
    (LIFECYCLE, "reactions.[].rows"): "a reaction written as two rows of its own (`run_since` first, then the act), in "
                                      "place of its when, then and why",
    (LIFECYCLE, "reactions.[].details"): "the text an `agents_differ` ask shows under Details, for agents",
    (LIFECYCLE, "reactions.[].moves"): "the states a hold's stop moves open sub-issues from, on the row that stops a "
                                       "tree only",
    (LIFECYCLE, "spend.states.[].terminal"): _FIXED, (LIFECYCLE, "rotation.states.[].terminal"): _FIXED,
    (LIFECYCLE, "spend.states.[].category"): "the kind of state reports count it as, which Mandately names for its own",
    (LIFECYCLE, "rotation.states.[].category"): "the kind of state reports count it as, which Mandately names for its own",
    (LIFECYCLE, "spend.states.[].unless"): "the holds a state's time limits wait behind, read with its limits",
    (LIFECYCLE, "spend.states.[].limits"): "a state's time limits, each a row of its own, shown here as a loop",
    **{(LIFECYCLE, f"rotation.states.[].{k}"): _KEY_STATE
       for k in ("timeout_h", "repeat_h", "escalate_to", "ask", "unless", "limits")},
}
# A reaction's holds that wait for a person's word: a row that names one keeps it (`KEEPS`).
PERSON_HOLDS = ("paused", "on_hold", "unreleased")
HOLD_KEPT = "A loop waits while a person's hold, pause or missing release stands."
# A `writes` row that keeps a person's lever or the watch week (its fact, `not` or not, with `skip`), with why: it stays
# as it is, and no row goes above it, as selection.yml's must-have rows (core.selection `LOCKED`).
WRITE_MUST = {("declared", True): "A write the board cannot make, or connections.yml keeps off, is never made.",
              ("watching", False): "The watch week writes nothing.",
              ("adopting", False): "Writes wait for the owner's adopt.",
              ("stopped", False): "A hold or a stop starts no work.",
              ("paused", False): "A pause starts no run again."}
WRITE_STAYS = "It stays as it is, and no row goes above it."
# Each fact a `writes` row may name (core.policy `WRITE_FACTS`, which tests/screens/test_loops.py holds these to), in
# words, as selection.yml's schema says its facts (STK-4067): the rule table draws each with them (STK-4156).
WRITE_WORDS = {"declared": "The board takes this write: its writes are on, and it can make it",
               "watching": "A watch stands on the control issue",
               "adopting": "The writes wait for the owner's adopt",
               "stopped": "The write starts work, and a hold or a stop stands",
               "paused": "The write starts a run again, and a pause stands",
               "step_on": "Your connections.yml turns this step's writes on",
               "every": "Writes are on for all 5 steps"}


def write_must(row: dict) -> str | None:
    """Why a `writes` row is a must-have (`WRITE_MUST`), else None."""
    if not isinstance(row, dict) or str(row.get("then", "")).strip() != "skip":
        return None
    for term in row.get("when") or ():
        fact, negated = selection.term(str(term))[0], str(term).strip().startswith("not ")
        if (fact, negated) in WRITE_MUST:
            return WRITE_MUST[(fact, negated)]
    return None


def locked_terms(row) -> list[str]:
    """The terms of a reaction's `when` that wait for a person's word (`PERSON_HOLDS`)."""
    when = row.get("when") if isinstance(row, dict) else None
    return [str(t) for t in when or () if str(t).strip() in {f"not {h}" for h in PERSON_HOLDS}]


def _block(folder: Path, key: str):
    """lifecycle.yml's `key` as the loader reads it from `folder`: the team's block, else the default pack's."""
    team = page.yaml_of(page.text_of(folder, LIFECYCLE))
    if team is not None and key in team:
        return team[key]
    return (page.yaml_of(page.text_of(core_policy.DEFAULT_PACK, LIFECYCLE)) or {}).get(key)


def edit(lp: dict, folder: Path) -> dict | None:
    """What a loop changes in place: its file, its row's key, the fields its panel draws, what is locked with why, and
    for a loop that is off the default pack's row Turn it on puts back. None where its rule is no row this screen holds
    (a state's `limits`, `run.wakes`, `request.changes`, `hosts.ask`): Edit the rule opens its file in Files."""
    file, key = lp["rule"]["file"], lp["rule"]["key"]
    pack = None
    if lp.get("off"):
        doc = page.yaml_of(page.text_of(core_policy.DEFAULT_PACK, file)) or {}
        pack = page.plain(page.get(doc, key)[0])
    if lp["kind"] == "schedule":
        name = lp["name"]
        how = "with" if lp["with"] and not lp["paced"] else None
        unit = str(lp["every"]).split()[-1].rstrip("s") if lp["every"] else ""
        cadence = ("every", *(("at",) if unit in ("day", "week", "month") else ()),
                   *(("day",) if unit in ("week", "month") else ()))      # `at` and `day` where the cadence takes them
        keys = ["title", "does", *(("with",) if how else cadence),
                *(k for k in ("run", "later") if lp[k]), *(("with",) if lp["paced"] else ()),
                *(("unless",) if lp["run"].split()[1:2] == ["baseline"] else ()),
                *(("empty", "outside") if lp["run"] else ())]
        locks = {k: lp["must"] for k in ("run", "later", "with") if lp["must"] and k in keys}
        return {"file": SCHEDULE, "key": ["jobs", name], "fields": keys, "locked": locks, "pack": pack,
                "off": {"may": not lp["must"], "why": lp["must"] or None}}
    if not key.startswith("reactions."):
        return None
    row = (_block(folder, "reactions") or {}).get(lp["name"]) if not lp.get("off") else pack
    kept = locked_terms(row)
    return {"file": LIFECYCLE, "key": ["reactions", lp["name"]],
            "fields": list(REACTION_KEYS) if not (isinstance(row, dict) and "rows" in row) else ["title", "does"],
            "locked": {"when": HOLD_KEPT} if kept else {}, "kept": kept, "pack": pack,   # each term a Fact (STK-4156)
            "off": {"may": True, "why": None}}


def shared(folder: Path) -> dict:
    """What every loop shares, each a setting in place: lifecycle.yml's `writes` rows, each must-have with why, and the
    kit's rule table that draws them (`table`, a setting's control as cli/admin.py `_rules` gives selection.yml's: its
    `facts` in words, its `verdicts` from the schema with their titles, and its `locks`, each must-have's term as written
    with why, on a row whose verdict is `lock_then`, said once under its why, `lock_says`); schedule.yml's `limits`; and
    the states of a budget (`spend`) and of a key (`rotation`), each with its keys."""
    from mandately.core import schema as core_schema
    writes = _block(folder, "writes") or []
    then = core_schema.at_path(LIFECYCLE, ["writes", "0", "then"]) or {}
    table = {"kind": "rules", "rule": f"{LIFECYCLE} writes", "terms": None, "catch_all": True,
             "facts": [[f, WRITE_WORDS[f]] for f in core_policy.WRITE_FACTS],
             "verdicts": [[v, str(w)] for v, w in zip(then.get("enum") or [],
                                                      (then.get("options") or {}).get("enum_titles") or [])],
             "locks": {f"not {f}" if negated else f: f"{WRITE_STAYS} {why}" for (f, negated), why in WRITE_MUST.items()},
             "lock_then": "skip", "lock_says": True}
    return {"writes": {"rule": rule(LIFECYCLE, "writes"), "table": table,
                       "rows": [{"at": i, "when": [str(t) for t in r.get("when") or ()], "then": r.get("then"),
                                 "why": r.get("why"), "must": write_must(r)}
                                for i, r in enumerate(writes) if isinstance(r, dict)]},
            "limits": {"rule": rule(SCHEDULE, "limits"), "keys": list(LIMIT_KEYS)},
            "states": {b: {"rule": rule(LIFECYCLE, f"{b}.states"), "keys": list(STATE_KEYS[b]),
                           "names": [str(n) for n in ((_block(folder, b) or {}).get("states") or {})]}
                       for b in STATE_KEYS}}


def _keeps_lifecycle(before: Path, after: Path) -> str | None:
    """What a change to lifecycle.yml must keep: each `writes` must-have row as it is, in its order, with no row above
    it, and each reaction's holds on a person's word (`PERSON_HOLDS`) while the row stays."""
    old = [r for r in _block(before, "writes") or [] if isinstance(r, dict)]
    new = [r for r in _block(after, "writes") or [] if isinstance(r, dict)]
    key = lambda r: (tuple(str(t) for t in r.get("when") or ()), str(r.get("then")), str(r.get("why")))  # noqa: E731
    held = [(i, key(r)) for i, r in enumerate(old) if write_must(r)]
    now = [(i, key(r)) for i, r in enumerate(new) if write_must(r)]
    if [k for _, k in held] != [k for _, k in now]:
        gone = next((k for _, k in held if k not in [k for _, k in now]), held[0][1] if held else None)
        return f"lifecycle.yml: writes keeps its must-have rows as they are (one is `{gone[2] if gone else ''}`)"
    for (i, k), (j, _) in zip(held, now):
        if j > i:
            return f"lifecycle.yml: writes: a row may not go above the must-have row `{k[2]}`"
    was, rows = _block(before, "reactions") or {}, _block(after, "reactions") or {}
    for name, row in was.items():
        mine = rows.get(name) if isinstance(rows, dict) else None
        gone = [t for t in locked_terms(row) if isinstance(mine, dict) and t not in (mine.get("when") or [])]
        if gone:
            return f"lifecycle.yml: reactions.{name} keeps `{gone[0]}`. {HOLD_KEPT}"
    return None


def _keeps_schedule(before: Path, after: Path) -> str | None:
    """What a change to schedule.yml must keep beside its must-have jobs (core.schedule `schedule_problem`): what each
    must-have job runs, its `run`, `with` or `later`, as it is."""
    def jobs(folder: Path) -> dict:
        doc = page.yaml_of(page.text_of(folder, SCHEDULE) or page.text_of(core_policy.DEFAULT_PACK, SCHEDULE)) or {}
        return doc.get("jobs") if isinstance(doc.get("jobs"), dict) else {}
    try:
        must = core_schedule.must_haves(before)
    except core_policy.PolicyError:
        return None                                 # the folder's check names the mistake
    was, now = jobs(before), jobs(after)
    for name, why in must.items():
        a, b = was.get(name), now.get(name)
        if isinstance(a, dict) and isinstance(b, dict) and any(a.get(k) != b.get(k) for k in ("run", "with", "later")):
            return f"schedule.yml: {name} is a must-have job, so what it runs stays. {why}"
    return None


KEEPS = {LIFECYCLE: _keeps_lifecycle, SCHEDULE: _keeps_schedule}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Flows > Loops as the page keeps it (core.reads), each loop's versions from the page's own history of the rules,
    read once for each head of them (`page.Page.versions`)."""
    head = pg.head()
    history = pg.kept.setdefault("loops", {})          # (the rules' head, file) -> its versions and their texts

    def file_versions(path: str) -> list[dict]:
        if (head, path) not in history:
            history[(head, path)] = (pg.versions(path), {})
        return history[(head, path)][0]

    def file_at(sha: str, path: str) -> str | None:
        texts = history[(head, path)][1]
        if sha not in texts:
            texts[sha] = pg.text_at(sha, path)
        return texts[sha]

    def compute(snap, now):
        return data(policy, snap, pg.folder, now, conns=pg.connections(),
                    control_issue=pg.control(snap) if snap is not None else None,
                    hatchet=pg.team.links.get("hatchet", "") if pg.team is not None else "",
                    versions=file_versions if pg.admin.git else None, at=file_at)
    return "loops", compute


def kept_with(pg, policy: PolicySet, led) -> str:
    """What Loops is read with: the rules, the control issue, and the schedule and connections the page copied, which
    the rules' version does not hold."""
    texts = [(pg.folder / f).read_text() if (pg.folder / f).is_file() else "" for f in (SCHEDULE, "connections.yml")]
    return f"{page.read_with(policy, pg.control(led))} {hashlib.sha256(chr(0).join(texts).encode()).hexdigest()[:16]}"


def api_loops(call) -> dict:
    """GET /api/loops: Flows > Loops (`data`), every reactions row and schedule job with its rule, runs, next run and
    versions. `mand admin` on a laptop reads the rules alone (`read` False)."""
    pg = call.page
    if pg.team is None:
        return kept(pg, pg.rules_here())[1](None, datetime.now(timezone.utc))
    policy = pg.team.rules()
    with pg.opened() as led:
        out = call.served(led, kept(pg, policy), kept_with(pg, policy, led),
                          said=lambda v, led_, _: jobs_now(v, policy, led_) if v.get("read") else v)
        lasts = [lp["last"] for lp in out["loops"] if any((lp.get("last") or {}).get(k) for k in ("asked", "stopped"))]
        if lasts:                           # who asked a Run now or a Stop this run by name, as the header names them,
            named = pg.known(policy, led)   # never an email
            for last in lasts:
                for k in ("asked", "stopped"):
                    if last.get(k):
                        last[k] = named.get(last[k], last[k])
        return out


def menu_counts(folder: Path) -> dict[str, int]:
    """The count beside Loops in the menu, the loops that run as the screen counts them (`data`, `counts.all`): every
    row core.reactions executes and every job of the schedule in force (none while schedule.yml has a mistake, as the
    screen reads it). From the rules alone, on the stack too (STK-4782): the ledger's read turns no loop off, only the
    rules do (`off`), so the screen's own read is never needed for it."""
    try:
        reactions = core_policy.load(folder).reactions
    except Exception:  # noqa: BLE001 - rules that do not read count none, as a rules file does
        return {"area:loops": 0}
    return {"area:loops": len(reactions) + len(_jobs(folder)[0])}


SCREEN = page.Screen("loops", paths={"area:loops": "/flows/loops", "area:loops:<loop>": "/flows/loops/<loop>"},
                     views=("area:loops",), get={"/api/loops": api_loops}, counts=menu_counts,
                     kept=(page.Kept(kept, "/api/loops", version=kept_with),), fields=FIELDS,
                     files_only=FILES_ONLY, keeps=KEEPS,
                     # `mand schedule --list` is On a schedule (each job, its last run, its next, what runs it), held
                     # equal by tests/screens/test_loops.py; `mand schedule` itself is the scheduler, terminal-only
                     verbs={"schedule --list": "area:loops"})
