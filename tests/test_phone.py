"""The page on a phone (STK-5638): no screen is wider than a 375 px window with long unbroken words in its data, and
the phone's Menu is a drawer over the page.

The page wraps long words by one rule (ui/src/theme.css: `overflow-wrap: anywhere` on the body) and cuts words only in
the places kept to one line, through the kit's `Cut` (ui/src/kit/parts.tsx), which says them whole in its title. Before
it, an element nobody patched widened the whole document: a flaky test's name on Overview's "Flaky on main" card, and a
step's button "Run the commands in the details with your own access on the board" in the Inbox, past its card's edge.
So every screen of the Busy scenario is framed here at 375 px and at a desktop's width over a ledger that also holds
such words (`long_rows`): a test's name, a path, a 40-character sha and a long step label, each with no hyphen
(Chromium breaks a line after a hyphen, so `a-long-name` wraps without the rule under test, STK-4156). A frame fails on
the headless check's own findings (`_Frames.check`: a sideways scroll, content wider than its box, a plain word broken
inside), on any element past its card's right edge, and on words cut with no title that says them whole.
"""
from __future__ import annotations

import datetime
from datetime import timedelta

import pytest

import stack_page
from mandately.core.ledger import Row, SQLiteLedger
from stack_page import (FOUND, OWNER, _Frames, _shots, _slug, made_weeks, scenario, scenario_files,  # noqa: F401 (fixtures)
                        server)
from test_signin import multica, repo  # noqa: F401 (the board the sign-in reads, the repo of mand admin here)
from test_ui_shell import _local, _shown

# Long words with no place to break, as a real board's data holds them (the 2026-12-13 screenshots on STK-5638)
LONG_TEST = "tests/test_overview.py::test_overview_fires_every_control_and_names_the_issue_of_each_switched_off_one[1280]"
LONG_PATH = "deploy/compose/the_stacks_own_services_with_their_health_checks_and_their_volumes.yml"
LONG_SHA = "bda6b38c1f0e9d2a7c4b5e6f8a9d0c1b2e3f4a5b"
LONG_MOVE = "run the commands in the details with your own access"    # core/permits.py, a step's button on the Inbox
WIDTHS = (375, 1280)


def long_rows(path, now: datetime.datetime) -> None:
    """Busy's ledger with long unbroken words in it: a check flaky on main an hour ago with a test's long name (Overview,
    What is off), and an ask of Ann's to land a commit by hand, which names a long path and a 40-character sha and
    offers the long step label as its button (Inbox, the issue's page)."""
    from mandately.core import asks
    from mandately.core.events import Event
    led = SQLiteLedger(path)
    try:
        led.put(Row(id=f"main:wexby/api/check@{LONG_SHA[:12]}", kind="main", state="flaky", opened=now - timedelta(hours=2),
                    updated=now - timedelta(hours=1), closed=now - timedelta(hours=1), outcome="flaky",
                    data={"repo": "wexby/api", "check": "check", "failed": {"check": {"tests": [LONG_TEST]}}}))
        ask = asks.Ask(ref="WX-3", needs="decide", who=[OWNER],
                       what=f"Land {LONG_SHA} of WX-3 by hand: the App cannot push `{LONG_PATH}`.",
                       why=f"GitHub refused to let this connection change `{LONG_PATH}` without `workflows` permission. "
                           "No agent holds that permission, and Mandately does not try it again.",
                       move=(LONG_MOVE, "this ask closes once its work does"),
                       options=[("hold", "nobody makes the write, and this ask closes")], recommended=LONG_MOVE,
                       if_no_answer="WX-3's passed commit stays unlanded, so WX-3 stays open.",
                       details=f"```\ngit push origin {LONG_SHA}:refs/heads/main\n```")
        raised = Event("board", "permit", now - timedelta(minutes=30), "WX-3", asks.ASKER, id=f"permit@{LONG_SHA}")
        asks.opened(ask, raised, "permits", "c-long", now - timedelta(minutes=30), led)
    finally:
        led.db.close()


@pytest.fixture
def scenario_rows():
    """The rows this file's scenario adds to its ledger (stack_page `scenario`)."""
    return long_rows


# Each element of a card that runs past the card's right edge, unless the card or a box inside it scrolls or cuts it (a
# table's own box: the headless check reads those, `stack_page.INSIDE`); a box 1 px wide (a screen reader's line) is not
# read.
PAST_CARD = r"""() => { const out = [], seen = new Set();
  const name = (e) => `${e.tagName.toLowerCase()}${typeof e.className === 'string' && e.className.trim()
    ? '.' + e.className.trim().split(/\s+/).slice(0, 3).join('.') : ''} "${(e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 40)}"`;
  for (const card of document.querySelectorAll('[data-main] .rounded-card, [data-drawer] .rounded-card')) {
    if (!card.getClientRects().length || getComputedStyle(card).overflowX !== 'visible') continue;   // a box that scrolls: INSIDE's
    const edge = card.getBoundingClientRect().right;
    for (const e of card.querySelectorAll('*')) {
      if (!e.getClientRects().length || [...seen].some((s) => s.contains(e))) continue;
      const r = e.getBoundingClientRect();
      if (r.width <= 1 || r.right <= edge + 1) continue;
      let held = false;
      for (let p = e.parentElement; p && p !== card; p = p.parentElement) if (getComputedStyle(p).overflowX !== 'visible') { held = true; break; }
      if (held) continue;
      seen.add(e);
      out.push(`${name(e)} runs ${Math.round(r.right - edge)} px past its card's right edge`);
    }
  }
  return out; }"""
# Words cut with an ellipsis that no title says whole, on the element or around it.
CUT_UNSAID = r"""() => [...document.querySelectorAll('[data-main] *, [data-drawer] *')].filter((e) => e.getClientRects().length
  && getComputedStyle(e).textOverflow === 'ellipsis' && e.scrollWidth > e.clientWidth + 1 && !e.closest('[title]'))
  .map((e) => `${e.tagName.toLowerCase()} "${(e.innerText || '').trim().slice(0, 40)}" is cut with no title`)"""


@pytest.mark.parametrize("scenario", ["Busy"], indirect=True)
@pytest.mark.parametrize("width", WIDTHS)
def test_no_screen_is_wider_than_its_window_with_long_unbroken_words_in_its_data(scenario, scenario_rows, browser,
                                                                                 width, tmp_path):
    """Every screen of the Busy scenario, with `long_rows`, at a phone's 375 px and a desktop's 1280 px: nothing wider
    than the window or its card, and no word cut without its title. The long words are on the page, or the case proves
    nothing: the test's name on Overview, the step's button on the Inbox."""
    frames = _Frames(scenario, browser, width, "light", _shots(tmp_path))
    wrong: dict[str, list[str]] = {"load": frames.load} if frames.load else {}
    shown: set[str] = set()
    try:
        for view, (_, framed) in stack_page.framed().items():
            if "Busy" not in framed:
                continue
            frames.show(view)
            stack_page.show_all(frames.page.locator("[data-main]"))    # a long list's rest, the Inbox's ask among it
            frames.settle()
            frames.save(_slug(view))
            text = frames.page.locator("[data-main]").inner_text()
            shown |= {w for w in (LONG_TEST, LONG_SHA) if w in text}
            if frames.page.locator("[data-main] [data-open]", has_text=f"{LONG_MOVE.capitalize()} on the board").count():
                shown.add(LONG_MOVE)
            found = [f for f in frames.check(view) if (view, f) not in FOUND]
            found += frames.page.evaluate(PAST_CARD) + frames.page.evaluate(CUT_UNSAID)
            if found:
                wrong[_slug(view)] = found
    finally:
        frames.page.close()
    assert shown == {LONG_TEST, LONG_SHA, LONG_MOVE}, f"long words no screen drew: {({LONG_TEST, LONG_SHA, LONG_MOVE} - shown)}"
    assert wrong == {}, wrong


# --- the phone's Menu: a drawer over the page ----------------------------------------------------------------------
FIRST = "() => { const h = document.querySelector('[data-main] [data-page-heading]').getBoundingClientRect(); return [h.x, h.y, scrollY]; }"
ON_TOP = "([x, y]) => { const e = document.elementFromPoint(x, y); return e && e.closest('[data-menu-drawer]') ? 'drawer' : e && e.closest('[data-menu-scrim]') ? 'scrim' : e ? e.tagName.toLowerCase() : null; }"
FOCUS_IN = "() => !!document.activeElement && !!document.activeElement.closest('[data-menu-drawer]')"


def _open(pg):
    pg.locator("[data-menu]").click()
    pg.locator("[data-menu-drawer] .side [data-view]").first.wait_for()
    stack_page._until(lambda: pg.locator("[data-menu-drawer]").bounding_box()["x"] == 0, "the drawer slid in")
    assert pg.locator("[data-menu]").get_attribute("aria-expanded") == "true"


def _closed(pg):
    pg.locator("[data-menu-drawer]").wait_for(state="hidden")
    assert pg.locator("[data-menu]").get_attribute("aria-expanded") == "false"
    assert pg.evaluate("document.activeElement && document.activeElement.hasAttribute('data-menu')"), "focus is back on Menu"


def test_on_a_phone_menu_opens_a_drawer_over_the_page_that_holds_the_focus_and_closes_on_the_scrim_esc_and_a_pick(
        browser, server):  # noqa: F811
    """At 375 px Menu slides a drawer in over the page above a scrim: the screen's first content keeps its place (the
    drawer covers it, it does not push it down), the focus stays inside the drawer, the page under it does not scroll,
    and a tap on the scrim, Esc and a pick each close it, the focus back on Menu."""
    pg = _local(browser, server, "/flows/loops", width=375)
    pg.set_viewport_size({"width": 375, "height": 700})
    _shown(pg, "area:loops")
    pg.locator("[data-main]").evaluate("m => { const d = document.createElement('div'); "     # a page as long as any
                                       "d.style.setProperty('height', '3000px'); m.append(d); }")
    before = pg.evaluate(FIRST)
    _open(pg)
    assert pg.evaluate(FIRST) == before, "the menu moved the screen's first content"
    drawer = pg.locator("[data-menu-drawer]").bounding_box()
    assert drawer["x"] == 0 and drawer["width"] < 375 and drawer["height"] == 700        # from the left, the whole height
    assert pg.evaluate(ON_TOP, [before[0] + 4, before[1] + 4]) == "drawer"               # it covers the first content
    assert pg.evaluate(ON_TOP, [370, 650]) == "scrim"                                   # and dims the rest
    assert pg.evaluate(FOCUS_IN)
    for _ in range(40):                                                                 # the focus stays inside it
        pg.keyboard.press("Tab")
        stack_page._until(lambda: pg.evaluate(FOCUS_IN), "the focus back in the drawer after Tab")    # past its guard
    pg.mouse.move(370, 400)
    pg.mouse.wheel(0, 600)                                                              # the page under it stays put
    pg.wait_for_timeout(300)
    assert pg.evaluate("scrollY") == before[2]
    pg.keyboard.press("Escape")
    _closed(pg)
    _open(pg)
    pg.mouse.click(370, 650)                                                            # a tap on the scrim
    _closed(pg)
    _open(pg)
    pg.locator("[data-menu-drawer] .side [data-menu-swap=work]").click()
    pg.locator("[data-menu-drawer] .side [data-view='area:inbox']").click()            # a pick
    _shown(pg, "area:inbox")
    pg.locator("[data-menu-drawer]").wait_for(state="hidden")
    assert pg.locator("[data-menu]").get_attribute("aria-expanded") == "false"
    assert pg.evaluate("document.documentElement.scrollWidth") <= 375
    assert pg.errors == []
    pg.close()


def test_on_a_wide_screen_the_menu_stays_a_column_beside_the_page(browser, server):  # noqa: F811
    """Past the phone's fold the menu is today's column beside the screen, with no Menu and no drawer."""
    pg = _local(browser, server, "/flows/loops", width=1280)
    _shown(pg, "area:loops")
    pg.locator(".menu-col .side [data-view]").first.wait_for()
    side, main = pg.locator(".menu-col").bounding_box(), pg.locator("[data-main]").bounding_box()
    assert side["x"] == 0 and side["x"] + side["width"] <= main["x"] + 1
    assert pg.locator("[data-menu]").count() == 0 and pg.locator("[data-menu-drawer]").count() == 0
    assert pg.errors == []
    pg.close()
