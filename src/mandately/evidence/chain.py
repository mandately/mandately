# SPDX-License-Identifier: BUSL-1.1
"""The hash chain: every transition on the ledger is linked to the one before it, in the order it was recorded, so
an entry changed, removed or slipped in afterwards breaks the chain from that point on.

What it does not do, said plainly: it covers transitions, not rows (a row's fields, such as who made a change or when
it was filed, can be edited without breaking it), and anyone who can write the file can recompute every link, since
no key is involved. So on its own it detects accidental damage and careless edits, not a determined rewrite. The
signed export (`evidence.export`) is what makes the ledger an audit record: a copy signed with the team's key, holding
the rows and the chain, that an auditor checks against the team's published key; an anchor outside the machine is
still to build.

One chain over the whole ledger: each transition's hash is SHA-256 over the previous transition's hash and the
transition's canonical form (every field but the hash, as sorted JSON with times in UTC ISO 8601). The first links to
GENESIS. Redaction runs before a transition is recorded, so the chain never commits to a secret.

A transition's `data` (the values it carries, since schema 4) is in its canonical form when it holds anything, and left
out when empty, so every link made before `data` existed still holds. A transition recorded before schema 4 carries its
values only in its event id; the step to schema 4 (`core.migrations`) fills its `data` from that id once and marks it
`FILLED`. Filled data is left out of the canonical form too, since the event id it was read from is in it: `verify`,
given the fill (`refill`), reads every entry whose data the hash leaves out again from its id, and names one whose data
differs, was removed, or was never written.

Retention (`core.retention`) removes a closed row's transitions without breaking the chain: each one leaves an `Erased`
entry, its seq and its hash and nothing else, which `verify` steps over, and the removal is itself a transition, an
erasure record (`to_state` ERASED, its `data` naming the seqs it removed, `ERASED_SEQS`). An erased entry no later erasure record names
is a removal nobody recorded, and `verify` says so.

This module imports nothing from the core, so the ledger can use it to link each entry as it writes it.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
from datetime import datetime, timezone
from typing import Callable, Iterable

GENESIS = "0" * 64
ERASED = "erased"           # an erasure record's to_state
ERASE_PREFIX = "erase:"     # an erasure record's event id: "erase:" and the seqs it removed, "erase:3,5,9" (its dedupe)
ERASED_SEQS = "erased"      # an erasure record's data key: the seqs it removed
FILLED = "filled"           # the data key the step to schema 4 marks filled data with (module doc): the schema, 4


@dataclasses.dataclass(frozen=True)
class Erased:
    """What retention leaves of a transition it removed: its link in the chain, and nothing it said."""
    hash: str


def erasure_event(seqs: Iterable[int]) -> str:
    """The event of the erasure record that removed `seqs`."""
    return ERASE_PREFIX + ",".join(str(s) for s in sorted(seqs))


def is_erasure(t) -> bool:
    """Is `t` an erasure record? It says what retention removed, not what a rule said or what happened to any work, so
    the readers of verdicts and of work's states (`core.metrics`, `core.engine`) skip it."""
    return not isinstance(t, Erased) and getattr(t, "to_state", None) == ERASED


def erasure_data(seqs: Iterable[int]) -> dict:
    """The data of the erasure record that removed `seqs`."""
    return {ERASED_SEQS: sorted(seqs)}


def erased_seqs(t) -> list[int]:
    """The seqs an erasure record removed; empty for any other transition."""
    if isinstance(t, Erased) or getattr(t, "to_state", None) != ERASED:
        return []
    seqs = (getattr(t, "data", None) or {}).get(ERASED_SEQS)
    return [int(s) for s in seqs] if isinstance(seqs, list) and all(isinstance(s, int) for s in seqs) else []


def hashed(data: dict | None) -> bool:
    """Is `data` in a transition's canonical form? Yes when it holds anything the transition was recorded with; no when
    it is empty or was filled from the event id by the step to schema 4 (module doc)."""
    return bool(data) and FILLED not in data


def canonical(t) -> bytes:
    """The bytes a transition's hash covers: every field of the dataclass `t` except `hash`, and `data` only when
    `hashed` (module doc)."""
    out = {}
    for f in dataclasses.fields(t):
        if f.name == "hash":
            continue
        v = getattr(t, f.name)
        if f.name == "data" and not hashed(v):
            continue
        out[f.name] = v.astimezone(timezone.utc).isoformat() if isinstance(v, datetime) else v
    return json.dumps(out, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def link(prev: str, t) -> str:
    """The hash of transition `t` recorded after the one whose hash is `prev`."""
    return hashlib.sha256(prev.encode() + b"\n" + canonical(t)).hexdigest()


def verify(entries: Iterable[tuple[int, object]], refill: Callable[[object], dict] | None = None,
           prev: str = GENESIS) -> list[str]:
    """Problems with a chain given as (seq, transition or Erased) in seq order, e.g. `ledger.chain()`; empty when it
    holds. Names the first broken entry: everything after it cannot be trusted until it is explained. With `refill`
    (core.migrations `fill`), every entry whose data the hash leaves out (empty, or filled from its event id) must be
    what its event id gives: so filled data cannot be changed or removed, and an entry an old Mandately recorded with no
    data after the ledger moved to schema 4 is named. `prev` is the hash the first entry links to: GENESIS for the whole
    chain, the stored hash of the entry before for its tail (`first_break`)."""
    found = first_break(entries, refill, prev)
    return [found[1]] if found else []


def first_break(entries: Iterable[tuple[int, object]], refill: Callable[[object], dict] | None = None,
                prev: str = GENESIS) -> tuple[int, str] | None:
    """The first broken entry of `entries` as (its seq, why), or None when they hold: `verify`'s reading, over the whole
    chain or over a tail of it linked to `prev` (core.passes checks the entries a pass recorded so, from the last link
    the pass before held). A tail is checked as the whole chain is: retention appends its erasure record after what it
    removed, so an entry erased within a tail has its record later in the same tail."""
    entries = list(entries)
    named: dict[int, int] = {}                  # an erased seq -> the seq of the record that removed it
    for seq, t in entries:
        for s in erased_seqs(t):
            named[s] = max(named.get(s, -1), seq)
    for seq, t in entries:
        stored = getattr(t, "hash", "") or ""
        if not stored:
            return seq, f"seq {seq} has no hash: it was recorded outside the chain"
        if isinstance(t, Erased):
            if named.get(seq, -1) <= seq:
                return seq, f"seq {seq} was removed, and no later entry records its removal"
        elif stored != link(prev, t):
            return seq, f"the chain breaks at seq {seq}: the entry, or the one before it, changed after it was recorded"
        elif refill is not None and not hashed(data := getattr(t, "data", None) or {}) and refill(t) != data:
            return seq, (f"seq {seq}'s data, filled from its event id at schema 4, changed after it was filled" if data
                         else f"seq {seq} holds no data, and its event id says it holds some: a Mandately before "
                              "schema 4 recorded it, or its data was removed")
        prev = stored
    return None
