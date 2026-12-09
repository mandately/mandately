# SPDX-License-Identifier: BUSL-1.1
"""Adoption: a running team turns Mandately's writes on over a ledger with history (STK-3285, the class STK-3213).

A ledger that a watch filled with its writes off (the watch week, a baseline, or a shadow of another system) holds
inherited state: releases weeks old with many runs, states entered hundreds of hours ago, waits nobody chased. Judged
whole the moment writes go on, it gives a burst of actions that are right by the rules and wrong for the team (STK-3213,
2026-11-11 17:44Z: 19 asks, 10 of them time limits at up to 425 hours, 6 appetite holds counting runs since 14 October).
So turning writes on goes in three steps:

1. The preview (core.watch `preview`, `mand adopt --preview`): the watch's own pass (`run_once`) on the ledger as it is,
   with every board and git write kept, not sent (`Kept`), and every record kept in memory, never on the ledger
   (`Draft`). It lists each action that pass would take, by rule: the asks it opens, the holds it places and lifts, the
   closes, the runs it ends, the items it gives, the merges and the deploys, and each write as the board or the forge
   would get it. It shows the pass twice: as it would run now, and as it would run once the team adopted. It replaces
   the shadow reads that counted only the checks' asks (core.checks `would_ask`) and zoom's (core.zoom `would_ask`),
   which a ledger filled with writes off holds for the checks alone (B26).
2. The owner's word: `adopt` on the control issue, from a person who holds `release` (core.control). With
   connections.yml's `board.adopt: true`, until it stands, a watch whose writes are on keeps them off (`waits`): the pass
   records every event and posts nothing, as in the watch week. Writes then go on as connections.yml says, the one
   ceiling; nothing here turns one on. Without `adopt: true` (the default: a new team's ledger holds no history, and a
   team running already has nothing to adopt), writes go on as the file says, and an `adopt` said still records step 3.
3. The adoption record, once (`record`): the ledger's mark `MARK` with its time, and one `adoption.recorded` transition
   on the control issue's row. From it, counts and time limits start at the adoption, not at what the ledger inherited:
   an appetite counts runs from the latest of its `release` or `appetite <n>` and the adoption (core.appetite), and a
   wait entered before the adoption counts from it (core.timeouts `wait`), so the first writing pass acts only on what
   is true now. A run past its time limit ends as always (core.timeouts `end`): adoption does not restart it. A hold the
   rules placed that their counts no longer support lifts with a note, on every pass, adopted or not (core.appetite);
   a person's `hold` never lifts. A second `adopt`, or a second pass, records nothing again.

The precedent this extends: the watch seeds its ledger with each deploy stream's last success, so the first `ship`
carries no history (core.watch `_last_deploys`, STK-3042 B41). The control plane's rule for the count is the spec
(the control plane's tools/release_guard.py:227 `counted_runs` counts from `released_at`, and :795
`ledger_release_at` reads the release its own ledger recorded, STK-1273): it never judged history it had not recorded
itself. It had no preview and no adoption: those are new here.

The changes a ledger inherited are carried once (`carry`, STK-3231), in the pass's first step after the adoption
record, whether or not anyone said `adopt`: it writes nothing anywhere but the ledger and starts no count. A change's
row named its issue in `refs` alone until 2026-11-06 (mandately aaae481b), so on the operating team's ledger 2,387 merged
changes recorded no merge on any work (STK-3409's note on STK-3216). Each such row whose title or branch names the
issue in its `refs` gets it as `issue` and `issue_from`, the reading core.engine `_issue` makes of a change today, and
`carried` with the pass's time; a key only its description named stays in `refs`. The control plane read a person's
pull request's issue from its branch or its title, and from its description only on an `Issue:` line
(gate/gatekeeper.py:192-207 `person_issue`), and recorded each merge on its issue's row (:3050 `record_merges`), so
the merge then moves its work to `merged` and says what holds it (core.closing `settle`). A carried merge closes
nothing (core.closing `_Index.closes`). The control plane had no answer here: it inherited no merges, and its
`record_merges` recorded each merge as it saw it. This rule is new for two reasons: the old system already judged
these merges when they happened and left the work open (STK-2845, its change #1309 merged on 2026-11-05, waits for the
app's store release), and closing issues on the live board is outside the carry's brief (STK-3231). It is engine
code, not a rule row, because it reads only the carry's own `CARRIED` mark. The ledger's mark `CARRY` says the carry
ran, so it runs once.
"""
from __future__ import annotations

import heapq
import operator
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterator

from mandately.adapters.base import (BOARD_WRITES, CAPABILITIES, CORE, DECLARED, DECLARED_READS,
                                     FORGE_CAPABILITIES, FORGE_CORE, FORGE_DECLARED, FORGE_DECLARED_READS,
                                     GIT_WRITES, methods)
from mandately.core.ledger import Ledger, Row, SQLiteLedger, Transition

MARK = "adoption:at"            # the ledger's mark: when the team adopted, ISO; none before
RULE = "adoption.recorded"      # the adoption's transition on the control issue's row
SUFFIX = "#adoption"            # its event id: the `adopt` word's, and this
WAITS = ("Writes wait for a person who holds `release` to say `adopt` on the control issue, as connections.yml's "
         "`board.adopt` asks. Run mand adopt --preview to see what the first writing pass would do.")


def at(ledger: Ledger) -> datetime | None:
    """When the team adopted, from the ledger's mark; None before."""
    raw = ledger.marks(MARK).get(MARK)
    return datetime.fromisoformat(raw) if raw else None


def since(t: datetime, adopted: datetime | None) -> datetime:
    """When a count or a wait that began at `t` starts counting: at the adoption when it came later."""
    return adopted if adopted is not None and adopted > t else t


def record(word: Transition | None, ledger: Ledger, now: datetime) -> Transition | None:
    """Record the adoption once, on the owner's `word` (the first `adopt` that stood, core.control `Levers.adopted`):
    the mark, and one transition on the word's row. None without a word, or when the ledger holds an adoption already."""
    if word is None or at(ledger) is not None:
        return None
    row = ledger.get(word.row_id)
    t = Transition(word.row_id, now, row.state if row else "", "mandately", "bot", from_state=row.state if row else None,
                   event=f"{word.event}{SUFFIX}", verdict="record", rule=RULE,
                   reason=f"Adopted on {word.actor}'s `adopt`: counts and time limits start here, and the writes "
                          "connections.yml turns on go on.")
    ledger.set_mark(MARK, now.isoformat())
    return t if row is not None and ledger.record(t) else None


CARRY = "adoption:carried"      # the ledger's mark: when the changes it inherited were carried (`carry`), ISO
CARRIED = "carried"             # on a change's row: when its issue was carried onto it, ISO
NAMES = ("title", "branch")     # where a carried change's issue is read, in core.engine `_issue`'s order


def carry(ledger: Ledger, now: datetime) -> list[str]:
    """Carry each inherited change's issue onto its row, once a ledger (module docstring): a `land` row with no
    `issue`, whose one board ref its title or branch names. Returns the rows carried; none once `CARRY` is marked."""
    if ledger.marks(CARRY).get(CARRY):
        return []
    out = []
    for row in ledger.rows(kind="land"):
        keys = [r.split(":", 1)[1] for r in row.refs if r.startswith("board:")]
        if row.data.get("issue") or len(keys) != 1:
            continue
        named = re.compile(rf"(?<![A-Za-z0-9]){re.escape(keys[0])}(?!\d)", re.I)
        where = next((k for k in NAMES if named.search(str(row.data.get(k) or ""))), None)
        if where is None:
            continue
        row.data.update(issue=keys[0], issue_from=where, **{CARRIED: now.isoformat()})
        ledger.put(row)
        out.append(row.id)
    ledger.set_mark(CARRY, now.isoformat())
    return out


def carried(row: Row) -> bool:
    """Is the change on `row` one the ledger inherited, its issue carried onto it (`carry`)?"""
    return bool(row.data.get(CARRIED))


def waits(ledger: Ledger, writing: bool, adopt: bool) -> bool:
    """Do this pass's writes wait for the owner's `adopt` (module docstring)? `writing`: they would be on; `adopt`:
    connections.yml's `board.adopt`."""
    return adopt and writing and at(ledger) is None


# --- the preview -----------------------------------------------------------------------------------------------------
class Draft:
    """The ledger as a pass would leave it, written nowhere: every read sees `base` and what was written here since,
    every write stays here, in memory. `written` and `recorded` are what the pass wrote."""

    def __init__(self, base: Ledger) -> None:
        self.base, self.over = base, SQLiteLedger()
        self.ids: set[str] = set()
        self.dropped: set[str] = set()

    @property
    def written(self) -> list[Row]:
        return list(self.over.rows())

    @property
    def recorded(self) -> list[Transition]:
        return list(self.over.transitions())

    def put(self, row: Row) -> None:
        self.ids.add(row.id)
        self.over.put(row)

    def get(self, row_id: str) -> Row | None:
        return self.over.get(row_id) if row_id in self.ids else self.base.get(row_id)

    def rows(self, kind: str | None = None, since: datetime | None = None, open_only: bool = False) -> Iterator[Row]:
        kept = (r for r in self.base.rows(kind, since, open_only) if r.id not in self.ids)
        return heapq.merge(kept, self.over.rows(kind, since, open_only), key=lambda r: r.opened)

    def record(self, t: Transition) -> bool:
        if any(x.event == t.event and x.to_state == t.to_state for x in self.base.transitions(t.row_id)):
            return False
        return self.over.record(t)

    def transitions(self, row_id: str | None = None, since: datetime | None = None) -> Iterator[Transition]:
        return heapq.merge(self.base.transitions(row_id, since), self.over.transitions(row_id, since),
                           key=lambda t: t.at)

    def chain(self):
        yield from self.base.chain()

    def erase(self, row_id: str, record: Transition):
        raise NotImplementedError("a preview erases nothing")

    def cursor(self, name: str) -> datetime | None:
        return self.over.cursor(name) or self.base.cursor(name)

    def set_cursor(self, name: str, at: datetime) -> None:
        self.over.set_cursor(name, at)

    def marks(self, prefix: str) -> dict[str, str]:
        out = {k: v for k, v in self.base.marks(prefix).items() if k not in self.dropped}
        out.update(self.over.marks(prefix))
        return out

    def set_mark(self, name: str, value: str | None) -> None:
        self.over.set_mark(name, value)
        if value is None:
            self.dropped.add(name)
        else:
            self.dropped.discard(name)


# The writes `Kept` keeps are each contract's own (adapters/base.py: a board's `BOARD_WRITES`, a forge's `GIT_WRITES`),
# and `_answer` is what it gives in their place: the answer the pass reads as "it worked".


@dataclass(frozen=True)
class Write:
    connection: str             # board or git
    write: str                  # the method, as adapters/base.py names it
    ref: str                    # the issue, change or repository it is on
    what: str                   # the first line of its text, when it has one


class Kept:
    """A connection whose reads go to `real` and whose writes are kept in `kept`, never sent. Its writes are on.

    `Kept(real, "board")` is a `KeptBoard` and `Kept(real, "git")` a `KeptForge`: each passes on by name the members of
    its contract (adapters/base.py: `name`, the declared members, and every method of the core, the declared reads and
    each capability) and keeps each write the contract names, so it declares the real connection's capabilities and
    offers nothing the contract does not name. A declared member set on it (the watch's `signature` and `change_link`)
    stays on it: the preview changes nothing on the real connection."""

    WRITES: tuple[str, ...] = ()

    def __new__(cls, real: Any, connection: str) -> "Kept":
        if cls is Kept:
            cls = KeptBoard if connection == "board" else KeptForge
        return super().__new__(cls)

    def __init__(self, real: Any, connection: str) -> None:
        self._real, self._connection, self._set = real, connection, {}
        self.writes = True
        self.kept: list[Write] = []

    def _keep(self, name: str, args: tuple, kwargs: dict) -> Any:
        text = next((a for a in args[1:] if isinstance(a, str) and a.strip()), "") or str(kwargs.get("text") or "")
        self.kept.append(Write(self._connection, name, str(args[0] if args else ""),
                               text.strip().splitlines()[0][:200] if text.strip() else ""))
        return _answer(name, args, kwargs, len(self.kept))


class KeptBoard(Kept):
    """A board's preview: the board contract (adapters/base.py `Board`), each of `BOARD_WRITES` kept."""
    WRITES = BOARD_WRITES


class KeptForge(Kept):
    """A forge's preview: the forge contract (adapters/base.py `Forge`), each of `GIT_WRITES` kept."""
    WRITES = GIT_WRITES


def _member(name: str) -> property:
    """A declared member: the real connection's, unless set on the preview's."""
    def get(self):
        return self._set[name] if name in self._set else operator.attrgetter(f"_real.{name}")(self)

    def put(self, value) -> None:
        self._set[name] = value
    return property(get, put)


def _read(name: str) -> property:
    """A read, the real connection's own method."""
    return property(operator.attrgetter(f"_real.{name}"))


def _kept(name: str):
    def write(self, *args, **kwargs):
        return self._keep(name, args, kwargs)
    write.__name__ = name
    return write


for _kind, _declared, _calls in (
        (KeptBoard, ("name", *DECLARED), (*CORE, *DECLARED_READS, *(m for c in CAPABILITIES for m in methods(c)))),
        (KeptForge, ("name", *FORGE_DECLARED),
         (*FORGE_CORE, *FORGE_DECLARED_READS, *(m for c in FORGE_CAPABILITIES for m in methods(c))))):
    for _name in _declared:
        setattr(_kind, _name, _member(_name))
    for _name in _calls:
        setattr(_kind, _name, _kept(_name) if _name in _kind.WRITES else _read(_name))


def _answer(name: str, args: tuple, kwargs: dict, n: int) -> Any:
    if name in ("comment", "comment_files", "wake", "reply"):
        return f"preview-{n}"
    if name in ("file_issue", "file_step", "create_agent", "add_mcp_server"):
        return f"PREVIEW-{n}"
    if name in ("close_issue", "unassign", "unsubscribe", "reopen"):
        return True
    if name == "merge":
        return f"preview-{n}"
    if name == "update_branch":
        return {"state": "updated"}
    if name == "deploy":
        return {"sha": args[1] if len(args) > 1 else "", "workflow": kwargs.get("workflow") or "", "branch": ""}
    if name == "run_workflow":
        return {"workflow": args[1] if len(args) > 1 else "", "branch": ""}
    if name in ("propose", "propose_files", "land"):
        return {"ref": "", "url": "", "branch": "", "number": 0, "state": "opened"}
    return None


# Each kind of action the preview names, by the rule of the transition or the write that is it.
HOLD_EVENT = "appetite.hold:"


@dataclass
class Pass:
    """What one pass would do: `asks` by rule ({rule: [issue keys]}), the ledger's own actions by rule (`acts`, every
    transition Mandately records that is no ask's bookkeeping), and the writes it would send (`writes`)."""
    asks: dict[str, list[str]] = field(default_factory=dict)
    acts: dict[str, list[str]] = field(default_factory=dict)
    writes: list[Write] = field(default_factory=list)

    def count(self, *writes: str) -> int:
        return sum(1 for w in self.writes if w.write in writes)

    def data(self) -> dict:
        """The JSON `mand adopt --preview --json` prints, which the stack's page reads."""
        by_write: dict[str, dict[str, Any]] = {}
        for w in self.writes:
            k = f"{w.connection}.{w.write}"
            by_write.setdefault(k, {"count": 0, "refs": []})
            by_write[k]["count"] += 1
            by_write[k]["refs"].append(w.ref)
        return {
            "asks": {"total": sum(map(len, self.asks.values())),
                     "by_rule": {r: {"count": len(k), "issues": k} for r, k in sorted(self.asks.items())}},
            "acts": {r: {"count": len(k), "rows": k} for r, k in sorted(self.acts.items())},
            "holds": len(self.acts.get("command.hold", [])),
            "lifts": len(self.acts.get("command.lift", [])),
            "closes": len(self.acts.get("timeout.close", [])) + self.count("close_issue", "close_step"),
            "runs_ended": len(self.acts.get("timeout.end", [])),
            "dispatches": self.count("assign"),
            "merges": self.count("merge"),
            "ships": self.count("deploy"),
            "writes": by_write,
        }


def _rule(rule: str) -> str:
    return rule.split("@", 1)[0]


def _key(row_id: str) -> str:
    return row_id.split(":", 1)[1].split("/asks/", 1)[0] if ":" in row_id else row_id


def read(draft: Draft, kept: list[Kept]) -> Pass:
    """What the pass on `draft` did: the asks it opened, Mandately's own transitions by rule, the writes it kept."""
    from mandately.core import timeouts             # it reads this module
    out = Pass()
    for row in draft.written:
        if row.kind == "ask" and draft.base.get(row.id) is None:
            out.asks.setdefault(_rule(str(row.data.get("rule") or "")), []).append(_key(row.id))
    for t in draft.recorded:
        if t.actor_type != "bot" or t.rule.startswith("ask.") or t.rule == RULE:
            continue
        rule = _rule(t.rule)
        if timeouts.CLOSE in t.data:                # a wait's close (core.timeouts `close`): a run's ends it
            row = draft.get(t.row_id)
            rule = "timeout.end" if row is not None and row.kind == "run" else "timeout.close"
        out.acts.setdefault(rule, []).append(_key(t.row_id))
    out.writes = [w for k in kept for w in k.kept]
    return out

