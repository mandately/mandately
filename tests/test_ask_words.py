"""The asks' own words (STK-3326, the last part): an ask whose word is not `go` is read by its own word and replies.

1. An ask's row keeps the word it asks for and its option words (`asks_for`, `offers`; core.asks `_row`), and the reply
   rules read those: a no declines only an ask for a `go` that offers `go` (the control plane declined only the gate's
   go ask on a no, cp/intake.py:1567-1577); a reply that takes one of the ask's own option words is left to what reads
   that word, never recorded as one that answers nothing. A row opened before reads as it did.
2. A step's reply word, or `failed`, said by the step's person on the step's ask issue, answers the step as it would
   on the step itself (core.steps `on_ask`), and the ask closes with the step.
3. The host-session ask keeps the control plane's rules (sweep N5): any reply but `go` or `hold` dismisses it
   (cp/intake.py:1578-1582), a `go` writes the metadata lifecycle.yml `hosts.go_metadata` names on the host item
   (cp/intake.py:2558-2560, `host_go`), and the ask says how to start a session (`hosts.how`, cp/steps/timeouts.py:565).
4. A word said on an ask issue under the control issue is for that ask alone: never the control issue's (core.engine
   `_change_alone`), while the departure's `ship all` said on its ask's issue still ships.

The shapes are the real ones: the step ask as core.reactions raises it (STK-3494), the agents ask of 2026-11-14 (word
`done`, second option `keep`), the merge check's go ask, the host ask of STK-3279 (open 18 h on 2026-11-13: neither `go`
nor `hold` came) and the departure's ship ask of 2026-11-14 17:52Z, when a `ship` said on its ask issue STK-3542 put 19
requests on one train."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from conftest import format_4

from mandately.core import asks, control, engine, policy, watch
from mandately.core.engine import Verdict
from mandately.core.events import Event
from mandately.core.ledger import SQLiteLedger
from test_ask_issues import ASK_MD, a_pass
from test_ask_replies import ANN_P, BO_P, CONDUCTOR, Replies, rules, said, tells, work
from test_intake import ANN, BO, ev, filed, mins

WHAT = "Push the agent files merged on main to the board."
DONE_KEEP = [("done", "you pushed them, and the agents on the board match their files on main"),
             ("keep", "they keep their old instructions for now: say why")]


# --- 1. the ask's own words -------------------------------------------------------------------------------------------
def word_ask(tmp_path, needs: str = "owner", word: str | None = "done", options=DONE_KEEP,
             role: str | None = "Conductor"):
    """An ask of Mandately's on WX-30, the ask issue under WX-1, to Ann: by default the agents ask's shape as
    core.reactions `_ask` raises it (its fact names the word `done` and the options `done` and `keep`)."""
    pol = rules(tmp_path, role=role)
    board = Replies(work() + [ev("issue.created", 3, "WX-30", "x0", asks.ASKER, title=f"WX-1 ask: {WHAT}",
                                 metadata=ASK_MD, labels=[], parent="WX-1", status="todo")])
    led = SQLiteLedger()
    a_pass(pol, led, board, 4, first=True)
    rec = word or asks.word(needs)
    ask = asks.Ask(ref="WX-1", needs=needs, word=word, who=[ANN], what=WHAT, why="(lifecycle.yml reactions.agents)",
                   options=list(options), recommended=rec, if_no_answer="It waits.")
    asks.opened(ask, Event("board", "agents.differ", mins(4), "WX-1", asks.ASKER, id="d1"), "agents.asked",
                asks.Posted("c9", "WX-30", ANN), mins(4), led)
    return pol, board, led


def reply(board, n: float, text: str, who=ANN_P, ref: str = "WX-30", parent: str = "WX-1") -> None:
    board.held.append(said(n, ref, f"r{n}", text, who, parent=parent, metadata=ASK_MD))


def test_the_row_keeps_the_word_it_asks_for_and_its_option_words(tmp_path):
    _, _, led = word_ask(tmp_path)
    (row,) = led.rows(kind="ask")
    assert (row.data["asks_for"], row.data["offers"]) == ("done", ["done", "keep"])
    assert "replies" not in row.data                    # only an ask whose issue's control words answer it has those


@pytest.mark.parametrize("needs", ["owner", "done"], ids=["needs owner", "needs done, as the agents ask"])
def test_not_yet_declines_no_ask_for_done_and_is_told_as_a_reply_that_answers_nothing(tmp_path, needs):
    pol, board, led = word_ask(tmp_path, needs=needs)
    reply(board, 10, "not yet")
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    assert (row.state, [h["why"] for h in row.data["heard"]]) == ("open", ["off_reply"])
    ((ref, agent, text),) = tells(board)
    assert (ref, agent) == ("WX-1", CONDUCTOR.id) and text.endswith(asks.WHY["off_reply"])


@pytest.mark.parametrize("needs", ["owner", "done"], ids=["needs owner", "needs done, as the agents ask"])
@pytest.mark.parametrize("text", ["done", "keep", "keep: the Planner is mid-review", "Done."])
def test_a_reply_that_takes_one_of_the_asks_own_words_is_never_recorded_as_answering_nothing(tmp_path, needs, text):
    pol, board, led = word_ask(tmp_path, needs=needs)
    reply(board, 10, text)
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data.get("heard"), tells(board)) == ("open", None, [])
    assert [t.rule for t in led.transitions(row.id)] == ["ask.opened"]


def test_the_merge_checks_go_ask_still_declines_on_not_yet(tmp_path):
    """The merge check's ask for the owner's `go` on a held path, as core.gate forms it (`for_verdict`)."""
    pol = rules(tmp_path, role="Conductor")
    board = Replies(work() + [ev("issue.created", 3, "WX-30", "x0", asks.ASKER, title="WX-1 ask: merging",
                                 metadata=ASK_MD, labels=[], parent="WX-1", status="todo")])
    led = SQLiteLedger()
    a_pass(pol, led, board, 4, first=True)
    ask = asks.for_verdict("WX-1", Verdict("ask", "paths.go", "A held path needs the owner's go.", needs="owner"),
                           [ANN], "Merging wexby/api#41")
    asks.opened(ask, Event("git", "check.ask", mins(4), "wexby/api#41", asks.ASKER, id="check:x"), watch.CHECK_RULE,
                asks.Posted("c9", "WX-30", ANN), mins(4), led, data={"change": "wexby/api#41"})
    reply(board, 10, "not yet")
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    assert (row.data["asks_for"], row.data["offers"]) == ("go", ["go", "hold"])
    assert (row.state, row.outcome, row.data["by"]) == ("held", "declined", ANN)


def test_a_row_opened_before_reads_as_it_did(tmp_path):
    """An ask opened before its row kept its words: `owner` reads as an ask for a `go`, so a no declines it."""
    pol, board, led = word_ask(tmp_path)
    (row,) = led.rows(kind="ask")
    for k in ("asks_for", "offers"):
        row.data.pop(k)
    led.put(row)
    reply(board, 10, "not yet")
    a_pass(pol, led, board, 11)
    assert (led.get(row.id).state, led.get(row.id).outcome) == ("held", "declined")


# --- the step ask as core.reactions raises it (1 and 2) ---------------------------------------------------------------
STEP_ROW = "  step: {on: step.blocks, ask: person}\n"


def step_case(tmp_path, person: str | None = BO):
    """STK-3494 in small: WX-31, a step for Bo that the running system needs, under WX-1; its ask on WX-30, the ask
    issue under it, as a board that files issues gets it. The Conductor is told of a reply that answers nothing."""
    from test_step_ask import step
    rules(tmp_path, role="Conductor")
    d = tmp_path / ".mandately-default"
    life = d / "lifecycle.yml"
    life.write_text(format_4(life.read_text().replace("\nreactions:\n", "\nreactions:\n" + STEP_ROW, 1)))
    pol, led = policy.load(d), SQLiteLedger()
    board = Replies([filed("WX-1", 0, "a1"), step(person=person)])
    a_pass(pol, led, board, 2, first=True)
    (child,) = board.filed
    assert (child["key"], child["parent"]) == ("WX-30", "WX-31")
    return pol, board, led


def step_said(board, n: float, text: str, who=BO_P) -> None:
    reply(board, n, text, who, parent="WX-31")


def test_the_step_asks_why_no_longer_says_where_a_reply_closes_it(tmp_path):
    _, board, led = step_case(tmp_path)
    ((_, text, _),) = [p for p in board.posted if p[1].startswith("ASK (")]
    assert text.split("\n")[1] == "Only a person can do it, and the running system needs it. (lifecycle.yml " \
                                  "reactions.step)"
    (row,) = led.rows(kind="ask")
    assert (row.data["asks_for"], row.data["offers"]) == ("done", ["done", "failed"])


@pytest.mark.parametrize("text, result", [("done", "ok"), ("Done, the watch is back", "ok"),
                                          ("failed: the token was refused", "failed")])
def test_the_steps_person_answers_the_step_on_its_ask_issue(tmp_path, text, result):
    pol, board, led = step_case(tmp_path)
    step_said(board, 5, text)
    a_pass(pol, led, board, 6)
    s = led.get("board:WX-31")
    assert (s.closed, s.data["result"]) == (mins(5), result)
    (closed,) = [t for t in led.transitions("board:WX-31") if t.event == "r5"]
    assert (closed.actor, closed.at, closed.to_state) == (BO, mins(5), s.state)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data.get("heard"), tells(board)) == ("moved", None, [])
    a_pass(pol, led, board, 7)
    assert [t.event for t in led.transitions("board:WX-31") if t.event == "r5"] == ["r5"]   # once


def test_on_the_ask_issue_as_on_the_step_only_the_steps_person_answers_it(tmp_path):
    pol, board, led = step_case(tmp_path)
    step_said(board, 5, "done", ANN_P)                  # the owner: the step is Bo's
    a_pass(pol, led, board, 6)
    assert led.get("board:WX-31").closed is None
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data.get("heard"), tells(board)) == ("open", None, [])


def test_not_yet_on_the_steps_ask_issue_answers_nothing_and_is_told(tmp_path):
    pol, board, led = step_case(tmp_path)
    step_said(board, 5, "not yet, the box is down")
    a_pass(pol, led, board, 6)
    assert led.get("board:WX-31").closed is None
    (row,) = led.rows(kind="ask")
    assert (row.state, [h["why"] for h in row.data["heard"]]) == ("open", ["off_reply"])
    assert [(r, a) for r, a, _ in tells(board)] == [("WX-31", CONDUCTOR.id)]     # told on the work: the step


# --- the agents ask of 2026-11-14 (finding 1 of the timers session's ask) ---------------------------------------------
@pytest.mark.parametrize("text", ["done", "keep"])
def test_the_agents_asks_done_or_keep_is_not_recorded_as_answering_nothing(tmp_path, text):
    from test_agents_ask import NEW, a_pass as agents_pass, case, pol_with
    from test_agents_ask import reply as agents_reply
    pol, led, board = case(tmp_path)
    agents_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW)
    agents_pass(pol, led, board, 1)
    agents_pass(pol, led, board, 21)
    agents_reply(board, text, 24)
    agents_pass(pol, led, board, 25)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data.get("heard")) == ("open", None)
    assert [t.rule for t in led.transitions(row.id)] == ["ask.opened"]


# --- 3. the host-session ask ------------------------------------------------------------------------------------------
HOW = ("Open \"wexby dev box\" in your session app and say \"work {key}\". A `go` puts {key} at the top of every "
       "session''s start brief until a session takes it; it starts no session by itself.")
HOST_ROWS = f"  ask: blocking\n  dismiss: true\n  go_metadata: {{host_go: '{{time}}'}}\n  how: '{HOW}'\n"


class Hosting(Replies):
    """test_ask_replies' board, which also writes an issue's metadata (adapters.multica `set_metadata`)."""
    capabilities = Replies.capabilities | frozenset({"issues"})

    def __init__(self, events) -> None:
        super().__init__(events)
        self.metadata: list[tuple[str, dict]] = []
        self.refuse_metadata = 0

    def set_metadata(self, ref, metadata):
        if self.refuse_metadata:
            self.refuse_metadata -= 1
            raise RuntimeError("503 from the board")
        self.metadata.append((ref, dict(metadata)))


def host_case(tmp_path, rows: str = HOST_ROWS):
    """WX-1, a released request, and WX-2, host-session work under it (test_hostasks), with the control plane's host
    rows: the ask is on WX-30, the ask issue under WX-2."""
    from test_hostasks import HOSTS, lineage
    rules(tmp_path, role="Conductor")
    d = tmp_path / ".mandately-default"
    (d / "lifecycle.yml").write_text(format_4((d / "lifecycle.yml").read_text() + HOSTS + rows))
    pol, board, led = policy.load(d), Hosting(lineage()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (row,) = led.rows(kind="ask")
    assert (row.data["rule"], row.data["child"]) == ("hosts.asked", "WX-30")
    return pol, board, led


def test_the_host_ask_says_how_to_start_a_session_what_go_does_and_that_any_other_reply_closes_it(tmp_path):
    _, board, _ = host_case(tmp_path)
    ((_, text, _),) = [p for p in board.posted if p[1].startswith("ASK (")]
    assert text.endswith(
        "Reply: `go` or `hold`.\n\nDetails: Open \"wexby dev box\" in your session app and say \"work WX-2\". A `go` "
        "puts WX-2 at the top of every session's start brief until a session takes it; it starts no session by "
        "itself. Any other reply closes this ask and wakes nobody.")


@pytest.mark.parametrize("text", ["not yet", "Which machine?", "later"])
def test_stk_3279_any_reply_but_go_or_hold_dismisses_the_host_ask_and_wakes_nobody(tmp_path, text):
    pol, board, led = host_case(tmp_path)
    reply(board, 5, text, parent="WX-2")
    a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.outcome, row.data["by"], row.data["text"], row.closed) == (
        "answered", "dismissed", ANN, text, mins(5))
    assert [t.rule for t in led.transitions(row.id)][:2] == ["ask.opened", "ask.dismissed"]
    assert (row.data.get("heard"), tells(board), board.metadata) == (None, [], [])


def test_a_go_on_the_host_ask_writes_host_go_on_the_host_item_once(tmp_path):
    pol, board, led = host_case(tmp_path)
    board.refuse_metadata = 1
    reply(board, 5, "go", parent="WX-2")
    res = a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.outcome) == ("answered", "go")
    assert board.metadata == [] and any("host_go" in line for line in res.unposted)    # refused: tried again
    a_pass(pol, led, board, 7)
    assert board.metadata == [("WX-2", {"host_go": mins(5).isoformat()})]
    (marked,) = [t for t in led.transitions(row.id) if t.rule == "hosts.go_marked"]
    assert marked.reason == f"Wrote host_go: {mins(5).isoformat()} on WX-2, where a session's start brief reads it " \
                            "(lifecycle.yml hosts.go_metadata)."
    a_pass(pol, led, board, 8)
    assert len(board.metadata) == 1 and tells(board) == []


def test_hold_on_the_host_ask_holds_it_as_before_and_writes_nothing(tmp_path):
    pol, board, led = host_case(tmp_path)
    reply(board, 5, "hold", parent="WX-2")
    a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.outcome, board.metadata) == ("held", "hold", [])


def test_without_the_rows_the_host_ask_is_answered_by_go_or_hold_alone_and_go_writes_nothing(tmp_path):
    pol, board, led = host_case(tmp_path, rows="  ask: blocking\n")
    ((_, text, _),) = [p for p in board.posted if p[1].startswith("ASK (")]
    assert "Details:" not in text
    reply(board, 5, "not yet", parent="WX-2")
    a_pass(pol, led, board, 6)
    assert [a.state for a in led.rows(kind="ask")] == ["open"]
    reply(board, 7, "go", parent="WX-2")
    a_pass(pol, led, board, 8)
    assert ([a.outcome for a in led.rows(kind="ask")], board.metadata) == (["go"], [])


@pytest.mark.parametrize("rows, says", [
    ("  dismiss: maybe\n", "lifecycle.yml: hosts.dismiss is true or false"),
    ("  go_metadata: [host_go]\n", "lifecycle.yml: `hosts.go_metadata` maps a metadata key to the text a `go` on the "
     "host-session ask writes there, such as {host_go: '{time}'}"),
    ("  how: [open, it]\n", "lifecycle.yml: `hosts.how` is the text the host-session ask shows under Details"),
    ("  go_metadata: {host_go: '{time}'}\n", "lifecycle.yml: hosts.dismiss, hosts.go_metadata and hosts.how are for "
     "the host-session ask: give `hosts` `ask: blocking`"),
])
def test_a_mistake_in_the_host_rows_names_its_key(tmp_path, rows, says):
    from test_hostasks import HOSTS
    rules(tmp_path)
    d = tmp_path / ".mandately-default"
    (d / "lifecycle.yml").write_text(format_4((d / "lifecycle.yml").read_text() + HOSTS
                                     + ("" if "go_metadata: {" in rows else "  ask: blocking\n") + rows))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert str(e.value) == says


def test_the_private_packs_host_rows_load():
    """The operating team's pack carries the control plane's host rows (skipped where the pack is absent)."""
    from conftest import private_pack
    pol = policy.load(private_pack())
    assert (pol.host_dismiss, pol.host_go_metadata) == (True, {"host_go": "{time}"})
    assert "work {key}" in pol.host_how and "—" not in pol.host_how


# --- 4. a word on an ask issue under the control issue is for that ask alone ------------------------------------------
def test_hold_on_another_asks_issue_under_the_control_issue_touches_neither_the_lever_nor_the_ship_ask(tmp_path):
    """The departure's ship ask (WX-50) and the agents ask (WX-51, word `done`) both open under WX-1, the control issue.
    The owner's `hold` on WX-51 holds that ask; the control issue is not held, its lever stays off, a later word on the
    control issue reads no `hold`, and `ship all` on WX-50 still ships."""
    from test_integrator_shipper import ANN as ANN_S, Forge, at
    from test_departure import merged
    from test_ship_all import Filing, depart, run
    pol = _shipper_rules(tmp_path)
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23", "WX-22")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).asked
    board.now = at(12)
    second = asks.Ask(ref="WX-1", needs="done", word="done", who=["ann"], what=WHAT,
                      why="(lifecycle.yml reactions.agents)", options=DONE_KEEP, recommended="done",
                      if_no_answer="It waits.")
    _, why = asks.post(second, Event("board", "agents.differ", at(12), "WX-1", asks.ASKER, id="agents.differ@x"),
                          "agents.asked", at(12),
                          lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, pol, a, led), led)
    assert why is None
    ship_child, other_child = (c["key"] for c in board.filed)
    board.say(13, "hold", ANN_S, ref=other_child)
    run(pol, led, board, forge, 14)
    board.say(15, "release", ANN_S, ref="WX-1")         # a word on the control issue itself: no `hold` stands there
    run(pol, led, board, forge, 16)
    assert control.levers("WX-1", led).held is None and engine.held(["board:WX-1"], led, pol) is None
    assert not [t for t in led.transitions("board:WX-1") if t.rule == "command.hold"]
    ship_ask, other = sorted(led.rows(kind="ask"), key=lambda r: r.opened)
    assert (other.state, other.outcome, ship_ask.state) == ("held", "hold", "open")
    board.say(17, "ship all", ANN_S, ref=ship_child)
    run(pol, led, board, forge, 18)
    assert forge.deploys == ["wx/api"] and led.get(ship_ask.id).state == "answered"


def _shipper_rules(tmp_path: Path) -> policy.PolicySet:
    """test_integrator_shipper's rules (its `pol` fixture), built here."""
    import shutil
    from test_integrator_shipper import PACKS
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude]\naliases:\n  multica-agent:a-int: Integrator\n")
    return policy.load(d)
