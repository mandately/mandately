"""STK-5443: whose an ask is comes from the rules in every reader that decides a person: its row's `to`, the one person
people.yml `ask_to` gave it to (core.asks `to`), when it has one, else `who` (core.asks `whom`). `who` keeps one
meaning: who may answer (core.asks `may_reply`, `_may`), so an owner may still answer an ask given to someone else.

STK-5412 and STK-5389 were looks given to one person (`to`) with the owner also in `who`, because the owner filed or
released work above them (core.asks `whose`); the Inbox, Needs you and the `needs_you` mark read `who`, so both stood on
the owner's Needs you as well. Here the same shape: a `release` ask on test_ask_issues.py's WX-1 that people.yml gives
to Bo, `who` Ann (the owner) and Bo, through `watch.run_once` on its board in memory."""
from __future__ import annotations

from types import SimpleNamespace

from mandately.cli import inbox as inbox_cli
from mandately.core import asks, inboxes, issues, needs_you, overview_reads, reactions, tools, watch
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_ask_issues import Filing, a_pass, rules, started
from test_intake import ANN, BO, ev, mins

TO_BO = f"ask_to: {{release: {BO}}}\n"


def given_to_bo(tmp_path):
    """WX-1 waits for a `release`; its ask is given to Bo (`to`), and Ann and Bo may answer it (`who`)."""
    pol, board, led = rules(tmp_path, TO_BO), Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (row,) = led.rows(kind="ask")
    assert (row.data["to"], row.data["who"], row.data["child"]) == (BO, [ANN, BO], "WX-30")
    return pol, board, led, row


def test_an_ask_given_to_one_person_stands_on_their_inbox_needs_you_and_mark_alone(tmp_path):
    pol, board, led, row = given_to_bo(tmp_path)
    assert asks.whom(row.data) == [BO]
    assert [n["id"] for n in needs_you.asked(pol, led, BO, set())[0]] == [row.id]
    assert needs_you.asked(pol, led, ANN, set()) == ([], [])
    assert led.get(row.id).data[needs_you.FIELD] == {BO: ["ask"]}           # the mark the pass wrote names Bo alone
    assert [i["id"] for i in inbox_cli.ask_items(pol, led, BO, mins(3), set(), None)[0]] == [row.id]
    assert inbox_cli.ask_items(pol, led, ANN, mins(3), set(), None)[0] == []
    assert {"WX-1", "WX-30"} <= inboxes.asked(pol, led, BO) and "WX-1" not in inboxes.asked(pol, led, ANN)
    ctx = tools.Context(policy=pol, board=board, ledger=led, now=mins(3))
    assert [a["issue"] for a in tools._inbox(ctx, {"person": BO}).data["asks"]] == ["WX-1"]
    assert tools._inbox(ctx, {"person": ANN}).data["asks"] == []
    assert issues._ask(row, pol)["who"] == [BO]                             # the issue page: it asks Bo
    assert issues._ask(row, pol)["may"] == [ANN, BO]                        # and either may answer it there


def test_the_owner_not_given_the_ask_may_still_answer_it(tmp_path):
    pol, board, led, row = given_to_bo(tmp_path)
    assert asks.may_reply(pol, row, ANN) and asks._may(pol, row, ANN)
    board.held.append(ev("issue.comment", 4, "WX-1", "a9", Actor(ANN, "Ann", "person"), text="release"))
    a_pass(pol, led, board, 5)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["by"]) == ("answered", ANN)


def test_an_ask_without_to_stands_for_everyone_who_may_answer_it(tmp_path):
    # kept on the stack's Inbox (lifecycle.yml `asks.reach`): given to nobody yet, so it is everyone's in `who`
    pol, board, led = rules(tmp_path, lifecycle="  quiet: [release]\n"), Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (row,) = led.rows(kind="ask")
    assert row.data.get("to") is None and asks.whom(row.data) == row.data["who"] == [ANN, BO]
    for person in (ANN, BO):
        assert [n["id"] for n in needs_you.asked(pol, led, person, set())[0]] == [row.id]
    assert led.get(row.id).data[needs_you.FIELD] == {ANN: ["ask"], BO: ["ask"]}


def test_a_reminder_a_post_again_and_a_reread_name_the_person_it_was_given_to_alone(tmp_path):
    pol, board, led, row = given_to_bo(tmp_path)
    fact = reactions.Fact(row=row, work=row, event="e1", at=None)
    assert reactions._asked(fact, SimpleNamespace(ledger=led, policy=pol, board=board)).who == BO
    # the board did not take it again (core.watch `_retry`), and the rules no longer route it: it is still Bo's
    row.state, row.data["text"] = "unposted", asks.from_row(row).text()
    led.put(row)
    again = Filing(started())
    watch._retry(row, again, rules(tmp_path / "plain"), led, mins(4), watch.PassResult())
    assert [f["assignee"] for f in again.filed] == [BO]
    # kept on the page, then read against `asks.reach` again and posted (core.watch `_reread`): Bo's too
    row = led.get(row.id)
    row.data["quiet"], again = True, Filing(started())
    led.put(row)
    watch._reread(row, again, rules(tmp_path / "reread"), led, mins(5), watch.PassResult())
    assert [f["assignee"] for f in again.filed] == [BO]


def test_a_go_ask_given_to_one_person_counts_on_their_overview_alone(tmp_path):
    pol, _, led, row = given_to_bo(tmp_path)
    row.data["needs"] = "go"
    led.put(row)
    assert overview_reads.go_asks(led, BO) == [row.id] and overview_reads.go_asks(led, ANN) == []


def test_an_ask_to_a_role_is_nobodys():
    assert asks.whom({"to": "a-claude", "to_role": "Conductor", "who": []}) == []
    assert asks.whom({"to": None, "who": [ANN, BO]}) == [ANN, BO] and asks.whom({"to": BO, "who": [ANN, BO]}) == [BO]
