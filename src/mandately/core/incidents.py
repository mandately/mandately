# SPDX-License-Identifier: BUSL-1.1
"""Incidents (STK-2691): an alert that fires becomes an incident on the ledger and an issue on the board, assigned to
the agent that acts as Ops, with one triage note on it. Ops reads production and changes nothing.

Each watch pass with an alerts connection (connections.yml `alerts`, adapters.base `Alerts`) reads the alerts firing now
and those that fired and cleared since the last pass, then:

- fires: an alert with no open incident for its key opens one, an `incident` row (`incident:<source>:<key>@<start>`).
  With the board's writes on, its issue is filed in the connection's `project`, assigned to the agent the role register
  names for Ops (`roles/ops.md`), and the triage note is posted on it: what fired, its severity, since when, its labels
  and links, the triage guide to follow (the connection's `triage`), "read production, change nothing", and how to
  close it. Assigning the issue is what starts the agent's run. With Ops retired, or done by Mandately itself, or an
  agent the board does not have, the issue opens unassigned and the owner gets one ask on it.
- fires again: an incident that had stopped firing gets a note on its issue and goes back to `triaging` (or
  `waiting`); with `refire_new_h`, only within that many hours of when it stopped, and later a new incident opens,
  linking it. An alert whose incident is closed opens a new incident, linking the old one; with `reopen_min`, one
  that fires within that many minutes of the close reopens it instead (flapping): the issue goes back to todo and to
  Ops, with a note that says so, and the owner is asked again when nobody triages it.
- fired and cleared between two passes: handled as a firing (most short alerts are only seen this way), and its triage
  note says it already stopped.
- stops firing: once the source has answered without the alert for `resolve_after` passes in a row, the incident is
  `resolved` and its issue gets a note. A read that failed, or one of 0 rules, resolves nothing: a failed read is
  never an absence. The issue stays open until someone writes the outcome and closes it.
- closed: closing the issue on the board closes the incident with the issue's outcome (done, cancelled).
- resolved at the source: a source that offers a resolve (adapters.base Alerts `resolves`, such as Sentry's) has each
  alert of an incident that closed as done (its board row's outcome is lifecycle.yml's `done` state, closing
  `done_state`) resolved there, in the board's part of the pass, so a comeback fires as a new firing and opens a new
  incident. Once per alert and close, kept on the row (`data.at_source`), and again after a reopen. An alert a later
  incident took is left to that one. A write that fails is tried again on each pass; once one has failed for
  RESOLVE_FAIL_MIN minutes on every pass (a missing write token included), one notice names the error (core.said, a
  `job.said` the notice rules push or hold), and one more when a pass resolves again. With such a source, an issue
  marked a duplicate of another hands its incident to the original instead of closing it: notes go there, and the
  original's close closes it, resolving its alerts when done (`_original`). Any other cancel leaves the source as it is.
  Ported from the control plane's tools/sentry_alerts.py:18-24 and :118 `follow_close`, :251 `resolve_streak`
  (STK-2059, STK-2093), and cp/watch/sentry.py:277 `resolve`.
- a smoke test (the label `smoke_test` set to `true`) is filed unassigned, with its note, and closes itself at once:
  it proves an alert reaches the board.

Five keys of the section shape how often a team hears of an alert, each counted on the ledger (ported from the
control plane's prod watch and alert pollers; each default keeps the behaviour without it): `refire_new_h` and
`reopen_min` above, and:
- `down_after` (1): an alert opens, reopens or wakes its incident only once it fired on that many passes in a row,
  counted per alert in a ledger mark (`incidents:down:<source>:<key>`), since a closed or new incident has no row
  yet. Not a source's own retries inside one read (the probe's `tries`): the two multiply.
- `reask_min` (off): an incident waiting for someone to triage it asks the owner again every that many minutes while
  the ask before is unanswered, with what the source says now; the new ask closes the old one as `repeated`.
- `max_open` (off): more new incidents than that from one source in one pass open as one burst incident, which lists
  them and answers to each one's key (`data.keys`); it stops once none of them fires.

A server's replies (STK-3347, ported from the control plane's tools/prod_watch.py:46,89-142,197-209 and
cp/watch/prod.py:13-16,71-78,203-229). With `server` set (off by default: today's ask), the source's incidents are about
one Hetzner server, named by its id or its public IPv4 address, and the one ask an incident gets (`_ask_owner`) is put
to one of the people who hold `prod` (people.yml; the owner always, `asks.holders`; one by `ask_to`, core.asks `to`),
on the incident's issue, whether or not Ops triages it, with its own replies: `start` when Hetzner reads the server off, else `reset`, and `wait`. It replaces the no-Ops ask (`assign`,
`hold`) there. It is asked again on `reask_min` while it fires and has no answer, and `reask_min` after a reply while
it still fires; it closes as `moved` when the incident stops firing or closes. Nothing else is read: no metrics, no
fault page, no deploy.
- the reply: the word alone on a comment's first line on the incident's issue, a note after it allowed (`reply`), read
  as the watch records the comment (`track`), or given on the stack's page (core.words `ask_reply`). From a person who
  holds `prod`, said after the open ask was posted and one of its replies: the ask closes with it (`ask.<word>`, with
  who and when) and the incident's row keeps it (`data.replies`, by the comment), all before Hetzner is told. From
  anyone else, an agent, in an edited comment, or a reply the ask does not offer: one transition on the issue's row with
  the verdict `refuse` and the rule `incident.<word>`, as core.personal `track` refuses an `up` or `down`, and nothing
  is sent. A word said before the latest ask, or with no ask open, is no reply.
- the act (`_act`): `reset` and `start` go to Hetzner through the source's `servers` (adapters/hetzner.py `reset`,
  `start`), once per reply: the row marks the reply as sending before the call, so a pass that fails after it never
  sends it twice. With the pass's writes off, or no Hetzner connection, nothing is sent. `wait` sends nothing. Each is a
  transition on the incident's row, `incident.<word>`, carrying Hetzner's answer (accepted, or FAILED with its message).
- the note (`reply_note`): one per reply on the incident's issue, posted once; one the board refused is posted on a
  later pass, never sent to Hetzner again.

Everything happens once per alert and firing: a firing is known by its start time (`data.firings`), each move is a
transition with its own event id, and the issue, its note and the ask are each kept on the row, so a second pass, a
restart or a re-read of the same window files nothing new. Once the board has given the issue's key, the row keeps
it: metadata the board did not take when filing it (adapters.base `PartlyFiled`) is set on that same issue on a later
pass, never by filing a new one. With the board's writes off, the rows are recorded and
nothing is posted; the issue is filed on the first pass after writes come on, if the incident is still open.

The states are lifecycle.yml's `incident:` block (open, triaging, waiting, resolved, closed); a team gives them owners
and a `timeout_h`, which core.timeouts reads like the other blocks. This module decides and records; core.watch runs it
and lends it its way of posting an ask. It imports no vendor: the source and the board come in by contract.

A person's words on an incident (STK-5767): said on the board or given on the stack's page (core.words), each kept as
that person's word on the incident's row (the rule `incident.word.<word>`, WORD), by a person who holds `prod` (the owner always), the board's echo of a page
word telling Ops and the board the same (core.echo). On an incident's issue (`of_issue`): `note: <words>` keeps a note
(`incident.word.note`); `triaged` marks it triaged by a person, so it is untriaged no more, moving it to `triaging` from
`open` or `waiting`; `resolved` moves it to `resolved`; `closed` closes its issue on the board as done, with the
board's writes on (the mark `CLOSE`, `closes`), which closes the incident as an issue closing on the board does; and
`fix <issue or change>` names its fix (`data.fixes`, read beside each change and issue that names it, `fixed_on`). On
the control issue, `incident <severity>: <name>` opens an incident (source `person`, `PERSON`), whose issue is filed
for Ops with its triage note as an alert's is, the owner asked when nobody triages it (`people`). A red main's incident
takes a note alone: it closes when its main is green; an issue a person filed under the `incident` playbook takes a
note and `closed`. Anything else, an agent's or an edited comment's, or a word from someone without `prod`, is
recorded as refused on the issue's row and changes nothing (`heard`).

The fix: Ops files the fix as its own issue and names the incident on it, metadata `fixes_incident` set to the
incident's issue (the triage note says so). A change for that issue, or a change whose land row carries
`fixes_incident` itself (a git event that names it), is the incident's fix: core.metrics `dora` reads the deploy that
was live when the incident opened as a failed change, and the time to recover from the incident's opening to the deploy
that shipped its fix (`named`, `find`).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Callable

from mandately.adapters.base import STOPPED, Alert, Alerts, PartlyFiled, Reading, offers
from mandately.core import agents as core_agents, asks, commands
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition, given_in
from mandately.core.policy import PolicySet
from mandately.core.roles import Role

RESOLVE_AFTER = 2           # passes in a row without the alert before its incident is resolved
DOWN_AFTER = 1              # passes in a row with the alert before it opens (or wakes) its incident
REASK_MIN = None            # minutes between two asks to the owner on an incident nobody triages; None: asked once
REOPEN_MIN = None           # minutes after its close within which a firing reopens the incident; None: a new one
REFIRE_NEW_H = None         # hours after it stopped past which a firing opens a new incident; None: fired again
MAX_OPEN = None             # new incidents from one source in one pass past which they open as one burst; None: each
DOWN = "incidents:down:"    # the ledger mark that counts, per source and alert, the passes in a row it fired
SMOKE = ("smoke_test", "true")      # the label that marks a smoke test, which closes itself
OPS = "ops"                 # the role's name, in lower case
PROD = "prod"               # the right to answer a server's ask (people.yml `roles`; the owner always holds it)
REPLIES = ("reset", "start", "wait")    # a server's ask's replies (CP tools/prod_watch.py:46 REPLIES)
SERVER = "incident.server"  # the rule of a server's ask; the no-Ops ask's is incident.no_ops
CURSOR = "watch:alerts"
OVERLAP = timedelta(minutes=1)
UNKNOWN = "unknown"         # a firing whose source gives no start
KEEP_FIRINGS = 20           # the firings an incident remembers
MARK = "fixes_incident"     # on a fix's issue (metadata) or a change's land row: the incident it fixes
RESOLVE_FAIL_MIN = 30       # minutes a source's resolve fails on every pass before one notice says so (CP sentry_alerts)
RESOLVING = "incidents:resolving:"  # the ledger mark of a source's failing resolve: since, error, told
HOPS = 3                    # a duplicate's incident follows a chain of this many originals in one pass (CP watch/sentry)
# The keys of connections.yml `alerts` that this module reads; the others are the source's own.
SETTINGS = ("project", "triage", "resolve_after", "metadata", "down_after", "reask_min", "reopen_min", "refire_new_h",
            "max_open", "server")

# What a pass posts an ask with: core.watch's `_post`, (issue, text, people, ask) -> (how it was delivered, a
# core.asks `Posted`, None) or (None, why).
Post = Callable[..., tuple]


@dataclass(frozen=True)
class Settings:
    source: str                             # the alerts connection's kind, such as grafana
    project: str | None = None              # the board project an incident's issue is filed in; else the board's own
    triage: str | None = None               # the triage guide the note names: a path in the team's repo
    resolve_after: int = RESOLVE_AFTER
    metadata: dict = field(default_factory=dict)    # set on each incident's issue, such as {impact: E}
    down_after: int = DOWN_AFTER
    reask_min: int | None = REASK_MIN
    reopen_min: int | None = REOPEN_MIN
    refire_new_h: float | None = REFIRE_NEW_H
    max_open: int | None = MAX_OPEN
    server: str | None = None               # the Hetzner server the incidents are about: its id or public IPv4 address
    # what acts on `server`: adapters/hetzner.py HetznerMachines (`find`, `reset`, `start`), which the caller gives
    # (cli/local.py connect_alerts), as the core imports no vendor; None sends nothing
    servers: object = field(default=None, compare=False, repr=False)


def settings(kind: str, section: dict) -> Settings:
    """The incident settings of connections.yml `alerts`, checked. Raises ValueError naming the key."""
    project, triage = section.get("project"), section.get("triage")
    for key, v in (("project", project), ("triage", triage)):
        if v is not None and (not isinstance(v, str) or not v.strip()):
            raise ValueError(f"`alerts.{key}` is text: " + ("a board project's name or id" if key == "project" else
                                                            "the path of your triage guide, such as skills/triage"))
    n = _whole(section, "resolve_after", RESOLVE_AFTER, "passes")
    down = _whole(section, "down_after", DOWN_AFTER, "passes")
    reask = _whole(section, "reask_min", REASK_MIN, "minutes")
    reopen = _whole(section, "reopen_min", REOPEN_MIN, "minutes")
    most = _whole(section, "max_open", MAX_OPEN, "incidents")
    hours = section.get("refire_new_h", REFIRE_NEW_H)
    if hours is not None and (isinstance(hours, bool) or not isinstance(hours, (int, float)) or hours <= 0):
        raise ValueError("`alerts.refire_new_h` is a number of hours, more than 0; leave it out for no limit")
    meta = section.get("metadata") or {}
    if not isinstance(meta, dict) or not all(isinstance(k, str) and isinstance(v, (str, int)) and not isinstance(v, bool)
                                             for k, v in meta.items()):
        raise ValueError("`alerts.metadata` maps a metadata key to its value, such as {impact: E}")
    server = section.get("server")
    if server is not None and (isinstance(server, bool) or not isinstance(server, (str, int)) or not str(server).strip()
                               or (isinstance(server, int) and server < 1)):
        raise ValueError("`alerts.server` is the Hetzner server your incidents are about: its id, such as 12345, or "
                         "its public IPv4 address; leave it out for none")
    return Settings(str(kind), project.strip() if project else None, triage.strip() if triage else None, n,
                    {k: str(v) for k, v in meta.items()}, down_after=down, reask_min=reask, reopen_min=reopen,
                    refire_new_h=hours, max_open=most, server=str(server).strip() if server is not None else None)


def _whole(section: dict, key: str, default: int | None, unit: str) -> int | None:
    """A setting that is a whole number of `unit`, 1 or more; one whose default is None is off when left out."""
    n = section.get(key, default)
    if n is None and default is None:
        return None
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f"`alerts.{key}` is a whole number of {unit}, 1 or more"
                         + ("; leave it out for off" if default is None else ""))
    return n


@dataclass
class Result:
    filed: int = 0                          # incidents' issues filed on the board
    notes: int = 0                          # triage notes and notes on fired again, stopped firing
    resolved: int = 0
    closed: int = 0
    at_source: int = 0                      # alerts resolved at their source after their incident closed as done
    failed: list[str] = field(default_factory=list)     # reads and writes that did not work, tried again: "<what>: <why>"


# --- reading the ledger ----------------------------------------------------------------------------------------------
def incidents(ledger: Ledger, key: str | None = None, source: str | None = None) -> list[Row]:
    """The incident rows Mandately opened from alerts, oldest first; only those of the alert `key`, and of the source
    `source` (its kind: each source of `alerts:` is one kind, STK-3042 M1), when given. A burst is an incident of
    each alert it lists."""
    return [r for r in ledger.rows(kind="incident") if r.data.get("key") and (key is None or key in _keys(r))
            and (source is None or r.data.get("source") == source)]


def _keys(row: Row) -> list[str]:
    """The alerts an incident is for: its own key, or the keys a burst lists."""
    return list(row.data.get("keys") or [row.data["key"]])


def open_one(ledger: Ledger, key: str, source: str | None = None) -> Row | None:
    """The alert's open incident, if it has one; of the source `source` when given."""
    return next((r for r in reversed(incidents(ledger, key, source)) if r.closed is None), None)


def named(data: dict) -> list[str]:
    """The incidents a unit's data names as the ones it fixes: its own `fixes_incident` (a change's land row) and its
    metadata's (a board issue, as Ops sets it on the fix it files). Each is an incident's issue key or its row id;
    several in one value are split at commas and spaces."""
    out: list[str] = []
    for raw in (data.get(MARK), (data.get("metadata") or {}).get(MARK)):
        items = raw if isinstance(raw, (list, tuple)) else str(raw or "").replace(",", " ").split()
        out += [s for s in (str(x).strip() for x in items) if s and s not in out]
    return out


def find(rows: list[Row], name: str) -> Row | None:
    """The incident a name from `named` points at, among `rows`: by its row id, else by its issue's key (with or
    without `board:`), in any case. None when no incident on the ledger has that name."""
    key = name.strip().lower()
    key = key[len("board:"):] if key.startswith("board:") else key
    return next((r for r in rows if r.id.lower() == key), None) or \
        next((r for r in rows if str(r.data.get("issue") or "").lower() == key), None)


def untriaged(ledger: Ledger) -> list[Row]:
    """Open incidents with no triage note on the board yet (writes off, or the board refused it): for core.health."""
    return [r for r in incidents(ledger) if r.closed is None and not r.data.get("note") and not r.data.get("triaged")]


def _firing_id(a: Alert, row: Row | None = None) -> str:
    """A firing's id among `row`'s firings: its start; in a burst, which lists several alerts, with its key."""
    when = a.started or a.ended
    fid = when.isoformat() if when else UNKNOWN
    return f"{a.key}@{fid}" if row is not None and row.data.get("keys") else fid


def _started(fid: str) -> bool:
    """A firing whose source gave its start (UNKNOWN, or a burst's `<key>@unknown`, has none)."""
    return fid != UNKNOWN and not fid.endswith("@" + UNKNOWN)


def _when(d: datetime | None) -> str:
    return f"{d.day} {d:%B %Y}, {d:%H:%M} UTC" if d else "a time the source does not say"


def _move(row: Row, to: str, at: datetime, event: str, reason: str, policy: PolicySet, ledger: Ledger,
          rule: str) -> None:
    """Move the incident to `to` (or keep it there) and record it once, under `event`."""
    frm = row.state
    row.state, row.updated = to, max(row.updated, at)
    if to == "closed":
        row.closed = row.closed or at
    ledger.put(row)
    ledger.record(Transition(row.id, at, to, asks.ASKER.id, asks.ASKER.type, from_state=frm, event=event,
                             verdict="record", rule=rule, reason=reason))


# --- a pass ---------------------------------------------------------------------------------------------------------------
def run(source: Alerts, conf: Settings, roles: list[Role], board, policy: PolicySet, ledger: Ledger, now: datetime,
        post: Post, writes: bool, start: datetime | None = None) -> Result:
    """One pass: read the source, open, note, resolve and close incidents, and file what is still to file."""
    res = Result()
    reading: Reading | None = None
    try:
        reading = source.firing()
    except Exception as err:  # noqa: BLE001 - a failed read resolves nothing and must not stop the pass
        res.failed.append(f"alerts firing now: {err}")
    cursor = f"{CURSOR}:{conf.source}"                 # each source its own (STK-3042 M1); the first pass of a
    since = ledger.cursor(cursor) or ledger.cursor(CURSOR)    # source starts from the one cursor of before
    since = (since - OVERLAP) if since else (start or now)
    cleared: list[Alert] = []
    read_cleared = False
    try:
        cleared = list(source.cleared(since, now)) if since < now else []
        read_cleared = True
    except Exception as err:  # noqa: BLE001 - the alerts firing now still count
        res.failed.append(f"alerts that fired and cleared: {err}")
    firing = {a.key: a for a in reading.alerts} if reading is not None else {}
    pending = _passes(firing, cleared, reading, conf, ledger, now)
    new: dict[str, Alert] = {}
    later: list[Alert] = []
    for a in [*firing.values(), *(a for a in cleared if a.key not in firing)]:
        if a.key in new:                        # a second firing of an alert whose incident this pass opens
            later.append(a)
        elif (got := _fired(a, conf, policy, ledger, now, since, pending)) is not None:
            new[a.key] = got
    _open(list(new.values()), conf, ledger, now)
    for a in later:
        _fired(a, conf, policy, ledger, now, since, pending)
    if reading is not None and reading.rules > 0:
        _quiet(firing, {a.key for a in cleared}, conf, policy, ledger, now, res)
    for row in [r for r in incidents(ledger, source=conf.source) if r.closed is None]:
        _closed(row, policy, ledger, now, res, board if resolves(source) else None)
    for row in incidents(ledger, source=conf.source) if conf.server is not None else ():
        _act(row, conf, ledger, now, writes)     # the replies the comments brought, sent once
    if writes and offers(board, "issues"):     # a board that cannot file an issue waits
        for row in [r for r in incidents(ledger, source=conf.source) if r.closed is None]:
            _post_all(row, conf, roles, board, policy, ledger, now, post, res)
    if writes and resolves(source):
        _resolve(source, conf, policy, ledger, now, res)
    if read_cleared and reading is not None:
        ledger.set_cursor(cursor, now)
    return res


def _remember(row: Row, fid: str, now: datetime, firing: bool, ledger: Ledger) -> bool:
    """Keep `fid` among the incident's firings, and when it fires now, that a pass saw it firing; True when `fid` is
    new to it."""
    firings = list(row.data.get("firings") or [])
    new = fid not in firings
    if new:
        row.data["firings"] = (firings + [fid])[-KEEP_FIRINGS:]
    if firing:
        row.data["seen_firing"] = now.isoformat()
    ledger.put(row)
    return new


def _passes(firing: dict, cleared: list[Alert], reading: Reading | None, conf: Settings, ledger: Ledger,
            now: datetime) -> set[str]:
    """The alerts not yet seen firing on `down_after` passes in a row, which open (or wake) nothing yet. Each alert's
    run is a ledger mark, counted once per pass time; a read that saw the source answer without it ends the run, and a
    failed or empty read leaves it as it is (CP tools/prod_watch.py:84 `step`, DOWN_AFTER). With `down_after` above 1,
    an alert that fired and cleared between two passes was seen firing on none."""
    if conf.down_after <= 1:
        return set()
    prefix = f"{DOWN}{conf.source}:"
    runs = ledger.marks(prefix)
    pending = {a.key for a in cleared if a.key not in firing}
    for key in firing:
        kept = json.loads(runs.get(prefix + key) or "{}")
        n = int(kept.get("n") or 0)
        if not kept.get("at") or datetime.fromisoformat(kept["at"]) < now:
            n = min(n + 1, conf.down_after)
            ledger.set_mark(prefix + key, json.dumps({"n": n, "at": now.isoformat()}))
        if n < conf.down_after:
            pending.add(key)
    if reading is not None and reading.rules > 0:
        for name in runs:
            if name[len(prefix):] not in firing:
                ledger.set_mark(name, None)
    return pending


def _resolved_at(row: Row, ledger: Ledger) -> datetime | None:
    if row.data.get("resolved_at"):
        return datetime.fromisoformat(row.data["resolved_at"])
    # a row resolved before `resolved_at` was kept: its last move to resolved
    return max((t.at for t in ledger.transitions(row.id) if t.to_state == "resolved"), default=None)


def _stale(row: Row, conf: Settings, ledger: Ledger, now: datetime) -> bool:
    """A resolved incident that stopped firing `refire_new_h` hours ago or more: a firing now is a new incident (CP
    tools/grafana_alerts.py:172 `plan`, REFIRE_NEW_H)."""
    if conf.refire_new_h is None or row.state != "resolved":
        return False
    at = _resolved_at(row, ledger)
    return at is not None and now - at >= timedelta(hours=conf.refire_new_h)


def _fired(a: Alert, conf: Settings, policy: PolicySet, ledger: Ledger, now: datetime, since: datetime,
           pending: set[str] = frozenset()) -> Alert | None:
    """An alert seen firing, now or between two passes: tell its open incident, or reopen the one that closed within
    `reopen_min`. Returns the alert when it opens a new incident, which the pass opens (`_open`)."""
    firing = a.ended is None
    rows = incidents(ledger, a.key, conf.source)
    latest = rows[-1] if rows else None
    seen = latest.data.get("seen_firing") if latest else None
    if a.started is None and not firing and seen and datetime.fromisoformat(seen) >= since:
        _remember(latest, _firing_id(a, latest), now, False, ledger)  # the end of a firing the last pass saw: not new
        return None
    row = open_one(ledger, a.key, conf.source)
    if row is not None and row.state == "resolved":
        if a.key in pending:
            return None                         # not yet `down_after` passes in a row: it stays resolved
        if _stale(row, conf, ledger, now) and _firing_id(a, row) not in (row.data.get("firings") or []):
            row = None                          # it stopped long enough ago: a new incident, linking this one
    if row is not None:
        fid = _firing_id(a, row)
        new = _remember(row, fid, now, firing, ledger)
        if firing:
            row.data["quiet"] = 0
            row.data["latest"] = {"at": now.isoformat(), "summary": a.summary, "severity": a.severity}
            ledger.put(row)
        if row.state == "resolved" and new:
            row.data.setdefault("again", []).append({"at": (a.started or now).isoformat(),
                                                     "cleared": a.ended.isoformat() if a.ended else None})
            ledger.put(row)
            if firing:                          # firing now: back to work; one that already stopped stays resolved
                _move(row, _back(row), now, f"{row.id}#again@{fid}", f"{a.name} fired again.", policy, ledger,
                      "incident.fired_again")
        return None
    known = next((r for r in rows if _firing_id(a, r) in (r.data.get("firings") or [])), None)
    if known is not None:
        _remember(known, _firing_id(a, known), now, firing, ledger)    # a closed incident took this firing already
        return None
    if a.key in pending:
        return None                             # not yet `down_after` passes in a row: nothing opens
    if latest is not None and latest.closed is not None and _flapping(latest, conf, now):
        _reopen(latest, a, policy, ledger, now)
        return None
    return a


def _back(row: Row) -> str:
    """The state an incident goes back to when it fires again: with whoever triages it, else waiting for one."""
    return "triaging" if row.data.get("ops") else ("waiting" if row.data.get("issue") else "open")


def _flapping(row: Row, conf: Settings, now: datetime) -> bool:
    """A firing within `reopen_min` of the incident's close reopens it (CP cp/watch/prod.py:116, REOPEN_MIN)."""
    return conf.reopen_min is not None and not row.data.get("smoke") and row.closed is not None and \
        now - row.closed <= timedelta(minutes=conf.reopen_min)


def _reopen(row: Row, a: Alert, policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Reopen a closed incident that fired again soon after its close: the same incident and issue, never a new one.
    Its issue goes back to todo and to Ops in the board's part of the pass (`_post_all`), with the flapping note."""
    fid, gap = _firing_id(a, row), max(0, int((now - row.closed).total_seconds() // 60))
    _remember(row, fid, now, a.ended is None, ledger)
    row.closed, row.outcome = None, None
    row.data.pop("at_source", None)             # its next close as done resolves its alerts again
    row.data.update({"quiet": 0, "reopened": now.isoformat(), "ask": None,
                     "latest": {"at": now.isoformat(), "summary": a.summary, "severity": a.severity}})
    row.data.setdefault("again", []).append({"at": (a.started or now).isoformat(),
                                             "cleared": a.ended.isoformat() if a.ended else None, "reopened": gap})
    ledger.put(row)
    _move(row, _back(row), now, f"{row.id}#reopened@{fid}",
          f"{a.name} fired again {gap} min after its incident closed (flapping): reopened.", policy, ledger,
          "incident.reopened")


def _open(alerts: list[Alert], conf: Settings, ledger: Ledger, now: datetime) -> None:
    """Open an incident for each alert this pass found new; more than `max_open` of them (smoke tests aside) open as
    one burst that lists them (CP tools/sentry_alerts.py:112 `plan`, MAX_OPEN)."""
    smoke = [a for a in alerts if a.labels.get(SMOKE[0]) == SMOKE[1]]
    rest = [a for a in alerts if a not in smoke]
    if conf.max_open is not None and len(rest) > conf.max_open:
        _open_burst(rest, conf, ledger, now)
        rest = []
    for a in [*smoke, *rest]:
        _open_one(a, conf, ledger, now)


def _open_one(a: Alert, conf: Settings, ledger: Ledger, now: datetime) -> None:
    rows = incidents(ledger, a.key, conf.source)
    latest = rows[-1] if rows else None
    fid, firing = _firing_id(a), a.ended is None
    at = a.started or a.ended or now
    rid = f"incident:{conf.source}:{a.key}@{fid if fid != UNKNOWN else now.isoformat()}"
    smoke = a.labels.get(SMOKE[0]) == SMOKE[1]
    row = Row(id=rid, kind="incident", state="open", opened=min(at, now), updated=now, owner="owner",
              refs=[latest.id] if latest else [],
              data={"key": a.key, "source": conf.source, "name": a.name, "severity": a.severity, "summary": a.summary,
                    "labels": dict(a.labels), "links": list(a.links), "started": a.started.isoformat() if a.started
                    else None, "cleared": a.ended.isoformat() if a.ended else None, "firings": [fid],
                    "seen_firing": now.isoformat() if firing else None, "quiet": 0, "last_read": None,
                    "issue": None, "note": None, "ops": None, "smoke": smoke,
                    "previous": (latest.data.get("issue") if latest else None)})
    ledger.put(row)
    what = f"{a.name} fired" + (f" ({a.severity})" if a.severity else "") + \
           (f" and stopped at {_when(a.ended)}" if a.ended else "") + "."
    ledger.record(Transition(rid, now, "open", asks.ASKER.id, asks.ASKER.type, event=f"{rid}#fired", verdict="record",
                             rule="incident.fired", reason=what))


def _open_burst(alerts: list[Alert], conf: Settings, ledger: Ledger, now: datetime) -> None:
    """One incident for the alerts of a burst: it lists each, answers to each one's key, and stops once none fires."""
    key = f"burst@{now.isoformat()}"
    rid = f"incident:{conf.source}:{key}"
    starts = [a.started for a in alerts if a.started]
    ended = [a.ended for a in alerts]
    before = [r for a in alerts if (r := next(reversed(incidents(ledger, a.key, conf.source)), None)) is not None]
    name = f"A burst of {len(alerts)} {conf.source} alerts"
    row = Row(id=rid, kind="incident", state="open", opened=min([*starts, now]), updated=now, owner="owner",
              refs=sorted({r.id for r in before}),
              data={"key": key, "keys": [a.key for a in alerts], "source": conf.source, "name": name,
                    "severity": ", ".join(sorted({a.severity for a in alerts if a.severity})),
                    "summary": f"{len(alerts)} alerts fired in one pass, more than `max_open` ({conf.max_open}): one "
                               "incident for all of them.",
                    "labels": {}, "links": [], "started": min(starts).isoformat() if starts else None,
                    "cleared": max(ended).isoformat() if all(ended) else None,
                    "firings": [f"{a.key}@{_firing_id(a)}" for a in alerts],
                    "seen_firing": now.isoformat() if not all(ended) else None, "quiet": 0, "last_read": None,
                    "issue": None, "note": None, "ops": None, "smoke": False, "previous": None,
                    "alerts": [{"key": a.key, "name": a.name, "severity": a.severity, "summary": a.summary,
                                "links": list(a.links), "started": a.started.isoformat() if a.started else None,
                                "cleared": a.ended.isoformat() if a.ended else None} for a in alerts]})
    ledger.put(row)
    ledger.record(Transition(rid, now, "open", asks.ASKER.id, asks.ASKER.type, event=f"{rid}#fired", verdict="record",
                             rule="incident.burst", reason=row.data["summary"]))


def _quiet(firing: dict, flapped: set, conf: Settings, policy: PolicySet, ledger: Ledger, now: datetime,
           res: Result) -> None:
    """Count, for each open incident, the passes in a row the source answered without its alert; resolve it at
    `resolve_after`. A re-read at the same time counts once. Only this source's incidents: another source's answer
    says nothing of them."""
    for row in [r for r in incidents(ledger, source=conf.source) if r.closed is None]:
        last = row.data.get("last_read")
        if last and datetime.fromisoformat(last) >= now:
            continue
        row.data["last_read"] = now.isoformat()
        if any(key in firing or key in flapped for key in _keys(row)):
            row.data["quiet"] = 0               # it fired in this pass's window
            ledger.put(row)
            continue
        row.data["quiet"] = int(row.data.get("quiet") or 0) + 1
        if not all(_started(f) for f in row.data.get("firings") or []):
            row.data["firings"] = [f for f in row.data["firings"] if _started(f)]     # its next firing is a new one
        ledger.put(row)
        if row.state != "resolved" and row.data["quiet"] >= conf.resolve_after:
            row.data["resolved_note"] = None
            row.data["resolved_at"] = now.isoformat()       # refire_new_h counts from here
            ledger.put(row)
            _move(row, "resolved", now, f"{row.id}#resolved@{now.isoformat()}",
                  f"Stopped firing: {row.data['source']} answered without it for {row.data['quiet']} passes.",
                  policy, ledger, "incident.resolved")
            res.resolved += 1
            ask = ledger.get(row.data["ask"]) if row.data.get("ask") else None
            if ask is not None and ask.data.get("rule") == SERVER:     # a server's ask is about it firing
                _end_ask(row, "it stopped firing first.", now, ledger)
                row.data["ask"] = None                  # a firing after this asks again
                ledger.put(row)
    for row in incidents(ledger, source=conf.source):      # a closed one with no start to tell its firings apart
        if row.closed is not None and not all(_started(f) for f in row.data.get("firings") or []) and \
                not any(key in firing for key in _keys(row)):
            row.data["firings"] = [f for f in row.data["firings"] if _started(f)]
            ledger.put(row)


def _closed(row: Row, policy: PolicySet, ledger: Ledger, now: datetime, res: Result, board=None) -> None:
    """Close the incident when its issue closed on the board, with the issue's outcome; and close the owner's ask once
    someone was assigned the issue. With `board` (a source that resolves), an issue marked a duplicate hands the
    incident to the original instead (`_original`)."""
    for _ in range(HOPS):
        issue = row.data.get("issue")
        req = ledger.get(f"board:{issue}") if issue else None
        if req is None:
            return
        reopened = row.data.get("reopened")
        if req.closed is None or (reopened and req.closed <= datetime.fromisoformat(reopened)):
            break
        if board is None or req.outcome == _done_state(req, policy):
            break
        try:
            of = _original(issue, board)
        except Exception as err:  # noqa: BLE001 - read again on the next pass, the incident open until then
            res.failed.append(f"incident {row.data.get('name')}, whether {issue} is a duplicate: {err}")
            return
        if of is None:
            break
        row.data["issue"] = of
        row.data.setdefault("duplicates", []).append(issue)
        row.refs = [f"board:{of}", *[r for r in row.refs if r != f"board:{of}"]]
        ledger.put(row)
        _move(row, row.state, now, f"{row.id}#duplicate:{issue}", f"{issue} was marked a duplicate of {of}: the "
              f"incident follows {of}, and closes when it closes.", policy, ledger, "incident.duplicate")
    else:
        return                                  # handed on HOPS times: the next pass reads the last original
    if req.closed is not None and not (reopened and req.closed <= datetime.fromisoformat(reopened)):
        outcome = req.outcome or req.state
        row.outcome = outcome
        _move(row, "closed", req.closed, f"{row.id}#closed", f"{issue} closed: {outcome}.", policy, ledger,
              "incident.closed")
        _end_ask(row, f"{issue} closed first.", req.closed, ledger)
        res.closed += 1
        return
    if row.state == "waiting" and req.data.get("assignee") and req.closed is None:
        row.data["ops"] = str(req.data["assignee"])
        row.owner = str(req.data["assignee"])
        ledger.put(row)
        _move(row, "triaging", max(row.updated, now), f"{row.id}#assigned", f"{issue} was assigned to "
              f"{req.data['assignee']}.", policy, ledger, "incident.assigned")
        _end_ask(row, f"{issue} was assigned first.", now, ledger, server=False)


def _original(issue: str, board) -> str | None:
    """The issue `issue` was marked a duplicate of, when that mark was its last move of status on the board (CP
    tools/sentry_alerts.py:118 `follow_close`: STK-2159, cancelled as a duplicate of STK-2158, would have left its
    Sentry issue unresolved for good); None for any other cancel."""
    moves = [e for e in board.history(issue) if e.kind == "issue.status"]
    of = str(moves[-1].data.get("duplicate_of") or "") if moves else ""
    return of if of and of != issue else None


def _done_state(req: Row, policy: PolicySet) -> str:
    from mandately.core import closing     # core.closing imports what imports this module
    return closing.done_state(req, policy)


def resolves(source) -> bool:
    """Whether an alerts source offers a resolve (adapters.base Alerts `resolves`)."""
    return getattr(source, "resolves", False) is True


def _resolve(source, conf: Settings, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """Each alert of an incident that closed as done, resolved at its source once (`data.at_source`), unless a later
    incident took it; a failing streak said once (`_streak`)."""
    rows = incidents(ledger, source=conf.source)
    todo = []
    for row in rows:
        if row.closed is None or not _closed_done(row, policy, ledger):
            continue
        done = row.data.get("at_source") or {}
        todo += [(row, key) for key in _keys(row) if key not in done and not _taken(row, key, rows)]
    failed, err = 0, None
    for row, key in todo:
        try:
            how = source.resolve(key)
        except Exception as e:  # noqa: BLE001 - tried again on the next pass
            failed, err = failed + 1, str(e)[:300]
            continue
        row.data.setdefault("at_source", {})[key] = how
        ledger.put(row)
        ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                 event=f"{row.id}#at_source:{key}@{row.closed.isoformat()}", verdict="record",
                                 rule="incident.resolved_at_source",
                                 reason=f"{key} resolved at {conf.source} {how}, as its incident closed as done."))
        res.at_source += 1
    _streak(conf.source, failed, err, ledger, now)


def _closed_done(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Whether the incident closed as done: its outcome is the done state of its issue's kind."""
    if row.data.get("smoke") or not row.outcome:
        return False
    req = ledger.get(f"board:{row.data.get('issue')}")
    return row.outcome == (_done_state(req, policy) if req is not None else policy.done_state)


def _taken(row: Row, key: str, rows: list[Row]) -> bool:
    """Whether an incident opened after `row` has the alert `key`: that one resolves it when it closes as done."""
    return any(r.opened > row.opened and key in _keys(r) for r in rows if r.id != row.id)


def _streak(source: str, failed: int, err: str | None, ledger: Ledger, now: datetime) -> None:
    """One notice once resolving at `source` has failed on every pass for RESOLVE_FAIL_MIN minutes, and one when a pass
    resolves everything again (CP tools/sentry_alerts.py:251 `resolve_streak`, STK-2093)."""
    from mandately.core import said
    name = RESOLVING + source
    raw = ledger.marks(name).get(name)
    was = json.loads(raw) if raw else None
    if not failed:
        if was is not None:
            if was.get("told"):
                said.say(ledger, f"Resolving alerts at {source} works again: the incidents closed as done have "
                         "their alerts resolved there.", job="watch", now=now)
            ledger.set_mark(name, None)
        return
    was = was or {"since": now.isoformat()}
    was["error"] = err
    if not was.get("told") and now - datetime.fromisoformat(was["since"]) >= timedelta(minutes=RESOLVE_FAIL_MIN):
        said.say(ledger, f"Resolving alerts at {source} has failed since {_when(datetime.fromisoformat(was['since']))}"
                 f". Alerts of incidents closed as done still unresolved there: {failed}.", err or "", job="watch",
                 now=now)
        was["told"] = True
    ledger.set_mark(name, json.dumps(was, sort_keys=True))


def _end_ask(row: Row, why: str, at: datetime, ledger: Ledger, server: bool = True) -> None:
    """Close the incident's ask, when it is still open or unposted; a server's ask too unless `server` is False (it is
    asked whether or not anyone triages the incident)."""
    ask_id = row.data.get("ask")
    ask = ledger.get(ask_id) if ask_id else None
    if ask is None or ask.closed is not None or (not server and ask.data.get("rule") == SERVER):
        return
    frm = ask.state
    at = max(ask.updated, at)
    ask.state, ask.closed, ask.outcome, ask.updated = "moved", at, "moved", at
    ledger.put(ask)
    ledger.record(Transition(ask.id, at, "moved", asks.ASKER.id, asks.ASKER.type, from_state=frm,
                             event=f"{row.id}#ask-moved", verdict="record", rule="ask.moved",
                             reason=f"Nobody needs asking any more: {why}"))


# --- the board ------------------------------------------------------------------------------------------------------------
def ops_agent(roles: list[Role], board) -> tuple[str | None, str | None]:
    """(the board's id of the agent that acts as Ops, None) or (None, why there is none). Raises when the board's
    people cannot be read: that is tried again, never taken as no agent."""
    role = next((r for r in roles if r.name.lower() == OPS), None)
    if role is None:
        return None, "Your role register has no Ops role: it is retired (roles/ops.md)."
    if role.agent is None:
        return None, "Your Ops role is done by Mandately itself, not by an agent (roles/ops.md)."
    found = core_agents.named(role.agent, board.people())
    if found is None:
        return None, f"Your role register names the agent {role.agent} for Ops, and your board has no agent of that name."
    return found.id, None


def _post_all(row: Row, conf: Settings, roles: list[Role], board, policy: PolicySet, ledger: Ledger, now: datetime,
              post: Post, res: Result) -> None:
    """File the incident's issue, post its triage note and its other notes, and ask the owner when nobody triages it:
    each once, whatever is still to do."""
    if row.data.get("issue") and row.data.get("unset"):
        _set_unset(row, board, ledger, res)
    try:
        if not row.data.get("issue"):
            _file(row, conf, roles, board, policy, ledger, now, res)
            res.filed += 1
        issue = row.data["issue"]
        if not row.data.get("note"):
            row.data["note"] = board.comment(issue, triage_note(row, conf)) or "posted"
            ledger.put(row)
            ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                     event=f"{row.id}#note", verdict="record", rule="incident.noted",
                                     reason=f"The triage note is on {issue}."))
            res.notes += 1
        if row.data.get("smoke"):
            _smoke(row, board, policy, ledger, now, res)
            return
        for again in row.data.get("again") or []:
            if not again.get("noted"):
                if again.get("reopened") is not None and not again.get("moved"):
                    _back_on_board(row, roles, board, policy, ledger, now)
                    again["moved"] = True
                    ledger.put(row)
                board.comment(issue, again_note(row, again))
                again["noted"] = True
                ledger.put(row)
                res.notes += 1
        if row.state == "resolved" and row.data.get("resolved_note") is None:
            board.comment(issue, resolved_note(row))
            row.data["resolved_note"] = now.isoformat()
            ledger.put(row)
            res.notes += 1
        for said in (row.data.get("replies") or {}).values():
            if said.get("answer") and not said.get("noted"):     # one note per reply (CP prod.py:71 owed_reply)
                board.comment(issue, reply_note(said, conf))
                said["noted"] = now.isoformat()
                ledger.put(row)
                res.notes += 1
    except NotImplementedError:
        return                                  # this board cannot write: it waits
    except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
        res.failed.append(f"incident {row.data.get('name')}: {err}")
        return
    if conf.server is not None:
        _ask_server(row, conf, policy, ledger, now, post, res)
        return
    if row.state != "waiting":
        return
    ask = ledger.get(row.data["ask"]) if row.data.get("ask") else None
    if not row.data.get("ask"):
        _ask_owner(row, conf, policy, ledger, now, post, res)
    elif conf.reask_min is not None and ask is not None and ask.state == "open" and ask.closed is None and \
            now - ask.opened >= timedelta(minutes=conf.reask_min):
        _ask_owner(row, conf, policy, ledger, now, post, res, before=ask)     # CP cp/watch/prod.py:230, REASK_MIN


def _back_on_board(row: Row, roles: list[Role], board, policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """A reopened incident's issue back to todo, given to the Ops agent again (the board's `assign` moves it to todo in
    the same write); with no Ops agent, moved to todo for whoever held it, and the owner is asked. A board that can do
    neither keeps the issue where it is: the flapping note still says it reopened."""
    issue = row.data["issue"]
    ops, _ = ops_agent(roles, board)
    if ops and offers(board, "runs"):
        board.assign(issue, ops)
        row.data["ops"], row.owner = ops, ops
        ledger.put(row)
        if row.state == "waiting":
            _move(row, "triaging", now, f"{row.id}#assigned@{row.data['reopened']}", f"{issue} was given to {ops} "
                  "again.", policy, ledger, "incident.assigned")
    elif offers(board, "issues"):
        board.move_issue(issue, next((st["key"] for st in board.statuses() if st.get("category") == "todo"), "todo"))


def _file(row: Row, conf: Settings, roles: list[Role], board, policy: PolicySet, ledger: Ledger, now: datetime,
          res: Result) -> None:
    ops, why = (None, "A smoke test is filed unassigned.") if row.data.get("smoke") else ops_agent(roles, board)
    name, labels = row.data["name"], row.data.get("labels") or {}
    title = f"Incident: {name}" + (f" ({labels['environment']})" if labels.get("environment") else "")
    lines = [row.data.get("summary") or f"{name} fired.", "",
             f"Filed by Mandately from the {row.data['source']} alert `{row.data['key']}`. The triage note below says "
             "what to do."] if row.data["source"] != PERSON else \
        [f"{row.data.get('by')} opened this incident.", "", "The triage note below says what to do."]
    if row.data.get("previous"):
        lines.append(f"It fired before: {row.data['previous']}.")
    try:
        issue = board.file_issue(title, "\n".join(lines), project=conf.project, assignee=ops,
                                 metadata=conf.metadata or None)
    except PartlyFiled as err:                  # the issue exists: keep its key, set the rest on a later pass
        issue = err.key
        row.data["unset"] = err.unset
        res.failed.append(f"incident {name}: {err}")
    row.data.update({"issue": issue, "ops": ops, "no_ops": why})
    row.owner = ops or "owner"
    row.refs = [f"board:{issue}", *[r for r in row.refs if r != f"board:{issue}"]]
    ledger.put(row)
    to = "triaging" if ops else "waiting"
    if row.data.get("smoke"):
        to = "open"
    _move(row, to, now, f"{row.id}#filed", f"Filed as {issue}" + (f", assigned to {ops}." if ops else ", unassigned."),
          policy, ledger, "incident.filed")


def _set_unset(row: Row, board, ledger: Ledger, res: Result) -> None:
    """Set the metadata the board did not take when it filed the incident's issue, on that same issue."""
    issue, unset = row.data["issue"], row.data["unset"]
    try:
        if not offers(board, "issues"):
            raise NotImplementedError(f"{issue} is filed without its metadata {', '.join(unset)}, and this board "
                                      "cannot set it")
        board.set_metadata(issue, unset)
    except Exception as err:  # noqa: BLE001 - tried again on the next pass, on the same issue
        res.failed.append(f"incident {row.data.get('name')}, {issue}: {err}")
        return
    row.data.pop("unset")
    ledger.put(row)


def _smoke(row: Row, board, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """A smoke test proved its path: it closes itself, on the ledger and, where the board can, on the board."""
    row.outcome = "smoke test"
    _move(row, "closed", now, f"{row.id}#smoke", "A smoke test: it reached the board, so it closes itself.", policy,
          ledger, "incident.smoke_test")
    res.closed += 1
    if offers(board, "issues"):
        try:
            board.close_step(row.data["issue"])
        except Exception as err:  # noqa: BLE001 - the ledger is closed; the issue then waits for a person
            res.failed.append(f"closing the smoke test {row.data['issue']}: {err}")


def _ask_server(row: Row, conf: Settings, policy: PolicySet, ledger: Ledger, now: datetime, post: Post,
                res: Result) -> None:
    """When a server's incident is asked (`_ask_owner`): while it fires, once, then on `reask_min` while its ask has no
    answer, or that long after the reply (CP cp/watch/prod.py:46 `asked_at`, a reply restarts the clock)."""
    if row.state not in ("open", "triaging", "waiting") or row.data.get("smoke"):
        return                                  # it stopped firing: its ask closed then
    ask = ledger.get(row.data["ask"]) if row.data.get("ask") else None
    if ask is None:
        _ask_owner(row, conf, policy, ledger, now, post, res)
    elif conf.reask_min is None:
        return
    elif ask.closed is None:
        if ask.state == "open" and now - ask.opened >= timedelta(minutes=conf.reask_min):
            _ask_owner(row, conf, policy, ledger, now, post, res, before=ask)
    elif now - datetime.fromisoformat(ask.data.get("said_at") or ask.closed.isoformat()) >= \
            timedelta(minutes=conf.reask_min):
        _ask_owner(row, conf, policy, ledger, now, post, res, again=True)


def _server(conf: Settings) -> tuple[str | None, str | None, str | None]:
    """(Hetzner's id of the server `server` names, its status, None) or (None, None, why it could not be read): the
    one thing a server's ask reads (CP tools/prod_watch.py:89-91, `start` when it is off)."""
    if conf.servers is None:
        return None, None, "this machine has no Hetzner connection"
    try:
        found = conf.servers.find(conf.server)
    except Exception as err:  # noqa: BLE001 - a failed read is asked about as unknown, never as off
        return None, None, str(err)[:160] or type(err).__name__
    if found is None:
        return None, None, f"your Hetzner project has no server {conf.server}"
    return found.id, found.state, None


def _ask_owner(row: Row, conf: Settings, policy: PolicySet, ledger: Ledger, now: datetime, post: Post, res: Result,
               before: Row | None = None, again: bool = False) -> None:
    """An ask on an incident's issue: to the owner when nobody triages it, once, and with `reask_min` again every so
    many minutes while it still fires and the ask before is unanswered, with what the source says now; the new ask
    closes the one before it (`repeated`). With `server`, it is a server's ask instead (`_server_ask`), put to one
    of the people who hold `prod`; `again` is one after a reply. Each ask of an incident is its own row, marked with the
    incident."""
    issue = row.data["issue"]
    latest, firings = row.data.get("latest") or {}, len(row.data.get("firings") or [])
    now_said = (f" Still firing at {_when(datetime.fromisoformat(latest['at']))}"
                + (f": {latest['summary']}" if latest.get("summary") else "") + f". It fired {firings} "
                + ("time" if firings == 1 else "times") + " since it opened.") if (before is not None or again) \
        and latest else ""
    if conf.server is not None:
        ask = _server_ask(row, conf, policy, now, now_said)
    else:
        again_in = f", and you are asked again in {conf.reask_min} minutes while it fires" if conf.reask_min else ""
        ask = asks.Ask(ref=issue, needs="owner", who=[p for p in policy.owner if not policy.is_agent(p)],
                       what=f"The incident {row.data['name']} on {issue} " + ("still has" if before else "has")
                            + " nobody to triage it.",
                       why=f"{row.data.get('no_ops') or 'Your rules name no agent for Ops.'} So {issue} opened "
                           "unassigned." + now_said,
                       move=(f"assign {issue} to whoever triages it", "this ask closes"),
                       recommended=f"assign {issue} to whoever triages it",
                       options=[("hold", "it stays unassigned, and this ask closes")],
                       if_no_answer=f"{issue} stays open and unassigned"
                                    + (again_in or ". Nobody is asked again about it") + ".")
    if before is not None and before.state == "open":
        ask = replace(ask, replaces=before.id)      # the ask it closes as `repeated` is not its repeat (core.asks)
    who, rule = ask.who, SERVER if conf.server is not None else "incident.no_ops"
    first = f"{row.id}#" + ("server" if conf.server is not None else "ops")     # a later ask is known by its time
    asked = ledger.get(asks.row_id(issue, Event("board", "incident", now, issue, asks.ASKER, id=first)))
    eid = first if asked is None else f"{first}@{now.isoformat()}"
    raised = Event("board", "incident", now, issue, asks.ASKER, id=eid)
    try:
        comment, why = post(issue, ask.text(), who, ask)
    except NotImplementedError:
        return
    if why is None:
        made = asks.opened(ask, raised, rule, comment, now, ledger)
        res.notes += 1
    else:                                       # on the ledger, so the watch's next pass tries again
        made = asks.turned_away(ask, raised, rule, why.split(":", 1)[0], now, ledger)
        res.failed.append(f"{issue}: {why}")
    made.data["incident"] = row.id
    ledger.put(made)
    if before is not None:
        frm = before.state
        before.state, before.closed, before.outcome = "repeated", now, "repeated"
        before.updated = max(before.updated, now)
        ledger.put(before)
        ledger.record(Transition(before.id, now, "repeated", asks.ASKER.id, asks.ASKER.type, from_state=frm,
                                 event=f"{eid}#ask-repeated", verdict="record", rule="ask.repeated",
                                 reason="A later ask about the same incident took its place."))
    row.data["ask"] = made.id
    ledger.put(row)


def _server_ask(row: Row, conf: Settings, policy: PolicySet, now: datetime, now_said: str) -> asks.Ask:
    """A server's ask: `start` when Hetzner reads the server off, else `reset`, and `wait`, for the people who hold
    `prod` (CP tools/prod_watch.py:89-142 `classify`, `ask_text`; with no other evidence, `reset` is recommended as its
    `unreachable` kind does). What Hetzner said is kept on the row (`data.server`), for the reply's act."""
    issue, name, ref = row.data["issue"], row.data["name"], conf.server
    sid, state, why_not = _server(conf)
    row.data["server"] = {"ref": ref, "id": sid, "status": state, "read": now.isoformat(), "why": why_not}
    off = state == STOPPED
    said = (f"Hetzner could not say how the server {ref} is: {why_not}." if why_not else
            f"Hetzner shows the server {ref} {'off' if off else state}.")
    nobody = (f" {row.data.get('no_ops') or 'Your rules name no agent for Ops.'} So {issue} has nobody to triage it."
              if row.state == "waiting" else "")
    act = ("start", "Mandately asks Hetzner to power the server on") if off else \
        ("reset", "Mandately asks Hetzner to reset the server: a hard power cycle, as if its power was cut")
    again = (f", and you are asked again in {conf.reask_min} minutes while it fires" if conf.reask_min else
             ". Nobody is asked again about it")
    return asks.Ask(ref=issue, needs=PROD, who=[p for p in asks.holders(policy, PROD) if not policy.is_agent(p)],
                    what=f"The incident {name} on {issue} fires. {said}",
                    why=f"A {act[0]} touches production, so it waits for a person who holds `{PROD}`.{nobody}"
                        + now_said,
                    options=[act, ("wait", "nothing is done")], recommended=act[0],
                    if_no_answer=f"Nothing is done{again}. This ask closes when the alert stops firing.",
                    own_replies=True)


# --- a server's replies -----------------------------------------------------------------------------------------------
def _word(text: str) -> str | None:
    """The reply word a comment's first line is (`reset`, `start`, `wait`), alone or with a note after a colon or a
    spaced hyphen, as core.zoom `reply` reads its words; else None."""
    lines = [ln for ln in str(text or "").strip().splitlines() if ln.strip()]
    m = commands._FIRST.match(lines[0].strip()) if lines else None
    rest = commands._STRIP.sub("", m.group("rest") or "").strip() if m else ""
    if m is None or (rest and not (rest.startswith(":") or rest.startswith("- "))):
        return None
    word = m.group("word").lower()
    return word if word in REPLIES else None


def reply(row: Row, text: str) -> str | None:
    """The reply a server's open ask (`row`, its rule `incident.server`) takes from a comment `text`: one of its own
    replies, as `_word` reads it; else None. The stack's word path takes the same (core.words `ask_reply`)."""
    if row.closed is not None or row.state != "open" or row.data.get("rule") != SERVER:
        return None
    word = _word(text)
    return word if word in (row.data.get("replies") or []) else None


def track(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """Read a comment on an incident's issue for a reply to its server's open ask, once (`t`, the comment's own
    transition; None when it was recorded already). A reply from a person who holds `prod`, said after the ask, closes
    the ask with it (`ask.<word>`) and is kept on the incident's row (`data.replies`) for the pass to act on. Anyone
    else's, an agent's, one in an edited comment, or a reply the ask does not offer is recorded as refused on the
    issue's row, and changes nothing. Returns the transition it recorded."""
    if t is None or event.kind != "issue.comment":
        return None
    word = _word(str(event.data.get("text") or ""))
    if word is None:
        return None
    open_asks = [r for r in asks.waiting(event.ref, ledger) if r.data.get("rule") == SERVER and r.state == "open"]
    if not open_asks:
        return None
    ask = max(open_asks, key=lambda r: (r.opened, r.id))
    if event.at < ask.opened:
        return None                             # said before the ask: no reply to it (CP prod_watch.py:136)
    who = policy.person(event.actor.id)
    offered = list(ask.data.get("replies") or [])
    why = None
    if event.data.get("edited"):
        why = f"`{word}` is in an edited comment, so it changes nothing. Say it in a new one."
    elif event.actor.type != "person" or policy.is_agent(who):
        why = f"{who} is not a person; only a person who holds `{PROD}` may say `{word}`, so it changes nothing."
    elif not policy.has_role(who, PROD):
        why = f"{who} said `{word}` without holding `{PROD}`, so it changes nothing."
    elif word not in offered:
        why = (f"`{word}` is not a reply this ask offers ({', '.join(f'`{r}`' for r in offered)}), so it changes "
               "nothing.")
    if why is not None:
        row = ledger.get(t.row_id)
        if row is None:
            return None
        out = Transition(row_id=row.id, at=t.at, to_state=row.state, from_state=row.state, actor=t.actor,
                         actor_type=t.actor_type, event=f"{t.event}#incident:{word}", verdict="refuse",
                         rule=f"incident.{word}", reason=why)
        return out if ledger.record(out) else None
    said = Transition(ask.id, event.at, ask.state, who, "person", event=event.id, rule=f"incident.{word}",
                      data=given_in(event))
    asks.answered(ask, said, ledger)
    incident = ledger.get(str(ask.data.get("incident") or ""))
    if incident is not None:
        incident.data.setdefault("replies", {})[event.id] = {"word": word, "by": who, "said_at": event.at.isoformat(),
                                                             "ask": ask.id, "answer": None, "sending": None,
                                                             "noted": None}
        ledger.put(incident)
    return said


def _act(row: Row, conf: Settings, ledger: Ledger, now: datetime, writes: bool) -> None:
    """Carry out each reply the incident's row keeps that has no answer yet, once (CP cp/watch/prod.py:203-229):
    `reset` or `start` sent to Hetzner, marked as sending before the call, so a pass that fails after it never sends it
    again; with writes off or no Hetzner connection, nothing is sent; `wait` sends nothing. Each ends in a transition
    on the incident's row, `incident.<word>`, carrying the answer."""
    for cid, said in (row.data.get("replies") or {}).items():
        if said.get("answer"):
            continue
        word = said["word"]
        if word == "wait":
            said["answer"] = "waited"
        elif said.get("sending"):
            said["answer"] = "unknown"          # an earlier pass sent it and stopped before it kept the answer
        elif not writes:
            said["answer"] = "off"
        elif conf.servers is None:
            said["answer"] = "none"
        else:
            said["sending"] = now.isoformat()
            ledger.put(row)
            said["answer"], said["error"] = _send(row, conf, word)
        ledger.put(row)
        _move(row, row.state, now, f"{row.id}#{word}@{cid}", f"{said['by']} said `{word}`: {_answer(said)}.", None,
              ledger, f"incident.{word}")


def _send(row: Row, conf: Settings, word: str) -> tuple[str, str | None]:
    """Tell Hetzner: ("accepted", None) or ("failed", Hetzner's message)."""
    try:
        sid = (row.data.get("server") or {}).get("id")
        if not sid:
            found = conf.servers.find(conf.server)
            if found is None:
                return "failed", f"your Hetzner project has no server {conf.server}"
            sid = found.id
        (conf.servers.reset if word == "reset" else conf.servers.start)(sid)
    except Exception as err:  # noqa: BLE001 - Hetzner's refusal is the answer, said in the note
        return "failed", str(err)[:160] or type(err).__name__
    return "accepted", None


def _answer(said: dict) -> str:
    """What came of a reply, as its transition and its note say it."""
    act, answer = ("reset" if said["word"] == "reset" else "poweron"), said["answer"]
    if answer == "unknown":
        sent = _when(datetime.fromisoformat(said["sending"]))
        return f"sent to Hetzner ({act}) at {sent}, and its answer was not kept"
    return {"waited": "nothing done",
            "accepted": f"sent to Hetzner ({act}): accepted",
            "failed": f"sent to Hetzner ({act}): FAILED: {said.get('error')}",
            "off": "nothing sent: Mandately's writes are off",
            "none": "nothing sent: this machine has no Hetzner connection (HCLOUD_TOKEN)"}[answer]


# --- what a person reads ------------------------------------------------------------------------------------------------
def triage_note(row: Row, conf: Settings) -> str:
    """The triage note on an incident's issue: what fired, since when, where to look, and how to close it."""
    d = row.data
    started = datetime.fromisoformat(d["started"]) if d.get("started") else None
    labels = ", ".join(f"{k}={v}" for k, v in sorted((d.get("labels") or {}).items())) or "none"
    lines = [f"Triage note: {d['name']}" + (f", opened by {d.get('by')}." if d.get("source") == PERSON else " fired."), "",
             f"- Severity: {d.get('severity') or 'not given'}",
             f"- Since: {_when(started)}"]
    if d.get("cleared"):
        lines.append(f"- It stopped firing at {_when(datetime.fromisoformat(d['cleared']))}, before Mandately read it.")
    lines.append(f"- Labels: {labels}")
    lines += [f"- {link}" for link in d.get("links") or []]
    for one in d.get("alerts") or []:          # a burst lists each of its alerts
        lines.append(f"- {one['name']}" + (f" ({one['severity']})" if one.get("severity") else "")
                     + (f": {one['summary']}" if one.get("summary") else "")
                     + "".join(f" {link}" for link in one.get("links") or []))
    if d.get("previous"):
        lines.append(f"- It fired before: {d['previous']}.")
    lines.append("")
    if d.get("smoke"):
        lines += ["This is a smoke test. It shows that an alert reaches your board, and it closes itself."]
        return "\n".join(lines)
    lines.append(f"Follow the triage guide in `{conf.triage}`." if conf.triage else
                 "Your rules name no triage guide. To add one, set `triage` under `alerts` in connections.yml.")
    lines += ["Read production and change nothing. Say here what you found and the likely cause. File the fix as its "
              f"own issue, with the metadata `{MARK}` set to {d.get('issue') or 'this issue'}. Your reports then "
              "count the deploy it fixes.",
              "To close it, write the outcome here and move this issue to done. Mandately notes here when the alert "
              "fires again or stops firing."]
    if conf.server is not None:
        lines.append(f"Mandately asks the people who hold `{PROD}` here whether to reset or start the server "
                     f"{conf.server}, or wait. Those replies are theirs, and Mandately carries them out: leave the "
                     "server to them.")
    return "\n".join(lines)


def again_note(row: Row, again: dict) -> str:
    at = datetime.fromisoformat(again["at"])
    text = f"{row.data['name']} fired again at {_when(at)}."
    if again.get("cleared"):
        text += f" It stopped again at {_when(datetime.fromisoformat(again['cleared']))}."
    if again.get("reopened") is not None:
        text += (f" That is {again['reopened']} min after this incident closed, so it is flapping: Mandately reopened "
                 "this issue rather than open a new incident.")
    return text


def reply_note(said: dict, conf: Settings) -> str:
    """The note on a reply to a server's ask, one per reply (CP cp/watch/prod.py:203-229)."""
    word = said["word"]
    again = f", asked again in {conf.reask_min} min if it still fires" if conf.reask_min else ""
    if said["answer"] == "waited":
        return f"`wait` noted: nothing done{again}."
    return (f"`{word}` {_answer(said)}. Mandately notes here when the alert stops firing" + again + ".")


def resolved_note(row: Row) -> str:
    return (f"{row.data['name']} stopped firing: {row.data['source']} answered without it for "
            f"{row.data.get('quiet')} passes in a row. This issue stays open until someone writes the outcome and "
            "closes it.")


# --- a person's words on an incident (STK-5767) ------------------------------------------------------------------------
PERSON = "person"           # the source of an incident a person opened: `incident <severity>: <name>`
ACTS = ("note", "triaged", "resolved", "closed", "fix")   # a person's words on an incident's issue, in the page's order
OPENS = "incident"          # on the control issue: `incident sev2: checkout fails` opens one
CLOSE = "incidents:close:"  # a mark per issue a person's `closed` closes on the board, until the board took it
FIXES = "fixes"             # on an incident's row: the issues and changes a person named as its fix, by key or ref
WORD = "incident.word."     # the rule of a person's word on an incident, `incident.word.<word>`, apart from Mandately's
_OPEN = re.compile(r"^\s*[*_`]*incident[*_`]*(?:\s+(?P<sev>[\w-]+(?: \d)?))?\s*:\s*(?P<name>\S.{0,199})$", re.I)
_FIX = re.compile(rf"^(?P<ref>{commands.CHANGE}|[A-Za-z][A-Za-z0-9_]*-\d+)[.!]*$")


def act(text: str) -> tuple[str, str] | None:
    """(the word, what follows it) a comment says on an incident's issue: `note: <words>` (its words, the lines below
    too), `triaged`, `resolved` or `closed`, alone or with a note after a colon or a spaced hyphen, and `fix <issue or
    change>` (`fix WX-59`, `fix acme/api#12`, its key in capitals); else None, as "Note to self" is a sentence."""
    lines = [ln for ln in str(text or "").strip().splitlines() if ln.strip()]
    m = commands._FIRST.match(lines[0].strip()) if lines else None
    if m is None or m.group("word").lower() not in ACTS:
        return None
    word, rest = m.group("word").lower(), commands._STRIP.sub("", m.group("rest") or "").strip()
    if word == "fix":
        found = _FIX.match(rest)
        ref = found.group("ref") if found else None
        return None if ref is None else (word, ref if "#" in ref or "@" in ref else ref.upper())
    if rest and not (rest.startswith(":") or rest.startswith("- ")):
        return None
    said = "\n".join([rest.lstrip(":-").strip(), *lines[1:]]).strip()
    return None if word == "note" and not said else (word, said)


def opening(text: str) -> tuple[str, str] | None:
    """(its severity, its name) for `incident <severity>: <name>` on a comment's first line (`incident: <name>` gives
    no severity), else None."""
    first = str(text or "").strip().splitlines()[0] if str(text or "").strip() else ""
    m = _OPEN.match(first)
    return None if m is None else ((m.group("sev") or "").strip().lower(), m.group("name").strip())


def of_issue(ledger: Ledger, ref: str) -> tuple[str, Row] | None:
    """(its kind, its row) for the incident whose issue is `ref`: `alert` for one Mandately opened from an alert or a
    person's word (the newest, the open one first), `main` for a red main's (core.mainline), `filed` for an issue a
    person filed under the `incident` playbook; None for an issue that is no incident's."""
    from mandately.core import mainline, playbooks
    key = str(ref or "").upper()
    mine = sorted((r for r in incidents(ledger) if str(r.data.get("issue") or "").upper() == key),
                  key=lambda r: (r.closed is None, r.opened))
    if mine:
        return "alert", mine[-1]
    red = [r for r in mainline.incidents(ledger) if str(r.data.get("issue") or "").upper() == key]
    if red:
        return "main", red[-1]
    row = ledger.get(f"board:{key}")
    if row is not None and row.kind == "request" and playbooks.named(row.data.get("playbook")) == "incident":
        return "filed", row
    return None


def said(text: str, ref: str, ledger: Ledger, control: str | None) -> tuple[str, str | None] | None:
    """(the word, why it changes nothing, else None) for a person's word on an incident (`act`) said on its issue
    `ref`, or `incident <severity>: <name>` (`opening`) on the control issue `control`; None for text that is neither.
    Who may say it is the caller's to check: a person who holds `prod`. core.words checks it before it keeps a page
    word, and `heard` again as the pass records it."""
    if control and str(ref).upper() == str(control).upper() and opening(text) is not None:
        return OPENS, None
    said_ = act(text)
    found = of_issue(ledger, ref) if said_ is not None else None
    if found is None:
        return None
    (word, arg), (kind, row) = said_, found
    if word == "note":
        return word, None
    if row.closed is not None:
        return word, f"The incident on {ref} is closed already, so `{word}` changes nothing."
    if kind == "main":
        return word, f"{ref} is a red main's incident: it closes when main is green again. Say `note: ...` on it."
    if kind == "filed" and word != "closed":
        return word, (f"{ref} is an issue filed under the incident playbook: it takes `note` and `closed`. Its fix names "
                      f"it with `{MARK}` on the fix's own issue.")
    if word == "triaged" and row.data.get("triaged"):
        return word, f"The incident on {ref} is marked triaged already, by {row.data['triaged']['by']}."
    if word == "resolved" and row.state == "resolved":
        return word, f"The incident on {ref} is resolved already."
    if word == "closed" and ledger.marks(f"{CLOSE}{ref.upper()}"):
        return word, f"{ref} closes on the next pass: `closed` was said on it already."
    if word == "fix":
        unit = _unit(ledger, arg)
        if unit is None:
            return word, f"Mandately has not read {arg} yet. Name an issue or a change on your ledger, such as WX-59."
        names = [n.upper() for n in named(unit.data)]
        if arg in (row.data.get(FIXES) or []) or {row.id.upper(), str(row.data.get("issue") or "").upper()} & set(names):
            return word, f"{arg} is named as the fix of the incident on {ref} already."
    return word, None


SEVERITIES_OPENED = ("sev1", "sev2", "sev3")   # what the page offers a person who opens one, most severe first


def offered(kind: str, row: Row) -> list[str]:
    """The words the page offers on an open incident of `kind` (`of_issue`), in ACTS' order, each one `said` takes: a
    note on any; on one Mandately opened, triaged while nobody has (no triage note on its issue and no person's
    `triaged`, or it waits for someone), resolved until it is, closed and a fix; on one a person filed under the
    playbook, closed; on a red main's, a note alone."""
    if row.closed is not None:
        return []
    if kind == "main":
        return ["note"]
    if kind == "filed":
        return ["note", "closed"]
    untriaged = not row.data.get("triaged") and (not row.data.get("note") or row.state in ("open", "waiting"))
    return [w for w in ACTS if not (w == "triaged" and not untriaged or w == "resolved" and row.state == "resolved")]


def _unit(ledger: Ledger, ref: str) -> Row | None:
    """The issue (`WX-59`) or the change (`acme/api#12`, `acme/api@0123456789ab`) a `fix` names, on the ledger."""
    return ledger.get(f"git:{ref}") if "#" in ref or "@" in ref else ledger.get(f"board:{ref.upper()}")


def fixed_on(row: Row, ledger: Ledger) -> list[Row]:
    """The issues and changes a person named as the incident `row`'s fix (`fix`, `data.fixes`), as read beside those
    that name it themselves (`named`): core.metrics `dora` and the Incidents screen read both."""
    return [u for ref in row.data.get(FIXES) or [] if (u := _unit(ledger, ref)) is not None]


def heard(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger, control: str | None) -> Transition | None:
    """Record a person's word on an incident (`said`), once (`t`, the comment's own transition; None when it was
    recorded already), and act on it: a note kept, triaged, resolved, its issue to close (`CLOSE`), a fix named, or an
    incident opened (`PERSON`). From an agent, in an edited comment, from someone without `prod`, or one `said` says
    changes nothing: recorded as refused on the issue's row, with why. Returns the transition it recorded."""
    if t is None or event.kind != "issue.comment":
        return None
    text = str(event.data.get("text") or "")
    found = said(text, event.ref, ledger, control)
    if found is None:
        return None
    word, why = found
    who = policy.person(event.actor.id)
    if event.data.get("edited"):
        why = f"`{word}` is in an edited comment, so it changes nothing. Say it in a new one."
    elif event.actor.type != "person" or policy.is_agent(who):
        why = f"{who} is not a person; only a person who holds `{PROD}` may say `{word}`, so it changes nothing."
    elif not policy.has_role(who, PROD):
        why = f"{who} said `{word}` without holding `{PROD}`, so it changes nothing."
    if why is not None:
        out = Transition(row_id=t.row_id, at=t.at, to_state=t.to_state, from_state=t.to_state, actor=t.actor,
                         actor_type=t.actor_type, event=f"{t.event}#incident:{word}", verdict="refuse",
                         rule=f"{WORD}{word}", reason=why)
        return out if ledger.record(out) else None
    if word == OPENS:
        return _opened(event, who, policy, ledger)
    kind, row = of_issue(ledger, event.ref)
    arg = act(text)[1]
    if word == "triaged":
        row.data["triaged"] = {"by": who, "at": event.at.isoformat()}
    elif word == "fix":
        row.data.setdefault(FIXES, []).append(arg)
    elif word == "closed":
        ledger.set_mark(f"{CLOSE}{event.ref.upper()}", json.dumps({"by": who, "at": event.at.isoformat()}))
    to = {"triaged": "triaging" if row.state in ("open", "waiting") else row.state,
          "resolved": "resolved"}.get(word, row.state) if kind == "alert" else row.state
    frm, row.state, row.updated = row.state, to, max(row.updated, event.at)
    ledger.put(row)
    out = Transition(row.id, event.at, to, who, "person", from_state=frm, event=f"{event.id}#incident:{word}",
                     verdict="proceed", rule=f"{WORD}{word}", reason=arg or f"{who} said `{word}`.",
                     data=given_in(event))
    if not ledger.record(out):
        return None
    if kind == "alert" and word in ("triaged", "resolved"):
        _end_ask(row, f"{who} said `{word}`.", event.at, ledger, server=False)
    return out


def _opened(event: Event, who: str, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """The incident a person's `incident <severity>: <name>` opens: a row of the source PERSON, filed for Ops on the
    pass's board part (`people`) as an alert's is."""
    sev, name = opening(str(event.data.get("text") or ""))
    key = str(event.id)
    rid = f"incident:{PERSON}:{key}@{event.at.isoformat()}"
    if ledger.get(rid) is not None:
        return None
    ledger.put(Row(id=rid, kind="incident", state="open", opened=event.at, updated=event.at, owner="owner",
                   data={"key": key, "source": PERSON, "name": name, "severity": sev, "summary": "", "by": who,
                         "labels": {}, "links": [], "started": event.at.isoformat(), "cleared": None,
                         "firings": [event.at.isoformat()], "seen_firing": None, "quiet": 0, "last_read": None,
                         "issue": None, "note": None, "ops": None, "smoke": False, "previous": None}))
    out = Transition(rid, event.at, "open", who, "person", event=f"{event.id}#incident:{OPENS}", verdict="proceed",
                     rule=f"{WORD}{OPENS}", reason=f"{who} opened the incident {name}"
                     + (f" ({sev})." if sev else "."), data=given_in(event))
    return out if ledger.record(out) else None


def people(roles: list[Role], board, policy: PolicySet, ledger: Ledger, now: datetime, post: Post,
           writes: bool, alerts: Settings | None = None) -> Result:
    """One pass over the incidents people opened (PERSON) and the issues a person's `closed` closes (`CLOSE`): each
    incident closes when its issue closed on the board (`_closed`); with writes on, its issue is filed for Ops with its
    triage note, the owner asked when nobody triages it (`_post_all`), as an alert's: in the board project, with the
    metadata and naming the triage guide of `alerts`, the first alerts source's settings (None: none connected, so the
    board's own project, no metadata and no guide); and each issue a person said `closed` on is closed on the board as
    done, once (a board that refuses is tried again on the next pass). The server stays the alert's: a person's
    incident asks nobody to reset it."""
    res = Result()
    conf = Settings(PERSON, project=alerts.project, triage=alerts.triage, metadata=dict(alerts.metadata)) \
        if alerts is not None else Settings(PERSON)
    for row in [r for r in incidents(ledger, source=PERSON) if r.closed is None]:
        _closed(row, policy, ledger, now, res)
    if not writes or not offers(board, "issues"):
        return res
    for row in [r for r in incidents(ledger, source=PERSON) if r.closed is None]:
        _post_all(row, conf, roles, board, policy, ledger, now, post, res)
    for mark in ledger.marks(CLOSE):
        try:
            board.close_issue(mark.removeprefix(CLOSE))
        except Exception as err:  # noqa: BLE001 - a write the board refused is tried again on the next pass
            res.failed.append(f"closing {mark.removeprefix(CLOSE)}: {err}")
            continue
        ledger.set_mark(mark, None)
    return res
