"""STK-3107: which phase of its playbook a piece of work is in, one definition (core.phases) read from what the ledger
records: a phase's exit word, its result (the plan's dispatch, a pull request, its approval, its merge, a deploy), and
an optional phase only where the project's stage turns it on. The report's appetite line and the Projects page give the
same answer; the page showing it in a browser is tests/test_projects.py's.

Every name and time is made up for the test."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from mandately.core import checks, engine, outcomes, phases, plans, policy, projects, roles, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from conftest import no_default
from test_outcomes import PERSON, PLANNER, rules
import test_projects
from test_projects import APP, LIST, Board, block, issue

T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
BOT = Actor("github-actions[bot]", "GitHub Actions", "bot")


def at(h: float) -> datetime:
    return T0 + timedelta(hours=h)


@pytest.fixture
def pol(tmp_path):
    return policy.load(rules(tmp_path))


def apply(pol, led, kind: str, h: float, ref: str, who: Actor = PERSON, source: str = "board", **data) -> None:
    engine.apply(Event(source, kind, at(h), ref, who, data, id=f"{ref}:{kind}:{h}"), pol, led)


def filed(pol, led, key: str, h: float, playbook: str | None = None, parent: str | None = None,
          project: str = APP) -> None:
    apply(pol, led, "issue.created", h, key, PLANNER if parent else PERSON, title=f"{key}: work", status="todo",
          impact="C", project=project, **({"parent": parent} if parent else {}),
          metadata={"ledger_kind": "build" if parent else "request", **({"playbook": playbook} if playbook else {})})


def stage(led, name: str) -> None:
    """The project's `## Outcomes` block, as the watch keeps it from an issue event."""
    checks.note(Event("board", "issue.comment", at(0), "X-1", PERSON,
                      {"project": APP, "outcomes_block": block(LIST, stage=name, zoom=None)}), led)


def where(pol, led, key: str, h: float | None = None) -> phases.Where:
    return phases.where(led.get(f"board:{key}"), pol, led, at(h) if h is not None else None)


def states(w: phases.Where) -> dict[str, str]:
    return {s.name: s.state for s in w.steps}


# --- each phase read from a recorded event ---------------------------------------------------------------------------
def test_each_phase_of_a_change_ends_on_what_the_ledger_records(pol):
    led = SQLiteLedger()
    stage(led, "new development")
    filed(pol, led, "APP-1", 0, "change")
    assert where(pol, led, "APP-1").now == "release"
    apply(pol, led, "issue.comment", 1, "APP-1", text="release")             # its exit word
    assert where(pol, led, "APP-1").now == "plan"
    filed(pol, led, "APP-2", 2, parent="APP-1")                              # a plan's item: it runs APP-1's playbook
    w = where(pol, led, "APP-2")
    assert (w.playbook, w.now) == ("change", "build")                       # the plan that made it is behind it
    assert [(s.name, s.by) for s in w.steps if s.state == phases.DONE] == [("release", ""), ("plan", "plan")]
    assert where(pol, led, "APP-1").now == "plan"                            # nothing under APP-1 has started
    apply(pol, led, "issue.status", 3, "APP-2", PLANNER, **{"from": "todo", "to": "in_progress"})
    assert where(pol, led, "APP-1").now == "build"                           # the dispatch ends the plan
    apply(pol, led, "pr.opened", 4, "acme/api#1", BOT, "git", paths=["a.py"], issue="APP-2")
    assert where(pol, led, "APP-2").now == "review"                          # a pull request ends the build
    apply(pol, led, "issue.comment", 4.5, "APP-2", text="release")          # follow_ups' word, said too early
    apply(pol, led, "pr.review", 5, "acme/api#1", PERSON, "git", state="approved")
    assert where(pol, led, "APP-2").now == "merge"                           # the approval ends the review
    apply(pol, led, "pr.merged", 6, "acme/api#1", BOT, "git", paths=["a.py"], issue="APP-2", sha="m1")
    w = where(pol, led, "APP-2")
    assert w.now == "follow_ups" and w.steps[-2].by == "merge"               # the merge ends the merge phase
    apply(pol, led, "issue.comment", 7, "APP-2", text="release")            # now it ends follow_ups
    assert where(pol, led, "APP-2").now is None and set(states(where(pol, led, "APP-2")).values()) == {
        phases.DONE, phases.OFF}
    # as of an earlier time, from what was recorded before it
    assert [where(pol, led, "APP-2", h).now for h in (2.5, 4.2, 5.5, 6.5)] == ["build", "review", "merge", "follow_ups"]
    assert where(pol, led, "APP-1", 0.5).now == "release"


def test_a_go_ends_the_merge_and_a_done_issue_has_ended_every_phase(pol):
    led = SQLiteLedger()
    filed(pol, led, "APP-1", 0, "change")
    filed(pol, led, "APP-2", 1, parent="APP-1")
    apply(pol, led, "pr.opened", 2, "acme/api#2", BOT, "git", paths=["a.py"], issue="APP-2")
    apply(pol, led, "issue.comment", 3, "APP-2", text="go")                 # merge's exit word, before any approval
    w = where(pol, led, "APP-2")
    assert w.now == "follow_ups" and {s.name: s.by for s in w.steps}["merge"] == "go"
    assert states(w)["review"] == phases.DONE                                # ended by the merge after it
    apply(pol, led, "issue.status", 4, "APP-2", PERSON, **{"from": "todo", "to": "done"})
    assert where(pol, led, "APP-2").now is None
    apply(pol, led, "issue.status", 5, "APP-1", PERSON, **{"from": "todo", "to": "cancelled"})
    w = where(pol, led, "APP-1")
    # closed otherwise: in no phase. Its build ended when every issue under it closed with one done
    assert (w.now, w.closed, states(w)["build"], states(w)["review"]) == (None, True, phases.DONE, phases.NEXT)


def test_an_issue_with_no_playbook_runs_the_default_and_a_set_one_wins(pol):
    led = SQLiteLedger()
    filed(pol, led, "APP-1", 0)
    filed(pol, led, "APP-2", 1, "incident")
    filed(pol, led, "APP-3", 2, "measuring-stick")
    filed(pol, led, "APP-4", 3, parent="APP-2")
    assert [where(pol, led, k).playbook for k in ("APP-1", "APP-2", "APP-4")] == ["change", "incident", "incident"]
    assert where(pol, led, "APP-3") is None, "a playbook the pack does not name stays outside the default"
    assert "playbook" not in led.get("board:APP-1").data, "the default is read, never written"
    assert where(no_default(pol), led, "APP-1") is None


def test_an_issue_whose_playbook_the_pack_does_not_name_has_no_phases(pol):
    led = SQLiteLedger()
    no_default(pol)
    filed(pol, led, "APP-1", 0)
    filed(pol, led, "APP-2", 1, "measuring-stick")
    assert where(pol, led, "APP-1") is None and where(pol, led, "APP-2") is None


# --- an optional phase the stage turns on is counted ------------------------------------------------------------------
@pytest.mark.parametrize("at_stage, after_build, after_ship", [
    ("new development", "ship", "follow_ups"),
    ("business as usual", "check", "switch_on"),        # business as usual turns on check and switch_on
])
def test_an_optional_phase_counts_only_where_the_projects_stage_turns_it_on(pol, at_stage, after_build, after_ship):
    led = SQLiteLedger()
    stage(led, at_stage)
    filed(pol, led, "APP-1", 0, "epic")
    apply(pol, led, "issue.comment", 1, "APP-1", text="release")
    filed(pol, led, "APP-2", 2, parent="APP-1")
    apply(pol, led, "issue.status", 3, "APP-2", PLANNER, **{"from": "todo", "to": "in_progress"})
    apply(pol, led, "pr.opened", 4, "acme/api#3", BOT, "git", paths=["a.py"], issue="APP-1")
    w = where(pol, led, "APP-1")
    assert w.now == after_build
    on = [s.name for s in w.steps if s.state != phases.OFF]
    assert ("check" in on, "switch_on" in on) == ((after_build == "check",) * 2)
    assert states(w)["design"] == phases.OFF                                 # neither stage turns design on
    # the ship's result: a deploy that shipped the change's merge, with no word said, once its item closed (STK-4188)
    apply(pol, led, "pr.merged", 5, "acme/api#3", BOT, "git", paths=["a.py"], issue="APP-1", sha="s1")
    apply(pol, led, "issue.status", 5.5, "APP-2", PLANNER, **{"from": "in_progress", "to": "done"})
    assert where(pol, led, "APP-1").now == after_build
    apply(pol, led, "deploy.finished", 6, "acme/api/deployments/1", BOT, "git", repo="acme/api",
          environment="production", sha="s1", state="success", commits=[{"sha": "s1"}])
    assert where(pol, led, "APP-1").now == after_build       # the epic's ship has rows: a pass reads them first
    assert phases.settle(pol, led, at(6.5)) == 1               # no rows ran before here, so they say `end`
    w = where(pol, led, "APP-1")
    assert w.now == after_ship and {s.name: s.by for s in w.steps}["ship"] == "deploy"


# --- a train's `ship` ends the ship of the work it ships whole (STK-4188) -----------------------------------------------
def landed(pol, led, n: int, key: str, h: float) -> None:
    """acme/api#n for `key`: opened at h, merged at h + 0.5 as commit s<n>."""
    apply(pol, led, "pr.opened", h, f"acme/api#{n}", BOT, "git", paths=["a.py"], issue=key)
    apply(pol, led, "pr.merged", h + 0.5, f"acme/api#{n}", BOT, "git", paths=["a.py"], issue=key, sha=f"s{n}")


def train_ship(pol, led, key: str, h: float, due: list[str]) -> None:
    """`ship all` on the train issue `key`, copied to the rows it ships as core.shipper `heard` copies it."""
    e = Event("board", "issue.comment", at(h), key, PERSON, {"text": "ship all"}, id=f"{key}:ship:{h}")
    t = engine.apply(e, pol, led)
    assert t.verdict == "proceed"
    engine._forward(e, t, [f"board:{k}" for k in due], led)


def deployed(pol, led, n: int, h: float, *shas: str) -> None:
    apply(pol, led, "deploy.finished", h, f"acme/api/deployments/{n}", BOT, "git", repo="acme/api",
          environment="production", sha=shas[-1], state="success", commits=[{"sha": s} for s in shas])


def epic_with_one_item_open(pol, led) -> None:
    """STK-3668 on 2026-11-23: an epic whose own change merged while its items were still building.
    APP-1 is released at 1 with items APP-2 and APP-3; APP-2 landed and closed done at 4.1; APP-1's own change
    acme/api#1 merged at 5.5; APP-3 is open."""
    stage(led, "new development")                   # its check and switch-on are off: the ship comes after the build
    filed(pol, led, "APP-1", 0, "epic")
    apply(pol, led, "issue.comment", 1, "APP-1", text="release")
    filed(pol, led, "APP-2", 2, parent="APP-1")
    filed(pol, led, "APP-3", 2, parent="APP-1")
    apply(pol, led, "issue.status", 3, "APP-2", PLANNER, **{"from": "todo", "to": "in_progress"})
    landed(pol, led, 2, "APP-2", 3.5)
    apply(pol, led, "issue.status", 4.1, "APP-2", PLANNER, **{"from": "in_progress", "to": "done"})
    landed(pol, led, 1, "APP-1", 5)
    apply(pol, led, "issue.created", 5.8, "APP-9", PERSON, title="Train: APP-1, APP-2", status="todo", impact="C",
          metadata={"ledger_kind": "ask"})        # the train's own issue: no parent, not the epic's


def test_a_trains_ship_leaves_an_epic_whose_items_are_open_in_its_ship(pol):
    """STK-3668: the `ship` said on train STK-4094 was copied to the epic, whose own change rode it, and the deploy
    shipped that change. Either ended its ship, and it read as in its follow-ups with 13 of its 15 items open."""
    led = SQLiteLedger()
    epic_with_one_item_open(pol, led)
    assert where(pol, led, "APP-1").now == "ship"            # its own pull request ended the build
    train_ship(pol, led, "APP-9", 6, ["APP-1", "APP-2"])
    deployed(pol, led, 1, 6.5, "s2", "s1")
    phases.settle(pol, led, at(6.6))
    w = where(pol, led, "APP-1")
    assert (w.now, states(w)["follow_ups"]) == ("ship", phases.NEXT)
    # APP-3 lands: the epic's work is all merged, though not all shipped, and the earlier word ends nothing
    apply(pol, led, "issue.status", 7, "APP-3", PLANNER, **{"from": "todo", "to": "in_progress"})
    landed(pol, led, 3, "APP-3", 7.5)
    apply(pol, led, "issue.status", 8.1, "APP-3", PLANNER, **{"from": "in_progress", "to": "done"})
    phases.settle(pol, led, at(8.2))
    assert where(pol, led, "APP-1").now == "ship"
    # the next train ships what is left: the epic is shipped whole
    train_ship(pol, led, "APP-9", 9, ["APP-1", "APP-3"])
    w = where(pol, led, "APP-1")
    assert w.now == "follow_ups" and {s.name: (s.by, s.at) for s in w.steps}["ship"] == ("ship", at(9))
    assert where(pol, led, "APP-1", 8.5).now == "ship"


def test_a_deploy_ends_an_epics_ship_once_it_shipped_every_change_of_it_and_its_items(pol):
    led = SQLiteLedger()
    epic_with_one_item_open(pol, led)
    deployed(pol, led, 1, 6.5, "s2", "s1")                   # every merged change so far, with APP-3 open
    phases.settle(pol, led, at(6.6))
    assert where(pol, led, "APP-1").now == "ship"
    apply(pol, led, "issue.status", 7, "APP-3", PLANNER, **{"from": "todo", "to": "in_progress"})
    landed(pol, led, 3, "APP-3", 7.5)
    apply(pol, led, "issue.status", 8.1, "APP-3", PLANNER, **{"from": "in_progress", "to": "done"})
    phases.settle(pol, led, at(8.2))
    assert where(pol, led, "APP-1").now == "ship"            # APP-3's change is merged, not shipped
    deployed(pol, led, 2, 9, "s3")
    phases.settle(pol, led, at(9.1))
    w = where(pol, led, "APP-1")
    assert w.now == "follow_ups" and {s.name: s.by for s in w.steps}["ship"] == "deploy"


@pytest.mark.parametrize("meta", [{"ledger_kind": "build", "after": "APP-1"}, {"ledger_kind": "host"},
                                  {"ledger_kind": "ship"}])
def test_an_item_that_builds_nothing_or_comes_after_the_epic_holds_no_ship(pol, meta):
    """Not a build the ship waits on (the control plane's `build_child`, tools/request_state.py:278-291): a follow-up
    whose `after` names the epic, which waits on its ship; host-session work; a ship item. An item cancelled ships
    nothing."""
    led = SQLiteLedger()
    epic_with_one_item_open(pol, led)
    apply(pol, led, "issue.status", 5.9, "APP-3", PERSON, **{"from": "todo", "to": "cancelled"})
    apply(pol, led, "issue.created", 5.9, "APP-4", PLANNER, title="APP-4: open", status="todo", impact="C",
          parent="APP-1", metadata=meta)
    train_ship(pol, led, "APP-9", 6, ["APP-1", "APP-2"])
    assert where(pol, led, "APP-1").now == "follow_ups"


# --- runs count to the plan until the dispatch, as the definition reads it --------------------------------------------
def test_a_planners_run_counts_to_the_plan_until_the_plan_ends(pol):
    led = SQLiteLedger()
    filed(pol, led, "APP-1", 0, "change")
    filed(pol, led, "APP-2", 1, parent="APP-1")
    apply(pol, led, "issue.status", 3, "APP-2", PLANNER, **{"from": "todo", "to": "in_progress"})
    planners = {a.lower() for a in plans.planners(roles.pack())}
    req, sub = led.get("board:APP-1"), led.get("board:APP-2")
    assert phases.plan_ended(req, pol, led) == at(3) and phases.plan_ended(sub, pol, led) == sub.opened
    for h, row, agent, want in ((2, req, "Planner", "plan"), (4, req, "Planner", "build"), (2, req, "Builder", "build"),
                                (2, sub, "Planner", "build")):
        run = Row(id=f"{row.id}/runs/{h}", kind="run", state="done", opened=at(h), updated=at(h), refs=[row.id],
                  data={"request": row.id.removeprefix("board:"), "agent": agent})
        assert phases.run_phase(run, row, pol, led, planners) == want, (h, agent)


# --- the appetite line and the Projects page give the same answer -----------------------------------------------------
def ran(led, key: str, n: int, agent: str, h: float) -> None:
    for i in range(n):
        when = test_projects.at(h) + timedelta(minutes=i)
        led.put(Row(id=f"board:{key}/runs/{agent}-{h}-{i}", kind="run", state="done", opened=when, updated=when,
                    closed=when, outcome="done", refs=[f"board:{key}"], data={"request": key, "agent": agent}))


def test_the_appetite_line_and_the_projects_page_read_the_same_phase(pol):
    led, b = SQLiteLedger(), Board()
    issue(b, "APP-1", 0, APP, kind="feature", playbook="change", outcomes_block=block(LIST))
    issue(b, "APP-2", 0.5, APP, PLANNER, parent="APP-1")
    issue(b, "APP-3", 0.5, APP, PLANNER, parent="APP-1")
    b.add("issue.comment", "APP-1", 1, PLANNER, text="Plan for APP-1, in order:\n"
          "1. APP-2 for Planner, serves 1: Sign in works\n2. APP-3 for Planner, serves 2: Builds render\n\n"
          f"{plans.FOOT}\n\n{plans.MARK}")
    b.add("issue.status", "APP-2", 2, PLANNER, **{"from": "todo", "to": "in_progress"})
    b.add("issue.status", "APP-2", 4, PERSON, **{"from": "in_progress", "to": "done"})
    ran(led, "APP-1", 4, "Planner", 1.5)                # before APP-2 started: the plan's, one past its 3
    ran(led, "APP-3", 2, "Builder", 3)
    on = test_projects.at                                   # the board's clock
    for h in (0.6, 2, 5):
        watch.run_once(pol, led, b, start=on(-60) if h == 0.6 else None, now=on(h))

    line = outcomes.appetite(pol, led, on(0), on(24), outcomes.Scope(APP, True))
    assert line["value"]["count"] == 1 and line["value"]["requests"] == [
        {"request": "APP-1", "playbook": "change", "runs": {"plan": 4, "build": 2},
         "appetite": {"plan": 3, "build": 12}, "past": {"plan": 1}}]
    said = {i["issue"]: i["phase"] for i in line["value"]["issues"]}
    assert said == {"APP-1": "build", "APP-3": "build"}

    (app,) = projects.read(pol, led, on(24))
    page = {it["served_by"][0]: it["phases"]["now"] for it in app["items"]}
    assert page == {"APP-2": None, "APP-3": "build"}                        # APP-2 is done
    assert page["APP-3"] == said["APP-3"]
    assert where(pol, led, "APP-3").now == said["APP-3"]
