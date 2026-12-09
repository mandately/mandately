"""STK-4147: an agent's ask reaches the one person people.yml `ask_to` names for its right, or for `*`, even when the
lineage's filers and releasers who hold the right do not include them. On STK-3237 (2026-11-24) the team's rules had
`ask_to: {accept: filer, "*": <the owner>}` and `roles.decide: [<a releaser>]`; the releaser filed and released the
request, so `whose` gave the releaser alone, `to` skipped `*` because the owner was not among them, and both of the
Conductor's `decide` asks (STK-4142, STK-4145) went to the releaser.

Ported from the control plane's tools/people.py `route` (:116-122): an ask goes to the requester only when they hold
both the right and `asks`, else to the owner; nothing there narrows the owner away. Here `ask_to` names that person.

Through the `ask` tool on test_mcp.py's WX-7 under WX-6 (core.tools), and core.asks `whose` and `to`."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.core import asks, policy, watch
from mandately.core.ledger import Row, SQLiteLedger
from test_mcp import ANN, DEV, GOOD_ASK, TEST_ASK, T0, asked_on_family, family
from test_mcp import rules as mcp_rules


def ledger_of(pol, filer: str, releaser: str) -> SQLiteLedger:
    led = SQLiteLedger()
    watch.run_once(pol, led, family(filer, releaser=releaser)[0], start=T0 - timedelta(minutes=5),
                   now=T0 + timedelta(minutes=60))
    return led


def test_a_decide_ask_on_work_the_releaser_filed_and_released_reaches_the_owner_star_names(tmp_path):
    # STK-3237's shape: Dev holds `decide` and filed and released WX-6; `*` names Ann, the owner
    pol = mcp_rules(tmp_path, f"  decide: [{DEV}]\n  accept: [{DEV}]\nask_to: {{accept: filer, '*': {ANN}}}\n")
    led = ledger_of(pol, "u-dev", "u-dev")
    assert asks.whose("WX-7", "decide", pol, led) == [ANN, DEV]     # Dev still may answer it
    assert asks.to(pol, "decide", asks.whose("WX-7", "decide", pol, led), asks.filer("WX-7", pol, led)) == ANN
    out, posted = asked_on_family(pol, "u-dev", GOOD_ASK)
    assert out["who"] == [ANN] and out["assignee"] == "u-ann" and posted.startswith("ASK (decide):")
    # the `accept` row still names the filer, who holds it
    out, _ = asked_on_family(pol, "u-dev", TEST_ASK)
    assert out["who"] == [DEV] and out["assignee"] == "u-dev"


def test_without_ask_to_the_lineage_still_decides(tmp_path):
    pol = mcp_rules(tmp_path, f"  decide: [{DEV}]\n")
    assert asks.whose("WX-7", "decide", pol, ledger_of(pol, "u-dev", "u-dev")) == [DEV]
    out, _ = asked_on_family(pol, "u-dev", GOOD_ASK)
    assert out["who"] == [DEV]


# --- a re-look goes to who answered the look before it (STK-5012, K14) -------------------------------------------------
def answered_look(led, by: str, n: int = 1, needs: str = "test") -> None:
    """A look on WX-7 that `by` answered: the ask row as core.asks `answered` leaves it."""
    at = T0 + timedelta(minutes=20 + n)
    led.put(Row(id=f"board:WX-7/asks/look-{n}", kind="ask", state="answered", opened=at, updated=at, closed=at,
                outcome="changes", owner=needs, refs=["board:WX-7"],
                data={"needs": needs, "who": [ANN, DEV], "by": by, "word": "changes: the frames", "waiting_since":
                      at.isoformat()}))


def test_a_relook_goes_to_who_answered_the_first_look_and_falls_back_to_the_next_value(tmp_path):
    """STK-4068's shape: the agent's root was released by Ann, so `filer` names her; Dev answered the first look with
    `changes`, and the re-look went to the owner. With `ask_to: {accept: [answered, filer]}` it goes to Dev, while he
    holds `accept`; else the next value decides."""
    rules = f"  accept: [{ANN}, {DEV}]\nask_to: {{accept: [answered, filer], '*': {ANN}}}\n"
    pol = mcp_rules(tmp_path, rules)
    led = ledger_of(pol, "a-claude", "u-ann")
    assert asks.filer("WX-7", pol, led) == ANN and asks.answerer("WX-7", "test", pol, led) is None
    assert asks.person_for(pol, "test", [ANN, DEV], "WX-7", led) == ANN               # the first look: its filer
    answered_look(led, DEV)
    assert asks.answerer("WX-7", "test", pol, led) == DEV
    assert asks.person_for(pol, "test", [ANN, DEV], "WX-7", led) == DEV               # the re-look: who answered
    assert asks.answerer("WX-7", "decide", pol, led) is None                         # another right's ask
    answered_look(led, ANN, n=2)
    assert asks.person_for(pol, "test", [ANN, DEV], "WX-7", led) == ANN               # the latest answer
    pol = mcp_rules(tmp_path / "lost", rules.replace(f"[{ANN}, {DEV}]", f"[{ANN}]"))     # Dev no longer holds it
    led = ledger_of(pol, "a-claude", "u-ann")
    answered_look(led, DEV)
    assert asks.person_for(pol, "test", [ANN, DEV], "WX-7", led) == ANN


@pytest.mark.parametrize("value", ["claude", "[filer, claude]"])
def test_ask_to_refuses_an_agent_in_a_list_as_alone(tmp_path, value):
    with pytest.raises(policy.PolicyError, match=r"people.yml: ask_to.accept: claude is no person"):
        mcp_rules(tmp_path, f"ask_to: {{accept: {value}}}\nagents: [claude]\n")
