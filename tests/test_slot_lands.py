"""A request frees its slot while its own land waits on a person or its built items wait on a box check or CI, and A14
gives a slot back only to work an agent can take now (STK-4671).

1. STK-3669 (2026-12-02): an epic whose 12 items had all closed, its only open work its own pull request waiting for a
   look. It gave its slot up at 04:29Z and 12:03Z (A6), took it back at 19:36Z ("A14: a slot is free") once no open
   sub-issue was left to wait, and held it with nothing running.
2. STK-4487 and STK-4538 (2026-12-02, about 17:00Z): their built items' changes waited on box checks, and both held
   slots while every agent was idle.

The control plane's slot was an issue in todo or in progress that an agent held (tools/release_guard.py:629 `running`,
:443 `agent_held`): a request whose remaining work was its own land in review, or items past their build, held none
(cp/lineage.py:209-214 `LAND_STATES`). The reasons a change waits on no agent are selection.yml
`params.waits_on_no_agent.changes`, read from the merge check the watch keeps on each land row (`data.judged`).
"""
from __future__ import annotations

from datetime import timedelta

import pytest

from fake_http import T0
from mandately.core import dispatch, health, selection
from mandately.core.ledger import Row, SQLiteLedger
from test_plan_dispatch import (ASK_ITEM, ITEMS, assigned, pass_, planner_call, pol, released, request,  # noqa: F401
                                rules, selecting, slot_moves)

CHANGES = {"changes": ["look", "go", "box", "pending"]}


def land(led, b, key: str, n: int, why: str, forge: str | None = None) -> str:
    """Change `wexby/api#n` for issue `key`, open, its merge check at its head saying `why` (core.watch `_judged`), and,
    for one that passed, the forge's reason it has not merged (`forge`, core.integrator `_wait`)."""
    at, sha = T0 + timedelta(minutes=b.clock), f"{n:07d}"
    judged = {"sha": sha, "conclusion": "success" if why == "passed" else "pending", "why": why,
              "since": at.isoformat(), **({"waits": {"why": forge, "detail": "", "since": at.isoformat()}}
                                          if forge else {})}
    led.put(Row(f"git:wexby/api#{n}", "land", "open", at, at, refs=[f"board:{key}"],
                data={"repo": "wexby/api", "number": n, "head_sha": sha, "issue": key, "judged": judged}))
    return f"wexby/api#{n}"


def now(b):
    return T0 + timedelta(minutes=b.clock)


def test_a_finished_request_whose_own_land_waits_on_a_look_frees_its_slot_and_does_not_take_it_back(rules, released):
    pol, reg = selecting(rules, {"wip": 1, "waits_on_no_agent": CHANGES})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    assert slot_moves(led, "WX-7") == ["admit"]
    ref = land(led, b, "WX-7", 70, "look")                # its own change, waiting for a person's look
    b.move("WX-31", "done")                               # its one item closes: nothing is left for an agent
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    assert led.get("board:WX-7").data["freed"]["wait"] == f"its change waits, no agent's: {ref} on `look`"
    b.tick(125)                                           # past the quiet time after its last item (STK-3669)
    for _ in range(2):
        pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"] and not dispatch.holds_slot(led.get("board:WX-7"), led)
    land(led, b, "WX-7", 70, "review")                    # the Reviewer's turn: an agent's, so the lineage reads free,
    pass_(pol, reg, b, led)                               # but nothing is left for an agent to take, so A14 gives none
    assert selection.lineage_wait("WX-7", now(b), pol, led) is None
    assert slot_moves(led, "WX-7") == ["admit", "freed"] and not dispatch.holds_slot(led.get("board:WX-7"), led)


@pytest.mark.parametrize("why, forge, frees", [("box", None, "`box`"), ("passed", "pending", "`pending`"),
                                               ("passed", "red", None), ("review", None, None)],
                         ids=["box check", "CI running", "CI red", "in review"])
def test_a_request_whose_built_item_waits_on_a_box_check_or_ci_frees_its_slot(rules, released, why, forge, frees):
    pol, reg = selecting(rules, {"wip": 1, "waits_on_no_agent": CHANGES})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    ref = land(led, b, "WX-31", 61, why, forge)            # its item is built: its change waits at its head
    pass_(pol, reg, b, led)
    if frees is None:                                     # a red check or a review is an agent's: it keeps its slot
        assert slot_moves(led, "WX-7") == ["admit"] and dispatch.holds_slot(led.get("board:WX-7"), led)
        return
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    assert led.get("board:WX-7").data["freed"]["wait"] == \
        f"every sub-issue waits: WX-31 (its change waits, no agent's: {ref} on {frees})"
    land(led, b, "WX-31", 61, "passed", "red")             # its checks went red: its builder's work again
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed", "retake"]


def test_without_changes_named_a_change_waits_on_nothing(rules, released):
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    land(led, b, "WX-31", 61, "box")
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit"] and selection.change_wait("WX-31", pol, led) is None


def test_a_change_judged_at_an_older_head_waits_on_nothing(rules, released):
    pol, _ = selecting(rules, {"wip": 1, "waits_on_no_agent": CHANGES})
    b, led = released, SQLiteLedger()
    land(led, b, "WX-31", 61, "look")
    assert selection.change_wait("WX-31", pol, led) == "its change waits, no agent's: wexby/api#61 on `look`"
    row = led.get("git:wexby/api#61")
    row.data["head_sha"] = "abcdef0"                      # a new commit the watch has not judged yet: its agent pushed
    led.put(row)
    assert selection.change_wait("WX-31", pol, led) is None


def test_a_freed_request_with_an_item_to_give_takes_a_slot_back(rules, released):
    pol, reg = selecting(rules, {"wip": 1, "waits_on_no_agent": CHANGES})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": [ITEMS[0], {**ITEMS[1], "after": [1]}]})
    pass_(pol, reg, b, led, first=True)
    assert [k for k, _, _ in assigned(b)] == ["WX-31"]    # WX-32 comes after WX-31
    land(led, b, "WX-31", 61, "box")                      # WX-31 built, its box check waits; WX-32 waits on WX-31
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    assert not dispatch._agents_work(led.get("board:WX-7"), pol, led, now(b))
    row = led.get("git:wexby/api#61")
    row.closed, row.state = now(b), "merged"              # its change merges and the item closes: WX-32 may be given
    led.put(row)
    b.move("WX-31", "done")
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed", "retake"] and dispatch.holds_slot(led.get("board:WX-7"), led)
    pass_(pol, reg, b, led)
    assert [k for k, _, _ in assigned(b)] == ["WX-31", "WX-32"]


# --- freed_waits reads what the pass recorded (STK-4745) ----------------------------------------------------------
def freed_found(pol, led, b) -> list[dict]:
    """The `freed_waits` items `mand health` names now."""
    f = next((f for f in health.check(pol, led, now(b), now(b) - health.WINDOW) if f.kind == "freed_waits"), None)
    return f.data["items"] if f is not None else []


def mark(b, key: str, **metadata) -> None:
    """A person sets `metadata` on `key` on the board."""
    b.issues[key]["metadata"].update(metadata)
    b.issues[key]["updated_at"] = b.tick()


def test_stk_4407_a_request_whose_only_open_item_waits_for_its_land_after_day_is_not_found(rules, released):
    """STK-4407 (2026-12-01 to 12-03): its one open item, STK-4462, had passed, and its change waited for its
    `land_after` day, 2026-12-07. The team's selection.yml named no `changes`, so that change read as an agent's, the
    request's work read as waiting on nothing, and `freed_waits` named it. Its own `after: STK-4462`, its own item, kept
    `ready` False, so it could not take its slot back either. A day is nobody's: the change waits on no agent until the
    day comes, with or without `changes`."""
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    day = (now(b) + timedelta(days=4)).date().isoformat()
    mark(b, "WX-31", land_after=day)
    mark(b, "WX-7", after="WX-31")                       # its own item: holds nothing for its slot
    ref = land(led, b, "WX-31", 61, "land_after")
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    wait = f"every sub-issue waits: WX-31 (its change waits, no agent's: {ref} on `land_after`)"
    assert led.get("board:WX-7").data["freed"]["wait"] == wait
    b.tick(60)
    pass_(pol, reg, b, led)
    assert freed_found(pol, led, b) == [] and "back" not in led.get("board:WX-7").data["freed"]
    b.tick(4 * 24 * 60)                                   # the day came: the change is its agent's again
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed", "retake"] and freed_found(pol, led, b) == []


def test_stk_3669_a_request_with_every_item_closed_and_only_its_close_held_is_not_found(rules, released):
    """STK-3669 (2026-12-03): freed for the look on its own change, it was named at 15:15Z after the `ok` at 13:08Z,
    with every item closed and its close held for a note. That work is no agent's and takes no slot, so it is no
    finding, and the wait it recorded is cleared once it ended."""
    pol, reg = selecting(rules, {"wip": 1, "waits_on_no_agent": CHANGES})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    land(led, b, "WX-7", 70, "look")
    b.move("WX-31", "done")
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"]
    row = led.get("git:wexby/api#70")                     # the look is given and the change merges
    row.closed, row.state = now(b), "merged"
    led.put(row)
    b.tick(125)                                           # past the quiet time after its last item
    for _ in range(2):
        pass_(pol, reg, b, led)
    req = led.get("board:WX-7")
    assert req.closed is None and selection.lineage_wait("WX-7", now(b), pol, led) is None
    assert not dispatch._agents_work(req, pol, led, now(b)) and slot_moves(led, "WX-7") == ["admit", "freed"]
    assert req.data["freed"]["wait"] is None and "back" not in req.data["freed"]     # no stale wait is left
    assert freed_found(pol, led, b) == []


def test_a_freed_request_whose_wait_ended_while_every_slot_is_held_waits_unnamed_and_takes_one_back_when_free(rules,
                                                                                                             released):
    """Its ask is answered while every slot is held: it asks for one back (`back`), and the `admit` table's
    `wip_full` row blocks it. That is the WIP doing its job, so it is not named past SETTLE (STK-4844 and STK-5032,
    which filed STK-5037); once a slot is free it takes it back on the next pass."""
    pol, reg = selecting(rules, {"wip": 1})
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    second = request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", ASK_ITEM, by=("agent", "a-builder"))    # about its one item, WX-31
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed"] and freed_found(pol, led, b) == []
    b.say("WX-7", "widen")                                # answered: its Builder has work, and the slot is taken
    pass_(pol, reg, b, led)
    back = led.get("board:WX-7").data["freed"]
    assert slot_moves(led, "WX-7") == ["admit", "freed", "block"] and back["wait"] is None and back["back"]
    assert freed_found(pol, led, b) == []                 # the pass's own follow-up comes first
    b.tick(20)
    pass_(pol, reg, b, led)
    assert led.get("board:WX-7").data["admission"]["why"] == "A14: every WIP slot is held"
    assert led.get("board:WX-7").data["freed"]["back"] == back["back"] and freed_found(pol, led, b) == []
    b.move(second, "done")
    pass_(pol, reg, b, led)
    assert slot_moves(led, "WX-7") == ["admit", "freed", "block", "retake"] and freed_found(pol, led, b) == []
