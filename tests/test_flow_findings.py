"""Whether the work flows (STK-4541): the cases of 2026-12-01 that nothing found, and the checks the control plane's
cp-invariants made before STK-2582 deleted it, each a finding kind of core.health (`_flow`), kept as a finding row by
the watch's pass (core.health `keep`). Each kind fires on its case and is quiet without it.

Every name and time here is made up for the test."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from mandately.core import (checks, cracks, health, lander, needs_you, policy, repeats, roles, steps, timeouts,
                            wait_kinds, waits, words)
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core import lines as core_lines
from test_headline_health import ANN, pol, rules  # noqa: F401 - `pol`, `rules` are fixtures

NOW = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
SINCE = NOW - health.WINDOW


def ago(h: float) -> datetime:
    return NOW - timedelta(hours=h)


def issue(led, key: str, state: str = "todo", closed: datetime | None = None, opened: datetime | None = None,
          md: dict | None = None, **data) -> Row:
    row = Row(id=f"board:{key}", kind="request", state=state, opened=opened or ago(10), updated=closed or ago(10),
              closed=closed, outcome=state if closed else None, data={"metadata": md or {}, **data})
    led.put(row)
    return row


def said(led, rid: str, at: datetime, actor: str, kind: str = "person", event: str = "", **kw) -> None:
    led.record(Transition(rid, at, (led.get(rid) or Row(rid, "x", "x", at, at)).state, actor, kind,
                          event=event or f"{rid}@{at.isoformat()}", **kw))


def found(pol, led, kind: str) -> list[dict]:
    f = next((f for f in health.check(pol, led, NOW, SINCE) if f.kind == kind), None)
    if f is not None:
        assert ": " in core_lines.health_line(f, NOW, 24)       # its line reads
    return f.data["items"] if f is not None else []


def held(pol, led) -> list[dict]:
    """`machine_held`'s items and `stuck`'s: work machine_held counts that nothing it names holds is stuck's since
    STK-5240."""
    return found(pol, led, "machine_held") + found(pol, led, "stuck")


def nameless(rid: str, state: str, since: datetime) -> dict:
    """`stuck`'s item for work machine_held counts that nothing it names holds (STK-5240)."""
    return {"row": rid, "since": since.isoformat(),
            "blocks": [f"nothing it names holds it, and it stood still in `{state}` with no run on it"]}


# --- the cases of 2026-12-01 ------------------------------------------------------------------------------------------
def test_case_1_a_wait_that_names_the_works_own_open_item(pol):
    """STK-2286 waited on STK-4488, its own item."""
    led = SQLiteLedger()
    issue(led, "WX-1", md={"waiting_on": "WX-2 (its build), then the end note"})
    issue(led, "WX-2", parent="WX-1")
    issue(led, "WX-3")
    assert found(pol, led, "own_item_waits") == [{"row": "board:WX-1", "items": ["WX-2"]}]
    assert found(pol, led, "stale_waits") == []                 # named once, here
    issue(led, "WX-1", md={"waiting_on": "WX-3 (another request)"})
    assert found(pol, led, "own_item_waits") == []


def test_case_2_a_wait_whose_reason_ended(pol):
    """STK-3669 to STK-3672 waited on closed issues, STK-4472 on a person who had acted. STK-4418 read as a wait on a
    step filed after its wait was written, which its words could not name: since STK-5803 such a wait counts from that
    filing (core.health `_written`)."""
    led = SQLiteLedger()
    issue(led, "WX-5", state="done", closed=ago(5))
    issue(led, "WX-1", md={"waiting_on": "WX-5 (the export)"})
    assert found(pol, led, "stale_waits") == [{"row": "board:WX-1", "closed": ["WX-5"]}]
    issue(led, "WX-5")
    assert found(pol, led, "stale_waits") == []

    led = SQLiteLedger()
    issue(led, "WX-1", md={"waiting_on": "ann: her look at the frames"}, wait_since=ago(3).isoformat())
    said(led, "board:WX-1", ago(4), ANN)                        # before the wait: not an answer to it
    assert found(pol, led, "stale_waits") == []
    said(led, "board:WX-1", ago(1), ANN)
    assert found(pol, led, "stale_waits") == [{"row": "board:WX-1", "acted": ANN, "at": ago(1).isoformat()}]
    issue(led, "WX-1", md={"waiting_on": "ann: her look at the frames"}, wait_since=ago(3).isoformat(),
          route={"kind": "ask"})                                # an ask's own issue waits on Ann until she answers
    assert found(pol, led, "stale_waits") == []                 # (STK-4648)

    for filed in (ago(4), ago(2)):          # words name only issues filed before them: a wait dated before WX-9's
        led = SQLiteLedger()                # filing was written after it, and dated too early (STK-5803), not stale
        issue(led, "WX-1", md={"waiting_on": "WX-9, the push"}, wait_since=ago(3).isoformat())
        issue(led, "WX-9", opened=filed)
        assert found(pol, led, "stale_waits") == []


# STK-4821's wait as the doctor wrote it on 2026-12-06, the names made up: a day in prose is its reason, the closed
# issue it cites is its evidence
DATED = ("Waits on a date: the Builder's seat hit its weekly limit (resets 10 Dec 00:00 UTC), and the owner's ok on "
         "the frames (WX-5) stands")


def test_stk_5060_a_wait_with_a_reason_of_its_own_is_not_stale_though_every_issue_it_cites_closed(pol):
    """STK-4821 was found `stale_waits` the minute the doctor wrote its wait: it cited STK-5045, closed, as evidence,
    and waited for an agent's seat to reset on 10 Dec, a day no reader read. A wait that names a day to come (ISO or in
    prose), a person or an agent stands; one that names only closed issues, or a day gone by beside them, is stale."""
    led = SQLiteLedger()
    issue(led, "WX-5", state="done", closed=ago(5))
    for words in (DATED, "WX-5 is closed; the seat resets 2026-12-10", "WX-5 (the frames), then ann's look"):
        issue(led, "WX-1", md={"waiting_on": words})
        assert found(pol, led, "stale_waits") == [], words
        row = led.get("board:WX-1")
        assert not waits._ended(words, pol, led, today="2026-12-02")
        assert waits.held(row, pol, led, "2026-12-02") == f"waits on {words}"      # its wait holds the work
    for words in ("WX-5 (the frames)", "WX-5, merged 28 Nov", "WX-5, then the seat resets 2026-12-01"):
        issue(led, "WX-1", md={"waiting_on": words})
        assert found(pol, led, "stale_waits") == [{"row": "board:WX-1", "closed": ["WX-5"]}], words
        assert waits.held(led.get("board:WX-1"), pol, led, "2026-12-02") is None


def test_stk_5060_health_and_dispatch_read_a_wait_on_closed_issues_alike(pol):
    """`stale_waits` names a wait on closed issues exactly when dispatch's `named_closed` lets it hold nothing: neither
    reads the register, so a role of it beside closed issues ("then the Builder's seat") is no reason in either."""
    led = SQLiteLedger()
    issue(led, "WX-5", state="done", closed=ago(5))
    for words in (DATED, "WX-5 (the frames)", "WX-5, merged 28 Nov", "WX-5 (the frames), then ann's look",
                  "WX-5 (the frames), then the Builder's seat", "WX-5, then the seat resets 2026-12-01",
                  "WX-5 is closed; the seat resets 2026-12-10"):
        issue(led, "WX-1", md={"waiting_on": words})
        for register in (None, roles.pack()):
            stale = [f for f in health.check(pol, led, NOW, SINCE, register=register) if f.kind == "stale_waits"]
            assert bool(stale) == (waits.held(led.get("board:WX-1"), pol, led, "2026-12-02") is None), (words, register)


def test_stk_5060_a_day_written_in_prose_reads_as_its_day(pol):
    """core.checks `days_in`: each ISO day and each in prose, the year nearest the day of the read where none is said."""
    assert checks.days_in(DATED, "2026-12-06") == ["2026-12-10"]
    assert checks.days_in("from December 30, 2026 to 2027-01-04, or 2 Jan", "2026-12-28") == \
        ["2026-12-30", "2027-01-04", "2027-01-02"]
    assert checks.days_in("Mar 3rd, then 1 March 2025", "2026-12-06") == ["2027-03-03", "2025-03-01"]
    assert checks.days_in("mark 5, 31 Feb, 10 decibels, Dec 10:30, the 4th", "2026-12-06") == []


def test_case_3_a_day_written_in_a_persons_wait(pol):
    """STK-4235 waited on "the 14-day window, ... to 2026-12-13", read as a wait on a person."""
    led = SQLiteLedger()
    issue(led, "WX-1", md={"waiting_on": "the window, 2026-11-29 to 2026-12-13; the read starts after"})
    assert found(pol, led, "dated_waits") == [{"row": "board:WX-1", "dates": ["2026-12-13"]}]
    issue(led, "WX-1", md={"waiting_on": "2026-12-13: the window closes"})       # read as the day: no finding
    assert found(pol, led, "dated_waits") == []
    issue(led, "WX-1", md={"waiting_on": "ann: her hold of 2026-11-16"})          # a day gone by: history
    assert found(pol, led, "dated_waits") == []
    issue(led, "WX-5", state="done", closed=ago(5))
    issue(led, "WX-1", md={"waiting_on": "WX-5 merged; the read by 10 Dec"})      # a day in prose (STK-5060): its
    assert found(pol, led, "dated_waits") == [{"row": "board:WX-1", "dates": ["2026-12-10"]}]    # closed issue holds
    assert found(pol, led, "stale_waits") == []                                     # nothing, its day does
    issue(led, "WX-1", md={"waiting_on": "ann: her hold of 16 Nov"})
    assert found(pol, led, "dated_waits") == []


def test_stk_5145_a_day_in_a_wait_that_open_work_holds_is_its_context(pol):
    """STK-5141 waited, after its own open ask STK-5142, on a person's reply to it, and said when the set expires: the
    day is context, not what it waits for, so no `dated_waits` while the ask is open, and Starts now reads it as a wait
    on a person (core.wait_kinds `held_kind`). The ask closed, its day is all that is left, and it is found. An open ask
    on the work holds it the same way, and so does an open issue its words name."""
    led = SQLiteLedger()
    words = ("ann's reply on the open ask WX-2 (\"Make 8 moulds this week?\"), posted 2026-12-02 09:08 UTC. Nothing is "
             "made until she replies; with no reply by 2026-12-09 the set expires.")
    issue(led, "WX-2", md={"ledger_kind": "ask", "waiting_on": ANN}, parent="WX-1")
    issue(led, "WX-1", md={"waiting_on": words, "after": "WX-2"})
    assert found(pol, led, "dated_waits") == []
    assert waits.dated(led.get("board:WX-1"), pol, led, "2026-12-02") == []
    assert wait_kinds.held_kind("person", led.get("board:WX-1"), pol, led, "2026-12-02") == "person"
    issue(led, "WX-2", state="done", closed=ago(1), md={"ledger_kind": "ask"}, parent="WX-1")
    assert found(pol, led, "dated_waits") == [{"row": "board:WX-1", "dates": ["2026-12-09"]}]
    assert wait_kinds.held_kind("person", led.get("board:WX-1"), pol, led, "2026-12-02") == "date"
    issue(led, "WX-1", md={"waiting_on": "ann's answer; the offer ends 9 Dec"})
    assert found(pol, led, "dated_waits") == [{"row": "board:WX-1", "dates": ["2026-12-09"]}]
    led.put(Row(id="ask:WX-1:1", kind="ask", state="open", opened=ago(2), updated=ago(2), refs=["board:WX-1"]))
    assert found(pol, led, "dated_waits") == []                                     # an open ask on the work
    issue(led, "WX-3")
    issue(led, "WX-4", md={"waiting_on": "WX-3 to land, by 9 Dec"})
    assert found(pol, led, "dated_waits") == []                                     # an open issue it names


def test_case_13_a_request_whose_recorded_wait_ended(pol):
    """2026-12-01: "Waits on a person" listed STK-4407 for a wait recorded when it gave its slot up, long ended. Since
    STK-4745 it is named as the pass recorded it (core.dispatch `_keep_freed`): its wait ended with work an agent can
    take (`back`) and no slot came back past SETTLE. A wait that stands, or one that ended with no work for an agent,
    is no finding, and neither is one an admission row holds back (a full WIP, a higher class waiting: STK-4844 and
    STK-5032, which filed STK-5037); tests/test_slot_lands.py drives each case through the pass."""
    led = SQLiteLedger()
    admitted = {"verdict": "admit", "why": "A14: a slot is free", "at": ago(1).isoformat()}
    issue(led, "WX-1", state="in_progress", admission=admitted,
          freed={"wait": None, "at": ago(5).isoformat(), "back": ago(1).isoformat()})
    assert found(pol, led, "freed_waits") == [{"row": "board:WX-1", "since": ago(1).isoformat(),
                                               "why": "A14: a slot is free"}]
    issue(led, "WX-1", state="in_progress", admission=admitted,
          freed={"wait": None, "at": ago(5).isoformat(), "back": (NOW - health.SETTLE / 2).isoformat()})
    assert found(pol, led, "freed_waits") == []                 # the pass's own follow-up comes first
    for verdict, why in (("block", "A14: every WIP slot is held"), ("block", "A14: a lower class never jumps a "
                                                                    "waiting higher one"),
                         ("hold", "A15: harness work at its split cap while product work waits")):
        issue(led, "WX-1", state="in_progress", admission={"verdict": verdict, "why": why, "at": ago(1).isoformat()},
              freed={"wait": None, "at": ago(5).isoformat(), "back": ago(1).isoformat()})
        assert found(pol, led, "freed_waits") == [], why        # the rules' own wait
    for freed in ({"wait": "waits on WX-2 (land_after)", "at": ago(5).isoformat()},     # a wait that stands
                  {"wait": None, "at": ago(5).isoformat()}):    # ended, with no work for an agent: a held close
        issue(led, "WX-1", state="in_progress", freed=freed)
        assert found(pol, led, "freed_waits") == []


def test_case_9_an_ask_and_its_own_issue_out_of_step(pol):
    """STK-4343: its ask was over and its issue stayed open."""
    led = SQLiteLedger()
    issue(led, "WX-9")
    ask = Row(id="board:WX-1/asks/e1", kind="ask", state="answered", opened=ago(3), updated=ago(1), closed=ago(1),
              outcome="answered", refs=["board:WX-1", "board:WX-9"], data={"child": "WX-9", "by": ANN})
    led.put(ask)
    assert found(pol, led, "ask_issues") == [{"row": "board:WX-9", "ask": "over", "on": "board:WX-1"}]
    issue(led, "WX-9", state="done", closed=ago(0.9))
    assert found(pol, led, "ask_issues") == []
    ask.closed, ask.state = None, "open"
    led.put(ask)
    assert found(pol, led, "ask_issues") == [{"row": "board:WX-9", "ask": "open", "on": "board:WX-1"}]


STK_4984 = ("f=$(mktemp) && { echo '/note counted'; df -P -k /; } > \"$f\" && multica issue comment add WX-1 "
            "--content-file \"$f\" && echo posted-to-WX-1; rm -f \"$f\"")


def failed_step(led, key: str = "WX-7", command: str = STK_4984, expected: str | None = "posted-to-WX-1") -> Row:
    row = Row(id=f"board:{key}", kind="step", state="opened", opened=ago(30), updated=ago(30), refs=["board:WX-1"],
              data={"request": "WX-1", "person": ANN, "command": command, "expected": expected, "reply": "done"})
    led.put(row)
    return row


def test_a_step_whose_run_did_not_work_stk_4984_and_stk_4909(pol):
    """2026-12-05: STK-4984's command exited 0 and its output lacked the expected text (its note went to a `mktemp`
    file the board's command line refused, and a trailing `; rm -f` exited 0); STK-4909's exited 1. The runner told
    the ledger each (core.steps `ran`), and nothing acted on it. Each is a `failed_steps` finding while its step is open
    and its command the one that ran, with what a heal's text names (TEXT_FACTS): never the output, which stays on
    the person's machine (the owner's decision of 2026-12-06)."""
    led = SQLiteLedger()
    failed_step(led)
    failed_step(led, "WX-8", "sudo py-spy record -d 360 -o watch.svg -p 1", None)
    steps.ran(led, "WX-7", ANN, "lap", ago(3), "failed", 0, False)
    steps.ran(led, "WX-8", ANN, "lap", ago(2), "failed", 1, None)
    assert found(pol, led, "failed_steps") == [
        {"row": "board:WX-7", "request": "WX-1", "exit": 0, "matched": False, "at": ago(3).isoformat(), "runner": "lap"},
        {"row": "board:WX-8", "request": "WX-1", "exit": 1, "matched": None, "at": ago(2).isoformat(), "runner": "lap"}]
    f = next(f for f in health.check(pol, led, NOW, SINCE) if f.kind == "failed_steps")
    assert f.data[health.FACTS]["board:WX-7"] == {
        "step": "WX-7", "request": "WX-1", "command": f"\n\n```\n{STK_4984}\n```\n\n",
        "exit": "exit code 0, and its output did not contain the expected text",
        "expected": "exit code 0 and `posted-to-WX-1` in its output"}
    assert (f.data[health.FACTS]["board:WX-8"]["exit"], f.data[health.FACTS]["board:WX-8"]["expected"]) == (
        "exit code 1", "exit code 0")
    assert set(health.TEXT_FACTS["failed_steps"]) == set(f.data[health.FACTS]["board:WX-7"])
    line = core_lines.health_line(f, NOW, 24)
    assert "WX-7 for WX-1, exit code 0, its output without the expected text, at " in line
    assert "WX-8 for WX-1, exit code 1, at " in line

    steps.expire(led, NOW + steps.RAN_KEEP)                     # the runner's word on the page goes after 24 hours
    assert steps.replies(led, ANN, NOW + steps.RAN_KEEP) == {} and len(found(pol, led, "failed_steps")) == 2
    steps.ran(led, "WX-8", ANN, "lap", ago(1), "refused", why="the shell cannot read its command")
    steps.ran(led, "WX-8", ANN, "lap", ago(1), steps.LAPSED, why=steps.LAPSED_WHY)
    assert len(found(pol, led, "failed_steps")) == 2            # a run that never ran its command changes nothing
    steps.ran(led, "WX-8", ANN, "lap", ago(0.5), "ok", 0, None)
    assert [i["row"] for i in found(pol, led, "failed_steps")] == ["board:WX-7"]   # a run that worked clears it
    failed_step(led, command=STK_4984.replace("; rm", " && rm"))
    assert found(pol, led, "failed_steps") == []               # its command changed since the run: no longer it


def test_a_failed_step_is_kept_past_the_runners_word_and_resolved_once_its_step_closes(pol):
    """The finding row outlives the runner's word on the step (core.steps RAN_KEEP): its mark goes only once a run
    of it works or it closes."""
    led = SQLiteLedger()
    step = failed_step(led)
    steps.ran(led, "WX-7", ANN, "lap", ago(1), "failed", 1, False)
    health.keep(pol, led, NOW)
    rid = health.finding_id("failed_steps", "board:WX-7")
    later = NOW + steps.RAN_KEEP + timedelta(hours=1)
    steps.expire(led, later)
    health.keep(pol, led, later)
    assert led.get(rid).state == health.OPEN and steps.replies(led, ANN, later) == {}
    step.closed, step.state, step.outcome = later, "cancelled", "cancelled"
    led.put(step)
    steps.expire(led, later)
    health.keep(pol, led, later + timedelta(minutes=1))
    assert led.get(rid).state == health.RESOLVED and steps.failures(led) == {}


def test_case_11_a_step_for_work_that_closed(pol):
    """STK-4484: a person's step stood after what it was for had ended."""
    led = SQLiteLedger()
    issue(led, "WX-1")
    led.put(Row(id="board:WX-7", kind="step", state="filed", opened=ago(5), updated=ago(5), refs=["board:WX-1"],
                data={"request": "WX-1"}))
    assert found(pol, led, "stale_steps") == []
    issue(led, "WX-1", state="done", closed=ago(1))
    assert found(pol, led, "stale_steps") == [{"row": "board:WX-7", "for": "board:WX-1",
                                               "closed": ago(1).isoformat()}]
    led = SQLiteLedger()
    issue(led, "WX-1", state="done", closed=ago(1))
    led.put(Row(id="board:WX-8", kind="step", state="filed", opened=ago(0.5), updated=ago(0.5), refs=["board:WX-1"],
                data={"request": "WX-1"}))                      # filed after its work closed: a later check
    assert found(pol, led, "stale_steps") == []                 # (STK-3364)


# STK-4522, STK-4523 and repeat_ask (1f1b912d^:cp/steps/invariants.py:812-818): a question asked again while the
# first still stands, or re-asked after it was answered. Each row: the ask it answered or left open, the ask that
# asks it again, what `asked_again` finds, and the shape that tells the two apart once it changes.
ASKED_AGAIN = (
    ("STK-4522 and STK-4523 asked again what a person had decided",
     Row(id="board:WX-1/asks/e1", kind="ask", state="answered", opened=ago(30), updated=ago(28), closed=ago(28),
         outcome="yes", refs=["board:WX-1"],
         data={"shape": {"what": "May the pages name another company's products?"}, "needs": "decide", "by": ANN}),
     dict(id="board:WX-1/asks/e2", kind="ask", state="open", opened=ago(2), updated=ago(2), refs=["board:WX-1"]),
     {"shape": {"what": "May the pages name another company's products?"}, "needs": "decide"},
     [{"row": "board:WX-1", "word": "decide", "reply": "yes", "by": ANN, "at": ago(28).isoformat()}],
     {"what": "Item 12: file it now, or wait?"}),
    ("repeat_ask: one question open on two issues at once",
     Row(id="board:WX-1/asks/e1", kind="ask", state="open", opened=ago(3), updated=ago(3), refs=["board:WX-1"],
         data={"shape": {"what": "Ship the release train today?"}, "needs": "ship"}),
     dict(id="board:WX-2/asks/e1", kind="ask", state="open", opened=ago(1), updated=ago(1), refs=["board:WX-2"]),
     {"shape": {"what": "Ship the release train today?"}, "needs": "ship"},
     [{"row": "board:WX-2", "word": "ship", "also": "board:WX-1"}],
     {"what": "Ship WX-2's fix today?"}),
)


@pytest.mark.parametrize("name, first, second_kw, q, want, cleared", ASKED_AGAIN, ids=[row[0] for row in ASKED_AGAIN])
def test_asked_again_a_question_repeated_or_still_open(pol, name, first, second_kw, q, want, cleared):
    led = SQLiteLedger()
    led.put(first)
    second = Row(data=dict(q), **second_kw)
    led.put(second)
    assert found(pol, led, "asked_again") == want
    second.data = {**q, "shape": cleared}
    led.put(second)
    assert found(pol, led, "asked_again") == []


def test_asked_again_leaves_out_the_asks_that_ask_again_by_design(pol):
    """An incident's ask comes again every `reask_min` while it fires (core.incidents `_ask_server`), and a time
    limit's on each round (core.timeouts), with the same question."""
    for mark in ({"incident": "incident:api-down"}, {"timeout": {"row": "board:WX-1", "wait": "in_review"}}):
        led = SQLiteLedger()
        q = {"shape": {"what": "The api is down. Start it again?"}, "needs": "decide", **mark}
        led.put(Row(id="board:WX-1/asks/e1", kind="ask", state="answered", opened=ago(3), updated=ago(2),
                    closed=ago(2), outcome="start", refs=["board:WX-1"], data={**q, "by": ANN}))
        led.put(Row(id="board:WX-1/asks/e2", kind="ask", state="open", opened=ago(1), updated=ago(1),
                    refs=["board:WX-1"], data=q))
        assert found(pol, led, "asked_again") == []


def test_case_6_a_wake_repeated_with_nothing_between(pol):
    """A look reminder (2026-12-01): its builder woken at 30 and 60 minutes, and nothing moved between."""
    led = SQLiteLedger()
    rid = "git:wexby/api#5"
    led.put(Row(id=rid, kind="land", state="open", opened=ago(5), updated=ago(1), refs=["board:WX-1"]))
    said(led, rid, ago(2), "mandately", "bot", event="F", rule="change.waits", data={"reaction": "look"})
    said(led, rid, ago(1), "mandately", "bot", event="F#2", rule="change.waits", data={"fact": "F", "reaction": "look"})
    assert found(pol, led, "idle_wakes") == [{"row": rid, "reaction": "look", "wakes": 2,
                                              "since": ago(2).isoformat()}]
    said(led, rid, ago(1.5), "github", "bot")                   # its head moved between the wakes
    assert found(pol, led, "idle_wakes") == []

    led = SQLiteLedger()                                        # a hold keeps the wake: its note is no wake
    led.put(Row(id=rid, kind="land", state="open", opened=ago(5), updated=ago(1), refs=["board:WX-1"]))
    said(led, rid, ago(2), "mandately", "bot", event="F", rule="change.waits", data={"reaction": "look"})
    said(led, rid, ago(1.5), "mandately", "bot", event="F#held", rule="change.waits.held",
         data={"fact": "F", "reaction": "look"})
    assert found(pol, led, "idle_wakes") == []
    said(led, rid, ago(1), "mandately", "bot", event="F#2", rule="change.waits", data={"fact": "F", "reaction": "look"})
    assert found(pol, led, "idle_wakes") == [{"row": rid, "reaction": "look", "wakes": 2,
                                              "since": ago(2).isoformat()}]


def test_case_5_a_passed_commit_on_no_agent_branch(pol):
    """STK-2024: the Lander found 18c281ec on no agent branch, and nothing said it waited there (STK-4486)."""
    led = SQLiteLedger()
    issue(led, "WX-1", state="in_review", reviews=[{"sha": "abc1234", "word": "pass", "at": ago(3).isoformat()}],
          review_repos={"abc1234": ""})
    assert found(pol, led, "unfound_passes") == []              # not looked up yet
    led.set_mark(lander.mark("WX-1", ""), "abc1234")
    assert found(pol, led, "unfound_passes") == [{"row": "board:WX-1", "sha": "abc1234", "at": ago(3).isoformat()}]


def test_case_7_a_word_from_the_page_no_pass_took(pol):
    """STK-4518: a word given on the page that Mandately could not take."""
    led = SQLiteLedger()
    issue(led, "WX-1")
    words.say(led, ANN, "Ann", "WX-1", "continue", at=ago(1))
    led.set_cursor("watch:board", ago(2))
    assert found(pol, led, "untaken_words") == []               # no pass since: the next one takes it
    led.set_cursor("watch:board", ago(0.5))
    assert found(pol, led, "untaken_words") == [{"row": "board:WX-1", "text": "continue", "at": ago(1).isoformat()}]

    led = SQLiteLedger()
    issue(led, "WX-1")
    said(led, "board:WX-1", ago(1), ANN, event="ui:abc", verdict="refuse", reason="Ann holds no right for `go`.",
         data={"via": "ui"})                                    # a page word its pass refused: named once, a refusal
    assert found(pol, led, "untaken_words") == []
    assert [f.units for f in health.check(pol, led, NOW, SINCE) if f.kind == "refused"] == [["board:WX-1"]]


# --- the control plane's cp-invariants (1f1b912d^:cp/steps/invariants.py) ---------------------------------------------
def test_stuck_a_wait_or_after_that_names_the_work_or_work_above_it(pol):
    """STK-5216's `after` named its parent STK-5214, the Doctor's wait held it, and both stood still five hours
    (STK-5240). Such a wait never ends: core.waits reads it as nothing, and `stuck` names it to be taken out. The
    `after` half was the control plane's `after_ancestor` (invariants.py:1045-1062)."""
    led = SQLiteLedger()
    issue(led, "WX-1")
    issue(led, "WX-2", parent="WX-1", md={"after": "WX-1, WX-7"})
    issue(led, "WX-7")
    issue(led, "WX-3", parent="WX-1", md={"waiting_on": "WX-1's merge"}, wait_since=ago(4).isoformat())
    issue(led, "WX-4", md={"waiting_on": "Ann, on WX-1"})                   # a person: it stands, WX-1 its context
    wait = "itself or work above it, open while it is, so Mandately reads that wait as nothing: take it out"
    assert found(pol, led, "stuck") == [{"row": "board:WX-2", "since": ago(10).isoformat(),
                                         "blocks": [f"its wait names WX-1, {wait}"]},
                                        {"row": "board:WX-3", "since": ago(4).isoformat(),
                                         "blocks": [f"its wait names WX-1, {wait}"]}]
    assert waits.held(led.get("board:WX-3"), pol, led, "2026-12-02") is None     # dispatch and the slots: nothing
    assert waits.held(led.get("board:WX-4"), pol, led, "2026-12-02") == "waits on Ann, on WX-1"
    issue(led, "WX-2", parent="WX-1", md={"after": "WX-7"})
    issue(led, "WX-3", parent="WX-1")
    assert found(pol, led, "stuck") == []


def test_stuck_landed_work_no_rule_closes_from_the_end_of_its_quiet_time(pol):
    """STK-5143 stood merged from the end of its quiet time on 2026-12-07 until a person closed it the next day: its
    close held on nothing, and no rule of core.closing closed it (STK-5240). Here a request with no plan whose own
    change merged with no commit the Reviewer passed: its own change closes it, and none that counts does."""
    led = SQLiteLedger()
    issue(led, "WX-1", state="in_review", route={"kind": "request", "start": "alone"}, plan=[
        {"key": "WX-1", "title": "Itself", "role": "Lander", "order": 1, "comment": "c1"}], opened=ago(30))
    said(led, "board:WX-1", ago(20), "agent-conductor", "agent", event="c1#plan", rule="plan.filed")
    merged_change(led, "WX-1", ago(3))
    said(led, "git:wexby/api#5", ago(3), "github", "bot", event="m5")      # its merge, after the plan named it
    issue(led, "WX-2", state="cancelled", closed=ago(5), parent="WX-1")
    assert found(pol, led, "stuck") == []                       # it closes: a cancelled sub-issue is none
    issue(led, "WX-1", state="in_review", route={"kind": "request", "start": "alone"}, opened=ago(30),
          plan=[{"key": "WX-1", "title": "Itself", "role": "Lander", "order": 1, "comment": "c1"},
                {"key": "WX-3", "title": "Its own build", "role": "Lander", "order": 2, "comment": "c1"}])
    issue(led, "WX-3", state="cancelled", closed=ago(4), parent="WX-1")
    assert found(pol, led, "stuck") == []                       # a cancelled item leaves its plan: it closes
    issue(led, "WX-1", state="in_review", route={"kind": "request", "start": "alone"}, opened=ago(30),
          plan=[{"key": "WX-4", "title": "Its build", "role": "Lander", "order": 1, "comment": "c1"}])
    issue(led, "WX-4", state="cancelled", closed=ago(4), parent="WX-1")
    quiet_end = ago(3) + timedelta(minutes=120)
    assert found(pol, led, "stuck") == [{"row": "board:WX-1", "since": quiet_end.isoformat(), "blocks": [
        "its work landed and nothing holds its close, but no rule closes it: its own change closes it, and none that "
        "counts carries a commit the Reviewer passed on it"]}]


def test_stuck_never_names_a_request_held_open_for_its_class_s_quiet_days(pol):
    """STK-5303, a class's request (lifecycle.yml `repeats`), landed on 12-09 and its done was refused until its class
    read zero for 7 days; `stuck` named it from 12:13 that day, as work no rule closes. core.repeats closes it, so
    neither `stuck` nor `machine_held` names it while its class row is open with its work's close kept."""
    led = SQLiteLedger()
    in_review(pol, led, "WX-1", ago(20), route={"kind": "request", "start": "alone"},
              plan=[{"key": "WX-4", "title": "Its build", "role": "Lander", "order": 1, "comment": "c1"}])
    said(led, "board:WX-1", ago(20), "agent-conductor", "agent", event="c1#plan", rule="plan.filed")
    merged_change(led, "WX-1", ago(3))
    said(led, "git:wexby/api#5", ago(3), "github", "bot", event="m5")
    issue(led, "WX-4", state="cancelled", closed=ago(4), parent="WX-1")
    assert [i["row"] for i in held(pol, led)] == ["board:WX-1"]
    row = Row(id="repeat:escape src/x.py/1", kind=repeats.KIND, state=repeats.OPEN, opened=ago(20), updated=ago(2),
              data={"class": "escape src/x.py", "kind": "escape", "round": 1, "issue": "WX-1"})
    led.put(row)
    assert [i["row"] for i in held(pol, led)] == ["board:WX-1"]                # its work never closed done yet
    row.data[repeats.FIXED] = ago(2.5).isoformat()
    led.put(row)
    assert held(pol, led) == []                                 # it waits out its class's quiet days
    row.state = repeats.CLOSED
    led.put(row)
    assert [i["row"] for i in held(pol, led)] == ["board:WX-1"]


@pytest.mark.parametrize("kind", ["", "code"])
def test_stuck_never_names_an_items_after_on_its_own_request_planned_onto_itself(pol, kind):
    """STK-5390 (`after: STK-5169`, `after_kind: code`) was told to take out its `after` on its parent STK-5169, planned
    onto itself, though core.dispatch `_after_met` holds it until STK-5169's own build lands (and is live, for `code`):
    that wait ends (STK-5391). The same `after` under a request whose plan does not name itself, or on a grandparent,
    never ends, and is still named; so is a person's wait on the parent. Intake's `_wait_above` reads it the same."""
    from types import SimpleNamespace
    from mandately.core import intake
    led = SQLiteLedger()
    md = {"after": "WX-1", **({"after_kind": kind} if kind else {})}
    issue(led, "WX-1", route={"kind": "request", "start": "alone"}, plan=[
        {"key": "WX-1", "title": "Its contract", "role": "Lander", "order": 1, "comment": "c1"},
        {"key": "WX-2", "title": "Its reader", "role": "Lander", "order": 2, "after": ["WX-1"], "comment": "c1"}])
    issue(led, "WX-2", parent="WX-1", md=md)
    issue(led, "WX-3", parent="WX-2", md={"after": "WX-1"})                # its grandparent
    issue(led, "WX-5", parent="WX-1", md={"waiting_on": "WX-1's merge"}, wait_since=ago(4).isoformat())
    wait = "itself or work above it, open while it is, so Mandately reads that wait as nothing: take it out"
    assert [i["row"] for i in found(pol, led, "stuck")] == ["board:WX-2", "board:WX-3", "board:WX-5"]  # no plan yet
    said(led, "board:WX-1", ago(9), "agent-conductor", "agent", event="c1#plan", rule="plan.filed")
    assert found(pol, led, "stuck") == [{"row": "board:WX-3", "since": ago(10).isoformat(),
                                         "blocks": [f"its wait names WX-1, {wait}"]},
                                        {"row": "board:WX-5", "since": ago(4).isoformat(),
                                         "blocks": [f"its wait names WX-1, {wait}"]}]
    for key, names in (("WX-2", []), ("WX-3", ["WX-1"]), ("WX-5", ["WX-1"])):
        assert waits.on_itself(led.get(f"board:{key}"), pol, led) == names
        intake._wait_above(SimpleNamespace(at=NOW), led.get(f"board:{key}"), pol, led)
        assert [t.event for t in led.transitions(f"board:{key}") if t.rule == "intake.wait_above"] == \
            [f"board:{key}#wait_above:WX-1" for _ in names]
    assert waits.on_itself(led.get("board:WX-2"), pol, led, "WX-1's merge") == ["WX-1"]    # a wait about to be written
    issue(led, "WX-1", route={"kind": "request", "start": "alone"}, plan=[
        {"key": "WX-2", "title": "Its reader", "role": "Lander", "order": 1, "comment": "c1"}])
    assert [i["row"] for i in found(pol, led, "stuck")] == ["board:WX-2", "board:WX-3", "board:WX-5"]


def _passed_change(led, key: str, at: datetime, reviews: bool) -> None:
    """`merged_change` at head `abc1234`, which the Reviewer passed on `key` when `reviews`."""
    merged_change(led, key, at)
    land = led.get("git:wexby/api#5")
    land.data["head_sha"] = "abc1234"
    led.put(land)
    row = led.get(f"board:{key}")
    row.data["reviews"] = [{"sha": "abc1234", "word": "pass", "by": "reviewer@wexby.test",
                            "at": (at - timedelta(minutes=30)).isoformat()}] if reviews else []
    led.put(row)


def test_stuck_names_a_missing_pass_only_when_no_merged_change_carries_one(pol):
    """STK-5303's landed change carried a commit the Reviewer passed, and `stuck` said none did: it said so of all work
    its own change closes, without reading the pass (STK-5391). It says so only when none carries one, and otherwise
    names what core.closing `due` found: a change merged before its plan named it, or its passed change merged."""
    led = SQLiteLedger()
    route, built = {"kind": "request", "start": "alone"}, [
        {"key": "WX-4", "title": "Its build", "role": "Lander", "order": 1, "comment": "c1"}]
    issue(led, "WX-1", state="in_review", route=route, opened=ago(30), plan=built)
    said(led, "board:WX-1", ago(20), "agent-conductor", "agent", event="c1#plan", rule="plan.filed")
    issue(led, "WX-4", state="cancelled", closed=ago(4), parent="WX-1")
    _passed_change(led, "WX-1", ago(3), reviews=False)
    said(led, "git:wexby/api#5", ago(3), "github", "bot", event="m5")
    landed = "its work landed and nothing holds its close, but no rule closes it: its own change closes it, and "
    quiet_end = (ago(3) + timedelta(minutes=120)).isoformat()
    assert found(pol, led, "stuck") == [{"row": "board:WX-1", "since": quiet_end, "blocks": [
        landed + "none that counts carries a commit the Reviewer passed on it"]}]
    _passed_change(led, "WX-1", ago(3), reviews=True)
    assert found(pol, led, "stuck") == []                       # it closes
    said(led, "board:WX-1", ago(2.5), "mandately", "system", event=f"board:WX-1@{ago(3).isoformat()}")
    assert found(pol, led, "stuck") == [{"row": "board:WX-1", "since": quiet_end, "blocks": [
        landed + "its passed change merged"]}]                  # its close was recorded once and did not take

    led = SQLiteLedger()
    issue(led, "WX-1", state="in_review", route=route, opened=ago(30),
          plan=[{"key": "WX-1", "title": "Itself", "role": "Lander", "order": 1, "comment": "c1"}])
    _passed_change(led, "WX-1", ago(3), reviews=True)
    said(led, "git:wexby/api#5", ago(3), "github", "bot", event="m5")
    said(led, "board:WX-1", ago(2), "agent-conductor", "agent", event="c1#plan", rule="plan.filed")
    assert [i["blocks"] for i in found(pol, led, "stuck")] == [
        [landed + "each of its changes merged before its plan named it"]]


@pytest.mark.parametrize("state,outcome,closes", [("cancelled", "done", False), ("done", "cancelled", True)])
def test_stuck_an_item_closed_again_is_read_by_the_state_it_closed_in_last(pol, state, outcome, closes):
    """A row closed again keeps the outcome of its first close (core.engine: `row.outcome or state`): on the host's
    12-08 export STK-2571 is done with outcome `cancelled` and STK-879 cancelled with outcome `done`. Done is read from
    the state it is in, so an item done, then cancelled, leaves its plan, and one cancelled, then done, closes its
    request (STK-5240)."""
    led = SQLiteLedger()
    issue(led, "WX-1", state="in_review", route={"kind": "request", "start": "alone"}, opened=ago(30),
          plan=[{"key": "WX-4", "title": "Its build", "role": "Lander", "order": 1, "comment": "c1"}])
    said(led, "board:WX-1", ago(20), "agent-conductor", "agent", event="c1#plan", rule="plan.filed")
    merged_change(led, "WX-1", ago(3))
    said(led, "git:wexby/api#5", ago(3), "github", "bot", event="m5")
    item = issue(led, "WX-4", state=state, closed=ago(4), parent="WX-1")
    item.outcome = outcome
    led.put(item)
    assert found(pol, led, "stuck") == ([] if closes else [{
        "row": "board:WX-1", "since": (ago(3) + timedelta(minutes=120)).isoformat(), "blocks": [
            "its work landed and nothing holds its close, but no rule closes it: its own change closes it, and none "
            "that counts carries a commit the Reviewer passed on it"]}])


def test_unreleased_work_an_agent_holds(pol):
    """todo_leak and running_leak: work an agent holds that nobody released."""
    led = SQLiteLedger()
    issue(led, "WX-1", route={"kind": "request", "start": "release"}, assignee="agent-claude",
          assignee_type="agent")
    assert found(pol, led, "unreleased_work") == [{"row": "board:WX-1", "holder": "agent"}]
    said(led, "board:WX-1", ago(1), ANN, verdict="proceed", rule="command.release")
    assert found(pol, led, "unreleased_work") == []
    issue(led, "WX-2", route={"kind": "request", "start": "release"}, assignee="agent-claude", assignee_type="agent",
          drafting={"agent": "agent-claude", "by": ANN})        # a `draft` gave it to the Planner
    assert found(pol, led, "unreleased_work") == []


def test_unreleased_work_nobody_holds_in_todo(pol):
    """todo_leak (tools/release_guard.py:438-443): unreleased work in `todo` that nobody holds (STK-938, filed straight
    into todo), once its pass has had time to read a person's assignment as a release."""
    led = SQLiteLedger()
    row = issue(led, "WX-1", route={"kind": "request", "start": "release"})
    row.updated = NOW - timedelta(minutes=5)
    led.put(row)
    assert found(pol, led, "unreleased_work") == []             # just moved: the pass reads its release first
    issue(led, "WX-1", route={"kind": "request", "start": "release"})
    assert found(pol, led, "unreleased_work") == [{"row": "board:WX-1", "holder": "nobody"}]
    issue(led, "WX-1", state="backlog", route={"kind": "request", "start": "release"})
    assert found(pol, led, "unreleased_work") == []             # in backlog it waits for its release
    issue(led, "WX-1", route={"kind": "request", "start": "release"})
    pol.selection = {"params": {"standing": ["WX-1"]}}
    assert found(pol, led, "unreleased_work") == []             # a standing issue starts with no release


def test_twins_two_open_requests_that_read_alike(pol):
    """duplicates: no two open issues do the same work (core.twins notes it at admission)."""
    led = SQLiteLedger()
    issue(led, "WX-1")
    issue(led, "WX-2", twins={"keys": ["WX-1"], "at": ago(2).isoformat(), "posted": True})
    assert found(pol, led, "twins") == [{"row": "board:WX-2", "twin": "board:WX-1"}]
    issue(led, "WX-1", state="cancelled", closed=ago(1))
    assert found(pol, led, "twins") == []


def test_twins_clears_once_the_pair_is_told_apart_with_neither_closed(pol):
    """STK-4972: two of Mandately's repeat requests for different kinds were admitted as twins before they carried a
    signature; their `repeat:*` rows tell them apart now, as a signature set on the board since does."""
    led = SQLiteLedger()
    title = "A finding keeps coming back: {}, 2 times in 14 days"
    issue(led, "WX-1", title=title.format("main"))
    issue(led, "WX-2", title=title.format("twins"), twins={"keys": ["WX-1"], "at": ago(2).isoformat(), "posted": True})
    assert found(pol, led, "twins") == [{"row": "board:WX-2", "twin": "board:WX-1"}]
    for key, kind in (("WX-1", "main"), ("WX-2", "twins")):
        led.put(Row(id=f"repeat:{kind}/1", kind="repeat", state="open", opened=ago(3), updated=ago(3),
                    refs=[f"board:{key}"], data={"kind": kind, "round": 1, "issue": key}))
    assert found(pol, led, "twins") == []
    led = SQLiteLedger()
    issue(led, "WX-1", title=title.format("main"), md={"signature": "host/asks"})
    issue(led, "WX-2", title=title.format("twins"), md={"signature": "gate/asks"},
          twins={"keys": ["WX-1"], "at": ago(2).isoformat(), "posted": True})
    assert found(pol, led, "twins") == []


def test_standing_closed_a_standing_issue_that_closed(pol):
    """standing_open: a standing issue stays open (the learnings issue closed by a drain's pull request)."""
    led = SQLiteLedger()
    pol.selection = {"params": {"standing": ["WX-79"]}}
    issue(led, "WX-79")
    assert found(pol, led, "standing_closed") == []
    issue(led, "WX-79", state="done", closed=ago(1))
    assert found(pol, led, "standing_closed") == [{"row": "board:WX-79", "state": "done"}]
    pol.selection = {}
    assert found(pol, led, "standing_closed") == []
    pol.standing = [policy.Standing(klass="E", issue="WX-79")]   # classes.yml `standing`, by its key
    assert found(pol, led, "standing_closed") == [{"row": "board:WX-79", "state": "done"}]


def test_blocked_unasked_blocked_with_no_open_ask(pol):
    """blocked_no_ask: agent-held work blocked 2 hours with no open ask to a person in its lineage, or in the lineage of
    an issue its `after` names."""
    led = SQLiteLedger()
    issue(led, "WX-1")
    issue(led, "WX-2", parent="WX-1")
    issue(led, "WX-3", state="blocked", parent="WX-1", assignee="agent-claude", assignee_type="agent",
          md={"after": "WX-7"})
    issue(led, "WX-7")
    issue(led, "WX-8", parent="WX-7")
    led.record(Transition("board:WX-3", ago(3), "blocked", "agent-claude", "agent", from_state="in_progress",
                          event="e-blocked"))
    assert found(pol, led, "blocked_unasked") == [{"row": "board:WX-3", "since": ago(3).isoformat()}]
    for on in ("board:WX-2", "board:WX-8"):     # an ask on its sibling, or under the issue its `after` names
        ask = Row(id=f"{on}/asks/e1", kind="ask", state="open", opened=ago(1), updated=ago(1), refs=[on],
                  data={"needs": "decide"})
        led.put(ask)
        assert found(pol, led, "blocked_unasked") == []
        ask.closed, ask.state = ago(0.5), "answered"
        led.put(ask)
    assert len(found(pol, led, "blocked_unasked")) == 1
    issue(led, "WX-3", state="blocked", parent="WX-1", assignee=ANN, assignee_type="person")
    assert found(pol, led, "blocked_unasked") == []             # a person's own blocked work


def test_blocked_unasked_after_a_to_ask_the_role_answered_until_the_work_moves(pol):
    """STK-4762, STK-4864 and STK-4677 (STK-4929): blocked with an ask `to: Conductor` that the Conductor answered
    minutes later. The answered ask holds nothing, so it is found 2 hours after it was blocked; with the issue it
    now waits on in its `after` and moved to `todo`, it is found no more."""
    led = SQLiteLedger()
    issue(led, "WX-3", state="blocked", assignee="agent-claude", assignee_type="agent")
    issue(led, "WX-7")
    led.record(Transition("board:WX-3", ago(3), "blocked", "agent-claude", "agent", from_state="built",
                          event="e-blocked"))
    led.put(Row(id="board:WX-3/asks/e1", kind="ask", state="answered", opened=ago(3), updated=ago(2.9),
                closed=ago(2.9), refs=["board:WX-3"], data={"needs": "decide", "to": "agent-conductor"}))
    assert found(pol, led, "blocked_unasked") == [{"row": "board:WX-3", "since": ago(3).isoformat()}]
    issue(led, "WX-3", state="todo", assignee="agent-claude", assignee_type="agent", md={"after": "WX-7"})
    assert found(pol, led, "blocked_unasked") == []


def test_blocked_unasked_where_the_board_maps_no_blocked(pol):
    """A board_status with no `blocked`, as some teams write: the engine keeps the board's word as the state."""
    pol.board_status = {k: v for k, v in pol.board_status.items() if k != "blocked"}
    pol.states = {k: v for k, v in pol.states.items() if k != "blocked"}
    assert pol.state_for("blocked") is None
    led = SQLiteLedger()
    issue(led, "WX-1", state="blocked", assignee="agent-claude", assignee_type="agent")
    led.record(Transition("board:WX-1", ago(3), "blocked", "agent-claude", "agent", from_state="building",
                          event="e-blocked"))
    assert found(pol, led, "blocked_unasked") == [{"row": "board:WX-1", "since": ago(3).isoformat()}]
    issue(led, "WX-1", state="building", assignee="agent-claude", assignee_type="agent")
    assert found(pol, led, "blocked_unasked") == []


def test_machine_held_merged_work_past_6_hours(pol):
    """ledger-rules.yml cp-row-over-6h: an open row over 6 hours in a state a machine owns. Here, merged work that
    waits for its close on landing; work in a state people move, such as `todo`, is never one."""
    pol.merged_to = {"request": "merged"}
    led = SQLiteLedger()
    issue(led, "WX-1", state="merged")
    issue(led, "WX-3", state="todo")
    led.record(Transition("board:WX-1", ago(5), "merged", "github", "bot", from_state="in_review", event="e-m"))
    assert held(pol, led) == []
    led = SQLiteLedger()
    issue(led, "WX-1", state="merged")
    issue(led, "WX-3", state="todo")
    led.record(Transition("board:WX-1", ago(7), "merged", "github", "bot", from_state="in_review", event="e-m"))
    assert held(pol, led) == [nameless("board:WX-1", "merged", ago(7))]
    issue(led, "WX-2", state="in_progress", parent="WX-1")      # its item moves it
    led.put(Row(id="board:WX-2/runs/r1", kind="run", state="started", opened=ago(1), updated=ago(1),
                data={"request": "WX-2"}))
    assert held(pol, led) == []
    pol.selection = {"params": {"standing": ["WX-1"]}}          # nor does a standing issue ever end
    issue(led, "WX-2", state="done", closed=ago(1), parent="WX-1")
    assert held(pol, led) == []


def test_machine_held_work_an_agent_holds_that_stood_still(pol):
    """cp/projection.py `view_rows` `machine`: a state a role owns that waits on no person. In the default pack,
    `in_progress` while an agent holds the work; counted from the newest of its entry, its runs' ends, its items'
    closes and the closes of the issues its `after` names, on its metadata or its plan line, as `view_rows` counted
    from the end of the wait that last held the row."""
    led = SQLiteLedger()
    issue(led, "WX-1", state="in_progress", assignee="agent-claude", assignee_type="agent")
    led.record(Transition("board:WX-1", ago(9), "in_progress", "agent-claude", "agent", from_state="todo", event="e"))
    run = Row(id="board:WX-1/runs/r1", kind="run", state="done", opened=ago(8), updated=ago(7), closed=ago(7),
              data={"request": "WX-1"})
    led.put(run)
    assert held(pol, led) == [nameless("board:WX-1", "in_progress", ago(7))]
    run.closed = run.updated = ago(1)
    led.put(run)
    assert held(pol, led) == []                # its run ended an hour ago
    run.closed = run.updated = ago(7)
    led.put(run)
    issue(led, "WX-2", state="done", closed=ago(2), parent="WX-1")
    assert held(pol, led) == []                # its item closed 2 hours ago
    issue(led, "WX-2", state="done", closed=ago(8), parent="WX-1")
    assert len(held(pol, led)) == 1
    issue(led, "WX-8", state="done", closed=ago(1))
    issue(led, "WX-1", state="in_progress", assignee="agent-claude", assignee_type="agent", md={"after": "WX-8"})
    assert held(pol, led) == []                # its `after` closed an hour ago (STK-5764, STK-5676)
    issue(led, "WX-8", state="done", closed=ago(8))
    issue(led, "WX-9", state="done", closed=ago(2))
    issue(led, "WX-1", state="in_progress", assignee="agent-claude", assignee_type="agent", md={"after": "WX-8"},
          plan=[{"key": "WX-1", "title": "Itself", "role": "Lander", "order": 1, "after": ["WX-9"]}])
    assert held(pol, led) == []                # its plan line's `after` closed 2 hours ago (STK-5872)
    issue(led, "WX-9", state="done", closed=ago(6.5))
    assert held(pol, led) == [nameless("board:WX-1", "in_progress", ago(6.5))]     # MACHINE_AFTER from its close
    issue(led, "WX-1", state="in_progress", assignee="agent-claude", assignee_type="agent")
    issue(led, "WX-1", state="in_progress", assignee=ANN, assignee_type="person")
    assert held(pol, led) == []                # a person moves their own work
    issue(led, "WX-1", state="todo", assignee="agent-claude", assignee_type="agent")
    assert held(pol, led) == []                # `todo` is the team's


def test_machine_held_released_work_left_where_a_person_s_word_moves_it_that_no_inbox_lists(pol):
    """STK-3669, STK-3670 and STK-4538 (2026-12-03 to 12-06): each held, then released again, sat in the state that
    waits for a `release` with every item closed and nothing on anyone's Inbox, and no finding named it, as the
    state's word alone said a person moves it. A wait the state hands to a person is theirs only while their Needs you
    lists the work (core.timeouts `on_a_person`): on its row, or through an open ask or step on its issue."""
    led = SQLiteLedger()
    row = issue(led, "WX-1", state="backlog")
    led.record(Transition("board:WX-1", ago(7), "backlog", ANN, "person", from_state="todo", event="e-held"))
    assert timeouts.on_a_person(row, pol, led)                  # before a pass kept Needs you: the state's word
    assert held(pol, led) == []
    led.set_mark(needs_you.KEPT, ago(1).isoformat())
    row = issue(led, "WX-1", state="backlog", needs_you={ANN: ["release"]})
    assert timeouts.on_a_person(row, pol, led)                  # its release waits on Ann's Inbox
    assert held(pol, led) == []
    row = issue(led, "WX-1", state="backlog")                   # released: nobody's Inbox lists it
    assert not timeouts.on_a_person(row, pol, led)
    assert held(pol, led) == [nameless("board:WX-1", "backlog", ago(7))]
    led.put(Row(id="board:WX-1/asks/a1", kind="ask", state="open", opened=ago(1), updated=ago(1),
                refs=["board:WX-1", "board:WX-9"], data={"needs_you": {ANN: ["ask"]}}))
    assert timeouts.on_a_person(row, pol, led)                  # an ask about it is on Ann's Inbox
    assert held(pol, led) == []
    led.put(Row(id="board:WX-1/asks/a1", kind="ask", state="answered", opened=ago(1), updated=ago(1), closed=ago(1),
                refs=["board:WX-1", "board:WX-9"], data={}))
    led.put(Row(id="board:WX-4", kind="step", state="open", opened=ago(1), updated=ago(1), refs=["board:WX-1"],
                data={"needs_you": {ANN: ["step"]}}))
    assert timeouts.on_a_person(row, pol, led)                  # so is a step of hers on it
    issue(led, "WX-2", state="in_progress", assignee=ANN, assignee_type="person")
    assert timeouts.on_a_person(led.get("board:WX-2"), pol, led)    # a person holds their own work in hand


@pytest.mark.parametrize("start", ["release", "review"])
def test_machine_held_work_that_waits_for_its_release_is_named_whether_or_not_an_inbox_lists_it(pol, start):
    """STK-5617 (class D) was named machine-held the minute its `after` lifted, while Mandately's delegation kept it
    off every Inbox for its proposal (core.intake `waiting_release`), and STK-5619 (class A) the pass after, before
    the Inbox listed its release (STK-5676). Work that waits for its own release with people who may give it waits
    on them or on the delegation; released work left there, or work no one may release, is still found. Its wait is
    dispatch's own gate since STK-5838 (core.dispatch `why_held`): work no one may release says that gate's reason."""
    led = SQLiteLedger()
    led.set_mark(needs_you.KEPT, ago(1).isoformat())
    route = {"kind": "request", "start": start, "holders": [ANN]}
    row = issue(led, "WX-1", state="backlog", route=route)
    led.record(Transition("board:WX-1", ago(7), "backlog", ANN, "person", from_state="todo", event="e-filed"))
    assert not timeouts.on_a_person(row, pol, led)              # no Inbox lists it
    assert held(pol, led) == []                                 # its release names its wait
    issue(led, "WX-1", state="backlog", route={**route, "holders": []})
    unreleased = "dispatch holds it back: its request WX-1 is not released, or a hold or a wait stands on it"
    assert held(pol, led) == [{**nameless("board:WX-1", "backlog", ago(7)),     # no one may release it
                               "blocks": [*nameless("board:WX-1", "backlog", ago(7))["blocks"], unreleased]}]
    issue(led, "WX-1", state="backlog", route=route)
    said(led, "board:WX-1", ago(8), ANN, rule="command.release", verdict="proceed")
    assert held(pol, led) == [nameless("board:WX-1", "backlog", ago(7))]    # released, then left where it waits


def test_machine_held_review_work_no_change_moves(pol):
    """invariants.py:923-928: in review with nothing to move it to done, past the cracks' grace (NA_GRACE_MIN)."""
    pol.roles = {**pol.roles, "reviewer": []}                   # the review agents own it
    led = SQLiteLedger()
    issue(led, "WX-1", state="in_review", assignee="agent-claude", assignee_type="agent")
    led.record(Transition("board:WX-1", ago(0.25), "in_review", "agent-claude", "agent", from_state="in_progress",
                          event="e"))
    assert held(pol, led) == []                # inside the grace
    led = SQLiteLedger()
    issue(led, "WX-1", state="in_review", assignee="agent-claude", assignee_type="agent")
    led.record(Transition("board:WX-1", ago(1), "in_review", "agent-claude", "agent", from_state="in_progress",
                          event="e"))
    assert held(pol, led) == [{"row": "board:WX-1", "state": "in_review", "since": ago(1).isoformat(), "change": "none"}]
    f = next(f for f in health.check(pol, led, NOW, SINCE) if f.kind == "machine_held")
    assert f.data["facts"]["board:WX-1"] == {     # its review holds it, which the `machine_held` heal reads (STK-5240)
        "work": "WX-1", "state": "in_review", "held": [health.REVIEW],
        "holds": "Its close waits on its review, with no open change: review it, or send it back."}
    said(led, "board:WX-1", ago(0.25), "mandately", "bot", rule="state.entered", reason="Woke Conductor: review it.")
    assert held(pol, led) == []                # its review was woken late, inside the grace (STK-5240)
    led.put(Row(id="git:wexby/api#5", kind="land", state="opened", opened=ago(1), updated=ago(1),
                refs=["board:WX-1"]))
    assert held(pol, led) == []                # its change moves it


def test_machine_held_a_deploy_riding_not_one_that_waits_for_a_word(pol):
    """A deploy `riding` is the shipper's; `stopped` and `failed` wait for a person's word, as the rule left out every
    state that waits on a person."""
    for state, held in (("riding", True), ("stopped", False), ("failed", False)):
        led = SQLiteLedger()
        led.put(Row(id="ship:t1", kind="ship", state=state, opened=ago(8), updated=ago(7)))
        led.record(Transition("ship:t1", ago(7), state, "mandately", "bot", from_state="riding" if state != "riding"
                              else "", event=f"e-{state}"))
        assert found(pol, led, "machine_held") == ([{"row": "ship:t1", "state": "riding",
                                                     "since": ago(7).isoformat()}] if held else [])


def merged_change(led, key: str, at: datetime, n: int = 5) -> None:
    """A change for `key` that merged at `at`, as the forge's merge records it."""
    led.put(Row(id=f"git:wexby/api#{n}", kind="land", state="merged", opened=at - timedelta(hours=1), updated=at,
                closed=at, refs=[f"board:{key}"], data={"issue": key}))


def in_review(pol, led, key: str, at: datetime, **data) -> None:
    """Work an agent holds that entered review at `at`, the state no person moves here (the review agents own it), with
    no time limit there, as in the default pack."""
    pol.roles = {**pol.roles, "reviewer": []}
    pol.states = {**pol.states, "in_review": {k: v for k, v in pol.states["in_review"].items() if k != "timeout_h"}}
    issue(led, key, state="in_review", assignee="agent-claude", assignee_type="agent", **data)
    led.record(Transition(f"board:{key}", at, "in_review", "agent-claude", "agent", from_state="in_progress",
                          event=f"e-{key}"))


def test_stk_4936_merged_work_a_persons_step_holds_is_found_only_once_the_step_closed(pol):
    """STK-4709: its change merged, its Lander's run ended, and the finding fired 25 minutes on while its owner's step
    STK-4791 held its close. A person's step under the work holds it, as an open issue does, read by the step's
    `board:` ref as `slots` reads it; once it closes, the work is found 25 minutes later."""
    led = SQLiteLedger()
    in_review(pol, led, "WX-1", ago(3))
    merged_change(led, "WX-1", ago(3))
    step = Row(id="board:WX-2", kind="step", state="filed", opened=ago(3), updated=ago(3), refs=["board:WX-1"],
               data={"request": "WX-1"})
    led.put(step)
    assert held(pol, led) == []
    step.state, step.closed, step.outcome = "closed", ago(0.25), "closed"
    led.put(step)
    assert held(pol, led) == []                # 15 minutes since the step closed
    step.closed = ago(0.5)
    led.put(step)
    assert held(pol, led) == [{"row": "board:WX-1", "state": "in_review", "since": ago(0.5).isoformat(),
                               "change": "none"}]


def test_stk_4936_merged_work_held_by_its_quiet_time_alone_is_found_once_that_ends(pol):
    """STK-4769: its last item merged at 16:13, the finding fired at 16:41, and it closed by itself at 18:14, at the
    end of its quiet time (lifecycle.yml `landing.quiet_min`, 120). A clock that ends by itself has nobody to wake:
    such work counts from the end of its quiet time."""
    for closed, late in ((1, False), (2.2, False), (2.5, True)):
        led = SQLiteLedger()
        in_review(pol, led, "WX-1", ago(3), plan=[{"key": "WX-2", "title": "Its item", "role": "Lander",
                                                    "order": 1}])
        issue(led, "WX-2", state="done", closed=ago(closed), parent="WX-1")
        merged_change(led, "WX-2", ago(closed))
        quiet_end = ago(closed) + timedelta(minutes=120)
        assert held(pol, led) == ([{"row": "board:WX-1", "state": "in_review", "since": quiet_end.isoformat(),
                                    "change": "none"}] if late else []), closed


def test_stk_4936_merged_work_an_exit_row_holds_is_found_naming_the_hold(pol, monkeypatch):
    """STK-4746: its change merged, and the epic's exit row (its `## Watch` list) held the close until the Conductor
    wrote the close note. Nothing named what was missing. Such work is still found, and its item and its facts name
    the hold, which the `machine_held` heal says. The exit row is the default pack's `exit_check`; what its phase lacks
    is given here as core.phases says it (tests/test_closing.py reads it from a made epic)."""
    from mandately.core import closing
    lacks = "its follow ups phase lacks it: Its close note lists what to watch under a `## Watch` heading"
    monkeypatch.setitem(closing.HOLDS, "exit_waits", lambda row, ix: [lacks] if row.id == "board:WX-1" else [])
    led = SQLiteLedger()
    in_review(pol, led, "WX-1", ago(1))
    merged_change(led, "WX-1", ago(1))
    assert found(pol, led, "machine_held") == [{"row": "board:WX-1", "state": "in_review", "since": ago(1).isoformat(),
                                                "change": "none", "holds": [lacks]}]
    f = next(f for f in health.check(pol, led, NOW, SINCE) if f.kind == "machine_held")
    assert f.data[health.FACTS]["board:WX-1"] == {"work": "WX-1", "state": "in_review",
                                                  "holds": f"Its close waits on this: {lacks}."}
    assert core_lines._item("machine_held", f.data["items"][0]).endswith(f"its close waits on: {lacks}")
    step = Row(id="board:WX-3", kind="step", state="closed", opened=ago(3), updated=ago(2), closed=ago(2),
               outcome="closed", refs=["board:WX-1"])
    led.put(step)
    assert len(found(pol, led, "machine_held")) == 1            # a closed step holds nothing


def test_each_case_and_invariant_is_a_finding_row_on_a_made_team(pol):
    """Done when: each case of 2026-12-01 and each check ported from cp-invariants shows as a finding row (core.health
    `keep`), resolved once it clears."""
    led = SQLiteLedger()
    pol.selection = {"params": {"standing": ["WX-79"]}}
    issue(led, "WX-1", md={"waiting_on": "WX-2 (its build)"})
    issue(led, "WX-2", parent="WX-1", md={"after": "WX-1"})
    issue(led, "WX-3", md={"waiting_on": "WX-5 (the export)"})
    issue(led, "WX-5", state="done", closed=ago(5))
    issue(led, "WX-13", md={"waiting_on": "WX-5, then a day: 2026-12-20"})     # a day to come: dated, not stale
    issue(led, "WX-4", state="in_progress", freed={"wait": None, "at": ago(5).isoformat(), "back": ago(1).isoformat()})
    issue(led, "WX-6", route={"kind": "request", "start": "release"}, assignee_type="agent",
          twins={"keys": ["WX-1"]}, reviews=[{"sha": "abc1234", "word": "pass", "at": ago(3).isoformat()}],
          review_repos={"abc1234": ""})
    led.set_mark(lander.mark("WX-6", ""), "abc1234")
    issue(led, "WX-79", state="done", closed=ago(1))
    issue(led, "WX-8", state="blocked", assignee="agent-claude", assignee_type="agent")
    led.record(Transition("board:WX-8", ago(7), "blocked", ANN, "person", from_state="in_progress", event="e8"))
    pol.merged_to = {"request": "merged"}
    issue(led, "WX-9", state="merged", md={"more_lands": "yes"})          # another change of it lands later
    led.record(Transition("board:WX-9", ago(7), "merged", ANN, "person", from_state="in_review", event="e9"))
    merged_change(led, "WX-9", ago(7), n=9)
    led.put(Row(id="board:WX-10", kind="step", state="filed", opened=ago(6), updated=ago(6), refs=["board:WX-5"],
                data={"request": "WX-5"}))
    led.put(Row(id="board:WX-5/asks/e3", kind="ask", state="open", opened=ago(6), updated=ago(6), refs=["board:WX-5"],
                data={"who": [ANN]}))                           # its work closed since: `stale_asks`
    q = {"shape": {"what": "Which way?"}, "needs": "decide"}
    led.put(Row(id="board:WX-1/asks/e1", kind="ask", state="answered", opened=ago(30), updated=ago(28), closed=ago(28),
                outcome="this", refs=["board:WX-1", "board:WX-11"], data={**q, "by": ANN, "child": "WX-11"}))
    issue(led, "WX-11")
    led.put(Row(id="board:WX-1/asks/e2", kind="ask", state="open", opened=ago(2), updated=ago(2), refs=["board:WX-1"],
                data=q))
    led.put(Row(id="git:wexby/api#5", kind="land", state="open", opened=ago(5), updated=ago(1)))
    said(led, "git:wexby/api#5", ago(2), "mandately", "bot", event="F", data={"reaction": "look"})
    said(led, "git:wexby/api#5", ago(1), "mandately", "bot", event="F#2", data={"fact": "F", "reaction": "look"})
    words.say(led, ANN, "Ann", "WX-1", "continue", at=ago(1))
    led.put(Row(id="board:WX-12", kind="step", state="opened", opened=ago(6), updated=ago(6), refs=["board:WX-1"],
                data={"request": "WX-1", "command": "make it", "expected": "made"}))
    steps.ran(led, "WX-12", ANN, "lap", ago(30), "failed", 0, False)
    led.set_cursor("watch:board", ago(0.5))
    flow = list(health.KINDS[health.KINDS.index("own_item_waits"):health.KINDS.index("untaken_words") + 1])
    assert [f.kind for f in health.check(pol, led, NOW, SINCE) if f.kind in flow] == flow     # in KINDS order
    health.keep(pol, led, NOW)
    kept = {r.data["kind"] for r in health.standing(led)}
    assert set(flow) - kept == set()
    issue(led, "WX-79")
    health.keep(pol, led, NOW + timedelta(minutes=1))
    assert led.get(health.finding_id("standing_closed", "board:WX-79")).state == health.RESOLVED


# --- a finding that went through clears (STK-4739) ---------------------------------------------------------------------
def test_stk_4739_a_refusal_clears_once_the_same_word_went_through_on_its_row_or_the_row_closed(pol):
    """STK-3670 and STK-3671: the owner's `release` was refused at 19:48 and stood at 20:43; STK-4786's land was
    refused, and a person pushed it by hand. Each stayed a `refused` finding for 24 hours."""
    def units(led):
        return [f.units for f in health.check(pol, led, NOW, SINCE) if f.kind == "refused"]
    led = SQLiteLedger()
    for key in ("WX-1", "WX-2", "WX-3", "WX-4"):
        issue(led, key)
        said(led, f"board:{key}", ago(5), ANN, verdict="refuse", rule="command.release")
    said(led, "board:WX-1", ago(4), ANN, verdict="proceed", rule="command.release")      # the release stood
    said(led, "board:WX-2", ago(4), ANN, verdict="proceed", rule="command.go")           # another word: still refused
    said(led, "board:WX-3", ago(4), ANN, verdict="proceed", rule="command.release", event="c9#for:WX-3",
         data={"base": "c9", "for": "WX-3"})                    # said on another issue for this one
    issue(led, "WX-4", state="done", closed=ago(3))             # its work was done by hand
    issue(led, "WX-5", state="done", closed=ago(8))             # closed before its refusal: still named
    said(led, "board:WX-5", ago(5), ANN, verdict="refuse", rule="command.release")
    assert units(led) == [["board:WX-2", "board:WX-5"]]
    said(led, "board:WX-1", ago(2), ANN, verdict="refuse", rule="command.release", event="again")
    assert units(led) == [["board:WX-2", "board:WX-5", "board:WX-1"]]        # refused again since: named again


def test_stk_5387_a_land_the_git_connection_may_not_push_is_unpushed_lands_never_also_refused(pol):
    """STK-4968 and STK-5370: each passed commit the App could not push was both `unpushed_lands`, which its heal lands,
    and `refused`, which only escalates and stayed until the issue closed. A land refused for any other reason, on the
    same row, is still `refused`."""
    led = SQLiteLedger()
    row = issue(led, "WX-1")
    lander._refuse(row, "WX-1", "a" * 40, "wexby/api", "The App may not push it.", led, ago(5), lander.Result(),
                   ask={"key": "k", "what": "Land it by hand.", "why": "It passed.", "how": [], "if_no_answer": "-"})
    assert [i["sha"] for i in found(pol, led, "unpushed_lands")] == ["a" * 40]
    assert "refused" not in [f.kind for f in health.check(pol, led, NOW, SINCE)]
    lander._refuse(led.get("board:WX-1"), "WX-1", "b" * 40, "wexby/api", "Its files are not its own.", led, ago(4),
                   lander.Result())
    f = next(f for f in health.check(pol, led, NOW, SINCE) if f.kind == "refused")
    assert f.units == ["board:WX-1"] and f.data["rules"] == {"board:WX-1": "lander.refused"}
    assert [i["sha"] for i in found(pol, led, "unpushed_lands")] == ["a" * 40]

def test_stk_4739_what_a_job_said_clears_once_the_job_ran_again_without_saying_it(pol):
    """Eight "Factory: stuck" lines stood until 24 hours after their last, though the job's next run said nothing."""
    from mandately.core import queue, said as core_said

    def told(led):
        return sorted(d["job"] for f in health.check(pol, led, NOW, SINCE) if f.kind == "said" for d in f.data["said"])
    led = SQLiteLedger()
    core_said.say(led, "Factory: stuck on 3 builds", job="factory", now=ago(3))
    core_said.say(led, "Backups: 2 failed", job="backup", now=ago(3))
    core_said.say(led, "Loose words", now=ago(3))               # no job: stands its day
    assert told(led) == ["", "backup", "factory"]
    led.set_mark(f"{queue.MARK}factory", queue.Run("factory", ago(1), ago(1), ago(0.9), 0).mark())
    led.set_mark(f"{queue.MARK}backup", queue.Run("backup", ago(1), ago(1), None).mark())     # still running
    assert told(led) == ["", "backup"]
    core_said.say(led, "Factory: stuck on 4 builds", job="factory", now=ago(0.5))            # said again since
    assert told(led) == ["", "backup", "factory"]


# --- every open issue names its mover (STK-5011 step 6) ---------------------------------------------------------------
def test_unclear_names_open_work_nothing_moves_and_leaves_each_mover_out(pol):
    """2026-12-06: of 80 open issues, three host-session issues a session took and left had nothing on them
    (STK-3187, STK-3388, STK-3765), which no other kind named. Work an agent runs on or holds, work waiting for a
    person's release, host-session work nobody took (the owner's), a wait on an open issue and standing work are
    clear."""
    led = SQLiteLedger()
    host = {"kind": "host", "start": "take"}
    for key in ("WX-1", "WX-2", "WX-3"):
        issue(led, key, route=host)
    said(led, "board:WX-1", ago(10), ANN, rule="host.taken", verdict="proceed")
    said(led, "board:WX-3", ago(10), ANN, rule="host.taken", verdict="proceed")
    issue(led, "WX-3", route=host, md={"waiting_on": "a fix of the schedule"})
    issue(led, "WX-4", route={"kind": "request", "start": "release"})                  # its release waits on a person
    issue(led, "WX-5", route={"kind": "item", "start": "parent"}, assignee="agent-claude", assignee_type="agent")
    issue(led, "WX-6", route=host, md={"after": "WX-4"})                                  # waits on an open issue
    said(led, "board:WX-6", ago(10), ANN, rule="host.taken", verdict="proceed")
    issue(led, "WX-7", route={"kind": "request", "start": "standing"})
    assert found(pol, led, "unclear") == [
        {"row": "board:WX-1", "since": ago(10).isoformat(),
         "lacks": "A host session took it, and nobody holds it now; it names nothing it waits on."},
        {"row": "board:WX-3", "since": ago(10).isoformat(),
         "lacks": "A host session took it, and nobody holds it now; its wait names no day, issue or person: a fix of "
                  "the schedule."}]
    led.put(Row(id="board:WX-1/runs/r1", kind="run", state="started", opened=ago(1), updated=ago(1),
                refs=["board:WX-1"]))                                                    # a run on it: clear
    issue(led, "WX-3", route=host, md={"waiting_on": "WX-4, its release"})               # a named issue: clear
    assert found(pol, led, "unclear") == []
    led.put(Row(id="board:WX-8", kind="request", state="todo", opened=ago(0.1), updated=ago(0.1),
                data={"route": host}))
    said(led, "board:WX-8", ago(0.1), ANN, rule="host.taken", verdict="proceed")
    assert found(pol, led, "unclear") == []                     # quiet under lifecycle.yml `cracks.after_min`


def change(led, issue_key: str, state: str = "open", closed: datetime | None = None) -> None:
    """A pull request the ledger links to the issue `issue_key` (a `land` row), open until it merges."""
    led.put(Row(id=f"git:wexby/api#{issue_key[3:]}", kind="land", state=state, opened=ago(9), updated=closed or ago(9),
                closed=closed, data={"issue": issue_key}))


def test_stk_5191_a_live_session_holds_the_host_work_it_took_and_a_session_that_left_does_not(pol):
    """STK-5188 (2026-12-07): a host session took it at 16:38 and built it as one PR, and the watch found it unclear at
    17:04, 26 minutes on, as nothing on the board moved. A session holds what it took for lifecycle.yml
    `cracks.session_min` after the work's last event; quiet past it, the session left it (STK-3187)."""
    assert pol.crack_after == timedelta(minutes=25) and pol.session_for == timedelta(minutes=480)
    led = SQLiteLedger()
    host = {"kind": "host", "start": "take"}
    led.put(Row(id="board:WX-1", kind="request", state="in_progress", opened=ago(1), updated=ago(0.5),
                data={"metadata": {}, "route": host}))
    said(led, "board:WX-1", ago(0.5), ANN, rule="host.taken", verdict="proceed")
    assert found(pol, led, "unclear") == []                     # a live session: quiet 30 minutes, under 8 hours
    assert needs_you.held(led.get("board:WX-1"), pol, led, NOW)
    led.put(Row(id="board:WX-1", kind="request", state="in_progress", opened=ago(10), updated=ago(9),
                data={"metadata": {}, "route": host}))
    assert not needs_you.held(led.get("board:WX-1"), pol, led, NOW)
    assert found(pol, led, "unclear") == [                      # the session left it, 9 hours ago (STK-3187)
        {"row": "board:WX-1", "since": ago(9).isoformat(),
         "lacks": "A host session took it, and nobody holds it now; it names nothing it waits on."}]


def test_stk_5191_an_open_change_moves_the_work_it_names(pol):
    """STK-5135 (2026-12-07): its session did the work, and Mandately moved it back to backlog while a pull request
    that named it was open; the watch found nobody moving it. An open change moves it, through its checks and its
    merge, for `unclear` and for the cracks alike; merged, it moves it no more."""
    led = SQLiteLedger()
    issue(led, "WX-1", route={"kind": "host", "start": "take"})
    said(led, "board:WX-1", ago(10), ANN, rule="host.taken", verdict="proceed")
    issue(led, "WX-3", state="done", closed=ago(12))
    issue(led, "WX-4", parent="WX-3", route={"kind": "item", "start": "parent"})       # under closed work: a crack
    assert [i["row"] for i in found(pol, led, "unclear")] == ["board:WX-1"]
    assert [c.issue for c in cracks.find(pol, led, NOW)] == ["WX-4"]
    for key in ("WX-1", "WX-4"):
        change(led, key)
    assert needs_you.changing(pol, led) == {"WX-1", "WX-4"}
    assert found(pol, led, "unclear") == [] and cracks.find(pol, led, NOW) == []
    change(led, "WX-1", state="merged", closed=ago(1))
    change(led, "WX-4", state="closed", closed=ago(1))          # closed unmerged
    assert needs_you.changing(pol, led) == set()
    assert [i["row"] for i in found(pol, led, "unclear")] == ["board:WX-1"]
    assert [c.issue for c in cracks.find(pol, led, NOW)] == ["WX-4"]
