"""A person's `box <hours>` on a change's issue (STK-3042 B50): its test box stays up that many hours from the word,
idle or not and past `max_hours`, as the control plane's `box <hours>` did (tools/boxminter.py BOX_CMD and
box_extension: "deleted at max_hours whatever happens unless his own `box <hours>` extends it"; the idle rule skips a
box it holds). Said by a person with the `box` right, or the owner. Through `watch.run_once` on test_minter.py's world:
WX-7 asks for a check of wx/api#5, and its box may be idle 1 hour and live 3."""
from __future__ import annotations

from datetime import timedelta

from conftest import aged, blanked
from mandately.core import boxes, control, migrations, minter
from mandately.core.events import Actor, Event
from mandately.core.ledger import Transition
from test_minter import ANN, DEV, issue, mins, pol, world  # noqa: F401 - the rules fixture


def say(w, n: float, text: str, who: str = ANN, ref: str = "WX-7") -> None:
    w.board.held.append(Event("board", "issue.comment", mins(n), ref, Actor(who, who, "person"), {"text": text},
                              id=f"c:{ref}:{n}"))


def said(w, ref: str = "WX-7") -> list[tuple[str, str]]:
    return [(t.verdict, t.reason) for t in w.ledger.transitions(f"board:{ref}") if t.rule == minter.HOURS]


def test_box_hours_keeps_the_box_up_idle_and_past_its_cap_until_the_hours_run_out(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, verify="true", cfg=boxes.Settings(idle_hours=1, max_hours=3))
    w.check(2)
    say(w, 10, "box 24: I test it tomorrow")
    w.run(11)
    end = mins(10) + timedelta(hours=24)
    assert said(w) == [("proceed", f"{ANN} keeps the test box of WX-7 up until {control.clock(end, pol.tz)}, idle or "
                                   "not: 24 hours from this word.")]
    [row] = w.box_rows()
    assert row.data["until"] == end.isoformat()                         # what `mand health` reads
    moved = [t.reason for t in w.ledger.transitions(row.id) if t.rule == "minter.extended"]
    assert moved == [f"Box {row.data['name']} runs until {end.isoformat()}: {ANN} said `box 24` on WX-7."]
    w.run(90)                                                           # unused for over an hour: held
    w.run(5 * 60)                                                       # past its 3 hours: held
    assert w.cloud.up() == ["fake-1"]
    w.run(24 * 60 + 11)                                                 # the hours ran out
    assert w.cloud.up() == []
    assert len([t for t in w.ledger.transitions(row.id) if t.rule == "minter.extended"]) == 1   # recorded once


def test_a_later_shorter_word_never_shortens_what_an_earlier_one_gave(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, verify="true", cfg=boxes.Settings(idle_hours=1, max_hours=3))
    w.check(2)
    say(w, 10, "box 24")
    say(w, 20, "box 2")
    w.run(21)
    [row] = w.box_rows()
    assert row.data["until"] == (mins(10) + timedelta(hours=24)).isoformat()


def test_box_hours_from_someone_without_the_box_right_or_without_a_box_changes_nothing(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, verify="true", cfg=boxes.Settings(idle_hours=1, max_hours=3))
    w.board.held.append(issue("WX-8"))                                  # an issue that asks for no check
    say(w, 1, "box 24", ref="WX-8")
    w.check(2)
    say(w, 10, "box 24", who=DEV)
    say(w, 11, "box 0")
    w.run(12)
    assert said(w) == [("refuse", f"{DEV} said `box 24` without holding `box`, so it changes nothing."),
                       ("refuse", "Say how many hours, 1 to 999, such as `box 24`. Nothing changed.")]
    assert said(w, "WX-8") == [("refuse", "WX-8 has no test box up, so `box 24` changes nothing: a box comes with a "
                                          "check its issue asks for (metadata `verify` or `shots`).")]
    w.run(90)
    assert w.cloud.up() == []                                           # idle, as before


def test_box_hours_are_read_from_the_words_data_and_a_ledger_from_before_reads_alike(tmp_path, pol):  # noqa: F811
    """STK-3335: a `box <hours>` word's record carries the comment it was said in (`base`) and a standing word its
    hours, as data; the box's end and the word that wants it back read the same with no value in any event id, and
    from the same ledger made old and migrated."""
    w = world(tmp_path, pol, verify="true", cfg=boxes.Settings(idle_hours=1, max_hours=3))
    w.check(2)
    say(w, 10, "box 24")
    say(w, 12, "box 0")                                                 # refused: no hours
    w.run(13)
    [row] = w.box_rows()
    assert [t.data for t in w.ledger.transitions("board:WX-7") if t.rule == minter.HOURS] == [
        {"base": "c:WX-7:10", "hours": 24}, {"base": "c:WX-7:12"}]

    def read(led) -> tuple:
        end, word = minter.held_until(led.get(row.id), led)
        return end, word.data["hours"], minter._asked("WX-7", led, mins(13))[1:]
    got = read(w.ledger)
    assert got == (mins(10) + timedelta(hours=24), 24, (ANN, "box 24"))
    assert read(blanked(w.ledger, tmp_path / "blank.db")) == got
    assert read(aged(w.ledger, tmp_path / "old.db")) == got
    from mandately.core import replay                                   # the replay's table reads alike too
    table = list(replay._box_hours(pol, w.ledger))
    assert [d["verdict"] for d in table] == [got[0].isoformat()] * 2
    assert list(replay._box_hours(pol, aged(w.ledger, tmp_path / "old2.db"))) == table


def test_a_box_word_from_before_takes_its_whole_comment_id_as_its_base_though_it_holds_a_hash():
    """STK-3335: the step to schema 4 reads a box word's id to its last `#box`: a GitHub comment's id keeps its `#`."""
    def word(event: str, rule: str = minter.HOURS) -> dict:
        return migrations.fill(Transition("board:WX-7", mins(1), "todo", ANN, "person", event=event, rule=rule))
    assert word("github:wx/api#41:comment:9#box:hours=24") == {"base": "github:wx/api#41:comment:9", "hours": 24,
                                                               "filled": 4}
    assert word("github:wx/api#41:comment:9#box") == {"base": "github:wx/api#41:comment:9", "filled": 4}
    assert word("c:1#box:ready", minter.READY) == {"base": "c:1", "filled": 4}
    assert word("c:1#box:hours=24", minter.READY) == {} and word("c:1#boxes", minter.HOURS) == {}


def test_box_hours_is_read_from_the_first_line():
    assert minter.hours_word("box 24") == 24 and minter.hours_word("**Box** 4h - the review") == 4
    assert minter.hours_word("box 12 hours") == 12 and minter.hours_word("box") == 0
    for text in ("box it up", "boxes 3", "the box 3", "box 1000"):
        assert minter.hours_word(text) is None
