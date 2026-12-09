# SPDX-License-Identifier: BUSL-1.1
"""Repeats filed (STK-4544): a kind of finding that keeps coming back files one request on the team's board, with its
evidence from the ledger.

A finding row (core.health `keep`) opens a spell each time the watch's pass finds it again after it cleared, each one
a `findings.seen` transition. A repeat is counted per kind and cause (STK-4766): where the kind names what caused it,
the spell's `seen` transition carries it (core.health CAUSE: the rule that refused, for `refused`; the wait's state and
limit, for `late`), and each cause counts and files on its own; any other kind is one cause. Within a cause each pass
that opened spells counts once, and only when it found a subject not found before: one issue blocked twice is one
instance, two late issues are two (`times`). A spell counts only when nothing cleared it on its own: one a heal cleared (a
core.heals `HEALING` transition before its `findings.cleared`, a role's fix by hand included) is a heal working, and one
that cleared within its normal time a timer or a retry working (2026-12-03: of the nine requests the first pass filed on
18 hours of findings, five were a timer, a heal, a retry or one subject found again, each working as designed:
STK-4738, STK-4740, STK-4741, STK-4743, STK-4744). A spell still open counts.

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
beside the incident Ops works (`_incident_open`). Nor does a kind the rules'
`skip` names: one a team's board finds again by design, as a wait it set or work it holds open on purpose, where each
time is a slip on that work and not a defect of the rules (2026-12-04: of the twelve requests the first evening filed,
STK-4928 to STK-4939, three were such kinds, `late`, `held_admissions` and `finished_open`, each cancelled). A
request already open for a kind the rules then skip takes no more times, and its row still closes with it.
Once a cause came back `times` times in the last `days` days (lifecycle.yml `repeats`, the default pack's 2 in 14: an
escape triage's two real instances), the pass files one request for it through the board's `file_issue`, in the
rules' `project` (the board connection's own without it), its kind of work `defect` in the playbooks' `kind` mark, in
the board status a request waits for its release in (the one that means core.selection's `backlog` state, so never
`todo`: STK-4757), its kind and cause in the playbooks' `signature` mark (`signature`: `repeat:<kind>[:<cause>]`, its
row's id less the round), so that two such requests for different kinds or causes, whose titles differ in that alone,
are never likely twins (core.twins `told_apart`, STK-4972). Intake then routes it as it routes any request a person
files: its filing check, its class and its release.

The request carries the evidence: each spell counted, with its finding row, its subject, when it was seen and when it
cleared, its attempts and each heal tried in it (a transition on the row whose rule is core.heals `HEALING`, one per
heal, as core.heals `healed` records it; the row's other moves, as `findings.verifying`, are no heal), and each spell
left out with why. A spell still open counts its row's `attempts` when more were tried than recorded.

On the ledger each request is a row of kind `repeat` (`repeat:<kind>/<round>`, `repeat:<kind>:<cause>/<round>` for a
kind with a cause), its round 1 for the first and one more for each after a close. Its states:
- `shadow`: the board cannot file it now (its writes are off, or it files no issue), recorded once
  (`findings.repeat_would_file`); the first pass that can files it. A shadow whose kind came back fewer than `times`
  times in the window lapses (`lapsed`, `findings.repeat_lapsed`), and nothing is filed for it.
- `open`: its request is filed (`findings.repeat_filed`). The cause files nothing new while it stands: each spell that
  begins later is added to that request as one comment, at most once every `update_h` hours
  (`findings.repeat_back`), all the spells since the last one in it.
- `closed` (`findings.repeat_closed`): its request closed on the board. The cause counts again from that close, and a
  new round files a new request.

The control plane had no answer: its escapes were triaged by hand, a class seen twice filed by a person as a rule
row, and core.proposals files a rule change for asks alone.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mandately.adapters.base import PartlyFiled, offers
from mandately.core import heals, health, playbooks, selection, timeouts
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.metrics import FINDINGS
from mandately.core.policy import PolicySet
from mandately.core.proposals import _at, _times
from mandately.evidence import redact

KIND = "repeat"
NORMAL = f"{FINDINGS}normal"            # the mark: each kind's and cause's normal time, kept once a pass (`keep_normal`)
SHADOW, OPEN, CLOSED, LAPSED = "shadow", "open", "closed", "lapsed"
FILED, WOULD_FILE, BACK, ENDED, LAPSE = (f"{FINDINGS}repeat_{w}" for w in ("filed", "would_file", "back", "closed",
                                                                          "lapsed"))
TITLE = "A finding keeps coming back"   # how a repeat's request is titled, before its kind
HAND = "hand_fix"                       # a repeat's kind for the doctor's fixes by hand, its cause "<kind> by <act>"
ESCAPE, LEARNING = "escape", "learning"     # what a comment says, a spell on a finding row of its own (`heard`)
SOURCES = {HAND: "hand_fixes", ESCAPE: "escapes", LEARNING: "learnings"}   # a repeat's kind that counts under a
#                                         source of its own (`source_of`); any other is a kind of finding
HEARD = (ESCAPE, LEARNING)              # the spells `heard` keeps: closed as they open, never found by core.health
ESCAPE_LINE = re.compile(r"^[ \t*_]*escape class\s*:\s*(?P<says>.+)$", re.I | re.M)   # a line of the writer's own
#                                         that opens with it: never a `>` quote, nor a line in a fenced block (`heard`)
FENCED = re.compile(r"^[ \t]*```.*?^[ \t]*```", re.M | re.S)
PART = re.compile(r"->\s*`?(?:[\w-]+:(?=[\w.]))?((?:[\w.-]+/)*[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]{1,5})(?![\w/])`?"
                  r"(?:\s*:\s*`([^`\s]+)`|\s+`([^`\s]+)`|\s*:\s*([A-Za-z_][\w-]*(?:\.[\w-]+)+))?")   # `escape_class`
SAID = 300                              # the characters of a heard line kept on its spell, redacted
IMPACT = "impact"                       # the board metadata a request's class is read from (core.policy `impact_read`)
# What each source's request says, by lifecycle.yml `repeats.sources` row (`title`, `body`)
TITLES = {"findings": TITLE + ": {what}, {times} in {days} days",
          "hand_fixes": "Fixed by hand again and again: {kind} by {act}, {times} in {days} days",
          "escapes": "An escape keeps coming back: {cause}, {times} in {days} days",
          "learnings": "Write back the learnings on {issue}: {open} open"}
BODIES = {"findings": "The watch found {what} {n} in the last {days} days. Your rules file one request when a kind of "
                      "finding comes back {times} in {days} days for one cause (lifecycle.yml `repeats`).",
          "hand_fixes": "A role fixed `{kind}` by hand with `{act}` {n} in the last {days} days. Your rules file one "
                        "request when one kind is fixed by hand the same way {times} in {days} days (lifecycle.yml "
                        "`repeats`, `hand_fixes`).",
          "escapes": "Escape lines named `{cause}` {n} in the last {days} days. Your rules file one request when "
                     "one part comes back {times} in {days} days (lifecycle.yml `repeats`, `escapes`).",
          "learnings": "{open} learnings stand open on {issue} since the last request to write them back closed. Your "
                       "rules file one when {want} stand open (lifecycle.yml `repeats`, `learnings`)."}
LISTS = {"findings": "Each time it was found:", "hand_fixes": "Each fix by hand:", "escapes": "Each escape:",
         "learnings": "Each learning:"}
DOES = {"findings": "Fix what keeps causing it, or add a rule that heals it.",
        "hand_fixes": "Add a heals.yml row that does it by rule, so Mandately fixes it without a role's hand.",
        "escapes": "Add the rule row that stops it: a timer, an `unless`, a consent rule, a key name or a routing "
                   "entry.",
        "learnings": "Write each one back where it belongs, such as the AGENTS.md, skill or runbook it names. This "
                     "request names their comments, so its close resolves them."}
WORK = "defect"                         # the kind of work a repeat's request is filed as (playbooks.yml `kinds`)
LEVERS = tuple(k for k in health.KINDS if k.startswith("control_"))     # chosen, never counted (module doc)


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
    acted: bool = False                 # it went on to a role or the digest, or a role sorted it (core.heals)
    source: str = "findings"            # the row of lifecycle.yml `repeats.sources` it counts under
    said: str = ""                      # a fix by hand's or a heard comment's words, as its request lists them

    def own(self) -> bool:
        """Did it clear on its own: cleared, with no heal, escalation or sort by hand before (`normal_times`)?"""
        return self.cleared is not None and not self.heals and not self.acted

    def minutes(self, now: datetime) -> float:
        return ((self.cleared or now) - self.seen).total_seconds() / 60

    def out(self, conf, normal: float | None = None) -> str:
        """Why it does not count as a time the cause came back (module doc), in words; "" when it counts, as one
        still open does. `normal`: its kind's and cause's normal time, which a time within it does not outlast."""
        if self.cleared is None or self.source != "findings":
            return ""                           # open, or a moment that always counts (a fix by hand, a comment)
        if self.heals:
            return "a heal cleared it"
        took, least = int((self.cleared - self.seen).total_seconds() // 60), floor(conf, normal)
        if took >= least:
            return ""
        return f"it cleared on its own after {took} min, within its normal time of {least} min" if least > \
            conf["min_open_min"] else f"it cleared on its own after {took} min, under the {least} that count"


def floor(conf, normal: float | None) -> int:
    """The minutes a spell must outlast to count: its normal time, at least `min_open_min` (module doc)."""
    return max(int(conf["min_open_min"]), int(-(-(normal or 0) // 1)))


def spells(ledger: Ledger, since: datetime | None, skip: tuple[str, ...] = (), ops: bool = False,
           heard: str = "") -> dict[tuple[str, str], list[Spell]]:
    """The spells that began after `since`, by their finding's kind and cause, oldest first; the ones that do not count
    among them (`Spell.out`). Reads the finding rows changed since then alone, none of a kind in `skip` (the rules'
    `skip`) or a lever, nor Ops' (core.health OPS) unless `ops`: an alert's cause is its incident's `key`. `heard`: the
    spells of that kind of HEARD alone (`heard`), since `since` or ever."""
    out: dict[tuple[str, str], list[Spell]] = {}
    for row in ledger.rows(kind="finding", since=since):
        kind = row.data.get("kind")
        if heard and kind != heard or not heard and kind in HEARD:
            continue                            # a comment heard is no finding, and the other way round
        if kind in (*LEVERS, *skip) or (kind in health.OPS and not ops):
            continue                            # a lever that stands, Ops', or one the rules skip
        found: list[dict] = []
        for t in sorted(ledger.transitions(row.id), key=lambda t: t.at):
            if t.rule == health.SEEN:
                found.append({"seen": t.at, "cleared": None, "heals": [], "acted": False,
                              "cause": str(t.data.get(health.CAUSE) or ""), "said": t.reason if heard else ""})
            elif found and found[-1]["cleared"] is None and t.rule == health.CLEARED:
                found[-1]["cleared"] = t.at
            elif found and found[-1]["cleared"] is None and t.rule == heals.HEALING:
                found[-1]["heals"].append(t)        # a heal tried in the spell, as it recorded itself
            elif found and found[-1]["cleared"] is None and t.rule in (heals.ESCALATED, heals.SORTED):
                found[-1]["acted"] = True
        alert = _alert_key(row, ledger) if kind in health.OPS else ""
        for f in found:
            if since is None or f["seen"] > since:
                tried = len(f["heals"]) if f["cleared"] else max(len(f["heals"]), int(row.data.get("attempts") or 0))
                cause = f["cause"] or alert
                out.setdefault((kind, cause), []).append(Spell(
                    row.id, row.data.get("subject") or "", f["seen"], f["cleared"], tried, tuple(f["heals"]), cause,
                    kind, f["acted"], source_of(kind), f["said"]))
    return {k: sorted(v, key=lambda s: (s.seen, s.row)) for k, v in out.items()}


def _alert_key(row: Row, ledger: Ledger) -> str:
    """An alert's cause: its incident's `key` (core.incidents), so each firing of one alert counts as it coming back."""
    inc = ledger.get(str(row.data.get("subject") or ""))
    return str(inc.data.get("key") or "") if inc is not None else ""


def _incident_open(cause: str, ledger: Ledger) -> bool:
    """Is an incident of the alert `cause` (its `key`) open: Ops works it, so no repeat is filed beside it."""
    return any(str(r.data.get("key") or "") == cause for r in ledger.rows(kind="incident", open_only=True)
               if r.closed is None)


def normal_times(found: dict[tuple[str, str], list[Spell]], conf, since: datetime, now: datetime) -> dict:
    """Each kind's and cause's normal time over the spells in `found` that began after `since` (module doc):
    {kind: {cause: {"min": the minutes or None, "spells": how many began, "own": how many cleared on their own,
    "longest": the longest in minutes}}}."""
    rule = conf.get("normal") or {}
    least, pct = int(rule.get("spells") or 5), int(rule.get("percentile") or 90)
    out: dict = {}
    for (kind, cause), mine in found.items():
        mine = [s for s in mine if s.seen > since]
        if not mine:
            continue
        own = sorted(s.minutes(now) for s in mine if s.own())
        at = max(0, -(-pct * len(own) // 100) - 1)          # the nearest rank
        out.setdefault(kind, {})[cause] = {"min": round(own[at], 1) if len(own) >= least else None,
                                           "spells": len(mine), "own": len(own),
                                           "longest": round(max(s.minutes(now) for s in mine), 1)}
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
    not found before (the kind as a whole, with no subject, is found anew each time)."""
    n, known = 0, set()
    for at in sorted({s.seen for s in found}):
        mine = {s.subject for s in found if s.seen == at}
        n, known = n + bool(mine - known or "" in mine), known | mine
    return n


def signature(kind: str, cause: str) -> str:
    """What a repeat's request carries in the `signature` mark: `repeat:<kind>`, `repeat:<kind>:<cause>` for a cause."""
    return f"{KIND}:{':'.join(filter(None, (kind, cause)))}"


def name(kind: str, cause: str, code: bool = False) -> str:
    """A repeat's kind and cause in words, such as "refused (command.release)"; `code`: the kind as code."""
    return (f"`{kind}`" if code else kind) + (f" ({cause})" if cause else "")


def source_of(kind: str) -> str:
    """The row of lifecycle.yml `repeats.sources` a repeat's kind counts under: `findings` for a kind of finding."""
    return SOURCES.get(kind, "findings")


def hand_spells(ledger: Ledger, since: datetime) -> dict[tuple[str, str], list[Spell]]:
    """The `hand_fixes` source: each fix by hand since `since` (a core.heals HEALING transition with `hand` in its
    data, `heals.hand`), by the finding's kind and the act, oldest first. Each is a spell of its own that counts."""
    out: dict[tuple[str, str], list[Spell]] = {}
    for row in ledger.rows(kind="finding", since=since):
        for t in ledger.transitions(row.id):
            act = str(t.data.get(heals.HAND_FIX) or "") if t.rule == heals.HEALING else ""
            if act and t.at > since:
                cause = f"{row.data.get('kind')} by {act}"
                out.setdefault((HAND, cause), []).append(Spell(row.id, row.data.get("subject") or "", t.at, None, 1,
                                                                (t,), cause, HAND, source="hand_fixes", said=t.reason))
    return {k: sorted(v, key=lambda s: (s.seen, s.row)) for k, v in out.items()}


def run(board, policy: PolicySet, ledger: Ledger, now: datetime, writes: bool) -> list[str]:
    """File a request for each kind and cause back `times` times in `days` days, by its source's row (lifecycle.yml
    `repeats.sources`), add later spells to it, and close its row once its request closed (module doc). What the board
    did not take, as "<what>: <why>", tried again on the next pass."""
    conf = policy.repeats
    if not conf:
        return []
    srcs = policy.repeat_sources
    cutoff = {n: (now - timedelta(days=r.days)) if r.days else None for n, r in srcs.items()}
    latest: dict[tuple[str, str], Row] = {}
    for r in ledger.rows(kind=KIND):
        key = (r.data["kind"], r.data.get("cause") or "")
        if r.data["round"] > getattr(latest.get(key), "data", {}).get("round", 0):
            latest[key] = r
    told = [datetime.fromisoformat(r.data["told"]) for r in latest.values() if r.state == OPEN]
    days = now - timedelta(days=conf["days"])
    every = spells(ledger, min([days, *told]), ops=True)        # one read: the normal times, then the counts
    normal = normal_times(every, conf, days, now)
    keep_normal(ledger, normal, now)
    skip = tuple(conf.get("skip") or ())
    found = {k: v for k, v in every.items() if k[0] not in skip}
    if "hand_fixes" in srcs:
        found.update(hand_spells(ledger, min([cutoff["hand_fixes"] or days, *told])))
    for kind in HEARD:                          # the comments `heard` kept: an `open` row reads them since its close
        name_ = SOURCES[kind]
        if name_ in srcs:
            since = cutoff[name_]
            found.update(spells(ledger, min([since, *told]) if since else None, heard=kind))
    can = writes and board is not None and offers(board, "issues")
    failed: list[str] = []
    for key in sorted(set(found) | set(latest)):
        row, mine, src = latest.get(key), found.get(key, []), srcs.get(source_of(key[0]))
        n = normal_of(ledger, *key, kept=normal)
        if row is not None and row.state == OPEN and not _ended(row, ledger, now):
            new = [s for s in mine if s.seen > datetime.fromisoformat(row.data["told"]) and not s.out(conf, n)]
            if new and can and src is not None and src.times >= 1 and \
                    now - datetime.fromisoformat(row.data["told_at"]) >= timedelta(hours=conf["update_h"]):
                failed += _back(row, new, board, ledger, now)
            continue
        if src is None or src.times < 1:
            continue                            # its source is off: it files nothing (module doc)
        after = row.data.get("after") if row is not None else None
        since = cutoff.get(src.name)
        window = [s for s in mine if (since is None or s.seen > since) and
                  (after is None or s.seen > datetime.fromisoformat(after))]
        counted = [s for s in window if not s.out(conf, n)]
        what = name(*key)
        if row is not None and row.state == SHADOW and times(counted) < src.times:
            _move(row, LAPSED, now, ledger, LAPSE, f"Found {what} {_times(times(counted))} in {_window(src)}, under "
                  f"the {src.times} that file a request. Nothing was filed.")
        elif key[0] in health.OPS and _incident_open(key[1], ledger):
            continue                            # Ops works the alert now: its incident is the issue (module doc)
        elif times(counted) >= src.times and (row is None or row.closed is not None or can):
            if row is None or row.closed is not None:
                nxt = row.data["round"] + 1 if row is not None else 1
                row = Row(id=f"{signature(*key)}/{nxt}", kind=KIND, state="", opened=now, updated=now,
                          data={"kind": key[0], "round": nxt, "after": after, **({"cause": key[1]} if key[1] else {})})
            if can:
                failed += _file(row, key, window, counted, board, policy, ledger, now, n)
            else:
                _move(row, SHADOW, now, ledger, WOULD_FILE, f"Would file the request "
                      f"\"{title(key, counted, src)}\". Nothing was filed: the board's writes are off, or it cannot "
                      "file an issue.")
    return failed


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
        return _keep(ESCAPE, f"board:{e.ref.upper()}", part, m.group(0).strip(), e, ledger)
    return None


def escape_class(says: str) -> str:
    """The part an escape line names, as counted (STK-5035): the file an `->` points at, as written (a path with its
    extension, without a repository's name before it or a line number after it), and the rule key after it, in a code
    span or dotted (`Escape class: repeated (WX-1, WX-2) -> .mandately/lifecycle.yml: `reactions.red``). Never the
    triage word (`one-off`, `repeated`, `design`) or the repository (`-> mandately`), nor a file the line's prose
    names: a line whose `->` points at no file gives "", and counts nothing. So one part is one cause, whichever class
    each writer gave it."""
    m = PART.search(says)
    if m is None:
        return ""
    key = next((k for k in m.groups()[1:] if k), "")
    return m[1].removeprefix("./") + (f": {key}" if key else "")


def _keep(kind: str, subject: str, cause: str, said: str, e, ledger: Ledger) -> str | None:
    """Record one heard spell on the finding row of `kind` and `subject`: `seen` and `cleared` at the comment's time,
    the row closed (`heard`). None when this comment's spell is there already (a pass read it again)."""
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
                             rule=health.SEEN, reason=words, data={health.CAUSE: cause} if cause else {}))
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


def body(kind: str, cause: str, window: list[Spell], conf, normal: float | None = None, src=None) -> str:
    counted, left = [s for s in window if not s.out(conf, normal)], [s for s in window if s.out(conf, normal)]
    what, act = name(kind, cause, code=True), cause.split(" by ", 1)
    name_ = src.name if src is not None else "findings"
    days = src.days if src is not None else conf["days"]
    want = src.times if src is not None else conf["times"]
    pct = int((conf.get("normal") or {}).get("percentile") or 90)
    usual = (f" Its normal time is {span(normal)}, the {pct}th percentile of its times that cleared on their own."
             if normal is not None else "")
    said = BODIES[name_].format(what=what, kind=act[0], act=act[-1], cause=cause, n=_times(times(counted)),
                                days=days, times=_times(want), want=want, open=len({s.subject for s in counted}),
                                issue=src.issue if src is not None else "")
    return (said + usual + f"\n\n{LISTS[name_]}\n{_list(counted)}\n\n" +
            (f"Left out, as something cleared it on its own:\n{_list(left, conf, normal)}\n\n" if left else "") +
            DOES[name_] + " Mandately adds each later time here as a comment, at most once every "
            f"{conf['update_h']} hours, and files no other request for it while this one is open.\n\n"
            "Filed by Mandately from lifecycle.yml `repeats`.")


def _list(found: list[Spell], conf=None, normal: float | None = None) -> str:
    """Each spell in a line, its heals below it; with the rules' `conf`, why one is left out."""
    lines = []
    for s in found:
        if s.source != "findings":              # a fix by hand, or a comment heard: one moment each
            lines.append(f"- {s.subject or 'the kind as a whole'}: at {_at(s.seen)}. Row `{s.row}`." +
                         (f" {s.said}" if s.said else ""))
            continue
        gone = f", gone at {_at(s.cleared)}" if s.cleared else ", still open"
        why = f" Left out: {s.out(conf, normal)}." if conf and s.out(conf, normal) else ""
        lines.append(f"- {s.subject or 'the kind as a whole'}: found at {_at(s.seen)}{gone}. "
                     f"Heals tried: {s.attempts}. Row `{s.row}`.{why}")
        lines += [f"  - {_at(t.at)}, `{t.rule}`: {t.reason}" for t in s.heals]
    return "\n".join(lines)


def _file(row: Row, key: tuple[str, str], window: list[Spell], counted: list[Spell], board, policy: PolicySet,
          ledger: Ledger, now: datetime, normal: float | None = None) -> list[str]:
    """File the request in the board status a request waits for its release in (module doc), with the project,
    playbook, class, outcome and consent lines the rules give each one (lifecycle.yml `repeats`), and record it."""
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
    text = body(*key, window, conf, normal, src)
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


def _back(row: Row, new: list[Spell], board, ledger: Ledger, now: datetime) -> list[str]:
    """Add the spells that began since the last one the request names to it, as one comment."""
    kind, cause, key = row.data["kind"], row.data.get("cause") or "", row.data["issue"]
    what = name(kind, cause)
    try:
        board.comment(key, f"The watch found {name(kind, cause, code=True)} {_times(times(new))} more since this "
                           f"request last listed it:\n{_list(new)}\n\nAdded by Mandately from lifecycle.yml `repeats`.")
    except Exception as err:  # noqa: BLE001 - tried again on the next pass
        return [f"{key}, which {what} keeps coming back to: {err}"]
    row.data.update(told=new[-1].seen.isoformat(), told_at=now.isoformat(),
                    rows=sorted({*row.data.get("rows", []), *(s.row for s in new)}))
    _move(row, OPEN, now, ledger, BACK, f"Listed {what} on {key} again: found {_times(times(new))} more.")
    return []


def _ended(row: Row, ledger: Ledger, now: datetime) -> bool:
    """Close the row once its request closed on the board; its kind and cause then count from that close."""
    req = ledger.get(f"board:{row.data['issue']}")
    if req is None or req.closed is None:
        return False
    row.data["after"] = req.closed.isoformat()
    _move(row, CLOSED, now, ledger, ENDED, f"{row.data['issue']} closed. The kind "
          f"{name(row.data['kind'], row.data.get('cause') or '')} counts again from its close.", closed=req.closed)
    return True


def _move(row: Row, to: str, now: datetime, ledger: Ledger, rule: str, reason: str,
          closed: datetime | None = None) -> None:
    was, row.state, row.updated = row.state or None, to, now
    if to in (CLOSED, LAPSED):
        row.closed, row.outcome = closed or now, to
    ledger.put(row)
    ledger.record(Transition(row.id, now, to, health.BOT.id, health.BOT.type, from_state=was,
                             event=f"{row.id}#{rule}@{now.isoformat()}", rule=rule, reason=reason))
