"""A step that other work or the running system waits on asks its person at once (STK-3326, the owner, 2026-11-14): a
row of core.reactions, `{on: step.blocks, ask: person}`, read from the step's board metadata `blocks` that its filer set.

The real case, STK-3494: an agent's `step` tool filed it at 23:29Z on 2026-11-13 "For STK-3348", todo, with no assignee
and no ask, and its text said the watch's passes fail until it is done. STK-3348's change merged, the watch went down
at 01:20Z for a missing token, and the step that fixed it sat where the owner never saw it. Through `watch.run_once` on
test_intake.py's board in memory, with the default pack and the row written here: WX-1 is STK-3348, WX-31 the step."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from conftest import format_4

from mandately.core import policy, steps, watch
from mandately.core.events import Event
from mandately.core.ledger import SQLiteLedger
from mandately.core.policy import Writes
from test_intake import AGENT, ANN, BO, T0, Board, filed, mins
from test_intake import rules as intake_rules
from test_mcp import call, posts, server, text
from test_mcp import pol as mcp_pol  # noqa: F401 - a fixture, used by name

ROW = "  step: {on: step.blocks, ask: person}\n"
DO = "Add MANDATELY_GITHUB_TOKEN to the stack's .env, then restart the watch."


def pol_with(tmp_path: Path, row: str = ROW) -> policy.PolicySet:
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    life = d / "lifecycle.yml"
    life.write_text(format_4(life.read_text().replace("\nreactions:\n", "\nreactions:\n" + row, 1)))
    return policy.load(d)


def step(n: float = 1, blocks: str | None = "live", person: str | None = BO, ref: str = "WX-31") -> Event:
    """The step as the board's connection reads its filing (adapters.multica `_step_fields`)."""
    data = {"step_id": ref, "request": "WX-1", "person": person, "title": DO[:120], "what": DO, "command": None,
            "expected": None, "reply": "done", "filed_by": AGENT.id, **({"blocks": blocks} if blocks else {})}
    return Event("board", "step.opened", mins(n), ref, AGENT, data, id=f"{ref}:opened")


def closed(n: float, ref: str = "WX-31") -> Event:
    return Event("board", "step.closed", mins(n), ref, AGENT, {"step_id": ref, "request": "WX-1", "result": "ok"},
                 id=f"{ref}:closed")


def a_pass(pol, led, board, n: float, first: bool = False, writes: Writes | None = None) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          writes=writes)


def asked(board: Board, ref: str = "WX-31") -> list[tuple[str, list[str]]]:
    return [(t, who) for r, t, who in board.posted if r == ref and t.startswith("ASK (")]


def test_stk_3494_a_step_the_running_system_needs_asks_its_person_at_once_and_once(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Board([filed("WX-1", 0, "a1"), step()])
    a_pass(pol, led, board, 2, first=True)
    ((said, who),) = asked(board)
    assert who == [BO] and said.startswith(f"ASK (done): {DO}\n")
    assert "the running system needs it" in said and "\n- `done`: " in said and "\n- `failed`: " in said
    assert said.split("\n")[1] == "Only a person can do it, and the running system needs it. (lifecycle.yml " \
                                   "reactions.step)"      # a reply on the step or its ask issue closes it: no "where"
    assert said.endswith("Reply: `done` or `failed`.")
    assert [t.event for t in led.transitions("board:WX-31") if t.rule == "steps.asked"] == ["board:WX-31#step_ask"]
    a_pass(pol, led, board, 3)
    restarted = Board(list(board.held))
    a_pass(pol, led, restarted, 4)
    assert len(asked(board)) == 1 and asked(restarted) == []


@pytest.mark.parametrize("row, blocks", [("", "live"), (ROW, None)], ids=["no row", "no blocks"])
def test_without_the_row_or_without_blocks_nothing_is_asked(tmp_path, row, blocks):
    pol, led = pol_with(tmp_path, row), SQLiteLedger()
    board = Board([filed("WX-1", 0, "a1"), step(blocks=blocks)])
    a_pass(pol, led, board, 2, first=True)
    assert asked(board) == [] and not any(t.rule == "steps.asked" for t in led.transitions("board:WX-31"))


def test_the_ask_names_the_issues_that_wait_on_the_step(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Board([filed("WX-1", 0, "a1"), step(blocks="WX-7")])
    a_pass(pol, led, board, 2, first=True)
    ((said, _),) = asked(board)
    assert "WX-7 waits on it" in said and "running system" not in said


def test_a_step_with_no_person_asks_the_owner(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Board([filed("WX-1", 0, "a1"), step(person=None)])
    a_pass(pol, led, board, 2, first=True)
    assert [who for _, who in asked(board)] == [[ANN]]


def test_a_step_put_off_with_not_now_is_asked_once_its_time_has_come(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Board([filed("WX-1", 0, "a1"), step()])
    a_pass(pol, led, board, 2, first=True, writes=Writes())          # the step is on the ledger, nothing asked
    steps.not_now(pol, led, "WX-31", BO, "Bo", 1, mins(3))
    a_pass(pol, led, board, 4)
    assert asked(board) == []
    a_pass(pol, led, board, 64)
    assert len(asked(board)) == 1


def test_the_step_closing_closes_its_open_ask_as_moved(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Board([filed("WX-1", 0, "a1"), step()])
    a_pass(pol, led, board, 2, first=True)
    board.held.append(closed(3))
    a_pass(pol, led, board, 4)
    assert [a.state for a in led.rows(kind="ask")] == ["moved"] and len(asked(board)) == 1


def test_with_the_asks_write_off_nothing_is_asked_or_recorded(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Board([filed("WX-1", 0, "a1"), step()])
    a_pass(pol, led, board, 2, first=True, writes=Writes(intake=True, dispatch=True, timeouts=True, shipping=True))
    assert asked(board) == [] and not any(t.rule == "steps.asked" for t in led.transitions("board:WX-31"))
    assert list(led.rows(kind="ask")) == []


# --- the `step` tool sets the mark ------------------------------------------------------------------------------------
def test_the_step_tool_marks_what_waits_on_the_step_and_refuses_anything_else(mcp_pol):  # noqa: F811
    s, fake = server(mcp_pol)
    r = call(s, "step", {"issue": "WX-7", "do": DO, "blocks": "live"})
    assert not r["isError"], text(r)
    marked = [(p, b) for m, p, _, b in fake.sent if m == "PUT" and p.endswith("/metadata/blocks")]
    assert marked == [("/api/issues/WX-31/metadata/blocks", {"value": "live", "type": "string"})]
    r = call(s, "step", {"issue": "WX-7", "do": DO, "blocks": "wx-8, WX-9"})
    assert not r["isError"] and fake.sent[-1][3] == {"value": "WX-8, WX-9", "type": "string"}
    before = len(posts(fake, "/api/issues"))
    r = call(s, "step", {"issue": "WX-7", "do": DO, "blocks": "when the deploy is done"})
    assert r["isError"] and text(r) == ("Refused, nothing filed: `blocks` takes the keys of the issues that wait on the "
                                        "step, such as WX-12, or `live` when the running system needs it.")
    assert len(posts(fake, "/api/issues")) == before


def test_the_boards_blocks_metadata_reaches_the_steps_filing():
    """adapters.multica reads `blocks` from the step's metadata into its `step.opened`, as it reads `step_person`."""
    from test_steps import SINCE, UNTIL, board, unassigned_routes
    from test_steps import step_routes
    routes = unassigned_routes(step_routes()["/api/issues/WX-7/timeline"])
    listed = routes["/api/issues"]({"offset": "0"})["issues"][0]
    listed["metadata"]["blocks"] = "live"
    routes["/api/issues"] = lambda q: {"issues": [listed] if q.get("offset") == "0" else [], "total": 1}
    opened = next(e for e in board(routes)[0].events(SINCE, UNTIL) if e.kind == "step.opened")
    assert (opened.data["blocks"], opened.data["person"]) == ("live", "dev@wexby.example")


# --- a word on the step's ask that is not the step's (STK-3356 part 3) -----------------------------------------------
@pytest.mark.parametrize("word", ["go", "hold"])
def test_stk_3494_go_or_hold_on_the_steps_ask_issue_leaves_the_ask_and_the_step_open_and_says_why(tmp_path, word):
    """The step ask offers the step's own reply word and `failed`; the control plane closed a host step only on its own
    reply word and read any other as no answer. `go` and `hold` are command words: said on the ask's issue they are
    recorded on the step and answer neither it nor its ask; the ask keeps the reply as one that answers nothing, and the
    Conductor is told once, on the step, that it is none of the ask's replies (core.asks `_heard`, `tell.role`). The
    step's own `done` or `failed` there closes the step and the ask: tests/test_ask_words.py
    `test_the_steps_person_answers_the_step_on_its_ask_issue`."""
    from test_ask_replies import tells
    from test_ask_words import CONDUCTOR, a_pass as words_pass, step_case, step_said
    pol, board, led = step_case(tmp_path)
    step_said(board, 5, word)
    for n in (6, 7):
        words_pass(pol, led, board, n)
    s, (ask,) = led.get("board:WX-31"), led.rows(kind="ask")
    assert (s.closed, s.data.get("result"), ask.state, ask.closed) == (None, None, "open", None)
    assert [(h["text"], h["why"]) for h in ask.data["heard"]] == [(word, "off_reply")]
    ((on, agent, said),) = tells(board)
    assert (on, agent) == ("WX-31", CONDUCTOR.id) and "It is none of the ask's replies, so the ask stays open" in said
    assert [t.rule for t in led.transitions("board:WX-31") if t.rule.startswith("step")] == ["steps.asked"]
