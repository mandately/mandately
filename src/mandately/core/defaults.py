# SPDX-License-Identifier: BUSL-1.1
"""The numbers a team's rules need, read from its own ledger (STK-3228, `mand defaults`): each with its evidence, and
proposed once as one rules pull request a person merges, never a placeholder that fires on day one.

The reading covers a window, by default the last WINDOW_DAYS days. Each number gives its evidence: how many it is read
from (n), the median, the 90th percentile (p90, the inclusive method of `statistics.quantiles`), the largest, the
window and the issue keys at the top. With fewer than the number's floor below, the reading says so and proposes
nothing for it.

- appetite: per playbook (playbooks.yml), for `plan` and `build`, the runs each item took in that phase: the runs
  core.metrics `counted_runs` counts, opened in the window, each on the request it belongs to (core.checks
  `request_of`) and in the phase core.phases `run_phase` gives it, as core.appetite counts them. Standing work is left
  out. A run is one row, so a word said for several issues (ledger.FORWARDED) adds no run. Floor: MIN_ITEMS items.
  Proposed: the p90, rounded up, as the phase's `appetite`; never lower than today's when an item passed it (`floor`).
- time limits: per state of a request and a build (lifecycle.yml), the hours each spell in it lasted, over the spells
  that ended in the window, read as core.metrics `flow` reads them (a forwarded word recorded on a row is that row's
  own move). Floor: MIN_SPELLS spells. Proposed: the p90, in whole hours, as the state's `timeout_h`.
- capacity: per role that builds or plans (roles/), how many of its agent's counted runs ran at once: at each run's
  start in the window, its agent's runs that started before it, or with it and before it by id, and had not ended,
  itself included. A run with no recorded end is left out and counted
  in the evidence (`no_end`). Floor: MIN_RUNS runs with an end. Proposed: the p90, rounded up, as the role's
  `capacity`; never lower than today's when a start reached it (`floor`).
- ship cadence: the days between one day with a merge and the next (core.metrics' merged change: a land row's first
  move to a merged state), beside the window's ships (a person's `ship` word, counted once where it was said; trains;
  deploys that succeeded). Floor: MIN_DAYS days with a merge. Proposed: `day` for a median gap of a day at most,
  `week` for a week at most, else `month`, as the `every` of the schedule's `departure` job (core.shipper `depart`).
- standing work: each issue open at the window's end, and not standing already, whose counted runs came in at least
  STANDING_WEEKS of the window's weeks (seven days each, counted back from its end), one of them in the last two, and
  in at least 3 of every 4 weeks since its first. Proposed: a classes.yml `standing` row for it, with its class.

A number whose value today limits what the ledger can show is never proposed below it once the reading reached it
(`floor`): dispatch gives an agent no more items than its role's capacity (core.dispatch), and the appetite's hold stops
a request at the run past its appetite (core.appetite), so the work above them is never recorded. Its evidence says how
often the reading reached it.

A number is proposed only where the rules carry its key already (a phase's `appetite`, a state's `timeout_h`; a
role's `capacity` counts as 1 when it has none): a time limit or an appetite the rules do not have is a person's choice.
A standing row and a missing `departure` job are added.

cli/defaults.py `edits` turns a reading into the files that change, each edited keeping its comments (cli/yamledit).
`propose` opens them as ONE pull request through the git connection, its body each number's evidence, and records it
as a `proposal` row (`policy:defaults/<round>`, its rule RULE). While one is open, nothing more is opened: the next
reading after its pull request merged or closed proposes again. `.mandately/` keeps the owner's go (sensitive.yml), so
a person merges what they agree with.
"""
from __future__ import annotations

import hashlib
import heapq
import math
import statistics
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

import yaml

from mandately.adapters.base import offers
from mandately.core import checks, metrics, phases, plans, proposals, timeouts, zoom
from mandately.core.ledger import Ledger, Row, Transition, base_of
from mandately.core.playbooks import book_of
from mandately.core.policy import PolicySet
from mandately.core.roles import Role
from mandately.core.yamlio import yaml_load

WINDOW_DAYS = 90            # the window when none is given: the last 90 days
MIN_ITEMS = 5               # items with runs in a phase, before an appetite is read
MIN_SPELLS = 5              # spells that ended in a state, before a time limit is read
MIN_RUNS = 10               # runs with an end, before a role's capacity is read
MIN_DAYS = 5                # days with a merge, before a ship cadence is read
STANDING_WEEKS = 4          # weeks with runs, before an issue that never closes reads as standing work
TOP = 5                     # the issue keys shown at the top of each number's evidence
RULE = "defaults"           # a defaults proposal's rule, on its `proposal` row
DIR = ".mandately"
STATES = (("request", "request"), ("build", "build"))   # (row kind, its lifecycle.yml block), in the order they print
TRAIN = "mandately:train/"  # a train's ship row (core.shipper TRAIN)
CADENCES = ((1.0, "day"), (7.0, "week"))                # a median gap of at most this many days: this `every`


@dataclass(frozen=True)
class Number:
    """One number the rules need, read from the ledger, with its evidence."""
    kind: str                   # appetite, time limit, capacity, ship cadence or standing work
    name: str                   # what it is for, as a person reads it: "`change` playbook, build"
    file: str                   # the rules file that holds it, under .mandately/
    key: tuple[str, ...]        # its key in that file
    now: Any                    # what the rules say today; None where they have no such key
    proposed: Any               # what the reading proposes; None when it has too little history, or nothing to propose
    unit: str                   # runs, hours, runs at once, days between merges
    n: int                      # how many it is read from
    floor: int                  # the n below which nothing is proposed
    p50: float | None = None
    p90: float | None = None
    max: float | None = None
    top: tuple[str, ...] = ()   # the issue keys (or days) at the top: the largest first
    note: str = ""              # anything else the evidence holds: runs with no end, ships

    @property
    def thin(self) -> bool:
        return self.n < self.floor

    @property
    def changes(self) -> bool:
        return self.proposed is not None and self.proposed != self.now

    @property
    def path(self) -> str:
        return f"{DIR}/{self.file}"


@dataclass(frozen=True)
class Reading:
    since: datetime
    until: datetime
    numbers: tuple[Number, ...]

    @property
    def changes(self) -> list[Number]:
        return [x for x in self.numbers if x.changes]


def p90(xs: list[float]) -> float:
    """The 90th percentile, by the inclusive method; the one value of a list of one."""
    return xs[0] if len(xs) == 1 else statistics.quantiles(xs, n=10, method="inclusive")[8]


def _stats(xs: list[float]) -> dict:
    if not xs:
        return {"p50": None, "p90": None, "max": None}
    return {"p50": round(statistics.median(xs), 1), "p90": round(p90(xs), 1), "max": round(max(xs), 1)}


def _up(x: float) -> int:
    return max(1, math.ceil(round(x, 6)))


def _top(by: dict[str, float]) -> tuple[str, ...]:
    return tuple(k for k, _ in sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP])


def _in(at: datetime, since: datetime, until: datetime) -> bool:
    return since <= at < until


def floor(proposed: int | None, now: int | None, reached: int, why: str) -> tuple[int | None, str]:
    """A number whose value today (`now`) limits the reading, read `reached` times at that limit: what is proposed,
    never below `now` once reached, and the evidence's words for it (`why`); "" when it never was, or the reading went
    past it."""
    if not reached or now is None or (proposed is not None and proposed > now):
        return proposed, ""
    return (None if proposed is None else now), f"{why}: the ledger cannot show more"


def _join(*notes: str) -> str:
    return "; ".join(n for n in notes if n)


def read(policy: PolicySet, ledger: Ledger, register: list[Role], since: datetime, until: datetime,
         schedule: str | None = None) -> Reading:
    """Every number of the module docstring, over [since, until). `schedule` is the text of the schedule.yml the rules
    run (the team's, else the default pack's), for the `departure` job's cadence today."""
    return Reading(since, until, (*appetites(policy, ledger, register, since, until),
                                  *time_limits(policy, ledger, since, until),
                                  *capacities(policy, ledger, register, since, until),
                                  cadence(policy, ledger, since, until, schedule),
                                  *standing(policy, ledger, since, until)))


# --- appetite ---------------------------------------------------------------------------------------------------------
def appetites(policy: PolicySet, ledger: Ledger, register: list[Role], since: datetime, until: datetime
              ) -> list[Number]:
    """Per playbook, for `plan` and `build`, the runs each item took in that phase in the window."""
    if policy.playbooks is None:
        return []
    planners = {a.lower() for a in plans.planners(register)}
    s = phases.seen(ledger)
    owner: dict[str, Row | None] = {}
    counts: dict[tuple[str, str], dict[str, int]] = {}      # (playbook, phase) -> {request key: runs}
    for r in metrics.counted_runs(ledger):
        key = str(r.data.get("request") or "")
        if not key or not _in(r.opened, since, until):
            continue
        if key not in owner:
            row = ledger.get(f"board:{key}")
            req = checks.request_of(row, policy, ledger, register) if row is not None else None
            owner[key] = None if req is None or checks.standing(req, policy) else req
        req = owner[key]
        if req is None:
            continue
        phase = phases.run_phase(r, s.boards.get(metrics.run_issue(r), req), policy, ledger, planners, s)
        book = book_of(req.data.get("playbook"), policy.playbooks)
        by = counts.setdefault((str(book), phase), {})
        k = req.id.removeprefix("board:")
        by[k] = by.get(k, 0) + 1
    out = []
    for name, book in policy.playbooks.playbooks.items():
        if book.standing:
            continue
        for i, ph in enumerate(book.phases):
            if ph.name not in ("plan", "build"):
                continue
            by = counts.get((name, ph.name), {})
            xs = sorted(by.values())
            st = _stats([float(x) for x in xs])
            thin = len(xs) < MIN_ITEMS
            held = sum(1 for x in xs if ph.appetite is not None and x > ph.appetite)
            proposed, note = floor(None if thin or ph.appetite is None else _up(p90(xs)), ph.appetite, held,
                                   f"{held} item{'' if held == 1 else 's'} passed its appetite of {ph.appetite}, "
                                   f"where the hold stops a request")
            out.append(Number("appetite", f"`{name}` playbook, {ph.name}", "playbooks.yml",
                              ("playbooks", name, "phases", str(i), "appetite"), ph.appetite, proposed,
                              "runs per item", len(xs), MIN_ITEMS, **st, top=_top(by), note=note))
    return out


# --- time limits ------------------------------------------------------------------------------------------------------
def time_limits(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime) -> list[Number]:
    """Per state of a request and a build, the hours its spells lasted, over the spells that ended in the window."""
    by_row = metrics._by_row(ledger)
    spells: dict[tuple[str, str], dict[str, float]] = {}    # (kind, state) -> {spell: hours}
    for kind, _ in STATES:
        for row in ledger.rows(kind=kind):
            ts = by_row.get(row.id) or []
            entry = ts[0] if ts else None
            for nxt in ts[1:]:
                if nxt.to_state == entry.to_state:
                    continue
                if _in(nxt.at, since, until):
                    key = f"{row.id.removeprefix('board:')}@{entry.at:%Y-%m-%d %H:%M}"
                    spells.setdefault((kind, entry.to_state), {})[key] = metrics._hours(entry.at, nxt.at)
                entry = nxt
    out = []
    for kind, block in STATES:
        for state, spec in timeouts.states(policy, kind).items():
            if spec.get("terminal"):
                continue
            by = spells.get((kind, state), {})
            xs = sorted(by.values())
            now = spec.get("timeout_h")
            thin = len(xs) < MIN_SPELLS
            out.append(Number("time limit", f"a {kind} in `{state}`", "lifecycle.yml", (block, "states", state,
                              "timeout_h"), now, None if thin or now is None else _up(p90(xs)), "hours", len(xs),
                              MIN_SPELLS, **_stats(xs), top=_top(_longest(by))))
    return out


def _longest(by: dict[str, float]) -> dict[str, float]:
    """Each issue's longest spell, from spells keyed `<issue>@<when it began>`."""
    out: dict[str, float] = {}
    for k, v in by.items():
        issue = k.split("@", 1)[0]
        out[issue] = max(out.get(issue, 0.0), v)
    return out


# --- capacity ---------------------------------------------------------------------------------------------------------
def _agent_of(run: Row, policy: PolicySet) -> set[str]:
    agent = str(run.data.get("agent") or "")
    return {agent.lower(), policy.person(agent).lower()} - {""}


def capacities(policy: PolicySet, ledger: Ledger, register: list[Role], since: datetime, until: datetime
               ) -> list[Number]:
    """Per role that builds or plans, how many of its agent's runs ran at once, at each run's start in the window."""
    runs = metrics.counted_runs(ledger)
    out = []
    for role in register:
        if not role.takes_items or not role.agent:
            continue
        mine = [r for r in runs if role.agent.lower() in _agent_of(r, policy)]
        ended = [r for r in mine if r.closed is not None]
        no_end = sum(1 for r in mine if r.closed is None and _in(r.opened, since, until))
        at_once, peak, peak_on = [], 0, {}
        running: list[tuple[datetime, int, Row]] = []      # the runs open at the start of the next, by their end
        for i, r in enumerate(sorted(ended, key=lambda r: (r.opened, r.id))):
            while running and running[0][0] <= r.opened:
                heapq.heappop(running)
            heapq.heappush(running, (r.closed, i, r))
            if not _in(r.opened, since, until):
                continue
            at_once.append(float(len(running)))
            if len(running) > peak:
                peak, peak_on = len(running), {}
            if len(running) == peak:
                peak_on.update({k: float(peak) for _, _, q in running if (k := metrics.run_issue(q))})
        thin = len(at_once) < MIN_RUNS
        full = sum(1 for x in at_once if x >= role.slots)
        proposed, at_cap = floor(None if thin else _up(p90(at_once)), role.slots, full,
                                 f"at its capacity of {role.slots} on {full} start{'' if full == 1 else 's'}")
        note = f"{no_end} run{'' if no_end == 1 else 's'} with no recorded end left out" if no_end else ""
        name = role.file.rsplit("/", 1)[-1]
        out.append(Number("capacity", f"{role.name} ({role.agent})", f"roles/{name}", ("capacity",), role.slots,
                          proposed, "runs at once", len(at_once), MIN_RUNS, **_stats(at_once), top=_top(peak_on),
                          note=_join(at_cap, note)))
    return out


# --- ship cadence -----------------------------------------------------------------------------------------------------
def _merged_at(policy: PolicySet, ledger: Ledger, by_row: dict[str, list[Transition]]) -> list[tuple[datetime, Row]]:
    merged = zoom._merged(policy)
    out = []
    for row in ledger.rows(kind="land"):
        at = next((t.at for t in by_row.get(row.id, ()) if t.to_state in merged), None)
        if at is not None:
            out.append((at, row))
    return sorted(out, key=lambda x: x[0])


def _ships(ledger: Ledger, by_row: dict[str, list[Transition]], since: datetime, until: datetime) -> dict[str, int]:
    """The window's ships: a person's `ship` that stood, once where it was said; trains; deploys that succeeded."""
    words = set()
    for ts in by_row.values():
        for t in ts:
            if t.rule == "command.ship" and t.verdict == "proceed" and _in(t.at, since, until):
                words.add(base_of(t))
    trains = deploys = 0
    for at, d in metrics._deploys(ledger, by_row):
        if not _in(at, since, until):
            continue
        if d.id.startswith(TRAIN):
            trains += 1
        elif metrics._succeeded(d):
            deploys += 1
    return {"words": len(words), "trains": trains, "deploys": deploys}


def _job(schedule: str | None) -> dict | None:
    try:
        jobs = (yaml_load(schedule or "") or {}).get("jobs") or {}
    except yaml.YAMLError:
        return None
    job = jobs.get("departure")
    return job if isinstance(job, dict) else None


def cadence(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, schedule: str | None) -> Number:
    """The days between one day with a merge and the next, proposed as the `departure` job's `every`."""
    by_row = metrics._by_row(ledger)
    days: dict[date, int] = {}                          # each day with a merge: how many changes merged
    for at, _ in _merged_at(policy, ledger, by_row):
        if _in(at, since, until):
            days[at.date()] = days.get(at.date(), 0) + 1
    order = sorted(days)
    gaps = [float((b - a).days) for a, b in zip(order, order[1:])]
    job = _job(schedule)
    now = str(job.get("every")) if job else None
    st = _stats(gaps)
    thin = len(order) < MIN_DAYS
    every = None
    if not thin:
        every = next((unit for most, unit in CADENCES if st["p50"] <= most), "month")
    s = _ships(ledger, by_row, since, until)
    note = (f"{sum(days.values())} merges on {len(order)} days; ships: {s['words']} `ship` "
            f"word{'' if s['words'] == 1 else 's'}, {s['trains']} train{'' if s['trains'] == 1 else 's'}, "
            f"{s['deploys']} deploy{'' if s['deploys'] == 1 else 's'}")
    busiest = {f"{d.day} {d:%B} ({n})": float(n) for d, n in days.items()}
    return Number("ship cadence", "the `departure` job", "schedule.yml", ("jobs", "departure", "every"), now, every,
                  "days between merges", len(order), MIN_DAYS, **st, top=_top(busiest), note=note)


# --- standing work ----------------------------------------------------------------------------------------------------
def standing(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime) -> list[Number]:
    """Each issue open at the window's end, not standing already, whose runs came nearly every week."""
    runs: dict[str, list[Row]] = {}
    for r in metrics.counted_runs(ledger):
        if _in(r.opened, since, until) and (key := metrics.run_issue(r)):
            runs.setdefault(key, []).append(r)
    out = []
    for row in zoom._boards(ledger):
        key = zoom._key(row).upper()
        mine = runs.get(key)
        if not mine or (row.closed is not None and row.closed < until) or checks.standing(row, policy):
            continue
        weeks = {int((until - r.opened).total_seconds() // (7 * 86400)) for r in mine}
        span = max(weeks) + 1
        if len(weeks) < STANDING_WEEKS or min(weeks) > 1 or 4 * len(weeks) < 3 * span:
            continue
        per = [float(sum(1 for r in mine if int((until - r.opened).total_seconds() // (7 * 86400)) == w))
               for w in sorted(weeks)]
        klass = row.impact or policy.default_class
        out.append(Number("standing work", f"{key}, open since {_when(row.opened)}", "classes.yml",
                          ("standing",), None, {"issue": key, "class": klass}, "runs per week", len(weeks),
                          STANDING_WEEKS, **_stats(per), top=(key,),
                          note=f"{len(mine)} runs in {len(weeks)} of the last {span} weeks, never closed"))
    return sorted(out, key=lambda x: x.top)


# --- the pull request -------------------------------------------------------------------------------------------------
def _when(d: datetime) -> str:
    return f"{d.day} {d:%B %Y}"


def _value(x: Number, v: Any) -> str:
    if v is None:
        return "none"
    if isinstance(v, dict):
        return f"`{{issue: {v['issue']}, class: {v['class']}}}`"
    return f"`{v}`"


def line(x: Number) -> str:
    """One number's evidence, as the command and the pull request show it."""
    if x.kind == "standing work":
        return f"{x.name}: {x.note}. Proposed: a `standing` row, class {x.proposed['class']}."
    head = f"{x.name}: n {x.n}"
    if x.p50 is not None:
        head += f", p50 {x.p50:g}, p90 {x.p90:g}, max {x.max:g} {x.unit}"
    if x.top:
        head += f"; top: {', '.join(x.top)}"
    if x.note:
        head += f"; {x.note}"
    if not x.n:
        return f"{x.name}: nothing in the window, so nothing is proposed."
    if x.thin:
        return f"{head}. Too little history (at least {x.floor} needed), so nothing is proposed."
    if x.proposed is None:
        return f"{head}. Your rules have no `{x.key[-1]}` here, so nothing is proposed."
    if not x.changes:
        return f"{head}. Your rules say {_value(x, x.now)} already."
    return f"{head}. Your rules say {_value(x, x.now)}; proposed: {_value(x, x.proposed)}."


def title(reading: Reading) -> str:
    return f"Your rules' numbers from your ledger, {_when(reading.since)} to {_when(reading.until)}"


def body(reading: Reading, files: dict[str, str], held: bool) -> str:
    changed = [x for x in reading.changes if x.file in files]
    kinds: dict[str, list[Number]] = {}
    for x in changed:
        kinds.setdefault(x.kind, []).append(x)
    parts = [f"Mandately read your ledger from {_when(reading.since)} to {_when(reading.until)} (`mand defaults`). "
             f"An appetite, a time limit and a capacity are the 90th percentile of what your work took; the ship "
             f"cadence follows the median days between merges. Each comes with its evidence: n, p50, p90, max and the "
             f"issues at the top."]
    for kind, xs in kinds.items():
        parts.append(f"## {kind[0].upper()}{kind[1:]}\n\n" + "\n".join(f"- {line(x)}" for x in xs))
    parts.append("Files: " + ", ".join(f"`{DIR}/{p}`" for p in sorted(files)) + ".")
    parts.append(("Your sensitive.yml holds your rules for the owner's go, so this merges when the owner says `go`."
                  if held else "Your merge check decides the merge.")
                 + " Merge what you agree with: change or remove a line on this branch first. To keep your rules as "
                   "they are, close this pull request. The next reading proposes again.")
    return "\n\n".join(parts)


@dataclass
class Proposed:
    files: dict[str, str] = field(default_factory=dict)     # what it changes, {path under .mandately/: text}
    opened: dict | None = None      # what the forge answered: ref, url, branch
    stands: Row | None = None       # the open defaults proposal: nothing more is opened while it is
    cannot: str | None = None       # why no pull request could be opened


def open_row(ledger: Ledger) -> Row | None:
    return next((r for r in ledger.rows(kind="proposal", open_only=True) if r.data.get("rule") == RULE and r.closed is None), None)


def propose(reading: Reading, files: dict[str, str], policy: PolicySet, ledger: Ledger, forge, repo: str | None,
            now: datetime) -> Proposed:
    """Open `files` as one pull request, recorded as a `proposal` row; nothing while a defaults proposal is open (its
    pull request merged or closed first closes it, core.proposals `_settle`), or when nothing changes."""
    res = Proposed(files=files)
    row = open_row(ledger)
    if row is not None:
        proposals._settle(row, policy, ledger, now)
        if row.closed is None:
            res.stands = row
            return res
    if not files:
        return res
    paths = {f"{DIR}/{p}": t for p, t in sorted(files.items())}
    held = bool(policy.sensitive(list(paths)))
    many = offers(forge, "propose_files")
    res.cannot = proposals._cannot(forge, repo)
    if res.cannot is None and not many and len(paths) > 1:
        res.cannot = "the git connection opens a pull request of one changed file only"
    if res.cannot is not None:
        return res
    digest = hashlib.sha256("\0".join(f"{p}\0{t}" for p, t in paths.items()).encode()).hexdigest()[:10]
    branch = f"mandately/defaults-{digest}"
    text, head = body(reading, files, held), title(reading)
    try:
        if many:
            pr = forge.propose_files(repo, paths, head, text, branch)
        else:
            (path, after), = paths.items()
            pr = forge.propose(repo, path, after, title=head, body=text, branch=branch)
    except ValueError as err:
        if "there already" not in str(err):
            res.cannot = str(err)
            return res
        pr = {"ref": None, "branch": branch}
    except Exception as err:  # noqa: BLE001 - the forge's own words, for the person who ran it
        res.cannot = str(err)
        return res
    res.opened = pr
    n = proposals._last_closed(ledger).get(RULE, (None, 0))[1] + 1
    rid = f"policy:{RULE}/{n}"
    new = Row(id=rid, kind="proposal", state=proposals.OPEN, opened=now, updated=now, owner="owner")
    new.data.update({"rule": RULE, "round": n, "title": head, "branch": pr.get("branch") or branch,
                     "pull_request": pr.get("ref"), "paths": sorted(paths), "defaults": True,
                     "since": reading.since.isoformat(), "until": reading.until.isoformat(),
                     "numbers": [{"kind": x.kind, "name": x.name, "now": x.now, "proposed": x.proposed, "n": x.n,
                                  "p50": x.p50, "p90": x.p90, "max": x.max} for x in reading.changes
                                 if x.file in files]})
    ledger.put(new)
    ledger.record(Transition(rid, now, proposals.OPEN, proposals.ASKER.id, proposals.ASKER.type, event=f"{rid}#open",
                             verdict="record", rule="policy.proposed",
                             reason=f"Proposed {pr.get('ref') or pr.get('branch')}: {head}. " +
                             ("It merges on the owner's go." if held else "The merge check decides the merge.")))
    return res


def since_default(until: datetime) -> datetime:
    return until - timedelta(days=WINDOW_DAYS)
