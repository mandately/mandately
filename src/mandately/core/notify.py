# SPDX-License-Identifier: BUSL-1.1
"""Notices to a team chat (STK-3037): what needs a person now, pushed once to Slack or Google Chat with a link back to
the board, by rules the team writes as data. Carried over from the control plane's push to the owner's Google Chat
(its tools/alert.sh, tools/alert_policy.py and policy/alerts.yml).

What a pass pushes, read from the ledger alone, each fact once (adapters.base NOTICE_KINDS):
- ask: an ask posted on the board that still waits for its word (core.asks, an `ask` row `open`).
- incident.opened: an incident that is not closed (core.incidents), once for each time it fires: one resolved that fires
  again keeps its row (`again`), so the count is in the key; one that fired and stopped between two passes says so.
  Also an open incident of a red main (core.mainline `standing`), as a fact that stands, with its severity, its red
  checks, their failing jobs and their logs' last lines: the text's `(<severity>, main)` is what a rule's `match` reads.
- incident.resolved: an incident that stopped firing (`resolved`), once for each time it resolves; and a repository's
  last incident of a red main once it closed, main green again, with its minutes red, once, until its next incident.
- watch.silent: the watch's last pass older than schedule.yml's `limits.watch` (core.health's `watch` finding), once
  per silence. The control plane's tools/clock_watch.py told a clock 5 minutes stale; the default here is 15.
- watch.failing: the watch's passes fail whole, schedule.yml `limits.watch_failing`'s number of them within its window,
  good passes between them or not (core.passes `failing`), once per spell, with why the last one failed and where
  (its traceback's last frames). On 2026-11-14 every pass ended "The next pass tries again" for 30 minutes with the
  process up, and the silence notice came 19 minutes in without the reason; on 2026-11-16 every other pass failed from
  14:05 to 19:41, and a count in a row never told it. The control plane had no such signal: each of its steps was a job
  whose failed passes in a row its Grafana rule counted (`cp-three-failed-passes`).
- source.silent: a source of the watch that could not be connected and is left out of its passes (core.passes
  `unconnected`), at once, once per source and spell. The control plane ran each source as a poller of its own, so
  one without its token failed alone; here the watch leaves it out and says so.
- schedule.silent: a scheduled job (core.schedule) whose last run, as its ledger mark keeps it (core.queue), is older
  than its last due time by schedule.yml's `limits.silent`, once per silence; and one that has not run at all since
  it joined the schedule (core.queue `seen`), once that due time has passed. When two or more of the scheduler's jobs
  are silent and none of its jobs has started since each of them first missed its time, the scheduler itself has
  stopped: one notice says so, in place of one per job, as the control plane's tools/clock_watch.py told a stopped
  clock once. A job that had missed a time before the scheduler's last start stopped on its own, and is told on its
  own. A job that runs `mand watch` is the watch's notice.
  Once the scheduler runs again after a gap (below), a job whose silence began inside the gap is told on its own only
  when it then misses a due time after the gap by `limits.silent`, or when its next due time after the gap is further
  away than `limits.silent` (a daily or weekly run the gap took, which the scheduler will not run again soon): the
  rest gets its chance within the limit, and the gap was told already, or was shorter than the limit. A correction of
  this rule, not a port: the control plane had no rule per job. On 2026-11-14 a scheduler stopped for 20 minutes was
  told once, and the pass that saw it start again told eight jobs on their own that had not reached their next due
  time yet. A job that never ran is told as before.
  The scheduler's beat is the ledger mark `beat:scheduler` (no job's mark starts `beat:`; a job's are `schedule:<job>`
  and `scheduled:<job>`, core.queue): `beat`, the newest start of the scheduler's jobs as a reading last saw it, and
  `gap`, its last gap. A reading is a call of `run` or `notices` at its `now`: each pass of the watch and of `mand
  health --push`, at their own times. A gap opens only at a reading that finds the scheduler silent, no start of its
  jobs (not `outside`, not the watch) for more than twice their shortest cadence before `now`, so one late or skipped
  run is none: its `since` is the newest start then, and it has no `resumed` while it is open. It closes at the first
  reading that sees a start after that: `resumed` is the newest start that reading sees. A gap is never read from the
  jump between two readings. Readings come 40 to 80 seconds apart, and on 2026-11-14, with a job started every minute,
  two in a row saw starts at 22:03:00 and 22:05:01, then two more at 22:07:00 and 22:09:00: the first rule read each
  such pair as a gap, each moved `resumed` on, and a job that stopped for good after them was not told while they kept
  coming. While a gap is open, the one notice for a stopped scheduler is as above, and a job whose silence began inside
  it counts so far from the scheduler's last start. `run` keeps the mark (`beat`) whether its writes are on or off, so
  the first pass with writes on after the watch week knows a true gap; `notices` reads the same from the same runs and
  `now` without writing it, so a job that starts between the two closes the gap there too, and a reading that finds the
  scheduler silent opens it there before `run` has written it. A gap goes once the scheduler has run on for `2 *
  limits.silent` after `resumed` (counted by its jobs' starts, not the clock, so a gap is not dropped while the
  scheduler is stopped again), when it can change nothing: each job that gets its chance within the limit has run by
  then, or missed a time after the gap. A gap that opens while the last is still kept is one with it, from the last
  one's `since`: its jobs may not have had their chance in between (the scheduler back at 16:56 and stopped again at
  16:58 ran no job every 5 or 10 minutes).
  A stop is seen only by a reading inside it, more than twice the shortest cadence after its last start: one shorter
  than that plus the time between two readings (3 minutes or so with a job every minute) may be seen by none. Such a
  stop was never told when `limits.silent` is at least twice the shortest cadence, as by default: the one notice for a
  stopped scheduler needs a reading `limits.silent` past its last start. After it each job is told as if there had been
  no stop: one that missed a time inside it is told once it is `limits.silent` past that time without a run. The first
  rule's weakness is gone with it: after a long time with no reading while the scheduler ran, the first reading saw a
  gap that was none. Two cases still tell a job later than its own silence alone would, never lost. `resumed` is the
  newest start the closing reading sees, up to one reading after the scheduler started again, so a job that never runs
  again and whose first missed time falls in between is told one cadence later. A job that stops for good in a short
  run between two stops is in the second stop's one notice, and told on its own only once it misses a time after the
  second gap ends. A job can be told a few minutes early after a stop that no reading saw: one whose cadence is longer
  than `limits.silent` by less than that stop, which a seen gap would have spared because its next time came within
  the limit of the restart; it did miss its time, so it is told as any job that misses one.
- job.failed: a scheduled job whose runs have failed for schedule.yml's `limits.failing`, the last one too (core.queue
  keeps since when on the job's mark), once per spell of failed runs, with the last lines its last run printed. The
  control plane's rule for a step that failed every pass for 30 minutes (its `cp-three-failed-passes`). It asked for
  two failed runs too, so a job less often than every 30 minutes was told at its second failure, a day late for a
  daily one; here the time alone counts.
- job.empty: a scheduled job whose last run ended with the exit code its schedule.yml row names under `empty`: it ran
  and had nothing to do though it should have. Told at once, once per spell. The control plane had no such signal.
- job.said: what a job says itself with `mand notice` (core.said, the control plane's tools/alert.sh), kept eight days
  after it was last said. Said again, it is the same notice, and it is pushed again as the control plane's
  tools/alert_policy.py `decide` did: each time under a push rule without `every_h` (its `prod` rule), and once that
  many hours have passed since its last push under one with it (policy/alerts.yml `every_h`). One no rule fits is
  pushed again once per `other_every_h`, 6 hours unless the team says otherwise (alert_policy.py `load`).
- pass.slow: the watch's passes have taken longer than its cadence for schedule.yml's `limits.slow` (core.passes keeps
  the first such pass until one fits again), once per spell, naming the last pass's slowest steps. The control plane
  ran each step as a job of its own and had no such rule; its Hatchet timed a step out instead.
- budget.over_cap: a budget's month past its cap (core.spend, `past_cap`), once per budget and month: its row is the
  month's, and again only if it fell under its cap (a cap raised) and crossed it again.
- spend.silent: a spend connection that has read no bills (or estimates) for prices.yml `no_reading_h` (core.spend
  `silent`), once per silence: its key names the last good read (the control plane's cp/watch/cost.py `stall`, and its
  cost watch's STALE_H beside watch.silent).
- stack.behind: the stack runs older code than a Mandately checkout's main, and the change needs a person (a ledger
  migration, `mand up` stopping, the Hatchet worker's own loop), from the `follow:` marks `mand up --follow` keeps
  (cli/follow.py, STK-3350), once per main commit; the mark goes once the stack reaches main.
- run.loop: the breaker tripped (core.reactions `trips`, core.health's `loops` finding): an agent was started too often
  on one item, so the row that woke it wakes it there no more. Once per trip, its key the item, row, agent and trip
  time; the mark goes when the trip resets (a person's record on the item, or another kind of event there) or the item
  closes, and a later trip is a new notice. New (STK-3356): on 2026-11-14 a wake looped 79 minutes before a person read
  the board, and the control plane had no count of an agent's runs on one item to port.
- finding.digest: the findings no heal fixed that went on to people (core.heals `escalate`, STK-4542), in one notice a
  day at heals.yml `digest_at` in the team's time zone, never one a finding (`digest`): each finding whose people read
  it from a time (`heals.people_at`) in the day up to that digest time, still escalated, once; any kind, those that
  reach no person otherwise (`late`, `slots`, `cracks`, `unstarted`, `repeated_asks`, `dated_after`) among them. Its
  key is the digest's day, so two findings that went on in one day are one notice, and one that went on after the
  digest time waits for the next. A finding that cleared before the digest is left out; none left, no notice. Each
  line names the finding, since when, the heals that did not hold, the roles woken, the people it waits for and, where
  its facts carry one (`why`), the reason that holds it. Ported from the control plane's hygiene digest
  (tools/hygiene.py:947-960 `digest_lines`, once a day from RUN_HOUR_UTC, :159), which listed every open finding with
  its first-seen day each day while only an urgent new one was pushed at once (:2083-2093); here a finding is in one
  digest a spell, once no heal fixed it, as the job model tells a failing job once. Where people.yml names a deputy,
  the same digest lists each deputy act of the day by its person, with the standing consent lines or rule that decided
  it, a sampled 1 in 10 of them in full, each ask a deputy left for its person with the reason (STK-4985), and each
  escape that set a deputy back (core.deputies, STK-4843).

The rules (connections.yml `notify`, `rules:`) are a table of `when / then / why` rows read by core.selection `decide`,
the one evaluator of every rule (AGENTS.md rule 8), as policy/alerts.yml is read top to bottom: the first row that holds
for a notice decides `push` or `hold` (`then`), with its `why`. A row's `when` names the notice's kind as a fact,
`kind_<kind>` or a pattern of kinds such as `kind_incident.*`, each with `not` before it where it must not hold (`Facts`).
Its `match`, a regular expression searched in the notice's text, stays a key of the row: a notice has no metadata, so
its text is what a team routes it by (AGENTS.md rule 5; the control plane's alert_policy.py read the text too), and a
row with one holds only when it finds the text as well (the engine's term `match_<id>`, `Rule.row`). `quiet` and
`every_h` stay keys of the row, the push's timing, as a reaction's do (STK-3297 design calls A and B). No row holds:
pushed, as the row `other` the engine reads last, so a notice nobody classified still reaches a person; and a row that
fails to decide pushes too, never silences. A held notice is never pushed: a push is for a person who must act now
because work stopped, got lost or came out wrong (the control plane's defect test), and the rest is on the board and
on `mand health` already. The first form of a rule, `route` and `kind`, reads as `then` and `when: [kind_<kind>]`
(`settings`), which `mand upgrade --apply` writes (cli/upgrade.py `notify_rows`, STK-3633).

Quiet hours (`quiet: {from, until}`, in the team's time zone): a notice that would push in them waits, and the first pass
after they end pushes it, if it still needs a person. A rule with `quiet: false` pushes in them too.
A person's own quiet hours (Settings > You, core.prefs, STK-3956) do the same for the asks that wait for them, each ask
by its row's `to` (core.asks): read in the team's time zone, held as `quiet` with their end as `until` (the later end
when the team's hold it too), and pushed on the first pass after if the ask is still open. A person's prefs row is
theirs when people.yml names them by its key (core.policy `person`, as the page does), or the key is their name. No
other kind of notice reads them, and a rule with `quiet: false` pushes an ask in them too. A store that does not
answer silences nothing: the asks push as without them, and the pass names it in its `failed`, as the control plane's
tools/alert_policy.py failed open on any error of its own. The chat is still the team's: Mandately has no route to one
person, so their asks only holds nothing back.

Each notice's fate is a ledger mark per chat, `notify:<chat>:<key>` (pushed, held, quiet or failed), beside the cursors,
never a row, so no report counts it. So a second pass, a restart or another pass of the same facts pushes nothing new.
A pushed mark of a notice said at a time keeps that time as its `said`: a job says during a pass, after the pass's own
clock, and only a later said time is said again (a mark without one reads its `at`, STK-4464). A push the chat did not
take stays `failed`, shows on `mand health` (core.health `unpushed_notices`), and each pass tries it again until it
goes; after a chat gave no answer (base.NoAnswer), the pass pushes nothing more to it. A mark is dropped once its fact
no longer holds: an ask answered, an incident closed, the watch passing again. So a notice waiting for quiet hours to
end, or tried again, is never pushed once nobody needs it.

The pass needs the chat's own `writes: true` and, from the watch, every write of the board (core.policy `Writes`): the
watch week pushes nothing. With writes off, nothing is pushed and no notice's mark is kept (the scheduler's beat is),
and the first pass with writes on pushes what holds then. A stopped watch cannot say so itself: that notice comes from
a pass outside the watch, `mand health --push` (cli/dashboards `push`, the default schedule's `notices` job), as the
control plane's tools/clock_watch.py runs outside the clock it watches. It pushes on the watch's terms. The watch and
that pass both call `run` with the schedule's jobs, so each holds the same notices, and neither drops the marks of the
other's (STK-3094).
"""
from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from typing import Sequence

from mandately.adapters.base import NOTICE_KINDS, NoAnswer, Notice, WritesOff
from mandately.core import (asks, checks, control, deputies, doctor, heals, health, incidents, mainline, passes, prefs, reactions,
                            selection, spend)
from mandately.core import said as job_said
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core.queue import first_seen
from mandately.core.queue import runs as job_runs
from mandately.core.schedule import Job, last_due, limits_of, seconds

MARK = "notify:"
FOLLOW = "follow:"                          # cli/follow.py MARK: what `mand up --follow` left for a person
BEAT = "beat:scheduler"                     # the scheduler's beat and its last gap (the module docstring)
SETTINGS = ("link", "quiet", "rules", "other_every_h")   # connections.yml `notify`'s keys the core reads; the rest
ROUTES = ("push", "hold")                               # are the chat's
RULE_KEYS = ("id", "when", "match", "then", "why", "quiet", "every_h")
FIRST_FORM = {"route": "then", "kind": "when"}    # a rule's keys before it was a row: `kind: k` is `when: [kind_k]`
KIND = "kind_"                  # `kind_<kind or pattern>`: the notice's kind fits it (fnmatch)
MATCH = "match_"                # `match_<id>`: the row's own `match` finds the notice's text (`Rule.row`, never written)
TERM = re.compile(r"^(?:not )?kind_\S+$")
OTHER = "other"
OTHER_EVERY_H = 6.0             # alert_policy.py `load`: `other_every_h` is 6 hours unless the policy says


@dataclass(frozen=True)
class Rule:
    id: str
    route: str                  # its verdict, `then`: push or hold
    why: str
    when: tuple[str, ...] = ()  # `kind_<pattern>` facts, each with `not ` before it or without
    match: re.Pattern | None = None
    quiet: bool = True          # False: pushes in quiet hours too
    every_h: float | None = None    # pushed again once this many hours have passed: what a job says again, and a
                                    # fact that still stands

    @property
    def row(self) -> dict:
        """The row core.selection `decide` reads: its `when`, its `match` as the term `match_<id>` after it, its verdict
        and its `why`; `rule` is the rule itself, which the deciding row gives back."""
        return {"when": [*self.when, *((MATCH + self.id,) if self.match is not None else ())], "then": self.route,
                "why": self.why, "rule": self}


class Facts(dict):
    """The facts a row reads of one notice, each computed when a row first reads it: `kind_<pattern>`, its kind fits the
    pattern, and `match_<id>`, the row `id`'s `match` finds its text."""

    def __init__(self, n: Notice, rules: Sequence[Rule]):
        super().__init__()
        self.notice, self.matches = n, {r.id: r.match for r in rules if r.match is not None}

    def __missing__(self, name: str) -> bool:
        if name.startswith(KIND):
            got = fnmatch.fnmatchcase(self.notice.kind, name[len(KIND):])
        elif name.startswith(MATCH):    # the one read of a notice's text (AGENTS.md rule 5): a notice has no metadata
            got = bool(self.matches[name[len(MATCH):]].search(self.notice.text))
        else:
            raise KeyError(name)
        self[name] = got
        return got


@dataclass(frozen=True)
class Settings:
    link: str | None = None                     # the board's address of an issue, with {ref}
    quiet: tuple[time, time] | None = None      # (from, until), in the team's time zone
    rules: tuple[Rule, ...] = ()
    other_every_h: float | None = OTHER_EVERY_H  # `every_h` for a notice no rule fits


@dataclass
class Result:
    pushed: list[str] = field(default_factory=list)     # "<chat>: <notice key>"
    held: list[str] = field(default_factory=list)       # held by a rule, or waiting for quiet hours to end
    failed: list[str] = field(default_factory=list)     # "notify <chat>: <why>", tried again on the next pass; and
    #                                                     a person's quiet hours not read, read again then


# --- the rules ------------------------------------------------------------------------------------------------------
def _clock(v: object, where: str) -> time:
    if not isinstance(v, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
        raise ValueError(f"`notify.quiet.{where}` is a time of day, such as \"22:00\"")
    return time(int(v[:2]), int(v[3:]))


def settings(section: dict) -> Settings:
    """The core's keys of connections.yml `notify`, checked. Raises ValueError naming the key."""
    link = section.get("link")
    if link is not None and (not isinstance(link, str) or not link.startswith("https://") or "{ref}" not in link):
        raise ValueError("`notify.link` is your board's address of an issue, with {ref} where its key goes, such as "
                         "https://multica.acme.example/acme/issues/{ref}")
    quiet = section.get("quiet")
    if quiet is not None:
        if not isinstance(quiet, dict) or set(quiet) != {"from", "until"}:
            raise ValueError("`notify.quiet` is {from: \"22:00\", until: \"07:00\"}, in your rules' time zone")
        quiet = (_clock(quiet["from"], "from"), _clock(quiet["until"], "until"))
        if quiet[0] == quiet[1]:
            raise ValueError("`notify.quiet` starts and ends at the same time: give it a length, or leave it out")
    rules = section.get("rules") or []
    if not isinstance(rules, list):
        raise ValueError("`notify.rules` is a list, read top to bottom; the first rule that holds decides")
    out, seen = [], set()
    for n, r in enumerate(rules, 1):
        where = f"`notify.rules` {n}"
        if not isinstance(r, dict):
            raise ValueError(f"{where} is {{id, when, match, then, why}}")
        unknown = sorted(set(r) - set(RULE_KEYS) - set(FIRST_FORM))
        if unknown:
            raise ValueError(f"{where} has `{unknown[0]}`, which a rule does not take (it takes {', '.join(RULE_KEYS)})")
        rid, why = r.get("id"), r.get("why")
        if not isinstance(rid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", rid) or rid in seen or rid == OTHER:
            raise ValueError(f"{where} needs its own `id`, such as prod-down, in lower case")
        both = next((k for k, v in FIRST_FORM.items() if k in r and v in r), None)
        if both is not None:
            raise ValueError(f"{where} ({rid}): `{both}` is the first form of `{FIRST_FORM[both]}`: give it one way")
        verdict = "route" if "route" in r else "then"
        route = r.get(verdict)
        if route not in ROUTES:
            raise ValueError(f"{where} ({rid}): `{verdict}` is push or hold")
        if not isinstance(why, str) or not why.strip():
            raise ValueError(f"{where} ({rid}): `why` says why it is pushed or held, for the person who reads it later")
        when = _when(r, f"{where} ({rid})")
        match = r.get("match")
        try:
            match = None if match is None else re.compile(match)
        except (re.error, TypeError) as e:
            raise ValueError(f"{where} ({rid}): `match` is a regular expression ({e})") from e
        if not isinstance(r.get("quiet", True), bool):
            raise ValueError(f"{where} ({rid}): `quiet` is true or false")
        every = _hours(r.get("every_h"), f"{where} ({rid}): `every_h`")
        if every is not None and route != "push":
            raise ValueError(f"{where} ({rid}): `every_h` is for a rule that pushes")
        seen.add(rid)
        out.append(Rule(rid, route, why.strip(), when, match, r.get("quiet", True), every))
    return Settings(link, quiet, tuple(out),
                    _hours(section.get("other_every_h"), "`notify.other_every_h`") or OTHER_EVERY_H)


def _hours(v: object, where: str) -> float | None:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        raise ValueError(f"{where} is a number of hours above 0, such as 24: what a job says again is pushed again "
                         "once that long has passed")
    return float(v)


def _when(r: dict, where: str) -> tuple[str, ...]:
    """A rule's `when`, each term checked: `kind_<kind>` or a pattern of kinds that fits one, with `not ` before it or
    without. The first form's `kind: <kind>` reads as `[kind_<kind>]`, and `kind: "*"` as every kind."""
    if "kind" in r:
        kind = r["kind"]
        if not isinstance(kind, str) or not any(fnmatch.fnmatchcase(k, kind) for k in NOTICE_KINDS):
            raise ValueError(f"{where}: `kind` is one of {', '.join(NOTICE_KINDS)}, or a pattern such as incident.*")
        return () if kind == "*" else (KIND + kind,)
    when = r.get("when") or []
    if not isinstance(when, list):
        raise ValueError(f"{where}: `when` is a list of facts, such as [kind_incident.*]")
    for t in when:
        name = selection.term(t.strip())[0] if isinstance(t, str) else None
        if name is None or not TERM.fullmatch(t.strip()):
            raise ValueError(f"{where}: `when` names a notice's kind, such as kind_incident.*, with `not` before it or "
                             f"without, not {t!r}: its `match` reads the text")
        if not any(fnmatch.fnmatchcase(k, name[len(KIND):]) for k in NOTICE_KINDS):
            raise ValueError(f"{where}: `when` has `{t}`, which fits no notice: a kind is one of "
                             f"{', '.join(NOTICE_KINDS)}, or a pattern such as kind_incident.*")
    return tuple(t.strip() for t in when)


def other_rule(every_h: float | None = None) -> Rule:
    """The row the engine reads last, `other`: it pushes a notice no rule fits, or one a row failed to decide."""
    return Rule(OTHER, "push", "no rule matched: pushed, so it still reaches a person", every_h=every_h)


def decide(n: Notice, rules: Sequence[Rule], other_every_h: float | None = None) -> Rule:
    """The rule whose row core.selection `decide` finds first holding for the notice; none holds, or a row fails to
    decide: `other`, the last row, which pushes."""
    other = other_rule(other_every_h)
    try:
        return selection.decide([*(r.row for r in rules), other.row], Facts(n, rules))[1]["rule"]
    except Exception:  # noqa: BLE001 - a rule that fails never silences a notice
        return other


def quiet_now(conf: Settings, policy: PolicySet, now: datetime) -> datetime | None:
    """When the quiet hours that hold `now` end, in UTC; None outside them, or without them."""
    return _ends(conf.quiet, policy, now)


def own_quiet(policy: PolicySet, ledger: Ledger, now: datetime, people: set[str]) -> tuple[dict[str, datetime], str]:
    """When each of `people` (the persons asks wait for, people.yml names) is inside their own quiet hours now (core.prefs
    `quiet_hours`, in the team's time zone): {person: when they end, in UTC}, and "" or the line that says the store did
    not answer, which holds nobody's asks then."""
    if not people:
        return {}, ""
    try:
        kept = prefs.quiet_hours(ledger)
    except Exception as e:  # noqa: BLE001 - a store that does not answer never silences a notice
        return {}, (f"notify: people's own quiet hours were not read ({type(e).__name__}: {str(e)[:200]}), so the asks "
                    "that wait for them pushed as without them")
    out: dict[str, datetime] = {}
    for key, (start, end) in kept.items():
        person = next((p for p in people if policy.person(key) == p or key == p.strip().lower()), None)
        ends = None if person is None else _ends((_clock(start, "from"), _clock(end, "until")), policy, now)
        if ends is not None:
            out[person] = max(ends, out.get(person, ends))      # two rows of one person: the later end
    return out, ""


def _ends(quiet: tuple[time, time] | None, policy: PolicySet, now: datetime) -> datetime | None:
    """When quiet hours `quiet` (from, until), read in the team's time zone, end if they hold `now`, in UTC."""
    if quiet is None:
        return None
    start, end = quiet
    local = now.astimezone(policy.tz)
    at = local.time().replace(tzinfo=None)
    inside = start <= at < end if start < end else (at >= start or at < end)
    if not inside:
        return None
    ends = local.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
    if ends <= local:
        ends += timedelta(days=1)
    return ends.astimezone(timezone.utc)


# --- what needs a person now ----------------------------------------------------------------------------------------
def _at(d: datetime) -> str:
    return f"{d.astimezone(timezone.utc):%d %B %Y %H:%M} UTC".lstrip("0")


def _link(conf: Settings, ref: str | None) -> str | None:
    return conf.link.replace("{ref}", ref) if conf.link and ref else None


def notices(conf: Settings, policy: PolicySet, ledger: Ledger, now: datetime,
            jobs: Sequence[Job] = ()) -> list[Notice]:
    """Every notice that holds now, oldest fact first within each kind."""
    out: list[Notice] = []

    def add(key: str, kind: str, text: str, ref: str | None, at: datetime | None = None, to: str | None = None) -> None:
        out.append(Notice(key=key, kind=kind, text=text, ref=ref, link=_link(conf, ref), at=at, to=to))

    for row in sorted((r for r in ledger.rows(kind="ask", open_only=True) if r.state == "open"),
                      key=lambda r: (r.opened, r.id)):
        ref = row.refs[0].removeprefix("board:") if row.refs else None
        what = asks.wanted(str(row.data.get("needs") or row.owner or ""), row.data.get("replies"))
        # the row id is enough: an ask leaves `open` only by closing (answered, held, moved, withdrawn), and a new ask
        # on the same issue is a new row (core.asks row_id)
        add(f"ask:{row.id}", "ask", f"{ref or 'An issue'} waits for {what}.", ref,
            to=str(row.data["to"]) if row.data.get("to") else None)     # the one person it was given to
    for row in sorted(incidents.incidents(ledger), key=lambda r: (r.opened, r.id)):
        if row.closed is not None:
            continue
        d = row.data
        said = ", ".join(x for x in (d.get("severity"), d.get("source")) if x)
        text = f"Incident: {d.get('name') or d.get('key')} fired" + (f" ({said})" if said else "") + "."
        if d.get("cleared"):
            text += f" It stopped again at {_at(datetime.fromisoformat(d['cleared']))}."
        if d.get("smoke"):
            text += " A smoke test: its issue closes itself."
        again = len(d.get("again") or [])     # a resolved incident that fires again keeps its row: one notice each
        add(f"incident.opened:{row.id}:{again}", "incident.opened", text, d.get("issue"))
        if row.state == "resolved":
            add(f"incident.resolved:{row.id}:{again}", "incident.resolved",
                f"Resolved: {d.get('name') or d.get('key')} stopped firing" + (f" ({said})" if said else "") +
                ". Write the outcome on its issue, then close it.", d.get("issue"))
    lever = control.at_issue(ledger)
    for row in mainline.standing(ledger):       # a red main's incident, and its green (core.mainline)
        if row.closed is None:
            add(f"incident.opened:{row.id}:0", "incident.opened", main_text(row), lever)
        else:
            add(f"incident.resolved:{row.id}:0", "incident.resolved", main_text(row), lever, row.closed)
    limits = limits_of(jobs)                    # schedule.yml `limits`: when what is late or slow is told
    watch = health.silent_watch(ledger, now, limits.watch)
    if watch is not None:
        text = (f"The watch last passed at {_at(watch.at)}. Check that `mand watch` is running." if watch.at else
                "The watch has not passed yet. Start it with `mand watch`.")
        add(f"watch.silent:{watch.at.isoformat() if watch.at else 'never'}", "watch.silent", text, lever)
    failing = passes.failing(ledger, now, limits)
    if failing is not None:
        add(f"watch.failing:{failing['since']}", "watch.failing", failing_text(failing), lever)
    for left in passes.unconnected(ledger):
        add(f"source.silent:{left['where']}:{left['since']}", "source.silent",
            f"The watch runs without `{left['where']}` since {_at(datetime.fromisoformat(left['since']))}: "
            f"{left.get('why') or 'it could not be connected.'} The rest of the watch runs, and each pass tries it "
            "again.", lever)
    last = job_runs(ledger) if jobs else {}
    joined = first_seen(ledger) if jobs else {}
    newest = _newest(last, jobs)                # the scheduler's last start, and its last gap as `run` keeps it
    beat_at, gap = _beat(ledger, jobs, now, last) or (None, None)
    if gap is not None and gap[1] is None:
        gap = (gap[0], beat_at)                 # open: so far it ends at the scheduler's last start
    late: list[tuple[Job, datetime, datetime, str, str]] = []   # the jobs that missed their time, with since when
    for job in jobs:                            # their silence counts: one notice each, or one for the scheduler
        run = last.get(job.name)
        if not job.run or _is_watch(job):
            continue                            # not runnable, or the watch
        due = last_due(job, now - limits.silent, policy.tz)
        check = ("Run `mand schedule install` again: a timer of its own runs it." if job.outside else
                 "Check that `mand schedule` is running.")
        if run is None:                         # never run: late once a due time passed since it joined the schedule
            if job.name in joined and due >= joined[job.name]:
                add(f"schedule.silent:{job.name}:never", "schedule.silent",
                    f"The scheduled job `{job.name}` has not run since it joined the schedule, and missed {_at(due)}. "
                    + check, lever)
            continue
        begun = _silent_from(job, run.due, due, gap, limits.silent, policy.tz) if run.due < due else None
        if begun is not None:
            late.append((job, due, begun, f"schedule.silent:{job.name}:{run.due.isoformat()}",
                         f"The scheduled job `{job.name}` last ran for {_at(run.due)}, and missed {_at(due)}. {check}"))
        if run.failing is None or run.state not in ("failed", "empty"):
            continue
        runs = "1 run" if run.streak <= 1 else f"{run.streak} runs in a row"
        told = f" It said: {run.said}" if run.said else ""
        if run.state == "empty":
            add(f"job.empty:{job.name}:{run.failing.isoformat()}", "job.empty",
                f"The scheduled job `{job.name}` ran and had nothing to do, though it should have: {runs} since "
                f"{_at(run.failing)}.{told}", lever)
        elif now - run.failing >= limits.failing:
            add(f"job.failed:{job.name}:{run.failing.isoformat()}", "job.failed",
                f"The scheduled job `{job.name}` has failed since {_at(run.failing)}: {runs}, the last with exit "
                f"{run.exit}.{told}", lever)
    # the scheduler's stop: its jobs (an outside job's own timer is not the scheduler) with no due time between when
    # their silence counts from and its last start; one that missed a time before that start stopped on its own
    stopped = [x for x in late if not x[0].outside and newest is not None
               and last_due(x[0], newest, policy.tz) <= x[2]]
    if len(stopped) >= 2:
        names = ", ".join(f"`{j.name}`" for j, *_ in stopped[:5]) + (" and more" if len(stopped) > 5 else "")
        add(f"schedule.silent:scheduler:{newest.isoformat()}", "schedule.silent",
            f"The schedule has stopped: none of its jobs has started since {_at(newest)}, and {len(stopped)} missed "
            f"their time ({names}). Check that `mand schedule` is running.", lever)
        late = [x for x in late if x not in stopped]
    for *_, key, text in late:
        add(key, "schedule.silent", text, lever)
    for d in job_said.standing(ledger, now):
        add(f"{d['kind']}:{d['key']}", d["kind"], d["text"] + (f"\n{d['detail']}" if d.get("detail") else ""), lever,
            datetime.fromisoformat(d["last"]))
    for source, ok, last in spend.silent(policy, ledger, now):
        said = f"last read its bills at {_at(last)}" if ok else f"has read no bills since its first try at {_at(last)}"
        add(f"spend.silent:{source}:{last.isoformat()}", "spend.silent",
            f"The {source} spend connection {said}. Check its key: the watch's log says why each read failed.", lever)
    slow = passes.slow(ledger)
    if slow is not None and now - datetime.fromisoformat(slow["since"]) >= limits.slow:
        add(f"pass.slow:{slow['since']}", "pass.slow", slow_text(slow), lever)
    for row in spend.current(policy, ledger, now):
        if row.state == "past_cap":         # the row is the budget's month; back under its cap, the mark goes
            add(f"budget.over_cap:{row.id}", "budget.over_cap", f"Budget past its cap. {spend.reading(row)}",
                row.data.get("ask_issue"))
    for t in reactions.trips(policy, ledger):
        add(f"run.loop:{t['issue']}:{t['row']}:{t['agent']}:{t['at'].isoformat()}", "run.loop",
            f"{t['name']} was started {t['runs']} times on {t['issue']} within {t['window_min']} minutes, so "
            f"`{t['row']}` stopped waking it there at {_at(t['at'])}. Runs going were not stopped: read what they did, "
            f"then comment on {t['issue']} to let it wake again.", t["issue"])
    got = digest(policy, ledger, now)
    if got is not None:
        add(got[0], "finding.digest", got[1], lever)
    for name, raw in sorted(ledger.marks(FOLLOW).items()):
        try:
            said = json.loads(raw)
        except ValueError:
            continue
        if isinstance(said, dict) and said.get("commit") and said.get("text"):
            add(f"stack.behind:{name.removeprefix(FOLLOW)}:{said['commit']}", "stack.behind", str(said["text"]), lever)
    return out


DIGEST_LINES = 10              # the findings a digest names one by one; the rest are counted, as a chat cuts a notice


def digest_time(policy: PolicySet, now: datetime) -> datetime:
    """The last digest time at or before `now`: heals.yml `digest_at` in the team's time zone, in UTC."""
    local = now.astimezone(policy.tz)
    at = local.replace(hour=policy.digest_at.hour, minute=policy.digest_at.minute, second=0, microsecond=0)
    return (at if at <= local else at - timedelta(days=1)).astimezone(timezone.utc)


def digest(policy: PolicySet, ledger: Ledger, now: datetime) -> tuple[str, str] | None:
    """The day's digest of the findings that went on to people (the module docstring, finding.digest), and of what
    each person's deputy did that day, a sampled 1 in 10 of its acts in full, with each escape that set one back
    (core.deputies, STK-4843), and what the doctor ran under its grants (core.doctor, STK-4666): its key and text, or
    None when none has anything."""
    at = digest_time(policy, now)
    rows = sorted((r for r in ledger.rows(kind="finding", open_only=True) if r.closed is None and (p := heals.people_at(r)) is not None
                   and at - timedelta(days=1) < p <= at), key=lambda r: (heals.people_at(r), r.id))
    acts = deputies.digest_lines(ledger, at - timedelta(days=1), at) + deputies.recent_back(ledger, at - timedelta(days=1))
    did = doctor.digest_lines(ledger, at - timedelta(days=1), at)
    if not rows and not acts and not did:
        return None
    n = len(rows)
    lines = [f"Mandately could not fix {n} finding{'s' if n > 1 else ''} by itself, as of {_at(at)}. "
             + ("It waits" if n == 1 else "Each waits") + " for a person."] if rows else []
    for row in rows[:DIGEST_LINES]:
        lines.append(_digest_line(row, policy))
    if n > DIGEST_LINES:
        lines.append(f"And {n - DIGEST_LINES} more: `mand health` lists them.")
    if acts:
        lines += [f"What the deputies did for their people, as of {_at(at)}:", *acts]
    lines += did
    return f"finding.digest:{at.isoformat()}", "\n".join(lines)


def _digest_line(row, policy: PolicySet) -> str:
    """One finding of the digest: what and since when, its heals, the roles woken, what the role that sorted it by hand
    said a person must do, who it waits for and why."""
    d, e = row.data, row.data.get("escalated") or {}
    subject = str(d.get("subject") or "").removeprefix("board:")
    tried = int(d.get("attempts") or 0)
    line = f"- {subject + ': ' if subject else ''}`{d.get('kind')}` since {_at(datetime.fromisoformat(d['since']))}. " + (
        f"{tried} heal{'s' if tried > 1 else ''} did not hold, the last `{d.get('heal')}`." if tried else
        "No rule fixes it.")
    woke = [r for r in e.get("woke") or () if r in (e.get("roles") or ())]
    if woke:
        line += f" Woke the {checks._and(woke)} role{'s' if len(woke) > 1 else ''} first."
    why = str((d.get("facts") or {}).get("why") or "").strip()
    if why:
        line += f" What holds it: {why.rstrip('.')}."
    said = [s for s in e.get("sorted") or () if s.get("sort") in ("person", "defect")][-1:]
    for s in said:                      # the role that sorted it by hand (core.heals `sort`)
        line += f" {s.get('role')} says" + (" it is a defect" if s["sort"] == "defect" else "") + \
            f": {str(s.get('says') or '').rstrip('.')}."
    rights = ["the owner" if r == "owner" else f"whoever holds `{r}`" for r in e.get("rights") or ()]
    return line + f" For {checks._and(rights)}."


def _span(d: timedelta) -> str:
    minutes = round(d.total_seconds() / 60)
    return f"{minutes // 60} hours" if minutes >= 120 and minutes % 60 == 0 else f"{minutes} minutes"


def failing_text(got: dict) -> str:
    """What a person reads about the watch's failed passes (core.passes `failing`): how many within the window, since
    when, why the last one failed and where."""
    since, last = _at(datetime.fromisoformat(got["since"])), _at(datetime.fromisoformat(got["last"]))
    return (f"The watch's passes fail: {got['count']} failed within {_span(got['within'])}, the first at {since}, the "
            f"last at {last}, and what they do does not happen. The last one said: {got.get('why') or 'nothing'}"
            + (f"\nWhere it failed:\n{got['trace']}" if got.get("trace") else ""))


def main_text(row) -> str:
    """What a person reads about an incident of a red main (core.mainline): open, its red checks and failing jobs;
    closed, its minutes red."""
    d = row.data
    said = f"({d.get('severity')}, main)"
    if row.closed is not None:
        return (f"Resolved: main of {d['repo']} is green again {said} at {str(d.get('green') or '')[:7] or 'its head'}"
                f", {d.get('red_min')} minutes after it went red at {_at(row.opened)}.")
    lines = [f"Incident: main of {d['repo']} is red {said} since {_at(row.opened)}."]
    for c in d.get("checks") or []:
        lines.append(f"- `{c['check']}` ended `{c['end']}` at {str(c['sha'])[:7]}"
                     + (", its failed jobs running again" if c.get("state") == "rerun" else "")
                     + (f": {c['url']}" if c.get("url") else "."))
        for j in c.get("jobs") or []:
            steps = f" at step {', '.join(f'`{s}`' for s in j['steps'])}" if j.get("steps") else ""
            lines.append(f"  - `{j['job']}`{' ' + j['ended'] if j.get('ended') else ''}{steps}"
                         + (f": {' / '.join(j['lines'])}" if j.get("lines") else ""))
    lines.append(f"A change red in the same checks waits for main. Set the metadata `{mainline.FIXES}` to {d['repo']} "
                 "on the issue that fixes it.")
    return "\n".join(lines)


def slow_text(slow: dict) -> str:
    """What a person reads about passes longer than the watch's cadence (core.passes `slow`)."""
    since = _at(datetime.fromisoformat(slow["since"]))
    took = f": the last took {round(slow['seconds'])} seconds" if slow.get("seconds") else ""
    every = f" of {slow['every']} seconds" if slow.get("every") else ""
    steps = ", ".join(f"{name} {s:g} s" for name, s in slow.get("steps") or [])
    return (f"The watch's passes have taken longer than their cadence{every} since {since}{took}."
            + (f" Its slowest steps: {steps}." if steps else "")
            + " Give a slow step a cadence of its own in schedule.yml, or lengthen the watch's.")


# --- the scheduler's beat (the module docstring, schedule.silent) ---------------------------------------------------
def _is_watch(job: Job) -> bool:
    return job.run.split()[:2] == ["mand", "watch"]


def _newest(last: dict, jobs: Sequence[Job]) -> datetime | None:
    """The scheduler's last start: the newest of its jobs' (any not outside it), as their marks keep them."""
    inside = {j.name for j in jobs if not j.outside}
    return max((r.started for name, r in last.items() if name in inside), default=None)


def _beat(ledger: Ledger, jobs: Sequence[Job], now: datetime,
          last: dict | None = None) -> tuple[datetime, tuple[datetime, datetime | None] | None] | None:
    """The scheduler's beat as a reading at `now` finds it, read and never written: (its newest start, its last gap as
    (since, resumed) while that can still change a notice, with resumed None while the gap is open, else None). None
    when no job of the scheduler's has run."""
    theirs = [j for j in jobs if j.run and not j.outside and not _is_watch(j)]
    newest = _newest(job_runs(ledger) if last is None else last, jobs) if theirs else None
    if newest is None:
        return None
    before = gap = None
    try:
        kept = json.loads(ledger.marks(BEAT).get(BEAT) or "{}")
        before = datetime.fromisoformat(kept["beat"])
        g = kept["gap"]
        gap = (datetime.fromisoformat(g["since"]), datetime.fromisoformat(g["resumed"]) if g.get("resumed") else None)
    except (ValueError, TypeError, KeyError, AttributeError):
        pass                                    # none kept yet, or no gap: read on from what there is
    at = newest if before is None else max(newest, before)
    if gap is not None and gap[1] is not None and at - gap[1] >= 2 * limits_of(jobs).silent:
        gap = None                              # the scheduler ran this long after it: each job that gets its chance
                                                # within the limit has had it, or missed a time after the gap
    if gap is not None and gap[1] is None and newest > before:
        gap = (gap[0], newest)                  # open, and this reading sees a start after it: it closes here
    # this reading finds no start for longer than twice the shortest cadence: a gap opens, never from the jump between
    # two readings (on 2026-11-14 two readings in a row saw 22:03:00 and 22:05:01 while a job started every minute).
    # One late run, or one skipped, is none. A gap that opens while the last is kept is one with it: the jobs of the
    # last may not have had their chance in between.
    if now - newest > 2 * timedelta(seconds=min(seconds(j.every) for j in theirs)) and (gap is None or
                                                                                        gap[1] is not None):
        gap = (newest if gap is None else gap[0], None)
    return at, gap


def beat(ledger: Ledger, jobs: Sequence[Job], now: datetime) -> None:
    """Keep the mark `BEAT` as `_beat` reads it at `now`, written only when it changed: the watch and `mand health
    --push` read the same runs, so both keep the same."""
    got = _beat(ledger, jobs, now)
    if got is None:
        return
    at, gap = got
    value: dict = {"beat": at.isoformat()}
    if gap is not None:
        value["gap"] = {"since": gap[0].isoformat()}
        if gap[1] is not None:
            value["gap"]["resumed"] = gap[1].isoformat()
    raw = _value(value)
    if ledger.marks(BEAT).get(BEAT) != raw:
        ledger.set_mark(BEAT, raw)


def _silent_from(job: Job, ran: datetime, due: datetime, gap: tuple[datetime, datetime] | None,
                 silent: timedelta, tz) -> datetime | None:
    """Since when a late job's silence counts: `ran`, the due time of its last run, or the end of the scheduler's last
    gap when its silence began inside it and the scheduler runs it again within `silent` of that end. None when that
    gap is its whole silence so far: `due`, the time it missed, is at or before the gap's end. A job whose next due time
    after the gap is further away than `silent` (a daily run the gap took) counts from `ran`: told on its own. While the
    gap is open, its end so far is the scheduler's last start (`notices`)."""
    if gap is None or job.outside:
        return ran
    since, resumed = gap
    if not last_due(job, since, tz) <= ran < last_due(job, resumed, tz):
        return ran                              # no due time of its own in the gap, or one before it: its own silence
    if last_due(job, resumed + silent, tz) <= resumed:
        return ran                              # the scheduler will not run it again soon
    return None if due <= resumed else resumed


# --- a pass ---------------------------------------------------------------------------------------------------------
def run(chats: Sequence, conf: Settings, policy: PolicySet, ledger: Ledger, now: datetime, on: bool,
        jobs: Sequence[Job] = ()) -> Result:
    """Push each notice that holds now to each chat, once, as the rules say. `on`: the caller's own writes (from the
    watch, every write of the board, outside the watch week); off, nothing is pushed and no notice's mark is kept.
    `jobs`: the schedule, so the pass also tells a silent job; every pass gives the same, as a mark of a notice the pass
    does not find goes. The scheduler's beat is kept first, with `on` or without it (the module docstring)."""
    res = Result()
    if not chats:
        return res
    beat(ledger, jobs, now)                         # a reading of the scheduler, not a notice: kept in the watch week
    if not on:
        return res
    job_said.sweep(ledger, now)                     # what a job last said eight days ago is no notice any more
    found = notices(conf, policy, ledger, now, jobs)
    ends = quiet_now(conf, policy, now)
    theirs, unread = own_quiet(policy, ledger, now, {n.to for n in found if n.kind == "ask" and n.to})
    if unread:
        res.failed.append(unread)
    names = {c.name for c in chats}
    for name in ledger.marks(MARK):
        chat = name.removeprefix(MARK).split(":", 1)[0]
        if chat not in names:
            ledger.set_mark(name, None)         # a chat no longer named: its marks go with it
    for chat in chats:
        marks = ledger.marks(f"{MARK}{chat.name}:")
        keys = {f"{MARK}{chat.name}:{n.key}" for n in found}
        for name in marks.keys() - keys:        # its fact no longer holds: nobody needs it now
            ledger.set_mark(name, None)
        for n in found:
            own = theirs.get(n.to) if n.kind == "ask" and n.to else None    # the person's own hours hold their ask
            until = max((e for e in (ends, own) if e is not None), default=None)    # both: the later end
            if not _one(chat, n, marks.get(f"{MARK}{chat.name}:{n.key}"), conf, ledger, now, until, res):
                break                           # its writes are off, or it gave no answer: nothing more to it
    return res


def _one(chat, n: Notice, raw: str | None, conf: Settings, ledger: Ledger, now: datetime, ends: datetime | None,
         res: Result) -> bool:
    """Push, hold or keep one notice for one chat. False when the chat's writes are off, or it gave no answer."""
    name = f"{MARK}{chat.name}:{n.key}"
    try:
        mark = json.loads(raw) if raw else None
    except ValueError:
        mark = None
    if mark is not None and mark.get("state") == "held":
        return True                             # decided already: once
    if mark is not None and mark.get("state") == "pushed":
        every, at = mark.get("every_h"), datetime.fromisoformat(mark["at"])
        if n.at is None:                        # a fact that stands (a silent watch, a failing job): once, or again
            if not every or now - at < timedelta(hours=float(every)):      # each `every_h` while it still stands, as
                return True                     # tools/clock_watch.py told a stopped clock again while it stayed down
        elif n.at <= datetime.fromisoformat(mark.get("said") or mark["at"]) or \
                (every and now - at < timedelta(hours=float(every))):
            return True                         # pushed already: once, or once per `every_h` while it is said again
        mark = None                             # still standing or said again, after its rule's spell: decided as new
    rule = decide(n, conf.rules, conf.other_every_h) if mark is None else \
        Rule(mark.get("rule") or OTHER, "push", mark.get("why") or "", quiet=mark.get("quiet", True),
             every_h=mark.get("every_h"))
    base = {"kind": n.kind, "text": n.text[:300], "ref": n.ref, "rule": rule.id, "why": rule.why, "quiet": rule.quiet}
    if n.to:
        base["to"] = n.to
    if rule.every_h:
        base["every_h"] = rule.every_h
    if rule.route == "hold":
        ledger.set_mark(name, _value({**base, "state": "held", "at": now.isoformat()}))
        res.held.append(f"{chat.name}: {n.key}")
        return True
    if ends is not None and rule.quiet:
        if mark is None or mark.get("state") != "quiet" or mark.get("until") != ends.isoformat():   # or hours changed
            since = mark.get("at") if mark is not None and mark.get("state") == "quiet" else None
            ledger.set_mark(name, _value({**base, "state": "quiet", "at": since or now.isoformat(),
                                          "until": ends.isoformat()}))
        res.held.append(f"{chat.name}: {n.key}")
        return True
    try:
        chat.push(n)
    except (WritesOff, NotImplementedError):
        return False
    except Exception as err:  # noqa: BLE001 - a push the chat did not take is tried again on the next pass
        tries = int((mark or {}).get("tries") or 0) + 1
        ledger.set_mark(name, _value({**base, "state": "failed", "at": (mark or {}).get("at") or now.isoformat(),
                                      "last": now.isoformat(), "tries": tries, "error": str(err)[:300]}))
        res.failed.append(f"notify {chat.name}: {n.key}: {err}")
        return not isinstance(err, NoAnswer)
    pushed = {**base, "state": "pushed", "at": now.isoformat()}
    if n.at is not None:                        # the said time it pushed for: one said after the pass's own clock
        pushed["said"] = n.at.isoformat()       # is not said again (alert_policy.py `decide` kept the moment it was said)
    ledger.set_mark(name, _value(pushed))
    res.pushed.append(f"{chat.name}: {n.key}")
    return True


def _value(d: dict) -> str:
    return json.dumps(d, sort_keys=True)


def failed(ledger: Ledger) -> list[dict]:
    """The notices a chat did not take, still to push, oldest first: for core.health."""
    out = []
    for name, raw in ledger.marks(MARK).items():
        try:
            mark = json.loads(raw)
        except ValueError:
            continue
        if isinstance(mark, dict) and mark.get("state") == "failed":
            chat, key = name.removeprefix(MARK).split(":", 1)
            out.append({**mark, "chat": chat, "key": key})
    return sorted(out, key=lambda m: (str(m.get("at")), m["key"]))
