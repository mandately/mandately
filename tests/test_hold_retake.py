"""A request held by its appetite takes its slot back once a word lifts the hold, and a `release` that lifts a hold is
no later phase's exit (STK-4171).

STK-3668 (an epic, 2026-11-24): its build passed its appetite of 60 at 09:49Z, Mandately held it, asked to cancel 6 runs
and moved it to backlog, and the request gave its slot up ("on hold by mandately"). At 10:47Z a person's `release` was
refused by the follow-ups phase's exit check: a `ship` said on a train that carried one of its items had ended its ship
phase, so `release` read as the follow-ups' exit. At 10:58Z `appetite 70` lifted the hold and its items were restored,
but the request never took its slot back: the admission rows read it as not released (A4), because the last `release`
or `hold` word on it was the appetite's hold, and the hold's lift was neither. The same on 2026-11-23 at 11:47Z, when
`appetite 5` lifted a send-back's hold and the same pass recorded "Not admitted (`skip`): A4: not released".

The control plane read a hold's lift as a release: an `unhold` from `release` or `appetite` on a held row is the
release its stamp needs (cp/rollback.py:22-35 `release_of`, cp/intake.py:1850-1852 and :1203 `unhold`)."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from fake_http import T0
from mandately.core import appetite, asks, dispatch, engine, phases, policy, roles, selection
from mandately.core.ledger import SQLiteLedger, Transition
from test_hold_tree import cancels, make_rules, reruns, restored, start
from test_outcomes import PLANNER, rules
from test_phase_exits import apply, epic, full, item, matrix, project, ran_before
from test_phases import at
from test_plan_dispatch import assigned, pass_, selecting, slot_moves


@pytest.fixture
def cut(tmp_path: Path) -> Path:
    """The default pack with the hold's reactions, appetites of 3 runs to plan and 3 to build, and a selection.yml
    whose admission rows let two requests hold a slot."""
    d = make_rules(tmp_path / ".mandately", cut={"plan": 3, "build": 3})
    selecting(d, {"wip": 2}, capacity=1)
    return d


def held_past_appetite(pol, reg):
    b, led = start(pol, reg)
    b.run("WX-31", "t-b1", "a-builder", done=True)
    b.run("WX-31", "t-b2", "a-builder")                 # the run past the build's appetite of 3
    assert pass_(pol, reg, b, led).held == ["WX-7: 4 of 3 to build"]
    pass_(pol, reg, b, led)
    assert cancels(b) == ["t-b2", "t-t1"] and b.issues["WX-7"]["status"] == "backlog"
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    assert led.get("board:WX-7").data["freed"]["wait"] == "on hold by mandately"
    return b, led


@pytest.mark.parametrize("word", ["appetite 5", "release"])
def test_stk_3668_a_request_freed_by_its_appetite_hold_takes_its_slot_back_once_a_word_lifts_it(cut, word):
    pol, reg = policy.load(cut), roles.load(cut)
    b, led = held_past_appetite(pol, reg)
    sent = len(assigned(b))
    b.say("WX-7", word)
    pass_(pol, reg, b, led)
    assert len(restored(led)) == 1 and b.issues["WX-31"]["status"] == "in_progress"
    assert engine.held(["board:WX-7"], led, pol) is None
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed", "retake"]
    row = led.get("board:WX-7")
    assert dispatch.holds_slot(row, led) and "freed" not in row.data
    pass_(pol, reg, b, led)
    # its next item goes to its role's agent, and the runs the hold cancelled start again, with no person (STK-4262)
    assert sorted(k for k, _, _ in assigned(b)[sent:]) == ["WX-33"]
    assert reruns(b) == [("WX-31", "t-b2"), ("WX-32", "t-t1")]


def test_the_lift_reads_as_a_release_only_after_a_hold(cut):
    """`worded`: the appetite's hold reads as held, the `appetite` that lifts it as a release, and a person's `hold`
    after the lift as held again."""
    pol = policy.load(cut)
    b, led = held_past_appetite(pol, roles.load(cut))
    now = T0 + timedelta(minutes=b.clock + 1)
    assert selection.worded("board:WX-7", now, led, pol) == "held"
    b.say("WX-7", "appetite 5")
    pass_(pol, roles.load(cut), b, led)
    now = T0 + timedelta(minutes=b.clock + 1)
    assert selection.worded("board:WX-7", now, led, pol) == "released"
    b.say("WX-7", "hold")
    pass_(pol, roles.load(cut), b, led)
    assert selection.worded("board:WX-7", T0 + timedelta(minutes=b.clock + 1), led, pol) == "held"


# --- a `release` that lifts a hold ends no later phase ----------------------------------------------------------------
def shipped_epic(pol, led):
    """APP-1, an epic of APP-2 and APP-3, released with a full matrix, both items done and past its ship: it is in its
    follow-ups. STK-3668 read so with its items open, once a `ship` said on a train ended its ship phase; a `ship` ends
    an epic's ship only once its items closed (STK-4188, tests/test_phases.py)."""
    ran_before(led)
    project(led)
    epic(pol, led)
    item(pol, led, "APP-2")
    item(pol, led, "APP-3")
    matrix(pol, led, full("APP-2", "APP-3"))
    assert apply(pol, led, "issue.comment", 1, "APP-1", text="release").verdict == "proceed"
    for key in ("APP-2", "APP-3"):
        apply(pol, led, "issue.status", 1.5, key, PLANNER, **{"from": "todo", "to": "done"})
    assert apply(pol, led, "issue.comment", 2, "APP-1", text="ship").verdict == "proceed"
    assert phases.where(led.get("board:APP-1"), pol, led).now == "follow_ups"


def appetite_hold(pol, led, h: float) -> None:
    """Mandately holds APP-1 for its appetite, as core.appetite `hold` records it."""
    row = led.get("board:APP-1")
    led.record(Transition(row.id, at(h), row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                          event=f"{appetite.HOLD}APP-1@{at(h).isoformat()}", verdict="proceed", rule=engine.HOLD,
                          reason="Held at 61 of 60 agent runs to build.", data={engine.HELD_BY: appetite.HOLDER}))


@pytest.mark.parametrize("hold", ["a person's", "the appetite's"])
def test_stk_3668_a_release_that_lifts_a_hold_is_taken_and_ends_no_later_phase(tmp_path, hold):
    pol, led = policy.load(rules(tmp_path)), SQLiteLedger()
    shipped_epic(pol, led)
    if hold == "a person's":
        assert apply(pol, led, "issue.comment", 3, "APP-1", text="hold").verdict == "proceed"
    else:
        appetite_hold(pol, led, 3)
    assert engine.held(["board:APP-1"], led, pol) is not None
    assert phases.held(led.get("board:APP-1"), "release", pol, led) is None
    t = apply(pol, led, "issue.comment", 4, "APP-1", text="release")
    assert t.verdict == "proceed", t.reason
    assert engine.held(["board:APP-1"], led, pol) is None
    assert phases.where(led.get("board:APP-1"), pol, led).now == "follow_ups"   # it lifted the hold, and ended nothing
    t = apply(pol, led, "issue.comment", 5, "APP-1", text="release")            # a `release` with no hold on it
    assert t.verdict == "refuse" and t.reason.startswith("`release` refused: APP-1's follow ups phase does not end")


def test_a_release_that_lifts_a_hold_before_the_first_release_still_ends_the_first_phase(tmp_path):
    """A hold on an epic not yet released: its `release` both lifts the hold and releases it, so the shape's rows read
    it, and it ends the shape once they say `end`."""
    pol, led = policy.load(rules(tmp_path)), SQLiteLedger()
    ran_before(led)
    project(led)
    epic(pol, led)
    item(pol, led, "APP-2")
    item(pol, led, "APP-3")
    assert apply(pol, led, "issue.comment", 0.6, "APP-1", text="hold").verdict == "proceed"
    assert apply(pol, led, "issue.comment", 1, "APP-1", text="release").verdict == "refuse"     # no matrix yet
    matrix(pol, led, full("APP-2", "APP-3"), h=1.5)
    assert apply(pol, led, "issue.comment", 2, "APP-1", text="release").verdict == "proceed"
    assert phases.where(led.get("board:APP-1"), pol, led).now == "plan"
