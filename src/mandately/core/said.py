# SPDX-License-Identifier: BUSL-1.1
"""What a job says through the one notice path (STK-3484): `mand notice "<summary>" ["<detail>"]`.

Carried over from the control plane's tools/alert.sh, which every one of its tools called with a one-line summary and
a few lines of detail, and whose tools/alert_policy.py decided push or hold by policy/alerts.yml. A team's own scripts
call `mand notice` the same way, so none carries an alert path of its own: what it says becomes a notice
(core.notify), and the rules in connections.yml `notify` decide push or hold by its text, the first that fits.

What is said is kept as the mark `said:<key>`: {kind, job, text, detail, first, last, count}. The key is the job and
the summary with its numbers and issue keys blurred (alert_policy.py `key_of`), so the same thing said again with
another count or time is the same notice, said again: its `last` and `count` move, and no second notice is pushed
until the rule's `every_h` has passed (core.notify). Anything shaped like a secret is taken out before it is kept.

A mark is kept KEEP after it was last said, then dropped (`sweep`): eight days, as the control plane's memo of its
pushes was (alert_policy.py `_memo_write`), so a rule's `every_h` of up to a week still knows its last push when a
daily or weekly job says the same again. core.health shows what was said in the last SHOWN, a day.

Kinds a script may say: `job.said`, anything a person should know, and `job.empty`, it ran and had nothing to do though
it should have (the same as the job's `empty` exit code in schedule.yml, for a script that goes on after it).

What a check of the team's own finds (`mand notice --found <kind> --subject <name> ...`, STK-4665) is a list, not a
notice: the subjects one job found now of one kind of finding core.health takes from the team's checks (REPORTED:
test boxes up with no box row, pull requests on no open work, a shared checkout with changes in it), kept whole as the
mark `found:<job>:<kind>` {kind, job, text, subjects, at} in place of that job's last list of the kind (`found`). So a
subject the next run no longer names is found no more, and an empty list says the check found nothing. A list older
than FOUND_FOR stands no more: the check stopped saying it, which core.health `failed_jobs` names. The watch keeps each
subject as a finding row (core.health `keep`); the control plane's hygiene kept its findings by key until a run no
longer found them (tools/hygiene.py:936 `merge`), and ran hourly (its host/schedule:26).
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta

from mandately.evidence import redact

MARK = "said:"
KINDS = ("job.said", "job.empty")
KEEP = timedelta(days=8)                                 # alert_policy.py: the memo of pushes is cut at 8 days
SHOWN = timedelta(hours=24)                              # what `mand health` lists
BLUR = re.compile(r"\b[A-Z][A-Z0-9_]*-\d+\b|\d+")       # an issue key or a number: a count, a time, a size
TEXT_MOST, DETAIL_MOST = 300, 1500                       # alert.sh cut its detail at 1500 characters
FOUND = "found:"                                         # what a check found: found:<job>:<kind> (`found`)
REPORTED = ("orphan_boxes", "orphan_pulls", "dirty_checkout")   # the kinds of finding a check reports (core.health)
FOUND_FOR = timedelta(hours=25)                          # a list stands this long: a daily check's, until its next


def key_of(job: str, text: str) -> str:
    """The mark's key: the job and the summary with its numbers blurred, so a count or a time in it makes no new one."""
    return hashlib.sha256(f"{job}\n{BLUR.sub('#', text)}".encode()).hexdigest()[:16]


def say(ledger, text: str, detail: str = "", kind: str = "job.said", job: str = "", now: datetime | None = None) -> str:
    """Keep what a job says, and return its mark's name. Said again, the same mark: its count and its last time move,
    and its text and detail are the latest."""
    if kind not in KINDS:
        raise ValueError(f"a job says one of {', '.join(KINDS)}")
    text = redact.text(" ".join(text.split()))[0][:TEXT_MOST]
    if not text:
        raise ValueError("a notice says something: give its one-line summary")
    detail = redact.text(detail.strip())[0][:DETAIL_MOST]
    name = f"{MARK}{key_of(job, text)}"
    was = _read(ledger.marks(name).get(name)) or {}
    at = now.isoformat()
    ledger.set_mark(name, json.dumps({"kind": kind, "job": job, "text": text, "detail": detail,
                                      "first": was.get("first") or at, "last": at,
                                      "count": int(was.get("count") or 0) + 1}, sort_keys=True))
    return name


def standing(ledger, now: datetime, within: timedelta = KEEP, ran: dict[str, datetime] | None = None) -> list[dict]:
    """What was said in the last `within` (all that is kept, unless given), oldest first: each mark with its `key`.
    With `ran` (each job's last finished run, by when it started: core.queue `runs`), what a job said stands no more once
    a run of that job started after it last said it and finished without saying it again (STK-4739: eight "Factory:
    stuck" lines stood a day after the cause was fixed at 02:13 on 3 December)."""
    out = []
    for name, raw in ledger.marks(MARK).items():
        got = _read(raw)
        if not got or got.get("kind") not in KINDS or not got.get("last"):
            continue
        last = datetime.fromisoformat(got["last"])
        if now - last < within and not (got.get("job") and (ran or {}).get(got["job"], last) > last):
            out.append({**got, "key": name.removeprefix(MARK)})
    return sorted(out, key=lambda d: (d["first"], d["key"]))


def found(ledger, kind: str, subjects: list[str], text: str = "", job: str = "", now: datetime | None = None) -> str:
    """Keep what a check found now of one kind of finding, the whole list in place of the job's last of that kind, and
    return its mark's name. Each subject is a name, such as a box's or a pull request's, with anything shaped like a
    secret taken out."""
    names = list(dict.fromkeys(n for n in (redact.text(" ".join(str(s).split()))[0][:TEXT_MOST] for s in subjects) if n))
    name = f"{FOUND}{job}:{kind}"
    ledger.set_mark(name, json.dumps({"kind": kind, "job": job, "text": redact.text(" ".join(text.split()))[0][:TEXT_MOST],
                                      "subjects": names, "at": now.isoformat()}, sort_keys=True))
    return name


def reported(ledger, now: datetime) -> dict[str, list[dict]]:
    """What the checks found that stands now, by kind of finding: each subject with the job that found it, its words
    and when, from each list younger than FOUND_FOR, in the order the lists were kept."""
    out: dict[str, list[dict]] = {}
    lists = [got for raw in ledger.marks(FOUND).values() if (got := _read(raw)) and got.get("at")
             and now - datetime.fromisoformat(got["at"]) < FOUND_FOR]
    for got in sorted(lists, key=lambda d: (d["at"], d.get("job") or "")):
        for subject in got.get("subjects") or ():
            out.setdefault(str(got.get("kind")), []).append(
                {"subject": subject, "job": got.get("job") or "", "text": got.get("text") or "", "at": got["at"]})
    return out


def sweep(ledger, now: datetime) -> None:
    """Drop what was last said, or found, longer than KEEP ago, and any mark that does not read."""
    for name, raw in ledger.marks(MARK).items():
        got = _read(raw)
        if not got or not got.get("last") or now - datetime.fromisoformat(got["last"]) >= KEEP:
            ledger.set_mark(name, None)
    for name, raw in ledger.marks(FOUND).items():
        got = _read(raw)
        if not got or not got.get("at") or now - datetime.fromisoformat(got["at"]) >= KEEP:
            ledger.set_mark(name, None)


def _read(raw: str | None) -> dict | None:
    try:
        got = json.loads(raw) if raw else None
    except ValueError:
        return None
    return got if isinstance(got, dict) else None
