"""Work whose recorded wait still stands has nothing to do yet, so nothing calls a person to it: one gate (core.waits
`stands`) holds the findings that say work stands still (core.health WAITED) and the Inbox (core.needs_you
`off_needs`). STK-6222's items were all closed but one step two weeks away, with its wait on that step recorded:
`finished_open` read no wait and went to the owner, and the Inbox listed STK-6222 because the wait's words named him.

Every kind of finding is in WAITED or, with why, in SPEAKS here, so a new kind says which it is. Every name and time
here is made up for the test."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.core import health, intake, needs_you, waits
from mandately.core.ledger import Row
from test_afterlift import CONDUCTOR
from test_clears_by import ENDS, NOW, PACK, found, late, move, start
from test_clears_by_asks import held_admissions
from test_clears_by_flow import finished_open, machine_held
from test_clears_by_waits import blocked_unasked, cracks, said, unclear
from test_heals import issue
from test_intake import ANN, mins

CASES = {"late": late, "held_admissions": held_admissions, "finished_open": finished_open, "cracks": cracks,
         "machine_held": machine_held, "unclear": unclear, "blocked_unasked": blocked_unasked}
# The kinds that speak of work whatever it waits on, by why
SPEAKS = {
    "a fault of a run, a word, a wake or a landing, which no wait explains": (
        "failed_runs", "unstarted", "loops", "word_runs", "refused", "idle_wakes", "unfound_passes", "untaken_words",
        "unpushed_lands", "failed_steps"),
    "an ask, a step or an assignment, which is a person's own piece and not the work that waits for it": (
        "repeated_asks", "unposted_asks", "asked_again", "ask_issues", "stale_asks", "stale_steps", "strays"),
    "the family's waits, each read in turn (`_named_wait`): a request's own wait never hides an idle item under it": (
        "slots",),
    "the waits themselves: one that never ends, or a date that holds nothing": ("stuck", "dated_after"),
    "how the work was filed or closed, wrong whether it waits or not": ("unreleased_work", "twins", "standing_closed"),
    "code that is merged or built already, not work still to do": (
        "alone_unshipped", "after_failed", "unverdicted", "ci_unstarted", "held_merges"),
    "no work of the board: an agent, a job, a project, a rule, a seat, a box or the stack": (
        "failed_jobs", "said", "idle_with_work", "agents_differ", "stuck_projects", "ended_rules", "untriaged",
        "alerts", "over_cap", "unpushed_notices", "proposals", "watch", "failing_passes", "unconnected", "slow_pass",
        "broken_chain", "push_missed", "stack", "isolation", "runner", "boxes", "box_setup", "orphan_boxes", "main",
        "orphan_pulls", "dirty_checkout", "steward_canary", "seats", *health.LEVERS)}


def test_every_kind_of_finding_passes_by_waiting_work_or_says_why_it_does_not():
    speaks = [k for kinds in SPEAKS.values() for k in kinds]
    assert len(speaks) == len(set(speaks)) and not set(speaks) & set(health.WAITED)
    assert {*speaks, *health.WAITED} == set(health.KINDS)       # a new kind goes in WAITED, or in SPEAKS with why
    assert set(CASES) == set(health.WAITED)                     # and one in WAITED is proven below
    rows = [r for r in PACK.heals if set(r.kinds) & set(health.WAITED) and r.name != "other_kinds"]
    assert {k for r in rows for k in r.kinds} == set(health.WAITED)         # the `heal` tool takes a `wait` on each
    assert [r.name for r in rows if "wait" not in r.clears_by] == []


@pytest.mark.parametrize("kind", health.WAITED)
def test_a_wait_that_stands_keeps_work_out_of_each_finding_that_says_it_stands_still(tmp_path, kind):
    c = CASES[kind](tmp_path, "wait")
    assert c.subject in found(c)
    c.board.set_metadata(c.subject.removeprefix("board:"), {"waiting_on": f"closed {ENDS}: to land"})
    assert c.subject not in found(c)
    c.board.set_metadata(c.subject.removeprefix("board:"), {"waiting_on": "the carrier's price list"})
    assert c.subject in found(c)                                # words alone hold nothing (STK-6056)


def last_step(tmp_path):
    """WX-30, a request whose one item is done, kept open by Ann's step WX-32, which starts in twelve days; its wait on
    that step names her."""
    c = finished_open(tmp_path, "wait")
    c.led.put(Row(id="board:WX-32", kind="step", state="todo", opened=mins(NOW - 300), updated=mins(NOW - 300),
                  refs=["board:WX-30"], data={"request": "WX-30", "person": ANN, "reply": "done",
                                              "metadata": {"start_date": (mins(NOW) + timedelta(days=12)).date().isoformat()}}))
    c.board.set_metadata("WX-30", {"more_lands": "", "waiting_on": "closed WX-32: the 14-day read (Ann), then the close"})
    return c


def inbox(c, n: float = NOW) -> dict[str, str]:
    return {i["issue"]: i["kind"] for i in needs_you.found(c.pol, c.led, c.pol.person(ANN), mins(n)).now}


def test_finished_work_that_waits_on_a_later_step_is_in_no_finding_and_no_inbox_until_the_wait_ends(tmp_path):
    c = last_step(tmp_path)
    assert c.subject not in found(c) and "WX-30" not in inbox(c)
    step = c.led.get("board:WX-32")
    step.state, step.closed, step.outcome, step.updated = "done", mins(NOW + 1), "done", mins(NOW + 1)
    c.led.put(step)
    c.board.set_metadata("WX-30", {"more_lands": "the docs change lands later"})
    assert c.subject in found(c, NOW + 200)                     # the wait ended, and something still holds its close


def test_a_wait_on_an_issue_nobody_filed_or_on_words_alone_stays_in_sight(tmp_path):
    c = last_step(tmp_path)
    for says in ("closed WX-3200: Ann's read", "Ann: which carrier we use"):
        c.board.set_metadata("WX-30", {"waiting_on": says, "more_lands": "the docs change lands later"})
        assert c.subject in found(c) and inbox(c)["WX-30"] == "waits", says


def test_the_inbox_lists_the_ask_or_step_a_wait_names_and_never_the_work_that_waits(tmp_path):
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-1", metadata={"waiting_on": "closed WX-2: Ann's eight captures"})
    led.put(Row(id="board:WX-2", kind="step", state="todo", opened=mins(0), updated=mins(0), refs=["board:WX-1"],
                data={"request": "WX-1", "person": ANN, "reply": "done", "metadata": {}}))
    issue(led, "WX-3", metadata={"waiting_on": "2026-12-01: Ann reads the numbers"})
    now = needs_you.found(pol, led, pol.person(ANN), mins(NOW)).now
    assert [(i["kind"], i["issue"]) for i in now] == [("step", "WX-2")]
    later = needs_you.found(pol, led, pol.person(ANN), mins(NOW) + timedelta(days=30)).now
    assert ("waits", "WX-3") in [(i["kind"], i["issue"]) for i in later]        # its day came: it is hers


def test_work_that_waits_for_a_new_release_of_its_own_is_a_release_in_the_inbox(tmp_path):
    """STK-5208: opened again in backlog with its first round's release on its row, it waited five days for a new one,
    and no Inbox listed it, since the old release still counted."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-5", state="backlog", metadata={}, route={"kind": "request", "start": "release", "holders": [ANN]})
    said(led, "WX-5", 10, ANN, rule="command.release", verdict="proceed")
    assert intake.released(led.get("board:WX-5"), pol, led)
    board.set_metadata("WX-5", {"waiting_on": "released WX-5: opened again, it waits for a person's release"})
    row = led.get("board:WX-5")
    assert waits.own_release(row, pol, led)
    assert [(i["kind"], i["issue"]) for i in needs_you.found(pol, led, pol.person(ANN), mins(NOW)).now] == [
        ("release", "WX-5")]
    said(led, "WX-5", NOW + 5, ANN, rule="command.release", verdict="proceed")
    assert not waits.own_release(row, pol, led) and waits.stands(row, pol, led, "") is None
    assert needs_you.found(pol, led, pol.person(ANN), mins(NOW + 6)).now == []
