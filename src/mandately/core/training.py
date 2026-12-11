# SPDX-License-Identifier: BUSL-1.1
"""A person's training on a topic, kept on the ledger (STK-5394, from cli/evidence.py): `train` records it as a
`literacy` row and decides which record counts per person and topic, the latest, closing each one before it
(`literacy.replaced`), as core.metrics `literacy` reads them. `mand training` and Record's Add a record both record
through it.
"""
from __future__ import annotations

from datetime import datetime

from mandately.core.ledger import Row, Transition
from mandately.core.lines import _day
from mandately.core.metrics import _date


def train(policy, ledger, person: str, topic: str, evidence: str, at: datetime, until: datetime | None,
          actor: str = "mandately", actor_type: str = "bot") -> list[str]:
    """Record `person`'s training on `topic` done on `at`, valid until `until` (None: it stays current), as `actor`:
    a `literacy` row, and each record of the same person and topic before the latest closed on the day the latest was
    done (`literacy.replaced`). `mand training` (cli/evidence.py) records it as Mandately; Record's Add a record as the
    person who adds it (cli/record.py `api_training`), the same rows. Returns what it did, in the command's words."""
    data = {"person": person, "topic": topic, "date": at.isoformat(), "evidence": evidence,
            "valid_until": until.date().isoformat() if until else None}
    rid = f"literacy:{person}:{topic}:{at.date().isoformat()}"
    ledger.put(Row(id=rid, kind="literacy", state="recorded", opened=at, updated=at, data=data))
    ledger.record(Transition(rid, at, "recorded", actor, actor_type, event=rid, rule="literacy.recorded",
                             reason=f"{person}'s training on {topic}, evidence {evidence}"))
    # Per person and topic the latest record counts (core.metrics.literacy); each one before it closes on the day the
    # latest was done, so retention removes it once its period has passed.
    same = [r for r in ledger.rows(kind="literacy")
            if policy.person(str((r.data or {}).get("person") or "")) == person
            and str((r.data or {}).get("topic") or "") == topic and _date((r.data or {}).get("date")) is not None]
    latest = max(same, key=lambda r: _date(r.data["date"]))
    replaced = []
    for r in same:
        if r.id != latest.id and r.closed is None:
            when = _date(latest.data["date"])
            frm, r.state, r.closed, r.updated, r.outcome = r.state, "replaced", when, when, "replaced"
            ledger.put(r)
            ledger.record(Transition(r.id, when, "replaced", actor, actor_type, from_state=frm,
                                     event=f"{latest.id}#replaces", rule="literacy.replaced",
                                     reason=f"replaced by the record of {_day(when)}"))
            replaced.append(_date(r.data["date"]))
    valid = f"valid until {_day(until)}" if until else "with no end date"
    said = [f"Recorded {person}'s training on {topic}, done {_day(at)}, {valid}."]
    if latest.id != rid:
        said.append(f"A later record, of {_day(_date(latest.data['date']))}, counts for {person} on {topic}.")
    said += [f"It replaces the record of {_day(d)}." for d in sorted(replaced)]
    return said
