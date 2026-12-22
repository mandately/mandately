"""A `hold` given as the reply to an ask holds what that ask asked, and a ship ask never offers only a word that cannot
start the deploy (STK-5335).

STK-5261, 8 and 9 December 2026: at 16:01Z on 8 December the owner's deputy answered `hold` on STK-5266, the merge
check's ask for a `go` on its pull request. The ledger recorded `command.hold` on STK-5261 too, and it held the whole
request until a `release`: the owner's `go` at 18:27Z merged it, but at 18:03Z on 9 December the owner's `ship all` on the train
STK-5324 left STK-5261 out (core.shipper `_ready_at`), and the gate asked again for a `ship`, offering only `ship all`,
which would have left it out again. The deploy started only after a `release` on STK-5261 and a second `ship all`.

Here: the same sequence, a `hold` on the go ask's own issue, then a `go`, the merge and `ship all`, ships the request on
the one ask, reads as released to selection throughout, and stops no tree; a tree such a hold stopped (before
its ask was read, or before this change, as STK-5261's was) is restored by the `go`. A `hold` said on the request itself
still keeps it out of `ship all` until a `release`, and the ship ask then names that hold, who said it, where and when,
and offers the `release` that lifts it. Through `watch.run_once` and `shipper.depart` with the shipper tests'
stand-ins; the tree on test_hold_tree.py's Multica-shaped board and its two reaction rows. No test touches the
network."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from mandately.core import asks, brief, dispatch, engine, policy, roles, selection
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger, base_of
from fake_http import T0
from test_intake import AGENT, BO, ev, filed, mins
from test_sendback import Moves, a_pass, built, changes, pol_with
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
    assert engine.held(["board:WX-21"], led, pol, for_word="go") == "ann"     # the merge waits: nothing lifted it yet
    assert engine.held(["board:WX-21"], led, pol) is None         # and it holds nothing else (STK-6114)
    assert selection.worded("board:WX-21", at(3), led, pol) == "released"     # nor selection's release state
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
    assert engine.held(["board:WX-7"], led, pol_, for_word="go") and len(answers(led, "board:WX-7")) == 1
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


def test_a_hold_said_on_the_request_itself_stands_through_a_go_and_one_on_its_go_ask_until_release(pol):
    """Only the reply's own hold is lifted by the ask's word: one said on the work before it holds on, through a `go`
    said on the work too, and for every reader, until a `release`."""
    board, led = Filing(), SQLiteLedger(":memory:")
    board.say(0.2, "release", ANN, ref="WX-21")
    board.say(0.8, "hold", ANN, ref="WX-21")
    go_ask(board, led, pol)
    board.say(2, "hold", ANN, ref=GO_ASK)
    board.say(3, "go", ANN, ref="WX-21")
    board.say(4, "go", ANN, ref=GO_ASK)
    run(pol, led, board, Forge(), 5)
    assert len(answers(led, "board:WX-21")) == 1
    assert [engine.standing(["board:WX-21"], led, pol, for_word=w).at for w in (None, "go", "ship")] == [at(0.8)] * 3
    assert engine.held(["board:WX-21"], led, pol) == "ann"
    assert selection.worded("board:WX-21", at(5), led, pol) == "held"
    board.say(6, "release", ANN, ref="WX-21")
    run(pol, led, board, Forge(), 7)
    assert engine.held(["board:WX-21"], led, pol) is None
    assert selection.worded("board:WX-21", at(7), led, pol) == "released"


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


# The readers that name an ask's word: the merge's, and the deploy's (a plane's ask asks for a `go` unless it needs `ship`)
READS = {"core/gate.py": ("go",), "core/integrator.py": ("go",),
         "core/shipper.py": ("ship", "'ship' if needs == 'ship' else 'go'")}
# The functions that walk the ledger and read a `hold` without `bound`, none of them for whether the work is held
OWN = {"core/asks.py bind": "it records the binding itself",
       "core/delegation.py waiting": "a person's `hold` settles a proposal, as a `release` does",
       "core/delegation.py _settle_step": "the owner's `hold` answers its spend ask",
       "core/reactions.py _lifted": "it reads the lift only, of a stop kept for that hold",
       "core/shipper.py _held_since": "a `hold` on a train's issue answers its ship ask: the `ship` reader",
       "core/timeouts.py held": "a person's `hold` answers the time-limit ask on the issue"}


def readers() -> tuple[list[tuple[str, int, str | None]], list[str]]:
    """Walked from the source of src/mandately: each call of core.engine `held` or `standing` (`engine.held(...)`, and
    `held(...)` in engine.py itself), its file, its line and the word it names (`for_word`), None where it names none;
    and each function with a hold loop of its own (it walks the ledger, `history` or `transitions`, and compares a
    word's rule to `command.hold` or calls `answers`) that never calls `bound`, as "file function"."""
    src, calls, own = Path(engine.__file__).parent.parent, [], []

    def of_engine(f, names, name):
        return isinstance(f, ast.Attribute) and f.attr in names and isinstance(f.value, ast.Name) and \
            f.value.id == "engine" or name == "core/engine.py" and isinstance(f, ast.Name) and f.id in names

    for path in sorted(src.rglob("*.py")):
        name = path.relative_to(src).as_posix()
        for node in ast.walk(ast.parse(path.read_text(), name)):
            if isinstance(node, ast.ImportFrom) and node.module == "mandately.core.engine":
                assert not {a.name for a in node.names} & {"held", "standing", "answers", "bound", "HOLD"}, \
                    f"{name}:{node.lineno} hides a reader"
            if isinstance(node, ast.Call) and of_engine(node.func, ("held", "standing"), name):
                word = next((k.value for k in node.keywords if k.arg == "for_word"), None)
                calls.append((name, node.lineno, None if word is None else
                              word.value if isinstance(word, ast.Constant) else ast.unparse(word)))
            if isinstance(node, ast.FunctionDef):
                inner = [n for n in ast.walk(node) if isinstance(n, (ast.Call, ast.Compare))]
                hold = [n for n in inner if isinstance(n, ast.Call) and of_engine(n.func, ("answers",), name)
                        or isinstance(n, ast.Compare) and getattr(n.left, "attr", None) == "rule" and any(
                            isinstance(c, (ast.Eq, ast.In)) for c in n.ops) and any(
                            of_engine(e, ("HOLD",), name) or isinstance(e, ast.Constant) and e.value == "command.hold"
                            for c in n.comparators for e in getattr(c, "elts", [c]))]
                walks = any(isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", None)) in
                            ("history", "transitions") for n in inner)
                if hold and walks and not any(isinstance(n, ast.Call) and of_engine(n.func, ("bound",), name)
                                              for n in inner):
                    own.append(f"{name} {node.name}")
    return calls, own


@pytest.mark.parametrize("word", ["go", "ship"])
def test_stk_6114_a_hold_on_an_ask_holds_only_the_readers_of_its_word_so_a_changes_review_wakes_the_builder(
        tmp_path, word):
    """STK-6114, 21 December 2026: the deputy's `hold` on the go ask STK-6141 (18:13Z) still held the work at 18:28Z,
    when the Conductor's `changes` review came: it woke nobody ("The changes asked for ... wait: <the owner> said `hold`
    on it or on an issue above it"), and a host session stepped in. Each reader of a hold (every call of `held` and
    `standing`, and each hold loop of its own, found in the source) passes by a hold bound to an ask unless it names
    that ask's word: only the merge's readers name `go` and only the shipper names `ship`, so a reader added later reads
    such a hold as no hold. Then on the sendback tests' board: such a hold holds its word's reader alone, not dispatch's
    start, brief's `hold_by`, selection's release state or the other word's reader, and a `changes` review at that head
    moves the work back and wakes its builder."""
    calls, own = readers()
    assert len(calls) > 30 and {f for f, _, w in calls if w} == {*READS, "core/engine.py"}
    assert [f"{f}:{n} {w}" for f, n, w in calls if f in READS and w not in READS[f]          # each of them names it
            or f == "core/engine.py" and w not in (None, "for_word")] == []               # `held` hands it on
    assert sorted(own) == sorted(OWN)                     # a hold loop of its own passes a bound hold by (`bound`)

    pol = pol_with(tmp_path)
    board, led = Moves([*built(), filed("WX-9", 2.5, "WX-9:f", metadata=dict(ASK_MD), parent="WX-1")]), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    ask = asks.Ask(ref="WX-1", needs=word, who=[BO], what=f"WX-1 waits for a `{word}`.", why="It needs a person's word.",
                   options=[(word, "it goes ahead"), ("hold", "it stays where it is")], recommended=word,
                   if_no_answer="it waits.", word=word)
    row = asks.opened(ask, Event("git", "check", mins(3), "wx/api#1", Actor("mandately", "Mandately", "bot"), {},
                                 id="check:1"), "check.ask", "c:ask", mins(3), led)
    row.data["child"], row.refs = "WX-9", [*row.refs, "board:WX-9"]
    led.put(row)
    board.said(ev("issue.comment", 4, "WX-9", "WX-9:h", text="hold"))
    a_pass(pol, led, board, 5)
    assert (led.get(row.id).state, [t.data[engine.ASKED] for t in answers(led, "board:WX-1")]) == ("held", [word])

    work, other = led.get("board:WX-1"), {"go": "ship", "ship": "go"}[word]
    assert [engine.held(["board:WX-1"], led, pol, for_word=w) for w in (word, other, None)] == [BO, None, None]
    assert brief.facts("WX-1", work, pol, led)["hold_by"] is None and dispatch.ready(work, None, pol, led, mins(5))
    assert selection.worded("board:WX-1", mins(5), led, pol) == "released"
    board.said(changes(6))
    a_pass(pol, led, board, 7)
    assert board.moved == [("WX-1", "in_progress")] and [w[:2] for w in board.woken] == [("WX-1", AGENT.id)]
