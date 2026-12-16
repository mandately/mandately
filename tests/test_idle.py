"""Never idle while there is work (STK-4672, core.idle, core.health `idle_with_work`): an agent with a free slot and no
live run while there is work it could take is a finding, unless what holds the work is something a person set or a
limit, which is named and is no finding. Each pass's admission frees the places in progress held by work that waits on
no agent (the A6 row) and admits the next request, and its dispatch gives out the items; the default pack's
`idle_with_work` row wakes the Conductor on an agent still idle 10 minutes on (STK-5800). The minutes idle with work are
kept by day and agent, the minutes held by each reason apart.

1. 2026-12-02, about 17:00Z: six of six places in progress held while every agent was idle, the holders' work waiting
   on box checks that could never run (STK-4628).
2. Since 19:36Z that day STK-3669 held a place overnight with nothing running (STK-4671).
3. In the week to 2026-12-14, 20 of 23 heals came back within 48 hours: the finding named work `give` that dispatch
   held back for its filing's box check (STK-5305, STK-5538, STK-5540), its first phase (STK-5155) or its request's
   `skip` (STK-5227), so the heal changed nothing and its clear read as a heal that held (STK-5745).

On a made team: the default pack with test_plan_dispatch.py's register (a Planner, a Builder and a Tester, each its own
agent on the board), a board in memory, and the watch's passes. Every name and time here is made up for the test."""
from __future__ import annotations

import dataclasses
import json
from datetime import timedelta

import pytest
import yaml

from fake_http import T0
from mandately.cli import dashboards
from mandately.core import control, dispatch, engine, health, heals, idle, intake, notify, reactions, repeats, selection
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_escalate import DOCTOR, Doctoring, WITH_DOCTOR
from test_escalate import team as escalate_team
from test_heals import CONTROL, issue, moves
from test_heals import ledger as heal_ledger
from test_intake import mins
from test_plan_dispatch import (ADMIT_ROWS, ITEMS, assigned, pass_, planner_call, pol, released, request,  # noqa: F401
                                rules, selecting, slot_moves)
from test_slot_lands import CHANGES, land

BUILDER = "multica-agent:a-builder"
SUBJECT = f"agent:{BUILDER}"
# the admission rows with no A6: a request whose work waits on no agent keeps its place, which nothing frees
NO_A6 = {**ADMIT_ROWS, "admission": [r for r in ADMIT_ROWS["admission"] if r["then"] != "freed"]}


def team(rules, params: dict | None = None, rows: dict = NO_A6, capacity: int = 9):
    """test_plan_dispatch's team, each role's name an alias of its agent, so the register names the agent its runs
    carry; with `params`, a selection.yml of `rows` and those params."""
    people = rules / "people.yml"
    people.write_text(people.read_text() + "aliases:\n  Builder: multica-agent:a-builder\n"
                                           "  Tester: multica-agent:a-tester\n")
    pol, reg = selecting(rules, params, capacity)
    if params is not None:
        sel = yaml.safe_load((rules / "selection.yml").read_text())
        (rules / "selection.yml").write_text(yaml.safe_dump({**sel, **rows, "params": params}, sort_keys=False))
        pol, reg = selecting(rules, None, capacity)
    return pol, reg


def now(b):
    return T0 + timedelta(minutes=b.clock)


def finding(led) -> Row | None:
    return led.get(health.finding_id("idle_with_work", SUBJECT))


def found(pol, reg, led, b) -> list:
    return [f for f in health.check(pol, led, now(b), now(b) - timedelta(hours=24), register=reg)
            if f.kind == "idle_with_work"]


def test_an_idle_agent_with_an_item_to_give_is_a_finding_the_next_passs_dispatch_gives_it_and_no_heal_runs(
        rules, released):
    pol, reg = team(rules, capacity=1)
    b, led = released, heal_ledger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, writes=False, first=True)       # writes off: the plan is kept, nothing is given
    assert assigned(b) == []
    (f,) = found(pol, reg, led, b)
    assert f.units == [SUBJECT] and f.data["agents"][0]["work"] == [{"key": "WX-31", "request": "WX-7",
                                                                    "waits": "give"}]
    assert f.data["facts"][SUBJECT] == {"role": "Builder", "why": "WX-31 can be given now", "slots": []}
    assert finding(led).state == "open"
    pass_(pol, reg, b, led)                                 # this pass's dispatch gives the item; the row waits 10 min
    assert [k for k, _, _ in assigned(b)] == ["WX-31"]
    row = finding(led)
    assert [to for _, to, _ in moves(led, row.id)] == ["open", "resolved"]
    assert [t for t in led.transitions(row.id) if t.rule == heals.HEALING] == [] and found(pol, reg, led, b) == []
    ((_, (spell,)),) = repeats.spells(led, None).items()
    assert spell.out(pol.repeats) == "it cleared on its own after 1 min, under the 30 that count"
    # a heal whose act changed nothing counts as though no heal came (STK-5745)
    nothing = Transition(row.id, spell.seen, "healing", heals.BOT.id, heals.BOT.type, from_state="open",
                         rule=heals.HEALING, data={heals.NOTHING: True})
    real = dataclasses.replace(nothing, data={})
    assert dataclasses.replace(spell, heals=(nothing,)).out(pol.repeats) == \
        "it cleared on its own after 1 min, under the 30 that count"
    assert dataclasses.replace(spell, heals=(nothing, real)).out(pol.repeats) == "a heal cleared it"
    assert dataclasses.replace(spell, heals=(real, nothing)).out(pol.repeats) == \
        "it cleared on its own after 1 min, under the 30 that count"    # the finding outlived the real heal


@pytest.mark.parametrize("rows", [ADMIT_ROWS, NO_A6], ids=["a6", "no-a6"])
def test_a_place_held_by_a_request_whose_work_waits_on_no_agent_is_freed_by_the_passs_admission_never_a_heal(
        rules, released, rows):
    """Each pass's admission frees a place held by work that waits on no agent (the A6 row) and admits the next
    request, and its dispatch gives out the item: no heal does it twice (STK-5800). A team whose rows have no A6 keeps
    the place held, and the agent idle with work is a finding that no heal frees."""
    pol, reg = team(rules, {"wip": 1, "waits_on_no_agent": CHANGES}, rows)
    b, led = released, heal_ledger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    assert slot_moves(led, "WX-7") == ["admit"] and [k for k, _, _ in assigned(b)] == ["WX-31"]
    assert found(pol, reg, led, b) == []                    # WX-7's work is its agent's: the limit holds the second
    assert idle.read(pol, led, now(b), reg)[0].held == {"wip": [f"WX-{int(second[3:]) + 1}"]}
    ref = land(led, b, "WX-31", 61, "box")                  # WX-31 built: its change waits on its box check
    pass_(pol, reg, b, led)
    if rows is ADMIT_ROWS:                                  # the pass frees WX-7, admits the second and gives its item
        assert slot_moves(led, "WX-7") == ["admit", "freed"] and not dispatch.holds_slot(led.get("board:WX-7"), led)
        assert dispatch.holds_slot(led.get(f"board:{second}"), led)
        assert [k for k, _, _ in assigned(b)] == ["WX-31", f"WX-{int(second[3:]) + 1}"]
        assert found(pol, reg, led, b) == [] and finding(led) is None
        return
    assert slot_moves(led, "WX-7") == ["admit"]             # no A6 row: WX-7 keeps its place
    (f,) = found(pol, reg, led, b)
    wait = f"every sub-issue waits: WX-31 (its change waits, no agent's: {ref} on `box`)"
    assert f.data["agents"][0]["slots"] == [{"key": "WX-7", "wait": wait}]
    assert f.data["facts"][SUBJECT]["slots"] == ["WX-7"] and f.data["facts"][SUBJECT]["why"] == (
        f"WX-{int(second[3:]) + 1} waits for a place in progress, and WX-7 holds one while its work waits on no agent "
        f"({wait})")
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit"] and [k for k, _, _ in assigned(b)] == ["WX-31"]
    assert finding(led).state == "open" and [t for t in led.transitions(finding(led).id)
                                             if t.rule == heals.HEALING] == []


# --- idle reads dispatch's own rules (STK-5745) ----------------------------------------------------------------------
def _lacks_its_box_check(monkeypatch, key: str) -> None:
    """The item's filing lacks its own box check, as STK-5305's, STK-5538's and STK-5540's did (core.intake
    `filing`, which dispatch and idle both read): another issue's check covers its scope."""
    real = intake.filing

    def filing(row, policy, ledger):
        return intake.Filing("item", "an item released with its request", missing=("check",),
                             checks=(("WX-5", "shots", "api/src/x.py"),)) if row.id == f"board:{key}" else \
            real(row, policy, ledger)
    monkeypatch.setattr(intake, "filing", filing)


def _routed_to_no_agent(rules, monkeypatch, key: str):
    (rules / "routing.yml").write_text("routes:\n  - {role: Builder, agent: none}\n")
    return selecting(rules, None, 1)


def _skipped(rules, monkeypatch, key: str):
    return team(rules, {"wip": 3}, rows={**NO_A6, "admission": [{"when": [], "then": "skip",
                                                                  "why": "A8: nothing to admit"}]}, capacity=1)


HELD_BACK = {"filing": (lambda rules, monkeypatch, key: _lacks_its_box_check(monkeypatch, key),
                        "it waits until it names its own box check, as the check of WX-5 covers its scope "
                        "(selection.yml `filing`)"),
             "routing": (_routed_to_no_agent, "routing.yml routes[0] (role Builder) gives it to no agent"),
             "admission": (_skipped, "its request WX-7 is not admitted now: A8: nothing to admit (selection.yml "
                                     "`admission`)")}


@pytest.mark.parametrize("why", sorted(HELD_BACK))
def test_an_item_dispatch_holds_back_is_never_named_give_and_once_it_may_go_the_next_pass_gives_it(
        rules, released, monkeypatch, why):
    """STK-5745: in the week to 2026-12-14 the finding named work `give` that dispatch held back, so its heal changed
    nothing: STK-5305, STK-5538 and STK-5540 for the box check their filing lacked, STK-5227 for its request's `skip`.
    Dispatch's reason is on the item's row, and idle names nothing; once nothing holds it, what idle names `give` the
    next pass's dispatch gives."""
    pol, reg = team(rules, capacity=1)
    b, led = released, heal_ledger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    hold, said = HELD_BACK[why]
    pol, reg = hold(rules, monkeypatch, "WX-31") or (pol, reg)
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert assigned(b) == [] and led.get("board:WX-31").data[dispatch.PASSED_OVER]["why"] == said
    assert idle.read(pol, led, now(b), reg) == [] and found(pol, reg, led, b) == [] and finding(led) is None
    monkeypatch.undo()                                      # what held it back is gone: the next pass may give it
    (rules / "routing.yml").unlink(missing_ok=True)
    pol, reg = team(rules, capacity=1) if why != "admission" else team(rules, {"wip": 3}, capacity=1)
    if why == "admission":
        pass_(pol, reg, b, led)                             # this pass admits WX-7 and gives WX-31 at once
    else:
        assert [(i.agent, i.work) for i in idle.read(pol, led, now(b), reg)] == [
            (BUILDER, [{"key": "WX-31", "request": "WX-7", "waits": "give"}])]
        pass_(pol, reg, b, led)
    assert [k for k, _, _ in assigned(b)] == ["WX-31"] and idle.read(pol, led, now(b), reg) == []


# --- what a person set, or a limit: named, never a finding -------------------------------------------------------
def _control(led, rule: str, at) -> None:
    led.put(Row(f"board:{CONTROL}", "request", "todo", T0, T0))
    led.set_mark(control.MARK, CONTROL)
    led.record(Transition(f"board:{CONTROL}", at, "todo", "ann@wexby.example", "person", from_state="todo",
                          event=f"{rule}@{at.isoformat()}", verdict="proceed", rule=rule))


def _hold(led, key: str, at, by: str = "ann@wexby.example", data: dict | None = None) -> None:
    led.record(Transition(f"board:{key}", at, led.get(f"board:{key}").state, by, "person", event=f"hold@{at}",
                          verdict="proceed", rule=engine.HOLD, data=data or {}))


def _park(led, key: str, at) -> None:
    row = led.get(f"board:{key}")
    row.data["metadata"] = {**(row.data.get("metadata") or {}), "parked": "until the copy is in"}
    led.put(row)


def _seat(rules, led, at) -> None:
    (rules / "routing.yml").write_text("seats:\n  build: [Builder]\nother_seat: lead\n")
    led.put(Row("seat:build", "seat", "limited", at, at,
                data={"limit": {"seat": "build", "model": None, "until": (at + timedelta(hours=2)).isoformat()}}))


REASONS = {"hold": lambda rules, led, at: _hold(led, "WX-7", at),
           "pause": lambda rules, led, at: _control(led, control.PAUSE, at),
           "stop": lambda rules, led, at: _control(led, control.STOP, at),
           "seat": _seat,
           "spend": lambda rules, led, at: _hold(led, "WX-7", at, "mandately", {engine.HELD_BY: "appetite"}),
           "park": lambda rules, led, at: _park(led, "WX-31", at)}


@pytest.mark.parametrize("reason", sorted(REASONS))
def test_each_reason_a_person_set_holds_the_work_with_no_finding_and_is_named(rules, released, reason):
    pol, reg = team(rules)
    b, led = released, heal_ledger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, writes=False, first=True)
    assert found(pol, reg, led, b)                          # nothing holds it yet: idle with work
    REASONS[reason](rules, led, now(b))
    pol, reg = selecting(rules, None) if reason == "seat" else (pol, reg)
    assert found(pol, reg, led, b) == []
    (i,) = idle.read(pol, led, now(b), reg)
    assert (i.work, i.held) == ([], {reason: ["WX-31"]})
    for n in (0, 10):                                       # two passes: 10 minutes held by it, and named
        health.keep(pol, led, now(b) + timedelta(minutes=n), register=reg)
    assert idle.minutes(led, now(b).date().isoformat())[BUILDER] == {"role": "Builder", "idle": 0,
                                                                      "held": {reason: 10.0}}
    data = dashboards.health_data(pol, led, now(b) + timedelta(minutes=10), 24, register=reg)
    assert f"Builder 10 minutes by {idle.SAID[reason]}" in dashboards.health_text(data, "ledger.db")


def test_a_request_outside_the_admission_windows_is_held_by_them_and_named(rules, released):
    pol, reg = team(rules, {"wip": 1, "windows": [{"days": ["sat"], "from": "10:00", "to": "11:00"}]})
    b, led = released, heal_ledger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)                     # Monday morning: no window is open, nothing is admitted
    assert slot_moves(led, "WX-7") == ["block"] and assigned(b) == []
    assert found(pol, reg, led, b) == [] and idle.read(pol, led, now(b), reg)[0].held == {"window": ["WX-31"]}


def test_a_full_in_progress_limit_whose_holder_waits_out_its_quiet_time_holds_the_work_and_is_named(rules, released):
    pol, reg = team(rules, {"wip": 1})
    b, led = released, heal_ledger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    b.move("WX-31", "done")                                 # WX-7's one item closes: it waits out its quiet time
    pass_(pol, reg, b, led)
    assert dispatch.holds_slot(led.get("board:WX-7"), led)
    assert selection.lineage_wait("WX-7", now(b), pol, led).startswith("every sub-issue is closed")
    assert found(pol, reg, led, b) == []
    assert idle.read(pol, led, now(b), reg)[0].held == {"quiet": [f"WX-{int(second[3:]) + 1}"]}


def test_nothing_waiting_is_no_finding(rules, released):
    pol, reg = team(rules, capacity=1)
    b, led = released, heal_ledger()
    pass_(pol, reg, b, led, first=True)                     # released, not planned yet: no item waits
    assert idle.read(pol, led, now(b), reg) == [] and found(pol, reg, led, b) == []
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led)                                 # its one item given: nothing left waits
    assert [k for k, _, _ in assigned(b)] == ["WX-31"]
    assert idle.read(pol, led, now(b), reg) == [] and found(pol, reg, led, b) == []
    assert idle.days(led) == [] and dashboards.idle_lines({}) == []


def test_an_agent_the_ledger_cannot_name_is_left_out_until_dispatch_gives_it_work(rules, released):
    """With no alias, no push and nothing given yet, the Builder's runs could not be told apart: nothing is said. Once
    dispatch gave it an item, the id it gave is the agent's."""
    pol, reg = selecting(rules, None, 1)
    b, led = released, heal_ledger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": [ITEMS[0], {**ITEMS[2], "title": "Wire it"}]})
    pass_(pol, reg, b, led, writes=False, first=True)
    assert idle.read(pol, led, now(b), reg) == []
    pass_(pol, reg, b, led)                                 # WX-31 given; WX-32 waits for the Builder's one slot
    assert [k for k, _, _ in assigned(b)] == ["WX-31"] and idle.read(pol, led, now(b), reg) == []
    row = led.get("board:WX-31")                            # it closes, read before a pass gives WX-32 out
    row.state, row.closed = "done", now(b)
    led.put(row)
    assert [(i.agent, i.work) for i in idle.read(pol, led, now(b), reg)] == [
        (BUILDER, [{"key": "WX-32", "request": "WX-7", "waits": "give"}])]


# --- the measure ----------------------------------------------------------------------------------------------------
def test_the_measure_counts_idle_minutes_per_agent_and_day_and_the_minutes_under_a_reason_apart(rules, released):
    pol, reg = team(rules)
    b, led = released, heal_ledger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, writes=False, first=True)       # the pass keeps the findings: idle from here
    day = now(b).date().isoformat()
    for n in (10, 40):                                      # 10 minutes, then 30 more of which a pass adds 15 at most
        health.keep(pol, led, now(b) + timedelta(minutes=n), register=reg)
    assert idle.minutes(led, day)[BUILDER] == {"role": "Builder", "idle": 25.0, "held": {}, "waits": {"give": 25.0}}
    _control(led, control.PAUSE, now(b) + timedelta(minutes=41))
    for n in (45, 50):
        health.keep(pol, led, now(b) + timedelta(minutes=n), register=reg)
    assert idle.minutes(led, day)[BUILDER] == {"role": "Builder", "idle": 25.0, "held": {"pause": 10.0},
                                               "waits": {"give": 25.0}}
    assert dashboards.idle_lines(idle.minutes(led, day)) == [
        "", "Idle with work waiting today (UTC): Builder 25 minutes.",
        "Idle and held by what a person set or a limit today (UTC): Builder 10 minutes by a `pause`."]
    rows = {r["key"]: r for r in dashboards.idle_rows(led)}
    assert {k: (r["period"], r["since"].date().isoformat(), r["value"], r["unit"]) for k, r in rows.items()} == {
        f"idle.{BUILDER}": ("day", day, 25.0, "min"), f"idle.{BUILDER}.pause": ("day", day, 10.0, "min")}
    assert rows[f"idle.{BUILDER}.pause"]["label"] == "Minutes held by a `pause`, Builder"


def test_the_minutes_across_midnight_go_to_each_day():
    led, at = SQLiteLedger(), T0.replace(hour=23, minute=55)
    got = [idle.Idle("agent-b", "Builder", work=[{"key": "WX-1", "request": "WX-1", "waits": "give"}]),
           idle.Idle("agent-t", "Tester", held={"park": ["WX-2"]})]
    idle.record(led, at + timedelta(minutes=10), got, at)
    assert idle.minutes(led, at.date().isoformat()) == {
        "agent-b": {"role": "Builder", "idle": 5.0, "held": {}, "waits": {"give": 5.0}}, "agent-t": {"role": "Tester", "idle": 0,
                                                                            "held": {"park": 5.0}}}
    assert idle.minutes(led, (at + timedelta(days=1)).date().isoformat())["agent-b"]["idle"] == 5.0
    assert idle.days(led) == [at.date().isoformat(), (at + timedelta(days=1)).date().isoformat()]
    seen = led.marks(idle.NOW)[idle.NOW]
    idle.record(led, at + timedelta(minutes=11), [], at + timedelta(minutes=10))
    idle.record(led, at + timedelta(minutes=12), [], at + timedelta(minutes=11))
    assert json.loads(led.marks(idle.NOW)[idle.NOW]) == [] != json.loads(seen)


# --- escalation (STK-4542's code): the doctor, then the digest ------------------------------------------------------
def test_one_still_idle_after_its_rows_max_goes_to_the_doctor_then_the_digest_with_what_a_person_set(tmp_path):
    pol, led, board = escalate_team(tmp_path, None), heal_ledger(), Doctoring()
    issue(led, CONTROL)
    rid = health.finding_id("idle_with_work", SUBJECT)
    led.put(Row(rid, "finding", "open", mins(0), mins(0), data={
        "kind": "idle_with_work", "subject": SUBJECT, "since": mins(0).isoformat(), "attempts": 0,
        "facts": {"role": "Builder", "slots": [], "why": "WX-31 can be given now; WX-32 is held by a `pause`"}}))

    def heal(n):
        return reactions.run(board, pol, led, WITH_DOCTOR, mins(n), "wake", control_issue=CONTROL)

    def still_there(n):
        from mandately.core import heals
        return heals.verify(pol, led, WITH_DOCTOR, mins(n))
    assert heal(1).done == {} and heal(9).done == {}       # under 10 minutes: a place changing hands
    assert heal(10).done == {"finding.open": 1}             # the Conductor, 10 minutes on
    assert board.woken[0][1] != DOCTOR.id and board.woken[0][2] == (
        f"{SUBJECT} is idle with work waiting, as the watch has found since 09:00 UTC on 16 November. Give it the "
        "work, or record what the work waits on.")
    assert still_there(39) == (0, 0)
    assert still_there(40) == (1, 1) and led.get(rid).state == "escalated"
    assert heal(41).done == {"finding.escalated": 1}
    assert [(ref, who) for ref, who, _ in board.woken][-1] == (CONTROL, DOCTOR.id)
    key, text = notify.digest(pol, led, mins(24 * 60))
    assert text.splitlines()[1] == (
        f"- {SUBJECT}: `idle_with_work` since 16 November 2026 09:00 UTC. 1 heal did not hold, the last `idle_with_work`. "
        "Woke the doctor role first. What holds it: WX-31 can be given now; WX-32 is held by a `pause`. For the "
        "owner.")
