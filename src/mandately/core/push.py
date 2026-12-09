# SPDX-License-Identifier: BUSL-1.1
"""A pass started by word of a change (STK-4776, 04_decisions "the engine reads what changed", 2026-12-03).

A board that offers `stream` (adapters/base.py) tells the watch over a connection of its own that something changed,
with the issue keys where it names them; a person's word given on the stack's page (core.words) is told through the
state folder the page and the watch share (`nudge`, `Words`). Either wakes the watch's wait between passes (`Wake`):
the pass starts QUIET seconds after the first signal, so the signals of one change, or of a burst, start one pass, and
a signal that comes during a pass starts one more after it. A signal carries nothing the pass reads: the pass reads the
board's events from its cursor as ever, and the words waiting on the ledger, so a signal missed, late or out of order
loses nothing. The poll stays at schedule.yml's cadence as the safety net, and only its pass fetches the rules
(cli/watch.py): a pass a signal starts reads them as last fetched, so it waits on no round trip to origin. A board
without `stream` keeps the poll alone.

How reliable the push is, is counted (`keep`): an issue's event a pass reads that came while the stream was open, after
the pass before read, and whose key no signal named from SKEW before it to the pass's end, is missed. Each is kept on
the mark MARK for WINDOW, and core.health's `push_missed` says how many. A run's events are not counted: their unit is
the run, and the board's run signals do not always name its issue.

The control plane had no push to port: its intake polled the board once a minute (cp/intake.py:1-3, "the minute
pass", from cron), and nothing in it opened a websocket or listened on Postgres."""
from __future__ import annotations

import json
import os
import select
import stat
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

QUIET = 0.25                    # seconds a pass waits after the first signal, for the rest of its burst
SKEW = timedelta(seconds=60)    # a signal this long before an event's time still names it: the board's clock and ours
WINDOW = timedelta(hours=24)    # the missed changes the mark keeps, and core.health counts
KEPT = 200                      # the most missed changes the mark names, the newest kept
MARK = "push:board"             # {"missed": [{ref, kind, at}], "up": when the stream last opened}, as JSON
COUNTED = ("issue.", "step.")   # the events whose unit is an issue's key, which a signal names
WAKE = "wake"                   # in the state folder: the pipe the page tells a word through (`nudge`)


class Wake:
    """What the watch waits on between passes: its cadence's end, a signal (`heard`), or a `poke` (a word given on the
    page, a stop). Thread-safe; `poke` may be called from a signal handler in the waiting thread."""

    def __init__(self, quiet: float = QUIET) -> None:
        self.quiet = quiet
        self._cv = threading.Condition(threading.RLock())   # re-entrant: a signal handler pokes in the waiting thread
        self._woken = False
        self.named: dict[str, datetime] = {}    # each key a signal named, with when last
        self.up: datetime | None = None         # when the stream last opened; None while it is down or never opened
        self.why: str | None = None             # why it is down

    def heard(self, keys=()) -> None:
        """A signal: something changed, in the issues `keys` where the source names them."""
        at = datetime.now(timezone.utc)
        with self._cv:
            self.named.update(dict.fromkeys(keys, at))
            self._poke()

    def down(self, why: str | None) -> bool:
        """The stream dropped for `why`, or opened (None). True when that changed what it was."""
        with self._cv:
            was = (self.up is not None, self.why)
            self.up, self.why = (self.up or datetime.now(timezone.utc), None) if why is None else (None, why)
            return was != (self.up is not None, self.why)

    def poke(self) -> None:
        with self._cv:
            self._poke()

    def _poke(self) -> None:
        self._woken = True
        self._cv.notify_all()

    def wait(self, seconds: float) -> bool:
        """Wait up to `seconds`: True when woken, after QUIET more for the rest of the burst."""
        end = time.monotonic() + seconds
        with self._cv:
            while not self._woken:
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self._cv.wait(left)
        time.sleep(self.quiet)
        with self._cv:
            self._woken = False
        return True

    def names(self, key: str, at: datetime) -> bool:
        """Whether a signal named `key` since SKEW before `at`."""
        with self._cv:
            got = self.named.get(key)
        return got is not None and got >= at - SKEW


def keep(ledger, wake: Wake | None, read, after: datetime | None, now: datetime) -> int:
    """Keep on MARK the board's events in `read` the stream should have named and did not (module doc): those of an
    issue (COUNTED), after `after` (the cursor the pass before left), while the stream was open. Returns how many this
    pass found. Nothing without a stream."""
    if wake is None:
        return 0
    before = _read(ledger.marks(MARK).get(MARK))
    kept = [m for m in before.get("missed") or [] if datetime.fromisoformat(m["at"]) >= now - WINDOW]
    up = wake.up
    new = [{"ref": e.ref, "kind": e.kind, "at": e.at.isoformat()} for e in read
           if up is not None and e.kind.startswith(COUNTED) and e.at >= up and (after is None or e.at > after)
           and not wake.names(e.ref, e.at)]
    value = {"missed": (kept + new)[-KEPT:], "up": up.isoformat() if up else None}
    if value["missed"] != (before.get("missed") or []) or (before and value["up"] != before.get("up")):
        ledger.set_mark(MARK, json.dumps(value, sort_keys=True) if value["missed"] else None)
    return len(new)


def missed(ledger, now: datetime) -> list[dict]:
    """The board's changes the stream missed within WINDOW of `now`, oldest first: {ref, kind, at}."""
    return [m for m in _read(ledger.marks(MARK).get(MARK)).get("missed") or []
            if datetime.fromisoformat(m["at"]) >= now - WINDOW]


def _read(raw: str | None) -> dict:
    try:
        got = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def nudge(state: Path | None) -> None:
    """Tell the watch that reads the state folder `state` that a word waits (the page, after core.words `say`). With no
    watch listening the word waits for the next pass, as before."""
    if state is None:
        return
    path = Path(state) / WAKE
    try:
        if not stat.S_ISFIFO(os.stat(path).st_mode):
            return
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:                             # no pipe, or no watch reading it (ENXIO)
        return
    try:
        os.write(fd, b".")
    except OSError:                             # its pipe full: the watch is woken already
        pass
    finally:
        os.close(fd)


class Words:
    """The watch's end of `nudge`'s pipe, read in a thread of its own: each word told pokes `wake`. `close` stops it."""

    def __init__(self, state: Path, wake: Wake) -> None:
        path = state / WAKE
        state.mkdir(parents=True, exist_ok=True)
        if path.exists() and not stat.S_ISFIFO(os.stat(path).st_mode):
            path.unlink()
        if not path.exists():
            os.mkfifo(path, 0o600)
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)  # read and write: it never reads as ended between writers
        self.wake, self.closed = wake, threading.Event()
        self.thread = threading.Thread(target=self._read, name="mand-words", daemon=True)
        self.thread.start()

    def _read(self) -> None:
        while not self.closed.is_set():
            if select.select([self.fd], [], [], 0.5)[0] and not self.closed.is_set():
                try:
                    os.read(self.fd, 4096)
                except BlockingIOError:
                    continue
                self.wake.poke()

    def close(self) -> None:
        self.closed.set()
        self.thread.join()
        os.close(self.fd)
