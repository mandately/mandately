# SPDX-License-Identifier: BUSL-1.1
"""Likely twins: a request that is admitted while other open work reads like it gets one note naming that work
(STK-3040). A note, never a refusal: whether two issues are one piece of work is a person's call.

Mined from the control plane's `cp/sameness.py` (STK-2236), the rule its admission note reads. Two open
issues look like the same work when
  title    their titles are near-identical once keys, parentheses and numbers are dropped (difflib ratio at least
           TITLE_RATIO, over a title longer than 15 letters), or
  source   both cite the same issue (a key in the title, or in the description's first line) and share at least half
           the longer title's words (stop words and keys left out, a trailing plural s dropped)
and nothing tells them apart:
  signature  their metadata under the `signature` mark differs (the same class of fix in two places); a request
             core.repeats filed before it set the mark (STK-4972) takes its kind and cause from its `repeat:*` row
  follow-ups their "Follow-ups:" or "Host session follow-ups:" prefixes differ (a piece of work and its follow-ups)
  lineage    one is the other's ancestor: a request's own item is its part, not a copy of it (siblings are compared)
  subject    the titles lead with different keys: "WX-40 ship: the api" and "WX-41 ship: the api" are two steps
  numbers    the titles' numbers differ (outside parentheses and keys): build 28 and build 29
A key is the board's (`checks.ISSUE`), where the control plane read its own issue refs.

Compared are the open issues on the ledger, less those intake routes as an ask or a step (core.intake) and those
lifecycle.yml `asks` marks. The keys an issue's first line cites are kept on its row as the watch reads it (`cites`,
`heard`), as the row keeps no description.

Admission is the moment a request may start taking a team-wide slot (core.dispatch): with a selection.yml, when its rows
admit it (`selection.admit.admit`); without one, Mandately admits nothing by rows, so it is the moment dispatch gives
the request's first item to an agent, from which the request holds a slot (core.dispatch `holds_slot`). Either way the
check runs once per request (`data.twins` keeps what it found, no key included) and records one `admission.twin`
transition when it names any. Dispatch then posts that note on the request, mentioning nobody, once; a note the board
did not take is posted on a later pass, and with writes off nothing is posted.
"""
from __future__ import annotations

import difflib
import re
from datetime import datetime

from mandately.core import selection
from mandately.core.checks import ISSUE
from mandately.core.events import Actor, Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicySet

BOT = Actor("mandately", "Mandately", "bot")
KEY = "twins"                   # a request's check: {keys, at, posted}
RULE = "admission.twin"
FOLLOW_UPS = re.compile(r"^\s*(?:host session\s+)?follow-ups:", re.I)
SUBJECT = re.compile(rf"^\s*({ISSUE.pattern})")
PARENS = re.compile(r"\(.*?\)")
NUMBER = re.compile(r"\d+(?:\.\d+)*")
TITLE_RATIO = 0.85
SOURCE_SHARE = 0.5              # of the longer title's words
STOP = frozenset("a an and as at be by for from in is it its no not of on or the to with".split())


def norm_title(t: str | None) -> str:
    t = ISSUE.sub(" ", t or "").lower()
    t = re.sub(r"\(.*?\)|\d+", " ", t)
    return " ".join(re.sub(r"[^a-z ]", " ", t).split())


def numbers(t: str | None) -> list[str]:
    """The title's numbers outside parentheses and keys ("submit 1.3.1 build 28" -> ["1.3.1", "28"])."""
    return sorted(NUMBER.findall(PARENS.sub(" ", ISSUE.sub(" ", t or ""))))


def words(t: str | None) -> set[str]:
    """The title's content words outside parentheses and keys, a trailing plural s dropped."""
    out = set()
    for w in re.sub(r"[^a-z ]", " ", PARENS.sub(" ", ISSUE.sub(" ", t or "")).lower()).split():
        if w not in STOP and len(w) > 1:
            out.add(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def _key(row: Row) -> str:
    return row.id.removeprefix("board:")


def refs(row: Row) -> set[str]:
    """The issues it cites as its source: keys in its title and its description's first line, never its own."""
    return (set(ISSUE.findall(str(row.data.get("title") or ""))) | set(row.data.get("cites") or [])) - {_key(row)}


def follow_ups(t: str | None) -> str:
    m = FOLLOW_UPS.match(t or "")
    return " ".join(m.group(0).lower().rstrip(":").split()) if m else ""


def ancestors(row: Row, ledger: Ledger) -> list[str]:
    """The keys up its parent chain, as far as the ledger holds them."""
    out, x = [], row
    while x is not None and x.data.get("parent") and str(x.data["parent"]).upper() not in out:
        out.append(str(x.data["parent"]).upper())
        x = ledger.get(f"board:{x.data['parent']}")
    return out


def signature(row: Row, ledger: Ledger, policy: PolicySet) -> str | None:
    """Its metadata under the pack's `signature` mark (playbooks.yml `marks`); for a request core.repeats filed without
    one, the signature it would carry now, from the `repeat:*` row that filed it."""
    from mandately.core import repeats          # here: core.repeats reads core.health, whose imports reach this one
    return (row.data.get("metadata") or {}).get(selection.marks_of(policy)["signature"]) or next(
        (repeats.signature(r.data["kind"], r.data.get("cause") or "") for r in ledger.rows(kind=repeats.KIND)
         if r.data.get("issue") == _key(row)), None)


def told_apart(a: Row, b: Row, ledger: Ledger, policy: PolicySet) -> str | None:
    """Why a and b are different work although they read alike, or None."""
    sa, sb = (signature(x, ledger, policy) for x in (a, b))
    if sa and sb and sa != sb:
        return "signature"
    ta, tb = str(a.data.get("title") or ""), str(b.data.get("title") or "")
    if follow_ups(ta) != follow_ups(tb):
        return "follow-ups"
    if _key(a).upper() in ancestors(b, ledger) or _key(b).upper() in ancestors(a, ledger):
        return "lineage"
    ja, jb = SUBJECT.match(ta), SUBJECT.match(tb)
    if ja and jb and ja.group(1) != jb.group(1):
        return "subject"
    na, nb = numbers(ta), numbers(tb)
    if na and nb and na != nb:
        return "numbers"
    return None


def alike(a: Row, b: Row) -> str | None:
    """'title' or 'source' when a and b read as the same work (before what tells them apart), else None."""
    ta, tb = norm_title(a.data.get("title")), norm_title(b.data.get("title"))
    if len(ta) > 15 and difflib.SequenceMatcher(None, ta, tb).ratio() >= TITLE_RATIO:
        return "title"
    wa, wb = words(a.data.get("title")), words(b.data.get("title"))
    if refs(a) & refs(b) and wa and wb and len(wa & wb) / max(len(wa), len(wb)) >= SOURCE_SHARE:
        return "source"
    return None


def comparable(row: Row, policy: PolicySet) -> bool:
    """An open issue that is work: not an ask or a step, as intake routes it or lifecycle.yml `asks` marks it."""
    return row.id.startswith("board:") and row.closed is None and \
        (row.data.get("route") or {}).get("kind") not in ("ask", "step") and not policy.is_ask(row.data)


def twins(req: Row, policy: PolicySet, ledger: Ledger) -> list[Row]:
    """The open issues that look like the same work as `req`, oldest first."""
    if not comparable(req, policy):
        return []
    return sorted((o for o in ledger.rows(kind="request") if o.id != req.id and comparable(o, policy)
                   and alike(req, o) is not None and told_apart(req, o, ledger, policy) is None),
                  key=lambda r: (r.opened, r.id))


def heard(event: Event, t: Transition | None, ledger: Ledger) -> None:
    """After the watch recorded a board event: keep the keys its issue's first line cites on its row (`cites`)."""
    if t is None or event.source != "board" or "first_line" not in event.data or "/runs/" in event.ref:
        return
    row = ledger.get(f"board:{event.ref}")
    if row is None:
        return
    cites = sorted(set(ISSUE.findall(str(event.data.get("first_line") or ""))) - {event.ref})
    if cites != (row.data.get("cites") or []):
        if cites:
            row.data["cites"] = cites
        else:
            row.data.pop("cites", None)
        ledger.put(row)


def admitted(req: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """At its admission: look once for the open work `req` reads like, and record what it found."""
    if KEY in req.data:
        return
    found = twins(req, policy, ledger)
    req.data[KEY] = {"keys": [_key(r) for r in found], "at": now.isoformat(), "posted": None}
    ledger.put(req)
    if found:
        ledger.record(Transition(req.id, now, req.state, BOT.id, BOT.type, from_state=req.state,
                                 event=f"{req.id}#{KEY}", verdict="record", rule=RULE, reason=note(req, found)))


def note(req: Row, found: list[Row]) -> str:
    """The note: which open work `req` reads like, and that it is a person's call."""
    named = "; ".join(f"{_key(r)}, {r.data.get('title') or 'no title'}" for r in found)
    what = "an open issue" if len(found) == 1 else f"{len(found)} open issues"
    return (f"{_key(req)} was admitted. It reads like {what}: {named}. If it is the same work, close one of them. "
            "Mandately changes nothing either way.")


def post(board, ledger: Ledger) -> list[str]:
    """Post each recorded note not posted yet (`post_notes`). A request that closed first gets none."""
    def pending(req: Row):
        got = req.data.get(KEY) or {}
        if got.get("keys") and not got.get("posted"):
            yield got, note(req, [r for k in got["keys"] if (r := ledger.get(f"board:{k}")) is not None])
    return post_notes(board, ledger, pending, "the note on a likely twin")


def post_notes(board, ledger: Ledger, pending, what: str) -> list[str]:
    """Post the notes on each open request that `pending(request)` gives, each as (the mapping its `posted` is kept in,
    its text), mentioning nobody: "<request>: <what>: <why>" for each the board did not take, tried again on the next
    pass. A board that cannot write waits."""
    failed = []
    for req in ledger.rows(kind="request", open_only=True):
        for kept, text in pending(req) if req.closed is None else ():
            try:
                kept["posted"] = board.comment(_key(req), text) or True
            except NotImplementedError:
                return failed                   # this board cannot write: it waits
            except Exception as err:  # noqa: BLE001 - a note the board refused is posted on a later pass
                failed.append(f"{_key(req)}: {what}: {err}")
                continue
            ledger.put(req)
    return failed
