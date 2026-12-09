"""Review steps are lifecycle states (STK-3590): a request's or a build's state may name a `review`, the role whose agent
gives it there; the steps run in the order the file lists them, a pass moves the work to the next and the last to the
kind's `passed` state, and classes.yml `merge:` names the state a change must reach. The default pack keeps one step,
the state the reviewer owns, which behaves as before (test_review_check.py). Here: a second step added to the default
pack with one row, and what the loader refuses."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from mandately.core import engine, gate, policy, review
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_review_check import CLAUDE, REVIEWER, REVIEWER_FILE, rules

CONDUCTOR = Actor("multica-agent:a-cond", "Conductor", "agent")
SHA = "a" * 40


def two_steps(tmp_path: Path, merge: str = "approved", lifecycle=None) -> Path:
    """The default pack with the Conductor's step in `in_review`, then the Reviewer's in `reviewed`, then `approved`."""
    d = rules(tmp_path)
    (d / "agents" / "conductor.md").write_text(REVIEWER_FILE.replace("Reviewer", "Conductor"))
    people = (d / "people.yml").read_text().replace("agents: [Reviewer,", "agents: [Conductor, Reviewer,")
    (d / "people.yml").write_text(people.replace("aliases:\n", f"aliases:\n  {CONDUCTOR.id}: Conductor\n"))
    text = (d / "lifecycle.yml").read_text()
    for block in ("request", "build"):
        at = text.index(f"\n{block}:\n")
        head, rest = text[:at], text[at:]
        rest = rest.replace("    in_review: {owner: reviewer, category: started}\n",
                            "    in_review: {owner: reviewer, review: {by: [Conductor]}}\n"
                            "    reviewed: {owner: reviewer, review: {by: [Reviewer], rounds: 1}}\n"
                            "    approved: {owner: team}\n", 1)
        rest = rest.replace("  states:\n", "  passed: approved\n  states:\n", 1)
        text = head + rest
    (d / "lifecycle.yml").write_text(lifecycle(text) if lifecycle else text)
    classes = (d / "classes.yml").read_text()
    (d / "classes.yml").write_text(classes.replace("merge: review,", f"merge: {merge},"))
    return d


def say(led, pol, n: int, text: str, by: Actor) -> None:
    engine.apply(Event("board", "issue.comment", T0.replace(minute=n), "WX-21", by, {"text": text}, id=f"c{n}"), pol,
                 led)


def handed_in(pol) -> SQLiteLedger:
    led = SQLiteLedger()
    engine.apply(Event("board", "issue.created", T0, "WX-21", Actor("ann", "Ann", "person"),
                       {"status": "in_review", "title": "Search", "labels": ["impact-d"]}, id="b:created"), pol, led)
    return led


def check(pol, led):
    return gate.merge_check("wx/api#21", ["src/search.py"], pol, led, "WX-21", Actor("dev", "dev", "person"), sha=SHA)


def test_one_row_adds_a_step_and_the_change_waits_at_each_in_order(tmp_path):
    pol = policy.load(two_steps(tmp_path))
    assert [(s.state, s.reviewers, s.rounds) for s in pol.review_states("request")] == [
        ("in_review", ("Conductor",), 2), ("reviewed", ("Reviewer",), 1)]
    assert pol.classes["D"].reach == "approved" and pol.passed_to == {"request": "approved", "build": "approved"}
    led = handed_in(pol)
    c = check(pol, led)
    assert (c.title, c.review.reviewers, c.review.state) == ("Waits for a review from Conductor", ("Conductor",), "")
    say(led, pol, 1, review.text(review.PASS, SHA, []), CONDUCTOR)
    c = check(pol, led)
    assert (c.title, c.review.reviewers, c.review.state, c.review.asked) == (
        "Waits for a review from Reviewer", ("Reviewer",), "reviewed", f"{SHA}@reviewed")
    assert "Conductor passed it at aaaaaaa." in c.summary and led.get("board:WX-21").state == "reviewed"
    say(led, pol, 2, review.text(review.PASS, SHA, []), REVIEWER)
    assert check(pol, led).conclusion == "success" and led.get("board:WX-21").state == "approved"


def test_merge_may_name_a_state_between_the_steps_and_review_waits_for_every_one(tmp_path):
    pol = policy.load(two_steps(tmp_path, merge="reviewed"))     # reached once the Conductor's step passed
    assert [s.state for s in pol.review_through("request", "reviewed")] == ["in_review"]
    led = handed_in(pol)
    say(led, pol, 1, review.text(review.PASS, SHA, []), CONDUCTOR)
    assert check(pol, led).conclusion == "success"
    pol = policy.load(two_steps(tmp_path / "every", merge="review"))
    assert [s.state for s in pol.review_through("request", "")] == ["in_review", "reviewed"]


def test_a_changes_counts_a_round_of_its_own_step(tmp_path):
    pol = policy.load(two_steps(tmp_path))
    led = handed_in(pol)
    say(led, pol, 1, review.text(review.PASS, SHA, []), CONDUCTOR)
    say(led, pol, 2, review.text(review.CHANGES, SHA, ["It raises."]), REVIEWER)
    first, second = pol.review_states("request")
    assert [r["state"] for r in led.get("board:WX-21").data["reviews"]] == ["in_review", "reviewed"]
    assert engine.over_rounds("WX-21", pol, led, step=second) is None     # round 1 of its 1
    engine.apply(Event("board", "run.started", T0.replace(minute=2, second=30), "WX-21/runs/t-1", CLAUDE,
                       {"job_id": "t-1", "request": "WX-21", "agent": CLAUDE.id, "runner": "multica"}, id="run:t-1"),
                 pol, led)                                  # the builder answers: the next `changes` is a new round
    say(led, pol, 3, review.text(review.CHANGES, "b" * 40, ["Still."]), REVIEWER)
    assert engine.over_rounds("WX-21", pol, led, step=second) == 2 and \
        engine.over_rounds("WX-21", pol, led, step=first) is None


@pytest.mark.parametrize("edit, says", [
    (lambda t: t.replace("  passed: approved\n", "  passed: done\n", 1),
     "lifecycle.yml: request.passed `done` is a state of request that is no review state and does not end the work"),
    (lambda t: t.replace("  passed: approved\n", "  passed: reviewed\n", 1),
     "lifecycle.yml: request.passed `reviewed` is a state of request that is no review state"),
    (lambda t: t.replace("    cancelled: {terminal: true, category: cancelled}\n", "    cancelled: {terminal: true, review: {}}\n", 1),
     "lifecycle.yml: request.states.cancelled.review: a review is given on work that goes on"),
    (lambda t: t.replace("review: {by: [Reviewer], rounds: 1}", "review: {by: [Reviewer], rounds: 0}", 1),
     "rounds"),
    (lambda t: t.replace("review: {by: [Reviewer], rounds: 1}", "review: {who: Reviewer}", 1), "review"),
])
def test_the_loader_refuses_a_step_it_cannot_run(tmp_path, edit, says):
    with pytest.raises(policy.PolicyError, match=re.escape(says)):
        policy.load(two_steps(tmp_path, lifecycle=edit))


def test_merge_names_a_state_after_a_step(tmp_path):
    with pytest.raises(policy.PolicyError, match=re.escape(
            "classes.yml: classes.D.merge `in_progress`: no review state of lifecycle.yml request comes before it")):
        policy.load(two_steps(tmp_path, merge="in_progress"))
    with pytest.raises(policy.PolicyError, match="is neither `alone`, `review` nor a role"):
        policy.load(two_steps(tmp_path / "typo", merge="aproved"))


def test_passed_needs_a_step_that_names_a_review(tmp_path):
    d = rules(tmp_path)
    text = (d / "lifecycle.yml").read_text()
    (d / "lifecycle.yml").write_text(text.replace("  states:\n", "  passed: done\n  states:\n", 1))
    with pytest.raises(policy.PolicyError, match="no state of request names a `review`"):
        policy.load(d)


def test_a_step_without_by_takes_review_by_and_a_named_role_that_may_not_review_says_why(tmp_path):
    d = two_steps(tmp_path, lifecycle=lambda t: t.replace("review: {by: [Conductor]}", "review: {}", 1))
    (d / "people.yml").write_text((d / "people.yml").read_text() + "review_by: [Conductor]\n")
    assert [s.reviewers for s in policy.load(d).review_states("request")] == [("Conductor",), ("Reviewer",)]
    d = two_steps(tmp_path / "planner", lifecycle=lambda t: t.replace("by: [Reviewer]", "by: [Planner]", 1))
    second = policy.load(d).review_states("request")[1]
    assert (second.reviewers, second.no_reviewer) == ((), "lifecycle.yml `request.states.reviewed.review.by` names "
                                                          "Planner, and no role of that name may review.")
