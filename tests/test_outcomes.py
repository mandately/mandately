"""STK-2764: the report reads the outcome layer's rules (core.outcomes), per product and per project with an outcome list, each line with
its window and its source, or "not measured" with what it needs, never 0. One ledger, filled by the watch from a board
in memory: two projects, the control plane and an app, the app a project whose outcome list changed once by a
person's word. `mand report` and `mand headline` print the same lines from the same functions.

Every name, time and price here is made up for the test."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from mandately.cli import dashboards
from mandately.cli import report as report_cli
from mandately.core import outcomes, plans, policy, shift, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core.policy import PolicyError
from conftest import FakeBoard, no_default

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)         # a Monday
SINCE, UNTIL = datetime(2026, 11, 16, tzinfo=timezone.utc), datetime(2026, 11, 23, tzinfo=timezone.utc)
ANN = "ann@wexby.example"
PERSON = Actor(ANN, "Ann")
LEAD = Actor("agent-lead", "Squad Lead", "agent")
PLANNER = Actor("agent-planner", "Planner", "agent")
OPS = Actor("agent-ops", "Ops", "agent")
CP, APP = "Agentic control plane", "App"
LIST = ["Sign in works", "Builds render"]
MORE = [*LIST, "Store listing ready"]


def hours(n: float) -> datetime:
    return T0 + timedelta(hours=n)


def block(items: list[str]) -> str:
    return "## Outcomes\nstage: new development\noutcome:\n" + "".join(f"- {i}\n" for i in items)


class Board(FakeBoard):
    """A board in memory: the events it holds, the comments posted."""
    capabilities = frozenset({"runs"})
    name = "memory"

    def __init__(self) -> None:
        self.held: list[Event] = []
        self.posted: list[tuple[str, str]] = []
        self.n = 0

    def add(self, kind: str, ref: str, at: float, who: Actor = PERSON, **data) -> None:
        self.n += 1
        self.held.append(Event("board", kind, hours(at), ref, who, data, id=f"e{self.n}"))

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [PERSON, LEAD, PLANNER, OPS]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text))
        return f"c{len(self.posted)}"

    def assign(self, ref, who):
        pass


def rules(tmp_path: Path, intent: str | None = "mix:\n  intent: {feature: 60}\n") -> Path:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-lead, agent-planner, agent-ops]\n")
    with (d / "classes.yml").open("a") as f:
        f.write("standing:\n  - {issue: CP-2, class: E}\n")
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    doc["marks"].update(ship={"ledger_kind": "ship"}, host={"ledger_kind": "host"})
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False) + (intent or ""))
    return d


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return no_default(policy.load(rules(tmp_path)))


def issue(b: Board, key: str, at: float, project: str, who: Actor = PERSON, **md) -> None:
    extra = {k: md.pop(k) for k in ("parent", "first_line", "start_date", "outcomes_block") if k in md}
    b.add("issue.created", key, at, who, title=f"{key}: work", status="todo", impact="D", project=project,
          creator=who.id, first_line=extra.pop("first_line", "Ready to release"),
          metadata={"ledger_kind": "build" if "parent" in extra else "request", **md}, **extra)


def move(b: Board, key: str, at: float, frm: str, to: str, who: Actor = PLANNER, **data) -> None:
    b.add("issue.status", key, at, who, **{"from": frm, "to": to}, **data)


def ran(b: Board, key: str, task: str, at: float, output: int | None, model: str = "claude-sonnet-5") -> None:
    """An agent's run on `key` that finished at `at`: `output` thousand output tokens at 10 USD a million."""
    b.add("run.started", f"{key}/runs/{task}", at - 0.5, LEAD, job_id=task, request=key, agent="agent-lead")
    b.add("run.finished", f"{key}/runs/{task}", at, LEAD, job_id=task, request=key, agent="agent-lead",
          outcome="ok", minutes=30, usage=[{"model": model, "output_tokens": output * 1000}] if output else [])


def week(pol) -> tuple[SQLiteLedger, Board]:
    """The fixture: a week of the control plane and the app, recorded by the watch."""
    b, led = Board(), SQLiteLedger()
    # the control plane: an agent's own fix that serves nothing, standing work, a person's issue later cancelled,
    # a park that names no owner, a wait on Ann whose day goes by, and the control issue
    issue(b, "CP-1", 0, CP, LEAD, kind="defect")
    issue(b, "CP-2", 0, CP, OPS, kind="risk")
    issue(b, "CP-3", 0, CP, kind="debt")
    issue(b, "CP-4", 0, CP, first_line="Parked: until 2026-11-17", parked="until 2026-11-17", start_date="2026-11-17")
    issue(b, "CP-5", 0, CP, first_line="Waits on: ann, by 2026-11-17", waiting_on="ann, by 2026-11-17")
    issue(b, "CTRL-1", 0, CP, first_line="Ready to release")
    # the app, with an outcome list: Ann's request shaped with the list, a plan of two items, a build held on a ship
    issue(b, "APP-1", 0, APP, kind="feature", outcomes_block=block(LIST))
    issue(b, "APP-2", 0.5, APP, PLANNER, parent="APP-1", kind="defect", playbook="change")
    issue(b, "APP-3", 0.5, APP, PLANNER, parent="APP-1", waiting_on="Acme's API keys")
    issue(b, "APP-5", 0.5, APP, parent="APP-1", ledger_kind="ship")
    issue(b, "APP-4", 0.5, APP, PLANNER, parent="APP-1", after="APP-5")
    b.add("issue.comment", "APP-1", 1, PLANNER, text="Plan for APP-1, in order:\n"
          "1. APP-2 for Planner, serves 1: Sign in works\n2. APP-3 for Planner, serves 2: Builds render\n\n"
          f"{plans.FOOT}\n\n{plans.MARK}")
    move(b, "CP-1", 1, "todo", "in_progress", LEAD)
    # APP-2 re-typed from defect to feature as it starts, sent back once from review, then done
    move(b, "APP-2", 10, "todo", "in_progress",
         metadata={"ledger_kind": "build", "kind": "feature", "playbook": "change"})
    move(b, "APP-2", 12, "in_progress", "in_review")
    move(b, "APP-2", 13, "in_review", "in_progress")
    move(b, "APP-2", 14, "in_progress", "in_review")
    move(b, "APP-2", 15, "in_review", "done", PERSON)
    # runs: 4 USD on the control plane, 4 on the app, one with no price, one before the window
    ran(b, "CP-1", "t1", 20, 200)
    ran(b, "CP-2", "t2", 20, 100)
    ran(b, "CP-4", "t3", 20, 100)
    ran(b, "APP-2", "t4", 20, 300)
    ran(b, "APP-3", "t5", 20, 100)
    ran(b, "APP-3", "t6", 21, 100, model="a-model-with-no-price")
    ran(b, "APP-2", "t0", -48, 500)
    # Ann holds the agent's own fix, as the ask recommends
    b.add("issue.comment", "CP-1", 24, text="hold")
    # the app's list changes on the board with no person's word; Ann agrees it; the plan gains an item for the new
    # outcome item, which is then cancelled, and Ann lets that item go with `drop` (STK-3214, STK-3316)
    b.add("issue.comment", "APP-1", 30, PLANNER, text="the list moved", project=APP, outcomes_block=block(MORE))
    b.add("issue.comment", "APP-1", 32, text="release")
    issue(b, "APP-6", 32.5, APP, PLANNER, parent="APP-1")
    b.add("issue.comment", "APP-1", 33, PLANNER, text="Plan for APP-1, in order:\n"
          "3. APP-6 for Planner, serves 3: Store listing ready\n\n" f"{plans.FOOT}\n\n{plans.MARK}")
    move(b, "APP-6", 33.5, "todo", "cancelled", PLANNER)
    b.add("issue.comment", "APP-1", 35, text="drop")
    # while a shift stands (raised at 40, ended at 45): APP-3 moves and CP-3 is cancelled
    move(b, "APP-3", 42, "todo", "in_progress")
    move(b, "CP-3", 44, "todo", "cancelled", PERSON)
    led.set_mark("control:issue", "CTRL-1")
    for h in (0.6, 2, 25, 31, 33, 34, 36, 41, 46, 72):
        watch.run_once(pol, led, b, start=hours(-60) if h == 0.6 else None, now=hours(h))
        if h == 41:
            raise_shift(led, 40, 45)
    # an ask answered before asks kept their recommended reply
    at = hours(50)
    led.put(Row(id="board:APP-2/asks/old", kind="ask", state="answered", opened=at, updated=at, owner="go",
                closed=hours(51), outcome="go", refs=["board:APP-2"],
                data={"needs": "go", "who": [ANN], "rule": "classes.yml: C.merge", "event": "old",
                      "waiting_since": at.isoformat(), "word": "go", "by": ANN,
                      "said_at": hours(51).isoformat()}))
    return led, b


def raise_shift(led, start: float, end: float) -> None:
    """A sev 1 raised the shift and its incident resolved, as core.shift records the two steps on the control issue,
    the trigger and the occurrence in their data (`_step`)."""
    row = led.get("board:CTRL-1")
    for rule, at, step in ((shift.RAISED, start, "raised"), (shift.ENDED, end, "ended")):
        led.record(Transition(row.id, hours(at), row.state, "mandately", "bot", from_state=row.state,
                              event=f"shift:sev1:incident:a1#{step}", verdict="record", rule=rule, reason="sev 1",
                              data={"trigger": "sev1", "subject": "incident:a1", "ref": "incident:a1"}))


def line(data: dict, project: str | None, key: str) -> dict:
    if key == "shifts":
        return data["shifts"]
    (scope,) = [x for x in data["scopes"] if x["project"] == project]
    (found,) = [x for x in scope["lines"] if x["key"] == key]
    return found


@pytest.fixture
def filled(pol):
    led, b = week(pol)
    return led, report_cli.report_data(pol, led, SINCE, UNTIL, None, week=True, now=hours(80))["outcomes"]


def test_every_line_gives_its_numbers_per_product_and_per_project_with_a_list(pol, filled):
    led, data = filled
    assert [(s["project"], s["outcome_list"]) for s in data["scopes"]] == [(CP, False), (APP, True)]
    for s in data["scopes"]:
        keys = [x["key"] for x in s["lines"]]
        assert keys == [k for k, _ in outcomes.LINES if k != "shifts" and (s["outcome_list"] or k != "outcome_items")]
        for x in s["lines"]:          # each line names its window and its source
            assert (x["since"], x["until"]) == (SINCE.isoformat(), UNTIL.isoformat())
            assert x["source"] == outcomes.SOURCES[x["key"]] and (x["value"] is None) == bool(x["not_measured"])

    # outcome items: Sign in works is true (APP-2 done), Builds render waits on an outside party, and the item the
    # board added was agreed by Ann's word, then let go by it
    items = line(data, APP, "outcome_items")["value"]
    assert items["counts"] == {"true": 1, "in work": 0, "waiting": 1, "dropped": 1, "not served": 0}
    assert items["waits"] == [{"item": "Builds render", "issue": "APP-3", "on": "Acme's API keys"}]
    assert [(c["rule"], c["by"]) for c in items["changes"]] == [
        ("outcomes.changed", None), ("outcomes.agreed", ANN), ("outcomes.agreed", ANN)]

    # what the run cost serves: the agent's own fix serves neither, though Ann said `hold` on it
    assert line(data, CP, "serves")["value"]["cost"] == {"outcome": 1.0, "standing": 1.0, "neither": 2.0,
                                                        "no issue": 0.0}
    assert line(data, CP, "serves")["value"]["share"] == 0.5
    app = line(data, APP, "serves")["value"]
    assert (app["share"], app["total"], app["runs"], app["unpriced_runs"]) == (1.0, 4.0, 2, 1)

    # the mix by run cost, against the intent; APP-3 has no kind and takes APP-1's
    cp_mix = line(data, CP, "mix")
    assert cp_mix["value"]["share"] == {"feature": 0.0, "defect": 0.5, "risk": 0.25, "debt": 0.0, "not typed": 0.25}
    assert cp_mix["intent"] == {"feature": 60.0}
    assert line(data, APP, "mix")["value"]["share"]["feature"] == 1.0
    assert [i["issue"] for i in line(data, APP, "retyped")["value"]["issues"]] == ["APP-2"]
    assert line(data, CP, "retyped")["value"]["count"] == 0
    # people's minutes, by the rule of oversight hours: each answered ask counts its wait, at most 15 minutes
    app_people, cp_people = line(data, APP, "person_minutes")["value"], line(data, CP, "person_minutes")["value"]
    assert (app_people["total"], app_people["acts"], app_people["share"]["feature"]) == (45.0, 3, 1.0)
    assert (cp_people["total"], cp_people["acts"], cp_people["minutes"]["defect"]) == (15.0, 1, 15.0)

    # the shift: raised at 40, ended at 45, and APP-3 and CP-3 moved while it stood
    (sh,) = line(data, None, "shifts")["value"]["shifts"]
    assert (sh["trigger"], sh["hours"], sh["kept_moving"], sh["by_kind"]) == ("sev1", 5.0, 2, {"feature": 1, "debt": 1})

    # live paths and waits
    assert line(data, CP, "past_pass")["value"] == {"count": 1, "issues": ["CP-5"], "others": 1,
                                                    "other_issues": ["CP-4"], "without_lapse": 0}
    assert line(data, CP, "cancels")["value"] == {"count": 1, "issues": ["CP-3"]}
    assert line(data, CP, "cancels")["note"] == outcomes.NO_CANCEL_REASON
    held = line(data, APP, "held_builds")["value"]
    assert held["by_wait"] == {"rollout": 1, "outside party": 1}
    assert [(b["issue"], b["waits"], b["closed"]) for b in held["builds"]] == [
        ("APP-3", ["outside party"], None), ("APP-4", ["rollout"], None)]
    assert line(data, CP, "held_builds")["value"]["count"] == 0

    # asks: Ann's `hold` was the recommended reply; on the app one `release` was, one was not, and the old `go` ask
    # carries none
    cp_asks = line(data, CP, "asks")["value"]
    assert (cp_asks["asks"], cp_asks["minutes_median"], cp_asks["share"]) == (1, 1380, 1.0)
    asks_ = line(data, APP, "asks")["value"]
    assert (asks_["asks"], asks_["unchanged"], asks_["with_default"], asks_["share"]) == (3, 1, 2, 0.5)
    assert asks_["people"] == {ANN: {"asks": 3, "minutes_median": 60}}
    assert asks_["exits"]["release"]["share"] == 0.5
    assert asks_["exits"]["go"]["not_measured"] == outcomes.NO_DEFAULT

    # appetite: APP-2's run counts to its build (core.phases), and APP-2 is done; APP-1, the request it was for, has no
    # playbook, so no appetite. The control plane's issues have none, so no run there has a phase. Rework: APP-2 went
    # into review twice
    assert line(data, APP, "appetite")["value"] == {"count": 0, "requests": [], "issues": [
        {"issue": "APP-2", "playbook": "change", "phase": None, "closed": False}]}
    assert line(data, CP, "appetite")["not_measured"] == outcomes.NO_PHASE
    assert line(data, APP, "rework")["value"] == {"count": 1, "by_playbook": {"change": 1}, "issues": ["APP-2"]}
    assert line(data, CP, "rework")["value"]["count"] == 0


def test_whose_word_an_agreed_list_was_is_read_from_its_data_never_its_event_id(pol, tmp_path):
    """STK-3335: an agreement on the outcome list carries the id of the word it acted on in its data (`word`): whose
    word it was reads the same once the agreement's own id says nothing, and on a ledger from before schema 4, whose
    data the step to 4 filled from the id."""
    from conftest import aged
    led, _ = week(pol)
    agreed = [t for t in led.transitions("board:APP-1") if t.rule == "outcomes.agreed"]
    assert [t.data["word"] for t in agreed] == [t.event.split("#outcomes:", 1)[0] for t in agreed] and len(agreed) == 2

    def by(ledger) -> list:
        data = report_cli.report_data(pol, ledger, SINCE, UNTIL, None, week=True, now=hours(80))["outcomes"]
        return [(c["rule"], c["by"]) for c in line(data, APP, "outcome_items")["value"]["changes"]]
    want = [("outcomes.changed", None), ("outcomes.agreed", ANN), ("outcomes.agreed", ANN)]
    assert by(led) == want
    assert by(aged(led, tmp_path / "old.db")) == want
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule = 'outcomes.agreed'")
    assert by(led) == want


def test_every_ask_row_keeps_the_reply_it_recommended(pol, filled):
    led, _ = filled
    recommended = {r.id.split("/asks/")[0]: r.data.get("recommended") for r in led.rows(kind="ask")
                   if not r.id.endswith("/old")}
    assert recommended["board:CP-1"] == "hold"
    assert recommended["board:CP-4"] == "give the wait an owner and the day it should pass"


def test_report_and_headline_print_the_same_lines_from_the_same_functions(pol, filled):
    led, _ = filled
    report = report_cli.report_text(report_cli.report_data(pol, led, SINCE, UNTIL, None, week=True, now=hours(80)), "Week 47",
                                    "l.db")
    hd = dashboards.headline_data(pol, led, SINCE, UNTIL, None, hours(80))
    assert json.loads(json.dumps(hd))["outcomes"]["scopes"][1]["project"] == APP     # `mand headline --json`
    head = dashboards.headline_text(hd, "Week 47", "l.db")
    mark = "By the outcome layer's rules"
    ours = report[report.index(mark):].rstrip("\n")
    assert ours == head[head.index(mark):].rstrip("\n")
    assert "\n".join(dashboards.outcome_lines(outcomes.lines(pol, led, SINCE, UNTIL, hours(80))))[1:] == ours
    for text in (
            "  App, with an outcome list",
            "    Outcome items: 1 true, 0 in work, 1 waiting, 1 dropped.",
            "      Waiting: \"Builds render\", APP-3 on Acme's API keys.",
            "    Work that serves an outcome: 50% of run cost.",
            "    Mix by run cost: feature 0%, defect 50%, risk 25%, debt 0%, not typed 25%. Intent: feature 60%.",
            "    Re-typed this week: 1.",
            "    Shifts: 1, 5 h in all.",
            "    Events past their expected pass: 1. (CP-5)",
            "      Waits with no owner or no expected pass: 1. (CP-4)",
            "    Builds waiting on a rollout or an outside party: 2.",
            "    Asks: 3, answered in 60 min (median). Given unchanged: 50%.",
            "    Phases past their appetite. Not measured: no agent run in this window was on an issue with a "
            "playbook. It needs a playbook on the issue, or on an issue above it.",
            "    Phases past their appetite: 0.",
            "      Where their issues are now: APP-2 with every phase done.",
            "    Rework by playbook: change 1. (APP-2)",
            "      16 to 22 November 2026, from `kinds.retyped`."):
        assert text in ours.splitlines(), text


def test_a_window_leaves_out_what_is_outside_it(pol, filled):
    led, _ = filled
    last = outcomes.lines(pol, led, SINCE - timedelta(days=7), SINCE, hours(80))
    assert [s["project"] for s in last["scopes"]] == [APP]          # only the run before the window is in it
    assert line(last, APP, "serves")["value"]["total"] == 5.0
    assert line(last, APP, "retyped")["value"]["count"] == 0
    assert line(last, APP, "asks")["not_measured"] == outcomes.NO_ASKS
    assert line(last, None, "shifts")["value"]["count"] == 0


def test_a_build_counts_until_the_pass_that_finds_it_no_longer_waits(pol):
    led, b = week(pol)
    move(b, "APP-5", 73, "todo", "done", PERSON)          # the ship APP-4 waited on is out
    watch.run_once(pol, led, b, now=hours(74))
    held = outcomes.held_builds(led, SINCE, UNTIL, outcomes.Scope(APP, True), hours(80))["value"]
    (app4,) = [x for x in held["builds"] if x["issue"] == "APP-4"]
    assert (app4["closed"], app4["hours"]) == (hours(74).isoformat(), 73.4)     # found at 09:36 on the first pass
    assert outcomes.held_builds(led, UNTIL, UNTIL + timedelta(days=7), outcomes.Scope(APP, True),
                                UNTIL + timedelta(days=7))["value"]["by_wait"] == {"rollout": 0, "outside party": 1}


def test_a_wait_past_its_pass_and_one_with_no_owner_count_on_their_own_lines(pol, filled):
    """Check 2 asks on both, and keeps how each lapsed beside its finding (`Finding.lapse`), out of its id: CP-5 waits
    on Ann and its day went by, CP-4's park names no owner. A finding recorded before findings kept it is apart."""
    from mandately.core import checks
    led, data = filled
    lapses = checks.lapses_found(led)
    found = {t.row_id: t.event for t in led.transitions() if t.rule.startswith(f"checks.{checks.LIVE}@")}
    assert (lapses[found["board:CP-5"]], lapses[found["board:CP-4"]]) == (checks.PAST, checks.NO_OWNER)
    assert all(":past" not in e and ":no owner" not in e for e in found.values())
    text = dashboards.outcome_lines(data)
    assert "    Events past their expected pass: 1. (CP-5)" in text
    assert "      Waits with no owner or no expected pass: 1. (CP-4)" in text
    led.set_mark(f"{checks.LAPSE_MARK}{found['board:CP-4']}", None)       # as if recorded before this change
    v = outcomes.past_pass(led, SINCE, UNTIL, outcomes.Scope(CP))["value"]
    assert (v["count"], v["others"], v["without_lapse"]) == (1, 0, 1)
    assert "  1 finding was recorded before findings kept how their wait lapsed, so it is left out." in \
        dashboards._outcome_line({**line(data, CP, "past_pass"), "value": v}, True)


def test_a_build_whose_finding_changed_counts_once_and_its_hours_once(pol):
    """APP-3's outside party changes between passes: check 3 finds it again under a new id. It is one build, and its
    hours are the union of its findings' spans, not their sum."""
    from mandately.core import checks
    led, b = week(pol)
    b.add("issue.comment", "APP-3", 75, PLANNER, text="the wait moved",
          metadata={"ledger_kind": "build", "waiting_on": "Acme's signed contract"})
    watch.run_once(pol, led, b, now=hours(76))
    ids = [t.event for t in led.transitions("board:APP-3") if t.rule.startswith(f"checks.{checks.BUILDS}@")]
    assert len(ids) == 2
    held = outcomes.held_builds(led, SINCE, UNTIL, outcomes.Scope(APP, True), hours(80))["value"]
    (app3,) = [x for x in held["builds"] if x["issue"] == "APP-3"]
    first = datetime.fromisoformat(app3["found"])
    assert (held["count"], held["by_wait"]) == (2, {"rollout": 1, "outside party": 1})
    assert (app3["waits"], app3["closed"]) == (["outside party"], None)
    assert app3["hours"] == round((hours(80) - first).total_seconds() / 3600, 1)
    # a pass that recorded the new finding before it closed the old one: the spans overlap, the hours do not double
    led.set_mark(f"{checks.WAIT_MARK}{ids[0]}", json.dumps({"wait": checks.OUTSIDE, "closed": None}))
    again = outcomes.held_builds(led, SINCE, UNTIL, outcomes.Scope(APP, True), hours(80))["value"]
    assert [x["hours"] for x in again["builds"] if x["issue"] == "APP-3"] == [app3["hours"]]
    assert again["count"] == 2


def test_an_issue_re_typed_twice_counts_once_with_both_changes(pol):
    led, b = week(pol)
    b.add("issue.comment", "APP-2", 73, PLANNER, text="it was a defect after all",
          metadata={"ledger_kind": "build", "kind": "defect", "playbook": "change"})
    watch.run_once(pol, led, b, now=hours(74))
    v = outcomes.retyped(led, SINCE, UNTIL, outcomes.Scope(APP, True))["value"]
    assert v["count"] == 1
    (app2,) = v["issues"]
    assert [c["reason"].split(".")[0] for c in app2["changes"]] == ["Re-typed from defect to feature",
                                                                    "Re-typed from feature to defect"]
    text = dashboards._outcome_line(outcomes.retyped(led, SINCE, UNTIL, outcomes.Scope(APP, True)), True)
    assert text[:4] == ["Re-typed this week: 1.", "  APP-2, 2 changes:",
                        "    19:00 UTC on 16 November 2026: Re-typed from defect to feature. The board did not record "
                        "who changed it.",
                        "    10:00 UTC on 19 November 2026: Re-typed from feature to defect. The board did not record "
                        "who changed it."]


def test_a_ledger_without_the_data_says_not_measured_and_why_never_0(pol):
    led, b = SQLiteLedger(), Board()
    issue(b, "APP-9", 1, APP, PLANNER, outcomes_block=block(LIST))
    from mandately.core import checks
    for e in b.held:
        checks.note(e, led)
    watch.run_once(pol, led, b, start=hours(0), now=hours(2))
    data = outcomes.lines(pol, led, SINCE, UNTIL, hours(80))
    assert line(data, None, "shifts")["not_measured"] == outcomes.NO_SHIFT
    want = {"outcome_items": outcomes.NO_LIST, "serves": outcomes.NO_RUNS, "mix": outcomes.NO_RUNS,
            "person_minutes": outcomes.NO_PEOPLE_TIME, "asks": outcomes.NO_ASKS, "appetite": outcomes.NO_RUNS}
    for key, why in want.items():
        x = line(data, APP, key)
        assert (x["value"], x["not_measured"]) == (None, why), key
    text = "\n".join(dashboards.outcome_lines(data))
    assert "    Work that serves an outcome. Not measured: no agent run finished in this window." in text
    assert "Mix by run cost. Not measured" in text and "Intent: feature 60%" not in text


def test_runs_with_no_price_are_not_measured_by_cost(pol):
    led, b = SQLiteLedger(), Board()
    issue(b, "CP-9", 1, CP)
    ran(b, "CP-9", "t9", 3, 100, model="a-model-with-no-price")
    watch.run_once(pol, led, b, start=hours(0), now=hours(4))
    assert line(outcomes.lines(pol, led, SINCE, UNTIL, hours(80)), CP, "serves")["not_measured"] == outcomes.NO_PRICE


@pytest.mark.parametrize("intent, said", [
    ("mix:\n  intent: {feature: 60, bug: 10}\n", "mix.intent.bug: `bug` is not a kind of work"),
    ("mix:\n  intent: {feature: sixty}\n", "mix.intent.feature is a share in percent"),
    ("mix:\n  intent: {feature: 70, debt: 40}\n", "mix.intent adds up to 110%"),
    ("mix:\n  intent: [feature]\n", "mix.intent maps a kind of work to a share"),
    ("mix:\n  target: {feature: 60}\n", "`mix` takes `intent`"),
])
def test_a_malformed_intent_is_refused_with_its_file_and_key(tmp_path, intent, said):
    with pytest.raises(PolicyError) as e:
        policy.load(rules(tmp_path, intent))
    assert "playbooks.yml" in str(e.value) and said in str(e.value)


def test_without_an_intent_the_mix_says_not_set(tmp_path):
    pol = policy.load(rules(tmp_path, intent=None))
    assert pol.playbooks.intent == {}
    led, _ = week(pol)
    text = "\n".join(dashboards.outcome_lines(outcomes.lines(pol, led, SINCE, UNTIL, hours(80))))
    assert "not typed 25%. Intent: not set." in text


def test_the_private_pack_states_the_owners_intent():
    from conftest import private_pack
    assert policy.load(private_pack()).playbooks.intent == {"feature": 60.0}


def test_a_request_counts_in_its_project_now_and_by_its_own_serves_when_its_plan_names_no_item(pol):
    """A request moved to another project counts there, not in the one its list was shaped in (STK-3126 and STK-4351
    kept their first project and put its list's items on that project's page as unserved); and a released or done
    request whose plan serves no item is the path of the item its own `serves` names (STK-809, STK-4029), while a
    request nobody released is not."""
    b, led = Board(), SQLiteLedger()
    issue(b, "APP-1", 0, APP, kind="feature", serves="2", outcomes_block=block(LIST))
    b.add("issue.created", "APP-7", 0, PERSON, title="APP-7: work", status="todo", impact="B", project=APP,
          creator=ANN, first_line="Ready to release",
          metadata={"ledger_kind": "request", "kind": "feature", "serves": "1"})
    b.add("issue.comment", "APP-1", 1, text="release")
    for h in (0.6, 2):
        watch.run_once(pol, led, b, start=hours(-60) if h == 0.6 else None, now=hours(h))

    def items() -> dict:
        return {i["item"]: (i["state"], i["served_by"]) for i in outcomes.outcome_items(
            pol, led, SINCE, UNTIL, outcomes.Scope(APP, True), hours(3))["value"]["items"]}
    assert led.get("board:APP-1").data["outcomes"]["agreed"] == LIST
    assert items() == {"Sign in works": (outcomes.NOT_SERVED, []), "Builds render": ("in work", ["APP-1"])}

    # APP-1 moves to Ops, which has a list of its own: the app's page loses it, and until a person agrees Ops's list
    # the one it kept is not Ops's either (STK-3054 kept the control plane's list in Mandately)
    ops = ["Ships reach prod"]
    b.add("issue.comment", "APP-1", 3, PLANNER, text="moved", project="Ops", outcomes_block=block(ops))
    watch.run_once(pol, led, b, now=hours(4))

    def ops_items() -> list:
        return [(i["item"], i["state"]) for i in outcomes.outcome_items(
            pol, led, SINCE, UNTIL, outcomes.Scope("Ops", True), hours(7))["value"]["items"]]
    line = outcomes.outcome_items(pol, led, SINCE, UNTIL, outcomes.Scope(APP, True), hours(4))
    assert line["value"] is None and line["not_measured"] == outcomes.NO_LIST
    assert ops_items() == []
    # Ann agrees Ops's list: the request keeps it as Ops's, and its `serves` (2) names no item of a one-item list
    b.add("issue.comment", "APP-1", 5, text="release")
    watch.run_once(pol, led, b, now=hours(6))
    assert {k: led.get("board:APP-1").data["outcomes"][k] for k in ("project", "agreed")} == {
        "project": "Ops", "agreed": ops}
    assert ops_items() == [("Ships reach prod", outcomes.NOT_SERVED)]
