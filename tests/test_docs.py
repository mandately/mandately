"""The docs (docs/, served at mandately.dev): every page is generated from its Markdown, every link resolves, and each
page renders in light and in dark, at desktop width and at 400px without a horizontal scroll, loading only its own
files. Browser checks need Playwright (see test_site.py) and skip without it."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import loaded_fonts, private, visit
from test_shift import rules  # noqa: F401  the shift's rules fixture: the default pack with a team's people

from mandately.cli import common
from mandately.core import metrics
from mandately.core import lines as core_lines

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PAGES = sorted(p.relative_to(DOCS).with_suffix("").as_posix() for p in DOCS.rglob("*.md"))
CITES = {"reference/research"}     # the pages that link a source elsewhere, over https: the research it rests on
OUTSIDE = re.compile(r"https://(mandately\.ai|mandately\.dev)(/|$)|https://github\.com/mandately/mandately(/|$)"
                     r"|mailto:hello@mandately\.ai$")


# The map of the docs (STK-3670, design call 1; the canvas's map.py DOCS): UI23's nine sections and Reference, each
# with its landing's address and its pages, in the menu's order. A page is (title, address, kind, what it comes from
# today, the item that writes it, the pages of today that stand in for it in the menu until it is built). Kind is
# move (the page as it is), split (a section of a long page), merge (two pages as one), new or gated (drawn, published
# after its condition). A page is built once its address is a page under docs/; an address ending in `/` is a folder
# whose pages are all its own (a role's, a rules file's). scripts/build_web.py builds the menu and the home's sections
# from this list, so they cannot differ from it; the item that builds a page moves its stand-ins out with it.
DOCS_MAP = [
    ("Getting started", "/getting-started/", [
        ("What Mandately is", "/getting-started/what-mandately-is", "new", "index.md 'Start here'", "STK-4800", ()),
        ("Start from nothing", "/getting-started/start-from-nothing", "split", "install.md 'Start from nothing'",
         "STK-4800", ()),
        ("On a Multica you run", "/getting-started/on-a-multica-you-run", "split",
         "install.md 'Before you start' to 'Pick a pack'", "STK-4800", ()),
        ("Your first week", "/getting-started/your-first-week", "new", "install.md 'What a report shows', 'Try it first'",
         "STK-4800", ()),
        ("Turn your rules on", "/getting-started/turn-your-rules-on", "split",
         "install.md 'Keep the watch running', rules/connections.md `writes`", "STK-4800", ()),
        ("Your team's machines", "/getting-started/your-teams-machines", "move",
         "install.md 'Your team's machines', 'Guides for your agents'", "STK-4800", ()),
        ("Remove it", "/getting-started/remove-it", "move", "install.md 'Remove it'", "STK-4800", ()),
    ]),
    ("Intake", "/intake/", [
        ("How work comes in", "/intake/how-work-comes-in", "new", "UI24: the board or a host session", "STK-4801", ()),
        ("Write a request", "/intake/write-a-request", "new", "agents.md 'The Planner's draft'", "STK-4801", ()),
        ("Impact classes", "/intake/impact-classes", "merge", "concepts/impact-class.md, rules/classes.md", "STK-4801",
         ()),
        ("Consent", "/intake/consent", "move", "concepts/consent.md, agents.md 'Consent'", "STK-4801", ()),
        ("Asks", "/intake/asks", "move", "concepts/ask.md, agents.md 'How an ask closes'", "STK-4801", ()),
        ("Answer what waits for you", "/intake/answer-what-waits-for-you", "new", "admin.md, the Inbox's part",
         "STK-4801", ()),
        ("Likely duplicates", "/intake/likely-duplicates", "new", "core/twins.py", "STK-4801", ()),
    ]),
    ("Planning", "/planning/", [
        ("Projects and outcome lists", "/planning/projects-and-outcome-lists", "split",
         "rules/playbooks.md `projects`, admin.md 'Projects'", "STK-4802", ()),
        ("Stages and milestones", "/planning/stages-and-milestones", "new", "UI7, UI25", "STK-4802", ()),
        ("Playbooks", "/planning/playbooks", "move", "playbooks.md", "STK-4802", ()),
        ("Kinds of work", "/planning/kinds-of-work", "split", "playbooks.md 'Kinds of work'", "STK-4802", ()),
        ("Plans and items", "/planning/plans-and-items", "split", "agents.md 'How a plan becomes work'", "STK-4802", ()),
        ("Three checks", "/planning/three-checks", "move", "checks.md", "STK-4802", ()),
        ("Appetite and zoom", "/planning/appetite-and-zoom", "new", "rules/playbooks.md `appetite`, core/zoom.py",
         "STK-4802", ()),
    ]),
    ("Work and ships", "/work-and-ships/", [
        ("Who starts first", "/work-and-ships/who-starts-first", "split", "rules/index.md 'Selection rows'", "STK-4803",
         ()),
        ("Builders and the runner", "/work-and-ships/builders-and-the-runner", "merge",
         "concepts/runner.md, roles/builder.md, agents.md 'The runner takes jobs'", "STK-4803", ()),
        ("Steps for a person", "/work-and-ships/steps-for-a-person", "move", "concepts/person-runner.md", "STK-4803",
         ()),
        ("Landing", "/work-and-ships/landing", "move", "roles/integrator.md, agents.md", "STK-4803", ()),
        ("Ships and the daily departure", "/work-and-ships/ships-and-the-daily-departure", "move",
         "roles/shipper.md, rules/index.md 'The ship path'", "STK-4803", ()),
        ("Roll back or forward", "/work-and-ships/roll-back-or-forward", "new", "roles/shipper.md, core/commands.py",
         "STK-4803", ()),
        ("Incidents", "/work-and-ships/incidents", "merge", "roles/ops.md, rules/lifecycle.md `incident`", "STK-4803", ()),
        ("The shift", "/work-and-ships/the-shift", "move", "shift.md, rules/index.md 'The shift'", "STK-4803", ()),
        ("Test boxes", "/work-and-ships/test-boxes", "move", "roles/minter.md, rules/connections.md 'Test boxes'",
         "STK-4803", ()),
    ]),
    ("Reviews", "/reviews/", [
        ("How a change merges", "/reviews/how-a-change-merges", "new", "roles/merge-check.md, rules/classes.md",
         "STK-4804", ()),
        ("The Reviewer", "/reviews/the-reviewer", "move", "roles/reviewer.md", "STK-4804", ()),
        ("The owner's paths", "/reviews/the-owners-paths", "move", "rules/paths.md", "STK-4804", ()),
        ("The Steward", "/reviews/the-steward", "split", "roles/merge-check.md, ledger.md 'The Steward's canary'",
         "STK-4804", ()),
        ("Review rounds", "/reviews/review-rounds", "new", "rules/classes.md `review_rounds`, core/policy.py ROUNDS",
         "STK-4804", ()),
        ("Rules forming", "/reviews/rules-forming", "split", "rules/classes.md 'Proposed changes', ledger.md",
         "STK-4804", ()),
    ]),
    ("Agents and automation", "/agents-and-automation/", [
        ("Agents as files", "/agents-and-automation/agents-as-files", "split",
         "agents.md 'Three layers', 'Your agents' definitions'", "STK-4805", ()),
        ("Roles", "/agents-and-automation/roles/", "move", "roles/*.md", "STK-4805", ()),
        ("Skills", "/agents-and-automation/skills", "split",
         "agents.md 'Your team's skills', 'Skills and docs come in through one door'", "STK-4805", ()),
        ("Mandately's tools", "/agents-and-automation/mandatelys-tools", "split",
         "agents.md 'The 12 tools', 'Add Mandately's tools to Multica'", "STK-4805", ()),
        ("Loops", "/agents-and-automation/loops", "new", "UI22, admin.md 'Loops', lifecycle.yml, schedule.yml",
         "STK-4805", ()),
        ("The schedule", "/agents-and-automation/the-schedule", "split",
         "rules/index.md 'The schedule', 'Numbers from your ledger'", "STK-4805", ()),
        ("Zones and keys", "/agents-and-automation/zones-and-keys", "merge", "rules/zones.md, rules/keys.md",
         "STK-4805", ()),
        ("Seats", "/agents-and-automation/seats", "split", "ledger.md 'Seats'", "STK-4805", ()),
        ("The wake hook and the brief", "/agents-and-automation/the-wake-hook-and-the-brief", "new",
         "agents.md 'When a person speaks on an issue', 'Sessions people start by hand'", "STK-4805", ()),
    ]),
    ("Insights", "/insights/", [
        ("The three numbers", "/insights/the-three-numbers", "new", "admin.md 'Overview', mand headline", "STK-4806",
         ()),
        ("Read your weekly report", "/insights/read-your-weekly-report", "new", "reports.md, mand report", "STK-4806",
         ()),
        ("How reports are derived", "/insights/how-reports-are-derived", "move", "reports.md", "STK-4806", ()),
        ("The baseline", "/insights/the-baseline", "new", "baseline.py", "STK-4806", ()),
        ("What needs you", "/insights/what-needs-you", "new", "core/health.py KINDS", "STK-4806", ()),
        ("Grafana pages and slicing", "/insights/grafana-pages-and-slicing", "new", "UI26, reports.md", "STK-4806", ()),
        ("Spend and budgets", "/insights/spend-and-budgets", "merge", "rules/prices.md, ledger.md", "STK-4806", ()),
        ("People's time", "/insights/peoples-time", "split", "ledger.md 'People's time'", "STK-4806", ()),
    ]),
    ("Integrations", "/integrations/", [
        ("Integrations", "/integrations/integrations", "split", "admin.md 'Integrations', rules/connections.md",
         "STK-4807", ()),
        ("Multica", "/integrations/multica", "split", "rules/connections.md 'The board'", "STK-4807", ()),
        ("GitHub", "/integrations/github", "split", "rules/connections.md 'Git', install.md", "STK-4807", ()),
        ("Alerts", "/integrations/alerts", "split", "rules/connections.md 'Alerts'", "STK-4807", ()),
        ("Spend sources", "/integrations/spend-sources", "split", "rules/connections.md 'Spend', 'Tokens'",
         "STK-4807", ()),
        ("Team chat", "/integrations/team-chat", "split", "rules/connections.md 'Notices'", "STK-4807", ()),
        ("Cloud for test boxes", "/integrations/cloud-for-test-boxes", "split", "rules/connections.md 'Test boxes'",
         "STK-4807", ()),
        ("Write a connection", "/integrations/write-a-connection", "move", "write-a-connection.md", "STK-4807", ()),
        ("Other tools' formats", "/integrations/other-tools-formats", "move", "interoperate.md", "STK-4807", ()),
    ]),
    ("Workspace management", "/workspace-management/", [
        ("How rules work", "/workspace-management/how-rules-work", "move", "rules/index.md", "STK-4808", ()),
        ("Settings and where a value comes from", "/workspace-management/settings-and-where-a-value-comes-from", "new",
         "O3, UI30: cli/page.py", "STK-4808", ()),
        ("People and rights", "/workspace-management/people-and-rights", "move", "rules/people.md", "STK-4808", ()),
        ("The app", "/workspace-management/the-app", "move", "admin.md", "STK-4808", ()),
        ("Keep, export and verify", "/workspace-management/keep-export-and-verify", "split",
         "ledger.md 'Export', 'Verify', 'Replay', 'What it covers'", "STK-4808", ()),
        ("Retention", "/workspace-management/retention", "split", "ledger.md 'Retention'", "STK-4808", ()),
        ("Key rotation and leaks", "/workspace-management/key-rotation-and-leaks", "merge",
         "rules/keys.md 'When a key is due', 'The leak check', 'When a key is missing'", "STK-4808", ()),
        ("Training records", "/workspace-management/training-records", "split", "ledger.md 'Training records'",
         "STK-4808", ()),
        ("Standards", "/workspace-management/standards", "gated", "legal/standards.md, after the legal read",
         "STK-2624", ()),
        ("Backups and restore", "/workspace-management/backups-and-restore", "new",
         "deploy/backup.sh, deploy/restore.sh, upgrade.md 'A ledger in Postgres'", "STK-4808", ()),
        ("Security", "/workspace-management/security", "new", "SECURITY.md, install.md 'Where things live'",
         "STK-4808", ()),
        ("Upgrades", "/workspace-management/upgrades", "move", "upgrade.md", "STK-4808", ()),
    ]),
    ("Reference", "/reference/", [
        ("mand commands", "/reference/mand-commands", "new", "cli/__init__.py VERBS, the home's commands table",
         "STK-4809", ()),
        ("Rules files", "/reference/rules/", "move", "rules/*.md, renamed by file", "STK-4809", ()),
        ("Words and levers", "/reference/words-and-levers", "new", "core/commands.py, core/control.py", "STK-4809", ()),
        ("Health findings", "/reference/health-findings", "new", "core/health.py KINDS", "STK-4809", ()),
        ("Ledger kinds", "/reference/ledger-kinds", "split", "ledger.md 'Rows of one kind'", "STK-4809", ()),
        ("Report measures", "/reference/report-measures", "move", "insights/how-reports-are-derived.md 'The numbers'",
         "STK-4809", ()),
        ("Glossary", "/reference/glossary", "new", "copy/glossary.md, concepts/*.md", "STK-4809", ()),
        ("Research", "/reference/research", "move", "research.md", "STK-4809", ()),
        ("Changelog", "/reference/changelog", "new", "upgrade.md 'What changes in each version'", "STK-4809", ()),
    ]),
]
KINDS = ("move", "split", "merge", "new", "gated")


# The figures a page may show (UI38, STK-3670 design call 2, STK-4798): each the app's own frame of a view in a scenario
# of the headless check, on the recorded week, at a width, light and dark. A row is (name, view, scenario, width, steps):
# `steps` drive the screen before its frame, each ("click", selector), ("fill", selector, value), ("wait", selector) or
# ("show", selector), which scrolls that part into the window. tests/test_admin.py `-k figures` frames them into
# docs/screens/<name>-<scheme>.png and names the app build in docs/screens/manifest.json; a page shows one with
# `<!-- figure: <name> | <caption> -->` on its own line (scripts/build_web.py). Nothing here is drawn by hand: a new
# figure is a row, then `REFRESH` below, which ends with `scripts/build_web.py` for the frames the site shows. At 400 px
# only for a figure the DocsPhone board names (none yet).
FIGURES = [
    # the canvas's Docs boards: Start from nothing ends on day 1, the how-to's Inbox, the rules page's one setting and
    # its one line, and The three numbers on Overview; Loops is also the Agents and automation landing's
    ("day-one", "area:overview", "First run", 1280, ()),
    ("inbox", "area:inbox", "Watch week", 1280, ()),
    ("loops", "area:loops", "Watch week", 1280, ()),
    ("setting", "flow:request", "Watch week", 1280, (
        ("click", "[aria-label=\"The playbook's phases\"] .pstep:has-text('build')"),
        ("fill", "[data-setting='playbooks.yml playbooks.change.phases.3.appetite'] input", "10"),
        ("wait", "[data-setting='playbooks.yml playbooks.change.phases.3.appetite'] [data-setting-change] .diff"),
        ("show", "[data-setting='playbooks.yml playbooks.change.phases.3.appetite']"))),
    ("overview", "area:overview", "Watch week", 1280, ()),
    # one for each section's landing, in the map's order (Agents and automation's is Loops)
    ("setup-check", "area:setup-check", "First run", 1280, ()),
    ("starting", "area:starting", "Watch week", 1280, ()),
    ("projects", "area:projects", "Watch week", 1280, ()),
    ("pull-requests", "area:pull-requests", "Watch week", 1280, ()),
    ("issue", "issue:page", "Watch week", 1280, ()),
    # Reviews: its landing's Flows > Pull requests, what the merge check holds (Review rounds) and Company's owner's paths
    ("flows-pull-requests", "area:flows-pull-requests", "Watch week", 1280, ()),
    ("merge-check-holds", "area:flows-pull-requests", "Watch week", 1280, (
        ("click", "[role='tab']:has-text('Merge check')"), ("wait", "[data-holds]"), ("show", "[data-holds]"))),
    ("owners-paths", "area:company", "Watch week", 1280, (
        ("click", ".side [data-view='area:company:paths']"), ("wait", "[data-company-sec='paths']"),
        ("show", "[data-company-sec='paths'] h2"))),
    ("reports", "area:reports", "Watch week", 1280, ()),
    ("integrations", "area:integrations", "Watch week", 1280, ()),
    ("company", "area:company", "Watch week", 1280, ()),
    ("files", "area:files", "Watch week", 1280, ()),
    # Agents and automation's how-tos (STK-4805): Agents as files, Roles, Skills, and Zones and keys on Runner
    ("agents", "area:agents", "Watch week", 1280, ()),
    ("roles", "area:roles", "Watch week", 1280, ()),
    ("skills", "area:skills", "Watch week", 1280, ()),
    # Insights' pages (STK-4806): the three numbers on Overview and on Reports, what is off on a busy week, the
    # baseline's card, the Grafana pages beside the app, and Spend
    ("overview-numbers", "area:overview", "Watch week", 1280, (("show", "[aria-label='The three numbers']"),)),
    ("overview-busy", "area:overview", "Busy", 1280, ()),
    ("reports-numbers", "area:reports", "Watch week", 1280, (("show", "[data-own-default]"),)),
    ("reports-baseline", "area:reports", "Watch week", 1280, (("show", "[data-baseline]"),)),
    ("reports-grafana", "area:reports", "Watch week", 1280, (("click", "[data-tab='reports']"),
                                                               ("show", "[data-dashboards]"))),
    ("spend", "area:spend", "Busy", 1280, ()),
    # Work and ships (STK-4803): Ships for its landing and Ships and the daily departure (no scenario holds a train
    # yet, so it shows none), Incidents in the busy week that has 2 and the shift one raised, and Agents > Runner
    ("ships", "area:ships", "Watch week", 1280, ()),
    ("incidents", "area:incidents", "Busy", 1280, ()),
    ("runner", "area:runner", "Watch week", 1280, ()),
    # Workspace management (STK-4808): Record for its landing and each tab a page of it explains, opened by its tab, and
    # Settings > Upgrade; Company and Files are the canvas's rules page's, above
    ("record", "area:record", "Watch week", 1280, ()),
    ("record-export", "area:record:export", "Watch week", 1280, ()),
    ("record-retention", "area:record", "Watch week", 1280, (
        ("click", "[data-tab='retention']"), ("wait", "[data-record-tab='retention']"))),
    ("record-keys", "area:record", "Watch week", 1280, (
        ("click", "[data-tab='keys']"), ("wait", "[data-keys]"))),
    ("record-training", "area:record", "Watch week", 1280, (
        ("click", "[data-tab='training']"), ("wait", "[data-training]"))),
    ("upgrade", "area:upgrade", "Watch week", 1280, ()),
]
SCREENS = DOCS / "screens"
APP_MANIFEST = ROOT / "src/mandately/admin/app/manifest.json"    # the app build a figure is framed from
# the site's pages show some of these frames from site/screens/, which the build copies from docs/screens/ (STK-4815):
# the refresh ends with the build, so both folders hold the same frame
REFRESH = "MAND_FIGURES=1 python3 -m pytest tests/test_admin.py -m pages -k figures && python3 scripts/build_web.py"


def _page_of(address: str) -> Path:
    """The Markdown page an address is built from: /install is install.md, /rules/ is rules/index.md, / index.md."""
    path = address.strip("/")
    return DOCS / f"{path + '/index' if address.endswith('/') else path}.md".lstrip("/")


def _build():
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_web", ROOT / "scripts/build_web.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_markdown_page_has_its_html_page():
    assert PAGES and all((DOCS / f"{p}.html").is_file() for p in PAGES)
    assert "reference/mand-commands" in PAGES and "index" in PAGES


def test_the_reader_keeps_lists_tables_code_and_links():
    title, body = _build().markdown("# T\n\nA `x` and **b**, [c](install.md).\n\n1. one\n   more\n2. two\n\n"
                                    "| a | b |\n|---|---|\n| 1 | 2 |\n\n```bash\nmand <x>\n```\n")
    assert title == "T"
    assert '<p>A <code>x</code> and <strong>b</strong>, <a href="/install">c</a>.</p>' in body
    assert "<ol><li>one more</li><li>two</li></ol>" in body
    assert "<td>1</td><td>2</td>" in body and '<code class="language-bash">mand &lt;x&gt;</code>' in body


def test_the_reader_keeps_a_code_block_or_a_list_inside_a_list_item():
    """An indented fence or list belongs to the item above it, and the list goes on after it: /agents showed its
    commands as broken paragraphs before (STK-2623)."""
    _, body = _build().markdown("1. Queue a job:\n\n   ```bash\n   mand x\n   ```\n\n2. Then:\n   - a\n   - b\n\nAfter.\n")
    assert body.count("<ol>") == 1 and body.count("<li>") == 4
    assert '<li><p>Queue a job:</p>\n<figure class="code shell">' in body and "mand x</code>" in body
    assert "<li><p>Then:</p>\n<ul><li>a</li><li>b</li></ul></li></ol>" in body and body.endswith("<p>After.</p>")


def test_no_two_headings_on_a_page_share_an_address():
    for name in PAGES:
        ids = re.findall(r'\bid="([^"]+)"', (DOCS / f"{name}.html").read_text())
        assert len(ids) == len(set(ids)), (name, sorted({i for i in ids if ids.count(i) > 1}))


def test_the_address_is_kept_out_of_cloudflares_email_obfuscation():
    """Cloudflare swaps an email address for a script that the content security policy blocks (it showed "[email
    protected]" live, 2026-11-03): every address, ours or an example's, sits inside <!--email_off--> ... <!--/email_off-->, which it skips."""
    for f in [DOCS / f"{p}.html" for p in PAGES]:
        rest = re.sub(r"<!--email_off-->.*?<!--/email_off-->", "", f.read_text(), flags=re.S)
        assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}", rest), f.name


def test_every_page_names_the_business_as_dutch_law_requires():
    """BW 3:15d: a commercial site shows who runs it, the street address, the KvK and VAT numbers and an email address
    (the same details as the operating team's terms, section 14)."""
    for f in [DOCS / f"{p}.html" for p in PAGES]:
        text = f.read_text()
        for detail in ("Q. Khan Consulting, trading as Mandately", "Box G4192, Keurenplein 41, 1069 CD Amsterdam",
                       "KvK 97664766", "VAT NL003528046B27", "hello@mandately.ai"):
            assert detail in text, (f.name, detail)


def test_every_link_resolves():
    for name in PAGES:
        html = (DOCS / f"{name}.html").read_text()
        ids = set(re.findall(r'\bid="([^"]+)"', html))
        for href in re.findall(r'\b(?:href|src)="([^"]+)"', html):
            if href.startswith("#"):
                assert href[1:] in ids, (name, href)
            elif href.startswith("/"):
                path, _, anchor = href.partition("#")
                path = path.split("?v=", 1)[0]      # an asset's version stamp is not part of its file name
                target = DOCS / path.lstrip("/") / "index.html" if path.endswith("/") else DOCS / path.lstrip("/")
                if not target.exists():
                    target = target.with_name(target.name + ".html")
                assert target.exists(), (name, href)
                if anchor:
                    assert f'id="{anchor}"' in target.read_text(), (name, href)
            elif name in CITES:
                assert OUTSIDE.match(href) or href.startswith("https://"), (name, href)
            else:
                assert OUTSIDE.match(href), (name, href)


def _copy_lint():
    import importlib.util
    spec = importlib.util.spec_from_file_location("copy_lint", ROOT / "scripts/copy_lint.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FENCE = re.compile(r"^([ \t]*)```.*?^\1```[^\n]*$", re.S | re.M)
# A phrase the docs keep with a word of the glossary's "Not" column in it: another tool's own name for its own thing,
# never Mandately's idea the glossary names. The word stays held everywhere else, and in the app (scripts/copy_lint.py).
KEPT = {
    "the Mandately account": "the board account the install guide makes, by that name",
    "YAML reads": "the format's own rule for how a value reads, where a rules file must quote one",
    "compose plugin": "Docker's name for it",
    "volume or config": "Docker Compose's kinds of object",
    "process space": "a container's, as Docker says it",
    "server type": "Hetzner's word", "instance type": "EC2's word", "billing manager": "GitHub's role",
    "backend's log": "Multica's backend's", "log signed with a shared secret": "Microsoft's toolkit's, which it calls so",
    "a run's log": "a CI run's", "a job's log": "a CI job's", "its log": "a CI job's or a deploy run's",
    "own log": "a CI job's", "the log cannot be read": "a CI job's",
    "watch's log": "the watch's service output", "schedule's log": "the scheduler's service output",
    "Host type": "AWS's word for a Mac host's instance, a key of people.yml `boxes` on Reference > Rules files",
    "host's type": "the same key's help, as the app shows it",
    "its type mark": "the board's mark of that name, as selection.yml `params.harness_projects` says, on Reference",
}


def test_the_glossary_words_are_used():
    """Every page holds to copy/glossary.md (UI40, STK-4799): no word of its "Not" column without a condition in
    brackets, read as scripts/copy_lint.py `glossary_not` reads it for the app, in the page's text as it is built. Code
    is no copy: a fence, a code span and a comment are not read. A word the docs keep in another sense carries its
    condition in the glossary, as "worker (except Hatchet's worker, always named)" does."""
    build, lint = _build(), _copy_lint()
    text = re.sub(r"`[^`]*`", "", " ".join(build.source(DOCS / f"{p}.md") for p in PAGES)).lower()   # code is no copy
    for word in ("shadow mode", "dry run", "guardrails", "approval", "notification", "initiative"):     # STK-3055
        assert word not in text, word
    words, found, kept = lint.glossary_not(), [], set()
    assert {"the studio", "approving review", "approved review", "gate", "Library"} - {w for w, _ in words} == {"Library"}
    for name in PAGES:
        source = lint.blank(lint.HTML_COMMENT, lint.blank(FENCE, build.source(DOCS / f"{name}.md")))
        for line in source.splitlines():
            prose = lint.MD_CODE_SPAN.sub(" ", line)
            for phrase in KEPT:
                prose, n = re.subn(re.escape(phrase), " ", prose, flags=re.I)
                kept |= {phrase} if n else set()
            found += [f"{name}: '{w}' in: {prose.strip()[:120]}" for w, rx in words if rx.search(prose)]
    assert found == [], "\n".join(found)
    assert kept == set(KEPT), set(KEPT) - kept                  # a phrase no page keeps any more leaves the list


@pytest.mark.parametrize("js", [True, False], ids=["js", "no-js"])
@pytest.mark.parametrize("width", [1280, 400])
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("name", PAGES)
def test_the_page(browser, serve, name, scheme, width, js):
    base = serve(DOCS)
    path = "/" if name == "index" else f"/{name}"
    page, ctx, asked, bad, errors = visit(browser, base + path, scheme, width, js=js)
    if js and os.environ.get("DOCS_SHOTS"):    # each page's frame, for an item's look and the parity table
        page.screenshot(path=str(Path(os.environ["DOCS_SHOTS"]) / f"{name.replace('/', '-')}-{width}-{scheme}.png"),
                        full_page=True)
    assert [u for u in asked if not u.startswith(base)] == []           # nothing from elsewhere, copy.js included
    assert bad == [] and errors == []
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert {"Source Serif 4", "Hanken Grotesk"} <= loaded_fonts(page)
    assert page.locator("h1").count() == 1
    code, buttons = page.locator("figure.code pre"), page.locator("figure.code button.copy")
    assert all(c.inner_text().strip() for c in code.all())              # the code reads with or without JavaScript
    shown = sum(b.is_visible() for b in buttons.all())
    assert shown == (buttons.count() if js else 0)                      # Copy is an extra that JavaScript turns on
    if name == "getting-started/on-a-multica-you-run":
        assert page.locator("nav.toc").is_visible() == (width >= 1100)  # "On this page" only where there is room
    if page.locator("nav.side").count():
        assert page.locator("nav.side").is_visible() == (width >= 1240)  # the docs menu, beside it, from 1240px
    ctx.close()


def test_copy_puts_exactly_the_code_on_the_clipboard(browser, serve):
    page, ctx, *_ = visit(browser, serve(DOCS) + "/getting-started/on-a-multica-you-run", "light", 1280,
                          permissions=["clipboard-read", "clipboard-write"])
    fig = page.locator("figure.code").filter(has_text="mand init").first
    fig.locator("button.copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "mand init"
    assert fig.locator("button.copy").inner_text() == "Copied"
    ctx.close()


@pytest.mark.parametrize("name", ["agents-and-automation/roles/doctor", "agents-and-automation/the-wake-hook-and-the-brief",
                                  "agents-and-automation/"])
def test_the_side_menu_opens_at_the_current_page(browser, serve, name):
    """The side menu scrolls in its own box: a page low in it opens with its own link in view (the owner's look at
    mandately#627, STK-4895), and without JavaScript the menu still lists every page from its top."""
    page, ctx, *_ = visit(browser, f"{serve(DOCS)}/{name}", "light", 1280)
    side, here = page.locator("nav.side"), page.locator('nav.side [aria-current="page"]')
    box, link = side.bounding_box(), here.bounding_box()
    assert page.evaluate("document.querySelector('nav.side').scrollTop") > 0, name     # low in the menu: it scrolled
    assert box["y"] <= link["y"] and link["y"] + link["height"] <= box["y"] + box["height"], (name, box, link)
    ctx.close()


# The header's 'Search the docs' box (the DocsHome board, STK-4994): search.js over docs/search.json, which
# scripts/build_web.py `search_index` writes from the map. The index loads with each page, so it stays under this bound
# (42,364 bytes for 119 pages and 1,092 headings when it arrived).
SEARCH_BOUND = 60_000


def _search() -> list:
    import json
    return json.loads((DOCS / "search.json").read_text())


def test_the_search_index_holds_every_built_page_of_the_map_with_each_heading_it_links():
    build = _build()
    assert (DOCS / "search.json").read_bytes() == build.search_index()     # as built: run python3 scripts/build_web.py
    entries = {url: (title, section, heads) for url, title, section, _, heads in _search()}
    wanted = {}
    for section, landing, pages in DOCS_MAP:
        wanted[landing] = section
        for title, address, *_ in pages:
            if build.built(address):
                wanted[address] = section
                wanted.update({sub: section for _, sub in (build.folder_pages(address) if address.endswith("/") else [])})
            else:                   # not built yet (Standards): the menu lists it nowhere, and neither does the search
                assert address not in entries, address
    assert set(entries) == set(wanted), set(wanted) ^ set(entries)
    assert len([1 for _, _, pages in DOCS_MAP for p in pages if build.built(p[1])]) == 82   # the 83 less Standards
    for url, (title, section, heads) in entries.items():
        assert section == wanted[url] and title, url
        built = _page_of(url).with_suffix(".html").read_text()
        assert f"<h1>{title}</h1>" in built.replace("&#x27;", "'").replace("&amp;", "&"), url
        ids = set(re.findall(r'<h[23] id="([^"]+)"', built))
        linked = [h[0] if isinstance(h, list) else build.search_slug(h) for h in heads]
        assert set(linked) == ids and len(linked) == len(ids), (url, ids ^ set(linked))   # each heading, to its place


def test_the_search_index_stays_small():
    size = (DOCS / "search.json").stat().st_size
    assert size < SEARCH_BOUND, f"docs/search.json is {size:,} bytes, past {SEARCH_BOUND:,}: it loads with each page"


def _with_csp(page) -> None:
    """Serve each file with the docs' content security policy (docs/_headers), as Cloudflare Pages does."""
    csp = re.search(r"Content-Security-Policy: (.+)", (DOCS / "_headers").read_text()).group(1)

    def fulfil(route):
        r = route.fetch()
        route.fulfill(response=r, headers={**r.headers, "content-security-policy": csp})
    page.route("**/*", fulfil)


@pytest.mark.parametrize("width", [1280, 400])
def test_the_search_box_finds_every_page_by_its_title_and_a_heading_by_its_words(browser, serve, width):
    base = serve(DOCS)
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    page, errors = ctx.new_page(), []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    _with_csp(page)
    page.goto(base + "/intake/consent", wait_until="networkidle")
    box, opener = page.get_by_role("searchbox", name="Search the docs"), page.get_by_role("button", name="Search")
    if width < 640:         # a phone: the board's Search button opens the box (DocsPhone), by click and by Enter
        for press in ("click", "Enter", "Escape from a result"):
            assert opener.is_visible() and not box.is_visible() and opener.get_attribute("aria-expanded") == "false"
            assert page.locator("header input").evaluate_all("i => i.filter(x => x.offsetParent).length") == 0
            if press == "Enter":
                opener.focus()
                page.keyboard.press("Enter")
            else:
                opener.click()
            assert opener.get_attribute("aria-expanded") == "true" and box.is_visible()
            assert page.evaluate("document.activeElement.id") == "search-docs"
            page.keyboard.type("consent")
            assert page.locator(".found li a").first.is_visible()        # the results under the box
            if press == "Escape from a result":
                page.keyboard.press("ArrowDown")
            page.keyboard.press("Escape")                                # closes it, the focus back on the button
            assert page.evaluate("document.activeElement.className") == "search-open", press
            assert not box.is_visible() and opener.get_attribute("aria-expanded") == "false"
        opener.click()
    assert box.is_visible() and opener.is_visible() == (width < 640)  # labelled, in the header of every page
    for url, title, *_ in _search():
        box.fill(title)
        hrefs = page.locator(".found li a").evaluate_all("as => as.map(a => a.getAttribute('href'))")
        assert url in hrefs, (title, hrefs)
    box.fill("rollback")
    assert page.locator(".found li a").first.get_attribute("href") == "/reference/words-and-levers#rollback"
    box.fill("zzqx")
    assert page.locator(".found li").count() == 0
    assert page.locator(".found .none").inner_text() == "No page matches \u201czzqx\u201d. Try another word, or see every section."
    assert errors == []
    ctx.close()


def test_the_search_box_works_by_keyboard_and_is_a_link_without_javascript(browser, serve):
    base = serve(DOCS)
    page, ctx, *_ = visit(browser, base + "/", "light", 1280)
    page.keyboard.press("/")                                           # the slash key, as the board shows it
    assert page.evaluate("document.activeElement.id") == "search-docs"
    page.keyboard.type("consent")
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.getAttribute('href')") == "/intake/consent"
    page.keyboard.press("ArrowUp")
    assert page.evaluate("document.activeElement.id") == "search-docs"
    page.keyboard.press("Enter")
    page.wait_for_url(base + "/intake/consent")
    ctx.close()
    page, ctx, *_ = visit(browser, base + "/", "light", 1280, js=False)
    link = page.locator("header a.search")
    assert link.inner_text() == "Search the docs" and link.get_attribute("href") == "/#every-section"
    assert page.locator("#every-section").count() == 1                 # where it leads: every section of the map
    ctx.close()


def test_every_asset_link_carries_the_version_of_its_file():
    """A browser that kept an old stylesheet fetches the new one as soon as a page changes (STK-2623)."""
    import hashlib
    build = _build()
    for surface in (DOCS, DOCS.parent / "site"):
        for page in surface.glob("*.html"):
            for name, v in re.findall(r'(?:href|src|data-index)="/([a-z]+\.(?:css|js|json))\?v=([0-9a-f]+)"',
                                      page.read_text()):
                data = build.tokens_css().encode() if name == "tokens.css" else (surface / name).read_bytes()
                assert hashlib.sha256(data).hexdigest()[:10] == v, (page.name, name)
            assert not re.search(r'(?:href|src|data-index)="/[a-z]+\.(?:css|js|json)"', page.read_text()), page.name


# Every setting a team can write in its rules, by file: its page under Reference > Rules files explains each (STK-2623,
# STK-4809). A new top-level key in a default pack file fails here until its page names it.
SETTINGS = {
    "keys.yml": ("reference/rules/keys", ["keys", "scan", "held_by", "rotated", "every", "due"]),
    "heals.yml": ("reference/rules/heals", ["format", "digest_at", "heals", "when", "then", "max", "escalate", "by_hand",
                                            "commands", "reads", "grant_only"]),
    "guides.yml": ("reference/rules/guides", ["guides", "name", "title", "description", "starter"]),
    "people.yml": ("reference/rules/people", ["format", "owner", "roles", "release", "go", "ship", "session", "agents",
                                    "review_by", "release_by", "aliases", "ask_to", "waiting_order", "waiting_link",
                                    "session_hours", "session_recheck_min"]),
    "classes.yml": ("reference/rules/classes", ["format", "default", "classes", "name", "start", "merge", "labels", "text",
                                      "released_with_parent", "consent_stands_for_go", "consent_scope",
                                      "review_rounds", "consent_with_parent", "update_keeps", "own_go", "work_classes",
                                      "consent_delegated", "consent_enforce", "consent_enforce_since", "consent_fix",
                                      "consent_stands_for_owner_go", "levels", "depth", "autogo_on_check",
                                      "sensitive_reads_as"]),
    "sensitive.yml": ("reference/rules/sensitive", ["format", "go_paths", "free_paths", "never_consent"]),
    "lifecycle.yml": ("reference/rules/lifecycle", ["format", "request", "start", "done", "states", "owner", "terminal", "timeout_h",
                                          "board_status", "change", "events", "fixes", "labels", "projects",
                                          "metadata", "run", "asks", "title", "reach", "quiet", "status", "extra",
                                          "signature",
                                          "retention", "incident",
                                          "rotation",
                                          "build", "step", "ship", "spend", "cracks", "after_min", "repeats",
                                          "times", "days", "update_h", "min_open_min", "project", "skip", "hold",
                                          "lifted_by", "landing", "holds", "leaves", "merged", "quiet_min",
                                          "keeps_open", "plans", "refuses", "main", "red", "rerun", "wake", "flaky",
                                          "flaky_days", "test_line", "reactions", "kinds", "work", "within_h",
                                          "max", "unless", "move", "ask", "assign", "details", "waits", "answers",
                                          "box", "merge", "stop", "restore", "moves", "holders", "adoption",
                                          "adopt", "when", "then", "why", "writes", "verdicts"]),
    "prices.yml": ("reference/rules/prices", ["format", "currency", "models", "caps", "month", "task", "warn"]),
    "selection.yml": ("reference/rules/selection", ["format", "loop", "refused", "stalled", "rework", "rollup",
                                                          "widen", "filing", "params"]),
    "schedule.yml": ("reference/rules/schedule", ["jobs", "every", "at", "day", "run", "later", "with", "limits", "silent", "failing", "slow", "watch", "empty",
                                    "outside"]),
    "playbooks.yml": ("reference/rules/playbooks", ["format", "marks", "kinds", "checks", "playbooks", "projects", "turns_on",
                                          "when", "standing", "phases", "name", "produces", "appetite", "exit", "who",
                                          "optional", "kind", "playbook", "after", "waits_on", "parked", "until", "ship",
                                          "host", "mix", "intent", "default", "done", "exit_check", "again",
                                          "ask_serves", "ask_live", "ask_builds"]),
    "shift.yml": ("reference/rules/shift", ["format", "services", "measures", "target", "window", "owner", "alert", "triggers",
                                  "rows", "raise", "end", "none", "starts_first", "keeps", "quiet", "below",
                                  "passes"]),
}


def test_every_setting_in_the_rules_has_its_explanation():
    """Each file's page names every setting listed here and every top-level key of the default pack's file in a code
    span, a key of a path such as `jobs.<job>.every` included, as the page is built (its settings table may be read from
    the file's schema, `<!-- settings: -->`), and shows the default pack's file itself."""
    import yaml
    build = _build()
    pack = ROOT / "src" / "mandately" / "packs" / "default"
    for name, (page, keys) in SETTINGS.items():
        text = (DOCS / f"{page}.md").read_text()
        spans = "\n".join(re.findall(r"`([^`\n]+)`", build.source(DOCS / f"{page}.md")))
        top = set((yaml.safe_load((pack / name).read_text()) or {}).keys())
        assert top <= set(keys), (name, top - set(keys))                 # a new key in the pack needs its page
        missing = [k for k in keys if not re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", spans)]
        assert not missing, (page, missing)
        assert f"<!-- pack: {name} -->" in text, page                    # the default comes from the file itself


def _integration(name: str) -> str:
    """An Integrations page's Markdown (STK-4807): a connection's settings, an example and its tokens."""
    return (DOCS / "integrations" / f"{name}.md").read_text()


def test_every_connection_setting_has_its_explanation():
    """Each connection's page under Integrations lists in its tables exactly the settings the connection takes (its
    SETTINGS, with the core's: the board's `control`, the alerts' incident settings beside each source's, the cloud's
    beside each cloud's own), and nothing else: a key outside them stops the connection (STK-2616), so the page must not
    offer one. The spend sources' are tests/test_spend.py's, the team chat's tests/test_notify.py's."""
    import mandately.adapters.github as github
    import mandately.adapters.grafana as grafana
    import mandately.adapters.multica as multica
    import mandately.adapters.probe as probe
    import mandately.adapters.sentry as sentry
    from mandately.cli import local
    from mandately.core import incidents
    for keys, page in (((*multica.SETTINGS, *local.CORE["board"]), "multica"), (github.SETTINGS, "github"),
                       ((*grafana.SETTINGS, *sentry.SETTINGS, *probe.SETTINGS, *incidents.SETTINGS), "alerts")):
        # the control issue is the core's; the alerts' tables are the core's settings and one for each source
        rows = re.findall(r"^\| `([a-z_]+)` \|", _integration(page), re.M)
        assert set(rows) == {"kind", *keys}, (page, set(rows) ^ {"kind", *keys})
    from mandately.core import boxes                    # the cloud's table: the core's settings (STK-2690)
    cloud, *own = re.split(r"^### ", _integration("cloud-for-test-boxes"), flags=re.M)
    rows = re.findall(r"^\| `([a-z_]+)` \|", cloud, re.M)
    assert set(rows) == {"kind", "writes", *boxes.SETTINGS}, set(rows) ^ {"kind", "writes", *boxes.SETTINGS}
    import mandately.adapters.aws as aws                # and each cloud's own, beside them (STK-3010)
    import mandately.adapters.azure as azure
    import mandately.adapters.hetzner as hetzner
    tables = {part.split("\n", 1)[0].strip(): set(re.findall(r"^\| `([a-z_]+)` \|", part, re.M)) for part in own}
    assert tables == {"Hetzner": set(hetzner.SETTINGS) - {"writes"}, "AWS": set(aws.SETTINGS) - {"writes"},
                      "Azure": set(azure.SETTINGS) - {"writes"}}, tables


# The headings docs/rules/connections.md had before its sections moved to Integrations (STK-4807), as addresses: each
# still answers on its page, docs/reference/rules/connections.md since STK-4809, with a link to where its text is now.
CONNECTIONS_HEADINGS = (
    "an-example", "the-board", "one-write-at-a-time", "git", "several-deploy-workflows", "alerts", "reset-start-or-wait",
    "grafana", "sentry", "uptime-probes", "test-boxes", "hetzner", "aws", "azure", "tokens", "spend", "openrouter",
    "github-actions", "aws-2", "hetzner-2", "portkey", "litellm", "azure-openai", "azure-2", "anthropic", "openai",
    "google-cloud", "your-database-s-costs", "ci-jobs", "notices", "what-your-own-scripts-say")


def test_the_connections_page_names_each_section_with_its_page_under_integrations():
    """docs/reference/rules/connections.md stays the file's reference (STK-4807): each section's heading with a link
    line to its page under Integrations, and no settings table of its own, so a setting is explained once; every
    heading it had still answers there."""
    text = (DOCS / "reference" / "rules" / "connections.md").read_text()
    html = (DOCS / "reference" / "rules" / "connections.html").read_text()
    assert [h for h in CONNECTIONS_HEADINGS if f'id="{h}"' not in html] == []
    for head, page in (("The board", "multica"), ("Git", "github"), ("Alerts", "alerts"),
                       ("Test boxes", "cloud-for-test-boxes"), ("Spend", "spend-sources"), ("Notices", "team-chat")):
        part = text.split(f"\n## {head}\n", 1)[1].split("\n## ", 1)[0]
        assert f"](../../integrations/{page}.md" in part, head
    assert not re.search(r"^\| `", text, re.M)


def test_every_zone_setting_and_finding_has_its_explanation():
    from mandately.runner import isolation, zones
    text = (DOCS / "agents-and-automation" / "zones-and-keys.md").read_text()      # zones.yml's part (STK-4805)
    keys = re.findall(r"^ {8}([a-z_]+):", zones.__doc__, re.M)                 # a zone's settings in zones.py's example
    findings = re.findall(r"^    ([a-z-]+) {2,}", isolation.__doc__, re.M)     # the kinds isolation.py reports
    assert {"zones", "match", "keys", "writes", "push"} <= {"zones", *keys} and len(findings) >= 8
    assert all(f"`{k}`" in text for k in ["zones", *keys]), [k for k in keys if f"`{k}`" not in text]
    assert all(f"`{f}`" in text for f in findings), [f for f in findings if f"`{f}`" not in text]


def _addresses() -> dict[str, str]:
    """Each page under docs/ by its address: install.md is /install, rules/index.md /rules/, index.md /."""
    return {"/" + (p[:-len("index")] if p.endswith("index") else p): p for p in PAGES}


def test_the_map_names_each_of_the_83_pages_once_in_its_section():
    """The map is the canvas's (map.py DOCS): UI23's nine sections and Reference, 83 pages, each with its kind, what it
    comes from today and the item that writes it; each page in its section's folder, each address and title once."""
    rows = [(section, landing, *page) for section, landing, pages in DOCS_MAP for page in pages]
    assert len(DOCS_MAP) == 10 and DOCS_MAP[-1][0] == "Reference" and len(rows) == 83
    for section, landing, title, address, kind, source, item, today in rows:
        assert landing == "/" + _build().slug(section) + "/" and address.startswith(landing), (section, address)
        assert kind in KINDS and source and re.fullmatch(r"STK-\d+", item), title
        assert all(a.startswith("/") for _, a in today), title
    for column in (2, 3):
        seen = [r[column] for r in rows]
        assert len(seen) == len(set(seen)), sorted({x for x in seen if seen.count(x) > 1})
    assert [t for *_, t, _, k, _, _, _ in rows if k == "gated"] == ["Standards"]


def test_every_page_in_the_map_is_built_or_names_its_item_and_every_page_under_docs_is_in_the_map():
    """A page of the map is a page under docs/ (built), or names the item that writes it and the pages of today that
    stand in for it, each still a page; every page under docs/ is a page of the map, a page of a folder the map names
    (a role's, a rules file's), a stand-in of one page, a section's landing, the home or the 404. A stand-in sits with
    one page only, so the menu lists it once."""
    pages = _addresses()
    built = {address for _, _, rows in DOCS_MAP for _, address, *_ in rows if address in pages}
    folders = [address for _, _, rows in DOCS_MAP for _, address, *_ in rows if address.endswith("/")]
    stand_ins = [a for _, _, rows in DOCS_MAP for *_, today in rows for _, a in today]
    assert len(stand_ins) == len(set(stand_ins)), sorted({a for a in stand_ins if stand_ins.count(a) > 1})
    for _, _, rows in DOCS_MAP:
        for title, address, kind, _, item, today in rows:
            assert address in built or item, title
            assert not [a for _, a in today if a not in pages], (title, [a for _, a in today if a not in pages])
    landings = {landing for _, landing, _ in DOCS_MAP}
    for address, name in pages.items():
        if name in ("index", "404") or address in built | landings | set(stand_ins):
            continue
        assert any(address.startswith(f) for f in folders if f in built), f"docs/{name}.md is in no page of the map"


def test_the_menu_is_the_maps_built_pages_and_stand_ins_in_its_order():
    """scripts/build_web.py builds the menu from the map, so the two cannot differ: each section, then each page that
    is built, or its stand-ins; an entry the map lacks fails here."""
    build = _build()
    pages = _addresses()
    def links(title, address, today):
        if address not in pages:
            return list(today)
        if not address.endswith("/"):
            return [(title, address)]
        inside = sorted(a for a in pages if a.startswith(address) and a != address)
        assert sorted(a for _, a in build.folder_pages(address)) == inside, address     # a folder's pages, each once
        return [(title, address), *build.folder_pages(address)]
    want = [(section, [link for title, address, *_, today in rows for link in links(title, address, today)])
            for section, _, rows in DOCS_MAP]
    assert build.NAV == want
    side = re.search(r'<nav class="side".*?</nav>', (DOCS / "reference" / "glossary.html").read_text(), re.S).group(0)
    assert re.findall(r"<p>(?:<a [^>]+>)?([^<]+)", side) == [s for s, _, _ in DOCS_MAP]
    assert re.findall(r'<li(?: class="sub")?><a href="([^"]+)"', side) == [a for _, links in want for _, a in links]
    folders = {address for _, _, rows in DOCS_MAP for _, address, *_ in rows if address.endswith("/")}
    sub = re.findall(r'<li class="sub"><a href="([^"]+)"', side)                # a folder's page sets in under it
    assert sub and all(any(a.startswith(f) and a != f for f in folders) for a in sub), sub


def test_the_home_opens_with_four_ways_in_then_every_section_with_its_first_four_pages():
    """The DocsHome board (UI39): the definition, the five steps of the flow, the four ways in by the job, each linking
    its page, then a card for each section of the map with its first four pages, then the note for a reader new here."""
    import html as h
    page = (DOCS / "index.html").read_text()
    main = re.search(r"<main.*?</main>", page, re.S).group(0)
    assert re.findall(r'<p class="job">([^<]+)</p>', main) == ["Set it up", "Run the first week",
                                                              "Change how work runs", "Check the record"]
    assert main.count('<section class="way">') == 4 and all(
        re.search(r'<a href="/[^"]*">', w) for w in re.findall(r'<section class="way">(.*?)</section>', main, re.S))
    assert len(re.findall(r"<li>", re.search(r'<div class="flow">.*?</div>', main, re.S).group(0))) == 5
    cards = re.findall(r'<section class="card"><h3 id="[^"]+">(?:<a [^>]+>)?([^<]+).*?<ul>(.*?)</ul>', main, re.S)
    assert [h.unescape(c) for c, _ in cards] == [s for s, _, _ in DOCS_MAP]
    for (_, items), (_, _, rows) in zip(cards, DOCS_MAP):
        assert [h.unescape(re.sub(r"<[^>]+>", "", i)) for i in re.findall(r"<li>(.*?)</li>", items)] == \
            [t for t, *_ in rows[:4]]
    order = [main.index(x) for x in ('class="flow"', 'class="ways"', 'class="cards"', 'class="note"')]
    assert order == sorted(order)


def _redirects() -> list[tuple[str, str, str]]:
    """docs/_redirects, Cloudflare Pages' file: one line per address that moved, `<from> <to> <status>`."""
    lines = [ln.split() for ln in (DOCS / "_redirects").read_text().splitlines() if ln.strip() and not
             ln.lstrip().startswith("#")]
    assert all(len(ln) == 3 for ln in lines), [ln for ln in lines if len(ln) != 3]
    return [tuple(ln) for ln in lines]


def test_every_address_that_moved_redirects_to_a_page_that_is():
    """Old addresses answer forever (design call 5): each line's target is a page under docs/ with its heading, its
    old address is no page any more (a page would answer in its place), and each address moves once. Cloudflare never
    sees what follows a `#`, so an anchor that moves on the page it stays on has no line."""
    pages = _addresses()
    moved = _redirects()
    froms = [f for f, _, _ in moved]
    assert len(froms) == len(set(froms)), sorted({f for f in froms if froms.count(f) > 1})
    for old, new, status in moved:
        assert status == "301" and old.startswith("/") and "#" not in old, old
        assert old.split("#")[0] not in pages and old.rstrip("/") not in pages, f"{old} is still a page"
        path, _, anchor = new.partition("#")
        assert path in pages, (old, new)
        assert not anchor or f'id="{anchor}"' in (DOCS / f"{pages[path]}.html").read_text(), (old, new)


# The rules files Settings > Files lists that have no docs page yet, each with why (guard 5.11).
NO_DOCS = {"standards.yml": "the standards mapping is private until the legal read (STK-2624), as is the map's "
                            "Standards page, gated"}


def test_guard_5_11_rules_docs_has_a_page_for_every_file_the_page_lists():
    """11_ui_gaps.md section 5, guard 5.11: cli/admin.py `RULES_DOCS` gives each rules file Settings > Files lists (a
    schema of src/mandately/admin/schemas/, as cli/settings.py `placed` reads it; a role's, an agent's and a skill's
    by its pattern, `KIND_FILES`) a docs page, or the file is in NO_DOCS with why; each address is a page under docs/,
    and the heading it names is on it."""
    from mandately.cli import admin
    pages = _addresses()
    schemas = sorted(p.name[:-len(".json")] for p in (ROOT / "src/mandately/admin/schemas").glob("*.json"))
    listed = {admin.KIND_FILES.get(name, name) for name in schemas}
    lacks = sorted(f for f in listed if f not in admin.RULES_DOCS and f not in NO_DOCS)
    assert not lacks, f"no docs page in cli/admin.py RULES_DOCS for {lacks}"
    assert set(NO_DOCS) <= listed - set(admin.RULES_DOCS), set(NO_DOCS) - (listed - set(admin.RULES_DOCS))
    for file, url in admin.RULES_DOCS.items():
        path, _, anchor = url.partition("#")
        assert path in pages, f"{file}: {url} is no page under docs/"
        assert not anchor or f'id="{anchor}"' in (DOCS / f"{pages[path]}.html").read_text(), f"{file}: {url}"


def test_figures_name_each_frame_once_by_a_view_the_check_frames_in_that_scenario():
    """A figure is a frame the headless check makes (tests/stack_page.py `framed`): a view of the app in a scenario its
    row lists, at a width the check frames, with steps of the four kinds."""
    import stack_page
    rows = stack_page.framed()
    names = [name for name, *_ in FIGURES]
    assert len(names) == len(set(names)), sorted({n for n in names if names.count(n) > 1})
    for name, view, scenario, width, steps in FIGURES:
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name), name
        assert view in rows, f"{name}: {view} is no view the headless check frames"
        assert scenario in rows[view][1], f"{name}: the check frames {view} in {rows[view][1]}, not {scenario}"
        assert width in stack_page.WIDTHS, name
        assert all(s[0] in ("click", "wait", "show") and len(s) == 2 or s[0] == "fill" and len(s) == 3
                   for s in steps), name


def test_every_figure_is_on_disk_in_both_schemes_and_framed_from_the_app_as_built():
    """docs/screens/ holds each figure of FIGURES, light and dark, and only those, each the bytes its manifest row says,
    framed from the row FIGURES gives it and from the app build committed now (src/mandately/admin/app/manifest.json):
    a figure older than the app fails here by name, with the command that frames it again."""
    import hashlib
    import json
    build = _build()
    app = build.app_build()
    assert app == hashlib.sha256(APP_MANIFEST.read_bytes()).hexdigest()[:16]
    manifest = json.loads((SCREENS / "manifest.json").read_text())["frames"]
    want = {f"{name}-{scheme}.png": (view, scenario, width, [list(s) for s in steps])
            for name, view, scenario, width, steps in FIGURES for scheme in ("light", "dark")}
    wrong = []
    for file, row in want.items():
        path, kept = SCREENS / file, manifest.get(file)
        if not path.is_file() or kept is None:
            wrong.append(f"{file}: missing")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != kept["sha256"]:
            wrong.append(f"{file}: not the frame the check wrote")
        elif (kept["view"], kept["scenario"], kept["width"], kept["steps"]) != row:
            wrong.append(f"{file}: framed from another row of FIGURES")
        elif kept["app"] != app:
            wrong.append(f"{file}: framed from app build {kept['app']}, and the app is {app} now")
    assert not wrong, f"run `{REFRESH}`: {wrong}"
    stray = sorted({p.name for p in SCREENS.iterdir()} - set(want) - {"manifest.json"} | set(manifest) - set(want))
    assert not stray, f"docs/screens holds what FIGURES does not name: {stray}"
    total = sum(p.stat().st_size for p in SCREENS.iterdir())
    assert total < 10 * 2**20, f"the figures weigh {total / 2**20:.1f} MB, over the 10 MB they may take"


def _figure_lines() -> list[tuple[str, str]]:
    """Each line of a page as built that opens a figure (`<!-- figure`), with its page."""
    build = _build()
    return [(name, line.strip()) for name in PAGES for line in build.source(DOCS / f"{name}.md").splitlines()
            if line.strip().startswith("<!-- figure")]


def test_every_figure_a_page_names_is_one_of_figures():
    names = {name for name, *_ in FIGURES}
    for page, line in _figure_lines():
        m = _build().FIGURE.match(line)
        assert m, f"{page}: {line} is no figure line, `<!-- figure: <name> | <caption> -->`"
        assert m.group(1) in names, f"{page}: no figure {m.group(1)} in FIGURES"


def test_a_figure_is_the_apps_frame_of_the_readers_scheme_with_its_caption():
    """`<!-- figure: <name> | <caption> -->` on its own line (scripts/build_web.py): a picture whose dark source the
    browser takes in dark and whose light frame is the image, at the frame's size, then the caption; it ends a
    paragraph above it."""
    build = _build()
    name, *_ = FIGURES[0]
    _, body = build.markdown(f"# T\n\nBefore it.\n<!-- figure: {name} | The app on **day 1**, as `mand` starts it -->\n")
    width, height = build.png_size(SCREENS / f"{name}-light.png")
    assert body.split("\n")[1:] == ["<p>Before it.</p>",
                                    f'<figure class="shot" data-figure="{name}"><picture>'
                                    f'<source srcset="/screens/{name}-dark.png" media="(prefers-color-scheme: dark)">'
                                    f'<img src="/screens/{name}-light.png" alt="The app on day 1, as mand starts it" '
                                    f'width="{width}" height="{height}" loading="lazy"></picture>'
                                    "<figcaption>The app on <strong>day 1</strong>, as <code>mand</code> starts it"
                                    "</figcaption></figure>"]


def test_no_page_holds_an_image_outside_a_figure():
    """An image on a page is the app's own frame, in a figure (UI38): nothing drawn by hand, and no figure of another
    kind."""
    for name in PAGES:
        html = re.sub(r'<figure class="shot" data-figure="[a-z0-9-]+">.*?</figure>', "",
                      (DOCS / f"{name}.html").read_text(), flags=re.S)
        assert not re.search(r"<(img|picture|source)\b|srcset=", html), name


@pytest.mark.parametrize("width", [1280, 400])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_page_that_names_a_figure_shows_the_frame_of_the_readers_scheme(browser, serve, tmp_path, monkeypatch, scheme,
                                                                          width):
    """A page built with a figure, served with the docs' own files: the browser shows the frame of its scheme, whole,
    with no sideways scroll at 400 px, loading only the docs' own files."""
    import shutil
    build = _build()
    name, *_ = FIGURES[0]
    site = tmp_path / "docs"
    for part in ("fonts", "screens"):
        shutil.copytree(DOCS / part, site / part)
    for file in ("docs.css", "copy.js", "search.js", "search.json", *build.ICONS):
        shutil.copy(DOCS / file, site / file)
    (site / "tokens.css").write_text(build.tokens_css())
    (site / "figure.md").write_text(f"# A page with a figure\n\nThe app as it starts.\n\n<!-- figure: {name} | The app "
                                    "on day 1 -->\n")
    monkeypatch.setattr(build, "DOCS", site)
    monkeypatch.setattr(build, "ROOT", tmp_path)
    (site / "figure.html").write_text(build.versioned(build.page(site / "figure.md"), site))
    page, ctx, asked, bad, errors = visit(browser, serve(site) + "/figure.html", scheme, width)
    img = page.locator(f'figure[data-figure="{name}"] img')
    img.scroll_into_view_if_needed()
    img.evaluate("(i) => i.decode()")
    src, natural, shown = img.evaluate("(i) => [i.currentSrc, i.naturalWidth, i.getBoundingClientRect().width]")
    assert src.endswith(f"/screens/{name}-{scheme}.png") and natural == build.png_size(SCREENS / f"{name}-{scheme}.png")[0]
    assert 0 < shown <= width and page.evaluate("document.documentElement.scrollWidth") <= width
    assert page.locator(f'figure[data-figure="{name}"] figcaption').inner_text() == "The app on day 1"
    assert bad == [] and errors == [] and all(u.startswith(serve(site)) for u in asked)
    ctx.close()


def test_the_side_menu_lists_every_page():
    """Each page is a link of the menu, a section's landing as its section's name (scripts/build_web.py `MENU`)."""
    build = _build()
    listed = {href for _, links in build.NAV for _, href in links} | {landing for _, landing, _ in build.MENU if landing}
    for name in PAGES:
        if name in ("index", "404"):
            continue
        address = "/" + (name[:-len("index")] if name.endswith("/index") else name)
        assert address in listed, name


def test_each_default_role_has_its_page_with_its_file_and_the_menu_lists_it():
    """The role register (STK-2683): one page per role of the default pack, showing the pack's file as shipped, and
    the register page's table of `may` words is core.roles.MAY, word for word."""
    from mandately.core import roles
    listed = [href for _, links in _build().NAV for _, href in links]
    pack = ROOT / "src" / "mandately" / "packs" / "default" / roles.DIR
    at = "/agents-and-automation/roles/"                                         # under Agents and automation, STK-4805
    assert at in listed
    for r in roles.pack():
        stem = r.file.rsplit("/", 1)[-1][:-len(".md")]
        assert f"{at}{stem}" in listed[listed.index(at):], stem                   # after Roles, in its section
        page = (DOCS / "agents-and-automation" / "roles" / f"{stem}.md").read_text()
        assert (pack / f"{stem}.md").read_text().rstrip("\n") in page, stem
    register = (DOCS / "agents-and-automation" / "roles" / "index.md").read_text()
    rows = re.findall(r"^\| `([a-z]+)` \| (.+) \|$", register.split("## What a role may do", 1)[1].split("\n## ", 1)[0],
                      re.M)
    assert dict(rows) == roles.MAY


# Each page of Agents and automation names the rule that decides what it explains, with its file and key (UI31), in
# its opening, before its first section (STK-4805).
RULES_NAMED = {
    "agents-as-files": ("`.mandately/agents/<agent>.md`", "`people.yml` `agents`", "`people.yml` `aliases`"),
    "roles/index": ("`roles/<role>.md`", "`may`"),
    "skills": ("`skills/<name>/SKILL.md`", "`skills`"),
    "mandatelys-tools": ("`may` in `roles/<role>.md`",),
    "loops": ("`lifecycle.yml` `reactions`", "`schedule.yml` `jobs`", "`lifecycle.yml` `writes`"),
    "the-schedule": ("`schedule.yml` `jobs`", "`limits`"),
    "zones-and-keys": ("`zones.yml` `zones`", "`keys`", "`writes`", "`keys.yml` `keys`"),
    "seats": ("`routing.yml` `seats`", "`lend`"),
    "the-wake-hook-and-the-brief": ("`lifecycle.yml` `words`", "`lifecycle.yml` `run.wakes`", "`mand wake`",
                                    "`mand brief`"),
}


def test_each_agents_and_automation_page_names_its_rule_in_its_opening():
    section = next(rows for name, _, rows in DOCS_MAP if name == "Agents and automation")
    assert {_page_of(a).relative_to(DOCS / "agents-and-automation").with_suffix("").as_posix()
            for _, a, *_ in section} == set(RULES_NAMED)
    for page, named in RULES_NAMED.items():
        opening = (DOCS / "agents-and-automation" / f"{page}.md").read_text().split("\n## ", 1)[0]
        assert not [n for n in named if n not in opening], (page, [n for n in named if n not in opening])


def test_the_tools_page_lists_every_tool_and_no_page_types_how_many():
    """Mandately's tools lists each tool of core/tools.py `TOOLS`, in its order, once; the count is never typed on any
    page, so a new tool changes one table and no sentence (STK-4805)."""
    from mandately.core import tools
    text = (DOCS / "agents-and-automation" / "mandatelys-tools.md").read_text()
    table = text.split("\n## The tools\n", 1)[1].split("\n\n|", 1)[1].split("\n\n", 1)[0]
    assert re.findall(r"^\| `([a-z]+)` \|", "|" + table, re.M) == [t.name for t in tools.TOOLS]
    for name in PAGES:
        said = re.findall(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve) (?:of the )?tools\b",
                          _build().source(DOCS / f"{name}.md"), re.I)
        assert not said, (name, said)


def test_the_loops_page_lists_every_loop_of_the_default_pack_from_the_pack():
    """Loops' table is the default pack's `reactions` and `jobs` as it ships (scripts/build_web.py `include_loops`):
    each with its title, its `does` line and its rule, so a loop the pack adds reaches the page without a hand."""
    import html as h
    import yaml
    pack = ROOT / "src" / "mandately" / "packs" / "default"
    reactions = yaml.safe_load((pack / "lifecycle.yml").read_text())["reactions"]
    jobs = yaml.safe_load((pack / "schedule.yml").read_text())["jobs"]
    page = h.unescape((DOCS / "agents-and-automation" / "loops.html").read_text())
    rows = re.findall(r"<tr><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td><td><code>(.*?)</code> <code>(.*?)</code></td>",
                      page)
    want = [(r["title"], "on an event", r["does"], "lifecycle.yml", f"reactions.{n}") for n, r in reactions.items()]
    want += [(j["title"], None, j["does"], "schedule.yml", f"jobs.{n}") for n, j in jobs.items()]
    assert [(t, d, f, k) for t, _, d, f, k in rows] == [(t, d, f, k) for t, _, d, f, k in want]
    assert [w for _, w, *_ in rows[:len(reactions)]] == ["on an event"] * len(reactions)
    cadence = dict(zip(jobs, [w for _, w, *_ in rows[len(reactions):]]))
    assert cadence["watch"] == "every minute" and cadence["runs"] == "with each pass of the watch"
    assert cadence["report"] == "every Friday at 09:00" and cadence["defaults"] == "on day 1 of each month at 06:00"


# The pages of today that moved whole under Agents and automation (STK-4805): each old address answers at its new one;
# agents.md, every section of it moved, answers at the section's landing.
MOVED = {"/roles/": "/agents-and-automation/roles/", "/agents": "/agents-and-automation/",
         **{f"/roles/{s}": f"/agents-and-automation/roles/{s}" for s in (
             "chief-of-staff", "planner", "builder", "conductor", "reviewer", "merge-check", "integrator", "shipper",
             "minter", "ops", "doctor")}}


def test_every_page_that_moved_whole_answers_at_its_old_address():
    moved = {old: new for old, new, _ in _redirects()}
    assert {old: moved.get(old) for old in MOVED} == MOVED


# Each page of Workspace management names the rule that decides what it explains, with its file and key (UI31), in its
# opening, before its first section (STK-4808); Standards is gated and has no page.
WORKSPACE_RULES = {
    "how-rules-work": ("`.mandately/`", "`sensitive.yml` `go_paths`"),
    "settings-and-where-a-value-comes-from": ("your team's file", "the default pack's", "Mandately's own default"),
    "people-and-rights": ("`people.yml`", "`owner`", "`roles`", "`session`"),
    "the-app": ("`connections.yml` `board.workspace`", "`people.yml` `owner` and `roles`", "`people.yml` `session_hours`"),
    "keep-export-and-verify": ("`people.yml` `owner`", "`lifecycle.yml` `retention`"),
    "retention": ("`retention`", "`lifecycle.yml`"),
    "key-rotation-and-leaks": ("`keys.yml` `keys`", "`due`", "`lifecycle.yml` `rotation`", "`scan`"),
    "training-records": ("`literacy`", "`people.yml`"),
    "backups-and-restore": ("`deploy/backup.sh`", "`deploy/restore.sh`"),
    "security": ("`keys.yml` `keys`",),
    "upgrades": ("`format`", "`mand upgrade`"),
}


def _workspace() -> list[tuple]:
    return next(rows for name, _, rows in DOCS_MAP if name == "Workspace management")


def test_each_workspace_management_page_names_its_rule_in_its_opening():
    built = [a for _, a, kind, *_ in _workspace() if kind != "gated"]
    assert {_page_of(a).relative_to(DOCS / "workspace-management").with_suffix("").as_posix() for a in built} == \
        set(WORKSPACE_RULES)
    for page, named in WORKSPACE_RULES.items():
        opening = (DOCS / "workspace-management" / f"{page}.md").read_text().split("\n## ", 1)[0]
        assert not [n for n in named if n not in opening], (page, [n for n in named if n not in opening])


def test_the_layers_are_said_as_the_app_says_them():
    """Settings and where a value comes from names each layer as cli/page.py does (`TEAM`, `COMPANY`, `PACK`,
    `OWN_DEFAULT`, UI30), in the order the app lists them, so the page and every setting's layer line read alike."""
    from mandately.cli import page
    text = (DOCS / "workspace-management" / "settings-and-where-a-value-comes-from.md").read_text()
    table = text.split("\n## The layers\n\n", 1)[1].split("\n\n", 1)[0]
    assert re.findall(r"^\| ([^|]+?) \|", table, re.M) == ["layer", page.TEAM, page.COMPANY, page.PACK, page.OWN_DEFAULT]


def test_standards_is_gated_with_its_reason_and_nothing_of_it_is_published():
    """The map keeps Standards gated on the legal read (STK-2624): no page, no menu entry and no docs link for
    `standards.yml`, and the section's landing says why it waits."""
    (row,) = [r for r in _workspace() if r[0] == "Standards"]
    assert row[2] == "gated" and row[4] == "STK-2624" and row[5] == ()
    assert not _page_of(row[1]).exists()
    assert row[1] not in [a for _, links in _build().NAV for _, a in links]
    assert "standards.yml" in NO_DOCS
    landing = (DOCS / "workspace-management" / "index.md").read_text()
    assert re.search(r"^Standards, .* the legal read of its mapping", landing, re.M | re.S)


def test_the_workspace_landing_has_a_card_for_each_page_in_the_maps_order():
    landing = (DOCS / "workspace-management" / "index.md").read_text()
    cards = re.findall(r"^::: card \[([^\]]+)\]\(([a-z-]+)\.md\)$", landing, re.M)
    assert cards == [(t, a.rsplit("/", 1)[1]) for t, a, kind, *_ in _workspace() if kind != "gated"]


# The pages of today that moved whole under Workspace management (STK-4808).
WORKSPACE_MOVED = {"/rules/": "/workspace-management/how-rules-work",
                   "/rules/people": "/workspace-management/people-and-rights",
                   "/admin": "/workspace-management/the-app", "/upgrade": "/workspace-management/upgrades"}
# The sections split out of a page that stays (STK-4808): each heading of a split section, a `###` included, stays on its
# page with one line to its new home, so its old anchor still answers there.
SPLIT_OUT = {
    "reference/ledger-kinds": {     # ledger.md, moved whole under Reference since STK-4809, keeps its lines"Training records": "/workspace-management/training-records",
               "Retention": "/workspace-management/retention",
               **{h: f"/workspace-management/retention#{s}" for h, s in (
                   ("See what would go", "see-what-would-go"), ("Remove it", "remove-it"))},
               **{h: f"/workspace-management/keep-export-and-verify#{s}" for h, s in (
                   ("Export", "export"), ("Verify", "verify"), ("Replay", "replay"), ("What it covers", "what-it-covers"))}},
    "reference/rules/keys": {h: f"/workspace-management/key-rotation-and-leaks#{s}" for h, s in (
        ("When a key is due", "when-a-key-is-due"), ("The leak check", "the-leak-check"),
        ("When a key is missing", "when-a-key-is-missing"))},
    "workspace-management/upgrades": {
        "A ledger in Postgres": "/workspace-management/backups-and-restore#a-ledger-in-postgres",
        "Move a ledger into Postgres": "/workspace-management/backups-and-restore#move-a-ledger-into-postgres"},
    # STK-4809: what moved under Reference from a page that stays, the measures' headings read from core/metrics.py
    "workspace-management/how-rules-work": {"The words people use": "/reference/words-and-levers#the-words-people-use"},
    "reference/rules/lifecycle": {h: f"/reference/words-and-levers#{s}" for h, s in (
        ("The control issue", "the-control-issue"), ("Automatic go and automatic ship", "automatic-go-and-automatic-ship"),
        ("Values set from the control issue", "values-set-from-the-control-issue"))},
    "insights/how-reports-are-derived": {"The numbers": "/reference/report-measures#the-numbers",
                                         "Runs a person's word woke": "/reference/report-measures#runs-a-person-s-word-woke",
                                         **{label: "/reference/report-measures#" + re.sub(r"[^a-z0-9]+", "-", label.lower())
                                            .strip("-") for _, label in metrics.MEASURES}},
}


def _headings(md: str) -> list[tuple[int, str]]:
    """A page's `##` and `###` headings, (level, text), in order, outside its code blocks."""
    return [(len(m.group(1)), m.group(2)) for m in re.finditer(r"^(#{2,3}) (.+)$", re.sub(FENCE, "", md), re.M)]


def _built_md(page: str) -> str:
    """A page's Markdown as it is built, the headings its includes write in place (a measure's, `<!-- measure: -->`)."""
    build = _build()
    return build.include_measures(build.source(DOCS / f"{page}.md"))


def _moved_headings(page: str, anchor: str) -> list[str]:
    """The headings of what a split moved onto `page`: the section under `anchor` (its own heading and those under it),
    or the whole page where the section became the page."""
    heads, slug = _headings(_built_md(page)), _build().slug
    if not anchor:
        return [h for _, h in heads]
    at = next(i for i, (_, h) in enumerate(heads) if slug(h) == anchor)
    level, inside = heads[at][0], [heads[at][1]]
    for lv, h in heads[at + 1:]:
        if lv <= level:
            break
        inside.append(h)
    return inside


def test_every_old_address_and_heading_of_workspace_management_answers():
    """Each page that moved whole redirects; each heading of a section split out of a page that stays, a `###`
    included, keeps its anchor on that page with one line to the same heading on its new page."""
    moved = {old: new for old, new, _ in _redirects()}
    assert {old: moved.get(old) for old in WORKSPACE_MOVED} == WORKSPACE_MOVED
    slug = _build().slug
    for page, sections in SPLIT_OUT.items():
        html = (DOCS / f"{page}.html").read_text()
        for heading, to in sections.items():
            line = re.search(rf'<h([23]) id="{slug(heading)}">[^<]+</h\1>\n<p>This part is on its own page now: read '
                             r'<a href="([^"]+)">', html)
            assert line and line.group(2) == to, (page, heading)
        for to in set(sections.values()):                  # every heading the split moved is one of the page's lines
            path, _, anchor = to.lstrip("/").partition("#")
            for heading in _moved_headings(path, anchor):
                assert sections.get(heading) == f"/{path}#{slug(heading)}", (page, heading)


# Reference (STK-4809, design calls 6 and 7): each page read from the code names the module it reads in its opening,
# before its first section, and changes with that code.
REFERENCE_READS = {
    "mand-commands": ("`cli/__init__.py` `VERBS`", "`cli/admin.py` `VERB_SCREENS`"),
    "words-and-levers": ("`core/commands.py`", "`core/control.py`", "`cli/admin.py` `WORD_CONTROLS`", "`people.yml`",
                         "`lifecycle.yml` `words`"),
    "health-findings": ("`core/health.py` `KINDS`", "`core/lines.py` `health_line`", "`cli/overview.py` `ACTIONS`"),
    "ledger-kinds": ("`core/ledger.py` `KINDS`", "`lifecycle.yml`"),
    "report-measures": ("`core/metrics.py` `MEASURES`",),
    "glossary": ("`copy/glossary.md`",),
}


def _reference() -> list[tuple]:
    return next(rows for name, _, rows in DOCS_MAP if name == "Reference")


def test_every_reference_page_is_built_and_each_generated_one_names_the_code_it_reads():
    assert [a for _, a, *_ in _reference() if a not in _addresses()] == []
    for page, named in REFERENCE_READS.items():
        opening = (DOCS / "reference" / f"{page}.md").read_text().split("\n## ", 1)[0]
        assert not [n for n in named if n not in opening], (page, [n for n in named if n not in opening])


def test_the_reference_landing_has_a_card_for_each_page_in_the_maps_order():
    landing = (DOCS / "reference" / "index.md").read_text()
    cards = re.findall(r"^::: card \[([^\]]+)\]\(([a-z/-]+)\.md\)$", landing, re.M)
    assert cards == [(t, a[len("/reference/"):].rstrip("/") + ("/index" if a.endswith("/") else ""))
                     for t, a, *_ in _reference()]


def _rows(page: str, cells: int, before: str | None = None) -> list[tuple[str, ...]]:
    """The rows of a built page's tables with `cells` cells, each cell's text; with `before`, those above that
    heading."""
    import html as h
    body = (DOCS / f"{page}.html").read_text()
    body = body.split(f'id="{before}"', 1)[0] if before else body
    rows = re.findall(r"<tr>" + "<td>(.*?)</td>" * cells + "</tr>", body)
    return [tuple(h.unescape(re.sub(r"<[^>]+>", "", c)) for c in row) for row in rows]


def test_the_commands_page_has_every_verb_in_mand_helps_order_with_its_help_and_its_place():
    """mand commands is cli/__init__.py `HOMES` in its order, each verb's help from `VERBS`, and where the app holds it
    and each of its parts or why it stays in the terminal (cli/admin.py `VERB_SCREENS`), read at build time."""
    from mandately import cli
    from mandately.cli import admin
    rows = _rows("reference/mand-commands", 3, before="what-the-commands-take")
    table = [r for r in rows if r[0].startswith("mand ")]
    assert [r[0] for r in table] == [f"mand {v}" for v in cli.HOMES]
    for (_, does, where), verb in zip(table, cli.HOMES):
        assert verb not in cli.VERBS or does.lower() == " ".join(cli.VERBS[verb].split()).replace("`", "").lower(), verb
        parts = [n for n in admin.VERB_SCREENS if n == verb or n.startswith(f"{verb} ")]
        assert all(n == verb or f"{n[len(verb) + 1:]}:" in where for n in parts), (verb, where)
        assert where and "this page" not in where and "the page" not in where, (verb, where)
    assert ("mand runner", ) == tuple(r[0] for r in table if "Agents > Runner" in r[2])


def test_the_words_page_has_every_word_with_who_may_say_it_and_its_control():
    """Words and levers is cli/admin.py `WORD_CONTROLS` in its order, each with who may say it, as the engine reads it,
    and its control in the app, or why it stays on the board; each command has its own section, and each lever is
    in the control issue's table."""
    import html as h
    from mandately.cli import admin
    from mandately.core import commands
    rows = _rows("reference/words-and-levers", 3, before="the-words-people-use")
    words = [r for r in rows if r[0] in admin.WORD_CONTROLS]
    assert [w for w, *_ in words] == list(admin.WORD_CONTROLS)
    said = dict((w, who) for w, who, _ in words)
    assert said["release"] == "the owner, and anyone under roles.release" and said["project"] == "the owner"
    assert said["hold"].startswith("anyone people.yml names") and "roles.pause" in said["pause until"]
    assert said["adopt"].startswith("the owner") and dict((w, c) for w, _, c in words)["adopt"].startswith("board only")
    page = h.unescape((DOCS / "reference" / "words-and-levers.html").read_text())
    for word in commands.COMMANDS:
        assert f'<h3 id="{_build().slug(word)}"><code>{word}</code></h3>' in page, word
    levers = page.split('id="the-control-issue"', 1)[1]
    for word in admin.WORD_CONTROLS:
        if word not in commands.COMMANDS and word != "adopt":
            assert f"<code>{word}" in levers, word


def test_the_health_findings_page_has_every_kind_with_its_line_and_its_action():
    """Health findings is core/health.py `KINDS` in its order, each with the line cli/dashboards.py writes for its first
    example in tests/findings.py, and what clears it on Overview."""
    from datetime import datetime

    from findings import every_finding
    from mandately.core import health
    rows = [r for r in _rows("reference/health-findings", 3) if r[0] in health.KINDS]
    assert [r[0] for r in rows] == list(health.KINDS)
    first = {}
    for f in every_finding():
        first.setdefault(f.kind, f)
    now = datetime.fromisoformat(_build().EXAMPLE_NOW)
    for kind, line, clears in rows:
        said = " ".join(core_lines.health_line(first[kind], now, 24).split()).replace("|", " or ")
        assert line == said.replace("`", ""), kind                      # a code span reads as its text
        assert clears, kind


def test_the_ledger_kinds_page_has_every_kind_and_the_row_layout_mand_ledger_prints():
    """Ledger kinds is core/ledger.py `KINDS` in its order, each with the states the default pack gives it, and its
    table of a row's keys is cli/report.py `ROW_KEYS`, in order: the layout `mand ledger --kind` keeps across
    versions."""
    from mandately.cli import report
    from mandately.core import ledger
    rows = _rows("reference/ledger-kinds", 3)
    kinds = [r for r in rows if r[0] in ledger.KINDS]
    assert [k for k, *_ in kinds] == list(ledger.KINDS)
    assert dict((k, s) for k, s, _ in kinds)["land"].startswith("open, reviewed")
    text = (DOCS / "reference" / "ledger-kinds.md").read_text()
    layout = text.split("\n## Rows of one kind\n", 1)[1].split("\n## ", 1)[0].split("| key | what it holds |", 1)[1]
    assert re.findall(r"^\| `([a-z]+)` \|", layout, re.M) == list(report.ROW_KEYS)


def _place(view: str) -> str:
    return _build().place(view)


def test_each_rules_file_has_its_page_opening_with_change_it_in_the_app_then_its_settings_then_the_default():
    """Reference > Rules files (the DocsRules board, UI31): each rules file cli/admin.py `RULES_DOCS` gives a page under
    /reference/rules/ is titled by its file, opens with "Change it in the app" naming each screen that holds its keys
    (cli/settings.py `placed`), or Settings > Files when none does, then its settings, then the default, the default
    pack's file itself where the pack has one; and the folder's page lists each, so the menu does."""
    from mandately.cli import admin, settings
    pack = ROOT / "src" / "mandately" / "packs" / "default"
    files = [f for f, url in admin.RULES_DOCS.items() if url.startswith("/reference/rules/")]
    assert len(files) == 16 and all(admin.RULES_DOCS[f] == f"/reference/rules/{f[:-len('.yml')]}" for f in files)
    index = (DOCS / "reference" / "rules" / "index.md").read_text()
    assert re.findall(r"^\| \[`([a-z]+\.yml)`\]\(([a-z]+)\.md\) \|", index, re.M) == [(f, f[:-4]) for f in files]
    for file in files:
        text = (DOCS / "reference" / "rules" / f"{file[:-4]}.md").read_text()
        assert text.startswith(f"# {file}\n"), file
        heads = [h for lv, h in _headings(text) if lv == 2]
        assert heads[0] == "Change it in the app", (file, heads[:3])
        before = "Settings" if "Settings" in heads else "Change it in the app"
        assert heads.index("The default") > heads.index(before), file
        change = text.split("\n## Change it in the app\n", 1)[1].split("\n## ", 1)[0]
        where = settings.placed(file)
        wants = {_place(x["place"]) for x in where["held"]} or {"Settings > Files"}
        assert not [w for w in wants if w not in " ".join(change.split())], (file, wants)
        default = text.split("\n## The default\n", 1)[1].split("\n## ", 1)[0]
        assert ((pack / file).is_file()) == (f"<!-- pack: {file} -->" in default), file


# The pages of today that moved under Reference (STK-4809): each old address answers at its new one. install.md's last
# parts went to mand commands and Turn your rules on, so its address answers at Getting started.
REFERENCE_MOVED = {"/install": "/getting-started/", "/ledger": "/reference/ledger-kinds",
                   "/research": "/reference/research", "/concepts/": "/reference/glossary",
                   **{f"/concepts/{c}": f"/reference/glossary#{c}"
                      for c in ("mandate", "ledger", "constitution", "pack")},
                   **{f"/rules/{f}": f"/reference/rules/{f}" for f in (
                       "classes", "lifecycle", "connections", "prices", "zones", "keys", "playbooks", "heals")}}


def test_every_old_address_and_heading_of_reference_answers():
    """Each page that moved under Reference redirects; the versions table left Upgrades with one line to the Changelog,
    so its heading still answers there."""
    moved = {old: new for old, new, _ in _redirects()}
    assert {old: moved.get(old) for old in REFERENCE_MOVED} == REFERENCE_MOVED
    upgrades = (DOCS / "workspace-management" / "upgrades.html").read_text()
    assert re.search(r'<h2 id="what-changes-in-each-version">[^<]+</h2>\n<p>This part is on its own page now: read '
                     r'<a href="/reference/changelog">', upgrades)


def test_no_page_shows_a_fence_as_text():
    """A code fence the reader missed reads as ``<code>bash ...</code>`` in a paragraph (/agents had 2, STK-2623)."""
    for name in PAGES:
        assert "``<code>" not in (DOCS / f"{name}.html").read_text(), name


# The concepts the docs owe a page each (STK-2623, its consent's `copy:` line), in the glossary's words, each with its
# address: a page of its section (STK-4801: Intake's three; STK-4803: the runner and the person runner, under Work and
# ships, whose pages say the word in bold first), or its section of Reference > Glossary (STK-4809: the four whose
# pages were under concepts/).
CONCEPTS = {"mandate": "/reference/glossary#mandate", "ledger": "/reference/glossary#ledger", "ask": "/intake/asks",
            "impact class": "/intake/impact-classes", "constitution": "/reference/glossary#constitution",
            "consent": "/intake/consent", "runner": "/work-and-ships/builders-and-the-runner",
            "person runner": "/work-and-ships/steps-for-a-person", "pack": "/reference/glossary#pack"}


def test_every_concept_has_its_page_in_the_menu():
    """Each concept's page is in the menu, titled by the term (or its plural, as the map's title says it), or its
    section of the glossary is headed by it; the glossary's "How they fit together" links each, and lists the term."""
    import posixpath
    terms = {t.lower() for t, _ in _build().glossary()}
    listed = {href for _, links in _build().NAV for _, href in links}
    glossary = (DOCS / "reference" / "glossary.md").read_text()
    fit = glossary.split("\n## How they fit together\n", 1)[1].split("\n## ", 1)[0]
    for term, address in CONCEPTS.items():
        path, _, anchor = address.partition("#")
        text = _page_of(path).read_text()
        if anchor:
            named = f"\n## {term.capitalize()}\n" in text and _build().slug(term) == anchor
        else:
            title = text.split("\n", 1)[0]
            named = title.startswith(f"# {term.capitalize()}") or f"**{term}**" in text.split("\n\n")[1]
        assert named, (term, address)  # "# Asks" names "ask"; Builders and the runner says **runner** first
        link = (f"#{anchor}" if path == "/reference/glossary"
                else posixpath.relpath(path.lstrip("/"), "reference") + ".md")
        assert path in listed and f"]({link})" in fit, term
        assert term in terms, term                      # a term the glossary renames needs its page renamed too


def test_the_glossary_is_the_copy_glossarys_first_two_columns_and_never_its_third():
    """Reference > Glossary renders copy/glossary.md's terms and meanings at build time (`<!-- glossary -->`), each
    term once in its order; the words never to use (its third column) are the copy lint's, and no row of them is
    published."""
    import html as h
    page = h.unescape((DOCS / "reference" / "glossary.html").read_text())
    rows = re.findall(r"<tr><td><strong>(.*?)</strong></td><td>(.*?)</td></tr>", page)
    assert [term for term, _ in rows] == [term for term, _ in _build().glossary()] and len(rows) > 40
    nots = [line.strip().strip("|").split("|")[2].strip() for line in (ROOT / "copy" / "glossary.md").read_text()
            .splitlines() if line.startswith("| ") and not line.startswith("| Term")]
    assert "MandatelyAI" in nots[0] and not [n for n in nots if n and n in page], [n for n in nots if n and n in page]


def test_the_connection_guide_is_the_adapters_readme():
    """The guide renders src/mandately/adapters/README.md when the docs are built, so the two never differ."""
    readme = (ROOT / "src" / "mandately" / "adapters" / "README.md").read_text()
    guide = DOCS / "integrations" / "write-a-connection"
    assert "<!-- include: src/mandately/adapters/README.md -->" in guide.with_suffix(".md").read_text()
    page = guide.with_suffix(".html").read_text()
    for heading in re.findall(r"^#{2,3} (.+)$", readme, re.M):
        assert f">{_build().inline(heading)}</h" in page, heading
    assert page.count("<pre>") == readme.count("```") // 2           # every code block, inside a list item too


REPORTS = DOCS / "reference"    # Report measures: the numbers, under Reference since STK-4809 (How reports are derived
#                                 keeps the rest, under Insights)


def test_the_reports_page_explains_every_number_in_the_order_a_report_shows_it():
    """Each number of `mand report` has its section on Report measures, under the label core.metrics gives it, and the
    headline's are marked; Delivery, on How reports are derived, names DORA's measures as the report does
    (common.DELIVERY)."""
    import html
    text = (REPORTS / "report-measures.md").read_text()
    page = (REPORTS / "report-measures.html").read_text()
    assert re.findall(r"^<!-- measure: ([a-z_]+) -->$", text, re.M) == [k for k, _ in metrics.MEASURES]
    for key, label in metrics.MEASURES:
        assert f">{html.escape(label)}</h3>" in page, label
        assert re.search(rf'#{_build().slug(label)}">{re.escape(html.escape(label))}</a></td><td>'
                         rf'{"yes" if key in metrics.HEADLINE else "no"}</td>', page), label
    derived = (DOCS / "insights" / "how-reports-are-derived.md").read_text()
    for key, label, _ in common.DELIVERY:
        assert f"### {label}" in derived or key in dict(metrics.MEASURES), label


def test_the_reports_page_defines_each_outcome_line_once_in_the_order_a_report_shows_it():
    """Each line of core.outcomes has its section under "By the outcome layer's rules", under the label the report
    prints, in LINES order, and nowhere else on the page (STK-2764)."""
    import html
    from mandately.core import outcomes
    text = (DOCS / "insights" / "how-reports-are-derived.md").read_text()
    page = (DOCS / "insights" / "how-reports-are-derived.html").read_text()
    section = text.split("\n## By the outcome layer's rules\n", 1)[1].split("\n## ", 1)[0]
    assert re.findall(r"^### (.+)$", section, re.M) == [label for _, label in outcomes.LINES]
    for _, label in outcomes.LINES:
        assert text.count(f"### {label}\n") == 1, label
        assert f">{html.escape(label, quote=False)}</h3>" in page, label


# The definitions docs/reference/report-measures.md and docs/insights/how-reports-are-derived.md were written from:
# core/metrics.py's own words for each number. When this fails, a definition changed. Say the same on those pages, then
# pin the new digest here.
DEFINITIONS = "614ad74d84c8"


def test_the_reports_page_was_written_from_the_definitions_as_they_stand():
    import hashlib
    from mandately.core import metrics
    words = "\n".join(f.__doc__ or "" for f in (metrics, metrics.flow, metrics.dora, metrics.verdicts,
                                              metrics.escapes, metrics.learning, metrics.scripts,
                                              metrics.phases))
    assert hashlib.sha256(words.encode()).hexdigest()[:12] == DEFINITIONS, \
        "core.metrics' definitions changed: say the same on docs/reference/report-measures.md and " \
        "docs/insights/how-reports-are-derived.md, then pin the new digest in this test"


# The standards mapping (STK-2972): each pack's standards.yml, checked and written out as legal/standards.md by
# scripts/standards.py. All of it is private until the lawyer's read (STK-3020), so each test reads it through
# private() and skips in the published tree.
DRAFT_ID = re.compile(r"Art\. \d+(?:\(\d+\))?(?:\([a-z]\))?|A\.\d+(?:\.\d+)*|(?:GOVERN|MAP|MEASURE|MANAGE) \d+\.\d+|CC\d\.\d")


def _standards():
    import importlib.util
    spec = importlib.util.spec_from_file_location("standards", private(ROOT / "scripts/standards.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_pack_has_a_standards_mapping_and_none_of_it_is_published():
    std = _standards()
    packs = {p.name for p in std.PACKS.iterdir() if (p / "people.yml").is_file() or (p / "pack.yml").is_file()}
    assert set(std.packs()) == packs == {"default", "solo", "team", "regulated"}     # no team's own rules (STK-3325)
    assert all(std._doc(n).get("over") == "default" for n in ("solo", "team", "regulated"))
    excluded = private(ROOT / ".publish-exclude").read_text().splitlines()
    assert {"src/mandately/packs/*/standards.yml", "scripts/standards.py", "legal/"} <= set(excluded)


def test_every_row_names_an_existing_rules_key_or_gap_and_carries_its_source():
    std = _standards()
    for name in std.packs():
        assert std.problems(name) == [], name
        rows = std.mapping(name)
        assert {s for s, _, _ in rows} == set(std.STANDARDS)
        assert all(r["source"] in std.SOURCES and (r["rules"] == std.GAP or r["rules"]) for _, r, _ in rows)


def test_a_removed_rules_key_or_a_row_without_rules_fails_the_mapping(tmp_path, monkeypatch):
    import shutil

    import yaml

    from mandately.cli import init
    from mandately.core import schema
    from mandately.core import standards as core_standards
    std = _standards()
    packs = tmp_path / "packs"
    shutil.copytree(std.PACKS, packs)
    monkeypatch.setattr(std, "PACKS", packs)
    monkeypatch.setattr(core_standards, "PACKS", packs)                     # the loader reads the copy's mappings
    monkeypatch.setattr(init.resources, "files", lambda pkg: tmp_path)        # the starter packs read the copy too
    default = packs / "default"
    for held in sorted(packs.glob("*/schedule.yml")):
        schedule = yaml.safe_load(held.read_text())
        del schedule["jobs"]["retention"]
        held.write_text(yaml.safe_dump(schedule))
    classes = (default / "classes.yml").read_text()
    (default / "classes.yml").write_text(classes.replace("start: alone, merge: alone,", "start: alone,", 1))
    for name in std.packs():
        assert f"packs/{name}/standards.yml: eu_ai_act Art. 26(6): schedule.yml has no key jobs.retention" in \
            std.problems(name)
    assert "packs/default/standards.yml: soc2 CC8.1: classes.yml has no key classes.D.merge" in std.problems("default")
    assert not [p for p in std.problems("regulated") if "classes.D.merge" in p]  # its own CC8.1 names its own D

    solo = yaml.safe_load((packs / "solo/standards.yml").read_text())
    solo["rows"]["iso_42001"] = []                    # the default's A.6.2.5 names B and C ships, which solo drops
    solo["rows"]["eu_ai_act"][0]["note"] = "It meets the Act."
    solo["rows"]["nist_ai_rmf"] = [schema.plain(std._rows(std._doc("default"))[("nist_ai_rmf", "GOVERN 2")])]
    (packs / "solo/standards.yml").write_text(yaml.safe_dump(solo, sort_keys=False))
    found = std.problems("solo")
    for want in ("packs/solo/standards.yml: iso_42001 A.6.2.5: classes.yml has no key classes.B.ship",
                 "packs/solo/standards.yml: eu_ai_act Art. 9(1): `note` says 'meets'",
                 "packs/solo/standards.yml: nist_ai_rmf GOVERN 2: the same as the default pack's row: drop it"):
        assert any(p.startswith(want) for p in found), (want, found)
    solo["rows"]["soc2"][0]["rules"] = None           # a shape the schema refuses: the loader's words, and only them
    (packs / "solo/standards.yml").write_text(yaml.safe_dump(solo, sort_keys=False))
    assert std.problems("solo") == ["packs/solo/standards.yml: rows.soc2[0]: missing `rules`"]


def test_a_starter_pack_restates_only_the_rows_its_changes_move():
    std = _standards()
    rows = {n: {(s, r["id"]): (r, own) for s, r, own in std.mapping(n)} for n in std.packs()}
    mine, base = rows["regulated"][("soc2", "CC8.1")], rows["default"][("soc2", "CC8.1")][0]
    assert mine[1] and mine[0] != base and "classes.D.merge" in mine[0]["rules"]["classes.yml"]
    for name in ("solo", "team", "regulated"):
        assert rows[name].keys() == rows["default"].keys()
        assert 0 < sum(own for _, own in rows[name].values()) < 15, name


def test_the_drafts_rows_and_its_to_check_marks_are_kept():
    """The draft fills every row Microsoft's toolkit lacks, and its "to check" marks stay on their rows."""
    std = _standards()
    rows = {r["id"]: r for _, r, _ in std.mapping("default")}
    table = private(ROOT / "legal/standards-mapping.md").read_text().split("## The mapping", 1)[1].split("\n## ", 1)[0]
    seen = 0
    for line in [ln for ln in table.splitlines() if ln.startswith("| ") and "---" not in ln][1:]:
        for cell in line.strip("|").split("|")[2:]:
            for part in cell.split(";"):
                for i in DRAFT_ID.findall(part):
                    row = rows.get(i) or next((r for k, r in rows.items() if k.startswith(i + "(")), None)
                    assert row is not None, i
                    assert row.get("to_check") or not part.strip().endswith("to check"), i
                    seen += 1
    assert seen > 40


# Microsoft's obligation IDs at fa310ff (docs/compliance/): the EU AI Act checklist's coverage matrix and the articles
# it lists as not covered, the SOC 2 criteria and the NIST AI RMF categories. Art. 62 is the proposal's number for
# serious incident reporting; the published Act's Art. 73 is the draft's row.
MICROSOFT = {
    "eu_ai_act": "4 6(1) 6(2) 6(3) 9(1) 10 11 12(1) 13(1) 13(3) 14(1) 14(4)(d) 14(4)(e) 15(1) 15(4) 15(5) 17 19(1) 25 "
                 "26(2) 26(6) 27 43 49 50(1) 50(2) 72",
    "soc2": "CC1.1 CC1.4 CC5.1 CC5.2 CC6.1 CC6.2 CC6.3 CC6.6 CC6.7 CC6.8 CC7.1 CC7.2 CC7.3 CC7.4 CC8.1 CC9.1 CC9.2 A1.1 "
            "A1.2 A1.3 PI1.1 PI1.2 PI1.3 PI1.4 PI1.5 C1.1 C1.2 C1.3 P1 P2 P3 P4 P5 P6 P7 P8",
    "nist_ai_rmf": "GOVERN_1 GOVERN_2 GOVERN_3 GOVERN_4 GOVERN_5 GOVERN_6 MAP_1 MAP_2 MAP_3 MAP_4 MAP_5 MEASURE_1 "
                   "MEASURE_2 MEASURE_3 MEASURE_4 MANAGE_1 MANAGE_2 MANAGE_3 MANAGE_4",
}


def test_every_obligation_microsofts_toolkit_lists_is_a_row_from_it():
    std = _standards()
    for name in ("default",):
        rows = {(s, r["id"]): r for s, r, _ in std.mapping(name)}
        for s, ids in MICROSOFT.items():
            for i in ids.split():
                i = f"Art. {i}" if s == "eu_ai_act" else i.replace("_", " ")
                assert rows.get((s, i), {}).get("source") == "microsoft", (name, s, i)


def test_the_standards_page_is_generated_from_the_mappings_as_they_stand():
    std = _standards()
    assert private(std.PAGE).read_text() == std.render(), "run python3 scripts/standards.py"


def test_the_standards_words_have_no_dash_and_no_banned_word():
    """scripts/copy_lint.py reads no legal/ and no src/: the page and the mappings are held to copy/ here."""
    std = _standards()
    banned = [w.strip() for w in (ROOT / "copy/banned.txt").read_text().splitlines() if w.strip() and not w.startswith("#")]
    texts = [std.render()] + [f"{r['title']} {r['note']}" for n in std.packs() for _, r, _ in std.mapping(n)]
    for text in texts:
        assert "—" not in text and "–" not in text and " - " not in text, text
        assert not [w for w in banned if re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", text, re.I)], text
        assert not re.search(r"\b(?:do|does|is|are|can|will|was)n't\b", text), text


def _fences(text: str, title: str) -> list[str]:
    """The code blocks of a page whose label matches `title`, a pattern: each one's lines, as written."""
    return re.findall(rf'^```[a-z]* title="{title}"\n(.*?)\n```$', text, re.S | re.M)


def test_every_example_from_the_default_pack_is_the_packs_own():
    """A block labelled `the default <file>` quotes the default pack's file: its lines run unchanged and in order in
    the file, so an example never drifts from what a team gets (STK-2765)."""
    pack = ROOT / "src" / "mandately" / "packs" / "default"
    seen = 0
    build = _build()
    for name in PAGES:
        text = build.source(DOCS / f"{name}.md")            # with each screen's part in place (STK-3927)
        for file in set(re.findall(r'^```yaml title="the default ([a-z]+\.yml)"$', text, re.M)):
            source = (pack / file).read_text()
            for block in _fences(text, re.escape(f"the default {file}")):
                seen += 1
                assert f"\n{block}\n" in f"\n{source}", (name, file, block.splitlines()[0])
    assert seen >= 4


def test_the_checks_page_shows_the_ask_a_failed_check_posts():
    """The ask on /planning/three-checks is the one the checks post, with the default pack, when a build waits on a
    ship: only the rule's version may differ, as it moves with the pack (STK-2765)."""
    import shutil
    import tempfile
    from mandately.core import policy
    from mandately.core.ledger import SQLiteLedger
    from test_checks import ANN, PACKS, Board, request, run
    d = Path(tempfile.mkdtemp()) / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-planner]\n")
    b, led = Board(), SQLiteLedger()
    request(b, "WX-12", metadata={"playbook": "rollout"})        # a ship, by the default pack's `ship` mark
    request(b, "WX-14", metadata={"after": "WX-12"})
    run(policy.load(d), led, b, 1, first=True)
    ((ref, posted, _),) = b.posted
    (shown,) = _fences((DOCS / "planning" / "three-checks.md").read_text(), "the ask on WX-14")
    version = re.compile(r"@[0-9a-f]+\)")
    assert ref == "WX-14" and version.sub("@)", shown) == version.sub("@)", posted)


def test_the_shift_page_shows_the_lines_the_shift_posts(rules):
    """The lines on /work-and-ships/the-shift are the ones a sev 1 posts on the control issue as it raises and ends the
    shift, with the default pack (STK-2765)."""
    from mandately.core import policy, roles
    from mandately.core.ledger import SQLiteLedger
    from test_shift import board, firing, pass_, steps
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    src.now = []
    for _ in range(3):
        pass_(pol, reg, b, led, src)
    lines = [reason for _, reason in steps(led)]
    page = (DOCS / "work-and-ships" / "the-shift.md").read_text()
    shown = re.findall(r"^\| (.+?) \| .+ \|$", page.split("::: says", 1)[1].split(":::", 1)[0], re.M)[1:]
    assert len(lines) == 2 and shown == lines


# The parity table (STK-4810; STK-3670 design calls 4 and 5; the charter's rule for outcome 4, 15_app_docs_site_project.md):
# every page of the docs at mandately main PARITY_BASE (47 pages, the plan's list) and each of its `##` headings (304),
# at its new home. A row is (the old heading, its home, and, only where the heading reads differently there, its words
# now); a home is `/page#anchor`, or `/page` for a heading that became a page's title. Where a heading is on two pages
# (a split leaves the settings on the rules page, a landing's card names it), the home is the page the old address
# redirects to when it still holds the words there (not a "This part is on its own page now" line), else the page whose
# title it is, else the page of its level; a page that keeps a heading twice (lifecycle's Changes) takes the `##` one.
# The 13 headings no page says the same way were read by hand, the old section against the new one: the words table
# renamed them (release to version, the page to the app, a count typed to none, STK-4799) or a split joined two. Read
# from git by the base's list (`-k parity`); nothing retires here, outcome 6 (STK-3672) reads this table before it
# removes an address.
PARITY_BASE = "e075f219d4a767b9a08570af9f46d07e85fa6061"
PARITY = {
    "/404": [
    ],
    "/admin": [
        ("Open the page", "/workspace-management/the-app#open-the-app", "Open the app"),
        ("From your machine, pointed at your stack", "/workspace-management/the-app#from-your-machine-pointed-at-your-stack"),
        ("On your stack", "/workspace-management/the-app#on-your-stack"),
        ("The app", "/workspace-management/the-app"),
        ("The flows", "/workspace-management/the-app#the-flows"),
        ("Company, roles and zones", "/workspace-management/the-app#company-roles-and-zones"),
        ("The draft", "/workspace-management/the-app#a-change-and-where-it-goes", "A change, and where it goes"),
        ("What it does and does not do", "/workspace-management/the-app#what-it-does-and-does-not-do"),
    ],
    "/agents": [
        ("Three layers", "/agents-and-automation/agents-as-files#three-layers"),
        ("Add Mandately's tools to Multica", "/agents-and-automation/mandatelys-tools#add-mandately-s-tools-to-multica"),
        ("The 11 tools", "/agents-and-automation/mandatelys-tools#the-tools", "The tools"),
        ("Skills and docs come in through one door", "/agents-and-automation/skills#skills-and-docs-come-in-through-one-door"),
        ("How an ask closes", "/intake/asks#how-an-ask-closes"),
        ("When a person speaks on an issue", "/agents-and-automation/the-wake-hook-and-the-brief#when-a-person-speaks-on-an-issue"),
        ("The Planner's draft", "/intake/write-a-request#the-planner-s-draft"),
        ("New work, filed with its consent", "/intake/write-a-request#new-work-an-agent-files", "New work an agent files"),
        ("How a plan becomes work", "/planning/plans-and-items#the-plan-and-its-items", "The plan and its items"),
        ("The runner takes jobs within your rules", "/work-and-ships/builders-and-the-runner#the-runner-takes-jobs-within-your-rules"),
        ("Your agents' definitions", "/agents-and-automation/agents-as-files#your-agents-definitions"),
        ("Your team's skills", "/agents-and-automation/skills#your-team-s-skills"),
        ("Sessions people start by hand", "/agents-and-automation/the-wake-hook-and-the-brief#sessions-people-start-by-hand"),
    ],
    "/checks": [
        ("Every item serves the outcome", "/planning/three-checks#every-item-serves-the-outcome"),
        ("Every outcome item has a live path", "/planning/three-checks#every-outcome-item-has-a-live-path"),
        ("Building waits only on building", "/planning/three-checks#building-waits-only-on-building"),
        ("What you see when one fails", "/planning/three-checks#what-you-see-when-one-fails"),
        ("Read more", "/planning/three-checks#read-more"),
    ],
    "/concepts/ask": [
        ("When Mandately asks", "/intake/asks#when-mandately-asks"),
        ("Its shape", "/intake/asks#its-shape"),
        ("Other asks", "/intake/asks#other-asks"),
        ("How an ask closes", "/intake/asks#how-an-ask-closes"),
        ("Your board's Inbox", "/intake/asks#your-board-s-inbox"),
        ("Fewer asks over time", "/intake/asks#fewer-asks-over-time"),
        ("Read more", "/intake/asks#read-more"),
    ],
    "/concepts/consent": [
        ("Where it is written", "/intake/consent#where-it-is-written"),
        ("Widen it with a reply", "/intake/consent#widen-it-with-a-reply"),
        ("The lines", "/intake/consent#the-lines"),
        ("Consent at release", "/intake/consent#consent-at-release"),
        ("What checks it", "/intake/consent#what-checks-it"),
        ("Read more", "/intake/consent#read-more"),
    ],
    "/concepts/constitution": [
        ("In Mandately today", "/reference/glossary#in-mandately-today"),
        ("Who may change it", "/reference/glossary#who-may-change-it"),
        ("Read more", "/reference/glossary#read-more-3"),
    ],
    "/concepts/impact-class": [
        ("The 5 classes", "/intake/impact-classes#the-5-classes"),
        ("How work gets its class", "/intake/impact-classes#how-work-gets-its-class"),
        ("What it changes", "/intake/impact-classes#what-it-changes"),
        ("Read more", "/intake/impact-classes#read-more"),
    ],
    "/concepts/": [
        ("How they fit together", "/reference/glossary#how-they-fit-together"),
    ],
    "/concepts/ledger": [
        ("What it holds", "/reference/glossary#what-it-holds"),
        ("Where it lives", "/reference/glossary#where-it-lives-2"),
        ("What reads it", "/reference/glossary#what-reads-it"),
        ("What it does not prove", "/reference/glossary#what-it-does-not-prove"),
        ("Read more", "/reference/glossary#read-more-2"),
    ],
    "/concepts/mandate": [
        ("Where it lives", "/reference/glossary#where-it-lives"),
        ("What it decides", "/reference/glossary#what-it-decides"),
        ("The watch week and rules on", "/reference/glossary#the-watch-week-and-rules-on"),
        ("Read more", "/reference/glossary#read-more"),
    ],
    "/concepts/pack": [
        ("The default pack", "/reference/glossary#the-default-pack"),
        ("How a pack becomes your rules", "/reference/glossary#how-a-pack-becomes-your-rules"),
        ("Read more", "/reference/glossary#read-more-4"),
    ],
    "/concepts/person-runner": [
        ("Where steps come from", "/work-and-ships/steps-for-a-person#where-steps-come-from"),
        ("How a person works through them", "/work-and-ships/steps-for-a-person#how-a-person-works-through-them"),
        ("Why it refuses an edited step", "/work-and-ships/steps-for-a-person#why-it-refuses-an-edited-step-or-a-broken-command", "Why it refuses an edited step, or a broken command"),
        ("Read more", "/work-and-ships/steps-for-a-person#read-more"),
    ],
    "/concepts/runner": [
        ("What it does today", "/work-and-ships/builders-and-the-runner#the-runner-takes-jobs-within-your-rules", "The runner takes jobs within your rules"),
        ("Your keys stay with the runner", "/work-and-ships/builders-and-the-runner#your-keys-stay-with-the-runner"),
        ("Work from agents that may not push", "/work-and-ships/landing#work-from-agents-that-may-not-push"),
        ("Run it", "/work-and-ships/builders-and-the-runner#run-it"),
        ("Agents the board starts", "/work-and-ships/builders-and-the-runner#agents-the-board-starts"),
        ("Read more", "/work-and-ships/builders-and-the-runner#read-more"),
    ],
    "/": [
        ("Start here", "/#four-ways-in", "Four ways in"),
        ("The words we use", "/reference/glossary#the-words", "The words"),
        ("How work runs", "/getting-started/what-mandately-is#how-work-runs"),
        ("The commands", "/#the-commands"),
        ("Your rules", "/#your-rules"),
        ("The source", "/#the-source"),
    ],
    "/install": [
        ("Pick your path", "/getting-started/what-mandately-is#pick-your-path"),
        ("Start from nothing", "/getting-started/start-from-nothing"),
        ("Before you start", "/getting-started/on-a-multica-you-run#before-you-start"),
        ("Set up", "/getting-started/on-a-multica-you-run#set-up"),
        ("Check the setup", "/getting-started/on-a-multica-you-run#check-the-setup"),
        ("Pick a pack", "/getting-started/on-a-multica-you-run#pick-a-pack"),
        ("Guides for your agents", "/getting-started/your-teams-machines#guides-for-your-agents"),
        ("Keep the watch running", "/getting-started/turn-your-rules-on#keep-the-watch-running"),
        ("Your team's machines", "/getting-started/your-teams-machines"),
        ("What the commands take", "/reference/mand-commands#what-the-commands-take"),
        ("What a report shows", "/getting-started/your-first-week#what-a-report-shows"),
        ("Run it on a server", "/getting-started/turn-your-rules-on#run-it-on-a-server"),
        ("Where things live", "/workspace-management/security#where-things-live"),
        ("Change a rule", "/workspace-management/how-rules-work#change-a-rule"),
        ("Try it first", "/getting-started/your-first-week#try-it-first"),
        ("If Mandately says", "/getting-started/start-from-nothing#if-mandately-says"),
        ("Update", "/workspace-management/upgrades#install-the-new-version", "Install the new version"),
        ("Remove it", "/getting-started/remove-it"),
    ],
    "/interoperate": [
        ("The ledger in Microsoft's format", "/integrations/other-tools-formats#the-ledger-in-microsoft-s-format"),
        ("A tool call that waits for a person", "/integrations/other-tools-formats#a-tool-call-that-waits-for-a-person"),
    ],
    "/ledger": [
        ("Spend, incidents and keys", "/reference/ledger-kinds#spend-incidents-and-keys"),
        ("Rows of one kind", "/reference/ledger-kinds#rows-of-one-kind"),
        ("A red main", "/reference/ledger-kinds#a-red-main"),
        ("Findings", "/reference/ledger-kinds#findings"),
        ("Paid steps", "/reference/ledger-kinds#paid-steps"),
        ("The Steward's canary", "/reference/ledger-kinds#the-steward-s-canary"),
        ("Seats", "/reference/ledger-kinds#seats"),
        ("Adoption", "/reference/ledger-kinds#adoption"),
        ("Reruns", "/reference/ledger-kinds#reruns"),
        ("Rule proposals", "/reference/ledger-kinds#rule-proposals"),
        ("Training records", "/workspace-management/training-records"),
        ("People's time", "/reference/ledger-kinds#people-s-time"),
        ("One issue's trail", "/reference/ledger-kinds#one-issue-s-trail"),
        ("The read tables", "/reference/ledger-kinds#the-read-tables"),
        ("What each pass keeps", "/reference/ledger-kinds#what-each-pass-keeps"),
        ("Retention", "/workspace-management/retention"),
        ("Export", "/workspace-management/keep-export-and-verify#export"),
        ("Verify", "/workspace-management/keep-export-and-verify#verify"),
        ("Replay", "/workspace-management/keep-export-and-verify#replay"),
        ("What it covers", "/workspace-management/keep-export-and-verify#what-it-covers"),
    ],
    "/playbooks": [
        ("What a playbook fixes", "/planning/playbooks#what-a-playbook-fixes"),
        ("The 5 playbooks", "/planning/playbooks#the-5-playbooks"),
        ("Kinds of work", "/planning/playbooks#kinds-of-work"),
        ("What Mandately does with them today", "/planning/playbooks#what-mandately-does-with-them-today"),
        ("Change a playbook", "/planning/playbooks#change-a-playbook"),
        ("Read more", "/planning/playbooks#read-more"),
    ],
    "/reports": [
        ("Where the numbers come from", "/insights/read-your-weekly-report#where-the-numbers-come-from"),
        ("The numbers", "/reference/report-measures#the-numbers"),
        ("Flow", "/insights/how-reports-are-derived#flow"),
        ("Delivery", "/insights/how-reports-are-derived#delivery"),
        ("What the rules said", "/insights/how-reports-are-derived#what-the-rules-said"),
        ("Training records", "/insights/how-reports-are-derived#training-records"),
        ("Changes that came back", "/insights/how-reports-are-derived#changes-that-came-back"),
        ("Learning", "/insights/how-reports-are-derived#learning"),
        ("Scripts and agents", "/insights/how-reports-are-derived#scripts-and-agents"),
        ("One slice of the work", "/insights/how-reports-are-derived#one-slice-of-the-work"),
        ("By playbook phase", "/insights/how-reports-are-derived#by-playbook-phase"),
        ("By project stage", "/insights/how-reports-are-derived#by-project-stage"),
        ("By agent", "/insights/how-reports-are-derived#by-agent"),
        ("By the outcome layer's rules", "/insights/how-reports-are-derived#by-the-outcome-layer-s-rules"),
        ("Read more", "/insights/how-reports-are-derived#read-more"),
    ],
    "/research": [
        ("The measures", "/reference/research#the-measures"),
        ("How decisions are delegated", "/reference/research#how-decisions-are-delegated"),
        ("What the design was read against", "/reference/research#what-the-design-was-read-against"),
        ("Other tools' formats", "/reference/research#other-tools-formats"),
    ],
    "/roles/builder": [
        ("The default", "/agents-and-automation/roles/builder#the-default"),
        ("What it may do", "/agents-and-automation/roles/builder#what-it-may-do"),
        ("Change it", "/agents-and-automation/roles/builder#change-it"),
    ],
    "/roles/chief-of-staff": [
        ("The default", "/agents-and-automation/roles/chief-of-staff#the-default"),
        ("What it may do", "/agents-and-automation/roles/chief-of-staff#what-it-may-do"),
        ("What intake checks", "/agents-and-automation/roles/chief-of-staff#what-intake-checks"),
        ("Change it", "/agents-and-automation/roles/chief-of-staff#change-it"),
    ],
    "/roles/conductor": [
        ("The default", "/agents-and-automation/roles/conductor#the-default"),
        ("What it may do", "/agents-and-automation/roles/conductor#what-it-may-do"),
        ("When it reviews first", "/agents-and-automation/roles/conductor#when-it-reviews-first"),
        ("Who gives the work to agents", "/agents-and-automation/roles/conductor#who-gives-the-work-to-agents"),
        ("Change it", "/agents-and-automation/roles/conductor#change-it"),
    ],
    "/roles/doctor": [
        ("The default", "/agents-and-automation/roles/doctor#the-default"),
        ("What starts its work", "/agents-and-automation/roles/doctor#what-starts-its-work"),
        ("How it sorts a finding", "/agents-and-automation/roles/doctor#how-it-sorts-a-finding"),
        ("What it may do", "/agents-and-automation/roles/doctor#what-it-may-do"),
        ("Name your doctor", "/agents-and-automation/roles/doctor#name-your-doctor"),
    ],
    "/roles/": [
        ("The default roles", "/agents-and-automation/roles/#the-default-roles"),
        ("A role's file", "/agents-and-automation/roles/#a-role-s-file"),
        ("What a role may do", "/agents-and-automation/roles/#what-a-role-may-do"),
        ("What every register keeps", "/agents-and-automation/roles/#what-every-register-keeps"),
        ("Capacity", "/agents-and-automation/roles/#capacity"),
        ("Change a role", "/agents-and-automation/roles/#change-a-role"),
    ],
    "/roles/integrator": [
        ("The default", "/agents-and-automation/roles/integrator#the-default"),
        ("What is code, and what the agent does", "/work-and-ships/landing#what-is-code-and-what-the-agent-does"),
        ("A required check that is red", "/work-and-ships/landing#a-required-check-that-is-red"),
        ("When main is red", "/work-and-ships/landing#when-main-is-red"),
        ("Changes that land together", "/work-and-ships/landing#changes-that-land-together"),
        ("Work from agents that may not push", "/work-and-ships/landing#work-from-agents-that-may-not-push"),
        ("What it may do", "/agents-and-automation/roles/integrator#what-it-may-do"),
        ("Change it", "/agents-and-automation/roles/integrator#change-it"),
    ],
    "/roles/merge-check": [
        ("The default", "/agents-and-automation/roles/merge-check#the-default"),
        ("Which issue a change is for", "/agents-and-automation/roles/merge-check#which-issue-a-change-is-for"),
        ("A class that merges on `review`", "/agents-and-automation/roles/merge-check#a-class-that-merges-on-review", "A class that merges on review"),
        ("A person's own session", "/agents-and-automation/roles/merge-check#a-person-s-own-session"),
        ("What stands when a change is brought up to date", "/agents-and-automation/roles/merge-check#what-stands-when-a-change-is-brought-up-to-date"),
        ("What a change is judged on", "/agents-and-automation/roles/merge-check#what-a-change-is-judged-on"),
        ("The Steward", "/agents-and-automation/roles/merge-check#the-steward"),
        ("What else holds a change", "/agents-and-automation/roles/merge-check#what-else-holds-a-change"),
        ("Where it asks", "/agents-and-automation/roles/merge-check#where-it-asks"),
        ("Who posts it", "/agents-and-automation/roles/merge-check#who-posts-it"),
        ("What it may do", "/agents-and-automation/roles/merge-check#what-it-may-do"),
        ("Change it", "/agents-and-automation/roles/merge-check#change-it"),
    ],
    "/roles/minter": [
        ("The default", "/agents-and-automation/roles/minter#the-default"),
        ("What it does", "/work-and-ships/test-boxes#how-a-box-check-runs", "How a box check runs"),
        ("A person's own box", "/work-and-ships/test-boxes#a-person-s-own-box"),
        ("A team's Mac", "/work-and-ships/test-boxes#a-team-s-mac"),
        ("What it may do", "/agents-and-automation/roles/minter#what-it-may-do"),
        ("Change it", "/agents-and-automation/roles/minter#change-it"),
    ],
    "/roles/ops": [
        ("The default", "/agents-and-automation/roles/ops#the-default"),
        ("What starts its work", "/agents-and-automation/roles/doctor#what-starts-its-work"),
        ("What it may do", "/agents-and-automation/roles/ops#what-it-may-do"),
        ("Change it", "/agents-and-automation/roles/ops#change-it"),
    ],
    "/roles/planner": [
        ("The default", "/agents-and-automation/roles/planner#the-default"),
        ("What it may do", "/agents-and-automation/roles/planner#what-it-may-do"),
        ("How it plans", "/agents-and-automation/roles/planner#how-it-plans"),
        ("Change it", "/agents-and-automation/roles/planner#change-it"),
    ],
    "/roles/reviewer": [
        ("The default", "/agents-and-automation/roles/reviewer#the-default"),
        ("How it reviews", "/agents-and-automation/roles/reviewer#how-it-reviews"),
        ("What it may do", "/agents-and-automation/roles/reviewer#what-it-may-do"),
        ("Change it", "/agents-and-automation/roles/reviewer#change-it"),
    ],
    "/roles/shipper": [
        ("The default", "/agents-and-automation/roles/shipper#the-default"),
        ("What is code", "/work-and-ships/ships-and-the-daily-departure#how-a-ship-runs", "How a ship runs"),
        ("The daily ask", "/work-and-ships/ships-and-the-daily-departure#the-daily-ask"),
        ("When a deploy goes wrong", "/work-and-ships/roll-back-or-forward#when-a-deploy-goes-wrong"),
        ("What it may do", "/agents-and-automation/roles/shipper#what-it-may-do"),
        ("Change it", "/agents-and-automation/roles/shipper#change-it"),
    ],
    "/rules/classes": [
        ("The default", "/reference/rules/classes#the-default"),
        ("Settings", "/reference/rules/classes#settings"),
        ("Merge after the Reviewer's check", "/reference/rules/classes#merge-after-the-reviewer-s-check"),
        ("Ship on a person's word", "/reference/rules/classes#ship-on-a-person-s-word"),
        ("Classes of work", "/reference/rules/classes#classes-of-work"),
        ("Change it", "/reference/rules/classes#change-it"),
        ("Proposed changes", "/reference/rules/classes#proposed-changes"),
    ],
    "/rules/connections": [
        ("An example", "/reference/rules/connections#an-example"),
        ("The board", "/reference/rules/connections#the-board"),
        ("Git", "/reference/rules/connections#git"),
        ("Alerts", "/reference/rules/connections#alerts"),
        ("Test boxes", "/reference/rules/connections#test-boxes"),
        ("Tokens", "/reference/rules/connections#tokens"),
        ("Spend", "/reference/rules/connections#spend"),
        ("Notices", "/reference/rules/connections#notices"),
    ],
    "/rules/heals": [
        ("What Mandately finds about itself", "/reference/rules/heals#what-mandately-finds-about-itself"),
        ("What happens to a finding", "/reference/rules/heals#what-happens-to-a-finding"),
        ("The doctor sorts it", "/reference/rules/heals#the-doctor-sorts-it"),
        ("The daily digest", "/reference/rules/heals#the-daily-digest"),
        ("Settings", "/reference/rules/heals#settings"),
    ],
    "/rules/": [
        ("The files", "/workspace-management/how-rules-work#the-files"),
        ("Change a rule", "/workspace-management/how-rules-work#change-a-rule"),
        ("How a file is checked", "/workspace-management/how-rules-work#how-a-file-is-checked"),
        ("What a rule decides", "/workspace-management/how-rules-work#what-a-rule-decides"),
        ("The words people use", "/reference/words-and-levers#the-words-people-use"),
        ("Starting points", "/workspace-management/how-rules-work#starting-points"),
        ("Selection rows", "/workspace-management/how-rules-work#selection-rows"),
        ("Routing", "/workspace-management/how-rules-work#routing"),
        ("The shift", "/workspace-management/how-rules-work#the-shift"),
        ("The ship path", "/workspace-management/how-rules-work#the-ship-path"),
        ("The schedule", "/workspace-management/how-rules-work#the-schedule"),
        ("Numbers from your ledger", "/workspace-management/how-rules-work#numbers-from-your-ledger"),
    ],
    "/rules/keys": [
        ("Settings", "/reference/rules/keys#settings"),
        ("When a key is due", "/workspace-management/key-rotation-and-leaks#when-a-key-is-due"),
        ("The leak check", "/workspace-management/key-rotation-and-leaks#the-leak-check"),
        ("When a key is missing", "/workspace-management/key-rotation-and-leaks#when-a-key-is-missing"),
        ("Change it", "/reference/rules/keys#change-it"),
    ],
    "/rules/lifecycle": [
        ("Every kind of work", "/reference/rules/lifecycle#every-kind-of-work"),
        ("The default", "/reference/rules/lifecycle#the-default"),
        ("Requests", "/reference/rules/lifecycle#requests"),
        ("Builds", "/reference/rules/lifecycle#builds"),
        ("Changes", "/reference/rules/lifecycle#changes-2"),
        ("Agent runs", "/reference/rules/lifecycle#agent-runs"),
        ("Steps", "/reference/rules/lifecycle#steps"),
        ("Trains", "/reference/rules/lifecycle#trains"),
        ("Budgets", "/reference/rules/lifecycle#budgets"),
        ("Incidents", "/reference/rules/lifecycle#incidents"),
        ("Main's checks", "/reference/rules/lifecycle#main-s-checks"),
        ("Key rotation", "/reference/rules/lifecycle#key-rotation"),
        ("Fixes", "/reference/rules/lifecycle#fixes"),
        ("Asks", "/reference/rules/lifecycle#asks"),
        ("Host sessions", "/reference/rules/lifecycle#host-sessions"),
        ("Words", "/reference/rules/lifecycle#words"),
        ("Holds", "/reference/rules/lifecycle#holds"),
        ("Waits", "/reference/rules/lifecycle#waits"),
        ("Verdicts", "/reference/rules/lifecycle#verdicts"),
        ("The control issue", "/reference/words-and-levers#the-control-issue"),
        ("Timeouts", "/reference/rules/lifecycle#timeouts"),
        ("Cracks", "/reference/rules/lifecycle#cracks"),
        ("Reactions", "/reference/rules/lifecycle#reactions"),
        ("Running plans", "/reference/rules/lifecycle#running-plans"),
        ("Close on landing", "/reference/rules/lifecycle#close-on-landing"),
        ("Tests", "/reference/rules/lifecycle#tests"),
        ("Retention", "/reference/rules/lifecycle#retention"),
        ("The file's format", "/reference/rules/lifecycle#the-file-s-format"),
        ("Change it", "/reference/rules/lifecycle#change-it"),
    ],
    "/rules/paths": [
        ("The default", "/reviews/the-owners-paths#the-default"),
        ("Settings", "/reviews/the-owners-paths#settings"),
        ("Change it", "/reviews/the-owners-paths#change-it"),
    ],
    "/rules/people": [
        ("The default", "/workspace-management/people-and-rights#the-default"),
        ("Settings", "/workspace-management/people-and-rights#settings"),
        ("Change it", "/workspace-management/people-and-rights#change-it"),
    ],
    "/rules/playbooks": [
        ("Kind of work and playbook", "/reference/rules/playbooks#kind-of-work-and-playbook"),
        ("The default", "/reference/rules/playbooks#the-default"),
        ("Settings", "/reference/rules/playbooks#settings"),
        ("Which phase an item is in", "/reference/rules/playbooks#which-phase-an-item-is-in"),
        ("Projects on your board", "/reference/rules/playbooks#projects-on-your-board"),
        ("Three checks on every plan change", "/reference/rules/playbooks#three-checks-on-every-plan-change"),
        ("Zoom and exceptions", "/reference/rules/playbooks#zoom-and-exceptions"),
        ("Mistakes", "/reference/rules/playbooks#mistakes"),
    ],
    "/rules/prices": [
        ("The default", "/reference/rules/prices#the-default"),
        ("Settings", "/reference/rules/prices#settings"),
        ("Change it", "/reference/rules/prices#change-it"),
    ],
    "/rules/zones": [
        ("Settings", "/reference/rules/zones#settings"),
        ("What the check names", "/reference/rules/zones#what-the-check-names"),
        ("Write it", "/reference/rules/zones#write-it"),
    ],
    "/shift": [
        ("What raises it", "/work-and-ships/the-shift#what-raises-it"),
        ("What changes, and what stays", "/work-and-ships/the-shift#what-changes-and-what-stays"),
        ("On your control issue", "/work-and-ships/the-shift#on-your-control-issue"),
        ("Read more", "/work-and-ships/the-shift#read-more"),
    ],
    "/upgrade": [
        ("What an upgrade can change", "/workspace-management/upgrades#what-an-upgrade-can-change"),
        ("Upgrade on your machine", "/workspace-management/upgrades#upgrade-on-your-machine"),
        ("Adopt a ledger with history", "/workspace-management/upgrades#adopt-a-ledger-with-history"),
        ("Upgrade the stack", "/workspace-management/upgrades#upgrade-the-stack"),
        ("A ledger in Postgres", "/workspace-management/backups-and-restore#a-ledger-in-postgres"),
        ("What changes in each release", "/reference/changelog", "Changelog"),
    ],
    "/write-a-connection": [
        ("The files you work with", "/integrations/write-a-connection#the-files-you-work-with"),
    ],
}
# Each moved page beside the page of today it comes from (its address at PARITY_BASE), for
# test_parity_frames_each_moved_page_beside_todays: the old page that gave it most of its headings, else the first page
# the map names as its source. A page the map calls new or gated has no page of today and is not here; a rules file's
# page with no page of today (selection, schedule, shift, ship, routing, guides, sensitive) neither.
PARITY_FRAMES = {
    "/": "/",
    "/agents-and-automation/agents-as-files": "/agents",
    "/agents-and-automation/mandatelys-tools": "/agents",
    "/agents-and-automation/roles/": "/roles/",
    "/agents-and-automation/roles/builder": "/roles/builder",
    "/agents-and-automation/roles/chief-of-staff": "/roles/chief-of-staff",
    "/agents-and-automation/roles/conductor": "/roles/conductor",
    "/agents-and-automation/roles/doctor": "/roles/doctor",
    "/agents-and-automation/roles/integrator": "/roles/integrator",
    "/agents-and-automation/roles/merge-check": "/roles/merge-check",
    "/agents-and-automation/roles/minter": "/roles/minter",
    "/agents-and-automation/roles/ops": "/roles/ops",
    "/agents-and-automation/roles/planner": "/roles/planner",
    "/agents-and-automation/roles/reviewer": "/roles/reviewer",
    "/agents-and-automation/roles/shipper": "/roles/shipper",
    "/agents-and-automation/seats": "/ledger",
    "/agents-and-automation/skills": "/agents",
    "/agents-and-automation/the-schedule": "/rules/",
    "/agents-and-automation/zones-and-keys": "/rules/zones",
    "/getting-started/on-a-multica-you-run": "/install",
    "/getting-started/remove-it": "/install",
    "/getting-started/start-from-nothing": "/install",
    "/getting-started/turn-your-rules-on": "/install",
    "/getting-started/your-teams-machines": "/install",
    "/insights/how-reports-are-derived": "/reports",
    "/insights/peoples-time": "/ledger",
    "/insights/spend-and-budgets": "/rules/prices",
    "/intake/asks": "/concepts/ask",
    "/intake/consent": "/concepts/consent",
    "/intake/impact-classes": "/concepts/impact-class",
    "/integrations/alerts": "/rules/connections",
    "/integrations/cloud-for-test-boxes": "/rules/connections",
    "/integrations/github": "/rules/connections",
    "/integrations/integrations": "/admin",
    "/integrations/multica": "/rules/connections",
    "/integrations/other-tools-formats": "/interoperate",
    "/integrations/spend-sources": "/rules/connections",
    "/integrations/team-chat": "/rules/connections",
    "/integrations/write-a-connection": "/write-a-connection",
    "/planning/kinds-of-work": "/playbooks",
    "/planning/plans-and-items": "/agents",
    "/planning/playbooks": "/playbooks",
    "/planning/projects-and-outcome-lists": "/rules/playbooks",
    "/planning/three-checks": "/checks",
    "/reference/ledger-kinds": "/ledger",
    "/reference/report-measures": "/reports",
    "/reference/research": "/research",
    "/reference/rules/": "/rules/",
    "/reference/rules/classes": "/rules/classes",
    "/reference/rules/connections": "/rules/connections",
    "/reference/rules/heals": "/rules/heals",
    "/reference/rules/keys": "/rules/keys",
    "/reference/rules/lifecycle": "/rules/lifecycle",
    "/reference/rules/people": "/rules/people",
    "/reference/rules/playbooks": "/rules/playbooks",
    "/reference/rules/prices": "/rules/prices",
    "/reference/rules/zones": "/rules/zones",
    "/reviews/rules-forming": "/rules/classes",
    "/reviews/the-owners-paths": "/rules/paths",
    "/reviews/the-reviewer": "/roles/reviewer",
    "/reviews/the-steward": "/roles/merge-check",
    "/work-and-ships/builders-and-the-runner": "/concepts/runner",
    "/work-and-ships/incidents": "/roles/ops",
    "/work-and-ships/landing": "/roles/integrator",
    "/work-and-ships/ships-and-the-daily-departure": "/roles/shipper",
    "/work-and-ships/steps-for-a-person": "/concepts/person-runner",
    "/work-and-ships/test-boxes": "/roles/minter",
    "/work-and-ships/the-shift": "/shift",
    "/work-and-ships/who-starts-first": "/rules/",
    "/workspace-management/how-rules-work": "/rules/",
    "/workspace-management/keep-export-and-verify": "/ledger",
    "/workspace-management/key-rotation-and-leaks": "/rules/keys",
    "/workspace-management/people-and-rights": "/rules/people",
    "/workspace-management/retention": "/ledger",
    "/workspace-management/the-app": "/admin",
    "/workspace-management/training-records": "/ledger",
    "/workspace-management/upgrades": "/upgrade",
}


def _parity_rows() -> list[tuple]:
    return [(old, heading, home, *said) for old, rows in PARITY.items() for heading, home, *said in rows]


def test_parity_holds_every_page_and_heading_of_the_docs_at_the_base():
    """The table is whole: the 47 pages at PARITY_BASE and their 304 `##` headings, each once, each row in the one
    shape; a row's third element is the heading's words now, so it differs from the heading."""
    rows = _parity_rows()
    assert len(PARITY) == 47 and len(rows) == 304
    assert len({(old, h) for old, h, *_ in rows}) == 304
    for old, heading, home, *said in rows:
        assert re.fullmatch(r"/[a-z0-9/-]*(#[a-z0-9-]+)?", home), (old, heading, home)
        assert len(said) <= 1 and (not said or said[0] != heading), (old, heading, said)


# A fetch that fails because origin does not hold the commit (the published copy's history starts after it) or because
# there is no origin, or a tree that is no git repository (the publish lane tests the published tree as files): the
# parity cases skip, saying so. Any other failure (a lock, the network) fails the case.
_NOT_AT_ORIGIN = re.compile(r"not our ref|couldn't find remote ref|unadvertised object|does not appear to be a git "
                            r"repository|No such remote")


def _git_at_base(args: list[str]) -> subprocess.CompletedProcess:
    """A git read at PARITY_BASE. Where this clone lacks the commit (CI's checkout is shallow), one fetch of it at a
    time, under a lock in the git dir, then the read again: the pages lane's four xdist workers would each start a
    fetch, all but the first failed on `.git/shallow.lock`, and their frames skipped instead of running (the review of
    91bb68c4). The case skips only where origin does not hold the commit; a fetch that fails on a lock or the network
    fails it."""
    import fcntl
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=120)
    if done.returncode == 0:
        return done
    common = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True)
    if common.returncode:
        pytest.skip(f"no git history to read the docs at {PARITY_BASE[:12]} from: {common.stderr.strip()[:200]}")
    common = common.stdout.strip()
    with open(Path(ROOT, common) / "parity-fetch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)                        # one worker fetches; the others find the commit after
        if subprocess.run(["git", "cat-file", "-e", f"{PARITY_BASE}^{{commit}}"], cwd=ROOT,
                          capture_output=True).returncode:
            fetch = subprocess.run(["git", "fetch", "--depth", "1", "origin", PARITY_BASE], cwd=ROOT,
                                   capture_output=True, text=True, timeout=300)
            if fetch.returncode and _NOT_AT_ORIGIN.search(fetch.stderr):
                pytest.skip(f"origin does not hold the docs at {PARITY_BASE[:12]}: {fetch.stderr.strip()[:200]}")
            assert fetch.returncode == 0, f"git fetch of {PARITY_BASE[:12]} failed: {fetch.stderr.strip()}"
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=120)
    assert done.returncode == 0, f"git {' '.join(args[:2])} at {PARITY_BASE[:12]}: {done.stderr.decode().strip()}"
    return done


def _old_page_path(address: str) -> str:
    return "docs/" + ("index" if address == "/" else address.strip("/") + ("/index" if address.endswith("/") else ""))


def test_parity_is_the_docs_at_the_base_as_git_holds_them():
    """The table's pages are the base's `docs/*.md`, and each page's rows are its `##` headings in their order there,
    outside its code blocks, so a heading left out of the table fails here, not in a reader's bookmark."""
    listed = _git_at_base(["ls-tree", "-r", "--name-only", PARITY_BASE, "docs"]).stdout.decode().split()
    pages = sorted(_old_page_path(a) + ".md" for a in PARITY)
    assert pages == sorted(p for p in listed if p.endswith(".md"))
    for old, rows in PARITY.items():
        md = _git_at_base(["show", f"{PARITY_BASE}:{_old_page_path(old)}.md"]).stdout.decode()
        assert [h for h, *_ in rows] == re.findall(r"^## (.+)$", FENCE.sub("", md), re.M), old


def test_parity_every_old_address_answers():
    """Each of the base's addresses is a page still, or one line of docs/_redirects to a page that is (design call 5):
    a reader's bookmark and a search engine's result land where the page went."""
    pages, moved = _addresses(), {old: new for old, new, _ in _redirects()}
    gone = [old for old in PARITY if old not in pages and moved.get(old, "#").partition("#")[0] not in pages]
    assert gone == []


def _heading_at(html: str, anchor: str) -> str | None:
    """The text of the heading with `anchor` on a built page, or its title for no anchor; None where there is none."""
    import html as h
    at = re.search(rf'<h([23]) id="{re.escape(anchor)}">(.*?)</h\1>', html, re.S) if anchor else \
        re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    return h.unescape(re.sub(r"<[^>]+>", "", at.group(2 if anchor else 1))).strip() if at else None


def test_parity_every_old_heading_is_at_its_new_home():
    """Each heading's home is a page under docs/ with that anchor on it (or is the page itself), and the heading there
    reads as the old one did, or as the row says it reads now: nothing of the 47 pages is lost in the move."""
    pages = _addresses()
    lost = []
    for old, heading, home, *said in _parity_rows():
        path, _, anchor = home.partition("#")
        if path not in pages:
            lost.append(f"{old} '{heading}': {home} is no page")
            continue
        text = _heading_at((DOCS / f"{pages[path]}.html").read_text(), anchor)
        if text != (said[0] if said else heading):
            lost.append(f"{old} '{heading}': {home} reads {text!r}")
    assert lost == [], "\n".join(lost)


def _answers(address: str) -> str | None:
    """The page and anchor an address into the docs answers with: the page itself, or the one line of docs/_redirects
    for it (a browser keeps the fragment over a redirect whose target has none), with the anchor on that page; None
    where nothing answers."""
    pages, moved = _addresses(), {old: new for old, new, _ in _redirects()}
    path, _, anchor = address.partition("#")
    if path not in pages:
        if path not in moved:
            return None
        path, _, sent = moved[path].partition("#")
        anchor = anchor or sent
    if path not in pages or anchor and f'id="{anchor}"' not in (DOCS / f"{pages[path]}.html").read_text():
        return None
    return path + (f"#{anchor}" if anchor else "")


def test_parity_every_link_into_the_docs_from_the_app_and_the_site_answers():
    """Every address the app holds into the docs (cli/admin.py `RULES_DOCS`, /api/session `rules_docs`, which the
    kit's DocsLink reads through `docsOf` in ui/src/kit/link.tsx, and each `mandately.dev/...` written in ui/src, the
    package and its built app) and every href into the docs on the site (site/*.html) answers with a page, and with its
    anchor on it. The app's and the package's answer as the page itself, never through a line of docs/_redirects, as
    tests/test_site.py holds the site's install link to the guide's own address (STK-5156). The site's own old hrefs
    (every page's `/install`) are left out of that until STK-3672's item 3, which owns site/, moves them."""
    from mandately.cli import admin
    links = {f"RULES_DOCS {f}": url for f, url in admin.RULES_DOCS.items()}
    links |= {f"rules_docs {f}": url.removeprefix(admin.DOCS) for f, url in admin.rules_docs().items()}
    held = [*(ROOT / "ui" / "src").rglob("*.ts"), *(ROOT / "ui" / "src").rglob("*.tsx"),
            *(ROOT / "src" / "mandately").rglob("*.py"), *(ROOT / "src" / "mandately" / "admin" / "app").rglob("*.js"),
            *(ROOT / "site").glob("*.html")]
    for path in held:
        for m in re.finditer(r"https://mandately\.dev(/[A-Za-z0-9_/#.-]*)?", path.read_text(errors="replace")):
            address = (m.group(1) or "/").rstrip(".")
            links[f"{path.relative_to(ROOT)}: {address}"] = address
    assert len(links) > len(admin.RULES_DOCS) * 2 + 10         # the site's and the app's own lines are read
    unanswered = sorted(where for where, address in links.items() if _answers(address) is None)
    assert unanswered == [], "\n".join(unanswered)
    pages = _addresses()
    redirected = sorted(where for where, address in links.items()
                        if not where.startswith("site/") and address.partition("#")[0] not in pages)
    assert redirected == [], "\n".join(redirected)


@pytest.fixture(scope="session")
def old_docs(tmp_path_factory) -> Path:
    """The docs as served at PARITY_BASE: their committed pages, stylesheet and fonts, from git (`_git_at_base`: one
    fetch where the clone is shallow), in a folder of the run."""
    folder = tmp_path_factory.mktemp("docs-at-base")
    archive = _git_at_base(["archive", PARITY_BASE, "docs"])
    subprocess.run(["tar", "-x", "--strip-components=1", "-C", str(folder)], input=archive.stdout, check=True)
    assert (folder / "index.html").is_file()
    return folder


@pytest.fixture(scope="session")
def parity_side(tmp_path_factory) -> Path:
    """One folder, served once, for the pages that put a frame of today's page beside a frame of the new one."""
    return tmp_path_factory.mktemp("parity-side")


def _frame_name(address: str) -> str:
    """A page's name as test_the_page's frames use it: /intake/asks is intake-asks, / is index, /roles/ roles-index."""
    return "index" if address == "/" else address.strip("/").replace("/", "-") + ("-index" if address.endswith("/") else "")


@pytest.mark.parametrize("page", sorted(PARITY_FRAMES))
def test_parity_frames_each_moved_page_beside_todays(browser, serve, old_docs, parity_side, page):
    """Each moved page beside the page of today it comes from, both served as built, at 1280 px light: each renders
    with its one title and nothing missing; with DOCS_SHOTS set, one frame `<page>-parity-1280-light.png`, today's on
    the left and the new page on the right, for the parity table's look (STK-4810)."""
    old, shots = PARITY_FRAMES[page], os.environ.get("DOCS_SHOTS")
    cut = 12000                     # a page longer than this is cut there: a frame of the whole of lifecycle times out
    frames = []
    for base, path in ((serve(old_docs), old), (serve(DOCS), page)):
        shown, ctx, _, bad, errors = visit(browser, base + path, "light", 1280)
        assert bad == [] and errors == [] and shown.locator("h1").count() == 1, (path, bad, errors)
        if shots:
            height = min(cut, shown.evaluate("document.documentElement.scrollHeight"))
            frames.append(shown.screenshot(full_page=True, clip={"x": 0, "y": 0, "width": 1280, "height": height}))
        ctx.close()
    if shots:
        name = _frame_name(page)
        for side, png in zip(("old", "new"), frames):
            (parity_side / f"{name}-{side}.png").write_bytes(png)
        (parity_side / f"{name}.html").write_text(
            "<!doctype html><meta charset=utf-8><body style='margin:0;background:#fff;font:16px sans-serif'>"
            "<div style='display:flex;gap:24px;align-items:flex-start;padding:12px'>"
            f"<figure style='margin:0;max-height:{cut}px;overflow:hidden'><figcaption>today: {old} at {PARITY_BASE[:12]}"
            f" (cut at {cut} px where longer)</figcaption><img src='{name}-old.png' width='1280'></figure>"
            f"<figure style='margin:0;max-height:{cut}px;overflow:hidden'><figcaption>now: {page}</figcaption>"
            f"<img src='{name}-new.png' width='1280'></figure></div>")
        shown, ctx, *_ = visit(browser, serve(parity_side) + f"/{name}", "light", 2620)
        shown.screenshot(path=str(Path(shots) / f"{name}-parity-1280-light.png"), full_page=True)
        ctx.close()
