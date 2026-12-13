# SPDX-License-Identifier: BUSL-1.1
"""Live updates by screen (STK-5469, build 2 of STK-5450): the push names what a move of the ledger changed, so an open
screen whose reads nothing touched reads nothing, a change it reads reaches it at once, a page that comes back catches up
from its last version, and a slow screen holds no other's read. On the stack's page over a made week (the Rules on
scenario, tests/stack_page.py), signed in as Ann, the owner, with the Inbox open: the reads its page makes (the screen's,
the rules forming's and the shell's: ui/src/screens/inbox, ui/src/shell/Shell.tsx)."""
from __future__ import annotations

import http.client
import json
import threading
import time
from datetime import timedelta

import pytest

from mandately.cli import reports as reports_cli
from mandately.core import asks
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from stack_page import MADE, made_weeks, scenario, scenario_files  # noqa: F401 - fixtures
from test_signin import call, multica, sign_in  # noqa: F401 - fixtures

INBOX = {"/api/inbox", "/api/forming", "/api/watch", "/api/words", "/api/state"}   # and /api/counts, pushed
HOUR = 80                       # passes in an hour on a working team's stack: 61 to 105 (STK-5450)
# what a pass that moved nothing an Inbox shows writes: the watch's own marks, and the clocks (core.reads `BEATS`)
NOT_READ = ("pass:slow", "found:WX-3", "push:board", "board-read:WX-9", "candidate:WX-4", "landed:WX-2")
CLOCKS = ("beat:scheduler", "idle:now", "schedule:rerun", "step:taken:WX-3")


class Stream:
    """GET /api/events, its lines read in a thread as they come."""

    def __init__(self, srv, headers: dict, since: str | None = None):
        port = srv.server_address[1]
        self.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        self.conn.request("GET", "/api/events" + (f"?since={since}" if since else ""),
                          headers={"Host": f"127.0.0.1:{port}", **headers})
        self.answer, self.lines = self.conn.getresponse(), []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            for line in self.answer.fp:
                if line.startswith(b"data: "):
                    self.lines.append((time.monotonic(), json.loads(line[6:])))
        except (OSError, ValueError):
            return

    def until(self, test, timeout: float = 20.0) -> tuple[float, dict]:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            found = next(((t, x) for t, x in self.lines if test(x)), None)
            if found:
                return found
            time.sleep(0.01)
        raise AssertionError(f"no such line in {[x for _, x in self.lines]}")

    def close(self):
        self.conn.close()


def _marks(srv, *names: str) -> None:
    led = SQLiteLedger(srv.ledger)
    try:
        for name in names:
            led.set_mark(name, str(time.perf_counter_ns()))
    finally:
        led.db.close()


def _ask(srv, n: int) -> None:
    """A new ask for Ann's go on WX-3, as the watch's pass records it."""
    led = SQLiteLedger(srv.ledger)
    try:
        at = MADE - timedelta(minutes=5)
        go = asks.Ask(ref="WX-3", needs="go", who=["ann@wexby.test"], what=f"WX-3's change {n} merges when you say go.",
                      why="The review passed.", options=[("go", "it merges"), ("hold", "it stays held")],
                      recommended="go", if_no_answer="it waits.")
        raised = Event("board", "issue.comment", at, "WX-3", Actor("mandately", "Mandately", "bot"), {},
                       id=f"board:gate-3-{n}")
        asks.opened(go, raised, "classes.yml classes.C.merge", f"c-3-{n}", at, led)
    finally:
        led.db.close()


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_an_open_inbox_reads_nothing_through_an_hour_of_passes_then_shows_a_new_ask_within_2_s(scenario, monkeypatch):
    srv = scenario
    h = sign_in(srv, "tok-ann")[0]
    status, _, before = call(srv, "GET", "/api/inbox", headers=h)
    assert status == 200
    srv.passed()                                        # the page's snapshot, as it starts
    s = Stream(srv, h)
    _, opened = s.until(lambda x: x.get("open"))
    assert INBOX <= set(opened["declared"])             # so a move names each, and no `moved` reads it again
    for n in range(HOUR):
        _marks(srv, NOT_READ[n % len(NOT_READ)], *CLOCKS)
        srv.passed()
    s.until(lambda x: x.get("version", "").endswith(f".{int(opened['version'].split('.')[1]) + HOUR}"))
    pushed = [x for _, x in s.lines if "version" in x and not x.get("open")]
    assert pushed and not [x for x in pushed if INBOX & set(x["reads"]) or x["issues"] or x.get("all")]

    _ask(srv, 1)                                        # a pass that raised an ask for Ann's go
    began = time.monotonic()
    srv.passed()
    # only WX-3's rows moved: the line names its items alone (STK-5472), which the page reads and patches into the list
    at, line = s.until(lambda x: "/api/inbox?WX-3" in x.get("reads", ()))
    status, _, after = call(srv, "GET", "/api/inbox?issue=WX-3", headers=h)     # what the page reads at once on it
    took = time.monotonic() - began
    assert line["issues"] == ["WX-3"] and "/api/issue?WX-3" in line["reads"] and status == 200 and took < 2.0, took
    assert "/api/inbox" not in line["reads"] and {i["issue"] for i in after["now"]} == {"WX-3"}
    shown = {(i["issue"], i["kind"]) for i in after["now"]} - {(i["issue"], i["kind"]) for i in before["now"]}
    assert shown == {("WX-3", "go")}, after["now"]                    # the new ask, waiting for Ann's go
    assert after["counts"] == call(srv, "GET", "/api/inbox", headers=h)[2]["counts"]     # the counts, whole
    s.close()

    _ask(srv, 2)                                        # missed while the page was away
    srv.passed()
    back = Stream(srv, h, since=line["version"])
    _, opened = back.until(lambda x: x.get("open"))
    assert "/api/inbox?WX-3" in opened["reads"] and opened["issues"] == ["WX-3"] and not opened.get("all")
    assert "/api/inbox" in opened["rows"]                # the lists the page patches by an issue's items
    back.close()


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_a_move_between_the_pages_first_reads_and_its_push_is_named_on_its_open_line(scenario):
    """STK-5472, carried from STK-5469: a page's first reads come after the version its session gave (/api/session
    `version`), and its push starts from that version, so a move recorded after those reads and before the stream
    takes its version is named on the open line, and the page reads it again (ui/src/lib/events.ts). A stream that
    starts from no version names nothing on its open line: the gap the version closes."""
    srv = scenario
    h = sign_in(srv, "tok-ann")[0]
    srv.passed()
    version = call(srv, "GET", "/api/session", headers=h)[2]["version"]
    before = call(srv, "GET", "/api/inbox", headers=h)[2]      # the page's first read
    _ask(srv, 1)                                        # a move lands before the push opens
    srv.passed()
    blind = Stream(srv, h)
    _, opened = blind.until(lambda x: x.get("open"))
    assert not opened.get("reads")                      # from no version: the move is in its version, named by no line
    blind.close()
    s = Stream(srv, h, since=version)
    _, opened = s.until(lambda x: x.get("open"))
    assert "/api/inbox?WX-3" in opened["reads"] and opened["issues"] == ["WX-3"] and not opened.get("all")
    s.close()
    after = call(srv, "GET", "/api/inbox?issue=WX-3", headers=h)[2]["now"]
    assert {(i["issue"], i["kind"]) for i in after} - {(i["issue"], i["kind"]) for i in before["now"]} == {("WX-3", "go")}


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_a_slow_reports_build_holds_no_inbox_read(scenario, monkeypatch):
    """One lock for each screen (core.reads `Keeper._held`): Reports building for seconds holds the Inbox's read
    nowhere (STK-5450: a 9 s Reports held the Inbox's 0.3 s)."""
    srv = scenario
    h = sign_in(srv, "tok-ann")[0]
    real, reading = reports_cli.part, threading.Event()

    def slow(*a, **k):
        reading.set()
        time.sleep(4.0)
        return real(*a, **k)
    monkeypatch.setattr(reports_cli, "part", slow)
    _marks(srv, "slow:round")                           # every stored read behind the ledger: each is built
    t = threading.Thread(target=call, args=(srv, "GET", "/api/reports"), kwargs={"headers": h})
    t.start()
    assert reading.wait(30)
    began = time.monotonic()
    status, _, inbox = call(srv, "GET", "/api/inbox", headers=h)
    assert status == 200 and time.monotonic() - began < 2.0 and t.is_alive()
    t.join(30)


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_a_part_built_behind_for_a_chosen_week_is_named_by_its_route_once_kept(scenario):
    """Reports' outcome lines for a week the picker chose are built behind the page (cli/reports.py `BEHIND`) and kept
    under `<route>|<week>|<slice>`: once kept, the push names their route (cli/admin.py `route_of`, STK-5473), so the
    page reads them in place of its grey shape."""
    srv = scenario
    h = sign_in(srv, "tok-ann")[0]
    s = Stream(srv, h)
    try:
        s.until(lambda x: x.get("open"))
        week = reports_cli.iso(srv.keeper.clock() - timedelta(days=7))
        assert call(srv, "GET", f"/api/reports-outcomes?week={week}", headers=h)[2]["as_of"] is None    # built behind
        _, line = s.until(lambda x: not x.get("open") and "/api/reports-outcomes" in (x.get("reads") or []))
        assert not [r for r in line["reads"] if "|" in r], line["reads"]       # its route, never the key it is kept by
        assert call(srv, "GET", f"/api/reports-outcomes?week={week}", headers=h)[2]["outcomes"]["scopes"]
    finally:
        s.close()
