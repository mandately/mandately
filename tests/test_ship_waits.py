"""A pinned ship waits on its release candidate (STK-3458): with ship.yml `pin` and a `candidate` row, the departure asks
for no `ship` until every release candidate it fixed has passed, and says why meanwhile; a FAIL asks nobody and ends
nothing: the train's place waits, reading why, and the row's `wake` role is told once on the train's issue, with the
verdict's lines and what to do; a check with no verdict `stall_min` past its start and its `timeout` tells that role
too, once for each run of it (a re-run counts from its own start, STK-4361). A waiting train ends on a person's
`hold`, on a `repin` (whose ask then follows the new pin's pass), or when the next departure fixes a new pin, each with
one line. A check that owes a re-run keeps its mark while its train waits, and the re-run is dropped with one line once
the train no longer waits. A deploy that goes after another reads the state its first one ended in for the whole
repository, so its word ends.

The control plane is the spec: tools/shipper.py:3503-3519 (no ask until the release candidate passed, `ask_why`),
:2101-2139 candidate_state ("(FAILED; the Conductor has it)"), tools/boxminter.py:3150-3166 and :3217-3229 (a FAIL
mentions the Conductor on the train's issue), policy/lifecycle.yml:575 (the 45-minute stall), boxminter.py:1025-1027,
:1138-1145 and :1245-1251 (a train's owed re-run runs while it is open). Through `watch.run_once` with the stand-ins of
tests/test_integrator_shipper.py; no test touches the network."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from conftest import aged, blanked
from fake_cloud import FakeCloud
from mandately.core import boxes, minter, policy, shipper, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from fake_http import T0
from test_candidate import BoxForge, verdict
from test_departure import Team, depart, run as on_control, team  # noqa: F401 - team: a fixture
from test_integrator_shipper import (ANN, APP_AFTER_WEB, M, N, A, Forge, HubForge, at, both_paths, dispatched, hub,  # noqa: F401
                                     merged_c, pol, run, trains, with_ship)  # pol, with_ship: fixtures

CONDUCTOR = Actor("multica-agent:a-cond", "Conductor", "agent")
PIN = "pin: true\n"
ROW = "candidate:\n  - {verify: 'bash check.sh', wait_min: 240, wake: Conductor, stall_min: 45}\n"
UNIT = "candidate:wx/api"


class Crew(Team):
    """The departure tests' board (WX-21 class C, WX-22 class D, WX-23 class A, the control issue WX-1), with the
    agent that acts as the Conductor in the default pack's register."""

    def people(self):
        return [*super().people(), CONDUCTOR]


def failed(led, name: str, minutes: float, lines: list[str] | None = None) -> None:
    """The Minter's FAIL for the candidate the mark `name` asks for, as its pass records it, with the lines it keeps
    for the Shipper's wake (`minter.failed_lines`)."""
    verdict(led, name, False, minutes)
    want = minter.candidate_want(name, json.loads(led.marks(minter.CANDIDATE)[name]))
    row = led.get(f"box:{name}/1")
    row.data.update(name="mandately-box1", verdict={"key": want.key, "sha": want.sha, "passed": False,
                                                    "lines": lines or ["`bash check.sh`, exit 1."]})
    led.put(row)


def later_fix(forge, minutes: float) -> None:
    """WX-23's change (class A, which waits for a `ship`) merges as N: main moves past M."""
    forge.pr(23, minutes - 0.5, A, issue="WX-23")
    forge.landed(23, minutes, N, "WX-23")


def asks_on(board) -> list[str]:
    return [t for _, t, _ in board.comments if t.startswith("ASK (")]


def place(led) -> dict:
    return trains(led)[0].data["repos"]["wx/api"]


def told(led, issue: str) -> list[str]:
    return [t.reason for t in led.transitions(f"board:{issue}") if t.rule == "shipper.told"]


# --- the departure waits for the pass ---------------------------------------------------------------------------------
def test_a_pinned_departure_asks_for_no_ship_until_its_release_candidate_passed(with_ship):
    pol = with_ship(PIN + ROW)
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)                                          # WX-21, class C, as M
    on_control(pol, led, board, forge, 6)
    got = depart(pol, led, board, forge, 7)
    why = "Not asking for a `ship` yet: waiting for the release candidate check of wx/api at 1111111."
    assert (got.asked, got.waits, asks_on(board)) == (False, why, [])
    held = json.loads(led.marks(minter.CANDIDATE)[UNIT])
    assert (held["sha"], held["issue"], held["word"]) == (M, "WX-1", f"{shipper.DEPARTURE}{at(7).isoformat()}")
    assert shipper.not_asking(led) == why
    from mandately.cli import overview
    assert next(w for w in overview.words(pol, led, "ann", "WX-1", at(7)) if w["word"] == "ship")["why"] == why
    assert [t.reason for t in led.transitions("board:WX-1") if t.rule == "shipper.waiting"] == [why]
    assert depart(pol, led, board, forge, 8).waits == why    # the same commit: it stands
    on_control(pol, led, board, forge, 9)
    assert asks_on(board) == []
    verdict(led, UNIT, True, 10)
    on_control(pol, led, board, forge, 11)
    [text] = asks_on(board)
    assert text.startswith("ASK (ship): Merged work waits for a `ship`: 1 request.")
    [ask] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert ask.data["pin"] == {"wx/api": M} and led.marks(shipper.ASKING) == {} and shipper.not_asking(led) is None
    board.say(12, "ship all", ANN, ref="WX-1")
    on_control(pol, led, board, forge, 13)
    assert forge.deploys == ["wx/api"]


def test_mand_departure_says_why_it_asks_nothing_yet(team, capsys):  # noqa: F811
    from mandately import cli
    from test_departure import CONNECTIONS
    root, board, _ = team
    (root / ".mandately" / "connections.yml").write_text(CONNECTIONS.format(writes="true"))
    (root / ".mandately" / "ship.yml").write_text(PIN + ROW)
    assert cli.main(["-C", str(root), "departure", "--unmerged"]) == 0
    assert capsys.readouterr().out.strip() == (
        "Waiting for a `ship`: WX-21 and WX-23. Not asking for a `ship` yet: waiting for the release candidate check "
        "of wx/api at 2222222. The watch posts the ask on WX-1 once they passed.")
    assert asks_on(board) == []


def test_a_word_said_before_the_pass_stands_and_takes_the_departures_commit(with_ship):
    """The test ship of 13 November 2026 in small: the word came while the check ran, unasked, and the deploy followed
    the pass; main moved meanwhile, and the word still ships the departure's commit."""
    pol = with_ship(PIN + ROW)
    fake, gh = hub(flows={"wx/api": [{"workflow": "deploy.yml", "inputs": {"sha": "{sha}"}}]})
    board, forge, led = Crew(), HubForge(gh), SQLiteLedger()
    merged_c(forge)
    on_control(pol, led, board, forge, 6)
    assert depart(pol, led, board, forge, 7).waits
    board.say(8, "ship all", ANN, ref="WX-1")                # unasked, on the control issue
    later_fix(forge, 9)
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    on_control(pol, led, board, forge, 10)
    assert dispatched(fake) == [] and json.loads(led.marks("ship:")[f"ship:b:8"])["pin"] == {"wx/api": M}
    verdict(led, UNIT, True, 11)
    on_control(pol, led, board, forge, 12)
    assert dispatched(fake) == [("deploy.yml", {"ref": "main", "inputs": {"sha": M}})] and asks_on(board) == []


def test_a_departure_whose_candidate_failed_asks_nobody_and_tells_the_conductor_once(with_ship):
    pol = with_ship(PIN + ROW)
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    on_control(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    failed(led, UNIT, 9, ["`bash check.sh`, exit 1.", "FAILED tests/test_pdf.py::test_shape", "1 failed, 30 passed"])
    on_control(pol, led, board, forge, 10)
    on_control(pol, led, board, forge, 11)
    v = pol.version[:8]
    assert board.woken == [("WX-1", CONDUCTOR.id,
                            "The release candidate of wx/api at 1111111 FAILED its box check on box mandately-box1. Its "
                            "deploy waits, and nobody is asked for a `ship` while it is red.\n"
                            f"> Verified on box: FAIL (exit 1) for wx/api@{M[:12]}\n"
                            "> `bash check.sh`, exit 1.\n> FAILED tests/test_pdf.py::test_shape\n> 1 failed, 30 passed\n"
                            "Fix what failed and land it, then ask a person who holds `ship` for a `repin` on WX-1, "
                            "which checks main as it is then; or send the change that broke it back to its worker. The "
                            f"whole verdict is on WX-1. (ship.candidate@{v})")]
    assert asks_on(board) == []
    assert shipper.not_asking(led) == ("Not asking for a `ship` yet: the release candidate check of wx/api at 1111111 "
                                       "FAILED, and the Conductor has it.")
    assert told(led, "WX-1") == ["Woke the Conductor on WX-1: the release candidate of wx/api at 1111111 FAILED its box "
                                 "check."]
    later_fix(forge, 12)                                     # the fix lands; a person re-pins the departure
    board.say(13, "repin", ANN, ref="WX-1")
    on_control(pol, led, board, forge, 14)
    assert json.loads(led.marks(minter.CANDIDATE)[UNIT])["sha"] == N and asks_on(board) == []
    assert board.comments[-1][1] == ("Re-pinned the departure's commit to 2222222 by ann: its ask for a `ship` follows "
                                     "the release candidate's pass there.")
    verdict(led, UNIT, True, 15)
    on_control(pol, led, board, forge, 16)
    [ask] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert ask.data["pin"] == {"wx/api": N} and ask.data["named"] == ["WX-21", "WX-23"]


# --- a word whose candidate failed ------------------------------------------------------------------------------------
def word_failed(with_ship, text: str = PIN + ROW):
    pol = with_ship(text)
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 7)
    failed(led, UNIT, 8)
    run(pol, led, board, forge, 9)
    run(pol, led, board, forge, 10)
    return pol, board, forge, led


def test_a_pinned_words_failed_candidate_waits_tells_the_conductor_on_the_trains_issue_and_asks_nobody(with_ship):
    pol, board, forge, led = word_failed(with_ship)
    [train] = trains(led)
    assert (train.state, train.closed) == ("stopped", None)
    assert place(led)["why"] == "Waiting for the release candidate: it FAILED at 1111111, and the Conductor has it."
    assert place(led)["waits"] is True and place(led)["checks"][-1]["result"] == "failed"
    [(issue, agent, text)] = board.woken
    assert (issue, agent) == ("WX-21", CONDUCTOR.id) and "`repin` on WX-21" in text
    assert asks_on(board) == [] and led.marks("ship:")       # the word stands for the places not started
    assert [t.reason for t in led.transitions(train.id) if t.rule == "shipper.told"] == []
    assert told(led, "WX-21") == ["Woke the Conductor on WX-21: the release candidate of wx/api at 1111111 FAILED its "
                                  "box check."]
    assert led.marks(minter.CANDIDATE) == {}                 # judged: a later `ready` brings no box for it


def test_a_repin_ends_the_waiting_train_and_its_ask_follows_the_new_pins_pass(with_ship):
    pol, board, forge, led = word_failed(with_ship)
    later_fix(forge, 11)
    board.say(12, "repin")
    run(pol, led, board, forge, 13)
    assert place(led)["why"] == "Re-pinned to 2222222 by ann: a new `ship` ships it." and trains(led)[0].closed
    assert asks_on(board) == [] and led.marks("ship:") == {}
    verdict(led, UNIT, True, 14)
    run(pol, led, board, forge, 15)
    [text] = asks_on(board)
    assert text.startswith(f"ASK (ship): again, re-pinned (ann at {at(12):%H:%M} UTC): it ships 2222222 now.")
    # the re-pin's ask carries the ship summary too (review of STK-4844, 6), in its text and on its row
    assert "Details: What this `ship` deploys, as the ledger read at " in text and "- Escapes so far: " in text
    [row] = [r for r in led.rows(kind="ask") if r.closed is None and r.data.get("pin") and r.data.get("summary")]
    assert row.data["summary"]["requests"] and "- The train: " in text


def ask_issue(board, key: str = "WX-40") -> str:
    """An ask's own issue under the control issue WX-1, as a departure's ask is filed (lifecycle.yml `asks.metadata`)."""
    board.said.append(Event("board", "issue.created", T0, key, ANN,
                            {"status": "todo", "title": "WX-1 ask: ship", "parent": "WX-1",
                             "metadata": {"ledger_kind": "ask"}}, id=f"b:{key}"))
    return key


def test_a_hold_on_the_trains_issue_ends_the_waiting_train_with_its_line(with_ship):
    """A word said on an ask's own issue under the control issue: that ask issue is its train's issue, where a `hold`
    after the FAIL ends the train. A `hold` on a request the word carries makes it wait for a `ship` again, as for any
    word."""
    pol = with_ship(PIN + ROW)
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    asked = ask_issue(board)
    merged_c(forge)
    board.say(6, "ship all", ANN, ref=asked)
    on_control(pol, led, board, forge, 7)
    failed(led, UNIT, 8)
    on_control(pol, led, board, forge, 9)
    assert [(r, a) for r, a, _ in board.woken] == [(asked, CONDUCTOR.id)]
    board.say(11, "hold", ANN, ref=asked)
    on_control(pol, led, board, forge, 12)
    assert place(led)["why"] == "The deploy of wx/api is held: its release candidate at 1111111 FAILED, and ann said " \
                                "`hold`."
    assert trains(led)[0].closed and led.marks("ship:") == {} and len(board.woken) == 1 and asks_on(board) == []


def test_a_hold_on_the_control_issue_stops_agents_and_ends_no_waiting_train(with_ship):
    """On the control issue `hold` is the lever that stops agents getting new work (core.control), not a word about a
    train: a departure that waits for its pass, and a train whose word was said there and whose check FAILED, both go
    on waiting; only a `repin` or the next departure ends them."""
    from mandately.core import control
    pol = with_ship(PIN + ROW)
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    on_control(pol, led, board, forge, 6)
    why = depart(pol, led, board, forge, 7).waits
    board.say(8, "hold", ANN, ref="WX-1")
    on_control(pol, led, board, forge, 9)
    assert control.levers("WX-1", led).held is not None                 # the lever stands, as before
    assert shipper.not_asking(led) == why and led.marks(shipper.ASKING)
    assert [t.rule for t in led.transitions("board:WX-1") if t.rule == "shipper.waiting"] == ["shipper.waiting"]

    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship all", ANN, ref="WX-1")
    on_control(pol, led, board, forge, 7)
    failed(led, UNIT, 8)
    on_control(pol, led, board, forge, 9)
    board.say(11, "hold", ANN, ref="WX-1")
    on_control(pol, led, board, forge, 12)
    assert control.levers("WX-1", led).held is not None
    assert place(led)["why"] == "Waiting for the release candidate: it FAILED at 1111111, and the Conductor has it."
    assert trains(led)[0].closed is None and led.marks("ship:")


def test_the_next_departure_supersedes_a_train_waiting_on_a_failed_candidate_with_one_line(with_ship):
    pol, board, forge, led = word_failed(with_ship)
    later_fix(forge, 11)
    on_control(pol, led, board, forge, 12)
    got = depart(pol, led, board, forge, 13)
    assert got.waits == "Not asking for a `ship` yet: waiting for the release candidate check of wx/api at 2222222."
    run(pol, led, board, forge, 14)
    run(pol, led, board, forge, 15)
    line = f"Superseded by the departure of {at(13).day} {at(13):%B %H:%M} UTC, which ships 2222222."
    assert [t for r, t, _ in board.comments if r == "WX-21"] == [f"{line} This train starts nothing more."]
    assert place(led)["why"] == line and trains(led)[0].closed and led.marks("ship:") == {}
    assert led.marks(shipper.SUPERSEDED) == {}
    assert json.loads(led.marks(minter.CANDIDATE)[UNIT])["sha"] == N    # the new departure's check


def test_an_unpinned_words_failed_candidate_still_stops_and_asks_as_it_did(with_ship):
    pol, board, forge, led = word_failed(with_ship, ROW)
    assert trains(led)[0].state == "failed" and len(asks_on(board)) == 1 and board.woken == []


# --- the stall --------------------------------------------------------------------------------------------------------
def test_a_check_with_no_verdict_45_minutes_past_its_start_and_its_timeout_tells_the_conductor_once(with_ship):
    """A check may run 25 minutes by default (1,500 seconds); 45 more and the Conductor hears, once per check."""
    pol = with_ship(PIN + ROW)
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 7)                           # the check is asked for; no box starts it here
    run(pol, led, board, forge, 76)
    assert board.woken == []
    run(pol, led, board, forge, 78)
    run(pol, led, board, forge, 80)
    v = pol.version[:8]
    assert board.woken == [("WX-21", CONDUCTOR.id,
                            "The release candidate of wx/api at 1111111 has no box verdict 71 minutes after Mandately "
                            "asked for it, and no box has started it: its check may run 25 minutes, and it is 45 "
                            "minutes past that. Find out why: the box, its setup or the check itself. Its deploy "
                            f"waits, and nobody is asked for a `ship` until a check passes. (ship.candidate@{v})")]
    assert trains(led)[0].state == "riding" and asks_on(board) == []


@pytest.mark.parametrize("how", ["id", "blank", "aged"])
def test_a_check_that_started_on_a_box_counts_its_stall_from_its_start(with_ship, tmp_path, how):
    """STK-3335: the start the stall counts from is the box's `minter.started` record of this check, found by the key
    in its data (as `minter._begin` records it): with no value in its event id, or from the same ledger made old and
    migrated, alike."""
    pol = with_ship(PIN + ROW)
    board, forge, led = Crew(), Forge(), SQLiteLedger(tmp_path / "ledger.db")
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 7)
    want = minter.candidate_want(UNIT, json.loads(led.marks(minter.CANDIDATE)[UNIT]))
    row = Row(f"box:{UNIT}/1", "box", "up", at(30), at(30), refs=[f"git:{UNIT}", f"board:{want.issue}"],
              data={"issue": want.issue, "name": "mandately-box1"})
    led.put(row)
    led.record(Transition(row.id, at(30), "up", "mandately", "bot", from_state="up", event=f"box:{want.key}#started:1",
                          verdict="record", rule="minter.started", data={"key": want.key, "n": 1}))
    if how != "id":
        led = (blanked if how == "blank" else aged)(led, tmp_path / "copy.db")
    run(pol, led, board, forge, 99)                          # 69 minutes after its start: not yet
    assert board.woken == []
    run(pol, led, board, forge, 101)
    v = pol.version[:8]
    assert board.woken == [("WX-21", CONDUCTOR.id,
                            "The release candidate of wx/api at 1111111 has no box verdict 71 minutes after its check "
                            "started on box mandately-box1: its check may run 25 minutes, and it is 45 minutes past "
                            "that. Find out why: the box, its setup or the check itself. Its deploy waits, and nobody "
                            f"is asked for a `ship` until a check passes. (ship.candidate@{v})")]


def test_stk_4327_a_repinned_departures_stall_counts_from_the_repin_not_the_departure(with_ship, monkeypatch):
    """Train STK-4317 in small: its departure asked for the check at 17:30 (minute 7), the check FAILED, and a `repin`
    at 21:00 (minute 217) moved the pin. At 21:16 the stall counted from 17:30 and woke the Conductor while the new box
    was being readied, using up the new pin's stall wake. The new pin's check may run 180 minutes, plus 45: nobody is
    woken before 00:45, and at 00:46, with no box started, once, about the new commit."""
    monkeypatch.setattr(minter, "MAX_VERIFY_TIMEOUT", minter.MAX_CANDIDATE_TIMEOUT)   # its 10,800 s, as one part here
    pol = with_ship(PIN + "candidate:\n  - {verify: 'bash check.sh', timeout: 10800, wait_min: 240, wake: Conductor, "
                    "stall_min: 45}\n")
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    on_control(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    failed(led, UNIT, 206)
    on_control(pol, led, board, forge, 207)
    assert [text.split(" FAILED")[0] for _, _, text in board.woken] == ["The release candidate of wx/api at 1111111"]
    later_fix(forge, 210)
    board.say(216.8, "repin", ANN, ref="WX-1")
    on_control(pol, led, board, forge, 217)
    assert {k: json.loads(led.marks(minter.CANDIDATE)[UNIT])[k] for k in ("sha", "timeout")} == {"sha": N,
                                                                                                "timeout": 10800}
    [rec] = [json.loads(v) for v in led.marks(shipper.ASKING).values()]
    assert rec["at"] == at(7).isoformat()                    # the departure's own time still orders and reads holds
    for minutes in (233, 300, 441):                          # 21:16, the false wake's time, up to 00:44
        on_control(pol, led, board, forge, minutes)
        assert len(board.woken) == 1, minutes
    on_control(pol, led, board, forge, 443)                  # 00:46
    on_control(pol, led, board, forge, 450)
    v = pol.version[:8]
    assert board.woken[1:] == [("WX-1", CONDUCTOR.id,
                                "The release candidate of wx/api at 2222222 has no box verdict 226 minutes after "
                                "Mandately asked for it, and no box has started it: its check may run 180 minutes, and "
                                "it is 45 minutes past that. Find out why: the box, its setup or the check itself. Its "
                                "deploy waits, and nobody is asked for a `ship` until a check passes. "
                                f"(ship.candidate@{v})")]
    assert asks_on(board) == []


def rechecked(board, minutes: float, value: str, ref: str = "WX-21") -> None:
    """A person gives `recheck` a new value on the request `ref`, which the release candidate carries: a new check."""
    board.said.append(Event("board", "issue.edited", at(minutes), ref, ANN,
                            {"action": "metadata_updated", "metadata": {"recheck": value}}, id=f"m:{ref}:{minutes}"))


@pytest.mark.parametrize("how", ["departure", "word"])
def test_stk_4947_a_new_recheck_counts_its_checks_stall_from_its_own_ask(with_ship, monkeypatch, how):
    """Train STK-4902 in small: its departure asked for the check at 17:30 (minute 7), the check FAILED, and at 23:45
    a new `recheck` on a request it carries made a new check. Its stall counted from the departure and woke the
    Conductor 50 seconds later, using up the new check's one stall wake. Whatever makes the key new counts from its own
    ask: nobody is woken before the new check's 180 minutes plus 45, then once, about it. A `ship` word's place, whose
    check a new `recheck` changes before any verdict, counts alike."""
    monkeypatch.setattr(minter, "MAX_VERIFY_TIMEOUT", minter.MAX_CANDIDATE_TIMEOUT)
    pol = with_ship(PIN + "candidate:\n  - {verify: 'bash check.sh', timeout: 10800, wait_min: 600, wake: Conductor, "
                    "stall_min: 45}\n")
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    if how == "departure":
        on_control(pol, led, board, forge, 6)
        depart(pol, led, board, forge, 7)
        failed(led, UNIT, 206)
        on_control(pol, led, board, forge, 207)
        assert [text.split(" FAILED")[0] for _, _, text in board.woken] == ["The release candidate of wx/api at 1111111"]
    else:
        board.say(6, "ship")
        on_control(pol, led, board, forge, 7)
    rechecked(board, 216.8, "fresh-box-1")
    on_control(pol, led, board, forge, 217)
    held = json.loads(led.marks(minter.CANDIDATE)[UNIT])     # the same commit, a new check
    assert (held["sha"], held["recheck"]) == (M, "fresh-box-1")
    before = len(board.woken)
    for minutes in (218, 233, 300, 441):                     # 232: the departure's 225 minutes; up to 225 after 217
        on_control(pol, led, board, forge, minutes)
        assert len(board.woken) == before, minutes
    on_control(pol, led, board, forge, 443)
    on_control(pol, led, board, forge, 450)
    v = pol.version[:8]
    assert board.woken[before:] == [("WX-1" if how == "departure" else "WX-21", CONDUCTOR.id,
                                     "The release candidate of wx/api at 1111111 has no box verdict 226 minutes after "
                                     "Mandately asked for it, and no box has started it: its check may run 180 "
                                     "minutes, and it is 45 minutes past that. Find out why: the box, its setup or the "
                                     "check itself. Its deploy waits, and nobody is asked for a `ship` until a check "
                                     f"passes. (ship.candidate@{v})")]


@pytest.mark.parametrize("how", ["started", "due"])
def test_stk_4361_a_reruns_stall_counts_from_its_own_start_and_wakes_once(with_ship, monkeypatch, how):
    """Train STK-4318 in small: the first run started on its box at minute 30 and failed on a spec that may be a flake,
    and its re-run started at minute 165, 135 later. At minute 256 (226 after the first start) the first run's clock
    woke the Conductor while the re-run had 135 minutes to go. The re-run counts its own 180 minutes plus 45: nobody is
    woken before minute 390, then once. A re-run owed and due at 165 that no box has started counts from 165 alike."""
    monkeypatch.setattr(minter, "MAX_VERIFY_TIMEOUT", minter.MAX_CANDIDATE_TIMEOUT)
    pol = with_ship(PIN + "candidate:\n  - {verify: 'bash check.sh', timeout: 10800, wait_min: 600, wake: Conductor, "
                    "stall_min: 45}\n")
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 7)
    want = minter.candidate_want(UNIT, json.loads(led.marks(minter.CANDIDATE)[UNIT]))
    row = Row(f"box:{UNIT}/1", "box", "up", at(30), at(30), refs=[f"git:{UNIT}", f"board:{want.issue}"],
              data={"issue": want.issue, "name": "mandately-box1"})
    led.put(row)

    def record(minutes, event, rule, data):
        led.record(Transition(row.id, at(minutes), "up", "mandately", "bot", from_state="up", event=event,
                              verdict="record", rule=rule, data={"key": want.key, **data}))

    record(30, f"box:{want.key}#started:1", "minter.started", {"n": 1})
    record(160, f"box:{want.key}#rerun:a-failed-spec:1", "minter.rerun",
           {"row": "a-failed-spec", "n": 1, "at": at(165).isoformat()})
    if how == "started":
        record(165, f"box:{want.key}#started:1:rerun:1", "minter.started", {"n": 1, "rerun": 1})
    for minutes in (170, 256, 300, 389):                     # 256: the false wake's time, 226 after the first start
        run(pol, led, board, forge, minutes)
        assert board.woken == [], minutes
    run(pol, led, board, forge, 391)
    run(pol, led, board, forge, 400)
    run(pol, led, board, forge, 500)
    how_long = ("226 minutes after its check started on box mandately-box1" if how == "started" else
                "226 minutes after Mandately asked for it, and no box has started it")
    v = pol.version[:8]
    assert board.woken == [("WX-21", CONDUCTOR.id,
                            f"The release candidate of wx/api at 1111111 has no box verdict {how_long}: its check may "
                            "run 180 minutes, and it is 45 minutes past that. Find out why: the box, its setup or the "
                            "check itself. Its deploy waits, and nobody is asked for a `ship` until a check passes. "
                            f"(ship.candidate@{v})")]


def test_stk_4361_a_rerun_that_stalls_after_its_first_run_stalled_wakes_the_conductor_again(with_ship):
    """The wake a stalled first run used is that run's: its re-run, started later, that stalls too wakes once more."""
    pol = with_ship(PIN + ROW)
    board, forge, led = Crew(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 7)
    want = minter.candidate_want(UNIT, json.loads(led.marks(minter.CANDIDATE)[UNIT]))
    row = Row(f"box:{UNIT}/1", "box", "up", at(10), at(10), refs=[f"git:{UNIT}", f"board:{want.issue}"],
              data={"issue": want.issue, "name": "mandately-box1"})
    led.put(row)
    led.record(Transition(row.id, at(10), "up", "mandately", "bot", from_state="up", event=f"box:{want.key}#started:1",
                          verdict="record", rule="minter.started", data={"key": want.key, "n": 1}))
    run(pol, led, board, forge, 81)                          # 71 minutes after the first start
    assert len(board.woken) == 1
    led.record(Transition(row.id, at(90), "up", "mandately", "bot", from_state="up",
                          event=f"box:{want.key}#started:1:rerun:1", verdict="record", rule="minter.started",
                          data={"key": want.key, "n": 1, "rerun": 1}))
    run(pol, led, board, forge, 100)
    run(pol, led, board, forge, 159)
    assert len(board.woken) == 1
    run(pol, led, board, forge, 161)
    run(pol, led, board, forge, 170)
    assert [text.split(":")[0] for _, _, text in board.woken] == [
        "The release candidate of wx/api at 1111111 has no box verdict 71 minutes after its check started on box "
        "mandately-box1"] * 2


def test_without_a_wake_nobody_is_woken_and_the_train_still_says_why(with_ship):
    pol, board, forge, led = word_failed(with_ship, PIN + "candidate:\n  - {verify: 'bash check.sh', wait_min: 240}\n")
    assert board.woken == [] and asks_on(board) == []
    assert place(led)["why"] == ("Waiting for the release candidate: it FAILED at 1111111, and a fix, then a `repin`, "
                                 "checks main again.")


# --- the re-run, and the deploy that goes after another --------------------------------------------------------------
TWO = ("candidate:\n  - {deploy: app.yml, verify: 'bash suite.sh', wait_min: 240, wake: Conductor}\n"
       "  - {deploy: web.yml, verify: 'bash web.sh', wait_min: 240, wake: Conductor}\n")
APP, WEB = "candidate:wx/api (app.yml)", "candidate:wx/api (web.yml)"


def owes_rerun(led, name: str, minutes: float) -> None:
    """The Minter's box for `name` failed only on a spec that may be a flake, and owes a re-run at `minutes`."""
    want = minter.candidate_want(name, json.loads(led.marks(minter.CANDIDATE)[name]))
    row = Row(f"box:{name}/1", "box", "up", at(1), at(1), refs=[f"git:{name}", f"board:{want.issue}"],
              data={"issue": want.issue, "created": at(1).isoformat(), "last_use": at(5).isoformat(),
                    "rerun": {"key": want.key, "sha": want.sha, "row": "a failed spec", "n": 1,
                              "at": at(minutes).isoformat()}})
    led.put(row)


def test_an_owed_rerun_keeps_its_check_while_the_train_waits_and_is_dropped_with_one_line_when_it_ends(with_ship):
    """The ship of 14 November 2026 in small: the app's check failed on a flaky spec and owes a re-run; the web's
    candidate FAILED. The app's place still goes after the web, its check stays asked for, so the Minter runs its
    re-run at its time; once a `repin` ends the train, the re-run is dropped with one line."""
    pol = with_ship(PIN + TWO)
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Crew(), HubForge(gh), SQLiteLedger()
    both_paths(forge)
    board.say(6, "ship all", ANN, ref="WX-1")
    on_control(pol, led, board, forge, 7)
    owes_rerun(led, APP, 60)
    failed(led, WEB, 20)
    on_control(pol, led, board, forge, 21)
    on_control(pol, led, board, forge, 59)
    places = trains(led)[0].data["repos"]
    assert places["wx/api (app.yml)"]["why"] == "Starts after web.yml has shipped, at its commit."
    assert places["wx/api (web.yml)"]["waits"] is True and [w.ref for w in minter.candidates(led)] == [APP]
    on_control(pol, led, board, forge, 61)
    assert [w.ref for w in minter.candidates(led)] == [APP]  # the Minter runs the re-run now
    forge.pr(27, 61.5, "d" * 40, issue="WX-23")
    forge.landed(27, 62, N, "WX-23", paths=("src/z.py",))   # a fix lands; a `repin` ends the train there
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    board.say(63, "repin", ANN, ref="WX-1")
    on_control(pol, led, board, forge, 64)
    assert led.marks("ship:") == {} and asks_on(board) == []
    assert {json.loads(v)["sha"] for v in led.marks(minter.CANDIDATE).values()} == {N}   # the checks at the new pin
    lines = [t for r, t, _ in board.comments if r == "WX-1"]
    assert lines == [f"The re-run of the release candidate check of wx/api (app.yml) at 1111111, due at "
                     f"{at(60):%H:%M} UTC, is dropped: its train no longer waits for it. Its box goes once it has sat "
                     "idle."]
    assert led.get(f"box:{APP}/1").data["rerun"] is None     # so the box goes at its idle limit


def test_a_deploy_after_another_whose_word_was_asked_for_a_ship_at_the_repository_ends_and_so_does_its_word(with_ship):
    """The stuck word of 14 November 2026: the web's candidate was still checked when a class C change merged after the
    word, so the word asked for a `ship` and kept `asked` under the repository's name; the app, after the web, read
    only the web's own state and waited for good."""
    pol = with_ship("candidate:\n  - {deploy: web.yml, wait_min: 240}\n")
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Crew(), HubForge(gh), SQLiteLedger()
    board.said.append(Event("board", "issue.edited", at(1), "WX-21", ANN,
                            {"action": "metadata_updated", "metadata": {"verify": "check 21"}}, id="m:1"))
    both_paths(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 7)
    forge.pr(27, 7.5, "d" * 40, issue="WX-21")
    forge.landed(27, 8, N, "WX-21", paths=("src/z.py",))     # WX-21's next change, after its word
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    run(pol, led, board, forge, 9)
    [word] = [json.loads(v) for v in led.marks("ship:").values()]
    assert word["repos"] == {"wx/api (app.yml)": "after", "wx/api": "asked"}     # the stuck mark's shape
    run(pol, led, board, forge, 10)
    assert led.marks("ship:") == {}
    assert "wx/api (app.yml) did not start: it goes after web.yml, which waits for a `ship`. Say `ship` again once " \
           "web.yml has shipped." in [t for _, t, _ in board.comments]


# --- the rows ---------------------------------------------------------------------------------------------------------
def test_a_candidate_rows_wake_and_stall_are_kept_only_where_given(with_ship):
    p = with_ship(PIN + ROW)
    assert p.ship["candidate"] == [{"when": [], "requests": True, "verify": "bash check.sh",
                                    "timeout": None, "wait_min": 240, "wake": "Conductor", "stall_min": 45}]


@pytest.mark.parametrize("text, message", [
    ("candidate:\n  - {wait_min: 60, wake: ''}\n", r"candidate\[0\].wake names the role whose agent is woken"),
    ("candidate:\n  - {wait_min: 60, wake: Conductor, stall_min: 0}\n", r"candidate\[0\].stall_min is a number"),
    ("candidate:\n  - {wait_min: 60, stall_min: 45}\n", r"candidate\[0\].stall_min needs a `wake`"),
])
def test_a_wake_or_stall_mistake_names_its_key(with_ship, text, message):
    with pytest.raises(policy.PolicyError, match="ship.yml: " + message):
        with_ship(text)


def test_the_minter_keeps_a_failed_candidates_check_and_last_lines_for_the_wake():
    from mandately.adapters.base import Ran
    want = minter.Want(UNIT, "wx/api", M, "WX-21", "bash check.sh", None, "", 1500, candidate=True)
    v = minter.Verdict(want, Ran(1, "collected 31 items\n...\nFAILED tests/test_pdf.py::test_shape\n1 failed\n"), [],
                       {}, {})
    assert minter.failed_lines(v) == ["`bash check.sh`, exit 1.", "collected 31 items", "...",
                                      "FAILED tests/test_pdf.py::test_shape", "1 failed"]


def test_a_real_box_fail_reaches_the_conductor_with_its_failing_test(with_ship, tmp_path):
    """End to end with the Minter's cloud in memory: the check prints the failing test and exits 1, and the wake on the
    train's issue quotes it."""
    pol = with_ship(PIN + "candidate:\n  - {wait_min: 240, wake: Conductor}\n")
    board, forge, led = Crew(), BoxForge(), SQLiteLedger()
    cloud, cfg = FakeCloud(tmp_path / "cloud"), boxes.Settings(idle_hours=0.5)
    board.said.append(Event("board", "issue.edited", at(1), "WX-21", ANN,
                            {"action": "metadata_updated", "metadata": {
                                "verify": "echo 'FAILED tests/test_pdf.py::test_shape'; exit 1"}}, id="m:1"))
    merged_c(forge)
    board.say(6, "ship")
    for n in range(10, 16):
        watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(n), cloud=cloud,
                       box_settings=cfg)
        cloud.settle()
    [(issue, agent, text)] = board.woken
    assert issue == "WX-21" and "> FAILED tests/test_pdf.py::test_shape\n" in text
    assert [t for r, t, _ in board.comments if r == "WX-21" and t.startswith("Verified on box: FAIL")]
    assert asks_on(board) == []
