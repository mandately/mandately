"""The expedite ask (STK-3042 B45): a request filed as expedite gets one ask for a `release` at once, as selection.yml's
`expedite_ask` rows say, instead of waiting for someone to look. Before, the rows were only compared with what another
system posted. Through `watch.run_once` on test_delegation.py's board in memory, on the default pack with the rows
written here."""
from __future__ import annotations

import yaml

from mandately.core import selection
from mandately.core.ledger import SQLiteLedger
from test_delegation import ANN, BO, Board, rules, rules_on, run

EXPEDITE = yaml.safe_load("""
expedite_ask:
  - {when: ["not backlog"], then: skip, why: "B8: not in backlog"}
  - {when: [sub_issue], then: skip, why: "B8: a sub-issue"}
  - {when: [release_asked], then: skip, why: "B8: asked already"}
  - {when: ["not metadata.ledger_kind"], then: skip, why: "B8: not filed ready"}
  - {when: [mark.parked], then: skip, why: "B8: not filed ready"}
  - {when: [mark.waits_on], then: skip, why: "B8: not filed ready"}
  - {when: ["not metadata.recommended_class is expedite"], then: skip, why: "B8: not filed as expedite"}
  - {when: [released], then: skip, why: "B8: released already"}
  - {when: [held], then: skip, why: "B8: held"}
  - {when: [person_assigned], then: skip, why: "B8: a person holds it"}
  - {when: ["metadata.ledger_kind in [ship, ask, accept]"], then: skip, why: "B8: a task for a person"}
  - {when: [metadata.ship], then: skip, why: "B8: a task for a person"}
  - {when: [], then: ask, why: "B8: ask the owner at once"}
""")["expedite_ask"]


def pol_with(tmp_path, rows=EXPEDITE):
    pol = rules(tmp_path, delegated_release=None)
    pol.selection["expedite_ask"] = rows
    return pol


def asks_on(board, ref: str) -> list[str]:
    return [text for r, text, _ in board.posted if r == ref and text.startswith("ASK (release)")]


def test_a_request_filed_as_expedite_is_asked_about_at_once_and_once(tmp_path):
    pol, b, led = pol_with(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0, "C", metadata={"recommended_class": "expedite"})
    run(pol, led, b, 1, first=True)
    (text,) = asks_on(b, "WX-1")
    assert text.startswith("ASK (release): WX-1 is filed with a recommended class of expedite: Work WX-1.\n")
    assert "B8: ask the owner at once" in text and [m for r, _, m in b.posted if r == "WX-1"] == [[ANN]]
    assert selection.ASKED in rules_on(led, "WX-1")
    run(pol, led, b, 2)
    assert len(asks_on(b, "WX-1")) == 1                      # asked once


def test_only_what_the_rows_ask_about_is_asked(tmp_path):
    pol, b = pol_with(tmp_path), Board()
    led = SQLiteLedger()
    b.file("WX-2", 0, "C")                                                       # not filed as expedite
    b.file("WX-3", 0, "C", metadata={"recommended_class": "expedite"}, parent="WX-2")       # a sub-issue
    b.file("WX-4", 0, "C", metadata={"recommended_class": "expedite", "ledger_kind": None})  # not routed
    b.file("WX-5", 0, "C", metadata={"recommended_class": "expedite"}, assignee=BO, assignee_type="member")
    run(pol, led, b, 1, first=True)
    assert [r for r, text, _ in b.posted if text.startswith("ASK (release)")] == []


def test_rows_that_never_ask_ask_nothing(tmp_path):
    led = SQLiteLedger()
    b = Board()
    b.file("WX-1", 0, "C", metadata={"recommended_class": "expedite"})
    pol = pol_with(tmp_path, [{"when": [], "then": "skip", "why": "never"}])
    run(pol, led, b, 1, first=True)
    assert asks_on(b, "WX-1") == []
