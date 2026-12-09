"""lifecycle.yml `verdicts` (STK-3636): what Mandately decides on an event, as tables of rows read by core.selection
`decide` (core.engine `decide`). Every engine test reads its verdicts from these rows; these hold the tables' load and
a team's own rows."""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from mandately.core import engine, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 19, 9, 0, tzinfo=timezone.utc)
ANN, CY = Actor("ann", "Ann"), Actor("cy", "Cy")


@pytest.fixture
def d(tmp_path: Path) -> Path:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\nagents: []\n")
    return d


def _with(d: Path, table: str, rows: list[dict]) -> policy.PolicySet:
    """The default pack with lifecycle.yml `verdicts.<table>` set to `rows`, the other tables left out."""
    doc = yaml.safe_load((d / "lifecycle.yml").read_text())
    doc["verdicts"] = {table: rows}
    (d / "lifecycle.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


def _start(who: Actor = ANN) -> Event:
    return Event("board", "issue.status", T0, "WX-1", who, {"to": "in_progress"}, id="e1")


def test_the_rows_read_the_facts_the_engine_gives_and_every_table_loads(d):
    pol = policy.load(d)
    got = engine._verdict_facts(_start(), pol, SQLiteLedger())
    assert set(got.fns) == set(policy.VERDICT_FACTS)
    assert set(pol.verdicts) == set(policy.VERDICT_TABLES) and all(r[-1]["when"] == [] for r in pol.verdicts.values())
    assert set(engine.VERDICT_TABLES.values()) | {"land", "answer"} == set(policy.VERDICT_TABLES)


def test_a_start_reads_its_rows(d):
    pol, led = policy.load(d), SQLiteLedger()
    v = pol.rule("classes.C.start")
    assert engine.decide(_start(), pol, led) == engine.Verdict("proceed", v, "ann holds `release` for class C.")
    assert engine.decide(_start(CY), pol, led) == engine.Verdict(
        "ask", v, "Class C work starts on a `release` from a person who holds it.", "release")
    assert engine.decide(Event("board", "issue.created", T0, "WX-1", ANN, {}), pol, led) == engine.Verdict("record")


def test_a_teams_own_rows_decide_and_a_table_left_out_takes_the_default(d):
    pol = _with(d, "start", [
        {"when": ["not start_state"], "then": "record", "why": "only a start"},
        {"when": ["holds_start"], "then": "proceed", "rule": "ours@{version}", "say": "{actor} starts {ref}.",
         "why": "a person with the right"},
        {"when": [], "then": "refuse", "say": "Only {start_right} starts it.", "needs": "{start_right}",
         "why": "nobody else"}])
    led = SQLiteLedger()
    assert engine.decide(_start(), pol, led) == engine.Verdict("proceed", pol.rule("ours"), "ann starts WX-1.")
    assert engine.decide(_start(CY), pol, led) == engine.Verdict("refuse", "", "Only release starts it.", "release")
    assert pol.verdicts["comment"] == policy.load(PACK).verdicts["comment"]


@pytest.mark.parametrize("row, says", [
    ({"when": ["nobody_knows"], "then": "record", "why": "x"}, r"`verdicts.start\[0\]`.when: `nobody_knows` is no fact"),
    ({"when": ["edited"], "then": "record", "say": "{nobody}", "why": "x"},
     r"`verdicts.start\[0\]`: `\{nobody\}` names no value")])
def test_a_row_naming_no_fact_or_value_is_refused(d, row, says):
    with pytest.raises(policy.PolicyError, match=says):
        _with(d, "start", [row, {"when": [], "then": "record", "why": "the rest"}])


def test_a_teams_own_rows_decide_what_is_recorded(d):
    pol = _with(d, "start", [{"when": ["not start_state"], "then": "record", "why": "only a start"},
                             {"when": [], "then": "proceed", "say": "Anyone starts it.", "why": "anyone"}])
    led = SQLiteLedger()
    t = engine.apply(_start(CY), pol, led)
    assert (t.verdict, t.rule, t.reason) == ("proceed", "", "Anyone starts it.")
    assert led.get("board:WX-1").state == "in_progress"
