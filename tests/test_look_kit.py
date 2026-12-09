"""The look kit (core.look_kit, STK-4844): a look's frames from the comment before it, each beside its frame before (the
base commit's from the box, else what the last look saw), the consent's `visual` reference, what the box measured on
each, and a pixel comparison where the look says nothing should change; as `mand look` prints it for a deputy."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fake_png import frame, png
from mandately.core import look_kit
from mandately.core.ledger import Row, SQLiteLedger

T = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
NOW, BEFORE = png(frame(at=(2, 3))), png(frame())
MEASURES = {"elements": 9, "contrast": {"checked": 4, "failed": 1, "unknown": 0, "shown": [
    {"what": "p.hint", "text": "Pale", "ratio": 2.32, "need": 4.5, "color": "#aaaaaa", "ground": "#ffffff"}]},
    "grid": {"unit": 4, "checked": 9, "off": 0, "shown": []}, "tokens": None}


class Board:
    """The board's comments with images, by issue: [(posted at, {name: bytes})]."""

    def __init__(self, posts: dict[str, list[tuple[datetime, dict]]]) -> None:
        self.posts, self.reads = posts, 0

    def comment_images(self, ref, before, most, under):
        self.reads += 1
        found = [p for p in self.posts.get(ref, []) if p[0] < before]
        return max(found, key=lambda p: p[0]) if found else None


def mins(n: float) -> datetime:
    return T + timedelta(minutes=n)


def ledger(same: bool = True, box: bool = True, last: bool = False) -> SQLiteLedger:
    led = SQLiteLedger()
    led.put(Row("board:WX-7", "request", "in_progress", mins(0), mins(0), consent={
        "description": "scope: wx/api:app/*\ncheck: visual\nvisual: [the mockup](https://example.com/mockup)"}))
    if last:
        led.put(Row("board:WX-7/asks/a0", "ask", "answered", mins(1), mins(3), closed=mins(3), refs=["board:WX-7"],
                    data={"needs": "test", "what": "Look at the first head?", "replies": ["ok"], "took": "ok",
                          "word": "ok", "by": "ann", "said_at": mins(3).isoformat(), "asked_by": "claude"}))
    led.put(Row("board:WX-7/asks/a1", "ask", "open", mins(10), mins(10), refs=["board:WX-7", "board:WX-9"],
                data={"needs": "test", "what": "Does the search page look unchanged?", "child": "WX-9",
                      "replies": ["ok", "changes: <what to fix>"], "recommended": "ok", "asked_by": "claude",
                      **({"same": True} if same else {})}))
    if box:
        led.put(Row("box:wx/api#5/1", "box", "up", mins(4), mins(6), refs=["git:wx/api#5", "board:WX-7"],
                    data={"verdict": {"sha": "1" * 40, "at": mins(6).isoformat(), "passed": True, "look": {
                        "files": ["shots/01-390.png", "before/01-390.png"], "before": {"sha": "9" * 40, "frames": []},
                        "frames": [{"route": "/", "width": 390, "file": "01-390.png", "ok": True, "overflow": False,
                                    "measures": MEASURES}]}}}))
    return led


def kit_of(led, board):
    from mandately.core import policy
    pol = policy.load(policy.DEFAULT_PACK)
    (ask, *_) = look_kit.looks("WX-7", led)
    return look_kit.kit(ask, pol, led, look_kit.Frames(board)), ask


def test_a_looks_kit_pairs_each_box_frame_with_the_base_commits_and_names_what_it_measured():
    board = Board({"WX-7": [(mins(7), {"shots-01-390.png": NOW, "before-01-390.png": BEFORE}),
                            (mins(12), {"later.png": NOW})]})       # posted after the look: not its frames
    k, ask = kit_of(ledger(), board)
    assert k["ask"]["same"] and k["ask"]["on"] == "WX-9" and k["ask"]["replies"] == ["ok", "changes: <what to fix>"]
    assert k["reference"] == {"text": "[the mockup](https://example.com/mockup)", "url": "https://example.com/mockup"}
    assert k["before"] == {"source": "base", "sha": "9" * 40, "why": None}
    [f] = k["frames"]
    assert (f["name"], f["before"], f["route"], f["width"], f["measures"]) == (
        "shots-01-390.png", "before-01-390.png", "/", 390, MEASURES)
    frames = look_kit.Frames(board)
    now, before = look_kit.pair_bytes(k, f["name"], frames, ask, ledger())
    assert (now, before) == (NOW, BEFORE)
    c = look_kit.compared(now, before)
    assert (c["same"], c["changed"], c["rows"], c["says"]) == (
        False, 1, [3, 3], "1 of 30 pixels changed (3.33%), in rows 4 to 4.")
    assert look_kit.compared(BEFORE, BEFORE)["says"] == "No pixel changed: 6 by 5, the same as before."
    text = look_kit.text(k, {f["name"]: c})
    assert text.splitlines()[:5] == [
        "The look on WX-9, for WX-7, asked 4 December 2026 10:10 UTC: Does the search page look unchanged?",
        "It says nothing should change: each frame is compared with its frame before.",
        "Reference: https://example.com/mockup",
        "Frames: 1, posted on WX-7 at 4 December 2026 10:07 UTC.",
        f"Frames before: the base commit {'9' * 12}, framed by the box check."]
    assert "  Contrast: 1 of 4 texts under AA; p.hint \"Pale\", 2.32 of 4.5 (#aaaaaa on #ffffff)." in text
    assert "  Tokens: not measured, as connections.yml `cloud.tokens` names no file." in text
    assert text.endswith("  1 of 30 pixels changed (3.33%), in rows 4 to 4.\nPixel by pixel: 0 frames the same, "
                         "1 changed, 0 not compared.\nReply on WX-9: `ok` or `changes: <what to fix>`.\n")


def test_without_a_base_frame_the_frames_before_are_what_the_last_look_saw():
    board = Board({"WX-7": [(mins(0.5), {"inbox.png": BEFORE}), (mins(7), {"inbox.png": NOW})]})
    k, ask = kit_of(ledger(box=False, last=True), board)
    assert (k["before"]["source"], k["before"]["word"], k["before"]["by"]) == ("look", "ok", "ann")
    [f] = k["frames"]
    assert (f["name"], f["before"], f["measures"]) == ("inbox.png", "inbox.png", None)
    assert look_kit.pair_bytes(k, "inbox.png", look_kit.Frames(board), ask, ledger(box=False, last=True)) == (
        NOW, BEFORE)
    text = look_kit.text(k)
    assert "Frames before: the frames the last look saw, answered `ok` by ann." in text
    assert "  Not measured: no box check framed it." in text


def test_a_look_with_no_frames_or_no_board_says_why_and_no_frame_before_says_how_to_get_one():
    k, _ = kit_of(ledger(), Board({}))
    assert k["unread"] == ("No comment on WX-7 before the look was asked had frames. The look reads the frames posted "
                           "before it, as the box check posts them.") and k["frames"] == []
    (ask, *_) = look_kit.looks("WX-7", ledger())
    from mandately.core import policy
    k = look_kit.kit(ask, policy.load(policy.DEFAULT_PACK), ledger(), None)
    assert look_kit.text(k).endswith("Mandately reads a look's frames through your board connection, and none is set "
                                     "up here.\n")
    k, _ = kit_of(ledger(box=False), Board({"WX-7": [(mins(7), {"a.png": NOW})]}))
    assert k["before"]["why"].startswith("no look on this work was answered before, and the box framed no base")


def test_the_frames_are_read_from_the_board_once():
    board = Board({"WX-7": [(mins(7), {"shots-01-390.png": NOW, "before-01-390.png": BEFORE})]})
    led = ledger()
    (ask, *_) = look_kit.looks("WX-7", led)
    from mandately.core import policy
    frames = look_kit.Frames(board)
    k = look_kit.kit(ask, policy.load(policy.DEFAULT_PACK), led, frames)
    look_kit.pair_bytes(k, "shots-01-390.png", frames, ask, led)
    assert board.reads == 1                     # WX-7 alone holds frames: its request is none


def test_a_look_asked_again_on_the_same_frames_has_no_frames_before_and_never_compares_a_frame_with_itself():
    """Review of STK-4844 (2): a look answered `changes:`, asked again `same` before a new box verdict, read the frames
    before from the very comment its own frames came from, and said 'No pixel changed'."""
    board = Board({"WX-7": [(mins(0.5), {"inbox.png": NOW})]})       # the one comment, before both looks
    led = ledger(box=False, last=True)
    k, ask = kit_of(led, board)
    assert (k["before"]["source"], k["before"]["why"]) == ("look", look_kit.SAME_POST)
    [f] = k["frames"]
    assert f["before"] is None
    assert look_kit.pair_bytes(k, "inbox.png", look_kit.Frames(board), ask, led) == (NOW, None)
    got = look_kit.compare_all(look_kit.pairs(k, look_kit.Frames(board), ask, led))
    assert got == {"inbox.png": look_kit.UNPAIRED}
    text = look_kit.text(k, got)
    assert f"Frames before: none, as {look_kit.SAME_POST}." in text
    assert "No pixel changed" not in text
    assert text.splitlines()[-2] == ("Pixel by pixel: 0 frames the same, 0 changed, 1 not compared: 1 with no frame "
                                     f"before, as {look_kit.SAME_POST}.")


def test_a_looks_result_counts_every_frame_the_same_changed_and_not_compared_with_why():
    """Review of STK-4844 (3): one line for the look, a frame with no pair counted, never skipped."""
    board = Board({"WX-7": [(mins(7), {"shots-a.png": BEFORE, "before-a.png": BEFORE, "shots-b.png": NOW,
                                       "before-b.png": BEFORE, "shots-c.png": NOW, "shots-d.png": b"not a png",
                                       "before-d.png": BEFORE})]})
    led = ledger(box=False)
    led.put(Row("box:wx/api#5/1", "box", "up", mins(4), mins(6), refs=["git:wx/api#5", "board:WX-7"],
                data={"verdict": {"sha": "1" * 40, "at": mins(6).isoformat(), "look": {
                    "before": {"sha": "9" * 40}, "frames": []}}}))
    k, ask = kit_of(led, board)
    got = look_kit.compare_all(look_kit.pairs(k, look_kit.Frames(board), ask, led))
    assert {n: (c.get("same"), c.get("error")) for n, c in got.items()} == {
        "shots-a.png": (True, None), "shots-b.png": (False, None), "shots-c.png": (None, "unpaired"),
        "shots-d.png": (None, "unread")}
    r = look_kit.result(k, got)
    assert (r["same"], r["changed"], r["not"]) == (1, 1, 2)
    assert r["says"] == ("Pixel by pixel: 1 frame the same, 1 changed, 2 not compared: 1 with no frame before, "
                         "1 in a form this does not read.")
    text = look_kit.text(k, got)
    assert "  Not compared: it has no frame before by its name." in text
    assert "  Not compared: it is not a PNG." in text
    assert r["says"] in text
