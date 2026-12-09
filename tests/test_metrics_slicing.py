"""A report read for one slice of the work (UI26, STK-3838): core.metrics `measure`, `verdicts`, `flow` and `dora` take
one filter, by project, kind, class, playbook or agent, and `sliced` alone says which rows it keeps. A slice changes
which rows count, never how a number is counted: each slice gives its own numbers, the slices' counts add up to the
whole, and no filter gives today's result. Every name and time here is made up for the test."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import engine, metrics, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
WEEK = (T0, T0 + timedelta(days=7))
OWNER, BOT = Actor("ann", "Ann"), Actor("claude", "Claude", "agent")

# Each fact's two slices: the marks the board gives WX-1 and WX-2, and the value each slice is read by.
SLICES = {
    "project": ({"project": "App"}, {"project": "Site"}, "App", "Site"),
    "kind": ({"metadata": {"kind": "feature"}}, {"metadata": {"kind": "defect"}}, "feature", "defect"),
    "class": ({"impact": "C"}, {"impact": "D"}, "C", "D"),
    "playbook": ({"metadata": {"playbook": "change"}}, {"metadata": {"playbook": "measurement"}}, "change",
                 "measurement"),
    "agent": ({}, {}, "agent-a", "agent-b"),
}
# The numbers that are counts, which the slices of one fact add up to.
COUNTS = ("merged_changes", "agent_made", "issues_done", "release_to_done_n", "open_to_merge_n", "review_wait_n",
          "person_touches", "owner_touches", "decisions", "deploys", "oversight_acts")
DORA_COUNTS = ("deploys", "deploys_with_new_changes", "change_lead_time_n", "failed_deploys", "failed_runs",
               "repeat_deploys", "incidents")


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [claude, agent-a, agent-b]\n")
    return policy.load(d)


def ev(kind: str, ref: str, actor: Actor, minutes: int, **data) -> Event:
    src = "board" if kind.startswith(("issue", "run")) else "git"
    return Event(src, kind, T0 + timedelta(minutes=minutes), ref, actor, data)


def work(pol, led, n: int, at: int, marks: dict, agent: str, span: int, carried: tuple = ()) -> None:
    """Issue WX-<n> from filing to done: released, one agent's run, a change opened, reviewed and merged, and the
    deploy that shipped it, with the `carried` commits beside its own. `span` stretches its times, so each issue's
    medians differ."""
    key, change, sha = f"WX-{n}", f"o/api#{n}", f"m{n}"
    run = Actor(agent, agent, "agent")
    for e in [
        ev("issue.created", key, OWNER, at, status="todo", **marks),
        ev("issue.comment", key, OWNER, at + 5, text="release"),
        ev("issue.status", key, BOT, at + 10, to="in_progress"),
        ev("run.started", f"{key}/runs/r{n}", run, at + 10, job_id=f"r{n}", request=key, agent=agent),
        ev("run.finished", f"{key}/runs/r{n}", run, at + 10 + span, job_id=f"r{n}", request=key, agent=agent,
           outcome="completed"),
        ev("pr.opened", change, BOT, at + 20, repo="o/api", number=n, paths=["a.py"], issue=key),
        ev("pr.review", change, OWNER, at + 20 + span, state="approved"),
        ev("pr.merged", change, BOT, at + 30 + span, paths=["a.py"], issue=key, sha=sha),
        ev("deploy.finished", f"o/api/deployments/{n}", BOT, at + 40 + span, repo="o/api",
           environment="production", sha=sha, state="success", via="deployment", commits=[{"sha": sha}, *carried]),
        ev("issue.status", key, BOT, at + 60 + 2 * span, to="done"),
    ]:
        engine.apply(e, pol, led)


def two_slices(pol, fact: str) -> SQLiteLedger:
    one, two, *_ = SLICES[fact]
    led = SQLiteLedger()
    work(pol, led, 1, 0, one, "agent-a", 60)
    work(pol, led, 2, 300, two, "agent-b" if fact == "agent" else "agent-a", 180)
    return led


def every(pol, led, by=None) -> dict:
    return {"measure": metrics.measure(pol, led, *WEEK, by=by), "verdicts": metrics.verdicts(pol, led, *WEEK, by=by),
            "flow": metrics.flow(pol, led, *WEEK, by=by), "dora": metrics.dora(pol, led, *WEEK, by=by)}


@pytest.mark.parametrize("fact", list(SLICES))
def test_each_slice_gives_its_own_numbers_and_their_counts_add_up_to_the_whole(pol, fact):
    led = two_slices(pol, fact)
    *_, a, b = SLICES[fact]
    whole, one, two = every(pol, led), every(pol, led, metrics.Slice(fact, a)), every(pol, led, metrics.Slice(fact, b))

    for n in (one, two):
        m = n["measure"]
        assert (m["merged_changes"], m["issues_done"], m["deploys"], m["release_to_done_n"]) == (1, 1, 1, 1)
        assert n["dora"]["deploys"] == n["dora"]["change_lead_time_n"] == 1
    # each slice's medians are its own issue's: WX-1 runs its times at 60 minutes, WX-2 at 180
    assert (one["measure"]["release_to_done_median_h"], two["measure"]["release_to_done_median_h"]) == (2.9, 6.9)
    assert (one["measure"]["open_to_merge_median_h"], two["measure"]["open_to_merge_median_h"]) == (1.2, 3.2)
    assert (one["dora"]["change_lead_time_median_h"], two["dora"]["change_lead_time_median_h"]) == (1.3, 3.3)
    assert whole["measure"]["release_to_done_median_h"] == 4.9

    for key in COUNTS:
        assert one["measure"][key] + two["measure"][key] == whole["measure"][key], key
    for key in DORA_COUNTS:
        assert one["dora"][key] + two["dora"][key] == whole["dora"][key], key
    for verdict, n in whole["verdicts"]["counts"].items():
        assert one["verdicts"]["counts"][verdict] + two["verdicts"]["counts"][verdict] == n, verdict
    assert one["verdicts"]["disagreed"] + two["verdicts"]["disagreed"] == whole["verdicts"]["disagreed"]
    assert one["flow"]["wip_at_end"] + two["flow"]["wip_at_end"] == whole["flow"]["wip_at_end"]
    for state, n in whole["flow"]["time_in_state_n"].items():
        assert one["flow"]["time_in_state_n"].get(state, 0) + two["flow"]["time_in_state_n"].get(state, 0) == n


def test_no_filter_gives_todays_result(pol):
    """`by` left out is the report read whole, number for number (the result before STK-3838: the same ledger read by
    the functions without a filter gave these)."""
    led = two_slices(pol, "project")
    assert every(pol, led, None) == every(pol, led)
    m, d = metrics.measure(pol, led, *WEEK), metrics.dora(pol, led, *WEEK)
    assert (m["merged_changes"], m["issues_done"], m["deploys"], m["person_touches"], m["decisions"]) == (2, 2, 2, 6, 4)
    assert (m["release_to_done_median_h"], m["open_to_merge_median_h"], m["review_wait_median_h"]) == (4.9, 2.2, 2.0)
    assert (d["deploys"], d["change_lead_time_median_h"], d["change_lead_time_n"]) == (2, 2.3, 2)


def test_a_slice_is_by_one_of_the_five_facts():
    assert metrics.FACTS == ("project", "kind", "class", "playbook", "agent")
    with pytest.raises(ValueError, match="project, kind, class, playbook, agent"):
        metrics.Slice("team", "x")


def test_an_issue_with_no_value_is_in_the_none_slice_and_a_row_naming_no_issue_in_none(pol):
    """An issue in no project counts under `Slice("project", None)` and in no other slice; a change that names no
    issue and a bill are in no slice, so they count only in the report read whole."""
    led = SQLiteLedger()
    work(pol, led, 1, 0, {"project": "App"}, "agent-a", 60)
    work(pol, led, 2, 300, {}, "agent-a", 60)
    engine.apply(ev("pr.opened", "o/api#9", BOT, 600, repo="o/api", number=9, paths=["b.py"]), pol, led)
    engine.apply(ev("pr.merged", "o/api#9", BOT, 620, paths=["b.py"], sha="m9"), pol, led)
    led.put(Row(id="spend:bill", kind="spend", state="billed", opened=T0, updated=T0 + timedelta(hours=1),
                owner="owner", cost=40.0))

    app, none = metrics.Slice("project", "App"), metrics.Slice("project", None)
    assert "board:WX-2" in metrics.sliced(pol, led, none) and "board:WX-2" not in metrics.sliced(pol, led, app)
    assert not {"git:o/api#9", "spend:bill"} & (metrics.sliced(pol, led, app) | metrics.sliced(pol, led, none))
    whole, a, n = (metrics.measure(pol, led, *WEEK, by=s) for s in (None, app, none))
    assert (whole["merged_changes"], a["merged_changes"], n["merged_changes"]) == (3, 1, 1)
    assert (a["issues_done"], n["issues_done"]) == (1, 1)
    assert whole["cost_per_merged_change"] == round(40.0 / 3, 2)
    assert a["cost_per_merged_change"] is None          # the bill names no issue: the slice holds no spend


def test_a_commit_no_change_joins_counts_in_the_whole_and_in_no_slice(pol):
    """A deploy carries WX-1's change and a commit no change joins: the commit names no issue, so App's dora counts
    no unjoined commit and the whole's counts it as before (STK-3850)."""
    led = SQLiteLedger()
    loose = {"sha": "x1", "committed": (T0 + timedelta(minutes=15)).isoformat()}
    work(pol, led, 1, 0, {"project": "App"}, "agent-a", 60, carried=(loose,))
    whole, app = (metrics.dora(pol, led, *WEEK, by=s) for s in (None, metrics.Slice("project", "App")))
    assert (whole["unjoined_commits"], whole["unjoined_before_window"]) == (1, 0)
    assert (app["unjoined_commits"], app["unjoined_before_window"]) == (0, 0)
    assert whole["change_lead_time_n"] == app["change_lead_time_n"] == 1


def test_an_item_reads_its_project_and_class_from_the_issue_above_it(pol):
    led = SQLiteLedger()
    work(pol, led, 1, 0, {"project": "App", "impact": "C"}, "agent-a", 60)
    engine.apply(ev("issue.created", "WX-3", OWNER, 10, status="todo", parent="WX-1"), pol, led)
    led.put(_without_impact(led.get("board:WX-3")))
    assert "board:WX-3" in metrics.sliced(pol, led, metrics.Slice("project", "App"))
    assert "board:WX-3" in metrics.sliced(pol, led, metrics.Slice("class", "C"))


def _without_impact(row: Row) -> Row:
    row.impact = None           # an old row the engine wrote before it kept a class on every row
    return row


def test_an_old_row_with_no_playbook_reads_as_the_packs_default(pol):
    led = SQLiteLedger()
    work(pol, led, 1, 0, {}, "agent-a", 60)
    assert pol.playbooks.default == "change"
    assert "board:WX-1" in metrics.sliced(pol, led, metrics.Slice("playbook", "change"))
    assert "board:WX-1" not in metrics.sliced(pol, led, metrics.Slice("playbook", None))


def test_an_issue_two_agents_worked_on_is_in_both_agents_slices_each_with_its_own_runs(pol):
    led = SQLiteLedger()
    work(pol, led, 1, 0, {}, "agent-a", 60)
    b = Actor("agent-b", "agent-b", "agent")
    engine.apply(ev("run.started", "WX-1/runs/rb", b, 30, job_id="rb", request="WX-1", agent="agent-b"), pol, led)
    a_keeps, b_keeps = (metrics.sliced(pol, led, metrics.Slice("agent", x)) for x in ("agent-a", "agent-b"))
    assert "board:WX-1" in a_keeps & b_keeps and "git:o/api#1" in a_keeps & b_keeps
    assert ("board:WX-1/runs/r1" in a_keeps, "board:WX-1/runs/rb" in a_keeps) == (True, False)
    assert ("board:WX-1/runs/r1" in b_keeps, "board:WX-1/runs/rb" in b_keeps) == (False, True)
    assert "board:WX-1" in metrics.sliced(pol, led, metrics.Slice("agent", "agent-a"))
    assert metrics.sliced(pol, led, metrics.Slice("agent", None)) & {"board:WX-1"} == set()
