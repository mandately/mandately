"""Routing (STK-3006): which agent takes an item, by its role, kind of work, lane and repository, and which seat its
runs use, as routing.yml says (core.routing), read by core.policy and used by core.dispatch and core.engine.

The fixtures are mined from the control plane (control plane b01add45, read 2026-11-09): each case names the
source it routes as. The operating team's pack's routing.yml must route every one of them as the control plane does. The end
to end cases use test_plan_dispatch.py's board, where every item is planned for the Builder."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from conftest import own_roles, private_pack
from mandately.core import dispatch, policy, roles, routing
from mandately.core.ledger import SQLiteLedger
from test_plan_dispatch import ITEMS, ROLE, Board, assigned, pass_, planner_call, rules  # noqa: F401 - a fixture

# --- the fixtures, mined ----------------------------------------------------------------------------------------
# (what the item is: its plan's role, its data on the board, its consent; the agent that takes it, None for none;
# where the control plane says so)
LANE = "control plane cp/tests/test_steps_dispatch.py"
CASES = [
    ("Lander", {"metadata": {"lane": "claude"}}, "Lander",
     f"{LANE}:100 test_each_lane_goes_to_its_agent_and_the_squad_keeps_the_issue"),
    ("Lander", {"metadata": {"lane": "runner"}}, "Runner", f"{LANE}:100, the runner lane"),
    ("Lander", {"metadata": {"lane": "omp"}}, "Scout", f"{LANE}:100 and :747, the omp lane is the Scout's"),
    ("Lander", {"metadata": {"lane": "planner"}}, "Planner", f"{LANE}:100, the planner lane"),
    ("Lander", {"metadata": {"lane": "stack"}}, None,
     f"{LANE}:747 test_lane_of_reads_the_lane_from_the_real_issue_get_shape, and :801 (no-agents-lane)"),
    ("Lander", {"metadata": {"lane": "human"}}, None, f"{LANE}:747, never an agent's"),
    ("Lander", {"metadata": {"lane": "azure"}}, None, f"{LANE}:747 and :801 (retired-lane), STK-1670"),
    ("Lander", {"metadata": {}}, "Lander",
     f"{LANE}:779 test_an_unnamed_child_goes_to_its_board_lanes_agent: no lane goes to the Lander"),
    ("Lander", {"metadata": {"worker": "builder-azure"}}, "Lander", f"{LANE}:753, an old worker mark is no lane"),
    ("Lander", {"title": "Shape: the export", "metadata": {"lane": "claude"}}, "Planner",
     "control plane cp/steps/dispatch.py:243 lane_of, a \"Shape:\" title is the planner lane whatever the Lane says"),
    ("Runner", {"metadata": {"lane": "runner"}}, "Runner", "control plane policy/routing.yml lanes, runner: Runner"),
    ("Runner", {"metadata": {"lane": "Claude"}}, "Lander",
     "control plane cp/steps/dispatch.py:241 lane_of reads the Lane in lower case"),
]
SEATS = [   # (agent's name, its seat; where the control plane says so)
    ("Lander", "build", "control plane tools/tests/test_release_guard.py:887 and policy/pickup.yml seats.build"),
    ("Runner", "build", "control plane policy/pickup.yml seats.build"),
    ("Planner", "build", "control plane policy/pickup.yml seats.build"),
    ("Steward Fable", "build", "control plane policy/pickup.yml seats.build"),
    ("Ops", "ops", "control plane policy/pickup.yml seats.ops"),
    ("Reviewer", "ops", "control plane policy/pickup.yml seats.ops"),
    ("Integrator", "ops", "control plane policy/pickup.yml seats.ops"),
    ("Conductor", "lead", "control plane tools/tests/test_release_guard.py:887, a Claude agent no seat lists"),
    ("Chief of staff", "lead", "control plane cp/runs.py:77 seat_of, a Claude agent no seat lists"),
    ("Scout", None, "control plane tools/release_guard.py:84 NOT_CLAUDE and cp/steps/dispatch.py:786"),
    ("Builder Azure", None, "control plane tools/release_guard.py:84 NOT_CLAUDE"),
    ("Steward", None, "control plane tools/release_guard.py:84 NOT_CLAUDE"),
]


def own_pack() -> tuple[routing.Rules, list[roles.Role]]:
    reg = own_roles()
    return routing.parse((private_pack() / "routing.yml").read_text(), lambda: reg), reg


def taker(rules: routing.Rules, reg: list[roles.Role], role: str, data: dict, consent: dict | None = None):
    """The agent that takes the item, as dispatch chooses it: the first row that matches, else the role's own agent.
    None: no agent."""
    r = routing.route(rules, routing.facts({"title": "An item", **data}, consent or {}, role, rules))
    if r is None:
        return next(x.agent for x in reg if x.name == role)
    return r.agent


@pytest.mark.parametrize("role, data, agent, source", CASES, ids=[c[3].split(" ")[-1][:40] + f"-{i}"
                                                                  for i, c in enumerate(CASES)])
def test_the_private_pack_routes_each_mined_case_as_the_control_plane_does(role, data, agent, source):
    rules, reg = own_pack()
    assert taker(rules, reg, role, data) == agent, source


@pytest.mark.parametrize("name, seat, source", SEATS, ids=[s[0] for s in SEATS])
def test_the_private_pack_gives_each_agent_the_control_planes_seat(name, seat, source):
    rules, _ = own_pack()
    assert rules.seat_of(name) == seat, source


def test_the_private_packs_roles_say_the_seat_routing_yml_gives_them():
    """Each role file's sentence about its seat reads from routing.yml: a changed seat fails here until both agree."""
    rules, reg = own_pack()
    said = 0
    for r in reg:
        text = " ".join(r.description.split())
        m = re.search(r"use the (\w+) seat", text)
        if m:
            assert rules.seat_of(r.agent) == m[1], r.file
            said += 1
        elif "not on a Claude seat" in text:
            assert rules.seat_of(r.agent) is None, r.file
            said += 1
    assert said == 11


# Mandately's own: the control plane routes by lane alone, so these two facts have no case there.
def test_mandately_routes_by_kind_of_work_and_by_repository_too():
    reg = roles.register({f"roles/{n.lower()}.md": ROLE.format(name=n) for n in ("Builder", "Tester", "Mobile")})
    rules = routing.parse("routes:\n  - {kind: defect, agent: Tester}\n  - {repository: acme/app, agent: Mobile}\n"
                          "  - {repository: web, role: Tester, agent: Builder}\n", lambda: reg)
    app = {"description": "scope: acme/app:ios/*\nkeys: none"}
    assert taker(rules, reg, "Builder", {"work_kind": "defect"}, app) == "Tester"      # the first row wins
    assert taker(rules, reg, "Builder", {"work_kind": "feature"}, app) == "Mobile"
    assert taker(rules, reg, "Builder", {}, {"description": "scope: app:ios/*"}) == "Mobile"   # by its short name
    assert taker(rules, reg, "Builder", {}, {"description": "scope: acme/web:src/*"}) == "Builder"
    assert taker(rules, reg, "Tester", {}, {"description": "scope: acme/web:src/*"}) == "Builder"
    assert taker(rules, reg, "Tester", {}, {}) == "Tester"                     # no row: the role's own agent


# --- end to end: dispatch and the run row ---------------------------------------------------------------------------
ROUTES = """\
routes:
  - {lane: tests, agent: Tester}
  - {lane: stack, agent: none}
seats:
  build: [Builder]
other_seat: lead
"""


def test_two_builders_on_different_lanes_get_items_by_the_rule_and_the_run_row_names_the_seat(rules: Path):
    (rules / "routing.yml").write_text(ROUTES)
    pol, reg = policy.load(rules), roles.load(rules)
    assert "routing.yml" in pol.source
    b, led = Board(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    planner_call(pol, reg, b, {"issue": "WX-7", "items": [{**i, "role": "Builder"} for i in ITEMS]})
    for key, lane in (("WX-31", "tests"), ("WX-32", "stack")):     # WX-33 names no lane
        b.issues[key]["metadata"]["lane"] = lane
    res = pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-31", "a-tester", None), ("WX-33", "a-builder", None)]
    assert res.unassigned == ["WX-32: routing.yml routes[1] (lane stack) gives it to no agent"]
    (t,) = [t for t in led.transitions("board:WX-31") if t.rule == dispatch.RULE]
    assert t.reason == "Gave WX-31 to Tester, as Tester, by routing.yml routes[0] (lane tests): 1 of 1 at once."
    assert led.get("board:WX-31").data["dispatched"]["role"] == "Tester"
    (t,) = [t for t in led.transitions("board:WX-33") if t.rule == dispatch.RULE]
    assert t.reason == "Gave WX-33 to Builder, as Builder: 1 of 1 at once."    # no row matches: the role's agent
    assert pass_(pol, reg, b, led).unassigned == res.unassigned               # reported each pass, never given

    b.run("WX-31", "t-1", "a-tester")
    b.run("WX-33", "t-2", "a-builder")
    pass_(pol, reg, b, led)
    assert led.get("board:WX-31/runs/t-1").data["seat"] == "lead"            # no seat lists the Tester
    assert led.get("board:WX-33/runs/t-2").data["seat"] == "build"


def test_without_routing_yml_every_item_goes_to_its_roles_agent_and_a_run_names_no_seat(rules: Path):
    pol, reg = policy.load(rules), roles.load(rules)
    assert pol.routing is None
    b, led = Board(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:2]})
    b.issues["WX-31"]["metadata"]["lane"] = "tests"
    b.issues["WX-32"]["metadata"]["lane"] = "stack"
    res = pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-31", "a-builder", None), ("WX-32", "a-tester", None)] and res.unassigned == []
    b.run("WX-31", "t-1", "a-builder")
    pass_(pol, reg, b, led)
    assert "seat" not in led.get("board:WX-31/runs/t-1").data


def test_the_seat_is_a_name_read_through_the_aliases_and_an_agent_on_no_seat_gets_none():
    rules = routing.parse("seats:\n  build: [Lander]\nother_seat: lead\nno_seat: [Scout]\n")
    assert rules.seat_of("multica-agent:a-1", "lander") == "build"            # its alias names it
    assert (rules.seat_of("Scout"), rules.seat_of("Conductor"), rules.seat_of("")) == (None, "lead", None)
    assert routing.parse("seats:\n  build: [Lander]\n").seat_of("Conductor") is None     # no other_seat: none


# --- mistakes name the file and the key -----------------------------------------------------------------------------
@pytest.mark.parametrize("text, said", [
    ("lanes: {}\n", "routing.yml: `lanes` is not a key here"),
    ("routes:\n  - {agent: Builder}\n", "routing.yml: routes[0].when lists at least one fact, so the row is not every item"),
    ("format: 4\nroutes:\n  - {when: [], then: Builder, why: x}\n",
     "routing.yml: routes[0].when lists at least one fact, so the row is not every item"),
    ("format: 4\nroutes:\n  - {when: [lane], then: Builder, why: x}\n", "routing.yml: routes[0].when[0] is a fact such as lane is runner"),
    ("routes:\n  - {lane: x}\n", "routing.yml: routes[0] takes `when`, `then` (the agent"),
    ("routes:\n  - {lane: x, agent: Builder, seat: build}\n", "routing.yml: routes[0]: `seat` is not a key here"),
    ("routes:\n  - {lane: x, agent: Ghost}\n", "routing.yml: routes[0].then is Ghost, which acts as no role in your "
                                               "register that takes items"),
    ("routes:\n  - {lane: x, agent: Reviewer}\n", "is Reviewer, which acts as no role in your register that takes"),
    ("routes:\n  - {role: Ghost, agent: Builder}\n", "routing.yml: routes[0].when: the role Ghost is no role"),
    ("routes:\n  - {lane: [], agent: Builder}\n", "routing.yml: routes[0] takes `when`, `then` (the agent"),
    ("seats:\n  build: [Builder]\n  ops: [builder]\n", "routing.yml: seats.ops lists builder, which seats.build lists"),
    ("seats:\n  build: [Builder]\nno_seat: [Builder]\n", "routing.yml: no_seat lists builder, which seats.build"),
    ("lane: {metadata: ''}\n", "routing.yml: lane.metadata is the metadata key"),
])
def test_a_mistake_in_routing_yml_names_the_file_and_the_key(rules: Path, text: str, said: str):
    (rules / "routing.yml").write_text(text)
    with pytest.raises(policy.PolicyError) as e:
        policy.load(rules)
    assert said in str(e.value)


def test_routing_yml_changes_the_policys_version(rules: Path):
    before = policy.load(rules).version
    (rules / "routing.yml").write_text(ROUTES)
    assert policy.load(rules).version != before
