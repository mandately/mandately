# SPDX-License-Identifier: BUSL-1.1
"""What the commands share: printing, the times a person types, the state folder, the ledger and the rules every verb
opens, the report's formats and the stack's loop pacing; the options many verbs take are cli/__init__.py `RULES` and
`WINDOW`. A command module takes them from here, never from `cli/__init__.py`, and this module imports no command, so a
change to one command reaches only the tests that run it (STK-3765)."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from mandately.cli import local
from mandately.cli.local import CliError
from mandately.core.lines import _day, _unit  # noqa: F401 - the commands read a day and a unit as these words


class Ending:
    """How a setup command ends (STK-3765): on `mand ready`'s first missing piece, and after `mand init` (`stack`) first
    on what a stack on this machine does next (cli/up.py `after_init`). The command sets it on its args, `args.ending`,
    and cli `main` says it once the command returns, so no command imports ready or up for it. A command `mand start`
    runs gets args of its own, whose ending nothing says: start ends on the check once, itself."""

    def __init__(self, root: Path, state: Path, out=None, stack: bool = False) -> None:
        self.root, self.state, self.out, self.stack = root, state, out or _out, stack


def _and(names: list[str]) -> str:
    """`names` as a sentence lists them: "a", "a and b", "a, b and c"; none is the empty string."""
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _out(s: str = "") -> None:
    print(s, flush=True)


# --- people by name on a screen ----------------------------------------------------------------------------------
def called(text: str, names: dict[str, str]) -> str:
    """`text`, a sentence a screen was read with, with each person `names` holds (their people.yml id or their email ->
    their name) said by name: an id stands alone in it, never part of a longer word or address."""
    ids = sorted((k for k, v in names.items() if k and v and v != k), key=len, reverse=True)
    if not ids or not text:
        return text
    found = re.compile(r"(?<![\w.@+-])(?:" + "|".join(map(re.escape, ids)) + r")(?![\w@+-]|\.\w)")
    return found.sub(lambda m: names[m[0]], text)


def renamed_in(found, names: dict[str, str], keys: tuple[str, ...] = (), texts: tuple[str, ...] = (),
               lists: tuple[str, ...] = ()):
    """A screen's read as stored (`found`), with each person in it by name where `names` (as `called`) has one, so a
    person who signed in reads by name and anyone else by their people.yml id (cli/inbox.py `renamed`): a string under
    one of `keys` that is an id, each id of a list under one of `lists`, and each id in a sentence under one of `texts`.
    A list the page compares with the signed-in person's id is left out of `lists`, and keeps its ids."""
    def said(s, key, listed):
        if key in (lists if listed else keys):
            return names.get(s) or s
        return s if listed or key not in texts else called(s, names)
    return strings_in(found, said)


def strings_in(x, said, key=None):
    """`x`, a screen's read, with each string in it as `said(s, key, listed)` gives it: `key` the key it sits under,
    `listed` true for a string item of a list (the list's key); a list in a list sits under no key."""
    if isinstance(x, dict):
        return {k: strings_in(v, said, k) for k, v in x.items()}
    if isinstance(x, list):
        return [said(v, key, True) if isinstance(v, str) else strings_in(v, said) for v in x]
    return said(x, key, False) if isinstance(x, str) else x


def agent_roles(policy, register, rows=()) -> dict[str, str]:
    """Each agent's role by its id (as people.yml resolves it, `policy.person`), so a screen names an agent by the
    role it acts as, never by its board id or email (core/starting_reads.py `place`): the register's role whose agent is
    the id itself or a name people.yml's `aliases` give it, either way round, in any case; else the role dispatch gave
    the agent work as on the request `rows` (`dispatched`, `drafting` and `planning`, the latest last). An agent neither
    names keeps its id."""
    out: dict[str, str] = {}
    given = [g for row in rows if row.kind == "request"
             for g in (row.data.get("dispatched"), row.data.get("drafting"), row.data.get("planning"))
             if isinstance(g, dict) and g.get("agent") and g.get("role")]
    for g in sorted(given, key=lambda g: str(g.get("at") or "")):
        out[policy.person(str(g["agent"]))] = str(g["role"])
    for r in register or ():
        if not r.agent:
            continue
        name = r.agent.strip().lower()
        for k, v in policy.aliases.items():
            if k.strip().lower() == name:
                out[policy.person(v)] = r.name
        out[policy.person(r.agent)] = r.name
        for a in policy.agents:
            if a.strip().lower() == name or policy.person(a).strip().lower() == name:
                out[policy.person(a)] = r.name
    return out


def by_role(found, policy, roles: dict[str, str], keys: tuple[str, ...]):
    """A screen's read (`found`) with each agent `roles` knows (`agent_roles`, or a board name it was given) said by
    its role: a string under one of `keys`. A person is never in `roles`, so they keep their id for `renamed_in`; a
    list keeps its ids, as the page compares them with the signed-in person's."""
    return strings_in(found, lambda s, key, listed: s if listed or key not in keys else
                      roles.get(policy.person(s)) or roles.get(s) or s)


# --- an ask's state, as the Inbox and the issue page draw it (2.86, UI31) ---------------------------------------------
UNPOSTED = "Your board did not take this ask, so it is only here. Mandately posts it again on each pass."
# Each state an ask row is in (core/policy.py `ASK_STATES`): its name on the page, what it says, and the code that puts
# the row there as {file, key}. Moved and withdrawn are both moot: what it asked about changed, posted or not.
ASK_STATES = {
    "open": ("Open", "Posted on your board. It waits for an answer.", "core/asks.py", "opened"),
    "unposted": ("Not posted", UNPOSTED, "core/asks.py", "turned_away"),
    "answered": ("Answered", "A reply answered it, and it closed.", "core/asks.py", "answered"),
    "held": ("Held", "A hold answered it: the work stays where it is until a later word.", "core/asks.py", "answered"),
    "repeated": ("Asked again", "Its wait's next round asked again in its place.", "core/timeouts.py", "mark"),
    "moved": ("Moot", "What it asked about changed before anyone answered, so it closed.", "core/asks.py", "moot"),
    "withdrawn": ("Moot", "The word came, or the work closed, before your board took it, so it closed unposted.",
                  "core/asks.py", "withdrawn"),
}


def ask_state(row) -> dict:
    """An ask row's state as a page draws it (`ASK_STATES`): its name, what it says and its rule."""
    label, says, file, key = ASK_STATES.get(row.state) or (row.state.capitalize(), f"It is {row.state}.",
                                                           "core/asks.py", "track")
    return {"state": row.state, "label": label, "says": says, "rule": {"file": file, "key": key}}


def _err(s: str) -> None:
    print(s, file=sys.stderr, flush=True)


def hook(stdin: str, cwd: str | None, read, failed):
    """A Claude Code hook's payload, `stdin`'s JSON, and what `read` finds in the folder it runs in (`cwd`, else the
    payload's, else here), as a pair; on any failure None, once `failed` was told why: a hook is a reminder, never a
    gate (cli/check.py and cli/wake.py `main`)."""
    try:
        payload = json.loads(stdin or "{}")
        return payload, read(Path(cwd or payload.get("cwd") or os.getcwd()).resolve())
    except Exception as e:
        failed(str(e).rstrip(".") or type(e).__name__)
        return None


# --- times -------------------------------------------------------------------------------------------------------
def _when(s: str) -> datetime:
    """A date (2026-11-16) or a time (2026-11-16T09:00), read as UTC."""
    try:
        d = datetime.fromisoformat(s)
    except ValueError as e:
        raise CliError(f"{s} is not a date. Use the form 2026-11-16 or 2026-11-16T09:00.", 2) from e
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def _week(spec: str | None, last: bool, now: datetime) -> tuple[datetime, datetime, str]:
    if spec:
        try:
            y, w = spec.upper().split("-W")
            monday = date.fromisocalendar(int(y), int(w), 1)
        except ValueError as e:
            raise CliError(f"{spec} is not a week. Use the form 2026-W47.", 2) from e
    else:
        monday = now.date() - timedelta(days=now.weekday() + (7 if last else 0))
    since = datetime(monday.year, monday.month, monday.day, tzinfo=timezone.utc)
    until = since + timedelta(days=7)
    y, w, _ = monday.isocalendar()
    sunday = monday + timedelta(days=6)
    label = f"Week {w} of {y}, {monday.day} {monday:%B} to {sunday.day} {sunday:%B}"
    if until > now:
        until, label = now, label + " (so far)"
    return since, until, label


# --- shared setup ------------------------------------------------------------------------------------------------
def _root(args) -> Path:
    # `args.repo` is `-C`'s: a verb's own option that writes `repo` replaces it, and the verb reads the folder it runs
    # in, so name such an option's `dest` apart (`mand runner land --repository`, STK-4996)
    start = Path(args.repo).resolve() if args.repo else Path.cwd()
    return local.repo_root(start) or start


def _state(args, root: Path) -> Path:
    """The state folder. A rehearsal on unmerged rules keeps its own, so it never mixes into the trial's ledger."""
    d = local.state_dir(root, args.state)
    if args.unmerged and not args.state:
        d = local.private(d / "rehearsal")
    return d


def _ledger(args, root: Path, copy=None, whole: bool = False):
    """(the ledger, the state folder), by `local.open_ledger`: Postgres when MANDATELY_LEDGER_URL is set, else the
    SQLite file in the state folder. `copy` hears the line when the file is copied into an empty Postgres ledger. It
    keeps what the reports derive until the ledger changes (core.reads `held`), as the watch's pass does; `whole`, for a
    verb that reads most of the ledger many times over (`mand departure`), reads it whole once as the pass does
    (STK-6140)."""
    from mandately.core import reads
    return reads.held(local.open_ledger(d := _state(args, root), copy), whole), d


def _rules(args, root: Path, fetch: bool = True, warn=None):
    d = local.rules_dir(root, args.unmerged, _state(args, root) / "rules", fetch, warn or _fetch_warning)
    return local.load_rules(d), d


def _fetch_warning(msg: str | None) -> None:
    if msg:
        _err(msg)


# --- the report's formats ---------------------------------------------------------------------------------------------
def _fmt(key: str, v, currency: str = "") -> str:
    if v is None:
        return "not measured"
    if key.endswith("_share"):
        return f"{round(v * 100)}%"
    if key.endswith("_h") or key.startswith("oversight_hours"):
        return f"{v:g} h"
    if key.startswith("cost") and currency:     # a cost carries its currency (STK-2680: "0.01" read as nothing)
        return f"{v:g} {currency}"
    return f"{v:g}" if isinstance(v, float) else str(v)


def _span(weeks: float) -> str:
    days = round(weeks * 7)
    return f"{days} day{'s' if days != 1 else ''}" if days < 14 else f"{round(weeks)} weeks"


SETTLED = timedelta(hours=1)    # how long after a week ends its numbers are taken as final: passes read each minute


def _window(base: dict | None) -> tuple[datetime, datetime] | None:
    """The baseline's own window, from what capture recorded."""
    w = (base or {}).get("window") or {}
    try:
        return datetime.fromisoformat(w["from"]), datetime.fromisoformat(w["to"])
    except (KeyError, TypeError, ValueError):
        return None


DELIVERY = [  # DORA's current names, in its order
    ("deploys", "Deploys", lambda d: d["deploys"]),
    ("deploys_per_week", "Deploys per week", lambda d: d["deploys_per_week"]),
    ("change_lead_time_median_h", "Change lead time, median hours",
     lambda d: _with_n(d["change_lead_time_median_h"], d.get("change_lead_time_n"), " h")),
    ("change_fail_rate", "Change fail rate", lambda d: _fail_rate(d)),
    ("recovery_median_h", "Time to recover, median hours",
     lambda d: _with_n(d["recovery_median_h"], d.get("recovery_n"), " h")),
]


def _fail_rate(d: dict) -> str | None:
    """No fix mark on the ledger: no signal when nothing failed, a floor when a revert or a rollback did."""
    r, floor = d.get("change_fail_rate"), d.get("change_fail_rate_is_floor")
    if r is None:
        return "no signal" if floor else None
    s = f"{round(r * 100)}% ({d.get('failed_deploys', 0)} of {d.get('deploys_with_new_changes', 0)})"
    return f"at least {s}" if floor else s


def _with_n(v, n, unit: str = "") -> str | None:
    return None if v is None else f"{v:g}{unit} ({n})" if n is not None else f"{v:g}{unit}"


def delivery_notes(d: dict, starts: list[str]) -> list[str]:
    """What lies behind DORA's keys (core.metrics `dora`) of the window `d`, as `mand report` and Reports say them:
    `starts` the first deploy each column's source holds (`deploys_from`)."""
    notes = []
    if starts:
        notes.append(f"deploys are counted from {_day(datetime.fromisoformat(starts[0]))}, the first the source holds")
    if d.get("repeat_deploys"):
        n = d["repeat_deploys"]
        notes.append(f"{n} deploy repeated the commit before it" if n == 1 else
                     f"{n} deploys repeated the commit before them")
    if d.get("change_fail_rate_is_floor"):
        notes.append("no change or issue carries a fix mark yet (lifecycle.yml `fixes`), so the change fail rate "
                     "counts only reverts and rollbacks")
    if d.get("unrecovered"):
        notes.append(f"{d['unrecovered']} failed deploy(s) not recovered yet")
    if d.get("open_because"):
        notes.append(f"the change fail rate and the time to recover are open: {d['open_because']}")
    if d.get("failed_runs"):
        notes.append(f"{d['failed_runs']} deploy run(s) failed, which DORA does not count as a change failure")
    if d.get("unjoined_commits"):
        notes.append(f"{d['unjoined_commits']} deployed commit(s) joined no change")
    if d.get("truncated_deploys"):
        notes.append(f"{d['truncated_deploys']} deploy(s) listed only part of their commits")
    return [f"{n[0].upper() + n[1:]}." for n in notes]


def training_state(e: dict) -> str:
    """One training record's state at the window's end (core.metrics `literacy`), as `mand report` and Reports say it."""
    valid = datetime.fromisoformat(e["valid_until"]) if e["valid_until"] else None
    return (f"due since {_day(valid)}" if e["state"] == "due" else
            f"current, valid until {_day(valid)}" if valid else "current, with no end date")


def flow_cell(src: dict | None, state: str) -> str:
    """A state's median hours in a window's `flow` (core.metrics), with the times measured: `1.4 h (38)`."""
    if not src or state not in src["time_in_state_median_h"]:
        return "not measured"
    return f"{src['time_in_state_median_h'][state]:g} h ({src['time_in_state_n'][state]})"


# How a report names the units of each row kind: one, many.
UNIT_NOUNS = {"request": ("issue", "issues"), "land": ("change", "changes"), "run": ("run", "runs"),
              "step": ("step", "steps"), "ship": ("deploy", "deploys")}


def times_on(e: dict) -> str:
    """How many times the rules and the team differed, and on how many units: `1454 times on 931 issues`."""
    def noun(kind: str, k: int) -> str:
        one, many = UNIT_NOUNS.get(kind, (kind, kind + "s"))
        return f"{k} {one if k == 1 else many}"
    n = e["disagreed"]
    kinds = e.get("units_by_kind") or {"unit": len(e["units"])}
    on = " and ".join(noun(kind, k) for kind, k in kinds.items())
    return f"{n:>4} {'time' if n == 1 else 'times'} on {on}"


class _Pace:
    """How long a loop the stack runs waits before its next pass: its job's cadence in schedule.yml (core.schedule
    `every`), read from the rules each pass, so a change merged on main takes effect at the next; timed from each pass's
    start. A loop that keeps passing says its cadence, and the watch's writes it beside WATCH_STARTED (`kept`), where the
    stack's healthcheck reads it (`mand ledger --watched`, up.stale). Replaces `mand watch --every` and
    MANDATELY_WATCH_EVERY (STK-3309), `mand dashboards --every` and MANDATELY_DASHBOARDS_EVERY (STK-3366)."""

    SAID = {"watch": ("the watch passes", "pass", "passes"),           # what it does, one pass, its passes
            "dashboards": ("the dashboards write", "write", "writes")}

    def __init__(self, job: str, keep: bool, kept: Path | None = None):
        self.job, self.keep, self.kept = job, keep, kept
        self.does, self.one, self.many = self.SAID[job]
        self.every, self.words = 0, ""
        self.mistake, self.behind = None, False

    def read(self, rules: Path) -> None:
        from mandately.core import schedule
        from mandately.core.policy import PolicyError
        try:
            every, words = schedule.every(self.job, rules)
            mistake = None
        except PolicyError as e:                      # a schedule.yml mistake never stops the loop: said once
            (every, words), mistake = schedule.every(self.job), str(e)
            if mistake != self.mistake:
                _err(f"{mistake}. Until it is fixed, {self.does} at the default pack's cadence, {words}. "
                     "Run mand schedule to see the mistake.")
        self.mistake = mistake
        if (every, words) == (self.every, self.words):
            return
        self.every, self.words = every, words
        if self.keep:
            _out(f"{self.does.capitalize()} {words}, as schedule.yml's {self.job} job says.")
            if self.kept:
                self.kept.parent.mkdir(parents=True, exist_ok=True)
                self.kept.write_text(f"{every}\n")

    @property
    def cadence(self) -> str:
        """The cadence in use, in words (`every 15 minutes`); before the rules are read, the default pack's."""
        if not self.every:
            from mandately.core import schedule
            self.every, self.words = schedule.every(self.job)
        return self.words

    def left(self, took: float) -> float:
        """Seconds until the next pass starts, after a pass that took `took` seconds; 0 when it took longer than the
        cadence, said once until a pass fits again."""
        words = self.cadence
        left = self.every - took
        if left <= 0 and not self.behind:
            _err(f"The {self.one} took {int(took)} seconds, longer than the time between {self.many} ({words}, "
                 "schedule.yml), so the next starts at once.")
        self.behind = left <= 0
        return max(0.0, left)
