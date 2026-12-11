"""STK-2763: zoom and exceptions. An item's class sets how much of it reaches a person as reads, its unit rolls up, and a
zoom on a phase makes reads and never an ask. A person is brought in only on an exception, with exactly one ask each: a
check's finding, a request past its appetite (core.appetite's, STK-3028), a task past its cost cap, rework past its
line, a shift's start or end.
Against a board in memory: no test touches the network."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest
import yaml

from mandately.core import control, health, migrations, policy, repeats, roles, tools, watch, zoom
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core.playbooks import BlockError, zoom_of
from mandately.core.playbooks import block as read_block
from mandately.core.policy import PolicyError, Writes
from conftest import FakeForge, aged, blanked, no_default

from conftest import private_pack
from test_checks import ANN, LEAD, PERSON, PLANNER, T0, Board, block, plan
from fake_http import T0 as SHIFT_T0
from test_incidents import alert
from test_shift import (CONTROL, board as control_board, firing, pass_ as shift_pass, posted as control_posts,
                        resolve, rules)

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
BUILDER = Actor("agent-builder", "Builder", "agent")
SENSITIVE = ".github/workflows/ci.yml"          # a path the default sensitive.yml holds for the owner's go
LINES = {"sensitive_d": 3, "rework": {"window": 4, "change": 0.5}}
CAPS = "\ncaps:\n  agents:\n    month: 1000\n    task: 20\n"
__all__ = ["rules"]                             # test_shift's fixture, for the shift's cases


@pytest.fixture
def zp(tmp_path: Path) -> policy.PolicySet:
    return pack(tmp_path, LINES)


def pack(tmp_path: Path, lines: dict | None) -> policy.PolicySet:
    """The default pack, with the zoom lines `lines` (none: the default pack's file as it ships)."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-lead, agent-planner, agent-ops, agent-builder]\n")
    (d / "prices.yml").write_text((d / "prices.yml").read_text() + CAPS)
    if lines is not None:
        doc = yaml.safe_load((d / "playbooks.yml").read_text())
        doc["zoom"] = lines
        (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


class Forge(FakeForge):
    """A git provider in memory: the merges it holds. It takes no check, so the watch posts none."""
    name = "memory-git"
    capabilities = frozenset()                      # its `merge` is the test's, not the contract's

    def __init__(self) -> None:
        self.held: list[Event] = []

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def merge(self, n: int, issue: str, at: float, paths: tuple[str, ...] = ("src/app.py",)) -> None:
        self.held.append(Event("git", "pr.merged", T0 + timedelta(hours=at), f"acme/api#{n}", Actor(ANN, "Ann"),
                               {"repo": "acme/api", "number": n, "paths": list(paths), "issue": issue,
                                "issue_from": "title", "merged_by": ANN, "author": "agent-builder"},
                               id=f"merge{n}"))


def issue(b: Board, key: str, at: float, impact: str = "D", who: Actor = PERSON, parent: str | None = None,
          project: str = "Mandately", md: dict | None = None, **data) -> None:
    """An issue: a request a person filed, or a sub-issue the Planner filed under `parent`."""
    b.add("issue.created", key, at, who, title=f"{key}: work", status="todo", impact=impact, project=project,
          creator=who.id, first_line="Ready to release", **({"parent": parent} if parent else {}),
          metadata={"ledger_kind": "build" if parent else "request", **(md or {})}, **data)


def say(b: Board, key: str, at: float, text: str, who: Actor = PERSON) -> None:
    b.add("issue.comment", key, at, who, text=text)


def ran(led: SQLiteLedger, key: str, n: int, agent: str, at: float = 1, cost: float | None = None) -> None:
    """`n` finished runs of `agent` on `key`, a minute apart from hour `at`."""
    for i in range(n):
        when = T0 + timedelta(hours=at, minutes=i)
        led.put(Row(id=f"board:{key}/runs/{agent}-{at}-{i}", kind="run", state="done", opened=when, updated=when,
                    closed=when, cost=cost, outcome="done", refs=[f"board:{key}"],
                    data={"request": key, "agent": agent, "usage": [{"model": "claude-opus-5-5"}]}))


def run(pol, led, b, hours: float, forge: Forge | None = None, first: bool = False,
        control: str | None = None, writes: Writes | None = None) -> watch.PassResult:
    return watch.run_once(pol, led, b, forge, start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(hours=hours), control_issue=control, writes=writes)


def reads(led) -> list[tuple[str, str, str]]:
    return [(r["issue"], r["point"], r["by"]) for r in zoom.reads(led)]


def asked(b: Board, issue_: str | None = None) -> list[str]:
    return [t for r, t, _ in b.posted if t.startswith("ASK") and (issue_ is None or r == issue_)]


def exceptions(led, kind: str | None = None) -> list:
    return [t for t in led.transitions() if t.verdict == "ask" and t.rule.startswith("zoom.")
            and (kind is None or t.rule.startswith(f"zoom.{kind}@"))]


# --- the roll-up ------------------------------------------------------------------------------------------------------
def test_a_unit_with_one_b_item_reads_as_b_and_its_d_request_reads_every_point(zp):
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-1", 0)
    issue(b, "WX-2", 1, impact="B", who=PLANNER, parent="WX-1")
    run(zp, led, b, 2, first=True)
    unit = zoom.unit_of(led.get("board:WX-1"), zp, led)
    assert (unit.kind, unit.key, unit.own, unit.klass) == ("request", "WX-1", "B", "B")
    assert [(by, sorted(pts)) for by, pts in zoom.reads_for(led.get("board:WX-1"), zp, led)] == [
        ("B", ["closed", "go", "merged", "plan", "release", "ship"])]
    say(b, "WX-1", 3, "release")
    run(zp, led, b, 4)
    assert reads(led) == [("WX-1", "release", "B")]


def test_a_reads_point_and_depth_are_read_from_its_data_and_a_ledger_from_before_reads_alike(zp, tmp_path):
    """STK-3335: a read carries the point it read and its depth as data, and the id of the event it read as `base`;
    the reads are the same with no value in any event id, and from the same ledger made old and migrated."""
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-1", 0)
    issue(b, "WX-2", 1, impact="B", who=PLANNER, parent="WX-1")
    run(zp, led, b, 2, first=True)
    say(b, "WX-1", 3, "release")
    run(zp, led, b, 4)                          # a read at class B's depth, of a person's word
    b, zoomed, git = planned()
    for h in (3, 5, 7):
        run(zp, zoomed, b, h, git, first=h == 3)    # two at a zoom on plan, of the plan's changes
    (word,) = [t for t in led.transitions("board:WX-1") if t.rule == "command.release"]
    assert [t.data["base"] for t in led.transitions() if t.rule.startswith(f"{zoom.READ}@")] == [word.event]
    for n, one in enumerate((led, zoomed)):
        got = zoom.reads(one)
        assert reads(one) == [[("WX-1", "release", "B")], [("WX-7", "plan", "zoom")] * 2][n]
        assert zoom.reads(blanked(one, tmp_path / f"blank{n}.db")) == got
        assert zoom.reads(aged(one, tmp_path / f"old{n}.db")) == got


def test_a_read_from_before_takes_the_whole_id_of_the_event_it_read_as_its_base_though_it_holds_a_hash():
    """STK-3335: the step to schema 4 reads a read's id to its last `#read:`: a GitHub event's id keeps its `#`."""
    read = migrations.fill(Transition("board:WX-7", T0, "todo", "mandately", "bot",
                                      event="github:wx/api#41:merged#read:merged:D", rule="zoom.read@abc"))
    assert read == {"base": "github:wx/api#41:merged", "point": "merged", "by": "D", "filled": 4}


def test_n_class_d_items_merged_on_a_sensitive_path_count_as_c_and_n_minus_1_do_not(zp):
    b, led, git = Board(), SQLiteLedger(), Forge()
    for n, key in enumerate(("WX-11", "WX-12", "WX-13"), 1):
        issue(b, key, 0, project="Wexby", outcomes_block=block(["The watch runs on Wexby's machine"]))
        git.merge(n, key, 2 * n, (SENSITIVE,))
    run(zp, led, b, 1, git, first=True)
    run(zp, led, b, 5, git)                     # 2 merged on a sensitive path: n - 1
    unit = zoom.unit_of(led.get("board:WX-11"), zp, led)
    assert (unit.kind, unit.key, unit.sensitive_d, unit.klass) == ("project", "Wexby", 2, "D")
    run(zp, led, b, 7, git)                     # the third: the unit counts as C
    unit = zoom.unit_of(led.get("board:WX-11"), zp, led)
    assert (unit.own, unit.sensitive_d, unit.klass) == ("D", 3, "C")
    assert reads(led) == [("WX-11", "merged", "D"), ("WX-12", "merged", "D"), ("WX-13", "merged", "C")]
    assert zoom.reads_for(led.get("board:WX-11"), zp, led)[-1][0] == "C"


def test_a_d_item_inside_a_c_unit_reads_at_c(zp):
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-21", 0, impact="C")
    say(b, "WX-21", 0.5, "release")
    issue(b, "WX-22", 1, who=PLANNER, parent="WX-21")
    issue(b, "WX-23", 1)                        # a D request of its own: its release is no point it reads
    run(zp, led, b, 2, first=True)
    assert zoom.reads_for(led.get("board:WX-22"), zp, led)[-1][0] == "C"
    assert zoom.reads_for(led.get("board:WX-23"), zp, led)[-1][0] == "D"
    say(b, "WX-22", 3, "release")
    say(b, "WX-23", 3, "release")
    run(zp, led, b, 4)
    assert reads(led) == [("WX-21", "release", "C"), ("WX-22", "release", "C")]


# --- a zoom on a phase: reads, never an ask ---------------------------------------------------------------------------
def planned(how: str = "project", zoomed: bool = True, writes: bool = True) -> tuple[Board, SQLiteLedger, Forge]:
    """WX-7, class D, planned into WX-31 and later WX-32; WX-31's change merges between the two plan changes. `how`:
    WX-7 is in a project with an outcome list, or a request with none; `zoomed` sets `zoom: plan` on the project, or as
    WX-7's board mark."""
    b, led, git = Board(writes=writes), SQLiteLedger(), Forge()
    listed = how == "project"
    project, serves = ("Wexby", ", serves 1") if listed else ("Mandately", "")
    extra = {"outcomes_block": block(["Wexby runs the watch"]) + ("zoom: plan\n" if zoomed else "")} \
        if listed else {}
    issue(b, "WX-7", 0, project=project, md={"zoom": "plan"} if zoomed and not listed else None, **extra)
    issue(b, "WX-31", 1, who=PLANNER, parent="WX-7", project=project)
    plan(b, "WX-7", 2, [f"1. WX-31 for Planner{serves}: a build"])
    git.merge(41, "WX-31", 4)
    issue(b, "WX-32", 5, who=PLANNER, parent="WX-7", project=project)
    plan(b, "WX-7", 6, [f"2. WX-32 for Planner{serves}: a check"])
    return b, led, git


@pytest.mark.parametrize("how", ["project", "mark"])
def test_a_zoom_on_plan_reads_each_plan_change_and_no_merge_and_asks_and_assigns_as_without_it(zp, how):
    b, led, git = planned(how)
    for h in (3, 5, 7):
        run(zp, led, b, h, git, first=h == 3)
    assert reads(led) == [("WX-7", "plan", "zoom"), ("WX-7", "plan", "zoom")]   # none for WX-31's merge
    (first, _) = zoom.reads(led)
    assert first["what"] == "WX-7, read at its zoom: Planner, as Planner, planned 1 item: WX-31 (Planner)."
    plain, led0, git0 = planned(how, zoomed=False)
    for h in (3, 5, 7):
        run(zp, led0, plain, h, git0, first=h == 3)
    assert reads(led0) == [("WX-31", "merged", "D")]       # without it, a D item reads its result
    assert b.posted == plain.posted and b.given == plain.given      # the same asks, and the same items given
    assert not exceptions(led) and [t.rule for t in led.transitions() if t.verdict == "ask"] == \
        [t.rule for t in led0.transitions() if t.verdict == "ask"]
    assert not [r for r in led.rows(kind="ask") if r.data.get("rule", "").startswith("zoom.")]


def test_with_writes_off_reads_and_exceptions_are_recorded_and_nothing_is_posted(zp):
    b, led, git = planned(writes=False)
    for n, a in enumerate((True, True, True, False)):
        reworked(b, f"WX-4{n}", n, a)                    # 3 of 4 past the line of 0.5
    for h in (3, 7, 8):
        run(zp, led, b, h, git, first=h == 3)
    assert [r for r in reads(led) if r[0] == "WX-7"] == [("WX-7", "plan", "zoom"), ("WX-7", "plan", "zoom")]
    assert [t.row_id for t in exceptions(led, "rework")] == ["board:WX-43"]
    assert b.posted == [] and not list(led.rows(kind="ask"))


# --- the exceptions: exactly one ask each, and none below the line ----------------------------------------------------
def test_a_checks_finding_is_its_one_ask_and_the_inbox_marks_it_a_check(zp):
    b, led = Board(), SQLiteLedger()
    b.add("issue.created", "WX-1361", 0, LEAD, title="Squad Lead: class fix", status="todo", impact="D",
          project="Agentic control plane", creator=LEAD.id, metadata={"kind": "defect"})
    b.add("issue.status", "WX-1361", 1, LEAD, **{"from": "todo", "to": "in_progress"})
    for h in (2, 3, 30):
        run(zp, led, b, h, first=h == 2)
    assert len(asked(b)) == 1 and not exceptions(led)
    assert [t.row_id for t in led.transitions() if t.verdict == "ask" and t.rule.startswith("checks.")] == \
        ["board:WX-1361"]
    got = tools.Context(policy=zp, board=None, on=True, ledger=led, now=T0 + timedelta(hours=30))
    assert "- WX-1361 (check): waits for a `release`. Replies: `release`, `hold`." in inbox(got).text


def test_plan_runs_past_the_plan_appetite_raise_no_ask_of_zooms(zp):
    """The one ask is core.appetite's, against the plan's own appetite (STK-3093); zoom raises none."""
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-7", 0, md={"playbook": "change"})       # the change playbook: plan appetite 3, build 12
    ran(led, "WX-7", 4, "Planner")                       # past plan's 3
    for h in (2, 3, 30):
        run(zp, led, b, h, first=h == 2)
    assert zoom.runs_by_phase(zp, led, roles.pack()) == {("WX-7", "plan"): 4}
    assert not exceptions(led) and len(list(led.rows(kind="ask"))) == 1
    (text,) = asked(b)
    assert text.startswith("ASK (release): WX-7 has passed its plan appetite of 3 agent runs and is held.")


@pytest.mark.parametrize("n,asks_", [(13, 1), (9, 0)])
def test_build_runs_past_the_appetite_get_the_appetites_one_ask_on_the_request(zp, n, asks_):
    """The one appetite ask is core.appetite's, on the request, against its build appetite of 12 (STK-3093); zoom
    raises none of its own, on the request or on the build item, and the inbox marks the appetite's ask `appetite`."""
    from mandately.core import appetite
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-7", 0, md={"playbook": "change"})
    issue(b, "WX-31", 1, who=PLANNER, parent="WX-7")     # it runs its request's playbook
    ran(led, "WX-7", 3, "Planner")                       # plan's, before WX-31 started: at its appetite
    ran(led, "WX-31", n, "Builder", at=2)
    ran(led, "WX-7", 2, "Planner", at=3)                 # after WX-31 started: the request's build
    for h in (4, 5, 30):
        run(zp, led, b, h, first=h == 4)
    assert zoom.runs_by_phase(zp, led, roles.pack()) == {("WX-7", "plan"): 3, ("WX-7", "build"): 2,
                                                         ("WX-31", "build"): n}
    assert not exceptions(led) and not asked(b, "WX-31")
    assert len(asked(b, "WX-7")) == len(asked(b)) == asks_
    assert [t.row_id for t in led.transitions() if t.rule == "command.hold" and t.event.startswith(appetite.HOLD)] == \
        ["board:WX-7"] * asks_
    if asks_:
        assert asked(b)[0].startswith("ASK (release): WX-7 has passed its build appetite of 12 agent runs and is held.")
        (row,) = led.rows(kind="ask")
        assert zoom.kind_of(row.data["rule"]) == "appetite" and row.data["rule"] == zp.rule(appetite.RULE)
        got = inbox(tools.Context(policy=zp, board=None, on=True, ledger=led, now=T0 + timedelta(hours=30)))
        assert "Asks:\n- WX-7 (appetite): " in got.text
        assert [a["exception"] for a in got.data["asks"]] == ["appetite"]


def test_a_phase_without_an_appetite_or_an_item_without_a_playbook_never_asks(zp):
    b, led = Board(), SQLiteLedger()
    no_default(zp)
    issue(b, "WX-7", 0)                                  # no playbook
    issue(b, "WX-8", 0, md={"playbook": "measurement"})  # no appetite on any phase
    ran(led, "WX-7", 30, "Planner")
    ran(led, "WX-8", 30, "Planner")
    run(zp, led, b, 2, first=True)
    assert not exceptions(led) and not asked(b)


@pytest.mark.parametrize("cost,asks_", [(8.0, 1), (6.0, 0)])
def test_a_task_over_its_cost_cap_gives_exactly_one_ask_in_total(zp, cost, asks_):
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-8", 0, md={"playbook": "change"})
    ran(led, "WX-8", 3, "Builder", cost=cost)            # 24.00 or 18.00 against a task cap of 20.00
    for h in (2, 26, 50):                                # the spend reading is once a UTC day
        run(zp, led, b, h, first=h == 2)
    assert len(asked(b)) == asks_ and not exceptions(led)
    if asks_:
        assert asked(b)[0].startswith("ASK (owner): The agents' runs on WX-8 have cost USD 24.00, past the agents "
                                      "cap of USD 20.00 for one task.")
        got = tools.Context(policy=zp, board=None, on=True, ledger=led, now=T0 + timedelta(hours=50))
        assert "- WX-8 (cost): waits for the owner's `go`." in inbox(got).text
    assert [t["issue"] for r in led.rows(kind="spend") for t in r.data.get("tasks_over") or []] == ["WX-8"] * asks_


def reworked(b: Board, key: str, at: float, again: bool) -> None:
    """A change item that closes, going back into review a second time when `again`."""
    issue(b, key, at, md={"playbook": "change"})
    path = ["in_progress", "in_review"] + (["in_progress", "in_review"] if again else []) + ["done"]
    for n, (frm, to) in enumerate(zip(["todo", *path], path), 1):
        b.add("issue.status", key, at + n / 10, **{"from": frm, "to": to})


@pytest.mark.parametrize("again,asks_", [((True, True, True, False), 1), ((True, True, False, False), 0)])
def test_rework_past_its_line_asks_once_and_its_zoom_reads_each_plan_change(zp, again, asks_):
    b, led = Board(), SQLiteLedger()
    for n, a in enumerate(again):
        reworked(b, f"WX-4{n}", n, a)
    for h in (5, 6, 30):
        run(zp, led, b, h, first=h == 5)
    assert zoom.rework(led.get("board:WX-40"), zp, led) == ("review again",)
    assert len(asked(b)) == asks_ == len(exceptions(led, "rework"))
    if not asks_:
        return
    (ask,) = asked(b, "WX-43")                           # no control issue: on the item that crossed the line
    assert ask.startswith("ASK (decide): Rework on change items passed its line. Should each of their plan changes "
                          "reach you?\n3 of the last 4 change items that closed had rework, past the line of 50%.")
    assert ask.endswith("Reply: `zoom` or `ok`.")
    say(b, "WX-43", 31, "zoom")
    issue(b, "WX-50", 31, md={"playbook": "change"})
    issue(b, "WX-51", 31, who=PLANNER, parent="WX-50")
    plan(b, "WX-50", 32, ["1. WX-51 for Planner: a build"])
    run(zp, led, b, 33)
    (row,) = [r for r in led.rows(kind="ask") if r.data["rule"].startswith("zoom.rework")]
    assert (row.state, row.data["word"]) == ("answered", "zoom") and zoom.zoomed(led) == {"change"}
    assert ("WX-50", "plan", "rework") in reads(led)
    assert not [r for r in led.rows(kind="proposal")]    # the rules stay as they are: no proposal, no edit


@pytest.mark.parametrize("control", [None, "WX-1"])
def test_with_asks_alone_the_items_ask_posts_and_the_control_issues_waits_for_all_five(zp, control):
    """An exception ask on the item itself (rework with no control issue) comes on with `asks`, as the checks' asks do;
    one on the control issue (rework there, as a shift's start or end) only with all five writes, as the shift's own
    posts: recorded meanwhile, and posted on the first pass with all five."""
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-1", 0)                                  # the control issue, when there is one
    for n, a in enumerate((True, True, True, False)):
        reworked(b, f"WX-4{n}", n, a)                    # 3 of 4 past the line of 0.5
    on = control or "WX-43"                              # without one, the item whose close crossed the line
    for h in (5, 6):
        run(zp, led, b, h, first=h == 5, control=control, writes=Writes(asks=True))
    assert [t.row_id for t in exceptions(led)] == [f"board:{on}"]
    assert len(asked(b, on)) == (0 if control else 1)
    run(zp, led, b, 7, control=control)                  # not given: all five
    (ask,) = asked(b, on)
    assert ask.startswith("ASK (decide): Rework on change items passed its line.") and len(asked(b)) == 1


def flapping(zp, b: Board, led: SQLiteLedger, again: str, start: int, control: str | None = None) -> int:
    """Close a change item an hour for each letter of `again` (`r` it had rework, `-` none) from hour `start`, the
    watch passing after each; the hour after the last."""
    for n, a in enumerate(again):
        reworked(b, f"WX-{start + n}", start + n, a == "r")
        run(zp, led, b, start + n + 0.9, control=control)
    return start + len(again)


@pytest.mark.parametrize("control", [None, "WX-1"])
def test_a_rework_ask_answered_ok_stands_for_its_playbook_when_the_line_flaps(zp, control):
    """STK-5112: a person's `ok` binds the playbook, not the crossing. The rate dips under its line and crosses it again
    (window 4, line 0.5: 3 of 4 cross), and nobody is asked again, on the control issue or on the item that crossed;
    `asked_again` finds nothing."""
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-1", 0)
    run(zp, led, b, 1, first=True, control=control)
    h = flapping(zp, b, led, "rrr", 10, control)            # 3 of 3, before the window fills: no rate yet
    assert not asked(b)
    h = flapping(zp, b, led, "-", h, control)               # 3 of 4: it crosses
    on = control or "WX-13"
    (ask,) = asked(b, on)
    assert ask.startswith("ASK (decide): Rework on change items passed its line. Should each of their plan changes "
                          "reach you?")
    assert "- `ok`: nothing changes, and nobody asks again until more than 3 of 4 have rework" in ask
    say(b, on, h, "ok")
    for flap in ("-", "rrr", "--", "rrr"):                  # under the line, over it again (3 of 4), twice
        h = flapping(zp, b, led, flap, h + 1, control)
        assert (zoom._crossing("change", led) is not None) == (flap == "rrr") and len(asked(b)) == 1
    assert len(exceptions(led, "rework")) == 1
    (row,) = [r for r in led.rows(kind="ask") if r.data["rule"].startswith("zoom.rework")]
    assert (row.state, row.data["word"]) == ("answered", "ok")
    assert health._asked_again(led) is None and not zoom.zoomed(led)


def test_a_zoom_answer_reads_the_plan_changes_again_at_a_later_crossing_without_an_ask(zp):
    """`zoom` stands like `ok`: under the line nothing is read, and at the next crossing each plan change of the
    playbook's items reaches the person again, with no second ask."""
    b, led = Board(), SQLiteLedger()
    run(zp, led, b, 1, first=True)
    h = flapping(zp, b, led, "rrr-", 10)
    say(b, "WX-13", h, "zoom")
    run(zp, led, b, h + 0.5)
    assert zoom.zoomed(led) == {"change"}
    h = flapping(zp, b, led, "-", h + 1)                    # 2 of 4: under, nothing read
    assert zoom._crossing("change", led) is None and not zoom.zoomed(led)
    h = flapping(zp, b, led, "rrr", h)                      # 2 of 4 twice, then 3 of 4: over again
    assert zoom.zoomed(led) == {"change"} and len(asked(b)) == 1
    issue(b, "WX-50", h, md={"playbook": "change"})
    issue(b, "WX-51", h, who=PLANNER, parent="WX-50")
    plan(b, "WX-50", h + 0.5, ["1. WX-51 for Planner: a build"])
    run(zp, led, b, h + 0.9)
    assert ("WX-50", "plan", "rework") in reads(led) and len(asked(b)) == 1


def test_a_rework_ask_nobody_answered_asks_again_at_the_next_crossing(zp):
    b, led = Board(), SQLiteLedger()
    run(zp, led, b, 1, first=True)
    h = flapping(zp, b, led, "rrr-", 10)
    assert len(asked(b, "WX-13")) == 1
    flapping(zp, b, led, "-rrr", h)                         # it closed as moved under the line, and asks again
    assert len(asked(b, "WX-17")) == 1 and len(asked(b)) == 2
    assert sorted(r.state for r in led.rows(kind="ask")) == ["moved", "open"]


def test_an_answer_ends_once_rework_passes_the_rate_it_answered_and_the_new_ask_names_it(zp):
    """An `ok` at 3 of 4 stands at 3 of 4. At 4 of 4 rework is worse than the person saw: it asks again, and its
    question names the answer it passed, so it is a new question and `asked_again` finds nothing."""
    b, led = Board(), SQLiteLedger()
    run(zp, led, b, 1, first=True)
    h = flapping(zp, b, led, "rrr-", 10)
    said = T0 + timedelta(hours=h)
    say(b, "WX-13", h, "ok")
    h = flapping(zp, b, led, "-rrr", h + 1)                 # under, then 3 of 4 again: it stands
    assert len(asked(b)) == 1
    flapping(zp, b, led, "r", h)                            # 4 of 4
    first, again = asked(b)
    assert again.startswith(f"ASK (decide): Rework on change items passed its line again, above the rate of the `ok` "
                            f"of {said.day} {said:%B %Y}. Should each of their plan changes reach you?\n"
                            "4 of the last 4 change items that closed had rework")
    assert health._asked_again(led) is None


def closes(b: Board, key: str, at: float, again: bool, **kw) -> None:
    """An issue (`issue`'s keywords) that closes, going back into review a second time when `again`."""
    issue(b, key, at, **kw)
    path = ["in_progress", "in_review"] + (["in_progress", "in_review"] if again else []) + ["done"]
    for n, (frm, to) in enumerate(zip(["todo", *path], path), 1):
        b.add("issue.status", key, at + n / 10, **{"from": frm, "to": to})


def window(book: str, zp, led) -> list[str]:
    return [zoom._key(r) for r in zoom._closed(book, zp, led)]


def test_the_rework_read_counts_a_playbooks_work_and_no_ask(zp):
    """STK-5330: 11 of the 20 change items at a crossing were asks, which name no playbook, so they took the pack's
    default. An ask's own issue is no playbook's item: three asks that went back into review leave the window, and the
    four change requests that had no rework ask nothing."""
    b, led = Board(), SQLiteLedger()
    for n in range(3):
        closes(b, f"WX-4{n}", n, True, md={"ledger_kind": "ask"})
    for n in range(4):
        closes(b, f"WX-5{n}", 3 + n, False, md={"playbook": "change"})
    for h in (8, 9):
        run(zp, led, b, h, first=h == 8)
    assert [zoom.work_of(led.get(f"board:WX-4{n}"), zp, led) for n in range(3)] == ["", "", ""]
    assert window("change", zp, led) == ["WX-50", "WX-51", "WX-52", "WX-53"]
    assert zoom.rework(led.get("board:WX-40"), zp, led) == ("review again",)      # rework, read outside the window
    assert zoom.rework_rate("change", 4, zp, led)[0] == 0 and not asked(b) and not exceptions(led)


def test_a_build_item_counts_under_its_requests_playbook(tmp_path):
    """STK-5330: a build item carries no playbook of its own and took the pack's default, `change`. It takes its
    request's: an `epic` request's items are `epic` work, and their rework asks on `epic`'s line, never `change`'s."""
    zp = pack(tmp_path, {"rework": {"window": 4, "change": 0.5, "epic": 0.5}})
    b, led = Board(), SQLiteLedger()
    issue(b, "WX-60", 0, md={"playbook": "epic"})
    for n, again in enumerate((True, True, True, False), 1):
        closes(b, f"WX-6{n}", n, again, who=PLANNER, parent="WX-60")
    for h in (6, 7):
        run(zp, led, b, h, first=h == 6)
    assert window("epic", zp, led) == ["WX-61", "WX-62", "WX-63", "WX-64"] and window("change", zp, led) == []
    assert zoom.rework_rate("epic", 4, zp, led)[0] == 3 and zoom.rework_rate("change", 4, zp, led) is None
    (ask,) = asked(b, "WX-64")
    assert ask.startswith("ASK (decide): Rework on epic items passed its line.")


@pytest.mark.parametrize("loop,people,had", [(1, 0, ()), (0, 1, ("reopened",)), (1, 1, ("reopened",))])
def test_a_request_the_repeats_loop_opened_again_had_no_rework_from_it(zp, loop, people, had):
    """STK-5330: 7 of the 9 change items with rework at a crossing were repeat requests the repeats loop opened again
    for their class (`findings.repeat_reopened`). That reopen is Mandately's own and no rework; a person's still is."""
    b, led = Board(), SQLiteLedger()
    closes(b, "WX-70", 0, False, md={"playbook": "change"})
    for n in range(loop + people):                          # back from done, and done again
        b.add("issue.status", "WX-70", 1 + n, **{"from": "done", "to": "todo"})
        b.add("issue.status", "WX-70", 1.5 + n, **{"from": "todo", "to": "done"})
    run(zp, led, b, 5, first=True)
    assert led.get("board:WX-70").data["reopened"] == loop + people
    for n in range(loop):                                   # the class row the loop opened it again from
        row = Row(id=f"{repeats.KIND}:x/{n}", kind=repeats.KIND, state=repeats.CLOSED, opened=T0, updated=T0,
                  data={"issue": "WX-70"})
        repeats._move(row, repeats.OPEN, T0 + timedelta(hours=1 + n), led, repeats.REOPENED, "Opened WX-70 again.")
    assert zoom.rework(led.get("board:WX-70"), zp, led) == had


def test_a_reviews_changes_still_counts_as_rework(zp):
    """A review that asked for changes on the item's pull request is rework, in the window as before."""
    b, led, forge = Board(), SQLiteLedger(), Forge()
    closes(b, "WX-80", 0, False, md={"playbook": "change"})
    forge.held.append(Event("git", "pr.review", T0 + timedelta(hours=0.3), "acme/api#8", Actor(ANN, "Ann"),
                            {"repo": "acme/api", "number": 8, "issue": "WX-80", "issue_from": "title",
                             "state": "changes_requested"}, id="review8"))
    forge.merge(8, "WX-80", 0.5)
    run(zp, led, b, 2, forge=forge, first=True)
    assert window("change", zp, led) == ["WX-80"] and zoom.rework(led.get("board:WX-80"), zp, led) == ("changes",)


def test_a_shift_raised_asks_once_and_one_ended_by_its_exit_asks_once(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = control_board(), SQLiteLedger(), firing()
    shift_pass(pol, reg, b, led, src, first=True)
    shift_pass(pol, reg, b, led, src)                    # the sev 1 raises it
    for _ in range(2):
        shift_pass(pol, reg, b, led, src)
    started = [p for p in control_posts(b) if "ASK" in p]
    assert len(started) == 1 and "ASK (decide): A shift started on [WX-1](/wexby/issues/WX-1). Should it stand until its exit?" in started[0]
    assert "- `ok`: it stands until its exit (recommended)\n- `shift end`: it ends now" in started[0]
    src.now = []                                         # resolved after 2 quiet passes, then the exit is read
    for _ in range(5):
        shift_pass(pol, reg, b, led, src)
    ended = [p for p in control_posts(b) if "ASK" in p][1:]
    assert len(ended) == 1 and "ASK (decide): A shift ended on [WX-1](/wexby/issues/WX-1). Should admission stay in its usual order?" in \
        ended[0] and "Reply: `ok` or `shift`." in ended[0]
    assert len(exceptions(led, "shift")) == 2
    states = sorted((r.state, r.data["event"].rsplit("#", 1)[1]) for r in led.rows(kind="ask"))
    assert states == [("moved", "raised"), ("open", "ended")]      # the start's ask closed when it ended
    b.say(CONTROL, "ok")
    shift_pass(pol, reg, b, led, src)
    assert sorted(r.state for r in led.rows(kind="ask")) == ["answered", "moved"]


def test_a_shifts_exceptions_read_its_steps_data_and_a_ledger_from_before_reads_alike(rules, tmp_path):
    """STK-3335: a shift step's exception is found from its data (core.shift `step_of`): the end of a later raise asks,
    though a person's `shift end` ended an earlier one, with no value in any event id and from the same ledger made
    old and migrated."""
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = control_board(), SQLiteLedger(), firing()
    shift_pass(pol, reg, b, led, src, first=True)
    shift_pass(pol, reg, b, led, src)                    # raised
    b.say(CONTROL, "shift end")
    shift_pass(pol, reg, b, led, src)                    # ended by the word
    resolve(pol, reg, b, led, src)
    src.now = [alert(start=b.clock)]
    shift_pass(pol, reg, b, led, src)
    shift_pass(pol, reg, b, led, src)                    # raised again, for the firing again

    def found(at) -> list[tuple]:
        now = SHIFT_T0 + timedelta(minutes=b.clock)
        return [(f.kind, f.what, f.found) for f in zoom.evaluate(pol, at, now, reg, control.levers(CONTROL, at))]
    for ended in (False, True):
        if ended:
            resolve(pol, reg, b, led, src)                # it ends on its exit: its end asks, the word was earlier
        got = found(led)
        assert [what for _, what, _ in got] == [f"A shift {'ended' if ended else 'started'} on {CONTROL}. Should "
                                                + ("admission stay in its usual order?" if ended else
                                                   "it stand until its exit?")]
        assert found(blanked(led, tmp_path / f"blank{ended}.db")) == got
        assert found(aged(led, tmp_path / f"old{ended}.db")) == got


def test_a_persons_shift_end_answers_the_start_and_its_end_asks_nothing(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = control_board(), SQLiteLedger(), firing()
    shift_pass(pol, reg, b, led, src, first=True)
    shift_pass(pol, reg, b, led, src)
    b.say(CONTROL, "shift end")
    for _ in range(3):
        shift_pass(pol, reg, b, led, src)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["word"]) == ("answered", "shift end")
    assert len([p for p in control_posts(b) if "ASK" in p]) == 1 and len(exceptions(led, "shift")) == 1


# --- the inbox --------------------------------------------------------------------------------------------------------
def inbox(ctx: tools.Context):
    return next(t for t in tools.TOOLS if t.name == "inbox").run(ctx, {})


def test_the_inbox_shows_the_exceptions_asks_by_kind_and_the_reads_apart(zp):
    b, led, git = planned()
    issue(b, "WX-9", 0, md={"playbook": "change"})
    ran(led, "WX-9", 15, "Planner")                      # the request's appetite of 15: held, and core.appetite asks
    for h in (3, 7, 8):
        run(zp, led, b, h, git, first=h == 3)
    got = inbox(tools.Context(policy=zp, board=None, on=True, ledger=led, now=T0 + timedelta(hours=8)))
    head, _, rest = got.text.partition("\n")
    assert head.startswith(f"What waits on {ANN}: 1 ask") and "read" not in head
    assert "Asks:\n- WX-9 (appetite): waits for a `release`. Replies: `release`, `hold`." in rest
    assert rest.endswith("Reads:\n- WX-7, read at its zoom: Planner, as Planner, planned 1 item: WX-31 (Planner).\n"
                         "- WX-7, read at its zoom: Planner, as Planner, planned 1 item: WX-32 (Planner).")
    assert [a["exception"] for a in got.data["asks"]] == ["appetite"] and len(got.data["reads"]) == 2
    later = inbox(tools.Context(policy=zp, board=None, on=True, ledger=led, now=T0 + timedelta(days=8)))
    assert "Reads:" not in later.text and later.data["reads"] == []          # a read leaves after 7 days


def test_with_only_reads_the_inbox_says_nothing_waits_then_lists_them(zp):
    b, led, git = Board(), SQLiteLedger(), Forge()
    issue(b, "WX-1", 0, impact="E")
    git.merge(5, "WX-1", 1)
    run(zp, led, b, 2, git, first=True)
    got = inbox(tools.Context(policy=zp, board=None, on=True, ledger=led, now=T0 + timedelta(hours=2)))
    assert got.text == (f"Nothing waits on {ANN}.\nReads:\n- WX-1, read at class E's depth: acme/api#5 merged.")
    assert got.data["asks"] == [] and got.data["reads"][0]["point"] == "merged"


# --- parsing ----------------------------------------------------------------------------------------------------------
def test_a_wrong_zoom_names_the_project_and_the_key_and_an_old_block_parses():
    bad = block(["Wexby runs the watch"]) + "zoom: plan C\n"
    with pytest.raises(BlockError, match=r"^Wexby: ## Outcomes: zoom `plan C` is neither a class nor phases"):
        read_block(bad, "Wexby")
    with pytest.raises(BlockError, match="`zoom` is written twice"):
        read_block(block(["x"]) + "zoom: C\nzoom: plan\n", "Wexby")
    old = read_block(block(["Wexby runs the watch"]), "Wexby")
    assert old.zoom == () and old.outcomes == ("Wexby runs the watch",)
    assert read_block(block(["x"]) + "zoom: plan, build\n").zoom == ("plan", "build")
    assert read_block(block(["x"]) + "zoom: c\n").zoom == ("C",)
    assert zoom_of("") == () and zoom_of("`plan`") == ("plan",)
    for wrong in ("C D", "plan 7", "Plan-x"):
        with pytest.raises(ValueError):
            zoom_of(wrong)


@pytest.mark.parametrize("lines,said", [
    ({"sensitive_d": 0}, "zoom.sensitive_d is a whole number"),
    ({"rework": {"change": 0.2}}, "zoom.rework takes a `window`"),
    ({"rework": {"window": 4, "nope": 0.2}}, "zoom.rework.nope: `nope` is not one of your playbooks"),
    ({"rework": {"window": 4, "change": 1.5}}, "zoom.rework.change is a share above 0 and below 1"),
    ({"other": 1}, "`zoom` takes `sensitive_d` and `rework`"),
])
def test_a_mistake_in_the_zoom_lines_names_the_file_and_the_key(tmp_path, lines, said):
    with pytest.raises(PolicyError, match=f"^playbooks.yml: {said}"):
        pack(tmp_path, lines)


def test_a_pack_without_the_zoom_lines_rolls_nothing_up_and_asks_nothing_on_rework(tmp_path):
    pol = pack(tmp_path, None)
    assert pol.playbooks.lines is None and pol.playbooks.zoom_mark == "zoom"
    b, led, git = Board(), SQLiteLedger(), Forge()
    for n in range(4):
        reworked(b, f"WX-4{n}", n, True)
        git.merge(n + 1, f"WX-4{n}", 5, (SENSITIVE,))
    for h in (5, 6):
        run(pol, led, b, h, git, first=h == 5)
    assert not exceptions(led) and not asked(b)
    unit = zoom.unit_of(led.get("board:WX-40"), pol, led)
    assert (unit.sensitive_d, unit.klass) == (1, "D")


def test_both_packs_load_and_the_private_pack_sets_its_placeholders(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    shutil.copytree(private_pack(), d, dirs_exist_ok=True)
    lines = policy.load(d).playbooks.lines
    assert (lines.sensitive_d, lines.window, lines.rework) == (3, 20, {"change": 0.28, "epic": 0.34})


def test_the_reads_by_depth_and_zoom_are_recorded_with_writes_off(zp):
    b, led, git = planned(writes=False)
    for h in (3, 7):
        run(zp, led, b, h, git, first=h == 3)
    assert [r["by"] for r in zoom.reads(led)] == ["zoom", "zoom"]
