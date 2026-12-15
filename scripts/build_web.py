#!/usr/bin/env python3
"""Build the two web surfaces' generated files: mandately.ai (site/) and mandately.dev (docs/).

    python3 scripts/build_web.py            write them
    python3 scripts/build_web.py --check    exit 1, naming each file, when a generated file differs from its source
    python3 scripts/build_web.py --og       also render site/og.png (needs Playwright and its Chromium)

Generated for both: tokens.css from design/tokens.json and the icons from design/icon/. For site/ also: each page of
`SITE_PAGES` on the one frame (its head, the header and the footer), around the <main> written by hand in its file, or
the one line of an off page. For `mand admin`'s page (src/mandately/admin/, shipped in the package): tokens.css, the
favicon and the fonts. For docs/ also: the fonts
(copied from site/fonts/, where they are kept) and one HTML page per docs/*.md, written with a small Markdown reader
that knows what the docs use (headings, paragraphs, lists, tables, fenced code, code, bold, links), and
docs/search.json, the index the header's search box reads (`search_index`).

design/README.md: read every value from tokens.json, never copy a hex by hand, never edit generated CSS. The site's
variable names are the website design's (STK-2614); each maps to a token here, per theme. The dark band and the code
blocks keep the dark theme's values in both themes.
"""
from __future__ import annotations

import ast
import functools
import hashlib
import html
import json
import posixpath
import re
import struct
import sys
import textwrap
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "design"
SITE, DOCS = ROOT / "site", ROOT / "docs"
SURFACES = [SITE, DOCS]
PACK = ROOT / "src" / "mandately" / "packs" / "default"
ADMIN = ROOT / "src" / "mandately" / "admin"      # `mand admin`'s page: its own files are written by hand
METRICS = ROOT / "src" / "mandately" / "core" / "metrics.py"
ADMIN_PY = ROOT / "src" / "mandately" / "cli" / "admin.py"    # its map of verbs and words (`include_map`)
HEALTH = ROOT / "src" / "mandately" / "core" / "health.py"     # what needs a person, by kind (`include_findings`)
OVERVIEW = ROOT / "src" / "mandately" / "core" / "overview_reads.py"  # the one action that clears each kind (`ACTIONS`)
TEST_DOCS = ROOT / "tests" / "test_docs.py"     # the map of the docs (`DOCS_MAP`) and the figures (`FIGURES`)
FINDINGS = ROOT / "tests" / "findings.py"       # an example of each finding, for Health findings (`include_health`)
LEDGER = ROOT / "src" / "mandately" / "core" / "ledger.py"     # the ledger's kinds of row (`include_ledger_kinds`)
GLOSSARY = ROOT / "copy" / "glossary.md"        # the words, for Reference > Glossary (`include_glossary`)
UI_SCREENS = ROOT / "ui" / "src" / "screens"    # each screen's views and menu labels (`place`)
SCREENS = DOCS / "screens"                      # the app's own frames, written by the headless check (STK-4798)


def _test_docs(name: str):
    """A table tests/test_docs.py writes, read without importing the tests."""
    return next(ast.literal_eval(n.value) for n in ast.parse(TEST_DOCS.read_text()).body
                if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == name)


def docs_map() -> list:
    """DOCS_MAP as tests/test_docs.py writes it: each section with its landing's address and its pages, (title, address,
    kind, source, item, the pages of today that stand in for it)."""
    return _test_docs("DOCS_MAP")


def figures() -> list:
    """FIGURES as tests/test_docs.py writes it: each figure a page may name, (name, view, scenario, width, steps)."""
    return _test_docs("FIGURES")


def app_build() -> str:
    """The app build a figure is framed from: the digest of the built app's manifest (src/mandately/admin/app/), which
    names the source it was built from and every file of the build, so any change to the app changes it."""
    return hashlib.sha256((ADMIN / "app" / "manifest.json").read_bytes()).hexdigest()[:16]


def png_size(path: Path) -> tuple[int, int] | None:
    """A PNG's width and height from its header, or None for no PNG there."""
    head = path.read_bytes()[:24] if path.is_file() else b""
    return struct.unpack(">II", head[16:24]) if head[:8] == b"\x89PNG\r\n\x1a\n" else None


def md_of(address: str) -> Path:
    """The Markdown page an address of the docs is built from: /intake/consent is intake/consent.md, /intake/
    intake/index.md."""
    path = address.strip("/")
    return DOCS / f"{path + '/index' if address.endswith('/') else path}.md".lstrip("/")


def built(address: str) -> bool:
    """Whether an address of the docs is a page under docs/."""
    return md_of(address).is_file()


def folder_pages(address: str) -> list[tuple[str, str]]:
    """The pages of a folder the map names as one page (/agents-and-automation/roles/: a role's), each (its title, its
    address), in the order the folder's own page first links them, then any it links not, by name."""
    folder = DOCS / address.strip("/")
    names = sorted(p.stem for p in folder.glob("*.md") if p.stem != "index")
    linked = re.findall(r"\]\(([a-z0-9-]+)\.md[#)]", (folder / "index.md").read_text())
    order = [n for n in dict.fromkeys(linked) if n in names] + [n for n in names if n not in linked]
    return [((folder / f"{n}.md").read_text().split("\n", 1)[0].lstrip("# "), f"{address}{n}") for n in order]


def menu() -> list[tuple[str, str | None, list[tuple[str, str]]]]:
    """The docs' side menu from the map, in its order: each section with its landing's address once it is built, then
    (title, address) for each page that is built, a folder's with its pages after it, or else the pages of today that
    stand in for it."""
    def links(title: str, address: str, today: tuple) -> list[tuple[str, str]]:
        if not built(address):
            return list(today)
        return [(title, address), *(folder_pages(address) if address.endswith("/") else [])]
    return [(section, landing if built(landing) else None,
             [link for title, address, *_, today in pages for link in links(title, address, today)])
            for section, landing, pages in docs_map()]


# The docs' side menu: sections, then (title, address), from the map; a test keeps every page in it.
MENU = menu()
NAV = [(section, links) for section, _, links in MENU]
FOLDERS = {address for _, _, pages in docs_map() for _, address, *_ in pages if address.endswith("/") and built(address)}
_BASE = ""      # the folder of the page being built, for its relative links

# site variable -> the token it reads, per theme: a token name (that theme's value) or (theme, token)
ALIASES: dict[str, object] = {
    "surface": "surface", "raised": "surface-raised", "line": "line", "ink": "ink", "muted": "muted",
    "pine": "pine", "on-pine": "on-pine", "dot": "pine", "hero": "surface-hero", "band-section": "band-section",
    "pine-hover": "pine-hover", "close-soft": "pine-soft", "big-m": "mark-tint", "num": "numeral",
    "warn": "signal-warn", "critical": "signal-critical",
    "close-ink": {"light": ("light", "surface"), "dark": ("dark", "on-pine")},     # text on the pine band
    "band": ("dark", "surface"), "band-raised": ("dark", "surface-raised"), "band-line": ("dark", "line"),
    "band-ink": ("dark", "ink"), "band-muted": ("dark", "muted"), "band-key": ("dark", "pine"),
}
ICONS = ["favicon.svg", "favicon-32.png", "apple-touch-icon.png", "icon-192.png", "icon-512.png"]


def tokens() -> dict:
    return json.loads((DESIGN / "tokens.json").read_text())


def _value(colors: dict, theme: str, ref) -> str:
    if isinstance(ref, dict):
        ref = ref[theme]
    if isinstance(ref, tuple):
        theme, ref = ref
    return colors[ref][theme]


def role_colors(theme: str) -> dict[str, str]:
    """Each colour role of tokens.json `roles` with its value in a theme: the palette token it names there."""
    t = tokens()
    colors = {c["name"]: c["value"] for c in t["color"]["tokens"]}
    return {r["name"]: colors[r["value"][theme]][theme] for r in t["roles"]["color"]}


def roles_css(theme: str | None) -> str:
    """The app's role tokens (`--role-*`, ui/ reads only these): a theme's colours and shadows, or, with None, what
    every theme shares: space, radius, line widths and the type styles (`--type-<style>-size` and the rest)."""
    t = tokens()
    if theme:
        shadows = {s["name"]: s["value"][theme] for s in t["roles"]["shadow"]}
        return "".join(f"  --role-{k}: {v};\n" for k, v in {**role_colors(theme), **{f"shadow-{k}": v for k, v
                                                                                    in shadows.items()}}.items())
    values = {x["name"]: x["value"] for x in t["spacing"]["tokens"] + t["radius"]["tokens"]}
    out = [f"  --role-space-{r['name']}: {values[r['value']]};\n" for r in t["roles"]["space"]]
    out += [f"  --role-radius-{r['name']}: {values[r['value']]};\n" for r in t["roles"]["radius"]]
    out += [f"  --role-line-{r['name']}: {r['value']};\n" for r in t["roles"]["line"]]
    out += [f"  --role-size-{r['name']}: {r['value']};\n" for r in t["roles"]["size"]]
    fam = t["type"]["families"]
    for group in t["type"]["groups"]:
        for st in group["styles"]:
            n = st["name"]
            out.append(f"  --type-{n}-family: {fam[st.get('family', group['family'])]};\n")
            out.append(f"  --type-{n}-size: {st['fontSize']};\n  --type-{n}-leading: {st['lineHeight']};\n"
                       f"  --type-{n}-weight: {st['fontWeight']};\n")
            out.append(f"  --type-{n}-tracking: {st.get('letterSpacing', 'normal')};\n")
    return "".join(out)


def tokens_css() -> str:
    t = tokens()
    colors = {c["name"]: c["value"] for c in t["color"]["tokens"]}
    fam = t["type"]["families"]

    def block(theme: str) -> str:
        return ("".join(f"  --{k}: {_value(colors, theme, ref)};\n" for k, ref in ALIASES.items())
                + roles_css(theme))
    other = "".join(f"  --{x['name']}: {x['value']};\n" for x in t["spacing"]["tokens"] + t["radius"]["tokens"])
    fonts = "".join(f"  --{k}: {v};\n" for k, v in fam.items()) + roles_css(None)
    dark = block("dark")
    return ("/* Generated by scripts/build_web.py from design/tokens.json. Do not edit: change the token, then run it. */\n"
            f":root {{\n  color-scheme: light;\n{block('light')}{other}{fonts}}}\n"
            "@media (prefers-color-scheme: dark) {\n  :root:not([data-theme=\"light\"]) {\n    color-scheme: dark;\n"
            + "".join("  " + line + "\n" for line in dark.rstrip("\n").split("\n")) + "  }\n}\n"
            f":root[data-theme=\"dark\"] {{\n  color-scheme: dark;\n{dark}}}\n")


# --- docs: Markdown to pages ---------------------------------------------------------------------------------------
def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"<[^>]+>", "", text).lower()).strip("-")


def _href(url: str) -> str:
    """A link to another docs page goes to its clean address, from the folder of the page that links: intake/consent.md
    is /intake/consent, index.md is /, and from reference/rules/ classes.md is /reference/rules/classes and
    ../glossary.md is /reference/glossary."""
    m = re.fullmatch(r"((?:\.{1,2}/)*[a-z0-9/-]+)\.md(#.*)?", url)
    if not m:
        return url
    target = posixpath.normpath(posixpath.join(_BASE, m.group(1))).lstrip("./")
    folder, name = posixpath.split(target)
    address = f"/{folder}/" if name == "index" and folder else "/" if name == "index" else f"/{target}"
    return address + (m.group(2) or "")


def inline(text: str) -> str:
    codes: list[str] = []

    def keep(m: re.Match) -> str:
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"
    text = re.sub(r"`([^`]+)`", keep, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{html.escape(_href(m.group(2)))}">{m.group(1)}</a>', text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


# True once a person has run publish.sh and 0.1.0 is on PyPI. Until then the docs keep the `<!-- else -->` part of
# each `<!-- if released -->` block, and link no source or licence (the public repository is empty).
RELEASED = True
# The public repository, linked from the docs' frame and the site's once RELEASED.
REPO = "https://github.com/mandately/mandately"


def choose(text: str, released: bool | None = None) -> str:
    """Keep the `<!-- if released -->` part of each block, or its `<!-- else -->` part, ending at `<!-- end -->`."""
    released = RELEASED if released is None else released
    out, mode = [], None
    for line in text.splitlines():
        s = line.strip()
        if s == "<!-- if released -->":
            mode = "if"
        elif s == "<!-- else -->" and mode:
            mode = "else"
        elif s == "<!-- end -->" and mode:
            mode = None
        elif mode is None or (mode == "if") == released:
            out.append(line)
    return "\n".join(out)


LIST_ITEM = re.compile(r"^(\d+\.|-) (.*)")
FIGURE = re.compile(r"^<!-- figure: ([a-z0-9-]+) \| (.+?) -->$")


def figure(name: str, caption: str) -> str:
    """The app's own frame `name` (docs/screens/<name>-light.png and -dark.png) with its caption: the browser picks the
    frame of the reader's scheme."""
    size = png_size(SCREENS / f"{name}-light.png")
    dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
    words = inline(caption)
    alt = html.escape(html.unescape(re.sub(r"<[^>]+>", "", words)))
    return (f'<figure class="shot" data-figure="{name}"><picture>'
            f'<source srcset="/screens/{name}-dark.png" media="(prefers-color-scheme: dark)">'
            f'<img src="/screens/{name}-light.png" alt="{alt}"{dims} loading="lazy"></picture>'
            f'<figcaption>{words}</figcaption></figure>')
CONTAINERS = "steps|step|more|note|says|flow|ways|way|cards|card"


def _indented_next(lines: list[str], i: int) -> bool:
    """Whether the list goes on past the blank line at i: the next line with text is indented under an item (a code
    block or a list inside it), or is the next item of the same kind of list."""
    kind = next((LIST_ITEM.match(x).group(1)[0].isdigit() for x in reversed(lines[:i]) if LIST_ITEM.match(x)), None)
    after = next((x for x in lines[i:] if x.strip()), "")
    mm = LIST_ITEM.match(after)
    return after.startswith("  ") or bool(mm and mm.group(1)[0].isdigit() == kind)


def _item(item: list[str]) -> str:
    """One list item's HTML: its words alone, or, with lines indented under it, those read as Markdown (a list, a code
    block) after its first paragraph."""
    if len(item) == 1:
        return inline(item[0])
    body = markdown(item[0] + "\n" + textwrap.dedent("\n".join(item[1:])))[1]
    m = re.fullmatch(r"<p>((?:(?!</?p>).)*)</p>", body, re.S)
    return m.group(1) if m else body


def markdown(text: str) -> tuple[str, str]:
    """(title, body) for the docs' Markdown: the first heading is the title.

    Beyond plain Markdown, containers shape a long page: `::: steps` holds `::: step <title>` blocks, numbered down a
    line; `::: more <summary>` folds detail away until it is opened; `::: note` is an aside; `::: says` marks a table of
    messages. The home's parts (the DocsHome board): `::: flow` a list read across, `::: ways` holds `::: way <job>`
    blocks, each a way in under the job it serves, and `::: cards` holds `::: card <title>` blocks. They nest. A code
    fence takes a label, ```ini title="~/.config/x"```; a shell fence is "Terminal". `<!-- figure: <name> | <caption>
    -->` on its own line is the app's own frame of that name (`figure`, FIGURES in tests/test_docs.py)."""
    lines, out, title, i = text.splitlines(), [], "", 0
    item = LIST_ITEM
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif m := FIGURE.match(line.strip()):
            out.append(figure(m.group(1), m.group(2)))
            i += 1
        elif m := re.match(rf"^::: ({CONTAINERS})(?: (.+))?$", line):
            kind, label, inner, depth, i = m.group(1), (m.group(2) or "").strip(), [], 1, i + 1
            while i < len(lines):
                if re.match(rf"^::: ({CONTAINERS})\b", lines[i]):
                    depth += 1
                elif lines[i].strip() == ":::":
                    depth -= 1
                    if depth == 0:
                        break
                inner.append(lines[i])
                i += 1
            i += 1
            body = markdown("\n".join(inner))[1]
            words = inline(label)
            if kind == "step":
                out.append(f'<section class="step"><h3 id="{slug(words)}">{words}</h3>{body}</section>')
            elif kind == "more":
                out.append(f'<details class="more"><summary>{words}</summary>{body}</details>')
            elif kind == "note":
                out.append(f'<aside class="note">{body}</aside>')
            elif kind == "way":
                out.append(f'<section class="way"><p class="job">{words}</p>{body}</section>')
            elif kind == "card":
                out.append(f'<section class="card"><h3 id="{slug(words)}">{words}</h3>{body}</section>')
            else:
                out.append(f'<div class="{kind}">{body}</div>')
        elif line.startswith("```"):
            info, code, i = line[3:].strip(), [], i + 1
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            lang = info.split(" ", 1)[0] if info else ""
            named = re.search(r'title="([^"]+)"', info)
            label = named.group(1) if named else "Terminal" if lang in ("bash", "sh", "shell", "console") else ""
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            pre = f"<pre><code{cls}>{html.escape(chr(10).join(code))}</code></pre>"
            if label:                   # "Output" is what a command prints: shown, not for copying
                kind = "output" if label == "Output" else "file" if named else "shell"
                button = "" if kind == "output" else '<button class="copy" type="button" hidden>Copy</button>'
                out.append(f'<figure class="code {kind}"><figcaption><span>{html.escape(label)}</span>{button}'
                           f'</figcaption>{pre}</figure>')
            else:
                out.append(pre)
        elif m := re.match(r"^(#{1,6}) (.*)", line):
            n, words = len(m.group(1)), inline(m.group(2).strip())
            title = title or re.sub(r"<[^>]+>", "", words)
            # the title needs no address of its own: it is the page's, and a setting below may share its words
            out.append(f"<h1>{words}</h1>" if n == 1 else f'<h{n} id="{slug(words)}">{words}</h{n}>')
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]
            th = "".join(f"<th>{inline(c)}</th>" for c in head)
            trs = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body)
            out.append(f'<div class="table"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>')
        elif m := item.match(line):
            tag = "ol" if m.group(1)[0].isdigit() else "ul"
            items: list[list[str]] = []     # each item's lines; indented lines belong to the item above them
            while i < len(lines):
                mm = item.match(lines[i])
                if mm:
                    items.append([mm.group(2).strip()])
                elif items and lines[i].startswith("  "):
                    items[-1].append(lines[i])
                elif items and not lines[i].strip() and _indented_next(lines, i):
                    items[-1].append("")
                else:
                    break
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{_item(x)}</li>" for x in items) + f"</{tag}>")
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,6} |```|\||(\d+\.|-) |:::|<!-- figure: )",
                                                                       lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(para))}</p>")
    return title, "\n".join(out)


def brand_svg() -> str:
    """The mark and the wordmark, inline, in the page's ink (they follow light and dark)."""
    mark = (DESIGN / "logo" / "mandately-mark.svg").read_text()
    word = (DESIGN / "logo" / "mandately-wordmark.svg").read_text()
    d_mark = re.search(r'<path d="([^"]+)"', mark).group(1)
    circle = re.search(r"<circle ([^/]+)/>", mark).group(1)
    circle = re.sub(r'\s*fill="[^"]*"', "", circle).strip()
    view = re.search(r'viewBox="([^"]+)"', word).group(1)
    d_word = re.search(r'<path fill="[^"]+" d="([^"]+)"', word).group(1)
    return (f'<svg class="mk" viewBox="0 0 48 48" aria-hidden="true"><path d="{d_mark}" fill="none" stroke="currentColor" '
            f'stroke-width="4.5" stroke-linecap="round"/><circle {circle} class="dot"/></svg>'
            f'<svg class="wm" viewBox="{view}" role="img" aria-label="Mandately"><path fill="currentColor" d="{d_word}"/></svg>')


PAGE = """<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{page_title}</title>
<meta name="description" content="{description}">
<link rel="canonical" href="https://mandately.dev{path}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Mandately docs">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:image" content="https://mandately.ai/og.png">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preload" href="/fonts/source-serif-4.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/hanken-grotesk.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/tokens.css">
<link rel="stylesheet" href="/docs.css">
<script src="/copy.js" defer></script>
<script src="/search.js" defer></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="in bar">
<a class="brand" href="/" aria-label="Mandately docs home">{brand}<span class="tag">Docs</span></a>
<a class="search" href="/#every-section" data-index="/search.json">Search the docs</a>
<nav aria-label="Site"><a href="/getting-started/">Install</a><a href="/workspace-management/how-rules-work">Rules</a>{source_nav}<a href="https://mandately.ai">mandately.ai</a></nav>
</div></header>
<div class="in layout">
{side}
<main id="main" class="doc">
{body}
</main>
{toc}
</div>
<footer class="in foot"><a href="https://mandately.ai">mandately.ai</a>{source_foot}<!--email_off--><a href="mailto:hello@mandately.ai">hello@mandately.ai</a><!--/email_off--><span class="legal"><span>Q. Khan Consulting, trading as Mandately</span> · <span>Box G4192, Keurenplein 41, 1069 CD Amsterdam</span> · <span>KvK 97664766</span> · <span>VAT NL003528046B27</span></span></footer>
</body>
</html>
"""


# Each screen's parts of a docs page (STK-3927, src/mandately/cli/page.py): `src/mandately/admin/<screen>.md`, beside the
# screen's script, found, never listed. Each part opens with where it goes, `<!-- in docs/workspace-management/the-app.md: <slot> <order> -->`,
# and runs to the next. A screen's words in a line the page writes from every screen are `<!-- <list>: <order> <words>
# -->` (STK-3954): `read again`, in the line that lists what the watch reads again; `counted`, the menu's counts, and
# `count says`, what one counts, in the sentence about them; `area`, `<order> <Area> <words>`, an item of its area's row
# in the table of areas, the rows in the order of their first items. The page itself holds such a line for what is its
# own (the Library's views), and `<!-- area intro: <Area> <words> -->` for the words before a row's items.
PLACED = re.compile(r"^<!-- in ([a-z/.-]+): ([a-z]+) (\d+) -->\n", re.M)
LISTED = re.compile(r"^<!-- (read again|counted|count says|area): (\d+) (.+) -->\n", re.M)
INTRO = re.compile(r"^<!-- area intro: ([A-Z]\w*) (.+) -->\n", re.M)


def listed(text: str) -> tuple[str, dict[str, list[tuple[int, str]]]]:
    """`text` without its lines of the page's lists, and those lines, {list: [(order, words)]}."""
    lists: dict[str, list[tuple[int, str]]] = {}
    for m in LISTED.finditer(text):
        lists.setdefault(m.group(1), []).append((int(m.group(2)), m.group(3)))
    return LISTED.sub("", text), lists


def screen_parts() -> tuple[dict[tuple[str, str], list[str]], dict[str, list[tuple[int, str]]]]:
    """Every screen's part, {(its page, its slot): [each part, in its order]}, and the screens' lines of the page's
    lists, {list: [(order, words)]}."""
    parts: dict[tuple[str, str], list[tuple[int, str]]] = {}
    lists: dict[str, list[tuple[int, str]]] = {}
    for f in sorted(ADMIN.glob("*.md")):
        text, items = listed(f.read_text())
        for name, rows in items.items():
            lists.setdefault(name, []).extend(rows)
        placed = list(PLACED.finditer(text))
        for m, after in zip(placed, [*placed[1:], None]):
            body = text[m.end():after.start() if after else len(text)].strip("\n")
            parts.setdefault((m.group(1), m.group(2)), []).append((int(m.group(3)), body))
    return {k: [b for _, b in sorted(v)] for k, v in parts.items()}, lists


def joined(words: list[str]) -> str:
    """`a`, `a and b`, `a, b and c`."""
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def area_rows(items: list[tuple[int, str]], intros: dict[str, str]) -> str:
    """The table of areas' rows: each area with its intro and its items, `| Work | where work is ...: A, B and C |`."""
    rows: dict[str, list[str]] = {}
    for _, words in sorted(items):
        area, _, item = words.partition(" ")
        rows.setdefault(area, []).append(item)
    return "\n".join(f"| {area} | {intros[area] + ': ' if area in intros else ''}{joined(items)} |"
                     for area, items in rows.items())


def include_screens(text: str, page: str) -> str:
    """`<!-- screens: <slot> -->` on its own line becomes the parts of `page` (`docs/workspace-management/the-app.md`) the screens place in
    that slot, in their order; `<!-- read again -->` the screens' words for what the watch reads again, `<!-- counted
    -->` and `<!-- count says -->` theirs for the menu's counts, and `<!-- areas -->` on its own line the table of
    areas' rows, from the screens' lines and the page's own."""
    parts, lists = screen_parts()
    text, own = listed(text)
    intros = dict(INTRO.findall(text))
    text = INTRO.sub("", text)
    for name, rows in own.items():
        lists.setdefault(name, []).extend(rows)
    words = {name: [w for _, w in sorted(rows)] for name, rows in lists.items()}
    text = re.sub(r"^<!-- screens: ([a-z]+) -->$", lambda m: "\n\n".join(parts.get((page, m.group(1)), [])), text,
                  flags=re.M)
    text = re.sub(r"^<!-- areas -->$", lambda _: area_rows(lists.get("area", []), intros), text, flags=re.M)
    return (text.replace("<!-- read again -->", ", ".join(words.get("read again", [])))
            .replace("<!-- counted -->", joined(words.get("counted", [])))
            .replace("<!-- count says -->", " ".join(words.get("count says", []))))


def source(md: Path) -> str:
    """A page's Markdown as it is built: its own text with each screen's part in place, and the map's lists."""
    text = include_screens(md.read_text(), md.relative_to(ROOT).as_posix())
    text = include_loops(include_sections(include_map(text)))
    for include in (include_commands, include_words, include_health, include_ledger_kinds, include_glossary,
                    include_settings):
        text = include(text)
    return text


def cadence(job: dict) -> str:
    """How often a job of schedule.yml runs, in words: `every 10 minutes`, `every Friday at 09:00`, `with each pass of the
    watch`; a job that waits for its `later` issue is not built yet."""
    every, at, day = job.get("every"), job.get("at", "00:00"), job.get("day")
    said = {"day": f"every day at {at}", "week": f"every {str(day or 'monday').capitalize()} at {at}",
            "month": f"on day {day or 1} of each month at {at}"}.get(every, f"every {every}") if every else ""
    if "with" in job:
        return f"with each pass of the {job['with']}" + (f", at most {said}" if said else "")
    return said + (", not built yet" if "later" in job else "")


def include_loops(text: str) -> str:
    """`<!-- loops -->` on its own line becomes the table of every loop of the default pack, as it ships: each row of
    lifecycle.yml `reactions`, then each job of schedule.yml `jobs`, with its `title`, when it runs, its `does` and its
    rule, so a loop the pack adds or renames reaches the docs without a hand."""
    if "<!-- loops -->" not in text:
        return text
    import yaml
    reactions = (yaml.safe_load((PACK / "lifecycle.yml").read_text()) or {}).get("reactions") or {}
    jobs = (yaml.safe_load((PACK / "schedule.yml").read_text()) or {}).get("jobs") or {}
    rows = [f"| {r.get('title', n)} | on an event | {r.get('does', '')} | `lifecycle.yml` `reactions.{n}` |"
            for n, r in reactions.items()]
    rows += [f"| {j.get('title', n)} | {cadence(j)} | {j.get('does', '')} | `schedule.yml` `jobs.{n}` |"
             for n, j in jobs.items()]
    table = "| loop | when it runs | what it does | its rule |\n|---|---|---|---|\n" + "\n".join(rows)
    return re.sub(r"^<!-- loops -->$", lambda _: table, text, flags=re.M)


def include_sections(text: str) -> str:
    """`<!-- sections -->` on its own line becomes a card for each section of the docs' map, in its order, with its
    first four pages (the DocsHome board): each links its page once it is built, else the page of today that stands
    in for it, and a page with neither is named alone."""
    def card(section: str, landing: str, pages: list) -> str:
        def item(title: str, address: str, today: tuple) -> str:
            href = address if built(address) else today[0][1] if today else None
            return f"- [{title}]({href})" if href else f"- {title}"
        head = f"[{section}]({landing})" if built(landing) else section
        return "\n".join([f"::: card {head}", *(item(t, a, today) for t, a, *_, today in pages[:4]), ":::"])
    return re.sub(r"^<!-- sections -->$", lambda _: "\n".join(["::: cards", *(card(*s) for s in docs_map()), ":::"]),
                  text, flags=re.M)


def command_map() -> dict:
    """VERB_SCREENS and WORD_CONTROLS as src/mandately/cli/admin.py writes them, read without importing the package."""
    names = ("VERB_SCREENS", "WORD_CONTROLS")
    return {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(ADMIN_PY.read_text()).body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names}


def include_map(text: str) -> str:
    """`<!-- terminal-only -->` and `<!-- board-only -->` on their own lines become the `mand` verbs and the board's
    words that have no screen, each with why, in the map's order (cli/admin.py, guards 5.7 and 5.8): the page and the
    guards read one list."""
    m = command_map()

    def items(mapped: dict[str, str], reason: str, said: str) -> str:
        return "\n".join(f"- `{said}{n}`: {why[len(reason):].strip()}." for n, why in mapped.items()
                         if why.startswith(reason))
    text = re.sub(r"^<!-- terminal-only -->$", lambda _: items(m["VERB_SCREENS"], "terminal-only:", "mand "), text,
                  flags=re.M)
    return re.sub(r"^<!-- board-only -->$", lambda _: items(m["WORD_CONTROLS"], "board-only:", ""), text, flags=re.M)


def include_packs(text: str) -> str:
    """`<!-- pack: <file> -->` on its own line becomes that file from the default pack, as shipped."""
    def block(m: re.Match) -> str:
        name = m.group(1)
        return f'```yaml title=".mandately/{name}"\n' + (PACK / name).read_text().rstrip("\n") + "\n```"
    return re.sub(r"^<!-- pack: ([a-z]+\.yml) -->$", block, text, flags=re.M)


def include_files(text: str) -> str:
    """`<!-- include: <path> -->` on its own line becomes that file of the repository, from its first `##` heading on:
    the page writes its own title and opening, and the file stays the one source of the rest."""
    def block(m: re.Match) -> str:
        source = (ROOT / m.group(1)).read_text()
        return source[source.index("\n## ") + 1:].rstrip("\n")
    return re.sub(r"^<!-- include: ([A-Za-z0-9_./-]+\.md) -->$", block, text, flags=re.M)


def measures() -> dict:
    """MEASURES and HEADLINE as src/mandately/core/metrics.py writes them, read without importing the package."""
    names = ("MEASURES", "HEADLINE")
    return {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(METRICS.read_text()).body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names}


def include_measures(text: str) -> str:
    """`<!-- measures -->` becomes the table of the numbers `mand report` shows, in its order, and `<!-- measure: <key>
    -->` the heading of one number's section: each label is written once, in core/metrics.py. `<!-- measures moved:
    <page> -->` on the page the numbers left is each one's heading with a line to it on `<page>`, so its anchor still
    answers there (STK-4809: Report measures)."""
    m = measures()
    labels = dict(m["MEASURES"])
    table = "| number | in `mand headline` |\n|---|---|\n" + "\n".join(
        f"| [{label}](#{slug(label)}) | {'yes' if key in m['HEADLINE'] else 'no'} |" for key, label in m["MEASURES"])
    text = re.sub(r"^<!-- measures -->$", lambda _: table, text, flags=re.M)
    text = re.sub(r"^<!-- measure: ([a-z_]+) -->$", lambda x: f"### {labels[x.group(1)]}", text, flags=re.M)
    return re.sub(r"^<!-- measures moved: ([a-z./-]+\.md) -->$", lambda x: "\n\n".join(
        f"### {label}\n\nThis part is on its own page now: read [{label}]({x.group(1)}#{slug(label)})."
        for _, label in m["MEASURES"]), text, flags=re.M)


def _literal(path: Path, name: str):
    """A module's top-level literal by its name, read without importing the package. A dict may spread
    `**dict.fromkeys(<names>, <value>)` among its entries, as core/overview_reads.py `ACTIONS` does."""
    def value(node: ast.AST):
        if isinstance(node, ast.Dict) and None in node.keys:
            out = {}
            for k, v in zip(node.keys, node.values):
                if k is None:       # **dict.fromkeys((...), (...))
                    assert isinstance(v, ast.Call) and ast.unparse(v.func) == "dict.fromkeys", ast.unparse(v)
                    out.update(dict.fromkeys(*(ast.literal_eval(a) for a in v.args)))
                else:
                    out[ast.literal_eval(k)] = ast.literal_eval(v)
            return out
        return ast.literal_eval(node)
    return next(value(n.value) for n in ast.parse(path.read_text()).body
                if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == name)


# How Overview's What is off clears a finding, by the kind of its action in core/overview_reads.py `ACTIONS`.
CLEARS = {"issue": lambda where, label: "Open, on the issue's page",
          "job": lambda where, label: "Loops, at the watch" if where == "watch" else "Loops, at the job",
          "view": lambda where, label: label,
          "word": lambda where, label: f"{label}, said on your control issue",
          "here": lambda where, label: f"{label}, on Overview"}


def include_findings(text: str) -> str:
    """`<!-- findings count -->` becomes how many kinds of finding core/health.py `KINDS` names, and `<!-- findings -->`
    on its own line the table of them, in its order, each with the action Overview gives it (core/overview_reads.py
    `ACTIONS`) and its rule: the count and the list are the code's, never typed (STK-4806)."""
    kinds, actions = _literal(HEALTH, "KINDS"), _literal(OVERVIEW, "ACTIONS")

    def row(kind: str) -> str:
        how, where, label = actions.get(kind, ("out", "grafana", "Grafana"))
        clears = CLEARS.get(how, lambda where, label: label)(where, label)
        return f"| `{kind}` | {clears} | `core/health.py` `health.{kind}` |"
    table = "| finding | what clears it on Overview | its rule |\n|---|---|---|\n" + "\n".join(row(k) for k in kinds)
    text = re.sub(r"^<!-- findings -->$", lambda _: table, text, flags=re.M)
    return text.replace("<!-- findings count -->", str(len(kinds)))


# --- Reference: the pages read from the code (STK-3670 design call 6, STK-4809) -------------------------------------
def _package():
    """Mandately's package from this checkout's src/, for what only its code says: who may say a word, where a screen
    holds a verb or a word, a schema's keys and an example finding's line. Imported only by a page that asks for it."""
    src = str(ROOT / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    import mandately
    return mandately


def _cell(text: str) -> str:
    """Text as one table cell: on one line, and a `|` read as words, as the docs' reader splits a row on each one."""
    return " ".join(str(text).split()).replace("|", " or ")


def views() -> dict[str, dict]:
    """Every view of the app (ui/src/screens/<name>/screen.json), by its key."""
    out: dict[str, dict] = {}
    for f in sorted(UI_SCREENS.glob("*/screen.json")):
        out.update(json.loads(f.read_text())["views"])
    return out


# A view no menu entry names, said as the app reaches it.
PAGES_OF = {"issue:page": "an issue's page", "look:page": "a look's page", "finding:page": "a finding's page"}


def _under_settings() -> list[str]:
    """The areas a place in words puts under Settings (ui/src/shell/screens.ts `UNDER_SETTINGS`, as the app's `placeOf`)."""
    ts = UI_SCREENS.parent / "shell" / "screens.ts"
    found = re.search(r"UNDER_SETTINGS = (\[[^\]]*\])", ts.read_text()) if ts.is_file() else None
    return json.loads(found.group(1)) if found else []


def place(view: str) -> str:
    """Where a view is in the app, as its menu says it: `Settings > Company > People and rights` (the settings menu's
    areas under Settings, `_under_settings`), `Reports > Record > Retention` for a tab of Record, `an issue's page` for
    a page no menu entry names."""
    every = views()
    key = view if view in every else next((k for k in every if k.startswith(view + ":<")), view)
    v = every.get(key) or {}
    if view in PAGES_OF or key.split(":<")[0] in PAGES_OF:
        return PAGES_OF.get(view) or PAGES_OF[key.split(":<")[0]]
    if v.get("menu"):
        m = v["menu"]
        parts = [p for p in ("Settings" if m.get("area") in _under_settings() else "", m.get("area"), m.get("label")) if p]
        return " > ".join(p for i, p in enumerate(parts) if i == 0 or p != parts[i - 1])
    if v.get("under"):
        return f"{place(v['under'])} > {v['path'].rstrip('/').rsplit('/', 1)[-1].replace('-', ' ').capitalize()}"
    return view


def _held(declared: str) -> dict[str, str]:
    """{verb or word: the view of the screen cli/admin.py names for it that holds it} (guards 5.7 and 5.8)."""
    _package()
    from mandately.cli import admin, page
    mapped = admin.VERB_SCREENS if declared == "verbs" else admin.WORD_CONTROLS
    screens = {s.name: getattr(s, declared) for s in page.found()}
    return {n: screens.get(screen, {}).get(n, "") for n, screen in mapped.items() if screen in screens}


def _in_app(name: str, mapped: dict[str, str], held: dict[str, str], reason: str) -> str:
    """Where `name` is in the app: the place of the view that holds it, or `terminal only` / `board only` and why,
    the app called the app, as the glossary says, where cli/admin.py's reason says the page."""
    why = mapped[name]
    if why.startswith(reason):
        said = re.sub(r"\b(?:this|the) page\b", "the app", why[len(reason):].strip())
        return f"{reason[:-1].replace('-', ' ')}: {said}"
    return place(held[name]) if held.get(name) else why


def include_commands(text: str) -> str:
    """`<!-- commands -->` on its own line becomes the table of every `mand` verb in `mand --help`'s order
    (cli/__init__.py `HOMES`), with its help (`VERBS`) and where the app holds it and each of its parts (cli/admin.py
    `VERB_SCREENS`, the screen's `verbs`), or why it stays in the terminal: a new verb reaches the page with its
    line."""
    if "<!-- commands -->" not in text:
        return text
    _package()
    from mandately import cli
    from mandately.cli import admin
    held = _held("verbs")

    def row(verb: str) -> str:
        does = cli.VERBS.get(verb) or "the hook of an earlier version, which answers nothing now"
        parts = [n for n in admin.VERB_SCREENS if n == verb or n.startswith(verb + " ")]
        cells = [(f"`{n[len(verb) + 1:]}`: " if n != verb else "")
                 + _in_app(n, admin.VERB_SCREENS, held, "terminal-only:") for n in parts]
        return f"| `mand {verb}` | {_cell(does[0].upper() + does[1:])} | {_cell('; '.join(cells))} |"
    table = "| command | what it does | in the app |\n|---|---|---|\n" + "\n".join(row(v) for v in cli.HOMES)
    return re.sub(r"^<!-- commands -->$", lambda _: table, text, flags=re.M)


def who_may(word: str) -> str:
    """Who may say a board word, as the engine reads it: the right core/commands.py `COMMANDS` gives a command, or a
    lever of core/control.py its own (`right`; the quiet period's answers the owner's), then core/policy.py `RIGHTS`
    for a right people.yml may leave out, read as the right it stands for until people.yml names it."""
    _package()
    from mandately.core import commands, control, incidents, policy
    if word in commands.COMMANDS:
        right = commands.COMMANDS[word]
    elif word in (*incidents.ACTS, incidents.OPENS):
        right = incidents.PROD                  # a person's word on an incident (core/incidents.py `heard`)
    else:
        w = control.parse(word) or control.parse(word.split()[0])
        right = "owner" if w.lever == "quiet" else control.right(w)
    if right == "owner":
        return "the owner"
    if right not in policy.RIGHTS:
        return f"the owner, and anyone under `roles.{right}`"
    stands = policy.RIGHTS[right]
    if stands is None:
        return f"anyone `people.yml` names, or the owner and anyone under `roles.{right}` once you name it"
    return f"the owner, and anyone under `roles.{stands}`, or under `roles.{right}` once you name it"


def include_words(text: str) -> str:
    """`<!-- words -->` on its own line becomes the table of every word a person says on the board (cli/admin.py
    `WORD_CONTROLS`, guard 5.8: core/commands.py's commands, core/control.py's levers and core/incidents.py's words on an
    incident, each form once), with who may say it (`who_may`) and the control the app gives it, or why it stays on the
    board; a command links its section, an incident's word its own, a lever the control issue's."""
    if "<!-- words -->" not in text:
        return text
    _package()
    from mandately.cli import admin
    from mandately.core import commands, incidents
    held = _held("words")
    on = lambda w: slug(w) if w in commands.COMMANDS else "on-an-incident" if w in (*incidents.ACTS, incidents.OPENS) \
        else "the-control-issue"                                                                  # noqa: E731
    rows = [f"| [`{w}`](#{on(w)}) | {who_may(w)} | "
            f"{_cell(_in_app(w, admin.WORD_CONTROLS, held, 'board-only:'))} |" for w in admin.WORD_CONTROLS]
    table = "| word | who may say it (`people.yml`) | in the app |\n|---|---|---|\n" + "\n".join(rows)
    return re.sub(r"^<!-- words -->$", lambda _: table, text, flags=re.M)


def _load(path: Path, name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


EXAMPLE_NOW = "2026-11-25T09:00:00+00:00"       # the time tests/findings.py's examples are read at, as its test reads


def include_health(text: str) -> str:
    """`<!-- health findings -->` on its own line becomes the table of every kind of finding core/health.py `KINDS`
    names, in its order: the line core/lines.py `health_line` writes for the first example of it in
    tests/findings.py, and the action Overview gives it (core/overview_reads.py `ACTIONS`). A kind with no example has
    no line here, and tests/test_dashboards.py fails on it."""
    if "<!-- health findings -->" not in text:
        return text
    from datetime import datetime
    _package()
    from mandately.core import lines as core_lines
    kinds, actions = _literal(HEALTH, "KINDS"), _literal(OVERVIEW, "ACTIONS")
    lines: dict[str, str] = {}
    for f in _load(FINDINGS, "findings").every_finding():
        lines.setdefault(f.kind, core_lines.health_line(f, datetime.fromisoformat(EXAMPLE_NOW), 24))

    def row(kind: str) -> str:
        how, where, label = actions.get(kind, ("out", "grafana", "Grafana"))
        return f"| `{kind}` | {_cell(lines.get(kind, ''))} | {CLEARS.get(how, lambda w, lb: lb)(where, label)} |"
    table = "| finding | what it says, for example | what clears it on Overview |\n|---|---|---|\n" + "\n".join(
        row(k) for k in kinds)
    return re.sub(r"^<!-- health findings -->$", lambda _: table, text, flags=re.M)


# The lifecycle.yml block a kind of row moves through, where its name differs: a change's row is `land`
# (core/policy.py `_limits`).
BLOCK_OF = {"land": "change"}


def include_ledger_kinds(text: str) -> str:
    """`<!-- ledger kinds -->` on its own line becomes the table of every kind of row core/ledger.py `KINDS` names, in
    its order, each with the states the default pack's lifecycle.yml gives it and the block they are in, or Mandately's
    own where your rules give it none."""
    if "<!-- ledger kinds -->" not in text:
        return text
    import yaml
    life = yaml.safe_load((PACK / "lifecycle.yml").read_text()) or {}

    def row(kind: str) -> str:
        block = BLOCK_OF.get(kind, kind)
        states = (life.get(block) or {}).get("states") if isinstance(life.get(block), dict) else None
        if not states:
            return f"| `{kind}` | Mandately's own | `core/ledger.py` `KINDS` |"
        names = ([s.get("state") if isinstance(s, dict) else s for s in states] if isinstance(states, list)
                 else list(states))
        return f"| `{kind}` | {', '.join(f'`{n}`' for n in names)} | `lifecycle.yml` `{block}.states` |"
    table = "| kind | its states in the default pack | its rule |\n|---|---|---|\n" + "\n".join(
        row(k) for k in _literal(LEDGER, "KINDS"))
    return re.sub(r"^<!-- ledger kinds -->$", lambda _: table, text, flags=re.M)


def glossary() -> list[tuple[str, str]]:
    """copy/glossary.md's terms with their meanings: its first two columns. Its third, the words never to use, is the
    copy lint's and never published."""
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in GLOSSARY.read_text().splitlines()
            if line.startswith("| ")]
    return [(term, meaning) for term, meaning, *_ in rows[1:]]


def include_glossary(text: str) -> str:
    """`<!-- glossary -->` on its own line becomes the glossary's terms and meanings, in its order, as a table."""
    if "<!-- glossary -->" not in text:
        return text
    table = "| word | what it means |\n|---|---|\n" + "\n".join(f"| **{t}** | {m} |" for t, m in glossary())
    return re.sub(r"^<!-- glossary -->$", lambda _: table, text, flags=re.M)


def setting_rows(name: str) -> list[tuple[str, dict]]:
    """Each key a rules file's schema names, as guard 5.12 walks it (cli/admin.py `schema_kids`), with its node: its
    path as a team writes it, a table's row by its name column (`zones.<zone>.match`), a list's row as `[]` and an open
    mapping's entry as `<name>`; a table's name and value columns are the row's own, and no key of their own."""
    _package()
    from mandately.cli import admin
    from mandately.core import schema
    out: list[tuple[str, dict]] = []

    def walk(node: dict, at: str, columns: tuple = ()) -> None:
        for k, kid in admin.schema_kids(node).items():
            if k == admin.ROW:
                here = f"{at}.<{node['x-map']}>" if node.get("x-map") else f"{at}[]"
            else:
                here = f"{at}.{'<name>' if k == admin.ENTRY else k}" if at else k
            if k not in (admin.ROW, admin.ENTRY) and k not in columns:
                out.append((here, kid))
            columns_ = (node.get("x-map"), node.get("x-map-value")) if node.get("x-map") and k == admin.ROW else ()
            walk(kid, here, columns_)
    walk(schema.expanded(name) or {}, "")
    return out


def include_settings(text: str) -> str:
    """`<!-- settings: <file> -->` on its own line becomes the table of every setting of that rules file, from its
    schema (src/mandately/admin/schemas/): each key with the title and the help the app shows on its field, and what
    happens while it is not set, so the page and the app say one thing and a new key reaches both."""
    def table(m: re.Match) -> str:
        rows = []
        for key, node in setting_rows(m.group(1)):
            help_ = node.get("description") or ""
            kinds = [v for v in node.get("enum") or () if isinstance(v, str)]
            if kinds:
                help_ += f" One of {joined([f'`{v}`' for v in kinds]).replace(' and ', ' or ')}."
            unset = node.get("x-unset")
            if unset:
                help_ += f" Not set: {unset}"
            rows.append(f"| `{key}` | {_cell(node.get('title') or key)} | {_cell(help_)} |")
        return "| setting | in the app | what it does |\n|---|---|---|\n" + "\n".join(rows)
    return re.sub(r"^<!-- settings: ([a-z]+\.yml) -->$", table, text, flags=re.M)


def address(md: Path) -> str:
    rel = md.relative_to(DOCS).with_suffix("").as_posix()
    if rel == "index":
        return "/"
    return f"/{rel[:-len('index')]}" if rel.endswith("/index") else f"/{rel}"


def sub(href: str, folders: list[str]) -> str:
    """` class="sub"` for a page of a folder the menu lists above it (a role's under Roles), which it sets in."""
    return ' class="sub"' if any(href != f and href.startswith(f) for f in folders) else ""


def side_nav(path: str) -> str:
    groups = []
    current = ' aria-current="page"'
    for section, landing, links in MENU:
        folders = [href for _, href in links if href in FOLDERS]
        items = "".join(f'<li{sub(href, folders)}><a href="{href}"{current if href == path else ""}>{html.escape(t)}</a>'
                        "</li>" for t, href in links)
        head = (f'<a href="{landing}"{current if landing == path else ""}>{html.escape(section)}</a>' if landing
                else html.escape(section))
        groups.append(f"<p>{head}</p><ul>{items}</ul>")
    return f'<nav class="side" aria-label="Docs">{"".join(groups)}</nav>'


def unique_ids(body: str) -> str:
    """A heading whose address repeats one above it on the page gets `-2`, `-3`, ... after it, as GitHub does: `## Asks`
    keeps `#asks`, and the setting `asks` below it is `#asks-2`, so each address leads to one place."""
    seen: dict[str, int] = {}

    def one(m: re.Match) -> str:
        seen[m.group(1)] = seen.get(m.group(1), 0) + 1
        n = seen[m.group(1)]
        return f'id="{m.group(1)}"' if n == 1 else f'id="{m.group(1)}-{n}"'
    return re.sub(r'\bid="([^"]+)"', one, body)


@functools.lru_cache(maxsize=None)
def content(md: Path) -> tuple[str, str]:
    """(title, body) of a docs page as it is built: read once a run, for its page and for the search index."""
    global _BASE
    folder = md.relative_to(DOCS).parent.as_posix()
    _BASE = "" if folder == "." else folder
    title, body = markdown(include_findings(include_measures(include_files(include_packs(choose(source(md)))))))
    return title, unique_ids(body)


def page(md: Path) -> str:
    title, body = content(md)
    first = re.search(r"<p>(.*?)</p>", body, re.S)
    description = re.sub(r"<[^>]+>", "", first.group(1)) if first else title
    if len(description) > 160:
        description = description[:157].rsplit(" ", 1)[0] + "..."
    path = address(md)
    repo = REPO
    sections = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body)
    toc = ('<nav class="toc" aria-label="On this page"><p>On this page</p><ul>'
           + "".join(f'<li><a href="#{a}">{t}</a></li>' for a, t in sections) + "</ul></nav>") if len(sections) > 2 else ""
    return PAGE.format(title=html.escape(title), description=html.escape(description), path=path, brand=brand_svg(),
                       body=body, toc=toc, side=side_nav(path), page_title="Mandately docs" if path == "/" else f"{html.escape(title)}: Mandately docs",
                       source_nav=f'<a href="{repo}">Source</a>' if RELEASED else "",
                       source_foot=f'<a href="{repo}">Source</a><a href="{repo}/blob/main/LICENSE">Licence</a>' if RELEASED
                       else "")


# A page names its stylesheets, scripts and search index with a version from their contents, so a browser that kept an
# old one (Cloudflare lets it keep one for 4 hours) fetches the new one as soon as the page changes.
ASSET = re.compile(r'(href|src|data-index)="/(tokens\.css|docs\.css|styles\.css|pages\.css|copy\.js|search\.js|search\.json)'
                   r'(?:\?v=[0-9a-f]+)?"')


def versioned(page_html: str, surface: Path, made: dict[str, bytes] | None = None) -> str:
    """Each asset link with its file's version: a file this build writes (`made`, by name) by what it writes."""
    made = {"tokens.css": tokens_css().encode(), **(made or {})}

    def stamp(m: re.Match) -> str:
        name = m.group(2)
        data = made[name] if name in made else (surface / name).read_bytes()
        return f'{m.group(1)}="/{name}?v={hashlib.sha256(data).hexdigest()[:10]}"'
    return ASSET.sub(stamp, page_html)


def _text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


SEARCH_WORDS = 20       # the words of a page's opening the index keeps, enough to tell two pages apart


def search_slug(words: str) -> str:
    """The address search.js gives a heading from its words, as `slug` gives it from plain text."""
    return re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")


def search_index() -> bytes:
    """docs/search.json, what the header's 'Search the docs' box searches (search.js): an entry for each page of the
    docs' map that is built, in the map's order (a section's landing, its pages, a folder's pages after it), as
    [address, title, section, the first words of its opening, its h2 and h3 headings]. A heading is its words, or
    [its address, its words] where the address is not `search_slug` of the words (a second `asks`, `asks-2`), so the
    index stays small: it loads with each page. A page the map names that is not built yet has no entry: the menu
    lists it nowhere either."""
    entries = []

    def entry(address: str, section: str) -> None:
        title, body = content(md_of(address))
        first = re.search(r"<p>(.*?)</p>", body, re.S)
        words = _text(first.group(1)).split() if first else []
        heads = [(a, _text(t)) for a, t in re.findall(r'<h[23] id="([^"]+)">(.*?)</h[23]>', body)]
        entries.append([address, html.unescape(title), section,
                        " ".join(words[:SEARCH_WORDS]) + (" ..." if len(words) > SEARCH_WORDS else ""),
                        [t if a == search_slug(t) else [a, t] for a, t in heads]])
    for section, landing, pages in docs_map():
        if built(landing):
            entry(landing, section)
        for _, address, *_ in pages:
            if built(address):
                entry(address, section)
                for _, sub_address in folder_pages(address) if address.endswith("/") else []:
                    entry(sub_address, section)
    return (json.dumps(entries, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def email_off(page_html: str) -> str:
    """Every email address in a page's text inside <!--email_off--> ... <!--/email_off-->. Cloudflare's Email Address
    Obfuscation otherwise swaps it, even inside code, for "[email protected]" and a script (blocked on mandately.ai by
    its content security policy). Tags and addresses already inside the markers are left as they are."""
    out, inside = [], False
    for part in re.split(r"(<[^>]*>)", page_html):
        if part == "<!--email_off-->":
            inside = True
        elif part == "<!--/email_off-->":
            inside = False
        elif not inside and not part.startswith("<"):
            part = EMAIL.sub(lambda m: f"<!--email_off-->{m.group()}<!--/email_off-->", part)
        out.append(part)
    return "".join(out)


# mandately.ai's pages (STK-3671, UI37), one list: each page's address, its title, on or off, and for an off page what
# publishes it, in the page's words (`when`), and the claims.md line or the event that keeps it off (`why`, never shown;
# tests/test_site.py reads both). The build writes each page's frame (its head, the header and the footer) around the
# <main> written by hand in site/<page>.html; an off page's <main> is written from the list: not published yet and what
# publishes it, with a link home, noindex, and no link to it from any page. Turning a page on is `on=True` here, with
# its <main> written, and the header and footer link it from then on. Home is at / (index.html) since STK-3672's switch
# (STK-5157): today's page retired, and tests/test_site.py reads it from git for its parity table and frames; its old
# address /home is a line of site/_redirects. Cloudflare Pages serves /how-it-works from how-it-works.html, as
# tests/conftest.py's server does.
class SitePage(NamedTuple):
    name: str               # its frames: site-<name>-<scheme>-<width>.png
    address: str
    title: str
    on: bool
    description: str = ""   # an on page's sharing and search line
    when: str = ""          # an off page: what publishes it, its one line
    why: str = ""           # an off page: "claims.md: <the line>", or the event and the item that turns it on

    @property
    def file(self) -> str:
        return "index.html" if self.address == "/" else self.address.strip("/") + ".html"


NOT_FOUND = "404"
SITE_PAGES = [
    SitePage("home", "/", "Home", True,
             description="Mandately keeps your team's rules as files in your repo. Agents work inside them, you decide "
                         "only what the rules leave open, and every decision lands on one ledger."),
    SitePage("how-it-works", "/how-it-works", "How it works", True,
             description="Your rules decide, and you are asked only at the edge: day 1, the first week, every day and "
                         "over time, each with the app's own screen, and how we work."),
    SitePage("security", "/security", "Security and data", True,
             description="What Mandately reads and writes, where it keeps the record, and how to report a problem."),
    SitePage("open-core", "/open-core", "Open core", True,
             description="Which licence covers which part, what is free to run, what is commercial, and how prices are set."),
    SitePage("stackable", "/stackable", "How we run Stackable", True,
             description="This is how we run Stackable, our own company: our numbers, each with its source and window."),
    SitePage("changelog", "/changelog", "Changelog", RELEASED,
             description="Each version of Mandately: what changed, and what an upgrade does to your ledger and your rules.",
             when="It is published with the first version, 0.1.0.",
             why="0.1.0 is published (STK-2618), the RELEASED that switches the docs' released blocks (STK-4822)"),
    SitePage("contact", "/contact", "Contact", True,
             description="Talk to the founder: questions about Mandately, the licence or your setup."),
    SitePage("legal", "/legal", "Legal", True,
             description="What the licence lets you do, who holds the name, and who runs this site."),
    SitePage("pricing", "/pricing", "Pricing", False, when="It is published when the prices are set.",
             why='claims.md: Prices, until they are set (04_decisions "price and unit").'),
    SitePage("standards", "/standards", "Standards", False,
             when="It is published when a lawyer has read the mapping and each standard's column is published.",
             why="claims.md: each standard only after the lawyer's read of the mapping and its column published, on "
                 "a person's word on STK-3020's line"),
    SitePage("customers", "/customers", "Customers", False,
             when="It is published when a customer agrees in writing to publish its trial's report.",
             why="claims.md: Anything about a customer or a trial, named or anonymised"),
    SitePage("hosted", "/hosted", "Hosted", False, when="It is published when a hosted version runs.",
             why="claims.md: Hosting in the EU, a hosted version, or uptime, until it runs."),
    SitePage("works-with", "/works-with", "Works with", False,
             when="It is published when Mandately's plugin exists and its listing is live.",
             why="claims.md: A plugin for an agent tool or its listing, until it exists and its listing is live "
                 "(STK-2625, after 0.1.0)."),
    SitePage(NOT_FOUND, "/404", "Page not found", True, description="The address may be mistyped, or the page has moved."),
]
PAGE_OF = {p.name: p for p in SITE_PAGES}

# The canvas's WebHome frame: a link names a page of the list (shown only while it is on) or an address elsewhere.
INSTALL = ("Read the install guide", "https://mandately.dev/install")
# Source and Licence are the public repository's, as the docs' frame links them, once RELEASED (STK-5342).
SOURCE = [("Source", REPO)] if RELEASED else []
HEADER = [("How it works", "how-it-works"), ("Security", "security"), ("Open core", "open-core"),
          ("Stackable", "stackable"), ("Docs", "https://mandately.dev"), *SOURCE]
FOOTER = [("Product", [("How it works", "how-it-works"), ("Security and data", "security"), ("Open core", "open-core"),
                       *SOURCE, *([("Licence", f"{REPO}/blob/main/LICENSE")] if RELEASED else []),
                       ("Changelog", "changelog")]),
          ("Learn", [("Docs", "https://mandately.dev"), ("Install guide", "https://mandately.dev/install"),
                     ("How we run Stackable", "stackable")]),
          ("Company", [("Contact", "contact"), ("Legal", "legal"), ("hello@mandately.ai", "mailto:hello@mandately.ai")])]
BUSINESS = ("Q. Khan Consulting, trading as Mandately", "Box G4192, Keurenplein 41, 1069 CD Amsterdam", "KvK 97664766",
            "VAT NL003528046B27")       # BW 3:15d, on every page


def site_links(links: list[tuple[str, str]], here: str, cls: str = "") -> str:
    out = []
    for label, to in links:
        if ":" not in to and not PAGE_OF[to].on:
            continue
        href = to if ":" in to else PAGE_OF[to].address
        attrs = (f' class="{cls}"' if cls else "") + f' href="{href}"' + (' aria-current="page"' if to == here else "")
        a = f"<a{attrs}>{html.escape(label)}</a>"
        out.append(f"<!--email_off-->{a}<!--/email_off-->" if to.startswith("mailto:") else a)
    return "".join(out)


def site_header(here: str) -> str:
    install = f'<a class="btn primary small act" href="{INSTALL[1]}">{INSTALL[0]}</a>'
    return (f'<header class="hero-band top"><div class="in"><nav class="site" aria-label="Main">'
            f'<a class="brand" href="/" aria-label="Mandately home">{brand_svg()}</a>{site_links(HEADER, here, "l")}'
            f'{install}<details class="menu"><summary class="btn small">Menu</summary><div class="menu-list">'
            f'{site_links(HEADER, here)}<a href="{INSTALL[1]}">{INSTALL[0]}</a></div></details></nav></div></header>')


def site_footer(here: str) -> str:
    cols = "".join(f'<div class="col"><p class="eyebrow">{head}</p>{site_links(links, here)}</div>'
                   for head, links in FOOTER if site_links(links, here))
    legal = " · ".join(f"<span>{d}</span>" for d in BUSINESS)
    return (f'<footer class="foot"><div class="in"><div class="cols"><a class="brand" href="/" aria-label="Mandately home">'
            f'{brand_svg()}</a><div class="groups">{cols}</div></div><p class="legal">{legal}</p></div></footer>')


# The Changelog (the canvas's WebChangelog) is the docs' Changelog, written once: docs/reference/changelog.md's versions
# table and each version's `## <version>` section. Its <main> is written here, never by hand, and it is on with RELEASED.
CHANGELOG = DOCS / "reference" / "changelog.md"
DOCS_SITE = "https://mandately.dev"
UPGRADES = ("Read the upgrade guide", f"{DOCS_SITE}/workspace-management/upgrades")


def changelog() -> list[tuple[str, str, str, str]]:
    """(version, ledger schema, rules format, its section's Markdown) for each row of the versions table, in its order;
    a row without its section, or a version's section without its row, stops the build."""
    text = choose(CHANGELOG.read_text())
    rows = re.findall(r"^\| (\d+\.\d+\.\d+) \| (\d+) \| (\d+) \|$", text, re.M)
    notes = dict(re.findall(r"^## (\d+\.\d+\.\d+)\n(.*?)(?=^## |\Z)", text, re.M | re.S))
    if [v for v, *_ in rows] != list(notes):
        raise SystemExit(f"{CHANGELOG.relative_to(ROOT) if CHANGELOG.is_relative_to(ROOT) else CHANGELOG}: the versions table names {[v for v, *_ in rows]} and its "
                         f"sections {list(notes)}: each version is one row and one `## <version>` section, in order")
    return [(v, schema, fmt, notes[v].strip()) for v, schema, fmt in rows]


CODE_LINE = 24      # characters: a code span this short stays on one line (`mand upgrade --apply`)


def unbroken(body: str) -> str:
    """A browser breaks a line after a hyphen, inside `--apply` too: a short code span keeps to one line, a longer one
    breaks only at its spaces, so a command or key is never split inside a word."""
    def one(m: re.Match) -> str:
        words = m.group(1)
        if len(html.unescape(words)) <= CODE_LINE:
            return f'<code class="nw">{words}</code>'
        return "<code>" + re.sub(r"(\S*-\S*)", r'<span class="nw">\1</span>', words) + "</code>"
    return re.sub(r"<code>(.*?)</code>", one, body)


def changelog_main() -> str:
    """Each version, the newest first, with what changed and what its upgrade does, read as the docs' page reads them;
    a link to another docs page goes to mandately.dev."""
    global _BASE
    _BASE = CHANGELOG.parent.relative_to(DOCS).as_posix()
    versions = []
    for v, schema, fmt, notes in reversed(changelog()):
        body = unbroken(re.sub(r'href="/', f'href="{DOCS_SITE}/', markdown(notes)[1]))
        versions.append(f'  <section class="version" id="v{slug(v)}"><div class="vhead"><h2>{v}</h2>'
                        f'<p class="vmeta">Ledger schema {schema} · rules format {fmt}</p></div>\n'
                        f'  <div class="notes">{body}</div></section>')
    return (f'<main id="main">\n<div class="band hero-band page-hero"><div class="in stackv">\n'
            f'  <p class="eyebrow">Changelog</p>\n  <h1 class="sh">What changed, version by version</h1>\n'
            f'  <p class="lede">Each version of Mandately: what changed for your team, and what an upgrade does to your '
            f'ledger and your rules.</p>\n'
            f'  <div class="ctas"><a class="btn primary" href="{UPGRADES[1]}">{UPGRADES[0]}</a></div>\n</div></div>\n\n'
            f'<div class="band stone"><div class="in stackv versions">\n' + "\n".join(versions) + "\n"
            f'  <p class="src">The same list as the docs\' <a href="{DOCS_SITE}/reference/changelog">Changelog</a>, '
            f'written once in the repository.</p>\n</div></div>\n</main>')


BUILT = {"changelog": changelog_main}     # an on page whose <main> the build writes from its source


def off_main(p: SitePage) -> str:
    return (f'<main id="main" class="band notice"><div class="in stackv">\n  <h1 class="sh">This page is not published yet.</h1>\n'
            f'  <p class="sub">{p.when}</p>\n  <div class="ctas"><a class="btn primary" href="/">Go to the home page</a></div>\n'
            f'</div></main>')


SITE_HEAD = """<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Mandately: {title}</title>
<meta name="description" content="{description}">
{index}<meta property="og:type" content="website">
<meta property="og:site_name" content="Mandately">
<meta property="og:title" content="Mandately: {title}">
<meta property="og:description" content="{description}">
<meta property="og:image" content="https://mandately.ai/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="The Mandately mark and name">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preload" href="/fonts/source-serif-4.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/hanken-grotesk.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/tokens.css">
<link rel="stylesheet" href="/styles.css">
<link rel="stylesheet" href="/pages.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
"""


# The frame as a page carries it: each tag the next tag follows ends its line just before its `>` (or `/>`), where a
# line break is the space a tag may hold, so a page reads to the browser exactly as it would on one line. A frame
# change on main is then a few short lines away from a page's own: the line before its <main> is always `></header>`
# and the one after its </main> `<footer class="foot"`, so the lines next to a change to the <main> stay the same over
# a merge of main (core.engine `lines_of`, STK-5204), and a page's diff carries a few lines of the frame, not 21 KB.
FRAME_TAG = re.compile(r"(<[a-zA-Z/][^<>]*?)(/?>)(?=<)")


def stacked(frame: str) -> str:
    return FRAME_TAG.sub(r"\1\n\2", frame)


def site_page(p: SitePage) -> str:
    """The page on the frame: an on page's <main> as written in its file (a `BUILT` page's from its source), an off
    page's from the list."""
    if p.on and p.name in BUILT:
        main = BUILT[p.name]()
    elif p.on:
        f = SITE / p.file
        found = re.search(r"<main\b.*?</main>", f.read_text(), re.S) if f.is_file() else None
        if not found:
            raise SystemExit(f"site/{p.file}: SITE_PAGES has {p.name} on, and its file holds no <main> to frame")
        main = found.group()
    else:
        main = off_main(p)
    indexed = p.on and p.name != NOT_FOUND
    index = (f'<link rel="canonical" href="https://mandately.ai{p.address}">\n'
             f'<meta property="og:url" content="https://mandately.ai{p.address}">\n') if indexed \
        else '<meta name="robots" content="noindex">\n'
    head = SITE_HEAD.format(title=html.escape(p.title), description=html.escape(p.description if p.on else p.when),
                            index=index)
    return f"{head}{stacked(site_header(p.name))}\n{main}\n{stacked(site_footer(p.name))}\n</body>\n</html>\n"


# The app's own frames a site page shows (UI38): the headless check writes them under docs/screens/ (STK-4798), and the
# site is its own deploy that loads nothing from elsewhere, so each frame a page names as /screens/<name>.png is copied
# into site/screens/, generated and never edited, as site/fonts is copied into docs/fonts.
SITE_SCREEN = re.compile(r'(?:src|srcset)="/screens/([a-z0-9-]+\.png)"')


def site_screens(pages: list[str]) -> dict[Path, bytes]:
    out = {}
    for name in sorted({n for text in pages for n in SITE_SCREEN.findall(text)}):
        if not (SCREENS / name).is_file():
            raise SystemExit(f"site: a page shows /screens/{name}, and docs/screens holds no such frame "
                             f"(add its row to tests/test_docs.py FIGURES, then {_test_docs('REFRESH')})")
        out[SITE / "screens" / name] = (SCREENS / name).read_bytes()
    return out


def outputs() -> dict[Path, bytes]:
    out: dict[Path, bytes] = {}
    css = tokens_css().encode()
    for surface in SURFACES:
        out[surface / "tokens.css"] = css
        for name in ICONS:
            out[surface / name] = (DESIGN / "icon" / name).read_bytes()
    out[ADMIN / "tokens.css"] = css
    out[ADMIN / "favicon.svg"] = (DESIGN / "icon" / "favicon.svg").read_bytes()
    for f in sorted((SITE / "fonts").iterdir()):
        out[DOCS / "fonts" / f.name] = f.read_bytes()
        out[ADMIN / "fonts" / f.name] = f.read_bytes()
    out[DOCS / "search.json"] = index = search_index()
    for md in sorted(DOCS.rglob("*.md")):
        out[md.with_suffix(".html")] = versioned(email_off(page(md)), DOCS, {"search.json": index}).encode()
    framed = []
    for p in SITE_PAGES:
        text = site_page(p)
        out[SITE / p.file] = versioned(email_off(text), SITE).encode()
        framed.append(text)
    out.update(site_screens(framed))
    return out


def render_og(path: Path) -> None:
    """The sharing image: the brand lockup on the hero colour, 1200 by 630."""
    from playwright.sync_api import sync_playwright
    colors = {c["name"]: c["value"] for c in tokens()["color"]["tokens"]}
    lockup = (DESIGN / "logo" / "mandately-lockup.svg").read_text()
    html = (f"<html><head><style>body{{margin:0;width:1200px;height:630px;display:grid;place-items:center;"
            f"background:{colors['surface-hero']['light']}}} div{{width:640px}} svg{{display:block;width:100%;"
            f"height:auto}}</style></head><body><div>{lockup}</div></body></html>")
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1200, "height": 630})
        page.set_content(html)
        page.screenshot(path=str(path))
        b.close()


def main(argv: list[str]) -> int:
    stale = [p for p, data in outputs().items() if not p.is_file() or p.read_bytes() != data]
    if "--check" in argv:
        for p in stale:
            print(f"stale: {p.relative_to(ROOT)} (run python3 scripts/build_web.py)")
        return 1 if stale else 0
    for p, data in outputs().items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    if "--og" in argv:
        render_og(ROOT / "site" / "og.png")
    print(f"built {len(outputs())} files" + (" and site/og.png" if "--og" in argv else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
