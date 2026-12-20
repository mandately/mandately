"""A released request with no plan goes to the agent of the role that may plan, once (STK-3042 B28). Mandately's
dispatch gave agents only plan items and drafts, so a released request nobody had planned reached nobody; the operating team's
control plane gave every released request to its Conductor to plan.

End to end on test_plan_dispatch.py's Multica-shaped board, with WX-1 the control issue as in test_control.py: WX-7 is
class C, in todo, assigned to nobody, and waits for Ann's `release`. The default pack's register has no Conductor, so
its Planner plans; `planning_role` takes the Conductor first where a register has one."""
from __future__ import annotations

from datetime import timedelta

import pytest

from conftest import no_filing
from mandately.core import dispatch, plans, roles, waits, watch
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_plan_dispatch import ITEMS, Board, assigned, connect, planner_call, pol, reg, rules  # noqa: F401

CONTROL = "WX-1"


@pytest.fixture
def board() -> Board:
    b = Board()
    b.file("Control", "Where we steer Mandately.", {}, ("member", "u-ann"), key=CONTROL, status="todo")
    return b


def pass_(pol, reg, b: Board, led: SQLiteLedger, first: bool = False, writes: bool = True) -> watch.PassResult:
    b.tick()
    return watch.run_once(pol, led, connect(b, "mul_mand", writes), start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(minutes=b.clock), roles=reg, control_issue=CONTROL)


def given(led: SQLiteLedger, key: str = "WX-7") -> list:
    return [t for t in led.transitions(f"board:{key}") if t.rule == dispatch.PLAN_RULE]


def request(b: Board, key: str, status: str = "todo", **metadata) -> None:
    b.file(f"Request {key}", "Something to plan.", {"impact": "C", **metadata}, ("member", "u-ann"), key=key,
           status=status)


# --- the done-when -------------------------------------------------------------------------------------------------
def test_a_released_request_with_no_plan_goes_to_the_planner_once_and_its_plan_goes_on_as_before(pol, reg, board):
    b, led = board, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [] and given(led) == []                   # not released: nobody
    b.say("WX-7", "release")
    res = pass_(pol, reg, b, led)
    assert res.assigned == 1 and assigned(b) == [("WX-7", "a-planner", None)]     # todo already: no status move
    (t,) = given(led)
    assert (t.actor, t.verdict, t.reason) == ("mandately", "record", "Gave WX-7 to Planner, as Planner, to plan it: "
                                              "it is released and has no plan. 1 of 1 at once.")
    row = led.get("board:WX-7")
    assert {k: row.data["planning"][k] for k in ("name", "role")} == {"name": "Planner", "role": "Planner"}
    assert "multica-agent:a-planner" in row.data["starts"]          # a run of the Planner is expected there

    assert pass_(pol, reg, b, led).assigned == 0 and len(given(led)) == 1     # once
    b.run("WX-7", "t-plan", "a-planner")                             # its run plans it, through the `plan` tool
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})["isError"]
    pass_(pol, reg, b, led)
    assert led.get("board:WX-7").data.get("plan")
    assert ("a-builder" in [a for _, a, _ in assigned(b)]) and len(given(led)) == 1   # the items go to their agents


def test_a_request_planned_onto_itself_goes_to_its_roles_agent_with_nothing_filed(pol, reg, board):
    """STK-3460, decided "as cp": the control plane let a request be built by its own worker, its plan naming the
    request itself (cp/closing.py:136-141 `planned_onto_itself`; 93% of its plans). Mandately filed an item under every
    request. Here the Planner's plan names WX-7 itself, and dispatch gives WX-7 to the Builder, though the Planner the
    handoff gave it to still holds it on the board."""
    b, led = board, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    assert assigned(b) == [("WX-7", "a-planner", None)]               # to plan it
    b.run("WX-7", "t-plan", "a-planner")
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": [{"key": "WX-7", "role": "Builder"}]})
    assert not r["isError"] and r["structuredContent"]["filed"] == []    # nothing filed
    pass_(pol, reg, b, led)
    assert [(i.key, i.role) for i in plans.items(led.get("board:WX-7"))] == [("WX-7", "Builder")]
    assert assigned(b)[1:] == [("WX-7", "a-builder", None)]
    (t,) = [t for t in led.transitions("board:WX-7") if t.rule == dispatch.RULE]
    assert t.reason == "Gave WX-7 to Builder, as Builder: 1 of 1 at once."
    assert pass_(pol, reg, b, led).assigned == 0                     # once


def test_an_item_after_the_request_itself_waits_for_its_own_land_not_its_close(pol, reg, board):
    """STK-3460 review (a): a plan [WX-7 itself, WX-31 after 1] deadlocked: WX-31 waited for WX-7 to close, and WX-7
    closes only by its items. An `after` naming the request itself waits for its own build's land (core.plans
    `own_landed`, the control plane's own_work)."""
    from mandately.core import engine
    from mandately.core.events import Actor, Event
    b, led = board, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    b.run("WX-7", "t-plan", "a-planner")
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": [{"key": "WX-7", "role": "Builder"},
                                                              {**ITEMS[1], "after": [1]}]})
    assert not r["isError"], r
    (tester,) = r["structuredContent"]["filed"]
    pass_(pol, reg, b, led)
    assert ("WX-7", "a-builder", None) in assigned(b) and tester not in [k for k, _, _ in assigned(b)]
    at = T0 + timedelta(minutes=b.clock + 1)                         # WX-7's own change merges
    data = {"repo": "wexby/api", "number": 41, "title": "WX-7: the form", "issue": "WX-7", "issue_from": "title",
            "author": "agent-claude", "author_type": "agent", "paths": ["src/form.py"]}
    who = Actor("agent-claude", "Claude", "agent")
    engine.apply(Event("git", "pr.opened", at, "wexby/api#41", who, data, id="gh:41:opened"), pol, led)
    engine.apply(Event("git", "pr.merged", at, "wexby/api#41", who, {**data, "sha": "0000041"}, id="gh:41:merged"),
                 pol, led)
    b.tick(2)
    pass_(pol, reg, b, led)
    assert (tester, "a-tester", None) in assigned(b)


def test_a_request_in_backlog_moves_to_todo_with_it(pol, reg, board):
    b, led = board, SQLiteLedger()
    request(b, "WX-8", status="backlog")
    b.say("WX-8", "release")
    pass_(pol, reg, b, led, first=True)
    assert ("WX-8", "a-planner", "todo") in assigned(b)              # an agent's issue in backlog would park



def test_standing_work_a_row_finds_by_creator_and_title_is_planned_and_given_out(rules, reg, board):
    """STK-4390: a fix for a red main the Conductor filed sat 54 hours with nobody on it, as `standing` joined "starts
    without a release" with "has an agent of its own". Work a row finds by who filed it and its title starts without a
    release and goes to plan as released work does; an issue a row names by its key keeps its own agent (an inbox, an
    autopilot) and is never given to plan (core.dispatch `own_agent`)."""
    from mandately.core import policy
    (rules / "classes.yml").write_text((rules / "classes.yml").read_text() + (
        "standing:\n  - {title: '^Main red', creator: 'multica-agent:a-tester', class: C}\n"
        "  - {issue: WX-12, class: E}\n"))
    pol = policy.load(rules)
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Planner 9")                            # a slot for each: neither is held back by one
    b.file("Main red: the lint step fails", "Fix main.", {}, ("agent", "a-tester"), key="WX-40", status="todo")
    b.file("Learnings to write back", "An inbox.", {}, ("member", "u-ann"), key="WX-12", status="todo")
    pass_(pol, reg, b, led, first=True)                             # nobody said `release` on either
    assert assigned(b) == [("WX-40", "a-planner", None)]
    assert len(given(led, "WX-40")) == 1
    assert led.get("board:WX-40").data["route"]["start"] == "standing" and given(led, "WX-12") == []
    b.run("WX-40", "t-plan", "a-planner")
    r = planner_call(pol, reg, b, {"issue": "WX-40", "items": [{"key": "WX-40", "role": "Builder"}]})
    assert not r["isError"], r
    pass_(pol, reg, b, led)
    assert assigned(b)[1:] == [("WX-40", "a-builder", None)]        # its item goes to its role's agent
    pass_(pol, reg, b, led)
    assert given(led, "WX-12") == [] and "WX-12" not in [k for k, _, _ in assigned(b)]


def test_standing_work_a_row_with_own_agent_finds_is_never_given_to_plan(rules, reg, board):
    """STK-4395: a row that finds work by who filed it and its title and says `own_agent: true` gives that work an
    agent of its own, as a row by key does (core.dispatch `own_agent`): it is never given to plan, while the work a row
    without it finds still is (STK-4390)."""
    from mandately.core import policy
    (rules / "classes.yml").write_text((rules / "classes.yml").read_text() + (
        "standing:\n  - {title: '^Weekly report', creator: 'multica-agent:a-tester', class: E, own_agent: true}\n"
        "  - {title: '^Main red', creator: 'multica-agent:a-tester', class: C}\n"))
    pol = policy.load(rules)
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Planner 9")                            # a slot for each: neither is held back by one
    b.file("Weekly report: week 48", "Its agent works it.", {}, ("agent", "a-tester"), key="WX-41", status="todo")
    b.file("Main red: the lint step fails", "Fix main.", {}, ("agent", "a-tester"), key="WX-40", status="todo")
    pass_(pol, reg, b, led, first=True)                             # nobody said `release` on either
    assert led.get("board:WX-41").data["route"]["start"] == "standing"
    assert assigned(b) == [("WX-40", "a-planner", None)] and given(led, "WX-41") == []
    pass_(pol, reg, b, led)
    assert given(led, "WX-41") == [] and "WX-41" not in [k for k, _, _ in assigned(b)]
    assert dispatch.own_agent(led.get("board:WX-41"), pol) and not dispatch.own_agent(led.get("board:WX-40"), pol)

# --- what it never gives -----------------------------------------------------------------------------------------
def test_items_host_work_asks_standing_work_and_the_control_issue_are_never_given_to_plan(rules, reg, board):
    from mandately.core import policy
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text() + (
        "\nhosts:\n  metadata: {host_session: 'true'}\nasks:\n  metadata: {ledger_kind: ask}\n"))
    (rules / "classes.yml").write_text((rules / "classes.yml").read_text() + "standing:\n  - {issue: WX-12, class: E}\n")
    pol = policy.load(rules)
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Planner 9")                            # a slot for every issue below: none is held back
    b.say("WX-7", "release")
    b.run("WX-7", "t-busy", "a-planner")                            # its live run is planning it: not given meanwhile
    pass_(pol, reg, b, led, first=True)                             # Mandately runs: no running plan is adopted
    b.file("Login form", "One build.", {"impact": "C"}, ("member", "u-ann"), key="WX-8", parent="id-WX-7")
    request(b, "WX-9", host_session="true")
    request(b, "WX-10", ledger_kind="ask")
    request(b, "WX-12")
    for key in ("WX-9", "WX-10", "WX-12", CONTROL):
        b.say(key, "release")                                       # on the control issue, a lever word
    pass_(pol, reg, b, led)
    assert assigned(b) == []
    b.run("WX-7", "t-busy", "a-planner", done=True)                  # the run ended with no plan
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert [k for k, _, _ in assigned(b)] == ["WX-7"]               # only the request, once its run ended
    for key in ("WX-8", "WX-9", "WX-10", "WX-12", CONTROL):
        assert given(led, key) == [], key


def test_a_request_assigned_on_the_board_on_hold_or_waiting_is_left_alone(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.say("WX-7", "release")
    b._log("WX-7", ("member", "u-ann"), "assignee_changed", details={"to_id": "u-ann", "to_type": "member"})
    b.issues["WX-7"].update(assignee_type="member", assignee_id="u-ann")     # a person took it on the board
    request(b, "WX-8")
    b.say("WX-8", "release")
    b.say("WX-8", "hold: not yet")
    request(b, "WX-9", waiting_on="2099-01-05, the store's review")       # its mark holds it (STK-3280)
    b.issues["WX-9"]["description"] = "Waits on: 2099-01-05, the store's review.\n\nSomething to plan."
    b.say("WX-9", "release")            # a release answers a park or a person's wait it came after, never a day
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert assigned(b) == [] and not any(given(led, k) for k in ("WX-7", "WX-8", "WX-9"))


# --- the levers, the slots ---------------------------------------------------------------------------------------
def test_hold_and_stop_give_nothing_and_pause_gives_only_expedite_work(pol, reg, board):
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    b, led = board, SQLiteLedger()
    b.say("WX-7", "release")
    b.say(CONTROL, "hold")
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == []
    b.say(CONTROL, "release")                                       # lifts the hold
    b.say(CONTROL, "stop")
    pass_(pol, reg, b, led)
    assert assigned(b) == []
    b.say(CONTROL, "pause")
    request(b, "WX-8", **{"class": "expedite"})
    b.say("WX-8", "release")
    pass_(pol, reg, b, led)
    assert assigned(b) == [("WX-8", "a-planner", None)]             # class C waits; expedite starts while paused
    b.run("WX-8", "t-plan", "a-planner")
    b.run("WX-8", "t-plan", "a-planner", done=True)
    b.say(CONTROL, "resume")
    pass_(pol, reg, b, led)
    assert assigned(b)[-1] == ("WX-7", "a-planner", None)


def test_it_waits_for_the_planners_free_slot_which_a_request_given_to_plan_holds_until_a_run_starts(pol, reg, board):
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    b, led = board, SQLiteLedger()
    b.say("WX-7", "release")
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-7", "a-planner", None)]
    request(b, "WX-8")
    b.say("WX-8", "release")
    pass_(pol, reg, b, led)
    assert len(assigned(b)) == 1                                    # WX-7, given and not started, holds the one slot
    b.run("WX-7", "t-plan", "a-planner")
    pass_(pol, reg, b, led)
    assert len(assigned(b)) == 1                                    # its run holds it now
    b.run("WX-7", "t-plan", "a-planner", done=True)
    pass_(pol, reg, b, led)
    assert assigned(b)[-1] == ("WX-8", "a-planner", None)
    assert pass_(pol, reg, b, led).assigned == 0 and len(given(led, "WX-7")) == 1    # WX-7 went once, plan or not


def test_with_writes_off_nothing_is_given_or_recorded(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.say("WX-7", "release")
    pass_(pol, reg, b, led, writes=False, first=True)
    pass_(pol, reg, b, led, writes=False)
    assert assigned(b) == [] and given(led) == [] and "planning" not in led.get("board:WX-7").data


# --- a start date: read on every pass, and read once from the board where the ledger lacks it (STK-3457) ---------
DAY = "2026-11-18"              # T0 is 16 November, 09:00Z: the day begins 2340 minutes on


def to(b: Board, minute: float) -> None:
    """The board's clock moved on, so the next pass (a minute more) runs at T0 plus `minute`; nothing on it changed."""
    b.tick(minute - 1 - b.clock)


def test_a_released_request_with_a_start_date_goes_to_plan_on_its_day_with_no_new_event(pol, reg, board):
    """cp/intake.py:680 `start_date` parked work until its day, and :657 `dependencies` read the waits of every open
    issue on every pass, so the day ended the park with nothing new on the board. The row holds the board's start
    date, and the plan handoff (lifecycle.yml `reactions.plan`, `request.unplanned`) reads it on every pass."""
    b, led = board, SQLiteLedger()
    b.issues["WX-7"]["start_date"] = DAY
    b.say("WX-7", "release")
    pass_(pol, reg, b, led, first=True)
    to(b, 2339)
    pass_(pol, reg, b, led)                                          # 17 November, 23:59Z
    assert given(led) == [] and assigned(b) == []
    before = {t.event for t in led.transitions("board:WX-7")}
    pass_(pol, reg, b, led)                                          # 18 November, 00:00Z
    assert len(given(led)) == 1 and assigned(b) == [("WX-7", "a-planner", None)]
    assert {t.actor for t in led.transitions("board:WX-7") if t.event not in before} == {"mandately"}   # no event


def test_stk_2438_a_start_date_the_ledger_never_held_is_read_once_and_holds_the_request_until_its_day(pol, reg, board):
    """STK-2438 (start 2026-11-19) and STK-2312 (2026-12-08) were last changed on 2026-11-01, before the board
    connection sent a start date (2026-11-06): their rows held no `start_date`, as 21 of 128 open request rows did on
    2026-11-14, so a start date alone reached the ledger only with a new event (those two wait on a `waiting_on` mark
    that opens with the same day as well, which held them; WX-7 has the start date alone). The control plane read
    every open issue's start date on every pass (cp/intake.py:657-699). The watch reads such a row's issue from the
    board once (Multica's `issue`), records it as the board's event, and the day holds the work until it comes, read
    every pass after."""
    b, led = board, SQLiteLedger()
    b.say("WX-7", "release")
    pass_(pol, reg, b, led, first=True, writes=False)                # the ledger as a watch with writes off filled it
    r = led.get("board:WX-7")
    r.data.pop("start_date")                                         # its events came before the board sent the date
    led.put(r)
    b.issues["WX-7"]["start_date"] = DAY                             # on the board all along: no event says so
    assert waits.held(led.get("board:WX-7"), pol, led, "2026-11-16") is None
    pass_(pol, reg, b, led)
    assert given(led) == [] and assigned(b) == []
    row = led.get("board:WX-7")
    assert row.data["start_date"] == DAY and waits.held(row, pol, led, "2026-11-16") == f"starts on {DAY}"
    (t,) = [t for t in led.transitions("board:WX-7") if t.event.endswith("#read")]
    assert (t.actor, t.event, t.verdict) == ("multica", f"multica:id-WX-7@{b.issues['WX-7']['updated_at']}#read",
                                             "record")
    b.calls.clear()
    to(b, 2339)
    pass_(pol, reg, b, led)                                          # 17 November, 23:59Z: held, and not read again
    assert given(led) == [] and "/api/issues/WX-7" not in b.paths()
    before = {t.event for t in led.transitions("board:WX-7")}
    pass_(pol, reg, b, led)                                          # 18 November, 00:00Z
    assert len(given(led)) == 1 and assigned(b) == [("WX-7", "a-planner", None)]
    assert {t.actor for t in led.transitions("board:WX-7") if t.event not in before} == {"mandately"}   # no event


# --- who plans ---------------------------------------------------------------------------------------------------
def role(name: str, *may: str, agent: str | None = None) -> roles.Role:
    return roles.Role(f"roles/{name.lower()}.md", name, "", tuple(may), "", agent=agent or name)


def test_the_planning_role_is_the_conductor_first_then_a_lead_then_the_drafter():
    planner, chief = role("Planner", "plan", "file"), role("Chief of staff", "plan", "file", "brief")
    lead, conductor = role("Lead", "plan", "dispatch"), role("Conductor", "plan", "brief", "dispatch", "review")
    assert dispatch.planning_role([chief, planner, lead, conductor]).name == "Conductor"
    assert dispatch.planning_role([chief, planner, lead]).name == "Lead"
    assert dispatch.planning_role([chief, planner]).name == "Planner"            # the drafter, as a `draft` finds it
    assert dispatch.planning_role([chief]).name == "Chief of staff"
    assert dispatch.planning_role([role("Conductor", "review"), role("Builder", "build")]) is None
    nobody = roles.Role("roles/conductor.md", "Conductor", "", ("plan",), "", agent=None)
    assert dispatch.planning_role([nobody, planner]).name == "Planner"      # a role no agent acts as plans nothing


# --- an issue under work that plans nothing (STK-3308) ------------------------------------------------------------
def test_an_issue_under_host_work_or_a_done_issue_is_a_request_and_goes_to_plan_as_one(rules, reg, board):
    """WX-13 is filed under host-session work (WX-9) and WX-14 under WX-7 once it is done: nobody plans either parent,
    so each is a request. WX-13 is released with its parent's take, as the control plane released a child of work in
    flight (cp/intake.py:823). WX-14 waits for its own `release`: a done issue's release covers no new sub-issue."""
    from mandately.core import policy
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text() + (
        "\nhosts:\n  metadata: {host_session: 'true'}\n"))
    pol = policy.load(rules)
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Planner 9")
    request(b, "WX-9", host_session="true")
    b.file("Under the host", "Something to plan.", {"impact": "C"}, ("member", "u-ann"), key="WX-13",
           parent="id-WX-9", status="todo")
    b.say("WX-7", "release")
    b.move("WX-7", "done")
    b.file("Under a done one", "Something to plan.", {"impact": "C"}, ("member", "u-ann"), key="WX-14",
           parent="id-WX-7", status="todo")
    pass_(pol, reg, b, led, first=True)
    routes = {k: (r["kind"], r["start"]) for k in ("WX-13", "WX-14") for r in [led.get(f"board:{k}").data["route"]]}
    assert routes == {"WX-13": ("request", "release"), "WX-14": ("request", "release")}
    assert assigned(b) == []                                        # the host work is not taken yet
    b.move("WX-9", "in_progress", by=("member", "u-dev"))           # a host session takes it
    pass_(pol, reg, b, led)
    assert assigned(b) == [("WX-13", "a-planner", None)] and len(given(led, "WX-13")) == 1
    assert given(led, "WX-14") == []                                # its own release is still to come
    b.say("WX-14", "release")
    pass_(pol, reg, b, led)
    assert assigned(b)[-1] == ("WX-14", "a-planner", "todo") and len(given(led, "WX-14")) == 1   # back from backlog,
    # where intake moved it while nobody had released it (STK-4757)


def test_a_plan_on_work_that_plans_nothing_else_makes_its_sub_issues_items(rules, reg, board):
    """The `plan` tool files the items, then posts the plan. Under host-session work an item without the tool's mark
    (a board that keeps no metadata at filing) is read as a request until the plan names it; the plan routes it as an
    item again, so it goes to its role's agent and never to plan."""
    from mandately.core import policy
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text() + (
        "\nhosts:\n  metadata: {host_session: 'true'}\n"))
    pol = policy.load(rules)
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Planner 9")
    request(b, "WX-9", host_session="true")
    b.move("WX-9", "in_progress", by=("member", "u-dev"))           # taken: released for the `plan` tool
    pass_(pol, reg, b, led, first=True)
    b.run("WX-9", "t-host", "a-planner")
    assert not planner_call(pol, reg, b, {"issue": "WX-9", "items": ITEMS}, task="t-host")["isError"]
    for i in b.issues.values():
        i["metadata"].pop("plan", None)
    pass_(pol, reg, b, led)
    keys = [i["key"] for i in led.get("board:WX-9").data["plan"]]
    assert [led.get(f"board:{k}").data["route"]["kind"] for k in keys] == ["item"] * len(ITEMS)
    assert [t.reason.split(",")[0] for t in led.transitions(f"board:{keys[0]}") if t.rule == "intake.routed"] == [
        f"{keys[0]} is a request under WX-9", f"{keys[0]} is an item under WX-9"]
    assert not any(given(led, k) for k in keys) and keys[0] in [k for k, a, _ in assigned(b) if a == "a-builder"]


def test_a_pass_between_the_filings_and_the_plan_gives_no_item_to_plan(rules, reg, board):
    """The `plan` tool files the items, then posts the plan. A pass between the two reads each item under host work as
    a request, released by the take, but gives none to plan while the run that filed it is live on WX-9: the plan
    routes them items and each goes to its role's agent. One its run leaves on no plan goes to plan as a request."""
    from mandately.core import policy
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text() + (
        "\nhosts:\n  metadata: {host_session: 'true'}\n"))
    pol = no_filing(policy.load(rules))                 # not about the filing check
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Planner 9")
    request(b, "WX-9", host_session="true")
    b.move("WX-9", "in_progress", by=("member", "u-dev"))
    pass_(pol, reg, b, led, first=True)
    b.run("WX-9", "t-host", "a-planner")
    real, between = b._write, []

    def plan_after_a_pass(method, parts, data, by):
        if parts[3:4] == ["comments"] and parts[2] == "WX-9" and not between:
            between.append(pass_(pol, reg, b, led))                 # the watch's pass ends before the plan is posted
        return real(method, parts, data, by)
    b._write = plan_after_a_pass
    assert not planner_call(pol, reg, b, {"issue": "WX-9", "items": ITEMS}, task="t-host")["isError"]
    keys = [k for k, i in b.issues.items() if i["parent_issue_id"] == "id-WX-9"]
    assert len(between) == 1 and len(keys) == len(ITEMS)
    assert [led.get(f"board:{k}").data["route"][f] for k in keys for f in ("kind", "start")] == \
        ["item", "parent"] * len(ITEMS)                             # the tool's mark: items from their filing
    assert assigned(b) == [] and not any(given(led, k) for k in keys)
    pass_(pol, reg, b, led)
    assert [led.get(f"board:{k}").data["route"]["kind"] for k in keys] == ["item"] * len(ITEMS)
    assert keys[0] in [k for k, a, _ in assigned(b) if a == "a-builder"] and not any(given(led, k) for k in keys)

    b.file("Filed by hand", "Something else.", {"impact": "C"}, ("agent", "a-planner"), key="WX-40",
           parent="id-WX-9", status="todo")
    pass_(pol, reg, b, led)
    assert given(led, "WX-40") == []                                # its run on WX-9 may still plan it
    b.run("WX-9", "t-host", "a-planner", done=True)
    pass_(pol, reg, b, led)
    assert len(given(led, "WX-40")) == 1                            # left on no plan: a request, planned as one


def test_stk_3369_a_pass_before_the_planning_run_is_read_gives_no_item_to_plan(rules, reg, board):
    """STK-3368 and STK-3369: `_filing` holds a just-filed item back from planning only while the run that filed it is
    on the ledger. A pass that read the items before that run (the board's runs are read after its issues) gave each
    to the planning role as a request, and the assignment stuck once the plan routed them items. The `plan` tool marks
    each item it files (metadata `plan`, the request's key), which routes it an item from its filing, whatever the
    watch has read of the run and the plan."""
    from mandately.core import policy
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text() + (
        "\nhosts:\n  metadata: {host_session: 'true'}\n"))
    pol = policy.load(rules)
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Planner 9")
    request(b, "WX-9", host_session="true")
    b.move("WX-9", "in_progress", by=("member", "u-dev"))
    pass_(pol, reg, b, led, first=True)
    b.run("WX-9", "t-host", "a-planner")
    real, between = b._write, []

    def plan_after_a_pass(method, parts, data, by):
        if parts[3:4] == ["comments"] and parts[2] == "WX-9" and not between:
            runs, b.runs["WX-9"] = b.runs["WX-9"], []               # the watch has not read the planning run yet
            between.append(pass_(pol, reg, b, led))
            b.runs["WX-9"] = runs
        return real(method, parts, data, by)
    b._write = plan_after_a_pass
    assert not planner_call(pol, reg, b, {"issue": "WX-9", "items": ITEMS}, task="t-host")["isError"]
    keys = [k for k, i in b.issues.items() if i["parent_issue_id"] == "id-WX-9"]
    assert len(between) == 1 and len(keys) == len(ITEMS)
    assert not any(r.data.get("request") == "WX-9" for r in led.rows(kind="run"))      # the run was not read
    assert [b.issues[k]["metadata"]["plan"] for k in keys] == ["WX-9"] * len(ITEMS)
    assert [led.get(f"board:{k}").data["route"]["kind"] for k in keys] == ["item"] * len(ITEMS)
    assert assigned(b) == [] and not any(given(led, k) for k in keys)
    pass_(pol, reg, b, led)
    assert keys[0] in [k for k, a, _ in assigned(b) if a == "a-builder"]
    assert not any(a == "a-planner" for _, a, _ in assigned(b)) and not any(given(led, k) for k in keys)


# --- the plan tool's refusals (lifecycle.yml `plans.refuses`, STK-3449) ----------------------------------------------
def planned_call(pol, reg, b, key="WX-7", task="t-plan") -> dict:
    return planner_call(pol, reg, b, {"issue": key, "items": ITEMS}, task=task)


def said(result: dict) -> str:
    return result["content"][0]["text"]


def test_stk_3326_no_plan_is_filed_on_closed_work(pol, reg, board):
    """STK-3326 closed at 13:37:48Z on 2026-11-13, and the Conductor's plan of 13:38:02Z filed STK-3435 and STK-3436
    under it: items of closed work, which nothing gave out for 1 h 40. The control plane refused a plan on a closed
    row (its cp/request.py:408 `not_plannable`: "is closed: a plan starts nothing on it")."""
    b = board
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    b.move("WX-7", "done")
    r = planned_call(pol, reg, b)
    assert r["isError"] and said(r) == ("Refused, nothing filed: WX-7 is closed (`done`), and a plan starts nothing on "
                                        "closed work. If more of it is to be done, ask a person to reopen it, then "
                                        "plan it.")
    assert [k for k, i in b.issues.items() if i["parent_issue_id"] == "id-WX-7"] == []
    b.move("WX-7", "in_progress")                                   # Ann reopens it: the same call files the plan
    assert not planned_call(pol, reg, b)["isError"]


def test_no_plan_is_filed_under_parked_work_or_beside_another_agents_live_run(pol, reg, board, rules):
    b = board
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    b.issues["WX-7"]["metadata"]["parked"] = "until the design is agreed"
    b.say("WX-7", "Parked for now.")                                # an event that carries the mark
    r = planned_call(pol, reg, b)
    assert r["isError"] and said(r) == ("Refused, nothing filed: WX-7 is parked, and nothing under parked work "
                                        "starts. Plan it once a person unparks it.")
    b.issues["WX-7"]["metadata"].pop("parked")
    b.say("WX-7", "Unparked.")
    b.run("WX-7", "t-build", "a-builder")                           # the Builder's run is live on it
    r = planned_call(pol, reg, b)
    assert r["isError"] and said(r) == ("Refused, nothing filed: a run of multica-agent:a-builder is live on WX-7, and "
                                        "a plan is for work no other run is live on. Plan it once that run has ended.")
    b.run("WX-7", "t-build", "a-builder", done=True)
    assert not planned_call(pol, reg, b)["isError"]                 # its own run never refuses it

    from mandately.core import policy                              # a team that takes the names out is refused nothing
    text = (rules / "lifecycle.yml").read_text()
    assert "  refuses: [closed, parked, run]\n" in text
    (rules / "lifecycle.yml").write_text(text.replace("  refuses: [closed, parked, run]\n", "  refuses: []\n"))
    off = policy.load(rules)
    assert off.plan_refuses == ()
    with pytest.raises(policy.PolicyError, match="`plans` takes `refuses`, a list of closed, parked, run"):
        (rules / "lifecycle.yml").write_text(text.replace("refuses: [closed, parked, run]", "refuses: [weekends]"))
        policy.load(rules)


# --- a dispatch write never revives closed work (STK-3449) ----------------------------------------------------------
def test_stk_3465_an_item_cancelled_between_the_read_and_the_write_is_given_to_nobody(pol, reg, board):
    """STK-3465: dispatch decided at 16:32:02Z on 2026-11-13, the Conductor cancelled the item at 16:32:34Z, and at
    16:32:36Z Mandately's write moved it `cancelled -> todo` and gave it to the Lander, who ran on cancelled work. The
    board is read right before the write, and an issue done or cancelled there is given to nobody."""
    b, led = board, SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    assert not planned_call(pol, reg, b)["isError"]
    b.run("WX-7", "t-plan", "a-planner", done=True)
    first = next(k for k, i in b.issues.items() if i["parent_issue_id"] == "id-WX-7")
    b.issues[first]["status"] = "cancelled"                         # on the board, after the watch's read of it
    pass_(pol, reg, b, led, first=True)
    assert first not in [k for k, _, _ in assigned(b)] and b.issues[first]["status"] == "cancelled"
    assert b.issues[first]["assignee_id"] is None
    assert not any(t.rule == dispatch.RULE for t in led.transitions(f"board:{first}"))
    assert connect(b, "mul_mand").assign(first, "multica-agent:a-builder") is False
    other = [k for k, i in b.issues.items() if i["parent_issue_id"] == "id-WX-7" and k != first]
    assert any(k in other for k, _, _ in assigned(b))               # the rest of the plan goes on


# --- an item left under closed work keeps its release (STK-3449) ----------------------------------------------------
def test_stk_3435_an_item_left_under_closed_work_keeps_the_release_it_had_and_goes_to_plan(pol, reg, board):
    """STK-3435 and STK-3436 were released with STK-3326 (classes.yml `released_with_parent`: the nearest release in
    the lineage decides, the control plane's release at filing, cp/intake.py:823). An item left open when its request
    closes becomes a request of its own and keeps that release: it goes to plan in the same pass, with no release
    word, no release ask and no proposal for one. One filed under work that is closed already waits for its own
    release, as the control plane's did, and is released with the parent again once a person reopens it."""
    from mandately.core import intake, selection
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Planner 9")
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    assert not planned_call(pol, reg, b)["isError"]
    b.run("WX-7", "t-plan", "a-planner", done=True)
    pass_(pol, reg, b, led, first=True)
    keys = [i["key"] for i in led.get("board:WX-7").data["plan"]]
    waiting = [k for k in keys if k not in [a for a, _, _ in assigned(b)]]      # the Builder's second item: no slot
    assert len(waiting) == 1 and led.get(f"board:{waiting[0]}").data["route"] == {
        **led.get(f"board:{waiting[0]}").data["route"], "kind": "item", "start": "parent"}
    b.move("WX-7", "done")                                           # Ann closes the request with work open under it
    pass_(pol, reg, b, led)
    for k in keys:
        row = led.get(f"board:{k}")
        assert (row.data["route"]["kind"], row.data["route"]["start"]) == ("request", "parent")
        assert intake.released(row, pol, led)
        rules_ = {t.rule for t in led.transitions(row.id)}
        assert "command.release" not in rules_ and not any(r.startswith(selection.RULE) for r in rules_)
        assert not any(r.kind == "ask" and f"board:{k}" in r.refs for r in led.rows(kind="ask"))
    assert len(given(led, waiting[0])) == 1                          # to plan, as a request, in the pass of the close
    assert [k for k in keys if k != waiting[0] and given(led, k)] == []         # the ones an agent holds stay with it

    b.file("Filed late", "Something more.", {"impact": "C"}, ("member", "u-ann"), key="WX-60", parent="id-WX-7",
           status="todo")                                            # under work that is closed already
    pass_(pol, reg, b, led)
    late = led.get("board:WX-60")
    assert (late.data["route"]["kind"], late.data["route"]["start"]) == ("request", "release")
    assert not intake.released(late, pol, led) and given(led, "WX-60") == []
    b.move("WX-7", "in_progress")                                    # Ann reopens the request
    pass_(pol, reg, b, led)
    late = led.get("board:WX-60")
    assert (late.data["route"]["kind"], late.data["route"]["start"]) == ("item", "parent")
    assert intake.released(late, pol, led)
    assert led.get(f"board:{waiting[0]}").data["route"]["kind"] == "request"    # it went to plan: it stays its own
