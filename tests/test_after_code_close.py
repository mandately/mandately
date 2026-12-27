"""An `after_kind: code` wait on another item is met by that item's code live where it runs, never by its close
(STK-4305, a defect in STK-4278's change found by STK-4280's measurement). Items close at merge, before any deploy, so
a close that met the wait let the mark hold nothing. Live case (the stack's export of 2026-11-27): STK-4278's change
mandately#524 merged as 4e27d849 at 14:04:42Z on 2026-11-26 and STK-4278 closed at 14:05:00Z (seq 151289); STK-4279
(`after: STK-4278`, `after_kind: code`) was lifted at seq 151290 by that close and given out at seq 151291, while
the stack's `runs:` mark still named a commit from before the merge.

Also here, the same class in core.waits `after_left` (`after_open`, so `[after_open, mark.after_kind is code, not
after_live]` held nothing past the merge) and core.reactions `_after` (the `after.lifted` wake), and finding E: a
change's `change_live` read the time of the newest `runs:` mark, which moves on with each commit the stack follows, so
STK-4168 (2fa56fc8, live for days) read 2026-11-26T23:20:00Z."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import cracks, dispatch, policy, reactions, repeats, replay, waits
from mandately.core.ledger import Row, SQLiteLedger
from fake_http import T0
from test_after_code_dispatch import CODE_WAITS, merge, waits_said
from test_plan_dispatch import ITEMS, assigned, planner_call, reg, rules  # noqa: F401
from test_plan_handoff import board, pass_  # noqa: F401


@pytest.fixture
def pol(rules: Path) -> policy.PolicySet:  # noqa: F811 - the rules with the code row
    f = rules / "lifecycle.yml"
    text = f.read_text()
    start = text.index("\nwaits:\n")
    f.write_text(text[:start + 1] + CODE_WAITS + text[text.index("  box:", start):])
    return policy.load(rules)


def runs(led, b, sha: str, repo: str = "wexby/api") -> None:
    """The stack runs `sha` from now, as follow-main keeps it (cli/follow.py `_runs`): the latest mark and the first
    time of this commit."""
    at = (T0 + timedelta(minutes=b.clock)).isoformat()
    led.set_mark(f"{waits.RUNS}{repo}", json.dumps({"commit": sha, "at": at}))
    if f"{waits.RUNS}{repo}@{sha}" not in led.marks(waits.RUNS):
        led.set_mark(f"{waits.RUNS}{repo}@{sha}", json.dumps({"commit": sha, "at": at}))


def lifted(led, key: str) -> list[str]:
    return [t.reason for t in led.transitions(f"board:{key}") if t.rule == "after.lifted"]


def plan_three(pol, reg, b, led):  # noqa: F811
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    b.run("WX-7", "t-plan", "a-planner")
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": [ITEMS[0], {**ITEMS[1], "after": [1], "after_kind": "code"},
                                                              {**ITEMS[2], "after": [1]}]})
    assert not r["isError"], r
    first, tester, plain = r["structuredContent"]["filed"]
    pass_(pol, reg, b, led)
    assert [k for k, _, _ in assigned(b) if k != "WX-7"] == [first]
    return first, tester, plain


def test_stk_4280_a_sibling_that_merged_and_closed_holds_the_item_after_its_code_until_that_code_is_live(pol, reg,
                                                                                                          board):
    """STK-4280's seqs on the board: the sibling's change merges and the sibling closes (seq 151289); the item after it
    for its code is not lifted nor given (151290, 151291) until the stack runs the merge, while the item with a plain
    `after` goes at the close, as before."""
    b, led = board, SQLiteLedger()
    first, tester, plain = plan_three(pol, reg, b, led)
    runs(led, b, "00000001cccccccccccccccccccccccccccccccc")    # the stack runs a commit from before the merge
    merge(pol, led, b, first, 42, "0000042bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb")
    for _ in range(6):
        b.tick(5)
        pass_(pol, reg, b, led)
    assert led.get(f"board:{first}").closed is not None             # closed at its merge (seq 151289)
    assert (plain, "a-tester", None) in assigned(b) or plain in [k for k, _, _ in assigned(b)]
    assert tester not in [k for k, _, _ in assigned(b)]             # not given (seq 151291)
    assert lifted(led, tester) == []                                # not lifted (seq 151290)
    assert waits.held(led.get(f"board:{tester}"), pol, led, "2026-11-26") == f"after {first}"   # its `waits` row
    assert waits_said(led, tester)[-1] == "Not given out: it is not released, or a hold or a wait stands on it."
    runs(led, b, "0000042bbbbb")
    b.tick(2)
    pass_(pol, reg, b, led)
    assert tester in [k for k, _, _ in assigned(b)]
    (said,) = lifted(led, tester)
    assert said == f"{first} is merged and live, so {tester} waits on nothing. Dispatch gives it to its role's agent."


def test_a_sibling_that_closed_with_no_change_meets_the_code_wait_by_its_close(pol, reg, board):
    """A read-only item merges nothing, so it has nothing to go live: its close meets the wait."""
    b, led = board, SQLiteLedger()
    first, tester, _ = plan_three(pol, reg, b, led)
    b.move(first, "done")
    for _ in range(3):
        b.tick(5)
        pass_(pol, reg, b, led)
    assert led.get(f"board:{first}").closed is not None
    assert tester in [k for k, _, _ in assigned(b)]



@pytest.fixture
def unheld(rules: Path) -> policy.PolicySet:  # noqa: F811 - no `waits` row reads the `after`: dispatch's check alone
    f = rules / "lifecycle.yml"
    f.write_text("".join(line for line in f.read_text().splitlines(keepends=True)
                         if "then: after," not in line))
    return policy.load(rules)


def test_a_code_item_whose_sibling_closed_with_a_merged_change_not_live_is_no_crack(unheld, reg, board):
    """cracks `_ungiven` reads the `after` as dispatch does (`dispatch._after_met`): the item waits for its sibling's
    code, so no role or agent missing for it makes it a `no_taker` crack while that code is not live. Before, it took
    the sibling's close and named the wait a crack. No `waits` row holds it here, so dispatch's own check is the one
    that does (`dispatch.py` `gate`)."""
    b, led, pol = board, SQLiteLedger(), unheld
    first, tester, _ = plan_three(pol, reg, b, led)
    runs(led, b, "00000001cccccccccccccccccccccccccccccccc")
    merge(pol, led, b, first, 42, "0000042bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb")
    for _ in range(3):
        b.tick(5)
        pass_(pol, reg, b, led)
    assert led.get(f"board:{first}").closed is not None and tester not in [k for k, _, _ in assigned(b)]
    now = T0 + timedelta(days=30)
    levers = cracks.control.levers(cracks.control.at_issue(led), led)
    assert tester not in [item.key for _, item, _ in cracks._ungiven(pol, led, reg, levers, now)]
    assert not [c for c in cracks.find(pol, led, now, reg, agents={}) if c.issue == tester]
    runs(led, b, "0000042bbbbb")                                    # live: now it is ready, and no agent takes it
    assert tester in [item.key for _, item, _ in cracks._ungiven(pol, led, reg, levers, now)]
    assert [c.case for c in cracks.find(pol, led, now, reg, agents={}) if c.issue == tester] == ["no_taker"]

# --- the readers, one by one -----------------------------------------------------------------------------------------
T = datetime(2026, 11, 26, 13, 0, tzinfo=timezone.utc)
SHA, OLD, NEWER = "4e27d849" + "a" * 32, "58a65c32" + "b" * 32, "18357474" + "c" * 32


def _ledger(close: bool = True, merged: bool = True) -> tuple[SQLiteLedger, Row]:
    """STK-4280's rows: STK-4278 (`dep`) with its change merged at 14:04:42 and closed at 14:05:00, STK-4279 (`item`)
    after it for its code, the request above both, and a change of the same repository merged after it."""
    led = SQLiteLedger()
    merge_at, close_at = T.replace(hour=14, minute=4, second=42), T.replace(hour=14, minute=5)
    led.put(Row("board:STK-4275", "request", "admitted", T, T))
    led.put(Row("board:STK-4278", "request", "closed" if close else "admitted", T, close_at,
                closed=close_at if close else None, data={"parent": "STK-4275"}))
    item = Row("board:STK-4279", "request", "admitted", T, T, data={
        "parent": "STK-4275", "metadata": {"after": "STK-4278", "after_kind": "code"}})
    led.put(item)
    led.put(Row("git:acme/mandately#1", "land", "merged", T, merge_at, closed=T.replace(hour=12),
                refs=["board:STK-4274"], data={"repo": "acme/mandately", "merged_sha": OLD, "issue": "STK-4274"}))
    if merged:
        led.put(Row("git:acme/mandately#524", "land", "merged", T, merge_at, closed=merge_at,
                    refs=["board:STK-4278"], data={"repo": "acme/mandately", "merged_sha": SHA, "issue": "STK-4278"}))
    led.put(Row("git:acme/mandately#526", "land", "merged", T, merge_at, closed=T.replace(hour=23, minute=10),
                refs=["board:STK-4286"], data={"repo": "acme/mandately", "merged_sha": NEWER, "issue": "STK-4286"}))
    return led, item


def _quiet(led, key: str = "STK-4278") -> None:
    """A `repeats` row whose request `key` closed its work done (`fixed`), held open for its class's quiet days
    (core.repeats `held_quiet`)."""
    led.put(Row(f"repeat:escape src/{key}.py/1", repeats.KIND, repeats.OPEN, T, T, data={
        "class": f"escape src/{key}.py", "kind": "escape", "round": 1, "issue": key, repeats.FIXED: T.isoformat()}))


def _mark(led, sha: str, at: datetime, first: bool = True) -> None:
    led.set_mark("runs:acme/mandately", json.dumps({"commit": sha, "at": at.isoformat()}))
    if first:
        led.set_mark(f"runs:acme/mandately@{sha}", json.dumps({"commit": sha, "at": at.isoformat()}))


def test_after_open_keeps_a_merged_sibling_that_is_not_live_for_a_code_wait_alone(pol):
    """`after_left` lists the closed sibling whose merged code is not live for a code wait, so `after_open` holds and
    `after_live` is false; once live it leaves the list. A plain `after` reads the close, as before."""
    led, item = _ledger()
    _mark(led, OLD, T.replace(hour=12, minute=30))
    assert waits.after_left(item, pol, led) == ["STK-4278"]
    assert waits.held(item, pol, led, "2026-11-26") == "after STK-4278"
    _mark(led, SHA, T.replace(hour=14, minute=10))
    assert waits.after_left(item, pol, led) == []
    assert waits.held(item, pol, led, "2026-11-26") is None
    plain = Row("board:STK-4280", "request", "admitted", T, T, data={"parent": "STK-4275",
                                                                       "metadata": {"after": "STK-4278"}})
    led.put(plain)
    _mark(led, OLD, T.replace(hour=12, minute=30))                  # back to the old commit: not live
    assert waits.after_left(plain, pol, led) == []                   # closed is enough for a plain `after`
    # STK-5927: a request held open only for its quiet days whose change merged holds a plain `after` no more, nor does
    # one finished with only its quiet time left (STK-6310 on STK-6346); an open sibling and a held request that merged
    # nothing still do, and a code wait still reads its code live
    for close, merged, quiet, left in ((False, True, "days", []), (False, True, "time", []),
                                       (False, True, "", ["STK-4278"]), (False, False, "days", ["STK-4278"])):
        led, item = _ledger(close=close, merged=merged)
        led.put(plain)
        if quiet == "days":
            _quiet(led)
        if quiet == "time":
            dep = led.get("board:STK-4278")
            dep.data[waits.FINISHED] = T.isoformat()
            led.put(dep)
        _mark(led, OLD, T.replace(hour=12, minute=30))
        assert (waits.after_left(plain, pol, led), waits.after_left(item, pol, led)) == (left, ["STK-4278"])


def test_after_met_reads_the_sibling_code_and_its_close_only_when_it_merged_nothing(pol):
    led, item = _ledger()
    req = led.get("board:STK-4275")
    _mark(led, OLD, T.replace(hour=12, minute=30))
    assert not dispatch._after_met("STK-4278", "STK-4275", True, req, pol, led)    # closed, not live
    assert dispatch._after_met("STK-4278", "STK-4275", False, req, pol, led)       # a plain `after`: its close
    _mark(led, SHA, T.replace(hour=14, minute=10))
    assert dispatch._after_met("STK-4278", "STK-4275", True, req, pol, led)
    ro, _ = _ledger(merged=False)                                   # a read-only item: closed, nothing merged
    assert dispatch._after_met("STK-4278", "STK-4275", True, req, pol, ro)
    open_, _ = _ledger(close=False, merged=False)                   # open, nothing merged: it waits
    assert not dispatch._after_met("STK-4278", "STK-4275", True, req, pol, open_)
    sib, _ = _ledger(close=False)                                   # open, merged: a plain `after` waits for its close
    assert not dispatch._after_met("STK-4278", "STK-4275", False, req, pol, sib)
    _quiet(sib)                                                     # STK-5927: held only for its quiet days, merged
    assert dispatch._after_met("STK-4278", "STK-4275", False, req, pol, sib)
    _quiet(open_)                                                   # held for its quiet days, nothing merged: it waits
    assert not dispatch._after_met("STK-4278", "STK-4275", False, req, pol, open_)


def test_the_after_lifted_fact_waits_for_the_code_of_a_closed_sibling_and_takes_its_live_time(pol):
    led, item = _ledger()
    _mark(led, OLD, T.replace(hour=12, minute=30))
    (r,) = [r for r in pol.reactions if r.on == "after.closed"] or [None]
    if r is None:
        pytest.skip("the default pack has no after.closed row")
    x = reactions.reading(pol, led, T.replace(hour=14, minute=6))
    assert [f for f in reactions.FACTS[r.on].read(r, x) if f.issue == item] == []
    live = T.replace(hour=14, minute=10)
    _mark(led, SHA, live)
    x = reactions.reading(pol, led, T.replace(hour=14, minute=11))
    (f,) = [f for f in reactions.FACTS[r.on].read(r, x) if f.row.id == item.id]
    assert f.at == live and f.data["live"] == ("STK-4278",)


def test_a_newer_commit_leaves_an_older_change_live_at_unchanged():
    """Finding E: the stack follows a newer commit (18357474 at 23:20); 4e27d849's change keeps the time the stack
    first ran a commit built with it (14:10)."""
    led, _ = _ledger()
    first = T.replace(hour=14, minute=10)
    _mark(led, SHA, first)
    assert waits.live_at("STK-4278", led) == first
    _mark(led, NEWER, T.replace(hour=23, minute=20))
    assert waits.live_at("STK-4278", led) == first
    assert waits.change_live(led.get("git:acme/mandately#526"), led) == T.replace(hour=23, minute=20)


def test_a_change_from_before_the_first_times_were_kept_reads_the_latest_mark_as_before():
    led, _ = _ledger()
    _mark(led, NEWER, T.replace(hour=23, minute=20), first=False)
    assert waits.live_at("STK-4278", led) == T.replace(hour=23, minute=20)


def test_a_replay_at_the_lift_reads_no_mark_the_stack_had_not_written_yet(pol):
    """`mand replay` on the export of 2026-11-27: its one mark names 18357474 at 23:20. Read at seq 151290 (14:05:00)
    that mark was not there yet, so STK-4278's code was not live and STK-4279 holds; read after 23:20 it goes."""
    led, item = _ledger()
    _mark(led, NEWER, T.replace(hour=23, minute=20), first=False)
    at = replay.AsOf(led, T.replace(hour=14, minute=5))
    assert waits.live_at("STK-4278", at) is None
    assert waits.held(item, pol, at, "2026-11-26") == "after STK-4278"
    assert not dispatch._after_met("STK-4278", "STK-4275", True, led.get("board:STK-4275"), pol, at)
    later = replay.AsOf(led, T.replace(hour=23, minute=30))
    assert waits.held(item, pol, later, "2026-11-26") is None
    assert dispatch._after_met("STK-4278", "STK-4275", True, led.get("board:STK-4275"), pol, later)
