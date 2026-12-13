"""A read that lands while a confirmation is open (STK-3915): a screen whose read redraws its box
drew a word's question idle under the person's click, so the click on its confirm timed out or hit a detached element
(tests/test_overview.py's Roll back, tests/test_inbox.py's Hold, 1 run in 10). The screen keeps the question outside
the box (the kit's Word holds its state), and these tests hold one read to prove it.

A screen reads again when its stack says the ledger moved, as in real use: after a pass of the watch /api/events says
so (cli/events.py), and the page asks again for the screen it shows (STK-4782). A test passes its stack as `read`; the
stack's pass is a ledger write of what the screen reads and `passed` (`push`), and the page's read of `path` is held with `page.route` until the
question is up (inventory decision 1: no test calls the page's code)."""
from __future__ import annotations

import datetime

from mandately.core.ledger import SQLiteLedger
from stack_page import word_said


def push(srv, path: str = "") -> None:
    """The stack says the ledger moved, as after the watch's pass: a ledger write moves the change feed (core.reads),
    `passed` says so, and on /api/events the page asks again for the screen it shows. The write is a mark the read at
    `path` names (cli/page.py `Kept.reads`, STK-5469: the push names a read only when what it reads changed)."""
    from mandately.cli import page
    named = [r[5:] for s in page.found() for k in s.kept if k.route == path for r in k.reads or () if r.startswith("mark:")]
    led = srv.ledger() if callable(srv.ledger) else SQLiteLedger(srv.ledger)     # a path, or how the stack opens it
    try:
        word = "ui:word:" if not named or any("ui:word:".startswith(n) for n in named) else named[0]   # a word: no read parses it
        led.set_mark(word + "held", datetime.datetime.now(datetime.timezone.utc).isoformat())
    finally:
        led.db.close()
    srv.passed()


def read_lands_under(page, path: str, read, confirm) -> None:
    """Have the screen read `path` again (`read`: its stack, which says its reads changed), hold its answer with
    `page.route` while `confirm` is open, then let it land and wait until the screen drew it: the question the person was
    about to answer must still be up, found by `confirm` (a locator). The answer that lands is read at the ask, as of
    the new position (core.reads `Keeper.screen`, STK-4782), so no re-read of it is said later; a read after it goes
    on."""
    held, gone = [], []
    page.route(f"**{path}*", lambda r: held.append(r) if r.request.method == "GET" and not gone else r.continue_())
    try:
        with page.expect_request(lambda r: r.method == "GET" and path in r.url):
            push(read, path)
        confirm.wait_for()                                                # the question is up as the read lands
        with page.expect_response(lambda r: r.request.method == "GET" and path in r.url):
            gone.append(True)                                             # a read after this one goes on at once
            held.pop(0).continue_()
        page.wait_for_timeout(100)                                        # the answer drawn
    finally:
        page.unroute(f"**{path}*")
    confirm.wait_for()


def say_under_a_read(page, box, path: str, read) -> None:
    """Open the question of `box` (a word, a release of several, Rerun), let a read of `path` land under it
    (`read_lands_under`), then confirm it in the box the read drew, and see it said: a word's button drawn said and
    its toast (`word_said`); Rerun's button drawn off and said the same way, its toast saying it."""
    box.locator("button").first.click()
    read_lands_under(page, path, read, box.locator(".confirm"))
    box.locator(".confirm .btn.primary").click()
    if box.get_attribute("data-word") is not None:
        word_said(page, box)
    else:                                                                 # Rerun: as a word's (inbox/index.tsx)
        box.locator("button[data-said]").wait_for()
        page.locator(".toast", has_text="You asked for a rerun of ").first.wait_for()


def answered(page, path: str, read, change=None) -> None:
    """Have the screen read `path` again (`read` as above) and wait until it drew its answer: the stack's own, or that
    answer changed by `change(data)`, as a later read of the stack would say it."""
    def answer(route):
        if route.request.method != "GET" or change is None:
            return route.continue_()
        r = route.fetch()
        data = r.json()
        change(data)
        route.fulfill(response=r, json=data)
    page.route(f"**{path}*", answer)
    try:
        with page.expect_response(lambda r: r.request.method == "GET" and path in r.url):
            push(read, path)
        page.wait_for_timeout(100)                                        # the answer drawn
    finally:
        page.unroute(f"**{path}*")
