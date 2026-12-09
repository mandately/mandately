"""Rules forming from repeated answers, on the stack's page (STK-3074, UI12): the count of each answer pattern toward a
proposed rule, read by the Inbox and by Flows · Issues, and Propose, which opens the pull request the watch's own
proposal opens (core.proposals) so that the person only approves it; Not now, Never propose this and Undo, each kept on
the ledger as the person with the time, which the watch's pass reads (STK-3102).

The stack is test_words.py's (Ann the owner, Bo with release and go, Cara with no right) over rules whose class C starts
on a release; the ledger holds the answers, and the git connection is test_proposals.py's, in memory."""
from __future__ import annotations

import threading

import pytest

from mandately.cli import admin, local
from mandately.core import proposals
from mandately.core.ledger import SQLiteLedger
from stack_page import _until
from test_proposals import REPO, Forge, answer, mins
from test_signin import ENV, _signed_in, _view, call, current, multica, repo, sign_in  # noqa: F401
from test_words import OWNER

ISSUES = ["WX-7", "WX-8", "WX-9"]
PAST = -30 * 24 * 60        # minutes: answers said before the page's own clock, which times a Not now (STK-3102)
PR = f"https://github.com/{REPO}/pull/1"


def put(srv, issues, **kw) -> None:
    """Answers to class C's start ask, one per issue, as the watch kept them."""
    shift = kw.pop("shift", 0)
    led = SQLiteLedger(srv.ledger)
    try:
        for i, issue in enumerate(issues):
            answer(led, issue, 10 + i + shift, by=OWNER, **kw)
    finally:
        led.db.close()


@pytest.fixture
def stack(repo, tmp_path, multica):  # noqa: F811 - the fixtures of the stack the page tests start
    """The page as `mand page` serves it, with a ledger and the watch's git connection: nothing is forming yet."""
    state = tmp_path / "state"
    state.mkdir()
    SQLiteLedger(state / "ledger.db").db.close()
    forge = Forge()
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"),
                           git=lambda: (forge, REPO, srv.lock))
    srv.ledger, srv.rules, srv.forge, srv.lock = state / "ledger.db", state / "ui-rules", forge, threading.Lock()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def forming(srv, token="tok-ann") -> list[dict]:
    h, _ = sign_in(srv, token)
    status, _, data = current(srv, "/api/forming", headers=h)      # a test writes the ledger itself between reads
    assert status == 200 and data["repo"] == REPO
    return data["forming"]


def test_the_page_counts_each_pattern_toward_three_and_the_third_answer_makes_it_ready(stack):
    assert forming(stack) == []
    put(stack, ISSUES[:1])
    (f,) = forming(stack)
    assert (f["rule"], f["word"], f["count"], f["of"], f["state"], f["issues"], f["can_propose"]) == \
        ("classes.C.start", "release", 1, 3, "forming", ["WX-7"], False)
    assert f["title"] == "Class C work starts without a release" and f["url"] is None
    put(stack, ISSUES[1:], shift=5)
    (f,) = forming(stack)
    assert (f["count"], f["state"], f["issues"], f["can_propose"]) == (3, "ready", ISSUES, True)
    assert f["why"] is None


def test_a_person_with_no_right_sees_the_count_and_may_not_propose(stack):
    put(stack, ISSUES)
    (f,) = forming(stack, "tok-cara")
    assert (f["count"], f["state"], f["can_propose"]) == (3, "ready", False)
    h, _ = sign_in(stack, "tok-cara")
    status, _, data = call(stack, "POST", "/api/propose", {"rule": "classes.C.start"}, headers=h)
    assert status == 403 and "read-only for you" in data["error"]
    assert stack.forge.opened == []


def test_propose_opens_the_pull_request_the_watch_opens_and_shows_it_open(stack):
    put(stack, ISSUES)
    h, _ = sign_in(stack, "tok-bo")                                        # Bo holds release: a person with a right
    status, _, data = call(stack, "POST", "/api/propose", {"rule": "classes.C.start"}, headers=h)
    assert status == 200, data
    assert (data["rule"], data["title"], data["pull_request"], data["url"], data["held"]) == \
        ("classes.C.start", "Class C work starts without a release", f"{REPO}#1", f"https://git.example/{REPO}/pull/1", True)
    (o,) = stack.forge.opened
    assert (o["repo"], o["path"], o["title"]) == (REPO, ".mandately/classes.yml", data["title"])
    led = SQLiteLedger(stack.ledger)
    try:
        row = led.get("policy:classes.C.start/1")
        assert (row.state, row.data["pull_request"]) == ("open", f"{REPO}#1")
        assert list(led.transitions(row.id))[-1].reason.endswith(" Bo Lind asked for it on the page.")
    finally:
        led.db.close()
    (f,) = forming(stack)
    assert (f["state"], f["pull_request"], f["url"], f["can_propose"]) == ("open", f"{REPO}#1", PR, False)
    status, _, data = call(stack, "POST", "/api/propose", {"rule": "classes.C.start"}, headers=h)
    assert status == 409 and data["error"].startswith(f"This change is proposed already: {REPO}#1")
    assert len(stack.forge.opened) == 1


def test_propose_below_three_for_no_rule_or_with_writes_off_opens_nothing(stack):
    h, _ = sign_in(stack, "tok-ann")
    put(stack, ISSUES[:2])
    status, _, data = call(stack, "POST", "/api/propose", {"rule": "classes.C.start"}, headers=h)
    assert status == 409 and "at 3 same answers, and it has 2 so far" in data["error"]
    assert call(stack, "POST", "/api/propose", {"rule": "classes.C.nope"}, headers=h)[0] == 409
    assert call(stack, "POST", "/api/propose", {}, headers=h)[:3:2] == (400, {"error": "Send the rule."})
    put(stack, ISSUES[2:], shift=5)
    stack.forge.writes = False
    (f,) = forming(stack)
    assert (f["state"], f["can_propose"]) == ("ready", False) and f["why"]
    status, _, data = call(stack, "POST", "/api/propose", {"rule": "classes.C.start"}, headers=h)
    assert status == 409 and data["error"].startswith("Nothing was opened: ")
    assert stack.forge.opened == []
    stack.forge.writes = True                                              # once the writes are on, the same click opens it
    assert call(stack, "POST", "/api/propose", {"rule": "classes.C.start"}, headers=h)[0] == 200


def test_the_page_takes_a_propose_only_signed_in_from_itself_and_the_session_names_what_is_not_built(stack, repo):
    put(stack, ISSUES)
    body = {"rule": "classes.C.start"}
    assert call(stack, "GET", "/api/forming")[0] == 401 and call(stack, "POST", "/api/propose", body)[0] == 401
    h, _ = sign_in(stack, "tok-ann")
    assert call(stack, "POST", "/api/propose", body, headers={"Cookie": h["Cookie"]})[0] == 403
    assert call(stack, "POST", "/api/propose", body, headers={**h, "Origin": "https://evil.example"})[0] == 403
    assert stack.forge.opened == []
    _, _, data = call(stack, "POST", "/api/sign-in", {"token": "tok-ann"})
    assert not {"forming_defer", "forming_never"} & set(data["not_built"])            # built: STK-3102
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)             # mand admin: no ledger, no git
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        assert call(laptop, "GET", "/api/forming?token=t0ken", headers={"X-Mand-Token": "t0ken"})[2] == \
            {"forming": [], "repo": None}
        assert call(laptop, "POST", "/api/propose", body, headers={"X-Mand-Token": "t0ken"})[0] == 403
        assert call(laptop, "POST", "/api/forming", {**body, "word": "release", "say": "never"},
                    headers={"X-Mand-Token": "t0ken"})[0] == 403
    finally:
        laptop.shutdown()
        laptop.server_close()


def decide(srv, say, token="tok-bo", **kw):
    h, _ = sign_in(srv, token)
    return call(srv, "POST", "/api/forming", {"rule": "classes.C.start", "word": "release", "say": say, **kw}, headers=h)


def ledger_said(srv) -> list[tuple]:
    led = SQLiteLedger(srv.ledger)
    try:
        return [(t.to_state, t.rule, t.actor, t.actor_type) for t in led.transitions("policy:classes.C.start/release")]
    finally:
        led.db.close()


def test_not_now_never_and_undo_are_kept_on_the_ledger_as_the_person_and_the_pass_honours_them(stack):
    put(stack, ISSUES, shift=PAST)
    status, _, data = decide(stack, "not_now")
    assert status == 200, data
    assert (data["rule"], data["word"], data["state"], data["by"]) == ("classes.C.start", "release", "deferred", "Bo Lind")
    (f,) = forming(stack)
    assert (f["state"], f["by"], f["can_propose"], f["can_decide"]) == ("deferred", "Bo Lind", True, True) and f["at"]
    led = SQLiteLedger(stack.ledger)
    try:                                                                  # the watch's pass opens nothing for it
        assert proposals.run(local.load_rules(stack.rules), led, stack.forge, REPO, mins(PAST + 60)).proposed == 0
    finally:
        led.db.close()
    assert stack.forge.opened == []
    assert decide(stack, "never")[0] == 200
    assert forming(stack)[0]["state"] == "never"
    assert decide(stack, "undo")[0] == 200
    assert forming(stack)[0]["state"] == "ready"
    assert ledger_said(stack) == [("deferred", "policy.not_now", "bo@wexby.test", "person"),
                                  ("never", "policy.never", "bo@wexby.test", "person"),
                                  ("counting", "policy.undo", "bo@wexby.test", "person")]


def test_a_word_on_a_pattern_is_refused_for_a_person_with_no_right_a_bad_body_and_a_state_that_does_not_take_it(stack):
    put(stack, ISSUES[:2])
    status, _, data = decide(stack, "never", "tok-cara")
    assert status == 403 and "read-only for you" in data["error"]
    assert forming(stack, "tok-cara")[0]["can_decide"] is False
    assert decide(stack, "maybe")[:3:2] == (400, {"error": "Send the rule, its word and what you say: not_now, never "
                                                           "or undo."})
    status, _, data = decide(stack, "not_now")
    assert status == 409 and data["error"].startswith("Not now is for a rule change that is ready to propose")
    assert decide(stack, "undo")[0] == 409
    assert ledger_said(stack) == []


# --- the screen: Inbox and Flows · Issues, every control fired -----------------------------------------------------------
ROW = "[data-forming-rule='classes.C.start']"


def _on(row, label):
    assert row.get_by_role("button", name=label, exact=True).is_enabled(), label


def test_the_inbox_counts_a_pattern_below_three_and_offers_never_propose_this(stack, browser):
    put(stack, ISSUES[:2])
    page = _signed_in(stack, browser)
    try:
        _view(page, "area:inbox")
        page.locator("[data-tab=forming]").click()             # the Inbox's Rules forming tab (STK-2971)
        row = page.locator(ROW)
        row.wait_for()
        assert row.locator(".forming").get_attribute("data-count") == "2 of 3"
        assert row.locator(".forming").inner_text() == "2 of 3"
        assert row.locator(".s-row-d").inner_text() == ("You answered release on WX-7, WX-8. 1 more same answer and "
                                                        "Mandately proposes this rule change.")
        assert row.locator("[data-propose]").count() == 0                   # below three: nothing to propose yet
        _on(row, "Never propose this")
        assert row.locator("[data-decide=not_now]").count() == 0 and row.locator("[data-not-built]").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth") <= 1280 and page.errors == []
    finally:
        page.close()


def test_the_inbox_proposes_at_three_and_opens_the_pull_request_after_a_confirmation(stack, browser):
    put(stack, ISSUES)
    page = _signed_in(stack, browser)
    try:
        _view(page, "area:inbox")
        page.locator("[data-tab=forming]").click()             # the Inbox's Rules forming tab (STK-2971)
        row = page.locator(ROW)
        row.wait_for()
        assert row.locator(".forming").inner_text() == "3 of 3: ready to propose"
        _on(row, "Not now")
        _on(row, "Never propose this")
        row.get_by_role("button", name="Propose", exact=True).click()
        assert row.locator(".confirm .q").inner_text() == (
            'Propose "Class C work starts without a release"? It changes one line of .mandately/classes.yml, as a '
            "pull request. It merges when the owner says go.")
        row.get_by_role("button", name="Cancel").click()                    # Cancel opens nothing
        assert row.locator(".confirm").count() == 0 and stack.forge.opened == []
        row.get_by_role("button", name="Propose", exact=True).click()
        row.locator(".confirm").get_by_role("button", name="Open the pull request").click()
        status = row.get_by_role("status")
        status.wait_for()
        assert status.inner_text() == f"Proposed: {REPO}#1 is open. Open the pull request"
        assert status.get_by_role("link").get_attribute("href") == f"https://git.example/{REPO}/pull/1"
        assert len(stack.forge.opened) == 1
        _view(page, "area:overview")                                        # away and back: the count reads open
        _view(page, "area:inbox")
        page.locator("[data-tab=forming]").click()             # the Inbox's Rules forming tab (STK-2971)
        page.wait_for_selector(f"{ROW}[data-state=open]")
        assert page.locator(f"{ROW} .forming").inner_text() == "3 of 3: proposed"
        assert page.locator(f"{ROW} a.btn").get_attribute("href") == PR
        assert page.locator(f"{ROW} [data-propose]").count() == 0 and page.errors == []
    finally:
        page.close()


def test_proposed_is_said_when_the_count_reads_open_before_proposes_own_answer(stack, browser):
    """The push may read the count again before Propose's own answer lands (CI run 46084662136): the row then draws open,
    without Propose. The row keeps Propose's answer (kit/forming.tsx `Proposed`), so its line draws when the answer
    lands, in the open row. The order held here: the stack opens the pull request, says the count changed, the page
    reads it open, and only then does Propose's answer arrive."""
    from screens.held import push
    put(stack, ISSUES)
    page = _signed_in(stack, browser)
    held = []
    try:
        _view(page, "area:inbox")
        page.locator("[data-tab=forming]").click()             # the Inbox's Rules forming tab (STK-2971)
        page.locator(f"{ROW} [data-propose]").wait_for()
        page.route("**/api/propose", lambda route: held.append(route))
        page.locator(ROW).get_by_role("button", name="Propose", exact=True).click()
        with page.expect_request("**/api/propose"):
            page.locator(ROW).locator(".confirm").get_by_role("button", name="Open the pull request").click()
        _until(lambda: page.wait_for_timeout(20) or held, "Propose held on its way")
        answered = held[0].fetch()                                 # the stack opened it; its answer waits
        with page.expect_response(lambda r: "/api/forming" in r.url and r.request.method == "GET"):
            push(stack)                                            # the stack says the count changed
        page.wait_for_selector(f"{ROW}[data-state=open]")          # the page read it open, before Propose's answer
        held[0].fulfill(response=answered)
        status = page.locator(ROW).get_by_role("status")
        status.wait_for()
        assert status.inner_text() == f"Proposed: {REPO}#1 is open. Open the pull request"
        assert page.locator(f"{ROW} [data-proposed]").get_attribute("data-proposed") == f"{REPO}#1"
        assert len(stack.forge.opened) == 1 and page.errors == []
    finally:
        page.unroute("**/api/propose")
        page.close()


def test_proposed_stays_said_when_the_count_reads_open_after_proposes_own_answer(stack, browser):
    """The other order (CI run 46131171910's pages 4/6, under -n 4): Propose's answer lands and its line draws, then
    the stack's re-read of the count lands and draws the row open, which has no Propose. The line stays: the row keeps
    Propose's answer, not Propose (kit/forming.tsx `Proposed`)."""
    from screens.held import push
    put(stack, ISSUES)
    page = _signed_in(stack, browser)
    try:
        _view(page, "area:inbox")
        page.locator("[data-tab=forming]").click()             # the Inbox's Rules forming tab (STK-2971)
        row = page.locator(ROW)
        row.locator("[data-propose]").wait_for()
        row.get_by_role("button", name="Propose", exact=True).click()
        row.locator(".confirm").get_by_role("button", name="Open the pull request").click()
        status = row.get_by_role("status")
        status.wait_for()                                          # Propose's answer landed, its line drawn
        with page.expect_response(lambda r: "/api/forming" in r.url and r.request.method == "GET"):
            push(stack)                                            # then the stack says the count changed
        page.wait_for_selector(f"{ROW}[data-state=open]")          # the page read it open, after the line
        assert status.inner_text() == f"Proposed: {REPO}#1 is open. Open the pull request"
        assert row.locator(".forming").inner_text() == "3 of 3: proposed"
        assert row.locator("[data-proposed]").count() == 1 and row.locator("a.btn").count() == 0
        assert len(stack.forge.opened) == 1 and page.errors == []
    finally:
        page.close()


def test_a_read_of_the_count_that_lands_while_propose_asks_keeps_the_question(stack, browser):
    """A read of /api/forming that lands while Propose's confirmation is open redraws every row: the question stays and
    opens the pull request (STK-3123: today's page drew Propose idle and removed "Open the pull request" under the click).
    On the app the count is read again when the stack says it changed (screens/held.py): Ann says never on another
    pattern through the stack, the stack's pass pushes, and that read is held until the question is seen up. The reads
    after it stay held, so nothing draws the row open between the test's reads of the status (STK-3363)."""
    from screens.held import push
    put(stack, ISSUES)
    put(stack, ["WX-4", "WX-5"], word="hold", shift=10)
    page = _signed_in(stack, browser)
    held = []
    try:
        _view(page, "area:inbox")
        page.locator("[data-tab=forming]").click()             # the Inbox's Rules forming tab (STK-2971)
        ready = page.locator(f"{ROW}[data-state=ready]")
        ready.wait_for()
        ready.get_by_role("button", name="Propose", exact=True).click()
        other = next(f for f in forming(stack) if f["state"] == "forming")
        status, _, said = call(stack, "POST", "/api/forming", {"rule": other["rule"], "word": other["word"], "say": "never"},
                               headers=sign_in(stack, "tok-ann")[0])
        assert status == 200, said
        page.route("**/api/forming", lambda route: held.append(route) if route.request.method == "GET" else route.continue_())
        with page.expect_request(lambda r: r.method == "GET" and "/api/forming" in r.url):
            push(stack)                                                     # the watch's pass: the count read anew
        assert ready.locator(".confirm").count() == 1                       # the question is up as the read lands
        _until(lambda: page.wait_for_timeout(20) or held, "the count's read held on its way")
        held[0].continue_()
        page.locator(f"{ROW}[data-state=never]").wait_for()                 # the read's answer redrew every row
        ready.locator(".confirm").get_by_role("button", name="Open the pull request").click()
        ready.get_by_role("status").wait_for()
        assert ready.get_by_role("status").inner_text() == f"Proposed: {REPO}#1 is open. Open the pull request"
        assert len(stack.forge.opened) == 1 and page.errors == []
    finally:
        page.close()


def test_flows_issues_shows_the_count_on_the_release_step_and_a_read_only_person_may_not_propose(stack, browser):
    put(stack, ISSUES)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    try:
        page.goto(stack.url)
        page.fill("#mand-token", "tok-cara")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-person]")
        _view(page, "flow:request")
        page.locator(".pstep", has_text="release").first.click()
        row = page.locator(ROW)
        row.wait_for()
        assert row.locator(".forming").inner_text() == "3 of 3: ready to propose"
        assert row.get_by_role("button", name="Propose", exact=True).is_disabled()
        assert "read-only" in row.inner_text()
        page.locator(".pstep", has_text="merge").click()                    # merge asks for another right: nothing forms here
        page.locator("[data-forming-none]").wait_for()
        assert page.locator("[data-forming-none]").inner_text() == \
            "Nothing is forming at this step for what users see work: no answer was given 3 times."
        assert stack.forge.opened == [] and page.errors == []
    finally:
        page.close()


def test_the_inbox_fires_not_now_never_propose_this_and_undo_and_the_ledger_keeps_each(stack, browser):
    put(stack, ISSUES, shift=PAST)
    page = _signed_in(stack, browser)                                     # Ann Smith, the owner
    try:
        _view(page, "area:inbox")
        page.locator("[data-tab=forming]").click()
        row = page.locator(ROW)
        row.wait_for()
        row.get_by_role("button", name="Not now", exact=True).click()
        page.wait_for_selector(f"{ROW}[data-state=deferred]")
        assert row.locator(".forming").inner_text() == "3 of 3: not now"
        assert row.locator(".s-row-d").inner_text().startswith(
            "You answered release on WX-7, WX-8, WX-9. Ann Smith said not now on ")
        assert row.locator(".s-row-d").inner_text().endswith(
            ". Mandately opens the pull request after the next same answer, or you can propose it now.")
        _on(row, "Propose")                                               # Propose still opens it

        row.get_by_role("button", name="Undo", exact=True).click()
        page.wait_for_selector(f"{ROW}[data-state=ready]")
        row.get_by_role("button", name="Never propose this", exact=True).click()
        page.wait_for_selector(f"{ROW}[data-state=never]")
        assert row.locator("[data-never]").inner_text() == "Never proposed"
        assert row.locator(".forming").inner_text() == "3 of 3"
        assert "Ann Smith said never propose this on " in row.locator(".s-row-d").inner_text()
        assert row.locator("[data-propose]").count() == 0
        assert page.locator("[data-tab=forming]").inner_text().strip().endswith("0")       # never: not in the count

        row.get_by_role("button", name="Undo", exact=True).click()
        page.wait_for_selector(f"{ROW}[data-state=ready]")
        assert row.locator(".forming").inner_text() == "3 of 3: ready to propose"
        assert ledger_said(stack) == [("deferred", "policy.not_now", "ann@wexby.test", "person"),
                                      ("counting", "policy.undo", "ann@wexby.test", "person"),
                                      ("never", "policy.never", "ann@wexby.test", "person"),
                                      ("counting", "policy.undo", "ann@wexby.test", "person")]
        assert stack.forge.opened == [] and page.errors == []
    finally:
        page.close()
