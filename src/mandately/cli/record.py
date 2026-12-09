# SPDX-License-Identifier: BUSL-1.1
"""Record on the stack's page (STK-3732; the canvas's AppRecord): the ledger and the evidence it gives an auditor, read
from the ledger the watch writes and the rules it reads, never counted here.

`data(...)` is the screen the Keeper stores (core.reads), read over the snapshot:

- ledger: how many rows and transitions it holds;
- exports: the signed exports made from the page, newest first (the `export` rows cli/admin.py `record` keeps): when,
  who, the signer and what each held;
- retention: each kind lifecycle.yml `retention` keeps for a number of days, with its closed rows, and tonight's
  removals as core.retention `due` reads them at the schedule's next `mand retention` run (schedule.yml), removing
  nothing;
- keys: each key of the keys' registry by name only, never a value (evidence.rotation `load`): who holds it, its due
  day and its state as the watch keeps it on its `rotation` row (lifecycle.yml `rotation.states`), else as keys.yml
  says today, and the keys keys.yml no longer names, retired;
- training: each person's latest training record per topic, current or due, and the people named with none
  (core.metrics `literacy`);
- redacted: what the watch removed before recording, by kind and field, over every pass (core.engine's
  `evidence.redacted` transitions, never a value), and erasures: the erasure records retention left (evidence.chain
  `ERASED`), newest first, both counted in the one read of the snapshot that counts the ledger (`tally`).

What the terminal reads is read in the request from what the watch and the commands keep (core.reads `readings`,
STK-4492, `checked`): the chain's check as of the watch's last pass (holds, or its first break) with the entries
retention erased, and `mand leaks`'s last scan, each finding by kind and place, never a value. No request checks the
chain or scans a file. Remove now and Scan now are Run now on the schedule's job that runs `mand retention --apply` or
`mand leaks` (core.queue `ask`, `POST /api/jobs/<name>/run`, STK-4491), each with the Run now that waits and the job's
last run (`jobs`); a schedule with no such job draws neither, and says the command.

`page(...)` is the ledger browser's page, read on request by index (the transitions' `seq`), newest first, never the
ledger whole: each transition's time, row, states, rule, verdict, who and its link in the hash chain, found by an
issue's key, a rule or a person. `head(...)` is the chain's last links, by the same index.

Every row names the rule that decides it, with its file (`rule`, UI31). A person is named as the ledger and the rules
know them (core.names `names`), else by their people.yml id, and `renamed` names them again by the names Multica gave at
a sign-in, as Incidents does; an agent's account by the name the stack knows it by (core.names `agent_names`, as
Agents names it), else by its id (STK-4017).

Its calls (cli/page.py): `GET /api/record` is Record (STK-3732): the exports, retention, keys by name and training as
stored, and the ledger browser's page, found by an issue's key, a rule or a person and paged by `before`, with the
chain's last links, both read by index in the request, never the ledger whole. The export itself is the page's own `POST
/api/record` (cli/admin.py `record`). `POST /api/record/training` is Add a record (`api_training`, STK-4500): one
person's training, written as the signed-in person through cli/evidence.py `train`, the rows `mand training` writes,
for a person who holds `release` (the owner holds every right), and shown at once (`said_on`, the mark `TRAINED`).
A rules draft that holds a credential's shape is refused, naming its kind, never its value (`credential_shaped`, a
check of every file, `page.Screen.checks`).

For a change here: it stores the exports, retention, keys by name and training like any screen, but its ledger browser
and chain are read in the request by index (the transitions' `seq`, `page` and `head`), never through the snapshot; its
six tabs are addresses of one screen (`area:record:<tab>`, `renderStudio`'s item), so the headless check frames its
Export tab as a row of its own (`area:record:export`) beside Overview's record card. It is held on `make_record`
(tests/test_reads.py), served by `record_srv` (tests/screens/test_record.py).
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path

from mandately.cli import page as page_
from mandately.core import metrics, reads
from mandately.core import queue as core_queue
from mandately.core import retention as core_retention
from mandately.core import schedule as core_schedule
from mandately.core import schema as core_schema
from mandately.core import standards as core_standards
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicyError, PolicySet
from mandately.evidence import chain, redact, rotation
from mandately.core import names as core_names

PAGE = 25                   # transitions on one page of the browser: Record > Ledger stays under three screens at rest
LINKS = 4                   # the chain's last links drawn above it
REMOVALS = 20               # tonight's removals listed; the rest are counted
EXPORTS = 5                 # the exports listed, newest first
FINDS = ("key", "rule", "person")
HASH = 8                    # the characters of a hash the page shows
ERASURES = 5                # the erasure records listed, newest first; the rest are counted
FOUND = 20                  # the last leak scan's findings listed; the rest are counted
REDACTED = "evidence.redacted"  # core.engine's rule for a credential it removed before recording (core.passes)
TRAINED = "record:trained"  # the mark Add a record keeps, its time: the stored screen's training is read again after it
TRAIN = "release"           # the right Add a record needs, as Run now's (core.control RIGHT); the owner holds every one


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def data(policy: PolicySet, ledger: Ledger, folder, now: datetime) -> dict:
    """Everything Record shows but the browser's page (above), from the snapshot `ledger`; `folder` the rules as merged,
    for keys.yml and schedule.yml."""
    t = tally(ledger)
    return {"read": True, "ledger": counts(ledger), "exports": exports(ledger),
            "retention": retention(policy, ledger, folder, now), "keys": keys(policy, ledger, folder, now),
            "training": training(policy, ledger, now), "redacted": t["redacted"], "erasures": t["erasures"],
            "rules": {"chain": rule("evidence/chain.py", "link"), "export": rule("people.yml", "owner"),
                      "check": rule("core/passes.py", "recorded_in"), "redacted": rule("core/engine.py", "apply"),
                      "shapes": rule("evidence/redact.py", "SHAPES"), "leaks": rule("evidence/leaks.py", "scan"),
                      "scan": rule(rotation.FILE, "scan"), "train": rule("people.yml", f"roles.{TRAIN}"),
                      "exported": rule("cli/admin.py", "export.signed"),
                      "retention": rule("lifecycle.yml", "retention"),
                      "keys": rule(rotation.FILE, "keys"), "training": rule("core/metrics.py", "literacy"),
                      "named": rule("people.yml", "roles")}}


def counts(ledger: Ledger) -> dict:
    """The rows and the transitions the ledger holds (erasure records among them), once per snapshot."""
    t = tally(ledger)
    return {"rows": t["rows"], "transitions": t["transitions"]}


def tally(ledger: Ledger) -> dict:
    """One read of the snapshot's transitions for Record, once per snapshot: how many rows and transitions; what the
    watch redacted over all its passes, [kind, field, count] by kind and field with the `total` (each
    `evidence.redacted` transition, core.engine `apply`); and the erasure records, newest first (`ERASURES` of them),
    with how many entries each removed and its rule, and the `total`."""
    def make() -> dict:
        found: dict[tuple[str, str], int] = {}
        gone, n = [], 0
        for t in ledger.transitions():
            n += 1
            if t.rule == REDACTED:
                k = (str((t.data or {}).get("kind") or "credential"), str((t.data or {}).get("field") or ""))
                found[k] = found.get(k, 0) + 1
            elif t.to_state == chain.ERASED:
                gone.append(t)
        gone.sort(key=lambda t: t.at, reverse=True)
        return {"rows": sum(1 for _ in ledger.rows()), "transitions": n,
                "redacted": {"total": sum(found.values()),
                             "by": [[kind, where, c] for (kind, where), c in sorted(found.items())]},
                "erasures": {"total": len(gone), "rows": [
                    {"row": t.row_id, "at": t.at.isoformat(), "entries": len(chain.erased_seqs(t)),
                     "rule": rule("lifecycle.yml", (t.rule or "").split("@", 1)[0])
                     if (t.rule or "").startswith("retention.") else rule("core/retention.py", "record_for")}
                    for t in gone[:ERASURES]]}}
    return reads.memo(ledger, "record.tally", make)


def exports(ledger: Ledger) -> list[dict]:
    """The signed exports made from the page, newest first: when, who (their id), the signer, what it held."""
    rows = sorted(ledger.rows(kind="export"), key=lambda r: r.opened, reverse=True)
    return [{"at": r.opened.isoformat(), "id": str(r.data.get("by") or ""), "by": str(r.data.get("by") or ""),
             "signer": r.data.get("signer"), "rows": r.data.get("rows"), "transitions": r.data.get("transitions"),
             "file": r.data.get("file"), "rule": rule("cli/admin.py", "export.signed")} for r in rows[:EXPORTS]]


def _next_run(job: core_schedule.Job, now: datetime) -> datetime | None:
    """When `job` runs next on its cadence, as cron reads it on this machine; None for one it cannot place."""
    try:
        return core_schedule.last_due(job, now) + timedelta(seconds=core_schedule.seconds(job.every))
    except (ValueError, KeyError):
        return None


def _jobs(folder) -> core_schedule.Jobs:
    try:
        return core_schedule.load(folder)
    except (PolicyError, OSError):
        return core_schedule.Jobs()


def job_running(jobs, verb: str, flag: str | None = None) -> core_schedule.Job | None:
    """The schedule's job whose command is `mand <verb>`, with `flag` among its words where one is given (`mand
    retention --apply`, `mand leaks`), or None."""
    return next((j for j in jobs if j.run.split()[:2] == ["mand", verb] and (flag is None or flag in j.run.split()[2:])),
                None)


def retention(policy: PolicySet, ledger: Ledger, folder, now: datetime) -> dict:
    """Each kind lifecycle.yml `retention` keeps for a number of days, in the file's order, with its closed rows and
    how many go tonight; tonight's removals as core.retention `due` reads them at the next run of the schedule's job
    that runs `mand retention` (now, when no job runs it). Removes nothing."""
    job = job_running(_jobs(folder), "retention")
    at = (_next_run(job, now) if job is not None else None) or now
    due = core_retention.due(policy, ledger, at) if policy.retention else []
    going: dict[str, int] = {}
    for r in due:
        going[r.kind] = going.get(r.kind, 0) + 1
    kinds = [{"kind": k, "days": d, "closed": sum(1 for r in ledger.rows(kind=k) if r.closed is not None),
              "going": going.get(k, 0), "rule": rule("lifecycle.yml", f"retention.{k}")}
             for k, d in policy.retention.items()]
    return {"kinds": kinds, "at": at.isoformat(), "job": job.name if job is not None else None,
            "removals": [{"row": r.row_id, "kind": r.kind, "closed": r.closed.isoformat(), "days": r.days}
                         for r in due[:REMOVALS]], "total": len(due),
            "rule": rule("lifecycle.yml", "retention"),
            "job_rule": rule(core_schedule.FILE, f"jobs.{job.name}") if job is not None else None,
            "erasure_rule": rule("core/retention.py", "record_for")}


def keys(policy: PolicySet, ledger: Ledger, folder, now: datetime) -> dict:
    """Each key of the registry by name only: the keys with a due day first, soonest first, then the keys held and
    never rotated here, then the retired. Its state is its `rotation` row's, as the watch keeps it, else what keys.yml
    says today (`kept` False until the watch reads it); `from` says whether the team's keys.yml names it or the
    default pack's rows (UI30). `problem` is keys.yml's mistake, when it has one."""
    try:
        reg = rotation.load(folder, policy)
    except PolicyError as e:
        return {"keys": [], "problem": str(e)}
    today = now.astimezone(timezone.utc).date()
    rows = {str(r.data.get("name") or r.id.removeprefix("rotation:")): r for r in ledger.rows(kind="rotation")}
    out = []
    for k in reg.keys:
        row = rows.pop(k.name, None)
        if k.due is not None:
            kept = row is not None and row.closed is None
            state = row.state if kept else "due" if today >= k.due else "current"
            state_rule = rule("lifecycle.yml", f"rotation.states.{state}")
        else:
            kept, state, state_rule = False, "held", rule(rotation.FILE, f"keys.{k.name}.held_by")
        out.append({"name": k.name, "state": state, "kept": kept, "due": k.due.isoformat() if k.due else None,
                    "rotated": k.rotated.isoformat() if k.rotated else None, "every": k.every,
                    "held_by": list(k.held_by), "from": "team" if k.name in reg.listed else "the default pack",
                    "rule": rule(rotation.FILE, f"keys.{k.name}"), "state_rule": state_rule})
    for name, row in sorted(rows.items()):
        if row.state == "retired":
            out.append({"name": name, "state": "retired", "kept": True, "due": row.data.get("due"), "rotated": None,
                        "every": None, "held_by": [], "from": None, "rule": rule(rotation.FILE, f"keys.{name}"),
                        "state_rule": rule("lifecycle.yml", "rotation.states.retired")})
    order = {"due": 0, "current": 1, "held": 2, "retired": 3}
    out.sort(key=lambda k: (order.get(k["state"], 4), k["due"] or "", k["name"]))
    return {"keys": out, "problem": None}


def training(policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """Each person's latest record per topic, current or due, and the people people.yml names with none (core.metrics
    `literacy`, read at `now`)."""
    lit = metrics.literacy(policy, ledger, now, now)
    records = [{"id": e["person"], "by": e["person"], "topic": e["topic"], "date": e["date"],
                "valid_until": e["valid_until"], "state": e["state"], "rule": rule("core/metrics.py", "literacy")}
               for e in lit["records"]]
    return {"records": records, "none": [{"id": p, "by": p} for p in lit["no_record"]],
            "incomplete": lit["incomplete"]}


def renamed(found: dict, names: dict[str, str]) -> dict:
    """Record as stored, with each person named as Multica or the rules name them where `names` (people.yml's id -> a
    name) has them: who made each export, and each person's training."""
    def named(x: dict) -> dict:
        return {**x, "by": names.get(x["id"]) or x["by"]}
    t = found.get("training") or {}
    return {**found, "exports": [named(e) for e in found.get("exports") or []],
            "training": {**t, "records": [named(r) for r in t.get("records") or []],
                         "none": [named(p) for p in t.get("none") or []]}}


# --- what the terminal reads, as kept (STK-4492), and the jobs Remove now and Scan now run (STK-4491) -------------------
def checked(ledger) -> dict:
    """The chain's check as of the watch's last pass and `mand leaks`'s last scan, as they were kept (core.reads
    `readings`): `chain` {at (the pass), holds, since, upto, checked, erased, and broke and why where it does not hold},
    None before the watch's first pass kept one; `leaks` {at, files, again, count, found ([kind, file, line, field],
    the first FOUND)}, None before the first scan. Reads one entry and three marks, never the chain."""
    got = reads.readings(ledger)
    last, scan = got.get("pass") or {}, got.get("leaks")
    chk = last.get("chain") if isinstance(last.get("chain"), dict) else None
    return {"chain": {**{k: chk.get(k) for k in ("holds", "since", "upto", "checked", "erased", "broke", "why")},
                      "at": last.get("at")} if chk else None,
            "leaks": {**{k: scan.get(k) for k in ("at", "files", "again", "count")},
                      "found": [list(f) for f in (scan.get("found") or [])[:FOUND]]} if scan else None}


def jobs(ledger, folder) -> dict:
    """The schedule's jobs Remove now and Scan now ask to run (`retention`, `leaks`), each {name, title, asked (the
    Run now that waits: who and when, else None), last (its last run: state, started, finished, else None), rule}, or
    None where no job of schedule.yml runs the command: `mand retention --apply` for Remove now, never the preview
    `mand retention` alone, which removes nothing; `mand leaks` for Scan now."""
    found, waiting, last = _jobs(folder), core_queue.asked(ledger), core_queue.runs(ledger)

    def one(verb: str, flag: str | None = None) -> dict | None:
        job = job_running(found, verb, flag)
        if job is None:
            return None
        a, r = waiting.get(job.name), last.get(job.name)
        return {"name": job.name, "title": job.title or job.name,
                "asked": {"by": a.name, "at": a.at.isoformat()} if a else None,
                "last": {"state": r.state, "started": r.started.isoformat(),
                         "finished": r.finished.isoformat() if r.finished else None} if r else None,
                "rule": rule(core_schedule.FILE, f"jobs.{job.name}")}
    return {"retention": one("retention", "--apply"), "leaks": one("leaks")}


def said_on(found: dict, policy: PolicySet, ledger, at: datetime, now: datetime) -> dict:
    """Record as stored with a training record added on the page since it was read at `at` (the mark `TRAINED`) read
    on top, from the literacy rows alone, so the person's own record shows at once."""
    raw = ledger.marks(TRAINED).get(TRAINED)
    try:
        since = datetime.fromisoformat(raw) if raw else None
    except ValueError:
        since = None
    return {**found, "training": training(policy, ledger, now)} if since and since >= at else found


def _day_of(value, what: str) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        d = datetime.fromisoformat(str(value))
    except ValueError as e:
        raise page_.Refused(f"{what} is not a day. Pick one, like 2026-11-16.") from e
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def api_training(call, body: dict) -> dict:
    """POST /api/record/training {person, topic, evidence, on, valid_until}: Add a record, one person's training, as
    `mand training` records it (cli/evidence.py `train`), written on the ledger as the signed-in person, who holds
    `release` (the owner holds every right); a refusal in words, the right's naming who holds it, keeps nothing."""
    from mandately.cli import evidence
    pg = call.page
    if pg.team is None:
        raise page_.Refused("A training record is added on your stack's page, where you sign in with Multica. Here, "
                            "mand admin shows your rules only, and mand training records one.", HTTPStatus.FORBIDDEN)
    policy = pg.team.rules()
    who = call.who(policy)
    if policy.is_agent(who):
        raise page_.Refused(f"{who} is an agent's account. Only a person records training.", HTTPStatus.FORBIDDEN)
    if not policy.has_role(who, TRAIN):
        held = policy.holders(TRAIN)
        may = f"{', '.join(held[:-1])} and {held[-1]}" if len(held) > 1 else held[0] if held else "Nobody"
        raise page_.Refused(f"Recording training needs `{TRAIN}` in people.yml, and you hold none, so nothing was "
                            f"recorded. {may} may record it.", HTTPStatus.FORBIDDEN)
    text = lambda k: " ".join(str(body.get(k) or "").split())          # noqa: E731
    person, topic, proof = policy.person(text("person")), text("topic"), text("evidence")
    if not person or not topic:
        raise page_.Refused("Name the person and the topic.")
    if not proof:
        raise page_.Refused("Say where the proof is: a certificate's number or a document's path.")
    leak = sorted({k for t in (person, topic, proof) for k in redact.text(t)[1]})
    if leak:
        raise page_.Refused(f"Nothing was recorded: it holds what looks like a credential ({', '.join(leak)}). Name "
                            "where the proof is, never a secret.")
    now = pg.keeper.clock()
    at = _day_of(body.get("on"), "Done on") or now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0,
                                                                                      microsecond=0)
    until = _day_of(body.get("valid_until"), "Valid until")
    if until is not None and until <= at:
        raise page_.Refused("Valid until is on or before the day the training was done. Give a later day.")
    with pg.opened() as led:
        said = evidence.train(policy, led, person, topic, proof, at, until, who, "person")
        led.set_mark(TRAINED, now.isoformat())
    return {"person": person, "topic": topic, "says": " ".join(said), "at": now.isoformat()}


def credential_shaped(folder, paths: list[str]) -> str | None:
    """The page's own check of every rules file (`page.Screen.checks`, `*`): a changed file that holds a credential's
    shape (evidence.redact `SHAPES`: a token, a key, a webhook's address) is refused, naming the kind, never the value,
    as the watch removes one from what it records. A secret is named in keys.yml, never written."""
    for path in paths:
        f = Path(folder) / path
        text = f.read_text(errors="replace") if f.is_file() else ""
        kinds = [kind for kind, shape in redact.SHAPES if shape.search(text)]
        if kinds:
            return (f"{path} holds what looks like a credential ({', '.join(kinds)}). Name a secret by the setting "
                    "that holds it, in keys.yml, never write its value.")
    return None


# --- the browser, by index ------------------------------------------------------------------------------------------
COLUMNS = ("t.seq, t.row_id, t.at, t.from_state, t.to_state, t.actor, t.actor_type, t.verdict, t.rule, t.hash, r.kind")


def _ph(ledger) -> str:
    return getattr(ledger, "PLACEHOLDER", "?")


def _actors(policy: PolicySet, names: dict[str, str], q: str) -> list[str]:
    """The ids a person's name, email or id `q` is recorded under: their people.yml id and every alias of it."""
    low = q.strip().lower()
    ids = {pid for pid, n in names.items() if n.strip().lower() == low} | {policy.person(low), policy.person(q.strip())}
    return sorted(ids | {a for a, pid in policy.aliases.items() if pid in ids} | {q.strip(), low})


def _where(policy: PolicySet, names: dict[str, str], by: str, q: str, ph: str) -> tuple[str, list]:
    """The filter of a find, as SQL and its arguments: an issue's key (its row, or a row named by it), a rule (any part
    of it, any case) or a person (by name, email or id)."""
    q = q.strip()
    if not q:
        return "", []
    if by == "key":
        key = q.upper() if "/" not in q else q
        return f"(t.row_id = {ph} OR t.row_id = {ph} OR t.row_id LIKE {ph})", [key, f"board:{key}", f"%:{key}"]
    if by == "rule":
        return f"LOWER(t.rule) LIKE {ph}", [f"%{q.lower()}%"]
    ids = _actors(policy, names, q)
    return (f"(t.actor IN ({','.join([ph] * len(ids))}) OR LOWER(t.actor) LIKE {ph})", [*ids, f"%{q.lower()}%"])


def _shown(policy: PolicySet, names: dict[str, str], seq: int, row_id: str, at, frm, to, actor, actor_type, verdict,
           rule_, hash_, kind) -> dict:
    pid = policy.person(actor) if actor_type == "person" else actor
    by = names.get(pid) or names.get(policy.person(actor)) or ("Mandately" if actor_type == "bot" else pid)
    return {"seq": seq, "row": row_id, "key": row_id.split(":", 1)[-1], "kind": kind or "row",
            "at": at if isinstance(at, str) else at.isoformat(), "from": frm, "to": to, "verdict": verdict,
            "rule": rule_ or "", "by": by, "by_id": pid, "by_kind": actor_type, "hash": (hash_ or "")[:HASH]}


def page(ledger, policy: PolicySet, names: dict[str, str], by: str = "key", q: str = "", before: int | None = None,
         limit: int = PAGE) -> dict:
    """One page of the browser: the `limit` transitions before `before` (a seq; the newest when None) that the find
    keeps, newest first, read by index; `next` the seq the page after it starts before, None on the last."""
    if by not in FINDS:
        raise ValueError(f"Find by {', '.join(FINDS)}, not {by}.")
    db = getattr(ledger, "db", None)
    if db is None:                                  # any other Ledger: its own chain, in memory
        return _page_of(ledger, policy, names, by, q, before, limit)
    ph = _ph(ledger)
    where, args = _where(policy, names, by, q, ph)
    clauses = [c for c in (where, f"t.seq < {ph}" if before is not None else "") if c]
    args += [before] if before is not None else []
    sql = (f"SELECT {COLUMNS} FROM transitions t LEFT JOIN rows r ON r.id = t.row_id"
           f"{' WHERE ' + ' AND '.join(clauses) if clauses else ''} ORDER BY t.seq DESC LIMIT {int(limit) + 1}")
    found = db.execute(sql, args).fetchall()
    shown = [_shown(policy, names, *f) for f in found[:limit]]
    return {"rows": shown, "next": shown[-1]["seq"] if len(found) > limit else None, "by": by, "q": q.strip(),
            "before": before}


def _page_of(ledger, policy, names, by, q, before, limit) -> dict:
    q_ = q.strip()
    ids = set(_actors(policy, names, q_)) if by == "person" and q_ else set()

    def keeps(t) -> bool:
        if not q_:
            return True
        if by == "key":
            key = q_.upper() if "/" not in q_ else q_
            return t.row_id in (key, f"board:{key}") or t.row_id.endswith(f":{key}")
        if by == "rule":
            return q_.lower() in (t.rule or "").lower()
        return t.actor in ids or q_.lower() in t.actor.lower()
    found = [(s, t) for s, t in ledger.chain() if not isinstance(t, chain.Erased)
             and (before is None or s < before) and keeps(t)][::-1][:limit + 1]
    shown = [_shown(policy, names, s, t.row_id, t.at, t.from_state, t.to_state, t.actor, t.actor_type, t.verdict,
                    t.rule, t.hash, getattr(ledger.get(t.row_id), "kind", None)) for s, t in found[:limit]]
    return {"rows": shown, "next": shown[-1]["seq"] if len(found) > limit else None, "by": by, "q": q_,
            "before": before}


def head(ledger, policy: PolicySet, names: dict[str, str], n: int = LINKS) -> list[dict]:
    """The chain's last `n` links, oldest first: each transition with its row and the start of its hash."""
    return page(ledger, policy, names, "key", "", None, n)["rows"][::-1]


# --- what it changes (STK-4073) ----------------------------------------------------------------------------------------
KEYS, LIFECYCLE, STANDARDS = rotation.FILE, "lifecycle.yml", core_standards.FILE
VIEW, ROW = "area:record", "[]"
# A key's rotation, as the columns of its row (cli/admin.py `control`): `made` is a row inside the row, left to Files.
KEY_COLUMNS = ("rotated", "every", "due", "held_by")
FILES_ONLY = {
    (KEYS, "keys.[].name"): "a key's name, its key in `keys`: Add a key names a new one, and a new name is a new key",
    (KEYS, "keys.[].made"): "how the stack makes one of its own keys: the default pack's rows only, never a team's "
                            "(evidence.rotation `over`)",
    (STANDARDS, "over"): "the pack the mapping is read over: Standards draws each row read-only, with the file it is "
                         "read from",
    (STANDARDS, "rows"): "each obligation: Standards draws it read-only, as core.standards `load` reads it",
}


def retention_kinds() -> list[dict]:
    """Each kind lifecycle.yml `retention` takes, in its schema's order: its title, and the row it removes in words,
    from the schema's help ("a closed agent run row")."""
    node = ((core_schema.schema(LIFECYCLE) or {}).get("properties") or {}).get("retention") or {}
    out = []
    for kind, sub in (node.get("properties") or {}).items():
        m = re.search(r"closed (.+?) row", str(sub.get("description") or ""))
        out.append({"kind": kind, "title": str(sub.get("title") or kind), "noun": m.group(1) if m else kind,
                    "rule": rule(LIFECYCLE, f"retention.{kind}")})
    return out


FIELDS = (*(page_.Field(KEYS, ("keys", ROW, c), VIEW, "keys", part="row") for c in KEY_COLUMNS),
          page_.Field(KEYS, ("scan",), VIEW, "keys"),
          *(page_.Field(LIFECYCLE, ("retention", k["kind"]), VIEW, "retention", part="row") for k in retention_kinds()))


def key_names(folder, policy: PolicySet | None) -> list[str]:
    """Each key the Keys tab draws as a setting: the registry's (the team's rows over the default pack's), in its order;
    where keys.yml has a mistake, the names its text and the default pack's give."""
    try:
        return [k.name for k in rotation.load(folder, policy).keys]
    except (PolicyError, AttributeError):
        mine = (page_.yaml_of(page_.text_of(folder, KEYS)) or {}).get("keys")
        return list(dict.fromkeys([*(k.name for k in rotation.defaults().keys),
                                   *(str(n) for n in (mine if isinstance(mine, dict) else {}))]))


def drawn(folder, policy: PolicySet | None) -> list[tuple[str, tuple[str, ...]]]:
    """Each setting Record draws, as (file, key): each key's row, `scan`, and each kind's retention."""
    return [*((KEYS, ("keys", n)) for n in key_names(folder, policy)), (KEYS, ("scan",)),
            *((LIFECYCLE, ("retention", k["kind"])) for k in retention_kinds())]


def key_of(file: str, key) -> str:
    """A setting's place in `settings`, as the page names it: `JSON.stringify([file, ...key])`."""
    return json.dumps([file, *key], separators=(",", ":"))


_SETTINGS: dict = {}


def settings(admin, folder, policy: PolicySet | None) -> dict:
    """What `/api/where` (cli/admin.py `Admin.where`) answers for each setting Record draws (`drawn`), by `key_of`: one
    read for the screen, kept while keys.yml and lifecycle.yml say the same."""
    texts = (id(admin), page_.text_of(folder, KEYS), page_.text_of(folder, LIFECYCLE))
    if _SETTINGS.get("texts") != texts:
        out = {key_of(f, k): admin.where(f, json.dumps(list(k))) for f, k in drawn(folder, policy)}
        _SETTINGS.clear()
        _SETTINGS.update(texts=texts, settings=out)
    return _SETTINGS["settings"]


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_said(d: date) -> str:
    """A day as the page says it in a badge (record.js `recShort`): "1 Nov 2026"."""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def due_before_rotated(folder, paths: list[str] | None = None) -> str | None:
    """The page's own check of keys.yml (`page.Screen.checks`): a key whose own due day comes before the day it was last
    rotated, in the words its fields use (their titles in admin/schemas/keys.yml.json) and the page's days; None where
    none does. The loader takes `due` and `rotated` together and reads the due day. It opens with the file and the key,
    `keys.yml: keys.<name>: `, which the key's own setting leaves out (shell.js `settingTail`), as it names them."""
    named = (page_.yaml_of(page_.text_of(folder, KEYS)) or {}).get("keys")
    for name, spec in (named if isinstance(named, dict) else {}).items():
        rotated, due = (spec.get("rotated"), spec.get("due")) if isinstance(spec, dict) else (None, None)
        if isinstance(rotated, date) and isinstance(due, date) and due < rotated:
            title = {c: str((core_schema.at_path(KEYS, ["keys", name, c]) or {}).get("title") or c)
                     for c in ("due", "rotated", "every")}
            return (f"{KEYS}: keys.{name}: {title['due']} ({day_said(due)}) is before {title['rotated']} "
                    f"({day_said(rotated)}). Pick a later day, or set {title['every']} instead.")
    return None


# --- standards.yml, through its loader (core.standards, STK-4216) -------------------------------------------------------
def standards(folder) -> dict:
    """standards.yml's rows as core.standards `load` reads them, held to its schema, read-only: each obligation with the
    rules file and keys that support it, or its gap, and where the row is read from (`pack`): the team's file, or the
    pack it is written over, or the default pack's, which is private until the lawyer's read (STK-3020,
    .publish-exclude) and so absent from a published install. `has` False where neither is there; `problem` the file's
    mistake in words."""
    try:
        found = core_standards.load(folder)
    except PolicyError as e:
        mine = (Path(folder) / STANDARDS).is_file()
        return {"has": True, "rows": [], "problem": str(e),
                "from": STANDARDS if mine else core_standards.where("default")}
    if found is None:
        return {"has": False, "rows": [], "problem": None, "from": None}
    names = core_standards.names()
    return {"has": True, "problem": None, "from": found.path, "rows": [
        {"standard": o.standard, "name": names.get(o.standard, o.standard), "id": o.id, "title": o.title,
         "gap": o.gap, "met_by": [{"file": f, "keys": list(keys)} for f, keys in o.rules], "to_check": o.to_check,
         "pack": o.pack, "rule": rule(STANDARDS if o.pack == core_standards.TEAM else core_standards.where(o.pack),
                                      f"rows.{o.standard}")} for o in found.rows]}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Record as the page keeps it (core.reads), with the rules' version alone."""
    return "record", lambda snap, now: data(policy, snap, pg.folder, now)


def api_record(call) -> dict:
    """GET /api/record?by=&q=&before=: Record (`data`) as stored, with the ledger browser's page and the chain's last
    links read by index now (`page`, `head`), the stack's signer and whether this person may export. The export itself
    is the page's own POST /api/record (cli/admin.py `record`)."""
    pg = call.page
    if pg.team is None:
        raise page_.Refused("Record reads your ledger, on your stack's page, where you sign in with Multica. Here, mand "
                            "admin shows your rules only.", HTTPStatus.NOT_FOUND)
    before = call.query.get("before") or None
    if before is not None and not before.isdigit():
        raise page_.Refused("A page starts before a row's number.", HTTPStatus.BAD_REQUEST)
    policy = pg.team.rules()
    mine, now = kept(pg, policy), pg.keeper.clock()
    with pg.opened() as led:
        out, at = call.screen(led, mine, policy.version,
                              said=lambda v, led_, at_: said_on(v, policy, led_, at_, now))
        names = {**core_names.agent_names(policy, led), **core_names.names(policy, led, pg.team.names())}
        try:
            found = page(led, policy, names, call.query.get("by") or "key", call.query.get("q", ""),
                         int(before) if before else None)
        except ValueError as e:
            raise page_.Refused(str(e), HTTPStatus.BAD_REQUEST) from e
        links = head(led, policy, names)
        kept_now, run = checked(led), jobs(led, pg.folder)
    return {**renamed(out, names), "page": found, "chain": links, "signer": pg.signing[1] if pg.signing else None,
            "owner": bool(call.person.owner), "as_of": at, "reading": pg.keeper.reading(mine[0]),
            "checked": kept_now, "jobs": run,
            "settings": settings(pg.admin, pg.folder, policy), "kinds": retention_kinds(),
            "standards": standards(pg.folder)}


# Record's tabs, each at its own address (record.js `RC_TABS`): /record opens the first.
PATH_TABS = ("ledger", "export", "retention", "keys", "training", "standards")
SCREEN = page_.Screen("record", paths={"area:record": "/record", **{f"area:record:{t}": f"/record/{t}" for t in PATH_TABS}},
                     views=("area:record",), get={"/api/record": api_record},
                      post={"/api/record/training": api_training},
                      kept=(page_.Kept(kept, "/api/record"),),
                      fields=FIELDS, files_only=FILES_ONLY, checks={KEYS: due_before_rotated, "*": credential_shaped},
                      verbs={"ledger --kind": "area:record:ledger", "export": "area:record:export",
                             "retention": "area:record:retention", "training": "area:record:training",
                             "retention --apply": "area:record:retention", "leaks": "area:record:keys"})
