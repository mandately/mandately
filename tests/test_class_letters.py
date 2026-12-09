"""No impact class is named in the engine's code (STK-3333): every class set Mandately reads is a row of a team's
classes.yml, with its default in the default pack. The autogo and autoship levels are `levels`; the class that `autogo`
covers only on its box check is `autogo_on_check`; how much of a class is read is `depth`; the class a unit's items on a
sensitive path read as is `sensitive_reads_as`; the classes a release by delegation covers are those that start alone.
Before, they were literals in core/control.py, core/engine.py, core/selection.py, core/zoom.py and cli/inbox.py.

The first test reads every module's source: a string that is a class letter (`"C"`), letters run together (`"ABCDE"`)
or a level of them (`"D+C"`, `"D/E"`) fails it, and so does a tuple of them. No exception is needed: SQL's `COLLATE "C"`
sits inside a longer string, which is no class. The second runs the same behaviours with a team whose classes are not
A to E."""
from __future__ import annotations

import ast
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from mandately.core import control, policy, projects, selection, words, zoom
from mandately.core.ledger import Row, SQLiteLedger
from test_checks import ANN, Board, block
from test_zoom import SENSITIVE, Forge, issue, run

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "mandately"
LETTERS = re.compile(r"^(?:[A-E]|[A-E]{2,5}|[A-E](?:[+/][A-E])+)$")


def _letters(text: str, rel: str) -> list[str]:
    """`file:line: 'C'` for each string in the source `text` that is a class letter, letters run together, or a level
    of them."""
    return [f"{rel}:{n.lineno}: {n.value!r}" for n in ast.walk(ast.parse(text, rel))
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and LETTERS.match(n.value)]


def test_no_module_names_an_impact_class():
    found = [hit for p in sorted(SRC.rglob("*.py")) for hit in _letters(p.read_text(), p.relative_to(ROOT).as_posix())]
    assert not found, "A class set is a row of classes.yml, never a literal (STK-3333):\n" + "\n".join(found)


@pytest.mark.parametrize("text", ['K = "C"', 'K = ("A", "B", "C")', 'K = "ABCDE"', 'K = {"off": (), "D+C": ()}',
                                  'K = "D/E"', 'if k != "C":\n    pass'])
def test_the_check_finds_each_shape_a_class_set_took(text):
    assert _letters(text, "m.py")


def test_sql_and_prose_are_no_class():
    assert _letters('SQL = \'id TEXT COLLATE "C" PRIMARY KEY\'\nSAY = f"Class {k} waits for a go"\n', "m.py") == []


# --- the same behaviours, with classes of a team's own ------------------------------------------------------------------
CLASSES = """\
default: mid
classes:
  high: {name: what users see, start: release, merge: go, ship: ship, depth: full}
  mid: {name: what changes the product, start: release, merge: go, depth: accept, autogo_on_check: true}
  low: {name: internal and reversible, start: alone, merge: alone, depth: result, sensitive_reads_as: mid}
  read: {name: reading, start: alone, merge: alone}
levels:
  "off": []
  low: [low]
  low+mid: [low, mid]
labels: {}
"""
NOW = datetime(2026, 11, 17, 12, tzinfo=timezone.utc)


@pytest.fixture
def own(tmp_path: Path) -> policy.PolicySet:
    """The default pack with classes of the team's own, high to low, two of them starting alone, and the roll-up line
    at 2 items."""
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-lead, agent-planner, agent-ops, agent-builder]\n")
    (d / "classes.yml").write_text(CLASSES)
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    doc["zoom"] = {"sensitive_d": 2}
    for book in doc["playbooks"].values():          # the pack's `who` names its own classes: the team's, here
        for phase in book["phases"]:
            if isinstance(phase.get("who"), dict):
                phase["who"] = {{"D": "low", "E": "read"}.get(k, k): v for k, v in phase["who"].items()}
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


def test_autogo_and_autoship_read_the_teams_levels_and_its_check_class(own):
    assert [control.level(w, own) for w in ("LOW + mid", "low", "OFF", "D", "D+C")] == \
        ["low+mid", "low", "off", None, None]
    lv = control.Levers("WX-1")
    lv.autogo = lv.autoship = ("low+mid", None)
    assert lv.go_covers("low", own) and not lv.go_covers("mid", own) and lv.go_covers("mid", own, accepted=True)
    assert not lv.go_covers("high", own, accepted=True) and not lv.go_covers("read", own, accepted=True)
    assert lv.ship_covers("mid", own) and not lv.ship_covers("high", own)
    lv.autogo = ("gone", None)                      # a level the file no longer names covers nothing
    assert not lv.go_covers("low", own, accepted=True)


def test_the_review_depth_and_a_class_zoom_read_the_teams_classes(own):
    assert [zoom.depth(k, own) for k in ("high", "mid", "low", "read", None, "X")] == \
        [zoom.FULL, zoom.ACCEPT, zoom.RESULT, zoom.RESULT, zoom.ACCEPT, zoom.RESULT]
    assert zoom.is_class(("mid",), own) and not zoom.is_class(("C",), own) and not zoom.is_class(("plan",), own)
    assert zoom.higher("low", "high", own) == "high"


def test_a_zoom_on_the_page_takes_the_teams_class_names(own):
    assert projects._zoom("Mid", own) == ("mid",) and projects._zoom("plan, build", own) == ("plan", "build")
    with pytest.raises(words.Refused, match="C is not one of your classes"):
        projects._zoom("C", own)
    assert [projects._zoom_says(z, own) for z in (("mid",), ("plan",), ())] == ["class mid", "plan", "no zoom"]


def _row(led: SQLiteLedger, key: str, impact: str) -> None:
    led.put(Row(id=f"board:{key}", kind="request", state="backlog", opened=NOW, updated=NOW,
                data={"metadata": {"impact": impact}, "title": key}))


def test_delegation_covers_the_classes_that_start_alone(own):
    assert own.alone == ("low", "read") and own.release_level == "low/read"
    assert control._level_words(own) == {"off": "off", "low/read": "low/read"}
    led = SQLiteLedger()
    for key, impact in (("WX-1", "LOW"), ("WX-2", "high"), ("WX-3", "C")):
        _row(led, key, impact)
    for key, alone, on_word in (("WX-1", True, False), ("WX-2", False, True), ("WX-3", False, False)):
        facts = selection.issue_facts(key, NOW, own, led, {"autorelease": "low/read"})
        assert (facts["impact_alone"](), facts["impact_on_word"](), facts["delegation_on"]()) == (alone, on_word, True)
    assert not selection.issue_facts("WX-1", NOW, own, led, {"autorelease": "D/E"})["delegation_on"]()


def test_items_on_a_sensitive_path_roll_up_to_the_class_their_own_names(own):
    b, led, git = Board(), SQLiteLedger(), Forge()
    for n, key in enumerate(("WX-11", "WX-12"), 1):
        issue(b, key, 0, impact="low", project="Wexby", outcomes_block=block(["The watch runs on Wexby's machine"]))
        git.merge(n, key, 2 * n, (SENSITIVE,))
    run(own, led, b, 1, git, first=True)
    run(own, led, b, 3, git)                    # 1 merged on a sensitive path: under the line
    unit = zoom.unit_of(led.get("board:WX-11"), own, led)
    assert (unit.own, unit.sensitive_d, unit.klass) == ("low", 1, "low")
    run(own, led, b, 5, git)                    # the second: the unit reads as `mid`, the class low's row names
    unit = zoom.unit_of(led.get("board:WX-11"), own, led)
    assert (unit.own, unit.sensitive_d, unit.klass) == ("low", 2, "mid")
    assert [(by, sorted(pts)) for by, pts in zoom.reads_for(led.get("board:WX-11"), own, led)] == \
        [("mid", sorted(zoom.POINTS[zoom.ACCEPT]))]
