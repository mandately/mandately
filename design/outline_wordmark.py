"""Outline the Mandately wordmark: Source Serif 4 at wght 500, opsz 32, kerned by HarfBuzz, tracking -1.5%.

Writes the wordmark alone and the lockup (mark + wordmark) for light and dark grounds, as SVG paths with no font
dependency. Usage: python outline_wordmark.py <variable font .ttf> <out dir>
"""
import io
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

TEXT, WGHT, OPSZ, TRACK = "Mandately", 500, 32, -0.015
INK = {"light": "#1F2622", "dark": "#E7ECE8"}
DOT = {"light": "#1F5243", "dark": "#4FA385"}
MARK = ('<path d="M10 34V21a6.5 6.5 0 0 1 13 0v13M23 21a6.5 6.5 0 0 1 13 0v3" fill="none" stroke="{ink}" '
        'stroke-width="4.5" stroke-linecap="round"/><circle cx="36" cy="33" r="4.5" fill="{dot}"/>')


def instance(path):
    vf = TTFont(path)
    inst = instancer.instantiateVariableFont(vf, {"wght": WGHT, "opsz": OPSZ})
    buf = io.BytesIO()
    inst.save(buf)
    return inst, buf.getvalue()


def shape(font_bytes):
    face = hb.Face(font_bytes)
    font = hb.Font(face)
    buf = hb.Buffer()
    buf.add_str(TEXT)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True, "liga": True})
    return buf.glyph_infos, buf.glyph_positions, face.upem


def outline(tt, infos, positions, upem):
    """One SVG path in font units, y flipped, baseline at 0; returns (d, width, ascent of the caps)."""
    glyph_set = tt.getGlyphSet()
    order = tt.getGlyphOrder()
    pen = SVGPathPen(glyph_set)
    x = 0
    track = TRACK * upem
    for i, (info, pos) in enumerate(zip(infos, positions)):
        name = order[info.codepoint]
        tp = TransformPen(pen, (1, 0, 0, -1, x + pos.x_offset, -pos.y_offset))
        glyph_set[name].draw(tp)
        x += pos.x_advance + (track if i < len(infos) - 1 else 0)
    cap = tt["OS/2"].sCapHeight or int(0.66 * upem)
    desc = -tt["hhea"].descent
    return pen.getCommands(), x, cap, desc


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    tt, data = instance(src)
    infos, positions, upem = shape(data)
    d, width, cap, desc = outline(tt, infos, positions, upem)
    asc = cap * 1.05                                      # room above the capital M
    height = asc + desc * 0.6                             # the y descender fits
    for theme in ("light", "dark"):
        word = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {-asc:.0f} {width:.0f} {height:.0f}" '
                f'role="img" aria-label="Mandately"><title>Mandately wordmark</title>'
                f'<path fill="{INK[theme]}" d="{d}"/></svg>\n')
        (out / f"mandately-wordmark{'-dark' if theme == 'dark' else ''}.svg").write_text(word)
        # lockup: the mark box is 1.375 font-sizes tall (44 px beside 32 px type), the gap 0.375 font-size
        fs = upem                                         # work in font units: font-size = 1 em = upem
        box = 1.375 * fs
        gap = 0.375 * fs
        scale = box / 48
        # centre the mark box on the x-height band of the wordmark
        xh = tt["OS/2"].sxHeight or int(0.48 * upem)
        box_top = -(xh / 2) - box / 2
        total_w = box + gap + width
        top = min(box_top, -asc)
        bottom = max(box_top + box, desc * 0.6)
        lock = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {top:.0f} {total_w:.0f} {bottom - top:.0f}" '
                f'role="img" aria-label="Mandately"><title>Mandately</title>'
                f'<g transform="translate(0 {box_top:.1f}) scale({scale:.4f})">{MARK.format(ink=INK[theme], dot=DOT[theme])}</g>'
                f'<path fill="{INK[theme]}" transform="translate({box + gap:.0f} 0)" d="{d}"/></svg>\n')
        (out / f"mandately-lockup{'-dark' if theme == 'dark' else ''}.svg").write_text(lock)
    print(f"upem {upem}, width {width:.0f}, cap {cap}, x-height {xh}, glyphs {len(infos)}")


if __name__ == "__main__":
    main()
