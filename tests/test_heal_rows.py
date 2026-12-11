"""The default pack's heal rows for STK-4538's case kinds that had none, the default for a kind no row reads, and the
doctor's three grant kinds (STK-4996): each case kind heals by its row or goes on to the doctor and one daily digest; a
kind no row names goes on an hour after it was first seen, unless a person hears of it another way; `agents_differ`,
`unpushed_lands` and a command that only reads each run as the doctor only under its grant, on the ledger with it; and
the signed export carries the idle reading.

On a made team: test_doctor.py's, its doctor the agent Medic, on the default pack's heals.yml, and finding rows put on
the ledger as the watch's pass keeps them. Every name, command and time here is made up for the test."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from mandately.adapters.base import NOTICE_KINDS
from mandately.core import doctor, health, heals, idle, notify, policy, reactions, repeats, roles
from mandately.core.ledger import Row, SQLiteLedger
from mandately.evidence import export
from test_afterlift import CONDUCTOR
from test_doctor import MEDIC, Clinic, heal, team
from test_doctor_grants import Ward, acts, by_rule
from test_heals import CONTROL, found, issue, ledger
from test_intake import T0, mins

EIGHT = ("own_item_waits", "stale_waits", "finished_open", "idle_wakes", "ask_issues", "held_admissions",
         "asked_again", "freed_waits")


def granted(tmp_path, *lines: str):
    """test_doctor.py's team on the default pack's heals.yml, with `lines` as Medic's standing consent."""
    team(tmp_path, None)
    d = tmp_path / ".mandately-default"
    if lines:
        (d / "people.yml").write_text((d / "people.yml").read_text() + f"consent:\n  {MEDIC.id}:\n"
                                      + "".join(f'    - "{ln}"\n' for ln in lines))
    return policy.load(d), roles.load(d)


def run(pol, reg, led, board, n: float) -> dict:
    return reactions.run(board, pol, led, reg, mins(n), "wake", control_issue=CONTROL).done


# --- the eight case kinds ----------------------------------------------------------------------------------------------
def test_each_case_kind_has_a_row_of_the_default_pack_that_heals_it_or_sends_it_on_to_the_doctor_and_the_owner():
    pack = policy.load(policy.DEFAULT_PACK)
    rows = {k: r for r in pack.heals for k in r.kinds if k in EIGHT and not policy.catches(r)}
    assert set(rows) == set(EIGHT)
    assert {k: r.heal for k, r in rows.items()} == {
        "own_item_waits": "after own", "stale_waits": "clear wait", "finished_open": "wake", "idle_wakes": "escalate",
        "ask_issues": "close ask", "held_admissions": "escalate", "asked_again": "escalate", "freed_waits": "give work"}
    assert all(r.escalate == ("doctor", "owner") and r.rows[0]["why"] for r in rows.values())
    assert rows["finished_open"].wake == "Conductor"


def test_each_case_kind_heals_by_its_row_and_what_did_not_hold_reaches_the_doctor_and_one_digest(tmp_path):
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, CONTROL)
    issue(led, "WX-1", metadata={"waiting_on": "Ann: the copy"})
    issue(led, "WX-2", metadata={"waiting_on": "WX-3 to land"})
    issue(led, "WX-3", parent="WX-2")
    for key in ("WX-4", "WX-5", "WX-6", "WX-7", "WX-8", "WX-40"):
        issue(led, key)
    led.put(Row(id="ask:WX-4:1", kind="ask", state="answered", opened=T0, updated=T0, closed=T0, refs=["board:WX-4"],
                data={"child": "WX-40"}))
    rids = {"stale_waits": found(led, "stale_waits", "board:WX-1"),
            "own_item_waits": found(led, "own_item_waits", "board:WX-2"),
            "finished_open": found(led, "finished_open", "board:WX-4", holds="Its close waits on this: a phase's exit."),
            "ask_issues": found(led, "ask_issues", "board:WX-40", ask_row="ask:WX-4:1"),
            "freed_waits": found(led, "freed_waits", "board:WX-5"),
            "idle_wakes": found(led, "idle_wakes", "board:WX-6"),
            "held_admissions": found(led, "held_admissions", "board:WX-7"),
            "asked_again": found(led, "asked_again", "board:WX-8")}
    assert run(pol, reg, led, board, 1) == {"finding.open": 5}              # the five with an action of their own
    assert sorted(board.meta) == [("WX-1", {"waiting_on": ""}), ("WX-2", {"after": "WX-3", "waiting_on": ""})]
    assert board.closed == [("WX-40", None)]
    assert board.woken == [("WX-4", CONDUCTOR.id, "WX-4's items are all closed, and the watch has found its close held "
                                                  "since 09:00 UTC on 16 November. Its close waits on this: a phase's "
                                                  "exit. Do what it names, or record what it waits on with your "
                                                  "`note`'s `waits_on`.")]
    assert {k: led.get(r).state for k, r in rids.items()} == {
        **dict.fromkeys(("stale_waits", "own_item_waits", "finished_open", "ask_issues", "freed_waits"), "verifying"),
        **dict.fromkeys(("idle_wakes", "held_admissions", "asked_again"), "open")}
    assert run(pol, reg, led, board, 31) == {"finding.open": 1, "finding.escalated": 1}     # idle_wakes, half an hour on
    assert heals.verify(pol, led, reg, mins(32)) == (4, 4)                  # the 30-minute heals did not hold
    assert run(pol, reg, led, board, 61) == {"finding.open": 2, "finding.escalated": 6}
    assert heals.verify(pol, led, reg, mins(62)) == (1, 1)                  # finished_open's wake did not hold
    run(pol, reg, led, board, 63)
    assert {k: led.get(r).state for k, r in rids.items()} == dict.fromkeys(EIGHT, "escalated")
    assert sorted(ref for ref, who, _ in board.woken if who == MEDIC.id) == [
        "WX-1", "WX-2", "WX-4", "WX-40", "WX-5", "WX-6", "WX-7", "WX-8"]
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert text.startswith("Mandately could not fix 8 findings by itself")
    assert [k for k in EIGHT if f"`{k}` since 16 November 2026" not in text] == []


def test_stk_5240_stuck_work_wakes_the_conductor_in_the_pass_that_keeps_it_with_what_blocks_it(tmp_path):
    """STK-5143 waited 18.7 hours for `other_kinds`, whose doctor can only wake the Conductor: `stuck` wakes it in the
    first pass that reads the finding, with what blocks the work."""
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    blocks = ("It cannot close: its work landed and nothing holds its close, but no rule closes it: it closes by its "
              "items, and none of them is done.")
    rid = found(led, "stuck", "board:WX-1", blocks=blocks)
    assert run(pol, reg, led, board, 1) == {"finding.open": 1}
    assert board.woken == [("WX-1", CONDUCTOR.id, "WX-1 would stay open even if every wait it names ended, as the "
                                                  f"watch has found since 09:00 UTC on 16 November. {blocks} Do what "
                                                  "it names, or close it.")]
    assert led.get(rid).state == "verifying"


def test_stk_5240_review_work_quiet_with_no_change_wakes_the_conductor_by_its_machine_held_row(tmp_path):
    """Review work quiet with no open change that no review left standing had no `held` the `machine_held` row reads,
    so it waited the hour for `other_kinds`: it holds `review` now, and its row wakes the Conductor in the first pass
    that reads it (the reviewer acts on it)."""
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", state="in_review")
    holds = "Its close waits on its review, with no open change: review it, or send it back."
    rid = found(led, "machine_held", "board:WX-1", work="WX-1", state="in_review", held=[health.REVIEW], holds=holds)
    assert run(pol, reg, led, board, 1) == {"finding.open": 1}
    assert board.woken == [("WX-1", CONDUCTOR.id, "WX-1 has stood still in `in_review`, and no person's Inbox lists "
                                                  "it, as the watch has found since 09:00 UTC on 16 November. "
                                                  f"{holds} Do what it names, or record what it waits on with your "
                                                  "`note`'s `waits_on`.")]
    assert led.get(rid).state == "verifying" and led.get(rid).data["heal"] == "machine_held"


def test_a_closed_ask_whose_issue_closed_since_has_nothing_to_close(tmp_path):
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-40")
    led.put(Row(id="ask:WX-4:1", kind="ask", state="open", opened=T0, updated=T0, refs=["board:WX-4"],
                data={"child": "WX-40"}))
    rid = found(led, "ask_issues", "board:WX-40", ask_row="ask:WX-4:1")
    assert run(pol, reg, led, board, 1) == {"finding.open": 1} and board.closed == []
    assert [t.reason for t in led.transitions(rid) if t.rule == heals.HEALING] == [
        "The ask is still open, so WX-40 stays open."]


def own(pol, led, n: float) -> list[dict]:
    """The `own_item_waits` items a pass at minute `n` finds."""
    return next((f.data["items"] for f in health.check(pol, led, mins(n), T0) if f.kind == "own_item_waits"), [])


def test_a_wait_on_an_open_ask_under_the_work_heals_by_its_row_and_the_next_pass_finds_nothing_stk_5206(tmp_path):
    """STK-5141 waited on a person's reply to its open ask STK-5142, with nothing in its `after`: `after own` put the ask
    there and left the mark, which names the person asked, and the next pass found the same item again, so the doctor
    sorted it `wait` by hand. An open ask the work's `after` holds is a real wait, and the mark's words are context."""
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    wait = "ann's reply on the open ask WX-3 (eight moulds this week)"
    issue(led, "WX-2", metadata={"waiting_on": wait})
    issue(led, "WX-3", parent="WX-2", route={"kind": "ask"})
    assert own(pol, led, 1) == [{"row": "board:WX-2", "items": ["WX-3"]}]
    rid = found(led, "own_item_waits", "board:WX-2")
    assert run(pol, reg, led, board, 1) == {"finding.open": 1}
    assert board.meta == [("WX-2", {"after": "WX-3"})]                     # the mark names Ann, so it stays
    issue(led, "WX-2", metadata={"waiting_on": wait, "after": "WX-3"})    # the board's write, as the next pass reads it
    assert own(pol, led, 2) == []
    health.keep(pol, led, mins(2))
    assert led.get(rid).state == health.RESOLVED and heals.verify(pol, led, reg, mins(32)) == (0, 0)

    # STK-5129's shape: its `after` holds the ask already, and its mark names the ask and the person asked
    issue(led, "WX-5", metadata={"waiting_on": "ann's look on WX-6 (an open ask)", "after": "WX-4, WX-6"})
    led.put(Row(id="board:WX-4", kind="step", state="done", opened=T0, updated=T0, closed=T0, outcome="done"))
    issue(led, "WX-6", parent="WX-5", route={"kind": "ask"})
    assert own(pol, led, 3) == []

    # an item that is no ask stays found with its `after` holding it, as does an ask its `after` does not hold
    issue(led, "WX-7", metadata={"waiting_on": "ann, then WX-8 and WX-9", "after": "WX-8"})
    issue(led, "WX-8", parent="WX-7")
    issue(led, "WX-9", parent="WX-7", route={"kind": "ask"})
    assert own(pol, led, 4) == [{"row": "board:WX-7", "items": ["WX-8", "WX-9"]}]


def escalated(led, rid: str, by: str) -> None:
    """The finding row `rid` as the row `by` that sent it on leaves it."""
    led.put(Row(id=rid, kind="finding", state="escalated", opened=T0, updated=T0,
                data={**led.get(rid).data, "escalated": {"at": T0.isoformat(), "by": by, "roles": ["Doctor"],
                                                         "rights": ["owner"], "woke": ["Doctor"]}}))


def test_every_row_of_the_default_pack_names_what_the_doctor_may_do_by_hand():
    rows = policy.default_document("heals.yml")["heals"]
    assert [name for name, row in rows.items() if "by_hand" not in row or "clears_by" not in row] == []
    pack = {r.name: heals.by_hand(r) for r in policy.load(policy.DEFAULT_PACK).heals}
    assert {k: pack[k] for k in ("held_admissions", "asked_again", "agents_differ", "unpushed_lands",
                                 "other_kinds")} == {
        "held_admissions": (), "asked_again": ("wake Conductor",), "agents_differ": ("look again",),
        "unpushed_lands": (), "other_kinds": ()}            # what clears each, tests/test_clears_by*.py (STK-5364)


def test_look_again_on_agents_that_differ_drops_the_reading_so_the_next_pass_reads_the_board(tmp_path):
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, CONTROL)
    led.set_mark(reactions.DIFFER, json.dumps({"key": "Builder@abc", "read": T0.isoformat(), "differ": ["Builder"],
                                               "since": T0.isoformat()}))
    [got] = [f for f in health.check(pol, led, mins(1), T0) if f.kind == "agents_differ"]
    rid = found(led, "agents_differ", "", **got.data["facts"][""])
    escalated(led, rid, "agents_differ")
    r = heal(pol, reg, led, board, 2, issue=CONTROL, sort="upkeep", act="look again", says="pushed by hand")
    assert not r.error, r.text
    assert reactions.DIFFER not in led.marks(reactions.DIFFER) and health._agents_differ(led) is None
    r = heal(pol, reg, led, board, 3, issue=CONTROL, sort="upkeep", act="clear wait", says="x")
    assert r.error and "clears it by `look again` and `run agents_push`" in r.text


def test_close_ask_on_an_ask_asked_again_is_refused_as_it_finds_open_asks_only(tmp_path):
    """`asked_again` finds an ask still open, and `close ask` closes the issue of one that closed: it cleared nothing,
    so the row names it no more (STK-5364), and the tool refuses it naming the wake that clears it."""
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    for key in ("WX-8", "WX-80"):
        issue(led, key)
    q = {"needs": "decide", "shape": {"what": "Ship the copy as it is?"}}
    led.put(Row(id="ask:WX-8:1", kind="ask", state="answered", opened=mins(-9), updated=T0, closed=T0, refs=["board:WX-8"],
                data={**q, "by": "ann"}, outcome="yes"))
    led.put(Row(id="ask:WX-8:2", kind="ask", state="open", opened=mins(5), updated=mins(5), refs=["board:WX-8"],
                data={**q, "child": "WX-80"}))
    got = health._asked_again(led)
    assert got is not None and got.data["facts"] == {"board:WX-8": {"ask_row": "ask:WX-8:2"}}, got
    rid = found(led, "asked_again", "board:WX-8", **got.data["facts"]["board:WX-8"])
    escalated(led, rid, "asked_again")
    r = heal(pol, reg, led, board, 6, issue="WX-8", sort="upkeep", act="close ask", says="asked before")
    assert r.error and r.text == ("Refused, nothing changed: `close ask` does not clear `asked_again`: its row "
                                  "`asked_again` clears it by `wake Conductor`. Sort it so, or `person` or `defect` "
                                  "when none of them fits.")
    assert board.closed == []


# --- a kind no row reads -----------------------------------------------------------------------------------------------
def test_every_kind_is_read_by_a_row_of_the_default_pack_or_a_person_hears_of_it_another_way():
    pack = policy.load(policy.DEFAULT_PACK)
    read = {k for r in pack.heals for k in r.kinds}
    elsewhere = {*health.OPS, *health.TOLD, *health.LEVERS}
    assert [k for k in health.KINDS if k not in read and k not in elsewhere] == []
    assert not read & elsewhere and set(health.TOLD.values()) <= set(NOTICE_KINDS)
    assert set(health.LEVERS) <= set(health.KINDS) and set(health.TOLD) <= set(health.KINDS)
    [other] = [r for r in pack.heals if r.name == "other_kinds"]
    assert [r.name for r in pack.heals if policy.catches(r)] == ["other_kinds"]
    assert (other.heal, other.after_min, other.escalate) == ("escalate", 60, ("doctor", "owner"))
    assert other.kinds == tuple(k for k in health.KINDS if k not in elsewhere)   # each finding no other row reads
    assert other.rows[0]["when"][1] == policy.HEAL_UNREAD


def test_a_kind_no_row_reads_goes_to_the_doctor_an_hour_on_and_one_a_person_hears_of_elsewhere_does_not(tmp_path):
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    unfound = found(led, "unfound_passes", "board:WX-1")
    said, hold = found(led, "said", "found:import"), found(led, "control_hold")
    assert run(pol, reg, led, board, 59) == {}
    assert run(pol, reg, led, board, 61) == {"finding.open": 1, "finding.escalated": 1}
    assert led.get(unfound).state == "escalated" and led.get(unfound).data["escalated"]["by"] == "other_kinds"
    assert board.woken[-1][:2] == ("WX-1", MEDIC.id)
    assert (led.get(said).state, led.get(hold).state) == ("open", "open")
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert "- WX-1: `unfound_passes` since 16 November 2026 09:00 UTC. No rule fixes it." in text


def normal(led, kind: str, minutes: float, cause: str = "") -> None:
    """The normal time of `kind` for `cause` as the watch's last pass kept it (core.repeats `keep_normal`)."""
    led.set_mark(repeats.NORMAL, json.dumps({"kinds": {kind: {cause: {"min": minutes, "spells": 8, "own": 8,
                                                                       "longest": minutes}}}}))


def test_a_kind_no_row_reads_waits_its_normal_time_at_least_the_rows_hour_stk_5011(tmp_path):
    """`other_kinds` waits each kind's normal time from its own history, its `after_min` the floor: a kind that
    clears by itself within 3 hours is not sent on at 61 minutes, and its wake says how long it stood."""
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    unfound = found(led, "unfound_passes", "board:WX-1")
    normal(led, "unfound_passes", 180)
    assert run(pol, reg, led, board, 61) == {} and run(pol, reg, led, board, 179) == {}
    assert run(pol, reg, led, board, 181) == {"finding.open": 1, "finding.escalated": 1}
    reason = next(t.reason for t in led.transitions(unfound) if t.rule == heals.ESCALATED)
    assert reason.startswith("Nothing fixes unfound_passes by rule, and it has stood 3 h, past its normal time of 3 h. "
                             "It goes to the doctor role")
    said = board.woken[-1][2]
    assert "It has stood 3 h, past its normal time of 3 h." in said
    assert repeats.stood("unfound_passes", "", mins(0), mins(63), led) == "63 min, within its normal time of 3 h"
    #                         a row's own verify escalated it sooner (STK-5035: "63 min, past its normal time of 18 h")
    assert said.endswith("Its row lets you do nothing by hand: sort it `person` or `defect`.")   # no act clears every
    #                                                                     kind it reads (tests/test_clears_by_other_*.py)
    normal(led, "unfound_passes", 20)                    # under the row's hour: the hour stands
    other = found(led, "unfound_passes", "board:WX-2", 200)
    assert run(pol, reg, led, board, 230) == {} and run(pol, reg, led, board, 261) == {"finding.open": 1,
                                                                                     "finding.escalated": 2}
    assert any(w[2].startswith("No sort was recorded on it since your wake at 12:01 UTC") for w in board.woken)
    assert led.get(other).state == "escalated"


def test_a_row_of_its_own_may_wait_the_normal_time_at_least_min_open_min(tmp_path):
    row = ("heals:\n  unfound: {when: [finding_open, finding is unfound_passes], then: escalate, why: a pass nobody "
           "found, escalate: [doctor, owner], after_min: normal}\n")
    pol, reg = team(tmp_path, row)
    [mine] = [r for r in pol.heals if r.name == "unfound"]
    assert (mine.normal, mine.after_min) == (True, 0)
    assert [r.name for r in policy.load(policy.DEFAULT_PACK).heals if r.normal] == ["refused", "moves", "other_kinds"]
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    found(led, "unfound_passes", "board:WX-1")
    assert run(pol, reg, led, board, 29) == {}              # too little history: `repeats.min_open_min`, 30
    assert run(pol, reg, led, board, 31) == {"finding.open": 1, "finding.escalated": 1}
    found(led, "unfound_passes", "board:WX-2", 40)
    normal(led, "unfound_passes", 120)
    assert run(pol, reg, led, board, 75) == {} and run(pol, reg, led, board, 161)["finding.open"] == 1
    with pytest.raises(policy.PolicyError, match="is a number of minutes, 0 or more, or normal"):
        team(tmp_path / "wrong", row.replace("after_min: normal", "after_min: usual"))


def test_a_row_of_the_teams_own_takes_its_kind_from_the_default_and_off_turns_the_default_off(tmp_path):
    rows = ("heals:\n  unfound: {when: [finding_open, finding is unfound_passes], then: wake Conductor, why: a pass "
            "nobody found}\n  other_kinds: {off: true}\n")
    pol, reg = team(tmp_path / "own", rows.split("  other_kinds")[0])
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    twin = found(led, "unfound_passes", "board:WX-1")
    assert run(pol, reg, led, board, 61) == {"finding.open": 1}         # its own row woke the Conductor, and only it
    assert board.woken[-1][:2] == ("WX-1", CONDUCTOR.id) and led.get(twin).state == "verifying"
    assert [w[1] for w in board.woken] == [CONDUCTOR.id] and "escalated" not in led.get(twin).data
    pol, _ = team(tmp_path / "off", rows)
    assert [r.name for r in pol.heals if r.name == "other_kinds"] == []


def test_stk_5010_a_finding_its_kinds_row_leaves_out_goes_to_the_doctor_as_a_kind_no_row_names(tmp_path):
    """STK-5010's `machine_held` named nothing that held it ("No rule names what holds it."), so its row, which reads
    the ones that name their hold (`held in [...]`), read none of it: no wake, no doctor, no digest, for 19 hours. Now
    the row that reads `finding is other` takes it, as it takes a kind no row names; one its row reads stays its row's."""
    pol, reg = granted(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    issue(led, "WX-2")
    left = found(led, "machine_held", "board:WX-1", work="WX-1", state="built", holds="No rule names what holds it.")
    named = found(led, "machine_held", "board:WX-2", work="WX-2", state="built", held=["unpassed"],
                  holds="Its close waits on this: no change names it.")
    assert run(pol, reg, led, board, 59) == {"finding.open": 1}         # WX-2 by its own row; WX-1 waits the hour
    assert board.woken[-1][:2] == ("WX-2", CONDUCTOR.id) and led.get(named).data["heal"] != "other_kinds"
    assert run(pol, reg, led, board, 61) == {"finding.open": 1, "finding.escalated": 1}
    assert led.get(left).state == "escalated" and led.get(left).data["escalated"]["by"] == "other_kinds"
    assert board.woken[-1][:2] == ("WX-1", MEDIC.id)
    assert led.get(named).state != "escalated"


@pytest.mark.parametrize("row,refused", [
    ("{when: [finding_open, 'finding in [other, late]'], then: escalate, why: x, escalate: [owner]}",
     "`other` stands alone, as `finding is other`"),
    ("{when: [finding_open, finding is other], then: run mand_read, why: x}", "runs no command"),
])
def test_other_stands_alone_and_runs_no_command(tmp_path, row, refused):
    with pytest.raises(policy.PolicyError, match=refused):
        team(tmp_path, f"heals:\n  mine: {row}\n")


# --- the doctor's three grant kinds ------------------------------------------------------------------------------------
def test_agents_that_differ_are_named_from_the_reading(tmp_path):
    led = ledger()
    assert health._agents_differ(led) is None
    led.set_mark(reactions.DIFFER, json.dumps({"key": "Builder@abc", "read": T0.isoformat(), "differ": ["Builder"],
                                               "since": T0.isoformat()}))
    got = health._agents_differ(led)
    assert (got.kind, got.count, got.units, got.at, got.data) == (
        "agents_differ", 1, [], T0, {"names": ["Builder"], "facts": {"": {"marks": [reactions.DIFFER]}}})
    led.set_mark(reactions.DIFFER, json.dumps({"key": "", "read": T0.isoformat(), "differ": [], "since": None}))
    assert health._agents_differ(led) is None


@pytest.mark.parametrize("kind,subject,facts,command,words", [
    ("agents_differ", "", {}, "agents_push", ["mand", "agents", "push"]),
    ("unpushed_lands", "board:WX-3", {"repo": "wexby/api", "sha": "18c281ec" * 5}, "land_push",
     ["mand", "runner", "land", "--issue", "WX-3", "--sha", "18c281ec" * 5, "--repository", "wexby/api"]),
])
def test_a_grant_only_command_runs_as_the_doctor_by_its_row_and_with_no_grant_runs_nothing_and_asks_nobody(
        tmp_path, kind, subject, facts, command, words):
    """Its row runs it as the doctor at once, with no run of the doctor's agent, its act on the ledger citing the grant.
    With no grant nothing runs and nobody is asked (the team's own rules ask the person: core.permits, the `agents`
    reaction); the heal says so, and the finding goes on to the doctor and the owner when it did not clear."""
    pol, reg = granted(tmp_path, f"action: heal {command} on {kind}")
    assert pol.heal_commands[command].grant_only
    led, board = ledger(), Ward()
    issue(led, CONTROL)
    issue(led, "WX-3")
    rid = found(led, kind, subject, **facts)
    by_rule(pol, reg, led, board, 1)
    [act] = acts(led)
    assert (act.data["agent"], act.data["words"], act.data["grant"], act.data["rule"], act.data["finding"]) == (
        MEDIC.id, words, f"action: heal {command} on {kind}", kind, rid)
    assert board.asked == [] and board.filed == [] and board.woken == []
    assert [t.data["grant"] for t in led.transitions(rid) if t.rule == doctor.RULE] == [f"action: heal {command} on {kind}"]
    pol, reg = granted(tmp_path / "none")
    led, board = ledger(), Ward()
    issue(led, CONTROL)
    issue(led, "WX-3")
    rid = found(led, kind, subject, **facts)
    by_rule(pol, reg, led, board, 1)
    assert acts(led) == [] and board.asked == [] and board.filed == []
    assert [t.reason for t in led.transitions(rid) if t.rule == heals.HEALING] == [
        f"{command} runs only as the doctor under its grant, and no grant names it on {kind}, so nothing runs."]
    verify = next(r for r in pol.heals if r.name == kind).verify_min
    assert heals.verify(pol, led, reg, mins(1 + verify)) == (1, 1) and led.get(rid).state == "escalated"


def test_the_doctor_runs_a_grant_only_command_by_hand_only_under_its_grant(tmp_path):
    sha = "18c281ec" * 5
    led = ledger()
    issue(led, "WX-3")
    pol, reg = granted(tmp_path, "action: heal land_push on unpushed_lands")
    board = Clinic()
    rid = found(led, "unpushed_lands", "board:WX-3", repo="wexby/api", sha=sha)
    led.put(Row(id=rid, kind="finding", state="escalated", opened=T0, updated=T0,       # as a row that went on leaves it
                data={**led.get(rid).data, "escalated": {"at": T0.isoformat(), "by": "unpushed_lands",
                                                         "roles": ["Doctor"], "rights": ["owner"], "woke": ["Doctor"]}}))
    r = heal(pol, reg, led, board, 2, issue="WX-3", sort="upkeep", act="run land_push --force", says="land it")
    assert r.error and "only a command that reads (`reads: true`) takes words of yours" in r.text
    r = heal(pol, reg, led, board, 2, issue="WX-3", sort="upkeep", act="run land_push", says="its App may not push it")
    assert not r.error, r.text
    [act] = acts(led)
    assert act.data["words"] == ["mand", "runner", "land", "--issue", "WX-3", "--sha", sha, "--repository", "wexby/api"]
    assert act.data["grant"] == "action: heal land_push on unpushed_lands" and act.data["finding"] == rid
    pol, reg = granted(tmp_path / "none")
    r = heal(pol, reg, led, board, 3, issue="WX-3", sort="upkeep", act="run land_push", says="land it")
    assert r.error and "no grant names land_push on `unpushed_lands`" in r.text


def test_a_command_that_only_reads_runs_on_any_kind_under_a_grant_on_any_and_never_writes(tmp_path):
    pol, reg = granted(tmp_path, "action: heal mand_read on any")
    assert pol.heal_commands["mand_read"].reads and "alerts" not in pol.heal_commands["mand_read"].objects
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    issue(led, "WX-2")
    found(led, "twins", "board:WX-1")
    run(pol, reg, led, board, 61)
    r = heal(pol, reg, led, board, 63, issue="WX-1", sort="upkeep", act="run mand_read ledger --kind ask --open",
             says="what asks are open")
    assert not r.error, r.text
    [act] = acts(led)
    assert (act.data["words"], act.data["grant"]) == (["mand", "ledger", "--kind", "ask", "--open"],
                                                      "action: heal mand_read on any")
    for words, why in (("health --push", "`--push` makes it write"), ("health --pu", "`--pu` makes it write"),
                       ("health --p", "`--p` makes it write"), ("health --pus=1", "`--pus=1` makes it write"),
                       ("agents push", "`mand agents` is none of the verbs that only read")):
        found(led, "twins", "board:WX-2")
        r = heal(pol, reg, led, board, 64, issue="WX-1", sort="upkeep", act=f"run mand_read {words}", says="x")
        assert r.error and why in r.text, r.text
    pol, reg = granted(tmp_path / "kind", "action: heal mand_read on cracks")     # a grant on one kind: that kind
    assert doctor.grant("mand_read", "cracks", pol, MEDIC.id, True) and \
        not doctor.grant("mand_read", "twins", pol, MEDIC.id, True)


@pytest.mark.parametrize("lines,refused", [
    (["action: heal agents_push on any"], "only a command that reads"),
])
def test_only_a_command_that_reads_is_granted_on_any(tmp_path, lines, refused):
    with pytest.raises(policy.PolicyError, match=refused):
        granted(tmp_path, *lines)


def test_a_command_that_says_it_reads_runs_a_mand_verb_that_only_reads(tmp_path):
    for run_, refused in (("tools/look.sh", "it runs no `mand`"), ("mand agents push", "is none of the verbs"),
                          ("mand health --push", "`--push` makes it write"),
                          ("mand health --pu", "`--pu` makes it write"), ("mand health --p", "`--p` makes it write")):
        with pytest.raises(policy.PolicyError, match=refused):
            team(tmp_path / run_.replace(" ", "_").replace("/", "_"),
                 f"commands:\n  look: {{run: '{run_}', reads: true}}\nheals: {{}}\n")
    with pytest.raises(policy.PolicyError, match="object lists the kinds"):
        team(tmp_path / "noobject", "commands:\n  look: {run: tools/look.sh}\nheals: {}\n")


def test_no_start_of_a_writing_flag_passes_as_a_read_since_the_parser_takes_it_for_the_flag():
    from mandately.cli import parser
    for flag in policy.HEAL_WRITES:
        for end in range(3, len(flag) + 1):
            word = flag[:end]
            assert parser().parse_args(["health", word]).push, word     # `mand health --pu` pushes
            assert policy.reads_only(["mand", "health", word]) == f"`{word}` makes it write"
    assert policy.reads_only(["mand", "health", "--json", "--hours", "6"]) is None


# --- the idle reading in the export ------------------------------------------------------------------------------------
def test_each_idle_minute_has_its_reason_and_the_signed_export_carries_the_day_and_the_finding():
    led, at = SQLiteLedger(), T0
    got = [idle.Idle("agent-b", "Builder", work=[{"key": "WX-1", "request": "WX-1", "waits": "slot"},
                                                 {"key": "WX-2", "request": "WX-2", "waits": "admit"}]),
           idle.Idle("agent-p", "Planner", work=[{"key": "WX-3", "request": "WX-3", "waits": "slot"}]),
           idle.Idle("agent-t", "Tester", held={"park": ["WX-4"]})]
    idle.record(led, at + timedelta(minutes=10), got, at)
    day = idle.minutes(led, at.date().isoformat())
    assert day == {"agent-b": {"role": "Builder", "idle": 10.0, "held": {}, "waits": {"admit": 10.0}},
                   "agent-p": {"role": "Planner", "idle": 10.0, "held": {}, "waits": {"slot": 10.0}},
                   "agent-t": {"role": "Tester", "idle": 0, "held": {"park": 10.0}}}
    led.put(Row(id="finding:idle_with_work:agent:agent-b", kind="finding", state="open", opened=at, updated=at,
                data={"kind": "idle_with_work", "subject": "agent:agent-b"}))
    body = export.body(led)
    assert json.loads(body["marks"][f"{idle.MARK}{at.date().isoformat()}"]) == day
    assert [a["agent"] for a in json.loads(body["marks"][idle.NOW])] == ["agent-b", "agent-p", "agent-t"]
    assert [r["id"] for r in body["rows"] if r["kind"] == "finding"] == ["finding:idle_with_work:agent:agent-b"]
    assert set(body["marks"]) == {f"{idle.MARK}{at.date().isoformat()}", idle.NOW}
