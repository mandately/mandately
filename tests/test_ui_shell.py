"""The app's shell on the kit (ui/src/shell/, the UI kit's plan, STK-4284 "Shell"), in a
browser: every agreed address opens its view; back, forward and reload; an old `#view=`, `#file=` or `#list=` address
opens its new one; mand admin's own token stays in the address; a deep link survives the sign-in; a session that ends
under a background read or the push shows the sign-in; the menu's counts are there at first paint and follow the push.

The shell keeps the hooks the tests wait on: `[data-main][data-shown='<view>'] .studio h1`, a view's id (`area:inbox`)
and the menu's `.side [data-view]` items. These cases hold the shell, not a screen.
"""
from __future__ import annotations

import re

import pytest
import yaml

import stack_page
from mandately.cli import admin, events, page, signin
from mandately.core import policy, selection
from stack_page import made_weeks, scenario, scenario_files, server, word_said  # noqa: F401 (mand admin on this machine, token t0ken, on test_signin's repo; the scenarios)
from test_signin import PEOPLE, call, multica, repo, sh, stack  # noqa: F401

# an example address for each view with a part, and the view it opens
EXAMPLES = {"issue:page:<key>": ("/issues/WX-3", "issue:page:WX-3"),
            "lib:roles:roles/<file>": ("/agents/roles/builder.md", "lib:roles:roles/builder.md"),
            "lib:agents:agents/<file>": ("/agents/builder.md", "lib:agents:agents/builder.md"),
            "file:<path>": ("/settings/files/roles/builder.md", "file:roles/builder.md"),
            "area:integrations:<key>": ("/settings/integrations/sentry", "area:integrations:sentry"),
            "area:projects:<name>": ("/projects/launch", "area:projects:launch"),
            "area:loops:<loop>": ("/flows/loops/schedule%3Areport", "area:loops:schedule:report")}    # a loop's page
OPENS = {"area:record": ("/record/ledger", "area:record:ledger")}      # an address that opens another
KIT = set(page.KIT_PATHS)


def _shown(pg, view: str, timeout: float = 15000):
    pg.locator(f"[data-main][data-shown='{view}'] .studio h1").wait_for(timeout=timeout)


def _local(browser, server, path: str, width: int = 1280):  # noqa: F811
    pg = browser.new_page(viewport={"width": width, "height": 900})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and pg.errors.append(m.text))
    port = server.server_address[1]
    pg.goto(f"http://127.0.0.1:{port}{path}{'&' if '#' in path else '#'}token=t0ken")
    return pg


def _token_kept(pg) -> bool:
    return pg.evaluate("new URLSearchParams(location.hash.slice(1)).get('token')") == "t0ken"


def test_every_agreed_address_opens_its_view_in_the_shell(browser, server):  # noqa: F811
    pg = _local(browser, server, "/overview")
    _shown(pg, "area:overview")
    for view, path in page.paths().items():
        if view in KIT:
            continue
        path, shown = EXAMPLES.get(view) or OPENS.get(view) or (path, view)
        if "<" in path:                                 # a drawer's item (`/projects/<name>`): a sample in its place
            path, shown = re.sub(r"<[a-z]+>", "sample", path), re.sub(r"<[a-z]+>", "sample", shown)
        pg.goto(f"http://127.0.0.1:{server.server_address[1]}{path}#token=t0ken")
        _shown(pg, shown)
        assert pg.evaluate("location.pathname") == path, view
        assert _token_kept(pg), view
    assert pg.errors == []
    pg.close()


def test_back_forward_and_reload_keep_the_screen_and_the_token(browser, server):  # noqa: F811
    pg = _local(browser, server, "/overview")
    _shown(pg, "area:overview")
    for view in ("area:loops", "area:roles", "area:company:zones"):   # Flows and Company behind Settings and flows
        stack_page.menu_item(pg, view).click()
        _shown(pg, view)
        assert pg.locator(f".side [data-view='{view}']").get_attribute("aria-current") == "page"
        assert _token_kept(pg)
        assert pg.evaluate("document.activeElement.matches('[data-main] [data-page-heading]')"), view
    pg.go_back()
    _shown(pg, "area:roles")
    pg.go_back()
    _shown(pg, "area:loops")
    pg.go_forward()
    _shown(pg, "area:roles")
    pg.reload()
    _shown(pg, "area:roles")
    assert pg.evaluate("location.pathname") == "/agents/roles" and _token_kept(pg)
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/agents/roles/builder.md#token=t0ken")
    _shown(pg, "lib:roles:roles/builder.md")        # a role's file is drawn under Roles
    assert pg.locator(".side [data-view='area:roles']").get_attribute("aria-current") == "page"
    assert pg.errors == []
    pg.close()


@pytest.mark.parametrize("old, path, view", [
    ("view=area%3Ainbox", "/inbox", "area:inbox"),
    ("view=issue:page:WX-3", "/issues/WX-3", "issue:page:WX-3"),
    ("view=area%3Acompany%3Apeople", "/settings/company/people", "area:company:people"),
    ("view=lib%3Aroles%3Aroles%2Fbuilder.md", "/agents/roles/builder.md", "lib:roles:roles/builder.md"),
    ("file=lifecycle.yml", "/settings/files/lifecycle.yml", "file:lifecycle.yml"),
    ("list=roles", "/agents/roles", "area:roles"),
])
def test_an_old_address_opens_its_new_one_and_keeps_the_token(browser, server, old, path, view):  # noqa: F811
    port = server.server_address[1]
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(f"http://127.0.0.1:{port}/#token=t0ken&{old}")                # a bookmark of today's page, at `/`
    _shown(pg, view)
    assert pg.evaluate("location.pathname") == path and _token_kept(pg)
    assert "view=" not in pg.url and "file=" not in pg.url
    pg.close()


def test_the_address_mand_admin_prints_opens_its_home_issues_and_the_brand_goes_back_there(browser, server):  # noqa: F811
    """`/` with the token, as `mand admin` prints it, opens a laptop's home (Issues, `home: "laptop"` in its screen.json)
    at its own address, the token kept; the brand in the header goes back there from another screen."""
    pg = _local(browser, server, "/")
    _shown(pg, "flow:request")
    assert pg.evaluate("location.pathname") == "/flows/issues" and _token_kept(pg)
    pg.locator(".side [data-view='area:loops']").click()
    _shown(pg, "area:loops")
    pg.locator("[data-home]").click()
    _shown(pg, "flow:request")
    assert pg.evaluate("location.pathname") == "/flows/issues" and _token_kept(pg)
    assert pg.errors == []
    pg.close()


def test_mand_admin_with_no_token_in_its_address_says_where_to_find_it(browser, server):  # noqa: F811
    pg = browser.new_page()
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/inbox")
    assert pg.locator("[data-main] p.status.bad").inner_text() == ("This address has no token. Open the address mand "
                                                                   "admin printed in your terminal.")
    pg.close()


def test_at_a_phones_width_the_menu_folds_behind_menu_and_a_pick_folds_it_again(browser, server):  # noqa: F811
    pg = _local(browser, server, "/flows/loops", width=400)
    _shown(pg, "area:loops")
    assert not pg.locator(".side").is_visible()
    assert pg.locator("[data-phone-note]").inner_text().startswith("Read Flows here.")
    pg.locator("[data-menu]").click()
    assert pg.locator("[data-menu]").get_attribute("aria-expanded") == "true"
    pg.locator(".side [data-view]").first.wait_for()                       # the menu draws with its counts
    assert pg.locator(".side").get_attribute("data-menu-shown") == "settings"   # the menu Loops is in, the same tree
    pg.locator(".side [data-menu-swap=work]").click()                     # Back to work
    items = pg.locator(".side .top-l [data-view]").evaluate_all("els => els.map((e) => e.dataset.view)")
    assert items[:2] == ["area:inbox", "area:overview"]                    # on a phone Inbox comes first
    pg.locator(".side [data-view='area:inbox']").click()
    _shown(pg, "area:inbox")
    assert not pg.locator(".side").is_visible()
    assert pg.evaluate("document.documentElement.scrollWidth") <= 400
    pg.close()


# --- the frame of every screen (STK-5188, the Shell and MenuSize boards) ---------------------------------------------
# The header and the menu stay put and the page scrolls the window, not a box inside it, so find in page, back and
# forward and the keys keep working; on a wide screen the menu sits under the header (`--shell-top`, the header's height)
# and scrolls on its own only when it is taller than the window.
FRAME = """() => { const h = document.querySelector('header.top').getBoundingClientRect();
  const m = document.querySelector('.menu-col'), r = m.getBoundingClientRect();
  return { scrolled: scrollY, header: h.top, under: r.top - h.bottom, past: r.bottom - innerHeight,
           own: m.scrollHeight > m.clientHeight, boxes: [...document.querySelectorAll('.app, .layout, [data-main]')]
             .filter((e) => e.scrollHeight > e.clientHeight + 1 && getComputedStyle(e).overflowY !== 'visible').length }; }"""
ACCENT = """() => { const i = document.createElement('i'); i.style.color = 'var(--role-accent)'; document.body.append(i);
  const c = getComputedStyle(i).color; i.remove(); return c; }"""


def test_the_header_and_the_menu_stay_put_while_the_window_scrolls_the_page(browser, server):  # noqa: F811
    pg = _local(browser, server, "/agents/roles")
    pg.set_viewport_size({"width": 1280, "height": 800})
    _shown(pg, "area:roles")
    pg.locator(".side [data-view]").first.wait_for()
    pg.locator("[data-main]").evaluate("m => { const d = document.createElement('div'); "     # a page as long as any
                                       "d.style.setProperty('height', '3000px'); m.append(d); }")
    pg.locator("[data-main] [data-page-heading]").focus()
    pg.keyboard.press("PageDown")                                   # the keys scroll the window
    stack_page._until(lambda: pg.evaluate("scrollY") > 0, "Page Down scrolled the window")
    pg.wait_for_timeout(500)                                        # its smooth scroll ends
    pg.evaluate("scrollTo(0, 900)")
    f = pg.evaluate(FRAME)
    assert (f["scrolled"], f["header"], f["boxes"], f["own"]) == (900, 0, 0, False), f      # the whole menu fits
    assert abs(f["under"]) < 1 and f["past"] <= 1, f                 # under the header, down to the window's foot
    roles = pg.locator(".side [data-view='area:roles']").bounding_box()
    assert 0 < roles["y"] < 800 and roles["x"] < 280                # beside the page, scrolled 900 px
    line = pg.locator(".side [data-view='area:roles']").evaluate("a => getComputedStyle(a.closest('li')).borderLeftColor")
    assert line == pg.evaluate(ACCENT)                              # the page you are on marks its section's line
    pg.set_viewport_size({"width": 1280, "height": 400})            # a menu taller than the window scrolls on its own
    pg.evaluate("scrollTo(0, 900)")
    f = pg.evaluate(FRAME)
    assert f["own"] and f["scrolled"] == 900 and abs(f["under"]) < 1 and f["past"] <= 1, f
    pg.locator(".menu-col").evaluate("m => { m.scrollTop = m.scrollHeight; }")
    foot = pg.locator("[data-menu-swap=settings]").bounding_box()
    assert foot["y"] + foot["height"] <= 400 and pg.evaluate("scrollY") == 900   # its foot reached, the page left alone
    assert pg.errors == []
    pg.close()


@pytest.mark.parametrize("touch", [False, True])
def test_a_menu_line_is_32_px_with_a_mouse_and_44_on_touch(browser, server, touch):  # noqa: F811
    """The MenuSize board: a menu line 32 px and a section's heading 28 px with a mouse, so the whole menu fits a
    laptop's window; on touch both are a finger's 44 px (`@media (pointer: coarse)`). Settings and flows is 44 px."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, has_touch=touch, is_mobile=touch)
    pg = ctx.new_page()
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/agents/roles#token=t0ken")
    _shown(pg, "area:roles")
    pg.locator(".side [data-view]").first.wait_for()
    height = "els => [...new Set(els.map((e) => Math.round(e.getBoundingClientRect().height)))]"
    lines, heads = pg.locator(".side [data-view]").evaluate_all(height), pg.locator(".side .sec-h").evaluate_all(height)
    assert (lines, heads) == (([44], [44]) if touch else ([32], [28]))
    assert pg.locator("[data-menu-swap=settings]").bounding_box()["height"] == 44
    ctx.close()


# --- on the stack, signed in with Multica ---------------------------------------------------------------------------
def _stack_page(browser, stack, path: str, width: int = 1280):  # noqa: F811
    pg = browser.new_page(viewport={"width": width, "height": 900})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(stack.url.rstrip("/") + path)
    return pg


def _sign_in(pg, token: str = "tok-ann"):
    pg.locator("[data-sign-in]").wait_for()
    pg.fill("#mand-token", token)
    pg.click("button[type=submit]")


class _Reads:
    """The page's reads open now and how many started, its push (/api/events) left out, as stack_page `_Frames` counts
    them: a load ends the reads the page before had open, which get neither `requestfinished` nor `requestfailed`."""

    def __init__(self, pg):
        self.pg, self.open, self.started = pg, set(), 0
        pg.on("request", lambda r: self._count(r, 1))
        pg.on("requestfinished", lambda r: self._count(r, -1))
        pg.on("requestfailed", lambda r: self._count(r, -1))

    def _count(self, r, by: int) -> None:
        if by > 0 and r.is_navigation_request() and r.frame == self.pg.main_frame:
            self.open.clear()
        if r.resource_type not in ("fetch", "xhr") or "/api/events" in r.url:
            return
        if by > 0:
            self.started += 1
            self.open.add(r)
        else:
            self.open.discard(r)

    def through(self, act) -> None:
        """`act` (a sign-in, a reload), then until the page has read what it reads after its first content: its time to
        content and the views it reads ahead (lib/speed.ts: GET /api/seen, then each warm view's read), every read
        answered and none started for a quarter of a second. A session ended before that meets one of those background
        reads (POST /api/seen was still open at the sign-out on an idle box), which shows the sign-in in place before
        the case's own step: the menu's click then waits 30 s on a menu the sign-in replaced (STK-5605)."""
        with self.pg.expect_response(lambda r: r.request.method == "GET" and r.url.split("?")[0].endswith("/api/seen")):
            act()
        for _ in range(60):
            started = self.started
            self.pg.wait_for_timeout(250)
            if not self.open and self.started == started:
                return
        raise AssertionError(f"the page's reads still open after 15 s: {sorted(r.url for r in self.open)}")


def _signed_out_on_the_stack(stack, pg):  # noqa: F811
    """End the page's session on the stack, as Sign out elsewhere or its day ending would."""
    cookie = next(c for c in pg.context.cookies() if c["name"] == signin.COOKIE)
    head = {"Cookie": f"{signin.COOKIE}={cookie['value']}"}
    _, _, me = call(stack, "GET", "/api/session", headers=head)
    assert call(stack, "POST", "/api/sign-out", headers={**head, "X-Mand-Token": me["token"]})[0] == 200


def test_a_deep_link_survives_the_sign_in(browser, stack):  # noqa: F811
    pg = _stack_page(browser, stack, "/work/ships")
    _sign_in(pg)
    _shown(pg, "area:ships")
    assert pg.evaluate("location.pathname") == "/work/ships"
    you = pg.locator("[data-who-open]")              # its name is the words it shows: axe label-content-name-mismatch
    assert you.get_attribute("aria-label") is None
    assert pg.get_by_role("button", name="Ann Smith owner · signed in with Multica", exact=True).count() == 1
    assert pg.errors == []
    pg.close()


def test_a_session_that_ends_under_the_push_or_a_background_read_shows_the_sign_in_in_place(browser, stack,
                                                                                            monkeypatch):  # noqa: F811
    monkeypatch.setattr(events, "BEAT", 0.5)
    pg = _stack_page(browser, stack, "/inbox")
    reads = _Reads(pg)
    reads.through(lambda: _sign_in(pg))                         # so the push, not a background read, meets the end
    _shown(pg, "area:inbox")
    _signed_out_on_the_stack(stack, pg)                         # the push says so at its next beat
    pg.locator("[data-sign-in] [data-sign-in-status][data-sign-in-scenario='signed_out']").wait_for(timeout=10000)
    assert pg.locator("[data-sign-in-status]").inner_text() == "You are signed out. Sign in with Multica again."
    assert pg.evaluate("location.pathname") == "/inbox"
    _sign_in(pg)
    _shown(pg, "area:inbox")
    pg.route("**/api/events*", lambda r: r.abort())            # no push now (its `?since=` too): the next read meets the 401
    reads.through(pg.reload)                                    # the case's read, not one the page reads ahead
    _shown(pg, "area:inbox")
    _signed_out_on_the_stack(stack, pg)
    stack_page.menu_item(pg, "area:loops").click()              # the header's read, as the screen changes
    pg.locator("[data-sign-in] [data-sign-in-scenario='signed_out']").wait_for(timeout=10000)
    assert pg.evaluate("location.pathname") == "/flows/loops"   # the screen asked for opens after the sign-in
    _sign_in(pg)
    _shown(pg, "area:loops")
    pg.close()


def test_the_menus_counts_are_there_at_first_paint_and_follow_the_push(browser, stack, repo, monkeypatch):  # noqa: F811
    monkeypatch.setattr(events, "BEAT", 0.5)
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    pg = _stack_page(browser, stack, "/settings/company/people")
    _sign_in(pg)
    pg.locator(".side [data-view]").first.wait_for()
    people = pg.locator(".side [data-view='area:company:people'] .count")
    assert people.inner_text() == "2" and pg.locator(".side [data-view='area:loops'] .count").count() == 1
    pg.evaluate("window.notReloaded = true")
    (repo / ".mandately" / "people.yml").write_text(PEOPLE.replace("ship: []", "ship: [cara@wexby.test]"))
    sh(repo, "git", "commit", "--quiet", "-am", "Cara may ship")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(repo, "git", "fetch", "--quiet", "origin")
    call(stack, "GET", "/api/session")                         # the stack copies the merged rules (cli/admin.py)
    stack.passed()                                              # the watch's pass: the page asks again, pushed
    for _ in range(100):
        if people.inner_text() == "3":
            break
        pg.wait_for_timeout(100)
    assert people.inner_text() == "3"
    assert pg.evaluate("window.notReloaded === true")                                  # no reload
    pg.close()



# --- the app after idle (STK-4453): a push gone quiet starts again, a call ends at its limit --------------------------
# A connection can die with no close the page sees: a laptop asleep, an SSH tunnel dropping a quiet connection. The
# push's watchdog (lib/events.ts) ends a stream quiet for QUIET_MS and starts it again, and at once when the page is
# shown again or back online after a beat; every call has a limit (lib/api.ts). The page's clock is Playwright's
# (`clock.install`), moved on as a laptop's lid opening (`fast_forward`); the stack's own clock is left alone.
QUIET_MS, BEAT_MS = 40_000, 15_000
LOST = "The page lost Mandately's stack. Reload it in a minute."
CARA = "[data-people] [data-person='cara@wexby.test']"


def _quiet_push(monkeypatch):
    """The stack's push as a dead connection leaves it: each stream says its open line, as the stack does, then nothing,
    no beat and no route, until the test ends (the event it gives). The streams opened, by count."""
    import json
    import threading
    gone, opened = threading.Event(), []

    def quiet(write, hub, route_of, counts, signed_out, beat=None, **_):
        opened.append(1)
        write(b"data: " + json.dumps({"open": True, "counts": counts()}).encode() + b"\n\n")
        gone.wait(120)
    monkeypatch.setattr(events, "stream", quiet)
    return gone, opened


def _people_page(browser, stack):  # noqa: F811
    """Settings > Company > People on the stack, signed in, the page's clock Playwright's: Cara holds no right yet."""
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.clock.install()
    pg.goto(stack.url.rstrip("/") + "/settings/company/people")
    _sign_in(pg)
    pg.locator("[data-people] [data-person]").first.wait_for()
    assert pg.locator(".side [data-view='area:company:people'] .count").inner_text() == "2"
    pg.evaluate("window.notReloaded = true")
    return pg


def _cara_may_ship(stack, repo, may: bool = True):  # noqa: F811
    """Cara gets the ship right (or loses it), merged, and the watch's pass says so (the rules moved): on the push the
    page asks again for what it shows."""
    (repo / ".mandately" / "people.yml").write_text(PEOPLE.replace("ship: []", "ship: [cara@wexby.test]") if may else PEOPLE)
    sh(repo, "git", "commit", "--quiet", "-am", "Cara may ship" if may else "Cara may not ship")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(repo, "git", "fetch", "--quiet", "origin")
    call(stack, "GET", "/api/session")                         # the stack copies the merged rules (cli/admin.py)
    stack.passed()


def _reads(pg, cara: bool, count: str):
    """The People screen and the menu read the stack anew, with no reload: Cara's row there or not, and the count."""
    pg.locator(CARA).wait_for(state="attached" if cara else "detached", timeout=10000)
    for _ in range(100):
        if pg.locator(".side [data-view='area:company:people'] .count").inner_text() == count:
            break
        pg.wait_for_timeout(100)
    assert pg.locator(".side [data-view='area:company:people'] .count").inner_text() == count
    assert pg.evaluate("window.notReloaded === true")


def test_a_push_gone_quiet_starts_again_and_the_screen_reads_what_changed_meanwhile(browser, stack, repo,
                                                                                    monkeypatch):  # noqa: F811
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    gone, opened = _quiet_push(monkeypatch)
    pg = _people_page(browser, stack)
    try:
        _cara_may_ship(stack, repo)
        pg.wait_for_timeout(1000)
        assert pg.locator(CARA).count() == 0 and len(opened) == 1          # the dead stream said nothing of it
        pg.clock.fast_forward(QUIET_MS - 5_000)                              # quiet, under the limit: still waiting
        pg.wait_for_timeout(500)
        assert pg.locator(CARA).count() == 0 and len(opened) == 1
        pg.clock.fast_forward(6_000)                                         # past it: ended and started again
        _reads(pg, True, "3")
        assert len(opened) == 2 and pg.errors == []
    finally:
        gone.set()
        pg.close()


def test_a_page_shown_again_or_back_online_starts_a_quiet_push_again_at_once(browser, stack, repo,
                                                                             monkeypatch):  # noqa: F811
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    gone, opened = _quiet_push(monkeypatch)
    pg = _people_page(browser, stack)
    shown = "document.dispatchEvent(new Event('visibilitychange'))"
    try:
        pg.evaluate(shown)                                                   # a stream just opened: kept
        pg.wait_for_timeout(500)
        assert len(opened) == 1
        _cara_may_ship(stack, repo)
        pg.clock.fast_forward(BEAT_MS + 1_000)                               # over a beat, under the watchdog
        pg.evaluate(shown)                                                   # the laptop's lid opened
        _reads(pg, True, "3")
        assert len(opened) == 2
        _cara_may_ship(stack, repo, may=False)
        pg.clock.fast_forward(BEAT_MS + 1_000)
        pg.evaluate("window.dispatchEvent(new Event('online'))")             # the network is back
        _reads(pg, False, "2")
        assert len(opened) == 3 and pg.errors == []
    finally:
        gone.set()
        pg.close()


def test_a_call_that_never_answers_ends_at_its_limit_as_a_lost_stack(browser, stack):  # noqa: F811
    held, pushed = [], []
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.clock.install()
    pg.route("**/api/inbox*", lambda r: held.append(r))              # the Inbox's read meets a dead connection
    # and so does the push: a line naming /api/inbox (the keeper's first re-read, late on a busy runner) would read
    # the Inbox again past its limit, and the alert would go with the new call (STK-4541, mandately#594 pages 2/6)
    pg.route("**/api/events*", lambda r: pushed.append(r))
    try:
        pg.goto(stack.url.rstrip("/") + "/inbox")
        _sign_in(pg)
        _shown(pg, "area:inbox")
        for _ in range(100):
            if held:
                break
            pg.wait_for_timeout(100)
        lost = pg.locator("[data-main] [role=alert]", has_text=LOST)
        pg.clock.fast_forward(25_000)                                    # under the limit: still reading
        pg.wait_for_timeout(500)
        assert held and lost.count() == 0
        pg.clock.fast_forward(6_000)                                     # past it: said as a lost stack
        lost.wait_for(timeout=10000)
        assert pg.errors == []
    finally:
        pg.unroute("**/api/inbox*")
        pg.unroute("**/api/events*")
        pg.close()


# --- the push's reads again, batched (STK-5468, lib/events.ts): once a second, none while hidden ----------------------
WINDOW_MS = 1_000
HIDDEN = ("Object.defineProperty(document, 'hidden', {configurable: true, get: () => %s}); "
          "document.dispatchEvent(new Event('visibilitychange'))")


def test_moves_said_together_read_the_screen_once_and_a_hidden_page_reads_none_until_shown(browser, stack):  # noqa: F811
    """Three passes said in a burst, each changing what the People screen reads (a mark it names, cli/company.py), read
    its read once, as the window's timer fires; while the page is hidden a pass reads nothing, however long, and the
    screen reads once as it is shown again."""
    from mandately.core.ledger import SQLiteLedger
    pg = _people_page(browser, stack)
    asked = []
    pg.on("request", lambda r: asked.append(r.url) if "/api/company" in r.url else None)

    def moved(n: int) -> None:
        led = SQLiteLedger(stack.ledger)
        try:
            led.set_mark("ui:word:test", str(n))                           # a change the screen reads, then the pass says so
        finally:
            led.db.close()
        assert stack.passed()

    def reads(n: int) -> None:
        for _ in range(100):
            if len(asked) >= n:
                break
            pg.wait_for_timeout(100)
        pg.wait_for_timeout(500)
        assert len(asked) == n, asked
    try:
        pg.clock.pause_at(pg.evaluate("Date.now()") + 1)                  # the page's timers move only as the test says
        for n in range(3):
            moved(n)
            pg.wait_for_timeout(500)                                       # past the push's gather: a line each
        assert asked == []                                                 # three lines in, the window not past
        pg.clock.fast_forward(WINDOW_MS)
        reads(1)
        pg.evaluate(HIDDEN % "true")
        moved(3)
        pg.wait_for_timeout(1000)
        pg.clock.fast_forward(5 * WINDOW_MS)
        pg.wait_for_timeout(500)
        assert len(asked) == 1                                             # hidden: nothing read
        pg.evaluate(HIDDEN % "false")
        reads(2)
        assert pg.errors == []
    finally:
        pg.close()


# --- accessibility: axe on the states page and the shell -----------------------------------------------------------
AA = {"runOnly": {"type": "tag", "values": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]}, "resultTypes": ["violations"]}


def _axe(pg) -> list[str]:
    """Each WCAG 2.1 A or AA rule axe-core finds broken on the page, with the elements it names."""
    axe = pytest.importorskip("axe_playwright_python.sync_playwright", reason="pip install -e '.[site]'")
    found = axe.Axe().run(pg, options=AA).response["violations"]
    return [f"{v['id']}: {v['help']} ({', '.join(n['target'][0] for n in v['nodes'][:4])})" for v in found]


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [400, 1280])
def test_the_states_page_passes_axe(browser, server, scheme, width):  # noqa: F811
    pg = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/kit/states")
    pg.locator(".kit-form [data-schemapath]").first.wait_for()
    assert _axe(pg) == []
    pg.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_shell_passes_axe_on_mand_admin_and_the_stacks_sign_in(browser, server, stack, scheme):  # noqa: F811
    pg = _local(browser, server, "/flows/loops")
    pg.emulate_media(color_scheme=scheme)
    _shown(pg, "area:loops")
    pg.locator(".side [data-view]").first.wait_for()
    assert _axe(pg) == []
    pg.close()
    pg = _stack_page(browser, stack, "/inbox")
    pg.emulate_media(color_scheme=scheme)
    pg.locator("[data-sign-in]").wait_for()
    assert _axe(pg) == []
    _sign_in(pg)
    _shown(pg, "area:inbox")
    pg.locator(".side [data-view]").first.wait_for()
    assert _axe(pg) == []
    pg.close()


def test_a_test_opens_a_view_at_its_address_through_the_harness(browser, server):  # noqa: F811
    from stack_page import open_view
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    base = f"http://127.0.0.1:{server.server_address[1]}"
    for view in ("area:pull-requests", "issue:page:WX-3", "area:record", "area:company:words"):
        open_view(pg, base, view, token="t0ken")
    assert pg.evaluate("location.pathname") == "/settings/company/words"
    pg.close()


# --- one line: a badge, a chip or a header's control never wraps ---------------------------------------------------
# Wrapped: an element whose text, read as the browser lays it out, stands on more than one line. The headless check
# (tests/stack_page.py INSIDE) catches what is cut, never what wraps inside its box ("Rules on" stood as "Rule / on" in
# a squashed pill at 400 px, STK-4286's review). Words only a screen reader reads (`.sr-only`, `.sr`) are drawn nowhere.
WRAPPED = """(els) => els.filter((el) => el.getClientRects().length).flatMap((el) => {
  const rects = [];
  const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!n.textContent.trim() || n.parentElement.closest('.sr-only, .sr')) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    rects.push(...[...r.getClientRects()].filter((x) => x.width > 0 && x.height > 0));
  }
  if (!rects.length) return [];
  const top = Math.min(...rects.map((x) => x.top)), bottom = Math.max(...rects.map((x) => x.bottom));
  const line = Math.min(...rects.map((x) => x.height));
  return bottom - top > line * 1.5 ? [`${el.className.split(' ')[0] || el.tagName} '${el.innerText.trim()}'`] : [];
})"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_header_keeps_each_control_on_one_line_at_a_phones_width(browser, stack, scheme):  # noqa: F811
    pg = browser.new_page(viewport={"width": 400, "height": 900}, color_scheme=scheme)
    pg.goto(stack.url.rstrip("/") + "/work/pull-requests")
    _sign_in(pg)
    _shown(pg, "area:pull-requests")
    pg.locator("[data-watch-badge]").wait_for()
    head = "header.top .bar"
    assert pg.locator(f"{head} [data-goto-open]").get_attribute("aria-label") == ("Go to an issue, a screen, a "
                                                                                "setting or a word")
    for item in ("[data-home] img", "[data-watch-badge]", "[data-goto-open]", "[data-who-open]", "[data-menu]"):
        assert pg.locator(f"{head} {item}").is_visible(), item
    assert pg.locator(f"{head} .badge, {head} .chip, {head} button, {head} a").evaluate_all(WRAPPED) == []
    bar = pg.locator(head).bounding_box()
    assert bar["height"] < 80 and pg.evaluate("document.documentElement.scrollWidth") <= 400
    pg.locator("[data-goto-open]").click()                      # Go to opens over the row, its field focused
    pg.locator("[data-goto-q]:focus").wait_for()
    pg.keyboard.press("Escape")
    pg.locator("[data-goto-open]:focus").wait_for()             # closed, the focus back on its button
    pg.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_badge_or_chip_of_the_kit_wraps_at_a_phones_width(browser, server, scheme):  # noqa: F811
    pg = browser.new_page(viewport={"width": 400, "height": 900}, color_scheme=scheme)
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/kit/states")
    pg.locator(".kit-form [data-schemapath]").first.wait_for()
    found = pg.locator("[data-main] .badge, [data-main] .chip").evaluate_all(WRAPPED)
    assert pg.locator("[data-main] .badge").count() > 5 and found == []
    long = pg.locator('[data-state-cell="badge and chip"] .badge')    # a long badge is cut, all its words in its title
    assert long.get_attribute("title") == ("multica-agent:5c0a7e11-4b2d-4e8a-9f31-0d6c2b7a9e54-builder-with-a-name-"
                                           "longer-than-its-room")
    pg.close()


# --- a table wider than a phone scrolls inside its own box --------------------------------------------------------
# The Table box's hook `table` was Tailwind's display utility too: the box was a CSS table, which never scrolls, and a
# wide table pushed the page sideways at 400 px (STK-4287, kit fix). src/theme.css keeps Tailwind from emitting it.
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_wide_table_scrolls_inside_its_box_and_the_page_never_sideways(browser, server, scheme):  # noqa: F811
    pg = browser.new_page(viewport={"width": 400, "height": 900}, color_scheme=scheme)
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/kit/states")
    pg.locator(".kit-form [data-schemapath]").first.wait_for()
    wide = pg.locator("[data-kit-wide]")
    assert wide.evaluate("e => getComputedStyle(e).display") != "table"
    assert wide.evaluate("e => e.scrollWidth > e.clientWidth")
    assert pg.evaluate("document.documentElement.scrollWidth") == pg.evaluate("document.documentElement.clientWidth")
    pg.close()


# --- the header says how the stack runs in its pill, and each problem in one line -----------------------------------
WRITES = ("Rules on, writes off for the board.", "connections.yml keeps the board's writes off, so Mandately posts nothing. "
          "Rules on needs writes: true, by pull request.")
WATCH = ("The watch has not read the board yet.", "Nothing is lost: events wait on the board. Check that the stack is up, "
         "or run mand ready.")


def test_how_the_stack_runs_is_in_the_pill_which_opens_the_banners_words(browser, stack):  # noqa: F811
    pg = _stack_page(browser, stack, "/inbox")
    _sign_in(pg)
    _shown(pg, "area:inbox")
    pill = pg.locator("[data-watch-badge]")
    pill.wait_for()
    assert pill.inner_text() == "Rules on · writes off"
    assert pg.locator("header [data-banners] [data-banner='writes']").count() == 0      # no banner of its own
    pg.locator("[data-watch-open]").click()
    item = pg.locator("[data-watch-says] [data-banner='writes']")
    item.wait_for()
    assert item.get_attribute("role") == "status"
    assert (item.locator(".banner-h").text_content(), item.locator(".banner-t").text_content()) == WRITES
    assert item.locator("[data-banner-rule]").text_content() == "Rule: connections.yml board.writes."
    pg.keyboard.press("Escape")
    item.wait_for(state="detached")
    pg.close()


@pytest.mark.parametrize("width", [1280, 400])
def test_a_problem_is_one_line_under_the_header_whose_details_say_what_to_do(browser, stack, width):  # noqa: F811
    pg = _stack_page(browser, stack, "/inbox", width=width)
    _sign_in(pg)
    _shown(pg, "area:inbox")
    line = pg.locator("header [data-banners] [data-banner='watch']")
    line.wait_for()
    toggle = line.locator("[data-banner-open]")
    assert line.get_attribute("role") == "alert" and line.locator(".banner-h").text_content() == WATCH[0]
    assert toggle.inner_text() == "Details" and toggle.get_attribute("aria-expanded") == "false"
    assert not line.locator(".banner-t").is_visible() and not line.locator("[data-banner-rule]").is_visible()
    toggle.click()
    assert toggle.get_attribute("aria-expanded") == "true" and line.locator(".banner-t").text_content() == WATCH[1]
    assert line.locator("[data-banner-rule]").text_content() == "Rule: schedule.yml limits.watch."
    assert line.locator("[data-banner-open]").evaluate_all(WRAPPED) == []      # the headline wraps, never Details
    assert pg.evaluate("document.documentElement.scrollWidth") <= width
    toggle.click()
    assert not line.locator(".banner-t").is_visible()
    pg.close()


def test_a_problem_says_its_sentence_once_and_the_watchs_hint_steps_back_for_it(browser, stack):  # noqa: F811
    pg = _stack_page(browser, stack, "/inbox")
    _sign_in(pg)
    _shown(pg, "area:inbox")
    pg.locator("[data-banner='watch']").wait_for()
    said = "the watch has not read the board yet"
    count = f"document.body.innerText.toLowerCase().split({said!r}).length - 1"
    assert pg.evaluate(count) == 1                              # the problem's line, not the hint beside the pill
    assert pg.locator("[data-watch-line]").count() == 1         # the line's hook stays
    pg.locator("[data-watch-open]").click()
    pg.locator("[data-watch-says] [data-banner='writes']").wait_for()
    assert pg.locator("[data-watch-says] [data-watch-sub]").count() == 0 and pg.evaluate(count) == 1
    pg.close()


@pytest.mark.parametrize("width", [1280, 400])
def test_a_hold_is_a_state_of_the_pill_whose_popover_says_who_said_it_with_release(browser, server, width):  # noqa: F811
    """A hold that stands is a state of the pill (shell.js `renderBar`): the pill names it, and its popover, inside
    `[data-watch]` as today's Release sat beside the pill, says who said hold and when, with Release, a person's word
    asked first (the states page's sample says it)."""
    pg = _kit_page(browser, server, width=width)
    cell = pg.locator("[data-state-cell='a hold, with Release'] [data-watch]")
    assert cell.locator("[data-watch-badge]").inner_text() == "Hold · new work waits"
    cell.locator("[data-watch-open]").click()
    says = cell.locator("[data-watch-says]")
    assert re.fullmatch(r"Ann Smith said hold at \d\d:\d\d", says.locator("[data-watch-sub]").inner_text())
    release = says.locator("[data-word=release]")
    release.get_by_role("button", name="Release").click()
    assert release.locator(".confirm .q").inner_text() == "Say release on WX-1? Agents get new items again."
    release.locator(".confirm .btn.primary").click()
    assert word_said(pg, release).startswith("You said release on WX-1 at ")
    assert pg.evaluate("document.documentElement.scrollWidth") <= width
    pg.keyboard.press("Escape")
    says.wait_for(state="detached")
    assert pg.errors == []
    pg.close()


# --- the headless frames: a view at its address, then each next one moved to inside the app (stack_page.py `_Frames`) --
def test_the_frames_load_the_first_view_at_its_address_and_move_to_the_next(browser, stack):  # noqa: F811
    stack.name, stack.token = "Rules on", "tok-ann"
    frames = stack_page._Frames(stack, browser, 1280, "light", [])
    p = frames.page
    try:
        frames.show("area:runner")
        assert p.evaluate("location.pathname") == "/agents/runner"
        assert frames.check("area:runner") == []
        # the owner's changes, Edit rules found inside its Advanced fold, which `changes` opened and closed again
        assert frames.changes("area:runner") == ["Add a zone", "Edit rules"]
        assert p.locator("[data-core=rn-zones] .adv-h").get_attribute("aria-expanded") == "false"
        p.evaluate("window.notReloaded = true")
        frames.show("area:spend")                                   # moved to, as the app's own links move: no load
        assert p.evaluate("location.pathname") == "/reports/spend" and p.evaluate("window.notReloaded === true")
        frames.show("area:runner")
        p.locator("[data-main][data-shown='area:runner'] .studio h1").wait_for()
        assert frames.check("area:runner") == []
    finally:
        p.close()


def test_the_headless_check_reads_an_open_drawer_beside_the_screen(browser, stack):  # noqa: F811
    """A drawer portals to the body (`[data-drawer]`): its refusal and its content cut at a phone's width are found as
    the screen's are."""
    stack.name, stack.token = "Rules on", "tok-ann"
    frames = stack_page._Frames(stack, browser, 400, "light", [])
    try:
        frames.show("area:spend")
        assert frames.check("area:spend") == []
        frames.page.evaluate("""() => { const d = document.createElement('div'); d.dataset.drawer = 'agent';
          d.innerHTML = '<p class="status bad">The board refused it.</p><div style="width: 900px; overflow: hidden">'
            + '<p style="width: 1200px">' + 'a wide line of words '.repeat(12) + '</p></div>';
          document.body.append(d); }""")
        found = frames.check("area:spend")
        assert "alert: The board refused it." in found and any("px wide inside" in f or "cut" in f for f in found), found
    finally:
        frames.page.close()


def test_the_signed_out_frame_of_a_screen_is_the_apps_sign_in_at_its_address(browser, stack):  # noqa: F811
    stack.name, stack.token = "Signed out", None
    frames = stack_page._Frames(stack, browser, 400, "dark", [])
    try:
        frames.show("area:runner")
        assert frames.page.evaluate("location.pathname + location.search") == "/agents/runner?frame=area-runner"
        assert frames.page.locator("[data-sign-in]").is_visible() and frames.check("area:runner") == []
    finally:
        frames.page.close()


# --- a person's word on the kit (kit/word.tsx): its confirm is a popover on its button, inside the word's box --------
@pytest.mark.parametrize("width", [400, 1280])
def test_a_word_asks_in_a_popover_on_its_button_then_says_it_was_said(browser, server, width):  # noqa: F811
    pg = browser.new_page(viewport={"width": width, "height": 900})
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/kit/states")
    word = pg.locator("[data-kit-row=\"A person's word\"] [data-state-cell=normal] [data-word=down]")
    word.get_by_role("button", name="Stop Ann's box").click()
    ask = word.locator(".confirm")
    ask.wait_for()
    assert ask.locator(".q").inner_text() == "Say down on WX-90? Its machine stops now and keeps its disk. Say up to start it again."
    assert ask.locator(".q code").inner_text() == "up" and ask.get_attribute("aria-label") == "Say down"
    assert pg.evaluate("document.activeElement.closest('.confirm') !== null")      # Yes has the focus
    box = ask.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width                       # inside a phone's width too
    pg.keyboard.press("Escape")
    ask.wait_for(state="detached")
    word.get_by_role("button", name="Stop Ann's box").click()
    word.locator(".confirm .btn.primary").click()
    assert re.fullmatch(r"You said down on WX-90 at \d\d:\d\d\. Mandately records it on its next pass\.", word_said(pg, word))
    off = pg.locator("[data-kit-row=\"A person's word\"] [data-state-cell='may not'] [data-may-not=release]")
    assert off.locator("button").is_disabled()
    assert off.locator("[data-may-who]").inner_text() == "Only Ann Smith or Bo Lind may say release, as people.yml roles.release says."
    pg.close()


# --- toasts on a phone (ui/src/kit/overlays.tsx): stacked, swiped away, closing on their own time ---------------------
def test_on_a_phone_toasts_stack_cover_only_the_front_one_close_on_time_and_swipe_away(browser, server):  # noqa: F811
    """At 390 px on a touch screen two toasts stack: the newest in front, the other peeking behind it with its words
    hidden, so they cover the foot of the page by one toast and a control above it stays free. A tap and the mouse a
    phone fakes after it do not hold them, as a pointer resting on them does with a mouse: they close on their own time
    (6 s). A toast swiped down closes at once (C's `_no_toast` in test_agents_page waited them out)."""
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    try:
        pg.goto(f"http://127.0.0.1:{server.server_address[1]}/kit/states")
        pg.locator("[data-sample-item=mobile-app]").wait_for()
        assert pg.evaluate("matchMedia('(hover: none)').matches")
        shown = pg.locator(".toast")

        def two():
            pg.locator("[data-open-toast]").click()
            _until(pg, "document.querySelectorAll('.toast').length", 2, "two toasts")
            pg.wait_for_timeout(600)                                            # their entry settled

        two()
        behind = pg.locator(".toast [data-behind]")
        assert behind.count() == 1                                              # one in front, its words shown
        front, back = shown.nth(0).bounding_box(), shown.nth(1).bounding_box()     # Base UI lists the newest first
        assert back["y"] < front["y"] and front["y"] - back["y"] < front["height"] / 2      # it peeks, it does not stack up
        x, above = front["x"] + front["width"] / 2, back["y"] - 4                   # just above the stack: the page's own
        assert pg.evaluate("([x, y]) => !document.elementFromPoint(x, y).closest('.toast')", [x, above])
        pg.touchscreen.tap(x, front["y"] + front["height"] / 2)                     # a tap on it, and the mouse after it
        pg.mouse.move(x, front["y"] + front["height"] / 2)
        for _ in range(300):                                                    # 6 s and their exit, at most 9 s
            if not shown.count():
                break
            pg.wait_for_timeout(30)
        assert shown.count() == 0, "the toasts closed on their own time"
        two()
        front = shown.nth(0).bounding_box()
        y = front["y"] + front["height"] / 2
        pg.mouse.move(x, y)                                                     # a swipe down: the front one goes
        pg.mouse.down()
        for step in range(1, 9):
            pg.mouse.move(x, y + step * 15)
        pg.mouse.up()
        _until(pg, "document.querySelectorAll('.toast').length", 1, "the swiped toast closed")
        assert pg.errors == []
    finally:
        ctx.close()


# --- a drawer with its own address (ui/src/kit/drawer.tsx), on the states page's sample ----------------------------
# The click rule (16_ui_kit.md "Clicks"): an item's detail opens in a side drawer with its own address, so Back closes
# it and a link opens it, the page under it stays where it was, focus comes back to what opened it, and on a phone it
# is a sheet over the whole page. Its root is `[data-drawer="<name>"]`, the frames' second root (stack_page.py).
DRAWER = "[data-drawer=sample]"


def _kit_page(browser, server, path: str = "/kit/states", width: int = 1280, scheme: str = "light"):  # noqa: F811
    pg = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and pg.errors.append(m.text))
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}{path}")
    pg.locator("[data-sample-item=mobile-app]").wait_for()
    return pg


def _until(pg, js: str, want, what: str):
    """Poll the page until `js` reads `want` (its CSP has no unsafe-eval, so no wait_for_function)."""
    for _ in range(100):
        got = pg.evaluate(js)
        if got == want:
            return
        pg.wait_for_timeout(30)
    raise AssertionError(f"{what}: {got!r}")


def test_a_drawer_opens_at_its_own_address_and_back_closes_it_where_the_page_was(browser, server):  # noqa: F811
    pg = _kit_page(browser, server)
    link = pg.locator("[data-sample-item=mobile-app]")
    link.scroll_into_view_if_needed()
    y = pg.evaluate("scrollY")
    assert y > 0
    link.click()
    drawer = pg.locator(DRAWER)
    drawer.wait_for()
    assert pg.evaluate("location.pathname") == "/kit/states/mobile-app" and drawer.get_attribute("data-drawer-item") == "mobile-app"
    assert drawer.get_by_role("heading").inner_text() == "Mobile app"
    _until(pg, f"document.activeElement.matches('{DRAWER} [data-drawer-close]')", True, "focus goes to its Close")
    assert pg.evaluate("scrollY") == y                              # the page under it stays where it was
    pg.go_back()                                                    # Back closes it, the page where it was
    drawer.wait_for(state="detached")
    assert pg.evaluate("location.pathname") == "/kit/states" and pg.evaluate("scrollY") == y
    _until(pg, "document.activeElement.dataset.sampleItem || ''", "mobile-app", "focus back on what opened it")
    pg.go_forward()                                                 # its address opens it again
    drawer.wait_for()
    pg.keyboard.press("Escape")
    drawer.wait_for(state="detached")
    assert pg.evaluate("location.pathname") == "/kit/states"
    pg.locator("[data-sample-item=billing]").click()
    drawer.wait_for()
    assert drawer.get_by_role("heading").inner_text() == "Billing"
    drawer.get_by_role("button", name="Close Billing").click()      # Close goes back where it came from
    drawer.wait_for(state="detached")
    assert pg.evaluate("location.pathname") == "/kit/states"
    _until(pg, "document.activeElement.dataset.sampleItem || ''", "billing", "focus back on what opened it")
    assert pg.errors == []
    pg.close()


def test_a_link_to_a_drawers_address_opens_it_and_close_leaves_the_page_under_it(browser, server):  # noqa: F811
    pg = _kit_page(browser, server, "/kit/states/billing")
    drawer = pg.locator(DRAWER)
    drawer.wait_for()
    assert drawer.get_by_role("heading").inner_text() == "Billing"
    drawer.get_by_role("button", name="Close Billing").click()
    drawer.wait_for(state="detached")
    assert pg.evaluate("location.pathname") == "/kit/states"
    _until(pg, "document.activeElement.matches('[data-main] [data-page-heading]')", True, "focus on the page's heading")
    assert pg.errors == []
    pg.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [400, 1280])
def test_a_drawer_is_a_sheet_on_a_phone_a_side_panel_wider_and_passes_axe(browser, server, width, scheme):  # noqa: F811
    pg = _kit_page(browser, server, "/kit/states/mobile-app", width, scheme)
    drawer = pg.locator(DRAWER)
    drawer.wait_for()
    whole = "[Math.round(%s.x), Math.round(%s.right), Math.round(%s.height)]" % (("r",) * 3)
    js = f"(() => {{ const r = document.querySelector('{DRAWER}').getBoundingClientRect(); return {whole}; }})()"
    if width == 400:
        _until(pg, js, [0, 400, 900], "a sheet over the whole page")
    else:
        _until(pg, f"(() => {{ const r = document.querySelector('{DRAWER}').getBoundingClientRect(); return [Math.round(r.right), r.width < 640]; }})()",
               [1280, True], "a panel at the right")
    assert pg.evaluate("document.documentElement.scrollWidth") == width
    assert _axe(pg) == []
    assert pg.errors == []
    pg.close()


# --- the panel beside its list (ui/src/kit/panel.tsx, kit/paged.tsx), on the states page's sample -------------------
# On a phone the panel covers its list (display: none), so the page shrinks to the panel and the browser cuts its scroll:
# where the list was is kept while it shows, and the keyboard's row is not scrolled to while the list is covered. jsdom
# has no layout, so only a browser holds this (page-parts.test.tsx holds the keys and Escape). The states page runs on
# for metres under the sample, so the case hides what follows it: the sample ends the page, as a screen's list does.
PANEL = "[data-kit-row='The panel beside its list']"
PAGE_ENDS_AT = """(sel) => { for (let e = document.querySelector(sel); e && !e.matches('[data-main]'); e = e.parentElement)
  for (let n = e.nextElementSibling; n; n = n.nextElementSibling) n.style.display = 'none'; }"""
SCROLLS = "() => { window.scrolls = []; const to = window.scrollTo; window.scrollTo = (...a) => { scrolls.push(a); to.apply(window, a); }; }"


def test_on_a_phone_back_from_the_panel_returns_the_list_where_it_was_after_j(browser, server):  # noqa: F811
    pg = browser.new_page(viewport={"width": 390, "height": 844})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and pg.errors.append(m.text))
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/kit/states")
    pg.locator(f"{PANEL} [data-panel=WX-49]").get_by_role("button", name="Starting").click()   # the sample opens on WX-49
    pg.locator(f"{PANEL} [data-panel]").wait_for(state="detached")
    pg.evaluate(PAGE_ENDS_AT, PANEL)
    row = pg.locator(f"{PANEL} [data-row-at='25'] button")                                     # WX-91, far down the list
    row.scroll_into_view_if_needed()
    y = pg.evaluate("scrollBy(0, 100), scrollY")                                               # the list scrolled past it a little
    assert y > 0 and row.bounding_box()["y"] > 844 / 3                                         # J's next row is out of a third's reach
    row.click()
    pg.locator(f"{PANEL} [data-panel=WX-91]").wait_for()
    assert pg.evaluate("document.documentElement.scrollHeight - innerHeight") < y              # the panel's page is cut shorter
    pg.evaluate(SCROLLS)
    pg.keyboard.press("j")                                                                      # the next row, in the panel
    pg.locator(f"{PANEL} [data-panel=WX-92]").wait_for()
    pg.wait_for_timeout(100)
    assert pg.evaluate("scrolls") == []                                                         # the covered list moved nothing
    pg.locator(f"{PANEL} [data-panel=WX-92]").get_by_role("button", name="Starting").click()   # Back
    pg.locator(f"{PANEL} [data-panel]").wait_for(state="detached")
    _until(pg, "scrollY", y, "the list where it was")
    _until(pg, "document.activeElement.closest('[data-row-at]')?.dataset.rowAt || ''", "25", "focus on the row that opened it")
    assert pg.errors == []
    pg.close()


@pytest.mark.parametrize("width", [1280, 400])
def test_a_bar_list_in_a_narrow_card_stacks_its_bars_and_keeps_each_label_whole(browser, server, width):  # noqa: F811
    """BarList lays out by its own width (`@container`), not the page's: in a card a quarter of 1280 wide, as the issue
    page's Runs and cost, each bar takes its own line under its label and number, so "planner@wexby.test" reads on one
    line, never a letter a line (B's issue page, STK-4287)."""
    pg = _kit_page(browser, server, width=width)
    rows = pg.locator("[data-state-cell='bars in a narrow card'] .bar-list > li")
    assert rows.count() == 2
    for i in range(2):
        label, bar = rows.nth(i).locator(".bar-l").bounding_box(), rows.nth(i).locator(".bar").bounding_box()
        line = pg.evaluate("(e) => parseFloat(getComputedStyle(e).lineHeight)", rows.nth(i).locator(".bar-l").element_handle())
        assert label["height"] < 1.5 * line, (label, line)               # one line
        assert bar["y"] > label["y"] + label["height"] - 1                   # the bar under it
    assert pg.errors == []
    pg.close()


# --- long values: a part holding a person's or the stack's words never pushes the page sideways ----------------------
# A long unbreakable value (an agent's account, a nested role's file) in a part that sat in a grid or flex item without
# `min-w-0` widened the page at 400 px three times (NotBuilt's badge, Reports' issue age, Company's agents chips). The
# states page's "Long values" row gives each such part one; the page keeps its width.
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_part_with_a_long_value_widens_the_page_at_a_phones_width(browser, server, scheme):  # noqa: F811
    pg = browser.new_page(viewport={"width": 400, "height": 900}, color_scheme=scheme)
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/kit/states")
    row = pg.locator("[data-kit-row='Long values']")
    row.locator("[data-setting='people.yml agents'] .chip").first.wait_for()
    wide = row.locator("[data-state-cell]").evaluate_all(
        "cells => cells.filter((c) => c.scrollWidth > c.clientWidth + 1).map((c) => c.dataset.stateCell)")
    assert wide == [] and pg.evaluate("document.documentElement.scrollWidth") <= 400, wide
    pg.close()


# --- Make the control issue (kit/control.tsx): its words, then its confirm, today's hooks on each ----------------------
def test_make_the_control_issue_asks_first_then_says_a_refusal_under_its_button(browser, server):  # noqa: F811
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/kit/states")
    row = pg.locator("[data-kit-row='Make the control issue']")
    box = row.locator("[data-state-cell='error on yes'] [data-make-control]")
    box.locator("[data-make-control-ask]").click()
    assert box.locator(".confirm .q").inner_text() == ("Mandately files one issue on your board, Mandately control, and "
                                                       "finds it again by its tag. Hold, pause, capacity and shifts are "
                                                       "said there.")
    box.locator("[data-make-control-yes]").click()
    assert box.locator("[data-control-said]").inner_text() == "Your board refused the new issue: the token may not file issues."
    assert row.locator("[data-state-cell='may not'] [data-make-control-ask]").is_disabled()
    pg.close()


# --- Go to lands on the setting it found (STK-4288, STK-4350) -------------------------------------------------------
# Every setting of the registry (cli/admin.py `fields`, what Go to finds) opened at its screen's address with Go to's
# `?setting=` (ui/src/lib/reveal.ts), on a team whose rules hold a row of each list a registry key stands for (`SWEEP`):
# found, in view below the header, which stays in view, and marked in the accent. A setting the registry gives no part
# (`page.Field.part`) is drawn at its address with its folds open, as a person finds it; one in a drawer is found in it,
# one on a tab in a tab's panel, one on an item's page at another address, and on each place's first the folds that do
# not hold it stay shut. A registry key stands for its rows and its file for its items (`[]`, `*`, `<role>`), and a
# table for its rows or, with none, its Add: `_fit` reads them as the reveal does.
SWEEP_PEOPLE = """\
owner: [ann@wexby.test]
roles:
  release: [bo@wexby.test, ann@wexby.test]
  go: [bo@wexby.test]
  ship: [bo@wexby.test]
  session: [bo@wexby.test]
agents: [planner@wexby.test, builder@wexby.test, reviewer@wexby.test]
rights: {session: may start a session of their own}
aliases: {ann-gh: ann@wexby.test}
ask_to: {go: bo@wexby.test}
waiting: {bo@wexby.test: WX-7}
boxes: {bo@wexby.test: {issue: WX-8, start: "09:00", stop: "18:00"}}
"""
SWEEP = {
    "people.yml": f"format: {policy.RULES_FORMAT}\n{SWEEP_PEOPLE}",
    "connections.yml": (
        f"board:\n  kind: multica\n  workspace: wexby\n  control: {stack_page.HISTORY_CONTROL}\n  writes: true\n"
        "  steps: {Priority: high}\n"
        "git:\n  kind: github\n  repos: [wexby/api, wexby/web]\n  environments: [production]\n  deploy_workflows:\n"
        "    wexby/api: [{workflow: deploy-api.yml, environment: production}]\n    wexby/web: deploy-web.yml\n"
        "alerts:\n  - {kind: grafana, url: \"https://grafana.wexby.test\"}\n"
        "  - {kind: sentry, org: wexby, environment: production}\n"
        "  - {kind: probe, probes: [\"https://api.wexby.test/health\"], tries: 2}\n"
        "spend:\n  - {kind: openrouter, budgets: {agents: team}}\n"
        + "".join(f"  - {{kind: {k}}}\n" for k in ("portkey", "azure_openai", "azure_costs", "aws_costs", "hetzner_costs",
                                                     "gcp_costs", "postgres_costs", "github_ci")) +
        "notify:\n  kind: googlechat\n  writes: true\n  rules:\n    - {id: asks, when: [kind_ask], then: push}\n"
        "cloud:\n  kind: aws\n  region: eu-central-1\n  subnet: [subnet-1]\n  security_group: sg-1\n"
        "  reruns:\n    - {name: a network error, match: connection reset}\n"
        "  parts:\n    - {paths: [\"api:app/*\"], issues: [WX-12]}\n"),
    "ship.yml": """planes:
  migrations: {paths: ["api/migrations/*.py"], deploy: deploy-api.yml, needs: owner, word: go, note: "Check the backup."}
preflight:
  runs:
    - {name: migrations-check, run: 'bash scripts/migrations.sh', limit_s: 600, wait_min: 30, deploy: deploy-api.yml}
deploy:
  steps:
    - {job: deploy, step: migrate, is: success, deploy: deploy-api.yml}
smoke:
  - {url: 'https://api.wexby.test/health', status: 200, deploy: deploy-api.yml}
candidate:
  - {deploy: deploy-web.yml, wait_min: 90}
train:
  kinds: {deploy-web.yml: web, deploy-api.yml: api}
""",
    "routing.yml": stack_page.SCENARIO_ROUTING + "lane:\n  titles: {'[ops]': runner}\n",
    # a job not runnable yet, its `later`'s row: the default pack holds none since its digest became a step (STK-5766)
    "schedule.yml": (policy.DEFAULT_PACK / "schedule.yml").read_text() + "  pager:\n    every: day\n    later: WX-58\n",
    "playbooks.yml": (policy.DEFAULT_PACK / "playbooks.yml").read_text().replace("  host: {}  ", "  host: {ledger_kind: host}  ", 1),
    "shift.yml": (policy.DEFAULT_PACK / "shift.yml").read_text().replace(
        "services: {}  ", "services: {api: {measures: share under 500 ms, target: 99.5%, window: 28, owner: ann@wexby.test}}  ", 1),
}
TRAINS = """train_file:
  - {when: [board_files, has_work], then: Operations, why: "trains are filed in Operations"}
  - {when: [], then: control, why: "no board to file on"}
train_reuse:
  - {when: [], then: supersede, why: "another commit"}
train_ask:
  - {when: [], then: ask, why: "a train asks"}
train_close:
  - {when: [], then: open, why: "the rest"}
"""
_SELECTION = yaml.safe_load((policy.DEFAULT_PACK / "selection.yml").read_text())        # a row in each table, as a
SWEEP["selection.yml"] = yaml.safe_dump({**{t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0],   # control
                                              "why": "every table holds a row"}] for t, spec in selection.TABLES.items()},  # plane's
                                         "order": {k: list(v) for k, v in selection.ORDER_KEYS.items()},                 # pack
                                         **_SELECTION, **yaml.safe_load(TRAINS)}, sort_keys=False)
SWEPT = sorted({f["place"] for f in admin.fields()["fields"]})
_ANY = r"<[^>]+>|\[\]|\*"


def _fit(sought: str, drawn: str) -> int | None:
    """How many parts `drawn` has past the registry's `sought` where the parts both have agree (lib/reveal.ts `fit`):
    0 the setting itself, 1 a row of its table; None where they differ."""
    ps, cs = re.split(r"[ /.]", sought), re.split(r"[ /.]", drawn)
    same = all(a == b or (re.search(_ANY, a) and re.fullmatch(".+".join(map(re.escape, re.split(_ANY, a))), b))
               for a, b in zip(ps, cs))
    return len(cs) - len(ps) if same else None


def _seek(frames, view: str, key: str) -> str:
    """Move to `view` with `?setting=<key>`, as the app's own links move, and wait until the search ends: found or
    missed (`data-reveal` on <html>, with the key it sought)."""
    p = frames.page                                       # the mark of the one before goes, so this one's is read
    p.evaluate("document.querySelectorAll('.animate-found').forEach((e) => e.classList.remove('animate-found'))")
    p.evaluate("([to, key]) => { history.pushState(history.state, '', to + '?setting=' + encodeURIComponent(key) "
               "+ location.hash); dispatchEvent(new PopStateEvent('popstate', { state: history.state })); }",
               [stack_page.address(view), key])
    p.locator(f'html[data-reveal-key="{key}"]:is([data-reveal=found], [data-reveal=missed])').wait_for(state="attached")
    return p.evaluate("document.documentElement.dataset.reveal")


# Where each setting marked now is: its key, in a drawer or a tab's panel,
# its top and bottom, the header's bottom and top, the window's height, and the folds open that do not hold it.
LANDED = """() => [...document.querySelectorAll('.animate-found')].map((e) => {
  const r = e.getBoundingClientRect(), h = document.querySelector('header').getBoundingClientRect();
  return { key: e.dataset.setting ?? e.dataset.settingNew, drawer: !!e.closest('[data-drawer]'),
    tab: !!e.closest('[role=tabpanel]'), top: r.top, bottom: r.bottom, bar: h.bottom, barTop: h.top, height: innerHeight,
    stray: [...document.querySelectorAll('.adv-h[aria-expanded=true]')].filter((b) => !b.closest('.adv').contains(e))
      .map((b) => b.getAttribute('aria-label')) }; })"""


@pytest.mark.parametrize("scenario_files", [SWEEP])
@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
@pytest.mark.parametrize("place", SWEPT)
def test_go_to_lands_on_every_setting_its_page_draws_and_counts_the_rest(scenario, browser, place):  # noqa: F811
    fields = [f for f in admin.fields()["fields"] if f["place"] == place]
    frames = stack_page._Frames(scenario, browser, 1280, "light", [])
    p, main, wrong = frames.page, frames.page.locator("[data-main]"), []
    try:
        frames.show(place)
        for _ in range(6):                                # every fold opened, a fold in a fold too: what the page holds
            closed = main.locator(".adv-h[aria-expanded=false]")
            if not closed.count():
                break
            closed.evaluate_all("bs => bs.forEach((b) => b.click())")
            frames._quiet()
        held = p.evaluate("[...document.querySelectorAll('[data-setting], [data-setting-new]')].map((e) => "
                          "[e.dataset.setting ?? e.dataset.settingNew, e.dataset.setting === undefined])")
        address = stack_page.address(place)
        stack_page.open_view(p, scenario.url, place, token=stack_page._own_token(scenario.url))   # folds as at rest
        for n, f in enumerate(fields):
            key = f"{f['file']} {f['key']}"
            if not f["part"] and not any(abs(_fit(key, k) if _fit(key, k) is not None else 9) <= (0 if new else 1)
                                         for k, new in held):
                wrong.append(f"{key}: no part, yet not drawn at {address}")
            if _seek(frames, place, key) != "found":
                wrong.append(f"{key}: not found")
                continue
            marked = p.evaluate(LANDED)
            at = next((m for m in marked if _fit(key, m["key"]) in (-1, 0, 1)), None)
            if not at:
                wrong.append(f"{key}: not marked ({[m['key'] for m in marked]})")
                continue
            below = 0 if at["drawer"] else at["bar"] - 1
            if not (at["top"] >= below and at["top"] < at["height"]) or at["barTop"] != 0:
                wrong.append(f"{key}: not in view below the header ({at})")
            if f["part"] == "drawer" and not at["drawer"] or f["part"] == "tab" and not at["tab"]:
                wrong.append(f"{key}: not in its {f['part']}")
            if f["part"] == "item" and p.evaluate("location.pathname") == address:
                wrong.append(f"{key}: not on its item's page")
            if n == 0:                                    # only the folds that hold it opened
                wrong += [f"{key}: {s} opened too" for s in at["stray"]]
    finally:
        p.close()
    assert wrong == [], wrong


@pytest.mark.parametrize("scenario", ["No right"], indirect=True)
def test_go_to_opens_what_a_person_without_a_right_opens_read_only_and_stops_at_what_only_a_right_opens(scenario, browser):  # noqa: F811
    """Cara holds no right: a connection's drawer opens for her, its setting read-only, as she opens it by hand; a
    retention row's Change is off for her, so its setting stays shut and the search ends missed."""
    frames = stack_page._Frames(scenario, browser, 1280, "light", [])
    p = frames.page
    try:
        frames.show("area:integrations")
        assert _seek(frames, "area:integrations", "connections.yml board.workspace") == "found"
        assert p.locator("[data-drawer] [data-setting='connections.yml board.workspace'] input").is_disabled()
        assert _seek(frames, "area:record:retention", "lifecycle.yml retention.build") == "missed"
        assert p.locator("[data-setting='lifecycle.yml retention.build']").count() == 0
    finally:
        p.close()
