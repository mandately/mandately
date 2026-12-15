"""An `agents_differ` heal that holds (STK-5798): in the 14 days to 2026-12-15 its finding came back 11 times within a
day of the push that cleared it, and none was that push undone. Each spell began when another change to an agent file
merged on main, and `agents_differ` did not say which difference it found, so core.metrics `heal_holds` read each newer
merge as the push before come back. Its `what` (core.health WHAT) is now the reading's key, the `name@version` of each
file not at the version last pushed (core.reactions `_differs`), as `stale_waits` says its wait's words (STK-5803).

Through `watch.run_once` on test_agents_ask.py's team and board, which reads the agents as Multica's connection does and
keeps the findings in each pass. Every name and time here is made up for the test."""
from __future__ import annotations

from datetime import timedelta

from mandately.core import health, metrics, reactions, repeats
from test_agents_ask import NEW, a_pass, at, case, pol_with, pushed
from test_upkeep import healed

RID = health.finding_id("agents_differ", "")
LATER = {"Conductor": "You are Conductor. Plans come first.\n"}     # a second change, to one file


def holds(led) -> tuple[list[tuple[str, str]], list[str]]:
    """Each heal's row and how it held, a day after the last pass, and each spell's `what`."""
    found = {RID: [s for got in repeats.spells(led, None, ids=[RID]).values() for s in got]}
    return [h[1:] for h in metrics.heal_holds(found, timedelta(hours=24), at(60 * 48))], [s.what for s in found[RID]]


def merged_and_pushed(tmp_path, led, board, texts: dict[str, str], n: float):
    """`texts` merge on main at minute `n`; the watch's pass finds the agents differ, the heal pushes them a minute on
    (`mand agents push`, as the ledger keeps it) and the next pass finds them alike. Returns the rules after the merge."""
    pol = pol_with(tmp_path, texts)
    a_pass(pol, led, board, n)
    assert led.get(RID).closed is None
    healed(led, "", at(n + 1), "agents_differ", kind="agents_differ")
    board.live.update(texts)
    pushed(led, texts, n + 2)
    a_pass(pol, led, board, n + 3)
    assert led.get(RID).closed is not None
    return pol


def test_a_newer_merge_after_a_push_is_a_new_difference_and_the_push_held(tmp_path):
    """Seven files merge and the push clears them; an hour on another change to one file merges, and the agents differ
    again: the same finding row's next spell, within a day, on another key. The push held."""
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True)
    merged_and_pushed(tmp_path, led, board, NEW, 1)
    merged_and_pushed(tmp_path, led, board, LATER, 60)
    got, what = holds(led)
    assert got == [("agents_differ", "held"), ("agents_differ", "held")]
    assert len(what) == 2 and all(what) and what[0] != what[1]
    assert what[1].startswith("Conductor@") and " " not in what[1]           # only the file the second change touched


def test_the_same_difference_found_again_after_its_heal_is_the_heal_come_back(tmp_path):
    """The agents differ, a heal clears the reading without pushing anything (as `look again` drops the mark), and the
    next read of the board finds the same files at the same versions differ: the same key within a day, back."""
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW)
    a_pass(pol, led, board, 1)
    healed(led, "", at(2), "agents_differ", kind="agents_differ")
    led.set_mark(reactions.DIFFER, None)
    a_pass(pol, led, board, 3)                          # the mark is read again in the same pass: still there
    assert led.get(RID).closed is None
    led.set_mark(reactions.DIFFER, None)
    health.keep(pol, led, at(4))                        # a pass that does not read the board: found no more
    assert led.get(RID).closed is not None
    a_pass(pol, led, board, 5)                          # the next pass reads the board: nothing was pushed
    got, what = holds(led)
    assert got == [("agents_differ", "back")] and len(what) == 2 and what[0] == what[1] != ""


def test_a_spell_kept_before_the_finding_said_its_key_counts_back(tmp_path):
    """A spell recorded with no `what`, as every spell before STK-5798 was, is read as before: back."""
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True)
    merged_and_pushed(tmp_path, led, board, NEW, 1)
    led.db.execute("UPDATE transitions SET data = '{}' WHERE row_id = ? AND rule = ?", (RID, health.SEEN))
    led.db.commit()
    merged_and_pushed(tmp_path, led, board, LATER, 60)
    assert holds(led)[0] == [("agents_differ", "back"), ("agents_differ", "held")]
