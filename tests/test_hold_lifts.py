"""A `hold` on an issue is lifted only by the words lifecycle.yml `hold.lifted_by` names, `release` and `appetite` in
the default pack, as the control plane's hold was (its policy/lifecycle.yml:431, cp/intake.py:1196-1211 `unhold`):
a `go` or a `ship` said after it leaves it standing (STK-3464, sweep 3 gap G4). The merge check alone still lets a
`go` merge a change on hold (core.gate)."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.core import engine, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import T0

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
ANN = Actor("ann", "Ann")


def rules(tmp_path: Path, lifecycle_hold: str | None = None) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    if lifecycle_hold is not None:
        life = d / "lifecycle.yml"
        text = life.read_text()
        start = text.index("hold:\n")
        life.write_text(text[:start] + lifecycle_hold + text[text.index("\n\n", start):])
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path)


def said(pol, led, *words: str) -> None:
    """WX-7 filed, then each word said on it by ann, a minute apart."""
    engine.apply(Event("board", "issue.created", T0, "WX-7", ANN, {"status": "todo", "title": "WX-7: login"},
                       id="b:created"), pol, led)
    for i, w in enumerate(words, 1):
        engine.apply(Event("board", "issue.comment", T0 + timedelta(minutes=i), "WX-7", ANN, {"text": w},
                           id=f"b:{i}"), pol, led)


def test_the_default_pack_lifts_a_hold_on_release_and_appetite_only(pol):
    assert pol.hold_lifted_by == ("release", "appetite")
    assert policy.lifts_hold(None) == ("release", "appetite")       # a caller with no rules reads the default pack's


@pytest.mark.parametrize("word", ["go", "ship", "draft"])
def test_a_go_a_ship_or_a_draft_after_a_hold_leaves_it_held(pol, word):
    led = SQLiteLedger()
    said(pol, led, "release", "hold", word)
    assert engine.held(["board:WX-7"], led, pol) == "ann"
    assert engine.held(["board:WX-7"], led) == "ann"                # the default pack's words, without rules


@pytest.mark.parametrize("word", ["release", "appetite 5"])
def test_a_release_or_an_appetite_after_a_hold_lifts_it(pol, word):
    led = SQLiteLedger()
    said(pol, led, "release", "hold", "go", word)
    assert engine.held(["board:WX-7"], led, pol) is None


def test_a_hold_after_the_lifting_word_stands_again(pol):
    led = SQLiteLedger()
    said(pol, led, "release", "hold", "release", "hold")
    assert engine.held(["board:WX-7"], led, pol) == "ann"


def test_the_merge_checks_reader_lets_a_go_lift_it(pol):
    """A `go` merges a change on hold, as the merge check said before (core.gate `also`); it starts nothing."""
    led = SQLiteLedger()
    said(pol, led, "release", "hold", "go")
    assert engine.held(["board:WX-7"], led, pol, also=("go",)) is None
    assert engine.held(["board:WX-7"], led, pol) == "ann"


def test_a_team_names_its_own_words_that_lift_a_hold(tmp_path):
    pol = rules(tmp_path, "hold:\n  lifted_by: [release, go]")
    assert pol.hold_lifted_by == ("release", "go")
    led = SQLiteLedger()
    said(pol, led, "release", "hold", "go")
    assert engine.held(["board:WX-7"], led, pol) is None


def test_a_file_without_the_block_takes_the_default_packs(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    life = d / "lifecycle.yml"
    text = life.read_text()
    start = text.index("hold:\n")
    life.write_text(text[:start] + text[text.index("\n\n", start) + 2:])
    assert "\nhold:\n" not in life.read_text()        # a row elsewhere may cite `hold.lifted_by` as its rule
    assert policy.load(d).hold_lifted_by == ("release", "appetite")


@pytest.mark.parametrize("block", ["hold:\n  lifted_by: [release, hold]", "hold:\n  lifted_by: []",
                                   "hold:\n  lifted_by: [resume]", "hold:\n  lifted: [release]"])
def test_a_hold_block_that_names_no_lifting_command_is_refused(tmp_path, block):
    with pytest.raises(policy.PolicyError, match=r"lifecycle.yml: `hold` takes `lifted_by`"):
        rules(tmp_path, block)
