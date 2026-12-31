"""STK-4776: a board that can stream pushes its changes. A signal starts the watch's pass on the rules last fetched,
and a burst starts one, while the cadence's pass keeps its time and fetches them; a dropped stream opens again while the
poll reads every change; the changes the poll reads that no signal named are a `push_missed` finding
once they reach schedule.yml's `limits.push_missed`, and one is not (STK-6556); a board without
`stream` is watched as before (core.push, adapters/base.py `Stream`, Multica's `/ws` in adapters/multica.py, the
websocket client in adapters/websocket.py)."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import signal
import socket
import struct
import sys
import threading
import time
import types
from datetime import datetime, timedelta, timezone

import pytest

from conftest import FakeBoard
from fake_http import board as multica_board
from mandately import cli
from mandately.adapters import multica, websocket
from mandately.adapters.base import offers
from mandately.cli import local
from mandately.core import health, policy, push, schedule, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.core import lines as core_lines
from test_ledger_store import team  # noqa: F401 - the fixture: rules merged on main, the faked board and forge
from test_cli import fake_sources, repo  # noqa: F401 - the fixtures team stands on

ANN = Actor("ann@wexby.test", "Ann")


# --- the wait ---------------------------------------------------------------------------------------------------------
def test_a_signal_ends_the_wait_within_a_second_and_a_burst_ends_it_once():
    wake = push.Wake()
    began = time.monotonic()
    threading.Timer(0.1, wake.heard, (frozenset({"WX-1"}),)).start()
    assert wake.wait(30) and time.monotonic() - began < 1
    for _ in range(5):                                          # five signals close together
        wake.heard(frozenset({"WX-2"}))
    assert wake.wait(30)                                        # one wake for all five
    assert not wake.wait(0.3)                                   # nothing more came
    assert wake.names("WX-1", datetime.now(timezone.utc)) and not wake.names("WX-3", datetime.now(timezone.utc))
    assert not wake.names("WX-1", datetime.now(timezone.utc) + push.SKEW + timedelta(seconds=5))


def test_the_stream_saying_it_is_down_or_open_is_told_once_a_change():
    wake = push.Wake()
    assert wake.up is None and wake.down(None) and wake.up is not None
    assert not wake.down(None)                                  # open still: nothing new to say
    assert wake.down("Closed: the server closed the connection") and wake.up is None
    assert not wake.down("Closed: the server closed the connection")
    assert wake.down(None)


# --- what the stream missed -------------------------------------------------------------------------------------------
class Board(FakeBoard):
    """A board that changes what `changes` holds: no capability, so the pass reads its events alone."""
    name, writes = "multica", False

    def __init__(self, changes):
        self.changes = changes

    def events(self, since, until=None):
        return [e for e in self.changes if e.at >= since and (until is None or e.at < until)]


def a_pass(led, board, wake, now):
    return watch.run_once(policy.load(policy.DEFAULT_PACK), led, board, start=now - timedelta(minutes=5), now=now,
                          pushed=wake)


def comment(ref: str, at: datetime, n: int) -> Event:
    return Event("board", "issue.comment", at, ref, ANN, {"text": f"note {n}", "title": ref}, id=f"multica:c-{n}")


def test_the_changes_no_signal_named_open_push_missed_at_the_schedules_limit_and_one_missed_signal_opens_nothing(
        tmp_path):
    led, wake = SQLiteLedger(tmp_path / "l.db"), push.Wake()
    wake.down(None)                                             # the stream is open
    now = datetime.now(timezone.utc)
    changes = [comment(f"WX-{n}", now + timedelta(seconds=n), n) for n in range(1, 21)]     # a day's 20 changes
    wake.heard(frozenset(f"WX-{n}" for n in range(2, 21)))      # each was pushed but WX-1's
    res = a_pass(led, Board(changes), wake, now + timedelta(seconds=25))
    assert res.recorded == 20                                   # the poll read them all
    assert [m["ref"] for m in push.missed(led, now + timedelta(seconds=25))] == ["WX-1"]
    pol, jobs = policy.load(policy.DEFAULT_PACK), schedule.load(schedule.DEFAULT_PACK)
    rows = "\njobs:\n  watch:\n    every: minute\n    run: mand watch --once\n"
    one, fifty = (schedule.parse(f"limits:\n  push_missed: {n}{rows}") for n in ("1 change in a day", "50 changes in a day"))

    def found(at, jobs=jobs):
        return {f.kind: f for f in health.check(pol, led, at, at - timedelta(hours=24), jobs=jobs)}
    assert jobs.limits.push_missed == schedule.Limits().push_missed == 10      # the pack's row, and the default
    assert "push_missed" not in found(now + timedelta(seconds=26))             # one missed signal: no finding
    assert "push_missed" not in found(now + timedelta(seconds=26), None)       # nor where no schedule is read
    f = found(now + timedelta(seconds=26), one)["push_missed"]                 # a team's limit of 1 holds
    assert f.count == 1 and f.data["missed"][0]["ref"] == "WX-1"
    assert core_lines.health_line(f, now, 24).startswith("Changes the board's stream did not push: 1 in the last day "
                                                         "(WX-1 at ")
    later = [comment(f"WX-{n}", now + timedelta(seconds=n), n) for n in range(30, 39)]  # the stream names none
    a_pass(led, Board(changes + later), wake, now + timedelta(seconds=40))
    a_pass(led, Board(changes + later), wake, now + timedelta(seconds=70))     # read again in the overlap: once
    assert len(push.missed(led, now + timedelta(seconds=70))) == 10
    f = found(now + timedelta(seconds=71))["push_missed"]                      # at the pack's limit: open
    assert f.count == 10 and [m["ref"] for m in f.data["missed"]] == ["WX-34", "WX-35", "WX-36", "WX-37", "WX-38"]
    assert "push_missed" not in found(now + timedelta(seconds=71), fifty)      # a team's limit of 50 holds
    end = now + push.WINDOW + timedelta(minutes=1)
    a_pass(led, Board(changes + later), wake, end)              # a day on, they are no longer counted
    assert push.missed(led, end) == [] and led.marks(push.MARK) == {} and "push_missed" not in found(end, one)
    led.db.close()


def test_while_the_stream_is_down_the_poll_reads_every_change_and_counts_none_missed_meanwhile(tmp_path):
    led, wake = SQLiteLedger(tmp_path / "l.db"), push.Wake()
    wake.down(None)
    wake.down("Closed: the connection ended")                  # dropped, not open again yet
    now = datetime.now(timezone.utc)
    res = a_pass(led, Board([comment("WX-1", now + timedelta(seconds=1), 1)]), wake, now + timedelta(seconds=5))
    assert res.recorded == 1 and push.missed(led, now + timedelta(seconds=5)) == []
    wake.down(None)                                             # open again: a change since, unsignalled, is missed
    res = a_pass(led, Board([comment("WX-1", now + timedelta(seconds=1), 1),
                             comment("WX-1", now + timedelta(seconds=7), 2)]), wake, now + timedelta(seconds=10))
    assert res.recorded == 1 and [m["at"] for m in push.missed(led, now + timedelta(seconds=10))] == [
        (now + timedelta(seconds=7)).isoformat()]
    led.db.close()


def test_a_board_without_a_stream_counts_nothing(tmp_path):
    led = SQLiteLedger(tmp_path / "l.db")
    now = datetime.now(timezone.utc)
    res = a_pass(led, Board([comment("WX-1", now + timedelta(seconds=1), 1)]), None, now + timedelta(seconds=5))
    assert res.recorded == 1 and led.marks(push.MARK) == {} and not offers(Board([]), "stream")
    led.db.close()


# --- the watch, with a streaming board --------------------------------------------------------------------------------
def streaming(monkeypatch) -> dict:
    """The faked Multica board (test_cli `fake_sources`) streaming: its stream hands the test `heard` and `down`."""
    cls = sys.modules["mandately.adapters.multica"].MulticaBoard
    held: dict = {"closed": 0}

    def stream(self, heard, down):
        held.update(heard=heard, down=down)
        down(None)
        return lambda: held.update(closed=held["closed"] + 1)
    monkeypatch.setattr(cls, "capabilities", frozenset({"stream"}))
    monkeypatch.setattr(cls, "stream", stream, raising=False)
    return held


def passes(monkeypatch, then) -> list[tuple[float, dict]]:
    """Each pass's start and its keyword arguments; `then(n)` runs after the n-th."""
    real, starts = watch.run_once, []

    def a_pass(*a, **kw):
        starts.append((time.monotonic(), kw))
        res = real(*a, **kw)
        then(len(starts))
        return res
    monkeypatch.setattr(watch, "run_once", a_pass)
    return starts


def fetches(monkeypatch) -> list[bool]:
    """Whether each read of the merged rules fetched origin first, in order: one read a pass."""
    real, fetched = local.merged_rules, []

    def merged_rules(root, into, fetch=True, warn=None):
        fetched.append(fetch)
        return real(root, into, fetch, warn)
    monkeypatch.setattr(local, "merged_rules", merged_rules)
    return fetched


def stop_in(seconds: float) -> None:
    threading.Timer(seconds, os.kill, (os.getpid(), signal.SIGTERM)).start()


# The watch's cadence in these tests is schedule.yml's minute: a pass that starts well inside it after a signal is the
# signal's. How soon a signal ends the wait is push.Wake's (QUIET, the first test); a pass a signal started then reads
# the rules as last fetched, with no round trip to origin (cli/watch.py), so nothing here is timed against a second.
INSIDE = 30


def test_a_signal_starts_the_watchs_pass_on_the_rules_last_fetched_and_a_burst_starts_one(team, monkeypatch,  # noqa: F811
                                                                                          capsys):
    repo, _ = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    held, signalled, fetched = streaming(monkeypatch), [], fetches(monkeypatch)

    def then(n):
        if n == 1:                                              # after the first pass, a burst of five signals
            def burst():
                time.sleep(0.3)
                signalled.append(time.monotonic())
                for _ in range(5):
                    held["heard"](frozenset({"WX-1"}))
                    time.sleep(0.02)
            threading.Thread(target=burst).start()
        if n == 2:
            stop_in(1.5)                                        # no third pass meanwhile: the cadence is a minute
    starts = passes(monkeypatch, then)
    assert cli.main(["-C", str(repo), "watch", "--since", "2026-10-12"]) == 0
    out, _ = capsys.readouterr()
    assert len(starts) == 2 and 0 < starts[1][0] - signalled[0] < INSIDE
    assert fetched == [True, False]                             # the cadence's pass fetched, the signal's did not
    assert all(isinstance(kw["pushed"], push.Wake) for _, kw in starts)
    assert "The board's stream is open: a change on the board starts a pass within seconds." in out
    assert "Stopped between passes" in out and held["closed"] == 1          # the stream closed as the watch stopped


def test_passes_signals_start_keep_the_cadence_whose_pass_fetches_the_rules(team, monkeypatch, capsys):  # noqa: F811
    """Signals closer together than the cadence never put off its pass: it comes one cadence after the last pass it
    started, and fetches the rules, so a rule merged on main is read at the cadence however busy the board is. Were the
    cadence timed from each pass, as before, every pass here would be a signal's, and none would fetch."""
    repo, _ = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    monkeypatch.setattr(schedule, "every", lambda job, rules=None: (3, "every 3 seconds"))
    held, fetched, busy = streaming(monkeypatch), fetches(monkeypatch), threading.Event()

    def signals():                                              # a signal every 0.3 seconds, until the watch stops
        while not busy.wait(0.3):
            held["heard"](frozenset({"WX-1"}))

    def then(n):
        if n == 1:
            threading.Thread(target=signals, daemon=True).start()
        if (n > 1 and fetched[-1]) or n == 40:                  # the cadence's next pass, or give up
            busy.set()
            stop_in(0)
    passes(monkeypatch, then)
    assert cli.main(["-C", str(repo), "watch", "--since", "2026-10-12"]) == 0
    capsys.readouterr()
    assert fetched[0] and fetched[-1] and not any(fetched[1:-1]) and len(fetched) > 2


def test_a_board_without_a_stream_is_watched_at_its_cadence_alone(team, monkeypatch, capsys):  # noqa: F811
    repo, _ = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    starts = passes(monkeypatch, lambda n: stop_in(0.5))
    assert cli.main(["-C", str(repo), "watch", "--since", "2026-10-12"]) == 0
    out, _ = capsys.readouterr()
    assert len(starts) == 1 and starts[0][1]["pushed"] is None and "The board's stream" not in out


def test_a_word_told_through_the_state_folder_starts_a_pass(team, monkeypatch, capsys):  # noqa: F811
    """The page's side is `push.nudge` after core.words `say` (tests/test_words.py); here the watch's side: the pipe in
    the state folder wakes the wait, with no stream at all, and the pass it starts reads the rules as last fetched."""
    repo, state = team
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    told, fetched = [], fetches(monkeypatch)

    def then(n):
        if n == 1:
            threading.Timer(0.3, lambda: (told.append(time.monotonic()), push.nudge(state))).start()
        if n == 2:
            stop_in(0.5)
    starts = passes(monkeypatch, then)
    assert cli.main(["-C", str(repo), "watch", "--since", "2026-10-12"]) == 0
    assert len(starts) == 2 and 0 < starts[1][0] - told[0] < INSIDE and fetched == [True, False]
    assert (state / push.WAKE).exists()
    push.nudge(state)                                           # no watch reads it now: nothing waits, nothing fails
    push.nudge(None)


# --- Multica's stream ---------------------------------------------------------------------------------------------------
class Scripted:
    """A websocket that answers the sign-in and then gives `frames`, then drops (or `stays`, until closed)."""

    def __init__(self, frames, ack=None, stays=False):
        self.frames, self.ack, self.stays = list(frames), ack or {"type": "auth_ack"}, stays
        self.sent, self.closed, self.timeout = [], threading.Event(), None
        self.signed = False

    def send(self, text):
        self.sent.append(json.loads(text))

    def recv(self):
        if not self.signed:
            self.signed = True
            return json.dumps(self.ack)
        if self.frames:
            return json.dumps(self.frames.pop(0))
        if self.stays:
            self.closed.wait(5)
        raise websocket.Closed("the connection ended")

    def settimeout(self, seconds):
        self.timeout = seconds

    def close(self):
        self.closed.set()


def collect(board) -> tuple[list, list, callable]:
    heard, down = [], []
    close = board.stream(lambda keys: heard.append(keys), lambda why: down.append(why))
    return heard, down, close


def until(check, seconds: float = 3.0) -> None:
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "not in time"
        time.sleep(0.01)


def test_multicas_stream_signs_in_signals_the_issues_each_change_names_and_opens_again_after_a_drop(monkeypatch):
    monkeypatch.setattr(multica, "STREAM_BACKOFF", 0.01)
    b, _ = multica_board()
    first = Scripted([{"type": "issue:updated", "payload": {"issue": {"id": "id-WX-1", "identifier": "WX-1"}}},
                      {"type": "agent:status", "payload": {"agent_id": "a-1"}},          # no change the watch reads
                      {"type": "comment:created", "payload": {"comment": {"issue_id": "id-WX-1"}}},
                      {"type": "task:progress", "payload": {"issue_id": "id-WX-1"}}])
    second = Scripted([{"type": "issue_metadata:changed", "payload": {"issue_id": "id-WX-1"}},
                       {"type": "task:running", "payload": {"task_id": "t-1"}}], stays=True)
    opened, urls = iter([first, second]), []

    def connect(url, headers, timeout):
        urls.append((url, headers, timeout))
        return next(opened)
    b.stream_connect = connect
    heard, down, close = collect(b)
    until(lambda: len(heard) == 4)
    assert heard == [frozenset({"WX-1"})] * 3 + [frozenset()]  # a run's frame naming no issue still signals
    assert down[0] is None and down[1].startswith("Closed: the connection ended") and down[2] is None
    assert first.sent == [{"type": "auth", "payload": {"token": "mul_x"}}] and second.timeout == multica.STREAM_IDLE
    assert urls[0][0] == f"wss://board.example/ws?workspace_id={b.workspace['id']}&client_platform=mandately"
    assert "mul_x" not in urls[0][0] and "mul_x" not in json.dumps(urls[0][1])            # the token goes in the frame
    close()
    until(second.closed.is_set)


def test_multicas_stream_refused_says_why_and_tries_again_later(monkeypatch):
    monkeypatch.setattr(multica, "STREAM_BACKOFF", 0.01)
    waits = []

    class Stop(threading.Event):                                # the stream's stop, whose waits are its backoff
        def wait(self, timeout=None):
            waits.append(timeout)
            return super().wait(timeout)
    monkeypatch.setattr(multica, "threading", types.SimpleNamespace(**{**vars(threading), "Event": Stop}))
    b, _ = multica_board()
    tries = []

    def connect(url, headers, timeout):
        tries.append(time.monotonic())
        if len(tries) < 3:
            return Scripted([], ack={"error": "not a member of this workspace"})
        raise OSError("connection refused")
    b.stream_connect = connect
    heard, down, close = collect(b)
    until(lambda: len(down) >= 4)
    close()
    assert down[0] == "NotConnected: multica: the stream did not take the sign-in (not a member of this workspace)"
    assert down[2] == "OSError: connection refused" and heard == []
    assert len(tries) >= 4 and waits[:3] == [0.01, 0.02, 0.04]  # the wait doubles while it fails


# --- the websocket client -------------------------------------------------------------------------------------------
def serve_once(script) -> int:
    """A websocket server on 127.0.0.1 for one connection, run by `script(conn, frames)`; its port."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def run():
        conn, _ = srv.accept()
        f = conn.makefile("rb")
        key = ""
        while (line := f.readline().decode().strip()):
            if line.lower().startswith("sec-websocket-key:"):
                key = line.split(":", 1)[1].strip()
        accept = base64.b64encode(hashlib.sha1(key.encode() + websocket.GUID).digest()).decode()
        conn.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                     f"Sec-WebSocket-Accept: {accept}\r\n\r\n".encode())
        script(conn, f)
        conn.close()
        srv.close()
    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


def frame(opcode: int, data: bytes, fin: bool = True) -> bytes:
    return struct.pack("!BB", (0x80 if fin else 0) | opcode, len(data)) + data


def read_frame(f) -> tuple[int, bytes, bool]:
    b1, b2 = f.read(2)
    mask = f.read(4)
    data = bytes(b ^ mask[i % 4] for i, b in enumerate(f.read(b2 & 0x7F)))
    return b1 & 0x0F, data, bool(b2 & 0x80)


def test_the_websocket_client_opens_sends_masked_reads_parts_and_answers_pings():
    got = {}

    def script(conn, f):
        got["auth"] = read_frame(f)
        conn.sendall(frame(websocket.PING, b"hi"))
        conn.sendall(frame(websocket.TEXT, b'{"type":', fin=False) + frame(0x0, b'"auth_ack"}'))
        got["pong"] = read_frame(f)
        conn.sendall(frame(websocket.CLOSE, b""))
    ws = websocket.connect(f"ws://127.0.0.1:{serve_once(script)}/ws?workspace_id=w", {"User-Agent": "mandately"})
    ws.settimeout(5)
    ws.send('{"type":"auth"}')
    assert ws.recv() == '{"type":"auth_ack"}'
    with pytest.raises(websocket.Closed, match="closed the connection"):
        ws.recv()
    ws.close()
    assert got["auth"] == (websocket.TEXT, b'{"type":"auth"}', True)        # masked, as a client's frame must be
    assert got["pong"] == (websocket.PONG, b"hi", True)


def test_the_websocket_client_refuses_a_server_that_does_not_upgrade():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def run():
        conn, _ = srv.accept()
        conn.recv(4096)
        conn.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
        conn.close()
        srv.close()
    threading.Thread(target=run, daemon=True).start()
    with pytest.raises(websocket.Closed, match="answered 400 Bad Request where it should upgrade"):
        websocket.connect(f"ws://127.0.0.1:{srv.getsockname()[1]}/ws")
    with pytest.raises(websocket.Closed, match="not a websocket address"):
        websocket.connect("https://board.example/ws")
