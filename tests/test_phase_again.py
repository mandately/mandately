"""STK-3605 part B: a description that changes after its plan sends an epic back to shape. A phase's `again` rows in
playbooks.yml (read by core.selection `decide`) are read on every pass once it ended: a body edit with its first line
kept, a matrix no longer full, or an inventory or definition of done that changed sends the work back. It is held as
the appetite holds, the planning role's agent is woken once, its shape's exit check and exit word apply again, and the
re-shaped plan comes to a person as one release ask.

Every name and time is made up for the test."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.core import asks, brief, checks, engine, phases, plans, policy, reactions, roles
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from conftest import FakeBoard
from test_outcomes import PERSON, rules
from test_phase_exits import BLOCK, PLAN_AGENT, apply, epic, full, item, matrix, project, ran_before
from test_phase_exits import rules_dir  # noqa: F401 (a fixture)
from test_phases import T0, at

STOP = "  stop_tree: {when: [hold_stands], then: stop tree, why: a hold stops it, moves: [todo, in_progress]}\n"


class Board(FakeBoard):
    """The board the pass wakes and posts on: who it woke, with what."""
    capabilities = frozenset({"runs"})

    def __init__(self):
        self.woken: list[tuple[str, str, str]] = []

    def people(self):
        return [Actor("multica-agent:a-planner", "Planner", "agent")]

    def wake(self, ref: str, agent: str, text: str) -> None:
        self.woken.append((ref, agent, text))


@pytest.fixture
def pol(tmp_path):
    return policy.load(rules(tmp_path))


def poster(sent: list):
    def post(ref, text, who, ask=None):
        sent.append((ref, text))
        return asks.Posted(f"c-{len(sent)}"), None
    return post


def plan(pol, led, key: str = "APP-1", h: float = 2) -> None:
    """The Planner's plan of the epic: its two items, as the `plan` tool posts it."""
    text = plans.text(key, [plans.Item("APP-2", "Overview", "Builder", 1, (), "1"),
                            plans.Item("APP-3", "Inbox", "Builder", 2, (), "1")])
    e = Event("board", "issue.comment", at(h), key, PLAN_AGENT, {"text": text}, id=f"{key}:plan:{h}")
    plans.track(e, engine.apply(e, pol, led), pol, led, roles.pack())


def shaped(pol, led) -> None:
    """APP-1, an epic of outcome 1, shaped with a full matrix, released at 1, planned at 2."""
    ran_before(led)
    project(led)
    epic(pol, led, first_line="Ready to release")
    item(pol, led, "APP-2")
    item(pol, led, "APP-3")
    matrix(pol, led, full("APP-2", "APP-3"))
    assert apply(pol, led, "issue.comment", 1, "APP-1", text="release").verdict == "proceed"
    plan(pol, led)


def edited(pol, led, h: float, first_line: str = "Ready to release") -> None:
    apply(pol, led, "issue.edited", h, "APP-1", action="description_updated", first_line=first_line,
          project="App", metadata={"ledger_kind": "request", "playbook": "epic", "serves": "1"})


def test_a_body_edit_after_the_plan_sends_the_epic_back_to_shape_held_and_its_planner_woken(pol):
    led, board, sent = SQLiteLedger(), Board(), []
    shaped(pol, led)
    assert phases.where(led.get("board:APP-1"), pol, led).now == "plan"
    assert phases.again(board, poster(sent), pol, led, at(3)).sent == []
    edited(pol, led, 4, first_line="Waits on: the Spend page")      # its first line alone: a routing line, no body
    assert phases.again(board, poster(sent), pol, led, at(4.5)).sent == []
    edited(pol, led, 5, first_line="Waits on: the Spend page")      # the body, its first line kept
    got = phases.again(board, poster(sent), pol, led, at(6), roles.pack())
    assert got.sent == ["APP-1: shape"] and got.woken == ["APP-1"]
    row = led.get("board:APP-1")
    back = [t for t in led.transitions("board:APP-1") if t.rule == "phases.again.epic.shape"]
    assert [t.reason for t in back] == ["Sent back to shape: Its description changed after its plan."]
    assert phases.standing_again(row, led, pol) is not None and engine.held(["board:APP-1"], led, pol)
    assert phases.where(row, pol, led).now == "shape"
    assert phases.where(row, pol, led, at(5.5)).now == "plan"                  # as it was before
    assert board.woken[0][:2] == ("APP-1", "multica-agent:a-planner")
    assert board.woken[0][2].startswith("APP-1 was sent back to shape: Its description changed after its plan. Shape")
    assert sent == []                                               # nobody has shaped it again yet
    matrix(pol, led, full("APP-2", "APP-3"), h=6.5)                 # its planner maps it again: one release ask
    assert phases.again(board, poster(sent), pol, led, at(6.8), roles.pack()).posted == 1
    assert sent[0][0] == "APP-1" and "was sent back to shape and is shaped again" in sent[0][1]
    again = phases.again(board, poster(sent), pol, led, at(7), roles.pack())
    assert (again.sent, again.woken, again.posted, len(sent)) == ([], [], 0, 1)
    # a person's `release` lifts the hold and ends its shape on its word again
    assert apply(pol, led, "issue.comment", 8, "APP-1", text="release").verdict == "proceed"
    row = led.get("board:APP-1")
    assert phases.standing_again(row, led, pol) is None and not engine.held(["board:APP-1"], led, pol)
    assert phases.where(row, pol, led).now == "plan"
    assert phases.again(board, poster(sent), pol, led, at(9)).sent == []       # the edit came before its new end


def test_the_send_back_s_hold_says_so_in_its_data_never_in_its_event_id(pol, tmp_path):
    """STK-3335: the hold a send-back puts on the work carries who said it (engine HELD_BY) in its data, and
    `standing_again` reads it there: the same once the hold's id says nothing, and on a ledger from before schema 4,
    filled from the id."""
    from conftest import aged
    led, board, sent = SQLiteLedger(), Board(), []
    shaped(pol, led)
    edited(pol, led, 4, first_line="Waits on: the Spend page")
    phases.again(board, poster(sent), pol, led, at(4.5))
    edited(pol, led, 5, first_line="Waits on: the Spend page")
    assert phases.again(board, poster(sent), pol, led, at(6), roles.pack()).sent == ["APP-1: shape"]
    (h,) = [t for t in led.transitions("board:APP-1") if t.rule == "command.hold"]
    assert h.data == {engine.HELD_BY: phases.AGAIN_HOLDER}

    def standing(ledger):
        s = phases.standing_again(ledger.get("board:APP-1"), ledger, pol)
        return s and (s.at, s.reason)
    assert standing(led) == (h.at, h.reason)
    assert standing(aged(led, tmp_path / "old.db")) == (h.at, h.reason)
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule = 'command.hold'")
    assert standing(led) == (h.at, h.reason)


def test_back_in_shape_its_exit_check_applies_and_the_ask_waits_for_it(pol):
    led, board, sent = SQLiteLedger(), Board(), []
    shaped(pol, led)
    project(led, BLOCK.replace("- docs page Start", "- screen Agents, serves 1, from ui.md#agents\n- docs page Start"),
            h=3)                                                    # a new row of its outcome: a blank row
    got = phases.again(board, poster(sent), pol, led, at(4), roles.pack())
    assert got.sent == ["APP-1: shape"] and sent == []              # shaped again first: no ask yet
    assert [t.reason for t in led.transitions("board:APP-1") if t.rule == "phases.again.epic.shape"] == [
        "Sent back to shape: A cell of its matrix is blank or lost its item (4 blank cells: `screen Agents`: tests; "
        "`screen Agents`: docs; `screen Agents`: check; `screen Agents`: states)."]
    t = apply(pol, led, "issue.comment", 5, "APP-1", text="release")
    assert t.verdict == "refuse" and "4 blank cells" in t.reason
    item(pol, led, "APP-4", h=5.5)
    matrix(pol, led, {**full("APP-2", "APP-3"), "screen Agents": {"tests": "APP-4", "docs": "APP-4", "check": "APP-4",
                                                                   "states": "APP-4"}}, h=6)
    assert phases.again(board, poster(sent), pol, led, at(7), roles.pack()).posted == 1
    assert apply(pol, led, "issue.comment", 8, "APP-1", text="release").verdict == "proceed"


def test_an_edited_done_when_after_its_shape_sends_it_back(pol):
    led, board = SQLiteLedger(), Board()
    shaped(pol, led)
    assert phases.again(board, poster([]), pol, led, at(3), roles.pack()).sent == []     # keeps its shape's digest
    project(led, BLOCK.replace("normal, empty and error", "normal, empty, error and first run"), h=4)
    got = phases.again(board, poster([]), pol, led, at(5), roles.pack())
    assert got.sent == ["APP-1: shape"]
    assert "inventory or definition of done changed" in [t.reason for t in led.transitions("board:APP-1")
                                                         if t.rule == "phases.again.epic.shape"][0]


def test_work_shaped_before_the_rows_first_ran_stays_and_writes_off_send_nothing(pol):
    led, board = SQLiteLedger(), Board()
    project(led)
    epic(pol, led, first_line="Ready to release")
    reactions.table_first(phases.FIRST[0], led, at(0.5), of=phases.FIRST[1])
    apply(pol, led, "issue.comment", 1, "APP-1", text="release")
    plan(pol, led)
    edited(pol, led, 3)
    edited(pol, led, 4)
    assert phases.again(board, poster([]), pol, led, at(5), roles.pack()).sent == []
    led2 = SQLiteLedger()
    shaped(pol, led2)
    edited(pol, led2, 3)
    edited(pol, led2, 4)
    assert phases.again(board, poster([]), pol, led2, at(5), roles.pack(), holding=False).sent == []


def test_a_send_back_counts_as_sent_back_on_flows(pol):
    led, board = SQLiteLedger(), Board()
    shaped(pol, led)
    edited(pol, led, 3)
    edited(pol, led, 4)
    phases.again(board, poster([]), pol, led, at(5), roles.pack())
    perf = phases.evidence(pol, led, T0, at(6))
    assert perf[("epic", "shape")].again == 1


def test_the_first_line_is_kept_and_only_a_body_edit_marks_the_body():
    from mandately.core import intake
    from mandately.core.ledger import Row
    led = SQLiteLedger()
    row = Row(id="board:APP-1", kind="request", state="todo", opened=T0, updated=T0, data={})
    led.put(row)

    def ev(kind, h, line, **data):
        return Event("board", kind, at(h), "APP-1", PERSON, {"first_line": line, **data}, id=f"e{h}")
    intake._described(ev("issue.created", 0, "Ready"), led.get("board:APP-1"), led)
    intake._described(ev("issue.edited", 1, "Waits on: x", action="description_updated"), led.get("board:APP-1"), led)
    assert intake.BODY not in led.get("board:APP-1").data
    intake._described(ev("issue.edited", 2, "Waits on: x", action="metadata_updated"), led.get("board:APP-1"), led)
    assert intake.BODY not in led.get("board:APP-1").data
    intake._described(ev("issue.edited", 3, "Waits on: x", action="description_updated"), led.get("board:APP-1"), led)
    assert led.get("board:APP-1").data[intake.BODY] == (T0 + timedelta(hours=3)).isoformat()


def test_a_block_not_read_sends_nothing_back(pol):
    from mandately.core import checks
    led, board = SQLiteLedger(), Board()
    shaped(pol, led)
    assert phases.again(board, poster([]), pol, led, at(3), roles.pack()).sent == []     # its shape's digest kept
    led.set_mark(f"{checks.MATRIX_MARK}App", None)                  # the block not read since: nothing to compare
    assert phases.again(board, poster([]), pol, led, at(4), roles.pack()).sent == []


# --- the design project: shaped whole, picked up in order by `after` links (the owner, 2026-11-15) ---------------------
ORDERED = """## Outcomes
stage: new development
outcome:
- The app
- The docs
- The site
inventory:
- screen Overview, serves 1, from ui.md#overview
- docs page Start, serves 2, from docs.md#start
- site page Home, serves 3, from site.md#home
dropped:
- tests: n/a, the check is the test
- docs: n/a, it is the docs
- watch: n/a, nothing runs after it
"""


def test_child_epics_released_once_end_their_shapes_on_the_cover_and_go_out_in_order_by_their_after(rules_dir):
    """A request released once covers its child epics (classes.yml `released_with_parent`); each child carries an
    `after` on the one before it. Each child's shape ends on that cover once its own rows say `end`, with no `release`
    of its own; its items go out once the epic before it closes, with nobody in between; a child whose matrix is not
    full at the cover ends its shape on the first later pass its rows say `end`; a send-back holds that child alone."""
    import test_plan_dispatch as tp
    pol, reg = policy.load(rules_dir), roles.load(rules_dir)

    class Board(tp.Board):
        def _read(self, parts, q):
            if "/".join(parts) == "api/projects":
                return [{"id": "p-1", "title": "Internal product", "description": ORDERED}]
            return super()._read(parts, q)

    b, led = Board(), SQLiteLedger()
    tp.pass_(pol, reg, b, led, first=True)                         # the rows run from here: what follows is checked
    epics, before = [], None
    for n in (1, 2, 3):
        key = b.file(f"Epic {n}", f"Ready to release\n\nOutcome {n}.\n", {"impact": "C", "playbook": "epic",
                                                                          "serves": str(n),
                                                                          **({"after": before} if before else {})},
                     ("member", "u-ann"), parent="id-WX-7", status="todo")
        epics.append(key)
        before = key
    e1, e2, e3 = epics
    builds = {}
    for n, key in enumerate(epics, 1):                              # each shaped: its build filed before the release
        b.run(key, f"t-{key}", "a-planner")
        r = tp.planner_call(pol, reg, b, {"issue": key, "items": [
            {"title": f"Build {n}", "brief": "Build it.", "role": "Builder", "serves": str(n)}]}, task=f"t-{key}")
        assert not r["isError"], tp.text(r)
        built = next(k for k, i in b.issues.items() if i.get("parent_issue_id") == f"id-{key}")
        builds[key] = built
        row = next(e["row"] for e in [{"row": "screen Overview"}, {"row": "docs page Start"}, {"row": "site page Home"}]
                   [n - 1:n])
        if key != e3:                                               # the third maps its matrix only later
            r = tp.planner_call(pol, reg, b, {"issue": key, "matrix": {"rows": [{"row": row, "cells": {
                "check": built}}]}}, task=f"t-{key}")
            assert not r["isError"], tp.text(r)
        b.run(key, f"t-{key}", "a-planner", done=True)
    tp.pass_(pol, reg, b, led)
    assert tp.assigned(b) == []                                     # nothing goes out before the release
    b.say("WX-7", "release")                                        # one release covers the three
    tp.pass_(pol, reg, b, led)
    shape = {k: phases.where(led.get(f"board:{k}"), pol, led).steps[0] for k in epics}
    assert (shape[e1].state, shape[e1].by, shape[e2].state) == (phases.DONE, "release", phases.DONE)
    assert shape[e3].state == phases.NOW                            # its matrix is not full at the cover
    assert not any(e.get("content", "").strip() == "release" for k in epics for e in b.timelines[k])  # none its own
    assert [k for k in epics if any(t.rule == "phases.ended.epic.shape" for t in led.transitions(f"board:{k}"))] == \
        [e1, e2]                                                    # the cover ends them once their rows read `end`
    def given() -> list[str]:
        return [k for k, _, _ in tp.assigned(b) if k in builds.values()]
    assert given() == [builds[e1]]                                  # E1's build goes out; E2 waits on E1
    b.move(builds[e1], "done")
    b.move(e1, "done")
    tp.pass_(pol, reg, b, led)
    assert given() == [builds[e1], builds[e2]]                      # E1 closed: E2's build, nobody in between
    b.run(e3, "t-e3b", "a-planner")
    r = tp.planner_call(pol, reg, b, {"issue": e3, "matrix": {"rows": [{"row": "site page Home", "cells": {
        "check": builds[e3]}}]}}, task="t-e3b")
    assert not r["isError"], tp.text(r)
    b.run(e3, "t-e3b", "a-planner", done=True)
    tp.pass_(pol, reg, b, led)
    w3 = phases.where(led.get(f"board:{e3}"), pol, led)
    assert (w3.steps[0].state, w3.steps[0].by) == (phases.DONE, "release")    # on a later pass, no new release
    assert given() == [builds[e1], builds[e2]]                      # it still waits on E2
    # a body edit after its plan sends E2 alone back to its shape
    b.issues[e2]["description"] += "\nThe spend page too.\n"
    b._log(e2, ("member", "u-ann"), "description_updated")
    tp.pass_(pol, reg, b, led)
    sent = [k for k in epics if any(t.rule == "phases.again.epic.shape" for t in led.transitions(f"board:{k}"))]
    assert sent == [e2]
    assert phases.standing_again(led.get(f"board:{e2}"), led, pol) is not None
    assert phases.standing_again(led.get(f"board:{e3}"), led, pol) is None
    b.move(builds[e2], "done")
    b.move(e2, "done")
    tp.pass_(pol, reg, b, led)
    assert given() == [builds[e1], builds[e2], builds[e3]]          # E2 closed: E3's build goes out


def test_a_child_whose_shape_waits_at_the_cover_gives_out_nothing_until_its_rows_say_end(rules_dir):
    import test_plan_dispatch as tp
    pol, reg = policy.load(rules_dir), roles.load(rules_dir)

    class Board(tp.Board):
        def _read(self, parts, q):
            if "/".join(parts) == "api/projects":
                return [{"id": "p-1", "title": "Internal product", "description": ORDERED}]
            return super()._read(parts, q)

    b, led = Board(), SQLiteLedger()
    tp.pass_(pol, reg, b, led, first=True)
    key = b.file("Epic 1", "Ready to release\n\nThe app.\n", {"impact": "C", "playbook": "epic", "serves": "1"},
                 ("member", "u-ann"), parent="id-WX-7", status="todo")
    b.run(key, "t-1", "a-planner")
    r = tp.planner_call(pol, reg, b, {"issue": key, "items": [
        {"title": "Build 1", "brief": "Build it.", "role": "Builder", "serves": "1"}]}, task="t-1")
    assert not r["isError"], tp.text(r)
    built = next(k for k, i in b.issues.items() if i.get("parent_issue_id") == f"id-{key}")
    b.run(key, "t-1", "a-planner", done=True)
    b.say("WX-7", "release")
    got = tp.pass_(pol, reg, b, led)
    assert [k for k, _, _ in tp.assigned(b) if k == built] == []    # its shape waits: no matrix at the cover
    assert any(line.startswith(f"{key}: its shape does not end yet: Its breakdown is a full matrix")
               for line in got.unassigned), got.unassigned
    assert any(t.rule == "phases.waits.epic.shape" for t in led.transitions(f"board:{key}"))
    b.run(key, "t-2", "a-planner")
    r = tp.planner_call(pol, reg, b, {"issue": key, "matrix": {"rows": [{"row": "screen Overview", "cells": {
        "check": built}}]}}, task="t-2")
    assert not r["isError"], tp.text(r)
    b.run(key, "t-2", "a-planner", done=True)
    tp.pass_(pol, reg, b, led)
    assert phases.where(led.get(f"board:{key}"), pol, led).steps[0].by == "release"    # the cover, no new release
    assert [k for k, _, _ in tp.assigned(b) if k == built] == [built]


def test_a_release_on_the_ask_issue_is_judged_on_the_work_it_asks_about(pol):
    """STK-3667 on 2026-11-19: the owner said `Release` on STK-3924, its release ask's own issue, at 15:12Z, and the
    word was refused as "STK-3924's shape phase does not end": its exit check read the ask issue's row, not the work's,
    so the word never reached STK-3667 (core.engine `_for` carries only a word that proceeds)."""
    led, board, sent = SQLiteLedger(), Board(), []
    shaped(pol, led)
    edited(pol, led, 5)
    phases.again(board, poster(sent), pol, led, at(6), roles.pack())          # back to shape, held
    matrix(pol, led, full("APP-2", "APP-3"), h=6.5)                             # shaped again: its release ask
    assert phases.again(board, poster(sent), pol, led, at(6.8), roles.pack()).posted == 1
    apply(pol, led, "issue.created", 6.9, "APP-9", title="Release APP-1 again", status="todo", impact="C",
          project="App", parent="APP-1", metadata={"ledger_kind": "ask"})     # the ask's own issue
    t = apply(pol, led, "issue.comment", 8, "APP-9", text="Release", parent="APP-1")
    assert t.verdict == "proceed", t.reason
    row = led.get("board:APP-1")
    assert not engine.held(["board:APP-1"], led, pol) and phases.where(row, pol, led).now == "plan"
    apply(pol, led, "issue.created", 8.5, "APP-10", title="An ask with no work", status="todo", impact="C",
          project="App", metadata={"ledger_kind": "ask"})          # an ask issue whose work is not known
    e = Event("board", "issue.comment", at(9), "APP-10", PERSON, {"text": "release"}, id="APP-10:release")
    assert engine._on_ask(e, pol, led) is None                      # judged on its own row, as before: never unchecked
    assert engine.exit_waits("board:APP-10", "release", pol, led) is None and \
        engine.filing_gaps("board:APP-10", pol, led, at(9)) == []


# --- a child filed after the plan without its cell (STK-4159) ---------------------------------------------------------
def test_stk_4159_a_child_filed_without_its_cell_is_asked_about_on_itself_and_the_epic_stays(pol):
    """STK-3667 (twice on 2026-11-22) and STK-3668 (2026-11-23): a child filed under a planned epic without its cell
    made its matrix not full, and the `again` row on `matrix_full` sent the whole epic back to shape. The row reads
    `matrix_cells_full` now: the epic stays as planned, and the child is asked about on itself, until a cell names it,
    the matrix or its own filing's."""
    led, board, sent = SQLiteLedger(), Board(), []
    shaped(pol, led)
    item(pol, led, "APP-4", h=3)
    row = led.get("board:APP-1")
    assert phases.matrix_gaps(row, pol, led) == ["APP-4 is under it, and no cell names it"]
    assert phases.matrix_gaps(row, pol, led, under=False) == []
    got = phases.again(board, poster(sent), pol, led, at(4), roles.pack())
    assert (got.sent, got.woken, sent) == ([], [], [])
    assert not engine.held(["board:APP-1"], led, pol) and phases.where(row, pol, led).now == "plan"
    found = checks.evaluate(pol, led, at(4))
    assert [(f.check, f.request, f.issue) for f in found] == [(checks.SERVES, "APP-1", "APP-4")]
    assert found[0].found == "APP-4 is under APP-1, and no cell of its matrix for outcome 1 names it, nor does its filing."
    assert found[0].what == "APP-4 is in no cell of the matrix of APP-1. Is it work you want?"
    assert [o[0] for o in found[0].options] == ["release", "hold"]
    assert found[0].if_no_answer == "APP-4 goes on as it is, and APP-1 stays as planned."
    # a child whose filing names its cell is in it; one naming a cell the matrix lacks is not
    item(pol, led, "APP-5", h=5, cell=plans.cell_text("tests", "screen Inbox"))
    item(pol, led, "APP-6", h=5.1, cell="tests: screen Agents")
    assert phases.matrix_gaps(led.get("board:APP-1"), pol, led) == ["APP-4 is under it, and no cell names it",
                                                                    "APP-6 is under it, and no cell names it"]
    assert [f.issue for f in checks.evaluate(pol, led, at(6))] == ["APP-4", "APP-6"]
    assert apply(pol, led, "issue.comment", 6.5, "APP-6", text="release").verdict == "proceed"
    assert [f.issue for f in checks.evaluate(pol, led, at(6.6))] == ["APP-4"]      # a person's word: work they want
    # the planner maps APP-4 and APP-6: the asks no longer hold, and the epic still stays
    cells = full("APP-2", "APP-3")
    cells["screen Overview"]["docs"], cells["screen Inbox"]["docs"] = "APP-4", "APP-6"
    matrix(pol, led, cells, h=7)
    assert phases.matrix_gaps(led.get("board:APP-1"), pol, led) == []
    assert checks.evaluate(pol, led, at(8)) == []
    assert phases.again(board, poster(sent), pol, led, at(8), roles.pack()).sent == []


def test_stk_4159_a_cell_whose_item_closed_other_than_done_sends_the_epic_back(pol):
    led, board, sent = SQLiteLedger(), Board(), []
    shaped(pol, led)
    apply(pol, led, "issue.status", 3, "APP-3", **{"from": "todo", "to": "cancelled"})
    got = phases.again(board, poster(sent), pol, led, at(4), roles.pack())
    assert got.sent == ["APP-1: shape"]
    (back,) = [t.reason for t in led.transitions("board:APP-1") if t.rule == "phases.again.epic.shape"]
    assert back.startswith("Sent back to shape: A cell of its matrix is blank or lost its item (")
    assert "`screen Inbox`: tests names APP-3, which closed cancelled" in back
    assert checks.evaluate(pol, led, at(4)) == []          # a closed child is asked about nowhere


def test_stk_4159_a_moved_inventory_sends_the_epic_back(pol):
    led, board, sent = SQLiteLedger(), Board(), []
    shaped(pol, led)
    project(led, BLOCK.replace("- screen Inbox, serves 1", "- screen Inbox and its replies, serves 1"), h=3)
    got = phases.again(board, poster(sent), pol, led, at(4), roles.pack())
    assert got.sent == ["APP-1: shape"]
    (back,) = [t.reason for t in led.transitions("board:APP-1") if t.rule == "phases.again.epic.shape"]
    assert "its matrix maps `screen Inbox`, which is no inventory line of outcome 1 now" in back


def test_where_a_hold_stops_its_tree_its_planner_is_woken_after_the_stop_and_its_brief_says_the_hold_is_for_shaping(
        tmp_path):
    """The send-back held the work and woke its planner on one pass, and the hold's stop (lifecycle.yml `stop: tree`),
    which runs after it, cancelled the planner's run seconds later; under the hold, `brief` told the planner to wait
    for a later word. So nobody shaped it, no release ask came, and a person's `release` was refused by its shape's exit
    check (all 7 send-backs from 17 November to 6 December 2026, STK-3672). With a stop row its planner is woken once
    the stop is kept whole on the row, and its brief says the hold is for shaping."""
    d = rules(tmp_path)
    life = d / "lifecycle.yml"
    life.write_text(life.read_text().replace("reactions:\n", "reactions:\n" + STOP, 1))
    pol = policy.load(d)
    led, board, sent = SQLiteLedger(), Board(), []
    shaped(pol, led)
    edited(pol, led, 4, first_line="Waits on: the Spend page")
    phases.again(board, poster(sent), pol, led, at(4.5))
    edited(pol, led, 5, first_line="Waits on: the Spend page")
    got = phases.again(board, poster(sent), pol, led, at(6), roles.pack())
    assert (got.sent, got.woken, board.woken) == (["APP-1: shape"], [], [])     # its hold's stop has not run yet
    row = led.get("board:APP-1")
    h = phases.standing_again(row, led, pol)
    for tree, woken in (({"hold": h.event, "at": h.at.isoformat(), "pending": True}, []),       # part way
                        ({"hold": h.event, "at": h.at.isoformat(), "restored": True}, []),      # undone by a lift
                        ({"hold": h.event, "at": h.at.isoformat(), "cancelled": []}, ["APP-1"])):   # as `_stop` keeps it
        row = led.get("board:APP-1")
        row.data[reactions.TREE] = tree
        led.put(row)
        assert phases.again(board, poster(sent), pol, led, at(6.2), roles.pack()).woken == woken
    assert [w[:2] for w in board.woken] == [("APP-1", "multica-agent:a-planner")]
    assert phases.again(board, poster(sent), pol, led, at(6.4), roles.pack()).woken == []     # once
    assert brief.stops(led.get("board:APP-1"), pol, led)[-1] == (
        "command.hold", "APP-1 is held while it is shaped again: it was sent back to shape (Its description changed "
        "after its plan). Only the role that plans changes it now, with the `plan` tool: its plan, and its matrix where "
        "its project lists an inventory. Nothing is built or dispatched.")
    assert apply(pol, led, "issue.comment", 7, "APP-1", text="hold").verdict == "proceed"     # a person's, after it
    assert brief.stops(led.get("board:APP-1"), pol, led)[-1][1].startswith("It is on hold: ")
