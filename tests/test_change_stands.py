"""lifecycle.yml `change.stands` (STK-5429): why an open change stands where it does on Work > Pull requests, as rows
read by core.selection `decide` (core.open_changes `_why`). tests/screens/test_pulls.py holds every row of the default
pack on the board's scenarios; these hold the table's load, a team's own rows and its replay reader."""
from __future__ import annotations

import ast
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from mandately.core import gate, open_changes, policy, replay
from mandately.core.ledger import Row, SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)
HEAD = "abc1234def"


@pytest.fixture
def d(tmp_path: Path) -> Path:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\nagents: []\n")
    return d


def _with(d: Path, rows: list[dict]) -> policy.PolicySet:
    """The default pack with lifecycle.yml `change.stands` set to `rows`."""
    doc = yaml.safe_load((d / "lifecycle.yml").read_text())
    doc["change"]["stands"] = rows
    (d / "lifecycle.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


def _change(why: str, **judged) -> Row:
    return Row(id="git:wx/api#7", kind="land", state="open", opened=T0, updated=T0,
               data={"number": 7, "head_sha": HEAD, "title": "A change",
                     "judged": {"sha": HEAD, "why": why, **judged}})


def _says(pol: policy.PolicySet, why: str, **judged) -> dict:
    led = SQLiteLedger()
    c = open_changes.change(_change(why, **judged), pol, led, open_changes.marks_of(led), {}, {})
    return {k: c[k] for k in ("says", "waits_on", "clears", "word", "rule")}


def test_the_default_pack_s_rows_load_and_the_last_catches_all(d):
    pol = policy.load(d)
    assert pol.change_stands == policy.load(PACK).change_stands and pol.change_stands[-1]["when"] == []
    assert _says(pol, "box") == {"says": "Its test box check failed at this head, or has not answered yet.",
                                 "waits_on": "rule", "clears": [], "word": None,
                                 "rule": {"file": "core/minter.py", "key": "verdict_of"}}
    recorded = _says(pol, "box", box={"asked": True, "verdict": "pass", "record": "llm-replay"})   # STK-5968
    assert (recorded["says"], recorded["waits_on"], recorded["rule"]) == (
        "Its box check at abc1234 was a record run and passed. Its builder commits the recordings and puts `verify` "
        "back, and it merges once the check passes at that head.", "agent", {"file": "core/gate.py", "key": "recorded"})
    assert _says(pol, None)["says"] == "The watch has not judged this head yet."
    # every reason the merge check gives has its row, so none falls to the catch-all: `look` did (STK-5888, its change
    # read "The watch has not judged this head yet" under its checks, with nobody named to clear it)
    tree = ast.parse(Path(gate.__file__).read_text())
    whys = {k.value.value for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "Check"
            for k in n.keywords if k.arg == "why" and isinstance(k.value, ast.Constant) and k.value.value}
    assert "look" in whys and whys <= {w for r in pol.change_stands for w in r["when"]}
    looked = _change("look")
    looked.data["issue"] = "WX-7"
    led = SQLiteLedger()
    c = open_changes.change(looked, pol, led, open_changes.marks_of(led), {}, {})
    assert (c["says"], c["waits_on"], c["clears"], c["rule"]) == (
        "Waits for the look at abc1234: `ok` from ann.", "person", [{"name": "ann", "kind": "person"}],
        {"file": "core/gate.py", "key": "_look"})


def test_a_teams_own_rows_say_why_with_their_values_and_whom_it_waits_on(d):
    pol = _with(d, [
        {"when": ["hold"], "then": "person", "rule": "lifecycle.yml hold.lifted_by", "clears": "{go_holders}",
         "say": "Held at {sha} by {held_by}.", "why": "a hold"},
        {"when": [], "then": "none", "rule": "core/gate.py gate.merge_check", "say": "Nothing to say.",
         "why": "the rest"}])
    assert _says(pol, "hold") == {"says": "Held at abc1234 by someone.", "waits_on": "person",
                                  "clears": [{"name": "ann", "kind": "person"}], "word": None,
                                  "rule": {"file": "lifecycle.yml", "key": "hold.lifted_by"}}
    assert _says(pol, "box")["waits_on"] is None
    pol = _with(d, [{"when": [], "then": "none", "say": "Nothing to say.", "why": "the rest"}])
    assert _says(pol, "box")["rule"] == {"file": "core/gate.py", "key": "gate.merge_check"}


@pytest.mark.parametrize("row, says", [
    ({"when": ["nobody_knows"], "then": "none", "why": "x"}, r"`change.stands\[0\]`.when: `nobody_knows` is no fact"),
    ({"when": ["hold"], "then": "none", "say": "{nobody}", "why": "x"},
     r"`change.stands\[0\]`: `\{nobody\}` names no value"),
    ({"when": ["hold"], "then": "none", "rule": "lifecycle.yml", "why": "x"}, r"is a file and its key"),
    ({"when": ["hold"], "then": "later", "why": "x"}, r"is `person`, `agent`, `rule` or `none`")])
def test_a_row_naming_no_fact_or_value_or_a_rule_without_its_key_is_refused(d, row, says):
    with pytest.raises(policy.PolicyError, match=says):
        _with(d, [row, {"when": [], "then": "none", "why": "the rest"}])


def test_the_replay_reader_says_each_change_with_its_number_open_or_not(d):
    led = SQLiteLedger()
    led.put(_change("box"))
    led.put(Row(id="git:wx/api@main", kind="land", state="merged", opened=T0, updated=T0, data={}))
    got = list(replay.TABLES["stands"](policy.load(d), led))
    assert [(x["record"], x["row"]) for x in got] == [("git:wx/api#7", "box")]
    assert "Its test box check failed" in got[0]["verdict"]
