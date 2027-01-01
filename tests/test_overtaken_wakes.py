"""The two causes of the `idle_wakes` repeat STK-4933 names, each a timeline from the stack's ledger export of
2026-12-05, read as a pass reads it (core.reactions `verdict`). the team's `look` row woke a builder a second time
when it could do nothing:

A. On a judgment an answer had overtaken: the reactions run before the merge check in a pass, and the check runs every
   2 minutes, so the `ok` that closed the look's ask was on the ledger while `judged` still said `look`
   (core.reactions `overtaken`). The product's #1847 (STK-4730): `ok` at 17:59:21 on 2026-12-03 (seq 174173), wake
   at 18:00:11 (seq 174174); its #1828 (STK-4532): `ok` at 21:01:32, wake at 21:02:32; mandately#600 (STK-4672): `ok`
   at 16:38:37, recorded after it, wake at 16:42:59.
B. On a look named while the box verdict was still to come: core.gate `_box_waits` kept `why: look`, which `box_due`
   never reads. The product's #1838 (STK-4664): wakes at 11:08:37 and 11:40:34 on 2026-12-03, its box held by its
   issue's wait, verdict at 11:53:31; its #1867 (STK-4864): wakes at 09:34:22 and 10:04:30 on 2026-12-04 at 879e0df,
   verdict at 10:55:12.

C. On a look its issue's own wait holds back (STK-5058): the look's ask waits for the wait to end, which no hold of
   the team's `look` row read. The product's #2411 (STK-6578): `waiting_on` `merged STK-6458` from 09:47Z on
   2026-12-30, wakes at 10:10Z and 10:40Z at 58c2c7c, the wait's end at 11:12Z; its #2434 (STK-6594): `after
   STK-6647`, wakes at 02:09Z and 02:40Z on 2026-12-31 at 7437dec (STK-6647's close here is the test's own time).

No test touches the network."""
from __future__ import annotations

import json
import shutil
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import gate, minter, policy, reactions, watch
from mandately.core.ledger import Row, SQLiteLedger, Transition

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
FIRST = datetime(2026, 12, 1, tzinfo=timezone.utc)      # when the rows first ran on this ledger
REPO = "acme/app"
SHA = "0164aacb" * 5
# The team's rows (.mandately/lifecycle.yml `reactions`), as they read on 2026-12-05
ROWS = (
    "  box: {when: [change_waits, waits is box, not run_going, not box_due, not person_waits], then: wake Builder, "
    "why: a failed or timed-out test box goes back to its builder, after_min: 30}\n"
    "  look: {when: [change_waits, waits is look, not run_going, not ask_open], then: wake Builder, why: a visual change "
    "that waits for a look nobody was asked wakes its builder to ask it, after_min: 30, max: 2}\n"
    "  review: {when: [change_waits, waits is review, not run_going], then: wake Conductor, why: a change that waits "
    "for its review wakes the Conductor, after_min: 30, max: 3}\n")


@pytest.fixture
def pol(tmp_path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    f = d / "lifecycle.yml"
    f.write_text(f.read_text().replace("\nreactions:\n", "\nreactions:\n" + ROWS, 1))
    return policy.load(d)


def at(day: int, h: int, m: int, s: int = 0) -> datetime:
    return datetime(2026, 12, day, h, m, s, tzinfo=timezone.utc)


def change(led: SQLiteLedger, n: int, issue: str, why: str, since: datetime, **judged) -> Row:
    """Change `REPO#n` of `issue` at SHA, whose merge check has said `why` (pending) since `since`."""
    led.put(Row(f"board:{issue}", "request", "built", FIRST, FIRST))
    row = Row(f"git:{REPO}#{n}", "land", "opened", FIRST, FIRST, refs=[f"board:{issue}"], data={
        "repo": REPO, "issue": issue, "head_sha": SHA,
        "judged": {"sha": SHA, "conclusion": "pending", "why": why, "since": since.isoformat(), **judged}})
    led.put(row)
    return row


def answered(led: SQLiteLedger, issue: str, child: str, asked: datetime, when: datetime, word: str = "ok") -> Row:
    """The look's `ASK (test)` on `issue`, on its ask issue `child`, answered `word` at `when` (core.asks `track`)."""
    row = Row(f"board:{issue}/asks/{child}", "ask", "answered", asked, when, closed=when,
              refs=[f"board:{issue}", f"board:{child}"],
              data={"needs": "test", "child": child, "word": word, "by": "ann", "said_at": when.isoformat(),
                    "reply": f"c:{child}", "reply_base": f"c:{child}"})
    led.put(row)
    led.record(Transition(row.id, when, "answered", "ann", "member", from_state="open", event=f"m:{child}",
                          verdict="record", rule="ask.answered", reason=f"ann replied `{word}`."))
    return row


def decided(pol, led, now: datetime, name: str) -> list[tuple]:
    """The decision of row `reactions.<name>` on each fact it reads now."""
    (r,) = [r for r in pol.reactions if r.key == f"reactions.{name}"]
    x = reactions.reading(pol, led, now)
    return [reactions.verdict(r, f, x, FIRST) for f in reactions.FACTS[r.on].read(r, x)]


def wakes(v: tuple) -> bool:
    """The verdict got past every hold to whom it wakes: `act`, or with no register to read the role from, the failure
    that names it (`_target`)."""
    return v[0] == "act" or v[0] == "failed" and "no role of your register" in v[1]


# --- A. no wake on a judgment an answer has overtaken -----------------------------------------------------------------
TIMELINES_A = [         # (change, issue, ask issue, judged since, ask opened, `ok`, the wake that should not be)
    (1847, "STK-4730", "STK-4772", at(3, 16, 57, 11), at(3, 17, 29, 13), at(3, 17, 59, 21), at(3, 18, 0, 11)),
    (1828, "STK-4532", "STK-4811", at(3, 19, 40, 32), at(3, 20, 12, 54), at(3, 21, 1, 32), at(3, 21, 2, 32)),
    (600, "STK-4672", "STK-4761", at(3, 15, 41, 59), at(3, 16, 15, 6), at(3, 16, 38, 37), at(3, 16, 42, 59)),
]


@pytest.mark.parametrize("n, issue, child, since, asked, ok, woke", TIMELINES_A, ids=lambda v: str(v))
def test_a_the_ok_lands_and_the_next_pass_wakes_nobody_until_the_merge_check_judges_again(pol, n, issue, child, since,
                                                                                          asked, ok, woke):
    led = SQLiteLedger()
    row = change(led, n, issue, "look", since)
    (v,) = decided(pol, led, woke, "look")
    assert wakes(v)                                             # no answer: the wake the row exists for
    answered(led, issue, child, asked, ok)
    assert reactions.overtaken(row, row.data["judged"], led) == ok
    assert decided(pol, led, woke, "look") == []                # the `ok` came after the judgment: nobody is woken
    watch._judged(f"{REPO}#{n}", SHA, "success", "passed", led, woke + timedelta(seconds=30))
    assert decided(pol, led, woke + timedelta(minutes=1), "look") == []     # judged again: it passed


def test_a_a_judgment_the_same_after_the_answer_counts_from_then_and_its_clock_stands(pol):
    """An answer that changes nothing (a `changes`, or an `ok` to an older head) is read once the merge check judged
    the same again: `judged.at` is kept, `since` stands, and the row wakes on its own clock as before."""
    n, issue, child, since, asked, ok, woke = TIMELINES_A[0]
    led = SQLiteLedger()
    change(led, n, issue, "look", since)
    answered(led, issue, child, asked, ok, "changes")
    assert decided(pol, led, woke, "look") == []
    watch._judged(f"{REPO}#{n}", SHA, "pending", "look", led, woke + timedelta(seconds=30))
    j = led.get(f"git:{REPO}#{n}").data["judged"]
    assert (j["since"], j["at"]) == (since.isoformat(), (woke + timedelta(seconds=30)).isoformat())
    (v,) = decided(pol, led, woke + timedelta(minutes=1), "look")
    assert wakes(v)
    watch._judged(f"{REPO}#{n}", SHA, "pending", "look", led, woke + timedelta(minutes=2))
    assert led.get(f"git:{REPO}#{n}").data["judged"]["at"] == j["at"]      # nothing new to read: nothing written


def test_a_an_answer_before_the_judgment_or_on_other_work_overtakes_nothing_and_one_on_the_request_above_does(pol):
    n, issue, child, since, asked, ok, woke = TIMELINES_A[0]
    led = SQLiteLedger()
    row = change(led, n, issue, "look", since)
    answered(led, issue, child, asked, since - timedelta(minutes=1))
    answered(led, "STK-9", "STK-10", asked, ok)
    assert reactions.overtaken(row, row.data["judged"], led) is None
    (v,) = decided(pol, led, woke, "look")
    assert wakes(v)
    led.put(Row("board:STK-4700", "request", "building", FIRST, FIRST))
    work = led.get(f"board:{issue}")
    work.data["parent"] = "STK-4700"
    led.put(work)
    answered(led, "STK-4700", "STK-4701", asked, ok)
    assert reactions.overtaken(row, row.data["judged"], led) == ok


@pytest.mark.parametrize("why, rule, on", [("go", "command.go", "change"), ("review", "reviewer.pass", "issue"),
                                           ("consent", "consent.widened", "issue"), ("red", "command.go", "change")])
def test_a_each_wait_on_a_word_or_a_review_waits_for_the_judgment_after_it(pol, why, rule, on):
    """`go`, `consent` (core.integrator WORD_WAITS) and `review` are answered as a look is; a red is no wait on a word,
    so a word after it overtakes nothing."""
    led = SQLiteLedger()
    row = change(led, 1, "STK-4730", why, at(3, 10, 0))
    rid = row.id if on == "change" else "board:STK-4730"
    led.record(Transition(rid, at(3, 10, 40), "opened", "ann", "member", event="m:said", verdict="record",
                          rule=rule, reason="said"))
    assert (reactions.overtaken(row, row.data["judged"], led) is not None) == (why != "red")


def test_an_ask_closed_with_no_reply_holds_no_look(pol):
    """`ask_open` matched a closed ask's missing `reply` to the missing comment of a `change.waits` fact, so an ask
    closed with its work or on the board held the `look` row on that work for good."""
    n, issue, child, since, asked, ok, woke = TIMELINES_A[0]
    led = SQLiteLedger()
    change(led, n, issue, "look", since - timedelta(hours=1))
    led.put(Row(f"board:{issue}/asks/old", "ask", "closed", FIRST, FIRST, closed=since - timedelta(hours=2),
                refs=[f"board:{issue}"], data={"needs": "test"}))
    (v,) = decided(pol, led, woke, "look")
    assert wakes(v)


# --- B. the look follows the box --------------------------------------------------------------------------------------
TIMELINES_B = [         # (change, issue, judged since, the wakes that should not be, the box verdict)
    (1838, "STK-4664", at(3, 10, 38, 37), (at(3, 11, 8, 37), at(3, 11, 40, 34)), at(3, 11, 53, 31)),
    (1867, "STK-4864", at(4, 9, 4, 22), (at(4, 9, 34, 22), at(4, 10, 4, 30)), at(4, 10, 55, 12)),
]
PENDING = {"asked": True, "verify": "bash tools/testbox/standard-check.sh app", "shots": None, "verdict": None}


@pytest.mark.parametrize("n, issue, since, woke, verdict", TIMELINES_B, ids=lambda v: str(v))
def test_b_a_box_still_to_come_wakes_nobody_on_the_look_and_the_look_wakes_once_the_verdict_passes(pol, n, issue,
                                                                                                   since, woke, verdict):
    led = SQLiteLedger()
    change(led, n, issue, "box", since, box=PENDING, then="look")      # what the gate says now (`_box_waits`)
    for t in woke:
        assert decided(pol, led, t, "look") == []               # `waits is box`: the look row reads no fact
        (v,) = decided(pol, led, t, "box")
        assert v[:2] == ("held", "box_due")
    judged = verdict + timedelta(minutes=1)                     # the pass after the verdict: it waits for the look
    watch._judged(f"{REPO}#{n}", SHA, "pending", "look", led, judged, box={**PENDING, "verdict": "pass"})
    assert led.get(f"git:{REPO}#{n}").data["judged"]["since"] == judged.isoformat()
    assert "then" not in led.get(f"git:{REPO}#{n}").data["judged"]
    assert [v[0] for v in decided(pol, led, judged + timedelta(minutes=29), "look")] == ["wait"]


def test_b_a_look_still_unasked_30_minutes_after_a_box_pass_still_wakes_its_builder(pol):
    """The row's intent (STK-4221): the frames are there, nobody asked the look, so the builder is woken to ask it. An
    open test ask from before the head's lines last moved asks nobody to look at this head, so it holds nothing
    (STK-5570: STK-6501's iPhone try, open since 01:04, held STK-6497's look wake after its box passed at 02:38)."""
    n, issue, since, woke, verdict = TIMELINES_B[1]
    led = SQLiteLedger()
    row = change(led, n, issue, "look", verdict, box={**PENDING, "verdict": "pass"})
    row.data["head_at"] = since.isoformat()
    led.put(row)
    led.put(Row(f"board:{issue}/asks/a0", "ask", "open", since - timedelta(hours=1), since - timedelta(hours=1),
                refs=[f"board:{issue}"], data={"needs": "test", "who": ["bea"]}))
    (v,) = decided(pol, led, verdict + timedelta(minutes=31), "look")
    assert wakes(v)
    led.put(Row(f"board:{issue}/asks/a1", "ask", "open", verdict, verdict, refs=[f"board:{issue}"],
                data={"needs": "test", "who": ["bea"]}))
    (v,) = decided(pol, led, verdict + timedelta(minutes=31), "look")
    assert v[:2] == ("held", "ask_open")                        # asked: the row holds, as before


def want(sha: str = SHA) -> minter.Want:
    return minter.Want(f"{REPO}#1838", REPO, sha, "STK-4664", "bash check.sh", None, "", 1800)


def test_b_the_gate_waits_for_the_box_before_the_look_and_keeps_every_other_word():
    """A check waiting for its look waits for the box first and keeps the look as `then`; one waiting for a `go` keeps
    waiting for the go, which needs no frames; one that would pass waits for the box alone."""
    look = gate.Check("pending", "Waits for the look: `ok` on STK-4664", "It waits for the look: `ok` on STK-4664.",
                      why="look")
    got = gate._box_waits(want(), look)
    assert (got.conclusion, got.title, got.why, got.then) == ("pending", "Waits for the box check", "box", "look")
    assert got.summary.splitlines() == [f"Waits for the box check at {REPO}@0164aacb0164: it merges once the check "
                                        "passes there.", "It waits for the look: `ok` on STK-4664."]
    go = gate.Check("pending", "Waits for a `go`", "Waits for a `go` from ann.", why="go")
    assert (gate._box_waits(want(), go).why, gate._box_waits(want(), go).then) == ("go", "")
    passed = gate._box_waits(want(), gate.Check("success", "Passes", "Passes.", why="passed"))
    assert (passed.why, passed.then) == ("box", "")


def test_b_a_red_under_the_look_is_told_at_once_while_the_box_runs_too():
    """core.integrator `_word_waits` reads the look behind a box wait (`then`), as mandately#618 (STK-4799) needs. A box
    wait alone holds a red until its verdict is in: then a FAIL, or a record run's pass, is its builder's move, and the
    red goes to it once per head (STK-5968: the product's #2111 was red in `parent-tests` under both, and nobody was
    told)."""
    from mandately.core import integrator
    led = SQLiteLedger()
    change(led, 1838, "STK-4664", "box", at(3, 10, 38, 37), box=PENDING, then="look")
    c = {"ref": f"{REPO}#1838", "repo": REPO, "sha": SHA, "author": "agent-claude"}
    pol = policy.load(PACK)
    assert integrator._word_waits([c], [], {}, pol, led) == [c]
    row = led.get(f"git:{REPO}#1838")
    row.data["judged"].pop("then")
    led.put(row)
    assert integrator._word_waits([c], [], {}, pol, led) == []
    for judged in ({"conclusion": "failure", "box": {**PENDING, "verdict": "fail"}},
                   {"conclusion": "pending", "box": {**PENDING, "verdict": "pass", "record": "llm-replay"}}):
        row.data["judged"].update(judged)
        led.put(row)
        assert integrator._word_waits([c], [], {}, pol, led) == [c]
        assert integrator._word_waits([c], [], {integrator.RED + c["ref"]: SHA}, pol, led) == []   # told at this head


# --- C. the look waits behind its issue's own wait (STK-5058) ---------------------------------------------------------
TIMELINES_C = [         # (change, issue, its wait's mark, judged since, the wakes that should not be, the wait's end)
    (2411, "STK-6578", {"waiting_on": "merged STK-6458: wait for #2386 before raising the look"}, at(30, 9, 40),
     (at(30, 10, 10), at(30, 10, 40)), at(30, 11, 12)),
    (2434, "STK-6594", {"after": "STK-6647"}, at(31, 1, 39), (at(31, 2, 9), at(31, 2, 40)), at(31, 7, 30)),
]


@pytest.mark.parametrize("n, issue, mark, since, woke, end", TIMELINES_C, ids=lambda v: str(v))
def test_c_the_issue_s_own_wait_holds_the_look_wake_and_it_wakes_once_the_wait_ends(pol, n, issue, mark, since, woke,
                                                                                     end):
    """While `after` names open work or `waiting_on` has not ended, `ask_open` holds the look row (core.reactions
    `_look_held`), whose wake says why it waits (`owed`); `idle_wakes` finds nothing. Once the wait ends, with no
    look asked, the row wakes its builder as before. Neither the box row nor the red row reads the wait: a FAIL or a
    red is the builder's own to fix whatever the issue waits on (STK-6164)."""
    from mandately.core import health
    led = SQLiteLedger()
    change(led, n, issue, "look", since)
    on = mark.get("after") or "STK-6458"
    led.put(Row(f"board:{on}", "request", "building", FIRST, FIRST))
    work = led.get(f"board:{issue}")
    work.data["metadata"] = mark
    led.put(work)
    led.set_mark(reactions.ROWS, json.dumps({"reactions.look": FIRST.isoformat()}))     # the row ran from FIRST
    for t in woke:
        (v,) = decided(pol, led, t, "look")
        assert v[:2] == ("held", "ask_open")
    owe = reactions.owed(issue, pol, led, woke[-1])
    assert (owe.hold, owe.held) == ("ask_open", f"it waits on {mark.get('after') or mark['waiting_on']}")
    assert health._idle_wakes(led, since, woke[-1] + timedelta(minutes=1)) is None
    box = change(led, n + 1, issue, "box", since, conclusion="failure", box={**PENDING, "verdict": "fail"})
    assert wakes(decided(pol, led, woke[-1], "box")[0])         # a FAIL is no look: the wait holds nothing for it
    led.put(replace(box, closed=since, state="closed"))
    if "after" in mark:
        led.put(replace(led.get(f"board:{on}"), state="done", closed=end))
    else:
        led.put(Row(f"git:{REPO}#2386", "land", "closed", FIRST, end, closed=end, refs=[f"board:{on}"],
                    data={"repo": REPO, "issue": on, "merged_sha": SHA}))
    (v,) = decided(pol, led, end + timedelta(minutes=1), "look")
    assert wakes(v)

