"""The app on the kit (ui/, built into src/mandately/admin/app/; the UI kit's plan, STK-4284):
the checks CI runs without Node (rule 5, "checks, not intentions", and rule 7, "committed build").

- The committed build is ui/'s: its manifest names ui/'s hash and each built file's (scripts/ui_build.py).
- Every role token pair holds WCAG AA in light and dark: text 4.5 to 1 on each ground it is drawn on, a line or a
  control's edge 3 to 1 (design/tokens.json `roles`, `text_on`, `line_on`); an editable field is the brightest ground
  on its card, and the off and read-only looks differ from it and from each other.
- ui/src says only roles: no raw colour, pixel size or inline style (a `style` only sets a CSS variable); src/theme.css
  is the one bridge, and holds no colour of its own.
- The copy lint reads ui/src's .ts and .tsx, JSX text included.
- The server answers the app's addresses with its page and its built files, and every other address as before.
"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from mandately.cli import page
import stack_page
from stack_page import _call, server  # noqa: F401
from test_signin import repo  # noqa: F401 (a clone whose origin holds the rules: the stack's and mand admin's alike)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
SRC = UI / "src"
TOKENS = json.loads((ROOT / "design" / "tokens.json").read_text())
THEMES = ("light", "dark")


def _script(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- the committed build -------------------------------------------------------------------------------------------
@pytest.mark.skipif(not UI.is_dir(), reason="ui/ is not in this tree")
def test_the_committed_build_is_the_one_ui_makes():
    assert _script("ui_build").problems() == []


def test_the_build_check_names_a_stale_source_and_a_built_file_changed_by_hand(tmp_path):
    build = _script("ui_build")
    ui, app = tmp_path / "ui", tmp_path / "app"
    (ui / "src").mkdir(parents=True)
    (ui / "src" / "main.tsx").write_text("one\n")
    (ui / "node_modules" / "x").mkdir(parents=True)
    (ui / "node_modules" / "x" / "index.js").write_text("ignored\n")
    (app / "assets").mkdir(parents=True)
    (app / "index.html").write_text("<p>built</p>\n")
    (app / "manifest.json").write_text(json.dumps({"source": build.source_hash(ui), "files": build.built(app)}))
    assert build.problems(ui, app) == []
    (ui / "node_modules" / "x" / "index.js").write_text("changed, and still ignored\n")
    assert build.problems(ui, app) == []
    (ui / "src" / "main.tsx").write_text("two\n")
    assert [p.split(":")[0] for p in build.problems(ui, app)] == ["ui/ changed since src/mandately/admin/app/ was built"]
    (ui / "src" / "main.tsx").write_text("one\n")
    (app / "index.html").write_text("<p>by hand</p>\n")
    assert build.problems(ui, app) == ["src/mandately/admin/app/index.html is not the file the build wrote: run "
                                       "`npm run build` in ui/"]


def test_the_build_gzips_each_script_and_stylesheet_beside_it_the_same_bytes_each_time(tmp_path):
    """`--write` gzips each .js and .css under app/assets/ beside it, with no time or name in the header, so a rebuild
    writes the same `.gz`; a `.gz` whose file is gone goes, and the check names a `.gz` that is not its file gzipped."""
    import gzip
    build = _script("ui_build")
    ui, app = tmp_path / "ui", tmp_path / "app"
    (ui / "src").mkdir(parents=True)
    (ui / "src" / "main.tsx").write_text("one\n")
    (app / "assets").mkdir(parents=True)
    (app / "assets" / "index-abc.js").write_text("console.log('the app');\n" * 40)
    (app / "assets" / "index-abc.css").write_text(".a { color: red }\n" * 40)
    (app / "assets" / "logo-abc.svg").write_text("<svg/>\n")
    (app / "assets" / "tiny-abc.js").write_text("export{};\n")                    # gzipped, it would be bigger
    (app / "assets" / "gone-abc.js.gz").write_bytes(b"a build ago")
    build.write_zipped(app)
    assert sorted(p.name for p in (app / "assets").iterdir()) == [
        "index-abc.css", "index-abc.css.gz", "index-abc.js", "index-abc.js.gz", "logo-abc.svg", "tiny-abc.js"]
    js = (app / "assets" / "index-abc.js")
    once = js.with_name("index-abc.js.gz").read_bytes()
    assert gzip.decompress(once) == js.read_bytes() and len(once) < js.stat().st_size / 3
    build.write_zipped(app)
    assert js.with_name("index-abc.js.gz").read_bytes() == once                  # the same file, the same .gz
    (app / "manifest.json").write_text(json.dumps({"source": build.source_hash(ui), "files": build.built(app)}))
    assert build.problems(ui, app) == []
    js.write_text("console.log('changed by hand');\n")                             # and the manifest along with it
    (app / "manifest.json").write_text(json.dumps({"source": build.source_hash(ui), "files": build.built(app)}))
    assert build.problems(ui, app) == ["src/mandately/admin/app/assets/index-abc.js.gz is not index-abc.js gzipped: "
                                       "run `npm run build` in ui/"]


# --- role tokens -----------------------------------------------------------------------------------------------------
def _luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _ratio(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _roles(theme: str) -> dict[str, str]:
    palette = {c["name"]: c["value"][theme] for c in TOKENS["color"]["tokens"]}
    return {r["name"]: palette[r["value"][theme]] for r in TOKENS["roles"]["color"]}


def test_every_colour_role_names_a_palette_token_in_each_theme():
    palette = {c["name"] for c in TOKENS["color"]["tokens"]}
    roles = {r["name"] for r in TOKENS["roles"]["color"]}
    for r in TOKENS["roles"]["color"]:
        assert set(r["value"]) == set(THEMES) and set(r["value"].values()) <= palette, r["name"]
        assert set(r.get("text_on", []) + r.get("line_on", [])) <= roles, r["name"]
    assert {"page", "card", "input", "input-border", "focus-ring", "disabled", "read-only", "text", "muted", "accent",
            "warning", "danger"} <= roles


@pytest.mark.parametrize("theme", THEMES)
def test_every_text_and_line_role_holds_wcag_aa_on_each_ground_it_is_drawn_on(theme):
    roles, short = _roles(theme), []
    for r in TOKENS["roles"]["color"]:
        for ground, least in [*((g, 4.5) for g in r.get("text_on", [])), *((g, 3.0) for g in r.get("line_on", []))]:
            ratio = _ratio(roles[r["name"]], roles[ground])
            if ratio < least:
                short.append(f"{r['name']} on {ground}: {ratio:.2f} to 1, under {least}")
    assert short == [], f"{theme}: " + "; ".join(short)


@pytest.mark.parametrize("theme", THEMES)
def test_an_editable_field_is_the_brightest_ground_on_its_card_and_off_and_read_only_look_otherwise(theme):
    roles = _roles(theme)
    if theme == "light":
        assert _luminance(roles["input"]) > _luminance(roles["card"]) > _luminance(roles["page"])
    else:       # dark: the field is lifted above the card, as light lifts a card above the page
        assert _luminance(roles["input"]) > _luminance(roles["card"])
    assert roles["disabled"] != roles["input"] and roles["read-only"] != roles["input"]
    assert roles["disabled"] != roles["read-only"]
    assert _ratio(roles["input-border"], roles["card"]) >= 3.0 > _ratio(roles["border"], roles["card"])


def test_tokens_css_carries_every_role_in_light_and_under_both_dark_selectors():
    css = (ROOT / "src" / "mandately" / "admin" / "tokens.css").read_text()
    blocks = re.split(r'@media \(prefers-color-scheme: dark\)|:root\[data-theme="dark"\]', css)
    assert len(blocks) == 3
    for theme, block in zip(("light", "dark", "dark"), blocks):
        for name, value in _roles(theme).items():
            assert f"--role-{name}: {value};" in block, (theme, name)
    for group in ("space", "radius", "line", "size"):
        for r in TOKENS["roles"][group]:
            assert f"--role-{group}-{r['name']}:" in blocks[0], (group, r["name"])


# --- ui/src says only roles ------------------------------------------------------------------------------------------
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b(?![\w-])|\b(?:rgb|rgba|hsl|hsla|oklch|oklab|lab|lch|color)\(", re.I)
PIXELS = re.compile(r"(?<![\w-])-?\d*\.?\d+(?:px|rem|em)\b")
STYLE = re.compile(r"\bstyle=\{\{(?P<body>[^}]*)\}\}|\bstyle=\"|\.style\.(?!setProperty\(\"--)")
BRIDGE = SRC / "theme.css"          # the one file that maps role tokens into Tailwind's theme


def _code(path: Path) -> str:
    """The file without its comments, so a comment may name what the code must not do."""
    text = path.read_text()
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group().count("\n"), text, flags=re.S)
    return re.sub(r"(?<![:\"'])//[^\n]*", "", text)


def _ui_files():
    return sorted(p for p in SRC.rglob("*") if p.suffix in (".ts", ".tsx", ".css") and p != BRIDGE)


def _refused(path: Path) -> list[str]:
    out = []
    for n, line in enumerate(_code(path).splitlines(), 1):
        if "svg" in line and "viewBox" in line:
            continue        # an icon's own coordinate system, no size on the page
        for rx, what in ((COLOUR, "a raw colour"), (PIXELS, "a pixel size")):
            m = rx.search(line)
            if m:
                out.append(f"{path.relative_to(ROOT)}:{n}: {what} ({m.group()})")
        for m in STYLE.finditer(line):
            body = m.group("body")
            if body is None or any(not k.strip().strip("\"'").startswith("--") for k in re.findall(r"([\"']?[\w-]+[\"']?)\s*:", body)):
                out.append(f"{path.relative_to(ROOT)}:{n}: an inline style (only a CSS variable may be set)")
    return out


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_ui_src_has_no_raw_colour_pixel_size_or_inline_style():
    assert _ui_files(), "no file of ui/src read"
    assert [x for p in _ui_files() for x in _refused(p)] == []


def test_the_check_refuses_a_colour_a_pixel_and_a_style_and_lets_a_css_variable_through(tmp_path):
    f = tmp_path / "x.tsx"
    f.write_text('// a comment may say #fff and 12px\n'
                 'const a = <p className="text-[#ff0000]" />;\n'
                 'const b = <p className="w-[13px]" />;\n'
                 'const c = <p style={{ width: "50%" }} />;\n'
                 'const d = <p style={{ "--w": share }} />;\n'
                 'const e = <svg viewBox="0 0 16 16"><path d="M4 6l4 4" /></svg>;\n'
                 'const f = { color: "rgb(0 0 0)" };\n')
    found = [x.split(": ", 1)[1] for x in _refused_at(f)]
    assert found == ["a raw colour (#ff0000)", "a pixel size (13px)", "an inline style (only a CSS variable may be set)",
                     "a raw colour (rgb()"]


def _own_folds(path: Path) -> list[str]:
    """A screen's own open-and-shut control: an `aria-expanded` that is not a control opening a rule's editor (it starts
    a change, or names the setting it opens). Every fold and every Show all is the kit's (Groups, OpenRow, Fold,
    FirstRows and ShowAll), so they all open the same way (the owner's look of 2026-12-07: four looks for one act)."""
    out = []
    for n, line in enumerate(_code(path).splitlines(), 1):
        if "aria-expanded" in line and "startsChange" not in line and "data-opens=" not in line:
            out.append(f"{path.relative_to(ROOT)}:{n}")
    return out


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_a_screen_folds_and_shows_all_only_with_the_kits_parts():
    screens = [p for p in _ui_files() if (SRC / "screens") in p.parents and ".test." not in p.name and ".stories." not in p.name]
    assert screens and [x for p in screens for x in _own_folds(p)] == []


def test_the_fold_check_refuses_a_screens_own_toggle_and_lets_an_editors_opener_through(tmp_path):
    f = tmp_path / "x.tsx"
    f.write_text('// a comment may say aria-expanded\n'
                 'const a = <button aria-expanded={open} onClick={flip}>Show each</button>;\n'
                 'const b = <Button startsChange aria-expanded={on}>Change</Button>;\n'
                 'const c = <button data-opens="lifecycle.yml writes" aria-expanded={on}>Edit</button>;\n')
    global ROOT
    keep, ROOT = ROOT, tmp_path
    try:
        assert _own_folds(f) == ["x.tsx:2"]
    finally:
        ROOT = keep


def _refused_at(path: Path) -> list[str]:
    global ROOT
    keep, ROOT = ROOT, path.parent
    try:
        return _refused(path)
    finally:
        ROOT = keep


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_the_theme_maps_roles_and_holds_no_colour_of_its_own():
    css = _code(BRIDGE)
    assert not COLOUR.search(css), COLOUR.search(css)
    colours = re.findall(r"--color-([\w-]+):\s*([^;]+);", css)
    assert colours and all(v.startswith("var(--role-") or v in ("transparent", "currentColor") for _, v in colours)
    assert "--*: initial" in css            # Tailwind's own palette and scale off: a component can say only a role


# --- the copy lint reads ui/src ------------------------------------------------------------------------------------
def test_the_copy_lint_reads_ui_src_with_its_jsx_text(tmp_path):
    lint = _script("copy_lint")
    read = {p.resolve() for p in lint.files()}
    kit = [p for p in SRC.rglob("*") if p.suffix in (".ts", ".tsx")]
    assert kit and [p.name for p in kit if p.resolve() not in read] == []
    tree = tmp_path / "tree"
    (tree / "ui" / "src").mkdir(parents=True)
    (tree / "copy").mkdir()
    for name in ("banned.txt", "glossary.md"):
        (tree / "copy" / name).write_text((ROOT / "copy" / name).read_text())
    (tree / "ui" / "src" / "a.tsx").write_text(
        'export const A = () => <p title="fine">The team\'s seamless page</p>;\n'
        'const b = "Open the config";\n'
        "const c = <li>Mandately's own default · {x}</li>;\n"
        'const d = (e: number) => e > 1 && e < 3;\n'
        'const k = <kbd title="Press / to go to">/</kbd>;\n'
        "const e = <p className=\"x\">\n  The team's config.\n</p>;\n"
        'const f = (x?: number) => (x || 0) > 1 ? "s" : "";\n'                # a comparison, no tag's end
        "const g = (n: number) => n > 1 ? `at most ${n} times` : \"once\";\n"
        'const h = <span>{a}/{b} · {c}: <b>{d}</b></span>; const i = "the config";\n'       # 3/5, no regex's slash
        'const j = { status: <Badge tone="warn">One item</Badge>, lead: n ? `${n} config` : "" };\n'
        'type Files = { files: [string, string][] };\n'                        # a type after JSX is code (STK-5666)
        'const l = <p>Each type of file</p>;\n'
        'const m = api<Row>(`/api/rows/${k}`, { says: "the config" });\n')               # a type argument's `>` (STK-5437)
    lint.ROOT = tree
    import io
    from contextlib import redirect_stdout
    out = io.StringIO()
    with redirect_stdout(out):
        assert lint.main() == 1
    hits = out.getvalue()
    assert "ui/src/a.tsx:1: banned word 'seamless'" in hits and "ui/src/a.tsx:2: glossary 'Not' word 'config'" in hits
    assert ":3:" not in hits and ":4:" not in hits and ":5:" not in hits
    assert "ui/src/a.tsx:7: glossary 'Not' word 'config'" in hits          # a text on its own line under its tag
    assert "ui/src/a.tsx:11: glossary 'Not' word 'config'" in hits         # the string after `{a}/{b}` still read
    assert "ui/src/a.tsx:12: glossary 'Not' word 'config'" in hits         # a template after a closing tag: a string
    assert ":13:" not in hits                                               # and the code after it no copy
    assert "ui/src/a.tsx:14: glossary 'Not' word 'type'" in hits           # a JSX text after it still read
    assert "ui/src/a.tsx:15: glossary 'Not' word 'config'" in hits
    assert "do not read" not in hits


# --- the server answers the app's addresses ------------------------------------------------------------------------
def test_the_app_is_served_at_its_addresses_and_every_other_address_answers_as_before(server):
    status, ctype, data = _call(server, "GET", "/kit/states", headers={"X-Mand-Token": ""})
    assert status == 200 and ctype.startswith("text/html") and b'<div id="root">' in data
    asset = re.search(rb'src="(/app/assets/[^"]+\.js)"', data).group(1).decode()
    status, ctype, _ = _call(server, "GET", asset, headers={"X-Mand-Token": ""})
    assert (status, ctype.split(";")[0]) == (200, "text/javascript")
    status, _, data = _call(server, "GET", "/", headers={"X-Mand-Token": ""})
    assert status == 200 and b'<div id="root">' in data and b"/admin.js" not in data    # the app, which opens home
    for path in ("/kit/states/", "/kit/nothing", "/app/assets/nothing.js", "/app/assets/../index.html",
                 "/app/index.html", "/app/manifest.json", "/kit/states/../../cli/admin.py"):
        assert _call(server, "GET", path, headers={"X-Mand-Token": ""})[0] == 404, path
    status, _, data = _call(server, "GET", "/api/nothing")
    assert status == 404 and json.loads(data) == {"error": "No such call."}


def _get(srv, path: str, accept: str | None = None) -> tuple[int, dict, bytes]:
    """A GET with the headers a browser sends about encodings, answered with every header."""
    import http.client
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", path, headers={"Host": f"127.0.0.1:{port}", "X-Mand-Token": "t0ken",
                                       **({"Accept-Encoding": accept} if accept else {})})
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r.status, {k.lower(): v for k, v in r.getheaders()}, data


def test_a_built_file_goes_gzipped_to_a_browser_that_takes_it_and_is_kept_for_good(server):
    """The app's built files carry a hash of what they hold in their names, so the page keeps them for good
    (`immutable`), and a script or stylesheet goes as its `.gz`, made once at build (scripts/ui_build.py), to a browser
    that takes gzip; the app's page stays `no-cache`, so a new build is seen at once."""
    import gzip
    from mandately.cli import admin
    _, head, html = _get(server, "/kit/states", "gzip, deflate, br")
    assert head["cache-control"] == "no-cache" and "content-encoding" not in head
    app = admin.STATIC / "app" / "assets"
    assets = sorted({a.decode() for a in re.findall(rb'(?:src|href)="(/app/assets/[^"]+\.(?:js|css))"', html)}
                    | {f"/app/assets/{p.name}" for p in app.glob("*.js")})
    assert any(not (app / (p.rsplit("/", 1)[1] + ".gz")).exists() for p in assets)   # a chunk too small to gzip
    for path in assets:
        plain = (app / path.rsplit("/", 1)[1]).read_bytes()
        if not (app / (path.rsplit("/", 1)[1] + ".gz")).exists():               # sent as it is, to any browser
            status, head, data = _get(server, path, "gzip, deflate, br")
            assert (status, data) == (200, plain) and "content-encoding" not in head, path
            assert head["cache-control"] == "public, max-age=31536000, immutable"
            continue
        status, head, data = _get(server, path, "gzip, deflate, br")
        assert (status, head["content-encoding"], head["vary"]) == (200, "gzip", "Accept-Encoding"), path
        assert head["cache-control"] == "public, max-age=31536000, immutable"
        assert gzip.decompress(data) == plain and int(head["content-length"]) == len(data) < len(plain), path
        for accept in (None, "gzip;q=0, br", "identity"):                      # no gzip asked: the file as it is
            status, head, data = _get(server, path, accept)
            assert (status, data, head["vary"]) == (200, plain, "Accept-Encoding") and "content-encoding" not in head
            assert head["cache-control"] == "public, max-age=31536000, immutable"
    assert [admin.takes_gzip(a) for a in ("gzip", "deflate, gzip;q=0.5", "*", "GZIP", "gzip;q=0", "br", "")] == [
        True, True, True, True, False, False, False]


def test_an_answer_of_data_goes_gzipped_to_a_browser_that_takes_it_and_a_small_one_as_it_is(server):
    """A read's answer (JSON) from GZIP_FROM bytes on goes gzipped as it is sent, to a browser that takes gzip, and as it
    is to one that does not; a smaller one goes as it is to either (STK-5468: Projects' 1,818 KB read on a working team's stack)."""
    import gzip
    from mandately.cli import admin
    status, head, data = _get(server, "/api/state", "gzip, deflate, br")
    plain = gzip.decompress(data)
    assert (status, head["content-encoding"], head["vary"]) == (200, "gzip", "Accept-Encoding")
    assert len(plain) >= admin.GZIP_FROM and int(head["content-length"]) == len(data) < len(plain) / 3
    assert json.loads(plain)["files"]
    for accept in (None, "gzip;q=0", "identity"):
        status, head, data = _get(server, "/api/state", accept)
        assert (status, data, head["vary"]) == (200, plain, "Accept-Encoding") and "content-encoding" not in head
    status, head, data = _get(server, "/api/nothing", "gzip")
    assert (status, json.loads(data)) == (404, {"error": "No such call."}) and "content-encoding" not in head


def test_a_view_is_found_at_its_address():
    assert page.view_at("/kit/states") == "kit:states"
    assert page.view_at("/kit") is None and not page.app_route("/kit/states/..")


# --- a hint is the kit's Hint ---------------------------------------------------------------------------------------
HAND_HINT = re.compile(r'className=(?:\{cn\()?"hint ')


def hand_hints(root: Path) -> list[str]:
    """Each span or p in a screen or the shell that spells a hint's classes itself, `file:line`."""
    out = []
    for folder in ("screens", "shell"):
        for p in sorted((root / folder).rglob("*.tsx")):
            if ".stories." in p.name:
                continue
            text = p.read_text()
            for m in HAND_HINT.finditer(text):
                tag = re.findall(r"<([A-Za-z][\w.]*)", text[:m.start()])[-1]
                if tag in ("span", "p"):
                    out.append(f"{p.relative_to(root.parents[1]).as_posix()}:{text.count(chr(10), 0, m.start()) + 1}")
    return out


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_a_screen_draws_a_hint_with_the_kits_hint_never_by_hand():
    """A hint (`.hint`) in a screen or the shell is the kit's Hint, a line of its own or inside one (`as="span"`), its own
    size with `small={false}`: never a span or a paragraph that spells the classes (step 2's rule, every hint Hint). The
    kit and its states page draw their own."""
    assert hand_hints(SRC) == []


def test_the_hint_check_names_a_hand_written_hint_by_its_file_and_line(tmp_path):
    (tmp_path / "ui" / "src" / "screens" / "made").mkdir(parents=True)
    (tmp_path / "ui" / "src" / "shell").mkdir(parents=True)
    (tmp_path / "ui" / "src" / "screens" / "made" / "index.tsx").write_text(
        'export const A = () => <div>\n  <Hint as="span">fine</Hint>\n  <a className="hint text-small" href="/">a link</a>\n'
        '  <span key="k"\n    className="hint text-small text-muted">by hand</span>\n  <p className={cn("hint m-0", x)}>too</p>\n</div>;\n')
    assert hand_hints(tmp_path / "ui" / "src") == ["ui/src/screens/made/index.tsx:5", "ui/src/screens/made/index.tsx:6"]


# --- long words: one rule wraps them, one part cuts them (STK-5638) --------------------------------------------------
# The page wraps a long word at any point by one rule (ui/src/theme.css), and the places kept to one line cut theirs
# through the kit's `Cut`, with the words in its title (ui/src/kit/parts.tsx, which alone spells the classes, beside a
# table cell's `CELL_BREAKS`). An element's own class that cuts or breaks words is the patch the rule replaced.
OWN_WRAP = re.compile(r"(?<![\w-])(truncate|line-clamp-\d+|break-words|break-all|text-ellipsis|\[overflow-wrap:[a-z-]+\])(?![\w-])")


def own_wraps(root: Path) -> list[str]:
    """Each class in ui/src outside kit/parts.tsx that cuts or breaks words itself, `file:line class`."""
    out = []
    for p in sorted(root.rglob("*.tsx")):
        if p == root / "kit" / "parts.tsx":
            continue
        for n, line in enumerate(p.read_text().splitlines(), 1):
            for m in OWN_WRAP.finditer(line):
                if m.group(1) == "[overflow-wrap:normal]" and "max-wide:whitespace-nowrap" in line:
                    continue                    # a word kept whole on a phone (screens/agents/roles.tsx `WHOLE`)
                out.append(f"{p.relative_to(root.parents[1]).as_posix()}:{n} {m.group(1)}")
    return out


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_words_are_cut_only_by_the_kits_cut_and_broken_only_by_the_pages_one_rule():
    """No screen, shell part or kit part but parts.tsx says `truncate`, `line-clamp-*`, `break-words`, `break-all` or an
    `overflow-wrap` of its own: a one-line place is the kit's `Cut` (or `Hint cut`), a two-line one `Cut lines={2}`, and
    every other word wraps by the theme's base rule, so the next screen inherits it instead of copying a class."""
    assert own_wraps(SRC) == []


def test_the_wrap_check_names_a_cut_or_a_break_by_its_file_and_line(tmp_path):
    (tmp_path / "ui" / "src" / "kit").mkdir(parents=True)
    (tmp_path / "ui" / "src" / "kit" / "parts.tsx").write_text('const CUT = "min-w-0 truncate";\n')
    (tmp_path / "ui" / "src" / "screens").mkdir()
    (tmp_path / "ui" / "src" / "screens" / "made.tsx").write_text(
        '<Cut className="grow">fine</Cut>\n<span className="min-w-0 truncate">cut</span>\n'
        '<p className="m-0 [overflow-wrap:anywhere]">broken</p>\n<code className="break-all">x</code>\n'
        '<span className="truncated-hook">a hook</span>\n<p className="line-clamp-2">two lines</p>\n')
    assert own_wraps(tmp_path / "ui" / "src") == ["ui/src/screens/made.tsx:2 truncate",
                                                  "ui/src/screens/made.tsx:3 [overflow-wrap:anywhere]",
                                                  "ui/src/screens/made.tsx:4 break-all",
                                                  "ui/src/screens/made.tsx:6 line-clamp-2"]


# --- AGENTS.md's "How to build a screen" names only what exists ------------------------------------------------------
def _guide() -> str:
    return (ROOT / "AGENTS.md").read_text().split("\n## How to build a screen\n", 1)[1].split("\n## ", 1)[0]


@pytest.mark.skipif(not (ROOT / "AGENTS.md").is_file() or not SRC.is_dir(),
                    reason="AGENTS.md (.publish-exclude) or ui/ is not in this tree")
def test_how_to_build_a_screen_names_only_files_and_parts_that_exist():
    """Each path the guide names in backticks is a file or folder of this tree (a `<name>` part stands for any one), and
    each part or hook of the app it names (`ReadScreen`, `useRead`, `Button startsChange`'s `Button`) is exported by
    ui/src, so the guide cannot outlive a part's rename or move."""
    spans = re.findall(r"`([^`]+)`", _guide())
    paths = [s for s in spans if "/" in s and re.fullmatch(r"[\w.<>/-]+", s) and not s.startswith(("/", "<"))]
    assert len(paths) >= 20
    missing = [s for s in paths if not any(ROOT.glob(re.sub(r"<\w+>", "*", s).rstrip("/")))]
    assert missing == []
    exported = {m for f in SRC.rglob("*.ts*") if ".test." not in f.name and ".stories." not in f.name
                for m in re.findall(r"^export (?:default )?(?:async )?(?:function|const|type) (\w+)", f.read_text(), re.M)}
    parts = {m.group(1) for s in spans for m in [re.fullmatch(r"((?:[A-Z][a-z]\w*|use[A-Z]\w*))(?: \w+)?", s)] if m}
    assert len(parts) >= 30
    assert parts - exported - {"SCREEN"} == set()


# --- each screen's addresses and menu place, declared twice, agree; the menu is today's --------------------------------
def _ui_screens() -> dict[str, dict]:
    return {p.parent.name: json.loads(p.read_text()) for p in sorted((SRC / "screens").glob("*/screen.json"))}


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_each_screen_declares_the_same_addresses_in_its_module_and_its_ui_folder():
    ui = _ui_screens()
    python = {s.name: s.paths for s in page.found()}
    assert set(ui) == set(python), "a screen has a ui/src/screens/ folder and no module, or the other way"
    for name, decl in ui.items():
        assert decl["name"] == name
        assert {v: d["path"] for v, d in decl["views"].items()} == python[name], name


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_the_apps_menu_is_todays_places_labels_and_order():
    from stack_page import AREAS, SETTINGS, menu, places
    ui = {v: d["menu"] for decl in _ui_screens().values() for v, d in decl["views"].items() if d.get("menu")}
    today = places()
    assert set(ui) == set(today)
    screens_ts = (SRC / "shell" / "screens.ts").read_text()
    assert tuple(re.findall(r'\["(\w+)", "\w*"\]', screens_ts.split("AREAS", 1)[1])) == AREAS   # the harness's areas,
    assert f'SETTINGS = "{SETTINGS[0]}"' in screens_ts                                          # the app's, in order
    work, rest = menu(settings=False), menu(settings=True)     # the work menu, then behind its Settings and flows the
    assert work and rest and work + rest == menu()               # settings menu: the two are the whole menu, in order
    for view, (area, label, at, *phone) in today.items():
        m = ui[view]
        assert (m["area"], m["label"], m["at"], m.get("phoneAt")) == (area, label, at, phone[0] if phone else None), view
    for decl in _ui_screens().values():          # a view that is not a menu item names the item it is drawn under,
        for view, d in decl["views"].items():    # or the view its drawer opens over
            assert d.get("menu") or d.get("under") in ui or d.get("drawer") in ui, view


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_the_docs_table_of_areas_and_what_the_menu_counts_name_the_menu_the_app_draws():
    """The app's docs page's table of areas and its list of what the menu counts (docs/workspace-management/the-app.md)
    are written by hand, in each screen's part of the docs (`<!-- area: -->`, `<!-- counted: -->`, `<!-- count says:
    -->`, scripts/build_web.py) and the page's own: each area the menu heads (ui/src/shell/screens.ts `AREAS`) is a row naming its items in the menu's order, a group
    once by its name, an area whose one item bears its name holding its words instead; each item of an area with no
    heading is a row of its own; the counted list names each view the stack counts (`Screen.counted`, `Screen.counts`),
    the views a count names by their start (`area:company:`) as "the <their group or area> screens"; and each `count
    says` is about one of them."""
    import inspect
    build_web = _script("build_web")
    _, lists = build_web.screen_parts()
    _, own = build_web.listed((ROOT / "docs" / "workspace-management" / "the-app.md").read_text())
    for name, rows in own.items():
        lists.setdefault(name, []).extend(rows)
    docs: dict[str, list[str]] = {}
    for _, words in sorted(lists["area"]):
        area, _, item = words.partition(" ")
        docs.setdefault(area, []).append(item.split(" (")[0])
    areas = re.findall(r'\["(\w+)", "(\w*)"\]', (SRC / "shell" / "screens.ts").read_text().split("AREAS", 1)[1])
    menu = sorted(((d["menu"]["area"], d["menu"]["at"], d["menu"]["label"], d["menu"].get("group"), view)
                   for decl in _ui_screens().values() for view, d in decl["views"].items() if d.get("menu")),
                  key=lambda m: ([a for a, _ in areas].index(m[0]), m[1]))
    want: dict[str, list[str]] = {}
    for area, heading in areas:
        items = [m for m in menu if m[0] == area]
        if not heading:
            want.update({label: docs.get(label, [])[:1] or ["(no row)"] for _, _, label, _, _ in items})
            continue
        names = list(dict.fromkeys(group or label for _, _, label, group, _ in items))
        want[area] = (docs.get(area, [])[:1] or ["(no row)"]) if names == [area] else names
    assert docs == want
    counted = {v for s in page.found() for f in (s.counted, s.counts) if f
               for v in re.findall(r'"(area:[\w:-]*)', inspect.getsource(f))}
    label = {view: f"the {group} screens" if group else name for _, _, name, group, view in menu}
    says = {label.get(v) or next(f"the {g or a} screens" for a, _, _, g, w in menu if w.startswith(v)) for v in counted}
    assert {w for _, w in lists["counted"]} == says
    assert [w.split(",")[0] for _, w in lists["count says"] if w.split(",")[0].removeprefix("Beside ") not in says] == []


@pytest.mark.skipif(not SRC.is_dir(), reason="ui/ is not in this tree")
def test_a_drawers_address_is_the_view_it_opens_over_and_one_part_more():
    """A drawer (ui/src/kit/drawer.tsx) is drawn by the screen under it, so its address is that view's, of the same
    screen, and one part more (`/projects/<name>` over `/projects`): the router draws it as that view's child, and
    stops at a drawer that is not."""
    for name, decl in _ui_screens().items():
        for view, d in decl["views"].items():
            if "drawer" in d:
                over = decl["views"].get(d["drawer"], {}).get("path")
                assert over and re.fullmatch(re.escape(over) + r"/<[a-z]+>", d["path"]), (name, view, d["path"])
    assert page.KIT_PATHS["kit:states:<item>"] == page.KIT_PATHS["kit:states"] + "/<item>"
    assert page.view_at("/kit/states/billing") == "kit:states:billing" and not page.app_route("/kit/states/a/b")


def test_every_view_with_an_address_is_one_today_or_a_section_of_one():
    known = {v for s in page.found() for v in s.views}
    for view in page.paths():
        if view in page.KIT_PATHS:
            continue
        head = ":".join(view.split(":")[:2])
        assert view in known or head in known or view.split(":")[0] in ("lib", "file", "issue"), view


# --- the menu's counts and the push ----------------------------------------------------------------------------------
from mandately.cli import admin as admin_cli, events as events_cli, laptop as laptop_cli  # noqa: E402
from test_signin import multica, sign_in, stack  # noqa: E402,F401
from test_signin import call as stack_call  # noqa: E402


def test_mand_admin_counts_from_the_rules_alone_and_says_nothing_failed(server):  # noqa: F811
    status, _, data = _call(server, "GET", "/api/counts")
    data = json.loads(data)
    assert status == 200 and data["failed"] == {}
    assert {"area:loops", "area:runner", "area:agents", "area:roles", "area:skills", "area:company:people",
            "area:company:classes", "area:company:prices", "area:company:connections"} <= set(data["counts"])
    assert "area:inbox" not in data["counts"]               # a ledger's count: no stack here


def test_the_stack_gives_every_menu_count_at_once(stack):  # noqa: F811
    h, _ = sign_in(stack, "tok-ann")
    status, _, data = stack_call(stack, "GET", "/api/counts", headers=h)
    assert status == 200 and data["failed"] == {}
    counted = {v for s in page.found() if s.counted for v in s.counted.__code__.co_consts if isinstance(v, str)
               and v.startswith("area:")}
    assert counted <= set(data["counts"]) | {"area:company:"}
    assert data["counts"]["area:company:people"] == 2         # ann, and bo who holds release and go
    assert stack_call(stack, "GET", "/api/counts")[0] == 401   # as every call: signed in


def _lines(write_to: list):
    def write(data: bytes) -> None:
        write_to.append(data.decode())
        if len(write_to) > 50:
            raise BrokenPipeError
    return write


def test_the_push_names_the_reads_a_move_touched_and_each_read_kept_anew_then_the_counts(monkeypatch):
    """STK-5469: a line names only the reads whose kinds of row or marks a move changed (core.reads `touches`), each
    read kept anew by its route, the issues whose rows changed, with the version it reaches; a move of a mark no read
    names names none, only that the ledger moved, for the reads that name nothing."""
    import threading
    from mandately.core import reads
    monkeypatch.setattr(events_cli, "GATHER", 0.0)
    keeper, hub, out = reads.Keeper(), events_cli.Hub(), []
    counts = iter([{"a": 1}, {"a": 1}, {"a": 2}])
    push = events_cli.Reads({"pulls": ("/api/pull-requests",)}.get, keeper.since,
                            {"/api/inbox": ("ask", "mark:ui:"), "/api/agents": ("run",), "/api/reports": ("*",),
                             "/api/state": ()}, ("/api/issue",))
    ended = iter([None, None, {"signed_in": False, "scenario": "signed_out"}])
    t = threading.Thread(target=events_cli.stream, args=(_lines(out), hub, push, lambda: next(counts),
                                                           lambda: next(ended)), kwargs={"beat": 5.0})
    t.start()
    while not out:
        pass
    keeper._moved_by((frozenset({"ask"}), frozenset(), frozenset({"WX-3"})))     # a pass that moved an ask of WX-3
    hub.stored(reads.PASSED, "t1")
    hub.stored("pulls", "t1")                                                       # a read the queue kept anew
    while len(out) < 2:
        pass
    keeper._moved_by((frozenset(), frozenset({"pass:slow"}), frozenset()))         # a mark no read names
    hub.stored(reads.PASSED, "t2")
    while len(out) < 4:
        pass
    hub.stored(reads.PASSED, "t3")                                                  # the session ended
    t.join(5)
    said = [json.loads(x[6:]) for x in out]
    e = keeper.epoch
    assert said == [{"open": True, "counts": {"a": 1}, "version": f"{e}.0",
                     "declared": ["/api/agents", "/api/inbox", "/api/reports", "/api/state"], "rows": []},
                    {"version": f"{e}.1", "moved": True, "issues": ["WX-3"],
                     "reads": ["/api/inbox", "/api/reports", "/api/issue?WX-3", "/api/pull-requests"]},
                    {"version": f"{e}.2", "moved": True, "issues": [], "reads": []}, {"counts": {"a": 2}},
                    {"signed_in": False, "scenario": "signed_out"}]


def test_a_list_that_reads_an_issues_items_alone_is_named_by_each_issue_whose_rows_alone_moved():
    """STK-5472: a list the page patches by an issue's items (`rows`, cli/page.py `BY_ROWS`) is named `<route>?<key>`
    for each issue whose rows moved, so the page reads those items and patches them in place; a move of a mark it
    reads, or of a kind of row no issue holds alone, names it whole, read again."""
    from mandately.core import reads
    keeper = reads.Keeper()
    push = events_cli.Reads(lambda k: (), keeper.since, {"/api/inbox": ("ask", "request", "run", "mark:ui:"),
                                                          "/api/agents": ("run",)}, (), ("/api/inbox",))
    was = keeper.since(None)[0]

    def named(change: tuple) -> list[str]:
        nonlocal was
        keeper._moved_by(change)
        was, line = events_cli.lines([], push, was)
        return line["reads"]
    assert named((frozenset({"ask", "request"}), frozenset(), frozenset({"WX-3", "WX-7"}))) == [
        "/api/inbox?WX-3", "/api/inbox?WX-7"]
    assert named((frozenset({"ask"}), frozenset({"ui:word:WX-3"}), frozenset({"WX-3"}))) == ["/api/inbox"]   # its mark
    assert named((frozenset({"ask"}), frozenset({"pass:slow"}), frozenset({"WX-3"}))) == ["/api/inbox?WX-3"]
    assert named((frozenset({"run"}), frozenset(), frozenset({"WX-3"}))) == ["/api/inbox", "/api/agents"]    # a run


def test_a_pass_while_the_open_line_reads_the_counts_is_named_by_the_next_line(monkeypatch):
    """STK-5469: the open line's version is the hub's position as the stream starts; a pass while the counts are read
    (2.7 s on a loaded runner) is named by the next line, never taken into the open line's version and lost."""
    import threading
    from mandately.core import reads
    monkeypatch.setattr(events_cli, "GATHER", 0.0)
    keeper, hub, out = reads.Keeper(), events_cli.Hub(), []
    push = events_cli.Reads(lambda k: None, keeper.since, {"/api/inbox": ("ask",), "/api/agents": ("run",)})

    def counts() -> dict:
        if not out:                                     # the open line's counts: a pass lands meanwhile
            keeper._moved_by((frozenset({"ask"}), frozenset(), frozenset()))
            hub.stored(reads.PASSED, "t1")
        return {}
    ended = iter([None, {"signed_in": False}])
    t = threading.Thread(target=events_cli.stream, args=(_lines(out), hub, push, counts, lambda: next(ended)),
                         kwargs={"beat": 5.0})
    t.start()
    t.join(5)
    said = [json.loads(x[6:]) for x in out]
    assert said[0]["version"] == f"{keeper.epoch}.0" and said[1]["reads"] == ["/api/inbox"], said


def test_a_page_that_comes_back_hears_what_it_missed_or_reads_everything_again():
    """STK-5469: a stream opened `since` a version says in its open line what changed since; a version the keeper no
    longer holds, or another process's, says all."""
    from mandately.core import reads
    keeper = reads.Keeper()
    push = events_cli.Reads(lambda k: None, keeper.since, {"/api/inbox": ("ask",), "/api/agents": ("run",)})
    was = keeper.since(None)[0]
    keeper._moved_by((frozenset({"run"}), frozenset(), frozenset()))

    def opened(since: str) -> dict:
        out = []
        events_cli.stream(_lines(out), events_cli.Hub(), push, lambda: {}, lambda: {"signed_in": False}, since,
                          beat=0.01)
        return json.loads(out[0][6:])
    back = opened(was)
    assert back["open"] and back["reads"] == ["/api/agents"] and back["moved"] and back["version"] == f"{keeper.epoch}.1"
    assert "reads" not in opened(back["version"])                       # nothing since
    assert opened("1.0")["all"] is opened("1.0")["moved"] is True and opened("1.0")["reads"] == ["/api/inbox", "/api/agents"]


def test_the_push_beats_when_nothing_changed(monkeypatch):
    hub, out = events_cli.Hub(), []
    ended = iter([None, None, {"signed_in": False}])
    events_cli.stream(_lines(out), hub, events_cli.Reads(lambda k: None), lambda: {}, lambda: next(ended), beat=0.05)
    assert out[1:3] == [": beat\n\n", ": beat\n\n"]


def _stream(srv, headers: dict, until, timeout: float = 15.0, opened=None) -> list[dict]:
    """GET /api/events on `srv` and read its lines until `until(said)` holds; `opened()` runs once its open line is
    read (a read kept before the stream opened is no line of it: a pass a test starts waits for the open)."""
    import http.client
    import threading
    import time
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    conn.request("GET", "/api/events", headers={"Host": f"127.0.0.1:{port}", **headers})
    r = conn.getresponse()
    assert r.status == 200 and r.getheader("Content-Type").startswith("text/event-stream")
    assert r.getheader("X-Accel-Buffering") == "no"
    said, end = [], time.monotonic() + timeout
    while not until(said) and time.monotonic() < end:
        line = r.fp.readline()
        if line.startswith(b"data: "):
            said.append(json.loads(line[6:]))
            if said[-1].get("open") and opened:
                threading.Thread(target=opened, daemon=True).start()
    conn.close()
    return said


def _a_pass(srv, mark: str = "ui:word:1"):
    """A pass of the watch that kept one mark (`mark`), as the stack hears it: what its stream names."""
    import time
    from mandately.core.ledger import SQLiteLedger

    def run():
        led = SQLiteLedger(srv.ledger)
        try:
            led.set_mark(mark, str(time.perf_counter_ns()))
        finally:
            led.db.close()
        srv.passed()
    return run


def test_the_stack_pushes_the_reads_a_pass_touched_then_a_route_asked_again_and_ends_a_signed_out_session(  # noqa: F811
        stack, monkeypatch):
    """After a pass the stream names the reads what it moved touched (STK-5469), no screen read for it: a mark the
    Inbox reads, which Agents does not. The page then asks again for the screen it shows, which is read then, and the
    stream names its route once it is kept."""
    monkeypatch.setattr(events_cli, "BEAT", 0.3)
    h, _ = sign_in(stack, "tok-ann")
    stack.passed()                                      # the page's snapshot read whole, as it starts
    said = _stream(stack, h, lambda s: any(x.get("moved") for x in s), opened=_a_pass(stack))
    assert said[0]["open"] and said[0]["counts"]["area:company:people"] == 2 and "/api/issue" in said[0]["declared"]
    assert {"/api/inbox", "/api/agents", "/api/watch"} <= set(said[0]["declared"])
    assert {"/api/inbox", "/api/watch", "/api/issue"} <= set(said[-1]["reads"]) and "/api/agents" not in said[-1]["reads"]

    def asked_again():
        stack_call(stack, "GET", "/api/overview", headers=h)       # what the page shows, asked again
    said = _stream(stack, h, lambda s: any("/api/overview" in x.get("reads", ()) for x in s), opened=asked_again)
    assert {r for x in said for r in x.get("reads", ())} <= {k.route for s in page.found() for k in s.kept}
    stack_call(stack, "POST", "/api/sign-out", headers=h)
    status, _, data = stack_call(stack, "GET", "/api/events", headers=h)           # a session gone: refused, as any call
    assert status == 401 and data["signed_in"] is False


def test_mand_admin_with_no_stack_pushes_nothing(server):  # noqa: F811
    assert _call(server, "GET", "/api/events")[0] == 204


def test_a_laptop_pointed_at_the_stack_forwards_its_push_line_by_line(stack, repo, monkeypatch):  # noqa: F811
    import threading
    monkeypatch.setattr(events_cli, "BEAT", 0.3)
    held = laptop_cli.Stack(stack.url.rstrip("/"))
    srv = admin_cli.serve(repo, 0, token="t0ken", announce=lambda _: None, stack=held)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert stack_call(srv, "POST", "/api/sign-in", {"token": "tok-ann"}, headers={"X-Mand-Token": "t0ken"})[0] == 200
        said = _stream(srv, {"X-Mand-Token": "t0ken"}, lambda s: any(x.get("moved") for x in s),
                       opened=_a_pass(stack))
        assert said[0]["open"] and any(x.get("moved") for x in said)
        status, _, counts = stack_call(srv, "GET", "/api/counts", headers={"X-Mand-Token": "t0ken"})
        assert status == 200 and "area:inbox" in counts["counts"]          # the stack's, forwarded
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_session_gives_every_views_address_for_an_old_link(server, stack):  # noqa: F811
    status, _, data = _call(server, "GET", "/api/session")
    assert json.loads(data)["paths"] == page.paths()
    assert stack_call(stack, "GET", "/api/session")[2]["paths"] == page.paths()


def test_a_views_address_and_the_view_at_an_address_go_both_ways():
    from stack_page import address
    for view, (path, shown) in {"area:inbox": ("/inbox", "area:inbox"), "issue:page:WX-3": ("/issues/WX-3", None),
                                "lib:roles:roles/builder.md": ("/agents/roles/builder.md", None),
                                "file:roles/planner.md": ("/settings/files/roles/planner.md", None),
                                "area:company:zones": ("/settings/company/zones", None)}.items():
        assert address(view) == path and page.view_at(path) == (shown or view)
    assert stack_page.address_of("flow:change") is None           # a view no screen declares has none
    for view in page.paths():
        if "<" not in view:
            assert page.view_at(stack_page.address_of(view)) == view, view


# --- rules docs from every screen (row 2.118) --------------------------------------------------------------------
_DOCS_ROOT = Path(__file__).resolve().parents[1] / "docs"
NESTED = "a a, button a, [role=tab] a"         # a link in a link, a button or a tab (axe nested-interactive)


def _built_docs_has(url: str) -> bool:
    """The built docs hold the page of `url` (/rules/people, or /rules/ and its index), and its heading if it names one."""
    at, _, anchor = url[len(admin_cli.DOCS):].partition("#")
    html = _DOCS_ROOT / f"{at.strip('/')}.html"
    html = html if html.is_file() else _DOCS_ROOT / at.strip("/") / "index.html"
    return html.is_file() and (not anchor or f'id="{anchor}"' in html.read_text())


def test_every_file_rules_docs_names_links_a_page_of_the_built_docs_and_the_session_gives_each(server, stack):  # noqa: F811
    """cli/admin.py `RULES_DOCS`: each file, a role's, an agent's and a skill's in either folder by its pattern, has a
    page (and heading) in the built docs; `docs` finds it from a file's path as the app's `docsOf` does; and
    /api/session gives the app every one, on this machine and on the stack."""
    from mandately.core import skills as core_skills
    names = {"roles/<role>.md", "agents/<agent>.md", *(f"{d}/<name>/SKILL.md" for d in core_skills.DIRS)}
    assert names <= set(admin_cli.RULES_DOCS)
    for name, url in admin_cli.rules_docs().items():
        assert _built_docs_has(url), (name, url)
        path = re.sub(r"<[^>]+>", "x", name)
        assert admin_cli.docs(path) == admin_cli.docs(f".mandately/{path}") == url, name
    assert admin_cli.docs("packs/default/roles/builder.md") == admin_cli.docs("roles/builder.md")
    assert admin_cli.docs("skills/review/notes.md") is None and admin_cli.docs("core/policy.py") is None
    assert json.loads(_call(server, "GET", "/api/session")[2])["rules_docs"] == admin_cli.rules_docs()
    assert stack_call(stack, "GET", "/api/session")[2]["rules_docs"] == admin_cli.rules_docs()


def test_a_rule_reference_links_its_files_docs_page_and_never_inside_a_link(browser, server):  # noqa: F811
    """A RuleRef that names a rules file links its page after the file's name (the kit's DocsLink), on a screen and on
    the states page, a skill's included; an engine file and a file with no page link none, and no link sits in a link,
    a button or a tab (Overview's word cards and Loops' cards hold a RuleRef; the Issue page's own nodes are buttons,
    tests/screens/test_issue.py)."""
    from stack_page import open_view
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        open_view(pg, base, "area:company:people", token="t0ken")
        link = pg.locator("[data-main] .from[data-rule='people.yml owner'] a[data-docs-link]")
        assert link.get_attribute("href") == admin_cli.docs("people.yml")
        assert link.get_attribute("aria-label") == "Read about people.yml" and link.get_attribute("target") == "_blank"
        assert pg.locator("[data-main] [data-from='team people.yml'] a[data-docs-link]").get_attribute("href") == \
            admin_cli.docs("people.yml")                                     # where its values come from, too
        assert pg.locator("[data-main] [data-rule^='core/'] [data-docs-link]").count() == 0
        open_view(pg, base, "area:roles", token="t0ken")                     # a role's file, the default pack's
        assert pg.locator("[data-main] [data-rule='packs/default/roles/builder.md capacity'] a[data-docs-link]"
                          ).get_attribute("href") == admin_cli.docs("roles/builder.md")
        open_view(pg, base, "area:loops", token="t0ken")                     # each loop's card is a link
        assert pg.locator("[data-main] [data-rule^='lifecycle.yml ']").count() and pg.locator(NESTED).count() == 0
        pg.goto(f"{base}/kit/states")
        pg.locator(".kit-form [data-schemapath]").first.wait_for()
        skill = pg.locator("[data-rule='skills/review/SKILL.md name'] a[data-docs-link]")
        assert skill.get_attribute("href") == admin_cli.docs("skills/review/SKILL.md")
        assert pg.locator("[data-rule='standards.yml rows'] [data-docs-link]").count() == 0
        assert pg.locator("[data-kit-docs-inside] [data-docs-link], [data-kit-docs-button] [data-docs-link]").count() == 0
        assert pg.locator(NESTED).count() == 0
    finally:
        pg.close()
