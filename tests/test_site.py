"""The website (site/): every page of its one list (scripts/build_web.py `SITE_PAGES`) on the one frame, or off with
what publishes it; in light and in dark, at desktop width and at 400px without a horizontal scroll, loading only its
own files (no tracking, no third party), with its fonts, its sharing tags and colours read only from the tokens.

The browser checks need Playwright and its Chromium (`pip install -e '.[site]'`, `python -m playwright install
chromium`) and are skipped without them. Set SITE_SHOTS to a folder to keep a screenshot of each page in each view,
`site-<page>-<scheme>-<width>.png`, and `site-parity-<page>-1280-light.png` of today's page, read from git at
`TODAY_BASE`, beside each page a section of it lands on.
"""
from __future__ import annotations

import dataclasses
import functools
import html as _html_text
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from conftest import loaded_fonts, private, private_names, visit

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
TOKENS = {c["name"]: c["value"] for c in json.loads((ROOT / "design/tokens.json").read_text())["color"]["tokens"]}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BUILD = _load("build_web", ROOT / "scripts/build_web.py")
PAGES = BUILD.SITE_PAGES
OFF = [p for p in PAGES if not p.on]
INDEXED = [p for p in PAGES if p.on and p.name != BUILD.NOT_FOUND]
ON_RELEASE = {"changelog"}      # on is RELEASED: the entry keeps its line and reason for while it is false
by_name = pytest.mark.parametrize("p", PAGES, ids=[p.name for p in PAGES])


# Today's page (index.html, the website design v19) retired at the switch (STK-5157): the parity table and its frames
# read it from git at the last commit on main that held it (`git log -1 main -- site/index.html` before the switch),
# never from the tree, as tests/test_docs.py read the docs before their move until STK-5449 retired that table.
TODAY_BASE = "26550b3d4479c1839ee1829502bbcb5728225f7e"
TODAY = BUILD.SitePage("today", "/", "Write down what your agents may decide", True)
# A fetch that fails because origin does not hold the commit, or a tree that is no git repository (the publish lane
# tests the published tree as files): the cases that read today's page skip, saying so. Any other failure fails them.
_NOT_AT_ORIGIN = re.compile(r"not our ref|couldn't find remote ref|unadvertised object|does not appear to be a git "
                            r"repository|No such remote")


def _git_at_today(args: list[str]) -> subprocess.CompletedProcess:
    """A git read at TODAY_BASE. Where this clone lacks the commit (CI's checkout is shallow), one fetch of it at a
    time, under a lock in the git dir (the pages lane's xdist workers would each start one), then the read again."""
    import fcntl
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=120)
    if done.returncode == 0:
        return done
    common = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True)
    if common.returncode:
        pytest.skip(f"no git history to read today's page at {TODAY_BASE[:12]} from: {common.stderr.strip()[:200]}")
    with open(Path(ROOT, common.stdout.strip()) / "parity-fetch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if subprocess.run(["git", "cat-file", "-e", f"{TODAY_BASE}^{{commit}}"], cwd=ROOT,
                          capture_output=True).returncode:
            fetch = subprocess.run(["git", "fetch", "--depth", "1", "origin", TODAY_BASE], cwd=ROOT,
                                   capture_output=True, text=True, timeout=300)
            if fetch.returncode and _NOT_AT_ORIGIN.search(fetch.stderr):
                pytest.skip(f"origin does not hold today's page at {TODAY_BASE[:12]}: {fetch.stderr.strip()[:200]}")
            assert fetch.returncode == 0, f"git fetch of {TODAY_BASE[:12]} failed: {fetch.stderr.strip()}"
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=120)
    assert done.returncode == 0, f"git {' '.join(args[:2])} at {TODAY_BASE[:12]}: {done.stderr.decode().strip()}"
    return done


@functools.cache
def _todays_site() -> bytes:
    """site/ at TODAY_BASE, as `git archive` writes it: today's page, its stylesheets and fonts as they were served."""
    return _git_at_today(["archive", TODAY_BASE, "site"]).stdout


@pytest.fixture(scope="session")
def today_site(tmp_path_factory) -> Path:
    """site/ at TODAY_BASE in a folder of the run, served beside today's site/ for the parity frames."""
    folder = tmp_path_factory.mktemp("site-today")
    subprocess.run(["tar", "-x", "--strip-components=1", "-C", str(folder)], input=_todays_site(), check=True)
    assert (folder / TODAY.file).is_file()
    return folder


def _html(p) -> str:
    if p is TODAY:
        with tarfile.open(fileobj=io.BytesIO(_todays_site())) as tar:
            return tar.extractfile(f"site/{TODAY.file}").read().decode()
    return (SITE / p.file).read_text()


def _main(p) -> str:
    return re.search(r"<main\b.*?</main>", _html(p), re.S).group()


def _text(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html)


def _rgb(hexcolor: str) -> str:
    h = hexcolor.lstrip("#")
    return "rgb({}, {}, {})".format(*(int(h[i:i + 2], 16) for i in (0, 2, 4)))


# --- without a browser ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("sheet", ["styles.css", "pages.css"])
def test_the_stylesheet_writes_no_colour_by_hand(sheet):
    css = (SITE / sheet).read_text()
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(", css)


def test_the_generated_files_match_design():
    assert BUILD.main(["--check"]) == 0


def test_the_list_names_every_page_of_the_site():
    """One list says which page is on, which is off and what turns it on (the plan's design call 2): a page off the
    list fails, as does an off page without its line and its reason, and a reason from claims.md that is not one of its
    lines."""
    assert sorted(p.file for p in PAGES) == sorted(f.name for f in SITE.glob("*.html"))
    assert len({p.name for p in PAGES}) == len({p.address for p in PAGES}) == len(PAGES)
    claims = private(ROOT / "copy/claims.md").read_text()
    for p in PAGES:
        assert re.fullmatch(r"/[a-z0-9-]*", p.address) and p.title, p
        if p.on:
            assert p.name in ON_RELEASE or not p.when and not p.why, p.name
            assert p.description, p.name
        else:
            assert p.when.startswith("It is published ") and p.why, p.name
            # an off page has no sharing line, but the one it keeps for when RELEASED turns it on
            assert bool(p.description) == (p.name in ON_RELEASE), p.name
            if p.why.startswith("claims.md: "):
                assert p.why.removeprefix("claims.md: ") in claims, p.name
            else:
                assert re.search(r"STK-\d+", p.why), p.name     # the event names the item that turns it on


def _redirects() -> list[tuple[str, str, str]]:
    """site/_redirects, Cloudflare Pages' file: one line per address that moved, `<from> <to> <status>`."""
    lines = [ln.split() for ln in (SITE / "_redirects").read_text().splitlines() if ln.strip() and not
             ln.lstrip().startswith("#")]
    assert all(len(ln) == 3 for ln in lines), [ln for ln in lines if len(ln) != 3]
    return [tuple(ln) for ln in lines]


def test_every_address_that_moved_redirects_to_a_page_that_is():
    """An old address answers (STK-3672's design call 3): each line's <to> is a page of the list that is on, its <from>
    is no page's address or file (a page would answer in its place), and each address moves once. Home is at / since
    the switch, and its old address /home is a line (STK-5157)."""
    moved = _redirects()
    on = {p.address for p in PAGES if p.on}
    taken = {p.address for p in PAGES} | {"/" + p.file for p in PAGES} | {"/" + f.name for f in SITE.iterdir()}
    for old, new, status in moved:
        assert new in on and old not in taken and status == "301", (old, new, status)
    assert len({old for old, *_ in moved}) == len(moved)
    assert ("/home", "/", "301") in moved and BUILD.PAGE_OF["home"] in INDEXED and BUILD.PAGE_OF["home"].address == "/"


@by_name
def test_every_page_is_on_the_frame(p):
    """The header and the footer are written once and carried onto every page by the build. They link a page of the
    list only while it is on, and always the docs and the one action, Read the install guide. Each is stacked on short
    lines, so the lines next to the page's <main> are the same on every page and at every frame (STK-5204)."""
    html = _html(p)
    assert BUILD.stacked(BUILD.site_header(p.name)) in html and BUILD.stacked(BUILD.site_footer(p.name)) in html
    lines = html.split("\n")
    first = next(i for i, line in enumerate(lines) if line.startswith("<main"))
    last = next(i for i, line in enumerate(lines) if line.endswith("</main>"))
    assert (lines[first - 1], lines[last + 1]) == ("></header>", '<footer class="foot"')
    header = BUILD.site_header(p.name)
    shown = re.findall(r'<a class="l" href="([^"]+)"', header)
    assert shown == [BUILD.PAGE_OF[to].address if ":" not in to else to
                     for _, to in BUILD.HEADER if ":" in to or BUILD.PAGE_OF[to].on]
    assert '<a class="btn primary small act" href="https://mandately.dev/install">Read the install guide</a>' in header
    assert html.count('<main id="main"') == 1 and html.count("<header") == html.count("<footer") == 1


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=Site", "-c", "user.email=site@example.com", *args], cwd=repo,
                          check=True, capture_output=True, text=True).stdout


def _framed(p, stack: bool, more: list[tuple[str, str]]) -> str:
    """Page `p` as the build writes it, with `more` links in its header, its frame on one line where not `stack`."""
    with pytest.MonkeyPatch.context() as m:
        m.setattr(BUILD, "HEADER", [*BUILD.HEADER, *more])
        if not stack:
            m.setattr(BUILD, "stacked", lambda frame: frame)
        return BUILD.site_page(p)


@pytest.mark.parametrize("stack", [True, False], ids=["the frame on short lines", "the frame on one line"])
def test_a_frame_change_merged_from_main_leaves_a_page_change_as_it_was(tmp_path, stack):
    """STK-5204: a change turns Security on (its whole <main> replaced, so its lines border the frame) and main adds a
    link to the header, which the build stamps into every page. Merged, the change adds and removes the same lines
    beside the same neighbours (core.engine `change_of`), so a look at it holds, and neither diff carries the frame's
    21 KB line. The frame on one line, as before, borders the change: the merge conflicts (#684's 5 conflict merges)
    and, resolved, its fingerprint moved."""
    from mandately.core import engine
    page = "site/security.html"
    on = BUILD.PAGE_OF["security"]
    off = on._replace(on=False)
    (tmp_path / "site").mkdir()

    def commit(text: str, message: str) -> None:
        (tmp_path / page).write_text(text)
        _git(tmp_path, "add", page)
        _git(tmp_path, "commit", "-q", "-m", message)

    def change() -> tuple[str | None, str]:
        diff = _git(tmp_path, "diff", "main...HEAD", "--", page)
        patch = diff[diff.index("@@"):].rstrip("\n")
        files = [{"path": page, "status": "modified", "sha": _git(tmp_path, "rev-parse", f"HEAD:{page}").strip(),
                  "patch": patch}]
        return engine.change_of({"files": files, "paths": [page]}), patch

    _git(tmp_path, "init", "-q", "-b", "main")
    commit(_framed(off, stack, []), "the page off")
    _git(tmp_path, "checkout", "-q", "-b", "change")
    commit(_framed(on, stack, []), "the page on")
    looked, patch = change()
    _git(tmp_path, "checkout", "-q", "main")
    blog = [("Blog", "https://blog.example.com")]
    commit(_framed(off, stack, blog), "main: a link in the header")
    frame_change = _git(tmp_path, "diff", "HEAD~1", "--", page)
    _git(tmp_path, "checkout", "-q", "change")
    merged = subprocess.run(["git", "-c", "user.name=Site", "-c", "user.email=site@example.com", "merge", "-q",
                             "--no-edit", "main"], cwd=tmp_path, capture_output=True, text=True).returncode == 0
    if not merged:                              # resolved as the Lander resolves it: the page as the build writes it
        commit(_framed(on, stack, blog), "the merge of main, resolved")
    assert (tmp_path / page).read_text() == _framed(on, stack, blog)
    now, patch_now = change()
    if stack:
        assert merged and now == looked
        assert max(len(line) for line in (patch + "\n" + patch_now + "\n" + frame_change).split("\n")) < 1000
    else:
        assert not merged and now != looked


@pytest.mark.parametrize("p", OFF, ids=[p.name for p in OFF])
def test_an_off_page_is_unlinked_noindex_and_says_only_what_publishes_it(p):
    """An off page carries its condition, never its content (design call 3): site/ is public as it is, so it is built
    at its address as one line with a link home, kept out of search, linked from no page, and holds no number, price,
    name or claim."""
    html, main = _html(p), _main(p)
    assert '<meta name="robots" content="noindex">' in html and 'rel="canonical"' not in html
    for other in PAGES:
        hrefs = re.findall(r'\bhref="([^"#?]+)', _html(other))
        assert not {p.address, "/" + p.file, p.file} & set(hrefs), (other.name, p.name)
    assert main == BUILD.off_main(p)
    assert re.findall(r'href="([^"]+)"', main) == ["/"]
    said = _text(main) + re.search(r"<title>(.*?)</title>", html).group(1) \
        + re.search(r'<meta name="description" content="([^"]*)"', html).group(1)
    assert not re.search(r"\d{3,}|[$€£¥]", said), p.name
    assert " ".join(_text(main).split()) == f"This page is not published yet. {p.when} Go to the home page"


# The tools the canvas's WebGated board draws on Works with, and the other boards, git providers and agent tools a
# reader would take for supported there (claims.md: support only with a working connection).
TOOLS = ("Claude Code", "Claude", "Anthropic", "Codex", "OpenAI", "Cursor", "Copilot", "Windsurf", "Gemini", "Aider",
         "Devin", "Multica", "Linear", "Jira", "GitHub", "GitLab", "Bitbucket")


def test_works_with_is_off_until_the_plugin_exists_and_names_no_tool():
    """Works with (STK-4827) waits for Mandately's plugin and its live listing, which come after 0.1.0 (STK-2625): until
    then it is the off page with that condition, and neither its words nor its head name a tool it would work with."""
    p = BUILD.PAGE_OF["works-with"]
    assert (p.address, p.on) == ("/works-with", False) and p in OFF
    assert p.when == "It is published when Mandately's plugin exists and its listing is live."
    assert p.why.startswith("claims.md: ") and "STK-2625" in p.why and "after 0.1.0" in p.why
    html = _html(p)
    said = _text(re.sub(r"<svg\b.*?</svg>", " ", html, flags=re.S)) + " ".join(re.findall(r'content="([^"]*)"', html))
    assert [t for t in TOOLS if re.search(rf"\b{t}\b", said, re.I)] == []


def test_pricing_is_off_until_the_prices_are_set_and_says_nothing_of_the_price_or_the_trial():
    """Pricing (the canvas's WebGated board, STK-4823) stays off while claims.md bars prices: its one line says the
    prices are set first, and nothing of the drawn page's three lines (per company per month, add-ons, the six-week
    implementation), which stay on the canvas. The board publishes it once "the prices are set after the first trial"
    (04_decisions "price and unit"), but claims.md bars anything about a trial without the customer's written consent,
    so the public line names the prices and not the trial."""
    p = BUILD.PAGE_OF["pricing"]
    assert (p.address, p.on) == ("/pricing", False)
    assert p.why == 'claims.md: Prices, until they are set (04_decisions "price and unit").'
    assert "prices are set" in p.when
    html = _html(p)
    said = " ".join([_text(_main(p)), re.search(r"<title>(.*?)</title>", html).group(1),
                     re.search(r'<meta name="description" content="([^"]*)"', html).group(1)]).lower()
    for word in ("trial", "customer", "per company", "month", "add-on", "implementation", "week", "fixed"):
        assert word not in said, word


def test_hosted_is_off_until_a_hosted_version_runs_and_names_no_host_region_or_uptime():
    """claims.md forbids hosting in the EU, a hosted version or uptime until it runs (04_decisions "open core": the
    hosted service is commercial and comes later), so /hosted is the off page with that condition (STK-4826) and nothing
    on it, head included, says who hosts it, where, or how often it is up."""
    p = BUILD.PAGE_OF["hosted"]
    assert (p.address, p.on) == ("/hosted", False)
    assert p.when == "It is published when a hosted version runs."
    said = _text(re.sub(r"<svg\b.*?</svg>", "", _html(p), flags=re.S)) + " ".join(
        re.findall(r'<meta (?:name|property)="[^"]+" content="([^"]*)"', _html(p)))
    for claim in (r"hosted by us", r"Europe", r"\bEU\b", r"uptime", r"region", r"data cent(?:re|er)", r"\d\s*%"):
        assert not re.search(claim, said, re.I), claim
    line = p.why.removeprefix("claims.md: ")
    assert line != p.why and f"- {line}\n" in private(ROOT / "copy/claims.md").read_text()


STANDARDS = BUILD.PAGE_OF["standards"]
# What a standards page may not name while it is off: a standard, its articles and clauses, or a word claims.md
# forbids ("compliant", "certified"); the mapping stays private until the lawyer's read (legal/standards.md, STK-3020).
NOT_ON_STANDARDS = (r"\bcomplian", r"\bcertifi", r"\bSOC ?2\b", r"\bISO\b", r"\bIEC\b", r"\bNIST\b", r"\bAI Act\b",
                    r"\bRMF\b", r"\bGDPR\b", r"\bHIPAA\b", r"\bArt(icle)?s?\b\.?", r"\bclauses?\b", r"\bAnnex\b",
                    r"\b\d{4,5}\b")


def test_standards_is_off_until_the_lawyers_read_and_names_no_standard():
    """Standards (STK-4824) is built at its address in the off pattern: the owner's one line on what publishes it (the
    lawyer's read and each standard's column published), kept off by the claims row that waits on STK-3020's line;
    and nothing on it names a standard, an article or a clause, or says compliant or certified."""
    assert STANDARDS in OFF and STANDARDS.address == "/standards"
    # the owner's line (STK-5000, his ok at 0c9f677 on STK-5003): a rewording goes to him first
    assert STANDARDS.when == ("It is published when a lawyer has read the mapping and each standard's column is "
                              "published.")
    assert STANDARDS.why.startswith("claims.md: ") and "STK-3020" in STANDARDS.why
    html = _html(STANDARDS)
    assert _main(STANDARDS) == BUILD.off_main(STANDARDS)
    said = " ".join(_text(html).split()) + " " + " ".join(re.findall(r'<meta (?:name|property)="(?:description|og:'
                                                                       r'title|og:description)" content="([^"]*)"', html))
    for detail in BUILD.BUSINESS:
        said = said.replace(detail, " ")
    found = [rx for rx in NOT_ON_STANDARDS if re.search(rx, said, re.I)]
    assert found == [], found


@pytest.mark.parametrize("p", INDEXED, ids=[p.name for p in INDEXED])
def test_an_on_page_is_indexed_at_its_address(p):
    """Off pages and the 404 are kept out of search; every other page names its address as the canonical one."""
    html = _html(p)
    assert "noindex" not in html
    assert f'<link rel="canonical" href="https://mandately.ai{p.address}">' in html


@by_name
def test_the_page_loads_nothing_from_elsewhere(p):
    html = _html(p)
    assert "<script" not in html and "fonts.googleapis" not in html
    loaded = re.findall(r'<(?:link|img|source|iframe)\b[^>]*\b(?:href|src)="(https?://[^"]+)"', html)
    assert [u for u in loaded if not u.startswith("https://mandately.ai/")] == []     # canonical and og:image only


@by_name
def test_the_page_claims_nothing_that_is_not_true_yet(p):
    """Until the runner exists (STK-2617) nothing posts an ask: no page says it."""
    html = _html(p)
    for phrase in ("Asks reach you", "reaches you, in your own board", "asks you when", "goes ahead without it",
                   "turn the rules on"):
        assert phrase not in html, phrase


# What the pages said while the source waited for 0.1.0, published since (STK-2618): a page that says it again, or shows
# a link to the source off, fails (STK-5342).
SOURCE_TO_COME = ("published with the first version", "published with the first release", "when the source is published",
               "until the source is published", "The link opens when")


@by_name
def test_no_page_says_the_source_is_still_to_be_published(p):
    """0.1.0 is on PyPI and its source in the public repository: no page says either is still to come, and no page
    holds an action shown off with no address, where the link to the source used to wait."""
    html = _html(p)
    text = " ".join(_text(html).split())
    for phrase in SOURCE_TO_COME:
        assert phrase not in text, phrase
    assert "aria-disabled" not in html and not re.search(r'class="btn[^"]*\boff\b', html)


def test_home_offers_the_install_line_and_where_the_source_and_the_package_are():
    """Home's hero and its closing band each give the command the install guide gives, to copy, beside Read the install
    guide, with the source on GitHub and the package on PyPI; the frame links Source on every page, and Licence in the
    footer, as the docs' frame does (STK-5342)."""
    line = (f'<div class="install"><code>pipx install mandately</code><span class="where"><a href="{BUILD.REPO}">Source '
            f'on GitHub</a><a href="https://pypi.org/project/mandately/">Package on PyPI</a></span></div>')
    main = _main(HOME)
    assert main.count(line) == 2
    for band in ('class="hero-band home-hero"', 'class="band pine"'):      # the line under the band's actions
        part = main.split(band, 1)[1]
        assert re.match(r'(?:(?!<section)[\s\S])*?Read the install guide</a>(?:<a [^>]*>[^<]*</a>)?</div>\s*'
                        + re.escape(line), part), band
    assert any("\npipx install mandately\n" in md.read_text() for md in (ROOT / "docs/getting-started").glob("*.md"))
    assert ("Source", BUILD.REPO) in BUILD.HEADER
    assert dict(BUILD.FOOTER)["Product"][3:5] == [("Source", BUILD.REPO), ("Licence", f"{BUILD.REPO}/blob/main/LICENSE")]
    for p in PAGES:                      # test_every_page_is_on_the_frame: each page carries these, stacked
        assert f'<a class="l" href="{BUILD.REPO}">Source</a>' in BUILD.site_header(p.name), p.name
        assert f'<a href="{BUILD.REPO}/blob/main/LICENSE">Licence</a>' in BUILD.site_footer(p.name), p.name


# Security and data (STK-4817): each answer's row, what the reader checks it in, and the words of its claims.md row.
SECURITY = BUILD.PAGE_OF["security"]
CHECKS = {
    "runs": ("Where it runs", ["SECURITY.md"], "in their stack's own Postgres"),
    "reads": ("What it reads", ["src/mandately/adapters/"], "It reads Multica boards and GitHub"),
    "writes": ("What it writes", ["connections.yml", "writes"], "It writes nothing in the watch week"),
    "secrets": ("Secrets", ["keys.yml", "keys"], "Secrets are named in the rules"),
    "code": ("Your code", ["SECURITY.md"], "sends their code nowhere"),
    "record": ("The record", ["mand export", "mand verify"], "Agent Governance Toolkit's audit format"),
}
# What a row says that the file it names must say too, word for word (SECURITY.md was the only source of #runs and #code
# while it said the ledger is only a SQLite file: STK-4817's review).
SAYS = {
    "runs": ["on a server of yours", "on your machine, outside your repository", "stack's own Postgres"],
    "code": ["sends your code nowhere", "Your agents keep using your model accounts as they do today"],
}
# Each step connections.yml turns on (core/policy.py `WRITES`), by the words the #writes row names it with: a step added
# there fails until the row names it, so the row never reads as a closed list of a few.
WRITE_WORDS = {"asks": "asks", "intake": "intake comments", "dispatch": "work handed to your agents",
               "timeouts": "timeouts", "shipping": "the deploy a person's <code>ship</code> starts"}


def _settings(node, found: set) -> set:
    if isinstance(node, dict):
        found |= set(node.get("properties", {}))
        for v in node.values():
            _settings(v, found)
    elif isinstance(node, list):
        for v in node:
            _settings(v, found)
    return found


def _checkable(code: str, before: str | None) -> bool:
    """A name in a Where to check cell is one a reader finds: a file of the repository, a rules file with its docs
    page, a setting its schema names after it, or a `mand` verb."""
    if code.startswith("mand "):
        return f'"{code.removeprefix("mand ")}":' in (ROOT / "src/mandately/cli/__init__.py").read_text()
    if code.endswith(".yml"):
        return (ROOT / "docs/reference/rules" / code.replace(".yml", ".md")).is_file()
    if before and before.endswith(".yml"):
        schema = json.loads((ROOT / "src/mandately/admin/schemas" / f"{before}.json").read_text())
        return code in _settings(schema, set())
    return (ROOT / code).exists()


def test_security_names_where_to_check_each_answer():
    """The six answers of the canvas's WebSecurity board, in its order, each naming where a reader checks it, each
    name one the repository has, and each answer's claim a row of copy/claims.md."""
    assert SECURITY.on
    rows = re.findall(r'<tr id="(\w+)"><th scope="row">(.*?)</th><td>(.*?)</td><td class="from">(.*?)</td></tr>',
                      _section(SECURITY, "where-to-check"))
    assert [(r[0], r[1]) for r in rows] == [(k, v[0]) for k, v in CHECKS.items()]
    claims = private(ROOT / "copy/claims.md").read_text()
    for key, title, said, cell in rows:
        codes = re.findall(r"<code>(.*?)</code>", cell)
        assert codes == CHECKS[key][1], key
        assert all(_checkable(c, codes[i - 1] if i else None) for i, c in enumerate(codes)), (key, codes)
        assert CHECKS[key][2] in claims, key
        assert said.strip() and _text(cell).replace(",", " ").split() == " ".join(codes).split(), key


def _words(text: str) -> str:
    return " ".join(text.split())


def test_security_md_says_what_the_rows_that_name_it_say():
    """A reader who opens SECURITY.md from #runs or #code finds what the row says, never the opposite."""
    security_md = _words((ROOT / "SECURITY.md").read_text())
    rows = _section(SECURITY, "where-to-check")
    for key, phrases in SAYS.items():
        assert CHECKS[key][1] == ["SECURITY.md"], key
        row = _words(_text(re.search(rf'<tr id="{key}">.*?</tr>', rows, re.S).group()))
        for phrase in phrases:
            assert phrase in row and phrase in security_md, (key, phrase)


def test_security_names_every_write_and_marks_the_lists_as_examples():
    """#writes names each step connections.yml turns on and GitHub's merges and deploys, as the docs list them; the
    strip's lines say "such as", so neither reads as the whole list."""
    steps = re.search(r"^WRITES = \((.*?)\)", (ROOT / "src/mandately/core/policy.py").read_text(), re.M).group(1)
    assert sorted(re.findall(r'"(\w+)"', steps)) == sorted(WRITE_WORDS)
    html = _html(SECURITY)
    row = re.search(r'<tr id="writes">.*?</tr>', html, re.S).group()
    for step, words in WRITE_WORDS.items():
        assert words in row, step
    assert "only the writes you turn on" in row and "the merge check, merges" in row
    assert "https://mandately.dev/integrations/multica" in row and "https://mandately.dev/integrations/github" in row
    strip = re.findall(r'<span class="md">(.*?)</span>', _section(SECURITY, "what-moves-where"))
    assert strip[0] == "Read. With rules on, it writes only what you turn on, such as asks."
    assert strip[2] == "Read. With rules on, it writes only what you turn on, such as the merge check."


def test_security_says_where_things_move_and_that_nothing_comes_to_us():
    moves = _section(SECURITY, "what-moves-where")
    assert re.findall(r"<b>(.*?)</b>", moves) == ["Your board", "Your machine", "GitHub", "Model providers"]
    assert "Nothing goes to Mandately the company: no telemetry, no copy of your code or your ledger." in moves
    assert "Nothing goes to Mandately the company: no telemetry" in private(ROOT / "copy/claims.md").read_text()


def test_security_claims_no_certification():
    """claims.md "Claims we may not make": no certification we do not hold, and never that a team is compliant,
    certified or meets a standard; the team's auditor decides."""
    html = _html(SECURITY)
    said = " ".join(_text(_section(SECURITY, "not-claimed")).split())
    assert "What we do not claim" in said and "We hold no certification." in said and "your auditor decides" in said
    assert not re.search(r"SOC ?2|ISO|NIST|AI Act|\bcertified\b|\bcomplian(t|ce)\b|\bmeets\b", _text(html), re.I)


def test_security_reports_a_problem_with_the_one_action_to_security_md():
    """SECURITY.md's way in is the repository's Security tab, live since 0.1.0 is published (STK-2618): the one action
    links SECURITY.md in the public repository and the line links the tab, the first file each row names links it too,
    and nothing says the source is still to come (STK-5342)."""
    report = _section(SECURITY, "report")
    assert re.findall(r'<a class="btn([^"]*)" href="([^"]+)">(.*?)</a>', report) \
        == [(" primary", f"{BUILD.REPO}/blob/main/SECURITY.md", "Read SECURITY.md")]
    assert f'<a href="{BUILD.REPO}/security">Security tab</a>' in report
    assert "Security tab" in (ROOT / "SECURITY.md").read_text()
    rows = _section(SECURITY, "where-to-check")
    assert rows.count(f'<a href="{BUILD.REPO}/blob/main/SECURITY.md"><code>SECURITY.md</code></a>') == 2
    assert f'<a href="{BUILD.REPO}/tree/main/src/mandately/adapters"><code>src/mandately/adapters/</code></a>' in rows
    assert f'<a href="{BUILD.REPO}">Mandately\'s source on GitHub</a>' in rows


def test_todays_answer_about_where_code_goes_is_this_pages():
    """Today's page answered "Where does my code go?" in its questions (from git at TODAY_BASE); the Security page says
    the same, word for word."""
    today = re.search(r"Where does my code go\?</summary>\s*<p>(.*?)</p>", _html(TODAY), re.S)
    assert today and " ".join(today.group(1).split()) in " ".join(_text(_html(SECURITY)).split())


@pytest.mark.parametrize("width", [1280, 400])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_security_reads_at_both_widths(browser, serve, scheme, width):
    """Every answer and its place to check on screen, the four places in a row at 1280 px and one under another at
    400 px, the table one answer under another there too, and the one action a link to SECURITY.md."""
    page, ctx, *_ = visit(browser, serve(SITE) + SECURITY.address, scheme, width)
    for key in CHECKS:
        assert page.locator(f"#{key} .from code").first.is_visible(), key
        box = page.locator(f"#{key}").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width, key
    tops = [page.locator(".moves li").nth(i).bounding_box()["y"] for i in range(4)]
    assert (len(set(tops)) == 1) == (width > 760)
    assert page.locator(".checks thead").is_visible() == (width > 760)
    action = page.locator("#report .btn.primary")
    assert action.is_visible() and action.get_attribute("href") == f"{BUILD.REPO}/blob/main/SECURITY.md"
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    ctx.close()


def _released(monkeypatch):
    """The Changelog as it reads once 0.1.0 is published: its entry on, so the frame links it, and its page."""
    on = BUILD.PAGE_OF["changelog"]._replace(on=True)
    monkeypatch.setitem(BUILD.PAGE_OF, "changelog", on)
    return on, BUILD.versioned(BUILD.email_off(BUILD.site_page(on)), SITE)


def _table() -> list[tuple[str, str, str]]:
    """docs/reference/changelog.md's versions table, read here on its own."""
    text = (ROOT / "docs/reference/changelog.md").read_text()
    head = "| version | ledger schema | rules format |\n|---|---|---|\n"
    rows = text.split(head, 1)[1].split("\n\n", 1)[0].splitlines()
    return [tuple(c.strip() for c in r.strip("|").split("|")) for r in rows]


def test_the_changelog_is_off_until_0_1_0_is_published():
    """Its entry is on exactly when RELEASED is, the one condition the docs' `<!-- if released -->` blocks read, so
    publishing 0.1.0 turns it on with them; until then it is the one line of an off page and holds no version."""
    p = BUILD.PAGE_OF["changelog"]
    assert p.on is BUILD.RELEASED
    assert p.when == "It is published with the first version, 0.1.0." and "STK-2618" in p.why and "RELEASED" in p.why
    assert p.description
    if not BUILD.RELEASED:
        assert _main(p) == BUILD.off_main(p)
        assert 'class="version"' not in _html(p) and "Ledger schema" not in _html(p)


def test_the_changelogs_versions_are_the_docs_table_written_once():
    """The page's versions are the docs' Changelog table's, the newest first, each with its ledger schema and rules
    format, and its notes read as the docs' page reads them: a release note is written once, in
    docs/reference/changelog.md."""
    main = BUILD.changelog_main()
    shown = re.findall(r'<section class="version" id="v([0-9-]+)"><div class="vhead"><h2>([0-9.]+)</h2>'
                       r'<p class="vmeta">Ledger schema (\d+) · rules format (\d+)</p>', main)
    table = _table()
    assert table and [(v, s, f) for _, v, s, f in shown] == list(reversed(table))
    assert [a for a, *_ in shown] == [v.replace(".", "-") for v, *_ in reversed(table)]
    docs = (ROOT / "docs/reference/changelog.html").read_text()
    for v, *_ in table:
        site_notes = main.split(f"<h2>{v}</h2>", 1)[1].split('<div class="notes">', 1)[1].split("</div></section>", 1)[0]
        docs_notes = docs.split(f'<h2 id="{v.replace(".", "-")}">{v}</h2>', 1)[1].split("<h2", 1)[0].split("</article>", 1)[0]
        assert " ".join(_text(site_notes).split()) in " ".join(_text(docs_notes).split()), v
        for href in re.findall(r'href="([^"]+)"', site_notes):
            assert href.startswith("https://mandately.dev/"), (v, href)


def test_a_version_without_its_section_stops_the_build(tmp_path, monkeypatch):
    md = tmp_path / "changelog.md"
    md.write_text("| version | ledger schema | rules format |\n|---|---|---|\n| 0.1.0 | 3 | 1 |\n| 0.2.0 | 5 | 5 |\n\n"
                  "## 0.1.0\n\nThe first version.\n")
    monkeypatch.setattr(BUILD, "CHANGELOG", md)
    with pytest.raises(SystemExit, match="0.2.0"):
        BUILD.changelog()


def test_the_changelog_once_released_is_indexed_linked_and_claims_only_its_list(monkeypatch):
    """Once on, the page is indexed at /changelog, the footer links it, its one action is Read the upgrade guide (the
    guide's address, not the /upgrade that redirects to it), and its words pass the same checks as every page."""
    on, html = _released(monkeypatch)
    assert '<meta name="robots"' not in html and '<link rel="canonical" href="https://mandately.ai/changelog">' in html
    assert BUILD.stacked(BUILD.site_footer("changelog")) in html
    assert '<a href="/changelog" aria-current="page">Changelog</a>' in BUILD.site_footer("changelog")
    assert '<a href="/changelog">Changelog</a>' in BUILD.site_footer(BUILD.NOT_FOUND)
    main = re.search(r"<main\b.*?</main>", html, re.S).group()
    assert re.findall(r'<a class="btn[^"]*" href="([^"]+)"', main) \
        == ["https://mandately.dev/workspace-management/upgrades"]
    assert "<script" not in html and main.count("<h1") == 1
    for phrase in ("Asks reach you", "turn the rules on"):
        assert phrase not in html, phrase
    text = _text(html)
    for detail in BUILD.BUSINESS:
        text = text.replace(detail, " ")
    claims = private(ROOT / "copy/claims.md").read_text()
    assert [n for n in set(re.findall(r"\b\d{3,}\b", text)) if n not in claims] == []
    lint = _load("copy_lint", ROOT / "scripts/copy_lint.py")
    assert "\u2014" not in text and [w for w, rx in lint.banned() if rx.search(text)] == []
    for href in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', main):
        assert re.match(r"https://mandately\.dev/", href), href


def test_customers_waits_for_a_customers_word_in_writing_and_names_nobody():
    """Customers (the canvas's WebGated board: a trial's report, as the customer agreed to publish it) stays off until a
    customer agrees in writing to publish its trial's report (claims.md: nothing about a customer or a trial, named or
    anonymised, without it; the trial agreement's clause under legal/). Until then the page names no customer, partner
    or trial: no line of the private names list (.publish-names) is on it. The frame names only our own company, in its
    link to How we run it (STK-4819), never a customer (claims.md)."""
    p = BUILD.PAGE_OF["customers"]
    assert (p.address, p.on) == ("/customers", False)
    assert p.when == "It is published when a customer agrees in writing to publish its trial's report."
    assert p.why == "claims.md: Anything about a customer or a trial, named or anonymised"
    assert private_names(_main(p)) == []
    frame = _html(p).replace(_main(p), "")
    assert all(re.fullmatch(n, COMPANY, re.I) for n in private_names(frame)), private_names(frame)


SCENARIOS = {"fix": "Change", "small": "Change", "outcome": "Epic", "incident": "Incident",
             "measurement": "Measurement", "rollout": "Rollout"}     # the design's "Five playbooks" (STK-2766)


HOW = BUILD.PAGE_OF["how-it-works"]
# Each pill of How we work (STK-4816, moved from today's page) and the words of copy/claims.md's built row it rests on:
# a Built pill only on what the row lists as built, a Planned one only on what it names as not built (the plan's design
# call 5: today's page called every playbook and four principles Planned; the phase and the appetite moved to built in
# the row with STK-4816, from core/phases.py and core/appetite.py).
PILLS = {
    "outcome lists, as rules files": ("Built", "outcome lists"),
    "who starts and merges each kind of work": ("Built", "the classes say whose word starts and merges each kind of work"),
    "the 5 playbooks and their exits, as rules files": ("Built", "the 5 playbooks"),
    "each item's phase, read from its exit word or its result": ("Built", "each item's phase in its playbook"),
    "a wait ends when what it names happens": ("Built", "a wait ends when what it names happens"),
    "a plan or build phase past its appetite is held, and a person asked": ("Built", "a plan or build phase past its appetite"),
    "the outcome check": ("Built", "the outcome check"),
    "the 4 kinds of work, the shift and the mix in the report": ("Built", "the 4 kinds of work"),
}


def _how_we_work(html: str) -> str:
    return html.split('id="how-we-work"', 1)[1].split('<div class="band dark"', 1)[0]


def _built_row() -> tuple[str, str]:
    """copy/claims.md's built row, split into what it lists as built and what it names as not built."""
    row = next(line for line in private(ROOT / "copy/claims.md").read_text().splitlines() if line.startswith("| Built: "))
    built, not_built = row.split("|")[1].split("Not built, never said as built:")
    return built, not_built


def test_how_we_work_says_what_is_built_and_traces_its_numbers():
    """How we work (STK-2766, on How it works since STK-4816): each principle says what is built today and what is
    planned, every playbook is built as a rules file whose phases Mandately reads and whose plan and build appetites it
    holds, never the order of the tasks inside a phase, and every number
    of three digits or more in it is one copy/claims.md carries, so a number never ships without its source."""
    section = _how_we_work(_main(HOW))
    principles = re.findall(r"<li>.*?</li>", section.split("</ol>", 1)[0], flags=re.S)
    assert len(principles) == 5
    for p in principles:
        assert re.search(r'<span class="pill(?: go)?">(Built|Planned)</span>', p), p[:80]
    plays = re.findall(r'<div class="play" id="play-(\w+)">(.*?)</ol>', section, flags=re.S)
    assert {k for k, _ in plays} == {v.lower() for v in SCENARIOS.values()}
    for k, body in plays:
        assert f'<b>{k.capitalize()}</b><span class="pill go">Built</span>' in body, k
        assert "<li class=\"exit" in body, k
    said = " ".join(_text(section.split('<p class="key">', 1)[1]).split())
    assert "playbooks.yml" in said and "Mandately reads which phase each item is in from its exit word or its result" in said
    assert "holds a plan or build phase past its appetite" in said
    assert "A playbook never fixes the order of the tasks inside a phase." in said
    claims = private(ROOT / "copy/claims.md").read_text()
    text = re.sub(r"<[^>]+>", " ", section)
    for n in set(re.findall(r"\b\d{3,}\b", text)):
        assert n in claims, n


def test_how_we_works_pills_are_true_to_the_claims_built_row():
    """A pill says Built only for what claims.md's built row lists, Planned only for what it names as not built, and
    every built part of the row has its pill; what the row names as not built is never on a Built pill."""
    built, not_built = _built_row()
    section = _how_we_work(_main(HOW))
    pills = [(state, " ".join(_text(what).split()))
             for state, what in re.findall(r'<span class="st"><span class="pill(?: go)?">(Built|Planned)</span>(.*?)</span>',
                                           section.split("</ol>", 1)[0], re.S)]
    assert sorted({w for _, w in pills}) == sorted(PILLS)
    for state, what in pills:
        assert state == PILLS[what][0], what
        assert PILLS[what][1] in (built if state == "Built" else not_built), what
    shown = " ".join(w for state, w in pills if state == "Built")
    for part, words in {"the classes say whose word starts and merges": "who starts and merges",
                        "outcome lists": "outcome lists", "the 5 playbooks": "the 5 playbooks",
                        "the 4 kinds of work": "the 4 kinds of work", "the outcome check": "the outcome check",
                        "a wait ends when what it names happens": "a wait ends when what it names happens",
                        "the shift": "the shift", "the mix in the report": "the mix in the report",
                        "each item's phase in its playbook": "each item's phase",
                        "a plan or build phase past its appetite": "past its appetite is held"}.items():
        assert part in built and words in shown, part
    for limit in ("the order of the tasks inside a phase", "an appetite on any phase but plan and build"):
        assert limit in not_built and limit not in shown, limit


# The four steps of How it works (the canvas's WebHow board): each its words beside the app's own frame (UI38), but the
# first, whose frame is the terminal where `mand start` runs (src/mandately/cli/start.py, init.py: the 3 questions).
STEPS = [("day-1", "Day 1", "One command, a pull request with your rules", None),
         ("first-week", "The first week", "It watches and changes nothing", "overview"),
         ("every-day", "Every day", "Your word, only where the rules leave it open", "inbox"),
         ("over-time", "Over time", "Rules form from your own answers", "flows-pull-requests")]


def _step(key: str) -> str:
    return _main(HOW).split(f'id="{key}"', 1)[1].split('<div class="band', 1)[0]


def test_how_it_works_is_on_the_menu_with_the_mandate_and_its_four_steps():
    """On the list, so the header and the footer link it; the hero says the edge and defines the mandate once (voice.md),
    then the four steps in order, each with its frame captioned Sample data."""
    assert HOW.on and HOW.description
    for p in PAGES:
        assert 'href="/how-it-works"' in BUILD.site_header(p.name) + BUILD.site_footer(p.name), p.name
    main = _main(HOW)
    hero = " ".join(_text(main.split('id="day-1"', 1)[0]).split())
    assert "Your rules decide. You are asked only at the edge." in hero
    assert "The mandate is the rules your team writes for who may decide what." in hero
    assert [m for m in re.findall(r'<div class="band [a-z]+" id="([a-z0-9-]+)">', main)][:4] == [k for k, *_ in STEPS]
    figures = {name for name, *_ in BUILD.figures()}
    for key, eyebrow, heading, frame in STEPS:
        step = _step(key)
        assert f'<p class="eyebrow">{eyebrow}</p>' in step and f'<h2 class="sh">{heading}</h2>' in step, key
        assert " ".join(_text(step.split("<figcaption>", 1)[1]).split()).endswith("Sample data."), key
        if frame:
            assert frame in figures, key
            assert f'srcset="/screens/{frame}-dark.png"' in step and f'src="/screens/{frame}-light.png"' in step, key
            assert (SITE / "screens" / f"{frame}-light.png").read_bytes() == (ROOT / f"docs/screens/{frame}-light.png").read_bytes()
            assert (SITE / "screens" / f"{frame}-dark.png").read_bytes() == (ROOT / f"docs/screens/{frame}-dark.png").read_bytes()
    install = re.findall(r'<a class="btn primary" href="([^"]+)">Read the install guide</a>', main)
    assert install == ["https://mandately.dev/getting-started/"]     # the guide's own address, never the redirect


def test_each_step_says_no_more_than_its_source():
    """Each step's words are as wide as the code they rest on, never wider: the first week is a watch week only on a
    board with history and the team's choice (cli/init.py `board_has_history`, the watch question); `hold` stops agents
    getting new work until `release`, running work going on (core/control.py); and a rule forms from 3 same answers,
    never for a path that always needs the owner or a class kept with a person (core/proposals.py)."""
    def words(key):
        return re.sub(r" ([;:,.])", r"\1", " ".join(_text(_step(key).split("<figure", 1)[0]).split()))
    week = words("first-week")
    assert "On a board with history, the first week is a watch week unless you choose rules on." in week
    init = (ROOT / "src/mandately/cli/init.py").read_text()
    assert "def board_has_history" in init and "Watch for a week first, or rules on now?" in init
    day = words("every-day")
    assert "hold stops agents getting new work until release; work already running goes on." in day
    assert "hold stops work" not in day
    assert "`hold` stops agents getting new work" in (ROOT / "src/mandately/core/control.py").read_text()
    later = words("over-time")
    assert "on 3 issues" in later and "REPEATS = 3" in (ROOT / "src/mandately/core/proposals.py").read_text()
    assert ("Paths that always need the owner, and classes kept with a person such as A and B, are never proposed."
            in later)
    proposals = (ROOT / "src/mandately/core/proposals.py").read_text()
    assert "Never proposed: a path in sensitive.yml" in proposals and "a class listed\nabove classes.yml `default`" in proposals
    day1 = words("day-1")
    assert "stops only" not in day1 and "a yes before it installs or merges" in day1


def test_day_one_shows_mand_start_as_the_command_line_says_it():
    """The terminal says what `mand start` and `mand init` print: the 3 questions in their words and the pull request's
    line (src/mandately/cli/start.py, init.py), never `mand init`'s 8 questions of today's page."""
    term = _html_text.unescape(_text(_step("day-1").split('<pre class="code">', 1)[1].split("</pre>", 1)[0]))
    lines = [" ".join(line.split()) for line in term.splitlines() if line.strip()]
    init, start = (ROOT / "src/mandately/cli/init.py").read_text(), (ROOT / "src/mandately/cli/start.py").read_text()
    assert len(lines) == 6 and lines[0] == "$ mand start wexby/api"
    for n, question in enumerate(lines[1:4], 1):
        assert question.startswith(f"{n}/3 ") and question.removeprefix(f"{n}/3 ") in init, question
    assert "Mandately: your team's rules. Its body lists every default." in start and lines[4].endswith(
        "Mandately: your team's rules. Its body lists every default.")
    assert lines[5].startswith("Merge it now? This is your go on the rules.") and "Merge it now? This is your go on the rules." in start
    words = " ".join(_text(_step("day-1").split("<figure", 1)[0]).split())
    assert "2 sign-ins, 3 questions" in words and "8 questions" not in words


@by_name
def test_every_number_on_a_page_is_one_claims_md_carries(p):
    """Every number of three digits or more in a page's words is one copy/claims.md carries, so a number never ships
    without its source; the business details every page shows (BW 3:15d) are the company's, not a claim."""
    text = _text(_html(p))
    for detail in BUILD.BUSINESS:
        text = text.replace(detail, " ")
    claims = private(ROOT / "copy/claims.md").read_text()
    for n in sorted(set(re.findall(r"\b\d{3,}\b", text))):
        assert n in claims, (p.name, n)


# How we run our own company (STK-4819): these tests read its name from the page's title in the page list, one source.
OURS = next(p for p in PAGES if p.title.startswith("How we run "))
COMPANY = OURS.title.removeprefix("How we run ")
SCALE = "One company, one owner, one repository, 5.8 weeks on the board."
WINDOW = re.compile(r"\d{1,2} \w+ to \d{1,2} \w+ 20\d\d")


@by_name
def test_the_page_says_how_we_run_our_company_as_claims_md_allows(p):
    """claims.md: "this is how we run <the company>, our own company", never "Mandately runs <the company>" or "the
    same model" (the company runs the control plane Mandately is cut from, and "model" reads as an AI model)."""
    text = " ".join(_text(_html(p)).split()).lower()
    for phrase in (f"mandately runs {COMPANY.lower()}", "the same model"):
        assert phrase not in text, (p.name, phrase)


def _main_of(html: str) -> str:
    return re.search(r"<main\b.*?</main>", html, re.S).group()


def _bands(html: str) -> list[str]:
    return re.split(r'(?=<div class="band\b)', _main_of(html))[1:]


def test_how_we_run_our_company_gives_every_number_its_source_window_and_caveat():
    """The page is on, in the header and the footer; each band that shows a number says its window and source in its
    own line, the three headline numbers with the scale caveat, the study's 633 with its caveat beside it (about 1 in 10
    could be a fix or a feature); 1.02 with its definition; 1,773 and 305 a week are one fact, so only 1,773 is
    quoted."""
    html = _html(OURS)
    assert OURS.on and (COMPANY, OURS.name) in BUILD.HEADER and (OURS.title, OURS.name) in dict(BUILD.FOOTER)["Learn"]
    text = " ".join(_text(_main_of(html)).split())
    assert text.count(f"This is how we run {COMPANY}, our own company") == 1
    assert "305" not in text
    assert "an owner touch is a commit of the owner's own, a comment on the board" in text
    numbered = 0
    for band in _bands(html):
        words = " ".join(_text(band).split())
        if '<span class="v">' in band:
            numbered += 1
            src = re.findall(r'<p class="src">(.*?)</p>', band, re.S)
            assert len(src) == 1 and WINDOW.search(src[0]) and COMPANY in src[0], words[:60]
        if "1,773" in words:
            assert SCALE in words
        if "633" in words:
            assert "1 in 10" in words and "13 October to 2 November 2026" in words, words[:60]
    assert numbered == 2


def test_how_we_got_here_moved_from_todays_page_as_it_reads():
    """Today's How we got here at its new home (parity, STK-3672): its heading, line, three sources and source line read
    word for word as on today's page, and the review is said as claims.md's row allows (another agent)."""
    def section(html):
        part = html.split('<h2 class="sh">How we got here</h2>', 1)[1].split("</div></div>", 1)[0]
        return " ".join(_text(part).split())
    today, moved = section(_html(TODAY)), section(_html(OURS))
    assert moved == today
    for name in ("Flow Framework", "SRE error budgets", "Shape Up", "ITIL", "PRINCE2", "Another agent"):
        assert name in moved, name


def test_how_we_work_maps_each_scenario_to_its_playbook_without_a_script():
    """Each scenario is a radio the stylesheet reads (:has), so the page needs no script: one CSS rule per scenario
    shows its playbook, and the first scenario is checked, so the page reads without a click."""
    section = _how_we_work(_main(HOW))
    css = (SITE / "styles.css").read_text()
    radios = re.findall(r'<input type="radio" name="scenario" id="sc-(\w+)"[^>]*>', section)
    assert radios == list(SCENARIOS)
    assert 'id="sc-fix" value="fix" checked>' in section
    for k, play in SCENARIOS.items():
        assert f'<label for="sc-{k}">' in section, k
        assert f".pick:has(#sc-{k}:checked) #play-{play.lower()}" in css, k


# Open core (STK-4818): the licence by part as LICENSING.md states it, free to run on your own machine, what is
# commercial, and prices with no figure until they are set.
OPEN_CORE = BUILD.PAGE_OF["open-core"]
FREE = "Running Mandately on your own machine or server, for your own organisation's work, is free"
PARTS = {"core": "Business Source License 1.1", "adapters": "Apache-2.0", "rules": "Zero-Clause BSD (0BSD)",
         "name": "Not licensed"}


def test_open_core_says_free_to_run_only_with_its_claims_row():
    """The page says running it yourself is free only beside the claims.md row that sources it (MapWeb: "a row for
    'free to run' is needed"), and says it as the row does: for your own organisation's work, never that Mandately
    is free."""
    claims = private(ROOT / "copy/claims.md").read_text()
    assert f"| {FREE}: " in claims and 'LICENSING.md` "May my team use Mandately at work?"' in claims
    text = " ".join(_text(_main(OPEN_CORE)).split())
    assert FREE + "." in text
    assert not re.search(r"Mandately is free|free (?:software|of charge|forever)", text, re.I)


def test_open_core_names_each_part_with_its_licence():
    """Four parts, each with the licence LICENSING.md gives it, the core's change to Apache-2.0 after 3 years, and the
    name and mark left to TRADEMARKS.md."""
    rows = dict(re.findall(r'<tr id="(\w+)">(.*?)</tr>', _main(OPEN_CORE), re.S))
    assert list(rows) == list(PARTS)
    for part, licence in PARTS.items():
        assert licence in rows[part], part
    assert "Each release becomes Apache-2.0 3 years after its first public distribution." in rows["core"]
    assert "TRADEMARKS.md" in rows["name"] and "uses or works with Mandately" in rows["name"]


def test_open_core_calls_the_core_source_available_and_only_the_adapters_open_source():
    """claims.md's licence row: open core or source available for the core, never open source; the one sentence or
    row that says open source is about the adapters."""
    main = _main(OPEN_CORE)
    text = " ".join(_text(main).split())
    assert "Open core" in text and "The core is source available." in text
    said = [s for s in re.split(r"(?<=\.)\s+|</tr>", main) if "open source" in s.lower()]
    assert said and all("adapters" in s and "core" not in s.lower() for s in said), said


def test_open_core_prices_carry_no_figure_and_the_one_action_is_the_letter():
    """Prices are per company per month and not set yet (04_decisions "price and unit"): no figure, no currency, and
    no trial named (claims.md: Claims we may not make). The page's one action is a letter to the founder, kept out of
    Cloudflare's email rewrite; its other links are the files of the public repository its source line names
    (STK-5342)."""
    main = _main(OPEN_CORE)
    text = " ".join(_text(main).split())
    assert "Per company per month. The figures are not set yet, so this page names none." in text
    assert "trial" not in text.lower()
    assert not re.search(r"[$€£¥]|\b(?:EUR|USD|GBP|euros?|dollars?)\b|/\s*(?:month|mo)\b", text, re.I)
    assert set(re.findall(r"\d+(?:[.,]\d+)*", text)) <= {"0", "1.1", "2.0", "3", "0.1.0"}
    assert re.findall(r'<a\b[^>]*\bclass="btn[^>]*>', main) == ['<a class="btn primary" href="mailto:hello@mandately.ai">']
    assert re.findall(r'<a href="([^"]+)">', main) == [f"{BUILD.REPO}/blob/main/{f}" for f in (
        "LICENSING.md", "LICENSE", "src/mandately/adapters/LICENSE", "src/mandately/packs/LICENSE")]
    assert ('<!--email_off--><a class="btn primary" href="mailto:hello@mandately.ai">Write to hello@mandately.ai</a>'
            '<!--/email_off-->') in main


def test_the_address_is_kept_out_of_cloudflares_email_obfuscation():
    """Cloudflare swaps an email address for a script that the content security policy blocks (it showed "[email
    protected]" live, 2026-11-03): every address, ours or an example's, sits inside <!--email_off--> ... <!--/email_off-->, which it skips."""
    for p in PAGES:
        rest = re.sub(r"<!--email_off-->.*?<!--/email_off-->", "", _html(p), flags=re.S)
        assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}", rest), p.file


def test_every_page_names_the_business_as_dutch_law_requires():
    """BW 3:15d: a commercial site shows who runs it, the street address, the KvK and VAT numbers and an email address
    (the same details as the operating team's terms, section 14)."""
    assert BUILD.BUSINESS == ("Q. Khan Consulting, trading as Mandately", "Box G4192, Keurenplein 41, 1069 CD Amsterdam",
                              "KvK 97664766", "VAT NL003528046B27")
    for p in PAGES:
        text = _html(p)
        for detail in (*BUILD.BUSINESS, "hello@mandately.ai"):
            assert detail in text, (p.file, detail)


# Legal (STK-4821, the canvas's WebLegal board): the licence, the trademarks and the imprint on, each true to its
# source file; Privacy and Terms listed, marked not published yet with what publishes them, and linked nowhere.
LEGAL = BUILD.PAGE_OF["legal"]
ENTRIES = ["Privacy", "Terms", "Licence", "Trademarks", "Imprint"]      # the canvas's order
UNPUBLISHED = "It is published once its text is written and has had a legal read."
NO_COOKIE = "This site sets no cookie, runs no script and loads nothing from another site."


def _words(html: str) -> str:
    return " ".join(_text(html).split())


def _section(p, name: str) -> str:
    return re.search(rf'<section class="[^"]*" id="{name}".*?</div></section>', _main(p), re.S).group()


def _markdown_words(text: str) -> str:
    """A Markdown line's words as a page shows them: links to their text, code to its words."""
    return " ".join(re.sub(r"`([^`]*)`", r"\1", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)).split())


def test_legal_is_on_in_the_footer_and_lists_its_five_texts():
    """Legal is on the frame and in the footer's Company column on every page; its list names the five texts in the
    canvas's order, the three on linking to their sections, and says the site's one privacy fact as a fact."""
    assert LEGAL.on
    for p in PAGES:
        assert f'<a href="{LEGAL.address}"' in BUILD.site_footer(p.name).replace(' aria-current="page"', ""), p.name
    entries = re.findall(r"<li(?: id=\"(\w+)\")?><(?:b|a href=\"#(\w+)\")>([^<]+)</(?:b|a)>",
                         _main(LEGAL).split('<ul class="lg-entries">', 1)[1].split("</ul>", 1)[0])
    assert [name for *_, name in entries] == ENTRIES
    for off, on, name in entries:
        assert (off or on) == name.lower(), name
        if on:
            assert f'id="{on}"' in _main(LEGAL), on
    assert NO_COOKIE + " That is how the site is built, not a privacy policy." in _words(_main(LEGAL))
    claims = private(ROOT / "copy/claims.md").read_text()
    assert "| mandately.ai sets no cookie, runs no script and loads nothing from another site." in claims


def test_legal_marks_privacy_and_terms_off_with_their_condition_and_no_link():
    """Privacy and Terms are entries marked not published yet, each with what publishes it and no link, while
    legal/ holds no privacy policy and no terms (STK-2624's read covered the trial agreement, the standards mapping
    and the licence); a text for either arriving there fails this, so the page turns it on in the same change."""
    for name in ("privacy", "terms"):
        li = re.search(rf'<li id="{name}">(.*?)</li>', _main(LEGAL)).group(1)
        assert "<a" not in li and "href" not in li, name
        assert _words(li) == f"{name.capitalize()} Not published yet {UNPUBLISHED}"
        assert '<span class="pill">Not published yet</span>' in li
    held = [f.name for f in private(ROOT / "legal").rglob("*") if re.search(r"privacy|terms", f.name, re.I)]
    assert held == []
    assert not re.search(r"privacy policy|terms of (?:use|service)", _words(_main(LEGAL)).replace(
        "not a privacy policy", ""), re.I)


def test_legal_licence_table_is_licensing_mds():
    """Each row of LICENSING.md's table, part and licence, stands on the page as written there, its first letter in
    sentence case, and its pointer to TRADEMARKS.md a link to the page's Trademarks."""
    md = (ROOT / "LICENSING.md").read_text()
    table = md.split("| part | licence |", 1)[1].split("\n\n", 1)[0]
    want = []
    for line in table.strip().splitlines()[1:]:
        part, licence = (_markdown_words(c) for c in line.strip("|").split("|"))
        want.append((part[0].upper() + part[1:], (licence[0].upper() + licence[1:]).replace("TRADEMARKS.md", "Trademarks")))
    rows = re.findall(r'<tr><th scope="row">(.*?)</th><td>(.*?)</td></tr>', _section(LEGAL, "licence"))
    assert [(_words(a), _words(b)) for a, b in rows] == want
    assert rows[-1][1].endswith('<a href="#trademarks">Trademarks</a>')


def test_legal_says_what_you_may_do_and_what_is_commercial_in_licensing_mds_words():
    """Each thing you may do, and each thing that needs a commercial licence, opens with LICENSING.md's own words, and
    the page says, as LICENSING.md does, that the licence decides where the two differ."""
    md = _markdown_words((ROOT / "LICENSING.md").read_text()).lower()
    for part in ("may", "commercial"):
        spans = re.findall(r"<li><b>[^<]+</b><span>(.*?)</span></li>", _section(LEGAL, "licence").split(
            f'id="{part}"', 1)[1].split("</ul>", 1)[0])
        assert spans, part
        for span in spans:
            first = re.split(r"(?<=\.)\s", _words(span))[0].rstrip(".")
            assert first.lower() in md, first
    assert "Where this page and a licence differ, the licence decides." in _words(_section(LEGAL, "licence"))
    assert "Where it and a licence differ, the licence decides." in (ROOT / "LICENSING.md").read_text()


def test_legal_trademarks_are_trademarks_mds():
    """The trademark notice is TRADEMARKS.md's first paragraph word for word; the plain words after it keep its
    second paragraph's grant and its permission."""
    paras = [" ".join(p.split()) for p in (ROOT / "TRADEMARKS.md").read_text().split("\n\n")[1:]]
    section = _section(LEGAL, "trademarks")
    assert _words(re.search(r'<p class="lg-mark">(.*?)</p>', section, re.S).group(1)) == paras[0]
    said = _words(section)
    for sentence in ("Neither the Business Source License nor the Apache License grants a right to use them.",
                     "You may say that your work uses or works with Mandately."):
        assert sentence in paras[1] and sentence in said, sentence
    assert "written permission" in said and "hello@mandately.ai" in said


def test_legal_imprint_names_the_company():
    """The imprint is the footer's business details (BW 3:15d) and the address to write to, each beside its label."""
    dl = re.search(r'<dl class="lg-imprint">(.*?)</dl>', _section(LEGAL, "imprint"), re.S).group(1)
    pairs = [(dt, _words(dd)) for dt, dd in re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", dl)]
    assert pairs == list(zip(["Name", "Address", "Chamber of Commerce", "VAT number", "Email"],
                             [*BUILD.BUSINESS, "hello@mandately.ai"]))


def test_the_contact_page_reaches_the_founder_and_names_the_company():
    """Contact (STK-4820, the canvas's WebLegal Contact frame): one action, a mail to hello@mandately.ai inside
    email_off, and the company's details as BW 3:15d asks; no form, as the site runs no script and posts nothing (its
    content security policy says form-action 'none')."""
    p = BUILD.PAGE_OF["contact"]
    main = _main(p)
    assert p.on and p.address in re.findall(r'href="([^"]+)"', BUILD.site_footer(BUILD.NOT_FOUND))
    assert re.search(r'<h1 class="sh">Talk to the founder</h1>', main)
    assert re.findall(r'<a class="btn primary" href="([^"]+)">([^<]+)</a>', main) \
        == [("mailto:hello@mandately.ai", "Write to hello@mandately.ai")]
    assert "<!--email_off--><a class=\"btn primary\" href=\"mailto:hello@mandately.ai\">" in main
    dds = re.findall(r"<dd>(.*?)</dd>", main)
    assert dds == list(BUILD.BUSINESS)
    assert "<form" not in _html(p) and "<input" not in main
    assert "form-action 'none'" in (SITE / "_headers").read_text()


def test_every_tag_closes_in_order():
    from html.parser import HTMLParser
    void = {"meta", "link", "br", "img", "input", "path", "circle", "rect", "hr", "source"}

    class Balance(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack, self.bad = [], []

        def handle_starttag(self, tag, attrs):
            if tag not in void:
                self.stack.append(tag)

        def handle_endtag(self, tag):
            if tag in void:
                return
            if not self.stack or self.stack[-1] != tag:
                self.bad.append((tag, self.getpos()))
            if tag in self.stack:
                while self.stack.pop() != tag:
                    pass
    for p in PAGES:
        b = Balance()
        b.feed(_html(p))
        assert (p.file, b.bad, b.stack) == (p.file, [], [])


@by_name
def test_every_link_goes_somewhere_that_exists(p):
    """A link inside the site is its clean address (/how-it-works serves how-it-works.html, as the docs' /install
    does) or a file of site/."""
    html = _html(p)
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    for href in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', html):
        if href.startswith("#"):
            assert href[1:] in ids, href
        elif href.startswith("/"):
            path = href.split("#")[0].lstrip("/")
            assert href == "/" or (SITE / path).is_file() or (SITE / f"{path}.html").is_file(), href
        else:
            assert re.match(r"https://(mandately\.dev(/|$)|github\.com/mandately/mandately(/|$)|pypi\.org/project/"
                            r"mandately/$)|mailto:hello@mandately\.ai$", href), href


def test_every_pages_words_pass_the_copy_lint():
    """scripts/copy_lint.py reads site/**: each page of the list is among its files, with no em-dash and no banned
    word (copy/banned.txt)."""
    lint = _load("copy_lint", ROOT / "scripts/copy_lint.py")
    linted, rules = set(lint.files()), lint.banned()
    for p in PAGES:
        assert SITE / p.file in linted, p.file
        text = _text(_html(p))
        assert "\u2014" not in text, p.file
        assert [w for w, rx in rules if rx.search(text)] == [], p.file


# --- Home (STK-4815): every section of today's page has its place ------------------------------------------------
HOME = BUILD.PAGE_OF["home"]
# Each heading of today's page (index.html, its h1 and h2s) and where it lands: the heading on Home it lands under, or
# the page and the item that write it (the plan's design call 4: nothing of today's page is dropped without the owner's
# word; the parity item, STK-4828, reads this side by side).
LANDS = {
    "Write down what your agents may decide.": "Write down what your agents may decide.",
    "Many agents, one way of working": "Many agents, one way of working",
    "3 steps, and the rest is on the record": "Start with a watch week",
    "Start from good practice": "Start from good practice",
    "One ledger, every decision on it": "One ledger, every decision on it",
    "Measured against your own history": "Measured against your own history",
    "This is how we run Stackable, our own company": "This is how we run Stackable, our own company",
    "How we work": ("how-it-works", "STK-4816"),
    "How we got here": ("stackable", "STK-4819"),
    "Start with a watch week": "Start with a watch week",
    "Open core. Runs on your machine.": "Open core. Runs on your machine.",
    "Questions": "Questions",
    "Your rules, your machine, one record.": "Your rules, your machine, one record.",
}


def _headings(html: str) -> list[str]:
    return [" ".join(_text(h).split()) for h in re.findall(r"<h[12]\b[^>]*>(.*?)</h[12]>", html, re.S)]


def test_every_section_of_todays_page_has_its_place_on_home_or_its_page():
    today, home = _headings(_html(TODAY)), _headings(_main(HOME))
    assert sorted(today) == sorted(LANDS)
    for heading, lands in LANDS.items():
        if isinstance(lands, str):
            assert lands in home, heading
        else:
            assert lands[0] in BUILD.PAGE_OF and re.fullmatch(r"STK-\d+", lands[1]), heading
    assert 'id="how"' in _main(HOME)          # today's one in-page address keeps its section


def _faq(html: str) -> list[tuple[str, str]]:
    return [(" ".join(_text(q).split()), " ".join(_text(a).split()))
            for q, a in re.findall(r"<summary>(.*?)</summary><p>(.*?)</p>", html, re.S)]


def _as_home_says(answer: str) -> str:
    """Today's answer in Home's words: a numbered Mandately is a version, and the source, published with 0.1.0
    (STK-2618), is linked (STK-5342)."""
    return answer.replace("The source is published with the first release.", "Read the source on GitHub.") \
        .replace("first release", "first version")


def test_home_keeps_todays_questions_and_their_answers():
    """Today's six questions, in order, with today's answers; the differences are the glossary's word for a numbered
    Mandately (a version: `release` is a person's word) and the source, linked since it is published."""
    today = [(q, _as_home_says(a)) for q, a in _faq(_html(TODAY))]
    assert len(today) == 6 and _faq(_main(HOME)) == today
    assert "mailto:hello@mandately.ai" in _main(HOME)    # Talk to the founder stays beside them until Contact is on


def test_home_starts_the_watch_week_as_the_command_line_does_today():
    """`mand start` is the one command, and it asks 3 questions (src/mandately/cli/start.py, init.py; the docs' Start
    from nothing): today's page says `mand init` asks 8 (MapWeb, Fixes the site needs today)."""
    week = _main(HOME).split('id="how"', 1)[1].split("</section>", 1)[0]
    text = " ".join(_text(week).split())
    assert "mand start your-org/your-repo" in text and "3 questions" in text
    assert "8 questions" not in text and "mand init" not in text
    assert [c for c in re.findall(r"<code>(mand [a-z]+)", week)] == ["mand start", "mand watch", "mand report"]
    start = (ROOT / "src/mandately/cli/start.py").read_text()
    assert "3 questions" in start


def test_home_quotes_stackables_numbers_with_their_source():
    """Claims rows 1, 2 and 4, each with its window and source, and the owner touch with its definition."""
    text = " ".join(_text(_main(HOME)).split())
    for said in ("7 of 1,773", "of the changes merged in 5.8 weeks", "3.2 h", "median of 628 issues", "1.02",
                 "Stackable, 23 September to 3 November 2026, from its git history and board",
                 "An owner touch is a commit of the owner's own, a comment on the board or a board action"):
        assert said in text, said


def test_the_apps_frames_on_a_page_are_the_headless_checks():
    """UI38: a page shows the app's own frames, never one drawn by hand. Each is a row of tests/test_docs.py FIGURES,
    shown light and dark by the reader's scheme, captioned Sample data, and site/screens/ holds the bytes of
    docs/screens/ for exactly the frames the pages show (the build copies them; `--check` holds them)."""
    figures = {name for name, *_ in BUILD.figures()}
    shown = set()
    for p in PAGES:
        for fig in re.findall(r'<figure class="shot">.*?</figure>', _main(p), re.S):
            dark = re.search(r'<source srcset="/screens/([a-z0-9-]+)-dark\.png" media="\(prefers-color-scheme: dark\)">', fig)
            light = re.search(r'<img src="/screens/([a-z0-9-]+)-light\.png" width="\d+" height="\d+"[^>]* alt="[^"]+"', fig)
            assert dark and light and dark.group(1) == light.group(1) in figures, fig[:120]
            assert " ".join(_text(fig).split()).endswith("Sample data."), fig[:120]
            shown |= {f"{light.group(1)}-light.png", f"{light.group(1)}-dark.png"}
    assert {"inbox-light.png", "inbox-dark.png", "overview-light.png", "overview-dark.png"} <= shown
    assert sorted(f.name for f in (SITE / "screens").iterdir()) == sorted(shown)
    for name in shown:
        assert (SITE / "screens" / name).read_bytes() == (ROOT / "docs/screens" / name).read_bytes(), name


# --- Parity (STK-4828): every section of today's page at its new home, on the same claims rows -------------------
# The charter's rule for outcome 5: each section of today's page (index.html) is checked at its new home on the same
# real data (the copy/claims.md rows, the app's own frames) before today's page retires; it retired at the switch
# (STK-5157), and the table reads it from git at TODAY_BASE. A row is today's section (its h1 or h2; the footer; Talk to the founder, the card of
# Questions), the page it lands on and the band there (its heading, or the band's id where it has none), and every
# difference, named with its reason: a line of today's section that is not on the band (`gone`: where it went, or
# why), a line of the band today's section lacks (`added`), a number only one side has (`numbers`), or a part of each
# line taken out before they are compared (`strip`, its difference in `why`). A line is the text between two block
# tags, as `_lines` reads it from the built pages, so a change to a line of either page changes its row here; a key
# of `gone` or `added` is the line, or its start. A row `by` words checks only the words and claims rows it names,
# where today's section is said in another shape (a question's answer as a table row, a card as a licence table). The
# frames beside each other: test_parity_frames_todays_page_beside_each_new_page (SITE_SHOTS). Derived on 2026-12-07
# at mandately 314cb2a4 from the built pages (docs/loop-runbook/METHOD.md: derive, don't search).
BLOCK = (r"div|p|li|td|th|tr|dt|dd|h1|h2|h3|summary|figcaption|pre|label|section|article|table|ol|ul|details|figure|"
         r"blockquote|header|footer|main|nav|form|fieldset|legend|br")
NUMBER = re.compile(r"\d[\d,.:]*\d|\d")
FOOTER, FOUNDER, CARD = "footer", "Talk to the founder", ".contact"      # the card of Questions, on both pages


@dataclasses.dataclass(frozen=True)
class Parity:
    section: str                            # today's section: its h1 or h2, FOOTER, or FOUNDER (the card of Questions)
    page: str                               # the page it lands on (SITE_PAGES), or "*" for every page
    home: str                               # the band there: its h1 or h2, its id, FOOTER, or CARD (Home's card)
    gone: dict = dataclasses.field(default_factory=dict)        # a line of today's section not on the band: why
    added: dict = dataclasses.field(default_factory=dict)       # a line of the band not in today's section: why
    numbers: dict = dataclasses.field(default_factory=dict)     # a number only one side has: why
    strip: str = ""                         # taken out of every line of both sides before they are compared
    why: str = ""                           # the difference `strip` hides, or what the row compares `by` words
    by: tuple = ()                          # words only: each phrase of today's section the band must hold
    claims: tuple = ()                      # the claims.md rows both rest on, by a phrase each, in the band's words


FOUNDER_LINE = "Talk to the founder Questions about Mandately or your setup? Write to us. hello@mandately.ai"
OPEN_CORE_WORDS = ("Business Source License 1.1", "Apache-2.0", "3 years", "open source")
STACKABLE_CLAIMS = ("7 of 1,773", "5.8 weeks", "3.2 h", "628 issues", "1.02", "23 September to 3 November 2026")
FIRST_VERSION = "a numbered Mandately is a version (copy/glossary.md: version; release is a person's word)"
PUBLISHED = "0.1.0 is published (STK-2618): the line links the source where today's said it comes with the first release"
INSTALL_LINE = ("the install line beside Read the install guide: the command the install guide gives, the source on "
                "GitHub and the package on PyPI, once 0.1.0 is published (STK-5342)")
WATCH_WEEK_ADDED = {         # Home's watch week is the command line's (claims.md: `mand start` sets a team up; STK-4815)
    "One command on your server.": "mand start is the one command; today's 3 commands were mand init, watch and report",
    "1 · Set it up mand start": "step 1 is mand start, which installs what is missing (src/mandately/cli/start.py)",
    "Installs what is missing, stops for 2 sign-ins and 3 questions": "3 questions, not mand init's 8 (MapWeb, "
                                                                     "Fixes the site needs today; cli/init.py)",
    "2 · Watch for a week mand watch": "step 2 keeps mand watch, numbered",
    "Your stack runs it every minute": "the watch runs on the stack's schedule (packs/default/schedule.yml watch)",
    "3 · Read your week mand report": "step 3 keeps mand report, numbered",
    "Your week beside your own baseline, from your git and board history.": "the report's line, then rules on",
}
PARITY = [
    Parity("Write down what your agents may decide.", "home", "Write down what your agents may decide.",
           gone={"How it works Docs Install": "today's nav is the frame's header, on every page (STK-4814)",
                 "Read the install guide": "the action keeps its words and gains a second beside it, See how it "
                                           "works, to the How it works page (the WebHome board; STK-4815)"},
           added={"Read the install guide See how it works": "the two actions, read as one line",
                  "pipx install mandately Source on GitHub Package on PyPI": INSTALL_LINE}),
    Parity("Many agents, one way of working", "home", "Many agents, one way of working"),
    Parity("3 steps, and the rest is on the record", "home", "Start with a watch week",
           gone={"3 steps, and the rest is on the record": "today's three steps and its watch week are one section of "
                                                          "three steps on Home, each with its command (LANDS, "
                                                          "STK-4815; the plan's design call 4)",
                 "1 Write your rules": "step 1, Set it up: mand start opens the pull request with your rules",
                 "Who may start work and whose go it needs": "the classes table (Start from good practice) says it, "
                                                             "and step 1 that you review the rules by pull request",
                 "people.yml · classes.yml · sensitive.yml": "the files are named in the classes table's notes and "
                                                             "the ledger's Rule column (classes.yml, sensitive.yml)",
                 "2 Agents work inside it": "Questions: Does it replace my coding agents?",
                 "Claude Code, Codex or your own keep working as they do.": "the same answer: No. Claude Code, Codex, "
                                                                            "Cursor or your own keep doing the work",
                 "Reads your board and git, writes to the ledger": "Open core: Runs on your machine (it reads your "
                                                                   "board and repos there, keeps the ledger on your "
                                                                   "disk)",
                 "3 You see what needs you": "step 3, Read your week, and the app's own screens (Your team's day, in "
                                             "one app: the Inbox ranks what waits for a person)",
                 "The report shows each decision your rules leave to you": "step 3: your week beside your own "
                                                                           "baseline; the Overview frame",
                 "go · hold · release · ship": "Open core: Your board, your words (go, hold, release and ship)"},
           added={"Start with a watch week": "the section's heading on Home", **WATCH_WEEK_ADDED}),
    Parity("Start from good practice", "home", "Start from good practice"),
    Parity("One ledger, every decision on it", "home", "One ledger, every decision on it",
           added={"Rule": "the Rule column: every row names the rule that decides it (UI31; STK-4815)",
                  "classes.yml C start": "the row's rule", "classes.yml C merge": "the row's rule",
                  "classes.yml D merge": "the row's rule", "sensitive.yml go_paths": "the row's rule"}),
    Parity("Measured against your own history", "home", "Measured against your own history",
           gone={"On day one Mandately reads your git and board history": "day 1: a number is a figure (copy/voice.md)"},
           added={"On day 1 Mandately reads your git and board history": "the same line, day 1"},
           numbers={"1": "day 1, said as a figure"}),
    Parity("This is how we run Stackable, our own company", "home", "This is how we run Stackable, our own company",
           claims=STACKABLE_CLAIMS),
    Parity("This is how we run Stackable, our own company", "stackable", "numbers",
           gone={"This is how we run Stackable, our own company": "the page's title, with a full stop",
                 "7 of 1,773 of the changes merged in 5.8 weeks were the owner's alone": "the tile gains its label "
                 "(changes the owner wrote alone) and its definition; the number and the window are the same (STK-4819)",
                 "3.2 h from release to done, median of 628 issues": "the tile gains its label and its definition "
                                                                     "(from the go-ahead to done); the same number",
                 "1.02 owner touches per merged change": "the tile gains the owner touch's definition (claims.md: "
                                                         "never quoted without it); the same number",
                 "Stackable, 23 September to 3 November 2026, from its git history and board. An owner touch":
                     "the source line keeps the window and gains the scale caveat (one company, one owner, one "
                     "repository, 5.8 weeks); the owner touch's definition moved onto its tile"},
           added={"7 of 1,773 changes the owner wrote alone": "the tile with its label",
                  "3.2 h release to done median of 628 issues": "the tile with its label",
                  "1.02 owner touches per merged change an owner touch is": "the tile with the definition",
                  "Stackable, 23 September to 3 November 2026, from its git history and board. One company":
                      "the source line with the scale caveat"},
           claims=STACKABLE_CLAIMS),
    Parity("How we work", "how-it-works", "How we work",
           strip=r"\s(?:Built|Planned)\b.*$",
           why="the pills: Built where copy/claims.md's built row lists it, Planned nowhere; today's page said Planned "
               "on every playbook and four principles (the plan's design call 5; PILLS and "
               "test_how_we_works_pills_are_true_to_the_claims_built_row, STK-4816)",
           gone={"3 Events, not dates.": "a wait asks nobody and ends when what it names happens (2026-12-26)",
                 "4 Three checks on every plan change.": "one check is left (2026-12-26)"},
           added={"3 Events, not dates.": "as above", "4 A check on every plan change.": "as above",
                  "Built: each playbook, its phases and the word that ends each one": "the key line under the "
                  "playbooks: what is built, from claims.md's built row (STK-4816)"},
           claims=("5 playbooks",)),
    Parity("How we got here", "stackable", "How we got here",
           claims=("633", "864", "13 October to 2 November 2026", "1 in 10")),
    Parity("Start with a watch week", "home", "Start with a watch week",
           gone={"3 commands on your machine. Mandately records, and changes nothing.": "one command on your server: "
                 "mand start (claims.md: mand start sets a team up; STK-4815)",
                 "mand init": "mand start (src/mandately/cli/start.py)",
                 "Asks 8 questions and opens a pull request with your rules.": "2 sign-ins and 3 questions "
                                                                               "(cli/init.py; MapWeb, Fixes the site "
                                                                               "needs today)",
                 "mand watch": "step 2, numbered, the same command",
                 "Records what your rules would decide beside what your team did, and changes nothing.":
                     "the same words in the section's line, and step 2 says how it runs (every minute, posting nothing)",
                 "mand report": "step 3, numbered, the same command",
                 "The week's numbers from the ledger, against your own baseline from your git and board history.":
                     "step 3: your week beside your own baseline, from your git and board history"},
           added=WATCH_WEEK_ADDED,
           numbers={"8": "mand init's 8 questions are mand start's 3 (claims.md; cli/init.py)",
                    "1": "the steps numbered 1 to 3", "2": "2 sign-ins (claims.md: mand start)"}),
    Parity("Open core. Runs on your machine.", "home", "Open core. Runs on your machine.",
           gone={"It reads your Multica board as your team uses it. Your rules use its words": "GitHub named beside "
                 "the board, and the words are the board's (claims.md: it reads Multica boards and GitHub; STK-4815)",
                 "The core is source available under the Business Source License 1.1, each release Apache-2.0 after 3 "
                 "years. The adapters are open source. The source is published with the first release.": PUBLISHED},
           added={"It reads your Multica board and GitHub as your team uses them.": "the same card with GitHub",
                  "The core is source available under the Business Source License 1.1, each release Apache-2.0 after 3 "
                  "years. The adapters are open source. Read the source on GitHub.": PUBLISHED},
           claims=OPEN_CORE_WORDS),
    Parity("Open core. Runs on your machine.", "open-core", "licence",
           by=OPEN_CORE_WORDS, why="the Open core card's licence words as the page's table by part (STK-4818)",
           claims=OPEN_CORE_WORDS + ("Zero-Clause BSD",)),
    Parity("Questions", "home", "Questions",
           gone={"Multica today. The adapters are open source, so from the first release you can add yours.": FIRST_VERSION,
                 "Open core. The core is source available under the Business Source License 1.1, each release "
                 "Apache-2.0 after 3 years. The adapters are open source. The source is published with the first "
                 "release.": PUBLISHED},
           added={"Multica today. The adapters are open source, so from the first version you can add yours.": FIRST_VERSION,
                  "Open core. The core is source available under the Business Source License 1.1, each release "
                  "Apache-2.0 after 3 years. The adapters are open source. Read the source on GitHub.": PUBLISHED},
           claims=OPEN_CORE_WORDS + ("hello@mandately.ai",)),
    Parity("Questions", "security", "where-to-check",
           by=("Mandately runs on your machine and sends your code nowhere. Your agents keep using your model "
               "accounts as they do today.",),
           why="Where does my code go? is the Your code row, word for word (STK-4817; "
               "test_todays_answer_about_where_code_goes_is_this_pages)",
           claims=("model accounts",)),
    Parity("Questions", "open-core", "licence", by=OPEN_CORE_WORDS,
           why="Is it open source? is the licence table by part (STK-4818)", claims=OPEN_CORE_WORDS),
    Parity(FOUNDER, "home", CARD, by=(FOUNDER_LINE,), why="the card stays beside the questions until the switch",
           claims=("hello@mandately.ai",)),
    Parity(FOUNDER, "contact", "Talk to the founder", by=("Talk to the founder", "hello@mandately.ai"),
           why="the page's title and its one action, Write to hello@mandately.ai, inside email_off (STK-4820); the "
               "line's question gains the licence: Questions about Mandately, the licence or your setup",
           claims=("hello@mandately.ai",)),
    Parity("Your rules, your machine, one record.", "home", "Your rules, your machine, one record.",
           added={"pipx install mandately Source on GitHub Package on PyPI": INSTALL_LINE}),
    Parity(FOOTER, "*", FOOTER, by=BUILD.BUSINESS + ("hello@mandately.ai", "Docs"),
           why="the business details BW 3:15d asks, the mail and the docs link on every page's footer (STK-4814)"),
    Parity(FOOTER, "legal", "imprint", by=BUILD.BUSINESS, why="the imprint names the company (STK-4821)"),
]


def _lines(html: str) -> list[str]:
    """The text between block tags, in order, blanks dropped: a page's lines as a reader meets them."""
    html = re.sub(r"<(?:svg|style|script)\b.*?</(?:svg|style|script)>", "", html, flags=re.S)
    return [t for t in (" ".join(_html_text.unescape(_text(part)).split())
                        for part in re.split(rf"<(?:{BLOCK})\b[^>]*>|</(?:{BLOCK})>", html)) if t]


def _bands_of(html: str) -> list[tuple[str, str, str]]:
    """Each band of a page (its heading, its id, its html): the page's h1 is a band, the header and the footer too."""
    body = html[html.index("<body"):].split('<footer class="foot"', 1)[0]     # the frame's footer is no band
    out = []
    for part in re.split(r'(?=<(?:div|section|header|main)\b[^>]*class="(?:band|hero-band)[^"]*")', body)[1:]:
        heading = re.search(r"<h[12]\b[^>]*>(.*?)</h[12]>", part, re.S)
        found = re.search(r' id="([^"]+)"', part.split(">", 1)[0])
        out.append((" ".join(_text(heading.group(1)).split()) if heading else "", found.group(1) if found else "", part))
    return out


def _todays(section: str) -> str:
    html = _html(TODAY)
    if section == FOOTER:
        return re.search(r"<footer\b.*?</footer>", html, re.S).group()
    if section == FOUNDER:
        return re.search(r'<div class="contact">.*?</div>(?=<)', html, re.S).group()
    return next(part for heading, _, part in _bands_of(html) if heading == section)


def _homes(row: Parity) -> list[tuple[str, str]]:
    """(page, the band's html) for a row: one page, or every page of the list for "*"."""
    pages = PAGES if row.page == "*" else [BUILD.PAGE_OF[row.page]]
    out = []
    for p in pages:
        html = _html(p)
        if row.home == FOOTER:
            out.append((p.name, re.search(r"<footer\b.*?</footer>", html, re.S).group()))
        elif row.home == CARD:
            out.append((p.name, re.search(r'<div class="contact">.*?</div>(?=<)', html, re.S).group()))
        else:
            out.append((p.name, next(part for heading, id_, part in _bands_of(html) if row.home in (heading, id_))))
    return out


def _named(line: str, names: dict) -> bool:
    return any(line == key or line.startswith(key) for key in names)


def test_parity_names_every_section_of_todays_page_at_a_page_that_is():
    """The table is whole: today's h1 and each h2 once at least, the footer and Talk to the founder with them; every
    home is a page of the list that is on, and a band of it; nothing of today's page is dropped unnamed (the plan's
    design call 4)."""
    today = _headings(_html(TODAY))
    sections = {row.section for row in PARITY}
    assert sorted(set(today) | {FOOTER, FOUNDER}) == sorted(sections)
    assert sorted(set(LANDS)) == sorted(set(today))                  # the Home item's table reads the same page
    for row in PARITY:
        assert row.page == "*" or BUILD.PAGE_OF[row.page].on, row.section
        assert _homes(row), (row.section, row.page, row.home)
        assert not (row.by and (row.gone or row.added or row.strip)), row.section     # one way of comparing per row
        assert row.strip == "" or row.why, row.section
    assert {row.page for row in PARITY if row.page != "*"} == {"home", "how-it-works", "stackable", "open-core",
                                                                "security", "contact", "legal"}


@pytest.mark.parametrize("row", PARITY, ids=[f"{r.section[:24]}>{r.page}" for r in PARITY])
def test_parity_each_section_reads_the_same_at_its_home_or_names_its_difference(row):
    """Today's section and its band, line for line: a line on one side only is one the row names with its reason; a
    number on one side only likewise; the claims rows both rest on are in the band's words and in copy/claims.md. A row
    `by` words holds only its phrases."""
    today = _todays(row.section)
    claims = private(ROOT / "copy/claims.md").read_text()
    for page, band in _homes(row):
        words = " ".join(_lines(band))
        for phrase in row.claims:
            assert phrase in words and phrase in claims, (row.section, page, phrase)
        if row.by:
            for phrase in row.by:
                assert phrase in words, (row.section, page, phrase)
            continue
        old, new = ([re.sub(row.strip, "", line) if row.strip else line for line in _lines(part)]
                    for part in (today, band))
        gone = [line for line in old if line not in new]
        added = [line for line in new if line not in old]
        for line in gone:
            assert _named(line, row.gone), (row.section, page, "gone", line)
        for line in added:
            assert _named(line, row.added), (row.section, page, "added", line)
        for key in list(row.gone) + list(row.added):      # a named difference that is no longer there is stale
            assert any(line == key or line.startswith(key) for line in gone + added), (row.section, "stale", key)
        old_numbers, new_numbers = (set(NUMBER.findall(" ".join(lines))) for lines in (old, new))
        for number in old_numbers ^ new_numbers:
            assert number in row.numbers, (row.section, page, "number", number)
        assert set(row.numbers) <= old_numbers ^ new_numbers, (row.section, "stale numbers")


def test_parity_todays_questions_and_cards_keep_their_order_on_home():
    """The six questions in their order and the three cards of Many agents, the eight measures, the five classes and
    the four Open core cards as today's page lists them, counted: a card dropped or reordered fails here."""
    def items(html: str, pattern: str) -> list[str]:
        return [" ".join(_text(m).split()) for m in re.findall(pattern, html, re.S)]
    assert len(_faq(_html(TODAY))) == 6 and _faq(_main(HOME)) == [
        (q, _as_home_says(a)) for q, a in _faq(_html(TODAY))]
    for section, pattern, count in (("Many agents, one way of working", r"<b>(.*?)</b>", 3),
                                    ("Measured against your own history", r"<b>(.*?)</b>", 8),
                                    ("Start from good practice", r"<tr><td><b>(.*?)</b></td>", 5),
                                    ("Open core. Runs on your machine.", r"<b>(.*?)</b>", 4)):
        old = items(_todays(section), pattern)
        new = items(next(part for h, _, part in _bands_of(_html(HOME)) if h == section), pattern)
        assert len(old) == count and old == new, (section, old, new)


# --- in a browser (fixtures in conftest.py) ----------------------------------------------------------------------
@pytest.mark.parametrize("width", [1280, 400])
@pytest.mark.parametrize("scheme", ["light", "dark"])
@by_name
def test_the_page(browser, serve, p, scheme, width):
    """Every page of the list at its clean address, in each scheme at each width (SITE_SHOTS keeps each frame)."""
    base = serve(SITE)
    page, ctx, asked, bad, errors = visit(browser, base + p.address, scheme, width)
    assert [u for u in asked if not u.startswith(base)] == []            # only its own files: nothing tracks
    assert bad == [] and errors == []
    assert page.evaluate("document.documentElement.scrollWidth") <= width   # no horizontal scroll
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == _rgb(TOKENS["surface"][scheme])
    assert page.evaluate("getComputedStyle(document.querySelector('.hero-band')).backgroundColor") \
        == _rgb(TOKENS["surface-hero"][scheme])
    assert {"Source Serif 4", "Hanken Grotesk"} <= loaded_fonts(page)
    assert page.locator("h1").count() == 1
    assert page.title().startswith("Mandately")
    for prop in ("og:title", "og:description", "og:image"):
        assert page.locator(f'meta[property="{prop}"]').get_attribute("content")
    assert page.locator('meta[name="robots"]').count() == (0 if p.on and p.name != BUILD.NOT_FOUND else 1)
    assert page.locator(".top .act").is_visible() == (width > 760)
    assert page.locator(".top summary").is_visible() == (width <= 760)
    assert page.locator("footer.foot .legal").is_visible()
    if os.environ.get("SITE_SHOTS"):
        out = Path(os.environ["SITE_SHOTS"])
        out.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out / f"site-{p.name}-{scheme}-{width}.png"), full_page=True)
    ctx.close()


@pytest.mark.parametrize("width", [1280, 400])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_changelog_as_it_reads_once_released(browser, serve, tmp_path, monkeypatch, scheme, width):
    """The page the build writes when RELEASED is true, served beside the rest of site/, in both schemes at both
    widths: no horizontal scroll, colours from the tokens, every version shown. SITE_SHOTS keeps it as
    site-changelog-released-<scheme>-<width>.png, the frames the owner reads before it is published."""
    on, html = _released(monkeypatch)
    site = tmp_path / "site"
    shutil.copytree(SITE, site)
    (site / on.file).write_text(html)
    base = serve(site)
    page, ctx, asked, bad, errors = visit(browser, base + on.address, scheme, width)
    assert [u for u in asked if not u.startswith(base)] == [] and bad == [] and errors == []
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == _rgb(TOKENS["surface"][scheme])
    assert page.evaluate("getComputedStyle(document.querySelector('.version')).backgroundColor") \
        == _rgb(TOKENS["surface-raised"][scheme])
    assert [h.inner_text() for h in page.locator(".version h2").all()] == [v for v, *_ in reversed(_table())]
    assert page.locator("main .btn.primary").is_visible()
    split = page.evaluate("""() => [...document.querySelectorAll('.notes code')].filter(c => {
        const lines = el => { const r = document.createRange(); r.selectNodeContents(el);
                              return new Set([...r.getClientRects()].map(x => Math.round(x.top))).size; };
        return c.matches('.nw') ? lines(c) > 1 : [...c.querySelectorAll('.nw')].some(w => lines(w) > 1)
            || c.textContent.split(' ').some(w => w.includes('-') && ![...c.querySelectorAll('.nw')].some(n => n.textContent === w));
    }).map(c => c.textContent)""")
    assert split == []      # a command or key is never split inside a word, `mand upgrade --apply` above all
    if os.environ.get("SITE_SHOTS"):
        out = Path(os.environ["SITE_SHOTS"])
        out.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out / f"site-changelog-released-{scheme}-{width}.png"), full_page=True)
    ctx.close()


def test_the_menu_opens_on_a_phone_without_a_script(browser, serve):
    """At 400 px the header's links and the one action fold into Menu, a <details> the page opens with no script."""
    p = BUILD.PAGE_OF[BUILD.NOT_FOUND]
    page, ctx, *_ = visit(browser, serve(SITE) + p.address, "light", 400, js=False)
    links = page.locator(".menu-list a")
    assert not links.first.is_visible()
    page.click(".top summary")
    assert links.first.is_visible()
    assert [a.inner_text() for a in links.all()][-1] == "Read the install guide"
    assert page.evaluate("document.documentElement.scrollWidth") <= 400
    ctx.close()


@pytest.mark.parametrize("width", [1280, 400])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_how_it_works_shows_the_apps_frames_in_the_readers_scheme(browser, serve, scheme, width):
    page, ctx, *_ = visit(browser, serve(SITE) + HOW.address, scheme, width)
    shots = page.locator(".shot img")
    assert shots.count() == len([s for s in STEPS if s[3]])
    for img in shots.all():
        img.scroll_into_view_if_needed()
        img.evaluate("i => i.decode()")
        assert img.evaluate("i => i.naturalWidth") == 1280
        assert img.evaluate("i => i.currentSrc").endswith(f"-{scheme}.png")
        assert img.bounding_box()["width"] <= width
    assert page.locator(".shot.term pre").is_visible()
    assert page.locator('.top a.l[aria-current="page"]').inner_text() == "How it works" or width <= 760
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    ctx.close()


@pytest.mark.parametrize("width", [1280, 400])
def test_how_we_work_picks_a_scenario_by_click_and_by_keyboard(browser, serve, width):
    """Only the chosen scenario's playbook shows; the arrow keys move the choice and its label shows focus."""
    page, ctx, *_ = visit(browser, serve(SITE) + HOW.address, "light", width)

    def shown():
        return [e.get_attribute("id") for e in page.locator(".play").all() if e.is_visible()]
    assert shown() == ["play-change"]
    for k, play in SCENARIOS.items():
        page.click(f'label[for="sc-{k}"]')
        assert shown() == [f"play-{play.lower()}"], k
        assert page.locator(f"#play-{play.lower()} .phead b").inner_text() == play
    page.click('label[for="sc-fix"]')
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.id") == "sc-small" and shown() == ["play-change"]
    page.keyboard.press("ArrowRight")
    assert shown() == ["play-epic"]
    assert page.evaluate("getComputedStyle(document.querySelector('label[for=sc-outcome]')).outlineStyle") == "solid"
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    ctx.close()


@pytest.mark.parametrize("width", [1280, 400])
def test_open_core_shows_each_part_whole_at_both_widths(browser, serve, width):
    """The licence table scrolls sideways at no width: on a phone each part's row stacks, its header hidden."""
    page, ctx, *_ = visit(browser, serve(SITE) + OPEN_CORE.address, "light", width)
    table = page.locator(".parts")
    assert table.evaluate("e => e.scrollWidth <= e.clientWidth")
    assert page.locator(".parts thead").is_visible() == (width > 760)
    assert page.locator(".parts tbody tr").count() == len(PARTS)
    if width > 760:
        assert page.locator(".top a.l[aria-current=page]").inner_text() == "Open core"    # on the menu
    ctx.close()


@pytest.mark.parametrize("width", [1280, 400])
def test_the_contact_pages_one_action_and_details_show_at_both_widths(browser, serve, width):
    """The mail button and every detail are visible, each detail beside its label at desktop width and under it on a
    phone, with no horizontal scroll."""
    page, ctx, *_ = visit(browser, serve(SITE) + "/contact", "light", width)
    action = page.locator("main a.btn.primary")
    assert action.is_visible() and action.get_attribute("href") == "mailto:hello@mandately.ai"
    for detail in BUILD.BUSINESS:
        assert page.locator("main dd", has_text=detail).is_visible(), detail
    dt, dd = (page.locator(f"main dl div:first-child {t}").bounding_box() for t in ("dt", "dd"))
    assert (dd["x"] > dt["x"]) == (width > 760) and (dd["y"] > dt["y"]) == (width <= 760)
    assert page.locator("footer.foot a[aria-current=page]").inner_text() == "Contact"
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    ctx.close()


@pytest.mark.parametrize("width", [1280, 400])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_legal_shows_each_text_whole_at_both_widths(browser, serve, scheme, width):
    """The five entries, the two pills, the licence by part and the imprint show whole, in light and dark: on a phone
    each part's row and each detail stack under their labels, and nothing scrolls sideways."""
    page, ctx, *_ = visit(browser, serve(SITE) + LEGAL.address, scheme, width)
    assert page.locator(".lg-entries li").count() == len(ENTRIES)
    assert page.locator(".lg-entries .pill").count() == 2
    for pill in page.locator(".lg-entries .pill").all():
        assert pill.is_visible()
    assert page.locator(".lg-parts").evaluate("e => e.scrollWidth <= e.clientWidth")
    assert page.locator(".lg-parts thead").is_visible() == (width > 760)
    last = page.locator(".lg-parts tbody tr:last-child")      # the owner's look on STK-5042: no line along the corner
    for cell in ("th", "td"):
        assert last.locator(cell).evaluate("e => getComputedStyle(e).borderBottomWidth") == "0px", cell
    assert last.evaluate("e => getComputedStyle(e).borderBottomWidth") == "0px"
    if width > 760:                                             # the header keeps its line (STK-4821 review round 2)
        for th in page.locator(".lg-parts thead th").all():
            assert th.evaluate("e => getComputedStyle(e).borderBottomWidth") == "1px", th.inner_text()
    dt, dd = (page.locator(f".lg-imprint div:first-child {t}").bounding_box() for t in ("dt", "dd"))
    assert (dd["x"] > dt["x"]) == (width > 760) and (dd["y"] > dt["y"]) == (width <= 760)
    assert page.locator("footer.foot a[aria-current=page]").inner_text() == "Legal"
    page.click('.lg-entries a[href="#imprint"]')
    assert page.locator("#imprint-h").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    ctx.close()


@pytest.mark.parametrize("width", [1280, 400])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_home_shows_the_apps_frames_in_the_readers_scheme(browser, serve, scheme, width):
    page, ctx, *_ = visit(browser, serve(SITE) + HOME.address, scheme, width)
    shots = page.locator(".shot img")
    assert shots.count() == 2
    for img in shots.all():
        img.scroll_into_view_if_needed()
        img.evaluate("i => i.decode()")
        assert img.evaluate("i => i.naturalWidth") == 1280
        assert img.evaluate("i => i.currentSrc").endswith(f"-{scheme}.png")
        assert img.bounding_box()["width"] <= width
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    ctx.close()


def test_the_not_found_page(browser, serve):
    page, ctx, *_ = visit(browser, serve(SITE) + "/404.html", "light", 400)
    assert page.locator("h1").inner_text() == "This page does not exist."
    assert page.locator(".top .brand").get_attribute("href") == "/"
    assert page.evaluate("document.documentElement.scrollWidth") <= 400
    ctx.close()


PARITY_PAGES = sorted({row.page for row in PARITY if row.page != "*"})


@pytest.mark.parametrize("name", PARITY_PAGES)
def test_parity_frames_todays_page_beside_each_new_page(browser, serve, today_site, tmp_path, name):
    """Today's page (from git at TODAY_BASE) beside each page a section of it lands on, both as built, at 1280 px light:
    each renders with its one title and every band of the table on it; with SITE_SHOTS set, one frame
    `site-parity-<page>-1280-light.png`, today's on the left and the new page on the right, for the owner's look
    (STK-4828; the docs' STK-4810 did the same)."""
    p, shots, frames = BUILD.PAGE_OF[name], os.environ.get("SITE_SHOTS"), []
    for base, path, new in ((serve(today_site), TODAY.address, False), (serve(SITE), p.address, True)):
        page, ctx, _, bad, errors = visit(browser, base + path, "light", 1280)
        assert bad == [] and errors == [] and page.locator("h1").count() == 1, (path, bad, errors)
        if new:
            for row in PARITY:
                if row.page == name and row.home not in (FOOTER, CARD):
                    assert page.locator(f'[id="{row.home}"]').count() \
                        + page.get_by_role("heading", name=row.home, exact=True).count() >= 1, (row.section, row.home)
        if shots:
            frames.append(page.screenshot(full_page=True))
        ctx.close()
    if shots:
        for side, png in zip(("today", "new"), frames):
            (tmp_path / f"{side}.png").write_bytes(png)
        (tmp_path / "parity.html").write_text(
            "<!doctype html><meta charset=utf-8><body style='margin:0;background:#fff;font:16px sans-serif'>"
            "<div style='display:flex;gap:24px;align-items:flex-start;padding:12px'>"
            f"<figure style='margin:0'><figcaption>today: {TODAY.address} (site/{TODAY.file} at {TODAY_BASE[:12]})"
            "</figcaption><img src='today.png' width='1280'></figure>"
            f"<figure style='margin:0'><figcaption>now: {p.address} ({p.title})</figcaption>"
            "<img src='new.png' width='1280'></figure></div>")
        page, ctx, *_ = visit(browser, serve(tmp_path) + "/parity", "light", 2620)
        out = Path(shots)
        out.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out / f"site-parity-{name}-1280-light.png"), full_page=True)
        ctx.close()
