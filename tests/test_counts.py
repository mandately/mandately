# SPDX-License-Identifier: BUSL-1.1
"""The menu's counts (/api/counts, cli/page.py `Screen.counted`), STK-4782: each a small read of its own through its
screen's helpers, on one read of the ledger the page keeps for them (cli/page.py `Page.counting`), never a stored
screen; so after a pass the watch reads no screen for them. Each screen's own test file holds its count equal to the
number the screen draws (tests/screens/test_<name>.py `test_the_menus_count_...`)."""
from __future__ import annotations

import contextlib
import datetime
import threading
import time

import pytest

from mandately.cli import inbox, page
from mandately.core import asks, needs_you, reads
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.policy import load
from stack_page import NOT_SCREENS, _history_pass, made_weeks, scenario, scenario_files  # noqa: F401 - fixtures
from test_signin import call, multica, sign_in  # noqa: F401 - fixtures


def _asked(keeper, monkeypatch) -> list[tuple[str, str]]:
    """Each screen the keeper is asked for from now, (how, its key): stored, served, read again or queued."""
    asked: list[tuple[str, str]] = []
    for name, at in (("stored", 1), ("screen", 1), ("refresh", 1), ("queue", 0)):
        real = getattr(keeper, name)

        def spy(*a, _name=name, _at=at, _real=real, **k):
            if a[_at] not in NOT_SCREENS:
                asked.append((_name, a[_at]))
            return _real(*a, **k)
        monkeypatch.setattr(keeper, name, spy)
    return asked


@pytest.mark.parametrize("scenario", ["Busy", "Rules on"], indirect=True)
def test_the_counts_read_no_stored_screen_and_queue_none_even_after_the_ledger_moved(scenario, monkeypatch):
    keeper = scenario.keeper
    keeper.settle()
    asked = _asked(keeper, monkeypatch)
    h = sign_in(scenario, "tok-ann")[0]
    status, _, first = call(scenario, "GET", "/api/counts", headers=h)
    assert status == 200 and first["failed"] == {}, first
    counted = {v for s in page.found() if s.counted for v in s.counted.__code__.co_consts
               if isinstance(v, str) and v.startswith("area:") and not v.endswith(":")}
    assert counted <= set(first["counts"]), counted - set(first["counts"])
    led = SQLiteLedger(scenario.ledger)
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        led.put(Row(id="board:WX-4782", kind="request", state="in_progress", opened=now, updated=now))
    finally:
        led.db.close()
    status, _, again = call(scenario, "GET", "/api/counts", headers=h)       # moved on by the feed
    assert status == 200 and again["failed"] == {}, again
    keeper.settle()
    assert asked == []                                                       # no screen, stored or read


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_the_counts_read_moves_on_by_the_feed_and_reads_the_ledger_whole_once(scenario, monkeypatch):
    """The page's read for the counts starts from the keeper's snapshot and then reads only what the feed names."""
    whole: list[int] = []
    real = reads.read
    monkeypatch.setattr(reads, "read", lambda *a, **k: (whole.append(1), real(*a, **k))[1])
    h = sign_in(scenario, "tok-ann")[0]
    for _ in range(3):
        assert call(scenario, "GET", "/api/counts", headers=h)[0] == 200
    led = SQLiteLedger(scenario.ledger)
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        led.put(Row(id="board:WX-4783", kind="request", state="in_progress", opened=now, updated=now))
    finally:
        led.db.close()
    assert call(scenario, "GET", "/api/counts", headers=h)[0] == 200
    assert len(whole) <= 1                                                   # the keeper's first read, at most


def test_the_counts_read_never_waits_on_the_keepers_lock(tmp_path):
    """The counts' read takes the keeper's snapshot without waiting on its lock, which a screen being read holds
    (`Keeper.moved_on`): as `advance` last left it, and read whole by the counts themselves before the keeper has
    one."""
    led = SQLiteLedger(tmp_path / "ledger.db")
    now = datetime.datetime.now(datetime.timezone.utc)
    led.put(Row(id="board:WX-1", kind="request", state="in_progress", opened=now, updated=now))
    reads.ensure(led)
    keeper = reads.Keeper()
    with _held(keeper):
        first = reads.Shared(led, seed=keeper, copies=False).begin()     # no snapshot yet: its own whole read
        assert first.get("board:WX-1") is not None and keeper.snap is None
    keeper.advance(led)
    led.put(Row(id="board:WX-2", kind="request", state="in_progress", opened=now, updated=now))
    with _held(keeper):
        seeded = reads.Shared(led, seed=keeper, copies=False).begin()    # as it stood, moved on by the feed
        assert seeded.snap._rows["board:WX-1"] is keeper.snap._rows["board:WX-1"]
        assert seeded.get("board:WX-2") is not None and seeded.snap.mark == reads.position(led)


@pytest.mark.parametrize("scenario", ["Busy"], indirect=True)
def test_the_counts_answer_while_a_screen_is_being_read(scenario):
    """Done when of STK-4782's review: the menu's counts never queue behind a screen's read (cli/page.py
    `Page.counting`), so they answer while the keeper's lock is held."""
    h = sign_in(scenario, "tok-ann")[0]
    assert call(scenario, "GET", "/api/overview", headers=h)[0] == 200
    with _held(scenario.keeper):
        start = time.monotonic()
        status, _, data = call(scenario, "GET", "/api/counts", headers=h)
        took = time.monotonic() - start
    assert status == 200 and data["failed"] == {}, data
    assert took < 10.0                                                       # held for 60 s: it never waited


def _inbox_count(srv) -> int | None:
    status, _, data = call(srv, "GET", "/api/counts", headers=sign_in(srv, "tok-ann")[0])
    assert status == 200 and data["failed"] == {}, data
    return data["counts"]["area:inbox"]


@pytest.mark.parametrize("scenario", ["Busy"], indirect=True)
def test_the_inbox_count_calls_no_inbox_read_once_a_pass_wrote_the_rows(scenario, monkeypatch):
    """STK-4878: once the watch's pass wrote whom each open row waits on (core.needs_you `keep`), the Inbox's count is one
    read of the rows: it calls neither the Inbox's own read (`data`) nor core.needs_you `found`."""
    _history_pass(scenario)
    drawn = call(scenario, "GET", "/api/inbox", headers=sign_in(scenario, "tok-ann")[0])[2]["counts"]["now"]

    def refused(*a, **k):
        raise AssertionError("the count read the Inbox")
    for module, name in ((inbox, "data"), (inbox, "said_on"), (needs_you, "found")):
        monkeypatch.setattr(module, name, refused)
    assert _inbox_count(scenario) == (drawn or None)


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_a_decision_in_the_pass_moves_the_inbox_count_on_the_next_ask(scenario):
    """An ask the pass raises for Ann is on her count the next time the page asks, once that pass ends."""
    _history_pass(scenario)
    before = _inbox_count(scenario) or 0
    pol, led = load(scenario.rules), SQLiteLedger(scenario.ledger)
    try:
        at = scenario.keeper.clock()
        ask = asks.Ask(ref="WX-4878", needs="go", who=[pol.person("ann@wexby.test")], what="WX-4878 waits for a go.",
                       why="Its review passed.", options=[("go", "it merges"), ("hold", "it stays held")],
                       recommended="go", if_no_answer="it waits.")
        asks.opened(ask, Event("board", "issue.comment", at, "WX-4878", Actor("mandately", "Mandately", "bot"), {},
                               id="board:gate-4878"), pol.rule("classes.C.merge"), "c-4878", at, led)
    finally:
        led.db.close()
    _history_pass(scenario)
    assert _inbox_count(scenario) == before + 1


@contextlib.contextmanager
def _held(keeper):
    """The keeper's lock held on another thread, as a move of its snapshot holds it, for up to 60 s."""
    held, done = threading.Event(), threading.Event()

    def hold() -> None:
        with keeper.lock:
            held.set()
            done.wait(60)
    t = threading.Thread(target=hold, daemon=True)
    t.start()
    assert held.wait(10)
    try:
        yield
    finally:
        done.set()
        t.join(10)
