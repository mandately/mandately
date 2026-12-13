# SPDX-License-Identifier: BUSL-1.1
"""The page's push (the UI kit's plan, STK-4284, step 1): GET /api/events, a `text/event-stream` that names the reads
a move of the ledger changed and each read the stack keeps anew, so a page reads again only what changed, with no screen
polling, and the menu's counts stay live.

The read side (core.reads `Keeper`) tells `Hub.stored` each time the watch says its pass moved the ledger (`PASSED`:
`Keeper.passed`, or `Keeper.follow` on the page apart from the watch) and each time it keeps a screen read anew, the
queue's re-read after a request (`Keeper.listeners`). The keeper notes what each move of its snapshot changed (the kinds
of row, the marks, the issues: `Keeper.since`), and each read names what of the ledger it reads (cli/page.py
`Kept.reads`, `Screen.reads`, cli/admin.py `SHELL_READS`): so a line names only the reads a move touched (STK-5469). Each open stream
waits on the hub, gathers what came for `GATHER` seconds, and writes one line with the version it reaches, the reads to
read again (`reads`, core.reads `touches`, and `<route>?<key>` for the page of each issue whose rows changed, `issues`),
whether the ledger moved at all (`moved`: a read that names nothing reads again) or everything may have (`all`: new
rules, a read of the whole ledger), then the menu's counts (/api/counts) when they changed:

    data: {"open": true, "counts": {...}, "version": "18c3.41", "declared": ["/api/inbox", "/api/issue"]}
    data: {"version": "18c3.42", "reads": ["/api/inbox", "/api/issue?WX-3"], "issues": ["WX-3"], "moved": true}
    data: {"counts": {"area:inbox": 2, ...}}

The open line names the reads that say what they read (`declared`). A page
that comes back after missed lines opens with `?since=<version>`, and its open line says what changed since, as one
line would (all, when the keeper no longer holds that far back or another process gave the version).

A line that names no read is a heartbeat (`: beat`) every `BEAT` seconds, so a proxy keeps the connection and the page
sees a dead one. A session that ended says so once (`{"signed_in": false, ...}`, as a 401 answer would) and the stream
ends; the page then shows the sign-in. A line says only that a read changed, never what it holds: each page reads its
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
from collections import deque, namedtuple
from typing import Callable

from mandately.core.reads import PASSED, touches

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


# What a line names, from the server: `route_of(key)` the calls that serve a kept read, `since(version)` what changed
# after a version (core.reads `Keeper.since`), `declared` each call that names what it reads, {route: reads}, `issue`
# the calls read by an issue's key, and `rows` the lists that read a changed issue's items alone (`?issue=`, STK-5472).
Reads = namedtuple("Reads", "route_of since declared issue rows",
                   defaults=(lambda v: ("", (frozenset(),) * 3), {}, (), ()))
ROWED = frozenset({"ask", "request", "step"})   # the kinds whose every row belongs to an issue (core.reads `relations`)


def _rows(route: str, reads: Reads, change: tuple | None) -> list[str]:
    """How a line names a list a move touched: `<route>?<key>` for each issue whose rows moved, where the list reads an
    issue's items alone (`rows`) and the move was only rows of issues (`ROWED`) and no mark it reads, so the page
    patches those items in place (lib/events.ts); else the list's route, read again whole."""
    return [f"{route}?{k}" for k in sorted(change[2])] if route in reads.rows and change is not None and change[2] and \
        change[0] <= ROWED and not touches(tuple(r for r in reads.declared[route] if r.startswith("mark:")),
                                           (frozenset(), change[1], frozenset())) else [route]


def lines(changed: list[tuple[str, str]], reads: Reads, version: str | None) -> tuple[str, dict | None]:
    """The version now and the line for what changed after `version` (`Reads.since`) and the reads kept anew
    (`changed`, a key no route serves is none), None for nothing."""
    now, change = reads.since(version)
    out: dict = {"version": now}
    if change is None:
        out.update(all=True, moved=True)
    elif any(change):
        out.update(moved=bool(change[0] or change[1]), issues=sorted(change[2]))
    touched = [x for r, d in reads.declared.items() if (change is None or any(change[:2])) and touches(d, change)
               for x in _rows(r, reads, change)]
    out["reads"] = list(dict.fromkeys(touched + [f"{r}?{k}" for r in reads.issue for k in out.get("issues", ())]
                                      + [r for k, _ in changed if k != PASSED for r in reads.route_of(k) or ()]))
    return now, out if len(out) > 2 or out["reads"] else None


def stream(write: Callable[[bytes], None], hub: Hub, reads: Reads, counts: Callable[[], dict],
           signed_out: Callable[[], dict | None], since: str | None = None, beat: float | None = None,
           gone: Callable[[], bool] = lambda: False) -> None:
    """Write the stream until the page goes away (`gone()` at each wake, or a write fails) or its session ends.
    `counts()` gives the menu's counts, `signed_out()` the 401 answer once the session ended, else None; `since` the
    version a page that comes back last heard."""
    beat = BEAT if beat is None else beat

    def say(data: dict) -> None:
        write(b"data: " + json.dumps(data, separators=(",", ":")).encode() + b"\n\n")

    # the version with the hub's position, before the counts: a pass while they are read is the next line's (a version
    # read after them took that move, and its line named nothing: STK-5469, 2.7 s of counts in CI's pages lane)
    seen, (version, missed) = hub.seq, lines([], reads, since) if since else (reads.since(None)[0], None)
    now = counts()
    say({**(missed or {}), "open": True, "counts": now, "version": version, "declared": sorted(reads.declared),
         "rows": sorted(reads.rows)})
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
        version, line = lines(changed, reads, version)
        if line:
            say(line)
        new = counts()
        if new != now:
            now = new
            say({"counts": now})
