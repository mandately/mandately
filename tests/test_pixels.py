"""Two frames compared pixel by pixel (core.pixels, STK-4844): every PNG row filter decoded as written, the changed
pixels and rows counted, a frame of another size counted whole, and a frame it does not read refused by why."""
from __future__ import annotations

import pytest

from fake_png import frame, png
from mandately.core import pixels


@pytest.mark.parametrize("kind", [0, 2, 4, 6])
@pytest.mark.parametrize("filters", [(0,), (1,), (2,), (3,), (4,), (0, 1, 2, 3, 4)])
def test_every_row_filter_and_colour_type_is_read_as_written(kind, filters):
    rows = frame(kind=kind)
    w, h, bpp, got = pixels.decode(png(rows, kind, filters))
    assert (w, h, bpp) == (6, 5, pixels.CHANNELS[kind])
    assert got == [bytes(c for p in row for c in p) for row in rows]


def test_the_same_frame_is_the_same_and_a_changed_pixel_is_counted_with_its_row():
    a = png(frame())
    assert pixels.compare(a, a).same and pixels.compare(a, png(frame(), filters=(4,))).same     # same pixels
    c = pixels.compare(a, png(frame(at=(2, 3)), filters=(1, 4)))
    assert (c.same, c.changed, c.total, c.rows) == (False, 1, 30, (3, 3))
    assert c.share == pytest.approx(1 / 30)


def test_a_frame_of_another_size_counts_what_only_one_holds():
    taller = pixels.compare(png(frame(h=5)), png(frame(h=7)))
    assert (taller.same, taller.changed, taller.total, taller.rows, taller.sizes) == (
        False, 12, 42, (5, 6), ((6, 5), (6, 7)))
    wider = pixels.compare(png(frame(w=6)), png(frame(w=8)))
    assert (wider.changed, wider.rows) == (10, (0, 4))


def test_a_frame_it_does_not_read_is_refused_by_why():
    with pytest.raises(ValueError, match="not a PNG"):
        pixels.compare(b"GIF89a" + bytes(30), png(frame()))
    with pytest.raises(ValueError, match="different number of channels"):
        pixels.compare(png(frame(kind=2)), png(frame(kind=6), kind=6))
    sixteen = bytearray(png(frame()))
    sixteen[24] = 16                            # the header's bit depth
    with pytest.raises(ValueError, match="8 bits a channel"):
        pixels.decode(bytes(sixteen))


def _png_of(head_w: int, head_h: int, raw: bytes) -> bytes:
    import struct
    import zlib

    def chunk(name: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))
    head = struct.pack(">IIBBBBB", head_w, head_h, 8, 2, 0, 0, 0)
    return pixels.SIGNATURE + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def test_a_frames_pixel_data_is_inflated_only_as_far_as_its_header_says():
    """Review of STK-4844 (1): a frame whose header said 10 by 10 inflated 194 KB to 200 MB."""
    import tracemalloc
    bomb = _png_of(10, 10, bytes(60_000_000))           # 60 MB of zeros, under 100 KB packed
    assert len(bomb) < 200_000
    tracemalloc.start()
    w, h, bpp, rows = pixels.decode(bomb)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert (w, h, bpp, len(rows)) == (10, 10, 3, 10) and peak < 5_000_000
    with pytest.raises(ValueError, match="cut short"):
        pixels.decode(_png_of(10, 10, bytes(100)))      # less than its 10 rows


def test_a_cut_short_or_corrupt_frame_is_refused_by_why_never_another_error():
    """Review of STK-4844 (1): struct.error, zlib.error and IndexError came out of a truncated or corrupt frame, which
    the look kit did not catch."""
    import random
    good = png(frame(w=9, h=7), 6, (0, 1, 2, 3, 4))
    for n in range(len(good)):
        try:
            pixels.decode(good[:n])
        except ValueError:
            pass
    rnd = random.Random(4844)
    for _ in range(600):
        bad = bytearray(good)
        for _ in range(rnd.randint(1, 4)):
            bad[rnd.randrange(8, len(bad))] = rnd.randrange(256)
        try:
            pixels.compare(bytes(bad), good)
        except ValueError:
            pass
    bad = bytearray(_png_of(2, 2, b"\x07" + bytes(6) + b"\x00" + bytes(6)))     # filter type 7: no such filter
    with pytest.raises(ValueError, match="corrupt"):
        pixels.decode(bytes(bad))


def test_the_page_compares_in_a_process_of_its_own_and_gives_up_after_longest(monkeypatch):
    a, b = png(frame()), png(frame(at=(2, 3)), filters=(4,))
    c = pixels.compare_apart(a, b)
    assert (c.changed, c.total, c.rows, c.sizes) == (1, 30, (3, 3), ((6, 5), (6, 5)))
    assert pixels.compare_apart(a, a).same
    with pytest.raises(ValueError, match="not a PNG"):
        pixels.compare_apart(a, b"GIF89a" + bytes(40))
    with pytest.raises(ValueError, match="different number of channels"):
        pixels.compare_apart(png(frame(kind=2)), png(frame(kind=6), kind=6))
    monkeypatch.setattr(pixels, "LONGEST", 0.001)
    with pytest.raises(pixels.TooLong, match="longer than"):
        pixels.compare_apart(a, b)
