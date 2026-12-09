"""Needs you on the rows (core.needs_you, STK-4878): the pass writes on each open row whom it waits on, and the Inbox's count
is one read of them, equal to what the Inbox draws for each person."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.cli import inbox
from mandately.core import asks, needs_you, passes, reads, steps, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from conftest import FakeBoard
from test_reads import CARA, INBOX_STEPS, OWNER, PINNED, RELEASER, make_inbox

CONTROL = "WX-999"
PEOPLE = (OWNER.id, RELEASER.id, CARA.id)


def _drawn(pol, led, person, now) -> int:
    found = inbox.data(pol, led, person=pol.person(person), control_issue=CONTROL, now=now)
    return len(inbox.said_on(found, pol, led, pol.person(person), now)["now"])


@pytest.mark.parametrize("scenario", INBOX_STEPS)
def test_the_count_from_the_rows_is_what_the_inbox_draws_for_each_person(tmp_path, scenario):
    led = SQLiteLedger(tmp_path / "ledger.db")
    pol, at = make_inbox(tmp_path, led, scenario, PINNED)
    assert needs_you.count(pol, led, pol.person(OWNER.id), at) is None             # no pass wrote the rows yet
    needs_you.keep(pol, led, at, CONTROL)
    for person in PEOPLE:
        assert needs_you.count(pol, led, pol.person(person), at) == _drawn(pol, led, person, at), person


def test_the_pass_writes_a_row_only_where_whom_it_waits_on_changed(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    pol, at = make_inbox(tmp_path, led, INBOX_STEPS[0], PINNED)
    reads.ensure(led)
    first = needs_you.keep(pol, led, at, CONTROL)
    assert first > 0 and led.get("board:WX-740").data[needs_you.FIELD] == {pol.person(OWNER.id): ["step"]}
    mark = reads.position(led)
    assert needs_you.keep(pol, led, at, CONTROL) == 0 and reads.position(led) == mark   # the feed did not move
    ask = asks.Ask(ref="WX-701", needs="go", who=[CARA.id], what="WX-701 waits for a go.", why="Its review passed.",
                   options=[("go", "it merges"), ("hold", "it stays held")], recommended="go",
                   if_no_answer="it waits.")
    asks.opened(ask, Event("board", "issue.comment", at, "WX-701", Actor("mandately", "Mandately", "bot"), {},
                           id="board:gate-701"), pol.rule("classes.C.merge"), "c-701", at, led)
    cara = pol.person(CARA.id)
    before = needs_you.count(pol, led, cara, at)
    assert needs_you.keep(pol, led, at + timedelta(minutes=1), CONTROL) >= 1    # the new ask, and only what moved
    assert needs_you.count(pol, led, cara, at) == before + 1 == _drawn(pol, led, CARA.id, at)


def test_a_step_set_to_not_now_leaves_the_count_at_once_without_a_pass(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    pol, at = make_inbox(tmp_path, led, INBOX_STEPS[0], PINNED)
    needs_you.keep(pol, led, at, CONTROL)
    ann = pol.person(OWNER.id)
    before = needs_you.count(pol, led, ann, at)
    steps.not_now(pol, led, "WX-740", OWNER.id, OWNER.name, steps.LATER_HOURS[0], at)
    assert needs_you.count(pol, led, ann, at) == before - 1 == _drawn(pol, led, OWNER.id, at)
    back = at + timedelta(hours=steps.LATER_HOURS[0], minutes=1)
    assert needs_you.count(pol, led, ann, back) == before                       # back once its time has come


def test_a_keep_that_fails_never_stops_the_pass_or_loses_its_record(tmp_path, monkeypatch):
    led = SQLiteLedger(tmp_path / "ledger.db")
    pol, at = make_inbox(tmp_path, led, INBOX_STEPS[0], PINNED)

    def broken(*args):
        raise RuntimeError("a row went away")
    monkeypatch.setattr(needs_you, "keep", broken)
    res = watch.run_once(pol, led, FakeBoard(), start=at - timedelta(minutes=5), now=at,
                         control_issue=CONTROL)
    assert "whom each open row waits on was not kept: a row went away" in res.unfiled
    assert res.steps and res.steps == passes.last(led)                          # the pass ended with its record
    assert led.cursor("watch:board") == at                                     # and the cursors moved
