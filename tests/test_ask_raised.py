"""STK-3868, round 2: every watch pass reads each open ask against the words on the ledger (core.watch `_unanswered`),
so two things hold that a pass reading only the issues its own words were said on never had to.

- An ask never closes on the word that raised it (core.asks `own`). The shipper's ask for a `ship` (core.shipper
  `_ask`) is raised by a person's `ship` and waits from that word's time, so the next pass read that word as its answer
  and its day's reminder never went out (test_state_limits.py `test_a_ship_ask_is_an_ask_row_...`). Each shape below
  opens an ask whose `waiting_since` is at or before a word: the word that raised it answers nothing, any other does,
  STK-3638's `release` said for it on the control issue after it opened among them.
- An open ask row without what a reply is read against (`needs`, `waiting_since`) is passed by, never stops the pass
  (core.asks `readable`; test_reactions.py `...or_it_is_a_command[ask]`)."""
from __future__ import annotations

import pytest

from mandately.core import asks, gate, watch
from mandately.core.events import Event
from mandately.core.ledger import Row, SQLiteLedger, Transition, copy_for
from test_ask_replies import rules
from test_intake import ANN, BO, mins


def ask_on(ref: str, needs: str) -> asks.Ask:
    return asks.Ask(ref=ref, needs=needs, who=[ANN, BO], what=f"{ref} waits for a `{needs}`.", why="The rule says so.",
                    options=[(needs, "it goes on"), ("hold", "it waits")], recommended=needs,
                    if_no_answer="It waits.")


def word(led: SQLiteLedger, ref: str, n: float, event: str | tuple[str, dict], said: str, who: str = BO) -> None:
    """A person's `said`, recorded as allowed on `ref` (core.engine), with comment event `event`, or a copy's
    (`ledger.copy_for`: its id and data)."""
    event, data = event if isinstance(event, tuple) else (event, {})
    led.record(Transition(f"board:{ref}", mins(n), "todo", who, "person", event=event, verdict="proceed",
                          rule=f"command.{said}", reason=f"{who} said `{said}`.", data=data))


# (the ask's issue, its right, the event that raised it and its time, what its row keeps of it, the raising word's
# event on the issue)
SHAPES = {
    # core.shipper `_ask`: Bo's `ship` raised the ask for the `ship` its range still misses, waiting from that word
    "ship": ("WX-22", "ship", "b:8#ship:wx/api:ship", 8, {"base": "b:8", "ship": {"repo": "wx/api", "role": "ship"}},
             "b:8"),
    # an ask the engine raised from a word said on the control issue for the work (core.engine `_forward`)
    "release": ("WX-7", "release", "c:8", 8, {}, copy_for("c:8", "WX-7")),
    # core.delegation `consent_asks`: the request's release ask, raised by no word; a `release` in its own second
    "consent": ("WX-9", "release", "board:WX-9#consent_ask", 8, {}, None),
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_an_ask_never_closes_on_the_word_that_raised_it_and_closes_on_any_other(tmp_path, shape):
    pol, led = rules(tmp_path), SQLiteLedger()
    ref, needs, raised, n, kept, own = SHAPES[shape]
    row = asks.opened(ask_on(ref, needs), Event("board", "issue.comment", mins(n), ref, asks.ASKER, id=raised),
                      "classes.D.start", "c-ask", mins(n + 2), led, kept)
    assert row.data["waiting_since"] == mins(n).isoformat()
    if own is not None:
        word(led, ref, n, own, needs)                   # the raising word: at the ask's own `waiting_since`
        assert ref in watch._unanswered(led)
        assert watch._close(ref, pol, led) == 0
        assert led.get(row.id).state == "open"
    word(led, ref, n if own is None else n + 12, copy_for(f"c:{n + 12}", ref), needs, ANN)    # said for it elsewhere
    assert watch._close(ref, pol, led) == 1
    got = led.get(row.id)
    assert (got.state, got.outcome, got.data["reply"]) == ("answered", needs, f"c:{n + 12}#for:{ref}")


def test_own_reads_the_comment_whatever_issue_its_word_was_recorded_on_never_its_event_id():
    said = lambda event, **data: Transition("board:WX-7", mins(8), "todo", BO, "person", event=event, data=data)
    assert asks.own(said("b:8"), "b:8") and asks.own(said("anything", base="c:8", **{"for": "WX-7"}), "c:8")
    assert not asks.own(said("b:80"), "b:8") and not asks.own(said("c:9", base="c:9"), "board:WX-9#consent_ask")
    assert not asks.own(said("b:8"), None)
    row = lambda **data: Row("board:WX-22/asks/x", "ask", "open", mins(8), mins(8), data=data)
    assert asks.raised_by(row(event="b:8#ship:wx/api:ship", base="b:8")) == "b:8"     # the word it was raised under
    assert asks.raised_by(row(event="board:WX-9#consent_ask")) == "board:WX-9#consent_ask"   # raised by no word


def test_an_open_ask_row_without_its_right_or_time_is_passed_by_and_the_rest_close(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    led.put(Row("ask:WX-1/1", "ask", "open", mins(1), mins(1), refs=["board:WX-1"],
                data={"who": [ANN], "rule": "classes.C.start"}))
    assert watch._unanswered(led) == set()
    row = asks.opened(ask_on("WX-1", "release"), Event("board", "x", mins(2), "WX-1", asks.ASKER, id="x:2"),
                      "classes.D.start", "c-ask", mins(2), led)
    word(led, "WX-1", 3, "c:3", "release")
    assert watch._unanswered(led) == {"WX-1"}
    assert watch._close("WX-1", pol, led) == 1 and led.get(row.id).state == "answered"
    assert led.get("ask:WX-1/1").state == "open"
    bare = Row("ask:WX-1/2", "ask", "open", mins(1), mins(1), refs=["board:WX-1"],
               data={"who": [ANN], "rule": gate.CONSENT_RULE, "change": "wexby/api#4"})
    assert watch._held(bare, pol, led) is False         # the merge check's readers pass it by too
