"""The stack's page in a test (STK-3927): the fixtures every screen's tests take, and the headless check's harness,
which frames each screen in the rows its own test file gives (tests/screens/test_<name>.py)."""
from __future__ import annotations

import datetime
import http.client
import importlib
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import warnings
from datetime import timedelta
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from conftest import no_filing
from mandately.cli import admin, laptop, page
from mandately.cli import inbox as inbox_cli
from mandately.cli import ready as ready_cli
from mandately.core import needs_you, policy, reads, watch
from mandately.core.ledger import Row, SQLiteLedger
from test_signin import CONNECTIONS, ENV, PEOPLE, call, sh, sign_in


RULES = ("people.yml", "classes.yml", "sensitive.yml", "lifecycle.yml")
# The made weeks' clock (`made_weeks`, `scenario`): a Thursday noon UTC, twelve hours past the last pass of a week begun
# the Thursday before, so this week holds its Monday to Wednesday and today none of it, whenever the run starts. On the
# real clock a made week ended at today's midnight, so on a Monday this week held nothing (STK-3958).
MADE = datetime.datetime(2026, 11, 19, 12, 0, tzinfo=datetime.timezone.utc)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=Ann Smith", "-c", "user.email=ann@wexby.test",
                           *args], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path) -> Path:
    """A repository whose rules are the default pack's four files and one role of the team's own, in one commit."""
    folder = tmp_path / ".mandately"
    folder.mkdir()
    for name in RULES:
        shutil.copy(policy.DEFAULT_PACK / name, folder / name)
    (folder / "roles").mkdir()
    (folder / "roles" / "planner.md").write_text((policy.DEFAULT_PACK / "roles" / "planner.md").read_text()
                                                 .replace("Shapes a large request", "Shapes a big request"))
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "The rules from mand init")
    return tmp_path


@pytest.fixture
def server(repo):
    srv = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _call(srv, method: str, path: str, body=None, headers=None):
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": f"127.0.0.1:{port}", "X-Mand-Token": "t0ken"}
    if body is not None:
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    conn.request(method, path, json.dumps(body) if body is not None else None, {k: v for k, v in h.items() if v})
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r.status, r.getheader("Content-Type", ""), data


# --- decision 1 (the UI kit's inventory, STK-4285): a test opens a screen at its real address once it moves onto the kit -------
def address_of(view: str) -> str | None:
    """A view's address in the app (`issue:page:WX-3`: `/issues/WX-3`), the other way of `view_at`; None for a view
    with none (the editors of today's page, which have none since mandately d65db2f9, STK-4288)."""
    found = page.paths()
    if view in found:
        return found[view]
    for pattern, path in found.items():
        if "<" not in pattern:
            continue
        m = page.path_pattern(pattern.replace(":", "\x00")).fullmatch(view.replace(":", "\x00"))
        if m:
            return page.PARAM.sub(lambda p: m.group(p.group(1)).replace("\x00", ":"), path)
    return None


def ask_items(policy: PolicySet, ledger: Ledger, person: str, now: datetime, skip: set[str],
              control_issue: str | None) -> tuple[list[dict], list[dict]]:
    """The asks open for `person` (core.needs_you `asked`): (those that block until they answer, those that settle on their
    own)."""
    make = inbox_cli.items(policy, ledger, person, now, control_issue)
    now_, settles = needs_you.asked(policy, ledger, person, skip)
    return [make(n) for n in now_], [make(n) for n in settles]


def ship_items(policy: PolicySet, ledger: Ledger, person: str) -> tuple[list[dict], set[str]]:
    """Each ship that failed while its ask stands, for whoever holds `ship`; and the ids of the asks they stand for, so
    those are not listed twice (core.needs_you `ships`)."""
    failed, skip = needs_you.ships(policy, ledger, person)
    return [inbox_cli._ship(n["row"], n["ask"], policy, ledger) for n in failed], skip


def address(view: str) -> str:
    """The app's address of a view (`area:inbox`: `/inbox`, `issue:page:WX-3`: `/issues/WX-3`): cli/page.py
    `address_of`, from each screen's `Screen.paths`. A view with none fails, named."""
    found = address_of(view)
    assert found, f"{view} has no address in the app (cli/page.py Screen.paths)"
    return found


def open_fold(scope, title: str) -> None:
    """A kit Fold (kit/advanced.tsx) opened by its title, its button's name; one open already stays open (a fold stays
    open by its id while the page is open)."""
    button = scope.get_by_role("button", name=title, exact=True)
    if button.get_attribute("aria-expanded") != "true":
        clear_of_toasts(button)
        button.click()


# What a toast covers: the element at the target's middle, where a click lands, is inside a toast.
COVERED = """(e) => { const r = e.getBoundingClientRect();
  const at = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return !!(at && at.closest('.toast')); }"""


def clear_of_toasts(target) -> None:
    """The toasts sit over the foot of the window (kit/overlays.tsx) and cover what scrolls under them: at 390 px,
    Overview's last fold head, which the page cannot scroll above them. A toast closes on its own after 6 s, but not
    while a pointer or the keyboard's focus holds its stack open, and a click retried on a covered target waits on
    that stack (CI run 46040941438, 30 s). Before a click on `target`, the toasts over it are closed with their Close,
    as a person closes them."""
    target.scroll_into_view_if_needed()
    if target.evaluate(COVERED):
        page = target.page
        page.locator(".toast button[aria-label=Close]").evaluate_all("els => els.forEach((e) => e.click())")
        page.wait_for_function("() => !document.querySelector('.toast')")


def show_all(scope) -> None:
    """A long list's rest (kit/first-rows.tsx): press each Show all in `scope` that is not pressed yet."""
    for more in scope.locator("[data-show-all][aria-expanded=false]").all():
        more.click()


def word_said(page, word, toast: bool = True) -> str:
    """A word said (kit/word.tsx; the owner's decision of 2026-11-27, STK-4287): its button drawn off with `data-said`,
    today's sentence its description for a screen reader (`[data-word-said]`); right after it was said on this page, a
    toast says the same (`toast`), else a read brought it. The sentence ("You said down on WX-90 at 14:05. Mandately records it ...")."""
    button = word.locator("button[data-said]")
    button.wait_for()
    assert button.is_disabled()
    said = word.locator("[data-word-said]").text_content()
    if toast:
        page.locator(".toast", has_text=said.split(" Mandately ")[0]).first.wait_for()
    return said


def form_at(where, path: str):
    """A rules file's form at `path` (`root.zones.0.keys`), shown as a person reaches it (STK-4287's sweep): its top-level
    key's fold opened (`data-fold`, json-editor's own), and each entry on the way that a list of five or more shows one
    at a time chosen by its tab (`.je-tab--top`, whose id is the entry's path), a file's More settings opened first
    where the key is one of them (`data-more-settings`, a kit Fold). `where` is the page or a part of it;
    `path` may be a field's name (`root[zones][0][keys]`). The key's box."""
    path = path.replace("][", ".").replace("[", ".").rstrip("]")
    parts = path.split(".")
    if len(parts) > 1 and not where.locator(f"[data-schemapath='{'.'.join(parts[:2])}']").count():
        more = where.locator("[data-more-settings] .adv-h[aria-expanded='false']")     # a key of a file's More settings:
        if more.count():                                                                # its fold opened, its form named
            more.first.click()
            where.locator("[data-more-settings] .kit-form[data-tabs]").first.wait_for(state="attached")
    fold = where.locator(f"[data-fold='{parts[1]}'][aria-expanded='false']:visible") if len(parts) > 1 else None
    if fold and fold.count():                                                       # a key of several shapes: its own
        fold.first.click()
    for n in range(3, len(parts) + 1):
        tab = where.locator(f".je-tab--top[id='{'.'.join(parts[:n])}']")
        if tab.count() and tab.first.get_attribute("aria-selected") != "true":
            tab.first.click()
    return where.locator(f"[data-schemapath='{path}']")


def open_view(pg, base: str, view: str, token: str | None = None, timeout: float = 15000) -> None:
    """Open a view at its address in the app and wait until the shell shows it: `[data-main][data-shown='<view>']
    .studio h1`, as `_Frames.show` waits (an address that opens a section, Record's, shows that
    section's view). mand admin's own token goes in the fragment."""
    pg.goto(base.split("#")[0].rstrip("/") + address(view) + (f"#token={token}" if token else ""))
    pg.locator(f"[data-main][data-shown='{view}'] .studio h1, [data-main][data-shown^='{view}:'] .studio h1"
               ).first.wait_for(timeout=timeout)
    pg.locator("[data-main] [data-skeleton]").first.wait_for(state="detached", timeout=timeout)    # its reads in, as `show` waits
    # and each section's own (ui/src/kit/section.tsx): one built behind its page lands once the push names it (STK-5472)
    pg.locator("[data-main] [aria-busy=true]").first.wait_for(state="detached", timeout=timeout)


def DRAWERS_OPEN(pg) -> list[str]:  # noqa: N802 - read as the roots it gives
    """The root of each drawer open over the page (`[data-drawer='<name>']`, the kit's detail drawer): it portals to the
    body, a full sheet on a phone, so the headless check reads it beside `[data-main]`."""
    return [f"[data-drawer='{n}']" for n in pg.evaluate("[...document.querySelectorAll('[data-drawer]')].map((e) => e.dataset.drawer)")]


def _own_token(url: str) -> str | None:
    """mand admin's own token, from the address it printed (`.../#token=t0ken`); None on the stack."""
    return dict(p.split("=", 1) for p in url.partition("#")[2].split("&") if "=" in p).get("token")


def _until(cond, what):
    """Poll a page condition (the page's CSP has no unsafe-eval, so no wait_for_function)."""
    for _ in range(100):
        if cond():
            return
        time.sleep(0.05)
    raise AssertionError(what)


# --- the frame (STK-3709, UI29; the canvas's AppIA, AppShell and AppPhone) ----------------------------------------------
# The menu by the job, every screen of UI29 in it, built or naming the item that builds it; the header's four states
# and the three banners; the phone's menu behind one button.
CONTROL = "WX-1"
OWNER = "ann@wexby.test"
# Each view's place in the menu, {view: (area, label, its order there[, its order on a phone])}: each screen's in its own
# test file (`PLACES`), as its screen.json gives it (`menu`).
AREAS = ("Now", "Work", "Agents", "Reports", "Settings", "Setup", "Company", "Flows")   # ui/src/shell/screens.ts AREAS
SETTINGS = AREAS[AREAS.index("Settings"):]          # the settings menu's, behind Settings and flows (STK-5188)


def screen_tests() -> list[ModuleType]:
    """Each screen's test file, tests/screens/test_<name>.py (`-` in a name as `_`), for every screen the page finds
    (cli/page.py `found`): a screen with none fails here, naming it."""
    out = []
    for s in page.found():
        name = f"screens.test_{s.name.replace('-', '_')}"
        try:
            out.append(importlib.import_module(name))
        except ModuleNotFoundError as e:
            raise AssertionError(f"the screen {s.name} has no test file, tests/screens/test_"
                                 f"{s.name.replace('-', '_')}.py") from e
    return out


def rows(table: str, own: dict | None = None) -> dict:
    """One table of rows, the page's own and each screen's (its test file's `table`); a row two give fails, named."""
    out = dict(own or {})
    for m in screen_tests():
        for k, v in getattr(m, table, {}).items():
            assert k not in out, f"{m.__name__} gives {table} {k!r}, which another gives too"
            out[k] = v
    return out


def places() -> dict:
    return rows("PLACES")


def menu(phone: bool = False, settings: bool | None = None) -> list[str]:
    """Every view in the menu, in its order: by area, then by its order there (on a phone, its own where it has one);
    with `settings`, the settings menu's alone, or with False the work menu's."""
    at = lambda r: r[3] if phone and len(r) > 3 else r[2]                     # noqa: E731
    return [v for v, r in sorted(places().items(), key=lambda kv: (AREAS.index(kv[1][0]), at(kv[1])))
            if settings is None or (r[0] in SETTINGS) == settings]


def menu_item(page, view: str):
    """The menu's link to `view`, the menu swapped first to the one that holds it where the page shows the other: Settings
    and flows at the work menu's foot, Back to work at the settings menu's top (STK-5188). A phone's menu opens first."""
    if page.locator("[data-menu]").is_visible() and page.locator(".layout.menu-open").count() == 0:
        page.locator("[data-menu]").click()
    page.locator(".side [data-view]").first.wait_for(state="attached")          # drawn once /api/counts answers
    link = page.locator(f".side [data-view='{view}']")
    if not link.count():
        page.locator(".side [data-menu-swap]").click()
        link.wait_for()
    return link


@pytest.fixture
def frame(tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over test_signin's rules, with WX-1 the control issue and a git connection, so the header
    names the team and its repository; the board's writes stay off, as connections.yml has none."""
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": OWNER, "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": OWNER}.items():
        monkeypatch.setenv(k, v)
    origin, work = tmp_path / "rules.git", tmp_path / "rules"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(work))
    folder = work / ".mandately"
    folder.mkdir()
    for name in ("classes.yml", "sensitive.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, folder / name)
    (folder / "people.yml").write_text(PEOPLE)
    (folder / "connections.yml").write_text(CONNECTIONS + f"  control: {CONTROL}\ngit:\n  kind: github\n"
                                            "  repos: [wexby/api]\n")
    sh(work, "git", "add", ".")
    sh(work, "git", "commit", "--quiet", "-m", "The rules from mand init")
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")
    state = tmp_path / "state"
    state.mkdir()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"), state=state)
    srv.ledger, srv.rules = state / "ledger.db", folder
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


# A team's stack in small (STK-4017): Multica calls Bo by a login and people.yml names him; Ann, the owner, never signs
# in; one agent's account was pushed to the board under its name, the other the stack knows by its id alone.
NAMED_AGENT, BARE_AGENT = "builder@wexby.test", "multica-agent:0b1d4c2e-7a55-4f0e-b3c9-6e2d8f1a4b70"
PUSHED_AT = datetime.datetime(2026, 11, 20, 9, 0, tzinfo=datetime.timezone.utc)


def named_team(frame, monkeypatch) -> None:
    """The `frame`'s team named as on a team's stack: Multica gives Bo the login "bo.lind" and people.yml's
    `aliases` name him "Bo" and Ann "Ann", by first name; the Builder (NAMED_AGENT) was pushed to the
    board as "Builder" at PUSHED_AT, by Ann, and BARE_AGENT's account has no name anywhere. The page reads the rules
    again at once."""
    from mandately.core import agents
    from mandately.core.events import Actor
    from test_signin import ACCOUNTS
    monkeypatch.setitem(ACCOUNTS, "tok-bo", {**ACCOUNTS["tok-bo"], "name": "bo.lind"})
    people = frame.rules / "people.yml"
    people.write_text(people.read_text().replace(f"agents: [{NAMED_AGENT}]", f"agents: [{NAMED_AGENT}, '{BARE_AGENT}']")
                      + "  Bo: bo\n  Ann: ann@wexby.test\n")
    sh(frame.rules.parent, "git", "commit", "--quiet", "-am", "Names for Bo and Ann, and a second agent")
    sh(frame.rules.parent, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(frame.rules.parent, "git", "fetch", "--quiet", "origin")
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    led = SQLiteLedger(frame.ledger)
    try:
        builder = agents.parse("builder.md", "---\nname: Builder\nrole: Builds what an issue asks.\n"
                               "model: claude-sonnet-5\n---\nStart with `brief`.\n")
        agents.pushed(builder, NAMED_AGENT, None, PUSHED_AT, Actor(OWNER, "Ann Smith", "person"), led)
    finally:
        led.db.close()


def pinned(srv, now: datetime.datetime) -> None:
    """The page reads at `now`, ticking from it (`srv.keeper.clock`): the moment a fixture's replay ended (from
    test_reads' `PINNED`, or a made week's `MADE`), never the real clock, so a read that counts from a UTC midnight or a
    Monday 00:00 (Pull requests' merges today, Ships' deploys this week) reads the replay's rows whenever the run starts
    (STK-3958: red from 00:00 to 00:21 UTC). The page keeps a word said on it at the same clock, and `_pass`,
    `_history_pass` and `_late` run at it, so the test's clock and the page's are one; `_Frames` gives the browser the
    same clock, as a screen works out an age or a day there (Runner's "clean 6 minutes ago", Ships' a time today)."""
    began = datetime.datetime.now(datetime.timezone.utc)
    srv.keeper.clock = lambda: now + (datetime.datetime.now(datetime.timezone.utc) - began)
    srv.pinned = True


def _pass(srv) -> None:
    """The watch's next pass over the stack's ledger, at the page's clock: it records the words the page kept
    (test_words' Quiet board). The control issue first reaches the ledger after its first pass, so the filing check is
    off (`no_filing`)."""
    from test_words import Quiet
    led = SQLiteLedger(srv.ledger)
    try:
        now = srv.keeper.clock()
        watch.run_once(no_filing(policy.load(srv.rules)), led, Quiet(), start=now - timedelta(minutes=5), now=now,
                       control_issue=CONTROL)
    finally:
        led.db.close()


def _late(srv, minutes: int, board_unread: bool = False) -> None:
    """The watch's last read `minutes` ago, and with `board_unread` a setup check since that found Multica silent."""
    led = SQLiteLedger(srv.ledger)
    try:
        now = srv.keeper.clock()
        for name in ("watch:board", "watch:git"):
            led.set_cursor(name, now - timedelta(minutes=minutes))
        if board_unread:
            ready_cli.record(led, [ready_cli.Piece("multica", "Multica", "unread", "the board did not answer")],
                             "host", now)
    finally:
        led.db.close()


def _say(srv, h: dict, text: str) -> None:
    assert call(srv, "POST", "/api/word", {"issue": CONTROL, "text": text}, headers=h)[0] == 200, text
    _pass(srv)


# --- The headless check (guard 5.14 of 11_ui_gaps.md section 5, STK-3711) --------------------------------------------
# Every view a screen declares (cli/page.py `Screen.views`, the app's screen.json) is framed in each scenario the app's
# inventory lists for its group, at 400 and 1280 px, light and dark, on a ledger made by tests/test_reads.py
# `make_history`: the data the server reads. Nothing decides it: its lists are the canvas's, the operating company's
# docs/operating-company-runbook/design-canvas/gen/o4/map.py `SCN_ROWS` (the scenarios), copied below.
SCENARIOS = ("First run", "Watch week", "Rules on", "Nothing needs you", "Busy", "Hold stands", "Reading · as of",
             "A connection down", "Signed out", "No right", "Laptop", "Phone")
# map.py SCN_ROWS, one mark a scenario in SCENARIOS' order: ● drawn, ○ a line changes (both framed), - not this screen's.
SCN_ROWS = {
    "Overview": "●●●●●●●●●●○●", "Inbox": "○●●●●●●●●●○●", "Issue page": "○●●-●●●○●●○●", "Projects": "●●●○●-●○●●○○",
    "Work lists": "●●●●●●●●●○○○", "Flows (each)": "○●●-●-●○●●●○", "Loops": "●●●-●●●●●●○○", "Agents": "●●●-●-●●●●○○",
    "Reports": "●●●-●-●○●-○○", "Record": "●●●-●-●-●●○○", "Integrations": "●●●●●-●●●●○○", "Settings": "●●●-●-○○●●●○",
}


def _listed(group: str) -> tuple[str, ...]:
    return tuple(s for s, mark in zip(SCENARIOS, SCN_ROWS[group]) if mark != "-")


# The rows a screen is framed in, {view: (its group in SCN_ROWS, the scenarios it is framed in)}: each screen's in its
# own test file (`FRAMED`, with `OPENS`, `REFUSED` and `ALERTS` where it has them), so a new screen edits no shared
# table. A file's own page (`file:`, Settings > Files) is framed here: no screen declares it as a view.
OWN_FRAMED: dict[str, tuple[str, tuple[str, ...]]] = {"file:lifecycle.yml": ("Settings", _listed("Settings"))}


# Where in a scenario each view is framed, {view: its place} (each screen's file gives `FRAMED_AT` for its rows): a
# frame shows the menu's counts of the screens read before it in its scenario, so a view keeps its place, and the frames
# keep theirs, whatever screens a later item adds. A file's own page comes last: its editor's change a frame later
# would land on the next screen.
OWN_FRAMED_AT = {"file:lifecycle.yml": 1000}


def framed() -> dict:
    """Every view's row, in the order it is framed (`FRAMED_AT`); a row with no place fails, named."""
    out, at = rows("FRAMED", OWN_FRAMED), rows("FRAMED_AT", OWN_FRAMED_AT)
    assert set(out) == set(at), f"rows framed with no place, or a place with no row: {set(out) ^ set(at)}"
    return dict(sorted(out.items(), key=lambda kv: at[kv[0]]))


# A view drawn for one item: the address it is framed at ({view: address}, `OPENS`).
def opens() -> dict:
    return rows("OPENS")


WIDTHS, SCHEMES = (400, 1280), ("light", "dark")
FRAMES = [(s, w, c) for s in SCENARIOS for w in WIDTHS for c in SCHEMES if s != "Phone" or w == 400]   # Phone: 400 px
# A refusal a scenario gives by design, left out of the console's errors by its status (Chromium logs every 4xx): the
# sign-in's 401 while signed out here, and each screen's own in its test file (`REFUSED`, {(scenario, view): status}).
def refused() -> dict:
    return rows("REFUSED", {("Signed out", None): 401})
# What the check found wrong on a screen, routed to its own item and left out here until it is fixed: (view, what).
# Flows > Projects' "no as of" (STK-3711) is fixed by its own read (STK-3721, cli/stages.py).
FOUND: set[tuple[str, str]] = set()
# A red alert a scenario shows on a screen by design, (scenario, view): the parts of its text it may hold, each screen's
# in its test file (`ALERTS`). Any other `[data-main] p.status.bad` fails the frame, a screen that could not draw and a
# failed read alike.
def alerts() -> dict:
    return rows("ALERTS")
# No right edits nothing (STK-3975): in No right, on every screen with its folds open, no enabled control drafts,
# writes, tests or pushes. A control that starts a change is marked by the kit (`startsChange`, ui/src/kit/controls.tsx:
# `data-starts-change`); one drawn without the mark is caught by its label, the words of every such control a screen
# draws (`CHANGES`).
CHANGES = re.compile(r"^(Edit rules|Edit the rule|Turn it off|New (agent|role|zone)|Write its file|Change whose word|"
                     r"Change its (definition|text|settings)|Connect|Add [\w./]+\.(yml|md)|Test|Run the check|Check again|"
                     r"Push to the board|Propose\b.*|Open (as|the) pull request\b.*|Make the control issue|Use its own token|"
                     r"Require it on main|Try again now|Rerun|One (more|fewer) run|Remove now|Scan now|Add the record)$")
CHANGES_ON = """(labels) => [...document.querySelectorAll('[data-main] [data-starts-change], [data-main] button')]
  .filter((e) => !e.disabled && e.offsetParent !== null)
  .map((e) => [e.hasAttribute('data-starts-change'), (e.getAttribute('aria-label') || e.innerText || '').trim().split('\\n')[0]])
  .filter(([marked, label]) => marked || (labels && new RegExp(labels).test(label)))
  .map(([, label]) => label)"""
# What the page-level scroll cannot see (STK-3997, on the real ledger of STK-3738): content wider than the box it sits in
# (a table wider than its `.table`, a cell cut by its column) or past the window's right edge under a box that hides it,
# a card whose blank run is taller than the window (an editor drawn as one wide row, its card left blank below), and
# five lines in a row that say the same but for a clock (one `close.held` row a pass, unfolded).
# A box drawn 1 px wide on purpose (a screen reader's text, `sr-only`, json-editor's hidden labels), an ellipsis and a field's own text,
# which scrolls in its field, are not read. At 400 px
# a table may scroll sideways in its `.table` (the phone's way with a wide table); at 1280 px nothing scrolls inside the
# page but code (`pre`), the tab row and the sections' links (ui/src/kit/section.tsx, whose row scrolls on a phone).
INSIDE = r"""(given) => { const REPEATS = 5;
  const [phone, root] = Array.isArray(given) ? given : [given, '[data-main]'];
  const main = document.querySelector(root); if (!main) return [];
  const W = document.documentElement.clientWidth, H = window.innerHeight, out = [];
  const name = (e) => {
    const c = typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).join('.') : '';
    const t = (e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 40);
    return `${e.tagName.toLowerCase()}${c}${t ? ` "${t}"` : ''}`;
  };
  const scrolls = (e, s) => (s.overflowX === 'auto' || s.overflowX === 'scroll')
    && (e.matches('pre, .tabs, [data-sections] > ul') || (phone && e.matches('.table, .table *, .ndiff, .je-table')));
  const named = new Set();
  for (const e of main.querySelectorAll('*')) {
    if (!e.getClientRects().length || e.clientWidth <= 1 || e.clientHeight <= 1 || e.matches('input, textarea, select')) continue;
    const s = getComputedStyle(e);
    if (s.visibility === 'hidden' || s.textOverflow === 'ellipsis') continue;
    if (s.overflowX !== 'visible' && e.scrollWidth > e.clientWidth + 1 && !scrolls(e, s)) {
      out.push(`${name(e)} is ${e.scrollWidth} px wide inside its ${e.clientWidth} px`); named.add(e); continue;
    }
    const r = e.getBoundingClientRect();
    if (r.right > W + 1) {
      let p = e.parentElement, cut = null;
      while (p && p !== document.documentElement) {
        if (named.has(p)) { cut = 'named'; break; }
        if (getComputedStyle(p).overflowX !== 'visible') { cut = p; break; }
        p = p.parentElement;
      }
      if (cut !== 'named' && !(cut && scrolls(cut, getComputedStyle(cut)))) {
        out.push(`${name(e)} runs past the right edge to ${Math.round(r.right)} px`); named.add(e);
      }
    }
  }
  // At 400 px, a rules form's control cut inside its own box (STK-4079, Files' lifecycle.yml on a real team's rules): a
  // field's value or a button's words wider than the control shows them ("after_closec"), or a control the box around
  // it cuts at its edge ("Move dow" at the edge of a `.je-table` that scrolled in its box), which the reads above leave
  // to that box's scroll. A control wholly past the edge is a table scrolled, not a control cut.
  const control = (e) => `${e.tagName.toLowerCase()}${e.name ? `[name="${e.name}"]` : ''} "${String(e.value && !e.matches('button')
    ? e.value : (e.innerText || e.getAttribute('aria-label') || '')).trim().replace(/\s+/g, ' ').slice(0, 40)}"`;
  if (phone) for (const e of main.querySelectorAll('.form input, .form textarea, .form button')) {
    if (!e.getClientRects().length || e.matches('[type=checkbox], [type=radio], [type=hidden], [type=range], [type=color]')) continue;
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    if (s.visibility === 'hidden' || s.textOverflow === 'ellipsis' || r.width <= 1 || r.height <= 1) continue;
    if (e.scrollWidth > e.clientWidth + 1) { out.push(`${control(e)} is cut inside its own box: ${e.scrollWidth} px of text in ${e.clientWidth} px`); continue; }
    for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) {
      if (getComputedStyle(p).overflowX === 'visible') continue;
      const q = p.getBoundingClientRect();
      if ((r.left < q.left - 1 && r.right > q.left + 1) || (r.left < q.right - 1 && r.right > q.right + 1))
        out.push(`${control(e)} is cut by its box ${name(p).split(' "')[0]}: ${Math.round(r.left - q.left)} to ${Math.round(r.right - q.left)} px of ${Math.round(q.width)}`);
      break;
    }
  }
  const clips = new Map();                          // an element's box as its ancestors up to the card let it show
  const clip = (el, card) => {
    if (clips.has(el)) return clips.get(el);
    let box = [0, W];
    if (el !== card && el.parentElement) {
      const [l, r] = clip(el.parentElement, card), s = getComputedStyle(el.parentElement);
      box = [l, r];
      if (s.overflowX !== 'visible' && el.parentElement !== card) {
        const q = el.parentElement.getBoundingClientRect();
        box = [Math.max(l, q.left), Math.min(r, q.right)];
      }
    }
    clips.set(el, box);
    return box;
  };
  const drawn = (card) => {
    const spans = [], walk = document.createTreeWalker(card, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      let rects = [], el = n;
      if (n.nodeType === 3) {
        el = n.parentElement;
        if (n.data.trim()) { const g = document.createRange(); g.selectNodeContents(n); rects = [...g.getClientRects()]; }
      } else if (n.matches('img, svg, canvas, input, select, textarea, button, progress, meter, hr')) rects = [...n.getClientRects()];
      if (!rects.length || getComputedStyle(el).visibility === 'hidden') continue;
      const [l, r] = clip(el, card);
      for (const q of rects) if (q.width > 0 && q.height > 0 && q.right > l && q.left < r) spans.push([q.top, q.bottom]);
    }
    return spans.sort((a, b) => a[0] - b[0]);
  };
  // A run of sibling lines that say the same but for a clock (a time, a day, "3 min ago"): rows a screen should fold.
  const said = (e) => !(e.innerText || '').trim() ? null : [e.innerText, ...[...e.querySelectorAll('input, select, textarea')]
    .map((f) => (f.type === 'checkbox' || f.type === 'radio' ? String(f.checked) : f.value))].join(' | ').replace(/\b\d{1,2}:\d\d(:\d\d)?\b/g, '#')
    .replace(/\b\d{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b/g, '#')
    .replace(/\b\d+(?= (min|minutes?|h|hours?|days?)\b)/g, '#').trim();
  for (const list of main.querySelectorAll('*')) {
    if (list.childElementCount < REPEATS || list.matches('tr') || !list.getClientRects().length) continue;   // a row's cells: no lines
    let run = 0, last = null;
    for (const kid of [...list.children, null]) {
      const line = kid && kid.getClientRects().length && !getComputedStyle(kid).display.startsWith('inline');   // a word: none
      const now = line ? said(kid) : null;                                    // a line with no words of its own: none
      if (now && now === last) { run += 1; continue; }
      if (run >= REPEATS) out.push(`${name(list)} repeats one line ${run} times: "${last.replace(/\s+/g, ' ').slice(0, 60)}"`);
      run = now ? 1 : 0; last = now;
    }
  }
  for (const card of main.querySelectorAll('.card')) {
    if (!card.getClientRects().length) continue;
    const box = card.getBoundingClientRect();
    let at = box.top, run = 0;
    for (const [top, bottom] of [...drawn(card), [box.bottom, box.bottom]]) { run = Math.max(run, top - at); at = Math.max(at, bottom); }
    if (run > H) out.push(`${name(card)} runs blank for ${Math.round(run)} px`);
  }
  return out;
}"""
# A plain word broken inside, across two lines (STK-5638): a word of letters alone (a column's head, a label, a name)
# that its box is too narrow for. The page breaks a word only where it cannot fit (ui/src/theme.css), so a box too
# narrow for one shows it: an id, a path or a sha (with `_`, `/`, `.` or digits in it) may break anywhere, a plain word
# of up to 16 letters never. Text a screen reader alone reads (`sr-only`, a box 1 px wide) is not read.
WORD_BROKEN = r"""() => { const out = [];
  for (const root of document.querySelectorAll('[data-main], [data-drawer], [data-menu-drawer]')) {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const el = n.parentElement;
      if (!el || !el.getClientRects().length || el.closest('.sr-only') || el.getBoundingClientRect().width <= 1) continue;
      const re = /\S+/g;
      for (let m = re.exec(n.data); m; m = re.exec(n.data)) {
        const word = m[0].replace(/^[("']+|[)"',.;:!?]+$/g, '');
        if (!/^[A-Za-z]{2,16}$/.test(word)) continue;
        const at = m.index + m[0].indexOf(word), g = document.createRange();
        g.setStart(n, at); g.setEnd(n, at + word.length);
        const tops = new Set([...g.getClientRects()].filter((r) => r.width > 0).map((r) => Math.round(r.top)));
        if (tops.size > 1) out.push(`"${word}" breaks inside the word in ${el.tagName.toLowerCase()}${el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : ''}`);
      }
    }
  }
  return [...new Set(out)]; }"""
HISTORY_CONTROL = "WX-999"                            # the control issue: no request of the made week


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


@pytest.fixture(scope="module")
def made_weeks(tmp_path_factory):
    """made_weeks(name): a ledger of a made-up team's week up to the midnight before `MADE` (tests/test_reads.py
    `make_history`), which a page over it reads at (`pinned`): `week` 40 requests, `busy` 120, and `quiet` the 40 of a
    week that ended two days before, so its last day holds no run, refusal or ask (Nothing needs you, STK-3713). Made
    once a session, by the first xdist worker that asks, in the folder every worker of the session shares, under a lock:
    each worker making its own took about 25 s of the pages lane's one job."""
    import fcntl
    import os
    from test_reads import make_history, team_rules
    base = tmp_path_factory.getbasetemp()
    folder = (base.parent if os.environ.get("PYTEST_XDIST_WORKER") else base) / "made-weeks"
    folder.mkdir(exist_ok=True)
    start = MADE.replace(hour=0) - timedelta(days=7)

    def week(name: str) -> Path:
        path = folder / f"{name}.db"
        with open(folder / f"{name}.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not path.exists():
                led = SQLiteLedger(folder / f"{name}.making.db")
                make_history(team_rules(folder / name), led, {"week": 40, "busy": 120, "quiet": 40}[name], 7,
                             start - timedelta(days=2 if name == "quiet" else 0))
                led.db.close()
                (folder / f"{name}.making.db").rename(path)
        return path
    return week


# The team's agents (STK-3727, moved from tests/screens/test_agents.py so the scenarios take them too, STK-3974): three
# agent files, two skills on main and a routing.yml, and the board as the person's own sign-in reads them.
AGENT_FILES = {"Builder": ("Builds what an issue asks.", "[testing]"), "Planner": ("Splits a request into items.", "[]"),
               "Reviewer": ("Reviews each change before it merges.", "[testing]")}
AGENT_SKILLS = {"testing": "How we test a change before it merges.", "release-gates": "What a release must pass."}
AGENT_ROUTING = ("routes:\n  - {lane: runner, agent: Builder}\nseats:\n  build: [Builder, Planner]\nother_seat: lead\n"
                 "lend:\n  - {from: lead, to: build, max_hours: 5}\n")


def _agent_file(name: str) -> str:
    role, skills = AGENT_FILES[name]
    return f"---\nname: {name}\nrole: {role}\nmodel: claude-sonnet-5\nskills: {skills}\n---\nStart with `brief`.\n"


def _team_agents(work: Path) -> None:
    """The team's agent files and skills, committed on its rules repository's main and pushed."""
    (work / ".mandately" / "agents").mkdir()
    for n in AGENT_FILES:
        (work / ".mandately" / "agents" / f"{n.lower()}.md").write_text(_agent_file(n))
    for n, about in AGENT_SKILLS.items():
        (work / "skills" / n).mkdir(parents=True)
        (work / "skills" / n / "SKILL.md").write_text(f"---\nname: {n}\ndescription: {about}\n---\n{about}\n")
    sh(work, "git", "add", ".")
    sh(work, "git", "commit", "--quiet", "-m", "Three agents and two skills")
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")


def _agents_on_board(multica, names) -> None:  # noqa: F811
    """The board as the person's own sign-in reads it: `names` online on shop-box, each with Mandately's tools; the
    Reviewer's instructions differ from its file."""
    live = {f"a-{n.lower()}": {"name": n, "model": "claude-sonnet-5", "description": AGENT_FILES[n][0],
                               "instructions": "Old words.\n" if n == "Reviewer" else "Start with `brief`.\n",
                               "skills": [{"name": x} for x in yaml.safe_load(AGENT_FILES[n][1])]} for n in names}
    from mandately.cli import mcp
    multica.routes.update({
        "/api/agents": [{"id": k, "name": v["name"], "runtime_id": "r-1"} for k, v in live.items()],
        **{f"/api/agents/{k}": v for k, v in live.items()},
        **{f"/api/agents/{k}/mcp-servers": [{"server_id": "m-1"}] for k in live},
        "/api/runtimes": [{"id": "r-1", "name": "shop-box", "status": "online", "provider": "claude"}],
        "/api/skills": [{"id": "s-1", "name": "testing", "config": {}}],
        "/api/workspaces/ws-wexby/mcp-servers": [{"id": "m-1", "name": mcp.NAME, "config": dict(mcp.SERVER)}]})


def _no_one_waits(path: Path, now: datetime.datetime) -> None:
    """Nothing needs you: the quiet week with every open request and ask closed, as a quiet day leaves it, and each
    project at a stage the default pack has (make_history files them at `build`, which it lacks: a stuck project)."""
    from mandately.core import checks
    led = SQLiteLedger(path)
    try:
        for row in list(led.rows()):
            if row.closed is None and row.kind in ("request", "ask"):
                row.closed, row.state = now, "done" if row.kind == "request" else "answered"
                led.put(row)
            elif row.id.startswith(checks.PROJECT) and row.state == "build":
                row.state = "new_development"
                led.put(row)
    finally:
        led.db.close()


def _launch_in_development(path: Path, rules: Path, now: datetime.datetime) -> None:
    """Busy: Launch moved by Ann's word three days ago to new development, a stage the default pack has, where it waits
    on `live`, as core/projects.py records a move; Growth stays at `build`, which make_history files it at and the pack
    lacks (Projects' stuck project)."""
    from mandately.core import checks, projects
    from mandately.core.ledger import Transition
    led = SQLiteLedger(path)
    try:
        row = led.get(f"{checks.PROJECT}Launch")
        assert row is not None and row.state == "build", row
        at, row.state, row.updated = now - timedelta(days=3), "new_development", now - timedelta(days=3)
        led.put(row)
        led.record(Transition(row.id, at, row.state, OWNER, "person", from_state="build", event="stk-3974:launch",
                              verdict="proceed", rule=policy.load(rules).rule(projects.MOVED),
                              reason="Ann Smith moved Launch on the page: it moves from build to New development."))
        led.set_mark(f"{projects.TO_WRITE}Launch", row.state)       # the block on the board says build until written
    finally:
        led.db.close()


def _runner_job(path: Path, rules: Path, now: datetime.datetime) -> None:
    """One job the runner took on the made week's last day, as runner/jobs.py `Runner` records it (test_reads
    `make_runner` keeps its build the same way): the Builder's on WX-3, in the builders zone, done in 9 minutes."""
    from mandately.core import engine
    from mandately.core.events import Actor
    from mandately.runner import jobs, zones
    pol = policy.load(rules)
    led = SQLiteLedger(path)
    try:
        runner = jobs.Runner(None, pol, led, jobs.LedgerJobs(led), ["agent"], name="shop-box",
                             zones=tuple(zones.load(rules)))
        job = jobs.Job.read({"id": "j-build-3", "issue": "WX-3", "agent": "Builder", "zone": "builders",
                             "scope": ["wexby/api:src/*"]})
        builder, began = Actor("Builder", "Builder", "agent"), now - timedelta(hours=13)
        engine.apply(runner._event("run.started", job, builder, began), pol, led)
        engine.apply(runner._event("run.finished", job, builder, began + timedelta(minutes=9), outcome="ok", minutes=9,
                                   usage=[{"model": "claude-opus-5-5", "input_tokens": 60000, "output_tokens": 8000}]),
                     pol, led)
    finally:
        led.db.close()


# Busy holds the long data real ledgers hold (STK-3738's parity read on a real one; STK-3997): a health finding with a long
# name (word_runs), one `close.held` row a watch pass on WX-3 as a ledger written before the engine recorded it once
# holds, twelve rights beyond the three words in people.yml, three alerts sources in connections.yml, and in
# lifecycle.yml a reaction whose rows each hold their own terms and a real team's long list of reactions, long terms
# and reasons (STK-4079: at 400 px its terms' table cut "after_closec" and "Move dow" at the edge of the box it scrolled
# in). Each drew past its box, or line after line, while the page itself never scrolled sideways.
BUSY_RIGHTS = ("on_call", "rotate_keys", "audit", "erase", "sign_off", "page_owner", "mute_alert", "lend_seat",
               "keep_box", "open_box", "close_incident", "deploy_docs")       # none of them a word the engine reads
# Busy's agent account with no agent file, which the ledger's push names, as a team's stack named its 11 while
# Company listed them by id (STK-4017)
BUSY_AGENT = ("multica-agent:5c0a7e11-4b2d-4e8a-9f31-0d6c2b7a9e54", "Scout")
BUSY_ALERTS = """alerts:
  - kind: probe
    probes:
      - {url: https://api.wexby.example/health, expect: healthy, name: The api is down}
      - {url: https://wexby.example/, name: The website is down}
    project: Operations
  - {kind: sentry, org: wexby, url: https://de.sentry.io, environment: production, project: Operations}
  - {kind: grafana, url: https://wexby.grafana.net, key_labels: [environment], project: Operations}
"""
BUSY_REACTION = """  built:
    rows:
      - {when: [state_entered, "kind in [request, build]", "state is in_review", run_since, not paused, not on_hold,
                not waits_elsewhere, not reviewed_at_head], then: nobody, why: a run of whom it would reach started since}
      - {when: [state_entered, "kind in [request, build]", "state is in_review", not paused, not on_hold,
                not waits_elsewhere, not run_going, not reviewed_at_head], then: wake Reviewer, why: work handed in}
    within_h: 1
  committed: {when: [run_committed, "state in [done, cancelled]", "work in [in_progress, in_review]", not paused,
                     not on_hold, not run_going], then: wake Reviewer, why: a run ended with a commit nobody reviewed,
              after_min: 12}
  reply: {when: [wait_replied, not on_hold, not parked, not after_open, not ask_open, not command], then: wake Reviewer,
          why: a person replied to work that waits on a person, within_h: 1}
  reminder: {when: [state_entered, kind is ask, state is open], then: wake asked,
             why: an ask open a day reminds the people it is for, after_min: 1440}
  agents: {when: [agents_differ], then: ask owner, why: the board's agents differ from their files on main,
           after_min: 20, details: "cd /srv/wexby && mand agents push --yes, on the server that runs the watch"}
"""                                              # a real team's, at the default pack's state names
BUSY_HELD = 90                                   # one a minute, the passes of an hour and a half


def busy_files(people: str) -> dict[str, str]:
    """The busy team's rules files beside the scenario's: `people` with BUSY_RIGHTS and BUSY_AGENT's account, the
    alerts and the reaction."""
    extra = "".join(f"  {r}: [bo@wexby.test]\n" for r in BUSY_RIGHTS)
    lifecycle = (policy.DEFAULT_PACK / "lifecycle.yml").read_text()
    at = lifecycle.index("\nreactions:\n") + len("\nreactions:\n")
    assert people.count("\nagents:") == 1 and people.count("reviewer@wexby.test]") == 1
    people = people.replace("reviewer@wexby.test]", f"reviewer@wexby.test, '{BUSY_AGENT[0]}']")
    return {"people.yml": people.replace("\nagents:", "\n" + extra.rstrip("\n") + "\nagents:", 1),
            "lifecycle.yml": lifecycle[:at] + BUSY_REACTION + lifecycle[at:]}


def _busy_lines(path: Path, now: datetime.datetime) -> None:
    """Busy's long ledger lines: a run the Builder's word woke that read its brief (13,624 output tokens, as the Planner's
    on STK-2506), WX-3 held from closing on every pass for BUSY_HELD minutes, its reason naming a clock, and BUSY_AGENT
    pushed to the board by Ann a day before."""
    import dataclasses
    from mandately.core import agents, closing
    from mandately.core.events import Actor
    from mandately.core.ledger import Transition
    led = SQLiteLedger(path)
    try:
        scout = agents.parse(f"{BUSY_AGENT[1].lower()}.md", f"---\nname: {BUSY_AGENT[1]}\nrole: Reads the alerts.\n"
                             "model: claude-sonnet-5\n---\nStart with `brief`.\n")
        agents.pushed(scout, BUSY_AGENT[0], None, now - timedelta(days=1), Actor(OWNER, "Ann Smith", "person"), led)
        run = next(r for r in led.rows(kind="run") if r.closed is not None)
        ended = now - timedelta(hours=3)
        led.put(dataclasses.replace(run, id=f"{run.id}-woken", opened=ended - timedelta(minutes=6), updated=ended,
                                    closed=ended, data={**run.data, "woken_by": "word", "usage": [
                                        {"model": "claude-opus-5-5", "input_tokens": 41000, "output_tokens": 13624}]}))
        row = led.get("board:WX-3")
        assert row is not None
        began = now - timedelta(hours=5)
        for n in range(BUSY_HELD):
            led.record(Transition(row.id, began + timedelta(minutes=n), row.state, "mandately", "agent",
                                  from_state=row.state, event=f"{row.id}@held:busy:{n}", rule=closing.HELD,
                                  reason=f"Not closed after wexby/api#3 merged: WX-61 closed {n} min ago, and 120 min "
                                         "after a sub-issue closed more of its work may still be filed."))
    finally:
        led.db.close()


def made_incidents(work: Path, path: Path, upto: str, start: datetime.datetime) -> datetime.datetime:
    """The incidents the watch filed itself (tests/test_reads.py `make_incidents`) for the scenario `upto` of Work >
    Incidents, replayed from `start` into the ledger at `path` over the rules in `work`; returns its last pass's time.
    Moved here from tests/screens/test_incidents.py `incidents_srv` (STK-3974) so the Busy scenario takes them too."""
    from test_reads import make_incidents
    led = SQLiteLedger(path)
    try:
        return make_incidents(work, led, upto, start)[1]
    finally:
        led.db.close()


# The keys `make_incidents` files and replays that the busy made week holds already, and theirs in Busy (STK-3974).
BUSY_INCIDENT_KEYS = {"WX-59": "WX-959", "WX-100": "WX-9100", "WX-101": "WX-9101", "WX-102": "WX-9102"}


def _busy_incidents(path: Path, scratch: Path, monkeypatch, now: datetime.datetime) -> None:
    """Busy: Work > Incidents' "A shift stands" (`made_incidents`: a critical Sentry incident untriaged with the sev1
    shift it raised, a Grafana one whose fix is in review, one resolved), its last pass a minute before `now`. Made in a
    ledger of its own, as the watch with a board that takes writes would act on the whole busy week, then moved into
    the busy one row by row, its keys the week holds renamed (BUSY_INCIDENT_KEYS); of its marks, the shift's post."""
    import dataclasses
    from mandately.core.ledger import Transition
    from test_reads import INCIDENT_CONNECTIONS
    keys = re.compile(r"\b(" + "|".join(map(re.escape, BUSY_INCIDENT_KEYS)) + r")\b")

    def moved(obj, times):
        d = json.loads(keys.sub(lambda m: BUSY_INCIDENT_KEYS[m.group(1)],
                                json.dumps(dataclasses.asdict(obj), default=lambda t: t.isoformat())))
        return {**d, **{k: datetime.datetime.fromisoformat(d[k]) for k in times if d[k] is not None}}

    scratch.mkdir()
    work = _team_rules(scratch, monkeypatch, {"connections.yml": INCIDENT_CONNECTIONS})
    made_incidents(work, scratch / "incidents.db", "A shift stands", now - timedelta(minutes=14))
    src, led = SQLiteLedger(scratch / "incidents.db"), SQLiteLedger(path)
    try:
        for row in src.rows():
            new = Row(**moved(row, ("opened", "updated", "closed")))
            assert led.get(new.id) is None, f"the busy week holds {new.id} already"
            led.put(new)
        for t in sorted(src.transitions(), key=lambda t: t.at):
            led.record(Transition(**{**moved(t, ("at",)), "hash": ""}))
        for name, value in src.marks("shift:").items():
            led.set_mark(keys.sub(lambda m: BUSY_INCIDENT_KEYS[m.group(1)], name),
                         keys.sub(lambda m: BUSY_INCIDENT_KEYS[m.group(1)], value))
        led.db.commit()
    finally:
        src.db.close()
        led.db.close()


@pytest.fixture
def scenario_files() -> dict[str, str]:
    """Rules files a test adds to its scenario's team, by name (none here): a test parametrizes it with its own."""
    return {}


# What each scenario's team holds beside the default pack, so a screen's frames show the data its checks are about
# (STK-3974): the agents, their skills and routing.yml's seats (Agents), zones.yml with each zone's keys by name (Runner),
# a budget with a task cap where Reports > Spend draws one Warned and one Past its cap, and the stack's signing key
# (Record > Export) everywhere but the first run.
SPEND_CAPS = "caps:\n  agents: {month: 120, task: 4, warn: 0.8}\n"  # the made week's runs: about 106 USD, WX-3 4.4
SPEND_CAPPED = ("Rules on", "Busy")              # Warned (the week's 106 of 120), Past its cap (the busy week's 341)
# AGENT_ROUTING in the current format (what `mand upgrade` makes of it), so Upgrade rewrites connections.yml alone
SCENARIO_ROUTING = (f"format: {policy.RULES_FORMAT}\n"
                    "routes:\n  - {when: [lane is runner], then: Builder, why: lane runner}\n"
                    "seats:\n  build: [Builder, Planner]\nother_seat: lead\n"
                    "lend:\n  - {from: lead, to: build, max_hours: 5}\n")
# The first run's setup check: main lets a change merge without the merge check, as `mand ready` words it (cli/ready.py
# `protection`), so Integrations' banner and its Merge check card say the same piece (STK-3977: a made-up `merge_check`
# piece named the merge check first while its card said "Not checked yet").
FIRST_GAP = ready_cli.Piece("protection", "Branch protection", "missing",
                            "wexby/api lets a change merge to main without mandately/merge-check",
                            "On your stack's page, an owner opens Integrations, Merge check, and presses Require it on "
                            "main.", "unprotected")
NO_RUNNER_JOB = ("First run", "Nothing needs you")   # no ledger rows yet; its last day holds no run
NO_BASELINE = ("First run", "Signed out")          # the history pass not done yet, and a page that reads nothing


@pytest.fixture
def scenario(request, tmp_path, monkeypatch, multica, made_weeks, scenario_files):  # noqa: F811
    """The page in one scenario of SCN_ROWS, over the default pack with test_reads' people (Ann the owner, Bo with
    release, go and ship, Cara with no right), the team's agents on a board the sign-in reads, a board whose control
    issue is WX-999, `scenario_files` and, where the test asks for a `scenario_rows` fixture, the rows it writes into
    the ledger (`scenario_rows(path, now)`) before the page serves it: (server, the token that signs in, or None for
    Signed out). Laptop is Rules on's stack with `mand admin` pointed at it in front (`_laptop`). It reads at `MADE`,
    ticking (`pinned`)."""
    from test_reads import RECORD_SIGNER, RUNNER_ZONES
    name = request.param
    files = {"connections.yml": (
        f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n  writes: true\n"
        "git:\n  kind: github\n  repos: [wexby/api, wexby/web]\n"), "zones.yml": RUNNER_ZONES,
        "routing.yml": SCENARIO_ROUTING}
    if name in SPEND_CAPPED:
        files["prices.yml"] = (policy.DEFAULT_PACK / "prices.yml").read_text() + SPEND_CAPS
    if name == "Busy":                                  # the long data of a real ledger (STK-3997)
        from test_reads import PEOPLE as TEAM
        files |= busy_files(TEAM.replace("format: 1", f"format: {policy.RULES_FORMAT}"))
        files["connections.yml"] += BUSY_ALERTS
    work = _team_rules(tmp_path, monkeypatch, {**files, **scenario_files})
    _team_agents(work)
    _agents_on_board(multica, AGENT_FILES)
    folder = work / ".mandately"
    state = tmp_path / "state"
    state.mkdir()
    if name != "First run":                             # the first run: no ledger rows yet
        shutil.copy(made_weeks({"Busy": "busy", "Nothing needs you": "quiet"}.get(name, "week")), state / "ledger.db")
    if name == "Nothing needs you":
        _no_one_waits(state / "ledger.db", MADE)
    elif name == "Busy":
        _launch_in_development(state / "ledger.db", folder, MADE)
        _busy_lines(state / "ledger.db", MADE)
    if "scenario_rows" in request.fixturenames:          # rows a test adds to its scenario (tests/test_phone.py)
        request.getfixturevalue("scenario_rows")(state / "ledger.db", MADE)
    if name not in NO_BASELINE:                         # the history pass done: the made week's baseline
        _baseline(state, folder)
    if name not in NO_RUNNER_JOB:
        _runner_job(state / "ledger.db", folder, MADE)
    if name == "Busy":
        _busy_incidents(state / "ledger.db", tmp_path / "incidents", monkeypatch, MADE)
    env = {**ENV, "MULTICA_SERVER_URL": multica.url}
    if name != "First run":                             # the key's path and signer, as deploy/.env names them
        env |= {"MANDATELY_EXPORT_KEY": str(tmp_path / "the-teams-key"), "MANDATELY_EXPORT_SIGNER": RECORD_SIGNER}
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", env,
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"), state=state)
    srv.ledger, srv.rules, srv.name = state / "ledger.db", folder, name
    srv.token = None if name == "Signed out" else "tok-cara" if name == "No right" else "tok-ann"
    pinned(srv, MADE)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if name != "First run":
        _history_pass(srv)                              # the watch read the board just now
        keep_board(srv, multica)
    h = sign_in(srv, "tok-ann")[0]
    if name == "Watch week":
        _word(srv, h, "watch")
    elif name == "First run":                           # day 1 of the watch week, the setup check's first gap on top
        led = SQLiteLedger(srv.ledger)
        try:
            ready_cli.record(led, [FIRST_GAP], "host", srv.keeper.clock())
        finally:
            led.db.close()
        _word(srv, h, "watch")
    elif name == "Hold stands":
        _word(srv, h, "hold")
    elif name == "A connection down":
        _late(srv, 22, board_unread=True)
    elif name == "Reading · as of":                     # each screen stored, then the ledger moved: served as stored
        for path in kept_routes():
            call(srv, "GET", path, headers=h)
        srv.keeper.settle()
        assert call(srv, "POST", "/api/word", {"issue": "WX-3", "text": "go"}, headers=h)[0] == 200
    if name == "Laptop":                                # mand admin on a laptop, pointed at this stack (UI35)
        yield from _laptop(srv, work)
        return
    yield srv
    srv.shutdown()
    srv.server_close()


def laptop_line(url: str) -> str:
    """The banner's line under the header on mand admin signed in to a stack (ui/src/shell/Bar.tsx), as the page
    reads it."""
    return f"This page is mand admin on your machine, pointed at your stack at {url.rstrip('/')}."


def on_laptop(srv, page) -> None:
    """The one banner the Laptop scenario adds (UI35): under the header, it says this is mand admin, pointed at the
    stack, a sentence whose command and address alone are code (copy/voice.md). Every screen else is the stack's frame.
    In the app it is a state of the header's pill: its popover says it, and closes again."""
    if srv.name == "Laptop":
        app = page.evaluate("location.pathname") not in ("/", "/index.html")
        if app:                                         # the app says it in the header's pill, whose popover holds it
            page.locator("[data-watch-open]").click()
        where = page.locator(("[data-watch-says]" if app else "[data-banners]") + " [data-banner=laptop] .banner-h")
        assert where.inner_text() == laptop_line(srv.stack.url)
        assert where.locator("code").all_inner_texts() == ["mand admin", srv.stack.url.rstrip("/")]
        if app:
            page.keyboard.press("Escape")
            page.locator("[data-watch-says]").wait_for(state="detached")


def laptop_sign_in(srv, token: str = "tok-ann") -> dict:
    """Sign in to the stack through `mand admin` on the laptop (`_laptop`): the headers of a later call to it."""
    head = {"X-Mand-Token": "t0ken"}
    status, _, data = call(srv, "POST", "/api/sign-in", {"token": token}, headers=head)
    assert status == 200 and data["token"] == "t0ken" and data["laptop"]["stack"] == srv.stack.url.rstrip("/"), data
    return head


# The header as the page reads it, but what says this is mand admin on a laptop (the banner, `[data-banner=laptop]`, and
# the pill's `laptop` part) and Go to's field.
HEADER_BUT_WHERE = """(() => { const t = document.querySelector("header.top").cloneNode(true);
  t.querySelectorAll("[data-banner=laptop], [data-goto]").forEach((e) => e.remove());
  // the pill says how the stack runs after the rules' state, its parts joined by " · " (shell/Bar.tsx STATES):
  // "laptop" is the where, as the banner was, so the part goes and the rest stays as the shell joined it
  t.querySelectorAll("[data-watch-badge]").forEach((b) => { const parts = b.textContent.split(" · ");
    const kept = parts.filter((x) => x.trim().toLowerCase() !== "laptop");
    if (kept.length < parts.length) b.lastChild.textContent = kept.join(" · "); });
  return t.textContent.replace(/\\s+/g, " ").trim(); })()"""


# An age the page words from the clock when it draws ("just now", "6 minutes ago"): the two pages draw seconds apart.
AGE = re.compile(r"\b(just now|an? (minute|hour) ago|\d+ (seconds?|minutes?|hours?) ago)(?![a-z])")   # the header's
# text runs on into the next part's ("2 minutes agoAS", the avatar's initials): no word boundary after the age there


def same_as_stack(laptop: "_Frames", stack: "_Frames", view: str) -> list[str]:
    """The Laptop scenario's done-when (STK-3976): `view` as mand admin draws it, signed in to its stack, equals the
    same view on that stack's own page, Rules on's, but the laptop's banner under the header, each age read as one. What
    differs, else []."""
    stack.show(view)
    wrong = []
    for what, read in (("[data-main]", lambda p: p.locator("[data-main]").inner_text()),
                       ("the header", lambda p: p.evaluate(HEADER_BUT_WHERE))):
        a, b = (AGE.sub("<age>", read(f.page)) for f in (laptop, stack))
        if a != b:
            pairs = [(x, y) for x, y in zip(a.splitlines(), b.splitlines()) if x != y] or [(a[-80:], b[-80:])]
            wrong.append(f"{what} differs from the stack's page: {pairs[0][0]!r} beside {pairs[0][1]!r}")
    return wrong


def _laptop(stack, work: Path):
    """`mand admin` in the rules' checkout, pointed at `stack` (cli/laptop.py), standing in for it: the frames sign in
    through it as Ann, and `stack` is the stack's page itself, for a test's own calls there."""
    held = laptop.Stack(stack.url.rstrip("/"))
    srv = admin.serve(work, 0, token="t0ken", announce=lambda _: None, stack=held)
    srv.name, srv.token, srv.stack, srv.held, srv.pinned = stack.name, stack.token, stack, held, True
    srv.ledger, srv.rules, srv.keeper = stack.ledger, stack.rules, stack.keeper
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv
    finally:
        for s in (srv, stack):
            s.shutdown()
            s.server_close()


def _baseline(state: Path, rules: Path) -> None:
    """The baseline (`mand baseline`) the watch's state folder records, measured over the made week as
    tests/screens/test_reports.py measures it: the header's First run ends once it is there."""
    from mandately.core import metrics
    led = SQLiteLedger(state / "ledger.db")
    try:
        start = min(r.opened for r in led.rows(kind="request"))
        m = metrics.measure(policy.load(rules), led, start, start + timedelta(days=7))
    finally:
        led.db.close()
    (state / "baseline.json").write_text(json.dumps({**m, "window": {
        "from": start.isoformat(), "to": (start + timedelta(days=7)).isoformat(), "weeks": m["weeks"]}}))


NOT_SCREENS = ("version", reads.LINEAGE, reads.PASSED)     # read_store's keys that hold no screen, and `aside:` ones


def kept_routes() -> list[str]:
    """The call of every read the page keeps: the rules forming, and each screen's (`page.Screen.kept`)."""
    return ["/api/forming", *(k.route for s in page.found() for k in s.kept)]


def _team_rules(tmp_path: Path, monkeypatch, files: dict[str, str]) -> Path:
    """The rules repository a stack's page copies from main: the default pack with test_reads' people (Ann the owner, Bo
    with release, go and ship, Cara with no right) and `files`, committed as Ann and pushed to its origin."""
    from test_reads import PEOPLE as TEAM
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": OWNER, "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": OWNER}.items():
        monkeypatch.setenv(k, v)
    origin, work = tmp_path / "rules.git", tmp_path / "rules"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(work))
    folder = work / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    (folder / "people.yml").write_text(TEAM.replace("format: 1", f"format: {policy.RULES_FORMAT}"))  # current: only
    #                                                                     what a scenario writes is older
    for name, text in files.items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_text(text)
    sh(work, "git", "add", ".")
    sh(work, "git", "commit", "--quiet", "-m", "The rules from mand init")
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")
    return work


# The page over made trains: Work > Ships' four scenarios, and Overview's failed ship.
@pytest.fixture
def ships(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the trains `make_trains` leaves after the scenario `request.param` (all four when not
    given), signed in as Ann (the owner) unless the test signs in as another."""
    from test_reads import PINNED, SHIP_CONNECTIONS, SHIP_STEPS, SHIP_YML, make_trains
    upto = getattr(request, "param", SHIP_STEPS[-1])
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": SHIP_CONNECTIONS, "ship.yml": SHIP_YML})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        _, last = make_trains(work, led, upto, PINNED)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", upto, "tok-ann"
    pinned(srv, last)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


NO_EXIT = ('      exit: [live]          # people use it: it moves on to business as usual\n'
           '      who: {"*": owner}\n')


@pytest.fixture
def projects_board(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page in the board scenario `request.param` (In work when not given): tests/screens/test_projects.py
    `PROJECT_SCENARIOS`, and any screen's test over the made board."""
    from test_reads import PINNED, make_matrix
    name = getattr(request, "param", "In work")
    pack = (policy.DEFAULT_PACK / "playbooks.yml").read_text()
    assert NO_EXIT in pack
    files = {"connections.yml": (f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n"
                                 "  writes: true\ngit:\n  kind: github\n  repos: [wexby/api, wexby/web]\n")}
    work = _team_rules(tmp_path, monkeypatch, {**files, "playbooks.yml": pack.replace(NO_EXIT, "")}
                       if name == "A stage with no exit" else files)
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        if name != "No project yet":
            make_matrix(work, led, PINNED)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name = state / "ledger.db", work / ".mandately", name
    srv.token = "tok-cara" if name == "Read only" else "tok-ann"
    pinned(srv, PINNED)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _history_pass(srv)                                  # the watch read the board just now, as the board shows it
    yield srv
    srv.shutdown()
    srv.server_close()


def _history_pass(srv) -> None:
    from test_words import Quiet
    led = SQLiteLedger(srv.ledger)
    try:
        now = srv.keeper.clock()
        watch.run_once(no_filing(policy.load(srv.rules)), led, Quiet(), start=now - timedelta(minutes=5), now=now,
                       control_issue=HISTORY_CONTROL)
    finally:
        led.db.close()


def keep_board(srv, multica) -> None:  # noqa: F811
    """The board's agents as the watch keeps them for the page after a pass (cli/agents.py `keep_board`, STK-5469)."""
    from mandately.cli import agents as agents_cli
    from mandately.cli.signin import board_reader
    led = SQLiteLedger(srv.ledger)
    try:
        agents_cli.keep_board(board_reader(multica.url, "wexby")("tok-ann"), led, float("-inf"), print)
    finally:
        led.db.close()


def _word(srv, h: dict, text: str) -> None:
    assert call(srv, "POST", "/api/word", {"issue": HISTORY_CONTROL, "text": text}, headers=h)[0] == 200, text
    _history_pass(srv)


# The browser's Date at the page's clock (`pinned`), its timers left as they are: Playwright's `clock.install` fakes the
# timers too, and a json-editor change on the Files view then fired after it was left (a console error on Settings >
# You, First run).
SHIFTED = """(() => { const ahead = %f, D = Date;
  class Shifted extends D { constructor(...a) { if (a.length) super(...a); else super(D.now() + ahead); }
                            static now() { return D.now() + ahead; } }
  window.Date = Shifted; })();"""
# The browser's Date held at one instant, the page's clock frozen there (`_Frames(frozen=True)`): the docs' figures, so a
# frame drawn again from the same app and the same week is the same frame (STK-4798).
FROZEN = """(() => { const at = %f, D = Date;
  class Frozen extends D { constructor(...a) { if (a.length) super(...a); else super(at); } static now() { return at; } }
  window.Date = Frozen; })();"""


# What the shell reads for itself, not a screen: its session, the rules' state, the menu's counts, the watch's pill, the
# words said, the push (shell/, lib/session.ts).
SHELL_READS = {"session", "state", "counts", "watch", "words", "events", "seen"}


def _route(answer) -> str:
    """An answer's route and query, as the page asked for it: `file?path=lifecycle.yml`."""
    return answer.url.split("/api/", 1)[-1]


class ReadLeftOpen(UserWarning):
    """A read of a framed page still open when `_Frames` stopped waiting for it (`_left_open`)."""


class _Frames:
    """One page in one scenario: opens each view, waits until its reads are in, checks it and saves its frame."""

    BODY_WAIT = 10.0                                 # seconds `bodies` waits, at most, for the answers it reads

    def __init__(self, srv, browser, width: int, scheme: str, into: list[Path], session: str | None = None,
                 frozen: bool = False):
        self.srv, self.width, self.scheme, self.into = srv, width, scheme, into
        # reduced motion: the theme then draws a drawer or a toast in place at once (src/theme.css), so a frame and its
        # check read the page as it settles, never mid-slide
        self.page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce")
        if session:                                     # a stack's session already held (the Laptop's own, `_laptop`)
            self.page.context.add_cookies([{"name": "mand_session", "value": session, "url": srv.url}])
        self.errors: list[tuple[str, str]] = []        # (what, the address it came from)
        self.answers: list = []
        self.open: dict = {}                         # each read open now -> when it started (time.monotonic)
        self.started = 0                             # reads started since the page opened
        self.began: dict = {}                        # each read -> `started` as it started
        self.ended: dict = {}                        # each read that ended -> whether its body came in full (`bodies`)
        self.moved = 0                               # `started` as the view shown now moved in (`_move`); 0: it loaded
        self.drawn = 0                               # `started` once that view was drawn (`_move`); 0: it loaded
        self.before: set = set()                     # the routes the view before read (`show`)
        p = self.page
        # the page's own speed (ui/src/lib/speed.ts) answered here: its time to content kept nowhere, and nothing read
        # ahead, so a frame holds its view's own reads alone (tests/screens/test_reports.py reads /api/seen itself)
        p.route("**/api/seen", lambda r: r.fulfill(status=200, content_type="application/json",
                                                   body='{"kept": true, "warm": []}'))
        p.on("pageerror", lambda e: self.errors.append((str(e), "")))
        p.on("request", lambda r: self._count(r, 1))
        p.on("requestfinished", lambda r: self._count(r, -1, whole=True))
        p.on("requestfailed", lambda r: self._count(r, -1))
        p.on("response", lambda r: "/api/" in r.url and self.answers.append(r))
        p.on("console", self._console)                 # from the first load on: the sign-in and the first screen too
        if frozen:                                     # the page's clock held at the server's (`FROZEN`)
            p.add_init_script(FROZEN % (srv.keeper.clock().timestamp() * 1000))
        elif getattr(srv, "pinned", False):            # the page's clock, ticking from it (`pinned`)
            ahead = (srv.keeper.clock() - datetime.datetime.now(datetime.timezone.utc)).total_seconds() * 1000
            p.add_init_script(SHIFTED % ahead)
        p.goto(srv.url)
        if srv.token:                                   # mand admin on a laptop holds its one session for any tab
            p.wait_for_selector("[data-sign-in], [data-main][data-shown] .studio h1")
            if p.locator("[data-sign-in]").count():
                p.fill("#mand-token", srv.token)
                p.click("button[type=submit]")
        p.wait_for_selector("[data-sign-in]" if srv.name == "Signed out" else "[data-main][data-shown] .studio h1")
        self._quiet()
        # The page's load, the sign-in and the first screen's reads: only the session's 401 before the sign-in is the
        # page's design (/api/session answers it to a page signed out).
        self.load = [f"console: {e}" for e, url in self.errors
                     if not ("status of 401 " in e and url.split("?")[0].endswith("/api/session"))]
        self.errors.clear()

    def _console(self, m) -> None:
        if m.type == "error":
            self.errors.append((m.text, (m.location or {}).get("url", "")))

    def _count(self, r, by: int, whole: bool = False) -> None:
        """A read starts or ends (`whole`: its body came in full). A new document in the main frame (a load) ends every
        read the one before had open: those get neither `requestfinished` nor `requestfailed`, so one in flight at a
        load stayed open for the rest of the test and each later view waited its waits out (CI on #529: two cases past
        the 240 s limit)."""
        if by > 0 and r.is_navigation_request() and r.frame == self.page.main_frame:
            for cut in self.open:
                self.ended.setdefault(cut, False)    # its body will not come in: `bodies` does not wait for it
            self.open.clear()
        if by < 0:
            self.ended[r] = whole
        if r.resource_type in ("fetch", "xhr") and "/api/events" not in r.url:     # the app's push stays open
            if by > 0:
                self.started += 1
                self.open[r], self.began[r] = time.monotonic(), self.started
            else:
                self.open.pop(r, None)

    def _left_open(self, wait: str, reads=None) -> None:
        """Each read still open when a wait ran out (every one open, or those of `reads`), named in the log (stderr, and
        a warning the run's summary lists): its method, path and age. Then let go, so one read that never ends costs one
        wait, not every later view's, and `bodies` does not wait for it again."""
        for r in list(self.open if reads is None else reads):
            at = self.open.pop(r, None)
            age = time.monotonic() - at if at is not None else time.time() - r.timing["startTime"] / 1000
            said = f"{wait}: {r.method} {r.url.split('/api/', 1)[-1][:80]} still open after {age:.1f} s"
            print(said, file=sys.stderr)
            warnings.warn(ReadLeftOpen(said))
            self.ended.setdefault(r, False)

    def _quiet(self) -> None:
        """Until no read is open, and none starts, for a tenth of a second: the screen drew what its reads answered. A
        screen starts its reads as it draws, so a longer wait only costs time: 47 tests frame about 1,340 screens. One
        wait of a tenth, not four of a fortieth: each wait is a round trip to Playwright's driver, about 15 ms on CI on
        top of the wait (a headless case made 834 of them). Ten seconds at most, as before."""
        for _ in range(100):
            if not self.open:
                started = self.started
                self.page.wait_for_timeout(100)
                if not self.open and self.started == started:
                    return
            else:
                self.page.wait_for_timeout(25)
        self._left_open("the screen's reads")

    def _move(self, view: str) -> bool:
        """To a view's address inside the app, as its own links move: the address pushed and the app's router following
        it (`popstate`), with no load, then the waits `open_view` makes. A page's first view is a full load at its
        address (`open_view`), and test_ui_shell's address, back and forward and deep-link cases open each cold. A load a
        view cost about 1.2 s of the pages lane's time (the app's start, its session read), a move a few tens of ms.
        Whether the screen read its own anew: a read the app keeps from a screen before is not read again, and the
        frame's checks (a number with no "as of") read what this screen's reads answered, so with none the view is
        loaded in full instead, as before."""
        p = self.page
        self.moved = self.started       # the reads begun so far: `show`'s look at the page just before brought their events in
        p.evaluate("(to) => { history.pushState(history.state, '', to + location.hash); "
                   "dispatchEvent(new PopStateEvent('popstate', { state: history.state })); }", address(view))
        p.locator(f"[data-main][data-shown='{view}'] .studio h1, [data-main][data-shown^='{view}:'] .studio h1").first.wait_for()
        p.locator("[data-main] [data-skeleton]").first.wait_for(state="detached")
        self.drawn = self.started
        self._quiet()
        return any(a.url.split("?")[0].split("/api/", 1)[-1] not in SHELL_READS
                   and "json" in (a.headers.get("content-type") or "") for a in self._own())

    def _own(self) -> list:
        """The answers to this view's reads. After a move, a read started before it is the screen before's, though it
        may answer after `show` cleared the answers: that screen's own timer (Setup check reads again every 20 s) can
        start one once the reads before were in, and a move, unlike a load, lets it finish. The screen before also stays
        shown a moment after the move (6 to 23 ms here, at load 5) and can start a read of its own route then, beside
        the new screen's first reads: a read of a route the view before read, started before this view was drawn, is
        the screen before's too (run 3 of 12: Setup check's at tick 19, lifecycle.yml's own at 20 to 23)."""
        def own(a) -> bool:
            began = self.began.get(a.request, self.moved + 1)
            return began > self.moved and not (began <= self.drawn and _route(a) in self.before)
        return [a for a in self.answers if own(a)]

    def show(self, view: str) -> None:
        """Open a view at its address in the app and wait until its reads are in, when no skeleton is left: moved to
        inside the app once a view's address loaded it (`_move`), else loaded (`open_view`)."""
        p, addr = self.page, opens().get(view, view)
        for _ in range(200):                             # a re-read it started just before: its answer is not this one's
            if not self.open:
                break
            p.wait_for_timeout(25)
        else:
            self._left_open("the view before's reads")
        self.before = {_route(a) for a in self.answers}  # the screen before's routes, for a read it starts as it goes
        self.answers.clear()                             # the screen before ended quiet: what comes now is this one's
        self.moved = self.drawn = 0                      # unless the view moves in (`_move`)
        if self.srv.name == "Signed out":                # the address names the screen; the sign-in stands for it
            p.goto(self.srv.url.split("#")[0].rstrip("/") + address(addr) + f"?frame={_slug(addr)}")
            p.wait_for_selector("[data-sign-in]")
        elif not (p.evaluate("document.getElementById('root') !== null") and self._move(addr)):   # the app's own root
            open_view(p, self.srv.url, addr, token=_own_token(self.srv.url))
        self.settle()

    def settle(self) -> None:
        """Until the screen's reads are in (`_quiet`), and each section's too: one built behind its page lands once the
        push names it (STK-5472), after the page went quiet."""
        self._quiet()
        if self.page.locator("[data-main] [aria-busy=true]").count():
            self.page.locator("[data-main] [aria-busy=true]").first.wait_for(state="detached", timeout=15000)
            self._quiet()

    def check(self, view: str) -> list[str]:
        """What is wrong with the screen drawn now: a page error, a horizontal scroll, content wider than its box, a card
        blank for more than a window or lines that repeat (`INSIDE`), a plain word broken inside (`WORD_BROKEN`), a number
        read from the ledger with no "as of", or a red alert `alerts` does not name for the scenario."""
        p, wrong = self.page, []
        if p.evaluate("document.documentElement.scrollWidth") > self.width:
            wrong.append(f"scrolls sideways: {p.evaluate('document.documentElement.scrollWidth')} px")
        phone = (p.viewport_size or {"width": self.width})["width"] < 800             # a test may resize it
        for root in ["[data-main]", *DRAWERS_OPEN(p)]:                                  # an open drawer: its own root
            wrong += p.evaluate(INSIDE, [phone, root])
        wrong += p.evaluate(WORD_BROKEN)
        if self.srv.name != "Signed out":
            read = [a for a in self._own() if a.ok and "json" in (a.headers.get("content-type") or "")]
            as_of = any(isinstance(d, dict) and d.get("as_of") for d in self.bodies(read))
            shows = re.search(r"\d", p.locator("[data-main]").inner_text())          # an empty state shows none
            if as_of and shows and p.locator("[data-main] [data-as-of]").count() == 0:
                wrong.append("reads the ledger and says no as of")
            given = alerts().get((self.srv.name, view), ())
            wrong += [f"alert: {a}" for a in p.locator("[data-main] p.status.bad, [data-drawer] p.status.bad").all_inner_texts()
                      if not any(g in a for g in given)]
        if self.srv.name == "No right":
            wrong += [f"changes with no right: {c}" for c in self.changes(view)]
        by = refused()
        refused_ = by.get((self.srv.name, view), by.get((self.srv.name, None)))
        wrong += [f"console: {e}" for e, _ in self.errors if not (refused_ and f"status of {refused_} " in e)]
        self.errors.clear()
        return wrong

    def bodies(self, answers):
        """Each answer's JSON in turn, or None: one the page read as text, one that failed or a load cut, or one whose
        body did not come in full (`requestfinished`) within `BODY_WAIT` seconds, which is named as `_left_open` names a
        read and let go. An answer is kept as soon as its headers come in (`answers`), and Playwright's
        `Response.json()` waits with no bound for the rest of its body: one that never ended held a case until the
        240 s guard (CI on mandately#540, STK-4364). One wait for them all, so a read left open costs one wait."""
        until = time.monotonic() + self.BODY_WAIT
        for a in answers:
            r = a.request
            while r not in self.ended and time.monotonic() < until:
                self.page.wait_for_timeout(25)
            if r not in self.ended:
                self._left_open("the check's read of its answer", [r])
            if not self.ended[r]:
                yield None
                continue
            try:
                yield a.json()
            except Exception:  # noqa: BLE001 - an answer the page read as text, or one already gone
                yield None

    def body(self, answer):
        """One answer's JSON, or None (`bodies`)."""
        return next(self.bodies([answer]))

    def changes(self, view: str) -> list[str]:
        """The enabled controls on the screen drawn now that start a change (`CHANGES`), each fold opened for the read
        (a control under any fold counts) and closed again after it, as the frame was saved."""
        p = self.page
        # every fold open by its own button (the kit's Fold, Advanced on it, a rules form's keys), a fold in a fold too,
        # then closed again as the frame was saved; one that reads as it opens (`data-fold-reads`) stays
        closed = "[data-main] .adv-h[aria-expanded=false], [data-main] button[data-fold][aria-expanded=false]"
        for _ in range(5):
            if not p.evaluate("(sel) => { const bs = [...document.querySelectorAll(sel)].filter((b) => "
                              "!b.closest('[data-fold-reads]')); bs.forEach((b) => { "
                              "b.setAttribute('data-opened-by-check', ''); b.click(); }); return bs.length; }", closed):
                break
            self._quiet()
        found = p.evaluate(CHANGES_ON, CHANGES.pattern)
        p.evaluate("() => [...document.querySelectorAll('[data-opened-by-check]')].reverse().forEach((b) => { "
                   "b.removeAttribute('data-opened-by-check'); if (b.getAttribute('aria-expanded') === 'true') b.click(); })")
        self._quiet()
        return found

    def save(self, name: str) -> None:
        """One screenshot, written to each folder someone reads (`kept`): the whole page where someone collects the
        frames (MAND_SHOTS_DIR), else the window, where a whole page costs twice the time of a window. On CI, with no
        MAND_SHOTS_DIR, no one does, and no frame is taken (STK-5449)."""
        into = [folder for folder in self.into if kept(folder)]
        if not into:
            return
        shot = self.page.screenshot(full_page=len(self.into) > 1)
        for folder in into:
            (folder / f"{name}-{_slug(self.srv.name)}-{self.width}-{self.scheme}.png").write_bytes(shot)


def _watch_since_the_week_began(srv) -> datetime.datetime:
    from mandately.core import control
    led = SQLiteLedger(srv.ledger)
    try:
        start = min(r.opened for r in led.rows(kind="request"))
        led.db.execute("UPDATE transitions SET at = ? WHERE row_id = ? AND rule = ?",
                       (start.isoformat(), f"board:{HISTORY_CONTROL}", control.WATCH))
        led.db.commit()
        assert control.levers(HISTORY_CONTROL, led).watching.at == start
    finally:
        led.db.close()
    return start


def _lifecycle_edit(text: str) -> str:
    new = text.replace("in_review: {owner: reviewer, category: started}", "in_review: {owner: reviewer, timeout_h: 2}", 1)
    assert new != text
    return new


def _ids_shown(page, ids) -> list[str]:
    """The people.yml ids of `ids` a screen shows: a person who signed in reads by name (cli/common.py `renamed_in`,
    STK-3829), so for them it is []."""
    text = page.locator("[data-main]").inner_text()
    return [i for i in ids if i in text]


def kept(folder: Path) -> bool:
    """Whether someone reads a frame written to `folder`: MAND_SHOTS_DIR always, where a person collects the frames for
    an issue; any other folder (a test's tmp_path) only off CI, where a person may open it. A CI run throws its tmp_path
    away and no case reads those frames, so there a frame for one is not taken (STK-5449: 0.6 to 1.1 runner-minutes a
    run)."""
    import os
    collect = os.environ.get("MAND_SHOTS_DIR")
    return not os.environ.get("CI") or bool(collect) and Path(folder).resolve() == Path(collect).resolve()


def snap(page, path: Path, **kw) -> None:
    """`page.screenshot(path=path, **kw)` where someone reads it (`kept`), else nothing."""
    if kept(Path(path).parent):
        page.screenshot(path=str(path), **kw)


def _shots(tmp_path) -> list[Path]:
    import os
    folders = [tmp_path / "frames"]
    if os.environ.get("MAND_SHOTS_DIR"):
        folders.append(Path(os.environ["MAND_SHOTS_DIR"]))
    for f in folders:
        f.mkdir(parents=True, exist_ok=True)
    return folders


def element_frame(page, el, path):
    """An element's frame as the page draws it at full length, from the window's top: a frame of the element alone
    scrolls a tall one, and the shell's top bar, fixed in the window at 400 px, then covers rows in the middle of it
    (STK-4144, after STK-4350)."""
    box = el.evaluate("e => { scrollTo(0, 0); const r = e.getBoundingClientRect(); "
                      "return { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height }; }")
    page.screenshot(path=str(path), full_page=True, clip=box)
