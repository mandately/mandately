# SPDX-License-Identifier: BUSL-1.1
"""The one write gate (STK-3622): whether a pass makes a board write, decided by one function from rule rows.

Every board write of the watch's pass is asked of `Gate.verdict` first, with its step: one of connections.yml's five
(core.policy `WRITES`: `asks`, `intake`, `dispatch`, `timeouts`, `shipping`) or `other`, the board's writes beyond them
(incident issues, spend and key asks, the shift's posts, the close on landing, release by delegation, the Reviewer's,
the Integrator's and the Minter's runs, the team chat's notices, each person's Inbox), which come on only with all five.
The verdict is a table of `when / then / why` rows, lifecycle.yml `writes`, read by core.selection `decide` (first match
wins; the default pack's rows when a team's file has none) over the facts the engine supplies (FACTS), each the port of
a line of the predicates it replaced:
- `declared`: the board's connection has `writes: true` (adapters.base `refusal`) and offers the capability the write
  needs (adapters.base `offers`): watch.py's `_may_write` and `_may_wake` before STK-3622;
- `watching`: the control issue's `watch` stands, on any pass but adoption's preview (core.control; watch.py:499 at
  4a3c6a51);
- `adopting`: the board's writes wait for the owner's `adopt` (connections.yml `board.adopt`, core.adoption `waits`);
- `stopped`: the write starts work a `hold` or a `stop` on the control issue holds, and one stands (`held_by` names
  `stop`: dispatch.py:479 at 4a3c6a51);
- `paused`: the write starts a run again, which a `pause` holds too, and one stands (`held_by` names `pause`: the run
  starts core.starts retries, watch.py's `levers.mode == "run"` before STK-3622);
- `step_on`: connections.yml turns the write's step on (`board.writes`, core.policy `Writes`); `other` has no key;
- `every`: all five steps are on, as `true` gives (watch.py:641 at 4a3c6a51, docs/integrations/multica.md "All 5 on").
The verdicts are `write` and `skip`. A skip asks nothing of the board: the step's part of the pass does nothing, as the
old predicates' did. A write the gate never saw (a command, a direct call on a board with writes off) still meets the
one refusal, the board contract's WritesOff (adapters.base `refuse`).

Ported from the control plane, whose one gate was a board wrapper every write went through (cp/board.py:146-151 `_do`,
with `dry` the run that writes nothing, today's `mand adopt --preview`, core.adoption `Kept`); one failed write never
stops a pass (tools/release_guard.py:922-925), as core.reactions `_write` keeps it. The per-step writes and the levers
as facts of one table are Mandately's own (STK-2984): the control plane had no steps to turn on one at a time.

A write outside the watch's pass (`mand health --push`'s notices, `mand inbox --write`, `mand departure`'s ask) and
what a screen says of the writes (Overview's bar) ask the same gate, set as the pass sets it (`outside`, `Gate.read`):
before STK-3765 each read `writes` and the watch week its own way, and none the `adopt` wait.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence

from mandately.adapters.base import offers, refusal
from mandately.core import adoption, selection
from mandately.core.policy import WRITE_FACTS, WRITES, PolicySet, Writes

STEPS = (*WRITES, "other")          # what a write is asked about: connections.yml's five steps, or a write beyond them
FACTS = WRITE_FACTS                 # each named in the module docstring
VERDICTS = ("write", "skip")
HELD_BY = ("stop", "pause")         # the control issue's levers a write names when it starts work they hold


@dataclass(frozen=True)
class Gate:
    """The pass's gate: the board (None for none), its `writes` (core.policy `Writes`), the control issue's `levers`
    (core.control `Levers`, None before they are read), whether the watch week stands (`watching`) and whether the
    writes wait for the owner's `adopt` (`adopting`), with the rules' rows."""
    board: object | None
    rows: tuple[dict, ...]
    writes: Writes = Writes.every(True)
    levers: object | None = None
    watching: bool = False
    adopting: bool = False

    @classmethod
    def of(cls, board, policy: PolicySet, writes: Writes | None = None) -> Gate:
        """The gate before the control issue is read: as the files say. `writes` all five when not given, so the
        board's own `writes` decides."""
        return cls(board, policy.write_rows, writes or Writes.every(True))

    def at(self, levers, watching: bool = False, adopting: bool = False) -> Gate:
        """The gate once the control issue's levers are read."""
        return replace(self, levers=levers, watching=watching, adopting=adopting)

    def read(self, levers, ledger, adopt: bool, first: bool = False, also: bool = False) -> Gate:
        """The gate once the control issue's `levers` are read, as every writer holds it: the watch week while a `watch`
        stands, and the wait for the owner's `adopt` (connections.yml `board.adopt`, core.adoption `waits`) while one of
        the five steps would write, or `also` (the watch's merge check). `first`: adoption's preview, which sets both
        aside."""
        watching = levers.watching is not None and not first
        gate = self.at(levers, watching)
        would = any(gate.may(s) for s in WRITES) or (not watching and also)
        return gate.at(levers, watching, adoption.waits(ledger, would, adopt) and not first)

    def facts(self, step: str, needs: str | None = None, held_by: Sequence[str] = ()) -> dict[str, bool]:
        """The facts of a write of `step` that needs the board capability `needs` (None: any board) and starts work
        the levers `held_by` hold (HELD_BY)."""
        if step not in STEPS:
            raise KeyError(f"no write step {step!r}: one of {', '.join(STEPS)}")
        if not set(held_by) <= set(HELD_BY):
            raise KeyError(f"a write is held by {', '.join(HELD_BY)}, not {', '.join(held_by)}")
        lv = self.levers
        mode = getattr(lv, "mode", "run")
        return {
            "declared": self.board is not None and refusal(self.board, "board") is None
            and (needs is None or offers(self.board, needs)),
            "watching": self.watching,
            "adopting": self.adopting,
            "stopped": "stop" in held_by and (getattr(lv, "held", None) is not None or mode == "stop"),
            "paused": "pause" in held_by and mode == "pause",
            "step_on": step != "other" and getattr(self.writes, step),
            "every": self.writes.all,
        }

    def verdict(self, step: str, needs: str | None = None, held_by: Sequence[str] = ()) -> tuple[str, str]:
        """The one function that decides a board write: (`write` or `skip`, the deciding row's `why`)."""
        then, row, _ = selection.decide(list(self.rows), self.facts(step, needs, held_by))
        return str(then), str(row["why"])

    def may(self, step: str, needs: str | None = None, held_by: Sequence[str] = ()) -> bool:
        """Does the pass make a write of `step` (`verdict` says `write`)?"""
        return self.verdict(step, needs, held_by)[0] == "write"

    def allowed(self, steps: Sequence[str]) -> tuple[str, ...]:
        """Those of `steps` whose writes the pass makes: the steps core.reactions' rows may act through."""
        return tuple(s for s in steps if self.may(s))

    def board_for(self, step: str, needs: str | None = None, held_by: Sequence[str] = ()):
        """The board, for a part of the pass that writes only with a board: None when the gate skips `step`."""
        return self.board if self.may(step, needs, held_by) else None

    @property
    def declared(self) -> bool:
        """The board's connection has `writes: true`: the fact `declared` alone, for what the pass does on the ledger
        only with a board that writes (a command's reply closing its ask)."""
        return self.board is not None and refusal(self.board, "board") is None

    @property
    def quiet(self) -> bool:
        """The watch week, or the wait for the owner's `adopt`: what holds the other connections' writes too (the
        merge check, the forge's merges and deploys, rule proposals, the test boxes), which are no board writes."""
        return self.watching or self.adopting

    @property
    def holds(self) -> str | None:
        """What holds every one of the five steps' writes, in the deciding row's own words (its `why`), or None while
        one of them writes: what a screen says of the writes (Overview's bar)."""
        said = [self.verdict(s) for s in WRITES]
        return None if any(then == "write" for then, _ in said) else said[0][1]


@dataclass(frozen=True)
class Declared:
    """The board as connections.yml declares it, for a writer outside the watch's pass that holds no connection to it
    (`mand health --push`, Overview's bar): `writes` as the watch's own connection gets them, true with any step on
    (cli/local.py `connect`), and no capability."""
    writes: bool
    name: str = "board"
    capabilities: frozenset = frozenset()


def outside(policy: PolicySet, writes: Writes, levers, ledger, adopt: bool, board=None) -> Gate:
    """The gate of a write outside the watch's pass, held as the pass holds its own (`Gate.read`): connections.yml's
    `writes`, the control issue's `levers` (core.control `Levers`), the ledger's adoption and `board.adopt`. `board`:
    the writer's own connection, else the board as connections.yml declares it (`Declared`)."""
    return Gate.of(Declared(writes.any) if board is None else board, policy, writes).read(levers, ledger, adopt)
