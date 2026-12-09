# SPDX-License-Identifier: BUSL-1.1
"""What Agents > Runner shows of the runner's surroundings (STK-5028, from cli/runner_page.py, which draws it): where a
rules file's values come from (`origin`), the isolation check's last result and whether it is late (`isolation`, over
the schedule's job that runs it, `_check_job`, and a Run now on it that waits, `asked`), each seat of routing.yml with
its state, loans, runs and price (`seats`), and the test boxes up, wanted and gone with each one's hours of its cap, and
each person's own box (`boxes`). What the runner itself keeps (its jobs, its queue, its zones) is read by the screen
from the runner's own modules, which the core does not import.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from mandately.core import boxes as core_boxes
from mandately.core import health, minter, personal, schedule, seats as core_seats, spend
from mandately.core.ledger import Ledger
from mandately.core.policy import DEFAULT_PACK, PolicyError, PolicySet
from mandately.core.yamlio import yaml_load

JOB_DAYS = 14                   # the test boxes deleted in the last this many days, as Agents reads runs
CHECK = ("runner", "check")     # the command `mand runner check` the schedule runs
GONE_LIMIT = 5                  # the test boxes deleted in the last JOB_DAYS days: at most this many, newest first


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def origin(folder: Path, file: str) -> dict:
    """Where a rules file's values come from: the team's own file, the default pack's when the team has none, or
    nowhere (`none`) for a file neither holds."""
    if (folder / file).is_file():
        return {"file": file, "from": "your rules"}
    if (DEFAULT_PACK / file).is_file():
        return {"file": file, "from": "the default pack"}
    return {"file": file, "from": "none"}


def _check_job(folder: Path) -> dict | None:
    """The schedule.yml job that runs `mand runner check`, with its cadence and where it is read from."""
    try:
        jobs_ = schedule.load(folder)
    except PolicyError:
        return None
    for j in jobs_:
        words = j.run.split()
        if words[:1] and words[0] in schedule.MAND and tuple(words[1:3]) == CHECK:
            return {"name": j.name, "every": j.every, "run": j.run,
                    "rule": rule(schedule.FILE, f"jobs.{j.name}"), "from": origin(folder, schedule.FILE)["from"]}
    return None


def isolation(ledger: Ledger, folder: Path, now: datetime) -> dict:
    """The last isolation check (core.health `ISOLATION`), read as `mand health` reads it: `never` with no mark,
    `unreadable`, `found` with what it found, `late` past core.health `ISOLATION_AFTER`, else `clean`."""
    after = round(health.ISOLATION_AFTER.total_seconds() / 60)
    base = {"job": _check_job(folder), "after_min": after, "rule": rule("core/health.py", "isolation")}
    raw = ledger.marks(health.ISOLATION).get(health.ISOLATION)
    if raw is None:
        return {**base, "state": "never"}
    try:
        mark = json.loads(raw)
        at = datetime.fromisoformat(mark["at"])
    except (ValueError, KeyError, TypeError):
        return {**base, "state": "unreadable"}
    found = int(mark.get("findings") or 0)
    seen = mark.get("seen") if isinstance(mark.get("seen"), dict) else {}
    kinds = [{"zone": z, "kind": k, "n": int(n)} for z, s in seen.items() if isinstance(s, dict)
             for k, n in sorted((s.get("found") or {}).items())]
    state = "found" if found else "late" if now - at > health.ISOLATION_AFTER else "clean"
    return {**base, "state": state, "at": at.isoformat(), "findings": found, "zones": mark.get("zones"),
            "containers": mark.get("containers"), "kinds": kinds, "seen": seen}


def asked(ledger: Ledger, job: dict | None) -> dict | None:
    """A Run now on the isolation check's job that waits for the scheduler's next beat (core.queue `ASKED`): who asked
    and when; None for none, or a mark that does not read."""
    from mandately.core import queue as core_queue
    if job is None:
        return None
    raw = ledger.marks(f"{core_queue.ASKED}{job['name']}").get(f"{core_queue.ASKED}{job['name']}")
    try:
        a = core_queue.Asked.read(job["name"], raw) if raw else None
    except (ValueError, KeyError, TypeError):
        return None
    return {"by": a.by, "name": a.name, "at": a.at.isoformat()} if a else None


def seats(policy: PolicySet, ledger: Ledger, now: datetime) -> list[dict]:
    """Each seat routing.yml names, in its order (`seats`, then `other_seat`), as core.seats reads it now."""
    rules = policy.routing
    if rules is None:
        return []
    names = list(dict.fromkeys([*(s for s, _ in rules.seats), *([rules.other_seat] if rules.other_seat else [])]))
    doc = yaml_load(policy.source.get("routing.yml") or "") or {}     # display only: its agents as the file names them
    written = doc.get("seats") if isinstance(doc.get("seats"), dict) else {}
    first, end = spend.month_of(now)
    month = f"{first:%Y-%m}"
    runs = [r for r in ledger.rows(kind="run", since=first) if r.data.get("seat") and r.opened >= first]
    waiting = core_seats.waiting(ledger)
    out = []
    for name in names:
        row = ledger.get(f"{core_seats.PREFIX}{name}")
        lent = (row.data.get("lent") or None) if row is not None else None
        borrowed = core_seats.lend_to(name, ledger)
        price = ledger.get(spend.seat_id(name, month))
        sub = policy.subscriptions.get(name)
        agents = [str(a) for a in written.get(name) or []] or next((list(a) for s, a in rules.seats if s == name), [])
        resets = core_seats.limit_of(name, ledger, now)
        out.append({
            "name": name, "agents": agents, "other": name == rules.other_seat and not agents,
            "state": core_seats.LIMITED if resets else core_seats.LENT if lent else core_seats.FREE,
            "resets": resets.isoformat() if resets else None,
            "lent_to": {"seat": lent.get("to"), "until": lent.get("until")} if lent else None,
            "borrowed_from": {"seat": borrowed[0], "until": borrowed[1].get("until")} if borrowed else None,
            "runs": sum(1 for r in runs if r.data.get("seat") == name),
            "waiting": sum(1 for r in waiting if (r.data.get("limit") or {}).get("seat") == name),
            "price": {"list": price.data.get("list_month"), "billed": price.data.get("billed_month"),
                      "currency": price.data.get("currency")} if price is not None else
            {"list": sub["list"], "billed": sub["billed"], "currency": policy.currency} if sub else None,
            "lend": [{"from": ln.lender, "to": ln.to, "max_hours": ln.max_hours,
                      "rule": rule("routing.yml", f"lend[{ln.row}]")}
                     for ln in rules.lend if name in (ln.lender, ln.to)],
            "rule": rule("routing.yml", "other_seat" if name == rules.other_seat and not agents else f"seats.{name}"),
            "state_rule": rule("core/seats.py", core_seats.LIMITED_RULE if row is not None and row.data.get("limit")
                               else core_seats.LENT_RULE if lent else "seats"),
            "price_rule": rule("prices.yml", f"subscriptions.{name}") if sub or price is not None else None})
    return out


def boxes(policy: PolicySet, ledger: Ledger, conns: dict, now: datetime) -> dict:
    """The test boxes up now (core.minter), longest up first, each with its hours of its cap, and each person's own
    box people.yml names (core.personal), in the file's order."""
    try:
        cfg = core_boxes.settings((conns or {}).get("cloud") or {})[0]
    except (ValueError, TypeError):
        cfg = core_boxes.Settings()
    test, wanted, gone = [], [], []
    since = now - timedelta(days=JOB_DAYS)
    for r in ledger.rows(kind="box"):
        if r.data.get("personal"):
            continue
        if r.closed is not None:
            if r.state in (minter.DELETED, minter.LOST, minter.DROPPED) and r.closed >= since:
                last = None
                for t in ledger.transitions(r.id):
                    last = t
                gone.append({"id": r.id, "name": r.data.get("name") or r.id, "issue": r.data.get("issue"),
                             "state": r.state, "at": r.closed.isoformat(), "why": last.reason if last else None,
                             "rule": rule("core/minter.py", f"minter.{r.state}")})
            continue
        if not r.data.get("created"):
            if r.state == minter.PLANNED:
                wanted.append({"id": r.id, "issue": r.data.get("issue"), "since": r.opened.isoformat(),
                               "rule": rule("connections.yml", "cloud.max_boxes")})
            continue
        made = datetime.fromisoformat(r.data["created"])
        until = datetime.fromisoformat(r.data["until"]) if r.data.get("until") else \
            made + timedelta(hours=cfg.max_hours)
        test.append({"id": r.id, "name": r.data.get("name") or r.id, "state": r.state, "issue": r.data.get("issue"),
                     "made": made.isoformat(), "until": until.isoformat(),
                     "hours": round((now - made).total_seconds() / 3600, 1),
                     "cap": round((until - made).total_seconds() / 3600, 1), "over": until < now,
                     "rule": rule("connections.yml", "cloud.max_hours")})
    test.sort(key=lambda b: (b["made"], b["id"]))
    wanted.sort(key=lambda b: (b["since"], b["id"]))
    gone.sort(key=lambda b: (b["at"], b["id"]), reverse=True)
    own = []
    for b in getattr(policy, "boxes", ()) or ():
        row = ledger.get(b.row_id)
        state = row.state if row is not None else "none"
        up = (row.data.get("hours") or {}).get("up_until") if row is not None else None
        if b.host:                          # a team's host box: up until its host is released
            until = row.data.get("release_at") if row is not None and state == personal.RUNNING else None
        else:
            until = up if up and state == personal.RUNNING else personal.next_stop(b, now).isoformat() \
                if state == personal.RUNNING else None
        own.append({"id": b.row_id, "person": b.person, "name": row.data.get("name") if row is not None else None,
                    "issue": b.issue, "state": state, "until": until, "stop": f"{b.stop:%H:%M}" if b.stop else None,
                    "timezone": b.timezone, "may": [*([] if b.host else [b.person]),
                                                    *(p for p in policy.holders(personal.RIGHT) if p != b.person)],
                    "rule": rule("people.yml", f"{personal.KEY}.{b.person}")})
    return {"test": test, "wanted": wanted, "gone": gone[:GONE_LIMIT], "own": own, "max_hours": cfg.max_hours,
            "max_boxes": cfg.max_boxes}
