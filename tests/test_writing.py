"""The one write gate (STK-3622, core.writing): every board write of the watch's pass is decided by one function, from
lifecycle.yml `writes` rows, and a direct call on a board whose writes are off meets the board contract's one refusal.

Held here:
- the replay of the decision, old against new: every connections.yml value (`true`, `false` and each of the 32 mappings),
  crossed with the board's own `writes`, its `runs` capability, the control issue's `hold`, `pause` and `stop`, the
  watch week and the `adopt` wait, gives each step the verdict the predicates it replaced gave (`OLD`);
- the replay of the pass, old against new: a dry pass over the made-up team's history (test_reads), every write kept,
  keeps the writes and records the transitions the code before the gate kept and recorded (`PINNED`);
- a write with writes off asks nothing of the board, records nothing and refuses a direct call, and the next pass with
  writes on makes it;
- a dry pass (`mand adopt --preview`) prints each write it kept and makes none.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters.base import BOARD_WRITES, CAPABILITIES, WritesOff
from mandately.core import adoption, control, metrics, repeats, watch
from mandately.core import policy as core_policy
from mandately.core.ledger import SQLiteLedger, Transition
from mandately.core.policy import WRITES, Writes

PINNED = Path(__file__).resolve().parent / "fixtures" / "writing" / "made-history-706bdf84.json"
VALUES = [True, False, *({k: bool(b) for k, b in zip(WRITES, bits)}
                         for bits in itertools.product((0, 1), repeat=len(WRITES)))]


# --- the decision, old against new ---------------------------------------------------------------------------------
def OLD(on: bool, runs: bool, w: Writes, watching: bool, adopting: bool, held: bool, mode: str) -> dict[str, bool]:
    """What the watch decided before the gate, as it read at 4a3c6a51, for a board whose `writes` is `on`, with or
    without the `runs` capability: `quiet` the watch week or the `adopt` wait (watch.py:499-506), `asking` the board's
    own writes (`_may_write`, :777)."""
    quiet, asking = watching or adopting, on
    return {
        "asks": asking and w.asks and not quiet,                    # each `asking and w.asks and not quiet`
        "intake": asking and w.intake and not quiet,
        "dispatch": asking and w.dispatch and not quiet,
        "timeouts": asking and w.timeouts and not quiet,
        "shipping": asking and w.shipping and not quiet,            # :453 and :511, the forge's own part apart
        "other": asking and w.all and not quiet,                    # `every and not quiet` (:449)
        "wake": asking and w.asks and not quiet and runs and on,    # the asks' wakes, `_may_wake` (:790)
        "retry": asking and w.dispatch and not quiet and not held and mode == "run" and runs,   # starts.settle (:620),
        #                                                             whose `_retry` woke nobody without `runs`
        "give": asking and w.dispatch and not quiet and runs and on and not held and mode != "stop",   # dispatch.run's
        #                                                             own check (dispatch.py:479)
        "whole": w.all and on and not quiet,                        # `whole`, read by each module with its own probe
    }


def NEW(gate) -> dict[str, bool]:
    return {
        "asks": gate.may("asks"), "intake": gate.may("intake"), "dispatch": gate.may("dispatch"),
        "timeouts": gate.may("timeouts"), "shipping": gate.may("shipping"), "other": gate.may("other"),
        "wake": gate.may("asks", "runs"), "retry": gate.may("dispatch", "runs", held_by=("stop", "pause")),
        "give": gate.may("dispatch", "runs", held_by=("stop",)), "whole": gate.board_for("other") is not None,
    }


class Gated:
    """The least a gate reads of a board: its name, its writes and its capabilities."""
    name = "fake"

    def __init__(self, on: bool, runs: bool):
        self.writes, self.capabilities = on, frozenset({"runs"} if runs else ())


def lever(rule: str) -> Transition:
    return Transition("board:CTL-1", datetime(2026, 11, 16, tzinfo=timezone.utc), "open", "ann", "person", rule=rule,
                      event=f"e-{rule}")


def test_the_rows_give_each_step_the_verdict_the_old_predicates_gave():
    from mandately.core import writing
    pol = core_policy.load(core_policy.DEFAULT_PACK)
    stopped = {"run": None, "pause": lever(control.PAUSE), "stop": lever(control.STOP)}
    cases = 0
    for value, on, runs, watching, adopting, held, mode in itertools.product(
            VALUES, (True, False), (True, False), (False, True), (False, True), (False, True), stopped):
        w = core_policy.writes(value)
        levers = control.Levers(issue="CTL-1", held=lever(control.HOLD) if held else None, stopped=stopped[mode],
                                watching=lever(control.WATCH) if watching else None)
        gate = writing.Gate.of(Gated(on, runs), pol, w).at(levers, watching, adopting)
        assert NEW(gate) == OLD(on, runs, w, watching, adopting, held, mode), (value, on, runs, watching, adopting,
                                                                                held, mode)
        cases += 1
    assert cases == 34 * 2 * 2 * 2 * 2 * 2 * 3


def test_before_the_levers_are_read_the_asks_are_decided_as_the_files_say():
    """The asks the events raise are decided before the control issue is read (watch.py:462): the board's own writes
    and `asks`, nothing else."""
    from mandately.core import writing
    pol = core_policy.load(core_policy.DEFAULT_PACK)
    for value, on in itertools.product(VALUES, (True, False)):
        w = core_policy.writes(value)
        assert writing.Gate.of(Gated(on, False), pol, w).may("asks") == (on and w.asks)
    assert writing.Gate.of(None, pol).verdict("asks") == ("skip", "the board's writes are off, or it cannot make this one")


def test_a_team_row_decides_before_the_defaults_and_a_fact_no_row_reads_stops_the_rules(tmp_path):
    from mandately.core import writing
    d = tmp_path / ".mandately"
    shutil.copytree(core_policy.DEFAULT_PACK, d)
    lc = d / "lifecycle.yml"
    text = lc.read_text()
    start = text.index("\nwrites:\n")
    lc.write_text(text[:start] + "\nwrites:\n  - {when: [not declared], then: skip, why: the board writes nothing}\n"
                  "  - {when: [step_on, not every], then: skip, why: one step at a time is not enough here}\n"
                  "  - {when: [step_on], then: write, why: the step is on}\n"
                  "  - {when: [], then: skip, why: the step is off}\n" +
                  text[text.index("\n\n", start + 1):])
    pol = core_policy.load(d)
    assert writing.Gate.of(Gated(True, False), pol, Writes(asks=True)).verdict("asks") == (
        "skip", "one step at a time is not enough here")
    assert writing.Gate.of(Gated(True, False), pol, Writes.every(True)).may("asks")
    lc.write_text(lc.read_text().replace("[step_on, not every]", "[step_on, raining]"))
    with pytest.raises(core_policy.PolicyError, match=r"`writes\[1\]`.when: `\S+` is no fact"):
        core_policy.load(d)


# --- the pass, old against new -------------------------------------------------------------------------------------
class Keeping:
    """A connection whose writes are kept, never sent, and refused while `writes` is off, as a real one refuses."""

    def __init__(self, real, connection: str, writes: bool):
        self._real, self._connection, self.writes = real, connection, writes
        self._names = BOARD_WRITES if connection == "board" else adoption.GIT_WRITES
        self.kept: list[list[str]] = []

    def __getattr__(self, name):
        attr = getattr(self._real, name)
        if name not in self._names or not callable(attr):
            return attr

        def kept(*args, **kwargs):
            if not self.writes:
                raise WritesOff(self._connection, self._connection)
            text = next((a for a in args[1:] if isinstance(a, str) and a.strip()), "") or str(kwargs.get("text") or "")
            self.kept.append([self._connection, name, str(args[0] if args else ""),
                              text.strip().splitlines()[0][:200] if text.strip() else ""])
            return adoption._answer(name, args, kwargs, len(self.kept))
        return kept


def history(tmp: Path):
    """The made-up team's week (test_reads), on a ledger file in `tmp`, with a board that offers every capability and
    lists the team: (rules, ledger path, board, forge, the moment of the dry passes, three days after its end)."""
    import test_reads as tr

    class Team(tr.BoardSource):
        capabilities = frozenset(CAPABILITIES)

        def people(self):
            return [tr.OWNER, tr.RELEASER, tr.CARA, tr.PLANNER, tr.BUILDER, tr.REVIEWER]

        def agents(self):
            return [{"id": a.id, "actor": a.id, "name": a.name, "instructions": "", "description": "", "model": None,
                     "skills": [], "runtime": "rt"} for a in (tr.PLANNER, tr.BUILDER, tr.REVIEWER)]
    pol = tr.team_rules(tmp)
    led = SQLiteLedger(tmp / "ledger.db")
    end = tr.make_history(pol, led, 40, tr.DAYS, tr.START)
    led.db.close()
    board_events, git_events = tr.history_events(tr.START, 40, tr.DAYS, 7)
    return pol, tmp / "ledger.db", Team("multica", board_events), tr.GitSource("github", git_events), end + timedelta(days=3)


def variations():
    """(the board's own writes, connections.yml's writes, the lever that stands, the `adopt` wait) of each dry pass."""
    for bits in itertools.product((False, True), repeat=len(WRITES)):
        yield True, Writes(*bits), "none", False
    reps = [Writes.every(True), Writes.every(False), Writes(asks=True), Writes(dispatch=True),
            Writes(timeouts=True, dispatch=True), Writes(intake=True, asks=True)]
    for w, state in itertools.product(reps, ("watching", "held", "pause", "stop")):
        yield True, w, state, False
    for w in reps:
        yield True, w, "none", True
    for w in (Writes.every(True), Writes(asks=True)):
        yield False, w, "none", False


LEVERS = {"none": {}, "watching": {"watching": control.WATCH}, "held": {"held": control.HOLD},
          "pause": {"stopped": control.PAUSE}, "stop": {"stopped": control.STOP}}
VERSION = re.compile(r"@[0-9a-f]{8}\b")     # a rule's version: the rules' hash, which the gate's own rows change


def dry_passes(tmp: Path, monkeypatch) -> dict[str, dict]:
    """Each variation's dry pass over the history, every write kept: {variation: {kept, recorded}}, `recorded` the
    digest of the transitions the pass recorded, each rule's version left out, and the findings' records left out too
    (core.health `keep`, STK-4539), with the requests filed for the kinds that keep coming back on the made week
    (core.repeats, STK-4544, `refused` and `failed_runs`) and intake's move back of the made week's two requests filed
    in `todo` with no release, with its note (core.intake `_filed_back`, STK-4757): they came after the pin."""
    pol, path, board, forge, now = history(tmp)
    led = SQLiteLedger(path)
    out = {}
    for on, w, state, adopt in variations():
        given = {k: lever(rule) for k, rule in LEVERS[state].items()}
        monkeypatch.setattr(control, "levers", lambda issue, ledger, _g=given: control.Levers(issue="CTL-1", **_g))
        draft = adoption.Draft(led)
        kb, kf = Keeping(board, "board", on), Keeping(forge, "git", False)
        watch.run_once(pol, draft, kb, kf, now=now, writes=w, adopt=adopt, control_issue="CTL-1")
        recorded = VERSION.sub("@v", json.dumps([[t.row_id, t.rule, t.verdict, t.event, t.to_state]
                                                 for t in draft.recorded
                                                 if not t.rule.startswith((metrics.FINDINGS, "intake.filed"))]))
        kept = [k for k in kb.kept if (k[1] != "file_issue" or not k[2].startswith(repeats.TITLE)) and
                k[1:3] not in (["move_issue", "WX-31"], ["move_issue", "WX-45"]) and not k[3].startswith("Moved back")]
        out[json.dumps([on, w.value(), state, adopt], sort_keys=True)] = {
            "kept": kept + kf.kept, "recorded": hashlib.sha256(recorded.encode()).hexdigest()}
    return out


def test_a_dry_pass_over_the_history_keeps_the_writes_and_records_what_it_did_before_the_gate(tmp_path, monkeypatch):
    """PINNED was made by the code before the gate, at 706bdf84: this file copied into that checkout, then
    `python3 tests/test_writing.py --pin` there. 64 dry passes, 40 of them with writes kept."""
    pinned = json.loads(PINNED.read_text())
    got = dry_passes(tmp_path, monkeypatch)
    assert list(got) == list(pinned)
    assert {k: v for k, v in got.items() if v != pinned[k]} == {}
    assert sum(len(v["kept"]) for v in got.values()) == 40


# --- writes off, then on -------------------------------------------------------------------------------------------
def test_a_write_with_writes_off_records_nothing_and_refuses_and_the_next_pass_with_writes_on_makes_it(tmp_path):
    pol, path, board, forge, now = history(tmp_path)
    sent: list[tuple[str, str]] = []

    def keep(name):
        def write(self, ref, *a, **k):
            sent.append((name, ref))
            return True if name in ("close_issue", "assign") else f"c-{len(sent)}"
        return write
    Board = type("Board", (type(board),), {n: keep(n) for n in ("comment", "close_issue", "assign")})
    off = Board("multica", board._events)
    off.writes = False
    led = SQLiteLedger(path)
    before = len(list(led.transitions()))
    res = watch.run_once(pol, led, off, forge, now=now, writes=Writes.every(True))
    assert sent == [] and res.assigned == 0 and res.landed == []
    off_rules = {t.rule for t in list(led.transitions())[before:]}
    with pytest.raises(WritesOff, match="multica: writes are off"):
        off.comment("WX-1", "a direct call the gate never saw")
    assert sent == []
    on = Board("multica", board._events)
    on.writes = True
    res = watch.run_once(pol, led, on, forge, now=now + timedelta(minutes=5), writes=Writes.every(True))
    assert {name for name, _ in sent} == {"comment", "close_issue", "assign"}
    assert res.assigned > 0 and res.landed
    assert not any(r.startswith(("dispatch.", "close.")) for r in off_rules)


# --- a dry pass ------------------------------------------------------------------------------------------------------
def test_a_dry_pass_prints_each_write_and_makes_none(tmp_path):
    from mandately.cli import adopt
    pol, path, board, forge, now = history(tmp_path)
    led = SQLiteLedger(path)
    count = len(list(led.transitions()))
    sent: list[str] = []
    for name in ("comment", "close_issue", "assign"):
        setattr(board, name, lambda *a, _n=name, **k: sent.append(_n))
    board.writes = True
    got = watch.preview(pol, led, board, forge, now)
    assert sent == [] and len(list(led.transitions())) == count       # nothing sent, nothing written
    kinds = {w.write for w in got.writes}
    assert kinds == {"comment", "close_issue", "assign", "file_issue", "move_issue"}   # a request for a kind of finding
    #                     that keeps coming back (core.repeats, STK-4544), unreleased work in `todo` moved back (STK-4757)
    printed = adopt.lines(got.data())
    for kind in kinds:
        refs = [w.ref for w in got.writes if w.write == kind]
        assert any(line.startswith(f"  write board.{kind}: {len(refs)} (") and refs[0] in line for line in printed)


if __name__ == "__main__" and sys.argv[1:] == ["--pin"]:      # run in a checkout of the code before the gate
    import tempfile
    sys.path[:0] = [str(Path(__file__).resolve().parent)]

    class Patch:
        def setattr(self, obj, name, value):
            setattr(obj, name, value)
    pins = dry_passes(Path(tempfile.mkdtemp()), Patch())
    PINNED.parent.mkdir(parents=True, exist_ok=True)
    PINNED.write_text(json.dumps(pins, indent=1) + "\n")
    print(f"{len(pins)} dry passes, {sum(len(v['kept']) for v in pins.values())} writes kept: {PINNED}")
