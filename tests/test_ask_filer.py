"""STK-3685: people.yml `ask_to` takes `filer` besides a person: the person who filed the root issue of the ask's
lineage, or who released it when an agent filed it (STK-5012), when they hold the ask's right (and `asks`, where
people.yml lists that role); else the next key (`*`), then the owner. The owner, 2026-11-16: "owner of the issue should
be doing the visual checks".

Ported from the control plane's tools/people.py `route` (:116-122: the requester when a person holding both the right
and `asks`, else the owner) and `requester` (:146-160: the root issue's creator, a person, never an agent). Here the
root is the lineage's topmost row on the ledger (core.engine `lineage`), not the board's `parent_issue_id`.

Through the `ask` tool on test_mcp.py's WX-7 under WX-6 (core.tools), through the watch's delivery on
test_ask_issues.py's board (core.watch `_deliver`), and the people.yml load (core.policy `_ask_to`)."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.core import asks, policy, selection, watch
from mandately.core.ledger import SQLiteLedger, Transition
from test_ask_issues import Filing, a_pass
from test_ask_issues import rules as issue_rules
from test_intake import AGENT, ANN as WX_ANN, BO, ev, filed
from test_mcp import ANN, DEV, GOOD_ASK, TEST_ASK, T0, asked_on_family, family
from test_mcp import rules as mcp_rules

FILER_FIRST = f"ask_to: {{accept: filer, '*': {ANN}}}\n"


def ledger_of(pol, filer: str, releaser: str) -> SQLiteLedger:
    """The watch's ledger of WX-7 under WX-6, which `filer` filed and `releaser` released (test_mcp `family`)."""
    led = SQLiteLedger()
    watch.run_once(pol, led, family(filer, releaser=releaser)[0], start=T0 - timedelta(minutes=5),
                   now=T0 + timedelta(minutes=60))
    return led


def test_a_test_ask_goes_to_who_filed_the_root_issue_when_they_hold_accept(tmp_path):
    # STK-3239's shape: Dev filed WX-6, Ann (the owner) released it, the agent works WX-7 under it, both hold `accept`
    pol = mcp_rules(tmp_path, f"  accept: [{ANN}, {DEV}]\n{FILER_FIRST}")
    led = ledger_of(pol, "u-dev", "u-ann")
    assert asks.whose("WX-7", "test", pol, led) == [ANN, DEV] and asks.filer("WX-7", pol, led) == DEV
    out, posted = asked_on_family(pol, "u-dev", TEST_ASK, releaser="u-ann")
    assert out["who"] == [DEV] and out["assignee"] == "u-dev" and posted.startswith("ASK (test):")
    # without `filer` the same ask goes to `*`, the owner
    pol = mcp_rules(tmp_path / "plain", f"  accept: [{ANN}, {DEV}]\nask_to: {{'*': {ANN}}}\n")
    out, _ = asked_on_family(pol, "u-dev", TEST_ASK, releaser="u-ann")
    assert out["who"] == [ANN] and out["assignee"] == "u-ann"


def test_a_root_issue_an_agent_filed_has_the_person_who_released_it_as_its_filer(tmp_path):
    """STK-5012, K14, STK-4157's shape: the Conductor filed the root from a person's `release`, so its look went to the
    owner past `accept: filer`. The filer of a root an agent filed is the person whose `release` released it."""
    pol = mcp_rules(tmp_path, f"  accept: [{ANN}, {DEV}]\n{FILER_FIRST}")
    led = ledger_of(pol, "a-claude", "u-dev")
    assert asks.filer("WX-7", pol, led) == DEV
    assert asks.to(pol, "test", [ANN, DEV], asks.filer("WX-7", pol, led)) == DEV
    out, posted = asked_on_family(pol, "a-claude", TEST_ASK, releaser="u-dev")
    assert out["who"] == [DEV] and out["assignee"] == "u-dev" and posted.startswith("ASK (test):")
    assert asks.filer("WX-99", pol, led) is None and asks.filer("WX-7", pol, None) is None    # nothing to read


def test_a_root_an_agent_filed_and_released_by_delegation_has_no_filer_and_its_ask_goes_to_the_star_row(tmp_path):
    """Released by delegation (the Reviewer's agree, core.delegation), no person released it: the owner is asked, as
    before. An agent's own `release` is no person's either."""
    pol = mcp_rules(tmp_path, f"  accept: [{ANN}, {DEV}]\n{FILER_FIRST}")
    led = ledger_of(pol, "a-claude", "a-claude")
    assert asks.filer("WX-7", pol, led) is None
    led = ledger_of(pol, "a-claude", "u-dev")
    led.record(Transition("board:WX-6", T0 + timedelta(seconds=30), "filed", "reviewer", "agent", from_state="filed",
                          event="delegated", verdict="proceed", rule=selection.RELEASES[1], reason="Released."))
    assert asks.filer("WX-7", pol, led) is None
    assert asks.to(pol, "test", [ANN, DEV], asks.filer("WX-7", pol, led)) == ANN


@pytest.mark.parametrize("roles, person", [
    (f"  accept: [{ANN}]\n", ANN),                                  # Dev filed it but cannot accept
    (f"  accept: [{ANN}, {DEV}]\n  asks: [{ANN}]\n", ANN),          # the team lists `asks`, and Dev lacks it
    (f"  accept: [{ANN}, {DEV}]\n  asks: [{DEV}]\n", DEV),          # Dev holds both
])
def test_a_filer_without_the_asks_right_or_asks_where_listed_is_passed_over_for_the_star_row(tmp_path, roles, person):
    pol = mcp_rules(tmp_path, roles + FILER_FIRST)
    filer = asks.filer("WX-7", pol, ledger_of(pol, "u-dev", "u-ann"))
    assert filer == DEV and asks.to(pol, "test", [ANN, DEV], filer) == person


def test_a_decide_ask_on_the_same_lineage_still_goes_to_the_owner(tmp_path):
    pol = mcp_rules(tmp_path, f"  accept: [{ANN}, {DEV}]\n  decide: [{ANN}, {DEV}]\n{FILER_FIRST}")
    assert asks.whose("WX-7", "decide", pol, ledger_of(pol, "u-dev", "u-ann")) == [ANN, DEV]
    out, posted = asked_on_family(pol, "u-dev", GOOD_ASK, releaser="u-ann")
    assert out["who"] == [ANN] and out["assignee"] == "u-ann" and posted.startswith("ASK (decide):")


@pytest.mark.parametrize("creator, person", [(BO, BO), (AGENT.id, WX_ANN)])
def test_the_watchs_ask_goes_to_the_filer_of_its_work_and_past_an_agent_to_the_owner(tmp_path, creator, person):
    # WX-1, class C, waits for a `release` that Ann and Bo may give; Bo or an agent filed it (an agent's work that
    # serves no outcome is asked about too, core.checks: to the owner as well)
    pol = issue_rules(tmp_path, "ask_to: {release: filer}\n")
    board, led = Filing([filed("WX-1", 0, "a1", "Ready to release (impact C)", creator=creator),
                         ev("issue.assigned", 1, "WX-1", "a2", assignee=AGENT.id, assignee_type="agent"),
                         ev("issue.status", 2, "WX-1", "a3", AGENT, **{"from": "backlog", "to": "in_progress"})]), \
        SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    assert board.filed and {f["assignee"] for f in board.filed} == {r.data["to"] for r in led.rows(kind="ask")} \
        == {person}


def test_people_yml_takes_filer_and_still_refuses_a_name_it_does_not_hold(tmp_path):
    pol = mcp_rules(tmp_path, f"  accept: [{DEV}]\n{FILER_FIRST}")
    assert pol.ask_to == {"accept": ("filer",), "*": (ANN,)}
    pol = mcp_rules(tmp_path / "list", f"  accept: [{DEV}]\nask_to: {{accept: [answered, filer, {ANN}]}}\n")
    assert pol.ask_to == {"accept": ("answered", "filer", ANN)}
    with pytest.raises(policy.PolicyError, match=r"people.yml: ask_to.accept: cy@wexby.example is no person"):
        mcp_rules(tmp_path / "wrong", "ask_to: {accept: cy@wexby.example}\n")
