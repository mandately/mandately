"""STK-5599: work whose route starts without anyone's word gets a brief that lets its agent start. A main-red issue of
class C is standing work (a classes.yml `standing` row names it), so intake reads it as released, dispatch admits it
and the Inbox asks nobody; its brief still read the class's start and told the Lander to wait for a `release`
(STK-5596, 2026-12-12: nothing changed for 40 minutes until a person said it). The brief's `stops`, its facts'
`waits_for` and its class line, and the start verdict's `starts_alone`, now read the route as core.intake `released`
does. A class C request with no standing row still waits for its `release`."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from mandately.core import brief, intake, policy
from mandately.core.ledger import SQLiteLedger
from test_intake import AGENT, ANN, BO, C_BLOCK, PACKS, Board, ev, filed, route, run

MAIN_RED = "Main red: ci.yml lint fails on main"


def rules(tmp_path: Path) -> policy.PolicySet:
    """The default pack, with a `standing` row for main-red work of class C, filed by an agent as the operating team's
    Conductor files it."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "classes.yml").write_text((d / "classes.yml").read_text() +
                                   "\nstanding:\n  - {title: '^Main red', class: C, creator: agent-claude}\n")
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{BO}]\n  go: [{BO}]\n  ship: [{BO}]\n"
                                  "agents: [agent-claude]\n")
    return policy.load(d)


@pytest.fixture
def watched(tmp_path):
    """WX-1 is main-red work of class C, WX-2 a class C request with no standing row, both filed and not moved."""
    pol = rules(tmp_path)
    board = Board([
        filed("WX-1", 0, "a1", "Ready to release (impact C)", C_BLOCK, title=MAIN_RED,
              creator=AGENT.id),
        filed("WX-2", 1, "a2", "Ready to release (impact C)", C_BLOCK),
    ], writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 30, first=True)
    return pol, led, board


def test_main_red_work_of_class_c_gets_a_brief_with_no_release_wait(watched):
    pol, led, _ = watched
    row = led.get("board:WX-1")
    assert (row.impact, route(led, "WX-1")["start"]) == ("C", "standing")
    assert intake.released(row, pol, led), "dispatch reads it as released"
    assert brief.stops(row, pol, led) == []
    assert brief.facts("WX-1", row, pol, led)["waits_for"] is None
    text = brief.brief_text("WX-1", "WX", row, pol, led)
    assert "waits for a `release`" not in text
    assert "it starts without a person's release" in text and "it starts on a `release`" not in text


def test_a_class_c_request_with_no_standing_row_still_waits_for_its_release(watched):
    pol, led, _ = watched
    row = led.get("board:WX-2")
    assert (row.impact, route(led, "WX-2")["start"]) == ("C", "release")
    assert not intake.released(row, pol, led)
    assert brief.stops(row, pol, led) == [(pol.rule("classes.C.start"),
                                           "It waits for a `release` before work starts.")]
    assert brief.facts("WX-2", row, pol, led)["waits_for"] == "release"
    assert "it starts on a `release`" in brief.brief_text("WX-2", "WX", row, pol, led)


def test_the_start_of_standing_work_proceeds_and_agrees_as_dispatch_reads_it(watched):
    """The agent moves both into the start state: the main-red work's start proceeds, the other's asks for its word."""
    pol, led, board = watched
    board.held += [ev("issue.status", 35, "WX-1", "a3", AGENT, to="in_progress"),
                   ev("issue.status", 36, "WX-2", "a4", AGENT, to="in_progress")]
    run(pol, led, board, 50)
    starts = {ref: [(t.rule.split("@")[0], t.verdict, t.agrees) for t in led.transitions(f"board:{ref}")
                    if t.to_state == pol.start_state and t.from_state != pol.start_state] for ref in ("WX-1", "WX-2")}
    assert starts == {"WX-1": [("classes.C.start", "proceed", True)],
                      "WX-2": [("classes.C.start", "ask", False)]}     # an agent's move with no release


def test_the_agents_brief_reads_the_same_from_the_board(watched):
    """The `brief` tool has no watch ledger: it replays the board (core.brief `replay`), and reads the same."""
    pol, _, board = watched
    replayed = brief.replay(sorted(board.held, key=lambda e: e.at), pol)
    assert brief.facts("WX-1", replayed.get("board:WX-1"), pol, replayed)["waits_for"] is None
    assert brief.facts("WX-2", replayed.get("board:WX-2"), pol, replayed)["waits_for"] == "release"
