# SPDX-License-Identifier: BUSL-1.1
"""The replay: one decision table read old against new over a copy of a real ledger, record by record (`mand replay`,
cli/replay.py). A move of a decision onto `core.selection.decide` (AGENTS.md rule 7) lands only once its replay shows
no difference it cannot explain (STK-3297; the operating team's working agreement 3b: compare decision by decision on
the same events, each hold included, never counts of actions by type).

The copy is a signed export (evidence.export: `mand export`, or the one a host publishes every day). `load` writes it
into a new SQLite ledger: every row, and every chain entry under its own seq and hash, an entry retention removed
(`erased`) as its seq and hash alone, as the live ledger keeps it. So the copy's chain verifies as the export's does,
and every reader steps over what retention removed, as `evidence.chain.verify` does. An entry of an export made before
schema 4 carries no `data`: the copy fills it from the event id as the step to schema 4 does (core.migrations `fill`),
so a side at schema 4 reads an older export as it would read that ledger once migrated. The export holds the
`runs:` marks (evidence.export MARKS, STK-4278: what `after_live` and a change's `live_at` read) and the `idle:` marks
(core.idle's measure, STK-4996) alone, which the copy keeps as the live ledger does, and no cursors: a table whose facts read another mark reads none here, and says so in its reader. An
export made before STK-4278 holds no marks at all.

Each side runs in a Python of its own (`side`, started by cli/replay.py): `mandately` imported from that side's source
(the old commit's, or this checkout's), this file loaded beside it. Each side reads the table with its own code, so
an old commit's decision and the new one's are each the engine's own. A side whose source has no `replay.py`, or
whose `TABLES` lacks the table, reads it with the newer file's reader, and the output says so.

A reader (TABLES) gives one decision per record the table reads: `record` (what was decided, stable on both sides),
`at`, `verdict`, `row` (the deciding row's `why`) and `holds` (each fact the rows read, as it was). `compare` pairs
the two sides by record: a record whose verdict, row or holds differ, or that only one side gives, is a difference.

New: the control plane had no such tool. Its shadow watch compared what it said on the board's text. The method is
B59's close (mandately#286: 138 records, 144 passes, old against new on a copy of the live ledger) and sweep 3's
(the operating company runbook's `sweep-2026-11-13/SUMMARY.md`), as one command every move runs.
"""
from __future__ import annotations

import dataclasses
import json
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterator

from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core.yamlio import yaml_load
from mandately.evidence import chain, export

FILE = Path(__file__).name              # what a side looks for in its own source: mandately/core/replay.py
OTHER = "*"                             # the loop reader's row key for every row with no trip of its own there
JUST_BEFORE = timedelta(microseconds=1)
CONNECTIONS = "connections.yml"     # the notify reader's file (cli.local CONNECTIONS)


class ReplayError(Exception):
    """The replay could not run; the message says why and what to do."""


# --- the copy --------------------------------------------------------------------------------------------------------
def load(folder: Path, path: Path) -> tuple[SQLiteLedger, dict]:
    """The export at `folder` as a new SQLite ledger at `path`, and its counts (`rows`, `transitions`, `erased`,
    `exported_at`). Refuses an export whose body or chain does not verify (its signature is the caller's), and a copy
    whose chain does not hold once written."""
    folder = Path(folder)
    problems = export.verify(folder, None)
    if problems:
        raise ReplayError(f"The export does not verify: {problems[0]}.")
    doc = json.loads((folder / export.BODY).read_bytes())
    manifest = json.loads((folder / export.MANIFEST).read_bytes())
    led = SQLiteLedger(path)
    names = [f.name for f in dataclasses.fields(Row)]
    # this side's own engine: at schema 4 a transition carries `data` (filled for an older export), before it none,
    # since a side whose own replay.py lacks a table runs this file with its older engine (BOOT)
    carries = "data" in {f.name for f in dataclasses.fields(Transition)}
    refill = {}
    if carries:
        from mandately.core import migrations
        from mandately.core.ledger import data_text
        refill = {"refill": migrations.fill}
    kept = [e for e in doc["chain"] if not e.get("erased")]
    gone = [e for e in doc["chain"] if e.get("erased")]
    from mandately.core import ledger as side_ledger    # a row of a kind this side's engine lacks is left out, as no
    known = set(getattr(side_ledger, "KINDS", ()))      # reader of its own reads it (`train`, STK-4960); its entries stay
    try:
        with led._write():
            led.db.executemany(
                "INSERT INTO rows (id, kind, state, owner, opened, updated, closed, impact, consent, cost, outcome, "
                "refs, data) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [(r["id"], r["kind"], r["state"], r.get("owner"), r["opened"], r["updated"], r.get("closed"),
                  r.get("impact"), json.dumps(r.get("consent") or {}, sort_keys=True), r.get("cost"), r.get("outcome"),
                  json.dumps(r.get("refs") or []), json.dumps(r.get("data") or {}, sort_keys=True))
                 for r in ({k: x.get(k) for k in names} for x in doc["rows"]) if not known or r["kind"] in known])
            led.db.executemany(
                "INSERT INTO transitions (seq, row_id, at, from_state, to_state, actor, actor_type, event, verdict, "
                f"rule, reason, agrees, hash{', data' if carries else ''}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?"
                f"{',?' if carries else ''})",
                [(e["seq"], e["row_id"], e["at"], e["from_state"], e["to_state"], e["actor"], e["actor_type"],
                  e["event"], e["verdict"], e["rule"], e["reason"], None if e["agrees"] is None else int(e["agrees"]),
                  e["hash"], *((data_text(export._transition(e).data),) if carries else ())) for e in kept])
            led.db.executemany("INSERT INTO erased (seq, hash) VALUES (?, ?)", [(e["seq"], e["hash"]) for e in gone])
            led.db.executemany("INSERT INTO meta (key, value) VALUES (?, ?)",     # as SQLiteLedger `set_mark` keeps one
                               [(f"mark:{k}", v) for k, v in (doc.get("marks") or {}).items()])
            if carries:                         # an older export's ask rows: what the step to schema 4 fills
                migrations.fill_rows(led.db.execute, "?")
    except (sqlite3.Error, KeyError, TypeError) as e:
        raise ReplayError(f"The export could not be written into a ledger ({e}).") from e
    problems = chain.verify(led.chain(), **refill)
    if problems:
        raise ReplayError(f"The copy's chain does not hold ({problems[0]}).")
    return led, {"rows": len(doc["rows"]), "transitions": len(kept), "erased": len(gone),
                 "exported_at": manifest.get("exported_at")}


RUNS = "runs:"                          # core.waits RUNS: a mark whose `at` says when it was written


def _written(value: str) -> datetime:
    try:
        return datetime.fromisoformat(json.loads(value or "{}")["at"])
    except (ValueError, KeyError, TypeError):
        return datetime.min.replace(tzinfo=timezone.utc)    # no time: as exported


class AsOf:
    """The ledger as a decision at `at` read it: the rows opened by then and the transitions recorded by then. A row's
    own fields are as exported (its state, its data): the ledger keeps no earlier copy of them."""

    def __init__(self, ledger, at: datetime) -> None:
        self.ledger, self.at = ledger, at

    def get(self, row_id: str) -> Row | None:
        r = self.ledger.get(row_id)
        return r if r is not None and r.opened <= self.at else None

    def rows(self, kind: str | None = None, since: datetime | None = None, open_only: bool = False) -> Iterator[Row]:
        return (r for r in self.ledger.rows(kind, since, open_only) if r.opened <= self.at)

    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]:
        return (t for t in self.ledger.transitions(row_id, since) if t.at <= self.at)

    def marks(self, prefix: str) -> dict[str, str]:
        """The export's `runs:` and `idle:` marks (module doc), the `runs:` less those written after `at` (core.waits `runs`): the
        export holds a mark as it was last written, so a change read at a past record before STK-4305 read a commit
        the stack ran only later as live then (STK-4279 at seq 151290 read STK-4278's code live at 23:20)."""
        return {k: v for k, v in self.ledger.marks(prefix).items() if not k.startswith(RUNS) or _written(v) <= self.at}


class Snapshot:
    """The copy read whole once, which every table's reader reads (`side`): its rows by id in the order `rows` gives
    them, and its transitions in the order `transitions` gives them, all and by row, so a reader that reads them at
    thousands of records decodes them once. Anything else is the copy's own."""

    def __init__(self, ledger) -> None:
        self.ledger, self.by_id, self.all, self.of = ledger, {r.id: r for r in ledger.rows()}, [], {}
        for t in ledger.transitions():
            self.all.append(t)
            self.of.setdefault(t.row_id, []).append(t)

    def get(self, row_id: str) -> Row | None:
        return self.by_id.get(row_id)

    def rows(self, kind: str | None = None, since: datetime | None = None, open_only: bool = False) -> Iterator[Row]:
        return (r for r in self.by_id.values() if (not kind or r.kind == kind) and (since is None or r.updated >= since)
                and (not open_only or r.closed is None))

    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]:
        return (t for t in (self.of.get(row_id, ()) if row_id else self.all) if since is None or t.at >= since)

    def __getattr__(self, name: str):
        return getattr(self.ledger, name)


# --- the tables ------------------------------------------------------------------------------------------------------
def _loop(policy, ledger) -> Iterator[dict]:
    """selection.yml `loop` (core.reactions `_breaker`), read just before each run of an agent on an issue started: the
    decision that let that run start, as the breaker reads it then (`AsOf`). Once for each row of the rules that has
    a trip of its own for that agent there, and once (`*`) for every other row, which reads the same. Its facts read
    the `run` rows and the item's transitions, never a mark. A run whose issue has no row on the ledger is not read:
    the breaker never sees it."""
    from mandately.core import metrics, reactions, selection
    lp = policy.loop
    if lp is None:
        return
    window = timedelta(minutes=lp.window_min)
    items = {r.id.removeprefix("board:").upper(): r for r in ledger.rows() if r.id.startswith("board:")}
    runs: dict[str, list[Row]] = {}
    for o in ledger.rows(kind="run"):
        runs.setdefault(metrics.run_issue(o), []).append(o)
    for issue in sorted(runs):
        item = items.get(issue)
        if item is None:
            continue
        for o in sorted(runs[issue], key=lambda o: (o.opened, o.id)):
            agent = policy.person(str(o.data.get("agent") or ""))
            if not agent:
                continue
            now = o.opened - JUST_BEFORE
            view = AsOf(ledger, now)
            keys = sorted({d["row"] for t in view.transitions(item.id)
                           if (d := reactions._trip(t)) is not None and d["agent"] == agent})
            for key in [*keys, OTHER]:
                trip, reset = reactions.tripped(item, key, agent, policy, view)
                began = reactions._started(item, agent, reset if trip is not None else None, now, policy, runs[issue])
                holds = {"tripped": trip is not None, "reset": reset is not None,
                         "over_line": sum(1 for b in began if b > now - window) > lp.runs}
                verdict, row, _ = selection.decide(list(lp.rows), selection.Facts(
                    {k: (lambda v=v: v) for k, v in holds.items()}))
                yield {"record": f"{_key(item)} {agent} run {o.id} row {key}", "at": now.isoformat(),
                       "verdict": str(verdict), "row": str(row.get("why") or ""), "holds": holds}


def _shift(policy, ledger) -> Iterator[dict]:
    """shift.yml `triggers` (core.shift), each read on every incident and item of the export, as a pass at the
    export's last change reads it (the rows' own fields are the export's: `AsOf` keeps no earlier copy): `raise` (the
    trigger raises it: open, and its rows say so), `end` (it reached the trigger's exit, so what it raised would end)
    or `none`. Its facts read the row and the time, never a mark. Before the triggers were rows (core.shift `matches`
    and `at_exit`, by `on`), a trigger read only the kind of row its `on` named, an incident or budget trigger the
    incidents and a finding or due trigger the items, so each other row reads `none` there. A record's row is the
    trigger's name: the old triggers had no rows."""
    from mandately.core import shift
    rules = policy.shift
    if rules is None:
        return
    rows = [r for kind in ("incident", "request") for r in ledger.rows(kind=kind)]
    now = max((r.updated for r in rows), default=None)
    old = hasattr(shift, "matches")
    for name, trig in sorted(rules.triggers.items()):
        if old:
            raised = shift.matches(trig, rules, ledger, now)
            reads = "incident" if trig.on in ("incident", "budget") else "request"
        for r in rows:
            occ = shift.occurrence(r)
            if old:
                ended = r.kind == reads and shift.at_exit(trig, occ, ledger) is not None
            else:
                raised = shift.raises(trig, rules, [r] if r.closed is None else [], now)
                ended = shift.at_exit(trig, shift.base(occ), ledger, rules, now) is not None
            yield {"record": f"{name} {occ}", "at": now.isoformat(),
                   "verdict": "raise" if occ in raised else "end" if ended else "none", "row": name,
                   "holds": {"kind": r.kind, "state": r.state, "closed": r.closed is not None}}


def _notify(policy, ledger, rules: Path) -> Iterator[dict]:
    """connections.yml `notify` rules (core.notify `decide`), read on every notice the export's rows make, in each
    state they reached, with the text core.notify `notices` gives it (each read here as it is at 3efd6452, so both
    sides read the same notice): an ask (`ask`, every ask row), an incident's firing and its resolve (`incident.opened`,
    once more with its "It stopped again" when it cleared before a pass read it, and `incident.resolved`), a red main's
    and its green (core.mainline), a budget past its cap (`budget.over_cap`, a spend row that reached `past_cap`) and a
    trip of the breaker (`run.loop`, each `reactions.tripped` record). The verdict is `push` or `hold`; `holds` the
    deciding rule's id and its timing (`every_h`, `quiet`). The export holds no marks but `runs:` and `idle:`, so the notices read
    from marks (the watch's, the schedule's, the jobs', the spend reads', `stack.behind`) and each notice's own record
    (`notify:<chat>:<key>`) are not here. The rules are read from `rules`' connections.yml, held to its schema as
    `mand watch` reads it; no connections.yml or no `notify` section: no record."""
    import dataclasses as dc

    from mandately.adapters.base import Notice
    from mandately.core import asks, incidents, mainline, metrics, notify, reactions, schema, spend
    from mandately.core.lines import NOTICES, say
    path = Path(rules) / CONNECTIONS
    if not path.is_file():
        return
    section = schema.read(CONNECTIONS, yaml_load(path.read_text()) or {}).get("notify")
    if section is None:
        return
    conf = notify.settings({k: v for k, v in section.items() if k in notify.SETTINGS})
    got: list[tuple[str, str, str, datetime]] = []      # (record, kind, text, at)
    for row in ledger.rows(kind="ask"):
        ref = row.refs[0].removeprefix("board:") if row.refs else None
        what = asks.wanted(str(row.data.get("needs") or row.owner or ""), row.data.get("replies"))
        got.append((f"ask:{row.id}", "ask", say(NOTICES["ask"], {"ref": ref or "An issue", "what": what}), row.opened))
    main = {r.id for r in mainline.incidents(ledger)}
    for row in incidents.incidents(ledger):
        if row.id in main:
            continue
        d = row.data
        said = {"name": d.get("name") or d.get("key"), "said": ", ".join(x for x in (d.get("severity"), d.get("source"))
                                                                         if x), "smoke": d.get("smoke")}
        again = len(d.get("again") or [])
        got.append((f"incident.opened:{row.id}:{again}", "incident.opened", say(NOTICES["incident.opened"], said),
                    row.opened))
        if d.get("cleared"):
            got.append((f"incident.opened:{row.id}:{again}:cleared", "incident.opened",
                        say(NOTICES["incident.opened"], said | {"cleared": d["cleared"]}), row.opened))
        if row.state == "resolved" or any(t.to_state == "resolved" for t in ledger.transitions(row.id)):
            got.append((f"incident.resolved:{row.id}:{again}", "incident.resolved",
                        say(NOTICES["incident.resolved"], said), row.updated))
    for row in mainline.incidents(ledger):
        got.append((f"incident.opened:{row.id}:0", "incident.opened", notify.main_text(dc.replace(row, closed=None)),
                    row.opened))
        if row.closed is not None:
            got.append((f"incident.resolved:{row.id}:0", "incident.resolved", notify.main_text(row), row.closed))
    for row in ledger.rows(kind="spend"):
        if row.state == "past_cap" or any(t.to_state == "past_cap" for t in ledger.transitions(row.id)):
            got.append((f"budget.over_cap:{row.id}", "budget.over_cap",
                        say(NOTICES["budget.over_cap"], {"reading": spend.reading(row)}), row.updated))
    runs: dict[str, list[Row]] = {}
    for o in ledger.rows(kind="run"):
        runs.setdefault(metrics.run_issue(o), []).append(o)
    window = policy.loop.window_min if policy.loop is not None else None
    for item in ledger.rows():
        for t in ledger.transitions(item.id):
            trip = reactions._trip(t)
            if trip is None:
                continue
            began = reactions._started(item, trip["agent"], None, trip["at"], policy, runs.get(_key(item).upper(), []))
            n = sum(1 for o in began if window is None or o > trip["at"] - timedelta(minutes=window))
            got.append((f"run.loop:{_key(item)}:{trip['row']}:{trip['agent']}:{trip['at'].isoformat()}", "run.loop",
                        say(NOTICES["run.loop"], {**trip, "runs": n, "issue": _key(item), "window_min": window}),
                        trip["at"]))
    for record, kind, text, at in got:
        rule = notify.decide(Notice(key=record, kind=kind, text=text), conf.rules, conf.other_every_h)
        yield {"record": record, "at": at.isoformat(), "verdict": rule.route, "row": rule.why,
               "holds": {"rule": rule.id, "every_h": rule.every_h, "quiet": rule.quiet}}


PLANNED = ("plan.filed", "plan.adopted")        # a plan change on a request's row (core.plans `track` and `adopt`)


def _plan_checks(policy, ledger) -> Iterator[dict]:
    """playbooks.yml `checks` (core.checks `evaluate`), read as the watch reads them: on each plan change (a
    `plan.filed` or `plan.adopted` transition, core.plans), at its time and for its request (`only`), as core.checks
    `track` reads them then (`AsOf`); at each finding the ledger recorded (a `checks.<check>` transition), for its
    request, at its time; and once over every open request at the export's last change, as a pass's `sweep` does. A
    record is the plan change, the recorded finding or the pass: its verdict the asks the checks raise there (each one's
    check, request and subject, `none` for none), its row the checks that ask, its holds how many each found. The
    export holds no marks but `runs:` and `idle:`, so no project's outcome list reads as the board sent it (core.checks `outcome_list` is
    None): the list a request keeps on its row (`data.outcomes`) is read, a change to it (check 1 (c)) never. The
    register is not read (`register` None): an agent is one people.yml names. Before the checks were rows, `evaluate`
    decided in its own code which check asks on an issue."""
    from mandately.core import checks

    def read(found: list) -> dict:
        counts = dict(Counter(f.check for f in found))
        return {"verdict": "; ".join(sorted(f"{f.check} {f.request} {f.subject}" for f in found)) or "none",
                "row": ", ".join(sorted(counts)) or "none", "holds": counts}
    for t in ledger.transitions():
        rule = t.rule.split("@")[0]
        if rule in PLANNED and (row := ledger.get(t.row_id)) is not None:
            request = _key(row)
        elif not (rule.startswith("checks.") and (request := _found_for(t))):
            continue
        found = checks.evaluate(policy, AsOf(ledger, t.at), t.at, None, only=request)
        yield {"record": f"{request} {t.event}", "at": t.at.isoformat(), **read(found)}
    now = max((r.updated for r in ledger.rows(kind="request")), default=None)
    if now is not None:
        yield {"record": "pass", "at": now.isoformat(), **read(checks.evaluate(policy, ledger, now, None))}


def _found_for(t: Transition) -> str | None:
    """The request a recorded finding (a `checks.<check>` transition) is about: its data's (core.checks `record`). A
    side whose engine predates schema 4 has no `data`: it is older than this reader's table (its own replay.py reads
    plan_checks since STK-3632), and reads no finding with it."""
    return (getattr(t, "data", None) or {}).get("request")


def _key(row: Row) -> str:
    return row.id.removeprefix("board:")


# Facts a side's rows may name by the name they had before STK-3333 (core.selection RENAMED): each is held under its
# name now, so a side whose rules or code still say the old one pairs with the other. Kept here, as the old side's
# code has no RENAMED to read.
FACTS_RENAMED = {"delegation_de": "delegation_on", "impact_de": "impact_alone", "impact_abc": "impact_on_word"}


def _said(v) -> object:
    """A fact's value as JSON holds it: true, false or `not compared`."""
    return v if isinstance(v, bool) else "not compared" if type(v).__name__ == "_NotCompared" else str(v)


# Rules format 2 (STK-3626, core.old_rules) renamed `parked`, said host_lane and host_session with one term, and said
# other facts with metadata terms: a side's holds are under format 1's names, as an older side's own reader names them.
NAMED_BEFORE = {"start_to_come": "parked"}
SAME = {"host_lane": "host_session"}         # computed alike: a side holds both or neither


def _holds(facts, names) -> dict:
    """Each fact the rows name, as it was, under its name now (FACTS_RENAMED) or of format 1 (NAMED_BEFORE). A side at
    format 2 reads the metadata terms that say a fact of format 1 back as that fact (core.old_rules TO_2), so a side
    of either format pairs with the other. A fact this side's code does not compute is `unknown`."""
    from mandately.core import selection
    try:
        from mandately.core.old_rules import TO_2
    except ImportError:                     # a side from before format 2: its rows name the facts themselves
        TO_2 = {}
    value = lambda t: facts[selection.term(t)[0]] if selection.term(t)[1] else not facts[selection.term(t)[0]]
    holds, used = {}, set()
    for old, rows in TO_2.items():
        terms = {selection.term(t)[0] for r in rows for t in r}
        if terms <= set(names) and all(selection.operand(t) for t in terms):
            got = [[value(t) for t in r] for r in rows]
            holds[old] = _said(got[0][0] if len(got) == 1 == len(got[0]) else any(all(r) for r in got))
            used |= terms
    for n in (n for n in names if n not in used):
        key = NAMED_BEFORE.get(n, FACTS_RENAMED.get(n, n))
        try:
            holds[key] = _said(facts[n])
        except KeyError:                    # a fact this side's code does not compute
            holds[key] = "unknown"
    for a, b in SAME.items():
        if a in holds or b in holds:
            holds[a] = holds[b] = holds.get(b, holds.get(a))
    return holds


def _issue(table: str) -> Callable:
    """selection.yml `table`, one that reads an issue's facts (core.selection `issue_facts`): each request read at each
    decision the ledger records on it under `selection.` (an admission, a proposal, a comparison, a release, an ask), as
    the ledger stood then (`AsOf`), and every request once more at the ledger's last entry. `admission` is read as the
    live admission reads it, `candidate` beneath it; `auto_candidate` as the release by delegation and the comparison
    of a proposal read it, `auto_rule` beneath it and its verdict among the holds; the rest by `decide`. Holds: each
    fact the tables name (`_holds`). A request's first line comes with its own events only, so a fact that reads it
    reads `not compared` here on both sides."""
    tables = {"admission": ("admission", "candidate"), "auto_candidate": ("auto_candidate", "auto_rule")}.get(table,
                                                                                                           (table,))

    def reader(policy, ledger) -> Iterator[dict]:
        from mandately.core import selection
        sel = policy.selection
        if not sel or table not in sel:
            return
        names = sorted({selection.term(t)[0] for x in tables for r in sel[x] for t in r.get("when") or ()})
        last = max((t.at for t in ledger.transitions()), default=None)
        for row in sorted(ledger.rows(kind="request"), key=lambda r: r.id):
            if not row.id.startswith("board:") or "/" in _key(row):
                continue
            times = [(f"{t.at.isoformat()} {t.rule} {i}", t.at) for i, t in enumerate(ledger.transitions(row.id))
                     if t.rule.startswith("selection.")]
            for label, at in [*times, *([("last", last)] if last is not None else [])]:
                view, key, extra = AsOf(ledger, at), _key(row), {}
                if view.get(row.id) is None:
                    continue
                if table == "admission":
                    got, deciding, _, fns = selection.admission(sel, key, at, policy, view, live=True)
                    facts = selection.Facts(fns, selection.LIVE)
                elif table == "auto_candidate":
                    got, deciding, _, rule, fns = selection.auto_candidate(sel, key, at, policy, view)
                    facts, extra = selection.Facts(fns, selection.GIVEN.get(table)), {"auto_rule": _said(rule)}
                else:
                    facts = selection.Facts(selection.issue_facts(key, at, policy, view, sel.get("params") or {}))
                    got, deciding, _ = selection.decide(sel[table], facts)
                yield {"record": f"{key} {label}", "at": at.isoformat(), "verdict": str(_said(got)),
                       "row": str((deciding or {}).get("why") or ""), "holds": {**extra, **_holds(facts, names)}}
    return reader


def _marks(policy, ledger) -> Iterator[dict]:
    """The pack's marks read on every issue as the ledger holds it last (STK-3629): an ask (lifecycle.yml `asks`), host
    work (`hosts`), a fix (`fixes`), and playbooks.yml's ship and host marks. An older side reads the ship and host
    marks with its own matcher (core.playbooks `marked_as`)."""
    from mandately.core import playbooks, selection
    mark = getattr(selection, "marked", None) or getattr(playbooks, "marked_as", None)
    pb = policy.playbooks
    for row in sorted(ledger.rows(), key=lambda r: r.id):
        if row.id.startswith("board:"):
            md = row.data.get("metadata") or {}
            yield {"record": row.id, "at": row.opened.isoformat(), "verdict": "", "row": "", "holds": {
                "ask": policy.is_ask(row.data), "host": policy.is_host(row.data), "fix": policy.marks_fix(row.data),
                "ship_mark": bool(pb and mark(md, pb.ship)), "host_mark": bool(pb and mark(md, pb.host))}}


def _matchers(policy, ledger) -> Iterator[dict]:
    """What the four matchers that moved onto `decide` (STK-3630) read of every request and item as the ledger holds it
    last: routing.yml's route (core.dispatch, with the role its metadata names), classes.yml's standing class (as
    intake reads it, with who filed it) and the `unasked` rule that releases it (the `rule_class` fact)."""
    from mandately.core import routing, selection
    sel, now = policy.selection, max((t.at for t in ledger.transitions()), default=None)
    for row in sorted(ledger.rows(), key=lambda r: r.id):
        if not row.id.startswith("board:") or row.kind not in ("request", "item"):
            continue
        d, key = row.data, _key(row)
        role = str((d.get("metadata") or {}).get("role") or "")
        got = routing.route(policy.routing, routing.facts(d, row.consent, role, policy.routing)) \
            if policy.routing else None
        rule = selection.issue_facts(key, now, policy, ledger, sel.get("params") or {},
                                     {"creator": d.get("creator")})["rule_class"]() if sel and now else None
        yield {"record": row.id, "at": row.opened.isoformat(), "verdict": "", "row": "", "holds": {
            "route": got.agent if got is not None else None,     # by agent: format 4 splits a row of several values
            "standing": policy.standing_class(key, d.get("title"), d.get("project"), d.get("creator")),
            "rule_class": _said(rule) if rule is not None else None}}


def _thresholds(policy, ledger) -> Iterator[dict]:
    """The zoom's rework asks and the widenings on evidence (STK-3631) at the ledger's last entry: each playbook with a
    rework line, whether it asks (core.zoom `_rework`, which keeps its crossing as a mark on this copy; `answered` when
    a person's earlier answer stands for it, STK-5112), and each
    widening the comparisons make (core.proposals `widenings`), with its counts. The roll-up is the `zoom` table's."""
    from mandately.core import proposals, zoom
    last = max((t.at for t in ledger.transitions()), default=None)
    lines = policy.playbooks.lines if policy.playbooks else None
    if last is not None:
        zoom._rework(policy, ledger, last, None)            # a crossing it finds is kept as its mark
    for book in sorted((lines.rework if lines else {}) or {}):
        yield {"record": f"rework {book}", "at": last.isoformat(), "row": "", "holds": {},
               "verdict": "none" if (st := zoom._crossing(book, ledger)) is None else
               "answered" if st.get("answered") else "ask"}
    for p in proposals.widenings(policy, ledger):
        e = p.evidence
        yield {"record": f"widen {p.rule}", "at": p.last.isoformat(), "verdict": "propose", "row": "",
               "holds": {"compared": e.compared, "agreed": e.agreed, "unexplained": len(e.unexplained)}}


def _autogo(policy, ledger) -> Iterator[dict]:
    """The control issue's `autogo` and `autoship` (core.control `Levers.go_covers`, `ship_covers`): at each word of
    either that stood, the level read back from the ledger then, and for each class of the rules whether it covers it,
    at the merge with and without its automated acceptance, and at the ship. The control issue is the row those words
    are recorded on: the export holds no marks but `runs:` and `idle:`."""
    import inspect
    from mandately.core import control
    rows = sorted({t.row_id for t in ledger.transitions() if t.rule in (control.AUTOGO, control.AUTOSHIP)
                   and t.verdict == "proceed"})
    takes = "policy" in inspect.signature(control.Levers.go_covers).parameters    # a side before STK-3333 reads none
    for rid in rows:
        issue = rid.removeprefix("board:")
        for i, t in enumerate(ledger.transitions(rid)):
            if t.rule not in (control.AUTOGO, control.AUTOSHIP) or t.verdict != "proceed":
                continue
            lv = control.levers(issue, AsOf(ledger, t.at))
            for klass in policy.classes:
                more = (policy,) if takes else ()
                holds = {"autogo": lv.autogo[0] if lv.autogo else "", "autoship": lv.autoship[0] if lv.autoship else ""}
                verdict = {"go": lv.go_covers(klass, *more), "go accepted": lv.go_covers(klass, *more, accepted=True),
                           "ship": lv.ship_covers(klass, *more)}
                yield {"record": f"{issue} {t.at.isoformat()} {i} class {klass}", "at": t.at.isoformat(),
                       "verdict": ", ".join(f"{k} {'yes' if v else 'no'}" for k, v in verdict.items()),
                       "row": t.rule, "holds": holds}       # the word's rule: its id is only the dedupe's (STK-3335)


def _zoom(policy, ledger) -> Iterator[dict]:
    """How much of each request is read (core.zoom `reads_for`): its points by the class it reads at, at the ledger's
    last entry, with its unit's class before and after the roll-up and its items on a sensitive path. A unit's
    project zoom is a mark, which the export does not hold: a project zoom reads as none on both sides."""
    from mandately.core import zoom
    changes = zoom._changes(ledger)
    last = max((t.at for t in ledger.transitions()), default=None)
    for row in sorted(ledger.rows(kind="request"), key=lambda r: r.id):
        if not row.id.startswith("board:") or "/" in _key(row):
            continue
        unit = zoom.unit_of(row, policy, ledger, None, changes)
        reads = zoom.reads_for(row, policy, ledger, None, changes)
        yield {"record": _key(row), "at": (last or row.updated).isoformat(),
               "verdict": "; ".join(f"{by}: {', '.join(sorted(points))}" for by, points in reads),
               "row": unit.kind, "holds": {"unit": unit.key, "own": unit.own, "rolled": unit.klass,
                                           "sensitive": unit.sensitive_d}}


def _ship(policy, ledger) -> Iterator[dict]:
    """ship.yml's rows as each deploy on the ledger reads them (core.shipper): its `deploy.steps` rows, its `smoke`
    checks, its `preflight.runs` rows, whether it reads the deploy's inputs for them, and its first `candidate` row,
    each row by its place in its list. A deploy is each place of a train (a `ship` row `via: train`: its repository and
    deploy workflow) and each deployment the git connection reported (`via: deployment`: its repository, and the
    workflow of the train place that names it, else none). Whether a deploy rolled nothing is on its mark, which the
    export does not hold, so each is read both ways."""
    from mandately.core import shipper
    ship = policy.ship
    if ship is None:
        return
    deploys, named = [], {}
    for r in ledger.rows(kind="ship"):
        for unit, place in (r.data.get("repos") or {}).items() if r.data.get("via") == "train" else ():
            repo, _, flow = unit.partition(" (")
            flow = place.get("workflow") or flow.removesuffix(")") or None
            deploys.append((f"{_key(r)} {unit}", r.opened, place.get("repo") or repo, flow))
            if place.get("deploy"):
                named[place["deploy"]] = flow
    deploys += [(r.id, r.opened, str(r.data.get("repo")), named.get(r.id)) for r in ledger.rows(kind="ship")
                if r.data.get("via") == "deployment"]
    for record, at, repo, flow in sorted(deploys, key=lambda d: (d[1], d[0])):
        for nothing in (False, True):
            got = _ship_reads(shipper, policy, repo, flow, nothing)
            yield {"record": f"{record} {'nothing' if nothing else 'rolled'}", "at": at.isoformat(),
                   "verdict": json.dumps(got, sort_keys=True), "row": "",
                   "holds": {"repo": repo, "deploy": flow, "nothing": nothing}}


def _ship_reads(shipper, policy, repo: str, flow: str | None, nothing: bool) -> dict:
    """What one deploy reads of ship.yml, by this side's own code: `_step_rows` on both, then `read_rows` and
    `first_row` (STK-3627), else main's code before them at b76d5648: `_when` (:3509) beside the repository and
    workflow match of `_judge`'s smoke checks (:3436-3437) and `_preflights` (:2644), and `candidate`'s first row
    (:2742-2743)."""
    ship = policy.ship
    at = {k: {id(r): i for i, r in enumerate(ship.get(k) or [])} for k in ("steps", "smoke", "runs", "candidate")}
    steps = shipper._step_rows(policy, repo, flow, nothing)
    if hasattr(shipper, "read_rows"):
        from mandately.core import selection
        fit = shipper.read_rows(ship.get("runs") or [], repo, flow, selection.NOT_COMPARED)
        smoke = shipper.read_rows(ship.get("smoke") or [], repo, flow, nothing)
        runs = shipper.read_rows(fit, repo, flow, nothing)
        first = shipper.first_row(ship.get("candidate") or [], repo, flow)
    else:
        def fits(r: dict) -> bool:
            return r["repo"] in (None, repo) and r.get("deploy") in (None, flow)
        fit = [r for r in ship.get("runs") or [] if fits(r)]
        smoke = [c for c in ship.get("smoke") or [] if fits(c) and shipper._when(c, nothing)]
        runs = [r for r in fit if shipper._when(r, nothing)]
        first = next((r for r in ship.get("candidate") or [] if fits(r)), None)
    out = {k: [at[k][id(r)] for r in rows] for k, rows in (("steps", steps), ("smoke", smoke), ("runs", runs))}
    return {**out, "inputs_read": bool(fit), "candidate": None if first is None else at["candidate"][id(first)]}


def _levers(policy, ledger) -> Iterator[dict]:
    """core.control `levers`, read just after each record on the control issue (`AsOf` its time): what each lever word
    left standing, read from the records' data at schema 4 and from their event ids before it (STK-3335). The export
    holds no marks but `runs:` and `idle:`, so the control issue is the row its `control.*` records are on. The verdict is the
    mode; `holds` each lever's value, a word that stands named by its event id."""
    from mandately.core import control
    for rid in sorted({t.row_id for t in ledger.transitions() if t.rule.startswith("control.")}):
        key = rid.removeprefix("board:")
        for t in ledger.transitions(rid):
            if not t.rule.startswith("control."):
                continue
            lv = control.levers(key, AsOf(ledger, t.at))
            word = lambda x: x.event if x is not None else None     # noqa: E731
            pair = lambda x: x[0] if x else None                    # noqa: E731
            yield {"record": f"{key} {t.rule} {t.event} {t.to_state}", "at": t.at.isoformat(), "verdict": lv.mode,
                   "row": t.rule,
                   "holds": {"capacity": {f: n for f, (n, _) in sorted(lv.capacity.items())},
                             "autogo": pair(lv.autogo), "autoship": pair(lv.autoship), "split": pair(lv.split),
                             "autorelease": pair(lv.autorelease),
                             "pots": {b: v for b, (v, _) in sorted(lv.pots.items())},
                             "until": lv.until.isoformat() if lv.until else None, "held": word(lv.held),
                             "watching": word(lv.watching), "shift": word(lv.shift), "adopted": word(lv.adopted),
                             "stopped": word(lv.stopped)}}


def _ship_ask(policy, ledger) -> Iterator[dict]:
    """Every ask row of the export as the Shipper and the reply reading read it, as a pass at the export's last change
    reads it: `_waits_ship` (core.shipper: the issues a `ship` waits on, none for the Shipper's ask per range, which
    `_settle_asks` settles), and the first word that answers it (core.asks `reply`), never the word that raised it
    (`own`: the raising word's id read from the row's data at schema 4, from its event id before it, STK-3335). The
    verdict is the answering word's event id, or `none`."""
    from mandately.core import asks, shipper
    raised = getattr(asks, "raised_by", None) or (lambda row: row.data.get("event"))
    for row in ledger.rows(kind="ask"):
        if not asks.readable(row) or not row.refs:
            continue
        by = asks.reply(row.refs[0].removeprefix("board:"), row.data["needs"],
                        datetime.fromisoformat(row.data["waiting_since"]), policy, ledger, row.data.get("replies"),
                        asks.also(row, policy), raised(row))
        yield {"record": row.id, "at": row.updated.isoformat(), "verdict": by.event if by is not None else "none",
               "row": str(row.data.get("rule") or ""),
               "holds": {"waits": shipper._waits_ship(row), "state": row.state}}


def _box_hours(policy, ledger) -> Iterator[dict]:
    """core.minter `held_until` on every box row, read just after each `box <hours>` word on its issue (`AsOf` its
    time): how long the standing words keep the box up, read from the words' data at schema 4 and from their event ids
    before it (STK-3335). The verdict is the end it gives, or `none`; `holds` the word that gives it."""
    from mandately.core import minter
    for row in ledger.rows(kind="box"):
        issue = str(row.data.get("issue") or "")
        for t in ledger.transitions(f"board:{issue}") if issue else ():
            if t.rule != minter.HOURS:
                continue
            got = minter.held_until(row, AsOf(ledger, t.at))
            yield {"record": f"{row.id} {t.event} {t.to_state}", "at": t.at.isoformat(),
                   "verdict": got[0].isoformat() if got else "none", "row": minter.HOURS,
                   "holds": {"word": got[1].event if got else None, "said": t.verdict}}


def _plain(x):
    """A reader's answer as JSON reads it, the same on both sides: a dataclass's fields, a time in ISO 8601, a set in
    order, anything else as its text."""
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return {f.name: getattr(x, f.name) for f in dataclasses.fields(x)}
    if isinstance(x, datetime):
        return x.isoformat()
    if isinstance(x, (set, frozenset)):
        return sorted(x, key=str)
    return str(x)


def _reads(policy, ledger) -> Iterator[dict]:
    """The readers of values a transition carries, each read whole at the export's last change, as a pass then reads
    them (STK-3335's review): the reports over the last 30 days (core.metrics `measure`, `verdicts`, `flow`: a word's
    copies counted once), the trail of words (core.words: where a word came from, its own id), what needs a person
    (core.health), the rule proposals (core.proposals: one word answering several asks, an explained difference), and
    on each row they read: the seat a run of each seat used (core.seats `at`: a lend), the appetite's and a
    send-back's standing hold (core.appetite, core.phases: whose hold it is), and each open row's wait (core.timeouts:
    its round, holds and lifts). The verdict is the reader's name; `holds` its whole answer. Not here, said so: the
    reactions executor's acts and the Shipper's trains act on the board and the forge, which a copy has neither of."""
    from mandately.core import appetite, health, metrics, phases, proposals, seats, timeouts, words
    now = max((t.at for t in ledger.transitions()), default=None)
    if now is None:
        return
    since = now - timedelta(days=30)

    def one(record: str, reader: str, got) -> dict:
        return {"record": record, "at": now.isoformat(), "verdict": reader, "row": reader,
                "holds": {"answer": json.loads(json.dumps(got, default=_plain, sort_keys=True))}}
    yield one("metrics.measure", "metrics.measure", metrics.measure(policy, ledger, since, now))
    yield one("metrics.verdicts", "metrics.verdicts", metrics.verdicts(policy, ledger, since, now))
    yield one("metrics.flow", "metrics.flow", metrics.flow(policy, ledger, since, now))
    yield one("words.trail", "words.trail", words.trail(ledger, now, days=30, limit=100000))
    yield one("health.check", "health.check", health.check(policy, ledger, now, since))
    yield one("proposals.due", "proposals.due", proposals.due(policy, ledger))
    for r in ledger.rows(kind="seat"):
        name = r.id.removeprefix("seat:")
        yield one(f"seats.at {name}", "seats.at", [seats.at(name, ledger, t.at) for t in ledger.transitions(r.id)])
    for r in ledger.rows(open_only=True):
        if r.kind in ("request", "build") and r.closed is None:
            held = (appetite.standing_hold(r, ledger, policy), phases.standing_again(r, ledger, policy))
            w = timeouts.wait(r, policy, ledger, now)
            yield one(f"holds {r.id}", "holds", [h.event if h is not None else None for h in held])
            yield one(f"wait {r.id}", "timeouts.wait", None if w is None else
                      {"event": w.event, "since": w.since, "round": w.round, "key": w.key})


# The records a wait was read at (STK-3634): an admission, a give or a plan handoff, a close and what held it, a test
# box, the merge check's land rows and the Integrator's, a lifted `after`, a time limit's hold.
WAIT_POINTS = ("selection.admit", "dispatch.", "close.", "minter.", "change.waits", "after.lifted", "timeout.held",
               "timeout.lifted", "integrator.", "lander.")
WAIT_SUBSETS = (None, ("after",), ("parked", "date"), ("parked",), ("parked", "above"), ("date", "parked", "person"),
                ("date", "parked", "person", "above"))     # the waits each reader of core.waits asks for


def _waits(policy, ledger) -> Iterator[dict]:
    """lifecycle.yml `waits`, `landing` and `main` (STK-3634: lists of names, then rows read by core.selection), read
    through each of their readers as the engine read them at each record a wait was read (WAIT_POINTS), on that
    record's issue and at its time (`AsOf`), the first such record of each kind on an issue in each hour (a pass
    records one every few minutes, as `close.held` did 141 times on one issue, reading the same), and once over every
    open issue at the export's last change: core.waits
    `held` for each subset its readers ask for (WAIT_SUBSETS) and `replied_on`; the WIP slot's `row_wait` and
    `lineage_wait` (core.selection) and dispatch's `ready`; the test box's waits (core.minter); the merge check's
    (core.gate `_issue_waits`) and the Integrator's (`_held`, and whether a red change waits for main); and at a close
    record what holds the close and what a merge leaves (core.closing `holds`, `left`). The verdict is the reader's
    answer in the words a person reads."""
    from mandately.core import closing, dispatch, gate, integrator, selection, waits
    # a side before STK-3634 read its lists: the box's names and main's `same_check`, where no person opened the change
    box = getattr(waits, "box", None) or (lambda r, p, led, d: waits.held(r, p, led, d, p.waits_box))
    main = getattr(integrator, "main_holds", None) or (lambda c, p: "same_check" if "same_check" in p.main.holds and
                                                       integrator.person_of(c.get("author"), p) is None else "none")
    indexes: dict[datetime, object] = {}

    def read(issue: Row, at: datetime, record: str, rule: str, land: Row | None) -> Iterator[dict]:
        # a day, not an instant (core.checks `instant`): a side from before STK-5555 reads `today` as a day alone
        view, today, key = AsOf(ledger, at), at.date().isoformat(), _key(issue)
        check = gate._issue_waits(key, policy, view, at)
        got: dict[str, object] = {**{f"held {'+'.join(s) if s else 'all'}": waits.held(issue, policy, view, today, s)
                                     for s in WAIT_SUBSETS}, "replied_on": waits.replied_on(issue, policy, view),
                                  "box": box(issue, policy, view, today), "merge": check and [
                                      check.conclusion, check.title, check.summary, check.why]}
        if rule.startswith(("selection.admit", "dispatch.")) or record == "end":
            got.update(row_wait=selection.row_wait(key, at, policy, view), ready=dispatch.ready(
                issue, issue.data.get("parent"), policy, view, at), lineage_wait=selection.lineage_wait(key, at, policy, view))
        if rule.startswith("close.") or record == "end":
            ix = indexes.get(at) or indexes.setdefault(at, closing._Index(policy, view, at))
            got.update({"landing.holds": closing.holds(issue, ix), "landing.leaves": closing.left(issue, ix)})
        if land is not None:
            c = {**land.data, "ref": land.id.removeprefix("git:")}
            got.update(integrator=integrator._held(c, policy, view, at), main=main(c, policy))
        for reader, answer in got.items():
            yield {"record": f"{key} {reader} {record}", "at": at.isoformat(), "row": reader,
                   "verdict": json.dumps(answer, default=_plain, sort_keys=True), "holds": {}}

    seen: set[tuple] = set()
    for t in ledger.transitions():
        rule = t.rule.split("@")[0]
        if not rule.startswith(WAIT_POINTS) or (row := ledger.get(t.row_id)) is None:
            continue
        land = row if row.kind == "land" else None
        for issue in [row] if row.id.startswith("board:") else [r for ref in row.refs if ref.startswith("board:") and
                                                                 (r := ledger.get(ref)) is not None]:
            if (key := (issue.id, row.id, rule, t.at.replace(minute=0, second=0, microsecond=0))) not in seen:
                seen.add(key)
                yield from read(issue, t.at, f"{t.row_id} {t.event} {t.to_state}", rule, land)
    now = max((t.at for t in ledger.transitions()), default=None)
    for issue in (r for r in ledger.rows(open_only=True) if r.id.startswith("board:") and r.closed is None) if now else ():
        yield from read(issue, now, "end", "end", None)


REACTIONS_FROM = datetime.fromisoformat("2026-11-14T16:11:00+00:00")     # the executor on the stack (mandately#286)


def _reactions(policy, ledger) -> Iterator[dict]:
    """lifecycle.yml's reaction rows (`reactions`, `limits`, `changes`, `run.wakes`, `hosts.ask`), each read by the
    executor's decision (core.reactions `verdict`, which writes nothing) on every fact its reader finds, as `AsOf`: every
    hour on the hour from the executor's first run on the stack (REACTIONS_FROM), and just before each act or hold it
    recorded, for the rows that record under that rule. The export holds no marks but `runs:` and `idle:` and no board: each row
    counts from REACTIONS_FROM, no run is queued on the board and no agent can be reached (a role's wake reads as `failed`), the same
    on both sides; what is compared is each row's filters, timing and holds. A fact a row does not read (`skip`) is left
    out."""
    from mandately.core import reactions
    end, rules = max((t.at for t in ledger.transitions()), default=REACTIONS_FROM), set(reactions.RULES.values())
    times = {at: None for h in range(int((end - REACTIONS_FROM).total_seconds() // 3600) + 1)
             if (at := REACTIONS_FROM.replace(minute=0) + timedelta(hours=h + 1)) <= end}
    times.update({t.at - JUST_BEFORE: t.rule.removesuffix(".held") for t in ledger.transitions(since=REACTIONS_FROM)
                  if t.rule.removesuffix(".held") in rules})
    for at, rule in sorted(times.items()):
        x = reactions.reading(policy, AsOf(ledger, at), at)
        x._people = dict                    # no board: no agent to reach, so a role's wake reads as failed on both sides
        for r in (r for r in policy.reactions if rule is None or reactions.RULES[r.on] == rule):
            for f in reactions.FACTS[r.on].read(r, x):
                kind, why, _, t, _, event, _ = reactions.verdict(r, f, x, REACTIONS_FROM)
                if kind != "skip":
                    t = t if isinstance(t, str) or t is None else f"{t.kind} {t.who or t.on}"
                    yield {"record": f"{at.isoformat()} {r.key} {f.event}", "at": at.isoformat(), "row": r.key,
                           "verdict": f"{kind} {why}".strip(), "holds": {"event": event, "target": t}}


FACT, DECIDED, ENDED = "train.fact", "train.decided", "train.ended"     # core.trains': a side without it reads none


def _trains(policy, ledger) -> Iterator[dict]:
    """Each train's record (core.trains, STK-4960), on the records of kind `train`: every decision the Shipper recorded
    at a place of a train or of a departure, its verdict read again by this side's `decision` from the move it records
    (its state, its rule, whether it waits; a decision with no move, an ask or a wake, as recorded), its `holds` the
    facts it read; every fact the Shipper recorded, with the verdict of each lifecycle.yml row that reads it just after
    it was recorded (core.reactions `verdict`, `AsOf`, every row counting from REACTIONS_FROM, no board, as the
    `reactions` table reads one); and every outcome, how a train or a departure ended, by whose word. So a later move of
    a step of the Shipper onto rows is replayed old against new on real trains, with nothing rebuilt. A side with no
    core.trains reads the decisions as recorded and no row's verdict. Records began on 2026-12-05: an export from
    before holds none."""
    try:
        from mandately.core import reactions, trains
    except ImportError:
        reactions = trains = None
    for rec in sorted(ledger.rows(kind="train"), key=lambda r: (r.opened, r.id)):
        for t in ledger.transitions(rec.id):
            d, record = t.data, f"{rec.id} {t.event}"
            if t.rule == DECIDED:
                move = d.get("moved")
                verdict = " ".join(x for x in trains.decision(move, str(d.get("rule")), bool(d.get("waits"))) if x) \
                    if trains is not None and move else " ".join(x for x in (d.get("decision"), d.get("on")) if x)
                yield {"record": record, "at": t.at.isoformat(), "verdict": verdict, "row": str(d.get("rule") or ""),
                       "holds": {"place": d.get("place"), **(d.get("facts") or {})}}
            elif t.rule == ENDED:
                yield {"record": record, "at": t.at.isoformat(), "verdict": str(d.get("outcome")), "row": "",
                       "holds": {k: d.get(k) for k in ("by", "checks", "deploys", "why") if d.get(k)}}
            elif t.rule == FACT:
                yield {"record": record, "at": t.at.isoformat(), "verdict": f"fact {d.get('fact')}", "row": "",
                       "holds": {k: v for k, v in d.items() if k != "fact"}}
                yield from _train_rows(policy, ledger, reactions, t) if reactions is not None else ()


def _train_rows(policy, ledger, reactions, t: Transition) -> Iterator[dict]:
    """Each lifecycle.yml row on the train's fact `t`, decided just after it was recorded (`_trains`)."""
    at = t.at + JUST_BEFORE
    x = reactions.reading(policy, AsOf(ledger, at), at)
    x._people = dict                        # no board: no agent to reach, so a role's wake reads as failed on both sides
    for r in (r for r in policy.reactions if r.on == f"train.{t.data.get('fact')}"):
        for f in reactions.FACTS[r.on].read(r, x):
            if f.carries.get(reactions.TRAIN_FACT) == t.event:
                kind, why, _, to, _, event, _ = reactions.verdict(r, f, x, REACTIONS_FROM)
                to = to if isinstance(to, str) or to is None else f"{to.kind} {to.who or to.on}"
                yield {"record": f"{t.row_id} {t.event} {r.key}", "at": at.isoformat(), "row": r.key,
                       "verdict": f"{kind} {why}".strip(), "holds": {"event": event, "target": to}}


class _Overlay:
    """The copy as a decision at `at` read it (AsOf), with the rows of `kinds` and every mark kept apart in a ledger of
    their own that starts empty: what a table that writes its own rows would have done, read again from the start."""

    def __init__(self, ledger, kinds: tuple[str, ...]) -> None:
        self.base, self.kinds, self.own, self.at = ledger, kinds, SQLiteLedger(), datetime.min.replace(tzinfo=timezone.utc)

    def _seen(self) -> AsOf:
        return AsOf(self.base, self.at)

    def get(self, row_id: str) -> Row | None:
        r = self.own.get(row_id) or self._seen().get(row_id)
        return None if r is not None and r.kind in self.kinds and self.own.get(row_id) is None else r

    def rows(self, kind: str | None = None, since: datetime | None = None, open_only: bool = False) -> Iterator[Row]:
        if kind in self.kinds:
            return self.own.rows(kind, since, open_only)
        return (r for r in self._seen().rows(kind, since, open_only) if r.kind not in self.kinds)

    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]:
        return self.own.transitions(row_id, since) if row_id and self.own.get(row_id) is not None else \
            self._seen().transitions(row_id, since)

    def __getattr__(self, name: str):
        return getattr(self.own, name)     # marks, cursors and every write: its own


class _Files:
    """A board that files issues and takes everything else, each filing kept: no issue it files ever closes."""
    capabilities = frozenset({"issues"})

    def __init__(self) -> None:
        self.filed: list[dict] = []

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        self.filed.append({"title": title, "metadata": dict(metadata or {})})
        return f"REPLAY-{len(self.filed)}"

    def comment(self, ref, text, mention=()):
        return ""

    def move_issue(self, ref, status, unassign=False):
        return None

    def close_issue(self, ref, status=None):
        return True


REPEATS_DAYS = 30                       # the days the repeats reader reads, up to the copy's last record


def _repeats(policy, ledger) -> Iterator[dict]:
    """lifecycle.yml `repeats` (core.repeats `run`), read again from no request at all: every hour of the copy's last
    REPEATS_DAYS days, as of that hour (`_Overlay`), with writes on and a board that files every request and closes
    none, so each request this side's engine would file, once, by its `signature` (its class, STK-5238). The requests
    the stack filed are not read: what is compared is which classes file, and when. A request that closes, and so a
    round or a reopen, is not replayed: the copy has no board."""
    from mandately.core import playbooks, repeats
    end = max((t.at for t in ledger.transitions()), default=None)
    if end is None:
        return
    mark = (policy.playbooks.marks if policy.playbooks else playbooks.MARKS)["signature"]
    view, board, seen = _Overlay(ledger, (repeats.KIND,)), _Files(), 0
    for h in range(REPEATS_DAYS * 24, -1, -1):
        view.at = end - timedelta(hours=h)
        repeats.run(board, policy, view, view.at, True)
        for f in board.filed[seen:]:
            sig = f["metadata"].get(mark) or f["title"]
            yield {"record": sig, "at": view.at.isoformat(), "verdict": "file", "row": sig,
                   "holds": {"title": f["title"]}}
        seen = len(board.filed)


def _stands(policy, ledger) -> Iterator[dict]:
    """lifecycle.yml `change.stands` (core.open_changes `_why`, STK-5429): each change of the export with its number,
    open or not, as Work > Pull requests says it at the export's last change, with the last ask that names it, open or
    not: the sentence, whom it waits on, who clears it, the word, the rule and the round. The export holds none of the
    Integrator's marks, so a passed change's checks read as the forge's words or as none, the same on both sides."""
    from mandately.core import integrator, open_changes
    marks, sets = open_changes.marks_of(ledger), integrator._land_sets(ledger)
    asks = {str(a.data["change"]): a for a in ledger.rows(kind="ask") if a.data.get("change")}
    for r in (r for r in ledger.rows(kind="land") if r.data.get("number") is not None):
        c = open_changes.change(r, policy, ledger, marks, asks, sets, {})
        yield {"record": r.id, "at": r.opened.isoformat(), "row": str(c["why"]), "holds": {},
               "verdict": json.dumps({k: c[k] for k in ("says", "waits_on", "clears", "word", "rule", "round", "ci_how")},
                                     default=_plain, sort_keys=True)}


# A table's name -> its reader: (policy, ledger) -> one decision per record it reads.
TABLES: dict[str, Callable] = {"loop": _loop, "shift": _shift, "ship": _ship, "notify": _notify, "trains": _trains,
                               "plan_checks": _plan_checks, "levers": _levers, "ship_ask": _ship_ask,
                               "box_hours": _box_hours, "reads": _reads,
                               "autogo": _autogo, "zoom": _zoom, "marks": _marks, "matchers": _matchers,
                               "thresholds": _thresholds, "waits": _waits, "reactions": _reactions,
                               "repeats": _repeats, "stands": _stands,
                               **{t: _issue(t) for t in ("admission", "class", "auto_rule", "auto_candidate",
                                                         "expedite_ask")}}
RULES = ("notify",)  # the readers that read the rules folder itself: a section outside core.policy `load`


# --- one side --------------------------------------------------------------------------------------------------------
def side(folder: str, rules: str, table: str, out: str, workdir: str) -> None:
    """One side's decisions: the export at `folder` loaded into a ledger in `workdir`, the rules at `rules` loaded
    with this side's code, and `table` read by its reader; written to `out` as JSON with the copy's counts."""
    from mandately.core import policy as core_policy
    if table not in TABLES:
        raise ReplayError(f"No reader for the {table} table. Tables: {', '.join(sorted(TABLES))}.")
    led, counts = load(Path(folder), Path(workdir) / "ledger.db")
    led, pol = Snapshot(led), core_policy.load(Path(rules))       # every table reads the copy from memory
    got = list(TABLES[table](pol, led, *((Path(rules),) if table in RULES else ())))
    Path(out).write_text(json.dumps({"decisions": got, "counts": counts, "source": core_policy.__file__},
                                    sort_keys=True))


# What a side's Python runs: this side's `mandately` first on the path, then this file, by its path, beside it.
BOOT = """\
import importlib.util, json, sys
src, own, newer, *rest = sys.argv[1:]
sys.path.insert(0, src)
import mandately
if not mandately.__file__.startswith(src):
    sys.exit(f"mandately came from {mandately.__file__}, not from {src}")
def reader(path):
    spec = importlib.util.spec_from_file_location("mandately_replay_side", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
m = reader(own) if own else None
if m is None or rest[2] not in getattr(m, "TABLES", {}):
    m, own = reader(newer), ""
else:   # its own `load` keeps every row, and its engine's Row refuses a kind it lacks (`train` before STK-4960): left out
    from mandately.core import ledger as engine         # as this file's `load` leaves it out, its entries kept
    known, own_load = sorted(getattr(engine, "KINDS", ())), m.load
    def load(folder, path):
        led, counts = own_load(folder, path)
        with led._write():
            led.db.execute(f"DELETE FROM rows WHERE kind NOT IN ({','.join('?' * len(known))})", known)
        return led, counts
    m.load = load if known else own_load
m.side(*rest)
print(json.dumps({"reader": "own" if own else "newer"}))
"""


# --- the compare -----------------------------------------------------------------------------------------------------
def compare(old: dict, new: dict) -> dict:
    """The two sides' decisions paired by record: `same` (how many agree), `differences` (each record whose verdict,
    row or holds differ, or that one side lacks: its `old` and `new`, None for a side without it), `records`."""
    a = {d["record"]: d for d in old["decisions"]}
    b = {d["record"]: d for d in new["decisions"]}
    if len(a) != len(old["decisions"]) or len(b) != len(new["decisions"]):
        raise ReplayError("A reader gave one record twice, so its decisions cannot be paired.")
    differences, same = [], 0
    for record in sorted(set(a) | set(b), key=lambda r: ((a.get(r) or b.get(r))["at"], r)):
        x, y = a.get(record), b.get(record)
        if x is not None and y is not None and [x[k] for k in ("verdict", "row", "holds")] == \
                [y[k] for k in ("verdict", "row", "holds")]:
            same += 1
        else:
            differences.append({"record": record, "old": x, "new": y})
    return {"records": len(set(a) | set(b)), "same": same, "differences": differences}
