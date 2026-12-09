# SPDX-License-Identifier: BUSL-1.1
"""The page never takes the ledger's connections from the watch (STK-4708): a stream ends once its reader has gone,
the menu's counts are read once for every stream of a person, and the page's reads hold at most its cap of ledger
connections, which the watch's pass and its word that the pass moved the ledger never wait on. After a pass nothing
reads a screen (STK-4782)."""
from __future__ import annotations

import socket
import threading
import time

import pytest

from mandately.cli import admin as admin_cli, events as events_cli, page
from mandately.core.ledger import SQLiteLedger
from test_signin import ENV, multica, repo, sign_in  # noqa: F401


class Counted(SQLiteLedger):
    """The watch's ledger, counting what the page opens through its factory: open now, the most at once, every open."""
    lock = threading.Lock()
    live = most = opens = 0

    def __init__(self, path):
        super().__init__(path)
        with Counted.lock:
            Counted.live += 1
            Counted.opens += 1
            Counted.most = max(Counted.most, Counted.live)

    def close(self) -> None:
        self.db.close()
        with Counted.lock:
            Counted.live -= 1

    @classmethod
    def reset(cls) -> None:
        with cls.lock:
            cls.most, cls.opens = cls.live, 0


@pytest.fixture
def counted_stack(repo, tmp_path, multica, monkeypatch):  # noqa: F811
    """The stack's page as the `stack` fixture serves it, on a ledger that counts its connections, with a cap of 3."""
    monkeypatch.setattr(events_cli, "BEAT", 0.3)
    monkeypatch.setattr(page, "READS", 3)
    Counted.live = Counted.most = Counted.opens = 0
    state = tmp_path / "state"
    state.mkdir()
    env = {**ENV, "MULTICA_SERVER_URL": multica.url}
    srv = admin_cli.serve_team(repo, state / "ui-rules", "127.0.0.1:0", env, announce=lambda _: None,
                               ledger=lambda: Counted(state / "ledger.db"))
    srv.ledger_path = state / "ledger.db"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _open(srv, headers: dict) -> socket.socket:
    """GET /api/events on a socket of its own, read up to its open line."""
    port = srv.server_address[1]
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    head = "".join(f"{k}: {v}\r\n" for k, v in {"Host": f"127.0.0.1:{port}", **headers}.items())
    s.sendall(f"GET /api/events HTTP/1.1\r\n{head}\r\n".encode())
    _until(s, b'"open":true')
    return s


def _until(s: socket.socket, mark: bytes, timeout: float = 10.0) -> bytes:
    got, end = b"", time.monotonic() + timeout
    while mark not in got and time.monotonic() < end:
        chunk = s.recv(65536)
        if not chunk:
            break
        got += chunk
    assert mark in got, got[-300:]
    return got


def test_a_socket_whose_reader_half_closed_reads_as_gone_and_a_quiet_one_does_not():
    a, b = socket.socketpair()
    try:
        assert events_cli.reader_gone(b) is False             # a reader that sends nothing is still there
        a.sendall(b"x")
        assert events_cli.reader_gone(b) is False             # one that sent something is too
        b.recv(1)
        a.shutdown(socket.SHUT_WR)                            # what a proxy passes on when the page's tab closes
        assert events_cli.reader_gone(b) is True
    finally:
        a.close()
        b.close()


def test_a_stream_ends_at_its_next_beat_once_its_reader_half_closes(counted_stack):
    h, _ = sign_in(counted_stack, "tok-ann")
    s = _open(counted_stack, h)
    s.shutdown(socket.SHUT_WR)                  # the reader leaves as docker-proxy says it: a half-close
    end = time.monotonic() + 3.0                # a beat is 0.3 s here: the page's side closes well within this
    closed = False
    while time.monotonic() < end:
        try:
            if s.recv(65536) == b"":
                closed = True
                break
        except socket.timeout:
            break
    s.close()
    assert closed, "the page kept a stream whose reader had gone"


def test_three_hundred_streams_and_a_pass_hold_the_pages_cap_and_one_read_of_the_counts(counted_stack):
    h, _ = sign_in(counted_stack, "tok-ann")
    assert counted_stack.cap.n == 3
    socks = [_open(counted_stack, h) for _ in range(300)]
    counted_stack.keeper.settle()
    Counted.reset()
    counted_stack.passed()                                    # a pass: every stream wakes on the ledger's move
    for s in socks:
        _until(s, b'"moved"')                                 # and every stream is told
    seen, end = -1, time.monotonic() + 60.0                   # then reads its counts: wait until the opens settle
    while seen != Counted.opens and time.monotonic() < end:
        seen = Counted.opens
        counted_stack.keeper.settle()
        time.sleep(1.0)
    # the cap's 3, the queue's one re-read and the pass's word: never one a stream
    assert Counted.most <= counted_stack.cap.n + 2, Counted.most
    assert Counted.opens <= 30, Counted.opens                 # a read of the counts, not 300
    for s in socks:
        s.close()
    end = time.monotonic() + 5.0
    while Counted.live and time.monotonic() < end:
        time.sleep(0.05)
    assert Counted.live == 0


def test_a_read_past_the_cap_waits_for_a_free_one_and_is_answered():
    cap, held, order = page.Cap(1, wait=5.0), threading.Event(), []

    def first():
        with cap.reads(), cap.slot():
            order.append("first in")
            with cap.slot():                     # a read nested in a read uses its slot: no wait on itself
                held.set()
                time.sleep(0.3)
            order.append("first out")

    def second():
        held.wait(5)
        with cap.reads(), cap.slot():
            order.append("second in")
    threads = [threading.Thread(target=first), threading.Thread(target=second)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert order == ["first in", "first out", "second in"]


def test_a_read_that_waits_past_its_limit_is_told_the_page_is_busy():
    cap, held, done = page.Cap(1, wait=0.1), threading.Event(), threading.Event()

    def hold():
        with cap.reads(), cap.slot():
            held.set()
            done.wait(5)
    t = threading.Thread(target=hold)
    t.start()
    held.wait(5)
    try:
        with cap.reads(), pytest.raises(page.Refused) as e:
            with cap.slot():
                pass
        assert e.value.status == 503 and "busy" in str(e.value)
    finally:
        done.set()
        t.join(5)


def test_the_watch_and_a_request_past_a_full_cap(counted_stack):
    from test_signin import call
    h, _ = sign_in(counted_stack, "tok-ann")
    cap, holding, done = counted_stack.cap, threading.Barrier(counted_stack.cap.n + 1), threading.Event()

    def hold():
        with cap.reads(), cap.slot():
            holding.wait(5)
            done.wait(10)
    holders = [threading.Thread(target=hold, daemon=True) for _ in range(cap.n)]
    for t in holders:
        t.start()
    holding.wait(5)                                          # every one of the page's connections is taken
    answered: list = []
    asked = threading.Thread(target=lambda: answered.append(call(counted_stack, "GET", "/api/counts", headers=h)))
    asked.start()
    try:
        start = time.monotonic()
        counted_stack.passed()                               # the watch's word after a pass does not wait on it
        assert time.monotonic() - start < 5.0
        asked.join(0.5)
        assert not answered                                  # the page's read waits for a free connection
    finally:
        done.set()
    asked.join(10)
    assert answered and answered[0][0] == 200                # and is answered once one is free


def test_after_a_pass_no_screen_is_read_and_it_is_said_once_for_each_move(counted_stack, monkeypatch):
    """STK-4782: after a pass nothing reads a screen (STK-4742 still read the live and the warm ones): the pass only
    says that the ledger moved, once for each position of the feed and version of the rules, and each page asks again
    for the screen it shows."""
    from datetime import datetime, timezone
    from mandately.core.ledger import Row
    keeper = counted_stack.keeper
    h, _ = sign_in(counted_stack, "tok-ann")
    for route in ("/api/overview", "/api/inbox", "/api/ships", "/api/pull-requests"):   # screens open on the page
        assert _call(counted_stack, "GET", route, h)[0] == 200
    keeper.settle()
    read: list[str] = []
    for name in ("refresh", "screen", "queue"):
        real = getattr(keeper, name)
        monkeypatch.setattr(keeper, name, lambda *a, _real=real, **k: (read.append(a[1]), _real(*a, **k))[1])
    n = keeper.reads
    assert counted_stack.passed() is True                    # the first word of the page's ledger
    assert counted_stack.passed() is False                   # nothing moved since: no word
    led = Counted(counted_stack.ledger_path)
    now = datetime.now(timezone.utc)
    led.put(Row(id="board:WX-1", kind="request", state="in_progress", opened=now, updated=now))
    led.close()
    assert counted_stack.passed() is True                    # the pass moved it
    assert read == [] and keeper.reads == n                  # and no screen was read for it


def _call(srv, method: str, path: str, headers: dict):
    from test_signin import call
    return call(srv, method, path, headers=headers)
