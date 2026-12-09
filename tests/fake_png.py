"""Small PNGs for the tests of core.pixels and the look kit (STK-4844): rows of pixels written with each PNG row
filter, as a browser's screenshot is, and a frame of known pixels with one changed."""
from __future__ import annotations

import struct
import zlib

from mandately.core import pixels


def png(rows: list[list[tuple[int, ...]]], kind: int = 2, filters: tuple[int, ...] = (0,)) -> bytes:
    """A PNG of `rows` of pixels, colour type `kind`, each row written with the next of `filters` in turn."""
    bpp = pixels.CHANNELS[kind]
    raw, prev = b"", bytes(len(rows[0]) * bpp)
    for y, row in enumerate(rows):
        line = bytes(c for p in row for c in p)
        f, out = filters[y % len(filters)], bytearray()
        for x, v in enumerate(line):
            a, b = (line[x - bpp] if x >= bpp else 0), prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
            guess = [0, a, b, (a + b) // 2, a if pa <= pb and pa <= pc else b if pb <= pc else c][f]
            out.append((v - guess) & 255)
        raw += bytes([f]) + bytes(out)
        prev = line

    def chunk(name: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))
    head = struct.pack(">IIBBBBB", len(rows[0]), len(rows), 8, kind, 0, 0, 0)
    return pixels.SIGNATURE + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def frame(w: int = 6, h: int = 5, at: tuple[int, int] | None = None, kind: int = 2) -> list[list[tuple[int, ...]]]:
    n = pixels.CHANNELS[kind]
    rows = [[tuple((x * 40 + y * 7 + i * 3) % 256 for i in range(n)) for x in range(w)] for y in range(h)]
    if at:
        rows[at[1]][at[0]] = tuple(255 - v for v in rows[at[1]][at[0]])
    return rows
