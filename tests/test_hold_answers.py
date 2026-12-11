"""A `hold` given as the reply to an ask holds what that ask asked, and a ship ask never offers only a word that cannot
start the deploy (STK-5335).

STK-5261, 8 and 9 December 2026: at 16:01Z on 8 December the owner's deputy answered `hold` on STK-5266, the merge
check's ask for a `go` on its pull request. The ledger recorded `command.hold` on STK-5261 too, and it held the whole
request until a `release`: the owner's `go` at 18:27Z merged it, but at 18:03Z on 9 December the owner's `ship all` on the train
STK-5324 left STK-5261 out (core.shipper `_ready_at`), and the gate asked again for a `ship`, offering only `ship all`,
which would have left it out again. The deploy started only after a `release` on STK-5261 and a second `ship all`.

Here: the same sequence, a `hold` on the go ask's own issue, then a `go`, the merge and `ship all`, ships the request on
the one ask, reads as released to selection once the `go` came, and stops no tree; a tree such a hold stopped (before
its ask was read, or before this change, as STK-5261's was) is restored by the `go`. A `hold` said on the request itself
still keeps it out of `ship all` until a `release`, and the ship ask then names that hold, who said it, where and when,
and offers the `release` that lifts it. Through `watch.run_once` and `shipper.depart` with the shipper tests'
stand-ins; the tree on test_hold_tree.py's Multica-shaped board and its two reaction rows. No test touches the
network."""
from __future__ import annotations

from pathlib import Path

import pytest

from mandately.core import asks, engine, policy, roles, selection
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger, base_of
from fake_http import T0
from test_departure import merged
from test_hold_tree import ANN as MEMBER, cancels, make_rules, reruns, restored, start, stopped
from test_integrator_shipper import ANN, Forge, at, pol, trains  # noqa: F401 - pol: fixture
from test_ship_all import ASK_MD, Filing, depart, run
from test_plan_dispatch import pass_

GO_ASK = "WX-40"                    # the merge check's ask issue for wx/api#21, filed under WX-21 as STK-5266 was


def go_ask(board: Filing, led: SQLiteLedger, pol) -> None:
    """The merge check's ask for the owner's `go` on wx/api#21, on its own ask issue under WX-21, as STK-5266 asked
    for its pull request (its row's `asks_for: go`, `needs: owner`, `offers: [go, hold]`)."""
    board.said.append(Event("board", "issue.created", at(0.5), GO_ASK, Actor("mandately", "Mandately", "bot"),
                            {"title": "WX-21 ask: Merging wx/api#21 waits for the owner's `go`.", "status": "todo",
                             "metadata": dict(ASK_MD), "labels": [], "parent": "WX-21", "assignee": "ann",
                             "assignee_type": "person"}, id=f"{GO_ASK}:created"))
    run(pol, led, board, Forge(), 1)
    ask = asks.Ask(ref="WX-21", needs="owner", who=["ann"], what="Merging wx/api#21 waits for the owner's `go`.",
                   why="1 path(s) always need the owner's go.", options=[("go", "Merging wx/api#21 goes ahead"),
                   ("hold", "it stays where it is until someone says otherwise")], recommended="go",
                   if_no_answer="it waits; nothing goes ahead without the word.", word="go", merges="wx/api#21")
    raised = Event("git", "check", at(1), "wx/api#21", Actor("mandately", "Mandately", "bot"), {}, id="check:21")
    row = asks.opened(ask, raised, "check.ask", "c:ask", at(1), led)
    row.data["child"], row.refs = GO_ASK, [*row.refs, f"board:{GO_ASK}"]
    led.put(row)


def answers(led: SQLiteLedger, rid: str) -> list:
    return [t for t in led.transitions(rid) if t.rule == engine.ANSWERS]


def test_stk_5261_a_hold_on_the_go_ask_holds_that_merge_and_the_go_lifts_it_so_ship_all_ships_it(pol):
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    board.say(0.2, "release", ANN, ref="WX-21")
    go_ask(board, led, pol)
    assert selection.worded("board:WX-21", at(1), led, pol) == "released"
    board.say(2, "hold: CI has not finished", ANN, ref=GO_ASK)     # the deputy's reply on STK-5266, 16:01Z
    run(pol, led, board, forge, 3)
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.data["word"]) == ("held", "hold")
    assert engine.held(["board:WX-21"], led, pol) == "ann"        # the merge waits: nothing lifted it yet
    assert selection.worded("board:WX-21", at(3), led, pol) == "held"
    (bound,) = answers(led, "board:WX-21")
    assert (bound.data[engine.ASKED], bound.data["ask"]) == ("go", ask.id)
    assert bound.reason == "The `hold` answered the ask for `go`: it holds that alone, and a `go` lifts it."

    board.say(4, "go", ANN, ref=GO_ASK)                           # the owner's go, 18:27Z, and the merge, 19:27Z
    merged(forge, "WX-21")
    run(pol, led, board, forge, 10)
    assert engine.held(["board:WX-21"], led, pol) is None
    assert selection.worded("board:WX-21", at(10), led, pol) == "released"     # selection's release state

    got = depart(pol, led, board, forge, 11)                      # the train STK-5324, 9 December
    assert (got.named, got.asked) == (["WX-21"], True)
    child = board.filed[-1]["key"]
    board.say(12, "ship all", ANN, ref=child)                     # 18:03Z: covers WX-21 now
    run(pol, led, board, forge, 14)
    assert forge.deploys == ["wx/api"]
    (train,) = trains(led)
    assert [m["key"] for m in train.data["requests"]] == ["WX-21"]
    ship_asks = [a for a in led.rows(kind="ask") if a.data.get("needs") == "ship"]
    assert [a.state for a in ship_asks] == ["answered"]           # no second ship ask


@pytest.fixture
def tree(tmp_path: Path):
    """test_hold_tree.py's WX-7, released, planned and at work (the Builder's run on WX-31, the Tester's queued on
    WX-32), with the merge check's go ask on WX-40 under it: (its rules, its roles, the board, the ledger, the ask)."""
    d = make_rules(tmp_path / ".mandately")
    pol_, reg = policy.load(d), roles.load(d)
    b, led = start(pol_, reg)
    b.file("WX-7 ask: Merging wx/api#7 waits for the owner's `go`.", "", ASK_MD, ("agent", "a-conductor"),
           key=GO_ASK, parent="id-WX-7", status="todo")
    pass_(pol_, reg, b, led)
    ask = asks.Ask(ref="WX-7", needs="owner", who=[MEMBER], what="Merging wx/api#7 waits for the owner's `go`.",
                   why="1 path(s) always need the owner's go.", options=[("go", "Merging wx/api#7 goes ahead"),
                   ("hold", "it stays where it is until someone says otherwise")], recommended="go",
                   if_no_answer="it waits; nothing goes ahead without the word.", word="go", merges="wx/api#7")
    raised = Event("git", "check", T0, "wx/api#7", Actor("mandately", "Mandately", "bot"), {}, id="check:7")
    row = asks.opened(ask, raised, "check.ask", "c:ask", T0, led)
    row.data["child"], row.refs = GO_ASK, [*row.refs, f"board:{GO_ASK}"]
    led.put(row)
    return pol_, reg, b, led, row


def test_a_hold_on_the_go_ask_stops_no_tree_and_the_go_lifts_it(tree):
    """STK-5261's tree was stopped at the deputy's `hold` (16:01:37Z), to backlog, nobody's: a hold that holds the merge
    alone cancels no run and moves nothing."""
    pol_, reg, b, led, _ = tree
    b.say(GO_ASK, "hold: CI has not finished")
    pass_(pol_, reg, b, led)
    assert engine.held(["board:WX-7"], led, pol_) and len(answers(led, "board:WX-7")) == 1
    assert stopped(led) == [] and cancels(b) == []
    assert b.run_of("t-b1")["status"] == "running" and b.issues["WX-31"]["status"] == "in_progress"
    b.say(GO_ASK, "go")
    pass_(pol_, reg, b, led)
    assert engine.held(["board:WX-7"], led, pol_) is None and restored(led) == []


def test_a_tree_a_hold_on_the_go_ask_stopped_before_its_ask_was_read_is_restored_by_the_go(tree, monkeypatch):
    """A tree stopped for such a hold before Mandately read it as its ask's (STK-5261's, before this change) is put
    back by the `go`, as a `release` puts back one a hold on the work stopped."""
    pol_, reg, b, led, ask = tree
    b.say(GO_ASK, "hold: CI has not finished")
    with monkeypatch.context() as m:
        m.setattr(asks, "bind", lambda *a: None)                  # the hold not yet read as the ask's
        pass_(pol_, reg, b, led)
    assert len(stopped(led)) == 1 and cancels(b) == ["t-b1", "t-t1"]
    (hold,) = [t for t in led.transitions("board:WX-7") if t.rule == engine.HOLD]
    asks.bind(led.get(ask.id), base_of(hold), led)
    pass_(pol_, reg, b, led)
    assert restored(led) == []                                    # the hold stands until the go
    b.say(GO_ASK, "go")
    pass_(pol_, reg, b, led)
    assert engine.held(["board:WX-7"], led, pol_) is None
    (back,) = restored(led)
    assert "said `go`" in back.reason
    assert b.issues["WX-31"]["status"] == "in_progress" and ("WX-31", "t-b1") in reruns(b)


def test_a_hold_said_on_the_request_itself_stands_through_a_go_until_release(pol):
    board, led = Filing(), SQLiteLedger(":memory:")
    board.say(0.2, "release", ANN, ref="WX-21")
    board.say(2, "hold", ANN, ref="WX-21")
    board.say(3, "go", ANN, ref="WX-21")
    run(pol, led, board, Forge(), 4)
    assert engine.held(["board:WX-21"], led, pol) == "ann" and answers(led, "board:WX-21") == []
    assert selection.worded("board:WX-21", at(4), led, pol) == "held"
    board.say(5, "release", ANN, ref="WX-21")
    run(pol, led, board, Forge(), 6)
    assert engine.held(["board:WX-21"], led, pol) is None
    assert selection.worded("board:WX-21", at(6), led, pol) == "released"


def test_a_hold_said_on_the_request_before_a_hold_on_its_go_ask_still_stands_after_the_go(pol):
    """Only the reply's own hold is lifted by the ask's word: one said on the work before it holds on."""
    board, led = Filing(), SQLiteLedger(":memory:")
    board.say(0.8, "hold", ANN, ref="WX-21")
    go_ask(board, led, pol)
    board.say(2, "hold", ANN, ref=GO_ASK)
    board.say(4, "go", ANN, ref=GO_ASK)
    run(pol, led, board, Forge(), 5)
    assert len(answers(led, "board:WX-21")) == 1
    assert engine.standing(["board:WX-21"], led, pol).at == at(0.8)


def test_a_ship_ask_whose_train_carries_a_held_request_names_the_hold_and_offers_the_word_that_lifts_it(pol):
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    board.say(1, "hold", ANN, ref="WX-21")                        # on the request itself: until a `release`
    merged(forge, "WX-21", "WX-23")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).named == ["WX-23"]  # the held request is not named
    board.say(12, "ship all", ANN, ref=board.filed[-1]["key"])
    run(pol, led, board, forge, 14)
    assert forge.deploys == []                                    # the deploy carries WX-21, which `ship all` left out
    (again,) = [a for a in led.rows(kind="ask") if a.closed is None]
    assert again.data["named"] == ["WX-21"]
    ((text, _),) = board.on_issue(again.data["child"])
    text = text.partition("\n\nDetails: ")[0]
    assert "WX-21 is on hold: ann said `hold` on WX-21 at 16 November 09:01 UTC. Until a `release` lifts it, " \
           "`ship all` leaves it out and this deploy waits." in text
    assert "- `release WX-21`: lifts the hold on WX-21; this ask stays open, and the next `ship all` deploys it\n" \
        in text
    assert text.endswith("Reply: `ship all` or `release WX-21` or `hold`.")

    board.say(15, "release WX-21", ANN, ref=again.data["child"])  # the reply it offers, on its own issue
    run(pol, led, board, forge, 16)
    assert engine.held(["board:WX-21"], led, pol) is None and again.id in [
        a.id for a in led.rows(kind="ask") if a.closed is None]   # the ask stands for its `ship`
    board.say(17, "ship all", ANN, ref=again.data["child"])
    run(pol, led, board, forge, 18)
    assert forge.deploys == ["wx/api"]
    assert [m["key"] for m in trains(led)[-1].data["requests"]] == ["WX-21", "WX-23"]
