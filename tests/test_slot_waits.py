"""Work that waits on no agent holds no slot, and a slot held long with nothing running is named (STK-3356, part 3).

1. STK-3212 (2026-11-12 to 11-14): a request under host-session work (STK-3042), plan items STK-3224 and STK-3225, both
   merged and closed by 21:41Z on 11-12. It took its slot back at 00:43Z on 11-13 (`selection.admit.retake`, "a slot
   is free") and held it 36 hours in `building` until the owner closed it by hand. Its close was held all along, by
   the rule: its person's step STK-3226 (filed 10:20Z on 11-12, "After STK-3224 and STK-3225 merge and you say ship on
   STK-3212: ...", still `filed` at 17:23Z on 11-14) was open, and lifecycle.yml `landing.holds` `step` holds it, as
   the control plane's `anything_open` held a request with an open child (cp/closing.py:239, `_family` :188). What was
   wrong is the slot: the family reading saw no sub-issue (a step is no `request` row), so once the quiet time after
   the last item passed, the request read as an agent's and took a slot back. The control plane counted a step among
   the children that hold no slot (cp/lineage.py:470 row_wait, :537 `children_hold_no_slot`).
2. STK-3301 and STK-3299 (2026-11-13 and 11-14): an item merged and moved to `merged`, its close held by a person's step
   (STK-3348 by STK-3494; STK-3340 by STK-3500 and STK-3501), and its request took its slot back though no agent had
   anything to do. The control plane's slot was an issue in todo or in progress that an agent held
   (tools/release_guard.py:629 `running`); merged work was in review.
3. `mand health` names a request that held its slot past selection.yml `params.slot_limit_h` with no run on its family:
   at 12:26Z on 2026-11-14 all six slots were held and every agent was idle.

Both are selection.yml `params.waits_on_no_agent` (`states`, `kinds`), absent in the default pack: nothing changes for
a team that does not name it. The operating team's pack names `{states: [merged], kinds: [step]}` and `slot_limit_h: 6`.
"""
from __future__ import annotations

import dataclasses
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
import yaml

from conftest import private_pack
from mandately.core import closing, dispatch, health, repeats, selection, watch
from mandately.core.events import Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.policy import load
from mandately.core import lines as core_lines
from fake_http import T0
from test_closing import AGENT, ANN, MANDATELY, PACKS, Board as MemoryBoard, Forge, change, closes, ev, item, plan, run
from test_plan_dispatch import (ITEMS, assigned, connect, pass_, planner_call, pol, released, rules,  # noqa: F401
                                selecting, slot_moves)
from test_slot_lands import CHANGES, land


def own_selection() -> Path:
    """The operating team's selection.yml (its private pack, conftest `private_pack`), or a skip where it is absent."""
    return private_pack() / "selection.yml"


NO_AGENT = {"states": ["merged"], "kinds": ["step"]}


# --- 1. STK-3212: a request whose items all closed, held by its person's step ---------------------------------------
def host_rules(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nroles:\n  release: [{ANN.id}]\n  go: [{ANN.id}]\n"
                                  f"  ship: [{ANN.id}]\nagents: [agent-claude, {MANDATELY.id}]\n")
    with open(d / "lifecycle.yml", "a") as f:
        f.write("\nhosts:\n  metadata: {host_session: [\"true\"]}\n")
    return load(d)


def a_step(n: float, key: str, on: str) -> Event:
    """A person's step on `on`, as the board's connection reads its filing (adapters.multica `_step_fields`): STK-3226's
    shape, its reply word `checked`."""
    data = {"step_id": key, "request": on, "person": ANN.id, "title": "Move the compose file, then run mand ready",
            "what": "Move the hand-written compose file out of the stack's folder, then run mand ready.",
            "command": "mand ready", "expected": "Nothing is missing.", "reply": "checked", "filed_by": AGENT.id}
    return Event("board", "step.opened", T0 + timedelta(minutes=n), key, AGENT, data, id=f"{key}:opened")


def test_stk_3212_a_request_under_host_work_is_routed_a_request_held_by_its_step_and_closes_after_the_step_did(
        tmp_path):
    """The step's close starts the request's quiet time, as any sub-issue's does (STK-3280: the control plane's
    cp/closing.py:276-283 counted every board descendant; STK-3657 closed 39 s after its step on 2026-11-17)."""
    pol = host_rules(tmp_path)
    tl = [ev("issue.created", 0, "h1", "WX-0", status="in_progress", impact="B", title="The switch",
             metadata={"host_session": "true"}),
          ev("issue.created", 1, "r1", "WX-1", status="in_progress", impact="D", parent="WX-0",
             title="One declaration of what each connection needs"),
          item(2, "WX-7", "WX-1"), item(3, "WX-8", "WX-1"), plan(4, "WX-1", "WX-7", "WX-8"), a_step(5, "WX-9", "WX-1")]
    board, forge = MemoryBoard(tl), Forge(change(41, "WX-7", 10, 20) + change(42, "WX-8", 30, 40))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    row = led.get("board:WX-1")
    assert row.data["route"]["kind"] == "request"            # an issue under host work is a request, never an item
    (routed,) = [t for t in led.transitions("board:WX-1") if t.rule == "intake.routed"]
    assert routed.reason.startswith("WX-1 is a request under WX-0,")
    run(pol, led, board, forge, 50)
    assert board.moved == ["WX-7", "WX-8"]
    for n in (300, 2200):                                    # the quiet time long past (36 hours in the case)
        run(pol, led, board, forge, n)
        assert led.get("board:WX-1").closed is None and closes(led, "WX-1") == []
    assert closing.holds(led.get("board:WX-1"), closing._Index(pol, led, T0 + timedelta(minutes=2200))) == \
        [("step", "WX-9 is open")]
    tl.append(Event("board", "step.closed", T0 + timedelta(minutes=2210), "WX-9", ANN,
                    {"step_id": "WX-9", "request": "WX-1", "result": "ok"}, id="WX-9:checked"))
    run(pol, led, board, forge, 2220)
    assert board.moved == ["WX-7", "WX-8"]                   # its quiet time after the step closed
    run(pol, led, board, forge, 2331)
    assert board.moved == ["WX-7", "WX-8", "WX-1"] and [t.rule for t in closes(led, "WX-1")] == ["close.items"]


# --- 1 and 2: the slot, through the live admission ------------------------------------------------------------------
def file_step(b, on: str) -> str:
    """A person's step under `on`, filed by the Builder's `step` tool (metadata `ledger_kind: step`)."""
    return b.file("Move the compose file", "Move it, then run mand ready.", {"ledger_kind": "step"},
                  ("agent", "a-builder"), parent=f"id-{on}", status="todo")


HOST = {"when": ["metadata.host_session is true"], "then": "wait", "why": "host-session work: a session's"}


@pytest.mark.parametrize("named", [False, True, "onto itself", "its change at a look"],
                         ids=["as it was", "with waits_on_no_agent", "planned onto itself, a host child",
                              "planned onto itself, its own change at a look, a host child"])
def test_stk_3212_a_request_whose_open_work_is_its_persons_step_gives_its_slot_up_and_never_takes_it_back(
        rules, released, named):
    """STK-5840: a request planned onto itself has its own build as an agent's work, so its one open sub-issue that
    waits on no agent (STK-5721's host-session child STK-5730, run after its merge) leaves it its slot until that build
    lands, and then it gives the slot up as here. The control plane's `children_wait` (cp/lineage.py:168) read a row
    whose own build is part of its wait (`own_work`, cp/closing.py:144-155) as no wait on its children. Its own
    change still counts: at a person's look, it gives the slot up with that wait, host child or not."""
    onto = named in ("onto itself", "its change at a look")
    no_agent = {"kinds": ["step"], **({"rows": [HOST], **CHANGES} if onto else {})}
    pol, reg = selecting(rules, {"wip": 1, **({"waits_on_no_agent": no_agent} if named else {})})
    b, led = released, SQLiteLedger()
    if onto:
        planner_call(pol, reg, b, {"issue": "WX-7", "items": [{"key": "WX-7", "role": "Builder", "brief": "Build it."}]})
        host = b.file("Run it on the box", "After WX-7 merges.", {"host_session": "true", "ledger_kind": "host"},
                      ("agent", "a-builder"), parent="id-WX-7", status="todo")
        pass_(pol, reg, b, led, first=True)
        pass_(pol, reg, b, led)
        assert selection.lineage_wait("WX-7", T0 + timedelta(minutes=b.clock), pol, led) is None
        assert slot_moves(led, "WX-7") == ["admit"] and [k for k, _, _ in assigned(b)] == ["WX-7"]
        assert dispatch._agents_work(led.get("board:WX-7"), pol, led, T0 + timedelta(minutes=b.clock))
        if named == "its change at a look":         # its own change waits on a person's look: that wait is its own
            ref = land(led, b, "WX-7", 70, "look")
            pass_(pol, reg, b, led)
            assert slot_moves(led, "WX-7") == ["admit", "freed"]
            assert led.get("board:WX-7").data["freed"]["wait"] == f"its change waits, no agent's: {ref} on `look`"
            return
        git_pass(pol, reg, b, led, Forge(merge(b, 64, "WX-7")))     # its own build lands: only the host child is left
        assert slot_moves(led, "WX-7") == ["admit", "freed"]
        assert led.get("board:WX-7").data["freed"]["wait"] == f"every sub-issue waits: {host} (host-session work: a " \
            "session's)"
        return
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    step = file_step(b, "WX-7")
    b.move("WX-31", "done")                               # its one item closes; its step stays open
    pass_(pol, reg, b, led)
    b.tick(125)                                           # the quiet time after the item passes
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    if not named:       # the case read as an agent's and took a slot back; with nothing to give, A14 gives it none
        assert not dispatch._agents_work(led.get("board:WX-7"), pol, led, T0 + timedelta(minutes=b.clock))
        assert not dispatch.holds_slot(led.get("board:WX-7"), led)
        return
    assert led.get("board:WX-7").data["freed"]["wait"] == f"every sub-issue waits: {step} (a step: a person's)"
    assert not dispatch.holds_slot(led.get("board:WX-7"), led)


def merged_rules(rules, params: dict):
    """The rules with a `merged` state for requests, as the operating team's pack has it, and a selection.yml."""
    life = rules / "lifecycle.yml"
    text = life.read_text().replace("  # merged: merged ", "  merged: merged   #", 1)
    life.write_text(text.replace("    in_review: {owner: reviewer, category: started}\n",
                                 "    in_review: {owner: reviewer, category: started}\n    merged: {owner: team}\n", 1))
    return selecting(rules, params)


def merge(b, n: int, key: str) -> list[Event]:
    """The item's change, opened and merged now on the board's clock."""
    b.tick()
    at = T0 + timedelta(minutes=b.clock)
    data = {"repo": "wexby/api", "number": n, "title": f"{key}: build it", "author": "a-builder",
            "author_type": "agent", "issue": key, "issue_from": "title", "paths": ["src/login.py"]}
    return [Event("git", "pr.opened", at, f"wexby/api#{n}", AGENT, data, id=f"gh:{n}:opened"),
            Event("git", "pr.merged", at + timedelta(seconds=30), f"wexby/api#{n}", AGENT,
                  {**data, "sha": f"{n:07d}", "merged_by": "a-builder"}, id=f"gh:{n}:merged")]


def git_pass(pol, reg, b, led, forge) -> watch.PassResult:
    b.tick()
    return watch.run_once(pol, led, connect(b, "mul_mand"), forge, start=T0 - timedelta(minutes=5),
                          now=T0 + timedelta(minutes=b.clock), roles=reg)


@pytest.mark.parametrize("params", [{"wip": 1}, {"wip": 1, "waits_on_no_agent": {"states": ["merged"]}}],
                         ids=["as it was", "with waits_on_no_agent"])
def test_stk_3301_a_request_whose_open_item_is_in_merged_holds_no_slot_until_the_item_goes_back_to_work(
        rules, released, params):
    pol, reg = merged_rules(rules, params)
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    assert slot_moves(led, "WX-7") == ["admit"]
    file_step(b, "WX-31")                                 # STK-3494: a person's step the item's close waits on
    forge = Forge(merge(b, 61, "WX-31"))
    git_pass(pol, reg, b, led, forge)
    item_row = led.get("board:WX-31")
    assert (item_row.state, item_row.closed, item_row.data["held"]) == ("merged", None, ["step"])
    if "waits_on_no_agent" not in params:                 # the case: it holds its slot with nothing for an agent
        assert slot_moves(led, "WX-7") == ["admit"] and dispatch.holds_slot(led.get("board:WX-7"), led)
        return
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    assert led.get("board:WX-7").data["freed"]["wait"] == ("every sub-issue waits: WX-31 (in `merged`, where no agent "
                                                           "acts on it)")
    git_pass(pol, reg, b, led, forge)
    assert slot_moves(led, "WX-7") == ["admit", "freed"]  # not taken back while the item stays there
    b.move("WX-31", "in_progress")                        # a person sends the item back to work
    git_pass(pol, reg, b, led, forge)
    assert led.get("board:WX-31").state == "in_progress"
    assert slot_moves(led, "WX-7") == ["admit", "freed", "retake"] and dispatch.holds_slot(led.get("board:WX-7"), led)


def test_stk_3231_a_planned_request_whose_own_change_merged_holds_its_slot_while_its_item_needs_an_agent(
        rules, released):
    """STK-3231 lets planned work reach `merged` (core.closing `settle`, as the gate's record_merges did). Its family
    still has an item in todo: the control plane kept that slot (tools/release_guard.py:629 `running`; a family held
    none only when every open child waited, cp/lineage.py:537), so `merged` is read through its open sub-issues."""
    pol, reg = merged_rules(rules, {"wip": 1, "waits_on_no_agent": {"states": ["merged"]}})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    assert slot_moves(led, "WX-7") == ["admit"]
    forge = Forge(merge(b, 62, "WX-7"))                   # the request's own change, named in its title
    git_pass(pol, reg, b, led, forge)
    row = led.get("board:WX-7")
    assert (row.state, row.closed) == ("merged", None) and led.get("board:WX-31").state != "merged"
    assert slot_moves(led, "WX-7") == ["admit"] and dispatch.holds_slot(row, led)
    assert selection.lineage_wait("WX-7", T0 + timedelta(minutes=b.clock), pol, led) is None
    file_step(b, "WX-31")                                 # its item merges too, its close held by a person's step:
    forge.held.extend(merge(b, 63, "WX-31"))              # now nothing in the family needs an agent
    git_pass(pol, reg, b, led, forge)
    assert led.get("board:WX-31").state == "merged" and slot_moves(led, "WX-7") == ["admit", "freed"]
    assert led.get("board:WX-7").data["freed"]["wait"] == ("every sub-issue waits: WX-31 (in `merged`, where no agent "
                                                           "acts on it)")


def test_stk_4013_a_request_that_freed_its_slot_in_merged_takes_it_back_once_its_item_needs_an_agent(rules, released):
    """STK-3991 freed its slot in `merged` at 17:43Z on 2026-11-22 while its item STK-4013 waited on STK-3824; from
    20:09Z, when STK-3824 closed, its slot rows said `slot` again, but the first admission's read it as a request in
    `merged`, its own row waiting on no agent (A9 `row_waits`), and skipped it ("A8: nothing to admit"), so STK-4013
    sat 3.4 hours in `admitted` and its time limit asked the owner (STK-4119). A freed request is read by the rows that
    let it hold a slot (selection `admissions`, `retaking`), so it takes the slot back once one is free; its items'
    wake says what it waits on meanwhile (`data.freed`, kept current)."""
    pol, reg = merged_rules(rules, {"wip": 1, "waits_on_no_agent": {"states": ["merged"]}})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    forge = Forge(merge(b, 62, "WX-7"))                   # the request's own change merges: it is in `merged`
    file_step(b, "WX-31")
    forge.held.extend(merge(b, 63, "WX-31"))              # and its item too, its close held by a person's step
    git_pass(pol, reg, b, led, forge)
    assert led.get("board:WX-7").state == "merged" and slot_moves(led, "WX-7") == ["admit", "freed"]
    assert selection.row_wait("WX-7", T0 + timedelta(minutes=b.clock), pol, led) is not None    # its own row waits
    b.move("WX-31", "in_progress")                        # its item goes back to work: an agent's again
    git_pass(pol, reg, b, led, forge)
    assert slot_moves(led, "WX-7") == ["admit", "freed", "retake"] and dispatch.holds_slot(led.get("board:WX-7"), led)
    (t,) = [t for t in led.transitions("board:WX-7") if t.rule == selection.RETAKE]
    assert t.reason == "WX-7 takes its slot back, class standard: A14: a slot is free."


def test_the_operating_teams_pack_names_merged_and_steps_and_the_default_pack_names_only_its_own_tables():
    raw = yaml.safe_load(own_selection().read_text())
    got = selection.load(raw)["params"]["waits_on_no_agent"]
    assert {k: got[k] for k in NO_AGENT} == NO_AGENT and raw["params"]["slot_limit_h"] == 6
    assert [r["why"] for r in got["rows"]] == ["a task for a person", "a task for a person",
                                               "host-session work: a session's"]   # row_wait's own reads (STK-3630)
    default = yaml.safe_load((PACKS / "default" / "selection.yml").read_text())
    assert set(default) == {"format", "loop", "refused", "stalled", "filing", "rework", "rollup", "widen", "params"} and set(default["params"]) == {"loop", "filing"}


@pytest.mark.parametrize("value", [{"states": "merged"}, {"phases": ["merged"]}, {"kinds": [1]}])
def test_a_mistake_in_waits_on_no_agent_names_the_key(value):
    raw = yaml.safe_load(own_selection().read_text())
    raw["params"]["waits_on_no_agent"] = value
    assert any(p.startswith("params.waits_on_no_agent: ") for p in selection.problems(raw))
    raw["params"]["waits_on_no_agent"], raw["params"]["slot_limit_h"] = NO_AGENT, 0
    assert selection.problems(raw) == ["params.slot_limit_h: 1 or more"]


# --- 4. `mand health` names a slot held past its limit -----------------------------------------------------------
def slots(pol, led, hours: float):
    return [f for f in health.check(pol, led, T0 + timedelta(hours=hours), T0) if f.kind == "slots"]


@pytest.mark.parametrize("limit", [None, 6])
def test_health_names_a_request_holding_its_slot_past_the_limit_with_no_run_and_what_its_family_is_in(
        rules, released, limit):
    pol, reg = selecting(rules, {"wip": 6, **({"slot_limit_h": limit} if limit else {})})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:2]})
    pass_(pol, reg, b, led, first=True)
    assert slot_moves(led, "WX-7") == ["admit"] and {k for k, _, _ in assigned(b)} == {"WX-31", "WX-32"}
    b.run("WX-7", "t-plan", "a-planner", done=True)       # the Planner's run on it ends
    b.run("WX-31", "t-31", "a-builder")                   # an agent works on one item: its family has a run
    pass_(pol, reg, b, led)
    assert slots(pol, led, 7) == []
    b.run("WX-31", "t-31", "a-builder", done=True)        # it ends: nobody runs anything on WX-7 or under it
    pass_(pol, reg, b, led)
    assert slots(pol, led, 5) == []                       # inside the limit
    got = slots(pol, led, 7)
    if limit is None:                                     # the default: no key, no finding
        assert got == []
        return
    (f,) = got
    since = led.get("board:WX-7").data["admission"]["at"]
    assert (f.count, f.units, f.at.isoformat()) == (1, ["board:WX-7"], since)
    (s,) = f.data["slots"]
    assert (s["row"], s["hours"], f.data["limit_h"]) == ("board:WX-7", 6, 6)
    assert [k["key"] for k in s["family"]] == ["WX-31", "WX-32"]
    line = core_lines.health_line(f, T0 + timedelta(hours=7), 24)
    assert line.startswith("Requests holding a work slot over 6 h: 1 with no run on them or under them (WX-7, 6 h, "
                           "its family WX-31 ")


def test_health_names_no_slot_a_request_gave_up(rules, released):
    pol, reg = selecting(rules, {"wip": 6, "slot_limit_h": 1, "waits_on_no_agent": {"kinds": ["step"]}})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    file_step(b, "WX-7")
    b.move("WX-31", "done")
    pass_(pol, reg, b, led)
    assert not dispatch.holds_slot(led.get("board:WX-7"), led) and slots(pol, led, 9) == []


# --- 4. STK-3956: an answered ask's issue is no sub-issue's close, and a request planned onto itself is its own work --
def _family(own_plan: bool, child: str) -> SQLiteLedger:
    """WX-7 building with the Lander on it, as STK-3956 was at 00:20Z on 2026-11-20: planned onto itself or onto WX-9,
    and one sub-issue that closed two minutes ago, its ask's own issue (`child` "ask", as STK-3957 was) or work."""
    led, at = SQLiteLedger(), T0 - timedelta(minutes=30)
    plan = [{"key": "WX-7" if own_plan else "WX-9", "role": "Lander"}]
    led.put(Row("board:WX-7", "request", "building", at, at, owner="multica-agent:a-lander", impact="D",
                data={"plan": plan, "route": {"kind": "request"}, "assignee": "multica-agent:a-lander",
                      "assignee_type": "agent", "metadata": {"ledger_kind": "request"}}))
    kind = {"route": {"kind": "ask"}, "metadata": {"ledger_kind": "ask"}} if child == "ask" else \
        {"route": {"kind": "request"}, "metadata": {"ledger_kind": "build"}}
    led.put(Row("board:WX-8", "request", "done", at, at, closed=T0 - timedelta(minutes=2), impact="D",
                outcome="done", data={"parent": "WX-7", **kind}))
    return led


@pytest.mark.parametrize("own_plan, child", [(True, "ask"), (False, "ask"), (True, "work")])
def test_stk_3956_an_answered_ask_or_a_request_planned_onto_itself_starts_no_quiet_time(rules, own_plan, child):
    """The quiet time after a request's last sub-issue closed frees its slot only for a request that closes by its
    items, as core.closing `_quiet` reads it: an ask's own issue is no item, and a request planned onto itself is
    built on itself. STK-3956 gave its slot up while the Lander built it, its ask's issue STK-3957 read as its last."""
    pol, _ = selecting(rules, {"wip": 1})
    assert pol.landing_quiet == timedelta(minutes=120)
    assert selection.lineage_wait("WX-7", T0, pol, _family(own_plan, child)) is None


def test_a_request_built_by_its_items_still_waits_out_its_quiet_time(rules):
    pol, _ = selecting(rules, {"wip": 1})
    assert selection.lineage_wait("WX-7", T0, pol, _family(False, "work")) == \
        "every sub-issue is closed, and it stays open 120 min after the last"


def test_stk_4524_a_request_in_merged_whose_released_items_are_open_is_admitted_and_its_items_given(rules, released):
    """STK-5012, K32 (STK-4524, STK-4664): the request's own change merged while it waited for its admission, so it sat
    in `merged` with its released item open. The candidate table's `row_waits` read its own row with no open
    sub-issues (`mine`), so `merged` read as "no agent acts on it", A9 skipped it, A8 said "nothing to admit" and the
    item was never given. Its open sub-issues are its work, as `lineage_wait` reads them. The control plane had no
    answer: its `merged` held no slot, and its children were admitted on their own (tools/release_guard.py:629)."""
    pol, reg = merged_rules(rules, {"wip": 0, "waits_on_no_agent": {"states": ["merged"]}})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    assert slot_moves(led, "WX-7") == ["block"] and assigned(b) == []          # every WIP slot is held
    forge = Forge(merge(b, 62, "WX-7"))                   # its own change merges while it waits
    git_pass(pol, reg, b, led, forge)
    assert led.get("board:WX-7").state == "merged" and led.get("board:WX-31").closed is None
    at = T0 + timedelta(minutes=b.clock)
    assert selection.row_wait("WX-7", at, pol, led) == "in `merged`, where no agent acts on it"    # its row alone
    assert selection.open_below("WX-7", pol, led) == frozenset({"WX-31"})
    assert selection.row_wait("WX-7", at, pol, led, selection.open_below("WX-7", pol, led)) is None
    pol, reg = selecting(rules, {"wip": 1, "waits_on_no_agent": {"states": ["merged"]}})    # a slot frees
    git_pass(pol, reg, b, led, forge)
    assert slot_moves(led, "WX-7") == ["block", "admit"] and [k for k, _, _ in assigned(b)] == ["WX-31"]


# --- 5. STK-5425: a request `repeats` holds open for its class's quiet days waits on Mandately ----------------------
def _held_open(led, key: str, state: str = repeats.OPEN, fixed: bool = True) -> None:
    """The class row of a request lifecycle.yml `repeats` filed, whose work closed done and was refused (core.repeats
    `held_quiet`, with `fixed` its close kept)."""
    at = (T0 - timedelta(minutes=10)).isoformat()
    led.put(Row(f"repeat:escape src/x.py/{key}", repeats.KIND, state, T0 - timedelta(hours=1), T0 - timedelta(
        minutes=10), data={"class": "escape src/x.py", "kind": "escape", "round": 1, "issue": key, "told": at,
                           "told_at": at, **({repeats.FIXED: at} if fixed else {})}))


@pytest.mark.parametrize("own_plan", [True, False])
@pytest.mark.parametrize("state, fixed", [(repeats.OPEN, True), (repeats.OPEN, False), (repeats.CLOSED, True)])
def test_stk_5425_a_request_held_open_for_its_class_s_quiet_days_waits_on_no_agent(rules, own_plan, state, fixed):
    """Every repeats request is planned onto itself, for the Lander, and `lineage_wait` freed the slot of none planned
    so: STK-5303, STK-5378, STK-5391 and STK-5393 each held theirs for their class's 7 quiet days. One held open so
    waits on Mandately, which closes it, planned onto itself or not; not before its work closed done, nor once its class
    row closed."""
    pol, _ = selecting(rules, {"wip": 1})
    led = _family(own_plan, "work")
    if not own_plan:                                    # its item still open: no quiet time to wait out
        led.put(dataclasses.replace(led.get("board:WX-8"), state="todo", closed=None, outcome=None))
    assert selection.lineage_wait("WX-7", T0, pol, led) is None
    _held_open(led, "WX-7", state, fixed)
    want = "lifecycle.yml `repeats` closes it once its class reads zero for 7 days since its work closed"
    assert selection.lineage_wait("WX-7", T0, pol, led) == (want if state == repeats.OPEN and fixed else None)


@pytest.mark.parametrize("held", [True, False])
def test_stk_5425_a_request_held_open_for_its_quiet_days_gives_its_slot_up_and_slots_never_names_it(
        rules, released, held):
    """The live slot count frees it (core.dispatch `admit` reads `lineage_wait`), so `slots` (core.health
    `_slot_holds`, which reads core.dispatch `holds_slot`) never names it, and the Conductor writes no wait by hand to
    give its slot back (STK-5378, STK-5391 and STK-5393 on 2026-12-10). Without its class row held, it keeps its slot
    and is named past the limit."""
    pol, reg = selecting(rules, {"wip": 6, "slot_limit_h": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    assert slot_moves(led, "WX-7") == ["admit"]
    b.run("WX-7", "t-plan", "a-planner", done=True)
    b.move("WX-31", "done")
    row = led.get("board:WX-7")
    row.data["plan"] = [{**row.data["plan"][0], "key": "WX-7"}]     # planned onto itself, as every repeats request
    led.put(row)
    if held:
        _held_open(led, "WX-7")
    pass_(pol, reg, b, led)
    assert dispatch.holds_slot(led.get("board:WX-7"), led) is not held
    assert slot_moves(led, "WX-7") == ["admit", *(["freed"] if held else [])]
    assert [f.units for f in slots(pol, led, 9)] == ([] if held else [["board:WX-7"]])


# --- 6. STK-5505: a person's ask on a request with open work is read through that work ------------------------------
ASKED = "WX-31: keep the card's assumption line, or drop it?"       # STK-5484's shape: about one item, on its request


def _ask_on(led, on: str, what: str = ASKED, child: str | None = None, at=T0) -> None:
    """An agent's open ask to Ann, posted from a run on `on` (core.tools `_ask`), its own issue `child` among its refs
    as core.asks `_delivered` keeps it."""
    led.put(Row(f"board:{on}/asks/c-ask", "ask", "open", at, at, owner="decide",
                refs=[f"board:{on}", *([f"board:{child}"] if child else [])],
                data={"needs": "decide", "who": [ANN.id], "what": what, "rule": "ask.agent", "comment": "c-ask",
                      "asked_by": "multica-agent:a-planner", "waiting_since": at.isoformat()}))


def _sub(led, key: str, kind: str = "build", **data) -> None:
    """An open sub-issue of WX-7: an item (`build`) or its ask's own issue (`ask`)."""
    at = T0 - timedelta(minutes=20)
    led.put(Row(f"board:{key}", "request", "todo", at, at, impact="D",
                data={"parent": "WX-7", "route": {"kind": "ask" if kind == "ask" else "request"},
                      "metadata": {"ledger_kind": kind}, **data}))


def _request(items: dict[str, dict], what: str = ASKED) -> SQLiteLedger:
    """WX-7 planned onto WX-31, WX-32 and WX-33, building, with `items` of them open (each its row's data), its ask's
    own issue WX-40 open, and Ann's ask on WX-7 about WX-31 alone, as STK-4609 was at 16:06Z on 2026-12-11."""
    led = _family(False, "work")
    led.put(dataclasses.replace(led.get("board:WX-7"), data={**led.get("board:WX-7").data, "plan": [
        {"key": k, "role": "Lander"} for k in ("WX-31", "WX-32", "WX-33")]}))
    for key, data in items.items():
        _sub(led, key, **data)
    _sub(led, "WX-40", "ask")
    _ask_on(led, "WX-7", what, child="WX-40")
    return led


@pytest.mark.parametrize("what, named", [(ASKED, True), ("Keep the card's assumption line, or drop it?", False),
                                         ("WX-31 and WX-32: keep the card's assumption line?", False)],
                         ids=["about one item", "about no item", "about two items"])
def test_stk_5505_a_persons_ask_on_a_request_with_open_work_holds_no_family_that_an_agent_can_move(rules, what, named):
    """STK-4609 gave its slot up on an ask to the owner about STK-5476 alone, while STK-5477 to STK-5483 waited on
    nobody and each read "Not given out: its request STK-4609 is not admitted now". The ask is the item's wait when it
    names that item alone, and no wait of the request's own: its family holds the slot while an agent can move some of
    it."""
    pol, _ = selecting(rules, {"wip": 1})
    led = _request({k: {} for k in ("WX-31", "WX-32", "WX-33")}, what)
    mine = selection.open_below("WX-7", pol, led)
    assert mine == frozenset({"WX-31", "WX-32", "WX-33", "WX-40"})
    assert selection.row_wait("WX-7", T0, pol, led, mine) is None
    assert selection.lineage_wait("WX-7", T0, pol, led) is None
    assert selection.lineage_wait("WX-31", T0, pol, led) == (f"an ask to {ANN.id}" if named else None)
    assert selection.lineage_wait("WX-32", T0, pol, led) is None
    assert selection.lineage_wait("WX-40", T0, pol, led) == "a task for a person"


def test_stk_5505_a_request_whose_every_open_item_waits_the_named_one_on_the_ask_gives_its_slot_up(rules):
    pol, _ = selecting(rules, {"wip": 1})
    later = {"start_date": "2099-01-05"}                # a day to come: no agent's
    led = _request({"WX-31": {}, "WX-32": later, "WX-33": later})
    why = selection.lineage_wait("WX-7", T0, pol, led)
    assert why.startswith("every sub-issue waits: ") and f"WX-31 (an ask to {ANN.id})" in why
    assert "WX-40 (a task for a person)" in why and "WX-32 (" in why


@pytest.mark.parametrize("child", [None, "WX-40"], ids=["posted on the request", "on its own issue"])
def test_stk_5505_a_request_with_no_open_work_still_waits_on_its_ask(rules, child):
    """An ask's own issue is no work (core.asks `is_issue`): the request waits on the ask, in the same words."""
    pol, _ = selecting(rules, {"wip": 1})
    led = _family(False, "work")
    if child:
        _sub(led, child, "ask")
    _ask_on(led, "WX-7", child=child)
    assert selection.lineage_wait("WX-7", T0, pol, led) == f"an ask to {ANN.id}"
    assert selection.row_wait("WX-7", T0, pol, led) == f"an ask to {ANN.id}"


def test_stk_5505_the_live_admission_keeps_the_slot_gives_the_other_items_and_slots_counts_it_held(rules, released):
    """The same reading in the live slot count (core.dispatch `admit`) and in `mand health` `slots`: before STK-5505 the
    request was skipped (A9 `row_waits`, "an ask to ...") and none of its items was given out. WX-31, the item the ask
    names, is given too: core.dispatch `gate` reads no ask, on the item or about it."""
    pol, reg = selecting(rules, {"wip": 1, "slot_limit_h": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    _ask_on(led, "WX-7", at=T0 + timedelta(minutes=b.clock))
    pass_(pol, reg, b, led, first=True)
    assert led.get("board:WX-7/asks/c-ask").closed is None
    assert slot_moves(led, "WX-7") == ["admit"] and dispatch.holds_slot(led.get("board:WX-7"), led)
    assert {k for k, _, _ in assigned(b)} == {"WX-31", "WX-32", "WX-33"}
    assert selection.lineage_wait("WX-7", T0 + timedelta(minutes=b.clock), pol, led) is None
    b.run("WX-7", "t-plan", "a-planner", done=True)
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit"]
    assert [f.units for f in slots(pol, led, 9)] == [["board:WX-7"]]   # held, its family able to go on, nothing running
