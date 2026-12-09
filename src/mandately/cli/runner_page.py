# SPDX-License-Identifier: BUSL-1.1
"""Agents > Runner on the stack's page (STK-3728; UI31 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppRunner): where the agents run and what each place may
hold, read from the rules and from the ledger the runner and the watch write, never counted here. Its name keeps clear
of `mand runner` (cli/runner.py), which this module never imports.

`data(...)` reads, over the snapshot (core.reads), the isolation, the seats, the boxes and where each rules file's values
come from as core.runner_reads decides them:

- isolation: the last isolation check, from the mark `mand runner check` keeps (core.health `ISOLATION`): `clean`,
  `found` (its count, and each kind it found in each zone, by count: the mark holds no container's or credential's
  name), `late` (older than core.health `ISOLATION_AFTER`), `never` or `unreadable`; with the schedule.yml job that
  runs it;
- zones: each zone of zones.yml: its match (a docker label or a name pattern), its keys by name (never a value), where
  it may write, whether it may push, and how many containers the last check found in it;
- jobs: the jobs the runner took in the last JOB_DAYS days (runner/jobs.py: a `run` row whose first transition is the
  runner's own event, `runner:<job>:...`), newest first: job, issue, agent, zone, state, and a refusal's why with its
  rule, each as `mand runner start` says it (cli/runner.py `job_line`);
- queue: the jobs that wait for the runner (runner/jobs.py `LedgerJobs`, the marks `mand runner queue` keeps), oldest
  first, and why `mand runner start` and `mand runner queue` stay in a terminal (`terminal`, cli/admin.py
  VERB_SCREENS): they run on the runner's machine with its keys, so the page starts and queues nothing;
- seats: each seat routing.yml names (core.seats): free, at its usage limit until its reset, or lent; the lend rows
  that name it; its runs this month and the runs its limit stopped that wait; its price this month (prices.yml
  `subscriptions`);
- boxes: each test box wanted (core.minter `PLANNED`: a change's check waits for one), up (its name, its hours of its
  cap, over `until` once past it) and deleted in the last JOB_DAYS days (with the why its row's last transition
  says), and each person's own box (people.yml `boxes`, core.personal): its state, until when, and its issue, where
  `down` stops it.

Every row names the rule that decides it, with its file (`rule`, UI31), and each value read from a rules file says
which file it came from (`origins`: your rules, or the default pack's file). `said_on` reads a `down` the person gave on
the page on top of the stored screen, so a box shows it given at once (core.words `waiting`).

Its calls (cli/page.py): `/api/runner` is Agents > Runner (STK-3728): the last isolation check, each zone of zones.yml
with what it may hold, the jobs the runner took and the queue, the seats and the test boxes; a person's own box's Stop
says `down` on its issue through `/api/word`, and a person's own `down` shows on the stored screen through `said_on`.
The isolation check's Run it now (STK-4501) is the schedule job's Run now (`POST /api/jobs/<name>/run`, core.queue
`ask`, STK-4491) on the job of schedule.yml that runs `mand runner check`; a Run now that waits for the scheduler's next
beat is read in the request, on top of the stored screen (`asked`), so it shows asked at once.

For a change here: it is held on `make_runner` (tests/test_reads.py), which keeps each of the canvas's three AppRunner
scenarios through each part's own code: the isolation check over a Docker in memory, kept as `mand runner check` keeps
it (cli/runner.py `mark_of`: counts only, each zone's containers and findings by kind, never a name it read), the
runner's jobs (runner/jobs.py `Runner`; a run is the runner's when its first transition's event starts `runner:`, so the
board's own runs stay off the screen), a seat's limit (core.seats `record`) and a person's own box (core.personal over
tests/fake_cloud.py: a box takes no word said before the pass that first lists it); the `runner_srv` fixture
(tests/screens/test_runner.py) serves it. Its Stop is `down` on the box's issue: core.words `check` takes `up` and
`down` there from the box's person, the owner and whoever holds `box`, as core.personal `track` takes them on the pass.
The count beside it in the menu is zones.yml's zones (`menu_counts`).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from http import HTTPStatus
from pathlib import Path

from mandately.cli import page
from mandately.core import personal, runner_reads
from mandately.core import words as core_words
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import DEFAULT_PACK, PolicyError, PolicySet
from mandately.runner import zones as runner_zones

JOB_DAYS = 14                   # the jobs the runner took: the last two weeks, as Agents reads runs
JOB_LIMIT = 30                  # at most this many, newest first
STOP = "down"                   # the word that stops a person's own box (core.personal `word`)
REFUSED_ZONE = "runner.zone"    # a job refused for its zone: zones.yml decides it
TERMINAL = ("runner start", "runner queue")     # the verbs of `mand runner` that stay in a terminal, with why


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}



def data(policy: PolicySet, ledger: Ledger, folder: str | Path, conns: dict, now: datetime) -> dict:
    """Everything Agents > Runner shows (above), from the snapshot `ledger`; `folder` the rules as merged on main and
    `conns` its connections.yml."""
    folder = Path(folder)
    iso = runner_reads.isolation(ledger, folder, now)
    try:
        named, zones_error = zones(folder, iso.get("seen") or {}), None
    except PolicyError as e:
        named, zones_error = [], str(e)
    return {"read": True, "isolation": iso, "zones": named, "zones_error": zones_error,
            "jobs": jobs(ledger, now), "queue": queue(ledger), "terminal": terminal(),
            "seats": runner_reads.seats(policy, ledger, now), "boxes": runner_reads.boxes(policy, ledger, conns, now),
            "zones_text": (folder / runner_zones.FILE).read_text() if (folder / runner_zones.FILE).is_file() else None,
            "origins": {f: runner_reads.origin(folder, f) for f in (runner_zones.FILE, "routing.yml", "prices.yml",
                                                                     "schedule.yml", "people.yml")},
            "rules": {"isolation": rule("core/health.py", "isolation"), "zones": rule(runner_zones.FILE, "zones"),
                      "jobs": rule("runner/jobs.py", "bounds"), "queue": rule("runner/jobs.py", "LedgerJobs"),
                      "run_now": rule("core/queue.py", "ask"), "seats": rule("routing.yml", "seats"),
                      "lend": rule("routing.yml", "lend"), "boxes": rule("connections.yml", "cloud.max_hours"),
                      "own": rule("people.yml", personal.KEY), "stop": rule("core/personal.py", personal.DOWN),
                      "right": rule("people.yml", f"roles.{personal.RIGHT}")}}




def zones(folder: Path, seen: dict) -> list[dict]:
    """Each zone of zones.yml as the runner reads it (runner/zones.py `load`), with how many containers the last check
    found in it (None where the check kept no count for it). Raises PolicyError for a file with a mistake."""
    out = []
    for z in runner_zones.load(folder):
        counted = (seen.get(z.name) or {}).get("containers") if isinstance(seen.get(z.name), dict) else None
        out.append({"name": z.name, "match": {"label": z.label} if z.label else {"name": z.pattern},
                    "keys": list(z.keys), "writes": list(z.writes), "push": z.push, "containers": counted,
                    "rule": rule(runner_zones.FILE, f"zones.{z.name}")})
    return out


def _took(row: Row, ledger: Ledger) -> bool:
    """Is a run row the runner's own? Its first record is the runner's start or refusal of its job (runner/jobs.py
    `Runner._event`), its event id as the runner made it."""
    from mandately.runner import jobs           # read at call time: the runner reads the core
    first = next(iter(ledger.transitions(row.id)), None)
    job = str(row.data.get("job_id") or "")
    return first is not None and first.event in (jobs.event_id(job, "run.started"), jobs.event_id(job, "run.refused"))


def jobs(ledger: Ledger, now: datetime) -> list[dict]:
    """The jobs the runner took in the last JOB_DAYS days, newest first, at most JOB_LIMIT: each with its issue, agent,
    zone and state (`running` until it ends, then `ok`, `failed`, `timed_out` or `refused`), and for a refusal its
    reason, its words and the rule behind it."""
    since = now - timedelta(days=JOB_DAYS)
    out = []
    for r in ledger.rows(kind="run", since=since):
        if r.opened < since or r.data.get("runner") is None or not _took(r, ledger):
            continue
        d = r.data
        state = "running" if r.closed is None else ("refused" if r.state == "refused" else d.get("outcome")
                                                     or r.outcome or r.state)
        why, cited = None, None
        if state == "refused":
            t = next((t for t in ledger.transitions(r.id) if t.verdict == "refuse"), None)
            why, cited = (t.reason, t.rule) if t is not None else (None, None)
        zone = d.get("zone")
        out.append({"id": r.id, "job": d.get("job_id"), "issue": d.get("request"), "agent": d.get("agent"),
                    "zone": zone, "runner": d.get("runner"), "state": state, "reason": d.get("refused"),
                    "why": why, "at": r.opened.isoformat(), "minutes": d.get("minutes"),
                    "rule": rule(runner_zones.FILE, f"zones.{zone}.keys") if cited == REFUSED_ZONE and zone
                    else rule("runner/jobs.py", cited or "bounds")})
    out.sort(key=lambda j: (j["at"], j["id"]), reverse=True)
    return out[:JOB_LIMIT]


def queue(ledger: Ledger) -> list[dict]:
    """The jobs that wait for the runner, oldest first, as `mand runner queue` keeps them (runner/jobs.py `LedgerJobs`:
    the mark `runner-job:<queued at>:<id>`): each with its issue, agent, zone, scope and keys by name, and when it was
    queued. A mark that is no job is left out, as the runner drops it."""
    from mandately.runner import jobs as runner_jobs     # read at call time: the runner reads the core
    out = []
    for name, value in sorted(ledger.marks(runner_jobs.MARK).items()):
        try:
            job = runner_jobs.Job.read(value)
            at = datetime.fromisoformat(name.removeprefix(runner_jobs.MARK).rsplit(":", 1)[0])
        except (ValueError, TypeError):
            continue
        out.append({"job": job.id, "issue": job.issue, "agent": job.agent, "zone": job.zone, "scope": list(job.scope),
                    "keys": list(job.keys), "at": at.isoformat(),
                    "rule": rule(runner_zones.FILE, f"zones.{job.zone}") if job.zone else rule("runner/jobs.py", "Job")})
    return out


def terminal() -> list[dict]:
    """Why `mand runner start` and `mand runner queue` have no control here: their reasons on the map the page keeps
    (cli/admin.py VERB_SCREENS, guard 5.7), as the app's docs page's "What stays in the terminal" says them."""
    from mandately.cli import admin as admin_cli     # read at call time: cli/admin.py imports every screen's module
    return [{"verb": f"mand {v}", "why": admin_cli.VERB_SCREENS[v].removeprefix(admin_cli.TERMINAL_ONLY).strip(),
             "rule": rule("cli/admin.py", "VERB_SCREENS")} for v in TERMINAL]





def renamed(found: dict, names: dict[str, str]) -> dict:
    """Runner as stored, with each person's own box named by the name Multica gave its person at a sign-in."""
    boxes_ = found.get("boxes") or {}
    if not boxes_.get("own"):
        return found
    own = [{**b, "person_name": names.get(b["person"]) or b["person"],
            "may_names": [names.get(p) or p for p in b.get("may") or []]} for b in boxes_["own"]]
    return {**found, "boxes": {**boxes_, "own": own}}


def said_on(found: dict, policy: PolicySet, ledger: Ledger, person: str) -> dict:
    """Runner as stored (`data`), with each `down` the person said on a box's issue that waits for the next pass
    (`said_at`), so the box shows it given, never as a button to give again (core.words `waiting`); and whether each
    own box is the person's (`mine`), whose own box they may stop without the `box` right."""
    boxes_ = found.get("boxes") or {}
    if not boxes_.get("own"):
        return found
    given = {s.ref: s.at.isoformat() for _, s in core_words.waiting(ledger) if policy.person(s.actor) == person
             and personal.word(s.text) == (personal.DOWN, None)}
    own = [{**b, "mine": b["person"] == person, **({"said_at": given[b["issue"]]} if b["issue"] in given else {})}
           for b in boxes_["own"]]
    return {**found, "boxes": {**boxes_, "own": own}}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Agents > Runner as the page keeps it (core.reads), with the rules' version alone."""
    return "runner", lambda snap, now: data(policy, snap, pg.folder, pg.connections(), now)


def api_runner(call) -> dict:
    """GET /api/runner: Agents > Runner, the last isolation check, each zone with what it may hold, the jobs the runner
    took, the seats and the test boxes (`data`), with the signed-in person's own `down` on a box's issue that waits for
    the next pass read on top (`said_on`)."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Runner reads your ledger, on your stack's page, where you sign in with Multica. Here, mand "
                           "admin shows your rules only.", HTTPStatus.NOT_FOUND)
    policy = pg.team.rules()
    person = call.who(policy)
    mine = kept(pg, policy)
    with pg.opened() as led:
        out, at = call.screen(led, mine, policy.version, said=lambda v, led_, _: said_on(v, policy, led_, person))
        job = (out.get("isolation") or {}).get("job")
        if job is not None:             # a Run now that waits for the scheduler's next beat, read now (core.queue)
            out = {**out, "isolation": {**out["isolation"], "job": {**job, "asked": runner_reads.asked(led, job)}}}
    return {**renamed(out, pg.names(policy)), "as_of": at, "reading": pg.keeper.reading(mine[0])}


def menu_counts(folder: Path) -> dict[str, int]:
    """The count beside Runner in the menu from the rules alone: the zones of zones.yml, the folder's or the default
    pack's, read as core.policy reads a rules file (cli/admin.py `counts`); one that does not read counts none."""
    from mandately.core import policy as core_policy
    mine = folder / "zones.yml"
    text = mine.read_text() if mine.is_file() else (DEFAULT_PACK / "zones.yml").read_text() \
        if (DEFAULT_PACK / "zones.yml").is_file() else ""
    try:
        doc = core_policy.document("zones.yml", text)
    except PolicyError:
        doc = {}
    return {"area:runner": len(doc["zones"]) if isinstance(doc.get("zones"), dict) else 0}


SCREEN = page.Screen("runner", paths={"area:runner": "/agents/runner"},
                     views=("area:runner",), get={"/api/runner": api_runner}, counts=menu_counts,
                     kept=(page.Kept(kept, "/api/runner"),), verbs={"runner check": "area:runner"})
