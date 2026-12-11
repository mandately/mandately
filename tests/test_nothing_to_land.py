"""A pass with nothing to land (STK-5124, core.review NONE): the Reviewer passes a read, with no commit and no change,
and the close on landing closes it once nothing on it is open (core.closing `_nothing`), as the control plane's
`approve --why` with nothing to land closed its build (cp/request.py:26, :885-886). It is refused while a change names
the issue or an agent's branch of it has a commit main lacks; a later hand-in or review takes it away; and a read in
review that nobody passed is found (core.health `machine_held`) with what holds it, which its heal tells the Conductor.

STK-5010 (a pass at a commit main had, refused by the Lander as nothing to land) and STK-5121 (no review called, as a
pass would open an empty land) each stood in review until `machine_held` found them, 2026-12-07. End to end through
`watch.run_once` with a board in memory. Every name and time here is made up for the test."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.core import closing, health, policy, review, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from test_closing import Board as ClosingBoard, Forge
from test_merge_check import A, B
from test_review_check import ANN, CLAUDE, REVIEWER, rules
from fake_http import T0

KEY = "WX-21"


def mins(n: float):
    return T0 + timedelta(minutes=n)


class Board(ClosingBoard):
    """test_closing's board in memory, with the Reviewer and the builder on it."""

    def people(self):
        return [ANN, REVIEWER, CLAUDE]


@pytest.fixture
def pol(tmp_path) -> policy.PolicySet:
    return policy.load(rules(tmp_path))


def ev(kind: str, n: float, eid: str, ref: str = KEY, who: Actor = ANN, **data) -> Event:
    return Event("board", kind, mins(n), ref, who, data, id=eid)


def handed_in(n: float = 10) -> list[Event]:
    """WX-21, a read of class D the builder took and handed in for review at minute `n`."""
    return [ev("issue.created", 0, "c", status="todo", title="The read", labels=["impact-d"],
               consent_block="scope: wx/api:docs/\\*\nkeys: none"),
            ev("issue.status", 2, "s1", who=CLAUDE, **{"from": "todo", "to": "in_progress"}),
            ev("issue.status", n, "s2", who=CLAUDE, **{"from": "in_progress", "to": "in_review"})]


def passed(n: float, by: Actor = REVIEWER, sha: str = "") -> Event:
    return ev("issue.comment", n, f"rv{n}", who=by, text=review.text(review.NONE, sha, []))


def run(pol, led, board, n: float, first: bool = False, forge=None) -> watch.PassResult:
    board.now = mins(n)
    return watch.run_once(pol, led, board, forge or Forge([]), start=T0 - timedelta(minutes=5) if first else None,
                          now=mins(n))


def closed_so(led, key: str = KEY) -> list:
    return [t for t in led.transitions(f"board:{key}") if t.rule == closing.NOTHING]


def verdicts(led, key: str = KEY) -> list[tuple[str, str]]:
    return [(t.verdict, t.reason) for t in led.transitions(f"board:{key}") if t.rule == f"{review.RULE}.{review.NONE}"]


def test_the_line_reads_back_with_or_without_the_head_it_was_read_at():
    assert review.text(review.NONE, "", []) == "Review passed with nothing to land."
    assert review.text(review.NONE, A, []) == f"Review passed with nothing to land at `{A}`."
    assert review.parse("**Review passed with nothing to land.**\n\n- read") == review.Review(review.NONE, "")
    assert review.parse(f"review passed with nothing to land at {A.upper()}") == review.Review(review.NONE, A)
    assert review.parse(f"Review passed at `{A}`.") == review.Review(review.PASS, A)     # the pass of a commit stays
    assert review.parse("I think the review passed with nothing to land.") is None


def test_stk_5121_a_read_passed_with_nothing_to_land_closes_naming_the_review(pol):
    """No change names it, so nothing closed it before: the pass closes it once nothing holds it, with a note."""
    board, led = Board(handed_in()), SQLiteLedger()
    run(pol, led, board, 11, first=True)
    assert board.moved == [] and closed_so(led) == []           # in review, nobody passed it: nothing closes it
    board.held.append(passed(12))
    run(pol, led, board, 13)
    assert verdicts(led) == [("proceed", "Reviewer passed it with nothing to land.")]
    assert board.moved == [KEY]
    (t,) = closed_so(led)
    assert (t.from_state, t.to_state, t.actor_type) == ("in_review", "done", "bot")
    assert t.reason == ("Reviewer passed it with nothing to land (rv12), and nothing on it is open. Moved to `done` on "
                        "the board.")
    row = led.get(f"board:{KEY}")
    assert row.data[review.NOTHING] == {"name": "Reviewer", "by": "Reviewer", "at": mins(12).isoformat(), "event": "rv12"}
    assert "reviews" not in row.data                            # no change, land or merge check reads it as a commit
    for n in (20, 300):
        run(pol, led, board, n)
    assert board.moved == [KEY] and len(closed_so(led)) == 1    # once


@pytest.mark.parametrize("at,closes", [(A, True), ("", False), (B, False)])
def test_stk_5010_a_pass_with_nothing_to_land_at_the_commit_a_pass_before_it_named_closes_it(pol, at, closes):
    """STK-5010: the Reviewer passed a read at a commit main had, before the pass with nothing to land existed, then
    passed it with nothing to land at that commit. No agent branch holds the commit, so the Lander never looks it up,
    and the commit stood owed ("passed and is not landed"): the read stood in review. At the commit the pass before it
    named it closes; with no commit or another one, that pass still holds it."""
    plain = ev("issue.comment", 12, "rv-a", who=REVIEWER, text=review.text(review.PASS, A, []))
    board, led = Board([*handed_in(), plain]), SQLiteLedger()
    run(pol, led, board, 13, first=True)
    assert board.moved == [] and closed_so(led) == []
    board.held.append(passed(14, sha=at))
    run(pol, led, board, 15)
    assert verdicts(led) == [("proceed", "Reviewer passed it with nothing to land.")]
    row = led.get(f"board:{KEY}")
    if closes:
        assert board.moved == [KEY] and len(closed_so(led)) == 1
    else:
        assert board.moved == [] and closed_so(led) == []
        assert closing.holding(row, closing._Index(pol, led, mins(15))) == [f"{A[:7]} passed and is not landed"]


@pytest.mark.parametrize("what", ["sub_issue", "step", "run"])
def test_a_read_passed_with_nothing_to_land_stays_open_while_something_on_it_is(pol, what):
    """An open sub-issue, a person's step or a run on it holds it; it closes in the pass after that ends, past the quiet
    time a closed sub-issue starts (lifecycle.yml `landing.quiet_min`), as for any work with items."""
    events = [*handed_in(), passed(12)]
    if what == "sub_issue":
        events.append(ev("issue.created", 11, "k", "WX-22", status="todo", title="Its part", parent=KEY))
    board, led = Board(events), SQLiteLedger()
    if what == "step":
        led.put(Row(id="board:WX-23", kind="step", state="opened", opened=mins(11), updated=mins(11),
                    refs=[f"board:{KEY}"]))
    if what == "run":
        led.put(Row(id=f"board:{KEY}/runs/r9", kind="run", state="running", opened=mins(12), updated=mins(12),
                    data={"request": KEY, "agent": REVIEWER.id}))
    run(pol, led, board, 13, first=True)
    assert verdicts(led)[0][0] == "proceed" and board.moved == [] and closed_so(led) == []
    if what == "sub_issue":
        board.held.append(ev("issue.status", 14, "k2", "WX-22", who=CLAUDE, **{"from": "todo", "to": "done"}))
    else:
        row = led.get("board:WX-23" if what == "step" else f"board:{KEY}/runs/r9")
        row.state, row.closed = ("done" if what == "step" else "completed"), mins(14)
        led.put(row)
    run(pol, led, board, 15)
    if what == "sub_issue":
        assert board.moved == []                                # its quiet time: more of it may still be filed
        run(pol, led, board, 14 + 121)
    assert KEY in board.moved and len(closed_so(led)) == 1


def test_the_pass_is_refused_while_a_change_names_the_issue(pol):
    change = [Event("git", "pr.opened", mins(5), "wx/api#7", CLAUDE,
                    {"repo": "wx/api", "number": 7, "title": f"{KEY}: the read", "issue": KEY, "issue_from": "title",
                     "head_sha": A, "paths": ["docs/read.md"]}, id="gh:7")]
    board, led = Board([*handed_in(), passed(12)]), SQLiteLedger()
    run(pol, led, board, 13, first=True, forge=Forge(change))
    ((verdict, said),) = verdicts(led)
    assert verdict == "refuse" and said == ("Reviewer passed it with nothing to land, but something lands: wx/api#7 is "
                                            "open. Review that at its head.")
    assert review.NOTHING not in led.get(f"board:{KEY}").data and board.moved == []


def test_the_pass_is_refused_while_an_agents_branch_ended_its_run_with_a_commit_main_lacks(pol):
    """The heads the watch kept when the builder's latest run on it ended (core.reactions `keep_heads`)."""
    board, led = Board([*handed_in(), passed(12)]), SQLiteLedger()
    led.put(Row(id=f"board:{KEY}/runs/r1", kind="run", state="completed", opened=mins(2), updated=mins(9),
                closed=mins(9), data={"request": KEY, "agent": CLAUDE.id,
                                      "heads": {"wx/api": {"agent/claude/wx-21": A}}}))
    run(pol, led, board, 13, first=True)
    assert verdicts(led) == [("refuse", "Reviewer passed it with nothing to land, but something lands: "
                                        "`agent/claude/wx-21` in wx/api has aaaaaaa, which main lacks. Review that at "
                                        "its head.")]
    assert board.moved == []
    led.put(Row(id=f"board:{KEY}/runs/r2", kind="run", state="completed", opened=mins(10), updated=mins(11),
                closed=mins(11), data={"request": KEY, "agent": CLAUDE.id, "heads": {}}))
    assert review.pending(KEY, pol, led) == []                  # its latest run ended with its branch at main


def test_the_pass_counts_only_from_the_reviewer(pol):
    board, led = Board([*handed_in(), passed(12, by=CLAUDE)]), SQLiteLedger()
    run(pol, led, board, 13, first=True)
    assert verdicts(led) == [("refuse", "multica-agent:a-claude is not the Reviewer, so its review counts for nothing.")]
    assert board.moved == [] and closed_so(led) == []


@pytest.mark.parametrize("after", ["hand_in", "changes"])
def test_a_later_hand_in_or_changes_takes_the_pass_away(pol, after):
    events = [*handed_in(), passed(12)]
    if after == "hand_in":                                      # sent back and handed in again since
        events += [ev("issue.status", 13, "s3", who=CLAUDE, **{"from": "in_review", "to": "in_progress"}),
                   ev("issue.status", 14, "s4", who=CLAUDE, **{"from": "in_progress", "to": "in_review"})]
    else:
        events.append(ev("issue.comment", 13, "rv-c", who=REVIEWER,
                         text=review.text(review.CHANGES, A, ["Say four, not five."])))
    board, led = Board(events), SQLiteLedger()
    led.put(Row(id=f"board:{KEY}/runs/r9", kind="run", state="running", opened=mins(11), updated=mins(11),
                data={"request": KEY, "agent": REVIEWER.id}))  # the review run: nothing closes before the later word
    run(pol, led, board, 15, first=True)
    row = led.get(f"board:{KEY}/runs/r9")
    row.state, row.closed = "completed", mins(15)
    led.put(row)
    run(pol, led, board, 16)
    assert review.standing(led.get(f"board:{KEY}"), pol, led) is None
    assert board.moved == [] and closed_so(led) == []


def test_a_read_its_review_left_in_review_is_found_naming_its_hold_and_a_pass_clears_it(pol):
    """core.health `machine_held` (STK-5010, STK-5121): work in review that no change names, whose reviewer's run since
    the hand-in ended with neither a pass with nothing to land nor a send-back, carries the hold UNPASSED in its facts,
    which the default pack's `machine_held` heal row reads (`held in [...]`). Work whose review is still to come holds
    REVIEW, which the same row reads (STK-5240); work its review sent back or passed with nothing to land holds
    neither."""
    pol.roles = {**pol.roles, "reviewer": []}
    board, led = Board(handed_in()), SQLiteLedger()
    run(pol, led, board, 11, first=True)
    row = led.get(f"board:{KEY}")
    row.data.update(assignee=CLAUDE.id, assignee_type="agent")
    led.put(row)
    now = mins(12) + pol.crack_after                            # quiet since the review run ended

    def facts() -> dict:
        f = next(f for f in health.check(pol, led, now, now - health.WINDOW) if f.kind == "machine_held")
        assert [(i["row"], i["change"]) for i in f.data["items"]] == [(f"board:{KEY}", "none")]
        return f.data[health.FACTS][f"board:{KEY}"]
    plain = {"work": KEY, "state": "in_review",
             "holds": "Its close waits on its review, with no open change: review it, or send it back."}
    assert facts() == {**plain, "held": [health.REVIEW]}        # its review is still to come
    led.put(Row(id=f"board:{KEY}/runs/r9", kind="run", state="completed", opened=mins(11), updated=mins(12),
                closed=mins(12), data={"request": KEY, "agent": REVIEWER.id}))
    assert facts() == {**plain, "held": [health.UNPASSED],
                       "holds": "Its close waits on this: no change names it, and no review passed it with nothing to "
                                "land: pass it with nothing to land, or send it back."}
    row.data["reviews"] = [{"sha": A, "word": review.CHANGES, "at": mins(12).isoformat()}]
    led.put(row)
    assert facts() == plain                                     # sent back: the builder's
    row.data["reviews"] = [{"sha": A, "word": review.PASS, "at": mins(12).isoformat()}]     # STK-5010: at main's
    led.put(row)
    assert health.UNPASSED in facts().get("held", ())
    row.data[review.NOTHING] = {"name": "Reviewer", "by": REVIEWER.id, "at": mins(12.5).isoformat(), "event": "rv12"}
    led.put(row)
    assert facts() == plain                                     # passed with nothing to land: it closes
