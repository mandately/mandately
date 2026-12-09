# SPDX-License-Identifier: BUSL-1.1
"""Two frames compared pixel by pixel (STK-4844): what the look kit says when a look asks that nothing changed
(core.asks `Ask.same`), read the same on the stack's page and by `mand look`. A frame is a PNG as a browser saves a
screenshot: 8 bits a channel, grey or colour, with or without alpha, not interlaced. Python's own zlib reads it, so
nothing is installed for it. Two frames with the same bytes are the same without being read; else each is decoded once
(a 1280 by 4,088 frame took 3.5 s on the agents' box on 2026-12-04), at most MOST_PIXELS each.

A frame's bytes come from the board, so nothing in them is trusted: a frame this does not read, cut short or corrupt,
raises ValueError saying why, and its pixel data is inflated to what its header says and no further (a 194 KB frame
whose header said 10 by 10 inflated to 200 MB before, STK-4844). The stack's page compares in a process of its own
(`compare_apart`, at most APART at once and LONGEST seconds each), so a look of many frames never holds the page.

New: the control plane compared no frames; a person looked at both."""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import threading
import zlib
from dataclasses import dataclass
from pathlib import Path

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}     # PNG colour type -> bytes a pixel, at 8 bits a channel
MOST_PIXELS = 24_000_000                # a frame larger than this is not compared: 1280 by 18,750
LONGEST = 60                            # the seconds one comparison may take in its own process (`compare_apart`)
APART = threading.BoundedSemaphore(2)   # the comparisons that run at once, each in its own process


class TooLong(ValueError):
    """A comparison that took longer than LONGEST seconds, given up."""


@dataclass(frozen=True)
class Compared:
    """What differs between frame `a` and frame `b`: each one's size (width, height), the pixels that differ in the
    area both cover plus every pixel only one of them has (`changed`, of `total`, the larger frame's), and the first
    and last row where they differ (`rows`, None when none does)."""
    sizes: tuple[tuple[int, int], tuple[int, int]]
    changed: int
    total: int
    rows: tuple[int, int] | None

    @property
    def same(self) -> bool:
        return self.changed == 0 and self.sizes[0] == self.sizes[1]

    @property
    def share(self) -> float:
        return self.changed / self.total if self.total else 0.0


def size(data: bytes) -> tuple[int, int]:
    """A PNG's (width, height), read from its header alone. Raises ValueError for anything else."""
    if len(data) < 33 or data[:8] != SIGNATURE or data[12:16] != b"IHDR":
        raise ValueError("it is not a PNG")
    w, h = struct.unpack(">II", data[16:24])
    if not w or not h:
        raise ValueError("its header says it has no pixels")
    return w, h


def decode(data: bytes) -> tuple[int, int, int, list[bytes]]:
    """A PNG's (width, height, bytes a pixel, its rows of pixel bytes, top first). Raises ValueError for a PNG this does
    not read (16 bits a channel, a palette, interlaced) or one larger than MOST_PIXELS."""
    w, h = size(data)
    i, found, idat = 8, None, []
    while i + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[i:i + 8])
        body = data[i + 8:i + 8 + n]
        if len(body) != n:
            raise ValueError("it is cut short")
        i += 12 + n
        if kind == b"IHDR":
            if n != 13:
                raise ValueError("its header is not a PNG's")
            found = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    if found is None or found[2] != 8 or found[3] not in CHANNELS or found[6]:
        raise ValueError("it is a PNG this does not read: 8 bits a channel, grey or colour, not interlaced")
    if w * h > MOST_PIXELS:
        raise ValueError(f"it is {w} by {h} pixels, larger than the {MOST_PIXELS:,} compared")
    bpp = CHANNELS[found[3]]
    stride = w * bpp
    want = h * (1 + stride)                     # what its header says: inflated this far and no further
    try:
        raw = zlib.decompressobj().decompress(b"".join(idat), want)
    except zlib.error as e:
        raise ValueError("its pixel data is corrupt") from e
    if len(raw) < want:
        raise ValueError("its pixel data is cut short")
    rows, prev, at = [], bytes(stride), 0
    for _ in range(h):
        kind, line = raw[at], bytearray(raw[at + 1:at + 1 + stride])
        at += 1 + stride
        if kind > 4:
            raise ValueError("its pixel data is corrupt")
        if kind == 1:                           # Sub
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif kind == 2:                         # Up
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif kind == 3:                         # Average
            for x in range(stride):
                line[x] = (line[x] + ((line[x - bpp] if x >= bpp else 0) + prev[x]) // 2) & 255
        elif kind == 4:                         # Paeth
            for x in range(stride):
                a, b = (line[x - bpp] if x >= bpp else 0), prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = bytes(line)
        rows.append(prev)
    return w, h, bpp, rows


def compare(a: bytes, b: bytes) -> Compared:
    """Frame `a` against frame `b`. Raises ValueError, saying why, for a frame `decode` does not read, or two stored
    with a different number of channels."""
    sa, sb = size(a), size(b)
    total = max(sa[0] * sa[1], sb[0] * sb[1])
    if a == b:
        return Compared((sa, sb), 0, total, None)
    wa, ha, bpp, ra = decode(a)
    wb, hb, bpp_b, rb = decode(b)
    if bpp != bpp_b:
        raise ValueError("the two frames are stored with a different number of channels")
    w, h = min(wa, wb), min(ha, hb)
    changed, first, last = 0, None, None
    for y in range(h):
        x, z = ra[y][:w * bpp], rb[y][:w * bpp]
        if x == z:
            continue
        changed += sum(x[i:i + bpp] != z[i:i + bpp] for i in range(0, w * bpp, bpp))
        first, last = (y if first is None else first), y
    changed += total - w * h                    # what only the larger frame holds
    if wa != wb:                                # every row of the wider one holds pixels the other lacks
        first, last = 0, max(ha, hb) - 1
    elif ha != hb:
        first, last = (first if first is not None else h), max(ha, hb) - 1
    return Compared((sa, sb), changed, total, (first, last) if first is not None else None)


def compare_apart(a: bytes, b: bytes) -> Compared:
    """`compare`, run in a process of its own (`python -m mandately.core.pixels`), so the stack's page goes on serving
    while it runs: at most APART at once, each given up after LONGEST seconds (TooLong). Two frames with the same bytes
    are compared here, unread. Raises ValueError, saying why, as `compare` does."""
    sa, sb = size(a), size(b)
    if a == b:
        return compare(a, b)
    src = str(Path(__file__).resolve().parents[2])      # the package's folder: a process started here imports it
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(x for x in (src, os.environ.get("PYTHONPATH")) if x)}
    with APART:
        try:
            done = subprocess.run([sys.executable, "-m", "mandately.core.pixels"], env=env, capture_output=True,
                                  input=struct.pack(">Q", len(a)) + a + b, timeout=LONGEST, check=False)
        except subprocess.TimeoutExpired as e:
            raise TooLong(f"it took longer than {LONGEST} s") from e
    try:
        got = json.loads(done.stdout)
    except ValueError:
        got = None
    if not isinstance(got, dict):
        raise ValueError(f"the comparison stopped (exit code {done.returncode})")
    if got.get("error"):
        raise ValueError(str(got["error"]))
    return Compared((sa, sb), int(got["changed"]), int(got["total"]), tuple(got["rows"]) if got.get("rows") else None)


def _main() -> int:
    """`compare_apart`'s process: two frames on standard input (the first's length in 8 bytes, then each), what
    differs as JSON on standard output, or {error}."""
    data = sys.stdin.buffer.read()
    n = struct.unpack(">Q", data[:8])[0] if len(data) >= 8 else 0
    try:
        c = compare(data[8:8 + n], data[8 + n:])
        out: dict = {"changed": c.changed, "total": c.total, "rows": list(c.rows) if c.rows else None}
    except (ValueError, MemoryError) as e:
        out = {"error": str(e) if isinstance(e, ValueError) else "it is too large to read"}
    sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
