# SPDX-License-Identifier: BUSL-1.1
"""The page's push (the UI kit's plan, STK-4284, step 1): GET /api/events, a
`text/event-stream` that says each time the watch's pass moved the ledger and each time the stack keeps a renewed
read, so a page asks again for the screen it shows and the menu's counts stay live, with no screen polling.

The read side (core.reads `Keeper`) tells `Hub.stored` each time the watch says its pass moved the ledger (`PASSED`:
`Keeper.passed`, or `Keeper.follow` on the page apart from the watch) and each time it keeps a screen read anew, the
queue's re-read after a request (`Keeper.listeners`). The watch reads no screen (STK-4782): after a pass the stream
says only that the ledger moved, and each page then asks again for what it shows, which is read then. Each open stream
waits on the hub, gathers what came for `GATHER` seconds, and writes the move once, one line for each route whose read
changed, with its "as of", then the menu's counts (/api/counts) when they changed:

    data: {"moved": true, "as_of": "2026-11-26T14:05:00+00:00"}
    data: {"route": "/api/inbox", "as_of": "2026-11-26T14:05:00+00:00"}
    data: {"counts": {"area:inbox": 2, ...}}

A line that names no route is a heartbeat (`: beat`) every `BEAT` seconds, so a proxy keeps the connection and the page
sees a dead one. A session that ended says so once (`{"signed_in": false, ...}`, as a 401 answer would) and the stream
ends; the page then shows the sign-in. A route says only that a read changed, never what it holds: each page reads its
own again, as the signed-in person.

A stream ends once its reader has gone, at the latest at its next heartbeat (`gone`, `reader_gone`), not only when a
write fails: a proxy in front of the page (docker-proxy, an editor's port forward) passes a reader's close on as a
half-close, and writes to a half-closed socket still succeed, so a stream that waited for a failed write never ended
(STK-4708: 196 such streams on one stack in a morning). The menu's counts are read once for every stream of one person
(`Shared`): every stream wakes on the same pass, and a read each would cost the ledger one connection a stream.

The page reads it with `fetch` streaming, not `EventSource`, which cannot send `X-Mand-Token` (`mand admin` on a laptop
has no cookie). On a laptop pointed at a stack, the laptop's server forwards the stack's stream line by line
(cli/laptop.py `Stack.stream`); with no stack, nothing streams (204).
"""
from __future__ import annotations

import json
import select
import socket
import threading
import time
from collections import deque
from typing import Callable

from mandately.core.reads import PASSED

BEAT = 15.0         # seconds between heartbeats
GATHER = 0.25       # seconds a stream gathers what the queue's re-reads stored, so the page reads each route once
KEEP = 512          # stored reads the hub remembers for a stream that is behind
FRESH = 5.0         # seconds a shared read of the counts serves a stream that opens with nothing stored since


class Hub:
    """Each read the keeper stored anew, in order, for every open stream: `stored(key, as_of)` from the keeper,
    `after(seq, timeout)` for a stream."""

    def __init__(self):
        self.cond = threading.Condition()
        self.seq = 0
        self.log: deque[tuple[int, str, str]] = deque(maxlen=KEEP)

    def stored(self, key: str, as_of: str) -> None:
        with self.cond:
            self.seq += 1
            self.log.append((self.seq, key, as_of))
            self.cond.notify_all()

    def after(self, seq: int, timeout: float) -> tuple[int, list[tuple[str, str]]]:
        """What was stored after `seq`, waiting up to `timeout` seconds for the first, then `GATHER` more: (the hub's
        seq now, [(key, as_of)])."""
        with self.cond:
            if not self.cond.wait_for(lambda: self.seq > seq, timeout):
                return seq, []
        time.sleep(GATHER)
        with self.cond:
            return self.seq, [(k, a) for s, k, a in self.log if s > seq]


class Shared:
    """One person's menu counts, read once for all their streams: the first stream to ask after the hub moved reads
    them, the others wait for it and take its answer. An answer serves while the hub stores nothing new, for at most
    `FRESH` seconds."""

    def __init__(self, hub: Hub):
        self.hub, self.lock = hub, threading.Lock()
        self.seq, self.at, self.value = -1, 0.0, None

    def __call__(self, read: Callable[[], dict]) -> dict:
        with self.lock:
            if self.value is None or self.seq != self.hub.seq or time.monotonic() - self.at > FRESH:
                seq = self.hub.seq
                self.value = read()
                self.seq, self.at = seq, time.monotonic()
            return self.value


def reader_gone(sock: socket.socket) -> bool:
    """Whether the reader of a stream closed its side: it sends nothing after its request, so a socket that is ready to
    read with nothing to read was closed, even where a write to it still succeeds."""
    try:
        if not select.select([sock], [], [], 0)[0]:
            return False
        return sock.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


def lines(changed: list[tuple[str, str]], route_of: Callable[[str], str | None]) -> list[dict]:
    """The lines for what `changed`: one that the ledger moved, first, with the latest pass's "as of", when the watch
    said so (`PASSED`); then one for each route among the reads, with the latest "as of" it was kept at, in the order
    first stored. A key no route serves (Go to's issues, the typical cost) is no line."""
    out: dict[str, str] = {}
    moved = None
    for key, as_of in changed:
        if key == PASSED:
            moved = as_of
            continue
        route = route_of(key)
        if route:
            out.pop(route, None)
            out[route] = as_of
    return ([{"moved": True, "as_of": moved}] if moved else []) + [{"route": r, "as_of": a} for r, a in out.items()]


def stream(write: Callable[[bytes], None], hub: Hub, route_of: Callable[[str], str | None],
           counts: Callable[[], dict], signed_out: Callable[[], dict | None], beat: float | None = None,
           gone: Callable[[], bool] = lambda: False) -> None:
    """Write the stream until the page goes away (`gone()` at each wake, or a write fails) or its session ends.
    `counts()` gives the menu's counts, `signed_out()` the 401 answer once the session ended, else None."""
    beat = BEAT if beat is None else beat

    def say(data: dict) -> None:
        write(b"data: " + json.dumps(data, separators=(",", ":")).encode() + b"\n\n")

    seen, now = hub.seq, counts()
    say({"open": True, "counts": now})
    while True:
        seen, changed = hub.after(seen, beat)
        if gone():
            return
        ended = signed_out()
        if ended is not None:
            say(ended)
            return
        if not changed:
            write(b": beat\n\n")
            continue
        for line in lines(changed, route_of):
            say(line)
        new = counts()
        if new != now:
            now = new
            say({"counts": now})
