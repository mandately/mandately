"""One comment, one reading (STK-5274, core.asks `relayed`): an agent's reply that answers an open ask to its role with
one of the replies the ask offers is that ask's word alone, relayed to the asker; no other reader of the pass takes it
as a command. STK-5255, 15:31 UTC on 2026-12-08: the Lander asked the Conductor to decide between `widen` and `split`;
the Conductor's `widen` was relayed as the answer and also refused as the command `widen`, which only a person may say,
a `refused` finding nothing clears. The control plane parsed a person's comment alone as a word (cp/intake.py:1401-1403)
and read the agent's reply as the ask's answer (:1780-1787). Through `watch.run_once` with test_ask_replies' board."""
from __future__ import annotations

from mandately.core import asks, health, repeats, schema
from mandately.core.ledger import SQLiteLedger
from test_ask_replies import ANN_P, CONDUCTOR, Replies, agent_ask, asker_woken, rules, said, work
from test_ask_issues import a_pass
from test_intake import AGENT, mins
from test_repeats import rules_of

WHAT = "Widen WX-1's consent to the two paths its change needs, or split the change?"


def to_conductor(n: float = 4) -> list:
    """The Lander's decide ask to the Conductor offering `widen` and `split`, as on STK-5255."""
    return [said(n, "WX-1", "w1", "[@Conductor](mention://agent/conductor)\n\n" + agent_ask(
        WHAT, ["widen", "split"], "widen", to="Conductor"), AGENT, mentions=[{"id": CONDUCTOR.id, "name": "Conductor"}])]


def widens(led) -> list[tuple[str, str]]:
    return [(t.rule.split("@", 1)[0], t.verdict) for t in led.transitions("board:WX-1") if t.rule.startswith("command.")]


def refused(led) -> list[str]:
    found = health._refused(led, mins(0), mins(60))
    return found.units if found else []


def test_stk_5255_the_conductors_widen_answers_the_landers_ask_and_is_no_command(tmp_path):
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + to_conductor()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(10, "WX-1", "c2", "widen", CONDUCTOR))
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.outcome, row.data["text"]) == ("answered", "agent", "Conductor answered: widen")
    assert asker_woken(board) == [("WX-1", AGENT.id, f"Conductor replied `widen` on WX-1 to your ask about WX-1: {WHAT}")]
    assert widens(led) == [] and refused(led) == []     # relayed once, and read as no word: nothing refused
    assert any(t.event == "c2" for t in led.transitions("board:WX-1"))     # its comment is still recorded


def test_the_answers_other_lines_reach_every_reader_that_reads_no_word(tmp_path):
    """Only the word readers take the answer without its text: an `Escape class:` line under the Conductor's `widen`
    is still the escape spell core.repeats counts, and the `widen` is still no command."""
    pol = rules(tmp_path, roles="[Conductor]")
    pol = rules_of(pol, schema.over(pol.repeats, sources={"escapes": {"days": 14}}))
    board, led = Replies(work() + to_conductor()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    line = "Escape class: one-off -> .mandately/lifecycle.yml: `reactions.red`"
    board.held.append(said(10, "WX-1", "c2", f"widen\n\n{line}", CONDUCTOR))
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.data["text"]) == ("answered", "Conductor answered: widen")
    assert widens(led) == [] and refused(led) == []
    assert set(repeats.spells(led, None, heard="escape")) == {("escape", ".mandately/lifecycle.yml: reactions.red")}


def test_a_widen_an_agent_says_with_no_ask_open_to_it_is_still_refused(tmp_path):
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + [said(10, "WX-1", "c2", "widen", CONDUCTOR)]), SQLiteLedger()
    a_pass(pol, led, board, 11, first=True)
    assert widens(led) == [("command.widen", "refuse")] and refused(led) == ["board:WX-1"]


def test_a_reply_to_the_ask_that_takes_none_of_its_replies_is_read_as_before(tmp_path):
    """The Conductor's `Review passed at <sha>.` answered asks offering `rerun` and `send back` five times in 30 days,
    and the review's reader took it too: a reply that takes no offered reply answers the ask and reaches every reader."""
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + to_conductor()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(10, "WX-1", "c2", "hold", CONDUCTOR))       # neither `widen` nor `split`
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.outcome) == ("answered", "agent")
    assert [r for r, _ in widens(led)] == ["command.hold"]


def test_a_persons_reply_to_an_agents_ask_stays_a_word_as_well(tmp_path):
    """`repin`, `release` and `hold` answered agents' decide asks 12 times in 30 days and stood as the person's words:
    a person's answer is read by every reader, as before."""
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + [said(4, "WX-1", "w1", agent_ask(WHAT, ["hold", "split"], "split"), AGENT)]), \
        SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(10, "WX-1", "c2", "hold", ANN_P))
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert row.state == "held" and widens(led) == [("command.hold", "proceed")]
