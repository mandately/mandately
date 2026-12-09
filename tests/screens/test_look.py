"""Inbox > a look (ui/src/screens/look/, cli/look.py, STK-4844): its tests, its place in the menu and its rows of the
headless check (cli/page.py). The look's kit as the stack's page and `mand look` read it: its frames, read from the board
as the signed-in person, each beside its frame before with what the box measured on it, the consent's reference, a
comparison pixel by pixel where the look says nothing should change, and its replies, `changes:` with its words."""
from __future__ import annotations

import base64
import datetime
import threading

import pytest

from fake_png import frame, png
from mandately.cli import admin
from mandately.core import look_kit
from mandately.core import words as core_words
from mandately.core.ledger import Row, SQLiteLedger
from stack_page import OWNER, SCHEMES, WIDTHS, _Frames, _listed, _shots, _team_rules, element_frame, pinned
from test_reads import CONNECTIONS
from test_signin import ENV, call, multica, sign_in  # noqa: F401 - fixtures

PLACES: dict = {}                               # under the Inbox, which opens it from the look's row: not in the menu
FRAMED = {"look:page": ("Inbox", _listed("Inbox"))}
FRAMED_AT = {"look:page": 25}
OPENS = {"look:page": "look:page:WX-3"}         # the made week holds no look: the page's empty state

T = datetime.datetime(2026, 12, 4, 10, 0, tzinfo=datetime.timezone.utc)
ASK = "board:WX-7/asks/a1"
MEASURES = {"elements": 41, "contrast": {"checked": 12, "failed": 1, "unknown": 0, "shown": [
    {"what": "p.hint", "text": "3 results", "ratio": 2.85, "need": 4.5, "color": "#9a9a9a", "ground": "#ffffff"}]},
    "grid": {"unit": 4, "checked": 41, "off": 1, "shown": [{"what": "ul.results", "off": ["padding-top 13px"]}]},
    "tokens": {"known": 14, "checked": 30, "off": 0, "shown": []}}
SAME, CHANGED = png(frame(w=40, h=30)), png(frame(w=40, h=30, at=(5, 12)))


def mins(n: float) -> datetime.datetime:
    return T + datetime.timedelta(minutes=n)


def made(led: SQLiteLedger) -> None:
    """WX-7, whose consent says `check: visual` and names its reference; its box check at its head, which framed its
    base too and measured the frame; and the look an agent asked on it, saying nothing should change."""
    led.put(Row("board:WX-7", "request", "in_progress", mins(0), mins(0), impact="C", data={"title": "Search"},
                consent={"description": "scope: wexby/web:app/*\ncheck: visual\n"
                                        "visual: https://example.com/search-mockup"}))
    led.put(Row("box:wexby/web#5/1", "box", "up", mins(2), mins(6), refs=["git:wexby/web#5", "board:WX-7"],
                data={"verdict": {"sha": "1" * 40, "at": mins(6).isoformat(), "passed": True, "look": {
                    "files": ["shots/01-390.png", "before/01-390.png"], "before": {"sha": "9" * 40, "frames": []},
                    "frames": [{"route": "/search", "width": 390, "file": "01-390.png", "ok": True,
                                "overflow": False, "measures": MEASURES}]}}}))
    led.put(Row(ASK, "ask", "open", mins(10), mins(10), owner="test", refs=["board:WX-7"],
                data={"needs": "test", "who": [OWNER], "rule": "ask.agent", "asked_by": "builder@wexby.test",
                      "what": "Does the search page look unchanged at 1a2b3c4?", "same": True,
                      "replies": ["ok", "changes: <what to fix>"], "offers": ["ok", "changes: <what to fix>"],
                      "recommended": "ok", "waiting_since": mins(10).isoformat(), "head": "ASK (test): x"}))


def frames_on(multica, now: bytes, before: bytes) -> None:  # noqa: F811
    """The box check's verdict on WX-7, its frames attached, as Multica lists and gives them."""
    multica.routes["/api/issues/WX-7/comments"] = [
        {"id": "c1", "created_at": mins(7).isoformat().replace("+00:00", "Z"), "content": "Verified on box: pass",
         "attachments": [{"id": "f1", "filename": "shots-01-390.png", "content_type": "image/png",
                          "size_bytes": len(now)},
                         {"id": "f2", "filename": "before-01-390.png", "content_type": "image/png",
                          "size_bytes": len(before)}]}]
    multica.files.update({"/api/attachments/f1/download": now, "/api/attachments/f2/download": before})


@pytest.fixture
def look_srv(tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over `made`'s ledger, the board giving WX-7's frames, signed in as Ann (the owner)."""
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": CONNECTIONS})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        made(led)
    finally:
        led.db.close()
    frames_on(multica, CHANGED, SAME)
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token, srv.state, srv.work = (state / "ledger.db", work / ".mandately",
                                                                        "Look", "tok-ann", state, work)
    srv.multica = multica
    pinned(srv, mins(20))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _get(srv, path: str, head: dict | None = None) -> tuple[int, dict]:
    status, _, data = call(srv, "GET", path, headers=head or sign_in(srv, "tok-ann")[0])
    return status, data


def test_the_look_page_reads_its_kit_as_mand_look_prints_it(look_srv, monkeypatch, capsys):
    """The page's read and `mand look` are one kit (core.look_kit): the same text from the page's read as the command
    prints, from the stack's ledger and the board, and the comparison it prints for a look that says nothing should
    change is the page's."""
    from mandately import cli
    from mandately.cli import local, signin
    status, got = _get(look_srv, "/api/look?key=WX-7")
    assert status == 200, got
    assert (got["ask"]["id"], got["ask"]["same"], got["ask"]["on"]) == (ASK, True, "WX-7")
    assert got["reference"]["url"] == "https://example.com/search-mockup"
    assert got["before"] == {"source": "base", "sha": "9" * 40, "why": None}
    [f] = got["frames"]
    assert (f["name"], f["before"], f["route"], f["width"]) == ("shots-01-390.png", "before-01-390.png", "/search", 390)
    assert f["says"][0] == 'Contrast: 1 of 12 texts under AA; p.hint "3 results", 2.85 of 4.5 (#9a9a9a on #ffffff).'
    assert [w["label"] for w in got["words"]] == ["Ok", "Changes", "Hold"]
    assert [w["fill"] for w in got["words"]] == [None, "<what to fix>", None]
    status, compared = _get(look_srv, "/api/look-compare?key=WX-7&ask=" + ASK + "&name=shots-01-390.png")
    assert status == 200 and compared["says"] == "1 of 1,200 pixels changed (0.08%), in rows 13 to 13."
    status, every = _get(look_srv, "/api/look-compare?key=WX-7&ask=" + ASK)      # the look's one line (STK-4844)
    assert status == 200 and every["frames"]["shots-01-390.png"]["says"] == compared["says"]
    assert every["result"]["says"] == "Pixel by pixel: 0 frames the same, 1 changed, 0 not compared."
    board = signin.board_reader(look_srv.multica.url, "wexby")("tok-ann")
    monkeypatch.setattr(local, "connect", lambda conns, *a, **k: (board, None))
    assert cli.main(["-C", str(look_srv.work), "look", "WX-7", "--unmerged", "--state", str(look_srv.state)]) == 0
    printed = capsys.readouterr().out
    page = {k: got[k] for k in ("ask", "reference", "frames", "before", "from", "unread")}
    assert printed == look_kit.text(page, {f["name"]: {k: v for k, v in compared.items() if k != "name"}})
    assert "  1 of 1,200 pixels changed (0.08%), in rows 13 to 13.\nPixel by pixel: 0 frames the same, 1 changed, 0 " \
        "not compared.\nReply on WX-7: `ok` or `changes: <what to fix>`." in printed


def test_a_frame_and_its_frame_before_are_read_as_the_person_and_given_as_data(look_srv):
    q, head = f"key=WX-7&ask={ASK}&name=shots-01-390.png", sign_in(look_srv, "tok-ann")[0]
    _, now = _get(look_srv, f"/api/look-frame?{q}", head)
    _, before = _get(look_srv, f"/api/look-frame?{q}&before=1", head)
    assert base64.b64decode(now["src"].removeprefix("data:image/png;base64,")) == CHANGED
    assert base64.b64decode(before["src"].removeprefix("data:image/png;base64,")) == SAME
    assert before["name"] == "before-01-390.png"
    status, none = _get(look_srv, f"/api/look-frame?key=WX-7&ask={ASK}&name=other.png", head)
    assert status == 404 and none["error"].startswith("The look holds no frame other.png.")
    assert look_srv.multica.calls.count("/api/issues/WX-7/comments") == 1        # read once, kept for the session


def test_an_issue_with_no_look_is_the_pages_empty_state_and_a_look_opens_from_the_inbox(look_srv):
    status, got = _get(look_srv, "/api/look?key=WX-3")
    assert status == 200 and got["ask"] is None and got["none"].startswith("No look was asked on WX-3.")
    look_srv.keeper.settle()
    _, inbox = _get(look_srv, "/api/inbox")
    look_srv.keeper.settle()
    _, inbox = _get(look_srv, "/api/inbox")
    [row] = [n for n in inbox["now"] if n["issue"] == "WX-7"]
    assert {"label": "Open the look kit", "look": "WX-7"} in row["acts"]


def _search(browser, width: int, results: str) -> bytes:
    """A frame of a small search page, as a box's shots take one: what the look shows."""
    p = browser.new_page(viewport={"width": width, "height": 600})
    try:
        p.set_content("<body style='margin:0;font:16px sans-serif;background:#fff;color:#1d2a24'>"
                      "<header style='padding:16px;background:#1f5f4a;color:#fff'>Search</header>"
                      "<main style='padding:16px'><input value='red bricks' style='width:100%;padding:8px'>"
                      f"<p style='color:#9a9a9a'>{results}</p><ul style='padding-top:13px'>"
                      + "".join(f"<li>Brick {i}</li>" for i in range(1, 6)) + "</ul></main></body>")
        return p.screenshot(full_page=True)
    finally:
        p.close()


def test_the_look_page_draws_its_kit_at_400_and_1280_px_light_and_dark_and_takes_changes_with_its_words(
        look_srv, browser, tmp_path):
    """The look as a person answers it, framed at both widths and schemes as the headless check frames a screen: what is
    asked with Nothing should change, the reference, the frame beside its frame before, what the box measured and the
    comparison with the look's one line, no console error and no sideways scroll. The frames are `look-page-look-<width>-<scheme>.png`, with
    MAND_SHOTS_DIR set in that folder too. Then `changes:` takes the person's words and keeps them as their reply."""
    frames_on(look_srv.multica, _search(browser, 390, "3 results"), _search(browser, 390, "5 results"))
    look_kit.COMPARED.clear()
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(look_srv, browser, width, scheme, into)
            try:
                frames.show("look:page:WX-7")
                p = frames.page
                p.locator("[data-frame='shots-01-390.png'] [data-shown=before] img").wait_for()
                p.locator("[data-compared=changed]").wait_for()
                assert p.locator("[data-look-same]").inner_text() == "Nothing should change"
                assert p.locator("[data-look-before=base]").inner_text().startswith("Frames before: the base commit 9999")
                assert p.locator("[data-measure-line]").first.inner_text().startswith("Contrast: 1 of 12 texts under AA")
                assert "pixels changed" in p.locator("[data-compared]").inner_text()
                p.locator("[data-look-result=not-same]").wait_for()        # the look's one line (STK-4844)
                assert p.locator("[data-look-result]").inner_text() == (
                    "Pixel by pixel: 0 frames the same, 1 changed, 0 not compared.")
                assert p.locator("[data-look-reference] a").get_attribute("href") == "https://example.com/search-mockup"
                frames.save("look-page")
                element_frame(p, p.locator("[data-frame='shots-01-390.png']"),
                              into[-1] / f"look-frame-pair-{width}-{scheme}.png")
                found = frames.check("look:page:WX-7")
                if found:
                    wrong[f"{width}-{scheme}"] = found
                if (width, scheme) == (1280, "light"):
                    box = p.locator("[data-fill=changes]")
                    assert box.locator("button").is_disabled()
                    box.locator("input").fill("the hint under the field is too pale")
                    box.locator("[data-word] button").click()
                    p.locator(".confirm .btn.primary").click()
                    box.locator("[data-word] button[data-said]").wait_for()
            finally:
                frames.page.close()
    assert wrong == {}, wrong
    led = SQLiteLedger(look_srv.ledger)
    try:
        said = [s for _, s in core_words.waiting(led)]
    finally:
        led.db.close()
    assert [(s.ref, s.text, s.actor) for s in said] == [("WX-7", "changes: the hint under the field is too pale",
                                                          OWNER)]
