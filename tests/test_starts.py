"""Checked starts (STK-3040): an item dispatch gave to an agent, or an agent's comment that mentions another agent,
expects that agent's run on the issue. A later pass checks one started; one that did not shows on `mand health` and is
woken once more through the board's `wake`, once only. Mined from the control plane's `tools/mentions.py`.

End to end through `watch.run_once`, with the real Multica connection on test_plan_dispatch.py's Multica-shaped board:
WX-7 is released by Ann and planned by the Planner, as there."""
from __future__ import annotations

from datetime import timedelta

import test_seats
from mandately.core import health, policy, starts, watch
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_plan_dispatch import ITEMS, assigned, connect, pass_, planner_call, pol, reg, released, rules  # noqa: F401

BUILDER = "multica-agent:a-builder"


def woken(b) -> list[tuple[str, str]]:
    """Every comment Mandately posted that mentions an agent: (issue, its text)."""
    return [(p.split("/")[3], body["content"]) for m, p, _, body in b.sent
            if m == "POST" and p.endswith("/comments") and "mention://agent/" in body["content"]]


def found(pol, led, b) -> dict:
    now = T0 + timedelta(minutes=b.clock)
    return {f.kind: f for f in health.check(pol, led, now, now - timedelta(hours=24))}


def given_one(pol, reg, b, led) -> None:
    """WX-31 planned for the Builder and given to it on the first pass."""
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-31", "a-builder", None)]


def test_an_item_whose_run_never_starts_shows_on_health_and_is_woken_once(pol, reg, released):
    b, led = released, SQLiteLedger()
    given_one(pol, reg, b, led)
    since = led.get("board:WX-31").data["starts"][BUILDER]["since"]
    res = pass_(pol, reg, b, led)
    assert res.not_started == [] and woken(b) == []           # the next pass is too soon to tell
    b.tick(5)
    res = pass_(pol, reg, b, led)
    assert res.not_started == ["WX-31: Builder, by assignment"] and res.restarted == 1
    entry = {"name": "Builder", "via": "assignment", "since": since}
    assert woken(b) == [("WX-31", "[@Builder](mention://agent/a-builder)\n\n" + starts.text("WX-31", entry)
                         + f"\n\n{pol.signature}")]         # Mandately's own wake, signed (STK-3326)
    assert woken(b)[0][1].removesuffix(f"\n\n{pol.signature}").endswith(
        ", and no run of yours started. Mandately wakes you once more, and only this once.")
    assert woken(b)[0][1].startswith("[@Builder](mention://agent/a-builder)\n\nWX-31 was given to you at 09:")
    (none,) = [t.reason for t in led.transitions("board:WX-31") if t.rule == starts.NONE]
    assert none.startswith("Giving WX-31 to Builder at 09:") and none.endswith(" started no run.")
    assert [(t.rule, t.actor) for t in led.transitions("board:WX-31") if t.rule.startswith("starts.")] == [
        ("starts.none", "mandately"), ("starts.retried", "mandately")]
    unstarted = found(pol, led, b)["unstarted"]
    assert unstarted.units == ["board:WX-31"] and unstarted.data["starts"][0]["retried"] is not None

    # later passes never retry again, and record the miss once
    for _ in range(2):
        b.tick(10)
        res = pass_(pol, reg, b, led)
        assert res.not_started == [] and res.restarted == 0
    assert len(woken(b)) == 1 and len([t for t in led.transitions("board:WX-31") if t.rule == starts.NONE]) == 1
    assert "unstarted" in found(pol, led, b)

    # the run starts: the entry and its health line go
    b.run("WX-31", "t-b1", "a-builder")
    pass_(pol, reg, b, led)
    assert "starts" not in led.get("board:WX-31").data and "unstarted" not in found(pol, led, b)


def test_a_run_that_started_or_waits_in_the_boards_queue_is_no_miss(pol, reg, released):
    b, led = released, SQLiteLedger()
    given_one(pol, reg, b, led)
    b.run("WX-31", "t-b1", "a-builder")
    b.tick(5)
    assert pass_(pol, reg, b, led).not_started == [] and "starts" not in led.get("board:WX-31").data

    # a mention of the Tester whose run is queued on the board and not started: the board's queue takes it
    b.say("WX-31", "[@Tester](mention://agent/a-tester) the form is in", ("agent", "a-builder"))
    b.runs["WX-31"].append({"id": "t-q", "agent_id": "a-tester", "kind": "comment", "status": "queued"})
    pass_(pol, reg, b, led)
    assert "multica-agent:a-tester" in led.get("board:WX-31").data["starts"]
    b.tick(5)
    assert pass_(pol, reg, b, led).not_started == [] and woken(b) == []
    assert "starts" not in led.get("board:WX-31").data


def test_an_agents_mention_that_starts_no_run_is_found_and_a_persons_is_left_to_them(pol, reg, released):
    b, led = released, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "[@Builder](mention://agent/a-builder) the brief is on WX-7. [@Planner](mention://agent/a-planner)",
          ("agent", "a-planner"))
    b.say("WX-7", "[@Tester](mention://agent/a-tester) have a look", ("member", "u-ann"))
    pass_(pol, reg, b, led)
    assert list(led.get("board:WX-7").data["starts"]) == [BUILDER]   # not the Planner's own name, not Ann's mention
    b.tick(5)
    res = pass_(pol, reg, b, led)
    assert res.not_started == ["WX-7: Builder, by mention"] and res.restarted == 1
    assert [k for k, _ in woken(b)] == ["WX-7"] and "You were mentioned on WX-7 at" in woken(b)[0][1]


def test_with_writes_off_the_miss_is_recorded_and_retried_once_writes_are_on(pol, reg, released):
    b, led = released, SQLiteLedger()
    pass_(pol, reg, b, led, writes=False, first=True)
    b.say("WX-7", "[@Builder](mention://agent/a-builder) over to you", ("agent", "a-planner"))
    pass_(pol, reg, b, led, writes=False)
    b.tick(5)
    res = pass_(pol, reg, b, led, writes=False)
    assert res.not_started == ["WX-7: Builder, by mention"] and res.restarted == 0 and woken(b) == []
    assert found(pol, led, b)["unstarted"].data["starts"][0]["retried"] is None
    res = pass_(pol, reg, b, led)
    assert res.not_started == [] and res.restarted == 1 and len(woken(b)) == 1     # the miss is not recorded twice
    b.tick(10)
    assert pass_(pol, reg, b, led).restarted == 0 and len(woken(b)) == 1


def test_an_item_given_to_someone_else_or_closed_is_no_longer_expected(pol, reg, released):
    b, led = released, SQLiteLedger()
    given_one(pol, reg, b, led)
    b._log("WX-31", ("member", "u-ann"), "assignee_changed", details={"to_id": "u-ann", "to_type": "member"})
    b.tick(5)
    assert pass_(pol, reg, b, led).not_started == [] and "starts" not in led.get("board:WX-31").data
    b.say("WX-7", "[@Builder](mention://agent/a-builder) one more thing", ("agent", "a-planner"))
    pass_(pol, reg, b, led)
    b.move("WX-7", "done")
    b.tick(5)
    assert pass_(pol, reg, b, led).not_started == [] and "starts" not in led.get("board:WX-7").data


def test_a_hold_pause_or_stop_puts_the_retry_off_until_it_ends(pol, reg, released):
    b, led = released, SQLiteLedger()
    b.file("Control", "Where we steer Mandately.", {}, ("member", "u-ann"), key="WX-90", status="todo")

    def steer(first: bool = False) -> watch.PassResult:
        b.tick()
        return watch.run_once(pol, led, connect(b, "mul_mand", True), start=T0 - timedelta(minutes=5) if first
                              else None, now=T0 + timedelta(minutes=b.clock), roles=reg, control_issue="WX-90")

    steer(first=True)
    for word in ("pause", "resume", "stop", "resume", "hold", "release"):
        b.say("WX-90", word)
        if word != "resume" and word != "release":
            b.say("WX-7", f"[@Builder](mention://agent/a-builder) under {word}", ("agent", "a-planner"))
            steer()
            b.tick(5)
            res = steer()
            assert res.not_started == ["WX-7: Builder, by mention"] and res.restarted == 0 and woken(b) == [], word
            assert "unstarted" in found(pol, led, b)
        else:
            res = steer()
            assert res.restarted == 1 and [k for k, _ in woken(b)] == ["WX-7"], word
            task = f"t-{word}-{b.clock}"
            b.run("WX-7", task, "a-builder")                    # the woken run starts and ends: the next word's
            b.tick(5)                                           # mention waits for a run of its own
            steer()
            b.run("WX-7", task, "a-builder", done=True)
            assert "starts" not in led.get("board:WX-7").data
            b.sent.clear()


def test_a_seat_at_its_usage_limit_puts_the_retry_off_until_the_reset(rules, reg):
    (rules / "routing.yml").write_text(test_seats.SEATS)
    pol = policy.load(rules)
    b, led = test_seats.Rerunning(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    b.run("WX-31", "t-b1", "a-builder")
    b.stop("WX-31", "t-b1")                                 # the build seat sits out its limit until RESET
    b.say("WX-7", "[@Builder](mention://agent/a-builder) one more thing", ("agent", "a-planner"))
    pass_(pol, reg, b, led)
    b.tick(5)
    res = pass_(pol, reg, b, led)
    assert res.not_started == ["WX-7: Builder, by mention"] and res.restarted == 0 and woken(b) == []
    b.clock = (test_seats.RESET - T0).total_seconds() / 60
    res = pass_(pol, reg, b, led)
    assert res.restarted == 1 and [k for k, _ in woken(b)] == ["WX-7"]
