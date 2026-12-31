"""Two wakes STK-4170 measured on 2026-11-25 as wrong, each held by a fact of its own (STK-4278):

A. `passed_newer`: `reactions.red` woke the builder on mandately#497's conflict (STK-4070, 08:21:18Z, seq 148388) and
   #498's (STK-4068, 08:57:18Z, seq 148432) though the Conductor had passed each resolution 24 s and 47 s before, and
   `lander.updated` moved each pull request to it one record later, in the same pass (seqs 148389, 148433).
B. `person_waits`: `reactions.box` woke STK-4233's builder on #1716's FAIL at 22:08:13Z (seq 150084) while the work
   waited on a person's step, STK-4266, which the request had given its slot up for (seq 150073); STK-4179 likewise
   waited on step STK-4231. STK-6164 took that hold off the `box` row again: from 13 December to 29 December 2026
   eleven FAILs it held sat 4 to 17 hours with nobody told, behind a consent question on the issue or a step of a
   person on the epic above, which nearly always has one open. A FAIL now wakes its builder half an hour on, and the
   builder says on the issue when its fix waits for a person. The hold stays for the state time limits.

Each on the ledger rows those events left, read as a pass reads them (core.reactions `verdict`). No test touches the
network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import lander, policy, reactions
from mandately.core.ledger import Row, SQLiteLedger, Transition

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T = datetime(2026, 11, 25, 7, 0, tzinfo=timezone.utc)
REPO = "acme/mandately"
OLD = "1a2b3c4d" * 5                    # #497's head when it conflicted
NEW = "3c35491a" * 5                    # the resolution the Conductor passed at 08:20:54
CONDUCTOR = "multica-agent:conductor"
# The `box` row as the operating team's .mandately/lifecycle.yml has it: its builder is the issue's assignee
TEAM_BOX = ("  box: {when: [change_waits, waits is box, not run_going, not box_due], then: wake assignee, "
            "why: a failed or timed-out test box goes back to its builder, after_min: 30}\n")


def at(h: int, m: int, s: int = 0) -> datetime:
    return T.replace(hour=h, minute=m, second=s)


def review(sha: str, when: datetime, word: str = "pass") -> dict:
    return {"sha": sha, "word": word, "name": "Conductor", "by": CONDUCTOR, "at": when.isoformat()}


def stk_4070(led: SQLiteLedger, why: str = "conflict") -> tuple[Row, Row]:
    """STK-4070 and its #497, opened by the Lander at OLD, which waits on `why` since 07:21 (its merge check passed)."""
    issue = Row("board:STK-4070", "request", "built", T, T, data={
        "parent": "STK-3668", "reviews": [review(OLD, at(7, 10))], lander.REPOS: {OLD: REPO}})
    change = Row(f"git:{REPO}#497", "land", "opened", T, T, refs=["board:STK-4070"], data={
        "repo": REPO, "issue": "STK-4070", "head_sha": OLD,
        "landed_for": {"role": "Lander", "head": OLD, "at": T.isoformat()},
        "judged": {"sha": OLD, "conclusion": "success", "why": "passed", "since": at(7, 20).isoformat(),
                   "waits": {"why": why, "detail": "conflicts with its base", "since": at(7, 21).isoformat()}}})
    led.put(issue)
    led.put(change)
    led.set_mark(lander.mark("STK-4070", REPO), OLD)
    return issue, change


def wakes(v: tuple) -> bool:
    """The verdict got past every hold to whom it wakes: `act`, or here, with no register to read the role from, the
    failure that names it (`_target`)."""
    return v[0] == "act" or v[0] == "failed" and "no role of your register" in v[1]


def red_facts(pol, led, now: datetime) -> list:
    (r,) = [r for r in pol.reactions if r.key == "reactions.red"]
    return list(reactions.FACTS[r.on].read(r, reactions.reading(pol, led, now)))


def red_verdict(pol, led, now: datetime) -> tuple:
    (r,) = [r for r in pol.reactions if r.key == "reactions.red"]
    x = reactions.reading(pol, led, now)
    (f,) = list(reactions.FACTS[r.on].read(r, x))
    return reactions.verdict(r, f, x, T)


# --- A. a passed newer head waits to be moved ------------------------------------------------------------------------
def test_mandately_497_a_conflict_whose_resolution_the_reviewer_passed_wakes_nobody_at_its_old_head():
    pol = policy.load(PACK)
    led = SQLiteLedger()
    issue, change = stk_4070(led)
    assert wakes(red_verdict(pol, led, at(8, 21, 18)))              # an hour on, with no newer pass: its builder
    issue.data["reviews"].append(review(NEW, at(8, 20, 54)))        # the Conductor passes the resolution
    led.put(issue)
    assert lander.moves_to(change, issue, led) == NEW               # looked up by the Lander's pass, not yet moved
    assert red_facts(pol, led, at(8, 21, 18)) == []                 # the change leaves OLD: no fact there (STK-5570)
    f = reactions.Fact(change, issue, "e", None)
    assert reactions.SAID["passed_newer"](f, reactions.reading(pol, led, at(8, 21, 18))) == \
        "the Reviewer passed 3c35491, which the Lander moves it to"
    led.set_mark(lander.mark("STK-4070", REPO), NEW)                # lander.updated: moved, a new head
    change.data.update(head_sha=NEW, heads=[OLD])
    led.put(change)
    assert lander.moves_to(change, issue, led) is None
    assert red_facts(pol, led, at(8, 21, 18)) == []                 # NEW is not judged yet: still nothing to wake on


@pytest.mark.parametrize("case", ["changes", "other_repo", "unfound", "refused", "persons", "closed"])
def test_a_newer_pass_holds_the_red_only_where_the_lander_moves_the_change_to_it(case):
    """A later `changes` replaces the pass; a pass found in another repository is that repository's; one said found on no
    agent branch, or refused, is never landed; a change the Lander did not open is its author's to move; and a closed
    issue is landed no more. Each leaves the red to its builder."""
    pol = policy.load(PACK)
    led = SQLiteLedger()
    issue, change = stk_4070(led)
    issue.data["reviews"].append(review(NEW, at(8, 20, 54), "changes" if case == "changes" else "pass"))
    if case == "other_repo":
        issue.data[lander.REPOS][NEW] = "acme/app"
    if case == "unfound":
        led.record(Transition(issue.id, at(8, 21), issue.state, lander.LANDER.id, "bot", from_state=issue.state,
                              event=f"{lander.MARK}STK-4070:{NEW}:unfound", verdict="record",
                              rule=f"{lander.RULE}.unfound", reason="found on no agent branch"))
    if case == "refused":
        issue.data[lander.REPOS][NEW] = REPO
        led.set_mark(lander.mark("STK-4070", REPO), NEW)
    if case == "persons":
        change.data.pop("landed_for")
    if case == "closed":
        issue.closed = at(8, 21)
    led.put(issue)
    led.put(change)
    assert lander.moves_to(change, issue, led) is None
    if case != "closed":
        assert wakes(red_verdict(pol, led, at(8, 21, 18)))


def test_the_default_red_row_holds_on_a_passed_newer_head():
    pol = policy.load(PACK)
    (r,) = [r for r in pol.reactions if r.key == "reactions.red"]
    assert r.unless == ("run_going", "passed_newer")


# --- B. the lineage waits on a person --------------------------------------------------------------------------------
def stk_4233(led: SQLiteLedger) -> tuple[Row, Row]:
    """STK-4233, building, and its #1716 at cc4921d, whose box check FAILed (exit 1) at 21:38."""
    work = Row("board:STK-4233", "request", "building", T, T, data={})
    change = Row("git:acme/app#1716", "land", "opened", T, T, refs=["board:STK-4233"], data={
        "repo": "acme/app", "issue": "STK-4233", "head_sha": "cc4921de" * 5,
        "judged": {"sha": "cc4921de" * 5, "conclusion": "failure", "why": "box", "since": at(21, 38).isoformat()}})
    led.put(work)
    led.put(change)
    return work, change


def box_verdict(pol, led, now: datetime) -> tuple:
    (r,) = [r for r in pol.reactions if r.key == "reactions.box"]
    x = reactions.reading(pol, led, now)
    (f,) = list(reactions.FACTS[r.on].read(r, x))
    return reactions.verdict(r, f, x, T)


def box_rules(tmp_path, team: str) -> policy.PolicySet:
    """The default pack's rows, or the pack with its `box` row as the operating team's has it (`TEAM_BOX`)."""
    if team == "default":
        return policy.load(PACK)
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    f = d / "lifecycle.yml"
    text = f.read_text()
    f.write_text(text[:text.index("\n  box: {") + 1] + TEAM_BOX + text[text.index("\n  refused: {") + 1:])
    return policy.load(d)


@pytest.mark.parametrize("team", ["default", "team"])
@pytest.mark.parametrize("person", ["consent_ask", "step_above"])
def test_a_box_fail_wakes_its_builder_half_an_hour_on_while_a_person_has_an_ask_or_a_step_open(tmp_path, team, person):
    """STK-6164: a consent question on the work (STK-6032's STK-6174, STK-6353's STK-6408) or an offered step of a person
    on the epic above it (STK-6459's under STK-180) holds no box wake. A run going on the work, or a box check whose
    verdict is still to come, still does."""
    pol = box_rules(tmp_path, team)
    led = SQLiteLedger()
    work, change = stk_4233(led)
    led.put(Row("board:STK-4100", "request", "building", T, T))                 # the epic above it
    work.data.update(parent="STK-4100", assignee="multica-agent:lander")
    led.put(work)
    if person == "consent_ask":                                                   # core.gate `_consent_ask`
        led.put(Row("board:STK-4233/asks/a1", "ask", "open", at(21, 40), at(21, 40), refs=["board:STK-4233"],
                    data={"needs": "release", "word": "consent", "who": ["ann"], "change": "acme/app#1716"}))
    else:
        led.put(Row("board:STK-4101", "step", "filed", at(20, 15), at(20, 15), refs=["board:STK-4100"],
                    data={"metadata": {"ledger_kind": "step"}}))
    f = reactions.Fact(change, work, "e", None)
    assert reactions.HOLDS["person_waits"](f, reactions.reading(pol, led, at(22, 8)))  # a person's, and open
    assert box_verdict(pol, led, at(22, 7))[0] == "wait"                         # FAILed at 21:38: due at 22:08
    assert wakes(box_verdict(pol, led, at(22, 8, 13)))
    run = Row("run:r1", "run", "running", at(22, 0), at(22, 0), refs=["board:STK-4233"], data={"agent": "lander"})
    led.put(run)
    assert box_verdict(pol, led, at(22, 8, 13))[:2] == ("held", "run_going")
    run.state, run.closed = "done", at(22, 5)
    led.put(run)
    change.data["judged"]["conclusion"] = "pending"                              # a re-run, its verdict to come
    led.put(change)
    assert box_verdict(pol, led, at(22, 8, 13))[:2] == ("held", "box_due")


def test_a_step_or_an_ask_to_a_person_above_the_work_holds_it_and_an_ask_to_a_role_does_not(tmp_path):
    """The lineage: a step on the request holds its item's change too. An open ask to a person on the work holds it; an
    agent's ask to a role (the Conductor) is agent work, and a closed one holds nothing. A step that waits (core.steps
    `waiting`) is nobody's to do yet: STK-6125's step STK-6131 came after STK-6127 and STK-6128, and held the box wakes
    of the four changes under STK-6125 from 12:14Z on 2026-12-21, while it waited for two of them to merge."""
    pol = box_rules(tmp_path, "default")
    led = SQLiteLedger()
    work, change = stk_4233(led)
    led.put(Row("board:STK-4100", "request", "building", T, T))
    work.data["parent"] = "STK-4100"
    led.put(work)
    x = reactions.reading(pol, led, at(22, 8))
    f = reactions.Fact(change, work, "e", None)
    led.put(Row("board:STK-4101", "step", "filed", T, T, refs=["board:STK-4100"]))
    assert reactions.HOLDS["person_waits"](f, x)
    led.put(Row("board:STK-4101", "step", "done", T, T, closed=T, refs=["board:STK-4100"]))
    assert not reactions.HOLDS["person_waits"](f, x)
    waits_for = Row("board:STK-4102", "step", "filed", T, T, refs=["board:STK-4100"],
                    data={"metadata": {"ledger_kind": "step", "after": "STK-4233"}})
    led.put(waits_for)
    assert not reactions.HOLDS["person_waits"](f, x)                # it comes after this very work
    waits_for.data = {"metadata": {"ledger_kind": "step"}}
    led.put(waits_for)
    assert reactions.HOLDS["person_waits"](f, x)                    # offered: its person's to do
    waits_for.closed = T
    led.put(waits_for)
    asked = Row("board:STK-4233/asks/a1", "ask", "open", T, T, refs=["board:STK-4233"],
                data={"to_role": "Conductor", "who": ["Conductor"]})
    led.put(asked)
    assert not reactions.HOLDS["person_waits"](f, x)                # STK-4170 finding C: an ask to the Conductor
    asked.data = {"who": ["ann"]}
    led.put(asked)
    assert reactions.HOLDS["person_waits"](f, x)
    asked.closed = T
    led.put(asked)
    assert not reactions.HOLDS["person_waits"](f, x)
