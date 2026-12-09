"""The class word (STK-3326): `class <name>` and a team's `expedite` set the class of work that admission, the WIP and a
`pause` read.

The control plane's rule (its policy/lifecycle.yml:452, `{event: class, role: intake}`; cp/intake.py:1840-1849): a
releaser's `class <c>` set the row's class, and `expedite` released work not yet released with the class expedite, or
set it on work released already; the newest such word was the class in force, and the board's metadata `class` was
written to match (cp/intake.py:776 `board_class`). Two live cases Mandately missed: the owner's `class: expedite` on
STK-3293 (13 November 2026, 17:26Z) and on STK-3387 (17:57Z) each got an agent's "Done" and set nothing; a host
session set metadata `class` on the board by hand both times, and STK-3293 took its slot back at 17:32Z as standard.

Which classes exist (classes.yml `work_classes`) and which words set one (lifecycle.yml `words`) are the team's rules.
Through `watch.run_once` on test_delegation.py's board in memory, on the default pack with the class table of the
control plane's selection.yml (A16: metadata `class` on it or above it)."""
from __future__ import annotations

import pytest

from mandately.core import control, dispatch, engine, policy, selection
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_delegation import ANN, BO, BUILDER, Board, rules, run

CY = "cy@wexby.example"                         # a person people.yml gives no right
MD = {"ledger_kind": "request", "impact": "C"}
CLASSES = "work_classes: [expedite, fixed_date, standard, intangible]\n"


class Meta(Board):
    """test_delegation's board, which also keeps metadata: each write it took, and `refuse` writes it turns away."""
    capabilities = Board.capabilities | frozenset({"issues"})

    def __init__(self) -> None:
        super().__init__()
        self.written: list[tuple[str, dict]] = []
        self.refuse = 0

    def set_metadata(self, ref, metadata):
        if not self.writes:
            from mandately.adapters.base import WritesOff
            raise WritesOff("memory", "board")
        if self.refuse:
            self.refuse -= 1
            raise RuntimeError("503 from the board")
        self.written.append((ref, dict(metadata)))


def with_classes(tmp_path, words: str = "") -> policy.PolicySet:
    """test_delegation's rules (the class table reads metadata `class`), with the control plane's classes of work and,
    when given, lifecycle.yml `words`."""
    rules(tmp_path)
    d = tmp_path / ".mandately"
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + CLASSES)
    if words:
        (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + words)
    pol = policy.load(d)
    pol.reviewers = pol.release_reviewers = ("agent-review",)
    return pol


def say(b: Board, minutes: float, text: str, who: str = ANN, ref: str = "WX-1", **data) -> None:
    actor = Actor(who, who.split("@")[0], "agent" if who == BUILDER.id else "person")
    b.add("issue.comment", minutes, ref, actor, text=text, metadata=data.pop("metadata", MD), **data)


def class_of(pol, led, ref: str, minutes: float):
    from test_delegation import T0
    from datetime import timedelta
    sel = pol.selection
    return selection.class_of(sel, selection.issue_facts(ref, T0 + timedelta(minutes=minutes), pol, led,
                                                         sel.get("params") or {}))[0]


def test_class_expedite_on_released_work_sets_the_class_admission_and_a_pause_read(tmp_path):
    """STK-3293: released, admitted as standard, then the owner's `class: expedite`, and an agent's "Done" six seconds
    later, whose event carries the board's metadata without a class. The word's class stands: metadata `class` on the
    row, the admission's class, and so the class table, dispatch's class and a `pause` read expedite."""
    pol, b, led = with_classes(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0, "C")
    say(b, 1, "release")
    run(pol, led, b, 2, first=True)
    row = led.get("board:WX-1")
    row.data["admission"] = {"verdict": "admit", "why": "A14: a slot is free", "class": "standard"}   # as dispatch
    led.put(row)
    assert class_of(pol, led, "WX-1", 2) == "standard"
    say(b, 3, "class: expedite")
    say(b, 3.1, "Done", BUILDER.id)
    run(pol, led, b, 4)
    row = led.get("board:WX-1")
    assert row.data["metadata"]["class"] == "expedite" and row.data["admission"]["class"] == "expedite"
    (t,) = [t for t in led.transitions("board:WX-1") if t.rule == engine.CLASS_SET]
    assert (t.actor, t.reason) == ("mandately", f"{ANN} set its class of work to expedite.")
    word = next(t for t in led.transitions("board:WX-1") if t.rule == "command.class")
    assert (word.verdict, word.reason) == ("proceed", f"{ANN} said `class expedite`.")
    assert class_of(pol, led, "WX-1", 4) == "expedite"
    assert dispatch._class_of(row, led) == "expedite"
    assert dispatch._class_of(row, led) in control.KEEPS     # what a `pause` still starts

    say(b, 5, "a note", BO, metadata={**MD, "class": "standard"})    # someone sets it on the board since: the board's
    run(pol, led, b, 6)
    assert led.get("board:WX-1").data["metadata"]["class"] == "standard"


def test_the_class_a_word_set_is_written_on_the_board_once_and_a_refused_write_is_tried_again(tmp_path):
    """The control plane's `board_class` (cp/intake.py:776-793, C4b, STK-2758): the board and the ledger hold one
    class, so whatever reads the board reads it (STK-2600's expedite release lived in the ledger alone). STK-3293 ends
    with its board metadata `class: expedite`, written once; a write the board refused is tried on the next pass."""
    pol, b, led = with_classes(tmp_path), Meta(), SQLiteLedger()
    b.file("WX-1", 0, "C")
    b.file("WX-2", 0, "C")
    say(b, 1, "release")
    say(b, 1.5, "release", ref="WX-2")
    run(pol, led, b, 2, first=True)
    say(b, 3, "class: expedite")
    say(b, 3.1, "Done", BUILDER.id)                         # read in the same pass, before the write
    b.refuse = 1
    say(b, 3.2, "class fixed-date", ref="WX-2")
    run(pol, led, b, 4)
    assert b.written == [("WX-2", {selection.CLASS_KEY: "fixed_date"})]     # WX-1's first write was refused
    assert led.get("board:WX-1").data["metadata"]["class"] == "expedite"   # the ledger has it meanwhile
    run(pol, led, b, 5)
    run(pol, led, b, 6)
    assert b.written == [("WX-2", {"class": "fixed_date"}), ("WX-1", {"class": "expedite"})]     # once each
    assert led.get("board:WX-1").data["class_word"]["written"] is True and led.marks("class:") == {}
    say(b, 7, "a note", BO, metadata={k: v for k, v in MD.items()})       # the board's class taken off since: it wins
    run(pol, led, b, 8)
    assert "class" not in led.get("board:WX-1").data["metadata"] and len(b.written) == 2


def test_with_the_boards_writes_off_or_in_the_watch_week_no_class_is_written(tmp_path):
    from datetime import timedelta
    from mandately.core import watch
    from test_delegation import T0
    pol, b, led = with_classes(tmp_path), Meta(), SQLiteLedger()
    b.file("WX-1", 0, "C")
    b.file("WX-9", 0, "E")
    say(b, 1, "release")
    say(b, 1.5, "watch", ref="WX-9")                        # the watch week, on the control issue
    say(b, 2, "class expedite")
    for minutes in (3, 4):
        watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=minutes),
                       control_issue="WX-9")
    assert b.written == [] and led.get("board:WX-1").data["metadata"]["class"] == "expedite"
    b.writes = False
    say(b, 5, "class standard")
    run(pol, led, b, 6)
    b.writes = True
    run(pol, led, b, 7)
    assert b.written == [] and led.marks("class:") == {}    # nothing waits from a pass that writes nothing


def test_expedite_on_released_held_work_sets_the_class_and_the_hold_stands(tmp_path):
    """cp/intake.py:1840-1847: `expedite` on a row that is not filed only sets its class. A team word with a command
    and a class, said for work released already, is the class word alone: no second release, no hold lifted, and no
    answer to a release."""
    pol = with_classes(tmp_path, "words:\n  expedite: {command: release, class: expedite}\n")
    b, led = Meta(), SQLiteLedger()
    b.file("WX-1", 0, "C")
    say(b, 1, "release")
    say(b, 2, "hold")
    say(b, 3, "expedite")
    run(pol, led, b, 4, first=True)
    rules_on = [t.rule for t in led.transitions("board:WX-1")]
    assert rules_on.count("command.release") == 1 and engine.CLASS_WORD in rules_on
    word = next(t for t in led.transitions("board:WX-1") if t.rule == engine.CLASS_WORD)
    assert word.reason == (f"{ANN} said `expedite`: the work it is for is released already, so it sets its class of "
                           "work to expedite, and nothing more.")
    assert engine.held(["board:WX-1"], led) == ANN and led.get("board:WX-1").data["metadata"]["class"] == "expedite"
    assert [t for r, t, _ in b.posted if r == "WX-1" and t.startswith("Released ")] == [
        next(t for r, t, _ in b.posted if r == "WX-1" and t.startswith("Released "))]     # the first release's alone
    assert b.written == [("WX-1", {"class": "expedite"})]


def test_a_teams_expedite_releases_unreleased_work_with_its_class_and_on_released_work_sets_the_class(tmp_path):
    """lifecycle.yml `words`: `expedite: {command: release, class: expedite}`, the control plane's `expedite`: on work
    not released yet a release with the class; on an ask issue, said for its work."""
    pol = with_classes(tmp_path, "words:\n  expedite: {command: release, class: expedite}\n")
    assert (pol.words, pol.word_class) == ({"expedite": "release"}, {"expedite": "expedite"})
    b, led = Board(), SQLiteLedger()
    b.file("WX-1", 0, "C")
    b.file("WX-2", 0, "C")
    say(b, 1, "expedite")
    say(b, 1.5, "release", ref="WX-2")
    b.file("WX-3", 2, "C", parent="WX-2", metadata={"ledger_kind": "ask"})     # an ask issue under WX-2
    say(b, 3, "**Expedite**", ref="WX-3", parent="WX-2", metadata={"ledger_kind": "ask"})
    run(pol, led, b, 4, first=True)
    assert engine.released("board:WX-1", None, pol, led)
    for key in ("WX-1", "WX-2"):
        assert led.get(f"board:{key}").data["metadata"]["class"] == "expedite", key
    assert "class" not in led.get("board:WX-3").data["metadata"]
    (t,) = [t for t in led.transitions("board:WX-2") if t.rule == engine.CLASS_SET]
    assert t.reason == f"{ANN} set its class of work to expedite, on WX-3."


@pytest.mark.parametrize("text, who, why", [
    ("class urgent", ANN, f"{ANN} said `class urgent`: the classes of work your rules name are `expedite`, "
                          "`fixed_date`, `standard` and `intangible`."),
    ("class expedite", CY, f"{CY} said `class` without holding `release`."),
])
def test_a_class_the_rules_do_not_name_or_a_person_without_the_right_sets_nothing(tmp_path, text, who, why):
    pol, b, led = with_classes(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0, "C")
    say(b, 1, text, who)
    run(pol, led, b, 2, first=True)
    (t,) = [t for t in led.transitions("board:WX-1") if t.rule == "command.class"]
    assert (t.verdict, t.reason) == ("refuse", why)
    assert "class" not in led.get("board:WX-1").data["metadata"]
    assert not [t for t in led.transitions("board:WX-1") if t.rule == engine.CLASS_SET]


def test_without_work_classes_no_word_sets_a_class(tmp_path):
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    assert pol.work_classes == ()
    b.file("WX-1", 0, "C")
    say(b, 1, "class expedite")
    run(pol, led, b, 2, first=True)
    (t,) = [t for t in led.transitions("board:WX-1") if t.rule == "command.class"]
    assert (t.verdict, t.reason) == ("refuse", f"{ANN} said `class expedite`: your rules name no class of work "
                                               "(classes.yml `work_classes`).")


def test_the_class_rules_are_checked_when_they_load(tmp_path):
    rules(tmp_path)
    d = tmp_path / ".mandately"
    base = (d / "classes.yml").read_text()
    (d / "classes.yml").write_text(base + "work_classes: [Expedite]\n")
    with pytest.raises(policy.PolicyError, match="`work_classes` lists the classes of work a word may set"):
        policy.load(d)
    (d / "classes.yml").write_text(base + CLASSES)
    life = (d / "lifecycle.yml").read_text()
    (d / "lifecycle.yml").write_text(life + "words:\n  rush: {command: release, class: urgent}\n")
    with pytest.raises(policy.PolicyError, match="words.rush: `urgent` is not one of classes.yml `work_classes`"):
        policy.load(d)
    (d / "lifecycle.yml").write_text(life + "words:\n  rush: {command: release, by: ann}\n")
    with pytest.raises(policy.PolicyError, match="a word's mapping takes `command` and `class`"):
        policy.load(d)
    (d / "lifecycle.yml").write_text(life + "words:\n  rush: {class: expedite}\n")     # a word that only sets a class
    pol = policy.load(d)
    assert (pol.words, pol.word_class, pol.right("rush")) == ({"rush": "class"}, {"rush": "expedite"}, "release")


def test_class_with_no_name_is_a_near_miss_whose_reply_shows_the_form():
    from mandately.core import commands, intake
    assert commands.parse("class") is None and commands.near_miss("class") == ("class", "")
    assert commands.parse("class standard please") is None
    assert intake.near_miss_text("WX-1", "class", "") == (
        "This comment decided nothing: `class` needs the class after it. To give the word, put the class after it, "
        "with any note after a colon: `class expedite: your note`.")
    assert intake.near_miss_text("WX-1", "class", "please") == (
        "This comment decided nothing: after `class` and its class it found `please`. To give the word, put the "
        "class after it, with any note after a colon: `class expedite: your note`.")
