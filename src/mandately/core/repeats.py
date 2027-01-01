# SPDX-License-Identifier: BUSL-1.1
"""Repeats filed (STK-4544): a class that keeps coming back files one request on the team's board, with its evidence
from the ledger, and that one request stands for the class until the class is gone (STK-5238).

A finding row (core.health `keep`) opens a spell each time the watch's pass finds it again after it cleared, each one
a `findings.seen` transition. A repeat is counted per class (`class_of`, STK-5238): its cause, the part that failed,
`<path>[: <key>]` as an escape line names it (`escape_class`). Where the kind names what caused it, the spell's `seen`
transition carries it (core.health CAUSE: the rule that refused, for `refused`; the wait's state and limit, for `late`;
the repository and check, for `main`; the lifecycle.yml row that holds the work, for `machine_held`; the job, for
`failed_jobs`), and a spell kept before its kind gave one reads it from the ledger where it can (core.health
`cause_of`). A cause that names a path is
the class itself, so a finding, a fix by hand on it and an escape line of one part count as one; a doctor's sort that
names a part (core.heals CLASS) puts its spell there. A code or rules file with no key (lifecycle.yml `repeats.keyed`,
`keyless`) is no class: a whole file groups defects that share nothing (STK-5622: STK-5136 on `core/intake.py` came
back four times, each a new defect), so an escape line that names one counts nothing, the open requests of such a
file (STK-5303, STK-5358, STK-5512) take no more of them and close on their quiet days, and the writer of each such
line heard from then on is told once, on its issue (`_tell`, TOLD). Any other cause counts under its kind, and a kind
with none is one class. Before STK-5238 each kind other than `refused` and `late` was one cause: `machine_held` filed STK-4936 and
STK-5124 for two causes, with a third behind STK-5143, and `main` filed STK-4968 and STK-5232 for one. Before STK-5636
`failed_jobs` was one class too: STK-5258, filed on `lean-docker` and `liveness`, opened again for `follow-main` and
for `muse`, three jobs with three causes and none its fix. Within a class
each pass that opened spells counts once, and only when it found a subject not found before: one issue blocked twice
is one instance, two late issues are two (`times`); a subject that is its own cause, a job, is found anew each time,
so one job that failed twice is two. A spell counts only when nothing cleared it on its own: one a
heals.yml row cleared by rule (its last heal a core.heals `HEALING` transition with no `hand`, a heal whose act changed
nothing, `nothing`, left out as if it never came, STK-5745) is a heal working while it holds, and
one that cleared within its normal time a timer or a retry working (2026-12-03: of the nine requests the first pass
filed on 18 hours of findings, five were a timer, a heal, a retry or one subject found again, each working as
designed: STK-4738, STK-4740, STK-4741, STK-4743, STK-4744). A fix by hand counts, however soon it cleared: a role, an
agent or a person had to step in (on 2026-12-08 a host session's two fixes, STK-5216 and STK-5143, left no count). A
doctor's `wait` on a day, a person or open work (core.heals REAL) is a real wait, and does not count, nor does a spell
a role sorted as a person's piece (its last sort, `acted`: STK-5904 was filed on STK-5901's `refused` spell, the
Lander's rule waiting on a person, which the doctor sorted so 4 seconds after it counted, STK-5906); with the
`hand_fixes` source off, no fix by hand counts.
A heal holds while its finding row begins no spell within lifecycle.yml `repeats.hold_h` hours of the clear (core.metrics
`heal_holds`, the one definition `mand health`'s upkeep counts by too, STK-5764). One that came back is a time of its
heals.yml row's class, `heals.yml: <row>` (HEALED, an escape line's shape), not of its finding's (`_held`): in the 7
days to 2026-12-14 `idle_with_work`'s heal ran 23 times and its finding came back after 20, and `stale_waits` and
`own_item_waits` after about 1 in 4, while each counted as a heal working and filed nothing. It counts while its row's
heals held under the `heals_held` target over the last 7 days (the default pack's 90%), so its one request is filed,
or takes the time as a comment, through the filing below; a row at or above it, or with no heal in those days, leaves
its times out, saying so, and its request closes on its quiet days. Each one is a time (`times`): a heal that did not
hold failed again, whatever its subject. Without that target a heal counts as working, as before. A spell still open
never counts: it is judged once it ends, by how it ended, and one that never ends is not lost, as its finding goes to
the doctor and a person (STK-5906: before it one counted once it outlasted its floor, as STK-5901's did). One that
ended counts once it outlasted its normal time, at least `min_open_min` (STK-5211 was filed on two `said` spells
minutes old).

Each kind's and cause's normal time comes from its own history (STK-5011): the spells that began in the last `days`
days and cleared on their own (no heal, no escalation and no sort by hand before the clear), and of their lengths the
`normal.percentile`th, once there are `normal.spells` of them (the default pack's 90th of 5; `normal_times`). Below
that it has none, and each reader waits its own floor: here `min_open_min`, which stays the floor under a normal time
too (`floor`). The pass keeps every kind's on the ledger as the mark NORMAL (`keep_normal`), which core.heals reads for
the rows that wait for it (a heals.yml row's `after_min: normal`, and the row that reads `finding is other`, which
waits it at least its own `after_min`), and Overview reads beside each kind (STK-5035). One fixed time fitted no kind:
of the 33 kinds found from 2 to 6 December 2026, `said` cleared on its own 40 times in 40 within 28 hours and
`unreleased_work` 21 in 21 within 43 minutes, while `late` lasted up to 50 hours.
The levers (LEVERS, core.health's `control_*`: a `hold`, a shift and the other words on the control issue that stand)
never count: each is what a person or the rules chose, not something that went wrong. A product alert's finding
(core.health OPS) is Ops', whose incidents connection files its issue (STK-4665): it counts by the alert (its incident's
`key`, its cause), and its request is filed only while no incident of that alert is open, so a repeat never stands
beside the incident Ops works (`_incident_open`). An incident with no `key` is no alert's, and its spells never
count (`_alert`): a red main's (core.mainline `OF`) is counted under `main` by its repository and check already, and
before STK-5603 every red main in every repository counted as the one class `alerts`, so a red main of one
repository's pages and one of another's compiler test, two causes each fixed on its own, filed STK-5603. Nor does a
kind the rules'
`skip` names: one a team's board finds again by design, as a wait it set or work it holds open on purpose, where each
time is a slip on that work and not a defect of the rules (2026-12-04: of the twelve requests the first evening filed,
STK-4928 to STK-4939, three were such kinds, `late`, `held_admissions` and `finished_open`, each cancelled). A
request already open for a kind the rules then skip takes no more times, and its row still closes with it.
Once a class came back `times` times in the last `days` days (lifecycle.yml `repeats`, the default pack's 2 in 14: an
escape triage's two real instances), the pass files one request for it through the board's `file_issue`, in the
rules' `project` (the board connection's own without it), its kind of work `defect` in the playbooks' `kind` mark, in
the board status a request waits for its release in (the one that means core.selection's `backlog` state, so never
`todo`: STK-4757), its class in the playbooks' `signature` mark (`signature`: `repeat:<class>`, its row's id less the
round), so that two such requests for different classes, whose titles differ in that alone, are never likely twins
(core.twins `told_apart`, STK-4972). Its source's row (`sources`) is `findings` when a finding is among its spells. Intake then routes it as it routes any request a person
files: its filing check, its class and its release.

The request carries the evidence: each spell counted, with its finding row, its subject, when it was seen and when it
cleared, its attempts and each heal tried in it (a transition on the row whose rule is core.heals `HEALING`, one per
heal, as core.heals `healed` records it; the row's other moves, as `findings.verifying`, are no heal), and each spell
left out with why. A spell still open, left out, lists its row's `attempts` when more were tried than recorded.
It is filed with no cause: the agent of the role that drafts is woken to write it on the request, or to cancel a
one-off (`unsorted`, the part `cause` of its filing, core.intake). Until then a person's `release` of it does not take,
and for `update_h` hours no Inbox lists it (`sorting`). The cause is two sections (lifecycle.yml `repeats.sections`,
their headings and the words that ask for each): what the times share beyond themselves, and a check that fails on a
new time of the class. core.tools `_review` refuses a pass of its work while either is missing or holds only those
words, or while each item of the check names only issues the request lists (`unplanned`, STK-5744: 17 of the 31
requests closed in the week to 14 December 2026 opened again). A drain asks for no fix, so it needs neither.

On the ledger each request is a row of kind `repeat` (`repeat:<class>/<round>`, its `class` in its data), its round 1:
a class's request is never filed again. A row from before STK-5238 has no `class`, which its kind and cause give
(`row_class`). One with no cause, of a kind that gives one now, and a fix by hand's (its cause's kind) stand for each
class of that kind with no open row of its own (`_old`): while it is open each of their spells goes onto its request,
and nothing is filed beside it; once it closed, its close bounds what they count from (STK-4936's close, 2026-12-05,
for `landing.holds.none`; STK-5232 open for `main`; STK-5258 for `failed_jobs`, STK-5636). Its states:
- `shadow`: the board cannot file it now (its writes are off, or it files no issue), recorded once
  (`findings.repeat_would_file`); the first pass that can files it. A shadow whose kind came back fewer than `times`
  times in the window lapses (`lapsed`, `findings.repeat_lapsed`), and nothing is filed for it.
- `open`: its request is filed (`findings.repeat_filed`). The class files nothing new: each spell that begins later is
  added to that request as one comment, at most once every `update_h` hours (`findings.repeat_back`), all the spells
  since the last one in it. Its exit check (`_stand`): its request's work closing done is no proof the class is gone
  (19 requests of 5 to 8 December closed on their one instance). A done before the class read zero for
  lifecycle.yml `repeats.quiet_days` since it (`_quiet`) is refused, once for each close: the request moved back to
  the status it had (core.closing `_status_before`) with a comment, `findings.repeat_refused`, and the close's time
  kept (FIXED). Once the class read zero that long, Mandately closes the request itself (the board's `close_issue`).
- `closed` (`findings.repeat_closed`): its request closed on the board: Mandately's close, a cancel, a request from
  before STK-5238, a drain, a kind the rules skip now, or a board that cannot move it back. A class that comes back
  as often as files a request, `times` in `days` days since the close, then opens the same request again
  (`findings.repeat_reopened`), in the status a request waits for its release in, with the spells since its close as
  one comment: no new round. One time opened it before, and all 18 openings in the 16 days to 31 December 2026 were on
  one (the owner's word that day, on STK-4930). Only a time that ended and counts opens it, as a spell still open
  counts nothing however long it stood (`Spell.out`): a heals.yml row may still be working on it (its `escalate` takes
  it to the doctor and the owner). Once a fix by hand clears it, it counts; once a heal does, it never counts
  (2026-12-09: STK-4741, `slots`, opened again on a spell open 30 min while its heal row's wake stood, STK-5328). A
  drain of learnings files a new round, as before: its close resolved the learnings it named.

The control plane had no answer: its escapes were triaged by hand, a class seen twice filed by a person as a rule
row, and core.proposals files a rule change for asks alone. Nor had it one for a request held open until its class
was quiet: a request closed when its work landed (its cp/closing.py `anything_open`).
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from fnmatch import fnmatchcase

from mandately.adapters.base import PartlyFiled, offers
from mandately.core import heals, health, mainline, metrics, playbooks, reads, selection, starts, timeouts
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.metrics import FINDINGS
from mandately.core.policy import PolicySet
from mandately.core.proposals import _at, _times
from mandately.evidence import redact

KIND = "repeat"
NORMAL = f"{FINDINGS}normal"            # the mark: each kind's and cause's normal time, kept once a pass (`keep_normal`)
SHADOW, OPEN, CLOSED, LAPSED = "shadow", "open", "closed", "lapsed"
FILED, WOULD_FILE, BACK, ENDED, LAPSE, REOPENED, REFUSED = (
    f"{FINDINGS}repeat_{w}" for w in ("filed", "would_file", "back", "closed", "lapsed", "reopened", "refused"))
FIXED = "fixed"                         # a class row's data: when its request's work last closed done (`_stand`)
AGAIN = "again"                         # a class row's data: when its request last opened again (`unsorted`)
KEYLESS = "keyless"                     # a heard escape's `seen` data, its comment: it names a whole file (`heard`)
TOLD = f"{FINDINGS}escape_keyless"      # the rule of the one comment that tells its writer so (`_tell`)
TITLE = "A finding keeps coming back"   # how a repeat's request is titled, before its kind
HAND = "hand_fix"                       # a repeat's kind for the doctor's fixes by hand before STK-5238, its cause
#                                         "<kind> by <act>": its rows stand, and a fix by hand counts in its class now
ESCAPE, LEARNING = "escape", "learning"     # what a comment says, a spell on a finding row of its own (`heard`)
SOURCES = {HAND: "hand_fixes", ESCAPE: "escapes", LEARNING: "learnings"}   # a repeat's kind that counts under a
#                                         source of its own (`source_of`); any other is a kind of finding
HEARD = (ESCAPE, LEARNING)              # the spells `heard` keeps: closed as they open, never found by core.health
ESCAPE_LINE = re.compile(r"^[ \t*_]*escape class\s*:\s*(?P<says>.+)$", re.I | re.M)   # a line of the writer's own
#                                         that opens with it: never a `>` quote, nor a line in a fenced block (`heard`)
FENCED = re.compile(r"^[ \t]*```.*?^[ \t]*```", re.M | re.S)
PART = re.compile(r"->\s*`?(?:[\w-]+:(?=[\w.]))?((?:[\w.-]+/)*[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]{1,5})(?![\w/])`?"
                  r"(?:\s*:\s*`([^`\n]+)`|\s+`([^`\n]+)`|\s*:\s*([A-Za-z_][\w-]*(?:\.[\w-]+)+))?")   # `escape_class`
SAID = 300                              # the characters of a heard line kept on its spell, redacted
IMPACT = "impact"                       # the board metadata a request's class is read from (core.policy `impact_read`)
# What each source's request says, by lifecycle.yml `repeats.sources` row (`title`, `body`)
TITLES = {"findings": TITLE + ": {what}, {times} in {days} days",
          "escapes": "An escape keeps coming back: {cause}, {times} in {days} days",
          "learnings": "Write back the learnings on {issue}: {open} open"}
BODIES = {"findings": "The watch found {what} {n} in the last {days} days. Your rules file one request when a kind of "
                      "finding comes back {times} in {days} days for one cause (lifecycle.yml `repeats`).",
          "escapes": "Escape lines named `{cause}` {n} in the last {days} days. Your rules file one request when "
                     "one part comes back {times} in {days} days (lifecycle.yml `repeats`, `escapes`).",
          "learnings": "{open} learnings stand open on {issue} since the last request to write them back closed. Your "
                       "rules file one when {want} stand open (lifecycle.yml `repeats`, `learnings`)."}
LISTS = {"findings": "Each time it was found:", "escapes": "Each escape:", "learnings": "Each learning:"}
DOES = {"findings": "Fix what keeps causing it, or add a rule that heals it.",
        "escapes": "Add the rule row that stops it: a timer, an `unless`, a consent rule, a key name or a routing "
                   "entry.",
        "learnings": "Write each one back where it belongs, such as the AGENTS.md, skill or runbook it names. This "
                     "request names their comments, so its close resolves them."}
ADDED = "Added by Mandately from lifecycle.yml `repeats`."    # the last line of each comment it adds to a request
ISSUE = re.compile(r"\b[A-Z][A-Z0-9]*-[0-9]+\b")    # an issue's key, as a request names the times it lists
ITEM = re.compile(r"\n[ \t]*\n|\n(?=[ \t]*(?:[-*+]|[0-9]+[.)])[ \t])")    # where a section's next item starts
WORK = "defect"                         # the kind of work a repeat's request is filed as (playbooks.yml `kinds`)
LEVERS = tuple(k for k in health.KINDS if k.startswith("control_"))     # chosen, never counted (module doc)
HEALED = "heals.yml: "                  # the class of a heals.yml row whose heals do not hold, before its name (`_held`)
WEEK = 7                                # the days a row's heals are held to their target over, as `mand health` reads


@dataclass(frozen=True)
class Spell:
    """One time a finding was found, from the pass that saw it to the pass that found it no more."""
    row: str
    subject: str
    seen: datetime
    cleared: datetime | None
    attempts: int
    heals: tuple[Transition, ...] = field(default=())
    cause: str = ""                     # what caused it, where its kind names one (core.health CAUSE)
    kind: str = ""                      # its finding's kind
    acted: str = ""                     # it went on to a role or the digest (its rule), or how a role sorted it
#                                         last (core.heals SORTS)
    source: str = "findings"            # the row of lifecycle.yml `repeats.sources` it counts under
    said: str = ""                      # a fix by hand's or a heard comment's words, as its request lists them
    left: str = ""                      # why it never counts, known as it is read: an alert of no key (`_alert`)
    what: str = ""                      # what it found on its subject, where its kind says (core.health WHAT)

    def own(self) -> bool:
        """Did it clear on its own: cleared, with no heal, escalation or sort by hand before (`normal_times`)?"""
        return self.cleared is not None and not self.heals and not self.acted

    def heal(self) -> Transition | None:
        """The heal that cleared it: the last one tried in a spell that cleared, None when none did or that one changed
        nothing (as though no heal came, STK-5745). A heals.yml row's, or a fix by hand's (HAND_FIX in its data)."""
        last = self.heals[-1] if self.cleared is not None and self.heals else None
        return None if last is None or last.data.get(heals.NOTHING) else last

    def minutes(self, now: datetime) -> float:
        return ((self.cleared or now) - self.seen).total_seconds() / 60

    @property
    def cls(self) -> str:
        """The class it counts in (`class_of`)."""
        return class_of(self.kind, self.cause)

    def out(self, conf, normal: float | None = None, hands: bool = True) -> str:
        """Why it does not count as a time its class came back (module doc), in words; "" when it counts. `normal`:
        its kind's and cause's normal time, which a time within it does not outlast; `hands`: a fix by hand
        counts. One still open is judged once it ends (STK-5906)."""
        if self.left:
            return self.left
        if self.kind == ESCAPE and keyless(self.cause, conf):
            return f"its escape line names {self.cause} with no key"
        if self.source != "findings":
            return ""                           # a comment heard: one moment that always counts
        if self.cause.startswith(HEALED):
            return ""                           # a heal that did not hold, its row under its target (`_held`)
        if self.cleared is None:
            return "it is still open"           # its finding goes to the doctor and a person meanwhile (core.heals)
        if self.acted == "person":
            return "a role sorted it as a person's piece"   # a wait on a person, as a real wait's (STK-5906)
        last = self.heal()                      # a last heal that changed nothing: as though none came (STK-5745)
        if last is not None and not last.data.get(heals.HAND_FIX):
            return "a heal cleared it"
        if last is not None and not hands:
            return "a fix by hand cleared it"
        if last is not None:
            return f"its fix by hand was a real wait, on {last.data[heals.REAL]}" if last.data.get(heals.REAL) else ""
        took, least = int(self.minutes(self.cleared) // 1), floor(conf, normal)
        return "" if took >= least else f"it cleared on its own after {took} min, " + (
            f"within its normal time of {least} min" if least > conf["min_open_min"] else f"under the {least} that count")


def keyless(part: str, conf) -> bool:
    """Does `part` name a file lifecycle.yml `repeats.keyed` names, with no key after it? A whole code or rules file
    groups defects that share nothing (STK-5622: each of the 4 such requests not cancelled came back, against 4 of the
    10 that named a key), so an escape line on one counts nothing, and a doctor's sort names no class by it."""
    return bool(part) and ": " not in part and any(fnmatchcase(part, p) for p in conf.get("keyed") or ())


def floor(conf, normal: float | None) -> int:
    """The minutes a spell must outlast to count: its normal time, at least `min_open_min` (module doc)."""
    return max(int(conf["min_open_min"]), int(-(-(normal or 0) // 1)))


def spells(ledger: Ledger, since: datetime | None, skip: tuple[str, ...] = (), ops: bool = False,
           heard: str = "", ids: list[str] | None = None) -> dict[tuple[str, str], list[Spell]]:
    """The spells that began after `since`, by their finding's kind and cause, oldest first; the ones that do not count
    among them (`Spell.out`). Reads the finding rows changed since then alone, none of a kind in `skip` (the rules'
    `skip`) or a lever, nor Ops' (core.health OPS) unless `ops`: an alert's cause is its incident's `key`. `heard`: the
    spells of that kind of HEARD alone (`heard`), since `since` or ever. `ids`: the finding rows of those ids alone, of
    any kind (core.metrics `escapes`)."""
    out: dict[tuple[str, str], list[Spell]] = {}
    rows = {r.id: r for r in ledger.rows(kind="finding", since=since)} if ids is None else \
        {i: r for i in ids if (r := ledger.get(i)) is not None}
    if since is not None and not heard and ids is None:     # an open spell however old: it holds its class open
        rows.update({r.id: r for r in ledger.rows(kind="finding", open_only=True) if r.closed is None})
    for row in rows.values():
        kind = row.data.get("kind")
        if ids is None and (heard and kind != heard or not heard and kind in HEARD):
            continue                            # a comment heard is no finding, and the other way round
        if kind in (*LEVERS, *skip) or (kind in health.OPS and not ops):
            continue                            # a lever that stands, Ops', or one the rules skip
        found: list[dict] = []
        for t in sorted(ledger.transitions(row.id), key=lambda t: t.at):
            if t.rule == health.SEEN:
                found.append({"seen": t.at, "cleared": None, "heals": [], "acted": "",
                              "cause": str(t.data.get(health.CAUSE) or ""), "said": t.reason if heard else "",
                              "what": str(t.data.get(health.WHAT) or "")})
            elif found and found[-1]["cleared"] is None and t.rule == health.CLEARED:
                found[-1]["cleared"] = t.at
            elif found and found[-1]["cleared"] is None and t.rule == heals.HEALING:
                found[-1]["heals"].append(t)        # a heal tried in the spell, as it recorded itself
            elif found and found[-1]["cleared"] is None and t.rule in (heals.ESCALATED, heals.SORTED):
                found[-1]["acted"] = str(t.data.get("sort") or found[-1]["acted"] or t.rule)     # a sort's word last
                found[-1]["cause"] = str(t.data.get(heals.CLASS) or found[-1]["cause"])    # the class a sort named
        alert, left = _alert(row, ledger) if kind in health.OPS else ("", "")
        for f in found:
            if since is None or f["seen"] > since or f["cleared"] is None:
                tried = len(f["heals"]) if f["cleared"] else max(len(f["heals"]), int(row.data.get("attempts") or 0))
                cause = f["cause"] or alert or health.cause_of(kind, row.data.get("subject") or "", ledger, f["seen"])
                out.setdefault((kind, cause), []).append(Spell(
                    row.id, row.data.get("subject") or "", f["seen"], f["cleared"], tried, tuple(f["heals"]), cause,
                    kind, f["acted"], source_of(kind), f["said"], left if not f["cause"] else "", f["what"]))
    return {k: sorted(v, key=lambda s: (s.seen, s.row)) for k, v in out.items()}


def _alert(row: Row, ledger: Ledger) -> tuple[str, str]:
    """An alert's cause: its incident's `key` (core.incidents), so each firing of one alert counts as it coming back;
    and with no key, why its spells never count (module doc): a red main's incident (core.mainline `OF`) is counted
    under `main` by its repository and check, and any other keyless one names no alert (STK-5603)."""
    inc = ledger.get(str(row.data.get("subject") or ""))
    key = str(inc.data.get("key") or "") if inc is not None else ""
    if key:
        return key, ""
    if inc is not None and inc.data.get("of") == mainline.OF:
        return "", "a red main: counted under `main` by its repository and check"
    return "", "its incident names no alert `key`"


def _incident_open(cause: str, ledger: Ledger) -> bool:
    """Is an incident of the alert `cause` (its `key`) open: Ops works it, so no repeat is filed beside it. No key
    names no alert, so it matches no incident (a red main's has none, STK-5603)."""
    return bool(cause) and any(str(r.data.get("key") or "") == cause
                               for r in ledger.rows(kind="incident", open_only=True) if r.closed is None)


def normal_times(found: dict[tuple[str, str], list[Spell]], conf, since: datetime, now: datetime) -> dict:
    """Each kind's and cause's normal time over the spells in `found` that began after `since` (module doc):
    {kind: {cause: {"min": the minutes or None, "spells": how many began, "own": how many cleared on their own}}}.
    Nothing in it moves while no spell begins or ends, so a quiet pass keeps the mark as it was (`keep_normal`), and
    moves no screen (STK-5468: the longest spell, an open one's minutes, rewrote it on every pass)."""
    rule = conf.get("normal") or {}
    least, pct = int(rule.get("spells") or 5), int(rule.get("percentile") or 90)
    out: dict = {}
    for (kind, cause), mine in found.items():
        mine = [s for s in mine if s.seen > since]
        if not mine:
            continue
        own = sorted(s.minutes(now) for s in mine if s.own())       # its normal time: the nearest rank's
        out.setdefault(kind, {})[cause] = {"min": round(own[max(0, -(-pct * len(own) // 100) - 1)], 1)
                                           if len(own) >= least else None,
                                           "spells": len(mine), "own": len(own)}
    return out


def keep_normal(ledger: Ledger, times_: dict, now: datetime) -> None:
    """Keep this pass's normal times as the mark NORMAL, written only where they changed."""
    told = json.dumps({"kinds": times_}, sort_keys=True)
    kept = ledger.marks(NORMAL).get(NORMAL)
    if kept is None or json.dumps({"kinds": json.loads(kept).get("kinds")}, sort_keys=True) != told:
        ledger.set_mark(NORMAL, json.dumps({"at": now.isoformat(), "kinds": times_}, sort_keys=True))


def normals(ledger: Ledger) -> dict:
    """The normal times the last pass kept (`normal_times`), {} before the first."""
    kept = ledger.marks(NORMAL).get(NORMAL)
    return (json.loads(kept).get("kinds") or {}) if kept else {}


def normal_of(ledger: Ledger, kind: str, cause: str = "", kept: dict | None = None) -> float | None:
    """The normal time of `kind` for `cause` the last pass kept, in minutes; None while it has too little history."""
    got = ((normals(ledger) if kept is None else kept).get(kind) or {}).get(cause) or {}
    return got.get("min")


def waits(r, policy: PolicySet, ledger: Ledger, kind: str, cause: str) -> float:
    """The minutes a heals.yml row that waits for the normal time (core.policy Reaction `normal`) waits on a finding
    of `kind` for `cause`: its normal time, at least the row's `after_min`, or `min_open_min` for a row with none."""
    least = r.after_min or float((policy.repeats or {}).get("min_open_min") or 0)
    return max(least, normal_of(ledger, kind, cause) or 0)


def stood(kind: str, cause: str, since: datetime, now: datetime, ledger: Ledger) -> str:
    """How long a finding has stood against its normal time, in words: "3 h, past its normal time of 41 min", or
    "63 min, within its normal time of 18 h" for one a row escalated sooner, as its heal did not hold (STK-5035)."""
    n, took = normal_of(ledger, kind, cause), (now - since).total_seconds() / 60
    return span(took) + (f", {'past' if took > n else 'within'} its normal time of {span(n)}" if n is not None else
                         ", with too little history for a normal time")


def span(minutes: float) -> str:
    return f"{int(minutes)} min" if minutes < 90 else f"{minutes / 60:.1f} h".replace(".0 h", " h")


def times(found: list[Spell]) -> int:
    """How many times the spells came back: each pass that opened one counts once, and only when it found something
    not found before (the kind as a whole, with no subject, is found anew each time, and so is a subject that is its
    own cause, a job of `failed_jobs`: each time it failed again is a time, as each red run of `main` is, and so is
    each heal of a row that did not hold, HEALED)."""
    n, known = 0, set()
    for at in sorted({s.seen for s in found}):
        mine = {s.subject for s in found if s.seen == at}
        anew = any(s.cause == s.subject or s.cause.startswith(HEALED) for s in found if s.seen == at)
        n, known = n + bool(mine - known or "" in mine or anew), known | mine
    return n


def class_of(kind: str, cause: str) -> str:
    """The class a spell counts in (module doc): its cause where that names a part, a path (an escape line's, a part
    a detector or a sort names: `.mandately/lifecycle.yml: request.states.built`, or a heals.yml row whose heals do
    not hold, `heals.yml: idle_with_work`), so findings, fixes by hand and escapes of one part count as one; else its kind, and the cause after it (`refused:command.release`, as a
    request's signature named it before STK-5238; `failed_jobs:liveness`, a job's); a product alert's by its kind
    always."""
    if cause and (kind in HEARD or cause.startswith(HEALED) or "/" in cause and kind not in health.OPS):
        return cause
    return f"{kind}:{cause}" if cause else kind


def row_class(row: Row) -> str:
    """The class a repeat's row stands for: its `class`, else (a row from before STK-5238) its kind and cause."""
    return str(row.data.get("class") or class_of(row.data["kind"], row.data.get("cause") or ""))


def held_quiet(ledger: Ledger) -> dict[str, Row]:
    """The requests held open for their class's quiet days, by issue key: an `open` row's request whose work closed
    done (FIXED), refused, which `_stand` closes once the class reads zero for `quiet_days`. Nothing else closes them,
    so core.health reads none as stuck (STK-5240: STK-5303 found `stuck` from 12-09 while it waited out its 7 days),
    core.selection `lineage_wait` frees its slot and core.checks `dead` reads its wait as Mandately's (STK-5425). The
    rows are read as the store holds them (core.reads `peek`): each lineage_wait reads them."""
    return {str(r.data["issue"]).upper(): r for r in reads.peek(ledger, KIND)
            if r.state == OPEN and r.data.get(FIXED) and r.data.get("issue")}


def signature(kind: str, cause: str = "") -> str:
    """What a repeat's request carries in the `signature` mark: `repeat:<class>` (`class_of`)."""
    return f"{KIND}:{class_of(kind, cause)}"


def name(kind: str, cause: str, code: bool = False) -> str:
    """A repeat's kind and cause in words, such as "refused (command.release)"; `code`: the kind as code."""
    return (f"`{kind}`" if code else kind) + (f" ({cause})" if cause else "")


def source_of(kind: str) -> str:
    """The row of lifecycle.yml `repeats.sources` a repeat's kind counts under: `findings` for a kind of finding."""
    return SOURCES.get(kind, "findings")


def run(board, policy: PolicySet, ledger: Ledger, now: datetime, writes: bool) -> list[str]:
    """File a request for each class back `times` times in `days` days, by its source's row (lifecycle.yml
    `repeats.sources`), add later spells to it, hold it open until its class is quiet, and open it again when the class
    comes back (module doc). What the board did not take, as "<what>: <why>", tried again on the next pass."""
    conf = policy.repeats
    if not conf:
        return []
    srcs = policy.repeat_sources
    cutoff = {n: (now - timedelta(days=r.days)) if r.days else None for n, r in srcs.items()}
    latest: dict[str, Row] = {}
    for r in ledger.rows(kind=KIND):
        if r.data["round"] > getattr(latest.get(row_class(r)), "data", {}).get("round", 0):
            latest[row_class(r)] = r
    told = [datetime.fromisoformat(r.data["told"]) for r in latest.values() if r.state == OPEN and r.data.get("told")]
    days = now - timedelta(days=conf["days"])       # a closed row's close filters what counts, and widens no read
    every = spells(ledger, min([days, *told]), ops=True)        # one read: the normal times, then the counts
    normal = normal_times(every, conf, days, now)
    keep_normal(ledger, normal, now)
    skip = tuple(conf.get("skip") or ())
    back = _held(every, conf, now)
    found: dict[str, list[Spell]] = {}
    for (kind, _), mine in every.items():
        if kind not in skip:
            for s in mine:
                s = back.get((s.row, s.seen), s)
                found.setdefault(s.cls, []).append(s)
    for kind in HEARD:                          # the comments `heard` kept: an `open` row reads them since its close
        name_ = SOURCES[kind]
        if name_ in srcs:
            since = cutoff[name_]
            for mine in spells(ledger, min([since, *told]) if since else None, heard=kind).values():
                for s in mine:
                    found.setdefault(s.cls, []).append(s)
    stands, bound = _old(latest)
    for cls in [c for c in found if getattr(latest.get(c), "state", None) != OPEN]:
        to = next((stands[s.kind] for s in found[cls] if s.kind in stands), None)
        if to is not None:                      # a row from before STK-5238 that stands for it (`_old`)
            found.setdefault(row_class(to), []).extend(found.pop(cls))
    hands = srcs.get("hand_fixes") is not None and srcs["hand_fixes"].times >= 1
    can = writes and board is not None and offers(board, "issues")
    failed: list[str] = _tell(board, ledger, cutoff.get(SOURCES[ESCAPE]) or days, now) if can else []
    for cls in sorted(set(found) | set(latest)):
        row, mine = latest.get(cls), sorted(found.get(cls, []), key=lambda s: (s.seen, s.row))
        src = srcs.get(_source(mine, row))
        counts = [s for s in mine if not s.out(conf, normal_of(ledger, s.kind, s.cause, kept=normal), hands)]
        if row is not None and row.state in (OPEN, CLOSED) and row.data.get("issue") and \
                not (row.state == CLOSED and src is not None and src.files == "drain"):
            failed += _stand(row, mine, counts, src, board, policy, ledger, now, can)
            continue
        if src is None or src.times < 1:
            continue                            # its source is off: it files nothing (module doc)
        after = max([datetime.fromisoformat(a) for a in [row.data.get("after") if row is not None else None] if a] +
                    [bound[s.kind] for s in mine if s.kind in bound], default=None)
        since = cutoff.get(src.name)
        window = [s for s in mine if (since is None or s.seen > since) and (after is None or s.seen > after)]
        counted = [s for s in window if s in counts]
        lead = next((s for s in [*counted, *mine] if s.source == "findings"), ([*counted, *mine] or [None])[0])
        if lead is None and row is None:
            continue
        key = (lead.kind, lead.cause) if lead is not None else (row.data["kind"], row.data.get("cause") or "")
        what = name(*key)
        if row is not None and row.state == SHADOW and times(counted) < src.times:
            _move(row, LAPSED, now, ledger, LAPSE, f"Found {what} {_times(times(counted))} in {_window(src)}, under "
                  f"the {src.times} that file a request. Nothing was filed.")
        elif key[0] in health.OPS and _incident_open(key[1], ledger):
            continue                            # Ops works the alert now: its incident is the issue (module doc)
        elif times(counted) >= src.times and (row is None or row.closed is not None or can):
            if row is None or row.closed is not None:
                nxt = row.data["round"] + 1 if row is not None else 1
                row = Row(id=f"{KIND}:{cls}/{nxt}", kind=KIND, state="", opened=now, updated=now,
                          data={"class": cls, "kind": key[0], "round": nxt, "after": after and after.isoformat(),
                                **({"cause": key[1]} if key[1] else {})})
            if can:
                failed += _file(row, key, window, counted, board, policy, ledger, now, normal_of(ledger, *key, kept=normal),
                                lambda s: s.out(conf, normal_of(ledger, s.kind, s.cause, kept=normal), hands))
            else:
                _move(row, SHADOW, now, ledger, WOULD_FILE, f"Would file the request "
                      f"\"{title(key, counted, src)}\". Nothing was filed: the board's writes are off, or it cannot "
                      "file an issue.")
    return failed


def _held(every: dict[tuple[str, str], list[Spell]], conf, now: datetime) -> dict[tuple[str, datetime], Spell]:
    """Each spell in `every` a heals.yml row's heal cleared and whose finding came back within `hold_h` (core.metrics
    `heal_holds`), by its row and when it was seen, as a time of its row's class (HEALED): one that counts while the row
    held under its `heals_held` target over the last WEEK days, else left out with why (module doc). None without that
    target, or for a heal that names no row."""
    target = (conf.get("targets") or {}).get("heals_held")
    if not target:
        return {}
    by_row: dict[str, list[Spell]] = {}
    for s in (s for mine in every.values() for s in mine):
        by_row.setdefault(s.row, []).append(s)
    holds = [h for h in metrics.heal_holds(by_row, timedelta(hours=conf.get("hold_h") or 24), now)
             if h[1] != metrics.UNNAMED]
    week = Counter((row, how) for s, row, how in holds if s.cleared > now - timedelta(days=WEEK))
    out = {}
    for s, row, _ in (h for h in holds if h[2] == "back"):
        share = metrics._per(week[row, "held"], week[row, "held"] + week[row, "back"])
        out[(s.row, s.seen)] = replace(s, cause=HEALED + row, left=(
            f"its heals.yml row `{row}` cleared nothing that could come back in the last {WEEK} days" if share is None
            else "" if not metrics.within(target, share) else
            f"its heals.yml row `{row}` held {share:.0%} of its heals over the last {WEEK} days, within its target"))
    return out


def _old(latest: dict[str, Row]) -> tuple[dict[str, Row], dict[str, datetime]]:
    """The rows from before STK-5238 that stand for classes they do not name (module doc), by the kind of finding
    each stands for: one with no cause its own kind, a fix by hand's its cause's kind. The open one of each kind, and
    the latest close of the closed ones."""
    stands: dict[str, Row] = {}
    bound: dict[str, datetime] = {}
    for r in latest.values():
        cause = str(r.data.get("cause") or "")
        kind = cause.split(" by ", 1)[0] if r.data["kind"] == HAND else "" if cause else r.data["kind"]
        if r.data.get("class") or not kind or not r.data.get("issue"):
            continue
        if r.state == OPEN:
            stands[kind] = r
        elif r.state == CLOSED and r.data.get("after"):
            at = datetime.fromisoformat(r.data["after"])
            bound[kind] = max(bound.get(kind, at), at)
    return stands, bound


def _source(mine: list[Spell], row: Row | None) -> str:
    """The row of lifecycle.yml `repeats.sources` a class files by: `findings` when a finding is among its spells,
    else its spells', else its row's kind's (`source_of`)."""
    got = {s.source for s in mine}
    return "findings" if "findings" in got else next(iter(got)) if got else \
        source_of(row.data["kind"]) if row is not None else "findings"


def _stand(row: Row, mine: list[Spell], counts: list[Spell], src, board, policy: PolicySet, ledger: Ledger,
           now: datetime, can: bool) -> list[str]:
    """The one standing request of a class (module doc): each later time added to it as a comment; a close done
    before its class was quiet refused, its request moved back; once its work closed done and the class read zero
    for `quiet_days` since, the request closed; and a class that comes back after its close opens it again."""
    issue, conf = row.data["issue"], policy.repeats
    req = ledger.get(f"board:{issue}")
    since = datetime.fromisoformat(row.data["after"] if row.state == CLOSED else row.data["told"])
    if row.state == CLOSED:                         # it opens again at the bar that files one (`src`), never on less
        since = max(since, now - timedelta(days=(src.days if src is not None else None) or conf["days"]))
    new = [s for s in counts if s.seen > since]     # each ended: a heal may yet clear one still open (`Spell.out`)
    if row.state == CLOSED:
        return _reopen(row, new, board, policy, ledger, now) if can and src is not None and \
            times(new) >= src.times >= 1 else []
    if req is not None and req.closed is not None:
        return _closed(row, req, mine, counts, board, policy, ledger, now, can,
                       src is not None and src.files == "drain" or row.data["kind"] in (conf.get("skip") or ()))
    if new and can and src is not None and src.times >= 1 and \
            now - datetime.fromisoformat(row.data["told_at"]) >= timedelta(hours=conf["update_h"]):
        return _back(row, new, board, ledger, now)
    if row.data.get(FIXED) and can and not _quiet(row, mine, counts, conf, now):
        try:
            board.close_issue(issue)
        except Exception as err:  # noqa: BLE001 - tried again on the next pass
            return [f"{issue}, whose class is quiet: {err}"]
        row.data["after"] = now.isoformat()
        _move(row, CLOSED, now, ledger, ENDED, f"Closed {issue}: {name(row_class(row), '')} read zero for "
              f"{conf['quiet_days']} days since its work closed. It opens again if the class comes back.")
    return []


def _quiet(row: Row, mine: list[Spell], counts: list[Spell], conf, now: datetime) -> str:
    """Why the class of `row` is not quiet yet, in words; "" once it read zero for lifecycle.yml
    `repeats.quiet_days` since its request's work last closed done (FIXED): nothing of it open now, and no time it came
    back that ended later than that many days ago."""
    if any(s.cleared is None for s in mine):
        return "it is found now"
    fixed = datetime.fromisoformat(row.data[FIXED])
    since = max([fixed, *(s.cleared for s in counts if s.cleared is not None and s.cleared > fixed)])
    left = since + timedelta(days=conf["quiet_days"]) - now
    return "" if left <= timedelta(0) else \
        f"it read zero for {span((now - since).total_seconds() / 60)} of the {conf['quiet_days']} days that close it"


def _closed(row: Row, req: Row, mine: list[Spell], counts: list[Spell], board, policy: PolicySet, ledger: Ledger,
            now: datetime, can: bool, stands: bool) -> list[str]:
    """A class's request closed on the board (module doc): a cancel, a request from before STK-5238, one whose close
    `stands` (a drain, whose close resolves its learnings, or a kind the rules skip now) or a board that cannot move
    it back closes the row; a done before its class was quiet is refused, the request moved back to the
    status it had, once for each close, and the time its work closed kept (FIXED)."""
    from mandately.core import closing          # it reads core.dispatch, which reaches this module: read at the call
    issue, conf = row.data["issue"], policy.repeats
    done = req.outcome == closing.done_state(req, policy)
    if done and row.data.get("class") and can and not stands:
        row.data[FIXED] = req.closed.isoformat()
        why = _quiet(row, mine, counts, conf, now)
        t = closing.closed_by(req, policy, ledger)
        status = closing._status_before(req, t, policy, ledger) if t is not None else None
        event = f"{row.id}#{REFUSED}@{req.closed.isoformat()}"
        if why and status is not None and not any(x.event == event for x in ledger.transitions(row.id)):
            try:
                board.move_issue(issue, status)
                board.comment(issue, f"Not closed: {why}. This request stands for its class, "
                                     f"{name(row_class(row), '', code=True)}, and closes once nothing of it is found "
                                     f"for {conf['quiet_days']} days since its work closed; Mandately closes it then. "
                                     f"Cancel it to end it now.\n\n{ADDED}")
            except Exception as err:  # noqa: BLE001 - tried again on the next pass
                return [f"{issue}, closed before its class was quiet: {err}"]
            ledger.put(row)
            ledger.record(Transition(row.id, now, OPEN, health.BOT.id, health.BOT.type, from_state=OPEN, event=event,
                                     rule=REFUSED, reason=f"{issue} closed while {why}. Moved back to `{status}`."))
            return []
        if why and status is not None:
            return []                           # refused once already: the board's move back is on its way
    row.data["after"] = req.closed.isoformat()
    _move(row, CLOSED, now, ledger, ENDED, f"{issue} closed. It opens again if "
          f"{name(row_class(row), '')} comes back.", closed=req.closed)
    return []


def _reopen(row: Row, new: list[Spell], board, policy: PolicySet, ledger: Ledger, now: datetime) -> list[str]:
    """Open a class's request again, in the board status a request waits for its release in, with the times it came
    back since its close as one comment: no second request is filed (module doc). The comment wakes the agent that
    planned it (`planner`), whose move the new times are, and a run of it is expected there (core.starts): a request
    that held its slot holds it again, and nothing else wakes anyone on it (STK-5802: STK-5136, opened again at 08:01Z
    and 19:09Z on 2026-12-09 and 13:42Z on 12-10 with a comment that mentioned no one, was found by `slots` within a
    minute each time, and its wake was the Conductor's only word of it). The control plane had no answer: it filed no
    repeats (module doc)."""
    issue = row.data["issue"]
    wait, req = selection._filed(policy), ledger.get(f"board:{issue}")
    who = planner(req) if offers(board, "runs") else None
    said = f"{name(row_class(row), '', code=True)} came back {_times(times(new))} since this request closed, so it " \
           f"is open again:\n{_list(new)}\n\n"
    try:
        board.move_issue(issue, timeouts.status_of(policy, "request", wait) or wait)
        if who is None:
            board.comment(issue, f"{said}{ADDED}")
        else:
            board.wake(issue, who.id, f"{said}You planned it: plan these times onto it. Its fix did not hold, so its "
                                      f"class still has work. {ADDED}")
    except Exception as err:  # noqa: BLE001 - tried again on the next pass
        return [f"{issue}, whose class came back: {err}"]
    if who is not None and req is not None:
        starts.expect(req, who, "mention", now, f"{row.id}#{REOPENED}@{now.isoformat()}", ledger)
    row.closed = row.outcome = None
    row.data.pop(FIXED, None)
    row.data.update({AGAIN: now.isoformat()}, told=new[-1].seen.isoformat(), told_at=now.isoformat(),
                    rows=sorted({*row.data.get("rows", []), *(s.row for s in new)}))
    _move(row, OPEN, now, ledger, REOPENED, f"Opened {issue} again: {name(row_class(row), '')} came back "
          f"{_times(times(new))} since it closed.")
    return []


def planner(req: Row | None) -> Actor | None:
    """The agent that planned request `req` (the plan handoff, core.reactions `_assign`), else the agent it is assigned
    to on the board; None for neither."""
    got = (req.data.get("planning") or {}) if req is not None else {}
    if got.get("agent"):
        return Actor(str(got["agent"]), str(got.get("name") or got["agent"]), "agent")
    if req is not None and req.data.get("assignee_type") == "agent" and req.data.get("assignee"):
        return Actor(str(req.data["assignee"]), str(req.data["assignee"]), "agent")
    return None


def heard(e, policy: PolicySet, ledger: Ledger) -> str | None:
    """Keep what a comment the watch's pass recorded says, as a spell of its own (module doc), when the rules count
    it (lifecycle.yml `repeats.sources`): a line of the writer's own that opens `Escape class:` (ESCAPE_LINE, never a
    `>` quote of another comment or a line in a fenced block) is an `escape` spell on the issue it was written on, the
    part it names the cause (`escape_class`), and one that names no part keeps nothing; a comment of a person or an
    agent on the `learnings` row's issue, under no other, is a `learning` spell of its own. Each is a finding row's
    `seen` and `cleared` at once, so no pass finds it and no heal reads it: core.repeats counts it. A read of the
    comment's text, by its binding words (AGENTS.md rule 5). Returns the spell's row id, or None."""
    srcs = policy.repeat_sources
    if e.kind != "issue.comment" or getattr(e.actor, "type", "") == "bot":
        return None
    text = str(e.data.get("text") or "")
    learn = srcs.get("learnings")
    if learn is not None and learn.times >= 1 and e.ref.upper() == learn.issue and not e.data.get("reply_to"):
        first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
        return _keep(LEARNING, e.id, "", first, e, ledger)
    m = ESCAPE_LINE.search(FENCED.sub("", text)) if "escapes" in srcs and srcs["escapes"].times >= 1 else None
    part = escape_class(m["says"]) if m is not None else ""
    if part:                                    # a line that names no part files nothing (`escape_class`)
        return _keep(ESCAPE, f"board:{e.ref.upper()}", part, m.group(0).strip(), e, ledger,
                     keyless(part, policy.repeats))
    return None


def _tell(board, ledger: Ledger, since: datetime, now: datetime) -> list[str]:
    """Tell the writer of each escape line heard since `since` that names a whole file (KEYLESS), once, on the issue it
    was written on: it counts nothing, and what to add. What the board did not take is told on the next pass."""
    failed = []
    for row in ledger.rows(kind="finding", since=since):
        if row.data.get("kind") != ESCAPE:
            continue
        ts = list(ledger.transitions(row.id))
        told = {t.event for t in ts if t.rule == TOLD}
        for t in [t for t in ts if t.rule == health.SEEN and t.data.get(KEYLESS)]:
            event, issue, part = f"{row.id}#told@{t.data[KEYLESS]}", row.data["subject"].removeprefix("board:"), \
                t.data.get(health.CAUSE)
            if event in told:
                continue
            try:
                board.comment(issue, f"Your escape line names `{part}` with no key, so it counts nothing toward a "
                                     "repeat: a whole file groups defects that share nothing. Write it again with the "
                                     "part that failed after the file: the function, the rule key or the rule's words "
                                     "in a code span, as in `-> .mandately/lifecycle.yml: reactions.red`.\n\nAdded by "
                                     "Mandately from lifecycle.yml `repeats`.")
            except Exception as err:  # noqa: BLE001 - told on the next pass
                failed.append(f"{issue}, whose escape line names no key: {err}")
                continue
            ledger.record(Transition(row.id, now, row.state, health.BOT.id, health.BOT.type, from_state=row.state,
                                     event=event, rule=TOLD, reason=f"Told {issue} that `{part}` names no key."))
    return failed


def escape_class(says: str) -> str:
    """The part an escape line names, as counted (STK-5035): the file an `->` points at, as written (a path with its
    extension, without a repository's name before it or a line number after it), and the rule key after it, in a code
    span or dotted (`Escape class: repeated (WX-1, WX-2) -> .mandately/lifecycle.yml: `reactions.red``); a key in a
    code span may be a phrase, as written and trimmed (`-> .mandately/agents/conductor.md: `Nothing waits on a date``,
    STK-5579: read as the file alone, it grouped any two of the Conductor's rules). Never the triage word (`one-off`,
    `repeated`, `design`) or the repository (`-> mandately`), nor a file the line's prose names: a line whose `->`
    points at no file gives "", and counts nothing. So one part is one cause, whichever class each writer gave it."""
    m = PART.search(says)
    if m is None:
        return ""
    key = next((k for k in m.groups()[1:] if k), "").strip()
    return m[1].removeprefix("./") + (f": {key}" if key else "")


def _keep(kind: str, subject: str, cause: str, said: str, e, ledger: Ledger, bare: bool = False) -> str | None:
    """Record one heard spell on the finding row of `kind` and `subject`: `seen` and `cleared` at the comment's time,
    the row closed (`heard`). `bare`: an escape line that names a whole file (KEYLESS), which `_tell` tells its writer
    about once. None when this comment's spell is there already (a pass read it again)."""
    rid = health.finding_id(kind, subject)
    event = f"{rid}#seen@{e.id}"
    if any(t.event == event for t in ledger.transitions(rid)):
        return None
    row = ledger.get(rid) or Row(id=rid, kind="finding", state=health.RESOLVED, opened=e.at, updated=e.at)
    was = row.state if ledger.get(rid) is not None else None
    row.state, row.updated, row.closed, row.outcome = health.RESOLVED, e.at, e.at, health.RESOLVED
    row.data.update(kind=kind, subject=subject, since=e.at.isoformat(), last_seen=e.at.isoformat(), attempts=0,
                    spell=int(row.data.get("spell") or 0) + 1, comment=e.id)
    ledger.put(row)
    words = redact.text(said[:SAID])[0]
    ledger.record(Transition(rid, e.at, health.OPEN, health.BOT.id, health.BOT.type, from_state=was, event=event,
                             rule=health.SEEN, reason=words,
                             data={**({health.CAUSE: cause} if cause else {}), **({KEYLESS: e.id} if bare else {})}))
    ledger.record(Transition(rid, e.at, health.RESOLVED, health.BOT.id, health.BOT.type, from_state=health.OPEN,
                             event=f"{rid}#cleared@{e.id}", rule=health.CLEARED,
                             reason="A comment is one moment: core.repeats counts it."))
    return rid


def _window(src) -> str:
    """Where a source counts, in words: "the last 14 days", or since its last request closed."""
    return f"the last {src.days} days" if src.days else "what stands open since its last request closed"


def title(key: tuple[str, str], counted: list[Spell], src) -> str:
    """A repeat's request's title, by its source (TITLES)."""
    kind, cause = key
    act = cause.split(" by ", 1)
    return TITLES[src.name].format(what=name(kind, cause), kind=act[0], act=act[-1], cause=cause, issue=src.issue,
                                   times=_times(times(counted)), open=len({s.subject for s in counted}),
                                   days=src.days)


def body(kind: str, cause: str, window: list[Spell], conf, normal: float | None = None, src=None, why=None) -> str:
    """A repeat's request's text, by its source: the times that counted, each one `why` leaves out with its reason
    (`why`: a spell's reason it does not count, `Spell.out` by default), and what the request is for."""
    why = why or (lambda s: s.out(conf, normal))
    counted, left = [s for s in window if not why(s)], [s for s in window if why(s)]
    what, act = name(kind, cause, code=True), cause.split(" by ", 1)
    name_ = src.name if src is not None else "findings"
    days = src.days if src is not None else conf["days"]
    want = src.times if src is not None else conf["times"]
    pct = int((conf.get("normal") or {}).get("percentile") or 90)
    usual = (f" Its normal time is {span(normal)}, the {pct}th percentile of its times that cleared on their own."
             if normal is not None else "")
    if cause.startswith(HEALED):                # a heals.yml row whose heals do not hold (`_held`)
        usual = (f" Each time listed, the heals.yml row `{cause.removeprefix(HEALED)}` cleared it, and it was found "
                 f"again within {conf.get('hold_h') or 24} hours. The row's heals held under their target over the last "
                 f"{WEEK} days (lifecycle.yml `repeats.targets`, `heals_held`). Fix the row so its heal holds.")
    said = BODIES[name_].format(what=what, kind=act[0], act=act[-1], cause=cause, n=_times(times(counted)),
                                days=days, times=_times(want), want=want, open=len({s.subject for s in counted}),
                                issue=src.issue if src is not None else "")
    return (said + usual + f"\n\n{LISTS[name_]}\n{_list(counted)}\n\n" +
            (f"Left out, each with why:\n{_list(left, why)}\n\n" if left else "") +
            DOES[name_] + " Mandately adds each later time here as a comment, at most once every "
            f"{conf['update_h']} hours, and files no other request for it: this one stands for "
            f"{name(class_of(kind, cause), '', code=True)}. Once its work is done it stays open until nothing of it is "
            f"found for {conf['quiet_days']} days, and it opens again if it comes back.\n\n"
            "Filed by Mandately from lifecycle.yml `repeats`.")


def _list(found: list[Spell], why=None) -> str:
    """Each spell in a line, its heals below it; with `why`, a spell's reason it does not count, why it is left
    out."""
    lines = []
    for s in found:
        if s.source != "findings":              # a fix by hand, or a comment heard: one moment each
            lines.append(f"- {s.subject or 'the kind as a whole'}: at {_at(s.seen)}. Row `{s.row}`." +
                         (f" {s.said}" if s.said else ""))
            continue
        gone = f", gone at {_at(s.cleared)}" if s.cleared else ", still open"
        out = f" Left out: {why(s)}." if why and why(s) else ""
        lines.append(f"- {s.subject or 'the kind as a whole'}: found at {_at(s.seen)}{gone}. "
                     f"Heals tried: {s.attempts}. Row `{s.row}`.{out}")
        lines += [f"  - {_at(t.at)}, `{t.rule}`: {t.reason}" for t in s.heals]
    return "\n".join(lines)


def _file(row: Row, key: tuple[str, str], window: list[Spell], counted: list[Spell], board, policy: PolicySet,
          ledger: Ledger, now: datetime, normal: float | None = None, why=None) -> list[str]:
    """File the request in the board status a request waits for its release in (module doc), with the project,
    playbook, class, outcome and consent lines the rules give each one (lifecycle.yml `repeats`), and record it.
    `why`: a spell's reason it does not count (`body`)."""
    marks = policy.playbooks.marks if policy.playbooks else playbooks.MARKS
    conf, what, src = policy.repeats, name(*key), policy.repeat_sources[source_of(key[0])]
    wait = selection._filed(policy)            # the state a request waits for its release in (`backlog`)
    status = timeouts.status_of(policy, "request", wait) if wait != policy.start_state else None
    told = {marks["kind"]: WORK, marks["signature"]: signature(*key)}
    for mark, value in ((marks["playbook"], conf.get("playbook")), (marks["serves"], conf.get("serves")),
                        (IMPACT, conf.get("class"))):
        if value:
            told[mark] = str(value)
    if src.files == "drain" and policy.learnings_key:  # its close resolves them (core.closing `_learnings`)
        told[policy.learnings_key] = ",".join(dict.fromkeys(s.subject.split(":", 1)[-1] for s in counted))
    text = body(*key, window, conf, normal, src, why)
    if conf.get("consent"):
        text += "\n\n## Consent\n" + "\n".join(str(line) for line in conf["consent"])
    try:
        try:
            issue = board.file_issue(title(key, counted, src), text, project=conf.get("project") or None,
                                     metadata=told, **({"status": status} if status else {}))
        except PartlyFiled as err:              # the issue exists: keep its key, never file it again
            issue = err.key
    except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
        return [f"the request for {what}, which keeps coming back: {err}"]
    row.data.update(issue=issue, told=counted[-1].seen.isoformat(), told_at=now.isoformat(), rows=sorted(
        {s.row for s in counted}))
    row.refs = [f"board:{issue}"]
    _move(row, OPEN, now, ledger, FILED, f"Filed {issue}: {what} came back {_times(times(counted))} in "
          f"{_window(src)}.")
    return []


def _sections(conf) -> tuple:
    """The sections that say a request's cause (lifecycle.yml `repeats.sections`): `class`, then `done_when`; none in
    a block given whole without them, which the loader never leaves (core.policy)."""
    got = conf.get("sections")
    return (got["class"], got["done_when"]) if got else ()


def _of(key: str, policy: PolicySet, ledger: Ledger) -> tuple[Row | None, bool]:
    """The class row whose request is the issue `key`, None for any other issue; and whether that request is a drain's
    (its source `files: drain`, as `learnings`), which asks for no fix and so names no cause."""
    row = next((r for r in reads.peek(ledger, KIND) if str(r.data.get("issue") or "").upper() == key.upper()), None)
    src = policy.repeat_sources.get(source_of(row.data["kind"])) if row is not None else None
    return row, src is not None and src.files == "drain"


def unsorted(req: Row, policy: PolicySet, ledger: Ledger) -> datetime | None:
    """Since when the request on `req` waits for its cause: the filing or the last opening again of a class's request
    whose description lacks a heading of `_sections`, or did not change since it opened again, as what it says is then
    of the times before; None for any other issue, one closed, or one whose board sends no `headings`. It is the part
    `cause` of a filing (core.selection FILING_PARTS): until it is written nobody releases the request and the role
    that drafts is woken to write it (core.intake `filing`, `_woken`). What the sections say is the review's to read
    (`unplanned`). The owner, 2026-12-31: STK-4930 came to his Inbox on one failed run, a one-off in the rules' layer,
    with no agent asked what it was; each of the 18 openings in the 16 days before was on one time."""
    heads, (row, drain) = req.data.get("headings"), _of(req.id.removeprefix("board:"), policy, ledger)
    if heads is None or row is None or row.state != OPEN or drain:
        return None
    again, wrote = row.data.get(AGAIN), req.data.get("described_at")
    if {s["heading"].lower() for s in _sections(policy.repeats)} <= {h.strip().lower() for h in heads} and (
            again is None or wrote and datetime.fromisoformat(wrote) > datetime.fromisoformat(again)):
        return None
    return datetime.fromisoformat(again) if again else row.opened


def sort_text(policy: PolicySet) -> str:
    """What the agent woken to write a request's cause does (core.intake `filing_text`)."""
    cls, done = _sections(policy.repeats)
    return ("Mandately filed or opened this request because the same thing kept going wrong, and nobody has looked at "
            "why yet. Read each time it lists, and the fixes made before. If the times share no cause, cancel it on the "
            "board and say why in a comment: it opens again if the class comes back. Otherwise write its cause in its "
            f"description, above `## Consent`, under two headings. `## {cls['heading']}`: {cls['asks'].rstrip()} "
            f"`## {done['heading']}`: {done['asks'].rstrip()} Put it in the project whose files need the fix, with the "
            "outcome item it serves there, and keep its `scope:` to those files. Then comment the cause, with its "
            "evidence, and what you recommend, for the person who releases it.")


def sorting(req: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> bool:
    """Does an agent still have its time to sort the request (`unsorted`): lifecycle.yml `repeats.update_h` hours from
    its filing or its last opening again? No person's Inbox lists it until then (core.intake `waiting_release`); past
    them it is listed, saying what it lacks, so a wake that came to nothing loses no request."""
    since = unsorted(req, policy, ledger)
    return since is not None and now - since < timedelta(hours=policy.repeats["update_h"])


def _split(text: str, headings: tuple[str, ...]) -> tuple[str, dict[str, str | None]]:
    """`text` outside the sections `headings` name, and the lines under each of them, up to the next heading (None for
    one it lacks)."""
    out, under, at = [], {h: [] for h in headings}, None
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            at = next((h for h in headings if line.strip().lstrip("#").strip().lower() == h.lower()), None)
        (under[at] if at is not None else out).append(line)
    return "\n".join(out), {h: "\n".join(lines[1:]) if lines else None for h, lines in under.items()}


def unplanned(key: str, request: str, events: list, policy: PolicySet, ledger: Ledger) -> str:
    """Why a pass of `key`, work for the repeat request `request`, is refused, in words; "" when it stands. Its fix
    covers its class, not only the times its request listed (STK-5744: of 31 such requests closed in the week to 14
    December 2026, 17 opened again as their class came back), so the request's plan fills its two sections
    (`_sections`) before any build: each holds more than the words that ask for it, and `done_when` an item (a list
    line or a paragraph) that names no issue, or one the request never listed. The listed issues are those its
    description names outside the two sections, and those named in Mandately's comments that add later times (ADDED).
    A drain's request (its source `files: drain`, as `learnings`) asks for no fix, so it carries neither and passes.
    `events`: the request's history on the board, whose `issue.created` carries its description as it reads now; one
    filed before STK-5744, or whose `issue.created` a long history cut, lacks the headings, which its plan adds."""
    conf = policy.repeats
    if not _sections(conf) or _of(request, policy, ledger)[1]:
        return ""
    text = next((str(e.data.get("description") or "") for e in reversed(events) if e.kind == "issue.created"), "")
    cls, done = _sections(conf)
    outside, under = _split(text, (cls["heading"], done["heading"]))
    lacks = [f"`## {s['heading']}`" for s in (cls, done) if under[s["heading"]] is None]
    wrote = {s["heading"]: (under[s["heading"]] or "").replace(s["asks"], "") for s in (cls, done)
             if under[s["heading"]] is not None}
    blank = [f"`## {h}`" for h, said in wrote.items() if not said.strip()]
    listed = set(ISSUE.findall(outside)) | {k for e in events if e.kind == "issue.comment"
                                             and ADDED in str(e.data.get("text") or "")
                                             for k in ISSUE.findall(str(e.data["text"]))}
    items = [i for i in ITEM.split(wrote.get(done["heading"]) or "") if i.strip()]
    only = not lacks and not blank and all((named := set(ISSUE.findall(i))) and named <= listed for i in items)
    why = [f"its request lacks {' and '.join(lacks)}, which its plan adds under "
           f"{'that heading' if len(lacks) == 1 else 'those headings'}"] if lacks else []
    if blank:
        whose = "its" if lacks else "its request's"
        why.append(f"{whose} {' and '.join(blank)} {'holds' if len(blank) == 1 else 'hold'} only the words that "
                   "ask for it")
    if only:
        why.append(f"each line of its request's `## {done['heading']}` names only issues it lists "
                   f"({', '.join(sorted(listed))})")
    return (f"Refused, nothing posted: {key} is work for the repeat request {request}, and {', and '.join(why)}. "
            f"Its plan writes under `## {cls['heading']}` what the times share beyond themselves, and under "
            f"`## {done['heading']}` a check that fails on a new time of the class, not only on the times listed. "
            "Then call review again.") if why else ""


def _back(row: Row, new: list[Spell], board, ledger: Ledger, now: datetime) -> list[str]:
    """Add the spells that began since the last one the request names to it, as one comment."""
    kind, cause, key = row.data["kind"], row.data.get("cause") or "", row.data["issue"]
    what = name(kind, cause)
    try:
        board.comment(key, f"The watch found {name(kind, cause, code=True)} {_times(times(new))} more since this "
                           f"request last listed it:\n{_list(new)}\n\n{ADDED}")
    except Exception as err:  # noqa: BLE001 - tried again on the next pass
        return [f"{key}, which {what} keeps coming back to: {err}"]
    row.data.update(told=new[-1].seen.isoformat(), told_at=now.isoformat(),
                    rows=sorted({*row.data.get("rows", []), *(s.row for s in new)}))
    _move(row, OPEN, now, ledger, BACK, f"Listed {what} on {key} again: found {_times(times(new))} more.")
    return []


def _move(row: Row, to: str, now: datetime, ledger: Ledger, rule: str, reason: str,
          closed: datetime | None = None) -> None:
    was, row.state, row.updated = row.state or None, to, now
    if to in (CLOSED, LAPSED):
        row.closed, row.outcome = closed or now, to
    ledger.put(row)
    ledger.record(Transition(row.id, now, to, health.BOT.id, health.BOT.type, from_state=was,
                             event=f"{row.id}#{rule}@{now.isoformat()}", rule=rule, reason=reason))
